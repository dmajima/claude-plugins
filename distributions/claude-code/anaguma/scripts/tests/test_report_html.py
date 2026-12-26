# HTML の報告書（report/report_html.py・skills/audit-report/assets/css/report.css・skills/audit-report/assets/js/report.js）の試験。通信をしない
# - 目次からどの節・指摘・該当箇所にも移れる（ページの中のリンクの先がすべて在り、id が重ならない）
# - 1 ファイルで完結する（外部の読み込み・属性の中のスクリプトとスタイルが無く、CSP のハッシュが埋め込んだ物と一致する）
# - 対象・エージェント・利用者の文が、タグ・属性・リンクにならない。秘密と個人情報・ローカルの絶対パスが出ない
# - 中身は詳細（detail.md）と同じ部品から作るので、指摘・該当箇所・ID が過不足なく載る。題名と所在を省略しない
# - 顧客に渡す版なので、提出前の確認（FT-L）と契約の未確認の警告（FT-W）を入れない
# - 動き（report.js）が使う id・class・属性・値が、ページと一致する。絞り込んだまま印刷しても、隠した物が紙に出る
# - 該当箇所の図と診断範囲の図のマスが、文と表の数と一致する。引用の行番号が対象のファイルと合う。AI が書いた文に必ず印が付く
# - 診断担当者だけが使う物（理由コード・検証 7 問の結果・観点表の説明文）は HTML に無く、詳細に必ずある
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import html
import os
import re
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import report_support as rsupport  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import BBError, fixedtext, jsonio, output, paths, safe_io  # noqa: E402
from ledger import severity, state_map  # noqa: E402
from report import findings as findings_mod  # noqa: E402
from report import consequences, mask, outline, report_html, report_render, sections  # noqa: E402
from scope import consent as consent_mod  # noqa: E402

PACKAGE = {"ecosystem": "PyPI", "name": "requests", "version": "2.0.0", "advisory": "GHSA-9wx4-h78v-vm56", "aliases": ["CVE-2024-35195"], "kev": True, "epss": 0.97,
           "cvss": [{"version": "3.1", "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", "score": 9.8, "source": "GHSA"}]}
