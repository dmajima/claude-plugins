# HTML の報告書（Report_{対象の名前}_yyyyMMdd.html）
# - 顧客への報告とエンジニアの確認の両方に使う 1 ファイル。中身は詳細（detail.md）と同じ部品（findings.py・sections.py）から作る。
#   Markdown の変換はしない（台帳の値から直接組み立てる）
# - 構成: 表紙 → outline.py の章立て（1 総括 → 2 診断の概要 → 3 診断結果 → 4 指摘の詳細 → 5 診断範囲 → 付録）。章と節の名前は詳細・要約と
#   同じ。追従する目次から、どの章・節・指摘にも移れる。黙って省かない: 優先対応事項に入らない指摘の数・推定の該当箇所・絞り込み中である
#   ことを必ず示し、印刷では隠した物も出す
# - 顧客に渡す形なので、診断担当者だけが使う物（理由コード・検証 7 問の結果・観点表の説明文・受託側の手元の記録）は入れない（詳細にある。
#   除くのは findings.for_customer と、sections の operator=False）
# - 該当箇所の図: 1 マス = 該当箇所 1 か所。状態ごとの行に、重大度の色と頭文字のマスを並べ、押すとその該当箇所へ移る。同じマスを、目次・一覧・
#   指摘の見出し・該当箇所の見出しにも使う
# - どの指摘にも同じ断りは、4 章の初めに 1 回だけ書く。ID・重大度の根拠・確度の根拠は「判定の根拠」に折りたたむ（印刷のときは開く）。
#   AI が書いた文には、見出しの横に必ず印を付ける。推定の断りだけは折りたたみに入れず、指摘の見出しの下に必ず出す（確認の前に、修正の
#   依頼に使われないように）。総括の留意事項は、行が多くても折りたたまない
# - どの指摘にも、対応内容・対応の目安・担当を出す（総括の優先対応事項は上位だけなので、残りを一覧と指摘の見出しで引けるように）
# - 1 ファイルで完結する。見た目と動き（skills/audit-report/assets/ の css/report.css と js/report.js）を中に埋め込み、外部の読み込みをしない。
#   CSP（meta）で、埋め込んだ 2 つのハッシュのほかは、スクリプト・スタイル・画像・通信・フォームの送信のどれも動かないようにする
# - 文はどれも _line か _block を通す（隠し文字を印に → 伏せる → HTML のエスケープ）。対象・エージェント・利用者の文を、タグ・
#   URL・id・スクリプトにしない（属性に入れるのは、エスケープした升目の説明〔title〕だけ）。リンクは links.py の決まった形の URL と、台帳の
#   ID と章立てから作るページの中の場所だけ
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
from report import grouping, mask, outline, sections
from report.parts import Code, Command, Entry, Field, Heading, Links, Mark, Para, Prose, See, Table, Text
from report.parts import join_text as _join

