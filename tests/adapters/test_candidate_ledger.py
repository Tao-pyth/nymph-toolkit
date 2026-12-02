"""B17-01 uses the installed preparation and Memory paths without external traffic."""

# SPDX-License-Identifier: Apache-2.0
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock

from examples.input_candidate_demo import request, settings
from nymph_toolkit.adapters.input_candidate._ledger import _Ledger, _payload, _utc
from nymph_toolkit.adapters.input_candidate._ledger_store import LedgerStore, MAX_CANDIDATES, encode
from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperationFailure, Placement
from nymph_toolkit.contracts.input_candidate import (
    INPUT_CANDIDATE_CONTRACT, INPUT_CANDIDATE_KEY, INPUT_LEDGER_CONTRACT, INPUT_LEDGER_KEY,
)
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime
from tests.adapters.test_input_candidate import Context


def _configuration(root, keep_original):
    return {
        "path": str(root / "candidate.db"), "preparation_module_id": "prepare",
        "memory_module_id": "memory", "ttl_seconds": 300, "retain_original": keep_original,
    }


def _group(root, placement, keep_original):
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
        root / "core", root / "archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05,
    ))
    for name, kind, contracts, factory, config, dependencies, runtime_placement in (
        ("memory", ModuleKind.SUBSYSTEM, (MEMORY_CONTRACT,), "nymph_toolkit.subsystems.memory:factory",
         {"path": str(root / "memory.db")}, (), placement),
        ("prepare", ModuleKind.ADAPTER, (INPUT_CANDIDATE_CONTRACT,), "nymph_toolkit.adapters.input_candidate:factory",
         settings("mock_ai"), (), placement),
        ("ledger", ModuleKind.ADAPTER, (INPUT_LEDGER_CONTRACT,), "nymph_toolkit.adapters.input_candidate:ledger_factory",
         _configuration(root, keep_original), ("prepare", "memory"), placement),
        ("requester", ModuleKind.SUBSYSTEM, (), "examples.interaction_setup:requester_factory",
         {}, ("ledger", "memory", "prepare"), Placement.LOCAL),
    ):
        group.register_module(
            ModuleSpec(name, kind, dependencies), ModuleAdvertisement(name, "1.17.0", contracts),
            factory, config, runtime_placement,
        )
    return group


