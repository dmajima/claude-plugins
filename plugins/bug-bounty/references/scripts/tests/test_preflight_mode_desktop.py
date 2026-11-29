# 対話の判定の Desktop の面の表（AC-45 の追加。12-desktop-cowork-design の 3.2.2・LD-113 の (1)(2)(4)(6)・INV-B）
# - 表 tables/ac45_mode_desktop.json: 面 × 入口の値（観測した対話の値・人のいない動かし方の値・どの一覧にも無い値）× ATTENDED ×
#   窓 × 前の値（B13・結び付いた対話）× 面の表（読めない・desktop-code の provisional が偽）を、mode.provisional_allowed と
#   mode.decide に通す。確認中は cowork と、観測した入口の値の desktop-code だけ。"0" と引数は確認中にしない。CLI は今のまま
# - 表示（mode.label）: 確認中・上がった後・照らし直しに落ちた後
# - B05 の関門（preflight.evaluate）: 確認中は「質問を出してよい側」（初回でも SCOPE_UNCONFIRMED で止めない）。Cowork の非対話は
#   登録した範囲を確認済みとして扱わない（K1。LD-126 の (2)）
# - B05 の通し（preflight.run_envelope）: 面の判定の記録と窓と面の表から確認中を state.json と窓の印に書く。Cowork の非対話は
#   承認記録つきの範囲があっても SCOPE_UNCONFIRMED で止まる
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import askbind, output, window  # noqa: E402
from preflight import mode, preflight  # noqa: E402

import preflight_testlib as tl  # noqa: E402
import split_support  # noqa: E402

RUN = tl.RUN
with open(os.path.join(tl.TABLES, "ac45_mode_desktop.json"), "r", encoding="utf-8") as _handle:
    TABLE = json.load(_handle)
VALUES = TABLE["values"]
BOUND_AT = "2026-11-23T03:00:05.000Z"
_REASONS = {"cli": "host_cli", "desktop-code": "host_desktop", "cowork": "vm_cowork"}


def profiles_for(kind=None):
    """試験の入口の値を観測したことにした面の表（ok）・読めない（unreadable は None）・desktop-code の provisional が偽"""
    if kind == "unreadable":
        return None
    changes = [
        ("desktop-code", "entrypoints", [VALUES["observed"]["desktop-code"]]),
        ("desktop-code", "unattended_entrypoints", [VALUES["auto"]["desktop-code"]]),
        ("cowork", "entrypoints", [VALUES["observed"]["cowork"]]),
        ("cowork", "unattended_entrypoints", [VALUES["auto"]["cowork"]]),
    ]
    if kind == "desktop_off":
        changes.append(("desktop-code", "provisional", False, "decided"))
    return split_support.profiles_with(*changes)


def entry_of(surface_name, token):
    if token is None:
        return None
    if token == "unlisted":
        return VALUES["unlisted"]
    table = VALUES[token]
    return table.get(surface_name) or table["desktop-code"]


def surface_record(surface_name, entry, provisional=None, profiles=None):
    """B03 の面の判定の記録（state.json の surface）。provisional を省けば surface.decide と同じ規則で決める"""
    if surface_name is None:
        return None
    if surface_name == "unknown":
        return {"name": "unknown", "provisional": False, "base": "home", "topology": "same", "side": None, "entrypoint": entry, "reason": "no_record"}
    if provisional is None:
        provisional = (
            surface_name in ("desktop-code", "cowork")
            and profiles is not None
            and entry in profiles.entrypoints(surface_name)
            and entry not in profiles.unattended(surface_name)
        )
    cowork = surface_name == "cowork"
    return {
        "name": surface_name,
        "provisional": bool(provisional),
        "base": "work" if cowork else "home",
        "topology": "split" if cowork else "same",
        "side": "vm" if cowork else "host",
        "entrypoint": entry,
        "reason": _REASONS[surface_name],
    }


