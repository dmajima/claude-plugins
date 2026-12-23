# 版の取り方（version_source）の登録の経路（LD-70。SC-20 の「確認済み」・AC-46 の CONFIRMED に届く入力）
# - 宛先の入力（env-url.txt）の「版の取り方」の欄を、読む側（ledger/judge.py の version_request・probe/probe_net.py の
#   safe_version_pattern と version_of・scope_guard.ENV_SPEC）と同じ規則で確かめて scope.json の環境に保存する
# - 欄が無い・空なら null（版の確認は申告のみ）。規則に合わなければ環境を登録しない（VERSION_UNVERIFIED）
# - 表は tables/ld70_version_source.json。通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import types
import unicodedata
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import BBError, hiddenchars, netpolicy, schema  # noqa: E402
from ledger import judge  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from probe import breaker, probe_net  # noqa: E402
from scope import ask  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
TABLE = lib.load_table("ld70_version_source.json")
BASE_URL = "https://staging.example.com/app/"
LOCAL_URL = "http://127.0.0.1:8080/"
STAGING_URL = "https://staging.example.com/"
STAGING_ANSWERS = [[2], [2], [1]]  # ① できる・② はい・④ これから配置（tests/test_scope_flow.py の EnvRegistration と同じ）
_FILL = re.compile(r"\{\{(.)\*([0-9]+)\}\}")


def fill(value):
    """表の {{c*N}} を文字 c の N 回の繰り返しにする（dict と list の中も）。隠し文字・制御文字は表に JSON のエスケープで
    書いてあり、json.load が文字に戻す"""
    if isinstance(value, str):
        return _FILL.sub(lambda match: match.group(1) * int(match.group(2)), value)
    if isinstance(value, dict):
        return dict((key, fill(item)) for key, item in value.items())
    if isinstance(value, list):
        return [fill(item) for item in value]
    return value


ROWS = [fill(row) for row in TABLE["rows"]]
ACCEPTED = [row for row in ROWS if row["expect"].get("source")]
REJECTED = [row for row in ROWS if row["expect"].get("problem")]
EMPTY = [row for row in ROWS if "source" in row["expect"] and row["expect"]["source"] is None]


def row_of(row_id):
    return next(row for row in ROWS if row["id"] == row_id)


def pattern_part(text):
    """欄の 3 つ目（正規表現）。3 つに分けられなければ None"""
    parts = text.strip().split(None, 2)
    return parts[2] if len(parts) == 3 else None


def probe_usable(pattern):
    """送信路がその正規表現を使うか（safe_version_pattern。コンパイルの例外も None にする。LD-75 の (3)）"""
    return probe_net.safe_version_pattern(pattern) is not None


def scope_pattern_ok(pattern):
    """登録の側の正規表現の判定だけ（経路は合格する値に固定する）"""
    return ask.version_source_problem({"kind": "path", "name": "/v", "pattern": pattern}) is None


def scope_only_limit(pattern):
    """登録の側だけが持つ上限（200 文字・制御文字と書式の文字）に当たるか。送信路は 512 文字まで受ける。書式の文字は版によらない
    判定（core/hiddenchars.is_format。3.9 では未割り当ての U+0890 なども当てる）"""
    return len(pattern) > ask.VERSION_PATTERN_MAX or any(
        unicodedata.category(char) == "Cc" or hiddenchars.is_format(char) for char in pattern)


def env_with(source, base=BASE_URL):
    env = lib.env_doc({"declared": "staging", "url": base, "condition": "yes"}, lib.NOW.date())
    env["version_source"] = source
    return env


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


