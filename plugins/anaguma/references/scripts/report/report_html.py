# HTML の報告書（Report_{対象の名前}_yyyyMMdd.html）
# - 顧客への報告とエンジニアの確認の両方に使う 1 ファイル。中身は詳細（detail.md）と同じ部品（findings.py・sections.py）から作る。
#   Markdown の変換はしない（台帳の値から直接組み立てる）
# - 構成: 表紙（帳票）→ 結論（件数・読み方・注記）→ まず直すこと → 指摘一覧（指摘の下に該当箇所。絞り込み）→ 指摘の詳細 →
#   調べた範囲と調べていない範囲（網羅の状況）→ 受容と撤回 → 付録（実施概要・見方・用語・版・出典）。追従する目次から、どの指摘にも
#   移れる。黙って省かない: 上位の提言に入らない指摘・推定の箇所・絞り込み中であることを必ず示し、印刷では隠した物も出す
# - 1 ファイルで完結する。見た目（assets/css/report.css）と動き（assets/js/report.js）を中に埋め込み、外部の読み込みをしない。
#   CSP（meta）で、埋め込んだ 2 つのハッシュのほかは、スクリプト・スタイル・画像・通信・フォームの送信のどれも動かないようにする
# - 文はどれも _line か _block を通す（隠し文字を印に → 伏せる → HTML のエスケープ）。対象・エージェント・利用者の文を、タグ・
#   URL・id・スクリプトにしない（属性に入れるのは、エスケープした升目の説明〔title〕だけ）。リンクは links.py の決まった形の URL と、台帳の ID から作るページの中の場所だけ
# - 提出前の確認（FT-L）と契約の未確認の警告（FT-W）は、受託側が顧客に渡す前に見る物なので、ここには入れない（画面と詳細に出す）
# - ローカルの絶対パスを入れない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import hashlib
import html
import os
import re

from core import BBError, fixedtext, paths, safe_io, schema
from ledger import severity, state_map
from report import findings as findings_mod
from report import links, mask
from report.parts import Code, Command, Entry, Field, Heading, Links, Mark, Para, Prose, Table, Text

CSS_FILE = ("assets", "css", "report.css")
JS_FILE = ("assets", "js", "report.js")
ASSET_MAX_BYTES = 256 * 1024
FOLD_ROWS = 15  # これより行の多い表は折りたたむ（印刷のときは開く）
OPEN_SPOTS = 1  # 該当箇所がこの数までの指摘は、初めから開いておく
# 升目の頭文字と CSS の名前（重大度・状態）。推定の箇所は頭文字の後ろに ? を付ける
LEVEL_MARKS = {"critical": "C", "high": "H", "medium": "M", "low": "L"}
NO_LEVEL_MARK = "未"  # 未分類・未評価
TENTATIVE_MARK = "?"
STATE_CLASSES = {"open": "st-open", "fix_pending": "st-pending", "fixed": "st-fixed"}
DONE_MARK = "済"
TRUST_LABELS = (("confirmed", "追跡済み・再現済み"), ("tentative", "推定"))
PLACES_SHOWN = 5  # 「まず直すこと」に並べる場所の数（残りは件数）
# 指摘の見出し表のうち、該当箇所の値を集めた行（検索の対象から外す。箇所ごとの値で絞り込めるように）
TALLY_ROWS = frozenset(("該当箇所", "重大度", "確度", "状態"))
# 目次と節（id, 見出し, 目次での短い見出し）。指摘の詳細の下には指摘と該当箇所が並ぶ
SECTIONS = (
    ("conclusion", "結論", "結論"),
    ("first", "まず直すこと", "まず直すこと"),
    ("index", "指摘一覧", "指摘一覧"),
    ("details", "指摘の詳細", "指摘の詳細"),
    ("coverage", "調べた範囲と調べていない範囲（網羅の状況）", "調べた範囲（網羅の状況）"),
    ("decisions", "受容と撤回", "受容と撤回"),
    ("appendix", "付録", "付録"),
)
IN_COVERAGE = "一覧は「調べた範囲と調べていない範囲」"  # 未実施の一覧の場所の案内
BELOW = "下の「未実施の観点」"  # 「調べた範囲と調べていない範囲」の中での案内
_FINDING_ID = re.compile(schema.FINDING_ID)


