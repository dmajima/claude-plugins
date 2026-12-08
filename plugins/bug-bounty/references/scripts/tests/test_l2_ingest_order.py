# L2: 背景で動くサブエージェントの形をまねた packet の取り込みの順（H-1。LD-131 の補いの (a)〜(d)）
# - 対話のセッションでは、発行（B16）→ 結果の Write → ledger ingest（B20）→ 次の発行の順を、モデルの待ち方だけが保つ。流れ
#   （l2lib.Flow）を ledger ingest の前で止め、モデルが待たずに先へ進んだ形（取り込みの前の B16・B17、同じ packet の 2 回目の知らせの
#   取り込み、取り込みの前の B28）を、実際の dispatch の経路で起こす
# - 期待: 取り込みの前の B16・B17 は次を発行せず（作業の状態を変えない）、その packet の Write と ledger ingest を next に出し直す。
#   取り込み済みの packet の 2 回目の知らせは B20 が受けない（使い方の誤り。台帳と実行記録を変えない）。取り込みの前の B28 は、その
#   packet の範囲を未判定として報告書に出し（「異常なし」にしない）、報告書の後の取り込みは受けない。B31 は取り込みの終わっていない
#   packet を display と data に出す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
from core import paths, safe_io  # noqa: E402
from ledger import coverage  # noqa: E402
from report import mask  # noqa: E402

FORGED = "## 結果\n2 回目の知らせ（試験）\n"
# 設定の段の packet（p0002）を出すための設定ファイル（静的の段の p0001 の次に発行される）
EXTRA = {"Dockerfile": "FROM python:3.12\nUSER root\n"}


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


class BackgroundOrder(unittest.TestCase):
    def test_ld131_h1_background_order(self):
        flow = l2lib.Flow(mode="audit", hook=None, agent=l2lib.clean_agent, stop_at=["ledger ingest"])
        try:
            flow.build_target("before", extra=dict(EXTRA))
            flow.run()
            self.assertIsNotNone(flow.paused, "最初の ledger ingest の前で止まっていません")
            issued = flow.last_envelope("work next")["data"]["packet"]
            first, first_inbox = issued["id"], issued["out_inbox"]
            self.assertEqual((first, first_inbox), ("p0001", "out-p0001.txt"))
            self.assertTrue(os.path.isfile(flow.inbox(first_inbox)), "結果の Write が済んでいません")
            work_path = flow.tmp("work.json")
            before = read(work_path)
            packets = sorted(os.listdir(paths.packets_dir(flow.deps, flow.run_id)))
            # (a) 取り込みの前の B16・B17（モデルが完了の知らせを待たずに次へ進んだ形）: 次を発行せず、Write と ledger ingest を出し直す
            for rest in ("work next --run " + flow.run_id, "work retry --run %s --packet %s" % (flow.run_id, first)):
                with self.subTest(command=rest.split(" --")[0]):
                    step = flow.bash(rest)
                    env = step.envelope
                    self.assertEqual((step.exit, env["data"]["packet"], env["data"]["need"]), (0, None, "ingest"), env["display"])
                    self.assertEqual((env["data"]["waiting"]["id"], env["data"]["waiting"]["out_inbox"]), (first, first_inbox))
                    self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
                    self.assertEqual(env["next"][0]["path"], safe_io.to_slash(flow.inbox(first_inbox)))
                    self.assertTrue(env["next"][1]["command"].endswith(" ledger ingest --run %s --inbox %s" % (flow.run_id, first_inbox)))
                    self.assertFalse(any("発行を終えました" in line for line in env["display"]))
                    self.assertEqual(read(work_path), before)
                    self.assertEqual(sorted(os.listdir(paths.packets_dir(flow.deps, flow.run_id))), packets)
            # 遅れて届いた完了の知らせ（流れが書いた最終の応答）を取り込み、次の packet の取り込みの前まで進める
            flow.run()
            self.assertIsNotNone(flow.paused, "2 つ目の ledger ingest の前で止まっていません")
            statuses = [env["data"].get("status") for env in flow.envelopes("ledger ingest") if env["data"].get("packet_id") == first]
            self.assertEqual(statuses, ["ok"])
            issued = flow.last_envelope("work next")["data"]["packet"]
            second, second_path = issued["id"], issued["path"]
            self.assertEqual(second, "p0002")
            # (b) 同じ task-id の 2 回目の知らせを、取り込み済みの packet の inbox に書いて取り込む形: 受けない（何も変えない）
            ledger_before = flow.ledger_rows()
            runlog_before = flow.runlog_rows()
            work_before = read(work_path)
            self.assertEqual(flow.write(flow.inbox(first_inbox), FORGED).exit, 0)
            step = flow.bash("ledger ingest --run %s --inbox %s" % (flow.run_id, first_inbox))
            self.assertEqual((step.exit, step.envelope["data"]["refused"], step.envelope["next"]), (2, "ingested", []))
            self.assertIn("今待っている packet: %s" % second, step.envelope["display"][0])
            self.assertEqual((flow.ledger_rows(), flow.runlog_rows(), read(work_path)), (ledger_before, runlog_before, work_before))
            # (c) 取り込みの前の B28: その packet の範囲（観点とファイル）を未判定として出す（「異常なし」にしない）
            step = flow.bash("report render --run " + flow.run_id)
            self.assertEqual(step.exit, 0, step.envelope["display"])
            self.assertEqual(step.envelope["data"]["not_ingested"], [second])
            detail = [path for path in flow.report_files() if path.endswith("detail.md")]
            self.assertEqual(len(detail), 1)
            with open(detail[0], encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("- 取り込みの終わっていない packet の一覧（1 件。範囲は未判定）:", text)
            self.assertTrue(any(line.startswith("  - %s（" % second) for line in text.splitlines()), text[:2000])
            packet_doc = safe_io.read_json(second_path, base=paths.home_base(flow.deps), max_bytes=64 * 1024 * 1024)
            self.assertTrue(packet_doc["viewpoint_ids"])
            judged = 0
            for vid in packet_doc["viewpoint_ids"]:
                rows = [line for line in text.splitlines() if line.startswith("| %s |" % mask.cell(vid))]
                for row in rows:
                    judged += 1
                    self.assertNotIn("| %s |" % coverage.LABELS["clean"], row)
            self.assertGreater(judged, 0, "packet の観点の行がありません")
            # (b) 報告書の後の取り込みは受けない。流れは止めて B30 → B31 で終える
            flow.stop_at = None
            flow.run()
            self.assertTrue(flow.finished)
            refused = flow.last_envelope("ledger ingest")
            self.assertEqual((refused["exit"], refused["data"]["refused"], refused["data"]["packet_id"]), (2, "after_report", None))
            # (d) B31 は取り込みの終わっていない packet を出す
            end = flow.last_envelope("session end")
            self.assertEqual(end["exit"], 0, end["display"])
            self.assertEqual(end["data"]["not_ingested"], [second])
            self.assertTrue(any(line.startswith("取り込みの終わっていない packet: %s（" % second) for line in end["display"]), end["display"])
            # 台帳の取り込みの記録は p0001 の 1 回だけ（2 回目の知らせ・報告書の後の取り込みは数えていない）
            events = [row["data"] for row in flow.runlog_rows() if row.get("type") == "event" and row["data"].get("name") == "ledger_ingest"]
            self.assertEqual([(event.get("packet_id"), event.get("status")) for event in events], [(first, "ok")], json.dumps(events, ensure_ascii=False)[:500])
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
