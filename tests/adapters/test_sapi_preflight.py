"""SO-03 / ADR 0082 T10。架空の列挙・設定・読み戻しだけを使う。"""

# SPDX-License-Identifier: Apache-2.0
import asyncio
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
