"""台帳の dynamic_hint の取り込みの L1（LD-54 の (1)・AC-21 の取り込み）。表は tables/ld54_ledger_hint.json。

- エージェントの出力の任意の欄 dynamic_hint を `ledger ingest` の実際の経路（packet・inbox・台帳・実行記録）で取り込む
- クラスは能動の 6 つ（param が要る）か受動の 3 つ（param は null）。経路は / から始まる相対、method は GET だけ
- 合わない hint は欄だけを捨て、取り込みの記録（封筒と実行記録の ledger_ingest の hints_dropped）に理由を残す。指摘は取り込む
- 合う hint は台帳の指摘に入り、根拠の所在は引用を対象の内容と照合した位置（行番号は script が計算する）
- 送る値の欄は無い（モデルが値を書いた hint は未知の欄として捨てる）。再検出は新しい hint で置き換え、hint の無い再検出は前の hint を残す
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

import ledger_support as support  # noqa: E402
from ledger import ledger  # noqa: E402
from runlog import run_log  # noqa: E402

DB = "\n".join(
    [
        "import os",
        "import sqlite3",
        "",
        "",
        "class Repo:",
        "    def find(self, uid):",
        "        q = \"SELECT * FROM users WHERE id = \" + uid",
        "        return self.conn.execute(q)",
        "",
    ]
)
APP = "\n".join(
    [
        "from flask import Flask, request",
        "",
        "app = Flask(__name__)",
        "@app.route(\"/users\")",
        "def users():",
        "    return Repo().find(request.args[\"id\"])",
        "@app.route(\"/login\")",
        "def login():",
        "    resp.set_cookie(\"sid\", sid)",
        "# 一覧は /users で返す",
        "",
    ]
)
OTHER = "@app.route(\"/users\")\n"
DOC = "# API\n\nGET /users の一覧\n"
SQL_QUOTE = "        q = \"SELECT * FROM users WHERE id = \" + uid\n        return self.conn.execute(q)"
SQL_DATAFLOW = [{"path": "src/app.py", "quote": "    return Repo().find(request.args[\"id\"])", "note": "入力源"}]
COOKIE_QUOTE = "    resp.set_cookie(\"sid\", sid)"
VIEWPOINTS = ["VP-ASW-01", "VP-ASW-04", "VP-IPA20-07", "VP-TLS-01"]
# inventory/work.py の packet（bb.packet/1）の形。候補 c0001 は src/db.py の 7 行
PACKET = {
    "schema": "bb.packet/1",
    "agent": "static-reviewer",
    "area": "static",
    "attempt": 1,
    "viewpoint_ids": VIEWPOINTS,
    "rule_ids": ["SEED-PY-SQLI-01"],
    "candidate_ids": ["c0001"],
    "target_refs": [],
    "candidates": [
        {"candidate_id": "c0001", "path": "src/db.py", "line": 7, "column": 9, "length": 40, "rule_id": "SEED-PY-SQLI-01", "kind": "seed", "viewpoint_ids": ["VP-ASW-01"], "symbol": "Repo.find"},
    ],
    "packages": [],
    "targets": [],
    # files と context_files の相対パス（src/other.py は対象にあるが packet に無い）
    "paths": ["src/db.py", "src/app.py", "docs/api.md"],
}
ABSENT = "absent"


def hint_of(spec):
    """表の hint を出力の値にする（route の repeat は実行時に組み立てる）"""
    spec = copy.deepcopy(spec)
    if isinstance(spec, dict) and isinstance(spec.get("route"), dict):
        spec["route"] = spec["route"]["repeat"] * spec["route"]["times"]
    return spec


def item_of(viewpoint, hint):
    """出力の項目。viewpoint が無ければ packet の候補 c0001（SQL 注入）、あれば seed の外の指摘（候補 ID が null）"""
    if viewpoint is None:
        item = support.item("VP-ASW-01", "src/db.py", SQL_QUOTE, candidate_id="c0001", rule_id="SEED-PY-SQLI-01", dataflow=copy.deepcopy(SQL_DATAFLOW))
    else:
        item = support.item(viewpoint, "src/app.py", COOKIE_QUOTE, rationale="セッションの Cookie に Secure が無い")
    if hint != ABSENT:
        item["dynamic_hint"] = hint_of(hint)
    return item


class HintBase(unittest.TestCase):
    def make_env(self):
        env = support.Env()
        env.write_target("src/db.py", DB)
        env.write_target("src/app.py", APP)
        env.write_target("src/other.py", OTHER)
        env.write_target("docs/api.md", DOC)
        return env

    def ingest(self, env, items, name="out-p0001.txt"):
        env.write_packet("p0001", PACKET)
        env.write_inbox(name, support.agent_response(support.output_doc("p0001", items)))
        code, envelope = support.call_main(ledger.main, ["ledger", "ingest", "--run", env.run_id, "--inbox", name], env.deps)
        self.assertEqual(code, 0, envelope)
        return envelope

    def view(self, env):
        view = ledger.load(env.deps, env.ctx())
        self.assertEqual(view["status"], "ok", view["problems"])
        return view

    def last_ingest_event(self, env):
        events = [event for event in run_log.load(env.deps, env.ctx())["events"] if event["name"] == "ledger_ingest"]
        self.assertTrue(events)
        return events[-1]


class HintTable(HintBase):
    def test_ld54_rows(self):
        table = support.load_table("ld54_ledger_hint.json")
        self.assertIn("LD-54", table["ld"])
        for row in table["rows"]:
            with self.subTest(id=row["id"], what=row["what"]):
                env = self.make_env()
                try:
                    self.check_row(env, row)
                finally:
                    env.close()

    def check_row(self, env, row):
        expect = row["expect"]
        envelope = self.ingest(env, [item_of(row.get("viewpoint"), row["hint"])])
        data = envelope["data"]
        # 指摘そのものは hint の形にかかわらず取り込む（出力の全体を不正にしない）
        self.assertEqual(len(data["created"]), 1, data)
        self.assertEqual(data["rejected"], [])
        dropped = [{"index": 0, "reason": expect["reason"]}] if expect["reason"] else []
        self.assertEqual(data["hints_dropped"], dropped)
        self.assertEqual(self.last_ingest_event(env)["hints_dropped"], dropped)
        finding = self.view(env)["findings"][data["created"][0]]
        if not expect["kept"]:
            self.assertIsNone(finding.get("dynamic_hint"))
            return
        given = hint_of(row["hint"])
        hint = finding["dynamic_hint"]
        self.assertEqual(
            (hint["class_id"], hint["method"], hint["route"], hint["param"], hint["run_id"], sorted(hint)),
            (given["class_id"], "GET", given["route"], given["param"], env.run_id, ["class_id", "evidence", "method", "param", "route", "run_id"]),
        )
        # 根拠の所在は引用を照合した位置と、記録の時点の根拠のファイルのハッシュだけ（引用の本文は台帳の hint に残さない）
        text, _why = ledger.read_target_text(env.ctx(), hint["evidence"]["path"])
        self.assertEqual(hint["evidence"]["sha256"], ledger.hint_basis_sha256(text))
        if "evidence" in expect:
            self.assertEqual(dict((key, hint["evidence"][key]) for key in ("path", "line_start", "line_end")), expect["evidence"])
        self.assertIsNone(ledger.hint_problem(hint))


class HintRedetection(HintBase):
    def test_redetection_replaces_or_clears_the_hint(self):
        """再検出の hint は新しいもので置き換える（run_id も再検出の監査）。hint の無い再検出・形が合わず捨てた再検出は、
        前の hint も消す（LD-59 の (1)。古い手掛かりで能動の要求を作らない）"""
        env = self.make_env()
        try:
            first = {"class_id": "DYN-A-SQLI-CMP", "method": "GET", "route": "/users", "param": "id", "evidence": {"path": "src/app.py", "quote": "@app.route(\"/users\")"}}
            created = self.ingest(env, [item_of(None, first)])["data"]["created"]
            self.assertEqual(len(created), 1)
            fid = created[0]
            second = dict(first, class_id="DYN-A-ERROR", route="/users/")
            for number, (run_id, earlier, hint, expected) in enumerate(
                [
                    (support.RUN2, first, second, ("DYN-A-ERROR", "/users/", support.RUN2)),
                    (support.RUN3, second, ABSENT, None),
                    ("r20261126T010203Z-4d5e6f7a", second, dict(first, param="id;x"), None),
                    ("r20261127T010203Z-5e6f7a8b", second, None, None),
                ]
            ):
                with self.subTest(number=number, run_id=run_id):
                    if number:
                        # 前の再検出で hint を持たせてから、hint の無い・捨てる再検出を当てる
                        env.start_run(("r20261128T000000Z-0a0b0c01", "r20261129T000000Z-0a0b0c02", "r20261130T000000Z-0a0b0c03")[number - 1])
                        self.ingest(env, [item_of(None, earlier)])
                        self.assertIsNotNone(self.view(env)["findings"][fid].get("dynamic_hint"))
                    env.start_run(run_id)
                    envelope = self.ingest(env, [item_of(None, hint)])
                    self.assertEqual(envelope["data"]["updated"], [fid])
                    kept = self.view(env)["findings"][fid].get("dynamic_hint")
                    if expected is None:
                        self.assertIsNone(kept)
                    else:
                        self.assertEqual((kept["class_id"], kept["route"], kept["run_id"]), expected)
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
