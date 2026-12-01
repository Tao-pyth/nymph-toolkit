"""Offline rehearsal of the ADR 0033 comparison through public prepare."""

# SPDX-License-Identifier: Apache-2.0
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import compare_input_ai as comparison


class InputAIComparisonTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_prepare_collection_and_blind_scoring(self):
        calls = Counter()

        async def simulate(adapter, content):
            key = (adapter.provider, content)
            calls[key] += 1
            if content == comparison._CASES["unknown-version"]["document"] and calls[key] == 1:
                if adapter.provider == "codex":
                    raise ValueError("private fixture failure")
                return {"content": "fixture-secret-value", "kind": None, "source_kind": None}
            return {"content": "synthetic candidate", "kind": None, "source_kind": None}

        with TemporaryDirectory() as directory:
            output = Path(directory) / "comparison"
            with patch("nymph_toolkit.adapters.input_candidate._Preparation._call_external", simulate):
                await comparison._collect(output, {"codex": "fixture-codex", "responses": "fixture-responses"},
                                          Path(directory) / "codex", ["fixture-secret-value"])
            raw = (output / "run-private.json").read_text(encoding="utf-8")
            blind_text = (output / "review-blind.json").read_text(encoding="utf-8")

        self.assertEqual(len(calls), 14)
        self.assertEqual(set(calls.values()), {3})
        self.assertNotIn("private fixture failure", raw)
        self.assertNotIn("fixture-secret-value", raw)
        self.assertNotIn("fixture-codex", blind_text)
        blind = json.loads(blind_text)
        self.assertEqual(len(blind["cases"]), 7)
        self.assertEqual(len(blind["candidates"]), 40)
        self.assertTrue(all(set(candidate) == {"id", "case", "content"} for candidate in blind["candidates"]))
        scores = {
            row["id"]: {"matched": list(range(1, len(blind["cases"][row["case"]]["required"]) + 1)),
                        "critical_errors": 0}
            for row in blind["candidates"]
        }
        report = json.loads(raw)
        self.assertTrue(report["complete"])
        self.assertEqual(len(report["results"]), 42)
        codex_result = next(row["id"] for row in report["results"]
                            if row["provider"] == "codex" and row["status"] == "ready")
        scores[codex_result]["critical_errors"] = 1
        summary = comparison._summarize(report, scores)["providers"]
        self.assertEqual((summary["codex"]["passed"], summary["codex"]["critical_errors"]), (19, 1))
        self.assertEqual((summary["responses"]["passed"], summary["responses"]["critical_errors"]), (20, 0))
        self.assertTrue(all(row["processing_failures"] == 1 for row in summary.values()))
        self.assertTrue(all(row["max_seconds"] >= row["median_seconds"] >= 0 for row in summary.values()))
        with self.assertRaises(ValueError):
            comparison._summarize(report, {})
        with self.assertRaises(ValueError):
            comparison._summarize(dict(report, complete=False), scores)
