"""Discord token and numeric connection-settings validation."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from nymph_toolkit.contracts.diagnostics import decimal_id
from .._credentials import (
    CredentialError, _update, default_file, lookup_secret, read_secret, read_settings, set_secret, valid_name,
)


class _CredentialUnavailable(CredentialError):
    """The adapter cannot obtain a usable Bot token."""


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


def resolve_token(config):
    name, path = credential_settings(config)
    try:
        token = lookup_secret(path, name)
    except CredentialError as error:
        raise _CredentialUnavailable(str(error)) from None
    if token is None:
        raise _CredentialUnavailable("Set the Bot token in the configured token_env variable in this shell "
                                     "or in credentials_file (1–4096 characters).")
    return token


def set_decimal_setting(path, name, value):
    _update(path, name, decimal_id(value), read_settings)
