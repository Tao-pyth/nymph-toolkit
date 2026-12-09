"""Acceptance for the official archive in an NTK environment without the Document wheel."""

# SPDX-License-Identifier: Apache-2.0
from datetime import timedelta
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import tempfile
import unittest

from examples.adapter_zip_setup import prepare_document
from nymph_toolkit.adapter_packages import AdapterPlanError, plan_configuration, start_configuration
from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
from nymph_toolkit.contracts.document import DOCUMENT_KEY, DOCUMENT_PDF_KEY
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup


def group_at(root):
    store = FileStore(root / "core", root / "archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    group.register_module(
        ModuleSpec("memory_main", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("memory_main", "1.1.0", (MEMORY_CONTRACT,)),
        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "memory.db")}, Placement.LOCAL,
    )
    group.register_module(
        ModuleSpec("requester", ModuleKind.SUBSYSTEM, ("memory_main",)),
        ModuleAdvertisement("requester", "1", ()), "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
    )
    return group


class OfficialDocumentZipTests(unittest.IsolatedAsyncioTestCase):
    async def test_official_zip_is_the_only_document_implementation_and_reuses_memory(self):
        self.assertIsNone(find_spec("nymph_toolkit.adapters.document"))
        self.assertIsNone(find_spec("nymph_toolkit_document"))
        self.assertIsNone(find_spec("pypdf"))
        archive = Path(os.environ["NTK_TEST_DOCUMENT_ZIP"])
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                note = root / "note.md"
                note.write_text("ZIP経由の記録", encoding="utf-8")
                catalog = prepare_document(root, archive, placement, memory="memory_main")
                config = catalog.root / "ntk.toml"
                specification = config.read_text(encoding="utf-8")
                advertisements = (ModuleAdvertisement("memory_main", "1.1.0", (MEMORY_CONTRACT,)),)
                config.write_text("schema_version = 1\n[adapters]\n", encoding="utf-8")
                self.assertEqual(plan_configuration(catalog, existing=advertisements).adapters, ())
                metadata = {"kind": "knowledge", "source_kind": "reported", "occurred_at": "2026-12-03T00:00:00Z"}
                legacy_record = {
                    **metadata, "record_id": "existing-document", "content": note.read_text(encoding="utf-8"),
                    "source": f"{note.as_uri()}#sha256={sha256(note.read_bytes()).hexdigest()}",
                }
                async with start_configuration(catalog, lambda: group_at(root)) as active:
                    self.assertNotIn("document", active.group.modules)
                    client = active.group.client("requester")
                    await client.bind(MEMORY_KEY, "memory_main", timeout=5)
                    existing = await client.invoke(MEMORY_KEY, "put", legacy_record, timeout=5)
                    self.assertEqual(existing["sequence"], 1)
                config.write_text(specification.replace("enable_pdf = false", "enable_pdf = true"), encoding="utf-8")
                with self.assertRaises(AdapterPlanError) as missing:
                    plan_configuration(catalog, existing=advertisements)
                self.assertEqual(missing.exception.code, "python_dependency")
                self.assertIn("pypdf==7.2.0", str(missing.exception))
                config.write_text(specification, encoding="utf-8")
                receipt = None
                for restored in (False, True):
                    async with start_configuration(catalog, lambda: group_at(root), last_successful=restored) as active:
                        group = active.group
                        client = group.client("requester")
                        self.assertFalse(await client.candidates(DOCUMENT_PDF_KEY))
                        await client.bind(MEMORY_KEY, "memory_main", timeout=5)
                        self.assertEqual(await client.invoke(MEMORY_KEY, "get", "existing-document", timeout=5), existing)
                        if not restored:
                            await client.bind(DOCUMENT_KEY, "document", timeout=5)
                            previous = await client.invoke(DOCUMENT_KEY, "ingest", {
                                **metadata, "path": note.name, "record_id": "existing-document",
                            }, timeout=5)
                            self.assertEqual(previous, existing)
                            receipt = await client.invoke(DOCUMENT_KEY, "ingest", {
                                **metadata, "path": note.name, "record_id": "from-official-zip",
                            }, timeout=5)
                            self.assertEqual(receipt["content"], note.read_text(encoding="utf-8"))
                            self.assertEqual(receipt["sequence"], 2)
                        self.assertEqual(await client.invoke(MEMORY_KEY, "get", "from-official-zip", timeout=5), receipt)
                    self.assertTrue(group.process("document").cleanup_confirmed)
                selected = json.loads((catalog.root / "ntk.lock").read_bytes())["adapters"]["document"]
                self.assertEqual(selected["dependencies"], {"memory_module_id": "memory_main"})
                self.assertIsNone(find_spec("nymph_toolkit_document"))
