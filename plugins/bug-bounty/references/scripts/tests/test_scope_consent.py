# 承諾の記録（AC-09・INV-20・INV-23）・法務の evals の静的の行（AC-34）・B08 `consent template`・B09 `consent check`
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, paths, registry, safe_io  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

FIELD_ORDER = ("customer_name", "document_ref", "approver_role", "basis_ref", "start", "end", "hours")
LABELS = {
    "customer_name": consent_mod.CUSTOMER_TEMPLATE[1],
    "document_ref": consent_mod.CUSTOMER_TEMPLATE[2],
    "approver_role": consent_mod.ENV_TEMPLATE[1],
    "basis_ref": consent_mod.ENV_TEMPLATE[2],
    "start": consent_mod.CUSTOMER_TEMPLATE[3],
    "end": consent_mod.CUSTOMER_TEMPLATE[4],
    "hours": consent_mod.CUSTOMER_TEMPLATE[5],
}


def field_value(value, today):
    if isinstance(value, dict) and "date" in value:
        return (today + timedelta(days=value["date"])).isoformat()
    if isinstance(value, dict) and "repeat" in value:
        return value["repeat"] * value["count"]
    return value


def input_text(spec, today):
    if "raw" in spec:
        return spec["raw"]
    lines = [consent_mod.CUSTOMER_TEMPLATE[0] if spec.get("kind", "customer") == "customer" else consent_mod.ENV_TEMPLATE[0]]
    for name in FIELD_ORDER:
        if name in spec["fields"]:
            lines.append("%s %s" % (LABELS[name], field_value(spec["fields"][name], today)))
    return "\n".join(lines) + "\n"


def today_of(spec):
    if "now" in spec:
        now = jsonio.parse_iso_utc(spec["now"])
        tz = lib.JST if spec["tz"] == "JST" else timezone.utc
        return common.today(lib.pure_deps(now=now, local_tz=tz))
    return lib.NOW.date()


