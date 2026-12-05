"""Resolve exact adapter selections, dependencies and a diff before any launch."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, plan_configuration
from nymph_toolkit.contracts import ModuleAdvertisement, Placement
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from tests.adapters.test_adapter_zip_catalog import ENVIRONMENT, archive, manifest

MEMORY = ModuleAdvertisement("memory_main", "1.17.0", (MEMORY_CONTRACT,))


def selection(module_id="document", package="ntk.document", source="official", *,
              dependency="memory_main", root="D:/Documents", extra="", sha256=None):
    digest = "" if sha256 is None else f'sha256 = "{sha256}"\n'
    root_option = "" if root is None else f"root = {json.dumps(root)}\n"
    return f'''
[adapters.{module_id}]
package = "{package}"
source = "{source}"
version = "1.17.0"
placement = "process"
{digest}
[adapters.{module_id}.dependencies]
memory_module_id = "{dependency}"

[adapters.{module_id}.config]
{root_option}{extra}
'''


class AdapterCompositionPlanTests(unittest.TestCase):
    def _workspace(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        catalog = AdapterCatalog(root, environment=ENVIRONMENT)
        catalog.refresh()
        return catalog

    def _write(self, catalog, *selections):
        configuration = "schema_version = 1\n" + "".join(selections)
        (catalog.root / "ntk.toml").write_text(configuration, encoding="utf-8")

    def _failure(self, catalog, code, existing=(MEMORY,)):
        with self.assertRaises(AdapterPlanError) as failure:
            plan_configuration(catalog, existing=existing)
        self.assertEqual(failure.exception.code, code)
        return failure.exception

    def test_selects_same_format_packages_and_separates_diff_from_lock(self):
        catalog = self._workspace()
        official = archive(catalog.inbox / "document.zip")
        archive(catalog.inbox / "calendar.zip", manifest("my.calendar", "self", contract="my.calendar.read"))
        archive(catalog.inbox / "unused.zip", manifest("vendor.text", "partner"))
        doc = selection(extra='secret = "credential:bridge.token"\n')
        own = selection("calendar", "my.calendar", "self")
        self._write(catalog, doc, own)
        plan = plan_configuration(catalog, existing=(MEMORY,))
        self.assertEqual([item.module_id for item in plan.adapters], ["calendar", "document"])
        self.assertEqual(plan.added, ("calendar", "document"))
        document = plan.adapters[1]
        self.assertEqual(document.dependencies, ("memory_main",))
        self.assertEqual(document.factory_config(), {
            "root": "D:/Documents", "secret": "credential:bridge.token", "memory_module_id": "memory_main",
        })
        self.assertEqual(document.placement, Placement.PROCESS)
        self.assertEqual(document.package.sha256, official)
        self.assertEqual(len(document.contracts), 1)
        lock = catalog.root / "ntk.lock"
        self.assertFalse(lock.exists())
        lock.write_text(json.dumps(plan.lock_payload()), encoding="utf-8")
        same = plan_configuration(catalog, existing=(MEMORY,))
        self.assertEqual((same.added, same.changed, same.removed), ((), (), ()))
        saved = lock.read_bytes()
        self._write(catalog, selection(root="D:/Updated"))
        next_plan = plan_configuration(catalog, existing=(MEMORY,))
        self.assertEqual((next_plan.added, next_plan.changed, next_plan.removed), ((), ("document",), ("calendar",)))
        self.assertEqual(lock.read_bytes(), saved)

    def test_json_configuration_survives_planning_and_lock_serialization(self):
        catalog = self._workspace()
        archive(catalog.inbox / "document.zip")
        value = '[1, "猫", { values = [2, 3] }]'
        self._write(catalog, selection(extra=f"json_settings = {value}\n"))
        plan = plan_configuration(catalog, existing=(MEMORY,))
        settings = plan.adapters[0].factory_config()
        self.assertEqual(settings["json_settings"], [1, "猫", {"values": [2, 3]}])
        encoded = plan.lock_bytes()
        self.assertIn('"json_settings":[1,"猫",{"values":[2,3]}]', encoded.decode("utf-8"))

    def test_rejects_unavailable_hash_configuration_aliases_and_missing_py_deps(self):
        catalog = self._workspace()
        expected = archive(catalog.inbox / "document.zip")
        archive(catalog.inbox / "second.zip", source="different adapter file")
        self._write(catalog, selection())
        self._failure(catalog, "ambiguous")
        self._write(catalog, selection(sha256="0" * 64))
        self._failure(catalog, "hash")
        self._write(catalog, selection(sha256=expected, dependency="unknown"))
        self._failure(catalog, "dependency")
        self._write(catalog, selection(sha256=expected, root=None))
        self._failure(catalog, "config")
        self._write(catalog, selection(sha256=expected, extra='secret = "example-value"'))
        error = self._failure(catalog, "config")
        self.assertNotIn("example-value", str(error))
        self._write(catalog, selection(sha256=expected, extra="enable_pdf = true"))
        with patch("nymph_toolkit.adapter_packages._plan.version", return_value="1.0.0"):
            self._failure(catalog, "python_dependency")
        with patch("nymph_toolkit.adapter_packages._plan.version", return_value="7.2.0"):
            active = plan_configuration(catalog, existing=(MEMORY,))
        self.assertEqual(len(active.adapters[0].contracts), 2)
        self._write(catalog, selection("document", sha256=expected), selection("Document", sha256=expected))
        self._failure(catalog, "duplicate")
        self._write(catalog, selection(MEMORY.module_id, sha256=expected))
        self._failure(catalog, "duplicate")

    def test_orders_selected_providers_and_reports_removed_dependency_or_cycle(self):
        catalog = self._workspace()
        archive(catalog.inbox / "document.zip")
        support = manifest("my.calendar", "self").replace("ntk.memory.records", "ntk.document.import")
        archive(catalog.inbox / "calendar.zip", support)
        own = selection("calendar", "my.calendar", "self", dependency="document")
        self._write(catalog, own, selection())
        plan = plan_configuration(catalog, existing=(MEMORY,))
        self.assertEqual([item.module_id for item in plan.adapters], ["document", "calendar"])
        self._write(catalog, own)
        self._failure(catalog, "dependency")
        self._write(catalog, own, selection("document", "my.calendar", "self", dependency="calendar"))
        self._failure(catalog, "cycle")
