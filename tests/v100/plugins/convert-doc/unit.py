"""配布物の Python の部品の試験。上限や通信を差し替えるので、Python の中で動かす。

使い方: python -I -B unit.py <配布物の scripts/>
1 件ごとの名前と結果を、JSON の並びで標準出力に出す。../convert-doc.test.mjs が読む。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
import html
import io
import json
import os
import random
import re
import subprocess
import tempfile
import time
import tracemalloc
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Pt

SCRIPTS = Path(sys.argv[1])
for name in ("convert-html", "convert-pdf", "convert-pptx", "convert-from-pptx"):
    sys.path.insert(0, str(SCRIPTS / name))
import convert
import convert_from_pptx as extract
import convert_pdf
import convert_pptx as slides
import verify_md


def png(color="black", size=(10, 10)):
    data = io.BytesIO()
    Image.new("RGB", size, color).save(data, "PNG")
    data.seek(0)
    return data


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()


class Extraction(Folder):
    def setUp(self):
        super().setUp()
        self.src = self.root / "資料.pptx"
        self.dst = self.root / "抽出.md"
        self.deck = Presentation()
        self.slide = self.blank()

    def blank(self):
        return self.deck.slides.add_slide(self.deck.slide_layouts[6])

    def convert(self, *options, code=0):
        self.deck.save(self.src)
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            actual = extract.main([str(self.src), str(self.dst), *options])
        self.assertEqual(actual, code, err.getvalue())
        if code:
            return err.getvalue()
        return self.dst.read_text(encoding="utf-8") if self.dst.exists() else ""

    def test_shape_limit(self):
        """取り込み　図形の数の上限を超えたら、どの形式でも何も書かずに止まる"""
        for _ in range(3):
            self.slide.shapes.add_textbox(0, 0, 10, 10)
        with patch.object(extract, "MAX_SHAPES_PER_SLIDE", 2):
            for flags in [(), ("--structured-json", "out.json", "--json-only")]:
                self.assertIn("MAX_SHAPES_PER_SLIDE", self.convert(*flags, code=1))
        self.assertFalse(self.dst.exists())
        self.dst.write_text("", encoding="utf-8")
        with patch.object(verify_md, "MAX_SHAPES_PER_SLIDE", 2):
            with self.assertRaisesRegex(ValueError, "MAX_SHAPES_PER_SLIDE"):
                verify_md.verify(self.src, self.dst)

    def test_depth_limit(self):
        """取り込み　グループの入れ子の上限を超えたら、どの形式でも止まる"""
        shapes = self.slide.shapes
        for _ in range(21):
            shapes = shapes.add_group_shape().shapes
        for flags in [(), ("--per-slide-json", "slides", "--json-only")]:
            self.assertIn("MAX_GROUP_DEPTH", self.convert(*flags, code=1))

    def test_hidden_filter(self):
        """取り込み　非表示のスライドは、抽出と検証の両方で、指定したときだけ含める"""
        self.slide.shapes.add_textbox(0, 0, 1000000, 500000).text = "公開資料"
        hidden = self.blank()
        hidden.element.set("show", "false")
        hidden.shapes.add_textbox(0, 0, 1000000, 500000).text = "非公開の個別事項"
        self.blank().shapes.add_textbox(0, 0, 1000000, 500000).text = "今後の予定"
        for flags, count in [((), 2), (("--include-hidden",), 3)]:
            body = self.convert("--force", *flags)
            report = self.root / f"report-{count}.json"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                rc = verify_md.main([str(self.src), str(self.dst), "--report", str(report), *flags])
            self.assertEqual(rc, 0)
            payload = report.read_text(encoding="utf-8")
            self.assertEqual(json.loads(payload)["summary"]["text_total"], count)
            self.assertEqual("非公開の個別事項" in body, bool(flags))
            if not flags:
                self.assertNotIn("非公開の個別事項", payload + stdout.getvalue())

    def test_hidden_numeric(self):
        """取り込み　非表示の数値での指定も、同じに扱う"""
        self.slide.element.set("show", "0")
        self.slide.shapes.add_textbox(0, 0, 1000000, 500000).text = "非公開の数値指定"
        self.blank().shapes.add_textbox(0, 0, 1000000, 500000).text = "公表"
        self.assertNotIn("非公開の数値指定", self.convert())
        self.assertEqual(verify_md.verify(self.src, self.dst)["summary"]["text_total"], 1)

    def test_hidden_template_text(self):
        """取り込み　非表示のスライドの文を、装飾の候補としても漏らさない"""
        for flag in ("0", "false", "0"):
            hidden = self.blank()
            hidden.element.set("show", flag)
            hidden.shapes.add_textbox(0, 0, 1000000, 500000).text = "INTERNAL ONLY"
        for flags in ((), ("--include-hidden",)):
            self.convert("--force", "--structured-json", "all.json", "--per-slide-json", "json", *flags)
            for file in ["all.json", "json/metadata.json"]:
                payload = json.loads((self.root / file).read_text(encoding="utf-8"))
                metadata = payload.get("metadata", payload)
                self.assertEqual("INTERNAL ONLY" in metadata["template_decoration_texts"], bool(flags))
                if not flags:
                    self.assertNotIn("INTERNAL ONLY", json.dumps(payload))

    def test_reserved_output_names(self):
        """取り込み　出力の名前どうしがぶつかる指定は、何も書かずに断る"""
        for filename, flag in (("metadata.json", "--per-slide-json"),
                               ("metadata.json/full.json", "--per-slide-json"),
                               ("slide-01.json/data.json", "--per-slide-json"),
                               ("slide-01.json", "--per-slide-json"),
                               ("slide-01.txt", "--compact-view")):
            error = self.convert("--force", "--structured-json", "slides/" + filename, flag, "slides", code=1)
            self.assertIn("Conflicting", error)
            self.assertFalse((self.root / "slides").exists())
            self.assertFalse(self.dst.exists())

    def test_outside_workspace(self):
        """取り込み　作業先の外を指す出力は、画像の置き場も含めて断る"""
        for flags in (("--images-dir", "../外"), ("--structured-json", "../外.json"), ("--per-slide-json", "../外"), ("--compact-view", "../外")):
            self.assertIn("path traversal blocked", self.convert(*flags, code=1))
        self.assertFalse(self.dst.exists())

    def test_protected_outputs(self):
        """取り込み　入力と、別の資料の報告を上書きしない。報告の置き換えは、同じ入力の前の報告だけ"""
        self.convert()
        report = self.root / "report.json"
        original = self.src.read_bytes()
        md = self.dst.read_bytes()
        args = [str(self.src), str(self.dst)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(extract.main([args[0], args[0], "--force"]), 1)
            self.assertEqual(extract.main([*args, "--structured-json", args[0], "--force"]), 1)
            self.assertEqual(extract.main(args), 1)
            self.assertEqual(verify_md.main([*args, "--report", str(report)]), 0)
            self.assertEqual(verify_md.main([*args, "--report", str(report)]), 2)
            self.assertEqual(verify_md.main([*args, "--report", str(report), "--replace-report"]), 0)
            unrelated = self.root / "data.json"
            unrelated.write_text("{}", encoding="utf-8")
            for target in [self.src, self.dst, unrelated]:
                self.assertEqual(verify_md.main([*args, "--report", str(target), "--replace-report"]), 2)
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "{}")
            parent = self.root / "linked"
            with patch.object(Path, "is_symlink", lambda p: p == parent):
                self.assertEqual(verify_md.main([*args, "--report", str(parent / "data.json")]), 2)
                self.assertEqual(extract.main([args[0], str(parent / "copy.md"), "--force"]), 1)
            self.assertFalse(parent.exists())
            alias = self.root / "alias.md"
            alias.hardlink_to(self.src)
            self.assertEqual(extract.main([args[0], str(alias), "--force"]), 1)
            self.assertEqual(verify_md.main([*args, "--report", str(alias)]), 2)
        self.assertEqual(self.src.read_bytes(), original)
        self.assertEqual(self.dst.read_bytes(), md)

    def test_link_before_resolution(self):
        """取り込み　出力がリンクなら、先をたどる前に断る"""
        target = self.root / "target.md"
        target.write_text("original", encoding="utf-8")
        try:
            self.dst.symlink_to(target)
        except OSError:
            self.skipTest("この端末では、シンボリックリンクを作れない")
        for flags in [(), ("--force",), ("--force", "--workspace-root", str(self.root))]:
            self.assertIn("Refusing to write through symlink", self.convert(*flags, code=1))
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
        target.unlink()
        self.assertIn("Refusing to write through symlink", self.convert("--force", code=1))
        self.assertFalse(target.exists())

    def test_link_without_target(self):
        """取り込み　先の無いリンクも断る（リンクを作れない端末でも確かめる）"""
        with patch.object(Path, "is_symlink", lambda p: p == self.dst):
            for flags in [(), ("--force",), ("--workspace-root", str(self.root), "--force")]:
                self.assertIn("Refusing to write through symlink", self.convert(*flags, code=1))
                self.assertFalse(self.dst.exists())

    def test_image_references(self):
        """取り込み　保存しなかった画像、壊れた参照、重なった参照を、検証が見つける"""
        for color in ("red", "blue"):
            self.slide.shapes.add_picture(png(color), 0, 0)
        images = self.root / "抽出_images"
        images.mkdir()
        existing = images / "slide1_img2.png"
        existing.write_bytes(b"preserve")
        body = self.convert()
        self.assertEqual(existing.read_bytes(), b"preserve")
        first = verify_md.verify(self.src, self.dst)
        self.assertTrue(first["passed"])
        self.assertEqual(first["summary"]["unreferenced_image_count"], 1)
        self.assertEqual(len(first["unsaved_images"]), 1)
        self.assertIn("slide=1", first["unsaved_images"][0])
        self.dst.write_text(body + "\n![図](抽出_images/slide1_img1.png)\n![図](missing.png)\n"
                            "![図](抽出_images/slide1_img2.png)\n", encoding="utf-8")
        result = verify_md.verify(self.src, self.dst)
        self.assertEqual(result["summary"]["md_image_total"], 1)
        self.assertEqual(result["duplicate_image_references"], ["抽出_images/slide1_img1.png"])
        self.assertEqual(result["broken_image_references"], ["missing.png", "抽出_images/slide1_img2.png"])

    def test_image_threshold(self):
        """取り込み　検証の画像の合格は、半分以上の参照"""
        for color in ("red", "blue", "green", "purple"):
            self.slide.shapes.add_picture(png(color), 0, 0)
        self.convert()
        for retained, expected in [(1, 1), (2, 0), (3, 0)]:
            links = [f"![図{n}](抽出_images/slide1_img{n}.png)" for n in range(1, retained + 1)]
            self.dst.write_text("\n".join(links), encoding="utf-8")
            report = self.root / f"images-{retained}.json"
            with redirect_stdout(io.StringIO()):
                rc = verify_md.main([str(self.src), str(self.dst), "--report", str(report)])
            self.assertEqual(rc, expected)
            summary = json.loads(report.read_text(encoding="utf-8"))["summary"]
            self.assertEqual((summary["md_image_total"], summary["pptx_image_total"]), (retained, 4))

    def test_image_reused(self):
        """取り込み　いくつもの形式へ出しても、同じ画像を 1 回だけ保存する"""
        self.slide.shapes.add_picture(png(), 0, 0)
        with patch.object(extract, "MAX_IMAGE_COUNT_PER_PPTX", 1):
            md = self.convert("--structured-json", "data.json", "--per-slide-json", "slides",
                              "--compact-view", "views")
        self.assertIn("slide1_img1.png", md)
        self.assertEqual(len(list(self.root.rglob("*.png"))), 1)
        data = json.loads((self.root / "slides/slide-01.json").read_text(encoding="utf-8"))
        self.assertIn(data["shapes"][0]["image"]["markdown_link"], md)

    def test_image_folder_name(self):
        """取り込み　括弧や記号を含む名前でも、画像の参照が解決する"""
        self.dst = self.root / "提案 (改訂)#50%.md"
        self.slide.shapes.add_picture(png(), 0, 0)
        self.assertIn("提案%20%28改訂%29%2350%25_images/", self.convert())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(verify_md.main([str(self.src), str(self.dst)]), 0)

    def test_section_number(self):
        """取り込み　章扉の大きな数字を、見出しに選ばない"""
        self.slide.slide_layout.name = "Section"
        for text, top, size in [("3", 300000, 72), ("設計フェーズ", 2700000, 44), ("2026 年 Q2 開始", 4700000, 18)]:
            box = self.slide.shapes.add_textbox(0, top, 5000000, 800000)
            box.text = text
            box.text_frame.paragraphs[0].runs[0].font.size = Pt(size)
        self.assertEqual(self.convert().strip(), "# 設計フェーズ\n\n2026 年 Q2 開始")

    def test_merged_cells(self):
        """取り込み　結合したセルの値を、JSON と表の両方で、結合した全てのマスに書く"""
        table = self.slide.shapes.add_table(3, 3, 0, 0, 4000000, 2000000).table
        table.cell(1, 0).merge(table.cell(1, 1))
        table.cell(1, 0).text = "データ X"
        table.cell(1, 2).merge(table.cell(2, 2))
        table.cell(1, 2).text = "データ Y"
        md = self.convert("--structured-json", "data.json")
        self.assertIn("| データ X | データ X | データ Y |", md)
        self.assertIn("|  |  | データ Y |", md)
        data = json.loads((self.root / "data.json").read_text(encoding="utf-8"))
        rows = data["slides"][0]["shapes"][0]["table"]["rows"]
        self.assertEqual(rows[1], ["データ X", "データ X", "データ Y"])

    def test_three_digits(self):
        """取り込み　100 枚以上のスライドは、3 桁の番号の名前にする"""
        for _ in range(119):
            self.blank()
        self.convert("--per-slide-json", "slides", "--compact-view", "views", "--json-only")
        for directory, suffix in [("slides", "json"), ("views", "txt")]:
            names = [p.name for p in sorted((self.root / directory).glob("slide-*"))]
            self.assertEqual(names, [f"slide-{n:03d}.{suffix}" for n in range(1, 121)])

    def test_pipe_and_path(self):
        """取り込み　検証は、縦線のエスケープと画像のパスを、捏造と取り違えない"""
        table = self.slide.shapes.add_table(3, 1, 0, 0, 1000000, 1000000).table
        for row, text in enumerate(["A|B", "a|b[1]", "&lt;b&gt; [例]"]):
            table.cell(row, 0).text = text
        self.deck.save(self.src)
        self.dst.write_text("| A\\|B |\n| --- |\n| a\\|b[1] |\n| &lt;b&gt; [例] |\n\n![図](out_images/slide1_img1.png)", encoding="utf-8")
        report = verify_md.verify(self.src, self.dst)
        self.assertEqual(report["summary"]["table_cell_coverage"], 1.0)
        self.assertEqual(report["suspicious_md_phrases"], [])

    def test_figure_labels(self):
        """取り込み　検証は、図のラベルの引用符や山括弧を、漏れと取り違えない。書き換われば、漏れとして数える"""
        self.slide.shapes.add_textbox(0, 0, 3000000, 400000).text_frame.text = "手続きの流れ"
        boxes = []
        for i, label in enumerate(['受付 <A> & B', '完了 "OK" [済]']):
            box = self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 1000000, 1000000 + i * 2000000, 2000000, 800000)
            box.text_frame.text = label
            boxes.append(box)
        line = self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
        line.begin_connect(boxes[0], 2)
        line.end_connect(boxes[1], 0)
        md = self.convert("--no-first-slide-as-title")
        self.assertIn("```mermaid", md)
        self.assertIn("&quot;OK&quot;", md)
        self.assertEqual(verify_md.verify(self.src, self.dst)["missing_texts"], [])
        self.dst.write_text(md.replace("&quot;OK&quot;", "&quot;NG&quot;"), encoding="utf-8")
        self.assertEqual([row["text"] for row in verify_md.verify(self.src, self.dst)["missing_texts"]], ['完了 "OK" [済]'])

    def test_control_characters(self):
        """取り込み　向きを変える見えない文字を取り除き、図のラベルの改行を <br/> にする"""
        for code in (0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)):
            self.assertEqual(extract._safe_text(f"前{chr(code)}後"), "前後", hex(code))
        self.assertEqual(extract._safe_text(" 前 後\r\n"), "前 後")
        self.assertEqual(extract._mermaid_escape_label("一\n<二>"), "一<br/>&lt;二&gt;")


class Rendering(Folder):
    def test_preamble_and_input(self):
        """PowerPoint　題名の前の本文を残す。入力・既存の出力・リンクの先に書かない"""
        md, pptx = self.root / "in.md", self.root / "out.pptx"
        source = "前書き\n\n| 項目 |\n| --- |\n| 値 |\n\n# 主題\n\n## 第一章\n\n本文"
        md.write_text(source, encoding="utf-8")
        with patch.object(sys, "argv", ["convert", str(md), str(pptx)]), redirect_stdout(io.StringIO()):
            slides.main()
        shapes = [shape for slide in Presentation(pptx).slides for shape in slide.shapes]
        self.assertTrue(any(s.has_text_frame and "前書き" in s.text for s in shapes))
        self.assertTrue(any(s.has_table and s.table.cell(1, 0).text == "値" for s in shapes))
        original = pptx.read_bytes()
        parent = self.root / "linked"
        for dst in [md, pptx, parent / "out.pptx"]:
            with patch.object(sys, "argv", ["convert", str(md), str(dst)]), redirect_stderr(io.StringIO()):
                with patch.object(Path, "is_symlink", lambda p: p == parent), self.assertRaises(SystemExit):
                    slides.main()
        self.assertEqual(md.read_text(encoding="utf-8"), source)
        self.assertEqual(pptx.read_bytes(), original)
        self.assertFalse(parent.exists())

    def test_png_validation(self):
        """PowerPoint　図の応答は、種類・署名・中身を確かめてから埋め込む。だめならコードで示す"""
        valid = png(size=(8, 8)).getvalue()
        response = MagicMock(status_code=200)
        deck = slides.Deck(aspect="16:9", theme=slides.Theme(), allow_mermaid_upload=True)
        with patch("requests.get", return_value=response), redirect_stderr(io.StringIO()):
            for mime, data in [("image/png-fake", valid), ("image/png", valid[:4]), ("image/png", valid[:35])]:
                response.headers = {"Content-Type": mime}
                response.iter_content.return_value = [data]
                with patch.object(deck, "_render_code") as fallback:
                    page = MagicMock()
                    deck._render_mermaid(page, 0, 0, 10, "graph TD")
                    fallback.assert_called_once()
                    page.shapes.add_picture.assert_not_called()
            response.headers = {"Content-Type": "Image/PNG; charset=utf-8"}
            response.iter_content.return_value = [valid]
            self.assertEqual(slides.fetch_mermaid_png("graph TD"), valid)

    def test_no_upload_by_default(self):
        """PowerPoint　許可が無ければ、図も外部の画像も取りに行かない"""
        deck = slides.Deck(aspect="16:9", theme=slides.Theme())
        with patch("requests.get") as get, redirect_stderr(io.StringIO()):
            with patch.object(deck, "_render_code") as fallback:
                deck._render_mermaid(MagicMock(), 0, 0, 10, "graph TD")
                fallback.assert_called_once()
            self.assertIsNone(deck._load_image_bytes("https://example.invalid/a.png", self.root))
            for host in ("127.0.0.1", "192.168.1.10", "[::1]"):
                self.assertIsNone(deck._load_image_bytes(f"http://{host}/a.png", self.root, allow_remote=True))
            get.assert_not_called()

    def test_body_without_sections(self):
        """PowerPoint　章の無い資料は、題名の次の段落を副題にせず、本文に残す"""
        title, subtitle, body = slides.split_into_slides([
            slides.Block("heading", "主題", level=1),
            slides.Block("paragraph", "段落1"),
            slides.Block("paragraph", "段落2"),
        ])
        self.assertEqual((title, subtitle), ("主題", None))
        self.assertEqual([b.text for b in body[0].blocks], ["段落1", "段落2"])

    def test_long_paragraph(self):
        """PowerPoint　長い段落を、文字を失わずに、収まる大きさへ分ける"""
        text = "長文です。" * 481
        deck = slides.Deck(aspect="16:9", theme=slides.Theme())
        for limit in [100, 2400]:
            chunks = deck._chunk_blocks([slides.Block("paragraph", text)], limit)
            self.assertGreater(len(chunks), 1)
            self.assertEqual("".join(b.text for c in chunks for b in c), text)
            for chunk in chunks:
                self.assertLessEqual(sum(len(b.text) for b in chunk), limit)
                self.assertLessEqual(sum(map(deck._estimate_block_height_in, chunk)), 5.5)

    def test_code_indent(self):
        """PowerPoint　コードの字下げと空行を、詰められない空白（U+00A0）で残す"""
        self.assertEqual(slides._normalize_leading([("t", "\t "), ("t", "a b")]), [("t", "\u00a0" * 5), ("t", "a b")])
        self.assertEqual(slides.NBSP, "\u00a0")

    def test_composition_round_trip(self):
        """PowerPoint　構図を持つテーマを書き出して読み直しても、同じ構図になる"""
        theme = self.root / "theme.json"
        text = {"x": 1.0, "y": 2.4, "w": "sym", "h": 1.8, "color": "primary"}
        theme.write_text(json.dumps({"composition": {"cover": {
            "shapes": [{"x": 0, "y": 7.0, "w": "full", "h": 0.3, "color": "accent"}], "title": text, "subtitle": text}}}), encoding="utf-8")
        first = slides.load_theme(theme)
        theme.write_text(slides.theme_to_json(first), encoding="utf-8")
        self.assertIsNotNone(first.composition.cover)
        self.assertEqual(slides.load_theme(theme).composition, first.composition)

    def test_toc(self):
        """HTML　見出しが題名だけなら目次を作らず、章があれば作る"""
        self.assertFalse(convert.convert_markdown_to_html("# 表紙\n\n本文")[1])
        self.assertIn("章名", convert.convert_markdown_to_html("# 表紙\n\n## 章名")[1])

    def test_only_svg(self):
        """HTML　図の応答は SVG だけを受け入れる。だめなら、図のコードを逃がして残す"""
        response = MagicMock()
        with patch("urllib.request.urlopen", return_value=response):
            data = response.__enter__.return_value
            data.read.return_value = b"<svg/>"
            for mime in ["text/xml", "text/html", "image/svg+xml-fake"]:
                data.headers = {"Content-Type": mime}
                result = convert.fetch_mermaid_svg("A-->B<x>", retries=1)
                self.assertIn("mermaid-error", result)
                self.assertIn("A--&gt;B&lt;x&gt;", result)
            data.headers = {"Content-Type": "image/svg+xml; charset=UTF-8"}
            self.assertEqual(convert.fetch_mermaid_svg("A", retries=1), "<svg/>")

    def test_svg_with_bom(self):
        """HTML　BOM の付いた SVG も、図として埋め込む"""
        with patch.object(convert, "fetch_mermaid_svg", return_value='\ufeff<svg viewBox="0 0 1 1"></svg>'):
            _, figures = convert.process_mermaid_blocks("```mermaid\ngraph TD\n```\n")
        self.assertIn('<div class="mermaid-figure">', "".join(figures.values()))


# コメントのある資料と、PowerPoint の要素（種類・文字）。HTML に出る文字も、これと同じになる。
COMMENTS = [
    ("行1\n<!-- 社内 -->\n行2", [("paragraph", "行1"), ("paragraph", "行2")]),
    ("行1 <!-- 社内\n社内 --> 続き", [("paragraph", "行1 続き")]),
    ("前<!--社内-->後", [("paragraph", "前後")]),
    ("<!-- 社内\n\n# 社内\n\n```\n社内\n```\n-->\n\n行", [("paragraph", "行")]),
    ("## 節 <!-- 社内 -->", [("heading", "節")]),
    ("## <!-- 社内 -->\n\n行", [("heading", ""), ("paragraph", "行")]),
    # 一覧と表は、間のコメントの行で分かれない。分かれると、番号が 1 に戻る。
    ("1. あ\n<!-- 社内 -->\n    <!-- 社内 -->\n2. い <!-- 社内 -->\n3. <!-- 社内 -->", [("ol", "あ"), ("ol", "い")]),
    ("- あ\n\n    <!--\n    社内\n\n    社内\n    -->\n\n行", [("ul", "あ"), ("paragraph", "行")]),
    # 折り返した行の字下げは、項目の深さに関わらない。続く段落と入れ子の項目は、コードではない。
    ("- 長い項目\n  折り返し\n\n    段落 <!-- 社内 -->", [("ul", "長い項目"), ("paragraph", "折り返し"), ("paragraph", "段落")]),
    ("1. 長い項目\n折り返し\n\n    - 入れ子 <!-- 社内 -->", [("ol", "長い項目"), ("paragraph", "折り返し"), ("ul", "入れ子")]),
    ("- 親\n    - 子\n      折り返し\n\n        段落 <!-- 社内 -->\n\n            <!-- 残す -->", [("ul", "親"), ("ul", "子"), ("paragraph", "折り返し"), ("paragraph", "段落"), ("paragraph", "<!-- 残す -->")]),
    # 項目の中の段落かコードかの数え方が、python-markdown と CommonMark で違うときは、コードとみなさない。
    ("1. 項目\n\n   段落\n\n    次の段落 <!-- 社内 -->", [("ol", "項目"), ("paragraph", "段落"), ("paragraph", "次の段落")]),
    ("- 項目\n\n  段落\n\n      <!-- 残す -->", [("ul", "項目"), ("paragraph", "段落"), ("paragraph", "<!-- 残す -->")]),
    # 見出しは、すぐ上の一覧を終わらせる。
    ("- 項目\n## 節\n\n    <!-- 残す -->", [("ul", "項目"), ("heading", "節"), ("paragraph", "<!-- 残す -->")]),
    # 2 つ目のコメントも、行の頭のコメントとして扱う。
    ("<!-- 社内 --> <!-- 社内\n\n社内 -->\n\n行", [("paragraph", "行")]),
    # 空のコメント。次の --> まで続かない。
    ("<!-->\n\n行 1\n\n<!--->\n\n行 2 <!--> 続き\n\n<!---->", [("paragraph", "行 1"), ("paragraph", "行 2 続き")]),
    ("| あ | い |\n|---|---|\n| う <!-- 社内 | 社内 --> | え |\n<!-- 社内 -->\n| お | か |", [("table", "あ い う え お か")]),
    ("<!--\n```mermaid\ngraph TD\n```\n-->\n\n行", [("paragraph", "行")]),
    # コードの中のものと、閉じていないものは、文字として残す。
    ("```html\n<p>\n\n<!-- 残す -->\n```\n\n<!-- 社内 -->", [("code", "<p>\n\n<!-- 残す -->")]),
    ("~~~\nあ\n\n<!-- 残す -->\n~~~\n<!-- 社内 -->", [("paragraph", "~~~ あ"), ("paragraph", "<!-- 残す --> ~~~")]),
    ("`<!-- 残す -->` と <!-- 社内 -->", [("paragraph", "`<!-- 残す -->` と")]),
    ("行\n\n    <!-- 残す -->", [("paragraph", "行"), ("paragraph", "<!-- 残す -->")]),
    ("- あ\n\n        <!-- 残す -->", [("ul", "あ"), ("paragraph", "<!-- 残す -->")]),
    ("行 <!-- 残す\n\n次の段落\n\n<!-- 社内 -->", [("paragraph", "行 <!-- 残す"), ("paragraph", "次の段落")]),
    ("<!-- 残す", [("paragraph", "<!-- 残す")]),
    ("## <!-- 残す\n\n行\n\n<!-- 社内 -->", [("heading", "<!-- 残す"), ("paragraph", "行")]),
    # 閉じていないフェンスの後ろも、コメントは出さない。
    ("```\n<!-- 社内 -->\n行", [("code", "\n行")]),
]


def visible(text, drop=True):
    """HTML に変換したときに見える文字。drop=False なら、python-markdown だけに任せたとき。"""
    body = convert.convert_markdown_to_html(convert.replace_comments(text, "<!-- -->", "") if drop else text)[0]
    return html.unescape(re.sub(r"<[^>]*>", "", convert.strip_html_comments(body)))


def on_slides(text):
    """PowerPoint に変換したときに見える文字。"""
    return "\n".join(" ".join([b.text, *(cell for row in b.rows for cell in row if isinstance(cell, str))]) for b in slides.parse_markdown(text))


# 「残す」はコードの中のコメントで、「社内」は出してはいけないメモ。コードかどうかは、python-markdown と CommonMark の実物で確かめた。
READERS = [
    # 字下げのコードの中では、空行の後の字下げも、一覧や見出しに見える行も、コードの続き。
    "    <body>\n\n      <!-- 残す -->\n    </body>",
    "    - 項目\n\n      <!-- 残す -->",
    "    - name: build\n\n      run: |\n        echo \"<!-- 残す -->\"",
    "- 項目\n\n        <body>\n\n          <!-- 残す -->",
    "- 項目\n\n段落\n\n    <!-- 残す -->",
    "- 項目\n        - 続き\n\n        <!-- 残す -->",
    "段落\n- 項目\n\n      <!-- 残す -->",
    "1) 項目\n\n       <!-- 残す -->",
    "段落\n\n\t<!-- 残す -->",
    "* * *\n\n    <!-- 残す -->",
    "節\n---\n    <!-- 残す -->",
    "- 項目\n\n<!-- 社内 -->\n\n    <!-- 残す -->",
    # 柵の中の一覧は、後ろの字下げに関わらない。柵は、項目の 1 行目と引用の中にもある。
    "```yaml\n- a: 1\n```\n\n    <!-- 残す -->",
    "- 項目\n\n```\nコード\n```\n\n    <!-- 残す -->",
    "```\nコード\n```\n    <!-- 残す -->",
    "- ```html\n    <!-- 残す -->\n    ```\n- 項目 <!-- 社内 -->",
    "- ```html\n- 項目 <!-- 社内 -->\n```",
    "```\nコード\n  ```\n段落 <!-- 社内 -->\n```",
    "> 説明 <!-- 社内 -->\n>\n> ```html\n> <!-- 残す -->\n> ```",
    "> 説明 <!-- 社内 -->\n>\n>     <!-- 残す -->",
    "> - 項目\n>\n>     段落 <!-- 社内 -->\n>\n>         <!-- 残す -->",
    "> - 項目\n\n    <!-- 残す -->",
    "> - 項目\n続き\n>\n>     段落 <!-- 社内 -->",
    "> 1. 項目\n    ## 続き\n>       段落 <!-- 社内 -->",
    ">\n1. 項目\n>     段落 <!-- 社内 -->",
    "> 項目\n## 節\n>     <!-- 残す -->",
    "> 引用\n\n段落\n> 1. 項目\n>\n>        段落 <!-- 社内 -->",
    # 数え方が違う所。片方だけがコードとみなす。
    "- 項目\n\n    段落\n## 節\n\n    段落 <!-- 社内 -->",
    "- 項目\n\n  段落\n\n    - 入れ子 <!-- 社内 -->",
    "- 項目\n続き\n\n  段落\n\n    段落 <!-- 社内 -->",
    "- 項目\n\n    - 子\n- 次の項目\n\n        段落 <!-- 社内 -->",
    "- - 項目\n\n        段落 <!-- 社内 -->",
    "-    項目\n\n        段落 <!-- 社内 -->",
    "1) 項目\n\n    段落 <!-- 社内 -->",
    "1. 項目\n    1. 入れ子\n- 項目\n\n        段落 <!-- 社内 -->",
    "<div>\n\n    <!-- 社内 -->\n    <p>文</p>\n\n</div>",
    "<div>\n文\n\n    <!-- 社内 -->\n\n</div>",
    "<div>\n\n<!-- 社内 -->\n\n    <!-- 社内 -->\n\n</div>",
    # どちらもコードとみなすが、項目の続きのつもりかもしれない字下げと、コメントのすぐ下の字下げ。メモを出さない側にする。
    "1. 項目\n<!-- 社内 -->\n\n    段落 <!-- 社内 -->",
    "1. 項目\n```\nコード\n```\n\n    段落 <!-- 社内 -->",
    "- 項目\n<!-- 社内 -->\n    <!-- 社内 -->\n    <!-- 社内 -->\n- 項目",
    "<!-- 社内 -->\n    <!-- 社内 -->",
    "<!-- 社内 -->\n1. 項目\n\n       段落 <!-- 社内 -->",
    "- 項目\n   <!-- 社内 -->\n\n    段落 <!-- 社内 -->",
    # コメントの中の行は、項目の深さを変えない。
    "- 項目\n\n    <!--\n社内\n\n社内\n    -->\n\n    段落 <!-- 社内 -->",
    "<!-- 社内\n\n    社内 --> <!-- 社内 -->",
    # 別の項目・見出し・引用・表の行の逆引用符は、組にならない。段落の中では、行をまたいで組になる。
    "- 記号 ` を使う <!-- 社内 -->\n- もう 1 つの ` も使う",
    "1. 記号 ` を使う <!-- 社内 -->\n2. もう 1 つの ` も使う",
    "記号 ` を使う <!-- 社内 -->\n## もう 1 つの `",
    "## 記号 `\nもう 1 つ <!-- 社内 --> の `",
    "記号 ` を使う <!-- 社内 -->\n> もう 1 つの `",
    "記号 ` を使う\n<!-- 社内 -->\nもう 1 つの `",
    "記号 ` を使う <!-- 社内 -->\n---\nもう 1 つの `",
    "記号 ` を使う <!-- 社内 -->\n***\nもう 1 つの `",
    "記号 ` を使う <!-- 社内 -->\n~~~\nコード\n~~~\nもう 1 つの `",
    "記号 ` を使う <!-- 社内 -->\n| ` | う |\n|---|---|\n| え | お |",
    "| あ | い |\n|---|---|\n| 記号 ` <!-- 社内 --> | う |\n| ` | え |",
    "段落の `コード\nの続き <!-- 残す -->` <!-- 社内 -->",
]


class Comments(unittest.TestCase):
    def test_both_outputs(self):
        """コメント　コードの外のものだけが、PowerPoint にも HTML にも出ない。前後の要素のつながりは変わらない"""
        words = lambda text: re.findall(r"\w+", text)
        for source, expected in COMMENTS:
            with self.subTest(source):
                found = []
                for block in slides.parse_markdown(source):
                    if block.kind == "table":
                        found.append(("table", " ".join(cell for row in block.rows for cell in row)))
                    elif block.rows:
                        found += [(block.kind, text) for _, text in block.rows]
                    else:
                        found.append((block.kind, block.text))
                self.assertEqual(found, expected)
                if "| お |" not in source:  # HTML では、コメントの行の後ろが表から外れる。
                    self.assertEqual(words(visible(source)), words(" ".join(text for _, text in expected)))
        self.assertEqual([len(b.rows) for b in slides.parse_markdown(COMMENTS[6][0])], [2])
        # 題名がコメントだけなら表紙を作らず、続く段落を本文に残す。
        title, subtitle, sections = slides.split_into_slides(slides.parse_markdown("# <!-- 社内 -->\n\n概要\n\n## 節\n\n本文"))
        self.assertEqual((title, subtitle), (None, None))
        self.assertEqual([(s.title, [b.text for b in s.blocks if b.text]) for s in sections], [(None, ["概要"]), ("節", ["本文"])])

    def test_readers(self):
        """コメント　字下げと逆引用符のどこまでがコードかは、python-markdown と CommonMark の両方に合わせる"""
        for source in READERS:
            for where, text in (("PowerPoint", on_slides(source)), ("HTML", visible(source))):
                with self.subTest((where, source)):
                    self.assertEqual("残す" in text, "残す" in source)
                    self.assertNotIn("社内", text)

    def test_random(self):
        """コメント　無作為の資料でも、python-markdown が隠すメモは、PowerPoint にも HTML にも出ない"""
        notes = lambda text: set(re.findall(r"語\d+", text))
        rnd = random.Random(1)
        kept = 0
        for _ in range(500):
            lines = []
            for n in range(rnd.randint(2, 9)):
                indent, mark = " " * rnd.choice([0, 0, 0, 1, 2, 3, 4, 4, 6, 8, 8, 12]), rnd.choice(["", "", "", "- ", "* ", "-   ", "1. ", "10. ", "1) ", "- - ", "## "])
                lines += [f"{indent}{mark}文 <!-- 語{n} -->"] + [""] * rnd.randint(0, 1)
            source = "\n".join(lines)
            with self.subTest(source):
                code = notes(visible(source, drop=False))
                self.assertLessEqual(notes(on_slides(source)), code)
                self.assertLessEqual(notes(visible(source)), code)
                kept += len(notes(on_slides(source)))
        self.assertGreater(kept, 200)

    def test_line_end(self):
        """コメント　行の終わりのコメントを除いても、その前の空白は改行の印にならない。書いた人の改行は残す"""
        for source, expected in [
            ("文  <!-- 社内 -->\n次", "文\n次"),
            ("文 <!-- 社内 --> <!-- 社内 -->\n次", "文\n次"),
            ("文 <!-- 社内 --> \n次", "文 \n次"),
            ("文  <!-- 社内\n社内 -->\n次", "文\n次"),
            ("文 <!-- 社内 -->  \n次", "文  \n次"),
            ("文  \n<!-- 社内 -->\n次", "文  \n<!-- -->\n次"),
            ("- <!-- 社内 --> 文 <!-- 社内 --> 続き", "- <!-- --> 文  続き"),
        ]:
            with self.subTest(source):
                self.assertEqual(convert.replace_comments(source, "<!-- -->", ""), expected)

    def test_check_items(self):
        """確認項目　文字が無くても、PowerPoint では箱の記号になる"""
        block = slides.parse_markdown("- [x] 済み <!-- 社内 -->\n- [ ] <!-- 社内 -->\n- [ ]\n- [X]　済み")[0]
        self.assertEqual([slides.strip_inline_markdown(text).strip() for _, text in block.rows], ["☑ 済み", "☐", "☐", "☑ 済み"])

    def test_fence_in_item(self):
        """コメント　一覧の項目の中の柵は、空行を挟んでもコードとして残す。閉じ忘れた柵は、後ろの柵と組にしない"""
        for mark in ("- ", "1. "):
            for deep in ("  ", "   ", "    ", "\t"):
                for fence in ("```", "~~~"):
                    with self.subTest((mark, deep, fence)):
                        item = f"{mark}項目\n\n{deep}{fence}html\n{deep}<p>\n\n{deep}<!-- 残す -->\n{deep}{fence}"
                        self.assertIn("<!-- 残す -->", on_slides(f"{item}\n\n本文 <!-- 社内 -->"))
                        self.assertNotIn("社内", on_slides(f"{item}\n\n本文 <!-- 社内 -->"))
                        opened = item[:item.rindex("\n")]
                        self.assertNotIn("社内", on_slides(f"{opened}\n\n本文 <!-- 社内 -->\n\n{fence}\n別のコード\n{fence}"))

    def test_time(self):
        """コメント　調べる時間とメモリは、資料の大きさに見合う。大きな画像を埋め込んだ段落に、閉じない逆引用符があってもよい"""
        part = "本文 <!-- 社内 --> と ` 記号\n\n- 項目\n\n    <!-- 社内 -->\n\n    <!-- 開いたまま\n\n"
        begin = time.perf_counter()
        slides.drop_comments(part * 10_000)
        self.assertLess(time.perf_counter() - begin, 10)
        picture = "本文 ` と ![絵](data:image/png;base64," + "Ab9+/" * 400_000 + ") <!-- 社内 -->"
        tracemalloc.start()
        try:
            convert.replace_comments(picture, "")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8 * len(picture))

    def test_table_cells(self):
        """表　セルの分け方と文字が、PowerPoint と HTML で同じ。逃がした縦棒と、コードの中の縦棒では分けない"""
        rows = ["| a\\|b | x |", "| `a|b` | x |", "| ``a`|b`` | x |", "| `a\\|b` | x |", "| a | b\\| |", "| a | b\\|", "a\\|b | x", "| a \\` b | c \\` d |", "|  | x |", "| \\| | \\|\\| |"]
        page = convert.convert_markdown_to_html("| 見出し 1 | 見出し 2 |\n|---|---|\n" + "\n".join(rows))[0]
        cells = [html.unescape(re.sub(r"<[^>]*>", "", cell)).strip() for cell in re.findall(r"<td>(.*?)</td>", page)]
        plain = lambda cell: slides.strip_inline_markdown(cell).replace("`", "").replace("\\ ", " ")
        for i, row in enumerate(rows):
            with self.subTest(row):
                found = slides._split_table_row(row)
                self.assertEqual(len(found), 2)
                self.assertEqual([plain(cell) for cell in found], [cell.replace("`", "") for cell in cells[i * 2:i * 2 + 2]])
        self.assertEqual(slides._split_table_row("| a\\\\|b |"), ["a\\\\", "b"])
        self.assertEqual(slides._split_table_row("|"), [""])


class Html(Folder):
    def test_embedded_font(self):
        """CSS　数 MB のフォントを埋め込んでも、縮小に使うメモリは入力の数倍に収まり、値は変わらない"""
        data = "Ab9+/" * 800_000
        for before, value, after in [
            ("@font-face{src:", f'url("data:font/woff2;base64,{data}")', "}"),
            ("@font-face{src:", f"url(data:font/woff2;base64,{data})", "}"),
            ("a::after{content:", f"'{data}'", "}"),
            (".", data.replace("+", "-").replace("/", "_"), "{color:red}"),
        ]:
            source = f"{before}{value}{after}"
            tracemalloc.start()
            try:
                small = convert.minify_css(f"/* 説明 */\n{source}\n")
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            self.assertTrue(small == source, f"{before}{value[:30]} の値が変わった")
            self.assertLess(peak, 8 * len(source), before)

    def test_recheck_before_writing(self):
        """HTML　変換の途中で作業フォルダのファイルが追跡されたら、書かずに 2 で止まる"""
        task = self.root / ".agent/.local/work/20261213_01_確認"
        task.mkdir(parents=True)
        source, output = task / "資料.md", task / "資料.html"
        source.write_text("# 題\n", encoding="utf-8")
        git = ["git", "-C", str(self.root)]
        subprocess.run([*git, "init", "-q"], check=True)

        def track(*parts):
            subprocess.run([*git, "add", "-f", "--", str(source)], check=True, stderr=subprocess.DEVNULL)
            return "書かれないはずの内容"

        errors = io.StringIO()
        with patch.object(convert, "build_html", side_effect=track), patch.object(sys, "argv", ["convert.py", str(source), str(output)]):
            with redirect_stdout(io.StringIO()), redirect_stderr(errors), self.assertRaises(SystemExit) as stopped:
                convert.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("Tracked files", errors.getvalue())
        self.assertFalse(output.exists())

    def test_js_names(self):
        """HTML　JS の機能は、置き場の直下のファイル名だけを受け付ける"""
        for name in ("a.js", "sub/b.js"):
            path = self.root / "js" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"load('{name}')", encoding="utf-8")
        (self.root / "c.js").write_text("load('c.js')", encoding="utf-8")
        errors = io.StringIO()
        with redirect_stderr(errors):
            joined = convert.combine_js_assets(self.root / "js", ["sub/b.js", "sub\\b.js", "../c.js", "..", "無い.js", "a.js"])
        self.assertEqual(joined, "/* --- a.js --- */\nload('a.js')")
        self.assertEqual(errors.getvalue().count("Warning:"), 5)

    def test_image_outside(self):
        """HTML　絶対パスとネットワークの画像は、ファイルに触れずに、書かれたまま残す"""
        inside = self.root / "印.png"
        inside.write_bytes(png().getvalue())
        self.assertTrue(convert.embed_image("印.png", self.root).startswith("data:image/png;base64,"))
        with patch.object(convert.Path, "exists", side_effect=AssertionError("ファイルに触れた")):
            for src in [str(inside), inside.as_posix(), "//server.invalid/share/a.png", "\\\\server.invalid\\share\\a.png", "/etc/a.png", "C:a.png"]:
                self.assertEqual(convert.embed_image(src, self.root), src)


class Pdf(Folder):
    def test_programs_of_the_opened_project(self):
        """PDF　開いたプロジェクトに置かれたプログラムを、名前だけで起こさない設定にしてから、ブラウザの部品を始める"""
        seen = []

        def start(_):
            seen.append(os.environ.get("NoDefaultCurrentDirectoryInExePath"))
            raise RuntimeError("始める所まで")

        api = MagicMock()
        api.sync_playwright.return_value.__enter__ = start
        with patch.dict(sys.modules, {"playwright": MagicMock(), "playwright.sync_api": api}), patch.dict(os.environ):
            os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
            with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "始める所まで"):
                convert_pdf.render_pdf(self.root / "a.html", self.root / "a.pdf", paper_format="A4", landscape=False, margin={}, print_background=True)
        self.assertEqual(seen, ["1"])


class Report(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.failed = None

    def add(self, test, result, detail=""):
        self.rows.append({"name": test.shortDescription() or test.id(), "result": result, "detail": detail})

    def addSuccess(self, test):
        self.add(test, "pass")

    def addSkip(self, test, reason):
        self.add(test, "skip", reason)

    def addFailure(self, test, err):
        self.add(test, "fail", self._exc_info_to_string(err, test))

    addError = addFailure

    def addSubTest(self, test, subtest, err):
        # 小分けの検査で落ちたら、1 件目を、その試験の結果として出す。
        if err and self.failed is not test:
            self.failed = test
            self.addFailure(test, err)


if __name__ == "__main__":
    report = Report()
    unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]).run(report)
    print(json.dumps(report.rows, ensure_ascii=False))
