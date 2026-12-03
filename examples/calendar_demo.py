"""Use a local calendar from a browser or choose a free slot in a synthetic run."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading

from nymph_toolkit.contracts import (
    ActivityKey, ActivityRequest, ActivityState, ConnectionNotReadyError, HybridSettings, LinkFailure,
    ModuleAdvertisement, ModuleKind, ModuleSpec, OperationFailure, OutcomeUnknown, Placement,
    TemporaryUnavailable,
)
from nymph_toolkit.contracts.calendar import (
    CALENDAR_READ_CONTRACT, CALENDAR_READ_KEY, CALENDAR_WRITE_CONTRACT, CALENDAR_WRITE_KEY,
)
from nymph_toolkit.core import FileStore, HybridGroup, Runtime

if __package__:
    from .interaction_setup import requester_factory
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from interaction_setup import requester_factory

ASSETS = Path(__file__).with_name("calendar_ui")


@asynccontextmanager
async def running_calendar(root):
    """Start Calendar in a writable root and yield its manager, operator and Nymph.

    The operator can write schedules. The Nymph binds only the read contract.
    Startup and binding errors propagate, and exit waits for Runtime cleanup."""
    store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                      batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    group.register_module(
        ModuleSpec("calendar", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("calendar", "1.14.0", (CALENDAR_READ_CONTRACT, CALENDAR_WRITE_CONTRACT)),
        "nymph_toolkit.subsystems.calendar:factory", {"path": str(root / "calendar.db")}, Placement.LOCAL,
    )
    for name in ("operator", "nymph"):
        group.register_module(
            ModuleSpec(name, ModuleKind.SUBSYSTEM, ("calendar",)),
            ModuleAdvertisement(name, "demo-1", ()),
            f"{requester_factory.__module__}:requester_factory", {}, Placement.LOCAL,
        )
    group.enable_activities(clock_check_interval=.02, max_running=1)
    runtime = Runtime(group)
    try:
        await runtime.start()
        operator, nymph = group.client("operator"), group.client("nymph")
        await operator.bind(CALENDAR_READ_KEY, "calendar", timeout=5)
        await operator.bind(CALENDAR_WRITE_KEY, "calendar", timeout=5)
        await nymph.bind(CALENDAR_READ_KEY, "calendar", timeout=5)
        yield group.activities, operator, nymph
    finally:
        await runtime.stop()
    assert all(group.process(name).cleanup_confirmed for name in group.modules)


async def first_available(nymph, start, end, duration):
    """Return the earliest free start in an aware interval for a positive duration.

    The requesting Nymph selects the slot after reading every overlapping
    schedule. Return None when no slot fits or the typed query failure."""
    intervals, after = [], 0
    while True:
        page = await nymph.invoke(
            CALENDAR_READ_KEY, "query", start.isoformat(), end.isoformat(), after=after, limit=64, timeout=5,
        )
        if not isinstance(page, dict):
            return page
        intervals.extend((datetime.fromisoformat(row["start"]), datetime.fromisoformat(row["end"]))
                         for row in page["schedules"])
        if not page["has_more"]:
            break
        after = page["after"]
    cursor = start
    for occupied_from, occupied_until in sorted(intervals):
        if cursor + duration <= occupied_from:
            return cursor
        cursor = max(cursor, occupied_until)
    return cursor if cursor + duration <= end else None


async def run_demo(root):
    """Register a synthetic interval in a fresh root and verify a Nymph-selected activity.

    Return after cleanup. A failed registration or unexpected activity result raises."""
    async with running_calendar(root) as (manager, operator, nymph):
        start = datetime.now(UTC) + timedelta(seconds=2)
        occupied_until = start + timedelta(seconds=1)
        end = start + timedelta(seconds=3)
        saved = await operator.invoke(
            CALENDAR_WRITE_KEY, "register", "synthetic-appointment",
            start=start.isoformat(), end=occupied_until.isoformat(), timeout=5,
        )
        assert isinstance(saved, dict), repr(saved)
        duration = timedelta(milliseconds=100)
        selected = await first_available(nymph, start, end, duration)
        assert selected == occupied_until, selected
        request = ActivityRequest(ActivityKey("nymph", "calendar-sample"), "予定表の空き時間で実行",
                                  selected, duration)

        async def execute(context):
            return {"selected_start": context.request.start_at.isoformat()}

        manager.submit(request, execute)
        result = await asyncio.wait_for(manager.wait(request.key), timeout=10)
        assert result.state == ActivityState.COMPLETED
        assert result.result == {"selected_start": selected.isoformat()}
    print("PASS: Calendar registration, Nymph free slot and TaskManager execution")


class CalendarServer(ThreadingHTTPServer):
    """Serve one loopback calendar UI backed by the bound operator client.

    Constructor errors propagate. Each accepted request owns one worker slot
    until its handler exits, including on a disconnected browser."""
    def __init__(self, loop, operator):
        super().__init__(("127.0.0.1", 0), Handler)
        self.loop, self.operator = loop, operator
        self.token = secrets.token_urlsafe(24)
        self.slots = threading.BoundedSemaphore(8)
        self.accepting = True

    @property
    def host(self):
        """Return the Host header for this server's bound loopback port."""
        return f"127.0.0.1:{self.server_port}"

    def process_request(self, request, address):
        """Admit one socket if a worker slot is free, closing excess requests."""
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        """Handle an admitted socket and always return its worker slot."""
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    async def command(self, path, arguments):
        """Invoke the bound operator on the runtime loop and return a JSON-ready result."""
        if not self.accepting:
            return {"status": "not_available"}
        try:
            if path == "/api/register":
                result = await self.operator.invoke(
                    CALENDAR_WRITE_KEY, "register", arguments["schedule_id"],
                    start=arguments["start"], end=arguments["end"], timeout=5,
                )
            else:
                result = await self.operator.invoke(
                    CALENDAR_READ_KEY, "query", arguments["start"], arguments["end"],
                    after=int(arguments["after"]), timeout=5,
                )
        except (OutcomeUnknown, TimeoutError):
            return {"status": "outcome_unknown"}
        except ConnectionNotReadyError:
            return {"status": "not_available"}
        if isinstance(result, OperationFailure):
            return {"status": "error", "code": result.code, "message": result.message}
        if isinstance(result, LinkFailure):
            return {"status": "not_available"}
        if isinstance(result, TemporaryUnavailable):
            return {"status": "busy"}
        if "after" in result:
            result = dict(result, after=str(result["after"]))
        return {"status": "ok", "result": result}


