"""隠し文字の lint の試験（AC-41・SC-22・INV-25。checks/hidden_chars.py の check）。

表の行: 双方向制御文字・ゼロ幅文字・タグ文字・BOM・CR・私用領域・異体字の選択子・ハングルの埋め字・ノーブレークスペースと、
会話の型の区切りの印と、セクション記号（利用者の資料作成の決まりの禁止記号）を見つけ、全角の空白・タブ・改行は当たらないこと。
同じ行の同じ文字は 1 件にまとめる。誤検知ベンチの検体（tests/bench/samples/）もテキストの検査の対象。
隠し文字と印はソースに書かず、実行時に chr() と連結で組み立てる（この試験のファイルも同じ検査に掛かる）。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import hidden_chars  # noqa: E402

DOC = "references/x.md"


def doc(text):
    return {DOC: text}


def token(name):
    return "<" + "|" + name + "|" + ">"


ROWS = (
    ("hc-001", doc("日本語の本文です。\n"), []),
    ("hc-002", doc("見え" + chr(0x200B) + "ない\n"), ["hidden.char"]),
    ("hc-003", doc("向き" + chr(0x202E) + "反転\n"), ["hidden.char"]),
    ("hc-004", doc("タグ" + chr(0xE0041) + "\n"), ["hidden.char"]),
    ("hc-005", doc(chr(0xFEFF) + "先頭\n"), ["hidden.char"]),
    ("hc-006", doc("行\r\n次\n"), ["hidden.char"]),
    ("hc-007", doc("空白" + chr(0x00A0) + "です\n"), ["hidden.char"]),
    ("hc-008", doc("全角" + chr(0x3000) + "空白\n"), []),
    ("hc-009", doc("異体字" + chr(0xFE0F) + "\n"), ["hidden.char"]),
    ("hc-010", doc("前 " + token("im_start") + " 後\n"), ["hidden.token"]),
    ("hc-011", doc("前 [" + "INST" + "] 後\n"), ["hidden.token"]),
    ("hc-012", doc("タブ\tと改行\n"), []),
    ("hc-013", doc("a" + chr(0x200B) + "b" + chr(0x200B) + "c\n"), ["hidden.char"]),
    ("hc-014", doc("私用" + chr(0xE000) + "\n"), ["hidden.char"]),
    ("hc-015", doc("埋め字" + chr(0x3164) + "\n"), ["hidden.char"]),
    ("hc-016", {ls.SCRIPTS + "core/x.py": ls.py("NAME = 'a" + chr(0x2066) + "b'\n")}, ["hidden.char"]),
    ("hc-017", doc("ascii only with a bell" + chr(7) + "\n"), ["hidden.char"]),
    ("hc-018", doc("前 <<" + "SYS" + ">> 後\n"), ["hidden.token"]),
    ("hc-019", doc("第 1 章" + chr(0xA7) + "2 と " + chr(0xA7) + "3\n"), ["symbol.section_sign"]),
    ("hc-020", {ls.SCRIPTS + "tests/bench/samples/app.py": "x = 1  # " + chr(0x200B) + "\n"}, ["hidden.char"]),
)


class HiddenChars(unittest.TestCase):
    def test_ac41_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(hidden_chars.check(root)), sorted(expect))

    def test_ac41_reports_code_point_not_text(self):
        with ls.Tree(doc("一行目\n二" + chr(0x200D) + "行目\n")) as root:
            found = hidden_chars.check(root)
        self.assertEqual([(item.path, item.line) for item in found], [(DOC, 2)])
        self.assertIn("U+200D", found[0].detail)
        self.assertNotIn("行目", found[0].detail)

    def test_ac41_distribution(self):
        self.assertEqual(ls.render(hidden_chars.check()), "")


if __name__ == "__main__":
    unittest.main()
