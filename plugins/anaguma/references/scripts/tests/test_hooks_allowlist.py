# 診断区間の許可名のファイルと hooks.json・guard.sh の一致の試験（08-impl-contracts の 3.2・3.3・5.11。AC-12・INV-51・AC-55）
# - window-allowlist.json の形・許可名・agents の欄が agents/ のファイル名と一致すること（INV-51）
# - bb_forms・canary_form・close_form が entry/dispatch の 3.2 の表と同じ正規表現であること
# - guard.sh の定数（高速許可・B32 の REST・entry_relative）が JSON と一致すること
# - hooks.json の形（shell bash・PreToolUse と PostToolUse は timeout 30・SessionStart と SessionEnd は 10〔LD-121 の (4)〕・一段目の
#   ホームの規則〔LD-120 の (1)〕）と、onFailure を使わないこと（OP-11）
# - guard.sh のシェルの道具の名前・鍵の一覧と締め切りの定数が、許可名の /2 の command_tools と guard.py と同じこと
# - LD-129 の (4)・LD-133 の (A)（x20 の M3）: 進捗の道具（progress_tools）は、フックの環境の CLAUDE_CODE_ENTRYPOINT が
#   progress_entrypoints（claude-desktop）のときだけ、guard.py と guard.sh の bash の段（診断区間の中の高速経路・封印のモード）が通すこと
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from checks import sh_rules  # noqa: E402
from core import askbind, envpolicy, names, paths, schema, surface, window  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402
from inventory import work  # noqa: E402
from test_entry_bbsh import BASH  # noqa: E402  （Git Bash か POSIX の bash の探し方は bb.sh の試験と同じ）
from test_hooks_guard import ROOT, RUN, SID, GuardBase, hook_input  # noqa: E402  （診断区間と封印の偽物は guard の試験と同じ）

PLUGIN = paths.plugin_root()
ALLOWLIST = os.path.join(PLUGIN, "references", "safety", "window-allowlist.json")
HOOKS_JSON = os.path.join(PLUGIN, "hooks", "hooks.json")
GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")
SEAL_SH = os.path.join(_SCRIPTS, "hooks", "seal.sh")
TEST_HOOKS_SH = os.path.join(_SCRIPTS, "hooks", "tests", "test_hooks.sh")
# B03（canary check）は診断区間が始まる前に 1 回だけ走るので診断区間の許可形に入れない（LD-87 の (5)）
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
        # LD-129 の (4): Desktop の Code の面でモデルが自分で呼ぶ、画面の計画と締めくくりの表示だけの道具（vchecks/D の観測）
        self.assertEqual(self.data["progress_tools"], ["mcp__ccd_turn__update_plan", "mcp__ccd_turn__wrap_up"])
        self.assertEqual((self.data["observed"]["client_version"], self.data["observed"]["date"]), ("2.1.330", "2026-11-30"))
        self.assertIn("Desktop 6.28899.6", self.data["observed"]["source"])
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
        self.assertEqual(sorted(self.data["agents"]), [names.qualified(name) for name in files])
        self.assertEqual(len(files), 4)
        # packet の subagent_type（inventory/work.py の名前空間と担当の名前）は許可名の agents の中
        self.assertEqual(work.AGENT_NAMESPACE, names.NAMESPACE)
        self.assertEqual(sorted(work.AGENT_NAMESPACE + agent for agent in work.AGENTS.values()), sorted(self.data["agents"]))
        # Agent の tool_input の鍵は観測した 4 つだけ（V17。isolation・model などは許さない）
        self.assertEqual(sorted(self.data["agent_input_keys"]), ["description", "prompt", "run_in_background", "subagent_type"])

    def test_skills_are_the_eight(self):
        # LD-56 の (3): 本プラグインの名前空間（core/names.py の NAMESPACE）付きの 8 つ（1.1 の木）。skills/ にあるフォルダはすべて入っている
        eight = ["orchestrator-audit", "audit-scope", "audit-static", "audit-config", "audit-deps", "audit-report", "audit-retest", "maintain-references"]
        self.assertEqual(self.data["skills"], [names.qualified(name) for name in eight])
        folders = [name for name in os.listdir(os.path.join(PLUGIN, "skills")) if os.path.isfile(os.path.join(PLUGIN, "skills", name, "SKILL.md"))]
        self.assertTrue(folders)
        for name in folders:
            with self.subTest(skill=name):
                self.assertIn(names.qualified(name), self.data["skills"])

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


