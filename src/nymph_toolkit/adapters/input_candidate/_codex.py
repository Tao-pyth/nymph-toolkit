"""Run the explicitly configured Codex CLI in an isolated Linux mount namespace."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
import os
import signal
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .._interaction import settled
from ._responses import OUTPUT_SCHEMA, decode_object, instructions

_MAX_EVENTS = 128 * 1024
_SYSTEM_FILES = (
    "/etc/hosts", "/etc/nsswitch.conf", "/etc/resolv.conf", "/etc/ld.so.cache",
    "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
)
_RUNTIME_DIRS = ("/usr/lib", "/usr/lib64", "/lib", "/lib64")
_ENVIRONMENT = {"HOME": "/work/home", "CODEX_HOME": "/work/home", "LANG": "C.UTF-8",
                "TMPDIR": "/tmp", "PATH": "/ntk"}


def _sandbox(work, binary, probe):
    if sys.platform != "linux":
        raise ValueError("Codex requires a Linux namespace sandbox")
    bubblewrap = Path("/usr/bin/bwrap")
    if not bubblewrap.is_file():
        raise ValueError("Codex isolation is unavailable")
    args = [str(bubblewrap), "--unshare-all", "--share-net", "--unshare-user", "--disable-userns",
            "--die-with-parent", "--cap-drop", "ALL", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/ntk", "--bind", str(work), "/work", "--chdir", "/work"]
    for source in _RUNTIME_DIRS + _SYSTEM_FILES:
        if Path(source).exists():
            args.extend(("--ro-bind", str(Path(source).resolve(strict=True)), source))
    if probe:
        for binary_path, target in (("/usr/bin/test", "/ntk/test"), ("/usr/bin/cat", "/ntk/cat")):
            args.extend(("--ro-bind", binary_path, target))
    else:
        args.extend(("--ro-bind", str(binary.resolve(strict=True)), "/ntk/codex"))
    return args


async def _collect(args, env, stdin):
    start = asyncio.create_task(asyncio.create_subprocess_exec(
        *args, env=env, stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
    ))
    proc = None
    writer = None
    try:
        proc = await asyncio.shield(start)
        if stdin is not None:
            async def feed():
                try:
                    proc.stdin.write(stdin)
                    await proc.stdin.drain()
                finally:
                    proc.stdin.close()
            writer = asyncio.create_task(feed())
        result = bytearray()
        while chunk := await proc.stdout.read(8192):
            if len(result) + len(chunk) > _MAX_EVENTS:
                raise ValueError("Codex output exceeded the capture limit")
            result.extend(chunk)
        if writer is not None:
            await writer
        return await proc.wait(), result
    finally:
        async def reap():
            child = proc
            if child is None:
                try:
                    child = await start
                except Exception:
                    return
            if child.returncode is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if writer is not None:
                writer.cancel()
                await asyncio.gather(writer, return_exceptions=True)
            if child.stdin is not None:
                child.stdin.close()
            # Draining the pipe also lets asyncio finish reaping a cancelled child.
            while await child.stdout.read(8192):
                pass
            await child.wait()
        await settled(asyncio.create_task(reap()))


def _candidate_from_events(output):
    stage = 0
    final = None
    transitions = {"thread.started": 0, "turn.started": 1, "turn.completed": 2}
    for line in output.splitlines():
        event = decode_object(line)
        kind = event.get("type")
        if kind in transitions and transitions[kind] == stage:
            stage += 1
            continue
        if stage != 2 or kind not in ("item.started", "item.updated", "item.completed"):
            raise ValueError("Unexpected Codex event")
        item = event.get("item")
        if type(item) is not dict or item.get("type") not in ("reasoning", "agent_message"):
            raise ValueError("Codex requested an unsupported capability")
        if kind == "item.completed" and item["type"] == "agent_message":
            if final is not None or type(item.get("text")) is not str:
                raise ValueError("Expected a single assistant message")
            final = decode_object(item["text"])
    if stage != 3 or final is None:
        raise ValueError("Codex did not complete")
    return final


async def _verify_isolation(work, outside):
    args = _sandbox(work, None, probe=True)
    code, inside = await _collect([*args, "--", "/ntk/cat", "/work/probe"], _ENVIRONMENT, None)
    if code != 0 or inside != b"inside":
        raise ValueError("Codex sandbox did not start")
    code, output = await _collect([*args, "--", "/ntk/test", "!", "-e", str(outside)], _ENVIRONMENT, None)
    if code != 0 or output:
        raise ValueError("Codex sandbox can see files outside its work area")


async def prepare_with_codex(*, binary, key, model_id, operation, content):
    with TemporaryDirectory(prefix="ntk-codex-") as root:
        work = Path(root) / "work"
        work.mkdir(mode=0o700)
        (work / "home").mkdir(mode=0o700)
        (work / "probe").write_bytes(b"inside")
        outside = Path(root) / "outside"
        outside.write_bytes(b"outside")
        await _verify_isolation(work, outside)
        (work / "probe").unlink()
        (work / "output-schema.json").write_text(json.dumps(OUTPUT_SCHEMA), encoding="utf-8")
        args = [*_sandbox(work, binary, probe=False), "--", "/ntk/codex", "exec",
                "--ignore-user-config", "--ignore-rules", "--strict-config", "--ephemeral",
                "--skip-git-repo-check", "--json", "--output-schema", "/work/output-schema.json",
                "--disable", "shell_tool", "--disable", "apps", "--disable", "multi_agent_v2",
                "-c", 'web_search="disabled"', "-c", 'approval_policy="never"',
                f"--model={model_id}", instructions(operation)]
        code, result = await _collect(args, dict(_ENVIRONMENT, CODEX_API_KEY=key), content.encode("utf-8"))
        if code:
            raise ValueError("Codex exited before returning a usable candidate")
        return _candidate_from_events(result)
