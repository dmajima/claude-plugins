# 封印の試験（LD-87。core/window の封印の関数と、SessionEnd・SessionStart のフック hooks/seal.sh）
# - 封印は B03 が診断区間を始めるときに置き、B31・B32・期限切れ・診断区間の消失（_clear_session・close_for_run・sweep）では消さない
# - seal.sh end: そのセッションの封印を sealed-ended/{sid}.json へ移す（ほかのセッションの封印に触れない）
# - seal.sh start: 同じ session_id の sealed-ended は source によらず戻す（startup・clear も。新しい session_id のセッションには戻さない）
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


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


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
        return window.create_window(self.deps, sid, run, "retest", venv, "C:/p/references/scripts/entry/bb.sh", work, capability)


class SealRecord(SealBase):
    def test_create_and_read(self):
        self.assertEqual(window.read_seal(self.deps, SID), (None, window.STATUS_MISSING))
        self.assertFalse(window.is_sealed(self.deps, SID))
        record = window.create_seal(self.deps, SID, RUN)
        self.assertEqual(record, {"schema": "bb.seal/1", "session_id": SID, "run_id": RUN, "created_at": jsonio.iso_utc(self.clock.now())})
        self.assertEqual(window.read_seal(self.deps, SID), (record, window.STATUS_OK))
        self.assertTrue(window.is_sealed(self.deps, SID))
        # bash の段（guard.sh）が run_id を正規表現で読めるよう、区切りの空白の無い 1 行の JSON で書く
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


# ---- 封印のモードの判定（python の段。guard.sh が診断区間の中と見たのに python の段で診断区間の外にあったとき）----

ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"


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
    """(名前, 道具, tool_input, 封印のモードで通すか)。guard.sh の guard_sealed と python の段の decide_sealed の共通の表"""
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
    # 形の違う agent_id（空の文字列・数）も止める側（python の段は null でない値、bash の段は鍵の形で見る）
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