def _asset(parts):
    """埋め込む資産の本文。閉じタグを含む物は使わない（途中で終わって、残りが本文として読まれないように）"""
    path = os.path.join(paths.plugin_root(), *parts)
    try:
        text = safe_io.read_text(path, max_bytes=ASSET_MAX_BYTES)
    except (safe_io.SafeIOError, UnicodeDecodeError):
        raise BBError("HTML の報告書の資産を読めません: " + "/".join(parts), exit_code=1)
    text = "\n" + text.replace("\r\n", "\n").strip("\n") + "\n"
    if "</" in text or "<!--" in text:
        raise BBError("HTML の報告書の資産に使えない綴りがあります: " + "/".join(parts), exit_code=1)
    return text


def _digest(text):
    return "'sha256-%s'" % base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def _level_class(level):
    return "s-" + (level if level in LEVEL_MARKS else "none")


def _state(spot):
    """該当箇所の状態（属性に書く語。一覧の 3 つのほかは未対応として扱う）"""
    return spot.state if spot.state in STATE_CLASSES else "open"


def _level(spot):
    """該当箇所の重大度（属性に書く語。一覧のほかは未評価として扱う）"""
    return spot.level if spot.level in findings_mod.LEVELS else "unrated"


class Markup(str):
    """組み立て済みの HTML（文としてエスケープしない）"""


