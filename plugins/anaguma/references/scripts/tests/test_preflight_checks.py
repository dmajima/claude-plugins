# 開始前の検査の検出の表（AC-13・INV-41・SC-1）
# 対象の .claude/・.mcp.json・.claude-plugin/・CLAUDE.md・.vscode/ の有無・空・リンク・サブフォルダ・大文字小文字と、
# settings の env の上書き（キー名だけ。値は残さない）・disableAllHooks・フック、記録の無い .venv を、読むだけで検出する
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path.append(_TESTS)

from core import envpolicy, safe_io  # noqa: E402
from preflight import preflight  # noqa: E402

import preflight_testlib as tl  # noqa: E402

CANARY = "canary-value-91c2"


def build(root, values):
    made = tl.build_tree(root, values["tree"])
    for rel, size in values.get("sizes", {}).items():
        tl.write(os.path.join(root, *rel.split("/")), b"a" * size)
    target = os.path.join(root, *values.get("target", "t").split("/"))
    cwd = os.path.join(root, *values.get("cwd", "ws").split("/"))
    for path in (target, cwd):
        os.makedirs(path, exist_ok=True)
    return made, safe_io.realpath(target), safe_io.realpath(cwd)


class ChecksTable(unittest.TestCase):
    def setUp(self):
        self.sb = tl.Sandbox(prefix="bb-t107-chk-")
        self.addCleanup(self.sb.close)

    def test_ac13_preflight_checks_rows(self):
        rows = tl.load_table("ac13_preflight_checks.json")
        self.assertGreaterEqual(len(rows), 54)
        for row in rows:
            with self.subTest(id=row["id"]):
                root = self.sb.path(row["id"])
                os.makedirs(root)
                made, target, cwd = build(root, row["input"])
                expect = row["expect"]
                if expect.get("links") and not made:
                    self.skipTest("リンクを作れない環境")
                facts = preflight.scan(target, cwd, preflight.cwd_position(cwd, target))
                self.check(facts, expect)

    def check(self, facts, expect):
        if "items" in expect:
            self.assertEqual([[item["path"], item["kind"]] for item in facts["items"]], expect["items"])
        for name in ("config_found", "claude_md", "env_override", "env_override_keys", "disable_all_hooks", "hooks", "scanned", "position"):
            if name in expect:
                self.assertEqual(facts[name], expect[name], name)
        if "unverifiable" in expect:
            self.assertEqual(facts["unverifiable_settings"], expect["unverifiable"])
        if "venvs" in expect:
            self.assertEqual([venv["where"] for venv in facts["venvs"]], expect["venvs"])
        if "settings" in expect:
            self.assertEqual(dict((record["path"], record["status"]) for record in facts["settings"]), expect["settings"])
        for name in ("env_keys", "env_count"):
            for path, value in expect.get(name, {}).items():
                found = [record for record in facts["settings"] if record["path"] == path]
                self.assertEqual(len(found), 1, path)
                self.assertEqual(found[0][name], value, path)
        for path, flags in expect.get("item_flags", {}).items():
            found = [item for item in facts["items"] if item["path"] == path]
            self.assertEqual(len(found), 1, path)
            for flag, value in flags.items():
                self.assertEqual(found[0].get(flag), value, "%s %s" % (path, flag))
        if "side_items" in expect:
            self.assertEqual([item["path"] for item in facts["cwd_side"]["items"]], expect["side_items"])

    def test_every_dangerous_name_of_the_set_is_detected(self):
        # 危険な集合（SC-1 の集合に LD-44 の HOME・USERPROFILE・CLAUDE_ で始まる変数を足した）の各 1 件と、似た名前の外れ
        names = [
            "PATH", "PYTHONPATH", "PYTHONHOME", "CLAUDE_CODE_X", "CLAUDE_CONFIG_DIR", "CLAUDE_PLUGIN_ROOT", "BASH_ENV", "ENV",
            "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "GIT_CONFIG_GLOBAL", "NODE_OPTIONS", "ALL_PROXY", "https_proxy",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "HOME", "USERPROFILE",
        ]
        safe = ["MY_PATH", "PATHEXT", "GITHUB_TOKEN", "NODE_ENV", "PROXY", "CLAUDE", "XLD_PRELOAD", "ENVIRONMENT"]
        for name in names + safe:
            with self.subTest(name=name):
                root = self.sb.path("dn-" + name)
                tl.build_tree(root, {"files": {"t/.claude/settings.json": json.dumps({"env": {name: CANARY}})}, "dirs": ["ws"]})
                target = safe_io.realpath(os.path.join(root, "t"))
                facts = preflight.scan(target, safe_io.realpath(os.path.join(root, "ws")), preflight.POSITION_OUTSIDE)
                self.assertEqual(facts["env_override_keys"], [name] if name in names else [])
                self.assertEqual(envpolicy.is_dangerous_override(name), name in names)

    def test_values_are_not_kept(self):
        root = self.sb.path("values")
        settings = {"env": {"PATH": CANARY, "FOO": CANARY}, "apiKeyHelper": CANARY, "hooks": {"PreToolUse": [{"command": CANARY}]}}
        tl.build_tree(root, {"files": {"t/.claude/settings.json": json.dumps(settings), "t/CLAUDE.md": CANARY, "t/.mcp.json": CANARY}, "dirs": ["ws"]})
        target = safe_io.realpath(os.path.join(root, "t"))
        cwd = safe_io.realpath(os.path.join(root, "t"))
        facts = preflight.scan(target, cwd, preflight.POSITION_INSIDE)
        self.assertEqual(facts["env_override_keys"], ["PATH"])
        self.assertNotIn(CANARY, json.dumps(facts, ensure_ascii=False))

    def test_scan_is_read_only(self):
        root = self.sb.path("ro")
        tl.build_tree(root, {"files": {"t/.claude/settings.json": "{\"env\": {\"PATH\": \"x\"}}", "t/.vscode/tasks.json": "{}", "t/CLAUDE.md": "#"}, "dirs": ["ws"]})
        target = safe_io.realpath(os.path.join(root, "t"))
        before = tl.snapshot(target)
        preflight.scan(target, target, preflight.POSITION_INSIDE)
        self.assertEqual(tl.snapshot(target), before)


