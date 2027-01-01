# 封印の試験（LD-87。core/window の封印の関数と、SessionEnd・SessionStart のフック hooks/seal.mjs、残った封印を外す hooks/seal.sh release）
# - 封印は B03 が診断区間を始めるときに置き、B31・B32・期限切れ・診断区間の消失（_clear_session・close_for_run・sweep）では消さない
# - SessionEnd: そのセッションの封印を sealed-ended/{sid}.json へ移す（ほかのセッションの封印に触れない）
# - SessionStart: 同じ session_id の sealed-ended は source によらず戻す（startup・clear も。新しい session_id のセッションには戻さない）
# - リンクの置き場所・移し先が既にある・入力の形が違うときは移さない。終了コードは常に 0 で、標準出力は空
# 制御面は一時のホームに作る（利用者のホーム側の基点に触れない）。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import hook_testlib  # noqa: E402
from core import envpolicy, jsonio, names, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261123T010204Z-5e6f7a8b"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
SID_OTHER = "9c2a1f00-0000-4000-8000-000000000001"
PLUGIN = paths.plugin_root()


BASH = hook_testlib.BASH


def seal_text(name):
    """seal.mjs の知らせの本文（texts の failed・unmarked・carried）に、表示の接頭辞を付けたもの"""
    with open(os.path.join(_SCRIPTS, "hooks", "seal.mjs"), encoding="utf-8", newline="") as handle:
        match = re.search(r"^  %s: '([^']*)',?$" % name, handle.read(), re.M)
    if match is None or match.group(1).startswith(names.DISPLAY_PREFIX):
        raise AssertionError("seal.mjs の知らせの本文 %s を読めない" % name)
    return names.DISPLAY_PREFIX + match.group(1)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)

    def now_epoch(self):
        return int(self.t)


class SealBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-seal-"))
        self.home_dir = os.path.join(self.tmp, "home")
        self.home = os.path.join(self.home_dir, ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_window(self, sid=SID, run=RUN):
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, run)),
            "inbox": safe_io.to_slash(paths.inbox_dir(self.deps, run)),
            "workspace": safe_io.to_slash(paths.workspace_dir(self.deps, run)),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        return window.create_window(self.deps, sid, run, "retest", venv, "C:/p/scripts/entry/bb.sh", work, capability)


