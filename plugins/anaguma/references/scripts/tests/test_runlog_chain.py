"""実行記録の連鎖・記録先行・照合の集計の L1（AC-07 の連鎖・AC-47・INV-06・INV-22・INV-29・INV-50）。

表は tables/ac47_runlog_chain.json（連鎖の改ざんの検出）・inv29_url_redaction.json（URL の記録の形）・
ac07_runlog_collation.json（照合の集計）。ネットワークを使わない。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import BBError, jsonio, paths, registry, safe_io  # noqa: E402
from runlog import run_log  # noqa: E402


def _lines(path):
    with open(path, "rb") as handle:
        data = handle.read()
    lines, rest = run_log.split_lines(data)
    return lines + ([rest] if rest is not None else [])


def _write(path, lines):
    with open(path, "wb") as handle:
        handle.write(b"".join(lines))


def _reseal(lines, renumber=False):
    """前行ハッシュを付け直す（その記録を書ける者の改ざん。renumber は連番も 1 から振り直す）"""
    out = []
    prev = jsonio.ZERO_HASH
    for index, line in enumerate(lines, 1):
        row = json.loads(line.decode("utf-8"))
        if renumber:
            row["seq"] = index
        row["prev"] = prev
        data = jsonio.jsonl_line(row)
        out.append(data)
        prev = run_log.line_hash(data)
    return out


def _edit(line, change):
    row = json.loads(line.decode("utf-8"))
    change(row)
    return jsonio.jsonl_line(row)


class ChainBase(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.ctx = self.env.ctx()
        self.rel = run_log.rel_path(support.RUN)
        self.path = self.env.runlog_path()

    def tearDown(self):
        self.env.close()

    def build(self, one_line=False):
        if one_line:
            run_log.append(self.env.deps, self.ctx, "header", run_log.default_header(self.env.deps, self.ctx))
            return
        run_log.append_event(self.env.deps, self.ctx, "plan_created", {"count": 1})
        run_log.append_intent(self.env.deps, self.ctx, "i1", "q1", "GET", "https://h.example/p?a=1")
        run_log.append_result(self.env.deps, self.ctx, "q1", 200, 15, {"status_class": "2xx"})
        run_log.append_stop(self.env.deps, self.ctx, "user_stop")

    def seal(self, lines):
        registry.update_chain(self.env.deps, self.env.key, self.rel, len(lines), run_log.line_hash(lines[-1]))

    def unregister(self):
        path = paths.registry_target_path(self.env.deps, self.env.key)
        with open(path, "rb") as handle:
            entry = json.loads(handle.read().decode("utf-8"))
        del entry["chains"][self.rel]
        with open(path, "wb") as handle:
            handle.write(jsonio.jsonl_line(entry))

    def check(self):
        return run_log.read_chain(self.env.deps, self.ctx, self.rel, run_log.row_checker(support.RUN))


class ChainTable(ChainBase):
    def mutate(self, name, sealed):
        lines = _lines(self.path)
        if name == "none" or name == "one_line":
            return
        if name == "empty_file":
            _write(self.path, [])
            return
        if name == "missing_file":
            os.remove(self.path)
            return
        if name == "unregistered":
            self.unregister()
            return
        if name == "renumber_skip":
            lines = [lines[0], lines[1]] + [_edit(line, lambda row: row.__setitem__("seq", row["seq"] + 1)) for line in lines[2:]]
        elif name == "duplicate":
            lines = lines[:3] + [lines[2]] + lines[3:]
        elif name == "swap":
            lines = lines[:2] + [lines[3], lines[2]] + lines[4:]
        elif name == "delete_head":
            lines = lines[1:]
        elif name == "delete_middle":
            lines = lines[:2] + lines[3:]
        elif name == "delete_tail":
            lines = lines[:-1]
        elif name == "truncate":
            lines = lines[:-1] + [lines[-1][: len(lines[-1]) // 2]]
        elif name == "drop_last_lf":
            lines = lines[:-1] + [lines[-1][:-1]]
        elif name == "tamper_middle":
            lines[2] = _edit(lines[2], lambda row: row["data"].__setitem__("url_redacted", "https://other.example/x"))
        elif name == "tamper_last":
            lines[-1] = _edit(lines[-1], lambda row: row["data"].__setitem__("reason", "deadline"))
        elif name == "non_canonical":
            lines[1] = (json.dumps(json.loads(lines[1].decode("utf-8")), ensure_ascii=False, indent=1).replace("\n", " ") + "\n").encode("utf-8")
        elif name == "garbage_line":
            lines[2] = b"garbage\n"
        elif name == "blank_line":
            lines = lines[:2] + [b"\n"] + lines[2:]
        elif name == "foreign_run":
            lines[2] = _edit(lines[2], lambda row: row.__setitem__("run_id", support.RUN2))
        elif name == "header_dropped":
            lines = lines[1:]
        elif name == "bad_type":
            lines[2] = _edit(lines[2], lambda row: row.__setitem__("type", "other"))
        else:
            raise AssertionError("未知の変異: " + name)
        if sealed:
            lines = _reseal(lines, renumber=(name == "header_dropped"))
            self.seal(lines)
        _write(self.path, lines)

    def test_ac47_rows(self):
        table = support.load_table("ac47_runlog_chain.json")
        self.assertEqual(table["ac"], "AC-47")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self.env.close()
                self.env = support.Env()
                self.ctx = self.env.ctx()
                self.path = self.env.runlog_path()
                self.build(one_line=row["input"]["mutation"] == "one_line")
                self.mutate(row["input"]["mutation"], row["input"].get("sealed", False))
                check = self.check()
                codes = set(item["code"] for item in check["problems"])
                self.assertEqual(check["status"], row["expect"]["status"], sorted(codes))
                self.assertLessEqual(set(row["expect"]["codes"]), codes)
                if row["expect"]["status"] == "ok":
                    self.assertEqual(codes, set())
                    loaded = run_log.load(self.env.deps, self.ctx)
                    self.assertEqual(loaded["status"], "ok")
                    self.assertIsNotNone(loaded["header"])
                else:
                    loaded = run_log.load(self.env.deps, self.ctx)
                    self.assertEqual(loaded["status"], "uncheckable")
                    self.assertIsNone(loaded["collation"])


class WriteAhead(ChainBase):
    def test_append_refuses_broken_chain(self):
        """連鎖が壊れていれば書かない（検査不能。終了コード 12。登録簿の末尾も変えない）"""
        self.build()
        lines = _lines(self.path)
        lines[2] = _edit(lines[2], lambda row: row["data"].__setitem__("method", "HEAD"))
        _write(self.path, lines)
        before = open(self.path, "rb").read()
        tail = registry.get_chain(self.env.deps, self.env.key, self.rel)
        with self.assertRaises(run_log.ChainBroken) as caught:
            run_log.append_intent(self.env.deps, self.ctx, "i2", "q2", "GET", "https://h.example/")
        self.assertEqual(caught.exception.exit_code, 12)
        self.assertEqual(open(self.path, "rb").read(), before)
        self.assertEqual(registry.get_chain(self.env.deps, self.env.key, self.rel), tail)

    def test_write_failure_means_no_record(self):
        """記録を書けなければ例外（呼び手は送信しない。INV-06）。登録簿の末尾は進めない"""
        def fail(*args, **kwargs):
            raise safe_io.SafeIOError("io", "容量の不足（注入）")

        with mock.patch.object(run_log.safe_io, "append_bytes", side_effect=fail):
            with self.assertRaises(BBError) as caught:
                run_log.append_intent(self.env.deps, self.ctx, "i1", "q1", "GET", "https://h.example/")
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertIsNone(registry.get_chain(self.env.deps, self.env.key, self.rel))
        self.assertFalse(os.path.exists(self.path))
        # 経路がフォルダでない（書けない・読めない）ときも例外で、末尾は進めない
        os.makedirs(os.path.dirname(os.path.dirname(self.path)), exist_ok=True)
        if os.path.isdir(os.path.dirname(self.path)):
            os.rmdir(os.path.dirname(self.path))
        with open(os.path.dirname(self.path), "wb") as handle:
            handle.write(b"not a folder")
        with self.assertRaises(BBError) as caught:
            run_log.append_intent(self.env.deps, self.ctx, "i1", "q1", "GET", "https://h.example/")
        self.assertIn(caught.exception.exit_code, (12, 13))
        self.assertIsNone(registry.get_chain(self.env.deps, self.env.key, self.rel))

    def test_header_first_and_once(self):
        run_log.append_event(self.env.deps, self.ctx, "plan_created", {"count": 0})
        rows = self.check()["rows"]
        self.assertEqual([row["type"] for row in rows], ["header", "event"])
        self.assertEqual(rows[0]["data"]["attended"], "interactive")
        self.assertEqual(rows[0]["data"]["client_version"], run_log.CLIENT_UNKNOWN)
        with self.assertRaises(BBError):
            run_log.append(self.env.deps, self.ctx, "header", run_log.default_header(self.env.deps, self.ctx))

    def test_intent_url_must_be_redacted(self):
        data = {"plan_item_id": "i1", "request_id": "q1", "method": "GET", "url_redacted": "https://h.example/?token=abc", "dest_ip": None}
        with self.assertRaises(BBError):
            run_log.append(self.env.deps, self.ctx, "intent", data)
        with self.assertRaises(BBError):
            run_log.append(self.env.deps, self.ctx, "intent", dict(data, url_redacted="https://h.example/", method="POST"))
        self.assertIsNone(registry.get_chain(self.env.deps, self.env.key, self.rel))

    def test_probe_capability_overrides_header_view(self):
        """probe の witness の権限モードと強制の強さ（header は書き直さず event で足す）"""
        self.build()
        loaded = run_log.load(self.env.deps, self.ctx)
        self.assertIsNone(run_log.capability_of(loaded)["harness_note"])
        run_log.append_capability(self.env.deps, self.ctx, permission_witness="bypassPermissions", proxy=True)
        view = run_log.capability_of(run_log.load(self.env.deps, self.ctx))
        self.assertEqual(view["permission_mode"]["witness"], "bypassPermissions")
        self.assertEqual(view["harness_note"], run_log.HARNESS_NOTE)
        self.assertEqual(view["enforcement"]["proxy"], "no_resolved_address_check")
        self.assertEqual(self.check()["status"], "ok")

    def test_summary_row_matches_collation(self):
        self.build()
        run_log.append_summary(self.env.deps, self.ctx, ["i1"])
        loaded = run_log.load(self.env.deps, self.ctx, planned_ids=["i1"])
        summary = [row["data"] for row in loaded["rows"] if row["type"] == "summary"][0]
        expected = run_log.collate([row for row in loaded["rows"] if row["type"] != "summary"], ["i1"])
        self.assertEqual(summary, expected)
        self.assertTrue(any("送信の照合" in line for line in run_log.collation_lines(summary)))


class HeaderNotes(unittest.TestCase):
    """権限モードが auto・bypassPermissions なら「ハーネスの確認なし」（SC-7 の R-1・INV-19）"""

    def test_harness_note(self):
        for canary, witness, noted in (
            ("default", None, False),
            ("acceptEdits", "acceptEdits", False),
            ("auto", None, True),
            ("default", "bypassPermissions", True),
            (None, None, False),
        ):
            with self.subTest(canary=canary, witness=witness):
                header = run_log.build_header(permission_canary=canary, permission_witness=witness, proxy=True, hook_confirmed=True)
                self.assertEqual(header["harness_note"] is not None, noted)
                self.assertEqual(header["enforcement"]["proxy"], "no_resolved_address_check")
                self.assertEqual(run_log.data_errors("header", header), [])


class UrlTable(unittest.TestCase):
    def test_inv29_rows(self):
        table = support.load_table("inv29_url_redaction.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                url = row["input"]["url"]
                if row["expect"].get("error"):
                    with self.assertRaises(ValueError):
                        run_log.redact_url(url)
                    self.assertFalse(run_log.is_redacted(url))
                else:
                    redacted = run_log.redact_url(url)
                    self.assertEqual(redacted, row["expect"]["redacted"])
                    self.assertTrue(run_log.is_redacted(redacted))


class CollationTable(unittest.TestCase):
    def test_ac07_rows(self):
        table = support.load_table("ac07_runlog_collation.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                rows = []
                for kind, request_id, value in row["input"]["rows"]:
                    if kind == "intent":
                        data = {"request_id": request_id, "plan_item_id": value}
                    elif kind == "result":
                        if isinstance(value, int):
                            data = {"request_id": request_id, "status": value, "error": None}
                        else:
                            data = {"request_id": request_id, "status": None, "error": value}
                    else:
                        data = {"reason": value}
                    rows.append({"type": kind, "data": data})
                result = run_log.collate(rows, row["input"]["planned"])
                for name, expected in row["expect"].items():
                    self.assertEqual(result[name], expected, name)
                self.assertTrue(run_log.collation_lines(result))


if __name__ == "__main__":
    unittest.main()
