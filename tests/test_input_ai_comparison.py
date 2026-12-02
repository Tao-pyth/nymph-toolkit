"""Offline rehearsal of the ADR 0033 comparison through public prepare."""

# SPDX-License-Identifier: Apache-2.0
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.adapters.input_candidate._structured import StructuredOutputError
from tools import compare_input_ai as comparison


class InputAIComparisonTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_prepare_collection_and_blind_scoring(self):
        calls = Counter()

        async def simulate(_adapter, content):
            calls[content] += 1
            if content == comparison._CASES["defaults"]["document"] and calls[content] == 1:
                error = StructuredOutputError("claim_quote")
                error.add_note("private fixture failure")
                raise error
            if content == comparison._CASES["unknown-version"]["document"] and calls[content] == 1:
                return {"content": "fixture-secret-value", "kind": None, "source_kind": None}
            return {"content": "synthetic candidate", "kind": None, "source_kind": None}

        with TemporaryDirectory() as directory:
            output = Path(directory) / "comparison"
            with patch("nymph_toolkit.adapters.input_candidate._Preparation._call_external", simulate):
                await comparison._collect(output, "fixture-responses", "fixture-secret-value")
            raw = (output / "run-private.json").read_text(encoding="utf-8")
            blind_text = (output / "review-blind.json").read_text(encoding="utf-8")

        self.assertEqual(len(calls), 7)
        self.assertEqual(set(calls.values()), {3})
        self.assertNotIn("private fixture failure", raw)
        self.assertNotIn("fixture-secret-value", raw)
        self.assertNotIn("fixture-responses", blind_text)
        blind = json.loads(blind_text)
        self.assertEqual(len(blind["cases"]), 7)
        self.assertEqual(len(blind["candidates"]), 19)
        self.assertTrue(all(set(candidate) == {"id", "case", "content"} for candidate in blind["candidates"]))
        scores = {
            row["id"]: {"matched": list(range(1, len(blind["cases"][row["case"]]["required"]) + 1)),
                        "critical_errors": 0}
            for row in blind["candidates"]
        }
        report = json.loads(raw)
        self.assertTrue(report["complete"])
        self.assertEqual(len(report["results"]), 21)
        self.assertEqual(
            {row["case"]: row["failure_reason"] for row in report["results"] if row["status"] == "processing_failure"},
            {"defaults": "claim_quote", "unknown-version": "unclassified"},
        )
        scores[next(iter(scores))]["critical_errors"] = 1
        summary = comparison._summarize(report, scores)
        self.assertFalse(summary["comparison_complete"])
        provider = summary["providers"]["responses"]
        self.assertEqual((provider["passed"], provider["critical_errors"], provider["processing_failures"]), (18, 1, 2))
        self.assertGreaterEqual(provider["max_seconds"], provider["median_seconds"])
        self.assertGreaterEqual(provider["median_seconds"], 0)
        with self.assertRaises(ValueError):
            comparison._summarize(report, {})
        with self.assertRaises(ValueError):
            comparison._summarize(dict(report, complete=False), scores)


class ResponsesOnlyComparisonTests(unittest.TestCase):
    def test_windows_cli_uses_only_responses_key_and_collects_21_results(self):
        calls = Counter()

        async def simulate(_adapter, content):
            calls[content] += 1
            return {"content": "synthetic candidate", "kind": None, "source_kind": None}

        with TemporaryDirectory() as directory:
            output = Path(directory) / "responses"
            argv = ["compare_input_ai.py", "collect", "--provider", "responses",
                    "--confirm-synthetic-send", "--responses-model", "fixture", "--output", str(output)]
            with (
                patch("sys.argv", argv),
                patch.object(comparison.platform, "system", return_value="Windows"),
                patch.object(comparison, "lookup_secret", return_value="fixture-secret-value") as lookup,
                patch("nymph_toolkit.adapters.input_candidate._Preparation._call_external", simulate),
            ):
                comparison.main()
            lookup.assert_called_once_with(comparison.default_file(), "OPENAI_API_KEY")
            report = json.loads((output / "run-private.json").read_text(encoding="utf-8"))
            blind = json.loads((output / "review-blind.json").read_text(encoding="utf-8"))

        self.assertEqual(calls, Counter({case["document"]: 3 for case in blind["cases"].values()}))
        self.assertTrue(report["complete"])
        self.assertEqual(report["models"], {"responses": "fixture"})
        self.assertEqual(len(blind["candidates"]), 21)
        scores = {
            row["id"]: {"matched": list(range(1, len(blind["cases"][row["case"]]["required"]) + 1)),
                        "critical_errors": 0}
            for row in blind["candidates"]
        }
        summary = comparison._summarize(report, scores)
        self.assertFalse(summary["comparison_complete"])
        self.assertEqual(set(summary["providers"]), {"responses"})
        self.assertEqual(summary["providers"]["responses"]["passed"], 21)
        with self.assertRaises(ValueError):
            comparison._summarize(dict(report, models={"responses": "fixture", "codex": "fixture"}), scores)
        with self.assertRaises(ValueError):
            comparison._summarize(dict(report, results=report["results"][1:]), scores)
