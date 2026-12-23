# 発行の記録と witness の掃除・照合の L1（AC-11・INV-33）。表は tables/ac11_probe_nonce_sweep.json。通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
import probe  # noqa: E402
from core import jsonio, paths, safe_io, schema  # noqa: E402
from hooks import guard  # noqa: E402
from probe import witness  # noqa: E402


def _count(value):
    n = witness.NONCE_KEEP_MAX
    return {"N-1": n - 1, "N": n, "N+1": n + 1}[value] if isinstance(value, str) else value


def _place(fx, index, age_s, with_witness=False, consumed=False):
    """先に置く発行の記録（と witness）。nonce は位置から作る"""
    nonce = "%032x" % (0xF00D0000 + index)
    issued = fx.time.now() - timedelta(seconds=age_s)
    record = witness.new_record(pl.RUN_ID, fx.plan_hash, nonce, issued)
    if consumed:
        record["consumed_at"] = jsonio.iso_utc(issued + timedelta(seconds=1))
    roots = paths.roots(fx.deps)
    safe_io.ensure_dir(paths.nonce_dir(fx.deps, pl.SID), roots)
    safe_io.write_json(paths.nonce_path(fx.deps, pl.SID, nonce), record, roots)
    if with_witness:
        fx.write_witness(nonce, consumed_at=record["consumed_at"])
    return nonce


