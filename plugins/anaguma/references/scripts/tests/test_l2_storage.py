# L2: データ面の保存先（AC-03・U8・U9・INV-46・47・49。08-impl-contracts の 4.2・7.4、09-phase3-plan の 1 章）
# - 一時のフォルダに cwd 用のリポジトリ・対象・worktree・入れ子・junction を作り、audit を流れ（l2lib.Flow）で通す。
#   除外の確かめは本物の git の check-ignore（Deps.git は試験の HOME の git。利用者の HOME と設定に触れない）
# - 表 tables/ac03_l2_storage.json: cwd 6 種 × 除外 7 状態 × 区分 × 対話の代表の組。期待は B05 の保存先（種類・理由・パス）と
#   表示の 1 行・対象のフォルダの場所（顧客は customers/ の下）・報告書の置き場・対象の不変・基点が対象の配下 0（INV-46）・
#   除外されていないリポジトリへの書き込み 0（INV-47）
# - グローバルの除外（core.excludesFile）は、試験の中の HOME の .gitconfig で作る（U-02 の推奨どおりホーム側）
# - 判定に効くファイル（範囲・計画・承認）を保存先のリポジトリで書き換える・登録を消すと、使わずに止める（INV-49）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from core import names, outputs, paths, registry, safe_io  # noqa: E402
from preflight import preflight  # noqa: E402
from tree import git_ro  # noqa: E402

TABLE = "ac03_l2_storage.json"
REPO_README = {"README.md": "workspace\n"}
EXCLUDE_LINE = ".claude/.local/\n"
PROBE = ".claude/.local/plugins/anaguma/.bb-probe"


def make_junction(source, link):
    """フォルダへのリンク（POSIX はシンボリックリンク、Windows は作れなければ junction）。作れなければ False"""
    try:
        os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError, AttributeError):
        pass
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(source, link)
            return True
        except (OSError, ImportError, AttributeError):
            return False
    return False


def missing_git(argv, cwd):
    """git が無い環境（Deps.git の実行器。どの呼び出しも git_missing）"""
    return git_ro.RawResult(None, "", "", git_ro.GIT_MISSING)


def init_with_exclusion(sb, path, exclusion):
    """除外の状態を持つリポジトリを作る（準備の git だけを使う）"""
    files = dict(REPO_README)
    if exclusion in ("gitignore", "tracked", "git_missing"):
        files[".gitignore"] = EXCLUDE_LINE
    elif exclusion == "negated":
        files[".gitignore"] = ".claude/.local/*\n!.claude/.local/plugins/\n"
    elif exclusion not in ("none", "info_exclude"):
        raise ValueError("未知の除外の状態: %r" % (exclusion,))
    sb.init_repo(path, files)
    if exclusion == "info_exclude":
        tl.write(os.path.join(path, ".git", "info", "exclude"), EXCLUDE_LINE)
    if exclusion == "tracked":
        tl.write(os.path.join(path, ".claude", ".local", "keep.txt"), "tracked\n")
        sb.git(["add", "-f", ".claude/.local/keep.txt"], path)
        sb.git(["commit", "-q", "-m", "keep"], path)
    return path


def files_under(root):
    """root の下のファイルの相対パスの集合（無ければ空）"""
    found = set()
    if not os.path.isdir(root):
        return found
    for folder, _dirs, files in os.walk(root):
        for name in files:
            found.add(os.path.relpath(os.path.join(folder, name), root).replace("\\", "/"))
    return found


def target_record(root):
    """対象のリポジトリの本体の記録（報告書と承諾の置き場所と .git/index を除く）"""
    return tl.body_digest(root)


def slash_key(path):
    return os.path.normcase(safe_io.to_slash(path)).replace("\\", "/")


