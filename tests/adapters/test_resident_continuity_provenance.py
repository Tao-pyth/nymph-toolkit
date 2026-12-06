"""Validate the resident harness import and distribution provenance rules."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import ExitStack
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path, PurePosixPath
import sys
from tarfile import TarInfo, open as open_tar
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
SPEC = spec_from_file_location("resident_continuity_validator", ROOT / "tools/validate_resident_continuity.py")
VALIDATOR = module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class _Distribution:
    def __init__(self, root, members):
        self.root = root
        self.files = [PurePosixPath(name) for name in members]

    def locate_file(self, name):
        return self.root / str(name)


class ResidentContinuityProvenanceTests(TestCase):
    def _artifacts(self, directory, *, source_override=None, stale_installed=False):
        directory = Path(directory)
        installed_root = directory / "site-packages/nymph_toolkit"
        installed_root.mkdir(parents=True)
        package_files = {
            "nymph_toolkit/__init__.py": b"# installed wheel\n",
            "nymph_toolkit/core.py": b"VERSION = 'wheel'\n",
        }
        for name, content in package_files.items():
            target = directory / "site-packages" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        members = set(package_files)
        if stale_installed:
            stale = directory / "site-packages/nymph_toolkit/stale.py"
            stale.write_bytes(b"STALE = True\n")

        wheel = directory / "nymph_toolkit-1.18.0-py3-none-any.whl"
        with ZipFile(wheel, "w") as archive:
            archive.writestr("nymph_toolkit-1.18.0.dist-info/METADATA", "Name: nymph-toolkit\nVersion: 1.18.0\n")
            for name, content in package_files.items():
                archive.writestr(name, content)

        sdist = directory / "nymph_toolkit-1.18.0.tar.gz"
        prefix = "nymph_toolkit-1.18.0/"
        with open_tar(sdist, "w:gz") as archive:
            def add(name, content):
                info = TarInfo(name)
                info.size = len(content)
                archive.addfile(info, BytesIO(content))
            add(prefix + "PKG-INFO", b"Name: nymph-toolkit\nVersion: 1.18.0\n")
            for name, content in package_files.items():
                if source_override and name == "nymph_toolkit/core.py":
                    content = source_override
                add(prefix + "src/" + name, content)
            add(prefix + "tools/validate_resident_continuity.py", (ROOT / "tools/validate_resident_continuity.py").read_bytes())
        return wheel, sdist, installed_root, members

    def _verify(self, wheel, sdist, installed_root, members, *, imported_root=None, extra_metadata_members=()):
        fake_distribution = _Distribution(installed_root.parent, set(members) | set(extra_metadata_members))
        args = SimpleNamespace(wheel=wheel, sdist=sdist)
        identities = VALIDATOR._artifact_inputs(args)
        import nymph_toolkit
        imported_file = Path(imported_root or installed_root / "__init__.py")
        with ExitStack() as stack:
            stack.enter_context(patch.object(nymph_toolkit, "__file__", str(imported_file)))
            for name, module in tuple(sys.modules.items()):
                if name.startswith("nymph_toolkit.") and getattr(module, "__file__", None):
                    stack.enter_context(patch.object(module, "__file__", str(installed_root / "core.py")))
            stack.enter_context(patch.object(VALIDATOR, "distribution", return_value=fake_distribution))
            stack.enter_context(patch.object(VALIDATOR, "version", return_value="1.18.0"))
            return VALIDATOR._verify_artifacts(args, identities)

    def test_wheel_sdist_and_installed_package_are_bound(self):
        with TemporaryDirectory() as directory:
            wheel, sdist, installed_root, members = self._artifacts(directory)
            result = self._verify(wheel, sdist, installed_root, members)
        self.assertEqual(result["package_version"], "1.18.0")
        self.assertEqual(len(result["wheel_sha256"]), 64)
        self.assertEqual(len(result["sdist_sha256"]), 64)

    def test_mismatched_sdist_package_is_rejected(self):
        with TemporaryDirectory() as directory:
            wheel, sdist, installed_root, members = self._artifacts(directory, source_override=b"VERSION = 'sdist'\n")
            with self.assertRaisesRegex(RuntimeError, "source package differs"):
                self._verify(wheel, sdist, installed_root, members)

    def test_import_outside_installed_distribution_is_rejected(self):
        with TemporaryDirectory() as directory:
            wheel, sdist, installed_root, members = self._artifacts(directory)
            outside = Path(directory) / "other/nymph_toolkit/__init__.py"
            with self.assertRaisesRegex(RuntimeError, "does not resolve to the installed distribution"):
                self._verify(wheel, sdist, installed_root, members, imported_root=outside)

    def test_stale_installed_package_member_is_rejected(self):
        with TemporaryDirectory() as directory:
            wheel, sdist, installed_root, members = self._artifacts(directory, stale_installed=True)
            with self.assertRaisesRegex(RuntimeError, "On-disk installed package file set differs"):
                self._verify(wheel, sdist, installed_root, members)

    def test_generated_bytecode_entries_in_distribution_metadata_are_ignored(self):
        with TemporaryDirectory() as directory:
            wheel, sdist, installed_root, members = self._artifacts(directory)
            result = self._verify(
                wheel, sdist, installed_root, members,
                extra_metadata_members={
                    "nymph_toolkit/__pycache__/core.cpython-312.pyc",
                    "nymph_toolkit/core.pyc",
                    "nymph_toolkit/core.pyo",
                },
            )
        self.assertEqual(result["package_version"], "1.18.0")

    def test_24_hour_profile_requires_exact_interval_and_artifacts(self):
        with self.assertRaisesRegex(ValueError, "exactly 1440"):
            VALIDATOR._measurement_mode(86400, 120, Path("x.whl"), Path("x.tar.gz"))
        with self.assertRaisesRegex(ValueError, "requires --wheel and --sdist"):
            VALIDATOR._measurement_mode(86400, 60, None, None)
        self.assertEqual(VALIDATOR._measurement_mode(86400, 60, Path("x.whl"), Path("x.tar.gz")), "24h")


class ResidentContinuityDeadlineTests(IsolatedAsyncioTestCase):
    async def test_wait_rechecks_deadline_after_early_timer_wakeup(self):
        clock = SimpleNamespace(value=0.0)
        delays = []

        async def early_sleep(delay):
            delays.append(delay)
            clock.value += delay - 0.25 if len(delays) == 1 else delay + 0.01

        loop = SimpleNamespace(time=lambda: clock.value)
        await VALIDATOR._wait_until_monotonic(loop, 6.0, sleep=early_sleep)

        self.assertEqual(len(delays), 2)
        self.assertGreaterEqual(loop.time(), 6.0)


if __name__ == "__main__":
    import unittest
    unittest.main()
