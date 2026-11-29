# core/askbind の分かれた形の境界と対話の昇格の根拠（12-desktop-cowork-design の 3.2.2 の 6・3.5 の 2・LD-113 の (3)(5)・LD-117 の
# (3)(4)）の L1
# - 表 tables/ld117_answer_boundary.json: bind の時計の幅（発行・窓の確認・今の 3 つの比べ。幅ちょうどを含む・形の外の幅は 0）と
#   読み直し（surface.READ_RETRY_INTERVAL_MS おきに最長 retry_ms。現れたら止める・使用済みの記録は待たない・形の外の上限は待たない）
# - basis_problem（attended_bound の根拠）: 形・回答の記録・使用済みの印（B12 の結び付け・この実行・step）・窓の確認より後
# - bound_attended・provisional_again の形（確認中でない値は上げない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import askbind, jsonio, paths, safe_io, surface  # noqa: E402

SID = "sess-boundary-1"
TABLE = lib.load_table("ld117_answer_boundary.json")
QUESTIONS = [
    {
        "question": "① 診断する対象の区分を選んでください",
        "header": "対象の区分",
        "options": [{"label": "分からない", "description": "診断しません"}, {"label": "自社", "description": "自社の資産"}],
        "multiSelect": False,
    }
]
DIGEST = askbind.questions_sha256(QUESTIONS)


def at(seconds):
    return jsonio.iso_utc(lib.NOW + timedelta(seconds=seconds))