MIXED = [
    {"n": 1, "path": "src/a.py", "line": [3, 4]},
    {"n": 2, "path": "src/b.py", "line": [7, 7], "level": "medium", "confidence": "tentative"},
    {"n": 3, "path": "web/c.html", "line": [9, 9], "viewpoint": "VP-ASW-05", "state": "fix_pending",
     "regression": {"result": "indeterminate", "reasons": ["DYNAMIC_NOT_PERFORMED", "NON_INTERACTIVE"], "static_outlook": "likely_resolved"}},
    {"n": 4, "path": "requirements.txt", "line": [3, 3], "area": "deps", "viewpoint": "VP-INC-FW-01", "level": "critical", "package": PACKAGE},
    {"n": 5, "path": "src/d.py", "state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}},
    {"n": 6, "path": "src/e.py", "viewpoint": "VP-ASW-02", "level": "low", "confidence": "tentative"},
]
CUSTOMER = {"asset": "customer", "consent": {"selected": ["ai"]}, "findings": MIXED}
# 該当箇所の多い指摘を足した物（初めから開く数を超えるので、まとめて開くボタンが出る）
MANY = MIXED + [{"n": number, "path": "src/m%d.py" % number, "line": [number, number]} for number in range(20, 24)]


MAP_ROW = re.compile(r'<tr><th scope="row">([^<]+)<small>[^<]+</small></th><td class="n"><b>([0-9]+)</b> (?:か所|件)</td><td class="cells">(.*?)</td></tr>', re.S)
MAP_LABELS = {"st-open": "未対応", "guess": "未対応（推定）", "st-pending": "修正確認待ち", "st-fixed": "修正確認済み"}


def part_of(page, name):
    """節（outline の節の id）の HTML（次の節か章の終わりまで。4 章の共通の留意事項は、初めの指摘の前まで）"""
    start = page.index('<h3 id="%s">' % name)
    ends = [page.find(mark, start + 1) for mark in ('<h3 id="', "</section>", '<article class="finding')]
    return page[start : min(end for end in ends if end >= 0)]


def map_rows(page):
    """該当箇所の図の行 [(状態の名前, 数, [(該当箇所の id, マスの class の並び)])]"""
    table = page[page.index('<table class="map') :]
    table = table[: table.index("</table>")]
    return [
        (label, int(count), [(place, classes.split()) for place, classes in re.findall(r'href="#(f[0-9]+-[0-9]+)"[^>]*><span class="sq ([^"]+)"', cells)])
        for label, count, cells in MAP_ROW.findall(table)
    ]


class HtmlCase(unittest.TestCase):
    def tearDown(self):
        output.configure(sanitizer=None)

    def render(self, spec):
        """B28 を呼び、(封筒, HTML の本文, 詳細の本文, 読んだ構造, 対象のパス)"""
        fixture = trr.Fixture(spec)
        self.addCleanup(fixture.close)
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", trr.RUN], fixture.env.deps)
        self.assertEqual(code, 0, envelope)
        self.assertTrue(envelope["data"]["html_path"], envelope["display"])
        texts = []
        for key in ("html_path", "detail_path"):
            with open(envelope["data"][key], "rb") as handle:
                texts.append(handle.read())
        self.assertEqual(envelope["data"]["sha256"]["html"], jsonio.sha256_hex(texts[0]))
        self.assertNotIn(b"\r", texts[0])
        page, detail = (data.decode("utf-8") for data in texts)
        self.assertEqual(rsupport.page_problems(page), [])
        reader = rsupport.read_page(page)
        return envelope, page, detail, reader, fixture


class Structure(HtmlCase):
    def test_table_of_contents_reaches_everything(self):
        envelope, page, _detail, reader, fixture = self.render({"asset": "self", "findings": MIXED})
        ids = reader.attrs("id")
        self.assertEqual(len(ids), len(set(ids)))
        targets = [href[1:] for href in reader.attrs("href") if href.startswith("#")]
        self.assertEqual(sorted(set(targets) - set(ids)), [])
        chapters = [attrs["id"] for tag, attrs in reader.tags if tag == "section"]
        self.assertEqual(chapters, [chapter[0] for chapter in outline.CHAPTERS])
        names = [attrs["id"] for tag, attrs in reader.tags if tag == "h3" and "id" in attrs]
        self.assertEqual(names, [name for chapter in outline.CHAPTERS for name, _title in chapter[3]])
        toc = page[page.index('<nav class="toc"') : page.index("</nav>")]
        findings = [attrs["id"] for tag, attrs in reader.tags if tag == "article"]
        spots = [attrs["id"] for attrs in reader.with_class("spot")]
        # 目次の並びは本文と同じ（章 → 節 → 指摘 → 該当箇所）で、どれも 1 回ずつ
        places = [attrs["id"] for tag, attrs in reader.tags if attrs.get("id") in set(chapters + names + findings + spots)]
        self.assertEqual(re.findall(r'href="#([^"]+)"', toc), places)
        contents = page[page.index('class="print-toc"') : page.index('<section class="section"')]
        self.assertEqual(re.findall(r'href="#([^"]+)"', contents), [place for place in places if place not in spots])
        facts = envelope["data"]["facts"]
        self.assertEqual((len(findings), len(spots)), (facts["groups"], facts["spots"]))
        # 台帳の ID の行にも移れる
        for item in MIXED:
            self.assertIn(fixture.finding_id(item["n"]), ids)
        # 絞り込みの対象（data-f・data-s）は、在る指摘と該当箇所だけを指す
        self.assertEqual(sorted(set(reader.attrs("data-f"))), sorted(findings))
        self.assertEqual(sorted(set(reader.attrs("data-s"))), sorted(spots))
        rows = reader.with_class("spot")
        self.assertTrue(all(attrs["data-level"] in findings_mod.LEVELS and attrs["data-state"] in report_html.STATE_CLASSES for attrs in rows))

    def test_same_findings_as_the_detail(self):
        """番号・ID・所在・題名が詳細と同じで、長い題名と所在を省略しない"""
        long_path = "src/" + "very_long_folder_name/" * 6 + "handler.py"
        _envelope, _page, detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED + [{"n": 7, "path": long_path, "line": [5, 5], "viewpoint": "VP-IPA20-06"}]})
        text = "".join(reader.text)
        self.assertEqual(sorted(set(re.findall(r"BB-[0-9a-f]{8}-[0-9]{4}", text))), sorted(set(re.findall(r"BB-[0-9a-f]{8}-[0-9]{4}", detail))))
        self.assertIn(long_path + "（5 行）", text)
        headings = re.findall(r"^### 指摘 ([0-9]+)[:：]? *(.+)$", detail, re.M)
        self.assertTrue(headings)
        for number, title in headings:
            self.assertIn("指摘 %s %s" % (number, re.sub(r"\\(.)", r"\1", title)), text)

    def test_no_findings(self):
        _envelope, _page, _detail, reader, _fixture = self.render({"asset": "self"})
        text = "".join(reader.text)
        self.assertIn("指摘は 0 件です。安全の証明ではありません。", text)
        self.assertNotIn("filter", reader.attrs("id"))
        self.assertIsNone(trr.VERDICT.search(text))

    def test_only_accepted_findings(self):
        """受容した指摘だけの報告書: 「0 件」と書くどの所にも、受容した数を添え、受容の節に移れる"""
        accepted = {"n": 1, "state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": [accepted]})
        text = "".join(reader.text)
        accepted_too = "指摘は 0 件です。このほか、受容した指摘が 1 件あります（修正したものではありません）。"
        # 一覧と詳細の 2 か所。全体の状況は、数（0 件）と図の行で示す。ほかの「0 件」は、優先対応事項と撤回の数だけ
        self.assertEqual((text.count(accepted_too), text.count("指摘は 0 件です。")), (2, 4))
        self.assertEqual(map_rows(page), [("受容", 1, [])])
        self.assertIn("確度が「追跡済み」以上で、対応が必要な指摘は 0 件です。", text)
        self.assertIn('<a href="#closed">「3 診断結果」の「受容・撤回した指摘」</a>', page)

    def test_print_contents_mark_the_tentative_findings(self):
        """印刷用の目次でも、推定だけの指摘が見分けられる"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        contents = page[page.index('class="print-toc"') :]
        contents = contents[: contents.index("</div>")]
        rows = dict((number, "・推定）" in rest) for number, rest in re.findall(r'<li><a href="#f([0-9]+)">(.*?)</a>', contents))
        # 推定だけの指摘（番号は、確認済みの後ろ）だけに付く
        self.assertEqual([number for number, marked in rows.items() if marked], [max(rows, key=int)])

    def test_verdict_words_and_fixed_text(self):
        _envelope, _page, _detail, reader, _fixture = self.render(CUSTOMER)
        text = "".join(reader.text)
        for ft in ("FT-F1", "FT-C1", "FT-C2", "FT-C3", "FT-R1", "FT-R2", "FT-D1", "FT-D2", "FT-D3", "FT-D4"):
            self.assertIn(fixedtext.get(ft), text)
        self.assertIsNone(trr.VERDICT.search(text))


class Behaviour(HtmlCase):
    """report.js と、ページの id・class・属性の取り決め。どちらかの名前だけを変えると、絞り込みや目次が黙って動かなくなる"""

    def setUp(self):
        self.script = safe_io.read_text(os.path.join(paths.plugin_root(), *report_html.JS_FILE))
        self.style = safe_io.read_text(os.path.join(paths.plugin_root(), *report_html.CSS_FILE))

    def test_ids(self):
        reader = self.render({"asset": "self", "findings": MANY})[3]
        wanted = set(re.findall(r'byId\("([^"]+)"\)', self.script))
        self.assertEqual(wanted, {"filter", "q", "hits", "filtered", "filtered-text", "toggle", "toc", "toc-open", "toc-close", "toc-now"})
        self.assertEqual(sorted(wanted - set(reader.attrs("id"))), [])

    def test_selectors(self):
        """スクリプトが探す要素が、どれもページにある（スクリプトが自分で付ける now だけは除く）"""
        reader = self.render({"asset": "self", "findings": MIXED})[3]
        selectors = re.findall(r'(?:all|querySelector|closest)\("([^"]+)"', self.script)
        self.assertGreaterEqual(len(selectors), 12)
        classes = set(name for _tag, attrs in reader.tags for name in (attrs.get("class") or "").split())
        tags = set(tag for tag, _attrs in reader.tags)
        names = set(name for _tag, attrs in reader.tags for name in attrs)
        for selector in selectors:
            with self.subTest(selector=selector):
                self.assertEqual([name for name in re.findall(r"\.([a-z-]+)", selector) if name not in classes | {"now"}], [])
                self.assertEqual([name for name in re.findall(r"(?:^|[\s,])([a-z]+[0-9]?)", selector) if name not in tags], [])
                self.assertEqual([name for name in re.findall(r"\[([a-z-]+)", selector) if name not in names], [])
        for name in re.findall(r'related\("([^"]+)"\)', self.script):
            self.assertIn(name, names)

    def test_first_places_stay_when_filtered(self):
        """優先対応事項の該当箇所と、全体の状況の図は、一覧の絞り込みで隠さない（目印 data-s を付けない）。一覧の側の升目には付く"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        for name, kind in (("priority", 'class="places"'), ("status", 'class="box"')):
            with self.subTest(name=name):
                self.assertIn(kind, part_of(page, name))
                self.assertNotIn("data-s=", part_of(page, name))
        self.assertIn("data-s=", part_of(page, "list"))

    def test_places_tell_how_far_the_fix_was_checked(self):
        """直した箇所の札・読み上げ・升目の説明は、「修正確認済み」だけでなく、確かめた範囲を添える"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        status = "修正確認済み（静的のみ・修正を含む版かは未確認）"
        self.assertIn('<span class="note" aria-hidden="true">%s</span>' % status, page)
        self.assertRegex(page, '<a class="box"[^>]* title="[^"]*・状態 %s）"' % re.escape(status))
        self.assertNotRegex(page, "状態 修正確認済み[^（]")

    def test_listed_in_kev_is_marked(self):
        """KEV に載った指摘は、一覧の重大度の欄と、優先対応事項に入らなかった指摘の並びに、語で示す（ほかの指摘には付けない）。該当するか分からない
        推定の指摘も、重大度の順に（後ろの組に分けずに）並べ、推定の印を付ける"""

        def package(n, confidence):
            return {"n": n, "path": "package.json", "line": [n, n], "area": "deps", "viewpoint": "VP-INC-FW-01", "level": "low", "confidence": confidence, "package": dict(PACKAGE, name="p%d" % n, kev=True)}

        page = self.render({"asset": "self", "findings": MIXED + [package(7, "firm"), package(8, "tentative"), package(9, "tentative")]})[1]
        rows = re.findall(r'<tr class="s-([a-z]+)" data-f="f([0-9]+)">(.*?)</tr>', part_of(page, "list"), re.S)
        main = [level for level, _number, body in rows if "追跡済み" in body or "KEV" in body]
        self.assertEqual(main, ["critical", "critical", "high", "high", "high", "high"])
        self.assertEqual([number for _level, number, body in rows if "KEV" in body and "<span>推定 1</span>" in body], ["3", "4"])
        self.assertIn('<th scope="rowgroup" colspan="6">%s</th>' % (sections.LIST_GROUPS[0] + sections.KEV_GUESS_NOTE), part_of(page, "list"))
        marked = [number for _level, number, body in rows if '<span class="kev">%s</span>' % findings_mod.KEV_MARK in body]
        self.assertEqual(marked, [number for _level, number, body in rows if "依存 " in body])
        self.assertEqual(len(marked), 4)
        priority = part_of(page, "priority")
        self.assertIn('</a> <span class="note">%s。推定の確認／直ちに／診断担当者</span>' % findings_mod.KEV_MARK, priority)
        # 優先対応事項の 3 件めは、該当するか分からない KEV の指摘。該当箇所に推定の印が付き、「推定の該当箇所」の欄に重ねない
        third = re.findall(r'<li class="s-[a-z]+"><p class="no">.*?</dl></li>', priority, re.S)[2]
        self.assertIn('<span class="note" aria-hidden="true">推定</span>', third)
        self.assertNotIn('class="unsure"', third)
        self.assertIn("影響を受ける条件に該当するかは、まだ確認できていません", third)

    def test_listed_guess_beside_a_traced_place(self):
        """1 つの部品に、追跡済みの該当箇所と、KEV に載った推定の該当箇所があるとき: 推定の箇所は「推定の該当箇所」に分ける（修正の依頼に混ぜない）"""
        first = {"n": 1, "path": "a/package.json", "line": [3, 3], "area": "deps", "viewpoint": "VP-INC-FW-01", "level": "low", "package": dict(PACKAGE, kev=False, epss=None)}
        second = dict(first, n=2, path="b/package.json", confidence="tentative", package=dict(PACKAGE, kev=True, advisory="GHSA-j8r2-6x86-q33q"))
        priority = part_of(self.render({"asset": "self", "findings": [first, second]})[1], "priority")
        places, _sep, unsure = priority.partition('<div class="unsure">')
        self.assertEqual(re.findall(r'href="#f1-[0-9]"', places), ['href="#f1-2"'])
        self.assertEqual(re.findall(r'href="#f1-[0-9]"', unsure), ['href="#f1-1"'])
        self.assertIn('<span class="lv s-high">High</span>', places)
        self.assertIn("<dd>部品の更新・置き換え</dd>", unsure)
        self.assertIn("<dd>次のリリースまで</dd>", unsure)

    def test_level_of_the_priority_matches_the_list(self):
        """KEV に載った Critical が修正確認待ちで、同じ部品に KEV の推定が未対応のとき: 優先対応事項の重大度の印は、一覧と同じ"""
        pending = {"state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["NO_ENV"]}}
        first = {"n": 1, "path": "package.json", "line": [3, 3], "area": "deps", "viewpoint": "VP-INC-FW-01", "level": "low", "package": dict(PACKAGE, epss=None)}
        second = dict(first, n=2, confidence="tentative", package=dict(PACKAGE, epss=None, advisory="GHSA-j8r2-6x86-q33q"))
        page = self.render({"asset": "self", "findings": [dict(first, **pending), second]})[1]
        self.assertEqual(re.findall(r'<li class="s-([a-z]+)"><p class="no">', part_of(page, "priority")), ["critical"])
        self.assertEqual(re.findall(r'<tr class="s-([a-z]+)" data-f="f1">', part_of(page, "list")), ["critical"])

    def test_filter_values(self):
        """絞り込みの選択肢は、該当箇所の属性の値とちょうど同じ（選べない値があると、その箇所だけを出せない）。初めは何も選んでいない（全部を
        表示する）。値が 1 つしか無い欄は出さない"""
        wide = MIXED + [{"n": 7, "path": "src/f.py", "level": "unrated", "viewpoint": "VP-ASW-03"}, {"n": 8, "path": "src/g.py", "level": "unclassified", "viewpoint": "VP-ASW-04"}]
        self.assertEqual(re.findall(r'chosen\("([a-z]+)"\)', self.script), ["level", "state", "trust"])
        self.assertEqual(sorted(set(re.findall(r"data\.([a-z]+)", self.script))), ["level", "state", "trust"])
        for findings in (MIXED, wide, MIXED[:1]):
            reader = self.render({"asset": "self", "findings": findings})[3]
            for axis in ("level", "state", "trust"):
                with self.subTest(findings=len(findings), axis=axis):
                    boxes = [attrs for tag, attrs in reader.tags if tag == "input" and attrs.get("name") == axis]
                    self.assertFalse(any("checked" in attrs for attrs in boxes))
                    values = sorted(set(reader.attrs("data-" + axis)))
                    self.assertEqual(sorted(attrs["value"] for attrs in boxes), values if len(values) > 1 else [])

    def test_search_text_is_split_by_place(self):
        """ID とパスで探すと、その該当箇所だけが残る: 親の側で箇所ごとの値を集めた所（内訳の行・升目・再確認の命令・戻るリンク）には、
        検索から外す印 data-skip が付いている"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        blocks = re.findall(r'<article class="finding .*?</article>', page, re.S)
        self.assertEqual(len(blocks), 4)
        self.assertTrue(any('<p class="marks"' in block for block in blocks))
        for block in blocks:
            # 該当箇所の並びを除いた、親の側（見出し・影響・直し方と、該当箇所の後ろの確かめ方・資料・記録）
            parent = block[: block.index('<div class="spots">')] + block[block.index('<div class="verify">') :]
            bare = re.sub(r"<(div|p)\b[^>]*\bdata-skip\b[^>]*>.*?</\1>", "", parent, flags=re.S)
            self.assertIn("BB-", parent)
            self.assertNotIn("BB-", bare)
            self.assertNotRegex(bare, r"(?:src|web)/|requirements\.txt")
            self.assertIn("想定される影響", bare)
            self.assertRegex(bare, "CWE-|A03:2025")

    def test_columns_of_the_list(self):
        """一覧の列は 番号・指摘と該当箇所・重大度・確度・状態・対応 の 6 つで、どの行もそろう。確度と状態は、該当箇所の数の内訳。対応は、指摘の
        見出しに出す物と同じ。狭い画面で列の見出しが消えても分かるように、欄の中にも名前を入れる"""
        page = self.render({"asset": "self", "findings": MIXED + [dict(MIXED[4], n=7, viewpoint="VP-ASW-03")]})[1]
        listing = part_of(page, "list")
        self.assertEqual(re.findall('<th scope="col">([^<]+)</th>', listing), ["番号", "指摘と該当箇所", "重大度", "確度", "状態", "対応"])
        rows = re.findall(r'<tr class="s-[a-z]+" data-f="f([0-9]+)">(.*?)</tr>', listing, re.S)

        def cell(body, name, label):
            found = re.findall('<td class="%s"><span class="lbl">%s</span>(.*?)</td>' % (name, label), body)
            self.assertEqual(len(found), 1)
            return re.findall("<span>([^<]+)</span>", found[0])

        cells = dict((number, [cell(body, name, label) for name, label in (("trust", "確度"), ("state", "状態"), ("do", "対応"))]) for number, body in rows)
        self.assertEqual(sorted(cells), ["1", "2", "3", "4", "5"])
        self.assertTrue(all(body.count("<td") == 5 for _number, body in rows))
        # 状態の内訳は、推定を分ける（一覧の「未対応」を足した数が、全体の状況の「未対応」と同じになるように）
        self.assertEqual(cells["2"], [["追跡済み 2", "推定 1"], ["未対応 1", "未対応（推定）1", "修正確認済み 1"], ["修正", "次のリリースまで", "開発担当者"]])
        self.assertEqual([values[2][0] for _number, values in sorted(cells.items())], ["部品の更新・置き換え", "修正", "再確認", report_html.NO_HANDLING, "推定の確認"])
        listed = [int(count) for _number, values in cells.items() for count in re.findall("未対応 ([0-9]+)", " ".join(values[1]))]
        self.assertEqual(sum(listed), dict((label, count) for label, count, _cells in map_rows(page))["未対応"])
        self.assertEqual(re.findall('<th scope="rowgroup" colspan="6">([^<]+)</th>', listing), list(sections.LIST_GROUPS))
        heads = dict(re.findall(r'<article class="finding [^"]*" id="f([0-9]+)">(.*?)</header>', page, re.S))
        for number, values in cells.items():
            with self.subTest(number=number):
                found = re.findall("<div><dt>([^<]+)</dt><dd>([^<]+)</dd></div>", heads[number])
                self.assertEqual(found, [] if values[2] == [report_html.NO_HANDLING] else list(zip(findings_mod.HANDLING_HEADS, values[2])))
        self.assertIn(sections.NUMBER_NOTE, listing)

    def test_print_shows_what_the_filter_hid(self):
        """絞り込んだまま印刷しても、隠した指摘・該当箇所・一覧の行・升目が紙に出る。目次の引き出しと絞り込みの欄は出さない"""
        rules = self.style[self.style.index("@media print") :]
        for selector in (".finding[hidden]", ".spot[hidden]", ".index tbody[hidden]", ".index tr[hidden]", ".places li[hidden]", "a.box[hidden]"):
            with self.subTest(selector=selector):
                self.assertRegex(rules, re.escape(selector) + r"[^{}]*\{ display: (?!none)[a-z-]+ !important")
        self.assertRegex(rules, r"\.toc, \.toc-open, \.filter, \.filtered,[^{}]*\{ display: none !important")
        self.assertIn(".print-toc { display: block;", rules)
        self.assertIn(".print-toc { display: none; }", self.style[: self.style.index("@media print")])

    def test_print_keeps_headings_with_their_content(self):
        """印刷で、見出しだけがページの終わりに残らない（一覧の組の見出しの行を含む）。表の行は途中で切らない"""
        rules = self.style[self.style.index("@media print") :]
        for name, selectors in (("break-after", ("h3", "h4", ".finding > header", ".spot > summary", ".index tr.group")), ("break-inside", ("tr", ".first > li"))):
            listed = re.search(r"\n  ([^{}\n]+) \{ %s: avoid; \}" % name, rules).group(1).split(", ")
            for selector in selectors:
                with self.subTest(rule=name, selector=selector):
                    self.assertIn(selector, listed)
        self.assertIn('<tr class="group">', self.render({"asset": "self", "findings": MIXED})[1])


