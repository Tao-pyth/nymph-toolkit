"""Run the Japanese Teacher Input example or a UTF-8 JSON-lines teaching console."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from nymph_toolkit.contracts.event_observation import EVENT_OBSERVATION_KEY, TEACHER_EVENT_ALIGNMENT_KEY
from nymph_toolkit.contracts.japanese_review import TEACHER_REVIEW_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_KEY
from nymph_toolkit.contracts.text_dialogue import TEXT_DIALOGUE_KEY
from nymph_toolkit.core import Runtime

if __package__:
    from .interaction_setup import group_at
    from .text_interaction_demo import ConsoleHost, decode_json_command, json_default
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from interaction_setup import group_at
    from text_interaction_demo import ConsoleHost, decode_json_command, json_default

SCHEMAS = {
    "teach": (1, {"annotation"}, {"annotation"}),
    "correct": (
        1, {"annotation", "command_id", "expected_revision"},
        {"annotation", "command_id", "expected_revision"},
    ),
    "get_annotation": (1, set(), set()),
    "segment": (1, set(), {"limit"}),
    "inspect_form": (2, set(), {"after", "limit"}),
}


async def run_demo(root):
    """Teach and correct a synthetic record in a fresh writable directory.

    Return after verifying the reading and its source. A failed call or a receipt
    mismatch raises an exception. The caller owns the directory.
    """
    group = group_at(root, enable_teacher=True, enable_text=False)
    runtime = Runtime(group)
    try:
        await runtime.start()
        client = group.client("requester")
        await client.bind(MEMORY_KEY, "memory", timeout=5)
        await client.bind(TEACHER_INPUT_KEY, "teacher", timeout=5)
        record = {
            "record_id": "dog-ran", "kind": "knowledge", "content": "犬が走った",
            "source_kind": "imagined", "source": "example:teacher-input",
            "occurred_at": "2026-12-03T00:00:00Z",
        }
        # Keep the source in Memory first. The teacher contract accepts its ID
        # and annotation, which lets a custom input UI reuse the same evidence.
        saved = await client.invoke(MEMORY_KEY, "put", record, timeout=5)
        assert isinstance(saved, dict), repr(saved)
        teacher = await client.prepare(TEACHER_INPUT_KEY, timeout=5)
        try:
            taught = await teacher.acall(
                "teach", "dog-ran", annotation=[["犬が", "犬が"], ["走った", "走る"]], timeout=10,
            )
            assert isinstance(taught, dict), repr(taught)
            revised = await teacher.acall(
                "correct", "dog-ran", command_id="fix-lesson", expected_revision=0,
                annotation=[["犬", "犬"], ["が", "が"], ["走った", "走る"]], timeout=10,
            )
            assert isinstance(revised, dict) and revised["revision"] == 1, repr(revised)
            reading = await teacher.acall("segment", "猫が走った", limit=1, timeout=5)
            assert isinstance(reading, dict), repr(reading)
            tokens = reading["candidates"][0]["tokens"]
            assert [(t["surface"], t["base_form"]) for t in tokens] == [
                ("猫", None), ("が", "が"), ("走った", "走る"),
            ], tokens
            evidence = await teacher.acall("inspect_form", "走った", "走る", timeout=5)
            assert isinstance(evidence, dict) and evidence["support"] == 1, repr(evidence)
            assert evidence["evidence"][0]["fingerprint"] == taught["fingerprint"]
        finally:
            await teacher.close()
    finally:
        await runtime.stop()
    assert all(group.process(name).cleanup_confirmed for name in group.modules)
    print("PASS: Teacher Input lesson, correction, segmentation and evidence")


async def _teach_clause(client):
    record = {
        "record_id": "text-001", "kind": "knowledge", "content": "犬が魚を食べた",
        "source_kind": "imagined", "source": "example:sentence", "occurred_at": "2026-12-03T00:00:00Z",
    }
    saved = await client.invoke(MEMORY_KEY, "put", record, timeout=5)
    assert isinstance(saved, dict), repr(saved)
    taught = await client.invoke(
        TEACHER_INPUT_KEY, "teach", "text-001",
        annotation=[["犬", "犬"], ["が", "が"], ["魚", "魚"], ["を", "を"], ["食べた", "食べる"]], timeout=10,
    )
    assert isinstance(taught, dict), repr(taught)
    return record


async def run_review_demo(root):
    """Propose a reading for a synthetic record, approve it and verify its receipt.

    Supply a fresh writable directory for the example stores. Startup or
    transport errors and unexpected decisions propagate after Runtime cleanup.
    """
    group = group_at(root, enable_review=True)
    runtime = Runtime(group)
    try:
        await runtime.start()
        client = group.client("requester")
        for key, provider in ((MEMORY_KEY, "memory"), (TEACHER_INPUT_KEY, "teacher"), (TEACHER_REVIEW_KEY, "review")):
            await client.bind(key, provider, timeout=5)
        record = {"record_id": "paper", "kind": "knowledge", "content": "猫が紙をきる",
                  "source_kind": "imagined", "source": "example:teacher-review", "occurred_at": "2026-12-03T00:00:00Z"}
        saved = await client.invoke(MEMORY_KEY, "put", record, timeout=5)
        assert isinstance(saved, dict), repr(saved)
        annotation = [["猫", "猫"], ["が", "が"], ["紙", "紙"], ["を", "を"], ["きる", "切る"]]
        proposed = await client.invoke(TEACHER_REVIEW_KEY, "propose", "paper-reading", "paper",
                                       reason="ambiguous", annotation=annotation, expected_revision=None, timeout=10)
        assert isinstance(proposed, dict) and proposed["status"] == "pending", repr(proposed)
        prior = await client.invoke(TEACHER_INPUT_KEY, "get_annotation", "paper", timeout=5)
        assert getattr(prior, "code", None) == "cognition.not_found", repr(prior)
        # A custom UI presents the proposal before taking the teacher's vote.
        # Confirm by reading the original ID, including after an uncertain reply.
        approved = await client.invoke(TEACHER_REVIEW_KEY, "decide", "paper-reading", decision="approve", timeout=10)
        confirmed = await client.invoke(TEACHER_REVIEW_KEY, "get_candidate", "paper-reading", timeout=5)
        assert isinstance(approved, dict) and approved["status"] == "approved" and confirmed == approved, repr(approved)
        lesson = await client.invoke(TEACHER_INPUT_KEY, "get_annotation", "paper", timeout=5)
        assert lesson["annotation"] == annotation and lesson["fingerprint"] == confirmed["learning"]["fingerprint"]
    finally:
        await runtime.stop()
    print("PASS: Teacher approval applies the proposed annotation and preserves its receipt")


async def run_dialogue_demo(root):
    """Teach a synthetic clause and check a two-turn reply through the public adapter.

    Use a fresh writable directory. Return after the receipt identifies the
    source turn and Runtime has stopped. Startup and operation failures or
    unexpected receipts surface to the caller.
    """
    predicate = {"surface": "食べた", "base_form": "食べる", "tense": "past", "negated": False}
    group = group_at(root, dialogue_predicates=[predicate])
    runtime = Runtime(group)
    try:
        await runtime.start()
        client = group.client("requester")
        for key, module in ((MEMORY_KEY, "memory"), (TEACHER_INPUT_KEY, "teacher"), (TEXT_DIALOGUE_KEY, "dialogue")):
            await client.bind(key, module, timeout=5)
        await _teach_clause(client)
        # Dialogue uses only the taught vocabulary. The user's new utterance
        # becomes evidence in this conversation through its explicit turn.
        first = await client.invoke(TEXT_DIALOGUE_KEY, "submit_turn", "example", turn=1, text="魚を犬が食べた", timeout=10)
        assert isinstance(first, dict) and first["status"] == "acknowledged", repr(first)
        reply = await client.invoke(TEXT_DIALOGUE_KEY, "submit_turn", "example", turn=2, text="何をした？", timeout=10)
        assert isinstance(reply, dict) and reply["status"] == "answered", repr(reply)
        assert reply["evidence"] == first["evidence"] and reply["evidence"]["turn"] == 1
    finally:
        await runtime.stop()
    print("PASS: Dialogue answers from the first turn in the same conversation")


async def run_alignment_demo(root):
    """Teach a synthetic clause, save an observation and compare their provenance.

    Use a fresh writable root. Return after checking both records and stopping
    the Runtime. Startup, transport and unexpected operation results propagate.
    """
    predicate = {"surface": "食べた", "base_form": "食べる", "tense": "past", "negated": False}
    group = group_at(root, observation_predicates=[predicate])
    runtime = Runtime(group)
    try:
        await runtime.start()
        client = group.client("requester")
        for key, name in (
            (MEMORY_KEY, "memory"), (TEACHER_INPUT_KEY, "teacher"),
            (EVENT_OBSERVATION_KEY, "observations"), (TEACHER_EVENT_ALIGNMENT_KEY, "alignment"),
        ):
            await client.bind(key, name, timeout=5)
        record = await _teach_clause(client)
        # A custom input supplies its own explicit ID, time and source. Reading
        # the same ID also reconciles an uncertain save without issuing a write.
        stored = await client.invoke(
            EVENT_OBSERVATION_KEY, "record", "event-001",
            event={"actor": "犬", "target": "魚", "action": "食べる", "negated": False},
            source="example:observed", occurred_at="2026-12-03T09:10:00+09:00", timeout=10,
        )
        assert isinstance(stored, dict), repr(stored)
        observed = await client.invoke(EVENT_OBSERVATION_KEY, "get_observation", "event-001", timeout=5)
        assert observed == stored, repr(observed)
        result = await client.invoke(TEACHER_EVENT_ALIGNMENT_KEY, "compare", "text-001", "event-001", timeout=20)
        assert isinstance(result, dict) and result["status"] == "matches", repr(result)
        assert result["text_record"]["source"] == record["source"] and result["observation"] == observed
    finally:
        await runtime.stop()
    print("PASS: Sourced observation and Japanese clause match")


def interactive(root):
    """Read UTF-8 JSON lines using the selected directory's Memory and Cognition DBs.

    Emit one JSON reply per request, including errors. EOF closes the host and
    waits for Runtime cleanup. Directory or startup failures propagate to the CLI.
    """
    root.mkdir(parents=True, exist_ok=True)
    with ConsoleHost(
        root, create_group=partial(group_at, enable_teacher=True, enable_text=False),
        contract_key=TEACHER_INPUT_KEY, module_id="teacher",
        decoder=partial(decode_json_command, schema=SCHEMAS),
    ) as host:
        for line in sys.stdin:
            try:
                result = host.call(line)
            except Exception as error:
                result = {"error": type(error).__name__, "message": str(error)}
            print(json.dumps(result, ensure_ascii=True, default=json_default), flush=True)


def main():
    """Run a temporary teaching or observation example, or open the selected teaching console."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true", help="Read one UTF-8 JSON request per line")
    mode.add_argument("--dialogue", action="store_true", help="Teach a clause and run a two-turn conversation")
    mode.add_argument("--review", action="store_true", help="Propose a lesson and confirm the teacher's approval")
    mode.add_argument("--event-alignment", action="store_true", help="Run the synthetic observation comparison")
    parser.add_argument("--data-dir", type=Path, help="Directory containing the selected Memory and Cognition databases")
    options = parser.parse_args()
    if options.interactive:
        if options.data_dir is None:
            parser.error("--interactive requires --data-dir")
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8")
        interactive(options.data_dir.resolve())
    elif options.data_dir is not None:
        parser.error("--data-dir requires --interactive")
    else:
        with tempfile.TemporaryDirectory(prefix="ntk-teacher-") as root:
            example = run_demo
            if options.dialogue:
                example = run_dialogue_demo
            elif options.review:
                example = run_review_demo
            elif options.event_alignment:
                example = run_alignment_demo
            asyncio.run(example(Path(root).resolve()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