class ProgressTools(GuardBase):
    """LD-129 の (4)・LD-133 の (A)（x20 の M3）: progress_tools の 2 つの名前は、フックの環境の CLAUDE_CODE_ENTRYPOINT が
    progress_entrypoints（claude-desktop）と完全に同じときだけ、診断区間の中（allow.fast）と封印のモード（allow.sealed_fast）で通す（パスの欄を
    持たないので入力によらない）。ほかの面（cli・sdk-cli・値が無い・大文字小文字や空白の違う値）では、診断区間の中は許可の一覧の外
    （deny.not_allowed）、封印のモードは止める（deny.sealed）。同じ面の Desktop の道具のほかの名前（mcp__ccd_session__ など）は面によらず止める"""

    NAMES = ("mcp__ccd_turn__update_plan", "mcp__ccd_turn__wrap_up")
    # 観測した入力の鍵（vchecks/D の bbv-d の記録の Pre の tool_input）
    INPUTS = {"mcp__ccd_turn__update_plan": {"items": [{"content": "x", "status": "pending"}], "scope": "turn", "advance": True},
              "mcp__ccd_turn__wrap_up": {"recap": "x"}}
    DESKTOP = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
    OTHERS = ({}, {"CLAUDE_CODE_ENTRYPOINT": "cli"}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {"CLAUDE_CODE_ENTRYPOINT": "Claude-Desktop"},
              {"CLAUDE_CODE_ENTRYPOINT": " claude-desktop"}, {"CLAUDE_CODE_ENTRYPOINT": ""}, {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop-x"})

    def decide_env(self, raw, env):
        return guard.decide_window(raw, SID, self.deps.replace(env=env), ROOT, self.allow)

    def test_loaded_as_progress_tools(self):
        data = read_json(ALLOWLIST)
        allow = guard.Allowlist(data)
        for name in self.NAMES:
            with self.subTest(name=name):
                self.assertIn(name, allow.progress)
                self.assertNotIn(name, allow.fast)
                self.assertIn(name, allow.names)
                self.assertNotIn(name, allow.always_deny)
                self.assertNotIn(name, allow.conditional)
                self.assertEqual(allow.table.file_paths(name), ())
                self.assertNotIn(name, guard.PATH_FIELDS)
        # 許可名の /2 の規則（fast_path・進捗・常に止めるの重なり・progress_entrypoints）にも合う
        self.assertEqual(surface.allowlist_errors(data), [])
        self.assertEqual(data["progress_entrypoints"], ["claude-desktop"])
        # 進捗の道具の名前を常に止める道具に入れた許可名は読めない
        broken = read_json(ALLOWLIST)
        broken["always_deny"].append(self.NAMES[0])
        with self.assertRaises(guard.AllowlistError):
            guard.Allowlist(broken)

    def test_window_and_sealed_decisions(self):
        self.open_window()
        for name in self.NAMES:
            for tool_input in (self.INPUTS[name], {}, {"items": "x", "recap": 1}):
                with self.subTest(name=name, tool_input=tool_input):
                    self.assertEqual(self.decide_env(hook_input(name, tool_input), self.DESKTOP).code, "allow.fast")
            for env in self.OTHERS:
                with self.subTest(name=name, env=env):
                    self.assertEqual(self.decide_env(hook_input(name, self.INPUTS[name]), env).code, "deny.not_allowed")
        for other in ("mcp__ccd_session__mark_chapter", "mcp__ccd_turn__other", "mcp__ccd_session_mgmt__set_session_permission_mode"):
            with self.subTest(other=other):
                self.assertEqual(self.decide_env(hook_input(other, {}), self.DESKTOP).code, "deny.not_allowed")
        # 封印のモード（診断区間を終えた後）でも、Desktop の面だけで通す
        window.close_window(self.deps, SID)
        window.create_seal(self.deps, SID, RUN)
        for name in self.NAMES:
            with self.subTest(sealed=name):
                self.assertEqual(self.decide_env(hook_input(name, self.INPUTS[name]), self.DESKTOP).code, "allow.sealed_fast")
            for env in self.OTHERS:
                with self.subTest(sealed=name, env=env):
                    self.assertEqual(self.decide_env(hook_input(name, self.INPUTS[name]), env).code, "deny.sealed")
        self.assertEqual(self.decide_env(hook_input("mcp__ccd_session__mark_chapter", {}), self.DESKTOP).code, "deny.sealed")

    @unittest.skipIf(BASH is None, "環境: bash が見つからない")
    def test_bash_stage_follows_the_entrypoint(self):
        # guard.sh の bash の段だけで決まる所（診断区間の中の高速経路・封印のモード〔guard_sealed〕）でも、2 つの名前はフックの環境の入口の値が
        # claude-desktop のときだけ 0 で通り、ほかの面とほかの mcp__ccd_ の名前は通さない。印の無い診断区間の中（高速経路に乗らない呼び出し）は
        # 封印のモードに回る（封印を置いた基点で回す）ので、高速経路に乗らなければ 2 になる。関数の定義だけを読み込み（source guard.sh
        # --source-only）、先頭 4 KB の入力を直に渡す（test_hooks_seal の SealedParity と同じ）
        tools = [(name, self.INPUTS[name]) for name in self.NAMES] + [("mcp__ccd_session__mark_chapter", {}), ("mcp__ccd_turn__other", {})]
        inputs = os.path.join(self.tmp, "inputs.txt")
        with open(inputs, "w", encoding="utf-8", newline="\n") as handle:
            for tool, tool_input in tools:
                handle.write(json.dumps(json.loads(hook_input(tool, tool_input).decode("utf-8")), ensure_ascii=False, separators=(",", ":")) + "\n")
        base = os.path.join(self.tmp, "sealed-base")
        os.makedirs(base)
        with open(os.path.join(base, "seal.json"), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        script = (
            'source "$GUARD_SH_PATH" --source-only || exit 3\n'
            'GUARD_SID=%s\nGUARD_SEAL="$BASE/seal.json"\nGUARD_BASE="$BASE"\n'
            'while IFS= read -r h; do\n'
            '  ( GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_in_window "$BASE/window.json" ) >/dev/null 2>&1; w=$?\n'
            '  ( GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_sealed ) >/dev/null 2>&1; s=$?\n'
            '  echo "$w $s"\n'
            'done <"$INPUTS"\n' % SID
        )
        rows = [("desktop", self.DESKTOP)] + [("other_%d" % index, env) for index, env in enumerate(self.OTHERS)]
        for row_id, extra in rows:
            env = envpolicy.child_env()
            env.pop("CLAUDE_CODE_ENTRYPOINT", None)
            env.update({"GUARD_SH_PATH": os.path.join(_SCRIPTS, "hooks", "guard.sh").replace("\\", "/"), "BASE": base.replace("\\", "/"),
                        "INPUTS": inputs.replace("\\", "/"), "CLAUDE_PLUGIN_ROOT": "/plug"})
            env.update(extra)
            done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
            lines = done.stdout.splitlines()
            self.assertEqual(len(lines), len(tools), done.stderr[:500])
            for (tool, _tool_input), line in zip(tools, lines):
                with self.subTest(row=row_id, tool=tool):
                    expect = "0 0" if row_id == "desktop" and tool in self.NAMES else "2 2"
                    self.assertEqual(line, expect)


class GuardShellConstants(unittest.TestCase):
    def setUp(self):
        self.text = read_text(GUARD_SH)
        self.data = read_json(ALLOWLIST)

    def test_fast_path_constant(self):
        value = shell_constant(self.text, "GUARD_FAST_PATH")
        self.assertEqual(value.split(" "), self.data["fast_path"])
        # LD-133 の (A)（x20 の M3）: 進捗の道具と、それを通す入口の値も許可名と同じ
        self.assertEqual(shell_constant(self.text, "GUARD_PROGRESS_TOOLS").split(" "), self.data["progress_tools"])
        self.assertEqual(shell_constant(self.text, "GUARD_PROGRESS_ENTRYPOINTS").split(" "), self.data["progress_entrypoints"])
        self.assertIn("${CLAUDE_CODE_ENTRYPOINT-}", self.text)

    def test_close_and_entry_constants(self):
        self.assertEqual(shell_constant(self.text, "GUARD_CLOSE_REST"), self.data["close_form"]["re"])
        # 封印のモードで通す B31 の形（LD-87 の (2)）は bb_forms の B31 と同じ
        self.assertEqual(shell_constant(self.text, "GUARD_END_REST"), [item["re"] for item in self.data["bb_forms"] if item["id"] == "B31"][0])
        self.assertEqual(guard.SEAL_END_FORM_ID, "B31")
        self.assertEqual(shell_constant(self.text, "GUARD_ENTRY_RELATIVE"), self.data["entry_relative"])
        # 高速経路で読む先頭（0.3 の定数）・作成からの診断区間の最長（core/window と同じ）・python の段の入力の上限（0.3 の定数）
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
        # 13-desktop-contracts の 6 章: guard.sh の GUARD_RE_CMD_HEAD の道具の名前・シェルの道具の名前・鍵の一覧は、許可名の /2 の
        # command_tools と同じ
        tools = self.data["command_tools"]
        head = shell_constant(self.text, "GUARD_RE_CMD_HEAD")
        match = re.search(r'"tool_name"\[\[:space:\]\]\*:\[\[:space:\]\]\*"\(([^)]*)\)"', head)
        self.assertIsNotNone(match)
        self.assertEqual(sorted(match.group(1).split("|")), sorted(tools))
        self.assertEqual(shell_constant(self.text, "GUARD_SHELL_TOOLS").split(" "), sorted(tools))
        pairs = dict(item.split("=", 1) for item in shell_constant(self.text, "GUARD_INPUT_KEYS").split(" "))
        self.assertEqual(sorted(pairs), sorted(tools))
        for tool, spec in tools.items():
            with self.subTest(tool=tool):
                self.assertEqual(pairs[tool].split(","), spec["input_keys"])
        # guard.py の定数も同じ
        self.assertEqual(sorted(guard.COMMAND_TOOLS), sorted(tools))

    def test_split_constants_are_gone(self):
        # LD-133（U20）: Cowork の分かれた形の canary の段・錨・フックの python の部品は guard.sh に無い
        for name in ("GUARD_VM_TOOLS", "GUARD_HOST_TOOLS", "GUARD_CANARY_REST", "GUARD_BASE_SOURCES", "GUARD_SPLIT_DEADLINE_S",
                     "GUARD_CLIENT_MAX_S", "guard_split_main", "guard_anchored", "hookrun", "split.json", "split-window", "mcp__workspace__bash"):
            with self.subTest(name=name):
                self.assertNotIn(name, self.text)

    def test_deadline_constants(self):
        # LD-121: 締め切り 20 秒と python の予算の幅 3 秒は、bash の段と python の段で同じ。hooks.json の timeout（30 秒）より短い
        self.assertEqual(self.number("GUARD_DEADLINE_S"), guard.DEADLINE_S)
        self.assertEqual(guard.DEADLINE_S, 20)
        self.assertEqual(self.number("GUARD_BUDGET_MARGIN_S"), guard.BUDGET_MARGIN_S)
        self.assertEqual(guard.BUDGET_MARGIN_S, 3)
        self.assertLessEqual(guard.REMAIN_MAX_S, 60)

    def test_exit_codes_only_0_and_2(self):
        # フックの終了コードは 0 か 2 だけ（2.4）。封印のフック（SessionEnd・SessionStart）は止めないので 0 だけ。trap の文字列の
        # 中の exit（見張りの子の `exit 0'`）も数える（引用符と ; で切る）。seal.sh のうち、利用者が端末で打つ release（seal_release_main）
        # だけは、外せない・端末でないことを 1・2 で返す（フックからは起動しない）
        pattern = r"\bexit\s+([^\s;'\"]+)"
        codes = set(re.findall(pattern, self.text))
        self.assertEqual(codes, {"0", "2"})
        seal = read_text(SEAL_SH)
        start = seal.index("\nseal_release_main() {")
        end = seal.index("\n}\n", start)
        self.assertEqual(set(re.findall(pattern, seal[:start] + seal[end:])), {"0"})
        self.assertEqual(set(re.findall(pattern, seal[start:end])), {"0", "1", "2"})

    def test_seal_lines_agree(self):
        # 封印のモードの理由文（2 行）は bash の段と python の段で同じ。2 行目は新しいセッションの作り方だけで、封印した
        # セッションは外す対象ではないので、外し方の文書の案内・解除の命令・置き場所を書かない
        first = guard.SEAL_LINES[0][len(names.DISPLAY_PREFIX):]
        self.assertEqual(len(guard.SEAL_LINES), 2)
        self.assertTrue(guard.SEAL_LINES[0].startswith(names.DISPLAY_PREFIX))
        self.assertEqual(guard.SEAL_LINES[1], guard.NEW_SESSION_LINE)
        body = self.text[self.text.index("\nguard_seal_deny() {"):]
        body = body[: body.index("\n}\n")]
        # 関数の頭の行（{ の行）の後の、注記でない行
        code = [line.strip() for line in body.split("\n")[2:] if line.strip() and not line.strip().startswith("#")]
        self.assertEqual(code, ['guard_note "%s"' % first, "printf '%%s\\n' \"%s\" >&2" % guard.SEAL_LINES[1], "exit 2"])
        self.assertNotIn("GUARD_SEAL_HELP", self.text)
        self.assertFalse(hasattr(guard, "SEAL_HELP_LINE"))
        for line in guard.SEAL_LINES:
            for word in ("window close", "bash \"", "release", "seal.sh", "seal.json", "sealed-ended", "削除", "消して", "外し方", "incident.md"):
                self.assertNotIn(word, line)

    def string(self, name):
        """guard.sh の「名前='値'」の値"""
        match = re.search(r"^%s='([^']*)'$" % name, self.text, re.M)
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_clear_handoff_lines_agree(self):
        # LD-132 の補い（M-1 の (b)）: /clear の持ち越しの記録で止めたときの理由文（2 行。符号は deny.clear_handoff）は guard.sh の
        # guard_clear_deny と guard.py の定数で同じ。封印と同じく解除の方法・命令・置き場所・待つ時間を書かない（2 行目は封印と同じ）
        self.assertEqual(guard.CLEAR_HANDOFF_CODE, "deny.clear_handoff")
        first = guard.CLEAR_HANDOFF_LINES[0][len(names.DISPLAY_PREFIX):]
        self.assertTrue(guard.CLEAR_HANDOFF_LINES[0].startswith(names.DISPLAY_PREFIX))
        body = self.text[self.text.index("\nguard_clear_deny() {"):]
        body = body[: body.index("\n}\n")]
        self.assertIn('guard_note "%s"' % first, body)
        self.assertIn("printf '%%s\\n' \"%s\" >&2" % guard.CLEAR_HANDOFF_LINES[1], body)
        self.assertIn("exit 2", body)
        self.assertEqual(guard.CLEAR_HANDOFF_LINES[1], guard.SEAL_LINES[1])
        for line in guard.CLEAR_HANDOFF_LINES:
            for word in ("window close", "bash \"", "seal.json", "sealed-ended", "clear-handoff", "削除", "消して", "外し", "待って", "秒", "分後"):
                self.assertNotIn(word, line)

    def test_new_session_line(self):
        # x20 の UX の M11: 封印・/clear の持ち越し・session_id を使えないときの 2 行目は同じ文で、新しいセッションの作り方（CLI は
        # 起動し直し・Claude Desktop は新しい会話）を示す。bash の段の 3 か所（guard_seal_deny・guard_no_session・guard_clear_deny）も同じ文
        line = guard.NEW_SESSION_LINE
        self.assertEqual((guard.SEAL_LINES[1], guard.CLEAR_HANDOFF_LINES[1]), (line, line))
        self.assertTrue(line.startswith("新しいセッションで作業してください"))
        for word in ("CLI", "起動し直し", "Claude Desktop", "新しい会話"):
            self.assertIn(word, line)
        self.assertEqual(self.text.count("printf '%%s\\n' \"%s\" >&2" % line), 3)
        self.assertNotIn("printf '%s\\n' \"新しいセッションで作業してください\" >&2", self.text)

    def test_stop_line_agrees(self):
        # 停止ファイルの行（判定の失敗で止める bash の段の guard_deny と、python の段の STOP_LINE）は同じ形で、作ると消すまで次の診断を
        # 始められないことを添える
        body = self.text[self.text.index("\nguard_deny() {"):]
        body = body[: body.index("\n}\n")]
        bash_line = guard.STOP_LINE % ("$GUARD_NATIVE", "$GUARD_NATIVE", "$GUARD_SID")
        self.assertIn("printf '%%s\\n' \"%s\" >&2" % bash_line, body)
        self.assertIn("（作ると、消すまで次の診断を始められません）", guard.STOP_LINE)
        # 1 行目（guard_note が表示の文の接頭辞を足す）も python の段の DENY_HEAD と、停止ファイルの行を出す止めの末尾 DENY_TAIL_STOP と
        # 同じ形（この段は判定の失敗だけで止め、停止ファイルの行を常に出す）
        head = guard.DENY_HEAD[len(names.DISPLAY_PREFIX):]
        self.assertIn('guard_note "%s$1%s"' % (head, guard.DENY_TAIL_STOP), body)
        self.assertNotIn("利用者の操作は要りません", body)

    def test_tidy_and_deadline_constants_agree(self):
        # 残った記録の片づけ（guard.sh の guard_tidy・seal.sh の seal_tidy）は同じ規則: 診断区間の印の作成と期限の欄・作成からの上限・
        # pending の期限の欄・対象の実体パスの欄の正規表現と値が同じ。作成からの上限は core/window の WINDOW_MAX_S と同じ
        seal = read_text(SEAL_SH)
        for guard_name, seal_name in (("GUARD_RE_CREATED", "SEAL_RE_W_CREATED"), ("GUARD_RE_EXPIRES", "SEAL_RE_W_EXPIRES"),
                                      ("GUARD_RE_PENDING_AT", "SEAL_RE_PENDING_AT"), ("GUARD_RE_TARGET", "SEAL_RE_TARGET"),
                                      ("GUARD_WINDOW_MAX_S", "SEAL_WINDOW_MAX_S")):
            with self.subTest(name=guard_name):
                guard_value = re.search(r"^%s=('[^']*'|\S+)$" % guard_name, self.text, re.M)
                seal_value = re.search(r"^%s=('[^']*'|\S+)$" % seal_name, seal, re.M)
                self.assertIsNotNone(guard_value)
                self.assertIsNotNone(seal_value)
                self.assertEqual(guard_value.group(1), seal_value.group(1))
        self.assertEqual(self.number("GUARD_WINDOW_MAX_S"), window.WINDOW_MAX_S)
        # 開いたままのセッションの手がかりの時間（残った封印の知らせが数える古さ）は、診断区間の最長と同じ。知らせの文の「8 時間」もこの値
        self.assertEqual(self.number("SEAL_RECENT_S", seal), window.WINDOW_MAX_S)
        self.assertEqual(window.WINDOW_MAX_S, 8 * 3600)

    def test_clear_handoff_constants(self):
        # LD-132 の補い（M-1 の (b)）: guard.sh が読む持ち越しの記録の置き場所・結ぶ時間（60 秒）・走査で消す古さ（時間の 2 倍）・欄の正規表現は
        # seal.sh と同じ。LD-132 の補い 4（I-a）: プロジェクトの鍵の欄の正規表現も同じ
        seal = read_text(SEAL_SH)
        for guard_name, seal_name in (("GUARD_CLEAR_DIR", "SEAL_CLEAR_DIR"), ("GUARD_RE_CLEAR_KEY", "SEAL_RE_REC_KEY"),
                                      ("GUARD_RE_CLEAR_EPOCH", "SEAL_RE_REC_EPOCH"), ("GUARD_RE_CLEAR_PROJ", "SEAL_RE_REC_PROJ")):
            with self.subTest(name=guard_name):
                guard_value = re.search(r"^%s=('[^']*'|\S+)$" % guard_name, self.text, re.M)
                seal_value = re.search(r"^%s=('[^']*'|\S+)$" % seal_name, seal, re.M)
                self.assertIsNotNone(guard_value)
                self.assertIsNotNone(seal_value)
                self.assertEqual(guard_value.group(1), seal_value.group(1))
        self.assertEqual(self.number("GUARD_CLEAR_WINDOW_S"), self.number("SEAL_CLEAR_WINDOW_S", seal))
        self.assertEqual(self.number("GUARD_CLEAR_WINDOW_S"), 60)
        self.assertEqual(self.number("GUARD_CLEAR_KEEP_S"), self.number("SEAL_CLEAR_KEEP_S", seal))
        self.assertEqual(self.number("GUARD_CLEAR_KEEP_S"), 2 * self.number("GUARD_CLEAR_WINDOW_S"))
        # LD-132 の補い 2 の N-2: guard.sh が python の段の子に渡す PATH から項目がすべて除かれたときの値は、作業ディレクトリを探さない絶対の
        # 綴り。seal.sh は外部の命令をすべて標準の PATH（command -p）で引き、python を起動しないので、PATH を整えない（その値を持たない）
        guard_none = re.search(r"^GUARD_PATH_NONE=(\S+)$", self.text, re.M)
        self.assertIsNotNone(guard_none)
        self.assertTrue(guard_none.group(1).startswith("/"))
        self.assertIsNone(re.search(r"^SEAL_PATH_NONE=", seal, re.M))


class HooksJson(unittest.TestCase):
    # PreToolUse（診断区間と封印の検査。LD-133: Cowork の仮想マシンのシェルの入り口は外したので 1 本）・PostToolUse（AskUserQuestion の
    # 回答の記録。LD-86 の (1)）・SessionEnd と SessionStart（封印を移す・戻す。LD-87 の (3)(4)）
    EVENTS = ["PreToolUse", "PostToolUse", "SessionEnd", "SessionStart"]
    MATCHERS = {"PreToolUse": ["*"], "PostToolUse": ["AskUserQuestion"]}
    # LD-121 の (4): PreToolUse と PostToolUse は 30 秒（guard.sh の締め切り 20 秒より長い）、SessionStart・SessionEnd は 10 秒のまま
    TIMEOUTS = {"PreToolUse": 30, "PostToolUse": 30, "SessionEnd": 10, "SessionStart": 10}
    # LD-120 の補い 3（LD-128 の (1)）: 4 つの一段目は同じ規則でホームを決める（guard.sh・seal.sh・bb.sh と同じ。test_hooks.sh の
    # hk-home で振る舞いを突き合わせる）。MSYS・Cygwin は USERPROFILE だけ（HOME の値は使わない）。ホームを確かめられなければ、印を
    # 探さずに 0
    HOME_RULE = ('if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then h=${USERPROFILE:-}; [ -n "$h" ] && [ -d "$h" ] || exit 0; '
                 'else h=${HOME:-}; [ -n "$h" ] || exit 0; fi; ')
    BASE = '"$h"/' + names.DATA_ROOT_SLASH + "/"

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
                    self.assertIn(self.HOME_RULE + "for m in ", hook["command"])

    def test_no_split_entry(self):
        # LD-133（U20）: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段）と、錨の記録の走査は無い
        self.assertEqual([entry["matcher"] for entry in self.data["hooks"]["PreToolUse"]], ["*"])
        text = read_text(HOOKS_JSON)
        for word in ("mcp__workspace__bash", "split", "Cowork"):
            with self.subTest(word=word):
                self.assertNotIn(word, text)

    def test_no_on_failure(self):
        self.assertNotIn("onFailure", read_text(HOOKS_JSON))

    def test_base_is_the_plugin_name_only(self):
        # 一段目の走査の基点は、本プラグインの名前（core/names.py）の置き場所だけ。改名の前の置き場所（この試験のファイルが旧い名前の
        # lint に掛からないよう、綴りを分けて組み立てる）の記録では起動しない
        text = read_text(HOOKS_JSON).replace('\\"', '"')
        self.assertEqual(set(re.findall(r'"\$h"/\.claude/\.local/plugins/([^/"]+)/', text)), {names.PLUGIN_NAME})
        self.assertNotIn("/plugins/" + "bug" + "-bounty/", text)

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
        # 封印（LD-87 の (4)）があるときも guard.sh を起動する（診断区間の印・pending と同じ扱い）
        self.assertIn(self.BASE + "control/*/seal.json", command)
        self.assertIn(self.BASE + "pending/*.json", command)
        # LD-132 の補い（M-1 の (b)）: /clear の持ち越しの記録（clear-handoff/ended）だけがあるときも guard.sh を起動する（封印の無いセッションの
        # サブエージェントの呼び出しを、持ち越しの封印ができる前から止める）
        self.assertIn(self.BASE + "clear-handoff/ended/*.json", command)
        # 2 つ目の bash は特権モード（-p）: 環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（LD-56 の (2)）
        self.assertIn('BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "$f"', command)
        self.assert_builtins_only(command)

    def test_post_tool_use_command(self):
        # 診断区間の印があるときだけ guard.sh を post で起こす（封印・pending だけでは起こさない。記録は診断区間の中にあるときだけ）
        command = self.hook_of("PostToolUse")[1]["command"]
        self.assertEqual(
            command,
            self.HOME_RULE + 'for m in %scontrol/*/window.json; do if [ -e "$m" ] || [ -L "$m" ]; then '
            'BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" post; fi; done; exit 0' % self.BASE,
        )
        self.assert_builtins_only(command)

    def test_session_commands(self):
        # SessionEnd は封印があるとき、SessionStart は終わったセッションの封印があるとき。
        # LD-132: /clear の持ち越しのため、SessionEnd は診断区間の印があるときも、SessionStart は封印・診断区間の印・/clear で終わったセッションの
        # 記録（clear-handoff/ended）があるときも起こす（/clear の後の新しいセッションの SessionStart が先に来ても、記録を残せるように）
        end_globs = "control/*/seal.json %scontrol/*/window.json" % self.BASE
        start_globs = "sealed-ended/*.json %scontrol/*/seal.json %scontrol/*/window.json %sclear-handoff/ended/*.json" % (self.BASE, self.BASE, self.BASE)
        for event, glob, arg in (("SessionEnd", end_globs, "end"), ("SessionStart", start_globs, "start")):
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
    """LD-56 の (2): フックの bash を乗っ取る変数を TARGET_ENV_OVERRIDE の集合と、診断区間を始めない条件（env_flags）に足した"""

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
        # hooks.json の control/*/window.json の走査に掛からない「.」で始まる名前は診断区間の鍵にしない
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
            # LD-132 の補い 2 の N-2: 版で分けた 1 行の形の EPOCHSECONDS だけは数えない（checks/sh_rules.py の GUARDED_EPOCHSECONDS と同じ例外）
            if sh_rules.GUARDED_EPOCHSECONDS.match(line):
                line = line.replace("${EPOCHSECONDS:-}", "")
            yield number, line

    def test_epochseconds_only_behind_the_version_check(self):
        # LD-132 の補い 2 の N-2: guard.sh と seal.sh は、今の時刻に bash 5 以降の EPOCHSECONDS を版で分けた 1 行の形だけで使う（それぞれ 1 か所）
        for path in (GUARD_SH, SEAL_SH):
            with self.subTest(file=os.path.basename(path)):
                lines = [line for _number, line in enumerate(read_text(path).split("\n")) if "EPOCHSECONDS" in line and not line.lstrip().startswith("#")]
                self.assertEqual(len(lines), 1, lines)
                self.assertIsNotNone(sh_rules.GUARDED_EPOCHSECONDS.match(lines[0]), lines[0])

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
