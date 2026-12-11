# 顧客の承諾の入力を受け付けた画面（B09 consent check の display）の FT-W（LD-90 の (4)。法務の Minor 6 の (b)）
# - 個人データの取り決め（と終了時の返却・削除）は ⑥（この後の承認の質問）で決まる。決まるまでは未確認なので、B09 が受け付けたときに
#   FT-W と同じ警告を出す（報告書より前。固定文は FT-W の差し込みを使い、増やさない）
# - 検証環境の承諾（自身・自社）・再提示・止めたときは出さない。⑥ で両方を選べば承認の画面には出ない（既存の振る舞い）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import fixedtext  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402

RUN = lib.RUN_ID
BOTH = ["個人データの扱い", "契約終了時の返却と削除"]


def call(home, words):
    module = {"ask": ask, "consent": consent_mod, "plan": plan_mod}[words[0]]
    return lib.call(module, words, home.deps)


def customer_text(today, start=-1, end=30):
    return (
        "顧客名（組織名）: 株式会社サンプル\n承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001\n"
        "開始（YYYY-MM-DD）: %s\n終了（YYYY-MM-DD）: %s\n" % ((today + timedelta(days=start)).isoformat(), (today + timedelta(days=end)).isoformat())
    )


class ConsentCheckWarning(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home(mode="audit")
        self.addCleanup(self.home.close)
        self.home.set_target()
        self.today = lib.NOW.date()

    def customer(self):
        code, env = call(self.home, ["ask", "make", "--run", RUN, "--step", "asset"])
        self.assertEqual(code, 0)
        code, env = call(self.home, ["ask", "record", "--run", RUN, "--step", "asset", "--inbox", self.home.answer(env, [[2]])])
        self.assertEqual((code, env["data"]["asset_class"]), (0, "customer"))
        code, env = call(self.home, ["consent", "template", "--run", RUN])
        self.assertEqual(code, 0)

    def check(self, name="consent-1.txt"):
        return call(self.home, ["consent", "check", "--run", RUN, "--inbox", name])

    def test_ld90_customer_input_shows_ft_w(self):
        self.customer()
        self.home.write_inbox("consent-1.txt", customer_text(self.today))
        code, env = self.check()
        self.assertEqual((code, env["data"]["accepted"]), (0, True))
        warning = consent_mod.warning_line(BOTH)
        self.assertIn(warning, env["display"])
        self.assertEqual(env["display"].count(warning), 1)
        # FT-W の逐語（〈〉の差し込みだけを未確認の項目名に置き換えた文）。ほかの固定文を足していない
        text = fixedtext.get("FT-W")
        self.assertEqual(warning, text[: text.find("〈")] + "・".join(BOTH) + text[text.find("〉") + 1 :])
        # 承諾の入力の行と ⑥ の案内の後、申告の注意の前に出す
        index = env["display"].index(warning)
        self.assertTrue(env["display"][index - 1].startswith("承諾者・承諾書の範囲・契約の確認と実行の承認は"))
        self.assertTrue(env["display"][index + 1].startswith("承諾者の権限と承諾書の真正性は"))

    def test_ld90_not_shown_on_retry_or_stop(self):
        self.customer()
        self.home.write_inbox("consent-1.txt", customer_text(self.today, start=1))
        code, env = self.check()
        self.assertEqual((code, env["data"]["retry"]), (0, True))
        self.assertNotIn(consent_mod.warning_line(BOTH), env["display"])
        self.home.write_inbox("consent-2.txt", customer_text(self.today, end=-1))
        code, env = self.check("consent-2.txt")
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))
        self.assertNotIn(consent_mod.warning_line(BOTH), env["display"])

    def test_ld90_env_consent_has_no_ft_w(self):
        home = lib.Home(mode="retest")
        self.addCleanup(home.close)
        home.set_target()
        code, env = lib.call(ask, ["ask", "make", "--run", RUN, "--step", "asset"], home.deps)
        lib.call(ask, ["ask", "record", "--run", RUN, "--step", "asset", "--inbox", home.answer(env, [[1]])], home.deps)
        lib.call(ask, ["ask", "make", "--run", RUN, "--step", "env"], home.deps)
        home.write_inbox("env-url.txt", "検証環境の URL: https://staging.example.com/\n")
        lib.call(ask, ["ask", "record", "--run", RUN, "--step", "env", "--inbox", "env-url.txt"], home.deps)
        code, env = lib.call(ask, ["ask", "make", "--run", RUN, "--step", "env"], home.deps)
        code, env = lib.call(ask, ["ask", "record", "--run", RUN, "--step", "env", "--inbox", home.answer(env, [[2], [2], [0]])], home.deps)
        self.assertEqual((code, env["data"]["class"]), (0, "staging"))
        lib.call(consent_mod, ["consent", "template", "--run", RUN], home.deps)
        home.write_inbox(
            "consent-1.txt",
            "承諾者の役割: 情報システム部長\n承諾の根拠の識別子: TICKET-42\n開始（YYYY-MM-DD）: %s\n終了（YYYY-MM-DD）: %s\n"
            % ((self.today - timedelta(days=1)).isoformat(), (self.today + timedelta(days=30)).isoformat()),
        )
        code, env = lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", "consent-1.txt"], home.deps)
        self.assertEqual((code, env["data"]["kind"], env["data"]["accepted"]), (0, "env", True))
        self.assertFalse([line for line in env["display"] if line.startswith(fixedtext.get("FT-W")[:10])])

    def test_ld90_approval_after_both_items_has_no_ft_w(self):
        # ⑥ で個人データ・返却と削除の両方を選べば、承認の画面には FT-W が出ない（B09 の警告は ⑥ の前の未確認を示すだけ）
        self.customer()
        self.home.write_inbox("consent-1.txt", customer_text(self.today))
        self.check()
        call(self.home, ["plan", "make", "--run", RUN])
        code, env = call(self.home, ["ask", "make", "--run", RUN, "--step", "approve"])
        self.home.clock.advance(10)
        code, env = call(self.home, ["ask", "record", "--run", RUN, "--step", "approve", "--inbox", self.home.answer(env, [[1], [2], [0, 1, 2], [1]])])
        self.assertEqual((code, env["data"]["approved"]), (0, True))
        self.assertFalse([line for line in env["display"] if line.startswith(fixedtext.get("FT-W")[:10])])


if __name__ == "__main__":
    unittest.main()
