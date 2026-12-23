"""検査文字列の引用の lint の試験（AC-33・付録 B の 9.3 の 3・provenance.md の 6 章。checks/classc.py の check_teststrings）。

表の行: 中立の文字列から実行時に作った試験用のハッシュ一覧（長さ<TAB>SHA-256）で、NFKC・空白（改行・全角の空白を含む）の除去・
ASCII でないファイル（文字の位置からバイトの位置への表を使う段）・複数の長さで一致を見つけ、違反に元の行番号を出すこと。
一覧が無い・空・形が違う・件数が注記と台帳と合わないときは失敗（fail-closed）。検査文字列の平文は使わず、違反にも出さない。
実物: プラグインの配布物と一覧（21 件）で違反 0 件。窓の数に比例して重い（classc.py の冒頭の実測を参照）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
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

MARK = "zq7-neutral/marker"
SECOND = "neutral" + "_" + "probe" + "=" + "42"


def line_of(text):
    normalized = classc.normalize_teststring_text(text)
    return "%d\t%s" % (len(normalized), hashlib.sha256(normalized.encode("utf-8")).hexdigest())


def listing(lines, count=None):
    count = len(lines) if count is None else count
    return "# bb.ipa-teststrings/1\n# status=生成済み count=%d\n%s\n" % (count, "\n".join(lines))


def tree(doc, lines=None, count=None, ledger_count=None, with_list=True, rel="references/x.md"):
    lines = [line_of(MARK)] if lines is None else list(lines)
    files = {classc.PROVENANCE: json.dumps({"hash_lists": {"ipa_teststrings": {"count": len(lines) if ledger_count is None else ledger_count}}}),
             rel: doc}
    if with_list:
        files[classc.TESTSTRINGS] = listing(lines, count)
    return files


def spaced(text):
    """一文字ごとに空白・改行・全角の空白を挟み、英字を全角にする（NFKC と空白の除去で元に戻る）"""
    out = []
    for index, char in enumerate(text):
        if "a" <= char <= "z":
            char = chr(ord(char) - ord("a") + 0xFF41)
        out.append(char + (" ", "\n", "　", "\t")[index % 4])
    return "".join(out)


ROWS = (
    ("ts-001", tree("前 " + MARK + " 後\n"), ["teststrings.quote"]),
    ("ts-002", tree("前\n" + spaced(MARK) + "後\n"), ["teststrings.quote"]),
    ("ts-003", tree("関係のない本文\n"), []),
    ("ts-004", tree("本文\n", with_list=False), ["teststrings.list"]),
    ("ts-005", tree("本文\n", lines=(), count=0, ledger_count=0), ["teststrings.list"]),
    ("ts-006", tree("本文\n", count=3), ["teststrings.list"]),
    ("ts-007", tree("本文\n", lines=(line_of(MARK), "x\tyz"), count=1, ledger_count=1), ["teststrings.list"]),
    ("ts-008", tree("日本語の文の中に" + MARK + "がある\n"), ["teststrings.quote"]),
    ("ts-009", tree("前 " + SECOND + "\n", lines=(line_of(MARK), line_of(SECOND))), ["teststrings.quote"]),
    ("ts-010", tree("前 " + MARK[:-1] + "\n"), []),
    ("ts-011", tree(MARK + "\n", rel=ls.SCRIPTS + "tests/tables/x.json"), ["teststrings.quote"]),
)


class TestStrings(unittest.TestCase):
    def test_ac33_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(classc.check_teststrings(root)), sorted(expect))

    def test_ac33_reports_line_not_text(self):
        with ls.Tree(tree("一\n二\n三 " + MARK + "\n")) as root:
            found = classc.check_teststrings(root)
        self.assertEqual([(item.path, item.line) for item in found], [("references/x.md", 3)])
        self.assertNotIn(MARK, found[0].detail)

    def test_ac33_distribution(self):
        self.assertEqual(ls.render(classc.check_teststrings()), "")


if __name__ == "__main__":
    unittest.main()
