# 診断区間の許可名のファイルとフックの設定・入口のスクリプト・guard.sh の一致の試験（08-impl-contracts の 3.2・3.3・5.11。AC-12・INV-51・AC-55）
# - window-allowlist.json の形・許可名・agents の欄が agents/ のファイル名と一致すること（INV-51）
# - bb_forms・canary_form・close_form が entry/dispatch の 3.2 の表と同じ正規表現であること
# - guard.sh の定数（高速許可・B32 の REST・entry_relative）が JSON と一致すること
# - フックの設定（plugin.json の hooks が指す adapters/claude-code.json）の形（shell bash・PreToolUse と PostToolUse は timeout 30・
#   SessionStart と SessionEnd は 10〔LD-121 の (4)〕・PreToolUse は matcher を置かない・command は、command を動かしている bash 自身〔$BASH〕で
#   入口のスクリプトを起こすだけ）と、onFailure を使わないこと（OP-11）。既定の置き場所の hooks/hooks.json は置かない
# - 入口のスクリプト（一段目。claude-pre.sh・claude-post.sh・claude-end.sh・claude-start.sh）の中身（BASH_ENV・ENV の印・ホームの規則
#   〔LD-120 の (1)〕・走査の綴り・-p の起動と引数・組み込みだけ）と、command を bash -c で起こす通し（AdapterCommand。PATH で bash を探さず、
#   PATH に bash が無くても、PATH の先頭に偽の bash があっても本物の入口が動くこと。外側のシェルに $BASH が無ければ 0・2 の外で終わること）
# - guard.sh のシェルの道具の名前・鍵の一覧と締め切りの定数が、許可名の /2 の command_tools と guard.py と同じこと
# - LD-129 の (4)・LD-133 の (A)（x20 の M3）: 進捗の道具（progress_tools）は、フックの環境の CLAUDE_CODE_ENTRYPOINT が
#   progress_entrypoints（claude-desktop）のときだけ、guard.py と guard.sh の bash の段（診断区間の中の高速経路・封印のモード）が通すこと
# - Codex のフックの設定（.codex-plugin/plugin.json の hooks が指す adapters/codex.json）の形と、この版の何もしない入口のスクリプト
#   （codex-*.sh）。command を bash -c で起こす通しで、入力を読まず・何も書かず・Claude Code の制御面の記録に触れずに 0 で終わること
#   （CodexAdapterJson・CodexEntryScripts・CodexAdapterCommand）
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

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

import hook_testlib  # noqa: E402
from checks import naming, sh_rules  # noqa: E402
from core import askbind, envpolicy, names, paths, schema, surface, window  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402
from inventory import work  # noqa: E402
from test_entry_bbsh import BASH  # noqa: E402  （Git Bash か POSIX の bash の探し方は bb.sh の試験と同じ）
from test_hooks_guard import ROOT, RUN, SID, GuardBase, hook_input  # noqa: E402  （診断区間と封印の偽物は guard の試験と同じ）

PLUGIN = paths.plugin_root()
ALLOWLIST = os.path.join(PLUGIN, "references", "safety", "window-allowlist.json")
MANIFEST = os.path.join(PLUGIN, ".claude-plugin", "plugin.json")
ADAPTER = hook_testlib.adapter_path(PLUGIN)
GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")
SEAL_SH = os.path.join(_SCRIPTS, "hooks", "seal.sh")
TEST_HOOKS_SH = os.path.join(_SCRIPTS, "hooks", "tests", "test_hooks.sh")
# イベント → 入口のスクリプト（一段目）の場所
ENTRY_FILES = dict((event, os.path.join(_SCRIPTS, "hooks", name)) for event, name in hook_testlib.ENTRIES.items())
# Codex のマニフェスト・フックの設定・入口のスクリプトの場所
CODEX_MANIFEST = os.path.join(PLUGIN, ".codex-plugin", "plugin.json")
CODEX_ADAPTER = hook_testlib.adapter_path(PLUGIN, "codex")
CODEX_ENTRY_FILES = dict((event, os.path.join(_SCRIPTS, "hooks", name)) for event, name in hook_testlib.entries("codex").items())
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
        # LD-121: 締め切り 20 秒と python の予算の幅 3 秒は、bash の段と python の段で同じ。フックの設定の timeout（30 秒）より短い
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


