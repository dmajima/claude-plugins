"""extension-review の機械検査（run_checks.py）の試験。

新構成と旧構成を置き場で見分け、それぞれの規則だけを当てることを確かめる。
期待値は、設計書 第2版の 1.2・5・6.4・10.2 節、構造規約（conventions-structure.md）、ADR-101〜106 の文面から決める。
検体は全て一時ディレクトリに作る。リポジトリの plugins/ は、旧版との一致を見る試験だけが読む。

    <仮想環境の python> -I -B tests/v100/checks/test_run_checks.py
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import collections
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "sources/extension-toolkit/core"
CHECKER = CORE / "skills/extension-review/scripts/checks/run_checks.py"
# 旧構成が撤去されたら無くなる。そのときは、一致を見る試験を飛ばす。
PREVIOUS = ROOT / "plugins/extension-toolkit/skills/extension-review/references/scripts/checks/run_checks.py"
MIT = (CORE / "LICENSE").read_text(encoding="utf-8")
HEADINGS = ("責務", "責務外", "トリガー条件", "前提", "実行モード判定", "実行フロー", "重要な制約", "参照")
HOSTS = ("portable", "codex", "copilot", "claude-code")

MISPLACED_NEW = "references/scripts の旧配置"
MISPLACED_OLD = "直下 scripts の旧配置"
SETUP_MISSING = "外部 Python 依存の共通セットアップ不足"

# ADR-105 が定める起こし方。<ルート> は、配布先ごとの変数。
BASH_LINE = '/bin/bash -p "{0}/scripts/_shared/launch/launch.sh" advice "{0}/{1}/run.mjs" edit-advice PreToolUse'
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
POWERSHELL_LINE = (POWERSHELL + ' -NoProfile -NonInteractive -ExecutionPolicy Bypass -File '
                   '"{0}/scripts/_shared/launch/launch.ps1" advice "{0}/{1}/run.mjs" edit-advice PreToolUse')


def skill(name="demo", description="対象を調べて報告する。", extra=""):
    body = "\n".join(f"## {heading}\n\n本文\n" for heading in HEADINGS)
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# 検体\n\n{body}\n{extra}\n"


def flat(result):
    return [(issue["severity"], issue["item"]) for issue in result["issues"]]


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="run checks 検体 ")
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
        self.env.update(HOME=str(self.tmp), USERPROFILE=str(self.tmp), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        # 検査器が、ホストの変数の指す別のプラグインを読まないことも、全ての試験で確かめる（ADR-102）。
        self.env["CLAUDE_PLUGIN_ROOT"] = str(self.tmp / "別のプラグイン")

    def write(self, path, data):
        place = self.repo / path
        place.parent.mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        place.write_text(text, encoding="utf-8", newline="\n")
        return place

    def edit(self, path, change):
        data = json.loads((self.repo / path).read_text(encoding="utf-8"))
        change(data)
        self.write(path, data)

    # --- 検体 ---

    def new_plugin(self, name="sample", version="1.0.0", description="検体のプラグイン"):
        """新構成のプラグイン。正本と 4 つのアダプター（設計書 1.2・5.5 節の配置）。"""
        core = f"sources/{name}/core"
        ids = ["skill:demo", "hook:edit-advice"]
        self.write(f"sources/{name}/targets.json", {
            "formatVersion": 1, "name": name, "skills": ["demo"], "mcpServers": [], "features": ["edit-advice"], "shared": ["launch"],
            "dependencies": [], "targets": {host: ({"required": ids} if host != "portable" else
                                                   {"required": ids[:1], "unsupported": {ids[1]: "固有機能を持たない"}}) for host in HOSTS}})
        self.write(f"{core}/plugin.json", {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json", "name": name, "version": version,
            "description": description, "author": {"name": "Example"}, "license": "MIT"})
        self.write(f"{core}/LICENSE", MIT)
        self.write(f"{core}/README.md", f"# {name}\n\n## ライセンス\n\n[MIT License](LICENSE)\n")
        self.write(f"{core}/features.json", {"formatVersion": 1, "features": {"edit-advice": {"kind": "advice", "module": "scripts/hooks/edit-advice.mjs"}}})
        self.write(f"{core}/scripts/hooks/edit-advice.mjs", "export const advise = () => ({ status: 'ok' })\n")
        self.write(f"{core}/agents/inspector.md", "---\nname: inspector\ndescription: 結果を読む担当\n---\n\n# 担当\n")
        self.write(f"{core}/skills/demo/SKILL.md", skill())
        self.write(f"{core}/skills/demo/README.md", "# demo\n")
        self.write(f"{core}/skills/demo/scripts/tool.mjs", "export const tool = 1\n")
        for host in HOSTS:
            folder = f"client-adapters/{host}/{name}"
            self.write(f"{folder}/adapter.json", {"formatVersion": 1, "target": host, "os": ["windows", "linux"], "display": {"category": "x"}})
            self.write(f"{folder}/readme.md", "導入手順\n")
            self.write(f"{folder}/host.md", "# ホスト別の補足\n")
        groups = [{"matcher": "Edit", "hooks": [{"type": "command", "timeout": 15}]}]
        for host, event, entries in (("claude-code", "PreToolUse", groups), ("codex", "PreToolUse", groups),
                                     ("copilot", "preToolUse", [{"type": "command", "timeoutSec": 15}])):
            self.write(f"client-adapters/{host}/{name}/hooks.json", {"formatVersion": 1, "features": {"edit-advice": {event: entries}}})
            self.write(f"client-adapters/{host}/{name}/run.mjs", "process.exit(0)\n")
        self.write(f"client-adapters/claude-code/{name}/commands/check.md", "---\ndescription: 検査する\nargument-hint: <対象>\n---\n\n$ARGUMENTS\n")
        return core

    def place_output(self, host, name="sample"):
        """配布物。中身は正本の写しで、manifest とフックの登録だけが配布先ごとに違う（構造規約の 7 節）。"""
        core, output = self.repo / f"sources/{name}/core", self.repo / f"distributions/{host}/{name}"
        for item in ("skills", "agents", "references", "scripts", "README.md", "LICENSE"):
            if (core / item).is_dir():
                shutil.copytree(core / item, output / item, dirs_exist_ok=True)
            elif (core / item).is_file():
                output.mkdir(parents=True, exist_ok=True)
                shutil.copy(core / item, output / item)
        manifest = json.loads((core / "plugin.json").read_text(encoding="utf-8"))
        root, folder = {"claude-code": ("${CLAUDE_PLUGIN_ROOT}", "hooks"), "codex": ("${PLUGIN_ROOT}", "com.openai/hooks"),
                        "copilot": ("$COPILOT_PLUGIN_ROOT", "com.github.copilot/hooks"), "portable": (None, None)}[host]
        base = f"distributions/{host}/{name}"
        if host == "claude-code":
            manifest.pop("$schema")
            self.write(f"{base}/.claude-plugin/plugin.json", manifest)
            shutil.copytree(self.repo / f"client-adapters/claude-code/{name}/commands", output / "commands", dirs_exist_ok=True)
        else:
            self.write(f"{base}/plugin.json", manifest)
        if root:
            bash = BASH_LINE.format(root, folder)
            if host == "copilot":
                hooks = {"preToolUse": [{"type": "command", "timeoutSec": 15, "bash": bash,
                                         "powershell": POWERSHELL_LINE.format("$env:COPILOT_PLUGIN_ROOT", folder)}]}
            else:
                handler = {"type": "command", "timeout": 15, "command": bash, "onFailure": "continue"}
                handler |= {"shell": "bash"} if host == "claude-code" else {"commandWindows": POWERSHELL_LINE.format(root, folder)}
                hooks = {"PreToolUse": [{"matcher": "Edit", "hooks": [handler]}]}
            self.write(f"{base}/{folder}/hooks.json", {"version": 1, "hooks": hooks} if host == "copilot" else {"hooks": hooks})
            self.write(f"{base}/{folder}/run.mjs", "process.exit(0)\n")
        return base

    def legacy_plugin(self, name="old", version="1.0.0", folder="plugins", **fields):
        """旧構成のプラグイン。スクリプトは references/scripts/ に置く。"""
        base = f"{folder}/{name}"
        for host in ("claude", "codex"):
            self.write(f"{base}/.{host}-plugin/plugin.json", {"name": name, "version": version, "description": "旧構成の検体", "license": "MIT", **fields})
        self.write(f"{base}/LICENSE", MIT)
        self.write(f"{base}/README.md", f"# {name}\n\n## ライセンス\n\n[MIT License](LICENSE)\n")
        self.write(f"{base}/skills/demo/SKILL.md", skill())
        self.write(f"{base}/references/scripts/run/task.sh", "exit 0\n")
        self.write(f"{base}/references/scripts/CLAUDE.md", "## 目的\n\n検体\n\n## ファイル一覧\n\n| ファイル | 用途 |\n|---|---|\n"
                   "| run/task.sh | 検体の処理 |\n\n## 利用ルール\n\nなし\n")
        return base

    def git(self, *args):
        process = subprocess.run(["git", "-c", "core.hooksPath=disabled", "-c", "core.autocrlf=false", "-c", "user.name=Fixture",
                                  "-c", "user.email=fixture@example.invalid", *args], cwd=self.repo, env=self.env,
                                 capture_output=True, encoding="utf-8", timeout=30, check=True)
        return process.stdout.strip()

    # --- 実行 ---

    def run_checker(self, target="", scope="", *extra, script=CHECKER):
        """scope が None なら --scope-root を付けない。"""
        output = Path(tempfile.mkdtemp(dir=self.tmp)) / "result.json"
        options = [] if scope is None else ["--scope-root", str(self.repo / scope)]
        process = subprocess.run([sys.executable, "-I", "-B", str(script), "--target", str(self.repo / target), "--output", str(output), *options, *extra],
                                 cwd=self.tmp, env=self.env, capture_output=True, encoding="utf-8", timeout=180)
        return process, json.loads(output.read_text(encoding="utf-8")) if output.exists() else None

    def scan(self, target="", scope="", *extra):
        process, result = self.run_checker(target, scope, *extra)
        self.assertEqual(process.returncode, 0, process.stderr + process.stdout)
        self.assertFalse([check for check in result["checks"] if check["status"] == "error"], process.stderr)
        return result

    def places(self, result, item):
        """その指摘が出た場所。リポジトリのルートからの相対。"""
        return sorted(Path(issue["file"]).resolve().relative_to(self.repo).as_posix() for issue in result["issues"] if issue["item"] == item)


class LayoutTest(Fixture):
    """実行ファイルの置き場（ADR-101、設計書 10.2 節の run_checks.py の行）。"""

    def test_new_layout_uses_scripts_and_not_references_scripts(self):
        core = self.new_plugin()
        self.assertEqual(self.scan(core)["issues"], [])
        self.write(f"{core}/references/scripts/run/task.sh", "exit 0\n")
        self.write(f"{core}/skills/demo/references/scripts/run/task.py", "import json\n")
        result = self.scan(core)
        self.assertEqual(self.places(result, MISPLACED_NEW), [f"{core}/references/scripts", f"{core}/skills/demo/references/scripts"])
        # 置き場の誤りだけを報告する。移せば消える索引の不足などを重ねない。
        self.assertEqual(flat(result), [("High", MISPLACED_NEW)] * 2)

    def test_legacy_layout_uses_references_scripts_and_not_scripts(self):
        base = self.legacy_plugin()
        self.assertEqual(self.scan(base)["issues"], [])
        self.write(f"{base}/scripts/task.sh", "exit 0\n")
        self.write(f"{base}/skills/demo/scripts/task.py", "import outside_library\n")
        result = self.scan(base)
        self.assertEqual(self.places(result, MISPLACED_OLD), [f"{base}/scripts", f"{base}/skills/demo/scripts"])
        # 旧構成の Python は、これまでどおり references/ の下だけを見る（結果を変えない）。
        self.assertEqual(len(result["issues"]), 2, result["issues"])

    def test_draft_without_a_manifest_is_known_by_its_place(self):
        self.write("plugins/draft/skills/demo/SKILL.md", skill())
        self.write("plugins/draft/skills/demo/scripts/a.sh", "exit 0\n")
        for target in ("", "plugins/draft/skills/demo"):
            self.assertEqual(self.places(self.scan(target), MISPLACED_OLD), ["plugins/draft/skills/demo/scripts"])

    def test_repository_root_applies_the_rule_of_each_plugin(self):
        core, base = self.new_plugin(), self.legacy_plugin()
        for host in HOSTS:
            self.place_output(host)
        self.assertEqual(self.scan()["issues"], [])
        self.write(f"{core}/skills/demo/references/scripts/a.sh", "exit 0\n")
        self.write(f"{base}/skills/demo/scripts/a.sh", "exit 0\n")
        result = self.scan()
        self.assertEqual(self.places(result, MISPLACED_NEW), [f"{core}/skills/demo/references/scripts"])
        self.assertEqual(self.places(result, MISPLACED_OLD), [f"{base}/skills/demo/scripts"])
        self.assertEqual(len(result["issues"]), 2, result["issues"])

    def test_layout_is_known_from_a_part_of_the_plugin(self):
        core, base = self.new_plugin(), self.legacy_plugin()
        self.write(f"{base}/skills/demo/scripts/a.sh", "exit 0\n")
        # 検査範囲を対象だけに絞っても、置き場の名前から見分ける。
        for scope in ("", None):
            self.assertEqual(self.scan(f"{core}/skills/demo", scope)["issues"], [])
            self.assertEqual(self.places(self.scan(f"{base}/skills/demo", scope), MISPLACED_OLD), [f"{base}/skills/demo/scripts"])

    def test_skill_outside_a_plugin_follows_neither_rule(self):
        self.write("tools/demo/SKILL.md", skill())
        self.write("tools/demo/scripts/a.sh", "exit 0\n")
        self.write("tools/demo/requirements.txt", "example==1.0\n")
        self.assertEqual(self.scan("tools/demo")["issues"], [])

    def test_folder_named_sources_is_not_enough(self):
        # sources/<名前>/core という綴りでも、targets.json も plugin.json も無ければ、新構成とみなさない。
        base = self.legacy_plugin(folder="sources/team/core/packages")
        self.write(f"{base}/scripts/a.sh", "exit 0\n")
        result = self.scan()
        self.assertEqual(self.places(result, MISPLACED_OLD), [f"{base}/scripts"])
        self.assertEqual([package["layout"] for package in result["packages"]], ["legacy"])

    def test_nearest_place_decides_the_layout(self):
        # リポジトリの置き場の綴りが、配布物に似ていても、中の正本を正本として見る。
        outer = "distributions/codex/work"
        core = self.new_plugin()
        shutil.move(self.repo / "sources", self.repo / outer / "sources")
        shutil.move(self.repo / "client-adapters", self.repo / outer / "client-adapters")
        result = self.scan(f"{outer}/{core}", outer)
        self.assertEqual((result["issues"], result["counts"]["commands"]), ([], 1))
        self.assertEqual({package["path"]: package["layout"] for package in result["packages"]}[core], "source")

    def test_references_hold_no_executables(self):
        core = self.new_plugin()
        self.write(f"{core}/references/research/entry.mjs", "export const a = 1\n")
        self.write(f"{core}/references/research/CLAUDE.md", "| [entry.mjs](entry.mjs) | 検体 |\n")
        self.write(f"{core}/references/CLAUDE.md", "# 索引\n")
        self.write(f"{core}/skills/demo/references/templates/run.sh", "exit 0\n")
        result = self.scan(core)
        self.assertEqual(self.places(result, "references に実行ファイル"), [f"{core}/references/research/entry.mjs"])
        self.assertEqual(len(result["issues"]), 1, result["issues"])

    def test_long_script_in_a_document_points_to_the_right_place(self):
        core, base = self.new_plugin(), self.legacy_plugin()
        fence = "実行する\n\n```bash\n" + "echo data\n" * 6 + "```\n"
        self.write(f"{core}/skills/demo/references/procedures.md", fence)
        self.write(f"client-adapters/codex/sample/host.md", fence)
        self.write(f"{base}/skills/demo/references/procedures.md", fence)
        details = {Path(issue["file"]).resolve().relative_to(self.repo).as_posix(): issue["detail"] for issue in self.scan()["issues"]}
        self.assertEqual(len(details), 3, details)
        self.assertIn("処理は references/scripts/ に", details[f"{base}/skills/demo/references/procedures.md"])
        for path in (f"{core}/skills/demo/references/procedures.md", "client-adapters/codex/sample/host.md"):
            self.assertIn("処理は scripts/ に", details[path])

    def test_index_of_shared_references(self):
        # claude-md-policy.md の 2 節。旧構成は、直下のフォルダの索引と、その 3 つの見出しまで求める。
        core, base = self.new_plugin(), self.legacy_plugin()
        missing = "共通資料の索引が未確認"
        for path in (core, base):
            self.write(f"{path}/references/policies/rule.md", "# 決まり\n")
            self.write(f"{path}/references/policies/README.md", "# 人向け\n")
        self.assertEqual(self.places(self.scan(core), missing), [f"{core}/references/CLAUDE.md", f"{core}/references/policies/CLAUDE.md"])
        self.assertEqual(self.places(self.scan(base), missing), [f"{base}/references/policies/CLAUDE.md"])
        for path in (core, base):
            self.write(f"{path}/references/CLAUDE.md", "# 索引\n")
            self.write(f"{path}/references/policies/CLAUDE.md", "# policies/\n\n決まりの正本。\n\n| ファイル | 内容 |\n|---|---|\n| [rule.md](rule.md) | 決まり |\n")
        self.assertEqual(self.scan(core)["issues"], [])
        self.assertEqual([issue["item"] for issue in self.scan(base)["issues"]], ["共通資料の索引に必須の説明がない"] * 3)
        self.write(f"{core}/references/policies/other.md", "# ほか\n")
        self.write(f"{core}/references/policies/CLAUDE.md", "| [rule.md](rule.md) | |\n")
        self.assertEqual(sorted(flat(self.scan(core))), [("High", "共通資料の索引に用途がない"), ("High", "共通資料の索引に相対パスがない")])

    def test_readme_needs_no_line_in_the_index(self):
        # claude-md-policy.md の 2.1 節。旧構成は、雛形として置いた README だけを一覧に求める。
        for path, expected in ((self.new_plugin(), []), (self.legacy_plugin(), [("High", "共通資料の索引に相対パスがない")])):
            with self.subTest(path=path):
                self.write(f"{path}/references/CLAUDE.md", "# 索引\n")
                self.write(f"{path}/references/templates/CLAUDE.md", "## 目的\n\n雛形\n\n## ファイル一覧\n\n| ファイル | 用途 |\n|---|---|\n"
                           "| [skill/skill.md](skill/skill.md) | スキルの雛形 |\n\n## 利用ルール\n\n写して使う\n")
                self.write(f"{path}/references/templates/skill/skill.md", "# 雛形\n")
                self.write(f"{path}/references/templates/skill/README.md", "# 雛形\n")
                self.assertEqual(flat(self.scan(path)), expected)

    def test_host_notes_of_an_output_need_no_index(self):
        # references/host.md は、配布物にだけ生成される（構造規約の 3 節）。
        self.new_plugin()
        output = self.place_output("portable")
        self.write(f"{output}/references/host.md", "# ホスト別の補足\n")
        self.assertEqual(self.scan(output)["issues"], [])


class PythonTest(Fixture):
    """Python の検出と、共通のセットアップの置き場（ADR-024・101）。"""

    def test_external_import_is_found_under_scripts(self):
        core = self.new_plugin()
        expected = [f"{core}/scripts/setup/{name}" for name in ("requirements.txt", "setup_venv.sh", "teardown_venv.sh")]
        for path in (f"{core}/scripts/read/main.py", f"{core}/skills/demo/scripts/read/main.py"):
            with self.subTest(path=path):
                self.write(path, "import json, helper\n")
                self.write(str(Path(path).with_name("helper.py").as_posix()), "import os\n")
                self.assertEqual(self.scan(core)["issues"], [], "標準ライブラリと同梱の部品だけなら、環境は要らない")
                self.write(path, "from outside_library import reader\n")
                self.assertEqual(self.places(self.scan(core), SETUP_MISSING), expected)
                self.write(path, "import json\n")
        self.write(f"{core}/scripts/read/main.py", "import outside_library\n")
        for path in expected:
            self.write(path, "outside-library==1.0\n" if path.endswith(".txt") else "exit 0\n")
        self.assertEqual(self.scan(core)["issues"], [])

    def test_setup_in_the_place_of_the_other_layout_does_not_count(self):
        core = self.new_plugin()
        self.write(f"{core}/scripts/read/main.py", "import outside_library\n")
        for name in ("requirements.txt", "setup_venv.sh", "teardown_venv.sh"):
            self.write(f"{core}/references/scripts/setup/{name}", "x\n")
        self.assertEqual(len(self.places(self.scan(core), SETUP_MISSING)), 3)

    def test_shared_scripts_need_only_the_list_of_dependencies(self):
        # sources/_shared/venv/ を使うプラグイン（scripts-policy.md の 5.1 節）。
        core = self.new_plugin()
        self.write(f"{core}/scripts/read/main.py", "import outside_library\n")
        targets = f"{core.rsplit('/', 1)[0]}/targets.json"
        before = json.loads((self.repo / targets).read_text(encoding="utf-8"))
        for shared, missing in ((["work"], 3), ("venv", 3), (["work", "venv"], 1)):
            with self.subTest(shared=shared):
                self.write(targets, {**before, "shared": shared})
                self.assertEqual(len(self.places(self.scan(core), SETUP_MISSING)), missing)
        self.write(f"{core}/scripts/setup/requirements.txt", "outside-library==1.0\n")
        self.assertEqual(self.places(self.scan(core), SETUP_MISSING), [])
        output = self.place_output("codex")
        self.assertEqual(len(self.places(self.scan(output), SETUP_MISSING)), 2)
        for name in ("setup_venv.sh", "teardown_venv.sh"):
            self.write(f"{output}/scripts/_shared/venv/{name}", "exit 0\n")
        self.assertEqual(self.places(self.scan(output), SETUP_MISSING), [])

    def test_output_alone_is_checked_with_the_new_place(self):
        core = self.new_plugin()
        self.write(f"{core}/scripts/read/main.py", "import outside_library\n")
        output = self.place_output("codex")
        self.assertEqual(len(self.places(self.scan(output), SETUP_MISSING)), 3)


class Parts(Fixture):
    """コマンド・役割定義・フック・manifest の置き場（設計書 5.5 節、構造規約の 3 節と 5 節）。"""

    def test_parts_are_found_in_the_source_and_the_adapters(self):
        counts = self.scan(self.new_plugin())["counts"]
        self.assertEqual({key: counts.get(key) for key in ("skills", "commands", "markdown_agents", "claude_hooks", "codex_hooks", "copilot_hooks")},
                         {"skills": 1, "commands": 1, "markdown_agents": 1, "claude_hooks": 1, "codex_hooks": 1, "copilot_hooks": 1})

    def test_commands_are_read_from_the_claude_code_adapter(self):
        core = self.new_plugin()
        command = "client-adapters/claude-code/sample/commands/check.md"
        self.write(command, "---\ndescription: 検査する\n---\n\n$ARGUMENTS\n")
        item = "argument-hint 欠落（ADR-023）"
        for target in (core, "sources/sample", "client-adapters/claude-code/sample", ""):
            self.assertEqual(self.places(self.scan(target), item), [command], target)

    def test_adapters_outside_the_scope_are_reported_as_not_checked(self):
        core = self.new_plugin()
        self.write("client-adapters/claude-code/sample/commands/check.md", "---\n---\n")
        result = self.scan(core, None)
        self.assertEqual((result["issues"], result["counts"]["commands"]), ([], 0))
        self.assertIn("client-adapters/*/sample", [item["what"] for item in result["not_checked"]])
        self.assertNotIn("client-adapters/*/sample", [item["what"] for item in self.scan(core)["not_checked"]])

    def test_roles_are_read_from_the_source(self):
        core = self.new_plugin()
        self.write(f"{core}/agents/inspector.md", "---\nname: inspector\n---\n")
        self.assertEqual(self.places(self.scan(core), "description 不在または不正"), [f"{core}/agents/inspector.md"])

    def test_manifest_of_the_source(self):
        core = self.new_plugin(description="説" * 81)
        self.edit("client-adapters/codex/sample/adapter.json", lambda data: data["display"].update(description="説" * 81))
        self.edit("client-adapters/claude-code/sample/adapter.json", lambda data: data["display"].update(description="説" * 80))
        self.assertEqual(self.places(self.scan(core), "プラグイン description 80 文字超過"),
                         ["client-adapters/codex/sample/adapter.json", f"{core}/plugin.json"])

    def test_license_of_the_source_and_of_an_output_alone(self):
        core = self.new_plugin()
        for target in (core, self.place_output("portable"), self.place_output("claude-code")):
            manifest = f"{target}/.claude-plugin/plugin.json" if "claude-code" in target else f"{target}/plugin.json"
            with self.subTest(target=target):
                self.assertEqual(self.scan(target)["issues"], [])
                self.edit(manifest, lambda data: data.update(license="ISC"))
                self.write(f"{target}/LICENSE", MIT.replace("without restriction", "with restriction"))
                self.write(f"{target}/README.md", "# 検体\n")
                result = self.scan(target)
                self.assertEqual(sorted(flat(result)), sorted([
                    ("Critical", 'ADR-029: plugin.json.license != "MIT"'), ("Critical", "ADR-029: LICENSE 本文が MIT 標準文と不一致")]))
                self.write(f"{target}/LICENSE", MIT)
                self.assertIn(("High", "ADR-029: README に「ライセンス」セクションまたは LICENSE リンクが不在"), flat(self.scan(target)))

    def test_launcher_lines_are_left_to_the_generator(self):
        core = self.new_plugin()
        for host in ("claude-code", "codex", "copilot"):
            output = self.place_output(host)
            with self.subTest(host=host):
                result = self.scan(output)
                self.assertEqual(result["issues"], [])
                self.assertEqual(result["counts"][host.removesuffix("-code") + "_hooks"], 1)
        # 設定ファイルだけを渡しても、旧構成の起動の形を求めない。
        self.assertEqual(self.scan("distributions/claude-code/sample/hooks/hooks.json", None)["issues"], [])
        self.assertEqual(self.scan(core)["issues"], [])

    def test_legacy_hooks_keep_the_legacy_line(self):
        base = self.legacy_plugin(hooks="./adapters/claude-code.json")
        line = BASH_LINE.format("${CLAUDE_PLUGIN_ROOT}", "hooks")
        self.write(f"{base}/adapters/claude-code.json", {"hooks": {"Stop": [{"hooks": [{"type": "command", "shell": "bash", "timeout": 5, "command": line}]}]}})
        self.assertIn(("High", "hook の起動コマンドまたはホスト変数が不正"), flat(self.scan(base)))


class TextTest(Fixture):
    """本文とスクリプトの規則。"""

    def test_only_the_fixed_interpreter_may_be_absolute(self):
        self.new_plugin()
        output = self.place_output("codex")
        path = f"{output}/com.openai/hooks/hooks.json"
        text = (self.repo / path).read_text(encoding="utf-8")
        self.assertIn(json.dumps(POWERSHELL)[1:-1], text)
        self.write(path, text.replace(json.dumps(POWERSHELL)[1:-1], json.dumps(r"D:\tools\powershell.exe")[1:-1]))
        self.assertEqual(self.places(self.scan(output), "パスポータビリティ違反: Windows ドライブレター"), [path])

    def test_absolute_paths_in_node_modules_and_json(self):
        core = self.new_plugin()
        self.write(f"{core}/scripts/native/pattern.json", {"version": r"^\d+\.\d+\.\d+$", "name": r"^(?!.*\.\.)[a-z]+$"})
        self.write(f"{core}/scripts/native/pattern.mjs", "export const wrong = /[<>:\"|?*\\\\\\x00-\\x1f]|[. ]$/\nexport const url = 'https://example.com/a'\n")
        self.assertEqual(self.scan(core)["issues"], [], "正規表現と URL は、パスではない")
        self.write(f"{core}/scripts/native/share.json", {"folder": r"\\server\share"})
        self.write(f"{core}/scripts/native/home.mjs", "export const folder = 'C:\\\\Users\\\\someone\\\\data'\nexport const other = '/home/someone'\n")
        result = self.scan(core)
        self.assertEqual(sorted((Path(issue["file"]).name, issue["line"]) for issue in result["issues"]), [("home.mjs", 1), ("home.mjs", 2), ("share.json", 2)])

    def test_json_outside_plugins_is_read_with_its_escapes(self):
        # tooling/schemas/ は、正本の Schema の写し。旧構成のプラグインの中は、これまでの見方を変えない。
        item = "パスポータビリティ違反: UNC パス"
        kept = [f"{folder}/adapters/pattern.json" for folder in (self.legacy_plugin(folder="elsewhere"), "plugins/draft", self.legacy_plugin())]
        for path in ("tooling/schemas/pattern.json", *kept):
            self.write(path, {"version": r"^\d+\.\d+\.\d+$"})
        self.assertEqual(self.places(self.scan(), item), kept)
        self.write("tooling/schemas/share.json", {"folder": r"\\server\share"})
        self.assertEqual(self.places(self.scan(), item), [*kept, "tooling/schemas/share.json"])

    def test_skill_description_limit_depends_on_the_layout(self):
        # 新構成の上限は 1024 文字で、validate が見る（構造規約の 4.1 節）。300 文字は目安（description-guide.md の 3 節）。
        core, base = self.new_plugin(), self.legacy_plugin()
        for path in (core, base):
            self.write(f"{path}/skills/demo/SKILL.md", skill(description="長" * 301))
        self.assertEqual(sorted((issue["severity"], issue["item"], Path(issue["file"]).resolve().relative_to(self.repo).parts[0]) for issue in self.scan()["issues"]),
                         [("High", "スキル description 300 文字超過", "plugins"), ("Medium", "スキル description の目安（300 文字）超過", "sources")])
        note = "> **description 文字数の例外**: 検出の範囲を保つため"
        for path in (core, base):
            self.write(f"{path}/skills/demo/SKILL.md", skill(description="長" * 1024, extra=note))
        self.assertEqual([issue["item"] for issue in self.scan()["issues"]], ["スキル description 700 文字超過"])

    def test_host_terms_are_not_allowed_in_shared_instructions(self):
        core, base = self.new_plugin(), self.legacy_plugin()
        terms = ("AskUserQuestion で尋ねる", "Skill(skill: x) を呼ぶ", ".claude/settings.json を読む", ".codex/agents/ に置く", "CLAUDE_PLUGIN_ROOT から解決", "PLUGIN_DATA に置く")
        for path in (core, base):
            self.write(f"{path}/skills/demo/SKILL.md", skill(extra="\n".join(terms)))
        self.write(f"{core}/references/notation.md", "\n".join(terms))
        self.write(f"{core}/references/CLAUDE.md", "# 索引\n")
        item = "共通の本文にホスト固有の語（ADR-102）"
        self.assertEqual(self.places(self.scan(), item), [f"{core}/skills/demo/SKILL.md"] * len(terms))
        self.write(f"{core}/skills/demo/SKILL.md", skill(extra="[補足](../../references/host.md) に従って尋ねる。Skill を作る。"))
        self.assertEqual(self.places(self.scan(), item), [])

    def test_section_mark_in_node_modules(self):
        core = self.new_plugin()
        self.write(f"{core}/scripts/a.mjs", f"// {chr(0xA7)} 1\n")
        self.assertEqual(flat(self.scan(core)), [("Medium", "U+00A7 記号の使用")])

    def test_required_headings_and_lines(self):
        core = self.new_plugin()
        text = skill(extra="行\n" * 200).replace("## 責務\n", "## 目的\n")
        self.write(f"{core}/skills/demo/SKILL.md", text)
        result = self.scan(core)
        self.assertEqual(sorted(flat(result)), [("High", "SKILL.md 200 行超過"), ("High", "必須セクション欠落")])
        self.assertIn("欠落: 責務", [issue["detail"] for issue in result["issues"]])


class CopiesTest(Fixture):
    """配布物は正本の写し。人が見るのは正本の側とする（設計書 1.2 節）。"""

    def test_same_finding_is_not_repeated_for_every_output(self):
        core = self.new_plugin()
        self.write(f"{core}/skills/demo/references/a.md", "D:/work/x を開く\n")
        for host in HOSTS:
            self.place_output(host)
        item = "パスポータビリティ違反: Windows ドライブレター"
        result = self.scan()
        self.assertEqual(self.places(result, item), [f"{core}/skills/demo/references/a.md"])
        self.assertEqual((result["counts"]["skills"], result["counts"]["commands"], result["counts"]["claude_hooks"]), (1, 1, 1))
        self.assertIn("distributions/*/sample", [entry["what"] for entry in result["not_checked"]])
        # 配布物だけを渡したとき、正本の無い配布物のときは、配布物の中身を見る。
        output = "distributions/codex/sample"
        self.assertEqual(self.places(self.scan(output), item), [f"{output}/skills/demo/references/a.md"])
        shutil.rmtree(self.repo / "sources")
        result = self.scan()
        self.assertEqual(self.places(result, item), sorted(f"distributions/{host}/sample/skills/demo/references/a.md" for host in HOSTS))
        self.assertEqual(len(result["issues"]), len(HOSTS), result["issues"])

    def test_secret_is_looked_for_in_outputs_too(self):
        self.new_plugin()
        output = self.place_output("portable")
        secret = "gh" + "p_" + "a" * 36
        self.write(f"{output}/skills/demo/references/note.txt", secret)
        result = self.scan()
        self.assertEqual(self.places(result, "シークレット疑い: 内容パターン"), [f"{output}/skills/demo/references/note.txt"])
        self.assertNotIn(secret, json.dumps(result))


class RepositoryTest(Fixture):
    """版・依存・カタログと、見ていないことの記録。"""

    def catalog(self, *plugins, **fields):
        self.write(".claude-plugin/marketplace.json", {"name": "demo", "plugins": list(plugins), **fields})
        settings = {"extraKnownMarketplaces": {"demo": {"source": {"source": "github", "repo": "org/demo"}, "autoUpdate": True}}}
        self.write("README.md", "```json\n" + json.dumps(settings) + "\n```\n")

    def test_every_commit_rule_is_for_the_legacy_layout_only(self):
        # 「全てのコミットで上げる」は旧構成だけ。新構成は、配布物の差から validate が判定する（ADR-106）。
        core, base = self.new_plugin(), self.legacy_plugin()
        output = self.place_output("claude-code")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        start = self.git("rev-parse", "HEAD")
        for path in (core, base, output):
            self.write(f"{path}/README.md", "# 変更\n\n## ライセンス\n\n[MIT License](LICENSE)\n")
        self.git("commit", "-qam", "change")
        result = self.scan("", "", "--base", start)
        self.assertEqual([issue["item"] for issue in result["issues"]], ["バージョン更新漏れ: old"] * 2)
        self.assertEqual(result["version_check"]["status"], "completed")
        for target in (core, output):
            alone = self.scan(target, "", "--base", start)
            self.assertEqual((alone["issues"], alone["version_check"]["status"]), ([], "skipped"))
            self.assertIn("validate", alone["version_check"]["reason"])

    def test_commands_in_the_settings_of_the_repository_do_not_run(self):
        # 変換の命令（filter）は、作業中の内容を比べるときに Git が起こす。受け取ったリポジトリの設定は信頼できない。
        base = self.legacy_plugin()
        self.write(".gitattributes", "*.md filter=demo\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        marker = self.tmp / "ran.txt"
        self.git("config", "filter.demo.clean", f"echo ran > '{marker.as_posix()}'; cat")
        self.git("config", "filter.demo.required", "true")
        # 大きさが索引の記録と違うと、Git は中身を読まずに「変更あり」とし、命令を起こさない。大きさは変えず、時刻を変える。
        readme = self.repo / base / "README.md"
        before = readme.stat()
        self.write(f"{base}/README.md", readme.read_text(encoding="utf-8").replace("# old\n", "# new\n"))
        os.utime(readme, (before.st_atime + 10, before.st_mtime + 10))
        self.assertEqual(readme.stat().st_size, before.st_size)
        self.git("status", "--porcelain")
        self.assertTrue(marker.exists(), "罠が効いていない")
        marker.unlink()
        result = self.scan("", "", "--base", "main")
        self.assertEqual(result["version_check"]["status"], "completed")
        self.assertFalse(marker.exists(), "設定にある命令が動いた")

    def checker(self):
        spec = importlib.util.spec_from_file_location("run_checks", CHECKER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_base_that_cannot_be_found_is_reported(self):
        self.legacy_plugin()
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        # 引数に見える名前は、git の引数として読ませない。
        for base in ("none", "--help", "--all"):
            with self.subTest(base=base):
                result = self.scan("", "", f"--base={base}")
                self.assertEqual([issue["severity"] for issue in result["issues"] if issue["item"] == "版検査の比較元が無効"], ["High"])

    def test_only_the_trust_is_taken_from_the_given_settings(self):
        # 隔離したアカウントで命令を動かすホストは、所有者の違うリポジトリへの信頼を、環境変数で渡す。
        module = self.checker()
        self.git("init", "-q", "-b", "main")
        taken = module._git_environment
        settings = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "core.fsmonitor", "GIT_CONFIG_VALUE_0": "x",
                    "GIT_CONFIG_KEY_1": "Safe.Directory", "GIT_CONFIG_VALUE_1": self.repo.as_posix()}
        # 所有者の違いは、git の試験用の変数で起こす。端末と利用者の設定は、全てのリポジトリを信頼していることがあるので、読ませない。
        other_owner = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        with mock.patch.object(module, "_git_environment", lambda: {**taken(), **other_owner}):
            for given, trusted in (({}, False), (settings, True), ({**settings, "GIT_CONFIG_COUNT": "1"}, False)):
                with self.subTest(given=given), mock.patch.dict(os.environ, {**self.env, **given}, clear=True):
                    self.assertEqual(module._git_run(self.repo, "rev-parse", "--show-toplevel") is not None, trusted)
                    self.assertNotIn(b"fsmonitor=x", module._git_run(self.repo, "config", "--list"))

    def test_programs_inside_the_repository_are_not_used_as_git(self):
        module = self.checker()
        name = "git.exe" if os.name == "nt" else "git"
        (self.repo / ".git").mkdir()
        inner = self.repo / "docs"
        outer = self.tmp / "outside"
        for folder in (self.repo, self.repo / "bin", inner, outer):
            folder.mkdir(exist_ok=True)
            # 動かさない検体。NUL を含めて、シェルの命令として読まれないようにする。
            (folder / name).write_bytes(b"\0\0")
            (folder / name).chmod(0o755)
        for items, expected in (((".", "", "bin", self.repo, self.repo / "bin", inner, outer), outer / name), ((".", self.repo / "bin"), None)):
            with mock.patch.dict(os.environ, PATH=os.pathsep.join(map(str, items))):
                self.assertEqual(module._git_program(inner), str(expected) if expected else None)

    def test_dependency_on_a_switched_plugin(self):
        self.new_plugin("tool", version="0.1.0")
        self.place_output("claude-code", "tool")
        self.new_plugin("sample")
        output = self.place_output("claude-code", "sample")
        self.catalog({"name": "sample", "source": "./distributions/claude-code/sample"}, {"name": "tool", "source": "./distributions/claude-code/tool"})
        for constraint, expected in (("^0.1.0", []), (">=0.2.0", ["M-7-3: 依存先の版が範囲外"]), ("0.x", ["M-7-3: 依存先の版は要手動確認"])):
            self.edit(f"{output}/.claude-plugin/plugin.json", lambda data: data.update(dependencies=[{"name": "tool", "version": constraint}]))
            self.assertEqual([issue["item"] for issue in self.scan()["issues"]], expected, constraint)

    def test_readme_for_another_marketplace_is_read_from_the_claude_code_output(self):
        self.new_plugin()
        output = self.place_output("claude-code")
        self.catalog({"name": "sample", "source": "./distributions/claude-code/sample"}, allowCrossMarketplaceDependenciesOn=["extra"])
        self.edit(f"{output}/.claude-plugin/plugin.json", lambda data: data.update(dependencies=[{"name": "tool", "marketplace": "extra"}]))
        item = "ADR-028: クロスマーケットプレイス依存時の README D-1/D-2/D-3 不揃い"
        self.assertEqual(self.places(self.scan(), item), [f"{output}/README.md"])

    def test_catalog_of_every_host_must_be_an_object(self):
        for path in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json", ".github/plugin/marketplace.json"):
            self.write(path, "[]")
        self.assertEqual(self.places(self.scan(), "マニフェストの形式不正"),
                         [".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json", ".github/plugin/marketplace.json"])

    def test_result_lists_the_layouts_and_what_was_not_checked(self):
        self.new_plugin()
        self.legacy_plugin()
        self.write("sources/_shared/launch/launch.sh", "exit 0\n")
        for host in HOSTS:
            self.place_output(host)
        result = self.scan()
        self.assertEqual(result["issues"], [])
        self.assertEqual({package["path"]: package["layout"] for package in result["packages"]}, {
            "plugins/old": "legacy", "sources/sample/core": "source", "sources/_shared/launch": "shared",
            **{f"client-adapters/{host}/sample": "adapter" for host in HOSTS}, **{f"distributions/{host}/sample": "output" for host in HOSTS}})
        self.assertEqual([entry["what"] for entry in result["not_checked"]], ["distributions/*/sample", "sample"])
        self.assertIn("validate", result["not_checked"][1]["reason"])
        self.assertEqual(self.scan("plugins/old")["not_checked"], [])

    def test_bad_arguments_still_stop(self):
        core = self.new_plugin()
        for target, scope, message in (("sources/none/core", "", "target not found"), (core, "client-adapters", "out of scope")):
            process, result = self.run_checker(target, scope)
            self.assertEqual((process.returncode, result), (2, None))
            self.assertIn(message, process.stderr)


@unittest.skipUnless(PREVIOUS.is_file(), "旧構成の版が無い")
class PreviousVersionTest(Fixture):
    """旧構成に対する結果（指摘の種類・件数・場所・文面）は、旧構成の版と同じにする。"""

    def compare(self, root, target, *extra):
        def run(script):
            output = Path(tempfile.mkdtemp(dir=self.tmp)) / "result.json"
            process = subprocess.run([sys.executable, "-I", "-B", str(script), "--target", str(target), "--scope-root", str(root), "--output", str(output), *extra],
                                     cwd=self.tmp, env=self.env, capture_output=True, encoding="utf-8", timeout=300)
            self.assertEqual(process.returncode, 0, process.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            return collections.Counter(json.dumps(issue, sort_keys=True, ensure_ascii=False) for issue in data["issues"]), data["counts"], data["version_check"].get("status")
        # 旧版は、ホストの変数の指す雛形を先に探す。同じ条件にするため、両方から外す。
        self.env.pop("CLAUDE_PLUGIN_ROOT", None)
        return run(PREVIOUS), run(CHECKER)

    def test_plugins_in_this_repository(self):
        plugins = sorted(path for path in (ROOT / "plugins").iterdir() if path.is_dir())
        self.assertTrue(plugins)
        with ThreadPoolExecutor(4) as pool:
            for plugin, (old, new) in zip(plugins, pool.map(lambda path: self.compare(ROOT, path), plugins)):
                with self.subTest(plugin=plugin.name):
                    self.assertEqual(new, old)

    def test_damaged_legacy_plugin(self):
        base = self.legacy_plugin(description="説" * 81, license="ISC", hooks="./adapters/claude-code.json",
                                  dependencies=["old", "", {"name": "tool", "marketplace": "extra"}])
        fence = "実行する\n\n```bash\n" + "echo data\n" * 7 + "```\n"
        for path, text in {
            "scripts/a.sh": "exit 0\n", "skills/demo/scripts/a.mjs": "export {}\n", "skills/demo/references/run.py": "import json\n",
            "skills/demo/references/scripts/setup/setup_venv.sh": "exit 0\n", "skills/demo/requirements.txt": "x\n",
            "references/scripts/read/main.py": "import outside_library\n", "references/notes/a.md": f"{chr(0xA7)} C:/work と {{foo-bar}}\n\n{fence}",
            "references/notes/a.json": "{", "references/notes/b.json": r'{"a": "^\\d+\\.", "b": "C:\\x"}', "agents/a.md": "---\nname: [\n---\n",
            "agents/a.toml": 'name=""\n', "commands/demo.md": "---\ndescription: " + "令" * 61 + "\n---\n$ARGUMENTS\n",
            "adapters/claude-commands/route.md": "---\ndescription: 入口\n---\n## ルーティング\n",
            "adapters/claude-code.json": json.dumps({"hooks": {"Stap": [{"hooks": [{"type": "command", "command": "pwsh a.ps1"}]}], "Stop": []}}),
            "skills/other/SKILL.md": skill("other", "長" * 301).replace("## 前提\n", "") + "行\n" * 200 + fence,
            "LICENSE": MIT + "追記\n", "README.md": "# old\n", "notes.txt": "gh" + "p_" + "a" * 36,
        }.items():
            self.write(f"{base}/{path}", text)
        self.write(".claude-plugin/marketplace.json", {"name": "demo", "dependencies": [], "plugins": [{"name": "old", "source": "./plugins/old"}]})
        self.write(".agents/plugins/marketplace.json", {"name": "demo", "plugins": [{"name": "old", "dependencies": []}]})
        for target in ("", base, f"{base}/skills", f"{base}/skills/demo", f"{base}/commands", f"{base}/adapters/claude-code.json", f"{base}/skills/other/SKILL.md"):
            with self.subTest(target=target):
                old, new = self.compare(self.repo, self.repo / target)
                self.assertEqual(new, old)
        old, _ = self.compare(self.repo, self.repo)
        self.assertGreaterEqual(len({json.loads(issue)["item"] for issue in old[0]}), 30, "検体が、旧構成の指摘を広く含む")


if __name__ == "__main__":
    unittest.main(verbosity=2)
