# 診断区間の許可名のファイルと、フックの登録・Node.js の段（hooks/*.mjs）・python の段（guard.py）・seal.sh の一致の試験（AC-12・INV-51・AC-55）
# - window-allowlist.json の形・許可名・agents の欄が agents/ のファイル名と一致すること（INV-51）
# - bb_forms・canary_form・close_form が entry/dispatch の表と同じ正規表現であること
# - Node.js の段は window-allowlist.json を直接読み、許可名の写しを持たないこと。残る値（先頭の長さ・締め切り・片づけの古さ・理由文）が、
#   guard.py・core/window・seal.sh と同じこと
# - フックの登録（hooks/hooks.json）の形（shell bash・PreToolUse と PostToolUse は timeout 30・SessionStart と SessionEnd は 10・PreToolUse は
#   matcher を置かない・守りは onFailure が block）と、起動の行を bash -c で起こす通し（LauncherCommand。共有のランチャーから台を起こす。
#   PATH の偽の bash に当たらず、環境の関数と選択肢に左右されないこと）
# - LD-129 の (4)・LD-133 の (A)（x20 の M3）: 進捗の道具（progress_tools）は、フックの環境の CLAUDE_CODE_ENTRYPOINT が
#   progress_entrypoints（claude-desktop）のときだけ、2 つの段（診断区間の中の高速経路・封印のモード）が通すこと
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

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

import hook_testlib  # noqa: E402
from checks import sh_rules, surface_lint  # noqa: E402
from core import askbind, envpolicy, names, paths, schema, surface, window  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402
from inventory import work  # noqa: E402
from test_hooks_guard import ROOT, RUN, SID, GuardBase, hook_input  # noqa: E402  （診断区間と封印の偽物は guard の試験と同じ）

PLUGIN = paths.plugin_root()
ALLOWLIST = os.path.join(PLUGIN, "references", "safety", "window-allowlist.json")
MANIFEST = os.path.join(PLUGIN, ".claude-plugin", "plugin.json")
HOOKS = os.path.join(PLUGIN, *hook_testlib.HOOKS_REL.split("/"))
LAUNCH_LIST = os.path.join(PLUGIN, *surface_lint.LAUNCH_LIST.split("/"))
ENTRY = os.path.join(PLUGIN, "hooks", "run.mjs")
SEAL_SH = os.path.join(_SCRIPTS, "hooks", "seal.sh")
TEST_HOOKS_SH = os.path.join(_SCRIPTS, "hooks", "tests", "test_hooks.sh")
# Node.js の段の共通処理
MODULES = ("guard", "lexical", "places", "python", "records", "result", "seal")
BASH = hook_testlib.BASH
# B03（canary check）は診断区間が始まる前に 1 回だけ走るので診断区間の許可形に入れない（LD-87 の (5)）
WINDOW_FORMS = ["B%02d" % number for number in range(4, 32)]


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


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
        self.assertEqual(self.data["entry_relative"], "scripts/entry/bb.sh")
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

    @unittest.skipIf(hook_testlib.NODE is None, "環境: node が見つからない")
    def test_node_stage_follows_the_entrypoint(self):
        # Node.js の段だけで決まる所（診断区間の中の高速経路・封印のモード）でも、2 つの名前はフックの環境の入口の値が claude-desktop のときだけ
        # 0 で通り、ほかの面とほかの mcp__ccd_ の名前は通さない。読めない印と封印を置くので、高速経路に乗らない呼び出しは封印のモードに回って 2 に
        # なる。印を外すと、封印のモードだけの判定になる
        tools = [(name, self.INPUTS[name]) for name in self.NAMES] + [("mcp__ccd_session__mark_chapter", {}), ("mcp__ccd_turn__other", {})]
        rows = [("desktop", self.DESKTOP)] + [("other_%d" % index, env) for index, env in enumerate(self.OTHERS)]
        home = os.path.join(self.tmp, "sealed-home")
        session = os.path.join(home, *(names.DATA_ROOT_RELATIVE + ("control", SID)))
        os.makedirs(session)
        with open(os.path.join(session, "seal.json"), "w", encoding="utf-8") as handle:
            handle.write("{}\n")
        for state in ("window", "sealed"):
            marker = os.path.join(session, "window.json")
            if state == "window":
                with open(marker, "w", encoding="utf-8") as handle:
                    handle.write("{}\n")
            else:
                os.remove(marker)
            for row_id, extra in rows:
                for tool, tool_input in tools:
                    with self.subTest(state=state, row=row_id, tool=tool):
                        done = hook_testlib.run_hook("PreToolUse", hook_input(tool, tool_input), home, **extra)
                        self.assertEqual(done.returncode, 0 if row_id == "desktop" and tool in self.NAMES else 2, done.stderr[:300])


