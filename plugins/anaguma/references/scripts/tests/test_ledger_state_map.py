"""状態 × 最新の回帰結果の写像と遷移の L1（AC-24 (a)(b)・UX-8）。表は tables/ac24_state_map.json。

25 セル（定義 16・不整合 9）の表示と拒否、判定不能は状態を進めない、不正な遷移の拒否、
台帳の行に不整合の組が仕込まれたら検査不能（INV-50）。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest
from datetime import date, timezone

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import jsonio, registry  # noqa: E402
from ledger import ledger, state_map  # noqa: E402
from runlog import run_log  # noqa: E402


def _finding(given):
    regression = None
    if given["result"] != "none":
        regression = {
            "result": given["result"],
            "k": given.get("k"),
            "n": given.get("n"),
            "at": given.get("at", "2026-11-23T00:00:00.000Z"),
            "range": given.get("range"),
            "version_check": given.get("version_check"),
        }
    suppression = {"kind": "accepted", "expires": given["expires"]} if "expires" in given else None
    return {"state": {"value": given["state"]}, "last_regression": regression, "suppression": suppression}


class StateMapTable(unittest.TestCase):
    def setUp(self):
        self.smap = state_map.load()

    def test_ac24_cells(self):
        table = support.load_table("ac24_state_map.json")
        cells = set()
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                given = row["input"]
                cells.add((given["state"], given["result"]))
                self.assertEqual(self.smap.is_valid(given["state"], given["result"]), row["expect"]["valid"])
                finding = _finding(given)
                if not row["expect"]["valid"]:
                    self.assertEqual(self.smap.check(finding), "state_map_invalid")
                    with self.assertRaises(state_map.StateMapError):
                        self.smap.display(finding)
                    continue
                self.assertIsNone(self.smap.check(finding))
                today = date.fromisoformat(given["today"]) if "today" in given else None
                tz = support.JST if given.get("tz") == "JST" else timezone.utc
                text = self.smap.display(finding, today=today, tz=tz)
                self.assertEqual(text, row["expect"]["display"])
                self.assertLessEqual(len(text), state_map.DISPLAY_MAX)
                if "effective" in row["expect"]:
                    self.assertEqual(self.smap.effective_state(finding, today)[0], row["expect"]["effective"])
        self.assertEqual(len(cells), 25)
        invalid = [cell for cell in cells if not self.smap.is_valid(*cell)]
        self.assertEqual(sorted(invalid), sorted(state_map.EXPECTED_INVALID))

    def test_transitions(self):
        table = support.load_table("ac24_state_map.json")
        for row in table["transitions"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(state_map.StateMap.check_transition(row["from"], row["to"]), row["allowed"])

    def test_mutated_map_is_refused(self):
        """写像表の不整合のセルを書き換えた・欄を消した写しは読み込みで拒む"""
        path = state_map.default_path()
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
        swapped = copy.deepcopy(doc)
        for cell in swapped["cells"]:
            if (cell["state"], cell["result"]) == ("fixed", "none"):
                cell.update({"valid": True, "display": "修正確認済み"})
        dropped = copy.deepcopy(doc)
        dropped["cells"] = dropped["cells"][:-1]
        long_text = copy.deepcopy(doc)
        long_text["cells"][0]["display"] = "未対応" * 20
        for name, mutated in (("swapped", swapped), ("dropped", dropped), ("long", long_text)):
            with self.subTest(name=name):
                with self.assertRaises(state_map.StateMapError):
                    state_map.StateMap(mutated)


class LedgerRefusesInconsistency(unittest.TestCase):
    def setUp(self):
        self.env = support.Env()
        self.ctx = support.seed_ledger(self.env, [support.make_finding(self.env, 1, state="fix_pending")])
        self.fid = "BB-%s-0001" % self.env.key[:8]

    def tearDown(self):
        self.env.close()

    def rows(self):
        return ledger.load(self.env.deps, self.ctx)["count"]

    def test_invalid_cells_and_indeterminate(self):
        before = self.rows()
        # 修正確認待ち × 解消（状態を進めない）は不整合のセル
        with self.assertRaises(ledger.LedgerError):
            ledger.record_regressions(self.env.deps, self.ctx, [{"finding_id": self.fid, "last_regression": support.regression("resolved"), "state": None}])
        # 判定不能で状態を進めようとするのは拒否
        with self.assertRaises(ledger.LedgerError):
            ledger.record_regressions(self.env.deps, self.ctx, [{"finding_id": self.fid, "last_regression": support.regression("indeterminate", reasons=["DYNAMIC_NOT_PERFORMED"]), "state": "open"}])
        self.assertEqual(self.rows(), before)
        ledger.record_regressions(
            self.env.deps, self.ctx, [{"finding_id": self.fid, "last_regression": support.regression("indeterminate", reasons=["DYNAMIC_NOT_PERFORMED"]), "state": None}]
        )
        view = ledger.load(self.env.deps, self.ctx)
        self.assertEqual(view["findings"][self.fid]["state"]["value"], "fix_pending")
        ledger.record_regressions(
            self.env.deps, self.ctx, [{"finding_id": self.fid, "last_regression": support.regression("resolved", confidence="confirmed"), "state": "fixed", "confidence": {"level": "confirmed", "reason": "dynamic_confirmed"}}]
        )
        view = ledger.load(self.env.deps, self.ctx)
        self.assertEqual(view["status"], "ok")
        self.assertEqual(view["findings"][self.fid]["state"]["value"], "fixed")
        self.assertEqual(view["findings"][self.fid]["confidence"]["level"], "confirmed")
        self.assertEqual(view["count"], before + 2)

    def test_invalid_transition_is_refused(self):
        view = ledger.load(self.env.deps, self.ctx)
        finding = copy.deepcopy(view["findings"][self.fid])
        finding["state"] = {
            "value": "accepted",
            "since": finding["state"]["since"],
            "history": finding["state"]["history"] + [{"value": "accepted", "at": finding["state"]["since"], "run_id": support.RUN, "by": "acceptance"}],
        }
        with self.assertRaises(ledger.LedgerError):
            ledger.commit(self.env.deps, self.ctx, lambda current: [("transition", finding)])
        with self.assertRaises(ledger.LedgerError):
            ledger.commit(self.env.deps, self.ctx, lambda current: [("create", view["findings"][self.fid])])
        self.assertEqual(self.rows(), view["count"])

    def test_planted_invalid_cell_is_uncheckable(self):
        """不整合の組の行を、連鎖と登録簿を合わせて書き足しても検査不能になる（読み取りの側でも写像表を確かめる）"""
        view = ledger.load(self.env.deps, self.ctx)
        finding = copy.deepcopy(view["findings"][self.fid])
        finding["last_regression"] = support.regression("resolved")
        row = {"seq": view["count"] + 1, "prev": view["tail"], "ts": finding["created_at"], "run_id": support.RUN, "op": "regression", "finding": finding}
        line = jsonio.jsonl_line(row)
        with open(self.env.ledger_path(), "ab") as handle:
            handle.write(line)
        registry.update_chain(self.env.deps, self.env.key, ledger.LEDGER_NAME, view["count"] + 1, run_log.line_hash(line))
        broken = ledger.load(self.env.deps, self.ctx)
        self.assertEqual(broken["status"], "uncheckable")
        self.assertIn("bad_shape", [item["code"] for item in broken["problems"]])
        with self.assertRaises(run_log.ChainBroken):
            ledger.current_findings(self.env.deps, support.RUN)


if __name__ == "__main__":
    unittest.main()
