"""フックの機能の文の語の lint の試験（AC-43・P6・references/CLAUDE.md の原則 8・9。checks/wording.py の check_hooks）。

表の行: 「フック」「診断区間」を含む文（「。」・改行・表の「|」で区切る）に「防止・遮断・強制・保証・拒否」が無い（送信路の文はよい。
遮断器・無保証は語が違う）。「allowed-tools」を含む文に「制限」が無い。固定文の逐語・コード・「」の言及は除く。JSON は文字列の値を見る。
実物: プラグインの配布物で違反 0 件（固定文の FT-S7 の語は多角レビュー〔タスク 12〕で扱う。LD-72 の (5)）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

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
from checks import fixed_text, wording  # noqa: E402

# 実物の配布物への適用（2026-11-23 に報告した違反 4 件が LD-72 の (5) で直ったので有効にした）
APPLY_TO_DISTRIBUTION = True

FIXED = "動作要件: フックの自己試験で拒否が効くことを確かめます。"
BOOK = {fixed_text.BOOK: json.dumps({"texts": {"FT-S7": FIXED}}, ensure_ascii=False)}


def tree(files):
    merged = dict(BOOK)
    merged.update(files)
    return merged


DOC = "references/x.md"
ROWS = (
    ("wh-001", tree({DOC: "フックが送信を拒否する。\n"}), ["wording.hooks"]),
    ("wh-002", tree({DOC: "送信路が拒否し、フックは止める。\n"}), []),
    ("wh-003", tree({DOC: "フックで書き込みを防止する。\n"}), ["wording.hooks"]),
    ("wh-004", tree({DOC: "診断区間の検査で道具の呼び出しを強制する\n"}), ["wording.hooks"]),
    ("wh-005", tree({DOC: "遮断器が送信を止める。フックは止める。\n"}), []),
    ("wh-006", tree({DOC: "allowed-tools で道具を制限する。\n"}), ["wording.allowed_tools"]),
    ("wh-007", tree({DOC: "allowed-tools は事前承認であり、安全の担保に数えない。\n"}), []),
    ("wh-008", tree({DOC: "「拒否」の語はフックに使わない。\n"}), []),
    ("wh-009", tree({"README.md": FIXED + "\n"}), []),
    ("wh-010", tree({DOC: "`フックの拒否` の符号\n"}), []),
    ("wh-011", tree({"references/y.json": json.dumps({"note": "フックが防止する"}, ensure_ascii=False)}), ["wording.hooks"]),
    ("wh-012", tree({ls.SCRIPTS + "tests/z.md": "フックが拒否する。\n"}), []),
    ("wh-013", tree({DOC: "フックは止める。保証はしない旨は別の文に書く。\n"}), []),
    ("wh-014", tree({DOC: "| フック | 止める |\n|---|---|\n"}), []),
    ("wh-015", tree({"skills/s/README.md": "フックの自己確認で呼び出しが拒否されます\n"}), ["wording.hooks"]),
    # Codex のフックの設定の説明とマニフェストも見る（adapters/ の直下の *.json と .codex-plugin/plugin.json）
    ("wh-016", tree({"adapters/codex.json": json.dumps({"description": "Codex のフックが送信を遮断する"}, ensure_ascii=False)}), ["wording.hooks"]),
    ("wh-017", tree({".codex-plugin/plugin.json": json.dumps({"description": "フックで書き込みを防止する"}, ensure_ascii=False)}), ["wording.hooks"]),
    ("wh-018", tree({"adapters/codex.json": json.dumps({"description": "この版の Codex のフックは何もしない"}, ensure_ascii=False)}), []),
)


class HookWording(unittest.TestCase):
    def test_ac43_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(wording.check_hooks(root)), sorted(expect))

    if APPLY_TO_DISTRIBUTION:
        def test_ac43_distribution(self):
            self.assertEqual(ls.render(wording.check_hooks()), "")


if __name__ == "__main__":
    unittest.main()
