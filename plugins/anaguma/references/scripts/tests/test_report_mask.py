"""報告書と封筒の秘匿（report/mask.py）の L1（AC-16・AC-29 の埋め込み・INV-11）。

表は tables/ac16_report_mask.json（伏せ方・変形を含む走査・封筒で変えない機械の値）と
tables/ac29_report_markdown.json（Markdown への埋め込み・隠し文字・セルの長さ・コードブロック）。
秘密と個人情報の形の値はファイルに書かず、report_support が実行時に組み立てる（spec 11.5）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import time
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
from core import fixedtext, output  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from report import mask  # noqa: E402

# 報告書に入れる固定文（report_render.py が逐語で使うもの）
REPORT_FIXED_TEXTS = (
    "FT-C1", "FT-C2", "FT-C3", "FT-R1", "FT-R2", "FT-D1", "FT-D2", "FT-D3", "FT-D4",
    "FT-E1", "FT-E2", "FT-F1", "FT-F2", "FT-K1", "FT-K2", "FT-L", "FT-W", "FT-B2.status", "FT-B2.hook", "FT-B2.mode",
)


class MaskTable(unittest.TestCase):
    def test_ac16_rows(self):
        table = support.load_table("ac16_report_mask.json")
        values = rsupport.canaries()
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                text = rsupport.build(row["input"], values)
                expect = row["expect"]
                if row["func"] == "mask":
                    out = mask.mask(text)
                    found = mask.scan(text)
                    self.assertEqual(mask.mask(out), out, "伏せた後の文は伏せ直さない")
                    self.assertEqual(mask.scan(out), [], "伏せた後に伏せ残しがない")
                else:
                    out = mask.mask_text(text)
                    found = None
                if expect.get("unchanged"):
                    self.assertEqual(out, text)
                    if found is not None:
                        self.assertEqual(found, [])
                for ref in expect.get("absent", []):
                    self.assertNotIn(rsupport.value_of(ref, values), out)
                for piece in expect.get("present", []):
                    self.assertIn(piece, out)
                if "transform" in expect and found is not None:
                    self.assertTrue(found, "検出がある")
                    self.assertIn(expect["transform"], [item["transform"] for item in found])

    def test_fixed_texts_pass_unchanged(self):
        """報告書の固定文は伏せる処理を通しても逐語のまま（AC-43。固定文を伏せ直さない）"""
        for ft in REPORT_FIXED_TEXTS:
            with self.subTest(ft=ft):
                text = fixedtext.get(ft)
                self.assertEqual(mask.mask(text), text)
                self.assertEqual(mask.mask_text(text), text)
                self.assertEqual(mask.scan(text), [])

    def test_sanitizer_never_raises_and_fails_closed(self):
        """封筒の sanitizer は例外を出さず、検査ができなければ伏せた印にする。報告書の側は MaskError で止める"""
        with mock.patch.object(ledger_mod, "mask_text", side_effect=ledger_mod.LedgerError("秘匿の形式の一覧を読めません")):
            self.assertEqual(mask.mask_text("秘密を含むかもしれない文"), mask.REDACTED)
            self.assertEqual(mask.mask_text(support.RUN), support.RUN)
            with self.assertRaises(mask.MaskError) as caught:
                mask.mask("秘密を含むかもしれない文")
            self.assertEqual(caught.exception.exit_code, 1)
        self.assertEqual(mask.count_markers(mask.REDACTED), 1)
        self.assertEqual(mask.mask_text(""), "")

    def test_dispatch_loads_mask_text(self):
        """entry/dispatch は封筒の秘匿の検査に mask_text を使う（2.5）"""
        from entry import dispatch

        self.assertIs(dispatch._load_sanitizer(), mask.mask_text)

    def test_entry_keeps_the_spelling_of_the_next_command(self):
        """プラグインの場所にカード番号の形の数字の並びがあっても、封筒の sanitizer を通した後の B01 の data.entry と next の命令の中の
        ENTRY は同じ綴り（スキルは data.entry で命令を組み立て、L2 の試験は next の ENTRY を data.entry と照合する）"""
        entry = "/tmp/bb-selftest-%s/anaguma/references/scripts/entry/bb.sh" % rsupport.canaries()["card"]
        rest = "canary fire --run %s --nonce 0123456789abcdef0123456789abcdef" % support.RUN
        env = output.envelope("session start", support.RUN, 0, next_=[output.bash_next(entry, rest)], data={"entry": entry})
        doc = json.loads(output.render(env, mask.mask_text))
        self.assertEqual(doc["data"]["entry"], entry)
        self.assertEqual(doc["next"][0]["command"], 'bash "%s" %s' % (doc["data"]["entry"], rest))

    def test_layers_leave_nothing_to_find(self):
        """伏せるたびに次の段が現れる値（変形の中に、値と、もう 1 段の変形がある）でも、伏せた文の走査は必ず空になる。残ると、対象の
        文 1 つで報告書を作れなくなる"""
        values = rsupport.canaries()
        for encoder in ("percent", "entity", "uescape"):
            text = ""
            for depth in range(1, 7):
                text = rsupport.ENCODERS[encoder]("%s %s " % (values["github"], text))
                if len(text) > 200000:
                    break
                for shape in ("%s", "前の行\n値は %s です\n後の行"):
                    with self.subTest(encoder=encoder, depth=depth, shape=shape[:2]):
                        out = mask.mask(shape % text)
                        self.assertEqual(mask.scan(out), [])
                        self.assertEqual(mask.mask(out), out)
                        self.assertGreaterEqual(mask.count_markers(out), 1)
                        self.assertNotIn(values["github"], out)
                        self.assertNotIn(rsupport.ENCODERS[encoder](values["github"]), out)
                        if "\n" in shape:
                            self.assertTrue(out.startswith("前の行\n") and out.endswith("\n後の行"), "ほかの行は残す")
        self.assertEqual(mask.scan(mask.NESTED), [])

    def test_long_input_is_linear_enough(self):
        """対象由来の長い入力（256 KiB 前後）でも伏せる処理が終わる（量指定の取り合いで遅くならない）"""
        values = rsupport.canaries()
        chunk = "x = '%s' %% 'abc' &amp; \\u3042 " % ("A" * 30) + values["email"] + " " + "/".join(["seg"] * 12) + "\n"
        text = chunk * (256 * 1024 // len(chunk))
        started = time.monotonic()
        out = mask.mask(text)
        self.assertLess(time.monotonic() - started, 30.0)
        self.assertNotIn(values["email"], out)


class Blocks(unittest.TestCase):
    ROWS = (
        ("a\nb\n", ["a", "b", ""]),
        ("- x\n```diff\n-a\n+b\n```\n- y", ["- x", "```diff\n-a\n+b\n```", "- y"]),
        ("````text\n```\nin\n```\n````\nout", ["````text\n```\nin\n```\n````", "out"]),
        ("```\nopen", ["```\nopen"]),
        ("```x y\nz", ["```x y", "z"]),
        ("", [""]),
    )

    def test_rows(self):
        """走査の単位: コードの囲いは 1 つ、ほかは 1 行ずつ。つなぐと元に戻る"""
        for text, expected in self.ROWS:
            with self.subTest(text=text):
                self.assertEqual(mask.blocks(text), expected)
                self.assertEqual("\n".join(mask.blocks(text)), text)

    def test_one_line_masks_what_the_join_completes(self):
        """行をつなぐと形ができる値も、1 行にした後に伏せる"""
        values = rsupport.canaries()
        joined = mask.one_line("password =\n  " + values["password_value"])
        self.assertNotIn(values["password_value"], joined)
        self.assertEqual(mask.scan(joined), [])


class MarkdownTable(unittest.TestCase):
    def test_ac29_markdown_rows(self):
        table = support.load_table("ac29_report_markdown.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                text = rsupport.build(row["input"])
                expect = row["expect"]
                func = row["func"]
                if func == "inline":
                    out = mask.inline(text)
                elif func == "inline_start":
                    out = mask.inline(text, start=True)
                elif func == "cell":
                    out = mask.cell(text)
                else:
                    out = mask.code_block(text, row.get("lang", "text"))
                if "equals" in expect:
                    self.assertEqual(out, expect["equals"])
                if "max_len" in expect:
                    self.assertLessEqual(len(out), expect["max_len"])
                if "ends_with" in expect:
                    self.assertTrue(out.endswith(expect["ends_with"]), out)
                if "starts_with" in expect:
                    self.assertTrue(out.startswith(expect["starts_with"]), out)
                if func == "code_block":
                    lines = out.split("\n")
                    self.assertEqual(lines[0], expect["fence"] + expect["info"])
                    self.assertEqual(lines[-1], expect["fence"])
                    self.assertIn(expect["contains"], out)
                    outside, inside = rsupport.split_fences(out)
                    self.assertEqual(outside.strip(), "", "囲いの外に中身が出ない")
                else:
                    self.assertNotIn("\n", out)


if __name__ == "__main__":
    unittest.main()
