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
# Unicode 13.0（3.9 の unicodedata）の後に Cf に入った符号位置（14.0 の U+0890〜U+0891・15.0 の U+13439〜U+1343F）。
# 3.9.8（13.0.0）と 3.14.4（16.0.0）の全符号位置の比べで、Cf の違いはこの 9 個だけ（Zs・Zl・Zp・Cc・isspace は同じ）
CF_ADDED_RANGES = ((0x0890, 0x0891), (0x13439, 0x1343F))
CF_ADDED_CODES = [code for low, high in CF_ADDED_RANGES for code in range(low, high + 1)]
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
        # 前の report/mask の一覧はそのまま残り（緩めない）、LD-110 の (5) の範囲と、Unicode 13.0 の後の Cf が後ろに足される
        self.assertEqual(hiddenchars.RANGES, OLD_MASK_RANGES + IGNORABLE_RANGES + CF_ADDED_RANGES)
        self.assertEqual(hiddenchars.CF_ADDED, CF_ADDED_RANGES)
        self.assertEqual(hiddenchars.CATEGORY, "Cf")

    def test_format_added_after_unicode_13_is_hit_on_every_version(self):
        # 3.9 では未割り当て（Cn）で Cf の判定を通っていた 9 個を、版によらず隠し文字と書式の文字として当てる
        for code in CF_ADDED_CODES:
            ch = chr(code)
            with self.subTest(code=hex(code), unicode=UNICODE_VERSION):
                self.assertTrue(hiddenchars.is_hidden(ch))
                self.assertTrue(hiddenchars.is_format(ch))
                self.assertTrue(git_ro.has_control_characters("a" + ch))
                self.assertEqual(tree_guard._shown("a" + ch + "b"), "a" + REPLACED + "b")
                self.assertEqual(mask.scrub("a" + ch + "b"), "a［U+%04X］b" % code)
                if unicodedata.category(ch) != "Cf":
                    # Cf に入っていない古い版（3.9・3.10 は 13.0、3.11 は 14.0 で U+13439〜U+1343F が未割り当て）
                    self.assertEqual(unicodedata.category(ch), "Cn")
        # 範囲のすぐ外は当てない（U+088F・U+0892 は 3.14 でも Cf でない。U+13438 は 12.0 からの Cf で、範囲の外でも当たる）
        for code in (0x088F, 0x0892, 0x13440):
            with self.subTest(outside=hex(code)):
                self.assertEqual(hiddenchars.is_format(chr(code)), unicodedata.category(chr(code)) == "Cf")

    def test_is_format_is_cf_on_unicode_15_and_later(self):
        # 15.0 からの版（3.12 から。3.14 は 16.0）では、足した範囲はすべて Cf で、is_format は Cf の判定と同じ（3.14 の結果を変えない）
        major, minor = (int(part) for part in UNICODE_VERSION.split(".")[:2])
        if (major, minor) < (15, 0):
            self.skipTest("環境: Unicode %s の unicodedata では、足した範囲が Cf に入っていない（3.14 の結果との一致は 15.0 からの版で確かめる）"
                          % UNICODE_VERSION)
        for code in CF_ADDED_CODES:
            with self.subTest(code=hex(code)):
                self.assertEqual(unicodedata.category(chr(code)), "Cf")
        for code in range(0x110000):
            if surrogate(code):
                continue
            ch = chr(code)
            if hiddenchars.is_format(ch) != (unicodedata.category(ch) == "Cf"):
                self.fail("is_format が Cf の判定と違う: %s unicode=%s" % (hex(code), UNICODE_VERSION))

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
                self.assertTrue(hiddenchars.is_format(ch), hex(code) + " unicode=" + UNICODE_VERSION)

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


class FormatCharacterUsers(unittest.TestCase):
    """書式の文字（Cf）を見る呼び手（宛先の URL・B04 の引数と対象のパス・承諾の記録の値・版の取り方の登録・入れ子の .git の名前の
    照合）が、Python の版によらず hiddenchars.is_format で当てる（3.9 で未割り当ての 9 個も、3.14 と同じに止める）"""

    def test_added_codes_stop_on_every_version(self):
        from core import gitprobe, netpolicy
        from scope import args, ask, consent

        for code in CF_ADDED_CODES:
            ch = chr(code)
            with self.subTest(code=hex(code), unicode=UNICODE_VERSION):
                self.assertTrue(args._bad_char(ch))
                with self.assertRaises(args.ArgProblem) as caught:
                    args.split_args("target=a" + ch)
                self.assertEqual(caught.exception.problem, "control")
                with self.assertRaises(args.ArgProblem) as caught:
                    args.resolve_path("a" + ch, os.getcwd())
                self.assertEqual(caught.exception.problem, "target_chars")
                self.assertEqual(consent.value_problem("example-customer" + ch), "control")
                self.assertTrue(gitprobe.dot_git_name(".git" + ch))
                self.assertTrue(gitprobe.ignore_file_name(ch + ".gitignore"))
                self.assertEqual(netpolicy._bad_char(ch), "control")
                self.assertEqual(ask.version_source_problem({"kind": "path", "name": "/v", "pattern": "v" + ch + "([0-9]+)"}),
                                 "pattern_chars")

    def test_users_hit_every_format_character(self):
        # 確かめる符号位置で、is_format に当たる文字は、どの呼び手でも当たる（版の違いで通る文字を作らない）
        from core import gitprobe, netpolicy
        from scope import args, consent

        hit = 0
        for code in SAMPLES + CF_ADDED_CODES:
            ch = chr(code)
            if surrogate(code) or not hiddenchars.is_format(ch):
                continue
            hit += 1
            with self.subTest(code=hex(code), unicode=UNICODE_VERSION):
                self.assertTrue(args._bad_char(ch))
                self.assertTrue(consent._has_control(ch))
                self.assertTrue(gitprobe.dot_git_name(".git" + ch))
                self.assertEqual(netpolicy._bad_char(ch), "control")
        self.assertGreater(hit, 100)
        # 書式の文字でない文字は、名前の照合で除かない（.git の綴りの違いは当てない）
        self.assertFalse(gitprobe.dot_git_name(".git" + chr(0x0892)))
        self.assertFalse(gitprobe.dot_git_name(".gi" + chr(0x0890) + "x"))


if __name__ == "__main__":
    unittest.main()
