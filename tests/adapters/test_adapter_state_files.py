from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.adapter_packages._state_files import encode_state, read_state, write_state
from nymph_toolkit.resident._control import _retry_sharing_conflict


class AdapterStateFilesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_import_and_atomic_replacement_use_resident_retry_helper(self):
        path = self.root / "ntk.pending"
        previous = {"generation": "old"}
        current = {"generation": "new"}
        write_state(self.root, path.name, encode_state(previous))

        with patch(
            "nymph_toolkit.adapter_packages._state_files._retry_sharing_conflict",
            wraps=_retry_sharing_conflict,
        ) as retry:
            write_state(self.root, path.name, encode_state(current))

        retry.assert_called_once()
        self.assertEqual(retry.call_args.args[1], path)
        self.assertEqual(read_state(path), current)
        self.assertEqual(list(self.root.glob(".ntk.pending-*")), [])

    def test_failed_atomic_replacement_preserves_previous_file_and_cleans_temp(self):
        path = self.root / "ntk.lock"
        previous = encode_state({"generation": "old"})
        write_state(self.root, path.name, previous)

        with patch(
            "nymph_toolkit.adapter_packages._state_files._retry_sharing_conflict",
            side_effect=PermissionError("sharing violation"),
        ):
            with self.assertRaises(PermissionError):
                write_state(self.root, path.name, encode_state({"generation": "new"}))

        self.assertEqual(path.read_bytes(), previous)
        self.assertEqual(list(self.root.glob(".ntk.lock-*")), [])


if __name__ == "__main__":
    unittest.main()
