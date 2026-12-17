"""Regression checks for stale customer guidance and changed deliverables."""

# SPDX-License-Identifier: Apache-2.0
from datetime import datetime, timedelta, timezone
import json
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools.check_customer_docs import (RECORD, artifacts, check_release, check_review,
                                       compact_text, digest, inputs, validate)
from tools.customer_preview import ACTION, WORKFLOW, due, fingerprint, main, quality_checks, should_build


class CustomerDocsChecks(unittest.TestCase):
    def test_cjk_pdf_title_normalization_keeps_different_text_distinct(self):
        self.assertEqual(compact_text('契約・利用ガイド'), compact_text('契約・利⽤\nガイド'))
        self.assertNotEqual(compact_text('契約・利用ガイド'), compact_text('契約・停止ガイド'))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.put('pyproject.toml', '[project]\nversion="1.3.0"\n')
        self.put('docs/customer-guide.md', '# Guide\n\n**Nymph Toolkit / 対象 v1.3.0（開発候補） / 公開版 v1.2.0 / 2026-11-23**\n')
        self.put('docs/contracts-v1.json', '{}\n')
        self.put('docs/architecture.md', 'Current architecture\n')
        self.put('docs/adr/0030-test.md', 'Decision\n')
        self.put('src/example.py', 'value = 1\n')
        self.put('examples/demo.py', 'print(1)\n')
        self.record = dict(schema=1, version='1.3.0', status='development', published_version='1.2.0',
                           reviewed_on='2026-11-23', review_note='Reviewed fixture', sources=inputs(self.root))
        self.save()

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def save(self):
        self.put(RECORD, json.dumps(self.record, ensure_ascii=False))

    def test_reviewed_inputs_pass_but_changed_source_is_rejected(self):
        validate(self.root)
        self.put('src/example.py', 'value = 2\n')
        with self.assertRaisesRegex(AssertionError, 'src/example.py'):
            validate(self.root)

    def test_new_or_removed_modules_cannot_escape_inventory(self):
        new = self.put('src/new_module.py', 'new = True\n')
        with self.assertRaisesRegex(AssertionError, 'new_module'):
            validate(self.root)
        new.unlink()
        (self.root / 'src/example.py').unlink()
        with self.assertRaisesRegex(AssertionError, 'example.py'):
            validate(self.root)

    def test_major_docs_and_decisions_trigger_review(self):
        with self.assertRaisesRegex(AssertionError, 'validation/product'):
            self.put('docs/validation/product.md', 'Technical acceptance\n')
            validate(self.root)
        self.put('docs/adr/0030-test.md', 'New decision\n')
        with self.assertRaisesRegex(AssertionError, '0030-test.md'):
            validate(self.root)

    def test_voice_bridge_model_manifest_and_lock_require_review_but_installed_dependencies_do_not(self):
        for name in ('bridge.mjs', 'model-files.json', 'node/package.json', 'node/pnpm-lock.yaml'):
            path = self.put('src/voice/' + name, 'source')
            with self.subTest(name=name), self.assertRaisesRegex(AssertionError, name):
                validate(self.root)
            path.unlink()
        self.put('src/voice/node/node_modules/dependency/package.json', 'external dependency')
        validate(self.root)

    def test_old_target_or_release_state_is_rejected(self):
        self.record['version'] = '1.2.0'; self.save()
        with self.assertRaisesRegex(AssertionError, 'target version'):
            validate(self.root)
        self.record['version'] = '1.3.0'; self.record['status'] = 'released'; self.save()
        with self.assertRaises(AssertionError):
            validate(self.root)

    def test_hash_refresh_does_not_hide_stale_cover(self):
        self.put('docs/customer-guide.md', '# Guide\nOld v0.9 guide\n')
        self.record['sources'] = inputs(self.root); self.save()
        with self.assertRaisesRegex(AssertionError, 'cover metadata'):
            validate(self.root)

    def test_changed_artifacts_or_sources_are_rejected_before_pdf_parsing(self):
        out = self.root / 'output'; out.mkdir()
        stem = 'NTK-v1.3.0-Customer-Guide-ja'
        generator = ('build.mjs', 'print.css', 'package.json', 'pnpm-lock.yaml')
        for name in generator:
            self.put('tools/customer-docs/' + name, 'fixture')
        self.record['sources'] = inputs(self.root)
        self.save()
        manifest = dict(source_sha256=digest(self.root / 'docs/customer-guide.md'), review_sha256=digest(self.root / RECORD),
                        version='1.3.0', status='development', reference='a'*40, working_tree_dirty=False,
                        generator_inputs={'tools/customer-docs/'+name: digest(self.root/'tools/customer-docs'/name) for name in generator})
        for ext in ('.md', '.pdf', '.html'):
            (out / (stem + ext)).write_bytes(b'original')
        manifest['files'] = {stem+ext: digest(out/(stem+ext)) for ext in ('.md', '.pdf', '.html')}
        target = out / (stem + '.json')
        target.write_text(json.dumps(manifest))
        with patch('tools.check_customer_docs.subprocess.check_output', return_value='b'*40):
            with self.assertRaisesRegex(AssertionError, 'checked-out commit'):
                artifacts(out, self.root, require_clean=True)
        (out / (stem + '.pdf')).write_bytes(b'modified')
        with self.assertRaisesRegex(AssertionError, 'Artifact missing or modified'):
            artifacts(out, self.root)
        manifest['source_sha256'] = '0'*64
        target.write_text(json.dumps(manifest))
        with self.assertRaises(AssertionError):
            artifacts(out, self.root)

    def test_hash_only_refresh_requires_new_reason(self):
        previous = dict(self.record, sources={})
        with self.assertRaisesRegex(AssertionError, "impact"):
            check_review(self.record, previous)
        check_review(dict(self.record, review_note="Only test fixtures changed"), previous)
        check_review(self.record, self.record)

    def test_guide_and_generator_changes_require_review(self):
        for path in ("docs/customer-guide.md", "tools/customer-docs/print.css"):
            original = (self.root / path).read_text(encoding="utf8") if (self.root / path).exists() else ""
            self.put(path, original + "changed")
            with self.assertRaisesRegex(AssertionError, path):
                validate(self.root)
            self.put(path, original)

    def test_effective_inputs_ignore_only_cover_date_and_review_evidence(self):
        for path in (WORKFLOW, ACTION, "tools/customer_preview.py", "tools/check_customer_docs.py",
                     "tools/customer-docs/print.css"):
            self.put(path, "original")

        def reviewed():
            self.record["sources"] = inputs(self.root)
            self.save()
            return fingerprint(self.root)

        path = "docs/customer-guide.md"
        guide = (self.root / path).read_text(encoding="utf8") + "2026-11-23\n```mermaid\ngraph LR\nA-->B\n```\n"
        self.put(path, guide)
        before = reviewed()
        guide = guide.replace("2026-11-23", "2026-11-24", 1)
        self.put(path, guide)
        self.record.update(reviewed_on="2026-11-24", review_note="Documentation only")
        self.put("docs/architecture.md", "clarified internals")
        self.assertEqual(before, reviewed())
        for changed in (guide.replace("A-->B", "B-->A"), guide.replace("2026-11-23", "2026-11-24")):
            self.put(path, changed)
            self.assertNotEqual(before, reviewed())
        self.put(path, guide)
        self.put("tools/customer-docs/print.css", "changed")
        self.assertNotEqual(before, reviewed())
        self.put("tools/customer-docs/print.css", "original")
        self.record.update(published_version="1.3.0", status="released")
        self.put(path, guide.replace("開発候補", "公開済み").replace("1.2.0", "1.3.0"))
        self.assertNotEqual(before, reviewed())

    def test_release_requires_fresh_clean_same_sha_non_preview(self):
        now = datetime.now(timezone.utc)
        target = "a" * 40
        manifest = dict(reference=target, purpose="release", working_tree_dirty=False, generated_at=now.isoformat())
        check_release(manifest, target, now)
        for change in (dict(reference="b" * 40), dict(purpose="preview"), dict(working_tree_dirty=True),
                       dict(generated_at=(now - timedelta(days=90)).isoformat())):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_release(dict(manifest, **change), target, now)


