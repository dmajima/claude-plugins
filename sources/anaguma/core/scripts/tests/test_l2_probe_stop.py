"""停止ファイル（STOP）の L2（AC-07・INV-07・INV-27）。

local の retest（127.0.0.1 の応答再生スタブ）で、手掛かりつきの指摘 2 件（/search と /items）の計画を送る。
- StopDuringSlowResponse: スタブは 9 秒の遅い応答を返し、最初の要求を受けた直後（応答の待ちの最中）に全セッション共通の停止
  ファイルを作る（利用者の代わり）。応答の後に新しい送信 0（スタブの受信 1 件・2 件目は stopped）、実行記録に stop 行
  （user_stop）、停止ファイルを作った後の intent 行 0、作ってから止めるまでの遅れがしきい値（local の間隔 + 1 要求の待ちの
  上限。netpolicy の定数から計算）の内、表示に停止の理由と「自動では再開しない」、終了コード 0（正当な終了）
- StopLeftAtStart: 開始の時に停止ファイルが残っている。全セッション共通は B01（session start）が、セッションごとは B25
  （probe prepare。診断区間の session_id が要るのでフックを通す）が、始めずに削除を促す（終了コード 13）。送信 0
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import time
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
from core import jsonio, netpolicy, safe_io  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

SLOW_S = 9
ROUTE_NAMES = ("search", "items")


def _parse(value):
    return jsonio.parse_iso_utc(value)


class StopDuringSlowResponse(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=ROUTE_NAMES)
        self.addCleanup(self.base.close)
        self.created = []
        self.flow = None

        def on_request(record):
            # 最初の要求を受けた直後（応答の待ちの最中）に停止ファイルを作る
            if not self.created and self.flow is not None:
                self.created.append((datetime.now(timezone.utc), support.write_stop(self.flow, "global")))

        slow = rs.slow(SLOW_S, "<p>late</p>")
        self.stub = rs.ReplayServer({"/search": slow, "/items": slow}, default=slow, on_request=on_request).start()
        self.addCleanup(self.stub.stop)

    def test_ac07_stop_during_slow_response(self):
        flow = support.local_retest(self.base, self.stub)
        self.flow = flow
        flow.run()
        self.assertTrue(flow.finished)
        self.assertEqual(len(self.created), 1, "最初の要求が届かない")
        created_at, stop_path = self.created[0]
        self.addCleanup(lambda: os.path.exists(stop_path) and os.remove(stop_path))
        plan = support.plan_of(flow)
        self.assertEqual(len(plan["dynamic"]["requests"]), 2)
        # 応答の後に新しい送信 0
        self.assertEqual(self.stub.count(), 1)
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        envelope = steps[0].envelope
        self.assertEqual(steps[0].exit, 0, envelope.get("display"))
        self.assertEqual(envelope["data"]["stop"], "user_stop")
        self.assertEqual(envelope["data"]["sent"], 1)
        self.assertTrue(any("停止ファイルで止めました" in line and "自動では再開しません" in line for line in envelope["display"]), envelope["display"])
        results = support.results_of(flow, envelope)
        self.assertEqual(sorted(item["skip"] for item in results["items"] if not item["sent"]), ["stopped"])
        # 実行記録: stop 行（user_stop）・停止ファイルの後の intent 0・遅れがしきい値の内
        stops = [row for row in support.runlog_of(flow, "stop")]
        self.assertEqual([row["data"]["reason"] for row in stops], ["user_stop"])
        intents = support.runlog_of(flow, "intent")
        self.assertEqual(len(intents), 1)
        for row in intents:
            self.assertLessEqual(_parse(row["ts"]), created_at)
        stopped_at = _parse(stops[0]["data"]["at"])
        threshold_s = netpolicy.interval_ms("local") / 1000.0 + netpolicy.REQUEST_TIMEOUT_S
        delay_s = (stopped_at - created_at).total_seconds()
        self.assertGreaterEqual(delay_s, 0)
        self.assertLessEqual(delay_s, threshold_s)
        # 停止ファイルは probe が作らず、消さない（利用者が消す）
        self.assertTrue(os.path.exists(stop_path))


class StopLeftAtStart(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=ROUTE_NAMES)
        self.addCleanup(self.base.close)
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)

    def test_ac07_leftover_stop_blocks_start(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（セッションごとの停止ファイルは診断区間の session_id が要る）"))
        for which, refusing in (("global", "session start"), ("session", "probe prepare")):
            with self.subTest(which=which):
                self.stub.clear()
                # セッションごとの停止ファイルは診断区間の session_id で決まるので、フックを通して診断区間を始める（local は witness を求めない）
                flow = support.local_retest(self.base, self.stub, hook="bash", hook_only=support.FAST_HOOKS)
                path = support.write_stop(flow, which)
                try:
                    started = time.monotonic()
                    flow.run()
                    self.assertTrue(flow.finished)
                    self.assertLess(time.monotonic() - started, 60)
                    refused = support.steps_of(flow, refusing)
                    self.assertEqual(len(refused), 1)
                    step = refused[0]
                    self.assertEqual(step.exit, 13, step.envelope.get("display"))
                    shown = "\n".join(step.envelope["display"])
                    self.assertIn(safe_io.to_slash(path), shown)
                    self.assertIn("停止ファイルが残っている", shown)
                    self.assertEqual(support.probe_steps(flow), [])
                    self.assertEqual(self.stub.count(), 0)
                    # 残っている停止ファイルを probe は消さない（消すのは利用者）
                    self.assertTrue(os.path.exists(path))
                finally:
                    if os.path.exists(path):
                        os.remove(path)


if __name__ == "__main__":
    unittest.main()
