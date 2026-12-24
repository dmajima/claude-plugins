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
from test_core_outputs import make_dir_link  # noqa: E402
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
                self.assertEqual(env["display"][1:], ["報告書と承諾の保存先: " + folder, dispatch.OUTPUT_IN_TARGET] + extra)
                self.assertEqual((env["data"]["output_dir"], env["data"]["output_kind"]), (folder, "repo"))
                self.assertEqual(env["data"]["output_excluded"], paths.EXCLUDED if not extra else paths.NOT_EXCLUDED)
                self.assertEqual(safe_io.read_bytes(ignore, missing_ok=True), before)

    def test_unchecked_when_git_is_missing(self):
        target = self.sb.init_repo(self.sb.path("nogit"), {".gitignore": IGNORED})
        env, _place = self.end(target, deps=self.sb.deps(env=dict(self.sb.env, PATH="")))
        self.assertEqual(env["display"][2:], [dispatch.OUTPUT_IN_TARGET, dispatch.OUTPUT_UNCHECKED])
        self.assertEqual(env["data"]["output_excluded"], paths.UNKNOWN)

    def test_check_failure_does_not_stop_the_end(self):
        from tree import git_ro

        target = self.sb.init_repo(self.sb.path("boom"), {".gitignore": IGNORED})
        with mock.patch.object(git_ro, "output_exclusion", side_effect=RuntimeError("boom")):
            env, _place = self.end(target)
        self.assertEqual(env["display"][2:], [dispatch.OUTPUT_IN_TARGET, dispatch.OUTPUT_UNCHECKED])

    def test_ignore_file_of_the_target_is_not_trusted(self):
        # 印の名前だけを無視する・置き場所の一部だけを戻す .gitignore では、警告を消さない（実際に置いたファイルの全部を照らす）
        own = names.OUTPUT_ROOT_SLASH + "/"
        rows = (("probe", ".bb-probe\n"), ("part", "/%s*\n!/%spart\n/%spart/consents\n" % (own, own, own)))
        for name, ignore in rows:
            with self.subTest(case=name):
                target = self.sb.init_repo(self.sb.path(name), {".gitignore": ignore})
                deps, key, _target_dir = self.start(target)
                place = outputs.prepare(deps, key, target, boundary=self.sb.root)
                for rel in ("consents/consent.json", "20261224_reports/detail.md"):
                    tl.write(place.path(rel), "x\n")
                env = dispatch.session_end(deps, RUN)
                self.assertIn(dispatch.OUTPUT_NOT_EXCLUDED, env["display"])
                self.assertEqual(env["data"]["output_excluded"], paths.NOT_EXCLUDED)

    def test_too_many_files_are_not_called_excluded(self):
        """ファイルが多すぎて全部を照らせないときは、除外済みとは言わず「確かめられない」と警告する（先に大量に置いて警告を消せない）"""
        target = self.sb.init_repo(self.sb.path("many"), {".gitignore": IGNORED})
        deps, key, _target_dir = self.start(target)
        place = outputs.prepare(deps, key, target, boundary=self.sb.root)
        for number in range(4):
            tl.write(place.path("20261101_reports/%d.md" % number), "x\n")
        for limit, expected, extra in ((4, paths.EXCLUDED, []), (3, paths.UNKNOWN, [dispatch.OUTPUT_UNCHECKED])):
            with self.subTest(limit=limit), mock.patch.object(dispatch, "OUTPUT_FILES_MAX", limit):
                env = dispatch.session_end(deps, RUN)
                self.assertEqual((env["data"]["output_excluded"], env["display"][3:]), (expected, extra))

    def test_report_of_this_run_elsewhere(self):
        """対象の中に書けずホーム側に置いた報告書は、その場所を示す（保存先にある前の報告書と取り違えない）"""
        target = self.sb.init_repo(self.sb.path("away"), {".gitignore": IGNORED})
        deps, key, target_dir = self.start(target)
        place = outputs.prepare(deps, key, target, boundary=self.sb.root)
        home = outputs.home_side(deps, key, target)
        roots = paths.roots(deps, data_root=safe_io.to_slash(self.sb.base), target_realpath=safe_io.to_slash(safe_io.realpath(target)))
        files = {"html": "Report_x_20261224.html", "summary": "summary.md", "detail": "detail.md"}
        digests = dict((name, "0" * 64) for name in files)
        for folder, away in ((home.path("20261224_reports"), True), (place.path("20261224_reports"), False)):
            with self.subTest(away=away):
                outputs.save_report(target_dir, RUN, folder, files, digests, 1, "2026-12-24T00:00:00.000Z", roots, outputs.COVERAGE_AUDIT)
                display = dispatch.session_end(deps, RUN)["display"]
                self.assertEqual(display[1], "報告書と承諾の保存先: " + safe_io.to_slash(place.dir))
                self.assertEqual(dispatch.OUTPUT_ELSEWHERE % safe_io.to_slash(folder) in display, away)
                self.assertEqual(any("別の所にあります" in line for line in display), away)

    def test_link_in_the_way_is_not_followed(self):
        # 診断の後に途中がリンクに変わっていたら、先をたどらずに知らせる
        target = self.sb.init_repo(self.sb.path("linked"), {".gitignore": IGNORED})
        deps, key, _target_dir = self.start(target)
        outputs.prepare(deps, key, target, boundary=self.sb.root)
        moved = self.sb.path("moved")
        os.rename(os.path.join(target, ".agent"), moved)
        make_dir_link(os.path.join(target, ".agent"), moved)
        env = dispatch.session_end(deps, RUN)
        self.assertEqual((env["exit"], env["ok"]), (0, True))
        shown = safe_io.to_slash(os.path.join(safe_io.realpath(target), *names.OUTPUT_ROOT_RELATIVE, "linked"))
        self.assertEqual(env["display"][1:], [dispatch.OUTPUT_UNREACHABLE % shown])
        self.assertEqual(env["data"]["output_excluded"], None)

    def test_any_failure_does_not_stop_the_end(self):
        target = self.sb.init_repo(self.sb.path("broken"), {".gitignore": IGNORED})
        deps, _key, _target_dir = self.start(target)
        with mock.patch.object(outputs, "recorded_folder", side_effect=RuntimeError("boom")):
            env = dispatch.session_end(deps, RUN)
        self.assertEqual((env["exit"], env["ok"]), (0, True))
        self.assertIn(dispatch.OUTPUT_UNCHECKED, env["display"])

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
        self.assertIn("対象のリポジトリの中です", dispatch.OUTPUT_IN_TARGET)
        for text in (dispatch.OUTPUT_NOT_EXCLUDED, dispatch.OUTPUT_TRACKED, dispatch.OUTPUT_UNCHECKED):
            self.assertIn("「/.agent/.local/」の行を足してください", text)
            self.assertIn(".gitignore を変えません", text)


if __name__ == "__main__":
    unittest.main()