class AdapterJson(unittest.TestCase):
    # PreToolUse（診断区間と封印の検査。LD-133: Cowork の仮想マシンのシェルの入り口は外したので 1 本。matcher を置かず、すべての道具の
    # 呼び出しに当てる）・PostToolUse（AskUserQuestion の回答の記録。LD-86 の (1)）・SessionEnd と SessionStart（封印を移す・戻す。LD-87 の (3)(4)）
    EVENTS = ["PreToolUse", "PostToolUse", "SessionEnd", "SessionStart"]
    MATCHERS = {"PostToolUse": "AskUserQuestion"}
    # LD-121 の (4): PreToolUse と PostToolUse は 30 秒（guard.sh の締め切り 20 秒より長い）、SessionStart・SessionEnd は 10 秒のまま
    TIMEOUTS = {"PreToolUse": 30, "PostToolUse": 30, "SessionEnd": 10, "SessionStart": 10}

    def setUp(self):
        self.data = read_json(ADAPTER)

    def test_manifest_points_to_the_adapter(self):
        # plugin.json の hooks がフックの設定を明示する（無いと既定の置き場所を探し、フックが登録されない）。既定の置き場所の hooks/hooks.json は
        # 置かない（マニフェストの設定と二重に登録される）
        manifest = read_json(MANIFEST)
        self.assertEqual(manifest["hooks"], hook_testlib.MANIFEST_HOOKS)
        self.assertEqual(os.path.normcase(os.path.join(PLUGIN, *manifest["hooks"][len("./"):].split("/"))), os.path.normcase(ADAPTER))
        self.assertFalse(os.path.lexists(os.path.join(PLUGIN, "hooks")))

    def test_events_and_hook_shape(self):
        self.assertEqual(sorted(self.data), ["description", "hooks"])
        self.assertEqual(list(self.data["hooks"]), self.EVENTS)
        for event in self.EVENTS:
            with self.subTest(event=event):
                entries = self.data["hooks"][event]
                self.assertEqual(len(entries), 1)
                entry = entries[0]
                self.assertEqual(len(entry["hooks"]), 1)
                hook = entry["hooks"][0]
                self.assertEqual(sorted(hook), ["command", "shell", "timeout", "type"])
                self.assertEqual((hook["type"], hook["shell"], hook["timeout"]), ("command", "bash", self.TIMEOUTS[event]))
                if event in self.MATCHERS:
                    self.assertEqual(sorted(entry), ["hooks", "matcher"])
                    self.assertEqual(entry["matcher"], self.MATCHERS[event])
                else:
                    # PreToolUse は matcher を置かない（matcher の無い項目がすべての道具の呼び出しに当たる。* は正規表現として読めず、空の値は
                    # 全部の道具に当たる意味を版の解釈に任せるので置かない）。SessionEnd・SessionStart の source・reason の絞り込みは seal.sh が
                    # 入力で行う（matcher に頼らない）
                    self.assertEqual(sorted(entry), ["hooks"])
                # command は入口のスクリプトを起こすだけ（-p のほかの選択肢・引数・前置き・制御構造を持たない。command を動かしている bash 自身
                # 〔$BASH。shell が bash なので Claude Code が起こした bash〕を特権モード〔-p〕で起こし、PATH で bash を探さない。入口の bash は
                # 環境の関数・SHELLOPTS・BASHOPTS と BASH_ENV・ENV の起動ファイルを読まない。ホストは入口の名前の claude- で決める）
                self.assertEqual(hook["command"], '"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/%s"' % hook_testlib.ENTRIES[event])
                self.assertEqual(os.path.normcase(hook_testlib.entry_script(event)), os.path.normcase(ENTRY_FILES[event]))

    def test_no_split_entry(self):
        # LD-133（U20）: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段）と、錨の記録の走査は無い
        self.assertEqual([sorted(entry) for entry in self.data["hooks"]["PreToolUse"]], [["hooks"]])
        for path in [ADAPTER] + sorted(ENTRY_FILES.values()):
            text = read_text(path)
            for word in ("mcp__workspace__bash", "split", "Cowork"):
                with self.subTest(file=os.path.basename(path), word=word):
                    self.assertNotIn(word, text)

    def test_no_on_failure(self):
        self.assertNotIn("onFailure", read_text(ADAPTER))


