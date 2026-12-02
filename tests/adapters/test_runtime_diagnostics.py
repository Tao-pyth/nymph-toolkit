# SPDX-License-Identifier: Apache-2.0
import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import socket
from threading import Thread
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from examples.runtime_diagnostics_demo import add_weather, configure
from nymph_toolkit.adapters.discord_voice import factory as voice_factory
from nymph_toolkit.contracts import (
    ActivityKey, ActivityRequest, ActivityState, BindingKey, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement, RuntimeFailure,
)
from nymph_toolkit.contracts.voice import VOICE_CONTRACT
from nymph_toolkit.contracts.diagnostics import validate_report
from nymph_toolkit.diagnostics import BrowserLauncher, DiagnosticSession, ReportPublisher
from nymph_toolkit.diagnostics._viewer import Server, View
from tests.doubles.integration import KEY
from tests.doubles.scenario import invoke, make_group, until

STAMP = datetime(2026, 11, 28, tzinfo=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class BrowserLauncherTests(unittest.IsolatedAsyncioTestCase):

    async def test_adapter_declarations_are_projected_before_runtime_start(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            group, _ = make_group(root)
            add_weather(group)
            config_path = root / "voice.json"
            config = {"token_env": "CUSTOM_VOICE_TOKEN", "credentials_file": str(root / "test.conf"),
                      "guild_id": "123", "voice_channel_id": "456", "node_executable": sys.executable,
                      "node_modules_path": str(root), "model_path": str(root)}
            config_path.write_text(json.dumps(config), encoding="utf-8")
            adapter_config = {"config_file": str(config_path)}
            group.register_module(ModuleSpec("voice", ModuleKind.ADAPTER),
                                  ModuleAdvertisement("voice", "test", (VOICE_CONTRACT,)),
                                  "nymph_toolkit.adapters.discord_voice:factory",
                                  adapter_config,
                                  Placement.PROCESS)
            launcher = BrowserLauncher(group, owner_id="requester")
            try:
                url = await launcher.open()
                async with asyncio.timeout(5):
                    while not (snapshot := await fetch(url + "api/snapshot"))["adapters"]:
                        await asyncio.sleep(.025)
                self.assertEqual(snapshot["state"], "new")
                self.assertEqual(snapshot["adapters"], {"requester": [], "weather": [], "voice": [
                    {"id": "guild-id", "label": "サーバーID", "kind": "decimal-id"},
                    {"id": "voice-channel-id", "label": "音声チャンネルID", "kind": "decimal-id"},
                    {"id": "bot-token", "label": "Discord Botトークン", "kind": "credential"}
                ]})
                self.assertNotIn("CUSTOM_VOICE_TOKEN", json.dumps(snapshot))
                self.assertNotIn("test.conf", json.dumps(snapshot))
                context = SimpleNamespace(settings=SimpleNamespace(max_frame_bytes=65536), provide=lambda *_: None)
                initial = voice_factory(context, adapter_config)
                config_path.write_text(json.dumps({**config, "guild_id": "999"}), encoding="utf-8")
                self.assertEqual(initial.config["guild_id"], "123")
                self.assertEqual(voice_factory(context, adapter_config).config["guild_id"], "999")
            finally:
                await launcher.close()
    async def test_fixed_loopback_port_cannot_be_shared(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            launcher = BrowserLauncher(make_group(root / "first")[0], owner_id="requester")
            duplicate = BrowserLauncher(make_group(root / "second")[0], owner_id="requester")
            try:
                url = f"http://127.0.0.1:{port}/"
                self.assertEqual(await launcher.open(port=port), url)
                self.assertIsNone(await duplicate.open(port=port))
                self.assertEqual((await fetch(url + "api/snapshot"))["run_id"], launcher.diagnostics.run_id)
                self.assertEqual(launcher.runtime.state.value, "new")
            finally:
                await duplicate.close()
                await launcher.close()

    async def test_owner_revision_and_cooperative_commands(self):
        with TemporaryDirectory() as directory:
            group, _ = make_group(Path(directory), Placement.LOCAL, Placement.PROCESS)
            launcher = BrowserLauncher(group, owner_id="requester")
            try:
                await launcher.open()
                self.assertEqual(launcher.runtime.state.value, "new")
                context = {"run_id": launcher.diagnostics.run_id}
                self.assertEqual(launcher._command("start_runtime", context), {"status": "accepted"})
                self.assertEqual(launcher._command("start_runtime", context), {"status": "not_available"})
                await asyncio.wait_for(launcher._job, 10)
                manager = group.activities
                key = ActivityKey("requester", "target")
                outside = ActivityKey("provider", "outside")
                manager.submit_remote(ActivityRequest(key, "target", None, timedelta(seconds=30)), "provider", "work")
                manager.submit_remote(ActivityRequest(outside, "outside", None, timedelta(seconds=30)), "provider", "work")
                await until(lambda: manager.snapshot(key).state == ActivityState.RUNNING)
                before = manager.snapshot(key)
                self.assertEqual(launcher._command("finish", {**context, "activity_id": outside.activity_id,
                                                              "expected_revision": manager.snapshot(outside).revision}),
                                 {"status": "not_available"})
                self.assertEqual(launcher._command("pause", {**context, "activity_id": "target",
                                                             "expected_revision": before.revision + 1}),
                                 {"status": "conflict"})
                for command, state in (("pause", ActivityState.PAUSED), ("resume", ActivityState.RUNNING),
                                       ("finish", ActivityState.STOPPED)):
                    args = {**context, "activity_id": "target", "expected_revision": manager.snapshot(key).revision}
                    self.assertEqual(launcher._command(command, args), {"status": "accepted"})
                    await until(lambda: manager.snapshot(key).state == state)
                    self.assertEqual(launcher._command(command, args), {"status": "conflict"})
                    self.assertEqual(manager.snapshot(key).started_at, before.started_at)
                self.assertTrue(manager.snapshot(key).cleanup_confirmed)
                self.assertIsNone(manager.snapshot(outside).finish_requested_at)
            finally:
                await launcher.close()
            self.assertEqual(launcher.runtime.state.value, "stopped")
            self.assertTrue(group.process("provider").cleanup_confirmed)

    async def test_stop_and_restart_keep_viewer_but_replace_runtime(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first, _ = make_group(root)
            configured = []

            def create_group(settings):
                configured.append(settings("weather")["run_id"])
                return make_group(root)[0]

            launcher = BrowserLauncher(first, owner_id="requester", slots={"weather": "weather"},
                                       restart_factory=create_group)
            session = launcher.diagnostics

            async def issue(operation):
                context = {"run_id": session.run_id}
                self.assertEqual(launcher._command(operation, context), {"status": "accepted"})
                self.assertEqual(launcher._command(operation, context), {"status": "not_available"})
                await asyncio.wait_for(launcher._job, 10)

            try:
                url = await launcher.open()
                first_run = session.run_id
                original = launcher.runtime
                await issue("start_runtime")
                key = ActivityKey("requester", "first")
                first.activities.submit_remote(ActivityRequest(key, "first", None, timedelta(seconds=30)),
                                               "provider", "work")
                await until(lambda: first.activities.snapshot(key).state == ActivityState.RUNNING)
                self.assertEqual(session.accept_report("weather", report(first_run))["status"], "accepted")
                async with asyncio.timeout(5):
                    while not (before := await fetch(url + "api/snapshot"))["changes"].get("activities"):
                        await asyncio.sleep(.1)
                await issue("stop_runtime")
                self.assertEqual(original.state.value, "stopped")
                self.assertTrue(first.process("provider").cleanup_confirmed)
                self.assertEqual(session.url, url)
                await issue("restart_runtime")
                second_run, second = session.run_id, session.group
                self.assertNotEqual(second_run, first_run)
                self.assertEqual(configured, [second_run])
                self.assertEqual(second.activities.activities(), ())
                self.assertEqual(session.accept_report("weather", report(first_run))["status"], "stale_report")
                self.assertEqual(launcher._command("stop_runtime", {"run_id": first_run}), {"status": "conflict"})
                async with asyncio.timeout(5):
                    while (after := await fetch(url + "api/snapshot?since=" + str(before["revision"])))["run_id"] != second_run:
                        await asyncio.sleep(.1)
                self.assertTrue(after["reset"])
                self.assertFalse(after["changes"]["activities"])
                self.assertFalse(after["changes"]["reports"])
                await issue("restart_runtime")
                self.assertTrue(second.process("provider").cleanup_confirmed)
                self.assertNotEqual(session.run_id, second_run)
                self.assertEqual(launcher.runtime.state.value, "running")
                self.assertEqual(session.url, url)
            finally:
                await launcher.close()
            self.assertTrue(session.group.process("provider").cleanup_confirmed)

    async def test_reconnectable_viewer_preserves_running_runtime_and_latest_state(self):
        with TemporaryDirectory() as directory:
            group, _ = make_group(Path(directory), Placement.LOCAL, Placement.PROCESS)
            launcher = BrowserLauncher(
                group, owner_id="requester", slots={"weather": "weather"}, reconnectable=True,
            )
            session, runtime = launcher.diagnostics, launcher.runtime
            run_id = session.run_id
            try:
                self.assertIsNotNone(await launcher.open())
                self.assertEqual(launcher._command("start_runtime", {"run_id": run_id}), {"status": "accepted"})
                await asyncio.wait_for(launcher._job, 10)
                key = ActivityKey("requester", "reconnect")
                group.activities.submit_remote(
                    ActivityRequest(key, "reconnect", None, timedelta(seconds=30)), "provider", "work",
                )
                await until(lambda: group.activities.snapshot(key).state == ActivityState.RUNNING)
                start = group.activities.snapshot(key).started_at
                first = session._process
                await launcher.stop_delivery()
                self.assertIsNotNone(first.returncode)
                self.assertIsNone(session.url)
                self.assertEqual(runtime.state.value, "running")
                self.assertEqual(session.accept_report("weather", report(run_id, sequence=2))["status"], "accepted")
                group.activities.request_pause(
                    key, command_id="paused-without-viewer", expected_revision=group.activities.snapshot(key).revision,
                )
                await until(lambda: group.activities.snapshot(key).state == ActivityState.PAUSED)

                async def check_delivery(url):
                    async with asyncio.timeout(8):
                        while True:
                            snapshot = await fetch(url + "api/snapshot")
                            changes = snapshot["changes"]
                            activities = changes.get("activities", {})
                            weather = changes.get("reports", {}).get("weather")
                            if activities and weather:
                                break
                            await asyncio.sleep(.1)
                    self.assertEqual((snapshot["run_id"], snapshot["state"]), (run_id, "running"))
                    self.assertEqual(next(iter(activities.values()))["state"], "paused")
                    self.assertEqual(weather["sequence"], 2)
                    self.assertIs(launcher.runtime, runtime)
                    self.assertEqual(group.activities.snapshot(key).started_at, start)

                await check_delivery(await launcher.open())
                second = session._process
                self.assertIsNot(second, first)
                second.kill()
                await asyncio.wait_for(second.wait(), 5)
                await until(lambda: session.url is None)
                await check_delivery(await launcher.open())
                self.assertIsNot(session._process, second)
                self.assertEqual(group.activities.snapshot(key).state, ActivityState.PAUSED)
            finally:
                await launcher.close()
            self.assertEqual(runtime.state.value, "stopped")
            self.assertTrue(group.process("provider").cleanup_confirmed)

    async def test_failed_stop_refuses_new_runtime(self):
        with TemporaryDirectory() as directory:
            group, _ = make_group(Path(directory), provider_config={"stop_failure": True})
            launcher = BrowserLauncher(group, owner_id="requester", restart_factory=lambda _: self.fail("replaced"))
            try:
                self.assertIsNotNone(await launcher.open())
                context = {"run_id": launcher.diagnostics.run_id}
                self.assertEqual(launcher._command("start_runtime", context), {"status": "accepted"})
                await asyncio.wait_for(launcher._job, 10)
                self.assertEqual(launcher._command("restart_runtime", context), {"status": "accepted"})
                await asyncio.wait_for(launcher._job, 10)
                self.assertEqual(launcher.runtime.state.value, "failed")
                self.assertEqual(launcher.diagnostics.run_id, context["run_id"])
                self.assertEqual(launcher._command("restart_runtime", context), {"status": "not_available"})
            finally:
                with self.assertRaises(RuntimeFailure):
                    await launcher.close()


def report(run_id="a" * 32, sequence=1, **extra):
    return dict(version=1, module_id="weather", run_id=run_id, sequence=sequence, reported_at=STAMP,
                resources=[], outputs=[], **extra)


class ContractTests(unittest.TestCase):
    def test_report_limits_and_bad_types(self):
        value = report()
        value["outputs"] = [{"id": f"x{index}", "label": "日本語",
                             "kind": "text", "observed_at": STAMP, "content": "x"}
                            for index in range(16)]
        used = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())
        remaining = 16384 - used
        for entry in value["outputs"]:
            additional = min(1022, remaining)
            entry["content"] += "x" * additional
            remaining -= additional
        self.assertEqual(remaining, 0)
        self.assertEqual(validate_report(value), value)
        value["outputs"][-1]["content"] += "x"
        with self.assertRaises(ValueError):
            validate_report(value)
        for bad in (report(version_wrong=True), report(sequence=True), report(processing={"accepting": True, "active": -1})):
            with self.assertRaises(ValueError):
                validate_report(bad)

    def test_internal_output_can_have_an_expiry_without_external_source(self):
        value = report()
        value["outputs"] = [{"id": "notice", "label": "表示", "kind": "text", "content": "",
                             "observed_at": STAMP, "expires_at": "2026-11-28T00:00:01.000Z"}]
        self.assertEqual(validate_report(value), value)
        value["outputs"][0]["expires_at"] = STAMP
        with self.assertRaises(ValueError):
            validate_report(value)

    def test_stall_terminal_and_history(self):
        view = View(lambda _: None)
        view.apply({"type": "update", "state": "running", "changes": {}, "events": range(201), "terminal": {}})
        before_stall = view.snapshot(None)
        self.assertIs(view.snapshot(None), before_stall)
        self.assertFalse(json.loads(before_stall)["stalled"])
        view.last_pulse -= 3.1
        read = json.loads(view.snapshot(None))
        self.assertTrue(read["stalled"])
        self.assertEqual(read["events"], list(range(1, 201)))
        self.assertEqual(json.loads(view.snapshot(read["revision"]))["events"], [])
        view.apply({"type": "update", "state": "failed", "changes": {}, "events": [], "terminal": {"x": {"state": "failed"}}})
        view.last_pulse -= 3.1
        read = json.loads(view.snapshot(None))
        self.assertFalse(read["stalled"])
        self.assertEqual(read["terminal"]["x"]["state"], "failed")


class PublisherTests(unittest.IsolatedAsyncioTestCase):
    async def test_coalesces_and_does_not_retry_failure(self):
        calls = deque()

        class Client:
            async def bind(self, *args, **kwargs):
                pass

            async def invoke(self, key, op, item, *, timeout):
                calls.append((asyncio.get_running_loop().time(), item))
                if len(calls) == 1:
                    raise TimeoutError

        publisher = ReportPublisher(Client(), module_id="weather", slot="weather", run_id="a" * 32)
        self.addAsyncCleanup(publisher.close)
        publisher.update(condition={"level": "info", "label": "初回"})
        await until(lambda: len(calls) == 1)
        publisher.update(condition={"level": "info", "label": "途中"})
        publisher.update(condition={"level": "info", "label": "最新"})
        await until(lambda: len(calls) == 2)
        self.assertGreaterEqual(calls[1][0] - calls[0][0], 1)
        self.assertEqual(calls[1][1]["condition"]["label"], "最新")
        self.assertEqual([row[1]["sequence"] for row in calls], [1, 2])


async def fetch(url, *, body=None, headers=None):
    def get():
        with urlopen(Request(url, data=body, headers=headers or {}), timeout=4) as reply:
            return json.loads(reply.read())

    return await asyncio.to_thread(get)


class CredentialEndpointTests(unittest.TestCase):
    def test_save_is_scoped_to_the_declared_adapter_and_runtime(self):
        view = View(lambda message: self.fail("Credential was forwarded to the Runtime"))
        root = Path(self.enterContext(TemporaryDirectory()))
        server = self.enterContext(Server(view, 0))
        path = root / "private-destination.conf"
        settings = root / "voice.json"
        settings.write_text('{"guild_id":"123","voice_channel_id":"456"}', encoding="utf-8")
        base = f"http://{server.host}"
        headers = {"Origin": base, "X-NTK-Launcher": server.launcher_token, "Content-Type": "application/json"}
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

        def register(payload, **overrides):
            request = Request(base + "/api/adapter-settings", data=json.dumps(payload).encode(),
                              headers={**headers, **overrides})
            try:
                with urlopen(request, timeout=4) as reply:
                    self.assertEqual(reply.headers["Cache-Control"], "no-store")
                    return json.load(reply)
            except HTTPError as error:
                with error:
                    return error.code

        def update(run_id, adapters):
            view.apply({"type": "update", "run_id": run_id, "state": "new", "changes": {},
                        "events": [], "terminal": {}, "adapters": adapters})

        token = {"run_id": "test", "module_id": "voice", "field_id": "bot-token"}
        dummy = {**token, "action": "save", "value": "sample-secret"}
        self.assertEqual(register(dummy), 403)
        view.apply({"type": "setup", "run_id": "test", "queries": {}, "launcher": True})
        update("test", {"voice": {
            "bot-token": {"label": "Discord", "file": str(path), "key": "CUSTOM_VOICE_TOKEN", "kind": "credential"},
            "guild-id": {"label": "Server ID", "file": str(settings), "key": "guild_id", "kind": "decimal-id"},
        }, "weather": {}})
        for invalid in ({"Origin": "http://example.invalid"}, {"X-NTK-Launcher": "wrong"}):
            self.assertEqual(register(dummy, **invalid), 403)
        self.assertEqual(register({**dummy, "path": str(path)}), 400)
        for mismatch in ({"run_id": "old"}, {"module_id": "weather"}, {"field_id": "unknown"}):
            self.assertEqual(register({**dummy, **mismatch}), {"status": "not_available"})
        self.assertFalse(path.exists())
        self.assertEqual(register(dummy), {"status": "saved"})
        self.assertEqual(register({**dummy, "value": "updated-secret"}), {"status": "saved"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"CUSTOM_VOICE_TOKEN": "updated-secret"})
        self.assertEqual(register({**token, "action": "read"}), {"status": "not_available"})
        self.assertEqual(register({**token, "action": "reveal", "run_id": "old"}), {"status": "not_available"})
        self.assertEqual(register({**token, "action": "reveal"}), {"status": "loaded", "value": "updated-secret"})
        identifier = {**token, "field_id": "guild-id"}
        self.assertEqual(register({**identifier, "action": "read"}), {"status": "loaded", "value": "123"})
        self.assertEqual(register({**identifier, "action": "reveal"}), {"status": "not_available"})
        self.assertEqual(register({**identifier, "action": "save", "value": "00"}), {"status": "not_saved"})
        self.assertEqual(register({**identifier, "action": "save", "value": "987"}), {"status": "saved"})
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), {"guild_id": "987", "voice_channel_id": "456"})
        with urlopen(base + "/api/snapshot", timeout=4) as reply:
            snapshot = reply.read()
            for private in (b"secret", b"private-destination.conf", b"CUSTOM_VOICE_TOKEN"):
                self.assertNotIn(private, snapshot)
        path.write_text("conf-damaged", encoding="utf-8")
        self.assertEqual(register(dummy), {"status": "not_saved"})
        self.assertEqual(path.read_text(encoding="utf-8"), "conf-damaged")
        update("next", {"weather": {}})
        self.assertEqual(register({**dummy, "run_id": "next"}), {"status": "not_available"})
        self.assertEqual(register(dummy), {"status": "not_available"})


class ViewerTests(unittest.IsolatedAsyncioTestCase):
    async def test_reports_across_placements_console_and_failure_isolation(self):
        for placement in Placement:
            with self.subTest(placement=placement), TemporaryDirectory() as directory:
                group, runtime, session = configure(Path(directory), placement=placement)
                try:
                    url = await session.start()
                    self.assertIsNotNone(url)
                    await runtime.start()
                    await until(lambda: session.report_count == 1)
                    actual = session._reports["weather"]
                    self.assertEqual(actual["processing"], {"accepting": True, "active": 0, "capacity": 1})
                    self.assertEqual(actual["outputs"][0]["content"][0]["value"], "東京")
                    result = await session._query("status", {})
                    self.assertEqual(result, {"status": "completed", "values": {"observations": 1}})
                    self.assertEqual(await session._query("unknown", {}), {"status": "invalid"})
                    self.assertEqual(await session._query("status", {"no": "x"}), {"status": "invalid"})
                    outcomes = [session.accept_report("weather", report(session.run_id, number))["status"]
                                for number in (3, 2, 3, 4)]
                    self.assertEqual(outcomes, ["accepted", "stale_report", "stale_report", "accepted"])
                    self.assertEqual(session.accept_report("weather", report(sequence=100))["status"], "stale_report")
                    wrong = dict(report(session.run_id, 50), module_id="other")
                    self.assertEqual(session.accept_report("weather", wrong)["status"], "invalid_report")
                    await asyncio.sleep(1.05)
                    view = await fetch(url + "api/snapshot")
                    self.assertEqual(view["changes"]["reports"]["weather"]["sequence"], 4)
                    self.assertEqual(view["changes"]["modules"]["weather"]["placement"], placement.value)
                    self.assertNotIn("weather", view["terminal"])
                    again = await fetch(url + "api/snapshot?since=" + str(view["revision"]))
                    self.assertFalse(again["reset"])
                    if placement is Placement.PROCESS:
                        group.modules["weather"].process.kill()
                        with self.assertRaises(RuntimeFailure):
                            await runtime.wait()
                        await asyncio.sleep(1.05)
                        view = await fetch(url + "api/snapshot")
                        self.assertEqual(view["state"], "failed")
                        self.assertIn("weather", view["terminal"])
                    else:
                        await session.close()
                        self.assertEqual(runtime.state.value, "running")
                        self.assertTrue(group.connections.store.admitting)
                finally:
                    try:
                        await runtime.stop()
                    except RuntimeFailure:
                        if placement is Placement.LOCAL:
                            raise
                    finally:
                        await session.close()

    async def test_real_runtime_transitions_use_safe_projection(self):
        with TemporaryDirectory() as directory:
            group, runtime = make_group(Path(directory), Placement.LOCAL, Placement.LOCAL)
            session = DiagnosticSession(group, runtime)
            try:
                url = await session.start()
                await runtime.start()
                await invoke(group, "requester", "connect", "provider")
                client = group.client("requester")
                activity_key = ActivityKey("requester", "arrives")
                request = ActivityRequest(activity_key, "private-business-text", None, timedelta(seconds=.05))
                await client.submit_remote(request, "provider", "work", None, timeout=5)
                await until(lambda: group.activities.snapshot(activity_key).planned_end_notified)
                self.assertEqual(group.activities.snapshot(activity_key).state.value, "running")
                await client.activity("finish", activity_key, timeout=5)
                await client.activity("wait", activity_key, timeout=5)

                link = BindingKey("requester", KEY)
                group.connections.report_link_error(link, ValueError("private-exception-text"))
                self.assertEqual(session._changes["connections"]["requester/validation.probe/1"]["state"], "checking")
                await until(lambda: not session._checking)

                await asyncio.sleep(1.05)
                view = await fetch(url + "api/snapshot")
                self.assertEqual(view["changes"]["usage"]["provider"]["active"], 0)
                self.assertIn("requester/arrives", view["changes"]["activities"])
                activity = view["changes"]["activities"]["requester/arrives"]
                for key in ("planned_start_at", "planned_end_at", "started_at", "ended_at"):
                    self.assertIsNotNone(activity[key])
                self.assertTrue(activity["planned_end_notified"])
                kinds = {entry["kind"] for entry in view["events"]}
                self.assertTrue({"link_error", "health_requested", "health_completed"} <= kinds)
                self.assertNotIn("private-", json.dumps(view))
                self.assertEqual(view["changes"]["reports"], {})
            finally:
                try:
                    await runtime.stop()
                finally:
                    await session.close()
