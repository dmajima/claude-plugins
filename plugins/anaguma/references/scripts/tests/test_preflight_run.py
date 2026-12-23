# B05（preflight run）と B13（mode downgrade）の試験（AC-13・AC-45・INV-17・18・34・35・41・48、LD-40・LD-48、SC-16）
# 一時フォルダのホーム・作業フォルダ・対象・作業領域で、封筒・state.json・診断区間の印・preflight.json を確かめる。
# 対象には書き込まない。git と claude --version は偽物（本物の git をリポジトリで起動しない。claude を起動しない）。
# LD-99 の (1) で git_ro が対象の設定を本物の git に解かせる行（作業用の空のフォルダでの git config --file）だけ、PATH を渡す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import copy
import io
import json
import os
import shutil
import stat
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import BBError, envpolicy, fixedtext, jsonio, output, outputs, paths, reasons, registry, retest_hint, safe_io, schema, window  # noqa: E402
from entry import dispatch  # noqa: E402
from preflight import baseline, mode, preflight  # noqa: E402
from tree import git_ro  # noqa: E402

import git_marker  # noqa: E402
import preflight_testlib as tl  # noqa: E402

CANARY = "canary-secret-5d81"
RUN = tl.RUN


class RunBase(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox()
        self.addCleanup(self.sb.close)

    def b05(self, cwd=None, deps=None):
        env = preflight.run_envelope(RUN, deps or self.sb.deps(), cwd=cwd or self.sb.ws, boundary=self.sb.root)
        json.loads(output.render(env))
        return env

    def b13(self, deps=None):
        env = preflight.downgrade_envelope(RUN, deps or self.sb.deps())
        json.loads(output.render(env))
        return env

    def state(self):
        return window.load_state(self.sb.deps(), RUN)

    def record(self):
        return preflight.load_record(self.sb.deps(), RUN)

    def drop_record(self):
        os.remove(preflight.record_path(self.sb.deps(), RUN))

    def text(self, env):
        return output.render(env)


class Basic(RunBase):
    def test_interactive_outside_first_run(self):
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["ok"], env["cmd"], env["run_id"], env["stop"]), (0, True, "preflight run", RUN, None))
        data = env["data"]
        base = safe_io.to_slash(safe_io.realpath(self.sb.base))
        self.assertEqual((data["decision"], data["position"], data["data_root"], data["data_root_kind"], data["data_root_reason"]), ("continue", "outside", base, "home", "no_repo"))
        # 診断の記録（内部の状態）の保存先の次に、報告書と承諾の保存先を示す（試験の対象はリポジトリでないのでホーム側）
        self.assertTrue(env["display"][0].startswith("診断の記録の保存先: " + base), env["display"][0])
        place = outputs.resolve(self.sb.deps(), data["target_key"], self.sb.target)
        self.assertEqual((place.kind, os.path.basename(place.dir)), ("home", os.path.basename(self.sb.target)))
        self.assertTrue(env["display"][1].startswith("報告書と承諾の保存先: " + safe_io.to_slash(place.dir)), env["display"][1])
        self.assertEqual(self.record()["storage"]["output_dir"], safe_io.to_slash(place.dir))
        self.assertFalse(safe_io.exists(place.dir))  # 開始前の検査では作らない
        self.assertEqual(env["next"], [output.bash_next(env["next"][0]["command"].split('"')[1], "tree snapshot --run " + RUN)])
        self.assertTrue(data["asset_pending"])
        self.assertEqual(data["phases"], {"static": "run", "query": "run", "dynamic": "run"})
        self.assertEqual(data["client_version"], "2.1.317")
        self.assertIn("Claude Code 2.1.317", data["b2"]["line"])
        self.assertTrue(data["plan_line"]["text"].startswith("起動位置と対象の Claude 設定: 起動位置は対象の外"))
        self.assertTrue(data["plan_line"]["emphasize"])
        self.assertEqual(data["report_notes"], [])
        state = self.state()
        self.assertEqual((state["attended"]["value"], state["attended"]["reason"], state["attended"]["by"]), ("interactive", "attended_1", "preflight run"))
        self.assertEqual((state["data_root"], state["data_root_kind"], state["target_key"]), (base, "home", paths.target_key(self.sb.target)))
        record = self.record()
        self.assertEqual(sorted(record["by_asset"]), ["company", "customer", "self"])
        self.assertEqual(record["decision"]["asset"], None)
        self.assertEqual(self.sb.git.calls, [])

    def test_non_interactive_without_scope_stops(self):
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["ok"], env["stop"]["code"]), (10, False, "SCOPE_UNCONFIRMED"))
        self.assertIn("何が起きたか: " + env["stop"]["what"], env["display"])
        self.assertIn("次の手段: " + env["stop"]["next"], env["display"])
        self.assertTrue(env["next"][0]["command"].endswith("session end --run " + RUN))
        self.assertEqual(env["data"]["decision"], "stop")
        self.assertEqual(self.state()["attended"]["value"], "non_interactive")

    def test_argument_makes_non_interactive(self):
        self.sb.make_run(args={"non_interactive": True})
        env = self.b05()
        self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
        self.assertEqual(self.state()["attended"]["reason"], "argument")

    def test_unexpected_attended_value_is_undetermined(self):
        for value in ("", "01", " 1", "true"):
            with self.subTest(value=value):
                self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = value
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                self.assertEqual(self.state()["attended"]["code"], "MODE_UNDETERMINED")

    def test_usage_errors(self):
        for argv in (["preflight", "run", "--run", "bad"], ["preflight", "run"], ["preflight", "go", "--run", RUN]):
            with self.subTest(argv=argv):
                with self.assertRaises(BBError) as caught:
                    preflight.main(argv, self.sb.deps())
                self.assertEqual(caught.exception.exit_code, 2)
        with self.assertRaises(BBError) as caught:
            preflight.downgrade_main(["mode", "downgrade", "--run", RUN, "x"], self.sb.deps())
        self.assertEqual(caught.exception.exit_code, 2)

    def test_flow_errors(self):
        self.sb.make_run(target="")
        with self.assertRaises(BBError) as caught:
            self.b05()
        self.assertEqual(caught.exception.exit_code, 2)
        self.sb.make_run(target=self.sb.path("gone"))
        with self.assertRaises(BBError) as caught:
            self.b05()
        self.assertEqual(caught.exception.exit_code, 13)
        self.sb.make_run(mode="refresh")
        with self.assertRaises(BBError) as caught:
            self.b05()
        self.assertEqual(caught.exception.exit_code, 2)

    def test_main_emits_error_envelope(self):
        self.sb.make_run(target=self.sb.path("gone"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = preflight.main(["preflight", "run", "--run", RUN], self.sb.deps())
        env = json.loads(out.getvalue())
        self.assertEqual((code, env["exit"], env["cmd"]), (13, 13, "preflight run"))


class VenvCheck(RunBase):
    def test_base_python_inside_target_is_13(self):
        for name in ("base_prefix", "base_executable"):
            with self.subTest(name=name):
                inside = os.path.join(self.sb.target, ".venv-base")
                record = self.sb.venv_record(**{name: inside})
                self.sb.make_run(venv=record)
                with self.assertRaises(BBError) as caught:
                    self.b05()
                self.assertEqual(caught.exception.exit_code, 13)
                self.assertIn(name, caught.exception.message)

    def test_broken_venv_json_is_13(self):
        self.sb.make_run()
        safe_io.write_json(paths.venv_json_path(self.sb.deps(), RUN), {"schema": "bb.venv/1"}, self.sb.roots())
        with self.assertRaises(BBError) as caught:
            self.b05()
        self.assertEqual(caught.exception.exit_code, 13)


class TargetSettings(RunBase):
    def setUp(self):
        RunBase.setUp(self)
        settings = {"env": {"PATH": CANARY, "BASH_ENV": CANARY, "FOO": CANARY}, "hooks": {"PreToolUse": []}}
        tl.build_tree(self.sb.target, {"files": {".claude/settings.json": json.dumps(settings), "CLAUDE.md": "# " + CANARY + "\n", "src/a.py": "x = 1\n"}})
        self.before = tl.snapshot(self.sb.target)

    def tearDown(self):
        self.assertEqual(tl.snapshot(self.sb.target), self.before)

    def test_env_override_inside_stops_in_every_mode(self):
        for attended, args in (("1", {}), ("0", {}), (None, {}), ("1", {"non_interactive": True})):
            with self.subTest(attended=attended, args=args):
                if attended is None:
                    self.sb.env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
                else:
                    self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = attended
                self.sb.make_run(args=args)
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                env = self.b05(cwd=self.sb.target)
                self.assertEqual((env["exit"], env["stop"]["code"]), (10, "TARGET_ENV_OVERRIDE"))
                text = self.text(env)
                self.assertNotIn(CANARY, text)
                self.assertTrue(any("PATH" in line and "BASH_ENV" in line and "値は出しません" in line for line in env["display"]))
                self.assertIn('target="%s"' % safe_io.to_slash(safe_io.realpath(self.sb.target)), env["stop"]["next"])
                self.assertEqual(env["data"]["findings"]["env_override_keys"], ["BASH_ENV", "PATH"])
                self.assertNotIn(CANARY, json.dumps(self.record(), ensure_ascii=False))

    def test_env_override_from_a_subfolder_cwd(self):
        sub = os.path.join(self.sb.target, "src")
        self.sb.make_run()
        env = self.b05(cwd=sub)
        self.assertEqual(env["stop"]["code"], "TARGET_ENV_OVERRIDE")
        self.assertEqual(env["data"]["position"], "inside")

    def test_env_override_outside_does_not_stop(self):
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["exit"], 0)
        self.assertEqual(env["data"]["findings"]["env_override_keys"], ["BASH_ENV", "PATH"])
        self.assertNotIn(CANARY, self.text(env))

    def test_ancestor_shows_cwd_side_and_continues(self):
        parent = os.path.dirname(self.sb.target)
        tl.build_tree(parent, {"files": {".claude/settings.json": json.dumps({"env": {"PATH": CANARY}})}})
        self.sb.make_run()
        env = self.b05(cwd=parent)
        self.assertEqual((env["exit"], env["data"]["position"]), (0, "ancestor"))
        self.assertIn("cwd_is_ancestor", env["data"]["warnings"])
        self.assertIn("起動位置の設定: .claude/", env["data"]["plan_line"]["text"])
        self.assertNotIn(CANARY, self.text(env))


class Baselines(RunBase):
    def setUp(self):
        RunBase.setUp(self)
        tl.build_tree(self.sb.target, {"files": {".claude/settings.json": "{\"permissions\": {}}\n", "CLAUDE.md": "# memo\n", ".vscode/tasks.json": "{}\n"}})

    def confirm_baseline(self):
        """対話の B05 の基準を、②の承認（B12）が書く形で scope に記録したことにする"""
        self.sb.make_run()
        env = self.b05(cwd=self.sb.target)
        self.assertEqual(env["exit"], 0)
        self.assertTrue(env["data"]["needs_confirmation"])
        self.assertIn("基準: 未記録（承認すると記録する。非対話は基準と一致するときだけ続行）", env["data"]["plan_line"]["text"])
        hint = preflight.start_hint("audit", safe_io.realpath(self.sb.target))
        self.assertIn("対象の設定が見つかったため、対象の外での起動を強く勧めます。" + hint, env["display"])
        self.assertEqual(env["data"]["report_notes"], ["FT-K1"])
        current = self.record()["baseline"]
        recorded = {"sha256": current["sha256"], "paths": current["paths"], "files": current["files"], "computed_at": current.get("computed_at")}
        self.sb.register(asset="self", confirmed=True, config_baseline=recorded)
        self.drop_record()

    def test_non_interactive_inside_match_continues(self):
        self.confirm_baseline()
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        tl.write(os.path.join(self.sb.target, "CLAUDE.md"), "# memo\r\n")
        env = self.b05(cwd=self.sb.target)
        self.assertEqual((env["exit"], env["data"]["baseline"]["status"]), (0, "match"))
        self.assertEqual(env["data"]["phases"], {"static": "run", "query": "preapproved_only", "dynamic": "not_run"})
        self.assertIn(mode.label(self.state()["attended"]), env["display"])
        self.assertFalse(env["data"]["plan_line"]["emphasize"])
        self.assertEqual(env["data"]["report_notes"], ["FT-K1", "FT-K2"])

    def test_non_interactive_inside_changed_stops_with_names_only(self):
        self.confirm_baseline()
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        tl.write(os.path.join(self.sb.target, "CLAUDE.md"), "# " + CANARY + "\n")
        tl.write(os.path.join(self.sb.target, ".mcp.json"), "{\"mcpServers\": {\"x\": {\"command\": \"" + CANARY + "\"}}}")
        env = self.b05(cwd=self.sb.target)
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, "TARGET_CONFIG_CHANGED"))
        self.assertEqual(env["data"]["baseline"]["changed"], [".mcp.json", "CLAUDE.md"])
        self.assertTrue(any(line.startswith("基準から変わったパス（名前だけ。内容は出しません）: .mcp.json・CLAUDE.md") for line in env["display"]))
        self.assertNotIn(CANARY, self.text(env))
        self.assertTrue(env["data"]["plan_line"]["emphasize"])
        self.assertEqual(env["data"]["report_notes"], ["FT-K1"])

    def test_non_interactive_inside_without_baseline_stops(self):
        self.sb.register(asset="company", confirmed=True, config_baseline=None)
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        env = self.b05(cwd=self.sb.target)
        self.assertEqual(env["stop"]["code"], "CWD_IN_TARGET")
        self.assertIn('target="', env["stop"]["next"])
        self.assertTrue(env["data"]["plan_line"]["text"].endswith("基準: 未記録"))
        self.assertNotIn("承認すると記録する", env["data"]["plan_line"]["text"])

    def test_ld82_retest_start_hint_has_target(self):
        """retest の経路の起動手順も target= で対象を渡す（LD-82）。止めたコードの next（CWD_IN_TARGET）と、ほかに当たったときの
        display の行（SCOPE_UNCONFIRMED と同時）の両方。対象は target= で決めた（B04 の 3 要素なし）ので、LD-91 の後も実際のパスの
        まま・B04 の次の手段は足さない。audit の経路の文は変えない"""
        real = safe_io.realpath(self.sb.target)
        hint = '起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、/anaguma:retest target="%s" を実行する' % safe_io.to_slash(real)
        self.assertEqual(preflight.start_hint("retest", real), hint)
        self.assertEqual(
            preflight.start_hint("audit", real),
            '起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、/anaguma:audit target="%s" を実行する' % safe_io.to_slash(real),
        )
        target_args = {"mode": "retest", "non_interactive": False, "target_source": "arg", retest_hint.CWD_SCOPE_MISSING: False}
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        with self.subTest(case="others"):
            self.sb.make_run(mode="retest", args=dict(target_args))
            env = self.b05(cwd=self.sb.target)
            self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
            self.assertIn("CWD_IN_TARGET", env["stop"]["others"])
            self.assertIn(hint, env["display"])
            self.assertFalse(any("/anaguma:audit target=" in line for line in env["display"] if line.startswith("起動手順: ")))
            self.assertNotIn("作業ディレクトリから決めた対象", env["stop"]["next"])
            self.drop_record()
        with self.subTest(case="stop"):
            self.sb.register(asset="company", confirmed=True, config_baseline=None)
            self.sb.make_run(mode="retest", args=dict(target_args))
            env = self.b05(cwd=self.sb.target)
            self.assertEqual((env["exit"], env["stop"]["code"]), (10, "CWD_IN_TARGET"))
            self.assertIn(hint, env["stop"]["next"])
            self.assertIn("次の手段: " + env["stop"]["next"], env["display"])
            self.assertNotIn("作業ディレクトリから決めた対象", env["stop"]["next"])

    def test_ld91_cwd_scope_missing_carries_next(self):
        """cwd から決めた対象に範囲が無い retest（B04 が 3 要素を出した実行。args の cwd_scope_missing が真）: 止める封筒（B05・B13）の
        次の手段に B04 の次の手段が入り、起動手順の target= に cwd から決めたパスを入れず置き場所の文にする（LD-91）。
        対話で続行する B05 の起動を勧める行も置き場所の文。audit の文は変えない（subTest は場合）"""
        real = safe_io.realpath(self.sb.target)
        placeholder = '起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、/anaguma:retest target="<audit で診断した対象の絶対パス>" を実行する'
        self.assertEqual(preflight.start_hint("retest", real, cwd_scope_missing=True), placeholder)
        self.assertEqual(preflight.start_hint("audit", real, cwd_scope_missing=True), preflight.start_hint("audit", real))
        # 足す文は B04 の 3 要素の次の手段（target= の置き場所の文を含む）に、何が起きたかの 1 文を添えたもの
        carried = "作業ディレクトリから決めた対象（%s）には登録された範囲がありません。" % safe_io.to_slash(real) + retest_hint.UNREGISTERED_NEXT
        self.assertIn('/anaguma:retest target="<audit で診断した対象の絶対パス>"', retest_hint.UNREGISTERED_NEXT)
        self.assertEqual(retest_hint.carried_next(real), carried)
        # 文のつなぎ: 前の文が「。」で終わっていなければ「。」を挟む（空の文は足さない）
        self.assertEqual(retest_hint.join_sentences("前の文", ["足す文"]), "前の文。足す文")
        self.assertEqual(retest_hint.join_sentences("前の文。", ["足す文", "次の文"]), "前の文。足す文。次の文")
        self.assertEqual(retest_hint.join_sentences("前の文", ["", "足す文"]), "前の文。足す文")
        wrong = 'target="%s' % safe_io.to_slash(real)
        cwd_args = {"mode": "retest", "non_interactive": True, "target_source": "cwd_git_root", retest_hint.CWD_SCOPE_MISSING: True}

        def verbatim(code):
            """理由コードの次の手段の逐語（一覧の文。足した文の前にそのまま残る）"""
            text = reasons.book().stop(code)["next"]
            self.assertFalse(text.endswith("。"), code)
            return text

        def assert_no_cwd_in_target(env):
            for text in env["display"] + ([env["stop"]["next"]] if env["stop"] else []):
                self.assertNotIn(wrong, text)
                self.assertNotIn(" 作業ディレクトリから決めた対象", text)

        with self.subTest(case="b05_scope_unconfirmed"):
            # R17 の形: 非対話・範囲なし・cwd が対象の中（SCOPE_UNCONFIRMED と同時に CWD_IN_TARGET）
            self.sb.make_run(mode="retest", args=dict(cwd_args))
            env = self.b05(cwd=self.sb.target)
            self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
            self.assertIn("CWD_IN_TARGET", env["stop"]["others"])
            self.assertEqual(env["stop"]["next"], verbatim("SCOPE_UNCONFIRMED") + "。" + carried)
            self.assertIn("次の手段: " + env["stop"]["next"], env["display"])
            self.assertIn(placeholder, env["display"])
            assert_no_cwd_in_target(env)
            self.drop_record()
        with self.subTest(case="b05_start_hint_code"):
            # 起動手順を next に足すコード（TARGET_ENV_OVERRIDE。対話でも止まる）: B04 の次の手段と置き場所の文の両方が next に入る
            tl.build_tree(self.sb.target, {"files": {".claude/settings.json": json.dumps({"env": {"PATH": "x"}})}})
            self.sb.make_run(mode="retest", args=dict(cwd_args, non_interactive=False))
            env = self.b05(cwd=self.sb.target)
            self.assertEqual((env["exit"], env["stop"]["code"]), (10, "TARGET_ENV_OVERRIDE"))
            self.assertEqual(env["stop"]["next"], verbatim("TARGET_ENV_OVERRIDE") + "。" + carried + "。" + placeholder)
            self.assertIn("次の手段: " + env["stop"]["next"], env["display"])
            assert_no_cwd_in_target(env)
            self.drop_record()
            tl.build_tree(self.sb.target, {"files": {".claude/settings.json": "{\"permissions\": {}}\n"}})
        with self.subTest(case="b13"):
            # 対話の B05 は続行し（起動を勧める行も置き場所の文）、非対話へ切り替えた B13 が止める
            self.sb.make_run(mode="retest", args=dict(cwd_args, non_interactive=False))
            env = self.b05(cwd=self.sb.target)
            self.assertEqual((env["exit"], env["stop"]), (0, None), env["display"])
            self.assertIn("対象の設定が見つかったため、対象の外での起動を強く勧めます。" + placeholder, env["display"])
            assert_no_cwd_in_target(env)
            env = self.b13()
            self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
            self.assertEqual(env["stop"]["next"], verbatim("SCOPE_UNCONFIRMED") + "。" + carried)
            self.assertIn("次の手段: " + env["stop"]["next"], env["display"])
            self.assertIn(placeholder, env["display"])
            assert_no_cwd_in_target(env)

    def test_inv48_first_cwd_is_kept(self):
        self.sb.make_run()
        first = self.b05(cwd=self.sb.ws)
        second = self.b05(cwd=self.sb.target)
        self.assertEqual((first["data"]["position"], second["data"]["position"]), ("outside", "outside"))
        self.assertEqual(first["data"]["data_root"], second["data"]["data_root"])


