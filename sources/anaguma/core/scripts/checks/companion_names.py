"""ホストの補足の名前の閉包の検査。

スキルの本文（各スキルの SKILL.md と、そのスキルの references の md）は、ホストの道具と作法を「ホストの補足の「<名前>」」の形で指し、
ホストの補足（references/host.md）が、その名前の章か項目を持つ前提で書いてある。章の名前を変えたときの参照の切れを見つける（補足の章を
改名したのに本文を直し忘れると、モデルが読み替えの先を見つけられない）。
- companion.name: 本文が指す名前が、補足の章の見出し（「## <番号>. <名前>」）にも、項目の定義（「（本文の「<名前>」）」）にも無い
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

HOST = "references/host.md"
REFERENCE = re.compile("ホストの補足の「([^」\n]+)」")
CHAPTER = re.compile(r"(?m)^##[ \t]+[0-9]+\.[ \t]*(.+?)[ \t]*$")
DEFINED = re.compile("（本文の「([^」\n]+)」）")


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


def defined_names(text):
    """補足が持つ名前（章の見出しと項目の定義）"""
    return set(CHAPTER.findall(text)) | set(DEFINED.findall(text))


def check(root=None):
    root = distribution.pin(root)
    names = references(root)
    if not names:
        return []
    host = distribution.text_of(root, HOST)
    if host is None:
        return [distribution.violation(HOST, 0, "companion.missing", "本文がホストの補足の名前を指すのに、補足のファイルが無いか読めない")]
    defined = defined_names(host)
    return [distribution.violation(rel, line, "companion.name", "ホストの補足の「%s」が %s の章の見出しにも項目の定義にも無い" % (name, HOST))
            for name, (rel, line) in sorted(names.items()) if name not in defined]
