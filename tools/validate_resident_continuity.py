"""Measure one Windows resident Runtime with fixed synthetic Memory and activity input."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from contextlib import contextmanager
import ctypes
from ctypes import POINTER, Structure, byref, c_size_t, sizeof
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import sys
from urllib.request import ProxyHandler, build_opener

from nymph_toolkit.contracts import (
    ActivityKey, ActivityRequest, ActivityState, HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement,
)
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup
from nymph_toolkit.diagnostics import BrowserLauncher
from nymph_toolkit.resident import ResidentHost

_REQUESTER = "observer"
_SOURCE = "synthetic:b18-resident-continuity"
_FIXED_TIME = "2026-12-03T00:00:00+00:00"
_TEXTS = ("港の観測記録。", "図書館の観測記録。", "山間部の観測記録。")


class _MemoryCounters(Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("page_fault_count", wintypes.DWORD),
        ("peak_working_set", c_size_t), ("working_set", c_size_t),
        ("peak_paged_pool", c_size_t), ("paged_pool", c_size_t),
        ("peak_nonpaged_pool", c_size_t), ("nonpaged_pool", c_size_t),
        ("commit_charge", c_size_t), ("peak_commit_charge", c_size_t),
    ]


class WindowsMetrics:
    def __init__(self):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        self.open = kernel.OpenProcess
        self.open.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        self.open.restype = wintypes.HANDLE
        self.close = kernel.CloseHandle
        self.close.argtypes = (wintypes.HANDLE,)
        self.close.restype = wintypes.BOOL
        self.times = kernel.GetProcessTimes
        self.times.argtypes = (wintypes.HANDLE,) + (POINTER(wintypes.FILETIME),) * 4
        self.times.restype = wintypes.BOOL
        self.memory = psapi.GetProcessMemoryInfo
        self.memory.argtypes = (wintypes.HANDLE, POINTER(_MemoryCounters), wintypes.DWORD)
        self.memory.restype = wintypes.BOOL

    @contextmanager
    def process(self, pid):
        handle = self.open(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield handle
        finally:
            self.close(handle)

    def sample(self, handle):
        created, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
        counters = _MemoryCounters()
        counters.size = sizeof(counters)
        if not self.times(handle, byref(created), byref(ended), byref(kernel), byref(user)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not self.memory(handle, byref(counters), sizeof(counters)):
            raise ctypes.WinError(ctypes.get_last_error())
        ticks = sum((clock.dwHighDateTime << 32) + clock.dwLowDateTime for clock in (kernel, user))
        return {"cpu_seconds": ticks / 10_000_000, "working_set_bytes": counters.working_set}


def _require(condition, message):
    if not condition:
        raise RuntimeError(message)


def _store(root):
    return FileStore(root / "history", root / "archive", retention=timedelta(days=2), batch_size=32, flush_interval=.05)


def _make_group(root, store):
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    group.enable_activities(clock_check_interval=.2, max_running=1)
    group.register_module(
        ModuleSpec("memory", ModuleKind.SUBSYSTEM), ModuleAdvertisement("memory", "1.1.0", (MEMORY_CONTRACT,)),
        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "memory.db")}, Placement.PROCESS,
    )
    group.register_module(
        ModuleSpec(_REQUESTER, ModuleKind.SUBSYSTEM, ("memory",)), ModuleAdvertisement(_REQUESTER, "fixture-1", ()),
        "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
    )
    return group


def _record(index):
    return {
        "record_id": f"resident-{index:04d}", "kind": "experience", "source_kind": "observed",
        "occurred_at": _FIXED_TIME, "source": _SOURCE, "content": _TEXTS[index % len(_TEXTS)],
    }


async def _exercise(group, link, index):
    record = _record(index)
    request = ActivityRequest(
        ActivityKey(_REQUESTER, record["record_id"]), "Store simulated observation", None,
        timedelta(seconds=30), {"record_id": record["record_id"]},
    )

    async def store_record(_):
        response = await link.acall("put", record, timeout=5)
        _require(isinstance(response, dict), f"Memory write failed for {record['record_id']}: {response!r}")
        _require(response["sequence"] == index + 1, "Memory returned an unexpected storage sequence")
        return {name: response[name] for name in ("record_id", "sequence", "source")}

    manager = group.activities
    manager.submit(request, store_record)
    async with asyncio.timeout(10):
        result = await manager.wait(request.key)
        while True:
            notice = await manager.next_notice(_REQUESTER)
            if notice.snapshot.state.terminal:
                break
    _require(result.state == ActivityState.COMPLETED and result.cleanup_confirmed
             and notice.snapshot.request.key == request.key, f"Activity failed: {result!r}")
    return dict(result.result)


def _snapshot(url):
    opener = build_opener(ProxyHandler({}))
    with opener.open(url.rstrip("/") + "/api/snapshot", timeout=3) as response:
        return json.load(response)


async def _check_delivery(launcher, run_id):
    url = await launcher.open()
    async with asyncio.timeout(10):
        while True:
            snapshot = await asyncio.to_thread(_snapshot, url)
            if snapshot.get("run_id") == run_id and snapshot.get("state") == "running":
                return
            await asyncio.sleep(.05)


def _history_bytes(root):
    return sum(path.stat().st_size for folder in (root / "history", root / "archive")
               for path in folder.glob("*.jsonl") if path.is_file())


async def _stored_records(client, count):
    after = index = 0
    while True:
        page = await client.invoke(MEMORY_KEY, "query", after=after, timeout=5)
        _require(isinstance(page, dict), f"Could not read Memory page after {after}: {page!r}")
        for received in page["records"]:
            expected = _record(index)
            _require(all(received[name] == value for name, value in expected.items())
                     and received["sequence"] == index + 1, f"Memory record mismatch at {index}")
            index += 1
        if not page["has_more"]:
            break
        _require(page["after"] > after, "Memory cursor did not advance")
        after = page["after"]
    _require(index == count, f"Expected {count} Memory records, read {index}")


async def _stored_activities(root, count):
    readback = _store(root)
    await readback.start()
    try:
        history = await readback.read_activity_history(_REQUESTER)
    finally:
        await readback.stop()
    _require(not history.issues, f"Activity history issues: {history.issues!r}")
    completed = [entry.data for entry in history.records
                 if entry.kind == "activity_v06_state_changed" and entry.data["state"] == "completed"]
    expected = [(_record(i)["record_id"], i + 1, _SOURCE) for i in range(count)]
    actual = [(item["request"]["activity_id"], item["result"]["sequence"], item["result"]["source"])
              for item in completed]
    _require(actual == expected,
             "Saved activity completions or their sources did not match the planned input")
    return len(completed)


def _clock(loop, origin, previous, scheduled, tolerance):
    wall = datetime.now(timezone.utc)
    elapsed = loop.time() - origin
    delta = (wall - previous).total_seconds()
    _require(0 <= delta <= tolerance and elapsed - scheduled <= tolerance,
             f"Clock gap or schedule overrun: wall interval {delta:.3f}s, scheduled offset {scheduled}s")
    return wall, elapsed


async def run(args, log):
    store = _store(args.root)
    group = _make_group(args.root, store)
    host = ResidentHost(args.root / "resident", lambda: BrowserLauncher(
        group, owner_id=_REQUESTER, reconnectable=True,
    ))
    metrics = WindowsMetrics()
    expected = args.duration // args.interval
    async with host:
        launcher = await host.start()
        run_id = launcher.diagnostics.run_id
        memory_pid = group.process("memory").pid
        _require(memory_pid is not None and memory_pid != os.getpid(), "Memory must be a separate process")
        await _check_delivery(launcher, run_id)
        log("started", run_id=run_id, owner_pid=os.getpid(), memory_pid=memory_pid, planned=expected)
        client = group.client(_REQUESTER)
        await client.bind(MEMORY_KEY, "memory", timeout=5)
        link = await client.prepare(MEMORY_KEY, timeout=5)
        loop = asyncio.get_running_loop()
        origin = loop.time()
        previous = datetime.now(timezone.utc)
        tolerance = max(10, 3 * args.interval)
        try:
            with metrics.process(os.getpid()) as owner, metrics.process(memory_pid) as memory:
                for index in range(expected):
                    target = index * args.interval
                    await asyncio.sleep(max(0, origin + target - loop.time()))
                    previous, elapsed = _clock(loop, origin, previous, target, tolerance)
                    if index == expected // 3:
                        await launcher.stop_delivery()
                        _require(host.status()["delivery"] == "stopped", "Delivery did not stop")
                        log("delivery_stopped", run_id=run_id, offset=target)
                    if index == 2 * expected // 3:
                        await _check_delivery(launcher, run_id)
                        log("delivery_resumed", run_id=run_id, offset=target)
                    saved = await _exercise(group, link, index)
                    run = host.status()["run"]
                    _require(run["run_id"] == run_id and run["pid"] == os.getpid() and run["status"] == "running"
                             and group.process("memory").pid == memory_pid, "Resident identity changed")
                    log("sample", offset=target, elapsed=round(elapsed, 6), observed_at=previous.isoformat(), **saved,
                        owner=metrics.sample(owner), memory=metrics.sample(memory), history_bytes=_history_bytes(args.root))
                await asyncio.sleep(max(0, origin + args.duration - loop.time()))
                _, elapsed = _clock(loop, origin, previous, args.duration, tolerance)
                _require(elapsed >= args.duration, "The continuous observation interval was incomplete")
            await _stored_records(client, expected)
        finally:
            await link.close()
    run = host.status()["run"]
    _require(run["status"] == "stopped" and run["run_id"] == run_id and store.unsaved_events == 0
             and all(group.process(name).cleanup_confirmed for name in group.modules), "Resident cleanup was unconfirmed")
    completed = await _stored_activities(args.root, expected)
    log("completed", run_id=run_id, persisted_activities=completed, memory_records=expected,
        history_bytes=_history_bytes(args.root), observed_seconds=round(elapsed, 6), child_cleanup_confirmed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="New isolated output directory")
    parser.add_argument("--commit", required=True, help="Tested code commit (40 hex digits)")
    parser.add_argument("--conditions", required=True, help="Observed power, display and sign-in conditions")
    parser.add_argument("--duration", type=int, default=86400, help="Seconds (default 86400)")
    parser.add_argument("--interval", type=int, default=60, help="Seconds between work items (default 60)")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Windows resident continuity requires Windows")
    if not re.fullmatch("[a-f0-9]{40}", args.commit) or not args.conditions.strip():
        parser.error("Provide a full commit SHA and the observed conditions")
    if (not 1 <= args.interval <= 600 or not 6 <= args.duration <= 86400
            or args.duration % args.interval or not 6 <= args.duration // args.interval <= 1440):
        parser.error("Choose a divisible duration with 6 to 1440 work intervals and at most 24 hours")

    args.root = args.root.resolve()
    args.root.mkdir(parents=True)
    with (args.root / "measurements.jsonl").open("x", encoding="utf-8", newline="\n") as evidence:
        def log(event, **fields):
            timestamp = datetime.now(timezone.utc).isoformat()
            evidence.write(json.dumps(dict(event=event, at=timestamp, **fields), allow_nan=False) + "\n")
            evidence.flush()
            os.fsync(evidence.fileno())

        mode = "24h" if (args.duration, args.interval) == (86400, 60) else "short"
        log("configuration", mode=mode, commit=args.commit, version=version("nymph-toolkit"),
            windows=platform.platform(), python=sys.version.split()[0], duration=args.duration,
            interval=args.interval, conditions=args.conditions)
        try:
            asyncio.run(run(args, log))
        except BaseException as error:
            log("failed", failure=type(error).__name__, detail=str(error))
            raise
    print(f"PASS: {mode} Windows resident continuity ({args.root / 'measurements.jsonl'})")


if __name__ == "__main__":
    # The factory is part of the checked-out acceptance fixtures.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main()
