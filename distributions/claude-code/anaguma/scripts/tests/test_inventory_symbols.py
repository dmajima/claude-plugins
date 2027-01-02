"""囲むシンボル（inventory/symbols.py）の L1（AC-23 の宣言の形 × 3 言語・AC-51 の seed の外は空・LD-37）。

表は tables/ac23_symbols.json。ファイルを読まない純粋関数の試験。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import inventory_support as support  # noqa: E402
from core import knowledge  # noqa: E402
from inventory import symbols  # noqa: E402


class SymbolTable(unittest.TestCase):
    """AC-23: 言語 × 宣言の形の表（行番号 → 囲むシンボル）。"""

    def test_ac23_rows(self):
        table = support.load_table("ac23_symbols.json")
        self.assertEqual(table["ac"], "AC-23")
        self.assertTrue(table["rows"])
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                text = "\n".join(row["lines"]) + "\n"
                found = symbols.symbol_table(row["language"], text)
                actual = dict((line, found.at(int(line))) for line in row["expect"])
                self.assertEqual(actual, row["expect"])
                for line in row["expect"]:
                    self.assertEqual(symbols.enclosing_symbol(row["language"], text, int(line)), row["expect"][line])

    def test_crlf_same_as_lf(self):
        # 改行コードだけの違いでシンボルが変わらない（指紋が行の終わりに依存しない）
        for row in support.load_table("ac23_symbols.json")["rows"]:
            with self.subTest(id=row["id"]):
                lf = symbols.symbol_table(row["language"], "\n".join(row["lines"]) + "\n")
                crlf = symbols.symbol_table(row["language"], "\r\n".join(row["lines"]) + "\r\n")
                for line in row["expect"]:
                    self.assertEqual(crlf.at(int(line)), lf.at(int(line)))

    def test_out_of_range_lines(self):
        table = symbols.symbol_table("python", "def f():\n    pass\n")
        for line in (0, -1, 4, 100, True, None, "1", 1.0):
            with self.subTest(line=line):
                self.assertEqual(table.at(line), "")
        self.assertEqual(symbols.symbol_table(None, "x").at(1), "")
        self.assertEqual(symbols.symbol_table("python", None).at(1), "")


class LanguageOf(unittest.TestCase):
    def test_extensions_match_knowledge_globs(self):
        # 拡張子の表は viewpoints-seeds.json の seeds.languages の globs と同じ（LD-37・LD-51）
        table = knowledge.seed_languages()
        own = dict(symbols.LANGUAGE_EXTENSIONS)
        self.assertEqual(sorted(own), sorted(table))
        for language, entry in table.items():
            with self.subTest(language=language):
                self.assertEqual(sorted(entry["globs"]), sorted("*" + ext for ext in own[language]))

    def test_language_of(self):
        rows = {
            "a.py": "python", "src/A.PY": "python", "x/y.mjs": "javascript", "a.cjs": "javascript",
            "a.jsx": "javascript", "a.js": "javascript", "a.ts": "typescript", "types.d.ts": "typescript",
            "a.tsx": "typescript", "a.mts": "typescript", "a.cts": "typescript", "App.vue": "vue",
            "Home.cs": "csharp", "C:\\src\\Home.cs": "csharp", "view.cshtml": None, "page.razor": None,
            "a.php": None, "README.md": None, "Makefile": None, "": None,
        }
        for path, language in rows.items():
            with self.subTest(path=path):
                self.assertEqual(symbols.language_of(path), language)
        self.assertIsNone(symbols.language_of(None))

    def test_symbol_for_uses_path(self):
        text = "class A:\n    def b(self):\n        pass\n"
        self.assertEqual(symbols.symbol_for("pkg/mod.py", text, 3), "A.b")
        self.assertEqual(symbols.symbol_for("view.cshtml", text, 3), "")


class Masking(unittest.TestCase):
    """文字列とコメントの置き換えは行と桁の位置を変えない（引用の位置の再計算と指紋の前提）。"""

    SAMPLES = {
        "python": "x = 'a#b'  # c\ns = \"\"\"\nd\n\"\"\"\nr = r'\\''\n",
        "javascript": "a = `x${b + `y${c}`}z`; // q\n/* m\nn */ d = /[/]/g; e = 'f\\'g';\n",
        "csharp": "var a = @\"x\"\"\ny\"; var b = $\"{c} {{\"; char q = '\\''; /* z */\nvar r = \"\"\"\nraw\n\"\"\";\n",
    }

    def test_positions_preserved(self):
        maskers = {"python": symbols.mask_python, "javascript": symbols.mask_js, "csharp": symbols.mask_csharp}
        for language, text in self.SAMPLES.items():
            with self.subTest(language=language):
                masked = maskers[language](text)
                self.assertEqual(len(masked), len(text))
                self.assertEqual([i for i, ch in enumerate(masked) if ch == "\n"],
                                 [i for i, ch in enumerate(text) if ch == "\n"])

    def test_vue_view_keeps_script_only(self):
        text = "<template><p>{{ a }}</p></template>\n<script>\nlet b = 1;\n</script>\n<style>.c{}</style>\n"
        view = symbols.vue_script_view(text)
        self.assertEqual(len(view), len(text))
        self.assertEqual(view.split("\n")[2], "let b = 1;")
        self.assertEqual(view.split("\n")[0].strip(), "")
        self.assertEqual(view.split("\n")[4].strip(), "")

    def test_deep_nesting_does_not_fail(self):
        # 入れ子の深いテンプレート文字列・補間でも例外にしない（上限を超えた残りは文字列として扱う）
        depth = symbols.NEST_MAX * 4
        js = "const a = " + "`${" * depth + "x" + "}`" * depth + ";\nfunction f() {\n}\n"
        symbols.symbol_table("javascript", js)
        cs = "var a = " + "$\"{" * depth + "x" + "}\"" * depth + ";\nclass C {\n}\n"
        symbols.symbol_table("csharp", cs)


if __name__ == "__main__":
    unittest.main()
