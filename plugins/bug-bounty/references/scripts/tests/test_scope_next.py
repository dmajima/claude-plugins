# retest の封筒の next（LD-58 の (1)(2)(4)。AC-08 の L1）
# - (1) B12 step=retest: ② の「実施しない」・承認の期限切れ・同じ時刻は静的の再検査（B23）へ。① の「中止」と計画の食い違いは session end
# - (2) B12 step=env・layers: 本番相当（環境の条件が「はい」以外）は承諾の雛形と所有確認のトークンを next に出さない
# - (4) retest モードの B07: 回答の期限内の最新の環境（scope_guard.retest_env）が検証環境で、承諾が無い・期限切れなら承諾の入力を next に出す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import fixedtext, registry  # noqa: E402
from scope import ask  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN = lib.RUN_ID
TABLE = "ac08_scope_retest_next.json"


def make(home, step):
    return lib.call(ask, ["ask", "make", "--run", RUN, "--step", step], home.deps)


def record(home, step, inbox):
    return lib.call(ask, ["ask", "record", "--run", RUN, "--step", step, "--inbox", inbox], home.deps)


def rests(envelope):
    """next の Bash の命令の REST（ENTRY の後ろ）の並び"""
    return [item["command"].split('" ', 1)[1] for item in envelope["next"] if item.get("tool") == "Bash"]


def kinds_match(test, envelope, kinds):
    """next の Bash の命令が、表の語（命令の先頭の語）の並びと順に一致する"""
    found = rests(envelope)
    test.assertEqual(len(found), len(kinds), found)
    for rest, kind in zip(found, kinds):
        test.assertTrue(rest.startswith(kind + " --run " + RUN), (rest, kind))


def retest_home(test):
    """retest の実行（自身・ローカルの動的環境・B24 の要求 2 件と変種 2 つ）"""
    home = lib.Home(mode="retest")
    test.addCleanup(home.close)
    home.set_target()
    code, env = make(home, "asset")
    record(home, "asset", home.answer(env, [[1]]))
    home.write_inbox("env-url.txt", "http://127.0.0.1:8080/")
    record(home, "env", "env-url.txt")
    key = home.state()["target_key"][:8]
    ids = ["BB-%s-0001" % key, "BB-%s-0002" % key]
    home.write_tmp(
        plan_mod.DYNAMIC_REQUESTS_FILE,
        {
            "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
            "run_id": RUN,
            "env_id": "e1",
            "requests": [
                {"finding_id": ids[0], "method": "GET", "url": "http://127.0.0.1:8080/search?q=v1", "check_class": "DYN-A-XSS-REFL"},
                {"finding_id": ids[1], "method": "HEAD", "url": "http://127.0.0.1:8080/", "check_class": "DYN-P-HEADERS"},
            ],
            "variants": [{"label": "最新の報告の未解消すべて", "finding_ids": ids}, {"label": "指摘 1 件だけ", "finding_ids": ids[:1]}],
        },
    )
    return home


