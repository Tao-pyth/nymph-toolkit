# SPDX-License-Identifier: Apache-2.0
"""ADR 0082 T01–T18。音声、機器、ネットワークを使わない。"""

import asyncio
import inspect
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperationFailure,
    OperatingState, OutcomeUnknown, Placement, TemporaryUnavailable, Usage,
)
from nymph_toolkit.core import FileStore, HybridGroup, Runtime

# 本体 wheel には含めない。check_dist では展開した sdist の当該ソースだけを使う。
ROOT = Path(__file__).resolve().parents[2]
SPEECH = ROOT / "packages/speech_output/src"
if not SPEECH.is_dir():
    SPEECH, = (ROOT / "source").glob("*/packages/speech_output/src")
sys.path.insert(0, str(SPEECH))
try:
    from ntk_speech_output import (
        CONTRACT, Host, Item, Plan, Safety, Unconfirmed, output_factory, register_requester,
    )
    from ntk_speech_output.contract import MS, RIGHTS, fresh
    from ntk_speech_output.mock import Clock, MockEngine, fixture
finally:
    sys.path.pop(0)

SETTINGS = HybridSettings(10, 3, 5, 65536, 8, 4)
PLAN = Plan("reader", "speaker", "1" * 64, "2" * 64, "3" * 64)
SAFE = Safety(True, True, True, True)
END = 1_000_000 * MS
RIGHT_SET = frozenset(RIGHTS.values())


class Rig:
    def __init__(self):
        self.clock = Clock()
        self.engine = MockEngine(self.clock)
        self.host = Host(PLAN, self.engine, self.clock)
        self.handlers = {}
        self.context = SimpleNamespace(module_id="speaker", generation=fresh(), settings=SETTINGS,
                                       provide=lambda key, ops: self.handlers.update(ops),
                                       core=SimpleNamespace(publish_usage=AsyncMock()))

    async def start(self, plan=PLAN, trusted=True):
        with self.host.startup():
            self.output = output_factory(self.context, {})
            self.reader = register_requester(SimpleNamespace(**{**vars(self.context),
                                               "module_id": "reader", "generation": fresh()}))
            await self.output.start()
            self.host.seal(plan, "session", RIGHT_SET, END, trusted_only=trusted,
                           safety=SAFE, local_admin=True)
        self.host.present(fixture(END))
        return self

    def issue(self, op, **fields):
        return self.host.issue(op, self.host.generation, **fields)

    async def call(self, op, **fields):
        request = self.issue(op, **fields)
        return await self.handlers[op](request) if type(request) is dict else request

    async def caps(self):
        return (await self.call("capabilities"))["current"]

    async def enable(self):
        return await self.call("unmute", expected_policy_revision=(await self.caps())["policy_revision"])

    def select(self, event=None):
        return self.host.select(self.host.generation, event or fresh(), self.engine.voice, self.engine.a)

    async def speak(self, request=None):
        return await self.handlers["speak"](request or self.select())

    async def target(self, request, op="status"):
        return await self.call(op, utterance_id=request["utterance_id"])

    async def begin(self):
        await self.enable()
        request = self.select()
        assert (await self.speak(request))["state"] == "accepted"
        return request


