"""Start only selected ZIP factories and restore a pinned working configuration."""

# SPDX-License-Identifier: Apache-2.0
from datetime import timedelta
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, start_configuration
from nymph_toolkit.contracts import ContractKey, HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
from nymph_toolkit.contracts import RuntimeFailure, RuntimeState
from nymph_toolkit.contracts.document import DOCUMENT_KEY
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup
from tests.adapters.test_adapter_composition_plan import selection
from tests.adapters.test_adapter_zip_catalog import ENVIRONMENT, archive, manifest

_DOC = "ntk_selected_test_document"
_CALENDAR = "ntk_selected_test_calendar"
_UNUSED = "ntk_unselected_test_adapter"
_FAILED = "ntk_failing_test_adapter"
_CALENDAR_KEY = ContractKey("own.calendar.list", "1")
RECORD = {
    "record_id": "same-memory-record", "kind": "knowledge", "source_kind": "reported",
    "occurred_at": "2026-12-03T00:00:00Z", "source": "synthetic:placed-adapter",
    "content": "Placed adapter output",
}


def _base(root):
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
        root / "core", root / "archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05,
    ))
    group.register_module(
        ModuleSpec("memory_main", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("memory_main", "1.17.0", (MEMORY_CONTRACT,)),
        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "records.db")}, Placement.LOCAL,
    )
    group.register_module(
        ModuleSpec("requester", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("requester", "1.17.0"),
        "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
    )
    return group


def _source(root, module, package, source, contract, *, fail=False, version="1.17.0"):
    document = manifest(package, source, contract=contract).replace("ntk_unexecuted_fixture", module)
    document = document.replace('version = "1.17.0"', f'version = "{version}"', 1)
    if module == _UNUSED:
        payload = "raise RuntimeError('an unselected adapter was imported')\n"
    else:
        payload = f"""\
import asyncio
from nymph_toolkit.contracts import ContractKey, OperatingState, Usage
from nymph_toolkit.contracts.memory import MEMORY_KEY


class Adapter:
    def __init__(self, context, settings):
        self.core = context.core
        self.settings = settings
        self.key = ContractKey({contract!r}, "1")
        context.provide(self.key, {{"ingest": self.ingest}})

    async def start(self):
        if {fail!r}:
            raise RuntimeError("fixture initialization failed")
        usage = Usage(OperatingState.RUNNING, True, 0, 1)
        await self.core.publish_usage(usage, contracts={{self.key: usage}})

    async def ingest(self, record):
        if self.key.contract_id == "ntk.document.import":
            await self.core.bind(MEMORY_KEY, self.settings["memory_module_id"], timeout=5)
            return await self.core.invoke(MEMORY_KEY, "put", record, timeout=5)
        return {{"label": self.settings["root"], "staged_from": __file__}}

    async def run(self):
        await asyncio.Event().wait()

    async def stop(self):
        pass


def factory(context, settings):
    return Adapter(context, settings)
"""
    return archive(root / f"{module}.zip", document, include_factory=False,
                   extra={f"src/{module}/__init__.py": payload})


def _config(root, *rows):
    (root / "ntk.toml").write_text("schema_version = 1\n" + "".join(rows), encoding="utf-8")


class AdapterCompositionStartTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_selected_factories_run_with_existing_contracts_and_fixed_configuration(self):
        with TemporaryDirectory() as directory:
            catalog = AdapterCatalog(Path(directory).resolve(), environment=ENVIRONMENT)
            catalog.refresh()
            digest = _source(catalog.inbox, _DOC, "ntk.document", "official", "ntk.document.import")
            _source(catalog.inbox, _CALENDAR, "my.calendar", "self", _CALENDAR_KEY.contract_id)
            _source(catalog.inbox, _UNUSED, "partner.adapter", "third_party", "partner.read")
            doc = selection(extra='secret = "credential:fixture.token"')
            calendar = selection("calendar", "my.calendar", "self").replace('"process"', '"local"')
            _config(catalog.root, doc, calendar)
            async with start_configuration(catalog, lambda: _base(catalog.root)) as active:
                self.assertEqual(active.runtime.state, RuntimeState.RUNNING)
                self.assertEqual(set(active.group.modules), {"memory_main", "requester", "document", "calendar"})
                self.assertNotIn(_UNUSED, sys.modules)
                lock = catalog.root / "ntk.lock"
                snapshot = lock.read_bytes()
                stored = json.loads(snapshot)["adapters"]
                self.assertEqual(stored["document"]["sha256"], digest)
                self.assertEqual(stored["document"]["dependencies"], {"memory_module_id": "memory_main"})
                self.assertEqual(stored["document"]["config"]["secret"], "credential:fixture.token")
                client = active.group.client("requester")
                await client.bind(DOCUMENT_KEY, "document", timeout=5)
                await client.bind(_CALENDAR_KEY, "calendar", timeout=5)
                await client.bind(MEMORY_KEY, "memory_main", timeout=5)
                result = await client.invoke(DOCUMENT_KEY, "ingest", RECORD, timeout=10)
                self.assertEqual(await client.invoke(MEMORY_KEY, "get", RECORD["record_id"], timeout=5), result)
                original = await client.invoke(_CALENDAR_KEY, "ingest", {}, timeout=5)
                self.assertEqual(original["label"], "D:/Documents")
                staged = Path(original["staged_from"])
                self.assertTrue(staged.is_relative_to(catalog.root / "adapters" / "runs"))
                _config(catalog.root, selection(root="D:/Changed"))
                self.assertEqual(await client.invoke(_CALENDAR_KEY, "ingest", {}, timeout=5), original)
                self.assertEqual(lock.read_bytes(), snapshot)
                with self.assertRaises(AdapterPlanError) as denied:
                    async with start_configuration(catalog, lambda: _base(catalog.root)):
                        self.fail("Two launches owned one configuration")
                self.assertEqual(denied.exception.code, "busy")
            self.assertFalse(staged.exists())
            self.assertNotIn(_CALENDAR, sys.modules)
            self.assertEqual(active.runtime.state, RuntimeState.STOPPED)
            self.assertTrue(active.group.process("document").cleanup_confirmed)

    async def test_failed_start_preserves_previous_and_pinned_archive_is_portable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            catalog = AdapterCatalog(root / "first", environment=ENVIRONMENT)
            catalog.refresh()
            _source(catalog.inbox, _DOC, "ntk.document", "official", "ntk.document.import")
            _source(catalog.inbox, _FAILED, "own.broken", "self", "own.failure", fail=True)
            _config(catalog.root, selection())
            async with start_configuration(catalog, lambda: _base(catalog.root)):
                lock = catalog.root / "ntk.lock"
                saved = lock.read_bytes()
            _config(catalog.root, selection("failed", "own.broken", "self"))
            with self.assertRaises(RuntimeFailure):
                async with start_configuration(catalog, lambda: _base(catalog.root)):
                    self.fail("A failed initializer changed the successful configuration")
            self.assertEqual(lock.read_bytes(), saved)
            self.assertFalse(any((catalog.root / "adapters" / "runs").iterdir()))
            async with start_configuration(catalog, lambda: _base(catalog.root), last_successful=True) as restored:
                self.assertIn("document", restored.group.modules)
                self.assertNotIn("failed", restored.group.modules)
            self.assertEqual(lock.read_bytes(), saved)

            other = AdapterCatalog(root / "other", environment=ENVIRONMENT)
            other.refresh()
            (other.root / "ntk.lock").write_bytes(saved)
            with self.assertRaises(AdapterPlanError) as missing:
                async with start_configuration(other, lambda: _base(other.root), last_successful=True):
                    self.fail("A missing locked file started")
            self.assertEqual(missing.exception.code, "package")
            _source(other.inbox, _DOC, "ntk.document", "official", "ntk.document.import", fail=True)
            with self.assertRaises(AdapterPlanError) as different:
                async with start_configuration(other, lambda: _base(other.root), last_successful=True):
                    self.fail("A different locked archive started")
            self.assertEqual(different.exception.code, "hash")
            shutil.copyfile(catalog.inbox / f"{_DOC}.zip", other.inbox / "matching.zip")
            async with start_configuration(other, lambda: _base(other.root), last_successful=True) as new_owner:
                self.assertEqual(new_owner.plan.lock_bytes(), saved)
                self.assertEqual(new_owner.runtime.state, RuntimeState.RUNNING)
