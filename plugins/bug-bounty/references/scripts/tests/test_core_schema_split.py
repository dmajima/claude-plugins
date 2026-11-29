# 面と分かれた形の記録の形の試験（13-desktop-contracts の 4 章。core/schema.py）
# - 今の書き手の記録（pending・canary.json・窓の印・state.json・hook.jsonl の行）は、足した任意の欄が無くても今のまま通る
# - 足した欄の形（pending の 4 つ・canary.json の面の材料と分かれた形の欄・窓の印の surface と views・state の surface ほか）
# - 新しい記録（錨・端末の窓の写し・canary-seen・canary.fail）と分かれた形の厳しい形（PENDING_WORK・CANARY_SPLIT）
# - bash の段が読む欄（錨の python・entry など）はエスケープの要らない値だけ
# - guard.py が書く判定の記録の行と canary.json が、この形に合うこと
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import shutil
import tempfile
import unittest
from datetime import timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import split_support as ss  # noqa: E402
from core import jsonio, paths, schema, surface, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261129T000000Z-1a2b3c4d"
SID = "sess-split-test-01"
T0 = "2026-11-29T00:00:00.000Z"
T1 = "2026-11-29T00:10:00.000Z"
SHA = "ab" * 32
BACKSLASH = chr(92)
VM_BASE = "/sessions/s/mnt/W/.claude/.local/plugins/bug-bounty"
VM_ENTRY = "/sessions/s/mnt/.remote-plugins/p/bug-bounty/0.1.0/references/scripts/entry/bb.sh"
SUMMARY = {"created_at": T0, "base_vm": VM_BASE, "plugin_root_sha256": SHA}


def pending(**extra):
    record = {"schema": "bb.pending/1", "run_id": RUN, "nonce_sha256": SHA, "entry": VM_ENTRY, "issued_at": T0, "expires_at": T1}
    record.update(extra)
    return record


WORK_FIELDS = {"base_kind": "work", "base_vm": VM_BASE, "uname": "Linux", "plugin_digest": SHA}


def canary(**extra):
    record = {"schema": "bb.canary/1", "run_id": RUN, "nonce_sha256": SHA, "session_id": SID, "permission_mode": "default",
              "agent_context": "main", "agent_id": None, "env_flags": "", "tool_use_id": "toolu_x", "observed_at": T0, "decision": "deny"}
    record.update(extra)
    return record


SPLIT_FIELDS = {"tool_name": "mcp__workspace__bash", "hook_entrypoint": None, "hook_os": "windows", "topology": "split", "anchor": dict(SUMMARY),
                "base_host": "W-host-spelling", "plugin_digest": SHA}


# canary の段でフックが見た綴り（W と候補。MSYS・Cygwin では cd した後の PWD も）の偽物
SKIP_PATHS = ["W-host-spelling", "W-host-spelling/sub", "/w/host-spelling"]


def anchor(**extra):
    record = {"schema": "bb.split/1", "session_id": SID, "run_id": RUN, "nonce_sha256": SHA, "base": "W-host-spelling",
              "base_real": "W-host-spelling", "base_vm": VM_BASE, "file_view": "vm", "entry": VM_ENTRY, "python": "hookrun/python",
              "pyvenv_cfg": "hookrun/pyvenv.cfg", "pyvenv_cfg_sha256": SHA, "plugin_root_sha256": SHA, "plugin_digest": SHA,
              "client_version": "2.1.330", "skip_paths": list(SKIP_PATHS), "created_at": T0}
    record.update(extra)
    return record


def split_window(**extra):
    record = {"schema": "bb.split-window/1", "session_id": SID, "run_id": RUN, "created_epoch": 100, "updated_epoch": 100,
              "expires_epoch": 3700, "anchor": dict(SUMMARY)}
    record.update(extra)
    return record


