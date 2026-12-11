# scope_guard の環境区分と送信の段の範囲判定（AC-05・INV-04）、顧客 × 動的の安全側（AC-48・INV-32）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import netpolicy  # noqa: E402
from scope import scope_guard  # noqa: E402

GLOBAL_ADDRESS = "93.184.216.34"
build_env = lib.env_doc
pure_deps = lib.pure_deps


class CountingResolver(object):
    def __init__(self, addresses):
        self.addresses = addresses
        self.calls = 0

    def __call__(self, host, port):
        self.calls += 1
        return list(self.addresses)


class EnvClassTable(unittest.TestCase):
    def test_ac05_rows(self):
        table = lib.load_table("ac05_scope_envclass.json")
        today = lib.NOW.date()
        for row in table["rows"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                env = build_env(spec, today)
                if "class" in expect:
                    self.assertEqual(scope_guard.env_class(env), expect["class"])
                scope_doc = {"asset_class": spec["asset"], "environments": [env], "production_hosts": spec.get("production_hosts", [])}
                host = netpolicy.parse_url(spec["url"]).host
                resolver = CountingResolver(spec.get("resolved", ["127.0.0.1"] if host == "localhost" else [GLOBAL_ADDRESS]))
                decision = scope_guard.check_destination(scope_doc, spec.get("env_id", "e1"), spec["url"], "GET", resolver)
                self.assertEqual(decision.allow, expect["allow"])
                if "code" in expect:
                    self.assertEqual(decision.code, expect["code"])
                if "resolver_calls" in expect:
                    self.assertEqual(resolver.calls, expect["resolver_calls"])

    def test_production_never_reaches_transport_for_any_flags(self):
        # 許可・承認・フラグ・宣言のあらゆる組合せで production への名前解決（= 送信の前段）は 0
        today = lib.NOW.date()
        for condition in ("no", "unknown", "unanswered", None):
            for declaration in (True, False):
                for asset in ("self", "company"):
                    with self.subTest(condition=condition, declaration=declaration, asset=asset):
                        env = build_env({"declared": "staging", "url": "https://staging.example.com/", "condition": condition, "declaration": declaration}, today)
                        resolver = CountingResolver([GLOBAL_ADDRESS])
                        decision = scope_guard.check_destination({"asset_class": asset, "environments": [env], "production_hosts": []}, "e1", "https://staging.example.com/", "GET", resolver)
                        self.assertEqual((decision.allow, decision.code, resolver.calls), (False, "PROD_UNSUPPORTED", 0))

    def test_repo_hints_only_warn(self):
        # リポジトリ内の手掛かり（IaC・CI・ホスト名）との矛盾は警告だけ（判定は変えない）
        env = build_env({"declared": "staging", "url": "https://staging.example.com/", "condition": "yes"}, lib.NOW.date())
        self.assertEqual(scope_guard.hint_warnings(env, ["staging.example.com"]), [{"kind": "repo_hint_production", "host": "staging.example.com"}])
        self.assertEqual(scope_guard.env_class(env), "staging")
        self.assertEqual(scope_guard.hint_warnings(env, []), [])


def consent_doc(kind, deps, today):
    return lib.env_consent(deps, today, kind)


ENVS = lib.ENV_SPECS


class CustomerDynamicTable(unittest.TestCase):
    def test_ac48_rows(self):
        table = lib.load_table("ac48_scope_customer_dynamic.json")
        deps = pure_deps()
        today = lib.NOW.date()
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                env = build_env(ENVS[spec["env"]], today) if spec["env"] else None
                codes = scope_guard.dynamic_codes(
                    spec["asset"], env, spec["attended"], spec["hook"], consent_doc(spec["consent"], deps, today), today, spec.get("phase", "plan")
                )
                if "codes" in row["expect"]:
                    self.assertEqual(codes, row["expect"]["codes"])
                if "first" in row["expect"]:
                    self.assertEqual(codes[0], row["expect"]["first"])

    def test_customer_retest_plan_has_no_dynamic(self):
        # 顧客の資産の retest は、承諾の記録の有無にかかわらず動的の計画を作らない（送信 0。3 要素と FT-M）
        home = lib.Home(mode="retest")
        try:
            home.set_target()
            state = home.state()
            from scope import plan as plan_mod

            loc = scope_guard.common.location(home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
            scope_doc = scope_guard.new_scope(home.deps, state, "customer", scope_guard.customer_block("株式会社サンプル"), None)
            scope_doc["environments"].append(build_env(ENVS["staging_yes"], lib.NOW.date()))
            scope_guard.save_scope(home.deps, loc, scope_doc, lib.RUN_ID)
            home.write_tmp(
                plan_mod.DYNAMIC_REQUESTS_FILE,
                {
                    "schema": plan_mod.DYNAMIC_REQUESTS_SCHEMA,
                    "run_id": lib.RUN_ID,
                    "env_id": "e1",
                    "requests": [{"finding_id": "BB-%s-0001" % state["target_key"][:8], "method": "GET", "url": "https://staging.example.com/", "check_class": "DYN-P-HEADERS"}],
                },
            )
            code, env = lib.call(plan_mod, ["plan", "make", "--run", lib.RUN_ID], home.deps)
            self.assertEqual(code, 0)
            self.assertIsNone(env["data"]["dynamic"])
            self.assertIn("CUSTOMER_DYNAMIC_UNSUPPORTED", env["reasons"])
            self.assertEqual(env["stop"]["code"], "CUSTOMER_DYNAMIC_UNSUPPORTED")
            from core import fixedtext

            self.assertIn(fixedtext.get("FT-M.customer"), env["display"])
        finally:
            home.close()


if __name__ == "__main__":
    unittest.main()
