"""理由コードの正本の lint の試験（AC-24 (d)・08-impl-contracts の 6.1・6.4。checks/reason_codes.py の check）。

表の行: 配布物の大文字の符号が理由コードの一覧の中にあること。scripts の識別子・*.sh の変数・*.mjs の識別子・NON_REASON の名前（環境変数
など）は理由コードではないので当たらない（*.mjs の引用符の中の符号は当たる）。試験のファイル（一覧の外のコードを拒む試験）と、共有の部品と、
小文字のフックの符号は対象外。一覧が無ければ失敗。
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
from checks import reason_codes  # noqa: E402

S = ls.SCRIPTS
BOOK = {reason_codes.BOOK: json.dumps({"items": [{"code": "OUT_OF_SCOPE"}, {"code": "NOT_APPROVED"}]})}


def tree(files, book=True):
    merged = dict(BOOK) if book else {}
    merged.update(files)
    return merged


ROWS = (
    ("rc-001", tree({"skills/s/SKILL.md": "範囲外は OUT_OF_SCOPE で止まる。\n"}), []),
    ("rc-002", tree({"skills/s/SKILL.md": "範囲外は OUT_OF_SCOPE_DEST で止まる。\n"}), ["reason.unknown"]),
    ("rc-003", tree({S + "core/x.py": ls.py("CODE_THING = 'NOT_APPROVED'\n# CODE_THING を返す\n"),
                     "references/x.md": "CODE_THING の値\n"}), []),
    ("rc-004", tree({S + "core/x.py": ls.py("CODE = 'SCOPE_MISSING'\n")}), ["reason.unknown"]),
    ("rc-005", tree({S + "tests/test_x.py": ls.py("CODE = 'NO_SUCH_CODE'\n")}), []),
    ("rc-006", tree({"references/x.md": "CLAUDE_PLUGIN_ROOT と BASH_ENV と GITHUB_TOKEN\n"}), []),
    ("rc-007", tree({S + "run/x.sh": "#!/usr/bin/env bash\nMY_LIMIT_SEC=10\necho \"$MY_LIMIT_SEC\"\n",
                     "references/x.md": "MY_LIMIT_SEC で待つ\n"}), []),
    ("rc-008", tree({"references/x.md": "OUT_OF_SCOPE\n"}, book=False), ["reason.book"]),
    ("rc-009", tree({"references/x.md": "deny.not_allowed と allow.fast\n"}), []),
    ("rc-010", tree({"references/x.md": "OLD_NAME_A\nOLD_NAME_A\nOLD_NAME_A\n"}), ["reason.unknown"]),
    ("rc-011", tree({"skills/s/evals/case-01_x.md": "NOT_APPROVED と CONSENT_GONE\n"}), ["reason.unknown"]),
    # Node.js のファイルの識別子は通し、引用符の中の符号は理由コードの値になり得るので見る
    ("rc-012", tree({S + "hooks/guard.mjs": "const MAX_BYTES = 4096 // MAX_BYTES まで読む\nprocess.stdout.write(`${MAX_BYTES}`)\n",
                     "references/x.md": "MAX_BYTES まで\n"}), []),
    ("rc-013", tree({S + "hooks/guard.mjs": "const code = 'NO_SUCH_CODE'\n"}), ["reason.unknown"]),
    ("rc-014", tree({S + "_shared/launch/launch.sh": "#!/bin/bash\nfinish KIND_UNKNOWN_X\n"}), []),
)


class ReasonCodeBook(unittest.TestCase):
    def test_ac24_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(reason_codes.check(root)), sorted(expect))

    def test_ac24_grouped_count(self):
        # 同じファイルの同じ符号は 1 件にまとめ、最初の行と数を出す
        with ls.Tree(tree({"references/x.md": "a\nOLD_NAME_A\nOLD_NAME_A\n"})) as root:
            found = reason_codes.check(root)
        self.assertEqual([(item.path, item.line) for item in found], [("references/x.md", 2)])
        self.assertIn("2 箇所", found[0].detail)

    def test_ac24_distribution(self):
        self.assertEqual(ls.render(reason_codes.check()), "")


if __name__ == "__main__":
    unittest.main()