@unittest.skipIf(BASH is None, "bash が見つからない")
class SealedParity(SealBase):
    """guard.sh の封印のモード（guard_sealed）と python の段（decide_sealed）は同じ表で同じ判定（bash の段は保守的で、
    bash が通すものは python も通す）"""

    def bash_codes(self, texts):
        """guard.sh の guard_sealed を、入力（1 行の JSON の文字列）ごとに回した終了コードの並び。入力の全体が先頭 4 KB に収まるかは、
        guard_main の読み方（4,096 バイト未満で終わりに達したか）と同じく長さで決める"""
        inputs = os.path.join(self.tmp, "inputs.txt")
        with open(inputs, "w", encoding="utf-8", newline="\n") as handle:
            for text in texts:
                handle.write(text + "\n")
        guard_sh = os.path.join(_SCRIPTS, "hooks", "guard.sh").replace("\\", "/")
        script = (
            'source "$GUARD_SH_PATH" --source-only || exit 3\n'
            'GUARD_SID=%s\nGUARD_SEAL="$SEAL_PATH"\n'
            'while IFS= read -r h; do ( GUARD_HEAD=${h:0:$GUARD_HEAD_MAX}; GUARD_COMPLETE=; [ "${#h}" -lt "$GUARD_HEAD_MAX" ] && GUARD_COMPLETE=1; '
            'GUARD_MALFORMED=; guard_sealed ) 2>/dev/null; echo $?; done <"$INPUTS"\n' % SID
        )
        env = envpolicy.child_env()
        env.update({"GUARD_SH_PATH": guard_sh, "SEAL_PATH": safe_io.to_slash(paths.seal_path(self.deps, SID)), "INPUTS": safe_io.to_slash(inputs),
                    "CLAUDE_PLUGIN_ROOT": ROOT, "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        codes = done.stdout.split()
        self.assertEqual(len(codes), len(texts), done.stderr[:300])
        return codes

    @staticmethod
    def compact(raw):
        return json.dumps(json.loads(raw.decode("utf-8")), ensure_ascii=False, separators=(",", ":"))

    def test_bash_and_python_agree(self):
        window.create_seal(self.deps, SID, RUN)
        # (名前, 入力, 通すか)。L-1（LD-131 の補い）: サブエージェントの呼び出しの行は、どちらの段も止める
        rows = [(name, hook_input(tool, tool_input), allowed) for name, tool, tool_input, allowed in sealed_rows()]
        rows += [(name, hook_input(tool, tool_input, **extra), False) for name, tool, tool_input, extra in sealed_agent_rows()]
        codes = self.bash_codes([self.compact(raw) for _name, raw, _allowed in rows])
        allow = guard.load_allowlist()
        for (name, raw, allowed), code in zip(rows, codes):
            with self.subTest(row=name):
                data = json.loads(raw.decode("utf-8"))
                decision, _command = guard.decide_sealed(data, SID, self.deps, ROOT, allow)
                self.assertEqual(code, "0" if allowed else "2")
                self.assertEqual(decision.exit_code, 0 if allowed else 2)

    def test_bash_is_conservative(self):
        # bash の段は保守的（止めすぎ）で、python の段が通す次の形も止める: 入れ子の "agent_id" の鍵（python の段は最上位だけを見る）・
        # agent_id が null（鍵の形がある）・入力の全体が先頭 4 KB に収まらない入力（鍵の有無を確かめられない。L-1）。逆（bash の段だけが
        # 通す）は無い
        window.create_seal(self.deps, SID, RUN)
        rows = (
            ("nested-agent-key", hook_input("Read", {"file_path": "C:/x/a.txt", "agent_id": "a1"})),
            ("null-agent-id", hook_input("Read", {"file_path": "C:/x/a.txt"}, agent_id=None)),
            ("toolsearch-beyond-4k", hook_input("ToolSearch", {"query": "q" * 5000})),
            ("taskstop-beyond-4k", hook_input("TaskStop", {"task_id": "t" * 5000})),
        )
        codes = self.bash_codes([self.compact(raw) for _name, raw in rows])
        allow = guard.load_allowlist()
        for (name, raw), code in zip(rows, codes):
            with self.subTest(row=name):
                decision, _command = guard.decide_sealed(json.loads(raw.decode("utf-8")), SID, self.deps, ROOT, allow)
                self.assertEqual((code, decision.exit_code, decision.code), ("2", 0, "allow.sealed_fast"))
        # 対照: 値の文字列の中の綴り（JSON の \" の逃がし）は鍵でないので、どちらの段も通す
        mention = hook_input("Grep", {"pattern": '"agent_id":"a1"', "path": "C:/src"})
        self.assertEqual(self.bash_codes([self.compact(mention)]), ["0"])
        self.assertEqual(guard.decide_sealed(json.loads(mention.decode("utf-8")), SID, self.deps, ROOT, allow)[0].exit_code, 0)


# ---- seal.sh（フックの設定の command が起こす入口のスクリプトを bash で起こす）----


def session_input(sid, event, extra=None, first=True):
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": event}
    data.update(extra or {})
    if not first:
        data = dict([("hook_event_name", event)] + [(key, value) for key, value in data.items() if key != "hook_event_name"])
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def hook_entry(event):
    """event の入口のスクリプトの綴り（区切りは /。command の形は hook_testlib が確かめる）"""
    return safe_io.to_slash(hook_testlib.entry_script(event, plugin_root=PLUGIN))


# 入口のスクリプトを起こす bash の文（Claude Code の command と同じく、入口を動かす bash 自身〔$BASH。ここでは試験の bash の絶対パス〕を
# 特権モード〔-p〕で起こす。PATH を空にする行や作業ディレクトリに偽の命令を置く行でも、入口から先の振る舞いを同じに確かめる。command を
# bash -c で起こす通しは test_hooks_allowlist の AdapterCommand が確かめる）
RUN_ENTRY = 'exec "$BASH" -p "$HOOK_ENTRY"\n'


# 一時のホームで bash を起こすときの一時フォルダ（試験の一時のホームの外の、消えないフォルダ）。Git Bash の /tmp（fstab の usertemp）は、
# 同じ利用者の MSYS の処理がひとつも生きていないときに最初に起きた処理の環境（TMP・TEMP、無ければ USERPROFILE）で決まり、生きている間は
# ほかの処理と共有される。TMP・TEMP を渡さずに USERPROFILE を試験の一時のホームにした bash が最初の処理になると、/tmp がその一時の
# ホームを指し、試験が一時のホームを消した後に起きる bash が「could not find /tmp, please create!」を標準エラーに出す
STABLE_TEMP = tempfile.gettempdir()


def hook_env(home_dir):
    """一時のホームで入口のスクリプトと seal.sh を起こす環境（最小の環境に、ホームと、消えない一時フォルダの TMP・TEMP を足す）"""
    env = envpolicy.child_env()
    env["HOME"] = safe_io.to_slash(home_dir)
    env["USERPROFILE"] = home_dir
    env["TMP"] = env["TEMP"] = STABLE_TEMP
    return env


@unittest.skipIf(BASH is None, "bash が見つからない")
class SealHook(SealBase):
    def run_hook(self, event, text, path=None):
        """event の入口のスクリプトを bash で起こす（入力は LF の一時ファイルから標準入力に渡す）。(終了コード, 標準出力, 標準エラー)"""
        lines_file = os.path.join(self.tmp, "input.json")
        with open(lines_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        env = hook_env(self.home_dir)
        env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(PLUGIN)
        env["INPUT_FILE"] = safe_io.to_slash(lines_file)
        env["HOOK_ENTRY"] = hook_entry(event)
        if path is not None:
            env["PATH"] = path
        script = 'exec <"$INPUT_FILE" || exit 99\n' + RUN_ENTRY
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        return done.returncode, done.stdout, done.stderr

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

    def test_no_record_is_builtins_only(self):
        # 記録が無ければ入口のスクリプトは bash の組み込みだけで終わる（PATH が空でも 0・出力なし・状態のフォルダを作らない）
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

    def start_failed_message(self):
        """利用者に知らせる 1 行（seal.sh の SEAL_START_FAILED の本文に、seal_message が表示の接頭辞を付けたもの）"""
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^SEAL_START_FAILED='([^']*)'$", handle.read(), re.M)
        self.assertIsNotNone(match)
        self.assertFalse(match.group(1).startswith(names.DISPLAY_PREFIX))
        return names.DISPLAY_PREFIX + match.group(1)

    def test_start_failure_is_shown_to_the_user(self):
        # LD-98 の (6): start で封印を戻せなかったときは、SessionStart の出力（systemMessage）の 1 行で利用者に知らせる。
        # 置き場所を確かめられないとき（control/{sid} がフォルダでない）と、移せないとき（記録が通常のファイルでない）の 2 通り
        message = self.start_failed_message()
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


# ---- LD-132: /clear の後の新しいセッションへの封印の持ち越し（seal.sh の end〔reason が clear〕と start〔source が clear〕）と、その補い
# （M-1・L-1〜L-4・I-5。guard.sh が /clear の持ち越しの記録で止める判定を含む）----

NEW_SID = "8676ca15-0000-4000-8000-000000000002"
NEW_SID2 = "8676ca15-0000-4000-8000-000000000003"
UNKNOWN_RUN = "r00000000T000000Z-00000000"
# 観測（vchecks/I の 3 章）のサブエージェントの呼び出しの最上位の欄
SUBAGENT = {"agent_id": "ae4ccda1121407e68", "agent_type": "bbv-bg2:slow-reader"}
WINDOWS = os.name == "nt"
# 作業フォルダの綴りを大文字小文字によらずに比べる OS（seal.sh の seal_same_key・guard.sh の guard_clear_same）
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


@unittest.skipIf(BASH is None, "bash が見つからない")
class ClearBase(SealBase):
    """持ち越しの試験の共通の部品（一時のホーム・2 つの作業フォルダ・入口のスクリプトの起動・記録の場所・PreToolUse の入力）"""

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

    def run_hook(self, event, text, workdir=None, prefix="", env_extra=None):
        """event の入口のスクリプトを bash で起こす（workdir はフックの作業ディレクトリ。prefix は入口を起こす前に置く bash の文〔PATH に空の
        項目を足すなど〕。env_extra はフックの環境に足す値〔PATH・CLAUDE_PROJECT_DIR など〕）。(終了コード, 標準出力, 標準エラー)"""
        lines_file = os.path.join(self.tmp, "input.json")
        with open(lines_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        env = hook_env(self.home_dir)
        env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(PLUGIN)
        env["INPUT_FILE"] = safe_io.to_slash(lines_file)
        env["HOOK_ENTRY"] = hook_entry(event)
        env.update(env_extra or {})
        script = 'exec <"$INPUT_FILE" || exit 99\n' + prefix + RUN_ENTRY
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                              cwd=workdir)
        return done.returncode, done.stdout, done.stderr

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
        """持ち越したときに知らせる 1 行（seal.sh の SEAL_CLEAR_CARRIED の本文に、seal_message が表示の接頭辞を付けたもの）"""
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^SEAL_CLEAR_CARRIED='([^']*)'$", handle.read(), re.M)
        self.assertIsNotNone(match)
        self.assertFalse(match.group(1).startswith(names.DISPLAY_PREFIX))
        return names.DISPLAY_PREFIX + match.group(1)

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
        """seal.sh と同じ形の 1 行の記録を手で書く（key は作業フォルダの綴り、project はプロジェクトの鍵。既定はどの試験の作業フォルダとも違う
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
        """PreToolUse の入口のスクリプトを起こす（agent が真なら、最上位に agent_id・agent_type のあるサブエージェントの呼び出し）。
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
        window.create_window(self.deps, SID, RUN2, "audit", venv, "C:/p/references/scripts/entry/bb.sh", work, capability)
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
        # Bash は止め、読み取りの道具は通す）。bash の段（PreToolUse の入口のスクリプトから）と python の段の両方で確かめる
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
                    # bash の段の B31 の照合は、フックの CLAUDE_PLUGIN_ROOT の bb.sh と一致する ENTRY だけを通す（python の段で確かめる）
                    decision = guard.decide_window(raw, NEW_SID, self.deps, ROOT, allow)
                    self.assertEqual(decision.code, verdict)
                    continue
                rc, out, err = self.run_hook("PreToolUse", raw.decode("utf-8"))
                self.assertEqual((rc, out), (code, ""))
                if code == 2:
                    self.assertIn(guard.SEAL_LINES[0], err)
                decision = guard.decide_window(raw, NEW_SID, self.deps, ROOT, allow)
                self.assertEqual(decision.code, verdict)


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
        # 要の動きを最初に行う（SessionEnd のフックは短い時間の予算で取り消され得る）: 持ち越す end は ended の記録を最初に書き、ほかの end は
        # 自分の封印の carried_from を読んでから、前のセッションの封印の扱いより前に自分の封印を移す。外部の命令は標準の PATH で引くので、
        # seal_main は PATH を整えずに end に入る（ClearSafePath.test_seal_does_not_shape_the_path_or_enter_places・CriticalFirst）
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        body = text[text.index("\nseal_end() {"):]
        body = body[: body.index("\n}\n")]
        code = "\n".join(line for line in body.split("\n") if not line.strip().startswith("#"))
        order = [code.index(word) for word in ("seal_end_wants_carry", "seal_end_clear", "seal_end_carried_from", "seal_move", "seal_end_release",
                                               "seal_end_unmark")]
        self.assertEqual(order, sorted(order))

    def cut_end(self, cut):
        """seal.sh を読み込み、関数 cut を「その場で終わる」形に差し替えてから SessionEnd（reason が clear でない）を回す（Claude Code の予算で
        その所で取り消された形）"""
        lines_file = os.path.join(self.tmp, "input.json")
        self.write_text(lines_file, clear_input(NEW_SID, "SessionEnd", self.work_a, {"reason": "prompt_input_exit"}))
        env = hook_env(self.home_dir)
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")), "INPUT_FILE": safe_io.to_slash(lines_file)})
        script = 'source "$SEAL_SH_PATH" --source-only || exit 3\n%s() { exit 0; }\nseal_main end <"$INPUT_FILE"\n' % cut
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[:300])

    def places(self, sid):
        """封印の置き場所の並び（control・sealed-ended のうち、あるもの）"""
        return [name for name, path in (("control", paths.seal_path(self.deps, sid)), ("ended", paths.sealed_ended_path(self.deps, sid)))
                if os.path.lexists(path)]

    def test_cancelled_end_keeps_each_seal_in_one_place(self):
        # 取り消された所によらず、封印は control か sealed-ended のどちらか一方にある（記録が食い違わない）。要の動き（自分の封印を移す）の後で
        # 取り消されても、自分の封印は移り、前のセッションの封印は control に残る（止める側。知らせと release で外せる）
        for cut, own, prev in (("seal_move", ["control"], ["control"]), ("seal_end_release", ["ended"], ["control"]),
                               ("seal_end_unmark", ["ended"], ["ended"])):
            with self.subTest(cut=cut):
                self.reset_home()
                window.create_seal(self.deps, SID, RUN)
                self.own_seal(NEW_SID, SID)
                self.cut_end(cut)
                self.assertEqual((self.places(NEW_SID), self.places(SID)), (own, prev))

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
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            failed = names.DISPLAY_PREFIX + re.search(r"^SEAL_START_FAILED='([^']*)'$", handle.read(), re.M).group(1)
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
        window.create_window(self.deps, SID, RUN, "audit", venv, "C:/p/references/scripts/entry/bb.sh", work, capability)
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
    """M-1 の (b)（LD-132 の補い）: guard.sh は、診断区間の印も封印も無いセッションのサブエージェントの呼び出しと、全体が先頭 4 KB に収まらない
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
        # 制御面に ended の記録だけがあるときも、入口のスクリプト（一段目）が guard.sh を起動する
        window.create_seal(self.deps, SID, RUN)
        self.end()
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a))
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False), (0, "", ""))

    def test_beyond_4k_and_key_forms(self):
        # 全体が先頭 4 KB に収まらない入力は、agent_id の鍵の有無を確かめられないので止める（メインのモデルでも）。"agent_id" の鍵の形（空白を
        # 挟む・入れ子・値が null）も止める（bash の段は保守的）。値の文字列の中の綴りは通す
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
        # 綴りの違う同じ作業フォルダ（末尾の区切り・区切りの向き・MSYS の /c/・大文字小文字）を、seal.sh と同じ規則で綴りだけでそろえて同じに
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
        # 壊れた記録（フォルダ・時刻の無い・読めない・リンク）は、どの作業フォルダのサブエージェントの呼び出しも止め、guard.sh は消さない
        # （broken へ移すのは seal.sh）。置き場所（clear-handoff）がリンクのときも、記録を結び、消さない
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
    seal.sh の start と end、guard.sh の guard_clear_handoff で同じ規則"""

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
        # guard.sh（M-1 の (b)）: 持ち越しの封印ができる前の、cwd の違う同じプロジェクトのサブエージェントの呼び出しを止める（会話の記録の形と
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
        # プロジェクトの欄の無い古い形の記録は ? として扱い、作業フォルダが違っても結ぶ（seal.sh の start・end と guard.sh）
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
        # 作業フォルダでは、前の版の記録の鍵と今の版の入力の鍵が食い違うが、/clear の前と後のセッションは同じプロジェクトの鍵で結ぶ（seal.sh の
        # start・end と guard.sh）。プロジェクトの鍵を決められない記録と入力は ? として結ぶ（止める側。test_old_form_records_bind・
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
        # もう一度印を見て、封印を control に戻す（seal_end_release の中の seal_move を、印を置いてから移す形に差し替えて確かめる）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        script = (
            'source "$SEAL_SH_PATH" --source-only || exit 3\n'
            'eval "orig_$(declare -f seal_move)"\n'
            'seal_move() { [ -e "$MARK" ] || printf "x\\n" >"$MARK"; orig_seal_move "$@"; }\n'
            'SEAL_BASE=$BASE; SEAL_SID=$NEW; seal_end_carried_from; seal_end_release; echo done\n'
        )
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")), "MARK": safe_io.to_slash(self.resumed(SID)),
                    "BASE": safe_io.to_slash(self.home), "NEW": NEW_SID})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(done.stdout, "done\n", done.stderr[:300])
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertFalse(os.path.lexists(paths.sealed_ended_path(self.deps, SID)))

    def test_marked_seal_is_not_touched(self):
        # 印があるときは、後継の片付けは封印を移す命令そのものを起こさない（移してから戻す形にしない。動いているセッションが一瞬でも封印の外に
        # ならない）。seal_end_release の中の seal_move を、呼ばれたら記録する形に差し替えて確かめる
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        self.resume(SID)
        self.assertTrue(os.path.isfile(self.resumed(SID)))
        calls = os.path.join(self.tmp, "seal-move-calls.txt")
        script = (
            'source "$SEAL_SH_PATH" --source-only || exit 3\n'
            'seal_move() { printf "%s %s\\n" "$1" "$2" >>"$CALLS"; return 1; }\n'
            'SEAL_BASE=$BASE; SEAL_SID=$NEW; seal_end_carried_from; seal_end_release; echo done\n'
        )
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")), "CALLS": safe_io.to_slash(calls),
                    "BASE": safe_io.to_slash(self.home), "NEW": NEW_SID})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual((done.stdout, done.stderr), ("done\n", ""))
        self.assertFalse(os.path.exists(calls))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_start_marks_before_restoring(self):
        # 印は戻す扱いより先に置く（後継の片付けと同時の再開でも、どちらの順でも封印が control に残る）。source によらず同じ 1 つの順
        # （印 → 戻す → 持ち越し）で、startup と clear だけの別の枝は無い。持ち越して封印を作ったときも（clear のほかは）置く。要の動きは
        # 片づけより前。注記の行は見ない（コードの行の順だけ）
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()

        def code_of(name):
            body = text[text.index("\n%s() {" % name):]
            body = body[: body.index("\n}\n")]
            return "\n".join(line for line in body.split("\n") if not line.lstrip().startswith("#"))

        body = code_of("seal_start")
        self.assertNotIn("seal_start_ended", text)
        self.assertEqual(body.count("seal_start_restore"), 1)
        self.assertLess(body.index("seal_mark_resumed"), body.index("seal_start_restore"))
        self.assertLess(body.index("seal_start_restore"), body.index("seal_start_clear"))
        self.assertLess(body.index("seal_start_restore"), body.index("seal_tidy"))
        self.assertLess(body.index("seal_start_clear"), body.index("seal_carry"))
        self.assertLess(body.index("seal_carry"), body.rindex("seal_mark_resumed"))
        # 最初の印と戻す扱いは、source の分岐（startup・same・clear の枝）より前にある
        self.assertLess(body.index("seal_start_restore"), body.index('if [ "$kind" = startup ]'))
        release = text[text.index("\nseal_end_release() {"):]
        release = release[: release.index("\n}\n")]
        self.assertEqual(release.count("$SEAL_RESUMED_NAME"), 2)
        self.assertLess(release.index("$SEAL_RESUMED_NAME"), release.index("seal_move"))

    def seal_text(self, name):
        """seal.sh の知らせの本文の定数（NAME='…' の 1 行）に、seal_message が付ける表示の接頭辞を付けたもの"""
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^%s='([^']*)'$" % name, handle.read(), re.M)
        self.assertIsNotNone(match, name)
        self.assertFalse(match.group(1).startswith(names.DISPLAY_PREFIX))
        return names.DISPLAY_PREFIX + match.group(1)

    @staticmethod
    def message_line(text):
        return json.dumps({"systemMessage": text}, ensure_ascii=False, separators=(",", ":")) + "\n"

    def start_unmarkable(self, sid, source):
        """印を置けない形の SessionStart: 印を書く一時の名前（resumed.tmp.<PID>。打ち切られたフックが残す形）に、入口を起こす bash と同じ PID の
        フォルダを先に置いてから、入口を起こす（入口のスクリプトと seal.sh は exec で起こすので PID が変わらない）。終えた後に、その名前のフォルダが
        1 つだけ残っていることを確かめて消す"""
        result = self.run_hook("SessionStart", session_input(sid, "SessionStart", {"source": source}),
                               prefix='command -p mkdir -p -- "$MARK.tmp.$$" || exit 98\n', env_extra={"MARK": safe_io.to_slash(self.resumed(sid))})
        folder = paths.session_dir(self.deps, sid)
        left = [name for name in os.listdir(folder) if name.startswith("resumed.tmp.")]
        self.assertEqual(len(left), 1, result)
        os.rmdir(os.path.join(folder, left[0]))
        return result

    def test_unmarkable_start_tells_the_user(self):
        # 自分の封印があるのに再開した印を置けなかった（印を書く一時の名前に、同じ PID のフォルダが残っていた形）ときは、標準エラーの 1 行に
        # 加えて、自分の封印が control にある（戻した後を含む）とき、SessionStart の出力（systemMessage）の 1 行で利用者に知らせる（印が無いと、
        # /clear の後のセッションの終わりに、このセッションの封印が移り得るため）。source によらず、終了コードは 0。印を置けるふだんの形では
        # 出さない。startup では、ほかのセッションの残った封印の知らせと重ねず、戻せなかったときは戻せなかった旨の 1 行だけを出す
        unmarked = self.seal_text("SEAL_START_UNMARKED")
        failed = self.seal_text("SEAL_START_FAILED")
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
    """N-2（LD-132 の補い 2）と LD-133 の (A)（x20 の M1）: guard.sh と seal.sh の外部の命令（date・rm・mkdir・mv・sha256sum など）は、すべて
    command -p（標準の PATH）で引くので、PATH の中身（作業ディレクトリ〔対象のリポジトリのこともある〕とその下の bin・空と相対の項目など）に
    置かれた同じ名前の命令を動かさない。guard.sh は、python の段の子に渡す PATH から、空と相対の項目と、入り口の作業ディレクトリ（PWD）・
    CLAUDE_PROJECT_DIR・入力の cwd の下の項目を除く（根・ホーム・ホームの上は除く場所にしない。項目が残らなければ /dev/null）。seal.sh は
    python を起動しないので PATH を整えない。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS を使い、それより前の版だけ date を起動する"""

    COMMANDS = ("date", "rm", "mkdir", "mv", "sha256sum", "shasum", "cygpath", "cat")

    def setUp(self):
        ClearBase.setUp(self)
        self.evil = os.path.join(self.tmp, "evil")
        os.makedirs(self.evil)
        self.ran = os.path.join(self.tmp, "evil-ran.txt")
        for name in self.COMMANDS:
            path = os.path.join(self.evil, name)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write('#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 0\n' % (name, safe_io.to_slash(self.ran)))
            os.chmod(path, 0o755)

    def ran_names(self):
        if not os.path.exists(self.ran):
            return []
        with open(self.ran, encoding="utf-8") as handle:
            return handle.read().split()

    def test_hooks_do_not_run_commands_from_the_working_directory(self):
        # 作業ディレクトリに偽の命令を置き、PATH の先頭に空の項目・. を足しても、フックはそれらを動かさない（本物の命令で持ち越し・片付けが動く）
        for name, prefix in (("empty-item", 'PATH=":$PATH"; export PATH\n'), ("dot-item", 'PATH=".:$PATH"; export PATH\n')):
            with self.subTest(row=name):
                shutil.rmtree(self.home, ignore_errors=True)
                safe_io.ensure_dir(self.home, self.roots)
                window.create_seal(self.deps, SID, RUN)
                self.assertEqual(self.end(workdir=self.evil, prefix=prefix), (0, "", ""))
                old = self.write_record("ended", "old.json", delta=-500)
                self.assert_clear_denied(self.pre(NEW_SID, self.work_a, workdir=self.evil, prefix=prefix))
                self.assertFalse(os.path.lexists(old))
                rc, out, err = self.start(workdir=self.evil, prefix=prefix)
                self.assertEqual((rc, err), (0, ""))
                self.assert_carried(out)
                self.assertEqual(self.finish_other(prefix), (0, "", ""))
                self.assertEqual(self.ran_names(), [])

    def finish_other(self, prefix):
        return self.end(NEW_SID, extra={"reason": "prompt_input_exit"}, workdir=self.evil, prefix=prefix)

    def test_empty_path_does_not_search_the_working_directory(self):
        # PATH が空でも、作業ディレクトリを探さない（外部の命令は標準の PATH で引く。guard.sh の python の子の PATH は /dev/null にする）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.write_record("ended", "old.json", delta=-500)
        self.assert_clear_denied(self.pre(NEW_SID, self.work_a, workdir=self.evil, prefix="PATH=; export PATH\n"))
        self.assertEqual(self.pre(NEW_SID, self.work_a, agent=False, workdir=self.evil, prefix="PATH=; export PATH\n"), (0, "", ""))
        rc, _out, _err = self.start(NEW_SID2, workdir=self.evil, prefix="PATH=; export PATH\n")
        self.assertEqual(rc, 0)
        self.assertEqual(self.ran_names(), [])

    def test_empty_path_does_not_search_the_base(self):
        # PATH が空でも、基点（ホーム側の制御面）に置かれた同じ名前の命令を探さない（外部の命令は標準の PATH で引く）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        for name in self.COMMANDS:
            shutil.copy(os.path.join(self.evil, name), os.path.join(self.home, name))
        rc, _out, _err = self.start(NEW_SID2, workdir=self.evil, prefix="PATH=; export PATH\n")
        self.assertEqual(rc, 0)
        rc, _out, _err = self.end(NEW_SID2, workdir=self.evil, prefix="PATH=; export PATH\n")
        self.assertEqual(rc, 0)
        self.assertEqual(self.ran_names(), [])

    def sourced(self, script):
        """guard.sh と seal.sh を読み込んで script を回す（作業ディレクトリは偽の命令のフォルダ、PATH の先頭に空の項目）。(標準出力, 標準エラー)"""
        head = ('source "$SEAL_SH_PATH" --source-only || exit 3\nsource "$GUARD_SH_PATH" --source-only || exit 4\n'
                'cd -- "$EVIL" || exit 5\nPATH=":$PATH"\n')
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                    "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "EVIL": safe_io.to_slash(self.evil),
                    "BASE": safe_io.to_slash(self.home), "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", head + script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=120)
        return done.stdout, done.stderr

    def test_time_falls_back_to_date_on_the_cleaned_path(self):
        # EPOCHSECONDS が使えない形（bash 5 より前の版を、変数を外して再現する）は date を起動するが、標準の PATH の date なので、作業
        # ディレクトリ（PATH の空の項目）と PATH の先頭の偽の date は動かない（guard_now・seal_now。PATH を整えなくても同じ）
        out, err = self.sourced('PATH="$EVIL:$PATH"\nunset EPOCHSECONDS\nguard_now\necho "guard=$GUARD_NOW"\n'
                                'SEAL_BASE=$BASE\nseal_now\necho "seal=$SEAL_NOW"\n')
        lines = dict(line.split("=", 1) for line in out.split())
        now = int(time.time())
        for name in ("guard", "seal"):
            with self.subTest(name=name):
                self.assertTrue(lines.get(name, "").isdigit(), (out, err[:300]))
                self.assertLess(abs(int(lines[name]) - now), 30)
        self.assertEqual(self.ran_names(), [])

    def test_builtin_time_first(self):
        # bash 5 以降は、PATH の先の date（ここでは先頭に置いた偽の date）を起動せず、組み込みの EPOCHSECONDS を使う
        out, err = self.sourced('PATH="$EVIL:$PATH"\nguard_now\necho "guard=$GUARD_NOW"\nseal_now\necho "seal=$SEAL_NOW"\n'
                                'echo "major=${BASH_VERSINFO[0]}"\n')
        lines = dict(line.split("=", 1) for line in out.split())
        if int(lines.get("major", "0")) < 5:
            self.skipTest("環境: bash 5 より前の版（EPOCHSECONDS が無い）")
        now = int(time.time())
        for name in ("guard", "seal"):
            with self.subTest(name=name):
                self.assertLess(abs(int(lines[name]) - now), 30, (out, err[:300]))
        self.assertEqual(self.ran_names(), [])

    def place_with_fakes(self, name):
        """tmp の下の name の場所と、その下の bin に偽の命令を置く。(場所, bin)"""
        place = os.path.join(self.tmp, name)
        folder = os.path.join(place, "bin")
        os.makedirs(folder)
        for command in self.COMMANDS:
            shutil.copy(os.path.join(self.evil, command), os.path.join(folder, command))
        return place, folder

    def test_hooks_do_not_run_commands_under_the_working_places(self):
        # LD-133 の (A)（x20 の M1）: PATH の先頭に、入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd のどれかの下の bin（絶対の綴り）を
        # 置いても、フックはそこの偽の命令を動かさない（本物の命令で、持ち越し・記録の片付け・封印の移しが動く）
        real_path = envpolicy.get("PATH") or ""
        for row in ("pwd", "project", "input-cwd"):
            with self.subTest(row=row):
                place, folder = self.place_with_fakes("place-" + row)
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
                options = {"workdir": workdir, "env_extra": env_extra}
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

    def target_run(self, marker, prepend, tail):
        """guard.sh を読み込み、診断区間の印の中身（GUARD_CONTENT）を marker にし、PATH の先頭に prepend を足して guard_target_path を呼び、tail を
        回す。(標準出力の行, 標準エラー)"""
        script = ('source "$GUARD_SH_PATH" --source-only || exit 4\nGUARD_PWD0=$PWD\nGUARD_CWD=\nGUARD_HOME=$HOME_DIR\n'
                  'GUARD_CONTENT=$MARKER\nPATH="$PREPEND:$PATH"\nguard_target_path\necho "rc=$?"\n' + tail)
        env = envpolicy.child_env()
        env.update({"GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "MARKER": marker,
                    "PREPEND": prepend, "HOME_DIR": safe_io.to_slash(self.home_dir), "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=120, cwd=self.work_b)
        return done.stdout.split("\n")[:-1], done.stderr

    def test_window_target_is_removed_from_the_path(self):
        # 診断区間の印の対象の実体パス（target_realpath）の下の bin を PATH の先頭に置いても（作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の
        # cwd の外にある対象の、有効にした venv の bin などの形）、診断区間の中の段は印を読んだ後にそれを綴りだけで PATH から除き（python の子に
        # 渡さない）、そこの偽の命令を動かさない（外部の命令は標準の PATH で引く）
        place, folder = self.place_with_fakes("target-out")
        marker = json.dumps({"python": "C:/v/python.exe", "target_realpath": safe_io.to_slash(place), "work": {"root": "C:/w"}},
                            separators=(",", ":"), sort_keys=True)
        out, err = self.target_run(marker, self.bash_path(folder), 'unset EPOCHSECONDS\nguard_now\necho "now=$GUARD_NOW"\nprintf "path=%s\\n" "$PATH"\n')
        lines = dict(line.split("=", 1) for line in out)
        self.assertEqual(lines.get("rc"), "0", err[:300])
        self.assertTrue(lines.get("now", "").isdigit(), (out, err[:300]))
        self.assertNotIn(self.bash_path(folder).lower(), lines["path"].lower().split(":"))
        self.assertEqual(self.ran_names(), [])

    def test_window_target_rows(self):
        # 欄が無い・null は何もしない（B05 の前の印）。\\ と \/ の逃がしは戻して比べる。ほかの逃がしは読めない（1。呼び手が止める）
        place, folder = self.place_with_fakes("target-rows")
        slash = safe_io.to_slash(place)
        escaped = json.dumps(slash)[1:-1].replace("/", "\\/")
        rows = (
            ("missing", '{"python":"x"}', "0", True),
            ("null", '{"python":"x","target_realpath":null}', "0", True),
            ("escaped_slash", '{"target_realpath":"%s"}' % escaped, "0", False),
            ("unknown_escape", '{"target_realpath":"%s\\u0041"}' % slash, "1", True),
        )
        for name, marker, rc, kept in rows:
            with self.subTest(row=name):
                out, err = self.target_run(marker, self.bash_path(folder), 'printf "path=%s\\n" "$PATH"\n')
                lines = dict(line.split("=", 1) for line in out)
                self.assertEqual(lines.get("rc"), rc, err[:300])
                self.assertEqual(self.bash_path(folder).lower() in lines["path"].lower().split(":"), kept, lines["path"][:200])

    def test_window_target_is_read_before_the_first_command(self):
        # 診断区間の中の段（guard_in_window）と回答の記録の段（guard_post）は、印を読んだ直後に guard_target_path を呼ぶ（期限の date・
        # python の確かめの sha256sum より前）。綴りを読めなければ、診断区間の中は止め、回答の記録はしない
        with open(os.path.join(_SCRIPTS, "hooks", "guard.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        for function, failure in (("guard_in_window", 'guard_target_path || guard_deny "'), ("guard_post", "guard_target_path || exit 0")):
            with self.subTest(function=function):
                body = text[text.index("\n%s() {" % function):]
                body = body[: body.index("\n}\n")]
                self.assertIn(failure, body)
                self.assertLess(body.index("guard_marker_fields"), body.index("guard_target_path"))
                self.assertLess(body.index("guard_target_path"), body.index("guard_marker_expired"))
                self.assertLess(body.index("guard_target_path"), body.index("guard_python_ok"))

    @staticmethod
    def bash_path(path):
        """bash の PATH の項目の綴り（Windows の C:/x は MSYS の /c/x。そのほかはそのまま）"""
        text = safe_io.to_slash(path)
        match = re.match(r"^([A-Za-z]):(/.*)?$", text)
        if WINDOWS and match:
            return "/" + match.group(1).lower() + (match.group(2) or "/")
        return text

    def path_after(self, function, entries, skips, home=None, prelude=""):
        """guard.sh と seal.sh を読み込み、ホームを home（省略は self.home_dir）、PATH を entries（bash の綴り）にして、function
        （guard_safe_path か guard_path_without）を skips の場所で呼んだ後の PATH（prelude は読み込みの後に足す行）"""
        home = safe_io.to_slash(self.home_dir if home is None else home)
        lines = ['source "$SEAL_SH_PATH" --source-only || exit 3', 'source "$GUARD_SH_PATH" --source-only || exit 4', prelude,
                 "GUARD_HOME='%s'" % home, "SEAL_HOME='%s'" % home,
                 "SEAL_BASE='%s'" % safe_io.to_slash(self.home), "PATH='%s'" % ":".join(entries), '%s "$@"' % function, 'printf "%s\\n" "$PATH"']
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                    "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", "\n".join(lines) + "\n", "bash"] + [safe_io.to_slash(item) for item in skips], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120, cwd=self.tmp)
        self.assertEqual(done.returncode, 0, done.stderr[:300])
        out = done.stdout.split("\n")[:-1]
        self.assertEqual(len(out), 1, out)
        return out[0]

    def test_rows_match_the_entry(self):
        # 除く場所の規則は bb.sh・setup_venv.sh・teardown_venv.sh の写し（test_entry_bbsh_surface.SafePath.test_rows）と同じ表: 引数の場所の下と、
        # 空・相対の項目を除く。根・ホーム・ホームの上は除く場所にしない。区切りの重なった綴り（a//b）も同じに比べる
        project = os.path.join(self.tmp, "project")
        inner = os.path.join(project, "node_modules", ".bin")
        other = os.path.join(self.tmp, "tools", "bin")
        home_bin = os.path.join(self.home_dir, "bin")
        for folder in (inner, other, home_bin):
            os.makedirs(folder, exist_ok=True)
        doubled = self.bash_path(project).replace("/project", "//project") + "/dbl"
        entries = ["", ".", "rel/bin"] + [self.bash_path(item) for item in (inner, project, other, home_bin)] + [doubled]
        everything = [self.bash_path(item) for item in (inner, project, other, home_bin)] + [doubled]
        rows = (
            ("project", [project], [self.bash_path(item) for item in (other, home_bin)]),
            ("root", ["/"], everything),
            ("home", [self.home_dir], everything),
            ("home_parent", [os.path.dirname(self.home_dir)], everything),
            ("under_home", [home_bin], [self.bash_path(item) for item in (inner, project, other)] + [doubled]),
            ("two_places", [project, os.path.join(self.tmp, "tools")], [self.bash_path(home_bin)]),
            ("none", [], everything),
        )
        if WINDOWS:
            # ドライブの根（C:/）と MSYS のドライブの綴り（/c）も根として扱う
            drive = os.path.splitdrive(self.tmp)[0]
            rows += (("drive_root", [drive + "/"], everything), ("msys_drive", ["/" + drive[0].lower()], everything))
        # 対象の場所を綴りだけで除く guard_path_without も、同じ表で除く（cd した後の綴りを足さない点だけが違い、この表の綴りでは同じ）
        for function in ("guard_safe_path", "guard_path_without"):
            for row_id, skips, kept in rows:
                with self.subTest(function=function, row=row_id):
                    self.assertEqual(self.path_after(function, entries, skips).split(":"), kept)
            with self.subTest(function=function, row="dev_null"):
                self.assertEqual(self.path_after(function, ["", "x", self.bash_path(inner)], [project]), "/dev/null")
            if WINDOWS:
                # ホームが別のドライブにあって、ドライブの根がホームの上でないときも、ドライブの根（区切りの重なった C:// の綴りを含む）は
                # 除く場所にしない（根の規則は、ホームの上の規則と別に効く）
                with self.subTest(function=function, row="drive_root_other_home"):
                    got = self.path_after(function, entries, [drive + "/", drive + "//"], home="Z:/x21-nohome")
                    self.assertEqual(got.split(":"), everything)

    @staticmethod
    def msys_logical(path):
        """bash で path に cd した後の綴り（Git Bash では mount の表で %TEMP% の下が /tmp/... などに変わる）"""
        done = subprocess.run([BASH, "-c", 'cd -- "$1" && printf "%s" "$PWD"', "bash", safe_io.to_slash(path)], env=envpolicy.child_env(),
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        return done.stdout

    def test_mount_spelling_of_the_place(self):
        # LD-133 の (A)（x20 の M1）: Git Bash で場所が mount の表の別の綴り（%TEMP% の下は /tmp/...）で渡されても、同じ場所のドライブの綴り
        # （/c/...）の PATH の項目も除く（cd した後の pwd -W の綴りも足す）
        if not WINDOWS:
            self.skipTest("環境: mount の表の綴りは Windows の Git Bash だけ")
        project = os.path.join(self.tmp, "project")
        other = os.path.join(self.tmp, "tools", "bin")
        for folder in (os.path.join(project, "bin"), other):
            os.makedirs(folder)
        mount = self.msys_logical(project)
        if not mount or mount.lower() == self.bash_path(project).lower():
            self.skipTest("環境: 一時フォルダが mount の表の別の綴りにならない")
        got = self.path_after("guard_safe_path", [self.bash_path(os.path.join(project, "bin")), self.bash_path(other)], [mount])
        self.assertEqual(got, self.bash_path(other))

    def test_physical_spellings_on_every_os(self):
        # すべての OS で、除く場所を子のシェルで cd した後の綴り（論理と物理）を足して比べる（bb.sh の写しの test_entry_bbsh_surface と同じ）。
        # MSYS・Cygwin でない OS の形を OSTYPE を linux-gnu にして確かめる: リンク（Windows は junction）の先の物理の綴りの項目と、.. を含む綴りの
        # 場所の下の項目を除く
        real = os.path.join(self.tmp, "real-place")
        os.makedirs(os.path.join(real, "bin"))
        link = os.path.join(self.tmp, "link-place")
        self.link_dir(real, link)

        def physical(path):
            done = subprocess.run([BASH, "-c", 'cd -P -- "$1" && printf "%s" "$PWD"', "bash", safe_io.to_slash(path)], env=envpolicy.child_env(),
                                  stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout

        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other, exist_ok=True)
        real_bin, other_bin = physical(os.path.join(real, "bin")), physical(other)
        for row_id, skip in (("link", link), ("dot_dot", safe_io.to_slash(os.path.join(real, "bin")) + "/..")):
            with self.subTest(row=row_id):
                got = self.path_after("guard_safe_path", [real_bin, other_bin], [skip], prelude="OSTYPE=linux-gnu")
                self.assertEqual(got, other_bin)

    def test_network_spellings_are_compared_but_not_entered(self):
        # // で始まるネットワークの綴りの場所は、綴りの比べで除くが、MSYS・Cygwin の別の綴りを作るための cd をしない（フックから接続を起こさない）
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other)
        for function, helper, name in (("guard_safe_path", "guard_cd_spellings", "guard.sh"),):
            with self.subTest(function=function):
                got = self.path_after(function, ["//nohost.invalid/share/bin", self.bash_path(other)], ["//nohost.invalid/share"])
                self.assertEqual(got, self.bash_path(other))
                with open(os.path.join(_SCRIPTS, "hooks", name), encoding="utf-8", newline="") as handle:
                    text = handle.read()
                body = text[text.index("\n%s() {" % function):]
                body = body[: body.index("\n}\n")]
                # 引数の場所への cd は、綴りの判定（// は飛ばす）の後に呼ぶ 1 つの関数（子のシェル 1 つ）の中だけ
                self.assertNotIn('cd -- "$skip"', body)
                self.assertNotIn('cd -P -- "$skip"', body)
                self.assertLess(body.index("//*) continue ;;"), body.index('%s "$skip"' % helper))
                helper_body = text[text.index("\n%s() {" % helper):]
                helper_body = helper_body[: helper_body.index("\n}\n")]
                self.assertIn('cd -- "$1"', helper_body)
                self.assertIn('cd -P -- "$1"', helper_body)

    def test_one_child_shell_per_place(self):
        # 同じ場所の綴り（同じ綴り・末尾の / ・区切りの \ ・Windows と macOS の大文字小文字の違い）は 1 回だけ cd し、その 1 回で論理・物理・
        # MSYS の pwd -W の綴りをまとめて受け取る（子のシェルの数を減らす。除く結果は 1 つずつ渡したときと同じ）
        project = os.path.join(self.tmp, "project")
        other = os.path.join(self.tmp, "tools", "bin")
        for folder in (os.path.join(project, "bin"), other):
            os.makedirs(folder, exist_ok=True)
        entries = [self.bash_path(os.path.join(project, "bin")), self.bash_path(other)]
        spellings = [project, project + os.sep, safe_io.to_slash(project), safe_io.to_slash(project) + "/"]
        if CASE_FOLD:
            spellings.append(project.upper())
        for function, helper in (("guard_safe_path", "guard_cd_spellings"),):
            with self.subTest(function=function):
                # 子のシェルを起こす関数を、数を数える形に包む
                prelude = ('eval "th_orig_$(declare -f %s)"\nTH_N=0\n%s() { TH_N=$((TH_N + 1)); th_orig_%s "$@"; }\n'
                           'trap \'printf "n=%%s\\n" "$TH_N" >&2\' EXIT') % (helper, helper, helper)
                lines = ['source "$SEAL_SH_PATH" --source-only || exit 3', 'source "$GUARD_SH_PATH" --source-only || exit 4', prelude,
                         "GUARD_HOME='%s'" % safe_io.to_slash(self.home_dir), "SEAL_HOME='%s'" % safe_io.to_slash(self.home_dir),
                         "SEAL_BASE='%s'" % safe_io.to_slash(self.home), "PATH='%s'" % ":".join(entries), '%s "$@"' % function,
                         'printf "%s\\n" "$PATH"']
                env = envpolicy.child_env()
                env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                            "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "LC_ALL": "C"})
                done = subprocess.run([BASH, "-c", "\n".join(lines) + "\n", "bash"] + [safe_io.to_slash(item) for item in spellings], env=env,
                                      stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120, cwd=self.tmp)
                self.assertEqual(done.returncode, 0, done.stderr[:300])
                self.assertEqual(done.stdout.split("\n")[:-1], [self.bash_path(other)])
                self.assertIn("n=1\n", done.stderr)
                self.assertEqual(self.path_after(function, entries, [project]), self.bash_path(other))
                with open(os.path.join(_SCRIPTS, "hooks", function.split("_")[0] + ".sh"), encoding="utf-8", newline="") as handle:
                    text = handle.read()
                def code_of(name):
                    """関数の本文の、注記でない行"""
                    part = text[text.index("\n%s() {" % name):]
                    part = part[: part.index("\n}\n")]
                    return "\n".join(line for line in part.split("\n") if not line.strip().startswith("#"))

                # 子のシェル（$(…)）は、場所ごとの関数の 1 つだけ。PATH を整える関数そのものは起こさない
                self.assertEqual((code_of(helper).count("$("), code_of(function).count("$(")), (1, 0))

    EXTERNAL = ("mv", "rm", "mkdir", "date", "cat", "sleep", "touch", "sha256sum", "shasum", "cygpath")

    def code_lines(self, name):
        """hooks/<name> の注記でない行（行番号, 行）"""
        with open(os.path.join(_SCRIPTS, "hooks", name), encoding="utf-8", newline="") as handle:
            text = handle.read()
        return [(number, line) for number, line in enumerate(text.split("\n"), 1) if line.strip() and not line.strip().startswith("#")]

    def test_external_commands_come_from_the_standard_path(self):
        # フック（guard.sh・seal.sh）の外部の命令は、すべて command -p（標準の PATH。同じ名前の関数も飛ばす）で引く。命令の位置（行の頭・
        # ; & | ( { $( then do else の後。変数の代入の前置きを含む）にある外部の命令の名前は、command -p の後にだけ現れる
        position = re.compile(r"(?:^|[;&|({]|\$\(|\b(?:then|do|else)\b)\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(%s)(?=[\s)]|$)" % "|".join(self.EXTERNAL))
        for name in ("guard.sh", "seal.sh"):
            with self.subTest(file=name):
                bare = [(number, line.strip()) for number, line in self.code_lines(name) if position.search(line)]
                self.assertEqual(bare, [])
                used = [word for word in self.EXTERNAL if any("command -p %s" % word in line for _number, line in self.code_lines(name))]
                self.assertIn("mv", used)
                self.assertIn("rm", used)

    def test_seal_does_not_shape_the_path_or_enter_places(self):
        # seal.sh は python を起動せず、外部の命令はすべて標準の PATH で引くので、PATH を書き換えない。cd は seal_main の最初の組み込みの
        # cd / だけ（入り口の作業ディレクトリを離れる。/clear の持ち越しの鍵は綴りだけで作り、入力の cwd にも対象の場所〔診断区間の印・
        # state.json の target_realpath〕にも cd しない）。cd / は session_id を取る前で、要の動き（end・start）と release より前
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()
        lines = self.code_lines("seal.sh")
        self.assertEqual([line for _number, line in lines if re.search(r"(?:^|[\s;])(?:export\s+)?PATH=", line)], [])
        cd_lines = [line.strip() for _number, line in lines if re.search(r"(?:^|[\s;($])cd\s", line)]
        self.assertEqual(cd_lines, ["builtin cd / 2>/dev/null"])
        for name in ("seal_cwd_key", "seal_talk_roots", "seal_config_root", "seal_squeeze", "seal_parts_of", "seal_automount"):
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
        at = code.index("builtin cd / 2>/dev/null")
        self.assertEqual(code[at - 1], "seal_self_path")
        for word in ("seal_release_main", "seal_end", "seal_start", "SEAL_SID=", "read -r"):
            self.assertFalse(any(word in line for line in code[:at]), word)
        for name in ("seal_safe_env", "seal_targets", "seal_release_targets", "seal_cd_spellings"):
            self.assertNotIn("\n%s() {" % name, text)

    def test_path_is_shaped_right_before_python(self):
        # guard.sh は、python の段の子に渡す PATH を python を起こす直前（guard_run_python の最初）にだけ整える（そのセッション自身の場所への
        # cd はそこだけ）。guard_main は整えない（封印のモードの判定・片づけ・/clear の持ち越しの段・高速経路は cd を待たない）。渡す場所は入り口の
        # 作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd（対象の場所は渡さない）。cd にかかった時間も締め切りの経過に数える
        # （guard_remaining の前）。canary の段だけ、その間に PATH の印（guard_path_flag。guard_safe_path が決めた除く場所を使うので後ろに
        # 置き、かかった時間も締め切りの経過に数える）を挟む。python を起こすのは guard_run_python の中だけ
        with open(os.path.join(_SCRIPTS, "hooks", "guard.sh"), encoding="utf-8", newline="") as handle:
            text = handle.read()

        def code_of(name):
            part = text[text.index("\n%s() {" % name):]
            part = part[: part.index("\n}\n")]
            return [line.strip() for line in part.split("\n") if line.strip() and not line.strip().startswith("#")]

        main = code_of("guard_main")
        self.assertFalse(any("guard_safe_path" in line or "guard_cd_spellings" in line for line in main))
        run = code_of("guard_run_python")
        call = 'guard_safe_path "$GUARD_PWD0" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD"'
        self.assertEqual([line for line in run if "guard_safe_path" in line], [call])
        at = run.index(call)
        self.assertEqual(run[at - 1], "guard_cwd_value")
        self.assertEqual(run[at + 1:at + 4], ['if [ "$2" = canary ]; then', "guard_path_flag", "fi"])
        self.assertTrue(run[at + 4].startswith("guard_remaining "))
        # PATH の印を足すのは、この canary の段の 1 か所だけ
        flags = [line.strip() for _number, line in self.code_lines("guard.sh") if re.search(r"(?:^|[\s;&|(])guard_path_flag(?:\s|$)", line)]
        self.assertEqual(flags, ["guard_path_flag"])
        launches = [index for index, line in enumerate(run) if "hooks/guard.py" in line]
        self.assertTrue(launches)
        self.assertLess(at, min(launches))
        # guard_safe_path を呼ぶのは guard_run_python だけ。python（guard.py）を起こすのも guard_run_python だけ（標準エラーを一時ファイルに
        # 受ける形と、受けない形の 2 行）
        calls = [line.strip() for _number, line in self.code_lines("guard.sh") if re.search(r"(?:^|[\s;&|(])guard_safe_path\s", line)]
        self.assertEqual(calls, [call])
        launch = '-I -B "$GUARD_SCRIPTS_NATIVE/hooks/guard.py"'
        self.assertEqual(text.count(launch), 2)
        self.assertEqual(sum(line.count(launch) for line in run), 2)


class ClearKeyParity(ClearBase):
    """M-1 の (b): guard.sh の guard_clear_key と seal.sh の seal_cwd_key は、同じ入力で同じ作業フォルダの綴りを出す（記録と入力を同じ規則で
    そろえる）"""

    def test_guard_and_seal_keys_agree(self):
        link = os.path.join(self.tmp, "proj-link")
        self.link_dir(self.work_a, link)
        values = [self.work_a, self.work_a + os.sep, self.work_a.upper(), link, safe_io.to_slash(self.work_a), "x", "", "C:\\x15-nowhere\\Proj\\",
                  "/c/x15-nowhere/proj", "//server/share/x", "\\\\server\\share", 'C:/a"b', "C:/a\tb", "/", "C:/", "/c"]
        heads = [json.dumps({"session_id": SID, "cwd": value, "hook_event_name": "SessionEnd"}) for value in values]
        heads += ['{"session_id":"%s","cwd":"a","cwd":"b"}' % SID, '{"session_id":"%s"}' % SID, '{"session_id":"%s","cwd":"C:\\u0041"}' % SID,
                  '{"session_id":"%s","cwd":7}' % SID]
        inputs = os.path.join(self.tmp, "heads.txt")
        with open(inputs, "w", encoding="utf-8", newline="\n") as handle:
            for head in heads:
                handle.write(head + "\n")
        script = ('source "$SEAL_SH_PATH" --source-only || exit 3\nsource "$GUARD_SH_PATH" --source-only || exit 4\n'
                  'while IFS= read -r h; do SEAL_HEAD=$h; seal_cwd_key; GUARD_HEAD=$h; guard_clear_key; printf "%s\\t%s\\n" "$SEAL_KEY" "$GUARD_CLEAR_KEY"; '
                  'done <"$INPUTS"\n')
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                    "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "INPUTS": safe_io.to_slash(inputs),
                    "CLAUDE_PLUGIN_ROOT": ROOT, "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        lines = done.stdout.split("\n")[:-1]
        self.assertEqual(len(lines), len(heads), done.stderr[:300])
        keys = []
        for head, line in zip(heads, lines):
            with self.subTest(head=head):
                seal_key, guard_key = line.split("\t")
                self.assertEqual(guard_key, seal_key)
                keys.append(seal_key)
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

    def test_guard_and_seal_projects_agree(self):
        # LD-132 の補い 4（I-a）: guard.sh の guard_clear_project と seal.sh の seal_project_key は、同じ入力で同じプロジェクトの鍵を出す（入力の
        # transcript_path の区切りを / にそろえた、最後の /projects/ の次の名前。決められない形は ?）。綴りだけで決め、OS によらない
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
        heads = [json.dumps({"session_id": SID, "transcript_path": value, "cwd": "x", "hook_event_name": "SessionEnd"}) for value, _want in rows]
        wants = [want for _value, want in rows]
        # JSON の \/ の逃がし（戻す）・鍵が 2 回・鍵が無い・\u の逃がし・文字列でない値・区切りの後の空白
        raw = [
            ('{"session_id":"%s","transcript_path":"\\/home\\/u\\/.claude\\/projects\\/n2\\/s.jsonl"}' % SID, "n2"),
            ('{"session_id":"%s","transcript_path":"/x/projects/a/s.jsonl","transcript_path":"/x/projects/b/s.jsonl"}' % SID, "?"),
            ('{"session_id":"%s","cwd":"/x"}' % SID, "?"),
            ('{"session_id":"%s","transcript_path":"/x/projects/\\u0041/s.jsonl"}' % SID, "?"),
            ('{"session_id":"%s","transcript_path":7}' % SID, "?"),
            ('{"session_id":"%s", "transcript_path" : "/x/projects/n3/s.jsonl"}' % SID, "n3"),
        ]
        heads += [head for head, _want in raw]
        wants += [want for _head, want in raw]
        inputs = os.path.join(self.tmp, "heads.txt")
        with open(inputs, "w", encoding="utf-8", newline="\n") as handle:
            for head in heads:
                handle.write(head + "\n")
        script = ('source "$SEAL_SH_PATH" --source-only || exit 3\nsource "$GUARD_SH_PATH" --source-only || exit 4\n'
                  'while IFS= read -r h; do SEAL_HEAD=$h; seal_project_key; GUARD_HEAD=$h; guard_clear_project; '
                  'printf "%s\\t%s\\n" "$SEAL_PROJ" "$GUARD_CLEAR_PROJ"; done <"$INPUTS"\n')
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                    "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "INPUTS": safe_io.to_slash(inputs),
                    "CLAUDE_PLUGIN_ROOT": ROOT, "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        lines = done.stdout.split("\n")[:-1]
        self.assertEqual(len(lines), len(heads), done.stderr[:300])
        for head, want, line in zip(heads, wants, lines):
            with self.subTest(head=head):
                seal_proj, guard_proj = line.split("\t")
                self.assertEqual((seal_proj, guard_proj), (want, want))

    def test_written_project_key_is_read_back(self):
        # seal.sh が記録に書いたプロジェクトの鍵は、seal.sh と guard.sh の記録の読み方（SEAL_RE_REC_PROJ・GUARD_RE_CLEAR_PROJ）で同じ値に戻る
        window.create_seal(self.deps, SID, RUN)
        project = project_name(self.work_a)
        self.end(project=project)
        script = ('source "$SEAL_SH_PATH" --source-only || exit 3\nsource "$GUARD_SH_PATH" --source-only || exit 4\n'
                  'seal_record "$REC"; IFS= read -r -d "" c <"$REC"; [[ $c =~ $GUARD_RE_CLEAR_PROJ ]] && g=${BASH_REMATCH[1]}; '
                  'printf "%s\\t%s\\n" "$SEAL_R_PROJ" "$g"\n')
        env = envpolicy.child_env()
        env.update({"SEAL_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "seal.sh")),
                    "GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")),
                    "REC": safe_io.to_slash(self.record("ended", SID)), "CLAUDE_PLUGIN_ROOT": ROOT, "LC_ALL": "C"})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(done.stdout, "%s\t%s\n" % (project, project), done.stderr[:300])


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
        window.create_window(self.deps, sid, RUN, "audit", venv, "C:/p/references/scripts/entry/bb.sh", work, capability)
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
        env = hook_env(self.home_dir)
        env.update(env_extra or {})
        if tty:
            argv = [BASH, "-c", 'source "$1" --source-only || exit 99; seal_tty_ok() { [ -z "${CLAUDECODE:-}" ]; }; seal_release_main', "bash",
                    self.SEAL_SH]
        else:
            argv = [BASH, self.SEAL_SH, "release"]
        done = subprocess.run(argv, env=env, input=answers, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                              cwd=cwd or self.work_b)
        return done.returncode, done.stdout, done.stderr


