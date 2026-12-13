# 対話・非対話の判定の表（AC-45・INV-34・INV-17。LD-12 の (1)・LD-35、SC-15）
# CLAUDE_CODE_SESSION_ATTENDED が "1" で引数に --non-interactive が無いときだけ対話。"0" は NON_INTERACTIVE、
# 欠落・空・想定外・空白付きは MODE_UNDETERMINED。B13 の後は対話に戻さない。CLAUDE_CODE_ENTRYPOINT は判定に使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from preflight import mode  # noqa: E402

import preflight_testlib as tl  # noqa: E402


def environ(values):
    env = {}
    if values.get("attended") is not None:
        env[mode.ATTENDED_VAR] = values["attended"]
    if values.get("entrypoint") is not None:
        env[mode.ENTRYPOINT_VAR] = values["entrypoint"]
    return env


def previous(kind):
    if kind is None:
        return None
    if kind == "downgraded":
        return mode.downgrade({"value": "interactive", "reason": "attended_1", "code": None, "entrypoint": "cli"})
    return {"value": kind, "reason": "attended_1" if kind == "interactive" else "attended_0", "code": mode.CODES[kind], "entrypoint": None}


class ModeTable(unittest.TestCase):
    def test_ac45_mode_rows(self):
        rows = tl.load_table("ac45_mode.json")
        self.assertGreaterEqual(len(rows), 26)
        for row in rows:
            with self.subTest(id=row["id"]):
                values = row["input"]
                got = mode.decide(environ(values), values.get("arg", False), previous(values.get("previous")))
                expect = row["expect"]
                self.assertEqual((got["value"], got["reason"], got["code"]), (expect["value"], expect["reason"], expect["code"]))
                if "entrypoint" in expect:
                    self.assertEqual(got["entrypoint"], expect["entrypoint"])
                self.assertEqual(mode.is_interactive(got), expect["value"] == mode.INTERACTIVE)

    def test_inv34_only_exact_1_is_interactive(self):
        # 1 文字から 3 文字の印字できる ASCII の値をすべて試し、対話になるのは "1" だけ
        printable = [chr(code) for code in range(0x20, 0x7F)]
        candidates = set(printable)
        candidates.update(a + b for a in "01 tTyY" for b in "01 rRue")
        candidates.update(["true", "True", "TRUE", "yes", "on", "1\r", "\t1", "1.0", "+1", "-1", "0x1"])
        for value in sorted(candidates):
            with self.subTest(value=repr(value)):
                got = mode.decide({mode.ATTENDED_VAR: value})
                self.assertEqual(mode.is_interactive(got), value == "1")
                if value != "1":
                    self.assertIn(got["code"], ("NON_INTERACTIVE", "MODE_UNDETERMINED"))

    def test_entrypoint_is_not_used_for_the_decision(self):
        for entry in ("cli", "sdk-cli", "claude-vscode", "unexpected", None):
            for attended, value in (("1", mode.INTERACTIVE), ("0", mode.NON_INTERACTIVE), (None, mode.UNDETERMINED)):
                with self.subTest(entry=entry, attended=attended):
                    env = environ({"attended": attended, "entrypoint": entry})
                    self.assertEqual(mode.decide(env)["value"], value)

    def test_environ_only_through_envpolicy(self):
        # 渡した環境の写しだけを読む（ほかの CLAUDE_ の変数は判定に効かない）
        env = {mode.ATTENDED_VAR: "0", "CLAUDE_CODE_SESSION_ID": "x", "CLAUDECODE": "1"}
        self.assertEqual(mode.decide(env)["value"], mode.NON_INTERACTIVE)


class Downgrade(unittest.TestCase):
    def test_downgrade_keeps_before_and_entrypoint(self):
        start = mode.decide({mode.ATTENDED_VAR: "1", mode.ENTRYPOINT_VAR: "cli"})
        got = mode.downgrade(start)
        self.assertEqual((got["value"], got["reason"], got["code"], got["before"], got["entrypoint"]), (mode.UNDETERMINED, mode.REASON_DOWNGRADED, "MODE_UNDETERMINED", mode.INTERACTIVE, "cli"))
        again = mode.downgrade(got)
        self.assertEqual(again["before"], mode.INTERACTIVE)
        self.assertFalse(mode.is_interactive(got))
        self.assertTrue(mode.is_downgraded(got))

    def test_downgrade_from_nothing(self):
        got = mode.downgrade(None)
        self.assertEqual((got["value"], got["before"], got["entrypoint"]), (mode.UNDETERMINED, None, None))
        weird = mode.downgrade({"value": "x", "entrypoint": "bad value"})
        self.assertEqual((weird["before"], weird["entrypoint"]), (None, mode.ENTRYPOINT_UNEXPECTED))

    def test_sticky_after_downgrade(self):
        down = mode.downgrade(mode.decide({mode.ATTENDED_VAR: "1"}))
        for env in ({mode.ATTENDED_VAR: "1"}, {}, {mode.ATTENDED_VAR: "0"}):
            with self.subTest(env=env):
                self.assertEqual(mode.decide(env, False, down)["reason"], mode.REASON_DOWNGRADED)

    def test_is_interactive_rejects_downgraded_even_if_value_says_interactive(self):
        forged = {"value": mode.INTERACTIVE, "reason": mode.REASON_DOWNGRADED}
        self.assertFalse(mode.is_interactive(forged))
        self.assertFalse(mode.is_interactive(None))
        self.assertFalse(mode.is_interactive({"value": "interactive "}))


class WindowView(unittest.TestCase):
    def test_view_has_only_value_and_reason(self):
        got = mode.window_view({"value": "interactive", "reason": "attended_1", "code": None, "entrypoint": "cli", "at": "x"})
        self.assertEqual(got, {"value": "interactive", "reason": "attended_1"})

    def test_view_normalizes_bad_values(self):
        self.assertEqual(mode.window_view(None), {"value": "undetermined", "reason": None})
        self.assertEqual(mode.window_view({"value": "yes", "reason": "x" * 300}), {"value": "undetermined", "reason": None})

    def test_label_lines(self):
        self.assertEqual(mode.label(mode.decide({mode.ATTENDED_VAR: "0"})), "対話か非対話か: 非対話（Claude Code が非対話のセッションと示した）")
        self.assertEqual(mode.label(mode.decide({mode.ATTENDED_VAR: "1"})), "対話か非対話か: 対話（Claude Code が対話のセッションと示した）")
        self.assertEqual(mode.label(mode.decide({})), "対話か非対話か: 判別できないため非対話として扱う（Claude Code が対話かどうかを示していない）")
        self.assertIn("AskUserQuestion", mode.label(mode.downgrade(None)))

    def test_labels_do_not_name_environment_variables(self):
        # 利用者の画面に出る文（B05 の表示）に、環境変数の名前を出さない（どの値だったかは記録の reason に残る）
        for name, table in (("reason", mode.REASON_LABELS), ("provisional", mode.PROVISIONAL_REASON_LABELS)):
            for reason, text in table.items():
                with self.subTest(table=name, reason=reason):
                    self.assertNotIn("CLAUDE_CODE_", text)
                    self.assertNotIn(mode.ATTENDED_VAR, text)
        for environ in ({}, {mode.ATTENDED_VAR: ""}, {mode.ATTENDED_VAR: "x"}, {mode.ATTENDED_VAR: "0"}, {mode.ATTENDED_VAR: "1"}):
            with self.subTest(environ=environ):
                self.assertNotIn("CLAUDE_CODE_", mode.label(mode.decide(environ)))
                self.assertNotIn("CLAUDE_CODE_", mode.label(mode.decide(environ, provisional=True)))
