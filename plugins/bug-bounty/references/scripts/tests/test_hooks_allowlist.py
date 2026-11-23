# 窓の許可名のファイルと hooks.json・guard.sh の一致の試験（08-impl-contracts の 3.2・3.3・5.11。AC-12・INV-51・AC-55）
# - window-allowlist.json の形・許可名・agents の欄が agents/ のファイル名と一致すること（INV-51）
# - bb_forms・canary_form・close_form が entry/dispatch の 3.2 の表と同じ正規表現であること
# - guard.sh の定数（高速許可・B32 の REST・entry_relative）が JSON と一致すること
# - hooks.json が PreToolUse 1 本・matcher "*"・shell bash・timeout 10 で、onFailure を使わないこと（OP-11）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy, paths, schema, window  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402

PLUGIN = paths.plugin_root()
ALLOWLIST = os.path.join(PLUGIN, "references", "safety", "window-allowlist.json")
HOOKS_JSON = os.path.join(PLUGIN, "hooks", "hooks.json")
GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")
TEST_HOOKS_SH = os.path.join(_SCRIPTS, "hooks", "tests", "test_hooks.sh")
WINDOW_FORMS = ["B%02d" % number for number in range(3, 32)]


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def shell_constant(text, name):
    """guard.sh の「NAME='値'」の 1 行の値"""
    match = re.search(r"^%s='([^']*)'$" % re.escape(name), text, re.M)
    return match.group(1) if match else None


class AllowlistFile(unittest.TestCase):
    def setUp(self):
        self.data = read_json(ALLOWLIST)

    def test_names_from_observation(self):
        # 5.11 の形（観測した道具名。進捗の道具は観測するまで入れない〔LD-41〕）。Skill は完全一致の照合（LD-56 の (3)）
        self.assertEqual(self.data["schema"], "bb.window-allowlist/1")
        self.assertEqual(self.data["fast_path"], ["Read", "Grep", "Glob", "ToolSearch", "AskUserQuestion", "SubagentHandback", "TaskStop"])
        self.assertEqual(self.data["progress_tools"], [])
        self.assertEqual(self.data["conditional"], {"Bash": "bb_forms", "PowerShell": "bb_forms", "Write": "write_areas", "Agent": "agents", "Skill": "skills"})
        self.assertEqual(self.data["always_deny"], ["Edit", "MultiEdit", "NotebookEdit"])
        self.assertEqual(self.data["probe_form_id"], "B26")
        for name in ("Task", "WebFetch", "WebSearch", "CronCreate", "RemoteTrigger", "EnterWorktree", "Monitor", "TodoWrite"):
            with self.subTest(name=name):
                self.assertNotIn(name, guard.Allowlist(self.data).names)

    def test_agents_match_agent_files(self):
        # INV-51: agents の欄は agents/ のファイル名と一致する（名前空間つき）
        files = sorted(name[: -len(".md")] for name in os.listdir(os.path.join(PLUGIN, "agents")) if name.endswith(".md"))
        self.assertEqual(sorted(self.data["agents"]), ["bug-bounty:" + name for name in files])
        self.assertEqual(len(files), 4)
        # Agent の tool_input の鍵は観測した 4 つだけ（V17。isolation・model などは許さない）
        self.assertEqual(sorted(self.data["agent_input_keys"]), ["description", "prompt", "run_in_background", "subagent_type"])

    def test_skills_are_the_eight(self):
        # LD-56 の (3): bug-bounty: 付きの 8 つ（1.1 の木）。skills/ にあるフォルダはすべて入っている
        eight = ["orchestrator-audit", "audit-scope", "audit-static", "audit-config", "audit-deps", "audit-report", "audit-retest", "maintain-references"]
        self.assertEqual(self.data["skills"], ["bug-bounty:" + name for name in eight])
        folders = [name for name in os.listdir(os.path.join(PLUGIN, "skills")) if os.path.isfile(os.path.join(PLUGIN, "skills", name, "SKILL.md"))]
        self.assertTrue(folders)
        for name in folders:
            with self.subTest(skill=name):
                self.assertIn("bug-bounty:" + name, self.data["skills"])

    def test_forms_match_dispatch(self):
        self.assertEqual([item["id"] for item in self.data["bb_forms"]], WINDOW_FORMS)
        for item in self.data["bb_forms"]:
            with self.subTest(form=item["id"]):
                self.assertEqual([item["re"]], dispatch.rest_regexes(item["id"]))
        self.assertEqual(self.data["canary_form"], {"id": "B02", "re": dispatch.rest_regexes("B02")[0]})
        self.assertEqual(self.data["close_form"], {"id": "B32", "re": dispatch.rest_regexes("B32")[0]})

    def test_write_areas_and_entry(self):
        self.assertEqual(self.data["write_areas"]["inbox_name_re"], schema.INBOX_NAME)
        self.assertEqual(self.data["entry_relative"], "references/scripts/entry/bb.sh")
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, *self.data["entry_relative"].split("/"))))

    def test_no_backslash_and_lf(self):
        text = read_text(ALLOWLIST)
        self.assertNotIn("\\", text)
        self.assertNotIn("\r", text)
        self.assertLessEqual(text.count("\n"), 300)


