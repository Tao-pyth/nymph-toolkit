"""Only synthetic observations, one private test HWND and an ungranted ZIP."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, start_resident_configuration
from nymph_toolkit.contracts import OperationFailure
from nymph_toolkit.contracts.desktop import DESKTOP_KEY
from nymph_toolkit.diagnostics import ConsoleQuery
from tests.adapters.test_adapter_composition_start import _base
from tools.build_adapter_zip import build_adapter

PACKAGE = Path(__file__).resolve().parents[2] / "packages" / "desktop"
spec = spec_from_file_location("_desktop_fixture", PACKAGE / "src/nymph_toolkit_desktop/__init__.py")
adapter = module_from_spec(spec)
sys.modules[spec.name] = adapter
spec.loader.exec_module(adapter)
policy = adapter.permissions
native = adapter.windows


class Signals:
    failed = False

    def __init__(self, foreground):
        self.pending = set()
        self.active = False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False
        self.pending.clear()

    def drain(self):
        values, self.pending = self.pending, set()
        return values


class DesktopTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.path = self.root / "test.db"
        self.exe = self.root / "fake.exe"
        self.exe.touch()
        self.backend = Mock(Notifications=Signals)
        self.backend.elevated.return_value = False
        self.backend.unlocked.return_value = True
        self.backend.foreground.return_value = ("observed", ("editor", 1, 2, 3))
        self.backend.presence.return_value = {"editor": ("observed", True)}
        self.context = SimpleNamespace(module_id="desktop", generation="gen", settings=SimpleNamespace(
            max_frame_bytes=65536), provide=Mock(), core=SimpleNamespace(publish_usage=AsyncMock()))
        self.config = {"policy": str(self.path), "run_id": "test"}
        self.service = adapter.Desktop(self.context, self.config, self.backend)
        await self.service.start()
        self.addAsyncCleanup(self.service.stop)
        self.operator = policy.connect(self.path)
        self.addCleanup(self.operator.close)

    def allow(self, scope="foreground", seconds=None):
        return policy.change(self.operator, "editor", scope, executable=self.exe, seconds=seconds)

    async def test_denied_partial_revoke_and_regrant(self):
        service = self.service
        await service.poll()
        self.assertEqual((await service.status())["status"], "permission_denied")
        self.backend.unlocked.assert_not_called()
        self.backend.foreground.assert_not_called()
        self.backend.presence.assert_not_called()
        self.allow()
        self.allow("presence")
        await service.poll()
        old = await service.snapshot()
        self.assertEqual(len(old["observations"]), 2)
        self.assertNotIn("fake.exe", json.dumps(old))
        signals = service.notifications
        signals.pending.add("foreground")
        policy.change(self.operator, "editor", "foreground")
        await service.poll()
        self.assertFalse(signals.active)
        self.assertFalse(signals.pending)
        self.assertEqual(len((await service.snapshot())["observations"]), 1)
        self.assertEqual((await service.read_events(old["cursor"]))["status"], "gap_detected")
        self.backend.foreground.assert_called_once()
        self.allow()
        await service.poll()
        self.assertNotIn(old["observations"][0]["authorization"][0]["grant_id"],
                         json.dumps(await service.snapshot()))

    async def test_revoke_during_sample(self):
        self.allow()
        started, finish = threading.Event(), threading.Event()

        def slow(allowed):
            started.set()
            finish.wait(5)
            return "observed", ("editor", 1, 2, 3)

        self.backend.foreground.side_effect = slow
        task = asyncio.create_task(self.service.poll())
        self.assertTrue(await asyncio.to_thread(started.wait, 2))
        revision = policy.change(self.operator, "editor", "foreground")
        finish.set()
        await task
        snapshot = await self.service.snapshot()
        self.assertEqual(snapshot["status"], "revoked")
        self.assertEqual(snapshot["observations"], [])
        self.assertFalse(self.service.history.events)
        self.assertIsNone(self.service.notifications)
        self.assertEqual(self.operator.execute("SELECT applied FROM policy").fetchone()[0], revision)

    async def test_expiry_at_each_query_boundary(self):
        for scope, check in (("foreground", 2), ("presence", 3)):
            with self.subTest(scope=scope), patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
                clock.time.return_value = 100
                clock.monotonic.return_value = 0
                self.allow(seconds=1 if scope == "foreground" else None)
                self.allow("presence", seconds=1 if scope == "presence" else None)
                cursor = (await self.service.snapshot())["cursor"]
                self.backend.reset_mock()

                def unlock():
                    if self.backend.unlocked.call_count == check:
                        clock.time.return_value = 101
                    return True

                self.backend.unlocked.side_effect = unlock
                await self.service.poll()
                self.backend.unlocked.side_effect = None
                self.assertEqual(self.backend.foreground.call_count, int(scope == "presence"))
                self.backend.presence.assert_not_called()
                self.assertFalse((await self.service.snapshot())["observations"])
                self.assertEqual((await self.service.read_events(cursor))["status"], "gap_detected")
                await self.service.poll()
                remaining, = (await self.service.snapshot())["observations"]
                self.assertNotEqual(remaining["authorization"][0]["scope"], scope)

    async def test_expired_foreground_aborts_still_permitted_presence(self):
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.time.return_value = 100
            clock.monotonic.return_value = 0
            self.allow(seconds=1)
            self.allow("presence")

            def expire(allowed):
                clock.time.return_value = 101
                return "observed", ("editor", 1, 2, 3)

            self.backend.foreground.side_effect = expire
            await self.service.poll()
            self.backend.foreground.assert_called_once()
            self.backend.presence.assert_not_called()
            self.assertFalse(self.service.history.events)
            self.assertFalse((await self.service.snapshot())["observations"])

    async def test_expiry_in_last_query_discards_both_results(self):
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.time.return_value = 100
            clock.monotonic.return_value = 0
            self.allow()
            self.allow("presence", seconds=1)
            cursor = (await self.service.snapshot())["cursor"]

            def expire(allowed):
                clock.time.return_value = 101
                return {"editor": ("observed", True)}

            self.backend.presence.side_effect = expire
            await self.service.poll()
            self.backend.foreground.assert_called_once()
            self.backend.presence.assert_called_once()
            self.assertFalse(self.service.history.events)
            self.assertFalse((await self.service.snapshot())["observations"])
            self.assertEqual((await self.service.read_events(cursor))["status"], "gap_detected")

    async def test_clock_rollback_after_observation_expires_before_append(self):
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.monotonic.return_value = 0
            for presence in (False, True):
                with self.subTest(presence=presence):
                    clock.time.side_effect = None
                    clock.time.return_value = 100
                    self.allow()
                    if presence:
                        self.allow("presence")
                    start = (await self.service.snapshot())["cursor"]
                    # Foreground expires at the final check, before it enters history.
                    stamps = iter((100, 100, 200, 1000) if presence else (100, 100, 1000))
                    clock.time.side_effect = lambda: next(stamps, 100)
                    await self.service.poll()
                    snapshot = await self.service.snapshot()
                    self.assertEqual([r["kind"] for r in snapshot["observations"]],
                                     ["desktop.app.presence"] if presence else [])
                    self.assertEqual((await self.service.read_events(start))["status"], "gap_detected")
                    if presence:
                        page = await self.service.read_events(dict(start, sequence=start["sequence"] + 1))
                        self.assertEqual([r["kind"] for r in page["events"]], ["desktop.app.appeared"])
                    else:
                        self.assertEqual(snapshot["status"], "stale")

    async def test_clock_rollback_after_expiry_between_queries(self):
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.time.return_value = 100
            clock.monotonic.return_value = 0
            self.allow(seconds=1)
            self.allow("presence")
            cursor = (await self.service.snapshot())["cursor"]
            # Start, foreground, presence, final policy refresh.
            stamps = iter((100, 100, 101, 100))
            clock.time.side_effect = lambda: next(stamps, 100)
            await self.service.poll()
            self.backend.presence.assert_not_called()
            self.assertFalse((await self.service.snapshot())["observations"])
            await self.service.poll()
            self.backend.foreground.assert_called_once()
            self.backend.presence.assert_called_once()
            self.assertEqual((await self.service.read_events(cursor))["status"], "gap_detected")
            current, = (await self.service.snapshot())["observations"]
            self.assertEqual(current["kind"], "desktop.app.presence")
            self.assertEqual(set(policy.grants(self.operator, 100)), {("editor", "presence")})

    async def test_clock_rollback_after_expiry_at_reply(self):
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.time.return_value = 100
            clock.monotonic.return_value = 0
            self.allow(seconds=1)
            await self.service.poll()
            before = await self.service.snapshot()
            self.assertTrue(before["observations"])
            stamps = iter((100, 101))
            clock.time.side_effect = lambda: next(stamps, 100)
            self.assertEqual((await self.service.snapshot())["status"], "stale")
            self.assertFalse((await self.service.snapshot())["observations"])
            self.assertFalse(policy.grants(self.operator, 100))
            await self.service.poll()
            self.backend.foreground.assert_called_once()
            self.assertEqual((await self.service.read_events(before["cursor"]))["status"], "gap_detected")

    async def test_expiry_survives_failed_commit_without_deleting_regrant(self):
        service = self.service
        with patch.object(adapter, "time") as clock, patch.object(policy, "time", clock):
            clock.monotonic.return_value = 0
            for loaded, replace in ((True, False), (True, True), (False, False), (False, True)):
                with self.subTest(loaded=loaded, replace=replace):
                    clock.time.side_effect = None
                    clock.time.return_value = 100
                    self.allow(seconds=1)
                    old = policy.grants(self.operator, 100)["editor", "foreground"]
                    if loaded:
                        await service.poll()
                    # Fail after the DELETE, forcing SQLite to roll back the removal.
                    service.db.execute("CREATE TEMP TRIGGER fail_apply BEFORE UPDATE OF applied ON policy "
                                       "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
                    stamps = iter((100, 101) if loaded else (101,))
                    clock.time.side_effect = lambda: next(stamps, 100)
                    try:
                        self.assertEqual(await service.snapshot(), {"status": "unavailable"})
                    finally:
                        service.db.execute("DROP TRIGGER fail_apply")
                    self.assertEqual(policy.grants(self.operator, 100)["editor", "foreground"], old)
                    if replace:
                        self.allow(seconds=1)
                    await service.poll()
                    values = (await service.snapshot())["observations"]
                    self.assertEqual(len(values), int(replace))
                    self.assertNotIn(old.token, json.dumps(values))
                    self.assertEqual(len(policy.grants(self.operator, 100)), int(replace))

    async def test_revoke_and_regrant_between_queries(self):
        self.allow()
        self.allow("presence")
        cursor = (await self.service.snapshot())["cursor"]
        started, finish = threading.Event(), threading.Event()

        def slow(allowed):
            started.set()
            finish.wait(5)
            return "observed", ("editor", 1, 2, 3)

        self.backend.foreground.side_effect = slow
        task = asyncio.create_task(self.service.poll())
        try:
            self.assertTrue(await asyncio.to_thread(started.wait, 2))
            policy.change(self.operator, "editor", "presence")
            revision = self.allow("presence")
        finally:
            finish.set()
            await task
        self.backend.presence.assert_not_called()
        self.assertFalse(self.service.history.events)
        self.assertFalse((await self.service.snapshot())["observations"])
        self.assertEqual((await self.service.read_events(cursor))["status"], "gap_detected")
        await self.service.poll()
        self.backend.presence.assert_called_once()
        self.assertEqual((await self.service.snapshot())["revision"], revision)

    async def test_rollback_expires_middle_event_during_copy(self):
        self.allow()
        service = self.service
        with patch.object(adapter, "time") as clock:
            clock.time.return_value = 200
            clock.monotonic.return_value = 0
            start = (await service.snapshot())["cursor"]
            cursors = []
            for tick, stamp in enumerate((200, 100, 210, 220)):
                clock.time.return_value = stamp
                clock.monotonic.return_value = 5 * tick
                self.backend.foreground.return_value = "observed", ("editor", 1, 2, tick)
                await service.poll()
                cursors.append((await service.snapshot())["cursor"])
            clock.time.return_value = 999
            read = service.history.read

            def expire(*args):
                page = read(*args)
                clock.time.return_value = 1000
                return page

            with patch.object(service.history, "read", expire):
                page = await service.read_events(start)
            self.assertEqual((page["status"], page["events"], page["cursor"]), ("gap_detected", [], None))
            self.assertEqual((await service.read_events(cursors[0]))["status"], "gap_detected")
            self.assertEqual((await service.status())["dropped"], 2)
            self.assertEqual(len(service.history.events), 2)
            self.assertEqual(service.history.used, sum(length for _, length, _ in service.history.events))
            for before, after in zip(cursors[1:3], cursors[2:], strict=True):
                page = await service.read_events(before, 1)
                self.assertEqual(page["cursor"], after)
                self.assertEqual([r["sequence"] for r in page["events"]], [after["sequence"]])
            current, = (await service.snapshot())["observations"]
            self.assertEqual(current["sequence"], cursors[-1]["sequence"])

    async def test_partial_expiry_retains_valid_current_and_continuous_suffix(self):
        service = self.service
        with patch.object(adapter, "time") as clock:
            clock.time.return_value = 200
            clock.monotonic.return_value = 0
            start = await self._prime_history()
            clock.time.return_value = 100
            clock.monotonic.return_value = 10
            self.backend.foreground.return_value = "observed", ("editor", 1, 2, 4)
            self.backend.presence.return_value = {"editor": ("observed", False)}
            await service.poll()
            cursor = (await service.snapshot())["cursor"]
            clock.time.return_value = 210
            clock.monotonic.return_value = 15
            self.backend.foreground.return_value = "observed", ("editor", 1, 2, 5)
            await service.poll()
            before = await service.snapshot()
            clock.time.return_value = 1000
            clock.monotonic.return_value = 16
            after = await service.snapshot()
            self.assertEqual(after["observations"], [o for o in before["observations"]
                                                     if o["kind"] == "desktop.window.foreground"])
            self.assertEqual(after["cursor"], before["cursor"])
            self.assertEqual((await service.read_events(start))["status"], "gap_detected")
            page = await service.read_events(cursor)
            self.assertEqual(page["events"], after["observations"])
            self.assertEqual(page["cursor"], after["cursor"])
            await service.poll()
            self.assertEqual(len((await service.snapshot())["observations"]), 2)

    async def test_foreground_expires_during_snapshot_copy(self):
        service = self.service
        with patch.object(adapter, "time") as clock:
            clock.time.return_value = 200
            clock.monotonic.return_value = 0
            await self._prime_history()
            clock.time.return_value = 100
            clock.monotonic.return_value = 5
            self.backend.foreground.return_value = "observed", ("editor", 1, 2, 4)
            await service.poll()
            before = await service.snapshot()
            copy = adapter.deepcopy

            def expire(value):
                clock.time.return_value = 1000
                return copy(value)

            with patch.object(adapter, "deepcopy", expire):
                after = await service.snapshot()
            self.assertEqual(after["observations"], [o for o in before["observations"]
                                                     if o["kind"] == "desktop.app.presence"])
            self.assertFalse(service.history.windows)
            self.assertEqual(await service.snapshot(), after)
            await service.poll()
            self.assertEqual(len((await service.snapshot())["observations"]), 2)

    async def test_rollback_does_not_extend_retention(self):
        self.allow()
        service = self.service
        with patch.object(adapter, "time") as clock:
            clock.time.return_value = 200
            clock.monotonic.return_value = 0
            start = (await service.snapshot())["cursor"]
            await service.poll()
            clock.time.return_value = 100
            clock.monotonic.return_value = 5
            await service.poll()  # Refresh only the current value.
            clock.monotonic.return_value = 900
            self.assertEqual((await service.read_events(start))["status"], "gap_detected")
            current, = (await service.snapshot())["observations"]
            self.assertEqual(current["observed_at"], "1970-01-01T00:01:40Z")
            self.assertEqual(current["expires_at"], "1970-01-01T00:16:40Z")
            clock.monotonic.return_value = 905
            self.assertEqual((await service.snapshot())["status"], "stale")
            self.assertFalse(service.history.current)

    async def test_changes_and_loss(self):
        self.allow()
        service = self.service
        await service.poll()
        first = await service.snapshot()
        for key in (3, 4, 3):
            self.backend.foreground.return_value = "observed", ("editor", 1, 2, key)
            service.notifications.pending.add("foreground")
            await service.poll()
        page = await service.read_events(first["cursor"], 1)
        second = await service.read_events(page["cursor"])
        self.assertEqual(len(second["events"]), 1)
        original = first["observations"][0]["data"]
        self.assertNotEqual(page["events"][0]["data"], original)
        self.assertEqual(second["events"][0]["data"], original)
        self.assertIsInstance(await service.read_events(page["cursor"], 129), OperationFailure)
        service.history.max_count = 1
        self.backend.foreground.return_value = "out_of_scope", None
        service.notifications.pending.add("foreground")
        await service.poll()
        self.assertEqual((await service.snapshot())["observations"][0]["data"], {})
        self.assertEqual((await service.read_events(first["cursor"]))["status"], "gap_detected")
        self.assertGreater((await service.status())["dropped"], 0)
        service.history.max_bytes = 1
        await service.poll()
        self.assertFalse(service.history.events)

    async def test_lock_resume_gap_and_expiry(self):
        self.allow()
        service = self.service
        await service.poll()
        cursor = (await service.snapshot())["cursor"]
        self.backend.unlocked.return_value = False
        self.assertFalse((await service.snapshot())["observations"])
        await service.poll()
        self.backend.foreground.assert_called_once()
        self.backend.unlocked.return_value = True
        await service.poll()
        self.assertEqual((await service.read_events(cursor))["status"], "gap_detected")
        service.notifications.pending.add("gap")
        self.assertFalse((await service.snapshot())["observations"])
        self.allow(seconds=0.02)
        await asyncio.sleep(0.04)
        self.assertEqual((await service.status())["status"], "revoked")

    async def _prime_history(self):
        self.allow()
        self.allow("presence")
        cursor = (await self.service.snapshot())["cursor"]
        await self.service.poll()
        self.assertEqual(len((await self.service.read_events(cursor))["events"]), 2)
        return cursor

    async def _assert_invalidated(self, cursor):
        service = self.service
        self.assertFalse(service.history.current)
        self.assertFalse(service.history.events)
        self.assertFalse(service.history.windows)
        self.assertEqual((await service.status())["status"], "unavailable")
        self.assertEqual((await service.snapshot())["observations"], [])
        page = await service.read_events(cursor)
        self.assertEqual((page["status"], page["events"], page["cursor"]), ("gap_detected", [], None))
        await service.poll()
        self.assertEqual(len((await service.snapshot())["observations"]), 2)

    async def test_session_check_fails_between_queries(self):
        cursor = await self._prime_history()
        self.service.next_foreground = self.service.next_presence = 0
        self.backend.foreground.return_value = ("observed", ("editor", 1, 2, 4))
        # The session is unavailable just before presence, then immediately recovers.
        checks = iter((True, True, False))
        self.backend.unlocked.side_effect = lambda: next(checks, True)
        await self.service.poll()
        self.backend.presence.assert_called_once()
        await self._assert_invalidated(cursor)

    async def test_session_unknown_before_foreground_stops_whole_sample(self):
        cursor = await self._prime_history()
        self.service.next_foreground = self.service.next_presence = 0
        checks = iter((True, False))
        self.backend.unlocked.side_effect = lambda: next(checks, True)
        await self.service.poll()
        self.backend.foreground.assert_called_once()
        self.backend.presence.assert_called_once()
        await self._assert_invalidated(cursor)

    async def test_lock_during_snapshot_copy(self):
        cursor = await self._prime_history()
        original = adapter.deepcopy

        def lock(value):
            self.backend.unlocked.return_value = False
            return original(value)

        with patch.object(adapter, "deepcopy", lock):
            reply = await self.service.snapshot()
        self.backend.unlocked.return_value = True
        self.assertEqual((reply["status"], reply["observations"]), ("unavailable", []))
        await self._assert_invalidated(cursor)

    async def test_session_or_gap_during_history_copy(self):
        for signal in ("session", "gap", "unknown"):
            with self.subTest(signal=signal):
                cursor = await self._prime_history()
                history = self.service.history
                read = history.read

                def notify(*args):
                    page = read(*args)
                    if signal == "unknown":
                        self.backend.unlocked.return_value = False
                    else:
                        self.service.notifications.pending.add(signal)
                    return page

                with patch.object(history, "read", notify):
                    page = await self.service.read_events(cursor)
                self.backend.unlocked.return_value = True
                self.assertEqual((page["status"], page["events"], page["cursor"]), ("gap_detected", [], None))
                await self._assert_invalidated(cursor)

    async def test_expiry_during_history_copy(self):
        history = self.service.history
        with patch.object(adapter, "time") as clock:
            clock.monotonic.return_value = 0
            clock.time.return_value = 100
            cursor = await self._prime_history()
            # Refresh both unchanged values without extending the original event TTL.
            clock.monotonic.return_value = 10
            clock.time.return_value = 110
            await self.service.poll()
            expiry = 100 + history.lifetime
            read = history.read
            clock.time.return_value = expiry - 1

            def expire(*args):
                page = read(*args)
                clock.time.return_value = expiry
                return page

            with patch.object(history, "read", expire):
                page = await self.service.read_events(cursor)
            self.assertEqual(len((await self.service.snapshot())["observations"]), 2)
        self.assertEqual((page["status"], page["events"]), ("gap_detected", []))

    async def test_cli_status_uses_one_read_snapshot(self):
        self.operator.execute("PRAGMA journal_mode=WAL")
        revision = self.allow()
        await self.service.poll()
        read_grants = policy.grants

        def concurrent_revoke(reader, now):
            # A second connection can commit between SELECTs in WAL mode.
            policy.change(self.operator, "editor", "foreground")
            return read_grants(reader, now)

        with patch.object(sys, "argv", ["permissions.py", str(self.path), "status"]):
            with patch.object(policy, "grants", concurrent_revoke), redirect_stdout(StringIO()) as output:
                policy.main()
            before = json.loads(output.getvalue())
            with redirect_stdout(StringIO()) as output:
                policy.main()
            after = json.loads(output.getvalue())
        self.assertEqual((before["revision"], before["applied"]), (revision, revision))
        self.assertEqual(before["grants"], [
            {"app_id": "editor", "scope": "foreground", "revision": revision, "until": None}])
        self.assertEqual(after, {"revision": revision + 1, "applied": revision, "grants": []})

    async def test_failures_are_not_disappearance(self):
        self.allow("presence")
        await self.service.poll()
        cursor = (await self.service.snapshot())["cursor"]
        for status in ("os_access_denied", "target_gone", "unavailable"):
            self.backend.presence.return_value = {"editor": (status, None)}
            self.service.next_presence = 0
            await self.service.poll()
        events = (await self.service.read_events(cursor))["events"]
        self.assertEqual([e["quality"]["status"] for e in events],
                         ["os_access_denied", "target_gone", "unavailable"])
        self.assertTrue(all("present" not in e["data"] for e in events))

    async def test_profile_exclusion_and_db_contention(self):
        self.allow()
        other = adapter.Desktop(self.context, self.config, self.backend)
        with self.assertRaises(sqlite3.OperationalError):
            await other.start()
        await self.service.poll()
        self.service.db.execute("PRAGMA busy_timeout=0")
        with policy.transaction(self.operator):
            self.assertEqual(await self.service.snapshot(), {"status": "unavailable"})
            self.assertIsNone(self.service.notifications)
        await self.service.poll()
        self.assertEqual((await self.service.status())["status"], "running")

    async def test_expired_observations_and_previous_generation(self):
        self.allow()
        await self.service.poll()
        cursor = (await self.service.snapshot())["cursor"]
        result = await self.service.read_events(dict(cursor, generation="other"))
        self.assertEqual(result["status"], "gap_detected")
        self.service.history.expire(float("inf"))
        snapshot = await self.service.snapshot()
        self.assertEqual(snapshot["status"], "stale")
        self.assertFalse(snapshot["observations"])
        self.assertFalse(self.service.history.events)
        self.assertEqual((await self.service.read_events(cursor))["status"], "gap_detected")

    async def test_notification_overflow_and_unsupported(self):
        signals = native.Notifications(False)
        for _ in range(257):
            signals._notify("foreground")
        self.assertEqual(signals.drain(), {"gap", "foreground"})
        self.backend.supported.return_value = False
        with self.assertRaisesRegex(OSError, "unsupported"):
            await adapter.Desktop(self.context, self.config, self.backend).start()
        self.backend.supported.return_value = True
        self.backend.elevated.return_value = True
        with self.assertRaises(PermissionError):
            await adapter.Desktop(self.context, self.config, self.backend).start()

    async def test_scope_validation_and_consistent_app_ids(self):
        self.allow()
        with self.assertRaises(ValueError):
            self.allow("title")
        with self.assertRaises(ValueError):
            policy.change(self.operator, "alias", "presence", executable=self.exe)
        with self.assertRaises(ValueError):
            self.allow(seconds=-1)
        self.assertEqual(len((await self.service.status())["grants"]), 1)


@unittest.skipUnless(native.supported() and not native.elevated(), "Windows 11 x64 standard user")
class WindowsTests(unittest.IsolatedAsyncioTestCase):
    async def test_synthetic_zip_cli_while_delivery_is_stopped(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        catalog = AdapterCatalog(root)
        catalog.refresh()
        package = root / "desktop"
        shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
        source = package / "src/nymph_toolkit_desktop"
        # Replace the whole acquisition module. The child has no native observation code.
        (source / "windows.py").write_text("""