class DedicatedWorkflowTests(unittest.TestCase):
    def test_non_due_run_stops_before_review_or_fingerprint(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "out"
            env = dict(GITHUB_EVENT_NAME="schedule", GITHUB_REF="refs/heads/main",
                       GITHUB_RUN_ID="7", GITHUB_OUTPUT=str(output))
            with (patch.dict(os.environ, env), patch.object(sys, "argv", ["preview"]),
                  patch("tools.customer_preview.api", return_value={"created_at": "2026-12-16T00:00:00Z"}),
                  patch("tools.customer_preview.quality_checks") as review,
                  patch("tools.customer_preview.fingerprint") as key):
                main()
            review.assert_not_called()
            key.assert_not_called()
            self.assertEqual(output.read_text(), "build=false\n")

    def test_gate_compares_the_two_most_recent_reviews(self):
        before = {"sources": {"feature": "old"}, "review_note": "same"}
        after = dict(before, sources={"feature": "new"})
        with (patch("tools.customer_preview.subprocess.run"),
              patch("tools.customer_preview.check_markdown"),
              patch("tools.customer_preview.validate", return_value=after),
              patch("tools.customer_preview.subprocess.check_output",
                    side_effect=["latest\nprevious\n", json.dumps(before)]) as git):
            with self.assertRaisesRegex(AssertionError, "impact"):
                quality_checks()
            self.assertIn("previous:" + RECORD, git.call_args.args[0])


class ScheduledPreviewTests(unittest.TestCase):
    def test_jst_across_year_month_and_leap_day(self):
        self.assertTrue(due("2026-12-14T15:00:00Z"))
        self.assertFalse(due("2026-12-14T14:59:59Z"))
        for start in ("2026-12-27", "2027-02-25", "2028-02-25"):
            first = datetime.fromisoformat(start + "T21:17:00Z")
            days = [i for i in range(12) if due((first + timedelta(days=i)).isoformat())]
            self.assertEqual(len(days), 4)
            self.assertEqual([b - a for a, b in zip(days, days[1:])], [3, 3, 3])

    def setUp(self):
        self.run = dict(workflow_id=5, run_number=4, created_at="2026-12-24T00:00:00Z")
        self.prior = dict(id=9, run_number=1, created_at="2026-12-15T00:00:00Z", run_attempt=2,
                          conclusion="success", head_sha="a" * 40)
        self.artifact = dict(name=f"customer-preview-{'a' * 40}-key-2", size_in_bytes=1000, expired=False)
        self.data = {
            "workflows/5/runs?branch=main&event=schedule&per_page=100": {"workflow_runs": [self.prior]},
            "runs/9/attempts/2/jobs": {"jobs": [{"name": "Render customer documents", "conclusion": "success"}]},
            "runs/9/artifacts": {"artifacts": [self.artifact]},
        }

    def test_first_run_non_due_and_effective_change(self):
        self.assertFalse(should_build(self.run, "key", self.data.__getitem__))
        self.assertTrue(should_build(self.run, "different", self.data.__getitem__))
        self.data["workflows/5/runs?branch=main&event=schedule&per_page=100"]["workflow_runs"].clear()
        self.assertTrue(should_build(self.run, "key", self.data.__getitem__))
        self.run.update(created_at="2026-12-25T00:00:00Z")
        self.assertFalse(should_build(self.run, "key", lambda _: self.fail("off-day API call")))

    def test_skip_does_not_advance_baseline_but_failure_forces_retry(self):
        recent = dict(self.prior, id=10, run_number=3, created_at="2026-12-21T00:00:00Z")
        self.data["workflows/5/runs?branch=main&event=schedule&per_page=100"]["workflow_runs"].append(recent)
        self.data["runs/10/attempts/2/jobs"] = {
            "jobs": [{"name": "Render customer documents", "conclusion": "skipped"}]}
        self.assertFalse(should_build(self.run, "key", self.data.__getitem__))
        for conclusion in ("failure", "cancelled", None):
            recent.update(conclusion=conclusion)
            self.assertTrue(should_build(self.run, "key", self.data.__getitem__))

    def test_missing_expired_empty_or_previous_attempt_cannot_suppress_build(self):
        for change in (dict(expired=True), dict(size_in_bytes=0), dict(name=self.artifact["name"][:-1] + "1")):
            self.data["runs/9/artifacts"]["artifacts"] = [dict(self.artifact, **change)]
            self.assertTrue(should_build(self.run, "key", self.data.__getitem__))
        self.data["runs/9/artifacts"]["artifacts"] = []
        self.assertTrue(should_build(self.run, "key", self.data.__getitem__))