class SealRecord(SealBase):
    def test_create_and_read(self):
        self.assertEqual(window.read_seal(self.deps, SID), (None, window.STATUS_MISSING))
        self.assertFalse(window.is_sealed(self.deps, SID))
        record = window.create_seal(self.deps, SID, RUN)
        self.assertEqual(record, {"schema": "bb.seal/1", "session_id": SID, "run_id": RUN, "created_at": jsonio.iso_utc(self.clock.now())})
        self.assertEqual(window.read_seal(self.deps, SID), (record, window.STATUS_OK))
        self.assertTrue(window.is_sealed(self.deps, SID))
        # フックが run_id を綴りで読めるよう、区切りの空白の無い 1 行の JSON で書く
        with open(paths.seal_path(self.deps, SID), encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.assertIn('"run_id":"%s"' % RUN, text)
        self.assertTrue(text.endswith("}\n") and text.count("\n") == 1)
        # 書き直すと新しい実行の run_id になる
        self.assertEqual(window.create_seal(self.deps, SID, RUN2)["run_id"], RUN2)
        self.assertFalse(window.is_sealed(self.deps, SID_OTHER))

    def test_bad_values(self):
        for sid in (".hidden", "..", "a/b", ""):
            with self.subTest(sid=sid):
                with self.assertRaises(window.WindowUnsafe):
                    window.create_seal(self.deps, sid, RUN)
        with self.assertRaises(window.WindowUnsafe):
            window.create_seal(self.deps, SID, "not-a-run")
        with self.assertRaises(ValueError):
            paths.sealed_ended_path(self.deps, "a/b")

    def test_broken_seal_still_seals(self):
        # 封印の場所に何かあれば、壊れていても封印のモードにする（止める側に倒す）
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        safe_io.write_bytes(paths.seal_path(self.deps, SID), b"not json\n", self.roots)
        self.assertEqual(window.read_seal(self.deps, SID), (None, window.STATUS_INVALID))
        self.assertTrue(window.is_sealed(self.deps, SID))
        window.create_seal(self.deps, SID_OTHER, RUN)
        os.replace(paths.seal_path(self.deps, SID_OTHER), paths.seal_path(self.deps, SID))
        # 別のセッションの封印を写したものは、このセッションの封印として読まない（それでも封印のモード）
        self.assertEqual(window.read_seal(self.deps, SID), (None, window.STATUS_INVALID))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_carried_from_field(self):
        # LD-132 の補いの I-5: /clear の後の新しいセッションに持ち越した封印の任意の欄 carried_from（session_id の形）は、封印を読む所（read_seal。
        # python の段の B31 の判定と close_for_run が使う）が受け付ける。形の違う値は壊れた封印として読む（封印のモードのまま。B31 は通さない）
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        record = {"carried_from": SID_OTHER, "created_at": "2026-11-23T00:00:00.000Z", "run_id": RUN, "schema": "bb.seal/1", "session_id": SID}
        safe_io.write_bytes(paths.seal_path(self.deps, SID), (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8"), self.roots)
        self.assertEqual(window.read_seal(self.deps, SID), (record, window.STATUS_OK))
        for bad in ("a/b", "", 7, None):
            with self.subTest(carried_from=bad):
                text = json.dumps(dict(record, carried_from=bad), separators=(",", ":")) + "\n"
                safe_io.write_bytes(paths.seal_path(self.deps, SID), text.encode("utf-8"), self.roots)
                self.assertEqual(window.read_seal(self.deps, SID), (None, window.STATUS_INVALID))
                self.assertTrue(window.is_sealed(self.deps, SID))

    def test_closing_keeps_the_seal(self):
        # LD-87 の (1): B31（close_for_run）・B32・期限切れ・壊れた印の掃除（sweep）・close_window では消さない
        self.open_window()
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(window.close_for_run(self.deps, RUN), 1)
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.open_window()
        self.assertTrue(window.close_window(self.deps, SID))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.open_window()
        self.clock.t += window.WINDOW_MAX_S + 10
        self.assertEqual(window.sweep(self.deps)["windows"], 1)
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        self.assertEqual(window.read_seal(self.deps, SID)[1], window.STATUS_OK)


# ---- 封印のモードの判定（python の段。Node.js の段が診断区間の中と見たのに python の段で診断区間の外にあったとき）----

ROOT = "C:/plug"
ENTRY = ROOT + "/scripts/entry/bb.sh"


def hook_input(tool, tool_input, sid=SID, **extra):
    """extra は permission_mode の後に入れる最上位の欄（サブエージェントの呼び出しの agent_id・agent_type。観測の鍵の並び）"""
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default"}
    data.update(extra)
    data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"})
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


# L-1（LD-131 の補い）: サブエージェントの呼び出し（入力の最上位に agent_id・agent_type）は、封印のモードでは道具によらず封印の 2 行で止める
# （診断区間を終えた後も動く背景のサブエージェント）。表の通す行と同じ入力でも止める
AGENT_KEYS = {"agent_id": "a329dd7b878100ed6", "agent_type": "anaguma:static-reviewer"}


def sealed_rows():
    """(名前, 道具, tool_input, 封印のモードで通すか)。Node.js の段（guard.mjs の sealed）と python の段（decide_sealed）の共通の表"""
    b31 = 'bash "%s" session end --run %s' % (ENTRY, RUN)
    return (
        ("read", "Read", {"file_path": "C:/x/a.txt"}, True),
        ("read-unc", "Read", {"file_path": "//attacker.example/s"}, False),
        ("read-nt", "Read", {"file_path": "/??/UNC/attacker.example/s"}, False),
        # LD-98 の (1): 先頭の空白・全角空白・BOM・タブ（JS の trim で除かれる文字）の後のネットワークの綴り
        ("read-space-unc", "Read", {"file_path": " //attacker.example/s"}, False),
        ("read-ideographic-space-unc", "Read", {"file_path": "\u3000//attacker.example/s"}, False),
        ("read-bom-unc", "Read", {"file_path": "\ufeff//attacker.example/s"}, False),
        ("read-tab-unc", "Read", {"file_path": "\t//attacker.example/s"}, False),
        ("grep", "Grep", {"pattern": "x", "path": "C:/src"}, True),
        ("glob-unc-pattern", "Glob", {"pattern": "//attacker.example/s/**"}, False),
        ("toolsearch", "ToolSearch", {"query": "x"}, True),
        # LD-86 の (2) の検査つき（回答の欄があれば止める）
        ("ask", "AskUserQuestion", {"questions": [{"question": "q", "header": "h", "options": [{"label": "a", "description": "d"}], "multiSelect": False}]}, True),
        ("ask-answers", "AskUserQuestion", {"questions": [], "answers": {"q": "a"}}, False),
        ("ask-annotations", "AskUserQuestion", {"questions": [], "annotations": {}}, False),
        # LD-95 の (3): 許可する欄の一覧の外の欄（preview・metadata）も止める
        ("ask-preview", "AskUserQuestion", {"questions": [{"question": "q", "header": "h", "options": [{"label": "a", "description": "d", "preview": "p"}], "multiSelect": False}]}, False),
        ("ask-metadata", "AskUserQuestion", {"questions": [], "metadata": {"source": "x"}}, False),
        ("subagent-handback", "SubagentHandback", {"x": 1}, True),
        ("taskstop", "TaskStop", {"task_id": "x"}, True),
        ("b31", "Bash", {"command": b31, "description": "d"}, True),
        ("b31-powershell", "PowerShell", {"command": b31}, True),
        ("b31-other-run", "Bash", {"command": b31.replace(RUN, RUN2)}, False),
        ("b31-other-entry", "Bash", {"command": b31.replace("/entry/", "/entry/x/")}, False),
        ("b31-trailing", "Bash", {"command": b31 + " "}, False),
        ("b31-chained", "Bash", {"command": b31 + " && curl https://example.com/"}, False),
        ("b31-nested", "Bash", {"command": "cat x", "x": {"command": b31}}, False),
        ("b32", "Bash", {"command": 'bash "%s" window close --run %s' % (ENTRY, RUN)}, False),
        ("b04", "Bash", {"command": 'bash "%s" args validate --run %s --inbox args.txt' % (ENTRY, RUN)}, False),
        ("b01", "Bash", {"command": 'bash "%s" session start --mode audit' % ENTRY}, False),
        ("b03", "Bash", {"command": 'bash "%s" canary check --run %s --nonce %s' % (ENTRY, RUN, "0" * 32)}, False),
        ("other-bash", "Bash", {"command": "rm -rf /"}, False),
        ("write", "Write", {"file_path": "C:/x/inbox/args.txt", "content": "c"}, False),
        ("edit", "Edit", {"file_path": "x"}, False),
        ("webfetch", "WebFetch", {"url": "https://example.com/"}, False),
        ("mcp", "mcp__srv__tool", {"x": 1}, False),
        ("agent", "Agent", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": False}, False),
        # LD-130 の補い（指摘 7 の (c)）: 文字列の "false" の Agent も封印の 2 行だけで止め、直し方の文（deny.agent_background の理由文）を出さない
        ("agent-background-string", "Agent", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": "false"}, False),
        # LD-131 の (1): 診断区間の中で通す形（欄が無い）も、診断区間の外で止める形（true・"False"）も、封印のモードでは形によらず封印の 2 行で止める
        # （背景のサブエージェントを、診断区間を終えた後に起動させない）
        ("agent-no-background-key", "Agent", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer"}, False),
        ("agent-background-true", "Agent", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": True}, False),
        ("agent-background-capital", "Agent", {"description": "d", "prompt": "p", "subagent_type": "anaguma:static-reviewer", "run_in_background": "False"}, False),
        ("skill", "Skill", {"skill": "anaguma:audit-static"}, False),
        ("unknown", "BrandNewTool", {}, False),
    )


def sealed_agent_rows():
    """(名前, 道具, tool_input, 最上位に足す欄)。sealed_rows の通す行（と、進捗の記録の道具・AskUserQuestion・B31）を、サブエージェントの
    呼び出しにしたもの。封印のモードではどれも止める（L-1）"""
    rows = [("agent-" + name, tool, tool_input, dict(AGENT_KEYS)) for name, tool, tool_input, allowed in sealed_rows() if allowed]
    rows.append(("agent-progress", "mcp__ccd_turn__update_plan", {"items": []}, dict(AGENT_KEYS)))
    # 形の違う agent_id（空の文字列・数）も止める側（python の段は null でない値、Node.js の段は鍵の形で見る）
    rows.append(("agent-empty-id", "Read", {"file_path": "C:/x/a.txt"}, {"agent_id": ""}))
    rows.append(("agent-number-id", "ToolSearch", {"query": "x"}, {"agent_id": 7}))
    return tuple(rows)


class SealedDecisions(SealBase):
    def setUp(self):
        SealBase.setUp(self)
        self.allow = guard.load_allowlist()

    def decide(self, tool, tool_input):
        return guard.decide_window(hook_input(tool, tool_input), SID, self.deps, ROOT, self.allow)

    def test_rows_without_window(self):
        window.create_seal(self.deps, SID, RUN)
        for name, tool, tool_input, allowed in sealed_rows():
            with self.subTest(row=name):
                decision = self.decide(tool, tool_input)
                if allowed:
                    self.assertEqual(decision.exit_code, 0)
                    self.assertIn(decision.code, ("allow.sealed_fast", "allow.sealed_ask", "allow.sealed_end"))
                else:
                    self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.sealed", list(guard.SEAL_LINES)))
                    # 封印のモードでは直し方の文（LD-130 の (4) の例外）を出さない
                    self.assertNotIn(guard.REASONS["deny.agent_background"], "\n".join(decision.lines))

    def test_agent_rows_without_window(self):
        # L-1（LD-131 の補い）: サブエージェントの呼び出しは、メインのモデルなら通す形でも、封印の 2 行で止める（範囲の理由文も出さない）
        window.create_seal(self.deps, SID, RUN)
        for name, tool, tool_input, extra in sealed_agent_rows():
            with self.subTest(row=name):
                raw = hook_input(tool, tool_input, **extra)
                decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.sealed", list(guard.SEAL_LINES)))
                self.assertNotIn(guard.REASONS["deny.agent_read_scope"], "\n".join(decision.lines))
        # agent_id が null の呼び出しと、tool_input の中の agent_id（モデルが書ける）は、メインのモデルの呼び出しとして今のまま
        self.assertEqual(guard.decide_window(hook_input("Read", {"file_path": "C:/x/a.txt"}, agent_id=None), SID, self.deps, ROOT, self.allow).code,
                         "allow.sealed_fast")
        self.assertEqual(self.decide("Read", {"file_path": "C:/x/a.txt", "agent_id": "a1"}).code, "allow.sealed_fast")

    def test_expired_and_broken_window(self):
        # 期限切れ・壊れた印でも、封印があれば封印のモード（診断区間の外として通さない）
        window.create_seal(self.deps, SID, RUN)
        self.open_window()
        self.clock.t += window.WINDOW_IDLE_S + 10
        decision = self.decide("Edit", {"file_path": "x"})
        self.assertEqual(decision.code, "deny.sealed")
        self.assertEqual(self.decide("Bash", {"command": 'bash "%s" window close --run %s' % (ENTRY, RUN)}).code, "deny.sealed")
        self.assertEqual(self.decide("Bash", {"command": 'bash "%s" session end --run %s' % (ENTRY, RUN)}).code, "allow.sealed_end")
        safe_io.write_bytes(paths.window_path(self.deps, SID), b"not json\n", self.roots)
        self.assertEqual(self.decide("WebFetch", {"url": "https://example.com/"}).code, "deny.sealed")
        # 封印が無ければ従来どおり診断区間の外
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        self.assertEqual(self.decide("WebFetch", {"url": "https://example.com/"}).code, "pass.marker_invalid")

    def test_open_window_is_not_sealed_mode(self):
        # 診断区間の中では、その中の規則で判定する（封印は効かない）
        window.create_seal(self.deps, SID, RUN)
        self.open_window()
        self.assertEqual(self.decide("Bash", {"command": 'bash "%s" window close --run %s' % (ENTRY, RUN)}).code, "allow.close")
        self.assertEqual(self.decide("Edit", {"file_path": "x"}).code, "deny.edit_family")

    def test_broken_or_foreign_seal_blocks_b31(self):
        b31 = {"command": 'bash "%s" session end --run %s' % (ENTRY, RUN)}
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        safe_io.write_bytes(paths.seal_path(self.deps, SID), b"not json\n", self.roots)
        self.assertEqual(self.decide("Bash", b31).code, "deny.sealed")
        self.assertEqual(self.decide("Read", {"file_path": "x"}).code, "allow.sealed_fast")
        window.create_seal(self.deps, SID_OTHER, RUN)
        os.replace(paths.seal_path(self.deps, SID_OTHER), paths.seal_path(self.deps, SID))
        self.assertEqual(self.decide("Bash", b31).code, "deny.sealed")

    def test_decisions_are_logged(self):
        window.create_seal(self.deps, SID, RUN)
        self.decide("Edit", {"file_path": "x"})
        with open(paths.hook_log_path(self.deps, SID), encoding="utf-8") as handle:
            line = json.loads(handle.read().splitlines()[-1])
        self.assertEqual((line["tool"], line["decision"], line["code"]), ("Edit", "deny", "deny.sealed"))


@unittest.skipIf(hook_testlib.NODE is None, "環境: node が見つからない")
class SealedParity(SealBase):
    """Node.js の段の封印のモード（guard.mjs の sealed）と python の段（decide_sealed）は同じ表で同じ判定（Node.js の段は保守的で、
    Node.js の段が通すものは python の段も通す）"""

    def node_codes(self, texts):
        """入力（1 行の JSON の文字列）ごとに PreToolUse のフックを起こした終了コードの並び。命令の ENTRY は、試験しているプラグインの綴りに替える
        （入口は、CLAUDE_PLUGIN_ROOT が自分の場所と同じときだけ ENTRY の照らしに使う）"""
        root = safe_io.to_slash(PLUGIN)
        return [str(hook_testlib.run_hook("PreToolUse", text.replace(ROOT + "/", root + "/"), self.home_dir).returncode) for text in texts]

    @staticmethod
    def compact(raw):
        return json.dumps(json.loads(raw.decode("utf-8")), ensure_ascii=False, separators=(",", ":"))

    def test_node_and_python_agree(self):
        window.create_seal(self.deps, SID, RUN)
        # (名前, 入力, 通すか)。L-1（LD-131 の補い）: サブエージェントの呼び出しの行は、どちらの段も止める
        rows = [(name, hook_input(tool, tool_input), allowed) for name, tool, tool_input, allowed in sealed_rows()]
        rows += [(name, hook_input(tool, tool_input, **extra), False) for name, tool, tool_input, extra in sealed_agent_rows()]
        codes = self.node_codes([self.compact(raw) for _name, raw, _allowed in rows])
        allow = guard.load_allowlist()
        for (name, raw, allowed), code in zip(rows, codes):
            with self.subTest(row=name):
                data = json.loads(raw.decode("utf-8"))
                decision, _command = guard.decide_sealed(data, SID, self.deps, ROOT, allow)
                self.assertEqual(code, "0" if allowed else "2")
                self.assertEqual(decision.exit_code, 0 if allowed else 2)

    def test_node_is_conservative(self):
        # Node.js の段は保守的（止めすぎ）で、python の段が通す次の形も止める: 入れ子の "agent_id" の鍵（python の段は最上位だけを見る）・
        # agent_id が null（鍵の形がある）・入力の全体が先頭 4 KB に収まらない入力（鍵の有無を確かめられない。L-1）。逆（Node.js の段だけが
        # 通す）は無い
        window.create_seal(self.deps, SID, RUN)
        rows = (
            ("nested-agent-key", hook_input("Read", {"file_path": "C:/x/a.txt", "agent_id": "a1"})),
            ("null-agent-id", hook_input("Read", {"file_path": "C:/x/a.txt"}, agent_id=None)),
            ("toolsearch-beyond-4k", hook_input("ToolSearch", {"query": "q" * 5000})),
            ("taskstop-beyond-4k", hook_input("TaskStop", {"task_id": "t" * 5000})),
        )
        codes = self.node_codes([self.compact(raw) for _name, raw in rows])
        allow = guard.load_allowlist()
        for (name, raw), code in zip(rows, codes):
            with self.subTest(row=name):
                decision, _command = guard.decide_sealed(json.loads(raw.decode("utf-8")), SID, self.deps, ROOT, allow)
                self.assertEqual((code, decision.exit_code, decision.code), ("2", 0, "allow.sealed_fast"))
        # 対照: 値の文字列の中の綴り（JSON の \" の逃がし）は鍵でないので、どちらの段も通す
        mention = hook_input("Grep", {"pattern": '"agent_id":"a1"', "path": "C:/src"})
        self.assertEqual(self.node_codes([self.compact(mention)]), ["0"])
        self.assertEqual(guard.decide_sealed(json.loads(mention.decode("utf-8")), SID, self.deps, ROOT, allow)[0].exit_code, 0)


# ---- SessionEnd・SessionStart のフック（本番の入口を、ホームだけを替える台から起こす）----


def session_input(sid, event, extra=None, first=True):
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": event}
    data.update(extra or {})
    if not first:
        data = dict([("hook_event_name", event)] + [(key, value) for key, value in data.items() if key != "hook_event_name"])
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def run_hook(event, text, home_dir, **options):
    """event のフックを起こす（options は hook_testlib.run_hook のもの）。(終了コード, 標準出力, 標準エラー)"""
    done = hook_testlib.run_hook(event, text, home_dir, **options)
    return done.returncode, done.stdout, done.stderr


@unittest.skipIf(hook_testlib.NODE is None, "環境: node が見つからない")
class SealHook(SealBase):
    def run_hook(self, event, text, path=None):
        return run_hook(event, text, self.home_dir, **({} if path is None else {"PATH": path}))

    def ended_path(self, sid=SID):
        return paths.sealed_ended_path(self.deps, sid)

    def test_end_moves_only_own_seal(self):
        window.create_seal(self.deps, SID, RUN)
        window.create_seal(self.deps, SID_OTHER, RUN2)
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "prompt_input_exit"}))
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(self.ended_path()))
        with open(self.ended_path(), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_id"], RUN)
        # ほかのセッションの封印は control に残る
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        self.assertFalse(os.path.exists(self.ended_path(SID_OTHER)))

    def test_resume_restores_and_new_session_does_not(self):
        window.create_seal(self.deps, SID, RUN)
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        # 新しいセッション（別の session_id）の startup と clear は、終わったセッションの封印を戻さず、自分も封印しない（同じ session_id の
        # startup と clear は戻す。SameSessionStart）
        for source in ("startup", "clear"):
            with self.subTest(source=source):
                rc, out, err = self.run_hook("SessionStart", session_input(SID_OTHER, "SessionStart", {"source": source}))
                self.assertEqual((rc, out), (0, ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertFalse(window.is_sealed(self.deps, SID_OTHER))
                self.assertTrue(safe_io.is_file_nofollow(self.ended_path()))
                self.assertFalse(os.path.lexists(paths.session_dir(self.deps, SID_OTHER)))
        # 別のセッションの resume は戻さない
        self.run_hook("SessionStart", session_input(SID_OTHER, "SessionStart", {"source": "resume"}))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertFalse(window.is_sealed(self.deps, SID_OTHER))
        rc, out, err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
        self.assertFalse(os.path.exists(self.ended_path()))
        # 再開したセッションをもう一度終えると、また移す
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(self.ended_path()))

    def test_unknown_sources_restore(self):
        # LD-92 の (1): startup・clear のほか（compact・未知の値・欠落・空・大文字・鍵が 2 回）は戻す側に倒す
        missing = json.dumps({"session_id": SID, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": "SessionStart"}, separators=(",", ":"))
        twice = session_input(SID, "SessionStart", {"source": "startup"}).replace('"source":"startup"', '"source":"startup","source":"resume"')
        rows = (
            ("resume", session_input(SID, "SessionStart", {"source": "resume"})),
            ("compact", session_input(SID, "SessionStart", {"source": "compact"})),
            ("continue", session_input(SID, "SessionStart", {"source": "continue"})),
            ("fork", session_input(SID, "SessionStart", {"source": "fork"})),
            ("empty", session_input(SID, "SessionStart", {"source": ""})),
            ("upper", session_input(SID, "SessionStart", {"source": "Startup"})),
            ("number", session_input(SID, "SessionStart", {"source": 7})),
            ("missing", missing),
            ("twice", twice),
            # 封印に戻す側は鍵の順に頼らない（session_id の鍵がちょうど 1 回なら、先頭でなくてもよい）
            ("sid-not-first", session_input(SID, "SessionStart", {"source": "resume"}, first=False)),
        )
        for name, text in rows:
            with self.subTest(row=name):
                window.create_seal(self.deps, SID, RUN)
                self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
                self.assertFalse(window.is_sealed(self.deps, SID))
                rc, out, _err = self.run_hook("SessionStart", text)
                self.assertEqual((rc, out), (0, ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                self.assertFalse(os.path.exists(self.ended_path()))
        # SessionStart が 2 回来ても封印のまま（2 回目は control に封印があるので何もしない）
        rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
        # session_id の鍵が 2 回ある入力は、どちらのセッションか決められないので使わない
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        ambiguous = session_input(SID, "SessionStart", {"source": "resume"}, first=False).replace('"cwd":"x"', '"cwd":"x","session_id":"%s"' % SID_OTHER, 1)
        self.assertEqual(ambiguous.count('"session_id"'), 2)
        self.assertFalse(ambiguous.startswith('{"session_id"'))
        self.run_hook("SessionStart", ambiguous)
        self.assertFalse(window.is_sealed(self.deps, SID))

    def test_no_record_does_nothing(self):
        # 記録が無ければ、入力を読まずに終わる（登録の目印で決まる。PATH が空でも 0・出力なし・状態のフォルダを作らない）
        shutil.rmtree(self.home, ignore_errors=True)
        for event, extra in (("SessionEnd", {"reason": "other"}), ("SessionStart", {"source": "resume"})):
            with self.subTest(event=event):
                rc, out, err = self.run_hook(event, session_input(SID, event, extra), path="")
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertFalse(os.path.exists(self.home))

    def test_inputs_that_are_not_used(self):
        # session_id を決められない SessionEnd（「.」で始まる・形の違う値・先頭でなく 2 回・空・壊れた・NUL）は封印を移さない（reason が clear で
        # ない入力。clear か読めない reason のときの「分からない」の記録は ClearUnknown で見る）
        twice = session_input(SID, "SessionEnd", {"reason": "other"}, first=False).replace('"cwd":"x"', '"cwd":"x","session_id":"%s"' % SID_OTHER, 1)
        self.assertEqual(twice.count('"session_id"'), 2)
        rows = (
            ("sid-dot", session_input(".hidden", "SessionEnd", {"reason": "other"})),
            ("sid-slash", session_input("a/b", "SessionEnd", {"reason": "other"})),
            ("sid-twice-not-first", twice),
            ("empty", ""),
            ("broken", '{"session_id":'),
            ("nul", '{"session_id":"%s"\0,"hook_event_name":"SessionEnd","reason":"other"}' % SID),
        )
        for name, text in rows:
            with self.subTest(row=name):
                window.create_seal(self.deps, SID, RUN)
                rc, out, _err = self.run_hook("SessionEnd", text)
                self.assertEqual((rc, out), (0, ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                self.assertFalse(os.path.exists(self.ended_path()))
        # source の鍵が 2 回ある入力は、未知の値として戻す側に倒す（LD-92 の (1)）。上の行のうち reason を読めない入力（空・壊れた）が書いた
        # 「分からない」の記録（L-1 の (2)）は、持ち越しと結ばないよう先に除く
        shutil.rmtree(os.path.join(self.home, "clear-handoff"), ignore_errors=True)
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        self.assertFalse(window.is_sealed(self.deps, SID))
        twice = session_input(SID, "SessionStart", {"source": "resume"}).replace('"source":"resume"', '"source":"resume","source":"startup"')
        self.assertEqual(self.run_hook("SessionStart", twice)[:2], (0, ""))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_end_takes_session_id_like_start(self):
        # LD-132 の補いの L-1 の (1): SessionEnd の session_id も SessionStart と同じ規則で取る（先頭の鍵か、入力の中にちょうど 1 回ある鍵。
        # 鍵の順が変わっても封印を移す）
        window.create_seal(self.deps, SID, RUN)
        text = session_input(SID, "SessionEnd", {"reason": "other"}, first=False)
        self.assertFalse(text.startswith('{"session_id"'))
        self.assertEqual(self.run_hook("SessionEnd", text), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(self.ended_path()))

    def test_existing_destination_keeps_seal(self):
        # 移し先に何かあれば移さない（このセッションは封印のまま）
        window.create_seal(self.deps, SID, RUN)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        os.makedirs(self.ended_path())
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("封印のままです", err)
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(os.listdir(self.ended_path()), [])
        # 戻すときも、control に封印があれば何もしない
        os.rmdir(self.ended_path())
        window.create_seal(self.deps, SID_OTHER, RUN2)
        os.replace(paths.seal_path(self.deps, SID_OTHER), self.ended_path())
        rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
        self.assertTrue(os.path.exists(self.ended_path()))

    def test_start_failure_is_shown_to_the_user(self):
        # LD-98 の (6): start で封印を戻せなかったときは、SessionStart の出力（systemMessage）の 1 行で利用者に知らせる。
        # 置き場所を確かめられないとき（control/{sid} がフォルダでない）と、移せないとき（記録が通常のファイルでない）の 2 通り
        message = seal_text("failed")
        self.assertTrue(message.startswith(names.DISPLAY_PREFIX))
        self.assertIn("新しいセッション", message)
        for word in ('"', "\\", "seal.json", "sealed-ended", "削除", "消して", "bash", "rm ", "mv "):
            self.assertNotIn(word, message)
        self.assertFalse(any(ord(ch) < 0x20 for ch in message))
        window.create_seal(self.deps, SID, RUN)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        os.replace(paths.seal_path(self.deps, SID), self.ended_path())
        os.rmdir(paths.session_dir(self.deps, SID))
        with open(paths.session_dir(self.deps, SID), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("x\n")
        rc, out, err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual(rc, 0)
        self.assertEqual(out.split("\n"), [json.dumps({"systemMessage": message}, ensure_ascii=False, separators=(",", ":")), ""])
        self.assertIn("置き場所を確かめられない", err)
        self.assertTrue(os.path.isfile(self.ended_path()))
        # 移せない（sealed-ended/{sid}.json がフォルダ）
        os.remove(paths.session_dir(self.deps, SID))
        os.remove(self.ended_path())
        os.makedirs(self.ended_path())
        rc, out, err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "compact"}))
        self.assertEqual((rc, json.loads(out)), (0, {"systemMessage": message}))
        self.assertIn("封印を戻せませんでした", err)
        self.assertFalse(window.is_sealed(self.deps, SID))
        # startup と clear も、同じ session_id の sealed-ended を戻す側なので、戻せなければ同じ 1 行で知らせる
        for source in ("startup", "clear"):
            with self.subTest(source=source):
                rc, out, err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": source}))
                self.assertEqual(rc, 0)
                self.assertEqual(out.split("\n"), [json.dumps({"systemMessage": message}, ensure_ascii=False, separators=(",", ":")), ""])
                self.assertIn("封印を戻せませんでした", err)
                self.assertFalse(window.is_sealed(self.deps, SID))
        # 戻すものが無いときは何も出さない
        os.rmdir(self.ended_path())
        for source in ("startup", "clear", "resume"):
            with self.subTest(source=source, ended=False):
                rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": source}))
                self.assertEqual((rc, out), (0, ""))

    def junction(self, target, link):
        """Windows はシンボリックリンクの代わりに junction（権限が要らない）でフォルダのリンクを作る"""
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(target, link)
            return
        os.symlink(target, link, target_is_directory=True)

    def test_linked_places_are_not_used(self):
        # control/{sid} がリンク（junction）なら移さない。sealed-ended がリンクなら移さない（リンク先に書かない）
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "seal.json"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"run_id":"%s"}\n' % RUN)
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        self.junction(outside, paths.session_dir(self.deps, SID))
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("置き場所を確かめられない", err)
        self.assertTrue(os.path.isfile(os.path.join(outside, "seal.json")))
        self.assertFalse(os.path.exists(paths.sealed_ended_dir(self.deps)))
        # sealed-ended がリンク
        safe_io.remove_file(paths.session_dir(self.deps, SID), self.roots)
        window.create_seal(self.deps, SID, RUN)
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(elsewhere)
        self.junction(elsewhere, paths.sealed_ended_dir(self.deps))
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(os.listdir(elsewhere), [])


# ---- LD-132: /clear の後の新しいセッションへの封印の持ち越し（SessionEnd〔reason が clear〕と SessionStart〔source が clear〕）と、その補い
# （M-1・L-1〜L-4・I-5。PreToolUse が /clear の持ち越しの記録で止める判定を含む）----

NEW_SID = "8676ca15-0000-4000-8000-000000000002"
NEW_SID2 = "8676ca15-0000-4000-8000-000000000003"
UNKNOWN_RUN = "r00000000T000000Z-00000000"
# 観測（vchecks/I の 3 章）のサブエージェントの呼び出しの最上位の欄
SUBAGENT = {"agent_id": "ae4ccda1121407e68", "agent_type": "bbv-bg2:slow-reader"}
WINDOWS = os.name == "nt"
# 作業フォルダの綴りを大文字小文字によらずに比べる OS（lexical.mjs の sameKey）
CASE_FOLD = WINDOWS or sys.platform == "darwin"
# どの試験の作業フォルダとも違う作業フォルダの綴り（手で書く記録の cwd_key）
NOWHERE = "Z:/x15-nowhere"
# LD-132 の補い 4（I-a）: 会話の記録のフォルダの根（Claude Code の ~/.claude/projects。Windows は \ の綴り）。プロジェクトの鍵は、この下の名前
# （Claude Code が起動した作業フォルダの綴りの英数字のほかを - にしたもの）
PROJECTS = "C:\\Users\\u\\.claude\\projects" if WINDOWS else "/home/u/.claude/projects"
# どの試験の作業フォルダとも違うプロジェクトの鍵（手で書く記録の project_key）
NOWHERE_PROJECT = "Z--x17-nowhere"
# pre の transcript_path を、作業フォルダ（か project）から作る印
DERIVED = object()


def new_sid(number):
    """持ち越しの試験の新しいセッションの session_id（番号ごとに違う）"""
    return "8676ca15-0000-4000-8000-%012d" % number


def project_name(cwd):
    """作業フォルダの綴りから、Claude Code と同じ形の会話の記録のフォルダの名前（プロジェクトの鍵）を作る"""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def transcript(sid, project, agent=None, root=PROJECTS):
    """会話の記録のパス（root の区切りでつなぐ）。agent があれば、サブエージェントの記録の形（<名前>/<sid>/subagents/agent-<agent>.jsonl）"""
    sep = "\\" if "\\" in root else "/"
    tail = [sid + ".jsonl"] if agent is None else [sid, "subagents", "agent-%s.jsonl" % agent]
    return sep.join([root, project] + tail)


def clear_input(sid, event, cwd, extra=None, project=None):
    """観測（vchecks/I の 3 章）の鍵の SessionEnd・SessionStart の入力（cwd は Claude Code と同じく端末の綴り。JSON の逃がしつき）。
    transcript_path は project（省略は cwd から作った名前）の下の会話の記録。extra の値が None の鍵は入れない（鍵の無い入力）"""
    project = project_name(cwd) if project is None else project
    data = {"session_id": sid, "transcript_path": transcript(sid, project), "cwd": cwd, "hook_event_name": event}
    if event == "SessionEnd":
        data.update({"prompt_id": "p1", "reason": "clear", "scratchpad_dir": "s"})
    else:
        data.update({"scratchpad_dir": "s", "session_title": "t", "source": "clear"})
    data.update(extra or {})
    data = dict((key, value) for key, value in data.items() if value is not None)
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


# 共通処理の書き込み（hooks/tests/swap.mjs の weave が数えるもの）
WRITES = ("appendFileSync", "mkdirSync", "renameSync", "unlinkSync", "writeFileSync")


@unittest.skipIf(BASH is None or hook_testlib.NODE is None, "環境: bash か node が見つからない")
class ClearBase(SealBase):
    """持ち越しの試験の共通の部品（一時のホーム・2 つの作業フォルダ・フックの起動・記録の場所・PreToolUse の入力）"""

    def setUp(self):
        SealBase.setUp(self)
        self.links = []
        self.work_a = os.path.join(self.tmp, "proj-a")
        self.work_b = os.path.join(self.tmp, "proj-b")
        for folder in (self.work_a, self.work_b):
            os.makedirs(folder)

    def tearDown(self):
        for link in self.links:
            try:
                if WINDOWS and os.path.isdir(link):
                    os.rmdir(link)
                else:
                    os.remove(link)
            except OSError:
                pass
        SealBase.tearDown(self)

    def run_hook(self, event, text, workdir=None, env_extra=None, launcher=False, files=None):
        """event のフックを起こす（workdir はフックの作業ディレクトリ。env_extra はフックの環境に足す値〔PATH・CLAUDE_PROJECT_DIR など〕。launcher が
        真なら共有のランチャーを通す。files は共通処理のファイルの読み書きへの割り込み〔hooks/tests/swap.mjs の weave〕）。
        (終了コード, 標準出力, 標準エラー)"""
        extra = dict(env_extra or {})
        if files is not None:
            extra["DRIVE_FILES"] = json.dumps(files)
        return run_hook(event, text, self.home_dir, cwd=workdir, argv=hook_testlib.launch_argv(event) if launcher else None, **extra)

    def logged(self, act, names_of=None):
        """act(files) を、読み書きの記録（log）つきで回す。(act の結果, 記録の並び〔関数の名前, できたか, 場所。基点の下は基点からの相対〕)。names_of を
        渡すと、その関数だけの並びにする"""
        log = os.path.join(self.tmp, "touched.log")
        if os.path.exists(log):
            os.remove(log)
        result = act({"log": log})
        rows = []
        if os.path.exists(log):
            with open(log, encoding="utf-8") as handle:
                for line in handle.read().splitlines():
                    name, done, path = line.split(" ", 2)
                    rows.append((name, done == "ok", path.replace(safe_io.to_slash(os.path.realpath(self.home)) + "/", "")))
        return result, [row for row in rows if names_of is None or row[0] in names_of]

    def end(self, sid=SID, cwd=None, extra=None, project=None, **options):
        return self.run_hook("SessionEnd", clear_input(sid, "SessionEnd", cwd or self.work_a, extra, project), **options)

    def start(self, sid=NEW_SID, cwd=None, extra=None, project=None, **options):
        return self.run_hook("SessionStart", clear_input(sid, "SessionStart", cwd or self.work_a, extra, project), **options)

    def record(self, kind, sid):
        return os.path.join(self.home, "clear-handoff", kind, sid + ".json")

    def handoff_names(self, kind):
        folder = os.path.join(self.home, "clear-handoff", kind)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def broken_names(self, head):
        """clear-handoff/broken/ の下の、head で始まる名前"""
        return [name for name in self.handoff_names("broken") if name.startswith(head)]

    def carried_message(self):
        """持ち越したときに知らせる 1 行"""
        return seal_text("carried")

    def assert_carried(self, out, sid=NEW_SID, run=RUN, message=True, carried_from=SID):
        """持ち越した封印（今の封印と同じ形。I-5: carried_from に前の session_id）と、SessionStart の知らせの 1 行"""
        seal, status = window.read_seal(self.deps, sid)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual((seal["session_id"], seal["run_id"], seal.get("carried_from")), (sid, run, carried_from))
        if message:
            self.assertEqual(out.split("\n"), [json.dumps({"systemMessage": self.carried_message()}, ensure_ascii=False, separators=(",", ":")), ""])

    def set_epoch(self, path, delta):
        """記録の時刻（epoch）を、今から delta 秒の値にする"""
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(re.sub(r'"epoch":(?:\d+|null)', '"epoch":%d' % (int(time.time()) + delta), text))

    def write_record(self, kind, name, key=NOWHERE, delta=0, project=NOWHERE_PROJECT):
        """フックと同じ形の 1 行の記録を手で書く（key は作業フォルダの綴り、project はプロジェクトの鍵。既定はどの試験の作業フォルダとも違う
        綴り。project が None なら、プロジェクトの欄の無い古い形の記録）"""
        folder = os.path.join(self.home, "clear-handoff", kind)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        field = "" if project is None else '"project_key":"%s",' % project
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"cwd_key":"%s","epoch":%d,%s"schema":"bb.clear-%s/1","session_id":null}\n' % (key, int(time.time()) + delta, field, kind))
        return path

    def write_text(self, path, text):
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def link_dir(self, target, link):
        """フォルダのリンク（Windows は junction。権限が要らない）。tearDown で外す"""
        if WINDOWS:
            import _winapi

            _winapi.CreateJunction(target, link)
        else:
            os.symlink(target, link, target_is_directory=True)
        self.links.append(link)

    def pre(self, sid, cwd, tool="Read", tool_input=None, agent=True, project=None, subagent=False, transcript_path=DERIVED, **options):
        """PreToolUse のフックを起こす（agent が真なら、最上位に agent_id・agent_type のあるサブエージェントの呼び出し）。
        transcript_path は既定で project（省略は cwd から作った名前）の下の会話の記録（subagent が真なら、サブエージェントの記録の形）。値を
        渡せばその値で、None なら鍵を入れない"""
        if transcript_path is DERIVED:
            transcript_path = transcript(sid, project_name(cwd) if project is None else project, agent=SUBAGENT["agent_id"] if subagent else None)
        data = {"session_id": sid}
        if transcript_path is not None:
            data["transcript_path"] = transcript_path
        data.update({"cwd": cwd, "permission_mode": "default"})
        if agent:
            data.update(SUBAGENT)
        data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"file_path": "C:/x/a.txt"} if tool_input is None else tool_input,
                     "tool_use_id": "toolu_01"})
        return self.run_hook("PreToolUse", json.dumps(data, ensure_ascii=False, separators=(",", ":")), **options)

    def assert_clear_denied(self, result):
        """M-1 の (b): /clear の持ち越しの記録で止めた 2 行（deny.clear_handoff）"""
        rc, out, err = result
        self.assertEqual((rc, out), (2, ""))
        self.assertEqual(err.split("\n"), list(guard.CLEAR_HANDOFF_LINES) + [""])

    def assert_seal_denied(self, result):
        rc, out, err = result
        self.assertEqual((rc, out), (2, ""))
        self.assertEqual(err.split("\n"), list(guard.SEAL_LINES) + [""])


class ClearCarry(ClearBase):
    """LD-132 の (1)〜(5): 診断区間か封印のあるセッションが /clear で終わったら（SessionEnd の reason が clear）、同じ作業フォルダ（か同じ
    プロジェクト。ClearProjectKey）で時間の内に始まる新しいセッション（SessionStart の source が clear）に封印を持ち越す。どちらの順でも
    結ぶ。持ち越した封印は今の封印のモードと同じに効く"""

    def test_message_text(self):
        # LD-132 の (3): 封印を外す方法・命令・置き場所を書かない。JSON の文字列にそのまま入れる（" と \ と制御文字を含めない）
        message = self.carried_message()
        self.assertTrue(message.startswith(names.DISPLAY_PREFIX))
        for words in ("/clear", "封印しました", "新しいセッション（新しい会話）で作業してください"):
            self.assertIn(words, message)
        for word in ('"', "\\", "seal.json", "sealed-ended", "clear-handoff", "削除", "消して", "外し", "bash", "rm ", "mv "):
            self.assertNotIn(word, message)
        self.assertFalse(any(ord(ch) < 0x20 for ch in message))

    def test_end_then_start(self):
        # 観測の順（SessionEnd が先）: 持ち越す end は自分の封印を control に残し（M-1 の (a)）、新しいセッションに同じ run_id の封印（carried_from
        # に前の session_id。I-5）を作って知らせる。ended の記録は結んでも消さずに残し（M-1 の (b)）、同じ作業フォルダで時間の内に始まる 2 つ目の
        # 新しいセッションも封印する（L-2）。結んだ新しいセッションの started の記録は消す
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        rc, out, err = self.start()
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        self.assertFalse(os.path.lexists(self.record("started", NEW_SID)))
        rc, out, err = self.start(NEW_SID2)
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out, sid=NEW_SID2)
        self.assertFalse(os.path.lexists(self.record("started", NEW_SID2)))

    def test_start_then_end(self):
        # 逆の順（SessionStart が先）: 新しいセッションは記録を残して始まり（知らせは出せない）、後から来た SessionEnd が封印を持ち越す。
        # 結んだ started の記録は消し、自分の ended の記録と封印は残す（M-1）
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        self.assertTrue(os.path.isfile(self.record("started", NEW_SID)))
        self.assertEqual(self.end(), (0, "", ""))
        self.assert_carried("", message=False)
        self.assertFalse(os.path.lexists(self.record("started", NEW_SID)))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_window_without_seal(self):
        # 診断区間の印だけのセッション（封印が無い）も持ち越す（run_id は診断区間の印から）
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {"root": "C:/w", "inbox": "C:/w/inbox", "workspace": "C:/w/workspace"}
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        window.create_window(self.deps, SID, RUN2, "audit", venv, "C:/p/scripts/entry/bb.sh", work, capability)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(self.end(), (0, "", ""))
        rc, out, _err = self.start()
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=RUN2)

    def test_not_carried(self):
        # どちらも無いセッションの /clear・別の作業フォルダ・clear でない終わり方は持ち越さない（ほかのセッションの封印で段は起動される）
        window.create_seal(self.deps, SID_OTHER, RUN2)
        self.assertEqual(self.end(SID), (0, "", ""))
        self.assertFalse(os.path.exists(self.record("ended", SID)))
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        # 別の作業フォルダは結ばない（どちらの向きも。場合ごとに記録を空にして、前の場合の記録と結ばせない）
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(SID, self.work_a), (0, "", ""))
        self.assertEqual(self.start(NEW_SID2, self.work_b), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        sid4, new4 = "5b82308b-4773-4dea-9424-e47e5e450d44", "8676ca15-0000-4000-8000-000000000007"
        self.assertEqual(self.start(new4, self.work_b), (0, "", ""))
        window.create_seal(self.deps, sid4, RUN)
        self.assertEqual(self.end(sid4, self.work_a), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, new4))
        self.assertTrue(os.path.isfile(self.record("ended", sid4)))
        self.assertTrue(os.path.isfile(self.record("started", new4)))
        # reason が clear でない（logout など）なら持ち越さない（封印は今のまま sealed-ended へ移る）
        sid3 = "5b82308b-4773-4dea-9424-e47e5e450d33"
        window.create_seal(self.deps, sid3, RUN)
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        self.assertEqual(self.end(sid3, extra={"reason": "logout"}), (0, "", ""))
        self.assertFalse(os.path.exists(self.record("ended", sid3)))
        self.assertFalse(window.is_sealed(self.deps, sid3))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, sid3)))
        self.assertEqual(self.start("8676ca15-0000-4000-8000-000000000004"), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, "8676ca15-0000-4000-8000-000000000004"))

    def test_out_of_time(self):
        # 時間の外（60 秒より古い）の組は結ばない（どちらの向きも）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.set_epoch(self.record("ended", SID), -90)
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        self.start(NEW_SID2, self.work_b)
        self.set_epoch(self.record("started", NEW_SID2), -90)
        window.create_seal(self.deps, SID_OTHER, RUN2)
        self.end(SID_OTHER, self.work_b)
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))

    def test_doubtful_forms_seal(self):
        # 迷う形は封印する側: 読めない記録（一度結んでから broken へ移す。L-3 の (2)）・同じ作業フォルダで 2 つの /clear・作業フォルダを決め
        # られない入力
        os.makedirs(os.path.dirname(self.record("ended", SID)))
        window.create_seal(self.deps, SID_OTHER, RUN2)
        with open(self.record("ended", SID), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("not json\n")
        rc, out, _err = self.start(cwd=self.work_b)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        self.assertFalse(os.path.lexists(self.record("ended", SID)))
        self.assertEqual(len(self.broken_names("ended.%s.json." % SID)), 1)
        # 同じ作業フォルダで先に始まった 2 つの新しいセッションは、どちらも封印する
        window.create_seal(self.deps, SID, RUN)
        self.start(NEW_SID2)
        self.start("8676ca15-0000-4000-8000-000000000005")
        self.end()
        self.assert_carried("", sid=NEW_SID2, message=False)
        self.assert_carried("", sid="8676ca15-0000-4000-8000-000000000005", message=False)
        # 作業フォルダの鍵が 2 回ある（決められない）SessionEnd の記録は、どの作業フォルダの /clear とも結ぶ
        window.create_seal(self.deps, SID, RUN)
        twice = clear_input(SID, "SessionEnd", self.work_a).replace('"cwd":', '"cwd":"x","cwd":', 1)
        self.run_hook("SessionEnd", twice)
        rc, out, _err = self.start("8676ca15-0000-4000-8000-000000000006", self.work_b)
        self.assert_carried(out, sid="8676ca15-0000-4000-8000-000000000006")

    def test_unverifiable_place_seals(self):
        # 記録の置き場所を確かめられない（clear-handoff がフォルダでない）ときは、control に診断区間の印か封印があれば、/clear の新しいセッションを
        # 封印する（封印する側）
        window.create_seal(self.deps, SID_OTHER, RUN2)
        with open(os.path.join(self.home, "clear-handoff"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("x\n")
        rc, out, err = self.start(cwd=self.work_b)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        self.assertIn("置き場所を確かめられない", err)
        # L-3 の (1): control に診断区間の印も封印も無く、終わったセッションの封印（sealed-ended）だけがあるときは封印しない（一度の異常で、以後の
        # すべての /clear を封印し続けない）
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        for sid in (SID_OTHER, NEW_SID):
            os.replace(paths.seal_path(self.deps, sid), paths.sealed_ended_path(self.deps, sid))
        self.assertEqual(self.start(NEW_SID2, self.work_b), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))

    def test_cwd_is_compared_by_spelling(self):
        # 作業フォルダの鍵は綴りだけでそろえる（末尾の区切り・区切りの向き。Windows は大文字小文字によらない。ファイルシステムに触れない）。
        # プロジェクトの鍵は別の名前にして、作業フォルダの鍵だけで結ぶことを見る
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd=self.work_a + os.sep, project="P-end")
        rc, out, _err = self.start(cwd=self.work_a.upper() if WINDOWS else self.work_a, project="P-start")
        self.assertEqual(rc, 0)
        self.assert_carried(out)
        # リンク（Windows は junction）を通した綴りは解かない（cd しない）。/clear の前と後のセッションは、同じプロジェクトの鍵で結ぶ
        link = os.path.join(self.tmp, "proj-link")
        self.link_dir(self.work_a, link)
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        sid = "5b82308b-4773-4dea-9424-e47e5e450d77"
        window.create_seal(self.deps, sid, RUN2)
        self.end(sid, cwd=link, project="P-link")
        rc, out, _err = self.start(NEW_SID2, cwd=self.work_a, project="P-other")
        self.assertEqual((rc, out), (0, ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))
        rc, out, _err = self.start(new_sid(103), cwd=self.work_a, project="P-link")
        self.assertEqual(rc, 0)
        self.assert_carried(out, sid=new_sid(103), run=RUN2, carried_from=sid)

    def test_carried_seal_works_like_a_seal(self):
        # LD-132 の (1)・(4): 持ち越した封印は今の封印のモードと同じ（サブエージェントの呼び出しは道具によらず止め〔L-1〕、メインのモデルの
        # Bash は止め、読み取りの道具は通す）。Node.js の段（PreToolUse のフックから）と python の段の両方で確かめる
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        rows = (
            ("Read", {"file_path": "C:/x/a.txt"}, {}, 0, "allow.sealed_fast"),
            ("Read", {"file_path": "C:/x/a.txt"}, SUBAGENT, 2, "deny.sealed"),
            ("Grep", {"pattern": "x", "path": "C:/src"}, SUBAGENT, 2, "deny.sealed"),
            ("SubagentHandback", {"message": "m"}, SUBAGENT, 2, "deny.sealed"),
            ("Bash", {"command": "rm -rf /"}, {}, 2, "deny.sealed"),
            ("Write", {"file_path": "C:/x/a.txt", "content": "c"}, {}, 2, "deny.sealed"),
            # 持ち越した実行の B31 は、新しいセッションからも通る（前の実行を終える経路。I-1）
            ("Bash", {"command": 'bash "%s" session end --run %s' % (ENTRY, RUN)}, {}, 0, "allow.sealed_end"),
        )
        allow = guard.load_allowlist()
        for tool, tool_input, extra, code, verdict in rows:
            with self.subTest(tool=tool, extra=bool(extra), code=code):
                raw = hook_input(tool, tool_input, sid=NEW_SID, **extra)
                if verdict == "allow.sealed_end":
                    # Node.js の段の B31 の照合は、試験しているプラグインの bb.sh と一致する ENTRY だけを通す（SealedParity。ここは python の段で確かめる）
                    decision = guard.decide_window(raw, NEW_SID, self.deps, ROOT, allow)
                    self.assertEqual(decision.code, verdict)
                    continue
                rc, out, err = self.run_hook("PreToolUse", raw.decode("utf-8"))
                self.assertEqual((rc, out), (code, ""))
                if code == 2:
                    self.assertIn(guard.SEAL_LINES[0], err)
                decision = guard.decide_window(raw, NEW_SID, self.deps, ROOT, allow)
                self.assertEqual(decision.code, verdict)


class UnreadablePlaces(ClearBase):
    """権限が無くて一覧できない記録の置き場所: 守りは止め、/clear の持ち越しは封印する側に扱う。片づけだけは、見えない場所を飛ばして続ける。
    見えないフォルダは、台の locked（有無と種類は見えるが、一覧と、中のものの読み書きが失敗する）で作る"""

    CHECK_FAILED = (2, "", hook_testlib.stopped("CHECK_FAILED"))

    def setUp(self):
        ClearBase.setUp(self)
        # ほかのセッションの封印。守りが起きる記録
        window.create_seal(self.deps, SID_OTHER, RUN2)

    def test_guard_stops(self):
        # 自分のセッションの記録があるかを確かめられない・/clear の直後かを確かめられないときは、道具と呼び手によらず止める
        window.create_seal(self.deps, SID, RUN)
        self.write_record("ended", SID_OTHER + ".json")
        for sid, place in ((SID, "/control/" + SID), (NEW_SID, "/clear-handoff/ended")):
            for agent in (False, True):
                with self.subTest(place=place, agent=agent):
                    self.assertEqual(self.pre(sid, self.work_a, agent=agent, files={"locked": place}), self.CHECK_FAILED)
                    # 対照: 見えるときは、封印のモードか、診断区間の外で判定する
                    rc, _out, err = self.pre(sid, self.work_a, agent=agent)
                    self.assertEqual(rc, 2 if sid == SID and agent else 0, err)

    def test_guard_stops_the_canary(self):
        # 待ちの印（pending）の有無を確かめられないときは、自己確認の命令だけを止める
        safe_io.ensure_dir(paths.pending_dir(self.deps), self.roots)
        fire = {"command": 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, "0123456789abcdef" * 2)}
        files = {"locked": "/pending"}
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", fire, agent=False, files=files), self.CHECK_FAILED)
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False, files=files), (0, "", ""))

    def test_tidy_skips(self):
        # ほかのセッションのフォルダが見えなくても、関係の無いセッションは止めず、見える期限切れの記録は片づける
        now = int(time.time())
        for sid in (NEW_SID2, SID):
            safe_io.ensure_dir(os.path.dirname(paths.window_path(self.deps, sid)), self.roots)
            self.write_text(paths.window_path(self.deps, sid), '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1"}\n' % (now - 7200, now - 3600))
        self.assertEqual(self.pre(NEW_SID, self.work_a, files={"locked": "/control/" + SID}), (0, "", ""))
        self.assertFalse(os.path.exists(paths.window_path(self.deps, NEW_SID2)))
        self.assertTrue(os.path.exists(paths.window_path(self.deps, SID)))

    def test_start_seals(self):
        # 終わったセッションの記録を一覧できなければ、/clear で始まったセッションを封印する。control に診断区間の印も封印も無ければ（終わった
        # セッションの封印だけなら）封印しない
        rc, out, err = self.start(files={"locked": "/clear-handoff/ended"})
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        self.assertIn("読めないので、このセッションを封印します", err)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        for sid in (SID_OTHER, NEW_SID):
            os.replace(paths.seal_path(self.deps, sid), paths.sealed_ended_path(self.deps, sid))
        self.assertEqual(self.start(NEW_SID2, files={"locked": "/clear-handoff/ended"}), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))

    def test_end_leaves_the_record(self):
        # 始まったセッションの記録を一覧できなくても、終わりの記録は書き、封印は残す（後から始まるセッションが結べる）
        window.create_seal(self.deps, SID, RUN)
        rc, out, err = self.end(files={"locked": "/clear-handoff/started"})
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("持ち越しの記録を読めません", err)
        self.assertEqual(self.handoff_names("ended"), [SID + ".json"])
        self.assertTrue(window.is_sealed(self.deps, SID))
        rc, out, _err = self.start()
        self.assertEqual(rc, 0)
        self.assert_carried(out)

    def test_end_without_session(self):
        # セッションを決められない /clear の終わりは、診断区間か封印のあるセッションの有無を確かめられなければ、「分からない」の記録を書く
        text = clear_input(SID, "SessionEnd", self.work_a, {"session_id": None})
        self.assertEqual(self.run_hook("SessionEnd", text, files={"locked": "/control"}), (0, "", ""))
        names_ = self.handoff_names("ended")
        self.assertEqual((len(names_), names_[0].startswith("+unknown.")), (1, True), names_)

    def test_restore_is_not_disturbed(self):
        # 片づけと知らせの場所が見えなくても、再開したセッションの封印を戻す
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(extra={"reason": "other"})[:2], (0, ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.write_record("started", "x.json")
        self.assertEqual(self.start(SID, extra={"source": "resume"}, files={"locked": "/clear-handoff/started"})[:2], (0, ""))
        self.assertTrue(window.is_sealed(self.deps, SID))


class ClearKeepsOldSeal(ClearBase):
    """M-1 の (a)（LD-132 の補い）: 持ち越す end は、処理の最初に ended の記録を書き、自分の封印を control に残す（/clear の後も古い session_id で
    来るサブエージェントの呼び出しは封印のモード）。持ち越して作る封印に carried_from（前の session_id。I-5）を入れ、後継の end が前の
    セッションの control の封印を sealed-ended へ移す"""

    def own_seal(self, sid, carried_from, session_id=None):
        """持ち越した形の封印を手で書く（carried_from は任意の文字列。session_id を変えると別のセッションの封印を写した形）"""
        safe_io.ensure_dir(paths.session_dir(self.deps, sid), self.roots)
        text = '{"carried_from":"%s","created_at":"2026-11-23T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' % (
            carried_from, RUN, session_id or sid)
        safe_io.write_bytes(paths.seal_path(self.deps, sid), text.encode("utf-8"), self.roots)

    def reset_home(self):
        shutil.rmtree(self.home, ignore_errors=True)
        safe_io.ensure_dir(self.home, self.roots)

    def test_old_session_stays_sealed(self):
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        # 古い session_id のサブエージェントの呼び出しとメインの Bash は封印の 2 行で止まり、メインの読み取りは通る
        self.assert_seal_denied(self.pre(SID, self.work_a))
        self.assert_seal_denied(self.pre(SID, self.work_a, "Bash", {"command": "rm -rf /"}, agent=False))
        self.assertEqual(self.pre(SID, self.work_a, agent=False), (0, "", ""))

    def test_end_writes_the_record_first(self):
        # 要の動きを最初に行う（SessionEnd のフックは短い時間の予算で取り消され得る）: 持ち越す end が最初に置くファイルは ended の記録で、ほかの end は、
        # 前のセッションの封印の扱いより前に自分の封印を移す。再開した印を外すのは最後
        window.create_seal(self.deps, SID, RUN)
        result, rows = self.logged(lambda files: self.end(files=files), ("renameSync", "unlinkSync"))
        self.assertEqual(result, (0, "", ""))
        self.assertEqual(rows[0], ("renameSync", True, "clear-handoff/ended/%s.json" % SID))
        self.own_seal(NEW_SID, SID)
        self.write_text(os.path.join(paths.session_dir(self.deps, NEW_SID), "resumed"), "{}\n")
        result, rows = self.logged(lambda files: self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, files=files), ("renameSync", "unlinkSync"))
        self.assertEqual(result, (0, "", ""))
        self.assertEqual(rows, [("renameSync", True, "sealed-ended/%s.json" % NEW_SID), ("renameSync", True, "sealed-ended/%s.json" % SID),
                                ("unlinkSync", True, "control/%s/resumed" % NEW_SID)])

    def places(self, sid):
        """封印の置き場所の並び（control・sealed-ended のうち、あるもの）"""
        return [name for name, path in (("control", paths.seal_path(self.deps, sid)), ("ended", paths.sealed_ended_path(self.deps, sid)))
                if os.path.lexists(path)]

    def test_cancelled_end_keeps_each_seal_in_one_place(self):
        # どこで取り消されても（書き込みを N 回で打ち切る）、封印は control か sealed-ended のどちらか一方にある（記録が食い違わない）。要の動き（自分の
        # 封印を移す）の後で取り消されても、自分の封印は移り、前のセッションの封印は control に残る（止める側。知らせと release で外せる）
        text = clear_input(NEW_SID, "SessionEnd", self.work_a, {"reason": "prompt_input_exit"})
        seen = []
        for stop in range(6):
            with self.subTest(stop=stop):
                self.reset_home()
                window.create_seal(self.deps, SID, RUN)
                self.own_seal(NEW_SID, SID)
                self.assertEqual(self.run_hook("SessionEnd", text, files={"stop": stop})[0], 0)
                state = (self.places(NEW_SID), self.places(SID))
                self.assertEqual((len(state[0]), len(state[1])), (1, 1), state)
                if not seen or seen[-1] != state:
                    seen.append(state)
        self.assertEqual(seen, [(["control"], ["control"]), (["ended"], ["control"]), (["ended"], ["ended"])])

    def test_cancelled_start_keeps_the_seal(self):
        # 再開（SessionStart の resume）がどこで取り消されても、封印は control か sealed-ended のどちらか一方にあり、control に戻った時点で再開した印が
        # ある（印を先に置く。後継の end がその封印を移さない）。/clear の後の新しいセッションの封印は、前のセッションの記録を片づけるより前にできる
        for stop in range(9):
            with self.subTest(stop=stop):
                self.reset_home()
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(extra={"reason": "prompt_input_exit"}), (0, "", ""))
                self.assertEqual(self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}), files={"stop": stop})[0], 0)
                place = self.places(SID)
                self.assertEqual(len(place), 1)
                if place == ["control"]:
                    self.assertTrue(os.path.lexists(os.path.join(paths.session_dir(self.deps, SID), "resumed")))
            with self.subTest(stop=stop, clear=True):
                self.reset_home()
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(), (0, "", ""))
                self.start(files={"stop": stop})
                self.assertTrue(os.path.isfile(self.record("ended", SID)))
                self.assertTrue(window.is_sealed(self.deps, NEW_SID) or os.path.isfile(self.record("started", NEW_SID)) or stop < 5, "封印も started の記録も無い")

    def test_successor_end_moves_the_old_seal(self):
        window.create_seal(self.deps, SID, RUN)
        self.end()
        rc, out, _err = self.start()
        self.assert_carried(out)
        # 後継が /clear で終わる（持ち越す end）: 後継の封印は残り、前のセッション（carried_from）の封印は sealed-ended へ移る
        self.assertEqual(self.end(NEW_SID), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
        self.assertTrue(window.is_sealed(self.deps, NEW_SID))
        # 結ぶ記録が 2 つあるとき、carried_from は control に封印が残るセッション（NEW_SID）を先に選ぶ（時刻がより近い SID の記録より先）
        self.set_epoch(self.record("ended", SID), 0)
        self.set_epoch(self.record("ended", NEW_SID), -5)
        rc, out, _err = self.start(NEW_SID2)
        self.assert_carried(out, sid=NEW_SID2, carried_from=NEW_SID)
        # 次の後継が clear でない形で終わる: 自分の封印と、前のセッションの封印の両方が移る
        self.assertEqual(self.end(NEW_SID2, extra={"reason": "prompt_input_exit"}), (0, "", ""))
        for sid in (NEW_SID, NEW_SID2):
            with self.subTest(sid=sid):
                self.assertFalse(window.is_sealed(self.deps, sid))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, sid)))
        # 移した封印は今の封印と同じ形で、前のセッションを再開すると封印に戻る
        self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)

    def test_release_checks(self):
        # carried_from で移すのは、前の session_id の形が合い・自分と違い・置き場所がリンクでないフォルダ・封印がリンクでない通常のファイルで中の
        # session_id がその名前と同じ・移し先が無いときだけ（移せないときは残す。止める側）
        prev_seal = paths.seal_path(self.deps, SID)
        end_other = clear_input(NEW_SID, "SessionEnd", self.work_a, {"reason": "prompt_input_exit"})

        def prev():
            window.create_seal(self.deps, SID, RUN)

        def foreign_content():
            window.create_seal(self.deps, SID_OTHER, RUN)
            safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
            os.replace(paths.seal_path(self.deps, SID_OTHER), prev_seal)

        def destination():
            prev()
            safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
            safe_io.write_bytes(paths.sealed_ended_path(self.deps, SID), b"x\n", self.roots)

        def seal_dir():
            os.makedirs(prev_seal)

        # (名前, 前のセッションの準備, 自分の封印の carried_from, 自分の封印の session_id, 前の封印が残るか, 標準エラーの文)
        rows = (
            ("moved", prev, SID, None, False, ""),
            ("self", prev, NEW_SID, None, True, ""),
            ("dot", prev, ".hidden", None, True, ""),
            ("slash", prev, "a/b", None, True, ""),
            ("own-seal-copied", prev, SID, SID_OTHER, True, ""),
            ("foreign-content", foreign_content, SID, None, True, "移せませんでした"),
            ("destination", destination, SID, None, True, "移せませんでした"),
            ("seal-dir", seal_dir, SID, None, True, "移せませんでした"),
        )
        for name, make, carried_from, session_id, kept, note in rows:
            with self.subTest(row=name):
                self.reset_home()
                make()
                self.own_seal(NEW_SID, carried_from, session_id)
                rc, out, err = self.run_hook("SessionEnd", end_other)
                self.assertEqual((rc, out), (0, ""))
                self.assertEqual(os.path.lexists(prev_seal), kept)
                if note:
                    self.assertIn(note, err)
                    self.assertEqual(err.count("\n"), 1)
                else:
                    self.assertEqual(err, "")
        # 前のセッションのフォルダがリンク（junction）なら移さない（リンクの先に触れない）
        self.reset_home()
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "seal.json"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"created_at":"2026-11-23T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' % (RUN, SID))
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        self.link_dir(outside, paths.session_dir(self.deps, SID))
        self.own_seal(NEW_SID, SID)
        rc, out, err = self.run_hook("SessionEnd", end_other)
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("置き場所を確かめられない", err)
        self.assertTrue(os.path.isfile(os.path.join(outside, "seal.json")))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))


