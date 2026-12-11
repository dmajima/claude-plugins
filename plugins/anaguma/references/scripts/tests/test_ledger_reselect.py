"""retest の選択（B22 `retest select`）と状態を移すすべての経路の、状態 × 最新の回帰結果の写像の L1（LD-69・AC-24 (a)(b)）。
表は tables/ld69_reselect.json と tables/ld69_transitions.json。

- 選択が受け取りうる 25 の入力のセルすべてで、選ばれた指摘は選択の後の組が写像表の許すセルにあり、選ばれない指摘は理由つきで
  対象外になる。台帳が受け付けない 9 セルは台帳が検査不能になり、B22 は何も選ばず何も書かない（終了コード 12）
- 未対応から修正確認待ちに移すときは最新の回帰結果を null にし、前の回帰結果は台帳の連鎖の前の行に残る
- 状態を移すすべての経路（新規・B22・回帰結果・再検出・finding-verifier の撤回・受容と誤検知・抑制の解除・期限切れ）で、
  元の状態の許すセルのすべてから移った先が許すセルにある。受容・誤検知に移す経路は、拒否のセル（受容 × 解消・誤検知 × 解消）に
  当たるときだけ最新の回帰結果を null にし、許すセルでは残す（LD-69 の (4)）
- 同じ指摘の audit（B20）→ retest（B22 → B24 → B23 → B27。未解消で未対応に戻る）→ 2 回目の retest（B22 が止まらず
  修正確認待ちにし、直した後の B27 で修正確認済み）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import judge_support  # noqa: E402
import ledger_support as support  # noqa: E402
from core import BBError, jsonio, registry  # noqa: E402
from ledger import judge, ledger, state_map  # noqa: E402
from runlog import run_log  # noqa: E402

RUN = support.RUN
RUN2 = support.RUN2
RUN3 = support.RUN3
SCOPES = ("ids", "all_unresolved")
# 結果ごとの回帰結果の記録の値（B27 が書く形: 静的のみの確認・一部解消は k/N・判定不能は理由コード）
REGRESSION = {
    "unresolved": {"range_": "static_only", "version_check": None, "confidence": "firm"},
    "partial": {"k": 1, "n": 2, "range_": "static_only", "version_check": None, "confidence": "firm"},
    "resolved": {"range_": "static_only", "version_check": None, "confidence": "firm"},
    "indeterminate": {"range_": "static_only", "version_check": None, "reasons": ["REMATCH_FAILED"]},
}
# 選択（修正確認待ちへの遷移）が変える欄。ほかの欄は変えない
SELECTION_FIELDS = ("state", "last_regression", "last_run_id", "updated_at")

SQL_QUOTE = "        q = \"SELECT * FROM users WHERE id = \" + uid\n        return self.conn.execute(q)"
SQL_FIXED = "        cur = self.conn.cursor()\n        return cur.execute(\"SELECT * FROM users WHERE id = ?\", (uid,))"
DB = "\n".join(["import os", "import sqlite3", "", "", "class Repo:", "    def find(self, uid):", SQL_QUOTE, ""])
DB_FIXED = DB.replace(SQL_QUOTE, SQL_FIXED)
APP_SOURCE = "    return Repo().find(request.args[\"id\"])"
APP = "\n".join(["from flask import Flask, request", "", "app = Flask(__name__)", "@app.route(\"/users\")", "def users():", APP_SOURCE, ""])
# inventory/work.py の packet（bb.packet/1）の形。候補 c0001 は src/db.py の 7 行の SQL 注入
PACKET = {
    "schema": "bb.packet/1",
    "agent": "static-reviewer",
    "area": "static",
    "attempt": 1,
    "viewpoint_ids": ["VP-ASW-01"],
    "rule_ids": ["SEED-PY-SQLI-01"],
    "candidate_ids": ["c0001"],
    "target_refs": [],
    "candidates": [
        {"candidate_id": "c0001", "path": "src/db.py", "line": 7, "column": 9, "length": 40, "rule_id": "SEED-PY-SQLI-01", "kind": "seed", "viewpoint_ids": ["VP-ASW-01"], "symbol": "Repo.find"},
    ],
    "packages": [],
    "targets": [],
    "paths": ["src/db.py", "src/app.py"],
}
SQL_LINE = SQL_QUOTE.split("\n")[0]
# 台帳に直接入れる指摘の所在（取り込みと同じ指紋。judge_support.build_finding の指定）
FINDING_SPEC = {"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"}


def sql_item():
    """static-reviewer の出力の項目（packet の候補 c0001 の SQL 注入。入力源は src/app.py の 6 行）"""
    return support.item(
        "VP-ASW-01", "src/db.py", SQL_QUOTE, candidate_id="c0001", rule_id="SEED-PY-SQLI-01", dataflow=[{"path": "src/app.py", "quote": APP_SOURCE, "note": "入力源"}]
    )


def suppression_of(given, fingerprint):
    """抑制の記録（kind と expires は表の値。ほかの欄は固定の値）"""
    return {
        "kind": given["kind"],
        "reason": "業務上の判断",
        "approver_role": "責任者",
        "expires": given["expires"],
        "fingerprint": fingerprint,
        "source_sha256": "c" * 64,
        "confirmed_at": support.iso(support.START),
    }


def regression_of(result, run_id=RUN):
    """結果 result の回帰結果の記録（none は null）"""
    if result == "none":
        return None
    return support.regression(result, run_id=run_id, **REGRESSION[result])


def pair_of(finding):
    """(状態, 最新の回帰結果)"""
    return finding["state"]["value"], state_map.StateMap.result_of(finding)


def rest_of(finding):
    return dict((key, value) for key, value in finding.items() if key not in SELECTION_FIELDS)


def ledger_bytes(env):
    with open(env.ledger_path(), "rb") as handle:
        return handle.read()


def selected_events(env):
    """今の実行（env の run_id）の実行記録の retest_selected の event（指摘の ID・対象外・範囲）"""
    log = run_log.load(env.deps, env.ctx())
    return [(event["finding_ids"], event["excluded"], event["scope"]) for event in log["events"] if event["name"] == "retest_selected"]


class ReselectCells(unittest.TestCase):
    def setUp(self):
        self.smap = state_map.load()

    def test_ac24_reselect_cells(self):
        table = support.load_table("ld69_reselect.json")
        self.assertIn("LD-69", table["ld"])
        # 入力は 25 セルを 1 回ずつ。検査不能の行は写像表の拒否の 9 セルと一致する
        cells = [(row["state"], row["result"]) for row in table["rows"]]
        self.assertEqual(sorted(cells), sorted((state, result) for state in state_map.STATES for result in state_map.RESULTS))
        uncheckable = [(row["state"], row["result"]) for row in table["rows"] if row["expect"]["outcome"] == "uncheckable"]
        self.assertEqual(sorted(uncheckable), sorted(state_map.EXPECTED_INVALID))
        for row in table["rows"]:
            for scope in SCOPES:
                with self.subTest(id=row["id"], scope=scope):
                    env = support.Env()
                    try:
                        self.check_row(env, row, scope)
                    finally:
                        env.close()

    def check_row(self, env, row, scope):
        expect = row["expect"]
        state, result = row["state"], row["result"]
        planted = expect["outcome"] == "uncheckable"
        finding = support.make_finding(env, 1, state=state, regression=regression_of(row["seed"] if planted else result))
        fid = finding["finding_id"]
        ctx = support.seed_ledger(env, [finding])
        if planted:
            self.plant(env, ctx, fid, result)
        earlier = ledger.load(env.deps, ctx)
        before = ledger_bytes(env)
        chain = registry.get_chain(env.deps, env.key, ledger.LEDGER_NAME)
        env.start_run(RUN2, mode="retest", args={"finding_ids": [fid] if scope == "ids" else [], "report_id": None})
        if planted:
            # 台帳が受け付けない組は、選択の前の読み取りで検査不能になる（何も選ばず、台帳と登録簿と実行記録に書かない）
            problems = [{"code": "bad_shape", "line": earlier["count"]}]
            self.assertEqual((earlier["status"], earlier["problems"]), (run_log.STATUS_UNCHECKABLE, problems))
            with self.assertRaises(BBError) as caught:
                support.call_main(ledger.main, ["retest", "select", "--run", RUN2], env.deps)
            self.assertIsInstance(caught.exception, run_log.ChainBroken)
            self.assertEqual(caught.exception.exit_code, expect["exit"])
            self.assertEqual(caught.exception.check["problems"], problems)
            self.assertEqual(ledger_bytes(env), before)
            self.assertEqual(registry.get_chain(env.deps, env.key, ledger.LEDGER_NAME), chain)
            self.assertEqual(selected_events(env), [])
            return
        self.assertEqual(earlier["status"], run_log.STATUS_OK, earlier["problems"])
        given = earlier["findings"][fid]
        self.assertEqual(pair_of(given), (state, result))
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", RUN2], env.deps)
        self.assertEqual(code, 0, envelope)
        data = envelope["data"]
        self.assertEqual(data["scope"], scope)
        self.assertEqual(selected_events(env), [(data["selected"], data["excluded"], scope)])
        view = ledger.load(env.deps, env.ctx())
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        after = view["findings"][fid]
        # 選択の後の組は写像表の許すセル（選ばれない指摘は元の組のまま）
        self.assertIsNone(self.smap.check(after))
        if expect["outcome"] == "selected":
            self.assertEqual((data["selected"], data["excluded"]), ([fid], []))
            self.assertEqual(envelope["display"][0], "retest の対象: 1 件（修正確認待ちにしました）")
            self.assertEqual(pair_of(after), tuple(expect["after"]))
            self.assertEqual(self.smap.display(after), expect["display"])
            if expect["row"] is None:
                # 修正確認待ちのままの指摘は行を書かない（台帳が受け付けた組のまま）
                self.assertEqual(ledger_bytes(env), before)
                self.assertEqual(after, given)
                return
            self.assertEqual(view["count"], earlier["count"] + 1)
            self.assertEqual((view["rows"][-1]["op"], view["rows"][-1]["run_id"]), (expect["row"], RUN2))
            self.assertEqual(after["state"]["history"][:-1], given["state"]["history"])
            self.assertEqual(after["state"]["history"][-1], {"value": "fix_pending", "at": after["state"]["since"], "run_id": RUN2, "by": "retest_select"})
            self.assertEqual(after["last_run_id"], RUN2)
            self.assertEqual(rest_of(after), rest_of(given))
            # 前の回帰結果は台帳の連鎖の前の行に残る（最新の結果の欄から外しても失われない）
            self.assertEqual(view["rows"][-2]["finding"], given)
            self.assertEqual(given["last_regression"], regression_of(result))
            return
        # 選ばれない: ID の指定は理由つきの対象外、指定なしは候補に入らない。台帳は変わらない
        self.assertEqual(data["selected"], [])
        if scope == "ids":
            self.assertEqual(data["excluded"], [{"finding_id": fid, "reason": expect["reason"]}])
            self.assertIn(expect["line"], envelope["display"])
        else:
            self.assertEqual(data["excluded"], [])
        self.assertEqual(ledger_bytes(env), before)
        self.assertEqual(after, given)

    def plant(self, env, ctx, fid, result):
        """拒否のセルの行（同じ状態のままの更新）を、連鎖と登録簿の末尾を合わせて書き足す（写像表の検査だけに当たる行）"""
        view = ledger.load(env.deps, ctx)
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        finding = copy.deepcopy(view["findings"][fid])
        finding["last_regression"] = regression_of(result)
        self.assertEqual(ledger.finding_errors(finding), ["$.finding.state: state_map_invalid"])
        seq = view["count"] + 1
        row = {"seq": seq, "prev": view["tail"], "ts": finding["updated_at"], "run_id": RUN, "op": "regression", "finding": finding}
        line = jsonio.jsonl_line(row)
        with open(env.ledger_path(), "ab") as handle:
            handle.write(line)
        registry.update_chain(env.deps, env.key, ledger.LEDGER_NAME, seq, run_log.line_hash(line))


class TransitionCells(unittest.TestCase):
    """状態を移すすべての経路で、移った先が写像表の許すセルにある（LD-69 の (3)(4)。表は tables/ld69_transitions.json）"""

    def setUp(self):
        self.smap = state_map.load()

    def test_ac24_transition_cells(self):
        table = support.load_table("ld69_transitions.json")
        self.assertIn("LD-69", table["ld"])
        paths = dict((spec["path"], spec) for spec in table["paths"])
        self.assertEqual(len(paths), len(table["paths"]))
        valid = [(state, result) for state in state_map.STATES for result in state_map.RESULTS if self.smap.is_valid(state, result)]
        for name, spec in paths.items():
            rows = [row for row in table["rows"] if row["path"] == name]
            self.assertTrue(rows, name)
            # 入力は元の状態の許すセルのすべて（regression は新しい結果 4 つとの組のすべて）
            inputs = sorted(set((row["state"], row["result"]) for row in rows if row["state"] is not None))
            self.assertEqual(inputs, sorted(cell for cell in valid if cell[0] in spec["from"]), name)
            for row in rows:
                to = judge.STATE_AFTER[row["given"]] if spec["to"] is None else spec["to"]
                self.assertEqual(row["expect"]["after"][0], to, row["id"])
            if name == "regression":
                given = sorted((row["state"], row["result"], row["given"]) for row in rows)
                self.assertEqual(given, sorted((state, result, value) for state, result in inputs for value in state_map.REGRESSION_RESULTS))
        self.assertEqual(len([row for row in table["rows"] if row["state"] is None]), 1)
        # 経路の矢印は遷移の表（state_map.TRANSITIONS）の矢印をすべて覆う
        arrows = set((row["state"], row["expect"]["after"][0]) for row in table["rows"] if row["state"] not in (None, row["expect"]["after"][0]))
        self.assertEqual(arrows, set((before, after) for before, targets in state_map.TRANSITIONS.items() for after in targets))
        today = jsonio.parse_date(table["today"])
        for row in table["rows"]:
            with self.subTest(id=row["id"], path=row["path"]):
                env = support.Env()
                try:
                    self.check_row(env, paths[row["path"]], row, today)
                finally:
                    env.close()

    def check_row(self, env, spec, row, today):
        env.write_target("src/db.py", DB)
        env.write_target("src/app.py", APP)
        given = None
        count = 0
        if row["state"] is not None:
            finding = judge_support.build_finding(env, 1, FINDING_SPEC, {"src/db.py": DB.encode("utf-8")}, state=row["state"])
            finding["last_regression"] = regression_of(row["result"])
            if "suppression" in spec:
                finding["suppression"] = suppression_of(spec["suppression"], finding["fingerprint"])
            support.seed_ledger(env, [finding])
            earlier = ledger.load(env.deps, env.ctx())
            self.assertEqual(earlier["status"], run_log.STATUS_OK, earlier["problems"])
            given = earlier["findings"][finding["finding_id"]]
            self.assertEqual(pair_of(given), (row["state"], row["result"]))
            count = earlier["count"]
        fid, record = self.run_path(env, spec, row, given, today)
        view = ledger.load(env.deps, env.ctx())
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        # 経路は台帳に 1 行を書き、移った先は写像表の許すセル
        self.assertEqual((view["count"], view["rows"][-1]["op"]), (count + 1, spec["op"]))
        after = view["findings"][fid]
        self.assertIsNone(self.smap.check(after))
        self.assertEqual(pair_of(after), tuple(row["expect"]["after"]))
        before_state = None if given is None else given["state"]["value"]
        self.assertTrue(state_map.StateMap.check_transition(before_state, after["state"]["value"]))
        if before_state != after["state"]["value"]:
            last = after["state"]["history"][-1]
            self.assertEqual((last["value"], last["by"], last["run_id"]), (after["state"]["value"], spec["by"], env.run_id))
        if given is None:
            self.assertIsNone(after["last_regression"])
        elif record is not None:
            self.assertEqual(after["last_regression"], record)  # 回帰の経路は新しい結果
        elif row["expect"]["after"][1] == row["result"]:
            self.assertEqual(after["last_regression"], given["last_regression"])  # 許すセルに移る経路は元の結果を残す
        else:
            # 拒否のセルに当たる経路だけ外す。前の結果は台帳の連鎖の前の行に残る
            self.assertEqual(row["expect"]["after"][1], "none")
            self.assertIsNone(after["last_regression"])
            self.assertEqual(view["rows"][-2]["finding"], given)

    def run_path(self, env, spec, row, given, today):
        """経路の書き手を呼ぶ。(指摘の ID, 回帰の経路が書いた回帰結果か None)"""
        name = spec["path"]
        fid = None if given is None else given["finding_id"]
        if name in ("create", "redetect"):
            if name == "redetect":
                env.start_run(RUN2)  # 次の audit の実行
            data = self.ingest(env, "p0001", PACKET, support.output_doc("p0001", [sql_item()]))
            if name == "create":
                self.assertEqual((len(data["created"]), data["updated"]), (1, []), data)
                return data["created"][0], None
            self.assertEqual((data["created"], data["updated"]), ([], [fid]), data)
            return fid, None
        if name == "verifier_withdraw":
            verdict = {
                "target_ref": fid,
                "gates": dict(("q%d" % number, "pass") for number in range(1, 8)),
                "decision": "withdraw",
                "confidence": "firm",
                "evidence": [{"path": "src/db.py", "quote": SQL_LINE}],
                "note": "所在を確かめた",
            }
            doc = {"schema": "bb.verifier-output/1", "packet_id": "p0002", "agent": "finding-verifier", "verdicts": [verdict]}
            packet = {"schema": "bb.packet/1", "agent": "finding-verifier", "area": "verify", "target_refs": [fid], "targets": [{"target_ref": fid, "path": "src/db.py"}]}
            data = self.ingest(env, "p0002", packet, doc)
            self.assertEqual(data["withdrawn"], [fid], data)
            return fid, None
        if name in ("retest_select", "regression"):
            env.start_run(RUN2, mode="retest", args={"finding_ids": [fid], "report_id": None})
            if name == "retest_select":
                code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", RUN2], env.deps)
                self.assertEqual((code, envelope["data"]["selected"]), (0, [fid]), envelope)
                return fid, None
            record = regression_of(row["given"], run_id=RUN2)
            ledger.record_regressions(env.deps, env.ctx(), [{"finding_id": fid, "last_regression": record, "state": judge.STATE_AFTER[row["given"]], "confidence": None}])
            return fid, record
        # 抑制の反映（acceptance.py が提案ファイルから求めた effective を渡す書き手）
        effective = {given["fingerprint"]: suppression_of(spec["wanted"], given["fingerprint"])} if "wanted" in spec else {}
        counts = ledger.apply_suppressions(env.deps, env.ctx(), effective, today)
        self.assertEqual(counts["suppressed" if "wanted" in spec else "released"], 1, counts)
        return fid, None

    def ingest(self, env, packet_id, packet, doc):
        env.write_packet(packet_id, packet)
        name = "out-%s.txt" % packet_id
        env.write_inbox(name, support.agent_response(doc))
        code, envelope = support.call_main(ledger.main, ["ledger", "ingest", "--run", env.run_id, "--inbox", name], env.deps)
        self.assertEqual(code, 0, envelope)
        return envelope["data"]


class ReselectFlow(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.env.write_target("src/db.py", DB)
        self.env.write_target("src/app.py", APP)
        self.smap = state_map.load()

    def tearDown(self):
        self.env.close()

    def view(self):
        view = ledger.load(self.env.deps, self.env.ctx())
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        return view

    def audit(self):
        """audit の実行（RUN）の static-reviewer の出力を B20 で取り込み、指摘の ID を返す"""
        self.env.write_packet("p0001", PACKET)
        self.env.write_inbox("out-p0001.txt", support.agent_response(support.output_doc("p0001", [sql_item()])))
        code, envelope = support.call_main(ledger.main, ["ledger", "ingest", "--run", RUN, "--inbox", "out-p0001.txt"], self.env.deps)
        self.assertEqual(code, 0, envelope)
        self.assertEqual(len(envelope["data"]["created"]), 1, envelope["data"])
        return envelope["data"]["created"][0]

    def select(self, run_id):
        """retest の実行（run_id）を 1 日後に始め、B22 で対象を選ぶ（範囲の指定なし）"""
        self.env.clock.advance(days=1)
        self.env.start_run(run_id, mode="retest", args={"finding_ids": [], "report_id": None})
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", run_id], self.env.deps)
        self.assertEqual((code, envelope["cmd"], envelope["exit"]), (0, "retest select", 0), envelope)
        return envelope

    def judge_static(self, run_id):
        """静的だけの retest の B24 → B23 → B27。B27 の封筒を返す"""
        envelope = None
        for verb in ("static", "version", "judge"):
            code, envelope = support.call_main(judge.main, ["retest", verb, "--run", run_id], self.env.deps)
            self.assertEqual((code, envelope["cmd"], envelope["exit"]), (0, "retest " + verb, 0), envelope)
        return envelope

    def test_ac24_retest_twice_after_unresolved(self):
        fid = self.audit()
        self.assertEqual(pair_of(self.view()["findings"][fid]), ("open", "none"))
        # 1 回目の retest: 直していないので未解消 → 未対応に戻り、最新の回帰結果は未解消
        self.assertEqual(self.select(RUN2)["data"]["selected"], [fid])
        self.assertEqual(pair_of(self.view()["findings"][fid]), ("fix_pending", "none"))
        judged = self.judge_static(RUN2)
        self.assertEqual(judged["data"]["counts"], {"resolved": 0, "unresolved": 1, "partial": 0, "indeterminate": 0})
        reopened = self.view()["findings"][fid]
        self.assertEqual(pair_of(reopened), ("open", "unresolved"))
        self.assertEqual(reopened["last_regression"]["run_id"], RUN2)
        self.assertEqual(self.smap.display(reopened), "未対応（再確認: 未解消）")
        # 2 回目の retest: B22 が止まらず（LD-69 の前は state_map_invalid で終了コード 1）、修正確認待ちにして最新の回帰結果を外す
        second = self.select(RUN3)
        self.assertEqual((second["data"]["selected"], second["data"]["excluded"], second["data"]["scope"]), ([fid], [], "all_unresolved"))
        view = self.view()
        pending = view["findings"][fid]
        self.assertEqual(pair_of(pending), ("fix_pending", "none"))
        self.assertEqual(self.smap.display(pending), "修正確認待ち")
        self.assertEqual(view["rows"][-2]["finding"], reopened)  # 前の回帰結果は連鎖の前の行に残る
        # 直してから判定する: 解消 → 修正確認済み（静的のみ）
        self.env.write_target("src/db.py", DB_FIXED)
        judged = self.judge_static(RUN3)
        self.assertEqual(judged["data"]["counts"], {"resolved": 1, "unresolved": 0, "partial": 0, "indeterminate": 0})
        view = self.view()
        final = view["findings"][fid]
        self.assertEqual(pair_of(final), ("fixed", "resolved"))
        self.assertEqual((final["last_regression"]["run_id"], final["last_regression"]["range"]), (RUN3, "static_only"))
        self.assertEqual(self.smap.display(final), "修正確認済み（静的のみ）")
        self.assertEqual(
            [(entry["value"], entry["run_id"], entry["by"]) for entry in final["state"]["history"]],
            [("open", RUN, "audit"), ("fix_pending", RUN2, "retest_select"), ("open", RUN2, "regression"), ("fix_pending", RUN3, "retest_select"), ("fixed", RUN3, "regression")],
        )
        # 台帳の行: どの行の組も写像表の許すセルで、1 回目の回帰結果（未解消）は RUN2 の regression の行に残る
        rows = view["rows"]
        self.assertEqual([(row["op"], row["run_id"]) for row in rows], [("create", RUN), ("transition", RUN2), ("regression", RUN2), ("transition", RUN3), ("regression", RUN3)])
        self.assertEqual([pair_of(row["finding"]) for row in rows], [("open", "none"), ("fix_pending", "none"), ("open", "unresolved"), ("fix_pending", "none"), ("fixed", "resolved")])
        self.assertEqual([self.smap.check(row["finding"]) for row in rows], [None] * len(rows))
        self.assertEqual(rows[2]["finding"]["last_regression"], reopened["last_regression"])


if __name__ == "__main__":
    unittest.main()
