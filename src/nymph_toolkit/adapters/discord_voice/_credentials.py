"""Local credential file and Discord token lookup for the adapter."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from nymph_toolkit.contracts.diagnostics import decimal_id


_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")


def default_file():
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return root / "NYMPH-toolkit" / "credentials.conf"
    return Path.home() / ".config" / "nymph-toolkit" / "credentials.conf"


class CredentialError(ValueError):
    """Credential setup failed, with a message safe to display."""


class _CredentialUnavailable(CredentialError):
    """The adapter cannot obtain a usable Bot token."""


def valid_name(name):
    return isinstance(name, str) and _NAME.fullmatch(name) is not None


def _valid_value(value):
    return (isinstance(value, str) and 0 < len(value) <= 4096
            and bool(value.strip()) and not re.search(r"[\x00\r\n\ud800-\udfff]", value))


def credential_settings(config):
    name = config.get("token_env") if isinstance(config, dict) else None
    if not valid_name(name):
        raise CredentialError("token_env must be an environment-variable name, never a token")
    path = None
    if "credentials_file" in config:
        item = config["credentials_file"]
        if not isinstance(item, str) or "\x00" in item or not Path(item).is_absolute():
            raise CredentialError("credentials_file must be an absolute file path")
        path = Path(item)
        if not path.name:
            raise CredentialError("credentials_file must name a file")
    return name, path


def _entries(pairs):
    result = {}
    for name, value in pairs:
        if not valid_name(name) or not _valid_value(value) or name in result:
            raise CredentialError("Credential file contains invalid or duplicate entries")
        result[name] = value
    return result


def _read(path):
    try:
        with path.open(encoding="utf-8") as stream:
            entries = json.load(stream, object_pairs_hook=_entries)
    except FileNotFoundError:
        return {}
    except CredentialError:
        raise
    except (ValueError, OSError, RecursionError):
        raise CredentialError("Cannot read the credential file as a UTF-8 JSON object") from None
    if not isinstance(entries, dict):
        raise CredentialError("Credential file must be a JSON object")
    return entries


def resolve_token(config):
    name, path = credential_settings(config)
    token = os.environ.get(name)
    if not token and path is not None:
        try:
            token = _read(path).get(name)
        except CredentialError as error:
            raise _CredentialUnavailable(str(error)) from None
    if not _valid_value(token):
        raise _CredentialUnavailable("Set the Bot token in the configured token_env variable in this shell "
                                     "or in credentials_file (1–4096 characters).")
    return token


def read_secret(path, name):
    return _read(path).get(name)


def read_settings(path):
    try:
        with path.open(encoding="utf-8") as stream:
            settings = json.load(stream)
    except (ValueError, OSError, RecursionError):
        raise CredentialError("Cannot read the settings file as a UTF-8 JSON object") from None
    if type(settings) is not dict:
        raise CredentialError("Settings file must be a JSON object")
    return settings


def set_secret(path, name, value):
    if not valid_name(name) or not _valid_value(value):
        raise CredentialError("Enter a valid key name and a nonempty single-line value of at most 4096 characters")
    _update(path, name, value, _read)


def set_decimal_setting(path, name, value):
    _update(path, name, decimal_id(value), read_settings)


def _update(path, name, value, load):
    if not path.name or "\x00" in str(path):
        raise CredentialError("Choose a credential file path")
    lock = path.with_name(f".{path.name}.lock")
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise CredentialError("Credential file is locked by another update") from None
        try:
            os.close(descriptor)
            entries = load(path)
            entries[name] = value
            with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                    prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(entries, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            try:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            finally:
                lock.unlink()
    except (OSError, UnicodeError):
        raise CredentialError("Cannot save the credential file") from None
