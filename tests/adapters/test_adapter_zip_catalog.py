"""Refresh common ZIPs and reject invalid metadata without importing the adapters."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from nymph_toolkit.adapter_packages import AdapterCatalog, Environment
from nymph_toolkit.adapter_packages.__main__ import main
from nymph_toolkit.adapter_packages._archive import MAX_MEMBERS
from nymph_toolkit.adapter_packages._manifest import parse_manifest
from nymph_toolkit.adapter_packages._plan import _config_matches

ENVIRONMENT = Environment("1.17.0", "3.12", sys.platform)
MODULE = "ntk_unexecuted_fixture"
CODE = 'raise AssertionError("Discovery executed the adapter")\n'


def manifest(package="ntk.document", source="official", python="3.12", contract="ntk.document.import",
             credential_label=None):
    label = "" if credential_label is None else f'label = "{credential_label}"\n'
    return f'''schema_version = 1
package = "{package}"
version = "1.17.0"
source = "{source}"
factory = "{MODULE}:factory"

[compatibility]
ntk = ["1.17.0"]
python = ["{python}"]
platforms = ["win32", "linux", "darwin"]

[[provides]]
id = "{contract}"
version = "1"
operations = {{ ingest = "async" }}

[[provides]]
id = "ntk.document.pdf"
version = "1"
operations = {{ read_page = "async", ingest_page = "async" }}
when = "enable_pdf"

[dependencies.memory_module_id]
id = "ntk.memory.records"
version = "1"

[config.root]
type = "text"

[config.enable_pdf]
type = "boolean"
required = false

[config.secret]
type = "credential_ref"
required = false
{label}

[config.json_settings]
type = "json"
required = false

[[python_requirements]]
name = "pypdf"
version = "7.2.0"
when = "enable_pdf"
'''


def archive(path, declaration=None, *, source=CODE, extra=None, include_factory=True):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("adapter.toml", manifest() if declaration is None else declaration)
        if include_factory:
            package.writestr(f"src/{MODULE}/__init__.py", source)
        for name, contents in (extra or {}).items():
            package.writestr(name, contents)
    return sha256(path.read_bytes()).hexdigest()


class AdapterZipCatalogTests(unittest.TestCase):
    def _catalog(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        catalog = AdapterCatalog(root, environment=ENVIRONMENT)
        self.assertEqual(catalog.refresh(), ((), ()))
        return catalog

    def test_common_format_persists_hashes_and_reports_without_import(self):
        catalog = self._catalog()
        inbound = catalog.inbox
        official = archive(inbound / "official.zip")
        archive(inbound / "calendar.zip", manifest("own.calendar", "self", contract="local.calendar.read"))
        archive(inbound / "partner.zip", manifest("vendor.reader", "partner"))
        archive(inbound / "official-other.zip", source=CODE + "\n# distinct ZIP payload\n")
        before = set(sys.modules)
        installed, rejected = catalog.refresh()
        self.assertEqual(rejected, ())
        self.assertEqual(len(installed), 4)
        self.assertEqual(set(sys.modules) & {MODULE}, before & {MODULE})
        self.assertEqual({item.manifest.source for item in installed}, {"official", "self", "partner"})
        chosen = next(item for item in installed if item.sha256 == official)
        self.assertEqual(chosen.manifest.dependencies[0][0], "memory_module_id")
        self.assertEqual(chosen.manifest.dependencies[0][1].contract_id, "ntk.memory.records")
        self.assertEqual(chosen.manifest.python_requirements[0].when, "enable_pdf")
        self.assertEqual(chosen.source_directory.joinpath(MODULE, "__init__.py").read_text(), CODE)
        self.assertEqual(sha256(chosen.archive.read_bytes()).hexdigest(), official)
        self.assertTrue((inbound / "official.zip").is_file())
        (inbound / "official.zip").unlink()
        self.assertEqual(catalog.refresh(), (installed, ()))
        with patch.object(Environment, "current", return_value=ENVIRONMENT), redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["--root", str(catalog.root), "refresh"]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(len(result["installed"]), 4)
        self.assertFalse(result["rejected"])

    def test_json_configuration_uses_canonical_size_depth_and_value_limits(self):
        self.assertTrue(_config_matches({"日本語": [1, True, None]}, "json"))
        self.assertTrue(_config_matches("a" * 32766, "json"))
        self.assertFalse(_config_matches("a" * 32767, "json"))
        self.assertTrue(_config_matches([None] * 4095, "json"))
        self.assertFalse(_config_matches([None] * 4096, "json"))
        depth_16 = 0
        for _ in range(15):
            depth_16 = [depth_16]
        self.assertTrue(_config_matches(depth_16, "json"))
        self.assertFalse(_config_matches([depth_16], "json"))
        self.assertFalse(_config_matches({1: "non-string key"}, "json"))
        self.assertFalse(_config_matches(math.nan, "json"))
        self.assertFalse(_config_matches(math.inf, "json"))
        cyclic = []
        cyclic.append(cyclic)
        self.assertFalse(_config_matches(cyclic, "json"))

    def test_only_credential_manifest_fields_may_have_labels(self):
        declaration = manifest(credential_label="Fixture API key")
        parsed = parse_manifest(declaration.encode("utf-8"))
        fields = dict(parsed.config)
        self.assertEqual(fields["secret"].label, "Fixture API key")
        invalid = declaration.replace(
            '[config.root]\ntype = "text"', '[config.root]\ntype = "text"\nlabel = "not a credential"',
        )
        with self.assertRaisesRegex(ValueError, "credential fields"):
            parse_manifest(invalid.encode("utf-8"))
        invalid_name = declaration.replace(
            '[config.secret]', '[config.API_KEY]',
        )
        with self.assertRaisesRegex(ValueError, "credential fields"):
            parse_manifest(invalid_name.encode("utf-8"))

    def test_rejected_archives_do_not_create_unsafe_or_incompatible_packages(self):
        catalog = self._catalog()
        inbound = catalog.inbox
        (inbound / "broken.zip").write_bytes(b"synthetic malformed file")
        archive(inbound / "schema.zip", manifest().replace("schema_version = 1", "schema_version = 8"))
        archive(inbound / "environment.zip", manifest(python="3.99"))
        archive(inbound / "missing-factory.zip", include_factory=False)
        archive(inbound / "invalid-path.zip", extra={"src/../outside.txt": "synthetic"})
        archive(inbound / "special-name.zip", extra={"src/CON.txt": "synthetic"})
        archive(inbound / "case-conflict.zip", extra={"src/Foo/a.txt": "a", "src/foo/b.txt": "b"})
        archive(inbound / "file-parent.zip", extra={"src/asset": "one", "src/asset/file.txt": "two"})
        archive(inbound / "many.zip", extra={f"src/data-{index}": "" for index in range(MAX_MEMBERS)})
        archive(inbound / "bad-mode.zip", manifest().replace('ingest = "async"', 'ingest = "invalid"'))
        installed, rejected = catalog.refresh()
        self.assertEqual(installed, ())
        self.assertEqual({Path(item["path"]).name: item["code"] for item in rejected}, {
            "broken.zip": "zip", "schema.zip": "manifest", "environment.zip": "compatibility",
            "missing-factory.zip": "layout", "invalid-path.zip": "path", "special-name.zip": "path",
            "case-conflict.zip": "path", "file-parent.zip": "path", "many.zip": "capacity",
            "bad-mode.zip": "manifest",
        })
        self.assertFalse(any(catalog.storage.iterdir()))
        self.assertFalse((catalog.root / "outside.txt").exists())

    def test_changed_stored_payload_is_never_listed_as_verified(self):
        catalog = self._catalog()
        path = catalog.inbox / "adapt.zip"
        archive(path)
        (stored,), errors = catalog.refresh()
        self.assertFalse(errors)
        path.unlink()
        (stored.source_directory / MODULE / "unverified.py").write_text("# not in original ZIP")
        installed, rejected = catalog.refresh()
        self.assertEqual(installed, ())
        self.assertEqual([item["code"] for item in rejected], ["integrity"])
