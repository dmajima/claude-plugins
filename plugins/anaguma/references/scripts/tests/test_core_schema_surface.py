# 面の判定の記録の形と部品の試験（13-desktop-contracts の 4 章。core/schema.py・core/window.py）
# - 書き手の記録（pending・canary.json・診断区間の印・state.json・hook.jsonl の行・canary-seen）の形
# - LD-133（U20）: Cowork の分かれた形の欄と記録（pending の base_kind など・canary.json の hook_os・topology・anchor など・診断区間の印の
#   topology と views・state の hook.mark と hook_lines_used・錨・端末の診断区間の写し・canary.fail）は形に無い（受け付けない）
# - canary-seen の数え（その実行の run_id だけ）と、診断区間の印の surface の欄
# - guard.py が書く判定の記録の行が、この形に合うこと
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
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
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import surface_support as ss  # noqa: E402
from core import paths, safe_io, schema, surface, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261129T000000Z-1a2b3c4d"
OTHER_RUN = "r20261129T010203Z-99999999"
SID = "sess-surface-test-01"
T0 = "2026-11-29T00:00:00.000Z"
T1 = "2026-11-29T00:10:00.000Z"
SHA = "ab" * 32
ROOT_A = "a" * 64
ROOT_B = "b" * 64
ENTRY = "/home/u/.claude/plugins/anaguma/references/scripts/entry/bb.sh"
NOW = datetime(2026, 11, 29, 0, 0, 0, tzinfo=timezone.utc)


def pending(**extra):
    record = {"schema": "bb.pending/1", "run_id": RUN, "nonce_sha256": SHA, "entry": ENTRY, "issued_at": T0, "expires_at": T1}
    record.update(extra)
    return record


def canary(**extra):
    record = {"schema": "bb.canary/1", "run_id": RUN, "nonce_sha256": SHA, "session_id": SID, "permission_mode": "default",
              "agent_context": "main", "agent_id": None, "env_flags": "", "tool_use_id": "toolu_x", "observed_at": T0, "decision": "deny"}
    record.update(extra)
    return record