class CandidateLedgerTests(unittest.IsolatedAsyncioTestCase):
    async def test_document_and_conversation_provenance_across_restart(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                saved = None
                for keep_original in (True, False):
                    group = _group(root, placement, keep_original)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, name in (
                            (INPUT_LEDGER_KEY, "ledger"), (INPUT_CANDIDATE_KEY, "prepare"), (MEMORY_KEY, "memory"),
                        ):
                            await client.bind(key, name, timeout=5)

                        async def ledger(operation, *args):
                            return await client.invoke(INPUT_LEDGER_KEY, operation, *args, timeout=10)

                        kind = "document" if keep_original else "conversation"
                        supplied = request(kind)
                        legacy = await client.invoke(INPUT_CANDIDATE_KEY, "prepare", supplied, timeout=5)
                        self.assertEqual(legacy["status"], "ready")
                        staged = await ledger("stage", kind, supplied)
                        self.assertEqual((staged["status"], staged["input_type"]), ("staged", kind))
                        self.assertEqual((staged["method_id"], staged["model_id"]), ("mock_ai", "fixed-example/1"))
                        self.assertEqual(staged["configuration_version"], 1)
                        self.assertEqual(staged["provenance"], legacy["provenance"])
                        self.assertEqual(staged["record"]["content"], legacy["record"]["content"])
                        self.assertEqual(staged["source"], supplied["input"]["source"])
                        self.assertEqual(len(staged["original_sha256"]), 64)
                        self.assertEqual(await ledger("stage", kind, supplied), staged)
                        self.assertEqual((await ledger("stage", kind, request("web"))).code, "candidate.conflict")
                        old = await client.invoke(MEMORY_KEY, "get", supplied["record_id"], timeout=5)
                        self.assertEqual(old.code, "memory.not_found")
                        adopted = await ledger("adopt", kind)
                        self.assertEqual(adopted["status"], "adopted")
                        self.assertNotIn("record", adopted)
                        self.assertEqual(await ledger("adopt", kind), adopted)
                        remembered = await client.invoke(MEMORY_KEY, "get", supplied["record_id"], timeout=5)
                        self.assertEqual(adopted["memory"]["sequence"], remembered["sequence"])
                        self.assertEqual(adopted["memory"]["record_id"], supplied["record_id"])
                        self.assertEqual(remembered["content"], legacy["record"]["content"])
                        if keep_original:
                            self.assertEqual(adopted["original"], supplied["input"]["content"])
                            self.assertNotEqual(adopted["original"], remembered["content"])
                            saved = adopted
                        else:
                            self.assertNotIn("original", staged)
                            self.assertNotIn("original", adopted)
                            self.assertEqual(await ledger("get_candidate", "document"), saved)
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

    async def test_unknown_put_is_reconciled_only_by_read(self):
        with tempfile.TemporaryDirectory() as directory:
            service = _Ledger(Context(), _configuration(Path(directory).resolve(), True))
            await service.start()
            self.addAsyncCleanup(service.stop)
            supplied = request("document")
            expected = _default_result(supplied)
            saved = dict(expected["record"], occurred_at="2026-11-27T23:00:00+00:00",
                         stored_at="2026-12-03T00:00:00Z", sequence=1)
            forward = service.forward = AsyncMock(side_effect=[
                expected, TimeoutError("response lost"),
                OperationFailure("memory.not_found", "not visible yet"), saved,
            ])
            self.assertEqual((await service.stage("pending", supplied))["status"], "staged")
            with self.assertRaises(TimeoutError):
                await service.adopt("pending")
            self.assertEqual((await service.get_candidate("pending"))["status"], "adopting")
            adopted = await service.adopt("pending")
            self.assertEqual(adopted["status"], "adopted")
            self.assertEqual(await service.get_candidate("pending"), adopted)
            self.assertEqual([call.args[1] for call in forward.call_args_list], ["prepare", "put", "get", "get"])
            await service.stop()


def _default_result(supplied):
    acquired = supplied["input"]
    record = {
        "record_id": supplied["record_id"], "content": acquired["content"], "source": acquired["source"],
        **supplied["fields"],
    }
    return {
        "status": "ready", "method_id": "defaults", "configuration_version": 2,
        "record": record, "acquisition": acquired["acquisition"],
        "provenance": dict.fromkeys(record, "explicit"),
    }


class CandidateLedgerStorageTests(unittest.TestCase):
    def test_exact_deadline_drops_staged_text_and_keeps_capacity_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            store = LedgerStore(str(Path(directory).resolve() / "candidate.db"))
            store.initialize()
            supplied = request("document")
            start = datetime(2026, 12, 3, tzinfo=timezone.utc)
            deadline = _utc(start + timedelta(seconds=10))
            payload = _payload(_default_result(supplied), supplied, "p" * 64, start, 10, True)
            staged = store.apply("stage", "expiring", payload, _utc(start))
            self.assertEqual(staged["status"], "staged")
            almost = _utc(start + timedelta(seconds=10, microseconds=-1))
            self.assertEqual(store.apply("get", "expiring", almost), staged)
            expired, write = store.apply("begin", "expiring", deadline)
            self.assertFalse(write)
            self.assertEqual(expired["status"], "expired")
            self.assertNotIn("record", expired)
            self.assertNotIn("original", expired)
            self.assertEqual(expired["original_sha256"], staged["original_sha256"])
            store.initialize()
            self.assertEqual(store.apply("admit", "expiring", payload["request_sha256"], deadline), expired)
            with store._transaction() as connection:
                connection.executemany(
                    "INSERT INTO candidates VALUES (?, 'staged', ?)",
                    ((str(index), encode(payload)) for index in range(MAX_CANDIDATES - 1)),
                )
            self.assertEqual(store.apply("admit", "overflow", "x" * 64, deadline).code, "candidate.full")
            self.assertEqual(store.apply("get", "expiring", deadline), expired)
