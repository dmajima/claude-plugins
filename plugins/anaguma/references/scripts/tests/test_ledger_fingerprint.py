"""指紋の L1（AC-23・AC-51 の指紋の行・LD-37 の 3 言語）。表は tables/ac23_fingerprint.json。

再実行・行番号のずれ・空白とコメントだけの変更で同一、欠陥箇所の変更で別。宣言の形（関数・クラス・メソッド・入れ子・
複数行・文字列とコメントの中の関数風の語）× 3 言語（Python・JavaScript/TypeScript〔Vue を含む〕・C#）。
seed 外の言語は symbol を空にし、コメントの変更で指紋が変わる（適用外として表に明記）。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from ledger import fingerprint, ledger  # noqa: E402


def _version(path, lines, quote, rule):
    text = fingerprint.normalize_text("\n".join(lines) + "\n")
    located = ledger.locate_quote(text, quote)
    if "error" in located:
        raise AssertionError("引用が見つからない: " + quote)
    language = fingerprint.language_of(path)
    symbol = fingerprint.enclosing_symbol(text, located["line_start"], language) if language else ""
    result = fingerprint.for_region(rule, path, text, located["line_start"], located["line_end"], symbol, language)
    result["symbol"] = symbol
    result["text"] = text
    result["lines"] = (located["line_start"], located["line_end"])
    return result


class FingerprintTable(unittest.TestCase):
    def test_ac23_rows(self):
        table = support.load_table("ac23_fingerprint.json")
        self.assertEqual(table["ac"], "AC-23")
        languages = set()
        properties = {}
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                before = _version(given["path"], given["before"], given["quote_before"], given["rule"])
                after = _version(given["path"], given["after"], given["quote_after"], given["rule"])
                self.assertEqual(fingerprint.language_of(given["path"]), row["language"])
                self.assertEqual(before["symbol"], row["expect"]["symbol_before"])
                self.assertEqual(after["symbol"], row["expect"]["symbol_after"])
                self.assertEqual(before["fingerprint"] == after["fingerprint"], row["expect"]["same"])
                languages.add(row["language"])
                properties.setdefault(row["language"], set()).add(row["property"])
                if row["expect"]["same"] and before["tokens"]:
                    # retest の静的再検査: 後の版の中に、前の版の抜粋（字句の並び）が見つかる
                    found = fingerprint.find_normalized(after["text"], before["digest"], before["tokens"], fingerprint.language_of(given["path"]), before["first"])
                    self.assertIn(after["lines"], found)
        # 3 言語のそれぞれに 4 性質の行がある（AC-23 の「公開までに 3 言語」）
        for language in ("python", "javascript", "csharp"):
            self.assertLessEqual({"rerun", "line_shift", "whitespace_comment", "defect_change"}, properties[language])
        self.assertLessEqual({"python", "javascript", "typescript", "vue", "csharp", None}, languages)


class FingerprintParts(unittest.TestCase):
    def test_normalize_path(self):
        for raw, expected in (("src/a.py", "src/a.py"), ("./src//a.py", "src/a.py"), ("src\\a.py", "src/a.py"), ("a/./b.py", "a/b.py")):
            with self.subTest(raw=raw):
                self.assertEqual(fingerprint.normalize_path(raw), expected)
        for bad in ("", "  ", "/etc/passwd", "C:/x.py", "c:x.py", "../a.py", "a/../../b.py", "a/\x00.py"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    fingerprint.normalize_path(bad)

    def test_language_of(self):
        expected = {
            "a.py": "python", "a.JS": "javascript", "a.mjs": "javascript", "a.tsx": "typescript", "a.cts": "typescript",
            "a.vue": "vue", "a.cs": "csharp", "a.cshtml": None, "a.razor": None, "a.rb": None, "Dockerfile": None, ".py": None,
        }
        for path, language in expected.items():
            with self.subTest(path=path):
                self.assertEqual(fingerprint.language_of(path), language)

    def test_seed_out_language_has_no_symbol(self):
        with_symbol = fingerprint.compute("R", "a.rb", "Foo.bar", "x")
        without = fingerprint.compute("R", "a.rb", "", "x")
        self.assertEqual(with_symbol, without)
        self.assertNotEqual(fingerprint.compute("R", "a.py", "Foo.bar", "x"), fingerprint.compute("R", "a.py", "", "x"))

    def test_parts_change_fingerprint(self):
        base = fingerprint.compute("SEED-1", "src/a.py", "f", "x = 1")
        for args in (("SEED-2", "src/a.py", "f", "x = 1"), ("SEED-1", "src/b.py", "f", "x = 1"), ("SEED-1", "src/a.py", "g", "x = 1"), ("SEED-1", "src/a.py", "f", "x = 2")):
            with self.subTest(args=args):
                self.assertNotEqual(fingerprint.compute(*args), base)
        self.assertEqual(fingerprint.compute("SEED-1", "./src\\a.py", "f", "x = 1"), base)

    def test_crlf_and_bom_do_not_change(self):
        lf = fingerprint.normalize_text("def f():\n    return eval(x)\n")
        crlf = fingerprint.normalize_text("\ufeffdef f():\r\n    return eval(x)\r\n")
        self.assertEqual(lf, crlf)


if __name__ == "__main__":
    unittest.main()
