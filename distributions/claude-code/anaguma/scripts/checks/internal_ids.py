"""内部の ID の検査（設計の工程の番号・設計の文書の名前・作業の担当の名前を、配布物の文に残さない）。

定義が配布物に無い ID は、利用者・コントリビュータ・Claude が辿れない。理由が要るときは、ID ではなく短い文で書く。
見つける形（族ごとに規則の名前を分ける）:
- ids.decision: 決定と取り決めの番号（LD-n・AC-n・INV-n）・ユーザーの決定の番号（U と番号。U-n の形も）・設計の安全の管理の
  番号（SC-n）。SC-n のうち、知識資産の事案の ID（references/knowledge/viewpoints-incidents.json の incidents の鍵）は通す
- ids.review: レビューの番号（x と番号の後に「の」が続く形・UX-n・英大文字 1 字とハイフンと番号の項目〔レビューの指摘・付録や
  補いの項目〕）
- ids.observation: 観測の記録への参照（v と checks/ をつないだ綴りで始まる記録の名前）。観測の結果が要る所は、観測した Claude Code の
  版と日付で書く
- ids.document: 設計の文書の名前（2 桁の番号に英小文字の語をハイフンで 2 つ以上つないだ名前・2 桁の文書の番号と「の」と節の番号）と、
  設計の文書を指す語（仕様書と版か節の番号・付録と英大文字・「統合」と「版」をつないだ語・「実装の」と「取り決め」をつないだ語・
  取り決めと節の番号・spec と節の番号）
- ids.assignee: 作業の担当の名前（W と番号・T と番号のハイフンつなぎ・タスクと番号・作業を受け持ったエージェントの名前
  〔fix・rev・kb にハイフンと決まった語が続く名前〕）
前に英数字・下線・ハイフンが付く綴りは ID と数えない（VP-INC-… と C-… の中・CVE の番号・UTF と SHA の番号など）。U は前の + と
逆斜線、後ろの英数字と + も除く（U+XXXX・エスケープ）。配布物で定義された ID（観点・出典・動的確認のクラス・固定文・段の名前・
理由の符号・事案・CWE などの外部の ID）と、識別子（試験の名前・表のファイル名・行の ID・ファイル名）は、どれも上の形に当たらない。

対象（ファイルの種類ごとの部分）:
- Markdown（.md）: 本文のすべて
- JSON（.json）: 文字列の値のうち、文の値（空白か ASCII の外の文字を含む値）と、説明の欄（EXPLANATION_KEYS）の値。鍵と、ほかの
  欄の識別子だけの値（ID の値を持つ欄・一覧の項目の ID）は見ない。JSON として読めなければ本文のすべてを見る
- Python（.py）: 注記と文字列（docstring と表示の文を含む。tokenize で取り出し、識別子は見ない）。字句に分けられなければ本文の
  すべてを見る
- シェル（.sh）と Node.js（.mjs）: 本文のすべて（注記と表示の文。変数と命令の名前は上の形に当たらない）
試験（置き場所によらず tests という名のフォルダの下のすべて）と共有の部品（scripts/_shared/）は対象の外（distribution.py の「検査の対象」の
節の (1)(4)）。
節の番号だけの参照（文書の名前の無い 2.3 の形）は版の番号と見分けられないので見つけない（書かない決まりは checks/CLAUDE.md）。
違反は行と見つけた綴りを示す。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import re
import tokenize

from checks import distribution

SUFFIXES = (".md", ".json", ".py", ".sh", ".mjs")
INCIDENTS = "references/knowledge/viewpoints-incidents.json"
# 説明の欄（人や Claude が読む文の値。識別子だけの値でも見る）
EXPLANATION_KEYS = frozenset(("note", "notes", "what", "impact", "next", "title", "description", "source", "rationale", "summary",
                              "label", "reason", "detail", "message", "text", "display", "hint", "comment"))

_NOT_BEFORE = r"(?<![A-Za-z0-9_\-])"
_NOT_AFTER = r"(?![A-Za-z0-9_])"
# 族ごとの形。綴りをこのファイルに連続して書かない（この検査に掛かる）ので、語は文字列をつないで作る
DECISION = re.compile(_NOT_BEFORE + r"(?:LD|AC|INV)-\d+" + r"|(?<![A-Za-z0-9_\-+\\])U-?\d+(?![A-Za-z0-9_+])")
SAFETY = re.compile(_NOT_BEFORE + r"SC-\d+" + _NOT_AFTER)
REVIEW = re.compile(r"(?<![A-Za-z0-9_\\])x\d{1,3} の" + "|" + _NOT_BEFORE + r"UX-\d+" + "|" + _NOT_BEFORE + r"[A-Z]-\d+(?![0-9])")
OBSERVATION = re.compile(_NOT_BEFORE + "v" + r"checks/[A-Za-z0-9_\-]*")
DOCUMENT = re.compile(
    r"(?<![A-Za-z0-9_/.\-])\d{2}-[a-z][a-z0-9]*(?:-[a-z0-9]+)+"
    r"|(?<![0-9A-Za-z_.\-])\d{2} の \d+\.\d+"
    "|仕様書 ?v?\\d"
    "|付録 ?[A-F](?![A-Za-z])"
    "|統合" + "版"
    + "|実装の" + "取り決め"
    + r"|取り決め(?:の)? ?\d+\.\d+"
    r"|(?<![A-Za-z0-9_])spec \d")
ASSIGNEE = re.compile(
    _NOT_BEFORE + r"W\d+" + _NOT_AFTER
    + "|" + _NOT_BEFORE + r"T\d+-\d+(?![0-9])"
    + r"|タスク ?\d+(?! ?[つ件個回])"
    + r"|(?<![A-Za-z0-9_./\-])(?:fix|rev|kb)-(?:x\d+|impl|docs|sec|knowledge|desk|ld\d+)[a-z0-9\-]*")
# (規則, 族の名前, 形)。前の族と重なる一致は数えない（U と番号のハイフンつなぎは決定の番号として 1 件）
FAMILIES = (
    ("ids.decision", "決定と取り決めの番号", DECISION),
    ("ids.decision", "設計の安全の管理の番号", SAFETY),
    ("ids.review", "レビューの番号", REVIEW),
    ("ids.observation", "観測の記録への参照", OBSERVATION),
    ("ids.document", "設計の文書の名前", DOCUMENT),
    ("ids.assignee", "作業の担当の名前", ASSIGNEE),
)
_SAFETY_ID = re.compile(r"SC-\d+")
_SENTENCE = re.compile(r"[\s]|[^\x00-\x7f]")
_TEXT_TOKENS = tuple(kind for kind in (tokenize.COMMENT, tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", None),
                                       getattr(tokenize, "TSTRING_MIDDLE", None)) if kind is not None)


def incident_ids(root=None):
    """知識資産の事案の ID のうち SC で始まるもの（読めなければ空。空なら SC-n はすべて違反になる）"""
    text = distribution.text_of(root, INCIDENTS)
    if text is None:
        return frozenset()
    try:
        doc = json.loads(text)
    except ValueError:
        return frozenset()
    incidents = doc.get("incidents") if isinstance(doc, dict) else None
    if not isinstance(incidents, dict):
        return frozenset()
    return frozenset(key for key in incidents if isinstance(key, str) and _SAFETY_ID.fullmatch(key))


def findings(text, allowed=frozenset()):
    """text の中の [(位置, 規則, 族の名前, 綴り)]（位置の順）。allowed は通す事案の ID"""
    found = []
    taken = []
    for rule, label, pattern in FAMILIES:
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(start < other_end and other_start < end for other_start, other_end in taken):
                continue
            taken.append((start, end))
            if pattern is SAFETY and match.group(0) in allowed:
                continue
            found.append((start, rule, label, match.group(0)))
    return sorted(found)


def _python_segments(text):
    """注記と文字列の [(始まりの行, 本文)]。字句に分けられなければ None"""
    segments = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in _TEXT_TOKENS:
                segments.append((token.start[0], token.string))
    except (tokenize.TokenError, SyntaxError):
        return None
    return segments


def _json_string_end(text, start):
    """start の「"」で始まる JSON の文字列の閉じの「"」の次の位置"""
    index = start + 1
    while True:
        index = text.index('"', index)
        backslashes = 0
        while text[index - 1 - backslashes] == "\\":
            backslashes += 1
        if backslashes % 2 == 0:
            return index + 1
        index += 1


def _json_segments(text):
    """見る文字列の値の [(行, 値)]。JSON として読めなければ None"""
    try:
        json.loads(text)
    except ValueError:
        return None
    segments = []
    stack = []  # [種類（object か array）, 次が鍵か, 今の鍵]
    index = 0
    while index < len(text):
        char = text[index]
        if char == '"':
            end = _json_string_end(text, index)
            value = json.loads(text[index:end])
            top = stack[-1] if stack else None
            if top is not None and top[0] == "object" and top[1]:
                top[1] = False
                top[2] = value
            else:
                key = top[2] if top is not None else None
                if key in EXPLANATION_KEYS or _SENTENCE.search(value):
                    segments.append((distribution.line_of(text, index), value))
            index = end
            continue
        if char == "{":
            stack.append(["object", True, None])
        elif char == "[":
            stack.append(["array", False, stack[-1][2] if stack else None])
        elif char in "}]":
            stack.pop()
        elif char == "," and stack and stack[-1][0] == "object":
            stack[-1][1] = True
        index += 1
    return segments


def segments(rel, text):
    """ファイルの種類ごとに見る部分の [(始まりの行, 本文)]"""
    found = None
    if rel.endswith(".py"):
        found = _python_segments(text)
    elif rel.endswith(".json"):
        found = _json_segments(text)
    return [(1, text)] if found is None else found


def scan(rel, text, allowed=frozenset()):
    """1 ファイルの [(行, 規則, 族の名前, 綴り)]（試験がこの検査と試験のファイルを確かめるのにも使う）"""
    result = []
    for first_line, body in segments(rel, text):
        for index, rule, label, word in findings(body, allowed):
            result.append((first_line + body.count("\n", 0, index), rule, label, word))
    return result


def check(root=None):
    root = distribution.pin(root)
    allowed = incident_ids(root)
    problems = []
    for item in distribution.doc_entries(root, suffixes=SUFFIXES):
        if distribution.in_tests_folder(item.rel) or distribution.is_shared(item.rel):
            continue
        for line, rule, label, word in scan(item.rel, item.text, allowed):
            problems.append(distribution.violation(item.rel, line, rule,
                                                   "内部の ID「%s」（%s）が残っている。定義が配布物に無いので外し、"
                                                   "理由が要るときは短い文で書く" % (word, label)))
    return problems