class NonceSweepTable(unittest.TestCase):
    def test_ac11_sweep_rows(self):
        table = pl.load_table("ac11_probe_nonce_sweep.json")
        for row in table["rows"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                fx = pl.Fixture()
                try:
                    placed = []
                    for index, item in enumerate(spec.get("existing", [])):
                        placed.append(_place(fx, index, pl.advance_of(item["age_s"]), item.get("witness", False), item.get("consumed", False)))
                    if "count" in spec:
                        # 古い順（位置の小さいものほど古い）に、どれも期限の内側
                        total = _count(spec["count"])
                        for index in range(total):
                            placed.append(_place(fx, index, total - index))
                    roots = paths.roots(fx.deps)
                    if spec.get("orphan_witness"):
                        safe_io.ensure_dir(paths.witness_dir(fx.deps, pl.SID), roots)
                        safe_io.write_bytes(os.path.join(paths.witness_dir(fx.deps, pl.SID), "a" * 64 + ".json"), b"{}\n", roots)
                    if spec.get("broken"):
                        safe_io.ensure_dir(paths.nonce_dir(fx.deps, pl.SID), roots)
                        safe_io.write_bytes(os.path.join(paths.nonce_dir(fx.deps, pl.SID), "b" * 64 + ".json"), b"not json\n", roots)
                    code, prepared = fx.prepare()
                    self.assertEqual((code, prepared["data"]["prepared"]), (0, True))
                    names = [name for name in safe_io.listdir(paths.nonce_dir(fx.deps, pl.SID)) if name.endswith(".json")]
                    self.assertEqual(len(names), _count(expect["total"]))
                    new_nonce = fx.nonce_of(prepared)
                    self.assertIn(jsonio.sha256_hex(new_nonce) + ".json", names)
                    if "kept" in expect:
                        kept = [index for index, nonce in enumerate(placed) if jsonio.sha256_hex(nonce) + ".json" in names]
                        self.assertEqual(kept, expect["kept"])
                    if "removed_oldest" in expect:
                        removed = [index for index, nonce in enumerate(placed) if jsonio.sha256_hex(nonce) + ".json" not in names]
                        self.assertEqual(removed, list(range(expect["removed_oldest"])))
                    witnesses = safe_io.listdir(paths.witness_dir(fx.deps, pl.SID))
                    if spec.get("orphan_witness"):
                        self.assertNotIn("a" * 64 + ".json", witnesses)
                    if spec.get("broken"):
                        self.assertNotIn("b" * 64 + ".json", names)
                    if "witness_kept" in expect:
                        kept = [index for index, nonce in enumerate(placed) if jsonio.sha256_hex(nonce) + ".json" in witnesses]
                        self.assertEqual(kept, expect["witness_kept"])
                finally:
                    fx.close()


class SweptNonceIsRefused(unittest.TestCase):
    def test_removed_record_is_not_accepted(self):
        # 上限で消した発行の記録の nonce は、probe が通さない（HOOK_NOT_CONFIRMED。送信 0）
        fx = pl.Fixture()
        try:
            code, first = fx.prepare()
            old_nonce = fx.nonce_of(first)
            for _ in range(witness.NONCE_KEEP_MAX):
                fx.time.advance(1)
                fx.prepare()
            self.assertFalse(safe_io.exists(paths.nonce_path(fx.deps, pl.SID, old_nonce)))
            fx.write_witness(old_nonce)
            fx.time.advance(1)
            code, env = fx.run(old_nonce)
            self.assertEqual((code, fx.sent(), env["stop"]["code"]), (0, 0, "HOOK_NOT_CONFIRMED"))
        finally:
            fx.close()

    def test_issue_record_shape(self):
        record = witness.new_record(pl.RUN_ID, "c" * 64, "d" * 32, pl.NOW)
        self.assertEqual(jsonio.parse_iso_utc(record["expires_at"]) - jsonio.parse_iso_utc(record["issued_at"]), timedelta(seconds=probe.NONCE_TTL_S))
        self.assertIsNone(record["consumed_at"])
        self.assertEqual(record["nonce_sha256"], jsonio.sha256_hex("d" * 32))


class HookChain(unittest.TestCase):
    """B25 の next の命令を、そのまま本物のフック（hooks/guard.py の decide_window）に通す。フックが書いた witness を B26 が
    受け入れて送ること・同じ命令の 2 回目をフックが止めること・Bash の timeout がフックから B26 まで引き継がれることを確かめる
    （impl-t201 との握手の取り決め。B25 と B26 は dispatch を通す。送信は fixture の偽の transport で、通信をしない）"""

    # fixture の診断区間の ENTRY（C:/bb-test/plugin/references/scripts/entry/bb.sh）の基点。フックの環境の CLAUDE_PLUGIN_ROOT に当たる
    PLUGIN_ROOT = "C:/bb-test/plugin"

    def setUp(self):
        self.fx = pl.Fixture()
        self.addCleanup(self.fx.close)
        self.allow = guard.load_allowlist()

    def prepare(self):
        code, env = pl.lib.call_dispatch(["probe", "prepare", "--run", pl.RUN_ID], self.fx.deps)
        self.assertEqual((code, env["data"]["prepared"]), (0, True))
        self.assertEqual(env["next"][0]["tool"], "Bash")
        return env

    def hook(self, step, timeout_ms=None):
        tool_input = {"command": step["command"], "description": "probe run", "timeout": step["timeout_ms"] if timeout_ms is None else timeout_ms}
        data = {
            "session_id": pl.SID,
            "cwd": "D:/w",
            "permission_mode": "default",
            "hook_event_name": "PreToolUse",
            "tool_name": step["tool"],
            "tool_input": tool_input,
            "tool_use_id": "toolu_chain",
        }
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        return guard.decide_window(raw, pl.SID, self.fx.deps, self.PLUGIN_ROOT, self.allow)

    def witness_doc(self, nonce):
        path = paths.witness_path(self.fx.deps, pl.SID, nonce)
        return safe_io.read_json(path) if os.path.exists(path) else None

    def test_next_command_passes_the_hook_and_is_sent(self):
        prepared = self.prepare()
        step = prepared["next"][0]
        decision = self.hook(step)
        self.assertEqual((decision.exit_code, decision.code), (0, "allow.form.B26"))
        nonce = self.fx.nonce_of(prepared)
        written = self.witness_doc(nonce)
        self.assertEqual(schema.validate(written, schema.WITNESS), [])
        self.assertEqual((written["bash_timeout_ms"], written["agent_context"], written["consumed_at"]), (step["timeout_ms"], "main", None))
        self.fx.time.advance(1)
        code, env = self.fx.run_dispatch(nonce)
        self.assertEqual((code, self.fx.sent(), env.get("stop")), (0, 2, None))
        self.assertIsNotNone(self.witness_doc(nonce)["consumed_at"])

    def test_same_command_twice_is_stopped(self):
        prepared = self.prepare()
        step = prepared["next"][0]
        nonce = self.fx.nonce_of(prepared)
        self.assertEqual(self.hook(step).exit_code, 0)
        first = self.witness_doc(nonce)
        again = self.hook(step)
        self.assertEqual((again.exit_code, again.code), (2, "deny.nonce_used"))
        self.assertEqual(self.witness_doc(nonce), first)
        self.fx.time.advance(1)
        self.assertEqual((self.fx.run_dispatch(nonce)[0], self.fx.sent()), (0, 2))
        # 使った後: フックは止め（消費済みか witness あり）、フックを経ずに同じ nonce で B26 を呼んでも送らない
        after = self.hook(step)
        self.assertEqual(after.exit_code, 2)
        self.assertIn(after.code, ("deny.nonce_unknown", "deny.nonce_used"))
        self.fx.time.advance(1)
        code, env = self.fx.run_dispatch(nonce)
        self.assertEqual((code, self.fx.sent()), (0, 2))
        self.assertIn(env["stop"]["code"], ("NOT_APPROVED", "HOOK_NOT_CONFIRMED"))

    def test_hook_timeout_reaches_b26(self):
        # フックは Bash の timeout（1〜600000）を witness に写す。B25 の next より短ければ B26 は使い方の誤りで止め、送らない
        prepared = self.prepare()
        step = prepared["next"][0]
        self.assertGreater(step["timeout_ms"], 1000)
        self.assertEqual(self.hook(step, timeout_ms=1000).exit_code, 0)
        nonce = self.fx.nonce_of(prepared)
        self.assertEqual(self.witness_doc(nonce)["bash_timeout_ms"], 1000)
        self.fx.time.advance(1)
        code, _env = self.fx.run_dispatch(nonce)
        self.assertEqual((code, self.fx.sent()), (2, 0))


if __name__ == "__main__":
    unittest.main()
