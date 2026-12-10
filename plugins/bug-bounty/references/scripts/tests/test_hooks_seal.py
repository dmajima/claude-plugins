# 封印の試験（LD-87。core/window の封印の関数と、SessionEnd・SessionStart のフック hooks/seal.sh）
# - 封印は B03 が窓を開くときに置き、B31・B32・期限切れ・窓の消失（_clear_session・close_for_run・sweep）では消さない
# - seal.sh end: そのセッションの封印を sealed-ended/{sid}.json へ移す（ほかのセッションの封印に触れない）
# - seal.sh start: source が resume のときだけ戻す（startup・clear・compact では戻さない）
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
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy, jsonio, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261123T010204Z-5e6f7a8b"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
SID_OTHER = "9c2a1f00-0000-4000-8000-000000000001"
PLUGIN = paths.plugin_root()
HOOKS_JSON = os.path.join(PLUGIN, "hooks", "hooks.json")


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
        self.home = os.path.join(self.home_dir, ".claude", ".local", "plugins", "bug-bounty")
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


# ---- 封印のモードの判定（python の段。guard.sh が窓の中と見たのに python の段で窓が開いていなかったとき）----

ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"


def hook_input(tool, tool_input, sid=SID, **extra):
    """extra は permission_mode の後に入れる最上位の欄（サブエージェントの呼び出しの agent_id・agent_type。観測の鍵の並び）"""
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default"}
    data.update(extra)
    data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"})
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


# L-1（LD-131 の補い）: サブエージェントの呼び出し（入力の最上位に agent_id・agent_type）は、封印のモードでは道具によらず封印の 2 行で止める
# （窓を閉じた後も動く背景のサブエージェント）。表の通す行と同じ入力でも止める
AGENT_KEYS = {"agent_id": "a329dd7b878100ed6", "agent_type": "bug-bounty:static-reviewer"}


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
        ("agent", "Agent", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "run_in_background": False}, False),
        # LD-130 の補い（指摘 7 の (c)）: 文字列の "false" の Agent も封印の 2 行だけで止め、直し方の文（deny.agent_background の理由文）を出さない
        ("agent-background-string", "Agent", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "run_in_background": "false"}, False),
        # LD-131 の (1): 窓の中で通す形（欄が無い）も、窓の外で止める形（true・"False"）も、封印のモードでは形によらず封印の 2 行で止める
        # （背景のサブエージェントを、窓を閉じた後に起動させない）
        ("agent-no-background-key", "Agent", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer"}, False),
        ("agent-background-true", "Agent", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "run_in_background": True}, False),
        ("agent-background-capital", "Agent", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "run_in_background": "False"}, False),
        ("skill", "Skill", {"skill": "bug-bounty:audit-static"}, False),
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
        # 期限切れ・壊れた印でも、封印があれば封印のモード（窓の外として通さない）
        window.create_seal(self.deps, SID, RUN)
        self.open_window()
        self.clock.t += window.WINDOW_IDLE_S + 10
        decision = self.decide("Edit", {"file_path": "x"})
        self.assertEqual(decision.code, "deny.sealed")
        self.assertEqual(self.decide("Bash", {"command": 'bash "%s" window close --run %s' % (ENTRY, RUN)}).code, "deny.sealed")
        self.assertEqual(self.decide("Bash", {"command": 'bash "%s" session end --run %s' % (ENTRY, RUN)}).code, "allow.sealed_end")
        safe_io.write_bytes(paths.window_path(self.deps, SID), b"not json\n", self.roots)
        self.assertEqual(self.decide("WebFetch", {"url": "https://example.com/"}).code, "deny.sealed")
        # 封印が無ければ従来どおり窓の外
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        self.assertEqual(self.decide("WebFetch", {"url": "https://example.com/"}).code, "pass.marker_invalid")

    def test_open_window_is_not_sealed_mode(self):
        # 窓が開いている間は窓の中の規則（封印は効かない）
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


