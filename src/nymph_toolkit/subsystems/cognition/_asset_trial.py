"""MC-01: explicit in-memory conversion of a fixed set of synthetic records."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from graphlib import TopologicalSorter
from types import MappingProxyType

from ._assets import Asset, AssetRef, Provenance, check_references


@dataclass(frozen=True)
class LegacyRecord:
    ref: AssetRef
    dependencies: tuple[AssetRef, ...]
    payload: str
    # None means the original source was withheld in this exercise.
    provenance: Provenance | None

    def __post_init__(self):
        check_references(self.ref, self.dependencies)
        if not isinstance(self.payload, str):
            raise ValueError("Invalid synthetic record")
        if self.provenance is not None and not isinstance(self.provenance, Provenance):
            raise ValueError("Invalid synthetic provenance")


@dataclass(frozen=True)
class ConvertedRecord(Asset):
    payload: str


def _reachable(starts, edges):
    pending = list(starts)
    seen = set()
    while pending:
        ref = pending.pop()
        if ref not in seen:
            seen.add(ref)
            pending.extend(edges.get(ref, ()))
    return seen


def _plan(records):
    dependencies = {ref: row.dependencies for ref, row in records.items()}
    dependents = {ref: set() for ref in records}
    held = {}
    for ref, row in records.items():
        for dep in row.dependencies:
            if dep in records:
                dependents[dep].add(ref)
        # Start one edge away. Converging paths alone cannot reach the origin.
        if ref in _reachable(row.dependencies, dependencies):
            held[ref] = "cycle"
        elif row.provenance is None:
            held[ref] = "missing source"
        elif any(dep not in records for dep in row.dependencies):
            held[ref] = "missing revision"

    for ref in _reachable(held, dependents):
        held.setdefault(ref, "blocked dependency")

    # Only eligible records can join a retry group. Never pull in a blocked
    # dependent through a shared prerequisite.
    ready = {ref: deps for ref, deps in dependencies.items() if ref not in held}
    neighbors = {ref: set(deps) | (dependents[ref] - held.keys()) for ref, deps in ready.items()}
    order = tuple(TopologicalSorter(ready).static_order())
    groups = {}
    for ref in order:
        if ref not in groups:
            members = _reachable((ref,), neighbors)
            group = tuple(key for key in order if key in members)
            groups.update(dict.fromkeys(group, group))
    return held, groups


class SyntheticTrial:
    """One immutable input snapshot and a separate, process-local result per group."""

    def __init__(self, rows: tuple[LegacyRecord, ...]):
        records = {row.ref: row for row in rows}
        if len(records) != len(rows):
            raise ValueError("Ambiguous asset revision")
        self._records = MappingProxyType(records)
        held, self._groups = _plan(records)
        self.held = MappingProxyType(held)
        self._committed = {}

    def read_legacy(self, ref: AssetRef) -> LegacyRecord:
        return self._records[ref]

    def lookup(self, ref: AssetRef) -> tuple[ConvertedRecord, ...] | None:
        """Reconcile an unknown response without starting a conversion."""
        return self._committed.get(self._groups.get(ref))

    def _convert(self, ref: AssetRef) -> ConvertedRecord:
        row = self.read_legacy(ref)
        if row.provenance is None:
            raise ValueError("missing source")
        return ConvertedRecord(ref, row.provenance, row.dependencies, row.payload)

    def commit(self, ref: AssetRef) -> tuple[ConvertedRecord, ...]:
        if ref in self.held:
            raise ValueError(self.held[ref])
        group = self._groups[ref]
        if group not in self._committed:
            # An exception during staging leaves the entire group unpublished.
            staged = tuple(self._convert(key) for key in group)
            self._committed[group] = staged
        return self._committed[group]
