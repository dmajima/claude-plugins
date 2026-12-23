# フックの python の段の鍵の一覧・側の縛り・締め切りの予算・canary-seen の試験（12-desktop-cowork-design の 3.3.2・3.8.2・3.1.5。
# LD-114 の (2)(3)・LD-121 の (3)(5)・LD-122 の (1)。CLI と Code の面にも効く分）
# - 鍵の一覧: 診断区間の中と封印のモードのシェルの道具は、tool_input の直下の鍵が許可名の /2 の input_keys の中だけ（Bash は command・
#   description・timeout、PowerShell は観測した command・description〔vchecks/A の R13-ps〕）。診断区間の前の自己確認（canary）には当てない
#   （今の CLI の振る舞い）
# - 表に無い名前のシェル（Cowork の仮想マシンのシェル mcp__workspace__bash など）は、表に無い道具と同じく止める（LD-133）
# - 予算: --remain の残りより 3 秒短い予算を超えたら、許可を止めに替え、許可の記録・witness・canary の記録・回答の記録を書かない
# - canary-seen: pending が当たったら、ENTRY の一致によらず pending のある基点の control/{sid}/canary-seen/{ルートの SHA-256}.json
#   を書く。canary.json は ENTRY が合うときだけ（CLI は置き換え）
# 制御面は一時フォルダに作り、時計は注入する（利用者のホーム側の基点に触れない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import askbind, jsonio, paths, safe_io, schema, surface, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261123T010204Z-5e6f7a8b"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
NONCE = "0123456789abcdef0123456789abcdef"
PLAN = "ab" * 32
ROOT = "C:/plug"
OTHER_ROOT = "C:/other-copy/anaguma/0.1.0"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"
B05 = 'bash "%s" preflight run --run %s' % (ENTRY, RUN)
B31 = 'bash "%s" session end --run %s' % (ENTRY, RUN)
QUESTIONS = [{"question": "q1", "header": "h", "options": [{"label": "a", "description": "d"}, {"label": "b", "description": "d"}], "multiSelect": False}]


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class Mono(object):
    """偽の monotonic（呼ぶたびに step 秒進む）"""

    def __init__(self, step=0.0):
        self.t = 100.0
        self.step = step

    def __call__(self):
        value = self.t
        self.t += self.step
        return value


def hook_input(tool, tool_input, event="PreToolUse", tool_use_id="toolu_01", **extra):
    data = {"session_id": SID, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default", "hook_event_name": event,
            "tool_name": tool, "tool_input": tool_input, "tool_use_id": tool_use_id}
    data.update(extra)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-keys-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "c" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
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

    def decide(self, tool, tool_input, budget=None):
        return guard.decide_window(hook_input(tool, tool_input), SID, self.deps, ROOT, self.allow, budget)

    def log_lines(self):
        path = paths.hook_log_path(self.deps, SID)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


