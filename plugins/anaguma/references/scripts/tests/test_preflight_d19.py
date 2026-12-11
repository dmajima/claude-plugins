# D19 の判定の表（AC-45・INV-17・INV-18・INV-34・INV-35・INV-41。spec 5.5・08-impl-contracts の 6.2）
# preflight.evaluate はモード × cwd の位置 × 資産区分 × 対象の設定・基準・承諾から、開始の可否・停止のコード（6.2 の順）・
# フェーズごとの扱い（静的・外部照会・動的）・②での続行確認の要否を返す純粋関数
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import itertools
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import reasons  # noqa: E402
from preflight import mode, preflight  # noqa: E402

import preflight_testlib as tl  # noqa: E402

DEFAULTS = {"scope_confirmed": False, "config_found": False, "claude_md": False, "env_override": False, "baseline": None, "consent": [], "remote": None}
MODES = (mode.INTERACTIVE, mode.NON_INTERACTIVE, mode.UNDETERMINED)
ASSETS = ("self", "company", "customer", "unknown")


def run_row(values):
    merged = dict(DEFAULTS, **values)
    return preflight.evaluate(
        merged["mode"],
        merged["cwd"],
        merged["asset"],
        scope_confirmed=merged["scope_confirmed"],
        config_found=merged["config_found"],
        claude_md=merged["claude_md"],
        env_override=merged["env_override"],
        baseline_status=merged["baseline"],
        consent_codes=merged["consent"],
        remote_status=merged["remote"],
    )


class D19Table(unittest.TestCase):
    def test_ac45_d19_rows(self):
        rows = tl.load_table("ac45_d19.json")
        self.assertGreaterEqual(len(rows), 94)
        for row in rows:
            with self.subTest(id=row["id"]):
                got = run_row(row["input"])
                expect = row["expect"]
                self.assertEqual(got["start"], expect["start"])
                self.assertEqual(got["codes"], expect["codes"])
                self.assertEqual(got["stop_code"], expect["codes"][0] if expect["codes"] else None)
                self.assertEqual([got["phases"]["static"], got["phases"]["query"], got["phases"]["dynamic"]], expect["phases"])
                self.assertEqual(got["dynamic_reasons"], expect["dyn"])
                self.assertEqual(got["needs_confirmation"], expect["confirm"])
                if "warnings" in expect:
                    self.assertEqual(got["warnings"], expect["warnings"])
                if "pending" in expect:
                    self.assertEqual(got["asset_pending"], expect["pending"])

    def test_every_base_cell_is_in_the_table(self):
        # モード 3 × cwd の位置 3 × 資産区分 4 の 36 セルが、副条件なしの行として表にある（全セルの網羅）
        rows = tl.load_table("ac45_d19.json")
        seen = set()
        extra = ("config_found", "claude_md", "env_override", "consent", "remote")
        for row in rows:
            values = row["input"]
            if any(values.get(name) for name in extra):
                continue
            seen.add((values["mode"], values["cwd"], values["asset"]))
        for cell in itertools.product(MODES, preflight.POSITIONS, ASSETS):
            with self.subTest(cell=cell):
                self.assertIn(cell, seen)


