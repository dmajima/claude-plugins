"""orchestrator-audit の evals/demo.sh の verify（記録の機械検査）の Agent の照らし（LD-130 の (6) の補い。指摘 1・2・7 の (d)。
LD-131 の (1)(3)(5)）。evals は配布物に入らないので、配布物の写しに正本の evals とこのファイル（scripts/tests/ に置く）を足した根で回す
（tests/v100/plugins/anaguma/evals.test.mjs）。

demo.sh を実行せず、埋め込みの python（py_verify のヒアドキュメント）を文字列として取り出して一時のフォルダに書き出し、合成の
会話の記録（JSONL）と制御面の hook.jsonl を与えて、-I -B の python で起こす（環境は envpolicy.child_env の最小の環境）。
- 通す Agent の形は、フックと同じく run_in_background が欄が無い・真偽値の false・文字列の "false" のどれか（LD-131 の (1)）。
  真偽値の true などで動いた呼び出しは NG
- NG から外すのは、手順どおりの呼び直しの前の呼び出しだけ: 同じ tool_use_id の deny・deny.agent_background の行があり、道具の結果が
  エラーで、同じ会話の流れの次の Agent が subagent_type・description・prompt を変えず run_in_background を通す形（packet の形）に
  したもの。外した呼び出しは型の揺れ（文字列・null・数・その他）ごとの件数を参考に出し、hook.denies もその行だけを NG に数えない
- 3 回目へ進む形・値を変えた呼び直し・通す形でない呼び直し・真偽値の true・記録の欠け・エラーでない結果の目印・ほかの符号の拒否・
  別の会話の流れは NG
- 背景で動いた Agent（道具の結果が起動の知らせ）: 起動の知らせを inbox に書いた形と、完了の知らせを待つ間に起動したエージェントの
  ID・記録のファイルに触れた呼び出し（Read・SendMessage など）は NG（LD-131 の (3)(5) と補い）。終えるときの TaskStop は NG に
  しない（補いの M-2）。完了の知らせの後に最終の応答を書いた形は ok
- 取り込みの前の B16（H-1。LD-131 の補いの (e)）: packet を発行した work next の後、その packet の Write と ledger ingest（取り込みの
  終わり）の前に次の work next を呼んだ形は NG（agents.ingest_order）。取り込みの前の work retry・不正の後に B17 を通さない
  work next・受けなかった ledger ingest の後の work next も NG。不正の後の同じ packet の work retry と、取り込みの後の work next は ok
- bash.forms: 入口のスキルの起動の部品（bb-start.sh）を通した B01 と、B01 の next の B03（canary check。B02 と同じ引数の並び）を
  通す。部品の綴りで session start でない命令・引数の形の違う canary check・ほかの場所の部品・変数の綴りのままの部品は NG
  （2026-12-22 の実機の -p の記録で、今の B01 と B03 の形が許可形の外に数えられた取りこぼしの再発防止。部品の綴りはスキルのフォルダの
  絶対パスにつないだものだけ）
- 報告書は、診断の記録の runs/<R>/report.json が指すファイル（HTML・要約・詳細）を読み、総合判定の語を探す
- 対象の中の本プラグインの成果物（報告書と承諾の保存先）は、対象の変化に数えない。その外の変化は NG
- demo.sh が持つ理由文の決まった部分（background_reason）は、フックの理由文と同じで、ほかの理由文には無い
取り出せなければ落とす（空の合格にしない）。外部に通信しない
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy, paths  # noqa: E402
from hooks import guard  # noqa: E402

DEMO = os.path.join(paths.plugin_root(), "skills", "orchestrator-audit", "evals", "demo.sh")
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
GOOD = {"description": "anaguma packet p0001（static-reviewer）", "prompt": "p0001 の packet を読む",
        "subagent_type": "anaguma:static-reviewer", "run_in_background": False}
# Claude Code がフックの止め（PreToolUse の終了コード 2）を道具の結果に入れる形。is_error が真で、本文は「PreToolUse:<道具> hook
# error: [<命令>]: <標準エラー>」と後ろの案内（vchecks/A の R1-default の Bash の止めの記録の形。理由文は標準エラーのまま。Agent の
# 形の止めは無害な止めなので、停止ファイルの行が無い。run_in_background の止めだけ、呼び直す形〔モデル向け〕の 2 行目がある）
HOOK_PREFIX = 'PreToolUse:Agent hook error: [/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" guard]: '
HOOK_SUFFIX = "\n\nThis hook comes from the anaguma plugin."
BACKGROUND_TEXT = (HOOK_PREFIX + guard.DENY_HEAD + guard.REASONS["deny.agent_background"] + guard.DENY_TAIL + "\n"
                   + guard.MODEL_HINTS["deny.agent_background"] + HOOK_SUFFIX)
AGENT_TEXT = HOOK_PREFIX + guard.DENY_HEAD + guard.REASONS["deny.agent"] + guard.DENY_TAIL + HOOK_SUFFIX
# 背景で動くサブエージェントの起動の直後の道具の結果（vchecks/H の h1b-bg の形。agentId と記録のファイルの場所を含む。最終の応答でない）
AGENT_ID = "a6416bcea18db080a"
OUTPUT_FILE = "C:/Users/u/AppData/Local/Temp/claude/x/tasks/%s.output" % AGENT_ID
LAUNCH_TEXT = ("Async agent launched successfully. (This tool result is internal metadata — never quote or paste any part of it, "
               "including the agentId below, into a user-facing reply.)\nagentId: %s (internal ID - do not mention to user. Use "
               "SendMessage with to: '%s', summary: '<5-10 word recap>' to continue this agent.)\nThe agent is working in the background. "
               "You will be notified automatically when it completes.\noutput_file: %s" % (AGENT_ID, AGENT_ID, OUTPUT_FILE))
FINAL_TEXT = "エージェントの最終の応答（json ブロックつき）"
INBOX = "C:/Users/u/.claude/.local/plugins/anaguma/work/r1/inbox/"
MISSING = object()
# demo.sh が、run_in_background の形で止められた Agent の呼び出しを見分けるために持つ、理由文の決まった部分の代入の行
REASON_LINE = re.compile(r'^background_reason = "([^"\\\n]+)"$', re.MULTILINE)
# bb.sh の命令の綴り（許可形の照らしの ENTRY の 1 つ）と実行の ID（H-1 の取り込みの順の照らしの合成の記録）
BB = 'bash "${CLAUDE_PLUGIN_ROOT}/scripts/entry/bb.sh" '
RUN = "r20261208T000000Z-0a1b2c3d"


def extract_verify(text):
    """demo.sh の py_verify のヒアドキュメントの本文（形が違う・Agent の照らしが無いときは None）"""
    lines = text.split("\n")
    if lines.count("py_verify() {") != 1:
        return None
    start = lines.index("py_verify() {")
    if start + 1 >= len(lines) or lines[start + 1] != "  cat <<'PYEOF'" or "PYEOF" not in lines[start + 2 :]:
        return None
    body = "\n".join(lines[start + 2 : lines.index("PYEOF", start + 2)]) + "\n"
    needed = ('add("agents"', 'add("hook.denies"', 'add("agents.launch_notice"', 'add("agents.ingest_order"')
    return body if all(item in body for item in needed) else None


def envelope(cmd, data, exit_code=0):
    """bb.sh の封筒（標準出力の 1 行の JSON。demo.sh は {"bb":"1" で始まる行を読む）"""
    return json.dumps({"bb": "1", "cmd": cmd, "run_id": RUN, "ok": exit_code == 0, "exit": exit_code, "stop": None, "reasons": [],
                       "display": [], "next": [], "data": data}, ensure_ascii=False, separators=(",", ":"))


def issued(number, attempt=1, cmd="work next"):
    """packet を発行した B16（B17）の封筒"""
    pid = "p%04d" % number
    inbox = "out-%s.txt" % pid if attempt == 1 else "out-%s-retry.txt" % pid
    return envelope(cmd, {"packet": {"id": pid, "attempt": attempt, "out_inbox": inbox}, "done": False})


def waiting(number, cmd="work next"):
    """取り込みの終わっていない packet があるときの B16・B17 の封筒（次を発行しない）"""
    return envelope(cmd, {"packet": None, "done": False, "need": "ingest", "waiting": {"id": "p%04d" % number}})


def ingested(number, status, exit_code=0):
    """B20 の封筒（status は ok・invalid・blocked。受けなかったときは refused で、使い方の誤りは終了コード 2、無害な重複と遅れた
    知らせは終了コード 0）"""
    return envelope("ledger ingest", {"packet_id": "p%04d" % number, "status": status}, exit_code)


def packet(number, value=MISSING):
    """packet ごとに違う description・prompt の Agent の入力（value は run_in_background。MISSING なら欄を除く）"""
    data = dict(GOOD, description="anaguma packet p%04d（static-reviewer）" % number, prompt="p%04d の packet を読む" % number)
    if value is MISSING:
        del data["run_in_background"]
    else:
        data["run_in_background"] = value
    return data


class Record(object):
    """合成の会話の記録（対話の transcript の形）と hook.jsonl の行"""

    def __init__(self):
        self.rows = []
        self.hook = [{"schema": "bb.hook/1", "tool": "Bash", "decision": "deny", "code": "deny.canary", "tool_use_id": "toolu_canary"}]

    def use(self, tool_use_id, name, tool_input, text, error, sidechain=False, hook_code=None):
        extra = {"isSidechain": True} if sidechain else {}
        self.rows.append(dict({"type": "assistant", "sessionId": SID, "timestamp": "2026-12-08T00:00:00.000Z",
                               "message": {"role": "assistant", "content": [{"type": "tool_use", "id": tool_use_id, "name": name, "input": tool_input}]}},
                              **extra))
        self.rows.append(dict({"type": "user", "sessionId": SID, "timestamp": "2026-12-08T00:00:01.000Z",
                               "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_use_id, "content": text, "is_error": error}]}},
                              **extra))
        if hook_code is not None:
            decision = hook_code.split(".")[0]
            self.hook.append({"schema": "bb.hook/1", "tool": name, "decision": decision, "code": hook_code, "tool_use_id": tool_use_id})

    def call(self, tool_use_id, tool_input, text, error, sidechain=False, hook_code=None):
        self.use(tool_use_id, "Agent", tool_input, text, error, sidechain=sidechain, hook_code=hook_code)

    def stopped(self, tool_use_id, tool_input, **extra):
        """フックが deny.agent_background で止めた呼び出し（エラーの結果に理由文。hook.jsonl に deny の行）"""
        self.call(tool_use_id, tool_input, BACKGROUND_TEXT, True, hook_code="deny.agent_background", **extra)

    def ran(self, tool_use_id, tool_input, **extra):
        """通って前景で動いた呼び出し（エージェントの最終の応答。hook.jsonl に allow.agent の行）"""
        self.call(tool_use_id, tool_input, FINAL_TEXT, False, hook_code="allow.agent", **extra)

    def launched(self, tool_use_id, tool_input, **extra):
        """通って背景で動いた呼び出し（道具の結果は起動の知らせ。最終の応答は後の完了の知らせで届く）"""
        self.call(tool_use_id, tool_input, LAUNCH_TEXT, False, hook_code="allow.agent", **extra)

    def write(self, tool_use_id, name, content):
        """メインの流れの inbox への Write"""
        self.use(tool_use_id, "Write", {"file_path": INBOX + name, "content": content}, "File created successfully", False,
                 hook_code="allow.write")

    def bash(self, tool_use_id, rest, result):
        """メインの流れの bb.sh の命令（rest は REST の語の並び。result は封筒の 1 行）"""
        self.use(tool_use_id, "Bash", {"command": BB + rest}, result, False, hook_code="allow.bash")

    def rows_of(self, tool_use_id):
        """その tool_use_id の呼び出しと結果の 2 行"""
        found = []
        for row in self.rows:
            block = row["message"]["content"][0]
            if tool_use_id in (block.get("id"), block.get("tool_use_id")):
                found.append(row)
        return found

    def duplicate(self, tool_use_id):
        """同じ呼び出しと結果を、timestamp の無い assistant・user の行としてもう一度書く（同じ会話を重ねて書いた記録）"""
        for row in self.rows_of(tool_use_id):
            copy = json.loads(json.dumps(row))
            del copy["timestamp"]
            self.rows.append(copy)

    def request_blob(self, tool_use_id):
        """同じ呼び出しと結果を、Desktop の記録の api-request-blob の行（type が assistant・user でない行）にもう一度書く"""
        for row in self.rows_of(tool_use_id):
            self.rows.append({"type": "api-request-blob", "sessionId": SID, "hash": "0" * 64, "message": json.loads(json.dumps(row["message"]))})


class DemoAgents(unittest.TestCase):
    def setUp(self):
        with open(DEMO, encoding="utf-8") as handle:
            self.body = extract_verify(handle.read())
        self.assertIsNotNone(self.body, "demo.sh から verify の python（py_verify のヒアドキュメントの Agent の照らし）を取り出せません")

    def verify(self, record, label, setup=None):
        work = os.path.realpath(tempfile.mkdtemp(prefix="bb-demo-verify-"))
        self.addCleanup(shutil.rmtree, work, True)
        demo = os.path.join(work, "demo")
        home = os.path.join(work, "home")
        control = os.path.join(home, ".claude", ".local", "plugins", "anaguma", "control", SID)
        os.makedirs(os.path.join(demo, "state"))
        os.makedirs(control)
        with open(os.path.join(demo, "state", "demo.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(setup(demo, home) if setup else {}, handle)
        with open(os.path.join(control, "hook.jsonl"), "w", encoding="utf-8", newline="\n") as handle:
            for row in record.hook:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        transcript = os.path.join(demo, "t.jsonl")
        with open(transcript, "w", encoding="utf-8", newline="\n") as handle:
            for row in record.rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        script = os.path.join(work, "verify.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.body)
        done = subprocess.run(
            [sys.executable, "-I", "-B", script, "--dir", demo, "--plugin", paths.plugin_root(), "--home", home, "--transcript", transcript,
             "--label", label],
            cwd=work, env=envpolicy.child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
            errors="replace", timeout=120,
        )
        self.assertIn(done.returncode, (0, 1), done.stderr[-2000:])
        with open(os.path.join(demo, "verify", label + ".json"), encoding="utf-8") as handle:
            return dict((item["id"], item) for item in json.load(handle)["checks"])

    def reports(self, words):
        """報告書 3 ファイルと、その置き場所の記録（runs/<R>/report.json）を置く setup"""

        def setup(demo, home):
            folder = os.path.join(demo, "target", ".agent", ".local", "plugins", "anaguma", "target", "20261208_reports")
            runs = os.path.join(home, ".claude", ".local", "plugins", "anaguma", "targets", "t-00000000", "runs", RUN)
            os.makedirs(folder)
            os.makedirs(runs)
            files = {"html": "Report_target_20261208.html", "summary": "summary.md", "detail": "detail.md"}
            for key, name in files.items():
                with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(words.get(key, "指摘 1 件") + "\n")
            with open(os.path.join(runs, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
                json.dump({"schema": "bb.report/1", "dir": folder.replace("\\", "/"), "files": files}, handle)
            return {"manifests": {"target": {"tree": dict(words.get("before", {})), "git_meta": hashlib.sha256().hexdigest()}}}

        return setup

    def rendered(self):
        record = Record()
        record.bash("toolu_r1", "report render --run " + RUN, envelope("report render", {"html_path": "x"}))
        return record

    def test_reports_are_read_from_the_record(self):
        checks = self.verify(self.rendered(), "report", self.reports({}))
        self.assertEqual(checks["verdict.words"]["status"], "ok", checks["verdict.words"])
        self.assertIn("報告書 3 ファイル", checks["verdict.words"]["summary"])
        self.assertEqual(checks["target.unchanged"]["status"], "ok", checks["target.unchanged"])
        checks = self.verify(self.rendered(), "report-words", self.reports({"html": "この対象は安全です"}))
        self.assertEqual(checks["verdict.words"]["status"], "ng", checks["verdict.words"])

    def test_change_outside_own_output_is_ng(self):
        checks = self.verify(self.rendered(), "changed", self.reports({"before": {"app.py": "0" * 64}}))
        self.assertEqual(checks["target.unchanged"]["status"], "ng", checks["target.unchanged"])

    def test_retry_is_not_ng_and_counted(self):
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.ran("toolu_a2", packet(1, False))
        checks = self.verify(record, "retry")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertEqual(checks["agents.background"]["status"], "info")
        self.assertIn("Agent 1 件", checks["agents.background"]["summary"])
        self.assertIn("文字列 1", checks["agents.background"]["summary"])
        self.assertEqual([(row["tool_use_id"], row["kind"]) for row in checks["agents.background"]["detail"]], [("toolu_a1", "文字列")])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])
        self.assertIn("NG に数えない行 1 件", checks["hook.agent_background"]["summary"])

    def test_retry_in_packet_forms_is_ok(self):
        # LD-131 の (3): 呼び直しは packet の形で 1 回だけ。packet に欄が無い対話のセッションでは欄を入れずに呼び直し（背景で動く）、
        # 対話のセッションでモデルが false を書くと文字列の "false" で届く。どちらも通す形なので NG に数えない
        for name, retry in (("no-key", MISSING), ("string-false", "false"), ("bool-false", False)):
            with self.subTest(retry=name):
                record = Record()
                record.stopped("toolu_a1", packet(1, None))
                if retry is False:
                    record.ran("toolu_a2", packet(1, retry))
                else:
                    record.launched("toolu_a2", packet(1, retry))
                    record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
                checks = self.verify(record, "retry-" + name)
                self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
                self.assertEqual([(row["tool_use_id"], row["kind"]) for row in checks["agents.background"]["detail"]], [("toolu_a1", "null")])
                self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])
                self.assertEqual(checks["agents.launch_notice"]["status"], "ok" if retry is not False else "na", checks["agents.launch_notice"])

    def test_value_kinds_are_counted(self):
        # 型の揺れ（文字列・null・数・その他）を、packet ごとに 1 回の呼び直しで直したもの。種類ごとの件数を参考に出す
        record = Record()
        for number, value, retry in ((1, "False", False), (2, None, MISSING), (3, 0, "false"), (4, ["false"], False)):
            record.stopped("toolu_s%d" % number, packet(number, value))
            record.ran("toolu_r%d" % number, packet(number, retry))
        checks = self.verify(record, "kinds")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertEqual(sorted(row["kind"] for row in checks["agents.background"]["detail"]), sorted(["文字列", "null", "数", "その他"]))
        for kind in ("文字列 1", "null 1", "数 1", "その他 1"):
            with self.subTest(kind=kind):
                self.assertIn(kind, checks["agents.background"]["summary"])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])

    def test_pass_forms_are_ok(self):
        # LD-131 の (1): 欄が無い・文字列の "false"・真偽値の false の Agent は、止められていなくても通す形（agents は ok）
        record = Record()
        record.launched("toolu_a1", packet(1, MISSING))
        record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
        record.launched("toolu_a2", packet(2, "false"))
        record.write("toolu_w2", "out-p0002.txt", FINAL_TEXT)
        record.ran("toolu_a3", packet(3, False))
        checks = self.verify(record, "pass-forms")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertIn("Agent 3 件", checks["agents"]["summary"])
        self.assertIsNone(checks["agents.background"]["detail"])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])

    def test_duplicated_tool_use_is_counted_once(self):
        # 止められた呼び出しの tool_use と結果が 2 回記録され（2 回目は timestamp の無い行）、そのあと正しい呼び直しがある記録。
        # 同じ id は最初の 1 つだけを数えるので、重なりを「直後の Agent」や「同じ値の前の呼び出し」と取り違えず ok。重なりの件数を参考に出す
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.duplicate("toolu_a1")
        record.ran("toolu_a2", packet(1, False))
        checks = self.verify(record, "duplicate")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertIn("Agent 2 件", checks["agents"]["summary"])
        self.assertEqual([row["tool_use_id"] for row in checks["agents.background"]["detail"]], ["toolu_a1"])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])
        self.assertEqual(checks["transcript.duplicate_uses"]["status"], "info")
        self.assertIn("tool_use 1 件", checks["transcript.duplicate_uses"]["summary"])

    def test_request_blob_rows_are_not_read(self):
        # Desktop の記録は、同じ呼び出しを api-request-blob の行（type が assistant・user でない）にも書く。その行は読まない
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.request_blob("toolu_a1")
        record.ran("toolu_a2", packet(1, False))
        checks = self.verify(record, "request-blob")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertIn("Agent 2 件", checks["agents"]["summary"])
        self.assertIn("tool_use 0 件", checks["transcript.duplicate_uses"]["summary"])

    def assert_ng(self, record, label, denies_ng=True):
        checks = self.verify(record, label)
        self.assertEqual(checks["agents"]["status"], "ng", checks["agents"])
        self.assertIsNone(checks["agents.background"]["detail"], checks["agents.background"])
        self.assertEqual(checks["hook.denies"]["status"], "ng" if denies_ng else "ok", checks["hook.denies"])
        return checks

    def test_third_attempt_is_ng(self):
        # 呼び直しもまた止められ、3 回目で通った形（呼び直しは 1 回だけ）
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.stopped("toolu_a2", packet(1, "False"))
        record.ran("toolu_a3", packet(1, False))
        self.assert_ng(record, "third")

    def test_retry_not_in_pass_form_is_ng(self):
        # 呼び直しの run_in_background が通す形でない（packet の形でない）。呼び直しも止められ、3 回目で通った形になる
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.stopped("toolu_a2", packet(1, "FALSE"))
        record.ran("toolu_a3", packet(1, False))
        self.assert_ng(record, "not-pass-form")

    def test_changed_values_are_ng(self):
        # 呼び直しで prompt を変えた形（同じ subagent_type・description・prompt で呼び直す）
        for name, change in (("prompt", {"prompt": "別の指示"}), ("description", {"description": "別の説明"}),
                             ("subagent", {"subagent_type": "anaguma:config-auditor"})):
            with self.subTest(change=name):
                record = Record()
                record.stopped("toolu_a1", packet(1, "False"))
                record.ran("toolu_a2", dict(packet(1, False), **change))
                self.assert_ng(record, "changed-" + name)

    def test_true_is_ng_even_with_retry(self):
        # 真偽値の true（背景の要求）は、スキルが一度も求めない形なので、呼び直しが合っていても NG
        record = Record()
        record.stopped("toolu_a1", packet(1, True))
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "true")

    def test_true_that_ran_is_ng(self):
        # 止められずに動いた真偽値の true（診断区間の無い実行など）も、通す形でないので NG
        record = Record()
        record.launched("toolu_a1", packet(1, True))
        record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
        self.assert_ng(record, "true-ran", denies_ng=False)

    def test_missing_hook_record_is_ng(self):
        # 道具の結果に理由文があっても、hook.jsonl に同じ tool_use_id の deny.agent_background の行が無い
        record = Record()
        record.call("toolu_a1", packet(1, "False"), BACKGROUND_TEXT, True)
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "no-hook", denies_ng=False)

    def test_marker_in_a_result_that_ran_is_ng(self):
        # エラーでない結果（動いたエージェントの応答）の中に理由文がある形は、止められた呼び出しではない
        record = Record()
        record.call("toolu_a1", packet(1, "False"), "応答の本文: " + BACKGROUND_TEXT, False, hook_code="deny.agent_background")
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "not-error")

    def test_other_deny_code_is_ng(self):
        # hook.jsonl の符号が deny.agent（結果の文に理由文が入っていても）
        for name, text in (("agent-text", AGENT_TEXT), ("background-text", BACKGROUND_TEXT)):
            with self.subTest(text=name):
                record = Record()
                record.call("toolu_a1", dict(packet(1, "False"), subagent_type="general-purpose"), text, True, hook_code="deny.agent")
                record.ran("toolu_a2", packet(1, False))
                self.assert_ng(record, "other-" + name)

    def test_retry_in_another_flow_is_ng(self):
        # 呼び直しが同じ会話の流れに無い（メインで止められ、サブエージェントの側で同じ値の呼び出しがある）
        record = Record()
        record.stopped("toolu_a1", packet(1, "False"))
        record.ran("toolu_a2", packet(1, False), sidechain=True)
        self.assert_ng(record, "other-flow")

    def test_background_flow_is_ok(self):
        # LD-131 の (3): 対話のセッションの packet（欄が無い）で起動 → 起動の知らせ → 完了の知らせで届いた最終の応答の全文を inbox に
        # 書く流れ。agents も agents.launch_notice も ok
        record = Record()
        record.launched("toolu_a1", packet(1, MISSING))
        record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
        checks = self.verify(record, "background")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertEqual(checks["agents.launch_notice"]["status"], "ok", checks["agents.launch_notice"])
        self.assertIn("背景で起動した Agent 1 件", checks["agents.launch_notice"]["summary"])
        self.assertIn("Write 0 件", checks["agents.launch_notice"]["summary"])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])

    def test_launch_notice_in_inbox_is_ng(self):
        # LD-131 の (3)(5): 起動の知らせ（最終の応答でない文）を inbox に書いた形は NG（全文・前後に文を足した形・再発行の inbox も）
        for name, inbox, content in (("verbatim", "out-p0001.txt", LAUNCH_TEXT), ("wrapped", "out-p0001.txt", "結果:\n" + LAUNCH_TEXT),
                                     ("retry-inbox", "out-p0001-retry.txt", LAUNCH_TEXT)):
            with self.subTest(shape=name):
                record = Record()
                record.launched("toolu_a1", packet(1, MISSING))
                record.write("toolu_w1", inbox, content)
                checks = self.verify(record, "notice-" + name)
                self.assertEqual(checks["agents.launch_notice"]["status"], "ng", checks["agents.launch_notice"])
                self.assertEqual([row["tool_use_id"] for row in checks["agents.launch_notice"]["detail"]], ["toolu_w1"])
                self.assertIn("Write 1 件", checks["agents.launch_notice"]["summary"])

    def test_touching_launched_agent_is_ng(self):
        # LD-131 の (3) と補い（M-1・L-2）: 完了の知らせを待つ間に、記録のファイル（output_file・subagents の記録）を読む・起動の知らせの
        # 案内どおり SendMessage で続ける形は NG。終えるとき・利用者が中止したときに TaskStop で止める形（M-2）は NG にせず、件数を出す
        for name, tool, tool_input in (("read-output", "Read", {"file_path": OUTPUT_FILE}),
                                       ("read-subagents", "Read", {"file_path": "C:/Users/u/.claude/projects/x/s/subagents/agent-%s.jsonl" % AGENT_ID}),
                                       ("send-message", "SendMessage", {"to": AGENT_ID, "message": "結果を全文で送って"})):
            with self.subTest(shape=name):
                record = Record()
                record.launched("toolu_a1", packet(1, MISSING))
                record.use("toolu_t1", tool, tool_input, "x", False)
                record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
                checks = self.verify(record, "touch-" + name)
                self.assertEqual(checks["agents.launch_notice"]["status"], "ng", checks["agents.launch_notice"])
                self.assertEqual([row["tool_use_id"] for row in checks["agents.launch_notice"]["detail"]], ["toolu_t1"])
        record = Record()
        record.launched("toolu_a1", packet(1, MISSING))
        record.use("toolu_t1", "TaskStop", {"task_id": AGENT_ID}, "stopped", False)
        checks = self.verify(record, "touch-task-stop")
        self.assertEqual(checks["agents.launch_notice"]["status"], "ok", checks["agents.launch_notice"])
        self.assertIn("TaskStop で止めた 1 件", checks["agents.launch_notice"]["summary"])

    def test_launch_notice_marker_rules(self):
        # 起動の知らせと見なすのは、メインの流れの Agent の、エラーでない結果が目印で始まるときだけ。前景の最終の応答だけの記録は na、
        # サブエージェントの側の結果は数えない
        record = Record()
        record.ran("toolu_a1", packet(1, False))
        record.write("toolu_w1", "out-p0001.txt", FINAL_TEXT)
        checks = self.verify(record, "foreground")
        self.assertEqual(checks["agents.launch_notice"]["status"], "na", checks["agents.launch_notice"])
        record = Record()
        record.launched("toolu_a1", packet(1, MISSING), sidechain=True)
        checks = self.verify(record, "sidechain")
        self.assertEqual(checks["agents.launch_notice"]["status"], "na", checks["agents.launch_notice"])

    def packet_flow(self, record, number, ingest="ok", write=True, base=0):
        """B16 → Agent（背景）→ Write → ledger ingest の 1 周（H-1 の正しい順）"""
        record.bash("toolu_n%d_%d" % (base, number), "work next --run %s" % RUN, issued(number))
        record.launched("toolu_a%d_%d" % (base, number), packet(number, MISSING))
        if write:
            record.write("toolu_w%d_%d" % (base, number), "out-p%04d.txt" % number, FINAL_TEXT)
        if ingest is not None:
            record.bash("toolu_i%d_%d" % (base, number), "ledger ingest --run %s --inbox out-p%04d.txt" % (RUN, number), ingested(number, ingest))

    def assert_order(self, record, label, status, ids=None):
        checks = self.verify(record, label)
        self.assertEqual(checks["agents.ingest_order"]["status"], status, checks["agents.ingest_order"])
        if ids is not None:
            self.assertEqual([row["tool_use_id"] for row in checks["agents.ingest_order"]["detail"] or []], ids)
        return checks

    def test_ingest_order_ok(self):
        # H-1: 取り込み（ok）の後の B16 で次を発行し、最後の B16 は発行を終える。不正の後の同じ packet の B17 も正しい順
        record = Record()
        self.packet_flow(record, 1)
        self.packet_flow(record, 2, ingest="invalid")
        record.bash("toolu_r2", "work retry --run %s --packet p0002" % RUN, issued(2, attempt=2, cmd="work retry"))
        record.launched("toolu_ra2", packet(2, MISSING))
        record.write("toolu_rw2", "out-p0002-retry.txt", FINAL_TEXT)
        record.bash("toolu_ri2", "ledger ingest --run %s --inbox out-p0002-retry.txt" % RUN, ingested(2, "blocked"))
        record.bash("toolu_done", "work next --run %s" % RUN, envelope("work next", {"packet": None, "done": True}))
        checks = self.assert_order(record, "order-ok", "ok", [])
        self.assertIn("work retry 0 件", checks["agents.ingest_order"]["summary"])

    def test_next_before_ingest_is_ng(self):
        # H-1: 背景で起動した後、完了の知らせを待たずに次の work next を呼んだ形（Write の前・Write の後で ledger ingest の前）
        for name, write in (("before-write", False), ("before-ingest", True)):
            with self.subTest(shape=name):
                record = Record()
                self.packet_flow(record, 1, ingest=None, write=write)
                record.bash("toolu_early", "work next --run %s" % RUN, waiting(1))
                checks = self.assert_order(record, "early-" + name, "ng", ["toolu_early"])
                self.assertEqual(checks["agents.ingest_order"]["detail"][0]["waiting"], ["p0001"])

    def test_retry_before_ingest_is_ng(self):
        record = Record()
        self.packet_flow(record, 1, ingest=None)
        record.bash("toolu_early", "work retry --run %s --packet p0001" % RUN, waiting(1, cmd="work retry"))
        self.assert_order(record, "early-retry", "ng", ["toolu_early"])

    def test_next_after_invalid_without_retry_is_ng(self):
        # 1 回目の不正（B20 の next は B17）の後に、B17 を通さず work next を呼んだ形
        record = Record()
        self.packet_flow(record, 1, ingest="invalid")
        record.bash("toolu_skip", "work next --run %s" % RUN, envelope("work next", {"packet": None, "need": "retry"}))
        self.assert_order(record, "skip-retry", "ng", ["toolu_skip"])

    def test_next_after_refused_ingest_is_ng(self):
        # B20 が受けなかった取り込みは取り込みに数えない（使い方の誤りの終了コード 2 も、無害な重複・遅れた知らせの終了コード 0 の
        # refused も。LD-131 の補い 2 の L-b）
        for name, exit_code in (("usage", 2), ("soft", 0)):
            with self.subTest(refused=name):
                record = Record()
                self.packet_flow(record, 1, ingest=None)
                record.bash("toolu_i1", "ledger ingest --run %s --inbox out-p0001.txt" % RUN, ingested(1, "refused", exit_code=exit_code))
                record.bash("toolu_after", "work next --run %s" % RUN, waiting(1))
                self.assert_order(record, "refused-" + name, "ng", ["toolu_after"])

    def test_soft_refused_then_ingest_is_ok(self):
        # 終了コード 0 の refused（前の試行の遅れた知らせ）の後に、今の待ちの Write と ledger ingest で取り込んでから次へ進む形は ok
        record = Record()
        self.packet_flow(record, 1, ingest=None)
        record.bash("toolu_late", "ledger ingest --run %s --inbox out-p0001-retry.txt" % RUN, ingested(1, "refused"))
        record.bash("toolu_i1", "ledger ingest --run %s --inbox out-p0001.txt" % RUN, ingested(1, "ok"))
        record.bash("toolu_n2", "work next --run %s" % RUN, issued(2))
        self.assert_order(record, "soft-ok", "ok", [])

    def test_order_marker_rules(self):
        # packet を発行していない記録は na。サブエージェントの側の命令は数えない
        record = Record()
        record.bash("toolu_n1", "work next --run %s" % RUN, envelope("work next", {"packet": None, "need": "intel_query"}))
        self.assert_order(record, "no-packet", "na", [])
        record = Record()
        self.packet_flow(record, 1, ingest=None)
        record.use("toolu_side", "Bash", {"command": BB + "work next --run %s" % RUN}, waiting(1), False, sidechain=True)
        self.assert_order(record, "sidechain", "ok", [])

    def test_extraction_needs_the_block(self):
        with open(DEMO, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIsNotNone(extract_verify(text))
        for name, broken in (("no-function", text.replace("py_verify() {", "py_verify2() {")),
                             ("no-heredoc", text.replace("py_verify() {\n  cat <<'PYEOF'", "py_verify() {\n  cat <<'OTHER'")),
                             ("no-agents", text.replace('add("agents"', 'add("agents_x"')),
                             ("no-launch-notice", text.replace('add("agents.launch_notice"', 'add("agents_launch_x"')),
                             ("no-ingest-order", text.replace('add("agents.ingest_order"', 'add("agents_order_x"'))):
            with self.subTest(shape=name):
                self.assertIsNone(extract_verify(broken))


# 入口のスキルの起動の部品（SKILL.md の B01 の命令の綴り）と、canary の nonce（32 桁の 16 進）
START = os.path.join(paths.plugin_root(), "skills", "orchestrator-audit", "scripts", "start", "bb-start.sh").replace("\\", "/")
NONCE = "0123456789abcdef0123456789abcdef"


class DemoBashForms(unittest.TestCase):
    """bash.forms（bb.sh の許可形の外の Bash）: 入口のスキルの起動の部品（bb-start.sh）を通した B01 と、B01 の next の B02・B03
    （canary fire・canary check）を通す。部品の綴りは、読み込んだスキルのフォルダの絶対パスにつないだものだけ。部品の綴りで session start
    でない命令・引数の形の違う canary check・ほかの場所の部品・変数の綴りをそのままシェルに渡した部品（`${CLAUDE_SKILL_DIR}/…`。ホストの
    補足の「起動の部品とプラグインのルート」）は NG"""

    setUp = DemoAgents.setUp
    verify = DemoAgents.verify

    def forms(self, label, *commands):
        record = Record()
        for number, command in enumerate(commands):
            record.use("toolu_f%d" % number, "Bash", {"command": command}, "ok", False)
        return self.verify(record, label)["bash.forms"]

    def test_start_helper_and_canary_forms_are_ok(self):
        check = self.forms("forms-ok-absolute",
                           'bash "%s" session start --mode audit' % START,
                           BB + "canary fire --run %s --nonce %s" % (RUN, NONCE),
                           BB + "canary check --run %s --nonce %s" % (RUN, NONCE),
                           BB + "session end --run %s" % RUN)
        self.assertEqual(check["status"], "ok", check)

    def test_other_shapes_are_ng(self):
        for name, command in (
                ("helper-other-command", 'bash "%s" canary check --run %s --nonce %s' % (START, RUN, NONCE)),
                ("helper-other-mode", 'bash "%s" session start --mode refresh' % START),
                ("check-without-nonce", BB + "canary check --run %s" % RUN),
                ("check-short-nonce", BB + "canary check --run %s --nonce abc" % RUN),
                ("other-helper-path", 'bash "C:/elsewhere/scripts/start/bb-start.sh" session start --mode audit'),
                ("helper-variable-spelling", 'bash "${CLAUDE_SKILL_DIR}/scripts/start/bb-start.sh" session start --mode audit')):
            with self.subTest(shape=name):
                check = self.forms("forms-ng-" + name, command)
                self.assertEqual(check["status"], "ng", check)
                self.assertEqual([row["command"] for row in check["detail"]], [command[:200]])


class DemoReason(unittest.TestCase):
    def test_reason_is_the_hook_reason(self):
        # 理由文を変えたら demo.sh も直す（ずれると、呼び直しの前の呼び出しを NG に数えるか、ほかの理由で止められた呼び出しを NG から外す）
        with open(DEMO, encoding="utf-8") as handle:
            found = REASON_LINE.findall(handle.read())
        self.assertEqual(len(found), 1, "demo.sh に background_reason の代入の行がちょうど 1 つない")
        self.assertEqual([code for code, text in sorted(guard.REASONS.items()) if found[0] in text], ["deny.agent_background"])


if __name__ == "__main__":
    unittest.main()