class RetestAbortNext(unittest.TestCase):
    """(1) 計画の承認を記録しなかったときの next"""

    def test_retest_abort_rows(self):
        displays = {
            "RESTART_SAME_TIME": ask.RESTART_SAME_TIME,
            "RESTART_PLAN_CHANGED": ask.RESTART_PLAN_CHANGED,
            "RESTART_PLAN_STALE": ask.RESTART_PLAN_STALE % scope_guard.APPROVAL_TTL_S,
        }
        for row in lib.load_table(TABLE)["abort"]:
            spec, expect = row["input"], row["expect"]
            with self.subTest(id=row["id"]):
                home = retest_home(self)
                lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
                code, env = make(home, "retest")
                self.assertEqual([question["header"] for question in env["data"]["ask"]["questions"]], ["再確認の対象", "計画の承認"])
                inbox = home.answer(env, [[spec["target"]], [spec["approval"]]])
                advance = scope_guard.APPROVAL_TTL_S + 1 if spec["advance"] == "ttl+1" else spec["advance"]
                home.clock.advance(advance)
                if spec.get("replan"):
                    lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
                code, env = record(home, "retest", inbox)
                self.assertEqual((code, env["data"]["approved"]), (0, expect["approved"]))
                if expect["next"] is None:
                    self.assertEqual(env["next"], [])
                    continue
                self.assertEqual(env["reasons"], ["NOT_APPROVED"])
                kinds_match(self, env, [expect["next"]])
                if "display0" in expect:
                    self.assertEqual(env["display"][0], displays.get(expect["display0"], expect["display0"]))
                self.assertEqual(len(env["display"]) > 1 and env["display"][1] == ask.RETEST_CONTINUE, bool(expect.get("continue")))
                self.assertEqual(env["stop"]["code"] if env["stop"] else None, expect.get("stop"))
                loc = common.location(home.deps, home.state())
                self.assertEqual(common.read_registered(home.deps, loc, common.run_rel(RUN, "approval.json"))[1], registry.FILE_MISSING)

    def test_audit_abort_still_ends_the_session(self):
        # step=approve（audit）の中止は従来どおり session end（retest の B23 は step=retest だけ）
        home = lib.Home()
        self.addCleanup(home.close)
        home.set_target()
        code, env = make(home, "asset")
        record(home, "asset", home.answer(env, [[1]]))
        lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
        code, env = make(home, "approve")
        home.clock.advance(5)
        code, env = record(home, "approve", home.answer(env, [[0]]))
        self.assertEqual(env["reasons"], ["NOT_APPROVED"])
        kinds_match(self, env, ["session end"])


class EnvRegistrationNext(unittest.TestCase):
    """(2) 動的環境の登録の next（本番相当は承諾の雛形と所有確認のトークンを出さない）"""

    def test_env_next_rows(self):
        production_text = fixedtext.get("FT-M.production")
        for row in lib.load_table(TABLE)["env"]:
            spec, expect = row["input"], row["expect"]
            with self.subTest(id=row["id"]):
                home = lib.Home(mode="retest")
                self.addCleanup(home.close)
                home.set_target()
                code, env = make(home, "asset")
                record(home, "asset", home.answer(env, [[1]]))
                home.write_inbox("env-url.txt", "検証環境の URL: %s\n" % spec["url"])
                record(home, "env", "env-url.txt")
                code, env = make(home, "env")
                self.assertEqual(len(env["data"]["ask"]["questions"]), len(spec["answers"]))
                code, env = record(home, "env", home.answer(env, [[choice] for choice in spec["answers"]]))
                self.assertEqual((code, env["data"]["class"], env["reasons"]), (0, expect["class"], expect["reasons"]))
                kinds_match(self, env, expect["next"])
                self.assertEqual(production_text in env["display"], expect["class"] == "production")
                if expect["next"] == ["ask make"]:
                    self.assertTrue(rests(env)[0].endswith("--step layers"))
                    code, env = make(home, "layers")
                    code, env = record(home, "layers", home.answer(env, [spec["layers"]]))
                    self.assertEqual((code, env["reasons"]), (0, expect["layers_reasons"]))
                    kinds_match(self, env, expect["layers_next"])


