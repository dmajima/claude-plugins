# L2: 背景で動くサブエージェントの形をまねた packet の取り込みの順（H-1。LD-131 の補いの (a)〜(d) と、補い 2 の L-b）
# - 対話のセッションでは、発行（B16）→ 結果の Write → ledger ingest（B20）→ 次の発行の順を、モデルの待ち方だけが保つ。流れ
#   （l2lib.Flow）を ledger ingest の前で止め、モデルが待たずに先へ進んだ形（取り込みの前の B16・B17、同じ packet の 2 回目の知らせの
#   取り込み、取り込みの前の B28）を、実際の dispatch の経路で起こす
# - 期待: 取り込みの前の B16・B17 は次を発行せず（作業の状態を変えない）、その packet の Write と ledger ingest を next に出し直す。
#   取り込み済みの packet の 2 回目の知らせは B20 が受けず、終了コード 0 で今の待ちに戻す（L-b。台帳と実行記録を変えない）。
#   取り込みの前の B28 は、その packet の範囲を未判定として報告書に出し（「異常なし」にしない）、報告書の後の取り込みは受けない
#   （使い方の誤り）。B31 は取り込みの終わっていない packet を display と data に出す
# - L-b の並び（LateNotice）: 起動の知らせを inbox に書く → 不正 → 再発行（B17）→ 前の試行の遅れた知らせ。前の試行の inbox に
#   書いた知らせは B20 が受けず（終了コード 0）、今の待ちに戻って正しい結果を取り込む。今の試行の結果を取り込んだ後に同じ inbox に
#   書いた知らせも受けず（終了コード 0）、B16 へ進む。どちらも実行全体を終わらせず、報告書まで進む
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
            # (b) 同じ task-id の 2 回目の知らせを、取り込み済みの packet の inbox に書いて取り込む形: 受けない（何も変えない）。
            # L-b: 終了コード 0 で、今の待ち（p0002 の Write と ledger ingest）に戻す
            ledger_before = flow.ledger_rows()
            runlog_before = flow.runlog_rows()
            work_before = read(work_path)
            self.assertEqual(flow.write(flow.inbox(first_inbox), FORGED).exit, 0)
            step = flow.bash("ledger ingest --run %s --inbox %s" % (flow.run_id, first_inbox))
            env = step.envelope
            self.assertEqual((step.exit, env["data"]["status"], env["data"]["refused"], env["data"]["waiting"]), (0, "refused", "ingested", [second]))
            self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
            self.assertEqual(env["next"][0]["path"], safe_io.to_slash(flow.inbox("out-%s.txt" % second)))
            self.assertTrue(env["next"][1]["command"].endswith(" ledger ingest --run %s --inbox out-%s.txt" % (flow.run_id, second)))
            self.assertIn("今待っている packet %s（inbox: out-%s.txt）に戻ります" % (second, second), env["display"][1])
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


# 背景で起動したサブエージェントの起動の知らせ（最終の応答でない文。vchecks/H の h1b-bg の形の合成）
LAUNCH = ("Async agent launched successfully.\nagentId: a0f1e2d3c4b5a6978 (internal ID - do not mention to user.)\n"
          "The agent is working in the background. You will be notified automatically when it completes.\n"
          "output_file: C:/Users/u/AppData/Local/Temp/claude/x/tasks/a0f1e2d3c4b5a6978.output")


