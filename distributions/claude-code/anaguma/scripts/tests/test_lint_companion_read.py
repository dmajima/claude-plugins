"""ホストの補足の読み方の lint の試験（8 つのスキルの SKILL.md）。

CompanionRead: 入口の 2 つ（orchestrator-audit・maintain-references）の冒頭の「最初に、ホストの補足…を読み」の段落と、下位の 6 つの冒頭の
「ホストの補足…まだ読んでいなければ先に読む」の段落が、補足を読む道具（ファイルを読むための専用の道具で読み、シェルの道具で表示しない）と、
先に読むのは補足だけで、このスキルの参照の文書は実行フローの段が求めるときに読むことを決めていることを確かめる（実物の Claude Code の
非対話の audit で、入口のスキルを読み込んだ直後、B01 の前に、補足と参照の文書をシェルの道具の表示の命令で読んだ観測への手当て）。
入口の 2 つは、B01（C1）の前に参照の文書を読まないことも決める。
- 段落は本文の冒頭（最初の ## の見出しより前）にある。段落に道具の名前（ホストの道具の名前・表示の命令）を書かない（道具の名前は補足に置く）
- 段落が指す「重要な制約」の節があり、その節がシェルの道具の決まりを持つ
- 入口の 2 つの冒頭の FT-SF1・FT-SF2 と数え方の文の逐語と位置は test_lint_entry_shell_stop が確かめる（この試験は崩さない）
表の行: 実物の 8 つの SKILL.md の写しに差し替えを当てた fixture。決まりの文は下の READ_RULE・FIRST_ONLY・ENTRY_SUFFIX の逐語。
実物: 8 つの SKILL.md で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import distribution  # noqa: E402

APPLY_TO_DISTRIBUTION = True

# 入口の 2 つ（→ 最初に実行する bb.sh の段）と下位の 6 つ
ENTRY = {"skills/orchestrator-audit/SKILL.md": "B01", "skills/maintain-references/SKILL.md": "C1"}
LOWER = ("skills/audit-scope/SKILL.md", "skills/audit-static/SKILL.md", "skills/audit-config/SKILL.md", "skills/audit-deps/SKILL.md",
         "skills/audit-report/SKILL.md", "skills/audit-retest/SKILL.md")
FILES = tuple(ENTRY) + LOWER
# 補足を読む段落の目印（補足のファイルへのリンク。参照の表の行は冒頭の外にある）
MARKER = "[references/host.md](../../references/host.md)"
# 決まりの文（8 つで同じ逐語）
READ_RULE = ("補足は、ファイルを読むための専用の道具（本文の「ファイルを読む道具」）で読み、シェルの道具で表示しない（シェルの道具で実行するのは "
             "bb.sh の命令だけ。「重要な制約」）。")
FIRST_ONLY = "先に読むのは補足だけで、このスキルの参照の文書（このスキルのフォルダの references/ の下）は、実行フローの段が求めるときに読む"
# 入口の 2 つだけが FIRST_ONLY の直後に置く句
ENTRY_SUFFIX = "（%s の前には読まない）"
# 段落に書かない道具の名前（ホストの道具の名前と、ファイルを表示する命令）
TOOL_NAMES = ("Read", "Bash", "PowerShell", "Get-Content", "cat ", "sed ")
CONSTRAINTS = "## 重要な制約"


def body_of(text):
    """frontmatter（先頭の --- の行から次の --- の行まで）の後の本文。frontmatter が無ければ None"""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 3)
    return None if end < 0 else text[end + len("\n---\n"):]


def section(body, heading):
    """見出しの行（heading と完全に同じ行）から次の ## の見出しの前まで。無ければ None"""
    match = re.search(r"^%s[ \t]*$" % re.escape(heading), body, re.M)
    if match is None:
        return None
    rest = body[match.end():]
    end = re.search(r"^## ", rest, re.M)
    return rest[:end.start()] if end else rest


def opening_paragraphs(body):
    """本文の冒頭（最初の ## の見出しより前）の段落（空行で区切ったまとまり）の並び"""
    first = re.search(r"^## ", body, re.M)
    return (body[:first.start()] if first else body).split("\n\n")


