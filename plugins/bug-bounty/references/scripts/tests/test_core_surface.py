# 面の表と許可名の /2 の読み方・面の判定の試験（12-desktop-cowork-design の 3.1・3.3.1・5.1 の L1 の表の O1 の行・
# 13-desktop-contracts の 1〜3 章・LD-129・LD-133。core/surface.py）
# - 面の表の形（欄ごとの入れ物・面ごとの欄・値の形・0.1.0 の不変条件）を、試験の中の面の表（実物と同じ形）で確かめる
#   （実物の面の表の値と印は test_core_surface_profiles.py）。LD-133（U20）: 面は cli と desktop-code だけ（cowork の面と、cowork とだけ
#   比べるための base・topology・dynamic の欄は置かない）
# - 実物の許可名の /2 の command_tools・file_tools・check_form・progress_entrypoints と、今の guard.py の定数・guard.sh の道具の名前・
#   dispatch の表との一致と、許可名の変異が拒まれること
# - 面の判定（3.1.2 の各行）・REMOTE・ルートの綴りの SHA-256・値の形の確かめ
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import copy
import hashlib
import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, schema, surface  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402

COLON = chr(58)
BACKSLASH = chr(92)
# MSYS と cygdrive の綴りのドライブの部分（試験の中で組み立てる）
LOW = chr(99)
OBSERVED = {"ref": "試験の観測の参照", "client_version": "2.1.317", "date": "2026-11-29"}
DECIDED = {"ref": "試験の決定"}


def drive(letter, *parts):
    """ドライブ文字の綴り（試験の中で組み立てる）"""
    return letter + COLON + "/" + "/".join(parts)


def fact(value, status="assumed"):
    item = {"value": value, "status": status}
    if status == "observed":
        item["observed"] = dict(OBSERVED)
    elif status == "decided":
        item["decided"] = dict(DECIDED)
    return item


def profiles_fixture():
    """実物の面の表と同じ形・同じ最初の値の、試験の中の面の表（13-desktop-contracts の 1.2）"""
    return {
        "schema": "bb.surface-profiles/1",
        "source": "試験の面の表",
        "note": [],
        "surfaces": {
            "cli": {"entrypoints": fact(["cli", "sdk-cli"], "observed"), "provisional": fact(False, "decided")},
            "desktop-code": {"entrypoints": fact([]), "unattended_entrypoints": fact([]), "provisional": fact(True, "decided")},
        },
        "unsupported": {"remote_env": fact("CLAUDE_CODE_REMOTE"), "remote_value": fact("true")},
    }


def set_fact(data, name, field, value, status="observed"):
    data["surfaces"][name][field] = fact(value, status)
    return data


def profiles(*changes):
    """試験の中の面の表に (面, 欄, 値) か (面, 欄, 値, 印) の差し替えを当てて読んだ表"""
    data = profiles_fixture()
    for change in changes:
        set_fact(data, *change)
    return surface.parse_profiles(data)


def allowlist_data():
    """実物の許可名（/2）の写し"""
    with open(surface.allowlist_path(), "r", encoding="utf-8") as handle:
        return jsonio.loads(handle.read())


def _fact(data, name, field):
    return data["surfaces"][name][field]