ASSETS = ("skills", "audit-report", "assets")  # 埋め込む資産の置き場（プラグインの根からの相対）
CSS_FILE = ASSETS + ("css", "report.css")
JS_FILE = ASSETS + ("js", "report.js")
ASSET_MAX_BYTES = 256 * 1024
FOLD_ROWS = 12  # これより行の多い表と、これより多い並びは折りたたむ（印刷のときは開く）
OPEN_SPOTS = 3  # 該当箇所がこの数までの指摘は、どの箇所も初めから開いておく（多い指摘は初めの 1 か所だけ）
MAP_SIZES = ((30, ""), (120, " mid"))  # 該当箇所の図のマスの大きさ（この数までの class。超えたら small）
# 升目の頭文字と CSS の名前（重大度・状態）。推定の箇所は頭文字の後ろに ? を付ける
LEVEL_MARKS = {"critical": "C", "high": "H", "medium": "M", "low": "L"}
NO_LEVEL_MARK = "未"  # 未分類・未評価
TENTATIVE_MARK = "?"
STATE_CLASSES = {"open": "st-open", "fix_pending": "st-pending", "fixed": "st-fixed"}
DONE_MARK = "済"
TRUST_LABELS = (("confirmed", "追跡済み・再現済み"), ("tentative", "推定"))
PLACES_SHOWN = 5  # 優先対応事項に並べる該当箇所の数（残りは件数）
REST_SHOWN = 12  # 優先対応事項に入らなかった指摘を並べる数（残りは件数）
# 指摘の見出しの下に出す行（詳細の見出し表のうち。ほかの行は「参考情報」に出す）。どれも該当箇所ごとの値を集めた物なので、検索の対象から外す
HEAD_ROWS = frozenset(("該当箇所", "重大度", "確度", "状態") + findings_mod.HANDLING_HEADS)
NO_HANDLING = "不要（修正確認済み）"  # 対応が要らない指摘の、対応の欄
NEW_TAB_NOTE = "外部の資料へのリンク（↗ の印）は、新しいタブで開きます。"
NOTHING_LEFT = "安全の証明ではありません。診断していない範囲があります"  # 対応が必要な指摘が 0 件のとき（後ろに、場所の案内を続ける）
ONLY_GUESSES = "いずれも推定の指摘です。診断担当者が確認するまで、修正の依頼に使わないでください。"  # 推定の指摘だけのとき
# 再確認の結果の、平易な 1 文（後ろに、記録のままの結果を続ける）。修正を確認したときは、何で確認したかで文を分ける
RECHECK_STATIC = "コードで、修正を確認しました。動いている環境では確認していません。"
RECHECK_RUNNING = "検証環境で、修正を確認しました。"
RECHECK_DECLARED = "修正した版が使われているかは、確認していません。"
RECHECK_WORDS = {
    "partial": "一部だけ修正されています。",
    "unresolved": "確認したコードに、修正が見られません。",
    "indeterminate": "修正されたかどうかを判定できませんでした。修正確認済みには数えていません。",
}
RECHECK_LIKELY = "コードには、修正が入っている見込みです。検証環境で再現した指摘なので、検証環境での確認が済むまで「修正確認済み」にしません。"
NEVER_FOLDED = frozenset(("用語",))  # 行が多くても折りたたまない表（初めの列の名前）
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
        """見出し（AI が書いた物の印は札にし、その後ろの但し書きは小さくする）。札にするのは、findings.py が印を付ける見出しだけ（対象の文に同じ
        綴りがあっても、印に化けさせない）"""
        tag = next((mark for mark in (findings_mod.AI_TEXT, findings_mod.AI_PLAN) if "（%s）" % mark in label), None)
        shown, _mark, rest = label.partition("（%s）" % tag)
        if tag is None or shown not in findings_mod.AI_HEADS:
            return '<span class="k">%s</span>' % self._line(label)
        out = '<span class="k">%s</span> <span class="ai">%s</span>' % (self._line(shown), self._line(tag))
        return out + (' <span class="where">%s</span>' % self._line(rest.strip("（）")) if rest else "")

    def _value(self, item):
        """見出しのある 1 行の部品の中身"""
        if isinstance(item, Field):
            return self._line(item.text)
        if isinstance(item, (Mark, Command)):
            return "<code>%s</code>" % self._line(item.text)
        if isinstance(item, Links):
            last = len(item.items) - 1
            return "".join('<span class="i">%s%s</span>' % (self._link(shown, url), '<span class="sep">・</span>' if index < last else "") for index, (shown, url) in enumerate(item.items))
        raise BBError("HTML に書けない部品です: " + type(item).__name__, exit_code=1)

    def _figure(self, item):
        """複数行の部品（コードと、エージェント・利用者の文）"""
        if isinstance(item, Prose):
            return '<div class="said"><p class="cap">%s</p><div class="prose">%s</div></div>' % (self._label(item.label), self._block(item.text))
        return '<figure class="code"><figcaption>%s</figcaption><pre tabindex="0"><code>%s</code></pre></figure>' % (self._label(item.label), self._code(item))

    def _code(self, item):
        """コード。引用には対象のファイルの行番号を、差分には足した行と消した行の要素（ins・del。色と行頭の + と - だけに頼らない）を付ける。
        改行は文字としても残す（スタイルを外して表示する所や、文だけを取り出す道具で、行がつながらないように）"""
        plain = mask.mask(mask.scrub(str(item.text)))
        self.texts.append(plain)
        numbered = item.start is not None and plain.count("\n") == item.text.count("\n")
        lines = (plain[:-1] if plain.endswith("\n") else plain).split("\n")
        if not numbered:
            while len(lines) > 1 and not lines[0]:
                lines.pop(0)
        out = []
        for index, line in enumerate(lines):
            tag = {"+": "ins", "-": "del"}.get(line[:1], "span") if item.lang == "diff" else "span"
            mark = ' data-n="%d"' % (item.start + index) if numbered else ""
            out.append("<%s%s>%s\n</%s>" % (tag, mark, html.escape(line, quote=True), tag))
        return "".join(out)

    def _see(self, place):
        """章か節への、ページの中のリンク（名前は outline.py。文の中で場所を案内する所）"""
        return '<a href="#%s">%s</a>' % (place, self._line(outline.point(place)))

    def _sentence(self, item):
        """1 文の部品（Text・See・Entry）の中身"""
        if isinstance(item, See):
            return self._line(item.text) + self._see(item.place) + self._line(item.after)
        return "<b>%s</b>%s" % (self._line(item.text), self._list(item.items)) if isinstance(item, Entry) else self._line(item.text)

    def _list(self, items):
        """部品の並び。見出しのある 1 行の物は 2 列の組、文は段落（続けば箇条）、複数行の物は見出しつきのまとまりにする"""
        out, run = [], []

        def flush():
            if not run:
                return
            if isinstance(run[0], (Text, See, Entry)):
                rows = [self._sentence(item) for item in run]
                if len(rows) == 1 and not isinstance(run[0], Entry):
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
            if isinstance(item, Field) and (item.label == findings_mod.FIX_LABEL or item.label in findings_mod.QUOTE_LABELS):
                # 一般的な対策は、AI の案（根本的解決・保険的対策）と同じ形で並べる。引用の無い「該当コード」も、引用のあるときと同じ見出しにする
                flush()
                out.append(self._figure(Prose(item.label, item.text)))
                continue
            if run and isinstance(run[0], (Text, See, Entry)) != isinstance(item, (Text, See, Entry)):
                flush()
            run.append(item)
        flush()
        return "".join(out)

    def _fold(self, title, body, name="fold"):
        """折りたたみ（印刷のときは開く）"""
        return '<details class="%s"><summary>%s</summary><div class="inside">%s</div></details>' % (name, self._line(title), body)

    def _table(self, table):
        head = "".join('<th scope="col">%s</th>' % self._line(name) for name in table.head)
        rows = "".join(
            "<tr><th scope=\"row\" class=\"plain\">%s</th>%s</tr>" % (self._line(row[0]), "".join("<td>%s</td>" % self._line(value) for value in row[1:])) for row in table.rows
        )
        return '<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, rows)

    def _flow(self, items, title):
        """節の部品の並び（小見出し・段落・表・箇条）。行の多い表と並びは折りたたみ、何の一覧かを題に書く（title は、小見出しが無いときの名前）"""
        out = []
        pending = []
        names = [title]  # 今の小見出し

        def flush():
            if pending:
                body = self._list(pending)
                out.append(self._fold("%sの一覧（%d 件）" % (names[0], len(pending)), body) if len(pending) > FOLD_ROWS else body)
                del pending[:]

        for item in items:
            if isinstance(item, (Heading, Para, Table)):
                flush()
            if isinstance(item, Heading):
                names[0] = item.text
                out.append("<h4>%s</h4>" % self._line(item.text))
            elif isinstance(item, Para):
                out.append("<p>%s</p>" % self._line(item.text))
            elif isinstance(item, Table):
                body = self._table(item)
                unit = "項目" if "診断項目" in item.head else "件"
                out.append(self._fold("%sの一覧（%d %s）" % (names[0], len(item.rows), unit), body) if len(item.rows) > FOLD_ROWS and item.head[0] not in NEVER_FOLDED else body)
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
        """該当箇所への升目のリンク（該当箇所の図と、指摘の見出し）。マスの下に番号を書く。filtered=False は、一覧の絞り込みで隠さない所（図）"""
        place = self._spot_id(spot)
        words = self._line("%s %s（%s）" % (spot.number, spot.place, self._facts(spot)))
        return '<a class="box" href="#%s"%s title="%s">%s<span class="no" aria-hidden="true">%s</span><span class="vh">%s</span></a>' % (
            place, ' data-s="%s"' % place if filtered else "", words, self._box(spot), spot.number, words
        )

    def _squares(self, spots, dense):
        """図の 1 行のマス。多いとき（dense）は、マスが小さく番号を書けないので、指摘ごとにまとめて、指摘の番号を先に置く"""
        if not dense:
            return "".join(self._square(spot, filtered=False) for spot in sorted(spots, key=lambda spot: findings_mod.LEVELS.index(_level(spot))))
        groups = collections.OrderedDict()
        for spot in sorted(spots, key=lambda spot: spot.spot.group.number):
            groups.setdefault(spot.spot.group.number, []).append(spot)
        return "".join(
            '<span class="of"><a href="#f%d"><span class="vh">指摘 </span>%d</a>%s</span>' % (number, number, "".join(self._square(spot, filtered=False) for spot in found))
            for number, found in groups.items()
        )

    def _places(self, spots, limit=None, filtered=True):
        """該当箇所の並び（升目・番号・所在。それぞれの箇所へのリンク）。同じ場所に別の問題もあれば、その名前を添える。推定と、修正確認待ち・修正確認済みの箇所は、語でも示す（確認した範囲も）。
        filtered=False は、一覧の絞り込みに合わせて隠さない所（優先対応事項）"""
        rows = []
        for spot in spots[:limit]:
            words = ["推定"] if self._trust(spot) == "tentative" else []
            words += [self.r.spot_status(spot)] if _state(spot) != "open" else []
            words += ["ほかに: " + _join(spot.also)] if spot.also else []
            place = self._spot_id(spot)
            rows.append(
                '<li%s><a href="#%s">%s<span class="no">%s</span> <span class="place">%s</span></a><span class="vh">%s</span>%s</li>'
                % (' data-s="%s"' % place if filtered else "", place, self._box(spot), spot.number, self._line(spot.place), self._line(self._facts(spot)),
                   ' <span class="note" aria-hidden="true">%s</span>' % self._line("・".join(words)) if words else "")
            )
        return '<ul class="places">%s</ul>' % "".join(rows)

    def _mark(self, level, tentative=False, state="open"):
        """重大度の印（文字の横に置く飾り。読み上げない）。塗り方は、該当箇所のマスと同じ（塗り = 未対応・枠だけ = 修正確認待ち・済 = 修正確認済み）"""
        name = _level_class(level) + ("" if state == "open" else " " + STATE_CLASSES[state]) + (" guess" if tentative else "")
        return '<span class="sq %s" aria-hidden="true">%s</span>' % (name, self._letter(level, tentative, state == "fixed"))

    def _group_mark(self, content):
        """指摘の印と、読み上げの文（横に重大度と状態の語を書かない所）"""
        state = content.state if content.state in STATE_CLASSES else "open"
        words = "重大度 %s%s・%s。" % (severity.label(content.level), "（推定）" if content.waiting else "", findings_mod.STATE_LABELS[state])
        return '%s<span class="vh">%s</span>' % (self._mark(content.level, content.waiting, state), self._line(words))

    def _severity(self, level):
        """重大度の札（色と語）"""
        return '<span class="lv %s">%s</span>' % (_level_class(level), self._line(severity.label(level)))

    @staticmethod
    def _spot_id(spot):
        return "f" + spot.number

    # ---- 表紙 ----

    def _cover(self):
        r = self.r
        rows = [("顧客", r.customer["name"])] if r.customer else []
        rows += [("種別", r.kind_text()), ("作成日時", r.created_text())]
        # 読み手がすぐに要らない照会用の値は、小さな 1 行にまとめる（全体の状況を最初の画面に入れるため）
        small = [("承諾の文書", r.customer["document_ref"]), ("承諾を記録した日", r.customer["recorded_day"])] if r.customer else []
        small += [("実行 ID", r.m["run_id"])]
        small += [("前回の報告書", r.previous_text())] if r.m["previous_report"] else []

        def cells(pairs):
            return "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (self._line(name), self._line(value)) for name, value in pairs)

        return (
            '<header class="cover"><p class="handling" role="note"><strong>取扱注意</strong><span>%s</span></p>'
            '<h1><span class="kind">セキュリティ診断 報告書</span> <span class="target">%s</span></h1><dl class="meta">%s</dl><dl class="refs">%s</dl></header>'
            % (self._line(fixedtext.get("FT-F1")), self._line(r.display_name()), cells(rows), cells(small))
        )

    # ---- 1 総括 ----

    def _map(self):
        """該当箇所の図: 1 マス = 該当箇所 1 か所。状態ごとの行に、重大度の高い順に並べ、押すとその該当箇所へ移る。受容した数も同じ表に置く"""
        r = self.r
        by_number = dict((spot.number, spot) for content in r.contents for spot in content.spots)
        rows = [(name, need, [by_number[spot.number] for spot in spots]) for name, need, spots in r.state_rows()]
        left = sum(len(spots) for _name, _need, spots in rows)
        done = [spot for content in r.contents for spot in content.spots if _state(spot) == "fixed"]
        if done:
            # どこまで確認したか（静的だけなど）を、必ず添える
            ranges = _distinct_names(r.checked_text(view) for spot in done for view in spot.spot.views)
            unchecked = frozenset(number for _step, numbers in r.unchecked_steps() for number in numbers)
            when = "、鍵・パスワードの入れ替えなどが済んでいれば" if any(spot.number in unchecked for spot in done) else ""
            rows.append((findings_mod.STATE_LABELS["fixed"], "対応は%s不要。確認した範囲: " % when + "、".join(ranges), done))
        size = next((name for limit, name in MAP_SIZES if len(by_number) <= limit), " small")
        out = [
            '<tr><th scope="row">%s<small>%s</small></th><td class="n"><b>%d</b> か所</td><td class="cells"><div class="cells-in">%s</div></td></tr>'
            % (self._line(name), self._line(note), len(spots), self._squares(spots, bool(size)))
            for name, note, spots in rows
        ]
        if r.accepted:
            out.append(
                '<tr><th scope="row">%s<small>対応しないと決めたもの（指摘 ID の数）</small></th><td class="n"><b>%d</b> 件</td><td class="cells">理由・決めた者の役割・期限は%sにあります。</td></tr>'
                % (findings_mod.STATE_LABELS["accepted"], len(r.accepted), self._see("closed"))
            )
        if not out:
            return ""
        # 指摘の数（上の見出し）と該当箇所の数（マス）の関係を、図の前に書く
        caption = "1 マスが該当箇所 1 か所で、選ぶと詳細へ移ります。" if by_number else "受容した指摘の数"
        if left:
            caption = "対応が必要な該当箇所は %d か所です（1 つの指摘に 2 か所以上あることがあります）。" % left + caption
        return '<table class="map%s"><caption%s>%s</caption><tbody>%s</tbody></table>%s' % (
            size, "" if by_number else ' class="vh"', self._line(caption), "".join(out), self._legend(r.contents) if by_number else ""
        )

    def _status(self):
        """全体の状況: 対応が必要な指摘の数 → 重大度ごとの数と対応の目安 → 結果の前提（どこまで診断したか・AI による診断）→ 該当箇所の図。
        0 件のときと推定だけのときは、その断りを数のすぐ下に置く"""
        r = self.r
        groups = r.active_groups()
        levels = collections.Counter(findings_mod.level_of(group.views) for group in groups)
        chips = "".join(
            '<li>%s<span class="word">%s</span><b>%d</b> 件<span class="when">%s</span></li>' % (self._severity(level), sections.LEVEL_WORDS.get(level, ""), levels[level], sections.WHEN_LABELS[level].partition("（")[0])
            for level in findings_mod.LEVELS if levels[level]
        )
        guesses = len(r.guess_groups())
        lead = ""
        if not groups:
            lead = '<p class="lead">%s（%sを参照）。</p>' % (self._line(NOTHING_LEFT), self._see("limits"))
        elif guesses == len(groups):
            lead = '<p class="lead">%s</p>' % self._line(ONLY_GUESSES)
        premise = '<p class="premise">%s内訳は%sを参照してください。</p>' % (self._line(r.premise()), self._see("coverage"))
        return '<p class="headline">対応が必要な指摘 <b>%d</b> 件%s</p>%s%s%s%s' % (
            len(groups),
            "<small>うち推定だけのもの %d 件</small>" % guesses if 0 < guesses < len(groups) else "",
            '<ul class="levels" aria-label="対応が必要な指摘の、重大度ごとの数と対応の目安">%s</ul>' % chips if chips else "",
            lead,
            premise,
            self._map(),
        )

    def _priority(self):
        """優先対応事項: 上位 3 件 → 入らなかった指摘の数 → 診断担当者の対応事項"""
        r = self.r
        contents = dict((content.number, content) for content in r.contents)
        rows = []
        for item in r.recommendation_items():
            # 該当箇所の中身（所在の文など）は、同じ番号の SpotContent から取る
            by_number = dict((spot.number, spot) for spot in contents[item["number"]].spots)
            spots = [by_number[spot.number] for spot in item["spots"]]
            body = self._few_places(spots)
            if item["fixed"]:
                body += '<p class="fixed"><b>%s</b> %s</p>' % (self._line(findings_mod.FIXED_IN_LABEL), self._line(item["fixed"]))
            if item["unsure"]:
                body += '<div class="unsure"><p>推定の該当箇所（診断担当者の確認後に対応）</p>%s</div>' % self._few_places([by_number[spot.number] for spot in item["unsure"]])
            rows.append(
                '<li class="%s"><p class="no"><small>指摘</small> %d</p><div class="what"><h4><a href="#f%d">%s</a> %s</h4><p>%s。</p>%s</div>%s</li>'
                % (
                    _level_class(item["level"]), item["number"], item["number"], self._line(item["title"]), self._severity(item["level"]), self._line(item["impact"]), body,
                    self._handling((item["action"], item["when"], item["who"])),
                )
            )
        out = '<ol class="first">%s</ol><p class="small">%s。</p>' % ("".join(rows), self._line(r.priority_note())) if rows else self._list(r.priority_empty_items())
        out += self._rest([contents[group.number] for group in r.rest_groups()])
        follow = r.follow_up_items()
        if follow:
            rows = "".join(
                '<li><p>%s</p><p class="small">対応の目安: %s。理由: %s。</p></li>' % (self._line(item["what"]), self._line(item["when"]), self._line(item["reason"])) for item in follow
            )
            out += '<h4>診断担当者の対応事項</h4><ul class="follow">%s</ul>' % rows
        return out

    def _handling(self, values, name="who"):
        """対応内容・対応の目安・担当の組"""
        return '<dl class="%s">%s</dl>' % (name, "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (head, self._line(value)) for head, value in zip(findings_mod.HANDLING_HEADS, values)))

    def _rest(self, contents):
        """優先対応事項に入らなかった、対応が必要な指摘の数・題名・対応（無ければ空）"""
        if not contents:
            return ""
        rows = [
            '<li>%s <a href="#f%d">指摘 %d %s</a> <span class="note">%s</span></li>'
            % (self._group_mark(content), content.number, content.number, self._line(content.title), self._line((findings_mod.KEV_MARK + "。" if content.kev else "") + findings_mod.HANDLING_SEP.join(content.handling)))
            for content in contents[:REST_SHOWN]
        ]
        if len(contents) > REST_SHOWN:
            rows.append("<li>ほか %d 件</li>" % (len(contents) - REST_SHOWN))
        return '<p class="more">このほか、対応が必要な指摘が %d 件あります。該当箇所は%sにあります。</p><ul class="rest">%s</ul>' % (len(contents), self._see("list"), "".join(rows))

    def _few_places(self, spots):
        """該当箇所の並びの初めの分と、残りの数"""
        more = "<p>ほか %d か所</p>" % (len(spots) - PLACES_SHOWN) if len(spots) > PLACES_SHOWN else ""
        return self._places(spots, PLACES_SHOWN, filtered=False) + more

    # ---- 2 診断の概要 ----

    def _criteria(self):
        """評価基準: 重大度の表（初めの表）だけは、報告書の中で使う札を付ける。ほかは詳細と同じ部品"""
        items = self.r.criteria_items(operator=False)
        at = next(index for index, item in enumerate(items) if isinstance(item, Table))
        rows = "".join(
            '<tr><th scope="row" class="plain">%s <span class="word">%s</span></th><td>%s</td></tr>' % (self._severity(level), word, sections.WHEN_LABELS[level]) for level, word in sections.LEVEL_WORDS.items()
        )
        rows += '<tr><th scope="row" class="plain">%s</th><td>%s</td></tr>' % tuple(self._line(value) for value in items[at].rows[-1])
        head = "".join('<th scope="col">%s</th>' % self._line(name) for name in items[at].head)
        title = outline.section("criteria")
        return self._flow(items[:at], title) + '<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, rows) + self._flow(items[at + 1 :], title)

    # ---- 3 診断結果 ----

    def _counts(self):
        """件数の内訳: 重大度 × 状態の表（該当箇所の数）と、数の読み方"""
        columns, table = self.r.counts()
        head = "".join('<th scope="col" class="num">%s</th>' % self._line(name) for name in [self.r.column_name(*column) for column in columns] + ["合計"])
        rows = [
            '<tr><th scope="row">%s</th>%s</tr>' % (self._severity(level), "".join('<td class="num%s">%d</td>' % ("" if value else " zero", value) for value in row + [sum(row)]))
            for level, row in table
        ]
        totals = [sum(values) for values in zip(*(row for _name, row in table))]
        rows.append('<tr class="total"><th scope="row">合計</th>%s</tr>' % "".join('<td class="num">%d</td>' % value for value in totals + [sum(totals)]))
        notes = "".join("<li>%s</li>" % self._line(note) for note in self.r.count_notes())
        return (
            '<div class="scroll"><table class="counts"><caption>該当箇所の数（か所）</caption><thead><tr><th scope="col">重大度</th>%s</tr></thead><tbody>%s</tbody></table></div><ul class="items small">%s</ul>'
            % (head, "".join(rows), notes)
        )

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
            '<label class="q" for="q">探す<input type="search" id="q" autocomplete="off" placeholder="題名・パス・指摘 ID・診断項目 ID・CWE・CVE など"></label>'
            '%s'
            '<p class="result"><output id="hits" for="q" aria-live="polite"></output><button type="reset" class="btn">絞り込みを解除する</button></p></form>'
            % ('<div class="axes">%s</div><p class="hint">選んだものだけを表示します（何も選ばない欄は、全部を表示します）。「%s」と目次にも効きます。</p>' % ("".join(boxes), outline.chapter("details")) if boxes else "")
        )

    @staticmethod
    def _trust(spot):
        """該当箇所の確度（属性に書く語）。未対応で残っているのが推定だけの箇所は、同じ場所の修正確認待ちの指摘が追跡済みでも、推定として扱う
        （図の行と、マスの「?」を合わせる）"""
        return "tentative" if spot.confidence == "tentative" or findings_mod.need_of(spot.spot) == findings_mod.NEED_CONFIRM else "confirmed"

    def _index(self):
        """指摘一覧: 絞り込みと、指摘（親）の行の中に該当箇所（子）を並べた表"""
        r = self.r
        if not r.contents:
            return "<p>指摘は 0 件です。%s%s（%sを参照）。</p>" % (self._line(r.accepted_sentence()), self._line(NOTHING_LEFT), self._see("limits"))
        bodies = []
        for title, group in r.listed_contents():
            if not group:
                continue
            rows = []
            for content in group:
                cells = dict(state=dict(content.rows)["状態"], trust=findings_mod.confidence_tally(content))
                action = "".join("<span>%s</span>" % self._line(value) for value in content.handling or (findings_mod.nothing_left(content, NO_HANDLING),))
                rows.append(
                    '<tr class="%s" data-f="f%d"><th scope="row">%d<span class="vh"> %s</span></th><td class="title"><a href="#f%d">%s</a>%s</td><td class="lv-cell">%s</td>%s<td class="do"><span class="lbl">対応</span>%s</td></tr>'
                    % (
                        _level_class(content.level),
                        content.number,
                        content.number,
                        self._line(content.title),
                        content.number,
                        self._line(content.title),
                        self._places(content.spots),
                        self._severity(content.level) + ('<span class="kev">%s</span>' % findings_mod.KEV_MARK if content.kev else ""),
                        "".join(
                            '<td class="%s"><span class="lbl">%s</span>%s</td>' % (name, shown, "".join("<span>%s</span>" % self._line(part) for part in cells[name].split("・")))
                            for name, shown in (("trust", "確度"), ("state", "状態"))
                        ),
                        action,
                    )
                )
            bodies.append('<tbody><tr class="group"><th scope="rowgroup" colspan="6">%s</th></tr>%s</tbody>' % (self._line(title), "".join(rows)))
        head = "".join('<th scope="col">%s</th>' % name for name in ("番号", "指摘と該当箇所", "重大度", "確度", "状態", "対応"))
        return '<p class="small">%s</p>%s<table class="index"><thead><tr>%s</tr></thead>%s</table>' % (
            self._line(sections.ORDER_NOTE + sections.NUMBER_NOTE),
            self._filter(),
            head,
            "".join(bodies),
        )

    def _legend(self, contents):
        """マスの見方（報告書にある物だけ。語の意味は「評価基準」に書く）"""
        spots = [spot for content in contents for spot in content.spots]
        cells = []
        shown = set(_level(spot) for spot in spots if _state(spot) != "fixed")  # 直した箇所のマスは、重大度の色を持たない
        for level in findings_mod.LEVELS:
            if level in shown:
                word = sections.LEVEL_WORDS.get(level)
                cells.append("<span>%s%s</span>" % (self._mark(level), self._line(severity.label(level) + ("（%s）" % word if word else ""))))
        for state, name in (("open", "塗り = 未対応"), ("fix_pending", "枠だけ = 修正確認待ち"), ("fixed", "済 = 修正確認済み")):
            if any(_state(spot) == state for spot in spots):
                letter = DONE_MARK if state == "fixed" else ""  # 塗り方の見本なので、重大度の色と頭文字を使わない
                cells.append('<span><span class="sq s-none %s" aria-hidden="true">%s</span>%s</span>' % (STATE_CLASSES[state], letter, self._line(name)))
        if any(self._trust(spot) == "tentative" and _state(spot) != "fixed" for spot in spots):
            cells.append('<span><span class="sq s-none guess" aria-hidden="true">?</span>%s</span>' % self._line("点線と ? = 推定"))
        return '<div class="legend">%s</div>' % "".join(cells)

    # ---- 4 指摘の詳細 ----

    def _grounds(self, spot):
        """該当箇所の、判定の根拠（ID の表・重大度の根拠・確度の根拠と検証の結果）。本文の後ろに折りたたむ"""
        rows = []
        for finding_id, what, level, confidence, status in spot.rows:
            anchor = ' id="%s"' % finding_id if _FINDING_ID.fullmatch(finding_id) else ""
            rows.append(
                '<tr%s><td class="fit"><code>%s</code></td><td>%s</td><td>%s</td><td class="fit">%s</td><td>%s</td></tr>'
                % (anchor, self._line(finding_id), self._line(what), self._severity(level), self._line(state_map.confidence_label(confidence)), self._line(status))
            )
        head = "".join('<th scope="col">%s</th>' % name for name in ("指摘 ID", "内容", "重大度", "確度", "状態"))
        body = ['<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, "".join(rows))]
        for heading, blocks in (("重大度の根拠", [] if grouping.package_of(spot.spot.view) else spot.severity), ("確度の根拠", spot.grounds)):
            inner = [self._owner(spot, block.ids) + self._list(items) for block, items in ((block, findings_mod.for_customer(block.items)) for block in blocks) if items]
            if inner:
                body.append("<h5>%s</h5>%s" % (heading, "".join(inner)))
        return self._fold("%s の%s（指摘 ID・重大度・確度）" % (spot.number, findings_mod.GROUNDS_HEAD), "".join(body), "fold grounds")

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
        """再確認の結果: 平易な 1 文 → 今の版 → 確かめていない、コードの外の対応 → 記録のままの結果。判定の前提に当たる理由があれば、何が起きたかを添える
        （影響・次の手段・理由コードは、詳細にだけ出す。判定不能の理由は、結果の文に入っている）"""
        view = next(view for view in spot.spot.views if view["regression"] and (not block.ids or view["id"] in block.ids))
        word = RECHECK_LIKELY if self.r.dynamic_not_performed(view) else self._recheck_word(view["regression"])
        result = block.items[0].text
        reasons = [item.text for item in block.items if isinstance(item, Field) and item.label == findings_mod.HAPPENED_LABEL and item.text not in result]
        said = [word] if word else []
        said += ["%s: %s。" % (item.label, item.text) for item in block.items if isinstance(item, Field) and item.label in (findings_mod.VERSION_NOW_LABEL, findings_mod.OUTSIDE_LABEL)]
        return '<div class="said recheck"><p class="cap">%s</p>%s<p class="small">%s</p></div>' % (
            findings_mod.RECHECK_HEAD, "".join("<p>%s</p>" % self._line(text) for text in said), self._line("。理由: ".join([result] + reasons))
        )

    @staticmethod
    def _recheck_word(regression):
        if regression.get("result") != "resolved":
            return RECHECK_WORDS.get(regression.get("result"), "")
        word = RECHECK_STATIC if regression.get("range") == "static_only" else RECHECK_RUNNING
        return word + (RECHECK_DECLARED if regression.get("version_check") == "declared" else "")

    def _absent(self, spot, block):
        """AI の案が無いものの 1 行（指摘が 2 件以上の箇所で、一部の指摘だけのことなら、どの指摘かを添える）"""
        names = dict((row[0], row[1]) for row in spot.rows)
        owner = "（%s）" % _join(_distinct_names(names.get(finding_id, finding_id) for finding_id in block.ids)) if block.ids else ""
        return '<p class="small absent">%s</p>' % self._line("".join("%s%s: %s" % (item.label, owner, item.text) for item in block.items))

    def _spot(self, spot, opened):
        """該当箇所: 該当コード → 問題点 → 修正案（指摘が 2 件以上なら、指摘ごとに）→ 再確認の結果 → 判定の根拠。依存は、勧告ごとの値と
        原典へのリンクを本文に出す"""
        blocks = collections.OrderedDict()
        advisories = spot.severity if grouping.package_of(spot.spot.view) else []
        for part in (spot.basis, advisories, spot.remedy, spot.tests):
            for block in part:
                blocks.setdefault(block.ids, []).extend(findings_mod.for_customer(block.items))
        rechecks = dict((block.ids, block) for block in spot.recheck)
        for ids in rechecks:
            blocks.setdefault(ids, [])
        shared = rechecks.pop((), None)  # どの指摘にも共通の再確認の結果は、指摘ごとの中身の後ろに置く
        body = [
            self._owner(spot, ids) + self._list(items) + (self._recheck(spot, rechecks[ids]) if ids in rechecks else "")
            for ids, items in sorted(blocks.items(), key=lambda pair: bool(pair[0])) if items or ids in rechecks
        ]
        body += [self._absent(spot, block) for block in spot.absent]
        body += [self._recheck(spot, shared)] if shared else []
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
                self._grounds(spot),
            )
        )

    def _caution(self, content):
        """推定の箇所がある指摘の断り。折りたたみの中だけに置かず、見出しの下に出す"""

        def names(spots):
            more = "・ほか %d か所" % (len(spots) - PLACES_SHOWN) if len(spots) > PLACES_SHOWN else ""
            return "・".join(spot.number for spot in spots[:PLACES_SHOWN]) + more

        waiting = [spot for spot in content.spots if findings_mod.has_waiting(spot.spot)]
        unsure = [spot for spot in waiting if self._trust(spot) == "tentative"]
        mixed = [spot for spot in waiting if spot not in unsure]  # 対応する指摘と推定の指摘が、同じ該当箇所にある
        text = ""
        if unsure:
            subject = "この指摘" if content.waiting else names(unsure) + " "
            text = "%sは推定です。診断担当者が確認するまで、修正の依頼に使わないでください。" % subject
        if mixed:
            text += "%s には、推定の指摘も含まれます（「推定」の印が付いたもの）。" % names(mixed)
        return '<p class="caution" data-skip>%s</p>' % self._line(text) if text else ""

    def _finding(self, content):
        """指摘（親）1 件: 見出し（重大度・状態・確度・対応）→ 想定される影響・対策 → 該当箇所 → 修正後の確認方法 → 参考情報"""
        number = content.number
        rows = dict(content.rows)
        # 「X に当たる記述を N か所で検出しました」は見出しの行と同じ中身なので、自社のコードの指摘では出さない
        overview = content.overview[0 if content.group.kind == grouping.KIND_PACKAGE else 1 :]
        verify = findings_mod.for_customer(content.verify)
        related = findings_mod.for_customer(content.related) + [Field(name, value) for name, value in content.rows if name not in HEAD_ROWS]
        many = len(content.spots) > OPEN_SPOTS
        squares = "".join(self._square(spot) for spot in content.spots) if len(content.spots) > 1 else ""
        handling = self._handling(content.handling or [findings_mod.nothing_left(content, "")], "do") if content.handling or content.left else ""
        return "".join((
            '<article class="finding %s" id="f%d"><header><h3><a class="num" href="#f%d"><small>指摘</small> %d</a> <span class="title">%s</span></h3>' % (_level_class(content.level), number, number, number, self._line(content.title)),
            '<p class="facts" data-skip>%s<span>%s</span><span>%s</span><span>%s</span></p>'
            % (self._severity(content.level), self._line("該当箇所: %d か所" % len(content.spots)), self._line("状態: " + rows["状態"]), self._line("確度: " + findings_mod.confidence_tally(content))),
            '<div data-skip>%s</div>' % handling if handling else "",
            self._caution(content),
            '<p class="marks" data-skip>%s</p>' % squares if squares else "",
            "</header>",
            '<div class="brief"><div class="problem"><h4>%s</h4>%s%s</div><div class="answer"><h4>%s</h4>%s</div></div>'
            % (findings_mod.IMPACT_HEAD, self._list(content.impact), '<div class="small">%s</div>' % self._list(overview) if overview else "", findings_mod.REMEDY_HEAD, self._list(content.remedy)),
            '<div class="spots"><h4>%s</h4>%s</div>' % (findings_mod.SPOTS_HEAD, "".join(self._spot(spot, not many or index == 0) for index, spot in enumerate(content.spots))),
            '<div class="verify"><h4>%s</h4>%s</div>' % (findings_mod.VERIFY_HEAD, self._list(verify)) if verify else "",
            '<div class="sources"><h4>%s</h4>%s</div>' % (findings_mod.RELATED_HEAD, self._list(related)),
            '<p class="back" data-skip><a href="#list">%sへ</a></p></article>' % outline.section("list"),
        ))

    def _common(self):
        """4 章の初め: 共通の留意事項・絞り込み中の知らせ・まとめて開くボタン（指摘が無ければ、その旨だけ）"""
        r = self.r
        if not r.contents:
            return "<p>指摘は 0 件です。%s</p>" % self._line(r.accepted_sentence())
        many = any(len(content.spots) > OPEN_SPOTS for content in r.contents)
        button = '<p><button type="button" class="btn" id="toggle" hidden>該当箇所をすべて開く</button></p>' if many else ""
        # 絞り込み中であることを、一覧から離れた所でも示す（report.js が中身を入れて見せる）
        notice = '<p class="filtered" id="filtered" hidden><span id="filtered-text"></span> <button type="reset" form="filter" class="btn">絞り込みを解除する</button></p>'
        return self._list(r.finding_content.common_items() + [Text(NEW_TAB_NOTE)]) + notice + button

    # ---- 5 診断範囲 ----

    def _covered(self):
        """診断した範囲: 文 → 図（診断項目 1 つが 1 マス。診断の報告書だけ）→ 診断の種類ごとの状況"""
        items = self.r.covered_items()
        shares = self.r.coverage_shares()
        figure = ""
        if shares:
            names = (("done", "判定した項目"), ("undone", "未実施"), ("outside", "対象外"))
            dots = "".join('<i class="%s"></i>' % kind for (kind, _name), count in zip(names, shares) for _index in range(count))
            keys = "".join('<li><i class="%s" aria-hidden="true"></i>%s <b>%d</b></li>' % (kind, name, count) for (kind, name), count in zip(names, shares))
            figure = '<div class="share"><div class="dots" aria-hidden="true">%s</div><ul class="keys">%s</ul></div>' % (dots, keys)
        title = outline.section("covered")
        return self._flow(items[:1], title) + figure + self._flow(items[1:], title)

    def _section(self, name):
        """節の中身"""
        r = self.r
        own = {"status": self._status, "priority": self._priority, "counts": self._counts, "list": self._index, "common": self._common, "covered": self._covered, "criteria": self._criteria}
        if name in own:
            return own[name]()
        if name == "notes":
            return self._list(r.note_items(operator=False))  # 行が多くても折りたたまない（安全の証明でないことなどが隠れるため）
        items = {
            "target": r.target_items,
            "method": r.method_items,
            "closed": r.suppression_items,
            "limits": r.limit_items,
            "results": r.result_items,
            "sources": r.source_items,
        }
        fixed = {"terms": r.term_items, "disclaimer": r.disclaimer_items}
        return self._flow(items[name](operator=False) if name in items else fixed[name](), outline.section(name))

    # ---- 目次とページ ----

    def _toc(self):
        """追従する目次（章 → 節。4 章は、節の後ろに指摘と該当箇所）"""
        findings = []
        for content in self.r.contents:
            spots = "".join(
                '<li data-s="%s"><a href="#%s"><span class="n">%s</span><span>%s</span></a></li>' % (self._spot_id(spot), self._spot_id(spot), spot.number, self._line(spot.place))
                for spot in content.spots
            )
            findings.append(
                '<li class="item" data-f="f%d"><a href="#f%d">%s<span class="n"><small>指摘</small> %d</span> <span class="t">%s</span></a><ol class="subs">%s</ol></li>'
                % (content.number, content.number, self._group_mark(content), content.number, self._line(content.title), spots)
            )
        rows = []
        for chapter, _number, _title, names in outline.CHAPTERS:
            subs = "".join('<li><a href="#%s">%s</a></li>' % (name, title) for name, title in names) + ("".join(findings) if chapter == "details" else "")
            rows.append('<li class="chapter"><a href="#%s">%s</a><ol class="subs">%s</ol></li>' % (chapter, outline.chapter(chapter), subs))
        return (
            '<nav class="toc" id="toc" aria-labelledby="toc-title"><button type="button" class="toc-close" id="toc-close">閉じる</button>'
            '<p class="name"><b>%s</b> セキュリティ診断 報告書</p><p class="vh" id="toc-title">目次</p><ol>%s</ol></nav>'
            '<button type="button" class="toc-open" id="toc-open" aria-controls="toc" aria-expanded="false"><b>目次</b> <span id="toc-now"></span></button>' % (self._line(self.r.display_name()), "".join(rows))
        )

    def _print_toc(self):
        """印刷と PDF だけに出す目次（表紙の後ろ。章・節・指摘。画面と読み上げには出さない）"""
        findings = "".join(
            '<li><a href="#f%d">指摘 %d %s（%s%s）</a></li>' % (content.number, content.number, self._line(content.title), self._line(severity.label(content.level)), "・推定" if content.waiting else "")
            for content in self.r.contents
        )
        rows = []
        for chapter, _number, _title, names in outline.CHAPTERS:
            subs = "".join('<li><a href="#%s">%s</a></li>' % (name, title) for name, title in names) + (findings if chapter == "details" else "")
            rows.append('<li><a href="#%s">%s</a><ol>%s</ol></li>' % (chapter, outline.chapter(chapter), subs))
        return '<div class="print-toc"><h2>目次</h2><ol>%s</ol></div>' % "".join(rows)

    def build(self):
        """ページの全体"""
        css, script = _asset(CSS_FILE), _asset(JS_FILE)
        policy = "default-src 'none'; style-src %s; script-src %s; base-uri 'none'; form-action 'none'" % (_digest(css), _digest(script))
        chapters = []
        for chapter, number, title, names in outline.CHAPTERS:
            head = ('<span class="no">%s</span> ' % number if number else "") + title
            body = "".join('<h3 id="%s">%s</h3>%s' % (name, heading, self._section(name)) for name, heading in names)
            if chapter == "details":
                body += "".join(self._finding(content) for content in self.r.contents)
            chapters.append('<section class="section" id="%s"><h2>%s</h2>%s</section>\n' % (chapter, head, body))
        title = self._line("セキュリティ診断 報告書 %s" % self.r.display_name())
        return (
            '<!DOCTYPE html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n'
            '<meta http-equiv="Content-Security-Policy" content="%s">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="referrer" content="no-referrer">\n'
            '<meta name="robots" content="noindex, nofollow, noarchive">\n<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n'
            '<a class="skip" href="#%s">本文へ移る</a>\n%s\n<main class="page">\n%s\n%s\n%s</main>\n<script>%s</script>\n</body>\n</html>\n'
            % (html.escape(policy, quote=True), title, css, outline.CHAPTERS[0][0], self._toc(), self._cover(), self._print_toc(), "".join(chapters), script)
        )


def build(report):
    """(HTML の本文, 埋め込んだ文の並び)。後ろは書く前の最後の走査に使う"""
    page = Page(report)
    text = page.build()
    return text, page.texts
