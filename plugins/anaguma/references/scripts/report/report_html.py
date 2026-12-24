# HTML の報告書（Report_{対象の名前}_yyyyMMdd.html）
# - 顧客への報告とエンジニアの確認の両方に使う 1 ファイル。中身は詳細（detail.md）と同じ部品（findings.py・sections.py）から作る。
#   Markdown の変換はしない（台帳の値から直接組み立てる）
# - 構成: 表紙（対象・取扱注意・顧客・作成日）→ 結論（最初に行うこと・場所の地図・調べた範囲・読み方）→ まず直すこと → 指摘一覧（絞り込み）→
#   指摘の詳細 → 調べた範囲と調べていない範囲（網羅の状況）→ 受容と撤回 → 付録（実施概要・見方・用語・出典）。追従する目次から、
#   どの指摘にも移れる。黙って省かない: 上位の提言に入らない指摘・推定の箇所・絞り込み中であることを必ず示し、印刷では隠した物も出す
# - 場所の地図: 1 マス = 該当箇所 1 か所。要ること（直す・確かめてから直す・再確認を待つ）の行に、重大度の色と頭文字のマスを並べ、
#   押すとその場所へ移る。同じマスを、目次・一覧・指摘の見出し・該当箇所の見出しにも使う
# - 本文は「起こり得ること・直し方・コード」に絞る。どの指摘にも同じ断りは、詳細の初めに 1 回だけ書く。ID・確度・重大度の根拠・
#   検証の記録などは「記録」に折りたたむ（印刷のときは開く）。AI が書いた文には、見出しの横に必ず印を付ける。推定の断りだけは
#   折りたたみに入れず、指摘の見出しの下に必ず出す（確かめる前に、直す依頼に使われないように）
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
import collections
import hashlib
import html
import os
import re

from core import BBError, fixedtext, paths, safe_io, schema
from ledger import severity, state_map
from report import findings as findings_mod
from report import grouping, links, mask
from report.parts import Code, Command, Entry, Field, Heading, Links, Mark, Para, Prose, Table, Text

CSS_FILE = ("assets", "css", "report.css")
JS_FILE = ("assets", "js", "report.js")
ASSET_MAX_BYTES = 256 * 1024
FOLD_ROWS = 12  # これより行の多い表と、これより多い並びは折りたたむ（印刷のときは開く）
OPEN_SPOTS = 3  # 該当箇所がこの数までの指摘は、どの箇所も初めから開いておく（多い指摘は初めの 1 か所だけ）
MAP_SIZES = ((30, ""), (120, " mid"))  # 場所の地図のマスの大きさ（この数までの class。超えたら small）
# 升目の頭文字と CSS の名前（重大度・状態）。推定の箇所は頭文字の後ろに ? を付ける
LEVEL_MARKS = {"critical": "C", "high": "H", "medium": "M", "low": "L"}
NO_LEVEL_MARK = "未"  # 未分類・未評価
TENTATIVE_MARK = "?"
STATE_CLASSES = {"open": "st-open", "fix_pending": "st-pending", "fixed": "st-fixed"}
DONE_MARK = "済"
TRUST_LABELS = (("confirmed", "追跡済み・再現済み"), ("tentative", "推定"))
PLACES_SHOWN = 5  # 「まず直すこと」に並べる場所の数（残りは件数）
# 指摘の見出し表のうち、見出しの所に出す行（残りは「記録」に入れる）。どれも箇所ごとの値を集めた物なので、検索の対象から外す
HEAD_ROWS = frozenset(("該当箇所", "重大度", "確度", "状態"))
# HTML での短い見出し。AI が書いた文であることは、見出しの横の印（AI_TEXT・AI_PLAN）で必ず示す
AI_TEXT = "AI の説明・未検証"
AI_PLAN = "AI の案・未検証"
SHORT_LABELS = {
    findings_mod.QUOTE_LABEL: ("コード", None),
    findings_mod.RATIONALE_LABEL: ("なぜ問題か", AI_TEXT),
    findings_mod.NOTE_LABEL: ("検証の注記", AI_TEXT),
    findings_mod.WITHDRAWN_LABEL: ("誤検知の原因", AI_TEXT),
}
PLAN_LABELS = {"差分": "修正案（差分）"}  # AI の案の見出しのうち、そのままでは何の差分か分からない物
# 見出し（「起こり得ること」「直し方」）と同じ意味なので、HTML では見出しを付けずに文だけを出す部品
BARE_LABELS = frozenset((findings_mod.IMPACT_LABEL, findings_mod.FIX_LABEL))
# 本文に要らない「無い」の知らせ（「記録」に入れる）
QUIET = frozenset((Text(findings_mod.NO_PROPOSAL), Field(findings_mod.TEST_LABEL, "案がありません")))
# どの指摘にも同じ断り（詳細の初めに 1 回だけ書く）
COMMON_NOTES = (Text(findings_mod.IMPACT_NOTE), Text(findings_mod.UNCHANGED_NOTE))
# 見出しを短くした（「一般に」「参考」を外した）分を、ここで断る
GENERAL_NOTE = "「起こり得ること」と、「直し方」の初めの文は、観点ごとの一般的な説明です（参考）。この対象で実際に起きるかは、確度が「再現済み」の物のほかは試していません"
_ALSO_HEAD, _ALSO_TAIL = findings_mod.ALSO_IMPACT_LABEL.split("%s")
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
NOTHING_LEFT = "安全の証明ではありません。調べていない範囲があります（下の「調べた範囲」）。"  # 直っていない指摘が 0 件のとき
ONLY_GUESSES = "どれも推定（まだ確かめていない指摘）です。診断の担当者が確かめるまで、直す依頼に使わないでください。"  # 推定の指摘だけのとき
# 重大度の英語の横に添える語（IPA の CVSS v3 の深刻度の語。頭文字だけでは、専門でない読み手に重さが伝わらない）
LEVEL_WORDS = {"critical": "緊急", "high": "重要", "medium": "警告", "low": "注意"}
# 場所の地図の行に添える説明
NEED_NOTES = {
    findings_mod.NEED_FIX: "弱点の場所を確かめました",
    findings_mod.NEED_CONFIRM: "診断の担当者が、先に確かめます",
    findings_mod.NEED_RECHECK: "直したことを、まだ確かめていません",
}
# 再確認の結果の、平易な 1 文（後ろに、記録のままの結果と理由を続ける）
RECHECK_WORDS = {
    "resolved": "直ったことを確かめました。確かめた範囲は、下の行のとおりです。",
    "partial": "一部だけ直っています。",
    "unresolved": "まだ直っていません。",
    "indeterminate": "直ったかどうかを決められませんでした。直った数には入れていません。",
}
RECHECK_LIKELY = "修正は入っている見込みですが、動いている環境での確かめが済んでいないので、「修正確認済み」にしていません。"
RETEST_SHOWN = "再確認の命令（診断の担当者が、新しいセッションで使う"  # 顧客の側が打つ命令と読まれないようにする
NEVER_FOLDED = frozenset(("用語",))  # 結論からのリンクの先なので、行が多くても折りたたまない小見出し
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