class VersionSourceInput(unittest.TestCase):
    def test_ld70_input_rows(self):
        for row in ROWS:
            with self.subTest(row=row["id"]):
                source, problem = ask.parse_version_source(row["text"])
                self.assertEqual((source, problem), (row["expect"].get("source"), row["expect"].get("problem")))
        # 表が受け付ける行・断る行・空の行をすべて持ち、断る理由の ID をすべて使う
        self.assertEqual(len(ACCEPTED) + len(REJECTED) + len(EMPTY), len(ROWS))
        self.assertTrue(ACCEPTED and EMPTY)
        self.assertEqual(sorted(set(row["expect"]["problem"] for row in REJECTED)), sorted(ask.VERSION_PROBLEMS))
        # エスケープで書いた行は、読み込んだ後にその文字を含む（表のファイルには生の文字を置かない）
        for row_id, code in (("vs-11", 0x3000), ("vs-29", 0x212A), ("vs-49", 0x07), ("vs-50", 0x200B), ("vs-51", 0x202E),
                             ("vs-52", 0x0890), ("vs-53", 0x1343F)):
            self.assertIn(chr(code), row_of(row_id)["text"])
        # 保存する形は種類と小文字のヘッダの名前（probe は小文字の名前で引く）
        for row in ACCEPTED:
            source = row["expect"]["source"]
            self.assertIn(source["kind"], ask.VERSION_KINDS)
            if source["kind"] == "header":
                self.assertEqual(source["name"], source["name"].lower())

    def test_ld70_rules_match_readers(self):
        # 経路の規則は台帳の手掛かりの route と同じ（scope は ledger を import しないので写しを持つ）
        self.assertEqual((ask.VERSION_ROUTE, ask.VERSION_ROUTE_MAX), (ledger_mod.HINT_ROUTE, ledger_mod.HINT_ROUTE_MAX))
        # 正規表現の形の判定は送信路と同じ（登録の側だけの上限に当たるものを除く）
        samples = [pattern_part(row["text"]) for row in ROWS] + list(TABLE["patterns"])
        checked = 0
        for pattern in samples:
            if pattern is None or scope_only_limit(pattern):
                continue
            with self.subTest(pattern=pattern[:48]):
                self.assertEqual(scope_pattern_ok(pattern), probe_usable(pattern))
            checked += 1
        self.assertGreaterEqual(checked, 30)
        for row in ACCEPTED:
            source = row["expect"]["source"]
            with self.subTest(row=row["id"]):
                env = env_with(source)
                # 範囲の環境の形（scope_guard.ENV_SPEC）に合う
                self.assertEqual(schema.validate(env, scope_guard.ENV_SPEC), [])
                # judge が版の要求（kind=version・finding_id なし）を作り、経路は base_url の経路からの相対（LD-59 の (5)）
                request = judge.version_request(env)
                self.assertIsNotNone(request)
                self.assertEqual((request["kind"], request["finding_id"], request["check_class"]), ("version", None, judge.VERSION_CHECK_CLASS))
                path = netpolicy.parse_url(request["url"]).path
                self.assertEqual(path, "/app" + (source["name"] if source["kind"] == "path" else "/"))
                if source["kind"] == "path":
                    self.assertEqual(probe_net.version_route(env, source["name"]), path)
                # 計画が通す版の要求で、送信路がその正規表現を使う
                self.assertTrue(plan_mod._version_request(request, env))
                self.assertTrue(probe_usable(source["pattern"]))
        # 受け付けた取り方で、送信路が応答から識別子を取り出す
        for sample in TABLE["extract"]:
            with self.subTest(extract=sample["id"]):
                source, problem = ask.parse_version_source(sample["text"])
                self.assertIsNone(problem)
                env = env_with(source)
                target = netpolicy.parse_url(judge.version_request(env)["url"])
                response = types.SimpleNamespace(body=sample["body"].encode("utf-8"))
                hmap = breaker.header_map([tuple(pair) for pair in sample["headers"]])
                self.assertEqual(probe_net.version_of(env, response, hmap, target), sample["expect"])


