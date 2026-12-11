"""プラグインの README の検査（AC-43・AC-08・AC-33・AC-45・付録 B の 9.2・9.10 の ③・LD-64・LD-90 の (2)）。

LD-64 により、実物の README への適用はタスク 10（README の整備）で有効にした。fixture の README でも試験する。
- 題（1 行目の H1）が「# <プラグインの名前>」（名前は classc.PLUGIN_NAME。core/names.py の PLUGIN_NAME）
- 冒頭の節（最初の「## 」の見出しより前）に FT-OV が逐語であり、冒頭の節の文は 3 つ以内（句点「。」の数。README の規約の
  「概要は 1〜3 文」。用途と限界を冒頭に並べて概要が長くなった指摘〔x20 の M15〕に応えて、FT-A1〜A4 は次の節へ移した）
- 見出しに「使う前に」を含む節に FT-A1〜A4（用途と限界。FT-A1 は防御のための道具であることと、診断する資産の範囲と、それ以外の
  第三者の資産の試験に使わないこと）が逐語であり、その節が、見出しに「最短の手順」「導入手順」「使い方」を含む節より前にある
  （導入と使い方の前に用途と限界を読めるように）
- 見出し（# の行）に次の語を含む節があり、節の中に固定文が逐語である（固定文は 1 行に書く）:
  「安全機能の前提」に FT-S1〜S7（FT-S3 が「権限モード」の項。U5 の残余リスク。AC-08 の人が止められない残余リスクを含む）/
  「通信とデータの扱い」に FT-H1〜H4 / 「法的な位置付け」に FT-LG と FT-D2・FT-D3（誤りと利用者の責任・非公認。LD-90 の (2)）/
  「ライセンス」に FT-D1（MIT のもとの無保証。LD-90 の (2)）
- 「最低版」を含む節に macOS・未検証・版不明の語（実機で確かめた版と確認日・macOS は「未検証」・取れなければ「版不明」）
- 「CI」を含む節に CLAUDE.md と基準の語（CI で基準が外れる条件。CLAUDE.md の変更を含む。AC-45）
- 「出典と帰属」の節に、出典台帳の上流の著作権者の名前・著作権表示（逐語）・URL と旧 URL・コミット（短い形）・ライセンスの名称
  （MIT・CC BY 4.0）と CC BY の URL・無保証・改変・追記の語と、FT-C3（IPA 由来の記述の注意。LD-90 の (2)）の逐語。
  README のどこかに再配布の語（再配布時は同様の表示が要る）
- 固定文の正本に無い ID は、逐語が無いものとして違反にする（fail-closed）
- 配布物の commands/ のコマンドが、README のどこかに「/<プラグインの名前>:<コマンドの名前>」の形で書かれている（コマンドを
  足したときに README の案内が抜けないように。参照資料の点検 /anaguma:check-refs を足したときに入れた）
語の決まり（フックの機能の文の語・allowed-tools）は wording.check_hooks が README も含めて確かめる。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import classc, distribution, fixed_text, provenance

README = "README.md"
TOP_IDS = ("FT-OV",)
# 冒頭の節（最初の「## 」より前）の文の数の上限（句点の数で数える。README の規約の「概要は 1〜3 文」）
TOP_MAX_SENTENCES = 3
BEFORE_USE = "使う前に"
# BEFORE_USE の節より後に置く節（見出しにこの語を含む節）
AFTER_BEFORE_USE = ("最短の手順", "導入手順", "使い方")
SECTIONS = (
    (BEFORE_USE, ("FT-A1", "FT-A2", "FT-A3", "FT-A4"), ()),
    ("安全機能の前提", ("FT-S1", "FT-S2", "FT-S3", "FT-S4", "FT-S5", "FT-S6", "FT-S7"), ()),
    ("通信とデータの扱い", ("FT-H1", "FT-H2", "FT-H3", "FT-H4"), ()),
    ("法的な位置付け", ("FT-LG", "FT-D2", "FT-D3"), ()),
    ("最低版", (), ("macOS", "未検証", "版不明")),
    ("CI", (), ("CLAUDE.md", "基準")),
    ("ライセンス", ("FT-D1",), ()),
)
ATTRIBUTION_HEADING = "出典と帰属"
ATTRIBUTION_IDS = ("FT-C3",)
ATTRIBUTION_WORDS = ("MIT", "CC BY 4.0", "無保証", "改変", "追記")
README_WORDS = ("再配布",)
HEADING = re.compile(r"(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*")
FENCE = re.compile(r"[ \t]*(```|~~~)")


def headings(text):
    """[(行の位置, 段, 見出しの文, 開始の文字位置)]（コードの囲みの中は除く）"""
    found = []
    inside = False
    offset = 0
    for number, line in enumerate(text.split("\n"), start=1):
        if FENCE.match(line):
            inside = not inside
        elif not inside:
            match = HEADING.fullmatch(line)
            if match:
                found.append((number, len(match.group(1)), match.group(2), offset))
        offset += len(line) + 1
    return found


def section(text, keyword):
    """見出しに keyword を含む最初の節の (行, 本文)。無ければ None。本文は次の同じ段か上の段の見出しの前まで"""
    marks = headings(text)
    for index, (line, level, title, start) in enumerate(marks):
        if keyword in title:
            end = len(text)
            for _line, other_level, _title, other_start in marks[index + 1:]:
                if other_level <= level:
                    end = other_start
                    break
            return line, text[start:end]
    return None


def top_part(text):
    """最初の「## 」以下の段の見出しより前（H1 と冒頭の節）"""
    for _line, level, _title, start in headings(text):
        if level >= 2:
            return text[:start]
    return text


