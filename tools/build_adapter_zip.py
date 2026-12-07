"""Build a reproducible adapter ZIP from an official package source directory."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo

_DATA_FORMAT = {
    "document": "stateless-1", "input-candidate": "stateless-1",
    "text-interaction": "stateless-1", "web": "stateless-1", "discord-voice": "stateless-1",
}
_VOICE_SOURCE_FILES = {
    "nymph_toolkit_discord_voice/__init__.py",
    "nymph_toolkit_discord_voice/_audio.py",
    "nymph_toolkit_discord_voice/_credentials.py",
    "nymph_toolkit_discord_voice/_model.py",
    "nymph_toolkit_discord_voice/_model_files.py",
    "nymph_toolkit_discord_voice/_session.py",
    "nymph_toolkit_discord_voice/bridge.mjs",
    "nymph_toolkit_discord_voice/model-files.json",
    "nymph_toolkit_discord_voice/node/package.json",
    "nymph_toolkit_discord_voice/node/pnpm-lock.yaml",
    "nymph_toolkit_discord_voice/prepare_model.py",
}
_VOICE_PAYLOAD_SUFFIXES = {".wav", ".pcm", ".ogg", ".mp3", ".opus", ".mdl", ".fst", ".ark", ".zip", ".tgz"}
_VOICE_PRIVATE_FILES = {"config.json", "voice-config.json", "consent.json", "credentials.json"}


def _is_link(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(is_junction and is_junction())


def _excluded_source_directory(name: str, *, voice: bool) -> bool:
    if name == "__pycache__":
        return True
    if not voice:
        return False
    folded = name.casefold()
    return folded in {"node_modules", ".cache", "cache", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                      "model", "models", "model_data", "model-data", "audio", "recording", "recordings",
                      "consent", "credentials", "secrets"} or folded.startswith(
                          ("vosk-model-", "voice-model-")
                      )


def _source_payload(source: Path):
    src = source / "src"
    voice = source.name == "discord-voice"
    if voice and _is_link(src):
        raise ValueError("Discord Voice ZIP source must not use linked directories")
    files = []
    found_voice_files = set()
    for parent, directories, names in os.walk(src, followlinks=False):
        kept = []
        for name in directories:
            path = Path(parent) / name
            if voice and _is_link(path):
                raise ValueError("Discord Voice ZIP source must not contain links")
            if not _excluded_source_directory(name, voice=voice):
                kept.append(name)
        directories[:] = sorted(kept)
        for name in names:
            path = Path(parent) / name
            if voice and _is_link(path):
                raise ValueError("Discord Voice ZIP source must not contain links")
            if path.suffix.lower() in {".pyc", ".pyo"}:
                continue
            if voice and (path.name.casefold() in _VOICE_PRIVATE_FILES
                          or path.suffix.casefold() in _VOICE_PAYLOAD_SUFFIXES
                          or not path.is_file()):
                continue
            if voice and path.relative_to(src).as_posix() not in _VOICE_SOURCE_FILES:
                raise ValueError("Unreviewed Discord Voice ZIP source file")
            if voice:
                found_voice_files.add(path.relative_to(src).as_posix())
            files.append(path)
    if voice:
        missing = sorted(_VOICE_SOURCE_FILES - found_voice_files)
        if missing:
            raise ValueError("Missing required Discord Voice ZIP source files: " + ", ".join(missing))
    return files


def build_adapter(source: Path, out_dir: Path) -> Path:
    manifest = source / "adapter.toml"
    if source.name == "discord-voice":
        required = (source, manifest, source / "README.md", source / "LICENSE")
        if any(_is_link(path) for path in required) or any(not path.is_file() for path in required[1:]):
            raise ValueError("Discord Voice ZIP metadata must be regular files")
    with manifest.open("rb") as file:
        version = tomllib.load(file)["version"]
    payload = [manifest, source / "README.md", source / "LICENSE"]
    payload.extend(_source_payload(source))
    out_dir.mkdir(parents=True, exist_ok=True)
    destination = out_dir / f"ntk-{source.name}-{version}.zip"
    with ZipFile(destination, "w") as archive:
        for path in sorted(payload, key=lambda item: item.relative_to(source).as_posix()):
            member = ZipInfo(path.relative_to(source).as_posix(), (1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, path.read_bytes())
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", choices=tuple(_DATA_FORMAT))
    parser.add_argument("--out-dir", type=Path, default=Path("dist/adapters"))
    parser.add_argument("--index", action="store_true", help="Generate the matching public Release index")
    args = parser.parse_args()
    packages = Path(__file__).resolve().parents[1] / "packages"
    rows = []
    for name in sorted(set(args.packages)):
        path = build_adapter(packages / name, args.out_dir)
        print(path)
        if args.index:
            with ZipFile(path) as archive:
                manifest = tomllib.loads(archive.read("adapter.toml").decode("utf-8"))
            rows.append({
                "package": manifest["package"], "version": manifest["version"], "asset": path.name,
                "sha256": sha256(path.read_bytes()).hexdigest(), "ntk": manifest["compatibility"]["ntk"],
                "data_format": _DATA_FORMAT[name], "migration": False,
            })
    if args.index:
        index = args.out_dir / "ntk-adapter-index.json"
        index.write_text(json.dumps({"schema_version": 1, "packages": rows}, sort_keys=True, indent=2) + "\n",
                         encoding="utf-8", newline="\n")
        print(index)


if __name__ == "__main__":
    main()
