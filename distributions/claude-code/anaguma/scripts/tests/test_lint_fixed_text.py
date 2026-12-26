"""固定文の逐語の lint の試験（AC-43・08-impl-contracts の 1.3。checks/fixed_text.py の check_verbatim）。

表の行: 文書の「FT-<ID>「…」」の引用が正本と逐語で一致する（〈…〉の差し込みは任意の文字列・入れ子の「」を数える・複数の部分の
固定文は部分かつないだ全体）。文書とスクリプトの固定文の ID が一覧にあり、スクリプトが 0.2.0 の固定文を使わない。正本が無ければ失敗。
実物: プラグインの配布物で違反 0 件。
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
from checks import fixed_text  # noqa: E402

S = ls.SCRIPTS
TEXTS = {
    "FT-A1": "テキスト一。",
    "FT-W": "取り決めのうち、〈項目〉が未確認です。",
    "FT-B2.status": "状態: 〈値〉。",
    "FT-B2.hook": "補足。",
    "FT-L": "確度が「推定」の指摘を確認してください。",
    "FT-I": "本番用。",
}
BOOK = {fixed_text.BOOK: json.dumps({"texts": TEXTS, "composites": {"FT-B2": ["FT-B2.status", "FT-B2.hook"]},
                                     "since": {"FT-I": "0.2.0"}}, ensure_ascii=False)}


def tree(files, book=True):
    merged = dict(BOOK) if book else {}
    merged.update(files)
    return merged


DOC = "references/x.md"
ROWS = (
    ("ft-001", tree({DOC: "FT-A1「テキスト一。」を出す\n"}), []),
    ("ft-002", tree({DOC: "FT-A1「テキスト二。」を出す\n"}), ["fixed.verbatim"]),
    ("ft-003", tree({DOC: "FT-W「取り決めのうち、個人データの扱いが未確認です。」\n"}), []),
    ("ft-004", tree({DOC: "固定文 FT-Z9 を出す\n"}), ["fixed.id"]),
    ("ft-005", tree({DOC: "FT-A1「テキスト一。\n"}), ["fixed.quote"]),
    ("ft-006", tree({S + "core/x.py": ls.py("from core import fixedtext\nline = fixedtext.get('FT-I')\n")}), ["fixed.since"]),
    ("ft-007", tree({S + "core/x.py": ls.py("NOTE = 'FT-Q1'\n")}), ["fixed.id"]),
    ("ft-008", tree({DOC: "FT-B2「状態: 有効。」\n"}), []),
    ("ft-009", tree({DOC: "FT-B2「状態: 有効。補足。」\n"}), []),
    ("ft-010", tree({DOC: "FT-L「確度が「推定」の指摘を確認してください。」\n"}), []),
    ("ft-011", tree({S + "tests/test_x.py": ls.py("NOTE = 'FT-Q1'\n")}), []),
    ("ft-012", tree({DOC: "FT-A1\n"}, book=False), ["fixed.book"]),
    ("ft-013", tree({DOC: "FT-L「確度が推定の指摘を確認してください。」\n"}), ["fixed.verbatim"]),
    ("ft-014", tree({DOC: "FT-B2.hook「補足。」と FT-B2.mode\n"}), ["fixed.id"]),
)


class Verbatim(unittest.TestCase):
    def test_ac43_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(fixed_text.check_verbatim(root)), sorted(expect))

    def test_ac43_distribution(self):
        self.assertEqual(ls.render(fixed_text.check_verbatim()), "")


if __name__ == "__main__":
    unittest.main()
