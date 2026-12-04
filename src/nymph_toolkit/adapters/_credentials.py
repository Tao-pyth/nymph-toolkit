"""User-scoped credentials and atomic JSON settings shared by adapters."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from nymph_toolkit.adapter_support import (
    _CredentialFileError as CredentialError,
    _credential_entries as _entries,
    _credential_lookup_secret as lookup_secret,
    _credential_name_valid as valid_name,
    _credential_read as _read,
    _credential_read_secret as read_secret,
    _credential_value_valid as _valid_value,
    default_credentials_file as default_file,
)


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
