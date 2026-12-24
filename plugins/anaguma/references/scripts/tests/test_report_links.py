# 報告書の外部の資料へのリンク（report/links.py）の試験。通信をしない
# - URL は決まった形か知識資産の値だけ。台帳の値は、形の合うものだけを当てはめ、合わなければリンクを付けない
# - 知識資産の出典の API の URL は、人が読むページの URL に置き換える
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS, os.path.dirname(_TESTS)]

from core import knowledge  # noqa: E402
from report import links, parts  # noqa: E402

VECTOR_31 = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
VECTOR_40 = "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"


class AdvisoryUrls(unittest.TestCase):
    ROWS = (
        ("GHSA-9wx4-h78v-vm56", "https://github.com/advisories/GHSA-9wx4-h78v-vm56"),
        ("CVE-2024-35195", "https://nvd.nist.gov/vuln/detail/CVE-2024-35195"),
        ("PYSEC-2023-74", "https://osv.dev/vulnerability/PYSEC-2023-74"),
        ("MAL-2024-1", "https://osv.dev/vulnerability/MAL-2024-1"),
        ("GO-2024-2611", "https://osv.dev/vulnerability/GO-2024-2611"),
        ("GHSA-9wx4", None),
        ("CVE-2024-1", None),
        ("CMP-NPM-01", None),
        ("javascript:alert(1)", None),
        ("GHSA-9wx4-h78v-vm56/../x", None),
        ("CVE-2024-35195\n", None),
        (None, None),
    )

    def test_rows(self):
        for value, expected in self.ROWS:
            with self.subTest(value=value):
                self.assertEqual(links.advisory_url(value), expected)

    def test_links_of_a_source(self):
        found = links.advisory_links({"advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": ["CVE-2024-35195", "GHSA-9wx4-h78v-vm56", "X"]})
        self.assertEqual([shown for shown, _url in found.items], ["GHSA-9wx4-h78v-vm56", "CVE-2024-35195", "X"])
        self.assertEqual(found.items[2][1], None)
        self.assertEqual(links.advisory_links({}).items, (("記録なし", None),))
        # 本プラグインの侵害版の一覧の項目は、勧告の後ろに、一覧の番号と分かる形で置く。項目がもとにした勧告（reported）は、開ける物を先に並べる
        ghsa, entry = ("GHSA-9wx4-h78v-vm56", "https://github.com/advisories/GHSA-9wx4-h78v-vm56"), (links.COMPROMISED_ENTRY % "CMP-20", None)
        self.assertEqual(links.advisory_links({"advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": ["CMP-20", "X"]}).items, (ghsa, ("X", None), entry))
        self.assertEqual(links.advisory_links({"advisory_id": "CMP-20", "aliases": []}, ["GHSA-9wx4-h78v-vm56"]).items, (ghsa, entry))
        self.assertEqual(links.advisory_links({"advisory_id": "CMP-20"}).items, (entry,))
        self.assertEqual(links.kev_url({"advisory_id": "GHSA-9wx4-h78v-vm56", "aliases": ["CVE-2024-35195"]}), links.KEV_PAGE + "?search_api_fulltext=CVE-2024-35195")
        self.assertEqual(links.kev_url({"advisory_id": "GHSA-9wx4-h78v-vm56"}), links.KEV_PAGE)


class CvssAndPackages(unittest.TestCase):
    def test_cvss(self):
        for vector, version in ((VECTOR_31, "3.1"), (VECTOR_40, "4.0")):
            found = links.cvss_links({"vector": vector}, "値")
            self.assertEqual(found.items, (("値", None), (parts.AID_CVSS, "https://www.first.org/cvss/calculator/%s#%s" % (version, vector))))
        for vector in (None, "", "AV:N/AC:L/Au:N/C:P/I:P/A:P", VECTOR_31 + '"><script>', VECTOR_31 + "/X:" + "Y" * 50, "CVSS:9.9/AV:N/AC:L/PR:N/UI:N"):
            with self.subTest(vector=vector):
                self.assertEqual(links.cvss_links({"vector": vector}, "値").items, (("値", None),))

    def test_packages(self):
        rows = (
            (("PyPI", "requests", "2.31.0"), "https://pypi.org/project/requests/2.31.0/"),
            (("npm", "lodash", "4.17.20"), "https://www.npmjs.com/package/lodash/v/4.17.20"),
            (("npm", "@babel/core", "7.24.0"), "https://www.npmjs.com/package/@babel/core/v/7.24.0"),
            (("NuGet", "Newtonsoft.Json", "13.0.1"), "https://www.nuget.org/packages/Newtonsoft.Json/13.0.1"),
            (("PyPI", "requests", "2.31.0+local"), "https://pypi.org/project/requests/2.31.0%2Blocal/"),
            (("npm", "../evil", "1.0.0"), None),
            (("npm", "a?b", "1.0.0"), None),
            (("npm", "a", "1.0.0/../../x"), None),
            (("Maven", "org.example:a", "1.0"), None),
            (("npm", "a", None), None),
        )
        for (ecosystem, name, version), expected in rows:
            with self.subTest(name=name, version=version):
                self.assertEqual(links.package_url({"ecosystem": ecosystem, "name": name, "version": version}), expected)
        self.assertIsNone(links.package_url(None))


