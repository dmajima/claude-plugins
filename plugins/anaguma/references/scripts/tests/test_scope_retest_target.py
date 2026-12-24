"""retest の target= と、作業ディレクトリから決めた対象の範囲が未登録のときの 3 要素（LD-82・付録 F の F-1・B04）。

- B04 `args validate` の表（tables/ld82_retest_target.json）: target= の絶対パス・相対パス（cwd から）・無いパス・ファイル、
  指摘 ID・ids=・report= との組み合わせ（target= が対象を決め、別の対象の ID は ARG_INVALID。8 桁が同じ別の対象・同じ報告 ID の
  別の対象があっても target= の対象に決まる）、cwd から決めた対象に範囲が無いときの 3 要素（次の手段: target= で対象を指定する）
- retest の流れ（L1。B04 → B05 → B07 → B22）: 作業領域が Git の管理下の推奨の起動（R05 の形）で、target= の retest が範囲を
  見つけて進む。target= が無いと、作業領域の Git のルートが対象になり、B04 が 3 要素を出してから B05・B07 が止める（R05 の再現）
部品は既存のもの（scope_testlib.Home・preflight_testlib.Sandbox・ledger_support の make_finding と seed_ledger）を使う。
git と claude --version は偽物で、通信をしない
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import json
import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import git_marker  # noqa: E402
import ledger_support as support  # noqa: E402
import preflight_testlib as tl  # noqa: E402
import report_support as rsupport  # noqa: E402
import scope as scope_common  # noqa: E402
import scope_testlib as lib  # noqa: E402
from core import jsonio, paths, reasons, registry, retest_hint, safe_io, window  # noqa: E402
from ledger import ledger  # noqa: E402
from preflight import preflight  # noqa: E402
from runlog import run_log  # noqa: E402
from scope import args as args_mod  # noqa: E402
from scope import scope_guard  # noqa: E402
from tree import git_ro  # noqa: E402

REPORT_TARGET = "r20261101T000000Z-aaaaaaaa"
REPORT_OTHER = "r20261102T000000Z-bbbbbbbb"
REPORT_BOTH = "r20261103T000000Z-cccccccc"
HINT_PREFIXES = ("何が起きたか: ", "影響: ", "次の手段: ")
MARKER = re.compile(r"@[A-Z0-9]+@")
# target= に入れる値の置き場所（LD-91 の (2) で B05 の起動手順と同じ文にそろえた。前は <対象の絶対パス>）
TARGET_NEXT = '/anaguma:retest target="<audit で診断した対象の絶対パス>"'
SOURCE_LABELS = {"arg": "引数", "cwd_git_root": "作業ディレクトリの Git のルート", "cwd_repo_root": "作業ディレクトリのリポジトリのルート",
                 "finding_id": "指摘 ID"}
AUDIT_RUN = "r20261122T010203Z-5e6f7a8b"
RETEST_RUN = tl.RUN


def slash(path):
    return safe_io.to_slash(path)


def hint_lines(envelope):
    return [line for line in envelope["display"] if line.startswith(HINT_PREFIXES)]


def expected_hint(target):
    return [
        "何が起きたか: " + args_mod.UNREGISTERED_WHAT % slash(target),
        "影響: " + args_mod.UNREGISTERED_IMPACT,
        "次の手段: " + retest_hint.UNREGISTERED_NEXT,
    ]


# ---- B04 の表 ----


class Places(object):
    """表の 1 行の材料（scope_testlib.Home の上に作る）: 範囲を登録した対象 target・other、範囲の無いリポジトリ plain、
    無いパス・ファイル、報告書のある実行の記録。decoy は 8 桁が target と同じ別の対象、plain_entry は範囲の無い plain の登録"""

    def __init__(self, mode="retest", decoy=False, plain_entry=False):
        self.home = lib.Home(mode=mode)
        home = self.home
        self.places = {"target": safe_io.realpath(home.target), "other": self._repo("other-repo"), "plain": self._repo("ws-repo")}
        self.missing = os.path.join(home.root, "nothing-here")
        self.file = os.path.join(home.root, "a-file.txt")
        with open(self.file, "w", encoding="utf-8") as handle:
            handle.write("not a folder\n")
        dirs = {name: self._register(name) for name in ("target", "other")}
        for name, report_id in (("target", REPORT_TARGET), ("other", REPORT_OTHER), ("target", REPORT_BOTH), ("other", REPORT_BOTH)):
            rsupport.add_report_record(dirs[name], report_id, home.roots)
        data_root = home.data_root
        if decoy:
            key = paths.target_key(self.places["target"])
            decoy_key = key[:8] + ("0" * 56 if key[8:] != "0" * 56 else "1" * 56)
            decoy_path = os.path.join(home.root, "decoy-repo")
            registry.ensure_target(home.deps, decoy_key, decoy_path, "self", None, data_root, "home", paths.target_dir(data_root, decoy_path, decoy_key))
        if plain_entry:
            real = self.places["plain"]
            key = paths.target_key(real)
            registry.ensure_target(home.deps, key, real, "self", None, data_root, "home", paths.target_dir(data_root, real, key))
        # B04 を初めて呼ぶ前の state（対象も引数も無い）に戻す
        home.update_state(target_realpath=None, target_key=None, data_root=None, data_root_kind=None, args=None)

    def close(self):
        self.home.close()

    def _repo(self, name):
        path = os.path.join(self.home.root, name)
        git_marker.make(path)
        os.makedirs(os.path.join(path, "src"))
        return safe_io.realpath(path)

    def _register(self, name):
        """audit の承認で範囲を確定したことにする（登録簿の登録と、登録簿に記録した scope.json）。対象フォルダを返す"""
        real = self.places[name]
        state = self.home.update_state(
            target_realpath=slash(real), target_key=paths.target_key(real), data_root=slash(self.home.data_root), data_root_kind="home", args=None
        )
        loc = scope_common.location(self.home.deps, state, asset_class="self", create=True)
        scope_guard.save_scope(self.home.deps, loc, scope_guard.new_scope(self.home.deps, state, "self"), lib.RUN_ID)
        return loc.target_dir

    def fill(self, template):
        """表の text の @名前@ を置き換える（表の印の形は ac11_hook_canary.json の @ENTRY@ と同じ）"""
        values = {name.upper(): slash(path) for name, path in self.places.items()}
        values.update({"MISSING": slash(self.missing), "FILE": slash(self.file)})
        values.update({short: paths.target_key(self.places[name])[:8] for short, name in (("K8", "target"), ("O8", "other"), ("P8", "plain"))})
        for name, value in values.items():
            template = template.replace("@%s@" % name, value)
        left = MARKER.search(template)
        if left:
            raise AssertionError("置き換えていない印があります: " + left.group(0))
        return template

    def cwd(self, name):
        home = self.home
        return {
            "workarea": home.workarea,
            "root": home.root,
            "plain": self.places["plain"],
            "plain_sub": os.path.join(self.places["plain"], "src"),
            "target_sub": os.path.join(self.places["target"], "src"),
        }[name]

    def validate(self, text, cwd):
        self.home.write_inbox("args.txt", text)
        capture = lib.Capture()
        with contextlib.redirect_stdout(capture.stream):
            return args_mod.validate(self.home.deps, lib.RUN_ID, "args.txt", cwd=cwd)


class RetestTargetTable(unittest.TestCase):
    def test_ld82_validate_rows(self):
        table = lib.load_table("ld82_retest_target.json")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                places = Places(mode=spec.get("mode", "retest"), decoy=spec.get("decoy", False), plain_entry=spec.get("plain_entry", False))
                try:
                    git_root = spec.get("git_root", "target")
                    places.home.git.root = places.places[git_root] if git_root else None
                    places.home.git.missing = spec.get("git_missing", False)
                    envelope = places.validate(places.fill(spec["text"]), places.cwd(spec.get("cwd", "workarea")))
                    self.check_row(places, spec, row["expect"], envelope)
                finally:
                    places.close()

    def check_row(self, places, spec, expect, envelope):
        state = places.home.state()
        if not expect["ok"]:
            self.assertEqual((envelope["exit"], envelope["ok"], envelope["stop"]["code"]), (10, False, "ARG_INVALID"), envelope["display"])
            self.assertEqual(envelope["data"]["problem"], expect["problem"])
            template = args_mod.PROBLEM_TEXT[expect["problem"]]
            if "%s" in template and "detail" not in expect:
                # 候補の対象名など、試験の外で決まる細目: 文の前半と、細目に含まれる語だけを比べる
                self.assertTrue(envelope["display"][0].startswith("引数の誤り: " + template.split("%s")[0]), envelope["display"][0])
                for word in expect.get("detail_has", []):
                    self.assertIn(word, envelope["display"][0])
            else:
                detail = places.fill(expect["detail"]) if "detail" in expect else None
                self.assertEqual(envelope["display"][0], "引数の誤り: " + args_mod.ArgProblem(expect["problem"], detail).text())
            self.assertEqual([line.split(": ", 1)[0] for line in envelope["display"][-3:]], ["何が起きたか", "影響", "次の手段"])
            self.assertIn("target=<絶対パス>", envelope["stop"]["next"])
            self.assertIn(args_mod.RETEST_NEXT, envelope["stop"]["next"])
            self.assertIsNone(state["args"])
            self.assertIsNone(state["target_key"])
            return
        self.assertEqual((envelope["exit"], envelope["ok"], envelope["stop"]), (0, True, None), envelope["display"])
        data = envelope["data"]
        if expect.get("need_target"):
            self.assertTrue(data["need_target"])
            self.assertIsNone(state["target_key"])
            self.assertEqual(hint_lines(envelope), [])
            self.assertIs(data["args"][retest_hint.CWD_SCOPE_MISSING], False)
            self.assertTrue(envelope["next"][0]["path"].endswith("/inbox/target.txt"))
            return
        # B05・B13 が読む印（LD-91）は、3 要素を出したときだけ真
        self.assertIs(data["args"][retest_hint.CWD_SCOPE_MISSING], expect["hint"])
        self.assertIs(state["args"][retest_hint.CWD_SCOPE_MISSING], expect["hint"])
        real = places.places[expect["target"]]
        self.assertEqual((data["need_target"], data["target"], data["args"]["target_source"]), (False, slash(real), expect["source"]))
        self.assertEqual((state["target_realpath"], state["target_key"]), (slash(real), paths.target_key(real)))
        self.assertEqual(data["args"]["finding_ids"], [places.fill(item) for item in expect.get("finding_ids", [])])
        self.assertEqual(data["args"]["report_id"], expect.get("report_id"))
        self.assertEqual(data["args"]["non_interactive"], expect.get("non_interactive", False))
        self.assertTrue(envelope["next"][0]["command"].endswith("preflight run --run " + lib.RUN_ID))
        head = "対象: %s（%s）" % (slash(real), SOURCE_LABELS[expect["source"]])
        if expect["hint"]:
            self.assertEqual(envelope["display"], [head] + expected_hint(real))
            self.assertIn(TARGET_NEXT, envelope["display"][-1])
        else:
            self.assertEqual(envelope["display"], [head])
        self.assertEqual(envelope["reasons"], [])


# ---- retest の流れ（L1）----


class WorkspaceGit(tl.FakeGit):
    """作業領域（ws）を Git の作業ツリーとして答える偽物（R05 の形: 推奨の起動で、作業領域そのものが Git の管理下）。
    ほかの呼び出しは preflight_testlib.FakeGit と同じ（除外なし・リモートなし・ほかの場所は Git の外）"""

    def __init__(self, repo):
        tl.FakeGit.__init__(self)
        self.repo = repo

    def __call__(self, argv, cwd):
        if "--show-toplevel" in argv and safe_io.is_within(safe_io.realpath(cwd), safe_io.realpath(self.repo)):
            self.calls.append((list(argv), cwd))
            return git_ro.RawResult(0, slash(self.repo) + "\n", "", None)
        return tl.FakeGit.__call__(self, argv, cwd)


class AuditRun(object):
    """ledger_support の make_finding・seed_ledger が読む欄（deps・key・run_id・asset_class・clock・ctx）を持つ audit の実行"""

    def __init__(self, deps, key, now):
        self.deps = deps
        self.key = key
        self.run_id = AUDIT_RUN
        self.asset_class = "self"
        self.clock = support.Clock(now)

    def ctx(self):
        return run_log.target_context(self.deps, self.run_id)


class RetestTargetFlow(unittest.TestCase):
    def fresh(self):
        """一時のホームを作り、前の audit の範囲と指摘を置く。場合ごとに作り直す（B05 の記録と B22 の台帳の変化を持ち越さない）"""
        self.sb = tl.Sandbox(prefix="bb-ld82-")
        self.addCleanup(self.sb.close)
        git_marker.make(self.sb.ws)
        self.sb.git = WorkspaceGit(self.sb.ws)
        self.target = safe_io.realpath(self.sb.target)
        self.fids = self.audit_with_scope()

    # ---- 材料 ----

    def audit_with_scope(self):
        """前の audit（作業領域から target= で対象を指定した実行）が、範囲を承認つきで確定し、指摘 1 件を台帳に入れたことにする"""
        deps = self.sb.deps()
        roots = paths.roots(deps)
        for folder in (paths.work_dir, paths.inbox_dir, paths.workspace_dir, paths.packets_dir, paths.tmp_dir):
            safe_io.ensure_dir(folder(deps, AUDIT_RUN), roots)
        state = window.new_state(AUDIT_RUN, "audit")
        state.update(
            {
                "target_realpath": slash(self.target),
                "target_key": paths.target_key(self.target),
                "data_root": slash(paths.home_base(deps)),
                "data_root_kind": "home",
                "args": {"mode": "audit", "non_interactive": False, "areas": ["static", "deps", "config"], "report_only": False,
                         "scope_only": False, "finding_ids": [], "report_id": None, "need_target": False},
                "attended": {"value": "interactive", "reason": None},
            }
        )
        window.save_state(deps, AUDIT_RUN, state)
        loc = scope_common.location(deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(deps, state, "self")
        doc["confirmed"] = {"run_id": AUDIT_RUN, "at": jsonio.iso_utc(self.sb.now), "approval_ref": scope_common.run_rel(AUDIT_RUN, "approval.json")}
        scope_guard.save_scope(deps, loc, doc, AUDIT_RUN)
        run = AuditRun(deps, state["target_key"], self.sb.now)
        findings = [support.make_finding(run, 1)]
        support.seed_ledger(run, findings)
        return [finding["finding_id"] for finding in findings]

    def b04(self, text, cwd):
        """retest の実行を始め（B01 の後の state。対象は未定）、args.txt を書いて B04 を呼ぶ"""
        self.sb.make_run(mode="retest", target="")
        deps = self.sb.deps()
        safe_io.write_bytes(os.path.join(paths.inbox_dir(deps, RETEST_RUN), "args.txt"), text.encode("utf-8"), paths.roots(deps))
        capture = lib.Capture()
        with contextlib.redirect_stdout(capture.stream):
            envelope = args_mod.validate(deps, RETEST_RUN, "args.txt", cwd=cwd)
        self.assertEqual(envelope["exit"], 0, envelope["display"])
        return envelope

    def b05(self, cwd):
        return preflight.run_envelope(RETEST_RUN, self.sb.deps(), cwd=cwd, boundary=self.sb.root)

    def b07(self):
        code, envelope = lib.call(scope_guard, ["scope", "show", "--run", RETEST_RUN], self.sb.deps())
        self.assertEqual(code, 0, envelope)
        return envelope

    def b22(self):
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", RETEST_RUN], self.sb.deps())
        self.assertEqual(code, 0, envelope)
        return envelope

    def assert_found_scope(self, b07, interactive):
        data = b07["data"]
        self.assertEqual((data["scope_status"], data["summary"]["asset_class"], data["summary"]["confirmed"]), ("ok", "self", True), b07["display"])
        self.assertTrue(b07["display"][0].startswith("範囲: 区分 "), b07["display"])
        self.assertNotIn("asset", data["steps"])
        commands = [item.get("command", "") for item in b07["next"]]
        if interactive:
            # 動的環境が未登録なので、audit-scope の env の段へ進む（範囲の確認の停止ではない）
            self.assertEqual(data["steps"], ["env", "retest"])
            self.assertEqual(len(commands), 1)
            self.assertTrue(commands[0].endswith("ask make --run %s --step env" % RETEST_RUN), commands)
        else:
            self.assertEqual((data["steps"], commands), ([], []))

    # ---- 試験 ----

    def test_ld82_target_finds_scope(self):
        """作業領域（Git の管理下）から target= の retest: B04 が target= の対象に決め、B05 が続行し、B07 が範囲を見つけて進む。
        非対話は B07 の next が空で B22 が指摘を選ぶ"""
        for non_interactive in (False, True):
            with self.subTest(non_interactive=non_interactive):
                self.fresh()
                text = 'target="%s"%s' % (slash(self.target), " --non-interactive" if non_interactive else "")
                b04 = self.b04(text, self.sb.ws)
                self.assertEqual((b04["data"]["target"], b04["data"]["args"]["target_source"]), (slash(self.target), "arg"))
                self.assertEqual(hint_lines(b04), [])
                b05 = self.b05(self.sb.ws)
                self.assertEqual((b05["exit"], b05["stop"], b05["data"]["decision"], b05["data"]["position"]), (0, None, "continue", "outside"), b05["display"])
                self.assertEqual(b05["data"]["data_root"], slash(paths.home_base(self.sb.deps())))
                b07 = self.b07()
                self.assert_found_scope(b07, interactive=not non_interactive)
                if non_interactive:
                    b22 = self.b22()
                    self.assertEqual((b22["data"]["selected"], b22["data"]["scope"]), (self.fids, "all_unresolved"), b22["display"])
                    self.assertEqual(b22["display"][0], "retest の対象: 1 件（修正確認待ちにしました）")

    def test_ld82_target_and_finding_id(self):
        """target= と指摘 ID の併用（非対話）: B04 の出どころは引数、B22 は指定の ID だけを選ぶ"""
        self.fresh()
        text = 'target="%s" %s --non-interactive' % (slash(self.target), self.fids[0])
        b04 = self.b04(text, self.sb.ws)
        self.assertEqual((b04["data"]["args"]["target_source"], b04["data"]["args"]["finding_ids"]), ("arg", self.fids))
        b05 = self.b05(self.sb.ws)
        self.assertEqual((b05["exit"], b05["stop"]), (0, None), b05["display"])
        self.assert_found_scope(self.b07(), interactive=False)
        b22 = self.b22()
        self.assertEqual((b22["data"]["selected"], b22["data"]["scope"]), (self.fids, "ids"), b22["display"])

    def test_ld82_cwd_unregistered_hint(self):
        """target= が無い retest（R05 の形）: 作業領域の Git のルートが対象になり、B04 が 3 要素（次の手段: target= で対象を指定する）
        を出して続ける。非対話は B05 が SCOPE_UNCONFIRMED（ほかに CWD_IN_TARGET）、対話は B07 が範囲の未登録（next は asset）で止める"""
        for non_interactive in (True, False):
            with self.subTest(non_interactive=non_interactive):
                self.fresh()
                b04 = self.b04("--non-interactive" if non_interactive else "", self.sb.ws)
                ws = safe_io.realpath(self.sb.ws)
                self.assertEqual((b04["data"]["target"], b04["data"]["args"]["target_source"]), (slash(ws), "cwd_git_root"))
                self.assertEqual(hint_lines(b04), expected_hint(ws))
                self.assertIn(TARGET_NEXT, b04["display"][-1])
                self.assertEqual((b04["reasons"], b04["stop"]), ([], None))
                self.assertTrue(b04["next"][0]["command"].endswith("preflight run --run " + RETEST_RUN))
                b05 = self.b05(self.sb.ws)
                if non_interactive:
                    self.assertEqual((b05["exit"], b05["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"), b05["display"])
                    self.assertIn("CWD_IN_TARGET", b05["stop"]["others"])
                    continue
                self.assertEqual((b05["exit"], b05["stop"], b05["data"]["position"]), (0, None, "inside"), b05["display"])
                b07 = self.b07()
                self.assertEqual((b07["data"]["scope_status"], b07["data"]["steps"]), (registry.FILE_MISSING, ["asset"]))
                self.assertEqual(b07["display"][0], "範囲: 未登録（この対象の範囲の記録はまだありません）")
                self.assertTrue(b07["next"][0]["command"].endswith("ask make --run %s --step asset" % RETEST_RUN))

    def test_ld91_r17_stop_carries_target_next(self):
        """R17 の形（作業領域が Git の管理下で、対象の設定〔フック〕がある・引数なし・非対話）: 止めた B05 の display と next に、
        B04 の 3 要素の次の手段（target= で audit で診断した対象を指定する）が入り、起動手順の target= に作業領域のパスが入らない
        （LD-91 の (1)(2)。途中の B04 の display は -p では利用者に届かないことがある）"""
        self.fresh()
        hooks = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "true"}]}]}}
        tl.build_tree(self.sb.ws, {"files": {".claude/settings.json": json.dumps(hooks)}})
        ws = safe_io.realpath(self.sb.ws)
        b04 = self.b04("--non-interactive", self.sb.ws)
        self.assertEqual((b04["data"]["args"]["target_source"], b04["data"]["args"][retest_hint.CWD_SCOPE_MISSING]), ("cwd_git_root", True))
        self.assertIn(TARGET_NEXT, b04["display"][-1])
        b05 = self.b05(self.sb.ws)
        self.assertEqual((b05["exit"], b05["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"), b05["display"])
        self.assertIn("CWD_IN_TARGET", b05["stop"]["others"])
        self.assertIn("対象の設定: .claude/（フック）", b05["data"]["plan_line"]["text"])
        # (1) 次の手段（stop の next と display の「次の手段:」の行）に、B04 と同じ target= の手段が入る。理由コードの次の手段の
        # 逐語はそのまま前に残り、「。」で終わらない逐語の後ろは「。」でつなぐ（空白でつながない）
        verbatim = reasons.book().stop("SCOPE_UNCONFIRMED")["next"]
        self.assertFalse(verbatim.endswith("。"))
        self.assertEqual(b05["stop"]["next"], verbatim + "。" + retest_hint.carried_next(ws))
        self.assertIn(retest_hint.UNREGISTERED_NEXT, b05["stop"]["next"])
        self.assertIn("次の手段: " + b05["stop"]["next"], b05["display"])
        self.assertFalse(any(" 作業ディレクトリから決めた対象" in line for line in b05["display"]))
        # (2) 起動手順は置き場所の文。作業領域のパスは target= に入らない
        launch = [line for line in b05["display"] if line.startswith("起動手順: ")]
        self.assertEqual(launch, ["起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、%s を実行する" % TARGET_NEXT])
        wrong = 'target="%s' % slash(ws)
        for text in b05["display"] + [b05["stop"]["next"]]:
            self.assertNotIn(wrong, text)


if __name__ == "__main__":
    unittest.main()