PROFILE_MUTATIONS = (
    ("schema", lambda d: d.update({"schema": "bb.surface-profiles/2"})),
    ("top_extra", lambda d: d.update({"extra": 1})),
    ("surface_missing", lambda d: d["surfaces"].pop("desktop-code")),
    ("surface_extra", lambda d: d["surfaces"].update({"chat": {}})),
    # LD-133（U20）: Cowork の面は置かない（入口の値の一覧に無い値と CLAUDE_CODE_REMOTE で止める）
    ("surface_cowork", lambda d: d["surfaces"].update({"cowork": {"entrypoints": fact([]), "provisional": fact(True, "decided")}})),
    ("field_missing", lambda d: d["surfaces"]["desktop-code"].pop("unattended_entrypoints")),
    ("field_extra", lambda d: d["surfaces"]["cli"].update({"unattended_entrypoints": fact([])})),
    # cowork とだけ比べるための欄（基点の種類・形・動的確認）も置かない
    ("field_base", lambda d: d["surfaces"]["cli"].update({"base": fact("home", "decided")})),
    ("field_topology", lambda d: d["surfaces"]["desktop-code"].update({"topology": fact("same", "decided")})),
    ("field_dynamic", lambda d: d["surfaces"]["cli"].update({"dynamic": fact("allowed", "decided")})),
    ("field_enabled", lambda d: d["surfaces"]["desktop-code"].update({"enabled": fact(True, "decided")})),
    ("status_unknown", lambda d: _fact(d, "desktop-code", "entrypoints").update({"status": "guessed"})),
    ("observed_without_ref", lambda d: _fact(d, "cli", "entrypoints").pop("observed")),
    ("observed_on_assumed", lambda d: _fact(d, "desktop-code", "entrypoints").update({"observed": dict(OBSERVED)})),
    ("decided_without_ref", lambda d: _fact(d, "cli", "provisional").pop("decided")),
    ("decided_on_observed", lambda d: _fact(d, "cli", "entrypoints").update({"decided": dict(DECIDED)})),
    ("version_suffix", lambda d: _fact(d, "cli", "entrypoints")["observed"].update({"client_version": "2.1.317-beta"})),
    ("bad_date", lambda d: _fact(d, "cli", "entrypoints")["observed"].update({"date": "2026/11/22"})),
    ("value_type", lambda d: _fact(d, "desktop-code", "provisional").update({"value": "true"})),
    ("entry_shape", lambda d: _fact(d, "desktop-code", "entrypoints").update({"value": ["a b"]})),
    ("fact_extra", lambda d: _fact(d, "cli", "provisional").update({"source": "x"})),
    ("cli_provisional", lambda d: _fact(d, "cli", "provisional").update({"value": True})),
    ("entry_overlap", lambda d: set_fact(d, "desktop-code", "entrypoints", ["cli"])),
    ("entry_and_unattended", lambda d: set_fact(set_fact(d, "desktop-code", "entrypoints", ["x-task"]), "desktop-code", "unattended_entrypoints", ["x-task"])),
    ("entry_duplicate", lambda d: set_fact(d, "desktop-code", "entrypoints", ["x-task", "x-task"])),
    ("remote_missing", lambda d: d["unsupported"].pop("remote_value")),
    ("remote_env_shape", lambda d: d["unsupported"]["remote_env"].update({"value": "claude_code_remote"})),
)


class ProfileShape(unittest.TestCase):
    def test_fixture_parses(self):
        self.assertEqual(surface.profile_errors(profiles_fixture()), [])
        p = surface.parse_profiles(profiles_fixture())
        self.assertEqual(p.entrypoints("cli"), ("cli", "sdk-cli"))
        self.assertEqual(p.unattended("cli"), ())
        self.assertIsNone(p.fact("cli", "unattended_entrypoints"))
        self.assertIsNone(p.value("cowork", "provisional"))
        self.assertIsNone(p.value("chat", "provisional"))
        self.assertEqual(p.unsupported("remote_env"), "CLAUDE_CODE_REMOTE")
        self.assertEqual(surface.remote_env_name(p), "CLAUDE_CODE_REMOTE")
        assumed = p.assumed()
        self.assertIn("surfaces.desktop-code.entrypoints", assumed)
        self.assertIn("unsupported.remote_value", assumed)
        self.assertNotIn("surfaces.cli.entrypoints", assumed)
        self.assertEqual(len(p.facts()), 2 + 3 + 2)
        self.assertEqual(surface.SURFACES, ("cli", "desktop-code"))
        # LD-129 の (2): 端末のシェルで通す入口の値
        self.assertEqual(p.host_entrypoints(), ("cli", "sdk-cli"))
        self.assertEqual(profiles(("desktop-code", "entrypoints", ["desk-int"])).host_entrypoints(), ("cli", "sdk-cli", "desk-int"))

    def test_mutations_are_refused(self):
        for name, change in PROFILE_MUTATIONS:
            with self.subTest(mutation=name):
                data = profiles_fixture()
                change(data)
                self.assertTrue(surface.profile_errors(data))
                with self.assertRaises(surface.SurfaceError):
                    surface.parse_profiles(data)

    def test_observed_entrypoints_are_accepted(self):
        p = profiles(("desktop-code", "entrypoints", ["x-task"]), ("desktop-code", "unattended_entrypoints", ["x-sched"]))
        self.assertEqual(p.entrypoints("desktop-code"), ("x-task",))
        self.assertEqual(p.unattended("desktop-code"), ("x-sched",))
        self.assertNotIn("surfaces.desktop-code.entrypoints", p.assumed())

    def test_removed_api(self):
        # LD-133（U20）: 分かれた形と Cowork の面のための部品は無い
        for name in ("split_enabled", "release_assumed", "observed_versions"):
            with self.subTest(method=name):
                self.assertFalse(hasattr(surface.Profiles, name))
        for name in ("BASH_ENABLED_RE", "PY_ENABLED_RE", "dynamic_allowed", "customer_lookup_allowed", "os_family", "clean_version",
                     "version_from_output", "READ_RETRY_INTERVAL_MS", "HOOK_LINE_TTL_S", "HOOK_COPY_MAX_BYTES", "ANCHOR_NAME",
                     "CANARY_FAIL_MARKS", "EGRESS_VALUES", "HOOK_BASE_SOURCES"):
            with self.subTest(name=name):
                self.assertFalse(hasattr(surface, name))
        for name in ("side_of", "names_on"):
            with self.subTest(table=name):
                self.assertFalse(hasattr(surface.AllowTable, name))


