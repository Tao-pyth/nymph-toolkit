"""MC-01 internal synthetic assets. Higher layers are only referenced by AssetRef."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
import re

from ._model import SOURCES, identifier


@dataclass(frozen=True)
class AssetRef:
    asset_id: str
    revision: int

    def __post_init__(self):
        identifier(self.asset_id)
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("A reference requires an explicit nonnegative revision")


@dataclass(frozen=True)
class Provenance:
    record_id: str
    fingerprint: str
    source_kind: str
    source: str
    # Keep the original synthetic teacher decisions and receipts verbatim.
    reviews: tuple[str, ...] = ()

    def __post_init__(self):
        identifier(self.record_id)
        if not isinstance(self.fingerprint, str) or not re.fullmatch("[0-9a-f]{64}", self.fingerprint):
            raise ValueError("Invalid evidence fingerprint")
        if self.source_kind not in SOURCES or not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Missing or invalid source")
        if not isinstance(self.reviews, tuple) or not all(isinstance(row, str) for row in self.reviews):
            raise ValueError("Expected immutable review records")


def check_references(ref: AssetRef, dependencies: tuple[AssetRef, ...]) -> None:
    if not isinstance(ref, AssetRef) or not isinstance(dependencies, tuple):
        raise ValueError("Expected an asset reference and immutable dependencies")
    if not all(isinstance(dep, AssetRef) for dep in dependencies):
        raise ValueError("Every dependency must specify an asset and revision")


@dataclass(frozen=True)
class Asset:
    ref: AssetRef
    provenance: Provenance
    dependencies: tuple[AssetRef, ...]

    def __post_init__(self):
        check_references(self.ref, self.dependencies)
        if not isinstance(self.provenance, Provenance):
            raise ValueError("Asset provenance required")


@dataclass(frozen=True)
class ObservationRecord(Asset):
    """L0: reference the source, without copying its contents."""

    observed_at: str

    def __post_init__(self):
        super().__post_init__()
        if not isinstance(self.observed_at, str) or not self.observed_at.strip():
            raise ValueError("Missing observation time")


@dataclass(frozen=True)
class ExperienceSpan(Asset):
    """L1: offsets in the synthetic observation, with an explicit unit."""

    observation: AssetRef
    start: int
    stop: int
    unit: str

    def __post_init__(self):
        super().__post_init__()
        if self.observation not in self.dependencies:
            raise ValueError("Missing observation dependency")
        if type(self.start) is not int or type(self.stop) is not int or not 0 <= self.start < self.stop:
            raise ValueError("Expected a nonempty half-open span")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError("Missing span unit")


@dataclass(frozen=True)
class FeatureOccurrence(Asset):
    """L2: a supplied language feature on a specific span."""

    span: AssetRef
    value: str

    def __post_init__(self):
        super().__post_init__()
        if self.span not in self.dependencies:
            raise ValueError("Missing span dependency")
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("Missing feature value")
