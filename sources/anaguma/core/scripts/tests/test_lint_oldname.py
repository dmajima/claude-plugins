"""旧い名前の残りの lint の試験（checks/oldname.py の check）。

表の行: 旧い名前の綴り（ハイフン・空白・下線・区切りなし・大文字・カタカナ）を文書・コード・試験・パスで見つけること（on-001〜on-010）と、
許す語（上流の著作権者・上流の名前と旧名の併記の 2 つの括弧の形・上流の旧 URL・ライセンスの写しのファイル名）に収まる綴りは通し、
許す語の一部だけ・許す語の外に並んだ綴り・ほかの URL・許す語の後ろに語が続く形は見つけること（on-011〜on-020）。出典台帳の分類 C のスキルの名前は出典台帳の
2 ファイルでだけ通すこと（on-021〜on-023）。ライセンスの写しの本文はファイルごとに通し、同じフォルダのほかのファイルは通さないこと
（on-024・on-025）。
旧い名前はこの試験のファイルにも書かない（この検査に掛かる）。綴りは実行時に文字列をつないで組み立てる。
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
from checks import oldname  # noqa: E402

# 旧い名前の綴り（つないで作る）
FIRST, SECOND = "bug", "bounty"
OLD = FIRST + "-" + SECOND
KATAKANA = "バグ" + "バウンティ"
DOC = "references/x.md"
LEDGER_JSON = "references/provenance/provenance.json"
LEDGER_MD = "references/provenance/provenance.md"
LICENSE_COPY = "references/licenses/claude-" + OLD + "-MIT.txt"
HOLDER = "Claude Bug" + " Bounty Hunter Contributors"
UPSTREAM = "Agentic-Bug-Hunter（旧 claude-" + OLD + "）"
UPSTREAM_BRACKET = "Agentic-Bug-Hunter〔旧 claude-" + OLD + "〕"
OLD_URL = "https://github.com/shuvonsec/claude-" + OLD
CLASSC_JSON = '"skills": ["bugcrowd-reporting", "' + OLD + '", "bb-local-toolkit"]'
CLASSC_MD = "- スキル: bugcrowd-reporting・" + OLD + "・bb-local-toolkit"
CLASSC_SECTION = "除く節: " + OLD + " の静的分析の 5 節"


def doc(text, rel=DOC):
    return {rel: text}


ROWS = (
    ("on-001", doc("新しい名前だけの文書です。\n"), []),
    ("on-002", doc("/" + OLD + ":audit で診断する\n"), ["oldname.text"]),
    ("on-003", doc("Bug " + SECOND.capitalize() + " の文\n"), ["oldname.text"]),
    ("on-004", doc(FIRST.upper() + "_" + SECOND.upper() + "\n"), ["oldname.text"]),
    ("on-005", doc(FIRST + SECOND + "\n"), ["oldname.text"]),
    ("on-006", doc("報奨金制度（" + KATAKANA + "）\n"), ["oldname.text"]),
    ("on-007", {ls.SCRIPTS + "core/x.py": ls.py('NAME = "' + OLD + '"\n')}, ["oldname.text"]),
    # 試験のファイルと誤検知ベンチの検体も対象
    ("on-008", {ls.SCRIPTS + "tests/test_x.py": ls.py("# " + OLD + "\n")}, ["oldname.text"]),
    ("on-009", {ls.SCRIPTS + "tests/bench/samples/app.py": "x = '" + OLD + "'\n"}, ["oldname.text"]),
    # パス（フォルダとファイルの名前）
    ("on-010", {"skills/" + OLD + "-x/SKILL.md": "x\n"}, ["oldname.path"]),
    # 許す語に収まる綴り
    ("on-011", doc("著作権者: " + HOLDER + "\n"), []),
    ("on-012", doc("上流: " + UPSTREAM + " と " + UPSTREAM_BRACKET + "\n"), []),
    ("on-013", doc("旧 URL: " + OLD_URL + "（移転）\n"), []),
    ("on-014", doc("本文は `" + LICENSE_COPY + "` にある\n"), []),
    # 許す語の一部だけ・許す語の外の綴り
    ("on-015", doc("Claude Bug" + " Bounty Hunter の文\n"), ["oldname.text"]),
    ("on-016", doc("旧 claude-" + OLD + " だけの文\n"), ["oldname.text"]),
    ("on-017", doc("https://github.com/other/claude-" + OLD + "\n"), ["oldname.text"]),
    ("on-018", doc(UPSTREAM + " と " + OLD + " プラグイン\n"), ["oldname.text"]),
    ("on-019", doc(HOLDER.replace("Contributors", "Members") + "\n"), ["oldname.text"]),
    # 許す語の後ろに語が続く形（別のリポジトリの URL）は許す語と数えない
    ("on-020", doc(OLD_URL + "-fork\n"), ["oldname.text"]),
    # 出典台帳の分類 C のスキルの名前は、出典台帳の 2 ファイルでだけ通す
    ("on-021", {LEDGER_JSON: "{" + CLASSC_JSON + "}\n", LEDGER_MD: CLASSC_MD + "\n" + CLASSC_SECTION + "\n"}, []),
    ("on-022", doc(CLASSC_MD + "\n"), ["oldname.text"]),
    ("on-023", {LEDGER_MD: "C のスキル " + OLD + " の内容\n"}, ["oldname.text"]),
    # ライセンスの写しの本文だけはファイルごとに通す
    ("on-024", {LICENSE_COPY: "Copyright (c) 2026 " + HOLDER + "\n" + OLD + " project\n"}, []),
    ("on-025", {"references/licenses/other-MIT.txt": OLD + " project\n"}, ["oldname.text"]),
)


class OldName(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(oldname.check(root)), sorted(expect))

    def test_line_and_word(self):
        # 違反は行と見つけた綴りを示す。同じ行の許す語の中の綴りは数えない
        text = "一行目\n" + HOLDER + " と " + OLD + "\n三行目 " + FIRST.upper() + " " + SECOND + "\n"
        with ls.Tree(doc(text)) as root:
            found = oldname.check(root)
        self.assertEqual([(item.path, item.line) for item in found], [(DOC, 2), (DOC, 3)])
        self.assertIn("「" + OLD + "」", found[0].detail)
        self.assertIn("「" + FIRST.upper() + " " + SECOND + "」", found[1].detail)

    def test_this_file_has_no_old_name(self):
        # この試験と検査のファイル自身は、旧い名前を書かずに綴りを組み立てる（実物の検査に掛からない）
        for rel in (ls.SCRIPTS + "tests/test_lint_oldname.py", ls.SCRIPTS + "checks/oldname.py"):
            with self.subTest(rel=rel):
                text = ls.read_real(rel).decode("utf-8")
                self.assertEqual(oldname.residues(rel, text), [])

    def test_distribution(self):
        self.assertEqual(ls.render(oldname.check()), "")


if __name__ == "__main__":
    unittest.main()
