"""旧い名前の残りの検査（改名で取り残した綴りを見つける）。

配布物のすべてのテキストファイル（試験・誤検知ベンチの検体を含む）の本文と、すべての要素の相対パスで、旧い名前を探す。
英字の綴りは大文字と小文字を区別せず、2 つの語の間は「-」「_」「空白」のどれか 1 つか無し。カタカナの綴りも探す。
見つけた綴りは、許す語（ALLOWED。上流の名前と出典の記録）の中に収まるときだけ通す。
- 許す語は語の単位で書き、ファイルごとには外さない。許す語の前後に英数字（後ろは「-」も）が続く形は、許す語と数えない
  （例: 旧 URL の後ろに「-fork」が続く綴り）。場所を限る許す語（出典台帳の分類 C のスキルの名前）は、その場所でだけ通す
- ファイルごとに外すのは、第三者ライセンスの逐語の写しの本文だけ（FILE_ALLOWED。上流の LICENSE の逐語で、本文を変えられない。
  パスはファイル名の許す語で通す）
- 旧い名前そのものを、このファイルと試験のファイルに書かない（この検査に掛かる）。綴りは文字列をつないで組み立てる
違反は行と見つけた綴りを示す（rule は oldname.text か oldname.path）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import distribution

# 旧い名前の 2 つの語とカタカナの綴り（ここにも連続した綴りで書かない）
_FIRST = "bug"
_SECOND = "bounty"
_KATAKANA = "バグ" + "バウンティ"
OLD = re.compile("(?i)" + _FIRST + "[-_ ]?" + _SECOND + "|" + _KATAKANA)
_HYPHENATED = _FIRST + "-" + _SECOND

# 出典台帳（上流の分類 C のスキルの名前を記録する 2 ファイル）
PROVENANCE_FILES = ("references/provenance/provenance.json", "references/provenance/provenance.md")
# 許す語: (語, 場所〔None はどのファイルでも〕, 理由)
ALLOWED = (
    ("Claude Bug" + " Bounty Hunter Contributors", None, "上流（Agentic-Bug-Hunter）の著作権者の名前"),
    ("Agentic-Bug-Hunter（旧 claude-" + _HYPHENATED, None, "上流の名前と、その旧名の併記"),
    ("Agentic-Bug-Hunter〔旧 claude-" + _HYPHENATED, None, "上流の名前と、その旧名の併記（括弧の中の形）"),
    ("github.com/shuvonsec/claude-" + _HYPHENATED, None, "上流の旧 URL"),
    ("claude-" + _HYPHENATED + "-MIT.txt", None, "上流の LICENSE の逐語の写しのファイル名"),
    ('"bugcrowd-reporting", "' + _HYPHENATED + '", "bb-local-toolkit"', PROVENANCE_FILES, "出典台帳の分類 C のスキルの名前の一覧"),
    ("bugcrowd-reporting・" + _HYPHENATED + "・bb-local-toolkit", PROVENANCE_FILES, "出典台帳の分類 C のスキルの名前の一覧"),
    (_HYPHENATED + " の静的分析の 5 節", PROVENANCE_FILES, "出典台帳の分類 C のスキルの中の除いた節"),
)
# 本文をファイルごとに外すもの: (相対パス, 理由)
FILE_ALLOWED = (
    ("references/licenses/claude-" + _HYPHENATED + "-MIT.txt", "上流の LICENSE の逐語の写し（SHA-256 を出典台帳と照合する）"),
)


_BEFORE = re.compile(r"[A-Za-z0-9_]")
_AFTER = re.compile(r"[A-Za-z0-9_-]")


def allowed_spans(rel, text):
    """text の中で、rel の場所で許す語が占める範囲の一覧（前後に語が続く出現は数えない）"""
    spans = []
    for phrase, places, _reason in ALLOWED:
        if places is not None and rel not in places:
            continue
        start = text.find(phrase)
        while start != -1:
            end = start + len(phrase)
            if not (start > 0 and _BEFORE.match(text[start - 1])) and not (end < len(text) and _AFTER.match(text[end])):
                spans.append((start, end))
            start = text.find(phrase, start + 1)
    return spans


def residues(rel, text):
    """許す語に収まらない旧い名前の綴りの [(位置, 綴り)]"""
    spans = allowed_spans(rel, text)
    found = []
    for match in OLD.finditer(text):
        if not any(start <= match.start() and match.end() <= end for start, end in spans):
            found.append((match.start(), match.group(0)))
    return found


def check(root=None):
    root = distribution.pin(root)
    whole = set(rel for rel, _reason in FILE_ALLOWED)
    problems = []
    for item in distribution.snapshot(root):
        for _index, word in residues(item.rel, item.rel):
            problems.append(distribution.violation(item.rel, 0, "oldname.path",
                                                   "パスに旧い名前の綴り「%s」が残っている（名前を改める）" % word))
        if item.kind != "file" or item.text is None or item.rel in whole:
            continue
        for index, word in residues(item.rel, item.text):
            problems.append(distribution.violation(item.rel, distribution.line_of(item.text, index), "oldname.text",
                                                   "旧い名前の綴り「%s」が残っている（許す語は上流の名前と出典の記録だけ。"
                                                   "本プラグインの名前は core/names.py の PLUGIN_NAME）" % word))
    return problems
