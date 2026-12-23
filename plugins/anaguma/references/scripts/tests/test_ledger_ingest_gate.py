"""B20（ledger ingest）の受け方（H-1。LD-131 の補いの (b) と、補い 2 の L-b）の L1。

今待っている packet（作業の状態 tmp/work.json で発行済み・実行記録に取り込みの終わり〔ok か blocked〕が無い）の、今の試行の inbox
（out-<P>.txt。B17 の再発行は out-<P>-retry.txt）だけを 1 回だけ受ける。受けない inbox は、作業の状態・台帳・実行記録（不正の
記録を含む）・検証キュー・packet のファイルを 1 バイトも変えない:
- 無害な重複と遅れた知らせ（取り込み済み〔同じ packet の 2 回目の知らせ〕・今の試行でない inbox・不正と記録した試行の 2 回目）は、
  終了コード 0・data.status refused で、next に今の待ち（待っている packet の Write と ledger ingest）か B16 を出す（L-b。実行全体を
  終わらせない）
- 未発行・名前の形の外・報告書（report_rendered）の後・上限で「未完了」にした packet は、使い方の誤り（終了コード 2。IngestRefused。
  理由コードは足さない）で止める
判定の表は test_inventory_ingest_wait.py の GateTable（tables/ld131_ingest_gate.json）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import test_ledger_ingest as tli  # noqa: E402
from core import BBError, paths, safe_io, window  # noqa: E402
from ledger import ledger  # noqa: E402
from runlog import run_log  # noqa: E402

PACKET = tli.PACKET


class GateBase(tli.IngestBase):
    def snapshot(self):
        """作業の状態・台帳・実行記録・検証キュー・packet のファイルのバイト列（無いものは None）"""
        files = {
            "work": self.env.work_path(),
            "ledger": self.env.ledger_path(),
            "runlog": self.env.runlog_path(),
            "queue": os.path.join(paths.tmp_dir(self.env.deps, self.env.run_id), "verify-queue.json"),
        }
        packets = paths.packets_dir(self.env.deps, self.env.run_id)
        for name in sorted(os.listdir(packets)):
            files["packet:" + name] = os.path.join(packets, name)
        out = {}
        for key, path in files.items():
            out[key] = None
            if os.path.isfile(path):
                with open(path, "rb") as handle:
                    out[key] = handle.read()
        return out

    def call(self, name):
        return support.call_main(ledger.main, ["ledger", "ingest", "--run", self.env.run_id, "--inbox", name], self.env.deps)

    def refused(self, name, code, packet_id="p0001"):
        """受けない inbox（使い方の誤り）: IngestRefused（終了コード 2）で、どの記録も変えない"""
        before = self.snapshot()
        with self.assertRaises(ledger.IngestRefused) as caught:
            self.call(name)
        error = caught.exception
        self.assertEqual(error.exit_code, 2)
        self.assertNotIn(code, ledger.SOFT_REFUSALS)
        self.assertEqual((error.data["status"], error.data["refused"], error.data["packet_id"]), ("refused", code, packet_id))
        self.assertTrue(error.message.startswith("bb.sh の使い方の誤りです（ledger ingest は"), error.message)
        self.assertIn(name, error.message)
        self.assertEqual(self.snapshot(), before)
        return error

    def soft(self, name, code, waiting=None, packet_id="p0001"):
        """受けない inbox（無害な重複・遅れた知らせ。L-b）: 終了コード 0・data.status refused で、どの記録も変えない。next は
        waiting（今の試行の結果を待つ packet と inbox の組）があればその Write と ledger ingest、無ければ B16"""
        before = self.snapshot()
        code_, envelope = self.call(name)
        self.assertEqual((code_, envelope["exit"], envelope["ok"]), (0, 0, True), envelope)
        self.assertIn(code, ledger.SOFT_REFUSALS)
        data = envelope["data"]
        self.assertEqual((data["status"], data["refused"], data["packet_id"]), ("refused", code, packet_id))
        self.assertEqual(data["waiting"], [waiting[0]] if waiting else [])
        self.assertTrue(envelope["display"][0].startswith("この知らせは取り込みません: %s は" % name), envelope["display"])
        self.assertIn("作業の状態・台帳・実行記録は変えていません", envelope["display"][0])
        if waiting:
            pid, inbox = waiting
            self.assertEqual([item["tool"] for item in envelope["next"]], ["Write", "Bash"])
            self.assertEqual(envelope["next"][0]["path"], safe_io.to_slash(os.path.join(paths.inbox_dir(self.env.deps, self.env.run_id), inbox)))
            self.assertTrue(envelope["next"][1]["command"].endswith('" ledger ingest --run %s --inbox %s' % (self.env.run_id, inbox)))
            self.assertIn("今待っている packet %s（inbox: %s）に戻ります" % (pid, inbox), envelope["display"][1])
        else:
            self.assertEqual([item["tool"] for item in envelope["next"]], ["Bash"])
            self.assertTrue(envelope["next"][0]["command"].endswith('" work next --run ' + self.env.run_id))
        self.assertEqual((envelope["stop"], envelope["reasons"]), (None, []))
        self.assertEqual(self.snapshot(), before)
        return envelope

    def finding_doc(self, packet_id="p0001"):
        return support.output_doc(packet_id, [self.sql_item()], [{"viewpoint_id": "VP-ASW-01", "paths": ["src/db.py"], "result": "finding"}])

    def clean_doc(self, packet_id="p0001"):
        return support.output_doc(packet_id, [], [{"viewpoint_id": "VP-ASW-01", "paths": ["src/db.py"], "result": "clean"},
                                                  {"viewpoint_id": "VP-INC-CF-06", "paths": ["src/db.py"], "result": "clean"}])


class Refusals(GateBase):
    def test_second_notification_after_ok(self):
        # 同じ task-id の 2 回目の知らせ（偽の clean に書き換えた形）を同じ inbox に書いて取り込む（L-b: 終了コード 0 で、待ちが
        # 無いので B16 へ）
        first = self.ingest(self.finding_doc())
        self.assertEqual(first["data"]["status"], "ok")
        findings = dict(self.view()["findings"])
        self.assertEqual(len(findings), 1)
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        envelope = self.soft("out-p0001.txt", "ingested")
        self.assertIn("取り込み済みの packet", envelope["display"][0])
        self.assertEqual(self.view()["findings"], findings)
        self.assertEqual([event["status"] for event in self.events()], ["ok"])

    def test_not_issued(self):
        self.env.write_packet("p0002", dict(PACKET, packet_id="p0002"), issue=False)
        self.env.write_inbox("out-p0002.txt", support.agent_response(self.clean_doc("p0002")))
        self.refused("out-p0002.txt", "not_issued", "p0002")
        # 作業の状態はあるが、計画のままの packet
        self.env.write_packet("p0001", PACKET)
        self.env.issue("p0002", attempt=0, area="static", agent="static-reviewer", status="planned")
        self.refused("out-p0002.txt", "not_issued", "p0002")
        self.assertEqual(self.events(), [])

    def test_no_work_state(self):
        # packet を発行していない（作業の状態が無い）実行の inbox
        self.env.write_packet("p0001", PACKET, issue=False)
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        self.assertFalse(os.path.exists(self.env.work_path()))
        self.refused("out-p0001.txt", "not_issued")

    def test_not_current_attempt(self):
        # 今の試行でない inbox（L-b: 終了コード 0 で、今の試行の Write と ledger ingest に戻す）
        self.env.write_packet("p0001", PACKET)
        self.env.write_inbox("out-p0001-retry.txt", support.agent_response(self.clean_doc()))
        self.soft("out-p0001-retry.txt", "not_current_attempt", ("p0001", "out-p0001.txt"))
        # 1 回目の不正 → 再発行（attempt 2）の後に、前の試行の遅れた知らせを 1 回目の inbox に書いた形
        first = self.ingest(None, raw="json ブロックが無い応答")
        self.assertEqual(first["data"]["status"], "invalid")
        self.env.write_packet("p0001", dict(PACKET, attempt=2))
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        envelope = self.soft("out-p0001.txt", "not_current_attempt", ("p0001", "out-p0001-retry.txt"))
        self.assertIn("前の試行の遅れた知らせは取り込みません", envelope["display"][0])
        # 今の試行の inbox は受ける（対照）
        self.env.write_inbox("out-p0001-retry.txt", support.agent_response(self.clean_doc()))
        code, envelope = self.call("out-p0001-retry.txt")
        self.assertEqual((code, envelope["data"]["status"]), (0, "ok"))

    def test_same_attempt_twice_after_invalid(self):
        # 1 回目の不正の後に、再発行（B17）を通さず同じ試行の inbox をもう一度取り込む形（前は 2 回目の不正として blocked にした）。
        # L-b: 終了コード 0 で、結果を待つ packet が無いので B16 へ（B16 が B17 を出す）
        first = self.ingest(None, raw="json ブロックが無い応答")
        self.assertEqual(first["data"]["status"], "invalid")
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        envelope = self.soft("out-p0001.txt", "attempt_ingested")
        self.assertIn("再発行", envelope["display"][0])
        self.assertEqual([event["status"] for event in self.events()], ["invalid"])

    def test_soft_codes(self):
        # 終了コード 0 にするのは、無害な重複と遅れた知らせの 3 つだけ（ほかは使い方の誤り）
        self.assertEqual(sorted(ledger.SOFT_REFUSALS), ["attempt_ingested", "ingested", "not_current_attempt"])

    def test_after_report(self):
        self.env.write_packet("p0001", PACKET)
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        run_log.append_event(self.env.deps, self.env.ctx(), "report_rendered", {"ledger_seq": 0})
        error = self.refused("out-p0001.txt", "after_report", None)
        self.assertIn("報告書を作った後", error.message)
        self.assertEqual(error.data["waiting"], [])

    def test_incomplete_packet(self):
        self.env.write_packet("p0001", PACKET)
        self.env.issue("p0001", status="incomplete")
        self.env.write_inbox("out-p0001.txt", support.agent_response(self.clean_doc()))
        self.refused("out-p0001.txt", "not_awaited")

    def test_other_inbox_names(self):
        self.env.write_packet("p0001", PACKET)
        for name in ("args.txt", "out-p0001.json"):
            with self.subTest(name=name):
                self.env.write_inbox(name, support.agent_response(self.clean_doc()))
                self.refused(name, "not_inbox", None)
        # 取り込みの記録に packet の ID の無い名前で、出力の packet_id から取り込む形（前は受けていた）も受けない
        self.env.write_inbox("result.txt", support.agent_response(self.clean_doc()))
        self.refused("result.txt", "not_inbox", None)


class Accepts(GateBase):
    def test_current_attempt_once(self):
        envelope = self.ingest(self.finding_doc())
        self.assertEqual(envelope["data"]["status"], "ok")
        self.assertEqual(len(self.events()), 1)

    def test_output_for_another_packet_is_invalid(self):
        # inbox は今待っている p0001 の今の試行だが、出力の packet_id が違う: 受けたうえで不正（packet_mismatch）として扱う
        envelope = self.ingest(self.clean_doc("p0002"))
        self.assertEqual((envelope["data"]["status"], envelope["data"]["reason"]), ("invalid", "packet_mismatch"))


class ThroughDispatch(GateBase):
    def dispatch(self, name):
        """bb.sh の後の python の段（entry/dispatch.py）からの B20（封筒は、段が出す標準出力か、dispatch の誤りの封筒）"""
        from entry import dispatch

        return support.call_main(lambda argv, deps: dispatch.main(argv, deps=deps),
                                 ["ledger", "ingest", "--run", self.env.run_id, "--inbox", name], self.env.deps)

    def test_refused_envelope(self):
        # 使い方の誤り（名前の形の外）: 終了コード 2・next は空・steps に記録しない
        self.ingest(self.finding_doc())
        self.env.write_inbox("args.txt", support.agent_response(self.clean_doc()))
        before = self.snapshot()
        steps = list(window.load_state(self.env.deps, self.env.run_id)["steps"])
        code, envelope = self.dispatch("args.txt")
        self.assertEqual((code, envelope["exit"], envelope["ok"], envelope["cmd"]), (2, 2, False, "ledger ingest"))
        self.assertEqual((envelope["data"]["status"], envelope["data"]["refused"]), ("refused", "not_inbox"))
        self.assertEqual((envelope["stop"], envelope["reasons"], envelope["next"]), (None, [], []))
        self.assertTrue(envelope["display"][0].startswith("bb.sh の使い方の誤りです"), envelope["display"])
        self.assertEqual(self.snapshot(), before)
        # 終了コード 0 でない段は steps に記録しない（状態を変えない）
        self.assertEqual(window.load_state(self.env.deps, self.env.run_id)["steps"], steps)

    def test_soft_refused_envelope(self):
        # 無害な重複（取り込み済みの packet の 2 回目の知らせ。L-b）: 終了コード 0・next は B16。記録は変えない
        self.ingest(self.finding_doc())
        before = self.snapshot()
        code, envelope = self.dispatch("out-p0001.txt")
        self.assertEqual((code, envelope["exit"], envelope["ok"], envelope["cmd"]), (0, 0, True, "ledger ingest"))
        self.assertEqual((envelope["data"]["status"], envelope["data"]["refused"]), ("refused", "ingested"))
        self.assertEqual(len(envelope["next"]), 1)
        self.assertTrue(envelope["next"][0]["command"].endswith('" work next --run ' + self.env.run_id))
        self.assertTrue(envelope["display"][0].startswith("この知らせは取り込みません: out-p0001.txt は"), envelope["display"])
        self.assertEqual(self.snapshot(), before)


class UsageErrors(unittest.TestCase):
    def test_refused_is_usage_error(self):
        self.assertTrue(issubclass(ledger.IngestRefused, BBError))
        error = ledger.IngestRefused("x", {"status": "refused"})
        self.assertEqual((error.exit_code, error.data), (2, {"status": "refused"}))


if __name__ == "__main__":
    unittest.main()