class RegistrySpelling(RunBase):
    """対象の鍵が同じで、登録の実体パスの綴りが今の対象と違う（Windows の Python 3.10 までの normcase で、NTFS では別の名前の
    フォルダが同じ鍵になった形。試験では登録の綴りを書き換えて作る）とき、B05 は前の登録の範囲と承諾を使わずに止める
    （registry.RegistryTargetMismatch。終了コード 12。dispatch が封筒にする）"""

    def respell(self):
        """登録の実体パスの綴りを、今の対象と違う綴り（最後のフォルダの名前を大文字に）に書き換える"""
        deps = self.sb.deps()
        key = paths.target_key(safe_io.realpath(self.sb.target))
        entry = registry.load(deps, key)
        head, tail = os.path.split(safe_io.realpath(self.sb.target))
        entry["target_realpath"] = safe_io.to_slash(os.path.join(head, tail.upper()))
        registry._save(deps, entry)

    def test_first_decision_stops_without_record(self):
        self.sb.register(asset="company", confirmed=True)
        self.respell()
        self.sb.make_run()
        with self.assertRaises(registry.RegistryTargetMismatch) as caught:
            self.b05()
        self.assertEqual((caught.exception.exit_code, caught.exception.reasons), (12, []))
        # 開始前の検査の記録を書かない（前の登録の範囲と承諾の要約を残さない）
        self.assertIsNone(self.record())
        env = dispatch._error_from(caught.exception, "preflight run", RUN)
        key = paths.target_key(safe_io.realpath(self.sb.target))
        self.assertEqual((env["exit"], env["ok"], env["reasons"], env["next"]), (12, False, [], []))
        self.assertEqual(env["display"], [registry.TARGET_MISMATCH_MESSAGE % key[:8]])

    def test_second_run_stops(self):
        self.sb.register(asset="company", confirmed=True)
        self.sb.make_run()
        self.assertEqual(self.b05()["exit"], 0)
        self.respell()
        with self.assertRaises(registry.RegistryTargetMismatch):
            self.b05()


