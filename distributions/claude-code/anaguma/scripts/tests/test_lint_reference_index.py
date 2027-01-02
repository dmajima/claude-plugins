"""references の直下のフォルダと scripts/ の索引の lint の試験（checks/reference_index.py の check）。

表の行: fixture の scripts/ で、CLAUDE.md が無い（ri-002）・「目的」「利用ルール」「ファイル一覧」の節が無いか空
（ri-005〜ri-007）・子孫のファイルの相対パスが表の行に無い（ri-003・長いパスの一部だけ ri-008・表の外の文だけ ri-011）・パスの行に用途の
セルが無い（ri-004）を違反にする。数えないもの: フォルダの中の README.md と CLAUDE.md（ri-009。雛形のフォルダの中のものは数える ri-010）・
references の直下のファイル（ri-012）・共有の部品（ri-014）。「./」を付けたパスも通す（ri-013）。references の直下のフォルダにも同じ決まりを
当てる（ri-015〜ri-017）。
実物: 配布物の references の直下のすべてのフォルダと scripts/ で違反 0 件（extension-toolkit の自動の検査の索引の照らし方と同じ）。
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
from checks import reference_index  # noqa: E402

PURPOSE = "## 目的\n\n実行のスクリプトを置く。\n\n"
RULES = "## 利用ルール\n\n1. 実行時に書き換えない\n\n"
LIST_HEAD = "## ファイル一覧\n\n| ファイル | 用途 |\n|---|---|\n"
ROWS_GOOD = "| `a.py` | 判定の部品 |\n| `tests/test_a.py`・`tests/tables/t.json` | a の試験と表 |\n"


def index(purpose=PURPOSE, rules=RULES, head=LIST_HEAD, rows=ROWS_GOOD, tail=""):
    return "# scripts/\n\n" + purpose + rules + head + rows + "\n" + tail


def tree(text=None, extra=None, drop=()):
    files = {
        "scripts/a.py": "x = 1\n",
        "scripts/tests/test_a.py": "x = 1\n",
        "scripts/tests/tables/t.json": "{}\n",
    }
    if text is not None:
        files["scripts/CLAUDE.md"] = text
    files.update(extra or {})
    for rel in drop:
        files.pop(rel)
    return files


ROWS = (
    ("ri-001", tree(index()), []),
    ("ri-002", tree(None), ["index.missing"]),
    ("ri-003", tree(index(rows="| `a.py` | 判定の部品 |\n| `tests/test_a.py` | a の試験 |\n")), ["index.path"]),
    ("ri-004", tree(index(rows=ROWS_GOOD + "| `tests/tables/t.json` | |\n").replace("・`tests/tables/t.json`", "")),
     ["index.purpose"]),
    ("ri-005", tree(index(purpose="")), ["index.section"]),
    ("ri-006", tree(index(rules="## 利用ルール\n\n")), ["index.section"]),
    ("ri-007", tree(index(head="## 一覧\n\n| ファイル | 用途 |\n|---|---|\n")), ["index.section"]),
    # 長いパスの一部（sub/a.py の a.py）は、a.py の行に数えない
    ("ri-008", tree(index(rows=ROWS_GOOD.replace("`a.py`", "`sub/a.py`"))), ["index.path"]),
    # フォルダの中の README.md と CLAUDE.md は数えない（雛形のフォルダの中のものは成果物の例として数える）
    ("ri-009", tree(index(), extra={"scripts/tests/README.md": "x\n", "scripts/checks/CLAUDE.md": "x\n"}), []),
    ("ri-010", tree(index(), extra={"scripts/templates/md/README.md": "x\n"}), ["index.path"]),
    # 表の行（「|」を含む行）の外の文に書いたパスは数えない
    ("ri-011", tree(index(rows=ROWS_GOOD.replace("| `a.py` | 判定の部品 |\n", ""), tail="判定の部品は `a.py` にある。\n")), ["index.path"]),
    # references の直下のファイルは、どのフォルダの索引にも載せない
    ("ri-012", tree(index(), extra={"references/top.md": "x\n"}), []),
    ("ri-013", tree(index(rows=ROWS_GOOD.replace("`a.py`", "`./a.py`"))), []),
    # 共有の部品（scripts/_shared/）は、外で保守するので数えない
    ("ri-014", tree(index(), extra={"scripts/_shared/launch/launch.sh": "x\n"}), []),
    # references の直下のフォルダごとに、そのフォルダの CLAUDE.md を見る
    ("ri-015", tree(index(), extra={"references/safety/rules.md": "x\n"}), ["index.missing"]),
    ("ri-016", tree(index(), extra={"references/safety/rules.md": "x\n",
                                    "references/safety/CLAUDE.md": index(rows="| `rules.md` | 規則 |\n")}), []),
    ("ri-017", tree(index(), extra={"references/safety/rules.md": "x\n", "references/safety/sub/more.md": "x\n",
                                    "references/safety/CLAUDE.md": index(rows="| `rules.md` | 規則 |\n")}), ["index.path"]),
)


class ReferenceIndex(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = reference_index.check(root)
                    self.assertEqual(ls.rules(found), sorted(expect), ls.render(found))

    def test_distribution(self):
        self.assertEqual(ls.render(reference_index.check()), "")


if __name__ == "__main__":
    unittest.main()
