"""Read-only, consent-scoped Desktop Adapter."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path
import sqlite3
import time

from nymph_toolkit.contracts import ModuleContextProtocol, OperatingState, RuntimeService, Usage
from nymph_toolkit.contracts.desktop import DESKTOP_KEY
from . import windows
from ._history import History
from .permissions import connect, grants, transaction

__all__ = ["factory"]


class Desktop:
    def __init__(self, context, config, backend=windows):
        if (set(config) != {"policy", "run_id"} or not Path(config["policy"]).is_absolute()
                or context.settings.max_frame_bytes < 65536):
            raise ValueError("Desktop requires an absolute policy path, run ID and frames >= 65536")
        self.context = context
        self.backend = backend
        self.path = Path(config["policy"]).resolve()
        self.history = History(context, config["run_id"])
        self.lease = self.db = self.notifications = None
        self.guard = asyncio.Lock()
        self.revision = -1
        self.allowed = {}
        self._expired_tokens = set()
        self.state = "unavailable"
        self.next_presence = self.next_foreground = 0
        context.provide(DESKTOP_KEY, {"status": self.status, "snapshot": self.snapshot,
                                      "read_events": self.read_events})

    async def start(self):
        if not self.backend.supported():
            raise OSError("unsupported: Desktop requires Windows 11 x64")
        if self.backend.elevated():
            raise PermissionError("Start Desktop with a standard user token")
        try:
            # A separate, transaction-only lease survives neither process exit nor a crash.
            self.lease = sqlite3.connect(str(self.path) + ".owner", timeout=0)
            self.lease.execute("BEGIN EXCLUSIVE")
            self.db = connect(self.path)
            with self._policy():
                self.db.execute("UPDATE policy SET owner=?", (self.context.generation,))
                self._refresh()
            usage = Usage(OperatingState.RUNNING, True, 0, 1)
            await self.context.core.publish_usage(usage, contracts={DESKTOP_KEY: usage})
        except BaseException:
            await self.stop()
            raise

    def _pause(self):
        self.history.reset()
        self.next_presence = self.next_foreground = 0
        self.state = "unavailable"

    def _clear(self):
        self._pause()
        self.allowed = {}
        self.revision = -1
        if self.notifications is not None:
            self.notifications.stop()
            self.notifications = None

    def _note_expiry(self, now):
        expired = {g.token for g in self.allowed.values() if g.until is not None and g.until <= now}
        self._expired_tokens.update(expired)
        return bool(expired)

    @contextmanager
    def _policy(self):
        # A worker may have seen the deadline before UTC moved back. Remove
        # only those grants, never a replacement for the same app and scope.
        with transaction(self.db):
            if self._expired_tokens:
                self.db.executemany("DELETE FROM grants WHERE token=?",
                                    ((token,) for token in self._expired_tokens))
            yield
        # Keep the IDs on rollback so the next transaction retries the removal.
        self._expired_tokens.clear()

    def _refresh(self, now=None):
        if now is None:
            now = time.time()
        self._note_expiry(now)
        revision, = self.db.execute("SELECT revision FROM policy").fetchone()
        active = grants(self.db, now)
        if self.revision != revision or self.allowed != active:
            # A grant may already be expired on first load. Remember its ID
            # even if removing it or acknowledging the revision rolls back.
            expired = self.db.execute("SELECT token FROM grants WHERE until <= ?", (now,))
            self._expired_tokens.update(token for token, in expired)
            # Discard the whole cursor epoch, including mixed-scope negative observations.
            self._clear()
            self.db.execute("DELETE FROM grants WHERE until <= ?", (now,))
            if active:
                self.notifications = self.backend.Notifications(any(k[1] == "foreground" for k in active))
                self.notifications.start()
            else:
                self.state = "revoked" if revision else "permission_denied"
            self.db.execute("UPDATE policy SET applied=?", (revision,))
            self.allowed, self.revision = active, revision
        self._expire(now)

    def _expire(self, now):
        self.history.expire(now, time.monotonic())
        if self.history.stale:
            if self.history.current:
                # A partial TTL loss neither invalidates the other observations
                # nor creates a gap after the last expired event.
                self.history.stale = False
                self.next_presence = self.next_foreground = 0
            else:
                self._pause()
                self.state = "stale"

    def _signals(self):
        if self.notifications.failed:
            raise OSError("Desktop notifications stopped")
        signals = self.notifications.drain()
        if signals & {"session", "gap"}:
            self._pause()
        if "foreground" in signals:
            self.next_foreground = 0
        return signals

    def _sample(self, foreground, presence):
        # poll holds guard, so the in-memory grants belong to one revision. Read
        # a fresh committed revision per query without blocking revocation during OS work.
        def authorized_stamp():
            if not self.backend.unlocked():
                return None
            revision, = reader.execute("SELECT revision FROM policy").fetchone()
            tick = time.monotonic()
            now = time.time()
            if self._note_expiry(now) or revision != self.revision:
                return None
            return now, tick

        results = {}
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True,
                                     timeout=0, isolation_level=None)) as reader:
            if foreground:
                stamp = authorized_stamp()
                if stamp is None:
                    return None
                results[None] = (*stamp, self.backend.foreground(foreground))
            if presence:
                stamp = authorized_stamp()
                if stamp is None:
                    return None
                results.update({app: (*stamp, result) for app, result in self.backend.presence(presence).items()})
        return results

    async def poll(self):
        async with self.guard:
            try:
                with self._policy():
                    self._refresh()
                    if not self.allowed:
                        return
                    signals = self._signals()
                    if not self.backend.unlocked():
                        if self.state != "unavailable":
                            self._pause()
                        return
                    now = time.monotonic()
                    foreground = {g.path: g.app for g in self.allowed.values()
                                  if g.scope == "foreground" and now >= self.next_foreground}
                    presence = {g.path: g.app for g in self.allowed.values()
                                if g.scope == "presence" and now >= self.next_presence}
                    if not foreground and not presence:
                        return
                    before = self.allowed
                # Do not hold the operator's SQLite write lock while querying the OS.
                task = asyncio.create_task(asyncio.to_thread(self._sample, foreground, presence))
                try:
                    results = await asyncio.shield(task)
                except asyncio.CancelledError:
                    await task
                    raise
                with self._policy():
                    checked_at = time.time()
                    self._refresh(checked_at)
                    if before is not self.allowed:
                        return
                    pending = self._signals()
                    if pending & {"session", "gap"}:
                        return
                    if results is None or not self.backend.unlocked():
                        self._pause()
                        return
                    for app, (stamp, tick, result) in results.items():
                        self.history.append(stamp, app, result, before, app is None and "foreground" in signals,
                                            tick=tick)
                    if foreground and "foreground" not in pending:
                        self.next_foreground = now + 5
                    if presence:
                        self.next_presence = now + 10
                    self.state = "running"
                    # The final check may have reached a sample's deadline
                    # while that sample was still outside the history.
                    self._expire(checked_at)
            except sqlite3.Error:
                self._clear()

    async def run(self):
        while True:
            await self.poll()
            await asyncio.sleep(0.2)

    def _check_session(self):
        if self.allowed:
            unlocked = self.backend.unlocked()
            self._signals()
            if not unlocked and self.state != "unavailable":
                self._pause()

    async def _reply(self, operation, cursor=None, limit=None):
        async with self.guard:
            if self.db is None:
                return {"status": "unavailable"}
            try:
                with self._policy():
                    self._refresh()
                    self._check_session()
                    sequence = self.history.sequence
                    reply = dict(self.history.identity, status=self.state, revision=self.revision)
                    if operation == "status":
                        reply.update(grants=[dict(app_id=g.app, scope=g.scope, grant_id=g.token,
                                                  revision=g.revision, until=g.until)
                                             for g in self.allowed.values()], dropped=self.history.dropped)
                    elif operation == "snapshot":
                        observations = {key: deepcopy(r) for key, (_, r) in self.history.current.items()}
                    else:
                        page = self.history.read(cursor, limit)
                        if not isinstance(page, dict):
                            return page
                        reply.update(page)
                    # BEGIN IMMEDIATE excludes concurrent policy changes, but neither
                    # a session transition nor expiry waits for a response copy.
                    self._check_session()
                    now = time.time()
                    if any(g.until is not None and g.until <= now for g in self.allowed.values()):
                        self._refresh(now)
                        return {"status": "stale"}
                    self._expire(now)
                    if operation == "events":
                        if cursor["sequence"] < self.history.floor:
                            reply.update(status="gap_detected", events=[], cursor=None)
                    elif sequence != self.history.sequence:
                        # A reset invalidates every previously copied observation.
                        reply["status"] = self.state
                    if operation == "snapshot":
                        # Expiry during the copy can remove only some keys.
                        reply.update(cursor=self.history.cursor(),
                                     observations=[observations[key] for key in self.history.current])
                    return reply
            except sqlite3.Error:
                self._clear()
                return {"status": "unavailable"}

    async def status(self):
        return await self._reply("status")

    async def snapshot(self):
        return await self._reply("snapshot")

    async def read_events(self, cursor, limit=128):
        return await self._reply("events", cursor, limit)

    async def stop(self):
        async with self.guard:
            try:
                self._clear()
                if self.db is not None:
                    with self._policy():
                        self.db.execute("UPDATE policy SET owner=NULL, applied=revision")
            finally:
                if self.db is not None:
                    self.db.close()
                    self.db = None
                if self.lease is not None:
                    self.lease.close()
                    self.lease = None


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return Desktop(context, config)