class EntryScripts(unittest.TestCase):
    """フックの入口のスクリプト（一段目。設定の command が特権モード〔-p〕の bash で動かす）。制御面にイベントごとの記録が無ければ bash の
    組み込みだけで 0、あれば BASH_ENV と ENV を空にした特権モード（-p）の bash で guard.sh・seal.sh を決まった引数で起こす。コードの行
    （注記を除く）を全部突き合わせる（入口が -p で動いても、BASH_ENV・ENV の変数は残るので、最初の文の印は同じに取れる）"""

    # LD-120 の補い 3（LD-128 の (1)）: 4 つの入口は同じ規則でホームを決める（guard.sh・seal.sh・bb.sh と同じ。test_hooks.sh の hk-home で
    # 振る舞いを突き合わせる）。MSYS・Cygwin は USERPROFILE だけ（HOME の値は使わない）。ホームを確かめられなければ、印を探さずに 0
    HOME_RULE = [
        'if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then',
        '  h=${USERPROFILE:-}',
        '  [ -n "$h" ] && [ -d "$h" ] || exit 0',
        'else',
        '  h=${HOME:-}',
        '  [ -n "$h" ] || exit 0',
        'fi',
    ]
    # 走査する記録（PreToolUse は診断区間の印・封印〔LD-87 の (4)〕・pending・/clear の持ち越しの記録〔LD-132 の補いの M-1 の (b)〕、
    # PostToolUse は診断区間の印だけ〔記録は診断区間の中にあるときだけ〕、SessionEnd は封印と診断区間の印〔LD-132〕、SessionStart は終わった
    # セッションの封印・封印・診断区間の印・/clear で終わったセッションの記録〔LD-132〕）
    SCANS = {
        "PreToolUse": ("control/*/window.json", "control/*/seal.json", "pending/*.json", "clear-handoff/ended/*.json"),
        "PostToolUse": ("control/*/window.json",),
        "SessionEnd": ("control/*/seal.json", "control/*/window.json"),
        "SessionStart": ("sealed-ended/*.json", "control/*/seal.json", "control/*/window.json", "clear-handoff/ended/*.json"),
    }
    # 起こす本体と引数（PreToolUse は BASH_ENV・ENV の印。値は渡さない）
    TARGETS = {"PreToolUse": ("guard.sh", '"$f"'), "PostToolUse": ("guard.sh", "post"), "SessionEnd": ("seal.sh", "end"),
               "SessionStart": ("seal.sh", "start")}

    def code(self, event):
        """注記の行と空の行を除いたコードの行"""
        return [line for line in read_text(ENTRY_FILES[event]).split("\n") if line.strip() and not line.lstrip().startswith("#")]

    def expected(self, event):
        lines = []
        if event == "PreToolUse":
            # BASH_ENV・ENV の印は最初の文で取る（2 つ目の bash では空にするので、guard.sh は自分では確かめられない）
            lines.append('f="${BASH_ENV+B}${ENV+E}"')
        lines.append("name='%s'" % names.PLUGIN_NAME)
        lines.extend(self.HOME_RULE)
        lines.append('b="$h/%s/$name"' % names.DATA_ROOT_SLASH.rsplit("/", 1)[0])
        lines.append("for m in %s; do" % " ".join('"$b"/' + glob for glob in self.SCANS[event]))
        # 存在の判定は -e か -L（壊れた・フォルダの記録も記録として起こす。-f を使わない。LD-92 の (3)）
        lines.append('  if [ -e "$m" ] || [ -L "$m" ]; then')
        script, argument = self.TARGETS[event]
        # 2 つ目の bash は特権モード（-p）: 環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（LD-56 の (2)）
        lines.append('    BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/%s" %s' % (script, argument))
        lines.append("  fi")
        lines.append("done")
        lines.append("exit 0")
        return lines

    def test_code_lines(self):
        for event in sorted(ENTRY_FILES):
            with self.subTest(event=event):
                self.assertEqual(self.code(event), self.expected(event))

    def test_builtins_only(self):
        # 記録が無ければ bash の組み込みだけ（入力を読まず・外部の命令と python と 2 つ目の bash を起動せずに exit 0）。exec の 1 行のほかに
        # 外部の命令・コマンドの置換・リダイレクト・パイプ・cd・読み込み・eval が無い
        for event in sorted(ENTRY_FILES):
            code = "\n".join(self.code(event))
            for forbidden in ("$(", "`", "read ", "cat", "python", ">", "<", "cd ", "eval", "source", "command ", "[ -f "):
                with self.subTest(event=event, forbidden=forbidden):
                    self.assertNotIn(forbidden, code)
            with self.subTest(event=event, forbidden="|"):
                # パイプを使わない（「-e か -L」と「ホームの確かめ」の || は使う。LD-92 の (3)）
                self.assertNotIn("|", code.replace("||", ""))
            with self.subTest(event=event, what="exec"):
                self.assertEqual(code.count("exec "), 1)

    def test_base_is_the_plugin_name_only(self):
        # 走査の基点は、本プラグインの名前（core/names.py）の置き場所だけ。名前は先頭の変数から組み立てる（checks/naming.py）。改名の前の
        # 置き場所（この試験のファイルが旧い名前の lint に掛からないよう、綴りを分けて組み立てる）の記録では起動しない
        for event in sorted(ENTRY_FILES):
            text = read_text(ENTRY_FILES[event])
            with self.subTest(event=event):
                self.assertEqual(re.findall(r"^name='([^']*)'$", text, re.M), [names.PLUGIN_NAME])
                self.assertEqual(re.findall(r'^b="([^"]*)"$', text, re.M), ["$h/" + names.DATA_ROOT_SLASH.rsplit("/", 1)[0] + "/$name"])
                self.assertNotIn("/plugins/" + "bug" + "-bounty/", text)

    def test_targets_exist(self):
        for event in sorted(ENTRY_FILES):
            with self.subTest(event=event):
                self.assertTrue(os.path.isfile(os.path.join(_SCRIPTS, "hooks", self.TARGETS[event][0])))
                self.assertTrue(read_text(ENTRY_FILES[event]).startswith("#!/usr/bin/env bash\n"))


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class AdapterCommand(unittest.TestCase):
    """フックの設定の command を、Claude Code と同じく bash -c で起こす通しの試験（command は、command を動かしている bash 自身〔$BASH〕を
    特権モード〔-p〕で起こして入口のスクリプトを動かし、入口が -p の bash で guard.sh・seal.sh を起こす）。command は PATH で bash を探さない
    ので、PATH は整えない（ほかの試験は、入口のスクリプトを試験の bash で直に起こす。hook_testlib）。一時のホームを使い、利用者のホーム側の
    基点に触れない"""

    # 入口の bash が特権モードでないと本体を起こさずに 0 で終わり得る、環境の選択肢と関数（-p の bash は読まない。BASH_ENV が指すファイルの
    # 選択肢〔set -f〕の行は、ファイルを一時フォルダに作るので bash_env_rows が足す。外側の bash に効く SHELLOPTS の noexec と BASH_ENV の中の
    # exit は、プラグインの中からは塞げないので、ここに入れない）
    PRIVILEGED_ROWS = (
        ("noglob", {"SHELLOPTS": "braceexpand:hashall:interactive-comments:noglob"}),
        ("failglob", {"BASHOPTS": "failglob"}),
        ("onecmd", {"SHELLOPTS": "braceexpand:hashall:interactive-comments:onecmd"}),
        ("function-exec", {"BASH_FUNC_exec%%": "() { builtin exit 0; }"}),
        ("function-bracket", {"BASH_FUNC_[%%": "() { return 1; }"}),
    )

    SESSION = "5b82308b-4773-4dea-9424-e47e5e450d22"

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-adapter-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cwd = os.path.join(self.tmp, "cwd")
        os.makedirs(self.home)
        os.makedirs(self.cwd)
        self.base = os.path.join(self.home, *names.DATA_ROOT_RELATIVE)

    def env(self, path=None, extra=None):
        env = envpolicy.child_env()
        env["HOME"] = self.home.replace("\\", "/")
        env["USERPROFILE"] = self.home
        env["CLAUDE_PLUGIN_ROOT"] = PLUGIN.replace("\\", "/")
        # Git Bash の /tmp を、消えない一時フォルダにする（一時のホームを指させない）
        env["TMP"] = env["TEMP"] = tempfile.gettempdir()
        if path is not None:
            env["PATH"] = path
        env.update(extra or {})
        return env

    def run_text(self, text, data, path=None, outer=None, extra=None):
        """命令の文字列 text を bash -c で起こし（outer を渡すと、外側の bash でその文を実行してから text を eval する。extra はフックの環境に
        足す変数）、入力の JSON を標準入力に渡す。(終了コード, 標準出力, 標準エラー)"""
        argv = [BASH, "-c", text] if outer is None else [BASH, "-c", outer + '; eval "$1"', "bb-adapter", text]
        done = subprocess.run(argv, input=json.dumps(data, ensure_ascii=False).encode("utf-8"), env=self.env(path, extra), cwd=self.cwd,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

    def run_command(self, event, data, path=None, outer=None, extra=None):
        """event の command を bash -c で起こす。(終了コード, 標準出力, 標準エラー)"""
        return self.run_text(hook_testlib.command(event), data, path, outer, extra)

    def fake_bash(self, name, body):
        """偽の bash（名前が bash の sh のスクリプト。Git Bash も POSIX の bash も、PATH の探索でこれに当たる）を置いたフォルダ"""
        folder = os.path.join(self.tmp, name)
        os.makedirs(folder)
        path = os.path.join(folder, "bash")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)
        return folder

    def tool_input(self, tool, tool_input, event="PreToolUse"):
        return {"session_id": self.SESSION, "transcript_path": "t.jsonl", "cwd": self.cwd.replace("\\", "/"), "permission_mode": "default",
                "hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_adapter"}

    def session_input(self, event, **extra):
        data = {"session_id": self.SESSION, "transcript_path": "t.jsonl", "cwd": self.cwd.replace("\\", "/"), "hook_event_name": event}
        data.update(extra)
        return data

    def seal_record(self):
        return '{"created_at":"2026-12-01T00:00:00.000Z","run_id":"r20261123T010203Z-1a2b3c4d","schema":"bb.seal/1","session_id":"%s"}\n' % self.SESSION

    def write_seal(self):
        path = os.path.join(self.base, "control", self.SESSION, "seal.json")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.seal_record())
        return path

    def write_sealed_ended(self):
        """終えたセッションの封印（sealed-ended）だけを置く。(resume で戻す先の control の封印の場所, sealed-ended の場所)"""
        ended = os.path.join(self.base, "sealed-ended", self.SESSION + ".json")
        os.makedirs(os.path.dirname(ended))
        with open(ended, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.seal_record())
        return os.path.join(self.base, "control", self.SESSION, "seal.json"), ended

    def test_no_record_ends_quietly(self):
        # 記録が無ければ、どのイベントも 0・出力なしで終わり、状態のフォルダを作らない
        rows = (("PreToolUse", self.tool_input("Bash", {"command": "ls"})),
                ("PostToolUse", self.tool_input("AskUserQuestion", {"questions": []}, "PostToolUse")),
                ("SessionEnd", self.session_input("SessionEnd", reason="other")),
                ("SessionStart", self.session_input("SessionStart", source="startup")))
        for event, data in rows:
            with self.subTest(event=event):
                self.assertEqual(self.run_command(event, data), (0, "", ""))
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".claude")))

    def test_seal_round_trip(self):
        # 封印のあるセッション: PreToolUse は Bash を止め（2 行の理由文）、Read を通す。SessionEnd が封印を sealed-ended へ移し、SessionStart の
        # resume が戻す（command → 入口のスクリプト → -p の guard.sh・seal.sh の通し）
        control = self.write_seal()
        rc, out, err = self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}))
        self.assertEqual((rc, out), (2, ""))
        self.assertEqual(err.split("\n"), list(guard.SEAL_LINES) + [""])
        self.assertEqual(self.run_command("PreToolUse", self.tool_input("Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        self.assertEqual(self.run_command("SessionEnd", self.session_input("SessionEnd", reason="other")), (0, "", ""))
        ended = os.path.join(self.base, "sealed-ended", self.SESSION + ".json")
        self.assertFalse(os.path.lexists(control))
        self.assertTrue(os.path.isfile(ended))
        rc, out, _err = self.run_command("SessionStart", self.session_input("SessionStart", source="resume"))
        self.assertEqual((rc, out), (0, ""))
        self.assertTrue(os.path.isfile(control))
        self.assertFalse(os.path.lexists(ended))

    def test_command_does_not_look_up_bash(self):
        # command は、command を動かしている bash 自身（$BASH。Claude Code が起こした bash の絶対の綴りで、bash は環境の値を使わない）で入口を
        # 起こし、PATH で bash を探さない。PATH に bash が無くても、PATH の先頭に偽の bash（何もせずに 127 で終わるもの・印を書いて 0 で終わる
        # もの）があっても、本物の入口が動いて封印どおりに止める・通す（4 つのイベントとも）。偽の bash は起きない（印が無い）
        mark = os.path.join(self.tmp, "fake-bash-ran")
        real = envpolicy.child_env().get("PATH", "")
        empty = os.path.join(self.tmp, "no-bash")
        os.makedirs(empty)
        failing = self.fake_bash("fake-127", "exit 127\n")
        marking = self.fake_bash("fake-mark", 'printf x >"%s"\nexit 0\n' % mark.replace("\\", "/"))
        # 陽性の対照: PATH で bash を探す命令（前の形の bash "…" と同じ探し方）なら、偽の bash に当たる（127 で終わる・印を書く）
        self.assertEqual(self.run_text("bash -c :", {}, path=failing + os.pathsep + real)[0], 127)
        self.assertEqual(self.run_text("bash -c :", {}, path=marking + os.pathsep + real)[0], 0)
        self.assertTrue(os.path.isfile(mark))
        os.remove(mark)
        for label, path in (("no-bash", empty), ("fake-127", failing + os.pathsep + real), ("fake-mark", marking + os.pathsep + real)):
            with self.subTest(path=label):
                shutil.rmtree(self.base, True)
                control = self.write_seal()
                rc, out, err = self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}), path=path)
                self.assertEqual((rc, out), (2, ""))
                self.assertEqual(err.split("\n"), list(guard.SEAL_LINES) + [""])
                self.assertEqual(self.run_command("PreToolUse", self.tool_input("Read", {"file_path": "C:/x/a.txt"}), path=path), (0, "", ""))
                self.assertEqual(self.run_command("PostToolUse", self.tool_input("AskUserQuestion", {"questions": []}, "PostToolUse"), path=path),
                                 (0, "", ""))
                self.assertEqual(self.run_command("SessionEnd", self.session_input("SessionEnd", reason="other"), path=path), (0, "", ""))
                self.assertFalse(os.path.lexists(control))
                rc, out, _err = self.run_command("SessionStart", self.session_input("SessionStart", source="resume"), path=path)
                self.assertEqual((rc, out), (0, ""))
                self.assertTrue(os.path.isfile(control))
        self.assertFalse(os.path.lexists(mark))

    def test_outer_shell_without_bash_variable(self):
        # 外側のシェルに $BASH が無い（bash でない）ときは、command の "$BASH" が空の命令の名前になり、0・2 の外の終了コード（127 など。止めない
        # エラー）で終わる（PATH に bash が無いと止めないエラーになった前の形と同じ扱い。canary〔B02〕を止められず、B03 が診断区間を始めない）。
        # ここでは外側の bash で BASH を外してから command を評価する
        self.write_seal()
        rc, out, _err = self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}), outer="unset BASH")
        self.assertNotIn(rc, (0, 2))
        self.assertEqual(out, "")

    def bash_env_rows(self):
        """BASH_ENV が指すファイルの中の選択肢の行（set -f。-p の bash は BASH_ENV を読まない。command を評価する外側の bash も読むが、command の
        綴りに glob の文字は無いので外側には効かない。ファイルは一時フォルダに作る）"""
        path = os.path.join(self.tmp, "bash-env-noglob.sh")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("set -f\n")
        return [("bash-env-noglob", {"BASH_ENV": path.replace("\\", "/")})]

    def test_privileged_entry_ignores_environment(self):
        # command は入口を特権モード（-p）の bash で動かすので、フックの環境に SHELLOPTS（noglob・onecmd）・BASHOPTS（failglob）・環境の関数
        # （exec・[）・BASH_ENV が指すファイルの選択肢（set -f）があっても、封印のある PreToolUse は止め（2 と封印の 2 行）、sealed-ended だけの
        # セッションの SessionStart（resume）は封印を戻す。陽性の対照: -p の無い形（"$BASH" "…"）は、同じ環境で本体を起こさずに 0 で終わり、
        # 封印を戻さない（環境の値が効いていること）
        for label, extra in list(self.PRIVILEGED_ROWS) + self.bash_env_rows():
            for privileged in (True, False):
                with self.subTest(env=label, privileged=privileged):
                    pre, start = hook_testlib.command("PreToolUse"), hook_testlib.command("SessionStart")
                    if not privileged:
                        pre, start = pre.replace('"$BASH" -p ', '"$BASH" ', 1), start.replace('"$BASH" -p ', '"$BASH" ', 1)
                    shutil.rmtree(self.base, True)
                    self.write_seal()
                    rc, out, err = self.run_text(pre, self.tool_input("Bash", {"command": "rm -rf /"}), extra=extra)
                    shutil.rmtree(self.base, True)
                    control, ended = self.write_sealed_ended()
                    rc_start, out_start, _err = self.run_text(start, self.session_input("SessionStart", source="resume"), extra=extra)
                    if privileged:
                        self.assertEqual((rc, out), (2, ""))
                        self.assertEqual(err.split("\n"), list(guard.SEAL_LINES) + [""])
                        self.assertEqual((rc_start, out_start), (0, ""))
                        self.assertTrue(os.path.isfile(control))
                        self.assertFalse(os.path.lexists(ended))
                    else:
                        self.assertEqual((rc, rc_start), (0, 0))
                        self.assertFalse(os.path.lexists(control))
                        self.assertTrue(os.path.isfile(ended))


