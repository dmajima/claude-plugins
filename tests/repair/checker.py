"""Run the distributed extension-review checker on isolated, synthetic inputs."""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOLKIT = ROOT / "plugins" / "extension-toolkit"
CHECKER = TOOLKIT / "skills" / "extension-review" / "references" / "scripts" / "checks" / "run_checks.py"
HEADINGS = ("責務", "責務外", "トリガー条件", "前提", "実行モード判定", "実行フロー", "重要な制約", "参照")


def skill(description="サンプル", headings=HEADINGS, extra=""):
    body = "\n".join(f"## {h}\n本文" for h in headings)
    return f"---\nname: demo\ndescription: {description}\n---\n{body}\n{extra}\n"


def hooks(**fields):
    return {"hooks": {"SessionStart": [{"hooks": [{"type": "command", **fields}]}]}}


class CheckerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="extension review ")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "対象"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(HOME=str(self.tmp), USERPROFILE=str(self.tmp), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

    def write(self, path, data):
        dest = self.repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        dest.write_text(text, encoding="utf-8")
        return dest

    def reference_index(self, path, entries):
        return self.write(path, "## 目的\n検証用資料\n## ファイル一覧\n| ファイル | 用途 |\n|---|---|\n"
                          f"| {entries} | 合成入力の検証 |\n## 利用ルール\n実設定には触れない\n")

    def plugin(self, host="claude", version="1.0.0", **fields):
        self.write("LICENSE", (TOOLKIT / "LICENSE").read_text(encoding="utf-8"))
        self.write("README.md", "## ライセンス\n[MIT](./LICENSE)\n")
        self.write(f".{host}-plugin/plugin.json", {
            "name": "sample", "description": "サンプル", "version": version, "license": "MIT", **fields,
        })

    def scan(self, *args, target=None):
        output = self.tmp / "result.json"
        target = target or self.repo
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(CHECKER), "--target", str(target),
             "--scope-root", str(self.repo), "--output", str(output), *args],
            cwd=self.tmp, env=self.env, capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["issue_count"], sum(c["issue_count"] for c in result["checks"]))
        self.assertTrue(all(c["status"] != "error" for c in result["checks"]))
        return result

    def test_dependency_instructions_match_the_dependency(self):
        self.plugin(dependencies=[{"name": "tool", "marketplace": "extra"}])
        own = "/plugin marketplace add org/own\n/plugin install own@main\n"
        def checks(content):
            self.write("README.md", content)
            return [i for i in self.scan()["issues"] if i["item"].startswith("ADR-028")]
        self.assertTrue(checks(own))
        settings = {"extraKnownMarketplaces": {"extra": {"source": {"source": "github", "repo": "org/extra"}, "autoUpdate": True}}}
        partial = own + "\n```json\n" + json.dumps(settings) + "\n```\n"
        self.assertTrue(checks(partial))
        self.assertFalse(checks(partial + "/plugin marketplace add org/extra\n/plugin install tool@extra\n"))

        install = "/plugin install tool@extra\n"
        self.assertTrue(checks(partial + install + "/plugin marketplace add extra\n"))
        self.assertFalse(checks(partial + install + "/plugin marketplace add https://github.com/org/extra\n"))
        for path in ("./checkout with space", r"C:\sample path\extra"):
            settings["extraKnownMarketplaces"]["extra"]["source"] = {"source": "directory", "path": path}
            prefix = own + "\n```json\n" + json.dumps(settings) + "\n```\n" + install
            for quote in ("'", '"'):
                self.assertFalse(checks(prefix + f"/plugin marketplace add {quote}{path}{quote}\n"))
            self.assertTrue(checks(prefix + f"/plugin marketplace add {path}\n"))
            self.assertTrue(checks(prefix + f'/plugin marketplace add "https://github.com/{path}"\n'))

    def test_dependency_shape_before_marketplace_resolution(self):
        def issues(deps):
            self.plugin(dependencies=deps)
            return [i for i in self.scan()["issues"] if i["item"].startswith("M-2-1: 依存宣言")]
        for deps in (None, "tool", {}, True):
            self.assertEqual(len(issues(deps)), 1)
        invalid = [None, "", " ", 12, [], {"marketplace": "other"}, {"name": " ", "marketplace": "other"},
                   {"name": "sample", "marketplace": None}, {"name": "sample", "marketplace": " "},
                   {"name": "sample", "version": 1}]
        self.assertEqual(len(issues(invalid)), len(invalid))
        self.assertFalse(issues([]))
        self.assertFalse(issues(["tool", {"name": "app", "version": "1.0.0"}]))

    def test_local_dependencies(self):
        catalog = ".claude-plugin/marketplace.json"
        def issues(entries):
            self.write(catalog, {"name": "demo", "plugins": [{"name": name} for name in entries]})
            return [i for i in self.scan()["issues"] if i["item"].startswith("M-2-1: 同一")]
        self.plugin(dependencies=["tool", {"name": "lib"}, {"name": "app", "marketplace": "demo"}])
        self.assertEqual(len(issues(["sample"])), 3)
        self.assertFalse(issues(["sample", "tool", "lib", "app"]))
        self.assertFalse(issues(["other"]))
        self.plugin(dependencies=["sample"])
        self.assertEqual(len(issues(["sample"])), 1)

    def test_dependency_versions(self):
        self.write(".claude-plugin/marketplace.json", {
            "name": "demo", "allowCrossMarketplaceDependenciesOn": ["extra"],
            "plugins": [{"name": "sample"}, {"name": "tool", "source": "./plugins/tool"}],
        })
        self.write("plugins/tool/.claude-plugin/plugin.json", {"name": "tool", "version": "0.1.0"})

        def issues(version, market="demo"):
            self.plugin(dependencies=[{"name": "tool", "marketplace": market, "version": version}])
            return [i["item"] for i in self.scan()["issues"] if i["item"].startswith("M-7-3:")]

        for spec in ("0.1.0", "^0.1.0", "~0.1.0", ">=0.1.0 <0.2.0"):
            self.assertEqual(issues(spec), [])
        for spec in (">=2.0.0", "^0.0.9", "~0.0.9", ">=0.1.0 <0.1.0"):
            self.assertEqual(issues(spec), ["M-7-3: 依存先の版が範囲外"])
        for spec, market in (("0.x", "demo"), ("0.1.0", "extra")):
            self.assertEqual(issues(spec, market), ["M-7-3: 依存先の版は要手動確認"])
        self.write("plugins/tool/.claude-plugin/plugin.json", {"name": "tool"})
        self.assertEqual(issues("0.1.0"), ["M-7-3: 依存先の版は要手動確認"])

    def test_codex_dependency_fields(self):
        manifest = ".codex-plugin/plugin.json"
        catalog = ".agents/plugins/marketplace.json"

        def problems(target=None):
            return [i["detail"].split()[0] for i in self.scan(target=target)["issues"]
                    if i["item"].startswith("M-2-3:")]

        self.plugin("codex", description="dependencies and allowCrossMarketplaceDependenciesOn")
        self.write(catalog, {"name": "demo", "plugins": [{"name": "sample"}]})
        self.write("docs/plugin.json", {"dependencies": ["ordinary"]})
        self.write("other/plugins/marketplace.json", {"dependencies": ["ordinary"]})
        self.write("templates/.codex-plugin/plugin.json", {"dependencies": ["sample"]})
        self.assertEqual(problems(), [])
        for key in ("dependencies", "allowCrossMarketplaceDependenciesOn"):
            self.plugin("codex", **{key: ["extra"]})
            path = self.write(catalog, {"name": "demo", key: [], "plugins": [{"name": "sample", key: []}]})
            self.assertCountEqual(problems(), [f"plugin.{key}", f"marketplace.{key}", f"plugins[0].{key}"])
            self.assertEqual(problems(self.repo / manifest), [f"plugin.{key}"])
            self.assertEqual(problems(path), [f"marketplace.{key}", f"plugins[0].{key}"])

    def test_cross_marketplace_permission_scope(self):
        dep = [{"name": "tool", "marketplace": "extra"}]
        self.plugin(dependencies=dep, allowCrossMarketplaceDependenciesOn=["extra"])
        catalog = ".claude-plugin/marketplace.json"
        self.write(catalog, {"name": "demo", "plugins": []})

        def checks():
            return [i["item"].split(":")[0] for i in self.scan()["issues"] if i["item"].startswith("M-2-")]

        self.assertEqual(checks(), ["M-2-2", "M-2-1"])
        self.plugin(dependencies=dep)
        self.write(catalog, {"name": "demo", "plugins": [], "allowCrossMarketplaceDependenciesOn": ["extra"]})
        self.assertEqual(checks(), [])

    def test_dependency_location_and_manifest_selection(self):
        catalog = ".claude-plugin/marketplace.json"
        for root in (True, False):
            data = {"name": "demo", "plugins": [{"name": "sample"}]}
            target = data if root else data["plugins"][0]
            target["dependencies"] = ["other"]
            self.write(catalog, data)
            issues = [i for i in self.scan()["issues"] if i["item"].startswith("M-2-1: 依存宣言の配置")]
            self.assertEqual(len(issues), 1)
        self.plugin("codex")
        self.write("docs/plugin.json", {})
        self.assertFalse(any("マニフェストが競合" in i["item"] for i in self.scan()["issues"]))
        self.write("plugin.json", {})
        self.assertTrue(any("マニフェストが競合" in i["item"] for i in self.scan()["issues"]))

    def test_catalog_readme_scope(self):
        catalog = self.write(".claude-plugin/marketplace.json", {"name": "demo", "plugins": []})
        source = {"source": "github", "repo": "org/demo"}
        conf = {"extraKnownMarketplaces": {"demo": {"source": source, "autoUpdate": True}}}
        self.write("README.md", "```json\n" + json.dumps(conf) + "\n```\n")
        for target in (self.repo, catalog, catalog.parent):
            self.assertFalse([i for i in self.scan(target=target)["issues"] if i["item"].startswith("M-3-6")])
        self.write("README.md", "missing")
        self.assertTrue([i for i in self.scan(target=catalog)["issues"] if i["item"].startswith("M-3-6")])
        scoped = self.scan("--scope-root", str(catalog.parent), target=catalog)
        self.assertEqual([i["item"] for i in scoped["issues"] if i["item"].startswith("M-3-6")],
                         ["M-3-6: README が検査範囲外"])

    def test_root_market_examples(self):
        self.write(".claude-plugin/marketplace.json", {"name": "demo", "plugins": []})
        def check(source):
            conf = {"extraKnownMarketplaces": {"demo": {"autoUpdate": True, "source": source}}}
            self.write("README.md", "```json\n" + json.dumps(conf) + "\n```\n")
            return [i for i in self.scan()["issues"] if i["item"].startswith("M-3-6")]
        self.assertEqual(check({"source": "github", "repo": "org/repo"}), [])
        self.assertEqual(check({"source": "directory", "path": "./checkout"}), [])
        self.assertTrue(check({"type": "github", "repo": "org/repo"}))
        self.assertTrue(check({"source": ["directory"]}))

    def test_secret_coverage_and_severity(self):
        self.plugin()
        example = "gh" + "p_" + "a" * 36
        self.write("production.env", "sample")
        self.write(".azure/credentials", "sample")
        self.write("tests/input.sample", example)
        self.write("templates/keys.example", example).write_bytes(example.encode("utf-16"))
        self.write("evals/demo.txt", "line 1\n" + example)
        self.write("commands/malformed.md", "---\nname: [\n---\n")
        self.write("commands/hint.md", "---\ndescription: sample\nargument-hint: |\n  one\n  two\n---\n$ARGUMENTS")
        findings = self.scan()["issues"]
        self.assertNotIn(example, json.dumps(findings))
        items = [i["item"] for i in findings if i["severity"] == "Critical"]
        self.assertIn("frontmatter 不正", items)
        self.assertEqual(items.count("シークレット疑い: ファイル名"), 2)
        self.assertEqual(items.count("シークレット疑い: 内容パターン"), 3)
        self.assertIn("argument-hint に改行", [i["item"] for i in findings if i["severity"] == "High"])

    def test_shell_escapes_comments_and_paths(self):
        self.write("hook.sh", r"""PS_PATH_LEAD=$'[[:space:];|&(`{="\'\\/]'  # C:\...\gh.exe / .\gh.exe / C:/Tools/gh.exe
SHELL_SEPS_TR=$' \t\n\r;|&()<>"\'=,:`{}\\133\\135'
lower_blocked="$(printf '%s\\.config\\gh' "$home_resolved" | tr '[:upper:]' '[:lower:]')"
printf '  %s:\n' "$title"
printf 'C:\tools\test'
folder='\\server\share'
folder="${HOME}/.agent"
test -d /home/test
folder="a # D:/Tools" # E:/example
""")
        issues = self.scan()["issues"]
        self.assertEqual([i["line"] for i in issues], [5, 6, 7, 8, 9], issues)
        self.assertTrue(all(i["item"].startswith("パスポータビリティ") for i in issues))

    def test_commands_default_explicit_adapter_and_scope(self):
        self.plugin(commands=["./adapters/claude-commands/", "./cli/demo.md", "./missing.md", "../other.md"])
        self.write("skills/demo/SKILL.md", skill())
        self.write("commands/plain.md", "---\ndescription: 通常\n---\n本文")
        self.write("adapters/claude-commands/route.md", "---\ndescription: 入口\n---\n## ルーティング\n")
        self.write("adapters/claude-commands/safe.md", "---\ndescription: 入口\nargument-hint: 'path'\n---\n$ARGUMENTS")
        self.write("cli/demo.md", "---\ndescription: " + "長" * 61 + "\n---\n$ARGUMENTS")
        self.write("cli/unregistered.md", "無関係")
        result = self.scan()
        self.assertEqual(result["counts"]["commands"], 4)
        items = [i["item"] for i in result["issues"]]
        self.assertEqual(items.count("commands の明示先を検査できません"), 2)
        self.assertEqual(items.count("argument-hint 欠落（ADR-023）"), 2)
        self.assertEqual(items.count("コマンド description 60 文字超過"), 1)
        self.assertEqual(sum(item.startswith("P-1-7") for item in items), 1)
        self.assertEqual(len(items), 6, items)

    def test_toml_and_private_boundary(self):
        valid = 'name="demo"\ndescription="作業"\ndeveloper_instructions="実施"\n'
        self.write("agents/ok.toml", valid)
        self.write("agents/missing.toml", 'name=""\ndescription=12\n')
        self.write("agents/invalid.toml", "[")
        self.write(".codex/config.toml", 'model = "example"')
        self.write(".agent/.local/work/commands/private.md", "無関係")
        self.write(".agent/.local/broken.json", "[")
        self.write(".agent/references/public.json", "[")
        single = self.write("single.toml", 'name="ok"\ndescription=""')
        result = self.scan()
        self.assertEqual(result["counts"]["toml_agents"], 3)
        self.assertEqual(result["counts"]["commands"], 0)
        self.assertEqual({Path(i["file"]).name for i in result["issues"]},
                         {"missing.toml", "invalid.toml", "public.json"})
        self.assertEqual(self.scan(target=single)["issues"][0]["detail"], "description, developer_instructions")

    def test_heading_identity_and_yaml(self):
        self.write("skills/ok/SKILL.md", skill('"説明 #general"', [h + "（補足）" for h in HEADINGS]))
        self.write("skills/quoted/SKILL.md", skill("|\n  説明 #general"))
        self.write("skills/short/SKILL.md", skill("短" * 300))
        self.write("skills/long/SKILL.md", skill("長" * 301))
        reason = "> **description 文字数の例外**: 認証情報の検出範囲を保つため"
        self.write("skills/allowed/SKILL.md", skill("長" * 700, extra=reason))
        self.write("skills/too-long/SKILL.md", skill("長" * 701, extra=reason))
        self.write("skills/bad/SKILL.md", skill("説明 #general が欠落", HEADINGS[1:-1],
                                                  "## 参照先\n```markdown\n## 責務\n## 参照\n```"))
        self.write("commands/invalid.md", "---\ndescription: [\n---\n")
        issues = self.scan()["issues"]
        self.assertEqual({i["item"] for i in issues}, {
            "スキル description 300 文字超過", "スキル description 700 文字超過",
            "必須セクション欠落", "description が YAML コメントで途切れています", "frontmatter 不正",
        })
        self.assertEqual(len(issues), 5, issues)
        self.assertIn("欠落: 責務, 参照", [i["detail"] for i in issues])

    def test_host_hook_boundaries(self):
        self.reference_index("references/scripts/CLAUDE.md", "hooks/demo.sh")
        self.plugin(hooks="./startup/claude.json")
        self.plugin("codex", hooks="./startup/codex.json")
        self.write("references/scripts/hooks/demo.sh", "exit 0")
        claude = 'bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/demo.sh"'
        codex = 'bash "${PLUGIN_ROOT}/references/scripts/hooks/demo.sh"'
        self.write("startup/claude.json", hooks(command=claude, timeout=10, shell="bash"))
        self.write("startup/codex.json", hooks(command=codex, timeout=10))
        valid = self.scan()
        self.assertEqual(valid["issues"], [])
        self.assertEqual((valid["counts"]["claude_hooks"], valid["counts"]["codex_hooks"]), (1, 1))
        self.write("startup/claude.json", hooks(command="pwsh bad.ps1", timeout=30))
        self.write("startup/codex.json", hooks(command=claude, timeout=False))
        errors = self.scan()["issues"]
        self.assertEqual([i["item"] for i in errors].count("hook の起動コマンドまたはホスト変数が不正"), 2)
        self.assertEqual(len(errors), 5, errors)
        self.assertEqual([i["severity"] for i in errors if "timeout" in i["item"]], ["Medium"])

    def test_claude_bash_hook_may_start_with_its_own_bash(self):
        # ADR-035: only a Claude Code hook whose shell is bash may use "$BASH" or "$BASH" -p (no PATH lookup).
        self.reference_index("references/scripts/CLAUDE.md", "hooks/demo.sh")
        self.plugin(hooks="./startup/claude.json")
        self.plugin("codex", hooks="./startup/codex.json")
        self.write("references/scripts/hooks/demo.sh", "exit 0")
        script = '/references/scripts/hooks/demo.sh"'
        claude_root, codex_root = ' "${CLAUDE_PLUGIN_ROOT}' + script, ' "${PLUGIN_ROOT}' + script
        own, privileged = '"$BASH"' + claude_root, '"$BASH" -p' + claude_root
        invalid = "hook の起動コマンドまたはホスト変数が不正"
        self.write("startup/codex.json", hooks(command="bash" + codex_root, timeout=10))
        for command in (own, privileged):
            self.write("startup/claude.json", hooks(command=command, timeout=10, shell="bash"))
            self.assertEqual(self.scan()["issues"], [], command)
        heads = ('"${BASH}"', "$BASH", '"$BASH" -x', '"$BASH" ', '"$BASH" -p -p', '"$BASH" -p ', '"$BASH"  -p',
                 '"$BASH" -x -p', '"$BASH" -p -x')
        for command in [head + claude_root for head in heads] + [own + " extra", privileged + " extra",
                                                                  '"$BASH"' + codex_root, '"$BASH" -p' + codex_root]:
            self.write("startup/claude.json", hooks(command=command, timeout=10, shell="bash"))
            self.assertEqual([i["item"] for i in self.scan()["issues"]], [invalid], command)
        for command in (own, privileged):
            self.write("startup/claude.json", hooks(command=command, timeout=10))
            self.assertEqual(sorted(i["item"] for i in self.scan()["issues"]),
                             sorted(["hook の `shell` フィールド未指定", invalid]), command)
        self.write("startup/claude.json", hooks(command=privileged, timeout=10, shell="powershell"))
        self.assertEqual(sorted(i["item"] for i in self.scan()["issues"]),
                         sorted(["hook の `shell` フィールド値が不正", invalid]))
        self.write("startup/claude.json", hooks(command=privileged, timeout=10, shell="bash"))
        for head in ('"$BASH"', '"$BASH" -p'):
            self.write("startup/codex.json", hooks(command=head + codex_root, timeout=10))
            self.assertEqual([i["item"] for i in self.scan()["issues"]], [invalid], head)

    def test_single_hook_and_nested_examples(self):
        self.reference_index("references/scripts/CLAUDE.md", "hooks/demo.sh")
        self.reference_index("references/examples/CLAUDE.md", "hooks/hooks.json")
        self.plugin("codex", hooks="./startup/codex.json")
        cmd = 'bash "${PLUGIN_ROOT}/references/scripts/hooks/demo.sh"'
        self.write("references/scripts/hooks/demo.sh", "exit 0")
        registered = self.write("startup/codex.json", hooks(command=cmd, timeout=10))
        example = self.write("references/examples/hooks/hooks.json", hooks(command="bad"))
        for result in (self.scan(), self.scan(target=registered), self.scan(target=registered.parent)):
            self.assertEqual(result["issues"], [])
            self.assertEqual(result["counts"].get("claude_hooks", 0), 0)
            self.assertEqual(result["counts"]["codex_hooks"], 1)
        self.assertEqual([i["item"] for i in self.scan(target=example)["issues"]],
                         ["フックの対象ホストが未確認"])
        self.write("startup/codex.json", hooks(command="pwsh invalid.ps1", timeout=10))
        self.assertEqual(len(self.scan(target=registered)["issues"]), 2)
        implicit = self.write("hooks/hooks.json", hooks(command=cmd, timeout=10))
        self.assertEqual(self.scan(target=implicit)["counts"]["codex_hooks"], 1)

    def test_missing_hook_in_selected_folder(self):
        self.plugin(hooks=["./startup/missing.json", "./other/skipped.json"])
        folder = self.write("startup/README.md", "test").parent
        self.assertEqual([i["item"] for i in self.scan(target=folder)["issues"]],
                         ["hooks の明示先を検査できません"])

    def test_explicit_skill_locations(self):
        self.write("skills/demo/SKILL.md", skill())
        self.plugin(skills=["./skills/"])
        self.plugin("codex", skills="./skills/demo")
        self.assertEqual(self.scan()["issues"], [])
        self.plugin(skills=["./skills/", "./missing/"])
        self.plugin("codex", skills="../unsafe")
        self.assertEqual([i["item"] for i in self.scan()["issues"]],
                         ["skills の明示先を検査できません"] * 2)

    def test_event_names_by_host(self):
        for host in ["claude", "codex"]:
            self.plugin(host, hooks=f"./startup/{host}.json")
            prefix = "CLAUDE_" if host == "claude" else ""
            cmd = 'bash "${' + prefix + 'PLUGIN_ROOT}/references/scripts/hooks/ok.sh"'
            original = hooks(command=cmd, shell="bash", timeout=10)["hooks"]["SessionStart"]
            self.write(f"startup/{host}.json", {"hooks": {
                key: original for key in ("SessionStrat", "SessionStart", "Notification", "PreModelRequest")
            }})
        issues = self.scan()["issues"]
        self.assertEqual(len(issues), 4, issues)
        self.assertEqual({i["detail"].split(" の")[0] for i in issues}, {
            "claude SessionStrat", "codex SessionStrat", "claude PreModelRequest", "codex Notification"
        })

    def test_reference_index_uses_exact_descendant_paths(self):
        self.plugin()
        name = "references/scripts/CLAUDE.md"
        self.write("references/scripts/hooks/stop.sh", "exit 0")
        self.write("references/scripts/hooks/prestop.sh", "exit 0")
        self.write("references/standalone.md", "単独ファイル")
        self.assertEqual([i["item"] for i in self.scan()["issues"]], ["共通資料の索引が未確認"])
        self.reference_index(name, "hooks/prestop.sh hooks/stop.sh.old other/hooks/stop.sh")
        self.assertEqual([i["item"] for i in self.scan()["issues"]], ["共通資料の索引に相対パスがない"])
        self.reference_index(name, "[停止](./hooks/stop.sh) と `hooks/prestop.sh`")
        self.assertEqual(self.scan()["issues"], [])
        self.write("references/scripts/detail/sub.sh", "exit 0")
        path = self.repo / name
        self.write(name, path.read_text(encoding="utf-8") + "\n## 分担別の一覧\n| 詳細 | detail/sub.sh | 変換 |\n")
        self.assertEqual(self.scan()["issues"], [])

    def test_template_examples_are_not_navigation_indexes(self):
        self.plugin()
        self.write("references/templates/sample/README.md", "利用例")
        self.write("references/templates/sample/CLAUDE.md", "索引の例")
        name = "references/templates/CLAUDE.md"
        self.write(name, "## 目的\n例\n## ファイル一覧\n| sample/README.md | |\n")
        self.assertCountEqual([i["item"] for i in self.scan()["issues"]], [
            "共通資料の索引に相対パスがない", "共通資料の索引に用途がない", "共通資料の索引に必須の説明がない"])
        self.reference_index(name, "sample/README.md sample/CLAUDE.md")
        self.assertEqual(self.scan()["issues"], [])

    def test_script_policy(self):
        self.reference_index("references/scripts/CLAUDE.md", "run/run_via_job.sh")
        self.reference_index("references/research/CLAUDE.md", "entry.py")
        cmd = "echo data\n" * 6
        self.plugin()
        self.write("scripts/legacy.sh", "")
        self.write("references/scripts/run/run_via_job.sh", "exit 0")
        self.write("skills/demo/evals/case-02_display.md", "擬似コード\n~~~python\n" + cmd + "~~~")
        self.write("skills/demo/evals/case-03_call.md", "実行する\n~~~bash\nrun \\\n" + "--arg x \\\n" * 6 + "--end\n~~~")
        self.write("references/research/entry.py", "print(1)")
        self.write("skills/demo/evals/demo.sh", "echo ok")
        self.write("skills/demo/evals/case-01_setup.md", f"事前準備\n```bash\n{cmd}```")
        self.write("skills/demo/scripts/obsolete.sh", "")
        self.write("skills/demo/SKILL.md", skill(extra="実行する\n```bash\n" + cmd + "```"))
        self.write("references/ok.md", f"擬似コード\n```bash\n{cmd}```\n```json\n{cmd}```\n"
                                       f"````markdown\n```bash\n{cmd}```\n````\n"
                                       "~~~sh\n# 説明\n" + "echo a\n" * 5 + "~~~")
        self.write("references/bad.md", f"次を実行\n~~~sh\n{cmd}~~~")
        items = [i["item"] for i in self.scan()["issues"]]
        self.assertEqual(items.count("直下 scripts の旧配置"), 2)
        self.assertEqual(items.count("実行用インラインスクリプト"), 3)
        self.assertEqual(items.count("references 直下の scripts 外に実行ファイル"), 1)
        self.assertEqual(len(items), 6, items)

    def test_check_execution_context_instead_of_sh_filename(self):
        self.reference_index("references/scripts/CLAUDE.md", "job/convert.py job/run_via_job.sh job/launch.ps1")
        self.plugin()
        self.write("references/scripts/job/convert.py", "import json\n")
        self.write("references/guide.md", '~~~bash\n"$PY" convert.py\n~~~')
        self.assertEqual(self.scan()["issues"], [])
        call = '& "C:/tmp/python.exe" convert.py'
        guide = "実行する\n~~~powershell\nStart-Job {\n" + call + "\n}\n~~~\n"
        self.write("references/guide.md", guide)
        self.assertEqual(self.scan()["issues"], [])
        self.write("references/guide.md", guide + "~~~pwsh\n" + call + "\n~~~\n")
        self.write("references/scripts/job/run_via_job.sh", "exit 0")
        self.write("references/scripts/job/launch.ps1",
                   "Start-Process python.exe -ArgumentList convert.py -NoNewWindow")
        hits = [i for i in self.scan()["issues"] if "Python 直起動" in i["item"]]
        self.assertEqual(sorted(i["line"] for i in hits), [1, 8], hits)
        self.assertTrue(all(i["severity"] == "High" for i in hits))

    def test_python_setup_static_only(self):
        self.reference_index("references/scripts/CLAUDE.md",
                   "run/run_via_job.sh setup/setup_venv.sh setup/teardown_venv.sh setup/requirements.txt")
        self.plugin()
        self.write("references/scripts/run/run_via_job.sh", "exit 0")
        source = "skills/demo/references/scripts/read/main.py"
        self.write("skills/demo/references/scripts/read/util.py", "import json")
        self.write(source, "import os, util\nraise SystemExit(1)\n")
        self.assertEqual(self.scan()["issues"], [])
        self.write(source, "def optional():\n    from keyring.backends import Store\n")
        issues = self.scan()["issues"]
        expected = {"setup_venv.sh", "teardown_venv.sh", "requirements.txt"}
        self.assertEqual({Path(i["file"]).name for i in issues}, expected)
        for name in expected:
            self.write("references/scripts/setup/" + name, "keyring" if name.endswith(".txt") else "exit 0")
        self.assertEqual(self.scan()["issues"], [])

    def test_malformed_manifest_does_not_abort(self):
        self.plugin()
        self.write(".claude-plugin/plugin.json", [])
        issues = self.scan()["issues"]
        self.assertIn("マニフェストの形式不正", [i["item"] for i in issues])

    def test_git_history_and_uncommitted_changes(self):
        # Test commits are confined to this disposable fixture. Never use the caller's checkout.
        def fixture_git(*args):
            proc = subprocess.run(
                ["git", "-c", "core.hooksPath=disabled", "-c", "user.name=Fixture",
                 "-c", "user.email=fixture@example.invalid", *args], cwd=self.repo, env=self.env,
                capture_output=True, encoding="utf-8", timeout=15, check=True,
            )
            return proc.stdout.strip()

        fixture_git("init", "-q", "-b", "main")
        self.plugin()
        fixture_git("add", ".")
        fixture_git("commit", "-qm", "fixture")
        base = fixture_git("rev-parse", "HEAD")
        self.plugin(version="1.0.1")
        fixture_git("commit", "-qam", "proper bump")
        self.write("demo.txt", "changed")
        fixture_git("add", "demo.txt")
        fixture_git("commit", "-qm", "no bump")
        unchanged = fixture_git("rev-parse", "HEAD")
        self.plugin(version="1.0.2")
        fixture_git("commit", "-qam", "proper bump")
        self.write("demo.txt", "dirty")
        result = self.scan("--base", base)
        self.assertEqual(result["version_check"]["commits"], 3)
        self.assertEqual(result["version_check"]["compared"], 4)
        self.assertEqual([i["detail"].split()[0] for i in result["issues"]], [unchanged[:12], "worktree"])
        self.assertEqual(self.scan("--base", "missing")["version_check"]["status"], "skipped")


if __name__ == "__main__":
    unittest.main(verbosity=2)