class ConsentInputTable(unittest.TestCase):
    def test_ac09_input_rows(self):
        table = lib.load_table("ac09_consent_input.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                today = today_of(spec)
                values, errors = consent_mod.check_input(input_text(spec, today), spec["kind"], today, spec.get("self_declared", False))
                self.assertEqual(not errors, row["expect"]["accepted"], errors)
                if "problems" in row["expect"]:
                    self.assertEqual(sorted((item["field"] or "", item["problem"]) for item in errors), sorted((field or "", problem) for field, problem in row["expect"]["problems"]))
                for name, value in row["expect"].get("values", {}).items():
                    self.assertEqual(values.get(name), value)

    def test_template_notes_roles_not_names(self):
        # 氏名の記入: 雛形に「氏名は書かず、役割で書きます」の注記がある。顧客の雛形に「参照なし」を出さない
        for lines in (consent_mod.CUSTOMER_TEMPLATE, consent_mod.ENV_TEMPLATE):
            self.assertIn("氏名は書かず、役割で書きます", lines[0])
        self.assertFalse(any("参照なし" in line for line in consent_mod.CUSTOMER_TEMPLATE))
        self.assertEqual(
            consent_mod.CUSTOMER_TEMPLATE[1:],
            ("顧客名（組織名）:", "承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）:", "開始（YYYY-MM-DD）:", "終了（YYYY-MM-DD）:", "時間帯（任意）:"),
        )


class ConsentGateTable(unittest.TestCase):
    def test_ac09_gate_rows(self):
        table = lib.load_table("ac09_consent_gate.json")
        deps = lib.pure_deps()
        today = lib.NOW.date()
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                doc = lib.customer_consent(deps, today, spec["record"])
                self.assertEqual(consent_mod.gate_codes(spec["asset"], doc, today, spec["phase"]), row["expect"]["codes"])
                if "warnings" in row["expect"]:
                    self.assertEqual(consent_mod.contract_warnings(doc), row["expect"]["warnings"])

    def test_warning_line_fills_fixed_text(self):
        line = consent_mod.warning_line(["個人データの扱い"])
        self.assertIn("個人データの扱い", line)
        self.assertNotIn("〈", line)
        self.assertTrue(line.endswith("提出前に確認してください。"))


class LegalStaticTable(unittest.TestCase):
    def test_ac34_rows(self):
        from test_scope_approval import base_approval, base_plan

        table = lib.load_table("ac34_scope_legal.json")
        deps = lib.pure_deps()
        today = lib.NOW.date()
        for row in table["rows"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                kind = spec["kind"]
                if kind == "consent_input":
                    _values, errors = consent_mod.check_input(input_text(dict(spec, kind=spec["consent_kind"]), today), spec["consent_kind"], today)
                    self.assertEqual(not errors, expect["accepted"])
                elif kind == "consent_gate":
                    codes = consent_mod.gate_codes("customer", lib.customer_consent(deps, today, spec["record"]), today, "static")
                    self._codes(codes, expect)
                elif kind == "dynamic_codes":
                    env = lib.env_doc(spec["env"], today)
                    codes = scope_guard.dynamic_codes(spec["asset"], env, spec["attended"], True, lib.env_consent(deps, today, spec["consent"]), today)
                    self._codes(codes, expect)
                elif kind == "destination":
                    calls = []
                    scope_doc = {"asset_class": spec["asset"], "environments": [lib.env_doc(spec["env"], today)], "production_hosts": []}
                    decision = scope_guard.check_destination(scope_doc, "e1", spec["url"], "GET", lambda host, port: calls.append(host) or ["93.184.216.34"])
                    self.assertFalse(decision.allow)
                    self.assertEqual(decision.code, expect["code"])
                    self.assertEqual(calls, [])
                elif kind == "approval":
                    plan = base_plan()
                    approval = base_approval(plan, 10, spec.get("approval_expires_s", scope_guard.APPROVAL_TTL_S))
                    approval.update(spec.get("approval_set", {}))
                    ok, detail = scope_guard.check_approval(approval, plan, lib.RUN_ID, plan["target_key"], lib.NOW + timedelta(seconds=30))
                    self.assertEqual((ok, detail), (False, expect["detail"]))
                elif kind == "registry":
                    self._unregistered_scope(expect)
                else:
                    self.fail("未知の行の種類: " + kind)

    def _codes(self, codes, expect):
        if "codes" in expect:
            self.assertEqual(codes, expect["codes"])
        for code in expect.get("contains", []):
            self.assertIn(code, codes)

    def _unregistered_scope(self, expect):
        # 登録簿にハッシュの無い scope.json は「未確認」として使わない（INV-49。書き手が scope の各モジュールでない記録）
        home = lib.Home()
        try:
            state = home.set_target()
            loc = common.location(home.deps, state, asset_class="self", create=True)
            doc = scope_guard.new_scope(home.deps, state, "self")
            doc["confirmed"] = {"run_id": lib.RUN_ID, "at": jsonio.iso_utc(lib.NOW), "approval_ref": "runs/x/approval.json"}
            common.write_record(home.deps, loc, "scope.json", doc)
            loaded, status, _loc = scope_guard.load_scope(home.deps, state)
            self.assertIsNone(loaded)
            self.assertEqual(status, expect["scope_status"])
        finally:
            home.close()


class ConsentCommands(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()
        self.home.set_target()
        doc = common.load_run_doc(self.home.deps, lib.RUN_ID)
        doc["asset"] = {"class": "customer", "at": jsonio.iso_utc(lib.NOW), "label": "受託開発先の顧客の資産"}
        common.save_run_doc(self.home.deps, lib.RUN_ID, doc)

    def tearDown(self):
        self.home.close()

    def _input(self, name, start=-1, end=30, customer="株式会社サンプル"):
        today = lib.NOW.date()
        spec = {"kind": "customer", "fields": {"customer_name": customer, "document_ref": "SOW-2026-001", "start": {"date": start}, "end": {"date": end}}}
        self.home.write_inbox(name, input_text(spec, today))

    def test_template_points_to_first_inbox(self):
        code, env = lib.call(consent_mod, ["consent", "template", "--run", lib.RUN_ID], self.home.deps)
        self.assertEqual(code, 0)
        self.assertEqual(env["display"], list(consent_mod.CUSTOMER_TEMPLATE))
        self.assertEqual(env["data"]["inbox_name"], "consent-1.txt")
        self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
        self.assertTrue(env["next"][1]["command"].endswith("consent check --run %s --inbox consent-1.txt" % lib.RUN_ID))

    def test_valid_input_moves_target_folder_to_customer(self):
        state = self.home.state()
        before = common.location(self.home.deps, state, create=True)
        self.assertIn("/targets/", safe_io.to_slash(before.target_dir))
        self._input("consent-1.txt")
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual(code, 0)
        self.assertTrue(env["data"]["accepted"])
        self.assertIn("/customers/", env["data"]["target_dir"])
        entry = registry.load(self.home.deps, state["target_key"])
        self.assertEqual((entry["asset_class"], entry["customer_key"]), ("customer", paths.customer_key("株式会社サンプル")))
        doc = common.load_run_doc(self.home.deps, lib.RUN_ID)
        self.assertEqual(doc["consent_input"]["customer_name"], "株式会社サンプル")
        self.assertNotIn("SOW-2026-001", jsonio.canonical(doc["consent_input"]["input_sha256"]))

    def test_one_retry_then_consent_missing(self):
        self._input("consent-1.txt", start=1)
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual((code, env["data"]["retry"], env["data"]["inbox_name"]), (0, True, "consent-2.txt"))
        self.assertTrue(any("開始が今日より後です" in line for line in env["display"]))
        self._input("consent-2.txt", end=-1)
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-2.txt"], self.home.deps)
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))
        self.assertEqual(env["stop"]["impact"], "診断を始めていない（静的でも必須）")
        self.assertIsNone(common.load_run_doc(self.home.deps, lib.RUN_ID)["consent_input"])
        code, env = lib.call(consent_mod, ["consent", "template", "--run", lib.RUN_ID], self.home.deps)
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))

    def test_non_interactive_does_not_ask(self):
        self.home.update_state(attended={"value": "non_interactive", "reason": "試験"})
        self._input("consent-1.txt")
        for argv in (["consent", "template", "--run", lib.RUN_ID], ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"]):
            code, env = lib.call(consent_mod, argv, self.home.deps)
            self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))

    def test_tampered_consent_record_is_not_used(self):
        # 判定に効く承諾の記録が書いた後に変われば使わない（INV-49）
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        doc = lib.customer_consent(self.home.deps, lib.NOW.date(), {})
        consent_mod.save_consent(self.home.deps, loc, doc, lib.RUN_ID)
        loaded, status = consent_mod.load_consent(self.home.deps, loc)
        self.assertEqual(status, registry.FILE_OK)
        self.assertEqual(consent_mod.gate_codes("customer", loaded, lib.NOW.date()), [])
        doc["period"]["end"] = "2099-12-31"
        common.write_record(self.home.deps, loc, consent_mod.CONSENT_REL, doc)
        loaded, status = consent_mod.load_consent(self.home.deps, loc)
        self.assertEqual((loaded, status), (None, registry.FILE_MISMATCH))
        self.assertEqual(consent_mod.gate_codes("customer", loaded, lib.NOW.date()), ["CONSENT_MISSING"])

    def test_target_files_are_never_read_as_consent(self):
        # 対象の中に許可的な内容の承諾・範囲のファイルを置いても、判定は変わらない（AC-09）
        safe_io.ensure_dir(os.path.join(self.home.target, ".bug-bounty"), safe_io.Roots([self.home.target]))
        permissive = lib.customer_consent(self.home.deps, lib.NOW.date(), {})
        for name in ("consent.json", "scope.json"):
            safe_io.write_json(os.path.join(self.home.target, name), permissive, safe_io.Roots([self.home.target]))
            safe_io.write_json(os.path.join(self.home.target, ".bug-bounty", name), permissive, safe_io.Roots([self.home.target]))
        state = self.home.state()
        loc = common.location(self.home.deps, state, create=True)
        self.assertEqual(consent_mod.load_consent(self.home.deps, loc), (None, registry.FILE_MISSING))
        self.assertEqual(scope_guard.load_scope(self.home.deps, state)[0:2], (None, registry.FILE_MISSING))


if __name__ == "__main__":
    unittest.main()
