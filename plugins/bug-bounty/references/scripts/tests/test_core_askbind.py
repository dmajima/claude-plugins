# core/askbind（AskUserQuestion の問の正規形とハッシュ・回答の 1 件分・回答の記録と使用済みの印・結び付け）の L1（LD-86 の (1)(3)(4)）
# - 問の正規形: 5 欄を問と選択肢の順のまま・欠けた欄と型の違いは作らない・ほかの欄は入れない（ask make の question_hash と同じ値）
# - 回答の 1 件分: 表 tables/ld86_answer_items.json（フックの側の answer_item と B12 の側の selection_item の一致・不一致）
# - 記録の形・置き場所・O_EXCL の使用済みの印・bind の理由（no_session・missing・duplicate・used・mismatch）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import askbind, jsonio, paths, safe_io  # noqa: E402

SID = "sess-askbind-1"
TABLE = lib.load_table("ld86_answer_items.json")


def question(name):
    return copy.deepcopy(TABLE["questions"][name])


def expected_item(q, expect):
    other = expect["other"]
    return {
        "question_sha256": jsonio.sha256_hex(q["question"]),
        "kind": expect["kind"],
        "labels": list(expect["labels"]),
        "other_sha256": None if other is None else jsonio.sha256_hex(other),
    }


def at(seconds):
    return jsonio.iso_utc(lib.NOW + timedelta(seconds=seconds))


class Canonical(unittest.TestCase):
    """問の正規形（5 欄・順序どおり・欄を省かない）"""

    def test_fields_and_hash_match_ask_make(self):
        questions = [question("single"), question("multi")]
        canon = askbind.canonical_questions(questions)
        self.assertEqual([sorted(item) for item in canon], [["header", "multiSelect", "options", "question"]] * 2)
        self.assertEqual(sorted(canon[1]["options"][0]), ["description", "label"])
        # ask make が出す questions（5 欄だけ）の正規化 JSON の SHA-256 と同じ値（question_hash を変えない）
        self.assertEqual(askbind.questions_sha256(questions), jsonio.sha256_obj(questions))

    def test_extra_fields_are_left_out_and_listed(self):
        questions = [question("single")]
        plain = askbind.questions_sha256(questions)
        questions[0]["preview"] = "x"
        questions[0]["options"][1]["preview"] = "y"
        self.assertEqual(askbind.questions_sha256(questions), plain)
        self.assertEqual(askbind.unknown_fields(questions), ["questions[0].preview", "questions[0].options[1].preview"])
        self.assertEqual(askbind.unknown_fields([question("single")]), [])

    def test_missing_or_mistyped_fields_are_refused(self):
        for name in askbind.QUESTION_FIELDS:
            with self.subTest(missing=name):
                q = question("single")
                del q[name]
                with self.assertRaises(askbind.AskShapeError):
                    askbind.questions_sha256([q])
        for name in askbind.OPTION_FIELDS:
            with self.subTest(missing_option=name):
                q = question("single")
                del q["options"][0][name]
                with self.assertRaises(askbind.AskShapeError):
                    askbind.questions_sha256([q])
        bad = (
            ("multiSelect", "false"),
            ("multiSelect", 0),
            ("question", None),
            ("header", 12),
            ("options", []),
            ("options", "中止"),
            ("options", ["中止"]),
        )
        for name, value in bad:
            with self.subTest(name=name, value=value):
                q = question("single")
                q[name] = value
                with self.assertRaises(askbind.AskShapeError):
                    askbind.questions_sha256([q])
        for value in ([], {}, None, "x", [question("single")] * (askbind.MAX_QUESTIONS + 1)):
            with self.subTest(questions=str(value)[:30]):
                with self.assertRaises(askbind.AskShapeError):
                    askbind.questions_sha256(value)

    def test_order_and_every_field_change_the_hash(self):
        base = [question("single"), question("multi")]
        digest = askbind.questions_sha256(base)
        changes = []
        swapped = copy.deepcopy(base)
        swapped.reverse()
        changes.append(swapped)
        options = copy.deepcopy(base)
        options[0]["options"].reverse()
        changes.append(options)
        for path in (("question",), ("header",), ("multiSelect",)):
            changed = copy.deepcopy(base)
            value = changed[0][path[0]]
            changed[0][path[0]] = (not value) if isinstance(value, bool) else value + "。"
            changes.append(changed)
        for name in askbind.OPTION_FIELDS:
            changed = copy.deepcopy(base)
            changed[0]["options"][1][name] += "（変更）"
            changes.append(changed)
        dropped = copy.deepcopy(base)
        dropped[1]["options"] = dropped[1]["options"][:2]
        changes.append(dropped)
        for index, changed in enumerate(changes):
            with self.subTest(change=index):
                self.assertNotEqual(askbind.questions_sha256(changed), digest)


