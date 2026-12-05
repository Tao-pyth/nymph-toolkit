"""Parse an adapter declaration without importing the supplied Python code."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from importlib.metadata import version
import re
import sys
import tomllib

from nymph_toolkit.contracts import ContractKey, ContractSpec, OperationMode, OperationSpec

_PART = r"(?:0|[1-9][0-9]{0,8})"
VERSION = re.compile(rf"{_PART}\.{_PART}\.{_PART}\Z")
_MINOR = re.compile(rf"{_PART}\.{_PART}\Z")
_PACKAGE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+\Z")
_NAME = re.compile(r"[a-z][a-z0-9_.-]{0,79}\Z")
_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
_MANAGEMENT_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
_FACTORY = re.compile(r"(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*:[A-Za-z_]\w*\Z", re.ASCII)
_PLATFORMS = {"win32", "linux", "darwin"}
_TYPES = {"text", "text_list", "integer", "boolean", "credential_ref", "json"}
MAX_MANIFEST_BYTES = 32768


@dataclass(frozen=True)
class Environment:
    """Installed NTK and CPython versions and sys.platform used for compatibility checks."""
    ntk: str
    python: str
    platform: str

    @classmethod
    def current(cls):
        return cls(version("nymph-toolkit"), f"{sys.version_info.major}.{sys.version_info.minor}", sys.platform)


@dataclass(frozen=True)
class Provided:
    contract: ContractSpec
    when: str | None


@dataclass(frozen=True)
class ConfigField:
    kind: str
    required: bool
    label: str | None = None


@dataclass(frozen=True)
class PythonRequirement:
    name: str
    version: str
    when: str | None


@dataclass(frozen=True)
class AdapterManifest:
    """Validated declarations from adapter.toml, including roles, operations and settings."""
    package: str
    version: str
    source: str
    factory: str
    ntk: tuple[str, ...]
    python: tuple[str, ...]
    platforms: tuple[str, ...]
    provides: tuple[Provided, ...]
    dependencies: tuple[tuple[str, ContractKey], ...]
    config: tuple[tuple[str, ConfigField], ...]
    python_requirements: tuple[PythonRequirement, ...]
    additional_dependencies: tuple[tuple[str, ContractKey], ...] = ()

    def incompatibilities(self, environment):
        return tuple(
            label for label, current, accepted in (
                ("NTK", environment.ntk, self.ntk), ("CPython", environment.python, self.python),
                ("platform", environment.platform, self.platforms),
            ) if current not in accepted
        )


def _table(value, required, optional, name):
    if type(value) is not dict or not required <= value.keys() or value.keys() - (required | optional):
        raise ValueError(f"Invalid {name} manifest fields")
    return value


def _match(value, pattern, name):
    if type(value) is not str or len(value) > 128 or pattern.fullmatch(value) is None:
        raise ValueError(f"Invalid {name}")
    return value


def _list(value, name, *, nonempty=True):
    if type(value) is not list or len(value) > 32 or (nonempty and not value):
        raise ValueError(f"Invalid {name} list")
    return value


def _unique(items, name):
    normalized = tuple(items)
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"Duplicate {name}")
    return normalized


def _contract_key(data):
    key = _match(data["id"], _NAME, "contract ID")
    version_name = data["version"]
    if type(version_name) is not str or not 1 <= len(version_name) <= 32 or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]*", version_name,
    ):
        raise ValueError("Invalid contract version")
    return ContractKey(key, version_name)


def _when(value, config):
    if value is not None:
        _match(value, _FIELD, "condition")
        field = config.get(value)
        if field is None or field.kind != "boolean":
            raise ValueError("A manifest condition requires a declared boolean configuration field")
    return value


def _provided(row, config):
    _table(row, {"id", "version", "operations"}, {"when"}, "provided contract")
    operations = row["operations"]
    if type(operations) is not dict or not 1 <= len(operations) <= 32:
        raise ValueError("A provided contract requires operation names and modes")
    return Provided(
        ContractSpec(_contract_key(row), tuple(
            OperationSpec(_match(name, _FIELD, "operation name"), OperationMode(mode))
            for name, mode in operations.items()
        )),
        _when(row.get("when"), config),
    )


def _config_fields(table):
    if type(table) is not dict or len(table) > 32:
        raise ValueError("Invalid configuration fields")
    result = {}
    for name, row in table.items():
        _match(name, _FIELD, "configuration name")
        _table(row, {"type"}, {"required", "label"}, "configuration")
        kind, required = row["type"], row.get("required", True)
        if type(kind) is not str or kind not in _TYPES or type(required) is not bool:
            raise ValueError("Invalid configuration type or required flag")
        label = row.get("label")
        if label is not None and (
            kind != "credential_ref" or _MANAGEMENT_ID.fullmatch(name) is None
            or type(label) is not str or not label.strip() or len(label) > 80
        ):
            raise ValueError("Only valid credential fields may declare a nonempty label of at most 80 characters")
        result[name] = ConfigField(kind, required, label)
    return result


def _dependencies(table, config):
    if type(table) is not dict or len(table) > 32 or table.keys() & config.keys():
        raise ValueError("Invalid or conflicting dependency roles")
    primary, additional = [], []
    for role, row in sorted(table.items()):
        _match(role, _FIELD, "dependency role")
        _table(row, {"id", "version"}, {"also"}, "dependency")
        key = _contract_key(row)
        also = tuple(_contract_key(_table(item, {"id", "version"}, set(), "additional dependency"))
                     for item in _list(row.get("also", []), "additional dependencies", nonempty=False))
        _unique((key, *also), "contract in dependency role")
        primary.append((role, key))
        additional.extend((role, repeated_key) for repeated_key in also)
    return tuple(primary), tuple(additional)


def _requirements(rows, config):
    result = []
    for row in _list(rows, "Python requirements", nonempty=False):
        _table(row, {"name", "version"}, {"when"}, "Python requirement")
        result.append(PythonRequirement(
            _match(row["name"], _NAME, "Python distribution name"),
            _match(row["version"], VERSION, "Python dependency version"),
            _when(row.get("when"), config),
        ))
    _unique((re.sub(r"[-_.]+", "-", row.name) for row in result), "Python distribution name")
    return tuple(result)


def parse_manifest(encoded):
    if not 0 < len(encoded) <= MAX_MANIFEST_BYTES:
        raise ValueError("Manifest exceeds its byte limit or is empty")
    value = tomllib.loads(encoded.decode("utf-8"))
    required = {"schema_version", "package", "version", "source", "compatibility", "factory", "provides"}
    _table(value, required, {"config", "dependencies", "python_requirements"}, "adapter")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("Unsupported manifest schema version")
    compatible = _table(value["compatibility"], {"ntk", "python", "platforms"}, set(), "compatibility")
    platforms = _unique(
        (_match(item, _NAME, "platform") for item in _list(compatible["platforms"], "platforms")), "platform",
    )
    if set(platforms) - _PLATFORMS:
        raise ValueError("Unknown platform in manifest")
    config = _config_fields(value.get("config", {}))
    dependencies, additional_dependencies = _dependencies(value.get("dependencies", {}), config)
    provides = tuple(_provided(row, config) for row in _list(value["provides"], "provided contracts", nonempty=False))
    _unique((provided.contract.key for provided in provides), "provided contract")
    return AdapterManifest(
        package=_match(value["package"], _PACKAGE, "adapter package ID"),
        version=_match(value["version"], VERSION, "adapter version"),
        source=_match(value["source"], _NAME, "source"),
        factory=_match(value["factory"], _FACTORY, "factory"),
        ntk=_unique((_match(item, VERSION, "NTK version") for item in _list(compatible["ntk"], "NTK")), "NTK version"),
        python=_unique((_match(item, _MINOR, "CPython version")
                        for item in _list(compatible["python"], "CPython")), "CPython version"),
        platforms=platforms,
        provides=provides,
        dependencies=dependencies,
        config=tuple(sorted(config.items())),
        python_requirements=_requirements(value.get("python_requirements", []), config),
        additional_dependencies=additional_dependencies,
    )
