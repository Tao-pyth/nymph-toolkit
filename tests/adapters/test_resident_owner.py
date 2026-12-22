"""Native Windows ownership and durable lifecycle results of the resident Runtime."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import Placement, RuntimeFailure, RuntimeState
from nymph_toolkit.diagnostics import BrowserLauncher
from nymph_toolkit.resident import ResidentBusy, ResidentHost, ResidentStartBlocked
from nymph_toolkit.resident._control import Control
from nymph_toolkit.resident._lease import acquire_lease
from tests.doubles.scenario import make_group, until

_CRASHED_RUN = "a" * 32


@unittest.skipUnless(sys.platform == "win32", "resident Runtime ownership requires Windows")
class ResidentOwnerTests(unittest.IsolatedAsyncioTestCase):
    def test_status_cannot_block_a_concurrent_owner(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = root / "owner.lock"
            lock.touch()
            control = Control(root)
            open_path = Path.open
            attempts = []

            def observe_open(path, *args, **kwargs):
                handle = open_path(path, *args, **kwargs)
                if path == lock:
                    close = handle.close

                    def close_after_start():
                        # Stop at the last instant of the probe, without a timing loop.
                        del handle.close
                        try:
                            attempts.append(subprocess.run([
                                sys.executable, "-c",
                                "import sys; from pathlib import Path; "
                                "from nymph_toolkit.resident._lease import acquire_lease; "
                                "acquire_lease(Path(sys.argv[1])).close()", str(lock),
                            ], capture_output=True, timeout=10))
                        finally:
                            close()

                    handle.close = close_after_start
                return handle

            with patch.object(Path, "open", observe_open):
                self.assertFalse(control.status()["owned"])
            self.assertEqual(len(attempts), 1)
            self.assertEqual(attempts[0].returncode, 0, attempts[0].stderr)

    def test_status_detects_real_owner_even_on_empty_lock(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = root / "owner.lock"
            control = Control(root)
            self.assertFalse(control.status()["owned"])
            self.assertFalse(lock.exists())
            for data in (b"", b"existing"):
                lock.write_bytes(data)
                with acquire_lease(lock):
                    self.assertTrue(control.status()["owned"])
                self.assertFalse(control.status()["owned"])
                self.assertEqual(lock.read_bytes(), data)

    def test_status_propagates_read_failure_other_than_lock_violation(self):
        import ctypes
        from nymph_toolkit.resident import _control

        def deny_read(*args):
            ctypes.set_last_error(5)
            return False

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "owner.lock").touch()
            with patch.object(_control._kernel32, "ReadFile", deny_read):
                with self.assertRaises(OSError) as caught:
                    Control(root).status()
            self.assertEqual(caught.exception.winerror, 5)

    def _factory(self, root, placements=Placement.LOCAL):
        group, _ = make_group(root / "group", Placement.LOCAL, placements)
        return BrowserLauncher(
            group, owner_id="requester", reconnectable=True,
            restart_factory=lambda _: make_group(root / "group", Placement.LOCAL, placements)[0],
        )

    async def test_windows_profile_rejects_second_owner_and_records_cooperative_stop(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            builds = []

            def configure():
                builds.append(len(builds) + 1)
                return self._factory(root)

            host = ResidentHost(root / "profile", configure)
            async with host:
                self.assertEqual(builds, [])
                self.assertIsNone(host.status()["run"])
                with self.assertRaises(ResidentBusy):
                    async with ResidentHost(root / "profile", configure):
                        self.fail("Two handles obtained the same Windows lease")
                command = """\
import sys
from pathlib import Path
from nymph_toolkit.resident._lease import acquire_lease, ResidentBusy
try:
    acquire_lease(Path(sys.argv[1]))
except ResidentBusy:
    sys.exit(19)
