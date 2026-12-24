# 成果物（報告書と承諾）の置き場所（core/outputs.py）と、書ける領域を 1 つのフォルダに狭める Roots の within の試験
# - 基準: 対象がリポジトリ（かその下のフォルダ）なら、そのリポジトリの直下の .agent/.local/plugins/<名前>/。リポジトリでない・.git の
#   形を確かめられないときは、ホームの直下の同じ相対
# - 名前: リポジトリ名かサイト名（フォルダの名前）。使えない文字だけを置き換え、同じ基準で重なるときだけ対象の鍵の先頭を付ける
# - 途中にリンクかフォルダでない物がある・フォルダを作れないときはホーム側に置き、次からも同じ場所を使う
# - 書けるのは決めたフォルダの中だけ（対象のリポジトリの本体には書けない）
# - 決めた場所の記録・報告書のフォルダの名前・実行 ID との対応（bb.report/1 と、版 0.1.0 の reports/<R>/）
# - 途中のリンクは、たどる前に見つける。この端末の記録に無い報告書（対象に初めから入っていた物）を数える
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS, os.path.dirname(_TESTS)]

import git_marker  # noqa: E402
from core import BBError, jsonio, names, outputs, paths, safe_io  # noqa: E402
from core import deps as deps_mod  # noqa: E402

RUN = "r20261224T010203Z-0a1b2c3d"
OTHER_RUN = "r20261223T010203Z-0a1b2c3d"
LEGACY_RUN = "r20261101T000000Z-0a0b0c0d"
NOW = datetime(2026, 12, 24, 1, 2, 3, tzinfo=timezone.utc)


def make_dir_link(link, target):
    """フォルダのリンク（Windows は権限の要らない junction、ほかはシンボリックリンク）"""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", link, target], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    else:
        os.symlink(target, link)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="bb-outputs-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home = os.path.join(self.root, "home")
        self.deps = deps_mod.default_deps(home_base=os.path.join(self.home, *names.DATA_ROOT_RELATIVE), env={}, now=lambda: NOW)
        os.makedirs(self.home)

    def folder(self, *parts, git=False):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        if git:
            git_marker.make(path)
        return path

    def resolve(self, target):
        return outputs.resolve(self.deps, paths.target_key(target), target, boundary=self.root)

    def prepare(self, target):
        return outputs.prepare(self.deps, paths.target_key(target), target, boundary=self.root)

    def home_dir(self, name):
        return os.path.join(self.home, ".agent", ".local", "plugins", names.PLUGIN_NAME, name)

    def repo_dir(self, repo, name):
        return os.path.join(repo, ".agent", ".local", "plugins", names.PLUGIN_NAME, name)


