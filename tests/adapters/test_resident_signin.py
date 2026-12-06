"""Exercise the resident CLI and an isolated HKCU registration as separate processes."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, call, patch
from uuid import uuid4

from nymph_toolkit.diagnostics import BrowserLauncher
from nymph_toolkit.resident import _control, _signin
from tests.doubles.scenario import make_group

_SIGNIN_SCRIPT = (
    "import sys; from nymph_toolkit.resident import _signin; "
    "_signin._KEY = sys.argv[1]; from nymph_toolkit.resident.__main__ import main; "
    "raise SystemExit(main(sys.argv[2:]))"
)


def resident_fixture():
    root = Path(os.environ["NTK_RESIDENT_TEST_ROOT"])
    group, _ = make_group(root / "runtime")
    return BrowserLauncher(group, owner_id="requester", reconnectable=True)


def _is_owner_read_permission_error(reply, owner_path):
    if reply.returncode != 2:
        return False
    try:
        payload = json.loads(reply.stdout)
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict) or payload.get("status") != "error":
        return False
    message = payload.get("message")
    prefix = "[Errno 13] Permission denied: "
    if not isinstance(message, str) or not message.startswith(prefix):
        return False
    reported_path = message[len(prefix):].strip().strip("'\"")
    return os.path.normcase(os.path.abspath(reported_path)) == os.path.normcase(
        os.path.abspath(os.fspath(owner_path))
    )


async def _poll_resident_status(
    command, predicate, *, owner_path, process=None, timeout=12, interval=.05,
):
    last_read_error = None
    try:
        async with asyncio.timeout(timeout):
            while True:
                reply = await command("status")
                if reply.returncode == 0:
                    value = json.loads(reply.stdout)
                    last_read_error = None
                    if predicate(value):
                        return value
                elif _is_owner_read_permission_error(reply, owner_path):
                    last_read_error = (reply.stdout, reply.stderr)
                else:
                    raise AssertionError(f"Resident status command failed: {reply.stdout!r}, {reply.stderr!r}")
                if process is not None and process.poll() is not None:
                    output, errors = process.communicate()
                    raise AssertionError(
                        f"The sign-in launch ended early: {process.returncode}, {output!r}, {errors!r}"
                    )
                await asyncio.sleep(interval)
    except TimeoutError as error:
        raise AssertionError(
            f"Timed out waiting for resident status; last owner.json read error={last_read_error!r}"
        ) from error


class ResidentStatusPollTests(unittest.IsolatedAsyncioTestCase):
    def _owner_read_error(self, owner_path):
        return subprocess.CompletedProcess(
            ["status"], 2,
            stdout=json.dumps({
                "status": "error",
                "message": f"[Errno 13] Permission denied: '{owner_path}'",
            }).encode("utf-8"),
            stderr=b"",
        )

    async def test_poll_retries_transient_owner_read_error(self):
        with TemporaryDirectory() as directory:
            owner_path = Path(directory) / "profile" / "owner.json"
            ready = subprocess.CompletedProcess(
                ["status"], 0,
                stdout=b'{"owned":true,"delivery":"stopped"}', stderr=b"",
            )
            command = AsyncMock(side_effect=[self._owner_read_error(owner_path), ready])

            value = await _poll_resident_status(
                command,
                lambda status: status["owned"] and status["delivery"] == "stopped",
                owner_path=owner_path,
                interval=0,
            )

        self.assertTrue(value["owned"])
        self.assertEqual(command.await_args_list, [call("status"), call("status")])

    async def test_poll_fails_unknown_status_error_without_retry(self):
        with TemporaryDirectory() as directory:
            owner_path = Path(directory) / "profile" / "owner.json"
            reply = self._owner_read_error(Path(directory) / "other.json")
            command = AsyncMock(return_value=reply)

            with self.assertRaisesRegex(AssertionError, "Resident status command failed"):
                await _poll_resident_status(
                    command, lambda _: False, owner_path=owner_path, interval=0,
                )

        command.assert_awaited_once_with("status")

@unittest.skipUnless(sys.platform == "win32", "requires Windows resident profiles")
class ResidentSigninTests(unittest.IsolatedAsyncioTestCase):
    def test_diagnostics_command_waits_for_a_windows_handle_that_denies_reading(self):
        import _winapi
        from contextlib import ExitStack

        with TemporaryDirectory() as directory, ExitStack() as locked:
            root = Path(directory)
            control = _control.Control(root)
            request = {"generation": "current", "request_id": "resume-viewer", "enabled": True}
            path = root / "diagnostics.json"
            path.write_text(json.dumps(request), encoding="utf-8")
            handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 0, 0,
                                        _winapi.OPEN_EXISTING, 0, 0)
            locked.callback(_winapi.CloseHandle, handle)

            with patch.object(_control, "sleep") as wait:
                with self.assertRaises(PermissionError) as denied:
                    control.command("diagnostics", "current")
                self.assertEqual(denied.exception.winerror, 32)
                self.assertEqual(denied.exception.filename, str(path))
                self.assertEqual(wait.call_args_list, [call(delay) for delay in _control._SHARING_DELAYS])

            with patch.object(_control, "sleep", side_effect=lambda _: locked.close()) as wait:
                self.assertEqual(control.command("diagnostics", "current"), request)
                wait.assert_called_once_with(_control._SHARING_DELAYS[0])

    def test_control_replaces_and_withdraws_after_readers_release_the_file(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            control = _control.Control(root)
            control.announce("current", {"delivery": "available", "url": "http://127.0.0.1:1234"})
            owner = root / "owner.json"
            with owner.open("rb") as reader, patch.object(_control, "sleep") as wait:
                with self.assertRaises(PermissionError) as conflict:
                    control.announce("current", {"delivery": "stopped", "url": None})
                self.assertIn(conflict.exception.winerror, (5, 32))
                self.assertEqual(wait.call_count, 5)
                self.assertEqual(json.load(reader)["delivery"], "available")
                self.assertEqual(list(root.iterdir()), [owner])
            with owner.open("rb") as reader, patch.object(_control, "sleep", side_effect=lambda _: reader.close()) as wait:
                control.announce("current", {"delivery": "stopped", "url": None})
                wait.assert_called_once()
            self.assertEqual(json.loads(owner.read_bytes())["delivery"], "stopped")
            control.withdraw("previous")
            self.assertTrue(owner.is_file())
            with owner.open("rb") as reader, patch.object(_control, "sleep", side_effect=lambda _: reader.close()) as wait:
                control.withdraw("current")
                wait.assert_called_once()
            self.assertFalse(owner.exists())

    def test_control_read_retries_transient_sharing_denial(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            control = _control.Control(root)
            control.announce("current", {"delivery": "available", "url": "http://127.0.0.1:1234"})
            owner = root / "owner.json"
            original_open = _control._open_control_fd
            attempts = 0

            def deny_once(path, flags):
                nonlocal attempts
                if path == str(owner) and attempts == 0:
                    attempts += 1
                    error = PermissionError(13, "Permission denied", str(path))
                    error.winerror = 5
                    raise error
                return original_open(path, flags)

            with patch.object(control, "_owned", return_value=True), \
                    patch.object(_control, "_open_control_fd", deny_once), patch.object(_control, "sleep") as wait:
                owned, value = control._owner()

            self.assertTrue(owned)
            self.assertEqual(value["generation"], "current")
            self.assertEqual(attempts, 1)
            wait.assert_called_once_with(_control._SHARING_DELAYS[0])

    def test_control_read_persistent_sharing_denial_stays_an_error(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            control = _control.Control(root)
            control.announce("current", {"delivery": "available", "url": "http://127.0.0.1:1234"})
            owner = root / "owner.json"

            def deny_read(path, flags):
                self.assertEqual(path, str(owner))
                error = PermissionError(13, "Permission denied", path)
                error.winerror = 32
                raise error

            with patch.object(control, "_owned", return_value=True), \
                    patch.object(_control, "_open_control_fd", deny_read), patch.object(_control, "sleep") as wait:
                with self.assertRaises(PermissionError) as failure:
                    control.status()

            self.assertEqual(failure.exception.winerror, 32)
            self.assertEqual(wait.call_count, len(_control._SHARING_DELAYS))

    def test_control_read_does_not_retry_unclassified_permission_errors(self):
        with TemporaryDirectory() as directory:
            control = _control.Control(Path(directory))
            for winerror in (None, 33):
                with self.subTest(winerror=winerror):
                    denied = PermissionError(13, "Permission denied", "diagnostics.json")
                    denied.winerror = winerror
                    with patch.object(_control, "_open_control_fd", side_effect=denied), \
                            patch.object(_control, "sleep") as wait:
                        with self.assertRaises(PermissionError) as caught:
                            control.command("diagnostics", "current")
                    self.assertIs(caught.exception, denied)
                    wait.assert_not_called()

    async def test_isolated_registration_and_process_controls(self):
        import winreg

        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            profile = root / "resident test.json"
            profile.write_text(json.dumps({
                "state_directory": str(root / "profile"),
                "launcher_factory": "tests.adapters.test_resident_signin:resident_fixture",
            }), encoding="utf-8")
            other = root / "other profile.json"
            other.write_bytes(profile.read_bytes())
            registry = rf"Software\NTK-Resident-Test-{uuid4().hex}"
            launcher = Path(sys.executable).with_name("pythonw.exe")
            env = dict(os.environ, NTK_RESIDENT_TEST_ROOT=str(root))
            flags = subprocess.CREATE_NO_WINDOW
            process = None

            async def command(*args):
                return await asyncio.to_thread(subprocess.run, [
                    sys.executable, "-m", "nymph_toolkit.resident", "--profile", str(profile), *args,
                ], env=env, capture_output=True, timeout=10, creationflags=flags)

            async def poll(predicate):
                return await _poll_resident_status(
                    command, predicate,
                    owner_path=root / "profile" / "owner.json",
                    process=process,
                )

            signin_argv = [str(launcher), "-c", _SIGNIN_SCRIPT, registry, "--profile", str(profile), "run", "--signin"]
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, registry) as key:
                winreg.SetValueEx(key, "unrelated", 0, winreg.REG_SZ, "preserve")
            try:
                with patch.object(_signin, "_KEY", registry), patch.object(
                    _signin, "_lock_path", return_value=root / "registration.lock",
                ):
                    self.assertEqual(_signin.registration(profile, "status"), "disabled")
                    disabled = await asyncio.to_thread(subprocess.run, signin_argv, env=env, capture_output=True, timeout=10)
                    self.assertEqual(disabled.returncode, 4, (disabled.stdout, disabled.stderr))
                    self.assertFalse((root / "profile").exists())
                    self.assertEqual(_signin.registration(profile, "enable"), "enabled")
                    self.assertEqual(_signin.registration(profile, "enable"), "enabled")
                    self.assertEqual(_signin.registration(other, "disable"), "other_profile")
                    self.assertEqual(_signin.registration(other, "enable"), "other_profile")
                    self.assertEqual(_signin.registration(profile, "status"), "enabled")
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry) as key:
                        actual, value_type = winreg.QueryValueEx(key, "Nymph Toolkit Resident")
                        self.assertEqual(actual, _signin._command(profile))
                        self.assertIn(f'"{profile}"', actual)
                        self.assertEqual(value_type, winreg.REG_SZ)

                    process = subprocess.Popen(signin_argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    running = await poll(lambda value: value["owned"] and value["delivery"] == "available")
                    self.assertEqual(running["run"]["status"], "running")
                    owner_pid = running["run"]["pid"]
                    self.assertGreater(owner_pid, 0)
                    self.assertNotEqual(owner_pid, os.getpid())
                    run_id = running["run"]["run_id"]
                    duplicate = await command("run")
                    self.assertEqual(duplicate.returncode, 3, duplicate.stdout)
                    self.assertEqual(json.loads(duplicate.stdout)["status"], "already_owned")
                    self.assertEqual((await command("diagnostics", "off")).returncode, 0)
                    off = await poll(lambda value: value["owned"] and value["delivery"] == "stopped")
                    self.assertEqual((off["run"]["status"], off["run"]["run_id"]), ("running", run_id))
                    self.assertEqual((await command("diagnostics", "on")).returncode, 0)
                    on = await poll(lambda value: value["owned"] and value["delivery"] == "available")
                    self.assertEqual(on["run"]["run_id"], run_id)
                    self.assertEqual(on["run"]["pid"], owner_pid)
                    self.assertEqual((await command("stop")).returncode, 0)
                    output, errors = await asyncio.to_thread(process.communicate, timeout=12)
                    self.assertEqual(process.returncode, 0, (output, errors))
                    stopped = json.loads((await command("status")).stdout)
                    self.assertEqual((stopped["owned"], stopped["run"]["status"]), (False, "stopped"))

                    self.assertEqual(_signin.registration(profile, "disable"), "disabled")
                    self.assertEqual(_signin.registration(profile, "disable"), "disabled")
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry) as key:
                        self.assertEqual(winreg.QueryValueEx(key, "unrelated")[0], "preserve")
                    result = await asyncio.to_thread(subprocess.run, signin_argv, env=env, capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 4, (result.stdout, result.stderr))
                    self.assertEqual(json.loads((await command("status")).stdout)["run"]["run_id"], run_id)
                    process = subprocess.Popen([
                        sys.executable, "-m", "nymph_toolkit.resident", "--profile", str(profile), "run",
                    ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
                    manual = await poll(lambda value: value["owned"] and value["delivery"] == "available")
                    self.assertNotEqual(manual["run"]["run_id"], run_id)
                    self.assertEqual(manual["run"]["status"], "running")
                    self.assertEqual((await command("stop")).returncode, 0)
                    output, errors = await asyncio.to_thread(process.communicate, timeout=12)
                    self.assertEqual(process.returncode, 0, (output, errors))
            finally:
                if process is not None and process.poll() is None:
                    await command("stop")
                    try:
                        await asyncio.to_thread(process.communicate, timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        await asyncio.to_thread(process.communicate, timeout=5)
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, registry)
