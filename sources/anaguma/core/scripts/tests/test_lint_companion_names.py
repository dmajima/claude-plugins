"""ホストの補足の名前の閉包の lint の試験（checks/companion_names.py の check）。

表の行: スキルの本文が「ホストの補足の「名前」」で指す名前が、補足（references/host.md）の章の見出し（## 番号. 名前）か項目の定義
（「（本文の「名前」）」）にある（無ければ companion.name。cn-002・cn-004・小節の見出しだけ cn-009）。補足のファイルが無ければ
companion.missing（cn-005）。本文として見るのは SKILL.md とスキルの references の md（cn-006）で、スキルの README と evals は見ない（cn-007・
cn-008）。本文が名前を指さなければ、補足が無くても通す（cn-010）。
実物: 8 つのスキルの本文が指す名前が、どれも補足で解ける（違反 0 件）。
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
from checks import companion_names  # noqa: E402

HOST = ("# Claude Code での道具と作法\n\n## 1. シェルの道具\n\n- Bash と PowerShell\n\n## 2. packet の処理\n\n### 2.1 起動の形\n\n- x\n\n"
        "## 3. 面・権限・セッション\n\n- 許可されなかったときに出す 1 行（本文の「許可されなかったときの 1 行」）: 「x」\n")
BODY = "最初に読む。シェルはホストの補足の「シェルの道具」、packet はホストの補足の「packet の処理」、断られたらホストの補足の「許可されなかったときの 1 行」を出す。\n"


def tree(body=BODY, host=HOST, extra=None):
    files = {"skills/s/SKILL.md": "---\nname: s\n---\n" + body}
    if host is not None:
        files[companion_names.HOST] = host
    files.update(extra or {})
    return files


ROWS = (
    ("cn-001", tree(), []),
    ("cn-002", tree(body=BODY + "書き込みはホストの補足の「書き込みの道具」に従う。\n"), ["companion.name"]),
    ("cn-003", tree(host=HOST.replace("（本文の「許可されなかったときの 1 行」）", "")), ["companion.name"]),
    ("cn-004", tree(host=HOST.replace("## 2. packet の処理", "## 2. packet の扱い")), ["companion.name"]),
    ("cn-005", tree(host=None), ["companion.missing"]),
    ("cn-006", tree(body="x\n", extra={"skills/s/references/flow.md": "ホストの補足の「読み取りの道具」で読む。\n"}), ["companion.name"]),
    ("cn-007", tree(extra={"skills/s/README.md": "ホストの補足の「読み取りの道具」\n"}), []),
    ("cn-008", tree(extra={"skills/s/evals/case-01_x.md": "ホストの補足の「読み取りの道具」\n"}), []),
    # 小節（### の見出し）の名前は章の名前に数えない（本文は章か定義した項目を指す）
    ("cn-009", tree(body=BODY + "起動はホストの補足の「起動の形」。\n"), ["companion.name"]),
    ("cn-010", tree(body="名前を指さない本文。\n", host=None), []),
)


class CompanionNames(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = companion_names.check(root)
                    self.assertEqual(ls.rules(found), sorted(expect), ls.render(found))

    def test_distribution(self):
        self.assertEqual(ls.render(companion_names.check()), "")
        # 実物の本文は名前を指す（指していなければ、この試験は何も確かめていない）
        self.assertTrue(companion_names.references())


if __name__ == "__main__":
    unittest.main()
