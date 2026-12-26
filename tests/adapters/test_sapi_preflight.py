"""SO-03 / ADR 0082 T10。架空の列挙・設定・読み戻しだけを使う。"""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import threading
import unittest
from dataclasses import replace
from unittest.mock import Mock, call

from tests.adapters.test_speech_output import Host, PLAN, Rig, fresh
from ntk_speech_output._sapi_mock import PreflightMockEngine
from ntk_speech_output._sapi_preflight import Inventory, Port, preflight


class PreflightTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.rig = await Rig().start()
        self.addAsyncCleanup(self.rig.output.stop)
        await self.rig.begin()
        e = self.rig.engine
        self.job = e.job
        self.selected = Inventory(e.inventory, ((e.voice, "voice"),),
                                  ((e.a, "out-A", "ep-A"), (e.b, "out-B", "ep-B")))
        self.port = Mock(spec_set=Port)
        self.port.inventory.return_value = self.selected
        self.port.readback.return_value = ("voice", "out-A", "ep-A")

    def test_same_labels_reordered_explicit_target_only(self):
        # 同名の B が先頭でも、設定するのは明示された A のみ。
        inv = self.selected
        live = replace(inv, outputs=inv.outputs[::-1])
        final = replace(live, probe=replace(inv.probe))
        self.port.inventory.side_effect = [live, final]
        probe = preflight(self.job, inv, self.port)
        self.assertIs(probe, final.probe)
        self.assertEqual(self.port.mock_calls, [
            call.inventory(), call.configure("voice", "out-A"), call.readback(), call.inventory()])
        self.assertEqual(self.rig.engine.try_commit(self.job.key, probe), "allow_once")

    def test_unknown_selection_or_stale_revision(self):
        for change in (dict(voice_id=""), dict(device_id=""), dict(voice_id=fresh()),
                       dict(device_id=fresh()), dict(inventory_revision=2)):
            with self.subTest(change=change):
                self.assertIsNone(preflight(replace(self.job, **change), self.selected, self.port))
        self.port.configure.assert_not_called()

    def test_missing_duplicate_or_rebound_inventory(self):
        inv = self.selected
        (voice,) = inv.voices
        a, b = inv.outputs
        for change in (
            dict(voices=()), dict(voices=((voice[0], ""),)), dict(voices=((voice[0], "other"),)),
            dict(voices=(voice, voice)), dict(outputs=(b,)),
            dict(outputs=((a[0], " ", a[2]), b)), dict(outputs=((a[0], a[1], ""), b)),
            dict(outputs=((a[0], "out-A\0", a[2]), b)),
            dict(outputs=(a, a)), dict(outputs=(a, (b[0], a[1], b[2]))),
            dict(outputs=(a, (b[0], b[1], a[2]))),
            dict(outputs=((a[0], "new", a[2]), b)), dict(outputs=((a[0], a[1], "new"), b)),
            dict(probe=replace(inv.probe, locked=True)), dict(probe=replace(inv.probe, usable=False)),
        ):
            with self.subTest(change=change):
                self.port.inventory.return_value = replace(inv, **change)
                self.assertIsNone(preflight(self.job, inv, self.port))
        self.port.configure.assert_not_called()

    def test_two_voice_ids_for_one_token(self):
        inv = self.selected
        second = replace(inv.probe.voices[0], id=fresh())
        self.port.inventory.return_value = replace(
            inv, probe=replace(inv.probe, voices=(*inv.probe.voices, second)),
            voices=(*inv.voices, (second.id, "voice")))
        self.assertIsNone(preflight(self.job, inv, self.port))
        self.port.configure.assert_not_called()

    def test_readback_must_match_all_three(self):
        for actual in (None, ("", "", ""), ("other", "out-A", "ep-A"),
                       ("voice", "out-B", "ep-A"), ("voice", "out-A", "ep-B")):
            with self.subTest(actual=actual):
                self.port.reset_mock()
                self.port.readback.return_value = actual
                self.assertIsNone(preflight(self.job, self.selected, self.port))
                self.port.configure.assert_called_once_with("voice", "out-A")

    def test_default_readback_cannot_replace_explicit_output(self):
        self.port.readback.return_value = ("voice", "out-B", "ep-B")
        self.assertIsNone(preflight(self.job, self.selected, self.port))
        self.port.configure.assert_called_once_with("voice", "out-A")

    def test_preflight_cannot_override_cancellation(self):
        def cancel_during_readback():
            self.rig.issue("cancel", utterance_id=self.job.key.utterance_id)
            return ("voice", "out-A", "ep-A")

        self.port.readback.side_effect = cancel_during_readback
        probe = preflight(self.job, self.selected, self.port)
        self.assertIs(probe, self.selected.probe)
        self.assertEqual(self.rig.engine.try_commit(self.job.key, probe), "deny")

    def test_changed_during_configuration(self):
        inv = self.selected
        for change in (dict(locked=True), dict(inventory_revision=2), dict(devices=inv.probe.devices[1:])):
            with self.subTest(change=change):
                self.port.inventory.side_effect = [inv, replace(inv, probe=replace(inv.probe, **change))]
                self.assertIsNone(preflight(self.job, inv, self.port))

    def test_io_failure_never_retries_or_falls_back(self):
        for stage in ("inventory", "configure", "readback"):
            with self.subTest(stage=stage):
                self.port.reset_mock(side_effect=True)
                getattr(self.port, stage).side_effect = OSError("private endpoint")
                self.assertIsNone(preflight(self.job, self.selected, self.port))
                if stage == "inventory":
                    self.port.configure.assert_not_called()
                else:
                    self.port.configure.assert_called_once_with("voice", "out-A")


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.rig = r = Rig()
        self.port = Mock(spec_set=Port)
        r.engine = e = PreflightMockEngine(r.clock, self.port)
        r.host = Host(PLAN, e, r.clock)
        self.selected = Inventory(e.inventory, ((e.voice, "voice"),),
                                  ((e.a, "out-A", "ep-A"), (e.b, "out-B", "ep-B")))
        self.port.inventory.return_value = self.selected
        self.port.readback.return_value = ("voice", "out-A", "ep-A")
        await r.start()
        self.addAsyncCleanup(r.output.stop)
        self.req = await r.begin()
        self.port.configure.assert_not_called()
        self.gate = Mock(wraps=e.try_commit)
        e.try_commit = self.gate

    async def test_selected_once(self):
        e = self.rig.engine
        live = replace(self.selected, outputs=self.selected.outputs[::-1],
                       probe=replace(e.inventory))
        self.port.inventory.return_value = live
        self.assertTrue(await asyncio.to_thread(e.commit))
        self.assertFalse(await asyncio.to_thread(e.commit))
        self.port.configure.assert_called_once_with("voice", "out-A")
        self.gate.assert_called_once_with(e.job.key, live.probe)
        self.assertIs(self.gate.call_args.args[1], live.probe)
        self.assertEqual(e.submissions, [e.a])
        e.signal("natural_end", "idle_confirmed", "released")

    async def test_endpoint_changed_after_configuration(self):
        e = self.rig.engine
        a, b = self.selected.outputs
        changed = replace(self.selected, outputs=((a[0], a[1], "other"), b))
        self.port.inventory.side_effect = [self.selected, changed]
        self.assertFalse(await asyncio.to_thread(e.commit))
        self.port.configure.assert_called_once_with("voice", "out-A")
        self.gate.assert_not_called()
        self.assertEqual((e.submissions, e.releases), ([], 1))
        self.assertEqual((await self.rig.target(self.req))["state"], "failed")

    async def test_cancel_during_readback(self):
        e = self.rig.engine
        key = e.job.key

        def cancel():
            self.rig.issue("cancel", utterance_id=key.utterance_id)
            return ("voice", "out-A", "ep-A")

        self.port.readback.side_effect = cancel
        self.assertFalse(await asyncio.to_thread(e.commit))
        self.gate.assert_called_once_with(key, self.selected.probe)
        self.assertEqual((e.submissions, e.releases), ([], 1))
        self.assertEqual((await self.rig.target(self.req))["state"], "cancelled")

    async def _stop_during_work(self, *, granted, expire=False):
        r = self.rig
        e = r.engine
        entry = r.host._gate.slot.entry
        loop = asyncio.get_running_loop()
        paused, resume = asyncio.Event(), threading.Event()
        e.signal = Mock(wraps=e.signal)

        def pause(value):
            loop.call_soon_threadsafe(paused.set)
            if not resume.wait(3):
                raise TimeoutError("worker barrier")
            return value

        if granted:
            e.try_commit = lambda key, probe: pause(self.gate(key, probe))
        else:
            self.port.readback.side_effect = lambda: pause(("voice", "out-A", "ep-A"))

        worker = asyncio.create_task(asyncio.to_thread(e.commit))
        try:
            await asyncio.wait_for(paused.wait(), 2)
            self.assertEqual(entry.committed is not None, granted)
            stop = asyncio.create_task(r.output.stop())
            await asyncio.sleep(0)  # stop が close の待機に入るまで進める
            self.assertEqual(e.stops, 1)
            self.assertEqual((e.releases, e.submissions), (0, []))
            e.signal.assert_not_called()
            self.assertFalse(stop.done())
            if expire:
                r.clock.advance(1001)
                with self.assertRaisesRegex(RuntimeError, "speech.cleanup_unconfirmed"):
                    await stop
                self.assertFalse(await r.output.stop())
                self.assertTrue(r.host._gate.quarantined)
                e.signal.assert_not_called()
                self.assertEqual((entry.state, entry.stop, entry.reason),
                                 ("unknown", "unconfirmed", "stop_timeout"))
                expired = entry.record()
        finally:
            resume.set()
            submitted = await worker
        self.assertFalse(submitted)
        if expire:
            self.assertEqual(entry.record(), expired)
        else:
            self.assertTrue(await stop)
            self.assertEqual(entry.state, "cancelled")
            if granted:
                self.assertEqual(entry.stop, "confirmed")
        self.assertEqual((e.submissions, e.releases), ([], 1))
        self.assertIsNone(e.job)
        self.assertIsNone(e.emit)
        self.assertIsNone(e.try_commit)
        self.assertEqual(await r.output.stop(), not expire)

    async def test_stop_in_readback(self):
        await self._stop_during_work(granted=False)

    async def test_stop_after_allow_before_submit(self):
        await self._stop_during_work(granted=True)

    async def test_stop_deadline_while_worker_held(self):
        # 監視の次の tick より先に close が期限切れを検出する順序を固定する。
        sleeping = asyncio.Event()

        async def hold_watch(_):
            sleeping.set()
            await asyncio.Event().wait()

        self.rig.output._sleep = hold_watch
        await asyncio.wait_for(sleeping.wait(), 2)
        await self._stop_during_work(granted=True, expire=True)

    async def test_new_request_before_release_callback_returns(self):
        r = self.rig
        e = r.engine
        loop = asyncio.get_running_loop()
        received, resume = asyncio.Event(), threading.Event()
        emit = e.emit

        def hold_after_release(event):
            emit(event)
            if event.kind == "released":
                loop.call_soon_threadsafe(received.set)
                if not resume.wait(3):
                    raise TimeoutError("release barrier")

        e.emit = hold_after_release
        self.port.readback.return_value = ("voice", "out-A", "ep-B")
        first = asyncio.create_task(asyncio.to_thread(e.commit))
        try:
            await asyncio.wait_for(received.wait(), 2)
            rejected = await r.target(self.req)
            self.assertEqual((rejected["state"], rejected["reason"]), ("failed", "engine_rejected"))
            self.assertEqual((e.releases, e.submissions), (1, []))
            self.gate.assert_not_called()

            self.port.readback.return_value = ("voice", "out-A", "ep-A")
            second = r.select()
            self.assertNotEqual(second["utterance_id"], self.req["utterance_id"])
            self.assertEqual((await r.speak(second))["state"], "accepted")
            self.assertEqual((await r.target(second))["state"], "accepted")
            self.assertTrue(await asyncio.to_thread(e.commit))
            self.assertEqual(e.submissions, [e.a])
        finally:
            resume.set()
            started = await first
        self.assertFalse(started)
        self.assertEqual(await r.target(self.req), rejected)
        e.signal("natural_end", "idle_confirmed", "released")
        self.assertEqual((await r.target(second))["state"], "completed")
        self.assertEqual((e.starts, e.commits, e.releases), (2, 1, 2))

    async def test_readback_only_endpoint_b(self):
        e = self.rig.engine
        entry = self.rig.host._gate.slot.entry
        self.port.readback.return_value = ("voice", "out-A", "ep-B")
        self.assertFalse(await asyncio.to_thread(e.commit))
        self.port.configure.assert_called_once_with("voice", "out-A")
        self.gate.assert_not_called()
        self.assertIsNone(entry.committed)
        self.assertEqual((e.submissions, e.releases, entry.state), ([], 1, "failed"))

    async def _invalidate_before_gate(self, cause):
        r = self.rig
        e = r.engine
        entry = r.host._gate.slot.entry
        final = replace(self.selected, probe=replace(e.inventory))
        self.port.inventory.side_effect = [self.selected, final]

        def invalidate(key, probe):
            self.assertIs(probe, final.probe)
            if cause == "device_lost":
                r.host.observe(replace(probe, devices=(probe.devices[1],), inventory_revision=2))
            else:
                r.issue("cancel", utterance_id=key.utterance_id)
            return self.gate(key, probe)

        e.try_commit = invalidate
        self.assertFalse(await asyncio.to_thread(e.commit))
        self.gate.assert_called_once_with(entry.key, final.probe)
        self.assertEqual((entry.state, entry.cause), ("cancelled", cause))
        self.assertIsNone(entry.committed)
        self.assertEqual((e.submissions, e.releases), ([], 1))

    async def test_cancel_before_gate(self):
        await self._invalidate_before_gate("user_cancel")

    async def test_device_lost_before_gate(self):
        await self._invalidate_before_gate("device_lost")