class ClearUnknown(ClearBase):
    """L-1（LD-132 の補い）: 読めない入力と書けない記録の形でも、持ち越しを黙って外さない（止める側。書けない形は標準エラーの 1 行）"""

    def end_text(self, **fields):
        """session_id の無い SessionEnd の入力（fields の値が None の鍵は入れない）"""
        data = {"transcript_path": transcript("s", project_name(self.work_a)), "cwd": self.work_a, "hook_event_name": "SessionEnd", "reason": "clear"}
        data.update(fields)
        return json.dumps(dict((key, value) for key, value in data.items() if value is not None), ensure_ascii=False, separators=(",", ":"))

    def test_unknown_session_end(self):
        # (2) session_id を決められない SessionEnd は、reason が clear か読めない形で、control に診断区間の印か封印があれば、「分からない」の ended の
        # 記録（名前は +unknown で始まり、session_id は null、run_id は分からない値）を書く
        window.create_seal(self.deps, SID_OTHER, RUN2)
        cwd = json.dumps(self.work_a)
        rows = (
            ("no-sid", self.end_text()),
            ("sid-twice", '{"transcript_path":"t.jsonl","session_id":"%s","cwd":%s,"session_id":"%s","hook_event_name":"SessionEnd","reason":"clear"}' % (
                SID, cwd, SID_OTHER)),
            ("sid-form", self.end_text(session_id="a/b")),
            ("sid-dot", self.end_text(session_id=".hidden")),
            ("reason-missing", self.end_text(reason=None)),
            ("reason-twice", self.end_text().replace('"reason":"clear"', '"reason":"logout","reason":"logout"')),
            ("reason-form", self.end_text(reason="Clear")),
        )
        for name, text in rows:
            with self.subTest(row=name):
                shutil.rmtree(os.path.join(self.home, "clear-handoff"), ignore_errors=True)
                self.assertEqual(self.run_hook("SessionEnd", text), (0, "", ""))
                names = self.handoff_names("ended")
                self.assertEqual(len(names), 1)
                self.assertTrue(names[0].startswith("+unknown.") and names[0].endswith(".json"))
                with open(os.path.join(self.home, "clear-handoff", "ended", names[0]), encoding="utf-8") as handle:
                    record = json.load(handle)
                self.assertEqual((record["session_id"], record["run_id"], record["schema"]), (None, UNKNOWN_RUN, "bb.clear-ended/1"))
        # 次の /clear の新しいセッションを封印し（carried_from は無い）、封印の前の同じ作業フォルダのサブエージェントの呼び出しを止める
        self.assert_clear_denied(self.pre(new_sid(20), self.work_a))
        rc, out, _err = self.start()
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        # reason が clear でない形は書かない
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        self.assertEqual(self.run_hook("SessionEnd", self.end_text(reason="logout")), (0, "", ""))
        self.assertEqual(self.handoff_names("ended"), [])
        # control に診断区間の印も封印も無いときは書かない
        for sid in (SID_OTHER, NEW_SID):
            safe_io.remove_file(paths.seal_path(self.deps, sid), self.roots)
        self.assertEqual(self.run_hook("SessionEnd", self.end_text()), (0, "", ""))
        self.assertEqual(self.handoff_names("ended"), [])

    def test_unwritable_record(self):
        # ended を書けない形（記録の名前がフォルダ）は、標準エラーの 1 行を出して続ける（終了コード 0・標準出力なし）。自分の封印は control に
        # 残り（古い session_id は封印のまま）、フォルダの記録は次の /clear の新しいセッションが一度結んで broken へ移す
        window.create_seal(self.deps, SID, RUN)
        os.makedirs(self.record("ended", SID))
        rc, out, err = self.end()
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(err, "anaguma: /clear の持ち越しの記録を書けません（新しいセッションに封印が掛からないことがあります）\n")
        self.assertTrue(window.is_sealed(self.deps, SID))
        rc, out, _err = self.start()
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        # 置き場所がファイルのときも 1 行（control に封印があるので、次の /clear の新しいセッションは封印する。L-3 の (1)）
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        with open(os.path.join(self.home, "clear-handoff"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("x\n")
        rc, out, err = self.end()
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(err, "anaguma: /clear の持ち越しの記録の置き場所を確かめられません（新しいセッションに封印が掛からないことがあります）\n")
        rc, out, _err = self.start(NEW_SID2)
        self.assert_carried(out, sid=NEW_SID2, run=UNKNOWN_RUN, carried_from=None)

    def test_unwritable_folder_posix(self):
        # 記録のフォルダに書けない（POSIX の権限）ときは 1 行を出し、後から始まる新しいセッションは持ち越されない（限界。window.md の 10 章）
        if WINDOWS:
            self.skipTest("環境: Windows ではフォルダの書き込みの権限を試験で外せない（Linux・macOS の selftest で確かめる）")
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("環境: root は権限を外したフォルダにも書ける")
        window.create_seal(self.deps, SID, RUN)
        folder = os.path.join(self.home, "clear-handoff", "ended")
        os.makedirs(folder)
        os.makedirs(os.path.join(self.home, "clear-handoff", "started"))
        os.chmod(folder, 0o555)
        try:
            rc, out, err = self.end()
            self.assertEqual((rc, out), (0, ""))
            self.assertEqual(err, "anaguma: /clear の持ち越しの記録を書けません（新しいセッションに封印が掛からないことがあります）\n")
            self.assertEqual(self.start(), (0, "", ""))
            self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        finally:
            os.chmod(folder, 0o755)

    def test_unreadable_source_checks_carry(self):
        # (3) source が無い・2 回・形の違う値・未知の値の SessionStart は、clear と同じく持ち越しも確かめる（resume・compact・startup は今のまま）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        rows = (
            ("missing", {"source": None}),
            ("twice", "twice"),
            ("upper", {"source": "Clear"}),
            ("number", {"source": 7}),
            ("empty", {"source": ""}),
            ("unknown", {"source": "brandnew"}),
            ("fork", {"source": "fork"}),
        )
        for index, (name, extra) in enumerate(rows):
            sid = new_sid(30 + index)
            with self.subTest(row=name):
                if extra == "twice":
                    text = clear_input(sid, "SessionStart", self.work_a).replace('"source":"clear"', '"source":"startup","source":"startup"')
                else:
                    text = clear_input(sid, "SessionStart", self.work_a, extra)
                rc, out, err = self.run_hook("SessionStart", text)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out, sid=sid)
        for index, source in enumerate(("resume", "compact", "startup")):
            sid = new_sid(50 + index)
            with self.subTest(source=source):
                rc, out, err = self.start(sid, extra={"source": source})
                self.assertEqual((rc, err), (0, ""))
                # startup は持ち越しを確かめない。残った封印の知らせは、封印を置いてから 8 時間を過ぎたものと、続きのセッションの封印が
                # ない前のセッションのものだけを数えるので、ここで持ち越した 8 件（置いたばかり・続きのある前のセッション）では出ない
                # （数え方は LeftoverNotice）
                self.assertEqual(out, "")
                self.assertFalse(window.is_sealed(self.deps, sid))

    def test_unreadable_source_restores_first(self):
        # (3) 戻す扱いを先にする（封印を失わない順）: 同じ session_id の終わったセッションの封印を戻し（run_id はその封印のもの）、持ち越しの記録と
        # 結べば知らせる。戻せないとき（sealed-ended の記録がフォルダ）も、先に終えずに持ち越して封印する。戻せず結ばなければ、戻せなかった旨を
        # 知らせる
        window.create_seal(self.deps, NEW_SID, RUN2)
        self.end(NEW_SID, extra={"reason": "prompt_input_exit"})
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, NEW_SID)))
        window.create_seal(self.deps, SID, RUN)
        self.end()
        rc, out, err = self.start(extra={"source": None})
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out, run=RUN2, carried_from=None)
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, NEW_SID)))
        # 戻せない
        os.makedirs(paths.sealed_ended_path(self.deps, NEW_SID2))
        rc, out, err = self.start(NEW_SID2, extra={"source": None})
        self.assertEqual(rc, 0)
        self.assertEqual(err, "anaguma: 封印を戻せませんでした\n")
        self.assert_carried(out, sid=NEW_SID2)
        # 戻せず、持ち越しの記録とも結ばない（別の作業フォルダ）
        sid = new_sid(60)
        os.makedirs(paths.sealed_ended_path(self.deps, sid))
        rc, out, err = self.start(sid, self.work_b, extra={"source": None})
        self.assertEqual((rc, err), (0, "anaguma: 封印を戻せませんでした\n"))
        failed = seal_text("failed")
        self.assertEqual(json.loads(out), {"systemMessage": failed})
        self.assertFalse(window.is_sealed(self.deps, sid))


class ClearBrokenRecords(ClearBase):
    """L-3 の (2)（LD-132 の補い）: 通常のファイルでない・リンク・読めない・時刻の無い記録は、一度は結び（封印する側）、結んだ後に
    clear-handoff/broken/ へ名前を変えて移す（一度の異常で、以後のすべての /clear を封印し続けない）"""

    def test_broken_ended_records_bind_once(self):
        window.create_seal(self.deps, SID_OTHER, RUN2)
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        rows = [
            ("dir", os.makedirs),
            ("no-epoch", lambda path: self.write_text(path, '{"cwd_key":"%s","schema":"bb.clear-ended/1"}\n' % NOWHERE)),
            ("null-epoch", lambda path: self.write_text(path, '{"cwd_key":"%s","epoch":null,"schema":"bb.clear-ended/1"}\n' % NOWHERE)),
            ("not-json", lambda path: self.write_text(path, "not json\n")),
            ("empty", lambda path: self.write_text(path, "")),
            ("link", lambda path: self.link_dir(outside, path)),
        ]
        for index, (name, make) in enumerate(rows):
            with self.subTest(row=name):
                path = self.record("ended", "rec-" + name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                make(path)
                sid = new_sid(40 + index)
                rc, out, err = self.start(sid, self.work_b)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out, sid=sid, run=UNKNOWN_RUN, carried_from=None)
                self.assertFalse(os.path.lexists(path))
                moved = self.broken_names("ended.rec-%s.json." % name)
                self.assertEqual(len(moved), 1)
                self.links.append(os.path.join(self.home, "clear-handoff", "broken", moved[0]))
                # 次の /clear の新しいセッションは、移した記録とは結ばない
                again = new_sid(60 + index)
                self.assertEqual(self.start(again, self.work_b), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, again))
        self.assertTrue(os.path.isdir(outside))

    def test_broken_started_records_bind_once(self):
        # 壊れた started の記録（名前がフォルダ）は、持ち越す end が一度結び（その名前のセッションを封印する）、broken へ移す
        window.create_seal(self.deps, SID, RUN)
        target = new_sid(70)
        path = self.record("started", target)
        os.makedirs(path)
        self.assertEqual(self.end(cwd=self.work_b), (0, "", ""))
        self.assert_carried("", sid=target, message=False)
        self.assertFalse(os.path.lexists(path))
        self.assertEqual(len(self.broken_names("started.%s.json." % target)), 1)

    def test_broken_record_that_cannot_move(self):
        # 移せない（broken がファイル）ときは標準エラーの 1 行を出し、記録は残る（次の /clear でもまた結ぶ。止める側）
        window.create_seal(self.deps, SID_OTHER, RUN2)
        path = self.record("ended", "rec-dir")
        os.makedirs(path)
        self.write_text(os.path.join(self.home, "clear-handoff", "broken"), "x\n")
        rc, out, err = self.start(new_sid(80), self.work_b)
        self.assertEqual(rc, 0)
        self.assert_carried(out, sid=new_sid(80), run=UNKNOWN_RUN, carried_from=None)
        self.assertEqual(err, "anaguma: /clear の持ち越しの壊れた記録を脇へ移せません\n")
        self.assertTrue(os.path.isdir(path))


