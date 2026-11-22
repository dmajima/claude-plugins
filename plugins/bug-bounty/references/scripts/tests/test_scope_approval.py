# 承認の束縛（AC-08 の L1・INV-09・SC-7 の R-3）と権限モードの表示（U5・INV-19）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import fixedtext, jsonio, netpolicy  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

TARGET_KEY = "1" * 64
FINDINGS = ("BB-11111111-0001", "BB-11111111-0002")


def base_plan():
    requests = [
        {"plan_item_id": "i0001", "finding_id": FINDINGS[0], "method": "GET", "url": "https://staging.example.com/a", "check_class": "DYN-P-HEADERS", "derive": None},
        {"plan_item_id": "i0002", "finding_id": FINDINGS[1], "method": "HEAD", "url": "https://staging.example.com/b", "check_class": "DYN-P-HEADERS", "derive": None},
    ]
    plan = {
        "schema": "bb.plan/1",
        "run_id": lib.RUN_ID,
        "mode": "retest",
        "target_key": TARGET_KEY,
        "created_at": jsonio.iso_utc(lib.NOW),
        "areas": [],
        "inventory_sha256": None,
        "intel": {"query": False, "destinations": [], "public_count": 0, "excluded_count": 0, "list_sha256": None},
        "dynamic": common.dynamic_block("e1", "staging", requests, False),
        "variants": [],
        "deferred": 0,
        "limits": netpolicy.limits_copy(),
        "body": ["計画"],
    }
    rehash(plan, [{"label": "指摘 1 件", "finding_ids": [FINDINGS[0]]}])
    return plan


def rehash(plan, variants=None):
    variants = variants if variants is not None else [{"label": item["label"], "finding_ids": item["finding_ids"]} for item in plan["variants"]]
    plan["variants"] = []
    plan.pop("plan_hash", None)
    for raw in variants:
        variant = dict(raw)
        variant["plan_hash"] = common.variant_digest(plan, variant)
        plan["variants"].append(variant)
    plan["plan_hash"] = common.plan_digest(plan)
    return plan


def base_approval(plan, offset_s=10, expires_s=scope_guard.APPROVAL_TTL_S):
    created = lib.NOW + timedelta(seconds=offset_s)
    return {
        "schema": "bb.approval/1",
        "run_id": lib.RUN_ID,
        "plan_hash": plan["plan_hash"],
        "question_hash": "b" * 64,
        "choice": "実施（staging.example.com へ GET/HEAD 2 件・#3c4d）",
        "created_at": jsonio.iso_utc(created),
        "expires_at": jsonio.iso_utc(created + timedelta(seconds=expires_s)),
        "used_at": None,
        "permission_mode": "default",
        "local_declaration": False,
    }


def run_row(spec):
    plan = base_plan()
    if "plan_set" in spec:
        plan.update(spec["plan_set"])
        rehash(plan)
    approval = base_approval(plan, spec.get("approval_offset_s", 10), spec.get("approval_expires_s", scope_guard.APPROVAL_TTL_S))
    if spec.get("approval_plan_hash") == "one_byte":
        last = approval["plan_hash"][-1]
        approval["plan_hash"] = approval["plan_hash"][:-1] + ("0" if last != "0" else "1")
    elif spec.get("approval_plan_hash") == "variant":
        approval["plan_hash"] = plan["variants"][0]["plan_hash"]
    approval.update(spec.get("approval_set", {}))
    if "tamper_plan" in spec:
        plan.update(spec["tamper_plan"])
    now = lib.NOW + timedelta(seconds=spec.get("now_offset_s", 30))
    plan_hash = "f" * 64 if spec.get("plan_hash_arg") == "other" else None
    return scope_guard.check_approval(
        None if spec.get("no_approval") else approval, None if spec.get("no_plan") else plan, lib.RUN_ID, TARGET_KEY, now, plan_hash
    )


