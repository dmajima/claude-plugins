"""固定文の検査。正本は references/fixed-text/fixed-texts.json。

- check_verbatim: 使用箇所と正本の逐語の一致
  - 文書（md・JSON。試験と正本のファイルを除く）の「FT-<ID>「…」」の引用が正本と 1 字も違わない
    （〈…〉の差し込みは空でない任意の文字列に当たる。FT-B2・FT-M は部分のどれか、または部分をつないだ全体と一致すればよい）
  - 文書とスクリプトに現れる固定文の ID（FT-SC1・FT-B2.hook の形）が一覧にある
  - スクリプトが since が 0.2.0 の固定文（FT-I）を使わない（0.1.0 では表示しない）
  README の逐語（ID を書かない固定文）は readme.py が確かめる。8 つの SKILL.md の冒頭の Codex の段落の FT-SF3（ID とかぎ括弧を
  書かずに値だけを置く。モデルが ID と括弧ごと写さないように）は、試験の test_lint_companion_read の CodexOpening が確かめる
- check_length: 長さの予算（A は 4 点の合計 330 字・B1 は 50 字・C は各 70 字・D は固定 4 行・E は 2 行）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import json
import re

from checks import distribution

BOOK = "references/fixed-text/fixed-texts.json"
RELEASE = "0.1.0"
ID = re.compile(r"(?<![A-Za-z0-9_-])FT-[A-Z]+[0-9]*(?:\.[a-z]+)?(?![A-Za-z0-9_])")
PLACEHOLDER = re.compile(r"〈[^〈〉]*〉")
OPEN_QUOTE = "「"
CLOSE_QUOTE = "」"
DOC_SUFFIXES = (".md", ".json")
EXCLUDE = (BOOK,)  # 試験は distribution.doc_entries が除く

# 長さの予算
A_IDS = ("FT-A1", "FT-A2", "FT-A3", "FT-A4")
A_TOTAL_MAX = 330
B1_MAX = 50
C_IDS = ("FT-C1", "FT-C2", "FT-C3")
C_MAX = 70
D_IDS = ("FT-D1", "FT-D2", "FT-D3", "FT-D4")
E_IDS = ("FT-E1", "FT-E2")


class Book(object):
    def __init__(self, texts, composites, since):
        self.texts = texts
        self.composites = composites
        self.since = since

    def known(self, ft_id):
        return ft_id in self.texts or ft_id in self.composites

    def candidates(self, ft_id):
        """引用と比べてよい正本の文の一覧"""
        if ft_id in self.texts:
            return [self.texts[ft_id]]
        parts = [self.texts[part] for part in self.composites.get(ft_id, []) if part in self.texts]
        return parts + (["".join(parts)] if parts else [])


def load_book(root=None):
    """(Book, 違反)。正本が無い・読めないときは違反（fail-closed）"""
    root = distribution.pin(root)
    text = distribution.text_of(root, BOOK)
    if text is None:
        return None, [distribution.violation(BOOK, 0, "fixed.book", "固定文の正本が無い")]
    try:
        data = json.loads(text)
        texts = data["texts"]
        composites = data.get("composites") or {}
        since = data.get("since") or {}
        if not isinstance(texts, dict) or not texts or not all(isinstance(v, str) for v in texts.values()):
            raise ValueError("texts")
    except (ValueError, KeyError, TypeError):
        return None, [distribution.violation(BOOK, 0, "fixed.book", "固定文の正本を読めない（texts が文字列の辞書でない）")]
    return Book(texts, composites, since), []


def pattern_of(canonical):
    """正本の文を、差し込みの印〈…〉を任意の文字列にした正規表現にする"""
    pieces = []
    last = 0
    for match in PLACEHOLDER.finditer(canonical):
        pieces.append(re.escape(canonical[last:match.start()]))
        pieces.append(r"[^\n]+?")
        last = match.end()
    pieces.append(re.escape(canonical[last:]))
    return re.compile("".join(pieces))


def quoted_after(text, start):
    """text[start] が「 のとき、対応する 」までの中身と終わりの位置（入れ子の「」を数える）。閉じが無ければ None"""
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == OPEN_QUOTE:
            depth += 1
        elif char == CLOSE_QUOTE:
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index + 1
        elif char == "\n":
            return None
    return None


def matches(book, ft_id, quoted):
    return any(pattern_of(candidate).fullmatch(quoted) for candidate in book.candidates(ft_id))


def check_verbatim(root=None):
    root = distribution.pin(root)
    book, problems = load_book(root)
    if book is None:
        return problems
    for item in distribution.doc_entries(root, suffixes=DOC_SUFFIXES, exclude=EXCLUDE):
        text = item.text
        for match in ID.finditer(text):
            ft_id = match.group(0)
            line = distribution.line_of(text, match.start())
            if not book.known(ft_id):
                problems.append(distribution.violation(item.rel, line, "fixed.id", "固定文の ID %s が正本の一覧に無い" % ft_id))
                continue
            if match.end() < len(text) and text[match.end()] == OPEN_QUOTE:
                found = quoted_after(text, match.end())
                if found is None:
                    problems.append(distribution.violation(item.rel, line, "fixed.quote", "%s の引用の「」が閉じていない" % ft_id))
                elif not matches(book, ft_id, found[0]):
                    problems.append(distribution.violation(item.rel, line, "fixed.verbatim", "%s の引用が正本と逐語で一致しない（言い換え・省略・句読点の変更をしない）" % ft_id))
    for item in distribution.code_entries(root, runtime=True):
        try:
            tree = ast.parse(item.text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            value = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None
            if value is None or not ID.fullmatch(value):
                continue
            if not book.known(value):
                problems.append(distribution.violation(item.rel, node.lineno, "fixed.id", "固定文の ID %s が正本の一覧に無い" % value))
            elif book.since.get(value, RELEASE) != RELEASE:
                problems.append(distribution.violation(item.rel, node.lineno, "fixed.since", "%s は %s 以降の固定文で、%s では使わない" % (value, book.since[value], RELEASE)))
    return problems


def check_length(root=None):
    root = distribution.pin(root)
    book, problems = load_book(root)
    if book is None:
        return problems
    texts = book.texts

    def missing(ids):
        return [ft_id for ft_id in ids if ft_id not in texts]

    for group, ids in (("A", A_IDS), ("C", C_IDS), ("D", D_IDS), ("E", E_IDS), ("B1", ("FT-B1",))):
        for ft_id in missing(ids):
            problems.append(distribution.violation(BOOK, 0, "fixed.length", "%s の固定文 %s が無い" % (group, ft_id)))
    if not missing(A_IDS):
        total = sum(len(texts[ft_id]) for ft_id in A_IDS)
        if total > A_TOTAL_MAX:
            problems.append(distribution.violation(BOOK, 0, "fixed.length", "A（FT-A1〜A4）の合計が %d 字で %d 字を超える" % (total, A_TOTAL_MAX)))
    if "FT-B1" in texts and len(texts["FT-B1"]) > B1_MAX:
        problems.append(distribution.violation(BOOK, 0, "fixed.length", "FT-B1 が %d 字で %d 字を超える" % (len(texts["FT-B1"]), B1_MAX)))
    for ft_id in C_IDS:
        if ft_id in texts and len(texts[ft_id]) > C_MAX:
            problems.append(distribution.violation(BOOK, 0, "fixed.length", "%s が %d 字で %d 字を超える" % (ft_id, len(texts[ft_id]), C_MAX)))
    d_extra = sorted(ft_id for ft_id in texts if re.fullmatch(r"FT-D[0-9]+", ft_id) and ft_id not in D_IDS)
    e_extra = sorted(ft_id for ft_id in texts if re.fullmatch(r"FT-E[0-9]+", ft_id) and ft_id not in E_IDS)
    for group, extra, limit in (("D", d_extra, "固定 4 行"), ("E", e_extra, "2 行")):
        for ft_id in extra:
            problems.append(distribution.violation(BOOK, 0, "fixed.length", "%s は %s（%s が多い）" % (group, limit, ft_id)))
    for ft_id in D_IDS + E_IDS:
        if ft_id in texts and "\n" in texts[ft_id]:
            problems.append(distribution.violation(BOOK, 0, "fixed.length", "%s は 1 行にする（D は固定 4 行・E は 2 行）" % ft_id))
    return problems
