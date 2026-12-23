# フックの python の段の試験（hooks/guard.py。08-impl-contracts の 3.3・5.8・5.9。AC-11・AC-12・INV-31・INV-33・INV-48・INV-51）
# 制御面は一時フォルダに作り、時計は注入する（利用者のホーム側の基点に触れない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, names, paths, safe_io, schema, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
NONCE = "0123456789abcdef0123456789abcdef"
PLAN = "ab" * 32
ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"
B26 = 'bash "%s" probe run --run %s --plan-hash %s --nonce %s' % (ENTRY, RUN, PLAN, NONCE)


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % (0xC0FFEE + self.count)


def hook_input(tool, tool_input, sid=SID, **extra):
    data = {
        "session_id": sid,
        "transcript_path": "t.jsonl",
        "cwd": "D:/somewhere",
        "permission_mode": "default",
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": tool_input,
        "tool_use_id": "toolu_01",
    }
    data.update(extra)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class GuardBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-guard-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.inbox = paths.inbox_dir(self.deps, RUN)
        self.workspace = paths.workspace_dir(self.deps, RUN)
        for folder in (self.inbox, os.path.join(self.workspace, "sub")):
            safe_io.ensure_dir(folder, self.roots)
        self.allow = guard.load_allowlist()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_window(self, sid=SID):
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, RUN)),
            "inbox": safe_io.to_slash(self.inbox),
            "workspace": safe_io.to_slash(self.workspace),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        return window.create_window(self.deps, sid, RUN, "retest", venv, ENTRY, work, capability)

    def fill(self, value):
        if isinstance(value, str):
            replacements = (
                ("@ENTRY@", ENTRY),
                ("@R@", RUN),
                ("@N@", NONCE),
                ("@INBOX@", safe_io.to_slash(self.inbox)),
                ("@WS@", safe_io.to_slash(self.workspace)),
                ("@BASE@", safe_io.to_slash(paths.home_base(self.deps))),
                ("@SID@", SID),
            )
            for token, text in replacements:
                value = value.replace(token, text)
            return value
        if isinstance(value, list):
            return [self.fill(item) for item in value]
        if isinstance(value, dict):
            return dict((key, self.fill(item)) for key, item in value.items())
        return value

    def decide(self, raw, sid=SID, root=ROOT):
        return guard.decide_window(raw, sid, self.deps, root, self.allow)

    def log_lines(self, sid=SID):
        path = paths.hook_log_path(self.deps, sid)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


