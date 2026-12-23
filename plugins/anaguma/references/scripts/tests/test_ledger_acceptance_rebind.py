"""受容の採用（B21）の対話の判定の照らし直しの L1（LD-128 の (5) の L-2・12-desktop-cowork-design の 3.2.2 の 6）。

- B21 は state の attended を直に読まず、scope.checked_attended を通した scope.attended_value で対話かを決める
- 確認中から結び付きで上がった対話（attended_bound）は、根拠（回答の記録・使用済みの印・有効な診断区間）があるときだけ対話で、
  B12 の回答（acceptance-answer.json）の確かめた項目を 2 回目の B21 が採用する
- 根拠が消えた・変わった（回答の記録が無い・中身が違う・使用済みの印が無い・別の実行の印・診断区間が終わった）ときは、確認中に戻した
  state で判定し、2 回目の B21 は採用しない（受容は効かないまま）。戻した値を state.json に書く
- CLI（"1" の対話）と非対話の形は今のまま（test_ledger_acceptance.AcceptanceQuestion の流れ）
材料は test_ledger_acceptance.py の FlowBase で作る（通信をしない）
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]
_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import test_ledger_acceptance as tla  # noqa: E402
import scope as scope_pkg  # noqa: E402
from core import askbind, jsonio, paths, safe_io, window  # noqa: E402

SID = "sess-accept-rebind-01"
TOOL_USE_ID = "toolu_accept_rebind_01"
QUESTION = "対象の区分を選んでください（試験）"
QUESTIONS = [
    {
        "question": QUESTION,
        "header": "対象の区分",
        "options": [{"label": "自身・自社の資産（試験）", "description": "試験の選択肢"}, {"label": "顧客の資産（試験）", "description": "試験の選択肢"}],
        "multiSelect": False,
    }
]
ANSWERS = {QUESTION: "自身・自社の資産（試験）"}
PROVISIONAL = {"value": "undetermined", "reason": "attended_missing", "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True}


class BoundAcceptance(tla.FlowBase):
    def fid(self, number):
        return "BB-%s-%04d" % (self.env.key[:8], number)

    def bind(self):
        """診断区間を始め、確認中の最初の問の回答がフックの記録と結び付いて対話（attended_bound）に上がった state を置く
        （回答の記録・B12 の使用済みの印・診断区間の確認の時刻はどれも診断区間を始めた後）"""
        deps = self.env.deps
        run_id = self.env.run_id
        opened = jsonio.iso_utc(self.env.clock.now())
        root = safe_io.to_slash(self.env.tmp)
        venv = {"python": root + "/venv/Scripts/python.exe", "pyvenv_cfg": root + "/venv/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(deps, run_id)),
            "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
            "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}
        window.create_window(deps, SID, run_id, "audit", venv, root + "/plugin/references/scripts/entry/bb.sh", work, capability)
        self.env.clock.advance(seconds=1)
        record = askbind.build_record(TOOL_USE_ID, jsonio.iso_utc(self.env.clock.now()), QUESTIONS, ANSWERS, "tool_input.answers")
        self.assertTrue(askbind.write_record(deps, SID, record))
        self.assertTrue(askbind.mark_used(deps, SID, TOOL_USE_ID, run_id, "asset"))
        attended = askbind.bound_attended(PROVISIONAL, TOOL_USE_ID, askbind.questions_sha256(QUESTIONS), "asset", jsonio.iso_utc(self.env.clock.now()))
        state = window.load_state(deps, run_id)
        state.update({"session_id": SID, "hook": {"status": "confirmed", "detail": None, "at": opened}, "attended": attended})
        window.save_state(deps, run_id, state)
        self.assertIsNone(scope_pkg.bound_problem(deps, window.load_state(deps, run_id)))

    def first_round(self):
        """提案（High 2 件・Medium 1 件）→ 1 回目の B21（候補）→ B12 の回答（0003 と「High 未満をまとめて採用」）"""
        from scope import ask

        self.propose([self.entry(1), self.entry(3), self.entry(2)])
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["status"]), ("checked", "ok"))
        self.assertEqual([item["key"] for item in envelope["data"]["candidates"]], [self.fid(3), self.fid(1)])
        self.env.clock.advance(seconds=30)
        ask.write_acceptance_answer(self.env.deps, self.env.run_id, "interactive", "d" * 64, {"acceptance": {"codes": ["accept:" + self.fid(3), "lower_all"]}})

    def break_basis(self, how):
        deps = self.env.deps
        if how == "record_removed":
            os.remove(askbind.answer_path(deps, SID, TOOL_USE_ID))
        elif how == "record_changed":
            os.remove(askbind.answer_path(deps, SID, TOOL_USE_ID))
            changed = [dict(QUESTIONS[0], header="書き換えた見出し")]
            record = askbind.build_record(TOOL_USE_ID, jsonio.iso_utc(self.env.clock.now()), changed, {QUESTION: "自身・自社の資産（試験）"}, "tool_input.answers")
            self.assertTrue(askbind.write_record(deps, SID, record))
        elif how == "used_removed":
            os.remove(askbind.answers_used_path(deps, SID, TOOL_USE_ID))
        elif how == "used_other_run":
            os.remove(askbind.answers_used_path(deps, SID, TOOL_USE_ID))
            self.assertTrue(askbind.mark_used(deps, SID, TOOL_USE_ID, "r20261101T000000Z-0a0b0c0d", "asset"))
        elif how == "window_closed":
            window.close_window(deps, SID)
        else:
            raise AssertionError(how)

    def test_bound_with_basis_adopts(self):
        # 根拠のある attended_bound は対話: 2 回目の B21 が確かめた項目を採用する
        self.bind()
        self.first_round()
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 2))
        states = self.states()[0]
        self.assertEqual((states["0003"], states["0002"], states["0001"]), ("accepted", "accepted", "open"))
        self.assertTrue(askbind.is_bound(window.load_state(self.env.deps, self.env.run_id)["attended"]))

    def test_lost_basis_does_not_adopt(self):
        expected = {
            "record_removed": "record_missing",
            "record_changed": "record_missing",
            "used_removed": "used_missing",
            "used_other_run": "used_missing",
            "window_closed": "window_closed",
        }
        for how, problem in expected.items():
            with self.subTest(how=how):
                self.env.close()
                self.setUp()
                self.bind()
                self.first_round()
                self.break_basis(how)
                envelope = self.b21()
                # 確認中に戻した state で判定し、採用しない（受容は未確認のまま・台帳の状態は変わらない）
                self.assertEqual(envelope["data"]["phase"], "checked")
                self.assertEqual(envelope["data"]["candidates"], [])
                states = self.states()[0]
                self.assertEqual((states["0003"], states["0002"], states["0001"]), ("open", "open", "open"))
                attended = window.load_state(self.env.deps, self.env.run_id)["attended"]
                self.assertEqual((attended["value"], attended["provisional"], attended["rebind_failed"]), ("undetermined", True, problem))
                self.assertFalse(askbind.claims_bound(attended))

    def test_cli_and_non_interactive_shapes_are_unchanged(self):
        # CLI の対話（"1"。attended_bound でない interactive）は照らし直しで変わらず、採用する。非対話は今のとおり採用しない
        self.first_round()
        before = window.load_state(self.env.deps, self.env.run_id)["attended"]
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["confirmed"]), ("applied", 2))
        self.assertEqual(window.load_state(self.env.deps, self.env.run_id)["attended"], before)
        self.env.close()
        self.setUp()
        self.env.set_attended("non_interactive")
        self.propose([self.entry(1)])
        envelope = self.b21()
        self.assertEqual((envelope["data"]["phase"], envelope["data"]["status"]), ("checked", "non_interactive"))
        self.env.clock.advance(seconds=30)
        self.answer_doc([self.fid(1)])
        envelope = self.b21()
        self.assertEqual(envelope["data"]["phase"], "checked")
        self.assertEqual(self.states()[0]["0001"], "open")

    def answer_doc(self, confirmed):
        """対話の回答の記録を直に置く（非対話の実行に置かれた対話の回答。test_ledger_acceptance と同じ形）"""
        from ledger import acceptance

        doc = {
            "schema": acceptance.ANSWER_SCHEMA,
            "run_id": self.env.run_id,
            "mode": "interactive",
            "question_hash": "d" * 64,
            "confirmed": list(confirmed),
            "unconfirmed": [],
            "overflow": 0,
            "at": jsonio.iso_utc(self.env.clock.now()),
        }
        with open(acceptance.answer_path(self.env.deps, self.env.run_id), "wb") as handle:
            handle.write(jsonio.jsonl_line(doc))


if __name__ == "__main__":
    unittest.main()
