"""Bounded composition state and atomic file replacement."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import tomllib

from nymph_toolkit.resident._control import _retry_sharing_conflict
from ._manifest import VERSION, _match, _table
from ._release_index import _DIGEST, _FILE
from ._update_settings import _REPOSITORY

MAX_CONFIG_BYTES = 65536


def _snapshot(path):
    with path.open("rb") as source:
        encoded = source.read(MAX_CONFIG_BYTES + 1)
    if len(encoded) > MAX_CONFIG_BYTES:
        raise ValueError("Composition file exceeds 65536 bytes")
    return encoded


def read_configuration(root):
    encoded = _snapshot(root / "ntk.toml")
    return tomllib.loads(encoded.decode("utf-8")), sha256(encoded).hexdigest()


def _json_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Repeated field in composition state")
    return value


def read_state(path):
    return json.loads(_snapshot(path).decode("utf-8"), object_pairs_hook=_json_object)


def encode_state(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
    if len(encoded) > MAX_CONFIG_BYTES:
        raise ValueError("Composition state exceeds 65536 bytes")
    return encoded


def write_state(root, name, encoded):
    temporary = None
    try:
        with NamedTemporaryFile(dir=root, prefix=f".{name}-", delete=False) as file:
            temporary = Path(file.name)
            file.write(encoded)
            file.flush()
            os.fsync(file.fileno())
        _retry_sharing_conflict(temporary.replace, root / name)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class PreparedChoice:
    version: str
    sha256: str
    repository: str
    release: str


def release_origin(row):
    _table(row, {"repository", "release"}, set(), "Release origin")
    return (_match(row["repository"], _REPOSITORY, "prepared repository"),
            _match(row["release"], _FILE, "prepared Release tag"))


def read_prepared(root, config_digest):
    try:
        document = read_state(root / "ntk.pending")
    except FileNotFoundError:
        return {}
    _table(document, {"schema_version", "configuration_sha256", "updates"}, set(), "prepared composition")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise ValueError("Unknown prepared composition schema")
    if _match(document["configuration_sha256"], _DIGEST, "configuration SHA-256") != config_digest:
        return {}
    updates = document["updates"]
    if type(updates) is not dict or len(updates) > 8:
        raise ValueError("Invalid prepared update list")
    prepared = {}
    for module_id, row in updates.items():
        _table(row, {"version", "sha256", "repository", "release"}, set(), "prepared adapter")
        origin = {name: row[name] for name in ("repository", "release")}
        prepared[module_id] = PreparedChoice(
            _match(row["version"], VERSION, "prepared version"), _match(row["sha256"], _DIGEST, "prepared SHA-256"),
            *release_origin(origin),
        )
    return prepared
