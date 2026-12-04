"""Runtime-lifetime admission shared by local and child-process providers."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit.contracts import ProtocolError


class SlotClient:
    def __init__(self, core):
        self._request = core._request

    async def available(self, contract, limit):
        return await self._request("runtime_slot", (contract, limit, "available", None))

    async def claim(self, contract, limit, token):
        return await self._request("runtime_slot", (contract, limit, "claim", token))

    async def owns(self, contract, limit, token):
        return await self._request("runtime_slot", (contract, limit, "owns", token))


class RuntimeSlotLedger:
    def __init__(self):
        self.pools = {}

    def apply(self, service, contract, limit, operation, token):
        if contract not in (spec.key for spec in service.advertisement.contracts):
            raise ProtocolError("Runtime slots require an advertised contract")
        if type(limit) is not int or limit < 1:
            raise ProtocolError("Invalid runtime slot limit")
        if operation not in ("available", "claim", "owns"):
            raise ProtocolError("Unknown runtime slot operation")
        if operation != "available" and (type(token) is not str or not token):
            raise ProtocolError("A nonempty slot token is required")
        capacity, owners = self.pools.setdefault(contract, (limit, set()))
        if limit != capacity:
            raise ProtocolError("Providers of one contract must agree on its runtime limit")
        if operation == "available":
            return len(owners) < capacity
        owner = service.generation, token
        if operation == "owns":
            return owner in owners
        # All management channels run on the parent's event loop. No await
        # separates the capacity decision from recording the winner.
        if owner in owners:
            return True
        if len(owners) >= capacity:
            return False
        owners.add(owner)
        return True