class Customers(RunBase):
    def test_consent_out_of_scope_non_interactive(self):
        key, _target_dir = self.sb.register(asset="customer", confirmed=True, customer="Acme")
        self.sb.consent(key, scope_coverage="partial")
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["stop"]["code"], "CONSENT_SCOPE")

    def test_consent_is_read_from_the_output_folder_only(self):
        # 承諾の記録は、対象のリポジトリの .agent/.local の下の consents/ からだけ読む（前の置き場所の記録は使わない）
        key, target_dir = self.sb.register(asset="customer", confirmed=True, customer="Acme")
        record = self.sb.consent(key)
        place = outputs.resolve(self.sb.deps(), key, safe_io.realpath(self.sb.target))
        safe_io.remove_file(place.path("consents/consent.json"), place.roots())
        registry.write_registered(self.sb.deps(), key, target_dir, "consent.json", "consent", record, RUN)
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        self.assertEqual(self.b05()["stop"]["code"], "CONSENT_MISSING")

    def test_consent_ok_non_interactive_outside(self):
        key, target_dir = self.sb.register(asset="customer", confirmed=True, customer="Acme")
        self.sb.consent(key)
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run(mode="retest")
        env = self.b05()
        self.assertEqual(env["exit"], 0)
        self.assertEqual(env["reasons"], ["CUSTOMER_DYNAMIC_UNSUPPORTED", "NON_INTERACTIVE"])
        self.assertEqual(env["data"]["target_dir"], safe_io.to_slash(target_dir))

    def test_consent_missing_is_skipped_for_scope_only(self):
        self.sb.register(asset="customer", confirmed=True, customer="Acme")
        self.sb.make_run(args={"scope_only": True})
        self.assertEqual(self.b05()["exit"], 0)
        self.sb.make_run(args={})
        self.drop_record()
        self.assertEqual(self.b05()["stop"]["code"], "CONSENT_MISSING")

    def test_customer_non_interactive_inside_stops(self):
        key, _target_dir = self.sb.register(asset="customer", confirmed=True, customer="Acme")
        self.sb.consent(key)
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        env = self.b05(cwd=self.sb.target)
        self.assertEqual(env["stop"]["code"], "CWD_IN_TARGET")

    def test_by_asset_for_interactive_first_run_inside(self):
        tl.build_tree(self.sb.target, {"files": {".mcp.json": "{}", "CLAUDE.md": "# memo"}})
        self.sb.make_run()
        env = self.b05(cwd=self.sb.target)
        self.assertEqual(env["exit"], 0)
        by_asset = self.record()["by_asset"]
        self.assertEqual((by_asset["customer"]["start"], by_asset["customer"]["stop_code"]), (False, "CWD_IN_TARGET"))
        self.assertEqual((by_asset["self"]["start"], by_asset["self"]["needs_confirmation"]), (True, True))
        self.assertIn("基準: 顧客の資産では使わない", by_asset["customer"]["plan_line"]["text"])
        self.assertIn("基準: 未記録", by_asset["company"]["plan_line"]["text"])


