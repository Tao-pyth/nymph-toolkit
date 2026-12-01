"""External input preparation keeps sending, validation and persistence separate."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from examples.input_candidate_demo import request
from nymph_toolkit.adapters.input_candidate import _Preparation, factory
from nymph_toolkit.adapters.input_candidate._codex import _candidate_from_events, prepare_with_codex
from nymph_toolkit.adapters.input_candidate._responses import instructions
from tests.adapters.test_input_candidate import Context


CONFIG = {"method": "ai", "configuration_version": 3, "provider": "responses",
          "model_id": "fixture", "operation": "extract"}
RESPONSE = {"content": "確認済み", "kind": "knowledge", "source_kind": None}
MODULE = "nymph_toolkit.adapters.input_candidate"


def _request(provider="responses"):
    value = request("conversation")
    value["permission"] = {"destination": provider, "fields": ["content"]}
    return value


class ExternalPreparationTests(unittest.IsolatedAsyncioTestCase):
    async def service(self, **overrides):
        service = _Preparation(Context(), dict(CONFIG, **overrides))
        await service.start()
        self.addAsyncCleanup(service.stop)
        return service

    async def test_permission_and_utf8_limit_precede_secret_access(self):
        service = await self.service()
        value = _request()
        with patch(f"{MODULE}.lookup_secret") as secret:
            for permission in (None, {"destination": "codex", "fields": ["content"]},
                               {"destination": "responses", "fields": ["content", "source"]}):
                value["permission"] = permission
                self.assertEqual((await service.prepare(value))["code"], "send_not_permitted")
            value["permission"] = _request()["permission"]
            value["input"]["content"] = "猫" * (65536 // 3 + 1)
            self.assertEqual((await service.prepare(value))["code"], "too_large")
            secret.assert_not_called()

    async def test_explicit_fields_are_local_and_null_proposals_are_omitted(self):
        service = await self.service()
        value = _request()
        original = value["fields"].copy()
        with patch(f"{MODULE}.lookup_secret", return_value="dummy") as secret, patch(
                f"{MODULE}.prepare_with_responses", AsyncMock(return_value=RESPONSE)) as backend:
            candidate = await service.prepare(value)
            secret.assert_called_once_with(service.credentials_path, "OPENAI_API_KEY")
            backend.assert_awaited_once_with(content=value["input"]["content"], operation="extract",
                                            model_id="fixture", key="dummy")
            self.assertEqual(candidate["status"], "ready")
            self.assertEqual(candidate["record"], dict(original, content="確認済み", record_id=value["record_id"],
                                                       source=value["input"]["source"]))
            self.assertNotIn("dummy", repr(candidate))
            del value["fields"]["kind"], value["fields"]["source_kind"]
            asked = await service.prepare(value)
            self.assertEqual(asked["proposals"], {"kind": "knowledge"})
            self.assertEqual(asked["missing"], ["kind", "source_kind"])

    async def test_selected_codex_is_dispatched_without_fallback(self):
        with TemporaryDirectory() as root:
            binary = Path(root) / "codex"
            service = await self.service(provider="codex", codex_path=str(binary))
            value = _request("codex")
            with patch(f"{MODULE}.lookup_secret", return_value="dummy") as secret, patch(
                    f"{MODULE}.prepare_with_codex", AsyncMock(side_effect=ValueError("do not leak"))) as codex, patch(
                    f"{MODULE}.prepare_with_responses", AsyncMock()) as responses:
                answer = await service.prepare(value)
                secret.assert_called_once_with(service.credentials_path, "CODEX_API_KEY")
                codex.assert_awaited_once_with(binary=binary, content=value["input"]["content"], operation="extract",
                                              model_id="fixture", key="dummy")
                responses.assert_not_called()
                self.assertEqual(answer["code"], "external_processing_failed")
                self.assertNotIn("do not leak", repr(answer))

    async def test_missing_fields_and_large_output_do_not_create_candidates(self):
        service = await self.service()
        with patch(f"{MODULE}.lookup_secret", return_value="dummy"), patch(
                f"{MODULE}.prepare_with_responses", AsyncMock(return_value={"content": "missing labels"})):
            self.assertEqual((await service.prepare(_request()))["code"], "external_processing_failed")
        with patch(f"{MODULE}.lookup_secret", return_value="dummy"), patch(
                f"{MODULE}.prepare_with_responses", AsyncMock(return_value={**RESPONSE, "content": "x" * 4096})):
            self.assertEqual((await service.prepare(_request()))["code"], "too_large")

    async def test_caller_cancel_core_stop_and_deadline_close_the_backend(self):
        for action in ("cancel", "stop", "timeout"):
            with self.subTest(action=action):
                service = await self.service(timeout=.025 if action == "timeout" else 30)
                entered = asyncio.Event()
                exited = asyncio.Event()

                async def backend(**_):
                    try:
                        entered.set()
                        await asyncio.Event().wait()
                    finally:
                        await asyncio.sleep(0)
                        exited.set()

                with patch(f"{MODULE}.lookup_secret", return_value="dummy"), patch(
                        f"{MODULE}.prepare_with_responses", backend):
                    waiting = asyncio.create_task(service.prepare(_request()))
                    await asyncio.wait_for(entered.wait(), 1)
                    if action == "timeout":
                        self.assertEqual((await waiting)["code"], "external_processing_failed")
                    else:
                        if action == "stop":
                            await asyncio.wait_for(service.stop(), 1)
                        else:
                            waiting.cancel()
                        with self.assertRaises(asyncio.CancelledError):
                            await waiting
                    self.assertTrue(exited.is_set())

    def test_config_requires_fixed_valid_provider_and_manages_only_its_key(self):
        field, = factory.management_fields(CONFIG)
        self.assertEqual((field.id, field.key), ("api-key", "OPENAI_API_KEY"))
        field, = factory.management_fields(dict(CONFIG, provider="codex", codex_path=str(Path.cwd() / "codex")))
        self.assertEqual(field.key, "CODEX_API_KEY")
        self.assertEqual(factory.management_fields({"method": "mock_ai"}), ())
        for config in (dict(CONFIG, provider="other"), dict(CONFIG, provider="codex"),
                       dict(CONFIG, provider="codex", codex_path="relative"), dict(CONFIG, timeout=True),
                       dict(CONFIG, timeout=61), dict(CONFIG, provider=[]), dict(CONFIG, token="dummy")):
            with self.assertRaises(ValueError):
                factory(Context(), config)


def _event_output(item):
    events = [{"type": "thread.started"}, {"type": "turn.started"},
              {"type": "item.completed", "item": item}, {"type": "turn.completed"}]
    return "\n".join(map(json.dumps, events)).encode()


class CodexTransportTests(unittest.IsolatedAsyncioTestCase):
    def test_tool_events_and_partial_turn_are_refused(self):
        output = _event_output({"type": "agent_message", "text": json.dumps(RESPONSE)})
        self.assertEqual(_candidate_from_events(output), RESPONSE)
        for kind in ("command_execution", "mcp_tool_call", "file_change", "web_search"):
            with self.assertRaises(ValueError):
                _candidate_from_events(_event_output({"type": kind, "text": json.dumps(RESPONSE)}))
        with self.assertRaises(ValueError):
            _candidate_from_events(output.rsplit(b"\n", 1)[0])

    async def test_failed_isolation_never_receives_content_or_secret(self):
        transport = f"{MODULE}._codex"
        with patch(f"{transport}._verify_isolation", AsyncMock(side_effect=ValueError("sandbox failed"))), patch(
                f"{transport}._collect", AsyncMock()) as collect:
            with self.assertRaises(ValueError):
                await prepare_with_codex(binary=Path.cwd() / "codex", key="dummy", model_id="fixture",
                                         operation="extract", content="local only")
            collect.assert_not_called()

    async def test_both_operations_pass_the_shared_conflict_instructions(self):
        transport = f"{MODULE}._codex"
        output = _event_output({"type": "agent_message", "text": json.dumps(RESPONSE)})
        for operation in ("extract", "summarize"):
            with self.subTest(operation=operation), patch(f"{transport}._verify_isolation", AsyncMock()), patch(
                    f"{transport}._sandbox", return_value=[]), patch(
                    f"{transport}._collect", AsyncMock(return_value=(0, output))) as collect:
                candidate = await prepare_with_codex(binary=Path.cwd() / "codex", key="dummy", model_id="fixture",
                                                     operation=operation, content="Synthetic input")
                self.assertEqual(candidate, RESPONSE)
                collect.assert_awaited_once()
                sent = collect.await_args.args[0][-1]
                self.assertEqual(sent, instructions(operation))
                self.assertIn("explicitly state the conflict in content", sent)
                self.assertIn("preserve the alternatives and their stated contexts", sent)


class ExternalRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_three_input_types_both_backends_and_paths_in_each_placement(self):
        from datetime import timedelta
        from itertools import product

        from examples.input_candidate_demo import _CONTROL
        from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
        from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT
        from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
        from nymph_toolkit.core import FileStore, HybridGroup, Runtime

        for backend, requester, provider in product(("codex", "responses"), Placement, Placement):
            with self.subTest(backend=backend, requester=requester, provider=provider), TemporaryDirectory() as temp:
                root = Path(temp).resolve()
                store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                                  batch_size=16, flush_interval=.05)
                group = HybridGroup(HybridSettings(10, 15, 30, 65536, 32, 4), store)
                settings = dict(CONFIG, provider=backend)
                if backend == "codex":
                    settings["codex_path"] = str(root / "codex")

                modules = (
                    ("memory", ModuleKind.SUBSYSTEM, (MEMORY_CONTRACT,), "nymph_toolkit.subsystems.memory:factory",
                     {"path": str(root / "memory.db")}, provider),
                    ("candidate", ModuleKind.ADAPTER, (INPUT_CANDIDATE_CONTRACT,),
                     "tests.doubles.input_external_probe:candidate_factory", settings, provider),
                    ("requester", ModuleKind.SUBSYSTEM, (_CONTROL,),
                     "tests.doubles.input_external_probe:requester_factory", {}, requester),
                    ("driver", ModuleKind.SUBSYSTEM, (), "examples.interaction_setup:requester_factory", {},
                     Placement.LOCAL),
                )
                for name, kind, contracts, entry, config, placement in modules:
                    group.register_module(ModuleSpec(name, kind, ()), ModuleAdvertisement(name, "test-1", contracts),
                                          entry, config, placement)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("driver")
                    await client.bind(_CONTROL.key, "requester", timeout=5)
                    self.assertEqual(await client.invoke(_CONTROL.key, "exercise", backend, timeout=20),
                                     {"provider": backend, "saved": 3})
                finally:
                    await runtime.stop()
                self.assertTrue(all(group.process(name).cleanup_confirmed for name, *_ in modules))
