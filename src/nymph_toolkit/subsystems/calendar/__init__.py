"""Optional durable local calendar through the public Core lifecycle."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import sqlite3

from nymph_toolkit.contracts import (
    ModuleContextProtocol, OperationFailure, OperatingState, RuntimeService,
    TemporaryUnavailable, Usage,
)
from nymph_toolkit.contracts.calendar import CALENDAR_READ_KEY, CALENDAR_WRITE_KEY
from ._store import Store, query_window, registration

__all__ = ["factory"]


class _Calendar:
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"path"}:
            raise ValueError("Calendar requires a single absolute path")
        if context.settings.max_frame_bytes < 65536:
            raise ValueError("Calendar requires max_frame_bytes >= 65536")
        self.context = context
        self.store = Store(config["path"])
        self.started = self.ready = self.closing = False
        self.active = self.stop_task = None
        # Advertising separate operations lets a Nymph request only the read
        # contract. SQLite initialization belongs to start, after registration.
        context.provide(CALENDAR_READ_KEY, {"query": self.query})
        context.provide(CALENDAR_WRITE_KEY, {"register": self.register})

    async def _usage(self, active):
        usage = Usage(OperatingState.RUNNING, True, active, 1)
        await self.context.core.publish_usage(
            usage, contracts={CALENDAR_READ_KEY: usage, CALENDAR_WRITE_KEY: usage},
        )

    async def start(self):
        if self.started or self.closing:
            raise RuntimeError("Calendar cannot be started twice")
        self.started = True
        task = self.active = asyncio.create_task(asyncio.to_thread(self.store.initialize))
        task.add_done_callback(self._completed)
        await asyncio.shield(task)
        if self.closing:
            raise RuntimeError("Calendar was stopped during startup")
        await self._usage(0)
        self.ready = not self.closing

    async def run(self):
        try:
            await asyncio.Event().wait()
        finally:
            self.ready = False
            self.closing = True

    async def register(self, schedule_id, *, start, end):
        try:
            args = registration(schedule_id, start, end)
        except (ValueError, TypeError, OverflowError) as error:
            return OperationFailure("calendar.invalid", str(error))
        return await self._submit(self.store.register, *args)

    async def query(self, start, end, *, after=0, limit=32):
        try:
            args = query_window(start, end, after, limit)
        except (ValueError, TypeError, OverflowError) as error:
            return OperationFailure("calendar.invalid", str(error))
        return await self._submit(self.store.query, *args)

    async def _submit(self, operation, *args):
        if not self.ready or self.closing or self.active is not None:
            return TemporaryUnavailable("Calendar is stopped or processing another operation")
        task = self.active = asyncio.create_task(self._execute(operation, *args))
        task.add_done_callback(self._completed)
        # A caller can abandon its wait while the SQLite transaction commits.
        # Keep ownership of the task so stop can drain it and the caller can query.
        return await asyncio.shield(task)

    def _completed(self, task):
        self.active = None
        if not task.cancelled():
            task.exception()

    async def _execute(self, operation, *args):
        await self._usage(1)
        try:
            return await asyncio.to_thread(operation, *args)
        except sqlite3.Error:
            return OperationFailure("calendar.storage", "Calendar storage could not complete the operation")
        finally:
            if self.ready and not self.closing:
                await self._usage(0)

    async def stop(self):
        self.ready = False
        self.closing = True
        if self.stop_task is None:
            self.stop_task = asyncio.create_task(self._drain())
        await asyncio.shield(self.stop_task)

    async def _drain(self):
        if self.active is not None:
            await asyncio.gather(self.active, return_exceptions=True)


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register calendar query and registration and return the unstarted service.

    Pass Core's context with a frame size of at least 65536 and a single path
    setting for a dedicated absolute SQLite filename. Invalid settings raise
    ValueError. Start validates the existing database or initializes an empty
    one. Requests return a record, a page, or a typed failure. Stop ends
    admission and waits for an outstanding database operation to finish.
    """
    return _Calendar(context, config)
