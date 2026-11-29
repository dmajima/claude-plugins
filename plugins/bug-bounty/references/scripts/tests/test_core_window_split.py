# core/window の分かれた形（Cowork）の部品の試験（12-desktop-cowork-design の 3.1.5・3.4.4 の 7・3.5・13-desktop-contracts の 4 章）
# - pending の作業フォルダの基点の欄・canary の記録の読み直しと時計の幅・canary-seen の数え（その実行の run_id だけ）・canary.fail の印
# - 判定の記録の写しの読み取り（書きかけの行・形の違う行・上限）・行の照らし（時刻の境・使用済み）・空にすること
# - 窓の印の surface・topology・views と、錨のあるセッションに触れない sweep
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile
import unittest
from datetime import timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, jsonio, paths, safe_io, schema, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from split_support import FakeClock  # noqa: E402

RUN = "r20261129T010203Z-1a2b3c4d"
OTHER_RUN = "r20261129T010203Z-99999999"
SID = "sess-1"
NONCE = "0123456789abcdef0123456789abcdef"
ROOT_A = "a" * 64
ROOT_B = "b" * 64
SPLIT = {"skew_s": 5, "retry_ms": 2000, "interval_ms": 200}


class Tokens(object):
    def __call__(self, nbytes):
        return NONCE


class SplitBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-wsplit-"))
        self.base = os.path.join(self.tmp, "W", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = FakeClock()
        self.sleeps = []
        self.deps = Deps(now=self.clock.now, monotonic=self.clock.monotonic, sleep=self.sleep, token_hex=Tokens(), local_tz=timezone.utc,
                         home_base=self.base, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
        self.on_sleep = None

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock.advance(seconds)
        if self.on_sleep is not None:
            self.on_sleep(len(self.sleeps))

    def iso(self, delta=0.0):
        return jsonio.iso_utc(self.clock.now() + timedelta(seconds=delta))

    def write_json(self, path, record):
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        safe_io.write_json(path, record, self.roots)

    def canary(self, sid=SID, **overrides):
        record = {
            "schema": "bb.canary/1",
            "run_id": RUN,
            "nonce_sha256": jsonio.sha256_hex(NONCE),
            "session_id": sid,
            "permission_mode": "default",
            "agent_context": "main",
            "agent_id": None,
            "env_flags": "",
            "tool_use_id": "toolu_1",
            "observed_at": self.iso(),
            "decision": "deny",
        }
        record.update(overrides)
        self.write_json(paths.canary_path(self.deps, sid), record)
        return record

    def line(self, code="allow.form.B05", sha="c" * 64, delta=0.0, decision="allow", tool_use_id="toolu_2"):
        return {"schema": "bb.hook/1", "at": self.iso(delta), "tool": "mcp__workspace__bash", "decision": decision, "code": code,
                "command_sha256": sha, "tool_use_id": tool_use_id}

    def write_copy(self, data):
        path = paths.hook_log_path(self.deps, SID)
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        safe_io.write_bytes(path, data, self.roots)


class PendingWork(SplitBase):
    def test_work_fields(self):
        fields = {"base_vm": "/sessions/s/mnt/W/.claude/.local/plugins/bug-bounty", "uname": "Linux", "plugin_digest": "d" * 64}
        nonce = window.issue_pending(self.deps, RUN, "/sessions/s/mnt/p/references/scripts/entry/bb.sh", work=fields)
        record, status = window.read_pending(self.deps, nonce)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual(schema.validate(record, schema.PENDING_WORK), [])
        self.assertEqual((record["base_kind"], record["base_vm"], record["uname"], record["plugin_digest"]), ("work", fields["base_vm"], "Linux", "d" * 64))
        self.assertEqual(window.pending_base_kind(record), "work")
        for other in (None, {}, {"base_kind": "home"}, {"run_id": RUN}):
            with self.subTest(pending=other):
                self.assertEqual(window.pending_base_kind(other), "home")

    def test_cli_pending_is_unchanged(self):
        nonce = window.issue_pending(self.deps, RUN, "/p/references/scripts/entry/bb.sh")
        record, _status = window.read_pending(self.deps, nonce)
        self.assertEqual(sorted(record), ["entry", "expires_at", "issued_at", "nonce_sha256", "run_id", "schema"])

    def test_bad_work_fields_are_13(self):
        for fields in ({"base_vm": 'a"b', "uname": "Linux", "plugin_digest": "d" * 64}, {"base_vm": "/w", "uname": "Linux OS", "plugin_digest": "d" * 64},
                       {"base_vm": "/w", "uname": "Linux", "plugin_digest": "x"}, {"base_vm": "/w\\x", "uname": "Linux", "plugin_digest": "d" * 64}):
            with self.subTest(fields=fields):
                with self.assertRaises(BBError) as caught:
                    window.issue_pending(self.deps, RUN, "/e/references/scripts/entry/bb.sh", work=fields)
                self.assertEqual(caught.exception.exit_code, 13)
        self.assertEqual(safe_io.listdir(paths.pending_dir(self.deps)), [])


class CanarySplit(SplitBase):
    def setUp(self):
        SplitBase.setUp(self)
        window.issue_pending(self.deps, RUN, "/e/references/scripts/entry/bb.sh")
        self.issued = self.clock.now()

    def test_reads_again_until_the_record_appears(self):
        self.clock.advance(1)
        self.on_sleep = lambda count: self.canary() if count == 3 else None
        result = window.check_canary(self.deps, RUN, NONCE, entry_flags="", split=SPLIT)
        self.assertTrue(result["confirmed"], result)
        self.assertEqual(self.sleeps, [0.2, 0.2, 0.2])

    def test_gives_up_after_the_retry_time(self):
        result = window.check_canary(self.deps, RUN, NONCE, entry_flags="", split=SPLIT)
        self.assertEqual((result["confirmed"], result["detail"]), (False, "no_record"))
        self.assertEqual(len(self.sleeps), 10)
        self.assertAlmostEqual(sum(self.sleeps), 2.0)

    def test_cli_does_not_wait(self):
        result = window.check_canary(self.deps, RUN, NONCE, entry_flags="")
        self.assertEqual((result["confirmed"], self.sleeps), (False, []))

    def test_clock_tolerance(self):
        issued = self.issued
        self.clock.advance(1)
        now = self.clock.now()
        rows = [
            (issued - timedelta(seconds=5), True),
            (issued - timedelta(seconds=5, milliseconds=1), False),
            (now + timedelta(seconds=5), True),
            (now + timedelta(seconds=5, milliseconds=1), False),
        ]
        for observed, ok in rows:
            with self.subTest(observed=observed):
                self.canary(observed_at=jsonio.iso_utc(observed))
                result = window.check_canary(self.deps, RUN, NONCE, entry_flags="", split=SPLIT)
                self.assertEqual(result["confirmed"], ok, result)
                if not ok:
                    self.assertEqual(result["detail"], "clock_skew")
                # CLI（幅なし）は今の規則（issued_at より前・今より後は no_record）
                cli = window.check_canary(self.deps, RUN, NONCE, entry_flags="")
                self.assertEqual(cli["confirmed"], issued <= observed <= now)


class SeenAndFail(SplitBase):
    def seen(self, root, run=RUN, name=None, sid=SID):
        path = os.path.join(paths.canary_seen_dir(self.deps, sid), (name or root) + ".json")
        self.write_json(path, {"schema": "bb.canary-seen/1", "run_id": run, "plugin_root_sha256": root, "observed_at": self.iso()})

    def test_counts_only_this_run(self):
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), set())
        self.seen(ROOT_A)
        self.seen(ROOT_B, run=OTHER_RUN)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), {ROOT_A})
        self.seen(ROOT_B)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), {ROOT_A, ROOT_B})

    def test_ignores_bad_records(self):
        self.seen(ROOT_A, name=ROOT_B)
        folder = paths.canary_seen_dir(self.deps, SID)
        safe_io.write_bytes(os.path.join(folder, "c" * 64 + ".json"), b"{not json", self.roots)
        self.write_json(os.path.join(folder, "d" * 64 + ".json"), {"schema": "bb.canary-seen/1", "run_id": RUN})
        safe_io.write_bytes(os.path.join(folder, "e" * 64 + ".txt"), b"{}", self.roots)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), set())
        self.assertEqual(window.canary_seen_roots(self.deps, "a/b", RUN), set())

    def test_fail_marks(self):
        self.assertEqual(window.canary_fail_marks(self.deps, RUN), [])
        for sid, mark, run in (("s1", "os_shape", RUN), ("s2", "entry_shape", RUN), ("s3", "digest", OTHER_RUN)):
            self.write_json(paths.canary_fail_path(self.deps, sid), {"schema": "bb.canary-fail/1", "run_id": run, "mark": mark, "at": self.iso()})
        self.write_json(paths.canary_fail_path(self.deps, "s4"), {"schema": "bb.canary-fail/1", "run_id": RUN, "mark": "free text", "at": self.iso()})
        self.write_json(paths.canary_fail_path(self.deps, "s5"), {"schema": "bb.canary-fail/1", "run_id": RUN, "mark": "w_location", "at": self.iso(), "x": 1})
        # 決まった順（schema.CANARY_FAIL_MARKS）で、形どおりのその実行の印だけ
        self.assertEqual(window.canary_fail_marks(self.deps, RUN), ["entry_shape", "os_shape"])


