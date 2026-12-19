"""Numeric captions are content, not sequence numbers."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import importlib.util
import unittest
import tempfile
import io
from contextlib import redirect_stderr
from unittest.mock import patch
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "plugins/meeting-minutes/skills/transcript-converter/references/scripts/convert/convert_transcript.py"
SPEC = importlib.util.spec_from_file_location("offline_transcript", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SubtitleTests(unittest.TestCase):
    def test_empty_input_stops_before_output(self):
        for ext, value in [('.txt', ' \n\t'), ('.vtt', 'WEBVTT\n\n'),
                           ('.srt', '1\n00:00:01,000 --> 00:00:02,000\n')]:
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / ("fixture" + ext)
                source.write_text(value, encoding='utf-8')
                output = Path(tmp) / "workspace"
                args = ["convert_transcript.py", "--input", str(source), "--output", str(output)]
                log = io.StringIO()
                with patch.object(sys, "argv", args), redirect_stderr(log), self.assertRaises(SystemExit) as failed:
                    MODULE.main()
                self.assertEqual(failed.exception.code, 1)
                self.assertIn("empty transcript", log.getvalue())
                self.assertFalse(output.exists())

    def test_numeric_content(self):
        for ext in [".vtt", ".srt"]:
            with self.subTest(ext=ext):
                source = (
                    "1\n00:00:00.000 --> 00:00:01.000\n0123\n\n"
                    "2\n00:00:01.000 --> 00:00:02.000\n合計\n2048\n件\n"
                )
                source = "WEBVTT\n\n" + source if ext == ".vtt" else source.replace(".", ",")
                fmt, parsed = MODULE.parse_transcript(source, ext)
                self.assertEqual(fmt, ext[1:])
                self.assertEqual([item["text"] for item in parsed], ["0123", "合計 2048 件"])
                self.assertIn("0123", MODULE.build_transcript_txt(parsed))


if __name__ == "__main__":
    unittest.main()
