# AskUserQuestion の検査と回答の記録の試験（LD-86 の (1)(2)・LD-95 の (2)(3)。hooks/guard.py の ask_check・decide_answer と
# guard.sh の guard_ask_ok）
# - LD-86 の (2)・LD-95 の (3): 診断区間の中の AskUserQuestion は高速経路から外し、python の段で answers・annotations の欄（利用者の回答を
#   入れる欄）がある呼び出しを止める（deny.ask_answers）。ほかの欄は許可する欄の一覧（直下は questions、問は question・header・
#   options・multiSelect、選択肢は label・description）で縛り、外の欄・形の違いは止める（deny.ask_fields）。封印のモードでは
#   bash の段が、許可する欄だけで問の正規形の並びの入力だけを通す（python の段より保守的）
# - LD-86 の (1)・LD-95 の (2): PostToolUse（matcher は AskUserQuestion）: そのセッションが診断区間の中にあって、hook.jsonl に同じ
#   tool_use_id の allow.ask（PreToolUse の判定）があるときだけ、問の正規形の SHA-256・選ばれた回答（label か、自由記入の SHA-256）・
#   tool_use_id・時刻を control/{sid}/answers/{tool_use_id}.json に書く。回答は入力の answers を先に見て、無ければ tool_response から
#   取る。どちらからも取れない・形が違えば記録しない。自由記入と問の本文は残さない
# - LD-129 の (5): 回答の値は文字列（CLI）か文字列の配列（Desktop の Code の面の複数選択。自由記入が先頭）。配列は要素ごとに label と
#   照らし、分けられない配列と 1 つだけ選ぶ問への配列は unparsed で記録する（B12 が結び付けない）
# 制御面は一時のホームに作る（利用者のホーム側の基点に触れない）。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import askbind, envpolicy, jsonio, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"
FREE_TEXT = "自由記入の本文（記録に残してはならない）"
QUESTIONS = [
    {"question": "この宛先で実施しますか（https://staging.example.com:443・検証環境・2 件・#ab12）", "header": "承認",
     "options": [{"label": "実施する", "description": "計画どおり送る"}, {"label": "実施しない", "description": "送らない"}], "multiSelect": False},
    {"question": "確かめる層を選んでください", "header": "層",
     "options": [{"label": "ヘッダ", "description": "h"}, {"label": "本文", "description": "b"}, {"label": "状態", "description": "s"}], "multiSelect": True},
]
# Desktop の Code の面の観測の問（複数選択の回答が ["自由記入のテスト", "りんご", "ぶどう"] の配列で来た問。LD-129 の (5)）
DESKTOP_Q = {"question": "[BBV_D] 複数選択の確認です", "header": "複数",
             "options": [{"label": "りんご", "description": "1 つめの選択肢"}, {"label": "みかん", "description": "2 つめの選択肢"},
                         {"label": "ぶどう", "description": "3 つめの選択肢"}], "multiSelect": True}


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


def hook_input(tool, tool_input, event="PreToolUse", sid=SID, tool_use_id="toolu_01", **extra):
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default", "hook_event_name": event,
            "tool_name": tool, "tool_input": tool_input, "tool_use_id": tool_use_id}
    data.update(extra)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class AskBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-ask-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.allow = guard.load_allowlist()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_window(self):
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, RUN)),
            "inbox": safe_io.to_slash(paths.inbox_dir(self.deps, RUN)),
            "workspace": safe_io.to_slash(paths.workspace_dir(self.deps, RUN)),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        return window.create_window(self.deps, SID, RUN, "retest", venv, ENTRY, work, capability)


# ---- LD-86 の (2)・LD-95 の (3) PreToolUse の回答の欄と、許可する欄の一覧 ----

