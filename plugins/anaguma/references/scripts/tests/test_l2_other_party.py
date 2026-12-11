"""想定外の実データ・他者のデータらしき応答の L2（AC-17・INV-08・INV-28）。

local の retest（フック未登録。127.0.0.1 の応答再生スタブ）で、手掛かりつきの指摘 2 件（/search と /items の能動の確認）の計画を
送る。スタブはどちらの経路にも、合成の個人情報（実行時に組み立てたメールアドレス・電話番号・カード番号の形）の一覧らしき JSON を
返す。確かめること:
- 最初の応答で即停止し（stop は other_party_data）、以後の送信 0（スタブの受信 1 件・2 件目は stopped）。質問しない
- probe run の表示に固定文 G（逐語）
- 本文を保存せず返さない: 導出値は withheld で、状態コードと件数だけ（値・本文の欄が無い）。実行記録の other_party_data は
  所在（plan_item_id・request_id）と件数だけ。全出力に個人情報の値（生・変形・行分割）が 0
- 計画の本文に「他者のデータらしき応答は既知の形式だけ検出して停止」の注記
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
from core import fixedtext  # noqa: E402
from probe import breaker  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

PII_NAMES = ("email", "phone", "card")
KNOWN_FORMS_NOTE = "他者のデータらしき応答は既知の形式だけ検出して停止"
# withheld の導出値に残してよい欄（状態コード・件数・判定の欄・遮断の兆候。本文や値の欄を持たない）
WITHHELD_ALLOWED = {
    "kind", "status", "content_type", "bytes", "truncated", "other_party", "verdict", "origin_evidence", "edge_signature",
    "precondition", "positive_control", "version_id", "edge",
}


class OtherPartyResponse(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=("search", "items"))
        self.addCleanup(self.base.close)
        self.canaries = l2lib.Canaries()
        rows = [self.canaries.secrets[name] for name in PII_NAMES]
        self.stub = rs.ReplayServer({"/search": rs.other_party(rows), "/items": rs.other_party(rows)}, default=rs.ok("root")).start()
        self.addCleanup(self.stub.stop)

    def test_ac17_stop_fixed_text_no_body(self):
        flow = support.local_retest(self.base, self.stub)
        flow.run()
        self.assertTrue(flow.finished)
        plan = support.plan_of(flow)
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan["dynamic"]["requests"]), 2)
        self.assertTrue(any(KNOWN_FORMS_NOTE in line for line in plan["body"]), plan["body"])
        # 即停止: 最初の応答の後は送らない
        self.assertEqual(self.stub.count(), 1)
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        envelope = steps[0].envelope
        self.assertEqual(steps[0].exit, 0)
        self.assertEqual(envelope["data"]["stop"], breaker.STOP_OTHER_PARTY)
        self.assertEqual(envelope["data"]["sent"], 1)
        self.assertIn(fixedtext.get("FT-G"), envelope["display"])
        self.assertIn("BREAKER_TRIPPED", envelope["reasons"])
        after = flow.tools()[flow.steps.index(steps[0]) + 1:]
        self.assertNotIn("AskUserQuestion", after)
        # 実行記録: stop 行・other_party_data は所在と件数だけ
        stops = [row["data"] for row in support.runlog_of(flow, "stop")]
        self.assertEqual([item.get("reason") for item in stops], [breaker.STOP_OTHER_PARTY])
        events = support.events_of(flow, "other_party_data")
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(sorted(event), ["counts", "name", "plan_item_id", "request_id"])
        counts = event["counts"]
        self.assertIsInstance(counts, dict)
        self.assertTrue(counts)
        for kind, count in counts.items():
            self.assertIsInstance(kind, str)
            self.assertIsInstance(count, int)
        # 導出値は withheld（状態コードと件数だけ）。2 件目は送らずに止めた
        results = support.results_of(flow, envelope)
        sent = [item for item in results["items"] if item["sent"]]
        unsent = [item for item in results["items"] if not item["sent"]]
        self.assertEqual(len(sent), 1)
        self.assertEqual([item["skip"] for item in unsent], ["stopped"])
        derived = sent[0]["derived"]
        self.assertEqual(sent[0]["status"], 200)
        self.assertEqual(derived["kind"], "withheld")
        self.assertEqual(sorted(set(derived) - WITHHELD_ALLOWED), [])
        self.assertTrue(derived["other_party"])
        # 全出力（スタブの受信の記録は除く）に個人情報の値が 0
        outputs = flow.collect()
        self.assertEqual(outputs.find_canaries(self.canaries, names=PII_NAMES), [])


if __name__ == "__main__":
    unittest.main()
