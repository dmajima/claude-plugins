# 窓の許可名のファイルと hooks.json・guard.sh の一致の試験（08-impl-contracts の 3.2・3.3・5.11。AC-12・INV-51・AC-55）
# - window-allowlist.json の形・許可名・agents の欄が agents/ のファイル名と一致すること（INV-51）
# - bb_forms・canary_form・close_form が entry/dispatch の 3.2 の表と同じ正規表現であること
# - guard.sh の定数（高速許可・B32 の REST・entry_relative）が JSON と一致すること
# - hooks.json の形（shell bash・PreToolUse と PostToolUse は timeout 30・SessionStart と SessionEnd は 10〔LD-121 の (4)〕・一段目の
#   ホームの規則〔LD-120 の (1)〕）と、onFailure を使わないこと（OP-11）
# - guard.sh のシェルの道具の名前・側・鍵の一覧と締め切りの定数が、許可名の /2 の command_tools と guard.py と同じこと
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

from core import askbind, envpolicy, paths, schema, window  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402

PLUGIN = paths.plugin_root()
ALLOWLIST = os.path.join(PLUGIN, "references", "safety", "window-allowlist.json")
HOOKS_JSON = os.path.join(PLUGIN, "hooks", "hooks.json")
GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")
SEAL_SH = os.path.join(_SCRIPTS, "hooks", "seal.sh")
TEST_HOOKS_SH = os.path.join(_SCRIPTS, "hooks", "tests", "test_hooks.sh")
# B03（canary check）は窓が開く前に 1 回だけ走るので窓の許可形に入れない（LD-87 の (5)）
WINDOW_FORMS = ["B%02d" % number for number in range(4, 32)]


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
        self.assertEqual(self.data["schema"], "bb.window-allowlist/2")
        # AskUserQuestion は回答の欄（answers・annotations）を確かめるので高速経路に入れない（LD-86 の (2)）
        self.assertEqual(self.data["fast_path"], ["Read", "Grep", "Glob", "ToolSearch", "SubagentHandback", "TaskStop"])
        self.assertEqual(self.data["progress_tools"], [])
        self.assertEqual(self.data["conditional"], {"Bash": "bb_forms", "PowerShell": "bb_forms", "Write": "write_areas", "Agent": "agents", "Skill": "skills",
                                                    "AskUserQuestion": "ask_fields"})
        self.assertEqual(self.data["ask_denied_keys"], ["answers", "annotations"])
        # LD-95 の (3): AskUserQuestion の入力で許可する欄（直下・問・選択肢。問の正規形の欄〔askbind〕と同じ並び）
        self.assertEqual(self.data["ask_input_keys"], ["questions"])
        self.assertEqual(self.data["ask_question_keys"], list(askbind.QUESTION_FIELDS))
        self.assertEqual(self.data["ask_option_keys"], list(askbind.OPTION_FIELDS))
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
        # 封印のモードで通す B31 の形（LD-87 の (2)）は bb_forms の B31 と同じ
        self.assertEqual(shell_constant(self.text, "GUARD_END_REST"), [item["re"] for item in self.data["bb_forms"] if item["id"] == "B31"][0])
        self.assertEqual(guard.SEAL_END_FORM_ID, "B31")
        self.assertEqual(shell_constant(self.text, "GUARD_ENTRY_RELATIVE"), self.data["entry_relative"])
        # 高速経路で読む先頭（0.3 の定数）・作成からの窓の最長（core/window と同じ）・python の段の入力の上限（0.3 の定数）
        self.assertEqual(self.number("GUARD_HEAD_MAX"), 4096)
        self.assertEqual(self.number("GUARD_WINDOW_MAX_S"), window.WINDOW_MAX_S)
        self.assertEqual(self.number("GUARD_FILE_MAX"), 65536)
        self.assertEqual(self.number("GUARD_ENTRY_MAX"), 1024)
        self.assertEqual(guard.INPUT_LIMIT, 262144)

    def test_seal_constants(self):
        # rev-impl-tests の Major 3: seal.sh の先頭の上限も guard.sh と同じ 4,096 バイトで、どちらも LC_ALL=C（バイト単位）で読む
        seal = read_text(SEAL_SH)
        self.assertEqual(self.number("SEAL_HEAD_MAX", seal), 4096)
        self.assertEqual(self.number("SEAL_FILE_MAX", seal), 65536)
        for text in (self.text, seal):
            self.assertRegex(text, r"(?m)^LC_ALL=C$")

    def number(self, name, text=None):
        match = re.search(r"^%s=(\d+)$" % name, self.text if text is None else text, re.M)
        self.assertIsNotNone(match, name)
        return int(match.group(1))

    def test_ask_constant(self):
        # LD-95 の (3): 封印のモードの bash の段の AskUserQuestion の形（骨組みの正規表現）の鍵は、許可する欄の一覧の名前だけで、
        # 問と選択肢の鍵の並びは一覧の並び（問の正規形）と同じ
        value = shell_constant(self.text, "GUARD_ASK_RE")
        self.assertIsNotNone(value)
        keys = re.findall(r"@([A-Za-z_]+):", value)
        allowed = self.data["ask_input_keys"] + self.data["ask_question_keys"] + self.data["ask_option_keys"]
        self.assertEqual(set(keys), set(allowed))
        self.assertEqual(keys[0], "questions")
        first_question = keys[1 : 1 + len(self.data["ask_question_keys"]) + 2 * len(self.data["ask_option_keys"])]
        self.assertEqual([key for key in first_question if key in self.data["ask_question_keys"]], self.data["ask_question_keys"])
        self.assertEqual([key for key in first_question if key in self.data["ask_option_keys"]][: len(self.data["ask_option_keys"])],
                         self.data["ask_option_keys"])
        for word in self.data["ask_denied_keys"]:
            self.assertNotIn(word, value)
        self.assertIsNotNone(shell_constant(self.text, "GUARD_RE_SK_STR"))
        self.assertIsNotNone(shell_constant(self.text, "GUARD_RE_SK_OTHER"))

    def test_command_tool_constants(self):
        # 13-desktop-contracts の 6 章: guard.sh の GUARD_RE_CMD_HEAD の道具の名前・側の名前・鍵の一覧は、許可名の /2 の command_tools と同じ
        tools = self.data["command_tools"]
        head = shell_constant(self.text, "GUARD_RE_CMD_HEAD")
        match = re.search(r'"tool_name"\[\[:space:\]\]\*:\[\[:space:\]\]\*"\(([^)]*)\)"', head)
        self.assertIsNotNone(match)
        self.assertEqual(sorted(match.group(1).split("|")), sorted(tools))
        for side, name in (("host", "GUARD_HOST_TOOLS"), ("vm", "GUARD_VM_TOOLS")):
            with self.subTest(side=side):
                self.assertEqual(shell_constant(self.text, name).split(" "), sorted(tool for tool, spec in tools.items() if spec["side"] == side))
        pairs = dict(item.split("=", 1) for item in shell_constant(self.text, "GUARD_INPUT_KEYS").split(" "))
        self.assertEqual(sorted(pairs), sorted(tools))
        for tool, spec in tools.items():
            with self.subTest(tool=tool):
                self.assertEqual(pairs[tool].split(","), spec["input_keys"])
        # 錨の無いセッションのシェル（guard.py の定数）も同じ
        self.assertEqual(sorted(guard.COMMAND_TOOLS), sorted(tool for tool, spec in tools.items() if spec["side"] == "host"))

    def test_split_constants(self):
        # 分かれた形の canary の段: B02 の REST・候補の順（面の表の cowork.hook_base_sources）・締め切り 25 秒・版の上限
        self.assertEqual(shell_constant(self.text, "GUARD_CANARY_REST"), self.data["canary_form"]["re"])
        profiles = read_json(os.path.join(PLUGIN, "references", "safety", "surface-profiles.json"))
        self.assertEqual(shell_constant(self.text, "GUARD_BASE_SOURCES").split(" "), profiles["surfaces"]["cowork"]["hook_base_sources"]["value"])
        self.assertEqual(self.number("GUARD_SPLIT_DEADLINE_S"), 25)
        self.assertEqual(self.number("GUARD_CLIENT_MAX_S"), 3)
        self.assertLess(self.number("GUARD_SPLIT_DEADLINE_S"), 30)

    def test_deadline_constants(self):
        # LD-121: 締め切り 20 秒と python の予算の幅 3 秒は、bash の段と python の段で同じ。hooks.json の timeout（30 秒）より短い
        self.assertEqual(self.number("GUARD_DEADLINE_S"), guard.DEADLINE_S)
        self.assertEqual(guard.DEADLINE_S, 20)
        self.assertEqual(self.number("GUARD_BUDGET_MARGIN_S"), guard.BUDGET_MARGIN_S)
        self.assertEqual(guard.BUDGET_MARGIN_S, 3)
        self.assertLessEqual(guard.REMAIN_MAX_S, 60)

    def test_exit_codes_only_0_and_2(self):
        # フックの終了コードは 0 か 2 だけ（2.4）。封印のフック（SessionEnd・SessionStart）は止めないので 0 だけ。trap の文字列の
        # 中の exit（見張りの子の `exit 0'`）も数える（引用符と ; で切る）
        pattern = r"\bexit\s+([^\s;'\"]+)"
        codes = set(re.findall(pattern, self.text))
        self.assertEqual(codes, {"0", "2"})
        self.assertEqual(set(re.findall(pattern, read_text(SEAL_SH))), {"0"})

    def test_seal_lines_agree(self):
        # 封印のモードの理由文（2 行）は bash の段と python の段で同じ（LD-87 の (2)。解除の方法・命令を書かない）
        first = guard.SEAL_LINES[0][len("bug-bounty: "):]
        self.assertTrue(guard.SEAL_LINES[0].startswith("bug-bounty: "))
        self.assertIn('guard_note "%s"' % first, self.text)
        self.assertIn("printf '%%s\\n' \"%s\" >&2" % guard.SEAL_LINES[1], self.text)
        for line in guard.SEAL_LINES:
            for word in ("window close", "bash \"", "seal.json", "sealed-ended", "削除", "消して"):
                self.assertNotIn(word, line)