class OptionalFieldsKeepOldRecords(unittest.TestCase):
    def test_pending(self):
        self.assertEqual(schema.validate(pending(), schema.PENDING), [])
        self.assertEqual(schema.validate(pending(**WORK_FIELDS), schema.PENDING), [])
        self.assertEqual(schema.validate(pending(base_kind="home"), schema.PENDING), [])
        self.assertEqual(schema.validate_named(pending(**WORK_FIELDS)), [])
        for change in ({"uname": "Linux 6.1"}, {"base_vm": VM_BASE + '"'}, {"base_vm": VM_BASE.replace("/", BACKSLASH)},
                       {"plugin_digest": "x"}, {"base_kind": "cloud"}, {"extra": 1}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(pending(**change), schema.PENDING))

    def test_pending_work(self):
        self.assertEqual(schema.validate(pending(**WORK_FIELDS), schema.PENDING_WORK), [])
        self.assertTrue(schema.validate(pending(), schema.PENDING_WORK))
        self.assertTrue(schema.validate(pending(**dict(WORK_FIELDS, base_kind="home")), schema.PENDING_WORK))
        for name in WORK_FIELDS:
            with self.subTest(missing=name):
                fields = dict(WORK_FIELDS)
                fields.pop(name)
                self.assertTrue(schema.validate(pending(**fields), schema.PENDING_WORK))

    def test_canary(self):
        self.assertEqual(schema.validate(canary(), schema.CANARY), [])
        self.assertEqual(schema.validate(canary(tool_name="Bash", hook_entrypoint="cli", hook_attended="1", hook_os="windows", topology="same",
                                                client_version="2.1.330"), schema.CANARY), [])
        self.assertEqual(schema.validate(canary(**SPLIT_FIELDS), schema.CANARY), [])
        for change in ({"tool_name": "a b"}, {"hook_entrypoint": "a b"}, {"hook_attended": "yes-please"}, {"hook_os": "win32"},
                       {"topology": "home"}, {"client_version": "2.1.330 (Claude Code)"}, {"anchor": dict(SUMMARY, run_id=RUN)}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(canary(**change), schema.CANARY))

    def test_canary_split(self):
        self.assertEqual(schema.validate(canary(**SPLIT_FIELDS), schema.CANARY_SPLIT), [])
        self.assertEqual(schema.validate(canary(**dict(SPLIT_FIELDS, hook_attended=None, client_version=None)), schema.CANARY_SPLIT), [])
        self.assertTrue(schema.validate(canary(**dict(SPLIT_FIELDS, topology="same")), schema.CANARY_SPLIT))
        for name in SPLIT_FIELDS:
            with self.subTest(missing=name):
                fields = dict(SPLIT_FIELDS)
                fields.pop(name)
                self.assertTrue(schema.validate(canary(**fields), schema.CANARY_SPLIT))

    def test_window_marker(self):
        win = {"schema": "bb.window/1", "session_id": SID, "run_id": RUN, "mode": "audit", "python": "p", "pyvenv_cfg": "c",
               "pyvenv_cfg_sha256": SHA, "created_epoch": 1, "expires_epoch": 2, "entry": VM_ENTRY,
               "work": {"root": "r", "inbox": "i", "workspace": "w"}, "data_root": None, "target_realpath": None,
               "capability": {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": T0},
               "attended": {"value": "undetermined", "reason": None}, "plugin_version": "0.1.0"}
        self.assertEqual(schema.validate(win, schema.WINDOW), [])
        full = dict(win, surface="cowork", topology="split", views={"vm": VM_BASE, "host": "W-host-spelling"})
        self.assertEqual(schema.validate(full, schema.WINDOW), [])
        self.assertEqual(schema.validate(dict(full, views={"vm": VM_BASE, "host": None}), schema.WINDOW), [])
        for change in ({"surface": "unknown"}, {"topology": "home"}, {"views": {"vm": VM_BASE}}, {"views": {"vm": VM_BASE, "host": None, "x": 1}}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(dict(win, **change), schema.WINDOW))

    def test_state(self):
        state = window.new_state(RUN, "audit")
        self.assertEqual(schema.validate(state, schema.STATE), [])
        profiles = surface.load_profiles()
        table = surface.AllowTable(ss.allowlist_data()) if ss.allowlist_data().get("schema") == surface.ALLOWLIST_SCHEMA else None
        record = surface.decide(profiles, table, True, "Bash", "cli", "home")
        extended = dict(state, surface=dict(record, client_version=None), provisional_issued={"question_sha256": SHA, "issued_at": T0},
                        hook_lines_used=[{"command_sha256": SHA, "at": T0, "tool_use_id": "toolu_x"}, {"command_sha256": SHA, "at": T1}])
        extended["hook"] = {"status": "not_confirmed", "detail": "copies", "at": T0, "mark": "entry_shape"}
        self.assertEqual(schema.validate(extended, schema.STATE), [])
        self.assertEqual(schema.validate(dict(extended, surface=None, provisional_issued=None), schema.STATE), [])
        for detail in ("copies", "tool_unknown", "side_base", "anchor_mismatch", "clock_skew", "digest_mismatch", "shape_mismatch",
                       "open_line", "hook_line", "surface_table"):
            with self.subTest(detail=detail):
                self.assertIn(detail, schema.HOOK_DETAILS)
        bad_rows = (
            ("surface_name", dict(extended, surface=dict(record, name="chat"))),
            ("surface_reason", dict(extended, surface=dict(record, reason="guess"))),
            ("surface_extra", dict(extended, surface=dict(record, extra=1))),
            ("issued_shape", dict(extended, provisional_issued={"question_sha256": "x", "issued_at": T0})),
            ("used_shape", dict(extended, hook_lines_used=[{"command_sha256": SHA}])),
            ("mark", dict(extended, hook={"status": "not_confirmed", "detail": None, "at": T0, "mark": "other"})),
        )
        for row_id, value in bad_rows:
            with self.subTest(row=row_id):
                self.assertTrue(schema.validate(value, schema.STATE))


class NewRecords(unittest.TestCase):
    def test_anchor(self):
        self.assertEqual(schema.validate(anchor(), schema.ANCHOR), [])
        self.assertEqual(schema.validate_named(anchor()), [])
        self.assertEqual(schema.validate(anchor(client_version=None), schema.ANCHOR), [])
        # bash の段が読む欄（entry・python・pyvenv_cfg・base_vm）は " と \ と制御文字を含めない
        for field in ("entry", "python", "pyvenv_cfg", "base_vm"):
            for bad in ('a"b', "a" + BACKSLASH + "b", "a\nb", ""):
                with self.subTest(field=field, bad=bad):
                    self.assertTrue(schema.validate(anchor(**{field: bad}), schema.ANCHOR))
        for change in ({"file_view": "both"}, {"client_version": "2.1"}, {"anchor": dict(SUMMARY)}, {"run_id": "r1"}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(anchor(**change), schema.ANCHOR))

    def test_anchor_skip_paths(self):
        # skip_paths（LD-128 の (1)(3)）: 必須・1〜12 件・どの綴りも bash がエスケープなしで扱える値（" と \ と制御文字を含めない）
        self.assertEqual(schema.validate(anchor(skip_paths=["W-host-spelling"]), schema.ANCHOR), [])
        self.assertEqual(schema.validate(anchor(skip_paths=["p%d" % index for index in range(12)]), schema.ANCHOR), [])
        missing = anchor()
        missing.pop("skip_paths")
        self.assertTrue(schema.validate(missing, schema.ANCHOR))
        for bad in ([], ["p%d" % index for index in range(13)], ["ok", 'a"b'], ["ok", "a" + BACKSLASH + "b"], ["a\nb"], [""], "W-host-spelling",
                    [None], [{"path": "x"}]):
            with self.subTest(skip_paths=bad):
                self.assertTrue(schema.validate(anchor(skip_paths=bad), schema.ANCHOR))
        # 綴りの配列は入れ子のオブジェクトでなく、bash の段の「"鍵":"値"」の正規表現の当たりを増やさない
        text = jsonio.canonical(anchor())
        self.assertEqual(text.count('"entry":'), 1)
        self.assertIn('"skip_paths":["W-host-spelling","W-host-spelling/sub","/w/host-spelling"]', text)

    def test_anchor_has_no_nested_objects(self):
        # 入れ子のオブジェクトを持たない（bash の段の「"鍵":"値"」の正規表現が一意に当たる）
        text = jsonio.canonical(anchor())
        self.assertEqual(text.count("{"), 1)
        for key in ("run_id", "file_view", "entry", "python", "pyvenv_cfg", "pyvenv_cfg_sha256"):
            with self.subTest(key=key):
                self.assertEqual(text.count('"%s":' % key), 1)

    def test_split_window(self):
        self.assertEqual(schema.validate(split_window(), schema.SPLIT_WINDOW), [])
        self.assertEqual(schema.validate_named(split_window()), [])
        text = jsonio.canonical(split_window())
        # bash の段が読む鍵は 1 回だけ（入れ子の錨の要約の鍵と重ならない）
        for key in ("run_id", "created_epoch", "expires_epoch"):
            with self.subTest(key=key):
                self.assertEqual(text.count('"%s":' % key), 1)
        for change in ({"expires_epoch": -1}, {"anchor": dict(SUMMARY, run_id=RUN)}, {"anchor": {"created_at": T0}}, {"updated_epoch": "1"}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(split_window(**change), schema.SPLIT_WINDOW))

    def test_canary_seen_and_fail(self):
        seen = {"schema": "bb.canary-seen/1", "run_id": RUN, "plugin_root_sha256": SHA, "observed_at": T0}
        self.assertEqual(schema.validate(seen, schema.CANARY_SEEN), [])
        self.assertEqual(schema.validate_named(seen), [])
        self.assertTrue(schema.validate(dict(seen, extra=1), schema.CANARY_SEEN))
        for mark in schema.CANARY_FAIL_MARKS:
            with self.subTest(mark=mark):
                record = {"schema": "bb.canary-fail/1", "run_id": RUN, "mark": mark, "at": T0}
                self.assertEqual(schema.validate(record, schema.CANARY_FAIL), [])
        for bad in ("network", "", None):
            with self.subTest(bad=bad):
                self.assertTrue(schema.validate({"schema": "bb.canary-fail/1", "run_id": RUN, "mark": bad, "at": T0}, schema.CANARY_FAIL))
        self.assertTrue(schema.validate({"schema": "bb.canary-fail/1", "run_id": RUN, "mark": "digest", "at": T0, "detail": "x"},
                                        schema.CANARY_FAIL))

    def test_hook_line(self):
        line = {"schema": "bb.hook/1", "at": T0, "tool": "mcp__workspace__bash", "decision": "allow", "code": "allow.open",
                "command_sha256": SHA, "tool_use_id": "toolu_x"}
        self.assertEqual(schema.validate(line, schema.HOOK_LINE), [])
        self.assertEqual(schema.validate(dict(line, elapsed_ms=12), schema.HOOK_LINE), [])
        for code in ("allow.form.B04", "deny.ask_fields", "pass.no_window", "post.recorded", "allow.sealed_end"):
            with self.subTest(code=code):
                self.assertEqual(schema.validate(dict(line, code=code, decision=code.split(".")[0]), schema.HOOK_LINE), [])
        for change in ({"code": "allow"}, {"code": "ok.x"}, {"decision": "ok"}, {"elapsed_ms": -1}, {"command_sha256": "x"}, {"tool": ""}):
            with self.subTest(change=change):
                self.assertTrue(schema.validate(dict(line, **change), schema.HOOK_LINE))


class GuardRecordsMatch(unittest.TestCase):
    """guard.py が書く判定の記録の行が HOOK_LINE に合う（O2 が行の欄を足すときの拠り所）"""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="bb-schema-split-")
        self.clock = ss.FakeClock()
        self.deps = Deps(now=self.clock.now, local_tz=timezone.utc, home_base=self.home, env={})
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
