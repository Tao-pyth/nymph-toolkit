"""Prepare verified compatible updates without changing the authored or running configuration."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
import tomllib
import zipfile

from ._archive import MAX_ZIP_BYTES, _inspect
from ._plan import AdapterPlanError, _choose, _read, _selections
from ._release_index import fetch_public, public_adapters, release_asset_url
from ._update_settings import update_policies, version_parts

_DOWNLOAD_LIMIT = 3
_UPDATE_ERRORS = (OSError, HTTPException, ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError)


@dataclass(frozen=True)
class AdapterUpdate:
    module_id: str
    status: str
    version: str
    sha256: str | None = None
    repository: str | None = None
    release: str | None = None
    details: tuple[str, ...] = ()


def _interface(manifest):
    provided = {
        row.contract.key: (row.when, frozenset(row.contract.operations))
        for row in manifest.provides
    }
    return manifest.factory, provided, dict(manifest.dependencies), dict(manifest.config), frozenset(manifest.python_requirements)


def _version_group(rows):
    result = {}
    for row in rows:
        groups = result.setdefault(row.version, {})
        identity = (row.sha256, frozenset(row.ntk), row.data_format, row.migration)
        groups.setdefault(identity, row)
    return {version: tuple(group.values()) for version, group in result.items()}


def _download(reader, repository, candidate):
    snapshot = reader(release_asset_url(repository, candidate.tag, candidate.asset), MAX_ZIP_BYTES)
    if type(snapshot) is not bytes or len(snapshot) > MAX_ZIP_BYTES:
        raise ValueError("Published ZIP exceeds its size limit")
    if sha256(snapshot).hexdigest() != candidate.sha256:
        raise ValueError("Published ZIP SHA-256 differs from the index")
    return snapshot


def _prepare(catalog, module_id, selection, policy, base, releases, reader):
    versions = _version_group(row for row in releases if row.package == selection.package)
    baseline = versions.get(base.manifest.version, ())
    if (len(baseline) != 1 or baseline[0].sha256 != base.sha256 or baseline[0].migration
            or frozenset(baseline[0].ntk) != frozenset(base.manifest.ntk)):
        return AdapterUpdate(module_id, "review", base.manifest.version, repository=policy.repository,
                             details=("The exact installed ZIP has no unambiguous compatible baseline in this source",))
    versions_after = sorted(
        (v for v in versions if version_parts(base.manifest.version) < version_parts(v) < version_parts(policy.before)),
        key=version_parts, reverse=True,
    )
    interface = _interface(base.manifest)
    details = []
    attempts = 0
    for target in versions_after:
        published = versions[target]
        if len(published) != 1:
            details.append(f"{target}: ambiguous published version")
            continue
        candidate = published[0]
        if catalog.environment.ntk not in candidate.ntk:
            details.append(f"{target}: incompatible NTK version")
            continue
        if candidate.migration or candidate.data_format != baseline[0].data_format:
            details.append(f"{target}: migration or changed data format requires review")
            continue
        if attempts == _DOWNLOAD_LIMIT:
            details.append("Candidate download limit reached")
            break
        attempts += 1
        try:
            snapshot = _download(reader, policy.repository, candidate)
            with zipfile.ZipFile(BytesIO(snapshot)) as archive:
                manifest, _ = _inspect(archive)
            if ((manifest.package, manifest.version, manifest.source) != (selection.package, target, selection.source)
                    or frozenset(manifest.ntk) != frozenset(candidate.ntk)):
                raise ValueError("Published ZIP declaration differs from the index or configured source label")
            if manifest.incompatibilities(catalog.environment):
                details.append(f"{target}: incompatible Python or OS")
                continue
            if _interface(manifest) != interface:
                details.append(f"{target}: changed factory, contract, configuration or dependencies require review")
                continue
            installed = catalog._install_snapshot(snapshot)
        except _UPDATE_ERRORS as error:
            details.append(f"{target}: {error}")
            return AdapterUpdate(module_id, "failed", base.manifest.version, repository=policy.repository,
                                 release=candidate.tag, details=tuple(details))
        return AdapterUpdate(module_id, "prepared", target, installed.sha256, policy.repository,
                             candidate.tag, tuple(details))
    return AdapterUpdate(module_id, "review" if details else "unchanged", base.manifest.version,
                         repository=policy.repository, details=tuple(details))


def prepare_updates(catalog, *, reader=fetch_public):
    """Fetch and prepare opted-in ZIPs. An explicit SHA-256 pin always wins."""
    try:
        document = _read(catalog.root / "ntk.toml", tomllib.loads)
        selected = _selections(document)
        policies = update_policies(document, selected)
    except (OSError, ValueError, TypeError) as error:
        raise AdapterPlanError("configuration", str(error)) from error
    installed = catalog.refresh()[0] if any(selected[name].sha256 is None for name in policies) else ()
    sources = {}
    outcomes = []
    for module_id, selection in sorted(selected.items()):
        if module_id not in policies or selection.sha256 is not None:
            status = "pinned" if selection.sha256 is not None else "manual"
            outcomes.append(AdapterUpdate(module_id, status, selection.version, selection.sha256))
            continue
        policy = policies[module_id]
        try:
            base = _choose(module_id, selection, installed)
            if policy.repository not in sources:
                try:
                    sources[policy.repository] = public_adapters(policy.repository, reader)
                except _UPDATE_ERRORS as error:
                    sources[policy.repository] = error
            releases = sources[policy.repository]
            if isinstance(releases, Exception):
                raise releases
            result = _prepare(catalog, module_id, selection, policy, base, releases, reader)
        except _UPDATE_ERRORS as error:
            result = AdapterUpdate(module_id, "failed", selection.version, repository=policy.repository,
                                   details=(str(error),))
        outcomes.append(result)
    return tuple(outcomes)