class CodexAdapterJson(unittest.TestCase):
    """Codex のフックの設定（.codex-plugin/plugin.json の hooks が指す adapters/codex.json）。事象の並びは Claude Code の設定と同じ
    （PreToolUse・PostToolUse・SessionEnd・SessionStart）。各事象に matcher の無い項目が 1 つ・ハンドラが 1 つ。ハンドラの欄は type・command・
    timeout だけ（Claude Code だけの shell を置かない）。timeout は PreToolUse・PostToolUse・SessionStart が 10 秒、SessionEnd が 3 秒（Codex の
    上限）。command は Codex の入口のスクリプト（codex-*.sh）を起こすだけ"""

    TIMEOUTS = {"PreToolUse": 10, "PostToolUse": 10, "SessionEnd": 3, "SessionStart": 10}

    def setUp(self):
        self.data = read_json(CODEX_ADAPTER)

    def test_manifest_points_to_the_adapter(self):
        manifest = read_json(CODEX_MANIFEST)
        self.assertEqual(manifest["hooks"], hook_testlib.CODEX_MANIFEST_HOOKS)
        self.assertEqual(os.path.normcase(os.path.join(PLUGIN, *manifest["hooks"][len("./"):].split("/"))), os.path.normcase(CODEX_ADAPTER))
        # 両方のマニフェストの名前・版・ライセンスは同じ。共通のスキルをすべて公開する。Claude Code の依存の欄を写さない
        claude = read_json(MANIFEST)
        self.assertEqual((manifest["name"], manifest["version"], manifest["license"]), (claude["name"], claude["version"], claude["license"]))
        self.assertEqual(manifest["skills"], "./skills/")
        for key in ("dependencies", "allowCrossMarketplaceDependenciesOn"):
            with self.subTest(key=key):
                self.assertNotIn(key, manifest)

    def test_events_match_claude_code(self):
        self.assertEqual(sorted(self.data), ["description", "hooks"])
        self.assertEqual(list(self.data["hooks"]), list(read_json(ADAPTER)["hooks"]))
        self.assertEqual(list(self.data["hooks"]), AdapterJson.EVENTS)

    def test_hook_shape(self):
        for event in AdapterJson.EVENTS:
            with self.subTest(event=event):
                entries = self.data["hooks"][event]
                self.assertEqual(len(entries), 1)
                # matcher を置かない（* は正規表現として読めず、check.mjs が拒む。matcher の無い項目がすべてに当たる）
                self.assertEqual(sorted(entries[0]), ["hooks"])
                self.assertEqual(len(entries[0]["hooks"]), 1)
                hook = entries[0]["hooks"][0]
                self.assertEqual(sorted(hook), ["command", "timeout", "type"])
                self.assertEqual((hook["type"], hook["timeout"]), ("command", self.TIMEOUTS[event]))
                self.assertEqual(hook["command"], 'bash "${PLUGIN_ROOT}/references/scripts/hooks/%s"' % hook_testlib.CODEX_ENTRIES[event])
                self.assertEqual(os.path.normcase(hook_testlib.entry_script(event, host="codex")), os.path.normcase(CODEX_ENTRY_FILES[event]))

    def test_hosts_do_not_share_entries(self):
        # Claude Code の設定は claude- の入口だけ、Codex の設定は codex- の入口だけを起こす（ホストは起きた入口の名前で決める）
        claude, codex = read_text(ADAPTER), read_text(CODEX_ADAPTER)
        for text, other in ((claude, "references/scripts/hooks/codex-"), (claude, "${PLUGIN_ROOT}"),
                            (codex, "references/scripts/hooks/claude-"), (codex, "${CLAUDE_PLUGIN_ROOT}"), (codex, '"shell"')):
            with self.subTest(other=other):
                self.assertNotIn(other, text)
        self.assertNotIn("onFailure", codex)


