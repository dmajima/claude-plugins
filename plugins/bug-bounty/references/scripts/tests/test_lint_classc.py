"""分類 C の n-gram の lint の試験（AC-41・SC-22・INV-25・provenance.md の 5 章。checks/classc.py の check_ngrams）。

表の行: 中立の 8 語から作った試験用のハッシュ一覧で、NFKC・大文字と小文字・改行をまたいだ一致を見つけ、URL の中の語と 7 語の
一致は当たらないこと。一覧が無い・空・形が違う・辞書順でない・件数が注記と台帳と合わないときは失敗（fail-closed）。
分類 C の平文は使わない（試験用の一覧は実行時に作る）。違反の内容に平文を出さない。
実物: プラグインの配布物と一覧（15,995 件）で違反 0 件。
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

# 実物の配布物への適用（2026-11-23 に報告した試験の表 2 ファイルの一致を LD-72 の (6) で言い換えた後に有効にした）
APPLY_TO_DISTRIBUTION = True

WORDS = ["quartz", "lantern", "meadow", "copper", "violet", "harbor", "ember", "willow"]
DIGEST = hashlib.sha256(" ".join(WORDS).encode("utf-8")).hexdigest()
OTHER = hashlib.sha256(b"zz").hexdigest()


def listing(hashes, count=None):
    count = len(hashes) if count is None else count
    return "# bb.classc-ngrams/1\n# generated=2026-11-23 count=%d per_line=64\n%s\n" % (count, " ".join(hashes))


def tree(doc, hashes=(DIGEST,), count=None, ledger_count=None, with_list=True):
    hashes = list(hashes)
    files = {classc.PROVENANCE: json.dumps({"hash_lists": {"classc": {"count": len(hashes) if ledger_count is None else ledger_count}}}),
             "references/x.md": doc}
    if with_list:
        files[classc.NGRAMS] = listing(hashes, count)
    return files


ROWS = (
    ("cc-001", tree("前置き " + " ".join(WORDS) + " 後\n"), ["classc.ngram"]),
    ("cc-002", tree("ＱＵＡＲＴＺ Lantern MEADOW copper violet harbor ember willow\n"), ["classc.ngram"]),
    ("cc-003", tree("quartz lantern meadow copper\nviolet harbor ember willow\n"), ["classc.ngram"]),
    ("cc-004", tree("https://example.invalid/" + "-".join(WORDS) + " の頁\n"), []),
    ("cc-005", tree(" ".join(WORDS[:7]) + "\n"), []),
    ("cc-006", tree("本文\n", with_list=False), ["classc.list"]),
    ("cc-007", tree("本文\n", hashes=(), count=0, ledger_count=0), ["classc.list"]),
    ("cc-008", tree("本文\n", ledger_count=2), ["classc.list"]),
    ("cc-009", tree("本文\n", hashes=(DIGEST, "XYZ"), count=1, ledger_count=1), ["classc.list"]),
    ("cc-010", tree("本文\n", hashes=sorted((DIGEST, OTHER), reverse=True)), ["classc.list"]),
    ("cc-011", tree("本文\n", count=5), ["classc.list"]),
)


class ClassCNgrams(unittest.TestCase):
    def test_ac41_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(classc.check_ngrams(root)), sorted(expect))

    def test_ac41_reports_place_not_text(self):
        with ls.Tree(tree("一行目\n二行目 " + " ".join(WORDS) + "\n")) as root:
            found = classc.check_ngrams(root)
        self.assertEqual([(item.path, item.line, item.rule) for item in found], [("references/x.md", 2, "classc.ngram")])
        for word in WORDS:
            self.assertNotIn(word, found[0].detail)

    def test_ac41_real_list_is_loaded(self):
        # 実物の一覧は空でなく、注記と台帳の件数（15,995）と一致する（fail-closed の前提）
        hashes, problems = classc.load_ngrams(ls.read_real(classc.NGRAMS).decode("utf-8"),
                                              ledger_count=json.loads(ls.read_real(classc.PROVENANCE).decode("utf-8"))["hash_lists"]["classc"]["count"])
        self.assertEqual(problems, [])
        self.assertEqual(len(hashes), 15995)

    if APPLY_TO_DISTRIBUTION:
        def test_ac41_distribution(self):
            self.assertEqual(ls.render(classc.check_ngrams()), "")


if __name__ == "__main__":
    unittest.main()
