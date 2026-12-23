"""B31（session end）の、取り込みの終わっていない packet の表示（H-1。LD-131 の補いの (d)）の L1。

発行済み（作業の状態 work.json）で実行記録に取り込みの終わり（ok か blocked）が無い packet を、display の 1 行（packet と担当。
その範囲は「異常なし」ではない）と data.not_ingested に出す。packet を発行していない実行・取り込みの済んだ実行は今の表示のまま。
作業の状態か実行記録を読めないときも B31 は止めず（終了コード 0）、確かめられない旨を出す。診断区間を始めたセッションの最後の 1 行
（SEALED_SESSION_MESSAGE）は最後のまま。材料は tests/inventory_support.py の TempHome（B15・B16 を実際に通す）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import inventory_support as support  # noqa: E402
import test_inventory_ingest_wait as wait  # noqa: E402
from core import safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402
from inventory import work  # noqa: E402

RUN = support.RUN_ID


class SessionEndPending(unittest.TestCase):
    def setUp(self):
        self.home = support.TempHome()
        self.addCleanup(self.home.close)
        wait.start(self.home, 2)

    def storage_line(self):
        return "診断の記録の保存先: " + self.home._target_dir_now()

    def end(self):
        before = wait.read_bytes(self.home.tmp_path(work.WORK_FILE)) if os.path.isfile(self.home.tmp_path(work.WORK_FILE)) else None
        env = dispatch.session_end(self.home.deps, RUN)
        self.assertEqual((env["exit"], env["ok"]), (0, True))
        if before is not None:
            self.assertEqual(wait.read_bytes(self.home.tmp_path(work.WORK_FILE)), before)  # python の段は作業の状態を変えない
        self.assertEqual(window.load_state(self.home.deps, RUN)["steps"][-1]["cmd"], "session end")
        return env

    def test_lists_pending_packet(self):
        wait.run_steps(self, self.home, [["next", "p0001"]])
        env = self.end()
        self.assertEqual(env["display"][0], self.storage_line())
        self.assertEqual(len(env["display"]), 2, env["display"])
        self.assertTrue(env["display"][1].startswith("取り込みの終わっていない packet: p0001（static-reviewer）。"), env["display"])
        self.assertIn("「異常なし」ではありません", env["display"][1])
        self.assertEqual(env["data"]["not_ingested"], ["p0001"])

    def test_retry_waiting_packet_is_listed(self):
        wait.run_steps(self, self.home, [["next", "p0001"], ["ingest", "p0001", "ok", 1], ["next", "p0002"], ["ingest", "p0002", "invalid", 1]])
        env = self.end()
        self.assertEqual(env["data"]["not_ingested"], ["p0002"])

    def test_ingested_run_is_unchanged(self):
        wait.run_steps(self, self.home, [["next", "p0001"], ["ingest", "p0001", "ok", 1], ["next", "p0002"], ["ingest", "p0002", "ok", 1]])
        env = self.end()
        self.assertEqual(env["display"], [self.storage_line()])
        self.assertNotIn("not_ingested", env["data"])

    def test_no_packet_is_unchanged(self):
        env = self.end()
        self.assertEqual(env["display"], [self.storage_line()])
        self.assertNotIn("not_ingested", env["data"])

    def test_unreadable_runlog_does_not_stop(self):
        wait.run_steps(self, self.home, [["next", "p0001"], ["ingest", "p0001", "ok", 1], ["next", "p0002"]])
        path = os.path.join(self.home._target_dir_now(), "runs", RUN, "runlog.jsonl")
        with open(path, "ab") as handle:
            handle.write(b'{"seq": 999}\n')
        env = self.end()
        self.assertIn("実行記録を検査できない", env["display"][1])
        self.assertEqual(env["data"]["not_ingested"], ["p0001", "p0002"])

    def test_unexpected_failure_does_not_stop(self):
        wait.run_steps(self, self.home, [["next", "p0001"]])
        with mock.patch.object(work, "end_lines", side_effect=ValueError("x")):
            env = self.end()
        self.assertEqual(env["display"][1], dispatch.NOT_INGESTED_UNCHECKED)

    def test_sealed_line_stays_last(self):
        wait.run_steps(self, self.home, [["next", "p0001"]])
        with mock.patch.object(dispatch, "sealed_by_run", return_value=True):
            env = self.end()
        self.assertEqual(env["display"][-1], dispatch.SEALED_SESSION_MESSAGE)
        self.assertTrue(env["display"][-2].startswith("取り込みの終わっていない packet: p0001"), env["display"])

    def test_through_dispatch(self):
        wait.run_steps(self, self.home, [["next", "p0001"]])
        out = io.StringIO()
        code = dispatch.main(["session", "end", "--run", RUN], deps=self.home.deps, out=out)
        envelope = json.loads(out.getvalue())
        self.assertEqual((code, envelope["cmd"], envelope["data"]["not_ingested"]), (0, "session end", ["p0001"]))
        self.assertTrue(any(line.startswith("取り込みの終わっていない packet: p0001") for line in envelope["display"]))
        self.assertTrue(safe_io.is_dir_nofollow(os.path.dirname(self.home.tmp_path(work.WORK_FILE))))


if __name__ == "__main__":
    unittest.main()
