"""Cover resident run-journal reads during initialization and after corruption."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.resident._control import Control
from nymph_toolkit.resident._journal import APPLICATION_ID, RunJournal


class ResidentJournalTests(unittest.TestCase):
    def test_latest_treats_concurrent_first_schema_transaction_as_no_prior_run(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "runs.db"
            writer = sqlite3.connect(path, isolation_level=None)
            try:
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("""
                    CREATE TABLE runs (
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL UNIQUE,
                        pid INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        started_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        finished_at TEXT
                    )
                """)
                writer.execute(f"PRAGMA application_id={APPLICATION_ID}")
                writer.execute("PRAGMA user_version=1")

                # SQLite readers cannot see the uncommitted initial schema.
                self.assertIsNone(RunJournal(path).latest())
                control = Control(Path(directory))
                with patch.object(control, "_owned", return_value=True):
                    status = control.status()
                self.assertTrue(status["owned"])
                self.assertIsNone(status["run"])
                self.assertEqual(status["delivery"], "stopped")
                writer.commit()
            finally:
                writer.close()

            self.assertIsNone(RunJournal(path).latest())

    def test_latest_rejects_unknown_schema_instead_of_treating_it_as_empty(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "runs.db"
            with closing(sqlite3.connect(path)) as connection:
                connection.execute("CREATE TABLE unrelated (value TEXT)")

            with self.assertRaisesRegex(sqlite3.DatabaseError, "Unsupported or corrupt"):
                RunJournal(path).latest()

    def test_latest_rejects_non_sqlite_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "runs.db"
            path.write_bytes(b"not a sqlite database")

            with self.assertRaises(sqlite3.DatabaseError):
                RunJournal(path).latest()


if __name__ == "__main__":
    unittest.main()
