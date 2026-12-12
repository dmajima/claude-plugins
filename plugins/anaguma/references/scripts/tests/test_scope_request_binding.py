# 送る値の束縛（B14 plan make。対になる送信路の試験は test_probe_request_shape.py）
# - B24 が実行記録の retest_static に残した tmp/dynamic-requests.json の SHA-256 と一致したときだけ要求を読む（B24 を飛ばして置いた
#   要求・B24 の後に差し替えた要求・別の実行の要求は読まず、動的確認を実施しない）
# - 要求の形の不変条件: 受動と版の要求はクエリなしの正規の URL（版は環境の version_source から作った URL）、能動の要求は param が
#   ちょうど 1 つで、値が B24 の値（目印 bb + 16 桁の 16 進から作った値）を百分率符号化した形。外れた要求は計画に入れない（OUT_OF_SCOPE）
# - 正の側: 形に合う要求は今までどおり計画に入る（B24 からの流れは test_ledger_judge_flow.py と L2 の試験）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import test_scope_flow as flow  # noqa: E402
from ledger import ledger  # noqa: E402
from scope import ask  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
BASE = "http://127.0.0.1:8080"
UNBOUND_TEXT = "静的の再検査（retest static）の記録と一致しない"


class Base(flow.Base):
    mode = "retest"

    def setUp(self):
        flow.Base.setUp(self)
        self.asset(1)
        self.home.write_inbox("env-url.txt", BASE + "/")
        flow.record(self.home, "env", "env-url.txt")
        key = self.home.state()["target_key"][:8]
        self.ids = ["BB-%s-%04d" % (key, number) for number in range(1, 6)]

    def doc(self, requests, run_id=RUN):
        return {"schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA, "run_id": run_id, "env_id": "e1", "requests": requests, "variants": []}

    def xss(self, number=0, query=None):
        return {"kind": "check", "finding_id": self.ids[number], "method": "GET", "check_class": "DYN-A-XSS-REFL", "derive": "reflection",
                "url": BASE + "/search?" + (query if query is not None else lib.active_query("DYN-A-XSS-REFL", "q"))}

    def headers(self, number=1, path="/"):
        return {"kind": "check", "finding_id": self.ids[number], "method": "GET", "check_class": "DYN-P-HEADERS", "derive": None,
                "url": BASE + path}

    def planned(self):
        plan_doc, _status, _loc = plan_mod.load_plan(self.home.deps, self.home.state(), RUN)
        return [(item["finding_id"], item["check_class"], item["url"]) for item in plan_doc["dynamic"]["requests"]] if plan_doc["dynamic"] else []

    def set_version_source(self, source):
        state = self.home.state()
        scope_doc, _status, loc = scope_guard.load_scope(self.home.deps, state)
        scope_doc["environments"][0]["version_source"] = source
        scope_guard.save_scope(self.home.deps, loc, scope_doc, RUN)


class Binding(Base):
    """B24 の記録との束縛（実行記録の retest_static の requests_sha256）"""

    def assert_not_planned(self, env):
        self.assertIsNone(env["data"]["dynamic"])
        self.assertIn("DYNAMIC_NOT_PERFORMED", env["reasons"])
        self.assertTrue(any(UNBOUND_TEXT in line for line in env["display"]), env["display"])

    def test_bound_requests_are_planned(self):
        self.home.write_requests(self.doc([self.xss(), self.headers()]))
        code, env = flow.plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertEqual(env["data"]["dynamic"]["count"], 2, env["display"])
        self.assertFalse(any(UNBOUND_TEXT in line for line in env["display"]))

    def test_skipping_b24_plans_nothing(self):
        # B24 を飛ばして要求のファイルだけを置いた（実行記録に retest_static が無い）
        self.home.write_requests(self.doc([self.xss(), self.headers()]), bind=False)
        code, env = flow.plan_make(self.home)
        self.assertEqual(code, 0)
        self.assert_not_planned(env)

    def test_replacing_the_file_after_b24_plans_nothing(self):
        # B24 の後に、記録と違う中身に差し替えた（要求を 1 件足した・経路を変えた）
        self.home.write_requests(self.doc([self.headers()]))
        for name, replaced in (
            ("added", self.doc([self.headers(), self.xss()])),
            ("value", self.doc([self.headers(path="/admin")])),
        ):
            with self.subTest(case=name):
                self.home.write_requests(replaced, bind=False)
                code, env = flow.plan_make(self.home)
                self.assertEqual(code, 0)
                self.assert_not_planned(env)
        # 最後の retest_static が一致すれば読む（B24 をやり直した形）
        self.home.write_requests(self.doc([self.headers()]))
        code, env = flow.plan_make(self.home)
        self.assertEqual(env["data"]["dynamic"]["count"], 1, env["display"])

    def test_other_run_is_not_read(self):
        self.home.write_requests(self.doc([self.headers()], run_id="r20261123T030000Z-0000beef"))
        code, env = flow.plan_make(self.home)
        self.assertEqual(code, 0)
        self.assert_not_planned(env)

    def test_b24_records_the_digest(self):
        """B24（ledger/judge.py）は retest_static に requests_sha256 を残し、event の名前は計画が読む名前と同じ"""
        from ledger import judge

        self.assertEqual(judge.EVENT_STATIC, plan_mod.STATIC_EVENT)
        self.assertEqual(plan_mod.STATIC_EVENT, lib.STATIC_EVENT)
        self.assertEqual(plan_mod.DYNAMIC_REQUESTS_FILE, lib.REQUESTS_FILE)


class Shapes(Base):
    """要求の形の不変条件（計画の段。受動・版はクエリなしの正規の URL、能動は param 1 つで値が B24 の形）"""

    def plan_rows(self, rows):
        self.home.write_requests(self.doc([row for _name, row in rows]))
        code, env = flow.plan_make(self.home)
        self.assertEqual(code, 0)
        return env

    def test_tampered_shapes_are_not_planned(self):
        valid_xss = self.xss(0)
        rejected = [
            # 受動の要求にクエリを足した（値を送る経路にしない）
            ("passive_query", self.headers(1, "/?id=1")),
            ("passive_query_marker", self.headers(1, "/?q=" + lib.active_value("DYN-A-ERROR"))),
            # 能動の要求の値が B24 の形でない（SQL 注入の値・目印の無い値・目印の後ろに足した値・小文字の符号化・param 2 つ・param なし）
            ("active_sqli", self.xss(2, "q=1%27%20OR%20%271%27%3D%271")),
            ("active_no_marker", self.xss(2, "q=hello")),
            ("active_suffix", self.xss(2, "q=" + lib.active_value("DYN-A-XSS-REFL") + "%27")),
            ("active_lower_hex", self.xss(2, "q=" + lib.active_value("DYN-A-XSS-REFL").lower())),
            ("active_two_params", self.xss(2, lib.active_query("DYN-A-XSS-REFL", "q") + "&page=2")),
            ("active_other_class_value", self.xss(2, lib.active_query("DYN-A-ERROR", "q"))),
            ("active_bad_name", self.xss(2, "q%3B=" + lib.active_value("DYN-A-XSS-REFL"))),
        ]
        env = self.plan_rows([("valid", valid_xss)] + rejected)
        self.assertEqual(self.planned(), [(valid_xss["finding_id"], "DYN-A-XSS-REFL", valid_xss["url"])], env["display"])
        self.assertEqual(env["data"]["excluded"], len(rejected))
        self.assertIn("OUT_OF_SCOPE", env["reasons"])

    def test_each_shape_alone(self):
        # 1 件ずつでも同じく外れる（ほかの要求の有無に頼らない）
        for name, row, expected in (
            ("passive_query", self.headers(1, "/?id=1"), "query"),
            ("active_value", self.xss(2, "q=hello"), "value"),
            ("active_params", self.xss(2, "q=1&r=2"), "param"),
            ("fragment", dict(self.headers(1), url=BASE + "/#x"), "url"),
        ):
            with self.subTest(case=name):
                env_doc = scope_guard.env_by_id(scope_guard.load_scope(self.home.deps, self.home.state())[0], "e1")
                kind = "active" if row["check_class"].startswith("DYN-A-") else "passive"
                self.assertEqual(plan_mod.request_shape_problem(row, env_doc, kind), expected)

    def test_valid_active_shapes_of_every_class(self):
        # B24 の 4 つの能動のクラスの値（ヘッダ注入は値の中の符号化した改行を含む）は形に合い、計画に入る
        rows = []
        for number, class_id in enumerate(("DYN-A-XSS-REFL", "DYN-A-REDIRECT", "DYN-A-HDRINJ", "DYN-A-ERROR")):
            rows.append((class_id, {"kind": "check", "finding_id": self.ids[number], "method": "GET", "check_class": class_id, "derive": None,
                                    "url": BASE + "/p%d?" % number + lib.active_query(class_id, "v")}))
        env = self.plan_rows(rows)
        self.assertEqual(sorted(item[1] for item in self.planned()), sorted(class_id for class_id, _row in rows), env["display"])
        self.assertEqual(env["data"]["excluded"], 0)

    def test_version_request_must_be_the_version_source_url(self):
        self.set_version_source({"kind": "path", "name": "/version.txt", "pattern": "^(.+)$"})
        version = {"kind": "version", "finding_id": None, "method": "GET", "check_class": "VERSION", "derive": "version_id", "url": BASE + "/version.txt"}
        for name, url, kept in (
            ("same", BASE + "/version.txt", True),
            ("other_path", BASE + "/info", False),
            ("query", BASE + "/version.txt?x=1", False),
            ("root", BASE + "/", False),
        ):
            with self.subTest(case=name):
                env = self.plan_rows([("version", dict(version, url=url)), ("headers", self.headers(1))])
                found = [item for item in self.planned() if item[1] == "VERSION"]
                self.assertEqual(found, [(None, "VERSION", url)] if kept else [], env["display"])
                self.assertEqual(env["data"]["excluded"], 0 if kept else 1)

    def test_route_and_param_patterns_match_the_ledger(self):
        # 版の経路と能動の param の名前の形は、台帳（ledger.py）の手掛かりの形と同じ（scope は ledger を import しない写し）
        self.assertEqual(plan_mod.VERSION_ROUTE, ledger.HINT_ROUTE)
        self.assertEqual(plan_mod._PARAM_NAME.pattern, ledger.HINT_PARAM)


class AllowedActions(unittest.TestCase):
    def test_version_is_an_allowed_action(self):
        # 検証環境の承諾の記録の許可された行為に、版の識別子を取る要求（VERSION）を入れる（probe は版の要求にもこの一覧を当てる）
        self.assertIn(plan_mod.VERSION_CLASS, ask._allowed_actions("staging"))
        self.assertIn(plan_mod.VERSION_CLASS, ask._allowed_actions("local"))
        self.assertEqual(ask._allowed_actions("production"), [])


if __name__ == "__main__":
    unittest.main()
