"""plugin.json と名前と台帳の lint の試験（AC-41・AC-37。checks/classc.py の check_manifest）。

表の行: plugin.json に mcpServers・lspServers が無く鍵が決まった集合の中・name は anaguma・hooks の鍵を置かない（フックの設定は Claude Code が
既定で読む hooks/hooks.json に置く。鍵でも指すと二重に登録される）・その設定がある（無いとフックが登録されない）・.mcp.json を同梱しない・
コマンド・スキル・エージェントの名前が出典台帳の分類 C の名前の一覧に無い・台帳に分類 C の行が無い（一覧を読めなければ失敗）。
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

MANIFEST = {"name": "anaguma", "version": "1.0.0", "description": "x", "license": "MIT", "keywords": [], "dependencies": []}
LEDGER = {"classc_names": {"skills": ["hunt-dispatch", "recon-x"], "commands": ["recon", "hunt"]},
          "entries": [{"id": "PV-001", "class": ["A"], "sources": [{"part_class": "A"}]}],
          "items": [{"id": "PI-001", "class": "B"}]}


def tree(manifest_change=None, ledger_change=None, files=None, manifest_text=None, drop=()):
    manifest = copy.deepcopy(MANIFEST)
    ledger = copy.deepcopy(LEDGER)
    if manifest_change is not None:
        manifest_change(manifest)
    if ledger_change is not None:
        ledger_change(ledger)
    base = {classc.MANIFEST: manifest_text if manifest_text is not None else json.dumps(manifest),
            classc.PROVENANCE: json.dumps(ledger), "commands/audit.md": "x\n", "skills/audit-static/SKILL.md": "x\n",
            "agents/static-reviewer.md": "x\n", classc.HOOKS: '{"hooks": {}}\n'}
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
    ("pj-015", tree(lambda m: m.__setitem__("commands", "./commands/")), ["manifest.key"]),
    ("pj-016", tree(lambda m: m.__setitem__("category", "security")), ["manifest.key"]),
    # hooks の鍵は、どの値でも置かない（既定の置き場所の設定と二重に登録される）。設定が無い配布物は違反
    ("pj-017", tree(lambda m: m.__setitem__("hooks", ["./hooks/hooks.json"])), ["manifest.hooks"]),
    ("pj-018", tree(lambda m: m.__setitem__("hooks", "./hooks/hooks.json")), ["manifest.hooks"]),
    ("pj-019", tree(drop=(classc.HOOKS,)), ["manifest.hooks"]),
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