class ClearRecordLifetime(ClearBase):
    """L-4・M-1 の (b)（LD-132 の補い）: started の記録は control に診断区間の印か封印があるときだけ書く。走査で、時間の 2 倍（120 秒）より古い、
    読める通常のファイルの記録を消す（60〜120 秒の記録は結ばずに残す）"""

    def test_started_only_when_control_is_live(self):
        # 終わったセッションの封印（sealed-ended）だけでは書かない
        window.create_seal(self.deps, SID_OTHER, RUN2)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        os.replace(paths.seal_path(self.deps, SID_OTHER), paths.sealed_ended_path(self.deps, SID_OTHER))
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(os.path.lexists(self.record("started", NEW_SID)))
        # 診断区間の印だけでも書く（期限の内の印。SessionStart は始めに期限切れの印を片づけるので、印は今の時刻で作る）
        self.clock.t = float(int(time.time()))
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {"root": "C:/w", "inbox": "C:/w/inbox", "workspace": "C:/w/workspace"}
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        window.create_window(self.deps, SID, RUN, "audit", venv, "C:/p/scripts/entry/bb.sh", work, capability)
        self.assertEqual(self.start(NEW_SID2), (0, "", ""))
        self.assertTrue(os.path.isfile(self.record("started", NEW_SID2)))

    def test_old_records_are_removed(self):
        window.create_seal(self.deps, SID_OTHER, RUN2)
        old_ended = self.write_record("ended", "old.json", delta=-200)
        mid_ended = self.write_record("ended", "mid.json", delta=-90)
        future_ended = self.write_record("ended", "future.json", delta=200)
        old_started = self.write_record("started", new_sid(90) + ".json", delta=-200)
        mid_started = self.write_record("started", new_sid(91) + ".json", delta=-90)
        # start（clear）は ended の下を走査する（時計が戻って先の時刻になった記録も、同じ差で消す）。どの start も、始めの片づけ（seal_tidy）で
        # ended と started の古い記録（時間の 2 倍より古い、読める通常のファイル）を消す
        self.assertEqual(self.start(cwd=self.work_b), (0, "", ""))
        self.assertFalse(os.path.lexists(old_ended))
        self.assertFalse(os.path.lexists(future_ended))
        self.assertTrue(os.path.isfile(mid_ended))
        self.assertFalse(os.path.lexists(old_started))
        self.assertTrue(os.path.isfile(mid_started))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        # 持ち越す end は started の下を走査する（先に始まった新しいセッションは結ぶ）
        old_started = self.write_record("started", new_sid(90) + ".json", delta=-200)
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(cwd=self.work_b), (0, "", ""))
        self.assertFalse(os.path.lexists(old_started))
        self.assertTrue(os.path.isfile(mid_started))
        for sid in (new_sid(90), new_sid(91)):
            self.assertFalse(window.is_sealed(self.deps, sid))
        self.assert_carried("", message=False)


class ClearHandoffGuard(ClearBase):
    """M-1 の (b)（LD-132 の補い）: PreToolUse は、診断区間の印も封印も無いセッションのサブエージェントの呼び出しと、全体が先頭 4 KB に収まらない
    入力を、同じ作業フォルダ（か同じプロジェクト。ClearProjectKey）で時間の内の /clear の持ち越しの記録（clear-handoff/ended）で止める
    （deny.clear_handoff の 2 行）。メインのモデルの呼び出しは止めない"""

    def test_gap_before_the_carried_seal(self):
        # 持ち越す end の後、新しいセッションの封印ができる前（SessionStart の前）の呼び出し
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a, "Grep", {"pattern": "x", "path": "C:/src"}))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a, "SubagentHandback", {"message": "m"}))
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
        self.assertEqual(self.pre(NEW_SID, self.work_b), (0, "", ""))
        # 同じ作業フォルダのほかのセッションのサブエージェントの呼び出しも、時間の内は止まる
        self.assert_clear_denied(self.pre(SID_OTHER, self.work_a))
        # 封印ができた後は封印のモード（封印の 2 行）
        self.start()
        self.assert_seal_denied(self.pre(NEW_SID, self.work_a))
        self.assert_seal_denied(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False))

    def test_reverse_order_gap_remains(self):
        # 残る隙間（window.md の 10 章）: 新しいセッションの SessionStart が先で、SessionEnd が遅れる間は、ended の記録がまだ無いので止めない
        window.create_seal(self.deps, SID, RUN)
        self.start()
        self.assertEqual(self.pre(NEW_SID, self.work_a), (0, "", ""))
        self.end()
        self.assert_seal_denied(self.pre(NEW_SID, self.work_a))

    def test_record_alone_starts_the_guard(self):
        # 制御面に ended の記録だけがあるときも、登録の目印に当たってフックが起きる
        window.create_seal(self.deps, SID, RUN)
        self.end()
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a))
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))

    def test_beyond_4k_and_key_forms(self):
        # 全体が先頭 4 KB に収まらない入力は、agent_id の鍵の有無を確かめられないので止める（メインのモデルでも）。"agent_id" の鍵の形（空白を
        # 挟む・入れ子・値が null）も止める（Node.js の段は保守的）。値の文字列の中の綴りは通す
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a, "ToolSearch", {"query": "q" * 5000}, agent=False))
        self.assertEqual(self.pre(NEW_SID, self.work_a, "ToolSearch", {"query": "q" * 3000}, agent=False), (0, "", ""))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a, "Read", {"file_path": "C:/x/a.txt", "agent_id": "a1"}, agent=False))
        spaced = json.dumps({"session_id": NEW_SID, "cwd": self.work_a, "hook_event_name": "PreToolUse", "tool_name": "Read",
                             "tool_input": {"file_path": "C:/x/a.txt"}}).replace('"hook_event_name"', '"agent_id" : "a1", "hook_event_name"')
        self.assert_clear_denied(self.run_hook("PreToolUse", spaced))
        nulled = json.dumps({"session_id": NEW_SID, "cwd": self.work_a, "agent_id": None, "hook_event_name": "PreToolUse", "tool_name": "Read",
                             "tool_input": {"file_path": "C:/x/a.txt"}})
        self.assert_clear_denied(self.run_hook("PreToolUse", nulled))
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Grep", {"pattern": '"agent_id":"a1"', "path": "C:/src"}, agent=False), (0, "", ""))

    def test_time_window_and_removal(self):
        # 時間の外（60 秒より古い・先の）記録では止めない。時間の 2 倍（120 秒）より古い（先の）、読める通常のファイルの記録は、メインのモデルの
        # 呼び出しでも走査で消す（60〜120 秒の記録と、読めない記録は消さない）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        path = self.record("ended", SID)
        self.set_epoch(path, -65)
        self.assertEqual(self.pre(NEW_SID, self.work_a), (0, "", ""))
        self.assertTrue(os.path.isfile(path))
        self.set_epoch(path, -100)
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))
        self.assertTrue(os.path.isfile(path))
        self.set_epoch(path, -125)
        broken = self.record("ended", "rec-dir")
        os.makedirs(broken)
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))
        self.assertFalse(os.path.lexists(path))
        self.assertTrue(os.path.isdir(broken))
        os.rmdir(broken)
        future = self.write_record("ended", "future.json", key=NOWHERE, delta=65)
        self.assertEqual(self.pre(NEW_SID, self.work_a), (0, "", ""))
        self.assertTrue(os.path.isfile(future))
        self.set_epoch(future, 125)
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))
        self.assertFalse(os.path.lexists(future))

    def test_same_folder_spellings(self):
        # 綴りの違う同じ作業フォルダ（末尾の区切り・区切りの向き・MSYS の /c/・大文字小文字）を、SessionEnd・SessionStart と同じ規則で綴りだけでそろえて同じに
        # 扱う（cd しない）。大文字小文字は Windows と macOS だけ見ない。プロジェクトの鍵は記録と違う名前にして、作業フォルダの鍵だけで見る
        window.create_seal(self.deps, SID, RUN)
        self.end()
        other = NOWHERE_PROJECT
        spellings = [self.work_a + os.sep, safe_io.to_slash(self.work_a)]
        if WINDOWS:
            drive, rest = os.path.splitdrive(safe_io.to_slash(self.work_a))
            spellings.append("/" + drive[0].lower() + rest)
        for cwd in spellings:
            with self.subTest(cwd=cwd):
                self.assert_clear_denied(self.pre(NEW_SID, cwd, project=other))
        upper = self.pre(NEW_SID, self.work_a.upper(), project=other)
        if CASE_FOLD:
            self.assert_clear_denied(upper)
        else:
            self.assertEqual(upper, (0, "", ""))
        # リンク（Windows は junction）を通した綴りは解かない（別の作業フォルダの綴り）。同じプロジェクトの鍵なら結ぶ
        link = os.path.join(self.tmp, "proj-link")
        self.link_dir(self.work_a, link)
        self.assertEqual(self.pre(NEW_SID, link, project=other), (0, "", ""))
        self.assert_clear_denied(self.pre(NEW_SID, link, project=project_name(self.work_a)))
        # 無いフォルダの綴りも、文字列のまま同じ規則でそろえる（区切り・/c/・末尾の区切り）
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd="C:\\x15-nowhere\\Proj")
        self.assert_clear_denied(self.pre(NEW_SID, "/C/x15-nowhere/Proj/"))
        lower = self.pre(NEW_SID, "/c/x15-nowhere/proj/")
        if CASE_FOLD:
            self.assert_clear_denied(lower)
        else:
            self.assertEqual(lower, (0, "", ""))
        self.assertEqual(self.pre(NEW_SID, "C:/x15-nowhere/Other"), (0, "", ""))

    def test_broken_and_linked_records(self):
        # 壊れた記録（フォルダ・時刻の無い・読めない・リンク）は、どの作業フォルダのサブエージェントの呼び出しも止め、PreToolUse は消さない
        # （broken へ移すのは SessionStart と release）。置き場所（clear-handoff）がリンクのときも、記録を結び、消さない
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        rows = [
            ("dir", os.makedirs),
            ("no-epoch", lambda path: self.write_text(path, '{"cwd_key":"%s"}\n' % NOWHERE)),
            ("not-json", lambda path: self.write_text(path, "not json\n")),
            ("link", lambda path: self.link_dir(outside, path)),
        ]
        for name, make in rows:
            with self.subTest(row=name):
                shutil.rmtree(os.path.join(self.home, "clear-handoff"), ignore_errors=True)
                path = self.record("ended", "rec-" + name)
                os.makedirs(os.path.dirname(path))
                make(path)
                self.assert_clear_denied(self.pre(NEW_SID, self.work_b))
                self.assertEqual(self.pre(NEW_SID, self.work_b, agent=False), (0, "", ""))
                self.assertTrue(os.path.lexists(path))
                if name == "link":
                    if WINDOWS:
                        os.rmdir(path)
                    else:
                        os.remove(path)
        # 置き場所がリンク: 先の記録は時刻が合っていても結び、古くても消さない
        shutil.rmtree(os.path.join(self.home, "clear-handoff"), ignore_errors=True)
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "ended"))
        with open(os.path.join(elsewhere, "ended", "rec.json"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"cwd_key":"%s","epoch":%d,"schema":"bb.clear-ended/1","session_id":null}\n' % (NOWHERE, int(time.time()) - 500))
        self.link_dir(elsewhere, os.path.join(self.home, "clear-handoff"))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_b))
        self.assertEqual(self.pre(NEW_SID, self.work_b, agent=False), (0, "", ""))
        self.assertTrue(os.path.isfile(os.path.join(elsewhere, "ended", "rec.json")))

    def test_unknown_cwd_binds_everywhere(self):
        # 入力の cwd を決められない（相対・鍵が無い・2 回）ときと、記録の cwd_key が無いときは、どの作業フォルダとも結ぶ（プロジェクトの鍵は
        # 記録と違う形にして、作業フォルダの鍵だけで結ぶことを見る）
        self.write_record("ended", "rec.json", key=NOWHERE)
        self.assertEqual(self.pre(NEW_SID, self.work_a), (0, "", ""))
        self.assert_clear_denied(self.pre(NEW_SID, "x"))
        base = {"session_id": NEW_SID, "transcript_path": transcript(NEW_SID, project_name(self.work_a)), "permission_mode": "default", "agent_id": "a1",
                "hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "C:/x/a.txt"}}
        self.assert_clear_denied(self.run_hook("PreToolUse", json.dumps(base)))
        twice = json.dumps(dict(base, cwd=self.work_a)).replace('"cwd":', '"cwd": "x", "cwd":', 1)
        self.assert_clear_denied(self.run_hook("PreToolUse", twice))
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        os.makedirs(os.path.join(self.home, "clear-handoff", "ended"))
        with open(self.record("ended", "rec"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"epoch":%d,"schema":"bb.clear-ended/1","session_id":null}\n' % int(time.time()))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a))


class ClearProjectKey(ClearBase):
    """LD-132 の補い 4（I-a）: cd の後の /clear は、SessionEnd の cwd が移った先で、SessionStart の cwd が元のフォルダになる（vchecks/J の 3 章）
    ので、作業フォルダの鍵では結べない。会話の記録のフォルダ（入力の transcript_path の最後の projects の次の名前。プロジェクトの鍵）は前と
    新しいセッションで同じなので、作業フォルダの鍵かプロジェクトの鍵のどちらかが同じなら結ぶ（片方の鍵を決められないときも結ぶ。止める側）。
    SessionStart と SessionEnd、PreToolUse の判定で同じ規則"""

    def setUp(self):
        ClearBase.setUp(self)
        # 観測の形: 元のフォルダ（work_a）で起動し、その下の sub へ cd してから /clear する。会話の記録は元のフォルダのプロジェクトの下
        self.sub = os.path.join(self.work_a, "sub")
        os.makedirs(self.sub)
        self.project = project_name(self.work_a)
        self.other = project_name(self.work_b)

    def read_record(self, kind, name):
        with open(self.record(kind, name), encoding="utf-8") as handle:
            return json.load(handle)

    def test_cd_then_clear(self):
        # 観測の順（SessionEnd が先）: SessionEnd の cwd は sub、SessionStart の cwd は元のフォルダ。プロジェクトの鍵で結んで持ち越す
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(cwd=self.sub, project=self.project), (0, "", ""))
        self.assertEqual(self.read_record("ended", SID)["project_key"], self.project)
        rc, out, err = self.start(cwd=self.work_a, project=self.project)
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        # 新しい session_id のサブエージェントの呼び出し（cwd は sub のまま）は封印のモードで止まる
        self.assert_seal_denied(self.pre(NEW_SID, self.sub, project=self.project, subagent=True))

    def test_cd_then_clear_start_first(self):
        # 逆の順（SessionStart が先）: started の記録にもプロジェクトの鍵が入り、後から来た SessionEnd がその鍵で結ぶ
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.start(cwd=self.work_a, project=self.project), (0, "", ""))
        self.assertEqual(self.read_record("started", NEW_SID)["project_key"], self.project)
        self.assertEqual(self.end(cwd=self.sub, project=self.project), (0, "", ""))
        self.assert_carried("", message=False)
        self.assertFalse(os.path.lexists(self.record("started", NEW_SID)))

    def test_gap_with_other_cwd_same_project(self):
        # PreToolUse（M-1 の (b)）: 持ち越しの封印ができる前の、cwd の違う同じプロジェクトのサブエージェントの呼び出しを止める（会話の記録の形と
        # サブエージェントの記録の形のどちらの transcript_path でも）。別のプロジェクトで別の作業フォルダの呼び出しと、メインのモデルの呼び出しは
        # 止めない
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd=self.sub, project=self.project)
        self.assert_clear_denied(self.pre(NEW_SID, self.work_b, project=self.project))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_b, project=self.project, subagent=True))
        self.assertEqual(self.pre(NEW_SID, self.work_b, project=self.other, subagent=True), (0, "", ""))
        self.assertEqual(self.pre(NEW_SID, self.work_b, project=self.project, agent=False), (0, "", ""))
        # 大文字小文字は Windows と macOS だけ見ない（作業フォルダの鍵と同じ）
        upper = self.pre(NEW_SID, self.work_b, project=self.project.upper())
        if CASE_FOLD:
            self.assert_clear_denied(upper)
        else:
            self.assertEqual(upper, (0, "", ""))

    def test_other_folder_and_project_do_not_bind(self):
        # 作業フォルダもプロジェクトも違えば結ばない（どちらの向きも）
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd=self.sub, project=self.project)
        self.assertEqual(self.start(cwd=self.work_b, project=self.other), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        sid = "5b82308b-4773-4dea-9424-e47e5e450d55"
        self.assertEqual(self.start(NEW_SID2, cwd=self.work_b, project=self.other), (0, "", ""))
        window.create_seal(self.deps, sid, RUN)
        self.assertEqual(self.end(sid, cwd=self.sub, project=self.project), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))
        self.assertTrue(os.path.isfile(self.record("started", NEW_SID2)))

    def test_missing_transcript_binds(self):
        # transcript_path の無い入力（プロジェクトを決められない）は、作業フォルダが違っても結ぶ（止める側）
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd=self.sub, project=self.project)
        self.assert_clear_denied(self.pre(NEW_SID2, self.work_b, transcript_path=None))
        self.assert_clear_denied(self.pre(NEW_SID2, self.work_b, transcript_path="t.jsonl"))
        rc, out, err = self.start(cwd=self.work_b, extra={"transcript_path": None})
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        # transcript_path の無い SessionEnd の記録（プロジェクトの鍵は ?）は、別の作業フォルダで別のプロジェクトの新しいセッションも封印する
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        sid = "5b82308b-4773-4dea-9424-e47e5e450d66"
        window.create_seal(self.deps, sid, RUN2)
        self.assertEqual(self.end(sid, cwd=self.sub, extra={"transcript_path": None}), (0, "", ""))
        self.assertEqual(self.read_record("ended", sid)["project_key"], "?")
        rc, out, err = self.start(NEW_SID2, cwd=self.work_b, project=self.other)
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out, sid=NEW_SID2, run=RUN2, carried_from=sid)

    def test_old_form_records_bind(self):
        # プロジェクトの欄の無い古い形の記録は ? として扱い、作業フォルダが違っても結ぶ（SessionStart・SessionEnd と PreToolUse）
        window.create_seal(self.deps, SID_OTHER, RUN2)
        self.write_record("ended", "old-form.json", project=None)
        self.assert_clear_denied(self.pre(NEW_SID2, self.work_b, project=self.other))
        rc, out, _err = self.start(cwd=self.work_b, project=self.other)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        # 対照: 欄のある同じ形の記録（別のプロジェクト）は結ばない
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        self.write_record("ended", "new-form.json")
        self.assertEqual(self.pre(NEW_SID2, self.work_b, project=self.other), (0, "", ""))
        self.assertEqual(self.start(NEW_SID2, cwd=self.work_b, project=self.other), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))
        # 古い形の started の記録も、後から来る持ち越す SessionEnd が結ぶ
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        target = new_sid(102)
        self.write_record("started", target + ".json", project=None)
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(cwd=self.sub, project=self.project), (0, "", ""))
        self.assert_carried("", sid=target, message=False)

    def test_previous_spelling_of_the_folder_key_binds(self):
        # 作業フォルダの鍵は、前の版では実体パスに解いた綴り、今の版では綴りだけ（リンクを解かない）。リンク（Windows は junction）を通した
        # 作業フォルダでは、前の版の記録の鍵と今の版の入力の鍵が食い違うが、/clear の前と後のセッションは同じプロジェクトの鍵で結ぶ（SessionStart・
        # SessionEnd と PreToolUse）。プロジェクトの鍵を決められない記録と入力は ? として結ぶ（止める側。test_old_form_records_bind・
        # test_missing_transcript_binds）
        link = os.path.join(self.tmp, "proj-link")
        self.link_dir(self.work_a, link)
        real = safe_io.to_slash(os.path.realpath(link))
        self.assertNotEqual(real.lower(), safe_io.to_slash(link).lower())
        window.create_seal(self.deps, SID_OTHER, RUN2)
        self.write_record("ended", "previous.json", key=real, project=self.project)
        self.assert_clear_denied(self.pre(NEW_SID2, link, project=self.project))
        rc, out, _err = self.start(cwd=link, project=self.project)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN, carried_from=None)
        # 逆の向き: 前の版が書いた started の記録（実体パスの綴りの鍵）も、今の版の持ち越す SessionEnd が同じプロジェクトの鍵で結ぶ
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        target = new_sid(104)
        self.write_record("started", target + ".json", key=real, project=self.project)
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(cwd=link, project=self.project), (0, "", ""))
        self.assert_carried("", sid=target, message=False)

    def test_windows_spelling(self):
        # Windows の \ の綴り（JSON では \\）の transcript_path と、/ の綴りは、同じプロジェクトの鍵になる（OS によらず綴りだけでそろえる）
        window.create_seal(self.deps, SID, RUN)
        back = transcript(SID, self.project, root="C:\\Users\\u\\.claude\\projects")
        self.assertEqual(self.end(cwd=self.sub, extra={"transcript_path": back}), (0, "", ""))
        self.assertEqual(self.read_record("ended", SID)["project_key"], self.project)
        self.assert_clear_denied(self.pre(NEW_SID, self.work_b, transcript_path=transcript(NEW_SID, self.project, agent="a1", root="C:/Users/u/.claude/projects")))
        rc, out, err = self.start(cwd=self.work_a, extra={"transcript_path": transcript(NEW_SID, self.project, root="/c/Users/u/.claude/projects")})
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)


