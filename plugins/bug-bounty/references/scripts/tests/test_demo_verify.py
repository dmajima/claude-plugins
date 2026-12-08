"""orchestrator-audit の evals/demo.sh の verify（記録の機械検査）の Agent の照らし（LD-130 の (6) の補い。指摘 1・2・7 の (d)）。

demo.sh を実行せず、埋め込みの python（py_verify のヒアドキュメント）を文字列として取り出して一時のフォルダに書き出し、合成の
会話の記録（JSONL）と制御面の hook.jsonl を与えて、-I -B の python で起こす（環境は envpolicy.child_env の最小の環境）。
- NG から外すのは、手順どおりの呼び直しの前の呼び出しだけ: 同じ tool_use_id の deny・deny.agent_background の行があり、道具の結果が
  エラーで、同じ会話の流れの次の Agent が subagent_type・description・prompt を変えず run_in_background を真偽値の false にしたもの。
  外した呼び出しは型の揺れ（文字列・欄の欠落・null・数）ごとの件数を参考に出し、hook.denies もその行だけを NG に数えない
- 3 回目へ進む形・値を変えた呼び直し・真偽値の true・記録の欠け・エラーでない結果の目印・ほかの符号の拒否・別の会話の流れは NG
取り出せなければ落とす（空の合格にしない）。外部に通信しない
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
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
GOOD = {"description": "bug-bounty packet p0001（static-reviewer）", "prompt": "p0001 の packet を読む",
        "subagent_type": "bug-bounty:static-reviewer", "run_in_background": False}
# Claude Code がフックの止め（PreToolUse の終了コード 2）を道具の結果に入れる形。is_error が真で、本文は「PreToolUse:<道具> hook
# error: [<命令>]: <標準エラー>」と後ろの案内（vchecks/A の R1-default の Bash の止めの記録の形。理由文の 2 行は標準エラーのまま）
HOOK_PREFIX = 'PreToolUse:Agent hook error: [bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh"]: '
HOOK_SUFFIX = "\n\nThis hook comes from the bug-bounty plugin."
BACKGROUND_TEXT = HOOK_PREFIX + guard.DENY_HEAD + guard.REASONS["deny.agent_background"] + guard.DENY_TAIL + "\n送信を止める停止ファイル: x" + HOOK_SUFFIX
AGENT_TEXT = HOOK_PREFIX + guard.DENY_HEAD + guard.REASONS["deny.agent"] + guard.DENY_TAIL + "\n送信を止める停止ファイル: x" + HOOK_SUFFIX
MISSING = object()


def extract_verify(text):
    """demo.sh の py_verify のヒアドキュメントの本文（形が違う・Agent の照らしが無いときは None）"""
    lines = text.split("\n")
    if lines.count("py_verify() {") != 1:
        return None
    start = lines.index("py_verify() {")
    if start + 1 >= len(lines) or lines[start + 1] != "  cat <<'PYEOF'" or "PYEOF" not in lines[start + 2 :]:
        return None
    body = "\n".join(lines[start + 2 : lines.index("PYEOF", start + 2)]) + "\n"
    return body if 'add("agents"' in body and 'add("hook.denies"' in body else None


def packet(number, value=MISSING):
    """packet ごとに違う description・prompt の Agent の入力（value は run_in_background。MISSING なら欄を除く）"""
    data = dict(GOOD, description="bug-bounty packet p%04d（static-reviewer）" % number, prompt="p%04d の packet を読む" % number)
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

    def call(self, tool_use_id, tool_input, text, error, sidechain=False, hook_code=None):
        extra = {"isSidechain": True} if sidechain else {}
        self.rows.append(dict({"type": "assistant", "sessionId": SID, "timestamp": "2026-12-08T00:00:00.000Z",
                               "message": {"role": "assistant", "content": [{"type": "tool_use", "id": tool_use_id, "name": "Agent", "input": tool_input}]}},
                              **extra))
        self.rows.append(dict({"type": "user", "sessionId": SID, "timestamp": "2026-12-08T00:00:01.000Z",
                               "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_use_id, "content": text, "is_error": error}]}},
                              **extra))
        if hook_code is not None:
            decision = hook_code.split(".")[0]
            self.hook.append({"schema": "bb.hook/1", "tool": "Agent", "decision": decision, "code": hook_code, "tool_use_id": tool_use_id})

    def stopped(self, tool_use_id, tool_input, **extra):
        """フックが deny.agent_background で止めた呼び出し（エラーの結果に理由文。hook.jsonl に deny の行）"""
        self.call(tool_use_id, tool_input, BACKGROUND_TEXT, True, hook_code="deny.agent_background", **extra)

    def ran(self, tool_use_id, tool_input, **extra):
        """通って動いた呼び出し（エージェントの最終の応答。hook.jsonl に allow.agent の行）"""
        self.call(tool_use_id, tool_input, "エージェントの最終の応答（json ブロックつき）", False, hook_code="allow.agent", **extra)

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

    def verify(self, record, label):
        work = os.path.realpath(tempfile.mkdtemp(prefix="bb-demo-verify-"))
        self.addCleanup(shutil.rmtree, work, True)
        demo = os.path.join(work, "demo")
        home = os.path.join(work, "home")
        control = os.path.join(home, ".claude", ".local", "plugins", "bug-bounty", "control", SID)
        os.makedirs(os.path.join(demo, "state"))
        os.makedirs(control)
        with open(os.path.join(demo, "state", "demo.json"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("{}\n")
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

    def test_retry_is_not_ng_and_counted(self):
        record = Record()
        record.stopped("toolu_a1", packet(1, "false"))
        record.ran("toolu_a2", packet(1, False))
        checks = self.verify(record, "retry")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertEqual(checks["agents.background"]["status"], "info")
        self.assertIn("Agent 1 件", checks["agents.background"]["summary"])
        self.assertIn("文字列 1", checks["agents.background"]["summary"])
        self.assertEqual([(row["tool_use_id"], row["kind"]) for row in checks["agents.background"]["detail"]], [("toolu_a1", "文字列")])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])
        self.assertIn("NG に数えない行 1 件", checks["hook.agent_background"]["summary"])

    def test_value_kinds_are_counted(self):
        # 型の揺れ（文字列・欄の欠落・null・数）を、packet ごとに 1 回の呼び直しで直したもの。種類ごとの件数を参考に出す
        record = Record()
        for number, value in ((1, "false"), (2, MISSING), (3, None), (4, 0)):
            record.stopped("toolu_s%d" % number, packet(number, value))
            record.ran("toolu_r%d" % number, packet(number, False))
        checks = self.verify(record, "kinds")
        self.assertEqual(checks["agents"]["status"], "ok", checks["agents"])
        self.assertEqual(sorted(row["kind"] for row in checks["agents.background"]["detail"]), sorted(["文字列", "欄の欠落", "null", "数"]))
        for kind in ("文字列 1", "欄の欠落 1", "null 1", "数 1"):
            with self.subTest(kind=kind):
                self.assertIn(kind, checks["agents.background"]["summary"])
        self.assertEqual(checks["hook.denies"]["status"], "ok", checks["hook.denies"])

    def test_duplicated_tool_use_is_counted_once(self):
        # 止められた呼び出しの tool_use と結果が 2 回記録され（2 回目は timestamp の無い行）、そのあと正しい呼び直しがある記録。
        # 同じ id は最初の 1 つだけを数えるので、重なりを「直後の Agent」や「同じ値の前の呼び出し」と取り違えず ok。重なりの件数を参考に出す
        record = Record()
        record.stopped("toolu_a1", packet(1, "false"))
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
        record.stopped("toolu_a1", packet(1, "false"))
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
        record.stopped("toolu_a1", packet(1, "false"))
        record.stopped("toolu_a2", packet(1, "false"))
        record.ran("toolu_a3", packet(1, False))
        self.assert_ng(record, "third")

    def test_changed_values_are_ng(self):
        # 呼び直しで prompt を変えた形（同じ subagent_type・description・prompt で呼び直す）
        for name, change in (("prompt", {"prompt": "別の指示"}), ("description", {"description": "別の説明"}),
                             ("subagent", {"subagent_type": "bug-bounty:config-auditor"})):
            with self.subTest(change=name):
                record = Record()
                record.stopped("toolu_a1", packet(1, "false"))
                record.ran("toolu_a2", dict(packet(1, False), **change))
                self.assert_ng(record, "changed-" + name)

    def test_true_is_ng_even_with_retry(self):
        # 真偽値の true（背景の要求）は、スキルが一度も求めない形なので、呼び直しが合っていても NG
        record = Record()
        record.stopped("toolu_a1", packet(1, True))
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "true")

    def test_missing_hook_record_is_ng(self):
        # 道具の結果に理由文があっても、hook.jsonl に同じ tool_use_id の deny.agent_background の行が無い
        record = Record()
        record.call("toolu_a1", packet(1, "false"), BACKGROUND_TEXT, True)
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "no-hook", denies_ng=False)

    def test_marker_in_a_result_that_ran_is_ng(self):
        # エラーでない結果（動いたエージェントの応答）の中に理由文がある形は、止められた呼び出しではない
        record = Record()
        record.call("toolu_a1", packet(1, "false"), "応答の本文: " + BACKGROUND_TEXT, False, hook_code="deny.agent_background")
        record.ran("toolu_a2", packet(1, False))
        self.assert_ng(record, "not-error")

    def test_other_deny_code_is_ng(self):
        # hook.jsonl の符号が deny.agent（結果の文に理由文が入っていても）
        for name, text in (("agent-text", AGENT_TEXT), ("background-text", BACKGROUND_TEXT)):
            with self.subTest(text=name):
                record = Record()
                record.call("toolu_a1", dict(packet(1, "false"), subagent_type="general-purpose"), text, True, hook_code="deny.agent")
                record.ran("toolu_a2", packet(1, False))
                self.assert_ng(record, "other-" + name)

    def test_retry_in_another_flow_is_ng(self):
        # 呼び直しが同じ会話の流れに無い（メインで止められ、サブエージェントの側で同じ値の呼び出しがある）
        record = Record()
        record.stopped("toolu_a1", packet(1, "false"))
        record.ran("toolu_a2", packet(1, False), sidechain=True)
        self.assert_ng(record, "other-flow")

    def test_extraction_needs_the_block(self):
        with open(DEMO, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIsNotNone(extract_verify(text))
        for name, broken in (("no-function", text.replace("py_verify() {", "py_verify2() {")),
                             ("no-heredoc", text.replace("py_verify() {\n  cat <<'PYEOF'", "py_verify() {\n  cat <<'OTHER'")),
                             ("no-agents", text.replace('add("agents"', 'add("agents_x"'))):
            with self.subTest(shape=name):
                self.assertIsNone(extract_verify(broken))


if __name__ == "__main__":
    unittest.main()
