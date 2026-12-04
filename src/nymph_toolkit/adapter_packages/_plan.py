"""Resolve a user-selected adapter composition before starting a Runtime."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass, replace
from importlib.metadata import PackageNotFoundError, version
import json
import math
import re

from nymph_toolkit.contracts import ModuleAdvertisement, Placement
from nymph_toolkit.adapter_support import credential_reference_name
from ._archive import AdapterPackage
from ._manifest import VERSION, _NAME, _PACKAGE, _match, _table
from ._state_files import encode_state, read_configuration, read_prepared, read_state, release_origin
from ._update_settings import interface, update_policies, version_parts

_MODULE_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_CREDENTIAL = re.compile(r"credential:[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")


def _thaw_config(config):
    return {name: list(value) if type(value) is tuple else value for name, value in config}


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
    origin: tuple[str, str] | None = None

    def as_dict(self, digest=None):
        result = {
            "package": self.package, "source": self.source, "version": self.version,
            "sha256": self.sha256 if digest is None else digest,
            "placement": self.placement.value, "update": "manual",
            "dependencies": dict(self.dependencies), "config": _thaw_config(self.config),
        }
        if self.origin is not None:
            result["origin"] = dict(zip(("repository", "release"), self.origin, strict=True))
        return result

    def with_update(self, choice):
        return replace(self, version=choice.version, sha256=choice.sha256, origin=(choice.repository, choice.release))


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
        return _thaw_config(self.selection.config) | dict(self.selection.dependencies)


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
        try:
            return encode_state(self.lock_payload())
        except ValueError as error:
            raise AdapterPlanError("configuration", str(error)) from error


def _selection(row, *, locked):
    required = {"package", "source", "version", "placement"}
    optional = {"sha256", "update", "dependencies", "config"}
    if locked:
        optional.add("origin")
    _table(row, required, optional, "adapter configuration")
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
        tuple(sorted((name, tuple(value) if type(value) is list else value) for name, value in config.items())),
        release_origin(row["origin"]) if "origin" in row else None,
    )


def _selections(document, *, locked=False):
    optional = set() if locked else {"sources", "updates"}
    _table(document, {"schema_version", "adapters"}, optional, "configuration")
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


def _configured(root):
    document, digest = read_configuration(root)
    selected = _selections(document)
    return selected, update_policies(document, selected), digest


def _config_matches(value, kind):
    if kind == "text":
        return type(value) is str and 0 < len(value.encode("utf-8")) <= 2048 and "\x00" not in value
    if kind == "text_list":
        return type(value) is tuple and 1 <= len(value) <= 32 and all(_config_matches(item, "text") for item in value)
    if kind == "integer":
        return type(value) is int and -(2**53 - 1) <= value <= 2**53 - 1
    if kind == "boolean":
        return type(value) is bool
    if kind == "json":
        try:
            count = 0

            def visit(item, depth, ancestors):
                nonlocal count
                if depth > 16:
                    raise ValueError("JSON configuration exceeds its depth limit")
                count += 1
                if count > 4096:
                    raise ValueError("JSON configuration exceeds its value limit")
                if type(item) is dict:
                    identity = id(item)
                    if identity in ancestors or any(type(key) is not str for key in item):
                        raise ValueError("Invalid JSON object")
                    ancestors.add(identity)
                    try:
                        for child in item.values():
                            visit(child, depth + 1, ancestors)
                    finally:
                        ancestors.remove(identity)
                elif type(item) in (list, tuple):
                    identity = id(item)
                    if identity in ancestors:
                        raise ValueError("Cyclic JSON array")
                    ancestors.add(identity)
                    try:
                        for child in item:
                            visit(child, depth + 1, ancestors)
                    finally:
                        ancestors.remove(identity)
                elif type(item) is str:
                    item.encode("utf-8")
                elif type(item) is float:
                    if not math.isfinite(item):
                        raise ValueError("JSON numbers must be finite")
                elif item is not None and type(item) not in (int, bool):
                    raise ValueError("Unsupported JSON configuration value")

            visit(value, 1, set())

            def thaw(item):
                if type(item) is dict:
                    return {key: thaw(child) for key, child in item.items()}
                if type(item) in (list, tuple):
                    return [thaw(child) for child in item]
                return item

            encoded = json.dumps(
                thaw(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
            return len(encoded) <= 32768
        except (ValueError, TypeError, OverflowError, RecursionError, UnicodeEncodeError):
            return False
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
        elif field.kind == "credential_ref" and field.label is not None:
            try:
                credential_reference_name(settings[name])
            except ValueError as error:
                raise AdapterPlanError("config", f"{module_id}: invalid credential reference for {name}") from error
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
    return PlannedAdapter(module_id, item, selection, contracts)


def _order(planned, existing):
    names = {name: {contract.key for contract in row.contracts} for name, row in existing.items()}
    names.update((name, {contract.key for contract in row.contracts}) for name, row in planned.items())
    for name, row in planned.items():
        dependencies = dict(row.selection.dependencies)
        manifest = row.package.manifest
        for role, key in manifest.dependencies + manifest.additional_dependencies:
            target = dependencies[role]
            if target not in names or key not in names[target]:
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


def _apply_prepared(selected, policies, prepared, installed):
    resolved = dict(selected)
    for name, choice in prepared.items():
        policy = policies.get(name)
        authored = selected.get(name)
        if (policy is None or authored is None or authored.sha256 is not None
                or policy.repository != choice.repository
                or not version_parts(authored.version) < version_parts(choice.version) < version_parts(policy.before)):
            raise AdapterPlanError("prepared_update", f"{name}: prepared selection exceeds the current update policy")
        chosen = authored.with_update(choice)
        baseline = _choose(name, authored, installed)
        target = _choose(name, chosen, installed)
        if interface(baseline.manifest) != interface(target.manifest):
            raise AdapterPlanError("prepared_update", f"{name}: prepared ZIP no longer matches the baseline interface")
        resolved[name] = chosen
    return resolved


def plan_configuration(catalog, *, existing=(), last_successful=False):
    """Return a validated plan and diff without loading factories or writing ntk.lock."""
    try:
        lock_path = catalog.root / "ntk.lock"
        has_lock = lock_path.exists()
        if last_successful and not has_lock:
            raise AdapterPlanError("configuration", "A successful adapter lock is required")
        previous = _selections(read_state(lock_path), locked=True) if has_lock else {}
        prepared, policies = {}, {}
        if last_successful:
            selected = previous
        else:
            selected, policies, digest = _configured(catalog.root)
            prepared = read_prepared(catalog.root, digest)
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
    selected = _apply_prepared(selected, policies, prepared, installed)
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