class GuardShellConstants(unittest.TestCase):
    def setUp(self):
        self.text = read_text(GUARD_SH)
        self.data = read_json(ALLOWLIST)

    def test_fast_path_constant(self):
        value = shell_constant(self.text, "GUARD_FAST_PATH")
        self.assertEqual(value.split(" "), self.data["fast_path"] + self.data["progress_tools"])

    def test_close_and_entry_constants(self):
        self.assertEqual(shell_constant(self.text, "GUARD_CLOSE_REST"), self.data["close_form"]["re"])
        self.assertEqual(shell_constant(self.text, "GUARD_ENTRY_RELATIVE"), self.data["entry_relative"])
        # 高速経路で読む先頭（0.3 の定数）・作成からの窓の最長（core/window と同じ）・python の段の入力の上限（0.3 の定数）
        self.assertEqual(self.number("GUARD_HEAD_MAX"), 4096)
        self.assertEqual(self.number("GUARD_WINDOW_MAX_S"), window.WINDOW_MAX_S)
        self.assertEqual(self.number("GUARD_FILE_MAX"), 65536)
        self.assertEqual(self.number("GUARD_ENTRY_MAX"), 1024)
        self.assertEqual(guard.INPUT_LIMIT, 262144)

    def number(self, name):
        match = re.search(r"^%s=(\d+)$" % name, self.text, re.M)
        self.assertIsNotNone(match, name)
        return int(match.group(1))

    def test_exit_codes_only_0_and_2(self):
        # フックの終了コードは 0 か 2 だけ（2.4）
        codes = set(re.findall(r"\bexit\s+(\S+)", self.text))
        self.assertEqual(codes, {"0", "2"})


