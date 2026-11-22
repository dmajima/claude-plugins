# core/window の試験（窓の印の作成・延長・期限・閉じる・掃除、pending、state.json。5.8・5.9・5.12・INV-48）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, jsonio, paths, safe_io, schema, window  # noqa: E402
from core.deps import Deps  # noqa: E402

RUN_A = "r20261123T010203Z-1a2b3c4d"
RUN_B = "r20261123T010204Z-5e6f7a8b"


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)

    def advance(self, seconds):
        self.t += seconds

    def sleep(self, seconds):
        self.t += seconds


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % self.count


class WindowBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-win-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, sleep=self.clock.sleep, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.venv = {
            "python": "C:/u/.claude/.local/plugins/bug-bounty/work/%s/.venv/Scripts/python.exe" % RUN_A,
            "pyvenv_cfg": "C:/u/.claude/.local/plugins/bug-bounty/work/%s/.venv/pyvenv.cfg" % RUN_A,
            "pyvenv_cfg_sha256": "a" * 64,
        }
        self.work = {"root": "C:/u/w", "inbox": "C:/u/w/inbox", "workspace": "C:/u/w/workspace"}
        self.capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def create(self, sid="s1", run=RUN_A, venv=None):
        return window.create_window(self.deps, sid, run, "audit", venv or self.venv, "C:/p/references/scripts/entry/bb.sh", self.work, self.capability)

    def raw(self, sid, data):
        folder = os.path.join(paths.control_dir(self.deps), sid)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "window.json"), "wb") as handle:
            handle.write(data)
        os.utime(os.path.join(folder, "window.json"), (self.clock.t, self.clock.t))


class ExpiryTable(WindowBase):
    def run_case(self, case, delta):
        if case == "missing":
            return window.read_window(self.deps, "s1")[1]
        if case == "broken_json":
            self.raw("s1", b"{")
            return window.read_window(self.deps, "s1")[1]
        if case in ("unknown_field", "session_mismatch", "bash_field_quote"):
            win = self.create()
            if case == "unknown_field":
                win["extra"] = 1
                self.raw("s1", jsonio.jsonl_line(win))
                return window.read_window(self.deps, "s1")[1]
            if case == "session_mismatch":
                self.raw("s2", jsonio.jsonl_line(win))
                return window.read_window(self.deps, "s2")[1]
            win["python"] = 'C:/a"b/python.exe'
            self.raw("s1", jsonio.jsonl_line(win))
            return window.read_window(self.deps, "s1")[1]
        start = self.clock.t
        self.create()
        if case == "idle":
            self.clock.advance(window.WINDOW_IDLE_S + delta)
        elif case == "max":
            step = window.WINDOW_IDLE_S - 600
            while self.clock.t + step <= start + window.WINDOW_MAX_S:
                self.clock.advance(step)
                self.assertIsNotNone(window.extend_window(self.deps, "s1"))
            self.clock.t = start + window.WINDOW_MAX_S + delta
        elif case == "future_mtime":
            path = paths.window_path(self.deps, "s1")
            safe_io.set_mtime(path, self.deps.now_epoch() + delta, self.roots)
        return window.read_window(self.deps, "s1")[1]

    def test_ac12_rows(self):
        table = load_table("ac12_window_marker.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                shutil.rmtree(paths.control_dir(self.deps), ignore_errors=True)
                self.clock.t = 1795400000.0
                status = self.run_case(row["input"]["case"], row["input"].get("delta", 0))
                self.assertEqual(status, row["expect"]["status"])


class Marker(WindowBase):
    def test_one_line_and_bash_fields(self):
        win = self.create()
        with open(paths.window_path(self.deps, "s1"), "rb") as handle:
            data = handle.read()
        self.assertEqual(data, jsonio.jsonl_line(win))
        self.assertEqual(data.count(b"\n"), 1)
        self.assertEqual(win["expires_epoch"], win["created_epoch"] + window.WINDOW_IDLE_S)
        self.assertEqual(schema.validate(win, schema.WINDOW), [])

    def test_unsafe_values_refused(self):
        for field, value in (("python", 'C:/a"b/python.exe'), ("python", "C:\\a\\python.exe"), ("pyvenv_cfg", "a\nb")):
            with self.subTest(field=field, value=value):
                venv = dict(self.venv)
                venv[field] = value
                with self.assertRaises(window.WindowUnsafe):
                    self.create(venv=venv)
        with self.assertRaises(window.WindowUnsafe):
            self.create(sid="..")
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))

    def test_extend_and_update(self):
        self.create()
        self.clock.advance(100)
        win = window.extend_for_run(self.deps, RUN_A)
        self.assertEqual(win["expires_epoch"], self.deps.now_epoch() + window.WINDOW_IDLE_S)
        self.assertEqual(int(safe_io.mtime_nofollow(paths.window_path(self.deps, "s1"))), self.deps.now_epoch())
        self.assertIsNone(window.extend_for_run(self.deps, RUN_B))
        win = window.update_window(self.deps, RUN_A, data_root="C:\\x\\data", attended={"value": "interactive", "reason": None})
        self.assertEqual(win["data_root"], safe_io.to_slash("C:\\x\\data"))
        self.assertEqual(win["attended"]["value"], "interactive")
        with self.assertRaises(ValueError):
            window.update_window(self.deps, RUN_A, python="x")

    def test_close_for_run_keeps_others(self):
        self.create("s1", RUN_A)
        self.create("s2", RUN_B)
        session = paths.session_dir(self.deps, "s1")
        for sub in ("nonce", "witness"):
            os.makedirs(os.path.join(session, sub))
            with open(os.path.join(session, sub, "x.json"), "wb") as handle:
                handle.write(b"{}")
        for name in ("canary.json", "hook.jsonl"):
            with open(os.path.join(session, name), "wb") as handle:
                handle.write(b"{}\n")
        nonce_a = window.issue_pending(self.deps, RUN_A, "C:/p/entry/bb.sh")
        nonce_b = window.issue_pending(self.deps, RUN_B, "C:/p/entry/bb.sh")
        self.assertEqual(window.close_for_run(self.deps, RUN_A), 1)
        self.assertEqual(sorted(os.listdir(session)), ["hook.jsonl"])
        self.assertTrue(os.path.exists(paths.window_path(self.deps, "s2")))
        self.assertEqual(window.read_pending(self.deps, nonce_a)[1], window.STATUS_MISSING)
        self.assertEqual(window.read_pending(self.deps, nonce_b)[1], window.STATUS_OK)

    def test_sweep_only_invalid(self):
        self.create("s1", RUN_A)
        self.create("s2", RUN_B)
        self.raw("s3", b"not json")
        stale = window.issue_pending(self.deps, RUN_A, "C:/p/entry/bb.sh")
        self.clock.advance(window.WINDOW_IDLE_S - 10)
        window.extend_window(self.deps, "s2")
        fresh = window.issue_pending(self.deps, RUN_B, "C:/p/entry/bb.sh")
        with open(os.path.join(paths.pending_dir(self.deps), "f" * 64 + ".json"), "wb") as handle:
            handle.write(b"{")
        self.clock.advance(20)
        self.assertEqual(window.sweep(self.deps), {"windows": 2, "pendings": 2})
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s3")))
        self.assertTrue(os.path.exists(paths.window_path(self.deps, "s2")))
        self.assertEqual(window.read_pending(self.deps, stale)[1], window.STATUS_MISSING)
        self.assertEqual(window.read_pending(self.deps, fresh)[1], window.STATUS_OK)

    def test_leftover_work(self):
        for run in (RUN_A, RUN_B):
            os.makedirs(paths.work_dir(self.deps, run))
        os.makedirs(os.path.join(paths.work_root(self.deps), "not-a-run"))
        self.assertEqual(window.leftover_work(self.deps, RUN_A), 1)
        self.assertEqual(window.leftover_work(self.deps), 2)