class ClearResumed(ClearBase):
    """N-1（LD-132 の補い 2）: carried_from の片付けは、再開して動いている前のセッションの封印を移さない。SessionStart（source によらない）は、
    control か sealed-ended に自分の封印があれば、戻す扱いより先に再開した印 control/{sid}/resumed を置き、そのセッション自身の SessionEnd が
    外す（/clear で持ち越す end は封印を残して印だけを外し、後継の終わりで片付けられるようにする）。印を置けなかったときは、自分の封印が
    control にあれば、SessionStart の出力（systemMessage）の 1 行で知らせる（test_unmarkable_start_tells_the_user）"""

    def resumed(self, sid):
        return os.path.join(paths.session_dir(self.deps, sid), "resumed")

    def resume(self, sid, source="resume"):
        return self.run_hook("SessionStart", session_input(sid, "SessionStart", {"source": source}))

    def finish(self, sid):
        """clear でない終わり方の SessionEnd"""
        return self.end(sid, extra={"reason": "prompt_input_exit"})

    def test_resumed_old_session_keeps_its_seal(self):
        # A を再開 → 後継 C が終わる → A の封印が残る（再開した A は封印のまま動く）。C の封印は今のとおり移る
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.assertEqual(self.resume(SID), (0, "", ""))
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        self.assertEqual(self.finish(NEW_SID), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, NEW_SID)))
        self.assert_seal_denied(self.pre(SID, self.work_a, "Bash", {"command": "ls"}, agent=False))

    def test_old_session_ends_first(self):
        # A が先に終わる（clear でない）→ A の封印は A の終わりで移り、印も外れる。C の終わりは何もしない
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.resume(SID)
        self.assertEqual(self.finish(SID), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
        self.assertFalse(os.path.lexists(self.resumed(SID)))
        self.assertEqual(self.finish(NEW_SID), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))

    def test_resumed_session_ends_with_clear(self):
        # 再開した A が /clear で終わる → A の封印は control に残って印だけが外れ、後継 D の終わりで片付く
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.resume(SID)
        self.assertEqual(self.end(SID), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(self.resumed(SID)))
        rc, out, _err = self.start(NEW_SID2)
        self.assert_carried(out, sid=NEW_SID2, carried_from=SID)
        self.assertEqual(self.finish(NEW_SID2), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))

    def test_two_successors_with_resume_between(self):
        # L-2 の 2 つの後継（どちらも carried_from A）の間に A を再開したとき: 1 つ目の後継の終わりで移った封印は、再開で印を置いてから戻り、
        # 2 つ目の後継の終わりでは移らない
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.start(NEW_SID2)
        self.assert_carried("", sid=NEW_SID2, message=False)
        self.assertEqual(self.finish(NEW_SID), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(self.resume(SID), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        self.assertEqual(self.finish(NEW_SID2), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_marker_sources(self):
        # 印を置くのは、source によらず（startup と clear も）、control か sealed-ended に自分の封印があるときだけ（control に封印があるだけの
        # startup と clear も置く。/clear の前のセッションが startup か clear と報告される再開で開いても、後継の end がその封印を移さない。
        # SameSessionStart）。封印の無いセッションには置かず、control の下にフォルダも作らない
        missing = json.dumps({"session_id": SID, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": "SessionStart"}, separators=(",", ":"))
        twice = session_input(SID, "SessionStart", {"source": "resume"}).replace('"source":"resume"', '"source":"resume","source":"startup"')
        rows = (
            ("resume", session_input(SID, "SessionStart", {"source": "resume"}), True),
            ("compact", session_input(SID, "SessionStart", {"source": "compact"}), True),
            ("unknown", session_input(SID, "SessionStart", {"source": "brandnew"}), True),
            ("missing", missing, True),
            ("twice", twice, True),
            ("startup", session_input(SID, "SessionStart", {"source": "startup"}), True),
            ("clear", session_input(SID, "SessionStart", {"source": "clear"}), True),
        )
        for name, text, marked in rows:
            with self.subTest(row=name):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.run_hook("SessionStart", text)[:2], (0, ""))
                self.assertEqual(os.path.isfile(self.resumed(SID)), marked)
                self.assertTrue(window.is_sealed(self.deps, SID))
        # 終わったセッションの封印（sealed-ended）だけのときも、印を置いてから戻す
        shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
        window.create_seal(self.deps, SID, RUN)
        self.finish(SID)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(self.resume(SID), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        # 封印の無いセッションの再開は何もしない（ほかのセッションの封印で段は起動される）
        self.assertEqual(self.resume(SID_OTHER), (0, "", ""))
        self.assertFalse(os.path.lexists(paths.session_dir(self.deps, SID_OTHER)))

    def test_marker_forms_block_the_release(self):
        # 印がフォルダ・空のファイル・リンク（Windows は junction）でも、後継の終わりは前のセッションの封印を移さない。自分の終わりはリンクと
        # ファイルの印を外し、フォルダの印は外せずに 1 行を出す（印が残る間、封印は後継の片付けから外れる〔止める側〕）
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)

        def empty(path):
            with open(path, "w", encoding="utf-8", newline="\n"):
                pass

        rows = (("dir", os.makedirs), ("empty", empty), ("link", lambda path: self.link_dir(outside, path)))
        for name, make in rows:
            with self.subTest(row=name):
                shutil.rmtree(os.path.join(self.home, "clear-handoff"), ignore_errors=True)
                for sid in (SID, NEW_SID):
                    path = self.resumed(sid)
                    if os.path.lexists(path):
                        if os.path.isdir(path):
                            os.rmdir(path)
                        else:
                            os.remove(path)
                    if os.path.lexists(paths.sealed_ended_path(self.deps, sid)):
                        os.remove(paths.sealed_ended_path(self.deps, sid))
                window.create_seal(self.deps, SID, RUN)
                self.end()
                self.start()
                make(self.resumed(SID))
                self.assertEqual(self.finish(NEW_SID), (0, "", ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                rc, out, err = self.finish(SID)
                self.assertEqual((rc, out), (0, ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                if name == "dir":
                    self.assertEqual(err, "anaguma: 再開したセッションの印を外せませんでした\n")
                    self.assertTrue(os.path.isdir(self.resumed(SID)))
                else:
                    self.assertEqual(err, "")
                    self.assertFalse(os.path.lexists(self.resumed(SID)))
        self.assertTrue(os.path.isdir(outside))

    def test_release_rechecks_after_moving(self):
        # 後継の片付けが印を見てから封印を移すまでの間に、前のセッションの SessionStart が印を置いたとき（2 つの端末での同時の再開）: 移した直後に
        # もう一度印を見て、封印を control に戻す（封印を移す書き込みの直前に、ほかのプロセスが印を置いた形にして確かめる）
        def prepare():
            shutil.rmtree(self.home, ignore_errors=True)
            safe_io.ensure_dir(self.home, self.roots)
            window.create_seal(self.deps, SID, RUN)
            self.end()
            self.start()

        prepare()
        _result, rows = self.logged(lambda files: self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, files=files), WRITES)
        at = [path for _name, _done, path in rows].index("sealed-ended/%s.json" % SID) + 1
        for when, kept in (("before", True), ("after", True), (None, False)):
            with self.subTest(when=when):
                prepare()
                meddle = [{"at": at, "when": when, "path": self.resumed(SID), "text": "x\n"}] if when else []
                self.assertEqual(self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, files={"meddle": meddle}), (0, "", ""))
                self.assertEqual(os.path.isfile(self.resumed(SID)), kept)
                self.assertEqual(window.is_sealed(self.deps, SID), kept)
                self.assertEqual(os.path.lexists(paths.sealed_ended_path(self.deps, SID)), not kept)

    def test_marked_seal_is_not_touched(self):
        # 印があるときは、後継の片付けは封印を動かさない（移してから戻す形にしない。動いているセッションが一瞬でも封印の外にならない）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.resume(SID)
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        result, rows = self.logged(lambda files: self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, files=files), WRITES)
        self.assertEqual(result, (0, "", ""))
        self.assertEqual([row for row in rows if SID in row[2]], [])
        self.assertIn(("renameSync", True, "sealed-ended/%s.json" % NEW_SID), rows)
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_start_marks_before_restoring(self):
        # 印は戻す扱いより先に置く（後継の片付けと同時の再開でも、どちらの順でも封印が control に残る）。source によらず同じ 1 つの順
        # （印 → 戻す → 持ち越し）で、要の動きは片づけより前
        for source in ("startup", "resume", "compact", "clear", "brandnew"):
            with self.subTest(source=source):
                shutil.rmtree(self.home, ignore_errors=True)
                safe_io.ensure_dir(self.home, self.roots)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.finish(SID), (0, "", ""))
                # 片づける記録（ほかのセッションの、期限切れの診断区間の印）
                now = int(time.time())
                stale = "control/%s/window.json" % SID_OTHER
                safe_io.ensure_dir(paths.session_dir(self.deps, SID_OTHER), self.roots)
                self.write_text(paths.window_path(self.deps, SID_OTHER), '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1"}\n' % (now - 7200, now - 3600))
                _result, rows = self.logged(lambda files: self.start(SID, extra={"source": source}, files=files), ("renameSync", "unlinkSync"))
                order = [path for _name, done, path in rows if done]
                marked, restored = order.index("control/%s/resumed" % SID), order.index("control/%s/seal.json" % SID)
                tidied = [index for index, path in enumerate(order) if path.startswith(stale.replace("window.json", ".window.json.tidy."))]
                self.assertLess(marked, restored)
                self.assertLess(restored, min(tidied))
                self.assertFalse(os.path.lexists(os.path.join(self.home, *stale.split("/"))))
        # 持ち越して封印を作ったときも（clear のほかは）、作った後に印を置く
        shutil.rmtree(self.home, ignore_errors=True)
        safe_io.ensure_dir(self.home, self.roots)
        window.create_seal(self.deps, SID, RUN)
        self.end()
        _result, rows = self.logged(lambda files: self.start(NEW_SID, extra={"source": "brandnew"}, files=files), ("renameSync",))
        order = [path for _name, done, path in rows if done]
        self.assertLess(order.index("control/%s/seal.json" % NEW_SID), order.index("control/%s/resumed" % NEW_SID))

    @staticmethod
    def message_line(text):
        return json.dumps({"systemMessage": text}, ensure_ascii=False, separators=(",", ":")) + "\n"

    def start_unmarkable(self, sid, source):
        """印を置けない形の SessionStart（印を書く一時の名前への書き込みを失敗させる）"""
        result = self.run_hook("SessionStart", session_input(sid, "SessionStart", {"source": source}), files={"fail": "/resumed.tmp."})
        folder = paths.session_dir(self.deps, sid)
        self.assertEqual([name for name in (os.listdir(folder) if os.path.isdir(folder) else []) if name.startswith("resumed")], [])
        return result

    def test_unmarkable_start_tells_the_user(self):
        # 自分の封印があるのに再開した印を置けなかったときは、標準エラーの 1 行に
        # 加えて、自分の封印が control にある（戻した後を含む）とき、SessionStart の出力（systemMessage）の 1 行で利用者に知らせる（印が無いと、
        # /clear の後のセッションの終わりに、このセッションの封印が移り得るため）。source によらず、終了コードは 0。印を置けるふだんの形では
        # 出さない。startup では、ほかのセッションの残った封印の知らせと重ねず、戻せなかったときは戻せなかった旨の 1 行だけを出す
        unmarked = seal_text("unmarked")
        failed = seal_text("failed")
        self.assertNotEqual(unmarked, failed)
        self.assertIn("新しいセッション", unmarked)
        for word in ('"', "\\", "seal.json", "sealed-ended", "resumed", "削除", "消して", "bash", "release", "rm ", "mv "):
            self.assertNotIn(word, unmarked)
        self.assertFalse(any(ord(ch) < 0x20 for ch in unmarked))

        def clean():
            for folder in (paths.control_dir(self.deps), paths.sealed_ended_dir(self.deps), os.path.join(self.home, "clear-handoff")):
                shutil.rmtree(folder, ignore_errors=True)

        def assert_unmarked(result):
            # 標準出力は知らせの 1 行だけ、標準エラーは印を置けなかった旨の 1 行だけ。印は無い
            rc, out, err = result
            self.assertEqual((rc, out), (0, self.message_line(unmarked)), err[:300])
            self.assertEqual(err.count("\n"), 1, err[:300])
            self.assertIn("再開したセッションの印を置けません", err)
            self.assertFalse(os.path.lexists(self.resumed(SID)))

        # /clear の前のセッション A（封印は control に残る。後継の B が carried_from=A の封印を持つ）を開き直す
        for source in ("resume", "compact", "startup", "clear", "brandnew"):
            with self.subTest(source=source):
                clean()
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(), (0, "", ""))
                self.assert_carried(self.start()[1])
                assert_unmarked(self.start_unmarkable(SID, source))
                self.assertTrue(window.is_sealed(self.deps, SID))
                # ふだんの形（印を置ける）では出さず、印を置く
                self.assertEqual(self.resume(SID, source), (0, "", ""))
                self.assertTrue(os.path.isfile(self.resumed(SID)))
        # 終わったセッションの封印（sealed-ended）だけのときも、戻した後に知らせる
        with self.subTest(case="restored"):
            clean()
            window.create_seal(self.deps, SID, RUN)
            self.assertEqual(self.finish(SID), (0, "", ""))
            assert_unmarked(self.start_unmarkable(SID, "resume"))
            self.assertTrue(window.is_sealed(self.deps, SID))
            self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
        # startup: ほかのセッションの残った封印（知らせが数える形）があっても、印を置けなかった旨の 1 行だけ。ふだんの形は知らせの 1 行だけ
        with self.subTest(case="startup-leftover"):
            clean()
            window.create_seal(self.deps, SID_OTHER, RUN2)
            when = time.time() - 9 * 3600
            os.utime(paths.seal_path(self.deps, SID_OTHER), (when, when))
            window.create_seal(self.deps, SID, RUN)
            self.assertEqual(self.end(), (0, "", ""))
            self.start()
            assert_unmarked(self.start_unmarkable(SID, "startup"))
            self.assertEqual([name for name in os.listdir(self.home) if name.startswith(".seal-ref.")], [])
            rc, out, err = self.resume(SID, "startup")
            self.assertEqual((rc, err, out.count("\n")), (0, "", 1))
            self.assertTrue(json.loads(out)["systemMessage"].startswith(names.DISPLAY_PREFIX + "ほかのセッションの封印が 1 件残っています"))
        # 持ち越しと重なったとき（別の診断のセッションも /clear で終わった直後に、作業フォルダを決められない入力で A を開き直す）も、印を置けなかった
        # 旨の 1 行だけ（clear のほかは、持ち越しの後にもう一度印を試す）。ふだんの形は持ち越した旨の 1 行
        for source in ("clear", "brandnew"):
            with self.subTest(case="carried", source=source):
                clean()
                window.create_seal(self.deps, SID, RUN)
                window.create_seal(self.deps, SID_OTHER, RUN2)
                self.assertEqual(self.end(), (0, "", ""))
                self.assertEqual(self.end(SID_OTHER), (0, "", ""))
                rc, out, err = self.start_unmarkable(SID, source)
                self.assertEqual((rc, out), (0, self.message_line(unmarked)), err[:300])
                self.assertIn("再開したセッションの印を置けません", err)
                self.assertFalse(os.path.lexists(self.resumed(SID)))
                self.assertEqual(self.resume(SID, source), (0, self.message_line(self.carried_message()), ""))
                self.assertTrue(os.path.isfile(self.resumed(SID)))
        # 戻せなかったうえに印も置けなかったときは、戻せなかった旨の 1 行だけ（sealed-ended/{sid}.json がフォルダで、移せない）
        with self.subTest(case="not-restored"):
            clean()
            safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
            os.makedirs(paths.sealed_ended_path(self.deps, SID))
            rc, out, err = self.start_unmarkable(SID, "resume")
            self.assertEqual((rc, out), (0, self.message_line(failed)))
            self.assertIn("再開したセッションの印を置けません", err)
            self.assertIn("封印を戻せませんでした", err)
        # 自分の封印がどこにも無いセッションは、印を置こうとせず、何も出さない
        with self.subTest(case="no-own-seal"):
            clean()
            window.create_seal(self.deps, SID_OTHER, RUN2)
            self.assertEqual(self.start_unmarkable(SID, "resume"), (0, "", ""))


class ClearSafePath(ClearBase):
    """N-2（LD-132 の補い 2）と LD-133 の (A)（x20 の M1）: フックは、PATH の中身（作業ディレクトリ〔対象のリポジトリのこともある〕とその下の bin・空と
    相対の項目など）に置かれた命令を動かさない。共有のランチャーは、空と相対の項目と、作業ディレクトリ・CLAUDE_PROJECT_DIR の下の項目を除いてから
    node を探す。Node.js の処理が起こす外の命令は、記録した python（絶対パス）と、Windows の PATH の印の cygpath だけで、python の段の子に渡す PATH
    からは、診断の対象の下の項目も除く。seal.sh release の外部の命令は、すべて command -p（標準の PATH）で引く"""

    COMMANDS = ("date", "rm", "mkdir", "mv", "sha256sum", "shasum", "cygpath", "cat", "bash", "python", "python3", "git")

    def setUp(self):
        ClearBase.setUp(self)
        self.evil = os.path.join(self.tmp, "evil")
        os.makedirs(self.evil)
        self.ran = os.path.join(self.tmp, "evil-ran.txt")
        for name in self.COMMANDS + ("node", "node.exe"):
            self.fake(self.evil, name)

    def fake(self, folder, name):
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 0\n' % (name, safe_io.to_slash(self.ran)))
        os.chmod(path, 0o755)

    def ran_names(self):
        if not os.path.exists(self.ran):
            return []
        with open(self.ran, encoding="utf-8") as handle:
            return handle.read().split()

    def test_hooks_do_not_run_commands_from_the_working_directory(self):
        # 作業ディレクトリに偽の命令（node を含む）を置き、PATH の先頭に空の項目・. を足しても、フックはそれらを動かさない（持ち越し・片付けは動く）
        real_path = envpolicy.get("PATH") or ""
        for name, item in (("empty-item", ""), ("dot-item", ".")):
            with self.subTest(row=name):
                options = {"workdir": self.evil, "launcher": True, "env_extra": {"PATH": item + os.pathsep + real_path}}
                shutil.rmtree(self.home, ignore_errors=True)
                safe_io.ensure_dir(self.home, self.roots)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(**options), (0, "", ""))
                old = self.write_record("ended", "old.json", delta=-500)
                self.assert_clear_denied(self.pre(NEW_SID, self.work_a, **options))
                self.assertFalse(os.path.lexists(old))
                rc, out, err = self.start(**options)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out)
                self.assertEqual(self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, **options), (0, "", ""))
                self.assertEqual(self.ran_names(), [])

    def test_empty_path_does_not_search_the_working_directory(self):
        # PATH が空でも、作業ディレクトリと基点（ホーム側の制御面）を探さない。node が見つからないので、PreToolUse は止め、SessionStart は動いて
        # いないことを利用者に知らせ、SessionEnd は何もせずに終わる（封印は残る）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        for name in self.COMMANDS + ("node", "node.exe"):
            self.fake(self.home, name)
        for workdir in (self.evil, self.home):
            with self.subTest(workdir=os.path.basename(workdir)):
                options = {"workdir": workdir, "launcher": True, "env_extra": {"PATH": ""}}
                for agent in (True, False):
                    rc, out, err = self.pre(NEW_SID, self.work_a, agent=agent, **options)
                    self.assertEqual((rc, out), (2, ""))
                    self.assertIn("NODE_MISSING", err)
                rc, out, err = self.start(NEW_SID2, **options)
                self.assertEqual(rc, 0, err)
                self.assertTrue(json.loads(out)["systemMessage"].startswith("[session-start] フックが動いていません（NODE_MISSING）。"), out)
                self.assertEqual(self.end(extra={"reason": "other"}, **options)[:2], (0, ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                self.assertEqual(self.ran_names(), [])

    def sourced(self, script):
        """seal.sh を読み込んで script を回す（作業ディレクトリは偽の命令のフォルダ、PATH の先頭に空の項目）。(標準出力, 標準エラー)"""
        head = 'source "$SEAL_SH_PATH" --source-only || exit 3\ncd -- "$EVIL" || exit 5\nPATH=":$PATH"\n'
        env = hook_testlib.hook_env(self.home_dir, SEAL_SH_PATH=safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                                    EVIL=safe_io.to_slash(self.evil), BASE=safe_io.to_slash(self.home), LC_ALL="C")
        done = subprocess.run([BASH, "-c", head + script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=120)
        return done.stdout, done.stderr

    def test_time_falls_back_to_date_on_the_cleaned_path(self):
        # seal.sh release: EPOCHSECONDS が使えない形（bash 5 より前の版を、変数を外して再現する）は date を起動するが、標準の PATH の date なので、作業
        # ディレクトリ（PATH の空の項目）と PATH の先頭の偽の date は動かない（seal_now。PATH を整えなくても同じ）
        out, err = self.sourced('PATH="$EVIL:$PATH"\nunset EPOCHSECONDS\nSEAL_BASE=$BASE\nseal_now\necho "$SEAL_NOW"\n')
        self.assertTrue(out.strip().isdigit(), (out, err[:300]))
        self.assertLess(abs(int(out) - int(time.time())), 30)
        self.assertEqual(self.ran_names(), [])

    def test_builtin_time_first(self):
        # seal.sh release: bash 5 以降は、PATH の先の date（ここでは先頭に置いた偽の date）を起動せず、組み込みの EPOCHSECONDS を使う
        out, err = self.sourced('PATH="$EVIL:$PATH"\nseal_now\necho "$SEAL_NOW ${BASH_VERSINFO[0]}"\n')
        now, major = out.split()
        if int(major) < 5:
            self.skipTest("環境: bash 5 より前の版（EPOCHSECONDS が無い）")
        self.assertLess(abs(int(now) - int(time.time())), 30, (out, err[:300]))
        self.assertEqual(self.ran_names(), [])

    def place_with_fakes(self, name, node=True):
        """tmp の下の name の場所と、その下の bin に偽の命令を置く。(場所, bin)"""
        place = os.path.join(self.tmp, name)
        folder = os.path.join(place, "bin")
        os.makedirs(folder)
        for command in self.COMMANDS + (("node", "node.exe") if node else ()):
            self.fake(folder, command)
        return place, folder

    def test_hooks_do_not_run_commands_under_the_working_places(self):
        # LD-133 の (A)（x20 の M1）: PATH の先頭に、作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd のどれかの下の bin（絶対の綴り）を置いても、
        # フックはそこの偽の命令を動かさない（持ち越し・記録の片付け・封印の移しは動く）。ランチャーは入力を読まないので、入力の cwd だけの下に
        # 置いた偽の node は見分けられない（Claude Code は、フックの作業ディレクトリと入力の cwd を同じ場所にする）
        real_path = envpolicy.get("PATH") or ""
        for row in ("pwd", "project", "input-cwd"):
            with self.subTest(row=row):
                place, folder = self.place_with_fakes("place-" + row, node=row != "input-cwd")
                shutil.rmtree(self.home, ignore_errors=True)
                safe_io.ensure_dir(self.home, self.roots)
                env_extra = {"PATH": os.pathsep.join([safe_io.to_slash(folder), real_path])}
                workdir, cwd = self.work_b, self.work_a
                if row == "pwd":
                    workdir = place
                elif row == "project":
                    env_extra["CLAUDE_PROJECT_DIR"] = place
                else:
                    cwd = place
                options = {"workdir": workdir, "env_extra": env_extra, "launcher": True}
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(cwd=cwd, **options), (0, "", ""))
                old = self.write_record("ended", "old.json", delta=-500)
                self.assert_clear_denied(self.pre(NEW_SID, cwd, **options))
                self.assertFalse(os.path.lexists(old))
                rc, out, err = self.start(cwd=cwd, **options)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out)
                self.assertEqual(self.end(NEW_SID, cwd=cwd, extra={"reason": "prompt_input_exit"}, **options), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, NEW_SID))
                self.assertEqual(self.ran_names(), [])

    def path_after(self, items, directories=(), targets=(), home=None):
        """python の段の子に渡す PATH の項目。directories は作業ディレクトリとプロジェクト、targets は診断の対象の場所"""
        home = safe_io.to_slash(os.path.realpath(self.home_dir if home is None else home))
        return hook_testlib.call([["cleanPath", list(items), home, list(directories), list(targets)]])[0]

    def test_window_target_is_removed_from_the_path(self):
        # 診断区間の印の対象の実体パス（target_realpath）の下の bin を PATH の先頭に置いても（作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の
        # cwd の外にある対象の、有効にした venv の bin などの形）、python の段の子に渡す前に綴りだけで PATH から除く
        place, folder = self.place_with_fakes("target-out")
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other)
        for spelled in (place, safe_io.to_slash(place), safe_io.to_slash(place) + "/"):
            with self.subTest(target=spelled):
                self.assertEqual(self.path_after([folder, place, other], targets=[spelled]), [other])

    def test_window_target_rows(self):
        # 欄が無い・null は何もしない（B05 の前の印）。\\ と \/ の逃がしは戻して比べる。ほかの逃がしは読めない（診断区間の中では止める）
        slash = safe_io.to_slash(os.path.join(self.tmp, "target-rows"))
        escaped = json.dumps(slash)[1:-1].replace("/", "\\/")
        rows = (
            ("missing", '{"python":"x"}', ""),
            ("null", '{"python":"x","target_realpath":null}', ""),
            ("escaped_slash", '{"target_realpath":"%s"}' % escaped, slash),
            ("escaped_backslash", '{"target_realpath":"C:\\\\x\\\\y"}', "C:\\x\\y"),
            ("unknown_escape", '{"target_realpath":"%s\\u0041"}' % slash, None),
        )
        results = hook_testlib.call([["target", marker] for _name, marker, _want in rows])
        for (name, _marker, want), result in zip(rows, results):
            with self.subTest(row=name):
                self.assertEqual(result, want)

    def test_window_target_is_read_before_the_deadline(self):
        # 診断区間の中の段と回答の記録の段は、印を読んだ直後に対象の綴りを読む（期限と python の確かめより前）。綴りを読めなければ、期限切れの印でも
        # 診断区間の中は止め、回答の記録はしない
        now = int(time.time())
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        self.write_text(paths.window_path(self.deps, SID), (
            '{"created_epoch":%d,"expires_epoch":%d,"python":"x","pyvenv_cfg":"y","pyvenv_cfg_sha256":"%s","run_id":"%s","schema":"bb.window/1",'
            '"session_id":"%s","target_realpath":"C:/x\\u0041"}\n') % (now - 7200, now - 3600, "a" * 64, RUN, SID))
        rc, out, err = self.run_hook("PreToolUse", hook_input("Bash", {"command": "ls"}).decode("utf-8"))
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("診断区間の印の対象の実体パスの綴りを読めません", err)
        rc, out, _err = self.run_hook("PostToolUse", hook_input("AskUserQuestion", {"questions": []}).decode("utf-8").replace("PreToolUse", "PostToolUse"))
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(os.listdir(paths.session_dir(self.deps, SID)), ["window.json"])

    @staticmethod
    def bash_path(path):
        """bash の PATH の項目の綴り（Windows の C:/x は MSYS の /c/x。そのほかはそのまま）"""
        text = safe_io.to_slash(path)
        match = re.match(r"^([A-Za-z]):(/.*)?$", text)
        if WINDOWS and match:
            return "/" + match.group(1).lower() + (match.group(2) or "/")
        return text

    def test_rows_match_the_entry(self):
        # 除く場所の規則は bb.sh・setup_venv.sh・teardown_venv.sh の写し（test_entry_bbsh_surface.SafePath.test_rows）と同じ表: 引数の場所の下と、
        # 空・相対の項目を除く。診断の対象の場所は綴りだけで比べ、根・ホーム・ホームの上は除く場所にしない。区切りの重なった綴り（a//b）も同じに比べる
        project = os.path.join(self.tmp, "project")
        inner = os.path.join(project, "node_modules", ".bin")
        other = os.path.join(self.tmp, "tools", "bin")
        home_bin = os.path.join(self.home_dir, "bin")
        for folder in (inner, other, home_bin, os.path.join(project, "dbl")):
            os.makedirs(folder, exist_ok=True)
        doubled = safe_io.to_slash(project).replace("/project", "//project") + "/dbl"
        entries = ["", ".", "rel/bin", inner, project, other, home_bin, doubled]
        everything = [inner, project, other, home_bin, doubled]
        nothing = [os.path.join(_SCRIPTS, "_shared", "launch")]
        rows = (
            ("project", [project], [other, home_bin]),
            ("root", ["/"], everything),
            ("home", [self.home_dir], everything),
            ("home_parent", [os.path.dirname(self.home_dir)], everything),
            ("under_home", [home_bin], [inner, project, other, doubled]),
            ("two_places", [project, os.path.join(self.tmp, "tools")], [home_bin]),
            ("none", [], everything),
        )
        if WINDOWS:
            # ドライブの根（C:/）と MSYS のドライブの綴り（/c）も根として扱う
            drive = os.path.splitdrive(self.tmp)[0]
            rows += (("drive_root", [drive + "/"], everything), ("msys_drive", ["/" + drive[0].lower()], everything), ("msys_place", [self.bash_path(project)], [other, home_bin]))
        for row_id, places, kept in rows:
            with self.subTest(kind="target", row=row_id):
                self.assertEqual(self.path_after(entries, targets=places), kept)
        # 項目が残らなければ、作業ディレクトリを探さない値（外の命令の無い、ランチャーの置き場所）にする
        self.assertEqual(self.path_after(["", "x", inner], targets=[project]), nothing)
        self.assertEqual([name for name in os.listdir(nothing[0]) if os.path.splitext(name)[1].lower() in ("", ".exe", ".cmd", ".bat", ".com")], [])
        if WINDOWS:
            # ホームが別のドライブにあって、ドライブの根がホームの上でないときも、ドライブの根（区切りの重なった C:// の綴りを含む）は除く場所にしない
            # （根の規則は、ホームの上の規則と別に効く）
            result = hook_testlib.call([["cleanPath", entries, "Z:/x21-nohome", [], [drive + "/", drive + "//"]]])[0]
            self.assertEqual(result, everything)
        # 作業ディレクトリとプロジェクトは、共有の部品が実体で比べて除く。こちらは、根・ホーム・ホームの上でも、その下の項目を除く
        rows = (
            ("project", [project], [other, home_bin]), ("root", ["/"], nothing), ("home", [self.home_dir], [inner, project, other, doubled]),
            ("home_parent", [os.path.dirname(self.home_dir)], nothing), ("two_places", [project, os.path.join(self.tmp, "tools")], [home_bin]), ("none", [], everything),
        )
        for row_id, places, kept in rows:
            with self.subTest(kind="directory", row=row_id):
                self.assertEqual(self.path_after(entries, directories=places), kept)

    def marked(self, items, directories, home=None):
        """PATH の印（R）を付けるか"""
        home = safe_io.to_slash(os.path.realpath(self.home_dir if home is None else home))
        return hook_testlib.call([["pathMarked", list(items), home, list(directories)]])[0]

    def test_mount_spelling_of_the_place(self):
        # LD-133 の (A)（x20 の M1）: Git Bash の PATH の項目が mount の表の別の綴り（%TEMP% の下は /tmp/...）でも、同じ場所の下の項目に印を付ける
        if not WINDOWS:
            self.skipTest("環境: mount の表の綴りは Windows の Git Bash だけ")
        project = os.path.join(self.tmp, "project")
        other = os.path.join(self.tmp, "tools", "bin")
        for folder in (os.path.join(project, "bin"), other):
            os.makedirs(folder)

        def mount(path):
            done = subprocess.run([BASH, "-c", 'cd -- "$1" && printf "%s" "$PWD"', "bash", safe_io.to_slash(path)], env=envpolicy.child_env(),
                                  stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            return done.stdout

        spelled = mount(os.path.join(project, "bin"))
        if not spelled or spelled.lower() == self.bash_path(os.path.join(project, "bin")).lower():
            self.skipTest("環境: 一時フォルダが mount の表の別の綴りにならない")
        self.assertTrue(self.marked([spelled, mount(other)], [project]))
        self.assertFalse(self.marked([mount(other), "/usr/bin"], [project]))

    def test_physical_spellings_on_every_os(self):
        # すべての OS で、除く場所は実体で比べる: リンク（Windows は junction）の先の実体の綴りの項目と、.. を含む綴りの場所の下の項目を除き、印を付ける
        real = os.path.join(self.tmp, "real-place")
        os.makedirs(os.path.join(real, "bin"))
        link = os.path.join(self.tmp, "link-place")
        self.link_dir(real, link)
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other, exist_ok=True)
        inner = os.path.join(real, "bin")
        for row_id, place in (("link", link), ("dot_dot", os.path.join(real, "bin", ".."))):
            with self.subTest(row=row_id):
                self.assertEqual(self.path_after([inner, other], directories=[place]), [other])
                self.assertTrue(self.marked([safe_io.to_slash(other), safe_io.to_slash(inner)], [place]))
                self.assertFalse(self.marked([safe_io.to_slash(other)], [place]))

    def test_network_spellings_are_compared_but_not_entered(self):
        # // で始まるネットワークの綴りの場所は、綴りの比べで除くが、開かない（フックから接続を起こさない）
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other)
        share = "//nohost.invalid/share"
        started = time.monotonic()
        self.assertEqual(self.path_after([other], directories=[share], targets=[share]), [other])
        self.assertTrue(self.marked([share + "/bin"], [share]))
        self.assertFalse(self.marked([share + "/bin", safe_io.to_slash(other)], [self.work_a]))
        self.assertLess(time.monotonic() - started, 20)
        with open(os.path.join(_SCRIPTS, "hooks", "places.mjs"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.assertIn("narrowPath(directories.filter(item => !network(item)))", text)
        self.assertEqual(text.count("realpathSync"), 2)
        self.assertIn("network(path) ? undefined : realpathSync.native(path)", text)

    EXTERNAL = ("mv", "rm", "mkdir", "date", "cat", "sleep", "touch", "sha256sum", "shasum", "cygpath")

    def code_lines(self, name):
        """hooks/<name> の注記でない行（行番号, 行）"""
        with open(os.path.join(_SCRIPTS, "hooks", name), encoding="utf-8", newline="") as handle:
            text = handle.read()
        return [(number, line) for number, line in enumerate(text.split("\n"), 1) if line.strip() and not line.strip().startswith(("#", "//"))]

    def test_external_commands_come_from_the_standard_path(self):
        # seal.sh の外部の命令は、すべて command -p（標準の PATH。同じ名前の関数も飛ばす）で引く。命令の位置（行の頭・; & | ( { $( then do else の後。
        # 変数の代入の前置きを含む）にある外部の命令の名前は、command -p の後にだけ現れる
        position = re.compile(r"(?:^|[;&|({]|\$\(|\b(?:then|do|else)\b)\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(%s)(?=[\s)]|$)" % "|".join(self.EXTERNAL))
        self.assertEqual([(number, line.strip()) for number, line in self.code_lines("seal.sh") if position.search(line)], [])
        used = [word for word in self.EXTERNAL if any("command -p %s" % word in line for _number, line in self.code_lines("seal.sh"))]
        self.assertIn("mv", used)
        self.assertIn("rm", used)
        # Node.js の処理が外の命令を起こすのは、記録した python（python.mjs）と、Windows の PATH の印の cygpath（places.mjs）の 2 か所だけで、どちらも
        # 引数の配列で起こし、シェルを通さない
        for name in sorted(os.listdir(os.path.join(_SCRIPTS, "hooks"))):
            if not name.endswith(".mjs"):
                continue
            with self.subTest(file=name):
                code = "\n".join(line for _number, line in self.code_lines(name))
                self.assertEqual("node:child_process" in code, name in ("python.mjs", "places.mjs"))
                self.assertEqual(code.count("spawnSync("), 1 if name in ("python.mjs", "places.mjs") else 0)
                for word in ("shell:", "execSync", "exec(", "execFile"):
                    self.assertNotIn(word, code.replace(".exec(", "("))

    def test_seal_does_not_shape_the_path_or_enter_places(self):
        # seal.sh は python を起動せず、外部の命令はすべて標準の PATH で引くので、PATH を書き換えない。cd は seal_main の最初の組み込みの
        # cd / だけ（入り口の作業ディレクトリを離れる。対象の場所〔state.json の target_realpath〕にも cd しない）。cd / は release より前
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        lines = self.code_lines("seal.sh")
        self.assertEqual([line for _number, line in lines if re.search(r"(?:^|[\s;])(?:export\s+)?PATH=", line)], [])
        cd_lines = [line.strip() for _number, line in lines if re.search(r"(?:^|[\s;($])cd\s", line)]
        self.assertEqual(cd_lines, ["builtin cd / 2>/dev/null"])
        for name in ("seal_talk_roots", "seal_config_root", "seal_squeeze", "seal_parts_of", "seal_automount"):
            body = text[text.index("\n%s() {" % name):]
            body = body[: body.index("\n}\n")]
            code = "\n".join(line for line in body.split("\n") if not line.strip().startswith("#"))
            # cd・pwd と、子のシェルを起こすコマンドの置換（算術の $(( は除く）・逆引用符が無い
            for pattern in (r"(?:^|[\s;(])cd\s", r"\bpwd\b", r"\$\((?!\()", "`"):
                with self.subTest(function=name, pattern=pattern):
                    self.assertIsNone(re.search(pattern, code))
        main = text[text.index("\nseal_main() {"):]
        main = main[: main.index("\n}\n")]
        code = [line.strip() for line in main.split("\n") if line.strip() and not line.strip().startswith("#")]
        self.assertFalse(any("seal_release_main" in line for line in code[: code.index("builtin cd / 2>/dev/null")]))

    def test_path_is_shaped_right_before_python(self):
        # python の段の子に渡す PATH は、python を起こす直前（guard.mjs の judged）にだけ整える（作業ディレクトリとプロジェクトを開くのはそこだけ。封印の
        # モードの判定・片づけ・/clear の持ち越しの段・高速経路は、それを待たない。CriticalFirst）。渡す場所は、入力の cwd・CLAUDE_PROJECT_DIR と、綴りだけで
        # 比べる診断の対象。canary の段だけ、その後に PATH の印を確かめる。python を起こすのも judged だけ
        code = [line.strip() for _number, line in self.code_lines("guard.mjs")]
        for word in ("cleanPath(", "pathMarked(", "runGuard("):
            with self.subTest(word=word):
                self.assertEqual(sum(line.count(word) for line in code), 1)
        shaped = [index for index, line in enumerate(code) if "cleanPath(" in line][0]
        self.assertEqual(code[shaped], "cleanPath(home, directories, targets.map(fromBytes))")
        self.assertEqual(code[shaped + 1], "const flags = host.flags + (phase === 'canary' && (!host.placed || pathMarked(originalPath(), home, directories)) ? 'R' : '')")
        self.assertIn("runGuard(", code[shaped + 2])


class ClearKeys(ClearBase):
    """M-1 の (b): /clear の持ち越しで突き合わせる 2 つの鍵（作業フォルダの綴り・プロジェクトの名前）。PreToolUse・SessionEnd・SessionStart は同じ部品
    （lexical.mjs の folderKey・projectKey）で作る"""

    def test_folder_keys(self):
        link = os.path.join(self.tmp, "proj-link")
        self.link_dir(self.work_a, link)
        values = [self.work_a, self.work_a + os.sep, self.work_a.upper(), link, safe_io.to_slash(self.work_a), "x", "", "C:\\x15-nowhere\\Proj\\",
                  "/c/x15-nowhere/proj", "//server/share/x", "\\\\server\\share", 'C:/a"b', "C:/a\tb", "/", "C:/", "/c"]
        heads = [json.dumps({"session_id": SID, "cwd": value, "hook_event_name": "SessionEnd"}, ensure_ascii=False) for value in values]
        heads += ['{"session_id":"%s","cwd":"a","cwd":"b"}' % SID, '{"session_id":"%s"}' % SID, '{"session_id":"%s","cwd":"C:\\u0041"}' % SID,
                  '{"session_id":"%s","cwd":7}' % SID]
        keys = hook_testlib.call([["folderKey", head] for head in heads])
        # 決められない形は ?（どの作業フォルダとも結ぶ）、ネットワークの綴りは綴りのまま（区切りだけ /）
        unknown = ["x", "", 'C:/a"b', "C:/a\tb"]
        for value in unknown:
            self.assertEqual(keys[values.index(value)], "?")
        self.assertEqual(keys[-4:], ["?", "?", "?", "?"])
        self.assertEqual(keys[values.index("//server/share/x")], "//server/share/x")
        self.assertEqual(keys[values.index("\\\\server\\share")], "//server/share")
        # 綴りだけでそろえる（OS によらない。ファイルシステムに触れない）: /c は c:/、/c/... は c:/...、末尾の区切りは根のほかは外す、根はそのまま
        self.assertEqual(keys[values.index("/c")], "c:/")
        self.assertEqual(keys[values.index("/c/x15-nowhere/proj")], "c:/x15-nowhere/proj")
        self.assertEqual(keys[values.index("C:\\x15-nowhere\\Proj\\")], "C:/x15-nowhere/Proj")
        self.assertEqual((keys[values.index("/")], keys[values.index("C:/")]), ("/", "C:/"))
        # 同じフォルダの綴り（末尾の区切り・区切りの向き）は同じ綴りになる（大文字小文字は比べるときにそろえる）
        same = [keys[values.index(value)] for value in (self.work_a, self.work_a + os.sep, safe_io.to_slash(self.work_a))]
        self.assertEqual(same, [safe_io.to_slash(self.work_a)] * 3)
        self.assertEqual(keys[values.index(self.work_a.upper())], safe_io.to_slash(self.work_a.upper()))
        # リンク（Windows は junction）を通した綴りは解かない（実体の綴りと別の鍵。同じプロジェクトの鍵で結ぶ。ClearProjectKey）
        self.assertEqual(keys[values.index(link)], safe_io.to_slash(link))

    def test_project_keys(self):
        # LD-132 の補い 4（I-a）: 入力の transcript_path の区切りを / にそろえた、最後の /projects/ の次の名前。決められない形は ?。綴りだけで決め、
        # OS によらない
        rows = [
            ("C:\\Users\\u\\.claude\\projects\\C--Users-u-ws\\8f3a.jsonl", "C--Users-u-ws"),
            ("/home/u/.claude/projects/-home-u-ws/8f3a.jsonl", "-home-u-ws"),
            # サブエージェントの記録の形
            ("C:\\Users\\u\\.claude\\projects\\C--Users-u-ws\\8f3a\\subagents\\agent-a1.jsonl", "C--Users-u-ws"),
            ("/home/u/.claude/projects/-home-u-ws/8f3a/subagents/agent-a1.jsonl", "-home-u-ws"),
            # 区切りの混ざった綴り・最後の projects（ホームの上のフォルダの名前が projects でも）
            ("C:/Users/u/.claude/projects\\C--Users-u-ws\\8f3a.jsonl", "C--Users-u-ws"),
            ("/srv/projects/x/.claude/projects/-srv-projects-x-ws/s.jsonl", "-srv-projects-x-ws"),
            # 決められない形: projects が無い・名前の後に区切りが無い・名前が空・大文字の PROJECTS・" とタブ（JSON のほかの逃がし）・空
            ("t.jsonl", "?"),
            ("/home/u/.claude/projects/n", "?"),
            ("/home/u/.claude/projects//s.jsonl", "?"),
            ("/home/u/.claude/PROJECTS/n/s.jsonl", "?"),
            ('/home/u/.claude/projects/a"b/s.jsonl', "?"),
            ("/home/u/.claude/projects/a\tb/s.jsonl", "?"),
            ("", "?"),
        ]
        heads = [(json.dumps({"session_id": SID, "transcript_path": value, "cwd": "x", "hook_event_name": "SessionEnd"}), want) for value, want in rows]
        # JSON の \/ の逃がし（戻す）・鍵が 2 回・鍵が無い・\u の逃がし・文字列でない値・区切りの後の空白
        heads += [
            ('{"session_id":"%s","transcript_path":"\\/home\\/u\\/.claude\\/projects\\/n2\\/s.jsonl"}' % SID, "n2"),
            ('{"session_id":"%s","transcript_path":"/x/projects/a/s.jsonl","transcript_path":"/x/projects/b/s.jsonl"}' % SID, "?"),
            ('{"session_id":"%s","cwd":"/x"}' % SID, "?"),
            ('{"session_id":"%s","transcript_path":"/x/projects/\\u0041/s.jsonl"}' % SID, "?"),
            ('{"session_id":"%s","transcript_path":7}' % SID, "?"),
            ('{"session_id":"%s", "transcript_path" : "/x/projects/n3/s.jsonl"}' % SID, "n3"),
        ]
        for (head, want), result in zip(heads, hook_testlib.call([["projectKey", head] for head, _want in heads])):
            with self.subTest(head=head):
                self.assertEqual(result, want)

    def test_written_keys_are_read_back(self):
        # 記録に書いた 2 つの鍵は、読んだときに同じ値に戻る（ASCII の外の名前も、バイトを変えない）
        window.create_seal(self.deps, SID, RUN)
        project = project_name(self.work_a) + "-日本"
        cwd = os.path.join(self.tmp, "作業 場所")
        self.end(cwd=cwd, project=project)
        with open(self.record("ended", SID), encoding="utf-8") as handle:
            record = json.load(handle)
        self.assertEqual((record["cwd_key"], record["project_key"]), (safe_io.to_slash(cwd), project))
        for number, options in ((105, {"cwd": cwd, "project": "P-other"}), (106, {"cwd": self.work_b, "project": project})):
            with self.subTest(options=sorted(options)):
                rc, out, _err = self.start(new_sid(number), **options)
                self.assertEqual(rc, 0)
                self.assert_carried(out, sid=new_sid(number))
        self.assertEqual(self.start(new_sid(107), cwd=self.work_b, project="P-other"), (0, "", ""))


class LeftoverBase(ClearBase):
    """残った記録の自己回復の試験の部品（封印は時間で外さない。外すのは利用者が端末で打つ seal.sh release）"""

    SEAL_SH = safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh"))

    def make_window(self, sid, delta, schema_name=None):
        """今から delta 秒ずらした時刻で sid の診断区間の印を作る（delta が -3,601 より小さければ期限切れ。期限は作成 + 3,600 秒）。schema_name を
        渡すと、その版の名前に書き換える（版の違う印）"""
        self.clock.t = float(int(time.time()) + delta)
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {"root": "C:/w", "inbox": "C:/w/inbox", "workspace": "C:/w/workspace"}
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        window.create_window(self.deps, sid, RUN, "audit", venv, "C:/p/scripts/entry/bb.sh", work, capability)
        path = paths.window_path(self.deps, sid)
        if schema_name is not None:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.write_text(path, text.replace('"bb.window/1"', '"%s"' % schema_name))
        return path

    def make_pending(self, name, expires_delta):
        """pending の記録を手で書く（expires_at は今から expires_delta 秒の時刻）"""
        folder = paths.pending_dir(self.deps)
        os.makedirs(folder, exist_ok=True)
        expires = datetime.fromtimestamp(int(time.time()) + expires_delta, timezone.utc)
        record = {"schema": "bb.pending/1", "run_id": RUN, "nonce_sha256": name, "entry": ENTRY, "issued_at": "2026-01-01T00:00:00.000Z",
                  "expires_at": jsonio.iso_utc(expires)}
        path = os.path.join(folder, name + ".json")
        self.write_text(path, json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
        return path

    def notice(self, count):
        """startup の知らせの 1 行（systemMessage）の本文"""
        return (names.DISPLAY_PREFIX + "ほかのセッションの封印が %d 件残っています（端末を閉じたなどで、セッションの終わりの処理が届かなかったときに"
                "残ります。封印を置いてからも会話の記録の最後の更新からも 8 時間を過ぎたものだけを数えています）。診断中か、診断の後に開いたままの"
                "セッションがほかに無ければ、Claude Code の外の端末（Windows は Git Bash の端末）で bash -p '%s' release を実行し、"
                "確かめてから外してください（手順はプラグインの references/ops/incident.md の 4 章）" % (count, self.SEAL_SH))

    @staticmethod
    def age(path, seconds=9 * 3600):
        """path の更新時刻を今から seconds 秒前にする（既定は、封印を置いてから・会話の記録の最後の更新から 8 時間を過ぎた形）"""
        when = time.time() - seconds
        os.utime(path, (when, when))

    def old_seal(self, sid, run=RUN):
        """8 時間より前に置いた形の封印（更新時刻を 9 時間前にする）"""
        window.create_seal(self.deps, sid, run)
        self.age(paths.seal_path(self.deps, sid))

    def carried_seal(self, sid, carried_from, seconds=9 * 3600):
        """/clear の続きのセッションの封印（carried_from に前の session_id）を手で書き、更新時刻を seconds 秒前にする"""
        safe_io.ensure_dir(paths.session_dir(self.deps, sid), self.roots)
        path = paths.seal_path(self.deps, sid)
        self.write_text(path, '{"carried_from":"%s","created_at":"2026-11-23T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n'
                        % (carried_from, RUN, sid))
        self.age(path, seconds)
        return path

    def talk(self, sid, seconds=None, root=None):
        """sid の会話の記録（root〔省略は <ホーム>/.claude〕/projects/<名前>/<sid>.jsonl）を作る。seconds 秒前の更新時刻にする（None は今）"""
        folder = os.path.join(root or os.path.join(self.home_dir, ".claude"), "projects", "C--x-proj")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, sid + ".jsonl")
        self.write_text(path, '{"type":"user"}\n')
        if seconds is not None:
            self.age(path, seconds)
        return path

    def refs_left(self):
        """基点に残った基準のファイル（.seal-ref.*）の名前"""
        return [name for name in os.listdir(self.home) if name.startswith(".seal-ref.")] if os.path.isdir(self.home) else []

    def release(self, answers="", tty=False, env_extra=None, cwd=None):
        """seal.sh release を起こす。tty が真なら、端末の確かめ（seal_tty_ok）を「Claude Code の中からでない」だけに差し替えて、answers を
        標準入力に渡す（試験は端末を作れない）。偽なら、標準入力をパイプにした本物の起動。(終了コード, 標準出力, 標準エラー)"""
        env = hook_testlib.hook_env(self.home_dir, **(env_extra or {}))
        if tty:
            argv = [BASH, "-c", 'source "$1" --source-only || exit 99; seal_tty_ok() { [ -z "${CLAUDECODE:-}" ]; }; seal_release_main', "bash",
                    self.SEAL_SH]
        else:
            argv = [BASH, self.SEAL_SH, "release"]
        done = subprocess.run(argv, env=env, input=answers, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                              cwd=cwd or self.work_b)
        return done.returncode, done.stdout, done.stderr


class LeftoverTidy(LeftoverBase):
    """SessionStart は、どの source でも、判定を変えない残りの記録（期限切れの診断区間の印・期限切れの pending・時間の
    2 倍より古い読める持ち越しの記録）を片づける。封印・sealed-ended・期限の内の記録・版の違う印・読めない記録は消さない（更新から 120 秒を
    過ぎた壊れた持ち越しの記録は、消さずに broken へ移す。ClearBrokenTidy）"""

    def test_start_tidies_but_keeps_seals(self):
        expired = self.make_window(SID_OTHER, -7200)
        live = self.make_window(new_sid(201), 0)
        other_version = self.make_window(new_sid(202), -7200, "bb.window/2")
        window.create_seal(self.deps, SID_OTHER, RUN)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        ended_seal = paths.sealed_ended_path(self.deps, new_sid(203))
        self.write_text(ended_seal, '{"created_at":"2026-01-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' % (RUN, new_sid(203)))
        old_pending = self.make_pending("a" * 64, -10)
        live_pending = self.make_pending("b" * 64, 600)
        broken_pending = os.path.join(paths.pending_dir(self.deps), "c" * 64 + ".json")
        self.write_text(broken_pending, "not json\n")
        old_ended = self.write_record("ended", "old.json", delta=-500)
        old_started = self.write_record("started", new_sid(204) + ".json", delta=-500)
        mid_ended = self.write_record("ended", "mid.json", delta=-90)
        broken_ended = self.record("ended", "broken")
        self.write_text(broken_ended, "not json\n")
        # 片づけの途中で残った印の一時の名前: 期限切れのもの（古いもの）は消し、期限の内のもの・版の違うもの・読めないものは残す
        now = int(time.time())
        leftover_dead = os.path.join(paths.session_dir(self.deps, SID_OTHER), ".window.json.tidy.11.22")
        self.write_text(leftover_dead, '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 7200, now - 3600, SID_OTHER))
        leftover_live = os.path.join(paths.session_dir(self.deps, new_sid(201)), ".window.json.tidy.33.44")
        self.write_text(leftover_live, '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 10, now + 1000, new_sid(201)))
        leftover_other = os.path.join(paths.session_dir(self.deps, new_sid(202)), ".window.json.tidy.55.66")
        self.write_text(leftover_other, '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/2","session_id":"x"}\n' % (now - 7200, now - 3600))
        # 封印は 8 時間より前に置いた形にする（知らせが数える）
        self.age(paths.seal_path(self.deps, SID_OTHER))
        rc, out, err = self.start(new_sid(205), extra={"source": "startup"})
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, json.dumps({"systemMessage": self.notice(1)}, ensure_ascii=False, separators=(",", ":")) + "\n")
        for path in (expired, old_pending, old_ended, old_started, leftover_dead):
            with self.subTest(removed=path):
                self.assertFalse(os.path.lexists(path))
        for path in (live, other_version, paths.seal_path(self.deps, SID_OTHER), ended_seal, live_pending, broken_pending, mid_ended, broken_ended,
                     leftover_live, leftover_other):
            with self.subTest(kept=path):
                self.assertTrue(os.path.isfile(path))
        self.assertEqual(self.refs_left(), [])
        os.remove(leftover_live)
        os.remove(leftover_other)
        # 一時の名前の印を残さない
        self.assertEqual([name for name in os.listdir(paths.session_dir(self.deps, SID_OTHER)) if name.startswith(".")], [])
        # 期限切れの印のセッションの封印は、封印のまま（時間で外さない）
        self.assert_seal_denied(self.pre(SID_OTHER, self.work_a, "Bash", {"command": "rm -rf /"}, agent=False))

    def test_every_source_tidies(self):
        for index, source in enumerate(("startup", "resume", "compact", "clear", None)):
            with self.subTest(source=source):
                expired = self.make_window(SID_OTHER, -7200)
                pending = self.make_pending("d" * 64, -10)
                rc, _out, err = self.start(new_sid(210 + index), extra={"source": source})
                self.assertEqual((rc, err), (0, ""))
                self.assertFalse(os.path.lexists(expired))
                self.assertFalse(os.path.lexists(pending))

    def test_guard_tidies_for_unrelated_sessions(self):
        # PreToolUse の登録の目印は期限切れの印と pending にも当たり、診断区間の印も封印も無いセッションの PreToolUse が片づける。片づけた後は、目印に
        # 当たるものが無いので、共通処理は動かない（共有のランチャーは node を起こさずに終える）
        expired = self.make_window(SID_OTHER, -7200)
        pending = self.make_pending("e" * 64, -10)
        # 片づけの途中で残った印の一時の名前も、期限切れのもの（古いもの）だけを消す（SessionStart と同じ規則）
        now = int(time.time())
        leftover_dead = os.path.join(paths.session_dir(self.deps, SID_OTHER), ".window.json.tidy.77.88")
        self.write_text(leftover_dead, '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 7200, now - 3600, SID_OTHER))
        leftover_live = os.path.join(paths.session_dir(self.deps, SID_OTHER), ".window.json.tidy.99.00")
        self.write_text(leftover_live, '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 10, now + 1000, SID_OTHER))
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
        self.assertFalse(os.path.lexists(expired))
        self.assertFalse(os.path.lexists(pending))
        self.assertFalse(os.path.lexists(leftover_dead))
        self.assertTrue(os.path.isfile(leftover_live))
        os.remove(leftover_live)
        call = dict(sid=NEW_SID, cwd=self.work_a, tool="Bash", tool_input={"command": "ls"}, agent=False)
        self.assertEqual(self.logged(lambda files: self.pre(files=files, **call)), ((0, "", ""), []))
        # 記録が残っていれば動く
        self.make_pending("f" * 64, 600)
        result, rows = self.logged(lambda files: self.pre(files=files, **call))
        self.assertEqual(result, (0, "", ""))
        self.assertIn("pending/%s.json" % ("f" * 64), [path for _name, _done, path in rows])

    def test_marker_is_moved_then_reread(self):
        # 期限切れと読んだ印を消すときは、一時の名前へ移してから読み直す。その間にほかのプロセスが書き直した期限の内の印と版の違う印は戻し、期限切れの
        # ままの印だけを消す。移した後に新しい印ができていれば、移した古い印を消して新しい印を残す。SessionStart と PreToolUse で同じ
        now = int(time.time())
        live = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 10, now + 1000, SID_OTHER)
        dead = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 7200, now - 3600, SID_OTHER)
        other = dead.replace("bb.window/1", "bb.window/2")
        marker = paths.window_path(self.deps, SID_OTHER)
        safe_io.ensure_dir(paths.session_dir(self.deps, SID_OTHER), self.roots)
        acts = (("start", lambda files: self.start(new_sid(208), extra={"source": "startup"}, files=files)),
                ("pre", lambda files: self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False, files=files)))
        for act_name, act in acts:
            for name, meddle, kept in (("live", ("before", live), live), ("dead", None, None), ("other-version", ("before", other), other), ("new-marker", ("after", live), live)):
                with self.subTest(act=act_name, row=name):
                    self.write_text(marker, dead)
                    files = {"meddle": [{"at": 1, "when": meddle[0], "path": marker, "text": meddle[1]}] if meddle else []}
                    self.assertEqual(act(files), (0, "", ""))
                    self.assertEqual(os.path.isfile(marker), kept is not None)
                    if kept is not None:
                        with open(marker, encoding="utf-8", newline="") as handle:
                            self.assertEqual(handle.read(), kept)
                    self.assertEqual([item for item in os.listdir(paths.session_dir(self.deps, SID_OTHER)) if item.startswith(".window.json.tidy.")], [])

    def test_release_marker_is_moved_then_reread(self):
        # 同じ規則を、seal.sh release の片づけ（seal_tidy_marker）でも確かめる。期限切れと読んだ後に、期限の内の中身を渡す形
        now = int(time.time())
        live = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 10, now + 1000, SID_OTHER)
        dead = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 7200, now - 3600, SID_OTHER)
        marker = paths.window_path(self.deps, SID_OTHER)
        safe_io.ensure_dir(paths.session_dir(self.deps, SID_OTHER), self.roots)
        for name, content, kept in (("live", live, True), ("dead", dead, False), ("other-version", dead.replace("bb.window/1", "bb.window/2"), True)):
            with self.subTest(row=name):
                self.write_text(marker, content)
                script = 'source "$SEAL_SH_PATH" --source-only || exit 3\nseal_now\nseal_tidy_marker "$M"\n'
                done = subprocess.run([BASH, "-c", script], env=hook_testlib.hook_env(self.home_dir, SEAL_SH_PATH=self.SEAL_SH, M=safe_io.to_slash(marker), LC_ALL="C"),
                                      stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
                self.assertEqual(done.returncode, 0, done.stderr[:300])
                left = [item for item in os.listdir(paths.session_dir(self.deps, SID_OTHER)) if item.startswith(".window.json.tidy.")]
                self.assertEqual((os.path.isfile(marker), left), (kept, []))

    def test_old_pending_boundary(self):
        # pending の期限は、秒より下を切り捨てた期限より今が後のときだけ期限切れ（core/window の read_pending は期限ちょうどを期限の内とする）
        self.make_window(SID_OTHER, 0)
        future = self.make_pending("1" * 64, 30)
        past = self.make_pending("2" * 64, -2)
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
        self.assertTrue(os.path.isfile(future))
        self.assertFalse(os.path.lexists(past))


class ClearBrokenTidy(LeftoverBase):
    """壊れた /clear の持ち越しの記録（0 バイト・時刻の無い形・フォルダ・リンク〔Windows は junction〕・先の無いリンク）は、PreToolUse が作業フォルダと
    プロジェクトによらず一度は結ぶので、残ると、すべてのプロジェクトのサブエージェントの呼び出しが止まり続ける。片づけ（SessionStart のどの
    source と release）は、更新から 120 秒（時間の 2 倍）を過ぎた壊れた記録を clear-handoff/broken/ へ名前を変えて移す
    （消さない。リンクは指す先の更新時刻で見て、先の無いリンクは時刻を読めないので古いとして移す）。移した後は、別のプロジェクトのサブエージェントの
    呼び出しが通る。120 秒の内の壊れた記録は移さない（一度は結ぶ）。基準のファイルを残さない"""

    def make_broken(self, kind, name, seconds):
        """kind（ended・started）の下に壊れた記録 rec-<name> を作り、更新時刻を seconds 秒前にする（リンクは指す先の時刻を古くする。先の無い
        リンク〔dangling〕は、指す先を作ってリンクにした後に指す先を消す。時刻は変えない〔読めない〕）"""
        path = self.record(kind, "rec-" + name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if name == "empty":
            self.write_text(path, "")
        elif name == "no-epoch":
            self.write_text(path, '{"cwd_key":"%s","schema":"bb.clear-%s/1"}\n' % (NOWHERE, kind))
        elif name == "dir":
            os.makedirs(path)
        elif name in ("link", "dangling"):
            target = os.path.join(self.tmp, "outside-%s-%s" % (kind, name))
            os.makedirs(target)
            self.link_dir(target, path)
            if name == "dangling":
                os.rmdir(target)
                self.assertTrue(os.path.lexists(path))
                self.assertFalse(os.path.exists(path))
                return path
        self.age(path, seconds)
        return path

    def moved(self, kind, name):
        """broken へ移した rec-<name> の名前（移したリンクは tearDown で外す）"""
        found = self.broken_names("%s.rec-%s.json." % (kind, name))
        for item in found:
            self.links.append(os.path.join(self.home, "clear-handoff", "broken", item))
        return found

    def test_old_broken_records_move_at_startup(self):
        # 先の無いリンク（dangling）は、作ったばかりでも指す先の更新時刻を読めないので、古いとして移す
        for index, name in enumerate(("empty", "no-epoch", "dir", "link", "dangling")):
            with self.subTest(row=name):
                path = self.make_broken("ended", name, 200)
                # 移す前: 別のプロジェクト（別の作業フォルダと会話の記録のフォルダ）のサブエージェントの呼び出しも、壊れた記録で止まる
                self.assert_clear_denied(self.pre(new_sid(300 + index), self.work_b))
                rc, out, err = self.start(new_sid(310 + index), self.work_b, extra={"source": "startup"})
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertFalse(os.path.lexists(path))
                self.assertEqual(len(self.moved("ended", name)), 1)
                self.assertEqual(self.pre(new_sid(300 + index), self.work_b), (0, "", ""))
                self.assertEqual(self.refs_left(), [])

    def test_old_broken_started_record_moves(self):
        # started の記録だけでは SessionStart のフックが起きない（登録の目印に無い）ので、ほかのセッションの封印も置く（resume の片づけも移す）
        path = self.make_broken("started", "empty", 200)
        window.create_seal(self.deps, SID_OTHER, RUN2)
        rc, _out, err = self.start(new_sid(320), self.work_b, extra={"source": "resume"})
        self.assertEqual((rc, err), (0, ""))
        self.assertFalse(os.path.lexists(path))
        self.assertEqual(len(self.moved("started", "empty")), 1)

    def test_recent_broken_records_stay(self):
        # 更新から 120 秒の内の壊れた記録は移さない（/clear の SessionStart と PreToolUse が一度は結ぶ）。止めも続く
        path = self.make_broken("ended", "empty", 30)
        rc, out, err = self.start(new_sid(330), self.work_b, extra={"source": "startup"})
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(self.handoff_names("broken"), [])
        self.assert_clear_denied(self.pre(new_sid(331), self.work_b))
        self.assertEqual(self.refs_left(), [])

    def test_release_moves_old_broken_records(self):
        # release も先に片づけを通す（残った封印が無ければ 0。移した壊れた記録は「古いか壊れた /clear の持ち越しの記録」の件数に入る）
        path = self.make_broken("ended", "dir", 200)
        rc, out, _err = self.release()
        self.assertEqual(rc, 0)
        self.assertIn("片づけた記録: 期限切れの診断区間の印 0 件・期限切れの pending 0 件・古いか壊れた /clear の持ち越しの記録 1 件", out)
        self.assertFalse(os.path.lexists(path))
        self.assertEqual(len(self.moved("ended", "dir")), 1)
        self.assertEqual(self.refs_left(), [])

    def test_cannot_move_keeps_the_record(self):
        # 移せない（broken がファイル）ときは標準エラーの 1 行を出し、記録は残る（止める側）
        path = self.make_broken("ended", "empty", 200)
        self.write_text(os.path.join(self.home, "clear-handoff", "broken"), "x\n")
        rc, out, err = self.start(new_sid(340), self.work_b, extra={"source": "startup"})
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(err, "anaguma: /clear の持ち越しの壊れた記録を脇へ移せません\n")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(self.refs_left(), [])


class LeftoverNotice(LeftoverBase):
    """SessionStart の startup は、ほかのセッションの残った封印があれば、利用者に見える 1 行（systemMessage）で、残った件数・数え方・外す命令
    （bash -p・Windows は Git Bash の端末）・動いているセッションの封印は外さないことを示す。数えるのは、封印を置いてからも会話の記録の
    最後の更新からも 8 時間を過ぎ、診断区間の印が無く、/clear の続きのセッションの封印が control に無いものだけ（開いたままかもしれない
    セッションの封印を外すよう促さない）。clear・resume・compact・未知の値では知らせない"""

    def test_startup_rows(self):
        self.assertEqual(self.start(new_sid(220), extra={"source": "startup"}), (0, "", ""))
        self.old_seal(SID_OTHER)
        safe_io.ensure_dir(paths.session_dir(self.deps, new_sid(221)), self.roots)
        os.makedirs(paths.seal_path(self.deps, new_sid(221)))
        self.age(paths.seal_path(self.deps, new_sid(221)))
        rc, out, err = self.start(new_sid(222), extra={"source": "startup"})
        self.assertEqual((rc, err), (0, ""))
        message = json.loads(out)["systemMessage"]
        self.assertEqual(message, self.notice(2))
        for word in ('"', "\\"):
            self.assertNotIn(word, message)
        self.assertFalse(any(ord(ch) < 0x20 for ch in message))
        # 基準のファイル（時刻を比べるために作る一時のファイル）を残さない
        self.assertEqual(self.refs_left(), [])
        # 知らせるのは startup だけ
        for index, source in enumerate(("clear", "resume", "compact", "brandnew")):
            with self.subTest(source=source):
                rc, out, _err = self.start(new_sid(230 + index), cwd=self.work_b, extra={"source": source})
                self.assertEqual((rc, out), (0, ""))

    def test_counts_only_long_idle_seals(self):
        # 数えないもの: 置いたばかりの封印・会話の記録が 8 時間の内に更新されたセッション（CLAUDE_CONFIG_DIR の下の記録も見る）・診断区間の印の
        # あるセッション・/clear の続きのセッションの封印がある前のセッション。数えるもの: 8 時間より前の封印で、会話の記録が見つからないもの・
        # 会話の記録の最後の更新も 8 時間より前のもの・続きのセッション（自分は古い封印）
        counted = []
        idle = new_sid(260)
        self.old_seal(idle)
        counted.append(idle)
        old_talk = new_sid(261)
        self.old_seal(old_talk)
        self.talk(old_talk, seconds=9 * 3600)
        counted.append(old_talk)
        fresh = new_sid(262)
        window.create_seal(self.deps, fresh, RUN)
        talking = new_sid(263)
        self.old_seal(talking)
        self.talk(talking)
        in_window = new_sid(264)
        self.old_seal(in_window)
        self.make_window(in_window, 0)
        before = new_sid(265)
        self.old_seal(before)
        after = new_sid(266)
        self.carried_seal(after, before)
        counted.append(after)
        # CLAUDE_CONFIG_DIR は、ホームの下の場所だけを使う
        config = os.path.join(self.home_dir, ".claude-elsewhere")
        talking_elsewhere = new_sid(267)
        self.old_seal(talking_elsewhere)
        self.talk(talking_elsewhere, root=config)
        # 確かめられないものは数えない: リンク（Windows は junction）のセッションのフォルダ・会話の記録が通常のファイルでない（フォルダ）
        linked_place = os.path.join(self.tmp, "linked-session")
        os.makedirs(linked_place)
        self.write_text(os.path.join(linked_place, "seal.json"), '{"run_id":"%s"}\n' % RUN)
        self.age(os.path.join(linked_place, "seal.json"))
        self.link_dir(linked_place, paths.session_dir(self.deps, new_sid(270)))
        odd_talk = new_sid(271)
        self.old_seal(odd_talk)
        os.makedirs(os.path.join(self.home_dir, ".claude", "projects", "C--x-proj", odd_talk + ".jsonl"))
        rc, out, err = self.start(new_sid(268), extra={"source": "startup"}, env_extra={"CLAUDE_CONFIG_DIR": config})
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(json.loads(out)["systemMessage"], self.notice(len(counted)))
        # CLAUDE_CONFIG_DIR が無ければ、その下の会話の記録は見ない（ホームの下だけ）
        rc, out, _err = self.start(new_sid(269), extra={"source": "startup"})
        self.assertEqual(json.loads(out)["systemMessage"], self.notice(len(counted) + 1))
        self.assertEqual(self.refs_left(), [])

    def test_unverifiable_places_count_nothing(self):
        # 会話の記録の場所を確かめられないときは、どの封印も数えない（B01 の表示と同じ）: CLAUDE_CONFIG_DIR が絶対パスでない・区切り 2 つで始まる
        # ネットワークの場所・NT の名前空間の接頭辞・. と .. を字句どおりに解くと /net（自動マウントの場所）に入る綴り・Windows の区切り 1 つで
        # 始まる綴り（MSYS と Claude Code で読む場所が違う）・Windows でない OS のドライブ文字の綴り（相対）・ホームの外の場所・ホームの後ろに
        # . か .. がある綴り・ホームから下の途中にリンク（Windows は junction）がある場所。どれもその場所とリンクの先に触れない。projects の下に
        # リンクのフォルダがあるときも数えない。空の CLAUDE_CONFIG_DIR は無いのと同じ。ホームの下の無い場所は、会話の記録が無い場所として数える
        self.old_seal(SID_OTHER)
        outside = os.path.join(self.tmp, "config-outside")
        os.makedirs(os.path.join(outside, "projects"))
        os.makedirs(os.path.join(self.home_dir, "cfg-parent", "cfg"))
        elsewhere = os.path.join(self.tmp, "linked-parent")
        os.makedirs(os.path.join(elsewhere, "cfg", "projects"))
        self.link_dir(elsewhere, os.path.join(self.home_dir, "cfg-link"))
        started = time.monotonic()
        rows = [("relative", "rel/config"), ("network", "//nohost.invalid/share/config"), ("unc", "\\\\nohost.invalid\\share"),
                ("nt-namespace", "\\??\\C:\\config-elsewhere"), ("automount", "/net/nohost.invalid/config"),
                ("automount-dots", "/tmp/../NET/nohost.invalid/config"), ("outside-home", outside),
                ("dot", os.path.join(self.home_dir, ".", "cfg-parent", "cfg")),
                ("dot-dot", os.path.join(self.home_dir, "cfg-parent", "..", "cfg-parent", "cfg")),
                ("link-in-the-middle", os.path.join(self.home_dir, "cfg-link", "cfg"))]
        rows.append(("root-without-drive", "/config-elsewhere") if WINDOWS else ("drive-on-posix", "C:/config-elsewhere"))
        for name, value in rows:
            with self.subTest(row=name):
                rc, out, err = self.start(new_sid(275), extra={"source": "startup"}, env_extra={"CLAUDE_CONFIG_DIR": value})
                self.assertEqual((rc, out, err), (0, "", ""))
        self.assertLess(time.monotonic() - started, 20)
        for name, value in (("empty", ""), ("home-below", os.path.join(self.home_dir, "cfg-parent", "cfg")),
                            ("missing-below-home", os.path.join(self.home_dir, "no-such-place", "cfg"))):
            with self.subTest(row=name):
                rc, out, _err = self.start(new_sid(276), extra={"source": "startup"}, env_extra={"CLAUDE_CONFIG_DIR": value})
                self.assertEqual(json.loads(out)["systemMessage"], self.notice(1))
        elsewhere = os.path.join(self.tmp, "projects-elsewhere")
        os.makedirs(elsewhere)
        os.makedirs(os.path.join(self.home_dir, ".claude", "projects"), exist_ok=True)
        self.link_dir(elsewhere, os.path.join(self.home_dir, ".claude", "projects", "C--linked"))
        rc, out, err = self.start(new_sid(277), extra={"source": "startup"})
        self.assertEqual((rc, out, err), (0, "", ""))
        # release の一覧では、確かめられないことを手がかりとして出し、session_id の先頭 8 文字を求める
        rc, out, _err = self.release("yes\n", tty=True)
        self.assertIn("手がかり: 会話の記録を確かめられません", out)
        self.assertIn("外した封印: 0 件", out)
        self.assertEqual(self.refs_left(), [])

    def test_unsafe_place_falls_back_to_the_document(self):
        # プラグインの場所に、JSON の文字列と単一引用符の中に入れられない文字があれば、命令の代わりに手順の文書を示す（プラグインの写しを、その名前の
        # フォルダに置いて起こす。" は Windows のフォルダの名前に使えない。\ を含む場所の ES モジュールは Node.js が読めないので、入口が起きない）
        self.old_seal(SID_OTHER)
        for index, name in enumerate(["it's"] + ([] if WINDOWS else ['a"b'])):
            with self.subTest(name=name):
                place = os.path.join(self.tmp, name)
                for part in ("hooks", "scripts/hooks", "scripts/_shared/launch", "references/safety"):
                    shutil.copytree(os.path.join(PLUGIN, *part.split("/")), os.path.join(place, *part.split("/")))
                argv = hook_testlib.hook_argv("SessionStart")
                argv[1] = os.path.join(place, "scripts", "hooks", "tests", "drive.mjs")
                rc, out, _err = run_hook("SessionStart", session_input(new_sid(278 + index), "SessionStart", {"source": "startup"}), self.home_dir, argv=argv)
                self.assertEqual(rc, 0)
                message = json.loads(out)["systemMessage"]
                self.assertNotIn("release", message)
                self.assertIn("references/ops/incident.md の 4 章の手順で", message)


class SameSessionStart(LeftoverBase):
    """同じ session_id の終わったセッションの封印（sealed-ended）は、SessionStart の source によらず戻す（startup と clear も。版の更新などで
    再開がその種類で来ても、封印なしで再開しない）。再開した印は、source によらず、control か sealed-ended に自分の封印があれば戻す前に置く
    （control に封印を残した /clear の前のセッションが startup か clear と報告される再開で開いても、後継の end がその封印を移さない。
    ClearResumed.test_marker_sources）。新しいセッション（別の session_id）には戻さず、印もフォルダも作らない。/clear の後の新しいセッションの
    持ち越した封印には、印を置かない（印 → 戻す → 持ち越しの順で、印を見る時点では持ち越しの封印がまだ無い）。startup で戻せなかったときは、
    戻せなかった旨の 1 行だけを出し、残った封印の知らせと重ねない（SessionStart の出力は 1 行）"""

    def finish(self, sid):
        """clear でない終わり方の SessionEnd"""
        return self.end(sid, extra={"reason": "prompt_input_exit"})

    def resumed(self, sid):
        return os.path.join(paths.session_dir(self.deps, sid), "resumed")

    def failed_line(self):
        """戻せなかったときの 1 行（systemMessage）"""
        return json.dumps({"systemMessage": seal_text("failed")}, ensure_ascii=False, separators=(",", ":")) + "\n"

    def notice_line(self, count):
        return json.dumps({"systemMessage": self.notice(count)}, ensure_ascii=False, separators=(",", ":")) + "\n"

    def test_startup_and_clear_restore_the_same_session(self):
        for index, source in enumerate(("startup", "clear")):
            with self.subTest(source=source):
                for folder in (paths.control_dir(self.deps), paths.sealed_ended_dir(self.deps), os.path.join(self.home, "clear-handoff")):
                    shutil.rmtree(folder, ignore_errors=True)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.finish(SID), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                # 新しいセッション（別の session_id）は戻さず、自分も封印しない（control の下にフォルダも作らない）
                other = new_sid(380 + index)
                self.assertEqual(self.start(other, extra={"source": source}), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, other))
                self.assertFalse(os.path.lexists(paths.session_dir(self.deps, other)))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
                self.assertEqual(self.pre(SID, self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
                # 同じ session_id は、再開した印を置いてから戻す（知らせは出さない）
                self.assertEqual(self.start(SID, extra={"source": source}), (0, "", ""))
                self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
                self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
                self.assertTrue(os.path.isfile(self.resumed(SID)))
                self.assert_seal_denied(self.pre(SID, self.work_a, "Bash", {"command": "ls"}, agent=False))
                # もう一度終えると、また移して印を外す
                self.assertEqual(self.finish(SID), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertFalse(os.path.lexists(self.resumed(SID)))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))

    def test_startup_failure_is_the_only_line(self):
        # ほかのセッションの残った封印（知らせが数える形）があっても、戻せなかった startup は戻せなかった旨の 1 行だけを出す
        self.old_seal(SID_OTHER)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        os.makedirs(paths.sealed_ended_path(self.deps, SID))
        rc, out, err = self.start(SID, extra={"source": "startup"})
        self.assertEqual((rc, out), (0, self.failed_line()))
        self.assertIn("封印を戻せませんでした", err)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertEqual(self.refs_left(), [])
        # 戻せる形なら、戻してから知らせの 1 行だけを出す（自分の封印は数えない）
        os.rmdir(paths.sealed_ended_path(self.deps, SID))
        window.create_seal(self.deps, SID, RUN)
        os.replace(paths.seal_path(self.deps, SID), paths.sealed_ended_path(self.deps, SID))
        rc, out, err = self.start(SID, extra={"source": "startup"})
        self.assertEqual((rc, out, err), (0, self.notice_line(1), ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(self.refs_left(), [])

    def clean(self):
        for folder in (paths.control_dir(self.deps), paths.sealed_ended_dir(self.deps), os.path.join(self.home, "clear-handoff")):
            shutil.rmtree(folder, ignore_errors=True)

    def test_carry_source_reopened_as_startup_keeps_its_seal(self):
        # /clear の前のセッション A（封印は control に残り、/clear の後の B が carried_from=A の封印を持つ）が、startup か clear と報告される
        # 再開で開いても、再開した印が置かれ、B が終わっても A の封印は control に残る（A の道具の呼び出しは封印で止まる）。A 自身の終わりで
        # 封印が移り、印が外れる
        for index, source in enumerate(("startup", "clear")):
            with self.subTest(source=source):
                self.clean()
                successor = new_sid(390 + index)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(SID), (0, "", ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                rc, out, err = self.start(successor)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out, sid=successor)
                self.assertEqual(self.start(SID, extra={"source": source}), (0, "", ""))
                self.assertTrue(os.path.isfile(self.resumed(SID)))
                self.assertEqual(self.finish(successor), (0, "", ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
                self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, successor)))
                self.assert_seal_denied(self.pre(SID, self.work_a, "Bash", {"command": "ls"}, agent=False))
                self.assertEqual(self.finish(SID), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertFalse(os.path.lexists(self.resumed(SID)))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))

    def test_clear_successor_is_not_marked(self):
        # /clear の後の新しいセッション B の持ち越した封印には、再開した印を置かない（印 → 戻す → 持ち越しの順で、印を見る時点では B の封印が
        # まだ無い）。SessionEnd が先の順と SessionStart が先の順の両方。B が終わると、A の封印も今までどおり移る
        for order in ("end-first", "start-first"):
            with self.subTest(order=order):
                self.clean()
                window.create_seal(self.deps, SID, RUN)
                if order == "end-first":
                    self.assertEqual(self.end(SID), (0, "", ""))
                    rc, out, err = self.start(NEW_SID)
                    self.assertEqual((rc, err), (0, ""))
                    self.assert_carried(out)
                else:
                    self.assertEqual(self.start(NEW_SID), (0, "", ""))
                    self.assertEqual(self.end(SID), (0, "", ""))
                    self.assert_carried("", message=False)
                self.assertFalse(os.path.lexists(self.resumed(NEW_SID)))
                self.assertFalse(os.path.lexists(self.resumed(SID)))
                self.assertEqual(self.finish(NEW_SID), (0, "", ""))
                for sid in (SID, NEW_SID):
                    self.assertFalse(window.is_sealed(self.deps, sid))
                    self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, sid)))

    def test_marked_clear_successor_is_harmless(self):
        # 持ち越しの封印のある B に SessionStart（clear）がもう一度来ると、B に印が付く（自分の封印があるため）。印は B 自身の SessionEnd が
        # 外し、B の終わりは今までどおり A の封印も移す（B の印は、A の封印の片付けを止めない）
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(SID), (0, "", ""))
        rc, out, err = self.start(NEW_SID)
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        rc, out, err = self.start(NEW_SID)
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        self.assertTrue(os.path.isfile(self.resumed(NEW_SID)))
        self.assertEqual(self.finish(NEW_SID), (0, "", ""))
        self.assertFalse(os.path.lexists(self.resumed(NEW_SID)))
        for sid in (SID, NEW_SID):
            self.assertFalse(window.is_sealed(self.deps, sid))
            self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, sid)))


