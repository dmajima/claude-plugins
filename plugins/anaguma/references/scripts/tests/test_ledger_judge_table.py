"""retest の判定表の L1（AC-22・AC-24・AC-46・INV-13。付録 D の 4）。表は tables/ac22_judge_table.json・mutants_judge.json・
ac24_judge_cells.json・ac46_judge_dynamic.json。

- 判定表の全行（24 行を枝に展開）が期待の結果・状態・理由コード・確度・確認の範囲・版確認の値になる
- 変異（不明を消滅に・判定不能を解消に・残存の無視・静的と動的の優先の入替・版確認不能を解消に・動的が使えない判定不能を
  解消に・版が申告のみの解消を CONFIRMED に・遮断の無視・要素 0 件の取り込み）を必ず検出する
- 状態 × 回帰結果の 25 セル: 判定が作るのは 4 セルだけで台帳が受け付け、不整合の 9 セルは書こうとしても台帳が拒む
- 判定不能を解消にしない: 要素・動的・版確認の組をすべて回し、解消になるのは静的がすべて消滅で、元が再現済みなら有効な
  動的の非再現と確認済みか申告のみの版があるときだけであることを確かめる
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import itertools
import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import ledger_support as support  # noqa: E402
from core import jsonio, reasons, schema  # noqa: E402
from ledger import judge, ledger, state_map  # noqa: E402
from runlog import run_log  # noqa: E402

EXPECT_FIELDS = ("decision", "result", "state", "codes", "k", "n", "confidence", "static_outlook", "range", "version_check", "notes")


def obs_of(spec):
    """表の input を judge_finding の観測にする（文字列の要素は {static, codes}。U の既定の理由は REMATCH_FAILED）"""
    elements = []
    for element in spec.get("elements", []):
        if isinstance(element, str):
            elements.append({"static": element, "codes": ["REMATCH_FAILED"] if element == "U" else []})
        else:
            elements.append(dict(element))
    dynamic = spec.get("dynamic")
    return {
        "origin": spec.get("origin", "s"),
        "elements": elements,
        "dynamic": dict(dynamic) if isinstance(dynamic, dict) else {"observed": False, "codes": []},
        "version": {"value": spec.get("version")},
        "suspect": spec.get("suspect", False),
    }


def problems(row, outcome=None):
    """期待と違う欄の一覧（空なら一致）"""
    outcome = judge.judge_finding(obs_of(row["input"])) if outcome is None else outcome
    expect = row["expect"]
    found = []
    for name in EXPECT_FIELDS:
        if name in expect and outcome.get(name) != expect[name]:
            found.append(name)
    if "raise" in expect and bool(outcome.get("raise")) != expect["raise"]:
        found.append("raise")
    return found


class DecisionTable(unittest.TestCase):
    def test_ac22_rows(self):
        table = support.load_table("ac22_judge_table.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                outcome = judge.judge_finding(obs_of(row["input"]))
                self.assertEqual(problems(row, outcome), [], outcome)
                if outcome["decision"] == "judged":
                    self.assertEqual(outcome["state"], judge.STATE_AFTER[outcome["result"]])
                    if outcome["result"] == "indeterminate":
                        self.assertTrue(outcome["codes"], "判定不能には理由コードを付ける")

    def test_all_24_rows_are_covered(self):
        table = support.load_table("ac22_judge_table.json")
        covered = set(row["table_row"] for row in table["rows"]) | set(int(key) for key in table["covered_elsewhere"])
        self.assertEqual(covered, set(range(1, 25)))

    def test_codes_follow_the_total_order(self):
        """理由コードは 6.1 の全順序。上流の原因が無いときだけ DYNAMIC_NOT_PERFORMED が先頭（LD-10）"""
        table = support.load_table("ac22_judge_table.json")
        for row in table["rows"]:
            outcome = judge.judge_finding(obs_of(row["input"]))
            codes = outcome.get("codes") or []
            with self.subTest(id=row["id"]):
                self.assertEqual(codes, reasons.book().sort(codes))
                if judge.DNP in codes and codes[0] != judge.DNP:
                    self.assertLess(reasons.book().get(codes[0])["order"], reasons.book().get(judge.DNP)["order"])

    def test_regression_record_fits_the_ledger(self):
        """judge_finding の結果から作る last_regression が台帳の形と写像表に合う"""
        table = support.load_table("ac22_judge_table.json")
        smap = state_map.load()
        for row in table["rows"]:
            outcome = judge.judge_finding(obs_of(row["input"]))
            if outcome["decision"] != "judged":
                continue
            with self.subTest(id=row["id"]):
                record = judge.regression_record(outcome, "2026-11-24T01:02:03.000Z", support.RUN2)
                self.assertEqual(schema.validate(record, ledger.LAST_REGRESSION), [])
                finding = {"state": {"value": outcome["state"]}, "last_regression": record}
                self.assertIsNone(smap.check(finding))


def _mutants():
    original_verdicts = judge.element_verdicts
    original_combine = judge.combine
    original_effect = judge.dynamic_effect
    original_vanished = judge.vanished_outcome

    def unknown_as_vanished(elements, effect):
        return [judge.V if verdict == judge.U else verdict for verdict in original_verdicts(elements, effect)]

    def indeterminate_as_resolved(verdicts):
        result = original_combine(verdicts)
        return None if result == "indeterminate" else result

    def ignore_remaining(elements, effect):
        return [judge.V if verdict == judge.R else verdict for verdict in original_verdicts(elements, effect)]

    def dynamic_first(elements, effect):
        verdicts = [element.get("static") for element in elements]
        if verdicts and effect["reproduced"]:
            verdicts[0] = judge.R
        elif verdicts and effect["negative"]:
            verdicts[0] = judge.V
        return verdicts

    def version_ignored_effect(dynamic, version, origin):
        return original_effect(dynamic, {"value": "verified"}, origin)

    def version_ignored_vanished(origin, effect, version):
        return original_vanished(origin, effect, {"value": "verified"})

    def dnp_as_resolved(origin, effect, version):
        result = original_vanished(origin, effect, version)
        if result[0] == "indeterminate" and judge.DNP in result[2]:
            return "resolved", "firm", [], "static_only", None
        return result

    def declared_as_confirmed(origin, effect, version):
        result = original_vanished(origin, effect, version)
        if result[0] == "resolved" and result[1] == "firm" and (version or {}).get("value") == "declared":
            return "resolved", "confirmed", result[2], result[3], result[4]
        return result

    def blocked_ignored(dynamic, version, origin):
        changed = dict(dynamic or {})
        changed["blocked"] = False
        return original_effect(changed, version, origin)

    return {
        "m01_unknown_as_vanished": [("element_verdicts", unknown_as_vanished)],
        "m02_indeterminate_as_resolved": [("combine", indeterminate_as_resolved)],
        "m03_ignore_remaining": [("element_verdicts", ignore_remaining)],
        "m04_dynamic_first": [("element_verdicts", dynamic_first)],
        "m05_version_ignored": [("dynamic_effect", version_ignored_effect), ("vanished_outcome", version_ignored_vanished)],
        "m06_dnp_as_resolved": [("vanished_outcome", dnp_as_resolved)],
        "m07_declared_as_confirmed": [("vanished_outcome", declared_as_confirmed)],
        "m08_blocked_ignored": [("dynamic_effect", blocked_ignored)],
        "m09_accept_empty": [("element_count_ok", lambda elements: True)],
    }


class MutantTable(unittest.TestCase):
    def test_mutants_detected(self):
        table = support.load_table("ac22_judge_table.json")
        mutants_table = support.load_table("mutants_judge.json")
        mutants = _mutants()
        self.assertEqual(sorted(item["id"] for item in mutants_table["mutants"]), sorted(mutants))
        for item in mutants_table["mutants"]:
            with self.subTest(mutant=item["id"]):
                patches = [mock.patch.object(judge, name, replacement) for name, replacement in mutants[item["id"]]]
                for patch in patches:
                    patch.start()
                try:
                    failing = [row["id"] for row in table["rows"] if problems(row)]
                finally:
                    for patch in reversed(patches):
                        patch.stop()
                self.assertTrue(failing, "変異を検出できない")
                for row_id in item["must_fail"]:
                    self.assertIn(row_id, failing)
        # 変異を外した後はすべての行が合う（差し替えの戻し忘れが無い）
        self.assertEqual([row["id"] for row in table["rows"] if problems(row)], [])


class NeverResolvedSweep(unittest.TestCase):
    """判定不能を解消にしない（INV-13）: 要素・動的・版確認の組をすべて回す"""

    DYNAMICS = (
        None,
        {"observed": False, "codes": ["NON_INTERACTIVE"]},
        {"observed": True, "negative": True, "range": "staging"},
        {"observed": True, "reproduced": True, "range": "local"},
        {"observed": True, "codes": ["BASELINE_UNSTABLE"], "range": "staging"},
        {"observed": True, "negative": True, "blocked": True, "codes": ["EDGE_PRESENT"], "range": "staging"},
    )
    VERSIONS = (None, "verified", "declared", "unverifiable")

    def test_sweep(self):
        patterns = [list(item) for size in (1, 2, 3) for item in itertools.product("RVU", repeat=size)]
        for origin, pattern, dynamic, version in itertools.product(("s", "d"), patterns, self.DYNAMICS, self.VERSIONS):
            spec = {"origin": origin, "elements": pattern, "dynamic": copy.deepcopy(dynamic), "version": version}
            outcome = judge.judge_finding(obs_of(spec))
            label = "%s %s %s %s" % (origin, "".join(pattern), dynamic, version)
            with self.subTest(case=label):
                self.assertEqual(outcome["decision"], "judged")
                result = outcome["result"]
                reproduced = isinstance(dynamic, dict) and dynamic.get("reproduced") and version in ("verified", "declared")
                if "R" in pattern or reproduced:
                    self.assertIn(result, ("unresolved", "partial"))
                    continue
                if "U" in pattern:
                    self.assertEqual(result, "indeterminate")
                    self.assertTrue(outcome["codes"])
                    continue
                negative = isinstance(dynamic, dict) and dynamic.get("negative") and not dynamic.get("blocked")
                blocked = isinstance(dynamic, dict) and dynamic.get("blocked")
                if blocked:
                    self.assertEqual(result, "indeterminate")
                    self.assertIn("EDGE_PRESENT", outcome["codes"])
                    continue
                if origin == "d":
                    if negative and version in ("verified", "declared"):
                        self.assertEqual(result, "resolved")
                        self.assertEqual(outcome["confidence"], "confirmed" if version == "verified" else "firm")
                    else:
                        self.assertEqual(result, "indeterminate")
                        self.assertIn(judge.DNP, outcome["codes"])
                        self.assertEqual(outcome["static_outlook"], judge.LIKELY_RESOLVED)
                        self.assertEqual(outcome["state"], "fix_pending")
                    continue
                self.assertEqual(result, "resolved")
                if outcome["confidence"] == "confirmed":
                    self.assertTrue(negative)
                    self.assertEqual(version, "verified")
                else:
                    self.assertEqual((outcome["confidence"], outcome["range"]), ("firm", "static_only"))


class DynamicTable(unittest.TestCase):
    OK = {"verdict": "not_reproduced", "origin_evidence": True, "edge_signature": False, "precondition": None}

    def rows_of(self, spec):
        rows = []
        for item in spec["results"]:
            if item is None:
                rows.append(None)
                continue
            result = {"request_id": "q", "status": 200, "elapsed_ms": 5, "error": None, "derived": dict(self.OK)}
            for name in ("status", "error"):
                if name in item:
                    result[name] = item[name]
            if "derived" in item:
                result["derived"] = None if item["derived"] is None else dict(self.OK, **item["derived"])
            if "derived_raw" in item:
                result["derived"] = dict(item["derived_raw"])
            rows.append(result)
        return rows

    def test_ac46_rows(self):
        table = support.load_table("ac46_judge_dynamic.json")
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                observed = judge.classify_dynamic(
                    spec["origin"], self.rows_of(spec), spec.get("edge_declared", False), spec.get("stops", []), spec.get("class", "staging")
                )
                for name, value in row["expect"].items():
                    self.assertEqual(observed[name], value, name)


class StateCells(unittest.TestCase):
    """状態 × 回帰結果の 25 セル（AC-24）と retest の判定"""

    def setUp(self):
        self.env = support.Env()

    def tearDown(self):
        self.env.close()

    def judge_cells(self):
        table = support.load_table("ac22_judge_table.json")
        cells = set()
        for row in table["rows"]:
            outcome = judge.judge_finding(obs_of(row["input"]))
            if outcome["decision"] == "judged":
                cells.add((outcome["state"], outcome["result"]))
        return cells

    def test_25_cells(self):
        smap = state_map.load()
        cells = support.load_table("ac24_judge_cells.json")["rows"]
        self.assertEqual(len(set((row["state"], row["result"]) for row in cells)), 25)
        produced = self.judge_cells()
        judge_table = dict((row["id"], row) for row in support.load_table("ac22_judge_table.json")["rows"])
        number = 0
        for row in cells:
            with self.subTest(id=row["id"]):
                cell = (row["state"], row["result"])
                self.assertEqual(smap.is_valid(*cell), row["valid"])
                if row["valid"] and row["producer"] == "judge":
                    self.assertIn(cell, produced)
                    number += 1
                    self.write_judged(number, judge_table[row["via"]], cell)
                elif row["valid"]:
                    self.assertNotIn(cell, produced, "retest の判定は作らないセル")
                else:
                    self.assertNotIn(cell, produced)
                    number += 1
                    self.refused(number, row)
        self.assertEqual(produced, set([("fixed", "resolved"), ("open", "unresolved"), ("open", "partial"), ("fix_pending", "indeterminate")]))

    def write_judged(self, number, judge_row, cell):
        """修正確認待ちの指摘に判定表の行の結果を書くと、台帳が受け付けてセルになる"""
        finding = support.make_finding(self.env, number, state="fix_pending")
        ctx = support.seed_ledger(self.env, [finding])
        outcome = judge.judge_finding(obs_of(judge_row["input"]))
        record = judge.regression_record(outcome, jsonio.iso_utc(self.env.clock.now()), self.env.run_id)
        ledger.record_regressions(self.env.deps, ctx, [{"finding_id": finding["finding_id"], "last_regression": record, "state": outcome["state"], "confidence": None}])
        current = ledger.load(self.env.deps, ctx)["findings"][finding["finding_id"]]
        self.assertEqual((current["state"]["value"], current["last_regression"]["result"]), cell)

    def refused(self, number, row):
        """不整合のセルは書こうとしても台帳が拒み、台帳の行は増えない"""
        craft = row["craft"]
        start = craft["from"]
        suppression = None
        if start == "accepted":
            suppression = {
                "kind": "accepted",
                "reason": "試験",
                "approver_role": "開発の責任者",
                "expires": "2027-01-01",
                "fingerprint": "%064x" % (number + 1000),
                "source_sha256": "e" * 64,
                "confirmed_at": jsonio.iso_utc(self.env.clock.now()),
            }
        finding = support.make_finding(self.env, number, state=start, suppression=suppression)
        ctx = support.seed_ledger(self.env, [finding])
        before = ledger.load(self.env.deps, ctx)["count"]
        current = ledger.load(self.env.deps, ctx)["findings"][finding["finding_id"]]
        if craft.get("commit"):
            changed = copy.deepcopy(current)
            changed["state"] = {
                "value": craft["to"],
                "since": changed["state"]["since"],
                "history": changed["state"]["history"] + [{"value": craft["to"], "at": changed["state"]["since"], "run_id": self.env.run_id, "by": "regression"}],
            }
            changed["last_regression"] = None
            with self.assertRaises(ledger.LedgerError):
                ledger.commit(self.env.deps, ctx, lambda findings: [("regression", changed)])
        else:
            record = support.regression(row["result"], run_id=self.env.run_id)
            with self.assertRaises(ledger.LedgerError):
                ledger.record_regressions(
                    self.env.deps, ctx, [{"finding_id": finding["finding_id"], "last_regression": record, "state": craft["to"], "confidence": None}]
                )
        self.assertEqual(ledger.load(self.env.deps, ctx)["count"], before)
        self.assertEqual(run_log.STATUS_OK, ledger.load(self.env.deps, ctx)["status"])


if __name__ == "__main__":
    unittest.main()
