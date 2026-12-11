# 顧客版の詳細の報告書の「顧客と承諾」の表示（AC-29。t3-w4 の報告。表示だけの直し）の L1
# - 承諾の記録の役割の符号（access_admin・delegate・operator）を日本語の表示名で出し、符号をそのまま出さない（一覧に無い符号も）
# - 「- 期間:」の見出しと、期間の文（scope/consent.py の period_text）の先頭の「期間」を重ねない。期限切れ・開始前の注記は残す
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
from core import output, registry  # noqa: E402
from report import report_render  # noqa: E402
from scope import consent as consent_mod  # noqa: E402

RUN = trr.RUN
VERIFIER = "承諾書を確かめた者の役割: 受託側（利用者）"
CODES = ("access_admin", "delegate", "operator", "legal_head")


def render(approver="access_admin", start="2026-11-01", end="2026-12-31"):
    """顧客の資産の報告書を作り、(詳細, 書いた後の consent.json の approver_role・verified_by_role)"""
    fixture = trr.Fixture({"asset": "customer", "consent": {"selected": ["ai", "personal", "return"], "start": start, "end": end}, "findings": [{"n": 1}]})
    try:
        env = fixture.env
        if approver != "access_admin":
            given = {"document_ref": "契約書 第 12 号", "customer_name": trr.CUSTOMER_NAME, "start": start, "end": end, "hours": None, "input_sha256": "0" * 64}
            record = consent_mod.customer_record(env.deps, RUN, given, "delegate", "full", {"ai", "personal", "return"})
            record["approver_role"] = approver
            registry.write_registered(env.deps, env.key, env.target_dir, "consent.json", "consent", record, RUN, data_root=env.data_root, target_realpath=env.target)
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", RUN], env.deps)
        if code != 0:
            raise AssertionError(envelope)
        _summary, detail = trr.read_reports(envelope)
        with open(os.path.join(env.target_dir, "consent.json"), "r", encoding="utf-8") as handle:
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

    def test_ac29_period_without_repeated_word(self):
        cases = (
            ("期間内", "2026-11-01", "2026-12-31", "- 期間: 2026-11-01〜2026-12-31・残り "),
            ("期限切れ", "2026-10-01", "2026-11-01", "- 期間: 2026-10-01〜2026-11-01（期限切れ）"),
            ("開始前", "2026-12-01", "2026-12-31", "- 期間: 2026-12-01〜2026-12-31（開始前）"),
        )
        for label, start, end, line in cases:
            with self.subTest(case=label):
                detail, _stored = render(start=start, end=end)
                section = customer_section(detail)
                self.assertIn(line, section)
                self.assertNotIn("期間: 期間", detail)
        self.assertEqual(report_render.period_label("未記録"), "未記録")


if __name__ == "__main__":
    unittest.main()
