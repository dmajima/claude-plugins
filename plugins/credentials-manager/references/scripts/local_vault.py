"""Local, user-operated credential management. Never print or export a secret."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import argparse
import getpass
import json
import os
import re
import warnings


class Refused(Exception):
    """Errors in this class have fixed, non-sensitive messages."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes unknown flags and their values.
        raise Refused("Invalid request. Use --help. Never supply a secret as an argument.")


def native_store():
    # Select the platform implementation directly. No configured backend, plugin or file fallback.
    if any(key.upper().startswith(("KEYRING_", "PYTHON_KEYRING_")) for key in os.environ):
        raise Refused("Remove keyring overrides for this command.")
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Store
    elif sys.platform == "linux":
        from keyring.backends.SecretService import Keyring as Store
    else:
        raise Refused("No supported OS store.")
    return Store()


def hidden(prompt):
    with warnings.catch_warnings():
        # getpass must never fall back to an echoed line.
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def run(argv):
    parser = Parser(allow_abbrev=False, description=__doc__)
    parser.add_argument("action", choices=("status", "save", "update", "delete"))
    parser.add_argument("--host", required=True, choices=("codex", "claude"))
    parser.add_argument("--alias", required=True, help="Non-secret label, e.g. example-dev")
    parser.add_argument("--apply", action="store_true", help="Confirm in a private terminal")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", args.alias):
        raise Refused("Invalid alias. Use a short non-secret label.")
    response = {"host": args.host, "action": args.action, "preview": not args.apply}
    if not args.apply:
        return response
    if not sys.flags.isolated or sys.prefix == sys.base_prefix:
        raise Refused("Run in an isolated virtual environment with -I.")
    if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        raise Refused("A private interactive terminal is required.")
    # Approval is local to this invocation and bound to the host, operation and label.
    phrase = f"{args.action} {args.host} {args.alias}"
    if input(f"Confirm OS store operation. Type '{phrase}': ") != phrase:
        raise Refused("Cancelled.")
    store = native_store()
    service = f"dmajima.credentials.v1.{args.host}.{args.alias}"
    account = "local"
    previous = store.get_password(service, account)
    if args.action == "status":
        return {**response, "present": previous is not None}
    if (args.action == "save") != (previous is None):
        raise Refused("Unexpected entry state. Check status before proceeding.")
    if args.action != "delete":
        value = hidden("New secret: ")
        if not value or any(ch in value for ch in "\r\n\0") or hidden("Repeat: ") != value:
            raise Refused("Empty, invalid or mismatched input.")
    if store.get_password(service, account) != previous:
        raise Refused("Entry changed. Start again.")
    if args.action == "delete":
        store.delete_password(service, account)
    else:
        store.set_password(service, account, value)
    return {**response, "completed": True}


def main(argv):
    try:
        print(json.dumps(run(argv)))
        return 0
    except Refused as error:
        print(str(error), file=sys.stderr)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        print("Cancelled or hidden input unavailable.", file=sys.stderr)
    except Exception:
        # OS and provider exceptions can contain the original value.
        print("Store unavailable or operation failed. Check status before retrying.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