class RetestShowNext(unittest.TestCase):
    """(4) retest モードの B07（使う環境の選び方は scope_guard.retest_env。judge の choose_env と同じ）"""

    def home_with(self, envs, consent, attended="interactive"):
        home = lib.Home(mode="retest", attended=attended)
        self.addCleanup(home.close)
        home.set_target()
        state = home.state()
        today = common.today(home.deps)
        loc = common.location(home.deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(home.deps, state, "self")
        doc["environments"] = [lib.env_doc(name, today, "e%d" % (index + 1)) for index, name in enumerate(envs)]
        scope_guard.save_scope(home.deps, loc, doc, RUN)
        record_doc = lib.env_consent(home.deps, today, consent)
        if record_doc is not None:
            consent_mod.save_consent(home.deps, loc, record_doc, RUN)
        return home, doc, today

    def test_show_rows(self):
        for row in lib.load_table(TABLE)["show"]:
            spec, expect = row["input"], row["expect"]
            with self.subTest(id=row["id"]):
                home, doc, today = self.home_with(spec["envs"], spec["consent"], spec.get("attended", "interactive"))
                chosen = scope_guard.retest_env(doc, today)
                self.assertEqual(chosen["env_id"] if chosen else None, expect["retest_env"])
                code, env = lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)
                self.assertEqual((code, env["data"]["steps"]), (0, expect["steps"]))
                self.assertEqual(env["data"]["env_consent"], expect["env_consent"])
                kinds_match(self, env, expect["next"])
                if expect["next"] == ["ask make"]:
                    self.assertTrue(rests(env)[0].endswith("--step env"))
                shown = any(line.startswith("動的環境 ") and "承諾の記録が" in line for line in env["display"])
                self.assertEqual(shown, expect["next"] == ["consent template"])

    def test_consent_input_opens_the_dynamic_plan(self):
        """承諾の入力の経路（B07 → B08 → B09）を通ると、記録の無い検証環境でもこの実行の計画に動的確認が入る
        （承諾の記録は計画の承認のときに書く。入力しただけでは記録しない）"""
        home = lib.Home(mode="retest")
        self.addCleanup(home.close)
        home.set_target()
        state = home.state()
        today = common.today(home.deps)
        loc = common.location(home.deps, state, asset_class="self", create=True)
        doc = scope_guard.new_scope(home.deps, state, "self")
        doc["environments"] = [lib.env_doc({"declared": "staging", "url": "https://10.1.2.3:8443/", "condition": "yes"}, today)]
        scope_guard.save_scope(home.deps, loc, doc, RUN)
        code, env = lib.call(scope_guard, ["scope", "show", "--run", RUN], home.deps)
        kinds_match(self, env, ["consent template"])
        code, env = lib.call(consent_mod, ["consent", "template", "--run", RUN], home.deps)
        self.assertEqual((code, env["data"]["kind"], env["data"]["inbox_name"]), (0, "env", "consent-1.txt"))
        lines = [
            consent_mod.ENV_TEMPLATE[0],
            "%s 情報システム部長" % consent_mod.ENV_TEMPLATE[1],
            "%s TICKET-42" % consent_mod.ENV_TEMPLATE[2],
            "%s %s" % (consent_mod.ENV_TEMPLATE[3], today.isoformat()),
            "%s %s" % (consent_mod.ENV_TEMPLATE[4], (today + timedelta(days=30)).isoformat()),
        ]
        home.write_inbox("consent-1.txt", "\n".join(lines) + "\n")
        code, env = lib.call(consent_mod, ["consent", "check", "--run", RUN, "--inbox", "consent-1.txt"], home.deps)
        self.assertEqual((code, env["data"]["accepted"]), (0, True))
        key = home.state()["target_key"][:8]
        home.write_tmp(
            plan_mod.DYNAMIC_REQUESTS_FILE,
            {
                "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
                "run_id": RUN,
                "env_id": "e1",
                "requests": [{"finding_id": "BB-%s-0001" % key, "method": "HEAD", "url": "https://10.1.2.3:8443/", "check_class": "DYN-P-HEADERS"}],
                "variants": [],
            },
        )
        code, env = lib.call(plan_mod, ["plan", "make", "--run", RUN], home.deps)
        self.assertEqual(code, 0)
        self.assertIsNotNone(env["data"]["dynamic"], env["reasons"])
        self.assertEqual(env["data"]["dynamic"]["class"], "staging")
        self.assertIsNone(consent_mod.load_consent(home.deps, common.location(home.deps, home.state()))[0])


if __name__ == "__main__":
    unittest.main()