def problems(root=None):
    """(相対パス, 内容) の並び（違反が無ければ空）"""
    root = distribution.pin(root)
    found = []
    for rel in FILES:
        text = distribution.text_of(root, rel)
        if text is None:
            found.append((rel, "ファイルが無い"))
            continue
        body = body_of(text)
        if body is None:
            found.append((rel, "frontmatter の後の本文が無い"))
            continue
        paragraphs = [part for part in opening_paragraphs(body) if MARKER in part]
        if not paragraphs:
            found.append((rel, "冒頭に補足を読む段落が無い"))
        else:
            paragraph = paragraphs[0]
            if READ_RULE not in paragraph:
                found.append((rel, "補足を読む段落に読む道具の決まりが逐語で無い"))
            first_only = FIRST_ONLY + (ENTRY_SUFFIX % ENTRY[rel] if rel in ENTRY else "")
            if first_only not in paragraph:
                found.append((rel, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い"))
            if [name for name in TOOL_NAMES if name in paragraph]:
                found.append((rel, "補足を読む段落に道具の名前がある"))
        constraints = section(body, CONSTRAINTS)
        if constraints is None or "シェルの道具" not in constraints:
            found.append((rel, "重要な制約の節にシェルの道具の決まりが無い"))
    return found


# ---- fixture（実物の写しに差し替えを当てる）----


def real_texts():
    return dict((rel, ls.read_real(rel).decode("utf-8")) for rel in FILES)


def tree(changes=(), drop=()):
    files = real_texts()
    for rel, change in changes:
        files[rel] = change(files[rel])
    for rel in drop:
        files.pop(rel)
    return files


def move_paragraph_below_first_section(text):
    # 補足を読む段落を、最初の ## の見出しの直後へ移す（冒頭の外）
    body_start = text.index("\n---\n", 3) + len("\n---\n")
    body = text[body_start:]
    parts = body.split("\n\n")
    index = [i for i, part in enumerate(parts) if MARKER in part][0]
    paragraph = parts.pop(index)
    rest = "\n\n".join(parts)
    match = re.search(r"^## .*$", rest, re.M)
    return text[:body_start] + rest[:match.end()] + "\n\n" + paragraph + rest[match.end():]


A, M = tuple(ENTRY)
S, T, C, D, R, X = LOWER
ROWS = (
    ("cr-001", tree(), []),
    ("cr-002", tree([(A, lambda text: text.replace(READ_RULE, ""))]), [(A, "補足を読む段落に読む道具の決まりが逐語で無い")]),
    ("cr-003", tree([(T, lambda text: text.replace(FIRST_ONLY, ""))]), [(T, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    # 入口の 2 つは、最初の bb.sh の段の前に参照の文書を読まない句も要る（下位の 6 つには要らない）
    ("cr-004", tree([(M, lambda text: text.replace(ENTRY_SUFFIX % "C1", ""))]), [(M, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    ("cr-005", tree([(A, lambda text: text.replace(ENTRY_SUFFIX % "B01", ENTRY_SUFFIX % "C1"))]),
     [(A, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    # 読む道具の決まりを崩す（シェルの道具で表示しないの句を外す）
    ("cr-006", tree([(D, lambda text: text.replace("で読み、シェルの道具で表示しない（", "で読む（", 1))]), [(D, "補足を読む段落に読む道具の決まりが逐語で無い")]),
    ("cr-007", tree([(R, move_paragraph_below_first_section)]), [(R, "冒頭に補足を読む段落が無い")]),
    # 段落に道具の名前を書かない（ホストの道具の名前は補足に置く）
    ("cr-008", tree([(C, lambda text: text.replace(READ_RULE, READ_RULE + "Claude Code では Read で読む。", 1))]), [(C, "補足を読む段落に道具の名前がある")]),
    ("cr-009", tree([(X, lambda text: text.replace(CONSTRAINTS + "\n", "## 制約\n", 1))]), [(X, "重要な制約の節にシェルの道具の決まりが無い")]),
    ("cr-010", tree([(S, lambda text: text.replace(READ_RULE, "", 1).replace(FIRST_ONLY, "", 1))]),
     [(S, "補足を読む段落に読む道具の決まりが逐語で無い"), (S, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    ("cr-011", tree(drop=(T,)), [(T, "ファイルが無い")]),
)


class CompanionRead(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(sorted(problems(root)), sorted(expect))

    def test_rule_texts(self):
        # 決まりの文は道具の名前を持たず、FIRST_ONLY は句点を持たない（入口の 2 つの句を後ろに続けるため）
        for name in TOOL_NAMES:
            with self.subTest(name=name):
                self.assertNotIn(name, READ_RULE + FIRST_ONLY + ENTRY_SUFFIX)
        self.assertNotIn("。", FIRST_ONLY)
        self.assertEqual(sorted(ENTRY.values()), ["B01", "C1"])

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(problems(), [])


if __name__ == "__main__":
    unittest.main()
