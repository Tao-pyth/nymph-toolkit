"""The adapter state writer uses the resident sharing-conflict retry helper."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nymph_toolkit.adapter_packages._state_files import encode_state, read_state, write_state


class AdapterStateFilesTests(unittest.TestCase):
    def test_state_import_and_atomic_write(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first = {"schema_version": 1, "marker": "first"}
            second = {"schema_version": 1, "marker": "second"}

            write_state(root, "ntk.pending", encode_state(first))
            self.assertEqual(read_state(root / "ntk.pending"), first)

            write_state(root, "ntk.pending", encode_state(second))
            self.assertEqual(read_state(root / "ntk.pending"), second)
            self.assertEqual(list(root.glob(".ntk.pending-*")), [])


if __name__ == "__main__":
    unittest.main()
