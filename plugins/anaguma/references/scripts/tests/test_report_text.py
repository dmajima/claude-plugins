# 報告書の文の部品の試験: 観点ごとの指摘の題名と「想定される影響」（report/consequences.py）と、利用者の端末の場所を文から外す部品
# （report/local_paths.py）・章立て（report/outline.py）・報告書に出る資料の文の語
# - 題名と影響の文は、この版で判定するどの観点にもあり、観点表に無い ID が残っていない。影響は断定しない形で、短い。題名は問題の名前にする
# - 端末の場所は、区切りと大文字小文字とドライブの綴りが違っても外す。似た名前の別の場所・相対パス・URL は変えない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS, os.path.dirname(_TESTS)]

import test_report_render as trr  # noqa: E402
from core import fixedtext, knowledge, reasons  # noqa: E402
from report import consequences, findings, local_paths, mask, outline, parts, sections  # noqa: E402


class Consequences(unittest.TestCase):
    def test_every_viewpoint_of_this_release_has_a_text(self):
        items = dict((item["id"], item) for item in knowledge.items("viewpoints"))
        judged = [vid for vid, item in items.items() if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
        self.assertGreater(len(judged), 50)
        for table, find in ((consequences.CONSEQUENCES, consequences.of), (consequences.NAMES, consequences.name_of)):
            self.assertEqual([vid for vid in judged if find(vid) is None], [])
            self.assertEqual(sorted(set(table) - set(items)), [])
            self.assertIsNone(find("VP-NONE-01"))
        self.assertEqual(sorted(set(consequences.FIRST_STEPS) - set(judged)), [])

    def test_texts_are_short_and_do_not_assert(self):
        for vid, text in consequences.CONSEQUENCES.items():
            with self.subTest(viewpoint=vid):
                self.assertTrue(text.endswith("おそれがあります"), text)
                self.assertLessEqual(len(text), 80)
                self.assertEqual(text, " ".join(text.split()))
                self.assertEqual(mask.mask(text), text)
        # 指摘の題名は、問題の名前（確かめることの名前・問いの形・文にしない）。重ならず、一覧と目次で読める長さにする
        for vid, name in consequences.NAMES.items():
            with self.subTest(viewpoint=vid):
                self.assertLessEqual(len(name), 40)
                self.assertEqual(name, " ".join(name.split()))
                self.assertNotRegex(name, "か$|する$|。|ヶ条|の使い方$|の選択$|の検証$")
                self.assertEqual(mask.mask(name), name)
        self.assertEqual(len(set(consequences.NAMES.values())), len(consequences.NAMES))
        # 断りは、起きることを確かめていないと書く。検証環境で再現した指摘があるときは、それを除く
        self.assertTrue(consequences.caveat().startswith("想定される影響は、一般的な説明です。"))
        self.assertTrue(consequences.caveat().endswith("この対象で実際に起きるかは確認していません"))
        self.assertTrue(consequences.caveat(True).endswith("この対象で実際に起きるかは、検証環境で再現したもののほかは確認していません"))


class Words(unittest.TestCase):
    """報告書に出る資料の文（観点表・理由コード・固定文・表示のラベル）に、使わないと決めた語（test_report_render の OLD_WORDS）が無い"""

    def test_viewpoints(self):
        """題名はどの項目も出る。説明・対策・確認方法・出典は、判定する項目と、リポジトリの内容から判定できない項目の分が出る"""
        for item in knowledge.items("viewpoints"):
            shown = item.get("coverage_scope") == "fixed_note" or (item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit")
            for name in ("title", "detection", "fix", "verify", "attribution") if shown else ("title",):
                with self.subTest(viewpoint=item["id"], field=name):
                    self.assertIsNone(trr.OLD_WORDS.search(item.get(name) or ""), item.get(name))

    def test_labels_and_reasons(self):
        texts = [fixedtext.get(ft) for ft in trr.SUMMARY_FT + trr.DETAIL_FT + ("FT-E1", "FT-E2", "FT-K1", "FT-K2", "FT-L", "FT-M.customer")]
        texts += [text for table in (sections.TERMS, sections.CONFIDENCE_MEANINGS, sections.STATE_MEANINGS) for row in table for text in row]
        texts += list(sections.LIST_GROUPS) + [sections.ORDER_NOTE, sections.NUMBER_NOTE, sections.TOOLS_TEXT, sections.COMPROMISED_NOTE, sections.COMPROMISED_EMPTY_NOTE]
        texts += [sections.RAISE_RULE, sections.KEV_GUESS_NOTE, sections.KEV_UNKNOWN_NOTE, sections.COMPROMISED_LOST_NOTE, findings.OUTSIDE_LABEL, findings.OUTSIDE_NOTE, findings.VERSION_NOW_LABEL]
        texts += list(findings.VERSION_NOW_NOTES.values())
        # 決まりの要の語（文を直しても、意味が落ちないように、定数でなく語で確かめる）
        self.assertRegex(sections.RAISE_RULE, "KEV.*掲載.*Critical.*High.*悪性.*使い方によらず Critical")
        self.assertRegex(sections.ORDER_NOTE, "重大度の高い順.*悪性.*KEV.*EPSS")
        self.assertRegex(dict(sections.CONFIDENCE_MEANINGS)["追跡済み"], "悪性.*名前と版の一致だけ")
        self.assertRegex(findings.MALICIOUS_TRUST, "悪性.*名前と版の一致だけで追跡済み")
        self.assertIn("確かめていません", findings.VERSION_NOW_NOTES["U"])
        texts += list(findings.COMMON_NOTES) + [findings.DEPS_MALICIOUS, findings.MALICIOUS_TRUST, findings.DEPS_TRACED, findings.DEPS_LOST, findings.DEPS_UNSEEN] + list(findings.BASIS_LABELS.values()) + list(findings.DECISION_LABELS.values())
        book = reasons.book()
        # OUT_OF_SCOPE は、送信の宛先が承認した範囲の外という意味で、診断範囲の話ではない
        texts += [book.get(code)[key] for code in book.by_code for key in ("what", "next") if code != "OUT_OF_SCOPE"]
        for text in texts:
            with self.subTest(text=text[:40]):
                self.assertIsNone(trr.OLD_WORDS.search(text), text)
                self.assertNotIn("助言を", text.replace("法的助言", ""))

    def test_unsupported_and_open_are_different_words(self):
        """「未対応」は指摘の状態だけに使う。この診断で扱わない物は「扱わない」と書く（直していない物と読み違えないように）"""
        self.assertEqual([term for term, _meaning in sections.STATE_MEANINGS if "未対応" in term], ["未対応"])
        for text in (sections.CUSTOMER_DYNAMIC_LINE, sections.ATTENTION_HEAD, sections.SUPPRESSION_HEAD) + tuple(name for name, _meaning in sections.TERMS):
            self.assertNotIn("未対応", text)


class Markdown(unittest.TestCase):
    def test_tables_are_separated(self):
        """表の前後の文との間に空行を置く（続けて書くと、表として読まれない・文が表の行に見える）。小見出しの直後には置かない"""
        table = parts.Table(("a", "b"), [("1", "2")], ())
        lines = parts.markdown([parts.Text("前"), table, parts.Text("後"), parts.Heading("見出し"), table, parts.Para("段落"), parts.Text("箇条")], level=4)
        self.assertEqual(lines, ["- 前", "", "| a | b |", "|---|---|", "| 1 | 2 |", "", "- 後", "", "#### 見出し", "| a | b |", "|---|---|", "| 1 | 2 |", "", "段落", "- 箇条"])

    def test_places_in_the_report(self):
        """章か節を指す文は、章立ての名前から作る"""
        self.assertEqual(parts.markdown([parts.See("一覧は", "index", "を参照してください。")]), ["- 一覧は「3 診断結果」を参照してください。"])


class Outline(unittest.TestCase):
    def test_names_are_unique_and_the_numbers_are_only_on_chapters(self):
        """章と節の id と名前は 1 つずつで、番号は章だけに 1 から順に付く。要約の節は、章立ての中の節の抜き出し"""
        chapters = [chapter[0] for chapter in outline.CHAPTERS]
        names = [name for chapter in outline.CHAPTERS for name, _title in chapter[3]]
        titles = [chapter[2] for chapter in outline.CHAPTERS] + [title for chapter in outline.CHAPTERS for _name, title in chapter[3]]
        self.assertEqual(len(set(chapters + names)), len(chapters) + len(names))
        self.assertEqual(len(set(titles)), len(titles))
        self.assertEqual([chapter[1] for chapter in outline.CHAPTERS], ["1", "2", "3", "4", "5", ""])
        self.assertEqual([title for title in titles if any(mark.isdigit() for mark in title)], [])
        self.assertEqual([name for name in outline.DIGEST if name not in names], [])
        self.assertEqual(outline.point("index"), "「3 診断結果」")
        self.assertEqual(outline.point("appendix"), "「付録」")
        self.assertEqual(outline.point("limits"), "「5 診断範囲」の「診断していない範囲と制約」")

    def test_the_fixed_text_points_to_a_section(self):
        """固定文 FT-C1 が指す節の名前は、章立てにある"""
        self.assertIn("（「%s」を参照）" % outline.section("limits"), fixedtext.get("FT-C1"))


class LocalPlaces(unittest.TestCase):
    WINDOWS = (("対象のフォルダ", "C:\\Users\\taro\\work\\shop"), ("ホーム", "C:\\Users\\taro"), ("診断の記録の保存先", "D:\\"))
    POSIX = (("対象のフォルダ", "/home/taro/work/shop"), ("ホーム", "/home/taro"))
    ROWS = (
        (WINDOWS, "C:\\Users\\taro\\work\\shop\\src\\a.py を直す", "src\\a.py を直す"),
        (WINDOWS, "C:/Users/taro/work/shop/src/a.py", "src/a.py"),
        (WINDOWS, "C:\\\\Users\\\\taro\\\\work\\\\shop\\\\src", "src"),
        (WINDOWS, "/c/Users/taro/work/shop/src/a.py", "src/a.py"),
        (WINDOWS, "/mnt/c/Users/taro/work/shop", "（対象のフォルダ）"),
        (WINDOWS, "対象はC:/Users/taro/work/shopです", "対象は（対象のフォルダ）です"),
        (WINDOWS, "file:///C:/Users/taro/work/shop/index.html", "file:///index.html"),
        (WINDOWS, "C:/Users/taro/Documents/承諾書.pdf", "（ホーム）/Documents/承諾書.pdf"),
        (WINDOWS, "C:/Users/taro/work/shop2/a.py", "（ホーム）/work/shop2/a.py"),
        (WINDOWS, "C:/Users/taro/work/shop.old/a.py", "（ホーム）/work/shop.old/a.py"),
        (WINDOWS, "C:/Users/taro/work/shop.", "（対象のフォルダ）."),
        (WINDOWS, "C:/Users/tarou/x", "C:/Users/tarou/x"),
        (WINDOWS, "src/Users/taro/work/shop/a.py", "src/Users/taro/work/shop/a.py"),
        (WINDOWS, "D:/x と E:/Users/taro", "D:/x と E:/Users/taro"),
        # 対象の根で終わる綴り（後ろの区切りがあってもなくても、名前を出す）
        (WINDOWS, "C:\\Users\\taro\\work\\shop\\", "（対象のフォルダ）"),
        (WINDOWS, "C:/Users/taro/work/shop/ を開く", "（対象のフォルダ） を開く"),
        (WINDOWS, "「C:/Users/taro/work/shop/」", "「（対象のフォルダ）」"),
        (WINDOWS, "C:/Users/taro/work/shop/の下", "（対象のフォルダ）の下"),
        (WINDOWS, "C:/Users/taro/work/shop/.env と C:/Users/taro/work/shop/設定.json", ".env と 設定.json"),
        # 1 文字の選択肢の直後
        (WINDOWS, "cl -IC:/Users/taro/work/shop/include", "cl -Iinclude"),
        (POSIX, "gcc -I/home/taro/work/shop/include -L/home/taro/lib", "gcc -Iinclude -L（ホーム）/lib"),
        (POSIX, "-I/home/taro/x", "-I（ホーム）/x"),
        (POSIX, "a-I/home/taro/x", "a-I/home/taro/x"),
        (POSIX, "/home/taro/work/shop/src/a.py:10", "src/a.py:10"),
        (POSIX, "cat /home/taro/.netrc", "cat （ホーム）/.netrc"),
        (POSIX, "data/home/taro/work/shop/a.py", "data/home/taro/work/shop/a.py"),
        (POSIX, "https://example.com/home/taro/", "https://example.com/home/taro/"),
        ((("対象のフォルダ", "/app"), ("ホーム", "/root")), "GET /app/login と src/root/a.py と /root/x", "GET /app/login と src/root/a.py と /root/x"),
        ((("対象のフォルダ", None),), "そのまま", "そのまま"),
        ((), "C:/Users/taro", "C:/Users/taro"),
    )

    def test_rows(self):
        for places, text, expected in self.ROWS:
            with self.subTest(text=text):
                self.assertEqual(local_paths.Hider(places).text(text), expected)

    def test_letter_case_follows_the_os(self):
        for name, expected in (("nt", "（対象のフォルダ）"), ("posix", "c:/USERS/taro/WORK/shop")):
            with self.subTest(os=name), mock.patch.object(local_paths.os, "name", name):
                hider = local_paths.Hider(self.WINDOWS)
            self.assertEqual(hider.text("c:/USERS/taro/WORK/shop"), expected)

    def test_deep_copies(self):
        given = {"a": ["/home/taro/work/shop/x.py", 3, None], "b": {"c": "/home/taro"}}
        self.assertEqual(local_paths.Hider(self.POSIX).deep(given), {"a": ["x.py", 3, None], "b": {"c": "（ホーム）"}})
        self.assertEqual(given["a"][0], "/home/taro/work/shop/x.py")


if __name__ == "__main__":
    unittest.main()