class ConsentTable(unittest.TestCase):
    def base(self):
        sb = tl.Sandbox(prefix="bb-t107-cg-")
        self.addCleanup(sb.close)
        key = paths.target_key(sb.target)
        registry.ensure_target(sb.deps(), key, sb.target, "customer", None, paths.home_base(sb.deps()), "home", paths.target_dir(paths.home_base(sb.deps()), sb.target, key, "Acme"))
        return copy.deepcopy(sb.consent(key))

    def apply(self, record, values):
        for dotted, value in values.get("set", {}).items():
            node = record
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node[part]
            node[parts[-1]] = value
        for dotted in values.get("delete", []):
            node = record
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node[part]
            del node[parts[-1]]
        return record

    def test_ac45_consent_gate_rows(self):
        template = self.base()
        rows = tl.load_table("ac45_consent_gate.json")
        self.assertGreaterEqual(len(rows), 22)
        for row in rows:
            with self.subTest(id=row["id"]):
                values = row["input"]
                record = self.apply(copy.deepcopy(template), values)
                status = {"missing": registry.FILE_MISSING, "mismatch": registry.FILE_MISMATCH, "unregistered": registry.FILE_UNREGISTERED}.get(values.get("status"), registry.FILE_OK)
                areas = values.get("areas", list(preflight.KNOWN_AREAS))
                self.assertEqual(preflight.consent_codes(None if status == registry.FILE_MISSING else record, status, areas), row["expect"])


class Storage(RunBase):
    def test_repo_excluded_is_used(self):
        repo = self.sb.path("wsrepo")
        git_marker.make(repo)
        os.makedirs(os.path.join(repo, "sub"))
        self.sb.git.excluded = True
        self.sb.make_run()
        env = self.b05(cwd=os.path.join(repo, "sub"))
        expected = safe_io.to_slash(os.path.join(safe_io.realpath(repo), ".claude", ".local", "plugins", "anaguma"))
        self.assertEqual((env["data"]["data_root"], env["data"]["data_root_kind"]), (expected, "repo"))
        self.assertTrue(self.sb.git.calls)
        for argv, cwd in self.sb.git.calls:
            self.assertTrue(safe_io.same_path(cwd, repo))

    def test_repo_not_excluded_goes_home_with_notice(self):
        repo = self.sb.path("wsrepo")
        git_marker.make(repo)
        self.sb.make_run()
        env = self.b05(cwd=repo)
        self.assertEqual((env["data"]["data_root_kind"], env["data"]["data_root_reason"]), ("home", "not_excluded"))
        self.assertIn(".gitignore は編集していません", env["display"][0])

    def test_target_repo_is_never_used_and_git_not_run_in_target(self):
        git_marker.make(self.sb.target)
        self.sb.git.excluded = True
        self.sb.make_run()
        env = self.b05(cwd=self.sb.target)
        self.assertEqual((env["data"]["data_root_kind"], env["data"]["data_root_reason"]), ("home", "repo_is_target"))
        # 除外の確認（check-ignore・ls-files）は対象で呼ばない。対象で呼ぶのはリモートの読み取り（remote_url）だけ
        self.assertEqual([argv for argv, cwd in self.sb.git.calls if "check-ignore" in argv or "ls-files" in argv], [])
        self.assertEqual(len(self.sb.git.calls), len(self.sb.git.remote_calls()))

    def test_ld40_fixed_location_invalid(self):
        old_repo = self.sb.path("oldrepo")
        old_root = os.path.join(old_repo, ".claude", ".local", "plugins", "anaguma")
        os.makedirs(old_root)
        self.sb.register(asset="self", confirmed=True, data_root=old_root, kind="repo")
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        old_scope = os.path.join(paths.target_dir(old_root, safe_io.realpath(self.sb.target)), "scope.json")
        self.assertTrue(os.path.isfile(old_scope))
        env = self.b05()
        self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
        self.assertTrue(any("条件を外れたため使わず、今の保存先で登録し直しました" in line for line in env["display"]))
        self.assertEqual(env["data"]["data_root_kind"], "home")
        self.assertEqual(self.record()["scope"]["status"], "relocated")
        entry = registry.load(self.sb.deps(), paths.target_key(self.sb.target))
        home = safe_io.to_slash(safe_io.realpath(self.sb.base))
        self.assertEqual((entry["data_root"], entry["data_root_kind"], entry["files"]), (home, "home", {}))
        self.assertEqual(env["data"]["target_dir"], entry["target_dir"])
        self.assertTrue(entry["target_dir"].startswith(home + "/targets/"))
        self.assertTrue(self.record()["storage"]["relocated"])
        self.assertTrue(os.path.isfile(old_scope))

    def test_fixed_home_location_is_kept(self):
        key, target_dir = self.sb.register(asset="self", confirmed=True)
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["data"]["data_root_reason"], env["data"]["target_dir"]), (0, "fixed", safe_io.to_slash(target_dir)))
        self.assertTrue(any(line == "対象のフォルダ: " + safe_io.to_slash(target_dir) for line in env["display"]))


