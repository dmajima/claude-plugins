"""引用の照合の L1（AC-21・INV-16）。表は tables/ac21_ledger_quote.json。

台帳に入る引用は、対象の内容と照合できたものだけ（CRLF・BOM・Shift-JIS・UTF-16・Unicode の正規化・巨大・バイナリ）。
照合できないものは未検証として取り込まない。行番号はスクリプトが引用の位置から計算する。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unicodedata
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from ledger import ledger  # noqa: E402


def _content(spec):
    if "hex" in spec:
        return bytes.fromhex(spec["hex"])
    if "size_over" in spec:
        return b"x" * (ledger.FILE_MAX_BYTES + spec["size_over"])
    if "repeat" in spec:
        lines = [spec["repeat"]] * spec["count"]
    else:
        lines = list(spec["lines"])
    text = spec.get("newline", "\n").join(lines)
    if spec.get("nfd"):
        text = unicodedata.normalize("NFD", text)
    encoding = spec.get("encoding", "utf-8")
    if encoding == "utf-16-be-bom":
        return b"\xfe\xff" + text.encode("utf-16-be")
    return text.encode(encoding)


class QuoteTable(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.ctx = self.env.ctx()

    def tearDown(self):
        self.env.close()

    def test_ac21_rows(self):
        table = support.load_table("ac21_ledger_quote.json")
        self.assertEqual(table["ac"], "AC-21")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                if given["file"] is not None:
                    self.env.write_target(given["path"], _content(given["file"]))
                quote = given.get("quote")
                if quote is None:
                    quote = "\n".join([given["quote_repeat"]] * given["quote_count"])
                rel, text, located = ledger.verify_quote(self.ctx, given["path"], quote, near_line=given.get("near_line"))
                expect = row["expect"]
                if "error" in expect:
                    self.assertIsNone(rel)
                    self.assertEqual(located, expect["error"])
                else:
                    self.assertIsNotNone(rel, located)
                    self.assertEqual(
                        (located["line_start"], located["line_end"], located["occurrences"]),
                        (expect["line_start"], expect["line_end"], expect["occurrences"]),
                    )
                    self.assertNotIn("\r", text)
                    self.assertFalse(text.startswith(chr(0xFEFF)))

    def test_link_is_not_followed(self):
        """対象の外を指すリンクの先を読まない（リンクを作れない環境では未実施）"""
        outside = os.path.join(self.env.tmp, "outside.py")
        with open(outside, "w", encoding="utf-8") as handle:
            handle.write("secret = 1\n")
        link = os.path.join(self.env.target, "link.py")
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("シンボリックリンクを作れない環境")
        rel, text, located = ledger.verify_quote(self.ctx, "link.py", "secret = 1")
        self.assertIsNone(rel)
        self.assertEqual(located, "link")


@unittest.skipUnless(os.name == "nt", "Windows の短い名前（8.3）だけの話")
class ShortNames(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.addCleanup(self.env.close)
        self.ctx = self.env.ctx()

    def short(self, rel):
        """rel の、短い名前で書いた綴り（短い名前を作らないボリュームなら環境の未実施）"""
        import ctypes

        buffer = ctypes.create_unicode_buffer(4096)
        size = ctypes.windll.kernel32.GetShortPathNameW(os.path.join(self.env.target, *rel.split("/")), buffer, 4096)
        base = ctypes.create_unicode_buffer(4096)
        ctypes.windll.kernel32.GetShortPathNameW(self.env.target, base, 4096)
        found = os.path.relpath(buffer.value, base.value).replace("\\", "/") if size else ""
        if "~" not in found:
            self.skipTest("環境: 短い名前を作らないボリューム")
        return found

    def test_places_that_are_not_read(self):
        """短い名前で書いても、本プラグインの置き場所・.git・読まない名前のファイルは引用にしない。ほかの所は引用できる"""
        rows = (
            (".agent/.local/plugins/anaguma/app/consents/memo.txt", "path_excluded"), ("sub/.git/configuration.py", "path_excluded"), ("data/customers-backup-20260101.sql", "do_not_read"),
            ("src/long-file-name.py", None),
        )
        for rel, expected in rows:
            with self.subTest(path=rel):
                self.env.write_target(rel, b"x = 1\n")
                spelled = self.short(rel)
                self.assertNotEqual(spelled, rel)
                found, _text, located = ledger.verify_quote(self.ctx, spelled, "x = 1")
                self.assertEqual((found is None, located if found is None else None), (expected is not None, expected))


class DecodeBytes(unittest.TestCase):
    def test_encodings(self):
        text = "利用者 = 1\n"
        for encoding in ("utf-8", "utf-8-sig", "cp932", "utf-16", "utf-16-le"):
            with self.subTest(encoding=encoding):
                decoded, why = ledger.decode_bytes(text.encode(encoding))
                self.assertIsNone(why)
                self.assertEqual(decoded.lstrip(chr(0xFEFF)), text)
        self.assertEqual(ledger.decode_bytes(b"\x00\x01\x02\x03\xff")[1], "binary")


if __name__ == "__main__":
    unittest.main()
