"""Reject consent from another host. The OS adapter is replaced before calling the installed entry."""
from unittest.mock import patch
import runpy
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
_, entry, host = sys.argv
module = runpy.run_path(entry)
other = "claude" if host == "codex" else "codex"
with (patch.object(sys.stdin, "isatty", return_value=True),
      patch.object(sys.stdout, "isatty", return_value=True),
      patch.object(sys.stderr, "isatty", return_value=True),
      patch("builtins.input", return_value=f"delete {other} example-dev") as prompt,
      patch.dict(module["run"].__globals__, {"native_store": lambda: sys.exit(77)})):
    try:
        module["run"](["delete", "--host", host, "--alias", "example-dev", "--apply"])
    except module["Refused"] as exc:
        assert str(exc) == "Cancelled."
        assert f"delete {host} example-dev" in prompt.call_args.args[0]
    else:
        raise AssertionError("Accepted another host's confirmation")
