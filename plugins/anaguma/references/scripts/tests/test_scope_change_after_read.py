# 範囲を変える段の前の検査（LD-85 の (1)(2)(4) の L1。表は tables/ld85_scope_change.json）
# - 対象を読む段（B15〜B20・B22〜B30）を state.steps に足した実行では、範囲を変える段（ask make・ask record の step=asset・env・
#   layers、B08・B09、B10）が SCOPE_CHANGE_AFTER_READ で止まり、ホーム・データ面・対象のファイルが 1 バイトも変わらない
# - 読む前（と、読む段でない命令だけのとき）は止めない。範囲を変えない段（approve・rerun）は読む段の後でも止めない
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
from core import jsonio, reasons, window  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
TABLE = lib.load_table("ld85_scope_change.json")
CODE = "SCOPE_CHANGE_AFTER_READ"
MODULES = {"ask": ask, "consent": consent_mod, "scope": scope_guard}


def call(home, argv):
    words = argv.replace("<R>", RUN).split(" ")
    return lib.call(MODULES[words[0]], words, home.deps)


def make(home, step):
    return call(home, "ask make --run <R> --step " + step)


def record(home, step, inbox):
    return call(home, "ask record --run <R> --step %s --inbox %s" % (step, inbox))


def snapshot(root):
    """root の配下の全ファイル（相対パス → バイト列）"""
    files = {}
    for folder, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                files[os.path.relpath(path, root)] = handle.read()
    return files


def set_steps(home, cmds):
    state = home.state()
    state["steps"] = [{"cmd": cmd, "at": jsonio.iso_utc(lib.NOW)} for cmd in cmds]
    window.save_state(home.deps, RUN, state)


def customer_text(today):
    return (
        "顧客名（組織名）: 株式会社サンプル\n承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001\n"
        "開始（YYYY-MM-DD）: %s\n終了（YYYY-MM-DD）: %s\n" % ((today - timedelta(days=1)).isoformat(), (today + timedelta(days=30)).isoformat())
    )


def env_consent_text(today):
    return "承諾者の役割: 情報システム部長\n承諾の根拠の識別子: TICKET-42\n開始（YYYY-MM-DD）: %s\n終了（YYYY-MM-DD）: %s\n" % (
        (today - timedelta(days=1)).isoformat(),
        (today + timedelta(days=30)).isoformat(),
    )


class Setups(object):
    """setup の手順（表の名前）。どれも、表の argv の段が通る直前の状態を作る"""

    def __init__(self, test, home):
        self.test = test
        self.home = home
        self.today = lib.NOW.date()

    def ok(self, result):
        code, env = result
        self.test.assertEqual(code, 0, env.get("display"))
        return env

    def fresh(self):
        """対象だけが決まっている（B04・B05 の後）"""

    def asset_answered(self, choice=1):
        """① を発行し、回答（既定は自分または自社）を inbox に書いた"""
        env = self.ok(make(self.home, "asset"))
        self.home.answer(env, [[choice]])

    def customer_answered(self):
        self.asset_answered(choice=2)

    def self_asset(self):
        """自分または自社として範囲を登録した"""
        self.asset_answered()
        self.ok(record(self.home, "asset", "answer-asset.json"))

    def customer(self):
        """受託開発先の顧客と答えた（承諾の入力はまだ）"""
        self.customer_answered()
        self.ok(record(self.home, "asset", "answer-asset.json"))

    def customer_input(self):
        self.customer()
        self.ok(call(self.home, "consent template --run <R>"))
        self.home.write_inbox("consent-1.txt", customer_text(self.today))

    def self_rerun(self):
        """範囲を登録した後、対象の Claude 設定の変更があった（前回との差分の質問が出る）"""
        self.self_asset()
        self.home.write_tmp("preflight.json", {"baseline_status": "changed"})

    def env_url(self, url="https://staging.example.com/"):
        """宛先の入力要求の返事を inbox に書いた"""
        self.self_asset()
        self.ok(make(self.home, "env"))
        self.home.write_inbox("env-url.txt", "検証環境の URL: %s\n" % url)

    def env_local_url(self):
        self.env_url("http://127.0.0.1:8080/")

    def env_draft(self):
        """宛先を受け付けた（登録の途中）"""
        self.env_url()
        self.ok(record(self.home, "env", "env-url.txt"))

    def env_answered(self, selections=((2,), (2,), (1,))):
        """登録の質問（① 設定の変更・② 環境の条件・④ 所有確認）に答えた"""
        self.env_draft()
        env = self.ok(make(self.home, "env"))
        self.home.answer(env, [list(item) for item in selections])

    def env_partial(self):
        """① が「一部だけ」で、関与する層の質問を待つ"""
        self.env_answered(((1,), (2,), (0,)))
        self.ok(record(self.home, "env", "answer-env.json"))

    def layers_answered(self):
        self.env_partial()
        env = self.ok(make(self.home, "layers"))
        # 前段の層「無い」・第三者の層「運用委託」
        self.home.answer(env, [[2], [0]])

    def env_registered(self):
        """公開アドレスの検証環境 e1 を登録した（④ はこれから配置）"""
        self.env_answered()
        self.ok(record(self.home, "env", "answer-env.json"))

    def env_consent_input(self):
        self.env_registered()
        self.ok(call(self.home, "consent template --run <R>"))
        self.home.write_inbox("consent-1.txt", env_consent_text(self.today))


