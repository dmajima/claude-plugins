# 顧客版の詳細の報告書の「顧客と承諾」の表示（AC-29。t3-w4 の報告。表示だけの直し）の L1
# - 承諾の記録の役割の符号（access_admin・delegate・operator）を日本語の表示名で出し、符号をそのまま出さない（一覧に無い符号も）
# - 承諾の期間は記録しないので、「- 承諾の記録:」に記録した日と、期間を承諾書で確かめる旨を出す（期間内とは書かない）
# - 承諾の記録（consent.json）の値は変えない
# 材料は tests/test_report_render.py の Fixture で作る（通信をしない）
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

import test_report_render as trr  # noqa: E402
import scope as scope_common  # noqa: E402
from core import output, window  # noqa: E402
from report import report_render  # noqa: E402
from scope import consent as consent_mod  # noqa: E402

RUN = trr.RUN
VERIFIER = "承諾書を確かめた者の役割: 受託側（利用者）"
CODES = ("access_admin", "delegate", "operator", "legal_head")


def render(approver="access_admin", consent=True):
    """顧客の資産の報告書を作り、(詳細, 書いた後の consent.json の approver_role・verified_by_role)"""
    fixture = trr.Fixture({"asset": "customer", "consent": {"selected": ["ai", "personal", "return"]} if consent else None, "findings": [{"n": 1}]})
    try:
        env = fixture.env
        loc = scope_common.location(env.deps, window.load_state(env.deps, RUN))
        if approver != "access_admin":
            given = {"document_ref": "契約書 第 12 号", "customer_name": trr.CUSTOMER_NAME, "document": None, "input_sha256": "0" * 64}
            record = consent_mod.customer_record(env.deps, RUN, given, "delegate", "full", {"ai", "personal", "return"})
            record["approver_role"] = approver
            consent_mod.save_consent(env.deps, loc, record, RUN)
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], env.deps)
        if code != 0:
            raise AssertionError(envelope)
        _summary, detail = trr.read_reports(envelope)
        if not consent:
            return detail.decode("utf-8"), None
        with open(scope_common.output_of(env.deps, loc).path(consent_mod.CONSENT_REL), "r", encoding="utf-8") as handle:
            stored = json.load(handle)
        return detail.decode("utf-8"), (stored["approver_role"], stored["verified_by_role"])
    finally:
        fixture.close()


def customer_section(detail):
    start = detail.index("## 顧客と承諾\n")
    return detail[start : detail.index("\n## ", start + 1)]


class CustomerHeader(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def test_ac29_role_labels(self):
        cases = (
            ("access_admin", "顧客のアクセス管理者"),
            ("delegate", "委任を受けた顧客の担当者"),
            ("legal_head", report_render.ROLE_NOT_LISTED),
        )
        for approver, label in cases:
            with self.subTest(approver=approver):
                detail, stored = render(approver)
                self.assertIn("- 承諾者の役割: %s・%s" % (label, VERIFIER), customer_section(detail))
                # 符号は（Markdown の _ の逃がしの形も）出さない。記録の値は変えない
                for code in CODES:
                    self.assertNotIn(code, detail)
                    self.assertNotIn(code.replace("_", "\\_"), detail)
                self.assertEqual(stored, (approver, consent_mod.VERIFIED_BY_ROLE))

    def test_ac29_recorded_day_instead_of_period(self):
        detail, _stored = render()
        section = customer_section(detail)
        self.assertIn("- 顧客: %s（承諾の記録あり）" % trr.CUSTOMER_NAME, section)
        self.assertIn("- 承諾を記録した日: 2026-11-23。" + consent_mod.PERIOD_NOTE, section)
        self.assertNotIn("期間内", detail)
        detail, _stored = render(consent=False)
        section = customer_section(detail)
        self.assertIn("- 顧客: %s（承諾の記録なし）" % trr.CUSTOMER_NAME, section)
        self.assertIn("- 承諾を記録した日: なし", section)


if __name__ == "__main__":
    unittest.main()
