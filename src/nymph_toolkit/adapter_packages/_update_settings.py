"""Validate the optional source and update policy tables in a composition."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
import re

from ._manifest import VERSION, _NAME, _match, _table

_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,78}\Z")


def version_parts(value):
    return tuple(map(int, value.split(".")))


def interface(manifest):
    provided = {
        row.contract.key: (row.when, frozenset(row.contract.operations))
        for row in manifest.provides
    }
    return (manifest.factory, provided, dict(manifest.dependencies), frozenset(manifest.additional_dependencies), dict(manifest.config),
            frozenset(manifest.python_requirements))


@dataclass(frozen=True)
class UpdatePolicy:
    repository: str
    before: str


def update_policies(document, selected):
    sources = document.get("sources", {})
    updates = document.get("updates", {})
    if type(sources) is not dict or len(sources) > 16 or type(updates) is not dict or len(updates) > 8:
        raise ValueError("At most 16 update sources and 8 opted-in adapters are supported")
    repositories = {}
    for alias, row in sources.items():
        _match(alias, _NAME, "update source alias")
        _table(row, {"repository"}, set(), "update source")
        repositories[alias] = _match(row["repository"], _REPOSITORY, "GitHub repository")
    policies = {}
    for module_id, row in updates.items():
        _table(row, {"source", "policy", "before"}, set(), "update policy")
        alias = _match(row["source"], _NAME, "update source alias")
        before = _match(row["before"], VERSION, "exclusive update bound")
        if module_id not in selected or alias not in repositories or row["policy"] != "auto-compatible":
            raise ValueError("An update must opt in an existing module using a registered source")
        if version_parts(before) <= version_parts(selected[module_id].version):
            raise ValueError("The exclusive update bound must be above the selected version")
        policies[module_id] = UpdatePolicy(repositories[alias], before)
    return policies
