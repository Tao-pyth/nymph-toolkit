"""Discord Voice ZIP reproducibility and payload-exclusion regressions."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools.build_adapter_zip import build_adapter


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(os.environ.get("NTK_TEST_DISCORD_VOICE_PACKAGE", ROOT / "packages" / "discord-voice"))


class VoiceAdapterZipBuilderTests(unittest.TestCase):
    def test_voice_zip_is_reproducible_and_excludes_runtime_data(self):
        self.assertTrue(PACKAGE.is_dir(), "the standalone Discord Voice package is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "discord-voice"
            shutil.copytree(PACKAGE, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules"))
            module = source / "src" / "nymph_toolkit_discord_voice"

            poison = {
                "node/node_modules/@discordjs/voice/index.js": b"installed node dependency",
                "node/node_modules/.pnpm/nested.js": b"nested dependency",
                "models/vosk-model-small-ja-0.22/am/final.mdl": b"downloaded acoustic model",
                "cache/model-cache.bin": b"cache",
                "recordings/sample.wav": b"synthetic test audio",
                "consent/consent.json": b"participant consent",
                "credentials.json": b"private token",
                "voice-config.json": b"guild and channel settings",
                "model.zip": b"downloaded model archive",
            }
            for relative, payload in poison.items():
                path = module / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(payload)

            first = build_adapter(source, root / "first")
            second = build_adapter(source, root / "second")
            self.assertEqual(first.read_bytes(), second.read_bytes())

            with ZipFile(first) as archive:
                names = archive.namelist()
                self.assertEqual(names, sorted(names))
                self.assertIn("adapter.toml", names)
                self.assertIn("README.md", names)
                self.assertIn("LICENSE", names)
                self.assertIn("src/nymph_toolkit_discord_voice/__init__.py", names)
                self.assertIn("src/nymph_toolkit_discord_voice/model-files.json", names)
                self.assertIn("src/nymph_toolkit_discord_voice/prepare_model.py", names)
                self.assertIn("src/nymph_toolkit_discord_voice/node/package.json", names)
                self.assertIn("src/nymph_toolkit_discord_voice/node/pnpm-lock.yaml", names)
                lowered = tuple(name.casefold() for name in names)
                for fragment in ("node_modules/", "/models/", "/cache/", "/recordings/", "/consent/"):
                    self.assertFalse(any(fragment in name for name in lowered), fragment)
                for name in names:
                    self.assertNotIn("credentials.json", name.casefold())
                    self.assertNotIn("voice-config.json", name.casefold())
                    self.assertFalse(name.casefold().endswith((".wav", ".pcm", ".ogg", ".mp3", ".opus", ".mdl")))
                for relative in poison:
                    expected = f"src/nymph_toolkit_discord_voice/{relative}"
                    self.assertNotIn(expected, names)

    def test_voice_zip_fails_closed_on_unreviewed_source_files(self):
        self.assertTrue(PACKAGE.is_dir(), "the standalone Discord Voice package is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "discord-voice"
            shutil.copytree(PACKAGE, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules"))
            private = source / "src" / "nymph_toolkit_discord_voice" / "transcript.txt"
            private.write_text("synthetic transcript", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unreviewed Discord Voice ZIP source file"):
                build_adapter(source, root / "out")

    def test_voice_zip_fails_closed_when_required_source_file_is_missing(self):
        self.assertTrue(PACKAGE.is_dir(), "the standalone Discord Voice package is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "discord-voice"
            shutil.copytree(PACKAGE, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules"))
            required = source / "src" / "nymph_toolkit_discord_voice" / "_session.py"
            required.unlink()
            with self.assertRaisesRegex(ValueError, "Missing required Discord Voice ZIP source files:.*_session.py"):
                build_adapter(source, root / "out")

    def test_voice_zip_rejects_linked_package_source(self):
        self.assertTrue(PACKAGE.is_dir(), "the standalone Discord Voice package is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "discord-voice"
            shutil.copytree(PACKAGE, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules"))
            target = root / "private-module.py"
            target.write_text("private material", encoding="utf-8")
            module = source / "src" / "nymph_toolkit_discord_voice" / "__init__.py"
            module.unlink()
            try:
                module.symlink_to(target)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"file symlinks are unavailable: {exc}")
            with self.assertRaisesRegex(ValueError, "must not contain links"):
                build_adapter(source, root / "out")

    def test_voice_zip_rejects_linked_source_even_when_windows_cannot_create_symlinks(self):
        self.assertTrue(PACKAGE.is_dir(), "the standalone Discord Voice package is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "discord-voice"
            shutil.copytree(PACKAGE, source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules"))
            linked = source / "src" / "nymph_toolkit_discord_voice" / "__init__.py"
            with patch("tools.build_adapter_zip._is_link", side_effect=lambda path: path == linked):
                with self.assertRaisesRegex(ValueError, "must not contain links"):
                    build_adapter(source, root / "out")


if __name__ == "__main__":
    unittest.main()
