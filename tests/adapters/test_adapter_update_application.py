"""The next Runtime alone applies a verified update, with explicit recovery."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, prepare_updates, start_configuration
from nymph_toolkit.contracts import RuntimeFailure
from tests.adapters.test_adapter_composition_plan import selection
from tests.adapters.test_adapter_composition_start import _base, _CALENDAR, _CALENDAR_KEY, _DOC, _source
from tests.adapters.test_adapter_release_index import _OFFICIAL, ReleaseResponses
from tests.adapters.test_adapter_zip_catalog import ENVIRONMENT

_BASE_VERSION = "1.17.0"
_UPDATED_VERSION = "1.18.0"


def _release(root, module, package, label, contract, version, *, fail=False):
    digest = _source(root, module, package, label, contract, fail=fail, version=version)
    data = (root / f"{module}.zip").read_bytes()
    return {"package": package, "version": version, "ntk": [_BASE_VERSION], "asset": f"{package}-{version}.zip",
            "sha256": digest, "data_format": "format1", "migration": False}, data


class AdapterUpdateApplicationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.catalog = AdapterCatalog(self.root, environment=ENVIRONMENT)
        self.catalog.refresh()
        self.staging = self.root / "fixtures"
        self.staging.mkdir()
        self.responses = ReleaseResponses()
        self.config = self.root / "ntk.toml"
        self.lock = self.root / "ntk.lock"
        self.pending = self.root / "ntk.pending"
        self.authored = (
            "schema_version = 1\n" + selection() +
            selection("calendar", "my.calendar", "self").replace('"process"', '"local"') +
            f'[sources.official]\nrepository = "{_OFFICIAL}"\n'
            '[updates.document]\nsource = "official"\npolicy = "auto-compatible"\nbefore = "1.19.0"\n'
        )
        self.config.write_text(self.authored, encoding="utf-8", newline="\n")
        sources = (
            self._document(_BASE_VERSION, directory=self.catalog.inbox),
            self._calendar(_BASE_VERSION, directory=self.catalog.inbox),
        )
        self.responses.publish(_OFFICIAL, "base", *sources)

    def _document(self, version, *, directory=None, fail=False):
        return _release(directory or self.staging, _DOC, "ntk.document", "official", "ntk.document.import", version, fail=fail)

    def _calendar(self, version, *, directory=None):
        return _release(directory or self.staging, _CALENDAR, "my.calendar", "self", _CALENDAR_KEY.contract_id, version)

    def _start(self, **options):
        return start_configuration(self.catalog, lambda: _base(self.root), **options)

    @staticmethod
    def _versions(composed):
        return {item.module_id: item.package.manifest.version for item in composed.plan.adapters}

    async def _prepare(self):
        outcomes = await asyncio.to_thread(prepare_updates, self.catalog, reader=self.responses.read)
        return {row.module_id: row for row in outcomes}

    async def test_only_opted_in_adapter_changes_on_next_start_and_success_advances_baseline(self):
        document = self._document(_UPDATED_VERSION)
        calendar = self._calendar(_UPDATED_VERSION)
        self.responses.publish(_OFFICIAL, "new", document, calendar)
        async with self._start() as running:
            before = self.lock.read_bytes()
            self.assertEqual(self._versions(running), {"document": _BASE_VERSION, "calendar": _BASE_VERSION})
            outcomes = await self._prepare()
            self.assertEqual(outcomes["document"].status, "prepared")
            self.assertEqual(outcomes["calendar"].status, "manual")
            self.assertEqual(self.lock.read_bytes(), before)
            self.assertEqual(self._versions(running), {"document": _BASE_VERSION, "calendar": _BASE_VERSION})
        original = json.loads(self.pending.read_bytes())
        self.assertEqual(list(original["updates"]), ["document"])
        self.assertEqual(self.config.read_text(encoding="utf-8"), self.authored)
        async with self._start() as running:
            self.assertEqual(self._versions(running), {"document": _UPDATED_VERSION, "calendar": _BASE_VERSION})
            self.assertEqual(running.plan.changed, ("document",))
            locked = json.loads(self.lock.read_bytes())["adapters"]["document"]
            self.assertEqual(locked["sha256"], document[0]["sha256"])
            self.assertEqual(locked["origin"], {"repository": _OFFICIAL, "release": "new"})
        advanced = await self._prepare()
        self.assertEqual((advanced["document"].status, advanced["document"].version), ("unchanged", _UPDATED_VERSION))
        self.assertEqual(json.loads(self.pending.read_bytes()), original)

    async def test_sha256_pinned_adapter_stays_fixed_while_opted_in_adapter_updates(self):
        installed, _ = self.catalog.refresh()
        calendar_base = next(item for item in installed if item.manifest.package == "my.calendar")
        calendar_selection = selection("calendar", "my.calendar", "self").replace('"process"', '"local"')
        pinned_selection = calendar_selection.replace(
            'placement = "local"\n', f'placement = "local"\nsha256 = "{calendar_base.sha256}"\n',
        )
        authored = self.authored.replace(calendar_selection, pinned_selection)
        self.assertNotEqual(authored, self.authored)
        self.config.write_text(authored, encoding="utf-8", newline="\n")

        document = self._document(_UPDATED_VERSION)
        calendar = self._calendar(_UPDATED_VERSION)
        self.responses.publish(_OFFICIAL, "new", document, calendar)
        async with self._start() as running:
            before = self.lock.read_bytes()
            outcomes = await self._prepare()
            self.assertEqual(outcomes["document"].status, "prepared")
            self.assertEqual(outcomes["calendar"].status, "pinned")
            self.assertEqual(outcomes["calendar"].sha256, calendar_base.sha256)
            self.assertEqual(self.lock.read_bytes(), before)
            self.assertEqual(self._versions(running), {"document": _BASE_VERSION, "calendar": _BASE_VERSION})
        pending = json.loads(self.pending.read_bytes())
        self.assertEqual(list(pending["updates"]), ["document"])
        self.assertEqual(self.config.read_text(encoding="utf-8"), authored)
        self.assertFalse(any(url.endswith(calendar[0]["asset"]) for url in self.responses.requests))

        async with self._start() as running:
            self.assertEqual(self._versions(running), {"document": _UPDATED_VERSION, "calendar": _BASE_VERSION})
            self.assertEqual(running.plan.changed, ("document",))
            locked = json.loads(self.lock.read_bytes())["adapters"]
            self.assertEqual(locked["calendar"]["sha256"], calendar_base.sha256)
            self.assertEqual(locked["document"]["sha256"], document[0]["sha256"])
        self.assertEqual(self.config.read_text(encoding="utf-8"), authored)

    async def test_broken_start_and_missing_zip_keep_last_success_and_can_be_bypassed(self):
        async with self._start():
            first = self.lock.read_bytes()
        broken = self._document(_UPDATED_VERSION, fail=True)
        self.responses.publish(_OFFICIAL, "broken", broken)
        outcomes = await self._prepare()
        self.assertEqual(outcomes["document"].status, "prepared")
        with self.assertRaises(RuntimeFailure):
            async with self._start():
                self.fail("Failing initialization yielded an active Runtime")
        self.assertEqual(self.lock.read_bytes(), first)
        async with self._start(last_successful=True) as restored:
            self.assertEqual(self._versions(restored)["document"], _BASE_VERSION)
        stored = self.catalog.storage / "ntk.document" / _UPDATED_VERSION / broken[0]["sha256"] / "adapter.zip"
        stored.unlink()
        with self.assertRaises(AdapterPlanError):
            async with self._start():
                self.fail("A missing ZIP yielded an active Runtime")
        self.assertEqual(self.lock.read_bytes(), first)
        self.config.write_text(self.authored + "# choose the authored version again\n", encoding="utf-8")
        async with self._start() as restored:
            self.assertEqual(self._versions(restored)["document"], _BASE_VERSION)
        self.pending.write_text("not JSON", encoding="utf-8")
        with self.assertRaises(AdapterPlanError):
            async with self._start():
                self.fail("A malformed preparation file was applied")
        async with self._start(last_successful=True) as restored:
            self.assertEqual(self._versions(restored)["document"], _BASE_VERSION)
