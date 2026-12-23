"""ホストの補足の名前の閉包の検査。

スキルの本文（各スキルの SKILL.md と、そのスキルの references の md）は、ホストの道具と作法を「ホストの補足の「<名前>」」の形で指し、
ホストの補足（references/hosts/ の claude-code.md と codex.md）が、その名前の章か項目を持つ前提で書いてある。章の名前を変えたときの
参照の切れを見つける（補足の章を改名したのに本文を直し忘れると、モデルが読み替えの先を見つけられない）。
- companion.claude: 本文が指す名前が、claude-code.md の章の見出し（「## <番号>. <名前>」）にも、項目の定義（「（本文の「<名前>」）」）にも無い
- companion.codex: 本文が指す名前が、codex.md の章の見出しにも、見出しに「この版に無い章」を含む章の本文（この版の Codex に無い章と
  項目の一覧）にも無い（この版の Codex は補足を読まないが、どの名前も codex.md で扱いを決めておく）
- companion.missing: 本文が名前を指すのに、補足のファイルが無いか読めない（fail-closed）
本文が名前を 1 つも指さないときは、補足を読まずに通す。スキルの README と evals は本文でないので見ない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import distribution

CLAUDE = "references/hosts/claude-code.md"
CODEX = "references/hosts/codex.md"
ABSENT_CHAPTER = "この版に無い章"
REFERENCE = re.compile("ホストの補足の「([^」\n]+)」")
CHAPTER = re.compile(r"(?m)^##[ \t]+[0-9]+\.[ \t]*(.+?)[ \t]*$")
DEFINED = re.compile("（本文の「([^」\n]+)」）")
HEADING = re.compile(r"(?m)^##[ \t]+(.+?)[ \t]*$")


def body_entry(rel):
    """スキルの本文か（SKILL.md と、そのスキルの references の下の md）"""
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] != "skills":
        return False
    return parts[2] == "SKILL.md" or (parts[2] == "references" and rel.endswith(".md"))


def references(root=None):
    """{名前: (最初に指した文書, 行)}（本文の文書の順・行の順で最初のもの）"""
    root = distribution.pin(root)
    found = {}
    for item in distribution.text_entries(root):
        if not body_entry(item.rel):
            continue
        for match in REFERENCE.finditer(item.text):
            found.setdefault(match.group(1).strip(), (item.rel, distribution.line_of(item.text, match.start())))
    return found


def claude_names(text):
    return set(CHAPTER.findall(text)) | set(DEFINED.findall(text))


def codex_accounts(text):
    """(章の見出しの名前の集合, この版に無い章の本文)"""
    absent = ""
    marks = list(HEADING.finditer(text))
    for index, mark in enumerate(marks):
        if ABSENT_CHAPTER in mark.group(1):
            end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
            absent = text[mark.end():end]
            break
    return set(CHAPTER.findall(text)), absent


def check(root=None):
    root = distribution.pin(root)
    names = references(root)
    if not names:
        return []
    problems = []
    claude = distribution.text_of(root, CLAUDE)
    codex = distribution.text_of(root, CODEX)
    for rel, text in ((CLAUDE, claude), (CODEX, codex)):
        if text is None:
            problems.append(distribution.violation(rel, 0, "companion.missing", "本文がホストの補足の名前を指すのに、補足のファイルが無いか読めない"))
    defined = claude_names(claude) if claude is not None else None
    chapters, absent = codex_accounts(codex) if codex is not None else (None, "")
    for name, (rel, line) in sorted(names.items()):
        if defined is not None and name not in defined:
            problems.append(distribution.violation(rel, line, "companion.claude",
                                                   "ホストの補足の「%s」が %s の章の見出しにも項目の定義にも無い" % (name, CLAUDE)))
        if chapters is not None and name not in chapters and name not in absent:
            problems.append(distribution.violation(rel, line, "companion.codex",
                                                   "ホストの補足の「%s」が %s の章の見出しにも「%s」の一覧にも無い" % (name, CODEX, ABSENT_CHAPTER)))
    return problems
