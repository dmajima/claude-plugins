# 報告書の文の部品の試験: 観点ごとの「想定される影響」（report/consequences.py）と、利用者の端末の場所を文から外す部品
# （report/local_paths.py）・章立て（report/outline.py）
# - 影響の文は、この版で判定するどの観点にもあり、観点表に無い ID が残っていない。断定しない形で、短い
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

from core import fixedtext, knowledge  # noqa: E402
from report import consequences, local_paths, mask, outline, parts  # noqa: E402


class Consequences(unittest.TestCase):
    def test_every_viewpoint_of_this_release_has_a_text(self):
        items = dict((item["id"], item) for item in knowledge.items("viewpoints"))
        judged = [vid for vid, item in items.items() if item.get("release") == "0.1.0" and item.get("coverage_scope") == "audit"]
        self.assertGreater(len(judged), 50)
        self.assertEqual([vid for vid in judged if consequences.of(vid) is None], [])
        self.assertEqual(sorted(set(consequences.CONSEQUENCES) - set(items)), [])
        self.assertIsNone(consequences.of("VP-NONE-01"))

    def test_texts_are_short_and_do_not_assert(self):
        for vid, text in consequences.CONSEQUENCES.items():
            with self.subTest(viewpoint=vid):
                self.assertTrue(text.endswith("おそれがあります"), text)
                self.assertLessEqual(len(text), 80)
                self.assertEqual(text, " ".join(text.split()))
                self.assertEqual(mask.mask(text), text)
        # 断りは、起きることを確かめていないと書く。検証環境で再現した指摘があるときは、それを除く
        self.assertTrue(consequences.caveat().startswith("想定される影響は、一般的な説明です。"))
        self.assertTrue(consequences.caveat().endswith("この対象で実際に起きるかは確認していません"))
        self.assertTrue(consequences.caveat(True).endswith("この対象で実際に起きるかは、検証環境で再現したもののほかは確認していません"))


class Markdown(unittest.TestCase):
    def test_tables_are_separated(self):
        """表の前後の文との間に空行を置く（続けて書くと、表として読まれない・文が表の行に見える）。小見出しの直後には置かない"""
        table = parts.Table(("a", "b"), [("1", "2")], ())
        lines = parts.markdown([parts.Text("前"), table, parts.Text("後"), parts.Heading("見出し"), table, parts.Para("段落"), parts.Text("箇条")], level=4)
        self.assertEqual(lines, ["- 前", "", "| a | b |", "|---|---|", "| 1 | 2 |", "", "- 後", "", "#### 見出し", "| a | b |", "|---|---|", "| 1 | 2 |", "", "段落", "- 箇条"])

    def test_places_in_the_report(self):
        """章か節を指す文は、章立ての名前から作る"""
        self.assertEqual(parts.markdown([parts.See("一覧は", "index", "を参照してください。")]), ["- 一覧は「3 指摘一覧」を参照してください。"])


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
        self.assertEqual(outline.point("index"), "「3 指摘一覧」")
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