class NodeConstants(unittest.TestCase):
    """Node.js の段が持つ値の一致。許可名は window-allowlist.json を直接読むので、写しを持たない"""

    def setUp(self):
        self.modules = dict((name, read_text(os.path.join(_SCRIPTS, "hooks", name + ".mjs"))) for name in MODULES)
        self.entry = read_text(ENTRY)
        self.seal_sh = read_text(SEAL_SH)
        self.data = read_json(ALLOWLIST)

    def number(self, module, name):
        """<module>.mjs の「const 名前 = 数」の値"""
        match = re.search(r"^const %s = (\d+)(?: //.*)?$" % name, self.modules[module], re.M)
        self.assertIsNotNone(match, "%s の %s" % (module, name))
        return int(match.group(1))

    def shell_number(self, name):
        match = re.search(r"^%s=(\d+)$" % name, self.seal_sh, re.M)
        self.assertIsNotNone(match, name)
        return int(match.group(1))

    @unittest.skipIf(hook_testlib.NODE is None, "環境: node が見つからない")
    def test_allowlist_is_read_directly(self):
        # 高速許可・進捗の道具・許可形・ENTRY の綴り・鍵の一覧の写しを、Node.js の段に書かない
        copies = self.data["progress_tools"] + self.data["progress_entrypoints"] + [self.data["entry_relative"], "window close --run", "session end --run"]
        copies += [name for name in self.data["fast_path"] if name not in ("Read", "Grep", "Glob")]
        for module, text in self.modules.items():
            for word in copies:
                with self.subTest(module=module, word=word):
                    self.assertNotIn(word, text)
        self.assertIn("references/safety/window-allowlist.json", self.modules["guard"])
        # 振る舞いも許可名どおり: 高速許可の道具だけがその場で通り、命令の形は close_form と B31
        self.assertEqual(guard.SEAL_END_FORM_ID, "B31")
        tools = self.data["fast_path"] + self.data["progress_tools"] + sorted(self.data["conditional"]) + self.data["always_deny"]
        rows = [["quick", hook_input(tool, {}).decode("utf-8")] for tool in tools]
        self.assertEqual(hook_testlib.call(rows), [tool in self.data["fast_path"] for tool in tools])
        root = "C:/plug"
        entry = root + "/" + self.data["entry_relative"]
        for name, rest in (("close", "window close --run " + RUN), ("end", "session end --run " + RUN)):
            for tool, spec in self.data["command_tools"].items():
                inputs = [dict((key, "x") for key in spec["input_keys"]), {}, {"x": 1}]
                texts = [json.dumps(json.loads(hook_input(tool, dict([("command", 'bash "%s" %s' % (entry, rest))] + [(key, value) for key, value in extra.items() if key != "command"])))) for extra in inputs]
                with self.subTest(form=name, tool=tool):
                    self.assertEqual(hook_testlib.call([[name, text, root, RUN] for text in texts]), [True, True, False])
        self.assertEqual(sorted(guard.COMMAND_TOOLS), sorted(self.data["command_tools"]))

    def test_limits(self):
        # 綴りで読む先頭（先頭の 4,096 バイト）・ENTRY の長さ・記録を読む上限・作成からの診断区間の最長（core/window と同じ）・python の段の入力の上限
        self.assertEqual(self.number("lexical", "headLimit"), 4096)
        self.assertEqual(self.number("lexical", "entryLimit"), 1024)
        self.assertEqual(self.number("records", "contentLimit"), 65536)
        self.assertEqual(self.number("records", "windowLimit"), window.WINDOW_MAX_S)
        self.assertEqual(guard.INPUT_LIMIT, 262144)

    def test_ask_constant(self):
        # LD-95 の (3): 封印のモードの AskUserQuestion の形（骨組みの正規表現）の鍵は、許可する欄の一覧の名前だけで、問と選択肢の鍵の並びは
        # 一覧の並び（問の正規形）と同じ
        lines = dict(re.findall(r"^const (option|question|asked) = (.*)$", self.modules["lexical"], re.M))
        keys = dict((name, re.findall(r"@([A-Za-z_]+):", line)) for name, line in lines.items())
        self.assertEqual(keys, {"option": self.data["ask_option_keys"], "question": self.data["ask_question_keys"], "asked": self.data["ask_input_keys"]})
        for line in lines.values():
            for word in self.data["ask_denied_keys"]:
                self.assertNotIn(word, line)

    def test_deadline_constants(self):
        # LD-121: python の段の締め切りは起動から 20 秒（入口の上限より 3 秒前）、python の予算の幅は 3 秒。フックの登録の timeout より短い
        limits = dict((name, int(limit)) for name, limit in re.findall(r"^  '([a-z-]+)': \{.*limitMs: (\d+) \}", self.entry, re.M))
        self.assertEqual(sorted(limits), sorted(hook_testlib.feature(event)[1] for event in HooksJson.EVENTS))
        for event in HooksJson.EVENTS:
            with self.subTest(event=event):
                self.assertLess(limits[hook_testlib.feature(event)[1]], HooksJson.TIMEOUTS[event] * 1000)
        for name in ("window-guard", "answer-record"):
            self.assertEqual(limits[name] - self.number("python", "closing") * 1000, guard.DEADLINE_S * 1000)
        self.assertEqual(guard.DEADLINE_S, 20)
        # 端末の時計が戻っても、python の段を待つのは、残りの無い呼び出しの既定（締め切り − 1 秒）まで
        self.assertEqual(self.number("python", "longest"), guard.DEADLINE_S - 1)
        self.assertEqual(self.number("python", "reserve"), guard.BUDGET_MARGIN_S)
        self.assertEqual(guard.BUDGET_MARGIN_S, 3)
        self.assertLessEqual(guard.REMAIN_MAX_S, 60)

    def test_split_constants_are_gone(self):
        # LD-133（U20）: Cowork の分かれた形の canary の段・錨・フックの python の部品は無い
        for module, text in list(self.modules.items()) + [("run", self.entry)]:
            for name in ("hookrun", "split.json", "split-window", "mcp__workspace__bash"):
                with self.subTest(module=module, name=name):
                    self.assertNotIn(name, text)

    def test_production_has_no_replacement(self):
        # 本番の入口と共通処理には、ホームや判定を差し替える手段が無い（差し替えは、試験の台〔hooks/tests/swap.mjs〕が読み込むときに包んで行う）
        for module, text in list(self.modules.items()) + [("run", self.entry)]:
            for word in ("DRIVE_", "swap", "registerHooks", "os.homedir", "homedir(", "process.env.HOME)", "process.env.USERPROFILE)"):
                with self.subTest(module=module, word=word):
                    self.assertNotIn(word, text)

    def test_exit_codes(self):
        # 入口が自分で決める終了コードは、使う部品を読み込めないときの 91 だけ（ランチャーが、守りなら 2、ほかなら 0 に直す。ほかの終わり方は、共有の
        # 入口の部品が決める）。seal.sh（利用者が端末で打つ release）は 0・1・2
        self.assertEqual(re.findall(r"process\.exit\w*[^\s;]*(?: = (\S+))?", self.entry), ["91"])
        for text in self.modules.values():
            self.assertNotIn("process.exit", text)
        self.assertEqual(set(re.findall(r"\bexit\s+([^\s;'\"]+)", self.seal_sh)), {"0", "1", "2"})

    def test_lines_agree(self):
        # 止めたときの文は 2 つの段で同じ。封印と /clear の持ち越しの 2 行目は新しいセッションの作り方だけで、封印したセッションは外す対象では
        # ないので、外し方の文書の案内・解除の命令・置き場所・待つ時間を書かない
        text = self.modules["guard"]
        prefix = len(names.DISPLAY_PREFIX)
        self.assertEqual((guard.SEAL_LINES[1], guard.CLEAR_HANDOFF_LINES[1]), (guard.NEW_SESSION_LINE, guard.NEW_SESSION_LINE))
        self.assertEqual(text.count(guard.NEW_SESSION_LINE), 1)
        self.assertEqual(text.count("止めました"), 4)
        for lines, unwanted in ((guard.SEAL_LINES, ("window close", "bash \"", "release", "seal.sh", "seal.json", "sealed-ended", "削除", "消して", "外し方", "incident.md")),
                                (guard.CLEAR_HANDOFF_LINES, ("window close", "bash \"", "seal.json", "sealed-ended", "clear-handoff", "削除", "消して", "外し", "待って", "秒", "分後"))):
            with self.subTest(line=lines[0]):
                self.assertEqual(len(lines), 2)
                self.assertTrue(lines[0].startswith(names.DISPLAY_PREFIX))
                self.assertIn("`${PLUGIN}: %s`, newSession)" % lines[0][prefix:], text)
                for line in lines:
                    for word in unwanted:
                        self.assertNotIn(word, line)
        self.assertEqual(guard.CLEAR_HANDOFF_CODE, "deny.clear_handoff")
        # x20 の UX の M11: 2 行目は、新しいセッションの作り方（CLI は起動し直し・Claude Desktop は新しい会話）を示す
        for word in ("CLI", "起動し直し", "Claude Desktop", "新しい会話"):
            self.assertIn(word, guard.NEW_SESSION_LINE)
        # 判定の失敗で止める文（1 行目の末尾は、停止ファイルの行を出す止めの DENY_TAIL_STOP）と停止ファイルの行
        self.assertIn("`${PLUGIN}: %s${why}%s`," % (guard.DENY_HEAD[prefix:], guard.DENY_TAIL_STOP), text)
        self.assertIn("`%s`)" % (guard.STOP_LINE % ("${area}", "${area}", "${session}")), text)
        self.assertIn("export const area = `%s`\n" % names.DATA_ROOT_SLASH.replace(names.PLUGIN_NAME, "${PLUGIN}"), self.modules["records"])
        self.assertIn("（作ると、消すまで次の診断を始められません）", guard.STOP_LINE)
        self.assertNotIn("利用者の操作は要りません", text)
        # python の書く行のうち、モデルに返す行の頭
        heads = re.search(r"^const heads = \[(.*)\]$", self.modules["python"], re.M).group(1)
        for line in [guard.MODEL_HINTS["deny.agent_background"], guard.STOP_LINE, guard.NEW_SESSION_LINE]:
            with self.subTest(line=line[:20]):
                self.assertTrue(any(line.startswith(head) for head in re.findall(r"'([^']+)'", heads)))

    def test_tidy_agrees_with_release(self):
        # 残った記録の片づけは、Node.js の処理（records.mjs・seal.mjs）と、利用者が端末で打つ seal.sh release で同じ値を使う
        self.assertEqual(self.number("records", "windowLimit"), self.shell_number("SEAL_WINDOW_MAX_S"))
        self.assertEqual(self.number("records", "contentLimit"), self.shell_number("SEAL_FILE_MAX"))
        self.assertEqual(self.number("records", "windowOf"), 60)
        self.assertIn("const keepFor = windowOf * 2\n", self.modules["records"])
        self.assertEqual(self.shell_number("SEAL_CLEAR_KEEP_S"), 120)
        # 開いたままのセッションの手がかりの時間（残った封印の知らせが数える古さ）は、診断区間の最長と同じ。知らせの文の「8 時間」もこの値
        self.assertEqual((self.number("seal", "recent"), self.shell_number("SEAL_RECENT_S")), (window.WINDOW_MAX_S, window.WINDOW_MAX_S))
        self.assertEqual(window.WINDOW_MAX_S, 8 * 3600)
        # 実行の分からない封印の ID
        unknown = re.search(r"^const unknownRun = '([^']*)'$", self.modules["seal"], re.M).group(1)
        self.assertEqual(re.search(r"^SEAL_CLEAR_RUN_UNKNOWN='([^']*)'$", self.seal_sh, re.M).group(1), unknown)

    @unittest.skipIf(BASH is None or hook_testlib.NODE is None, "環境: bash か node が見つからない")
    def test_tidy_removes_the_same_records_as_release(self):
        # 同じ記録を 2 つのホームに置き、SessionStart（startup）と release（端末でないので一覧は出さずに 2 で終わる。片づけは先に済む）で、
        # 残る記録が同じになる
        now = int(time.time())

        def iso(epoch):
            return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(epoch))

        def marker(sid, left, schema_name="bb.window/1"):
            return '{"created_epoch":%d,"expires_epoch":%d,"schema":"%s","session_id":"%s"}\n' % (min(now, now + left) - 10, now + left, schema_name, sid)

        def waiting(left, schema_name="bb.pending/1"):
            return '{"expires_at":"%s","schema":"%s"}\n' % (iso(now + left), schema_name)

        def handed(age, kind="ended"):
            return '{"cwd_key":"?","epoch":%d,"project_key":"?","schema":"bb.clear-%s/1","session_id":"x"}\n' % (now - age, kind)

        files = {
            "control/live/window.json": (marker("live", 1000), 0), "control/dead/window.json": (marker("dead", -10), 0),
            "control/long/window.json": ('{"created_epoch":%d,"expires_epoch":%d,"schema":"bb.window/1"}\n' % (now - 28810, now + 1000), 0),
            "control/next/window.json": (marker("next", -10, "bb.window/2"), 0), "control/broken/window.json": ("{", 0),
            "control/live/.window.json.tidy.1.2": (marker("live", -10), 0), "control/dead/.window.json.tidy.1.2": (marker("dead", 1000), 0),
            "control/sealed/seal.json": ('{"run_id":"%s","schema":"bb.seal/1","session_id":"sealed"}\n' % RUN, 0), "control/sealed/resumed": ("{}\n", 0),
            "pending/a.json": (waiting(-10), 0), "pending/b.json": (waiting(1000), 0), "pending/c.json": (waiting(-10, "bb.pending/2"), 0), "pending/d.json": ("{", 0),
            "clear-handoff/ended/new.json": (handed(5), 500), "clear-handoff/ended/old.json": (handed(130), 0), "clear-handoff/ended/ahead.json": (handed(-130), 0),
            "clear-handoff/ended/bad-old.json": ("{", 500), "clear-handoff/ended/bad-new.json": ("{", 0), "clear-handoff/started/old.json": (handed(130, "started"), 0),
            "clear-handoff/started/bad-old.json": ("", 500), "sealed-ended/x.json": ("{}\n", 90000), ".seal-ref.%d.1.2" % (now - 100): ("", 0), ".seal-ref.%d.1.2" % now: ("", 0),
        }

        def left_after(argv, env, text=None):
            home = tempfile.mkdtemp(prefix="bb-tidy-")
            self.addCleanup(shutil.rmtree, home, True)
            base = os.path.join(home, *names.DATA_ROOT_RELATIVE)
            for rel, (content, age) in files.items():
                path = os.path.join(base, *rel.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(content)
                os.utime(path, (now - age, now - age))
            done = subprocess.run(argv, input=text, env=hook_testlib.hook_env(home, **env), capture_output=True, encoding="utf-8", errors="replace", timeout=120)
            found = []
            for folder, _dirs, items in os.walk(base):
                for item in items:
                    rel = os.path.relpath(os.path.join(folder, item), base).replace("\\", "/")
                    found.append(re.sub(r"(/broken/[a-z]+\..*\.json)\..*$", r"\1", rel))
            return done.returncode, sorted(found)

        start = json.dumps({"session_id": SID, "cwd": self.__class__.__name__, "hook_event_name": "SessionStart", "source": "startup"})
        rc, by_node = left_after(hook_testlib.hook_argv("SessionStart"), {}, start)
        self.assertEqual(rc, 0)
        rc, by_shell = left_after([BASH, "-p", SEAL_SH.replace("\\", "/"), "release"], {}, "")
        self.assertEqual(rc, 2)
        self.assertEqual(by_node, by_shell)
        gone = sorted(set(files) - set(by_node))
        self.assertEqual(gone, sorted([
            "control/dead/window.json", "control/long/window.json", "control/live/.window.json.tidy.1.2", "pending/a.json", "clear-handoff/ended/old.json",
            "clear-handoff/ended/ahead.json", "clear-handoff/ended/bad-old.json", "clear-handoff/started/old.json", "clear-handoff/started/bad-old.json",
            ".seal-ref.%d.1.2" % (now - 100)]))


class HooksJson(unittest.TestCase):
    # PreToolUse（診断区間と封印の検査。LD-133: Cowork の仮想マシンのシェルの入り口は外したので 1 本。matcher を置かず、すべての道具の
    # 呼び出しに当てる）・PostToolUse（AskUserQuestion の回答の記録。LD-86 の (1)）・SessionEnd と SessionStart（封印を移す・戻す。LD-87 の (3)(4)）
    EVENTS = ["PreToolUse", "PostToolUse", "SessionEnd", "SessionStart"]
    MATCHERS = {"PostToolUse": "AskUserQuestion"}
    # LD-121 の (4): PreToolUse と PostToolUse は 30 秒（python の段の締め切り 20 秒より長い）、SessionStart・SessionEnd は 10 秒
    TIMEOUTS = {"PreToolUse": 30, "PostToolUse": 30, "SessionEnd": 10, "SessionStart": 10}
    # 走査する記録（PreToolUse は診断区間の印・封印〔LD-87 の (4)〕・pending・/clear の持ち越しの記録〔LD-132 の補いの M-1 の (b)〕、
    # PostToolUse は診断区間の印だけ〔記録は診断区間の中にあるときだけ〕、SessionEnd は封印と診断区間の印〔LD-132〕、SessionStart は終わった
    # セッションの封印・封印・診断区間の印・/clear で終わったセッションの記録〔LD-132〕）。1 つも無ければ、ランチャーが node を起こさずに終える
    SCANS = {
        "PreToolUse": ("control/*/window.json", "control/*/seal.json", "pending/*.json", "clear-handoff/ended/*.json"),
        "PostToolUse": ("control/*/window.json",),
        "SessionEnd": ("control/*/seal.json", "control/*/window.json"),
        "SessionStart": ("sealed-ended/*.json", "control/*/seal.json", "control/*/window.json", "clear-handoff/ended/*.json"),
    }

    def setUp(self):
        self.data = read_json(HOOKS)

    def test_manifest_leaves_the_default_place(self):
        # フックの登録は、Claude Code が既定で読む hooks/hooks.json に置く。plugin.json の hooks の鍵でも指すと二重に登録される
        self.assertNotIn("hooks", read_json(MANIFEST))
        self.assertTrue(os.path.isfile(HOOKS))

    def test_events_and_hook_shape(self):
        self.assertEqual(list(self.data["hooks"]), self.EVENTS)
        for event in self.EVENTS:
            with self.subTest(event=event):
                entries = self.data["hooks"][event]
                self.assertEqual(len(entries), 1)
                entry = entries[0]
                self.assertEqual(len(entry["hooks"]), 1)
                hook = entry["hooks"][0]
                self.assertEqual(sorted(hook), ["command", "onFailure", "shell", "timeout", "type"])
                self.assertEqual((hook["type"], hook["shell"], hook["timeout"]), ("command", "bash", self.TIMEOUTS[event]))
                if event in self.MATCHERS:
                    self.assertEqual(sorted(entry), ["hooks", "matcher"])
                    self.assertEqual(entry["matcher"], self.MATCHERS[event])
                else:
                    # PreToolUse は matcher を置かない（matcher の無い項目がすべての道具の呼び出しに当たる。* は正規表現として読めず、空の値は
                    # 全部の道具に当たる意味を版の解釈に任せるので置かない）。SessionEnd・SessionStart の source・reason の絞り込みは seal.mjs が
                    # 入力で行う（matcher に頼らない）
                    self.assertEqual(sorted(entry), ["hooks"])
                # 守りは、起動の失敗（node が無い・部品が無い・時間切れ）を拒否にする。ほかの 3 つは通す
                kind = hook_testlib.feature(event)[0]
                self.assertEqual((kind, hook["onFailure"]), ("guard", "block") if event == "PreToolUse" else ("lifecycle", "continue"))
                # 起動の行は、/bin/bash を特権モード（-p）で起こす 1 つの綴り。記録の置き場所を書かない（止めると、Claude Code が行をモデルに渡す）
                self.assertEqual(hook["command"], surface_lint.hook_command(event))
                self.assertTrue(hook["command"].startswith('/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/'))
                self.assertNotIn(".local", hook["command"])
                # 走査する記録は、ランチャーの読む一覧にある。本プラグインの名前（core/names.py）の置き場所だけ
                head = "marker %s %s " % (hook_testlib.feature(event)[1], event)
                scanned = [line[len(head):] for line in read_text(LAUNCH_LIST).split("\n") if line.startswith(head)]
                self.assertEqual(scanned, [names.DATA_ROOT_SLASH + "/" + place for place in self.SCANS[event]])

    def test_no_split_entry(self):
        # LD-133（U20）: 道具の名前ごとの PreToolUse の入り口（Cowork の仮想マシンのシェルの段）と、錨の記録の走査は無い
        self.assertEqual([sorted(entry) for entry in self.data["hooks"]["PreToolUse"]], [["hooks"]])
        for word in ("mcp__workspace__bash", "split", "Cowork"):
            with self.subTest(word=word):
                self.assertNotIn(word, read_text(HOOKS))


@unittest.skipIf(BASH is None or hook_testlib.NODE is None, "環境: bash か node が見つからない")
class LauncherCommand(unittest.TestCase):
    """フックの登録の起動の行を、Claude Code と同じく bash -c で起こす通しの試験。替えるのは 2 つだけ: 入口（hooks/run.mjs）を、それをそのまま
    読み込む台（hooks/tests/drive.mjs）にし、本物のホームで探される目印を外す（目印は台が一時のホームで見る）。一時のホームを使い、利用者の
    ホーム側の基点に触れない"""

    # 環境の選択肢と関数。起動の行の bash は特権モード（-p）なので、どれも読まない。外側の bash に効く SHELLOPTS の noexec と BASH_ENV の中の
    # exit は、プラグインの中からは塞げないので、ここに入れない
    PRIVILEGED_ROWS = (
        ("noglob", {"SHELLOPTS": "braceexpand:hashall:interactive-comments:noglob"}),
        ("failglob", {"BASHOPTS": "failglob"}),
        ("onecmd", {"SHELLOPTS": "braceexpand:hashall:interactive-comments:onecmd"}),
        ("function-exec", {"BASH_FUNC_exec%%": "() { builtin exit 0; }"}),
        ("function-bracket", {"BASH_FUNC_[%%": "() { return 1; }"}),
        ("function-cd", {"BASH_FUNC_cd%%": "() { builtin exit 0; }"}),
    )

    SESSION = "5b82308b-4773-4dea-9424-e47e5e450d22"

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-launcher-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cwd = os.path.join(self.tmp, "cwd")
        os.makedirs(self.home)
        os.makedirs(self.cwd)
        self.base = os.path.join(self.home, *names.DATA_ROOT_RELATIVE)

    def run_text(self, text, data, path=None, outer=None, extra=None):
        """命令の文字列 text を bash -c で起こし（outer を渡すと、外側の bash でその文を実行してから text を eval する。extra はフックの環境に
        足す変数）、入力の JSON を標準入力に渡す。(終了コード, 標準出力, 標準エラー)"""
        env = hook_testlib.hook_env(self.home, **(extra or {}))
        if path is not None:
            env["PATH"] = path
        argv = [BASH, "-c", text] if outer is None else [BASH, "-c", outer + '; eval "$1"', "bb-launcher", text]
        done = subprocess.run(argv, input=json.dumps(data, ensure_ascii=False).encode("utf-8"), env=env, cwd=self.cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

    @staticmethod
    def line(event):
        """登録の起動の行の、入口を台に替え、目印を外したもの"""
        command = hook_testlib.handler(event)["command"].split(' ".claude/', 1)[0]
        assert command.count("/hooks/run.mjs") == 1
        return command.replace("/hooks/run.mjs", "/scripts/hooks/tests/drive.mjs")

    def run_command(self, event, data, path=None, outer=None, extra=None):
        return self.run_text(self.line(event), data, path, outer, extra)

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
                "hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_launcher"}

    def session_input(self, event, **extra):
        data = {"session_id": self.SESSION, "transcript_path": "t.jsonl", "cwd": self.cwd.replace("\\", "/"), "hook_event_name": event}
        data.update(extra)
        return data

    def put(self, rel):
        path = os.path.join(self.base, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write('{"created_at":"2026-12-01T00:00:00.000Z","run_id":"r20261123T010203Z-1a2b3c4d","schema":"bb.seal/1","session_id":"%s"}\n' % self.SESSION)
        return path

    def write_seal(self):
        return self.put("control/%s/seal.json" % self.SESSION)

    def ended_path(self):
        return os.path.join(self.base, "sealed-ended", self.SESSION + ".json")

    def assert_blocked(self, result):
        """封印の 2 行だけで止まった"""
        self.assertEqual(result, (2, "", "\n".join(guard.SEAL_LINES) + "\n"))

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
        # resume が戻す（起動の行 → ランチャー → 入口 → 共通処理の通し）
        control = self.write_seal()
        self.assert_blocked(self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"})))
        self.assertEqual(self.run_command("PreToolUse", self.tool_input("Read", {"file_path": "C:/x/a.txt"})), (0, "", ""))
        self.assertEqual(self.run_command("SessionEnd", self.session_input("SessionEnd", reason="other")), (0, "", ""))
        self.assertFalse(os.path.lexists(control))
        self.assertTrue(os.path.isfile(self.ended_path()))
        self.assertEqual(self.run_command("SessionStart", self.session_input("SessionStart", source="resume"))[:2], (0, ""))
        self.assertTrue(os.path.isfile(control))
        self.assertFalse(os.path.lexists(self.ended_path()))

    def test_command_does_not_look_up_bash(self):
        # 起動の行は /bin/bash を絶対の綴りで起こし、PATH で bash を探さない。PATH に bash が無くても、PATH の先頭に偽の bash（何もせずに 127 で
        # 終わるもの・印を書いて 0 で終わるもの）があっても、本物の入口が動いて封印どおりに止める・通す（4 つのイベントとも）。偽の bash は
        # 起きない（印が無い）
        mark = os.path.join(self.tmp, "fake-bash-ran")
        real = envpolicy.child_env().get("PATH", "")
        only_node = os.path.dirname(hook_testlib.NODE)
        failing = self.fake_bash("fake-127", "exit 127\n")
        marking = self.fake_bash("fake-mark", 'printf x >"%s"\nexit 0\n' % mark.replace("\\", "/"))
        # 陽性の対照: PATH で bash を探す命令なら、偽の bash に当たる（127 で終わる・印を書く）
        self.assertEqual(self.run_text("bash -c :", {}, path=failing + os.pathsep + real)[0], 127)
        self.assertEqual(self.run_text("bash -c :", {}, path=marking + os.pathsep + real)[0], 0)
        self.assertTrue(os.path.isfile(mark))
        os.remove(mark)
        for label, path in (("only-node", only_node), ("fake-127", failing + os.pathsep + real), ("fake-mark", marking + os.pathsep + real)):
            with self.subTest(path=label):
                shutil.rmtree(self.base, True)
                control = self.write_seal()
                self.assert_blocked(self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}), path=path))
                self.assertEqual(self.run_command("PreToolUse", self.tool_input("Read", {"file_path": "C:/x/a.txt"}), path=path), (0, "", ""))
                self.assertEqual(self.run_command("PostToolUse", self.tool_input("AskUserQuestion", {"questions": []}, "PostToolUse"), path=path),
                                 (0, "", ""))
                self.assertEqual(self.run_command("SessionEnd", self.session_input("SessionEnd", reason="other"), path=path), (0, "", ""))
                self.assertFalse(os.path.lexists(control))
                self.assertEqual(self.run_command("SessionStart", self.session_input("SessionStart", source="resume"), path=path)[:2], (0, ""))
                self.assertTrue(os.path.isfile(control))
        self.assertFalse(os.path.lexists(mark))

    def test_missing_node(self):
        # node が PATH に無ければ、守りは止め、ほかの 3 つは何もせずに通す
        control = self.write_seal()
        empty = os.path.join(self.tmp, "no-node")
        os.makedirs(empty)
        rc, out, err = self.run_command("PreToolUse", self.tool_input("Read", {"file_path": "C:/x/a.txt"}), path=empty)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("NODE_MISSING", err)
        rc, out, err = self.run_command("SessionEnd", self.session_input("SessionEnd", reason="other"), path=empty)
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("NODE_MISSING", err)
        self.assertTrue(os.path.isfile(control))

    def test_outer_shell_without_bash_variable(self):
        # 起動の行は $BASH を使わないので、外側のシェルに $BASH が無くても、同じに止める
        self.write_seal()
        self.assert_blocked(self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}), outer="unset BASH"))

    def bash_env_rows(self):
        """BASH_ENV が指すファイルの中の選択肢の行（set -f。-p の bash は BASH_ENV を読まない。起動の行を評価する外側の bash は読むが、行の綴りの
        glob の文字は引用符の中だけなので、外側には効かない。ファイルは一時フォルダに作る）"""
        path = os.path.join(self.tmp, "bash-env-noglob.sh")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("set -f\n")
        return [("bash-env-noglob", {"BASH_ENV": path.replace("\\", "/")})]

    def test_privileged_entry_ignores_environment(self):
        # フックの環境に SHELLOPTS（noglob・onecmd）・BASHOPTS（failglob）・環境の関数（exec・[・cd）・BASH_ENV が指すファイルの選択肢（set -f）が
        # あっても、封印のある PreToolUse は止め（2 と封印の 2 行）、sealed-ended だけのセッションの SessionStart（resume）は封印を戻す
        for label, extra in list(self.PRIVILEGED_ROWS) + self.bash_env_rows():
            with self.subTest(env=label):
                shutil.rmtree(self.base, True)
                self.write_seal()
                self.assert_blocked(self.run_command("PreToolUse", self.tool_input("Bash", {"command": "rm -rf /"}), extra=extra))
                shutil.rmtree(self.base, True)
                ended = self.put("sealed-ended/%s.json" % self.SESSION)
                self.assertEqual(self.run_command("SessionStart", self.session_input("SessionStart", source="resume"), extra=extra)[:2], (0, ""))
                self.assertTrue(os.path.isfile(os.path.join(self.base, "control", self.SESSION, "seal.json")))
                self.assertFalse(os.path.lexists(ended))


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
        # ランチャーの control/*/window.json の走査に掛からない「.」で始まる名前は診断区間の鍵にしない
        for sid in (".hidden", "..", "."):
            with self.subTest(sid=sid):
                with self.assertRaises(window.WindowUnsafe):
                    window.create_window(None, sid, "r20261123T010203Z-1a2b3c4d", "audit", {}, "x", {}, {})


class ShellSyntax(unittest.TestCase):
    """bash 4 以降の構文を使わない（AC-55。checks/sh_rules.py の前に、フックのファイル〔seal.sh と試験の test_hooks.sh〕だけを確かめる）"""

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
        # LD-132 の補い 2 の N-2: seal.sh は、今の時刻に bash 5 以降の EPOCHSECONDS を版で分けた 1 行の形だけで使う（1 か所）
        lines = [line for line in read_text(SEAL_SH).split("\n") if "EPOCHSECONDS" in line and not line.lstrip().startswith("#")]
        self.assertEqual(len(lines), 1, lines)
        self.assertIsNotNone(sh_rules.GUARDED_EPOCHSECONDS.match(lines[0]), lines[0])

    FILES = (SEAL_SH, TEST_HOOKS_SH)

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
