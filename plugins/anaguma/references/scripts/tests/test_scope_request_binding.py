# 送る値の束縛（B14 plan make。対になる送信路の試験は test_probe_request_shape.py）
# - B24 が実行記録の retest_static に残した tmp/dynamic-requests.json の SHA-256 と一致したときだけ要求を読む（B24 を飛ばして置いた
#   要求・B24 の後に差し替えた要求・別の実行の要求は読まず、動的確認を実施しない）
# - 要求の形の不変条件: 受動と版の要求はクエリなしの正規の URL（版は環境の version_source から作った URL）、能動の要求は param が
#   ちょうど 1 つで、値が B24 の値（目印 bb + 16 桁の 16 進から作った値）を百分率符号化した形。外れた要求は計画に入れない（OUT_OF_SCOPE）
# - 受動・能動の要求の経路は、環境の base_url の経路に手掛かりの経路の形（% を含まない）を足したものだけ（束縛が破られても経路の値を
#   計画に入れない）
# - 検証環境の要求には、送信路と同じく承諾の許可された行為（allowed_actions）を当てる（外れる要求は CONSENT_SCOPE で計画に入れない）
# - 正の側: 形に合う要求は今までどおり計画に入る（B24 からの流れは test_ledger_judge_flow.py と L2 の試験）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import test_scope_flow as flow  # noqa: E402
import scope as common  # noqa: E402
from core import reasons  # noqa: E402
from ledger import ledger  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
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

    def xss(self, number=0, query=None, path="/search"):
        return {"kind": "check", "finding_id": self.ids[number], "method": "GET", "check_class": "DYN-A-XSS-REFL", "derive": "reflection",
                "url": BASE + path + "?" + (query if query is not None else lib.active_query("DYN-A-XSS-REFL", "q"))}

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
        ] + self.path_value_rows()
        env = self.plan_rows([("valid", valid_xss)] + rejected)
        self.assertEqual(self.planned(), [(valid_xss["finding_id"], "DYN-A-XSS-REFL", valid_xss["url"])], env["display"])
        self.assertEqual(env["data"]["excluded"], len(rejected))
        self.assertIn("OUT_OF_SCOPE", env["reasons"])

    def path_value_rows(self):
        """経路に値を入れた受動・能動の要求（符号化した ' " < ; 空白と、符号化しない ; ' ( ）。正規の綴りで宛先の判定は通るが、経路が
        B24 の形（base_url の経路 + 手掛かりの経路の形）でない"""
        return [
            ("passive_path_sqli", self.headers(1, "/item/1%27%20OR%20%271%27%3D%271")),
            ("passive_path_quote", self.headers(1, "/a%22b")),
            ("passive_path_tag", self.headers(1, "/a%3Cb%3E")),
            ("passive_path_semicolon", self.headers(1, "/a%3Bb")),
            ("passive_path_space", self.headers(1, "/a%20b")),
            ("passive_path_raw", self.headers(1, "/a;b='1'(2)")),
            ("active_path_value", self.xss(2, path="/search%27%20OR%201%3D1")),
            ("active_path_raw", self.xss(2, path="/s;x")),
        ]

    def test_each_shape_alone(self):
        # 1 件ずつでも同じく外れる（ほかの要求の有無に頼らない）
        for name, row, expected in (
            ("passive_query", self.headers(1, "/?id=1"), "query"),
            ("active_value", self.xss(2, "q=hello"), "value"),
            ("active_params", self.xss(2, "q=1&r=2"), "param"),
            ("fragment", dict(self.headers(1), url=BASE + "/#x"), "url"),
            ("passive_path_value", self.headers(1, "/a%27b"), "route"),
            ("active_path_value", self.xss(2, path="/s%3Cx"), "route"),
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
        self.assertEqual(plan_mod.ROUTE_MAX, ledger.HINT_ROUTE_MAX)
        self.assertEqual(plan_mod._PARAM_NAME.pattern, ledger.HINT_PARAM)

    def test_bound_but_tampered_paths_are_not_planned(self):
        # 束縛（実行記録の retest_static の requests_sha256）が破られた想定: 要求のファイルと実行記録の両方を書き換えて、経路に値を足した
        # 要求を置いても、計画に入れない（経路の形の条件。送信路の側は test_probe_request_shape.py）
        valid = self.headers(1, "/account/settings")
        rows = self.path_value_rows()
        self.home.write_requests(self.doc([valid] + [row for _name, row in rows]), bind=True)
        code, env = flow.plan_make(self.home)
        self.assertEqual(code, 0)
        self.assertFalse(any(UNBOUND_TEXT in line for line in env["display"]))
        self.assertEqual(self.planned(), [(valid["finding_id"], "DYN-P-HEADERS", valid["url"])], env["display"])
        self.assertEqual(env["data"]["excluded"], len(rows))
        self.assertIn("OUT_OF_SCOPE", env["reasons"])


class RouteShapes(unittest.TestCase):
    """受動・能動の要求の経路の形（plan_mod.route_problem。計画と送信路で同じ関数）: 環境の base_urls[0] の起点と経路の後ろに、手掛かりの
    経路の形（% を含まず、. と .. の区切りが無い）を足したものだけ。B24 の join_url が作る形は通る"""

    BASE_APP = "https://staging.example.com/app/"

    def env(self, base):
        return {"base_urls": [base]}

    def test_rows(self):
        base = self.BASE_APP
        rows = (
            ("route_root", "https://staging.example.com/app/", None),
            ("route_file", "https://staging.example.com/app/x", None),
            ("route_deep_slash", "https://staging.example.com/app/x/y/", None),
            ("route_chars", "https://staging.example.com/app/a.b~c-d_e", None),
            ("outside_base_path", "https://staging.example.com/other/x", "route"),
            ("prefix_without_boundary", "https://staging.example.com/appx/y", "route"),
            ("base_path_itself", "https://staging.example.com/app", "route"),
            ("encoded_space", "https://staging.example.com/app/x%20y", "route"),
            ("encoded_quote", "https://staging.example.com/app/x%27", "route"),
            ("encoded_double_quote", "https://staging.example.com/app/x%22", "route"),
            ("encoded_lt", "https://staging.example.com/app/%3Cx", "route"),
            ("encoded_semicolon", "https://staging.example.com/app/x%3By", "route"),
            ("encoded_letter", "https://staging.example.com/app/%61", "route"),
            ("raw_semicolon", "https://staging.example.com/app/x;y", "route"),
            ("raw_quote_paren", "https://staging.example.com/app/x'(1)", "route"),
            ("double_slash", "https://staging.example.com/app//x", "route"),
            ("other_scheme", "http://staging.example.com/app/x", "route"),
            ("other_port", "https://staging.example.com:8443/app/x", "route"),
            ("other_host", "https://other.example.com/app/x", "route"),
            ("too_long", "https://staging.example.com/app/" + "a" * plan_mod.ROUTE_MAX, "route"),
            ("not_a_url", "staging.example.com/app/x", "route"),
        )
        for name, url, expected in rows:
            with self.subTest(row=name):
                self.assertEqual(plan_mod.route_problem(url, self.env(base)), expected)
        for name, env in (("no_env", None), ("no_base", {}), ("empty_base", {"base_urls": []}), ("bad_base", {"base_urls": ["x"]})):
            with self.subTest(row=name):
                self.assertEqual(plan_mod.route_problem("https://staging.example.com/app/x", env), "route")

    def test_base_path_spelling_is_kept(self):
        # base_url の経路そのもの（利用者が登録した綴り。符号化を含んでもよい）は照らさず、その後ろの手掛かりの経路だけを照らす
        env = self.env("https://staging.example.com/my%20app/")
        self.assertIsNone(plan_mod.route_problem("https://staging.example.com/my%20app/x", env))
        self.assertEqual(plan_mod.route_problem("https://staging.example.com/my%20app/x%20", env), "route")
        for base in ("http://127.0.0.1:8080", "http://127.0.0.1:8080/", "http://127.0.0.1:8080//"):
            with self.subTest(base=base):
                self.assertIsNone(plan_mod.route_problem("http://127.0.0.1:8080/search", self.env(base)))

    def test_b24_urls_pass(self):
        # B24（ledger/judge.py）が join_url で作る受動・能動の URL は、どの base_url の形でも経路の形に合う
        routes = ("/", "/x", "/a/b/", "/a.b/c~d-e_f", "/" + "z" * (plan_mod.ROUTE_MAX - 1))
        for base in (self.BASE_APP, "https://staging.example.com/app", "https://staging.example.com", "http://127.0.0.1:8080/", "http://[::1]:8080/p/"):
            for route in routes:
                with self.subTest(base=base, route=route):
                    passive = plan_mod.join_url(base, route)
                    self.assertIsNone(plan_mod.route_problem(passive, self.env(base)))
                    self.assertIsNone(plan_mod.request_shape_problem({"url": passive, "check_class": "DYN-P-HEADERS"}, self.env(base), "passive"))
                    active = plan_mod.join_url(base, route, "q", plan_mod.active_values("DYN-A-ERROR", "0123456789abcdef")[0][1])
                    self.assertIsNone(plan_mod.request_shape_problem({"url": active, "check_class": "DYN-A-ERROR"}, self.env(base), "active"))


class AllowedActions(unittest.TestCase):
    def test_version_is_an_allowed_action(self):
        # 検証環境の承諾の記録の許可された行為に、版の識別子を取る要求（VERSION）を入れる（probe は版の要求にもこの一覧を当てる）
        self.assertIn(plan_mod.VERSION_CLASS, ask._allowed_actions("staging"))
        self.assertIn(plan_mod.VERSION_CLASS, ask._allowed_actions("local"))
        self.assertEqual(ask._allowed_actions("production"), [])

    def test_ask_and_plan_use_the_same_list(self):
        # 承認のときに記録する値（ask）と、計画の段が当てる値（plan）は同じ作り
        for klass in ("staging", "local", "production"):
            with self.subTest(env_class=klass):
                self.assertEqual(ask._allowed_actions(klass), plan_mod.allowed_actions(klass))


class ConsentActions(unittest.TestCase):
    """計画でも承諾の許可された行為（allowed_actions）を、送信路（probe_net の _item_gate）と同じく検証環境の版の要求と確認クラスに当てる
    （外れる要求は計画に入れない。CONSENT_SCOPE）。この実行の承諾の入力は、承認のときに記録する値（plan.allowed_actions）で当てる"""

    URL = "https://10.1.2.3:8443/"

    def home_with(self, actions=None, consent_input=False):
        """検証環境（プライベートアドレス・版の取り方は応答ヘッダ）を登録した範囲と、版の要求と受動の要求。actions は記録した承諾の
        allowed_actions（None は記録なし）。consent_input なら、この実行の承諾の入力（consent check が書く形）を置く"""
        home = lib.Home(mode="retest")
        self.addCleanup(home.close)
        home.set_target()
        state = home.state()
        today = common.today(home.deps)
        loc = common.location(home.deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(home.deps, state, "self")
        env = lib.env_doc({"declared": "staging", "url": self.URL, "condition": "yes"}, today)
        env["version_source"] = {"kind": "header", "name": "x-app-version", "pattern": "^(.+)$"}
        doc["environments"] = [env]
        scope_guard.save_scope(home.deps, loc, doc, RUN)
        if actions is not None:
            record = lib.env_consent(home.deps, today, "valid")
            record["allowed_actions"] = list(actions)
            consent_mod.save_consent(home.deps, loc, record, RUN)
        if consent_input:
            run_doc = common.load_run_doc(home.deps, RUN)
            run_doc["consent_input"] = {"approver_role": "情報システム部長", "basis_ref": "TICKET-77", "start": (today - timedelta(days=1)).isoformat(),
                                        "end": (today + timedelta(days=30)).isoformat(), "hours": None, "kind": "env", "input_sha256": "f" * 64,
                                        "at": common.now_iso(home.deps)}
            common.save_run_doc(home.deps, RUN, run_doc)
        key = home.state()["target_key"][:8]
        requests = [
            {"kind": "version", "finding_id": None, "method": "GET", "url": self.URL, "check_class": plan_mod.VERSION_CLASS, "derive": "version_id",
             "route": "/", "param": None},
            {"kind": "check", "finding_id": "BB-%s-0001" % key, "method": "HEAD", "url": self.URL, "check_class": "DYN-P-HEADERS", "derive": None},
        ]
        home.write_requests({"schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA, "run_id": RUN, "env_id": "e1", "requests": requests, "variants": []})
        return home

    def plan(self, home):
        code, env = lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
        self.assertEqual(code, 0, env["display"])
        plan_doc, _status, _loc = plan_mod.load_plan(home.deps, home.state(), RUN)
        planned = [item["check_class"] for item in plan_doc["dynamic"]["requests"]] if plan_doc["dynamic"] else []
        return env, planned

    def test_record_without_version_drops_the_version_request(self):
        # 旧い承諾の記録（許可された行為に VERSION が無い）: 送信路が止める版の要求を、計画にも入れない（承認の画面に出さない）
        actions = [action for action in plan_mod.allowed_actions("staging") if action != plan_mod.VERSION_CLASS]
        env, planned = self.plan(self.home_with(actions))
        self.assertEqual(planned, ["DYN-P-HEADERS"], env["display"])
        self.assertEqual(env["data"]["excluded"], 1)
        self.assertIn(plan_mod.CONSENT_SCOPE, env["reasons"])

    def test_record_without_the_class_drops_the_request(self):
        # 確認クラスが許可された行為に無い: その要求を計画に入れない。指摘の要求が残らないので版の要求だけの計画も作らない
        env, planned = self.plan(self.home_with([plan_mod.VERSION_CLASS]))
        self.assertEqual(planned, [])
        self.assertIsNone(env["data"]["dynamic"])
        self.assertIn(plan_mod.CONSENT_SCOPE, env["reasons"])
        self.assertEqual(env["stop"]["code"], plan_mod.CONSENT_SCOPE)

    def test_next_step_fits_every_asset_class(self):
        # 計画の段の CONSENT_SCOPE の次の手段（理由コードの一覧の逐語）は、自分・自社の検証環境（承諾の記録の許可された行為に無い要求）にも、
        # 顧客の資産（承諾書の範囲）にも合う形（顧客だけを前提にしない）
        env, _planned = self.plan(self.home_with([plan_mod.VERSION_CLASS]))
        stop = env["stop"]
        self.assertEqual((stop["code"], stop["next"]), (plan_mod.CONSENT_SCOPE, reasons.book().get(plan_mod.CONSENT_SCOPE)["next"]))
        self.assertFalse(stop["next"].startswith("顧客"))
        self.assertIn("承諾者から範囲の更新を得て", stop["next"])
        self.assertIn("顧客の資産は scope-only で記録し直す", stop["next"])
        self.assertIn("次の手段: " + stop["next"], env["display"])

    def test_record_with_every_action_plans_both(self):
        env, planned = self.plan(self.home_with(plan_mod.allowed_actions("staging")))
        self.assertEqual(planned, [plan_mod.VERSION_CLASS, "DYN-P-HEADERS"], env["display"])
        self.assertNotIn(plan_mod.CONSENT_SCOPE, env["reasons"])

    def test_input_of_this_run_uses_the_value_recorded_at_approval(self):
        # この実行の承諾の入力は、承認のときに allowed_actions の値で記録される（送信路はその記録を当てる）。記録が無くても、旧い記録が
        # あっても、計画はその値で当てる
        for name, actions in (("no_record", None), ("old_record", [plan_mod.VERSION_CLASS])):
            with self.subTest(case=name):
                env, planned = self.plan(self.home_with(actions, consent_input=True))
                self.assertEqual(planned, [plan_mod.VERSION_CLASS, "DYN-P-HEADERS"], env["display"])
                self.assertNotIn(plan_mod.CONSENT_SCOPE, env["reasons"])

    def test_send_actions_rows(self):
        record = {"allowed_actions": ["DYN-P-HEADERS"]}
        entered = {"kind": "env"}
        self.assertIsNone(plan_mod.send_actions(record, None, "self", "local"))
        self.assertEqual(plan_mod.send_actions(record, None, "self", "staging"), ["DYN-P-HEADERS"])
        self.assertEqual(plan_mod.send_actions(None, None, "self", "staging"), [])
        self.assertEqual(plan_mod.send_actions(record, entered, "company", "staging"), plan_mod.allowed_actions("staging"))
        # 顧客の資産の入力（kind customer）・顧客の区分は、承認のときに検証環境の承諾として記録しないので、記録の値のまま
        self.assertEqual(plan_mod.send_actions(record, {"kind": "customer"}, "self", "staging"), ["DYN-P-HEADERS"])
        self.assertEqual(plan_mod.send_actions(record, entered, "customer", "staging"), ["DYN-P-HEADERS"])


if __name__ == "__main__":
    unittest.main()