class StorageChecks(object):
    """B05 の保存先と、流れの後の置き場所の確かめ"""

    def preflight_env(self, flow):
        env = flow.last_envelope("preflight run")
        self.assertIsNotNone(env, "preflight run がありません")
        return env

    def assert_storage(self, flow, kind, reason, data_root, label):
        env = self.preflight_env(flow)
        self.assertEqual(env["exit"], 0, "%s: B05 %r" % (label, env.get("display")))
        data = env["data"]
        self.assertEqual((data["data_root_kind"], data["data_root_reason"]), (kind, reason), "%s: %r" % (label, env["display"][:2]))
        self.assertEqual(slash_key(data["data_root"]), slash_key(data_root), label)
        lines = [line for line in env["display"] if line.startswith("診断の記録の保存先: ")]
        self.assertEqual(len(lines), 1, "%s: 保存先の表示は 1 行（%r）" % (label, env["display"]))
        expected = "診断の記録の保存先: " + data["data_root"] + "（" + preflight.ROOT_REASON_LABELS[reason] + "）"
        self.assertEqual(lines[0], expected, label)
        return data

    def assert_placed(self, flow, data_root, target, customer, label):
        """対象のフォルダ・報告書・登録簿が決めた保存先にあり、基点が対象の配下に無い（INV-46）"""
        self.assertTrue(flow.finished, label)
        end = flow.last_envelope("session end")
        self.assertEqual(end["exit"], 0, "%s: %r" % (label, end.get("display")))
        target_dir = flow.target_dir()
        self.assertIsNotNone(target_dir, label)
        middle = "/customers/" if customer else "/targets/"
        rel = slash_key(target_dir)[len(slash_key(data_root)):]
        self.assertTrue(slash_key(target_dir).startswith(slash_key(data_root) + "/"), "%s: %s" % (label, target_dir))
        self.assertTrue(rel.startswith(middle), "%s: %s" % (label, rel))
        if customer:
            self.assertRegex(rel, r"^/customers/[a-z0-9-]+-[0-9a-f]{8}/targets/[a-z0-9-]+-[0-9a-f]{8}$", label)
        # この実行の報告書は、データ面でなく成果物の置き場所（対象のリポジトリの直下か、ホーム側）の yyyyMMdd_reports/ にある。
        # 同じ日の 2 回目の実行は番号が付く（前の報告書は残る）
        self.assertFalse(os.path.exists(os.path.join(target_dir, "reports")), label)
        own = flow.own_report()
        self.assertEqual(sorted(own), ["detail", "html", "summary"], label)
        root, _why = paths.find_repo_root(safe_io.realpath(target))
        base = root or flow.sb.home
        place = os.path.join(base, *(names.OUTPUT_ROOT_RELATIVE + (os.path.basename(target),)))
        for path in own.values():
            self.assertTrue(os.path.isfile(path), label)
            self.assertEqual(slash_key(os.path.dirname(os.path.dirname(path))), slash_key(place), label)
            self.assertRegex(os.path.basename(os.path.dirname(path)), r"^[0-9]{8}_reports$", label)
            self.assertIn(path, flow.report_files(), label)
        self.assertFalse(safe_io.is_within(safe_io.realpath(data_root), safe_io.realpath(target)), "%s: 基点が対象の配下（INV-46）" % label)
        # 登録簿（制御面）は保存先によらずホーム側
        self.assertTrue(os.path.isfile(paths.registry_target_path(flow.deps, flow.target_key())), label)