class InputKeys(Base):
    ROWS = (
        ("bash-all", "Bash", {"command": B05, "description": "d", "timeout": 1000}, "allow.form.B05"),
        ("bash-command", "Bash", {"command": B05}, "allow.form.B05"),
        ("bash-extra", "Bash", {"command": B05, "x": 1}, "deny.input_keys"),
        ("bash-background-false", "Bash", {"command": B05, "run_in_background": False}, "deny.input_keys"),
        ("bash-sandbox", "Bash", {"command": B05, "dangerouslyDisableSandbox": True}, "deny.input_keys"),
        ("bash-env", "Bash", {"command": B05, "env": {"PATH": "/x"}}, "deny.input_keys"),
        ("bash-cwd", "Bash", {"command": B05, "cwd": "/tmp"}, "deny.input_keys"),
        ("bash-nested-first", "Bash", {"command": "cat x", "description": {"command": B05}}, "deny.bash_form"),
        ("bash-no-command", "Bash", {"description": "d"}, "deny.bash_form"),
        ("powershell-command", "PowerShell", {"command": B05}, "allow.form.B05"),
        ("powershell-description", "PowerShell", {"command": B05, "description": "d"}, "allow.form.B05"),
        ("powershell-timeout", "PowerShell", {"command": B05, "timeout": 1000}, "deny.input_keys"),
        # LD-133: Cowork の仮想マシンのシェルは表に無い道具と同じ
        ("vm-shell", "mcp__workspace__bash", {"command": B05}, "deny.not_allowed"),
    )

    def test_window_rows(self):
        self.open_window()
        for name, tool, tool_input, code in self.ROWS:
            with self.subTest(row=name):
                before = len(self.log_lines())
                decision = self.decide(tool, tool_input)
                self.assertEqual(decision.code, code)
                self.assertEqual(decision.exit_code, 0 if code.startswith("allow.") else 2)
                logged = self.log_lines()
                self.assertEqual(len(logged), before + 1)
                self.assertEqual(logged[-1]["code"], code)
                if code == "deny.input_keys":
                    self.assertIn(guard.REASONS["deny.input_keys"], decision.lines[0])
                    self.assertNotIn("bash \"", "\n".join(decision.lines))

    def test_keys_check_catches(self):
        # 照らしを外した本体（input_keys に全部の鍵を返す）では、一覧の外の鍵が通ってしまう（この試験が誤りを捕まえることの確かめ）
        self.open_window()
        with mock.patch.object(guard.Allowlist, "input_keys", lambda self_, tool: frozenset(["command", "description", "timeout", "x"])):
            self.assertEqual(self.decide("Bash", {"command": B05, "x": 1}).code, "allow.form.B05")
        self.assertEqual(self.decide("Bash", {"command": B05, "x": 1}).code, "deny.input_keys")

    def test_sealed_b31(self):
        # 封印のモードの B31（python の段）も鍵の一覧とシェルの道具の名前で照らす
        window.create_seal(self.deps, SID, RUN)
        for tool, tool_input, code in (
            ("Bash", {"command": B31, "description": "d"}, "allow.sealed_end"),
            ("Bash", {"command": B31, "x": 1}, "deny.sealed"),
            ("PowerShell", {"command": B31, "description": "d"}, "allow.sealed_end"),
            ("PowerShell", {"command": B31}, "allow.sealed_end"),
            ("mcp__workspace__bash", {"command": B31}, "deny.sealed"),
        ):
            with self.subTest(tool=tool, keys=sorted(tool_input)):
                self.assertEqual(self.decide(tool, tool_input).code, code)

    def test_canary_keeps_cli_behaviour(self):
        # 診断区間の前の自己確認には鍵の一覧を当てない（PowerShell に一覧の外の鍵 timeout を付けた B02 も今どおり記録する）
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        command = 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)
        decision = guard.decide_canary(hook_input("PowerShell", {"command": command, "timeout": 1000}), SID, "", self.deps, ROOT, self.allow)
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.canary"))
        record = safe_io.read_json(paths.canary_path(self.deps, SID))
        self.assertEqual(record["tool_name"], "PowerShell")
        # 表に無い名前のシェル（Cowork の仮想マシンのシェル）は canary の段で扱わない（LD-133）
        shutil.rmtree(paths.control_dir(self.deps))
        decision = guard.decide_canary(hook_input("mcp__workspace__bash", {"command": command}), SID, "", self.deps, ROOT, self.allow)
        self.assertEqual((decision.exit_code, decision.code), (0, "pass.no_window"))
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))