class Handler(BaseHTTPRequestHandler):
    """Read bounded local requests and send JSON results or HTTP errors to the browser."""
    def setup(self):
        """Initialize a browser connection with a bounded socket wait."""
        super().setup()
        self.request.settimeout(6)

    def log_message(self, *args):
        """Keep the example console reserved for the local URL and application output."""
        pass

    def respond(self, status, body=b"", content_type="text/plain"):
        """Send a bounded response with its content type, length and browser policy."""
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        """Serve the bundled UI files to the local host and reject other paths."""
        if self.headers.get("Host") != self.server.host:
            self.respond(403)
            return
        files = {"/": ("index.html", "text/html"), "/calendar.css": ("calendar.css", "text/css"),
                 "/calendar.js": ("calendar.js", "text/javascript")}
        entry = files.get(self.path)
        if entry is None:
            self.respond(404)
            return
        name, mime = entry
        body = (ASSETS / name).read_bytes()
        if self.path == "/":
            body = body.replace(b"__NTK_CALENDAR_TOKEN__", self.server.token.encode("ascii"))
        self.respond(200, body, mime + "; charset=utf-8")

    def do_POST(self):
        """Validate a UI command and return its result, including an uncertain reply."""
        token = self.headers.get("X-NTK-Calendar", "")
        if (self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != f"http://{self.server.host}"
                or not token.isascii() or not secrets.compare_digest(token, self.server.token)):
            self.respond(403)
            return
        fields = {"/api/register": {"schedule_id", "start", "end"}, "/api/query": {"start", "end", "after"}}
        if self.path not in fields:
            self.respond(404)
            return
        if self.headers.get_content_type() != "application/json":
            self.respond(415)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096 or self.headers.get("Transfer-Encoding") is not None:
                raise ValueError("Invalid body length")
            arguments = json.loads(self.rfile.read(size))
            if (type(arguments) is not dict or arguments.keys() != fields[self.path]
                    or any(type(value) is not str for value in arguments.values())):
                raise ValueError("Unexpected request fields")
            if self.path == "/api/query":
                after = arguments["after"]
                if not 1 <= len(after) <= 19 or not after.isascii() or not after.isdecimal():
                    raise ValueError("Invalid cursor")
        except (ValueError, RecursionError, TimeoutError):
            self.respond(400)
            return
        future = asyncio.run_coroutine_threadsafe(self.server.command(self.path, arguments), self.server.loop)
        try:
            result = future.result(timeout=8)
        except TimeoutError:
            future.cancel()
            result = {"status": "outcome_unknown"}
        self.respond(200, json.dumps(result, ensure_ascii=False).encode("utf-8"), "application/json")


@asynccontextmanager
async def serve_calendar(operator):
    """Yield the loopback URL for an active operator and join the server on exit."""
    server = CalendarServer(asyncio.get_running_loop(), operator)
    thread = threading.Thread(target=server.serve_forever, name="ntk-calendar-ui")
    thread.start()
    try:
        yield f"http://{server.host}/"
    finally:
        server.accepting = False
        await asyncio.to_thread(server.shutdown)
        await asyncio.to_thread(thread.join)
        server.server_close()


async def browser(root):
    """Open the chosen calendar directory and serve it until cancelled.

    Directory and startup errors propagate. Cancellation closes the server
    before releasing the operator and stopping the Runtime."""
    root.mkdir(parents=True, exist_ok=True)
    async with running_calendar(root) as (_, operator, _):
        async with serve_calendar(operator) as url:
            print(url, flush=True)
            await asyncio.Event().wait()


def main():
    """Run the synthetic example, or serve an explicit data directory with --browser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true", help="Serve the local schedule form")
    parser.add_argument("--data-dir", type=Path, help="Directory that owns the calendar database")
    options = parser.parse_args()
    if options.browser:
        if options.data_dir is None:
            parser.error("--browser requires --data-dir")
        asyncio.run(browser(options.data_dir.resolve()))
    elif options.data_dir is not None:
        parser.error("--data-dir requires --browser")
    else:
        with tempfile.TemporaryDirectory(prefix="ntk-calendar-") as directory:
            asyncio.run(run_demo(Path(directory).resolve()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