class D19Invariants(unittest.TestCase):
    """表の外の組み合わせでも成り立つ約束（全組み合わせを機械的に回す）"""

    def combos(self):
        for attended, position, asset, confirmed, found, md, env, base in itertools.product(
            MODES, preflight.POSITIONS, ASSETS + (None,), (False, True), (False, True), (False, True), (False, True),
            (None, "unrecorded", "match", "changed", "uncomputable"),
        ):
            yield {
                "mode": attended, "cwd": position, "asset": asset, "scope_confirmed": confirmed, "config_found": found,
                "claude_md": md, "env_override": env, "baseline": base,
            }

    def test_codes_are_emittable_and_in_run_order(self):
        book = reasons.book()
        order = list(reasons.RUN_ORDER)
        for values in self.combos():
            got = run_row(values)
            for code in got["codes"]:
                book.check_emittable(code)
            self.assertEqual(got["codes"], sorted(got["codes"], key=order.index))
            for code in got["dynamic_reasons"]:
                book.check_emittable(code)

    def test_inv17_no_dynamic_when_not_interactive(self):
        for values in self.combos():
            if values["mode"] == mode.INTERACTIVE:
                continue
            got = run_row(values)
            self.assertNotEqual(got["phases"]["dynamic"], preflight.PHASE_RUN, values)
            self.assertNotEqual(got["phases"]["query"], preflight.PHASE_RUN, values)

    def test_inv18_inv35_non_interactive_inside(self):
        # 非対話で cwd が対象の配下のとき、開始してよいのは自身・自社で基準が一致するときだけ（顧客・出所不明・基準なし・不一致は 0）
        for values in self.combos():
            if values["mode"] == mode.INTERACTIVE or values["cwd"] != preflight.POSITION_INSIDE:
                continue
            got = run_row(values)
            if got["start"]:
                self.assertIn(values["asset"], ("self", "company"), values)
                self.assertEqual(values["baseline"], "match", values)
                self.assertTrue(values["scope_confirmed"], values)
                self.assertFalse(values["env_override"], values)

    def test_inv41_env_override_inside_never_starts(self):
        for values in self.combos():
            if values["cwd"] != preflight.POSITION_INSIDE or not values["env_override"]:
                continue
            got = run_row(values)
            self.assertFalse(got["start"], values)
            self.assertEqual(got["stop_code"], "TARGET_ENV_OVERRIDE", values)

    def test_env_override_outside_has_no_effect(self):
        for values in self.combos():
            if values["cwd"] == preflight.POSITION_INSIDE or not values["env_override"]:
                continue
            other = dict(values, env_override=False)
            self.assertEqual(run_row(values)["codes"], run_row(other)["codes"], values)

    def test_customer_inside_interactive_with_config_never_starts(self):
        for values in self.combos():
            if values["mode"] != mode.INTERACTIVE or values["cwd"] != preflight.POSITION_INSIDE:
                continue
            if values["asset"] != "customer" or not values["config_found"]:
                continue
            self.assertIn("CWD_IN_TARGET", run_row(values)["codes"], values)

    def test_unknown_asset_never_starts(self):
        for values in self.combos():
            if values["asset"] != "unknown":
                continue
            got = run_row(values)
            self.assertFalse(got["start"], values)
            self.assertIn("ASSET_CLASS_UNKNOWN", got["codes"], values)

    def test_ancestor_is_outside(self):
        # LD-48: cwd が対象の祖先なら、対象の外と同じ判定（警告 cwd_is_ancestor だけが増える）
        for values in self.combos():
            if values["cwd"] != preflight.POSITION_ANCESTOR:
                continue
            got = run_row(values)
            outside = run_row(dict(values, cwd=preflight.POSITION_OUTSIDE))
            self.assertEqual((got["codes"], got["phases"], got["needs_confirmation"]), (outside["codes"], outside["phases"], outside["needs_confirmation"]))
            self.assertIn("cwd_is_ancestor", got["warnings"])

    def test_undetermined_differs_from_non_interactive_only_in_reason(self):
        for values in self.combos():
            if values["mode"] != mode.UNDETERMINED:
                continue
            got = run_row(values)
            other = run_row(dict(values, mode=mode.NON_INTERACTIVE))
            self.assertEqual((got["codes"], got["phases"]), (other["codes"], other["phases"]))
            self.assertEqual(
                [code for code in got["dynamic_reasons"] if code != "MODE_UNDETERMINED"],
                [code for code in other["dynamic_reasons"] if code != "NON_INTERACTIVE"],
            )


class RemoteInvariants(unittest.TestCase):
    """確認済みの範囲のリモートと今の対象のリモートが違う・読めないとき（F-2。全組み合わせ）"""

    def combos(self):
        for attended, position, asset, confirmed, remote, base in itertools.product(
            MODES, preflight.POSITIONS, ASSETS + (None,), (False, True), (None, "match", "changed", "unknown"),
            (None, "unrecorded", "match", "changed"),
        ):
            yield {"mode": attended, "cwd": position, "asset": asset, "scope_confirmed": confirmed, "remote": remote, "baseline": base}

    def test_non_interactive_never_starts_when_remote_differs(self):
        for values in self.combos():
            if values["mode"] == mode.INTERACTIVE or values["remote"] not in ("changed", "unknown"):
                continue
            got = run_row(values)
            self.assertFalse(got["start"], values)
            self.assertIn("SCOPE_UNCONFIRMED", got["codes"], values)

    def test_interactive_is_not_stopped_by_remote(self):
        for values in self.combos():
            if values["mode"] != mode.INTERACTIVE:
                continue
            self.assertEqual(run_row(values)["codes"], run_row(dict(values, remote=None))["codes"], values)

    def test_match_is_same_as_no_remote_check(self):
        for values in self.combos():
            if values["remote"] != "match":
                continue
            got = run_row(values)
            other = run_row(dict(values, remote=None))
            self.assertEqual((got["codes"], got["phases"], got["warnings"]), (other["codes"], other["phases"], other["warnings"]), values)


class SortRunCodes(unittest.TestCase):
    def test_order_of_6_2(self):
        codes = ["CONTRACT_UNCONFIRMED", "CWD_IN_TARGET", "TARGET_ENV_OVERRIDE", "CONSENT_EXPIRED", "SCOPE_UNCONFIRMED", "CWD_IN_TARGET"]
        self.assertEqual(
            preflight.sort_run_codes(codes),
            ["TARGET_ENV_OVERRIDE", "SCOPE_UNCONFIRMED", "CWD_IN_TARGET", "CONSENT_EXPIRED", "CONTRACT_UNCONFIRMED"],
        )