class SpeechTests(unittest.IsolatedAsyncioTestCase):
    async def rig(self):
        r = Rig()
        await r.start()
        self.addAsyncCleanup(r.output.stop)
        return r

    def refused(self, result, code):
        self.assertIsInstance(result, OperationFailure)
        self.assertEqual(result.code, "speech." + code)

    async def test_t01_identity_shape_and_sources(self):
        r = await self.rig()
        self.assertEqual((await r.caps())["availability"], "muted")
        await r.enable()
        req = r.select()
        for field in req:
            self.refused(await r.speak({k: v for k, v in req.items() if k != field}), "invalid")
        self.refused(await r.speak(dict(req, subject="session")), "invalid")
        self.refused(await r.speak(dict(req, proof=fresh(size=32))), "denied")
        self.refused(await r.call("status", utterance_id=fresh()), "not_found")
        r.host.permissions({"silence", "enable"})
        self.refused(await r.speak(req), "denied")
        self.refused(await r.target(req), "denied")
        self.refused(r.select(), "denied")
        r.host.permissions(RIGHT_SET)
        await r.enable()
        d = fixture(END)
        for rev, change in enumerate((dict(discord=True), dict(fixture=False),
                                      dict(local_read_aloud=False), dict(provider="unknown"),
                                      dict(conversation="X"), dict(turn=2)), 2):
            r.host.present(replace(d, revision=rev, sources=(
                replace(d.sources[0], **change), d.sources[1])))
            self.refused(r.select(), "source_invalid")
        self.assertEqual(r.engine.starts, 0)

    async def test_t02_read_only_and_explicit_replay(self):
        r = await self.rig()
        await r.enable()
        for _ in range(2):
            r.host.present(fixture(END))
            self.assertEqual((await r.caps())["availability"], "ready")
        self.assertEqual(r.engine.starts, 0)
        first = r.select()
        self.assertEqual((await r.speak(first))["state"], "accepted")
        for _ in range(2):
            self.assertEqual((await r.target(first))["effect"], "none")
        e = r.engine
        e.signal("synthesizing")
        self.assertEqual((await r.target(first))["state"], "synthesizing")
        self.assertTrue(e.commit())
        e.signal("queued")
        self.assertEqual((await r.target(first))["effect"], "possible")
        e.signal("playback_observed")
        self.assertEqual((await r.target(first))["state"], "playing")
        e.signal("natural_end", "idle_confirmed", "released")
        self.assertEqual((await r.target(first, "cancel"))["state"], "completed")
        second = r.select()
        self.assertNotEqual(first["grant_id"], second["grant_id"])
        await r.speak(second)
        self.assertTrue(e.commit())
        self.assertEqual(e.submissions, [e.a, e.a])

    async def test_t03_concurrent_duplicates_swaps_and_mutable_caller(self):
        r = await self.rig()
        await r.enable()
        event = fresh()
        req = r.select(event)
        self.assertEqual(req["grant_id"], r.select(event)["grant_id"])
        with ThreadPoolExecutor(32) as pool:
            results = await asyncio.gather(*(asyncio.get_running_loop().run_in_executor(
                pool, lambda: asyncio.run(r.speak(req))) for _ in range(32)))
        self.assertTrue(all(x == results[0] for x in results))
        self.assertEqual(r.engine.starts, 1)
        for change in (dict(text="別"), dict(voice_id=fresh()), dict(device_id=fresh()),
                       dict(grant_id=fresh()), dict(origin=dict(req["origin"], display_revision=2))):
            self.refused(await r.speak(dict(req, **change)), "id_conflict")
        self.refused(await r.speak(dict(req, utterance_id=fresh())), "denied")
        req["origin"]["turn"] = 1
        req["text"] = "別"
        self.assertEqual(r.engine.job.text, fixture(END).reply)
        self.assertTrue(r.engine.commit())
        self.assertFalse(r.engine.commit())
        self.assertEqual(r.engine.submissions, [r.engine.a])

    async def disturb(self, r, req, cause):
        if cause == "cancel":
            await r.target(req, "cancel")
        elif cause == "mute":
            await r.call("mute")
        elif cause == "display":
            r.host.present(replace(fixture(END), revision=2))
        elif cause == "expiry":
            r.clock.advance(10)
            r.host.poll()
        else:
            r.host.protect(cause)

    async def test_t04_t05_stop_before_and_after_commit(self):
        for committed in (False, True):
            for cause in ("cancel", "revoked", "display", "source_invalid", "expiry",
                          "mute", "locked", "device_lost", "shutdown", "suspended"):
                with self.subTest(committed=committed, cause=cause):
                    r = await self.rig()
                    if cause == "expiry":
                        r.host.present(replace(fixture(10 * MS), revision=2))
                    req = await r.begin()
                    e = r.engine
                    if committed:
                        self.assertTrue(e.commit())
                    await self.disturb(r, req, cause)
                    self.assertFalse(e.commit())
                    self.assertEqual(e.commits, int(committed))
                    if cause != "shutdown":
                        rec = await r.target(req)
                        self.assertEqual(rec["state"], "stopping" if committed else "cancelled")
                    if committed:
                        e.signal("natural_end", "idle_confirmed")
                    else:
                        e.signal("rejected_before_submit")
                    e.signal("released")
                    if cause != "shutdown":
                        self.assertEqual((await r.target(req))["state"], "cancelled")
                    self.assertEqual(e.releases, 1)
                    await r.output.stop()
        r = await self.rig()
        await r.enable()
        req = r.select()
        self.assertEqual((await r.target(req, "cancel"))["state"], "cancelled")
        self.assertEqual((await r.speak(req))["effect"], "none")
        self.assertEqual(r.engine.starts, 0)

    async def test_t06_communication_loss_and_collection(self):
        r = await self.rig()
        await r.enable()
        req = r.select()
        link = r.reader._link = SimpleNamespace(release=lambda key: released.append(key))
        released = []

        async def lost(op, value, *, timeout):
            self.assertEqual(timeout, 1.0)
            result = await r.handlers[op](value)
            link.result = lambda key: result
            raise OutcomeUnknown("rpc")

        link.acall = lost
        self.assertEqual(await r.reader.send("speak", req), Unconfirmed("rpc"))
        self.assertEqual(r.reader.collect("rpc"), await r.target(req))
        self.assertEqual(released, ["rpc"])
        with self.assertRaises(KeyError):
            r.reader.collect("other")
        self.assertTrue(r.engine.commit())
        link.acall = AsyncMock(side_effect=asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError):
            await r.reader.send("status", r.issue("status", utterance_id=req["utterance_id"]))
        self.assertEqual(r.engine.stops, 0)
        link.acall = AsyncMock(side_effect=TimeoutError())
        cancel = r.issue("cancel", utterance_id=req["utterance_id"])
        self.assertEqual(await r.reader.send("cancel", cancel), Unconfirmed())
        self.assertEqual((await r.target(req))["state"], "stopping")
        self.assertEqual((r.engine.starts, r.engine.stops), (1, 1))

    async def test_t07_stop_deadline_uses_arrival_time(self):
        for elapsed in (999, 1000, 1001):
            r = await self.rig()
            req = await r.begin()
            e = r.engine
            e.commit()
            e.stop_result = "uncertain"
            await r.target(req, "cancel")
            e.signal("natural_end")
            idle = e.event("idle_confirmed")
            r.clock.advance(elapsed)
            e.emit(idle)
            rec = await r.target(req)
            if elapsed <= 1000:
                self.assertEqual((rec["state"], rec["stop"]), ("cancelled", "confirmed"))
            else:
                self.assertEqual((rec["state"], rec["stop"]), ("unknown", "unconfirmed"))
                self.assertEqual((await r.caps())["availability"], "quarantined")
                self.refused(await r.enable(), "blocked")
            e.signal("released")

    async def test_t08_mute_replay_and_first_stop_wins(self):
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        old = r.issue("unmute", expected_policy_revision=(await r.caps())["policy_revision"])
        self.refused(await r.call("cancel", utterance_id=fresh()), "not_found")
        self.assertEqual(r.engine.stops, 0)
        m = r.issue("mute")
        a = await r.handlers["mute"](m)
        self.assertTrue(a["muted"] and a["blocked"])
        self.assertEqual(await r.handlers["mute"](m), a)
        r.clock.advance(900)
        b = await r.call("mute")
        self.assertGreater(b["policy_revision"], a["policy_revision"])
        self.refused(await r.handlers["unmute"](old), "stale")
        self.refused(r.select(), "blocked")
        await r.target(req, "cancel")
        r.clock.advance(101)
        r.host.poll()
        self.assertEqual((await r.target(req))["reason"], "stop_timeout")
        self.assertEqual(r.engine.stops, 1)

    async def test_t09_bytes_turn_and_start_boundary(self):
        r = await self.rig()
        await r.enable()
        for rev, text in enumerate(("", " ", " x", "x ", "a\x00", "\ud800", "あ"*171), 2):
            r.host.present(replace(fixture(END), reply=text, revision=rev))
            self.refused(r.select(), "invalid")
        for rev, length in enumerate((511, 512), 12):
            text = "<" + "x" * (length - 1)
            r.host.present(replace(fixture(END), reply=text, revision=rev))
            req = r.select()
            self.refused(await r.speak(dict(req, origin=dict(req["origin"], turn=True))), "invalid")
            await r.speak(req)
            self.assertEqual(r.engine.job.text, text)
            r.clock.advance(4999 if length == 511 else 5000)
            self.assertEqual(r.engine.commit(), length == 511)
            if length == 511:
                r.clock.advance(2)
                r.host.poll()
                self.assertEqual(r.engine.stops, 0)
                r.engine.signal("natural_end", "idle_confirmed")
            else:
                self.assertEqual((await r.target(req))["reason"], "start_expired")
            r.engine.signal("released")

    async def test_t10_inventory_lock_and_no_fallback(self):
        r = await self.rig()
        p = r.engine.inventory
        for rev, (change, expected) in enumerate((
                (dict(voices=()), "no_voice"), (dict(devices=()), "no_device"),
                (dict(locked=True), "locked"), (dict(usable=False), "unavailable"),
                (dict(devices=tuple(Item(fresh(), "A") for _ in range(17))), "unavailable")), 2):
            r.host.observe(replace(p, inventory_revision=rev, **change))
            caps = await r.caps()
            self.assertEqual(caps["availability"], expected)
            if expected == "unavailable":
                self.assertFalse(caps["voices"] or caps["devices"])
        r = await self.rig()
        req = await r.begin()
        e = r.engine
        e.inventory = replace(e.inventory, inventory_revision=2, devices=e.inventory.devices[1:])
        self.assertFalse(e.commit())
        self.assertEqual((await r.target(req))["state"], "cancelled")
        self.assertEqual(e.submissions, [])

    async def test_t11_only_displayed_reply_and_engine_rejection(self):
        r = await self.rig()
        await r.enable()
        for rev, kind in enumerate(("acknowledged", "unknown", "clarify", "insufficient_evidence"), 2):
            r.host.present(replace(fixture(END), revision=rev, kind=kind, reply="表示文"))
            if rev < 4:
                self.refused(r.select(), "source_invalid")
                continue
            req = r.select()
            self.assertEqual(req["text"], "表示文")
            r.engine.reject = True
            await r.speak(req)
            self.assertEqual((await r.target(req))["state"], "failed")
        self.assertFalse(r.engine.submissions)

    async def test_t12_partial_startup_cleanup_and_restart(self):
        r = Rig()
        with r.host.startup():
            output = output_factory(r.context, {})
            r.context.core.publish_usage.side_effect = RuntimeError()
            with self.assertRaises(RuntimeError):
                await output.start()
        self.assertTrue(await output.stop())
        self.assertTrue(await output.stop())
        self.assertTrue(r.engine.closed)
        r = await self.rig()
        req = await r.begin()
        self.assertNotIn(req["text"], repr(r.engine.job))
        self.assertNotIn(req["text"], repr(r.host._gate.entries))
        self.assertNotIn(req["proof"], repr(r.host._gate.entries))
        await r.output.stop()
        self.assertTrue(r.output._watcher.done())
        self.assertIsNone(r.engine.job)
        self.assertFalse(r.host._gate.proofs or r.host._gate.entries)
        new = await self.rig()
        self.refused(await new.reader.send("speak", req), "stale_generation")
        self.refused(await new.speak(req), "denied")

    async def test_t13_registration(self):
        for plan, trusted in ((replace(PLAN, placements=(Placement.PROCESS, Placement.LOCAL)), True),
                              (replace(PLAN, output_sha256="0"*64), True), (PLAN, False)):
            r = Rig()
            with self.assertRaises(PermissionError):
                await r.start(plan, trusted)
            await r.output.stop()
            self.refused(r.select(), "denied")
        r = Rig()
        with self.assertRaises(PermissionError):
            output_factory(r.context, {})
        with r.host.startup():
            output = output_factory(r.context, {})
            self.refused(r.issue("capabilities"), "denied")
            with self.assertRaises(PermissionError):
                output_factory(r.context, {})
        await output.stop()
        r = await self.rig()
        self.assertEqual(set(r.handlers), set(RIGHTS))
        for handler in r.handlers.values():
            self.assertTrue(inspect.iscoroutinefunction(handler))
            self.assertEqual(list(inspect.signature(handler).parameters), ["request"])

    async def test_t14_proof_lifetime_reuse_and_permission_loss(self):
        for age in (1999, 2000):
            r = await self.rig()
            await r.enable()
            req = r.select()
            r.clock.advance(age)
            rec = await r.speak(req)
            if age == 2000:
                self.refused(rec, "denied")
                self.assertFalse(r.engine.starts)
                continue
            status = r.issue("status", utterance_id=req["utterance_id"])
            self.refused(await r.handlers["cancel"](status), "denied")
            old = await r.handlers["status"](status)
            r.engine.commit()
            self.assertEqual(await r.handlers["status"](status), old)
            self.assertEqual((await r.speak(req))["effect"], "possible")
            r.host.permissions({"read_own", "stop_own"})
            self.assertEqual((await r.target(req))["state"], "stopping")
            r.host.permissions(set())
            self.refused(await r.handlers["status"](status), "denied")

    async def test_t15_order_gaps_conflicts_and_late_release(self):
        for first in ("natural_end", "idle_confirmed"):
            r = await self.rig()
            req = await r.begin()
            e = r.engine
            e.commit()
            one = e.event(first)
            two = e.event("idle_confirmed" if first == "natural_end" else "natural_end")
            e.emit(two)
            e.emit(two)
            self.assertEqual((await r.target(req))["state"], "accepted")
            e.emit(one)
            self.assertEqual((await r.target(req))["state"], "completed")
            self.assertEqual(await r.speak(), TemporaryUnavailable("speech.busy"))
            r.clock.advance(1000)
            e.signal("released")
            self.assertEqual(r.host._gate.last_release_ns, 1000 * MS)
            await r.speak()
            e.emit(one)
            self.assertEqual(e.stops, 0)
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        event = r.engine.event("natural_end")
        r.engine.emit(event)
        r.engine.emit(replace(event, kind="idle_confirmed"))
        self.assertEqual((await r.target(req))["state"], "unknown")
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        r.engine.signal("idle_confirmed")
        r.clock.advance(30000)
        r.host.poll()
        r.engine.signal("natural_end")
        self.assertEqual((await r.target(req))["state"], "stopping")
        r.clock.advance(1001)
        r.host.poll()
        self.assertEqual((await r.target(req))["state"], "unknown")
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        r.engine.signal("natural_end", "idle_confirmed")
        r.clock.advance(1001)
        r.engine.signal("released")
        self.assertEqual((await r.caps())["availability"], "quarantined")
        self.assertEqual((await r.target(req))["state"], "completed")

    async def test_t16_explicit_recovery(self):
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        r.engine.signal("fault")
        for field in vars(SAFE):
            self.assertFalse(await r.host.recover(replace(SAFE, **{field: False}), MockEngine(r.clock, 2)))
        await r.engine.close(END)
        bad = MockEngine(r.clock, 2)
        bad.probe = AsyncMock(side_effect=RuntimeError())
        self.assertFalse(await r.host.recover(SAFE, bad))
        self.assertTrue(bad.closed)
        self.assertEqual((await r.caps())["availability"], "quarantined")
        r.engine = MockEngine(r.clock, 2)
        self.assertTrue(await r.host.recover(SAFE, r.engine))
        self.assertEqual((await r.caps())["availability"], "muted")
        self.refused(r.select(), "muted")
        await r.enable()
        self.assertEqual((await r.target(req))["state"], "unknown")
        self.assertEqual(r.engine.starts, 0)
        await r.speak()
        self.assertTrue(r.engine.commit())

    async def test_t17_generation_capacity_and_rotation(self):
        r = await self.rig()
        await r.enable()
        for i in range(1024):
            if i % 20 == 0:
                r.clock.advance(2000)
                await asyncio.sleep(0)
            req = r.select()
            if i < 1023:
                await r.target(req, "cancel")
        await r.speak(req)
        self.assertTrue(r.engine.commit())
        self.assertEqual(r.select(), TemporaryUnavailable("speech.full"))
        self.assertEqual((await r.target(req, "cancel"))["state"], "stopping")
        new = MockEngine(r.clock, 2).inventory
        old = r.host.generation
        self.assertFalse(r.host.rotate(SAFE, new, discard_history=True))
        self.assertEqual(r.host.generation, old)
        event = r.engine.event("natural_end")
        r.engine.emit(event)
        r.engine.signal("idle_confirmed", "released")
        self.assertEqual((await r.target(req))["state"], "cancelled")
        self.assertTrue(r.host.rotate(SAFE, new, discard_history=True))
        self.assertNotEqual(r.host.generation, old)
        self.assertTrue((await r.caps())["muted"])
        self.assertFalse(r.host._gate.entries)
        self.refused(await r.speak(req), "denied")
        self.refused(r.host.issue("status", old, utterance_id=req["utterance_id"]), "stale_generation")

    async def test_t18_reserved_proofs_rpc_saturation_and_limits(self):
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        r.clock.advance(2000)
        for _ in range(56):
            self.assertIsInstance(r.issue("capabilities"), dict)
        self.assertEqual(r.issue("capabilities"), TemporaryUnavailable("speech.busy"))
        for _ in range(8):
            self.assertIsInstance(r.issue("cancel", utterance_id=fresh()), dict)
        self.assertEqual(r.issue("mute"), TemporaryUnavailable("speech.busy"))
        self.assertEqual(r.engine.stops, 1)
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        r.clock.advance(29999)
        r.host.poll()
        self.assertEqual(r.engine.stops, 0)
        r.clock.advance(1)
        r.host.poll()
        self.assertEqual((await r.target(req))["reason"], "run_limit")
        self.assertEqual(r.engine.stops, 1)
        r = await self.rig()
        req = await r.begin()
        r.engine.commit()
        latch = asyncio.Event()
        r.reader._link = SimpleNamespace(acall=lambda *a, **kw: latch.wait())
        waiting = [asyncio.create_task(r.reader.send("capabilities", r.issue("capabilities")))
                   for _ in range(SETTINGS.max_requests)]
        await asyncio.sleep(0)
        self.assertTrue(all(not t.done() for t in waiting))
        r.host.protect("revoked")
        self.assertEqual(r.engine.stops, 1)
        latch.set()
        await asyncio.gather(*waiting)

    async def test_t18_service_watch_survives_request_completion(self):
        r = await self.rig()
        await r.begin()
        self.assertTrue(r.engine.commit())
        r.clock.advance(30000)
        # 監視周期の検証と分け、通常のタイマーでもRPC後に自走することを確かめる。
        async with asyncio.timeout(2):
            while not r.engine.stops:
                await asyncio.sleep(.01)
        self.assertEqual(r.engine.stops, 1)
        r.engine.signal("idle_confirmed", "released")

    async def test_t18_watch_delay_with_virtual_scheduler(self):
        r = await self.rig()
        await r.begin()
        self.assertTrue(r.engine.commit())
        # 実時間の待ち上限とは別に、監視が指定した周期で仮想時計を進める。
        # 期限の1 ms前に監視した直後に閾値を越える場合を測る。
        r.clock.advance(29999)
        detected = asyncio.Event()

        async def sleep(seconds):
            if r.engine.stops:
                detected.set()
                await asyncio.Event().wait()
            r.clock.advance(round(seconds * 1000))
            await asyncio.sleep(0)

        r.output._sleep = sleep
        await asyncio.wait_for(detected.wait(), 2)
        detected_ns, = r.engine.stop_times_ns
        self.assertLessEqual(0, detected_ns - 30000 * MS)
        self.assertLessEqual(detected_ns - 30000 * MS, 50 * MS)
        self.assertEqual(detected_ns - 30000 * MS, 24 * MS)
        r.engine.signal("idle_confirmed", "released")

    async def test_t04_t05_worker_cancel_race(self):
        r = await self.rig()
        await r.enable()
        e = r.engine
        with ThreadPoolExecutor(2) as pool:
            for _ in range(16):
                req = r.select()
                await r.speak(req)
                barrier = threading.Barrier(2, timeout=3)

                def commit():
                    barrier.wait()
                    return e.commit()

                def cancel():
                    barrier.wait()
                    return r.issue("cancel", utterance_id=req["utterance_id"])

                started, token = await asyncio.gather(*(
                    asyncio.get_running_loop().run_in_executor(pool, fn) for fn in (commit, cancel)))
                result = await r.handlers["cancel"](token)
                if started:
                    self.assertEqual((result["state"], result["effect"]), ("stopping", "possible"))
                    e.signal("idle_confirmed")
                else:
                    self.assertEqual((result["state"], result["effect"]), ("cancelled", "none"))
                e.signal("released")
                self.assertEqual((await r.target(req))["state"], "cancelled")
                r.clock.advance(2000)
        self.assertEqual(e.stops, 16)
        self.assertEqual(e.commits, len(e.submissions))

    async def test_t06_t08_switch_timeout_requires_fresh_inspection(self):
        r = await self.rig()
        req = r.issue("unmute", expected_policy_revision=1)
        r.reader._link = SimpleNamespace(acall=AsyncMock(side_effect=TimeoutError()))
        self.assertEqual(await r.reader.send("unmute", req), Unconfirmed())
        self.refused(await r.handlers["unmute"](req), "denied")
        self.refused(r.select(), "blocked")
        self.refused(await r.enable(), "blocked")

        async def reply(op, request, *, timeout):
            return await r.handlers[op](request)

        r.reader._link.acall = reply
        await r.reader.send("capabilities", r.issue("capabilities"))
        self.assertFalse((await r.enable())["muted"])
        req = r.select()
        await r.call("mute")
        await r.enable()
        self.assertEqual((await r.speak(req))["state"], "cancelled")
        self.assertEqual(r.engine.starts, 0)

    async def test_t07_t12_uncertain_cleanup_and_worker_failure(self):
        r = Rig()
        await r.start()
        req = await r.begin()
        r.engine.commit()
        r.engine.close_result = "uncertain"
        with self.assertRaisesRegex(RuntimeError, "cleanup_unconfirmed"):
            await r.output.stop()
        self.assertFalse(await r.output.stop())
        self.assertTrue(r.output._watcher.done())
        self.refused(await r.speak(req), "denied")
        r = await self.rig()
        req = await r.begin()
        r.engine.signal("rejected_before_submit", "released")
        self.assertEqual((await r.target(req))["state"], "failed")

    async def test_t15_generated_between_dispatch_and_engine_acceptance(self):
        r = await self.rig()
        req = await r.begin()
        e = r.engine
        self.assertTrue(e.commit())
        accept = e.request_stop
        pending = []

        with ThreadPoolExecutor(1) as worker:
            def delayed_accept(key):
                # SO-02 が要求を送った後でも、worker が先に採番できる。
                r.clock.advance(1)
                pending.append(worker.submit(e.event, "idle_confirmed").result(timeout=2))
                return accept(key)

            e.request_stop = delayed_accept
            await r.target(req, "cancel")
        e.emit(pending[0])
        self.assertEqual((await r.target(req))["state"], "stopping")
        # 同じ時計値のまま、受理後の再照合だけを採用する。
        current = e.event("idle_confirmed")
        self.assertEqual(current.monotonic_ns, pending[0].monotonic_ns)
        e.emit(current)
        e.signal("released")
        self.assertEqual((await r.target(req))["stop"], "confirmed")

    async def test_t12_shutdown_at_commit_instant(self):
        r = await self.rig()
        await r.begin()
        self.assertTrue(r.engine.commit())
        gate = r.host._gate
        entry = gate.slot.entry
        self.assertTrue(await r.output.stop())
        self.assertEqual(r.clock(), 0)
        self.assertEqual((entry.state, entry.stop, entry.reason),
                         ("cancelled", "confirmed", "shutdown"))
        self.assertEqual((r.engine.stops, r.engine.releases, gate.last_release_ns), (1, 1, 0))
        self.assertTrue(r.engine.closed)
        self.assertIsNone(r.engine.job)
        self.assertIsNone(gate.slot)
        self.assertFalse(gate.quarantined)
        self.assertTrue(await r.output.stop())
        self.assertEqual(r.engine.releases, 1)

    async def test_t07_t12_shutdown_after_unknown_requires_idle(self):
        for cause, evidence in (("timeout", "release_only"), ("timeout", "idle"),
                                ("fault", "already_released"), ("fault", "idle")):
            with self.subTest(cause=cause, evidence=evidence):
                r = await self.rig()
                req = await r.begin()
                e = r.engine
                self.assertTrue(e.commit())
                entry = r.host._gate.slot.entry
                if cause == "timeout":
                    await r.target(req, "cancel")
                    r.clock.advance(1001)
                    r.host.poll()
                else:
                    e.signal("fault")
                before = await r.target(req)
                self.assertEqual((before["state"], before["stop"]), ("unknown", "unconfirmed"))

                if evidence == "release_only":
                    async def release_only(deadline_ns):
                        e.signal("released")
                        return "released"

                    e.close = release_only
                elif evidence == "already_released":
                    e.signal("released")

                if evidence == "idle":
                    # 通常の mock.close は受理後の静止を再照合し、最後に解放する。
                    self.assertTrue(await r.output.stop())
                else:
                    with self.assertRaisesRegex(RuntimeError, "speech.cleanup_unconfirmed"):
                        await r.output.stop()
                self.assertEqual(await r.output.stop(), evidence == "idle")
                self.assertEqual(entry.record(), before)
                self.assertTrue(r.host._gate.quarantined)
                self.assertEqual((e.stops, e.releases), (1, 1))

    async def test_t12_release_without_accepted_stop_is_not_success(self):
        r = await self.rig()
        await r.begin()
        self.assertTrue(r.engine.commit())
        entry = r.host._gate.slot.entry
        # ラッチせず応答不明。解放時に通常の静止通知が届いても停止とは結べない。
        r.engine.request_stop = lambda key: "uncertain"
        with self.assertRaisesRegex(RuntimeError, "cleanup_unconfirmed"):
            await r.output.stop()
        self.assertEqual(r.engine.releases, 1)
        self.assertEqual((entry.state, entry.reason), ("unknown", "evidence_missing"))
        self.assertTrue(r.host._gate.quarantined)
        self.assertFalse(await r.output.stop())

    async def test_t15_plain_engine_receipt_and_delayed_delivery(self):
        # 内部の受理記録を使わない SO-03 互換の通常応答でも、受理後の証拠が必要。
        for response in ("requested", "already_idle"):
            r = await self.rig()
            req = await r.begin()
            e = r.engine
            self.assertTrue(e.commit())
            old = e.event("idle_confirmed")
            e.request_stop = lambda key: response
            await r.target(req, "cancel")
            e.emit(old)
            self.assertEqual((await r.target(req))["state"], "stopping")
            e.signal("idle_confirmed", "released")
            self.assertEqual((await r.target(req))["stop"], "confirmed")
            self.assertEqual(r.clock(), 0)

    async def test_t15_unseen_idle_at_stop_instant(self):
        r = await self.rig()
        req = await r.begin()
        e = r.engine
        e.commit()
        old = e.event("idle_confirmed")
        await r.target(req, "cancel")
        e.emit(old)
        self.assertEqual((await r.target(req))["state"], "stopping")
        e.signal("idle_confirmed", "released")
        self.assertEqual((await r.target(req))["stop"], "confirmed")

    async def test_t05_late_protection_does_not_extend_due_stop(self):
        for deadline, cause in ((30000, "run_limit"), (100, "source_invalid")):
            r = await self.rig()
            if deadline == 100:
                r.host.present(replace(fixture(deadline * MS), revision=2))
            req = await r.begin()
            r.engine.commit()
            r.clock.advance(deadline + 10)
            delayed = r.engine.event("idle_confirmed")
            r.clock.advance(10)
            r.host.protect("locked")
            r.engine.emit(delayed)
            self.assertEqual((await r.target(req))["state"], "stopping")
            self.assertEqual((await r.target(req))["reason"], cause)
            r.clock.advance(981)
            self.assertEqual((await r.target(req))["reason"], "stop_timeout")
            self.assertEqual(r.engine.stops, 1)

    async def test_t16_concurrent_recovery_keeps_selected_engine(self):
        r = await self.rig()
        await r.begin()
        r.engine.commit()
        r.engine.signal("fault")
        await r.engine.close(END)
        replacement = MockEngine(r.clock, 2)
        entered, proceed = asyncio.Event(), asyncio.Event()

        async def probe():
            entered.set()
            await proceed.wait()
            return replacement.inventory

        replacement.probe = AsyncMock(side_effect=probe)
        first = asyncio.create_task(r.host.recover(SAFE, replacement))
        await entered.wait()
        second = asyncio.create_task(r.host.recover(SAFE, replacement))
        await asyncio.sleep(0)
        proceed.set()
        self.assertEqual(await asyncio.gather(first, second), [True, False])
        self.assertFalse(replacement.closed)
        replacement.probe.assert_awaited_once()
        r.engine = replacement
        await r.begin()
        self.assertTrue(replacement.commit())

    async def test_t15_stale_idle_and_buffered_evidence(self):
        r = await self.rig()
        req = await r.begin()
        e = r.engine
        e.commit()
        end = e.event("natural_end")
        idle = e.event("idle_confirmed")
        e.emit(idle)
        await r.target(req, "cancel")
        e.emit(end)
        self.assertEqual((await r.target(req))["state"], "stopping")
        e.signal("idle_confirmed", "released")
        self.assertEqual((await r.target(req))["stop"], "confirmed")


