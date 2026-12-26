"""配布物の Python の部品の試験。上限や通信を差し替えるので、Python の中で動かす。

使い方: python -I -B unit.py <配布物の scripts/>
1 件ごとの名前と結果を、JSON の並びで標準出力に出す。../convert-doc.test.mjs が読む。
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from pptx import Presentation
from pptx.util import Pt

SCRIPTS = Path(sys.argv[1])
for name in ("convert-html", "convert-pptx", "convert-from-pptx"):
    sys.path.insert(0, str(SCRIPTS / name))
import convert
import convert_from_pptx as extract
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
        table = self.slide.shapes.add_table(1, 1, 0, 0, 1000000, 1000000).table
        table.cell(0, 0).text = "A|B"
        self.deck.save(self.src)
        self.dst.write_text("| A\\|B |\n| --- |\n\n![図](out_images/slide1_img1.png)", encoding="utf-8")
        report = verify_md.verify(self.src, self.dst)
        self.assertEqual(report["summary"]["table_cell_coverage"], 1.0)
        self.assertEqual(report["suspicious_md_phrases"], [])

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


class Report(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []

    def add(self, test, result, detail=""):
        self.rows.append({"name": test.shortDescription() or test.id(), "result": result, "detail": detail})

    def addSuccess(self, test):
        self.add(test, "pass")

    def addSkip(self, test, reason):
        self.add(test, "skip", reason)

    def addFailure(self, test, err):
        self.add(test, "fail", self._exc_info_to_string(err, test))

    addError = addFailure


if __name__ == "__main__":
    report = Report()
    unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]).run(report)
    print(json.dumps(report.rows, ensure_ascii=False))