def supported():
    return True

def elevated():
    return False

def unlocked():
    return True

def foreground(allowed):
    return "observed", (next(iter(allowed.values())), 1, 2, 3)

class Notifications:
    failed = False
    def __init__(self, foreground):
        pass
    def start(self):
        pass
    def drain(self):
        return set()
    def stop(self):
        pass
""", encoding="utf-8")
        build_adapter(package, catalog.inbox)
        catalog.refresh()
        config = (package / "README.md").read_text(encoding="utf-8").split("```toml\n")[1].split("```")[0]
        (root / "ntk.toml").write_text(config.replace("D:/ntk-config", root.as_posix()), encoding="utf-8")
        exe = root / "dummy.exe"
        exe.touch()

        async def command(*args):
            cli = await asyncio.create_subprocess_exec(
                sys.executable, "-I", source / "permissions.py", root / "desktop.db", *args,
                stdout=asyncio.subprocess.PIPE)
            output, _ = await cli.communicate()
            self.assertEqual(cli.returncode, 0, output)
            self.assertEqual(json.loads(output)["status"], "applied")

        group = _base(root)
        group.enable_activities(clock_check_interval=.02)
        async with start_resident_configuration(catalog, lambda: group, owner_id="requester",
                                                state_directory=root / "resident") as launcher:
            await launcher.open()
            client = group.client("requester")
            await client.bind(DESKTOP_KEY, "desktop", timeout=5)
            await launcher.stop_delivery()
            await command("grant", "fixture", "foreground", exe, "--allow-lock-check")
            async with asyncio.timeout(5):
                while True:
                    state = await client.invoke(DESKTOP_KEY, "snapshot", timeout=5)
                    if state.get("observations"):
                        break
                    await asyncio.sleep(.05)
            self.assertEqual(state["observations"][0]["data"]["app_id"], "fixture")
            await command("revoke", "fixture", "foreground")
            await launcher.open()
            after = await client.invoke(DESKTOP_KEY, "snapshot", timeout=5)
            self.assertEqual(after["status"], "revoked")
            self.assertEqual(after["observations"], [])
            self.assertEqual(after["run_id"], state["run_id"])
            self.assertEqual(after["generation"], state["generation"])
            page = await client.invoke(DESKTOP_KEY, "read_events", state["cursor"], timeout=5)
            self.assertEqual(page["status"], "gap_detected")
            self.assertFalse(page["events"])

    def test_private_window_and_stale_handle(self):
        hwnd = native.user.CreateWindowExW(0, "STATIC", None, 0x80000000, 0, 0, 1, 1, None, None, None, None)
        self.assertTrue(hwnd)
        try:
            self.assertEqual(native.identify(hwnd, {})[0], "out_of_scope")
            allowed = {os.path.normcase(str(Path(exe).resolve())): "test"
                       for exe in (sys.executable, sys._base_executable)}
            self.assertEqual(native.identify(hwnd, allowed)[0], "observed")
        finally:
            self.assertTrue(native.user.DestroyWindow(hwnd))
        self.assertEqual(native.identify(hwnd, allowed), ("target_gone", None))

    async def test_resident_zip_denied_and_reconnect(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        catalog = AdapterCatalog(root)
        catalog.refresh()
        build_adapter(PACKAGE, catalog.inbox)
        catalog.refresh()
        config = (PACKAGE / "README.md").read_text(encoding="utf-8").split("```toml\n")[1].split("```")[0]
        config = config.replace("D:/ntk-config", root.as_posix())
        path = root / "ntk.toml"

        def group_factory():
            group = _base(root)
            group.enable_activities(clock_check_interval=.02)
            return group

        def start():
            queries = {"desktop": ConsoleQuery("Desktop", "desktop", DESKTOP_KEY, "status", ("status",))}
            return start_resident_configuration(catalog, group_factory, owner_id="requester",
                                                state_directory=root / "resident", queries=queries)

        path.write_text(config.replace('"process"', '"local"'), encoding="utf-8")
        with self.assertRaises(AdapterPlanError) as invalid:
            async with start():
                self.fail("Desktop ran locally")
        self.assertEqual(invalid.exception.code, "placement")
        self.assertFalse((root / "ntk.lock").exists())
        path.write_text(config, encoding="utf-8")
        async with start() as launcher:
            group = launcher.diagnostics.group
            await launcher.open()
            client = group.client("requester")
            await client.bind(DESKTOP_KEY, "desktop", timeout=5)
            before = await client.invoke(DESKTOP_KEY, "status", timeout=5)
            self.assertEqual(before["status"], "permission_denied")
            self.assertEqual(before["run_id"], launcher.diagnostics.run_id)
            await launcher.stop_delivery()
            state = await client.invoke(DESKTOP_KEY, "snapshot", timeout=5)
            self.assertEqual(state["observations"], [])
            await launcher.open()
            console = await launcher.diagnostics._query("desktop", {})
            self.assertEqual(console["values"]["status"], "permission_denied")
            self.assertEqual(await client.invoke(DESKTOP_KEY, "status", timeout=5), before)
        self.assertTrue((root / "ntk.lock").exists())
        self.assertFalse(list((root / "adapters/runs").iterdir()))