# ---- seal.sh（hooks.json の command を bash -c で起こす）----


def session_input(sid, event, extra=None, first=True):
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": event}
    data.update(extra or {})
    if not first:
        data = dict([("hook_event_name", event)] + [(key, value) for key, value in data.items() if key != "hook_event_name"])
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def hooks_command(event):
    with open(HOOKS_JSON, encoding="utf-8") as handle:
        return json.load(handle)["hooks"][event][0]["hooks"][0]["command"]


@unittest.skipIf(BASH is None, "bash が見つからない")
class SealHook(SealBase):
    def run_hook(self, event, text, path=None):
        """hooks.json の command を bash -c で起こす（入力は LF の一時ファイルから標準入力に渡す）。(終了コード, 標準出力, 標準エラー)"""
        lines_file = os.path.join(self.tmp, "input.json")
        with open(lines_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(self.home_dir)
        env["USERPROFILE"] = self.home_dir
        env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(PLUGIN)
        env["INPUT_FILE"] = safe_io.to_slash(lines_file)
        if path is not None:
            env["PATH"] = path
        script = 'exec <"$INPUT_FILE" || exit 99\n' + hooks_command(event)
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

    def test_resume_restores_and_startup_does_not(self):
        window.create_seal(self.deps, SID, RUN)
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd", {"reason": "other"}))
        # 戻さないのは startup と clear だけ（LD-92 の (1)）
        for source in ("startup", "clear"):
            with self.subTest(source=source):
                rc, out, err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": source}))
                self.assertEqual((rc, out), (0, ""))
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertTrue(safe_io.is_file_nofollow(self.ended_path()))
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
        # 記録が無ければ hooks.json の段は bash の組み込みだけで終わる（PATH が空でも 0・出力なし・状態のフォルダを作らない）
        shutil.rmtree(self.home, ignore_errors=True)
        for event, extra in (("SessionEnd", {"reason": "other"}), ("SessionStart", {"source": "resume"})):
            with self.subTest(event=event):
                rc, out, err = self.run_hook(event, session_input(SID, event, extra), path="")
                self.assertEqual((rc, out, err), (0, "", ""))
                self.assertFalse(os.path.exists(self.home))

    def test_inputs_that_are_not_used(self):
        window.create_seal(self.deps, SID, RUN)
        rows = (
            ("sid-not-first", session_input(SID, "SessionEnd", {"reason": "other"}, first=False)),
            ("sid-dot", session_input(".hidden", "SessionEnd")),
            ("sid-slash", session_input("a/b", "SessionEnd")),
            ("empty", ""),
            ("broken", '{"session_id":'),
            ("nul", '{"session_id":"%s"\0,"hook_event_name":"SessionEnd"}' % SID),
        )
        for name, text in rows:
            with self.subTest(row=name):
                rc, out, _err = self.run_hook("SessionEnd", text)
                self.assertEqual((rc, out), (0, ""))
                self.assertTrue(window.is_sealed(self.deps, SID))
        # source の鍵が 2 回ある入力は、未知の値として戻す側に倒す（LD-92 の (1)）
        self.run_hook("SessionEnd", session_input(SID, "SessionEnd"))
        twice = session_input(SID, "SessionStart", {"source": "resume"}).replace('"source":"resume"', '"source":"resume","source":"startup"')
        self.assertEqual(self.run_hook("SessionStart", twice)[:2], (0, ""))
        self.assertTrue(window.is_sealed(self.deps, SID))

    def test_existing_destination_keeps_seal(self):
        # 移し先に何かあれば移さない（このセッションは封印のまま）
        window.create_seal(self.deps, SID, RUN)
        safe_io.ensure_dir(paths.sealed_ended_dir(self.deps), self.roots)
        os.makedirs(self.ended_path())
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd"))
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
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^SEAL_START_FAILED='([^']*)'$", handle.read(), re.M)
        self.assertIsNotNone(match)
        return match.group(1)

    def test_start_failure_is_shown_to_the_user(self):
        # LD-98 の (6): start で封印を戻せなかったときは、SessionStart の出力（systemMessage）の 1 行で利用者に知らせる。
        # 置き場所を確かめられないとき（control/{sid} がフォルダでない）と、移せないとき（記録が通常のファイルでない）の 2 通り
        message = self.start_failed_message()
        self.assertTrue(message.startswith("bug-bounty: "))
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
        # startup（戻さない）・戻すものが無いときは何も出さない
        rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "startup"}))
        self.assertEqual((rc, out), (0, ""))
        os.rmdir(self.ended_path())
        rc, out, _err = self.run_hook("SessionStart", session_input(SID, "SessionStart", {"source": "resume"}))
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
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd"))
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
        rc, out, err = self.run_hook("SessionEnd", session_input(SID, "SessionEnd"))
        self.assertEqual((rc, out), (0, ""))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(os.listdir(elsewhere), [])


