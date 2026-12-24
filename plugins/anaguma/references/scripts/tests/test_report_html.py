# HTML の報告書（report/report_html.py・assets/css/report.css・assets/js/report.js）の試験。通信をしない
# - 目次からどの節・指摘・該当箇所にも移れる（ページの中のリンクの先がすべて在り、id が重ならない）
# - 1 ファイルで完結する（外部の読み込み・属性の中のスクリプトとスタイルが無く、CSP のハッシュが埋め込んだ物と一致する）
# - 対象・エージェント・利用者の文が、タグ・属性・リンクにならない。秘密と個人情報・ローカルの絶対パスが出ない
# - 中身は詳細（detail.md）と同じ部品から作るので、指摘・該当箇所・ID が過不足なく載る。題名と所在を省略しない
# - 顧客に渡す版なので、提出前の確認（FT-L）と契約の未確認の警告（FT-W）を入れない
# - 動き（report.js）が使う id・class・属性・値が、ページと一致する。絞り込んだまま印刷しても、隠した物が紙に出る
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
from report import findings as findings_mod  # noqa: E402
from report import report_html, report_render  # noqa: E402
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
        sections = [attrs["id"] for tag, attrs in reader.tags if tag == "section"]
        self.assertEqual(sections, [section_id for section_id, _title, _short in report_html.SECTIONS])
        toc = page[page.index('<nav class="toc"') : page.index("</nav>")]
        findings = [attrs["id"] for tag, attrs in reader.tags if tag == "article"]
        spots = [attrs["id"] for tag, attrs in reader.tags if attrs.get("class") == "spot"]
        for place in sections + findings + spots:
            self.assertIn('href="#%s"' % place, toc)
        facts = envelope["data"]["facts"]
        self.assertEqual((len(findings), len(spots)), (facts["groups"], facts["spots"]))
        # 台帳の ID の行にも移れる
        for item in MIXED:
            self.assertIn(fixture.finding_id(item["n"]), ids)
        # 絞り込みの対象（data-f・data-s）は、在る指摘と該当箇所だけを指す
        self.assertEqual(sorted(set(reader.attrs("data-f"))), sorted(findings))
        self.assertEqual(sorted(set(reader.attrs("data-s"))), sorted(spots))
        rows = [attrs for _tag, attrs in reader.tags if attrs.get("class") == "spot"]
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
            self.assertIn("指摘 %s%s" % (number, re.sub(r"\\(.)", r"\1", title)), text)

    def test_no_findings(self):
        _envelope, _page, _detail, reader, _fixture = self.render({"asset": "self"})
        text = "".join(reader.text)
        self.assertIn("指摘は 0 件です。安全の証明ではありません。", text)
        self.assertNotIn("filter", reader.attrs("id"))
        self.assertIsNone(trr.VERDICT.search(text))

    def test_only_accepted_findings(self):
        """受容した指摘だけの報告書: 「0 件」と書くどの所にも、対応を見送った数を添え、受容の節に移れる"""
        accepted = {"n": 1, "state": "accepted", "suppression": {"kind": "accepted", "reason": "理由", "expires": "2027-03-31"}}
        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": [accepted]})
        text = "".join(reader.text)
        accepted_too = "指摘は 0 件です。ほかに、理由と期限を決めて対応を見送ったもの（受容）が 1 件あります。直したものではありません。"
        # 結論・一覧・詳細の 3 か所。ほかの「0 件」は、提言の元になる指摘の数だけ
        self.assertEqual((text.count(accepted_too), text.count("指摘は 0 件です。")), (3, 4))
        self.assertIn("確度が「追跡済み」以上の、直していない指摘は 0 件です。", text)
        self.assertIn('<a href="#decisions">受容と撤回</a>', page)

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
        reader = self.render({"asset": "self", "findings": MIXED})[3]
        wanted = set(re.findall(r'byId\("([^"]+)"\)', self.script))
        self.assertEqual(wanted, {"filter", "q", "hits", "filtered", "filtered-text", "toggle", "toc", "toc-open", "toc-close"})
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
        """「まず直すこと」の該当箇所は、一覧の絞り込みで隠さない（目印 data-s を付けない）。一覧の側の升目には付く"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        first = page[page.index('<section class="section" id="first"') :]
        first = first[: first.index("</section>")]
        self.assertIn('class="places"', first)
        self.assertNotIn("data-s=", first)
        listing = page[page.index('<section class="section" id="index"') :]
        self.assertIn("data-s=", listing[: listing.index("</section>")])

    def test_places_tell_how_far_the_fix_was_checked(self):
        """直した箇所の札・読み上げ・升目の説明は、「修正確認済み」だけでなく、確かめた範囲を添える"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        status = "修正確認済み（静的のみ）（版は未検証）"
        self.assertIn('<span class="note" aria-hidden="true">%s</span>' % status, page)
        self.assertRegex(page, '<a class="box"[^>]* title="[^"]*・状態 %s）"' % re.escape(status))
        self.assertNotRegex(page, "状態 修正確認済み[^（]")

    def test_filter_values(self):
        """絞り込みの選択肢は、該当箇所の属性の値とちょうど同じ（足りない値があると、その箇所はいつも隠れる）。初めはすべて選んでいる"""
        wide = MIXED + [{"n": 7, "path": "src/f.py", "level": "unrated", "viewpoint": "VP-ASW-03"}, {"n": 8, "path": "src/g.py", "level": "unclassified", "viewpoint": "VP-ASW-04"}]
        self.assertEqual(re.findall(r'chosen\("([a-z]+)"\)', self.script), ["level", "state", "trust"])
        self.assertEqual(sorted(set(re.findall(r"data\.([a-z]+)", self.script))), ["level", "state", "trust"])
        for findings in (MIXED, wide, MIXED[:1]):
            reader = self.render({"asset": "self", "findings": findings})[3]
            for axis in ("level", "state", "trust"):
                with self.subTest(findings=len(findings), axis=axis):
                    boxes = [attrs for tag, attrs in reader.tags if tag == "input" and attrs.get("name") == axis]
                    self.assertTrue(all("checked" in attrs for attrs in boxes))
                    self.assertEqual(sorted(attrs["value"] for attrs in boxes), sorted(set(reader.attrs("data-" + axis))))

    def test_search_text_is_split_by_place(self):
        """ID とパスで探すと、その該当箇所だけが残る: 親の側で箇所ごとの値を集めた所（内訳の行・升目・再確認の命令・戻るリンク）には、
        検索から外す印 data-skip が付いている"""
        page = self.render({"asset": "self", "findings": MIXED})[1]
        block = page[page.index('<article class="finding" id="f') :]
        parent = block[: block.index('<div class="spots">')]
        bare = re.sub(r"<(li|p|dt|dd)\b[^>]*\bdata-skip\b[^>]*>.*?</\1>", "", parent, flags=re.S)
        self.assertIn("BB-", parent)
        self.assertNotIn("BB-", bare)
        self.assertNotRegex(bare, r"(?:src|web)/|requirements\.txt")
        self.assertIn("要点", bare)

    def test_print_shows_what_the_filter_hid(self):
        """絞り込んだまま印刷しても、隠した指摘・該当箇所・一覧の行・升目が紙に出る。目次の引き出しと絞り込みの欄は出さない"""
        rules = self.style[self.style.index("@media print") :]
        for selector in (".finding[hidden]", ".spot[hidden]", ".index tbody[hidden]", ".index tr[hidden]", ".places li[hidden]", "a.box[hidden]"):
            with self.subTest(selector=selector):
                self.assertRegex(rules, re.escape(selector) + r"[^{}]*\{ display: (?!none)[a-z-]+ !important")
        self.assertRegex(rules, r"\.toc, \.toc-open, \.filter, \.filtered,[^{}]*\{ display: none !important")
        self.assertIn(".print-toc { display: block;", rules)
        self.assertIn(".print-toc { display: none; }", self.style[: self.style.index("@media print")])