class RealAllowlist(unittest.TestCase):
    """許可名の /2。今の CLI の名前と挙動（guard.py の定数・guard.sh の道具の名前・dispatch の表）を変えない"""

    def setUp(self):
        self.data = allowlist_data()
        self.table = surface.parse_allowlist(self.data)

    def test_schema_and_command_tools(self):
        self.assertEqual(self.data["schema"], "bb.window-allowlist/2")
        self.assertEqual(self.table.shell_names(), ("Bash", "PowerShell"))
        self.assertEqual(set(self.table.shell_names()), set(guard.COMMAND_TOOLS))
        self.assertNotIn("mcp__workspace__bash", self.table.command_tools)
        self.assertEqual(self.table.input_keys("Bash"), frozenset(("command", "description", "timeout")))
        self.assertEqual(self.table.input_keys("Edit"), frozenset())
        self.assertEqual(self.table.input_field("Bash", "timeout"), "timeout")
        self.assertEqual(self.table.input_field("Bash", "background"), "run_in_background")
        self.assertIsNone(self.table.input_field("Edit", "command"))
        for tool in self.table.command_tools:
            with self.subTest(tool=tool):
                self.assertIn(self.table.input_field(tool, "command"), self.table.input_keys(tool))
                self.assertNotIn("side", self.data["command_tools"][tool])
        statuses = dict((where, status) for where, status, _spec in self.table.tool_status())
        self.assertEqual(statuses["command_tools.Bash"], "observed")

    def test_effective_conditional_keeps_cli(self):
        # 有効な表は今の conditional と同じ（guard.py の CONDITIONAL_RULES とも同じ）
        table = self.table.effective_conditional()
        self.assertEqual(table, self.data["conditional"])
        self.assertEqual(table, guard.CONDITIONAL_RULES)
        allow = guard.Allowlist(self.data)
        self.assertEqual(allow.names, frozenset(self.data["fast_path"] + self.data["progress_tools"]) | frozenset(table))
        self.assertEqual(allow.fast, tuple(self.data["fast_path"]))
        self.assertEqual(allow.progress, tuple(self.data["progress_tools"]))

    def test_progress_entrypoints(self):
        # LD-133 の (A)（x20 の M3）: 進捗の道具を通す入口の値は claude-desktop だけ（完全一致。前後の空白・大文字小文字はそろえない）
        self.assertEqual(self.data["progress_entrypoints"], ["claude-desktop"])
        self.assertEqual(self.table.progress_entrypoints, ("claude-desktop",))
        self.assertTrue(self.table.progress_allowed("claude-desktop"))
        for value in ("cli", "sdk-cli", "Claude-Desktop", " claude-desktop", "claude-desktop ", "", None, 1, ["claude-desktop"]):
            with self.subTest(value=value):
                self.assertFalse(self.table.progress_allowed(value))
        allow = guard.Allowlist(self.data)
        for tool in self.data["progress_tools"]:
            with self.subTest(tool=tool):
                self.assertTrue(allow.progress_allowed(tool, {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}))
                self.assertFalse(allow.progress_allowed(tool, {"CLAUDE_CODE_ENTRYPOINT": "cli"}))
                self.assertFalse(allow.progress_allowed(tool, {}))
                self.assertFalse(allow.progress_allowed(tool, None))
        self.assertFalse(allow.progress_allowed("Read", {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}))
        self.assertEqual(guard.PROGRESS_ENV, "CLAUDE_CODE_ENTRYPOINT")

    def test_file_tools_match_guard(self):
        for name, fields in guard.PATH_FIELDS.items():
            with self.subTest(tool=name):
                self.assertEqual(self.table.file_paths(name), fields)
        self.assertEqual(self.table.file_paths("Write"), (("file_path", "write"),))
        self.assertEqual(self.table.file_paths("Edit"), ())
        for name, spec in self.data["file_tools"].items():
            with self.subTest(observed=name):
                self.assertEqual(spec["status"], "observed")

    def test_check_form_matches_dispatch(self):
        self.assertEqual(self.data["check_form"], {"id": "B03", "re": dispatch.rest_regexes("B03")[0]})
        self.assertEqual(self.table.check_form[0], "B03")
        rest = "canary check --run r20261129T000000Z-1a2b3c4d --nonce " + "a" * 32
        self.assertIsNotNone(self.table.check_form[1].fullmatch(rest))
        self.assertIsNone(self.table.check_form[1].fullmatch(rest.replace("check ", "check  ")))

    def test_guard_sh_tool_names(self):
        # guard.sh の bash の段のシェルの道具の名前（GUARD_RE_CMD_HEAD の選択肢と GUARD_SHELL_TOOLS）は、表の名前と同じ
        with open(os.path.join(_SCRIPTS, "hooks", "guard.sh"), "r", encoding="utf-8") as handle:
            text = handle.read()
        match = re.search(r"^GUARD_RE_CMD_HEAD='[^']*?\"tool_name\"[^']*?\"\(([A-Za-z0-9_|]+)\)\"", text, re.M)
        self.assertIsNotNone(match)
        self.assertEqual(set(match.group(1).split("|")), set(self.table.shell_names()))
        match = re.search(r"^GUARD_SHELL_TOOLS='([^']*)'$", text, re.M)
        self.assertEqual(tuple(match.group(1).split(" ")), self.table.shell_names())

    def test_guard_spec_parity(self):
        # guard.py は許可名の /2 の形（surface.ALLOWLIST_SPEC）で読み、/2 の表を持つ
        self.assertIs(guard.ALLOWLIST, surface.ALLOWLIST_SPEC)
        allow = guard.Allowlist(self.data)
        self.assertIsInstance(allow.table, surface.AllowTable)
        # /2 の欄の規則に外れた許可名は、guard.py でも AllowlistError（読めない許可名として扱う）
        data = allowlist_data()
        data["conditional"].pop("PowerShell")
        with self.assertRaises(guard.AllowlistError):
            guard.Allowlist(data)