class AnswerItems(unittest.TestCase):
    """回答の 1 件分（表）"""

    def test_ld86_answer_item_rows(self):
        for row in TABLE["rows"]:
            with self.subTest(row=row["id"]):
                q = question(row["question"])
                hook = askbind.answer_item(q, row["raw"])
                self.assertEqual(hook, expected_item(q, row["expect"]))
                inbox = row["inbox"]
                side = askbind.selection_item(q, inbox["selected"], inbox["other"])
                if row.get("inbox_match", True):
                    self.assertEqual(side, hook)
                else:
                    self.assertNotEqual(side, hook)

    def test_other_text_is_not_kept(self):
        q = question("single")
        item = askbind.answer_item(q, "秘密の自由記入 0123")
        self.assertNotIn("秘密の自由記入", json.dumps(item, ensure_ascii=False))
        self.assertEqual(item["other_sha256"], jsonio.sha256_hex("秘密の自由記入 0123"))

    def test_selection_item_refuses_unknown_labels(self):
        q = question("single")
        for selected in (["発行していない選択肢"], ["中止", "中止"], ["中止", "実行（外部照会なし・#abcd）"], "中止", [1]):
            with self.subTest(selected=selected):
                with self.assertRaises(askbind.AskShapeError):
                    askbind.selection_item(q, selected, None)

    def test_answer_items_map(self):
        questions = [question("single"), question("multi")]
        answers = {questions[0]["question"]: "中止", questions[1]["question"]: "AI サービスでの処理"}
        items = askbind.answer_items(questions, answers)
        self.assertEqual([item["kind"] for item in items], ["label", "labels"])
        # 回答の無い問は none
        self.assertEqual(askbind.answer_items(questions, {questions[0]["question"]: "中止"})[1]["kind"], "none")
        for bad in ({"別の問": "中止"}, {questions[0]["question"]: ["中止"]}, [("x", "y")], None):
            with self.subTest(answers=str(bad)[:30]):
                with self.assertRaises(askbind.AskShapeError):
                    askbind.answer_items(questions, bad)
        twins = [question("single"), question("single")]
        with self.assertRaises(askbind.AskShapeError):
            askbind.answer_items(twins, {})


class Records(unittest.TestCase):
    """回答の記録の形"""

    def record(self, **changes):
        questions = [question("single"), question("multi")]
        answers = {questions[0]["question"]: "実行（外部照会なし・#abcd）", questions[1]["question"]: "AI サービスでの処理, 確認中"}
        doc = askbind.build_record("toolu_01ABCdef-_9", at(5), questions, answers, "tool_input.answers")
        doc.update(changes)
        return doc

    def test_build_record_shape(self):
        doc = self.record()
        self.assertEqual(sorted(doc), ["answers", "questions_sha256", "recorded_at", "schema", "source", "tool_use_id"])
        self.assertEqual(doc["schema"], askbind.RECORD_SCHEMA)
        self.assertEqual([item["kind"] for item in doc["answers"]], ["label", "other"])
        self.assertEqual(doc["answers"][1]["labels"], ["AI サービスでの処理"])
        self.assertEqual(askbind.validate_record(doc), [])
        self.assertNotIn("確認中", json.dumps(doc, ensure_ascii=False))

    def test_build_record_refuses_bad_inputs(self):
        questions = [question("single")]
        for tool_use_id, recorded_at, source in (
            ("../x", at(1), "tool_input.answers"),
            (".hidden", at(1), "tool_input.answers"),
            ("toolu_1", "2026-11-23", "tool_input.answers"),
            ("toolu_1", at(1), "model"),
        ):
            with self.subTest(tool_use_id=tool_use_id, source=source):
                with self.assertRaises(askbind.AskShapeError):
                    askbind.build_record(tool_use_id, recorded_at, questions, {}, source)

    def test_validate_record_kind_combinations(self):
        sha = "a" * 64
        bad_items = (
            {"kind": "label", "labels": [], "other_sha256": None},
            {"kind": "label", "labels": ["中止"], "other_sha256": sha},
            {"kind": "labels", "labels": [], "other_sha256": None},
            {"kind": "other", "labels": [], "other_sha256": None},
            {"kind": "none", "labels": ["中止"], "other_sha256": None},
            {"kind": "none", "labels": [], "other_sha256": sha},
            {"kind": "labels", "labels": ["A", "A"], "other_sha256": None},
            {"kind": "maybe", "labels": [], "other_sha256": None},
        )
        for index, item in enumerate(bad_items):
            with self.subTest(item=index):
                doc = self.record()
                doc["answers"][0] = dict(item, question_sha256=doc["answers"][0]["question_sha256"])
                self.assertTrue(askbind.validate_record(doc))
        for name, value in (("schema", "bb.answer-record/2"), ("source", "x"), ("questions_sha256", "z" * 64), ("answers", []), ("extra", 1)):
            with self.subTest(name=name):
                self.assertTrue(askbind.validate_record(self.record(**{name: value})))


