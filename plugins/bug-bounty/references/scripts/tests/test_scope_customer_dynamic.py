# 顧客の資産の動的確認の未対応の表示（AC-48・LD-76 の (1)）の L1。顧客の資産の retest で動的のフェーズに当たる場面（B11 と B12 の
# 動的環境の入力・B14 の計画）の display に、固定文 FT-M.customer と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素を出す
# - 何が起きたか・次の手段は理由コードの一覧の逐語、影響は retest の場面の文（B14 の未実施の 3 要素と同じ）
# - 宛先を求めず、動的環境を登録せず、計画に動的確認を入れない（送信 0・書き込み 0。静的の再検査は続ける）
# - retest の外と自身・自社の資産の表示は変えない。B05 は tests/test_preflight_customer_dynamic.py
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import fixedtext, jsonio, reasons  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
CODE = "CUSTOMER_DYNAMIC_UNSUPPORTED"
CUSTOMER = "株式会社サンプル"
IMPACT = "動的確認を行わず、静的の再検査だけを行う"


def expected_lines():
    """固定文 FT-M.customer と 3 要素（何が起きたか・次の手段は一覧の逐語）"""
    item = reasons.book().get(CODE)
    return [fixedtext.get("FT-M.customer"), "何が起きたか: " + item["what"], "影響: " + IMPACT, "次の手段: " + item["next"]]


def new_home(test, mode="retest", asset="customer"):
    """前の実行で確認済みの範囲（顧客は期間内の承諾の記録つき）を置いた実行"""
    home = lib.Home(mode=mode)
    test.addCleanup(home.close)
    home.set_target(args={"mode": mode, "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False, "non_interactive": False})
    state = home.state()
    if asset == "customer":
        loc = common.location(home.deps, state, asset_class="customer", customer_name=CUSTOMER, create=True)
        doc = scope_guard.new_scope(home.deps, state, "customer", scope_guard.customer_block(CUSTOMER), None)
        consent_mod.save_consent(home.deps, loc, lib.customer_consent(home.deps, lib.NOW.date(), {"approver": "delegate"}), RUN)
    else:
        loc = common.location(home.deps, state, asset_class=asset, create=True)
        doc = scope_guard.new_scope(home.deps, state, asset)
    previous = "r20261101T000000Z-0a0b0c0d"
    doc["confirmed"] = {"run_id": previous, "at": jsonio.iso_utc(lib.NOW - timedelta(days=22)), "approval_ref": "runs/%s/approval.json" % previous}
    scope_guard.save_scope(home.deps, loc, doc, RUN)
    return home


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def plan_make(home):
    return lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)


def scope_of(home):
    doc, _status, _loc = scope_guard.load_scope(home.deps, home.state())
    return doc


class CustomerDynamicScenes(unittest.TestCase):
    def test_ld76_env_scenes_three_elements(self):
        home = new_home(self)
        # B11（B07 の next の step=env）: 宛先の雛形を出さず、固定文と 3 要素
        code, env = make(home, "env")
        self.assertEqual((code, env["reasons"], env["next"], env["data"]["ask"], env["stop"]), (0, [CODE], [], None, None))
        self.assertEqual(env["display"], expected_lines())
        self.assertNotIn("need_input", env["data"])
        # B12 に宛先の返事を渡しても読まずに同じ表示（宛先を登録せず、下書きも作らない）
        home.write_inbox("env-url.txt", "検証環境の URL: http://127.0.0.1:8080/\n")
        code, env = record(home, "env", "env-url.txt")
        self.assertEqual((code, env["reasons"], env["display"], env["next"]), (0, [CODE], expected_lines(), []))
        self.assertEqual(scope_of(home)["environments"], [])
        self.assertIsNone(common.load_run_doc(home.deps, RUN)["env_draft"])

    def test_ld76_retest_plan_three_elements(self):
        home = new_home(self)
        # 動的な再確認の要求（tmp/dynamic-requests.json）が無くても、顧客の資産の retest の計画は未対応の理由を出す
        code, env = plan_make(home)
        self.assertEqual((code, env["reasons"], env["data"]["dynamic"]), (0, [CODE], None))
        self.assertEqual(env["stop"]["code"], CODE)
        display = env["display"]
        start = display.index(fixedtext.get("FT-M.customer"))
        self.assertEqual(display[start : start + 4], expected_lines())
        self.assertIn("内容: 静的の再検査だけ（動的確認は実施しない: %s）" % reasons.book().get(CODE)["what"], env["data"]["body"])
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        self.assertIsNone(plan_doc["dynamic"])

    def test_ld76_outside_retest_and_self_unchanged(self):
        # retest の外（動的環境の登録の段を通らない）の顧客は固定文だけ
        home = new_home(self, mode="audit")
        code, env = make(home, "env")
        self.assertEqual((code, env["reasons"], env["display"]), (0, [CODE], [fixedtext.get("FT-M.customer")]))
        # 自身の資産の retest: 要求が無い計画に理由コードも 3 要素も無く、動的環境の入力は宛先の雛形
        home = new_home(self, asset="self")
        code, env = plan_make(home)
        self.assertEqual((code, env["reasons"], env["stop"]), (0, [], None))
        self.assertNotIn(fixedtext.get("FT-M.customer"), env["display"])
        self.assertIn("内容: 静的の再検査だけ（動的確認は実施しない: 動的確認の要求がありません）", env["data"]["body"])
        code, env = make(home, "env")
        self.assertEqual((code, env["reasons"], env["display"]), (0, [], list(ask.ENV_URL_TEMPLATE)))


if __name__ == "__main__":
    unittest.main()