class HooksJson(unittest.TestCase):
    def setUp(self):
        self.data = read_json(HOOKS_JSON)

    def test_one_pre_tool_use_hook(self):
        self.assertEqual(sorted(self.data), ["description", "hooks"])
        self.assertEqual(list(self.data["hooks"]), ["PreToolUse"])
        entries = self.data["hooks"]["PreToolUse"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["matcher"], "*")
        self.assertEqual(len(entries[0]["hooks"]), 1)
        hook = entries[0]["hooks"][0]
        self.assertEqual(sorted(hook), ["command", "shell", "timeout", "type"])
        self.assertEqual((hook["type"], hook["shell"], hook["timeout"]), ("command", "bash", 10))

    def test_no_on_failure(self):
        self.assertNotIn("onFailure", read_text(HOOKS_JSON))

    def test_command_shape(self):
        # 窓の外は bash の組み込みだけ（入力を読まず・外部プロセスと 2 つ目の bash を起動せずに exit 0）
        command = self.data["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertTrue(command.startswith('f="${BASH_ENV+B}${ENV+E}"; for m in '))
        self.assertIn('"${HOME:-}"/.claude/.local/plugins/bug-bounty/control/*/window.json', command)
        self.assertIn('"${HOME:-}"/.claude/.local/plugins/bug-bounty/pending/*.json', command)
        # 2 つ目の bash は特権モード（-p）: 環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（LD-56 の (2)）
        self.assertIn('BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "$f"', command)
        self.assertTrue(command.endswith("; done; exit 0"))
        for forbidden in ("$(", "`", "read ", "cat", "python", "|", ">", "<"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, command)


class DangerousEnvironment(unittest.TestCase):
    """LD-56 の (2): フックの bash を乗っ取る変数を TARGET_ENV_OVERRIDE の集合と、窓を開かない条件（env_flags）に足した"""

    NAMES = ("BASH_FUNC_exec%%", "BASH_FUNC_[%%", "bash_func_x%%", "SHELLOPTS", "BASHOPTS", "PS4", "shellopts")

    def test_override_set(self):
        for name in self.NAMES:
            with self.subTest(name=name):
                self.assertTrue(envpolicy.is_dangerous_override(name))
                self.assertFalse(envpolicy.is_scrub_target(name))
        for name in ("PS1", "PS4X", "MY_SHELLOPTS", "BASH", "BASH_VERSION", "FUNC_BASH_x"):
            with self.subTest(name=name):
                self.assertFalse(envpolicy.is_dangerous_override(name))

    def test_hook_env_flags(self):
        self.assertEqual(envpolicy.hook_env_flags({}), "")
        self.assertEqual(envpolicy.hook_env_flags({"PATH": "x", "PS1": "x", "SHELLOPTS_X": "x"}), "")
        self.assertEqual(envpolicy.hook_env_flags({"BASH_FUNC_a%%": "x"}), "F")
        self.assertEqual(envpolicy.hook_env_flags({"PS4": "x", "BASHOPTS": "x", "SHELLOPTS": "x", "BASH_FUNC_a%%": "x"}), "FSOP")
        self.assertEqual(envpolicy.hook_env_flags({"ps4": "x"}), "P")

    def test_reason_text_lists_the_set(self):
        book = read_json(os.path.join(PLUGIN, "references", "severity", "reason-codes.json"))
        what = [item["what"] for item in book["items"] if item["code"] == "TARGET_ENV_OVERRIDE"][0]
        for name in ("BASH_FUNC_*", "SHELLOPTS", "BASHOPTS", "PS4", "BASH_ENV", "HOME"):
            with self.subTest(name=name):
                self.assertIn(name, what)

    def test_create_window_refuses_dot_session(self):
        # hooks.json の control/*/window.json の走査に掛からない「.」で始まる名前は窓の鍵にしない
        for sid in (".hidden", "..", "."):
            with self.subTest(sid=sid):
                with self.assertRaises(window.WindowUnsafe):
                    window.create_window(None, sid, "r20261123T010203Z-1a2b3c4d", "audit", {}, "x", {}, {})


class ShellSyntax(unittest.TestCase):
    """bash 4 以降の構文を使わない（AC-55。checks/sh_rules.py の前に、フックの 2 ファイルだけを確かめる）"""

    PATTERNS = (
        r"\b(declare|local|typeset)\s+-[A-Za-z]*[An]",
        r"\b(mapfile|readarray|coproc)\b",
        r"\$\{[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?(,,?|\^\^?)",
        r"\$\{[A-Za-z_][A-Za-z0-9_]*@[QEPAaKk]\}",
        r"\bread\b[^\n#]*\s-[A-Za-z]*N",
        r"\bread\b[^\n#]*-t\s*[0-9]*\.[0-9]",
        r"&>>",
        r"\|&",
        r"\[\[\s+-v\s",
        r"\b(EPOCHREALTIME|EPOCHSECONDS|BASHPID)\b",
        r"printf\s+['\"]%\(",
        r"\bshopt\s+-s\s+globstar\b",
        r";;&|;&",
        r"\bwait\s+-n\b",
    )

    def code_lines(self, path):
        for number, line in enumerate(read_text(path).split("\n"), start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            yield number, line

    def test_no_bash4_constructs(self):
        for path in (GUARD_SH, TEST_HOOKS_SH):
            for number, line in self.code_lines(path):
                for pattern in self.PATTERNS:
                    with self.subTest(file=os.path.basename(path), line=number, pattern=pattern):
                        self.assertIsNone(re.search(pattern, line), line)

    def test_lf_and_shebang(self):
        for path in (GUARD_SH, TEST_HOOKS_SH):
            with self.subTest(file=os.path.basename(path)):
                text = read_text(path)
                self.assertNotIn("\r", text)
                self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