def _mutate_allowlist(change):
    data = allowlist_data()
    change(data)
    return surface.allowlist_errors(data)


def _tool(data, name):
    return data["command_tools"][name]


def _observed_without_ref(data):
    # 印の変異は印を書いてから当てる（実物の今の印に依らない。LD-128 の (6)）
    spec = _tool(data, "Bash")
    spec["status"] = "observed"
    spec.pop("observed", None)


def _observed_on_assumed(data):
    spec = _tool(data, "PowerShell")
    spec["status"] = "assumed"
    spec["observed"] = dict(OBSERVED)


def _no_shell(data):
    for name in ("Bash", "PowerShell"):
        data["command_tools"].pop(name)
        data["conditional"].pop(name)


ALLOW_MUTATIONS = (
    ("schema_v1", lambda d: d.update({"schema": "bb.window-allowlist/1"})),
    ("missing_check_form", lambda d: d.pop("check_form")),
    ("shell_not_in_conditional", lambda d: d["conditional"].pop("PowerShell")),
    ("shell_wrong_rule", lambda d: d["conditional"].update({"Bash": "write_areas"})),
    ("no_shell", lambda d: _no_shell(d)),
    # LD-133（U20）: シェルの道具の側（side）の欄は置かない
    ("side_field", lambda d: _tool(d, "Bash").update({"side": "host"})),
    ("forbidden_env", lambda d: _tool(d, "PowerShell")["input_keys"].append("env")),
    ("forbidden_cwd", lambda d: _tool(d, "Bash")["input_keys"].append("cwd")),
    ("forbidden_sandbox", lambda d: _tool(d, "Bash")["input_keys"].append("dangerouslyDisableSandbox")),
    ("duplicate_key", lambda d: _tool(d, "PowerShell")["input_keys"].append("command")),
    ("command_not_in_keys", lambda d: _tool(d, "PowerShell")["input"].update({"command": "script"})),
    ("timeout_not_in_keys", lambda d: _tool(d, "PowerShell")["input"].update({"timeout": "timeout"})),
    ("observed_missing", lambda d: _observed_without_ref(d)),
    ("observed_on_assumed", lambda d: _observed_on_assumed(d)),
    ("decided_status", lambda d: _tool(d, "PowerShell").update({"status": "decided"})),
    ("tool_in_fast_path", lambda d: d["fast_path"].append("Bash")),
    ("tool_always_denied", lambda d: d["command_tools"].update({"Edit": copy.deepcopy(_tool(d, "PowerShell"))})),
    ("read_not_fast", lambda d: d["fast_path"].remove("Glob")),
    ("read_scope_write", lambda d: d["file_tools"]["Read"]["paths"][0].update({"scope": "write"})),
    ("write_scope_head", lambda d: d["file_tools"]["Write"]["paths"][0].update({"scope": "head"})),
    ("write_not_conditional", lambda d: d["conditional"].update({"Write": "agents"})),
    ("file_key_duplicate", lambda d: d["file_tools"]["Glob"]["paths"].append({"key": "path", "scope": "any"})),
    ("file_and_command", lambda d: d["file_tools"].update({"Bash": copy.deepcopy(d["file_tools"]["Write"])})),
    ("check_form_id", lambda d: d["check_form"].update({"id": "B04"})),
    ("check_form_regex", lambda d: d["check_form"].update({"re": "("})),
    ("unknown_key", lambda d: d.update({"extra": 1})),
    ("tool_extra_key", lambda d: _tool(d, "Bash").update({"env": {}})),
    # LD-133 の (A)（x20 の M3）: 進捗の道具を通す入口の値は必須で、形と重複を確かめる（面を限らずに通さない）
    ("progress_entry_missing", lambda d: d.pop("progress_entrypoints")),
    ("progress_entry_empty", lambda d: d.update({"progress_entrypoints": []})),
    ("progress_entry_shape", lambda d: d.update({"progress_entrypoints": ["claude desktop"]})),
    ("progress_entry_duplicate", lambda d: d.update({"progress_entrypoints": ["claude-desktop", "claude-desktop"]})),
    ("progress_entry_type", lambda d: d.update({"progress_entrypoints": "claude-desktop"})),
)


