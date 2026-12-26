"""references の行数の上限の lint の試験（LD-52・extension-toolkit の conventions-general の 8 節・13.3。checks/distribution.py の
check_line_limit）。

表の行: プラグインとスキルの references の md・JSON は 300 行以内（N と N+1・末尾の改行の有無）。scripts/ の下は文書（md）だけを見て、
コードと試験のデータ（試験の表・ベンチのラベルの JSON）と SKILL.md（200 行は extension-review の自動検査が見る）は対象外。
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

LIMIT = distribution.LINE_LIMIT


def lines(count, newline=True):
    text = "\n".join("行 %d" % number for number in range(1, count + 1))
    return text + ("\n" if newline else "")


ROWS = (
    ("ll-001", {"references/x.md": lines(LIMIT)}, []),
    ("ll-002", {"references/x.md": lines(LIMIT + 1)}, ["lines.limit"]),
    ("ll-003", {"skills/s/references/y.json": lines(LIMIT + 1)}, ["lines.limit"]),
    ("ll-004", {ls.SCRIPTS + "tests/tables/t.json": lines(LIMIT + 100)}, []),
    ("ll-005", {"skills/s/SKILL.md": lines(LIMIT + 1)}, []),
    ("ll-006", {ls.SCRIPTS + "core/x.py": lines(LIMIT + 100)}, []),
    ("ll-007", {"references/x.md": lines(LIMIT + 1, newline=False)}, ["lines.limit"]),
    ("ll-008", {"references/x.md": lines(LIMIT, newline=False)}, []),
    ("ll-009", {ls.SCRIPTS + "CLAUDE.md": lines(LIMIT + 1)}, ["lines.limit"]),
    ("ll-011", {ls.SCRIPTS + "tests/bench/labels.json": lines(LIMIT + 100)}, []),
    ("ll-012", {ls.SCRIPTS + "tests/bench/README.md": lines(LIMIT + 1)}, ["lines.limit"]),
    ("ll-010", {"references/knowledge/README.md": lines(LIMIT + 1)}, ["lines.limit"]),
)


class ReferencesLineLimit(unittest.TestCase):
    def test_ld52_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(distribution.check_line_limit(root)), sorted(expect))

    def test_ld52_distribution(self):
        self.assertEqual(ls.render(distribution.check_line_limit()), "")


if __name__ == "__main__":
    unittest.main()