class Summary(HtmlCase):
    """総括（対応が必要な指摘の数・重大度の札・該当箇所の図・優先対応事項・留意事項）と、診断範囲の図"""

    def test_map_has_every_place_once(self):
        """どの該当箇所も、状態に合う 1 つの行に 1 回だけ出る。行の数はマスの数と同じで、重大度の高い順に並ぶ"""
        accepted = {"n": 9, "state": "accepted", "viewpoint": "VP-ASW-04", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        # 番号の順と重大度の順が違う形にする（高い指摘の中の低い箇所が、次の指摘の箇所より先に来る）
        more = [{"n": 7, "path": "src/f.py", "level": "low"}, {"n": 8, "path": "src/g.py", "level": "medium", "viewpoint": "VP-ASW-04"}, accepted]
        envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED + more})
        spots = dict((attrs["id"], attrs) for attrs in reader.with_class("spot"))
        rows = map_rows(page)
        self.assertEqual(rows.pop(), ("受容", 1, []))
        self.assertEqual([label for label, _count, _cells in rows], list(MAP_LABELS.values()))
        self.assertEqual(sorted(place for _label, _count, cells in rows for place, _classes in cells), sorted(spots))
        for label, count, cells in rows:
            with self.subTest(row=label):
                self.assertEqual(count, len(cells))
                levels = [findings_mod.LEVELS.index(spots[place]["data-level"]) for place, _classes in cells]
                self.assertEqual(levels, sorted(levels))
                for place, classes in cells:
                    attrs = spots[place]
                    self.assertIn("s-" + attrs["data-level"], classes)
                    self.assertIn(report_html.STATE_CLASSES[attrs["data-state"]], classes)
                    kind = "guess" if attrs["data-state"] == "open" and attrs["data-trust"] == "tentative" else report_html.STATE_CLASSES[attrs["data-state"]]
                    self.assertEqual(label, MAP_LABELS[kind])
                    self.assertEqual("guess" in classes, kind == "guess")
        facts = envelope["data"]["facts"]
        self.assertEqual(sum(count for _label, count, _cells in rows), facts["spots"])
        # 指摘の数と該当箇所の数の関係を、図の前に書く。修正確認済みには、確認した範囲を添える
        self.assertIn("<caption>対応が必要な該当箇所は %d か所です（1 つの指摘に 2 か所以上あることがあります）。" % sum(count for _label, count, _cells in rows[:3]), page)
        self.assertIn("修正確認済み<small>対応は不要。確認した範囲: 静的のみ（修正を含む版かは未確認）</small>", page)
        # 件数の内訳の表の列は、図の行と同じ名前・同じ数（同じ名前の数が、2 つの所で食い違わない）。受容は表に入れず、下に書く
        table = part_of(page, "counts")
        self.assertIn("<caption>該当箇所の数（か所）</caption>", table)
        total = re.search(r'<tr class="total"><th scope="row">合計</th>(.*?)</tr>', table).group(1)
        names = re.findall('<th scope="col" class="num">([^<]+)</th>', table)
        self.assertEqual(list(zip(names, [int(count) for count in re.findall(r">([0-9]+)<", total)])), [(label, count) for label, count, _cells in rows] + [("合計", facts["spots"])])
        for level, body in re.findall(r'<tr><th scope="row"><span class="lv s-([a-z]+)">[^<]+</span></th>(.*?)</tr>', table):
            values = [int(count) for count in re.findall(r">([0-9]+)<", body)]
            self.assertEqual((values[-1], values[-1]), (sum(values[:-1]), sum(1 for attrs in spots.values() if attrs["data-level"] == level)), level)
        self.assertIn("<li>受容した指摘 1 件は、この表に入れていません（件数は、指摘 ID の数です）。</li>", table)

    def test_work_outside_the_code(self):
        """鍵の入れ替えなどコードの外の対応がある、修正確認済みの指摘は、図の行・一覧と見出しの対応の欄・再確認の結果・診断担当者の対応事項に、済んだかは
        確かめていないと書く"""
        fixed = {"state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        page = self.render({"asset": "self", "findings": [dict(fixed, n=1, viewpoint="VP-INC-CF-06"), dict(fixed, n=2, path="src/b.py")]})[1]
        self.assertIn("修正確認済み<small>対応は、鍵・パスワードの入れ替えなどが済んでいれば不要。確認した範囲: 静的のみ（修正を含む版かは未確認）</small>", page)
        done = re.findall('<span class="lbl">対応</span><span>([^<]+)</span>', part_of(page, "list"))
        self.assertEqual(sorted(done), sorted(["失効と入れ替えが済んでいれば不要", report_html.NO_HANDLING]))
        step = consequences.FIRST_STEPS["VP-INC-CF-06"][0]
        self.assertEqual(page.count("<p>確かめていないこと: %sが済んだか。済んでいなければ、直ちに行ってください。</p>" % step), 1)
        self.assertEqual(page.count("コードの外の対応が済んだかの確認（該当箇所 1-1: %s）" % step), 1)
        heads = dict(re.findall(r'<article class="finding [^"]*" id="f([0-9]+)">(.*?)</header>', page, re.S))
        shown = [re.findall("<div><dt>([^<]+)</dt><dd>([^<]+)</dd></div>", heads[number]) for number in ("1", "2")]
        self.assertEqual(shown, [[("対応内容", "失効と入れ替えが済んでいれば不要")], []])

    def test_malicious_package(self):
        """悪性と報告された部品は、HTML でも、題名・重大度・対応・影響・勧告へのリンクが、要約と詳細と同じ中身になる。検証の AI が下げた確度では、推定の印を
        付けない"""
        package = {"ecosystem": "npm", "name": "lib", "version": "1.0.0", "advisory": "GHSA-2222-3333-4444", "aliases": ["CMP-07"], "kev": True, "epss": None, "cvss": [], "flow": False}
        given = {"n": 1, "area": "deps", "viewpoint": "VP-INC-SC-01", "path": "package-lock.json", "level": "unrated", "confidence": "tentative", "package": package}
        page = self.render({"asset": "self", "findings": [given, {"n": 2, "level": "critical"}]})[1]
        row = re.search(r'<tr class="s-critical" data-f="f1">(.*?)</tr>', part_of(page, "list"), re.S).group(1)
        for text in ("依存 lib（npm）の侵害された版（悪性のコードの報告）", "<span>追跡済み 1</span>", '<span class="kev">%s</span>' % findings_mod.KEV_MARK, "<span>直ちに</span>"):
            self.assertIn(text, row)
        self.assertNotIn("推定", row)
        article = re.search(r'<article class="finding [^"]*" id="f1">(.*?)</article>', page, re.S).group(1)
        self.assertIn("悪性のコードを含むと報告された部品を使い続けることになり、", article)
        self.assertIn(consequences.MALICIOUS_STEP[0] + "、部品の更新・置き換え", article)
        self.assertIn('href="https://github.com/advisories/GHSA-2222-3333-4444"', article)
        self.assertIn("本プラグインの侵害版の一覧の CMP-07", article)

    def test_ranges_of_the_check(self):
        """1 か所の指摘が 2 件とも修正確認済みで、確認した範囲が違うとき、どちらの範囲も、版を確かめたかとの組のまま書く"""
        same = {"path": "src/a.py", "line": [3, 4], "state": "fixed"}
        first = {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}
        second = {"result": "resolved", "range": "staging", "version_check": "verified", "confidence": "confirmed"}
        page = self.render({"asset": "self", "findings": [dict(same, n=1, regression=first), dict(same, n=2, viewpoint="VP-IPA20-05", regression=second)]})[1]
        self.assertIn("<small>対応は不要。確認した範囲: 静的のみ（修正を含む版かは未確認）、検証環境</small>", page)

    def test_many_places_are_grouped(self):
        """マスが多い図は、マスに番号を書けないので、指摘ごとにまとめて、指摘の番号を先に置く（どのマスがどの指摘かが分かるように）"""
        with mock.patch.object(report_html, "MAP_SIZES", ((3, ""), (120, " mid"))):
            page = self.render({"asset": "self", "findings": MIXED})[1]
        table = page[page.index('<table class="map mid">') : page.index('<div class="legend">')]
        groups = re.findall(r'<span class="of"><a href="#f([0-9]+)"><span class="vh">指摘 </span>\1</a>(.*?</a>)</span>(?=<span class="of">|</div>)', table)
        self.assertEqual([(number, re.findall('href="#f([0-9]+-[0-9]+)"', cells)) for number, cells in groups], [("1", ["1-1"]), ("2", ["2-1"]), ("2", ["2-2"]), ("4", ["4-1"]), ("3", ["3-1"]), ("2", ["2-3"])])
        self.assertNotIn('class="of"', self.render({"asset": "self", "findings": MIXED})[1])

    def test_marks_tell_the_state(self):
        """目次の指摘の印は、塗り方で状態も示す（塗り = 未対応・枠だけ = 修正確認待ち・済 = 修正確認済み。凡例と同じ）。読み上げの文も同じ"""
        page = self.render({"asset": "self", "findings": MIXED + [dict(MIXED[4], n=7, viewpoint="VP-ASW-03")]})[1]
        toc = page[page.index('<nav class="toc"') : page.index("</nav>")]
        marks = re.findall(r'<li class="item" data-f="f([0-9]+)"><a href="#f\1"><span class="sq ([^"]+)" aria-hidden="true">([^<]+)</span><span class="vh">([^<]+)</span><span class="n"><small>指摘</small> \1</span>', toc)
        self.assertEqual([(number, letter, words) for number, _classes, letter, words in marks], [
            ("1", "C", "重大度 Critical・未対応。"), ("2", "H", "重大度 High・未対応。"), ("3", "H", "重大度 High・修正確認待ち。"), ("4", "済", "重大度 High・修正確認済み。"),
            ("5", "L?", "重大度 Low（推定）・未対応。"),
        ])
        self.assertEqual([classes.split()[1:] for _number, classes, _letter, _words in marks], [[], [], ["st-pending"], ["st-fixed"], ["guess"]])

    def test_legend_has_only_what_is_shown(self):
        """点線のマスが無いときは、点線の見方を出さない（推定が修正確認済みの物だけのとき）"""
        fixed = dict(MIXED[4], n=1, confidence="tentative")
        for findings, expected in ((MIXED, True), ([fixed, {"n": 2, "path": "src/b.py"}], False)):
            with self.subTest(findings=len(findings)):
                self.assertEqual("点線と ? = 推定" in self.render({"asset": "self", "findings": findings})[1], expected)

    def test_premise_is_beside_the_number(self):
        """対応が必要な指摘の数のすぐ下に、どこまで診断した結果か・AI による診断であることを書く（数だけが伝わらないように）"""
        tail = "AI による診断で、人の専門家による確認は含みません。内訳は"
        coverage = [["VP-ASW-01", "finding", None], ["VP-ASW-02", "clean", None]]
        retest = {"mode": "retest", "findings": MIXED[2:3] + MIXED[4:5], "events": [{"name": "retest_selected", "finding_ids": [3, 5]}]}
        rows = (
            ({"args": {"areas": ["static", "deps"]}, "findings": MIXED[:1], "events": [{"name": "ledger_ingest", "coverage": coverage}]}, "診断項目 87 項目のうち、2 項目を判定した結果です（設定・依存の診断はしていません）。"),
            (retest, "再確認の対象 2 件の結果は、解消 1・判定不能 1 です。"),
            ({"args": {"report_only": True, "areas": []}, "findings": MIXED[:1]}, "この報告書は、記録に残る指摘の今の状態を示すもので、新しい診断はしていません。"),
        )
        for spec, expected in rows:
            with self.subTest(expected=expected):
                page = self.render(dict({"asset": "self"}, **spec))[1]
                self.assertIn('<p class="premise">%s%s<a href="#coverage">「5 診断範囲」</a>を参照してください。</p>' % (expected, tail), part_of(page, "status"))
                self.assertLess(page.index('<p class="premise">'), page.index('<table class="map'))

    def test_pending_and_tentative_at_one_place(self):
        """同じ場所に、直しかけの追跡済みと、未対応の推定があるとき: 地図の行・マスの「?」・絞り込みの値が、どれも推定でそろう"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n"}
        findings = [dict(same, n=1, state="fix_pending"), dict(same, n=2, viewpoint="VP-IPA20-05", confidence="tentative")]
        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": findings})
        self.assertEqual(map_rows(page), [(MAP_LABELS["guess"], 1, [("f1-1", ["s-high", "st-open", "guess"])])])
        self.assertEqual(reader.attrs("data-trust"), ["tentative"])

    def test_headline_and_levels(self):
        """「対応が必要な指摘」の数は、重大度の札の合計と、修正確認済みだけの指摘を除いた数に等しい。1 件以上なら 0 件の断りを出さない"""
        envelope, page, _detail, _reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        total = self.headline(page)
        self.assertEqual(total, envelope["data"]["facts"]["groups"])
        self.assertEqual(self.headline(self.render({"asset": "self", "findings": MIXED[4:5] + MIXED[2:3]})[1]), 1)
        chips = page[page.index('<ul class="levels"') :]
        chips = re.findall(r'<li><span class="lv s-[a-z]+">([^<]+)</span><span class="word">([^<]*)</span><b>([0-9]+)</b> 件<span class="when">([^<]+)</span></li>', chips[: chips.index("</ul>")])
        self.assertEqual(sum(int(count) for _level, _word, count, _when in chips), total)
        self.assertEqual([(level, word, when) for level, word, _count, when in chips], [("Critical", "緊急", "直ちに"), ("High", "重要", "次のリリースまで"), ("Low", "注意", "余裕のあるときに")])
        self.assertNotIn(report_html.NOTHING_LEFT, page)
        # 推定だけの指摘も数に入るので、その数を添える（どれも推定なら、すぐ下の断りだけにする）
        self.assertIn("<b>4</b> 件<small>うち推定だけのもの 1 件</small></p>", page)
        self.assertNotIn("うち推定だけのもの", self.render({"asset": "self", "findings": [MIXED[1]]})[1])

    def test_numbers_of_the_raised_level(self):
        """KEV で引き上げた後の重大度で、全体の状況の札・件数の表・一覧・絞り込みの値がそろう（台帳の重大度のままの欄を残さない）。修正済みの版は、
        優先対応事項に、対象の勧告の物を書く"""

        def package(n, confidence, kev):
            given = dict(PACKAGE, name="p%d" % n, kev=kev, epss=None)
            return {"n": n, "path": "package.json", "line": [n, n], "area": "deps", "viewpoint": "VP-INC-FW-01", "level": "low", "confidence": confidence, "package": given}

        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": [package(1, "firm", True), package(2, "tentative", True), package(3, "firm", False)]})
        chips = page[page.index('<ul class="levels"') :]
        chips = re.findall(r'<li><span class="lv s-[a-z]+">([^<]+)</span><span class="word">[^<]*</span><b>([0-9]+)</b> 件', chips[: chips.index("</ul>")])
        self.assertEqual(chips, [("Critical", "1"), ("High", "1"), ("Low", "1")])
        self.assertEqual(re.findall(r'<tr class="s-([a-z]+)" data-f="f[0-9]+">', part_of(page, "list")), ["critical", "high", "low"])
        self.assertEqual(sorted(set(reader.attrs("data-level"))), ["critical", "high", "low"])
        self.assertEqual(re.findall(r'<li class="s-([a-z]+)"><p class="no">', part_of(page, "priority")), ["critical", "high", "low"])

    @staticmethod
    def headline(page):
        """「対応が必要な指摘」の数"""
        return int(re.search(r'<h3 id="status">全体の状況</h3><p class="headline">対応が必要な指摘 <b>([0-9]+)</b> 件(?:<small>[^<]+</small>)?</p>', page).group(1))

    def test_recommendations_and_the_rest_add_up(self):
        """優先対応事項と、このほかの指摘を合わせると、「対応が必要な指摘」のちょうど全部になる（推定だけの指摘も落とさず、重ねない）。要約も同じ"""
        more = [{"n": 10 + index, "path": "src/x%d.py" % index, "viewpoint": viewpoint, "level": "medium"} for index, viewpoint in enumerate(("VP-ASW-03", "VP-ASW-04", "VP-ASW-06"))]
        where = '該当箇所は<a href="#list">「3 診断結果」の「指摘一覧」</a>にあります。</p>'
        for findings, waiting in ((MIXED, 1), (MIXED + more, 1), (MIXED[:1], 0), ([MIXED[1]], 1)):
            with self.subTest(findings=len(findings)):
                envelope, page, _detail, _reader, _fixture = self.render({"asset": "self", "findings": findings})
                priority = part_of(page, "priority")
                top = re.findall(r'<div class="what"><h4><a href="#f([0-9]+)">', priority)
                listed = re.findall(r'<li><span class="sq ([^"]+)" aria-hidden="true">[^<]+</span><span class="vh">[^<]+</span> <a href="#f([0-9]+)">指摘 \2 ([^<]+)</a> <span class="note">([^<]+)</span></li>', priority)
                rest = [number for _classes, number, _title, _handling in listed]
                self.assertEqual(sorted(top + rest, key=int), ["%d" % number for number in range(1, self.headline(page) + 1)])
                self.assertEqual(sum(1 for classes, _number, _title, _handling in listed if "guess" in classes), waiting)
                # 残りの指摘にも、対応内容・目安・担当を書く（一覧の「対応」の欄と同じ物）
                cells = dict(re.findall(r'data-f="f([0-9]+)">.*?<td class="do"><span class="lbl">対応</span>(.*?)</td>', part_of(page, "list"), re.S))
                self.assertEqual([handling for *_rest, handling in listed], ["／".join(re.findall("<span>([^<]+)</span>", cells[number])) for number in rest])
                sentence = "このほか、対応が必要な指摘が %d 件あります" % len(rest)
                self.assertEqual("%s。%s" % (sentence, where) in priority, bool(rest))
                with open(envelope["data"]["summary_path"], encoding="utf-8") as handle:
                    line = next((line for line in handle.read().split("\n") if line.startswith("- " + sentence)), "")
                self.assertEqual(re.findall("指摘 ([0-9]+)「", line), rest)
                self.assertEqual(line.count("（推定の確認／"), waiting)
                self.assertEqual("対応が必要な指摘は 0 件です。" in priority, not top)

    def test_a_long_rest_is_counted(self):
        """このほかの指摘が多ければ、残りを数で示す（黙って切らない）"""
        many = [{"n": n, "viewpoint": vid, "path": "src/%d.py" % n} for n, vid in enumerate(sorted(consequences.NAMES)[: report_html.REST_SHOWN + 5], 1)]
        priority = part_of(self.render({"asset": "self", "findings": many})[1], "priority")
        self.assertIn("このほか、対応が必要な指摘が %d 件あります。" % (report_html.REST_SHOWN + 2), priority)
        self.assertEqual(len(re.findall(r'指摘 [0-9]+ [^<]+</a> <span class="note">', priority)), report_html.REST_SHOWN)
        self.assertIn("<li>ほか 2 件</li></ul>", priority)

    def test_priority_items(self):
        """優先対応事項は、指摘の番号と題名（一覧・詳細と同じ）・重大度・影響・該当箇所・対応内容・対応の目安・担当を出す。推定の該当箇所は分ける"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        items = re.findall(r'<li class="(s-[a-z]+)"><p class="no"><small>指摘</small> ([0-9]+)</p><div class="what"><h4><a href="#f\2">([^<]+)</a> <span class="lv \1">[^<]+</span></h4><p>([^<]+)</p>(.*?)</div><dl class="who">(.*?)</dl></li>', part_of(page, "priority"), re.S)
        self.assertEqual([(number, title) for _level, number, title, _impact, _body, _who in items],
                         [("1", "依存 requests（PyPI）の既知の脆弱性"), ("2", "SQL インジェクション"), ("3", consequences.name_of("VP-ASW-05"))])
        self.assertTrue(all(impact.endswith("おそれがあります。") or "KEV 掲載" in impact for _level, _number, _title, impact, _body, _who in items))
        self.assertEqual([dict(re.findall("<dt>([^<]+)</dt><dd>([^<]+)</dd>", who)) for *_rest, who in items], [
            {"対応内容": "部品の更新・置き換え", "対応の目安": "直ちに", "担当": "開発担当者（依存関係の管理）"},
            {"対応内容": "修正", "対応の目安": "次のリリースまで", "担当": "開発担当者"},
            {"対応内容": "再確認", "対応の目安": "次のリリースまで", "担当": "診断担当者"},
        ])
        self.assertIn('<div class="unsure"><p>推定の該当箇所（診断担当者の確認後に対応）</p>', items[1][4])
        # 親の観点がどれも推定なら、題名は、同じ場所の追跡済みの観点の名前にして、どの指摘の該当箇所かを添える
        same = {"path": "src/a.py", "line": [5, 5]}
        given = [dict(same, n=1, confidence="tentative"), {"n": 2, "path": "src/b.py", "confidence": "tentative"}, dict(same, n=3, viewpoint="VP-ASW-05")]
        page = self.render({"asset": "self", "findings": given})[1]
        self.assertIn('<h4><a href="#f1">%s（指摘 1 の該当箇所）</a>' % consequences.name_of("VP-ASW-05"), page)

    def test_follow_up_of_the_auditor(self):
        """推定の指摘の確認と、未実施の診断は、診断担当者の対応事項として、優先対応事項の後ろに必ず出す"""
        priority = part_of(self.render({"asset": "self", "findings": MIXED})[1], "priority")
        follow = priority[priority.index("<h4>診断担当者の対応事項</h4>") :]
        self.assertEqual(re.findall(r"<li><p>([^<（]+)", follow), ["推定の指摘の確認と、確度の見直し", "未実施の診断項目 59 項目の診断"])
        self.assertIn("該当箇所 2-2・4-1。指摘 ID 2 件: Medium 1・Low 1", follow)

    def test_only_guesses(self):
        """推定の指摘だけなら、数のすぐ下に、修正の依頼に使わない旨を出す。ほかでは出さない"""
        self.assertIn('</ul><p class="lead">%s</p>' % report_html.ONLY_GUESSES, self.render({"asset": "self", "findings": [MIXED[1]]})[1])
        self.assertNotIn(report_html.ONLY_GUESSES, self.render({"asset": "self", "findings": MIXED})[1])
        # KEV に載った推定の指摘が優先対応事項に出ていても、推定だけなら断る
        self.assertIn(report_html.ONLY_GUESSES, self.render({"asset": "self", "findings": [dict(MIXED[3], confidence="tentative")]})[1])

    def test_criteria_use_the_same_marks(self):
        """評価基準の重大度の表は、本文と同じ札と語を使い、対応の目安が優先対応事項と同じ。確度と状態の名前は、台帳の表示の語"""
        page = part_of(self.render({"asset": "self", "findings": MIXED})[1], "criteria")
        rows = re.findall(r'<th scope="row" class="plain"><span class="lv s-([a-z]+)">([^<]+)</span> <span class="word">([^<]+)</span></th><td>([^<]+)</td>', page)
        self.assertEqual(rows, [(level, severity.label(level), sections.LEVEL_WORDS[level], sections.WHEN_LABELS[level]) for level in ("critical", "high", "medium", "low")])
        self.assertIn("未分類・未評価</th><td>%s</td>" % sections.WHEN_UNKNOWN, page)
        self.assertEqual([name for name, _text in sections.CONFIDENCE_MEANINGS], [state_map.confidence_label(level) for level in ("confirmed", "firm", "tentative")])
        names = [name for name, _text in sections.STATE_MEANINGS]
        self.assertEqual(names[:4], [findings_mod.STATE_LABELS[state] for state in ("open", "fix_pending", "fixed", "accepted")])
        for name in names + [name for name, _text in sections.CONFIDENCE_MEANINGS]:
            self.assertIn('<th scope="row" class="plain">%s</th>' % name, page)

    def test_how_it_was_done_comes_first(self):
        """留意事項の先頭で、AI が読んだこと・人の専門家の確認が無いこと・動いているシステムと悪用の有無を確認していないことを書く"""

        def first_line(spec):
            return re.search("<li>([^<]+)</li>", part_of(self.render(spec)[1], "notes")).group(1)

        line = first_line(CUSTOMER)
        for word in ("人の専門家による確認は含みません", "動いているシステムに要求は送っていません", "実際に悪用されたかどうかは確認していません"):
            self.assertIn(word, line)
        # 読んだ物は、この実行で行った診断の種類だけ（診断するファイルが無かった種類も除く）。再確認と、報告書だけの実行では、種類を書かない
        coverage = [["VP-ASW-01", "finding", None], ["VP-INC-FW-01", "clean", None]]
        nothing = {"work": {"phases": {"config": {"planned": True, "packets": 0}}}}
        for args, tmp, read in (
            ({"areas": ["static", "deps", "config"]}, {}, "（コード・設定・依存の記録）"),
            ({"areas": ["static", "deps", "config"]}, nothing, "（コード・依存の記録）"),
            ({"areas": ["static", "deps"]}, {}, "（コード・依存の記録）"),
            ({"areas": ["config"]}, {}, "（設定）"),
            ({"report_only": True, "areas": []}, {}, ""),
        ):
            with self.subTest(args=args, tmp=sorted(tmp)):
                line = first_line({"asset": "self", "args": args, "findings": MIXED[:1], "events": [{"name": "ledger_ingest", "coverage": coverage}], "tmp": tmp})
                self.assertTrue(line.startswith("AI がリポジトリの中身%sを読んで行った診断です。" % read), line)
        line = first_line({"asset": "self", "mode": "retest", "findings": MIXED[:1], "events": [{"name": "retest_selected", "finding_ids": [1]}]})
        self.assertTrue(line.startswith("AI がリポジトリの中身を読んで行った診断です。"), line)

    def test_nothing_left(self):
        """対応が必要な指摘が 0 件なら、数のすぐ下で、安全の証明ではないことと、診断していない範囲を示す"""
        fixed = {"n": 1, "state": "fixed", "regression": {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}}
        for findings in ([], [fixed]):
            with self.subTest(findings=len(findings)):
                page = self.render({"asset": "self", "findings": findings})[1]
                self.assertIn('対応が必要な指摘 <b>0</b> 件</p><p class="lead">%s（<a href="#limits">「5 診断範囲」の「診断していない範囲と制約」</a>を参照）。</p>' % report_html.NOTHING_LEFT, page)

    def test_size_of_the_squares(self):
        """該当箇所が増えたら、マスを小さくする（画面が図だけで埋まらないように）"""
        for sizes, expected in ((((6, ""), (9, " mid")), "map"), (((5, ""), (9, " mid")), "map mid"), (((1, ""), (5, " mid")), "map small")):
            with self.subTest(sizes=sizes), mock.patch.object(report_html, "MAP_SIZES", sizes):
                self.assertIn('<table class="%s">' % expected, self.render({"asset": "self", "findings": MIXED})[1])

    def test_coverage_squares(self):
        """診断範囲の図のマスの数は、凡例の数・文の数と一致する。診断をしていない報告書（再確認と、報告書だけの実行）には図を出さない"""
        coverage = [["VP-ASW-01", "finding", None], ["VP-ASW-02", "clean", None], ["VP-ASW-03", "clean", None]]
        page = self.render({"asset": "self", "findings": MIXED[:1], "events": [{"name": "ledger_ingest", "coverage": coverage}]})[1]
        squares = page[page.index('<div class="dots"') :]
        squares = re.findall(r'<i class="([a-z]+)"></i>', squares[: squares.index("</div>")])
        keys = dict(re.findall(r'<li><i class="([a-z]+)" aria-hidden="true"></i>[^<]+ <b>([0-9]+)</b></li>', page))
        self.assertEqual(sorted(keys), ["done", "outside", "undone"])
        for kind, count in keys.items():
            self.assertEqual(squares.count(kind), int(count), kind)
        self.assertEqual(int(keys["done"]), 3)
        sentence = "診断範囲: 未完了。診断項目 %d 項目のうち、3 項目を判定しました（未実施 %s 項目・対象外 %s 項目）。" % (len(squares), keys["undone"], keys["outside"])
        for name in ("notes", "covered"):
            self.assertIn(sentence, part_of(page, name))
        for spec in (
            {"asset": "self", "mode": "retest", "findings": MIXED[:1], "events": [{"name": "retest_selected", "finding_ids": [1]}]},
            {"asset": "self", "args": {"report_only": True, "areas": []}, "findings": MIXED[:1]},
        ):
            with self.subTest(spec=sorted(spec)):
                page = self.render(spec)[1]
                self.assertNotIn('class="dots"', page)
                self.assertIn("診断範囲: 未完了。", part_of(page, "covered"))


class Blocks(HtmlCase):
    """指摘と該当箇所の中身の書き方"""

    REMEDIATION = {"diff": "-old(name)\n+new(name)\n  same()\n", "root_fix": "根本の案の文", "mitigation": "保険の案の文", "regression_test": "def test_x():\n    pass\n"}

    @staticmethod
    def code_rows(page, caption):
        """見出しが caption のコードの枠ごとの、行の [(要素の名前と属性の文字列, 中身)]。どの行も、文字としての改行で終わる"""
        frames = re.findall(r"<figure class=\"code\"><figcaption>(.*?)</figcaption><pre tabindex=\"0\"><code>(.*?)</code></pre></figure>", page, re.S)
        return [
            [(tag + attributes, text) for tag, attributes, text in re.findall(r"<(span|ins|del)([^>]*)>([^\n]*)\n</\1>", body)] for head, body in frames if '<span class="k">%s</span>' % caption in head
        ]

    def test_line_numbers(self):
        """引用には、対象のファイルの行番号を付ける。行の数が所在と合わない引用（伏せて減った・途中で切った）と、差分・テスト案には付けない"""
        item = {"n": 1, "path": "src/a.py", "line": [41, 43], "remediation": self.REMEDIATION}
        for snippet, expected in (
            ("a = 1\n\nrun(a)\n", ['span data-n="41"', 'span data-n="42"', 'span data-n="43"']),
            ("a = 1\n\nrun(a)", ['span data-n="41"', 'span data-n="42"', 'span data-n="43"']),
            ("a = 1\nrun(a)\n", ["span", "span"]),
        ):
            with self.subTest(snippet=snippet):
                page = self.render({"asset": "self", "findings": [dict(item, snippet=snippet)]})[1]
                quotes = self.code_rows(page, "該当コード")
                self.assertEqual([[attributes for attributes, _text in rows] for rows in quotes], [expected])
                self.assertEqual([text for _attributes, text in quotes[0]], snippet.rstrip("\n").split("\n"))
                for caption in ("修正案（差分）", "テスト案"):
                    self.assertNotIn("data-n", str(self.code_rows(page, caption)))

    def test_changed_lines_are_marked(self):
        """差分の足した行と消した行は、色と記号だけでなく、要素（ins・del）でも示す"""
        page = self.render({"asset": "self", "findings": [{"n": 1, "remediation": self.REMEDIATION}]})[1]
        self.assertEqual(self.code_rows(page, "修正案（差分）"), [[("del", "-old(name)"), ("ins", "+new(name)"), ("span", "  same()")]])

    def test_written_by_ai_is_always_marked(self):
        """AI が書いた文（説明・修正案・テスト案）の見出しには、親でも該当箇所でも必ず印が付く。引用には付けない"""
        same = dict(self.REMEDIATION, diff="-a\n+b\n")
        findings = [
            {"n": 1, "path": "src/a.py", "snippet": "x\n", "rationale": "説明の文", "remediation": same},
            {"n": 2, "path": "src/b.py", "snippet": "y\n", "rationale": "説明の文", "remediation": same},
            {"n": 3, "path": "src/c.py", "viewpoint": "VP-ASW-05", "rationale": "説明の文", "remediation": self.REMEDIATION},
        ]
        page = self.render({"asset": "self", "findings": findings})[1]
        heads = re.findall(r'<(?:p class="cap"|figcaption)><span class="k">([^<]+)</span>(.*?)</(?:p|figcaption)>', page, re.S)
        marks = {"該当コード": "", findings_mod.FIX_LABEL: "", "問題点": findings_mod.AI_TEXT}
        marks.update((name, findings_mod.AI_PLAN) for name in ("修正案（差分）", "根本的解決", "保険的対策", "テスト案"))
        self.assertEqual(set(name for name, _rest in heads), set(marks))
        for name, rest in heads:
            self.assertEqual(re.findall(r'<span class="ai">([^<]+)</span>', rest), [marks[name]] if marks[name] else [], name)
        # 案は、共通の物が親に 1 回と、違う物が該当箇所に出る
        self.assertEqual([name for name, _rest in heads].count("根本的解決"), 2)
        self.assertIn('<span class="where">すべての該当箇所に共通</span>', page)

    def test_common_notes_are_written_once(self):
        """どの指摘にも同じ断りは、共通の留意事項に 1 回だけ書く（詳細も同じ）"""
        _envelope, page, detail, _reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        for note in findings_mod.COMMON_NOTES:
            self.assertEqual((page.count(note), part_of(page, "common").count(note)), (1, 1), note)
            self.assertEqual(detail.count("- " + note), 1, note)

    def test_records_are_folded_not_dropped(self):
        """本文に出さない物（ID・確度・根拠・検証の結果）は、折りたたみの「判定の根拠」に必ずある。修正の判断に要る勧告の値と、再確認の結果と、
        AI の案が無いことは、本文に出す（案が無いことは、対応が要る箇所だけ）"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        spots = dict(re.findall(r'<details class="spot [^>]*id="(f[0-9]+-[0-9]+)"(.*?)</details></div></details>', page, re.S))
        self.assertEqual(len(spots), len(MIXED))
        for place, block in spots.items():
            with self.subTest(place=place):
                body, record = block.split('<details class="fold grounds">')
                self.assertIn("<summary>%s の判定の根拠（指摘 ID・重大度・確度）</summary>" % place[1:], record)
                for word in ("確度の根拠", "BB-", "別の AI による検証", "調べ方"):
                    self.assertIn(word, record)
                    self.assertNotIn(word, body)
                self.assertEqual(body.count('<p class="small absent">AI の案が無いもの: 修正案（差分）・根本的解決・保険的対策・テスト案</p>'), 0 if place == "f2-3" else 1)
                self.assertNotIn("AI の案が無いもの", record)
                # 重大度の根拠は折りたたみに、依存の勧告の値（KEV・EPSS・CVSS）は対応の判断に要るので本文に出す
                package = "requirements.txt" in block
                self.assertEqual("<h5>重大度の根拠</h5>" in record, not package)
                self.assertEqual("掲載あり" in body, package)
                self.assertNotIn("掲載あり", record)
        rechecked = [place for place, block in spots.items() if "再確認の結果" in block.split('<details class="fold grounds">')[0]]
        self.assertEqual(rechecked, ["f2-3", "f3-1"])
        self.assertFalse(any("再確認の結果" in block.split('<details class="fold grounds">')[1] for block in spots.values()))

    def test_operator_parts_are_in_the_detail(self):
        """顧客に渡す HTML から外した物（理由コード・判定不能の理由の 3 要素・検証 7 問の結果・観点表の説明文・見えない範囲の説明）は、詳細に
        必ずある（HTML に無いことは、どの材料でも check_page が見る）"""
        verified = {"n": 7, "path": "src/f.py", "viewpoint": "VP-ASW-03", "verification": {"decision": "confirm", "note": "注記の文"}}
        _envelope, page, detail, _reader, fixture = self.render({"asset": "customer", "consent": {}, "findings": MIXED + [verified], "tmp": {"inventory": {}}})
        viewpoint = fixture.viewpoints["VP-ASW-03"]
        hidden = [
            "- 理由コード: NON_INTERACTIVE（ほか: DYNAMIC_NOT_PERFORMED）", "- 理由コード: CUSTOMER_DYNAMIC_UNSUPPORTED", "- 理由コード: OUT_OF_RELEASE_SCOPE",
            "- 次の手段: ", "- %s: Q1 通過・" % findings_mod.GATES_LABEL, "- 決定表の行: ", "- 提案ファイルによる件数: ", "- " + fixedtext.get("FT-M.customer"), "・候補 3 か所",
            "- %s: %s" % (findings_mod.DETECTION_LABEL, mask.inline(viewpoint["detection"])), "- %s: %s" % (findings_mod.VERIFY_LABEL, mask.inline(viewpoint["verify"])),
            "- VP-P3-01 %s: %s" % (fixture.viewpoints["VP-P3-01"]["title"], fixture.viewpoints["VP-P3-01"]["detection"]),
        ]
        plain = html.unescape(re.sub("<[^>]+>", "", page))
        for line in hidden:
            with self.subTest(line=line[:30]):
                self.assertIn(line, detail)
                # HTML では見出しと文の間に「: 」が無いので、見出しと文を別々に見る
                label, _sep, text = line[2:].partition(": ")
                self.assertNotIn(label + text, plain)
        for label in sorted(findings_mod.OPERATOR_LABELS) + ["理由コード", "SRC-"]:
            self.assertNotIn(label, plain)
        # 名前と、判定不能だったことと、検証の結果は、HTML にも残す
        for kept in ("VP-P3-01 %s" % fixture.viewpoints["VP-P3-01"]["title"], "判定不能（自動の実行（非対話）のため、動的確認を行わなかった）", "別の AI による検証指摘のとおりと判断（" + findings_mod.VERIFIED_NOTE, "注記の文"):
            self.assertIn(kept, plain)

    def test_second_viewpoint_has_its_own_part(self):
        """1 か所が 2 つの観点に当たるとき、観点の名前を見出しにして分け、親と違う観点の直し方を見出しつきで出す"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n"}
        findings = [dict(same, n=1, rationale="1 つめの説明"), dict(same, n=2, viewpoint="VP-IPA20-05", rationale="2 つめの説明"), {"n": 3, "path": "src/b.py"}]
        page = self.render({"asset": "self", "findings": findings})[1]
        block = page[page.index('id="f1-1"') :]
        block = block[: block.index('<details class="fold grounds">')]
        owners = re.findall(r'<p class="owner">([^<]+)</p>', block)
        self.assertEqual(owners, ["SQL インジェクション", "不必要なエラーメッセージの表示"])
        second = block[block.index(owners[1]) :]
        self.assertIn("2 つめの説明", second)
        self.assertNotIn("1 つめの説明", second)
        self.assertIn('<p class="cap"><span class="k">%s</span></p>' % findings_mod.FIX_LABEL, second)
        # 親の「対策」には、親の観点の一般的な対策だけを、同じ見出しで出す
        answer = page[page.index('<div class="answer">') :]
        self.assertEqual(answer[: answer.index('<div class="spots">')].count(findings_mod.FIX_LABEL), 1)

    def test_tentative_findings_are_told_at_the_head(self):
        """推定の該当箇所がある指摘は、折りたたみの中だけでなく、見出しの下で、確認するまで修正の依頼に使わない旨を書く。検索の対象からは外す"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        heads = dict(re.findall(r'<article class="finding [^"]*" id="(f[0-9]+)">(.*?)</header>', page, re.S))
        cautions = dict((name, re.findall(r'<p class="caution" data-skip>([^<]+)</p>', head)) for name, head in heads.items())
        tail = "は推定です。診断担当者が確認するまで、修正の依頼に使わないでください。"
        self.assertEqual(cautions, {"f1": [], "f2": ["2-2 " + tail], "f3": [], "f4": ["この指摘" + tail]})
        self.assertIn("確度: 追跡済み 2・推定 1", heads["f2"])
        # 確度の内訳は、該当箇所ごとの値を集めた物なので、参考情報（検索の対象）には入れない
        for related in re.findall(r'<div class="sources">.*?<p class="back"', page, re.S):
            self.assertNotIn("推定", related)

    def test_tentative_beside_a_finding_to_fix(self):
        """同じ該当箇所に、追跡済みの指摘と推定の指摘があるとき: 図の行は「未対応」のままで、推定の指摘もあることと、どちらが推定かを示す"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n"}
        findings = [dict(same, n=1, rationale="直す説明"), dict(same, n=2, viewpoint="VP-IPA20-05", confidence="tentative", rationale="推定の説明"), {"n": 3, "path": "src/b.py"}]
        page = self.render({"asset": "self", "findings": findings})[1]
        self.assertEqual([(label, count) for label, count, _cells in map_rows(page)], [("未対応", 2)])
        self.assertIn('<p class="caution" data-skip>1-1 には、推定の指摘も含まれます（「推定」の印が付いたもの）。</p>', page)
        owners = re.findall(r'<p class="owner">([^<]+)( <span class="guess-word">推定</span>)?</p>', page)
        self.assertTrue(owners)
        self.assertEqual(set((name, bool(mark)) for name, mark in owners), {("SQL インジェクション", False), ("不必要なエラーメッセージの表示", True)})

    def test_missing_proposals_have_their_owner(self):
        """1 か所に指摘が 2 件あり、片方だけ案が無いとき、無いことの知らせに、どちらの物かを付ける。知らせは、どの指摘でも同じ 1 行の形"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n"}
        findings = [dict(same, n=1, remediation=self.REMEDIATION), dict(same, n=2, viewpoint="VP-IPA20-05"), {"n": 3, "path": "src/b.py"}]
        page = self.render({"asset": "self", "findings": findings})[1]
        everything = ": 修正案（差分）・根本的解決・保険的対策・テスト案"
        self.assertEqual(re.findall('<p class="small absent">([^<]+)</p>', page), ["AI の案が無いもの（不必要なエラーメッセージの表示）" + everything, "AI の案が無いもの" + everything])

    def test_proposals_of_a_single_place(self):
        """該当箇所が 1 か所だけの指摘でも、対策の案は「対策」、テスト案は「修正後の確認方法」に置く（案の置き場所を、どの指摘でもそろえる）"""
        page = self.render({"asset": "self", "findings": [{"n": 1, "remediation": self.REMEDIATION}]})[1]
        answer = page[page.index('<div class="answer">') : page.index('<div class="spots">')]
        spots = page[page.index('<div class="spots">') : page.index('<div class="verify">')]
        verify = page[page.index('<div class="verify">') : page.index('<div class="sources">')]
        for text, part in (("根本の案の文", answer), ("保険の案の文", answer), ("def test_x():", verify), ("new(name)", spots)):
            with self.subTest(text=text):
                self.assertEqual((page.count(text), part.count(text)), (1, 1))
        self.assertNotIn("に共通", answer + verify)
        # 同じ場所の一部の指摘だけの案は、持ち主が分かるように、該当箇所に残す
        same = {"path": "src/a.py", "line": [3, 4]}
        page = self.render({"asset": "self", "findings": [dict(same, n=1), dict(same, n=2, viewpoint="VP-IPA20-05", remediation=self.REMEDIATION)]})[1]
        self.assertIn("根本の案の文", page[page.index('<div class="spots">') : page.index('<div class="verify">')])

    def test_order_inside_a_place(self):
        """該当箇所の中は 該当コード → 問題点 → 修正案 → 再確認の結果 → 判定の根拠 の順。指摘が 2 件の箇所で、結果がどちらも同じときも変わらない"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n", "state": "fix_pending", "regression": {"result": "indeterminate", "reasons": ["REMATCH_FAILED"]}}
        given = [dict(same, n=1, rationale="1 つめの説明", remediation=self.REMEDIATION), dict(same, n=2, viewpoint="VP-IPA20-05", rationale="2 つめの説明")]
        for findings in (given[:1], given):
            with self.subTest(findings=len(findings)):
                page = self.render({"asset": "self", "findings": findings})[1]
                block = page[page.index('id="f1-1"') : page.index('<div class="verify">')]
                places = [block.index(text) for text in ("該当コード（指摘したときのもの）", "つめの説明", "new(name)", '<p class="cap">再確認の結果</p>', "の判定の根拠（")]
                self.assertEqual(places, sorted(places))
                self.assertEqual(block.count('<p class="cap">再確認の結果</p>'), 1)
                self.assertLess(block.rindex("つめの説明"), block.index('<p class="cap">再確認の結果</p>'))

    def test_reason_of_a_partial_result(self):
        """一部だけ直った・直っていない再確認の結果に、判定の前提に当たる理由（照合できない要素など）があれば、何が起きたかを HTML にも出す"""
        what = "修正で箇所が大きく変わり、同じ指摘か照合できない"
        given = {"n": 1, "regression": {"result": "partial", "k": 1, "n": 2, "reasons": ["REMATCH_FAILED"], "range": "static_only", "confidence": "firm"}}
        page = self.render({"asset": "self", "findings": [given]})[1]
        shown = re.search('<p class="cap">再確認の結果</p><p>([^<]+)</p><p class="small">([^<]+)</p>', page)
        self.assertEqual(shown.group(1), report_html.RECHECK_WORDS["partial"])
        self.assertTrue(shown.group(2).startswith("一部解消 1/2（"), shown.group(2))
        self.assertTrue(shown.group(2).endswith("・確認した範囲: 静的のみ・判定の確度: 追跡済み）。理由: " + what), shown.group(2))
        # 判定できなかった結果には、確認した範囲と確度を書かない（確かめたように読めるため）
        given = dict(given, state="fix_pending", regression={"result": "indeterminate", "reasons": ["REMATCH_FAILED"], "range": "staging", "confidence": "firm"})
        page = self.render({"asset": "self", "findings": [given]})[1]
        self.assertRegex(page, '<p class="small">判定不能（%s）（[0-9-]+・修正を含む版か: 確認済み）</p>' % what)

    def test_words_of_the_recheck(self):
        """再確認の結果の文は、何で確認したか（コードだけか、検証環境か）と、修正した版が使われているかを確かめたかを分けて書く"""
        static, running = "コードで、修正を確認しました。動いている環境では確認していません。", "検証環境で、修正を確認しました。"
        declared = "修正した版が使われているかは、確認していません。"
        rows = (
            ("fixed", {"result": "resolved", "range": "static_only", "version_check": "declared", "confidence": "firm"}, static + declared),
            ("fixed", {"result": "resolved", "range": "static_only", "version_check": "verified", "confidence": "firm"}, static),
            ("fixed", {"result": "resolved", "range": "staging", "version_check": "declared", "confidence": "firm"}, running + declared),
            ("fixed", {"result": "resolved", "range": "staging", "version_check": "verified", "confidence": "confirmed"}, running),
            ("open", {"result": "unresolved", "range": "static_only", "confidence": "firm"}, "確認したコードに、修正が見られません。"),
            ("fix_pending", {"result": "indeterminate", "reasons": ["DYNAMIC_NOT_PERFORMED", "NON_INTERACTIVE"], "static_outlook": "likely_resolved"},
             "コードには、修正が入っている見込みです。検証環境で再現した指摘なので、検証環境での確認が済むまで「修正確認済み」にしません。"),
        )
        for state, regression, expected in rows:
            with self.subTest(expected=expected):
                page = self.render({"asset": "self", "findings": [{"n": 1, "state": state, "regression": regression}]})[1]
                self.assertEqual(re.findall(r'<p class="cap">再確認の結果</p><p>([^<]+)</p>', page), [expected])

    def test_disclaimer_does_not_name_the_user(self):
        """報告書の免責事項は顧客も読むので、「利用者」と書かない（HTML と詳細。README の文は、プラグインを使う人への文なので残す）"""
        _envelope, page, detail, _reader, _fixture = self.render(CUSTOMER)
        legal = part_of(page, "disclaimer")
        self.assertIn("本番での確認、修正の適用、結果の利用は、内容を確かめたうえで行ってください。", legal)
        self.assertIn("顧客との契約に定めがあるときは、契約が優先します。", legal)
        for text in (legal, detail[detail.index("\n### 免責事項\n") :]):
            self.assertNotIn("利用者", text)
        self.assertIn("結果の利用は利用者の責任で行ってください。", fixedtext.get("FT-LR"))

    def test_severity_is_a_guide(self):
        """重大度は目安で、最終の値を決めるのは対象の責任者であることを、どちらにも書く。決定表が見直しの途中であることは、診断担当者だけが
        使う情報なので、詳細にだけ書く"""
        _envelope, page, detail, _reader, _fixture = self.render({"asset": "self", "findings": MIXED[:1]})
        last = "最終の重大度は、対象の責任者が、業務への影響に照らして決めてください。"
        self.assertIn("重大度は目安です。" + last, part_of(page, "criteria"))
        self.assertNotIn("見直しの途中", page)
        self.assertIn("重大度は目安です（決定表の値は見直しの途中です）。" + last, detail)

    def test_other_problem_of_the_same_place(self):
        """同じ場所に別の問題もあるときは、総括と一覧の該当箇所の行にも、その名前を書く（詳細を開かないと分からない、にしない）"""
        same = {"path": "src/a.py", "line": [3, 4]}
        findings = [dict(same, n=1), dict(same, n=2, viewpoint="VP-IPA20-05"), {"n": 3, "path": "src/b.py"}]
        _envelope, page, detail, _reader, _fixture = self.render({"asset": "self", "findings": findings})
        name = "ほかに: 不必要なエラーメッセージの表示"
        for section in ("priority", "list"):
            with self.subTest(section=section):
                self.assertEqual(part_of(page, section).count('<span class="note" aria-hidden="true">%s</span>' % name), 1)
        self.assertIn("| 1-1 | src/a.py（3〜4 行）（%s）・BB-" % name, detail)
        self.assertEqual(detail.count("（ほかに: "), 1)

    def test_recheck_results_keep_their_order(self):
        """同じ場所の 2 件が、違う理由で判定不能でも、それぞれの結果 → 理由の順に出す（共通の行だけが先に出て、結果と読まれないように）"""
        same = {"path": "src/a.py", "line": [3, 4], "snippet": "run(a)\nrun(b)\n", "state": "fix_pending"}
        findings = [dict(same, n=1, regression={"result": "indeterminate", "reasons": ["NO_ENV"]}), dict(same, n=2, viewpoint="VP-IPA20-05", regression={"result": "indeterminate", "reasons": ["NOT_APPROVED"]})]
        page = self.render({"asset": "self", "findings": findings})[1]
        blocks = re.findall(r'<div class="said recheck"><p class="cap">再確認の結果</p><p>([^<]+)</p><p class="small">([^<]+)</p></div>', page)
        self.assertEqual(len(blocks), 2)
        for word, result in blocks:
            self.assertEqual(word, report_html.RECHECK_WORDS["indeterminate"])
            self.assertTrue(result.startswith("判定不能"), result)

    def test_limits_name_their_area(self):
        """確認していない範囲は分野で違う。2 つ以上の分野があれば分野の名前を付ける。依存は勧告ごとに根拠が違うので、指摘にだけ書く"""
        static = findings_mod.UNSEEN_LABELS["static"]
        page = self.render({"asset": "self", "findings": MIXED})[1]
        self.assertIn("<li>%s: %s</li>" % (findings_mod.UNSEEN_OF["static"], static), part_of(page, "common"))
        self.assertNotIn(findings_mod.DEPS_UNSEEN, part_of(page, "common"))
        blocks = re.findall(r'<article class="finding .*?</article>', page, re.S)
        self.assertEqual([findings_mod.DEPS_TRACED in block for block in blocks], ["requirements.txt" in block for block in blocks])
        self.assertIn("<li>%s</li>" % static, self.render({"asset": "self", "findings": MIXED[:1]})[1])
        self.assertNotIn(static, self.render({"asset": "self", "findings": MIXED[3:4]})[1])

    def test_notes_of_the_verifier_are_marked(self):
        """検証の注記と、撤回の理由（どちらも AI の文）にも、AI の印を付ける"""
        findings = [{"n": 1, "verification": {"decision": "confirm", "note": "注記の文"}}, {"n": 2, "state": "withdrawn", "verification": {"decision": "withdraw", "note": "撤回の文", "evidence": [["src/a.py", 3, 4]]}}]
        page = self.render({"asset": "self", "findings": findings})[1]
        for name in ("別の AI による検証の注記", "誤検知の理由"):
            self.assertIn('<span class="k">%s</span> <span class="ai">%s</span>' % (name, findings_mod.AI_TEXT), page)

    def test_folded_lists_count_the_entries(self):
        """折りたたみの題は、何の一覧かと、中の件数。用語の表は折りたたまない"""
        accepted = [{"n": number, "state": "accepted", "path": "src/a%d.py" % number, "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}} for number in range(1, 15)]
        page = self.render({"asset": "self", "findings": accepted})[1]
        self.assertIn("<summary>受容の一覧（14 件）</summary>", part_of(page, "closed"))
        self.assertIn("<summary>未実施の診断項目の一覧（59 項目）</summary>", part_of(page, "limits"))
        self.assertIn("<summary>項目別の結果の一覧（87 項目）</summary>", part_of(page, "results"))
        self.assertNotRegex(page, "<summary>一覧（")
        self.assertRegex(page, r'<h3 id="terms">用語</h3><div class="scroll"><table>')

    def test_notes_are_never_folded(self):
        """総括の留意事項は、注記がいちばん多い実行でも折りたたまない（安全の証明でないこと・AI による診断であることが隠れないように）"""
        spec = {
            "asset": "customer", "consent": {"selected": []}, "findings": [{"n": 1, "suppression": {"kind": "accepted", "reason": "期限切れ", "expires": "2026-11-01"}}],
            "tmp": {
                "preflight": {"report_notes": ["FT-K1", "FT-K2"]},
                "work": {"limit": {"which": "agents", "label": "エージェントの起動の回数", "value": 40, "at": "p0003", "incomplete": 3}, "packets": []},
            },
        }
        with mock.patch.object(report_html, "FOLD_ROWS", 3):
            page = self.render(spec)[1]
        notes = part_of(page, "notes")
        self.assertGreater(notes.count("<li>"), 9)
        self.assertNotIn("<details", notes)
        self.assertIn(fixedtext.get("FT-C1"), notes)
        self.assertIn("<details", part_of(page, "limits"))

    def test_related_information(self):
        """参考情報には、診断項目（ID と名前）・基準とパッケージの原典・並びを引き上げた理由がある"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        related = [html.unescape(re.sub("<[^>]+>", "", block)) for block in re.findall(r'<div class="sources"><h4>参考情報</h4>(.*?)</div><p class="back"', page, re.S)]
        self.assertEqual(len(related), 4)
        self.assertTrue(related[0].startswith("診断項目VP-INC-FW-01 依存の版を勧告と照合し"), related[0])
        self.assertIn("パッケージrequests 2.0.0", related[0])
        self.assertIn(findings_mod.RAISED_LABEL + "KEV 掲載（悪用の報告あり）・EPSS の値あり", related[0])
        self.assertTrue(related[1].startswith("診断項目VP-ASW-01 SQL インジェクション関連する基準CWE-89"), related[1])
        self.assertFalse(any(findings_mod.RAISED_LABEL in text for text in related[1:]))

    def test_which_places_are_open(self):
        """該当箇所が少ない指摘は全部を、多い指摘は初めの 1 か所だけを、初めから開いておく"""
        many = [{"n": number, "path": "src/m%d.py" % number, "line": [number, number]} for number in range(1, 5)]
        few = [{"n": 5, "path": "web/a.html", "viewpoint": "VP-ASW-05"}, {"n": 6, "path": "web/b.html", "viewpoint": "VP-ASW-05"}]
        reader = self.render({"asset": "self", "findings": many + few})[3]
        self.assertEqual([(attrs["id"], "open" in attrs) for attrs in reader.with_class("spot")],
                         [("f1-1", True), ("f1-2", False), ("f1-3", False), ("f1-4", False), ("f2-1", True), ("f2-2", True)])
        self.assertIn("toggle", reader.attrs("id"))
        self.assertNotIn("toggle", self.render({"asset": "self", "findings": few})[3].attrs("id"))


class Coverage(HtmlCase):
    def test_what_was_not_examined_is_listed(self):
        """未実施の診断項目は、数だけでなく、どれも名前と理由を出す（詳細は理由ごとに ID をまとめる）。項目別の結果には、全部の項目が出る"""
        coverage = [["VP-ASW-01", "finding", None], ["VP-ASW-02", "blocked", "blocked"]]
        _envelope, page, detail, _reader, fixture = self.render({"asset": "self", "args": {"areas": ["static"]}, "findings": MIXED[:1], "events": [{"name": "ledger_ingest", "coverage": coverage}]})
        limits = part_of(page, "limits")
        table = limits[limits.index("<h4>未実施の診断項目</h4>") :]
        rows = re.findall(r'<tr><th scope="row" class="plain">(VP-[^<]+)</th><td>([^<]+)</td><td>([^<]+)</td></tr>', table[: table.index("</table>")])
        self.assertEqual(len(rows), 58)
        self.assertEqual(rows[0][:2], ("VP-ASW-02", fixture.viewpoints["VP-ASW-02"]["title"]))
        self.assertEqual(sorted(set(reason for _vid, _title, reason in rows)), ["判定できなかった（エージェントの出力の不正・判定の保留）", "判定の記録なし", "診断の種類を選んでいない"])
        self.assertIn("<td>58 項目</td><td>未実施（理由は下の一覧）</td>", limits)
        section = detail[detail.index("#### 未実施の診断項目") :]
        listed = re.findall(r"VP-[A-Z0-9-]+", section[: section.index("\n#### ", 1)])
        self.assertEqual(sorted(listed), sorted(vid for vid, _title, _reason in rows))
        results = part_of(page, "results")
        self.assertEqual(len(re.findall(r'<th scope="row" class="plain">VP-', results)), 87)
        self.assertEqual(re.findall('<th scope="col">([^<]+)</th>', results), ["診断項目 ID", "診断項目", "結果"])

    def test_results_tell_what_is_left(self):
        """項目別の結果は、HTML でも、判定の終わっていない部分が残る項目（一部未判定）と、手動の確認が要る項目が分かる。範囲の表にも数を出す"""
        coverage = [["VP-ASW-01", "finding", None], ["VP-ASW-01", "blocked", "blocked"], ["VP-ASW-02", "clean", None]]
        _envelope, page, detail, _reader, _fixture = self.render({"asset": "self", "findings": MIXED[:1], "events": [{"name": "ledger_ingest", "coverage": coverage}]})
        rows = dict(re.findall(r'<th scope="row" class="plain">(VP-[^<]+)</th><td>[^<]+</td><td>([^<]+)</td>', part_of(page, "results")))
        self.assertEqual((rows["VP-ASW-01"], rows["VP-ASW-02"]), ("指摘あり（一部未判定）", "指摘なし"))
        self.assertEqual(sum(1 for result in rows.values() if result.endswith("・手動確認が必要")), 28)
        self.assertIn('<th scope="row" class="plain">一部だけ判定した診断項目</th><td>1 項目</td><td>指摘あり（残りは未判定）</td>', part_of(page, "limits"))
        self.assertIn("| VP-ASW-01 | SQL インジェクション | 指摘あり | 実施済み（一部未判定） |", detail)

    def test_kinds_and_folders_left_out(self):
        """読まなかったフォルダ・未対応の言語と形式・読み取りの注意の数を、範囲の表に出す（要約にも）"""
        fixture = trr.Fixture({"asset": "self"})
        self.addCleanup(fixture.close)
        material = report_render.collect(fixture.env.deps, trr.RUN)
        inventory = fixture._inventory({"attention": [{"path": "src/x.py", "kind": "bidi"}], "out_of_release_scope": {"seed_language": {"php": 4}, "lockfile_format": 2}})
        inventory["counts"]["skipped_dirs"] = 3
        material["tmp"]["inventory"] = inventory
        report = report_render.Report(material)
        rows = dict((name, count) for name, count, _how in report.outside_rows())
        self.assertEqual([rows.get(name) for name in ("生成物・依存などのフォルダ", "この診断で扱わない言語のファイル", "この診断で扱わない形式の依存の記録", "読み取りの注意があるファイル")], ["3 か所", "4 件", "2 ファイル", "1 件"])
        self.assertIn("| 生成物・依存などのフォルダ | 3 か所 | 対象外（読んでいません） |", "\n".join(report.outside_table()))


class Customer(HtmlCase):
    def test_customer_version(self):
        """顧客名と承諾の文書を載せ、提出前の確認（FT-L）と契約の未確認の警告（FT-W）は載せない（画面と詳細に出す）。種別に、命令の名前を書かない"""
        envelope, _page, detail, reader, _fixture = self.render(CUSTOMER)
        text = "".join(reader.text)
        self.assertIn("顧客" + trr.CUSTOMER_NAME, text)
        self.assertIn("承諾の文書契約書 第 12 号", text)
        self.assertIn("種別診断作成日時", text)
        # 記録した日だけを載せ、期間を承諾書で確かめる旨（受託側の作業）は詳細にだけ出す
        self.assertRegex(text, "承諾を記録した日2026-11-23(?!。)")
        self.assertNotIn(consent_mod.PERIOD_NOTE, text)
        self.assertIn(consent_mod.PERIOD_NOTE, detail)
        warning = trr.expand("FTW:個人データの扱い・契約終了時の返却と削除")
        self.assertIn(warning, detail)
        self.assertIn(warning, envelope["display"])
        for absent in (fixedtext.get("FT-L"), warning, "提出前の確認", "確認者の役割: （記入）"):
            self.assertNotIn(absent, text)
        # 顧客の環境への動的確認の断りは、留意事項と、診断していない範囲の小見出しの下に 1 回ずつ（同じ節に、同じ中身の文を重ねない）
        self.assertEqual(text.count(report_render.CUSTOMER_DYNAMIC_LINE), 1)
        self.assertEqual(text.count("顧客の環境への動的確認動いている環境に要求を送る確認です。この診断では行いません。"), 1)
        self.assertEqual((text.count(fixedtext.get("FT-M.customer")), detail.count(fixedtext.get("FT-M.customer"))), (0, 1))


class SelfContained(HtmlCase):
    def test_no_external_loads(self):
        """ページの形の確かめ（report_support.page_problems）が通り、埋め込んだスタイルとスクリプトも、外を読まず・送らず・保存しない"""
        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        self.assertEqual(rsupport.page_problems(page), [])
        self.assertEqual(re.findall(r"@import|url\(|expression\(|@font-face", reader.raw["style"][0]), [])
        self.assertEqual(
            re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|\bFunction\(|fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|indexedDB|https?:|import\(", reader.raw["script"][0]),
            [],
        )

    def test_the_check_finds_broken_pages(self):
        """ページの形の確かめが、壊した物を見つける（確かめの空振りを防ぐ）"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        breaks = (
            ("閉じタグ", "</article>", ""),
            ("id の重なり", '<section class="section" id="overview">', '<section class="section" id="index">'),
            ("リンクの先", '<a href="#criteria">', '<a href="#nowhere">'),
            ("読み込み", '<main class="page">', '<main class="page"><img alt="" src="https://example.com/x.png">'),
            ("属性のスクリプト", '<main class="page">', '<main class="page" onclick="x()">'),
            ("属性のスタイル", '<main class="page">', '<main class="page" style="color:red">'),
            ("外へのリンク", 'rel="noopener noreferrer"', 'rel="noopener"'),
            ("https でないリンク", 'href="https://', 'href="http://'),
            ("スクリプトの差し替え", '"use strict";', '"use strict"; '),
            ("スタイルの差し替え", "<style>", "<style> "),
            ("参照の先", 'aria-controls="toc"', 'aria-controls="menu"'),
        )
        for name, old, new in breaks:
            with self.subTest(case=name):
                self.assertIn(old, page)
                self.assertNotEqual(rsupport.page_problems(page.replace(old, new, 1)), [])

    def test_external_links(self):
        """勧告・CVE・KEV・EPSS・CVSS の計算機・パッケージ・弱点・基準の原典へ移れる（URL は決まった形。リンクの印は page_problems が見る）"""
        _envelope, _page, _detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        urls = [attrs["href"] for tag, attrs in reader.tags if tag == "a" and not attrs["href"].startswith("#")]
        for url in (
            "https://github.com/advisories/GHSA-9wx4-h78v-vm56",
            "https://nvd.nist.gov/vuln/detail/CVE-2024-35195",
            "https://www.cisa.gov/known-exploited-vulnerabilities-catalog?search_api_fulltext=CVE-2024-35195",
            "https://www.first.org/epss/",
            "https://www.first.org/cvss/calculator/3.1#CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "https://pypi.org/project/requests/2.0.0/",
            "https://cwe.mitre.org/data/definitions/89.html",
            "https://www.ipa.go.jp/security/vuln/websecurity/about.html",
        ):
            with self.subTest(url=url):
                self.assertIn(url, urls)
        self.assertEqual([url for url in urls if re.match(r"https://(?:api|services)\.", url)], [])
        # 同じ指摘の中で、同じ文のリンクが別の行き先を指さない
        page = self.render({"asset": "self", "findings": [{"n": 1, "viewpoint": "VP-INC-CF-06"}]})[1]
        sources = page[page.index('<div class="sources">') : page.index("</article>")]
        links = re.findall(r'<a class="ext" href="([^"]+)"[^>]*>([^<]+)</a>', sources)
        self.assertGreater(len(links), 5)
        self.assertEqual(len(set(shown for _url, shown in links)), len(set(links)))

    def test_broken_assets_stop(self):
        """同梱の CSS・JS が読めないか、閉じタグの綴りを含むときは、HTML を途中まで書かずに止まる"""
        for name, side_effect, value in (("読めない", safe_io.SafeIOError("missing", "ありません"), None), ("閉じタグ", None, "a { content: '</style>' }")):
            with self.subTest(case=name), mock.patch.object(safe_io, "read_text", side_effect=side_effect, return_value=value):
                with self.assertRaises(BBError) as caught:
                    report_html._asset(report_html.CSS_FILE)
                self.assertEqual(caught.exception.exit_code, 1)


class Hostile(HtmlCase):
    MARKUP = "</script></style><script>alert(1)</script><img src=x onerror=alert(2)>\"'><a href=\"javascript:alert(3)\">x</a>&lt;b&gt;"

    def test_markup_stays_text(self):
        def spec(path, text):
            remediation = {"diff": "-%s\n+%s\n" % (text, text), "root_fix": text, "mitigation": text, "regression_test": text}
            item = {"n": 1, "path": path, "line": [3, 4], "title": text, "snippet": text + "\n", "rationale": text + "\n" + text, "remediation": remediation}
            return {"asset": "customer", "consent": {}, "findings": [item]}

        base = self.render(spec("src/a.py", "ふつうの文"))[3]
        _envelope, page, _detail, reader, _fixture = self.render(spec("src/<img src=x onerror=alert(4)>'\".py", self.MARKUP))
        self.assertEqual(set(tag for tag, _attrs in reader.tags) - set(tag for tag, _attrs in base.tags), set())
        self.assertEqual([href for href in reader.attrs("href") if not href.startswith(("#", "https://"))], [])
        self.assertEqual(page.count("<script>"), 1)
        self.assertNotIn("<img", page)
        text = "".join(reader.text)
        self.assertIn(self.MARKUP, text)
        self.assertIn("src/<img src=x onerror=alert(4)>'\".py", text)

    def test_other_texts_stay_text(self):
        """指摘の欄のほか（受容の理由・検証の注記・承諾の参照・在庫のパス・抑止のファイル・観点の記録）の文も、タグにも属性にもならない"""

        def spec(value, path):
            return {
                "asset": "customer",
                "consent": {"document_ref": value},
                "findings": [
                    {"n": 1, "state": "accepted", "suppression": {"kind": "accepted", "reason": value, "expires": "2027-03-31"}},
                    {"n": 2, "state": "withdrawn", "verification": {"decision": "withdraw", "note": value, "evidence": [[path, 3, 4]]}},
                    {"n": 3, "verification": {"decision": "confirm", "note": value}},
                ],
                "events": [{"name": "ledger_ingest", "coverage": [["VP-ASW-01", "finding", None]]}],
                "tmp": {"inventory": {"complete": True, "attention": [{"path": path, "kind": "bidi", "detail": None, "count": 2, "lines": [3]}],
                                      "suppressions": {"files": [{"path": path, "tool": value}], "inline": [{"path": path, "tool": value, "count": 1, "lines": [2]}]},
                                      "languages": [value]}},
            }

        base = self.render(spec("ふつうの文", "src/a.py"))[3]
        path = "src/<img src=x onerror=alert(5)>'\".py"
        _envelope, page, _detail, reader, _fixture = self.render(spec(self.MARKUP, path))
        self.assertEqual(sorted(tag for tag, _attrs in reader.tags), sorted(tag for tag, _attrs in base.tags))
        self.assertNotIn("<img", page)
        text = "".join(reader.text)
        self.assertGreaterEqual(text.count(self.MARKUP), 6)
        self.assertGreaterEqual(text.count(path), 4)

    def test_a_path_does_not_become_a_mark(self):
        """読み取りの注意のファイルの名前に、AI の文の印と同じ綴りがあっても、印の札に化けない（名前のまま出る）"""
        for mark in (findings_mod.AI_TEXT, findings_mod.AI_PLAN):
            path = "src/x（%s）.py" % mark
            with self.subTest(path=path):
                page = self.render({"asset": "self", "tmp": {"inventory": {"attention": [{"path": path, "kind": "bidi", "detail": None, "count": 2, "lines": [3]}]}}})[1]
                self.assertNotIn('<span class="ai">', page)
                self.assertIn('<th scope="row" class="plain">%s</th>' % path, page)
        page = report_html.Page(None)
        self.assertEqual(page._label("src/x（%s）.py" % findings_mod.AI_TEXT), '<span class="k">src/x（%s）.py</span>' % findings_mod.AI_TEXT)
        self.assertIn('<span class="ai">', page._label(findings_mod.RATIONALE_LABEL))

    def test_secrets_and_hidden_characters(self):
        """秘密・個人情報・その変形が、文字参照を解いた後にも出ない。隠し文字は印に置き換える"""
        values = rsupport.canaries()
        body = "token = %s\n連絡先 %s\n%s\n%s\u202e" % (values["github"], values["email"], values["password_kv"], rsupport.ENCODERS["base64"](values["bearer24"]))
        _envelope, page, _detail, _reader, _fixture = self.render(
            {"asset": "self", "findings": [{"n": 1, "path": "src/a.py", "snippet": body, "rationale": body, "remediation": {"root_fix": body, "mitigation": body}}]}
        )
        plain = html.unescape(page)
        for name in ("github", "email", "password_value", "bearer24_value"):
            self.assertNotIn(values[name], plain, name)
        self.assertNotIn(rsupport.ENCODERS["base64"](values["bearer24"]), plain)
        self.assertNotIn("\u202e", plain)

    def test_local_paths_are_not_shown(self):
        envelope, page, _detail, _reader, fixture = self.render({"asset": "self", "findings": MIXED})
        plain = html.unescape(page).replace("\\", "/").lower()
        for path in (fixture.env.target, fixture.env.data_root, envelope["data"]["report_dir"], os.path.expanduser("~")):
            self.assertNotIn(safe_io.to_slash(path).lower(), plain)

    def test_two_texts_do_not_make_a_secret(self):
        """離れた 2 つの文をつなぐと秘密の形（タグで囲んだ値）になる書き方をしても、HTML は作られ、間の文は消えない"""
        opened, closed = "<db_password>a", "b</db_password>"
        spec = {
            "asset": "self",
            "findings": [
                {"n": 1, "path": "src/a.py", "snippet": opened, "rationale": opened, "remediation": {"root_fix": opened}},
                {"n": 2, "path": "src/b.py", "viewpoint": "VP-ASW-05", "level": "medium", "snippet": "keep_this = 1", "rationale": "間の文"},
                {"n": 3, "path": "src/c.py", "viewpoint": "VP-ASW-02", "level": "low", "snippet": closed, "rationale": closed, "remediation": {"root_fix": closed}},
            ],
        }
        envelope, _page, detail, reader, _fixture = self.render(spec)
        self.assertEqual(envelope["data"]["residual_masked"], 0)
        for text in ("".join(reader.text + reader.code), detail):
            for kept in ("keep_this = 1", "間の文"):
                self.assertIn(kept, text)
        self.assertIn(opened, detail)
        self.assertFalse(any("伏せ直しました" in line for line in envelope["display"]))
        # 1 つの文の中でそろえば、伏せる
        _envelope, page, detail, _reader, _fixture = self.render({"asset": "self", "findings": [{"n": 1, "snippet": "<db_password>\nhidden-value\n</db_password>", "rationale": "<db_password>\nhidden-value\n</db_password>"}]})
        self.assertNotIn("hidden-value", page + detail)

    def test_residual_in_the_detail_is_shown(self):
        """書く前の検査で要約か詳細を伏せ直したら、画面に出す（黙って欠けさせない）"""
        fixture = trr.Fixture({"asset": "self", "findings": [{"n": 1}]})
        self.addCleanup(fixture.close)
        real = report_render.compose

        def leaky(material):
            summary, detail, report = real(material)
            return summary, detail + "- 連絡先 %s\n" % rsupport.canaries()["email"], report

        with mock.patch.object(report_render, "compose", side_effect=leaky):
            code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", trr.RUN], fixture.env.deps)
        self.assertEqual(code, 0)
        self.assertTrue(any(line.startswith("注意: 書く前の検査で、要約か詳細の 1 か所を伏せ直しました") for line in envelope["display"]), envelope["display"])
        with open(envelope["data"]["detail_path"], encoding="utf-8") as handle:
            self.assertNotIn(rsupport.canaries()["email"], handle.read())

    def test_residual_stops_the_html_only(self):
        """最後の走査で伏せ残しの疑いが見つかれば HTML を書かず、要約と詳細を書いて理由を画面に出す"""
        fixture = trr.Fixture({"asset": "self", "findings": [{"n": 1}]})
        self.addCleanup(fixture.close)
        with mock.patch.object(report_html, "build", return_value=("<!DOCTYPE html>", ["ふつうの文", rsupport.canaries()["email"]])):
            code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", trr.RUN], fixture.env.deps)
        self.assertEqual(code, 0)
        self.assertIsNone(envelope["data"]["html_path"])
        self.assertIn(report_render.HTML_SKIPPED, envelope["display"])
        self.assertEqual(sorted(os.listdir(envelope["data"]["report_dir"])), ["detail.md", "summary.md"])
        self.assertEqual(envelope["data"]["residual_masked"], 1)


if __name__ == "__main__":
    unittest.main()
