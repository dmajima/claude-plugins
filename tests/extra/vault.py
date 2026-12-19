"""Test the installed script only with an in-memory provider."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import importlib.util
import io
from pathlib import Path
import warnings
from unittest.mock import Mock, patch


assert sys.flags.isolated and sys.prefix != sys.base_prefix
assert Path(sys.prefix).parts[-2:] == ("workspace", ".venv")
plugin = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "plugins/credentials-manager"
spec = importlib.util.spec_from_file_location("vault", plugin / "references/scripts/local_vault.py")
vault = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vault)
# Immediately replace the factory. A test must not even initialise the real keyring.
store = Mock()
entries = {}
store.get_password.side_effect = lambda service, user: entries.get((service, user))
store.set_password.side_effect = lambda service, user, value: entries.__setitem__((service, user), value)
store.delete_password.side_effect = lambda service, user: entries.pop((service, user))
vault.native_store = Mock(return_value=store)
private = "synthetic-only-" * 3
label = "sample-dev"
codex = ("dmajima.credentials.v1.codex.sample-dev", "local")
claude = ("dmajima.credentials.v1.claude.sample-dev", "local")


def invoke(action, *, host="codex", approval=None, inputs=(), tty=True, args=("--apply",), ok=True):
    argv = [action, "--host", host, "--alias", label, *args]
    answer = approval if approval is not None else f"{action} {host} {label}"
    out, err = io.StringIO(), io.StringIO()
    out.isatty = err.isatty = lambda: tty
    with patch.object(sys, "stdin", Mock(isatty=lambda: tty)), patch.object(sys, "stdout", out), \
            patch.object(sys, "stderr", err), patch("builtins.input", return_value=answer), \
            patch.object(vault.getpass, "getpass", side_effect=inputs):
        code = vault.main(argv)
    assert code == (0 if ok else 1), (action, code)
    assert private not in out.getvalue() + err.getvalue()
    if not ok:
        assert not out.getvalue()
    return out.getvalue()


for action in ("status", "save", "update", "delete"):
    assert '"preview": true' in invoke(action, args=())
    invoke(action, tty=False, ok=False)
    invoke(action, approval="yes", ok=False)
invoke("save", approval="save claude sample-dev", ok=False)
invoke("delete", approval="delete codex different", ok=False)
invoke("status", args=("--value", private), ok=False)
invoke("save", args=("--approved", "true"), ok=False)
invoke("read", ok=False)
vault.native_store.assert_not_called()
assert '"present": false' in invoke("status")
invoke("update", ok=False)
invoke("delete", ok=False)
invoke("save", inputs=[private, "different"], ok=False)
invoke("save", inputs=[""], ok=False)


def fallback(prompt):
    warnings.warn("echo disabled", vault.getpass.GetPassWarning)
    return private


invoke("save", inputs=fallback, ok=False)
assert not entries
invoke("save", inputs=[private, private])
assert entries == {codex: private}
invoke("save", inputs=["other", "other"], ok=False)
assert '"present": true' in invoke("status")
assert '"present": false' in invoke("status", host="claude")
invoke("save", host="claude", inputs=["second", "second"])
invoke("update", inputs=["changed", "changed"])
assert entries == {codex: "changed", claude: "second"}
store.get_password.side_effect = ["changed", "raced"]
invoke("delete", ok=False)
store.get_password.side_effect = RuntimeError(private)
invoke("status", ok=False)
assert entries[codex] == "changed"
store.get_password.side_effect = lambda service, user: entries.get((service, user))
invoke("delete")
assert entries == {claude: "second"}
assert not any(m == "keyring" or m.startswith("keyring.") for m in sys.modules)
print("PASS vault preview, private input, approval, create, status, update, conflict, delete and host isolation")
