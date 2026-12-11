"""引用の上限の lint の試験（AC-33・付録 B の 9.3 の 3・4。checks/provenance.py の check_quotes）。

表の行: 引用符で囲み直後に出典を付けた引用は 1 箇所 100 字以内・1 ファイル 5 箇所以内。台帳の ipa.files（IPA 由来のファイル）は
AI の要約の注記を持ち、「」の中が 100 字を超えない。コードの中の引用符は数えない。ipa.files が無ければ失敗。
実物: プラグインの配布物で違反 0 件。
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
from checks import provenance  # noqa: E402

IPA = "references/knowledge/ipa.md"
NOTICE = "IPA 由来の記述は、" + provenance.AI_NOTICE + "したもので、正確でない場合があります。\n"


def tree(files, ipa_files=(IPA,)):
    merged = {provenance.LEDGER: json.dumps({"ipa": {"files": list(ipa_files)}}, ensure_ascii=False), IPA: NOTICE}
    merged.update(files)
    return merged


def quote(length):
    return "「" + "引" * length + "」（出典: IPA 資料 1.1）"


ROWS = (
    ("q-001", tree({IPA: NOTICE + quote(10) + "\n"}), []),
    ("q-002", tree({IPA: NOTICE + quote(101) + "\n"}), ["provenance.quote"]),
    ("q-003", tree({"references/x.md": "\n".join(quote(5) for _ in range(6)) + "\n"}), ["provenance.quote"]),
    ("q-004", tree({IPA: "注記なし\n"}), ["provenance.notice"]),
    ("q-005", tree({IPA: NOTICE + "「" + "語" * 101 + "」\n"}), ["provenance.quote"]),
    ("q-006", tree({"references/y.md": "「" + "題" * 120 + "」\n"}), []),
    ("q-007", tree({}, ipa_files=()), ["provenance.notice"]),
    ("q-008", tree({"references/x.md": "“" + "e" * 101 + "”（出典: X）\n"}), ["provenance.quote"]),
    ("q-009", tree({"references/x.md": "`" + quote(101) + "`\n"}), []),
    ("q-010", tree({"references/x.md": "\n".join(quote(5) for _ in range(5)) + "\n"}), []),
    ("q-011", tree({IPA: NOTICE + quote(100) + "\n"}), []),
    ("q-012", tree({}, ipa_files=(IPA, "references/knowledge/missing.md")), ["provenance.notice"]),
)


class QuoteLimits(unittest.TestCase):
    def test_ac33_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(provenance.check_quotes(root)), sorted(expect))

    def test_ac33_distribution(self):
        self.assertEqual(ls.render(provenance.check_quotes()), "")


if __name__ == "__main__":
    unittest.main()
