"""Offline regression tests for convert-doc with its workspace/.venv."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import tempfile
import io
from contextlib import redirect_stderr, redirect_stdout
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from pptx import Presentation
from PIL import Image

scripts = Path(__file__).resolve().parents[2] / "plugins/convert-doc/references/scripts"
for directory in ("convert-html", "convert-pptx", "convert-from-pptx"):
    sys.path.insert(0, str(scripts / directory))
import convert
import convert_pptx as slides
import verify_md


class Rendering(unittest.TestCase):
    def test_preserve_preamble_and_protect_input(self):
        with tempfile.TemporaryDirectory() as folder:
            md, pptx = Path(folder) / "in.md", Path(folder) / "out.pptx"
            source = "前書き\n\n| 項目 |\n| --- |\n| 値 |\n\n# 主題\n\n## 第一章\n\n本文"
            md.write_text(source, encoding="utf-8")
            with patch.object(sys, "argv", ["convert", str(md), str(pptx)]), redirect_stdout(io.StringIO()):
                slides.main()
            deck = Presentation(pptx)
            shapes = [shape for slide in deck.slides for shape in slide.shapes]
            self.assertTrue(any(s.has_text_frame and "前書き" in s.text for s in shapes))
            self.assertTrue(any(s.has_table and s.table.cell(1, 0).text == "値" for s in shapes))
            original = pptx.read_bytes()
            parent = Path(folder) / "linked"
            for dst in [md, pptx, parent / "out.pptx"]:
                with patch.object(sys, "argv", ["convert", str(md), str(dst)]), redirect_stderr(io.StringIO()):
                    with patch.object(Path, "is_symlink", lambda p: p == parent), self.assertRaises(SystemExit):
                        slides.main()
            self.assertEqual(md.read_text(encoding="utf-8"), source)
            self.assertEqual(pptx.read_bytes(), original)
            self.assertFalse(parent.exists())

    def test_png_validation_and_code_fallback(self):
        png = io.BytesIO()
        Image.new("RGB", (8, 8)).save(png, "PNG")
        valid = png.getvalue()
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

    def test_body_without_sections(self):
        title, subtitle, body = slides.split_into_slides([
            slides.Block("heading", "主題", level=1),
            slides.Block("paragraph", "段落1"),
            slides.Block("paragraph", "段落2"),
        ])
        self.assertEqual((title, subtitle), ("主題", None))
        self.assertEqual([b.text for b in body[0].blocks], ["段落1", "段落2"])

    def test_long_paragraph(self):
        text = "長文です。" * 481
        deck = slides.Deck(aspect="16:9", theme=slides.Theme())
        for limit in [100, 2400]:
            chunks = deck._chunk_blocks([slides.Block("paragraph", text)], limit)
            self.assertGreater(len(chunks), 1)
            self.assertEqual("".join(b.text for c in chunks for b in c), text)
            for chunk in chunks:
                self.assertLessEqual(sum(len(b.text) for b in chunk), limit)
                self.assertLessEqual(sum(map(deck._estimate_block_height_in, chunk)), 5.5)

    def test_toc(self):
        self.assertFalse(convert.convert_markdown_to_html("# 表紙\n\n本文")[1])
        self.assertIn("章名", convert.convert_markdown_to_html("# 表紙\n\n## 章名")[1])

    def test_only_svg_mime(self):
        response = MagicMock()
        with patch("urllib.request.urlopen", return_value=response):
            data = response.__enter__.return_value
            data.read.return_value = b"<svg/>"
            for mime in ["text/xml", "text/html", "image/svg+xml-fake"]:
                data.headers = {"Content-Type": mime}
                self.assertIn("mermaid-error", convert.fetch_mermaid_svg("A", retries=1))
            data.headers = {"Content-Type": "image/svg+xml; charset=UTF-8"}
            self.assertEqual(convert.fetch_mermaid_svg("A", retries=1), "<svg/>")

    def test_coverage_pipe_and_path(self):
        with tempfile.TemporaryDirectory() as folder:
            src, md = Path(folder) / "source.pptx", Path(folder) / "out.md"
            p = Presentation()
            s = p.slides.add_slide(p.slide_layouts[6])
            t = s.shapes.add_table(1, 1, 0, 0, 1000000, 1000000).table
            t.cell(0, 0).text = "A|B"
            p.save(src)
            md.write_text("| A\\|B |\n| --- |\n\n![図](out_images/slide1_img1.png)", encoding="utf-8")
            report = verify_md.verify(src, md)
            self.assertEqual(report["summary"]["table_cell_coverage"], 1.0)
            self.assertEqual(report["suspicious_md_phrases"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