def provisional_attended(reason=mode.REASON_MISSING):
    return {"value": mode.UNDETERMINED, "reason": reason, "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True}


def bound_attended():
    return askbind.bound_attended(provisional_attended(), "toolu_test_0001", "a" * 64, "asset", BOUND_AT)


def previous_of(kind):
    if kind is None:
        return None
    if kind == "downgraded":
        return mode.downgrade({"value": mode.INTERACTIVE, "reason": mode.REASON_ATTENDED, "code": None, "entrypoint": None})
    if kind == "bound":
        return bound_attended()
    if kind == "forged_bound":
        return {"value": mode.INTERACTIVE, "reason": mode.REASON_BOUND, "code": None, "entrypoint": None}
    raise AssertionError(kind)


def environ(values):
    env = {}
    if values.get("attended") is not None:
        env[mode.ATTENDED_VAR] = values["attended"]
    return env


class DesktopTable(unittest.TestCase):
    def test_ac45_desktop_rows(self):
        rows = TABLE["rows"]
        self.assertGreaterEqual(len(rows), 34)
        for row in rows:
            with self.subTest(id=row["id"]):
                values = row["input"]
                profiles = profiles_for(values.get("profiles"))
                entry = entry_of(values["surface"], values["entrypoint"])
                record = surface_record(values["surface"], entry, values.get("surface_provisional"), profiles_for())
                allowed = mode.provisional_allowed(record, values["window"], profiles)
                got = mode.decide(environ(values), values.get("arg", False), previous_of(values.get("previous")), provisional=allowed)
                expect = row["expect"]
                self.assertEqual((got["value"], got["reason"], got["code"]), (expect["value"], expect["reason"], expect["code"]))
                self.assertEqual(mode.is_provisional(got), expect["provisional"])
                self.assertEqual(mode.is_interactive(got), expect["value"] == mode.INTERACTIVE)
                if expect["provisional"]:
                    self.assertIs(got["provisional"], True)
                else:
                    self.assertNotEqual(got.get("provisional"), True)

    def test_zero_and_argument_are_never_provisional(self):
        record = surface_record("cowork", VALUES["observed"]["cowork"], profiles=profiles_for())
        allowed = mode.provisional_allowed(record, True, profiles_for())
        self.assertTrue(allowed)
        for env, arg in (({mode.ATTENDED_VAR: "0"}, False), ({}, True), ({mode.ATTENDED_VAR: "0"}, True)):
            with self.subTest(env=env, arg=arg):
                got = mode.decide(env, arg, None, provisional=True)
                self.assertEqual(got["value"], mode.NON_INTERACTIVE)
                self.assertFalse(mode.is_provisional(got))

    def test_only_exact_1_is_interactive_even_when_provisional(self):
        # INV-34: 確認中を許す面でも、対話になる値は "1" だけ（ほかは確認中か非対話）
        for value in ("1", "0", "", "01", "1 ", " 1", "true", "yes", "+1"):
            with self.subTest(value=repr(value)):
                got = mode.decide({mode.ATTENDED_VAR: value}, False, None, provisional=True)
                self.assertEqual(mode.is_interactive(got), value == "1")

    def test_provisional_allowed_refuses_odd_shapes(self):
        profiles = profiles_for()
        good = surface_record("desktop-code", VALUES["observed"]["desktop-code"], profiles=profiles)
        self.assertTrue(mode.provisional_allowed(good, True, profiles))
        for window_open in (False, None, 1, "true"):
            with self.subTest(window=window_open):
                self.assertFalse(mode.provisional_allowed(good, window_open, profiles))
        for record in (None, [], "desktop-code", dict(good, entrypoint="bad value"), dict(good, entrypoint=5), dict(good, provisional="true")):
            with self.subTest(record=record):
                self.assertFalse(mode.provisional_allowed(record, True, profiles))
        self.assertFalse(mode.provisional_allowed(good, True, object()))


class Labels(unittest.TestCase):
    def test_provisional_labels(self):
        self.assertEqual(
            mode.label(provisional_attended()),
            "対話か非対話か: 確認中（CLAUDE_CODE_SESSION_ATTENDED が無いため、最初の確認への回答で決めます）",
        )
        self.assertIn("空のため", mode.label(provisional_attended(mode.REASON_EMPTY)))
        self.assertIn("想定外の値のため", mode.label(provisional_attended(mode.REASON_UNEXPECTED)))
        failed = askbind.provisional_again(bound_attended(), "used_missing")
        self.assertTrue(mode.label(failed).startswith("対話か非対話か: 確認中（"))
        self.assertIn("照らし直せない", mode.label(failed))

    def test_bound_label_and_window_view(self):
        bound = bound_attended()
        self.assertEqual(mode.label(bound), "対話か非対話か: 対話（最初の確認の回答がフックの記録と結び付いた）")
        self.assertEqual(mode.window_view(bound), {"value": mode.INTERACTIVE, "reason": mode.REASON_BOUND})
        forged = previous_of("forged_bound")
        self.assertFalse(mode.is_interactive(forged))
        self.assertTrue(mode.label(forged).startswith("対話か非対話か: 判別できないため非対話として扱う"))


class Gates(unittest.TestCase):
    """B05 の関門（preflight.evaluate）"""

    def evaluate(self, attended, **extra):
        values = {"position": preflight.POSITION_OUTSIDE}
        values.update(extra)
        return preflight.evaluate(attended, **values)

    def test_provisional_goes_on_to_the_questions(self):
        got = self.evaluate(mode.UNDETERMINED, provisional=True)
        self.assertEqual((got["start"], got["codes"], got["asset_pending"], got["provisional"]), (True, [], True, True))
        plain = self.evaluate(mode.UNDETERMINED)
        self.assertEqual((plain["start"], plain["codes"]), (False, ["SCOPE_UNCONFIRMED"]))
        # 確認中は undetermined のときだけ効く（"0" や引数の非対話は確認中にしない）
        zero = self.evaluate(mode.NON_INTERACTIVE, provisional=True)
        self.assertEqual((zero["start"], zero["provisional"]), (False, False))

    def test_provisional_inside_target_is_judged_like_interactive(self):
        inside = {"position": preflight.POSITION_INSIDE, "baseline_status": "unrecorded", "scope_confirmed": True}
        for asset in ("self", "customer"):
            with self.subTest(asset=asset):
                interactive = self.evaluate(mode.INTERACTIVE, asset=asset, **inside)
                provisional = self.evaluate(mode.UNDETERMINED, asset=asset, provisional=True, **inside)
                self.assertEqual((provisional["start"], provisional["codes"]), (interactive["start"], interactive["codes"]))
                self.assertEqual(provisional["phases"], interactive["phases"])
        notes = preflight.report_notes(dict(self.evaluate(mode.UNDETERMINED, provisional=True, **inside), position=preflight.POSITION_INSIDE),
                                       {"status": "match", "changed": []})
        self.assertNotIn("FT-K2", notes)

    def test_cowork_non_interactive_does_not_use_the_recorded_scope(self):
        for attended in (mode.NON_INTERACTIVE, mode.UNDETERMINED):
            with self.subTest(attended=attended):
                cli = self.evaluate(attended, scope_confirmed=True)
                self.assertEqual((cli["start"], cli["cowork_rebind"]), (True, False))
                cowork = self.evaluate(attended, scope_confirmed=True, cowork=True)
                self.assertEqual((cowork["start"], cowork["codes"], cowork["cowork_rebind"]), (False, ["SCOPE_UNCONFIRMED"], True))
        for attended, provisional in ((mode.INTERACTIVE, False), (mode.UNDETERMINED, True)):
            with self.subTest(attended=attended, provisional=provisional):
                got = self.evaluate(attended, scope_confirmed=True, cowork=True, provisional=provisional)
                self.assertEqual((got["start"], got["cowork_rebind"]), (True, False))


class RunEnvelope(unittest.TestCase):
    """B05 の通し（面の判定の記録・窓・面の表 → state.json と窓の印の attended）"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.addCleanup(self.sb.close)

    def b05(self, profiles):
        with mock.patch.object(preflight, "surface_profiles", return_value=profiles):
            env = preflight.run_envelope(RUN, self.sb.deps(), cwd=self.sb.ws, boundary=self.sb.root)
        json.loads(output.render(env))
        return env

    def start(self, surface_name, args=None, window_open=True):
        # Desktop の面の見込み: bb.sh の環境に CLAUDE_CODE_SESSION_ATTENDED が無い
        self.sb.env.pop(mode.ATTENDED_VAR, None)
        self.sb.make_run(args=args)
        if window_open:
            self.sb.open_window()
        profiles = profiles_for()
        entry = VALUES["observed"].get(surface_name)
        # surface は任意の欄なので update_state（今ある欄だけ）でなく、読んで足して書く（B03 が書く値の代わり）
        deps = self.sb.deps()
        state = window.load_state(deps, RUN)
        state["surface"] = surface_record(surface_name, entry, profiles=profiles)
        window.save_state(deps, RUN, state)
        return profiles

    def test_desktop_code_first_run_is_provisional(self):
        profiles = self.start("desktop-code")
        env = self.b05(profiles)
        self.assertEqual((env["exit"], env["data"]["decision"], env["data"]["attended_provisional"]), (0, "continue", True))
        state = window.load_state(self.sb.deps(), RUN)
        self.assertTrue(mode.is_provisional(state["attended"]))
        self.assertIn(mode.label(state["attended"]), env["display"])
        _sid, win, _status = window.find_window_by_run(self.sb.deps(), RUN)
        self.assertEqual(win["attended"], {"value": mode.UNDETERMINED, "reason": mode.REASON_MISSING})

    def test_without_window_or_table_it_is_the_cli_judgement(self):
        for window_open, profiles in ((False, profiles_for()), (True, None)):
            with self.subTest(window=window_open, profiles=profiles is not None):
                self.setUp()
                self.start("desktop-code", window_open=window_open)
                env = self.b05(profiles)
                state = window.load_state(self.sb.deps(), RUN)
                self.assertFalse(mode.is_provisional(state["attended"]))
                self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))

    def test_cowork_non_interactive_stops_even_with_a_confirmed_scope(self):
        args = {"mode": "audit", "areas": ["static"], "report_only": False, "scope_only": False, "non_interactive": True}
        profiles = self.start("cowork", args=args)
        self.sb.register("self")
        env = self.b05(profiles)
        self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
        self.assertIn(preflight.COWORK_REBIND_LINE, env["display"])
        # 同じ形の CLI（面の記録が無い）は、承認記録つきの範囲で続ける（今のまま）
        self.setUp()
        self.sb.make_run(args=args)
        self.sb.open_window()
        self.sb.register("self")
        env = self.b05(profiles_for())
        self.assertEqual((env["exit"], env["data"]["decision"]), (0, "continue"))

    def test_cowork_non_interactive_retest_stops_too(self):
        # K1 は retest にも当てる（LD-126 の (2)）。B03 を飛ばした実行も、基点の種類が work なら Cowork として扱う
        args = {"mode": "retest", "areas": [], "report_only": False, "scope_only": False, "non_interactive": True}
        for surface_name in ("cowork", None):
            with self.subTest(surface=surface_name):
                self.setUp()
                self.sb.make_run(mode="retest", args=args)
                self.sb.open_window()
                self.sb.register("self")
                if surface_name is not None:
                    deps = self.sb.deps()
                    state = window.load_state(deps, RUN)
                    state["surface"] = surface_record(surface_name, VALUES["observed"]["cowork"], profiles=profiles_for())
                    window.save_state(deps, RUN, state)
                with mock.patch.object(preflight.paths, "base_kind", return_value=None if surface_name else "work"):
                    env = self.b05(profiles_for())
                self.assertEqual((env["exit"], env["stop"]["code"]), (10, "SCOPE_UNCONFIRMED"))
                self.assertIn(preflight.COWORK_REBIND_LINE, env["display"])
        # 基点の種類が home・None の CLI の retest は、承認記録つきの範囲で続ける（今のまま）
        self.setUp()
        self.sb.make_run(mode="retest", args=args)
        self.sb.open_window()
        self.sb.register("self")
        env = self.b05(profiles_for())
        self.assertEqual((env["exit"], env["data"]["decision"]), (0, "continue"))


if __name__ == "__main__":
    unittest.main()