class LeftoverTidy(LeftoverBase):
    """SessionStart（seal.sh start）は、どの source でも最初に、判定を変えない残りの記録（期限切れの診断区間の印・期限切れの pending・時間の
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
        # PreToolUse の一段目は期限切れの印と pending で guard.sh を起動し、診断区間の印も封印も無いセッションの guard.sh が片づける。片づけた
        # 後は、一段目が guard.sh を起動しない（プラグインの場所を無い場所にしても 0 で終わる）
        expired = self.make_window(SID_OTHER, -7200)
        pending = self.make_pending("e" * 64, -10)
        # 片づけの途中で残った印の一時の名前も、期限切れのもの（古いもの）だけを消す（seal.sh の seal_tidy_leftovers と同じ規則）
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
        missing = {"CLAUDE_PLUGIN_ROOT": safe_io.to_slash(os.path.join(self.tmp, "no-such-plugin"))}
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False, env_extra=missing), (0, "", ""))
        # 記録が残っていれば起動する（起動できない場所なので 0 でない）
        self.make_pending("f" * 64, 600)
        self.assertNotEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False, env_extra=missing)[0], 0)

    def tidy_marker(self, script, content):
        """guard.sh と seal.sh を読み込み、印を content で書いてから script（$M が印の場所）を回す。(印が残ったか, 一時の名前が残ったか)"""
        marker = paths.window_path(self.deps, SID_OTHER)
        safe_io.ensure_dir(paths.session_dir(self.deps, SID_OTHER), self.roots)
        self.write_text(marker, content)
        env = hook_env(self.home_dir)
        env.update({"GUARD_SH_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", "guard.sh")), "SEAL_SH_PATH": self.SEAL_SH,
                    "M": safe_io.to_slash(marker), "LC_ALL": "C"})
        head = 'source "$SEAL_SH_PATH" --source-only || exit 3\nsource "$GUARD_SH_PATH" --source-only || exit 4\n'
        done = subprocess.run([BASH, "-c", head + script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                              errors="replace", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[:300])
        left = [name for name in os.listdir(paths.session_dir(self.deps, SID_OTHER)) if name.startswith(".window.json.tidy.")]
        return os.path.isfile(marker), left

    def test_marker_is_moved_then_reread(self):
        # 期限切れと読んだ印を消すときは、一時の名前へ移してから読み直す。その間に書き直された期限の内の印（ここでは、期限切れと読んだ後に
        # 期限の内の中身を渡す形）と版の違う印は戻し、期限切れのままの印だけを消す（guard.sh の guard_tidy_marker・seal.sh の seal_tidy_marker）
        now = int(time.time())
        live = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 10, now + 1000, SID_OTHER)
        dead = '{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1","session_id":"%s"}\n' % (now - 7200, now - 3600, SID_OTHER)
        other = dead.replace("bb.window/1", "bb.window/2")
        for function, clock in (("guard_tidy_marker", "GUARD_NOW"), ("seal_tidy_marker", "SEAL_NOW")):
            for name, content, kept in (("live", live, True), ("dead", dead, False), ("other-version", other, True)):
                with self.subTest(function=function, row=name):
                    self.assertEqual(self.tidy_marker('%s=$(date -u +%%s)\n%s "$M"\n' % (clock, function), content), (kept, []))

    def test_old_pending_boundary(self):
        # pending の期限は、秒より下を切り捨てた期限より今が後のときだけ期限切れ（core/window の read_pending は期限ちょうどを期限の内とする）
        self.make_window(SID_OTHER, 0)
        future = self.make_pending("1" * 64, 30)
        past = self.make_pending("2" * 64, -2)
        self.assertEqual(self.pre(NEW_SID, self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
        self.assertTrue(os.path.isfile(future))
        self.assertFalse(os.path.lexists(past))


class ClearBrokenTidy(LeftoverBase):
    """壊れた /clear の持ち越しの記録（0 バイト・時刻の無い形・フォルダ・リンク〔Windows は junction〕・先の無いリンク）は、guard.sh が作業フォルダと
    プロジェクトによらず一度は結ぶので、残ると、すべてのプロジェクトのサブエージェントの呼び出しが止まり続ける。片づけ（seal.sh の seal_tidy。
    SessionStart のどの source と release）は、更新から 120 秒（時間の 2 倍）を過ぎた壊れた記録を clear-handoff/broken/ へ名前を変えて移す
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
        # started の記録だけでは SessionStart の入口が seal.sh を起こさないので、ほかのセッションの封印も置く（resume の片づけも移す）
        path = self.make_broken("started", "empty", 200)
        window.create_seal(self.deps, SID_OTHER, RUN2)
        rc, _out, err = self.start(new_sid(320), self.work_b, extra={"source": "resume"})
        self.assertEqual((rc, err), (0, ""))
        self.assertFalse(os.path.lexists(path))
        self.assertEqual(len(self.moved("started", "empty")), 1)

    def test_recent_broken_records_stay(self):
        # 更新から 120 秒の内の壊れた記録は移さない（/clear の SessionStart と guard.sh が一度は結ぶ）。止めも続く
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
        # このファイルの場所に、JSON の文字列と単一引用符の中に入れられない文字があれば、命令の代わりに手順の文書を示す
        self.old_seal(SID_OTHER)
        env = hook_env(self.home_dir)
        env.update({"SEAL_SH_PATH": self.SEAL_SH, "BASE": safe_io.to_slash(self.home)})
        for self_path in ("C:/it's/seal.sh", 'C:/a"b/seal.sh', "C:\\x\\seal.sh", ""):
            with self.subTest(path=self_path):
                env["SELF"] = self_path
                script = 'source "$SEAL_SH_PATH" --source-only || exit 3\nSEAL_BASE=$BASE\nSEAL_SID=x\nSEAL_SELF=$SELF\nseal_leftover_notice\n'
                done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                                      errors="replace", timeout=60)
                message = json.loads(done.stdout)["systemMessage"]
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
        """戻せなかったときの 1 行（seal.sh の SEAL_START_FAILED の本文に、表示の接頭辞を付けた systemMessage）"""
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^SEAL_START_FAILED='([^']*)'$", handle.read(), re.M)
        self.assertIsNotNone(match)
        return json.dumps({"systemMessage": names.DISPLAY_PREFIX + match.group(1)}, ensure_ascii=False, separators=(",", ":")) + "\n"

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
        # 外した事実を sealed-ended/released/<sid>.<時刻>.<PID>.<通し番号>.json に 1 行の JSON で残す（一段目の走査 sealed-ended/*.json に
        # 掛からない置き場所）。壊れた封印も kind が broken の行を残す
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
        env = hook_env(self.home_dir)
        env.update({"SEAL_SH_PATH": self.SEAL_SH, "BASE": safe_io.to_slash(self.home), "D": safe_io.to_slash(paths.session_dir(self.deps, SID_OTHER))})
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
        env = hook_env(self.home_dir)
        env["SEAL_SH_PATH"] = self.SEAL_SH
        script = ('source "$SEAL_SH_PATH" --source-only || exit 3\nLC_ALL=C\n'
                  "seal_show $'a\\033[31mb\\177c\\302\\233d\\n'\nprintf '%s|' \"$SEAL_SHOWN\"\nseal_show '日本語の対象'\nprintf '%s|' \"$SEAL_SHOWN\"\n")
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=60)
        self.assertEqual(done.stdout, "a?[31mb?c?d?|日本語の対象|")