class Deadline(Base):
    def test_budget_boundary(self):
        mono = Mono()
        budget = guard.Budget(4, mono)
        mono.t = 100.99
        self.assertTrue(budget.ok())
        mono.t = 101.0
        self.assertFalse(budget.ok())
        self.assertTrue(guard.Budget(None, mono).ok())
        # 残りが予算の幅（3 秒）以下なら最初から超えている
        self.assertFalse(guard.Budget(3, Mono()).ok())

    def test_allow_becomes_deadline_without_record(self):
        # 予算を超えた許可は止めに替え、許可の記録（allow の行）は書かない。時間切れの事実（deny.deadline）の 1 行だけを残す
        self.open_window()
        decision = self.decide("Bash", {"command": B05}, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.deadline"))
        self.assertIn(guard.REASONS["deny.deadline"], decision.lines[0])
        lines = self.log_lines()
        self.assertEqual([(line["decision"], line["code"]) for line in lines], [("deny", "deny.deadline")])
        self.assertEqual(schema.validate(lines[0], schema.HOOK_LINE), [])
        self.assertEqual(lines[0]["tool_use_id"], "toolu_01")
        # 予算の内なら通して記録し、判定にかかった時間（ミリ秒）を残す
        decision = self.decide("Bash", {"command": B05}, guard.Budget(19, Mono(step=0.25)))
        self.assertEqual(decision.code, "allow.form.B05")
        line = self.log_lines()[-1]
        self.assertEqual(schema.validate(line, schema.HOOK_LINE), [])
        self.assertIsInstance(line["elapsed_ms"], int)
        self.assertGreaterEqual(line["elapsed_ms"], 250)

    def test_denials_are_not_written_over_budget(self):
        # 時間切れの符号でない止め（予算の外で決まった止め）の行は、今までどおり書かない
        self.open_window()
        decision = self.decide("Edit", {"file_path": "x"}, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.edit_family"))
        self.assertEqual(self.log_lines(), [])
        self.assertTrue(guard.after_budget_loggable(guard.Decision(0, "pass.deadline")))
        self.assertTrue(guard.after_budget_loggable(guard.Decision(0, "post.deadline")))
        self.assertFalse(guard.after_budget_loggable(guard.Decision(2, "deny.edit_family")))
        self.assertFalse(guard.after_budget_loggable(guard.Decision(0, "allow.fast")))

    def test_witness_is_not_written_over_budget(self):
        self.open_window()
        record = {"schema": "bb.nonce/1", "run_id": RUN, "plan_hash": PLAN, "nonce_sha256": jsonio.sha256_hex(NONCE),
                  "issued_at": jsonio.iso_utc(self.clock.now()), "expires_at": jsonio.iso_utc(self.clock.now() + timedelta(seconds=300)), "consumed_at": None}
        safe_io.ensure_dir(paths.nonce_dir(self.deps, SID), self.roots)
        safe_io.write_json(paths.nonce_path(self.deps, SID, NONCE), record, self.roots)
        command = 'bash "%s" probe run --run %s --plan-hash %s --nonce %s' % (ENTRY, RUN, PLAN, NONCE)
        decision = self.decide("Bash", {"command": command, "timeout": 120000}, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.deadline"))
        self.assertFalse(os.path.exists(paths.witness_path(self.deps, SID, NONCE)))
        # record_witness も予算を超えたら書かない（許可を止めに替える前の段で）
        code = guard.record_witness(json.loads(hook_input("Bash", {"command": command})), SID, self.deps, RUN, PLAN, NONCE, 120000, guard.Budget(3, Mono()))
        self.assertEqual(code, "deny.deadline")
        self.assertFalse(os.path.exists(paths.witness_path(self.deps, SID, NONCE)))

    def test_canary_is_not_written_over_budget(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        command = 'bash "%s" canary fire --run %s --nonce %s' % (ENTRY, RUN, nonce)
        decision = guard.decide_canary(hook_input("Bash", {"command": command}), SID, "", self.deps, ROOT, self.allow, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (0, "pass.deadline"))
        self.assertFalse(os.path.exists(paths.session_dir(self.deps, SID)))
        # セッションのフォルダがあれば、canary の記録は書かずに時間切れの事実（pass.deadline）の 1 行だけを残す
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        decision = guard.decide_canary(hook_input("Bash", {"command": command}), SID, "", self.deps, ROOT, self.allow, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (0, "pass.deadline"))
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))
        self.assertEqual([(line["decision"], line["code"]) for line in self.log_lines()], [("pass", "pass.deadline")])

    def test_answer_is_not_written_over_budget(self):
        self.open_window()
        pre = guard.decide_window(hook_input("AskUserQuestion", {"questions": QUESTIONS}), SID, self.deps, ROOT, self.allow)
        self.assertEqual(pre.code, "allow.ask")
        raw = hook_input("AskUserQuestion", {"questions": QUESTIONS, "answers": {"q1": "a"}}, event="PostToolUse")
        decision = guard.decide_answer(raw, SID, self.deps, guard.Budget(3, Mono()))
        self.assertEqual((decision.exit_code, decision.code), (0, "post.deadline"))
        self.assertIsNone(askbind.read_record(self.deps, SID, "toolu_01"))
        # 時間切れの事実（post.deadline）の行は残す
        self.assertEqual(self.log_lines()[-1]["code"], "post.deadline")
        decision = guard.decide_answer(raw, SID, self.deps, guard.Budget(19, Mono()))
        self.assertEqual(decision.code, "post.recorded")

    def test_main_passes_the_remain(self):
        self.open_window()
        err = io.StringIO()
        out = io.StringIO()
        mono = Mono()
        deps = self.deps.replace(monotonic=mono)
        argv = ["--phase", "window", "--sid", SID, "--env-flags", "", "--remain", "3"]
        with contextlib.redirect_stdout(out):
            code = guard.main(argv, deps=deps, stdin=io.BytesIO(hook_input("Bash", {"command": B05})), stderr=err, plugin_root=ROOT, allow=self.allow)
        self.assertEqual(code, 2)
        self.assertIn(guard.REASONS["deny.deadline"], err.getvalue())
        self.assertEqual([line["code"] for line in self.log_lines()], ["deny.deadline"])
        argv[-1] = "19"
        with contextlib.redirect_stdout(out):
            code = guard.main(argv, deps=deps, stdin=io.BytesIO(hook_input("Bash", {"command": B05})), stderr=err, plugin_root=ROOT, allow=self.allow)
        self.assertEqual(code, 0)
        self.assertIn("elapsed_ms", self.log_lines()[-1])
        self.assertEqual(out.getvalue(), "")

    def test_budget_check_catches(self):
        # 予算の照らしを外した本体では、予算を超えても許可して記録してしまう（この試験が誤りを捕まえることの確かめ）
        self.open_window()
        with mock.patch.object(guard.Budget, "ok", lambda self_: True):
            self.assertEqual(self.decide("Bash", {"command": B05}, guard.Budget(3, Mono())).code, "allow.form.B05")
        self.assertEqual(len(self.log_lines()), 1)


class CanarySeen(Base):
    def canary(self, nonce, root=ROOT, entry=ENTRY, tool="Bash", env=None):
        command = 'bash "%s" canary fire --run %s --nonce %s' % (entry, RUN, nonce)
        deps = self.deps if env is None else self.deps.replace(env=env)
        return guard.decide_canary(hook_input(tool, {"command": command}), SID, "", deps, root, self.allow)

    def seen_path(self, root):
        return paths.canary_seen_path(self.deps, SID, surface.plugin_root_sha256(root))

    def test_matching_entry_writes_seen_and_canary(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        decision = self.canary(nonce, env={"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.canary", [guard.CANARY_MESSAGE]))
        seen = safe_io.read_json(self.seen_path(ROOT))
        self.assertEqual(schema.validate(seen, schema.CANARY_SEEN), [])
        self.assertEqual((seen["run_id"], seen["plugin_root_sha256"]), (RUN, surface.plugin_root_sha256(ROOT)))
        record = safe_io.read_json(paths.canary_path(self.deps, SID))
        self.assertEqual(schema.validate(record, schema.CANARY), [])
        self.assertEqual((record["tool_name"], record["hook_entrypoint"], record["hook_attended"]), ("Bash", "cli", "1"))
        # LD-133: 分かれた形の欄（hook_os・topology など）は書かない
        self.assertFalse({"hook_os", "topology", "anchor", "base_host", "plugin_digest", "client_version"} & set(record))
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), {surface.plugin_root_sha256(ROOT)})

    def test_odd_environment_values_are_not_recorded(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        self.canary(nonce, env={"CLAUDE_CODE_ENTRYPOINT": "a b/c", "CLAUDE_CODE_SESSION_ATTENDED": "x" * 9})
        record = safe_io.read_json(paths.canary_path(self.deps, SID))
        self.assertEqual((record["hook_entrypoint"], record["hook_attended"]), (None, None))

    def test_other_copy_writes_seen_only(self):
        # Desktop から同期した写しと CLI で入れた写しが両方有効: ほかの写しの bb.sh を指す命令は、canary-seen だけを残して通す
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        decision = self.canary(nonce, root=OTHER_ROOT)
        self.assertEqual((decision.exit_code, decision.code), (0, "pass.no_window"))
        self.assertTrue(os.path.exists(self.seen_path(OTHER_ROOT)))
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))
        # 同じ実行の本来の写しのフックも記録すると、B03 は 2 つを数える
        self.canary(nonce)
        self.assertEqual(len(window.canary_seen_roots(self.deps, SID, RUN)), 2)
        # 別の実行の古い記録は数えない（I-b）
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN2), set())

    def test_no_pending_writes_nothing(self):
        for nonce in (NONCE, None):
            with self.subTest(nonce=nonce):
                if nonce is None:
                    real = window.issue_pending(self.deps, RUN2, ENTRY)
                    decision = self.canary(real)
                else:
                    decision = self.canary(nonce)
                self.assertEqual(decision.exit_code, 0)
                self.assertFalse(os.path.exists(paths.session_dir(self.deps, SID)))

    def test_replaces_old_canary_in_cli(self):
        # LD-122 の (3): CLI では同じルートの古い実行の記録を置き換える（同じセッションで B01 からやり直す）
        first = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        self.assertEqual(self.canary(first).exit_code, 2)
        window.remove_pending(self.deps, first)
        self.clock.t += 1
        second = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        self.assertEqual(self.canary(second).exit_code, 2)
        record = safe_io.read_json(paths.canary_path(self.deps, SID))
        self.assertEqual(record["nonce_sha256"], jsonio.sha256_hex(second))

    def test_seen_failure_keeps_canary_unwritten(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        safe_io.write_bytes(paths.canary_seen_dir(self.deps, SID), b"not a folder", self.roots)
        decision = self.canary(nonce)
        self.assertEqual(decision.exit_code, 2)
        self.assertIn("canary.json", decision.lines[-1])
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))

    def test_seen_check_catches(self):
        # canary-seen を書かない本体では、ほかの写しの記録が残らない（この試験が誤りを捕まえることの確かめ）
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        self.clock.t += 1
        with mock.patch.object(guard, "write_canary_seen", lambda *args: True):
            self.canary(nonce, root=OTHER_ROOT)
        self.assertFalse(os.path.exists(self.seen_path(OTHER_ROOT)))


if __name__ == "__main__":
    unittest.main()