class WindowTable(GuardBase):
    def test_ac12_rows(self):
        self.open_window()
        table = load_table("ac12_hook_window.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                spec = self.fill(row["input"])
                if "raw" in spec:
                    raw = spec["raw"].encode("utf-8")
                else:
                    raw = hook_input(spec["tool"], spec["tool_input"])
                before = len(self.log_lines())
                decision = self.decide(raw)
                self.assertEqual((decision.exit_code, decision.code), (row["expect"]["exit"], row["expect"]["code"]))
                logged = self.log_lines()
                self.assertEqual(len(logged), before + 1)
                self.assertEqual(logged[-1]["code"], row["expect"]["code"])
                if decision.exit_code == 2:
                    self.assertTrue(1 <= len(decision.lines) <= 3)
                    self.assertIn("診断区間の中で使えるのは bb.sh 経由だけ", decision.lines[0])
                else:
                    self.assertEqual(decision.lines, [])


# LD-131 の (1)（LD-130 の (1)(5) を改めた形）: Agent の run_in_background。欄・subagent_type が許可の形のまま、run_in_background が
# 欄が無い・真偽値の false・文字列の "false"（小文字の完全一致）なら allow.agent、ほかの形は deny.agent_background（is False で照らし、
# 0・空・null を false と取り違えない。文字列は完全一致で、大文字・空白つき・似た文字の形を通さない）。MISSING は欄が無い形
AGENT_GOOD = {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": False}
MISSING = object()
AGENT_PASS_VALUES = (False, "false", MISSING)
AGENT_BACKGROUND_VALUES = ("False", "FALSE", "true", "True", " false", "false ", "", "0", 0, 1, 0.0, None, True, [], {}, ["false"])
AGENT_NAMES = ("anaguma:static-reviewer", "anaguma:dependency-analyst", "anaguma:config-auditor", "anaguma:finding-verifier")
# 判定の順: 辞書でない・鍵が一覧の外・subagent_type が違うときは、run_in_background の形によらず deny.agent（こちらを先に判定する）。
# 通す形（欄が無い・文字列の "false"）を重ねても同じ
AGENT_ORDER_ROWS = (
    ("extra-key", dict(AGENT_GOOD, run_in_background="false", isolation="worktree")),
    ("extra-key-true", dict(AGENT_GOOD, run_in_background=True, model="opus")),
    ("extra-key-no-background", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "isolation": "worktree"}),
    ("bad-subagent", dict(AGENT_GOOD, run_in_background="false", subagent_type="general-purpose")),
    ("bad-subagent-no-background", {"description": "d", "prompt": "p", "subagent_type": "general-purpose"}),
    ("no-namespace", dict(AGENT_GOOD, run_in_background=None, subagent_type="static-reviewer")),
    ("subagent-not-string", dict(AGENT_GOOD, run_in_background="false", subagent_type=["anaguma:static-reviewer"])),
    ("no-subagent", {"description": "d", "prompt": "p", "run_in_background": "false"}),
    ("no-subagent-no-background", {"description": "d", "prompt": "p"}),
    ("not-object", ["anaguma:static-reviewer", "false"]),
)


# デモの確かめ（orchestrator-audit/evals/demo.sh の agents。LD-130 の (6)）が、run_in_background の形で止められた Agent の呼び出しを
# 見分けるために持つ理由文の決まった部分の代入の行（demo.sh は文字列として読み、実行しない）
DEMO_REASON = re.compile(r'^background_reason = "([^"\\\n]+)"$', re.MULTILINE)


def agent_input(value):
    """AGENT_GOOD の run_in_background を value にした tool_input（MISSING なら欄を除く）"""
    tool_input = dict(AGENT_GOOD)
    if value is MISSING:
        del tool_input["run_in_background"]
    else:
        tool_input["run_in_background"] = value
    return tool_input


class AgentBackground(GuardBase):
    """LD-131 の (1)・LD-130 の (4)(5): 診断区間の段（錨の無いセッション）の Agent の run_in_background の判定と理由文の 1 行"""

    def assert_background_lines(self, decision):
        # 欄の形の止め（無害な止め）なので、停止ファイルの行を足さない。呼び直す形（モデル向け）は 2 行目に分ける
        self.assertEqual(decision.lines, [guard.DENY_HEAD + guard.REASONS["deny.agent_background"] + guard.DENY_TAIL,
                                          guard.MODEL_HINTS["deny.agent_background"]])

    def assert_denied(self, tool_input):
        before = len(self.log_lines())
        decision = self.decide(hook_input("Agent", tool_input))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent_background"))
        self.assert_background_lines(decision)
        logged = self.log_lines()
        self.assertEqual(len(logged), before + 1)
        self.assertEqual((logged[-1]["tool"], logged[-1]["decision"], logged[-1]["code"]), ("Agent", "deny", "deny.agent_background"))
        self.assertEqual(schema.validate(logged[-1], schema.HOOK_LINE), [])

    def test_window_rows(self):
        # 通す形: 欄が無い（対話のセッションの packet の形）・真偽値の false（-p の packet の形）・文字列の "false"（対話のセッションで
        # モデルが false を書いた形）。4 つの名前のどれでも同じ
        self.open_window()
        for name in AGENT_NAMES:
            for value in AGENT_PASS_VALUES:
                with self.subTest(subagent_type=name, run_in_background="(欄が無い)" if value is MISSING else repr(value)):
                    before = len(self.log_lines())
                    decision = self.decide(hook_input("Agent", dict(agent_input(value), subagent_type=name)))
                    self.assertEqual((decision.exit_code, decision.code, decision.lines), (0, "allow.agent", []))
                    logged = self.log_lines()
                    self.assertEqual(len(logged), before + 1)
                    self.assertEqual((logged[-1]["tool"], logged[-1]["decision"], logged[-1]["code"]), ("Agent", "allow", "allow.agent"))
        for value in AGENT_BACKGROUND_VALUES:
            with self.subTest(run_in_background=repr(value)):
                self.assert_denied(agent_input(value))

    def test_lookalike_values(self):
        # 文字列の "false" に似た形（全角の f・キリル文字の a・幅の無い空白・BOM・改行・タブ・NUL）は完全一致でないので止める。
        # 見えない文字・似た文字は chr() で作る
        self.open_window()
        values = (chr(0xFF46) + "alse", "f" + chr(0x0430) + "lse", "false" + chr(0x200B), chr(0xFEFF) + "false", "false\n",
                  "\tfalse", "false" + chr(0))
        for value in values:
            with self.subTest(run_in_background=repr(value)):
                self.assertEqual(guard.agent_check(agent_input(value), self.allow), "deny.agent_background")
                self.assert_denied(agent_input(value))

    def test_order_keeps_deny_agent(self):
        self.open_window()
        for name, tool_input in AGENT_ORDER_ROWS:
            with self.subTest(row=name):
                decision = self.decide(hook_input("Agent", tool_input))
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent"))
                self.assertEqual(decision.lines[0], guard.DENY_HEAD + guard.REASONS["deny.agent"] + guard.DENY_TAIL)

    def test_lookalike_keys_and_names(self):
        # LD-130 の補い（指摘 7 の (b)）: 鍵の名前と subagent_type に見た目の似た文字（ゼロ幅の空白・全角の英字・キリル文字の o と a）を
        # 混ぜた形に文字列の "false" を重ねても deny.agent で止め、直し方の文（deny.agent_background の理由文）を出さない。
        # 見えない文字・似た文字は chr() で作る
        self.open_window()
        zwsp, wide_o, cyr_o, wide_t, cyr_a = chr(0x200B), chr(0xFF4F), chr(0x043E), chr(0xFF54), chr(0x0430)
        good = dict(AGENT_GOOD, run_in_background="false")
        rows = (
            ("key-zero-width", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in" + zwsp + "_background": "false"}),
            ("key-fullwidth", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_backgr" + wide_o + "und": "false"}),
            ("key-cyrillic", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_backgr" + cyr_o + "und": "false"}),
            ("key-extra-lookalike", dict(good, **{"run_in_background" + zwsp: False})),
            ("other-key-fullwidth", {"descripti" + wide_o + "n": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": "false"}),
            ("name-cyrillic", dict(good, subagent_type="an" + cyr_a + "guma:static-reviewer")),
            ("name-zero-width", dict(good, subagent_type="anaguma:" + zwsp + "static-reviewer")),
            ("name-fullwidth", dict(good, subagent_type="anaguma:s" + wide_t + "atic-reviewer")),
        )
        for name, tool_input in rows:
            with self.subTest(row=name):
                decision = self.decide(hook_input("Agent", tool_input))
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent"))
                self.assertNotIn(guard.REASONS["deny.agent_background"], "\n".join(decision.lines))
                self.assertEqual(guard.agent_check(tool_input, self.allow), "deny.agent")

    def test_reason_text(self):
        # LD-130 の (4)・LD-131 の (1): 呼び直す形に書くのは run_in_background の欄の形だけ（packet にあるときだけ真偽値の false で
        # 入れ、無いときは入れない。true などは使えない）。その形は 1 行目の理由文から分けて、モデル向けの 2 行目
        # （MODEL_HINTS）に書き、1 行目の理由文は短い説明だけにする。許可形の命令・診断区間を終える命令は書かない。欄を省く形を止める旨の
        # 古い文（LD-130）と、文字列の "false" を勧める文は書かない。1 行目の理由文に括弧を入れない（DENY_HEAD の括弧と入れ子にしない）
        reason = guard.REASONS["deny.agent_background"]
        hint = guard.MODEL_HINTS["deny.agent_background"]
        self.assertIn("run_in_background", reason)
        for text in ("packet にあるときだけ", "引用符で囲まない JSON の真偽値の false", "packet に無いときは入れない", "true などは使えません"):
            with self.subTest(text=text):
                self.assertIn(text, hint)
                self.assertNotIn(text, reason)
        self.assertTrue(hint.startswith("呼び直す形（モデル向け）: run_in_background"))
        for text in ("bash", "window close", "bb.sh", "\n", "欄を省く", '"false"', "文字列"):
            with self.subTest(absent=text):
                self.assertNotIn(text, reason)
                self.assertNotIn(text, hint)
        for text in ("（", "）"):
            with self.subTest(absent=text):
                self.assertNotIn(text, reason)
        self.assertNotEqual(reason, guard.REASONS["deny.agent"])
        self.assertEqual(sorted(guard.MODEL_HINTS), ["deny.agent_background"])

    def test_demo_matches_reason(self):
        # demo.sh の background_reason は、この理由文の部分で、ほかの理由文には無い（理由文を変えたら demo.sh も直す。ずれると、
        # デモが呼び直しの前の呼び出しを NG に数えるか、ほかの理由で止められた呼び出しを NG から外す）。代入の行がちょうど 1 つ
        # 取り出せなければ落とす（空の合格にしない）
        path = os.path.join(paths.plugin_root(), "skills", "orchestrator-audit", "evals", "demo.sh")
        with open(path, encoding="utf-8") as handle:
            found = DEMO_REASON.findall(handle.read())
        self.assertEqual(len(found), 1, "demo.sh に background_reason の代入の行がちょうど 1 つありません（%d 行）" % len(found))
        marker = found[0]
        self.assertIn(marker, guard.REASONS["deny.agent_background"])
        self.assertEqual([code for code, text in sorted(guard.REASONS.items()) if marker in text], ["deny.agent_background"])


# 改名の前の名前空間（旧い名前）。この試験のファイルが旧い名前の lint（checks/oldname.py）に掛からないよう、綴りを分けて組み立てる
OLD_NAMESPACE = "bug" + "-bounty:"


class NamespaceExact(GuardBase):
    """Skill と Agent の名前は、本プラグインの名前空間（core/names.py の NAMESPACE）つきの許可名との完全一致だけを通す。
    改名の前の名前空間・似た名前空間（接尾辞つき・1 字欠け・区切りの重なり・大文字）・名前空間なし・前後の空白は、許可名の
    どの名前でも止める（Skill は deny.skill、Agent は deny.agent）"""

    def others(self, name):
        self.assertTrue(name.startswith(names.NAMESPACE))
        bare = name[len(names.NAMESPACE):]
        return (OLD_NAMESPACE + bare, bare, "other:" + bare, names.PLUGIN_NAME + "-plugin:" + bare,
                names.PLUGIN_NAME[:-1] + ":" + bare, names.NAMESPACE + ":" + bare, names.NAMESPACE.upper() + bare,
                " " + name, name + " ")

    def test_skills(self):
        self.open_window()
        self.assertEqual(len(self.allow.skills), 8)
        for name in self.allow.skills:
            with self.subTest(skill=name):
                self.assertEqual(self.decide(hook_input("Skill", {"skill": name})).code, "allow.skill")
            for other in self.others(name):
                with self.subTest(skill=other):
                    decision = self.decide(hook_input("Skill", {"skill": other}))
                    self.assertEqual((decision.exit_code, decision.code), (2, "deny.skill"))

    def test_agents(self):
        self.open_window()
        self.assertEqual(len(self.allow.agents), 4)
        for name in self.allow.agents:
            with self.subTest(agent=name):
                self.assertEqual(self.decide(hook_input("Agent", dict(AGENT_GOOD, subagent_type=name))).code, "allow.agent")
            for other in self.others(name):
                with self.subTest(agent=other):
                    decision = self.decide(hook_input("Agent", dict(AGENT_GOOD, subagent_type=other)))
                    self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent"))


class DenyText(GuardBase):
    def test_reason_has_no_allowed_command(self):
        # LD-56 の (1): 理由文は固定の文と停止ファイルの場所だけで、許可形の命令（診断区間を終える命令を含む）を書かない
        self.open_window()
        raws = (
            hook_input("WebFetch", {"url": "x"}),
            hook_input("Edit", {"file_path": "x"}),
            hook_input("Bash", {"command": 'bash "%s" window close --run %s ' % (ENTRY, RUN)}),
            hook_input("Bash", {"command": B26, "timeout": True}),
            hook_input("Agent", {"subagent_type": "x", "run_in_background": False}),
            # LD-130 の (4): run_in_background の欄の形だけを書く理由文でも、許可形の命令は書かない（LD-131 の (1) で文字列の "false" は
            # 通すので、止める形の true で確かめる）
            hook_input("Agent", dict(AGENT_GOOD, run_in_background=True)),
            b"{",
        )
        base = safe_io.to_slash(paths.home_base(self.deps))
        for raw in raws:
            with self.subTest(raw=raw[:60]):
                decision = self.decide(raw)
                self.assertEqual(decision.exit_code, 2)
                self.assertTrue(decision.lines[0].endswith(guard.deny_tail(decision.code)))
                self.assertIn("診断区間の中で使えるのは bb.sh 経由だけです", decision.lines[0])
                head = [decision.lines[0]] + ([guard.MODEL_HINTS[decision.code]] if decision.code in guard.MODEL_HINTS else [])
                self.assertEqual(decision.lines[:len(head)], head)
                if guard.shows_stop_line(decision.code):
                    self.assertEqual(len(decision.lines), len(head) + 1)
                    self.assertIn(base + "/control/STOP", decision.lines[-1])
                    self.assertIn(base + "/control/" + SID + "/STOP", decision.lines[-1])
                else:
                    self.assertEqual(len(decision.lines), len(head))
                text = "\n".join(decision.lines)
                for forbidden in ("window close", 'bash "', ENTRY, "--run", "--nonce", "canary fire"):
                    self.assertNotIn(forbidden, text)


class StopLine(GuardBase):
    """止めたときの停止ファイルの行（x20 の UX の M11）: 送信や bb.sh の外の命令に関わる止めと判定の失敗だけに出し、読み取りの範囲・
    欄の形などの無害な止めには出さない。出すときは、作ると消すまで次の診断を始められないことを添える"""

    # REASONS の鍵のうち、符号でなく理由文だけのもの（deny.bash_form の符号で probe run の入力の形の理由文に使う）
    REASON_ONLY = {"deny.probe_args"}

    def test_codes_are_partitioned(self):
        codes = set(guard.REASONS) - self.REASON_ONLY
        self.assertEqual(guard.STOP_LINE_CODES & guard.QUIET_DENY_CODES, frozenset())
        self.assertEqual(guard.STOP_LINE_CODES | guard.QUIET_DENY_CODES, codes)
        # Write の書き先の止め（deny.write_area）は UNC などのネットワークの場所への書き込みを含むので、送信の恐れのある止めに数える
        for code in ("deny.not_allowed", "deny.bash_form", "deny.network_path", "deny.write_area", "deny.nonce_unknown", "deny.internal", "deny.deadline", "deny.parse_error"):
            with self.subTest(code=code):
                self.assertTrue(guard.shows_stop_line(code))
        for code in ("deny.agent_read_scope", "deny.ask_fields", "deny.ask_answers", "deny.agent", "deny.agent_background", "deny.edit_family", "deny.skill"):
            with self.subTest(code=code):
                self.assertFalse(guard.shows_stop_line(code))
        # 一覧に無い符号は出す側に倒す
        self.assertTrue(guard.shows_stop_line("deny.something_new"))
        self.assertTrue(guard.shows_stop_line(None))

    def test_lines_by_code(self):
        self.open_window()
        base = safe_io.to_slash(paths.home_base(self.deps))
        stop_line = guard.STOP_LINE % (base, base, SID)
        self.assertTrue(stop_line.startswith("送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: "))
        rows = (
            (hook_input("WebFetch", {"url": "x"}), "deny.not_allowed", True),
            (hook_input("mcp__srv__tool", {"x": 1}), "deny.not_allowed", True),
            (hook_input("Bash", {"command": "curl https://example.com"}), "deny.bash_form", True),
            (b"{", "deny.parse_error", True),
            (hook_input("Write", {"file_path": "C:/elsewhere/x.txt", "content": "x"}), "deny.write_area", True),
            (hook_input("Edit", {"file_path": "x"}), "deny.edit_family", False),
            (hook_input("Agent", {"subagent_type": "x", "run_in_background": False}), "deny.agent", False),
            (hook_input("AskUserQuestion", {"questions": [], "answers": {}}), "deny.ask_answers", False),
            (hook_input("Skill", {"skill": "other:skill"}), "deny.skill", False),
        )
        for raw, code, stop in rows:
            with self.subTest(code=code, raw=raw[:60]):
                decision = self.decide(raw)
                self.assertEqual((decision.exit_code, decision.code), (2, code))
                # 停止ファイルの行を出す止めの 1 行目の末尾は、対象の文言による誤動作の可能性（無害な止めは、利用者の操作が要らないこと）
                self.assertEqual(decision.lines[0], guard.DENY_HEAD + guard.REASONS[code] + (guard.DENY_TAIL_STOP if stop else guard.DENY_TAIL))
                self.assertEqual(decision.lines[1:], [stop_line] if stop else [])

    def test_user_facing_wording(self):
        # 1 行目は利用者の操作が要らないことで終わる（手順の中の呼び出しなら、スキルが理由文を示して実行を終えるので
        # 「そのまま進みます」とは書かない）。停止ファイルの行は「送信を止めたいときだけ」を文頭に置く。1 行目の理由文は短い説明だけで、
        # モデルへの指示（〜してください）は書かず、呼び直しの形は MODEL_HINTS の 2 行目に分ける
        self.assertTrue(guard.DENY_TAIL.endswith("（利用者の操作は要りません。診断を続けられないときは、理由を示して止まります）"))
        self.assertNotIn("そのまま進みます", guard.DENY_TAIL)
        # 送信の恐れのある止め（停止ファイルの行を出す符号）は注入の兆候でもあるので、利用者の操作が要らないとは書かず、対象の文言による
        # 誤動作の可能性を書く
        self.assertTrue(guard.DENY_TAIL_STOP.endswith("（対象の文言による誤動作の可能性があります。診断を続けられないときは、理由を示して止まります）"))
        self.assertNotIn("利用者の操作は要りません", guard.DENY_TAIL_STOP)
        self.assertEqual(guard.DENY_TAIL.split("（")[0], guard.DENY_TAIL_STOP.split("（")[0])
        for code in sorted(guard.STOP_LINE_CODES):
            with self.subTest(tail=code):
                self.assertEqual(guard.deny_tail(code), guard.DENY_TAIL_STOP)
        for code in sorted(guard.QUIET_DENY_CODES):
            with self.subTest(tail=code):
                self.assertEqual(guard.deny_tail(code), guard.DENY_TAIL)
        self.assertTrue(guard.STOP_LINE.startswith("送信を止めたいときだけ、"))
        for code, reason in sorted(guard.REASONS.items()):
            with self.subTest(code=code):
                self.assertLessEqual(len(reason), 100, reason)
                self.assertNotIn("てください", reason)
                self.assertNotIn("\n", reason)
        for code, hint in sorted(guard.MODEL_HINTS.items()):
            with self.subTest(hint=code):
                self.assertIn(code, guard.REASONS)
                self.assertIn("（モデル向け）", hint)
        # 呼び直しの形の 2 行目と停止ファイルの行の順（2 行目が先）。停止ファイルの行の付く符号に呼び直しの形を足しても順は同じ
        base = safe_io.to_slash(paths.home_base(self.deps))
        with mock.patch.dict(guard.MODEL_HINTS, {"deny.not_allowed": "呼び直す形（モデル向け）: 試験"}):
            lines = guard.deny_lines(guard.REASONS["deny.not_allowed"], self.deps, SID, "deny.not_allowed")
        self.assertEqual(lines, [guard.DENY_HEAD + guard.REASONS["deny.not_allowed"] + guard.DENY_TAIL_STOP,
                                 "呼び直す形（モデル向け）: 試験", guard.STOP_LINE % (base, base, SID)])

    def test_internal_failure_in_main_shows_stop_line(self):
        # 判定の想定外の失敗（deny.internal）も停止ファイルの行を出す
        self.open_window()
        err = io.StringIO()
        with mock.patch.object(guard, "decide_window", side_effect=RuntimeError("x")):
            code = guard.main(["--phase", "window", "--sid", SID, "--env-flags", ""], deps=self.deps, stdin=io.BytesIO(b"{}"), stderr=err, plugin_root=ROOT)
        self.assertEqual(code, 2)
        base = safe_io.to_slash(paths.home_base(self.deps))
        self.assertEqual(err.getvalue().split("\n"), [
            guard.DENY_HEAD + guard.REASONS["deny.internal"] + "・RuntimeError" + guard.DENY_TAIL_STOP,
            guard.STOP_LINE % (base, base, SID),
            "",
        ])

    def test_stop_tail_always_has_the_stop_line(self):
        # 1 行目の末尾が「対象の文言による誤動作の可能性」（DENY_TAIL_STOP）の止めには、必ず停止ファイルの行が付く: 基点（ホーム）を決められない
        # 想定外の失敗では、ホームからの綴りで場所を示す行（STOP_LINE_NO_BASE）を付ける
        self.open_window()
        err = io.StringIO()
        with mock.patch.object(guard, "decide_window", side_effect=RuntimeError("x")), \
                mock.patch.object(guard.paths, "home_base", side_effect=RuntimeError("no home")):
            code = guard.main(["--phase", "window", "--sid", SID, "--env-flags", ""], deps=self.deps, stdin=io.BytesIO(b"{}"), stderr=err, plugin_root=ROOT)
        self.assertEqual(code, 2)
        self.assertEqual(err.getvalue().split("\n"), [
            guard.DENY_HEAD + guard.REASONS["deny.internal"] + "・RuntimeError" + guard.DENY_TAIL_STOP,
            guard.STOP_LINE_NO_BASE % (names.DATA_ROOT_SLASH, names.DATA_ROOT_SLASH, SID),
            "",
        ])
        self.assertTrue(guard.STOP_LINE_NO_BASE.startswith(guard.STOP_LINE.split(": ")[0] + ": "))
        # 自己確認の段（canary）の読めない入力の止めも、診断区間の中と同じく停止ファイルの行が付く
        base = safe_io.to_slash(paths.home_base(self.deps))
        decision = guard.decide_canary(b"\xff\xfe not json", SID, "", self.deps, ROOT, self.allow)
        self.assertEqual(decision.exit_code, 2)
        self.assertTrue(guard.shows_stop_line(decision.code), decision.code)
        self.assertEqual(decision.lines, [guard.DENY_HEAD + guard.REASONS[decision.code] + guard.DENY_TAIL_STOP, guard.STOP_LINE % (base, base, SID)])
        for line in decision.lines:
            self.assertTrue(line.endswith(guard.DENY_TAIL_STOP) or line.startswith("送信を止めたいときだけ、"))


class MarkerStates(GuardBase):
    def test_expiry_boundaries(self):
        # 診断区間の期限（最終更新 + 3,600 秒）の N-1 / N / N+1
        read = hook_input("Edit", {"file_path": "x"})
        for delta, code in ((window.WINDOW_IDLE_S - 1, "deny.edit_family"), (window.WINDOW_IDLE_S, "deny.edit_family"), (window.WINDOW_IDLE_S + 1, "pass.expired")):
            with self.subTest(delta=delta):
                self.clock.t = 1795400000.0
                self.open_window()
                self.clock.t += delta
                decision = self.decide(read)
                self.assertEqual(decision.code, code)
                self.assertEqual(decision.exit_code, 0 if code.startswith("pass.") else 2)

    def test_max_age(self):
        # 延長しても作成から 28,800 秒を超えると診断区間の外
        self.open_window()
        start = self.clock.t
        while self.clock.t + 3000 <= start + window.WINDOW_MAX_S:
            self.clock.t += 3000
            self.assertIsNotNone(window.extend_window(self.deps, SID))
        self.clock.t = start + window.WINDOW_MAX_S
        self.assertEqual(self.decide(hook_input("Edit", {})).code, "deny.edit_family")
        self.clock.t = start + window.WINDOW_MAX_S + 1
        self.assertEqual(self.decide(hook_input("Edit", {})).code, "pass.expired")

    def test_missing_broken_future(self):
        # guard.sh は印を見つけたときだけ python の段を起動するので、読み直せない印は止める側に倒す（基点の食い違い・競合）
        raw = hook_input("Edit", {"file_path": "x"})
        decision = self.decide(raw)
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.marker_missing"))
        self.assertEqual(len(decision.lines), 2)
        self.open_window()
        safe_io.set_mtime(paths.window_path(self.deps, SID), self.deps.now_epoch() + 10, self.roots)
        self.assertEqual(self.decide(raw).code, "pass.marker_invalid")
        safe_io.write_bytes(paths.window_path(self.deps, SID), b"{", self.roots)
        self.assertEqual(self.decide(raw).code, "pass.marker_invalid")
        # 別のセッションの印（中の session_id が違う）は自分の印として使わない
        self.open_window(sid="other-session")
        other = safe_io.read_bytes(paths.window_path(self.deps, "other-session"))
        safe_io.write_bytes(paths.window_path(self.deps, SID), other, self.roots)
        self.assertEqual(self.decide(raw).code, "pass.marker_invalid")

    def test_base_mismatch(self):
        # LD-56 の (5): bash の段の基点（Windows は USERPROFILE、ほかは HOME。LD-128 の (1)）と python の段のホーム側の基点が食い違えば止める
        self.open_window()
        raw = hook_input("Read", {"file_path": "x"})
        home = os.path.join(self.tmp, "home")
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        key = "USERPROFILE" if os.name == "nt" else "HOME"
        for env, code in (({}, "allow.fast"), ({key: home}, "allow.fast"), ({key: other}, "deny.base_mismatch"), ({key: ""}, "allow.fast")):
            with self.subTest(env=env):
                deps = self.deps.replace(env=env)
                self.assertEqual(guard.decide_window(raw, SID, deps, ROOT, self.allow).code, code)
        if os.name == "nt":
            msys = "/" + home[0].lower() + "/" + home[3:].replace("\\", "/")
            self.assertEqual(guard.decide_window(raw, SID, self.deps.replace(env={"USERPROFILE": msys}), ROOT, self.allow).code, "allow.fast")

    def test_base_mismatch_follows_home_rule(self):
        # LD-120 の補い 3（LD-128 の (1)）: bash の段は、Windows では USERPROFILE だけを使い、HOME の値は使わない（Git Bash の
        # <作業ディレクトリ>/= の綴りがフォルダとして在っても使わない）。python の段も同じ規則でホームを決めてから比べる（ほかの OS は
        # HOME のまま）
        self.open_window()
        raw = hook_input("Read", {"file_path": "x"})
        home = os.path.join(self.tmp, "home")
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        bogus = os.path.join(self.tmp, "cwd", "=")
        bogus_dir = os.path.join(self.tmp, "cwd2", "=")
        os.makedirs(bogus_dir)
        not_dir = os.path.join(self.tmp, "afile")
        with open(not_dir, "w", encoding="utf-8") as handle:
            handle.write("x")
        if os.name == "nt":
            rows = (
                ({"HOME": "", "USERPROFILE": home}, "allow.fast"),
                ({"HOME": bogus, "USERPROFILE": home}, "allow.fast"),
                ({"HOME": bogus_dir, "USERPROFILE": home}, "allow.fast"),
                ({"HOME": not_dir, "USERPROFILE": home}, "allow.fast"),
                ({"HOME": bogus, "USERPROFILE": other}, "deny.base_mismatch"),
                ({"HOME": other, "USERPROFILE": home}, "allow.fast"),
                ({"HOME": home, "USERPROFILE": other}, "deny.base_mismatch"),
                # ホームを確かめられない（bash の段は診断区間の外として通すので、python の段は比べない）
                ({"HOME": bogus, "USERPROFILE": ""}, "allow.fast"),
                ({"HOME": bogus, "USERPROFILE": os.path.join(self.tmp, "nope")}, "allow.fast"),
            )
        else:
            rows = (
                ({"HOME": bogus, "USERPROFILE": home}, "deny.base_mismatch"),
                ({"HOME": "", "USERPROFILE": home}, "allow.fast"),
                ({"HOME": home, "USERPROFILE": other}, "allow.fast"),
            )
        for env, code in rows:
            with self.subTest(env=env):
                deps = self.deps.replace(env=env)
                self.assertEqual(guard.decide_window(raw, SID, deps, ROOT, self.allow).code, code)
        self.assertEqual(guard.bash_home({"HOME": "", "USERPROFILE": home}, windows=True), guard.normalize_entry(home))
        self.assertEqual(guard.bash_home({"HOME": bogus_dir, "USERPROFILE": home}, windows=True), guard.normalize_entry(home))
        self.assertIsNone(guard.bash_home({"HOME": home}, windows=True))
        self.assertIsNone(guard.bash_home({"HOME": home, "USERPROFILE": bogus}, windows=True))
        self.assertIsNone(guard.bash_home({"HOME": ""}, windows=False))
        self.assertEqual(guard.bash_home({"HOME": bogus}, windows=False), bogus)

    def test_cwd_does_not_matter(self):
        # INV-48: 入力の cwd と処理の cwd を変えても、印は制御面から引く
        self.open_window()
        raw = hook_input("Edit", {"file_path": "x"}, cwd="E:/other")
        old = os.getcwd()
        try:
            os.chdir(self.tmp)
            self.assertEqual(self.decide(raw).code, "deny.edit_family")
        finally:
            os.chdir(old)


class InputLimit(GuardBase):
    def sized(self, size):
        prefix = b'{"session_id":"%s","tool_name":"Read","tool_input":{"pad":"' % SID.encode("ascii")
        suffix = b'"}}'
        return prefix + b"a" * (size - len(prefix) - len(suffix)) + suffix

    def test_limit_boundaries(self):
        self.open_window()
        for size, code in ((guard.INPUT_LIMIT - 1, "allow.fast"), (guard.INPUT_LIMIT, "allow.fast")):
            with self.subTest(size=size):
                raw = guard.read_input(io.BytesIO(self.sized(size)))
                self.assertEqual(len(raw), size)
                self.assertEqual(self.decide(raw).code, code)
        stream = io.BytesIO(self.sized(guard.INPUT_LIMIT + 1) + b"x" * (3 * 1024 * 1024))
        self.assertIsNone(guard.read_input(stream))
        self.assertEqual(stream.read(), b"")
        decision = self.decide(None)
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.input_limit"))

    def test_deep_nesting_is_parse_error(self):
        self.open_window()
        raw = b'{"session_id":"%s","tool_name":"Read","tool_input":%s}' % (SID.encode("ascii"), b"[" * 100000)
        self.assertEqual(self.decide(raw).code, "deny.parse_error")


class HookLog(GuardBase):
    def test_log_keeps_only_hash(self):
        self.open_window()
        command = "echo CANARY-TEXT-9f3a && cat secret.txt"
        decision = self.decide(hook_input("Bash", {"command": command, "description": "d"}))
        self.assertEqual(decision.code, "deny.bash_form")
        record = self.log_lines()[-1]
        self.assertEqual(sorted(record), ["at", "code", "command_sha256", "decision", "schema", "tool", "tool_use_id"])
        self.assertEqual(record["command_sha256"], jsonio.sha256_hex(command))
        self.assertEqual((record["tool"], record["decision"], record["tool_use_id"]), ("Bash", "deny", "toolu_01"))
        with open(paths.hook_log_path(self.deps, SID), encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("CANARY-TEXT", text)
        self.assertNotIn("secret.txt", text)

    def test_log_failure_keeps_decision(self):
        self.open_window()
        os.makedirs(paths.hook_log_path(self.deps, SID))
        decision = self.decide(hook_input("Read", {"file_path": "x"}))
        self.assertEqual((decision.exit_code, decision.code), (0, "allow.fast"))
        self.assertEqual(len(decision.lines), 1)
        self.assertIn("hook.jsonl", decision.lines[0])

    def test_lone_surrogate_does_not_crash(self):
        self.open_window()
        raw = ('{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"x\\ud800"},"tool_use_id":"t\\udc00"}' % SID).encode("utf-8")
        decision = self.decide(raw)
        self.assertEqual(decision.code, "deny.bash_form")
        self.assertEqual(self.log_lines()[-1]["tool_use_id"], "t?")


class WriteAreas(GuardBase):
    def allowed(self, path):
        win = self.open_window()
        return guard.write_allowed(path, win, self.deps, self.allow)

    def test_existing_targets(self):
        target = os.path.join(self.inbox, "args.txt")
        safe_io.write_bytes(target, b"x", self.roots)
        self.assertTrue(self.allowed(target))
        os.makedirs(os.path.join(self.inbox, "dir.txt"))
        self.assertFalse(self.allowed(os.path.join(self.inbox, "dir.txt")))

    def test_links_are_refused(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        try:
            os.symlink(os.path.join(outside, "f.txt"), os.path.join(self.inbox, "link.txt"))
            os.symlink(outside, os.path.join(self.workspace, "dirlink"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("シンボリックリンクを作れない環境")
        self.assertFalse(self.allowed(os.path.join(self.inbox, "link.txt")))
        self.assertFalse(self.allowed(os.path.join(self.workspace, "dirlink", "x.md")))

    def test_inbox_through_link_spelling(self):
        # 実体は inbox でも、渡された綴りの経路にリンクがあれば止める
        try:
            os.symlink(self.inbox, os.path.join(self.workspace, "inbox-link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("シンボリックリンクを作れない環境")
        self.assertFalse(self.allowed(os.path.join(self.workspace, "inbox-link", "args.txt")))

    def test_bad_marker_work(self):
        win = self.open_window()
        win["work"] = {"inbox": 7}
        self.assertFalse(guard.write_allowed(os.path.join(self.inbox, "args.txt"), win, self.deps, self.allow))

    def junction(self, target, link):
        """Windows はシンボリックリンクの代わりに junction（権限が要らない）でフォルダのリンクを作る"""
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(target, link)
            return
        os.symlink(target, link, target_is_directory=True)

    def test_folder_links_are_refused_on_every_os(self):
        # 実体の確認（_components_ok）を消すとここで落ちる（Windows でも skip しない）
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.junction(outside, os.path.join(self.workspace, "dirlink"))
        self.assertTrue(safe_io.is_link_like(os.path.join(self.workspace, "dirlink")))
        self.assertFalse(self.allowed(os.path.join(self.workspace, "dirlink", "x.md")))
        # 実体が inbox でも、渡された綴りの経路にリンクがあれば止める
        self.junction(self.inbox, os.path.join(self.workspace, "inbox-link"))
        self.assertFalse(self.allowed(os.path.join(self.workspace, "inbox-link", "args.txt")))
        # リンクの無い綴りは通る（対照）
        self.assertTrue(self.allowed(os.path.join(self.inbox, "args.txt")))

    def test_work_folder_link_is_refused(self):
        # ホーム側の基点から親までの途中（work/<run>/workspace の手前）がリンクなら止める
        win = self.open_window()
        real_ws = self.workspace + "-real"
        shutil.move(self.workspace, real_ws)
        self.junction(real_ws, self.workspace)
        self.assertFalse(guard.write_allowed(os.path.join(self.workspace, "draft.md"), win, self.deps, self.allow))


class ProbeWitness(GuardBase):
    def setUp(self):
        GuardBase.setUp(self)
        self.open_window()

    def nonce_record(self, **overrides):
        record = {
            "schema": "bb.nonce/1",
            "run_id": RUN,
            "plan_hash": PLAN,
            "nonce_sha256": jsonio.sha256_hex(NONCE),
            "issued_at": jsonio.iso_utc(self.clock.now()),
            "expires_at": jsonio.iso_utc(self.clock.now() + timedelta(seconds=300)),
            "consumed_at": None,
        }
        record.update(overrides)
        safe_io.ensure_dir(paths.nonce_dir(self.deps, SID), self.roots)
        safe_io.write_json(paths.nonce_path(self.deps, SID, NONCE), record, self.roots)
        return record

    def probe(self, command=B26, **tool_input):
        values = {"command": command, "description": "d", "timeout": 120000}
        values.update(tool_input)
        for name in [name for name, value in values.items() if value is Ellipsis]:
            del values[name]
        return self.decide(hook_input("Bash", values, agent_id="a1", agent_type="anaguma:finding-verifier"))

    def witness(self):
        path = paths.witness_path(self.deps, SID, NONCE)
        return safe_io.read_json(path) if os.path.exists(path) else None

    def test_writes_witness(self):
        self.nonce_record()
        self.clock.t += 5
        decision = self.probe()
        self.assertEqual((decision.exit_code, decision.code), (0, "allow.form.B26"))
        witness = self.witness()
        self.assertEqual(schema.validate(witness, schema.WITNESS), [])
        self.assertEqual((witness["run_id"], witness["plan_hash"], witness["session_id"]), (RUN, PLAN, SID))
        self.assertEqual((witness["bash_timeout_ms"], witness["permission_mode"], witness["consumed_at"]), (120000, "default", None))
        self.assertEqual(witness["agent_context"], "subagent:anaguma:finding-verifier")
        self.assertEqual(witness["observed_at"], jsonio.iso_utc(self.clock.now()))

    def test_rule5_arguments(self):
        self.nonce_record()
        for overrides in (
            {"timeout": Ellipsis},
            {"timeout": 0},
            {"timeout": 600001},
            {"timeout": True},
            {"timeout": 120000.0},
            {"timeout": "120000"},
        ):
            with self.subTest(overrides=overrides):
                decision = self.probe(**overrides)
                self.assertEqual(decision.code, "deny.bash_form")
                self.assertIn("timeout", decision.lines[0])
                self.assertIsNone(self.witness())
        # LD-114 の (2): Bash の input_keys は観測した command・description・timeout だけ（run_in_background は観測の記録が無い）。
        # 背景の欄は、値によらず（false を含む）鍵の一覧の照らしで止まる（以前は false なら通した）
        for value in (True, None, False):
            with self.subTest(run_in_background=value):
                decision = self.probe(run_in_background=value)
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.input_keys"))
                self.assertIsNone(self.witness())
        self.assertEqual(self.probe(timeout=600000).code, "allow.form.B26")
        shutil.rmtree(paths.witness_dir(self.deps, SID))
        self.assertEqual(self.probe(timeout=1).code, "allow.form.B26")

    def test_nonce_record_conditions(self):
        cases = (
            ("missing", None),
            ("consumed", {"consumed_at": "2026-11-23T00:00:00.000Z"}),
            ("plan", {"plan_hash": "cd" * 32}),
            ("run", {"run_id": "r20261123T010203Z-99999999"}),
            ("digest", {"nonce_sha256": "0" * 64}),
            ("schema", {"extra": 1}),
        )
        for name, overrides in cases:
            with self.subTest(case=name):
                shutil.rmtree(paths.nonce_dir(self.deps, SID), ignore_errors=True)
                if overrides is not None:
                    self.nonce_record(**overrides)
                decision = self.probe()
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.nonce_unknown"))
                self.assertIsNone(self.witness())

    def test_nonce_time_window(self):
        self.nonce_record()
        self.clock.t += 300
        self.assertEqual(self.probe().code, "allow.form.B26")
        shutil.rmtree(paths.witness_dir(self.deps, SID))
        self.clock.t += 1
        self.assertEqual(self.probe().code, "deny.nonce_unknown")
        # 発行より前の時刻（発行の記録の issued_at が今より後）も止める
        later = self.clock.now() + timedelta(seconds=60)
        self.nonce_record(issued_at=jsonio.iso_utc(later), expires_at=jsonio.iso_utc(later + timedelta(seconds=300)))
        self.assertEqual(self.probe().code, "deny.nonce_unknown")
        self.assertIsNone(self.witness())

    def test_existing_witness(self):
        # 使い捨て（impl-t202 との取り決め）: 同じ nonce の witness があれば上書きせずに止める
        self.nonce_record()
        self.assertEqual(self.probe().code, "allow.form.B26")
        first = self.witness()
        self.clock.t += 2
        decision = self.probe()
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.nonce_used"))
        self.assertEqual(self.witness(), first)
        safe_io.write_bytes(paths.witness_path(self.deps, SID, NONCE), b"{", self.roots)
        self.assertEqual(self.probe().code, "deny.nonce_used")

    def test_witness_write_failure(self):
        self.nonce_record()
        safe_io.write_bytes(paths.witness_dir(self.deps, SID), b"not a folder", self.roots)
        decision = self.probe()
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.witness_write"))


class CanaryTable(GuardBase):
    def test_ac11_rows(self):
        table = load_table("ac11_hook_canary.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                shutil.rmtree(paths.pending_dir(self.deps), ignore_errors=True)
                self.clock.t = 1795400000.0
                spec = row["input"]
                nonce = window.issue_pending(self.deps, RUN, ENTRY)
                if spec.get("pending") == "missing":
                    window.remove_pending(self.deps, nonce)
                advance = {"ttl": window.PENDING_TTL_S, "ttl+1": window.PENDING_TTL_S + 1}.get(spec.get("advance"), 1)
                self.clock.t += advance
                if "raw" in spec:
                    raw = spec["raw"].replace("@SID@", SID).encode("utf-8")
                else:
                    command = spec["command"].replace("@ENTRY@", ENTRY).replace("@R@", RUN).replace("@N@", nonce)
                    extra = {}
                    if "agent_type" in spec:
                        extra = {"agent_id": "a329dd7b878100ed6", "agent_type": spec["agent_type"]}
                    if "permission_mode" in spec:
                        extra["permission_mode"] = spec["permission_mode"]
                    raw = hook_input(spec.get("tool", "Bash"), {"command": command, "description": "d"}, **extra)
                root = spec["root"] if "root" in spec else ROOT
                decision = guard.decide_canary(raw, SID, spec.get("env_flags", ""), self.deps, root, self.allow)
                self.assertEqual(decision.exit_code, row["expect"]["exit"])
                path = paths.canary_path(self.deps, SID)
                if row["expect"]["record"] is None:
                    self.assertFalse(os.path.exists(path))
                    continue
                self.assertEqual(decision.lines, [guard.CANARY_MESSAGE])
                record = safe_io.read_json(path)
                self.assertEqual(schema.validate(record, schema.CANARY), [])
                self.assertEqual((record["run_id"], record["nonce_sha256"], record["session_id"]), (RUN, jsonio.sha256_hex(nonce), SID))
                self.assertEqual(record["observed_at"], jsonio.iso_utc(self.clock.now()))
                for name, value in row["expect"]["record"].items():
                    self.assertEqual(record[name], value, name)

    def test_record_failure_still_denies(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        safe_io.write_bytes(paths.session_dir(self.deps, SID), b"x", self.roots)
        command = 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)
        decision = guard.decide_canary(hook_input("Bash", {"command": command}), SID, "", self.deps, ROOT, self.allow)
        self.assertEqual(decision.exit_code, 2)
        self.assertEqual(decision.lines[0], guard.CANARY_MESSAGE)
        self.assertIn("canary.json", decision.lines[1])


class Main(GuardBase):
    def run_main(self, argv, raw, deps=None):
        err = io.StringIO()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guard.main(argv, deps=deps or self.deps, stdin=io.BytesIO(raw), stderr=err, plugin_root=ROOT, allow=self.allow)
        self.assertEqual(out.getvalue(), "")
        return code, err.getvalue()

    def test_arguments(self):
        good = ["--phase", "window", "--sid", SID, "--env-flags", ""]
        self.open_window()
        self.assertEqual(self.run_main(good, hook_input("Read", {}))[0], 0)
        for argv in (
            [],
            good[:4],
            good + ["x"],
            ["--sid", SID, "--phase", "window", "--env-flags", ""],
            ["--phase", "other", "--sid", SID, "--env-flags", ""],
            ["--phase", "window", "--sid", "a/b", "--env-flags", ""],
            ["--phase", "window", "--sid", ".hidden", "--env-flags", ""],
            ["--phase", "canary", "--sid", "..", "--env-flags", ""],
            # LD-121 の (3): --remain は最後に 0〜60 の整数だけ
            good + ["--remain"],
            good + ["--remain", "-1"],
            good + ["--remain", "61"],
            good + ["--remain", "1.5"],
            good + ["--remain", "1000"],
            good + ["--other", "5"],
            ["--phase", "window", "--remain", "5", "--sid", SID, "--env-flags", ""],
        ):
            with self.subTest(argv=argv):
                code, err = self.run_main(argv, hook_input("Read", {}))
                self.assertEqual(code, 2)
                self.assertIn("引数の形", err)
        self.assertEqual(guard.parse_args(["--phase", "canary", "--sid", SID, "--env-flags", "zz"]), ("canary", SID, "X", None))
        # canary の段で guard.sh が足す PATH の印 R（入口の印の後ろ）は、そのまま受け取る。並びの違う形は X
        for flags in ("R", "BR", "ER", "BER"):
            with self.subTest(flags=flags):
                self.assertEqual(guard.parse_args(["--phase", "canary", "--sid", SID, "--env-flags", flags]), ("canary", SID, flags, None))
        for flags in ("RB", "RR", "XR", "BEER"):
            with self.subTest(flags=flags):
                self.assertEqual(guard.parse_args(["--phase", "canary", "--sid", SID, "--env-flags", flags]), ("canary", SID, "X", None))
        self.assertEqual(guard.parse_args(good + ["--remain", "19"]), ("window", SID, "", 19))
        self.assertEqual(guard.parse_args(good + ["--remain", "0"]), ("window", SID, "", 0))
        # LD-133: 分かれた形の canary の段（split）と、その段だけの引数（--base・--client・--project・--cwd・--skip）は受け付けない
        for argv in (["--phase", "split", "--sid", SID, "--env-flags", "B", "--remain", "24"],
                     ["--phase", "split", "--sid", SID, "--env-flags", "B"],
                     good + ["--remain", "19", "--base", "x", "--client", "-"],
                     good + ["--project", "/w"], good + ["--cwd", "-"], good + ["--skip", "/tmp/w"]):
            with self.subTest(argv=argv):
                self.assertIsNone(guard.parse_args(argv))
        self.assertEqual(self.run_main(good + ["--remain", "19"], hook_input("Read", {}))[0], 0)

    def test_unexpected_errors(self):
        class Broken(object):
            home_base = self.home

            def now(self):
                raise RuntimeError("clock")

            def now_epoch(self):
                raise RuntimeError("clock")

        self.open_window()
        code, err = self.run_main(["--phase", "window", "--sid", SID, "--env-flags", ""], hook_input("Edit", {}), deps=Broken())
        self.assertEqual(code, 2)
        self.assertIn("想定外の失敗", err)
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        command = 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)
        code, err = self.run_main(["--phase", "canary", "--sid", SID, "--env-flags", ""], hook_input("Bash", {"command": command}), deps=Broken())
        self.assertEqual(code, 0)

    def canary_raw(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        command = 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)
        return hook_input("Bash", {"command": command})

    def test_canary_env_flags_from_environment(self):
        # LD-56 の (2): 環境の関数・SHELLOPTS・BASHOPTS・PS4 は python の段が自分の環境で見つけて env_flags に足す
        cases = (
            ("", {}, ""),
            ("B", {}, "B"),
            ("", {"BASH_FUNC_th%%": "() { :; }"}, "F"),
            ("", {"SHELLOPTS": "braceexpand"}, "S"),
            ("", {"BASHOPTS": "extglob"}, "O"),
            ("", {"PS4": "+ "}, "P"),
            ("BE", {"BASH_FUNC_a%%": "x", "SHELLOPTS": "x", "BASHOPTS": "x", "PS4": "x"}, "BEFSOP"),
            ("zz", {}, "X"),
            # guard.sh の PATH の印 R も canary の記録に残る（B03 は空のときだけ合格）
            ("R", {}, "R"),
            ("BR", {"PS4": "+ "}, "BRP"),
            ("BER", {"BASH_FUNC_a%%": "x", "SHELLOPTS": "x", "BASHOPTS": "x", "PS4": "x"}, "BERFSOP"),
            ("RB", {}, "X"),
        )
        for flags, extra, want in cases:
            with self.subTest(flags=flags, extra=sorted(extra)):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                with mock.patch.dict(os.environ, extra):
                    for name in [name for name in os.environ if name.upper() in ("SHELLOPTS", "BASHOPTS", "PS4") or name.upper().startswith("BASH_FUNC_")]:
                        if name not in extra and name.upper() not in [key.upper() for key in extra]:
                            del os.environ[name]
                    code, _err = self.run_main(["--phase", "canary", "--sid", SID, "--env-flags", flags], self.canary_raw())
                self.assertEqual(code, 2)
                record = safe_io.read_json(paths.canary_path(self.deps, SID))
                self.assertEqual(record["env_flags"], want)
                self.assertEqual(schema.validate(record, schema.CANARY), [])

    def test_bad_allowlist_denies_inside(self):
        self.open_window()
        broken = os.path.join(self.tmp, "allow.json")
        with open(broken, "w", encoding="utf-8") as handle:
            handle.write("{}")
        with self.assertRaises(guard.AllowlistError):
            guard.load_allowlist(broken)
        with mock.patch.object(guard, "allowlist_path", return_value=broken):
            decision = guard.decide_window(hook_input("Read", {}), SID, self.deps, ROOT, None)
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.internal"))
        self.assertEqual(self.log_lines()[-1]["code"], "deny.internal")


class Helpers(unittest.TestCase):
    def test_nested_key(self):
        self.assertFalse(guard.nested_key("command", "command"))
        self.assertFalse(guard.nested_key({"a": "command"}, "command"))
        self.assertTrue(guard.nested_key({"command": 1}, "command"))
        self.assertTrue(guard.nested_key([{"x": [{"command": None}]}], "command"))
        deep = {}
        cursor = deep
        for _index in range(70):
            cursor["x"] = {}
            cursor = cursor["x"]
        self.assertTrue(guard.nested_key(deep, "command"))

    def test_agent_allowed(self):
        # agent_check: 通すなら None、止めるなら符号（LD-131 の (1)。run_in_background は欄が無い・真偽値の false・文字列の "false" を
        # 通し、ほかの形だけが違うときは deny.agent_background）
        allow = guard.load_allowlist()
        self.assertIsNone(guard.agent_check(dict(AGENT_GOOD), allow))
        rows = (
            ({"run_in_background": True}, "deny.agent_background"),
            ({"run_in_background": None}, "deny.agent_background"),
            ({"run_in_background": 0}, "deny.agent_background"),
            ({"run_in_background": "False"}, "deny.agent_background"),
            ({"run_in_background": "true"}, "deny.agent_background"),
            ({"run_in_background": "false"}, None),
            ({"run_in_background": False}, None),
            ({"isolation": "worktree"}, "deny.agent"),
            ({"model": "x"}, "deny.agent"),
            ({"subagent_type": "general-purpose"}, "deny.agent"),
        )
        for change, code in rows:
            with self.subTest(change=change):
                value = dict(AGENT_GOOD)
                value.update(change)
                self.assertEqual(guard.agent_check(value, allow), code)
        value = dict(AGENT_GOOD)
        del value["run_in_background"]
        self.assertIsNone(guard.agent_check(value, allow))
        for value, expected in ((False, True), ("false", True), (True, False), ("False", False), ("", False), (0, False), (None, False)):
            with self.subTest(agent_background_ok=repr(value)):
                self.assertEqual(guard.agent_background_ok({"run_in_background": value}), expected)
        self.assertTrue(guard.agent_background_ok({}))
        for value in (None, "anaguma:static-reviewer", ["anaguma:static-reviewer"], 0):
            with self.subTest(tool_input=value):
                self.assertEqual(guard.agent_check(value, allow), "deny.agent")


class AllowlistRules(unittest.TestCase):
    def data(self):
        with open(guard.allowlist_path(), encoding="utf-8") as handle:
            return json.load(handle)

    def test_real_file_loads(self):
        allow = guard.Allowlist(self.data())
        self.assertIn("Bash", allow.names)
        self.assertNotIn("Edit", allow.names)

    def test_mutations_are_refused(self):
        mutations = (
            ("edit_in_fast_path", lambda d: d["fast_path"].append("Edit")),
            ("unknown_conditional", lambda d: d["conditional"].update({"WebFetch": "bb_forms"})),
            ("wrong_rule", lambda d: d["conditional"].update({"Write": "bb_forms"})),
            ("agent_without_namespace", lambda d: d["agents"].append("static-reviewer")),
            ("agent_keys_without_type", lambda d: d.update({"agent_input_keys": ["prompt"]})),
            ("agent_keys_missing", lambda d: d.pop("agent_input_keys")),
            ("bad_regex", lambda d: d["bb_forms"].append({"id": "B99", "re": "("})),
            ("duplicate_id", lambda d: d["bb_forms"].append({"id": "B04", "re": "x"})),
            ("probe_missing", lambda d: d.update({"probe_form_id": "B98"})),
            ("entry_dotdot", lambda d: d.update({"entry_relative": "references/../bb.sh"})),
            ("unknown_key", lambda d: d.update({"extra": 1})),
            ("schema", lambda d: d.update({"schema": "bb.window-allowlist/1"})),
            # LD-95 の (3): AskUserQuestion の許可する欄の一覧
            ("ask_input_without_questions", lambda d: d.update({"ask_input_keys": ["metadata"]})),
            ("ask_question_without_options", lambda d: d.update({"ask_question_keys": ["question", "header"]})),
            ("ask_allows_answers", lambda d: d["ask_option_keys"].append("answers")),
            ("ask_allows_annotations_on_top", lambda d: d["ask_input_keys"].append("annotations")),
            ("ask_option_keys_missing", lambda d: d.pop("ask_option_keys")),
            ("ask_key_with_dot", lambda d: d["ask_question_keys"].append("a.b")),
        )
        for name, mutate in mutations:
            with self.subTest(mutation=name):
                data = self.data()
                mutate(data)
                with self.assertRaises(guard.AllowlistError):
                    guard.Allowlist(data)


if __name__ == "__main__":
    unittest.main()
