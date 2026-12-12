# core/askbind の対話の昇格の根拠（12-desktop-cowork-design の 3.2.2 の 6・LD-113 の (3)(5)）の L1
# - basis_problem（attended_bound の根拠）: 形・回答の記録・使用済みの印（B12 の結び付け・この実行・step）・診断区間の確認より後
#   （記録の時刻に幅を置かない）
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
from core import askbind, jsonio, paths, safe_io  # noqa: E402

SID = "sess-boundary-1"
QUESTIONS = [
    {
        "question": "① 診断する対象の区分を選んでください",
        "header": "対象の区分",
        "options": [{"label": "分からない", "description": "診断しません"}, {"label": "自社", "description": "自社の資産"}],
        "multiSelect": False,
    }
]


def at(seconds):
    return jsonio.iso_utc(lib.NOW + timedelta(seconds=seconds))


class Base(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()
        self.addCleanup(self.home.close)
        safe_io.ensure_dir(paths.session_dir(self.home.deps, SID), self.home.roots)

    def write(self, tool_use_id, seconds):
        doc = askbind.build_record(tool_use_id, at(seconds), QUESTIONS, {QUESTIONS[0]["question"]: "自社"}, "tool_input.answers")
        self.assertTrue(askbind.write_record(self.home.deps, SID, doc))
        return doc


class Basis(Base):
    """attended_bound の根拠の照らし直し（scope が診断区間の印を照らした後に呼ぶ部分）"""

    def bound(self, tool_use_id="toolu_basis_1", seconds=5, step="asset"):
        doc = self.write(tool_use_id, seconds)
        self.home.clock.advance(seconds)
        askbind.mark_used(self.home.deps, SID, tool_use_id, lib.RUN_ID, step)
        provisional = {"value": "undetermined", "reason": "attended_empty", "code": "MODE_UNDETERMINED", "entrypoint": "x", "provisional": True}
        return askbind.bound_attended(provisional, tool_use_id, doc["questions_sha256"], step, at(seconds))

    def problem(self, attended, window_at=None, run_id=None):
        return askbind.basis_problem(self.home.deps, SID, attended, window_at or at(0), run_id or lib.RUN_ID)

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

    def test_record_time_before_the_window(self):
        # 診断区間の確認の時刻ちょうどの記録は根拠になり、1 秒でも前の記録は根拠にならない（幅を置かない）
        attended = self.bound(seconds=2)
        self.assertEqual(self.problem(attended, window_at=at(2)), None)
        self.assertEqual(self.problem(attended, window_at=at(3)), "before_window")
        self.setUp()
        doc = self.write("toolu_basis_3", -3)
        askbind.mark_used(self.home.deps, SID, "toolu_basis_3", lib.RUN_ID, "asset")
        provisional = {"value": "undetermined", "reason": "attended_missing", "provisional": True}
        late = askbind.bound_attended(provisional, "toolu_basis_3", doc["questions_sha256"], "asset", at(0))
        self.assertEqual(self.problem(late), "before_window")


if __name__ == "__main__":
    unittest.main()
