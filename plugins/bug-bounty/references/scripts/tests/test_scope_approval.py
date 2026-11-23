# 承認の束縛（AC-08 の L1・INV-09・SC-7 の R-3）と権限モードの表示（U5・INV-19）・承認画面の要求ごとの表示（LD-54 の (2)）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import re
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


DISPLAY_BASE = "http://127.0.0.1:8080"


def display_finding(number):
    return None if number is None else "BB-11111111-%04d" % number


def display_requests(spec):
    """表の行の要求を計画の要求の形にする。make の行は上限の定数から作る（groups: MAX_LISTED_GROUPS + 値 の群、
    path_len: 長さ MAX_LISTED_PATH + 値 の経路の 1 件）"""
    make = spec.get("make")
    if make is None:
        raw = spec["requests"]
    elif "groups" in make:
        raw = [{"f": k, "c": "DYN-P-HEADERS", "m": "GET", "path": "/p%d" % k, "q": None} for k in range(1, plan_mod.MAX_LISTED_GROUPS + make["groups"] + 1)]
    else:
        raw = [{"f": 1, "c": "DYN-P-HEADERS", "m": "GET", "path": "/" + "a" * (plan_mod.MAX_LISTED_PATH - 1 + make["path_len"]), "q": None}]
    requests = []
    for index, item in enumerate(raw):
        url = DISPLAY_BASE + item["path"] + ("?" + item["q"] if item["q"] else "")
        requests.append(
            {"plan_item_id": "i%04d" % (index + 1), "finding_id": display_finding(item["f"]), "method": item["m"], "url": url, "check_class": item["c"], "derive": None}
        )
        if item.get("h"):
            # 手掛かりから作った要求（LD-59 の (1)。B24 が写す hint_run_id）
            requests[-1]["hint_run_id"] = item["h"]
    return requests


def display_fill(text, classes):
    """{F1} → 指摘の ID、{L:クラス} → check_label の名前"""
    text = re.sub(r"\{F([0-9]+)\}", lambda match: display_finding(int(match.group(1))), text)
    return re.sub(r"\{L:([A-Z0-9-]+)\}", lambda match: plan_mod.check_label(match.group(1), classes), text)


def query_values(requests):
    """要求の URL のクエリの値（百分率符号化のまま）。表示に出てはならない"""
    values = []
    for item in requests:
        query = item["url"].partition("?")[2]
        for part in query.split("&") if query else []:
            value = part.partition("=")[2]
            if len(value) >= 4:
                values.append(value)
    return values


class RequestDisplayTable(unittest.TestCase):
    """承認画面の要求ごとの表示（LD-54 の (2)・U10）: retest の計画本文の 2 行目は、計画ダイジェストに含まれる要求
    （dynamic.requests）だけから作り、群ごとに経路・パラメータ・確認のクラス・件数を出す。送る値は出さず、確認のクラスの
    名前で示す。群が多い・経路が長い・表示できない文字があるときは、確認のクラスごとの件数でまとめる"""

    def setUp(self):
        self.classes = plan_mod._dynamic_classes()

    def test_ac08_request_display_rows(self):
        table = lib.load_table("ac08_scope_request_display.json")
        for row in table["rows"]:
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                requests = display_requests(row["input"])
                dynamic = common.dynamic_block("e1", "local", requests, False)
                line = plan_mod.content_line(dynamic, self.classes)
                self.assertTrue(line.startswith("内容: "))
                self.assertTrue(line.endswith("。" + plan_mod.NOT_SENT))
                self.assertIn("計 %d 件（" % dynamic["count"], line)
                self.assertEqual(plan_mod.DETAIL_IN_PLAN in line, not expect["listed"])
                self.assertEqual(sum(group["count"] for group in plan_mod.request_groups(dynamic)), dynamic["count"])
                for part in expect["contains"]:
                    self.assertIn(display_fill(part, self.classes), line)
                for part in expect.get("absent", []) + query_values(requests):
                    self.assertNotIn(part, line)

    def test_class_names_come_from_the_class_table(self):
        # 確認のクラスは dynamic-classes.json の title で示す（ID のままにしない）。版の識別子の要求は「版の確認」
        for class_id in ("DYN-A-XSS-REFL", "DYN-A-REDIRECT", "DYN-A-HDRINJ", "DYN-A-ERROR", "DYN-A-SQLI-CMP", "DYN-A-PATH", "DYN-P-HEADERS"):
            with self.subTest(class_id=class_id):
                label = plan_mod.check_label(class_id, self.classes)
                self.assertEqual(label, self.classes[class_id]["title"])
                self.assertNotEqual(label, class_id)
        self.assertEqual(plan_mod.check_label(plan_mod.VERSION_CLASS, self.classes), "版の確認")
        self.assertEqual(plan_mod.check_label(plan_mod.OWNERSHIP_CLASS, self.classes), "所有確認")
        self.assertEqual(plan_mod.check_label("DYN-X-UNKNOWN", self.classes), "DYN-X-UNKNOWN")

    def test_longest_lines_fit_the_body(self):
        # 上限いっぱいの群ごとの表示と、すべての確認のクラスをまとめた表示が、計画本文の 1 行の上限（PLAN_SPEC）に収まる
        limit = plan_mod.PLAN_SPEC.required["body"].item.max_len
        longest = max(self.classes, key=lambda class_id: len(plan_mod.check_label(class_id, self.classes)))
        params = "&".join("%s=v" % name for name in ("x" * (plan_mod.MAX_LISTED_PARAMS // 2 - 1), "y" * (plan_mod.MAX_LISTED_PARAMS // 2 - 1)))
        path = "/" + "a" * (plan_mod.MAX_LISTED_PATH - 1)
        # 監査の時点の文も上限いっぱい（MAX_HINT_RUNS を超える数の run_id）にする
        runs = ["r2026110%dT010000Z-%08x" % (k, k) for k in range(1, plan_mod.MAX_HINT_RUNS + 2)]
        requests = [
            {"plan_item_id": "i%04d" % k, "finding_id": display_finding(k), "method": "HEAD", "url": DISPLAY_BASE + path + "?" + params, "check_class": longest, "derive": None,
             "hint_run_id": runs[k % len(runs)]}
            for k in range(1, plan_mod.MAX_LISTED_GROUPS + 1)
        ]
        line = plan_mod.content_line(common.dynamic_block("e1", "local", requests, False), self.classes)
        self.assertNotIn(plan_mod.DETAIL_IN_PLAN, line)
        self.assertIn(" ほか 1 件 のコード", line)
        self.assertLessEqual(len(line), limit)
        every = list(self.classes) + [plan_mod.VERSION_CLASS, plan_mod.OWNERSHIP_CLASS]
        requests = [
            {"plan_item_id": "i%04d" % (k + 1), "finding_id": display_finding(k + 1), "method": "GET", "url": DISPLAY_BASE + "/", "check_class": class_id, "derive": None,
             "hint_run_id": runs[k % len(runs)]}
            for k, class_id in enumerate(every)
        ]
        line = plan_mod.content_line(common.dynamic_block("e1", "local", requests, False), self.classes)
        self.assertIn(plan_mod.DETAIL_IN_PLAN, line)
        self.assertLessEqual(len(line), limit)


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
