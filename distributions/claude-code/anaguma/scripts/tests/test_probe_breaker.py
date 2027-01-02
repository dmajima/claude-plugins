# 遮断器・遮断の兆候の署名・他者のデータらしき応答の L1（AC-07・AC-17・INV-08・INV-28）。通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
from core import jsonio, safe_io  # noqa: E402
from probe import breaker  # noqa: E402


def _count(value):
    """表の repeat・at（N は CONSECUTIVE_LIMIT。値を表に書き写さない）"""
    if isinstance(value, int):
        return value
    n = breaker.CONSECUTIVE_LIMIT
    return {"N-1": n - 1, "N": n, "N+1": n + 1}[value]


def _events(spec):
    if "latency" in spec:
        base = spec["latency"]["baseline_ms"]
        recent = int(round(base * spec["latency"]["ratio"]))
        values = [base] * breaker.BASELINE_COUNT + [recent] * breaker.RECENT_COUNT
        return [{"status": 200, "elapsed_ms": value} for value in values]
    out = []
    for item in spec["events"]:
        repeat = _count(item.get("repeat", 1))
        event = dict((key, value) for key, value in item.items() if key != "repeat")
        out.extend(dict(event) for _ in range(repeat))
    return out


class BreakerTable(unittest.TestCase):
    def test_ac07_breaker_rows(self):
        table = pl.load_table("ac07_probe_breaker.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                state = breaker.Breaker()
                stop = None
                at = None
                for index, event in enumerate(_events(row["input"])):
                    reason = state.observe(
                        event.get("status"),
                        event.get("error"),
                        event.get("elapsed_ms", 100),
                        edge_block=event.get("edge_block", False),
                        other_party=event.get("other_party", False),
                    )
                    if reason is not None and stop is None:
                        stop, at = reason, index
                self.assertEqual(stop, row["expect"]["stop"])
                if "at" in row["expect"]:
                    self.assertEqual(at, _count(row["expect"]["at"]))
                if stop is not None:
                    # 一度止めたら戻らない（自動で再開しない）
                    self.assertEqual(state.observe(200, None, 1), stop)

    def test_tripping_reasons_are_runlog_stop_reasons(self):
        from runlog import run_log

        for reason in breaker.TRIPPING:
            self.assertIn(reason, run_log.STOP_REASONS)


class EdgeSignatureTable(unittest.TestCase):
    def test_ac07_edge_rows(self):
        signatures = breaker.load_signatures()
        table = pl.load_table("ac07_probe_edge.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                body = (b"x" * spec.get("pad", 0)) + spec.get("body", "").encode("utf-8")
                headers = [tuple(item) for item in spec.get("headers", [])]
                found = signatures.match(spec["status"], headers, body)
                self.assertEqual(sorted(found["block"]), sorted(row["expect"]["block"]))
                self.assertEqual(sorted(found["markers"]), sorted(row["expect"]["markers"]))

    def test_every_block_entry_needs_a_marker_besides_status(self):
        # 状態コードだけの項目は作れない（403・429 だけでは止めず、連続の数え方で扱う）
        doc = safe_io.read_json(breaker.edge_signatures_path())
        broken = copy.deepcopy(doc)
        broken["block"].append({"id": "status-only", "vendor": "x", "statuses": [403], "headers": [], "body": None})
        with self.assertRaises(breaker.BreakerConfigError):
            breaker.Signatures(broken)

    def test_malformed_tables_are_refused(self):
        doc = safe_io.read_json(breaker.edge_signatures_path())
        cases = []
        unknown = copy.deepcopy(doc)
        unknown["extra"] = 1
        cases.append(unknown)
        bad_regex = copy.deepcopy(doc)
        bad_regex["block"][0]["headers"][0]["pattern"] = "(unclosed"
        cases.append(bad_regex)
        duplicate = copy.deepcopy(doc)
        duplicate["block"].append(copy.deepcopy(duplicate["block"][0]))
        cases.append(duplicate)
        bad_status = copy.deepcopy(doc)
        bad_status["block"][0]["statuses"] = [99]
        cases.append(bad_status)
        bad_name = copy.deepcopy(doc)
        bad_name["markers"][0]["headers"][0]["name"] = "CF-RAY"
        cases.append(bad_name)
        wrong_schema = copy.deepcopy(doc)
        wrong_schema["schema"] = "bb.edge-signatures/2"
        cases.append(wrong_schema)
        for index, case in enumerate(cases):
            with self.subTest(case=index):
                with self.assertRaises(breaker.BreakerConfigError):
                    breaker.Signatures(case)

    def test_distributed_table_is_marked_for_review(self):
        doc = safe_io.read_json(breaker.edge_signatures_path())
        self.assertIn("要レビュー", doc["status"])
        self.assertTrue(doc["block"])
        self.assertTrue(doc["markers"])


class OtherPartyTable(unittest.TestCase):
    def test_ac17_other_party_rows(self):
        patterns = breaker.load_pii()
        table = pl.load_table("ac17_probe_other_party.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                body = pl.body_of(row["input"]["body"])
                counts = patterns.counts(body)
                self.assertEqual(counts, row["expect"]["counts"])
                # 返すのは件数だけ（値を含めない）
                rendered = jsonio.canonical(counts)
                for value in ("someone@example.com", "090-0000-0000", pl.luhn_number()):
                    self.assertNotIn(value, rendered)

    def test_luhn(self):
        self.assertTrue(breaker.luhn_ok(pl.luhn_number()))
        number = pl.luhn_number()
        self.assertFalse(breaker.luhn_ok(number[:-1] + str((int(number[-1]) + 1) % 10)))
        self.assertFalse(breaker.luhn_ok("12345"))


if __name__ == "__main__":
    unittest.main()
