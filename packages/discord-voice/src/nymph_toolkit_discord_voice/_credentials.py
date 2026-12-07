"""Resolve the configured Discord token through NTK's shared credential store."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit.adapter_support import credential_reference_name, lookup_credential_reference


class _CredentialUnavailable(ValueError):
    """The configured Discord Bot token cannot safely be read."""


def resolve_token(config):
    try:
        reference = config["bot_token_ref"]
        credential_reference_name(reference)
        token = lookup_credential_reference(reference)
    except (KeyError, OSError, TypeError, ValueError):
        raise _CredentialUnavailable("Configured Discord Bot credential is unavailable") from None
    if token is None:
        raise _CredentialUnavailable("Configured Discord Bot credential is unavailable")
    return token
