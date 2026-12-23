"""取り込みの終わっていない packet の扱い（H-1。LD-131 の補いの (a)(b)(d)）の L1: B16 `work next`・B17 `work retry`
（inventory/work.py）と、B20 の受け方の判定（ingest_gate）・取り込みの終わっていない packet（outstanding）・B31 の表示の行（end_lines）。

背景で動くサブエージェント（対話のセッション）では、発行（B16・B17）→ 結果の Write → ledger ingest（B20）→ 次の発行の順を、
モデルの待ち方だけが保つ。スクリプトの状態（作業の状態 work.json と、実行記録の ledger_ingest の出来事）で縛る:
- 表 tables/ld131_ingest_wait.json: 発行と取り込みの記録の並びの後の B16・B17 は、取り込みの終わり（ok か blocked）の無い packet が
  あれば次を発行せず、「発行を終えました」（data.done と B28 の next）も出さず、今の試行の Write と ledger ingest（不正と記録した後は
  B17）を next に出し直す。そのとき作業の状態（work.json）と予算を変えず、packet のファイルを作らない
- 表 tables/ld131_ingest_gate.json: ingest_gate と outstanding（純粋関数。B20 の通しは test_ledger_ingest_gate.py）
- end_lines（B31 の display）: 取り込みの終わっていない packet の一覧。作業の状態か実行記録を読めないときも止めずに出す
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

import inventory_support as support  # noqa: E402
import test_inventory_work as twork  # noqa: E402
from core import BBError, paths, safe_io, window  # noqa: E402
from inventory import work  # noqa: E402

RUN = support.RUN_ID
WAIT_TABLE = "ld131_ingest_wait.json"
GATE_TABLE = "ld131_ingest_gate.json"
LIMITS = {"packet_files": 1}


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def packet_files(home):
    return sorted(os.listdir(paths.packets_dir(home.deps, RUN)))


def start(home, count):
    """静的の段の Python のファイルを count 件（1 ファイル 1 packet）置き、在庫と計画を作る"""
    twork.prepare(home, dict(("src/f%02d.py" % i, "x = %d\n" % i) for i in range(count)), areas=("static",))


def run_steps(test, home, steps):
    """表の steps を順に行う（B16・B17 は取り込みの写しなしで呼ぶ。ingest は B20 の取り込みの記録の写し）"""
    for step in steps:
        if step[0] == "next":
            code, env = twork.next_cmd(home, LIMITS, settle=False)
            test.assertEqual((code, (env["data"]["packet"] or {}).get("id")), (0, step[1]), step)
        elif step[0] == "retry":
            code, env = twork.retry_cmd(home, step[1], LIMITS, settle=False)
            test.assertEqual((code, (env["data"]["packet"] or {}).get("id"), (env["data"]["packet"] or {}).get("attempt")),
                             (0, step[1], 2), step)
        else:
            support.record_ingest(home, step[1], step[2], step[3])


class WaitTable(unittest.TestCase):
    """H-1 の (a): 取り込みの終わっていない packet があるときの B16・B17"""

    def test_ld131_wait_rows(self):
        table = support.load_table(WAIT_TABLE)
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                home = support.TempHome()
                try:
                    start(home, row["files"])
                    run_steps(self, home, row["steps"])
                    self._call(home, row["call"], row["expect"])
                finally:
                    home.close()

    def _call(self, home, call, expect):
        work_path = home.tmp_path(work.WORK_FILE)
        before = read_bytes(work_path)
        budgets = window.load_state(home.deps, RUN)["budgets"]
        files = packet_files(home)
        if expect.get("usage_error"):
            with self.assertRaises(BBError) as caught:
                work.main(["work", "retry", "--run", RUN, "--packet", call[1]], home.deps, limits=LIMITS)
            self.assertEqual(caught.exception.exit_code, 2)
            self.assertIn("再発行を待っていない packet", caught.exception.message)
            self.assertEqual(read_bytes(work_path), before)
            self.assertEqual(packet_files(home), files)
            return
        if call[0] == "next":
            code, env = twork.next_cmd(home, LIMITS, settle=False)
        else:
            code, env = twork.retry_cmd(home, call[1], LIMITS, settle=False)
        self.assertEqual((code, env["exit"], env["ok"]), (0, 0, True))
        data = env["data"]
        if expect.get("issued"):
            self.assertEqual((data["packet"]["id"], data["packet"]["attempt"]), (expect["issued"], expect["attempt"]))
            self.assertEqual([item["tool"] for item in env["next"]], ["Agent", "Write", "Bash"])
            return
        if expect.get("done"):
            self.assertTrue(data["done"])
            self.assertTrue(env["next"][0]["command"].endswith('" report render --run ' + RUN))
            self.assertTrue(env["display"][0].startswith("packet の発行を終えました"))
            return
        # 次を発行しない・「発行を終えました」も B28 も出さない・状態を変えない
        self.assertIsNone(data["packet"])
        self.assertIs(data["done"], False)
        self.assertEqual(data["need"], expect["need"])
        self.assertEqual((data["waiting"]["id"], data["waiting"]["attempt"], data["waiting"]["out_inbox"]),
                         (expect["waiting"], expect["attempt"], expect["inbox"]))
        self.assertEqual(data["pending"], expect["pending"])
        self.assertFalse(any("発行を終えました" in line for line in env["display"]), env["display"])
        self.assertIn(expect["waiting"], env["display"][0])
        self.assertTrue(env["display"][0].endswith("次の packet は発行しません"), env["display"])
        commands = [item.get("command", "") for item in env["next"]]
        self.assertFalse(any("report render" in command for command in commands))
        if expect["need"] == "ingest":
            self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
            inbox = safe_io.to_slash(paths.inbox_dir(home.deps, RUN))
            self.assertEqual(env["next"][0]["path"], inbox + "/" + expect["inbox"])
            self.assertTrue(commands[1].endswith('" ledger ingest --run %s --inbox %s' % (RUN, expect["inbox"])), commands)
            self.assertIn("完了の知らせを待ち", env["display"][1])
            self.assertIn(expect["inbox"], env["display"][1])
        else:
            self.assertEqual([item["tool"] for item in env["next"]], ["Bash"])
            self.assertTrue(commands[0].endswith('" work retry --run %s --packet %s' % (RUN, expect["waiting"])), commands)
        self.assertEqual(read_bytes(work_path), before)
        self.assertEqual(window.load_state(home.deps, RUN)["budgets"], budgets)
        self.assertEqual(packet_files(home), files)


def work_doc(packets):
    if packets is None:
        return None
    return {"schema": work.SCHEMA, "run_id": RUN, "limit": None,
            "packets": [{"id": pid, "area": "static", "agent": "static-reviewer", "status": status, "attempt": attempt, "files": []}
                        for pid, status, attempt in packets]}


def events_of(row):
    events = []
    for pid, status, attempt in row["events"]:
        event = {"name": work.INGEST_EVENT, "status": status, "coverage": []}
        if pid is not None:
            event["packet_id"] = pid
        if attempt is not None:
            event["attempt"] = attempt
        events.append(event)
    if row.get("report"):
        events.append({"name": work.REPORT_EVENT, "ledger_seq": 0})
    return events


class GateTable(unittest.TestCase):
    """H-1 の (b) の判定（純粋関数）: 今待っている packet の今の試行の inbox だけを 1 回だけ受ける"""

    def test_ld131_gate_rows(self):
        table = support.load_table(GATE_TABLE)
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                doc = work_doc(row["packets"])
                events = events_of(row)
                self.assertEqual(work.ingest_gate(doc, events, row["inbox"]), (row["packet"], row["expect"]))
                self.assertEqual([[item["id"], item["stage"]] for item in work.outstanding(doc, events)], row["outstanding"])
                if row["expect"] is not None:
                    self.assertIn(row["expect"], work.REFUSED_LABELS)

    def test_outstanding_items(self):
        doc = work_doc([["p0001", "reissued", 2], ["p0002", "planned", 0]])
        doc["packets"][0]["files"] = ["src/a.py", 3]
        items = work.outstanding(doc, [{"name": work.INGEST_EVENT, "packet_id": "p0001", "status": "invalid", "attempt": 1}])
        self.assertEqual(items, [{"id": "p0001", "area": "static", "agent": "static-reviewer", "attempt": 2,
                                  "inbox": "out-p0001-retry.txt", "stage": "ingest", "files": ["src/a.py"]}])
        # 形の違う作業の状態・出来事は数えない（止めない）
        for broken in (None, [], {"packets": None}, {"packets": ["x", {"id": 1, "status": "issued"}]}):
            with self.subTest(work=broken):
                self.assertEqual(work.outstanding(broken, None), [])

    def test_inbox_names(self):
        self.assertEqual((work.inbox_name("p0001", 1), work.inbox_name("p0001", 2)), ("out-p0001.txt", "out-p0001-retry.txt"))
        for name in ("out-p0001.txt", "out-p0001-retry.txt"):
            self.assertIsNotNone(work.INBOX_RE.fullmatch(name))
        for name in ("out-p0001.json", "out-p1.txt", "x-out-p0001.txt", "out-p0001-retry2.txt", "args.txt"):
            with self.subTest(name=name):
                self.assertIsNone(work.INBOX_RE.fullmatch(name))


class EndLines(unittest.TestCase):
    """H-1 の (d): B31 の display の行（inventory/work.py の end_lines）"""

    def setUp(self):
        self.home = support.TempHome()
        self.addCleanup(self.home.close)

    def runlog_path(self):
        return os.path.join(self.home._target_dir_now(), "runs", RUN, "runlog.jsonl")

    def test_lists_pending_packets(self):
        start(self.home, 2)
        self.assertEqual(work.end_lines(self.home.deps, RUN), ([], []))  # まだ発行していない
        run_steps(self, self.home, [["next", "p0001"]])
        lines, ids = work.end_lines(self.home.deps, RUN)
        self.assertEqual(ids, ["p0001"])
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("取り込みの終わっていない packet: p0001（static-reviewer）。"), lines)
        self.assertIn("「異常なし」ではありません", lines[0])
        # 1 回目の不正（再発行を待つ）も取り込みの終わりではない
        support.record_ingest(self.home, "p0001", "invalid", 1)
        self.assertEqual(work.end_lines(self.home.deps, RUN)[1], ["p0001"])
        run_steps(self, self.home, [["retry", "p0001"], ["ingest", "p0001", "blocked", 2], ["next", "p0002"], ["ingest", "p0002", "ok", 1]])
        self.assertEqual(work.end_lines(self.home.deps, RUN), ([], []))

    def test_unreadable_records_do_not_stop(self):
        start(self.home, 2)
        run_steps(self, self.home, [["next", "p0001"], ["ingest", "p0001", "ok", 1], ["next", "p0002"]])
        with open(self.runlog_path(), "ab") as handle:
            handle.write(b'{"seq": 999}\n')
        lines, ids = work.end_lines(self.home.deps, RUN)
        self.assertEqual(ids, ["p0001", "p0002"])  # 確かめられないので、発行済みの packet すべて
        self.assertIn("実行記録を検査できない", lines[0])
        self.assertIn("「異常なし」と読まないでください", lines[0])
        safe_io.write_bytes(self.home.tmp_path(work.WORK_FILE), b"{", self.home.roots)
        lines, ids = work.end_lines(self.home.deps, RUN)
        self.assertEqual(ids, [])
        self.assertIn("作業の状態（work.json）を読めない", lines[0])


if __name__ == "__main__":
    unittest.main()