class Customer(HtmlCase):
    def test_customer_version(self):
        """顧客名と承諾の参照を載せ、提出前の確認（FT-L）と契約の未確認の警告（FT-W）は載せない（画面と詳細に出す）"""
        envelope, _page, detail, reader, _fixture = self.render(CUSTOMER)
        text = "".join(reader.text)
        self.assertIn("顧客" + trr.CUSTOMER_NAME, text)
        self.assertIn("承諾の参照契約書 第 12 号", text)
        # 記録した日だけを載せ、期間を承諾書で確かめる旨（受託側の作業）は詳細にだけ出す
        self.assertRegex(text, "承諾の記録2026-11-23 に記録(?!。)")
        self.assertNotIn(consent_mod.PERIOD_NOTE, text)
        self.assertIn(consent_mod.PERIOD_NOTE, detail)
        warning = trr.expand("FTW:個人データの扱い・契約終了時の返却と削除")
        self.assertIn(warning, detail)
        self.assertIn(warning, envelope["display"])
        for absent in (fixedtext.get("FT-L"), warning, "提出前の確認", "確認者の役割: （記入）"):
            self.assertNotIn(absent, text)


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
            ("id の重なり", '<section class="section" id="first">', '<section class="section" id="index">'),
            ("リンクの先", '<a href="#terms">', '<a href="#nowhere">'),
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
        """助言・CVE・KEV・EPSS・CVSS の計算機・パッケージ・弱点・基準の原典へ移れる（URL は決まった形。リンクの印は page_problems が見る）"""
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
