"""Verify the Text Interaction console and Cognition dependencies using the actual ZIP."""

# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from examples.adapter_zip_setup import adapter_selection, stage_official, write_configuration
from nymph_toolkit.adapter_packages import AdapterCatalog, AdapterPlanError, plan_configuration
from nymph_toolkit.contracts import ModuleAdvertisement, Placement
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT
from nymph_toolkit.contracts.cognition_revision import COGNITION_REVISION_CONTRACT
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT

_EXAMPLE = Path(__file__).resolve().parents[2] / "examples/text_interaction_demo.py"
_RECORD = {
    "record_id": "existing-lesson", "kind": "knowledge", "source_kind": "reported",
    "source": "synthetic:text-interaction-zip", "occurred_at": "2026-12-03T00:00:00Z", "content": "犬 は 走る",
}
_TOKENS = ["犬", "は", "走る"]


class OfficialTextZipTests(unittest.TestCase):
    def test_console_restart_without_web_or_standalone_text(self):
        self.assertIsNone(find_spec("nymph_toolkit.adapters.text_interaction"))
        self.assertIsNone(find_spec("nymph_toolkit_text_interaction"))
        self.assertIsNone(find_spec("nymph_toolkit_web"))
        text_zip = Path(os.environ["NTK_TEST_TEXT_ZIP"])
        index = json.loads(Path(os.environ["NTK_TEST_ADAPTER_INDEX"]).read_text(encoding="utf-8"))
        rows = {entry["package"]: entry for entry in index["packages"]}
        self.assertEqual(set(rows), {"ntk.document", "ntk.web", "ntk.text_interaction", "ntk.input_candidate",
                                     "ntk.discord_voice"})
        self.assertEqual(rows["ntk.text_interaction"]["sha256"], sha256(text_zip.read_bytes()).hexdigest())
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            catalog = AdapterCatalog(root / "dependency-probe")
            text = stage_official(catalog, text_zip, "ntk.text_interaction")
            write_configuration(catalog, adapter_selection(
                "text", text, Placement.LOCAL, dependencies={"memory_module_id": "memory",
                                                            "cognition_module_id": "cognition"}, settings={},
            ))
            memory = ModuleAdvertisement("memory", "1.18.0", (MEMORY_CONTRACT,))
            unavailable = ModuleAdvertisement("cognition", "1.18.0", (COGNITION_CONTRACT,))
            with self.assertRaises(AdapterPlanError) as missing:
                plan_configuration(catalog, existing=(memory, unavailable))
            self.assertEqual(missing.exception.code, "dependency")
            cognition = ModuleAdvertisement("cognition", "1.18.0", (COGNITION_CONTRACT, COGNITION_REVISION_CONTRACT))
            self.assertEqual(plan_configuration(catalog, existing=(memory, cognition)).adapters[0].dependencies,
                             ("cognition", "memory"))
            first = self._session(root, text_zip, [
                {"operation": "observe", "args": [_RECORD]},
                {"operation": "learn", "args": [_RECORD["record_id"]],
                 "kwargs": {"tokens": _TOKENS, "concepts": ["movement"]}},
                {"operation": "correct", "args": [_RECORD["record_id"]],
                 "kwargs": {"tokens": _TOKENS, "concepts": ["run"], "command_id": "fix-zip", "expected_revision": 0}},
            ])
            self.assertEqual(first[0]["source"], _RECORD["source"])
            self.assertEqual(first[2]["revision"], 1)
            second = self._session(root, text_zip, [
                {"operation": "get_revision", "args": [_RECORD["record_id"]]},
                {"operation": "inspect", "args": ["犬"]},
            ])
            self.assertEqual(second[0]["revision"], 1)
            self.assertEqual(second[0]["concepts"], ["run"])
            self.assertEqual(second[1]["concepts"][0]["label"], "run")
            self.assertTrue((root / "memory.db").is_file())
            self.assertTrue((root / "cognition.db").is_file())

    def _session(self, root, text_zip, commands):
        completed = subprocess.run([
            sys.executable, "-I", "-W", "error", str(_EXAMPLE), "--adapter-zip", str(text_zip),
            "--interactive", "--data-dir", str(root),
        ], input="".join(json.dumps(command) + "\n" for command in commands),
            encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(completed.returncode, 0, (completed.stdout, completed.stderr))
        self.assertEqual(completed.stderr, "")
        rows = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual(len(rows), len(commands))
        return rows