"""
                child = await asyncio.to_thread(subprocess.run, [
                    sys.executable, "-c", command, str(root / "profile" / "owner.lock"),
                ], capture_output=True, timeout=10)
                self.assertEqual(child.returncode, 19, child.stderr)
                self.assertEqual(builds, [])
                launcher = await host.start()
                run_id = launcher.diagnostics.run_id
                self.assertEqual((host.status()["run"]["run_id"], host.status()["run"]["status"]), (run_id, "running"))
                self.assertEqual(builds, [1])
                url = await launcher.open()
                self.assertIsNotNone(url)
                self.assertEqual(host.status()["delivery"], "available")
                await launcher.stop_delivery()
                self.assertEqual(host.status()["delivery"], "stopped")
                self.assertEqual(host.status()["run"]["status"], "running")

                self.assertIsNotNone(await launcher.open())
                old = launcher.runtime
                self.assertEqual(
                    launcher._command("restart_runtime", {"run_id": run_id}), {"status": "accepted"},
                )
                await asyncio.wait_for(launcher._job, 10)
                self.assertEqual(old.state, RuntimeState.STOPPED)
                new = host.status()["run"]
                self.assertEqual(new["status"], "running")
                self.assertNotEqual(new["run_id"], run_id)
                self.assertEqual(new["run_id"], launcher.diagnostics.run_id)
            self.assertEqual(host.status()["run"]["status"], "stopped")
            self.assertIsNotNone(host.status()["run"]["finished_at"])
            async with ResidentHost(root / "profile", configure) as next_owner:
                self.assertEqual(next_owner.status()["run"]["run_id"], new["run_id"])
                next_launcher = await next_owner.start()
                self.assertNotEqual(next_launcher.diagnostics.run_id, new["run_id"])

    async def test_abrupt_owner_exit_requires_exact_acknowledgment(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            profile = root / "profile"
            profile.mkdir()
            command = (
                "import os, sys; from pathlib import Path; "
                "from nymph_toolkit.resident._lease import acquire_lease; "
                "from nymph_toolkit.resident._journal import RunJournal; "
                "root=Path(sys.argv[1]); lease=acquire_lease(root/'owner.lock'); "
                "journal=RunJournal(root/'runs.db'); journal.initialize(); "
                "journal.begin(sys.argv[2], os.getpid(), None); "
                "journal.change(sys.argv[2], 'running'); os._exit(17)"
            )
            child = await asyncio.to_thread(subprocess.run, [
                sys.executable, "-c", command, str(profile), _CRASHED_RUN,
            ], capture_output=True, timeout=10)
            self.assertEqual(child.returncode, 17, child.stderr)
            async with ResidentHost(profile, lambda: self._factory(root)) as host:
                previous = host.status()["run"]
                self.assertEqual((previous["run_id"], previous["status"]), (_CRASHED_RUN, "unconfirmed"))
                self.assertIsNone(previous["finished_at"])
                for acknowledgment in (None, "b" * 32):
                    with self.assertRaises(ResidentStartBlocked) as caught:
                        await host.start(acknowledge=acknowledgment)
                    self.assertEqual(caught.exception.previous, previous)
                next_launcher = await host.start(acknowledge=_CRASHED_RUN)
                self.assertNotEqual(next_launcher.diagnostics.run_id, _CRASHED_RUN)
                self.assertEqual(host.status()["run"]["status"], "running")

    async def test_runtime_failure_is_not_an_unconfirmed_or_diagnostic_stop(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            profile = root / "profile"
            with self.assertRaises(RuntimeFailure):
                async with ResidentHost(profile, lambda: self._factory(root, Placement.PROCESS)) as host:
                    launcher = await host.start()
                    self.assertIsNotNone(await launcher.open())
                    group = launcher.diagnostics.group
                    group.modules["provider"].process.kill()
                    await until(lambda: host.status()["run"]["status"] == "failed", timeout=10)
                    actual = host.status()
                    self.assertEqual(actual["delivery"], "available")
                    self.assertIsNotNone(actual["run"]["finished_at"])
                    self.assertEqual(launcher.runtime.state, RuntimeState.FAILED)
            async with ResidentHost(profile, lambda: self._factory(root)) as owner:
                with self.assertRaises(ResidentStartBlocked) as failure:
                    await owner.start()
                self.assertEqual(failure.exception.previous["status"], "failed")
                self.assertEqual(failure.exception.previous["run_id"], actual["run"]["run_id"])
