"""plugin.json と名前と台帳の lint の試験（AC-41・AC-37。checks/classc.py の check_manifest）。

表の行: plugin.json に mcpServers・lspServers が無く鍵が決まった集合の中・name は anaguma・hooks が Claude Code のフックの設定
（./adapters/claude-code.json）を指し、その設定がある（無い・ほかの値・文字列でない・指す設定が無いときは違反。無いと既定の置き場所を
探し、フックが登録されない）・.mcp.json を同梱しない・コマンド・スキル・エージェントの名前が出典台帳の分類 C の名前の一覧に無い・
台帳に分類 C の行が無い（一覧を読めなければ失敗）。
Codex のマニフェスト（pj-020〜pj-043）: 鍵が決まった集合の中（dependencies と allowCrossMarketplaceDependenciesOn を写さない）・name・
license・version が Claude Code と同じ・hooks がちょうど ./adapters/codex.json でその設定がある・設定だけでマニフェストが無い形は違反・
skills は ./skills/・interface の鍵が決まった集合の中・description は空でない文字列・interface の displayName と shortDescription は
空でない文字列で defaultPrompt は空でない文字列の空でない並び（pj-034〜pj-043）。Codex のファイルが無い配布物には掛けない。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import classc  # noqa: E402

MANIFEST = {"name": "anaguma", "version": "0.1.0", "hooks": "./adapters/claude-code.json", "description": "x", "license": "MIT", "keywords": [],
            "dependencies": []}
LEDGER = {"classc_names": {"skills": ["hunt-dispatch", "recon-x"], "commands": ["recon", "hunt"]},
          "entries": [{"id": "PV-001", "class": ["A"], "sources": [{"part_class": "A"}]}],
          "items": [{"id": "PI-001", "class": "B"}]}


CODEX = {"name": "anaguma", "version": "0.1.0", "description": "x", "license": "MIT", "author": {"name": "x"}, "hooks": "./adapters/codex.json",
         "skills": "./skills/", "interface": {"displayName": "x", "shortDescription": "x", "defaultPrompt": ["x"]}}


def codex_tree(change=None, manifest_text=None, drop=()):
    """Claude Code の配布物に、Codex のマニフェストとフックの設定を足した形"""
    manifest = copy.deepcopy(CODEX)
    if change is not None:
        change(manifest)
    files = {classc.CODEX_MANIFEST: manifest_text if manifest_text is not None else json.dumps(manifest),
             classc.CODEX_HOOKS_ADAPTER: '{"hooks": {}}\n'}
    for rel in drop:
        files.pop(rel)
    return tree(files=files)


def tree(manifest_change=None, ledger_change=None, files=None, manifest_text=None, drop=()):
    manifest = copy.deepcopy(MANIFEST)
    ledger = copy.deepcopy(LEDGER)
    if manifest_change is not None:
        manifest_change(manifest)
    if ledger_change is not None:
        ledger_change(ledger)
    base = {classc.MANIFEST: manifest_text if manifest_text is not None else json.dumps(manifest),
            classc.PROVENANCE: json.dumps(ledger), "commands/audit.md": "x\n", "skills/audit-static/SKILL.md": "x\n",
            "agents/static-reviewer.md": "x\n", classc.HOOKS_ADAPTER: '{"hooks": {}}\n'}
    base.update(files or {})
    for rel in drop:
        base.pop(rel)
    return base


ROWS = (
    ("pj-001", tree(), []),
    ("pj-002", tree(lambda m: m.__setitem__("mcpServers", {})), ["manifest.mcp"]),
    ("pj-003", tree(lambda m: m.__setitem__("hooks", "./x.json")), ["manifest.hooks"]),
    ("pj-004", tree(lambda m: m.__setitem__("name", "other")), ["manifest.name"]),
    ("pj-005", tree(files={"references/.mcp.json": "{}"}), ["manifest.mcp"]),
    ("pj-006", tree(files={"commands/recon.md": "x\n"}), ["manifest.classc"]),
    ("pj-007", tree(files={"skills/hunt-dispatch/SKILL.md": "x\n"}), ["manifest.classc"]),
    ("pj-008", tree(ledger_change=lambda l: l["entries"][0].__setitem__("class", ["A", "C"])), ["manifest.classc_row"]),
    ("pj-009", tree(ledger_change=lambda l: l["items"][0].__setitem__("class", "C")), ["manifest.classc_row"]),
    ("pj-010", tree(ledger_change=lambda l: l.pop("classc_names")), ["manifest.classc"]),
    ("pj-011", tree(manifest_text="{broken"), ["manifest.json"]),
    ("pj-012", tree(ledger_change=lambda l: l["entries"][0]["sources"][0].__setitem__("part_class", "C")), ["manifest.classc_row"]),
    ("pj-013", tree(lambda m: m.__setitem__("lspServers", {})), ["manifest.mcp"]),
    ("pj-014", tree(files={"agents/hunt.md": "x\n"}), ["manifest.classc"]),
    # 決まった集合の外の鍵（commands など）
    ("pj-015", tree(lambda m: m.__setitem__("commands", "./adapters/claude-commands/")), ["manifest.key"]),
    # hooks が無い（既定の置き場所を探す）・文字列でない・指す設定が無い
    ("pj-016", tree(lambda m: m.pop("hooks")), ["manifest.hooks"]),
    ("pj-017", tree(lambda m: m.__setitem__("hooks", ["./adapters/claude-code.json"])), ["manifest.hooks"]),
    ("pj-018", tree(lambda m: m.__setitem__("hooks", "./hooks/hooks.json")), ["manifest.hooks"]),
    ("pj-019", tree(drop=(classc.HOOKS_ADAPTER,)), ["manifest.hooks"]),
    # Codex のマニフェスト
    ("pj-020", codex_tree(), []),
    ("pj-021", codex_tree(lambda m: m.__setitem__("dependencies", [])), ["manifest.key"]),
    ("pj-022", codex_tree(lambda m: m.__setitem__("allowCrossMarketplaceDependenciesOn", [])), ["manifest.key"]),
    ("pj-023", codex_tree(lambda m: m.__setitem__("hooks", "./adapters/claude-code.json")), ["manifest.hooks"]),
    ("pj-024", codex_tree(lambda m: m.pop("hooks")), ["manifest.hooks"]),
    ("pj-025", codex_tree(drop=(classc.CODEX_HOOKS_ADAPTER,)), ["manifest.hooks"]),
    # 設定だけがあり、指すマニフェストが無い（Codex のフックが登録されない）
    ("pj-026", codex_tree(drop=(classc.CODEX_MANIFEST,)), ["manifest.hooks"]),
    ("pj-027", codex_tree(lambda m: m.__setitem__("version", "0.1.1")), ["manifest.codex"]),
    ("pj-028", codex_tree(lambda m: m.__setitem__("license", "Apache-2.0")), ["manifest.codex"]),
    ("pj-029", codex_tree(lambda m: m.__setitem__("skills", ["./skills/"])), ["manifest.codex"]),
    ("pj-030", codex_tree(lambda m: m["interface"].__setitem__("brandColor", "#000000")), ["manifest.codex"]),
    ("pj-031", codex_tree(lambda m: m.__setitem__("name", "other")), ["manifest.name"]),
    ("pj-032", codex_tree(lambda m: m.__setitem__("mcpServers", {})), ["manifest.mcp"]),
    ("pj-033", codex_tree(manifest_text="{broken"), ["manifest.json"]),
    # Codex の description は空でない文字列（一覧に出る説明）。interface の値の型: displayName と shortDescription は空でない文字列、
    # defaultPrompt は空でない文字列の空でない並び。鍵は決まった集合の中なら省いてよい
    ("pj-034", codex_tree(lambda m: m.pop("description")), ["manifest.codex"]),
    ("pj-035", codex_tree(lambda m: m.__setitem__("description", " ")), ["manifest.codex"]),
    ("pj-036", codex_tree(lambda m: m.__setitem__("description", ["x"])), ["manifest.codex"]),
    ("pj-037", codex_tree(lambda m: m["interface"].__setitem__("displayName", "")), ["manifest.codex"]),
    ("pj-038", codex_tree(lambda m: m["interface"].__setitem__("shortDescription", 1)), ["manifest.codex"]),
    ("pj-039", codex_tree(lambda m: m["interface"].__setitem__("defaultPrompt", "x")), ["manifest.codex"]),
    ("pj-040", codex_tree(lambda m: m["interface"].__setitem__("defaultPrompt", ["x", 1])), ["manifest.codex"]),
    ("pj-041", codex_tree(lambda m: m["interface"].__setitem__("defaultPrompt", [])), ["manifest.codex"]),
    ("pj-042", codex_tree(lambda m: m["interface"].__setitem__("defaultPrompt", [""])), ["manifest.codex"]),
    ("pj-043", codex_tree(lambda m: m.__setitem__("interface", {"displayName": "x"})), []),
)


class Manifest(unittest.TestCase):
    def test_ac41_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(classc.check_manifest(root)), sorted(expect))

    def test_ac41_distribution(self):
        self.assertEqual(ls.render(classc.check_manifest()), "")


if __name__ == "__main__":
    unittest.main()
