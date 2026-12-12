# 診断区間の中の bb.sh の命令の実行 ID の束縛の試験（LD-94 の (2)。hooks/guard.py の _decide_command）
# - 診断区間の中の許可形（B04〜B31）は、--run が診断区間の印の run_id と一致するときだけ通す（B26 は nonce の束縛に加えて）
# - 診断区間を終える命令（B32）は従来どおり診断区間の run_id だけ。封印のモードの B31 は封印の run_id のまま
# 制御面は一時のホームに作る（利用者のホーム側の基点に触れない）。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
OTHER_RUN = "r20261123T010203Z-99999999"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
NONCE = "0123456789abcdef0123456789abcdef"
PLAN = "ab" * 32
ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


def hook_input(tool_input, tool="Bash"):
    data = {"session_id": SID, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default", "hook_event_name": "PreToolUse",
            "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"}
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def command(rest):
    return 'bash "%s" %s' % (ENTRY, rest)


class RunBinding(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-winrun-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.allow = guard.load_allowlist()
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, RUN)),
            "inbox": safe_io.to_slash(paths.inbox_dir(self.deps, RUN)),
            "workspace": safe_io.to_slash(paths.workspace_dir(self.deps, RUN)),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        window.create_window(self.deps, SID, RUN, "retest", venv, ENTRY, work, capability)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def decide(self, tool_input, tool="Bash"):
        return guard.decide_window(hook_input(tool_input, tool), SID, self.deps, ROOT, self.allow)

    def test_every_window_form_needs_the_window_run(self):
        rests = (
            "args validate --run %s --inbox args.txt",
            "preflight run --run %s",
            "scope show --run %s",
            "ask record --run %s --step approve --inbox answer-approve.json",
            "work retry --run %s --packet p0001",
            "ledger ingest --run %s --inbox out-p0001.txt",
            "report render --run %s",
            "tree verify --run %s",
            "session end --run %s",
        )
        for rest in rests:
            with self.subTest(rest=rest):
                own = self.decide({"command": command(rest % RUN)})
                self.assertEqual(own.exit_code, 0)
                self.assertTrue(own.code.startswith("allow.form."))
                other = self.decide({"command": command(rest % OTHER_RUN)})
                self.assertEqual((other.exit_code, other.code), (2, "deny.other_run"))
                self.assertEqual(len(other.lines), 2)
                self.assertNotIn(OTHER_RUN, "\n".join(other.lines))
                self.assertNotIn("bash \"", "\n".join(other.lines))
        # PowerShell の道具でも同じ
        self.assertEqual(self.decide({"command": command("preflight run --run %s" % OTHER_RUN)}, tool="PowerShell").code, "deny.other_run")

    def test_probe_run_needs_both(self):
        # B26 は、発行の記録（nonce）があっても --run が診断区間と違えば止める（witness を書かない）
        digest = jsonio.sha256_hex(NONCE)
        record = {"schema": "bb.nonce/1", "run_id": OTHER_RUN, "plan_hash": PLAN, "nonce_sha256": digest,
                  "issued_at": jsonio.iso_utc(self.clock.now() - timedelta(seconds=10)), "expires_at": jsonio.iso_utc(self.clock.now() + timedelta(seconds=600)),
                  "consumed_at": None}
        safe_io.ensure_dir(paths.nonce_dir(self.deps, SID), self.roots)
        safe_io.write_json(paths.nonce_path(self.deps, SID, NONCE), record, self.roots)
        rest = "probe run --run %s --plan-hash %s --nonce %s" % (OTHER_RUN, PLAN, NONCE)
        decision = self.decide({"command": command(rest), "timeout": 120000})
        self.assertEqual(decision.code, "deny.other_run")
        self.assertFalse(os.path.exists(paths.witness_path(self.deps, SID, NONCE)))

    def test_close_and_seal_keep_their_rules(self):
        # B32 は診断区間の run_id の命令だけ（従来どおり。違えば deny.bash_form）
        self.assertEqual(self.decide({"command": command("window close --run %s" % RUN)}).code, "allow.close")
        self.assertEqual(self.decide({"command": command("window close --run %s" % OTHER_RUN)}).code, "deny.bash_form")
        # 封印のモードの B31 は封印の run_id で決める
        window.create_seal(self.deps, SID, RUN)
        window.close_window(self.deps, SID)
        self.assertEqual(self.decide({"command": command("session end --run %s" % RUN)}).code, "allow.sealed_end")
        self.assertEqual(self.decide({"command": command("session end --run %s" % OTHER_RUN)}).code, "deny.sealed")


if __name__ == "__main__":
    unittest.main()