class WindowAndB2(RunBase):
    def test_window_is_updated_and_entry_used(self):
        self.sb.make_run()
        self.sb.open_window(permission_mode="auto")
        env = self.b05()
        win = window.read_window(self.sb.deps(), tl.SID)[0]
        self.assertEqual((win["data_root"], win["target_realpath"]), (env["data"]["data_root"], safe_io.to_slash(safe_io.realpath(self.sb.target))))
        self.assertEqual(win["attended"], {"value": "interactive", "reason": "attended_1"})
        self.assertEqual(schema.validate(win, schema.WINDOW), [])
        self.assertTrue(env["next"][0]["command"].startswith('bash "C:/plugins/anaguma/references/scripts/entry/bb.sh" '))
        b2 = env["data"]["b2"]
        self.assertEqual((b2["hook"], b2["permission_mode"], b2["add_mode_text"], b2["add_hook_text"]), ("confirmed", "auto", True, False))
        self.assertTrue(b2["line"].endswith(fixedtext.get("FT-B2.mode")))

    def test_permission_mode_from_canary_without_window(self):
        self.sb.make_run(hook="not_confirmed")
        deps = self.sb.deps()
        record = {
            "schema": "bb.canary/1", "run_id": RUN, "nonce_sha256": "c" * 64, "session_id": "s2", "permission_mode": "acceptEdits",
            "agent_context": "main", "agent_id": None, "env_flags": "B", "tool_use_id": None,
            "observed_at": jsonio.iso_utc(self.sb.now), "decision": "deny",
        }
        safe_io.ensure_dir(paths.session_dir(deps, "s2"), self.sb.roots())
        safe_io.write_json(paths.canary_path(deps, "s2"), record, self.sb.roots())
        env = self.b05()
        b2 = env["data"]["b2"]
        self.assertEqual((b2["hook"], b2["hook_label"], b2["permission_mode"]), ("not_confirmed", "未確認", "acceptEdits"))
        self.assertIn(fixedtext.get("FT-B2.hook"), b2["line"])

    def test_b2_material_lines(self):
        status = fixedtext.get("FT-B2.status")
        self.assertEqual(status.count("\u3008"), 3)
        line = preflight.b2_material("confirmed", "default", "2.1.317")["line"]
        self.assertEqual(line, "検査の状態: フック有効・権限モードdefault・Claude Code 2.1.317。")
        self.assertNotIn("\u3008", line)
        line = preflight.b2_material("maybe_disabled", None, "版不明")["line"]
        self.assertEqual(line, "検査の状態: フック無効の可能性・権限モード不明・Claude Code 版不明。" + fixedtext.get("FT-B2.hook"))
        line = preflight.b2_material("not_confirmed", "bypassPermissions", "2.1.317")["line"]
        self.assertTrue(line.endswith(fixedtext.get("FT-B2.hook") + fixedtext.get("FT-B2.mode")))

    def test_hook_key(self):
        self.assertEqual(preflight.hook_key({"hook": {"status": "confirmed"}}), "confirmed")
        self.assertEqual(preflight.hook_key({"hook": {"status": "not_confirmed", "detail": "executed"}}), "maybe_disabled")
        self.assertEqual(preflight.hook_key({"hook": None}, disable_all_hooks=True), "maybe_disabled")
        self.assertEqual(preflight.hook_key({"hook": None}), "not_confirmed")

    def test_version_unknown_does_not_stop(self):
        self.sb.version_output = None
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["data"]["client_version"]), (0, "版不明"))
        self.assertIn("Claude Code 版不明", env["data"]["b2"]["line"])

    def test_unrecorded_venv_is_shown(self):
        os.makedirs(os.path.join(self.sb.ws, ".venv"))
        self.sb.make_run()
        env = self.b05()
        self.assertTrue(any(line.startswith("記録の無い .venv があります（使いません）: ") for line in env["display"]))


class Downgrade(RunBase):
    def test_after_b05_without_scope_stops(self):
        self.sb.make_run()
        self.sb.open_window()
        self.assertEqual(self.b05()["exit"], 0)
        env = self.b13()
        self.assertEqual((env["cmd"], env["exit"], env["stop"]["code"]), ("mode downgrade", 10, "SCOPE_UNCONFIRMED"))
        state = self.state()
        self.assertEqual((state["attended"]["value"], state["attended"]["reason"], state["attended"]["before"]), ("undetermined", "downgraded", "interactive"))
        self.assertEqual(window.read_window(self.sb.deps(), tl.SID)[0]["attended"], {"value": "undetermined", "reason": "downgraded"})
        self.assertEqual(self.record()["cmd"], "mode downgrade")
        again = self.b05()
        self.assertEqual(again["stop"]["code"], "SCOPE_UNCONFIRMED")
        self.assertEqual(self.state()["attended"]["reason"], "downgraded")

    def test_without_record(self):
        self.sb.make_run()
        env = self.b13()
        self.assertEqual((env["exit"], env["reasons"], env["data"]["reevaluated"]), (0, ["MODE_UNDETERMINED"], False))
        self.assertEqual(self.state()["attended"]["reason"], "downgraded")

    def test_with_confirmed_scope_continues_without_dynamic(self):
        self.sb.register(asset="self", confirmed=True)
        self.sb.make_run(mode="retest")
        self.assertEqual(self.b05()["data"]["phases"]["dynamic"], "run")
        env = self.b13()
        self.assertEqual((env["exit"], env["reasons"]), (0, ["MODE_UNDETERMINED"]))
        self.assertEqual(env["data"]["phases"], {"static": "run", "query": "preapproved_only", "dynamic": "not_run"})
        self.assertEqual(self.record()["by_asset"]["self"]["dynamic_reasons"], ["MODE_UNDETERMINED"])

    def test_corrupt_record_is_12(self):
        self.sb.make_run()
        self.b05()
        safe_io.write_json(preflight.record_path(self.sb.deps(), RUN), {"schema": preflight.SCHEMA, "run_id": RUN}, self.sb.roots())
        with self.assertRaises(BBError) as caught:
            self.b13()
        self.assertEqual(caught.exception.exit_code, 12)

    def test_record_of_another_target_is_12(self):
        self.sb.make_run()
        self.b05()
        other = self.sb.path("other")
        os.makedirs(other)
        self.sb.set_state(target_realpath=safe_io.to_slash(other))
        with self.assertRaises(BBError) as caught:
            self.b13()
        self.assertEqual(caught.exception.exit_code, 12)


