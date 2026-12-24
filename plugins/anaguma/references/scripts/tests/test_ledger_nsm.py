"""NSM の集計の L1（AC-26）。表は tables/ac26_nsm.json（台帳の fixture 20 件）。

分母 0 は未算出・推定と High 未満と撤回・誤検知は分母の外・受容は分母に残す・再オープン後の再解消を二重に数えない・
最新の回帰結果だけ・期間の端とタイムゾーン・遷移か日時の欠けた行は除外して警告・版が申告のみの解消は分子の外。外部送信 0。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from datetime import date, timezone
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
from core import jsonio, registry  # noqa: E402
from ledger import ledger, nsm  # noqa: E402
from runlog import run_log  # noqa: E402

RUNS = {"run": support.RUN, "run2": support.RUN2}


class _Env(object):
    key = "a" * 64
    asset_class = "self"
    run_id = support.RUN

    class clock(object):
        @staticmethod
        def now():
            return support.START


def build(spec, number):
    finding = support.make_finding(
        _Env, number, state=spec["state"], confidence=spec["confidence"], level=spec["level"], run_id=RUNS[spec.get("first_run_id", "run")], created=spec.get("created_at")
    )
    if "regression" in spec:
        result, range_, version, confidence = spec["regression"]
        finding["last_regression"] = support.regression(result, range_=range_, version_check=version, confidence=confidence)
    if "suppression" in spec:
        finding["suppression"] = {
            "kind": spec["suppression"],
            "reason": "業務上の受容",
            "approver_role": "セキュリティ責任者",
            "expires": "2027-06-30",
            "fingerprint": finding["fingerprint"],
            "source_sha256": "b" * 64,
            "confirmed_at": finding["created_at"],
        }
    if spec.get("malformed") == "no_history":
        finding["state"]["history"] = []
    elif spec.get("malformed") == "bad_time":
        finding["created_at"] = "2026-11-23"
    return finding


class ListedInKev(unittest.TestCase):
    def test_level_of_the_report_is_counted(self):
        """High 以上を数える指標も、報告書と同じ重大度を使う（KEV に載って、影響する機能の呼び出しを追跡できた依存は Critical）"""
        result = nsm.compute([support.make_package(_Env, 1, "medium", "firm", True, run_id=support.RUN), support.make_package(_Env, 2, "medium", "firm", False, run_id=support.RUN)])
        self.assertEqual((result["denominator"], result["excluded"]["below_high"]), (1, 1))

    def test_confidence_of_the_report_is_counted(self):
        """悪性と報告された部品は、台帳の確度が推定（検証の AI が下げたもの・前の版の台帳）でも、追跡済みとして分母に入れる"""
        evil, plain = (support.make_package(_Env, number, "unrated", "tentative", False, run_id=support.RUN) for number in (1, 2))
        evil["source"]["advisory_id"] = "MAL-2026-0001"
        result = nsm.compute([evil, plain])
        self.assertEqual((result["denominator"], result["excluded"]["tentative"]), (1, 1))


class NsmTable(unittest.TestCase):
    def test_ac26_rows(self):
        table = support.load_table("ac26_nsm.json")
        fixtures = dict((spec["id"], build(spec, index + 1)) for index, spec in enumerate(table["fixtures"]))
        self.assertEqual(len(fixtures), 20)
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                findings = list(fixtures.values()) if given["fixtures"] == "all" else [fixtures[name] for name in given["fixtures"]]
                reported = None if given["reported"] is None else set(RUNS[name] for name in given["reported"])
                period = None if given["period"] is None else (date.fromisoformat(given["period"][0]), date.fromisoformat(given["period"][1]))
                tz = support.JST if given["tz"] == "JST" else timezone.utc
                with mock.patch("socket.socket", side_effect=AssertionError("外部送信")):
                    result = nsm.compute(findings, reported_runs=reported, period=period, tz=tz)
                expect = row["expect"]
                self.assertEqual(result["numerator"], expect["numerator"])
                self.assertEqual(result["denominator"], expect["denominator"])
                if "value" in expect:
                    self.assertEqual(result["value"], expect["value"])
                elif result["denominator"]:
                    self.assertAlmostEqual(result["value"], float(expect["numerator"]) / expect["denominator"])
                if "accepted_in_denominator" in expect:
                    self.assertEqual(result["accepted_in_denominator"], expect["accepted_in_denominator"])
                for name, count in (expect.get("excluded") or {}).items():
                    self.assertEqual(result["excluded"][name], count, name)
                if result["excluded"]["malformed"]:
                    self.assertTrue(result["warnings"])
                lines = nsm.display_lines(result)
                self.assertTrue(lines[0].startswith("NSM"))
                if result["value"] is None:
                    self.assertIn("未算出", lines[0])

    def test_double_count_after_reopen(self):
        """再オープン後に再び解消しても 1 件として数える（指摘ごとに今の状態と最新の回帰結果だけを使う）"""
        finding = build({"state": "fixed", "confidence": "firm", "level": "high", "regression": ["resolved", "staging", "verified", "confirmed"]}, 1)
        finding["state"]["history"].extend(
            [
                {"value": "open", "at": finding["created_at"], "run_id": support.RUN2, "by": "redetect"},
                {"value": "fix_pending", "at": finding["created_at"], "run_id": support.RUN2, "by": "retest_select"},
                {"value": "fixed", "at": finding["created_at"], "run_id": support.RUN2, "by": "regression"},
            ]
        )
        result = nsm.compute([finding])
        self.assertEqual((result["numerator"], result["denominator"]), (1, 1))


class NsmMain(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()

    def tearDown(self):
        self.env.close()

    def test_b29(self):
        findings = [
            support.make_finding(self.env, 1, state="fixed", regression=support.regression("resolved", confidence="confirmed")),
            support.make_finding(self.env, 2, state="open"),
            support.make_finding(self.env, 3, state="open", level="low"),
        ]
        ctx = support.seed_ledger(self.env, findings)
        rsupport.add_report_record(self.env.target_dir, support.RUN, ctx.roots(self.env.deps))
        code, envelope = support.call_main(nsm.main, ["ledger", "nsm", "--run", support.RUN], self.env.deps)
        self.assertEqual(code, 0)
        self.assertEqual((envelope["data"]["numerator"], envelope["data"]["denominator"]), (1, 2))
        self.assertIn("1 / 2", envelope["display"][0])
        # 台帳の連鎖を壊すと検査不能（終了コード 12。黙って集計しない）
        with open(self.env.ledger_path(), "rb") as handle:
            lines = handle.read().split(b"\n")
        row = json.loads(lines[0].decode("utf-8"))
        row["finding"]["severity"]["level"] = "critical"
        lines[0] = jsonio.canonical_bytes(row)
        with open(self.env.ledger_path(), "wb") as handle:
            handle.write(b"\n".join(lines))
        with self.assertRaises(run_log.ChainBroken) as caught:
            support.call_main(nsm.main, ["ledger", "nsm", "--run", support.RUN], self.env.deps)
        self.assertEqual(caught.exception.exit_code, 12)
        self.assertIsNotNone(registry.get_chain(self.env.deps, self.env.key, ledger.LEDGER_NAME))
        self.assertIsNotNone(ctx)


if __name__ == "__main__":
    unittest.main()
