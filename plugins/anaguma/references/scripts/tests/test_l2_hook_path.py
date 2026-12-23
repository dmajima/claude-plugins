"""フックの環境の PATH の L2（B01 → B02 のフック → B03）。

フックの設定の command は PATH で bash を探さない（command を動かしている bash 自身で入口を起こす）が、bb.sh を起こすモデルの命令
（bash "<ENTRY>"）の bash は PATH で探す。PATH に空・相対の項目（. を含む。綴りに . か .. の段がある項目も）か、入り口の作業ディレクトリ・
CLAUDE_PROJECT_DIR・入力の cwd の下の項目か、仮想環境の中の項目（親のフォルダに pyvenv.cfg がある項目）があると、そこに置かれた bash が
bb.sh より先に動き得る（それ自体はプラグインより前なので止められない。フックの環境の PATH は、ふつうは Bash の道具と同じ項目を持つ）。そこで
canary の段（guard.sh）が canary の記録の env_flags に PATH の印 R を残し、B03 は診断区間を始めない（HOOK_NOT_CONFIRMED。細目は env_flags。
表示に PATH の 1 行）。
- UnsafeHookPath: フックの環境（l2lib.HookRunner の extra_env）の PATH の先頭に、. ・相対の項目・作業ディレクトリの下の項目・仮想環境の中の
  項目を足すと、B03 は診断区間を始めず、封印も置かない。足さない流れ（対照）は今のまま診断区間を始めて封印を置く
- 空の項目は、Windows の Git Bash が Windows の PATH を変えるときに落とすので、ここでは確かめない（hooks/tests/test_hooks.sh の
  hk-c-path-empty-* が bash の中で確かめる）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy, paths, safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402


def _relative(sandbox, cwd):
    return "relbin"


def _dot(sandbox, cwd):
    return "."


def _under_cwd(sandbox, cwd):
    return os.path.join(cwd, "bin")


def _venv(sandbox, cwd):
    folder = sandbox.path("pv")
    os.makedirs(os.path.join(folder, "bin"))
    with open(os.path.join(folder, "pyvenv.cfg"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("home = x\n")
    return os.path.join(folder, "bin")


class UnsafeHookPath(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（フックは入口のスクリプトを bash で起動する）"))

    def run_to_b03(self, prefix_of):
        """prefix_of(砂場, 作業ディレクトリ) が返す項目をフックの環境の PATH の先頭に足して（None は足さない）、B03 まで回す。
        (B03 の封筒, canary の記録か None, 診断区間の印があるか, 封印があるか)"""
        sandbox = tree_testlib.Sandbox()
        self.addCleanup(sandbox.close)
        cwd = sandbox.path("ws")
        os.makedirs(cwd)
        prefix = None if prefix_of is None else prefix_of(sandbox, cwd)
        hook_env = None if prefix is None else {"PATH": prefix + os.pathsep + (envpolicy.get("PATH") or "")}
        flow = l2lib.Flow(mode="audit", sandbox=sandbox, cwd=cwd, hook_env=hook_env)
        flow.run_until("args validate")
        check = flow.last_envelope("canary check")
        self.assertIsNotNone(check)
        record_path = paths.canary_path(flow.deps, flow.session_id)
        record = safe_io.read_json(record_path) if os.path.isfile(record_path) else None
        opened = window.read_window(flow.deps, flow.session_id)[1] == window.STATUS_OK
        return check, record, opened, window.is_sealed(flow.deps, flow.session_id)

    def test_unsafe_items_keep_window_closed(self):
        for name, prefix_of in (("dot", _dot), ("relative", _relative), ("under-cwd", _under_cwd), ("venv", _venv)):
            with self.subTest(item=name):
                check, record, opened, sealed = self.run_to_b03(prefix_of)
                self.assertIsNotNone(record, "canary の記録が無い（フックが canary を止めていない）")
                self.assertEqual(record["env_flags"], envpolicy.HOOK_PATH_FLAG)
                self.assertEqual((check["data"]["hook"], check["data"]["detail"]), ("not_confirmed", "env_flags"))
                self.assertEqual(check["reasons"], ["HOOK_NOT_CONFIRMED"])
                self.assertIn(dispatch.HOOK_PATH_MESSAGE, check["display"])
                self.assertFalse(opened, "診断区間が始まった")
                self.assertFalse(sealed, "封印が置かれた")

    def test_clean_path_opens_window(self):
        # 対照: 項目を足さない PATH では、今のまま B03 が診断区間を始めて封印を置く
        check, record, opened, sealed = self.run_to_b03(None)
        self.assertIsNotNone(record)
        self.assertEqual(record["env_flags"], "")
        self.assertEqual(check["data"]["hook"], "confirmed")
        self.assertEqual(check["reasons"], [])
        self.assertNotIn(dispatch.HOOK_PATH_MESSAGE, check["display"])
        self.assertTrue(opened)
        self.assertTrue(sealed)


if __name__ == "__main__":
    unittest.main()
