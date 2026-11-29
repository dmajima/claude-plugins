# B04 `args validate` の「対象が作業フォルダ W の直下」（12-desktop-cowork-design の 3.4.2 の 4・U13・O8 の指摘による main の決定）
# - 基点が W の実行（state.surface.base と paths.base_kind のどちらかが work）では、対象が W の直下（実体パスの親が W の実体パス）に
#   あることを求め、W そのもの・W の外（リンクの実体が外を含む）・W の中の深い所は ARG_INVALID（細目は target_is_work・
#   target_outside_work・target_not_direct。state は書かない）
# - CLI と Code の面（state.surface が無い・base が home で、base_kind が home か決まらない）は今のまま（W の外の対象も通る）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import paths, safe_io  # noqa: E402
from scope import args as args_mod  # noqa: E402

COWORK = {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"}
CLI = {"name": "cli", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": "cli", "reason": "host_cli"}


class WorkTarget(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()
        # lib.Home の基点は <root>/home/.claude/.local/plugins/bug-bounty なので、W の基点の形では W = <root>/home
        self.w = paths.work_folder_of_base(self.home.home)
        self.inside = os.path.join(self.w, "target")
        os.makedirs(os.path.join(self.inside, "src"))

    def tearDown(self):
        self.home.close()

    def validate(self, name, text):
        self.home.write_inbox(name, text)
        out = lib.Capture()
        with contextlib.redirect_stdout(out.stream):
            return args_mod.validate(self.home.deps, lib.RUN_ID, name, cwd=self.home.workarea)

    def target_arg(self, path):
        return 'target="%s" areas=static' % safe_io.to_slash(path)

    def assert_refused(self, env, problem):
        self.assertEqual((env["exit"], env["stop"]["code"], env["data"]["problem"]), (10, "ARG_INVALID", problem))
        self.assertIn(args_mod.PROBLEM_TEXT[problem], env["display"][0])
        state = self.home.state()
        self.assertEqual((state["args"], state["target_realpath"], state["target_key"]), (None, None, None))

    def test_cli_is_unchanged(self):
        for surface in (None, CLI):
            with self.subTest(surface=surface):
                self.home.update_state(args=None, target_realpath=None, target_key=None, **({} if surface is None else {"surface": surface}))
                env = self.validate("args.txt", self.target_arg(self.home.target))
                self.assertEqual(env["exit"], 0, env)
                self.assertEqual(self.home.state()["target_realpath"], safe_io.to_slash(safe_io.realpath(self.home.target)))

    def test_work_base_requires_a_target_under_w(self):
        self.home.update_state(surface=COWORK)
        env = self.validate("args.txt", self.target_arg(self.inside))
        self.assertEqual(env["exit"], 0, env)
        self.assertEqual(self.home.state()["target_realpath"], safe_io.to_slash(safe_io.realpath(self.inside)))
        for path, problem in ((self.w, "target_is_work"), (self.home.target, "target_outside_work")):
            with self.subTest(problem=problem):
                self.home.update_state(args=None, target_realpath=None, target_key=None)
                self.assert_refused(self.validate("args.txt", self.target_arg(path)), problem)

    def test_reply_path_is_checked_too(self):
        self.home.update_state(surface=COWORK)
        env = self.validate("args.txt", "areas=deps")
        self.assertTrue(env["data"]["need_target"])
        env = self.validate("target.txt", safe_io.to_slash(self.home.target))
        self.assertEqual((env["exit"], env["stop"]["code"], env["data"]["problem"]), (10, "ARG_INVALID", "target_outside_work"))
        self.assertIsNone(self.home.state()["target_key"])
        env = self.validate("target.txt", safe_io.to_slash(self.inside))
        self.assertEqual((env["exit"], env["data"]["need_target"]), (0, False), env)

    def test_deep_target_is_refused(self):
        # 対象は W の直下だけ（W から対象までの間のフォルダの CLAUDE.md・.claude をどの段も確かめないため）
        self.home.update_state(surface=COWORK)
        deep = os.path.join(self.w, "group", "target")
        os.makedirs(deep)
        self.assert_refused(self.validate("args.txt", self.target_arg(deep)), "target_not_direct")
        env = self.validate("args.txt", "areas=deps")
        self.assertTrue(env["data"]["need_target"])
        env = self.validate("target.txt", safe_io.to_slash(deep))
        self.assertEqual((env["exit"], env["data"]["problem"]), (10, "target_not_direct"))

    def test_link_that_looks_direct(self):
        # W の直下に見えるリンクでも、実体が W の外なら外として止める
        self.home.update_state(surface=COWORK)
        link = os.path.join(self.w, "linked")
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(self.home.target, link)
        else:
            os.symlink(self.home.target, link, target_is_directory=True)
        self.assert_refused(self.validate("args.txt", self.target_arg(link)), "target_outside_work")

    def test_base_kind_applies_without_the_record(self):
        # B03 の面の記録が無い・home でも、起動した venv の場所から W の実行と分かれば当てる（どちらかが work なら W の実行）
        for surface in (None, CLI):
            with self.subTest(surface=surface):
                self.home.update_state(args=None, target_realpath=None, target_key=None, **({} if surface is None else {"surface": surface}))
                with mock.patch.object(paths, "base_kind", return_value="work"):
                    self.assert_refused(self.validate("args.txt", self.target_arg(self.home.target)), "target_outside_work")
                    env = self.validate("args.txt", self.target_arg(self.inside))
                self.assertEqual(env["exit"], 0, env)
        # home・決まらない（None）なら記録に任せる（CLI は今のまま）
        for kind in ("home", None):
            with self.subTest(kind=kind):
                self.home.update_state(args=None, target_realpath=None, target_key=None, surface=CLI)
                with mock.patch.object(paths, "base_kind", return_value=kind):
                    env = self.validate("args.txt", self.target_arg(self.home.target))
                self.assertEqual(env["exit"], 0, env)

    def test_texts(self):
        for key in (paths.TARGET_IS_WORK, paths.TARGET_OUTSIDE_WORK, paths.TARGET_NOT_DIRECT):
            with self.subTest(key=key):
                self.assertTrue(args_mod.ArgProblem(key).text())
                self.assertNotEqual(args_mod.ArgProblem(key).text(), key)


if __name__ == "__main__":
    unittest.main()