class AllowlistMutations(unittest.TestCase):
    def test_real_has_no_errors(self):
        self.assertEqual(surface.allowlist_errors(allowlist_data()), [])

    def test_mutations_are_refused(self):
        for name, change in ALLOW_MUTATIONS:
            with self.subTest(mutation=name):
                self.assertTrue(_mutate_allowlist(change))
                data = allowlist_data()
                change(data)
                with self.assertRaises(surface.SurfaceError):
                    surface.parse_allowlist(data)

    def test_no_progress_tools_needs_no_entrypoints(self):
        # 進捗の道具が無い表では、入口の値の一覧は空でよい（通す道具が無い）
        data = allowlist_data()
        data["progress_tools"] = []
        data["progress_entrypoints"] = []
        self.assertEqual(surface.allowlist_errors(data), [])


class Decide(unittest.TestCase):
    """12 の 3.1.2 の表（13-desktop-contracts の 3 章）と、LD-129 の (2) の対応の外の面（entrypoint）。LD-133: 仮想マシンのシェル
    （mcp__workspace__bash）は表に無い道具（tool）で、窓を開かない"""

    def setUp(self):
        self.table = surface.parse_allowlist(allowlist_data())
        self.plain = profiles()
        self.observed = profiles(("desktop-code", "entrypoints", ["desk-int"]), ("desktop-code", "unattended_entrypoints", ["desk-sched"]))

    def decide(self, profiles=None, record_ok=True, tool_name="Bash", entrypoint="cli", seen=1, table=True):
        return surface.decide(self.plain if profiles is None else profiles, self.table if table else None, record_ok, tool_name, entrypoint,
                              seen=seen)

    def check(self, result, name, provisional, reason):
        self.assertEqual((result["name"], result["provisional"], result["reason"]), (name, provisional, reason))
        self.assertEqual(schema.validate(result, schema.SURFACE_RECORD), [])

    def test_rows(self):
        o = self.observed
        rows = (
            ("r1_no_table", dict(table=False), ("unknown", False, "profiles")),
            ("r2_no_record", dict(record_ok=False), ("unknown", False, "no_record")),
            ("r2_not_bool", dict(record_ok=1), ("unknown", False, "no_record")),
            # 記録の無い（canary が届かない）実行は、入口の値を見る前に no_record（フック未確認。今の CLI の扱い）
            ("r2_no_record_unknown_entry", dict(record_ok=False, entrypoint="claude-vscode"), ("unknown", False, "no_record")),
            ("r3_copies", dict(seen=2), ("unknown", False, "copies")),
            ("r3_seen_not_int", dict(seen="1"), ("unknown", False, "copies")),
            ("r3_seen_zero", dict(seen=0), ("cli", False, "host_cli")),
            ("r4_unknown_tool", dict(tool_name="mcp__other__bash"), ("unknown", False, "tool")),
            ("r4_tool_not_str", dict(tool_name=["Bash"]), ("unknown", False, "tool")),
            # LD-133: Cowork の仮想マシンのシェルは表に無い道具（入口の値によらない）
            ("r4_vm_shell", dict(tool_name="mcp__workspace__bash"), ("unknown", False, "tool")),
            ("r4_vm_shell_desktop", dict(profiles=o, tool_name="mcp__workspace__bash", entrypoint="desk-int"), ("unknown", False, "tool")),
            ("r6_desktop", dict(profiles=o, entrypoint="desk-int"), ("desktop-code", True, "host_desktop")),
            # LD-129 の (2): entrypoints に無い値は止める（人のいない動かし方の値・観測していない値・形の違う値・無い値）
            ("r6_desktop_unattended", dict(profiles=o, entrypoint="desk-sched"), ("unknown", False, "entrypoint")),
            ("r6_desktop_unobserved", dict(entrypoint="desk-int"), ("unknown", False, "entrypoint")),
            ("r7_cli", dict(), ("cli", False, "host_cli")),
            ("r7_sdk", dict(entrypoint="sdk-cli"), ("cli", False, "host_cli")),
            ("r7_cowork_value", dict(profiles=o, entrypoint="cowork"), ("unknown", False, "entrypoint")),
            ("r7_missing_entry", dict(entrypoint=None), ("unknown", False, "entrypoint")),
            ("r7_unknown_entry", dict(entrypoint="claude-vscode"), ("unknown", False, "entrypoint")),
            ("r7_case", dict(entrypoint="CLI"), ("unknown", False, "entrypoint")),
            ("r7_bad_shape", dict(entrypoint="cli "), ("unknown", False, "entrypoint")),
            ("r7_legacy_record", dict(tool_name=None), ("cli", False, "host_cli")),
            # hook_entrypoint の無い古い形の canary の記録（tool_name も無い）は止める
            ("r7_legacy_record_no_entry", dict(tool_name=None, entrypoint=None), ("unknown", False, "entrypoint")),
            ("r7_powershell", dict(tool_name="PowerShell"), ("cli", False, "host_cli")),
        )
        for row_id, kwargs, expect in rows:
            with self.subTest(row=row_id):
                result = self.decide(**kwargs)
                self.check(result, *expect)
                # 対応の外の面（B03 が SURFACE_UNSUPPORTED で止める）は entrypoint の行だけ
                self.assertEqual(surface.is_unsupported(result), expect[2] == "entrypoint")
        self.check(surface.decide(None, self.table, True, "Bash", "cli"), "unknown", False, "profiles")
        self.assertEqual(surface.UNSUPPORTED_REASONS, ("entrypoint",))
        self.assertTrue(set(surface.UNSUPPORTED_REASONS) < set(schema.SURFACE_REASONS))
        for value in (None, {}, "unknown", {"name": "cli", "reason": "entrypoint"}, {"name": "unknown", "reason": "tool"},
                      {"name": "unknown", "reason": "disabled"}):
            with self.subTest(not_unsupported=value):
                self.assertFalse(surface.is_unsupported(value))

    def test_host_entrypoints_are_the_only_ones_passed(self):
        # LD-129 の (2): 端末のシェルで面が決まるのは、host_entrypoints の値だけ（ほかは全部 entrypoint で止まる）
        o = self.observed
        for value in o.host_entrypoints():
            with self.subTest(value=value):
                self.assertIn(self.decide(profiles=o, entrypoint=value)["name"], ("cli", "desktop-code"))
        for value in ("cowork", "desk-sched", "sdk-ts", "claude-desktop", "remote", "x"):
            with self.subTest(stopped=value):
                self.assertEqual(self.decide(profiles=o, entrypoint=value)["reason"], "entrypoint")

    def test_fields(self):
        result = self.decide()
        self.assertEqual(result, {"name": "cli", "provisional": False, "entrypoint": "cli", "reason": "host_cli"})
        # 形に合わない入口の値は記録しない（None）
        self.assertIsNone(self.decide(entrypoint="a" * 65)["entrypoint"])

    def test_provisional_follows_table(self):
        # 面として確認中を許すかは面の表の provisional の値（決定の値）に従う
        p = profiles(("desktop-code", "entrypoints", ["desk-int"]), ("desktop-code", "provisional", False, "decided"))
        self.check(self.decide(profiles=p, entrypoint="desk-int"), "desktop-code", False, "host_desktop")