class HooksJson(unittest.TestCase):
    # PreToolUse（窓と封印の検査。分かれた形の仮想マシンのシェルの入り口〔12 の 3.4.4〕を足して 2 本）・PostToolUse（AskUserQuestion の
    # 回答の記録。LD-86 の (1)）・SessionEnd と SessionStart（封印を移す・戻す。LD-87 の (3)(4)）
    EVENTS = ["PreToolUse", "PostToolUse", "SessionEnd", "SessionStart"]
    MATCHERS = {"PreToolUse": ["*", "mcp__workspace__bash"], "PostToolUse": ["AskUserQuestion"]}
    # 12 の 3.4.4: 仮想マシンのシェルだけの入り口（一段目なし。BASH_ENV・ENV の有無の印を split の後ろに付ける）
    SPLIT_COMMAND = 'f="${BASH_ENV+B}${ENV+E}"; BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "split$f"'
    # LD-121 の (4): PreToolUse と PostToolUse は 30 秒（guard.sh の締め切り 20 秒より長い）、SessionStart・SessionEnd は 10 秒のまま
    TIMEOUTS = {"PreToolUse": 30, "PostToolUse": 30, "SessionEnd": 10, "SessionStart": 10}
    # LD-120 の補い 3（LD-128 の (1)）: 4 つの一段目は同じ規則でホームを決める（guard.sh・seal.sh・bb.sh と同じ。test_hooks.sh の
    # hk-home で振る舞いを突き合わせる）。MSYS・Cygwin は USERPROFILE だけ（HOME の値は使わない）。ホームを確かめられなければ、印を
    # 探さずに 0
    HOME_RULE = ('if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then h=${USERPROFILE:-}; [ -n "$h" ] && [ -d "$h" ] || exit 0; '
                 'else h=${HOME:-}; [ -n "$h" ] || exit 0; fi; ')
    BASE = '"$h"/.claude/.local/plugins/bug-bounty/'

    def setUp(self):
        self.data = read_json(HOOKS_JSON)

    def hook_of(self, event, index=0):
        entries = self.data["hooks"][event]
        self.assertEqual(len(entries), len(self.MATCHERS.get(event, [None])))
        self.assertEqual(len(entries[index]["hooks"]), 1)
        return entries[index], entries[index]["hooks"][0]

    def test_events_and_hook_shape(self):
        self.assertEqual(sorted(self.data), ["description", "hooks"])
        self.assertEqual(list(self.data["hooks"]), self.EVENTS)
        for event in self.EVENTS:
            for index in range(len(self.MATCHERS.get(event, [None]))):
                with self.subTest(event=event, index=index):
                    entry, hook = self.hook_of(event, index)
                    self.assertEqual(sorted(hook), ["command", "shell", "timeout", "type"])
                    self.assertEqual((hook["type"], hook["shell"], hook["timeout"]), ("command", "bash", self.TIMEOUTS[event]))
                    if event in self.MATCHERS:
                        self.assertEqual(entry["matcher"], self.MATCHERS[event][index])
                    else:
                        # source・reason の絞り込みは seal.sh が入力で行う（matcher に頼らない）
                        self.assertEqual(sorted(entry), ["hooks"])
                    if entry.get("matcher") == "mcp__workspace__bash":
                        self.assertEqual(hook["command"], self.SPLIT_COMMAND)
                    else:
                        self.assertIn(self.HOME_RULE + "for m in ", hook["command"])

    def test_split_entry_matches_vm_tools(self):
        # 13-desktop-contracts の 6 章: matcher が * でない PreToolUse の入り口の名前の集合は、command_tools の side が vm の名前の集合と同じ
        tools = read_json(ALLOWLIST)["command_tools"]
        vm = sorted(name for name, spec in tools.items() if spec["side"] == "vm")
        entries = [entry for entry in self.data["hooks"]["PreToolUse"] if entry["matcher"] != "*"]
        self.assertEqual([sorted(entry["matcher"].split("|")) for entry in entries], [vm])
        # 一段目が無いので、guard.sh の split の段が L6 の条件をすべて確かめる（ほかは 0）。外部の命令と入力の読み取りを含まない
        command = entries[0]["hooks"][0]["command"]
        for forbidden in ("$(", "`", "read ", "cat", "python", ">", "<", "for "):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, command)

    def test_no_on_failure(self):
        self.assertNotIn("onFailure", read_text(HOOKS_JSON))

    def assert_builtins_only(self, command):
        # 記録が無ければ bash の組み込みだけ（入力を読まず・外部プロセスと 2 つ目の bash を起動せずに exit 0）
        self.assertTrue(command.endswith("; done; exit 0"))
        for forbidden in ("$(", "`", "read ", "cat", "python", ">", "<"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, command)
        # パイプを使わない（「-e か -L」の || は使う。LD-92 の (3)）
        self.assertNotIn("|", command.replace("||", ""))
        # 一段目の存在の判定は -e か -L（壊れた・フォルダの記録も記録として起こす。-f を使わない）
        self.assertNotIn("[ -f ", command)
        self.assertIn('if [ -e "$m" ] || [ -L "$m" ]; then', command)

    def test_command_shape(self):
        command = self.hook_of("PreToolUse")[1]["command"]
        self.assertTrue(command.startswith('f="${BASH_ENV+B}${ENV+E}"; ' + self.HOME_RULE + 'for m in '))
        self.assertIn(self.BASE + "control/*/window.json", command)
        # 封印（LD-87 の (4)）があるときも guard.sh を起動する（窓の印・pending と同じ扱い）
        self.assertIn(self.BASE + "control/*/seal.json", command)
        self.assertIn(self.BASE + "pending/*.json", command)
        # 分かれた形の錨（12 の 3.4.4）があるときも guard.sh を起動する
        self.assertIn(self.BASE + "control/*/split.json", command)
        # 2 つ目の bash は特権モード（-p）: 環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（LD-56 の (2)）
        self.assertIn('BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "$f"', command)
        self.assert_builtins_only(command)

    def test_post_tool_use_command(self):
        # 窓の印か錨があるときだけ guard.sh を post で起こす（封印・pending だけでは起こさない。記録は窓が開いているときだけ。錨の
        # あるセッションは端末の窓の写しで判定する）
        command = self.hook_of("PostToolUse")[1]["command"]
        self.assertEqual(
            command,
            self.HOME_RULE + 'for m in %scontrol/*/window.json %scontrol/*/split.json; do if [ -e "$m" ] || [ -L "$m" ]; then '
            'BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" post; fi; done; exit 0' % (self.BASE, self.BASE),
        )
        self.assert_builtins_only(command)

    def test_session_commands(self):
        # SessionEnd は封印か錨（封印の無い錨も消す）があるとき、SessionStart は終わったセッションの封印があるとき（錨は封印と一緒に戻す）
        end_globs = "control/*/seal.json %scontrol/*/split.json" % self.BASE
        for event, glob, arg in (("SessionEnd", end_globs, "end"), ("SessionStart", "sealed-ended/*.json", "start")):
            with self.subTest(event=event):
                command = self.hook_of(event)[1]["command"]
                self.assertEqual(
                    command,
                    self.HOME_RULE + 'for m in %s%s; do if [ -e "$m" ] || [ -L "$m" ]; then BASH_ENV= ENV= exec "$BASH" -p '
                    '"${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/seal.sh" %s; fi; done; exit 0' % (self.BASE, glob, arg),
                )
                self.assert_builtins_only(command)
                self.assertTrue(os.path.isfile(os.path.join(_SCRIPTS, "hooks", "seal.sh")))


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
        for path in (GUARD_SH, SEAL_SH, TEST_HOOKS_SH):
            for number, line in self.code_lines(path):
                for pattern in self.PATTERNS:
                    with self.subTest(file=os.path.basename(path), line=number, pattern=pattern):
                        self.assertIsNone(re.search(pattern, line), line)

    def test_lf_and_shebang(self):
        for path in (GUARD_SH, SEAL_SH, TEST_HOOKS_SH):
            with self.subTest(file=os.path.basename(path)):
                text = read_text(path)
                self.assertNotIn("\r", text)
                self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