class FlowBase(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home(mode="retest")
        self.home.set_target()
        code, env = make(self.home, "asset")
        self.assertEqual(code, 0)
        code, env = record(self.home, "asset", self.home.answer(env, [[1]]))
        self.assertEqual((code, env["data"]["asset_class"]), (0, "self"))

    def tearDown(self):
        self.home.close()

    def scope(self):
        scope_doc, _status, _loc = scope_guard.load_scope(self.home.deps, self.home.state())
        return scope_doc

    def env_input(self, url, version_text=None, extra=()):
        """宛先の入力を inbox に書いて B12 を呼ぶ（version_text が None なら版の取り方の行を書かない）"""
        lines = ["検証環境の URL: " + url] + list(extra)
        if version_text is not None:
            lines.append("版の取り方: " + version_text)
        self.home.write_inbox("env-url.txt", "\n".join(lines) + "\n")
        return record(self.home, "env", "env-url.txt")


class VersionSourceFlow(FlowBase):
    def test_ld70_local_saved(self):
        row = row_of("vs-01")
        source = row["expect"]["source"]
        code, env = self.env_input(LOCAL_URL, row["text"])
        self.assertEqual((code, env["reasons"], env["data"]["registered"], env["data"]["class"]), (0, [], True, "local"))
        self.assertEqual(env["data"]["version_source"], source)
        self.assertEqual(env["display"][1], "版の取り方を登録しました: 応答ヘッダ x-app-version の値から版の識別子を取り出します")
        saved = self.scope()["environments"][0]
        self.assertEqual(saved["version_source"], source)
        request = judge.version_request(saved)
        target = netpolicy.parse_url(request["url"])
        self.assertEqual((target.host, target.port, target.path), ("127.0.0.1", 8080, "/"))

    def test_ld70_staging_saved_after_questions(self):
        row = row_of("vs-05")
        source = row["expect"]["source"]
        code, env = self.env_input(STAGING_URL, row["text"])
        self.assertEqual((code, env["reasons"], env["data"]["registered"]), (0, [], False))
        self.assertEqual(env["data"]["draft"]["version_source"], source)
        self.assertEqual(self.scope()["environments"], [])
        code, env = make(self.home, "env")
        code, env = record(self.home, "env", self.home.answer(env, STAGING_ANSWERS))
        self.assertEqual((code, env["data"]["class"], env["data"]["version_source"]), (0, "staging", source))
        self.assertIn("版の取り方を登録しました: 経路 /version の応答の本文の先頭から版の識別子を取り出します", env["display"])
        saved = self.scope()["environments"][0]
        self.assertEqual(saved["version_source"], source)
        self.assertEqual(netpolicy.parse_url(judge.version_request(saved)["url"]).path, "/version")

    def test_ld70_invalid_not_registered(self):
        for row in REJECTED:
            with self.subTest(row=row["id"]):
                code, env = self.env_input(LOCAL_URL, row["text"], extra=["本番のホスト: www.example.com"])
                problem = row["expect"]["problem"]
                self.assertEqual((code, env["reasons"], env["data"]["registered"]), (0, ["VERSION_UNVERIFIED"], False))
                self.assertEqual(env["data"]["version_source_problem"], problem)
                self.assertEqual(env["display"], ["版の取り方を使えません（%s）。登録しません" % ask.VERSION_PROBLEMS[problem]])
                self.assertEqual(env["next"], [])
                # 環境も、同じ入力の本番のホストも保存しない
                scope_doc = self.scope()
                self.assertEqual((scope_doc["environments"], scope_doc["production_hosts"]), ([], []))
        # 公開の宛先でも、登録の途中の下書きを作らない（登録の質問に進まない）
        code, env = self.env_input(STAGING_URL, row_of("vs-30")["text"])
        self.assertEqual((code, env["reasons"], env["next"]), (0, ["VERSION_UNVERIFIED"], []))
        self.assertIsNone(common.load_run_doc(self.home.deps, RUN)["env_draft"])

    def test_ld70_omitted_is_declared(self):
        cases = (("欄なし", None), ("空", row_of("vs-15")["text"]), ("空白", row_of("vs-16")["text"]))
        for index, (label, text) in enumerate(cases):
            with self.subTest(case=label):
                code, env = self.env_input(LOCAL_URL, text)
                self.assertEqual((code, env["reasons"], env["data"]["registered"], env["data"]["version_source"]), (0, [], True, None))
                self.assertEqual(len(env["display"]), 1)
                saved = self.scope()["environments"][index]
                self.assertIsNone(saved["version_source"])
                # 版の要求を作らず、版の確認は申告のみ（SC-20）
                self.assertIsNone(judge.version_request(saved))
                self.assertFalse(plan_mod._version_request({"kind": "version", "finding_id": None, "check_class": plan_mod.VERSION_CLASS}, saved))
                decision = judge.version_decision(None, [], saved["version_source"], True, [], None)
                self.assertEqual((decision["value"], decision["detail"]), ("declared", "no_version_source"))

    def test_ld70_draft_revalidated(self):
        tampered = (
            ("認証のヘッダ", {"kind": "header", "name": "set-cookie", "pattern": "sid=(.+)"}),
            ("大文字の名前", {"kind": "header", "name": "X-App-Version", "pattern": "(.+)"}),
            ("遅くなる形", {"kind": "path", "name": "/version", "pattern": "(a+)+"}),
            ("欄の追加", {"kind": "path", "name": "/version", "pattern": "(.+)", "extra": 1}),
        )
        for label, source in tampered:
            with self.subTest(case=label):
                code, env = self.env_input(STAGING_URL, row_of("vs-05")["text"])
                self.assertEqual((code, env["data"]["registered"]), (0, False))
                run_doc = common.load_run_doc(self.home.deps, RUN)
                run_doc["env_draft"]["version_source"] = source
                common.save_run_doc(self.home.deps, RUN, run_doc)
                code, env = make(self.home, "env")
                self.assertEqual(code, 0)
                with self.assertRaises(BBError) as caught:
                    record(self.home, "env", self.home.answer(env, STAGING_ANSWERS))
                self.assertEqual(caught.exception.exit_code, 1)
                self.assertEqual(self.scope()["environments"], [])


class VersionSourceTemplate(FlowBase):
    def test_ld70_template_line(self):
        line = ask.ENV_URL_TEMPLATE[-1]
        self.assertTrue(line.startswith(ask.VERSION_HEADING))
        # 見出しの（…）の中にコロンが無い（返事は行ごとに最初のコロンで見出しと値に分ける）
        for item in ask.ENV_URL_TEMPLATE[1:]:
            self.assertEqual((item.count(":"), item.count("："), item.endswith(":")), (1, 0, True))
        code, env = make(self.home, "env")
        self.assertEqual((code, env["display"], env["data"]["template"]), (0, list(ask.ENV_URL_TEMPLATE), list(ask.ENV_URL_TEMPLATE)))
        # 雛形の行をそのまま写して値を足した返事（URL の行・版の取り方の行）と、全角のコロン
        reply = "\n".join([ask.ENV_URL_TEMPLATE[1] + " " + LOCAL_URL, line + " header X-App-Version ([0-9a-f]{7,40})"])
        values = ask.parse_env_input(reply)
        self.assertEqual((values["url"], values["version_source"]), (LOCAL_URL, "header X-App-Version ([0-9a-f]{7,40})"))
        self.assertEqual(ask.parse_env_input("版の取り方：path /version v([0-9]+)")["version_source"], "path /version v([0-9]+)")
        self.assertIsNone(ask.parse_env_input("検証環境の URL: " + LOCAL_URL)["version_source"])
        # 写した返事のまま登録まで通る
        self.home.write_inbox("env-url.txt", reply + "\n")
        code, env = record(self.home, "env", "env-url.txt")
        self.assertEqual((code, env["data"]["registered"], env["data"]["version_source"]["name"]), (0, True, "x-app-version"))


if __name__ == "__main__":
    unittest.main()