class Pending(WindowBase):
    def test_issue_and_expiry(self):
        nonce = window.issue_pending(self.deps, RUN_A, "C:/p/entry/bb.sh")
        self.assertTrue(schema.is_nonce(nonce))
        self.assertTrue(os.path.exists(os.path.join(paths.pending_dir(self.deps), jsonio.sha256_hex(nonce) + ".json")))
        record, status = window.read_pending(self.deps, nonce)
        self.assertEqual((record["run_id"], status), (RUN_A, window.STATUS_OK))
        self.clock.advance(window.PENDING_TTL_S)
        self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_OK)
        self.clock.advance(1)
        self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_EXPIRED)
        self.assertEqual(window.read_pending(self.deps, "e" * 32)[1], window.STATUS_MISSING)

    def test_bad_token_refused(self):
        deps = self.deps.replace(token_hex=lambda nbytes: "xyz")
        with self.assertRaises(BBError):
            window.issue_pending(deps, RUN_A, "C:/p/entry/bb.sh")


class State(WindowBase):
    def setUp(self):
        WindowBase.setUp(self)
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN_A), self.roots)

    def test_round_trip_and_update(self):
        state = window.new_state(RUN_A, "audit")
        self.assertEqual(schema.validate(state, schema.STATE), [])
        window.save_state(self.deps, RUN_A, state)
        self.assertEqual(window.load_state(self.deps, RUN_A), state)
        window.update_state(self.deps, RUN_A, data_root="C:/d", data_root_kind="home")
        window.record_step(self.deps, RUN_A, "preflight run")
        loaded = window.load_state(self.deps, RUN_A)
        self.assertEqual(loaded["data_root_kind"], "home")
        self.assertEqual(loaded["steps"][-1]["cmd"], "preflight run")
        for name in ("schema", "unknown"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    window.update_state(self.deps, RUN_A, **{name: "x"})
        with self.assertRaises(BBError):
            window.update_state(self.deps, RUN_A, data_root_kind="cwd")

    def test_missing_and_broken(self):
        with self.assertRaises(BBError) as caught:
            window.load_state(self.deps, RUN_A)
        self.assertEqual(caught.exception.exit_code, 13)
        with open(paths.state_json_path(self.deps, RUN_A), "wb") as handle:
            handle.write(b'{"schema":"bb.state/1"}')
        with self.assertRaises(BBError) as caught:
            window.load_state(self.deps, RUN_A)
        self.assertEqual(caught.exception.exit_code, 12)


if __name__ == "__main__":
    unittest.main()
