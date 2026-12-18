"""Resolve a user-selected adapter composition before starting a Runtime."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
import json
import re
import tomllib

from nymph_toolkit.contracts import ModuleAdvertisement, Placement
from ._archive import AdapterPackage
from ._manifest import VERSION, _NAME, _PACKAGE, _match, _table

_MODULE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_CREDENTIAL = re.compile(r"credential:[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
MAX_CONFIG_BYTES = 65536


class AdapterPlanError(ValueError):
    """A configuration or dependency prevented a plan; code identifies the reason."""
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class _Selection:
    package: str
    source: str
    version: str
    sha256: str | None
    placement: Placement
    dependencies: tuple
    config: tuple

    def as_dict(self, digest=None):
        return {
            "package": self.package, "source": self.source, "version": self.version,
            "sha256": self.sha256 if digest is None else digest,
            "placement": self.placement.value, "update": "manual",
            "dependencies": dict(self.dependencies), "config": dict(self.config),
        }


@dataclass(frozen=True)
class PlannedAdapter:
    """A resolved module ID, exact package, settings, placement and advertised contracts."""
    module_id: str
    package: AdapterPackage
    selection: _Selection
    contracts: tuple

    @property
    def placement(self):
        return self.selection.placement

    @property
    def dependencies(self):
        return tuple(dict.fromkeys(target for _, target in self.selection.dependencies))

    def factory_config(self):
        """Build a new settings dictionary including the user's chosen provider IDs."""
        return dict(self.selection.config) | dict(self.selection.dependencies)

    @property
    def is_desktop(self):
        manifest = self.package.manifest
        return (manifest.package, manifest.source, manifest.factory) == (
            "ntk.desktop", "official", "nymph_toolkit_desktop:factory")


