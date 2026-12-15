"""Local operator entry point. This file can run directly from an extracted ZIP."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from uuid import uuid4

SCOPES = ("foreground", "presence")
MAX_GRANTS = 16


@dataclass(frozen=True)
class Grant:
    app: str
    scope: str
    path: str
    token: str
    revision: int
    until: float | None


def connect(path):
    if not Path(path).is_absolute():
        raise ValueError("Use an absolute path to the local policy database")
    db = sqlite3.connect(path, timeout=0.25, isolation_level=None)
    try:
        with transaction(db):
            db.execute("CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY CHECK(id=1),"
                       " revision INTEGER NOT NULL, applied INTEGER NOT NULL, owner TEXT)")
            db.execute("INSERT OR IGNORE INTO policy VALUES(1, 0, 0, NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS grants (app TEXT, scope TEXT, path TEXT NOT NULL,"
                       " token TEXT NOT NULL, revision INTEGER NOT NULL, until REAL, PRIMARY KEY(app, scope))")
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def transaction(db):
    # The operator and the final response check share this serialization point.
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


def grants(db, now):
    return {(row[0], row[1]): Grant(*row) for row in db.execute(
        "SELECT app,scope,path,token,revision,until FROM grants "
        "WHERE until IS NULL OR until > ? ORDER BY app,scope", (now,)
    )}


def change(db, app, scope, *, executable=None, seconds=None):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", app) or scope not in SCOPES:
        raise ValueError("Invalid app ID or scope")
    if seconds is not None and (not math.isfinite(seconds) or not 0 < seconds <= 31536000):
        raise ValueError("Grant duration must be positive and at most one year")
    if executable is not None:
        path = Path(executable)
        if not path.is_absolute() or not path.is_file() or path.suffix.lower() != ".exe":
            raise ValueError("Select an existing executable by absolute path")
        normalized = os.path.normcase(str(path.resolve(strict=True)))
    with transaction(db):
        now = time.time()
        db.execute("DELETE FROM grants WHERE until <= ?", (now,))
        db.execute("UPDATE policy SET revision=revision+1 WHERE id=1")
        version, owner = db.execute("SELECT revision,owner FROM policy WHERE id=1").fetchone()
        db.execute("DELETE FROM grants WHERE app=? AND scope=?", (app, scope))
        if executable is not None:
            active = grants(db, now)
            if len(active) >= MAX_GRANTS:
                raise ValueError("Too many grants")
            if any((g.app == app) != (g.path == normalized) for g in active.values()):
                raise ValueError("An app ID must identify exactly one executable")
            db.execute("INSERT INTO grants VALUES(?,?,?,?,?,?)", (
                app, scope, normalized, uuid4().hex, version, None if seconds is None else now + seconds))
        if owner is None:
            db.execute("UPDATE policy SET applied=? WHERE id=1", (version,))
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("status")
    for name in ("grant", "revoke"):
        sub = commands.add_parser(name)
        sub.add_argument("app")
        sub.add_argument("scope", choices=SCOPES)
        if name == "grant":
            sub.add_argument("executable", type=Path)
            sub.add_argument("--seconds", type=int)
            sub.add_argument("--allow-lock-check", required=True, action="store_true",
                             help="Allow internal session lock checks to pause collection")
    args = parser.parse_args()
    with closing(connect(args.policy)) as db:
        if args.action == "status":
            # Keep both SELECTs on one snapshot without reserving the writer slot.
            with db:
                db.execute("BEGIN")
                revision, applied = db.execute("SELECT revision,applied FROM policy").fetchone()
                active = grants(db, time.time())
            print(json.dumps({"revision": revision, "applied": applied, "grants": [
                {"app_id": g.app, "scope": g.scope, "revision": g.revision, "until": g.until}
                for g in active.values()]}))
            return
        revision = change(db, args.app, args.scope, executable=getattr(args, "executable", None),
                          seconds=getattr(args, "seconds", None))
        deadline = time.monotonic() + 2
        while db.execute("SELECT applied FROM policy").fetchone()[0] < revision:
            if time.monotonic() >= deadline:
                print(json.dumps({"revision": revision, "status": "pending"}))
                raise SystemExit(2)
            time.sleep(0.05)
        print(json.dumps({"revision": revision, "status": "applied"}))


if __name__ == "__main__":
    main()