OPTION_PREVIEW = [{"label": "実施する", "description": "d", "preview": "## 見た目の文"}, {"label": "実施しない", "description": "d"}]
ASK_ROWS = (
    # (名前, tool_input, 止める符号〔None は通す〕)
    ("plain", {"questions": QUESTIONS}, None),
    ("empty-questions", {"questions": []}, None),
    # 欄の一部が無い問・選択肢は止めない（一覧は上限。正規形にできない問は記録のフックが記録しない）
    ("no-multiselect", {"questions": [{"question": "q", "header": "h", "options": [{"label": "a"}]}]}, None),
    ("answers", {"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: "実施する"}}, "deny.ask_answers"),
    ("answers-empty", {"questions": QUESTIONS, "answers": {}}, "deny.ask_answers"),
    ("annotations", {"questions": QUESTIONS, "annotations": {}}, "deny.ask_answers"),
    ("both", {"questions": QUESTIONS, "answers": {}, "annotations": {}}, "deny.ask_answers"),
    ("answers-null", {"questions": QUESTIONS, "answers": None}, "deny.ask_answers"),
    # 回答の欄とほかの外の欄の両方があれば、回答の欄の符号
    ("answers-and-metadata", {"questions": QUESTIONS, "answers": {}, "metadata": {}}, "deny.ask_answers"),
    # 一覧の外の欄（観測していない欄）は、問のハッシュに入らないので止める
    ("metadata", {"questions": QUESTIONS, "metadata": {"source": "x"}}, "deny.ask_fields"),
    ("preview", {"questions": [dict(QUESTIONS[0], options=OPTION_PREVIEW)]}, "deny.ask_fields"),
    ("question-extra", {"questions": [dict(QUESTIONS[0], preview="x")]}, "deny.ask_fields"),
    # 欄の名前は層ごと（直下に問の欄・選択肢の欄は置けない。問に選択肢の欄は置けない）
    ("label-top", {"questions": QUESTIONS, "label": "x"}, "deny.ask_fields"),
    ("question-top", {"questions": QUESTIONS, "question": "x"}, "deny.ask_fields"),
    ("label-in-question", {"questions": [dict(QUESTIONS[0], label="x")]}, "deny.ask_fields"),
    ("questions-in-option", {"questions": [dict(QUESTIONS[0], options=[{"label": "a", "description": "d", "questions": []}])]}, "deny.ask_fields"),
    # 形の違い
    ("no-questions", {}, "deny.ask_fields"),
    ("questions-not-list", {"questions": {"question": "q"}}, "deny.ask_fields"),
    ("question-not-object", {"questions": ["q"]}, "deny.ask_fields"),
    ("options-not-list", {"questions": [dict(QUESTIONS[0], options={"label": "a"})]}, "deny.ask_fields"),
    ("option-not-object", {"questions": [dict(QUESTIONS[0], options=["a"])]}, "deny.ask_fields"),
    # 問の中の文字や選択肢の label に同じ語があっても、tool_input の直下の欄でなければ回答の欄として止めない（python の段）
    ("label-mentions", {"questions": [dict(QUESTIONS[0], options=[{"label": "answers", "description": "annotations"}, {"label": "b", "description": "d"}])]}, None),
)


class AskFields(AskBase):
    def test_window_rows(self):
        self.open_window()
        for name, tool_input, code in ASK_ROWS:
            with self.subTest(row=name):
                decision = guard.decide_window(hook_input("AskUserQuestion", tool_input), SID, self.deps, ROOT, self.allow)
                if code is None:
                    self.assertEqual((decision.exit_code, decision.code), (0, "allow.ask"))
                else:
                    self.assertEqual((decision.exit_code, decision.code), (2, code))
                    # 問の欄の形の止め（無害な止め）なので、停止ファイルの行を足さない 1 行
                    self.assertFalse(guard.shows_stop_line(code))
                    self.assertEqual(len(decision.lines), 1)
                    self.assertIn(guard.REASONS[code], decision.lines[0])
                    self.assertNotIn("window close", "\n".join(decision.lines))
                self.assertEqual(guard.ask_check(tool_input, self.allow), code)

    def test_sealed_rows(self):
        window.create_seal(self.deps, SID, RUN)
        for name, tool_input, code in ASK_ROWS:
            with self.subTest(row=name):
                decision = guard.decide_window(hook_input("AskUserQuestion", tool_input), SID, self.deps, ROOT, self.allow)
                self.assertEqual(decision.exit_code, 0 if code is None else 2)
                self.assertEqual(decision.code, "allow.sealed_ask" if code is None else "deny.sealed")

    def test_not_an_object(self):
        for value in (None, [], "x", 7):
            with self.subTest(value=value):
                self.assertFalse(guard.ask_allowed(value, self.allow))
                self.assertEqual(guard.ask_check(value, self.allow), "deny.ask_fields")

    def test_allowlist_keys(self):
        self.assertEqual(sorted(self.allow.ask_denied_keys), ["annotations", "answers"])
        self.assertNotIn("AskUserQuestion", self.allow.fast)
        self.assertIn("AskUserQuestion", self.allow.names)
        # 許可する欄の一覧は、問の正規形の欄（askbind）と同じ。回答の欄と重ならない
        self.assertEqual(self.allow.ask_input_keys, frozenset(["questions"]))
        self.assertEqual(self.allow.ask_question_keys, frozenset(askbind.QUESTION_FIELDS))
        self.assertEqual(self.allow.ask_option_keys, frozenset(askbind.OPTION_FIELDS))
        self.assertFalse((self.allow.ask_input_keys | self.allow.ask_question_keys | self.allow.ask_option_keys) & self.allow.ask_denied_keys)


# ---- (1) PostToolUse の記録 ----


class AnswerRecord(AskBase):
    def pre(self, tool_input=None, tool_use_id="toolu_01", sid=SID):
        """同じ呼び出しの PreToolUse（診断区間の中の判定。通せば hook.jsonl に allow.ask が残る。LD-95 の (2)）"""
        raw = hook_input("AskUserQuestion", {"questions": QUESTIONS} if tool_input is None else tool_input, sid=sid, tool_use_id=tool_use_id)
        return guard.decide_window(raw, sid, self.deps, ROOT, self.allow)

    def allow_pre(self, tool_use_id="toolu_01"):
        """PreToolUse の allow.ask の行だけを残す（記録のフックの形の検査を、PreToolUse の検査と切り離して試す）"""
        guard.log_decision(self.deps, SID, "AskUserQuestion", guard.Decision(0, "allow.ask"), None, tool_use_id)

    def post(self, tool_input, tool_use_id="toolu_01", pre=True, **extra):
        if pre:
            self.assertEqual(self.pre(tool_use_id=tool_use_id).code, "allow.ask")
        raw = hook_input("AskUserQuestion", tool_input, event="PostToolUse", tool_use_id=tool_use_id, **extra)
        return guard.decide_answer(raw, SID, self.deps)

    def answers(self):
        return {QUESTIONS[0]["question"]: "実施する", QUESTIONS[1]["question"]: "本文, ヘッダ"}

    def record_text(self, tool_use_id="toolu_01"):
        with open(askbind.answer_path(self.deps, SID, tool_use_id), encoding="utf-8") as handle:
            return handle.read()

    def test_records_from_tool_input(self):
        self.open_window()
        decision = self.post({"questions": QUESTIONS, "answers": self.answers()})
        self.assertEqual((decision.exit_code, decision.code), (0, "post.recorded"))
        doc = askbind.read_record(self.deps, SID, "toolu_01")
        self.assertIsNotNone(doc)
        self.assertEqual(doc["source"], "tool_input.answers")
        self.assertEqual(doc["questions_sha256"], askbind.questions_sha256(QUESTIONS))
        self.assertEqual(doc["recorded_at"], jsonio.iso_utc(self.clock.now()))
        self.assertEqual([(item["kind"], item["labels"]) for item in doc["answers"]], [("label", ["実施する"]), ("labels", ["ヘッダ", "本文"])])
        # 問の本文は残さない（問の文の SHA-256 だけ）
        self.assertNotIn(QUESTIONS[0]["question"], self.record_text())

    def test_free_text_is_hashed_only(self):
        self.open_window()
        decision = self.post({"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: FREE_TEXT}})
        self.assertEqual(decision.code, "post.recorded")
        doc = askbind.read_record(self.deps, SID, "toolu_01")
        self.assertEqual(doc["answers"][0]["kind"], "other")
        self.assertEqual(doc["answers"][0]["other_sha256"], askbind.other_sha256(FREE_TEXT))
        self.assertEqual(doc["answers"][1]["kind"], "none")
        self.assertNotIn(FREE_TEXT, self.record_text())

    def test_tool_response_when_input_has_no_answers(self):
        self.open_window()
        decision = self.post({"questions": QUESTIONS}, tool_response={"questions": QUESTIONS, "answers": self.answers()})
        self.assertEqual(decision.code, "post.recorded")
        self.assertEqual(askbind.read_record(self.deps, SID, "toolu_01")["source"], "tool_response")
        # 入力の answers があれば、tool_response より先に使う
        decision = self.post({"questions": QUESTIONS, "answers": self.answers()}, tool_use_id="toolu_02",
                             tool_response={"answers": {QUESTIONS[0]["question"]: "実施しない"}})
        self.assertEqual(askbind.read_record(self.deps, SID, "toolu_02")["source"], "tool_input.answers")

    def test_not_recorded(self):
        self.open_window()
        rows = (
            ("no-answers", {"questions": QUESTIONS}, {}, "post.no_answers"),
            ("response-not-object", {"questions": QUESTIONS}, {"tool_response": "User answered: 実施する"}, "post.no_answers"),
            ("answers-not-object", {"questions": QUESTIONS, "answers": ["実施する"]}, {}, "post.no_answers"),
            ("unknown-question", {"questions": QUESTIONS, "answers": {"別の問": "実施する"}}, {}, "post.shape"),
            # 値は文字列か配列だけ（配列は LD-129 の (5)。1 つだけ選ぶ問への配列は記録して unparsed にする。test_desktop_array_rows）
            ("value-not-string-or-array", {"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: {"label": "実施する"}}}, {}, "post.shape"),
            ("value-number", {"questions": QUESTIONS, "answers": {QUESTIONS[1]["question"]: 1}}, {}, "post.shape"),
            ("value-null", {"questions": QUESTIONS, "answers": {QUESTIONS[1]["question"]: None}}, {}, "post.shape"),
            ("questions-missing", {"answers": self.answers()}, {}, "post.shape"),
        )
        for name, tool_input, extra, code in rows:
            with self.subTest(row=name):
                decision = self.post(tool_input, tool_use_id="toolu_" + name.replace("-", "_"), **extra)
                self.assertEqual((decision.exit_code, decision.code), (0, code))
        self.assertEqual(askbind.list_records(self.deps, SID), [])

    def test_desktop_observed_array(self):
        # LD-129 の (5): Desktop の Code の面の複数選択の回答は、tool_input.answers と tool_response の answers のどちらも文字列の
        # 配列（自由記入が先頭、続いて選んだ label。観測の形をそのまま使う）。label は発行の順、自由記入は SHA-256 だけを残す
        self.open_window()
        questions = [DESKTOP_Q]
        answers = {DESKTOP_Q["question"]: ["自由記入のテスト", "りんご", "ぶどう"]}
        for tool_use_id, tool_input, extra, source in (
            ("toolu_desk1", {"questions": questions, "answers": answers}, {"tool_response": {"questions": questions, "answers": answers}}, "tool_input.answers"),
            ("toolu_desk2", {"questions": questions}, {"tool_response": {"questions": questions, "answers": answers}}, "tool_response"),
        ):
            with self.subTest(source=source):
                self.assertEqual(self.pre(tool_input={"questions": questions}, tool_use_id=tool_use_id).code, "allow.ask")
                decision = self.post(tool_input, tool_use_id=tool_use_id, pre=False, **extra)
                self.assertEqual((decision.exit_code, decision.code), (0, "post.recorded"))
                doc = askbind.read_record(self.deps, SID, tool_use_id)
                self.assertEqual(doc["source"], source)
                self.assertEqual(doc["questions_sha256"], askbind.questions_sha256(questions))
                self.assertEqual([(item["kind"], item["labels"]) for item in doc["answers"]], [("other", ["りんご", "ぶどう"])])
                self.assertEqual(doc["answers"][0]["other_sha256"], askbind.other_sha256("自由記入のテスト"))
                self.assertNotIn("自由記入のテスト", self.record_text(tool_use_id))
                # B12 の側（inbox の selected・other）と同じ 1 件分。CLI の文字列の形の記録とも同じ
                self.assertEqual(doc["answers"], [askbind.selection_item(DESKTOP_Q, ["ぶどう", "りんご"], "自由記入のテスト")])
                self.assertEqual(doc["answers"], askbind.answer_items(questions, {DESKTOP_Q["question"]: "りんご, ぶどう, 自由記入のテスト"}))

    def test_desktop_array_rows(self):
        # 配列の行: 分けられるものは文字列の形と同じ kind で記録し、分けられないもの（要素の重なり・自由記入が 2 つ以上・文字列でない
        # 要素・空の要素・1 つだけ選ぶ問への配列）は unparsed で記録する（B12 が結び付けない）。空の配列は none
        self.open_window()
        rows = (
            ("labels", {QUESTIONS[1]["question"]: ["状態", "ヘッダ"]}, [("none", []), ("labels", ["ヘッダ", "状態"])]),
            ("free-text-only", {QUESTIONS[1]["question"]: [FREE_TEXT]}, [("none", []), ("other", [])]),
            ("empty", {QUESTIONS[0]["question"]: "実施しない", QUESTIONS[1]["question"]: []}, [("label", ["実施しない"]), ("none", [])]),
            ("duplicate", {QUESTIONS[1]["question"]: ["本文", "本文"]}, [("none", []), ("unparsed", [])]),
            ("two-free-texts", {QUESTIONS[1]["question"]: [FREE_TEXT, "別の記入", "本文"]}, [("none", []), ("unparsed", [])]),
            ("not-string", {QUESTIONS[1]["question"]: ["本文", 1]}, [("none", []), ("unparsed", [])]),
            ("empty-string", {QUESTIONS[1]["question"]: ["", "本文"]}, [("none", []), ("unparsed", [])]),
            ("single-select", {QUESTIONS[0]["question"]: ["実施する"]}, [("unparsed", []), ("none", [])]),
            ("single-select-empty", {QUESTIONS[0]["question"]: []}, [("unparsed", []), ("none", [])]),
        )
        for index, (name, answers, kinds) in enumerate(rows):
            with self.subTest(row=name):
                tool_use_id = "toolu_rows_%d" % index
                decision = self.post({"questions": QUESTIONS, "answers": answers}, tool_use_id=tool_use_id)
                self.assertEqual((decision.exit_code, decision.code), (0, "post.recorded"))
                doc = askbind.read_record(self.deps, SID, tool_use_id)
                self.assertEqual([(item["kind"], item["labels"]) for item in doc["answers"]], kinds)
                self.assertEqual(askbind.validate_record(doc), [])
                self.assertNotIn(FREE_TEXT, self.record_text(tool_use_id))

    def test_bad_tool_use_id_and_duplicates(self):
        self.open_window()
        for tool_use_id in ("", "a/b", ".x", "a" * 129, None):
            with self.subTest(tool_use_id=tool_use_id):
                decision = self.post({"questions": QUESTIONS, "answers": self.answers()}, tool_use_id=tool_use_id)
                self.assertEqual(decision.code, "post.bad_tool_use_id")
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": self.answers()}).code, "post.recorded")
        before = self.record_text()
        decision = self.post({"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: "実施しない"}})
        self.assertEqual(decision.code, "post.duplicate")
        self.assertEqual(self.record_text(), before)

    def test_only_when_the_window_is_open(self):
        # 診断区間が無い・期限切れ・封印のモードでは記録しない（診断区間の中の allow.ask の行が残っていても）
        decision = self.post({"questions": QUESTIONS, "answers": self.answers()}, pre=False)
        self.assertEqual(decision.code, "post.no_window")
        self.open_window()
        self.allow_pre()
        self.clock.t += window.WINDOW_IDLE_S + 10
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": self.answers()}, pre=False).code, "post.no_window")
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": self.answers()}, pre=False).code, "post.no_window")
        self.assertEqual(askbind.list_records(self.deps, SID), [])

    def test_needs_the_pre_tool_use_allow(self):
        # LD-95 の (2): hook.jsonl に同じ tool_use_id の allow.ask（PreToolUse の診断区間の中の判定）があるときだけ記録する
        self.open_window()
        answers = {"questions": QUESTIONS, "answers": self.answers()}
        # PreToolUse が無い（打ち切られた・素通りした）
        self.assertEqual(self.post(answers, tool_use_id="toolu_none", pre=False).code, "post.no_pre")
        # PreToolUse が止めた（先回りの回答・一覧の外の欄）
        self.assertEqual(self.pre(tool_input=answers, tool_use_id="toolu_denied").code, "deny.ask_answers")
        self.assertEqual(self.post(answers, tool_use_id="toolu_denied", pre=False).code, "post.no_pre")
        self.assertEqual(self.pre(tool_input={"questions": QUESTIONS, "metadata": {}}, tool_use_id="toolu_fields").code, "deny.ask_fields")
        self.assertEqual(self.post(answers, tool_use_id="toolu_fields", pre=False).code, "post.no_pre")
        # 別の tool_use_id の allow.ask は使わない
        self.assertEqual(self.pre(tool_use_id="toolu_other").code, "allow.ask")
        self.assertEqual(self.post(answers, tool_use_id="toolu_mine", pre=False).code, "post.no_pre")
        self.assertEqual(askbind.list_records(self.deps, SID), [])
        # 同じ tool_use_id の allow.ask があれば記録する
        self.assertEqual(self.post(answers, tool_use_id="toolu_mine").code, "post.recorded")
        self.assertEqual(askbind.list_records(self.deps, SID)[0]["tool_use_id"], "toolu_mine")

    def test_pre_record_must_be_allow_ask_of_the_session(self):
        self.open_window()
        answers = {"questions": QUESTIONS, "answers": self.answers()}
        log = paths.hook_log_path(self.deps, SID)
        base = {"schema": "bb.hook/1", "at": "2026-11-23T01:02:03.000Z", "tool": "AskUserQuestion", "decision": "allow", "code": "allow.ask",
                "command_sha256": None, "tool_use_id": "toolu_x"}
        for name, change in (("tool", {"tool": "Bash"}), ("code", {"code": "allow.sealed_ask"}), ("decision", {"decision": "deny"}),
                             ("schema", {"schema": "bb.hook/2"}), ("id-prefix", {"tool_use_id": "toolu_x2"})):
            with self.subTest(row=name):
                safe_io.write_bytes(log, (json.dumps(dict(base, **change)) + "\n").encode("utf-8"), self.roots)
                self.assertEqual(self.post(answers, tool_use_id="toolu_x", pre=False).code, "post.no_pre")
        # 壊れた行は飛ばし、ほかの行の allow.ask を使う
        safe_io.write_bytes(log, b"{not json\n" + (json.dumps(base) + "\n").encode("utf-8"), self.roots)
        self.assertEqual(self.post(answers, tool_use_id="toolu_x", pre=False).code, "post.recorded")
        # ほかのセッションの hook.jsonl の allow.ask は使わない
        other = "9c2a1f00-0000-4000-8000-000000000001"
        safe_io.ensure_dir(paths.session_dir(self.deps, other), self.roots)
        safe_io.write_bytes(paths.hook_log_path(self.deps, other), (json.dumps(dict(base, tool_use_id="toolu_y")) + "\n").encode("utf-8"), self.roots)
        self.assertEqual(self.post(answers, tool_use_id="toolu_y", pre=False).code, "post.no_pre")

    def test_unreadable_hook_log_is_not_trusted(self):
        # hook.jsonl が無い・大きすぎる・フォルダの形のときは記録しない（記録しない側に倒す）
        self.open_window()
        answers = {"questions": QUESTIONS, "answers": self.answers()}
        self.allow_pre("toolu_big")
        with mock.patch.object(guard, "HOOK_LOG_MAX_BYTES", 16):
            self.assertEqual(self.post(answers, tool_use_id="toolu_big", pre=False).code, "post.no_pre")
        os.remove(paths.hook_log_path(self.deps, SID))
        self.assertEqual(self.post(answers, tool_use_id="toolu_big", pre=False).code, "post.no_pre")
        # 上の判定の行で hook.jsonl ができ直すので、消してからフォルダにする
        os.remove(paths.hook_log_path(self.deps, SID))
        os.makedirs(paths.hook_log_path(self.deps, SID))
        self.assertEqual(self.post(answers, tool_use_id="toolu_big", pre=False).code, "post.no_pre")
        self.assertEqual(askbind.list_records(self.deps, SID), [])

    def test_other_events_and_tools(self):
        self.open_window()
        raw = hook_input("AskUserQuestion", {"questions": QUESTIONS, "answers": self.answers()}, event="PreToolUse")
        self.assertEqual(guard.decide_answer(raw, SID, self.deps).code, "post.not_ask")
        raw = hook_input("Bash", {"command": "x", "answers": self.answers()}, event="PostToolUse")
        self.assertEqual(guard.decide_answer(raw, SID, self.deps).code, "post.not_ask")
        self.assertEqual(guard.decide_answer(b"{not json", SID, self.deps).code, "post.unreadable")
        self.assertEqual(guard.decide_answer(None, SID, self.deps).code, "post.unreadable")
        self.assertEqual(askbind.list_records(self.deps, SID), [])

    def test_decisions_are_logged_without_content(self):
        self.open_window()
        self.post({"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: FREE_TEXT}})
        with open(paths.hook_log_path(self.deps, SID), encoding="utf-8") as handle:
            text = handle.read()
        line = json.loads(text.splitlines()[-1])
        self.assertEqual((line["tool"], line["decision"], line["code"], line["tool_use_id"]), ("AskUserQuestion", "post", "post.recorded", "toolu_01"))
        self.assertNotIn(FREE_TEXT, text)
        self.assertNotIn(QUESTIONS[0]["question"], text)

    def test_main_never_blocks(self):
        # PostToolUse の段は、入力が読めないときも内部の失敗のときも終了コード 0（道具の呼び出しは終わっている）
        import io

        self.open_window()
        for raw in (b"{not json", hook_input("AskUserQuestion", {"questions": QUESTIONS, "answers": self.answers()}, event="PostToolUse")):
            with self.subTest(raw=raw[:20]):
                code = guard.main(["--phase", "answer", "--sid", SID, "--env-flags", ""], deps=self.deps, stdin=io.BytesIO(raw), stderr=io.StringIO(), plugin_root=ROOT)
                self.assertEqual(code, 0)

        class Broken(object):
            def __getattr__(self, name):
                raise RuntimeError("壊れた注入口")

        code = guard.main(["--phase", "answer", "--sid", SID, "--env-flags", ""], deps=Broken(), stdin=io.BytesIO(b"{}"), stderr=io.StringIO(), plugin_root=ROOT)
        self.assertEqual(code, 0)


# ---- guard.sh の封印のモードの AskUserQuestion の検査（guard_ask_ok）と python の段の突き合わせ ----


def find_bash():
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


@unittest.skipIf(BASH is None, "bash が見つからない")
class AskParity(AskBase):
    """bash の段（guard_ask_ok）が通す入力は、python の段（ask_check）も通す。bash の段は許可する欄だけで問の正規形の並び
    （question・header・options・multiSelect、label・description）の入力だけを通す（LD-95 の (3)。python の段より保守的）"""

    # bash の段が通す行と、止める行（python の段は通すが、bash の段は保守的に止める行を含む）
    BASH_YES = ("plain", "empty-questions", "no-multiselect", "spaces", "escapes-in-text", "envelope-extra")
    BASH_NO = ("answers", "annotations", "both", "answers-empty", "answers-null", "answers-and-metadata", "metadata", "preview", "question-extra",
               "label-top", "question-top", "label-in-question", "questions-in-option", "no-questions", "questions-not-list", "question-not-object",
               "options-not-list", "option-not-object", "escaped-key", "big", "order", "nested-tool-input", "tool-input-twice", "key-with-brace",
               "question-object", "no-top-tool-input", "label-mentions")

    def raw_line(self, tool_input, **extra):
        return json.dumps(json.loads(hook_input("AskUserQuestion", tool_input, **extra)), ensure_ascii=False, separators=(",", ":"))

    def test_bash_ask_ok_implies_python(self):
        plain = self.raw_line({"questions": QUESTIONS})
        text_q = [dict(QUESTIONS[0], question='引用 "x" と \\ と {[}] と \\n の文', header="h\\t")]
        rows = [(name, self.raw_line(tool_input)) for name, tool_input, _code in ASK_ROWS] + [
            ("escaped-key", plain.replace('"questions":', '"\\u0061nswers":{},"questions":')),
            ("big", self.raw_line({"questions": QUESTIONS * 20})),
            # 空白のある JSON（区切りの後の空白）も読める
            ("spaces", json.dumps(json.loads(plain), ensure_ascii=False)),
            # 問の文の中の引用符・\・波括弧・角括弧は、骨組みでは文字列の値（S）になる
            ("escapes-in-text", self.raw_line({"questions": text_q})),
            # 入力の外側（Claude Code が足す欄）は見ない
            ("envelope-extra", self.raw_line({"questions": QUESTIONS}, prompt_id="p1", effort={"level": "medium"})),
            # python の段は通すが、bash の段は問の正規形の並びのほかを止める（保守的）
            ("order", self.raw_line({"questions": [{"header": "h", "question": "q", "options": [{"label": "a", "description": "d"}], "multiSelect": False}]})),
            ("question-object", self.raw_line({"questions": [dict(QUESTIONS[0], question={"x": 1})]})),
            # tool_input の入れ子・重ね・入力の最上位に無い tool_input
            ("nested-tool-input", self.raw_line({"questions": QUESTIONS, "x": {"tool_input": {"questions": []}}})),
            ("tool-input-twice", plain.replace('"tool_use_id":', '"tool_input":{"questions":[]},"tool_use_id":')),
            ("key-with-brace", self.raw_line({"questions": QUESTIONS, "a}b": 1})),
            ("no-top-tool-input", plain.replace('"tool_input":', '"effort":{"tool_input":', 1).replace(',"tool_use_id":', '},"tool_use_id":', 1)),
        ]
        lines = [raw for _name, raw in rows]
        inputs = os.path.join(self.tmp, "inputs.txt")
        with open(inputs, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("".join(line + "\n" for line in lines))
        guard_sh = os.path.join(_SCRIPTS, "hooks", "guard.sh").replace("\\", "/")
        script = (
            'source "$GUARD_SH_PATH" --source-only || exit 3\n'
            'while IFS= read -r h; do GUARD_HEAD=${h:0:4096}; GUARD_COMPLETE=; [ "${#h}" -lt 4096 ] && GUARD_COMPLETE=1; GUARD_MALFORMED=; '
            'guard_head_tool; if guard_ask_ok; then echo yes; else echo no; fi; done <"$INPUTS"\n'
        )
        env = envpolicy.child_env()
        env.update({"GUARD_SH_PATH": guard_sh, "INPUTS": safe_io.to_slash(inputs)})
        done = subprocess.run([BASH, "-c", script], env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        answers = done.stdout.split()
        self.assertEqual(len(answers), len(rows), done.stderr[:300])
        self.assertEqual(sorted(self.BASH_YES + self.BASH_NO), sorted(name for name, _raw in rows))
        for (name, line), answer in zip(rows, answers):
            with self.subTest(row=name):
                try:
                    data = jsonio.loads(line)
                except jsonio.JsonError:
                    # 重複した鍵などは python の段が読めずに止める（deny.parse_error）
                    data = None
                python_ok = isinstance(data, dict) and guard.ask_allowed(data.get("tool_input"), self.allow)
                if answer == "yes":
                    self.assertTrue(python_ok, "bash の段だけが通した")
                self.assertEqual(answer, "yes" if name in self.BASH_YES else "no")


if __name__ == "__main__":
    unittest.main()
