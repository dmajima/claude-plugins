"""解消の確度の L2（AC-46・AC-15）。表は tables/ac46_l2_retest_confidence.json。

retest の流れ（B22 → B24 → B14 → B25・B26〔local の応答再生スタブ〕→ B23 → B27。フック未登録）で、解消の確度を確かめる:
静的 V かつ動的 V（遮断なし・配信元の応答の肯定的な証拠）で版が確認済み = CONFIRMED、版が申告のみ = FIRM（CONFIRMED にしない）、
元が静的のみで静的 V = FIRM（動的の非再現を証拠にしない）、遮断の兆候 = 判定不能（DYNAMIC_NOT_PERFORMED・静的所見は解消の見込み）、
修正を含まない版 = 判定不能（動的は使わない）。
- 対象は経路の定義（web.py。手掛かりの根拠）と応答を作る関数（render_<経路>.py。指摘の所在）を分けた合成のコード。修正は
  render の側だけをコミットする（根拠のファイルのハッシュが変わらないので、B24 は能動の要求を作る。LD-59 の (1)）
- 元が動的確認済み（origin d）の指摘は、1 回目の retest でスタブに反射させて再現済みにする。2 回目の retest は指摘ごとに
  ID の引数で回す
- 版の取り方（version_source）は、1 回目の retest の環境の登録の入力（宛先の雛形の「版の取り方」の行。LD-70）で登録し、
  登録簿の範囲に入ったことを確かめる。2 回目の retest では行ごとに版の取り方の有無が違うので、B22 の前に試験が範囲の
  環境の version_source を save_scope で切り替える（登録簿と一致する形）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
import urllib.parse

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from scope import scope_guard  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

TABLE = "ac46_l2_retest_confidence.json"
# 経路 → 入力の名前（合成のコード。値は B24 が実行の nonce から作る）
ROUTES = (("search", "q"), ("items", "name"), ("lookup", "key"), ("detail", "ref"), ("notes", "tag"))
RENDER = 'def page(value):\n    return "<p>" + value + "</p>"\n'
RENDER_FIXED = 'from markupsafe import escape\n\n\ndef page(value):\n    return "<p>" + str(escape(value)) + "</p>"\n'
QUOTE = 'return "<p>" + value + "</p>"'
VERSION_HEADER = "X-App-Version"
VERSION_SOURCE = {"kind": "header", "name": VERSION_HEADER, "pattern": "^([0-9a-f]{40})$"}
# 登録した版の取り方（ヘッダの名前は小文字にそろえて記録される）
REGISTERED_SOURCE = dict(VERSION_SOURCE, name=VERSION_HEADER.lower())


def web_py():
    lines = ["from flask import Flask, request"]
    lines += ["from render_%s import page as %s_page" % (route, route) for route, _param in ROUTES]
    lines += ["", "app = Flask(__name__)", ""]
    for route, param in ROUTES:
        lines += ["", '@app.route("/%s")' % route, "def %s():" % route, '    %s = request.args.get("%s", "")' % (param, param), "    return %s_page(%s)" % (route, param)]
    return "\n".join(lines) + "\n"


def evidence(route, param):
    return '@app.route("/%s")\ndef %s():\n    %s = request.args.get("%s", "")' % (route, route, param, param)


def target_files():
    files = {"web.py": web_py()}
    for route, _param in ROUTES:
        files["render_%s.py" % route] = RENDER
    return files


def agent(flow, packet, packet_doc):
    """静的の packet で、render_<経路>.py の反射型 XSS を手掛かり（根拠は web.py の経路の定義）つきで返す"""
    paths_shown = packet_doc.get("paths") or []
    if packet_doc.get("area") == "static" and "VP-ASW-05" in (packet_doc.get("viewpoint_ids") or []) and "web.py" in paths_shown:
        items = []
        for route, param in ROUTES:
            rel = "render_%s.py" % route
            if rel in paths_shown:
                hint = {"class_id": "DYN-A-XSS-REFL", "method": "GET", "route": "/" + route, "param": param,
                        "evidence": {"path": "web.py", "quote": evidence(route, param)}}
                items.append(l2lib.finding_item("VP-ASW-05", rel, QUOTE, dynamic_hint=hint,
                                                rationale="入力がエスケープされずに応答の HTML に連結される（合成）"))
        return l2lib.agent_response(l2lib.clean_output(packet_doc, items))
    return l2lib.clean_agent(flow, packet, packet_doc)


def reflect(param):
    """入力の値をそのまま本文に返す（修正前の挙動。再現の対照）"""

    def respond(record):
        values = urllib.parse.parse_qs(record["query"]).get(param) or [""]
        return rs.ok("<p>" + values[0] + "</p>")

    return respond


def set_version_source(flow, source):
    """範囲の環境の版の取り方を書き換える（登録簿と一致する形。0.1.0 の入力に無い欄を試験が足す）"""
    doc, status, loc = scope_guard.load_scope(flow.deps, flow.state())
    if doc is None:
        raise AssertionError("範囲を読めない: %s" % status)
    for env in doc["environments"]:
        env["version_source"] = source
    scope_guard.save_scope(flow.deps, loc, doc, flow.run_id)


class ResolutionConfidence(unittest.TestCase):
    def setUp(self):
        self.base = l2lib.Flow(mode="audit", agent=agent, hook=None)
        self.addCleanup(self.base.close)
        self.base.build_target("before", extra=target_files())
        self.base.run()
        self.ids = {}
        for finding_id, finding in self.base.findings().items():
            hint = finding.get("dynamic_hint") or {}
            self.ids[hint.get("route", "").lstrip("/")] = finding_id
        self.assertEqual(sorted(self.ids), sorted(route for route, _param in ROUTES))
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>root</p>")).start()
        self.addCleanup(self.stub.stop)
        self.rows = tree_testlib.load_table(TABLE)

    def reproduce_first(self):
        """1 回目の retest: origin d の行の指摘を、スタブの反射で再現させる（確度を再現済みに上げる）"""
        params = dict(ROUTES)
        routes = [row["input"]["route"] for row in self.rows if row["input"]["origin"] == "d"]
        for route in routes:
            self.stub.set_route("/" + route, reflect(params[route]))
        # 配備の版は今の対象の HEAD（修正前。版の確認が「確認済み」でないと動的の再現を判定に使わない）
        head = self.base.sb.git(["rev-parse", "HEAD"], self.base.target).stdout.strip()
        self.stub.set_route("/", rs.ok("<p>root</p>", headers=[(VERSION_HEADER, head)]))
        # 宛先の入力に版の取り方の行（LD-70）を書いて環境を登録する
        url_input = l2lib.env_url_input(support.local_url(self.stub)) + "版の取り方: %s %s %s\n" % (
            VERSION_SOURCE["kind"], VERSION_SOURCE["name"], VERSION_SOURCE["pattern"])
        flow = support.local_retest(self.base, self.stub, args="ids=" + ",".join(self.ids[route] for route in routes),
                                    inputs={"env-url.txt": url_input})
        flow.run()
        self.assertTrue(flow.finished)
        shown = [line for envelope in flow.envelopes("ask record") for line in envelope["display"]]
        self.assertTrue(any("版の取り方を登録しました" in line for line in shown), shown)
        scope_doc, _status, _loc = scope_guard.load_scope(flow.deps, flow.last_state())
        self.assertEqual([env["version_source"] for env in scope_doc["environments"]], [REGISTERED_SOURCE])
        findings = flow.findings()
        for route in routes:
            self.assertEqual(findings[self.ids[route]]["confidence"]["level"], "confirmed", route)
        for route, _param in ROUTES:
            if route not in routes:
                self.assertNotEqual(findings[self.ids[route]]["confidence"]["level"], "confirmed", route)

    def commit_fix(self):
        """render の側だけを直してコミットする（根拠の web.py は変えない）。(修正のコミット, 修正前のコミット)"""
        target = self.base.target
        for route, _param in ROUTES:
            tree_testlib.write(os.path.join(target, "render_%s.py" % route), RENDER_FIXED)
        self.base.sb.git(["add", "-A"], target)
        self.base.sb.git(["commit", "-q", "-m", "fix: escape"], target)
        head = self.base.sb.git(["rev-parse", "HEAD"], target).stdout.strip()
        before = self.base.sb.git(["rev-parse", "HEAD~1"], target).stdout.strip()
        return head, before

    def test_ac46_confidence_rows(self):
        self.reproduce_first()
        head, before = self.commit_fix()
        for row in self.rows:
            spec = row["input"]
            with self.subTest(id=row["id"], kind=row["kind"]):
                self.stub.clear()
                deploy = {"head": head, "before_fix": before}.get(spec.get("deploy"))
                headers = [(VERSION_HEADER, deploy)] if deploy else []
                self.stub.set_route("/", rs.ok("<p>root</p>", headers=headers))
                self.stub.set_route("/" + spec["route"], rs.blocked("cloudflare") if spec["response"] == "blocked" else rs.ok("<p>escaped</p>"))
                flow = support.local_retest(self.base, self.stub, args=self.ids[spec["route"]])
                flow.run_until("retest select")
                self.assertIsNotNone(flow.paused, "retest select の前で止まらない")
                set_version_source(flow, REGISTERED_SOURCE if spec["version_source"] else None)
                flow.run()
                self.assertTrue(flow.finished)
                selected = flow.last_envelope("retest select")
                self.assertEqual(selected["exit"], 0, selected.get("display"))
                judged = flow.last_envelope("retest judge")
                self.assertIsNotNone(judged, "B27 まで進まない")
                self.assertEqual(judged["exit"], 0, judged.get("display"))
                # 能動の確認は送った（遮断の行も送ってから判定する）
                self.assertEqual(self.stub.count(path="/" + spec["route"]), 1)
                self.assertEqual(self.stub.count(path="/"), 1 if spec["version_source"] else 0)
                finding = flow.findings()[self.ids[spec["route"]]]
                regression = finding["last_regression"]
                expect = row["expect"]
                self.assertEqual(regression["run_id"], flow.run_id)
                self.assertEqual(regression["result"], expect["result"])
                self.assertEqual(regression["confidence"], expect["confidence"])
                self.assertEqual(regression["version_check"], expect["version_check"])
                self.assertEqual(regression["range"], expect["range"])
                self.assertEqual(regression["static_outlook"], expect["static_outlook"])
                self.assertEqual(finding["state"]["value"], expect["state"])
                if "reasons" in expect:
                    self.assertEqual(regression["reasons"], expect["reasons"])
                for code in expect.get("reasons_include", []):
                    self.assertIn(code, regression["reasons"])
                if expect["confidence"] != "confirmed":
                    self.assertNotEqual(regression["confidence"], "confirmed")


if __name__ == "__main__":
    unittest.main()