@dataclass(frozen=True)
class AdapterPlan:
    """Dependency-ordered modules and their differences from the last successful lock."""
    adapters: tuple[PlannedAdapter, ...]
    added: tuple[str, ...]
    changed: tuple[str, ...]
    removed: tuple[str, ...]

    def lock_payload(self):
        """Return the reproducible package, settings and digest selections as JSON values."""
        return {
            "schema_version": 1,
            "adapters": {item.module_id: item.selection.as_dict(item.package.sha256) for item in self.adapters},
        }

    def lock_bytes(self):
        """Encode a versioned UTF-8 lock; raise AdapterPlanError if it exceeds 64 KiB."""
        encoded = json.dumps(self.lock_payload(), ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
        if len(encoded) > MAX_CONFIG_BYTES:
            raise AdapterPlanError("configuration", "The resolved lock exceeds 65536 bytes")
        return encoded


def _json_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Repeated field in adapter lock")
    return value


def _read_lock(text):
    return json.loads(text, object_pairs_hook=_json_object)


def _read(path, decoder):
    with path.open("rb") as source:
        encoded = source.read(MAX_CONFIG_BYTES + 1)
    if len(encoded) > MAX_CONFIG_BYTES:
        raise ValueError("Configuration or lock exceeds 65536 bytes")
    return decoder(encoded.decode("utf-8"))


def _selection(row, *, locked):
    required = {"package", "source", "version", "placement"}
    _table(row, required, {"sha256", "update", "dependencies", "config"}, "adapter configuration")
    if row.get("update", "manual") != "manual":
        raise ValueError("This configuration format supports manual updates")
    digest = row.get("sha256")
    if locked or digest is not None:
        _match(digest, _DIGEST, "package SHA-256")
    dependencies, config = row.get("dependencies", {}), row.get("config", {})
    if type(dependencies) is not dict or type(config) is not dict or len(dependencies) > 32 or len(config) > 32:
        raise ValueError("Invalid adapter dependency or configuration map")
    return _Selection(
        _match(row["package"], _PACKAGE, "package"),
        _match(row["source"], _NAME, "source"),
        _match(row["version"], VERSION, "version"),
        digest,
        Placement(row["placement"]),
        tuple(sorted((role, _match(target, _MODULE_ID, "dependency module ID"))
                     for role, target in dependencies.items())),
        tuple(sorted(config.items())),
    )


def _selections(document, *, locked=False):
    _table(document, {"schema_version", "adapters"}, set(), "configuration")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise ValueError("Unsupported configuration schema version")
    rows = document["adapters"]
    if type(rows) is not dict or len(rows) > 64:
        raise ValueError("The configuration supports at most 64 adapters")
    selected = {}
    for module_id, row in rows.items():
        _match(module_id, _MODULE_ID, "module ID")
        if module_id.casefold() in selected:
            raise AdapterPlanError("duplicate", f"Duplicate module ID: {module_id}")
        selected[module_id.casefold()] = (module_id, _selection(row, locked=locked))
    return dict(selected.values())


def _config_matches(value, kind):
    if kind == "text":
        return type(value) is str and 0 < len(value.encode("utf-8")) <= 2048 and "\x00" not in value
    if kind == "integer":
        return type(value) is int and -(2**53 - 1) <= value <= 2**53 - 1
    if kind == "boolean":
        return type(value) is bool
    return type(value) is str and _CREDENTIAL.fullmatch(value) is not None


def _choose(module_id, selection, installed):
    matches = [item for item in installed
               if (item.manifest.package, item.manifest.source, item.manifest.version)
               == (selection.package, selection.source, selection.version)]
    if not matches:
        raise AdapterPlanError("package", f"{module_id}: the selected package and version are unavailable")
    if selection.sha256 is not None:
        matches = [item for item in matches if item.sha256 == selection.sha256]
        if not matches:
            raise AdapterPlanError("hash", f"{module_id}: the pinned ZIP hash is unavailable")
    if len(matches) != 1:
        raise AdapterPlanError("ambiguous", f"{module_id}: specify the exact ZIP hash")
    return matches[0]


def _plan_adapter(module_id, selection, installed):
    item = _choose(module_id, selection, installed)
    manifest = item.manifest
    schema, settings = dict(manifest.config), dict(selection.config)
    if settings.keys() - schema.keys():
        raise AdapterPlanError("config", f"{module_id}: unknown configuration field")
    for name, field in schema.items():
        if name not in settings:
            if field.required:
                raise AdapterPlanError("config", f"{module_id}: missing configuration field {name}")
        elif not _config_matches(settings[name], field.kind):
            raise AdapterPlanError("config", f"{module_id}: invalid configuration field {name}")
    if set(dict(selection.dependencies)) != set(dict(manifest.dependencies)):
        raise AdapterPlanError("dependency", f"{module_id}: dependency roles must match the manifest")
    for requirement in manifest.python_requirements:
        if requirement.when is not None and not settings.get(requirement.when, False):
            continue
        try:
            installed_version = version(requirement.name)
        except PackageNotFoundError:
            installed_version = None
        if installed_version != requirement.version:
            raise AdapterPlanError(
                "python_dependency", f"{module_id}: requires {requirement.name}=={requirement.version}",
            )
    contracts = tuple(provided.contract for provided in manifest.provides
                      if provided.when is None or settings.get(provided.when, False))
    planned = PlannedAdapter(module_id, item, selection, contracts)
    if planned.is_desktop and planned.placement != Placement.PROCESS:
        raise AdapterPlanError("placement", "Desktop requires process placement")
    return planned


def _order(planned, existing):
    names = {name: {contract.key for contract in row.contracts} for name, row in existing.items()}
    names.update((name, {contract.key for contract in row.contracts}) for name, row in planned.items())
    for name, row in planned.items():
        declared = dict(row.package.manifest.dependencies)
        for role, target in row.selection.dependencies:
            if target not in names or declared[role] not in names[target]:
                raise AdapterPlanError("dependency", f"{name}: {target} cannot provide the contract for {role}")
    ready, pending = set(existing), dict(planned)
    ordered = []
    while pending:
        layer = [name for name, row in sorted(pending.items()) if set(row.dependencies) <= ready]
        if not layer:
            raise AdapterPlanError("cycle", "The selected adapter dependencies contain a cycle")
        for name in layer:
            ordered.append(pending.pop(name))
        ready.update(layer)
    return tuple(ordered)


def plan_configuration(catalog, *, existing=(), last_successful=False):
    """Return a validated plan and diff without loading factories or writing ntk.lock."""
    try:
        lock_path = catalog.root / "ntk.lock"
        has_lock = lock_path.exists()
        if last_successful and not has_lock:
            raise AdapterPlanError("configuration", "A successful adapter lock is required")
        previous = _selections(_read(lock_path, _read_lock), locked=True) if has_lock else {}
        selected = previous if last_successful else _selections(_read(catalog.root / "ntk.toml", tomllib.loads))
    except AdapterPlanError:
        raise
    except (OSError, ValueError, TypeError) as error:
        raise AdapterPlanError("configuration", str(error)) from error
    base = {}
    reserved = {name.casefold() for name in selected}
    for advertised in existing:
        if not isinstance(advertised, ModuleAdvertisement):
            raise TypeError("Existing providers must be ModuleAdvertisement values")
        if advertised.module_id.casefold() in reserved:
            raise AdapterPlanError("duplicate", f"Duplicate module ID: {advertised.module_id}")
        base[advertised.module_id] = advertised
        reserved.add(advertised.module_id.casefold())
    installed, _ = catalog.refresh()
    planned = {name: _plan_adapter(name, selection, installed) for name, selection in selected.items()}
    ordered = _order(planned, base)
    result = AdapterPlan(
        ordered,
        tuple(sorted(selected.keys() - previous.keys())),
        tuple(sorted(name for name in selected.keys() & previous.keys()
                     if planned[name].selection.as_dict(planned[name].package.sha256) != previous[name].as_dict())),
        tuple(sorted(previous.keys() - selected.keys())),
    )
    result.lock_bytes()
    return result
