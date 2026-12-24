"""retest の B22 → B24 → B23 → B27 の流れの L1（3.4 の retest の順・AC-22・AC-46・INV-13・INV-16）。

- 静的だけの retest: 解消（修正確認済み・静的のみ・NSM の分子）・未解消（未対応）・元が再現済みの判定不能
  （DYNAMIC_NOT_PERFORMED・静的所見は解消の見込み・状態は修正確認待ちのまま・NSM の分子外）
- 動的の retest: B24 が書いた動的な再確認の要求を scope/plan.py が計画に入れ、承認と probe の記録（実行記録の intent・result）
  から判定する（版が申告のみ → 解消 firm・確認済み → 解消 confirmed・修正前の版 → 判定不能・承認なし → NOT_APPROVED）
- 誤検知候補は判定しない・状態が変わった指摘は対象外・要素 0 件は台帳に取り込まない・記録の不一致は検査不能（12）
- 送らなかった要求の理由は probe の結果のファイル（実行記録の probe_results の SHA-256 と照合したもの）の符号
- B27 の next は report render（timeout_ms は null）。台帳に書くのは ledger.record_regressions だけ
probe の記録は試験が実行記録に書く（T2-02 の probe と同じ intent・result の形。導出値は judge.py の冒頭の欄）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest
from datetime import timedelta
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import git_marker  # noqa: E402
import judge_support  # noqa: E402
import ledger_support as support  # noqa: E402
import probe as probe_pkg  # noqa: E402
import scope_testlib  # noqa: E402
import scope as scope_common  # noqa: E402
from core import BBError, jsonio, paths, window  # noqa: E402
from entry import dispatch  # noqa: E402
from ledger import judge, ledger, nsm, state_map  # noqa: E402
from runlog import run_log  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN2 = support.RUN2
STATIC = support.load_table("ac22_judge_static.json")
DB_FIXED = [
    "import sqlite3",
    "",
    "",
    "class Repo:",
    "    def find(self, uid):",
    "        cur = self.conn.cursor()",
    "        return cur.execute(\"SELECT * FROM users WHERE id = ?\", (uid,))",
]
SETTINGS_FIXED = ["DEBUG = False", "ALLOWED_HOSTS = [\"*\"]"]
NGINX = ["server {", "    add_header X-Frame-Options ALLOWALL;", "}"]
NGINX_FIXED = ["server {", "    add_header X-Frame-Options SAMEORIGIN;", "}"]
# 枠の保護（クリックジャッキング）の設定の指摘。受動の手掛かり（DYN-P-HEADERS・経路 /）から、受動の確認（規則
# frame_protection）の要求が作られる（手掛かりの無い指摘は / に戻って観察しない。LD-59 の (2)）
CONFIG_SPEC = {"kind": "quote", "path": "conf/nginx.conf", "lines": [2, 2], "rule": None, "viewpoint": "VP-ASW-09", "area": "config", "hint": {"class_id": "DYN-P-HEADERS"}}
APP = ["@app.route(\"/users\")", "def users():", "    return Repo().find(request.args[\"id\"])"]
# エラー表示の指摘（src/settings.py の 1 行のデバッグ表示。元が再現済み）に、能動の手掛かり（エラー表示の確認・/users の id。
# 根拠は src/app.py の 1 行）。エラー表示の確認（DYN-A-ERROR）が扱う観点はエラー表示（VP-IPA20-05）だけ
ERROR_SPEC = {
    "kind": "quote",
    "path": "src/settings.py",
    "lines": [1, 1],
    "rule": "SEED-PY-ERR-01",
    "viewpoint": "VP-IPA20-05",
    "origin": "d",
    "verified": True,
    "hint": {"class_id": "DYN-A-ERROR", "route": "/users", "param": "id", "path": "src/app.py", "lines": [1, 1]},
}
# 同じ手掛かりが残った SQL 注入の指摘（src/db.py の 7 行。取り込みの規則より前の台帳など）。SQL 注入は 0.1.0 で動的に
# 確かめない（LD-134 の (2)・U27）ので、エラー表示の確認の要求も作らない
SQLI_HINT_SPEC = {
    "kind": "quote",
    "path": "src/db.py",
    "lines": [7, 7],
    "rule": "SEED-PY-SQLI-01",
    "viewpoint": "VP-ASW-01",
    "verified": True,
    "hint": dict(ERROR_SPEC["hint"]),
}
OK = {"verdict": "not_reproduced", "origin_evidence": True, "edge_signature": False, "precondition": None}
HEADER_SOURCE = {"kind": "header", "name": "X-App-Version", "pattern": "^([0-9a-f]{40})$"}


def lines(spec):
    return judge_support.content_of(STATIC, spec)


class Base(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()

    def tearDown(self):
        self.env.close()

    # ---- 材料 ----

    def write(self, mapping):
        before = {}
        for rel, spec in mapping.items():
            data = lines(spec)
            self.env.write_target(rel, data)
            before[rel] = data
        return before

    def seed(self, specs, before):
        """audit の実行（RUN）で見つかった未対応の指摘として台帳に入れる"""
        findings = []
        for number, spec in enumerate(specs, 1):
            finding = judge_support.build_finding(self.env, number, spec, before, state="open")
            if spec.get("origin") == "d":
                judge_support.confirmed(finding, self.env.run_id)
            if spec.get("needs_human"):
                judge_support.needs_human(finding, self.env.run_id)
            if spec.get("verified"):
                # finding-verifier が確かめた指摘（seed の外の指摘でも能動の要求を作ってよい。LD-59 の (3)）
                judge_support.needs_human(finding, self.env.run_id)
                gates = dict(("q%d" % number, "pass") for number in range(1, 8))
                finding["verification"].update(decision="confirm", requested="confirm", confidence="firm", gates=gates, evidence_unverified=0, note="確かめた")
            if spec.get("level"):
                finding["severity"]["level"] = spec["level"]
            if spec.get("hint"):
                finding["dynamic_hint"] = self.hint_of(spec)
            findings.append(finding)
        support.seed_ledger(self.env, findings)
        return [finding["finding_id"] for finding in findings]

    def hint_of(self, spec):
        """spec の hint（class_id・route・param・根拠の path と lines）を台帳の形にする（根拠のハッシュは今の内容から）"""
        hint = spec["hint"]
        path = hint.get("path", spec["path"])
        span = hint.get("lines", spec["lines"])
        text, _why = ledger.read_target_text(self.env.ctx(), path)
        return {
            "class_id": hint["class_id"],
            "method": "GET",
            "route": hint.get("route", "/"),
            "param": hint.get("param"),
            "evidence": {"path": path, "line_start": span[0], "line_end": span[1], "sha256": ledger.hint_basis_sha256(text)},
            "run_id": self.env.run_id,
        }

    def retest(self, args=None):
        """retest の実行（RUN2）を始めて B22 で対象を選ぶ（未対応 → 修正確認待ち）"""
        self.env.start_run(RUN2, mode="retest", args=args or {"finding_ids": [], "report_id": None})
        code, envelope = support.call_main(ledger.main, ["retest", "select", "--run", RUN2], self.env.deps)
        self.assertEqual(code, 0)
        return envelope

    def call(self, verb, deps=None):
        code, envelope = support.call_main(judge.main, ["retest", verb, "--run", RUN2], deps or self.env.deps)
        self.assertEqual(code, 0, envelope)
        self.assertEqual((envelope["cmd"], envelope["run_id"], envelope["exit"]), ("retest " + verb, RUN2, 0))
        return envelope

    def finding(self, finding_id):
        view = ledger.load(self.env.deps, self.env.ctx())
        self.assertEqual(view["status"], run_log.STATUS_OK, view["problems"])
        return view["findings"][finding_id]

    def rest_of(self, envelope):
        self.assertEqual(len(envelope["next"]), 1, envelope["next"])
        step = envelope["next"][0]
        self.assertEqual(step["tool"], "Bash")
        entry, rest = step["command"][len('bash "') :].split('" ', 1)
        self.assertTrue(entry.endswith("/references/scripts/entry/bb.sh"))
        return rest, step

    def tmp_path(self, name):
        return os.path.join(paths.tmp_dir(self.env.deps, RUN2), name)

    # ---- 動的の材料（範囲・計画・承認・probe の記録）----

    def state(self):
        return window.load_state(self.env.deps, RUN2)

    def save_scope(self, version_source=None, edge_present=None):
        state = self.state()
        loc = scope_common.location(self.env.deps, state)
        doc = scope_guard.new_scope(self.env.deps, state, "self")
        env = scope_testlib.env_doc("local_declared", support.START.date())
        env["version_source"] = version_source
        env["edge_present"] = edge_present
        doc["environments"].append(env)
        scope_guard.save_scope(self.env.deps, loc, doc, RUN2)
        return doc

    def make_plan(self, scope_doc, approve=True, variant=None):
        """B24 の要求から scope/plan.py の dynamic_material で計画の動的の欄を作り、登録簿に記録する（B14 の代わり）"""
        state = self.state()
        dynamic, variants, codes, _excluded, deferred = plan_mod.dynamic_material(self.env.deps, RUN2, "retest", scope_doc, None, state, "interactive", "self")
        self.assertIsNotNone(dynamic, codes)
        plan = {
            "schema": "bb.plan/1",
            "run_id": RUN2,
            "mode": "retest",
            "target_key": self.env.key,
            "created_at": jsonio.iso_utc(self.env.clock.now()),
            "areas": [],
            "inventory_sha256": None,
            "intel": {"query": False, "destinations": [], "public_count": 0, "excluded_count": 0, "list_sha256": None},
            "dynamic": dynamic,
            "variants": [],
            "deferred": deferred,
            "limits": {},
            "body": ["試験の計画"],
        }
        for raw in variants:
            item = {"label": raw["label"], "finding_ids": raw["finding_ids"]}
            item["plan_hash"] = scope_common.variant_digest(plan, item)
            plan["variants"].append(item)
        plan["plan_hash"] = scope_common.plan_digest(plan)
        self.assertEqual(plan_mod.validate_plan(plan), [])
        loc = scope_common.location(self.env.deps, state)
        scope_common.write_registered(self.env.deps, loc, scope_common.run_rel(RUN2, "plan.json"), "plan", plan, RUN2)
        if approve:
            self.env.clock.advance(seconds=5)
            created = self.env.clock.now()
            approval = {
                "schema": "bb.approval/1",
                "run_id": RUN2,
                "plan_hash": plan["plan_hash"] if variant is None else plan["variants"][variant]["plan_hash"],
                "question_hash": "a" * 64,
                "choice": "実施",
                "created_at": jsonio.iso_utc(created),
                "expires_at": jsonio.iso_utc(created + timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
                "used_at": None,
                "permission_mode": None,
                "local_declaration": True,
            }
            scope_common.write_registered(self.env.deps, loc, scope_common.run_rel(RUN2, "approval.json"), "approval", approval, RUN2)
        return plan

    def probe(self, plan, derived_by_finding, version_id=None):
        """probe の記録（送る前の intent と、導出値だけの result）を実行記録に書く。版の要求（finding_id なし・check_class が
        VERSION）は version_id が与えられたときだけ、その値を導出値に入れて書く（LD-55 の (2)。probe が取り出す値）"""
        ctx = self.env.ctx()
        derived_by_finding = dict(derived_by_finding)
        if version_id is not None:
            derived_by_finding[None] = {"verdict": "inconclusive", "origin_evidence": True, "edge_signature": False, "precondition": None, "version_id": version_id}
        for number, request in enumerate(plan["dynamic"]["requests"], 1):
            if request["finding_id"] not in derived_by_finding or (request["finding_id"] is None and request["check_class"] != plan_mod.VERSION_CLASS):
                continue
            request_id = "q%04d" % number
            run_log.append_intent(self.env.deps, ctx, request["plan_item_id"], request_id, request["method"], request["url"], "127.0.0.1")
            run_log.append_result(self.env.deps, ctx, request_id, 200, 12, derived=derived_by_finding[request["finding_id"]], error=None)

    def config_retest(self, origin="d", version_source=None):
        """設定の指摘 1 件（応答ヘッダの観点）を直して B24 まで進める"""
        before = self.write({"conf/nginx.conf": NGINX})
        ids = self.seed([dict(CONFIG_SPEC, origin=origin)], before)
        self.retest()
        scope_doc = self.save_scope(version_source=version_source)
        fixed = lines(NGINX_FIXED)
        self.env.write_target("conf/nginx.conf", fixed)
        return ids[0], scope_doc, fixed


class JudgeFlow(Base):
    def test_static_only_flow(self):
        before = self.write({"src/db.py": "db", "src/api.py": "api", "Dockerfile": "docker", "src/settings.py": "settings"})
        ids = self.seed(
            [
                {"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"},
                {"kind": "quote", "path": "Dockerfile", "lines": [2, 2], "rule": "SEED-CFG-DOCKER-USER", "viewpoint": "VP-CFG-03", "area": "config"},
                {"kind": "quote", "path": "src/settings.py", "lines": [1, 1], "rule": "SEED-PY-ERR-01", "viewpoint": "VP-IPA20-05", "area": "config", "origin": "d"},
            ],
            before,
        )
        selected = self.retest()
        self.assertEqual(sorted(selected["data"]["selected"]), sorted(ids))
        self.env.write_target("src/db.py", lines(DB_FIXED))
        self.env.write_target("src/settings.py", lines(SETTINGS_FIXED))
        static = self.call("static")
        self.assertEqual(self.rest_of(static)[0], "plan make --run " + RUN2)
        by_id = dict((item["finding_id"], item) for item in static["data"]["findings"])
        self.assertEqual((by_id[ids[0]]["vanished"], by_id[ids[1]]["remaining"], by_id[ids[2]]["vanished"]), (1, 1, 1))
        self.assertEqual(by_id[ids[2]]["origin"], "d")
        self.assertEqual(static["data"]["dynamic_requests"], 0)
        self.assertFalse(os.path.exists(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE)))
        version = self.call("version")
        self.assertEqual((version["data"]["value"], version["data"]["detail"]), (None, "no_dynamic"))
        self.assertEqual(self.rest_of(version)[0], "retest judge --run " + RUN2)
        judged = self.call("judge")
        rest, step = self.rest_of(judged)
        self.assertEqual(rest, "report render --run " + RUN2)
        self.assertIsNone(step["timeout_ms"])
        self.assertEqual(judged["data"]["counts"], {"resolved": 1, "unresolved": 1, "partial": 0, "indeterminate": 1})
        self.assertEqual(judged["data"]["dynamic_not_performed"], 1)
        first, second, third = [self.finding(fid) for fid in ids]
        smap = state_map.load()
        self.assertEqual(first["state"]["value"], "fixed")
        regression = first["last_regression"]
        self.assertEqual((regression["result"], regression["confidence"], regression["range"], regression["version_check"]), ("resolved", "firm", "static_only", None))
        self.assertEqual(regression["run_id"], RUN2)
        self.assertEqual(smap.display(first), "修正確認済み（静的のみ）")
        self.assertTrue(nsm.in_numerator(first))
        self.assertEqual((second["state"]["value"], second["last_regression"]["result"]), ("open", "unresolved"))
        self.assertEqual(smap.display(second), "未対応（再確認: 未解消）")
        self.assertEqual((third["state"]["value"], third["last_regression"]["result"]), ("fix_pending", "indeterminate"))
        self.assertIn(judge.DNP, third["last_regression"]["reasons"])
        self.assertEqual(third["last_regression"]["static_outlook"], "likely_resolved")
        self.assertFalse(nsm.in_numerator(third))
        self.assertEqual(smap.display(third), "修正確認待ち（再確認: 判定不能）")
        self.assertIn(judge.DNP, judged["reasons"])
        self.assertTrue(any("解消の見込み" in line for line in judged["display"]))
        self.assertTrue(any("本番の環境は確認していません" in line for line in judged["display"]))
        names = [event["name"] for event in run_log.load(self.env.deps, self.env.ctx())["events"]]
        for name in (judge.EVENT_SELECTED, judge.EVENT_STATIC, judge.EVENT_VERSION, judge.EVENT_JUDGED):
            self.assertIn(name, names)
        # 判定は台帳の唯一の書き手（ledger.py）が regression の行として書いた
        rows = ledger.load(self.env.deps, self.env.ctx())["rows"]
        self.assertEqual(sorted(row["finding"]["finding_id"] for row in rows if row["op"] == "regression"), sorted(ids))

    def test_dynamic_declared_version(self):
        fid, scope_doc, _fixed = self.config_retest()
        static = self.call("static")
        self.assertEqual(static["data"]["dynamic_requests"], 1)
        with open(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE), encoding="utf-8") as handle:
            requests_doc = json.load(handle)
        self.assertEqual((requests_doc["schema"], requests_doc["run_id"], requests_doc["env_id"]), (judge.DYNAMIC_REQUESTS_SCHEMA, RUN2, "e1"))
        self.assertRegex(requests_doc["nonce"], "^[0-9a-f]{32}$")
        self.assertEqual(
            requests_doc["requests"],
            [
                {
                    "kind": "check",
                    "finding_id": fid,
                    "method": "GET",
                    "url": "http://127.0.0.1:8080/",
                    "check_class": "DYN-P-HEADERS",
                    "derive": "frame_protection",
                    "route": "/",
                    "param": None,
                    "hint_run_id": support.RUN,
                    "observe_name": None,
                }
            ],
        )
        plan = self.make_plan(scope_doc)
        self.assertEqual([item["finding_id"] for item in plan["dynamic"]["requests"]], [fid])
        self.probe(plan, {fid: dict(OK)})
        version = self.call("version")
        self.assertEqual((version["data"]["value"], version["data"]["detail"]), ("declared", "no_version_source"))
        self.call("judge")
        finding = self.finding(fid)
        regression = finding["last_regression"]
        self.assertEqual(finding["state"]["value"], "fixed")
        self.assertEqual((regression["result"], regression["confidence"], regression["range"], regression["version_check"]), ("resolved", "firm", "local", "declared"))
        self.assertEqual(state_map.load().display(finding), "修正確認済み（検証環境・修正を含む版かは未確認）")
        self.assertFalse(nsm.in_numerator(finding))

    def test_dynamic_verified_version(self):
        # LD-97 の (2): 偽の git（FakeRepo）に答えさせるため、対象に有効な形の .git の目印を置く
        git_marker.make(self.env.target)
        fid, scope_doc, fixed = self.config_retest(version_source=HEADER_SOURCE)
        repo = judge_support.FakeRepo({"head": "H", "commits": {"P": [], "H": ["P"]}}, index={"conf/nginx.conf": judge.blob_oid(fixed, 40)})
        deps = self.env.deps.replace(git=repo)
        self.call("static", deps)
        with open(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE), encoding="utf-8") as handle:
            first = json.load(handle)["requests"][0]
        # 版の識別子を取る要求を先頭に置く（LD-55 の (2)。finding_id なし。plan.py が kind=version を通す）
        self.assertEqual((first["kind"], first["finding_id"], first["check_class"], first["derive"]), ("version", None, "VERSION", "version_id"))
        plan = self.make_plan(scope_doc)
        # 計画でも版の要求は指摘の要求の前（所有確認の無い local では先頭）で、版の識別子は版の要求の導出値だけが持つ
        self.assertEqual([(item["finding_id"], item["check_class"]) for item in plan["dynamic"]["requests"]][0], (None, plan_mod.VERSION_CLASS))
        self.probe(plan, {fid: OK}, version_id=repo.oid("H"))
        version = self.call("version", deps)
        self.assertEqual((version["data"]["value"], version["data"]["detail"]), ("verified", "same"))
        self.call("judge", deps)
        finding = self.finding(fid)
        regression = finding["last_regression"]
        self.assertEqual((regression["result"], regression["confidence"], regression["range"], regression["version_check"]), ("resolved", "confirmed", "local", "verified"))
        self.assertEqual(state_map.load().display(finding), "修正確認済み（検証環境）")
        self.assertTrue(nsm.in_numerator(finding))

    def test_dynamic_pre_fix_version_is_indeterminate(self):
        """配備が修正前のコミットを返す（AC-15）: 非再現でも解消にせず判定不能（VERSION_UNVERIFIED）"""
        git_marker.make(self.env.target)
        fid, scope_doc, fixed = self.config_retest(version_source=HEADER_SOURCE)
        repo = judge_support.FakeRepo({"head": "H", "commits": {"P": [], "H": ["P"]}}, index={"conf/nginx.conf": judge.blob_oid(fixed, 40)})
        deps = self.env.deps.replace(git=repo)
        self.call("static", deps)
        plan = self.make_plan(scope_doc)
        self.probe(plan, {fid: OK}, version_id=repo.oid("P"))
        version = self.call("version", deps)
        self.assertEqual((version["data"]["value"], version["data"]["detail"]), ("unverifiable", "not_contained"))
        self.assertIn("VERSION_UNVERIFIED", version["reasons"])
        self.call("judge", deps)
        finding = self.finding(fid)
        regression = finding["last_regression"]
        self.assertEqual((finding["state"]["value"], regression["result"]), ("fix_pending", "indeterminate"))
        self.assertEqual(regression["reasons"], ["VERSION_UNVERIFIED", judge.DNP])
        self.assertEqual(regression["version_check"], "unverifiable")

    def test_probe_net_observations_do_not_confirm(self):
        """probe_net の導出値（観察の値だけ。verdict が無い）は再現も非再現も示さない: 元が再現済みなら判定不能のまま。
        接続できないアドレスの後に送り直した要求は、最後の試行の結果を使う"""
        fid, scope_doc, _fixed = self.config_retest()
        self.call("static")
        plan = self.make_plan(scope_doc)
        ctx = self.env.ctx()
        item = plan["dynamic"]["requests"][0]
        run_log.append_intent(self.env.deps, ctx, item["plan_item_id"], "q0001", "GET", item["url"], "127.0.0.2")
        run_log.append_result(self.env.deps, ctx, "q0001", None, 3, derived=None, error="connect")
        run_log.append_intent(self.env.deps, ctx, item["plan_item_id"], "q0002", "GET", item["url"], "127.0.0.1")
        observed = {
            "kind": "headers",
            "bytes": 120,
            "truncated": False,
            "content_type": "text/html",
            "security": {"x-frame-options": {"present": True, "value": "sameorigin"}},
            "edge": {"block": [], "markers": []},
        }
        run_log.append_result(self.env.deps, ctx, "q0002", 200, 11, derived=observed, error=None)
        self.call("version")
        self.call("judge")
        regression = self.finding(fid)["last_regression"]
        self.assertEqual((regression["result"], regression["reasons"]), ("indeterminate", [judge.DNP]))
        self.assertNotIn("ENV_UNREACHABLE", regression["reasons"])

    def hinted_retest(self, app_after, spec=None):
        """能動の手掛かりを持つ指摘（既定はエラー表示）を直して B24 まで進める（app_after は retest の時点の src/app.py）"""
        before = self.write({"src/db.py": "db", "src/settings.py": "settings", "src/app.py": APP})
        ids = self.seed([dict(spec or ERROR_SPEC)], before)
        self.retest()
        scope_doc = self.save_scope()
        self.env.write_target("src/db.py", lines(DB_FIXED))
        self.env.write_target("src/settings.py", lines(SETTINGS_FIXED))
        self.env.write_target("src/app.py", lines(app_after))
        static = self.call("static")
        with open(self.tmp_path(judge.STATIC_FILE), encoding="utf-8") as handle:
            item = json.load(handle)["findings"][0]
        return ids[0], scope_doc, static, item

    def test_active_hint_with_the_same_basis_makes_requests(self):
        """根拠のファイルが記録の時点と同じなら、能動の要求（エラー表示の確認の 1 件）を作り、手掛かりの監査の run_id を入れる"""
        fid, _scope_doc, static, item = self.hinted_retest(APP)
        self.assertEqual((item["dynamic_skip"], len(item["requests"])), (None, 1))
        self.assertEqual(set(request["hint_run_id"] for request in item["requests"]), {support.RUN})
        self.assertEqual([request["check_class"] for request in item["requests"]], ["DYN-A-ERROR"])
        self.assertEqual(static["data"]["dynamic_requests"], 1)

    def test_active_hint_is_not_used_when_the_basis_changed(self):
        """根拠のファイルが監査の後に変わった手掛かりから能動の要求を作らない（LD-59 の (1)。静的の再検査で閉じる）。
        元が再現済みの指摘は判定不能で、原因の理由コードは REMATCH_FAILED"""
        fid, _scope_doc, static, item = self.hinted_retest(APP + ["# 変更"])
        self.assertEqual((item["dynamic_skip"], item["requests"]), ("hint_stale", []))
        self.assertFalse(os.path.exists(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE)))
        self.assertIn("REMATCH_FAILED", static["reasons"])
        self.call("version")
        self.call("judge")
        regression = self.finding(fid)["last_regression"]
        self.assertEqual(regression["result"], "indeterminate")
        self.assertEqual(set(regression["reasons"]), {"REMATCH_FAILED", judge.DNP})

    def test_active_hint_needs_a_verified_finding(self):
        """finding-verifier が needs_human にした指摘と、seed の外で確かめていない指摘には能動の要求を作らない（LD-59 の (3)）"""
        for name, spec, skip in (
            ("needs_human", dict(ERROR_SPEC, verified=False, needs_human=True), "needs_human"),
            ("unverified", dict(ERROR_SPEC, verified=False), "unverified"),
        ):
            with self.subTest(name=name):
                self.env.close()
                self.env = support.Env()
                _fid, _scope_doc, _static, item = self.hinted_retest(APP, spec=spec)
                self.assertEqual((item["dynamic_skip"], item["requests"]), (skip, []))

    def test_sql_injection_finding_makes_no_dynamic_requests(self):
        """SQL 注入の指摘に残ったエラー表示の手掛かりからは要求を作らず、直した後のコードの静的な再検査だけで判定する
        （DYN-A-ERROR は SQL 注入の観点を扱わない。LD-134 の (2)・U27）"""
        fid, _scope_doc, static, item = self.hinted_retest(APP, spec=SQLI_HINT_SPEC)
        self.assertEqual((item["dynamic_skip"], item["requests"]), (None, []))
        self.assertEqual(static["data"]["dynamic_requests"], 0)
        self.assertFalse(os.path.exists(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE)))
        self.call("version")
        self.call("judge")
        regression = self.finding(fid)["last_regression"]
        self.assertEqual((regression["result"], regression["range"], regression["reasons"]), ("resolved", "static_only", []))

    def test_expired_env_is_not_used_after_re_registration(self):
        """回答の期限が切れた環境は B24 が選ばない（LD-58 の (3)）。期限切れの後の再登録で足した環境を使い、計画（B14）も
        その環境で作る。期限内の環境が無ければ要求を作らない（retest の B07 が環境の登録を求める）"""
        fid, scope_doc, _fixed = self.config_retest()
        state = self.state()
        loc = scope_common.location(self.env.deps, state)
        today = scope_common.today(self.env.deps)
        scope_doc["environments"][0]["answers_valid_until"] = (today - timedelta(days=1)).isoformat()
        scope_guard.save_scope(self.env.deps, loc, scope_doc, RUN2)
        self.call("static")
        self.assertFalse(os.path.exists(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE)))
        scope_doc["environments"].append(scope_testlib.env_doc("local_declared", today, env_id="e2"))
        scope_guard.save_scope(self.env.deps, loc, scope_doc, RUN2)
        static = self.call("static")
        self.assertEqual(static["data"]["env_id"], "e2")
        with open(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["env_id"], "e2")
        plan = self.make_plan(scope_doc)
        self.assertEqual(plan["dynamic"]["env_id"], "e2")
        self.assertTrue(any(item["finding_id"] == fid for item in plan["dynamic"]["requests"]))

    def test_dynamic_not_approved(self):
        fid, scope_doc, _fixed = self.config_retest()
        self.call("static")
        self.make_plan(scope_doc, approve=False)
        self.call("version")
        judged = self.call("judge")
        finding = self.finding(fid)
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("fix_pending", "indeterminate"))
        self.assertEqual(finding["last_regression"]["reasons"], ["NOT_APPROVED", judge.DNP])
        self.assertEqual(judged["reasons"], ["NOT_APPROVED", judge.DNP])

    def test_dynamic_reproduced_raises_confidence(self):
        """静的には消えても動的に再現すれば残存（未解消）。確度は再現済みに上げる（観点の retest の上限が再現済み）"""
        fid, scope_doc, _fixed = self.config_retest(origin="s")
        self.call("static")
        plan = self.make_plan(scope_doc)
        self.probe(plan, {fid: dict(OK, verdict="reproduced")})
        self.call("version")
        judged = self.call("judge")
        finding = self.finding(fid)
        self.assertEqual((finding["state"]["value"], finding["last_regression"]["result"]), ("open", "unresolved"))
        self.assertEqual(finding["confidence"]["level"], "confirmed")
        self.assertEqual(finding["confidence"]["history"][-1]["reason"], "dynamic_reproduced")
        self.assertEqual(finding["last_regression"]["range"], "local")
        events = [event for event in run_log.load(self.env.deps, self.env.ctx())["events"] if event["name"] == judge.EVENT_JUDGED]
        self.assertEqual(events[-1]["results"][0]["notes"], ["static_dynamic_mismatch"])
        self.assertEqual(judged["data"]["counts"]["unresolved"], 1)

    def test_variants_for_retest_without_arguments(self):
        """引数の無い retest は動的な再確認の対象の変種を 2 つまで作り、計画が変種を持つ。変種を承認したら外の指摘は NOT_APPROVED"""
        before = self.write({"conf/nginx.conf": NGINX, "conf/site.conf": NGINX})
        ids = self.seed([dict(CONFIG_SPEC), dict(CONFIG_SPEC, path="conf/site.conf", level="medium")], before)
        self.retest()
        scope_doc = self.save_scope()
        self.call("static")
        with open(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE), encoding="utf-8") as handle:
            variants = json.load(handle)["variants"]
        self.assertEqual(variants, [{"label": "未解消のすべて", "finding_ids": sorted(ids)}, {"label": "重大度が High 以上の指摘だけ", "finding_ids": [ids[0]]}])
        plan = self.make_plan(scope_doc, variant=1)
        self.assertEqual(len(plan["variants"]), 2)
        self.probe(plan, {ids[0]: dict(OK, verdict="reproduced")})
        self.call("version")
        self.call("judge")
        self.assertEqual(self.finding(ids[0])["last_regression"]["result"], "unresolved")
        # 変種の外の指摘は承認が無い（動的は未実施）。元が静的なので静的の再検査で判定する（変更なし → 未解消）
        other = self.finding(ids[1])
        self.assertEqual(other["last_regression"]["result"], "unresolved")
        self.assertEqual(other["last_regression"]["range"], "static_only")

    def test_listed_in_kev_is_in_the_high_variant(self):
        """「重大度が High 以上の指摘だけ」の変種は、報告書と同じ重大度で選ぶ（KEV に載った依存は、照会元の区分が Medium でも入る）"""

        def finding(level, confidence, listed):
            return {"severity": {"level": level}, "confidence": {"level": confidence}, "source": {"kev": {"listed": listed}}}

        findings = {"a": finding("medium", "firm", True), "b": finding("medium", "tentative", True), "c": finding("medium", "firm", False), "d": finding("high", "firm", None)}
        variants = judge._variants("open", {}, [{"finding_id": fid} for fid in sorted(findings)], findings)
        self.assertEqual(variants[1], {"label": "重大度が High 以上の指摘だけ", "finding_ids": ["a", "b", "d"]})

    def test_arguments_make_no_variants(self):
        before = self.write({"conf/nginx.conf": NGINX, "conf/site.conf": NGINX})
        ids = self.seed([dict(CONFIG_SPEC), dict(CONFIG_SPEC, path="conf/site.conf", level="medium")], before)
        self.retest(args={"finding_ids": ids, "report_id": None})
        self.save_scope()
        self.call("static")
        with open(self.tmp_path(judge.DYNAMIC_REQUESTS_FILE), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["variants"], [])

    def test_suspect_is_candidate(self):
        before = self.write({"src/db.py": "db"})
        ids = self.seed([{"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01", "needs_human": True}], before)
        self.retest()
        self.env.write_target("src/db.py", lines(DB_FIXED))
        self.call("static")
        self.call("version")
        judged = self.call("judge")
        self.assertEqual(judged["data"]["candidates"], ids)
        finding = self.finding(ids[0])
        self.assertEqual((finding["state"]["value"], finding["last_regression"]), ("fix_pending", None))
        self.assertTrue(any("誤検知候補" in line for line in judged["display"]))

    def test_malicious_package_is_judged(self):
        """悪性と報告された部品は、検証の AI が人の確認に回していても判定する（根拠は名前と版の一致で、スクリプトが確かめている）。勧告の指摘は候補のまま"""
        before = self.write({"requirements.txt": ["telnyx==4.87.1", "requests==2.19.0"]})
        given = {"kind": "advisory", "path": "requirements.txt", "ecosystem": "PyPI", "needs_human": True}
        blank = {"withdrawn": False, "cvss": [], "kev": None, "epss": None, "fetched_at": None, "aliases": []}
        ids = self.seed([
            dict(given, name="telnyx", version="4.87.1", advisory_id="CMP-20", source=dict(blank, data_source="compromised")),
            dict(given, name="requests", version="2.19.0", source=dict(blank, data_source="osv")),
        ], before)
        self.retest()
        self.call("static")
        self.call("version")
        self.assertEqual(self.call("judge")["data"]["candidates"], ids[1:])
        self.assertEqual([(self.finding(fid)["state"]["value"], (self.finding(fid)["last_regression"] or {}).get("result")) for fid in ids], [("open", "unresolved"), ("fix_pending", None)])

    def test_changed_state_is_skipped(self):
        """B24 の後に受容に変わった指摘（付録 D の 4 の 21 行）は判定の対象外。台帳の状態を変えない"""
        before = self.write({"src/db.py": "db", "Dockerfile": "docker"})
        ids = self.seed(
            [
                {"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"},
                {"kind": "quote", "path": "Dockerfile", "lines": [2, 2], "rule": "SEED-CFG-DOCKER-USER", "viewpoint": "VP-CFG-03", "area": "config"},
            ],
            before,
        )
        self.retest()
        self.call("static")
        current = self.finding(ids[1])
        now = jsonio.iso_utc(self.env.clock.now())
        opened = copy.deepcopy(current)
        opened["state"] = {"value": "open", "since": now, "history": current["state"]["history"] + [{"value": "open", "at": now, "run_id": RUN2, "by": "redetect"}]}
        accepted = copy.deepcopy(opened)
        accepted["state"] = {"value": "accepted", "since": now, "history": opened["state"]["history"] + [{"value": "accepted", "at": now, "run_id": RUN2, "by": "acceptance"}]}
        accepted["suppression"] = {
            "kind": "accepted",
            "reason": "コンテナは root で動かす前提（試験）",
            "approver_role": "開発の責任者",
            "expires": "2027-01-31",
            "fingerprint": current["fingerprint"],
            "source_sha256": "e" * 64,
            "confirmed_at": now,
        }
        ledger.commit(self.env.deps, self.env.ctx(), lambda findings: [("transition", opened), ("suppress", accepted)])
        self.call("version")
        judged = self.call("judge")
        self.assertEqual(judged["data"]["skipped"], [{"finding_id": ids[1], "reason": "accepted"}])
        self.assertTrue(any("受容済み（対象外） 1 件" in line for line in judged["display"]))
        self.assertEqual((self.finding(ids[1])["state"]["value"], self.finding(ids[1])["last_regression"]), ("accepted", None))
        self.assertEqual(self.finding(ids[0])["last_regression"]["result"], "unresolved")

    def test_zero_elements_are_not_written(self):
        """要素が 0 件（検出条件の種類が分からない。台帳の形では quote と advisory だけなので再検査の側で作る）は取り込まない"""
        before = self.write({"src/db.py": "db"})
        ids = self.seed([{"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"}], before)
        self.retest()
        with mock.patch.object(judge, "recheck_finding", lambda session, finding: []):
            self.call("static")
        self.call("version")
        judged = self.call("judge")
        self.assertEqual(judged["data"]["rejected"], ids)
        finding = self.finding(ids[0])
        self.assertEqual((finding["state"]["value"], finding["last_regression"]), ("fix_pending", None))

    def test_through_dispatch(self):
        before = self.write({"src/db.py": "db"})
        self.seed([{"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"}], before)
        self.retest()
        for verb in ("static", "version", "judge"):
            code, envelope = support.call_main(dispatch.main, ["retest", verb, "--run", RUN2], self.env.deps)
            self.assertEqual((code, envelope["cmd"]), (0, "retest " + verb))


class ProbeResults(Base):
    """probe の結果のファイル（probe-results.json）の、送らなかった要求の理由コード（judge.not_sent_codes）。ファイルは実行記録の
    probe_results の SHA-256 と照合したものだけを使い、一致しなければ検査不能（12）。送った要求の判定は実行記録の result で決める"""

    def unsent(self, request, code, skip="destination"):
        """probe_net の要求ごとの記録（_record）の形の、送らなかった 1 件"""
        return {
            "plan_item_id": request["plan_item_id"],
            "finding_id": request["finding_id"],
            "check_class": request["check_class"],
            "method": request["method"],
            "url_redacted": request["url"],
            "derive": "headers",
            "sent": False,
            "attempts": 0,
            "status": None,
            "elapsed_ms": None,
            "error": None,
            "skip": skip,
            "code": code,
            "detail": None,
            "derived": None,
        }

    def write_results(self, items, run_id=RUN2, logged=True):
        """probe の結果のファイルと、そのハッシュを残す実行記録の event（probe_net.write_results と同じ形）。パスを返す"""
        doc = {"schema": probe_pkg.RESULTS_SCHEMA, "run_id": run_id, "performed": True, "items": items}
        data = (json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        loc = scope_common.location(self.env.deps, self.state())
        path = loc.path(scope_common.run_rel(RUN2, judge.PROBE_RESULTS_NAME))
        with open(path, "wb") as handle:
            handle.write(data)
        if logged:
            run_log.append_event(self.env.deps, self.env.ctx(), judge.PROBE_RESULTS_EVENT, {"sha256": jsonio.sha256_hex(data), "items": len(items), "performed": True})
        return path

    def unsent_retest(self, code, stop=None, extra=(), **kwargs):
        """元が再現済みの設定の指摘の要求を、probe が送らずに終えた retest（B23 まで）。(指摘, 結果のファイル)"""
        fid, scope_doc, _fixed = self.config_retest()
        self.call("static")
        plan = self.make_plan(scope_doc)
        request = plan["dynamic"]["requests"][0]
        if stop:
            run_log.append_stop(self.env.deps, self.env.ctx(), stop)
        path = self.write_results([self.unsent(request, code)] + [dict(self.unsent(request, other), plan_item_id=item_id) for item_id, other in extra], **kwargs)
        self.call("version")
        return fid, path

    def raised_judge(self):
        with self.assertRaises(BBError) as caught:
            support.call_main(judge.main, ["retest", "judge", "--run", RUN2], self.env.deps)
        return caught.exception.exit_code

    def test_unsent_reason_is_the_probe_code(self):
        fid, _path = self.unsent_retest("OUT_OF_SCOPE")
        judged = self.call("judge")
        finding = self.finding(fid)
        regression = finding["last_regression"]
        self.assertEqual((finding["state"]["value"], regression["result"]), ("fix_pending", "indeterminate"))
        self.assertEqual(regression["reasons"], ["OUT_OF_SCOPE", judge.DNP])
        self.assertEqual(regression["static_outlook"], "likely_resolved")
        self.assertIn("OUT_OF_SCOPE", judged["reasons"])
        self.assertFalse(nsm.in_numerator(finding))

    def test_breaker_stops_before_sending(self):
        """遮断器の作動で送らなかった（probe の符号 BREAKER_TRIPPED と実行記録の stop を重ねても 1 つ）。遮断の署名なら EDGE_PRESENT も"""
        for stop, expected in (("breaker_5xx", [judge.DNP, "BREAKER_TRIPPED"]), ("breaker_edge", [judge.DNP, "EDGE_PRESENT", "BREAKER_TRIPPED"]), ("other_party_data", [judge.DNP, "BREAKER_TRIPPED"])):
            with self.subTest(stop=stop):
                self.env.close()
                self.env = support.Env()
                fid, _path = self.unsent_retest("BREAKER_TRIPPED", stop=stop)
                self.call("judge")
                self.assertEqual(self.finding(fid)["last_regression"]["reasons"], expected)

    def test_codes_outside_the_release_and_other_items_are_not_used(self):
        """後の版の符号（PERMISSION_MODE は 0.2.0）・一覧に無い符号は使わない。ほかの要求の記録の符号を混ぜない"""
        fid, _path = self.unsent_retest("PERMISSION_MODE", extra=[("i0099", "OUT_OF_SCOPE"), ("i0098", "NOT_A_CODE")])
        self.call("judge")
        self.assertEqual(self.finding(fid)["last_regression"]["reasons"], [judge.DNP])

    def test_results_without_the_log_event_are_not_read(self):
        """実行記録に probe_results が無ければ結果のファイルを読まない（照合できないものを使わない）"""
        fid, _path = self.unsent_retest("OUT_OF_SCOPE", logged=False)
        self.call("judge")
        self.assertEqual(self.finding(fid)["last_regression"]["reasons"], [judge.DNP])

    def test_results_that_do_not_match_the_log_are_uncheckable(self):
        cases = ("tampered", "other_run", "missing")
        for case in cases:
            with self.subTest(case=case):
                self.env.close()
                self.env = support.Env()
                fid, path = self.unsent_retest("OUT_OF_SCOPE", run_id=support.RUN3 if case == "other_run" else RUN2)
                if case == "tampered":
                    with open(path, "rb") as handle:
                        data = handle.read()
                    with open(path, "wb") as handle:
                        handle.write(data.replace(b"OUT_OF_SCOPE", b"NOT_APPROVED"))
                elif case == "missing":
                    os.remove(path)
                self.assertEqual(self.raised_judge(), 12)
                self.assertIsNone(self.finding(fid)["last_regression"])


class JudgeErrors(Base):
    def setUp(self):
        Base.setUp(self)
        before = self.write({"src/db.py": "db"})
        self.ids = self.seed([{"kind": "quote", "path": "src/db.py", "lines": [7, 7], "rule": "SEED-PY-SQLI-01", "viewpoint": "VP-ASW-01"}], before)

    def raised(self, verb, deps=None):
        with self.assertRaises(BBError) as caught:
            support.call_main(judge.main, ["retest", verb, "--run", RUN2], deps or self.env.deps)
        return caught.exception.exit_code

    def test_audit_mode_is_usage_error(self):
        self.env.start_run(RUN2, mode="audit")
        self.assertEqual(self.raised("static"), 2)

    def test_unknown_verb_is_usage_error(self):
        self.retest()
        with self.assertRaises(BBError) as caught:
            support.call_main(judge.main, ["retest", "bogus", "--run", RUN2], self.env.deps)
        self.assertEqual(caught.exception.exit_code, 2)

    def test_static_before_select(self):
        self.env.start_run(RUN2, mode="retest", args={"finding_ids": [], "report_id": None})
        self.assertEqual(self.raised("static"), 1)

    def test_judge_before_static(self):
        self.retest()
        self.assertEqual(self.raised("judge"), 1)
        self.assertEqual(self.raised("version"), 1)

    def test_tampered_static_record_is_uncheckable(self):
        self.retest()
        self.call("static")
        path = self.tmp_path(judge.STATIC_FILE)
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
        doc["findings"][0]["elements"][0]["static"] = "V"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)
        self.assertEqual(self.raised("judge"), 12)
        self.assertIsNone(self.finding(self.ids[0])["last_regression"])

    def test_broken_ledger_is_uncheckable(self):
        self.retest()
        self.call("static")
        with open(self.env.ledger_path(), "ab") as handle:
            handle.write(b'{"seq": 99}\n')
        self.assertEqual(self.raised("judge"), 12)


if __name__ == "__main__":
    unittest.main()
