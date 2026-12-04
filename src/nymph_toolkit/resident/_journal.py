"""Persist verified Runtime outcomes separately from viewer availability."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import sqlite3

APPLICATION_ID = 0x4E544B52
_STATES = ("starting", "running", "stopped", "failed", "unconfirmed")
_UNFINISHED = ("starting", "running")
_BLOCKED = ("failed", "unconfirmed")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ResidentStartBlocked(RuntimeError):
    """A preceding run needs explicit acknowledgment before a new start."""

    def __init__(self, previous):
        self.previous = previous
        super().__init__("The latest resident run must be acknowledged before starting")


def require_start(previous, acknowledge):
    if previous is None:
        if acknowledge is not None:
            raise ResidentStartBlocked(previous)
    elif previous["status"] in _BLOCKED or acknowledge is not None:
        if acknowledge != previous["run_id"] or previous["status"] not in _BLOCKED:
            raise ResidentStartBlocked(previous)
    elif previous["status"] in _UNFINISHED:
        raise ResidentStartBlocked(previous)


class RunJournal:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self.path, timeout=1, isolation_level=None)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            with connection:
                yield connection

    @staticmethod
    def _latest(connection):
        row = connection.execute(
            "SELECT run_id,pid,status,started_at,updated_at,finished_at FROM runs ORDER BY sequence DESC LIMIT 1",
        ).fetchone()
        return None if row is None else dict(row)

    def initialize(self):
        with self._write() as connection:
            identity = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if identity == 0 and version == 0 and not tables:
                connection.execute("""
                    CREATE TABLE runs (
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL UNIQUE,
                        pid INTEGER NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('starting','running','stopped','failed','unconfirmed')),
                        started_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        finished_at TEXT
                    )
                """)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                return
            if (identity != APPLICATION_ID or version != 1 or tables != {"runs", "sqlite_sequence"}
                    or connection.execute("PRAGMA quick_check").fetchone()[0] != "ok"):
                raise sqlite3.DatabaseError("Unsupported or corrupt resident run journal")
            previous = self._latest(connection)
            if previous is not None:
                if previous["status"] not in _STATES:
                    raise sqlite3.DatabaseError("Invalid resident run state")
                if previous["status"] in _UNFINISHED:
                    connection.execute(
                        "UPDATE runs SET status='unconfirmed',updated_at=? WHERE run_id=?",
                        (_now(), previous["run_id"]),
                    )

    def latest(self):
        if not self.path.exists():
            return None
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=1)) as connection:
            connection.row_factory = sqlite3.Row
            # Read the header, schema and row from one SQLite snapshot. Initial
            # DDL may commit between statements while the first owner starts.
            connection.execute("BEGIN")
            identity = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'",
            )}
            if identity == 0 and version == 0 and not tables:
                # A concurrent first start can expose the newly created SQLite file
                # before its schema transaction commits. Treat only that exact,
                # uninitialized state as having no previous run.
                return None
            if identity != APPLICATION_ID or version != 1 or tables != {"runs", "sqlite_sequence"}:
                raise sqlite3.DatabaseError("Unsupported or corrupt resident run journal")
            return self._latest(connection)

    def begin(self, run_id, pid, acknowledge):
        with self._write() as connection:
            require_start(self._latest(connection), acknowledge)
            instant = _now()
            connection.execute(
                "INSERT INTO runs(run_id,pid,status,started_at,updated_at) VALUES (?,?,'starting',?,?)",
                (run_id, pid, instant, instant),
            )

    def change(self, run_id, status):
        if status not in ("running", "stopped", "failed"):
            raise ValueError("Invalid resident lifecycle transition")
        with self._write() as connection:
            instant = _now()
            if status == "running":
                changed = connection.execute(
                    "UPDATE runs SET status=?,updated_at=? WHERE run_id=? AND status='starting'",
                    (status, instant, run_id),
                )
            else:
                changed = connection.execute(
                    "UPDATE runs SET status=?,updated_at=?,finished_at=? "
                    "WHERE run_id=? AND status IN ('starting','running')",
                    (status, instant, instant, run_id),
                )
            if changed.rowcount != 1:
                raise sqlite3.DatabaseError("Resident run record is unavailable for this transition")
