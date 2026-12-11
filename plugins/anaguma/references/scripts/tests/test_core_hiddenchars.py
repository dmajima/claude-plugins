# core/hiddenchars の試験（LD-109 の (5)。rev-sec-final6 の I-9）
# - 隠し文字の表は 1 つ（前の report/mask の一覧と Unicode の Cf のすべて）で、tree/git_ro の has_control_characters・
#   tree/tree_guard の表示の置き換え（_shown）・report/mask の scrub・refresh/refresh_scan の表示の掃除が同じ表で決める（前は
#   4 か所の一覧が違い、タグ文字・U+206A〜U+206F などが表示とリモートの値の判定を通った）
# - LD-110 の (5)（rev-sec-final7 の I-16）: Unicode の既定で無視される文字のうち Cf でない、異体字セレクタ・Mongolian の自由異体字
#   セレクタ・既定で無視される未割り当ての範囲も表に入り、3 つの使い手がそろって当てる。Cf の範囲は動いている Python の Unicode の版で
#   変わるので、試験は unicodedata.unidata_version を記録する（UNICODE_VERSION。行の subTest と失敗の文に出す。3.9 は 13.0.0）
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
# LD-110 の (5) で足した範囲（異体字セレクタ・Mongolian の自由異体字セレクタ・既定で無視される未割り当ての範囲）
IGNORABLE_RANGES = (
    (0xFE00, 0xFE0F), (0xE0100, 0xE01EF), (0x180B, 0x180D), (0x180F, 0x180F), (0xFFF0, 0xFFF8), (0xE0080, 0xE0FFF),
)
# 確かめる符号位置（BMP の前半・書式の文字のある区間・タグ文字の前後・LD-110 の (5) の範囲の端）
SAMPLES = (list(range(0x0000, 0x3200)) + list(range(0xFE00, 0x10000)) + list(range(0x110B0, 0x110D0))
           + list(range(0x13430, 0x13460)) + list(range(0x1BCA0, 0x1BCA8)) + list(range(0x1D170, 0x1D180))
           + list(range(0xDFFF0, 0xE0090)) + list(range(0xE00F0, 0xE0110)) + list(range(0xE01E0, 0xE0200))
           + list(range(0xE0FF0, 0xE1010)))
# 表の Cf の部分が当てる Unicode の版（動いている Python の unicodedata。行の subTest と失敗の文に記録する）
UNICODE_VERSION = unicodedata.unidata_version
KEPT_BY_SCRUB = ("\t", "\n", "\r")
REPLACED = chr(0xFFFD)


def surrogate(code):
    return 0xD800 <= code <= 0xDFFF


class Table(unittest.TestCase):
    def test_ranges_are_the_old_mask_list_and_the_ignorables(self):
        # 前の report/mask の一覧はそのまま残り（緩めない）、LD-110 の (5) の範囲が後ろに足される
        self.assertEqual(hiddenchars.RANGES, OLD_MASK_RANGES + IGNORABLE_RANGES)
        self.assertEqual(hiddenchars.CATEGORY, "Cf")

    def test_unicode_version_is_recorded(self):
        # Cf の部分は動いている Python の Unicode の版で決まる（最低の 3.9 は 13.0.0）。版を記録し、最低の版より古くないことを見る
        major, minor = (int(part) for part in UNICODE_VERSION.split(".")[:2])
        self.assertGreaterEqual((major, minor), (13, 0), "unicodedata.unidata_version=" + UNICODE_VERSION)

    def test_every_format_character_is_hidden(self):
        for code in range(0x110000):
            if surrogate(code):
                continue
            ch = chr(code)
            if unicodedata.category(ch) == "Cf":
                self.assertTrue(hiddenchars.is_hidden(ch), hex(code) + " unicode=" + UNICODE_VERSION)

    def test_rows(self):
        for code in (0x00AD, 0x0600, 0x061C, 0x200B, 0x202E, 0x2065, 0x206A, 0x206F, 0xFEFF, 0xFFF9, 0x110BD, 0x1D173, 0xE0001,
                     0xE0041, 0x034F, 0x3164, 0x0000, 0x007F, 0x009F,
                     # LD-110 の (5): 異体字セレクタ・Mongolian の自由異体字セレクタ・既定で無視される未割り当ての範囲の端
                     0xFE00, 0xFE0F, 0xE0100, 0xE01EF, 0x180B, 0x180D, 0x180F, 0xFFF0, 0xFFF8, 0xE0080, 0xE0FFF):
            with self.subTest(hidden=hex(code), unicode=UNICODE_VERSION):
                self.assertTrue(hiddenchars.is_hidden(chr(code)))
                self.assertTrue(hiddenchars.has_hidden("a" + chr(code) + "b"))
        # 範囲のすぐ外（Mongolian の記号と数字・縦書きの句読点・半角の形の後ろの未割り当て・タグの面の範囲の後ろ）は当てない
        for text in ("\t", "\n", "\r", " ", chr(0x3000), chr(0x00A0), chr(0xFFFC), chr(0xFFFD), "機能", "a",
                     chr(0x180A), chr(0x1810), chr(0xFE10), chr(0xFFEF), chr(0xE1000)):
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
            with self.subTest(code=hex(code), unicode=UNICODE_VERSION):
                control = unicodedata.category(ch) in ("Cc", "Zl", "Zp")
                self.assertEqual(git_ro.has_control_characters(ch), hidden or control)
                self.assertEqual(tree_guard._shown(ch) != ch, git_ro.has_control_characters(ch))
                if git_ro.has_control_characters(ch):
                    self.assertEqual(tree_guard._shown(ch), REPLACED)
                if ch not in KEPT_BY_SCRUB:
                    self.assertEqual(mask.scrub(ch) != ch, hidden)
                    if hidden:
                        self.assertEqual(mask.scrub(ch), "［U+%04X］" % code)

    def test_ld110_ignorables_are_hit_by_all_three(self):
        # LD-110 の (5)（I-16）: 足した範囲の両端の文字を、リモートの値の判定（has_control_characters）・B06 と B30 の表示
        # （_shown）・報告書の印（scrub）がそろって当てる（絵文字の後ろの異体字セレクタの並びなども表示と判定を通らない）
        for low, high in IGNORABLE_RANGES:
            for code in (low, high):
                ch = chr(code)
                with self.subTest(code=hex(code), unicode=UNICODE_VERSION):
                    self.assertTrue(git_ro.has_control_characters("a" + ch))
                    self.assertEqual(tree_guard._shown("a" + ch + "b"), "a" + REPLACED + "b")
                    self.assertEqual(mask.scrub("a" + ch + "b"), "a［U+%04X］b" % code)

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