class StorageResolution(StorageChecks, unittest.TestCase):
    def test_ac03_storage_rows(self):
        for row in tl.load_table(TABLE):
            with self.subTest(id=row["id"]):
                self._row(row)

    def _scenario(self, sb, row):
        """(cwd, リポジトリのルートか None, 対象, git が無いか)"""
        given = row["input"]
        kind = given["cwd"]
        exclusion = given["exclusion"]
        repo_root = None
        target_git = exclusion != "git_missing"
        target = sb.path("tgt")
        if kind == "target_inside":
            extra = {".gitignore": "*.log\nbuild/\n" + EXCLUDE_LINE} if exclusion == "gitignore" else None
            tl.build_repos.build_version_at(target, "before", git=sb.git, extra=extra)
            return os.path.join(target, "lib"), None, target, False
        tl.build_repos.build_version_at(target, "before", git=sb.git if target_git else None)
        if kind == "outside_repo":
            repo_root = init_with_exclusion(sb, sb.path("ws"), exclusion)
            cwd = os.path.join(repo_root, "sub")
        elif kind == "no_repo":
            cwd = sb.path("plain", "sub")
        elif kind == "link_in_path":
            r2 = init_with_exclusion(sb, sb.path("r2"), exclusion)
            os.makedirs(os.path.join(r2, "area", "sub"))
            os.makedirs(sb.path("plain"))
            if not make_junction(os.path.join(r2, "area"), sb.path("plain", "linked")):
                self.skipTest(l2lib.env_skip_reason("フォルダへのリンク（symlink・junction）を作れない"))
            cwd = sb.path("plain", "linked", "sub")
            # リンクの先のリポジトリ（除外済み）にも何も置かないことを確かめる（INV-47）
            repo_root = r2
        elif kind == "worktree":
            ws = init_with_exclusion(sb, sb.path("ws"), exclusion)
            sb.git(["worktree", "add", "-q", sb.path("wt")], ws)
            self.assertTrue(os.path.isfile(sb.path("wt", ".git")), "worktree の .git がファイルでない")
            repo_root = sb.path("wt")
            cwd = os.path.join(repo_root, "sub")
        elif kind == "nested":
            outer = init_with_exclusion(sb, sb.path("outer"), "none")
            repo_root = init_with_exclusion(sb, os.path.join(outer, "inner"), exclusion)
            cwd = os.path.join(repo_root, "x")
        else:
            raise ValueError("未知の cwd: %r" % (kind,))
        if not os.path.isdir(cwd):
            os.makedirs(cwd)
        return cwd, repo_root, target, not target_git

    def _flow(self, sb, row, cwd, target, git_missing, attended):
        asset = row["input"]["asset"]
        inputs = {"consent-1.txt": l2lib.customer_consent_input()} if asset == "customer" else {}
        flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=cwd, attended=attended,
                          answers={"asset_class": asset}, inputs=inputs)
        if git_missing:
            flow.deps = flow.deps.replace(git=missing_git)
        return flow

    def _row(self, row):
        sb = tl.Sandbox()
        try:
            cwd, repo_root, target, git_missing = self._scenario(sb, row)
            expect = row["expect"]
            customer = row["input"]["asset"] == "customer"
            data_root = os.path.join(sb.path(*expect["root"].split("/")), *paths.DATA_ROOT_RELATIVE) if expect["root"] else sb.base
            before = target_record(target)
            local_before = files_under(os.path.join(repo_root, ".claude")) if repo_root else set()
            runs = [True] if row["input"]["attended"] else [True, False]
            for index, attended in enumerate(runs):
                label = "%s（%d 回目・%s）" % (row["id"], index + 1, "対話" if attended else "非対話")
                flow = self._flow(sb, row, cwd, target, git_missing, attended)
                flow.run()
                reason = expect["reason"] if index == 0 else expect["second_reason"]
                self.assert_storage(flow, expect["kind"], reason, data_root, label)
                self.assert_placed(flow, data_root, target, customer, label)
                # 報告書に、診断したコードの版（HEAD のコミット）が出る。git が無ければ、無いと書く
                revision = "Git の版の記録なし（" if git_missing else "コミット %s（" % sb.git(["rev-parse", "HEAD"], target).stdout.strip()[:12]
                self.assertIn("\n- 対象の版: " + revision, flow.own_texts()["detail"], label)
                if not attended:
                    self.assertNotIn("AskUserQuestion", flow.tools(), label)
                self.assertEqual(target_record(target), before, "%s: 対象が変わりました" % label)
                if expect["kind"] == "home" and repo_root:
                    # 除外されていないリポジトリには何も置かない（INV-47）
                    self.assertEqual(files_under(os.path.join(repo_root, ".claude")), local_before, label)
        finally:
            sb.close()