class HookCopy(SplitBase):
    def test_reads_complete_lines_only(self):
        good = self.line()
        lines = [jsonio.jsonl_line(good), b"not json\n", jsonio.jsonl_line({"schema": "bb.hook/1"}), b"\n", jsonio.jsonl_line(self.line(sha="e" * 64))]
        partial = jsonio.canonical_bytes(self.line(sha="f" * 64))
        self.write_copy(b"".join(lines) + partial)
        found = window.read_hook_copy(self.deps, SID, 1024 * 1024)
        self.assertEqual([item["command_sha256"] for item in found], ["c" * 64, "e" * 64])
        self.assertEqual(window.read_hook_copy(self.deps, "other", 1024 * 1024), [])
        self.assertEqual(window.read_hook_copy(self.deps, "../x", 1024 * 1024), [])

    def test_size_limit(self):
        data = jsonio.jsonl_line(self.line())
        self.write_copy(data)
        self.assertEqual(len(window.read_hook_copy(self.deps, SID, len(data))), 1)
        with self.assertRaises(window.HookCopyTooLarge):
            window.read_hook_copy(self.deps, SID, len(data) - 1)

    def test_find_line_bounds_and_use(self):
        now = self.clock.now()
        lines = [self.line(delta=-10), self.line(code="allow.form.B06", delta=-1), self.line(decision="deny", delta=-1), self.line(delta=-1, tool_use_id="t9")]
        after = now - timedelta(seconds=10)
        before = now + timedelta(seconds=5)
        # 境は含まない（より後・より前）
        found = window.find_hook_line(lines, "allow.form.B05", "c" * 64, after, before)
        self.assertEqual(found["tool_use_id"], "t9")
        used = [window.hook_line_key(found)]
        self.assertIsNone(window.find_hook_line(lines, "allow.form.B05", "c" * 64, after, before, used))
        self.assertEqual(window.find_hook_line(lines, "allow.form.B05", "c" * 64, after - timedelta(milliseconds=1), before)["tool_use_id"], "toolu_2")
        self.assertIsNone(window.find_hook_line(lines, "allow.form.B05", "d" * 64, after, before))
        self.assertIsNone(window.find_hook_line(lines, "allow.form.B05", "c" * 64, now - timedelta(seconds=1), before))
        self.assertIsNone(window.find_hook_line([self.line(delta=5)], "allow.form.B05", "c" * 64, after, before))

    def test_clear(self):
        self.write_copy(jsonio.jsonl_line(self.line()))
        window.clear_hook_copy(self.deps, SID)
        self.assertFalse(os.path.exists(paths.hook_log_path(self.deps, SID)))
        window.clear_hook_copy(self.deps, SID)


class MarkerFields(SplitBase):
    VENV = {"python": "/v/bin/python", "pyvenv_cfg": "/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
    WORK = {"root": "/w", "inbox": "/w/inbox", "workspace": "/w/workspace"}
    CAP = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}

    def test_surface_fields_are_kept(self):
        views = {"vm": "/sessions/s/mnt/W/.claude/.local/plugins/bug-bounty", "host": None}
        win = window.create_window(self.deps, SID, RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP, surface="cowork", topology="split", views=views)
        self.assertEqual((win["surface"], win["topology"], win["views"]), ("cowork", "split", views))
        self.clock.advance(10)
        window.extend_window(self.deps, SID)
        window.update_window(self.deps, RUN, data_root="/w/data")
        stored, status = window.read_window(self.deps, SID)
        self.assertEqual((status, stored["surface"], stored["topology"], stored["views"]), (window.STATUS_OK, "cowork", "split", views))

    def test_cli_marker_has_no_views(self):
        win = window.create_window(self.deps, SID, RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP, surface="cli", topology="same")
        self.assertNotIn("views", win)
        win = window.create_window(self.deps, "s2", RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP)
        self.assertFalse(set(("surface", "topology", "views")) & set(win))
        with self.assertRaises(window.WindowUnsafe):
            window.create_window(self.deps, "s3", RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP, surface="unknown")

    def test_sweep_keeps_anchored_sessions(self):
        for sid in ("anchored", "plain"):
            safe_io.ensure_dir(paths.session_dir(self.deps, sid), self.roots)
            safe_io.write_bytes(paths.window_path(self.deps, sid), b"{broken", self.roots)
        safe_io.write_bytes(paths.anchor_path(self.deps, "anchored"), b"{}", self.roots)
        swept = window.sweep(self.deps)
        self.assertEqual(swept["windows"], 1)
        self.assertTrue(os.path.exists(paths.window_path(self.deps, "anchored")))
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "plain")))


class ReadRetry(SplitBase):
    def test_counts(self):
        calls = []

        def attempt():
            calls.append(1)
            return None

        self.assertIsNone(window.read_retry(self.deps, attempt, 2000, 200))
        self.assertEqual((len(calls), len(self.sleeps)), (11, 10))
        calls[:] = []
        self.sleeps[:] = []
        self.assertEqual(window.read_retry(self.deps, lambda: calls.append(1) or "x", 2000, 200), "x")
        self.assertEqual((len(calls), self.sleeps), (1, []))
        self.assertIsNone(window.read_retry(self.deps, lambda: None, 0, 200))
        self.assertIsNone(window.read_retry(self.deps, lambda: None, 2000, 0))


if __name__ == "__main__":
    unittest.main()
