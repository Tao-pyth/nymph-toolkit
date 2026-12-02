"""A minimal persistent Memory Subsystem; factory is the public lifecycle entry."""

# SPDX-License-Identifier: Apache-2.0
import asyncio

from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, OperatingState, RuntimeService, Usage
from nymph_toolkit.contracts.memory import MEMORY_KEY, MEMORY_SEARCH_KEY
from ._search import normalize_concepts
from ._store import Store

__all__ = ["factory"]


class _Memory:
    def __init__(self, context, config):
        if (type(config) is not dict or "path" not in config or config.keys() - {"path", "enable_search"}
                or type(config.get("enable_search", False)) is not bool):
            raise ValueError("Memory config requires an absolute path, with optional enable_search")
        if context.settings.max_frame_bytes < 65536:
            raise ValueError("Memory requires max_frame_bytes >= 65536")
        self.context = context
        self.store = Store(config["path"], self._usage)
        self.enable_search = config.get("enable_search", False)
        context.provide(MEMORY_KEY, {"put": self.put, "get": self.get, "query": self.query})
        if self.enable_search:
            context.provide(MEMORY_SEARCH_KEY, {"search": self.search})

    async def _usage(self, active):
        usage = Usage(OperatingState.RUNNING, True, active, 1)
        contracts = {MEMORY_KEY: usage}
        if self.enable_search:
            contracts[MEMORY_SEARCH_KEY] = usage
        await self.context.core.publish_usage(usage, contracts=contracts)

    async def start(self):
        await self.store.start()
        await self._usage(0)

    async def run(self):
        await asyncio.Event().wait()

    async def stop(self):
        await self.store.stop()
        # Core owns the final stopped state; no control RPC after teardown.

    async def put(self, record):
        return await self.store.execute("put", record)

    async def get(self, record_id):
        return await self.store.execute("get", record_id)

    async def query(self, *, kind=None, source_kind=None, after=0, limit=8):
        return await self.store.execute("query", kind, source_kind, after, limit)

    async def search(self, concepts, *, kind=None, source_kind=None, limit=8):
        try:
            phrases = normalize_concepts(concepts)
        except ValueError as error:
            return OperationFailure("memory.invalid", str(error))
        return await self.store.execute("search", phrases, kind, source_kind, limit)


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _Memory(context, config)