class LeftoverRelease(LeftoverBase):
    """残った封印を外す利用者の命令（seal.sh release）: 一覧（開いたままのセッションの手がかりつき）を見せ、端末で確かめの入力を受けた封印だけを
    SessionEnd と同じ扱い（sealed-ended へ移す。再開したセッションには掛け直される）にし、外した事実を sealed-ended/released/ に残す。手がかりの
    無い封印は yes、手がかりのある封印は session_id の先頭 8 文字を求める。端末でない起動・Claude Code の中からの起動は、一覧を出さず、残った
    封印の件数と案内だけを出して封印を外さない（終了コード 2。判定を変えない古い記録の片づけは先に行う）"""

    TARGET = "C:/customer-site/target-repo"

    def test_needs_a_terminal_and_does_not_list(self):
        window.create_seal(self.deps, SID_OTHER, RUN)
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
        self.write_text(paths.state_json_path(self.deps, RUN),
                        json.dumps({"run_id": RUN, "target_realpath": self.TARGET}, sort_keys=True, separators=(",", ":")) + "\n")
        hidden = (SID_OTHER, SID_OTHER[:8], RUN, "target-repo", "作業フォルダ", "対象:", "外しますか", "何も変えていません")
        rc, out, err = self.release("yes\n")
        self.assertEqual((rc, err), (2, ""))
        for words in ("残った封印: 1 件（一覧は出しません）", "標準入力と標準出力が端末でないので、一覧を出さず、確かめの入力も受け付けません",
                      "Claude Code の外の端末（Windows は Git Bash の端末）で打ってください", "封印は外していません"):
            self.assertIn(words, out)
        for words in hidden:
            self.assertNotIn(words, out)
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID_OTHER)))
        # Claude Code の中からの起動（CLAUDECODE がある）も、端末の確かめによらず一覧を出さず、受け付けない（その名前と、外の端末で打つことを示す）
        rc, out, _err = self.release("yes\n", tty=True, env_extra={"CLAUDECODE": "1"})
        self.assertEqual(rc, 2)
        self.assertIn("残った封印: 1 件（一覧は出しません）", out)
        self.assertIn("環境変数 CLAUDECODE があります", out)
        self.assertIn("Claude Code の外の端末（Windows は Git Bash の端末）で打ってください", out)
        for words in hidden:
            self.assertNotIn(words, out)
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        self.assertEqual(self.refs_left(), [])
        # 対照: 端末の確かめを通した起動では一覧を出す（ここでは外さない）
        rc, out, _err = self.release("no\n", tty=True)
        self.assertEqual(rc, 0)
        for words in ("session_id: " + SID_OTHER, "実行の ID: " + RUN, "封印を置いた時刻（UTC）: ", "外せます", "対象: " + self.TARGET):
            self.assertIn(words, out)
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))

    def test_missing_talk_is_a_clue(self):
        # 会話の記録が見つからない封印は、開いたままのセッションかもしれない（打った端末の CLAUDE_CONFIG_DIR が Claude Code を起こしたときと
        # 違うと見つからない）ので、yes でなく session_id の先頭 8 文字で外す。表示に、Claude Code を起こしたときと同じ CLAUDE_CONFIG_DIR で
        # 打つことを添える
        self.old_seal(SID_OTHER)
        rc, out, err = self.release("yes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("手がかり: 会話の記録が見つかりません（開いたままのセッションかもしれません。", out)
        self.assertIn("Claude Code を起こしたときと同じ CLAUDE_CONFIG_DIR で打ってください", out)
        self.assertIn("外すときは session_id の先頭 8 文字を入力して Enter", out)
        self.assertIn("外した封印: 0 件", out)
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        # 同じ CLAUDE_CONFIG_DIR（ホームの下）で打てば、その下の会話の記録（8 時間より前の更新）が見つかり、手がかりにならない（yes で外す）
        config = os.path.join(self.home_dir, ".claude-elsewhere")
        self.talk(SID_OTHER, seconds=9 * 3600, root=config)
        rc, out, err = self.release("yes\n", tty=True, env_extra={"CLAUDE_CONFIG_DIR": config})
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("会話の記録: 最後の更新から 8 時間が過ぎています", out)
        self.assertIn("外した封印: 1 件", out)
        self.assertFalse(window.is_sealed(self.deps, SID_OTHER))
        self.assertEqual(self.refs_left(), [])

    def test_confirms_each_seal_and_resume_reseals(self):
        self.old_seal(SID)
        self.old_seal(SID_OTHER, RUN2)
        # SID_OTHER は会話の記録の最後の更新も 8 時間より前（手がかりの無い封印）
        self.talk(SID_OTHER, seconds=9 * 3600)
        # SID は再開した印のあるセッション（手がかり）なので、yes でなく session_id の先頭 8 文字で外す
        self.write_text(os.path.join(paths.session_dir(self.deps, SID), "resumed"), '{"epoch":1,"schema":"bb.seal-resumed/1"}\n')
        rc, out, err = self.release("%s\nno\n" % SID[:8], tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("手がかり: 再開した印があります", out)
        self.assertIn("外すときは session_id の先頭 8 文字を入力して Enter", out)
        self.assertIn("外した封印: 1 件", out)
        self.assertIn("外しませんでした", out)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(os.path.join(paths.session_dir(self.deps, SID), "resumed")))
        self.assertEqual(window.read_seal(self.deps, SID_OTHER)[0]["run_id"], RUN2)
        with open(paths.sealed_ended_path(self.deps, SID), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_id"], RUN)
        # 外した封印のセッションを再開すると、封印が掛け直される
        rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual((rc, out), (0, ""))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], RUN)
        # 手がかりの無い封印は yes だけで外す。yes のほか（空・Yes・y・session_id の先頭）は外さない
        for answer in ("\n", "Yes\n", "y\n", "", SID_OTHER[:8] + "\n"):
            with self.subTest(answer=answer):
                self.assertEqual(self.release(answer, tty=True)[0], 0)
                self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        self.assertEqual(self.refs_left(), [])

    def test_clues_need_the_session_prefix(self):
        # 開いたままのセッションの手がかり（置いてから 8 時間の内の封印・8 時間の内に更新された会話の記録）のある封印は、yes では外さず、
        # session_id の先頭 8 文字（表示の綴り）で外す
        window.create_seal(self.deps, SID, RUN)
        self.old_seal(SID_OTHER, RUN2)
        self.talk(SID_OTHER)
        rc, out, err = self.release("yes\nyes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("手がかり: 封印を置いてから 8 時間が過ぎていません", out)
        self.assertIn("手がかり: 会話の記録が 8 時間の内に更新されています", out)
        self.assertIn("外した封印: 0 件", out)
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        rc, out, err = self.release("%s\n%s\n" % (SID[:8], SID_OTHER[:8]), tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("外した封印: 2 件", out)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertFalse(window.is_sealed(self.deps, SID_OTHER))
        # 8 時間より前の会話の記録は手がかりにしない（表示だけ）
        self.old_seal(new_sid(250))
        self.talk(new_sid(250), seconds=9 * 3600)
        rc, out, _err = self.release("yes\n", tty=True)
        self.assertIn("会話の記録: 最後の更新から 8 時間が過ぎています", out)
        self.assertIn("外した封印: 1 件", out)

    def test_predecessor_waits_for_its_successor(self):
        # /clear の続きのセッション（後）の封印が control にある前のセッションの封印は、単独では聞かない。続きのセッションの封印を同じ実行の中で
        # 外したときだけ、後から聞く
        before = new_sid(270)
        after = new_sid(271)
        self.old_seal(before)
        self.carried_seal(after, before)
        # どちらも会話の記録の最後の更新が 8 時間より前（手がかりの無い封印。yes で外す）
        for sid in (before, after):
            self.talk(sid, seconds=9 * 3600)
        rc, out, err = self.release("no\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("手がかり: /clear の続きのセッション（session_id: %s）の封印が残っています" % after, out)
        self.assertEqual(out.count("の封印を外しますか"), 1)
        self.assertIn("%s の封印を外しますか" % after, out)
        self.assertIn("%s の封印は、/clear の続きのセッションの封印が残っているので外しませんでした" % before, out)
        self.assertTrue(window.is_sealed(self.deps, before))
        rc, out, err = self.release("yes\nyes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertLess(out.index("%s の封印を外しますか" % after), out.index("%s の封印を外しますか" % before))
        self.assertIn("外した封印: 2 件", out)
        self.assertFalse(window.is_sealed(self.deps, before))
        self.assertFalse(window.is_sealed(self.deps, after))

    def test_released_fact_is_recorded(self):
        # 外した事実を sealed-ended/released/<sid>.<時刻>.<PID>.<通し番号>.json に 1 行の JSON で残す（登録の目印 sealed-ended/*.json に
        # 当たらない置き場所）。壊れた封印も kind が broken の行を残す
        self.old_seal(SID)
        safe_io.ensure_dir(paths.session_dir(self.deps, SID_OTHER), self.roots)
        os.makedirs(paths.seal_path(self.deps, SID_OTHER))
        self.age(paths.seal_path(self.deps, SID_OTHER))
        for sid in (SID, SID_OTHER):
            self.talk(sid, seconds=9 * 3600)
        before = int(time.time())
        rc, out, err = self.release("yes\nyes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("外した事実を sealed-ended/released/ に残しました", out)
        folder = os.path.join(paths.sealed_ended_dir(self.deps), "released")
        records = {}
        for name in os.listdir(folder):
            self.assertTrue(name.endswith(".json"), name)
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertEqual(text.count("\n"), 1)
            record = json.loads(text)
            records[record["session_id"]] = record
            self.assertTrue(name.startswith(record["session_id"] + "."))
        self.assertEqual(sorted(records), sorted([SID, SID_OTHER]))
        self.assertEqual((records[SID]["kind"], records[SID]["run_id"], records[SID]["schema"]), ("ok", RUN, "bb.seal-released/1"))
        self.assertEqual((records[SID_OTHER]["kind"], records[SID_OTHER]["run_id"]), ("broken", None))
        stamp = datetime.strptime(records[SID]["at"], "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc).timestamp()
        self.assertLess(abs(stamp - before), 60)

    def test_sessions_with_a_window_are_not_released(self):
        window.create_seal(self.deps, SID_OTHER, RUN)
        self.make_window(SID_OTHER, 0)
        rc, out, err = self.release("yes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("診断区間の印があるので外しません", out)
        self.assertIn("外せる封印はありません", out)
        self.assertNotIn("外しますか", out)
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))

    def test_window_started_after_listing_is_not_released(self):
        # 一覧を出した後（yes を待つ間）に、そのセッションが診断区間を始めていたら外さない（外す直前に印を見直す。seal_release_one）
        window.create_seal(self.deps, SID_OTHER, RUN)
        self.make_window(SID_OTHER, 0)
        env = hook_testlib.hook_env(self.home_dir, SEAL_SH_PATH=self.SEAL_SH, BASE=safe_io.to_slash(self.home),
                                    D=safe_io.to_slash(paths.session_dir(self.deps, SID_OTHER)))
        script = 'source "$SEAL_SH_PATH" --source-only || exit 3\nSEAL_BASE=$BASE\nseal_release_one "$D" ok\necho "rc=$?"\n'
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=60)
        self.assertEqual(done.stdout, "rc=1\n")
        self.assertTrue(window.is_sealed(self.deps, SID_OTHER))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID_OTHER)))

    def test_broken_seals_are_set_aside_and_reseal(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.write_text(os.path.join(outside, "seal.json"), '{"run_id":"%s"}\n' % RUN)
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        linked = new_sid(240)
        self.link_dir(outside, paths.session_dir(self.deps, linked))
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        os.makedirs(paths.seal_path(self.deps, SID))
        foreign = new_sid(241)
        window.create_seal(self.deps, SID_OTHER, RUN2)
        safe_io.ensure_dir(paths.session_dir(self.deps, foreign), self.roots)
        shutil.copy(paths.seal_path(self.deps, SID_OTHER), paths.seal_path(self.deps, foreign))
        os.remove(paths.seal_path(self.deps, SID_OTHER))
        # どれも 8 時間より前に置いた形。リンクのセッションのフォルダ（linked）は確かめられない手がかりがあるので、session_id の先頭 8 文字で外し、
        # ほか（SID・foreign。会話の記録の最後の更新も 8 時間より前）は yes で外す（一覧は名前の順: SID・linked・foreign）
        for path in (os.path.join(outside, "seal.json"), paths.seal_path(self.deps, SID), paths.seal_path(self.deps, foreign)):
            self.age(path)
        for sid in (SID, foreign):
            self.talk(sid, seconds=9 * 3600)
        rc, out, err = self.release("yes\n%s\nyes\n" % linked[:8], tty=True)
        self.assertIn("手がかり: セッションのフォルダか封印がリンクです", out)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("外した封印: 3 件", out)
        self.assertIn("壊れた封印です", out)
        broken = sorted(os.listdir(os.path.join(paths.sealed_ended_dir(self.deps), "broken")))
        self.assertEqual(sorted(name.split(".")[0] + "." + name.split(".")[1] for name in broken), sorted([SID + ".seal", foreign + ".seal", linked + ".dir"]))
        for name in broken:
            if name.startswith(linked):
                self.links.append(os.path.join(paths.sealed_ended_dir(self.deps), "broken", name))
        # リンクの先には触れない
        self.assertTrue(os.path.isfile(os.path.join(outside, "seal.json")))
        for sid in (SID, foreign, linked):
            with self.subTest(sid=sid):
                self.assertFalse(os.path.lexists(paths.seal_path(self.deps, sid)))
                with open(paths.sealed_ended_path(self.deps, sid), encoding="utf-8") as handle:
                    record = json.load(handle)
                self.assertEqual((record["session_id"], record["run_id"]), (sid, UNKNOWN_RUN))
        # 再開すると、実行の分からない封印が掛け直される（封印のモード）
        self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual(window.read_seal(self.deps, SID)[0]["run_id"], UNKNOWN_RUN)

    def test_old_destination_is_set_aside(self):
        self.old_seal(SID)
        self.talk(SID, seconds=9 * 3600)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        self.write_text(paths.sealed_ended_path(self.deps, SID), '{"created_at":"2026-01-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' % (RUN2, SID))
        rc, out, err = self.release("yes\n", tty=True)
        self.assertEqual((rc, err), (0, ""))
        with open(paths.sealed_ended_path(self.deps, SID), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_id"], RUN)
        broken = os.listdir(os.path.join(paths.sealed_ended_dir(self.deps), "broken"))
        self.assertEqual([name.split(".")[1] for name in broken], ["prev"])

    def test_linked_places_are_refused(self):
        outside = os.path.join(self.tmp, "outside-control")
        os.makedirs(os.path.join(outside, SID_OTHER))
        self.write_text(os.path.join(outside, SID_OTHER, "seal.json"), '{"run_id":"%s"}\n' % RUN)
        self.link_dir(outside, paths.control_dir(self.deps))
        rc, out, err = self.release("yes\n", tty=True)
        self.assertEqual(rc, 1)
        self.assertIn("リンクかフォルダでない", err)
        self.assertTrue(os.path.isfile(os.path.join(outside, SID_OTHER, "seal.json")))
        self.assertFalse(os.path.lexists(paths.sealed_ended_dir(self.deps)))

    def test_tidies_first_and_reports(self):
        expired = self.make_window(SID_OTHER, -7200)
        pending = self.make_pending("9" * 64, -10)
        rc, out, err = self.release()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("片づけた記録: 期限切れの診断区間の印 1 件・期限切れの pending 1 件", out)
        self.assertIn("残った封印はありません", out)
        self.assertIn("残っている記録はありません", out)
        self.assertFalse(os.path.lexists(expired))
        self.assertFalse(os.path.lexists(pending))
        # 記録が無ければ、そう言って 0
        shutil.rmtree(self.home)
        rc, out, _err = self.release()
        self.assertEqual(rc, 0)
        self.assertIn("封印の記録はありません", out)

    def test_values_shown_are_safe(self):
        # 端末に出す値の制御文字（C0・DEL・UTF-8 の C1）は ? にする（端末の制御の列を出さない）
        env = hook_testlib.hook_env(self.home_dir, SEAL_SH_PATH=self.SEAL_SH)
        script = ('source "$SEAL_SH_PATH" --source-only || exit 3\nLC_ALL=C\n'
                  "seal_show $'a\\033[31mb\\177c\\302\\233d\\n'\nprintf '%s|' \"$SEAL_SHOWN\"\nseal_show '日本語の対象'\nprintf '%s|' \"$SEAL_SHOWN\"\n")
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=60)
        self.assertEqual(done.stdout, "a?[31mb?c?d?|日本語の対象|")


class CriticalFirst(LeftoverBase):
    """要の動き（SessionStart の再開した印と封印を戻す扱い・/clear の持ち越し、/clear の end の ended の記録）は、片づけと知らせより前に行い、
    フックは対象の場所（診断区間の印と state.json の target_realpath）を開かない。つながらないネットワークの場所を開いてフックが待ち、取り消されて
    封印が掛からない形（止めない側）にしない。共通処理が触れた場所の記録（hooks/tests/swap.mjs の log）で確かめる"""

    TARGET = "net-target-x33"

    def assert_untouched(self, rows, place):
        """共通処理が place を含む場所に触れていない"""
        self.assertTrue(rows)
        self.assertEqual([row for row in rows if place.lower() in row[2].lower()], [])

    def place_targets(self):
        """ほかのセッションの診断区間の印（期限の内と期限切れ）と、自分の封印の実行の state.json に、対象の実体パスを書く"""
        target = os.path.join(self.tmp, self.TARGET)
        os.makedirs(os.path.join(target, "bin"))
        for sid, delta in ((new_sid(280), 0), (new_sid(281), -7200)):
            marker = self.make_window(sid, delta)
            with open(marker, encoding="utf-8") as handle:
                data = json.load(handle)
            data["target_realpath"] = safe_io.to_slash(target)
            self.write_text(marker, json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n")
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
        self.write_text(paths.state_json_path(self.deps, RUN),
                        json.dumps({"run_id": RUN, "target_realpath": safe_io.to_slash(target)}, sort_keys=True, separators=(",", ":")) + "\n")
        return target

    def test_restore_comes_before_tidy(self):
        # 片づけ（ほかのセッションの期限切れの印を動かす）より前に、再開した印と封印は control に戻っている
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(extra={"reason": "prompt_input_exit"}), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.make_window(SID_OTHER, -7200)
        _result, rows = self.logged(lambda files: self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}), files=files), WRITES)
        order = [path for _name, _done, path in rows]
        tidied = min(index for index, path in enumerate(order) if path.startswith("control/%s/" % SID_OTHER))
        self.assertLess(order.index("control/%s/resumed" % SID), tidied)
        self.assertLess(order.index("control/%s/seal.json" % SID), tidied)

    def test_carry_comes_before_tidy(self):
        # /clear の後の新しいセッションの持ち越しも、片づけより前に封印を作る
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(), (0, "", ""))
        self.make_window(SID_OTHER, -7200)
        _result, rows = self.logged(lambda files: self.start(files=files), WRITES)
        order = [path for _name, _done, path in rows]
        self.assertLess(order.index("control/%s/seal.json" % NEW_SID), min(index for index, path in enumerate(order) if path.startswith("control/%s/" % SID_OTHER)))

    def test_targets_are_not_opened(self):
        # /clear の end の ended の記録、SessionEnd の封印の移し、SessionStart の resume の掛け直しと startup の知らせは、対象の場所を開かない
        target = self.place_targets()
        window.create_seal(self.deps, SID, RUN)
        texts = (("SessionEnd", clear_input(SID, "SessionEnd", self.work_a)),
                 ("SessionEnd", clear_input(SID, "SessionEnd", self.work_a, {"reason": "prompt_input_exit"})),
                 ("SessionStart", session_input(SID, "SessionStart", {"source": "resume"})),
                 ("SessionStart", session_input(new_sid(282), "SessionStart", {"source": "startup"})))
        for index, (event, text) in enumerate(texts):
            with self.subTest(event=event, index=index):
                (rc, _out, err), rows = self.logged(lambda files: self.run_hook(event, text, files=files))
                self.assertEqual((rc, err), (0, ""))
                self.assert_untouched(rows, self.TARGET)
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.isdir(target))

    def test_release_does_not_enter_targets(self):
        # 対象の場所への cd を遅い関数に差し替えても、seal.sh release はその場所へ cd せずに一覧を出す（端末の確かめを通した形。確かめの入力は空なので
        # 外さない）
        target = self.place_targets()
        window.create_seal(self.deps, SID, RUN)
        cd_log = os.path.join(self.tmp, "cd-into-target.log")
        slow = 'cd() { case "$*" in *%s*) printf "%%s\\n" "$*" >>"$CD_LOG"; command -p sleep 5 ;; esac; builtin cd "$@"; }' % self.TARGET
        script = 'source "$SEAL_SH_PATH" --source-only || exit 3\n%s\nseal_tty_ok() { [ -z "${CLAUDECODE:-}" ]; }\nseal_main release\n' % slow
        done = subprocess.run([BASH, "-c", script], env=hook_testlib.hook_env(self.home_dir, SEAL_SH_PATH=self.SEAL_SH, CD_LOG=safe_io.to_slash(cd_log)),
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60, cwd=self.work_b)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("対象: " + safe_io.to_slash(target), done.stdout)
        self.assertIn("外した封印: 0 件", done.stdout)
        self.assertFalse(os.path.exists(cd_log))

    def own_input(self, sid, tool, tool_input, agent=False):
        """入力の cwd がそのセッション自身の作業フォルダ（work_a）の PreToolUse の入力（agent が真ならサブエージェントの呼び出し）"""
        data = {"session_id": sid, "transcript_path": transcript(sid, project_name(self.work_a)), "cwd": self.work_a, "permission_mode": "default"}
        if agent:
            data.update(SUBAGENT)
        data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"})
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    def test_own_place_is_not_opened_before_python(self):
        # そのセッション自身の作業フォルダ（CLAUDE_PROJECT_DIR・入力の cwd。ふつうは対象そのもの）も、python を起こす直前まで開かない: /clear の end の
        # ended の記録と start の持ち越し、/clear の持ち越しの段・封印のモードの判定・片づけ・診断区間の中の高速経路と、python を起こす前の止め
        own = self.work_a
        env_extra = {"CLAUDE_PROJECT_DIR": own}

        def run(event, text):
            result, rows = self.logged(lambda files: self.run_hook(event, text, env_extra=env_extra, files=files))
            self.assert_untouched(rows, os.path.basename(own))
            return result

        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(run("SessionEnd", clear_input(SID, "SessionEnd", own)), (0, "", ""))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        # 持ち越しの封印ができる前の、新しいセッションのサブエージェントの呼び出しを、/clear の持ち越しの記録で止める
        self.assert_clear_denied(run("PreToolUse", self.own_input(NEW_SID, "Read", {"file_path": "C:/x/a.txt"}, agent=True)))
        rc, out, err = run("SessionStart", clear_input(NEW_SID, "SessionStart", own))
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        # 封印のモードの判定（Bash は止め、Read は通す）
        self.assert_seal_denied(run("PreToolUse", self.own_input(NEW_SID, "Bash", {"command": "rm -rf /"})))
        self.assertEqual(run("PreToolUse", self.own_input(NEW_SID, "Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        # 印も封印も無いセッションの片づけ（ほかのセッションの期限切れの印）
        expired = self.make_window(new_sid(283), -7200)
        self.assertEqual(run("PreToolUse", self.own_input(new_sid(284), "Bash", {"command": "ls"})), (0, "", ""))
        self.assertFalse(os.path.lexists(expired))
        # 診断区間の中の高速経路と、記録した python を確かめられない止め（python を起こす前）
        self.make_window(new_sid(285), 0)
        self.assertEqual(run("PreToolUse", self.own_input(new_sid(285), "Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        rc, _out, err = run("PreToolUse", self.own_input(new_sid(285), "Edit", {"file_path": "x"}))
        self.assertEqual(rc, 2)
        self.assertIn("記録した python を確かめられません", err)
        # 対照: 記録が効いていること（canary の段は python を起こすので、PATH の印を確かめるために、その場所を開く）
        config = os.path.join(self.tmp, "pyvenv.cfg")
        self.write_text(config, "home = x\n")
        self.clock.t = float(int(time.time()))
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
        self.write_text(os.path.join(paths.work_dir(self.deps, RUN), "venv.json"), json.dumps({
            "pyvenv_cfg": safe_io.to_slash(config), "pyvenv_cfg_sha256": jsonio.sha256_hex("home = x\n"), "python": safe_io.to_slash(sys.executable), "run_id": RUN,
            "schema": "bb.venv/1"}, separators=(",", ":")) + "\n")
        text = self.own_input(new_sid(286), "Bash", {"command": 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)})
        result, rows = self.logged(lambda files: self.run_hook("PreToolUse", text, env_extra=env_extra, files=files))
        self.assertEqual(result[0], 0)
        self.assertTrue(any(os.path.basename(own) in path for _name, _done, path in rows))

    def test_guard_does_not_open_targets(self):
        # PreToolUse も対象の場所を開かない: 印も封印も無いセッションの片づけ（ほかのセッションの印の対象）と、診断区間の中の自分の印の対象は、
        # 綴りだけで PATH から除く
        target = self.place_targets()
        expired = paths.window_path(self.deps, new_sid(281))
        result, rows = self.logged(lambda files: self.run_hook("PreToolUse", hook_input("Bash", {"command": "ls"}, sid=NEW_SID).decode("utf-8"), files=files))
        self.assertEqual(result, (0, "", ""))
        self.assertFalse(os.path.lexists(expired))
        self.assert_untouched(rows, self.TARGET)
        # 診断区間の中（自分の印の対象）: 記録した python は確かめられないので止めるが、対象の場所は開かない
        live = paths.window_path(self.deps, new_sid(280))
        result, rows = self.logged(lambda files: self.run_hook("PreToolUse", hook_input("Edit", {"file_path": "x"}, sid=new_sid(280)).decode("utf-8"), files=files))
        self.assertEqual(result[0], 2)
        self.assert_untouched(rows, self.TARGET)
        self.assertTrue(os.path.isfile(live))
        self.assertTrue(os.path.isdir(target))


class LeftoverTargets(LeftoverBase):
    """SessionEnd は外の命令を起こさないので、制御面の診断区間の印の対象と、このセッションの封印の実行の state.json の
    対象の下の bin が PATH の先頭にあっても、そこの命令を動かさない（記録の形は変えない。対象の場所へ cd もしない）"""

    def fake_place(self, name):
        place = os.path.join(self.tmp, name)
        folder = os.path.join(place, "bin")
        os.makedirs(folder)
        self.ran = os.path.join(self.tmp, "fake-ran.txt")
        for command in ("mv", "mkdir", "rm", "date"):
            path = os.path.join(folder, command)
            self.write_text(path, '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 0\n' % (command, safe_io.to_slash(self.ran)))
            os.chmod(path, 0o755)
        return place, folder

    def test_end_excludes_targets(self):
        real_path = envpolicy.get("PATH") or ""
        for row in ("marker", "state"):
            with self.subTest(row=row):
                shutil.rmtree(self.home, ignore_errors=True)
                safe_io.ensure_dir(self.home, self.roots)
                place, folder = self.fake_place("target-" + row)
                window.create_seal(self.deps, SID, RUN)
                if row == "marker":
                    self.make_window(SID, 0)
                    marker = paths.window_path(self.deps, SID)
                    with open(marker, encoding="utf-8") as handle:
                        data = json.load(handle)
                    data["target_realpath"] = safe_io.to_slash(place)
                    self.write_text(marker, json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n")
                else:
                    # state.json は正規化 JSON（鍵の順・区切りの空白なし）。対象の欄は steps の後ろにある
                    safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
                    state = {"run_id": RUN, "steps": [{"cmd": "x"}] * 50, "target_realpath": safe_io.to_slash(place)}
                    self.write_text(paths.state_json_path(self.deps, RUN), json.dumps(state, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n")
                env_extra = {"PATH": os.pathsep.join([safe_io.to_slash(folder), real_path])}
                rc, out, err = self.end(extra={"reason": "prompt_input_exit"}, env_extra=env_extra, launcher=True)
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
                self.assertFalse(os.path.exists(self.ran))
                shutil.rmtree(place)


if __name__ == "__main__":
    unittest.main()
