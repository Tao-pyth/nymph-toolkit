"""Run the Japanese Teacher Input example or a UTF-8 JSON-lines teaching console."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from functools import partial
import json
from pathlib import Path
import sys
import tempfile

from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_KEY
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
    group = group_at(root, enable_teacher=True)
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


def interactive(root):
    """Read UTF-8 JSON lines using the selected directory's Memory and Cognition DBs.

    Emit one JSON reply per request, including errors. EOF closes the host and
    waits for Runtime cleanup. Directory or startup failures propagate to the CLI.
    """
    root.mkdir(parents=True, exist_ok=True)
    with ConsoleHost(
        root, create_group=partial(group_at, enable_teacher=True),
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
    """Run the temporary example, or use --interactive with an explicit data directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive", action="store_true", help="Read one UTF-8 JSON request per line")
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
            asyncio.run(run_demo(Path(root).resolve()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
