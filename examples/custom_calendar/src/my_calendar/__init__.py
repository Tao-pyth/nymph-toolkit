"""A small, offline schedule reader for the adapter ZIP authoring example."""

# SPDX-License-Identifier: Apache-2.0
import asyncio

from nymph_toolkit.contracts import ContractKey, OperatingState, Usage

_KEY = ContractKey("my.calendar.read", "1")


class _Calendar:
    def __init__(self, context):
        self.core = context.core
        # Registration belongs to the factory phase. Core matches this key and
        # operation to adapter.toml before making the module available.
        context.provide(_KEY, {"list_schedule": self.list_schedule})

    async def start(self):
        """Publish availability after the example's configuration has been checked."""
        usage = Usage(OperatingState.RUNNING, True, 0, 1)
        await self.core.publish_usage(usage, contracts={_KEY: usage})

    async def list_schedule(self):
        """Return the fixed UTC schedule as a new JSON value for each caller."""
        # An author can substitute their data source here. Keep the declared
        # asynchronous operation and JSON result compatible for existing clients.
        return {"time_zone": "UTC", "entries": ["09:00"]}

    async def run(self):
        """Wait for the Runtime's shutdown signal without owning a background task."""
        await asyncio.Event().wait()

    async def stop(self):
        """Finish shutdown; the in-memory reader owns no files or connections."""
        # A reader that opens a data source in start must also release it on
        # partial-start failure and after its last accepted operation at stop.


def factory(context, config):
    """Register an unstarted reader on the Core context; reject settings other than UTC."""
    if config != {"time_zone": "UTC"}:
        raise ValueError("The example schedule uses UTC")
    return _Calendar(context)