class Base(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()
        self.addCleanup(self.home.close)
        safe_io.ensure_dir(paths.session_dir(self.home.deps, SID), self.home.roots)
        self.expected = [askbind.selection_item(QUESTIONS[0], ["自社"], None)]

    def write(self, tool_use_id, seconds):
        doc = askbind.build_record(tool_use_id, at(seconds), QUESTIONS, {QUESTIONS[0]["question"]: "自社"}, "tool_input.answers")
        self.assertTrue(askbind.write_record(self.home.deps, SID, doc))
        return doc


class ClockWidth(Base):
    def test_ld117_clock_rows(self):
        self.assertGreaterEqual(len(TABLE["clock"]), 16)
        for row in TABLE["clock"]:
            with self.subTest(id=row["id"]):
                self.setUp()
                values = row["input"]
                self.write("toolu_clock_1", values["record"])
                self.home.clock.advance(60)
                doc, why = askbind.bind(
                    self.home.deps, SID, DIGEST, at(values.get("issued", 0)), at(values.get("window", 0)), self.expected, lib.RUN_ID, "asset",
                    skew_s=values["skew"],
                )
                self.assertEqual("bound" if doc is not None else why, row["expect"]["result"])

    def test_discard_uses_the_same_width(self):
        # 出し直しで捨てる記録の数え方は bind と同じ幅（bind が数える記録を捨て漏らさない）
        self.write("toolu_clock_2", -3)
        self.home.clock.advance(60)
        self.assertEqual(askbind.discard(self.home.deps, SID, DIGEST, at(0), at(0), lib.RUN_ID, "asset"), [])
        self.assertEqual(askbind.discard(self.home.deps, SID, DIGEST, at(0), at(0), lib.RUN_ID, "asset", 5), ["toolu_clock_2"])
        doc, why = askbind.bind(self.home.deps, SID, DIGEST, at(0), at(0), self.expected, lib.RUN_ID, "asset", skew_s=5)
        self.assertEqual((doc, why), (None, "used"))


class ReadAgain(Base):
    def test_ld117_retry_rows(self):
        self.assertEqual(surface.READ_RETRY_INTERVAL_MS, 200)
        for row in TABLE["retry"]:
            with self.subTest(id=row["id"]):
                self.setUp()
                values = row["input"]
                sleeps = []
                appear = values["appear"]

                def fake_sleep(seconds, sleeps=sleeps, appear=appear):
                    sleeps.append(seconds)
                    if appear is not None and len(sleeps) == appear:
                        self.write("toolu_retry_1", 1)

                if appear == 0:
                    self.write("toolu_retry_1", 1)
                    if values.get("used"):
                        askbind.mark_used(self.home.deps, SID, "toolu_retry_1", lib.RUN_ID, "asset")
                deps = self.home.deps.replace(sleep=fake_sleep)
                self.home.clock.advance(60)
                doc, why = askbind.bind(deps, SID, DIGEST, at(0), at(0), self.expected, lib.RUN_ID, "asset", retry_ms=values["retry_ms"])
                self.assertEqual("bound" if doc is not None else why, row["expect"]["result"])
                self.assertEqual(sleeps, row["expect"]["sleeps"])


class Basis(Base):
    """attended_bound の根拠の照らし直し（scope が窓の印を照らした後に呼ぶ部分）"""

    def bound(self, tool_use_id="toolu_basis_1", seconds=5, step="asset"):
        doc = self.write(tool_use_id, seconds)
        self.home.clock.advance(seconds)
        askbind.mark_used(self.home.deps, SID, tool_use_id, lib.RUN_ID, step)
        provisional = {"value": "undetermined", "reason": "attended_empty", "code": "MODE_UNDETERMINED", "entrypoint": "x", "provisional": True}
        return askbind.bound_attended(provisional, tool_use_id, doc["questions_sha256"], step, at(seconds))

    def problem(self, attended, window_at=None, run_id=None, skew=0):
        return askbind.basis_problem(self.home.deps, SID, attended, window_at or at(0), run_id or lib.RUN_ID, skew)

    def test_shape_of_the_promoted_value(self):
        attended = self.bound()
        self.assertEqual(
            (attended["value"], attended["reason"], attended["code"], attended["provisional"], attended["before"], attended["entrypoint"]),
            ("interactive", "attended_bound", None, False, "attended_empty", "x"),
        )
        self.assertTrue(askbind.is_bound(attended))
        self.assertIsNone(self.problem(attended))
        for previous in (None, {}, {"value": "interactive", "reason": "attended_1"}, {"value": "undetermined", "reason": "downgraded", "provisional": True}):
            with self.subTest(previous=previous):
                with self.assertRaises(ValueError):
                    askbind.bound_attended(previous, "toolu_x", "a" * 64, "asset", at(0))
        with self.assertRaises(ValueError):
            askbind.bound_attended({"value": "undetermined", "provisional": True}, "../x", "a" * 64, "asset", at(0))

    def test_provisional_again(self):
        again = askbind.provisional_again(self.bound(), "window_closed")
        self.assertEqual(
            (again["value"], again["reason"], again["code"], again["provisional"], again["rebind_failed"]),
            ("undetermined", "attended_empty", "MODE_UNDETERMINED", True, "window_closed"),
        )
        self.assertTrue(askbind.is_provisional(again))
        self.assertEqual(askbind.provisional_again({}, "nonsense")["rebind_failed"], "bound_invalid")

    def test_problems(self):
        attended = self.bound()
        broken = copy.deepcopy(attended)
        del broken["bound"]["step"]
        self.assertEqual(self.problem(broken), "bound_invalid")
        self.assertEqual(askbind.basis_problem(self.home.deps, "../x", attended, at(0), lib.RUN_ID), "bound_invalid")
        other_hash = copy.deepcopy(attended)
        other_hash["bound"]["question_sha256"] = "b" * 64
        self.assertEqual(self.problem(other_hash), "record_missing")
        self.assertEqual(self.problem(attended, run_id="r20261101T000000Z-0a0b0c0d"), "used_missing")
        other_step = copy.deepcopy(attended)
        other_step["bound"]["step"] = "approve"
        self.assertEqual(self.problem(other_step), "used_missing")
        self.assertEqual(self.problem(attended, window_at="not a time"), "before_window")
        self.assertEqual(self.problem(attended, window_at=at(6)), "before_window")

    def test_reissued_marker_is_not_a_basis(self):
        doc = self.write("toolu_basis_2", 5)
        self.home.clock.advance(5)
        askbind.mark_used(self.home.deps, SID, "toolu_basis_2", lib.RUN_ID, "asset", reason="reissued")
        provisional = {"value": "undetermined", "reason": "attended_missing", "provisional": True}
        attended = askbind.bound_attended(provisional, "toolu_basis_2", doc["questions_sha256"], "asset", at(5))
        self.assertEqual(self.problem(attended), "used_missing")

    def test_missing_files(self):
        attended = self.bound()
        os.remove(askbind.answers_used_path(self.home.deps, SID, "toolu_basis_1"))
        self.assertEqual(self.problem(attended), "used_missing")
        os.remove(askbind.answer_path(self.home.deps, SID, "toolu_basis_1"))
        self.assertEqual(self.problem(attended), "record_missing")

    def test_record_time_uses_the_clock_width(self):
        # 記録の時刻（端末の時計）だけに幅を置く。使用済みの印と結び付けの時刻（仮想マシンの時計）には置かない
        attended = self.bound(seconds=2)
        self.assertEqual(self.problem(attended, window_at=at(2)), None)
        self.assertEqual(self.problem(attended, window_at=at(3)), "before_window")
        self.setUp()
        doc = self.write("toolu_basis_3", -3)
        askbind.mark_used(self.home.deps, SID, "toolu_basis_3", lib.RUN_ID, "asset")
        provisional = {"value": "undetermined", "reason": "attended_missing", "provisional": True}
        late = askbind.bound_attended(provisional, "toolu_basis_3", doc["questions_sha256"], "asset", at(0))
        self.assertEqual(self.problem(late, skew=0), "before_window")
        self.assertIsNone(self.problem(late, skew=5))


if __name__ == "__main__":
    unittest.main()
