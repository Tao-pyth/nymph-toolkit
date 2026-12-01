"""Register a local adapter credential without echoing the secret."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from getpass import GetPassWarning, getpass
import os
from pathlib import Path
import sys
import warnings

from ._credentials import CredentialError, set_secret, valid_name


def default_file():
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return root / "NYMPH-toolkit" / "credentials.conf"
    return Path.home() / ".config" / "nymph-toolkit" / "credentials.conf"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    register = commands.add_parser("set-secret", help="Add or replace one credential")
    register.add_argument("name", metavar="NAME", help="Credential key name, for example NTK_DISCORD_BOT_TOKEN")
    register.add_argument("--file", type=Path, help="Credential file (default: in your local user profile)")
    args = parser.parse_args(argv)
    if not valid_name(args.name):
        parser.error("NAME must use the format of an environment-variable name")
    if not sys.stdin.isatty():
        parser.error("Open an interactive terminal for hidden input")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            value = getpass("Credential value: ")
        set_secret(args.file if args.file is not None else default_file(), args.name, value)
    except (EOFError, KeyboardInterrupt):
        parser.exit(1, "\nCredential input cancelled.\n")
    except (GetPassWarning, OSError):
        parser.error("Hidden input is unavailable in this terminal")
    except CredentialError as error:
        parser.error(str(error))
    print("Credential saved.")


if __name__ == "__main__":
    main()
