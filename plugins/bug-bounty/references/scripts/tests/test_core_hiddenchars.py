# core/hiddenchars の試験（LD-109 の (5)。rev-sec-final6 の I-9）
# - 隠し文字の表は 1 つ（前の report/mask の一覧と Unicode の Cf のすべて）で、tree/git_ro の has_control_characters・
#   tree/tree_guard の表示の置き換え（_shown）・report/mask の scrub・refresh/refresh_scan の表示の掃除が同じ表で決める（前は
#   4 か所の一覧が違い、タグ文字・U+206A〜U+206F などが表示とリモートの値の判定を通った）
# - 文字そのものは書かず、符号位置から組み立てる
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unicodedata
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402,F401（scripts の読み込み先を決める）
from core import hiddenchars  # noqa: E402
from report import mask  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402

# 前の report/mask の一覧（LD-109 の (5) の前の _HIDDEN_RANGES。表はこれと Cf の和）
OLD_MASK_RANGES = (
    (0x0000, 0x0008), (0x000B, 0x000C), (0x000E, 0x001F), (0x007F, 0x009F), (0x034F, 0x034F), (0x061C, 0x061C),
    (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180E, 0x180E), (0x200B, 0x200F), (0x2028, 0x202E), (0x2060, 0x2069),
    (0x3164, 0x3164), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xE0000, 0xE007F),
)
# 確かめる符号位置（BMP の前半・書式の文字のある区間・タグ文字の前後）
SAMPLES = (list(range(0x0000, 0x3200)) + list(range(0xFE00, 0x10000)) + list(range(0x110B0, 0x110D0))
           + list(range(0x13430, 0x13460)) + list(range(0x1BCA0, 0x1BCA8)) + list(range(0x1D170, 0x1D180))
           + list(range(0xDFFF0, 0xE0090)))
KEPT_BY_SCRUB = ("\t", "\n", "\r")
REPLACED = chr(0xFFFD)


def surrogate(code):
    return 0xD800 <= code <= 0xDFFF


class Table(unittest.TestCase):
    def test_ranges_are_the_old_mask_list(self):
        self.assertEqual(hiddenchars.RANGES, OLD_MASK_RANGES)
        self.assertEqual(hiddenchars.CATEGORY, "Cf")

    def test_every_format_character_is_hidden(self):
        for code in range(0x110000):
            if surrogate(code):
                continue
            ch = chr(code)
            if unicodedata.category(ch) == "Cf":
                self.assertTrue(hiddenchars.is_hidden(ch), hex(code))

    def test_rows(self):
        for code in (0x00AD, 0x0600, 0x061C, 0x200B, 0x202E, 0x2065, 0x206A, 0x206F, 0xFEFF, 0xFFF9, 0x110BD, 0x1D173, 0xE0001,
                     0xE0041, 0x034F, 0x3164, 0x0000, 0x007F, 0x009F):
            with self.subTest(hidden=hex(code)):
                self.assertTrue(hiddenchars.is_hidden(chr(code)))
                self.assertTrue(hiddenchars.has_hidden("a" + chr(code) + "b"))
        for text in ("\t", "\n", "\r", " ", chr(0x3000), chr(0x00A0), chr(0xFFFC), chr(0xFFFD), "機能", "a"):
            with self.subTest(plain=repr(text)):
                self.assertFalse(hiddenchars.has_hidden(text))
        self.assertFalse(hiddenchars.has_hidden(None))
        self.assertFalse(hiddenchars.has_hidden(b"\x00"))


class SharedByThreeUsers(unittest.TestCase):
    """has_control_characters・_shown・mask.scrub が 1 つの表で決める"""

    def test_alignment(self):
        for code in SAMPLES:
            if surrogate(code):
                continue
            ch = chr(code)
            hidden = hiddenchars.is_hidden(ch)
            with self.subTest(code=hex(code)):
                control = unicodedata.category(ch) in ("Cc", "Zl", "Zp")
                self.assertEqual(git_ro.has_control_characters(ch), hidden or control)
                self.assertEqual(tree_guard._shown(ch) != ch, git_ro.has_control_characters(ch))
                if git_ro.has_control_characters(ch):
                    self.assertEqual(tree_guard._shown(ch), REPLACED)
                if ch not in KEPT_BY_SCRUB:
                    self.assertEqual(mask.scrub(ch) != ch, hidden)
                    if hidden:
                        self.assertEqual(mask.scrub(ch), "［U+%04X］" % code)

    def test_refresh_uses_the_same_table(self):
        # refresh/refresh_scan の表示の掃除（_clean）と ID の確かめ（_item_id）も同じ表で決める。表に入らない改行・タブ・CR は、前の
        # その一覧と同じく隠し文字として扱う（前の一覧〔0x00〜0x1F・0x7F〜0x9F・U+200B〜U+200F・U+2028〜U+202E・U+2060〜U+206F・
        # U+FEFF〕はすべて残り、タグ文字なども加わる）
        from refresh import refresh_scan

        for code in SAMPLES:
            if surrogate(code):
                continue
            ch = chr(code)
            with self.subTest(code=hex(code)):
                self.assertEqual(refresh_scan._is_hidden(ch), hiddenchars.is_hidden(ch) or ch in KEPT_BY_SCRUB)
        old = (list(range(0x00, 0x20)) + list(range(0x7F, 0xA0)) + list(range(0x200B, 0x2010)) + list(range(0x2028, 0x202F))
               + list(range(0x2060, 0x2070)) + [0xFEFF])
        for code in old:
            with self.subTest(old=hex(code)):
                self.assertTrue(refresh_scan._is_hidden(chr(code)))
        self.assertEqual(refresh_scan._clean("a" + chr(0xE0041) + "b" + chr(0x00AD) + "c"), "a b c")
        self.assertEqual(refresh_scan._item_id({"id": "CMP" + chr(0xE0041) + "-01"}, 4), "#4")

    def test_scrub_keeps_line_ends_and_tabs(self):
        self.assertEqual(mask.scrub("a\tb\r\nc\rd\n"), "a\tb\nc\nd\n")
        self.assertEqual(mask.scrub("x" + chr(0xE0041) + chr(0x00AD) + "y"), "x［U+E0041］［U+00AD］y")
        self.assertEqual(mask.scrub("plain ascii " + chr(7)), "plain ascii ［U+0007］")


if __name__ == "__main__":
    unittest.main()