class Remote(unittest.TestCase):
    def test_is_remote(self):
        plain = profiles()
        for value, expect in (("true", True), (" TRUE ", True), ("True", True), ("false", False), ("1", False), ("", False), (None, False)):
            with self.subTest(value=value):
                self.assertEqual(surface.is_remote(value, plain), expect)
                self.assertEqual(surface.is_remote(value), expect)
        self.assertEqual(surface.remote_env_name(), "CLAUDE_CODE_REMOTE")


class Helpers(unittest.TestCase):
    def test_normalize_root(self):
        native = drive("C", "Users", "u", ".claude", "plugins", "cache", "bug-bounty", "0.1.0")
        rows = (
            (native, native),
            (native.replace("/", BACKSLASH), native),
            (native + "/", native),
            ("c" + native[1:], native),
            ("/" + LOW + "/Users/u/.claude/plugins/cache/bug-bounty/0.1.0", native),
            ("/cygdrive/" + LOW + "/Users/u/.claude/plugins/cache/bug-bounty/0.1.0", native),
            (drive("C", "Users", "u") + "//.claude///plugins/cache/bug-bounty/0.1.0", native),
            ("/home/u/.claude/plugins/cache/bug-bounty/0.1.0/", "/home/u/.claude/plugins/cache/bug-bounty/0.1.0"),
            ("/", "/"),
            ("C" + COLON, drive("C")),
        )
        for text, expect in rows:
            with self.subTest(text=text):
                self.assertEqual(surface.normalize_root(text), expect)
        for bad in ("", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    surface.normalize_root(bad)

    def test_plugin_root_sha256(self):
        a = drive("C", "x", "bug-bounty", "0.1.0")
        self.assertEqual(surface.plugin_root_sha256(a), hashlib.sha256(a.encode("utf-8")).hexdigest())
        self.assertEqual(surface.plugin_root_sha256(a.replace("/", BACKSLASH)), surface.plugin_root_sha256(a))
        # 別の写し（版のフォルダや置き場が違う）は別の値
        self.assertNotEqual(surface.plugin_root_sha256(a), surface.plugin_root_sha256(drive("C", "y", "bug-bounty", "0.1.0")))
        self.assertTrue(schema.matches(schema.SHA256, surface.plugin_root_sha256(a)))

    def test_clean_values(self):
        self.assertEqual(surface.clean_entrypoint("sdk-cli"), "sdk-cli")
        for bad in ("", "a b", "a" * 65, None, 1, "x\n"):
            with self.subTest(entry=bad):
                self.assertIsNone(surface.clean_entrypoint(bad))


if __name__ == "__main__":
    unittest.main()
