"""Load an explicitly selected factory from the Runtime's private staging directory."""

# SPDX-License-Identifier: Apache-2.0
from importlib import import_module
from importlib.machinery import PathFinder
from importlib.util import module_from_spec
from pathlib import Path
import sys

from nymph_toolkit.adapter_support import credential_reference_name, default_credentials_file
from nymph_toolkit.contracts import ModuleContextProtocol, RuntimeService
from nymph_toolkit.contracts.diagnostics import CredentialField


def _belongs(module, source):
    origin = getattr(getattr(module, "__spec__", None), "origin", None)
    return type(origin) is str and Path(origin).resolve().is_relative_to(source)


def remove_modules(top, source):
    for name, module in tuple(sys.modules.items()):
        if (name == top or name.startswith(top + ".")) and _belongs(module, source):
            sys.modules.pop(name, None)


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    source = Path(config["source_directory"]).resolve(strict=True)
    path, name = config["factory"].split(":")
    top = path.partition(".")[0]
    present = sys.modules.get(top)
    if present is None:
        if top in sys.stdlib_module_names or PathFinder.find_spec(top) is not None:
            raise ImportError("A selected adapter import name already exists")
        spec = PathFinder.find_spec(top, [str(source)])
        if spec is None or spec.loader is None or not Path(spec.origin).resolve().is_relative_to(source):
            raise ImportError("The selected adapter requires a source file or regular Python package")
        present = module_from_spec(spec)
        sys.modules[top] = present
        try:
            spec.loader.exec_module(present)
        except BaseException:
            remove_modules(top, source)
            raise
    if not _belongs(present, source):
        raise ImportError("A selected adapter cannot replace a loaded module")
    module = present if path == top else import_module(path)
    if not _belongs(module, source):
        raise ImportError("The selected factory is outside its source directory")
    return getattr(module, name)(context, config["settings"])


def management_fields(config):
    """Describe selected ZIP credentials from its manifest without importing its factory."""
    if type(config) is not dict:
        return ()
    manifest = config.get("manifest_config", {})
    settings = config.get("settings", {})
    if type(manifest) is not dict or type(settings) is not dict:
        raise ValueError("Invalid adapter package management configuration")
    fields = []
    for name, declaration in manifest.items():
        if type(declaration) is not dict or declaration.get("type") != "credential_ref":
            continue
        label = declaration.get("label")
        reference = settings.get(name)
        if label is None or reference is None:
            continue
        key = credential_reference_name(reference)
        fields.append(CredentialField(name, label, default_credentials_file(), key))
    if len(fields) > 16:
        raise ValueError("An adapter package declares too many management fields")
    return tuple(fields)


factory.management_fields = management_fields
