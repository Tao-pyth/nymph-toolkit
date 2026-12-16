"""Bounded ZIP intake and immutable selection metadata."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
import zipfile

from ._manifest import AdapterManifest, Environment, MAX_MANIFEST_BYTES, parse_manifest

MAX_ZIP_BYTES = 16 * 1024 * 1024
MAX_EXPANDED_BYTES = 32 * 1024 * 1024
MAX_MEMBERS = 512
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])\Z", re.IGNORECASE)
_FORBIDDEN = frozenset('\\:<>"|?*')


class AdapterArchiveError(ValueError):
    """Explain one rejected archive using a stable reason code and display message."""
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class AdapterPackage:
    """Identify an installed manifest, exact archive digest and verified storage directory."""
    manifest: AdapterManifest
    sha256: str
    directory: Path

    @property
    def archive(self):
        return self.directory / "adapter.zip"

    @property
    def source_directory(self):
        return self.directory / "src"


def _read_bounded(path, limit):
    if not path.is_file():
        raise AdapterArchiveError("file", "An adapter archive must be a regular file")
    with path.open("rb") as stream:
        value = stream.read(limit + 1)
    if len(value) > limit:
        raise AdapterArchiveError("capacity", "The adapter archive exceeds its byte limit")
    return value


def _inside(path, root):
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise AdapterArchiveError("path", "A path is outside the configured adapter directory")
    return resolved


def _parts(info):
    name = info.filename
    if name != info.orig_filename or any(character in _FORBIDDEN or ord(character) < 32 for character in name):
        raise AdapterArchiveError("path", "An archive path contains an invalid character")
    parts = (name[:-1] if info.is_dir() else name).split("/")
    if (len(parts) > 16 or len(name) > 240 or any(
        not part or len(part) > 128 or part.endswith((" ", ".")) or _DEVICE.fullmatch(part.split(".", 1)[0])
        for part in parts
    )):
        raise AdapterArchiveError("path", "An archive path is invalid on Windows or outside the ZIP layout")
    if (len(parts) == 1 and parts[0] not in ("adapter.toml", "src", "LICENSE", "README.md")
            or len(parts) > 1 and parts[0] != "src"
            or len(parts) == 1 and (parts[0] == "src") != info.is_dir()):
        raise AdapterArchiveError("layout", "An archive member is outside the adapter layout")
    if info.flag_bits & 1:
        raise AdapterArchiveError("format", "Encrypted adapter ZIP members are unsupported")
    expected = stat.S_IFDIR if info.is_dir() else stat.S_IFREG
    if info.create_system == 3 and stat.S_IFMT(info.external_attr >> 16) not in (0, expected):
        raise AdapterArchiveError("path", "An archive member is a special file")
    return tuple(parts)


def _inspect(package):
    entries = package.infolist()
    if not 1 <= len(entries) <= MAX_MEMBERS or sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES:
        raise AdapterArchiveError("capacity", "The adapter ZIP exceeds its expanded limits")
    members = {}
    spellings = {}
    for item in entries:
        parts = _parts(item)
        folded = tuple(part.casefold() for part in parts)
        if folded in members:
            raise AdapterArchiveError("path", "Duplicate archive entry")
        for length in range(1, len(parts) + 1):
            if spellings.setdefault(folded[:length], parts[:length]) != parts[:length]:
                raise AdapterArchiveError("path", "Archive names conflict on a case-insensitive filesystem")
        members[folded] = (parts, item)
    for folded, (parts, _) in members.items():
        for depth in range(1, len(parts)):
            parent = members.get(folded[:depth])
            if parent is not None and (not parent[1].is_dir() or parent[0] != parts[:depth]):
                raise AdapterArchiveError("path", "Archive files conflict with directory paths")
    names = {"/".join(parts): item for parts, item in members.values() if not item.is_dir()}
    if "adapter.toml" not in names or names["adapter.toml"].file_size > MAX_MANIFEST_BYTES:
        raise AdapterArchiveError("manifest", "The archive requires one bounded adapter.toml")
    try:
        manifest = parse_manifest(package.read(names["adapter.toml"]))
    except (ValueError, TypeError, UnicodeError) as error:
        raise AdapterArchiveError("manifest", str(error)) from error
    module = manifest.factory.split(":")[0].replace(".", "/")
    if {f"src/{module}.py", f"src/{module}/__init__.py"}.isdisjoint(names):
        raise AdapterArchiveError("layout", "The declared factory module is missing")
    return manifest, names


def _match_extracted(package, entries, directory):
    stored = {path.relative_to(directory).as_posix() for path in directory.rglob("*")
              if path.is_file() or path.is_symlink()}
    if stored != entries.keys() | {"adapter.zip"}:
        raise AdapterArchiveError("integrity", "The stored adapter file set differs from its verified archive")
    for name, info in entries.items():
        path = directory / name
        if path.is_symlink() or path.stat().st_size != info.file_size:
            raise AdapterArchiveError("integrity", "The stored adapter differs from its verified archive")
        data = _read_bounded(_inside(path, directory), info.file_size)
        if data != package.read(info):
            raise AdapterArchiveError("integrity", "The stored adapter differs from its verified archive")


def _extract(archive, entries, directory):
    for name, item in entries.items():
        output = _inside(directory / name, directory)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(archive.read(item))


def extract_selected(item, directory):
    """Stage source from the pinned archive, rather than the mutable installed tree."""
    snapshot = _read_bounded(item.archive, MAX_ZIP_BYTES)
    if sha256(snapshot).hexdigest() != item.sha256:
        raise AdapterArchiveError("integrity", "The selected adapter ZIP has changed")
    directory.mkdir()
    with zipfile.ZipFile(BytesIO(snapshot)) as archive:
        manifest, entries = _inspect(archive)
        if manifest != item.manifest:
            raise AdapterArchiveError("integrity", "The selected adapter manifest has changed")
        _extract(archive, entries, directory)


class AdapterCatalog:
    """Inspect ZIPs in an absolute composition root for the supplied or current environment.

    An explicit refresh installs compatible files and reports rejected inputs
    individually. Code is imported only when a selection is subsequently started.
    """

    def __init__(self, root, *, environment=None):
        root = Path(root)
        if not root.is_absolute():
            raise ValueError("Adapter catalog root must be an absolute directory")
        self.root = root.resolve()
        self.environment = Environment.current() if environment is None else environment
        self.inbox = _inside(self.root / "adapters" / "inbox", self.root)
        self.storage = _inside(self.root / "adapters" / "packages", self.root)

    def _directory(self, manifest, digest):
        return _inside(self.storage / manifest.package / manifest.version / digest, self.storage)

    def _compatible(self, manifest):
        mismatches = manifest.incompatibilities(self.environment)
        if mismatches:
            raise AdapterArchiveError("compatibility", "Incompatible environment: " + ", ".join(mismatches))

    def _install(self, path):
        snapshot = _read_bounded(_inside(path, self.inbox), MAX_ZIP_BYTES)
        return self._install_snapshot(snapshot)

    def _install_snapshot(self, snapshot):
        self.storage.mkdir(parents=True, exist_ok=True)
        digest = sha256(snapshot).hexdigest()
        with zipfile.ZipFile(BytesIO(snapshot)) as archive:
            manifest, entries = _inspect(archive)
            self._compatible(manifest)
            target = self._directory(manifest, digest)
            if target.exists():
                return self._load(target / "adapter.zip")
            target.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=self.storage, prefix=".stage-") as temporary:
                stage = _inside(Path(temporary) / "content", self.storage)
                stage.mkdir()
                _extract(archive, entries, stage)
                (stage / "adapter.zip").write_bytes(snapshot)
                try:
                    stage.rename(target)
                except OSError:
                    if not target.is_dir():
                        raise
                    return self._load(target / "adapter.zip")
            return AdapterPackage(manifest, digest, target)

    def _load(self, path):
        path = _inside(path, self.storage)
        snapshot = _read_bounded(path, MAX_ZIP_BYTES)
        digest = sha256(snapshot).hexdigest()
        with zipfile.ZipFile(BytesIO(snapshot)) as archive:
            manifest, entries = _inspect(archive)
            directory = self._directory(manifest, digest)
            if directory != path.parent:
                raise AdapterArchiveError("integrity", "The adapter ZIP hash does not match its stored location")
            self._compatible(manifest)
            _match_extracted(archive, entries, directory)
        return AdapterPackage(manifest, digest, directory)

    def refresh(self):
        """Return installed packages and per-path rejection details; root I/O errors propagate."""
        self.inbox.mkdir(parents=True, exist_ok=True)
        self.storage.mkdir(parents=True, exist_ok=True)
        rejected = []
        for path in sorted(self.inbox.iterdir()):
            if path.suffix.lower() == ".zip":
                self._collect(self._install, path, rejected)
        installed = [
            item for path in sorted(self.storage.glob("*/*/*/adapter.zip"))
            if (item := self._collect(self._load, path, rejected)) is not None
        ]
        return tuple(installed), tuple(rejected)

    def _collect(self, collect, path, rejected):
        try:
            return collect(path)
        except AdapterArchiveError as error:
            code, message = error.code, str(error)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError):
            code, message = "zip", "The adapter ZIP could not be read"
        except OSError:
            code, message = "storage", "The adapter file could not be read or stored"
        rejected.append({"path": path.relative_to(self.root).as_posix(), "code": code, "message": message})
        return None
