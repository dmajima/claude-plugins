# B05（preflight run）の顧客の資産の動的確認の未対応の表示（AC-48・LD-76 の (1)）の L1
# - 顧客の資産の retest は reasons に CUSTOMER_DYNAMIC_UNSUPPORTED を持ち、display に固定文 FT-M.customer と 3 要素（何が起きたか・
#   次の手段は理由コードの一覧の逐語、影響は retest の場面の文）を出す。止めずに次（tree snapshot）へ進む（終了コード 0・stop なし）
# - audit と自身・自社の資産の表示は変えない
# 対象には書き込まない。git と claude --version は偽物（preflight_testlib）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import preflight_testlib as tl  # noqa: E402
from core import fixedtext, output, reasons  # noqa: E402
from preflight import preflight  # noqa: E402

RUN = tl.RUN
CODE = "CUSTOMER_DYNAMIC_UNSUPPORTED"
IMPACT = "動的確認を行わず、静的の再検査だけを行う"


def expected_lines():
    item = reasons.book().get(CODE)
    return [fixedtext.get("FT-M.customer"), "何が起きたか: " + item["what"], "影響: " + IMPACT, "次の手段: " + item["next"]]


class B05CustomerDynamic(unittest.TestCase):
    def b05(self, asset, mode, attended="1"):
        sb = tl.Sandbox()
        self.addCleanup(sb.close)
        if asset == "customer":
            key, target_dir = sb.register(asset="customer", confirmed=True, customer="Acme")
            sb.consent(key, target_dir)
        else:
            sb.register(asset=asset, confirmed=True)
        sb.env["CLAUDE_CODE_SESSION_ATTENDED"] = attended
        sb.make_run(mode=mode)
        env = preflight.run_envelope(RUN, sb.deps(), cwd=sb.ws, boundary=sb.root)
        json.loads(output.render(env))
        return env

    def test_ld76_retest_customer_three_elements(self):
        for attended, codes in (("1", [CODE]), ("0", [CODE, "NON_INTERACTIVE"])):
            with self.subTest(attended=attended):
                env = self.b05("customer", "retest", attended)
                self.assertEqual((env["exit"], env["stop"], env["reasons"]), (0, None, codes))
                display = env["display"]
                start = display.index(fixedtext.get("FT-M.customer"))
                self.assertEqual(display[start : start + 4], expected_lines())
                self.assertEqual(display.count(fixedtext.get("FT-M.customer")), 1)
                self.assertTrue(env["next"] and all(item["command"].endswith("tree snapshot --run " + RUN) for item in env["next"]))

    def test_ld76_audit_and_self_unchanged(self):
        for asset, mode in (("customer", "audit"), ("self", "retest")):
            with self.subTest(asset=asset, mode=mode):
                env = self.b05(asset, mode)
                self.assertEqual((env["exit"], env["stop"], env["reasons"]), (0, None, []))
                self.assertNotIn(fixedtext.get("FT-M.customer"), env["display"])
                self.assertFalse(any(line.startswith(("何が起きたか: ", "次の手段: ")) for line in env["display"]))


if __name__ == "__main__":
    unittest.main()