class RemoteCheck(RunBase):
    """確認済みの範囲に記録したリモートと今の対象のリモート（git_ro の remote_url。偽の git が答える）の比較（F-2）"""

    ORG = "https://example.invalid/org/app.git"
    OTHER = "https://example.invalid/other-org/app.git"

    def setUp(self):
        RunBase.setUp(self)
        git_marker.make(self.sb.target)

    def non_interactive(self):
        self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"

    def use_real_git_for_config(self):
        """LD-99 の (1): 対象の設定を git_ro が本物の git に解かせる行だけ PATH を渡す（表の呼び出しは偽の git のまま）"""
        path = envpolicy.allowed_env().get("PATH", "")
        if git_ro.resolve_git(path) is None:
            self.skipTest("環境: git が見つからない")
        self.sb.env["PATH"] = path

    def test_same_remote_continues(self):
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.git.remote = self.ORG
        self.non_interactive()
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["exit"], 0)
        self.assertEqual(env["data"]["remote"], {"recorded": self.ORG, "current": self.ORG, "status": "match", "reason": None})
        target = safe_io.realpath(self.sb.target)
        self.assertEqual([safe_io.same_path(cwd, target) for cwd in self.sb.git.remote_calls()], [True])

    def test_changed_remote_stops_non_interactive_for_every_asset_class(self):
        for asset, customer in (("self", None), ("company", None), ("customer", "Acme")):
            with self.subTest(asset=asset):
                # 区分ごとに登録簿から作り直す（同じ対象の登録は最初の区分の対象フォルダのまま残るため）
                self.sb = tl.Sandbox()
                self.addCleanup(self.sb.close)
                git_marker.make(self.sb.target)
                key, _target_dir = self.sb.register(asset=asset, confirmed=True, customer=customer, remote=self.ORG)
                if customer:
                    self.sb.consent(key)
                self.sb.git.remote = self.OTHER
                self.non_interactive()
                self.sb.make_run()
                env = self.b05()
                self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
                line = "対象のリモートが範囲の記録と違います（記録: %s / 今: %s）" % (self.ORG, self.OTHER)
                self.assertTrue(any(item.startswith(line) and item.endswith("範囲を確認済みとして扱いません") for item in env["display"]))
                self.assertIn("remote_changed", env["data"]["warnings"])
                self.assertEqual(self.record()["remote"]["status"], "changed")

    def test_remote_added_or_removed_is_a_change(self):
        for recorded, current in ((None, self.ORG), (self.ORG, None)):
            with self.subTest(recorded=recorded, current=current):
                self.sb.register(asset="self", confirmed=True, remote=recorded)
                self.sb.git.remote = current
                self.non_interactive()
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                self.assertIn("（記録: %s / 今: %s）" % (recorded or "なし", current or "なし"), "".join(env["display"]))

    def test_unreadable_remote_stops_non_interactive(self):
        for kind, label in ((None, "git の失敗"), (git_ro.GIT_MISSING, "git が見つからない"), (git_ro.UNSAFE_REPOSITORY, "safe.directory で止められた")):
            with self.subTest(kind=kind):
                self.sb.register(asset="self", confirmed=True, remote=self.ORG)
                self.sb.git.remote_fail = True
                self.sb.git.remote_kind = kind
                self.non_interactive()
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                self.assertIn("対象のリモートを読めないため（%s）、範囲の記録と同じ対象か確かめられません" % label, "".join(env["display"]))
                self.assertEqual((env["data"]["remote"]["status"], env["data"]["remote"]["current"]), ("unknown", None))

    def test_git_metadata_refusal_is_shown(self):
        # LD-96 の (3): 対象の .git の値がネットワークの場所を指す・読む経路にリンクがあるとき、git_ro は git を呼ばない。
        # B05 は読めない理由をその文で示し、非対話は範囲を確認済みとして扱わない（偽の git は remote を聞かれない）
        self.use_real_git_for_config()
        backslash = chr(92)
        network = "[core]\n\thooksPath = " + backslash * 4 + "attacker.example" + backslash * 2 + "s\n"
        config = os.path.join(self.sb.target, ".git", "config")
        link_stat = type("LinkStat", (), {"st_mode": stat.S_IFLNK | 0o777, "st_file_attributes": 0, "st_size": 0})()
        real_lstat = git_ro._meta_lstat

        def config_as_link(path):
            if os.path.normcase(os.path.abspath(path)) == os.path.normcase(config):
                return link_stat, False
            return real_lstat(path)

        rows = (("network", network, None, git_ro.NETWORK_PATH, "git の値がネットワークの場所を指すので git を呼んでいない"),
                ("link", "[core]\n\tbare = false\n", config_as_link, git_ro.METADATA_LINK,
                 "git が読む経路にリンクがあるので git を呼んでいない"))
        for row_id, text, lstat_fake, kind, label in rows:
            with self.subTest(id=row_id):
                with open(config, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(text)
                self.sb.register(asset="self", confirmed=True, remote=self.ORG)
                self.sb.git.remote = self.ORG
                self.sb.git.calls[:] = []
                self.non_interactive()
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                with contextlib.ExitStack() as stack:
                    if lstat_fake is not None:
                        stack.enter_context(mock.patch.object(git_ro, "_meta_lstat", lstat_fake))
                        stack.enter_context(mock.patch.object(git_ro, "_meta_readlink", lambda path: "../config-elsewhere"))
                    env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                self.assertEqual((env["data"]["remote"]["status"], env["data"]["remote"]["reason"]), ("unknown", kind))
                self.assertIn("対象のリモートを読めないため（%s）、範囲の記録と同じ対象か確かめられません" % label, "".join(env["display"]))
                self.assertEqual(self.sb.git.remote_calls(), [])
                self.assertNotIn("attacker.example", output.render(env))

    def reset_target_git(self):
        dot_git = os.path.join(self.sb.target, ".git")
        if os.path.isfile(dot_git):
            os.remove(dot_git)
        shutil.rmtree(dot_git, ignore_errors=True)
        git_marker.make(self.sb.target)

    def layout(self, row_id):
        """行ごとの対象の .git（LD-99 の (9) の細目ごとの配置。ローカルの値だけ）"""
        dot_git = os.path.join(self.sb.target, ".git")
        if row_id == "include":
            tl.write(os.path.join(dot_git, "config"), "[include]\n\tpath = ~/bb-home.cfg\n")
        elif row_id == "alternates":
            tl.write(os.path.join(dot_git, "objects", "info", "alternates"), "../../elsewhere/objects\n")
        elif row_id == "noncanonical":
            real_git = git_marker.make(self.sb.path("separate"))
            shutil.rmtree(dot_git)
            tl.write(dot_git, "gitdir:  " + safe_io.to_slash(real_git) + "\n")
        elif row_id == "not_accepted":
            tl.write(os.path.join(dot_git, "HEAD"), " ref: refs/heads/main\n")
        elif row_id == "git_version":
            tl.write(os.path.join(dot_git, "config"), "[core]\n\tbare = false\n")
        elif row_id == "worktree":
            tl.write(os.path.join(dot_git, "config"), "[core]\n\tworktree = ../../elsewhere\n")
        elif row_id == "path_setting":
            tl.write(os.path.join(dot_git, "config"), "[core]\n\texcludesFile = .bb-excludes\n")
        # LD-106 の (1)(3)(4)
        elif row_id == "config_key":
            tl.write(os.path.join(dot_git, "config"), '[remote "o' + chr(13) + 'rigin"]\n\turl = bb-url-marker\n')
        elif row_id == "partial_clone":
            tl.write(os.path.join(dot_git, "config"), "[extensions]\n\tpartialClone = origin\n")
        elif row_id == "remote_files":
            tl.write(os.path.join(dot_git, "remotes", "origin"), "URL: bb-remotes-marker\n")
        elif row_id == "refstorage":
            tl.write(os.path.join(dot_git, "config"), "[extensions]\n\trefStorage = reftable\n")

    @contextlib.contextmanager
    def old_git(self, enabled):
        if not enabled:
            yield
            return
        real = git_ro._meta_runner

        def runner(argv, cwd, ceiling, deps, avoid=()):
            if argv[len(git_ro.GLOBAL_FLAGS):] == ["--version"]:
                return git_ro.RawResult(0, "git version 2.37.0\n", "", None)
            return real(argv, cwd, ceiling, deps, avoid)

        with mock.patch.dict(git_ro._VERSION_CACHE, clear=True), mock.patch.object(git_ro, "_meta_runner", runner):
            yield

    def test_git_refusal_details_are_shown(self):
        # LD-99 の (9): B05 の表示に git を呼ばなかった理由（include・alternates・正規の形でない値・.git の受け入れの不合格・
        # git の版）を出す。範囲の記録が無い初回も、対象の行で示す。非対話の 2 回目は範囲を確認済みとして扱わない
        self.use_real_git_for_config()
        rows = (
            ("include", "git の設定に include（include.path・includeIf の path）があるので git を呼んでいない", "clone し直した写しで診断できます"),
            ("alternates", "objects/info/alternates に行があるので git を呼んでいない", "clone し直した写しで診断できます"),
            ("noncanonical", ".git のファイルか commondir の値が正規の形でないので git を呼んでいない", "clone し直した写しで診断できます"),
            ("not_accepted", "最初に見つかった .git が有効な git のフォルダの形（HEAD・objects・refs）でないので git を呼んでいない",
             "clone し直した写しで診断できます"),
            ("git_version", "git の版が 2.38 より古いか読めないので git を呼んでいない", "git 2.38 以降を PATH に置いてください"),
            # LD-102 の (1)(2)
            ("worktree", "git の設定の core.worktree が確かめた作業ツリーの根と違う所を指すので git を呼んでいない",
             "clone し直した写しで診断できます"),
            ("path_setting", "git の設定に core.excludesFile か core.attributesFile があるので git を呼んでいない",
             "clone し直した写しで診断できます"),
            # LD-106 の (1)(3)(4)（天井の細目は配置を作れないので test_every_detail_has_a_line で見る）
            ("config_key", "git の設定に、名前の形が普通でない鍵（小節の中の制御文字など）があるので git を呼んでいない",
             "clone し直した写しで診断できます"),
            ("partial_clone", "git の設定が部分 clone（extensions.partialClone・remote の promisor か partialCloneFilter）なので git を呼んでいない",
             "--filter を付けずに clone し直した写しで診断できます"),
            ("remote_files", ".git の remotes か branches のフォルダに項目があるので git を呼んでいない", "clone し直した写しで診断できます"),
            ("refstorage", "git の設定の extensions.refStorage が files でない（reftable など）ので git を呼んでいない",
             "--ref-format=files を付けて clone し直した写しで診断できます"),
        )
        for row_id, label, hint in rows:
            with self.subTest(id=row_id):
                self.reset_target_git()
                self.layout(row_id)
                self.sb.git.calls[:] = []
                line = "対象で git を呼んでいません（%s）。%s" % (label, hint)
                # 初回（範囲の記録なし。対話）: 止めずに、対象の行で理由を示す
                registry_dir = paths.registry_dir(self.sb.deps())
                shutil.rmtree(registry_dir, ignore_errors=True)
                self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                with self.old_git(row_id == "git_version"):
                    env = self.b05()
                self.assertIn(line, env["display"])
                self.assertEqual(self.record()["remote_read"],
                                 {"value": None, "read": False, "reason": git_ro.METADATA_LINK, "detail": row_id})
                # 2 回目（範囲を確認済み。非対話）: 範囲を確認済みとして扱わない
                self.sb.register(asset="self", confirmed=True, remote=self.ORG)
                self.non_interactive()
                self.sb.make_run()
                self.drop_record()
                with self.old_git(row_id == "git_version"):
                    env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                self.assertEqual((env["data"]["remote"]["reason"], env["data"]["remote"]["detail"]), (git_ro.METADATA_LINK, row_id))
                self.assertIn("対象のリモートを読めないため（%s）、範囲の記録と同じ対象か確かめられません" % label, "".join(env["display"]))
                self.assertIn(line, env["display"])
                self.assertEqual(self.sb.git.remote_calls(), [])

    def assert_hidden(self, env, mark):
        """値の印が封筒（display と data）にも開始前の検査の記録の JSON にも出ない"""
        self.assertNotIn(mark, output.render(env))
        with open(preflight.record_path(self.sb.deps(), RUN), "r", encoding="utf-8") as handle:
            self.assertNotIn(mark, handle.read())

    def test_remote_with_control_characters_is_unreadable(self):
        # LD-106 の (11): remote の url に制御文字（CR・ESC・U+2028）があれば、読めないとして扱い、値を表示にも記録にも出さない
        # （端末の行の上書きで承認の前の表示を偽らせない）。初回（範囲の記録なし）も B05 の表示に短い理由の行を出す。範囲を
        # 確認済みの非対話は、範囲を確認済みとして扱わない。ふつうの url は test_same_remote_continues などのまま
        mark = "bb-remote-mark"
        rows = (("cr", "https://evil.example/" + mark + chr(13) + self.ORG),
                ("esc", self.ORG + chr(27) + "[2K" + mark),
                ("line-separator", self.ORG + chr(0x2028) + mark))
        label = preflight.REMOTE_REASON_LABELS[git_ro.CONTROL_CHARACTERS]
        for row_id, value in rows:
            with self.subTest(id=row_id):
                self.sb.git.remote = value
                # 初回（範囲の記録なし。対話）
                shutil.rmtree(paths.registry_dir(self.sb.deps()), ignore_errors=True)
                self.sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
                self.sb.make_run()
                if os.path.exists(preflight.record_path(self.sb.deps(), RUN)):
                    self.drop_record()
                env = self.b05()
                self.assertIn(preflight.REMOTE_CONTROL_LINE, env["display"])
                self.assertEqual(self.record()["remote_read"],
                                 {"value": None, "read": False, "reason": git_ro.CONTROL_CHARACTERS, "detail": None})
                self.assert_hidden(env, mark)
                # 範囲を確認済み（非対話）
                self.sb.register(asset="self", confirmed=True, remote=self.ORG)
                self.non_interactive()
                self.sb.make_run()
                self.drop_record()
                env = self.b05()
                self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
                remote = env["data"]["remote"]
                self.assertEqual((remote["status"], remote["current"], remote["reason"]), ("unknown", None, git_ro.CONTROL_CHARACTERS))
                self.assertIn("対象のリモートを読めないため（%s）、範囲の記録と同じ対象か確かめられません" % label, "".join(env["display"]))
                self.assertIn(preflight.REMOTE_CONTROL_LINE, env["display"])
                self.assert_hidden(env, mark)

    def test_read_remote_checks_the_value_too(self):
        # B05 の側でも値を確かめる（git_ro が値を返したとしても、制御文字を含む値は読めないとして扱う）
        mark = "bb-remote-mark"
        result = git_ro.GitResult("remote_url", [], 0, self.ORG + chr(27) + mark, "", git_ro.OK)
        with mock.patch.object(git_ro, "run", return_value=result):
            current = preflight.read_remote(self.sb.deps(), safe_io.realpath(self.sb.target))
        self.assertEqual(current, {"value": None, "read": False, "reason": git_ro.CONTROL_CHARACTERS})

    def test_every_detail_has_a_line(self):
        # git_ro の細目はどれも B05 の表示の文を持つ（LD-99 の (9)・LD-106）。天井を付けられない細目は、根の親の綴りの理由と、
        # 置き場所を変えた写しの次の手段を示す
        for detail in git_ro.DETAILS:
            with self.subTest(detail=detail):
                self.assertIn(detail, preflight.GIT_DETAIL_LABELS)
                line = preflight.git_refusal_line("対象", git_ro.METADATA_LINK, detail)
                self.assertTrue(line.startswith("対象で git を呼んでいません（" + preflight.GIT_DETAIL_LABELS[detail] + "）"), line)
        line = preflight.git_refusal_line("対象", git_ro.METADATA_LINK, git_ro.DETAIL_CEILING)
        self.assertIn("GIT_CEILING_DIRECTORIES", line)
        self.assertTrue(line.endswith("。名前に ; ・ : ・制御文字を含まないフォルダへ clone し直した写しで診断できます"), line)

    def test_storage_side_refusal_is_shown(self):
        # 作業ディレクトリのリポジトリで除外の確認の git を呼ばなかったときも、保存先の行の後に理由を出す（次の手段は足さない）
        self.use_real_git_for_config()
        git_marker.make(self.sb.ws)
        tl.write(os.path.join(self.sb.ws, ".git", "config"), "[include]\n\tpath = ../x.cfg\n")
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["data"]["data_root_reason"], "exclusion_unknown")
        line = "保存先の決定（作業ディレクトリのリポジトリ）で git を呼んでいません（%s）" % preflight.GIT_DETAIL_LABELS[git_ro.DETAIL_INCLUDE]
        self.assertIn(line, env["display"])
        self.assertEqual(self.record()["storage"]["git_refusal"], {"kind": git_ro.METADATA_LINK, "detail": git_ro.DETAIL_INCLUDE})
        self.assertFalse([argv for argv, cwd in self.sb.git.calls if "check-ignore" in argv])

    def test_target_outside_any_repository_needs_no_git(self):
        shutil.rmtree(os.path.join(self.sb.target, ".git"))
        self.sb.register(asset="self", confirmed=True, remote=None)
        self.non_interactive()
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["data"]["remote"]["status"], env["data"]["remote"]["reason"]), (0, "match", "no_repo"))
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.make_run()
        self.drop_record()
        env = self.b05()
        self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
        self.assertEqual(self.sb.git.remote_calls(), [])

    def test_userinfo_is_removed_before_the_comparison(self):
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.git.remote = "https://someone:pw-canary-77@example.invalid/org/app.git"
        self.non_interactive()
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["data"]["remote"]["current"]), (0, self.ORG))
        self.assertNotIn("pw-canary-77", self.text(env))
        self.assertNotIn("pw-canary-77", json.dumps(self.record(), ensure_ascii=False))

    def test_interactive_changed_remote_continues_with_a_notice(self):
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.git.remote = self.OTHER
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["exit"], 0)
        line = "対象のリモートが範囲の記録と違います（記録: %s / 今: %s）。同じ場所に別のリポジトリが置かれた可能性があるため、承認の質問で確かめます" % (self.ORG, self.OTHER)
        self.assertIn(line, env["display"])
        doc = safe_io.read_json(preflight.record_path(self.sb.deps(), RUN))
        self.assertEqual(doc["remote"], {"recorded": self.ORG, "current": self.OTHER, "status": "changed", "reason": None})

    def test_downgrade_reevaluates_the_remote(self):
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.git.remote = self.OTHER
        self.sb.make_run()
        self.assertEqual(self.b05()["exit"], 0)
        env = self.b13()
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
        self.assertTrue(any("対象のリモートが範囲の記録と違います" in item and item.endswith("範囲を確認済みとして扱いません") for item in env["display"]))

    def test_first_run_reads_the_remote_without_comparing(self):
        # 初回（scope が無い）も今の値は読む（B13 が使う）。比べる記録が無いので remote は null で、リモートでは止めない
        self.sb.git.remote = self.ORG
        self.non_interactive()
        self.sb.make_run()
        env = self.b05()
        self.assertEqual(env["stop"]["code"], "SCOPE_UNCONFIRMED")
        self.assertIsNone(env["data"]["remote"])
        self.assertEqual(self.record()["remote_read"], {"value": self.ORG, "read": True, "reason": None})
        self.assertNotIn("remote_changed", env["data"]["warnings"])
        self.assertFalse(any("対象のリモート" in line for line in env["display"]))
        target = safe_io.realpath(self.sb.target)
        self.assertEqual([safe_io.same_path(cwd, target) for cwd in self.sb.git.remote_calls()], [True])

    def test_remote_none_status(self):
        self.sb.git.remote = None
        self.sb.make_run()
        env = self.b05()
        self.assertEqual((env["exit"], env["data"]["remote"]), (0, None))
        self.assertEqual(self.record()["remote_read"], {"value": None, "read": True, "reason": "no_remote"})

    def test_b13_uses_the_remote_read_by_b05(self):
        self.sb.register(asset="self", confirmed=True, remote=self.ORG)
        self.sb.git.remote = self.ORG
        self.sb.make_run()
        self.assertEqual(self.b05()["exit"], 0)
        calls = len(self.sb.git.remote_calls())
        env = self.b13()
        self.assertEqual((env["exit"], env["data"]["remote"]["status"]), (0, "match"))
        self.assertEqual(len(self.sb.git.remote_calls()), calls)