class KnowledgeUrls(unittest.TestCase):
    def test_readable(self):
        rows = (
            ("https://api.osv.dev/v1/vulns/", "https://osv.dev/"),
            ("https://api.osv.dev/v1/vulns/GHSA-9wx4-h78v-vm56", "https://osv.dev/vulnerability/GHSA-9wx4-h78v-vm56"),
            ("https://services.nvd.nist.gov/rest/json/cves/2.0", "https://nvd.nist.gov/"),
            ("https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json", links.KEV_PAGE),
            ("https://api.first.org/data/v1/epss", links.EPSS_PAGE),
            ("https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w", "https://github.com/nrwl/nx-console/security/advisories/GHSA-c9j4-9m59-847w"),
            ("https://www.ipa.go.jp/security/vuln/websecurity/about.html", "https://www.ipa.go.jp/security/vuln/websecurity/about.html"),
        )
        for url, expected in rows:
            with self.subTest(url=url):
                self.assertEqual(links.readable(url), expected)

    def test_no_api_url_is_left_in_the_knowledge(self):
        """知識資産の出典の URL は、置き換えた後に API の URL が残らず、どれも https の決まった文字だけ"""
        urls = [url for item in knowledge.items("viewpoints") for url in item.get("source_urls") or []]
        urls += [item.get("url") for item in knowledge.items("sources") if item.get("url")]
        self.assertGreater(len(urls), 100)
        for url in urls:
            shown = links.readable(url)
            self.assertIsNone(re.match(r"https://(?:api|services)\.", shown), url)
            self.assertRegex(shown, r"^https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._~%/?=&#:@!$'()*+,;-]*)?$")

    def test_standards(self):
        found = links.standard_links(["CWE-89", "A05:2025", "ASVS-V1", "CWE-99999"])
        self.assertEqual(found[0], ("CWE-89 SQL 注入", "https://cwe.mitre.org/data/definitions/89.html"))
        self.assertTrue(found[1][0].startswith("A05:2025 "))
        self.assertTrue(all(url and url.startswith("https://") for _shown, url in found[:3]))
        self.assertEqual(found[3], ("CWE-99999", None))


class MarkdownParts(unittest.TestCase):
    def test_links_and_aids(self):
        item = parts.Links("KEV", (("掲載あり", None), (parts.AID_KEV, links.KEV_PAGE)))
        self.assertEqual(parts.markdown([item]), ["- KEV: 掲載あり"])
        item = parts.Links("勧告", (("GHSA-9wx4-h78v-vm56", "https://github.com/advisories/GHSA-9wx4-h78v-vm56"),))
        self.assertEqual(parts.markdown([item]), ["- 勧告: GHSA-9wx4-h78v-vm56 https://github.com/advisories/GHSA-9wx4-h78v-vm56"])

    def test_text_is_escaped_and_code_is_fenced(self):
        lines = parts.markdown([parts.Text("a | b <img src=x> [x](y)"), parts.Field("見出し", "`c`"), parts.Code("差分", "```\nx\n", "diff"), parts.Prose("説明", "<b>x</b>")])
        self.assertEqual(lines[0], "- a \\| b \\<img src=x\\> \\[x\\](y)")
        self.assertEqual(lines[1], "- 見出し: \\`c\\`")
        self.assertEqual(lines[3], "````diff\n```\nx\n````")
        self.assertEqual(lines[5], "```text\n<b>x</b>\n```")

    def test_blocks(self):
        blocks = [parts.Block((), [parts.Text("共通")]), parts.Block(("BB-1", "BB-2"), [parts.Text("一部")])]
        self.assertEqual(parts.markdown_blocks(blocks, {"BB-1": "観点 a", "BB-2": "観点_b"}), ["- 共通", "", "**BB-1（観点 a）・BB-2（観点\\_b）**", "", "- 一部"])


if __name__ == "__main__":
    unittest.main()
