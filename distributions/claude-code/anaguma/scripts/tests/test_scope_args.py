# B04 `args validate`（付録 F の F-1・6.2 の 1 の ARG_INVALID）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import report_support as rsupport  # noqa: E402
import scope_testlib as lib  # noqa: E402
from core import BBError, paths, registry, safe_io  # noqa: E402
from scope import args as args_mod  # noqa: E402


def text_of(spec):
    if isinstance(spec, dict):
        return spec["repeat"] * spec["count"]
    return spec


class ArgsTable(unittest.TestCase):
    def test_args_rows(self):
        table = lib.load_table("ac29_scope_args.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                try:
                    parsed = args_mod.parse_tokens(args_mod.split_args(text_of(spec["text"])), spec["mode"])
                except args_mod.ArgProblem as problem:
                    self.assertFalse(row["expect"]["ok"], problem.problem)
                    self.assertEqual(problem.problem, row["expect"]["problem"])
                    self.assertTrue(problem.text())
                    continue
                self.assertTrue(row["expect"]["ok"], parsed)
                for name, value in row["expect"]["args"].items():
                    self.assertEqual(parsed[name], value, name)


class ArgsCommand(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()

    def tearDown(self):
        self.home.close()

    def _validate(self, name, text, cwd=None):
        self.home.write_inbox(name, text)
        out = lib.Capture()
        import contextlib

        with contextlib.redirect_stdout(out.stream):
            env = args_mod.validate(self.home.deps, lib.RUN_ID, name, cwd=cwd or self.home.workarea)
        return env

    def test_explicit_target_sets_state(self):
        env = self._validate("args.txt", 'target="%s" areas=static' % safe_io.to_slash(self.home.target))
        self.assertEqual(env["exit"], 0)
        state = self.home.state()
        real = safe_io.realpath(self.home.target)
        self.assertEqual(state["target_realpath"], safe_io.to_slash(real))
        self.assertEqual(state["target_key"], paths.target_key(real))
        self.assertEqual(state["args"]["areas"], ["static"])
        self.assertEqual(state["args"]["target_source"], "arg")
        self.assertTrue(env["next"][0]["command"].endswith("preflight run --run " + lib.RUN_ID))

    def test_relative_target_is_resolved_from_cwd(self):
        env = self._validate("args.txt", "target-repo", cwd=self.home.root)
        self.assertEqual(env["data"]["target"], safe_io.to_slash(safe_io.realpath(self.home.target)))

    def test_cwd_git_root_becomes_target(self):
        env = self._validate("args.txt", "", cwd=os.path.join(self.home.target, "src"))
        self.assertEqual((env["data"]["need_target"], env["data"]["args"]["target_source"]), (False, "cwd_git_root"))
        self.assertEqual(env["data"]["target"], safe_io.to_slash(safe_io.realpath(self.home.target)))

    def test_git_missing_falls_back_to_dot_git(self):
        self.home.git.missing = True
        env = self._validate("args.txt", "", cwd=os.path.join(self.home.target, "src"))
        self.assertEqual(env["data"]["args"]["target_source"], "cwd_repo_root")

    def test_need_target_then_reply(self):
        env = self._validate("args.txt", "areas=deps")
        self.assertTrue(env["data"]["need_target"])
        self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
        self.assertTrue(env["next"][0]["path"].endswith("/inbox/target.txt"))
        self.assertIsNone(self.home.state()["target_key"])
        env = self._validate("target.txt", '"%s"\n' % safe_io.to_slash(self.home.target))
        self.assertEqual((env["exit"], env["data"]["need_target"], env["data"]["args"]["target_source"]), (0, False, "input"))
        self.assertEqual(self.home.state()["args"]["areas"], ["deps"])

    def test_unexpected_target_reply(self):
        env = self._validate("target.txt", safe_io.to_slash(self.home.target))
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, "ARG_INVALID"))

    def test_missing_target_is_arg_invalid_with_three_elements(self):
        env = self._validate("args.txt", "target=" + safe_io.to_slash(os.path.join(self.home.root, "nothing-here")))
        self.assertEqual((env["exit"], env["ok"], env["stop"]["code"]), (10, False, "ARG_INVALID"))
        self.assertEqual(env["stop"]["impact"], "診断を始めていない")
        self.assertIn("target=", env["stop"]["next"])
        # audit の実行では audit の一覧だけ（どの一覧かを名で示す）
        self.assertTrue(env["stop"]["next"].startswith("audit の有効な引数: "))
        self.assertNotIn("retest", env["stop"]["next"])
        self.assertEqual([line.split(":", 1)[0] for line in env["display"][-3:]], ["何が起きたか", "影響", "次の手段"])
        self.assertIsNone(self.home.state()["args"])

    def test_retest_finding_id_looks_up_registry(self):
        self.home.update_state(mode="retest")
        real = safe_io.realpath(self.home.target)
        key = paths.target_key(real)
        registry.ensure_target(self.home.deps, key, real, "self", None, self.home.data_root, "home", paths.target_dir(self.home.data_root, real, key))
        env = self._validate("args.txt", "BB-%s-0001" % key[:8])
        self.assertEqual((env["exit"], env["data"]["args"]["target_source"]), (0, "finding_id"))
        env = self._validate("args.txt", "BB-00000000-0001")
        self.assertEqual(env["stop"]["code"], "ARG_INVALID")
        self.assertIn("retest の有効な引数", env["stop"]["next"])
        # audit の一覧と retest の一覧は「。」で分けた 2 つの文で、どちらの一覧かを名で示す（空白 1 つでつながない）
        self.assertEqual([part.split(":", 1)[0] for part in env["stop"]["next"].split("。")], ["audit の有効な引数", "retest の有効な引数"])

    def test_retest_report_id_looks_up_reports(self):
        self.home.update_state(mode="retest")
        real = safe_io.realpath(self.home.target)
        key = paths.target_key(real)
        target_dir = paths.target_dir(self.home.data_root, real, key)
        registry.ensure_target(self.home.deps, key, real, "self", None, self.home.data_root, "home", target_dir)
        rsupport.add_report_record(target_dir, "r20261101T000000Z-aaaaaaaa", self.home.roots)
        # 版 0.1.0 の置き場所の報告も見つける
        safe_io.ensure_dir(os.path.join(target_dir, "reports", "r20261101T000000Z-cccccccc"), self.home.roots)
        for run_id in ("r20261101T000000Z-aaaaaaaa", "r20261101T000000Z-cccccccc"):
            env = self._validate("args.txt", "report=" + run_id)
            self.assertEqual((env["exit"], env["data"]["args"]["target_source"]), (0, "report"), run_id)
        env = self._validate("args.txt", "report=r20261101T000000Z-bbbbbbbb")
        self.assertEqual(env["stop"]["code"], "ARG_INVALID")

    def test_refresh_mode_is_usage_error(self):
        self.home.update_state(mode="refresh")
        self.home.write_inbox("args.txt", "")
        with self.assertRaises(BBError) as caught:
            args_mod.validate(self.home.deps, lib.RUN_ID, "args.txt", cwd=self.home.workarea)
        self.assertEqual(caught.exception.exit_code, 2)

    def test_main_through_dispatch(self):
        # B03 を通った（診断区間は始まっていない）実行。B03 の前の B04〜B30 は入口が使い方の誤りにする（LD-94 の (3)）
        self.home.update_state(hook={"status": "not_confirmed", "detail": "no_record", "at": "2026-11-23T03:00:00.000Z"})
        self.home.write_inbox("args.txt", "unknown-flag=1 --x")
        code, env = lib.call_dispatch(["args", "validate", "--run", lib.RUN_ID, "--inbox", "args.txt"], self.home.deps)
        self.assertEqual((code, env["cmd"], env["stop"]["code"]), (10, "args validate", "ARG_INVALID"))
        code, env = lib.call_dispatch(["args", "validate", "--run", lib.RUN_ID, "--inbox", "nothere.txt"], self.home.deps)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