class Records(unittest.TestCase):
    def test_pending(self):
        self.assertEqual(schema.validate(pending(), schema.PENDING), [])
        self.assertEqual(schema.validate_named(pending()), [])
        # LD-133: 分かれた形の B01 の欄（base_kind・base_vm・uname・plugin_digest）は形に無い
        for change in ({"base_kind": "home"}, {"base_kind": "work"}, {"base_vm": "/x"}, {"uname": "Linux"}, {"plugin_digest": SHA},
                       {"extra": 1}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(pending(**change), schema.PENDING))

    def test_canary(self):
        self.assertEqual(schema.validate(canary(), schema.CANARY), [])
        self.assertEqual(schema.validate(canary(tool_name="Bash", hook_entrypoint="cli", hook_attended="1"), schema.CANARY), [])
        self.assertEqual(schema.validate(canary(tool_name="PowerShell", hook_entrypoint=None, hook_attended=None), schema.CANARY), [])
        for change in ({"tool_name": "a b"}, {"hook_entrypoint": "a b"}, {"hook_attended": "yes-please"},
                       # LD-133: 分かれた形の欄は形に無い
                       {"hook_os": "windows"}, {"topology": "same"}, {"anchor": {}}, {"base_host": "x"}, {"plugin_digest": SHA},
                       {"client_version": "2.1.330"}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(canary(**change), schema.CANARY))

    def test_window_marker(self):
        win = {"schema": "bb.window/1", "session_id": SID, "run_id": RUN, "mode": "audit", "python": "p", "pyvenv_cfg": "c",
               "pyvenv_cfg_sha256": SHA, "created_epoch": 1, "expires_epoch": 2, "entry": ENTRY,
               "work": {"root": "r", "inbox": "i", "workspace": "w"}, "data_root": None, "target_realpath": None,
               "capability": {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": T0},
               "attended": {"value": "undetermined", "reason": None}, "plugin_version": "0.1.0"}
        self.assertEqual(schema.validate(win, schema.WINDOW), [])
        for name in ("cli", "desktop-code"):
            with self.subTest(surface=name):
                self.assertEqual(schema.validate(dict(win, surface=name), schema.WINDOW), [])
        for change in ({"surface": "unknown"}, {"surface": "cowork"}, {"topology": "same"}, {"views": {"vm": "/x", "host": None}}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(dict(win, **change), schema.WINDOW))

    def test_state(self):
        state = window.new_state(RUN, "audit")
        self.assertEqual(schema.validate(state, schema.STATE), [])
        profiles = surface.load_profiles()
        table = surface.AllowTable(ss.allowlist_data())
        record = surface.decide(profiles, table, True, "Bash", "cli")
        self.assertEqual(record, {"name": "cli", "provisional": False, "entrypoint": "cli", "reason": "host_cli"})
        extended = dict(state, surface=dict(record), provisional_issued={"question_sha256": SHA, "issued_at": T0})
        extended["hook"] = {"status": "not_confirmed", "detail": "copies", "at": T0}
        self.assertEqual(schema.validate(extended, schema.STATE), [])
        self.assertEqual(schema.validate(dict(extended, surface=None, provisional_issued=None), schema.STATE), [])
        self.assertEqual(set(schema.HOOK_DETAILS) & {"copies", "tool_unknown", "surface_table", "surface_unsupported"},
                         {"copies", "tool_unknown", "surface_table", "surface_unsupported"})
        # LD-133: 分かれた形の照合の細目は無い
        for detail in ("side_base", "anchor_mismatch", "clock_skew", "digest_mismatch", "shape_mismatch", "open_line", "hook_line"):
            with self.subTest(detail=detail):
                self.assertNotIn(detail, schema.HOOK_DETAILS)
        bad_rows = (
            ("surface_name", dict(extended, surface=dict(record, name="cowork"))),
            ("surface_reason", dict(extended, surface=dict(record, reason="vm_cowork"))),
            ("surface_extra", dict(extended, surface=dict(record, topology="same"))),
            ("surface_client_version", dict(extended, surface=dict(record, client_version=None))),
            ("issued_shape", dict(extended, provisional_issued={"question_sha256": "x", "issued_at": T0})),
            ("hook_lines_used", dict(extended, hook_lines_used=[])),
            ("mark", dict(extended, hook={"status": "not_confirmed", "detail": None, "at": T0, "mark": "digest"})),
        )
        for row_id, value in bad_rows:
            with self.subTest(row=row_id):
                self.assertTrue(schema.validate(value, schema.STATE))

    def test_canary_seen(self):
        seen = {"schema": "bb.canary-seen/1", "run_id": RUN, "plugin_root_sha256": SHA, "observed_at": T0}
        self.assertEqual(schema.validate(seen, schema.CANARY_SEEN), [])
        self.assertEqual(schema.validate_named(seen), [])
        self.assertTrue(schema.validate(dict(seen, extra=1), schema.CANARY_SEEN))

    def test_hook_line(self):
        line = {"schema": "bb.hook/1", "at": T0, "tool": "Bash", "decision": "allow", "code": "allow.form.B04",
                "command_sha256": SHA, "tool_use_id": "toolu_x"}
        self.assertEqual(schema.validate(line, schema.HOOK_LINE), [])
        self.assertEqual(schema.validate(dict(line, elapsed_ms=12), schema.HOOK_LINE), [])
        for code in ("deny.ask_fields", "pass.no_window", "post.recorded", "allow.sealed_end"):
            with self.subTest(code=code):
                self.assertEqual(schema.validate(dict(line, code=code, decision=code.split(".")[0]), schema.HOOK_LINE), [])
        for change in ({"code": "allow"}, {"code": "ok.x"}, {"decision": "ok"}, {"elapsed_ms": -1}, {"command_sha256": "x"}, {"tool": ""}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(dict(line, **change), schema.HOOK_LINE))

    def test_split_records_are_gone(self):
        # LD-133（U20）: 錨・端末の診断区間の写し・canary.fail の形は無い（validate_named は未知の schema として断る）
        for name in ("bb.split/1", "bb.split-window/1", "bb.canary-fail/1"):
            with self.subTest(schema=name):
                self.assertNotIn(name, schema.SPECS)
                self.assertTrue(schema.validate_named({"schema": name}))
        self.assertEqual(schema.SURFACE_NAMES, ("cli", "desktop-code", "unknown"))
        self.assertEqual(schema.WINDOW_SURFACES, ("cli", "desktop-code"))


class WindowParts(unittest.TestCase):
    VENV = {"python": "/v/bin/python", "pyvenv_cfg": "/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
    WORK = {"root": "/w", "inbox": "/w/inbox", "workspace": "/w/workspace"}
    CAP = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-wsurface-"))
        self.base = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.deps = Deps(now=lambda: NOW, token_hex=lambda nbytes: "0123456789abcdef" * 2, local_tz=timezone.utc, home_base=self.base, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_json(self, path, record):
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        safe_io.write_json(path, record, self.roots)

    def seen(self, root, run=RUN, name=None, sid=SID):
        path = os.path.join(paths.canary_seen_dir(self.deps, sid), (name or root) + ".json")
        self.write_json(path, {"schema": "bb.canary-seen/1", "run_id": run, "plugin_root_sha256": root, "observed_at": T0})

    def test_seen_counts_only_this_run(self):
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), set())
        self.seen(ROOT_A)
        self.seen(ROOT_B, run=OTHER_RUN)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), {ROOT_A})
        self.seen(ROOT_B)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), {ROOT_A, ROOT_B})

    def test_seen_ignores_bad_records(self):
        self.seen(ROOT_A, name=ROOT_B)
        folder = paths.canary_seen_dir(self.deps, SID)
        safe_io.write_bytes(os.path.join(folder, "c" * 64 + ".json"), b"{not json", self.roots)
        self.write_json(os.path.join(folder, "d" * 64 + ".json"), {"schema": "bb.canary-seen/1", "run_id": RUN})
        safe_io.write_bytes(os.path.join(folder, "e" * 64 + ".txt"), b"{}", self.roots)
        self.assertEqual(window.canary_seen_roots(self.deps, SID, RUN), set())
        self.assertEqual(window.canary_seen_roots(self.deps, "a/b", RUN), set())

    def test_surface_field_is_kept(self):
        win = window.create_window(self.deps, SID, RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP, surface="desktop-code")
        self.assertEqual(win["surface"], "desktop-code")
        window.extend_window(self.deps, SID)
        window.update_window(self.deps, RUN, data_root="/w/data")
        stored, status = window.read_window(self.deps, SID)
        self.assertEqual((status, stored["surface"]), (window.STATUS_OK, "desktop-code"))
        self.assertFalse({"topology", "views"} & set(stored))
        win = window.create_window(self.deps, "s2", RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP)
        self.assertNotIn("surface", win)
        for name in ("unknown", "cowork"):
            with self.subTest(surface=name):
                with self.assertRaises(window.WindowUnsafe):
                    window.create_window(self.deps, "s3", RUN, "audit", self.VENV, "/e/bb.sh", self.WORK, self.CAP, surface=name)

    def test_pending_has_no_base_fields(self):
        nonce = window.issue_pending(self.deps, RUN, ENTRY)
        record, status = window.read_pending(self.deps, nonce)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual(sorted(record), sorted(pending()))


class GuardRecordsMatch(unittest.TestCase):
    """guard.py が書く判定の記録の行が HOOK_LINE に合う"""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="bb-schema-surface-")
        self.deps = Deps(now=lambda: NOW, local_tz=timezone.utc, home_base=self.home, env={})
        os.makedirs(paths.session_dir(self.deps, SID))

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_logged_lines(self):
        for code, command in (("allow.form.B05", 'bash "/x/bb.sh" preflight run --run ' + RUN), ("deny.not_allowed", None),
                              ("pass.no_window", None)):
            guard.log_decision(self.deps, SID, "Bash", guard.Decision(0 if not code.startswith("deny") else 2, code), command, "toolu_x")
        with open(paths.hook_log_path(self.deps, SID), "r", encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
        self.assertEqual(len(lines), 3)
        for line in lines:
            with self.subTest(code=line["code"]):
                self.assertEqual(schema.validate(line, schema.HOOK_LINE), [])
                self.assertEqual(schema.validate_named(copy.deepcopy(line)), [])


if __name__ == "__main__":
    unittest.main()
