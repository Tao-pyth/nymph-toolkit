"""Exercise the standalone Discord Voice ZIP without Discord or model downloads."""

# SPDX-License-Identifier: Apache-2.0
import ast
import asyncio
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

from nymph_toolkit.adapter_packages import AdapterCatalog, Environment
from nymph_toolkit.adapter_packages._loader import factory as package_factory, management_fields, remove_modules
from nymph_toolkit.adapter_packages._plan import plan_configuration
from nymph_toolkit.adapter_support import default_credentials_file
from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.diagnostics import CredentialField
from nymph_toolkit.contracts.voice import VOICE_CONTRACT, VOICE_KEY
from nymph_toolkit.core import FileStore, HybridGroup
from tools.build_adapter_zip import build_adapter

_TOP = "nymph_toolkit_discord_voice"
_PACKAGE = Path(os.environ.get("NTK_TEST_DISCORD_VOICE_PACKAGE",
                               Path(__file__).resolve().parents[2] / "packages" / "discord-voice"))
_HELPER = Path(__file__).resolve().parents[1] / "doubles" / "voice_helper.py"


class _Context:
    def __init__(self):
        self.settings = type("Settings", (), {"max_frame_bytes": 65536})()
        self.provided = {}
        self.core = type("Core", (), {"publish_usage": AsyncMock()})()

    def provide(self, key, handlers):
        self.provided[key] = handlers


class _Processor:
    def __init__(self, module):
        self.module = module

    def process(self, pcm):
        mono = self.module.mono_pcm(pcm)
        return dict(asr_model=self.module.MODEL_ID, asr=dict(text="猫", words=[]),
                    features=self.module.features(mono), pcm_sha256=sha256(pcm).hexdigest(),
                    sample_rate=48000, channels=2)


class DiscordVoiceZipTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory(prefix="ntk-voice-zip-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.archive = build_adapter(_PACKAGE, self.root / "archives")

    def tearDown(self):
        loaded = sys.modules.get(_TOP)
        if loaded is not None:
            origin = Path(loaded.__spec__.origin).resolve()
            package_root = next((parent for parent in origin.parents if parent.name == "src"), None)
            if package_root is not None:
                remove_modules(_TOP, package_root)

    def _catalog(self, environment=None):
        root = self.root / f"config-{len(list(self.root.glob('config-*')))}"
        catalog = AdapterCatalog(root, environment=environment or Environment("1.18.0", "3.12", "win32"))
        catalog.inbox.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.archive, catalog.inbox / self.archive.name)
        installed, rejected = catalog.refresh()
        self.assertEqual(rejected, ())
        package, = installed
        return catalog, package

    def _settings(self):
        return dict(node_executable=sys.executable, node_modules_path=str(self.root), model_path=str(self.root),
                    guild_id="100", voice_channel_id="200", bot_token_ref="credential:NTK_DISCORD_BOT_TOKEN")

    def _service(self, package, context=None):
        context = context or _Context()
        service = package_factory(context, {
            "source_directory": str(package.source_directory),
            "factory": package.manifest.factory,
            "settings": self._settings(),
        })
        return service, context

    def test_zip_manifest_contents_compatibility_and_loader_management_field(self):
        with ZipFile(self.archive) as archive:
            names = set(archive.namelist())
            manifest = tomllib.loads(archive.read("adapter.toml").decode("utf-8"))
        required = {
            "adapter.toml", "README.md", "LICENSE",
            "src/nymph_toolkit_discord_voice/__init__.py",
            "src/nymph_toolkit_discord_voice/_audio.py",
            "src/nymph_toolkit_discord_voice/_model.py",
            "src/nymph_toolkit_discord_voice/_model_files.py",
            "src/nymph_toolkit_discord_voice/_session.py",
            "src/nymph_toolkit_discord_voice/prepare_model.py",
            "src/nymph_toolkit_discord_voice/bridge.mjs",
            "src/nymph_toolkit_discord_voice/model-files.json",
            "src/nymph_toolkit_discord_voice/node/package.json",
            "src/nymph_toolkit_discord_voice/node/pnpm-lock.yaml",
        }
        self.assertTrue(required <= names)
        self.assertFalse(any("node_modules/" in name for name in names))
        self.assertFalse(any("vosk-model-small-ja-0.22/" in name for name in names))
        self.assertEqual((manifest["package"], manifest["version"], manifest["source"], manifest["factory"]),
                         ("ntk.discord_voice", "1.19.0", "official", f"{_TOP}:factory"))
        self.assertEqual(manifest["provides"], [{
            "id": "ntk.voice.observation", "version": "1",
            "operations": {name: "async" for name in ("start_session", "stop_session", "status", "read", "revoke")},
        }])
        self.assertEqual(manifest["python_requirements"], [{"name": "vosk", "version": "0.3.45"}])
        self.assertEqual(manifest["compatibility"], {
            "ntk": ["1.18.0", "1.19.0"], "python": ["3.12", "3.13", "3.14", "3.15"],
            "platforms": ["win32", "linux"],
        })

        for ntk in ("1.18.0", "1.19.0"):
            for python in ("3.12", "3.13", "3.14", "3.15"):
                for platform in ("win32", "linux"):
                    with self.subTest(ntk=ntk, python=python, platform=platform):
                        _, package = self._catalog(Environment(ntk, python, platform))
                        self.assertEqual(package.manifest.package, "ntk.discord_voice")

        raw_config = manifest["config"]
        fields = management_fields({
            "manifest_config": raw_config,
            "settings": {"bot_token_ref": "credential:NTK_DISCORD_BOT_TOKEN"},
        })
        field, = fields
        self.assertIs(type(field), CredentialField)
        self.assertEqual((field.id, field.key, field.label),
                         ("bot_token_ref", "NTK_DISCORD_BOT_TOKEN", "Discord Bot token"))
        self.assertEqual(field.file, default_credentials_file())
        self.assertNotIn(_TOP, sys.modules)

    async def test_zip_source_has_no_old_adapter_import_and_factory_keeps_voice_contract(self):
        for path in (_PACKAGE / "src").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            for node in ast.walk(ast.parse(source)):
                modules = ([item.name for item in node.names] if isinstance(node, ast.Import)
                           else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
                self.assertFalse(any(name.startswith("nymph_toolkit.adapters") for name in modules), path)

        _, package = self._catalog()
        context = _Context()
        service, _ = self._service(package, context)
        self.addAsyncCleanup(service.stop)
        self.assertEqual(set(context.provided), {VOICE_KEY})
        self.assertEqual(set(context.provided[VOICE_KEY]),
                         {"start_session", "stop_session", "status", "read", "revoke"})
        self.assertEqual(VOICE_CONTRACT.key, VOICE_KEY)
        self.assertEqual(service.config["bot_token_ref"], "credential:NTK_DISCORD_BOT_TOKEN")
        self.assertEqual(await service.status(), {
            "session_id": None, "state": "inactive", "reason": None, "cleanup_confirmed": True,
            "participant_count": 0, "observation_count": 0, "last_sequence": 0, "expired_count": 0,
            "discarded_segments": 0, "asr_model": "vosk-model-small-ja-0.22",
        })

    async def test_synthetic_pipe_requires_explicit_start_and_revoke_drains_owned_helper(self):
        _, package = self._catalog()
        service, _ = self._service(package)
        self.addAsyncCleanup(service.stop)

        async def check_node():
            return None

        async def spawn_fixture():
            return await asyncio.create_subprocess_exec(
                sys.executable, "-u", str(_HELPER), "normal", stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=131072,
            )

        service._check_node = check_node
        from nymph_toolkit_discord_voice import _audio
        service.processor_factory = lambda path: _Processor(_audio)
        service.spawn = spawn_fixture
        await service.start()
        self.assertEqual(len(service.history), 0)
        self.assertEqual((await service.status())["state"], "inactive")

        consent = {"notice_ref": "synthetic fixture", "participants": {"300": "synthetic audio"},
                   "retention_seconds": 30}
        started = await service.start_session("zip-session", consent)
        self.assertEqual(started["state"], "listening")
        async with asyncio.timeout(10):
            while True:
                page = await service.read("zip-session")
                if page["observations"]:
                    break
                await asyncio.sleep(.01)
        item, = page["observations"]
        self.assertEqual((item["source_kind"], item["user_id"], item["guild_id"], item["voice_channel_id"]),
                         ("observed", "300", "100", "200"))
        self.assertEqual(item["asr"]["text"], "猫")

        stopped = await service.revoke("zip-session", "300")
        self.assertEqual((stopped["reason"], stopped["cleanup_confirmed"]), ("revoked", True))
        self.assertEqual((await service.read("zip-session"))["observations"], [])
        self.assertEqual(service.current.permission, {})
        self.assertIsNotNone(service.current.process.returncode)

    def test_catalog_plan_accepts_local_and_process_placements(self):
        for placement in (Placement.LOCAL, Placement.PROCESS):
            with self.subTest(placement=placement):
                catalog, _ = self._catalog()
                root = catalog.root
                (root / "ntk.toml").write_text(f'''schema_version = 1

[adapters.voice]
package = "ntk.discord_voice"
source = "official"
version = "1.19.0"
placement = "{placement.value}"

[adapters.voice.config]
node_executable = "{sys.executable.replace(chr(92), '/') }"
node_modules_path = "{str(root).replace(chr(92), '/') }"
model_path = "{str(root).replace(chr(92), '/') }"
guild_id = "100"
voice_channel_id = "200"
bot_token_ref = "credential:NTK_DISCORD_BOT_TOKEN"
''', encoding="utf-8")
                with patch("nymph_toolkit.adapter_packages._plan.version", return_value="0.3.45"):
                    plan = plan_configuration(catalog)
                adapter, = plan.adapters
                self.assertEqual(adapter.placement, placement)
                self.assertEqual(adapter.contracts, (VOICE_CONTRACT,))

    async def test_credential_ref_uses_public_lookup_and_never_puts_secret_in_argv(self):
        _, package = self._catalog()
        service, _ = self._service(package)
        from nymph_toolkit_discord_voice import _credentials

        captured = {}
        async def create(*args, **kwargs):
            captured.update(args=args, **kwargs)
            return "fixture-process"

        environment = {"PATH": os.environ.get("PATH", ""), "NTK_DISCORD_BOT_TOKEN": "private-token",
                       "OTHER_SECRET": "unrelated-secret", "NODE_OPTIONS": "unrelated-option"}
        with patch.dict(os.environ, environment, clear=True), \
                patch.object(_credentials, "lookup_credential_reference", return_value="private-token") as lookup, \
                patch("asyncio.create_subprocess_exec", new=create):
            result = await service.spawn()
        self.assertEqual(result, "fixture-process")
        lookup.assert_called_once_with("credential:NTK_DISCORD_BOT_TOKEN")
        self.assertNotIn("private-token", repr(captured["args"]))
        self.assertEqual(captured["env"]["NTK_DISCORD_TOKEN"], "private-token")
        self.assertNotIn("OTHER_SECRET", captured["env"])
        self.assertNotIn("NODE_OPTIONS", captured["env"])
        self.assertNotIn("NTK_DISCORD_BOT_TOKEN", captured["env"])
        self.assertNotIn("private-token", repr(service.config))

    def test_package_owned_model_setup_verifies_archive_and_reuses_verified_directory(self):
        _, package = self._catalog()
        self._service(package)
        from nymph_toolkit_discord_voice import _model_files, prepare_model

        payload = b"synthetic model bytes"
        archive_buffer = io.BytesIO()
        with ZipFile(archive_buffer, "w") as archive:
            archive.writestr("fixture-model/data.bin", payload)
        encoded = archive_buffer.getvalue()
        fixture_manifest = {
            "model_id": "fixture-model", "source": "https://models.invalid/fixture.zip",
            "archive_bytes": len(encoded), "archive_sha256": sha256(encoded).hexdigest(),
            "files": {"data.bin": {"bytes": len(payload), "sha256": sha256(payload).hexdigest()}},
        }
        manifest_path = self.root / "fixture-model-files.json"
        manifest_path.write_text(json.dumps(fixture_manifest), encoding="utf-8")
        destination = self.root / "model" / "fixture-model"
        with patch.object(prepare_model, "MANIFEST", manifest_path), \
                patch.object(_model_files, "MANIFEST", manifest_path), \
                patch.object(prepare_model.urllib.request, "urlopen", return_value=io.BytesIO(encoded)) as download:
            self.assertEqual(prepare_model.prepare(destination), destination)
            self.assertEqual((destination / "data.bin").read_bytes(), payload)
            self.assertEqual(prepare_model.prepare(destination), destination)
        download.assert_called_once()

    def test_model_setup_rejects_an_unlisted_archive_member(self):
        _, package = self._catalog()
        self._service(package)
        from nymph_toolkit_discord_voice import _model_files, prepare_model

        payload = b"fixture"
        archive_buffer = io.BytesIO()
        with ZipFile(archive_buffer, "w") as archive:
            archive.writestr("fixture-model/data.bin", payload)
            archive.writestr("fixture-model/extra.bin", b"extra")
        encoded = archive_buffer.getvalue()
        fixture_manifest = {
            "model_id": "fixture-model", "source": "https://models.invalid/fixture.zip",
            "archive_bytes": len(encoded), "archive_sha256": sha256(encoded).hexdigest(),
            "files": {"data.bin": {"bytes": len(payload), "sha256": sha256(payload).hexdigest()}},
        }
        manifest_path = self.root / "fixture-model-files.json"
        manifest_path.write_text(json.dumps(fixture_manifest), encoding="utf-8")
        destination = self.root / "model" / "fixture-model"
        with patch.object(prepare_model, "MANIFEST", manifest_path), \
                patch.object(_model_files, "MANIFEST", manifest_path), \
                patch.object(prepare_model.urllib.request, "urlopen", return_value=io.BytesIO(encoded)):
            with self.assertRaisesRegex(ValueError, "Unexpected model archive member"):
                prepare_model.prepare(destination)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