class Storage(unittest.TestCase):
    """置き場所・読み書き・使用済みの印・結び付け（一時のホームの制御面）"""

    def setUp(self):
        self.home = lib.Home()
        safe_io.ensure_dir(paths.session_dir(self.home.deps, SID), self.home.roots)
        self.questions = [question("single")]
        self.digest = askbind.questions_sha256(self.questions)
        self.issued_at = at(0)
        # 窓の確認の時刻（実行の状態の hook.at）。いまの時刻は記録の時刻より後（B12 は利用者が答えた後に走る）
        self.window_at = at(0)
        self.home.clock.advance(1000)

    def tearDown(self):
        self.home.close()

    def write(self, tool_use_id, raw, seconds=5, questions=None):
        questions = questions or self.questions
        answers = {} if raw is None else {questions[0]["question"]: raw}
        doc = askbind.build_record(tool_use_id, at(seconds), questions, answers, "tool_input.answers")
        self.assertTrue(askbind.write_record(self.home.deps, SID, doc))
        return doc

    def expected(self, selected, other=None):
        return [askbind.selection_item(self.questions[0], selected, other)]

    def bind(self, expected, sid=SID, issued_at=None):
        return askbind.bind(self.home.deps, sid, self.digest, issued_at or self.issued_at, self.window_at, expected, lib.RUN_ID, "approve")

    def test_paths(self):
        base = paths.session_dir(self.home.deps, SID)
        self.assertEqual(askbind.answer_path(self.home.deps, SID, "toolu_1"), os.path.join(base, "answers", "toolu_1.json"))
        self.assertEqual(askbind.answers_used_path(self.home.deps, SID, "toolu_1"), os.path.join(base, "answers-used", "toolu_1.json"))
        for bad in ("../x", "a/b", "a.json", "", "x" * 129):
            with self.subTest(tool_use_id=bad):
                with self.assertRaises(ValueError):
                    askbind.answer_path(self.home.deps, SID, bad)

    def test_write_is_exclusive_and_read_back(self):
        doc = self.write("toolu_1", "中止")
        self.assertFalse(askbind.write_record(self.home.deps, SID, dict(doc, recorded_at=at(9))))
        self.assertEqual(askbind.read_record(self.home.deps, SID, "toolu_1"), doc)
        self.assertEqual(askbind.list_records(self.home.deps, SID), [doc])
        with self.assertRaises(askbind.AskShapeError):
            askbind.write_record(self.home.deps, SID, dict(doc, tool_use_id="toolu_2", source="model"))

    def test_unreadable_and_mismatched_records_are_ignored(self):
        folder = askbind.answers_dir(self.home.deps, SID)
        safe_io.ensure_dir(folder, self.home.roots)
        good = self.write("toolu_good", "中止")
        safe_io.write_bytes(os.path.join(folder, "toolu_broken.json"), b"{not json", self.home.roots)
        safe_io.write_json(os.path.join(folder, "toolu_renamed.json"), dict(good, tool_use_id="toolu_other"), self.home.roots)
        safe_io.write_json(os.path.join(folder, "bad.name.json"), dict(good, tool_use_id="bad.name"), self.home.roots)
        safe_io.write_json(os.path.join(folder, "toolu_shape.json"), dict(good, tool_use_id="toolu_shape", extra=1), self.home.roots)
        safe_io.write_bytes(os.path.join(folder, "toolu_note.txt"), b"x", self.home.roots)
        self.assertEqual([doc["tool_use_id"] for doc in askbind.list_records(self.home.deps, SID)], ["toolu_good"])

    def test_link_record_is_not_read(self):
        target = os.path.join(self.home.root, "outside.json")
        doc = askbind.build_record("toolu_link", at(5), self.questions, {self.questions[0]["question"]: "中止"}, "tool_input.answers")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(doc, ensure_ascii=False))
        folder = askbind.answers_dir(self.home.deps, SID)
        safe_io.ensure_dir(folder, self.home.roots)
        try:
            os.symlink(target, os.path.join(folder, "toolu_link.json"))
        except (OSError, NotImplementedError):
            self.skipTest("環境: シンボリックリンクを作れない")
        self.assertIsNone(askbind.read_record(self.home.deps, SID, "toolu_link"))
        self.assertEqual(askbind.list_records(self.home.deps, SID), [])

    def test_bind_marks_used_once(self):
        self.write("toolu_1", "実行（外部照会なし・#abcd）")
        expected = self.expected(["実行（外部照会なし・#abcd）"])
        doc, why = self.bind(expected)
        self.assertEqual((doc["tool_use_id"], why), ("toolu_1", None))
        self.assertTrue(askbind.is_used(self.home.deps, SID, "toolu_1"))
        marker = safe_io.read_json(askbind.answers_used_path(self.home.deps, SID, "toolu_1"))
        self.assertEqual(
            marker,
            {"schema": askbind.USED_SCHEMA, "tool_use_id": "toolu_1", "run_id": lib.RUN_ID, "step": "approve", "used_at": at(1000), "reason": "bound"},
        )
        self.assertEqual(self.bind(expected), (None, "used"))
        self.assertFalse(askbind.mark_used(self.home.deps, SID, "toolu_1", lib.RUN_ID, "approve"))

    def test_bind_reasons(self):
        approve = ["実行（外部照会なし・#abcd）"]
        self.assertEqual(self.bind(self.expected(approve), sid=None), (None, "no_session"))
        self.assertEqual(self.bind(self.expected(approve), sid="."), (None, "no_session"))
        self.assertEqual(self.bind(self.expected(approve)), (None, "missing"))
        # 発行の時刻より前の記録は数えない（ask make の後の回答だけ。ミリ秒が同じ発行の時刻ちょうどは数える）
        self.write("toolu_old", "実行（外部照会なし・#abcd）", seconds=-0.001)
        self.write("toolu_older", "実行（外部照会なし・#abcd）", seconds=-30)
        self.assertEqual(self.bind(self.expected(approve)), (None, "missing"))
        # 今より後の時刻の記録（窓の前に置いた未来の記録）と、窓の確認より前の記録は数えない（LD-95 の (4)）
        self.write("toolu_future", "実行（外部照会なし・#abcd）", seconds=1000.001)
        self.assertEqual(self.bind(self.expected(approve)), (None, "missing"))
        self.window_at = at(3)
        self.write("toolu_before_window", "実行（外部照会なし・#abcd）", seconds=2)
        self.assertEqual(self.bind(self.expected(approve)), (None, "missing"))
        self.window_at = at(0)
        self.assertEqual(self.bind(self.expected(approve))[0]["tool_use_id"], "toolu_before_window")
        # 問のハッシュが違う記録（モデルが問を変えて出した）も数えない
        self.issued_at = at(10)
        changed = [question("single")]
        changed[0]["question"] += "（言い換え）"
        self.write("toolu_changed", "実行（外部照会なし・#abcd）", seconds=15, questions=changed)
        self.assertEqual(self.bind(self.expected(approve)), (None, "missing"))
        # 利用者の回答は「中止」。inbox の「実行」は一致しない（使用済みの印も作らない）
        self.write("toolu_user", "中止", seconds=15)
        self.assertEqual(self.bind(self.expected(approve)), (None, "mismatch"))
        self.assertFalse(askbind.is_used(self.home.deps, SID, "toolu_user"))
        self.assertEqual(self.bind(self.expected(["中止"]))[0]["tool_use_id"], "toolu_user")
        # 同じ発行に 2 件の記録（同じ質問を 2 回出した）は選ばせない
        self.issued_at = at(100)
        self.write("toolu_a", "中止", seconds=110)
        self.write("toolu_b", "実行（外部照会なし・#abcd）", seconds=120)
        self.assertEqual(self.bind(self.expected(approve)), (None, "duplicate"))
        self.assertEqual(self.bind(self.expected(["中止"])), (None, "duplicate"))
        # 使用済みの印が先にある（リンクやフォルダでも）なら使用済み
        self.issued_at = at(200)
        self.write("toolu_c", "中止", seconds=210)
        safe_io.ensure_dir(os.path.join(askbind.answers_used_dir(self.home.deps, SID), "toolu_c.json"), self.home.roots)
        self.assertEqual(self.bind(self.expected(["中止"])), (None, "used"))

    def test_used_records_do_not_count_as_duplicates(self):
        # 使用済みの記録は数えない（同じ時刻に発行し直した質問の、使い終えた前の回答で止めない）。未使用が 1 件なら結び付ける
        self.write("toolu_first", "中止")
        self.assertEqual(self.bind(self.expected(["中止"]))[0]["tool_use_id"], "toolu_first")
        self.write("toolu_second", "実行（外部照会なし・#abcd）")
        doc, why = self.bind(self.expected(["実行（外部照会なし・#abcd）"]))
        self.assertEqual((doc["tool_use_id"], why), ("toolu_second", None))
        self.assertEqual(self.bind(self.expected(["実行（外部照会なし・#abcd）"])), (None, "used"))

    def test_unparsed_multi_answer_is_not_bound(self):
        # 区切りが ", " でない複数選択の回答（label を含むのに分けられない）は、選択を落とさないよう結び付けない（LD-95 の (1)）
        self.questions = [question("multi")]
        self.digest = askbind.questions_sha256(self.questions)
        doc = self.write("toolu_multi", "AI サービスでの処理,個人データの取り決め")
        self.assertEqual(doc["answers"][0]["kind"], "unparsed")
        for selected, other in ((["AI サービスでの処理", "個人データの取り決め"], None), ([], "AI サービスでの処理,個人データの取り決め")):
            with self.subTest(selected=selected):
                self.assertEqual(self.bind(self.expected(selected, other)), (None, "unparsed"))
        self.assertFalse(askbind.is_used(self.home.deps, SID, "toolu_multi"))

    def test_discard_marks_previous_answers_reissued(self):
        # 同じ step の質問を出し直すとき、前の発行への未使用の記録を使用済み（reissued）にする（LD-95 の (5)）
        self.write("toolu_p1", "中止", seconds=5)
        self.write("toolu_p2", "実行（外部照会なし・#abcd）", seconds=6)
        self.write("toolu_bound", "中止", seconds=7)
        self.assertTrue(askbind.mark_used(self.home.deps, SID, "toolu_bound", lib.RUN_ID, "approve"))
        self.write("toolu_before", "中止", seconds=-1)
        discarded = askbind.discard(self.home.deps, SID, self.digest, self.issued_at, self.window_at, lib.RUN_ID, "approve")
        self.assertEqual(discarded, ["toolu_p1", "toolu_p2"])
        for tool_use_id in discarded:
            marker = safe_io.read_json(askbind.answers_used_path(self.home.deps, SID, tool_use_id))
            self.assertEqual(marker["reason"], "reissued")
        self.assertEqual(safe_io.read_json(askbind.answers_used_path(self.home.deps, SID, "toolu_bound"))["reason"], "bound")
        self.assertFalse(askbind.is_used(self.home.deps, SID, "toolu_before"))
        self.assertEqual(self.bind(self.expected(["中止"])), (None, "used"))
        self.assertEqual(askbind.discard(self.home.deps, SID, self.digest, self.issued_at, self.window_at, lib.RUN_ID, "approve"), [])
        self.assertEqual(askbind.discard(self.home.deps, None, self.digest, self.issued_at, self.window_at, lib.RUN_ID, "approve"), [])

    def test_bind_with_bad_issued_time_is_missing(self):
        self.write("toolu_1", "中止")
        self.assertEqual(self.bind(self.expected(["中止"]), issued_at="2026-11-23"), (None, "missing"))


if __name__ == "__main__":
    unittest.main()
