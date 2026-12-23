# B31（session end）の、成果物（報告書と承諾）の保存先の表示と、git の管理から除外されていないときの警告の試験
# - 置き場所は .gitignore の状態で変えない。除外されていない・登録済みのファイルがある・確かめられないときに、最後の画面で警告する
# - 本プラグインは .gitignore を変えない（警告で、利用者に足してもらう行を示す）
# - この対象の成果物をまだ書いていない実行では、何も足さない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import tree_testlib as tl  # noqa: E402
from core import names, outputs, paths, registry, safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402

RUN = tl.RUN_ID
IGNORED = "node_modules/\n.agent/.local/\n"


class SessionEndOutputs(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.addCleanup(self.sb.close)

    def start(self, target, deps=None):
        """対象を登録した実行の状態を作る。(deps, 対象の鍵, 内部の記録の置き場所)"""
        deps = deps or self.sb.deps()
        real = safe_io.to_slash(safe_io.realpath(target))
        key = paths.target_key(real)
        target_dir = paths.target_dir(self.sb.base, real, key)
        safe_io.ensure_dir(paths.work_dir(deps, RUN), paths.roots(deps))
        state = window.new_state(RUN, "audit")
        state.update(target_realpath=real, target_key=key, data_root=safe_io.to_slash(self.sb.base), data_root_kind="home")
        window.save_state(deps, RUN, state)
        registry.ensure_target(deps, key, real, "self", None, self.sb.base, "home", target_dir)
        return deps, key, target_dir

    def end(self, target, prepared=True, deps=None):
        deps, key, target_dir = self.start(target, deps)
        place = outputs.prepare(deps, key, target, boundary=self.sb.root) if prepared else None
        env = dispatch.session_end(deps, RUN)
        self.assertEqual((env["exit"], env["ok"]), (0, True))
        self.assertEqual(env["display"][0], "診断の記録の保存先: " + safe_io.to_slash(target_dir))
        return env, place

    def test_repository_rows(self):
        rows = (
            ("excluded", {".gitignore": IGNORED}, None, []),
            ("not-excluded", {"a.txt": "a\n"}, None, [dispatch.OUTPUT_NOT_EXCLUDED]),
            ("only-state", {".gitignore": ".claude/.local/\n"}, None, [dispatch.OUTPUT_NOT_EXCLUDED]),
            ("tracked", {".gitignore": IGNORED}, names.OUTPUT_ROOT_SLASH + "/tracked/20261101_reports/detail.md", [dispatch.OUTPUT_TRACKED]),
        )
        for name, files, tracked, extra in rows:
            with self.subTest(case=name):
                target = self.sb.init_repo(self.sb.path(name), files)
                if tracked:
                    tl.write(os.path.join(target, *tracked.split("/")), "x\n")
                    self.sb.git(["add", "-f", tracked], target)
                    self.sb.git(["commit", "-q", "-m", "tracked"], target)
                ignore = os.path.join(target, ".gitignore")
                before = safe_io.read_bytes(ignore, missing_ok=True)
                env, place = self.end(target)
                folder = safe_io.to_slash(os.path.join(safe_io.realpath(target), *(names.OUTPUT_ROOT_RELATIVE + (name,))))
                self.assertEqual(safe_io.to_slash(place.dir), folder)
                self.assertEqual(env["display"][1:], ["報告書と承諾の保存先: " + folder] + extra)
                self.assertEqual((env["data"]["output_dir"], env["data"]["output_kind"]), (folder, "repo"))
                self.assertEqual(env["data"]["output_excluded"], paths.EXCLUDED if not extra else paths.NOT_EXCLUDED)
                self.assertEqual(safe_io.read_bytes(ignore, missing_ok=True), before)

    def test_unchecked_when_git_is_missing(self):
        target = self.sb.init_repo(self.sb.path("nogit"), {".gitignore": IGNORED})
        env, _place = self.end(target, deps=self.sb.deps(env=dict(self.sb.env, PATH="")))
        self.assertEqual(env["display"][2:], [dispatch.OUTPUT_UNCHECKED])
        self.assertEqual(env["data"]["output_excluded"], paths.UNKNOWN)

    def test_check_failure_does_not_stop_the_end(self):
        from tree import git_ro

        target = self.sb.init_repo(self.sb.path("boom"), {".gitignore": IGNORED})
        with mock.patch.object(git_ro, "output_exclusion", side_effect=RuntimeError("boom")):
            env, _place = self.end(target)
        self.assertEqual(env["display"][2:], [dispatch.OUTPUT_UNCHECKED])

    def test_home_side(self):
        # リポジトリでない対象はホーム側。.gitignore の警告は出さない
        target = self.sb.path("サイト")
        os.makedirs(target)
        env, place = self.end(target)
        self.assertEqual(env["display"][1:], ["報告書と承諾の保存先: " + safe_io.to_slash(place.dir)])
        self.assertEqual((env["data"]["output_kind"], env["data"]["output_excluded"]), ("home", None))
        self.assertTrue(safe_io.is_within(place.dir, os.path.join(self.sb.home, ".agent")))

    def test_home_side_of_a_repository_shows_the_reason(self):
        target = self.sb.init_repo(self.sb.path("blocked"), {".agent": "file\n"})
        env, place = self.end(target)
        self.assertEqual(place.kind, "home")
        self.assertEqual(env["display"][1:], ["報告書と承諾の保存先: " + safe_io.to_slash(place.dir), outputs.FALLBACK_LABELS[outputs.REASON_UNUSABLE]])

    def test_nothing_written_yet(self):
        target = self.sb.init_repo(self.sb.path("early"), {"a.txt": "a\n"})
        env, _place = self.end(target, prepared=False)
        self.assertEqual(len(env["display"]), 1)
        self.assertNotIn("output_dir", env["data"])

    def test_warning_names_the_line_to_add(self):
        for text in (dispatch.OUTPUT_NOT_EXCLUDED, dispatch.OUTPUT_TRACKED, dispatch.OUTPUT_UNCHECKED):
            self.assertIn("「/.agent/.local/」の行を足してください", text)
            self.assertIn(".gitignore を変えません", text)


if __name__ == "__main__":
    unittest.main()
