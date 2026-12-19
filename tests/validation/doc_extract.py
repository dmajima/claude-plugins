"""Run in convert-doc's workspace/.venv with python -I -B doc_extract.py."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pptx import Presentation
from pptx.util import Pt

ROOT = Path(__file__).resolve().parents[2] / "plugins/convert-doc/references/scripts/convert-from-pptx"
sys.path.insert(0, str(ROOT))
import convert_from_pptx as extract
import verify_md


class Extraction(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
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

    def test_shape_limit_all_formats(self):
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

    def test_hidden_filter_matches_extraction(self):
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

    def test_hidden_template_text_in_both_exports(self):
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
        for filename, flag in (("metadata.json", "--per-slide-json"),
                               ("metadata.json/full.json", "--per-slide-json"),
                               ("slide-01.json/data.json", "--per-slide-json"),
                               ("slide-01.json", "--per-slide-json"),
                               ("slide-01.txt", "--compact-view")):
            error = self.convert("--force", "--structured-json", "slides/" + filename, flag, "slides", code=1)
            self.assertIn("Conflicting", error)
            self.assertFalse((self.root / "slides").exists())
            self.assertFalse(self.dst.exists())

    def test_hidden_numeric_form(self):
        self.slide.element.set("show", "0")
        self.slide.shapes.add_textbox(0, 0, 1000000, 500000).text = "非公開の数値指定"
        self.blank().shapes.add_textbox(0, 0, 1000000, 500000).text = "公表"
        self.assertNotIn("非公開の数値指定", self.convert())
        self.assertEqual(verify_md.verify(self.src, self.dst)["summary"]["text_total"], 1)

    def test_protected_outputs_and_reverification(self):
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

    def test_missing_duplicate_and_broken_image_references(self):
        for color in ("red", "blue"):
            png = io.BytesIO()
            Image.new("RGB", (10, 10), color).save(png, "PNG")
            self.slide.shapes.add_picture(png, 0, 0)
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

    def test_image_threshold_with_distinct_local_files(self):
        for color in ("red", "blue", "green", "purple"):
            png = io.BytesIO()
            Image.new("RGB", (10, 10), color).save(png, "PNG")
            self.slide.shapes.add_picture(png, 0, 0)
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

    def test_depth_limit_all_formats(self):
        shapes = self.slide.shapes
        for _ in range(21):
            shapes = shapes.add_group_shape().shapes
        for flags in [(), ("--per-slide-json", "slides", "--json-only")]:
            self.assertIn("MAX_GROUP_DEPTH", self.convert(*flags, code=1))

    def test_section_number_not_title(self):
        self.slide.slide_layout.name = "Section"
        for text, top, size in [("3", 300000, 72), ("設計フェーズ", 2700000, 44), ("2026 年 Q2 開始", 4700000, 18)]:
            box = self.slide.shapes.add_textbox(0, top, 5000000, 800000)
            box.text = text
            box.text_frame.paragraphs[0].runs[0].font.size = Pt(size)
        self.assertEqual(self.convert().strip(), "# 設計フェーズ\n\n2026 年 Q2 開始")

    def test_merged_cells(self):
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

    def test_image_folder_delimiters(self):
        self.dst = self.root / "提案 (改訂)#50%.md"
        png = io.BytesIO()
        Image.new("RGB", (10, 10)).save(png, "PNG")
        self.slide.shapes.add_picture(png, 0, 0)
        self.assertIn("提案%20%28改訂%29%2350%25_images/", self.convert())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(verify_md.main([str(self.src), str(self.dst)]), 0)

    def test_image_reused_across_formats(self):
        png = io.BytesIO()
        Image.new("RGB", (10, 10)).save(png, "PNG")
        self.slide.shapes.add_picture(png, 0, 0)
        with patch.object(extract, "MAX_IMAGE_COUNT_PER_PPTX", 1):
            md = self.convert("--structured-json", "data.json", "--per-slide-json", "slides",
                              "--compact-view", "views")
        self.assertIn("slide1_img1.png", md)
        self.assertEqual(len(list(self.root.rglob("*.png"))), 1)
        data = json.loads((self.root / "slides/slide-01.json").read_text(encoding="utf-8"))
        self.assertIn(data["shapes"][0]["image"]["markdown_link"], md)

    def test_three_digit_filenames(self):
        for _ in range(119):
            self.blank()
        self.convert("--per-slide-json", "slides", "--compact-view", "views", "--json-only")
        for directory, suffix in [("slides", "json"), ("views", "txt")]:
            names = [p.name for p in sorted((self.root / directory).glob("slide-*"))]
            self.assertEqual(names, [f"slide-{n:03d}.{suffix}" for n in range(1, 121)])

    def test_reject_link_before_resolution(self):
        target = self.root / "target.md"
        target.write_text("original", encoding="utf-8")
        try:
            self.dst.symlink_to(target)
        except OSError:
            self.skipTest("Host prohibits symbolic links")
        for flags in [(), ("--force",), ("--force", "--workspace-root", str(self.root))]:
            self.assertIn("Refusing to write through symlink", self.convert(*flags, code=1))
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
        target.unlink()
        self.assertIn("Refusing to write through symlink", self.convert("--force", code=1))
        self.assertFalse(target.exists())

    def test_link_check_when_target_does_not_exist(self):
        # Also exercise the decision on hosts where creating an actual symlink is prohibited.
        with patch.object(Path, "is_symlink", lambda p: p == self.dst):
            for flags in [(), ("--force",), ("--workspace-root", str(self.root), "--force")]:
                self.assertIn("Refusing to write through symlink", self.convert(*flags, code=1))
                self.assertFalse(self.dst.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