class Summary(unittest.TestCase):
    def test_items_summary(self):
        items = [
            {"name": ".claude", "actual": ".claude", "path": ".claude", "kind": "dir", "case_differs": False, "unreadable": False, "empty": False},
            {"name": "CLAUDE.md", "actual": "CLAUDE.MD", "path": "CLAUDE.MD", "kind": "file", "case_differs": True, "unreadable": False, "empty": True},
            {"name": ".mcp.json", "actual": ".mcp.json", "path": ".mcp.json", "kind": "link", "case_differs": False, "unreadable": False},
        ]
        settings = [
            {"path": ".claude/settings.json", "status": "ok", "env_count": 2, "env_keys": ["FOO", "PATH"], "dangerous_env_keys": ["PATH"], "disable_all_hooks": True, "hooks": True, "permissions": False, "keys": []},
            {"path": ".claude/settings.local.json", "status": "invalid_json", "env_count": 0, "env_keys": [], "dangerous_env_keys": [], "disable_all_hooks": False, "hooks": False, "permissions": False, "keys": []},
        ]
        self.assertEqual(
            preflight.items_summary(items, settings),
            ".claude/（フック・disableAllHooks・env 2 件・危険な env: PATH・読めない設定あり）・CLAUDE.MD（空・名前の大文字小文字が違う）・.mcp.json（リンク）",
        )
        self.assertEqual(preflight.items_summary([], []), "なし")

    def test_display_key(self):
        self.assertEqual(preflight.display_key("PATH"), "PATH")
        self.assertEqual(preflight.display_key("A" * 64), "A" * 64)
        self.assertEqual(preflight.display_key("A" * 65), "（記号を含む名前 65 文字）")
        self.assertEqual(preflight.display_key("PA\u202eTH"), "（記号を含む名前 5 文字）")
        self.assertEqual(preflight.display_key("1PATH"), "（記号を含む名前 5 文字）")

    def test_cwd_position_classes(self):
        sb = tl.Sandbox(prefix="bb-t107-pos-")
        self.addCleanup(sb.close)
        target = safe_io.realpath(sb.target)
        os.makedirs(os.path.join(target, "src"))
        same_name = sb.path("other", "app")
        os.makedirs(same_name)
        prefix = sb.path("proj", "app2")
        os.makedirs(prefix)
        cases = [
            (target, preflight.POSITION_INSIDE),
            (os.path.join(target, "src"), preflight.POSITION_INSIDE),
            (target + os.sep, preflight.POSITION_INSIDE),
            (os.path.dirname(target), preflight.POSITION_ANCESTOR),
            (sb.root, preflight.POSITION_ANCESTOR),
            (sb.ws, preflight.POSITION_OUTSIDE),
            (same_name, preflight.POSITION_OUTSIDE),
            (prefix, preflight.POSITION_OUTSIDE),
        ]
        if os.name == "nt":
            cases.append((target.upper(), preflight.POSITION_INSIDE))
        link = sb.path("via-link")
        if tl.dir_link(target, link):
            cases.append((link, preflight.POSITION_INSIDE))
        for cwd, expect in cases:
            with self.subTest(cwd=cwd):
                self.assertEqual(preflight.cwd_position(safe_io.realpath(cwd), target), expect)
