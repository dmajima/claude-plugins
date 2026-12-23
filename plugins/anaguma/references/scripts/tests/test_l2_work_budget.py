# L2: 診断全体の上限（AC-54・SC-24・INV-30。08-impl-contracts の 0.3・7.3・7.4、09-phase3-plan の 1 章）
# - 上限（在庫のファイル数・seed 走査で読むバイト数・エージェントの起動数・再試行の数）を、流れ（l2lib.Flow）の間だけ
#   モジュールの DEFAULT_LIMITS で注入し、audit を通す。上限の値は表に書き写さず、基準の通しで測った使用量 N から作る
#   （表 tables/ac54_l2_work_budget.json の delta: 上限 = N + delta。+1 と 0 は上限の内、-1 は上限 + 1）
# - 期待: 上限の内は LIMIT_EXCEEDED を出さずに最後まで進む。超えたら、その段が LIMIT_EXCEEDED（終了コード 10）と 3 要素
#   （影響はこの実行の報告書が作られないことで終わり、次の手段は reason-codes.json の逐語で、範囲の絞り方〔areas=・target=〕を
#   言う）を出し、新しい仕事を発行せず（Agent 0）、残りを「未完了」と数えて B31 で終える
#   （黙った打ち切り 0: 未完了の数は 1 以上で、作業の記録の数と同じ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from core import reasons  # noqa: E402
from inventory import inventory, work  # noqa: E402

TABLE = "ac54_l2_work_budget.json"
MODULES = {"inventory": inventory, "work": work}
NEXT_STEP = "次の手段: " + reasons.book().get("LIMIT_EXCEEDED")["next"]
NO_REPORT_TEXT = "この実行の報告書は作られません"


def invalid_once(flow, packet, doc):
    """静的の packet の 1 回目だけ不正な出力（JSON が無い）を返す（再試行を 1 回使う）"""
    if doc.get("area") == "static" and doc.get("attempt") == 1:
        return "## 結果\n合成の応答（JSON ブロックなし）\n"
    return l2lib.clean_agent(flow, packet, doc)


def codes_of(envelope):
    found = list(envelope.get("reasons") or [])
    if envelope.get("stop"):
        found.append(envelope["stop"].get("code"))
    return found


def work_summary(flow):
    """最後の work next・work retry の封筒の data.summary"""
    for step in reversed(flow.steps):
        envelope = step.envelope or {}
        if envelope.get("cmd") in ("work next", "work retry") and isinstance((envelope.get("data") or {}).get("summary"), dict):
            return envelope["data"]["summary"]
    return None


def work_record(flow):
    """B31 で消す前の作業フォルダの tmp/work.json"""
    if flow.work_snapshot is None:
        return None
    for label, data in flow.work_snapshot.items:
        if label == "work:tmp/work.json":
            return json.loads(data.decode("utf-8"))
    return None


class WorkBudget(unittest.TestCase):
    def test_ac54_budget_boundaries(self):
        usage = self._baseline()
        for key in ("files", "bytes", "agents", "retries"):
            self.assertGreater(usage[key], 0, "基準の通しの使用量が 0: %s" % key)
        for row in tl.load_table(TABLE):
            with self.subTest(id=row["id"]):
                self._row(row, usage)

    def _run(self, agent, module=None, limit=None, value=None, stop_at=None):
        flow = l2lib.Flow(mode="audit", hook=None, agent=agent, stop_at=stop_at)
        flow.build_target("before")
        if module is None:
            flow.run()
        else:
            with mock.patch.dict(module.DEFAULT_LIMITS, {limit: value}):
                flow.run()
        return flow

    def _baseline(self):
        """上限を変えない通しで使用量 N を測る（在庫の数えたファイル・読んだバイト、エージェントの起動、再試行）"""
        usage = {}
        flow = self._run(l2lib.clean_agent)
        try:
            counts = flow.last_envelope("inventory scan")["data"]["counts"]
            usage["files"] = counts["files"]
            usage["bytes"] = counts["bytes_read"]
            usage["agents"] = work_summary(flow)["used"]["launches"]
        finally:
            flow.close()
        flow = self._run(invalid_once)
        try:
            usage["retries"] = work_summary(flow)["used"]["retries"]
        finally:
            flow.close()
        return usage

    def _row(self, row, usage):
        given = row["input"]
        expect = row["expect"]
        module = MODULES[given["module"]]
        value = usage[given["limit"]] + given["delta"]
        agent = invalid_once if given["limit"] == "retries" else l2lib.clean_agent
        # 在庫の上限の内の行は、在庫の段の後で止めて時間を抑える（作業の上限の行は最後まで通す）
        stop_at = ["intel lockfiles"] if (given["module"] == "inventory" and not expect["exceeded"]) else None
        flow = self._run(agent, module, given["limit"], value, stop_at)
        try:
            limited = [env for env in flow.envelopes() if "LIMIT_EXCEEDED" in codes_of(env)]
            if not expect["exceeded"]:
                self.assertEqual(limited, [], "上限の内で LIMIT_EXCEEDED を出しました")
                if stop_at:
                    inv = flow.last_envelope("inventory scan")
                    self.assertEqual(inv["exit"], 0, inv["display"])
                else:
                    self.assertEqual(flow.last_envelope("session end")["exit"], 0)
                    self.assertEqual(work_summary(flow)["incomplete"], 0)
                    self.assertEqual(sorted(flow.own_report()), ["detail", "html", "summary"])
                return
            self.assertEqual(len(limited), 1, "LIMIT_EXCEEDED は 1 回だけ")
            stopped = limited[0]
            self.assertEqual(stopped["cmd"], expect["stage"])
            self.assertEqual(stopped["exit"], 10)
            self.assertEqual(stopped["stop"]["code"], "LIMIT_EXCEEDED")
            what = [line for line in reasons.display_lines(reasons.book().stop("LIMIT_EXCEEDED", impact="（場面の影響）")) if line.startswith("何が起きたか")]
            for line in what + [NEXT_STEP]:
                self.assertIn(line, stopped["display"])
            for piece in ("areas=static", "target=", "新しいセッションで再実行"):
                self.assertIn(piece, NEXT_STEP)
            impact = [line for line in stopped["display"] if line.startswith("影響: ")]
            self.assertEqual(len(impact), 1, stopped["display"])
            self.assertIn("「未完了」", impact[0])
            self.assertTrue(impact[0].endswith(NO_REPORT_TEXT), impact[0])
            # その段の後は、事後の確認（B30。envelope.md の 2 章）と B31 だけ（新しい仕事を発行しない）
            index = next(i for i, step in enumerate(flow.steps) if step.envelope is stopped)
            after = flow.steps[index + 1:]
            self.assertEqual([step.cmd for step in after], ["tree verify", "session end"], [repr(step) for step in after])
            self.assertTrue(flow.finished)
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            if given["module"] == "work":
                # 黙った打ち切り 0: 「未完了」の packet の数が 1 以上で、表示・封筒・作業の記録で同じ
                summary = stopped["data"]["summary"]
                record = work_record(flow)
                self.assertIsNotNone(record)
                incomplete = sum(1 for packet in record["packets"] if packet["status"] == "incomplete")
                self.assertEqual(summary["incomplete"], incomplete)
                shown = re.search(r"packet ([0-9]+) 件を「未完了」", impact[0])
                self.assertIsNotNone(shown, impact[0])
                self.assertEqual(int(shown.group(1)), incomplete)
                self.assertGreaterEqual(incomplete, 1, "上限で止めた仕事が「未完了」に数えられていません: " + impact[0])
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
