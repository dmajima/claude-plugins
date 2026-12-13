# 版の取り方の正規表現を送信路が使うかの判定（probe_net.safe_version_pattern。LD-75 の (3)・LD-70）
# - Python の版で受け方の違う書き方（core/userregex）は、送信路と登録（scope/ask.py）の両方がコンパイルの前に断る
# - コンパイルで re.error のほか OverflowError（繰り返しの数が大きすぎる）・RecursionError（入れ子が深すぎる）が出る入力も、
#   例外を外へ出さずに使えない取り方（None）として扱い、version_of は識別子なし（None）を返す
# - RecursionError は 512 文字以内の入力では既定の再帰の上限に届かないので、試験の中だけ上限を一時的に下げて起こす
# - 通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import types
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import netpolicy, userregex  # noqa: E402
from probe import breaker, probe_net  # noqa: E402
from scope import ask  # noqa: E402

OVERFLOW = ("a{99999999999}", "v{4294967296}")
NESTED = "(" * 200 + ")" * 200  # 400 文字（512 文字以内・量指定なし・繰り返しのかかった組なし）
RECURSION_MARGIN = 120  # 呼び出しの側の数段は通り、200 段の入れ子の構文解析（1 段に 2 フレーム以上）は通らない余裕


def _depth():
    frame, count = sys._getframe(), 0
    while frame is not None:
        count += 1
        frame = frame.f_back
    return count


def with_low_recursion_limit(func, *args):
    """再帰の上限を今の深さ + RECURSION_MARGIN に下げて func を呼ぶ（正規表現の cache を前後で空にする）"""
    old = sys.getrecursionlimit()
    re.purge()
    sys.setrecursionlimit(_depth() + RECURSION_MARGIN)
    try:
        return func(*args)
    finally:
        sys.setrecursionlimit(old)
        re.purge()


def env_with_pattern(pattern):
    env = lib.env_doc("staging_yes", lib.NOW.date())
    env["version_source"] = {"kind": "header", "name": "x-app-version", "pattern": pattern}
    return env


class SafeVersionPattern(unittest.TestCase):
    def test_ld75_compile_exceptions_unusable(self):
        for pattern in OVERFLOW:
            with self.subTest(pattern=pattern):
                # 前提: この Python で re.compile が OverflowError を出す（例外の経路を通っていることの確かめ）
                with self.assertRaises(OverflowError):
                    re.compile(pattern)
                self.assertIsNone(probe_net.safe_version_pattern(pattern))
                # 登録の側（scope/ask.py）は同じ入力を先に断る（範囲の記録から送信路まで届かない）
                self.assertEqual(ask.version_source_problem(env_with_pattern(pattern)["version_source"]), "pattern_syntax")
        with self.subTest(pattern="nested"):
            with self.assertRaises(RecursionError):
                with_low_recursion_limit(re.compile, NESTED)
            self.assertIsNone(with_low_recursion_limit(probe_net.safe_version_pattern, NESTED))
            # 既定の上限では同じ入力をコンパイルできる（上限を下げたときだけの例外であること）
            self.assertIsNotNone(probe_net.safe_version_pattern(NESTED))

    def test_ld75_version_of_without_identifier(self):
        for pattern in OVERFLOW:
            with self.subTest(pattern=pattern):
                env = env_with_pattern(pattern)
                target = netpolicy.parse_url(env["base_urls"][0])
                hmap = breaker.header_map([("X-App-Version", "1a2b3c4d")])
                self.assertIsNone(probe_net.version_of(env, types.SimpleNamespace(body=b""), hmap, target))
        env = env_with_pattern(NESTED)
        target = netpolicy.parse_url(env["base_urls"][0])
        hmap = breaker.header_map([("X-App-Version", "1a2b3c4d")])
        self.assertIsNone(with_low_recursion_limit(probe_net.version_of, env, types.SimpleNamespace(body=b""), hmap, target))
        # 使える取り方なら、同じ応答から識別子を取り出す（対照）
        env = env_with_pattern("^([0-9a-f]{7,40})$")
        self.assertEqual(probe_net.version_of(env, types.SimpleNamespace(body=b""), hmap, target), "1a2b3c4d")

    def test_ld75_other_rules_unchanged(self):
        self.assertIsNotNone(probe_net.safe_version_pattern("^v?([0-9a-f]{7,40})"))
        cases = (
            ("閉じていない組", "([0-9]+"),
            ("幅の決まらない後読み", "(?<=v+)x"),
            ("繰り返しのかかった組", "(a+)+"),
            ("量指定 4 個", "a+b+c+d+"),
            ("空", ""),
            ("513 文字", "a" * 513),
            ("文字列でない", None),
        )
        for label, pattern in cases:
            with self.subTest(case=label):
                self.assertIsNone(probe_net.safe_version_pattern(pattern))


class VersionDependentSyntax(unittest.TestCase):
    """Python の版で受け方の違う書き方は、送信路と登録の両方が、版によらずコンパイルの前に断る（core/userregex の 1 つの判定）"""

    CASES = (
        ("v([0-9]++)", "possessive"), ("v([0-9]{1,3}+)", "possessive"), ("(?>v)([0-9]+)", "atomic"), ("v([0-9]+)\\z", "end_z"),
        ("v(?i)([0-9a-f]+)", "global_flag"), ("(?t)v([0-9]+)", "flag_letter"), ("(?x) v ([0-9]+)", "flag_letter"),
        ("(v)?(?(1)([0-9]+)|x)", "conditional"), ("(?(2)a|b)", "conditional"), ("v\\N{DIGIT ONE}", "named_char"),
        ("(?P<版>[0-9]+)", "group_name"),
    )

    def test_both_sides_refuse_on_every_version(self):
        for pattern, kind in self.CASES:
            with self.subTest(pattern=pattern, python="%d.%d" % sys.version_info[:2]):
                self.assertEqual(userregex.version_dependent(pattern), kind)
                self.assertIsNone(probe_net.safe_version_pattern(pattern))
                self.assertEqual(ask.version_source_problem(env_with_pattern(pattern)["version_source"]), "pattern_version")

    def test_version_of_without_identifier(self):
        # 3.14 で受ける書き方（所有の量指定）でも、送信路は識別子を取らない（3.9 の送信路と同じ結果）
        env = env_with_pattern("^([0-9a-f]++)$")
        target = netpolicy.parse_url(env["base_urls"][0])
        hmap = breaker.header_map([("X-App-Version", "1a2b3c4d")])
        self.assertIsNone(probe_net.version_of(env, types.SimpleNamespace(body=b""), hmap, target))

    def test_compile_runtime_error_is_unusable(self):
        # 3.9 の re.compile は、検出の外でも RuntimeError を出すことがある（無い組の番号の条件の組など）。送信路と登録はコンパイルの
        # 例外の型に RuntimeError も入れ、例外を外へ出さない
        original = re.compile
        source = env_with_pattern("v([0-9]+)")["version_source"]

        def failing(pattern, flags=0):
            if pattern == "v([0-9]+)":
                raise RuntimeError("invalid SRE code")
            return original(pattern, flags)

        re.compile = failing
        try:
            self.assertIsNone(probe_net.safe_version_pattern("v([0-9]+)"))
            self.assertEqual(ask.version_source_problem(source), "pattern_syntax")
        finally:
            re.compile = original


if __name__ == "__main__":
    unittest.main()