# ---- LD-132: /clear の後の新しいセッションへの封印の持ち越し（seal.sh の end〔reason が clear〕と start〔source が clear〕）----

NEW_SID = "8676ca15-0000-4000-8000-000000000002"
NEW_SID2 = "8676ca15-0000-4000-8000-000000000003"
UNKNOWN_RUN = "r00000000T000000Z-00000000"


def clear_input(sid, event, cwd, extra=None):
    """観測（vchecks/I の 3 章）の鍵の SessionEnd・SessionStart の入力（cwd は Claude Code と同じく端末の綴り。JSON の逃がしつき）"""
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": cwd, "hook_event_name": event}
    if event == "SessionEnd":
        data.update({"prompt_id": "p1", "reason": "clear", "scratchpad_dir": "s"})
    else:
        data.update({"scratchpad_dir": "s", "session_title": "t", "source": "clear"})
    data.update(extra or {})
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@unittest.skipIf(BASH is None, "bash が見つからない")
class ClearCarry(SealBase):
    """LD-132 の (1)〜(5): 窓か封印のあるセッションが /clear で終わったら（SessionEnd の reason が clear）、同じ作業フォルダで時間の内に
    始まる新しいセッション（SessionStart の source が clear）に封印を持ち越す。どちらの順でも結ぶ。持ち越した封印は今の封印のモードと
    同じに効く"""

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
                if os.name == "nt" and os.path.isdir(link):
                    os.rmdir(link)
                else:
                    os.remove(link)
            except OSError:
                pass
        SealBase.tearDown(self)

    def run_hook(self, event, text, index=0):
        """hooks.json の command を bash -c で起こす。(終了コード, 標準出力, 標準エラー)"""
        lines_file = os.path.join(self.tmp, "input.json")
        with open(lines_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(self.home_dir)
        env["USERPROFILE"] = self.home_dir
        env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(PLUGIN)
        env["INPUT_FILE"] = safe_io.to_slash(lines_file)
        with open(HOOKS_JSON, encoding="utf-8") as handle:
            command = json.load(handle)["hooks"][event][index]["hooks"][0]["command"]
        script = 'exec <"$INPUT_FILE" || exit 99\n' + command
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        return done.returncode, done.stdout, done.stderr

    def end(self, sid=SID, cwd=None, extra=None):
        return self.run_hook("SessionEnd", clear_input(sid, "SessionEnd", cwd or self.work_a, extra))

    def start(self, sid=NEW_SID, cwd=None, extra=None):
        return self.run_hook("SessionStart", clear_input(sid, "SessionStart", cwd or self.work_a, extra))

    def record(self, kind, sid):
        return os.path.join(self.home, "clear-handoff", kind, sid + ".json")

    def carried_message(self):
        with open(os.path.join(_SCRIPTS, "hooks", "seal.sh"), encoding="utf-8", newline="") as handle:
            match = re.search(r"^SEAL_CLEAR_CARRIED='([^']*)'$", handle.read(), re.M)
        self.assertIsNotNone(match)
        return match.group(1)

    def assert_carried(self, out, sid=NEW_SID, run=RUN, message=True):
        seal, status = window.read_seal(self.deps, sid)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual((seal["session_id"], seal["run_id"]), (sid, run))
        if message:
            self.assertEqual(out.split("\n"), [json.dumps({"systemMessage": self.carried_message()}, ensure_ascii=False, separators=(",", ":")), ""])

    def test_message_text(self):
        # LD-132 の (3): 封印を外す方法・命令・置き場所を書かない。JSON の文字列にそのまま入れる（" と \ と制御文字を含めない）
        message = self.carried_message()
        self.assertTrue(message.startswith("bug-bounty: "))
        for words in ("/clear", "封印しました", "新しいセッション（新しい会話）で作業してください"):
            self.assertIn(words, message)
        for word in ('"', "\\", "seal.json", "sealed-ended", "clear-handoff", "削除", "消して", "外し", "bash", "rm ", "mv "):
            self.assertNotIn(word, message)
        self.assertFalse(any(ord(ch) < 0x20 for ch in message))

    def test_end_then_start(self):
        # 観測の順（SessionEnd が先）: 終わったセッションの封印は sealed-ended へ移り、新しいセッションに同じ run_id の封印を作って知らせる。
        # 結んだ記録は消す
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.end(), (0, "", ""))
        self.assertTrue(safe_io.is_file_nofollow(paths.sealed_ended_path(self.deps, SID)))
        self.assertTrue(os.path.isfile(self.record("ended", SID)))
        rc, out, err = self.start()
        self.assertEqual((rc, err), (0, ""))
        self.assert_carried(out)
        self.assertFalse(os.path.exists(self.record("ended", SID)))
        self.assertFalse(os.path.exists(self.record("started", NEW_SID)))
        # 同じ作業フォルダの次の /clear のセッションは、記録を使い終えたので封印しない
        rc, out, _err = self.start(NEW_SID2)
        self.assertEqual((rc, out), (0, ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))

    def test_start_then_end(self):
        # 逆の順（SessionStart が先）: 新しいセッションは記録を残して始まり（知らせは出せない）、後から来た SessionEnd が封印を持ち越す
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        self.assertTrue(os.path.isfile(self.record("started", NEW_SID)))
        self.assertEqual(self.end(), (0, "", ""))
        self.assert_carried("", message=False)
        self.assertFalse(os.path.exists(self.record("started", NEW_SID)))
        self.assertFalse(os.path.exists(self.record("ended", SID)))

    def test_window_without_seal(self):
        # 窓の印だけのセッション（封印が無い）も持ち越す（run_id は窓の印から）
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
        # reason が clear でない（logout など）なら持ち越さない
        sid3 = "5b82308b-4773-4dea-9424-e47e5e450d33"
        window.create_seal(self.deps, sid3, RUN)
        shutil.rmtree(os.path.join(self.home, "clear-handoff"))
        self.assertEqual(self.end(sid3, extra={"reason": "logout"}), (0, "", ""))
        self.assertFalse(os.path.exists(self.record("ended", sid3)))
        self.assertEqual(self.start("8676ca15-0000-4000-8000-000000000004"), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, "8676ca15-0000-4000-8000-000000000004"))

    def test_out_of_time(self):
        # 時間の外（60 秒より古い記録）の組は結ばない（どちらの向きも）
        window.create_seal(self.deps, SID, RUN)
        self.end()
        path = self.record("ended", SID)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        old = int(json.loads(text)["epoch"]) - 120
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(re.sub(r'"epoch":\d+', '"epoch":%d' % old, text))
        self.assertEqual(self.start(), (0, "", ""))
        self.assertFalse(window.is_sealed(self.deps, NEW_SID))
        started = self.record("started", NEW_SID2)
        self.start(NEW_SID2, self.work_b)
        with open(started, encoding="utf-8") as handle:
            text = handle.read()
        with open(started, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(re.sub(r'"epoch":\d+', '"epoch":%d' % (int(json.loads(text)["epoch"]) - 120), text))
        window.create_seal(self.deps, SID_OTHER, RUN2)
        self.end(SID_OTHER, self.work_b)
        self.assertFalse(window.is_sealed(self.deps, NEW_SID2))

    def test_doubtful_forms_seal(self):
        # 迷う形は封印する側: 読めない記録（その記録は使い終えて消す）・同じ作業フォルダで 2 つの /clear・作業フォルダを決められない入力
        os.makedirs(os.path.dirname(self.record("ended", SID)))
        window.create_seal(self.deps, SID_OTHER, RUN2)
        with open(self.record("ended", SID), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("not json\n")
        rc, out, _err = self.start(cwd=self.work_b)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN)
        self.assertFalse(os.path.exists(self.record("ended", SID)))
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
        # 記録の置き場所を確かめられない（clear-handoff がフォルダでない）ときは、/clear の新しいセッションを封印する（封印する側）
        window.create_seal(self.deps, SID_OTHER, RUN2)
        with open(os.path.join(self.home, "clear-handoff"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("x\n")
        rc, out, err = self.start(cwd=self.work_b)
        self.assertEqual(rc, 0)
        self.assert_carried(out, run=UNKNOWN_RUN)
        self.assertIn("置き場所を確かめられない", err)

    def test_cwd_is_compared_by_real_path(self):
        # 作業フォルダは実体パスでそろえる（リンク・junction を通した綴りでも結ぶ）。Windows は大文字小文字によらない
        link = os.path.join(self.tmp, "proj-link")
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(self.work_a, link)
        else:
            os.symlink(self.work_a, link, target_is_directory=True)
        self.links.append(link)
        window.create_seal(self.deps, SID, RUN)
        self.end(cwd=link)
        rc, out, _err = self.start(cwd=self.work_a.upper() if os.name == "nt" else self.work_a)
        self.assertEqual(rc, 0)
        self.assert_carried(out)

    def test_carried_seal_works_like_a_seal(self):
        # LD-132 の (1)・(4): 持ち越した封印は今の封印のモードと同じ（サブエージェントの呼び出しは道具によらず止め〔L-1〕、メインのモデルの
        # Bash は止め、読み取りの道具は通す）。bash の段（hooks.json の PreToolUse の command）と python の段の両方で確かめる
        window.create_seal(self.deps, SID, RUN)
        self.end()
        self.start()
        agent = {"agent_id": "ae4ccda1121407e68", "agent_type": "bbv-bg2:slow-reader"}
        rows = (
            ("Read", {"file_path": "C:/x/a.txt"}, {}, 0, "allow.sealed_fast"),
            ("Read", {"file_path": "C:/x/a.txt"}, agent, 2, "deny.sealed"),
            ("Grep", {"pattern": "x", "path": "C:/src"}, agent, 2, "deny.sealed"),
            ("SubagentHandback", {"message": "m"}, agent, 2, "deny.sealed"),
            ("Bash", {"command": "rm -rf /"}, {}, 2, "deny.sealed"),
            ("Write", {"file_path": "C:/x/a.txt", "content": "c"}, {}, 2, "deny.sealed"),
        )
        allow = guard.load_allowlist()
        for tool, tool_input, extra, code, verdict in rows:
            with self.subTest(tool=tool, extra=bool(extra)):
                raw = hook_input(tool, tool_input, sid=NEW_SID, **extra)
                rc, out, err = self.run_hook("PreToolUse", raw.decode("utf-8"))
                self.assertEqual((rc, out), (code, ""))
                if code == 2:
                    self.assertIn(guard.SEAL_LINES[0], err)
                decision = guard.decide_window(raw, NEW_SID, self.deps, ROOT, allow)
                self.assertEqual(decision.code, verdict)


if __name__ == "__main__":
    unittest.main()
