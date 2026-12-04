"""Atomic decisions on Japanese annotation proposals and their provenance."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sqlite3

from nymph_toolkit.contracts import OperationFailure
from ._japanese import JapaneseStore
from ._model import dump, identifier

MAX_CANDIDATES = 512
_REASONS = ("unknown_word", "ambiguous", "teacher_correction")
_STATES = {"pending", "approved", "rejected"}
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS teacher_reviews_v1 ("
    "candidate_id TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL, "
    "status TEXT NOT NULL, learning TEXT)"
)


def candidate_identifier(value):
    identifier(value)
    if "\x00" in value:
        raise ValueError("candidate_id cannot contain NUL")
    return value


def validate_proposal(candidate_id, reason, expected_revision):
    candidate_identifier(candidate_id)
    if type(reason) is not str or reason not in _REASONS:
        raise ValueError("Invalid review reason")
    if expected_revision is not None and (
        type(expected_revision) is not int or not 0 <= expected_revision <= 2**63 - 2
    ):
        raise ValueError("expected_revision requires null or an integer in 0..2^63-2")


def _command(candidate_id):
    return "ntk-review:" + hashlib.sha256(candidate_id.encode("utf-8")).hexdigest()


class ReviewStore(JapaneseStore):
    def open(self):
        super().open()
        try:
            with self._write():
                self.connection.execute(_SCHEMA)
                columns = self.connection.execute("PRAGMA table_info(teacher_reviews_v1)").fetchall()
                if [(col[1], col[2], col[3], col[5]) for col in columns] != [
                    ("candidate_id", "TEXT", 1, 1), ("payload", "TEXT", 1, 0),
                    ("status", "TEXT", 1, 0), ("learning", "TEXT", 0, 0),
                ]:
                    raise sqlite3.DatabaseError("Unsupported Japanese review schema")
                rows = self.connection.execute("SELECT * FROM teacher_reviews_v1 LIMIT ?", (MAX_CANDIDATES + 1,))
                self._validate_rows(rows)
        except BaseException:
            self.close()
            raise

    def _validate_rows(self, rows):
        for count, row in enumerate(rows, 1):
            if count > MAX_CANDIDATES:
                raise sqlite3.DatabaseError("Japanese review data exceeds supported capacity")
            self._decode(row)

    def _decode(self, row):
        candidate_id, encoded, status, learning = row
        try:
            proposal = json.loads(encoded)
            if type(proposal) is not dict or set(proposal) != {"sample", "text", "source", "reason", "expected_revision"}:
                raise ValueError("Missing Japanese review fields")
            validate_proposal(candidate_id, proposal["reason"], proposal["expected_revision"])
            sample = proposal["sample"]
            self._validate_sample(sample)
            source, text = proposal["source"], proposal["text"]
            if (type(source) is not str or not source.strip() or type(text) is not str
                    or "".join(text.split()) != "".join(sample["tokens"])):
                raise ValueError("Invalid Japanese review provenance")
            if status not in _STATES or (status == "approved") != (learning is not None):
                raise ValueError("Invalid Japanese review status")
            receipt = None if learning is None else json.loads(learning)
            if status == "approved":
                self._validate_receipt(candidate_id, proposal, receipt)
        except (TypeError, ValueError, KeyError) as error:
            raise sqlite3.DatabaseError("Invalid Japanese review record") from error
        return proposal, status, receipt

    def _validate_receipt(self, candidate_id, proposal, receipt):
        sample = proposal["sample"]
        revision = proposal["expected_revision"]
        if type(receipt) is not dict or receipt.get("record_id") != sample["record_id"]:
            raise ValueError("Invalid Japanese review receipt")
        if revision is None:
            if (set(receipt) != {"record_id", "sequence", "fingerprint"}
                    or type(receipt["sequence"]) is not int or receipt["sequence"] < 1
                    or receipt["fingerprint"] != sample["fingerprint"]):
                raise ValueError("Invalid Japanese teaching receipt")
            row = self.connection.execute("SELECT * FROM samples WHERE record_id=?", (sample["record_id"],)).fetchone()
            if row is None:
                raise ValueError("Approved teaching has no stored lesson")
            sequence, current = self._row(row)
            # A later correction may legitimately change today's annotation.
            # The earliest before-image still identifies the original teaching.
            first = self.connection.execute(
                "SELECT before_payload FROM corrections WHERE record_id=? ORDER BY rowid LIMIT 1",
                (sample["record_id"],),
            ).fetchone()
            original = json.loads(first[0]) if first else current
            if sequence != receipt["sequence"] or original != sample:
                raise ValueError("Approved teaching disagrees with its stored lesson")
        elif (set(receipt) != {"record_id", "command_id", "revision", "status"}
                or receipt["command_id"] != _command(candidate_id)
                or receipt["status"] not in ("applied", "no_change")
                or type(receipt["revision"]) is not int
                or receipt["revision"] != revision + int(receipt["status"] == "applied")):
            raise ValueError("Invalid Japanese correction receipt")
        else:
            row = self.connection.execute(
                "SELECT record_id, expected_revision, after_payload, result FROM corrections WHERE command_id=?",
                (receipt["command_id"],),
            ).fetchone()
            if (row is None or row[:2] != (sample["record_id"], revision)
                    or json.loads(row[2]) != sample or json.loads(row[3]) != receipt):
                raise ValueError("Approved correction disagrees with its stored command")

    def _load(self, candidate_id):
        row = self.connection.execute(
            "SELECT * FROM teacher_reviews_v1 WHERE candidate_id=?", (candidate_id,),
        ).fetchone()
        return None if row is None else self._decode(row)

    @staticmethod
    def _result(candidate_id, proposal, status, receipt):
        sample = proposal["sample"]
        return {
            "candidate_id": candidate_id, "record_id": sample["record_id"], "text": proposal["text"],
            "source": proposal["source"], "source_kind": sample["source_kind"],
            "fingerprint": sample["fingerprint"], "reason": proposal["reason"],
            "annotation": [list(pair) for pair in zip(sample["tokens"], sample["base_forms"], strict=True)],
            "expected_revision": proposal["expected_revision"], "status": status, "learning": receipt,
        }

    def _get_candidate(self, candidate_id):
        entry = self._load(candidate_id)
        if entry is None:
            return OperationFailure("review.not_found", "The candidate is not registered")
        return self._result(candidate_id, *entry)

    def _propose(self, sample, candidate_id, reason, expected_revision, source, text):
        proposal = {
            "sample": sample, "reason": reason, "expected_revision": expected_revision,
            "source": source, "text": text,
        }
        with self._write():
            existing = self._load(candidate_id)
            if existing is not None:
                if existing[0] != proposal:
                    return OperationFailure("review.conflict", "The candidate ID has different content")
                return self._result(candidate_id, *existing)
            if self.connection.execute("SELECT count(*) FROM teacher_reviews_v1").fetchone()[0] >= MAX_CANDIDATES:
                return OperationFailure("review.full", "Japanese review storage is full")
            self.connection.execute(
                "INSERT INTO teacher_reviews_v1 VALUES (?, ?, 'pending', NULL)", (candidate_id, dump(proposal)),
            )
            return self._result(candidate_id, proposal, "pending", None)

    def _approve(self, candidate_id, proposal):
        sample, revision = proposal["sample"], proposal["expected_revision"]
        if revision is None:
            if self.connection.execute(
                "SELECT 1 FROM samples WHERE record_id=?", (sample["record_id"],),
            ).fetchone() is not None:
                return OperationFailure("review.revision_conflict", "The original already has an annotation")
            return self._learn_in_transaction(sample)
        command = _command(candidate_id)
        if self.connection.execute("SELECT 1 FROM corrections WHERE command_id=?", (command,)).fetchone() is not None:
            return OperationFailure("review.conflict", "The review command ID collides with an existing correction")
        return self._correct_in_transaction(sample, command, revision)

    def _decide(self, candidate_id, decision):
        next_status = "approved" if decision == "approve" else "rejected"
        with self._write():
            entry = self._load(candidate_id)
            if entry is None:
                return OperationFailure("review.not_found", "The candidate is not registered")
            proposal, status, receipt = entry
            if status == next_status:
                return self._result(candidate_id, *entry)
            if status != "pending":
                return OperationFailure("review.conflict", "The candidate already has a different decision")
            if next_status == "approved":
                receipt = self._approve(candidate_id, proposal)
                if isinstance(receipt, OperationFailure):
                    return receipt
            self.connection.execute(
                "UPDATE teacher_reviews_v1 SET status=?, learning=? WHERE candidate_id=?",
                (next_status, None if receipt is None else dump(receipt), candidate_id),
            )
            return self._result(candidate_id, proposal, next_status, receipt)
