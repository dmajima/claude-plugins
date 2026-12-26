"""利用者が書く正規表現の、Python の版で受け方か意味の違う書き方の検出（core/userregex.version_dependent）の試験。

- Detected: 版の違う書き方（所有の量指定・アトミックな組・\\z・先頭でない全体のフラグ・フラグの t と x と L・条件の組・\\N{…}・ASCII で
  ない組の名前・知らない拡張・閉じていないもの）を、文字クラスと注記の扱いを含めて見つける
- Portable: 見つけない式は、どの版でもコンパイルの成否が同じ（下の表の期待は 3.9.8 と 3.14.4 で同じ。成否を 1 つの表に書き、
  両方の版で回して確かめる）。3.9.8 と 3.14.4 で約 73 万の字句の並び（1〜3 個の全部と 4〜6 個の決まった並び）を比べた確かめでは、
  見つけない式でコンパイルの成否か search の結果が版で違うものは 0（作業の記録。この試験は代表の行だけを持つ）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest
import warnings

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import userregex  # noqa: E402

DETECTED = (
    # 所有の量指定（3.11 から。{} の量指定と、{} が文字のときの区別）
    ("a*+", "possessive"), ("a++", "possessive"), ("a?+", "possessive"), ("a{2}+", "possessive"), ("a{2,3}+", "possessive"),
    ("a{,}+", "possessive"), ("a{,3}+", "possessive"), ("(a)*+", "possessive"), ("a(?#c)*+", "possessive"), ("\\+++", "possessive"),
    # アトミックな組（3.11 から）・\\z（3.14 から）
    ("(?>a)", "atomic"), ("x(?>a|b)", "atomic"), ("a\\z", "end_z"), ("[\\z]a\\z", "end_z"),
    # 先頭でない全体のフラグ（3.11 から誤り。3.10 までは警告だけで式の全体に効く）
    ("x(?i)y", "global_flag"), ("a|(?i)b", "global_flag"), ("((?i)a)", "global_flag"), ("(?:(?i)a)", "global_flag"),
    ("^(?i)a", "global_flag"), ("(?=a)(?i)a", "global_flag"),
    # フラグの文字（t は 3.13 で無くなった。x は空白と注記の読み方を変える。L は文字列の式ではどの版も誤り）
    ("(?t)a", "flag_letter"), ("(?x)a b", "flag_letter"), ("(?ix:a)", "flag_letter"), ("(?-x:a)", "flag_letter"),
    ("(?L)a", "flag_letter"), ("(?i q)a", "flag_letter"), ("(?q)", "flag_letter"),
    # 条件の組（組の番号の読み方が版で違い、3.9 は無い組の番号で RuntimeError）
    ("(?(1)a|b)", "conditional"), ("(a)(?(1)b|c)", "conditional"), ("(?P<n>a)(?(n)b)", "conditional"),
    # 文字の名前と ASCII でない組の名前（Unicode の版で違う）
    ("\\N{DIGIT ONE}", "named_char"), ("[\\N{DIGIT ONE}]", "named_char"), ("(?P<名>a)", "group_name"),
    ("(?P<n>a)(?P=名)", "group_name"), ("(?P<1>a)", "group_name"), ("(?P<a b>a)", "group_name"),
    # 知らない拡張と閉じていないもの（どの版も誤り。形を確かめられないので断る）
    ("(?<n>a)", "extension"), ("(?P>n)", "extension"), ("(?", "extension"), ("(?&a)", "extension"),
    ("[a", "unterminated"), ("(?#c", "unterminated"), ("(?P<n", "unterminated"), ("(?P=n", "unterminated"), ("(?i", "unterminated"),
)

# 見つけない式と、どの版でも同じコンパイルの成否（True は成功）
PORTABLE = (
    ("(?i)v([0-9a-f]{7,40})", True), ("(?i)(?m)x", True), ("(?#c)(?i)x", True), ("(?i)|a", True), ("a{}+", True), ("[*+]+", True),
    ("a{,3}", True), ("a{2,}", True), ("a{,}", True), ("a{ 2}", True), ("a{x}+", True), ("[]a]", True), ("[^]a]", True),
    ("(?P<n>a)(?P=n)", True), ("(?u)v", True), ("(?a:x)y", True), ("(?-i:a)", True), ("(?i-s:a)", True), ("\\B", True),
    ("\\Z", True), ("\\++", True), ("a+?b", True), ("a??", True), ("a{2,3}?", True), ("(?=a)(?<=a)(?<!b)", True),
    ("[\\b]", True), ("\\x41\\u0041\\0", True), ("(?#a\\)b)c", True), ("(((((((((((a)))))))))))", True), ("(?P<_x1>a)", True),
    ("a*?+", False), ("a**", False), ("{2}", False), ("(?-i)a", False), ("(?<=a|bc)x", False), ("[a-\\d]", False),
    ("\\e", False), ("(", False), (")", False), ("(?P<n>a)(?P<n>b)", False), ("\\1(a)", False), ("a{4294967295}", False),
    ("a\\", False), ("(?au)a", False), ("[\\z]", False),
)
CAUGHT = (re.error, OverflowError, RecursionError, RuntimeError, ValueError)


def compiles(pattern):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            re.compile(pattern)
        except CAUGHT:
            return False
    return True


class Detected(unittest.TestCase):
    def test_rows(self):
        for pattern, kind in DETECTED:
            with self.subTest(pattern=pattern):
                self.assertEqual(userregex.version_dependent(pattern), kind)

    def test_non_string_is_left_to_the_caller(self):
        for value in (None, b"a*+", 5):
            with self.subTest(value=value):
                self.assertIsNone(userregex.version_dependent(value))


class Portable(unittest.TestCase):
    def test_same_outcome_on_every_version(self):
        for pattern, expected in PORTABLE:
            with self.subTest(pattern=pattern, python="%d.%d" % sys.version_info[:2]):
                self.assertIsNone(userregex.version_dependent(pattern))
                self.assertEqual(compiles(pattern), expected)

    def test_running_version_differs_only_where_detected(self):
        # 版の違う書き方の代表は、動いている版で受けても受けなくても検出する（3.9 は誤り、3.14 は受けるか、その逆）
        for pattern, label in (("a*+", "3.11 から受ける"), ("(?>a)", "3.11 から受ける"), ("a\\z", "3.14 から受ける"),
                               ("x(?i)y", "3.10 までは受ける"), ("(?t)a", "3.12 までは受ける")):
            with self.subTest(pattern=pattern, label=label):
                self.assertIsNotNone(userregex.version_dependent(pattern))
        if sys.version_info >= (3, 14):
            self.assertTrue(compiles("a*+") and compiles("(?>a)") and compiles("a\\z"))
            self.assertFalse(compiles("x(?i)y") or compiles("(?t)a"))
        elif sys.version_info < (3, 10):
            self.assertFalse(compiles("a*+") or compiles("(?>a)") or compiles("a\\z"))
            self.assertTrue(compiles("x(?i)y") and compiles("(?t)a"))


if __name__ == "__main__":
    unittest.main()
