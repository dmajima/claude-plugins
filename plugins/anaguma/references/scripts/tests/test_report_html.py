# HTML の報告書（report/report_html.py・assets/css/report.css・assets/js/report.js）の試験。通信をしない
# - 目次からどの節・指摘・該当箇所にも移れる（ページの中のリンクの先がすべて在り、id が重ならない）
# - 1 ファイルで完結する（外部の読み込み・属性の中のスクリプトとスタイルが無く、CSP のハッシュが埋め込んだ物と一致する）
# - 対象・エージェント・利用者の文が、タグ・属性・リンクにならない。秘密と個人情報・ローカルの絶対パスが出ない
# - 中身は詳細（detail.md）と同じ部品から作るので、指摘・該当箇所・ID が過不足なく載る。題名と所在を省略しない
# - 顧客に渡す版なので、提出前の確認（FT-L）と契約の未確認の警告（FT-W）を入れない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import hashlib
import html
import html.parser
import os
import re
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import report_support as rsupport  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import BBError, fixedtext, jsonio, output, safe_io  # noqa: E402
from report import findings as findings_mod  # noqa: E402
from report import links, report_html, report_render  # noqa: E402

VOID = frozenset(("meta", "input", "br", "hr", "img", "link", "base"))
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


class Reader(html.parser.HTMLParser):
    """タグの対応・id・リンク・文を集める"""

    def __init__(self):
        super(Reader, self).__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
        self.tags = []  # [(名前, 属性の辞書)]
        self.raw = {"style": [], "script": []}
        self.text = []

    def handle_starttag(self, tag, attrs):
        if len(attrs) != len(dict(attrs)):
            self.errors.append("属性の重なり: %s" % tag)
        self.tags.append((tag, dict(attrs)))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.errors.append("閉じタグの食い違い: %s（%s 行）" % (tag, self.getpos()[0]))

    def handle_data(self, data):
        if self.stack and self.stack[-1] in self.raw:
            self.raw[self.stack[-1]].append(data)
        else:
            self.text.append(data)

    def attrs(self, name):
        return [attrs[name] for _tag, attrs in self.tags if name in attrs]


def read(page):
    reader = Reader()
    reader.feed(page)
    reader.close()
    return reader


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
        reader = read(page)
        self.assertEqual((reader.errors, reader.stack), ([], []))
        return envelope, page, detail, reader, fixture


class Structure(HtmlCase):
    def test_table_of_contents_reaches_everything(self):
        envelope, page, _detail, reader, fixture = self.render({"asset": "self", "findings": MIXED})
        ids = reader.attrs("id")
        self.assertEqual(len(ids), len(set(ids)))
        targets = [href[1:] for href in reader.attrs("href") if href.startswith("#")]
        self.assertEqual(sorted(set(targets) - set(ids)), [])
        sections = [attrs["id"] for tag, attrs in reader.tags if tag == "section"]
        self.assertEqual(sections, [section_id for section_id, _title in report_html.SECTIONS])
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

    def test_verdict_words_and_fixed_text(self):
        _envelope, _page, _detail, reader, _fixture = self.render(CUSTOMER)
        text = "".join(reader.text)
        for ft in ("FT-F1", "FT-C1", "FT-C2", "FT-C3", "FT-R1", "FT-R2", "FT-D1", "FT-D2", "FT-D3", "FT-D4"):
            self.assertIn(fixedtext.get(ft), text)
        self.assertIsNone(trr.VERDICT.search(text))


class Customer(HtmlCase):
    def test_customer_version(self):
        """顧客名と承諾の参照を載せ、提出前の確認（FT-L）と契約の未確認の警告（FT-W）は載せない（画面と詳細に出す）"""
        envelope, _page, detail, reader, _fixture = self.render(CUSTOMER)
        text = "".join(reader.text)
        self.assertIn("顧客" + trr.CUSTOMER_NAME, text)
        self.assertIn("承諾の参照契約書 第 12 号", text)
        warning = trr.expand("FTW:個人データの扱い・契約終了時の返却と削除")
        self.assertIn(warning, detail)
        self.assertIn(warning, envelope["display"])
        for absent in (fixedtext.get("FT-L"), warning, "提出前の確認", "確認者の役割: （記入）"):
            self.assertNotIn(absent, text)


class SelfContained(HtmlCase):
    def test_no_external_loads_and_policy(self):
        _envelope, page, _detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        names = set(tag for tag, _attrs in reader.tags)
        self.assertEqual(names & set(("img", "link", "iframe", "object", "embed", "base", "svg", "video", "audio")), set())
        for _tag, attrs in reader.tags:
            self.assertEqual([name for name in attrs if name in ("style", "src", "srcset", "action", "formaction", "ping") or name.startswith("on")], [])
        self.assertEqual([len(reader.raw[name]) for name in ("style", "script")], [1, 1])
        policy = [attrs["content"] for tag, attrs in reader.tags if attrs.get("http-equiv") == "Content-Security-Policy"]
        digests = dict((name, "'sha256-%s'" % base64.b64encode(hashlib.sha256(reader.raw[name][0].encode("utf-8")).digest()).decode("ascii")) for name in reader.raw)
        self.assertEqual(policy, ["default-src 'none'; style-src %s; script-src %s; base-uri 'none'; form-action 'none'" % (digests["style"], digests["script"])])
        self.assertLess(page.index("Content-Security-Policy"), page.index("<style>"))
        self.assertEqual(re.findall(r"@import|url\(|expression\(", reader.raw["style"][0]), [])
        self.assertEqual(re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|\bFunction\(|fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|https?:", reader.raw["script"][0]), [])

    def test_external_links(self):
        """外部へのリンクは https だけで、開いた先から元のページを操れない印を付ける。助言・KEV・CVSS・パッケージ・基準へ移れる"""
        _envelope, _page, _detail, reader, _fixture = self.render({"asset": "self", "findings": MIXED})
        outside = [attrs for tag, attrs in reader.tags if tag == "a" and not attrs["href"].startswith("#")]
        for attrs in outside:
            self.assertTrue(attrs["href"].startswith("https://"), attrs["href"])
            self.assertEqual((attrs["target"], attrs["rel"]), ("_blank", "noopener noreferrer"))
        urls = [attrs["href"] for attrs in outside]
        source = {"advisory_id": PACKAGE["advisory"], "aliases": PACKAGE["aliases"]}
        expected = [url for _shown, url in links.advisory_links(source).items] + [links.kev_url(source), links.EPSS_PAGE, links.package_url(PACKAGE)]
        self.assertEqual([url for url in expected if url not in urls], [])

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

    def test_residual_stops_the_html_only(self):
        """最後の走査で伏せ残しの疑いが見つかれば HTML を書かず、要約と詳細を書いて理由を画面に出す"""
        fixture = trr.Fixture({"asset": "self", "findings": [{"n": 1}]})
        self.addCleanup(fixture.close)
        with mock.patch.object(report_html, "build", return_value=("<!DOCTYPE html>", rsupport.canaries()["email"])):
            code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", trr.RUN], fixture.env.deps)
        self.assertEqual(code, 0)
        self.assertIsNone(envelope["data"]["html_path"])
        self.assertIn(report_render.HTML_SKIPPED, envelope["display"])
        self.assertEqual(sorted(os.listdir(envelope["data"]["report_dir"])), ["detail.md", "summary.md"])
        self.assertEqual(envelope["data"]["residual_masked"], 1)


if __name__ == "__main__":
    unittest.main()