class ApprovalTable(unittest.TestCase):
    def test_ac08_rows(self):
        table = lib.load_table("ac08_scope_approval.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                ok, detail = run_row(row["input"])
                self.assertEqual(ok, row["expect"]["ok"])
                if "detail" in row["expect"]:
                    self.assertEqual(detail, row["expect"]["detail"])

    def test_variant_narrows_requests(self):
        # 変種の plan_hash は、その変種の指摘だけに絞った計画（件数と予定所要を計算し直したもの）の値
        plan = base_plan()
        narrowed = common.variant_plan(plan, plan["variants"][0])
        self.assertEqual(narrowed["dynamic"]["count"], 1)
        self.assertEqual([item["finding_id"] for item in narrowed["dynamic"]["requests"]], [FINDINGS[0]])
        self.assertNotEqual(plan["variants"][0]["plan_hash"], plan["plan_hash"])
        self.assertEqual(scope_guard.plan_hashes(plan), [plan["plan_hash"], plan["variants"][0]["plan_hash"]])
        broken = copy.deepcopy(plan)
        broken["variants"][0]["finding_ids"] = list(FINDINGS)
        self.assertEqual(scope_guard.plan_hashes(broken), [])


class PermissionModeDisplay(unittest.TestCase):
    def test_ac08_b2_rows(self):
        table = lib.load_table("ac08_scope_approval.json")
        hook_sentence = fixedtext.get("FT-B2.hook")
        mode_sentence = fixedtext.get("FT-B2.mode")
        for row in table["b2"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                hook = {"status": "confirmed", "detail": None} if spec["hook"] == "confirmed" else {"status": "not_confirmed", "detail": spec["hook"]}
                line = plan_mod.b2_line(hook, spec["mode"], spec["version"])
                self.assertTrue(line.startswith("検査の状態: フック"))
                self.assertNotIn(chr(0x3008), line)  # 差し込みの印は括弧ごと値に置き換える
                for part in expect["contains"]:
                    self.assertIn(part, line)
                self.assertEqual(hook_sentence in line, expect["hook_sentence"])
                self.assertEqual(mode_sentence in line, expect["mode_sentence"])
                self.assertEqual(plan_mod.harness_note(spec["mode"]) is not None, expect["harness_note"])

    def test_permission_mode_is_not_a_gate(self):
        # 0.1.0 は権限モードを拒否に使わない（U5）。動的確認を始められない理由に PERMISSION_MODE は出ない
        env = {
            "env_id": "e1",
            "class": "staging",
            "base_urls": ["https://staging.example.com/"],
            "allow": {"hosts": ["staging.example.com"], "cidrs": [], "ports": [443]},
            "local_declaration": None,
            "condition": {"answer": "yes", "at": jsonio.iso_utc(lib.NOW)},
            "admin_can_change": "yes",
            "layers": [],
            "edge_present": None,
            "ownership": None,
            "version_source": None,
            "consent_ref": "consent.json",
            "answers_valid_until": (lib.NOW.date() + timedelta(days=90)).isoformat(),
        }
        for mode in ("default", "acceptEdits", "auto", "bypassPermissions", None):
            codes = scope_guard.dynamic_codes("self", env, "interactive", True, None, lib.NOW.date())
            self.assertNotIn("PERMISSION_MODE", codes, mode)


class ConsumeApproval(unittest.TestCase):
    def test_single_use_through_registry(self):
        home = lib.Home(mode="retest")
        try:
            home.set_target()
            state = home.state()
            loc = common.location(home.deps, state, asset_class="self", create=True)
            plan = base_plan()
            plan["target_key"] = state["target_key"]
            rehash(plan)
            approval = base_approval(plan)
            common.write_registered(home.deps, loc, common.run_rel(lib.RUN_ID, "plan.json"), "plan", plan, lib.RUN_ID)
            common.write_registered(home.deps, loc, common.run_rel(lib.RUN_ID, "approval.json"), "approval", approval, lib.RUN_ID)
            home.clock.advance(30)
            ok, detail, used = scope_guard.consume_approval(home.deps, state, lib.RUN_ID, plan["plan_hash"])
            self.assertEqual((ok, detail), (True, None))
            self.assertIsNotNone(used["used_at"])
            ok, detail, _used = scope_guard.consume_approval(home.deps, state, lib.RUN_ID, plan["plan_hash"])
            self.assertEqual((ok, detail), (False, "used"))
        finally:
            home.close()

    def test_unregistered_approval_is_not_used(self):
        # 登録簿と一致しない承認の記録（書き換え）は使わない（INV-49）
        home = lib.Home(mode="retest")
        try:
            home.set_target()
            state = home.state()
            loc = common.location(home.deps, state, asset_class="self", create=True)
            plan = base_plan()
            plan["target_key"] = state["target_key"]
            rehash(plan)
            common.write_registered(home.deps, loc, common.run_rel(lib.RUN_ID, "plan.json"), "plan", plan, lib.RUN_ID)
            common.write_record(home.deps, loc, common.run_rel(lib.RUN_ID, "approval.json"), base_approval(plan))
            home.clock.advance(30)
            ok, detail, _used = scope_guard.consume_approval(home.deps, state, lib.RUN_ID, plan["plan_hash"])
            self.assertEqual((ok, detail), (False, "unverified"))
        finally:
            home.close()


if __name__ == "__main__":
    unittest.main()