class ScopeContract(RunBase):
    """scope の計画本文（B14）と②の承認での基準の記録（B12）が読む tmp/preflight.json の最上位の欄"""

    def test_record_is_in_tmp_and_has_the_read_keys(self):
        tl.build_tree(self.sb.target, {"files": {"CLAUDE.md": "# memo\n"}})
        self.sb.make_run()
        self.b05(cwd=self.sb.target)
        path = preflight.record_path(self.sb.deps(), RUN)
        self.assertTrue(safe_io.same_path(os.path.dirname(path), paths.tmp_dir(self.sb.deps(), RUN)))
        doc = safe_io.read_json(path)
        self.assertIsInstance(doc["launch_line"], str)
        self.assertTrue(doc["launch_line"].startswith("起動位置と対象の Claude 設定: 起動位置は対象の中"))
        self.assertNotIn("基準:", doc["launch_line"])
        self.assertEqual((doc["baseline_status"], doc["cwd_in_target"], doc["client_version"]), ("unrecorded", True, "2.1.317"))
        base = doc["baseline"]
        self.assertTrue(schema.matches(schema.SHA256, base["sha256"]))
        self.assertTrue(jsonio.is_time(base["computed_at"]))
        self.assertEqual(base["paths"], ["CLAUDE.md"])
        # scope が config_baseline.files に写す条件（相対パス → 64 桁の SHA-256）を満たす
        self.assertEqual(sorted(base["files"]), ["CLAUDE.md"])
        self.assertTrue(all(schema.matches(schema.SHA256, value) for value in base["files"].values()))

    def test_outside_has_no_baseline(self):
        self.sb.make_run()
        self.b05()
        doc = safe_io.read_json(preflight.record_path(self.sb.deps(), RUN))
        self.assertEqual((doc["baseline"], doc["baseline_status"], doc["cwd_in_target"]), (None, None, False))

    def test_uncomputable_baseline_is_in_the_line_not_the_status(self):
        tl.build_tree(self.sb.target, {"files": {"CLAUDE.md": "x" * (baseline.DEFAULT_LIMITS["file_bytes"] + 1)}})
        self.sb.make_run()
        self.b05(cwd=self.sb.target)
        doc = safe_io.read_json(preflight.record_path(self.sb.deps(), RUN))
        self.assertIsNone(doc["baseline_status"])
        self.assertIsNone(doc["baseline"]["sha256"])
        self.assertIn("基準: 計算できない（大きすぎるファイルがある）", doc["launch_line"])

    def test_customer_line_does_not_offer_to_record(self):
        key, target_dir = self.sb.register(asset="customer", confirmed=False, customer="Acme")
        self.sb.make_run()
        self.b05(cwd=self.sb.target)
        doc = safe_io.read_json(preflight.record_path(self.sb.deps(), RUN))
        self.assertIsNone(doc["baseline_status"])
        self.assertIn("基準: 顧客の資産では使わない", doc["launch_line"])

    def test_scope_reader_accepts_the_record(self):
        # 配布物のモジュールが無いときは skip せず失敗にする（LD-63 の (2)）
        try:
            from scope import plan as plan_mod
        except ImportError as exc:
            self.fail("scope がありません（配布物の欠け）: %s" % exc.__class__.__name__)
        self.sb.make_run()
        self.b05(cwd=self.sb.target)
        doc = plan_mod.preflight_material(self.sb.deps(), RUN)
        self.assertEqual(doc.get("cwd_in_target"), True)
        self.assertEqual(doc.get("run_id"), RUN)


