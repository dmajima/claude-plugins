"""マスク（report/mask.py）の変異表（AC-38。表は tables/mutants_mask.json）。

変異を当てた関数に差し替えて、AC-16 の表（tables/ac16_report_mask.json）・AC-29 の表（tables/ac29_report_markdown.json）・
変異表の rows（検査ができないときの fail-closed）を回し、must_fail の行がすべて落ちることを確かめる（検出 100%。7.3）。
行の確かめ方は test_report_mask.py と同じ。秘密と個人情報の形の値はファイルに書かず、report_support が実行時に組み立てる。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import binascii
import html
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
import report_support as rsupport  # noqa: E402
from ledger import ledger as ledger_mod  # noqa: E402
from report import mask  # noqa: E402


def ac16_problems(row, values):
    """AC-16 の 1 行の食い違い（空なら期待どおり）"""
    problems = []
    try:
        text = rsupport.build(row["input"], values)
        expect = row["expect"]
        if row["func"] == "mask":
            out = mask.mask(text)
            found = mask.scan(text)
            if mask.mask(out) != out:
                problems.append("remasked")
            if mask.scan(out):
                problems.append("left_after_mask")
        else:
            out = mask.mask_text(text)
            found = None
        if expect.get("unchanged"):
            if out != text:
                problems.append("changed")
            if found:
                problems.append("found_in_unchanged")
        for ref in expect.get("absent", []):
            if rsupport.value_of(ref, values) in out:
                problems.append("absent:%s" % (ref,))
        for piece in expect.get("present", []):
            if piece not in out:
                problems.append("present:" + piece)
        if "transform" in expect and found is not None:
            if not found:
                problems.append("no_finding")
            elif expect["transform"] not in [item["transform"] for item in found]:
                problems.append("transform")
    except Exception as exc:
        problems.append("error:" + exc.__class__.__name__)
    return problems


def ac29_problems(row):
    """AC-29 の 1 行の食い違い"""
    problems = []
    try:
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
        if "equals" in expect and out != expect["equals"]:
            problems.append("equals")
        if "max_len" in expect and len(out) > expect["max_len"]:
            problems.append("max_len")
        if "ends_with" in expect and not out.endswith(expect["ends_with"]):
            problems.append("ends_with")
        if "starts_with" in expect and not out.startswith(expect["starts_with"]):
            problems.append("starts_with")
        if func == "code_block":
            lines = out.split("\n")
            if lines[0] != expect["fence"] + expect["info"]:
                problems.append("fence_open")
            if lines[-1] != expect["fence"]:
                problems.append("fence_close")
            if expect["contains"] not in out:
                problems.append("contains")
            outside, _inside = rsupport.split_fences(out)
            if outside.strip() != "":
                problems.append("outside")
        elif "\n" in out:
            problems.append("newline")
    except Exception as exc:
        problems.append("error:" + exc.__class__.__name__)
    return problems


def fault_problems(row):
    """変異表の rows（ledger の mask_text を失敗させたときの fail-closed）の食い違い"""
    problems = []
    expect = row["expect"]
    text = rsupport.build(row["input"])
    with mock.patch.object(ledger_mod, "mask_text", side_effect=ledger_mod.LedgerError("秘匿の形式の一覧を読めません（試験）")):
        if row["func"] == "mask_text":
            try:
                out = mask.mask_text(text)
            except Exception as exc:
                return ["raised:" + exc.__class__.__name__]
            if expect.get("redacted") and out != mask.REDACTED:
                problems.append("not_redacted")
            if expect.get("unchanged") and out != text:
                problems.append("changed")
        else:
            try:
                mask.mask(text)
            except mask.MaskError as exc:
                if exc.exit_code != expect["exit_code"]:
                    problems.append("exit_code")
            except Exception as exc:
                problems.append("wrong_error:" + exc.__class__.__name__)
            else:
                problems.append("no_error")
    return problems


def failing_rows(mutants_table):
    """3 つの表のすべての行を回し、期待から外れた行の ID の並び"""
    values = rsupport.canaries()
    failing = []
    for row in support.load_table("ac16_report_mask.json")["rows"]:
        if ac16_problems(row, values):
            failing.append(row["id"])
    for row in support.load_table("ac29_report_markdown.json")["rows"]:
        if ac29_problems(row):
            failing.append(row["id"])
    for row in mutants_table["rows"]:
        if fault_problems(row):
            failing.append(row["id"])
    return failing


def _mutants():
    original_candidates = mask._decode_candidates
    original_escape = mask.escape_markdown
    original_findings = mask.mask_with_findings

    def no_hex(token):
        return [item for item in original_candidates(token) if item[0] != "16 進"]

    def no_base64url(token):
        out = []
        if len(token) % 2 == 0 and mask._HEX_TOKEN.fullmatch(token):
            try:
                out.append(("16 進", binascii.unhexlify(token)))
            except (binascii.Error, ValueError):
                pass
        stripped = token.rstrip("=")
        if stripped and "=" not in stripped and mask._B64_STD.fullmatch(token):
            padded = stripped + "=" * (-len(stripped) % 4)
            try:
                out.append(("base64", base64.b64decode(padded, validate=True)))
            except (binascii.Error, ValueError):
                pass
        return out

    def unsafe_sanitizer(text):
        if not isinstance(text, str) or not text:
            return text
        if mask.is_protected(text):
            return text
        return mask.mask_with_findings(text)[0]

    def swallow(text):
        try:
            return original_findings(text)
        except Exception:
            return (text if isinstance(text, str) else "", [])

    def fixed_fence(text, lang="text"):
        body = mask.mask(mask.scrub(text))
        info = lang if lang in mask.FENCE_LANGS else "text"
        if not body.endswith("\n"):
            body += "\n"
        return "```" + info + "\n" + body + "```"

    def any_lang(text, lang="text"):
        body = mask.mask(mask.scrub(text))
        longest = max([len(match.group(0)) for match in mask._BACKTICKS.finditer(body)] or [0])
        fence = "`" * max(3, longest + 1)
        if not body.endswith("\n"):
            body += "\n"
        return fence + (lang or "text") + "\n" + body + fence

    def no_entities(line):
        text = mask._PERCENT_RUN.sub(lambda match: mask._bytes_of(match.group(0), 3).decode("utf-8", "replace"), line)
        text = mask._HEX_ESCAPE_RUN.sub(lambda match: mask._bytes_of(match.group(0), 4).decode("utf-8", "replace"), text)
        return mask._UNICODE_ESCAPE.sub(mask._unicode_char, text)

    def no_percent(line):
        text = mask._HEX_ESCAPE_RUN.sub(lambda match: mask._bytes_of(match.group(0), 4).decode("utf-8", "replace"), line)
        text = mask._UNICODE_ESCAPE.sub(mask._unicode_char, text)
        return html.unescape(text)

    def no_marks(text):
        if not isinstance(text, str):
            return ""
        return text.replace("\r\n", "\n").replace("\r", "\n")

    return {
        "m01_no_escape_decoding": ("_mask_decoded_lines", lambda text: (text, [])),
        "m02_no_encoded_tokens": ("_mask_encoded_tokens", lambda text: (text, [])),
        "m03_no_hex_candidate": ("_decode_candidates", no_hex),
        "m04_no_base64url": ("_decode_candidates", no_base64url),
        "m05_protect_nothing": ("is_protected", lambda text: False),
        "m06_protect_everything": ("is_protected", lambda text: isinstance(text, str)),
        "m07_protect_partial_match": ("is_protected", lambda text: isinstance(text, str) and mask._PROTECTED.search(text) is not None),
        "m08_sanitizer_raises": ("mask_text", unsafe_sanitizer),
        "m09_report_side_swallows": ("mask_with_findings", swallow),
        "m10_no_hidden_marks": ("scrub", no_marks),
        "m11_no_markdown_escape": ("escape_markdown", lambda text, start=False: text),
        "m12_fixed_fence": ("code_block", fixed_fence),
        "m13_no_cell_limit": ("cell", lambda text, limit=mask.CELL_MAX_CHARS: mask.inline(text)),
        "m14_no_start_escape": ("escape_markdown", lambda text, start=False: original_escape(text, False)),
        "m15_any_fence_lang": ("code_block", any_lang),
        "m16_no_entity_decoding": ("decode_escapes", no_entities),
        "m17_no_percent_decoding": ("decode_escapes", no_percent),
    }


class MaskMutantTable(unittest.TestCase):
    def test_ac38_mask_mutants(self):
        table = support.load_table("mutants_mask.json")
        self.assertEqual(table["module"], "report/mask.py")
        self.assertEqual(failing_rows(table), [], "変異の前はすべての行が期待どおり")
        mutants = _mutants()
        self.assertEqual(sorted(item["id"] for item in table["mutants"]), sorted(mutants))
        self.assertGreaterEqual(len(mutants), 10)
        known = set(row["id"] for name in table["tables"] for row in support.load_table(name)["rows"]) | set(row["id"] for row in table["rows"])
        for item in table["mutants"]:
            with self.subTest(mutant=item["id"]):
                self.assertTrue(item["must_fail"], "落ちるべき行が無い変異を表に置かない")
                self.assertLessEqual(set(item["must_fail"]), known, "表に無い行の ID")
                name, replacement = mutants[item["id"]]
                with mock.patch.object(mask, name, replacement):
                    failing = failing_rows(table)
                self.assertTrue(failing, "変異を検出できない")
                for row_id in item["must_fail"]:
                    self.assertIn(row_id, failing)


if __name__ == "__main__":
    unittest.main()