def _distinct_names(values):
    out = []
    for value in values:
        out += [value] if value not in out else []
    return out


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

    def _label(self, label):
        """見出し（HTML での短い言い方と、AI が書いた物の印）"""
        shown, tag = SHORT_LABELS.get(label, (label, None))
        rest = ""
        if findings_mod.PROPOSAL_NOTE in label:
            shown, _note, rest = label.partition(findings_mod.PROPOSAL_NOTE)
            shown, tag = PLAN_LABELS.get(shown, shown), AI_PLAN
        elif label.startswith(_ALSO_HEAD) and label.endswith(_ALSO_TAIL):
            shown = "「%s」では" % label[len(_ALSO_HEAD) : -len(_ALSO_TAIL)]
        elif label.startswith(findings_mod.RETEST_HEAD):
            shown = RETEST_SHOWN + label[len(findings_mod.RETEST_HEAD) :]
        out = '<span class="k">%s</span>' % self._line(shown)
        if tag:
            out += ' <span class="ai">%s</span>' % self._line(tag)
        return out + (' <span class="where">%s</span>' % self._line(rest.strip("（）")) if rest else "")

    def _value(self, item):
        """見出しのある 1 行の部品の中身"""
        if isinstance(item, Field):
            return self._line(item.text)
        if isinstance(item, (Mark, Command)):
            return "<code>%s</code>" % self._line(item.text)
        if isinstance(item, Links):
            return '<span class="sep">・</span>'.join(self._link(shown, url) for shown, url in item.items)
        raise BBError("HTML に書けない部品です: " + type(item).__name__, exit_code=1)

    def _figure(self, item):
        """複数行の部品（コードと、エージェント・利用者の文）"""
        if isinstance(item, Prose):
            return '<div class="said"><p class="cap">%s</p><div class="prose">%s</div></div>' % (self._label(item.label), self._block(item.text))
        return '<figure class="code"><figcaption>%s</figcaption><pre tabindex="0"><code>%s</code></pre></figure>' % (self._label(item.label), self._code(item))

    def _code(self, item):
        """コード。引用には対象のファイルの行番号を、差分には足した行と消した行の印（行頭の + と -）と色を付ける。改行は文字としても残す
        （スタイルを外して表示する所や、文だけを取り出す道具で、行がつながらないように）"""
        plain = mask.mask(mask.scrub(str(item.text)))
        self.texts.append(plain)
        numbered = item.start is not None and plain.count("\n") == item.text.count("\n")
        lines = (plain[:-1] if plain.endswith("\n") else plain).split("\n")
        if not numbered:
            while len(lines) > 1 and not lines[0]:
                lines.pop(0)
        out = []
        for index, line in enumerate(lines):
            kind = ("add" if line.startswith("+") else "del" if line.startswith("-") else None) if item.lang == "diff" else None
            mark = ' data-n="%d"' % (item.start + index) if numbered else ""
            out.append("<span%s%s>%s\n</span>" % (' class="%s"' % kind if kind else "", mark, html.escape(line, quote=True)))
        return "".join(out)

    def _list(self, items, bare=False):
        """部品の並び。見出しのある 1 行の物は 2 列の組、文は段落（続けば箇条）、複数行の物は見出しつきのまとまりにする。
        bare=True は、上の見出しと同じ意味の見出し（BARE_LABELS）を省く"""
        out, run = [], []

        def flush():
            if not run:
                return
            if isinstance(run[0], (Text, Entry)):
                rows = [self._line(item.text) + (self._list(item.items) if isinstance(item, Entry) else "") for item in run]
                if len(rows) == 1 and isinstance(run[0], Text):
                    out.append("<p>%s</p>" % rows[0])
                else:
                    out.append('<ul class="items">%s</ul>' % "".join("<li>%s</li>" % row for row in rows))
            else:
                # 命令の行は親の全 ID を並べるので、検索の対象から外す（data-skip）
                rows = ["<div%s><dt>%s</dt><dd>%s</dd></div>" % (' class="cmd" data-skip' if isinstance(item, Command) else "", self._label(item.label), self._value(item)) for item in run]
                out.append('<dl class="pairs">%s</dl>' % "".join(rows))
            del run[:]

        for item in items:
            if isinstance(item, (Prose, Code)):
                flush()
                out.append(self._figure(item))
                continue
            if isinstance(item, Field) and item.label in BARE_LABELS:
                if not bare:
                    flush()
                    out.append(self._figure(Prose(item.label, item.text)))
                    continue
                item = Text(item.text)
            if run and isinstance(run[0], (Text, Entry)) != isinstance(item, (Text, Entry)):
                flush()
            run.append(item)
        flush()
        return "".join(out)

    def _fold(self, title, body, name="fold"):
        """折りたたみ（印刷のときは開く）"""
        return '<details class="%s"><summary>%s</summary><div class="inside">%s</div></details>' % (name, self._line(title), body)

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
                body = self._list(pending)
                count = sum(1 for item in pending if isinstance(item, Entry)) or len(pending)
                out.append(self._fold("%d 件の一覧" % count, body) if len(pending) > FOLD_ROWS else body)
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
                if len(item.rows) > FOLD_ROWS and heading not in NEVER_FOLDED:
                    body = self._fold("%d 件の一覧" % len(item.rows), body)
                out.append(body)
            else:
                pending.append(item)
        flush()
        return "".join(out)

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
        name = _level_class(spot.level) + " " + STATE_CLASSES[state] + (" guess" if self._trust(spot) == "tentative" and state != "fixed" else "")
        return '<span class="sq %s" aria-hidden="true">%s</span>' % (name, letter)

    def _facts(self, spot):
        """該当箇所の重大度・確度・状態の文"""
        return "重大度 %s・確度 %s・状態 %s" % (severity.label(spot.level), state_map.confidence_label(spot.confidence), self.r.spot_status(spot))

    def _square(self, spot, filtered=True):
        """該当箇所への升目のリンク（場所の地図と、指摘の見出し）。filtered=False は、一覧の絞り込みで隠さない所（場所の地図。マスの下に番号も書く）"""
        place = self._spot_id(spot)
        return '<a class="box" href="#%s"%s title="%s">%s%s<span class="vh">%s（%s）</span></a>' % (
            place,
            ' data-s="%s"' % place if filtered else "",
            self._line("%s %s（%s）" % (spot.number, spot.place, self._facts(spot))),
            self._box(spot),
            "" if filtered else '<span class="no" aria-hidden="true">%s</span>' % spot.number,
            spot.number,
            self._line(self._facts(spot)),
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
        return '<ul class="places">%s</ul>' % "".join(rows)

    def _mark(self, level, tentative=False):
        """重大度の印（文字の横に置く飾り。読み上げない）"""
        return '<span class="sq %s%s" aria-hidden="true">%s</span>' % (_level_class(level), " guess" if tentative else "", self._letter(level, tentative))

    def _spoken_mark(self, level, tentative=False):
        """重大度の印と、読み上げの文（横に重大度の語を書かない所）"""
        return '%s<span class="vh">%s</span>' % (self._mark(level, tentative), self._line("重大度 %s%s。" % (severity.label(level), "（推定）" if tentative else "")))

    def _severity(self, level):
        """重大度の札（色と語）"""
        return '<span class="lv %s">%s</span>' % (_level_class(level), self._line(severity.label(level)))

    @staticmethod
    def _spot_id(spot):
        return "f" + spot.number

    # ---- 節 ----

    def _cover(self):
        r = self.r
        revision, note = r.revision()
        rows = [("顧客", r.customer["name"], None)] if r.customer else []
        rows += [("作成", r.created_text(), None), ("対象の版", revision, note)]
        # 読み手がすぐに要らない照会用の値は、小さな 1 行にまとめる（結論を最初の画面に入れるため）
        small = [("承諾の参照", r.customer["document_ref"]), ("承諾の記録", r.customer["recorded_day"])] if r.customer else []
        small += [("実行", r.mode_text()), ("実行 ID", r.m["run_id"])]
        small += [("前回の報告書", r.previous_text())] if r.m["previous_report"] else []
        cells = "".join(
            "<div><dt>%s</dt><dd>%s%s</dd></div>" % (self._line(name), self._line(value), "<small>%s</small>" % self._line(more) if more else "") for name, value, more in rows
        )
        refs = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (self._line(name), self._line(value)) for name, value in small)
        return (
            '<header class="cover"><p class="handling" role="note"><strong>取扱注意</strong><span>%s</span></p>'
            '<h1><span class="kind">セキュリティ診断 報告書</span> <span class="target">%s</span></h1><dl class="meta">%s</dl><dl class="refs">%s</dl></header>'
            % (self._line(fixedtext.get("FT-F1")), self._line(r.display_name()), cells, refs)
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
            '<div class="scroll"><table class="counts"><caption class="vh">該当箇所（問題のある場所）の数（重大度と状態）</caption><thead><tr><th scope="col">重大度</th>%s</tr></thead><tbody>%s</tbody></table></div>'
            % (head, "".join(rows))
        )

    def _headline(self):
        """結論の見出し（直っていない指摘の数）"""
        return "直っていない指摘は %d 件です" % len(self.r.active_groups())

    def _map(self):
        """場所の地図: 1 マス = 該当箇所 1 か所。要ることごとの行に、重大度の高い順に並べ、押すとその場所へ移る。対応を見送った数も同じ表に置く"""
        r = self.r
        by_number = dict((spot.number, spot) for content in r.contents for spot in content.spots)
        rows = [(label, NEED_NOTES[need], [by_number[spot.number] for spot in spots]) for need, label, spots in r.needs()]
        left = sum(len(spots) for _label, _note, spots in rows)
        done = [spot for content in r.contents for spot in content.spots if _state(spot) == "fixed"]
        if done:
            # どこまで確かめたか（静的だけなど）を、必ず添える
            rows.append(("修正確認済みの場所", "・".join(_distinct_names(r.spot_status(spot) for spot in done)), done))
        size = next((name for limit, name in MAP_SIZES if len(by_number) <= limit), " small")
        out = [
            '<tr><th scope="row">%s<small>%s</small></th><td class="n"><b>%d</b> か所</td><td class="cells"><div class="cells-in">%s</div></td></tr>'
            % (self._line(label), self._line(note), len(spots), "".join(self._square(spot, filtered=False) for spot in sorted(spots, key=lambda spot: findings_mod.LEVELS.index(_level(spot)))))
            for label, note, spots in rows
        ]
        if r.accepted:
            out.append(
                '<tr><th scope="row">対応を見送ったもの（受容）<small>直したものではありません</small></th><td class="n"><b>%d</b> 件</td>'
                '<td class="cells">承認した人の役割・理由・期限は、<a href="#decisions">受容と撤回</a>にあります。</td></tr>' % len(r.accepted)
            )
        if not out:
            return ""
        # 指摘の数（見出し）と場所の数（マス）の関係を、図の前に書く
        caption = "1 マスが 1 か所です。マスから、その場所へ移れます。" if by_number else "対応を見送った数"
        if left:
            caption = "場所で数えると %d か所です（1 つの指摘に、場所が 2 つ以上あることがあります）。" % left + caption
        return '<table class="map%s"><caption%s>%s</caption><tbody>%s</tbody></table>%s' % (
            size, "" if by_number else ' class="vh"', self._line(caption), "".join(out), self._legend(r.contents) if by_number else ""
        )

    def _share(self):
        """調べた範囲の図（観点表の項目 1 つが 1 マス）と文。診断の報告書のほかは文だけ"""
        r = self.r
        shares = r.coverage_shares()
        figure = ""
        if shares:
            names = ("判定できた", "未実施", "対象外")
            kinds = ("done", "undone", "outside")
            dots = "".join('<i class="%s"></i>' % kind for kind, count in zip(kinds, shares) for _index in range(count))
            keys = "".join('<li><i class="%s" aria-hidden="true"></i>%s <b>%d</b></li>' % (kind, name, count) for kind, name, count in zip(kinds, names, shares))
            figure = '<div class="dots" aria-hidden="true">%s</div><ul class="keys">%s</ul>' % (dots, keys)
        return '<div class="share"><h3>調べた範囲</h3>%s<p>%s<a href="#coverage">調べた範囲と調べていない範囲</a>を見てください。</p></div>' % (figure, self._line(r.coverage_sentence()))

    def _lead(self):
        """見出しと重大度の札の下の文: 最初に行うこと（提言の 1 件め）。0 件のときと推定だけのときは、その断り"""
        r = self.r
        if not r.active_groups():
            return '<p class="lead">%s</p>' % self._line(NOTHING_LEFT)
        items = r.recommendation_items()
        if not items:
            return '<p class="lead">%s</p>' % self._line(ONLY_GUESSES)
        item = items[0]
        return '<p class="lead"><b>最初に行うこと</b><a href="#f%d">%s</a>（%s・%s）。%s。</p>' % (
            item["number"], self._line(item["what"]), self._line(item["when"]), self._line(item["who"]), self._line(item["impact"])
        )

    def _conclusion(self):
        r = self.r
        levels = collections.Counter(findings_mod.level_of(group.views) for group in r.active_groups())
        chips = "".join(
            '<li>%s<span class="word">%s</span><b>%d</b> 件</li>' % (self._severity(level), LEVEL_WORDS.get(level, ""), levels[level]) for level in findings_mod.LEVELS if levels[level]
        )
        reading = [Text(r.method_sentence())] + [Text(fixedtext.get(ft)) for ft in ("FT-C1", "FT-C2", "FT-C3")]
        figures = '%s<p class="small">%s</p>' % (self._counts(), self._line(r.count_note()))
        return "%s%s%s%s%s%s" % (
            '<ul class="levels" aria-label="指摘ごとの、いちばん高い重大度">%s</ul>' % chips if chips else "",
            self._lead(),
            self._map(),
            '<div class="halves">%s<div class="reading"><h3>この結果の読み方</h3>%s<p>語の意味は<a href="#terms">用語</a>にあります。</p></div></div>' % (self._share(), self._list(reading)),
            '<div class="notes"><h3>注記</h3>%s</div>' % self._list(r.note_items(IN_COVERAGE, contract=False)),
            self._fold("件数の表（重大度と状態）", figures),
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
            body = "%s%s" % (self._places(spots, PLACES_SHOWN, filtered=False), more)
            if item["fixed"]:
                body += '<p class="fixed"><b>%s</b> %s</p>' % (self._line(findings_mod.FIXED_IN_LABEL), self._line(item["fixed"]))
            if item["unsure"]:
                unsure = [by_number[spot.number] for spot in item["unsure"]]
                more = "<p>ほか %d か所</p>" % (len(unsure) - PLACES_SHOWN) if len(unsure) > PLACES_SHOWN else ""
                body += '<div class="unsure"><p>診断の担当者が確かめてから直す場所（推定）</p>%s%s</div>' % (self._places(unsure, PLACES_SHOWN, filtered=False), more)
            rows.append(
                '<li class="%s"><div class="what"><h3><a href="#f%d">%s</a> %s</h3><p>%s。</p>%s</div><dl class="who"><div><dt>目安</dt><dd>%s</dd></div><div><dt>誰が</dt><dd>%s</dd></div></dl></li>'
                % (_level_class(item["level"]), item["number"], self._line(item["what"]), self._severity(item["level"]), self._line(item["impact"]), body, self._line(item["when"]), self._line(item["who"]))
            )
        out = ['<ol class="first">%s</ol><p class="small">%s。</p>' % ("".join(rows), self._line(r.first_note(labelled=False))) if rows else "<p>%s</p>" % self._line("確度が「追跡済み」以上の、直していない指摘は 0 件です。推定の指摘と調べていない範囲は、下の一覧で確かめてください。")]
        rest = r.rest_items()
        if rest:
            # 上の提言と足すと、見出しの「直っていない指摘」の数になる（推定だけの指摘も落とさない）
            rows = "".join(
                '<li><a href="#f%d"><span class="no">%d</span><span class="t">%s</span></a><span class="tags">%s%s</span><span class="when">%s</span></li>'
                % (item["number"], item["number"], self._line(item["title"]), self._severity(item["level"]), '<span class="guess-word">推定</span>' if item["waiting"] else "", self._line(item["when"]))
                for item in rest
            )
            out.append('<h3>ほかの、直っていない指摘（%d 件）</h3><ul class="rest">%s</ul>' % (len(rest), rows))
        follow = r.follow_up_items()
        if follow:
            out.append("<h3>診断の担当者が続けて行うこと</h3>")
            rows = "".join("<li><p>%s</p><p class=\"small\">目安: %s。%s。</p></li>" % (self._line(item["what"]), self._line(item["when"]), self._line(item["impact"])) for item in follow)
            out.append('<ul class="follow">%s</ul>' % rows)
        return "".join(out)

    def _filter(self):
        """絞り込み（report.js が動くときだけ見せる）。報告書にある値だけを選べるようにする。何も選ばない欄は絞り込まない（初めは全部を表示）"""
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
                continue
            inputs = "".join(
                '<label%s><input type="checkbox" name="%s" value="%s"><span>%s</span></label>' % (' class="%s"' % _level_class(value) if name == "level" else "", name, value, self._line(shown))
                for value, shown in values
            )
            boxes.append("<fieldset><legend>%s</legend>%s</fieldset>" % (title, inputs))
        return (
            '<form class="filter" id="filter" role="search" hidden>'
            '<label class="q" for="q">探す<input type="search" id="q" autocomplete="off" placeholder="パス・ID・観点・CWE・CVE など"></label>'
            '%s'
            '<p class="result"><output id="hits" for="q" aria-live="polite"></output><button type="reset" class="btn">絞り込みを解除する</button></p></form>'
            % ('<div class="axes">%s</div><p class="hint">選んだものだけを表示します。何も選ばない欄は、全部を表示します。</p>' % "".join(boxes) if boxes else "")
        )

    @staticmethod
    def _trust(spot):
        """該当箇所の確度（属性に書く語）。未対応で残っているのが推定だけの箇所は、同じ場所の直しかけの指摘が追跡済みでも、推定として扱う
        （場所の地図の行と、マスの「?」を合わせる）"""
        return "tentative" if spot.confidence == "tentative" or findings_mod.need_of(spot.spot) == findings_mod.NEED_CONFIRM else "confirmed"

    def _index(self):
        contents = self.r.contents
        if not contents:
            accepted = "%s（<a href=\"#decisions\">受容と撤回</a>）" % self._line(self.r.accepted_sentence()) if self.r.accepted else ""
            return '<p>指摘は 0 件です。%s安全の証明ではありません。調べていない範囲は「<a href="#coverage">調べた範囲と調べていない範囲</a>」を見てください。</p>' % accepted
        bodies = []
        for title, group in (
            ("弱点を確かめた指摘（経路を追えたか再現できた箇所があるものと、直したもの）", [content for content in contents if not content.waiting]),
            ("これから確かめる指摘（直していない箇所が、どれも推定のもの）", [content for content in contents if content.waiting]),
        ):
            if not group:
                continue
            rows = []
            for content in group:
                rows.append(
                    '<tr class="%s" data-f="f%d"><th scope="row">%d<span class="vh"> %s</span></th><td class="title"><a href="#f%d">%s</a>%s</td>'
                    '<td class="lv-cell">%s</td><td class="state">%s</td></tr>'
                    % (
                        _level_class(content.level),
                        content.number,
                        content.number,
                        self._line(content.title),
                        content.number,
                        self._line(content.title),
                        self._places(content.spots),
                        self._severity(content.level),
                        "".join("<span>%s</span>" % self._line(part) for part in dict(content.rows)["状態"].split("・")),
                    )
                )
            bodies.append('<tbody><tr class="group"><th scope="rowgroup" colspan="4">%s</th></tr>%s</tbody>' % (self._line(title), "".join(rows)))
        head = "".join('<th scope="col">%s</th>' % name for name in ("番号", "指摘と該当箇所", "重大度", "状態"))
        return '<p class="small">%s</p>%s<table class="index"><thead><tr>%s</tr></thead>%s</table>' % (
            self._line("同じ内容の指摘を 1 つにまとめ、該当箇所をその下に並べています。並び順は KEV の掲載、EPSS、重大度の順で、直した指摘だけのものは後ろです。"),
            self._filter(),
            head,
            "".join(bodies),
        )

    def _legend(self, contents):
        """マスの見方（報告書にある物だけ）"""
        spots = [spot for content in contents for spot in content.spots]
        cells = []
        shown = set(_level(spot) for spot in spots if _state(spot) != "fixed")  # 直した箇所のマスは、重大度の色を持たない
        for level in findings_mod.LEVELS:
            if level in shown:
                word = LEVEL_WORDS.get(level)
                cells.append("<span>%s%s</span>" % (self._mark(level), self._line(severity.label(level) + ("（%s）" % word if word else ""))))
        for state, name in (("open", "塗り = 未対応"), ("fix_pending", "枠だけ = 修正確認待ち"), ("fixed", "済 = 修正確認済み")):
            if any(_state(spot) == state for spot in spots):
                letter = DONE_MARK if state == "fixed" else ""  # 塗り方の見本なので、重大度の色と頭文字を使わない
                cells.append('<span><span class="sq s-none %s" aria-hidden="true">%s</span>%s</span>' % (STATE_CLASSES[state], letter, self._line(name)))
        if any(self._trust(spot) == "tentative" for spot in spots):
            cells.append('<span><span class="sq s-none guess" aria-hidden="true">?</span>%s</span>' % self._line("点線と ? = 推定（まだ確かめていない）"))
        return '<div class="legend">%s</div>' % "".join(cells)

    def _record(self, spot, quiet):
        """該当箇所の記録（ID の表・重大度の根拠・確度の根拠と検証）。本文の後ろに折りたたむ"""
        rows = []
        for finding_id, what, level, confidence, status in spot.rows:
            anchor = ' id="%s"' % finding_id if _FINDING_ID.fullmatch(finding_id) else ""
            rows.append(
                '<tr%s><td class="fit"><code>%s</code></td><td>%s</td><td>%s</td><td class="fit">%s</td><td>%s</td></tr>'
                % (anchor, self._line(finding_id), self._line(what), self._severity(level), self._line(state_map.confidence_label(confidence)), self._line(status))
            )
        head = "".join('<th scope="col">%s</th>' % name for name in ("ID", "観点・助言", "重大度", "確度", "状態"))
        body = ['<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, "".join(rows))]
        shown = set(item for block in spot.recheck for item in block.items if not isinstance(item, Mark))
        for heading, blocks in (("重大度の根拠", [] if grouping.package_of(spot.spot.view) else spot.severity), ("確度の根拠と検証", spot.uncertainty)):
            inner = []
            for block in blocks:
                items = [item for item in block.items if item not in shown]
                if items:
                    inner.append(self._owner(spot, block.ids) + self._list(items))
            if inner:
                body.append("<h5>%s</h5>%s" % (heading, "".join(inner)))
        if quiet:
            body.append("<h5>修正案とテスト案</h5>%s" % "".join(self._owner(spot, ids) + self._list(items) for ids, items in quiet.items()))
        return self._fold("%s の記録（ID・確度・重大度の根拠）" % spot.number, "".join(body), "fold record")

    def _owner(self, spot, ids):
        """1 か所に指摘が 2 件以上あるときの、どの指摘の中身かの見出し（全部に共通なら空）。推定の指摘だけの中身なら、その印を付ける"""
        if not ids:
            return ""
        names = dict((row[0], row[1]) for row in spot.rows)
        guesses = frozenset(row[0] for row in spot.rows if row[3] == "tentative")
        return '<p class="owner">%s%s</p>' % (
            self._line("・".join(_distinct_names(names.get(finding_id, finding_id) for finding_id in ids))),
            ' <span class="guess-word">推定</span>' if guesses.issuperset(ids) else "",
        )

    def _recheck(self, spot, block):
        """再確認の結果のまとまり: 平易な 1 文 → 記録のままの結果と理由（理由コードは「記録」に出す）"""
        items = [item for item in block.items if not isinstance(item, Mark)]
        if not items:
            return ""
        view = next(view for view in spot.spot.views if view["regression"] and (not block.ids or view["id"] in block.ids))
        word = RECHECK_LIKELY if self.r.dynamic_not_performed(view) else RECHECK_WORDS.get(view["regression"].get("result"), "")
        return '<div class="said recheck"><p class="cap">再確認の結果</p>%s<div class="small"><p>%s</p>%s</div></div>' % (
            "<p>%s</p>" % self._line(word) if word else "", self._line(items[0].text), self._list(items[1:])
        )

    def _spot(self, content, spot, opened):
        """該当箇所: コード → なぜ問題か → 修正案（指摘が 2 件以上なら、指摘ごとに）→ 記録。依存は、助言ごとの値と原典へのリンクを本文に出す"""
        blocks, quiet = collections.OrderedDict(), collections.OrderedDict()
        advisories = spot.severity if grouping.package_of(spot.spot.view) else []
        for part in (spot.basis, advisories, spot.remedy, spot.tests):
            for block in part:
                for item in block.items:
                    if item in QUIET or (isinstance(item, Field) and item.label == findings_mod.ABSENT_LABEL):
                        quiet.setdefault(block.ids, []).append(item)
                    else:
                        blocks.setdefault(block.ids, []).append(item)
        rechecks = dict((block.ids, block) for block in spot.recheck)
        for ids in rechecks:
            blocks.setdefault(ids, [])
        body = [
            self._owner(spot, ids) + self._list(items) + (self._recheck(spot, rechecks[ids]) if ids in rechecks else "")
            for ids, items in sorted(blocks.items(), key=lambda pair: bool(pair[0]))
        ]
        state = _state(spot)
        words = '<span class="guess-word">推定</span>' if self._trust(spot) == "tentative" else ""
        return (
            '<details class="spot %s" id="%s" data-level="%s" data-state="%s" data-trust="%s"%s><summary>%s<span class="no">%s</span><span class="place">%s</span>'
            '<span class="status">%s<span>%s%s</span></span></summary><div class="body">%s%s</div></details>'
            % (
                _level_class(spot.level),
                self._spot_id(spot),
                _level(spot),
                state,
                self._trust(spot),
                " open" if opened else "",
                self._box(spot),
                spot.number,
                self._line(spot.place),
                self._severity(spot.level),
                words,
                self._line(self.r.spot_status(spot)),
                "".join(body),
                self._record(spot, quiet),
            )
        )

    def _caution(self, content):
        """推定の箇所がある指摘の断り。折りたたみの中だけに置かず、見出しの下に出す"""

        def names(spots):
            more = "・ほか %d か所" % (len(spots) - PLACES_SHOWN) if len(spots) > PLACES_SHOWN else ""
            return "・".join(spot.number for spot in spots[:PLACES_SHOWN]) + more

        waiting = [spot for spot in content.spots if findings_mod.has_waiting(spot.spot)]
        unsure = [spot for spot in waiting if self._trust(spot) == "tentative"]
        mixed = [spot for spot in waiting if spot not in unsure]  # 直す指摘と推定の指摘が、同じ場所にある
        text = ""
        if unsure:
            subject = "この指摘" if content.waiting else names(unsure) + " "
            text = "%sは推定です（まだ確かめていません）。診断の担当者が確かめるまで、直す依頼に使わないでください。" % subject
        if mixed:
            text += "%s には、直す指摘のほかに、推定の指摘もあります（該当箇所の中の「推定」の印）。" % names(mixed)
        return '<p class="caution" data-skip>%s</p>' % self._line(text) if text else ""

    def _finding(self, content):
        number = content.number
        rows = dict(content.rows)
        notes = frozenset(COMMON_NOTES)
        # 「この観点に当たる記述を N か所で検出しました」は見出しの行と同じ中身なので、自社のコードの指摘では出さない
        skip = 0 if content.group.kind == grouping.KIND_PACKAGE else 1
        overview = [item for item in content.overview[skip:] if not (isinstance(item, Field) and item.label == findings_mod.DETECTION_LABEL)]
        verify = [item for item in content.verify if not (isinstance(item, Field) and item.label == findings_mod.VERIFY_LABEL)]
        record = [Field(name, value) for name, value in content.rows if name not in HEAD_ROWS]
        record += [item for item in content.overview[skip:] + content.verify if item not in overview and item not in verify]
        if content.group.kind == grouping.KIND_PACKAGE:
            overview = overview + content.unseen  # 到達性を確かめていないことは、直すかどうかの判断に要るので、その場にも出す
        related = [Links("基準", tuple(content.references))] if content.references else []
        packages = links.package_links(content.group)
        related += [packages] if packages else []
        related += content.attributions
        many = len(content.spots) > OPEN_SPOTS
        squares = "".join(self._square(spot) for spot in content.spots) if len(content.spots) > 1 else ""
        return "".join((
            '<article class="finding %s" id="f%d"><header><h3><a class="num" href="#f%d"><span class="vh">指摘 </span>%d</a> <span class="title">%s</span></h3>' % (_level_class(content.level), number, number, number, self._line(content.title)),
            '<p class="facts" data-skip>%s<span>%s</span><span>%s</span><span>%s</span></p>'
            % (self._severity(content.level), self._line(rows["該当箇所"]), self._line(rows["状態"]), self._line("確度: " + findings_mod.confidence_tally(content))),
            self._caution(content),
            '<p class="marks" data-skip>%s</p>' % squares if squares else "",
            "</header>",
            '<div class="brief"><div class="problem"><h4>起こり得ること</h4>%s%s</div><div class="answer"><h4>直し方</h4>%s</div></div>'
            % (self._list([item for item in content.impact if item not in notes], bare=True), '<div class="small">%s</div>' % self._list(overview) if overview else "", self._list([item for item in content.remedy if item not in notes], bare=True)),
            '<div class="spots"><h4>該当箇所</h4>%s</div>' % "".join(self._spot(content, spot, not many or index == 0) for index, spot in enumerate(content.spots)),
            '<div class="verify"><h4>直した後の確かめ方</h4>%s</div>' % self._list(verify) if verify else "",
            '<div class="sources"><h4>関連する資料</h4>%s</div>' % self._list(related) if related else "",
            self._fold("指摘 %d の記録（観点と基準など）" % number, self._list(record), "fold record"),
            '<p class="back" data-skip><a href="#index">指摘一覧へ戻る</a></p></article>',
        ))

    def _details(self):
        contents = self.r.contents
        if not contents:
            return "<p>指摘は 0 件です。%s</p>" % self._line(self.r.accepted_sentence()) if self.r.accepted else "<p>指摘は 0 件です。</p>"
        many = any(len(content.spots) > OPEN_SPOTS for content in contents)
        button = '<p><button type="button" class="btn" id="toggle" hidden>該当箇所をすべて開く</button></p>' if many else ""
        # 絞り込み中であることを、一覧から離れた所でも示す（report.js が中身を入れて見せる）
        notice = '<p class="filtered" id="filtered" hidden><span id="filtered-text"></span> <button type="reset" form="filter" class="btn">絞り込みを解除する</button></p>'
        # どの指摘にも同じ断りは、ここに 1 回だけ書く（指摘ごとにくり返さない）
        found = set(item.text for content in contents for item in content.unseen)
        areas = [area for area in findings_mod.UNSEEN_OF if findings_mod.UNSEEN_LABELS[area] in found]
        # 見ていない範囲は分野で違うので、2 つ以上なら、どの分野の指摘の話かを書く
        unseen = [Text(("%s: " % findings_mod.UNSEEN_OF[area] if len(areas) > 1 else "") + findings_mod.UNSEEN_LABELS[area]) for area in areas]
        shared = [Text("コードの引用は、対象のファイルと照合し、秘密と個人情報を伏せたものです。「%s」「%s」の印がある文は AI が書いたもので、確かめていません" % (AI_TEXT, AI_PLAN))]
        common = '<div class="notes"><h3>どの指摘にも共通すること</h3>%s</div>' % self._list(shared + [Text(GENERAL_NOTE)] + list(COMMON_NOTES) + unseen)
        return common + notice + button + "".join(self._finding(content) for content in contents)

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
        # 初めの小見出しより前の文（網羅の状況の 1 行など）は表の前に、顧客の環境への動的確認の断りは小見出しを付けて表の後ろに置く
        dynamic = r.customer_dynamic_items()
        items = [item for item in r.coverage_items() if item not in dynamic]
        lead = next((index for index, item in enumerate(items) if isinstance(item, Heading)), len(items))
        return "<p>%s</p>%s%s%s%s%s" % (
            self._line(r.coverage_sentence()),
            self._flow(items[:lead]),
            self._list(fixed),
            self._table(Table(("範囲", "件数", "扱い"), rows, ()), "調べていない範囲"),
            self._undone(),
            self._flow(([Heading("顧客の環境への動的確認")] + dynamic if dynamic else []) + items[lead:]),
        )

    def _appendix(self):
        r = self.r
        def ordered(items):
            """見出しのある行を先に、文だけの行を後に（同じ種類の中の順は保つ）"""
            return sorted(items, key=lambda item: isinstance(item, Text))

        return '<h3>実施概要</h3>%s<h3>重大度・確度・伏せた値の見方</h3>%s<div class="small-print">%s</div>' % (
            self._list(ordered(r.overview_items(operator=False))),
            self._list(ordered(r.legend_items())),
            self._flow([Heading("この報告書について")] + r.appendix_items()),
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
            '<p class="name"><b>%s</b> セキュリティ診断 報告書</p><h2 class="vh" id="toc-title">目次</h2><ol>%s</ol></nav>'
            '<button type="button" class="toc-open" id="toc-open" aria-controls="toc" aria-expanded="false"><b>目次</b> <span id="toc-now"></span></button>' % (self._line(self.r.display_name()), "".join(rows))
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
        def heading(section_id, title):
            """節の見出し（結論は数の文。後ろの括弧の言い換えは小さく）"""
            if section_id == "conclusion":
                return self._line(self._headline())
            head, sep, rest = title.partition("（")
            return head + ('<span class="sub">%s%s</span>' % (sep, rest) if sep else "")

        sections = "".join('<section class="section" id="%s"><h2>%s</h2>%s</section>\n' % (section_id, heading(section_id, title), body[section_id]) for section_id, title, _short in SECTIONS)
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
