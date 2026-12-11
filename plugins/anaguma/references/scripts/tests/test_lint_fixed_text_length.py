"""固定文の長さの予算の lint の試験（AC-43・UX-4・付録 F の F-9。checks/fixed_text.py の check_length）。

表の行: A（FT-A1〜A4）の合計 330 字・B1 の 50 字・C（FT-C1〜C3）の各 70 字・D は固定 4 行（FT-D1〜D4 がちょうどあり各 1 行）・
E は 2 行（FT-E1・FT-E2 がちょうどあり各 1 行）。境界は N と N+1 で確かめる。
実物: プラグインの正本で違反 0 件。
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


def base():
    texts = {}
    for index, ft_id in enumerate(fixed_text.A_IDS):
        texts[ft_id] = "あ" * (fixed_text.A_TOTAL_MAX // 4 + (fixed_text.A_TOTAL_MAX % 4 if index == 0 else 0))
    texts["FT-B1"] = "び" * fixed_text.B1_MAX
    for ft_id in fixed_text.C_IDS:
        texts[ft_id] = "し" * fixed_text.C_MAX
    for ft_id in fixed_text.D_IDS + fixed_text.E_IDS:
        texts[ft_id] = "一行。"
    return texts


def tree(change):
    texts = base()
    change(texts)
    return {fixed_text.BOOK: json.dumps({"texts": texts}, ensure_ascii=False)}


def setter(ft_id, value):
    return lambda texts: texts.__setitem__(ft_id, value)


ROWS = (
    ("len-001", tree(lambda texts: None), []),
    ("len-002", tree(lambda texts: texts.__setitem__("FT-A4", texts["FT-A4"] + "あ")), ["fixed.length"]),
    ("len-003", tree(setter("FT-B1", "び" * (fixed_text.B1_MAX + 1))), ["fixed.length"]),
    ("len-004", tree(setter("FT-C2", "し" * (fixed_text.C_MAX + 1))), ["fixed.length"]),
    ("len-005", tree(lambda texts: texts.pop("FT-D4")), ["fixed.length"]),
    ("len-006", tree(setter("FT-D5", "五行目。")), ["fixed.length"]),
    ("len-007", tree(setter("FT-E1", "一行目。\n二行目。")), ["fixed.length"]),
    ("len-008", tree(setter("FT-E3", "三つ目。")), ["fixed.length"]),
    ("len-009", tree(lambda texts: texts.pop("FT-B1")), ["fixed.length"]),
)


class LengthBudget(unittest.TestCase):
    def test_ac43_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(fixed_text.check_length(root)), sorted(expect))

    def test_ac43_distribution(self):
        self.assertEqual(ls.render(fixed_text.check_length()), "")


if __name__ == "__main__":
    unittest.main()