class Page(object):
    """1 つの報告書のページ。texts は埋め込んだ文（伏せた後・エスケープの前。書く前の最後の走査に使う）"""

    def __init__(self, report):
        self.r = report
        self.texts = []

    # ---- 文の埋め込み ----

    def _line(self, text):
        """1 行の文（空白は 1 つに）"""
        plain = mask.one_line(str(text))
        self.texts.append(plain)
        return html.escape(plain, quote=True)

    def _block(self, text):
        """複数行の文（改行はそのまま）"""
        plain = mask.mask(mask.scrub(str(text))).strip("\n")
        self.texts.append(plain)
        return html.escape(plain, quote=True)

    def _link(self, shown, url):
        """外部の資料へのリンク（links.py の作った https の URL だけ。ほかは文だけ）"""
        if not isinstance(url, str) or not url.startswith("https://"):
            return self._line(shown)
        return '<a class="ext" href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (html.escape(url, quote=True), self._line(shown))

    # ---- 部品 ----

    def _item(self, item):
        """箇条の 1 件（<li> の中身と、付ける class）"""
        if isinstance(item, Text):
            return self._line(item.text), None
        if isinstance(item, Entry):
            return "%s%s" % (self._line(item.text), self._list(item.items)), None
        label = '<span class="k">%s</span>' % self._line(item.label)
        if isinstance(item, Field):
            return label + self._line(item.text), None
        if isinstance(item, Mark):
            return "%s<code>%s</code>" % (label, self._line(item.text)), None
        if isinstance(item, Command):
            return "%s<code>%s</code>" % (label, self._line(item.text)), "cmd"
        if isinstance(item, Links):
            return label + "・".join(self._link(shown, url) for shown, url in item.items), None
        if isinstance(item, Prose):
            return '%s<div class="prose">%s</div>' % (label, self._block(item.text)), None
        if isinstance(item, Code):
            return "%s<pre tabindex=\"0\"><code>%s</code></pre>" % (label, self._code(item)), None
        raise BBError("HTML に書けない部品です: " + type(item).__name__, exit_code=1)

    def _code(self, item):
        """コード。差分は、足した行と消した行に印（行頭の + と -）と色を付ける"""
        body = self._block(item.text)
        if item.lang != "diff":
            return body
        out = []
        for line in body.split("\n"):
            kind = "add" if line.startswith("+") else "del" if line.startswith("-") else None
            out.append("<span%s>%s</span>" % (' class="%s"' % kind if kind else "", line or " "))
        return "".join(out)

    def _list(self, items):
        rows = []
        for item in items:
            body, name = self._item(item)
            # 命令の行は親の全 ID を並べるので、検索の対象から外す（data-skip）
            rows.append("<li%s>%s</li>" % (' class="%s" data-skip' % name if name else "", body))
        return '<ul class="items">%s</ul>' % "".join(rows) if rows else ""

    def _table(self, table, caption=None):
        head = "".join('<th scope="col">%s</th>' % self._line(name) for name in table.head)
        rows = "".join(
            "<tr><th scope=\"row\" class=\"plain\">%s</th>%s</tr>" % (self._line(row[0]), "".join("<td>%s</td>" % self._line(value) for value in row[1:])) for row in table.rows
        )
        title = "<caption>%s</caption>" % self._line(caption) if caption else ""
        return '<div class="scroll"><table>%s<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (title, head, rows)

    # 小見出し → id（ほかの節から移れるように）
    ANCHORS = {"用語": "terms"}

    def _flow(self, items, level=3):
        """節の部品の並び（小見出し・段落・表・箇条）。行の多い表は、小見出しを付けた折りたたみに入れる"""
        out = []
        pending = []
        heading = None

        def flush():
            if pending:
                out.append(self._list(pending))
                del pending[:]

        for item in items:
            if isinstance(item, (Heading, Para, Table)):
                flush()
            if isinstance(item, Heading):
                heading = item.text
                anchor = ' id="%s"' % self.ANCHORS[item.text] if item.text in self.ANCHORS else ""
                out.append("<h%d%s>%s</h%d>" % (level, anchor, self._line(item.text), level))
            elif isinstance(item, Para):
                out.append("<p>%s</p>" % self._line(item.text))
            elif isinstance(item, Table):
                body = self._table(item)
                if len(item.rows) > FOLD_ROWS:
                    body = '<details class="fold"><summary>%s（%d 件）を開く</summary>%s</details>' % (self._line(heading or "表"), len(item.rows), body)
                out.append(body)
            else:
                pending.append(item)
        flush()
        return "".join(out)

    def _form(self, rows, skip=frozenset()):
        """帳票（見出しのセルと値のセル。値は文か、組み立て済みの Markup）。skip の行は検索の対象から外す"""
        cells = []
        for name, value in rows:
            mark = " data-skip" if name in skip else ""
            cells.append("<dt%s>%s</dt><dd%s>%s</dd>" % (mark, self._line(name), mark, value if isinstance(value, Markup) else self._line(value)))
        return '<dl class="form">%s</dl>' % "".join(cells)

    # ---- 升目と重大度 ----

    @staticmethod
    def _letter(level, tentative, fixed=False):
        if fixed:
            return DONE_MARK
        return LEVEL_MARKS.get(level, NO_LEVEL_MARK) + (TENTATIVE_MARK if tentative else "")

    def _box(self, spot):
        """該当箇所の升目（重大度の頭文字と、状態の塗り方。読み上げない飾り。意味は隣の文か _facts で読ませる）"""
        state = _state(spot)
        letter = self._letter(spot.level, self._trust(spot) == "tentative", state == "fixed")
        return '<span class="sq %s %s" aria-hidden="true">%s</span>' % (_level_class(spot.level), STATE_CLASSES[state], letter)

    def _facts(self, spot):
        """該当箇所の重大度・確度・状態の文"""
        return "重大度 %s・確度 %s・状態 %s" % (severity.label(spot.level), state_map.confidence_label(spot.confidence), self.r.spot_status(spot))

    def _square(self, spot):
        """該当箇所への升目のリンク（指摘の見出しに並べる）"""
        place = self._spot_id(spot)
        return '<a class="box" href="#%s" data-s="%s" title="%s">%s<span class="vh">%s（%s）</span></a>' % (
            place, place, self._line("%s %s（%s）" % (spot.number, spot.place, self._facts(spot))), self._box(spot), spot.number, self._line(self._facts(spot))
        )

    def _places(self, spots, limit=None, filtered=True):
        """該当箇所の並び（升目・番号・所在。それぞれの箇所へのリンク）。推定と、直しかけ・直した箇所は、語でも示す（確かめた範囲も）。
        filtered=False は、一覧の絞り込みに合わせて隠さない所（「まず直すこと」）"""
        rows = []
        for spot in spots[:limit]:
            words = ["推定"] if self._trust(spot) == "tentative" else []
            words += [self.r.spot_status(spot)] if _state(spot) != "open" else []
            place = self._spot_id(spot)
            rows.append(
                '<li%s><a href="#%s">%s<span class="no">%s</span> <span class="place">%s</span></a><span class="vh">%s</span>%s</li>'
                % (' data-s="%s"' % place if filtered else "", place, self._box(spot), spot.number, self._line(spot.place), self._line(self._facts(spot)),
                   ' <span class="note" aria-hidden="true">%s</span>' % self._line("・".join(words)) if words else "")
            )
        return Markup('<ul class="places">%s</ul>' % "".join(rows))

    def _mark(self, level, tentative=False):
        """重大度の印（文字の横に置く飾り。読み上げない）"""
        return '<span class="sq %s" aria-hidden="true">%s</span>' % (_level_class(level), self._letter(level, tentative))

    def _spoken_mark(self, level, tentative=False):
        """重大度の印と、読み上げの文（横に重大度の語を書かない所）"""
        return '%s<span class="vh">%s</span>' % (self._mark(level, tentative), self._line("重大度 %s%s。" % (severity.label(level), "（推定）" if tentative else "")))

    def _severity(self, level):
        return '<span class="sev">%s%s</span>' % (self._mark(level), self._line(severity.label(level)))

    @staticmethod
    def _spot_id(spot):
        return "f" + spot.number

    # ---- 節 ----

    def _cover(self):
        r = self.r
        m = r.m
        mode = r.mode_text()
        rows = [("対象", r.display_name()), ("対象の版", r.revision_text()), ("資産の区分", r.asset_label(None))]
        if r.customer:
            rows += [("顧客", r.customer["name"]), ("承諾の参照", r.customer["document_ref"]), ("承諾の記録", r.customer["recorded_day"])]
        rows += [("実行", mode), ("作成", r.created_text()), ("実行 ID", m["run_id"])]
        if m["previous_report"]:
            rows.append(("前回の報告書", r.previous_text()))
        return (
            '<header class="cover"><h1>セキュリティ診断 報告書</h1><p class="target">%s</p>'
            '<p class="handling" role="note"><strong>取扱注意</strong>%s</p>%s</header>'
            % (self._line(r.display_name()), self._line(fixedtext.get("FT-F1")), self._form(rows))
        )

    def _counts(self):
        """重大度 × 状態の表（該当箇所の数）"""
        table = self.r.counts()
        columns = findings_mod.STATE_LABELS
        states = ("open", "fix_pending", "fixed", "accepted")
        head = "".join('<th scope="col" class="num">%s</th>' % self._line(columns[state]) for state in states)
        rows = []
        totals = dict((state, 0) for state in states)
        for level in findings_mod.LEVELS:
            row = table[level]
            if level not in LEVEL_MARKS and not any(row.values()):
                continue
            cells = "".join('<td class="num%s">%d</td>' % ("" if row[state] else " zero", row[state]) for state in states)
            rows.append('<tr><th scope="row">%s</th>%s</tr>' % (self._severity(level), cells))
            for state in states:
                totals[state] += row[state]
        total = "".join('<td class="num">%d</td>' % totals[state] for state in states)
        rows.append('<tr class="total"><th scope="row">合計</th>%s</tr>' % total)
        return (
            '<div class="scroll"><table class="counts"><caption>該当箇所（問題のある場所）の数（重大度と状態）</caption><thead><tr><th scope="col">重大度</th>%s</tr></thead><tbody>%s</tbody></table></div>'
            % (head, "".join(rows))
        )

    def _conclusion(self):
        r = self.r
        reading = [Text(fixedtext.get(ft)) for ft in ("FT-C1", "FT-C2", "FT-C3")]
        return (
            '<p class="lead">%s</p><p class="lead">%s<a href="#coverage">調べた範囲と調べていない範囲</a>を見てください。</p>%s<p class="small">%s</p>'
            '<h3>この結果の読み方</h3>%s<p>語の意味は<a href="#terms">用語</a>にあります。</p><h3>注記</h3>%s'
            % (
                self._line(r.conclusion()),
                self._line(r.coverage_sentence()),
                self._counts(),
                self._line(r.count_note()),
                self._list(reading),
                self._list(r.note_items(IN_COVERAGE, contract=False)),
            )
        )

    def _first(self):
        r = self.r
        contents = dict((content.number, content) for content in r.contents)
        rows = []
        for item in r.recommendation_items():
            # 該当箇所の中身（所在の文など）は、同じ番号の SpotContent から取る
            by_number = dict((spot.number, spot) for spot in contents[item["number"]].spots)
            spots = [by_number[spot.number] for spot in item["spots"]]
            more = "<p>ほか %d か所</p>" % (len(spots) - PLACES_SHOWN) if len(spots) > PLACES_SHOWN else ""
            form = [("誰が", item["who"]), ("目安", item["when"]), ("場所", Markup(self._places(spots, PLACES_SHOWN, filtered=False) + more))]
            if item["fixed"]:
                form.append(("修正が入った版（照会元の値）", item["fixed"]))
            if item["unsure"]:
                unsure = [by_number[spot.number] for spot in item["unsure"]]
                more = "<p>ほか %d か所</p>" % (len(unsure) - PLACES_SHOWN) if len(unsure) > PLACES_SHOWN else ""
                form.append(("人が確かめてから直す場所", Markup(self._places(unsure, PLACES_SHOWN, filtered=False) + more)))
            form.append(("放置したときの影響", item["impact"]))
            rows.append(
                '<li><div><p class="what">%s <a href="#f%d">%s</a></p>%s</div></li>'
                % (self._spoken_mark(item["level"]), item["number"], self._line(item["what"]), self._form(form))
            )
        out = ['<ol class="first">%s</ol><p class="small">%s。</p>' % ("".join(rows), self._line(r.first_note())) if rows else "<p>%s</p>" % self._line("確度が「追跡済み」以上の、直していない指摘は 0 件です。推定の指摘と調べていない範囲は、下の一覧で確かめてください。")]
        rest = r.remaining_groups()
        if rest:
            names = "・".join('<a href="#f%d">指摘 %d</a>' % (group.number, group.number) for group in rest)
            out.append('<p>ここに挙げたほかに、直していない指摘が %d 件あります: %s。<a href="#index">指摘一覧</a>で確かめてください。</p>' % (len(rest), names))
        follow = r.follow_up_items()
        if follow:
            out.append("<h3>診断の担当者が続けて行うこと</h3>")
            out.append(self._list([Entry(item["what"], [Field("目安", item["when"]), Field("放置したときの影響", item["impact"])]) for item in follow]))
        return "".join(out)

    def _filter(self):
        """絞り込み（report.js が動くときだけ見せる）。報告書にある値だけを選べるようにする"""
        spots = [spot for content in self.r.contents for spot in content.spots]
        levels = [level for level in findings_mod.LEVELS if any(_level(spot) == level for spot in spots)]
        states = [state for state in STATE_CLASSES if any(_state(spot) == state for spot in spots)]
        trusts = [(key, name) for key, name in TRUST_LABELS if any(self._trust(spot) == key for spot in spots)]
        axes = (
            ("重大度", "level", [(level, severity.label(level)) for level in levels]),
            ("状態", "state", [(state, findings_mod.STATE_LABELS[state]) for state in states]),
            ("確度", "trust", trusts),
        )
        boxes = []
        for title, name, values in axes:
            if len(values) < 2:
                boxes += ['<input type="checkbox" name="%s" value="%s" checked hidden>' % (name, value) for value, _shown in values]
                continue
            inputs = "".join('<label><input type="checkbox" name="%s" value="%s" checked> %s</label>' % (name, value, self._line(shown)) for value, shown in values)
            boxes.append("<fieldset><legend>%s</legend>%s</fieldset>" % (title, inputs))
        return (
            '<form class="filter" id="filter" role="search" hidden>'
            '<label class="q" for="q">探す<input type="search" id="q" autocomplete="off" placeholder="パス・ID・観点・CWE・CVE など"></label>'
            '<div class="axes">%s</div>'
            '<p class="result"><output id="hits" for="q" aria-live="polite"></output><button type="reset" class="btn">絞り込みを解除する</button></p></form>' % "".join(boxes)
        )

    @staticmethod
    def _trust(spot):
        return "tentative" if spot.confidence == "tentative" else "confirmed"

    def _index(self):
        contents = self.r.contents
        if not contents:
            accepted = "%s（<a href=\"#decisions\">受容と撤回</a>）" % self._line(self.r.accepted_sentence()) if self.r.accepted else ""
            return '<p>指摘は 0 件です。%s安全の証明ではありません。調べていない範囲は「<a href="#coverage">調べた範囲と調べていない範囲</a>」を見てください。</p>' % accepted
        bodies = []
        for title, group in (
            ("確認済み（経路を追えたか再現できた箇所があるものと、直したもの）", [content for content in contents if not content.waiting]),
            ("人の確認待ち（直していない箇所が、どれも推定のもの）", [content for content in contents if content.waiting]),
        ):
            if not group:
                continue
            rows = []
            for content in group:
                rows.append(
                    '<tr data-f="f%d"><th scope="row">%d</th><td class="title"><a href="#f%d">%s</a>%s</td>'
                    '<td data-label="重大度">%s</td><td data-label="状態">%s</td></tr>'
                    % (
                        content.number,
                        content.number,
                        content.number,
                        self._line(content.title),
                        self._places(content.spots),
                        self._severity(content.level),
                        self._line(dict(content.rows)["状態"]),
                    )
                )
            bodies.append('<tbody><tr class="group"><th scope="rowgroup" colspan="4">%s</th></tr>%s</tbody>' % (self._line(title), "".join(rows)))
        head = "".join('<th scope="col">%s</th>' % name for name in ("番号", "指摘と該当箇所", "重大度", "状態"))
        return '<p>%s</p>%s<div class="scroll"><table class="index"><thead><tr>%s</tr></thead>%s</table></div>%s' % (
            self._line("同じ内容の指摘を 1 つにまとめ、該当箇所をその下に並べています。並び順は KEV の掲載、EPSS、重大度の順で、直した指摘だけのものは後ろです。"),
            self._filter(),
            head,
            "".join(bodies),
            self._legend(contents),
        )

    def _legend(self, contents):
        """升目の見方（報告書にある物だけ）"""
        spots = [spot for content in contents for spot in content.spots]
        cells = []
        for level in findings_mod.LEVELS:
            if any(_level(spot) == level for spot in spots):
                cells.append("<span>%s%s</span>" % (self._mark(level), self._line(severity.label(level))))
        for state, name in (("open", "塗り = 未対応"), ("fix_pending", "枠だけ = 修正確認待ち"), ("fixed", "済 = 修正確認済み")):
            if any(_state(spot) == state for spot in spots):
                letter = DONE_MARK if state == "fixed" else "H"
                cells.append('<span><span class="sq s-high %s" aria-hidden="true">%s</span>%s</span>' % (STATE_CLASSES[state], letter, self._line(name)))
        if any(self._trust(spot) == "tentative" for spot in spots):
            cells.append('<span><span class="sq s-high" aria-hidden="true">H?</span>%s</span>' % self._line("? = 推定（人の確認が要る）"))
        return '<div class="legend">%s</div>' % "".join(cells)

    def _spot(self, content, spot):
        rows = []
        for finding_id, what, level, confidence, status in spot.rows:
            anchor = ' id="%s"' % finding_id if _FINDING_ID.fullmatch(finding_id) else ""
            rows.append(
                '<tr%s><td class="fit"><code>%s</code></td><td>%s</td><td>%s</td><td class="fit">%s</td><td>%s</td></tr>'
                % (anchor, self._line(finding_id), self._line(what), self._severity(level), self._line(state_map.confidence_label(confidence)), self._line(status))
            )
        head = "".join('<th scope="col">%s</th>' % name for name in ("ID", "観点・助言", "重大度", "確度", "状態"))
        body = ['<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, "".join(rows))]
        names = dict((row[0], row[1]) for row in spot.rows)
        for heading, blocks in (
            ("根拠", spot.basis),
            ("重大度の根拠", spot.severity),
            ("修正案", spot.remedy),
            ("回帰テスト手順", spot.tests),
            ("不確実性", spot.uncertainty),
        ):
            if not blocks:
                continue
            body.append('<h5>%s<span class="vh">（%s）</span></h5>' % (heading, spot.number))
            for block in blocks:
                if block.ids:
                    owner = "・".join("%s（%s）" % (finding_id, names.get(finding_id, "")) for finding_id in block.ids)
                    body.append('<p class="owner">%s</p>' % self._line(owner))
                body.append(self._list(block.items))
        place = self._spot_id(spot)
        return (
            '<details class="spot" id="%s" data-level="%s" data-state="%s" data-trust="%s"%s><summary><span class="no">%s</span><span class="place">%s</span>'
            '<span class="status">%s<span>確度: %s</span><span>状態: %s</span></span></summary><div class="body">%s</div></details>'
            % (
                place,
                _level(spot),
                _state(spot),
                self._trust(spot),
                " open" if len(content.spots) <= OPEN_SPOTS else "",
                spot.number,
                self._line(spot.place),
                self._severity(spot.level),
                self._line(state_map.confidence_label(spot.confidence)),
                self._line(findings_mod.STATE_LABELS[_state(spot)]),
                "".join(body),
            )
        )

    def _finding(self, content):
        number = content.number
        out = [
            '<article class="finding" id="f%d"><header><h3><a href="#f%d">指摘 %d</a>%s</h3><p class="marks" data-skip>%s</p></header>'
            % (number, number, number, self._line(content.title), "".join(self._square(spot) for spot in content.spots)),
            self._form(content.rows, TALLY_ROWS),
        ]
        for heading, items in (("要点", content.overview), ("影響", content.impact), ("修正方針", content.remedy), ("確かめ方", content.verify), ("見ていない範囲", content.unseen)):
            if items:
                out.append("<h4>%s</h4>%s" % (heading, self._list(items)))
        related = [Links("基準", tuple(content.references))] if content.references else []
        packages = links.package_links(content.group)
        related += [packages] if packages else []
        related += content.attributions
        if related:
            out.append('<div class="sources"><h4>関連する資料</h4>%s</div>' % self._list(related))
        out.append('<div class="spots"><h4>該当箇所（%d か所）</h4>%s</div>' % (len(content.spots), "".join(self._spot(content, spot) for spot in content.spots)))
        out.append('<p class="back" data-skip><a href="#index">指摘一覧へ戻る</a></p></article>')
        return "".join(out)

    def _details(self):
        contents = self.r.contents
        if not contents:
            return "<p>指摘は 0 件です。%s</p>" % self._line(self.r.accepted_sentence()) if self.r.accepted else "<p>指摘は 0 件です。</p>"
        many = sum(len(content.spots) for content in contents) > OPEN_SPOTS
        button = '<p><button type="button" class="btn" id="toggle" hidden>該当箇所をすべて開く</button></p>' if many else ""
        # 絞り込み中であることを、一覧から離れた所でも示す（report.js が中身を入れて見せる）
        notice = '<p class="filtered" id="filtered" hidden><span id="filtered-text"></span> <button type="reset" form="filter" class="btn">絞り込みを解除する</button></p>'
        return notice + button + "".join(self._finding(content) for content in contents)

    def _undone(self):
        """終わっていないこと: 取り込みの終わっていない packet・判定できていない再確認の対象と、未実施の観点の表（題名と理由。多ければ折りたたむ）"""
        body = self._list(self.r.undone_items(viewpoints=False))
        rows = self.r.undone_rows()
        if not rows:
            return body
        return body + self._flow([Heading("未実施の観点"), Table(("観点 ID", "観点", "調べていない理由"), rows, ())])

    def _coverage(self):
        r = self.r
        rows = r.outside_rows(reasons_at=BELOW, list_at="下の「診断の種類」", attention_at="下の「読めなかった・注意」")
        fixed = [Text(fixedtext.get("FT-R1")), Text(fixedtext.get("FT-R2"))]
        return "<p>%s</p>%s%s%s%s" % (
            self._line(r.coverage_sentence()),
            self._list(fixed),
            self._table(Table(("範囲", "件数", "扱い"), rows, ()), "調べていない範囲"),
            self._undone(),
            self._flow(r.coverage_items()),
        )

    def _appendix(self):
        r = self.r
        return '<h3>実施概要</h3>%s<h3>重大度・確度・伏せた値の見方</h3>%s<div class="sources">%s</div>' % (
            self._list(r.overview_items()),
            self._list(r.legend_items()),
            self._flow(r.appendix_items()),
        )

    # ---- 目次とページ ----

    def _toc(self):
        subs = []
        for content in self.r.contents:
            spots = "".join(
                '<li data-s="%s"><a href="#%s"><span class="n">%s</span><span>%s</span></a></li>' % (self._spot_id(spot), self._spot_id(spot), spot.number, self._line(spot.place))
                for spot in content.spots
            )
            subs.append(
                '<li data-f="f%d"><a href="#f%d">%s<span class="n">%d</span><span>%s</span></a><ol class="subs">%s</ol></li>'
                % (content.number, content.number, self._spoken_mark(content.level, content.waiting), content.number, self._line(content.title), spots)
            )
        rows = []
        for section_id, _title, short in SECTIONS:
            inner = '<ol class="subs">%s</ol>' % "".join(subs) if section_id == "details" and subs else ""
            rows.append('<li><a href="#%s">%s</a>%s</li>' % (section_id, short, inner))
        return (
            '<nav class="toc" id="toc" aria-labelledby="toc-title"><button type="button" class="toc-close" id="toc-close">閉じる</button>'
            '<h2 id="toc-title">目次</h2><ol>%s</ol></nav><button type="button" class="toc-open" id="toc-open" aria-controls="toc" aria-expanded="false">目次</button>' % "".join(rows)
        )

    def _print_toc(self):
        """印刷と PDF だけに出す目次（表紙の後ろ。節と指摘。画面と読み上げには出さない）"""
        rows = []
        for section_id, title, _short in SECTIONS:
            subs = ""
            if section_id == "details" and self.r.contents:
                subs = "<ol>%s</ol>" % "".join(
                    '<li><a href="#f%d">指摘 %d %s（%s%s）</a></li>' % (content.number, content.number, self._line(content.title), self._line(severity.label(content.level)), "・推定" if content.waiting else "")
                    for content in self.r.contents
                )
            rows.append('<li><a href="#%s">%s</a>%s</li>' % (section_id, title, subs))
        return '<div class="print-toc"><h2>目次</h2><ol>%s</ol></div>' % "".join(rows)

    def build(self):
        """ページの全体"""
        css, script = _asset(CSS_FILE), _asset(JS_FILE)
        policy = "default-src 'none'; style-src %s; script-src %s; base-uri 'none'; form-action 'none'" % (_digest(css), _digest(script))
        body = {
            "conclusion": self._conclusion(),
            "first": self._first(),
            "index": self._index(),
            "details": self._details(),
            "coverage": self._coverage(),
            "decisions": self._flow(self.r.suppression_items()),
            "appendix": self._appendix(),
        }
        sections = "".join('<section class="section" id="%s"><h2>%s</h2>%s</section>\n' % (section_id, title, body[section_id]) for section_id, title, _short in SECTIONS)
        title = self._line("セキュリティ診断 報告書 %s" % self.r.display_name())
        return (
            '<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
            '<meta http-equiv="Content-Security-Policy" content="%s">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="referrer" content="no-referrer">\n'
            '<meta name="robots" content="noindex, nofollow, noarchive">\n<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n'
            '<a class="skip" href="#conclusion">本文へ移る</a>\n%s\n<main class="page">\n%s\n%s\n%s</main>\n<script>%s</script>\n</body>\n</html>\n'
            % (html.escape(policy, quote=True), title, css, self._toc(), self._cover(), self._print_toc(), sections, script)
        )


def build(report):
    """(HTML の本文, 埋め込んだ文の並び)。後ろは書く前の最後の走査に使う"""
    page = Page(report)
    text = page.build()
    return text, page.texts
