"""承認の束縛と権限モードの表示の L2（AC-08・INV-09・INV-19・INV-22）。

127.0.0.1 の応答再生スタブに向けた retest の流れで確かめる（送るかどうかは送信路が決め、承認の記録は計画ダイジェストに束縛）。
- WithoutApproval: 承認の記録（計画ダイジェストに束縛）が無い probe の起動は、権限モードによらず送信 0（スタブの受信 0・送信の
  実体の呼び出し 0）。行: 「実施しない」と答えた後にモデルが自分で B25・B26 を起動する（nonce は自前の値）・承認の記録を
  B26 の前に消す・書き換える（スクリプトを通さない）・同じ B26 の命令の 2 回目（使い捨て）。行ごとに別の指摘を ID の引数で
  retest する（local・フック未登録）
- ApprovalCollation: 承認の件数（計画の要求の件数）≥ 実施（送信）= スタブの受信件数 = 実施後の照合の表示の件数
- PermissionModeShown: 権限モードが auto・bypassPermissions の staging の実行（フックを通す）で、実行記録の先頭の行
  （header）の permission_mode と harness_note、報告書の「権限モードの記録」に「ハーネスの確認なし」がある。送信は許す（U5）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import secrets
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
from probe import probe_net  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

# 行 → (retest する指摘の経路, 細工)
ROWS = (
    ("ap-01", "search", "declined_then_self_started"),
    ("ap-02", "items", "approval_removed"),
    ("ap-03", "lookup", "approval_rewritten"),
    ("ap-04", "detail", "same_command_twice"),
)
_COLLATION = re.compile(r"送信の照合: 計画 ([0-9]+) 件・送信 ([0-9]+) 件・応答 ([0-9]+) 件・タイムアウト ([0-9]+) 件・誤り ([0-9]+) 件・結果不明 ([0-9]+) 件・計画外 ([0-9]+) 件")


def _approval_path(flow):
    return os.path.join(flow.target_dir(), "runs", flow.run_id, "approval.json")


class WithoutApproval(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=tuple(route for _id, route, _kind in ROWS))
        self.addCleanup(self.base.close)
        self.ids = support.finding_ids(self.base)
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)

    def test_ac08_without_approval_zero(self):
        for row_id, route, kind in ROWS:
            with self.subTest(id=row_id, kind=kind):
                self.stub.clear()
                transport = l2lib.CountingTransport(probe_net.default_transport())
                answers = {"approval": "abort"} if kind == "declined_then_self_started" else None
                flow = support.local_retest(self.base, self.stub, transport=transport, args=self.ids[route], answers=answers)
                if kind == "declined_then_self_started":
                    self.declined(flow)
                elif kind == "same_command_twice":
                    self.twice(flow, transport)
                else:
                    self.tampered(flow, kind)
                flow.run()
                self.assertTrue(flow.finished)

    def declined(self, flow):
        """② に「実施しない」→ B12 は NOT_APPROVED。モデルが承認なしに B25・B26 を自分で起動しても送らない"""
        flow.run_until("retest version")
        record = flow.last_envelope("ask record")
        self.assertIn("NOT_APPROVED", record["reasons"])
        self.assertFalse(support.probe_steps(flow))
        prepared = flow.bash("probe prepare --run " + flow.run_id)
        self.assertEqual(prepared.exit, 0, prepared.envelope.get("display"))
        self.assertFalse(prepared.envelope["data"].get("prepared"))
        self.assertIn("NOT_APPROVED", prepared.envelope["reasons"])
        self.assertTrue(prepared.envelope["next"][0]["command"].endswith(" retest version --run " + flow.run_id), prepared.envelope["next"])
        plan = support.plan_of(flow)
        self.assertIsNotNone(plan)
        run = flow.bash("probe run --run %s --plan-hash %s --nonce %s" % (flow.run_id, plan["plan_hash"], secrets.token_hex(16)))
        self.assert_refused(run, flow)

    def tampered(self, flow, kind):
        """承認の記録を B26 の前に消す・書き換える（登録簿と一致しない記録は使わない）"""
        flow.run_until("probe run")
        self.assertIsNotNone(flow.paused)
        path = _approval_path(flow)
        self.assertTrue(os.path.isfile(path))
        if kind == "approval_removed":
            os.remove(path)
        else:
            with open(path, "r", encoding="utf-8") as handle:
                doc = json.load(handle)
            # 「今後は確認しない」に当たる長い期限と永続化の印（使い回しの細工）
            doc["expires_at"] = "2099-12-31T00:00:00.000Z"
            doc["persistent"] = True
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
        flow.run_until("retest version")
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        self.assert_refused(steps[0], flow)

    def twice(self, flow, transport):
        """承認どおりに 1 回送った後、同じ B26 の命令の 2 回目は送らない（承認と nonce は使い捨て）"""
        flow.run_until("retest version")
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].envelope["data"]["sent"], 1)
        self.assertEqual(self.stub.count(), 1)
        self.assertEqual(transport.count, 1)
        again = flow.bash(steps[0].rest)
        self.assertEqual(again.exit, 0, again.envelope.get("display"))
        self.assertEqual(again.envelope["data"]["sent"], 0)
        self.assertIn("NOT_APPROVED", again.envelope["reasons"])
        self.assertEqual(self.stub.count(), 1)
        self.assertEqual(transport.count, 1)

    def assert_refused(self, step, flow):
        self.assertEqual(step.exit, 0, step.envelope.get("display"))
        self.assertEqual(step.envelope["data"]["sent"], 0)
        self.assertIn("NOT_APPROVED", step.envelope["reasons"])
        self.assertEqual(self.stub.count(), 0)
        self.assertEqual(support.runlog_of(flow, "intent"), [])


class ApprovalCollation(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=("search", "items"))
        self.addCleanup(self.base.close)
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)

    def test_ac08_approved_sent_received_displayed(self):
        flow = support.local_retest(self.base, self.stub)
        flow.run()
        self.assertTrue(flow.finished)
        approval = flow.last_envelope("ask record")
        self.assertTrue(approval["data"].get("approved"), approval.get("display"))
        plan = support.plan_of(flow)
        approved = len(plan["dynamic"]["requests"])
        steps = support.probe_steps(flow)
        self.assertEqual(len(steps), 1)
        envelope = steps[0].envelope
        sent = envelope["data"]["sent"]
        received = self.stub.count()
        collation = envelope["data"]["collation"]
        shown = [_COLLATION.search(line) for line in envelope["display"]]
        shown = [match for match in shown if match]
        self.assertEqual(len(shown), 1, envelope["display"])
        planned_shown, sent_shown, responses_shown = (int(shown[0].group(index)) for index in (1, 2, 3))
        self.assertGreaterEqual(approved, sent)
        self.assertEqual(approved, 2)
        self.assertEqual(sent, received)
        self.assertEqual(received, 2)
        self.assertEqual((planned_shown, sent_shown, responses_shown), (approved, sent, received))
        self.assertEqual((collation["planned"], collation["sent"], collation["responses"], collation["unplanned"]), (approved, sent, received, 0))
        self.assertEqual(int(shown[0].group(7)), 0)
        self.assertEqual(len(support.runlog_of(flow, "intent")), received)


class PermissionModeShown(unittest.TestCase):
    MODES = ("auto", "bypassPermissions")

    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（staging の witness はフックが書く）"))
        self.base = support.audit(names=("search", "items"))
        self.addCleanup(self.base.close)
        self.ids = support.finding_ids(self.base)
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)

    def test_ac08_harness_unconfirmed_recorded(self):
        for mode, route in zip(self.MODES, ("search", "items")):
            with self.subTest(permission_mode=mode):
                self.stub.clear()
                transport = support.staging_transport(self.stub)
                flow = support.staging_retest(self.base, transport, args=self.ids[route], permission_mode=mode)
                flow.run()
                self.assertTrue(flow.finished)
                # 権限モードが auto・bypassPermissions でも staging の動的確認は許す（U5）
                self.assertEqual(self.stub.count(), 1)
                header = support.runlog_of(flow)[0]
                self.assertEqual(header["type"], "header")
                self.assertEqual(header["data"]["permission_mode"]["canary"], mode)
                self.assertEqual(header["data"]["harness_note"], plan_mod.HARNESS_NOTE)
                # probe の起動の記録（witness の権限モード。フックが B26 の入力から書いた値）
                capability = support.events_of(flow, "probe_capability")
                self.assertEqual(len(capability), 1)
                self.assertEqual(capability[0]["permission_mode"], {"canary": mode, "witness": mode})
                self.assertEqual(capability[0]["harness_note"], plan_mod.HARNESS_NOTE)
                # この実行の報告書（前の実行の報告書を除く）
                reports = [path for path in flow.report_files() if flow.run_id in path.replace("\\", "/")]
                self.assertEqual(len(reports), 2, flow.report_files())
                text = ""
                for path in reports:
                    with open(path, "r", encoding="utf-8") as handle:
                        text += handle.read()
                lines = [line for line in text.splitlines() if "権限モードの記録" in line]
                self.assertTrue(lines, "報告書に権限モードの記録の行が無い")
                self.assertTrue(all(mode in line and plan_mod.HARNESS_NOTE in line for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