class FolderName(unittest.TestCase):
    ROWS = (
        ("My-App", "My-App"),
        ("受託システム", "受託システム"),
        ("www.example.com", "www.example.com"),
        ("a:b/c\\d?e*f", "a_b_c_d_e_f"),
        ("  前後の空白  ", "前後の空白"),
        ("末尾の点..", "末尾の点"),
        ("a\u0000b\nc", "ab_c"),
        ("a\u202eb\u200bc", "abc"),
        ("全角\u3000空白", "全角 空白"),
        ("か\u3099", "が"),
        ("", "target"),
        ("...", "target"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
        (None, "target"),
    )

    def test_rows(self):
        for text, expected in self.ROWS:
            with self.subTest(text=text):
                self.assertEqual(outputs.folder_name(text), expected)
                # もう一度通しても変わらない（記録した名前の確かめに使う）
                self.assertEqual(outputs.folder_name(expected), expected)

    def test_length_limits(self):
        self.assertEqual(outputs.folder_name("a" * 300), "a" * outputs.NAME_MAX_CHARS)
        long_name = outputs.folder_name("漢" * 300)
        self.assertLessEqual(len(long_name.encode("utf-8")), outputs.NAME_MAX_BYTES)
        # 報告書のファイル名（Report_ と日付と番号と拡張子を足した形）が 255 バイトに収まる
        self.assertLessEqual(len(("Report_%s_20261224_999.html" % long_name).encode("utf-8")), 255)


class Places(Base):
    def test_repository_root(self):
        # 指示 1 と 3: 対象のリポジトリの直下の .agent/.local/plugins/<名前>/{リポジトリ名}/
        repo = self.folder("work", "My-Repo", git=True)
        place = self.resolve(repo)
        self.assertEqual((place.kind, place.reason, place.name, place.dir), ("repo", outputs.REASON_REPO, "My-Repo", self.repo_dir(repo, "My-Repo")))
        self.assertIsNone(place.fallback_line())
        self.assertFalse(os.path.exists(os.path.join(repo, ".agent")))  # 決めるだけでは作らない

    def test_folder_under_a_repository_is_a_site(self):
        # リポジトリの下のフォルダ（サイト）を対象にしたときも、基準はリポジトリの直下で、名前はサイトのフォルダの名前
        repo = self.folder("work", "mono", git=True)
        site = self.folder("work", "mono", "sites", "www.example.com")
        place = self.resolve(site)
        self.assertEqual((place.kind, place.dir), ("repo", self.repo_dir(repo, "www.example.com")))

    def test_folder_outside_repositories_goes_home(self):
        # 指示 2: リポジトリでない対象は、ホームの直下の .agent/.local/plugins/<名前>/{サイト名}/
        site = self.folder("sites", "店舗サイト")
        place = self.prepare(site)
        self.assertEqual((place.kind, place.reason, place.dir), ("home", outputs.REASON_NO_REPO, self.home_dir("店舗サイト")))
        self.assertIsNone(place.fallback_line())  # リポジトリでない対象のホーム側は、いつもの場所なので理由を出さない
        self.assertTrue(os.path.isdir(place.dir))
        self.assertEqual(os.listdir(site), [])

    def test_broken_git_marker_goes_home_with_reason(self):
        broken = self.folder("work", "broken")
        with open(os.path.join(broken, ".git"), "w", encoding="utf-8") as handle:
            handle.write("not a git file\n")
        place = self.resolve(broken)
        self.assertEqual((place.kind, place.reason), ("home", "invalid_git_dir"))
        self.assertEqual(place.fallback_line(), outputs.FALLBACK_LABELS["invalid_git_dir"])

    def test_prepare_writes_only_under_the_folder(self):
        repo = self.folder("work", "app", git=True)
        before = sorted(os.listdir(repo))
        place = self.prepare(repo)
        self.assertEqual(sorted(os.listdir(repo)), sorted(before + [".agent"]))
        folder = repo
        for part in names.OUTPUT_ROOT_RELATIVE:
            self.assertEqual([item for item in os.listdir(folder) if item == part], [part])
            folder = os.path.join(folder, part)
        self.assertEqual(os.listdir(folder), ["app"])
        self.assertEqual(outputs.relative_in(repo, self.deps, paths.target_key(repo)), names.OUTPUT_ROOT_SLASH + "/app/")
        self.assertEqual(place.path("consents/consent.json"), os.path.join(place.dir, "consents", "consent.json"))

    def test_output_home_must_match_the_home_base(self):
        deps = deps_mod.default_deps(home_base=os.path.join(self.root, "elsewhere"), env={})
        with self.assertRaises(BBError) as caught:
            outputs.output_home(deps)
        self.assertEqual(caught.exception.exit_code, 13)


class NameCollision(Base):
    def test_same_site_name_in_one_repository(self):
        # 同じリポジトリの下の同じ名前のフォルダは、後の方だけ対象の鍵の先頭を付けて分ける（記録した名前は使い続ける）
        repo = self.folder("work", "mono", git=True)
        first = self.folder("work", "mono", "a", "web")
        second = self.folder("work", "mono", "b", "Web")
        self.assertEqual(self.prepare(first).dir, self.repo_dir(repo, "web"))
        place = self.prepare(second)
        self.assertEqual(place.dir, self.repo_dir(repo, "Web-" + paths.target_key(second)[:8]))
        self.assertEqual(self.prepare(first).name, "web")
        self.assertEqual(self.resolve(second).name, place.name)

    def test_same_name_in_other_bases_is_not_a_collision(self):
        one = self.folder("one", "app", git=True)
        two = self.folder("two", "app", git=True)
        self.assertEqual(self.prepare(one).name, "app")
        self.assertEqual(self.prepare(two).name, "app")

    def test_same_site_name_at_home(self):
        one = self.folder("one", "site")
        two = self.folder("two", "site")
        self.assertEqual(self.prepare(one).dir, self.home_dir("site"))
        self.assertEqual(self.prepare(two).dir, self.home_dir("site-" + paths.target_key(two)[:8]))

    def test_same_long_name(self):
        # 上限まで長い名前どうしが重なっても、鍵の先頭を足した名前が上限に収まり、記録を読み直せる（読めないと、承諾の記録を見失う）
        for text in ("a" * 80, "漢" * 70, "é" * 100):
            with self.subTest(text=text[:1]):
                one, two = self.folder("one", text), self.folder("two", text)
                first, second = self.prepare(one), self.prepare(two)
                suffix = "-" + paths.target_key(two)[:8]
                self.assertNotEqual(first.dir, second.dir)
                self.assertTrue(second.name.endswith(suffix))
                self.assertTrue(first.name.startswith(second.name[: -len(suffix)]))
                for target, place in ((one, first), (two, second)):
                    self.assertLessEqual(len(place.name), outputs.NAME_MAX_CHARS)
                    self.assertLessEqual(len(place.name.encode("utf-8")), outputs.NAME_MAX_BYTES)
                    self.assertEqual(outputs.load_record(self.deps, paths.target_key(target))["name"], place.name)
                    self.assertEqual(self.prepare(target).dir, place.dir)


class Unusable(Base):
    def test_link_in_the_way_goes_home_and_stays(self):
        # 途中のリンク（リポジトリに仕込まれた物を含む）の先には書かず、ホーム側に置く。リンクを外した後も同じ場所を使う
        repo = self.folder("work", "app", git=True)
        elsewhere = self.folder("elsewhere")
        link = os.path.join(repo, ".agent")
        make_dir_link(link, elsewhere)
        place = self.prepare(repo)
        self.assertEqual((place.kind, place.reason, place.dir), ("home", outputs.REASON_UNUSABLE, self.home_dir("app")))
        self.assertIn("リンクかフォルダでない物がある", place.fallback_line())
        self.assertEqual(os.listdir(elsewhere), [])
        os.rmdir(link) if os.name == "nt" else os.remove(link)
        self.assertEqual(self.resolve(repo).dir, self.home_dir("app"))
        self.assertIsNone(outputs.relative_in(repo, self.deps, paths.target_key(repo)))

    def test_file_in_the_way_goes_home(self):
        repo = self.folder("work", "app", git=True)
        with open(os.path.join(repo, ".agent"), "w", encoding="utf-8") as handle:
            handle.write("file")
        self.assertEqual(self.resolve(repo).reason, outputs.REASON_UNUSABLE)

    def test_consents_folder_in_the_way_goes_home(self):
        # 承諾を置くフォルダだけがリンクかファイルでも、対象の中には置かない（承諾書を別の場所に書かない）
        for name in ("link", "file"):
            with self.subTest(case=name):
                repo = self.folder("work", "app-" + name, git=True)
                folder = self.folder("work", "app-" + name, *names.OUTPUT_ROOT_RELATIVE, "app-" + name)
                consents = os.path.join(folder, outputs.CONSENTS_DIR)
                if name == "link":
                    make_dir_link(consents, self.folder("elsewhere-consents"))
                else:
                    with open(consents, "w", encoding="utf-8") as handle:
                        handle.write("file")
                place = self.prepare(repo)
                self.assertEqual((place.kind, place.reason, place.dir), ("home", outputs.REASON_UNUSABLE, self.home_dir("app-" + name)))
        self.assertEqual(os.listdir(self.folder("elsewhere-consents")), [])

    def test_reports_folder_in_the_way_is_refused(self):
        # 報告書のフォルダの名前のファイルかリンクがあれば書かない（呼び手がホーム側に置く）
        repo = self.folder("work", "app", git=True)
        place = self.prepare(repo)
        with open(place.path("20261224_reports"), "w", encoding="utf-8") as handle:
            handle.write("file")
        make_dir_link(place.path("20261225_reports"), self.folder("elsewhere-reports"))
        for day in (24, 25):
            with self.subTest(day=day), self.assertRaises(safe_io.SafeIOError):
                outputs.choose_report(place, os.path.join(self.root, "state"), RUN, date(2026, 12, day))
        self.assertEqual(os.listdir(self.folder("elsewhere-reports")), [])

    def test_home_side_never_shares_a_folder(self):
        # 報告書だけをホーム側に置くときは、いつも対象の鍵を付ける。記録は変えず、同じ名前の別の対象のフォルダと混ざらない
        repo = self.folder("work", "app", git=True)
        key = paths.target_key(repo)
        place = self.prepare(repo)
        aside = outputs.home_side(self.deps, key, repo)
        self.assertEqual((aside.kind, aside.reason, aside.dir), ("home", outputs.REASON_UNWRITABLE, self.home_dir("app-" + key[:8])))
        self.assertTrue(os.path.isdir(aside.dir))
        self.assertIsNotNone(aside.fallback_line())
        self.assertEqual(self.resolve(repo).dir, place.dir)
        self.assertEqual(self.prepare(self.folder("sites", "app")).dir, self.home_dir("app"))

    def test_unwritable_repository_goes_home(self):
        # 読み取り専用などで対象の中にフォルダを作れないときも、ホーム側に置いて続ける（報告書を失わない）
        repo = self.folder("work", "app", git=True)
        real = safe_io.ensure_dir

        def refuse(path, roots):
            if safe_io.is_within(os.path.abspath(path), repo):
                raise safe_io.SafeIOError("io", "作れません")
            return real(path, roots)

        with mock.patch.object(safe_io, "ensure_dir", side_effect=refuse):
            place = self.prepare(repo)
        self.assertEqual((place.kind, place.reason, place.dir), ("home", outputs.REASON_UNWRITABLE, self.home_dir("app")))
        self.assertIn("フォルダを作れない", place.fallback_line())
        self.assertEqual(self.resolve(repo).dir, self.home_dir("app"))


class Records(Base):
    def test_broken_record_is_ignored(self):
        repo = self.folder("work", "app", git=True)
        key = paths.target_key(repo)
        self.prepare(repo)
        record = outputs.record_path(self.deps, key)
        doc = outputs.load_record(self.deps, key)
        self.assertEqual((doc["kind"], doc["name"], doc["base"]), ("repo", "app", safe_io.to_slash(self.repo_dir(repo, "")).rstrip("/")))
        for change in ({"name": "../escape"}, {"name": "a/b"}, {"kind": "other"}, {"schema": "bb.output/9"}, {"extra": 1}):
            with self.subTest(change=change):
                with open(record, "w", encoding="utf-8") as handle:
                    json.dump(dict(doc, **change), handle, ensure_ascii=False)
                self.assertIsNone(outputs.load_record(self.deps, key))
                self.assertEqual(self.resolve(repo).name, "app")
        with open(record, "w", encoding="utf-8") as handle:
            handle.write("{")
        self.assertIsNone(outputs.load_record(self.deps, key))

    def test_moved_target_does_not_reuse_the_record(self):
        # 記録の対象の実体パスが違えば使わない（別の場所の記録で、別のフォルダに書かない）
        repo = self.folder("work", "app", git=True)
        key = paths.target_key(repo)
        self.prepare(repo)
        other = self.folder("work", "other", git=True)
        place = outputs.resolve(self.deps, key, other, boundary=self.root)
        self.assertEqual(place.dir, self.repo_dir(other, "other"))

    def test_recorded_folder(self):
        # 決めた場所のフォルダ: 記録が無い・まだ作っていない・途中がリンクになった、を見分ける（リンクの先は見ない）
        repo = self.folder("work", "app", git=True)
        key = paths.target_key(repo)
        self.assertEqual(outputs.recorded_folder(self.deps, key), (None, None, True))
        place = self.prepare(repo)
        record, folder, plain = outputs.recorded_folder(self.deps, key)
        self.assertEqual((record["name"], os.path.normcase(os.path.abspath(folder)), plain), ("app", os.path.normcase(place.dir), True))
        shutil.rmtree(os.path.join(repo, ".agent"))
        self.assertEqual(outputs.recorded_folder(self.deps, key)[1:], (None, True))
        elsewhere = self.folder("elsewhere-moved")
        os.makedirs(os.path.join(elsewhere, *names.OUTPUT_ROOT_RELATIVE[1:], "app"))
        make_dir_link(os.path.join(repo, ".agent"), elsewhere)
        self.assertEqual(outputs.recorded_folder(self.deps, key)[1:], (None, False))

    def test_unknown_reports(self):
        # この端末の記録に無い報告書を、フォルダごとに数える（対象のリポジトリに初めから入っていた物を含む。名前は返さない）
        repo = self.folder("work", "app", git=True)
        place = self.prepare(repo)
        target_dir = os.path.join(self.root, "state")
        roots = safe_io.Roots([self.root])
        self.assertEqual(outputs.unknown_reports(place, target_dir), [])
        folder, files = outputs.choose_report(place, target_dir, RUN, date(2026, 12, 24))
        safe_io.ensure_dir(folder, roots)
        for name in files.values():
            safe_io.write_text(os.path.join(folder, name), "x\n", roots)
        outputs.save_report(target_dir, RUN, folder, files, dict((key, "0" * 64) for key in files), 1, jsonio.iso_utc(NOW), roots, outputs.COVERAGE_AUDIT)
        self.assertEqual(outputs.unknown_reports(place, target_dir), [])
        planted = (("20261224_reports", ("Report_app_20261224_9.html", "notes.txt")), ("20261101_reports", ("detail.md", "summary_2.md", "REPORT_app.HTML")),
                   ("20261103_REPORTS", ("a.htm", ".hidden")), ("2026_reports", ("detail.md",)), ("consents", ("detail.md",)))
        for day, items in planted:
            safe_io.ensure_dir(place.path(day), roots)
            for name in items:
                safe_io.write_text(os.path.join(place.path(day), name), "x\n", roots)
        # 名前や拡張子を変えた物も、フォルダの大文字小文字の違う綴りも数える
        self.assertEqual(outputs.unknown_reports(place, target_dir), [("20261101_reports", 3), ("20261103_reports", 2), ("20261224_reports", 2), (None, 1)])
        # リンクの yyyyMMdd_reports は、中を見ずに 1 と数える。直下のファイルも数える（consents は数えない）
        safe_io.write_text(place.path("Report_app_20261101.html"), "x\n", roots)
        elsewhere = self.folder("elsewhere-reports")
        for number in range(3):
            with open(os.path.join(elsewhere, "%d.md" % number), "w", encoding="utf-8") as handle:
                handle.write("x\n")
        make_dir_link(place.path("20261102_reports"), elsewhere)
        self.assertEqual(outputs.unknown_reports(place, target_dir)[1:3], [("20261102_reports", 1), ("20261103_reports", 2)])
        self.assertEqual(outputs.unknown_reports(place, target_dir)[-1], (None, 2))

    def test_reports_folder_name(self):
        self.assertEqual(outputs.reports_dir_name(date(2026, 12, 4)), "20261204_reports")
        for name, expected in (("20261204_reports", True), ("reports", False), ("2026124_reports", False), ("20261204_reports2", False), (None, False)):
            self.assertEqual(outputs.is_reports_dir_name(name), expected, name)

    def test_choose_report_numbers(self):
        # 同じ日の番号: 3 ファイルのどれも無い番号を選ぶ（1 つでも残っていれば飛ばす）。同じ実行は記録した名前を使う
        repo = self.folder("work", "My.App", git=True)
        place = self.prepare(repo)
        target_dir = os.path.join(self.root, "state")
        day = date(2026, 12, 24)
        folder, files = outputs.choose_report(place, target_dir, RUN, day)
        self.assertEqual((folder, files), (place.path("20261224_reports"), {"html": "Report_My.App_20261224.html", "summary": "summary.md", "detail": "detail.md"}))
        safe_io.ensure_dir(folder, place.roots())
        safe_io.write_text(os.path.join(folder, "detail.md"), "x\n", place.roots())
        safe_io.write_text(os.path.join(folder, "Report_My.App_20261224_2.html"), "x\n", place.roots())
        folder, files = outputs.choose_report(place, target_dir, RUN, day)
        self.assertEqual(files, {"html": "Report_My.App_20261224_3.html", "summary": "summary_3.md", "detail": "detail_3.md"})
        roots = safe_io.Roots([self.root])
        outputs.save_report(target_dir, RUN, folder, files, dict((key, "0" * 64) for key in files), 1, jsonio.iso_utc(NOW), roots, outputs.COVERAGE_AUDIT)
        # 日をまたいで同じ実行の報告書を作り直しても、同じ名前
        self.assertEqual(outputs.choose_report(place, target_dir, RUN, date(2026, 12, 25)), (folder, files))
        self.assertEqual(outputs.choose_report(place, target_dir, OTHER_RUN, date(2026, 12, 25))[0], place.path("20261225_reports"))
        self.assertEqual(outputs.report_label(target_dir, RUN), RUN + "（20261224_reports/Report_My.App_20261224_3.html）")
        self.assertEqual(outputs.report_label(target_dir, LEGACY_RUN), LEGACY_RUN)
        # 記録が別の置き場所を指していれば使わない
        other = self.prepare(self.folder("work", "other", git=True))
        self.assertEqual(outputs.choose_report(other, target_dir, RUN, day)[0], other.path("20261224_reports"))

    def test_too_many_reports_of_the_day(self):
        """同じ日の番号が尽きたときは、書く場所の失敗として上げる（呼び手がホーム側に書く）"""
        place = self.prepare(self.folder("work", "full", git=True))
        with mock.patch.object(outputs, "MAX_REPORTS_PER_DAY", 3), mock.patch.object(safe_io, "exists", return_value=True):
            with self.assertRaises(safe_io.SafeIOError):
                outputs.choose_report(place, os.path.join(self.root, "state"), RUN, date(2026, 12, 24))

    def test_reported_runs(self):
        target_dir = os.path.join(self.root, "state")
        roots = safe_io.Roots([self.root])
        record = {
            "schema": outputs.REPORT_SCHEMA,
            "run_id": RUN,
            "created_at": jsonio.iso_utc(NOW),
            "dir": "C:/x/20261224_reports",
            "files": {"html": "Report_app_20261224.html", "summary": "summary.md", "detail": "detail.md"},
            "sha256": dict((name, "0" * 64) for name in outputs.REPORT_FILES),
            "ledger_seq": 3,
            "coverage": outputs.COVERAGE_RETEST,
        }
        for run_id, doc in ((RUN, record), (OTHER_RUN, dict(record, run_id=RUN))):
            path = outputs.report_record_path(target_dir, run_id)
            safe_io.ensure_dir(os.path.dirname(path), roots)
            safe_io.write_json(path, doc, roots)
        os.makedirs(os.path.join(target_dir, outputs.LEGACY_REPORTS_DIR, LEGACY_RUN))
        os.makedirs(os.path.join(target_dir, outputs.LEGACY_REPORTS_DIR, "memo"))
        self.assertEqual(outputs.load_report(target_dir, RUN), record)
        # 実行 ID の合わない記録は使わない。版 0.1.0 の reports/<R>/ は報告書のある実行として数える
        self.assertIsNone(outputs.load_report(target_dir, OTHER_RUN))
        self.assertEqual([outputs.has_report(target_dir, run_id) for run_id in (RUN, OTHER_RUN, LEGACY_RUN, "memo", "../x")], [True, False, True, False, False])
        self.assertEqual(outputs.reported_runs(target_dir), [LEGACY_RUN, RUN])
        self.assertEqual(outputs.reported_runs(os.path.join(self.root, "none")), [])


class OwnPlaces(unittest.TestCase):
    ROWS = (
        (".agent/.local/plugins/anaguma", True), (".agent/.local/plugins/anaguma/app/consents/a.pdf", True),
        ("sub/repo/.agent/.local/plugins/anaguma/app/detail.md", True), (".Agent/.LOCAL/Plugins/Anaguma", True),
        (".agent/.local/plugins", False), (".agent/.local/plugins/other/a.md", False), (".agent/.local/plugins/anaguma2/a.md", False),
        (".agent/x/.local/plugins/anaguma", False), ("plugins/anaguma", False), ("", False),
    )

    def test_rows(self):
        """成果物の置き場所の照合: どの深さでも、大文字小文字によらず。途中のフォルダと似た名前は当てない"""
        for path, expected in self.ROWS:
            with self.subTest(path=path):
                self.assertEqual(names.in_output_root(path.split("/")), expected)


class Within(Base):
    def test_writes_are_limited_to_the_folder(self):
        repo = self.folder("work", "app", git=True)
        place = self.prepare(repo)
        roots = place.roots()
        safe_io.ensure_dir(place.path("consents"), roots)
        safe_io.write_text(place.path("consents/a.md"), "ok\n", roots)
        self.assertEqual(safe_io.read_text(place.path("consents/a.md")), "ok\n")
        refused = (
            os.path.join(repo, "app.py"),
            os.path.join(repo, ".gitignore"),
            os.path.join(repo, ".git", "config"),
            os.path.join(repo, ".agent", "memo.md"),
            os.path.join(os.path.dirname(place.dir), "memo.md"),
            place.dir + "2.md",
            os.path.join(place.dir, "..", "memo.md"),
        )
        for path in refused:
            with self.subTest(path=os.path.relpath(path, repo)):
                with self.assertRaises(safe_io.SafeIOError):
                    safe_io.write_text(path, "x\n", roots)
                self.assertFalse(os.path.exists(path))

    def test_deny_still_wins(self):
        inside = self.folder("base", "dir")
        roots = safe_io.Roots([os.path.join(self.root, "base")], deny=[inside], within=[inside])
        with self.assertRaises(safe_io.SafeIOError):
            safe_io.write_text(os.path.join(inside, "a.txt"), "x\n", roots)


if __name__ == "__main__":
    unittest.main()
