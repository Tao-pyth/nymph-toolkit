"""Credential registration, precedence, and helper isolation with dummy values."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr, redirect_stdout
from getpass import GetPassWarning
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import warnings

from examples.voice_capture import check_credential
from nymph_toolkit.adapters.discord_voice import _Voice
from nymph_toolkit.adapters.discord_voice.__main__ import default_file, main
from nymph_toolkit.adapters.discord_voice._credentials import CredentialError, resolve_token, set_secret


class VoiceCredentialsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name).resolve() / "credentials.conf"
        self.config = {"token_env": "NTK_TEST_BOT_TOKEN", "credentials_file": str(self.path)}
        self.name = self.config["token_env"]

    async def test_helper_gets_only_the_selected_token_and_rereads_the_file(self):
        service = SimpleNamespace(config={**self.config, "node_executable": "node"})
        set_secret(self.path, self.name, "original-demo-token")
        set_secret(self.path, "EXAMPLE_API_KEY", "unrelated-demo-key")
        set_secret(self.path, self.name, "updated-demo-token")
        with patch.dict(os.environ, {self.name: "", "UNRELATED_SECRET": "unrelated"}), \
                patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn:
            check_credential(self.config)
            await _Voice.spawn(service)
            environment = spawn.await_args.kwargs["env"]
            self.assertEqual(environment["NTK_DISCORD_TOKEN"], "updated-demo-token")
            self.assertNotIn("EXAMPLE_API_KEY", environment)
            self.assertNotIn("UNRELATED_SECRET", environment)
            self.assertNotIn("updated-demo-token", spawn.await_args.args)
            set_secret(self.path, self.name, "new-demo-token")
            await _Voice.spawn(service)
            self.assertEqual(spawn.await_args.kwargs["env"]["NTK_DISCORD_TOKEN"], "new-demo-token")
            self.assertEqual(resolve_token({**self.config, "token_env": "EXAMPLE_API_KEY"}), "unrelated-demo-key")

    def test_env_precedes_broken_file_and_cli_never_rewrites_bad_entries(self):
        bad = b'{"NTK_TEST_BOT_TOKEN":"private-fixture","NTK_TEST_BOT_TOKEN":"duplicate"}'
        self.path.write_bytes(bad)
        with patch.dict(os.environ, {self.name: "env-fixture"}):
            self.assertEqual(resolve_token(self.config), "env-fixture")
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(CredentialError) as failure:
            check_credential(self.config)
        self.assertNotIn("private-fixture", str(failure.exception))
        with self.assertRaises(CredentialError):
            set_secret(self.path, self.name, "replacement")
        self.assertEqual(self.path.read_bytes(), bad)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_hidden_input_registration_and_fallback_refusal(self):
        args = ["set-secret", self.name, "--file", str(self.path)]
        output = io.StringIO()
        with patch("sys.stdin.isatty", return_value=True), redirect_stdout(output), redirect_stderr(output):
            with patch("nymph_toolkit.adapters.discord_voice.__main__.getpass", return_value="private-demo-token"):
                main(args)
            with patch("nymph_toolkit.adapters.discord_voice.__main__.getpass",
                       side_effect=lambda prompt: warnings.warn("private-warning", GetPassWarning)):
                with self.assertRaises(SystemExit):
                    main(args)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_token(self.config), "private-demo-token")
        self.assertNotIn("private", output.getvalue())

    def test_contending_writer_leaves_original_file_intact(self):
        set_secret(self.path, self.name, "original")
        lock = self.path.with_name(f".{self.path.name}.lock")
        lock.touch()
        with self.assertRaisesRegex(CredentialError, "locked"):
            set_secret(self.path, self.name, "replacement")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_token(self.config), "original")
        self.assertTrue(lock.exists())

    def test_default_file_is_resolved_in_the_user_profile(self):
        home = self.path.parent
        with patch.object(Path, "home", return_value=home), patch.dict(os.environ, {}, clear=True):
            expected = (home / "AppData" / "Local" / "NYMPH-toolkit" if os.name == "nt"
                        else home / ".config" / "nymph-toolkit")
            self.assertEqual(default_file(), expected / "credentials.conf")