class FromTheFirstRelease(StorageChecks, unittest.TestCase):
    """版 0.1.0 で診断した顧客の対象を、この版で診断する"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.addCleanup(self.sb.close)
        self.target = self.sb.path("tgt")
        tl.build_repos.build_version_at(self.target, "before", git=self.sb.git)

    def flow(self, **options):
        flow = l2lib.Flow(mode="audit", hook=None, sandbox=self.sb, target=self.target, answers={"asset_class": "customer"},
                          inputs={"consent-1.txt": l2lib.customer_consent_input()}, **options)
        flow.run()
        return flow

    def to_the_old_shape(self, first):
        """この版で作った記録を、版 0.1.0 の形に置き換える: 報告書は対象フォルダの reports/<R>/（2 ファイル）・承諾は対象フォルダの
        consent.json（期間つき）。成果物の置き場所の記録は無い。(報告書のフォルダ, 承諾の記録のパス)"""
        target_dir, key, own = first.target_dir(), first.target_key(), first.own_report()
        reports = os.path.join(target_dir, "reports", first.run_id)
        os.makedirs(reports)
        for name in ("summary", "detail"):
            shutil.copyfile(own[name], os.path.join(reports, name + ".md"))
        record = safe_io.read_json(outputs.resolve(first.deps, key, self.target).path("consents/consent.json"))
        record.pop("document")
        record.update(schema="bb.consent/1", period={"start": "2026-01-01", "end": "2099-12-31", "hours": None})
        shutil.rmtree(os.path.join(self.target, ".agent"))
        os.remove(outputs.record_path(first.deps, key))
        os.remove(outputs.report_record_path(target_dir, first.run_id))
        registry.write_registered(first.deps, key, target_dir, "consent.json", "consent", record, first.run_id)
        return reports, os.path.join(target_dir, "consent.json")

    def test_old_state_is_kept_and_not_used(self):
        """前の承諾の記録は使わず、対象に何も書かずに止めて scope-only を案内する。案内のとおり記録し直すと診断でき、報告書と承諾は対象の
        リポジトリの .agent/.local の下に置く。前の版の報告書と承諾は、消さず・変えない"""
        first = self.flow()
        reports, old_consent = self.to_the_old_shape(first)
        kept = (tl.raw_digest(reports), safe_io.read_bytes(old_consent))
        body = target_record(self.target)

        stopped = self.flow()
        env = stopped.last_envelope("preflight run")
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, "CONSENT_MISSING"))
        self.assertIn("scope-only", env["stop"]["next"])
        self.assertFalse(os.path.exists(os.path.join(self.target, ".agent")))

        scoped = self.flow(args='target="%s" scope-only' % safe_io.to_slash(self.target), stop_at=["work next"])
        kinds = [" ".join(rest.split(" ")[:2]) for rest in scoped.commands()]
        self.assertEqual([kind for kind in kinds if kind.startswith("consent")], ["consent template", "consent check"])
        place = outputs.resolve(scoped.deps, scoped.target_key(), self.target)
        self.assertEqual(place.kind, "repo")
        self.assertEqual(safe_io.read_json(place.path("consents/consent.json"))["schema"], "bb.consent/2")

        last = self.flow()
        self.assertEqual(last.last_envelope("session end")["exit"], 0)
        self.assertEqual(last.last_envelope("report render")["data"]["previous_report"], first.run_id)
        self.assertIn("- 前回の報告書: %s\n" % first.run_id, last.own_texts()["detail"])
        self.assertEqual(sorted(last.own_report()), ["detail", "html", "summary"])
        self.assertTrue(all(safe_io.is_within(safe_io.realpath(path), safe_io.realpath(place.dir)) for path in last.own_report().values()))
        self.assertEqual((tl.raw_digest(reports), safe_io.read_bytes(old_consent)), kept)
        self.assertEqual(target_record(self.target), body)


class GlobalExclude(StorageChecks, unittest.TestCase):
    def test_ac03_home_gitconfig_excludes(self):
        sb = tl.Sandbox()
        self.addCleanup(sb.close)
        ws = init_with_exclusion(sb, sb.path("ws"), "none")
        ignore_file = os.path.join(sb.home, "bb-global-ignore")
        tl.write(ignore_file, EXCLUDE_LINE)
        tl.write(os.path.join(sb.home, ".gitconfig"), "[core]\n\texcludesFile = %s\n" % safe_io.to_slash(ignore_file))
        # 試験の HOME の設定を git が読んでいる（除外が効く状態で、なおホーム側に置くことを確かめるため）
        done = sb.git(["check-ignore", "-v", PROBE], ws, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("bb-global-ignore", done.stdout)
        detail = git_ro.exclusion_detail(ws, sb.deps(git=sb.runner()))
        self.assertEqual((detail["state"], detail["reason"]), (paths.NOT_EXCLUDED, "outside_repo_source"))
        self.assertTrue(safe_io.is_within(safe_io.realpath(sb.home), sb.root), "git の HOME は試験の一時のフォルダ")
        cwd = os.path.join(ws, "sub")
        os.makedirs(cwd)
        flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, cwd=cwd)
        target = flow.build_target("before")
        before = target_record(target)
        flow.run()
        self.assert_storage(flow, "home", "not_excluded", sb.base, "グローバルの除外だけ")
        self.assert_placed(flow, sb.base, target, False, "グローバルの除外だけ")
        self.assertFalse(os.path.exists(os.path.join(ws, ".claude")), "除外されていないリポジトリに書いた（INV-47）")
        self.assertEqual(target_record(target), before)


def codes_of(envelope):
    """封筒の理由コード（reasons と stop の code）"""
    found = list(envelope.get("reasons") or [])
    if envelope.get("stop"):
        found.append(envelope["stop"].get("code"))
    return found


def rewrite(path, old=None, new=None):
    """判定に効くファイルを書き換える（old → new。old が無ければ末尾に空白を 1 つ足す）"""
    with open(path, "rb") as handle:
        data = handle.read()
    if old is None:
        changed = data + b" "
    else:
        if data.count(old) != 1:
            raise AssertionError("書き換える箇所が 1 つでない: %r" % (old,))
        changed = data.replace(old, new)
    with open(path, "wb") as handle:
        handle.write(changed)


class PlantedDecisionFiles(StorageChecks, unittest.TestCase):
    """保存先のリポジトリ（除外済み）の判定に効くファイルを、登録簿の外で書き換える・登録を消す（INV-49）。行は順に同じ対象で回す"""

    def test_ac03_inv49_planted_files(self):
        sb = tl.Sandbox()
        self.addCleanup(sb.close)
        ws = init_with_exclusion(sb, sb.path("ws"), "gitignore")
        cwd = os.path.join(ws, "sub")
        os.makedirs(cwd)
        data_root = os.path.join(ws, *paths.DATA_ROOT_RELATIVE)
        first = l2lib.Flow(mode="audit", hook=None, sandbox=sb, cwd=cwd, answers={"asset_class": "self"})
        target = first.build_target("before")
        first.run()
        self.assert_storage(first, "repo", "excluded", data_root, "1 回目")
        self.assert_placed(first, data_root, target, False, "1 回目")
        target_dir = first.target_dir()
        scope_path = os.path.join(target_dir, "scope.json")
        # 証明書の検証を外す書き換え（登録簿の外の変更。形は正しいまま）
        rewrite(scope_path, b'"tls_verify":true', b'"tls_verify":false')

        with self.subTest(id="inv49-l2-001"):
            # 書き換えた範囲で非対話: 承認記録つきの範囲として使わず、開始しない
            flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=cwd, attended=False)
            flow.run()
            self._assert_not_started(flow)

        with self.subTest(id="inv49-l2-002"):
            # 書き換えた範囲で対話: 「未確認」として使わず、区分を聞き直してから進む
            flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=cwd, answers={"asset_class": "self"})
            flow.run()
            show = flow.last_envelope("scope show")
            self.assertEqual(show["data"]["scope_status"], registry.FILE_MISMATCH)
            self.assertIn("範囲: 記録が登録簿と一致しないため使いません（未確認）", show["display"])
            self.assertIn("ask make --run %s --step asset" % flow.run_id, flow.commands())
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            obj, status = registry.read_registered(flow.deps, flow.target_key(), target_dir, "scope.json")
            self.assertEqual((status, obj["network"]["tls_verify"]), (registry.FILE_OK, True))

        with self.subTest(id="inv49-l2-003"):
            # 登録を消す（保存先のリポジトリに範囲のファイルだけが残る = 仕込んだのと同じ）→ 非対話は開始しない
            os.remove(paths.registry_target_path(first.deps, first.target_key()))
            self.assertTrue(os.path.isfile(scope_path))
            flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=cwd, attended=False)
            flow.run()
            self._assert_not_started(flow)

        for row_id, name in (("inv49-l2-004", "plan.json"), ("inv49-l2-005", "approval.json")):
            with self.subTest(id=row_id):
                # 計画・承認を承認の後・packet の発行の前に書き換える → 確かめられない承認として packet を 1 件も作らない
                # （承認は計画ダイジェストに結び付くので、計画の書き換えも承認の確かめで止まる。検査不能〔12〕で止まってもよい）
                flow = l2lib.Flow(mode="audit", hook=None, sandbox=sb, target=target, cwd=cwd, answers={"asset_class": "self"},
                                  stop_at=["work next"])
                flow.run()
                own_run = os.path.join(flow.target_dir(), "runs", flow.run_id)
                rewrite(os.path.join(own_run, name))
                flow.stop_at = None
                flow.run()
                work = flow.envelopes("work next")[0]
                if work["exit"] != 12:
                    self.assertEqual(work["exit"], 0, work["display"])
                    self.assertIn("NOT_APPROVED", codes_of(work), work["display"])
                self.assertNotIn("Agent", flow.tools())
                self.assertEqual(flow.envelopes("ledger ingest"), [])
                # 作業フォルダ（B31 で消す前の写し）に packet のファイルが無い
                if flow.work_snapshot is not None:
                    self.assertEqual([label for label in flow.work_snapshot.labels() if label.startswith("work:packets/")], [])

    def _assert_not_started(self, flow):
        env = self.preflight_env(flow)
        self.assertEqual(env["exit"], 10, env["display"])
        self.assertNotIn("Agent", flow.tools())
        self.assertNotIn("AskUserQuestion", flow.tools())
        ran = [" ".join(rest.split(" ")[:2]) for rest in flow.commands()]
        self.assertNotIn("inventory scan", ran)
        self.assertNotIn("work next", ran)


if __name__ == "__main__":
    unittest.main()