class CodexEntryScripts(unittest.TestCase):
    """Codex の入口のスクリプト（codex-pre.sh・codex-post.sh・codex-end.sh・codex-start.sh）。この版は何もしない: コードの行（注記を除く）は
    exit 0 の 1 行だけ（入力を読まず・何も書かず・制御面を見ず・guard.sh と seal.sh を起こさない）。この期待を変える（入口の中身を変える）
    ときは、入口のスクリプトの名前（command の綴り）も変える（Codex の信頼はフックの定義だけから作る値に結び付き、中身だけの変更では、この版で
    信頼した利用者のもとで新しい中身が確かめ直しなしで動く。references/scripts/hooks-contract.md の「中身を変えるときの決まり」）。0.1.0 の
    4 つの名前は凍結した一覧（FROZEN_0_1_0）に置き、その名前のファイルがあれば、中身が exit 0 だけであることを別に確かめる（入口の一覧と期待を
    一緒に変えても、名前を変えずに中身だけを変えた更新は落ちる）"""

    # 0.1.0 で配った入口の名前（凍結した一覧。書き換えない）。この名前のファイルが残る限り、中身は 0.1.0 と同じ何もしない形（コードの行は
    # exit 0 だけ）。中身を変えるときは新しい名前の入口を作る（入口の名前とこの試験の期待を一緒に変えて通す形にしない）
    FROZEN_0_1_0 = ("codex-pre.sh", "codex-post.sh", "codex-end.sh", "codex-start.sh")

    def test_code_lines(self):
        self.assertEqual(sorted(CODEX_ENTRY_FILES), sorted(AdapterJson.EVENTS))
        for event, path in sorted(CODEX_ENTRY_FILES.items()):
            with self.subTest(event=event):
                code = [line for line in read_text(path).split("\n") if line.strip() and not line.lstrip().startswith("#")]
                self.assertEqual(code, ["exit 0"])

    def test_frozen_names_keep_the_empty_body(self):
        # 中身だけを変えた更新（入口の名前は 0.1.0 のまま）は、この試験で落ちる。1 行目の shebang・注記・空行を除いたコードの行が exit 0 だけ
        folder = os.path.join(_SCRIPTS, "hooks")
        for name in self.FROZEN_0_1_0:
            path = os.path.join(folder, name)
            if not os.path.lexists(path):
                continue
            with self.subTest(name=name):
                self.assertTrue(os.path.isfile(path) and not os.path.islink(path))
                lines = read_text(path).split("\n")
                self.assertEqual(lines[0], "#!/usr/bin/env bash")
                code = [line for line in lines[1:] if line.strip() and not line.lstrip().startswith("#")]
                self.assertEqual(code, ["exit 0"])

    def test_shape_and_name(self):
        for event, path in sorted(CODEX_ENTRY_FILES.items()):
            text = read_text(path)
            with self.subTest(event=event):
                self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                self.assertTrue(text.endswith("\nexit 0\n"))
                self.assertNotIn("\r", text)
                # プラグインの名前を使わないので checks/naming.py の SHELL_FILES に置かない（一覧の外のシェルの規則が掛かる）
                self.assertNotIn("references/scripts/hooks/" + os.path.basename(path), naming.SHELL_FILES)


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class CodexAdapterCommand(unittest.TestCase):
    """Codex のフックの設定の command を bash -c で起こす通しの試験（Codex は command の ${PLUGIN_ROOT} を実行の前に文字として置き換えて
    シェルで起こす。ここでは PLUGIN_ROOT を環境に置いて bash -c に展開させる。PATH の先頭は試験の bash のフォルダ）。入力を読まず（標準入力の
    ファイルの位置が動かない）、何も書かず（標準出力・標準エラーが空で、ホーム・作業ディレクトリ・PLUGIN_DATA の中身が変わらない）、0 で
    終わる。一時のホームが空なら .claude を作らない。Claude Code の制御面に記録（診断区間の印・封印・pending・/clear の持ち越し・終わった
    セッションの封印）があっても同じで、同じ記録に Claude Code の SessionEnd の command を当てると封印が移る（記録が生きていること）"""

    SESSION = "019b4c2e-7a10-7d3e-9b2a-5c8d1e0f3a6b"
    OTHER = "019b4c2e-7a10-7d3e-9b2a-000000000002"
    RUN = "r20261123T010203Z-1a2b3c4d"

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-codex-adapter-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cwd = os.path.join(self.tmp, "cwd")
        self.data_dir = os.path.join(self.tmp, "plugin-data")
        os.makedirs(self.home)
        os.makedirs(self.cwd)
        self.base = os.path.join(self.home, *names.DATA_ROOT_RELATIVE)

    def env(self):
        env = envpolicy.child_env()
        env["HOME"] = self.home.replace("\\", "/")
        env["USERPROFILE"] = self.home
        # Codex はプラグインのフックに PLUGIN_ROOT・PLUGIN_DATA と、互換の CLAUDE_PLUGIN_ROOT・CLAUDE_PLUGIN_DATA を渡す
        env["PLUGIN_ROOT"] = env["CLAUDE_PLUGIN_ROOT"] = PLUGIN.replace("\\", "/")
        env["PLUGIN_DATA"] = env["CLAUDE_PLUGIN_DATA"] = self.data_dir.replace("\\", "/")
        env["TMP"] = env["TEMP"] = tempfile.gettempdir()
        env["PATH"] = os.path.dirname(os.path.abspath(BASH)) + os.pathsep + env.get("PATH", "")
        return env

    def payload(self, event):
        """Codex のフックの入力の形（共通の欄と、事象ごとの欄）"""
        data = {"session_id": self.SESSION, "transcript_path": None, "cwd": self.cwd.replace("\\", "/"), "hook_event_name": event, "model": "m"}
        if event in ("PreToolUse", "PostToolUse"):
            data.update({"turn_id": "t1", "permission_mode": "default", "tool_name": "Bash", "tool_use_id": "exec-1",
                         "tool_input": {"command": "rm -rf /"}})
            if event == "PostToolUse":
                data["tool_response"] = "x"
        elif event == "SessionStart":
            data["source"] = "startup"
        else:
            data["reason"] = "other"
        return json.dumps(data).encode("utf-8")

    def run_command(self, command, data):
        """command を bash -c で起こし、入力をファイルから標準入力に渡す。(終了コード, 標準出力, 標準エラー, 標準入力のファイルの位置)"""
        path = os.path.join(self.tmp, "stdin.json")
        with open(path, "wb") as handle:
            handle.write(data)
        with open(path, "rb") as handle:
            done = subprocess.run([BASH, "-c", command], stdin=handle, env=self.env(), cwd=self.cwd, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=120)
            offset = os.lseek(handle.fileno(), 0, os.SEEK_CUR)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"), offset

    @staticmethod
    def tree(root):
        """root の下のすべて（相対の綴り → 中身のバイト列。フォルダは None）"""
        found = {}
        for folder, dirs, files in os.walk(root):
            for name in dirs:
                found[os.path.relpath(os.path.join(folder, name), root)] = None
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, root)] = handle.read()
        return found

    def put(self, rel, text):
        path = os.path.join(self.base, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def write_records(self):
        """Claude Code の制御面の記録（診断区間の印・封印・pending・/clear の持ち越し・終わったセッションの封印）"""
        seal = '{"created_at":"2026-12-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n'
        self.put("control/%s/seal.json" % self.SESSION, seal % (self.RUN, self.SESSION))
        self.put("control/%s/window.json" % self.OTHER, '{"run_id":"%s","schema":"bb.window/1"}\n' % self.RUN)
        self.put("pending/p1.json", '{"run_id":"%s","schema":"bb.pending/1"}\n' % self.RUN)
        self.put("clear-handoff/ended/%s.json" % self.OTHER, '{"run_id":"%s","schema":"bb.clear-ended/1","session_id":"%s"}\n' % (self.RUN, self.OTHER))
        self.put("sealed-ended/%s.json" % self.OTHER, seal % (self.RUN, self.OTHER))

    def test_reading_is_detected(self):
        # 標準入力のファイルの位置の確かめが働くこと（入力を読む command は位置を動かす）
        rc, _out, _err, offset = self.run_command("cat >/dev/null", self.payload("PreToolUse"))
        self.assertEqual(rc, 0)
        self.assertGreater(offset, 0)

    def test_empty_home_stays_empty(self):
        for event in AdapterJson.EVENTS:
            with self.subTest(event=event):
                self.assertEqual(self.run_command(hook_testlib.command(event, host="codex"), self.payload(event)), (0, "", "", 0))
        self.assertEqual(os.listdir(self.home), [])
        self.assertEqual(os.listdir(self.cwd), [])
        self.assertFalse(os.path.lexists(self.data_dir))

    def test_claude_records_are_left_alone(self):
        self.write_records()
        before_home, before_cwd = self.tree(self.home), self.tree(self.cwd)
        for event in AdapterJson.EVENTS:
            with self.subTest(event=event):
                self.assertEqual(self.run_command(hook_testlib.command(event, host="codex"), self.payload(event)), (0, "", "", 0))
                self.assertEqual(self.tree(self.home), before_home)
                self.assertEqual(self.tree(self.cwd), before_cwd)
        self.assertFalse(os.path.lexists(self.data_dir))
        # 同じ記録に Claude Code の SessionEnd の command を当てると、封印を sealed-ended へ移す（Claude Code の入口には生きた記録）
        rc, out, _err, _offset = self.run_command(hook_testlib.command("SessionEnd"), self.payload("SessionEnd"))
        self.assertEqual((rc, out), (0, ""))
        self.assertFalse(os.path.lexists(os.path.join(self.base, "control", self.SESSION, "seal.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.base, "sealed-ended", self.SESSION + ".json")))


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
        # 入口のスクリプトの control/*/window.json の走査に掛からない「.」で始まる名前は診断区間の鍵にしない
        for sid in (".hidden", "..", "."):
            with self.subTest(sid=sid):
                with self.assertRaises(window.WindowUnsafe):
                    window.create_window(None, sid, "r20261123T010203Z-1a2b3c4d", "audit", {}, "x", {}, {})


class ShellSyntax(unittest.TestCase):
    """bash 4 以降の構文を使わない（AC-55。checks/sh_rules.py の前に、フックのファイル〔guard.sh・seal.sh・入口のスクリプト〕だけを確かめる）"""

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

    FILES = (GUARD_SH, SEAL_SH, TEST_HOOKS_SH) + tuple(ENTRY_FILES[event] for event in sorted(ENTRY_FILES)) \
        + tuple(CODEX_ENTRY_FILES[event] for event in sorted(CODEX_ENTRY_FILES))

    def test_no_bash4_constructs(self):
        for path in self.FILES:
            for number, line in self.code_lines(path):
                for pattern in self.PATTERNS:
                    with self.subTest(file=os.path.basename(path), line=number, pattern=pattern):
                        self.assertIsNone(re.search(pattern, line), line)

    def test_lf_and_shebang(self):
        for path in self.FILES:
            with self.subTest(file=os.path.basename(path)):
                text = read_text(path)
                self.assertNotIn("\r", text)
                self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
