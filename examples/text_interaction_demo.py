"""Run a bounded demonstration or a JSON-lines teaching console (--interactive)."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from concurrent.futures import Future
from contextlib import asynccontextmanager, nullcontext
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
import sys
import tempfile
import threading

from nymph_toolkit.adapter_packages import AdapterCatalog, start_configuration
from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.text_interaction import TEXT_INTERACTION_KEY
from nymph_toolkit.core import Runtime

if __package__:
    from .adapter_zip_setup import adapter_selection, stage_official, write_configuration
    from .interaction_setup import group_at
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from adapter_zip_setup import adapter_selection, stage_official, write_configuration
    from interaction_setup import group_at


_TEXT_OPERATIONS = {
    "observe": (1, set(), set()),
    "learn": (1, {"tokens", "concepts"}, {"tokens", "concepts"}),
    "inspect": (1, set(), {"source_kind", "after", "limit"}),
    "get_revision": (1, set(), set()),
    "correct": (1, {"command_id", "expected_revision", "tokens", "concepts"},
                {"command_id", "expected_revision", "tokens", "concepts"}),
}


def decode_json_command(line, schema):
    """Validate a JSON line against the selected console's operation signatures.

    Return (operation, positional arguments, keyword arguments). Malformed JSON
    and commands outside the supplied schema raise ValueError before dispatch.
    """
    command = json.loads(line, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Finite JSON values required")))
    if type(command) is not dict or set(command) - {"operation", "args", "kwargs"}:
        raise ValueError("Command requires operation and optional args/kwargs")
    operation = command.get("operation")
    if type(operation) is not str or operation not in schema:
        raise ValueError("Unsupported operation")
    args, kwargs = command.get("args",[]), command.get("kwargs",{})
    positional_count, required, permitted = schema[operation]
    if (type(args) is not list or len(args) != positional_count
            or type(kwargs) is not dict or not required <= set(kwargs) <= permitted):
        count = "one positional argument" if positional_count == 1 else f"{positional_count} positional arguments"
        raise ValueError(f"Operation requires {count} and its declared keyword arguments")
    return operation, args, kwargs


def decode_command(line):
    return decode_json_command(line, _TEXT_OPERATIONS)


class ConsoleHost:
    """Keep stdin on the main thread, so waiting for input never stalls Core."""
    def __init__(self, root, *, create_group=group_at, contract_key=TEXT_INTERACTION_KEY,
                 module_id="text", decoder=decode_command, adapter_zip=None):
        self.root, self.create_group = root, create_group
        self.contract_key, self.module_id, self.decoder = contract_key, module_id, decoder
        self.adapter_zip = adapter_zip
        self.started, self.completed = Future(), Future()
        self.thread = threading.Thread(target=self._run, name="ntk-console-runtime")

    def _run(self):
        try:
            asyncio.run(self._serve())
        except BaseException as error:
            if not self.started.done(): self.started.set_exception(error)
            self.completed.set_exception(error)
        else:
            self.completed.set_result(None)

    @asynccontextmanager
    async def _open_group(self):
        if self.adapter_zip is not None:
            catalog = AdapterCatalog(self.root / "composition")
            text = stage_official(catalog, self.adapter_zip, "ntk.text_interaction")
            write_configuration(catalog, adapter_selection(
                "text", text, Placement.LOCAL,
                dependencies={"memory_module_id": "memory", "cognition_module_id": "cognition"}, settings={},
            ))
            async with start_configuration(catalog, lambda: self.create_group(self.root, text_from_zip=True)) as active:
                yield active.group
            return
        group = self.create_group(self.root)
        runtime = Runtime(group)
        try:
            await runtime.start()
            yield group
        finally:
            await runtime.stop()

    async def _serve(self):
        self.loop, self.finish = asyncio.get_running_loop(), asyncio.Event()
        async with self._open_group() as group:
            self.client = group.client("requester")
            await self.client.bind(self.contract_key, self.module_id, timeout=5)
            self.started.set_result(None)
            await self.finish.wait()
        if not all(group.process(name).cleanup_confirmed for name in group.modules):
            raise RuntimeError("Runtime cleanup was not confirmed")

    def __enter__(self):
        self.thread.start()
        try:
            self.started.result(timeout=45)
        except BaseException:
            if self.started.done(): self.thread.join()
            else: self.loop.call_soon_threadsafe(self.finish.set)
            raise
        return self

    def call(self, command):
        operation, args, kwargs = self.decoder(command)
        call = self.client.invoke(self.contract_key, operation, *args, **kwargs, timeout=10)
        future = asyncio.run_coroutine_threadsafe(call, self.loop)
        return future.result(timeout=15)

    def __exit__(self, *exc):
        self.loop.call_soon_threadsafe(self.finish.set)
        self.thread.join()
        self.completed.result()


def json_default(value):
    if is_dataclass(value): return {"type":type(value).__name__,**asdict(value)}
    raise TypeError("Unsupported result type")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactive",action="store_true",help="Read JSON commands from stdin until EOF; output one JSON result per line")
    parser.add_argument("--adapter-zip", type=Path, help="Official Text Interaction ZIP")
    parser.add_argument("--data-dir",type=Path,help="Persistent directory; otherwise an explicitly temporary demo is used")
    options = parser.parse_args()
    if options.data_dir is not None and not options.interactive:
        parser.error("--data-dir requires --interactive; the default demonstration uses temporary data")
    if options.data_dir is not None: options.data_dir.mkdir(parents=True,exist_ok=True)
    storage = nullcontext(str(options.data_dir)) if options.data_dir is not None else tempfile.TemporaryDirectory(prefix="ntk-text-demo-")
    with storage as directory, ConsoleHost(Path(directory).resolve(), adapter_zip=options.adapter_zip) as host:
        if options.interactive:
            for line in sys.stdin:
                try:
                    result = host.call(line)
                except Exception as error:
                    result = {"error":type(error).__name__,"message":str(error)}
                print(json.dumps(result,ensure_ascii=True,default=json_default),flush=True)
        else:
            record = dict(record_id="lesson",kind="experience",content="猫 は 眠る",source_kind="reported",source="console:teacher",occurred_at="2026-11-24T00:00:00Z")
            commands = [
                dict(operation="observe",args=[record]),
                dict(operation="learn",args=["lesson"],kwargs=dict(tokens=["猫","は","眠る"],concepts=["wrong"])),
                dict(operation="inspect",args=["猫"]),
                dict(operation="correct",args=["lesson"],kwargs=dict(command_id="fix",expected_revision=0,tokens=["猫","は","眠る"],concepts=["animal","sleep"])),
                dict(operation="get_revision",args=["lesson"]),
            ]
            results = [host.call(json.dumps(command)) for command in commands]
            assert all(isinstance(value,dict) for value in results), results
            assert results[2]["concepts"][0]["label"] == "wrong"
            assert results[-1]["revision"] == 1 and results[-1]["concepts"] == ["animal","sleep"]
            print("PASS: Text observation, explicit teaching, correction and evidence queries")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
