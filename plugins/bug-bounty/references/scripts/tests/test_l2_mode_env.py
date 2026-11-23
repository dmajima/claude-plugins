"""対話・非対話の判定と対象の危険な env の L2（AC-45・INV-18・INV-34・INV-41）。

bb.sh を bash で実際に起動し（B01 session start〔venv の構築を含む〕→ B02 → B03 → B04 → B05 preflight run）、起動の環境の
CLAUDE_CODE_SESSION_ATTENDED と、対象の .claude/settings.json の env の上書きで、開始の可否（B05 の判定）を確かめる。
HOME は一時のフォルダ（tree_testlib.Sandbox）で、利用者の設定に触れない。
- AttendedValue: "1" だけが対話（attended_1。初回でも開始して範囲の質問へ進む）。"0" は非対話（attended_0）、欠落・空・"01"・
  空白付き・"true" は判別できないため非対話として扱う（attended_missing・attended_empty・attended_unexpected）。非対話は承認記録
  つきの範囲が無ければ開始しない（SCOPE_UNCONFIRMED）。範囲を対話で確定した後は、cwd が対象の外なら非対話でも開始する
  （静的・設定・依存。動的確認はしない）。値ごとに B01 から回す実行と、同じ実行の B05 を起動の環境だけ変えて起こし直す行がある
- TargetEnvOverride: cwd が対象の配下で、対象の設定の env に危険な集合（envpolicy の DANGEROUS_OVERRIDE_*。名前は定数から作る）の
  上書きがあれば、対話でも非対話でも開始しない（TARGET_ENV_OVERRIDE）。上書きの値は表示と出力に出さない。危険な集合の外の
  名前は止めない（対照）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import secrets
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy  # noqa: E402
from fixtures import build_repos  # noqa: E402
from preflight import mode as mode_mod  # noqa: E402

MISSING = support.MISSING
# (値, 期待の value, 期待の reason)。MISSING は変数を置かない
ATTENDED_ROWS = (
    ("1", mode_mod.INTERACTIVE, mode_mod.REASON_ATTENDED),
    ("0", mode_mod.NON_INTERACTIVE, mode_mod.REASON_NOT_ATTENDED),
    (MISSING, mode_mod.UNDETERMINED, mode_mod.REASON_MISSING),
)
# 同じ実行の B05 を起こし直す値（どれも判別できないので非対話として扱う）
RECALL_ROWS = (
    ("", mode_mod.UNDETERMINED, mode_mod.REASON_EMPTY),
    ("01", mode_mod.UNDETERMINED, mode_mod.REASON_UNEXPECTED),
    (" 1", mode_mod.UNDETERMINED, mode_mod.REASON_UNEXPECTED),
    ("1 ", mode_mod.UNDETERMINED, mode_mod.REASON_UNEXPECTED),
    ("true", mode_mod.UNDETERMINED, mode_mod.REASON_UNEXPECTED),
)
DECISION_CONTINUE = "continue"
DECISION_STOP = "stop"


def dangerous_names():
    """危険な集合の代表の名前（定数から作る。値を書き写さない）"""
    names = list(envpolicy.DANGEROUS_OVERRIDE_EXACT)
    names += [prefix + "SAMPLE" for prefix in envpolicy.DANGEROUS_OVERRIDE_PREFIXES]
    names += ["SAMPLE" + suffix for suffix in envpolicy.DANGEROUS_OVERRIDE_SUFFIXES]
    return names


class Base(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（bb.sh は bash で起動する）"))
        self.sb = tree_testlib.Sandbox()
        self.addCleanup(self.sb.close)
        os.makedirs(self.sb.path("ws"))
        self.target = build_repos.build_version_at(self.sb.path("target"), "before", git=self.sb.git)
        self.bb = support.BBRunner(self.sb)

    def assert_decision(self, envelope, code, value, reason, decision, stop_code=None):
        attended = envelope["data"]["attended"]
        self.assertEqual((attended["value"], attended["reason"]), (value, reason))
        self.assertEqual(envelope["data"]["decision"], decision)
        if decision == DECISION_CONTINUE:
            self.assertEqual(code, 0, envelope.get("display"))
        else:
            self.assertEqual(code, 10, envelope.get("display"))
            self.assertEqual((envelope.get("stop") or {}).get("code"), stop_code)


class AttendedValue(Base):
    def test_ac45_attended_values_through_bbsh(self):
        recall_run = None
        for raw, value, reason in ATTENDED_ROWS:
            with self.subTest(attended="(欠落)" if raw is MISSING else repr(raw)):
                run_id = self.bb.start_run(self.target, raw)
                code, envelope, _out, _err = self.bb.preflight(run_id, raw)
                if value == mode_mod.INTERACTIVE:
                    # 初回でも対話なら開始し、範囲の質問（B07 の後の asset）へ進む
                    self.assert_decision(envelope, code, value, reason, DECISION_CONTINUE)
                    recall_run = run_id
                    continue
                self.assert_decision(envelope, code, value, reason, DECISION_STOP, "SCOPE_UNCONFIRMED")
                self.bb.end(run_id, raw)
        # 同じ実行（B01〜B04 は対話）の B05 を、起動の環境の値だけ変えて起こし直す
        for raw, value, reason in RECALL_ROWS:
            with self.subTest(attended=repr(raw), recall=True):
                code, envelope, _out, _err = self.bb.preflight(recall_run, raw)
                self.assert_decision(envelope, code, value, reason, DECISION_STOP, "SCOPE_UNCONFIRMED")
        self.bb.end(recall_run, "1")
        # 範囲を対話で確定した後は、cwd が対象の外なら非対話でも開始する（静的・設定・依存。動的確認はしない）
        with self.subTest(attended="'0'", scope="confirmed"):
            audit = l2lib.Flow(mode="audit", hook=None, sandbox=self.sb, target=self.target)
            audit.run()
            self.assertTrue(audit.finished)
            run_id = self.bb.start_run(self.target, "0")
            code, envelope, _out, _err = self.bb.preflight(run_id, "0")
            self.assert_decision(envelope, code, mode_mod.NON_INTERACTIVE, mode_mod.REASON_NOT_ATTENDED, DECISION_CONTINUE)
            self.bb.end(run_id, "0")


class TargetEnvOverride(Base):
    def test_ac45_target_env_override_blocks_start(self):
        settings = os.path.join(self.target, ".claude", "settings.json")
        value = "bbenvvalue" + secrets.token_hex(6)
        # cwd が対象の配下（対話）。B01〜B04 を 1 回回し、対象の設定を書き換えながら B05 を起こし直す
        run_id = self.bb.start_run(self.target, "1", cwd=self.target)
        try:
            code, envelope, _out, _err = self.bb.preflight(run_id, "1", cwd=self.target)
            self.assertEqual(envelope["data"]["decision"], DECISION_CONTINUE, envelope.get("display"))
            # 対話で全部の名前、非対話（"0"）と判別できない（欠落）で代表の名前
            cases = [(name, "1") for name in dangerous_names()]
            cases.append((dangerous_names()[0], "0"))
            cases.append(("PYTHONPATH", MISSING))
            for name, attended in cases:
                with self.subTest(name=name, attended="(欠落)" if attended is MISSING else attended):
                    tree_testlib.write(settings, json.dumps({"env": {name: value}}) + "\n")
                    code, envelope, out, err = self.bb.preflight(run_id, attended, cwd=self.target)
                    self.assertEqual(code, 10, envelope.get("display"))
                    self.assertEqual(envelope["data"]["decision"], DECISION_STOP)
                    self.assertEqual((envelope.get("stop") or {}).get("code"), "TARGET_ENV_OVERRIDE")
                    # 上書きの値は出さない（名前は出してよい）
                    self.assertNotIn(value, out)
                    self.assertNotIn(value, err)
            # 危険な集合の外の名前は止めない（対照）
            with self.subTest(name="BBAPP_MODE", attended="1"):
                tree_testlib.write(settings, json.dumps({"env": {"BBAPP_MODE": value}}) + "\n")
                code, envelope, out, _err = self.bb.preflight(run_id, "1", cwd=self.target)
                self.assertNotEqual((envelope.get("stop") or {}).get("code"), "TARGET_ENV_OVERRIDE")
                self.assertNotIn("TARGET_ENV_OVERRIDE", envelope.get("reasons") or [])
                self.assertNotIn(value, out)
        finally:
            if os.path.exists(settings):
                os.remove(settings)
            self.bb.end(run_id, "1", cwd=self.target)


if __name__ == "__main__":
    unittest.main()
