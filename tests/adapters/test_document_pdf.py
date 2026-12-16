"""Positioned extraction and explicit Memory import using the optional PDF extra."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import asynccontextmanager
from datetime import timedelta
from hashlib import sha256
from importlib.util import find_spec
import os
from pathlib import Path
import tempfile
import unittest

from examples.input_candidate_demo import settings
from examples.adapter_zip_setup import prepare_document
from nymph_toolkit.adapter_packages import start_configuration
from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
from nymph_toolkit.contracts.document import DOCUMENT_CONTRACT, DOCUMENT_KEY, DOCUMENT_PDF_CONTRACT, DOCUMENT_PDF_KEY
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT, INPUT_LEDGER_CONTRACT, INPUT_LEDGER_KEY
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime

STAMP = "2026-12-03T09:00:00+09:00"


def _write_pdf(path, texts, *, encrypted=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for text in texts:
        page = writer.add_blank_page(width=612, height=792)
        if text is not None:
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            stream = DecodedStreamObject()
            stream.set_data(b"BT /F1 12 Tf 20 700 Td (" + text.encode("ascii") + b") Tj ET")
            page.replace_contents(stream)
    if encrypted:
        writer.encrypt("synthetic-password", algorithm="RC4-40")
    writer.write(path)
    return sha256(path.read_bytes()).hexdigest()


def _group(root, placement, *, zip_selected=False):
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
        root / "core", root / "archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05,
    ))
    group.register_module(
        ModuleSpec("memory", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("memory", "1.17.0", (MEMORY_CONTRACT,)),
        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "records.db")}, placement,
    )
    if not zip_selected:
        group.register_module(
            ModuleSpec("document", ModuleKind.ADAPTER, ("memory",)),
            ModuleAdvertisement("document", "1.17.0", (DOCUMENT_CONTRACT, DOCUMENT_PDF_CONTRACT)),
            "nymph_toolkit_document:factory",
            {"root": str(root), "memory_module_id": "memory", "enable_pdf": True}, placement,
        )
    group.register_module(
        ModuleSpec("prepare", ModuleKind.ADAPTER),
        ModuleAdvertisement("prepare", "1.17.0", (INPUT_CANDIDATE_CONTRACT,)),
        "nymph_toolkit.adapters.input_candidate:factory", settings("defaults"), placement,
    )
    group.register_module(
        ModuleSpec("ledger", ModuleKind.ADAPTER, ("prepare", "memory")),
        ModuleAdvertisement("ledger", "1.17.0", (INPUT_LEDGER_CONTRACT,)),
        "nymph_toolkit.adapters.input_candidate:ledger_factory",
        {"path": str(root / "candidate.db"), "preparation_module_id": "prepare",
         "memory_module_id": "memory", "ttl_seconds": 300}, placement,
    )
    group.register_module(
        ModuleSpec("requester", ModuleKind.SUBSYSTEM, ("document", "ledger")),
        ModuleAdvertisement("requester", "1.17.0", ()),
        "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
    )
    return group


@unittest.skipUnless(find_spec("pypdf"), "requires the optional PDF extra")
class DocumentPDFTests(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def _start(self, root, placement):
        archive = os.environ.get("NTK_TEST_DOCUMENT_ZIP")
        if archive:
            catalog = prepare_document(root, archive, placement, pdf=True)
            async with start_configuration(catalog, lambda: _group(root, placement, zip_selected=True)) as active:
                yield active.group
        else:
            group = _group(root, placement)
            runtime = Runtime(group)
            await runtime.start()
            try:
                yield group
            finally:
                await runtime.stop()

    async def test_page_positions_and_explicit_memory_import_in_both_placements(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                path = root / "two pages.PDF"
                digest = _write_pdf(path, ("First page", "Second page", None))
                (root / "legacy.md").write_text("**Existing markdown**", encoding="utf-8")
                async with self._start(root, placement) as group:
                    client = group.client("requester")
                    for key, provider in (
                        (DOCUMENT_PDF_KEY, "document"), (DOCUMENT_KEY, "document"),
                        (MEMORY_KEY, "memory"), (INPUT_LEDGER_KEY, "ledger"),
                    ):
                        await client.bind(key, provider, timeout=5)
                    for page, text in ((1, "First page"), (2, "Second page")):
                        extracted = await client.invoke(
                            DOCUMENT_PDF_KEY, "read_page", path.name, page=page, timeout=5,
                        )
                        self.assertEqual(extracted, {
                            "page": page, "page_count": 3, "sha256": digest,
                            "input": {
                                "input_type": "document", "content": text, "acquisition": "ntk.document.pdf/1",
                                "source": f"{path.as_uri()}#page={page}&sha256={digest}",
                            },
                        })
                    before = await client.invoke(MEMORY_KEY, "query", timeout=5)
                    self.assertEqual(before["records"], [])
                    staged = await client.invoke(INPUT_LEDGER_KEY, "stage", "pdf-staging", {
                        "record_id": "pdf-candidate", "input": extracted["input"], "fields": {"occurred_at": STAMP},
                    }, timeout=10)
                    self.assertEqual(staged["status"], "staged")
                    self.assertEqual(staged["source"], extracted["input"]["source"])
                    self.assertEqual(staged["record"]["content"], "Second page")
                    self.assertEqual((await client.invoke(MEMORY_KEY, "query", timeout=5))["records"], [])
                    metadata = {"kind": "knowledge", "source_kind": "reported", "occurred_at": STAMP}
                    request = dict(metadata, path=path.name, page=2, record_id="pdf-page-2")
                    receipt = await client.invoke(DOCUMENT_PDF_KEY, "ingest_page", request, timeout=5)
                    self.assertEqual(receipt["source"], f"{path.as_uri()}#page=2&sha256={digest}")
                    self.assertEqual(receipt["content"], "Second page")
                    self.assertEqual(receipt["occurred_at"], "2026-12-03T00:00:00+00:00")
                    self.assertEqual(await client.invoke(DOCUMENT_PDF_KEY, "ingest_page", request, timeout=5), receipt)
                    self.assertEqual(await client.invoke(MEMORY_KEY, "get", "pdf-page-2", timeout=5), receipt)
                    for page, code in ((3, "document.pdf_no_text"), (4, "document.pdf_page"), (True, "document.pdf_page")):
                        failed = await client.invoke(
                            DOCUMENT_PDF_KEY, "ingest_page", dict(request, page=page, record_id="refused"), timeout=5,
                        )
                        self.assertEqual(failed.code, code)
                    self.assertEqual((await client.invoke(MEMORY_KEY, "query", timeout=5))["records"], [receipt])
                    legacy = await client.invoke(
                        DOCUMENT_KEY, "ingest", dict(metadata, path="legacy.md", record_id="legacy-text"), timeout=5,
                    )
                    self.assertEqual(legacy["content"], "**Existing markdown**")
                self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

    def test_parser_bounds_encryption_and_failures_pass_no_record(self):
        from nymph_toolkit_document._pdf import MAX_FILE_BYTES, MAX_PAGES, MAX_TEXT_BYTES, read_page, read_pdf_record

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "bad.pdf").write_bytes(b"%PDF-1.7\nbroken file\n")
            (root / "oversize.pdf").write_bytes(b"a" * (MAX_FILE_BYTES + 1))
            _write_pdf(root / "encrypted.pdf", ("Encrypted",), encrypted=True)
            _write_pdf(root / "many.pdf", [None] * (MAX_PAGES + 1))
            _write_pdf(root / "long.pdf", ("A" * (MAX_TEXT_BYTES + 1),))
            _write_pdf(root / "memory-limit.pdf", ("A" * 4096,))
            cases = {
                "bad.pdf": "document.pdf_invalid", "oversize.pdf": "document.too_large",
                "encrypted.pdf": "document.pdf_encrypted", "many.pdf": "document.too_large",
                "long.pdf": "document.too_large", "../two.pdf": "document.invalid",
                "missing.pdf": "document.read", "note.txt": "document.unsupported",
            }
            for name, code in cases.items():
                with self.subTest(name=name):
                    self.assertEqual(read_page(root, name, 1).code, code)
            self.assertEqual(len(read_page(root, "memory-limit.pdf", 1)["input"]["content"]), 4096)
            self.assertEqual(read_pdf_record(root, {
                "path": "memory-limit.pdf", "page": 1, "record_id": "too-long",
                "kind": "knowledge", "source_kind": "reported", "occurred_at": STAMP,
            }).code, "document.too_large")
