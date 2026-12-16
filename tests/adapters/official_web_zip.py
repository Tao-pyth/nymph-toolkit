"""Exercise two production ZIPs and update only Web in an installed base environment."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from hashlib import sha256
from http.server import ThreadingHTTPServer
from importlib.util import find_spec
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from zipfile import ZipFile

from examples.adapter_zip_setup import adapter_selection, stage_official, write_configuration
from examples.web_demo import Page
from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, prepare_updates, start_configuration
from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.document import DOCUMENT_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.web import WEB_KEY
from tests.adapters.test_adapter_composition_start import _base
from tests.adapters.test_adapter_release_index import _OFFICIAL, ReleaseResponses

_OLDER = "1.17.9"
_METADATA = {"kind": "knowledge", "source_kind": "reported", "occurred_at": "2026-12-03T00:00:00Z"}


def previous_web(current, version, root):
    older = root / "baseline-web.zip"
    old_declaration = f'version = "{version}"'
    new_declaration = f'version = "{_OLDER}"'
    with ZipFile(current) as source, ZipFile(older, "w") as destination:
        for name in source.namelist():
            content = source.read(name)
            if name == "adapter.toml":
                content = content.replace(old_declaration.encode(), new_declaration.encode(), 1)
            destination.writestr(name, content)
    return older


class OfficialWebZipTests(unittest.IsolatedAsyncioTestCase):
    async def test_web_document_and_verified_web_upgrade(self):
        self.assertIsNone(find_spec("nymph_toolkit.adapters.web"))
        self.assertIsNone(find_spec("nymph_toolkit_web"))
        self.assertIsNone(find_spec("nymph_toolkit_document"))
        web_zip = Path(os.environ["NTK_TEST_WEB_ZIP"])
        document_zip = Path(os.environ["NTK_TEST_DOCUMENT_ZIP"])
        index = json.loads(Path(os.environ["NTK_TEST_ADAPTER_INDEX"]).read_text(encoding="utf-8"))
        self.assertEqual(index["schema_version"], 1)
        release = {entry["package"]: entry for entry in index["packages"]}
        self.assertTrue({"ntk.document", "ntk.web"} <= set(release))
        for package, archive in (("ntk.document", document_zip), ("ntk.web", web_zip)):
            row = release[package]
            self.assertEqual(row["asset"], archive.name)
            self.assertEqual(row["sha256"], sha256(archive.read_bytes()).hexdigest())
        with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .01})
            worker.start()
            try:
                for placement in Placement:
                    with self.subTest(placement=placement), TemporaryDirectory() as directory:
                        await self._exercise(Path(directory).resolve(), web_zip, document_zip, release, placement, server.server_port)
            finally:
                server.shutdown()
                worker.join()

    async def _exercise(self, root, web_zip, document_zip, release, placement, port):
        origin = f"http://127.0.0.1:{port}"
        catalog = AdapterCatalog(root / "composition")
        old = previous_web(web_zip, release["ntk.web"]["version"], root)
        web = stage_official(catalog, old, "ntk.web")
        document = stage_official(catalog, document_zip, "ntk.document")
        dependency = {"memory_module_id": "memory_main"}
        doc_config = adapter_selection("document", document, Placement.LOCAL, dependencies=dependency,
                                       settings={"root": root.as_posix()})
        updates = (f'[sources.official]\nrepository = "{_OFFICIAL}"\n'
                   '[updates.web]\nsource = "official"\npolicy = "auto-compatible"\nbefore = "1.19.0"\n')
        for bad in ([], ["valid type", 42]):
            bad_config = adapter_selection("web", web, placement, dependencies=dependency,
                                           settings={"allowed_origins": bad}, pinned=False)
            write_configuration(catalog, doc_config, bad_config, updates)
            with self.assertRaises(AdapterPlanError) as invalid:
                async with start_configuration(catalog, lambda: _base(root)):
                    self.fail("An invalid origin list was accepted")
            self.assertEqual(invalid.exception.code, "config")
        web_config = adapter_selection("web", web, placement, dependencies=dependency,
                                       settings={"allowed_origins": [origin]}, pinned=False)
        write_configuration(catalog, doc_config, web_config, updates)
        responses = ReleaseResponses()
        responses.publish(_OFFICIAL, "release-candidate",
                          (release["ntk.web"], web_zip.read_bytes()), (release["ntk.document"], document_zip.read_bytes()))
        baseline = dict(release["ntk.web"], version=_OLDER, asset=old.name, sha256=web.sha256)
        responses.publish(_OFFICIAL, "synthetic-baseline", (baseline, old.read_bytes()))
        note = root / "note.md"
        note.write_text("Document と Web を同時に選ぶ。", encoding="utf-8")
        for restored in (False, True):
            async with start_configuration(catalog, lambda: _base(root)) as active:
                group = active.group
                selected = {item.module_id: item for item in active.plan.adapters}
                self.assertEqual(selected["document"].package.sha256, document.sha256)
                web_version = release["ntk.web"]["version"] if restored else _OLDER
                self.assertEqual(selected["web"].package.manifest.version, web_version)
                copy = selected["web"].factory_config()["allowed_origins"]
                copy.append("http://unconfigured.test")
                self.assertEqual(selected["web"].factory_config()["allowed_origins"], [origin])
                client = group.client("requester")
                for key, provider in ((WEB_KEY, "web"), (DOCUMENT_KEY, "document"), (MEMORY_KEY, "memory_main")):
                    await client.bind(key, provider, timeout=5)
                saved = await client.invoke(WEB_KEY, "ingest", dict(
                    _METADATA, url=f"{origin}/page", record_id=f"page-{restored}",
                ), timeout=10)
                self.assertEqual(saved["content"], "猫 は 眠る")
                self.assertEqual(json.loads(saved["source"])["url"], f"{origin}/page")
                refused = await client.invoke(WEB_KEY, "ingest", dict(
                    _METADATA, url=f"http://localhost:{port}/denied", record_id="refused",
                ), timeout=5)
                self.assertEqual(refused.code, "web.origin")
                self.assertEqual((await client.invoke(MEMORY_KEY, "get", "refused", timeout=5)).code, "memory.not_found")
                if restored:
                    self.assertEqual((await client.invoke(MEMORY_KEY, "get", "page-False", timeout=5))["content"], "猫 は 眠る")
                else:
                    receipt = await client.invoke(DOCUMENT_KEY, "ingest", dict(
                        _METADATA, path=note.name, record_id="document",
                    ), timeout=5)
                    self.assertEqual(receipt["content"], note.read_text(encoding="utf-8"))
                    planned = await asyncio.to_thread(prepare_updates, catalog, reader=responses.read)
                    self.assertEqual({row.module_id: row.status for row in planned}, {"document": "pinned", "web": "prepared"})
                    self.assertEqual(selected["web"].package.manifest.version, _OLDER)
                self.assertEqual((await client.invoke(MEMORY_KEY, "get", "document", timeout=5))["content"],
                                 note.read_text(encoding="utf-8"))
            self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))
        self.assertIsNone(find_spec("nymph_toolkit_web"))