def top_sentences(text):
    """冒頭の節の文の数（見出しの行とコードの囲みを除いた行の句点「。」の数）"""
    count = 0
    inside = False
    for line in top_part(text).split("\n"):
        if FENCE.match(line):
            inside = not inside
        elif not inside and not HEADING.fullmatch(line):
            count += line.count("。")
    return count


def order_problems(text, rel):
    """BEFORE_USE の節が AFTER_BEFORE_USE の語を含む節より後にあれば違反（BEFORE_USE の節が無いときは section の検査が見る）"""
    marks = headings(text)
    first = next((line for line, _level, title, _start in marks if BEFORE_USE in title), None)
    if first is None:
        return []
    problems = []
    for keyword in AFTER_BEFORE_USE:
        earlier = next((line for line, _level, title, _start in marks if keyword in title and line < first), None)
        if earlier is not None:
            problems.append(distribution.violation(rel, first, "readme.order", "「%s」の節が「%s」の節（%d 行）より後にある（用途と限界は導入と使い方の前に置く）" % (BEFORE_USE, keyword, earlier)))
    return problems


def _attribution_needs(data):
    """出典と帰属の節に要る語（台帳の上流とライセンスから作る）"""
    needs = []
    for row in data.get("upstreams") or []:
        needs.append(row.get("copyright"))
        needs.append(provenance.holder(row.get("copyright")))
        needs.append(row.get("url"))
        needs.extend(row.get("former_urls") or [])
        needs.append(row.get("commit_short"))
    for row in data.get("licenses") or []:
        if row.get("uri"):
            needs.append(row.get("uri"))
    return [need for need in needs if need]


def _verbatim(book, ft_id, body):
    """固定文の ID の逐語が body にあるか。正本に無い ID は無いものとして扱う（fail-closed）"""
    expected = book.texts.get(ft_id)
    return bool(expected) and expected in body


def command_names(root):
    """配布物の commands/ の直下の .md の名前（拡張子なし。辞書順）"""
    names = set()
    for item in distribution.snapshot(root):
        parts = item.rel.split("/")
        if len(parts) == 2 and parts[0] == "commands" and parts[1].endswith(".md"):
            names.add(parts[1][: -len(".md")])
    return sorted(names)


def check(root=None, rel=README):
    root = distribution.pin(root)
    text = distribution.text_of(root, rel)
    if text is None:
        return [distribution.violation(rel, 0, "readme.missing", "README が無い")]
    book, problems = fixed_text.load_book(root)
    if book is None:
        return problems
    title = "# " + classc.PLUGIN_NAME
    if text.split("\n", 1)[0] != title:
        problems.append(distribution.violation(rel, 1, "readme.title", "題（1 行目の H1）が「%s」でない（題はプラグインの名前）" % title))
    top = top_part(text)
    for ft_id in TOP_IDS:
        if not _verbatim(book, ft_id, top):
            problems.append(distribution.violation(rel, 1, "readme.fixed_text", "冒頭の節に %s が逐語で無い（概要）" % ft_id))
    sentences = top_sentences(text)
    if sentences > TOP_MAX_SENTENCES:
        problems.append(distribution.violation(rel, 1, "readme.overview", "冒頭の節の文が %d あり、%d を超える（概要は 1〜3 文。用途と限界は「%s」の節へ）" % (sentences, TOP_MAX_SENTENCES, BEFORE_USE)))
    problems.extend(order_problems(text, rel))
    for keyword, ids, words in SECTIONS:
        found = section(text, keyword)
        if found is None:
            problems.append(distribution.violation(rel, 0, "readme.section", "見出しに「%s」を含む節が無い" % keyword))
            continue
        line, body = found
        for ft_id in ids:
            if not _verbatim(book, ft_id, body):
                problems.append(distribution.violation(rel, line, "readme.fixed_text", "「%s」の節に %s が逐語で無い（1 行に書く）" % (keyword, ft_id)))
        for word in words:
            if word not in body:
                problems.append(distribution.violation(rel, line, "readme.section", "「%s」の節に「%s」が無い" % (keyword, word)))
    data, ledger_problems = provenance.load(root)
    found = section(text, ATTRIBUTION_HEADING)
    if found is not None:
        # 固定文（FT-C3）は出典台帳によらず確かめる
        for ft_id in ATTRIBUTION_IDS:
            if not _verbatim(book, ft_id, found[1]):
                problems.append(distribution.violation(rel, found[0], "readme.fixed_text",
                                                       "「%s」の節に %s が逐語で無い（1 行に書く）" % (ATTRIBUTION_HEADING, ft_id)))
    if found is None:
        problems.append(distribution.violation(rel, 0, "readme.section", "見出しに「%s」を含む節が無い" % ATTRIBUTION_HEADING))
    elif data is None:
        problems.extend(ledger_problems)
    else:
        line, body = found
        for need in _attribution_needs(data) + list(ATTRIBUTION_WORDS):
            if need not in body:
                problems.append(distribution.violation(rel, line, "readme.attribution", "「%s」の節に「%s」が無い（付録 B の 9.2）" % (ATTRIBUTION_HEADING, need)))
    for word in README_WORDS:
        if word not in text:
            problems.append(distribution.violation(rel, 0, "readme.attribution", "ライセンスの節に「%s」の語（再配布時は同様の表示が要る）が無い" % word))
    for name in command_names(root):
        spelled = "/%s:%s" % (classc.PLUGIN_NAME, name)
        if not re.search(re.escape(spelled) + r"(?![A-Za-z0-9_-])", text):
            problems.append(distribution.violation(rel, 0, "readme.command", "コマンド %s が README に書かれていない（提供機能と使い方に足す）" % spelled))
    return problems
