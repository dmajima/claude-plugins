# core/jsonio と core/schema の試験（5.1 の約束・0.2 の名前の形・形の検査器）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, schema  # noqa: E402


class Canonical(unittest.TestCase):
    def test_canonical_form(self):
        self.assertEqual(jsonio.canonical({"b": 1, "a": "日本"}), '{"a":"日本","b":1}')
        self.assertEqual(jsonio.jsonl_line({"a": 1}), b'{"a":1}\n')
        self.assertEqual(jsonio.sha256_obj({"a": 1}), jsonio.sha256_hex(b'{"a":1}'))
        with self.assertRaises(ValueError):
            jsonio.canonical({"x": float("nan")})

    def test_strict_loads(self):
        cases = [
            ('{"a":1,"a":2}', "重複"),
            ('{"a":NaN}', "NaN"),
            ('{"a":Infinity}', "Infinity"),
            ("\ufeff{}", "BOM"),
            (b"\xff\xfe{}", "UTF-8 でない"),
            ("{", "壊れた"),
        ]
        for text, label in cases:
            with self.subTest(label=label):
                with self.assertRaises(jsonio.JsonError):
                    jsonio.loads(text)
        self.assertEqual(jsonio.loads(b'{"a":[1,2]}'), {"a": [1, 2]})

    def test_int_digits_limit_on_every_version(self):
        # 4300 桁（符号を除く）までの整数は読み、超えたら JsonError（3.9.13 までの Python は上限が無く、変換が桁数の 2 乗の時間）
        self.assertEqual(jsonio.MAX_INT_DIGITS, 4300)
        self.assertEqual(jsonio.loads("9" * 4300), int("9" * 4300))
        self.assertEqual(jsonio.loads('{"a":-' + "9" * 4300 + "}"), {"a": -int("9" * 4300)})
        self.assertEqual(jsonio.loads("[0,-0,12]"), [0, 0, 12])
        for text in ("9" * 4301, "-" + "9" * 4301, '{"a":[1,' + "9" * 4301 + "]}", "1" * 100000):
            with self.subTest(length=len(text)):
                with self.assertRaises(jsonio.JsonError) as caught:
                    jsonio.loads(text)
                self.assertIn("桁数", str(caught.exception))
        # 小数は整数の上限に掛けない（float の読み方は版で同じ）
        self.assertEqual(jsonio.loads("0." + "1" * 5000), float("0." + "1" * 5000))
        self.assertEqual(jsonio.parse_int("-12"), -12)

    def test_deep_nesting_is_json_error(self):
        # 入れ子が深すぎる JSON は RecursionError でなく JsonError（呼び手は壊れた JSON として扱う）
        for text in ("[" * 100000 + "]" * 100000, '{"a":' * 100000 + "1" + "}" * 100000):
            with self.subTest(head=text[:2]):
                with self.assertRaises(jsonio.JsonError) as caught:
                    jsonio.loads(text)
                self.assertIn("RecursionError", str(caught.exception))

    def test_time_round_trip(self):
        dt = datetime(2026, 11, 23, 1, 2, 3, 456789, tzinfo=timezone.utc)
        text = jsonio.iso_utc(dt)
        self.assertEqual(text, "2026-11-23T01:02:03.456Z")
        self.assertEqual(jsonio.parse_iso_utc(text), dt.replace(microsecond=456000))
        for bad in ("2026-11-23T01:02:03Z", "2026-11-23 01:02:03.000Z", "2026-13-23T01:02:03.000Z", 5, None):
            with self.subTest(bad=bad):
                with self.assertRaises(jsonio.JsonError):
                    jsonio.parse_iso_utc(bad)
        self.assertEqual(str(jsonio.parse_date("2026-02-28")), "2026-02-28")
        with self.assertRaises(jsonio.JsonError):
            jsonio.parse_date("2026-02-30")


class NameForms(unittest.TestCase):
    def test_name_rows(self):
        rows = [
            (schema.RUN_ID, "r20261123T010203Z-1a2b3c4d", True),
            (schema.RUN_ID, "r20261123T010203Z-1A2B3C4D", False),
            (schema.RUN_ID, "r20261123T010203-1a2b3c4d", False),
            (schema.NONCE, "0" * 32, True),
            (schema.NONCE, "0" * 31, False),
            (schema.FINDING_ID, "BB-1a2b3c4d-0001", True),
            (schema.FINDING_ID, "BB-1a2b3c4d-1234567", False),
            (schema.INBOX_NAME, "answer-approve.json", True),
            (schema.INBOX_NAME, "x" * 48 + ".txt", True),
            (schema.INBOX_NAME, "x" * 49 + ".txt", False),
            (schema.INBOX_NAME, "-args.txt", False),
            (schema.PACKET, "p0001", True),
            (schema.ENV_ID, "e999", True),
            (schema.ENV_ID, "e1000", False),
            (schema.STEP, "rerun", True),
        ]
        for pattern, value, expected in rows:
            with self.subTest(value=value):
                self.assertEqual(schema.matches(pattern, value), expected)

    def test_session_id(self):
        self.assertTrue(schema.is_session_id("a" * 128))
        self.assertFalse(schema.is_session_id("a" * 129))
        self.assertTrue(schema.is_session_id("_x.y-z"))
        for bad in (".", "..", "a/b", "a b", "", None):
            with self.subTest(bad=bad):
                self.assertFalse(schema.is_session_id(bad))


class Validator(unittest.TestCase):
    def test_object_rules(self):
        spec = schema.Obj(
            required={"schema": schema.Const("bb.t/1"), "n": schema.Int(minimum=0, maximum=3), "s": schema.Str(enum=("a", "b"))},
            optional={"o": schema.Nullable(schema.Str(max_len=2))},
        )
        self.assertEqual(schema.validate({"schema": "bb.t/1", "n": 1, "s": "a"}, spec), [])
        rows = [
            ({"schema": "bb.t/1", "n": 1}, "必須の欄が無い"),
            ({"schema": "bb.t/1", "n": 1, "s": "c"}, "列挙の外"),
            ({"schema": "bb.t/1", "n": 4, "s": "a"}, "上限より大きい"),
            ({"schema": "bb.t/1", "n": True, "s": "a"}, "整数でない"),
            ({"schema": "bb.t/2", "n": 1, "s": "a"}, "決まった値でない"),
            ({"schema": "bb.t/1", "n": 1, "s": "a", "z": 0}, "未知の欄"),
            ({"schema": "bb.t/1", "n": 1, "s": "a", "o": "abc"}, "長すぎる"),
        ]
        for value, message in rows:
            with self.subTest(message=message):
                errors = schema.validate(value, spec)
                self.assertTrue(any(message in error for error in errors), errors)

    def test_named_specs_reject_unknown_schema(self):
        self.assertTrue(schema.validate_named({"schema": "bb.unknown/1"}))
        self.assertTrue(schema.validate_named([]))
        self.assertTrue(schema.validate_named({"schema": "bb.venv/1"}, expected="bb.state/1"))

    def test_bash_safe_path(self):
        spec = schema.BASH_SAFE_PATH
        self.assertEqual(schema.validate("C:/Users/x/.venv/Scripts/python.exe", spec), [])
        for bad in ('C:/a"b', "C:\\a", "a\nb", ""):
            with self.subTest(bad=bad):
                self.assertTrue(schema.validate(bad, spec))


if __name__ == "__main__":
    unittest.main()