class CriticalFirst(LeftoverBase):
    """要の動き（SessionStart の再開した印と封印を戻す扱い・/clear の持ち越し、/clear の end の ended の記録）は、片づけと知らせより前に行い、
    フック（seal.sh・guard.sh）は対象の場所（診断区間の印と state.json の target_realpath）へ cd しない。つながらないネットワークの場所への cd で
    フックが待ち、取り消されて封印が掛からない形（止めない側）にしない"""

    TARGET = "net-target-x33"

    def sourced(self, name, call, text, prelude, workdir=None, env_extra=None):
        """hooks/<name> を読み込み、prelude（関数の差し替え）の後に call を、text を標準入力にして回す（workdir は入り口の作業ディレクトリ。
        既定は work_b。env_extra はフックの環境に足す値）。(終了コード, 標準出力, 標準エラー)"""
        lines_file = os.path.join(self.tmp, "input.json")
        self.write_text(lines_file, text)
        env = hook_env(self.home_dir)
        env.update({"SCRIPT_PATH": safe_io.to_slash(os.path.join(_SCRIPTS, "hooks", name)), "INPUT_FILE": safe_io.to_slash(lines_file),
                    "CLAUDE_PLUGIN_ROOT": safe_io.to_slash(PLUGIN), "CD_LOG": safe_io.to_slash(self.cd_log())})
        env.update(env_extra or {})
        script = 'source "$SCRIPT_PATH" --source-only || exit 3\n%s\n%s <"$INPUT_FILE"\n' % (prelude, call)
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=60, cwd=workdir or self.work_b)
        return done.returncode, done.stdout, done.stderr

    def cd_log(self):
        """遅くした場所への cd を書き残すファイル（フックの cd は標準エラーを捨てる子のシェルの中で動くので、ファイルに書く）"""
        return os.path.join(self.tmp, "cd-into-target.log")

    def slow_cd(self, place=None, wait=5):
        """place（既定は対象の場所の名前）を含む場所への cd を、遅い（つながらない場所のように wait 秒待つ。0 は待たない）関数に差し替える行。
        cd したら CD_LOG に引数を書き残す（組み込みとして呼ぶ builtin cd は当たらない）"""
        sleep = " command -p sleep %d;" % wait if wait else ""
        return ('cd() { case "$*" in *%s*) printf "%%s\\n" "$*" >>"$CD_LOG";%s ;; esac; builtin cd "$@"; }' % (place or self.TARGET, sleep))

    def assert_no_target_cd(self):
        self.assertFalse(os.path.exists(self.cd_log()), "遅くした場所へ cd した")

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
        # 片づけ（seal_tidy）を「その場で終わる」関数に差し替えても、その時点で再開した印と封印は control に戻っている
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(extra={"reason": "prompt_input_exit"}), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, SID))
        probe = ('seal_tidy() { if [ -f "$SEAL_BASE/control/$SEAL_SID/seal.json" ] && [ -e "$SEAL_BASE/control/$SEAL_SID/resumed" ]; then '
                 'printf "sealed-before-tidy\\n"; fi; exit 0; }')
        rc, out, err = self.sourced("seal.sh", "seal_main start", session_input(SID, "SessionStart", {"source": "resume"}), probe)
        self.assertEqual((rc, out, err), (0, "sealed-before-tidy\n", ""))

    def test_carry_comes_before_tidy(self):
        # /clear の後の新しいセッションの持ち越しも、片づけより前に封印を作る
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(), (0, "", ""))
        probe = 'seal_tidy() { [ -f "$SEAL_BASE/control/$SEAL_SID/seal.json" ] && printf "carried-before-tidy\\n"; exit 0; }'
        rc, out, err = self.sourced("seal.sh", "seal_main start", clear_input(NEW_SID, "SessionStart", self.work_a), probe)
        self.assertEqual((rc, out, err), (0, "carried-before-tidy\n", ""))

    def test_slow_target_does_not_delay_the_seal(self):
        # 対象の場所への cd を遅い関数に差し替えても、seal.sh はその場所へ cd せずに、/clear の end の ended の記録を書き、SessionStart の
        # resume で封印を戻し、startup で知らせ、release で一覧を出す（どれも待たない）
        target = self.place_targets()
        window.create_seal(self.deps, SID, RUN)
        started = time.monotonic()
        rc, out, err = self.sourced("seal.sh", "seal_main end", clear_input(SID, "SessionEnd", self.work_a), self.slow_cd())
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        rc, out, err = self.sourced("seal.sh", "seal_main end", clear_input(SID, "SessionEnd", self.work_a, {"reason": "prompt_input_exit"}),
                                    self.slow_cd())
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
        rc, out, err = self.sourced("seal.sh", "seal_main start", session_input(SID, "SessionStart", {"source": "resume"}), self.slow_cd())
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        rc, _out, err = self.sourced("seal.sh", "seal_main start", session_input(new_sid(282), "SessionStart", {"source": "startup"}), self.slow_cd())
        self.assertEqual((rc, err), (0, ""))
        # release の一覧（端末の確かめを通した形。確かめの入力は空なので外さない）も、対象の場所へ cd せずに出す
        rc, out, err = self.sourced("seal.sh", 'seal_tty_ok() { [ -z "${CLAUDECODE:-}" ]; }; seal_main release', "", self.slow_cd())
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("対象: " + safe_io.to_slash(target), out)
        self.assertIn("外した封印: 0 件", out)
        self.assert_no_target_cd()
        self.assertLess(time.monotonic() - started, 15)

    def own_input(self, sid, tool, tool_input, agent=False):
        """入力の cwd がそのセッション自身の作業フォルダ（work_a）の PreToolUse の入力（agent が真ならサブエージェントの呼び出し）"""
        data = {"session_id": sid, "transcript_path": transcript(sid, project_name(self.work_a)), "cwd": self.work_a, "permission_mode": "default"}
        if agent:
            data.update(SUBAGENT)
        data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"})
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    def test_slow_own_place_does_not_delay_the_critical_steps(self):
        # そのセッション自身の作業フォルダ（入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd。ふつうは対象そのもの）への cd を遅い関数に
        # 差し替えても、seal.sh の /clear の end の ended の記録と start の持ち越し、guard.sh の /clear の持ち越しの段・封印のモードの判定・
        # 片づけ・診断区間の中の高速経路と、python を起こす前の止めは、その cd を待たずに終わる（seal.sh は最初に組み込みの cd / をして、ほかへは
        # cd しない。/clear の鍵は綴りだけで作る。guard.sh がその cd をするのは python を起こす直前だけ）
        own = self.work_a
        slow = self.slow_cd(os.path.basename(own))
        env_extra = {"CLAUDE_PROJECT_DIR": own}

        def run(name, call, text):
            return self.sourced(name, call, text, slow, workdir=own, env_extra=env_extra)

        started = time.monotonic()
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(run("seal.sh", "seal_main end", clear_input(SID, "SessionEnd", own)), (0, "", ""))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        # 持ち越しの封印ができる前の、新しいセッションのサブエージェントの呼び出しを、/clear の持ち越しの記録で止める
        self.assert_clear_denied(run("guard.sh", 'guard_main ""', self.own_input(NEW_SID, "Read", {"file_path": "C:/x/a.txt"}, agent=True)))
        rc, out, err = run("seal.sh", "seal_main start", clear_input(NEW_SID, "SessionStart", own))
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        # 封印のモードの判定（Bash は止め、Read は通す）
        self.assert_seal_denied(run("guard.sh", 'guard_main ""', self.own_input(NEW_SID, "Bash", {"command": "rm -rf /"})))
        self.assertEqual(run("guard.sh", 'guard_main ""', self.own_input(NEW_SID, "Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        # 印も封印も無いセッションの片づけ（ほかのセッションの期限切れの印）
        expired = self.make_window(new_sid(283), -7200)
        self.assertEqual(run("guard.sh", 'guard_main ""', self.own_input(new_sid(284), "Bash", {"command": "ls"})), (0, "", ""))
        self.assertFalse(os.path.lexists(expired))
        # 診断区間の中の高速経路と、記録した python を確かめられない止め（python を起こす前）
        self.make_window(new_sid(285), 0)
        self.assertEqual(run("guard.sh", 'guard_main ""', self.own_input(new_sid(285), "Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        rc, _out, err = run("guard.sh", 'guard_main ""', self.own_input(new_sid(285), "Edit", {"file_path": "x"}))
        self.assertEqual(rc, 2)
        self.assertIn("記録した python を確かめられません", err)
        self.assert_no_target_cd()
        self.assertLess(time.monotonic() - started, 15)
        # 対照: 差し替えた cd が効いていること（python の段の子の PATH を整える guard_safe_path を直接呼ぶと、その場所へ cd して書き残す）
        rc, _out, _err = self.sourced("guard.sh", 'guard_safe_path "$PWD"', "", self.slow_cd(os.path.basename(own), wait=0), workdir=own)
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isfile(self.cd_log()))

    def test_guard_does_not_enter_targets(self):
        # guard.sh も対象の場所へ cd しない: 印も封印も無いセッションの片づけ（ほかのセッションの印の対象）と、診断区間の中の自分の印の対象は、
        # 綴りだけで PATH から除く
        target = self.place_targets()
        expired = paths.window_path(self.deps, new_sid(281))
        rc, out, err = self.sourced("guard.sh", 'guard_main ""', hook_input("Bash", {"command": "ls"}, sid=NEW_SID).decode("utf-8"), self.slow_cd())
        self.assertEqual((rc, out, err), (0, "", ""))
        self.assertFalse(os.path.lexists(expired))
        self.assert_no_target_cd()
        # 診断区間の中（自分の印の対象）: 記録した python は確かめられないので止めるが、対象の場所へは cd しない
        live = paths.window_path(self.deps, new_sid(280))
        rc, out, err = self.sourced("guard.sh", 'guard_main ""', hook_input("Edit", {"file_path": "x"}, sid=new_sid(280)).decode("utf-8"),
                                    self.slow_cd())
        self.assertEqual(rc, 2)
        self.assert_no_target_cd()
        self.assertTrue(os.path.isfile(live))
        self.assertTrue(os.path.isdir(target))


class LeftoverTargets(LeftoverBase):
    """seal.sh は外部の命令（mv・mkdir・rm・date）を標準の PATH で引くので、制御面の診断区間の印の対象と、このセッションの封印の実行の state.json の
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
                rc, out, err = self.end(extra={"reason": "prompt_input_exit"}, env_extra=env_extra)
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
                self.assertFalse(os.path.exists(self.ran))
                shutil.rmtree(place)


if __name__ == "__main__":
    unittest.main()