class ScopeChangeAfterRead(unittest.TestCase):
    def home_for(self, row):
        home = lib.Home(mode=row["mode"])
        self.addCleanup(home.close)
        home.set_target()
        getattr(Setups(self, home), row["setup"])()
        return home

    def assert_refused(self, home, argv):
        before = snapshot(home.root)
        code, env = call(home, argv)
        self.assertEqual((code, env["stop"]["code"], env["reasons"]), (10, CODE, [CODE]))
        # display は止めた理由と次の手段（3 要素）だけ。次の手段は scope-only の起動（この対象の形を足す）
        self.assertEqual(env["display"], reasons.display_lines(env["stop"]))
        self.assertTrue(env["stop"]["next"].startswith("範囲の登録は /anaguma:audit <パス> scope-only で行う"))
        self.assertIn('target="%s" scope-only' % home.state()["target_realpath"], env["stop"]["next"])
        self.assertEqual(env["next"], [])
        self.assertEqual(snapshot(home.root), before)

    def test_ld85_refused_after_every_read_step(self):
        for row in TABLE["calls"]:
            with self.subTest(row=row["id"]):
                home = self.home_for(row)
                steps = [step["cmd"] for step in home.state()["steps"]]
                for cmd in TABLE["read_steps"]:
                    with self.subTest(row=row["id"], read=cmd):
                        set_steps(home, steps + [cmd])
                        self.assert_refused(home, row["argv"])
                # 読む前（読む段でない命令だけ）は止めない
                set_steps(home, steps + TABLE["not_read_steps"])
                code, env = call(home, row["argv"])
                self.assertEqual(code, 0, env.get("display"))
                self.assertNotIn(CODE, env["reasons"])
                for name, value in row["expect"].items():
                    self.assertEqual(env["data"][name], value, name)

    def test_ld85_scope_unchanging_steps_pass_after_read(self):
        for row in TABLE["after_read"]:
            with self.subTest(row=row["id"]):
                home = self.home_for(row)
                set_steps(home, ["inventory scan", "intel lockfiles"])
                if row["step"] == "approve":
                    code, env = lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
                    self.assertEqual(code, 0)
                code, env = make(home, row["step"])
                self.assertEqual(code, 0, env.get("display"))
                home.clock.advance(5)
                code, env = record(home, row["step"], home.answer(env, [[1]]))
                self.assertEqual(code, 0, env.get("display"))
                for name, value in row["expect"].items():
                    self.assertEqual(env["data"][name], value, name)

    def test_refusal_is_not_recorded_as_a_step(self):
        """入口（dispatch）を通しても止まり、止めた段は state.steps に残らない（終了コード 0 以外は残さない）"""
        home = lib.Home(mode="retest")
        self.addCleanup(home.close)
        # B03 を通った（診断区間は始まっていない）実行。B03 の前の B04〜B30 は入口が使い方の誤りにする（LD-94 の (3)）
        home.set_target(hook="not_confirmed")
        Setups(self, home).self_asset()
        set_steps(home, ["retest select", "retest static"])
        code, env = lib.call_dispatch(["ask", "make", "--run", RUN, "--step", "env"], home.deps)
        self.assertEqual((code, env["stop"]["code"]), (10, CODE))
        self.assertEqual([step["cmd"] for step in home.state()["steps"]], ["retest select", "retest static"])

    def test_read_steps_recorded_at_start(self):
        """dispatch が読む段を起動した時点で残す state.read_steps（段の ID。終了コードによらない）も数える（読んで失敗した段）。
        read_steps は読む段だけの欄なので、形の分からない要素・欄の形の違いも読んだ印として止める側に倒す。無い・空なら steps だけ"""
        base = {"steps": [{"cmd": "scope show", "at": jsonio.iso_utc(lib.NOW)}], "target_realpath": "/work/target"}
        self.assertIsNone(consent_mod.scope_change_refusal("ask make", RUN, base))
        self.assertIsNone(consent_mod.scope_change_refusal("ask make", RUN, dict(base, read_steps=[])))
        values = [[form_id] for form_id in consent_mod.READ_STEP_IDS] + [[{"id": "B15"}], ["inventory scan"], "B15", {"B15": True}]
        for value in values:
            with self.subTest(read_steps=value):
                code = consent_mod.scope_change_refusal("ask make", RUN, dict(base, read_steps=value))["stop"]["code"]
                self.assertEqual(code, CODE)
        self.assertEqual(consent_mod.READ_STEP_IDS, tuple("B%02d" % n for n in (15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 27, 28, 29, 30)))

    def test_read_steps_cover_b15_to_b30_except_b21(self):
        from entry import dispatch

        forms = dict((form_id, " ".join(rest.split(" ")[:2])) for form_id, rest in dispatch.REST_FORMS if form_id != "B33")
        expected = sorted(set(forms["B%02d" % number] for number in list(range(15, 21)) + list(range(22, 31))))
        self.assertEqual(sorted(consent_mod.READ_STEP_CMDS), expected)
        self.assertEqual(sorted(TABLE["read_steps"]), expected)
        self.assertNotIn(forms["B21"], consent_mod.READ_STEP_CMDS)
        self.assertEqual(consent_mod.SCOPE_CHANGE_STEPS, ("asset", "env", "layers"))


if __name__ == "__main__":
    unittest.main()
