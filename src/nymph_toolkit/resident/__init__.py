"""Windows resident ownership and durable Runtime lifecycle records."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import os
from pathlib import Path

from nymph_toolkit.contracts import RuntimeFailure, RuntimeState, RuntimeStateError
from nymph_toolkit.diagnostics import BrowserLauncher
from ._journal import ResidentStartBlocked, RunJournal, require_start
from ._lease import ResidentBusy, acquire_lease

__all__ = ["ResidentBusy", "ResidentHost", "ResidentStartBlocked"]


class ResidentHost:
    """Own one local Windows profile until its Runtime has settled."""

    def __init__(self, state_directory, launcher_factory):
        path = Path(state_directory)
        if not path.is_absolute() or not callable(launcher_factory):
            raise ValueError("ResidentHost requires an absolute directory and a launcher factory")
        self.directory = path.resolve()
        self._factory = launcher_factory
        self._journal = RunJournal(self.directory / "runs.db")
        self._control = asyncio.Lock()
        self._lease = self._launcher = self._watch = self._closing = None
        self._acknowledge = None

    async def __aenter__(self):
        if self._lease is not None or self._closing is not None:
            raise RuntimeError("ResidentHost is already active or closed")
        if os.name != "nt":
            raise OSError("Resident Runtime ownership requires Windows")
        self.directory.mkdir(parents=True, exist_ok=True)
        handle = acquire_lease(self.directory / "owner.lock")
        try:
            self._journal.initialize()
        except BaseException:
            handle.close()
            raise
        self._lease = handle
        return self

    def status(self):
        """Read the latest durable run and this owner's diagnostic delivery state."""
        session = None if self._launcher is None else self._launcher.diagnostics
        if session is None or session._process is None:
            delivery = "stopped"
        else:
            delivery = "available" if session.url is not None else "disconnected"
        return {"run": self._journal.latest(), "delivery": delivery,
                "url": None if session is None else session.url}

    async def start(self, *, acknowledge=None):
        """Start after checking the most recent verified lifecycle record."""
        async with self._control:
            if self._lease is None or self._closing is not None or self._launcher is not None:
                raise RuntimeError("ResidentHost cannot start a new launcher")
            require_start(self._journal.latest(), acknowledge)
            launcher = self._factory()
            if (not isinstance(launcher, BrowserLauncher) or launcher.runtime.state != RuntimeState.NEW
                    or launcher.diagnostics._current is None or launcher._resident_owner is not None):
                raise ValueError("ResidentHost requires a new reconnectable BrowserLauncher")
            self._launcher, self._acknowledge = launcher, acknowledge
            launcher._resident_owner = self
            await launcher._start_owned_runtime()
            return launcher

    async def _start_runtime(self, runtime, run_id):
        self._journal.begin(run_id, os.getpid(), self._acknowledge)
        self._acknowledge = None
        try:
            await runtime.start()
        except RuntimeFailure:
            self._journal.change(run_id, "failed")
            raise
        except RuntimeStateError:
            self._journal.change(run_id, "stopped" if runtime.state == RuntimeState.STOPPED else "failed")
            raise
        except asyncio.CancelledError:
            try:
                await runtime.stop()
            except RuntimeFailure:
                self._journal.change(run_id, "failed")
            else:
                self._journal.change(run_id, "stopped")
            raise
        try:
            self._journal.change(run_id, "running")
        except BaseException:
            await runtime.stop()
            raise
        self._watch = (runtime, asyncio.create_task(self._record_result(runtime, run_id), name="ntk-resident-result"))

    async def _record_result(self, runtime, run_id):
        try:
            await runtime.wait()
        except RuntimeFailure:
            self._journal.change(run_id, "failed")
        else:
            self._journal.change(run_id, "stopped")

    async def _wait_runtime(self, runtime):
        if self._watch is not None and self._watch[0] is runtime:
            _, task = self._watch
            await asyncio.shield(task)
            self._watch = None

    async def close(self):
        if self._closing is None:
            self._closing = asyncio.create_task(self._close(), name="ntk-resident-close")
        cancelled = False
        while not self._closing.done():
            try:
                await asyncio.shield(self._closing)
            except asyncio.CancelledError:
                cancelled = True
            except Exception:
                break
        if cancelled:
            if not self._closing.cancelled():
                self._closing.exception()
            raise asyncio.CancelledError
        self._closing.result()

    async def _close(self):
        async with self._control:
            try:
                if self._launcher is not None:
                    await self._launcher.close()
            finally:
                if self._lease is not None:
                    self._lease.close()
                    self._lease = None

    async def __aexit__(self, exc_type, exc, traceback):
        try:
            await self.close()
        except RuntimeFailure:
            if not isinstance(exc, RuntimeFailure):
                raise
