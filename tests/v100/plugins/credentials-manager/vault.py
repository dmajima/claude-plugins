"""credentials-manager の local_vault.py を、メモリの中の偽の保管先だけで確かめる。vault.test.mjs から動かす。

本物の保管先（Windows の資格情報マネージャー、Secret Service）は開かない。保管先を作る関数は、読み込んだ直後に差し替える。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import importlib.util
import io
import warnings
from unittest.mock import Mock, patch


assert sys.flags.isolated and sys.prefix != sys.base_prefix, "仮想環境の Python を -I で動かす"
spec = importlib.util.spec_from_file_location("vault", sys.argv[1])
vault = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vault)
real_store = vault.native_store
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
    """1 回の起動。値を画面に出さないことと、断ったときに標準出力が空であることは、いつも確かめる。"""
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
        assert err.getvalue().strip()
    return out.getvalue()


# プレビュー、端末でない起動、確認の語の違いでは、保管先を開かない。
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

# 無い項目の更新と削除、入力の不一致・空・改行、画面に映る入力は断る。
assert '"present": false' in invoke("status")
invoke("update", ok=False)
invoke("delete", ok=False)
invoke("save", inputs=[private, "different"], ok=False)
invoke("save", inputs=[""], ok=False)
invoke("save", inputs=[private + "\n", private + "\n"], ok=False)


def fallback(prompt):
    warnings.warn("echo disabled", vault.getpass.GetPassWarning)
    return private


invoke("save", inputs=fallback, ok=False)
assert not entries

# 登録、二重の登録、ホストの区別、更新。
invoke("save", inputs=[private, private])
assert entries == {codex: private}
invoke("save", inputs=["other", "other"], ok=False)
assert '"present": true' in invoke("status")
assert '"present": false' in invoke("status", host="claude")
invoke("save", host="claude", inputs=["second", "second"])
invoke("update", inputs=["changed", "changed"])
assert entries == {codex: "changed", claude: "second"}

# 確かめている間に変わったときと、保管先の例外（値を含み得る）では、変えずに止まる。
store.get_password.side_effect = ["changed", "raced"]
invoke("delete", ok=False)
store.get_password.side_effect = RuntimeError(private)
invoke("status", ok=False)
assert entries[codex] == "changed"
store.get_password.side_effect = lambda service, user: entries.get((service, user))
invoke("delete")
assert entries == {claude: "second"}

# 保管先を選び直す変数があれば、保管先の部品を読み込む前に断る。
with patch.dict(vault.os.environ, {"PYTHON_KEYRING_BACKEND": "x"}):
    try:
        real_store()
    except vault.Refused:
        pass
    else:
        raise AssertionError("保管先の差し替えを断らない")
assert not any(m == "keyring" or m.startswith("keyring.") for m in sys.modules)
print("PASS")
