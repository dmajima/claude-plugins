"""同梱しない形式の lint の試験（AC-33・AC-41・付録 B の 9.3 の 1・9.4。checks/distribution.py の check_bundle）。

表の行: PDF・Office 文書・画像・フォント・圧縮・データとキャッシュ・実行形式を拡張子と先頭のバイト列で見つけ、UTF-8 でないファイルと
OS の付帯ファイルも違反にする。__pycache__ のフォルダは配布物の列挙から除く。印字できる ASCII だけの署名は UTF-8 のテキストでは見ない。
リンク（シンボリックリンク・junction）は辿らずに違反にする（作れない環境では「未実施」）。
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
from checks import distribution  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
ZIP = b"PK\x03\x04" + b"\x14\x00" * 4
ROWS = (
    ("b-001", {"references/x.md": "本文\n"}, []),
    ("b-002", {"references/x.pdf": b"%PDF-1.4\n"}, ["bundle.extension"]),
    ("b-003", {"references/x.txt": PNG}, ["bundle.signature"]),
    ("b-004", {"references/cache.bin": b"\x00\x01"}, ["bundle.extension"]),
    ("b-005", {"references/x.md": "日本語".encode("cp932")}, ["bundle.not_utf8"]),
    ("b-006", {"references/.DS_Store": b"\x00\x00\x00\x01Bud1"}, ["bundle.name"]),
    ("b-007", {"references/y.docx": ZIP}, ["bundle.extension"]),
    ("b-008", {"references/font.woff2": b"wOF2"}, ["bundle.extension"]),
    ("b-009", {"references/data.json": ZIP}, ["bundle.signature"]),
    ("b-010", {"references/scripts/core/__pycache__/x.cpython-314.pyc": b"\x00\x01"}, []),
    ("b-011", {"references/x.md": "MZ で始まる文\n"}, []),
    ("b-012", {"references/sheet.xlsx": ZIP}, ["bundle.extension"]),
    ("b-013", {"references/x.py": b"\xef\xbb\xbfprint(1)\n"}, []),
)


class BundledFormats(unittest.TestCase):
    def test_ac33_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(distribution.check_bundle(root)), sorted(expect))

    def test_ac33_link(self):
        with ls.Tree({"references/x.md": "本文\n"}) as root:
            try:
                os.symlink(os.path.join(root, "references", "x.md"), os.path.join(root, "references", "link.md"))
            except (OSError, NotImplementedError, AttributeError):
                self.skipTest("環境: シンボリックリンクを作れない（Windows の権限。Linux の selftest で確かめる）")
            self.assertEqual(ls.rules(distribution.check_bundle(root)), ["bundle.link"])

    def test_ac33_distribution(self):
        self.assertEqual(ls.render(distribution.check_bundle()), "")


if __name__ == "__main__":
    unittest.main()
