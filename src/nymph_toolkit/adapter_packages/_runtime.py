"""Start a frozen adapter composition and persist only a verified successful selection."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from importlib.machinery import PathFinder
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

from nymph_toolkit.adapters._interaction import settled
from nymph_toolkit.contracts import ModuleAdvertisement, ModuleKind, ModuleSpec, RuntimeState
from nymph_toolkit.core import HybridGroup, Runtime
from nymph_toolkit.diagnostics import BrowserLauncher
from nymph_toolkit.resident import ResidentHost
from nymph_toolkit.resident._lease import ResidentBusy, acquire_lease
from ._archive import _inside, extract_selected
from ._loader import remove_modules
from ._plan import AdapterPlan, AdapterPlanError, plan_configuration


@dataclass(frozen=True)
class ComposedRuntime:
    """Group, Runtime and validated plan available during an active composition."""
    group: HybridGroup
    runtime: Runtime
    plan: AdapterPlan


@contextmanager
def _claim(root):
    path = _inside(root / ".ntk-start.lock", root)
    if os.name == "nt":
        try:
            handle = acquire_lease(path)
        except ResidentBusy as error:
            raise AdapterPlanError("busy", "This adapter configuration is already running") from error
        with handle:
            yield
    else:
        import fcntl

        with path.open("a+b") as handle:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise AdapterPlanError("busy", "This adapter configuration is already running") from error
            yield


def _check_import_names(plan):
    declared = {}
    for item in plan.adapters:
        top = item.package.manifest.factory.partition(":")[0].partition(".")[0]
        if declared.setdefault(top, item.package.sha256) != item.package.sha256:
            raise AdapterPlanError("namespace", f"Conflicting selected adapter import name: {top}")
        if top in sys.modules or top in sys.stdlib_module_names or PathFinder.find_spec(top) is not None:
            raise AdapterPlanError("namespace", f"Adapter import name already exists: {top}")
    return declared


def _register(group, plan, directory, run_id):
    sources = {}
    mounts = {}
    for item in plan.adapters:
        selected = item.package
        if selected.sha256 not in sources:
            stage = _inside(directory / selected.sha256, directory)
            extract_selected(selected, stage)
            sources[selected.sha256] = stage / "src"
        source = sources[selected.sha256]
        top = selected.manifest.factory.partition(":")[0].partition(".")[0]
        mounts[top] = source
        settings = item.factory_config()
        if item.is_desktop:
            settings["run_id"] = run_id
        group.register_module(
            ModuleSpec(item.module_id, ModuleKind.ADAPTER, item.dependencies),
            ModuleAdvertisement(item.module_id, selected.manifest.version, item.contracts),
            "nymph_toolkit.adapter_packages._loader:factory",
            {"source_directory": str(source), "factory": selected.manifest.factory,
             "settings": settings},
            item.placement,
        )
    return mounts


def _write_lock(root, encoded):
    temporary = None
    try:
        with NamedTemporaryFile(dir=root, prefix=".ntk-lock-", delete=False) as file:
            temporary = Path(file.name)
            file.write(encoded)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(root / "ntk.lock")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def _stage(catalog, group_factory, last_successful):
    catalog.root.mkdir(parents=True, exist_ok=True)
    with _claim(catalog.root):
        group = group_factory()
        if not isinstance(group, HybridGroup):
            raise TypeError("An adapter configuration requires a fresh HybridGroup")
        existing = tuple(service.advertisement for service in group.modules.values())
        plan = plan_configuration(catalog, existing=existing, last_successful=last_successful)
        _check_import_names(plan)
        runs = _inside(catalog.root / "adapters" / "runs", catalog.root)
        runs.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="selected-", dir=runs) as temporary:
            directory = _inside(Path(temporary), runs)
            loaded = {}
            try:
                yield group, plan, directory, loaded
            finally:
                for name, source in loaded.items():
                    remove_modules(name, source)


@asynccontextmanager
async def start_configuration(catalog, group_factory, *, last_successful=False):
    """Yield a running composition and commit its selection only after startup."""
    with _stage(catalog, group_factory, last_successful) as (group, plan, directory, loaded):
        loaded.update(_register(group, plan, directory, uuid4().hex))
        runtime = Runtime(group)
        try:
            await runtime.start()
            if not last_successful:
                _write_lock(catalog.root, plan.lock_bytes())
            yield ComposedRuntime(group, runtime, plan)
        finally:
            if runtime.state not in (RuntimeState.NEW, RuntimeState.FAILED):
                await settled(asyncio.create_task(runtime.stop()))


@asynccontextmanager
async def start_resident_configuration(catalog, group_factory, *, owner_id, state_directory,
                                       queries=None, acknowledge=None, last_successful=False):
    """Yield one ResidentHost-owned launcher for the full lifetime of its selected ZIPs."""
    with _stage(catalog, group_factory, last_successful) as (group, plan, directory, loaded):
        def launch():
            launcher = BrowserLauncher(group, owner_id=owner_id, queries=queries, reconnectable=True)
            loaded.update(_register(group, plan, directory, launcher.diagnostics.run_id))
            return launcher

        async with ResidentHost(state_directory, launch) as host:
            launcher = await host.start(acknowledge=acknowledge)
            if not last_successful:
                _write_lock(catalog.root, plan.lock_bytes())
            yield launcher
