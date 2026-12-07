"""Exercise the official input candidate ZIP without external network access."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
from datetime import timedelta
from importlib.metadata import PackageNotFoundError
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.adapter_packages import (
    AdapterCatalog, AdapterPlanError, Environment, plan_configuration, start_configuration,
)
from nymph_toolkit.adapter_packages._loader import factory as package_factory, management_fields, remove_modules
from nymph_toolkit.adapter_support import lookup_credential_reference
from nymph_toolkit.adapters import input_candidate as legacy_input_candidate
from nymph_toolkit.contracts.diagnostics import CredentialField
from nymph_toolkit.contracts import HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
from nymph_toolkit.contracts.input_candidate import (
    INPUT_CANDIDATE_CONTRACT, INPUT_CANDIDATE_KEY, INPUT_LEDGER_CONTRACT, INPUT_LEDGER_KEY,
)
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime
from nymph_toolkit.diagnostics._launcher import _adapter_management
from tests.adapters.test_input_candidate import Context
from tests.adapters.test_input_responses import _Transport, _body, _structured
from examples.input_candidate_demo import request, settings
from tools.build_adapter_zip import build_adapter

_TOP = "nymph_toolkit_input_candidate"
_PACKAGE = Path(__file__).resolve().parents[2] / "packages" / "input-candidate"
_ENVIRONMENT = Environment("1.18.0", "3.12", sys.platform)


class InputCandidateZipTests(unittest.IsolatedAsyncioTestCase):
    def _archive(self, directory):
        candidate_archive = os.environ.get("NTK_TEST_INPUT_CANDIDATE_ZIP")
        return (Path(candidate_archive) if candidate_archive is not None else
                build_adapter(_PACKAGE, Path(directory).resolve() / "out"))

    def _catalog(self, directory):
        root = Path(directory).resolve() / "config"
        catalog = AdapterCatalog(root, environment=_ENVIRONMENT)
        archive = self._archive(directory)
        catalog.inbox.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive, catalog.inbox / archive.name)
        installed, rejected = catalog.refresh()
        self.assertEqual(rejected, ())
        package, = installed
        return catalog, package

    async def _service(self, package, settings):
        service = package_factory(Context(), {
            "source_directory": str(package.source_directory),
            "factory": package.manifest.factory,
            "settings": settings,
        })
        await service.start()

        async def cleanup():
            await service.stop()
            remove_modules(_TOP, package.source_directory)

        self.addAsyncCleanup(cleanup)
        return service, sys.modules[_TOP]

    async def test_zip_defaults_and_mock_ai_use_prepare_contract(self):
        with TemporaryDirectory() as directory:
            _, package = self._catalog(directory)
            defaults, _ = await self._service(package, {
                "method": "defaults", "configuration_version": 1, "enable_ai": False,
                "defaults": {"conversation": {"kind": "experience", "source_kind": "observed"}},
            })
            ready = await defaults.prepare(request("conversation"))
            self.assertEqual(ready["status"], "ready")
            self.assertEqual(ready["record"]["record_id"], "sample-conversation")
            self.assertEqual(ready["provenance"]["kind"], "explicit")

            mock, _ = await self._service(package, {
                "method": "mock_ai", "configuration_version": 1, "enable_ai": False,
                "model_id": "fixture-model", "operation": "summarize", "timeout": 1,
                "response": {"content": "要約済み", "kind": "experience", "source_kind": "observed"},
            })
            asked = await mock.prepare(request("conversation", explicit=False))
            self.assertEqual(asked["status"], "needs_input")
            self.assertEqual(asked["proposals"], {"kind": "experience", "source_kind": "observed"})
            ready = await mock.prepare(request("conversation"))
            self.assertEqual(ready["status"], "ready")
            self.assertEqual(ready["record"]["content"], "要約済み")
            self.assertEqual(ready["provenance"]["content"], "ai")

    async def test_defaults_object_is_conditionally_required_and_may_be_empty(self):
        with TemporaryDirectory() as directory:
            _, package = self._catalog(directory)
            try:
                with self.assertRaisesRegex(ValueError, "defaults requires per-input-type labels"):
                    await self._service(package, {
                        "method": "defaults", "configuration_version": 1, "enable_ai": False,
                    })
            finally:
                remove_modules(_TOP, package.source_directory)

            service, _ = await self._service(package, {
                "method": "defaults", "configuration_version": 1, "enable_ai": False,
                "defaults": {},
            })
            supplied = request("conversation")
            prepared = await service.prepare(supplied)
            self.assertEqual(prepared["status"], "ready")
            self.assertEqual(prepared["record"]["kind"], supplied["fields"]["kind"])
            self.assertEqual(prepared["record"]["source_kind"], supplied["fields"]["source_kind"])
            self.assertEqual(prepared["record"]["occurred_at"], supplied["fields"]["occurred_at"])
            self.assertEqual(prepared["provenance"]["kind"], "explicit")
            self.assertEqual(prepared["provenance"]["source_kind"], "explicit")

    async def test_responses_requires_permission_and_uses_only_local_fixture(self):
        with TemporaryDirectory() as directory:
            _, package = self._catalog(directory)
            service, module = await self._service(package, {
                "method": "ai", "configuration_version": 1, "enable_ai": True,
                "model_id": "fixture-model", "operation": "extract",
                "api_key_ref": "credential:OPENAI_API_KEY",
            })
            invalid_permissions = (
                ("missing", None),
                ("wrong_destination", {"destination": "codex", "fields": ["content"]}),
                ("extra_field", {"destination": "responses", "fields": ["content", "source"]}),
                ("extra_key", {"destination": "responses", "fields": ["content"], "purpose": "fixture"}),
            )
            for name, permission in invalid_permissions:
                with self.subTest(permission=name):
                    denied = request("conversation")
                    if permission is None:
                        denied.pop("permission")
                    else:
                        denied["permission"] = permission
                    with patch.object(module, "lookup_credential_reference") as secret, patch.object(
                        module, "prepare_with_responses",
                    ) as backend:
                        result = await service.prepare(denied)
                        self.assertEqual(result["code"], "send_not_permitted")
                        secret.assert_not_called()
                        backend.assert_not_called()

            transport = _Transport(_body(json.dumps(_structured(content="確認済み"))))
            prepare = module.prepare_with_responses

            async def local_backend(**kwargs):
                return await prepare(**kwargs, client_factory=transport.client)

            value = request("conversation")
            value["record_id"] = "record-id-sentinel-27f"
            value["input"]["source"] = "source-sentinel-71b"
            value["input"]["acquisition"] = "acquisition-sentinel-836"
            value["fields"]["occurred_at"] = "2098-12-31T23:59:59+00:00"
            value["permission"] = {"destination": "responses", "fields": ["content"]}
            with patch.object(module, "lookup_credential_reference", return_value="fixture-secret") as secret, \
                    patch.object(module, "prepare_with_responses", side_effect=local_backend):
                result = await service.prepare(value)
            self.assertEqual(result["status"], "ready")
            self.assertEqual(result["record"]["content"], "確認済み")
            secret.assert_called_once()
            self.assertNotIn("fixture-secret", repr(result))
            self.assertEqual(len(transport.calls), 1)
            method, url, message = transport.calls[0]
            self.assertEqual((method, url), ("POST", "https://api.openai.com/v1/responses"))
            self.assertEqual(message["headers"]["Authorization"], "Bearer fixture-secret")
            payload = message["json"]
            self.assertEqual(set(payload), {"model", "instructions", "input", "store", "stream", "tools", "text"})
            self.assertEqual(payload["input"], value["input"]["content"])
            self.assertFalse(payload["store"])
            serialized_payload = json.dumps(payload, ensure_ascii=False)
            for sentinel in (
                "record-id-sentinel-27f", "source-sentinel-71b", "acquisition-sentinel-836",
                "2098-12-31T23:59:59+00:00",
            ):
                self.assertNotIn(sentinel, serialized_payload)
            self.assertEqual(transport.released, ["response", "client"])

    def test_httpx_requirement_is_conditional_and_checked_during_planning(self):
        with TemporaryDirectory() as directory:
            catalog, _ = self._catalog(directory)
            config = catalog.root / "ntk.toml"
            config.write_text('''schema_version = 1

[adapters.prepare]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "local"

[adapters.prepare.config]
method = "ai"
configuration_version = 1
enable_ai = true
model_id = "fixture-model"
operation = "extract"
api_key_ref = "credential:OPENAI_API_KEY"
''', encoding="utf-8")

            missing_dependency_cases = (
                ("missing", {"side_effect": PackageNotFoundError}),
                ("wrong_version", {"return_value": "0.28.0"}),
            )
            for name, patch_kwargs in missing_dependency_cases:
                with self.subTest(dependency=name), patch(
                    "nymph_toolkit.adapter_packages._plan.version", **patch_kwargs,
                ):
                    with self.assertRaises(AdapterPlanError) as failure:
                        plan_configuration(catalog)
                    self.assertEqual(failure.exception.code, "python_dependency")
                    self.assertIn("httpx==0.28.1", str(failure.exception))

            with patch("nymph_toolkit.adapter_packages._plan.version", return_value="0.28.1"):
                self.assertEqual(plan_configuration(catalog).adapters[0].module_id, "prepare")

            config.write_text('''schema_version = 1

[adapters.prepare]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "local"

[adapters.prepare.config]
method = "defaults"
configuration_version = 1
enable_ai = false
''', encoding="utf-8")
            with patch(
                "nymph_toolkit.adapter_packages._plan.version",
                side_effect=AssertionError("unexpected lookup"),
            ):
                self.assertEqual(plan_configuration(catalog).adapters[0].module_id, "prepare")

    async def test_legacy_ai_settings_are_manually_mapped_to_zip_settings(self):
        with TemporaryDirectory() as directory:
            _, package = self._catalog(directory)
            legacy_config = {
                "method": "ai", "configuration_version": 1, "provider": "responses",
                "model_id": "fixture-model", "operation": "extract", "timeout": 1,
            }
            zip_config = {
                "method": "ai", "configuration_version": 1, "enable_ai": True,
                "model_id": "fixture-model", "operation": "extract", "timeout": 1,
                "api_key_ref": "credential:OPENAI_API_KEY",
            }

            async def local_backend(*, content, operation, model_id, key):
                self.assertEqual((content, operation, model_id, key),
                                 (request("document")["input"]["content"], "extract", "fixture-model", "fixture-secret"))
                return {"content": "移行後の要約", "kind": "knowledge", "source_kind": "reported"}

            supplied = request("document")
            supplied["permission"] = {"destination": "responses", "fields": ["content"]}
            legacy = legacy_input_candidate.factory(Context(), legacy_config)
            await legacy.start()
            try:
                with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-secret"}), patch.object(
                    legacy_input_candidate, "prepare_with_responses", new=local_backend,
                ):
                    old_result = await legacy.prepare(supplied)
            finally:
                await legacy.stop()

            migrated, module = await self._service(package, zip_config)
            with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-secret"}), patch.object(
                module, "prepare_with_responses", new=local_backend,
            ):
                new_result = await migrated.prepare(supplied)

            self.assertEqual(new_result, old_result)
            for result in (old_result, new_result):
                self.assertEqual(result["status"], "ready")
                self.assertEqual(result["record"]["content"], "移行後の要約")
                self.assertEqual(result["model_id"], "fixture-model")

    def test_management_fields_come_from_manifest_without_factory_import(self):
        self.assertNotIn(_TOP, sys.modules)

    def test_zip_is_compatible_with_both_ntk_versions_on_supported_platforms(self):
        with TemporaryDirectory() as directory:
            archive = self._archive(directory)
            for version in ("1.18.0", "1.19.0"):
                for platform in ("win32", "linux"):
                    with self.subTest(version=version, platform=platform):
                        root = Path(directory).resolve() / f"{version}-{platform}"
                        catalog = AdapterCatalog(root, environment=Environment(version, "3.12", platform))
                        catalog.inbox.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(archive, catalog.inbox / archive.name)
                        installed, rejected = catalog.refresh()
                        self.assertEqual(rejected, ())
                        self.assertEqual(len(installed), 1)

    async def test_zip_preparation_uses_existing_candidate_ledger_and_memory(self):
        for placement in (Placement.LOCAL, Placement.PROCESS):
            with self.subTest(placement=placement), TemporaryDirectory() as directory:
                catalog, _ = self._catalog(directory)
                (catalog.root / "ntk.toml").write_text(f'''schema_version = 1

[adapters.prepare]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "{placement.value}"

[adapters.prepare.config]
method = "defaults"
configuration_version = 1
enable_ai = false
defaults = {{ document = {{ kind = "knowledge", source_kind = "reported" }}, web = {{ kind = "knowledge", source_kind = "reported" }}, conversation = {{ kind = "experience", source_kind = "observed" }} }}
''', encoding="utf-8")

                def group_factory():
                    root = catalog.root
                    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
                        root / "core", root / "archive", retention=timedelta(days=1), batch_size=16,
                        flush_interval=.05,
                    ))
                    group.register_module(
                        ModuleSpec("memory", ModuleKind.SUBSYSTEM),
                        ModuleAdvertisement("memory", "1.18.0", (MEMORY_CONTRACT,)),
                        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "memory.db")}, placement,
                    )
                    group.register_module(
                        ModuleSpec("ledger", ModuleKind.ADAPTER, ("prepare", "memory")),
                        ModuleAdvertisement("ledger", "1.17.0", (INPUT_LEDGER_CONTRACT,)),
                        "nymph_toolkit.adapters.input_candidate:ledger_factory",
                        {"path": str(root / "candidate.db"), "preparation_module_id": "prepare",
                         "memory_module_id": "memory", "ttl_seconds": 300}, placement,
                    )
                    group.register_module(
                        ModuleSpec("requester", ModuleKind.SUBSYSTEM, ("prepare", "ledger", "memory")),
                        ModuleAdvertisement("requester", "1.0.0"),
                        "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
                    )
                    return group

                async with start_configuration(catalog, group_factory) as active:
                    client = active.group.client("requester")
                    await client.bind(INPUT_LEDGER_KEY, "ledger", timeout=5)
                    await client.bind(MEMORY_KEY, "memory", timeout=5)
                    supplied = request("document")
                    staged = await client.invoke(INPUT_LEDGER_KEY, "stage", "zip-candidate", supplied, timeout=10)
                    self.assertEqual((staged["status"], staged["method_id"]), ("staged", "defaults"))
                    self.assertEqual(staged["source"], supplied["input"]["source"])
                    self.assertEqual(staged["record"]["record_id"], supplied["record_id"])
                    absent = await client.invoke(MEMORY_KEY, "get", supplied["record_id"], timeout=5)
                    self.assertEqual(absent.code, "memory.not_found")
                    adopted = await client.invoke(INPUT_LEDGER_KEY, "adopt", "zip-candidate", timeout=10)
                    self.assertEqual(adopted["status"], "adopted")
                    saved = await client.invoke(MEMORY_KEY, "get", supplied["record_id"], timeout=5)
                    self.assertEqual(saved["content"], staged["record"]["content"])
                    self.assertEqual(adopted["memory"]["sequence"], saved["sequence"])
        fields = management_fields({
            "manifest_config": {
                "api_key_ref": {"type": "credential_ref", "label": "OpenAI API key"},
                "defaults": {"type": "json"},
            },
            "settings": {"api_key_ref": "credential:OPENAI_API_KEY"},
        })
        field, = fields
        self.assertIs(type(field), CredentialField)
        self.assertEqual((field.id, field.key, field.label), ("api_key_ref", "OPENAI_API_KEY", "OpenAI API key"))
        self.assertTrue(field.file.is_absolute())
        self.assertNotIn(_TOP, sys.modules)

    async def test_direct_wheel_configuration_migrates_without_replacing_ledger_database(self):
        with TemporaryDirectory() as directory:
            catalog, _ = self._catalog(directory)
            root = catalog.root
            candidate_id = "wheel-to-zip-candidate"
            placement = Placement.LOCAL

            def group_factory(*, legacy_prepare):
                group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
                    root / "core", root / "archive", retention=timedelta(days=1), batch_size=16,
                    flush_interval=.05,
                ))
                group.register_module(
                    ModuleSpec("memory", ModuleKind.SUBSYSTEM),
                    ModuleAdvertisement("memory", "1.18.0", (MEMORY_CONTRACT,)),
                    "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "memory.db")}, placement,
                )
                if legacy_prepare:
                    group.register_module(
                        ModuleSpec("prepare", ModuleKind.ADAPTER),
                        ModuleAdvertisement("prepare", "1.18.0", (INPUT_CANDIDATE_CONTRACT,)),
                        "nymph_toolkit.adapters.input_candidate:factory", settings("defaults"), placement,
                    )
                group.register_module(
                    ModuleSpec("ledger", ModuleKind.ADAPTER, ("prepare", "memory")),
                    ModuleAdvertisement("ledger", "1.18.0", (INPUT_LEDGER_CONTRACT,)),
                    "nymph_toolkit.adapters.input_candidate:ledger_factory",
                    {"path": str(root / "candidate.db"), "preparation_module_id": "prepare",
                     "memory_module_id": "memory", "ttl_seconds": 300}, placement,
                )
                group.register_module(
                    ModuleSpec("requester", ModuleKind.SUBSYSTEM, ("prepare", "ledger", "memory")),
                    ModuleAdvertisement("requester", "1.0.0"),
                    "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
                )
                return group

            legacy_group = group_factory(legacy_prepare=True)
            legacy = Runtime(legacy_group)
            await legacy.start()
            try:
                client = legacy_group.client("requester")
                await client.bind(INPUT_CANDIDATE_KEY, "prepare", timeout=5)
                await client.bind(INPUT_LEDGER_KEY, "ledger", timeout=5)
                await client.bind(MEMORY_KEY, "memory", timeout=5)
                supplied = request("document")
                staged_before_migration = await client.invoke(
                    INPUT_LEDGER_KEY, "stage", candidate_id, supplied, timeout=10,
                )
                self.assertEqual(staged_before_migration["status"], "staged")
                self.assertTrue((root / "candidate.db").is_file())
                missing = await client.invoke(MEMORY_KEY, "get", supplied["record_id"], timeout=5)
                self.assertEqual(missing.code, "memory.not_found")
            finally:
                await legacy.stop()

            (root / "ntk.toml").write_text('''schema_version = 1

[adapters.prepare]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "local"

[adapters.prepare.config]
method = "defaults"
configuration_version = 1
enable_ai = false
defaults = { document = { kind = "knowledge", source_kind = "reported" }, web = { kind = "knowledge", source_kind = "reported" }, conversation = { kind = "experience", source_kind = "observed" } }
''', encoding="utf-8")

            async with start_configuration(catalog, lambda: group_factory(legacy_prepare=False)) as active:
                client = active.group.client("requester")
                await client.bind(INPUT_LEDGER_KEY, "ledger", timeout=5)
                await client.bind(MEMORY_KEY, "memory", timeout=5)
                restored = await client.invoke(INPUT_LEDGER_KEY, "get_candidate", candidate_id, timeout=10)
                self.assertEqual(restored["status"], "staged")
                self.assertEqual(restored["source"], staged_before_migration["source"])
                self.assertEqual(restored["record"], staged_before_migration["record"])
                adopted = await client.invoke(INPUT_LEDGER_KEY, "adopt", candidate_id, timeout=10)
                self.assertEqual(adopted["status"], "adopted")
                saved = await client.invoke(MEMORY_KEY, "get", request("document")["record_id"], timeout=5)
                self.assertEqual(saved["content"], restored["record"]["content"])

    async def test_selected_zip_exposes_manifest_credentials_in_the_browser_launcher(self):
        with TemporaryDirectory() as directory:
            catalog, _ = self._catalog(directory)
            (catalog.root / "ntk.toml").write_text('''schema_version = 1

[adapters.input_candidate]
package = "ntk.input_candidate"
source = "official"
version = "1.19.0"
placement = "local"

[adapters.input_candidate.config]
method = "ai"
configuration_version = 1
enable_ai = true
model_id = "fixture-model"
operation = "extract"
api_key_ref = "credential:OPENAI_API_KEY"
''', encoding="utf-8")

            def group_factory():
                root = catalog.root
                return HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), FileStore(
                    root / "core", root / "archive", retention=timedelta(days=1), batch_size=16,
                    flush_interval=.05,
                ))

            with patch("nymph_toolkit.adapter_packages._plan.version", return_value="0.28.1"):
                async with start_configuration(catalog, group_factory) as active:
                    management = _adapter_management(active.group)
                    field = management["input_candidate"]["api_key_ref"]
                    self.assertEqual((field["kind"], field["label"], field["key"]),
                                     ("credential", "OpenAI API key", "OPENAI_API_KEY"))
                    locked = json.loads((catalog.root / "ntk.lock").read_text(encoding="utf-8"))
                    self.assertEqual(locked["adapters"]["input_candidate"]["config"]["api_key_ref"],
                                     "credential:OPENAI_API_KEY")
                    self.assertNotIn("fixture-secret", repr(locked))

    def test_credential_reference_checks_environment_before_the_conf_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "credentials.conf"
            path.write_text(json.dumps({"OPENAI_API_KEY": "file-secret"}), encoding="utf-8")
            with patch.dict(os.environ, {"OPENAI_API_KEY": "environment-secret"}):
                self.assertEqual(lookup_credential_reference("credential:OPENAI_API_KEY", path),
                                 "environment-secret")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(lookup_credential_reference("credential:OPENAI_API_KEY", path), "file-secret")
            with self.assertRaises(ValueError):
                lookup_credential_reference("credential:bad-name", path)

    def test_zip_source_uses_no_private_contract_or_adapter_imports(self):
        for path in (_PACKAGE / "src").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("nymph_toolkit.contracts._memory_record", source)
            self.assertNotIn("nymph_toolkit.adapters", source)
            self.assertNotIn("_ledger", source)
