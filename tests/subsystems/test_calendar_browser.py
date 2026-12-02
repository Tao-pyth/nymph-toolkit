"""Exercise the local Calendar form transport and Nymph's read-only time selection."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from examples.calendar_demo import first_available, running_calendar, serve_calendar, run_demo
from nymph_toolkit.contracts import OperationFailure

START = "2026-12-03T00:00:00Z"
END = "2026-12-03T01:00:00Z"


def request(url, *, token=None, endpoint=None, body=None, origin=None):
    target = url if endpoint is None else url + endpoint
    headers = {}
    payload = None
    if body is not None:
        headers = {
            "Origin": origin if origin is not None else url.rstrip("/"),
            "X-NTK-Calendar": token,
            "Content-Type": "application/json",
        }
        payload = json.dumps(body).encode("utf-8")
    try:
        with urlopen(Request(target, headers=headers, data=payload), timeout=8) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, b""


class CalendarBrowserTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_form_registration_timezone_and_reopen(self):
        body = {"schedule_id": "会議", "start": "2026-12-03T09:00:00+09:00",
                "end": "2026-12-03T10:00:00+09:00"}
        window = {"start": START, "end": END, "after": "0"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for restored in (False, True):
                async with running_calendar(root) as (_, operator, nymph):
                    async with serve_calendar(operator) as url:
                        status, html = await asyncio.to_thread(request, url)
                        self.assertEqual(status, 200)
                        token = re.search(rb'name="ntk-calendar-token" content="([^"]+)"', html).group(1).decode()
                        self.assertIn(b'id="register"', html)
                        status, _ = await asyncio.to_thread(
                            request, url, token=token, endpoint="api/register", body=body,
                            origin="http://example.invalid",
                        )
                        self.assertEqual(status, 403)
                        if not restored:
                            status, empty = await asyncio.to_thread(
                                request, url, token=token, endpoint="api/query", body=window,
                            )
                            self.assertEqual(status, 200)
                            self.assertEqual(json.loads(empty)["result"]["schedules"], [])
                        status, saved = await asyncio.to_thread(
                            request, url, token=token, endpoint="api/register", body=body,
                        )
                        self.assertEqual(status, 200)
                        value = json.loads(saved)
                        self.assertEqual(value["status"], "ok")
                        if not restored:
                            receipt = value["result"]
                        else:
                            self.assertEqual(value["result"], receipt)
                        status, query = await asyncio.to_thread(
                            request, url, token=token, endpoint="api/query", body=window,
                        )
                        self.assertEqual(status, 200)
                        self.assertEqual(json.loads(query)["result"]["schedules"], [receipt])
                        status, invalid = await asyncio.to_thread(
                            request, url, token=token, endpoint="api/register",
                            body=dict(body, start=body["end"]),
                        )
                        self.assertEqual(status, 200)
                        self.assertEqual(json.loads(invalid)["code"], "calendar.invalid")
                        start, end = datetime.fromisoformat(START), datetime.fromisoformat(END)
                        self.assertIsNone(await first_available(nymph, start, end, timedelta(seconds=1)))
                        if restored:
                            (root / "calendar.db").replace(root / "calendar.saved")
                            error = await first_available(nymph, start, end, timedelta(seconds=1))
                            self.assertIsInstance(error, OperationFailure)
                            self.assertEqual(error.code, "calendar.storage")

    async def test_nymph_registers_and_executes_in_selected_time(self):
        with tempfile.TemporaryDirectory() as directory:
            await run_demo(Path(directory).resolve())
