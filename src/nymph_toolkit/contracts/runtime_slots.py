"""Optional Runtime-wide admission for providers of the same contract."""

# SPDX-License-Identifier: Apache-2.0
from typing import Protocol, runtime_checkable

from .connections import ContractKey


@runtime_checkable
class RuntimeSlots(Protocol):
    """Optional context.runtime_slots capability, available in both placements.

    Providers agree on a positive limit for their advertised contract. Each
    accepted token occupies one slot until this Runtime stops. Management
    calls can fail like other Core requests. After an uncertain claim, query
    owns with the same token before exposing or discarding the prepared result.
    """

    async def available(self, contract: ContractKey, limit: int) -> bool:
        """Return a snapshot of free capacity. Concurrent callers can race."""
        ...

    async def claim(self, contract: ContractKey, limit: int, token: str) -> bool:
        """Atomically acquire one slot, or return False when full.

        A nonempty opaque token belongs to the calling provider. Repeating an
        accepted token returns True without charging another slot.
        """
        ...

    async def owns(self, contract: ContractKey, limit: int, token: str) -> bool:
        """Check this provider's token after an uncertain reply, without acquiring."""
        ...
