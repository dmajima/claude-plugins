# AskUserQuestion の検査と回答の記録の試験（LD-86 の (1)(2)。hooks/guard.py の ask_allowed・decide_answer と guard.sh の guard_ask_ok）
# - (2) 窓の中の AskUserQuestion は高速経路から外し、python の段で answers・annotations の欄（利用者の回答を入れる欄）がある
#   呼び出しを止める。ほかの欄は観測するまで止めない。封印のモードでは bash の段が同じ欄の有無を保守的に確かめる
# - (1) PostToolUse（matcher は AskUserQuestion）: そのセッションの窓が開いているときだけ、問の正規形の SHA-256・選ばれた回答
#   （label か、自由記入の SHA-256）・tool_use_id・時刻を control/{sid}/answers/{tool_use_id}.json に書く。回答は入力の answers を
#   先に見て、無ければ tool_response から取る。どちらからも取れない・形が違えば記録しない。自由記入と問の本文は残さない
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
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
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


# ---- (2) PreToolUse の answers・annotations の欄 ----

ASK_ROWS = (
    # (名前, tool_input, 通すか)
    ("plain", {"questions": QUESTIONS}, True),
    ("empty-questions", {"questions": []}, True),
    ("metadata", {"questions": QUESTIONS, "metadata": {"source": "x"}}, True),
    ("answers", {"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: "実施する"}}, False),
    ("answers-empty", {"questions": QUESTIONS, "answers": {}}, False),
    ("annotations", {"questions": QUESTIONS, "annotations": {}}, False),
    ("both", {"questions": QUESTIONS, "answers": {}, "annotations": {}}, False),
    ("answers-null", {"questions": QUESTIONS, "answers": None}, False),
    # 問の中の文字や選択肢の label に同じ語があっても、tool_input の直下の欄でなければ止めない（python の段）
    ("label-mentions", {"questions": [dict(QUESTIONS[0], options=[{"label": "answers", "description": "annotations"}, {"label": "b", "description": "d"}])]}, True),
)


class AskFields(AskBase):
    def test_window_rows(self):
        self.open_window()
        for name, tool_input, allowed in ASK_ROWS:
            with self.subTest(row=name):
                decision = guard.decide_window(hook_input("AskUserQuestion", tool_input), SID, self.deps, ROOT, self.allow)
                if allowed:
                    self.assertEqual((decision.exit_code, decision.code), (0, "allow.ask"))
                else:
                    self.assertEqual((decision.exit_code, decision.code), (2, "deny.ask_answers"))
                    self.assertEqual(len(decision.lines), 2)
                    self.assertNotIn("window close", "\n".join(decision.lines))

    def test_sealed_rows(self):
        window.create_seal(self.deps, SID, RUN)
        for name, tool_input, allowed in ASK_ROWS:
            with self.subTest(row=name):
                decision = guard.decide_window(hook_input("AskUserQuestion", tool_input), SID, self.deps, ROOT, self.allow)
                self.assertEqual(decision.exit_code, 0 if allowed else 2)
                self.assertEqual(decision.code, "allow.sealed_ask" if allowed else "deny.sealed")

    def test_not_an_object(self):
        for value in (None, [], "x", 7):
            with self.subTest(value=value):
                self.assertFalse(guard.ask_allowed(value, self.allow))

    def test_allowlist_keys(self):
        self.assertEqual(sorted(self.allow.ask_denied_keys), ["annotations", "answers"])
        self.assertNotIn("AskUserQuestion", self.allow.fast)
        self.assertIn("AskUserQuestion", self.allow.names)


# ---- (1) PostToolUse の記録 ----


class AnswerRecord(AskBase):
    def post(self, tool_input, tool_use_id="toolu_01", **extra):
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
            ("value-not-string", {"questions": QUESTIONS, "answers": {QUESTIONS[0]["question"]: ["実施する"]}}, {}, "post.shape"),
            ("questions-missing", {"answers": self.answers()}, {}, "post.shape"),
        )
        for name, tool_input, extra, code in rows:
            with self.subTest(row=name):
                decision = self.post(tool_input, tool_use_id="toolu_" + name.replace("-", "_"), **extra)
                self.assertEqual((decision.exit_code, decision.code), (0, code))
        self.assertEqual(askbind.list_records(self.deps, SID), [])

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
        # 窓が無い・期限切れ・封印のモードでは記録しない
        decision = self.post({"questions": QUESTIONS, "answers": self.answers()})
        self.assertEqual(decision.code, "post.no_window")
        self.open_window()
        self.clock.t += window.WINDOW_IDLE_S + 10
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": self.answers()}).code, "post.no_window")
        window.create_seal(self.deps, SID, RUN)
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": self.answers()}).code, "post.no_window")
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
    def test_bash_ask_ok_implies_python(self):
        rows = list(ASK_ROWS) + [
            ("escaped-key", None, False),
            ("big", {"questions": QUESTIONS * 20}, None),
        ]
        lines = []
        for name, tool_input, _want in rows:
            if name == "escaped-key":
                lines.append(json.dumps(json.loads(hook_input("AskUserQuestion", {"questions": QUESTIONS})), ensure_ascii=False, separators=(",", ":"))
                             .replace('"questions":', '"\\u0061nswers":{},"questions":'))
            else:
                lines.append(json.dumps(json.loads(hook_input("AskUserQuestion", tool_input)), ensure_ascii=False, separators=(",", ":")))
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
        for (name, tool_input, want), line, answer in zip(rows, lines, answers):
            with self.subTest(row=name):
                data = jsonio.loads(line)
                python_ok = guard.ask_allowed(data["tool_input"], self.allow)
                if answer == "yes":
                    self.assertTrue(python_ok, "bash の段だけが通した")
                if name in ("answers", "annotations", "both", "answers-empty", "answers-null", "escaped-key", "big"):
                    self.assertEqual(answer, "no")
                if name in ("plain", "empty-questions", "metadata"):
                    self.assertEqual(answer, "yes")


if __name__ == "__main__":
    unittest.main()