class LateNotice(unittest.TestCase):
    """L-b（LD-131 の補い 2）: 起動の知らせを inbox に書く → 不正 → 再発行（B17）→ 前の試行の遅れた知らせ"""

    def start(self):
        """p0001 の 1 回目は、モデルが起動の知らせを inbox に書いた形（不正）。1 回目のエージェントは背景で動き続け、その最終の応答
        （late）は後から届く。再発行の取り込みの前で止めた流れと late を返す"""
        late = {}

        def agent(flow, packet, doc):
            final = l2lib.clean_agent(flow, packet, doc)
            if doc.get("packet_id") == "p0001" and doc.get("attempt") == 1:
                late["text"] = final
                return LAUNCH
            return final

        flow = l2lib.Flow(mode="audit", hook=None, agent=agent, stop_at=["ledger ingest"])
        self.addCleanup(flow.close)
        flow.build_target("before", extra=dict(EXTRA))
        flow.run()
        self.assertIsNotNone(flow.paused, "1 回目の ledger ingest の前で止まっていません")
        flow.run()
        self.assertIsNotNone(flow.paused, "再発行の ledger ingest の前で止まっていません")
        ingests = [env["data"].get("status") for env in flow.envelopes("ledger ingest") if env["data"].get("packet_id") == "p0001"]
        self.assertEqual(ingests, ["invalid"])
        retry = flow.last_envelope("work retry")["data"]["packet"]
        self.assertEqual((retry["id"], retry["attempt"], retry["out_inbox"]), ("p0001", 2, "out-p0001-retry.txt"))
        self.assertIn("text", late)
        return flow, late["text"]

    def refused(self, flow, inbox, text, code, waiting):
        """遅れた知らせを inbox に書いて取り込む: 終了コード 0・refused。作業の状態・台帳・実行記録を変えない"""
        records = (flow.ledger_rows(), flow.runlog_rows(), read(flow.tmp("work.json")))
        self.assertEqual(flow.write(flow.inbox(inbox), text).exit, 0)
        step = flow.bash("ledger ingest --run %s --inbox %s" % (flow.run_id, inbox))
        env = step.envelope
        self.assertEqual((step.exit, env["ok"], env["data"]["status"], env["data"]["refused"]), (0, True, "refused", code), env["display"])
        self.assertEqual((flow.ledger_rows(), flow.runlog_rows(), read(flow.tmp("work.json"))), records)
        if waiting:
            self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
            self.assertEqual(env["next"][0]["path"], safe_io.to_slash(flow.inbox(waiting)))
            self.assertTrue(env["next"][1]["command"].endswith(" ledger ingest --run %s --inbox %s" % (flow.run_id, waiting)))
        else:
            self.assertEqual([item["tool"] for item in env["next"]], ["Bash"])
            self.assertTrue(env["next"][0]["command"].endswith(" work next --run " + flow.run_id))
        return env

    def finish(self, flow):
        """流れを最後まで回し、報告書まで進んだこと（実行全体を終わらせていない）と p0001 の取り込みの記録を確かめる"""
        flow.stop_at = None
        flow.run()
        self.assertTrue(flow.finished)
        self.assertIsNone(flow.aborted)
        self.assertEqual(flow.last_envelope("report render")["exit"], 0)
        self.assertEqual(flow.last_envelope("report render")["data"]["not_ingested"], [])
        self.assertEqual(len(flow.report_files()), 2)
        end = flow.last_envelope("session end")
        self.assertEqual(end["exit"], 0, end["display"])
        self.assertNotIn("not_ingested", end["data"])
        events = [row["data"] for row in flow.runlog_rows() if row.get("type") == "event" and row["data"].get("name") == "ledger_ingest"]
        self.assertEqual([event.get("status") for event in events if event.get("packet_id") == "p0001"], ["invalid", "ok"])

    def test_ld131_lb_late_notice_to_previous_inbox(self):
        # 前の試行の遅れた知らせを、前の試行の inbox に書いて取り込む: 受けず（今の試行でない inbox）、今の待ち（再発行の inbox の
        # Write と ledger ingest）に戻る。流れが書いた正しい結果（再発行の最終の応答）を取り込んで進む
        flow, late = self.start()
        self.refused(flow, "out-p0001.txt", late, "not_current_attempt", "out-p0001-retry.txt")
        self.finish(flow)

    def test_ld131_lb_late_notice_after_ingest(self):
        # 再発行の結果を取り込んだ後に、前の試行の遅れた知らせを同じ（今の試行の）inbox に書いて取り込む: 受けず（取り込み済み）、
        # 待っている packet が無いので B16 へ進む
        flow, late = self.start()
        flow.stop_at = ["work next"]
        flow.run()
        self.assertIsNotNone(flow.paused, "再発行の取り込みの後の work next の前で止まっていません")
        self.assertEqual(flow.last_envelope("ledger ingest")["data"]["status"], "ok")
        self.refused(flow, "out-p0001-retry.txt", late, "ingested", None)
        self.finish(flow)


if __name__ == "__main__":
    unittest.main()
