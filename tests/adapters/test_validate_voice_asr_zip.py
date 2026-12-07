"""Safe extraction for the standalone Voice ASR validation path."""

# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from tools.build_adapter_zip import build_adapter
from tools.validate_voice_asr import _extract_voice_zip

ROOT = Path(__file__).resolve().parents[2]
VOICE_PACKAGE = Path(os.environ.get("NTK_TEST_DISCORD_VOICE_PACKAGE", ROOT / "packages" / "discord-voice"))


class VoiceAsrZipExtractionTests(unittest.TestCase):
    def test_official_zip_metadata_and_source_are_accepted(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = build_adapter(VOICE_PACKAGE, root / "archives")
            extracted = root / "extracted"
            extracted.mkdir()
            _extract_voice_zip(archive, extracted)
            self.assertTrue((extracted / "adapter.toml").is_file())
            self.assertTrue((extracted / "README.md").is_file())
            self.assertTrue((extracted / "LICENSE").is_file())
            self.assertTrue((extracted / "src/nymph_toolkit_discord_voice/bridge.mjs").is_file())

    def test_unexpected_paths_members_and_case_collisions_are_rejected_before_extract(self):
        for members in (
            [("README.txt", b"not allowed")],
            [("src/unrelated.py", b"not part of Voice")],
            [("src/../outside.py", b"escape")],
            [("src\\..\\outside.py", b"escape")],
            [("src/C:outside.py", b"not portable")],
            [("src/Voice.py", b"one"), ("src/voice.py", b"two")],
            [("src/nymph_toolkit_discord_voice/bridge.mjs", b"missing package")],
        ):
            with self.subTest(members=[name for name, _ in members]), TemporaryDirectory() as directory:
                root = Path(directory)
                archive = root / "malformed.zip"
                with ZipFile(archive, "w") as zipped:
                    for name, payload in members:
                        zipped.writestr(name, payload)
                extracted = root / "extracted"
                extracted.mkdir()
                with self.assertRaises(ValueError):
                    _extract_voice_zip(archive, extracted)
                self.assertEqual(list(extracted.iterdir()), [])
                self.assertFalse((root / "outside.py").exists())

    def test_symlink_member_is_rejected_before_extract(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "symlink.zip"
            link = ZipInfo("src/link.py")
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            with ZipFile(archive, "w") as zipped:
                zipped.writestr(link, "../../outside.py")
            extracted = root / "extracted"
            extracted.mkdir()
            with self.assertRaises(ValueError):
                _extract_voice_zip(archive, extracted)
            self.assertEqual(list(extracted.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
