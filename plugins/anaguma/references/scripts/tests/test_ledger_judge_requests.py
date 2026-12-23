"""B24 の動的な再確認の要求の作り方の L1（LD-54・LD-55・U10・LD-134）。表は tables/ld54_judge_requests.json。

- 能動の 4 クラス（XSS-REFL・REDIRECT・HDRINJ・ERROR）は指摘の dynamic_hint と環境の base_urls[0] から、
  送る値を judge.active_values の 1 か所が実行の nonce から決めて作る（モデルが値を書く経路は無い）。認可は作らない
- SQL 注入とパス・トラバーサルは static_only（STATIC-SQLI・STATIC-PATH。LD-134 の (2)）で、値も要求も作らない
- 受動の確認は観点の判断の規則（probe の derive）が決まるものだけ。経路は規則と同じクラスの受動の hint（param は null）の
  route、hint が無ければ設定の指摘だけ / 。版の識別子を取る要求は先頭の 1 件
- 値は nonce が同じなら同じ、違えば違う。要求の URL は core/netpolicy の形の検査を通る（HDRINJ の CR LF は除く）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import unittest
from datetime import date, timedelta
from urllib.parse import unquote

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import scope_testlib  # noqa: E402
from core import knowledge, netpolicy  # noqa: E402
from ledger import judge, ledger  # noqa: E402
from scope import scope_guard  # noqa: E402

FINDING_ID = "BB-12345678-0001"
NONCE = "0123456789abcdef0123456789abcdef"
OTHER_NONCE = "fedcba9876543210fedcba9876543210"
DERIVES = ("reflection", "location", "header_injection", "error_markers")
# 0.1.0 で動的に確かめないクラス（LD-134 の (2)）と、知識資産で置き換えた static_only のクラス
REMOVED_CLASSES = {"DYN-A-SQLI-CMP": "STATIC-SQLI", "DYN-A-PATH": "STATIC-PATH"}


HINT_RUN = "r20261120T010203Z-0a1b2c3d"  # 手掛かりを記録した監査の run_id


def finding_of(spec):
    """台帳の形の指摘（hint は台帳が確かめた形: evidence に位置と根拠のファイルのハッシュ、run_id は記録した監査）"""
    finding = {"finding_id": FINDING_ID, "area": spec["area"], "class": {"viewpoint_id": spec["viewpoint"]}}
    hint = spec.get("hint")
    if hint is not None:
        evidence = {"path": "src/app.py", "line_start": 3, "line_end": 3, "sha256": "a" * 64}
        finding["dynamic_hint"] = dict(hint, method="GET", evidence=evidence, run_id=HINT_RUN)
    return finding


def env_of(base, version_source=None):
    return None if base is None else {"env_id": "e1", "base_urls": [base], "version_source": version_source}


def split_url(url):
    """(経路, param, 値)。値は百分率符号化を解いたもの"""
    rest = url.split("://", 1)[1]
    path_query = rest[rest.index("/") :]
    path, _sep, query = path_query.partition("?")
    if not query:
        return path, None, None
    key, _sep, value = query.partition("=")
    return path, key, unquote(value)


class RequestTable(unittest.TestCase):
    def setUp(self):
        self.classes = judge._dynamic_classes()
        self.assertTrue(self.classes, "知識資産の dynamic-classes.json を読めない")

    def test_rows(self):
        table = support.load_table("ld54_judge_requests.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"], what=row["what"]):
                requests = judge.build_requests(finding_of(spec), env_of(spec["base"]), self.classes, NONCE)
                self.assertEqual(len(requests), len(row["expect"]), requests)
                for request, expect in zip(requests, row["expect"]):
                    marker = "bb" + judge.request_token(NONCE, FINDING_ID, request["check_class"])
                    self.assertEqual((request["kind"], request["finding_id"]), ("check", FINDING_ID))
                    self.assertEqual(
                        (request["derive"], request["check_class"], request["method"], request["param"]),
                        (expect["derive"], expect["check_class"], expect["method"], expect["param"]),
                    )
                    # 承認画面の「監査の時点〈run_id〉のコード」と、受動の確認で観察する名前（LD-59 の (1)(2)）
                    self.assertEqual((request["hint_run_id"], request["observe_name"]), (HINT_RUN, expect.get("observe")))
                    path, key, value = split_url(request["url"])
                    self.assertEqual(path, expect["path"])
                    self.assertEqual(key, expect["param"])
                    if expect["value"] is None:
                        self.assertIsNone(value)
                    else:
                        self.assertRegex(value, expect["value"].replace("{M}", re.escape(marker)))
                    if expect["netpolicy"] is None:
                        target = netpolicy.parse_url(request["url"])
                        self.assertEqual(target.url, request["url"])
                    else:
                        with self.assertRaises(netpolicy.UrlRejected) as caught:
                            netpolicy.parse_url(request["url"])
                        self.assertEqual(caught.exception.detail, expect["netpolicy"])

    def test_derive_ids_are_the_agreed_set(self):
        """probe（T2-02）と合わせた derive の ID（変えるときは probe と同時に変える）"""
        found = set()
        for class_id in ledger.HINT_CLASSES:
            found.update(derive for derive, _value in judge.active_values(class_id, "0" * 16))
        self.assertEqual(found, set(DERIVES))
        for class_id in ("DYN-A-AUTHZ",) + tuple(REMOVED_CLASSES) + tuple(REMOVED_CLASSES.values()):
            self.assertEqual(judge.active_values(class_id, "0" * 16), [], class_id)
        self.assertEqual(
            sorted(rule for _class_id, _method, rule in judge.PASSIVE_RULES.values()),
            sorted(["frame_protection", "csp_present", "cookie_secure", "https_valid"]),
        )

    def test_values_follow_the_nonce(self):
        """値は実行の nonce・指摘・クラスだけで決まる（同じなら同じ・違えば違う）。目印に nonce そのものを出さない"""
        spec = {"viewpoint": "VP-IPA20-05", "area": "static", "hint": {"class_id": "DYN-A-ERROR", "route": "/users", "param": "id"}}
        first = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)
        self.assertEqual(len(first), 1)
        again = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)
        other = judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, OTHER_NONCE)
        self.assertEqual(first, again)
        self.assertNotEqual([item["url"] for item in first], [item["url"] for item in other])
        xss = {"viewpoint": "VP-ASW-05", "area": "static", "hint": {"class_id": "DYN-A-XSS-REFL", "route": "/search", "param": "q"}}
        url = judge.build_requests(finding_of(xss), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)[0]["url"]
        self.assertNotIn(NONCE, url)
        self.assertNotEqual(judge.request_token(NONCE, FINDING_ID, "DYN-A-XSS-REFL"), judge.request_token(NONCE, "BB-12345678-0002", "DYN-A-XSS-REFL"))

    def test_builders_can_be_replaced_per_class(self):
        """要求を作る関数はクラスごとに差し替えられる（REQUEST_BUILDERS）"""
        self.assertEqual(sorted(judge.REQUEST_BUILDERS), sorted(ledger.HINT_CLASSES))
        self.assertEqual(sorted(ledger.HINT_PASSIVE_CLASSES), sorted(set(class_id for class_id, _method, _rule in judge.PASSIVE_RULES.values())))
        spec = {"viewpoint": "VP-ASW-05", "area": "static", "hint": {"class_id": "DYN-A-XSS-REFL", "route": "/search", "param": "q"}}
        original = judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"]
        judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"] = lambda finding, env, classes, nonce: []
        try:
            self.assertEqual(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE), [])
        finally:
            judge.REQUEST_BUILDERS["DYN-A-XSS-REFL"] = original
        self.assertEqual(len(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), self.classes, NONCE)), 1)


class StaticOnlyClasses(unittest.TestCase):
    """LD-134 の (2)・U27: SQL 注入の比較（DYN-A-SQLI-CMP）とパス・トラバーサル（DYN-A-PATH）を static_only のクラス
    （STATIC-SQLI・STATIC-PATH）に替えた。知識資産・台帳の手掛かりのクラス・B24 のどこにも、送らなくなったクラスと値が
    残っていないこと"""

    def test_knowledge_has_static_only_classes(self):
        items = dict((item["id"], item) for item in knowledge.items("dynamic-classes"))
        static_keys = sorted(items["STATIC-CSRF"])
        for old_id, new_id in REMOVED_CLASSES.items():
            with self.subTest(class_id=new_id):
                self.assertNotIn(old_id, items)
                item = items[new_id]
                # static_only のクラスの欄の形（observes・side_effects・production・extra_conditions・if_dynamic_unavailable を持たない）
                self.assertEqual(sorted(item), static_keys)
                self.assertEqual((item["mode"], item["methods"], item["env_allowed"], item["confidence_ceiling"]), ("static_only", [], [], "追跡済み"))
                self.assertTrue(knowledge.field("dynamic-classes", item, "static_only"))
                # 理由の文は動的に確かめないことと、静的な再検査で判定することを示す（決定の番号は配布物の文に書かない）
                self.assertIn("動的に確かめない", item["reason"])
                self.assertIn("静的な再検査で判定する", item["reason"])
        self.assertIn("参考のみの出典の検査の手順と重なる", items["STATIC-SQLI"]["reason"])
        self.assertEqual(items["STATIC-SQLI"]["viewpoints"], ["VP-ASW-01", "VP-SQL-01"])
        self.assertEqual(items["STATIC-PATH"]["viewpoints"], ["VP-ASW-03"])
        classes = judge._dynamic_classes()
        for old_id, new_id in REMOVED_CLASSES.items():
            self.assertNotIn(old_id, classes)
            self.assertTrue(classes[new_id]["static_only"])

    def test_viewpoints_point_to_the_static_classes(self):
        text = json.dumps(knowledge.load("viewpoints"), ensure_ascii=False)
        for old_id in REMOVED_CLASSES:
            self.assertNotIn(old_id, text)
        viewpoints = dict((item["id"], item) for item in knowledge.items("viewpoints"))
        for vid, class_id in (("VP-ASW-01", "STATIC-SQLI"), ("VP-SQL-01", "STATIC-SQLI"), ("VP-ASW-03", "STATIC-PATH")):
            with self.subTest(viewpoint=vid):
                item = viewpoints[vid]
                self.assertEqual(item["dynamic_class"], class_id)
                self.assertEqual(item["confidence_ceiling"], {"audit": "追跡済み", "retest": "追跡済み"})
                self.assertIn("回帰: 直した後のコードの静的な再検査で確かめる。動的に確かめない（%s）" % class_id, item["verify"])
                # 動的に再現しても確度を再現済みに上げない（観点の retest の上限が追跡済み）
                self.assertFalse(judge._raise_allowed({"class": {"viewpoint_id": vid}}))

    def test_no_values_or_requests_for_the_removed_classes(self):
        self.assertFalse(hasattr(judge, "TRAVERSAL_DEPTH"))
        classes = judge._dynamic_classes()
        for old_id in REMOVED_CLASSES:
            with self.subTest(class_id=old_id):
                self.assertNotIn(old_id, ledger.HINT_CLASSES)
                self.assertNotIn(old_id, judge.REQUEST_BUILDERS)
                for vid in ("VP-ASW-01", "VP-ASW-03"):
                    spec = {"viewpoint": vid, "area": "static", "hint": {"class_id": old_id, "route": "/users", "param": "id"}}
                    self.assertEqual(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), classes, NONCE), [])

    def test_static_only_viewpoints_get_no_requests_from_any_class(self):
        """SQL 注入とパス・トラバーサルの観点の指摘は、残ったどのクラスの手掛かりからも要求を作らない（エラー表示の確認
        DYN-A-ERROR が扱う観点はエラー表示の VP-IPA20-05 だけ。LD-134 の (2)・U27）"""
        classes = judge._dynamic_classes()
        self.assertEqual(classes["DYN-A-ERROR"]["viewpoints"], ["VP-IPA20-05"])
        for vid in ("VP-ASW-01", "VP-SQL-01", "VP-ASW-03"):
            for class_id in ledger.HINT_ACTIVE_CLASSES:
                with self.subTest(viewpoint=vid, class_id=class_id):
                    spec = {"viewpoint": vid, "area": "static", "hint": {"class_id": class_id, "route": "/users", "param": "id"}}
                    self.assertEqual(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), classes, NONCE), [])
        # 同じ手掛かりでも、エラー表示の観点の指摘なら要求を作る（上の空が、クラスの扱う観点の照合によること）
        spec = {"viewpoint": "VP-IPA20-05", "area": "static", "hint": {"class_id": "DYN-A-ERROR", "route": "/users", "param": "id"}}
        self.assertEqual(len(judge.build_requests(finding_of(spec), env_of("http://127.0.0.1:8080/"), classes, NONCE)), 1)


TODAY = date(2026, 11, 23)


class EnvChoice(unittest.TestCase):
    """B24 が動的な再確認に使う環境の選び方（LD-58 の (3)）。表は tables/ld58_judge_env.json。回答の期限が切れた環境は
    選ばず、期限内の最新の登録を選ぶ。判定は retest の B07 と同じ scope_guard.retest_env で、期限の判定は
    scope_guard.dynamic_codes の NO_ENV と同じ"""

    def scope_of(self, envs):
        out = []
        for spec in envs:
            env = scope_testlib.env_doc(spec["spec"], TODAY, env_id=spec["id"])
            env["answers_valid_until"] = spec["until"] if "until" in spec else (TODAY + timedelta(days=spec["days"])).isoformat()
            out.append(env)
        return {"environments": out}

    def test_ld58_rows(self):
        table = support.load_table("ld58_judge_env.json")
        self.assertIn("LD-58", table["ld"])
        for row in table["rows"]:
            with self.subTest(id=row["id"], what=row["what"]):
                scope_doc = self.scope_of(row["envs"])
                chosen = judge.choose_env(scope_doc, TODAY)
                self.assertEqual(None if chosen is None else chosen["env_id"], row["expect"])
                # B07 の step=env の条件（retest_env が None）と同じ判定
                self.assertIs(chosen, scope_guard.retest_env(scope_doc, TODAY))
                for env in scope_doc["environments"]:
                    # 区分を production にした写しで比べる（staging の承諾の不足による NO_ENV を混ぜず、回答の期限だけを見る）
                    codes = scope_guard.dynamic_codes("self", dict(env, **{"class": "production"}), "interactive", True, None, TODAY)
                    self.assertEqual(not scope_guard.answers_valid(env, TODAY), "NO_ENV" in codes, env["env_id"])
        self.assertIsNone(judge.choose_env(None, TODAY))
        self.assertIsNone(judge.choose_env({"environments": ["e1", None]}, TODAY))


class VersionRequest(unittest.TestCase):
    def test_header_and_path_sources(self):
        header = judge.version_request(env_of("http://127.0.0.1:8080/", {"kind": "header", "name": "X-App-Version", "pattern": "^(.+)$"}))
        self.assertEqual(
            header,
            {
                "kind": "version",
                "finding_id": None,
                "method": "GET",
                "url": "http://127.0.0.1:8080/",
                "check_class": "VERSION",
                "derive": "version_id",
                "route": "/",
                "param": None,
                "hint_run_id": None,
                "observe_name": None,
            },
        )
        # kind=path の name は手掛かりの route と同じく base_url の経路からの相対（LD-59 の (5)・rq-07）
        path = judge.version_request(env_of("https://staging.example.com/app/", {"kind": "path", "name": "/version.txt", "pattern": "^(.+)$"}))
        self.assertEqual((path["url"], path["route"]), ("https://staging.example.com/app/version.txt", "/version.txt"))
        nested = judge.version_request(env_of("http://127.0.0.1:8080/", {"kind": "path", "name": "/app/build/version", "pattern": "^(.+)$"}))
        self.assertEqual(nested["url"], "http://127.0.0.1:8080/app/build/version")

    def test_no_request_without_a_usable_source(self):
        for source in (None, {"kind": "path", "name": "/../secret", "pattern": "x"}, {"kind": "path", "name": "version.txt", "pattern": "x"}, {"kind": "cookie", "name": "v", "pattern": "x"}):
            with self.subTest(source=source):
                self.assertIsNone(judge.version_request(env_of("http://127.0.0.1:8080/", source)))
        self.assertIsNone(judge.version_request(None))


if __name__ == "__main__":
    unittest.main()