class ReaderService:
    def __init__(self, context, config):
        self.reader = register_requester(context)
        self.core = context.core

    async def start(self):
        await self.core.publish_usage(Usage(OperatingState.RUNNING, True, 0, 8))

    async def run(self):
        await asyncio.Event().wait()

    async def stop(self):
        await self.reader.close()


class PausedContext:
    """処理中の通常 RPC を公開 provide の境界で保持し、Core の実際の上限に達する。"""

    def __init__(self, context):
        self.original = context

    def __getattr__(self, name):
        return getattr(self.original, name)

    def provide(self, contract, handlers):
        async def inspect_later(request):
            if len(queue) < SETTINGS.max_requests:
                queue.append(True)
                if len(queue) == SETTINGS.max_requests:
                    full.set()
                await unblock.wait()
            return await handlers["capabilities"](request)

        queue = []
        full, unblock = self.original_events
        self.original.provide(contract, dict(handlers, capabilities=inspect_later))


def paused_output(context, config):
    wrapped = PausedContext(context)
    wrapped.original_events = asyncio.Event(), asyncio.Event()
    output = output_factory(wrapped, config)
    output.events = wrapped.original_events
    return output


class LocalConnection(unittest.IsolatedAsyncioTestCase):
    async def test_t13_real_core_local_route(self):
        clock = Clock()
        engine = MockEngine(clock)
        host = Host(PLAN, engine, clock)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            group = HybridGroup(SETTINGS, FileStore(root / "history", root / "archive",
                                retention=timedelta(days=1), batch_size=16, flush_interval=.05))
            for name, provides, factory in (
                    ("speaker", (CONTRACT,), __name__ + ":paused_output"),
                    ("reader", (), __name__ + ":ReaderService")):
                group.register_module(ModuleSpec(name, ModuleKind.ADAPTER),
                                      ModuleAdvertisement(name, "1", provides), factory,
                                      {}, Placement.LOCAL)
            runtime = Runtime(group)
            try:
                with host.startup():
                    await runtime.start()
                    host.seal(PLAN, "session", RIGHT_SET, END, trusted_only=True, safety=SAFE)
                reader = group.client("reader")
                link = reader.context.core
                await link.bind(CONTRACT.key, "speaker", timeout=1.0)
                route = await link.prepare(CONTRACT.key, timeout=1.0)
                try:
                    async def call(op, **kw):
                        request = host.issue(op, host.generation, **kw)
                        return await route.acall(op, request, timeout=1.0)

                    self.assertFalse((await call("unmute", expected_policy_revision=1))["muted"])
                    host.present(fixture(END))
                    active = host.select(host.generation, fresh(), engine.voice, engine.a)
                    await route.acall("speak", active, timeout=1.0)
                    self.assertTrue(engine.commit())
                    full, unblock = host._output.events
                    callers = [asyncio.create_task(call("capabilities"))
                               for _ in range(SETTINGS.max_requests)]
                    try:
                        await asyncio.wait_for(full.wait(), timeout=1)
                        self.assertIsInstance(await call("capabilities"), TemporaryUnavailable)
                        self.assertIsInstance(await call("mute"), TemporaryUnavailable)
                        self.assertEqual(engine.stop_times_ns, [0])
                        clock.advance(999)
                        self.assertIsInstance(await call("cancel", utterance_id=active["utterance_id"]),
                                              TemporaryUnavailable)
                        self.assertEqual(engine.stop_times_ns, [0])
                        clock.advance(1)
                        engine.signal("idle_confirmed", "released")
                    finally:
                        unblock.set()
                        results = await asyncio.gather(*callers)
                    self.assertTrue(all(x["current"]["muted"] for x in results))
                    self.assertEqual(results[0]["current"]["policy_revision"], 3)
                    rec = await call("status", utterance_id=active["utterance_id"])
                    self.assertEqual((rec["stop"], rec["reason"]), ("confirmed", "muted"))
                    self.assertFalse((await call("unmute", expected_policy_revision=3))["muted"])
                    host.present(fixture(END))
                    req = host.select(host.generation, fresh(), engine.voice, engine.a)
                    rec = await route.acall("speak", req, timeout=1.0)
                    self.assertEqual(rec["state"], "accepted")
                    self.assertEqual(await call("status", utterance_id=req["utterance_id"]), rec)
                    self.assertEqual((await call("cancel", utterance_id=req["utterance_id"]))["state"],
                                     "cancelled")
                    self.assertTrue((await call("mute"))["muted"])
                finally:
                    await route.close()
            finally:
                await runtime.stop()
            self.assertTrue(engine.closed)
            for path in root.rglob("*"):
                if path.is_file():
                    self.assertNotIn(req["proof"].encode(), path.read_bytes())
                    self.assertNotIn(req["text"].encode(), path.read_bytes())