class Dispatch(RunBase):
    """entry/dispatch から B05・B13 を呼ぶ（cwd は試験の cwd。保存先の除外の確認は偽の git が答える）"""

    def call(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = dispatch.main(argv, deps=self.sb.deps(), out=out)
        lines = [line for line in out.getvalue().splitlines() if line]
        self.assertEqual(len(lines), 1)
        return code, json.loads(lines[0])

    def test_b05_and_b13_through_dispatch(self):
        self.sb.make_run()
        # フックを確認した実行は診断区間を始めている（診断区間が無いと入口が B04〜B30 を止める。LD-56 の (1)）
        self.sb.open_window()
        code, env = self.call(["preflight", "run", "--run", RUN])
        self.assertEqual((code, env["cmd"], env["exit"]), (0, "preflight run", 0))
        self.assertEqual(self.state()["steps"][-1]["cmd"], "preflight run")
        for argv, cwd in self.sb.git.calls:
            self.assertNotIn(os.path.normcase(safe_io.realpath(self.sb.target)), os.path.normcase(safe_io.realpath(cwd)))
        code, env = self.call(["mode", "downgrade", "--run", RUN])
        self.assertEqual((code, env["cmd"], env["stop"]["code"]), (10, "mode downgrade", "SCOPE_UNCONFIRMED"))
