# 面の表と許可名の /2 の読み方・面の判定の試験（12-desktop-cowork-design の 3.1・3.3.1・3.7・5.1 の L1 の表の O1 の行・
# 13-desktop-contracts の 1〜3 章。core/surface.py）
# - 面の表の形（欄ごとの入れ物・面ごとの欄・値の形・0.1.0 の不変条件）を、試験の中の面の表（実物と同じ形）で確かめる
#   （実物の面の表の値と印は test_core_surface_profiles.py）
# - 実物の許可名の /2 の command_tools・file_tools・check_form と、今の guard.py の定数・guard.sh の道具の名前・dispatch の表との
#   一致（CLI の名前と挙動を変えない）と、許可名の変異が拒まれること
# - 面の判定（3.1.2 の各行）・動的確認と顧客の資産の照会の可否・REMOTE・OS の種類・ルートの綴りの SHA-256・値の形の確かめ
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
            "cli": {"entrypoints": fact(["cli", "sdk-cli"], "observed"), "base": fact("home", "decided"), "provisional": fact(False, "decided"),
                    "dynamic": fact("allowed", "decided"), "topology": fact("same", "observed")},
            "desktop-code": {"entrypoints": fact([]), "unattended_entrypoints": fact([]), "base": fact("home", "decided"),
                             "provisional": fact(True, "decided"), "dynamic": fact("allowed", "decided"), "topology": fact("same")},
            "cowork": {"enabled": fact(False, "decided"), "entrypoints": fact([]), "unattended_entrypoints": fact([]), "base": fact("work", "decided"),
                       "provisional": fact(True, "decided"), "dynamic": fact("none", "decided"), "topology": fact("split"),
                       "hook_base_sources": fact(["project_dir", "input_cwd"]), "file_view": fact("vm"), "vm_plugin_root_pattern": fact(None),
                       "vm_os": fact("linux"), "egress_tls_relay": fact("unknown"), "skew_tolerance_s": fact(5, "decided"),
                       "read_retry_ms": fact(2000, "decided")},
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
    ("field_missing", lambda d: d["surfaces"]["cowork"].pop("file_view")),
    ("field_extra", lambda d: d["surfaces"]["cli"].update({"file_view": fact("host")})),
    ("status_unknown", lambda d: _fact(d, "cowork", "topology").update({"status": "guessed"})),
    ("observed_without_ref", lambda d: _fact(d, "cli", "entrypoints").pop("observed")),
    ("observed_on_assumed", lambda d: _fact(d, "cowork", "topology").update({"observed": dict(OBSERVED)})),
    ("decided_without_ref", lambda d: _fact(d, "cli", "base").pop("decided")),
    ("decided_on_observed", lambda d: _fact(d, "cli", "entrypoints").update({"decided": dict(DECIDED)})),
    ("version_suffix", lambda d: _fact(d, "cli", "entrypoints")["observed"].update({"client_version": "2.1.317-beta"})),
    ("bad_date", lambda d: _fact(d, "cli", "entrypoints")["observed"].update({"date": "2026/11/22"})),
    ("value_type", lambda d: _fact(d, "cowork", "skew_tolerance_s").update({"value": "5"})),
    ("value_enum", lambda d: _fact(d, "cowork", "file_view").update({"value": "both"})),
    ("entry_shape", lambda d: _fact(d, "desktop-code", "entrypoints").update({"value": ["a b"]})),
    ("fact_extra", lambda d: _fact(d, "cowork", "vm_os").update({"source": "x"})),
    ("cli_provisional", lambda d: _fact(d, "cli", "provisional").update({"value": True})),
    ("cowork_dynamic", lambda d: _fact(d, "cowork", "dynamic").update({"value": "allowed"})),
    ("cowork_base", lambda d: _fact(d, "cowork", "base").update({"value": "home"})),
    ("desktop_base", lambda d: _fact(d, "desktop-code", "base").update({"value": "work"})),
    ("entry_overlap", lambda d: set_fact(d, "desktop-code", "entrypoints", ["cli"])),
    ("entry_and_unattended", lambda d: set_fact(set_fact(d, "cowork", "entrypoints", ["x-task"]), "cowork", "unattended_entrypoints", ["x-task"])),
    ("entry_duplicate", lambda d: set_fact(d, "cowork", "entrypoints", ["x-task", "x-task"])),
    ("sources_duplicate", lambda d: set_fact(d, "cowork", "hook_base_sources", ["project_dir", "project_dir"])),
    ("sources_unknown", lambda d: set_fact(d, "cowork", "hook_base_sources", ["home"])),
    ("pattern_regex", lambda d: set_fact(d, "cowork", "vm_plugin_root_pattern", "(")),
    ("remote_missing", lambda d: d["unsupported"].pop("remote_value")),
    ("remote_env_shape", lambda d: d["unsupported"]["remote_env"].update({"value": "claude_code_remote"})),
    ("egress_relay", lambda d: set_fact(d, "cowork", "egress_tls_relay", "relay")),
    # LD-129 の (3): 分かれた形の印は cowork だけの真偽の欄
    ("enabled_missing", lambda d: d["surfaces"]["cowork"].pop("enabled")),
    ("enabled_type", lambda d: _fact(d, "cowork", "enabled").update({"value": "false"})),
    ("enabled_on_cli", lambda d: d["surfaces"]["cli"].update({"enabled": fact(True, "decided")})),
    ("enabled_on_desktop", lambda d: d["surfaces"]["desktop-code"].update({"enabled": fact(True, "decided")})),
)


class ProfileShape(unittest.TestCase):
    def test_fixture_parses(self):
        self.assertEqual(surface.profile_errors(profiles_fixture()), [])
        p = surface.parse_profiles(profiles_fixture())
        self.assertEqual(p.entrypoints("cli"), ("cli", "sdk-cli"))
        self.assertEqual(p.unattended("cli"), ())
        self.assertIsNone(p.fact("cli", "file_view"))
        self.assertIsNone(p.value("chat", "base"))
        self.assertEqual(p.value("cowork", "read_retry_ms"), 2000)
        self.assertEqual(p.unsupported("remote_env"), "CLAUDE_CODE_REMOTE")
        self.assertEqual(surface.remote_env_name(p), "CLAUDE_CODE_REMOTE")
        self.assertEqual(p.observed_versions("cli"), {"2.1.317"})
        self.assertEqual(p.observed_versions("cowork"), set())
        assumed = p.assumed()
        self.assertIn("surfaces.cowork.entrypoints", assumed)
        self.assertIn("unsupported.remote_value", assumed)
        self.assertNotIn("surfaces.cli.entrypoints", assumed)
        self.assertNotIn("surfaces.cowork.dynamic", assumed)
        self.assertEqual(len(p.facts()), 5 + 6 + 14 + 2)
        # LD-129 の (2)(3): 端末のシェルで通す入口の値・分かれた形の印
        self.assertEqual(p.host_entrypoints(), ("cli", "sdk-cli"))
        self.assertFalse(p.split_enabled())
        self.assertEqual(profiles(("desktop-code", "entrypoints", ["desk-int"])).host_entrypoints(), ("cli", "sdk-cli", "desk-int"))
        self.assertTrue(profiles(("cowork", "enabled", True, "decided")).split_enabled())

    def test_release_assumed_skips_cowork_while_disabled(self):
        # LD-129 の (3)(6): cowork の enabled が偽の間は、cowork の欄（enabled を除く）を公開の関門で数えない
        p = profiles(("cowork", "enabled", False, "assumed"))
        released = p.release_assumed()
        self.assertIn("surfaces.cowork.enabled", released)
        self.assertIn("unsupported.remote_value", released)
        self.assertIn("surfaces.desktop-code.entrypoints", released)
        self.assertEqual([where for where in released if where.startswith("surfaces.cowork.")], ["surfaces.cowork.enabled"])
        # 真にすると、cowork の assumed の欄も全部数える
        on = profiles(("cowork", "enabled", True, "decided"))
        self.assertEqual(on.release_assumed(), on.assumed())
        self.assertIn("surfaces.cowork.topology", on.release_assumed())

    def test_bash_form_of_enabled(self):
        # bb.sh が読む文字の形（BASH_ENABLED_RE）と、python の同じ意味の形（PY_ENABLED_RE）。最初に当たった所を読む
        rows = (
            ('"cowork": {"enabled": {"value": false, "status": "decided"}', "false"),
            ('"cowork": {\n      "enabled": {"value": true, "status": "decided"}', "true"),
            ('"cowork":{"enabled":{"value":true,"status":"decided"}', "true"),
            ('"cowork": {"entrypoints": {"value": []}, "enabled": {"value": true, "status": "decided"}', None),
            ('"cowork": {"enabled": {"status": "decided", "value": true}', None),
            ('"cowork": {"enabled": {"value": "true", "status": "decided"}', None),
        )
        for text, expect in rows:
            with self.subTest(text=text):
                match = surface.PY_ENABLED_RE.search(text)
                self.assertEqual(match.group(1) if match else None, expect)
        self.assertEqual(surface.PY_ENABLED_RE.pattern, surface.BASH_ENABLED_RE.replace("[[:space:]]", BACKSLASH + "s"))

    def test_mutations_are_refused(self):
        for name, change in PROFILE_MUTATIONS:
            with self.subTest(mutation=name):
                data = profiles_fixture()
                change(data)
                self.assertTrue(surface.profile_errors(data))
                with self.assertRaises(surface.SurfaceError):
                    surface.parse_profiles(data)

    def test_observed_entrypoints_are_accepted(self):
        p = profiles(("cowork", "entrypoints", ["x-task"]), ("desktop-code", "unattended_entrypoints", ["x-sched"]))
        self.assertEqual(p.entrypoints("cowork"), ("x-task",))
        self.assertEqual(p.unattended("desktop-code"), ("x-sched",))
        self.assertEqual(p.observed_versions("cowork"), {"2.1.317"})
        self.assertNotIn("surfaces.cowork.entrypoints", p.assumed())


class RealAllowlist(unittest.TestCase):
    """許可名の /2。今の CLI の名前と挙動（guard.py の定数・guard.sh の道具の名前・dispatch の表）を変えない"""

    def setUp(self):
        self.data = allowlist_data()
        self.table = surface.parse_allowlist(self.data)

    def test_schema_and_command_tools(self):
        self.assertEqual(self.data["schema"], "bb.window-allowlist/2")
        self.assertEqual(self.table.names_on("host"), ("Bash", "PowerShell"))
        self.assertEqual(self.table.names_on("vm"), ("mcp__workspace__bash",))
        self.assertEqual(set(self.table.names_on("host")), set(guard.COMMAND_TOOLS))
        self.assertEqual(self.table.input_keys("Bash"), frozenset(("command", "description", "timeout")))
        self.assertEqual(self.table.input_keys("Edit"), frozenset())
        self.assertEqual(self.table.input_field("Bash", "timeout"), "timeout")
        self.assertEqual(self.table.input_field("Bash", "background"), "run_in_background")
        self.assertIsNone(self.table.input_field("Edit", "command"))
        # どの道具も command の欄を鍵の一覧に持つ（PowerShell と mcp__workspace__bash の印・鍵の一覧・入力の欄は観測で変わるので、
        # test_core_surface_profiles.py の ObservationState で確かめる。LD-128 の (6)）
        for tool in self.table.command_tools:
            with self.subTest(tool=tool):
                self.assertIn(self.table.input_field(tool, "command"), self.table.input_keys(tool))
        statuses = dict((where, status) for where, status, _spec in self.table.tool_status())
        self.assertEqual(statuses["command_tools.Bash"], "observed")

    def test_effective_conditional_keeps_cli(self):
        # 錨の無いセッションの有効な表は今の conditional と同じ（guard.py の CONDITIONAL_RULES とも同じ）
        host = self.table.effective_conditional("host")
        self.assertEqual(host, self.data["conditional"])
        self.assertEqual(host, guard.CONDITIONAL_RULES)
        vm = self.table.effective_conditional("vm")
        self.assertEqual(vm.get("mcp__workspace__bash"), "bb_forms")
        self.assertNotIn("Bash", vm)
        self.assertNotIn("PowerShell", vm)
        for name in ("Write", "Agent", "Skill", "AskUserQuestion"):
            with self.subTest(name=name):
                self.assertEqual(vm[name], host[name])
        self.assertIsNone(self.table.side_of("Read"))
        # 今の guard.py の許可名（錨の無いセッション）は、有効な表で作る許可名と同じ
        allow = guard.Allowlist(self.data)
        self.assertEqual(allow.names, frozenset(self.data["fast_path"] + self.data["progress_tools"]) | frozenset(host))
        self.assertNotIn("mcp__workspace__bash", allow.names)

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
        # guard.sh の bash の段のシェルの道具の名前（GUARD_RE_CMD_HEAD の選択肢）は、host の名前を全部含み、表の外の名前を含まない
        # （O2 が vm の名前を足しても成り立つ。12 の 3.3.1 の「guard.sh の定数は表と同じ値を持ち、試験で一致を確かめる」）
        with open(os.path.join(_SCRIPTS, "hooks", "guard.sh"), "r", encoding="utf-8") as handle:
            text = handle.read()
        match = re.search(r"^GUARD_RE_CMD_HEAD='[^']*?\"tool_name\"[^']*?\"\(([A-Za-z0-9_|]+)\)\"", text, re.M)
        self.assertIsNotNone(match)
        names = set(match.group(1).split("|"))
        self.assertTrue(set(self.table.names_on("host")) <= names)
        self.assertTrue(names <= set(self.table.command_tools))

    def test_guard_spec_parity(self):
        # guard.py は許可名の /2 の形（surface.ALLOWLIST_SPEC）で読み、/2 の表を持つ
        self.assertIs(guard.ALLOWLIST, surface.ALLOWLIST_SPEC)
        allow = guard.Allowlist(self.data)
        self.assertIsInstance(allow.table, surface.AllowTable)
        self.assertEqual(allow.table.names_on("vm"), ("mcp__workspace__bash",))
        # /2 の欄の規則に外れた許可名は、guard.py でも AllowlistError（読めない許可名として扱う）
        data = allowlist_data()
        data["conditional"]["mcp__workspace__bash"] = "bb_forms"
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


def _no_host(data):
    # 端末のシェルを全部 vm にし、conditional からも外す（host の名前が 1 つも無い）
    for name in ("Bash", "PowerShell"):
        _tool(data, name)["side"] = "vm"
        data["conditional"].pop(name)


ALLOW_MUTATIONS = (
    ("schema_v1", lambda d: d.update({"schema": "bb.window-allowlist/1"})),
    ("missing_check_form", lambda d: d.pop("check_form")),
    ("vm_in_conditional", lambda d: d["conditional"].update({"mcp__workspace__bash": "bb_forms"})),
    ("host_not_in_conditional", lambda d: d["conditional"].pop("PowerShell")),
    ("host_wrong_rule", lambda d: d["conditional"].update({"Bash": "write_areas"})),
    ("no_host", lambda d: _no_host(d)),
    ("forbidden_env", lambda d: _tool(d, "mcp__workspace__bash")["input_keys"].append("env")),
    ("forbidden_cwd", lambda d: _tool(d, "Bash")["input_keys"].append("cwd")),
    ("forbidden_sandbox", lambda d: _tool(d, "Bash")["input_keys"].append("dangerouslyDisableSandbox")),
    ("duplicate_key", lambda d: _tool(d, "PowerShell")["input_keys"].append("command")),
    ("command_not_in_keys", lambda d: _tool(d, "PowerShell")["input"].update({"command": "script"})),
    ("timeout_not_in_keys", lambda d: _tool(d, "PowerShell")["input"].update({"timeout": "timeout"})),
    ("observed_missing", lambda d: _observed_without_ref(d)),
    ("observed_on_assumed", lambda d: _observed_on_assumed(d)),
    ("decided_status", lambda d: _tool(d, "PowerShell").update({"status": "decided"})),
    ("side_unknown", lambda d: _tool(d, "PowerShell").update({"side": "remote"})),
    ("tool_in_fast_path", lambda d: d["fast_path"].append("mcp__workspace__bash")),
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


SPLIT_ON = ("cowork", "enabled", True, "decided")


class Decide(unittest.TestCase):
    """12 の 3.1.2 の表（13-desktop-contracts の 3 章の 10 行）と、LD-129 の (2)(3) の対応の外の面（entrypoint・disabled）。
    仮想マシンのシェルの行（8〜10）は、分かれた形を有効にした表（cowork の enabled が真。0.2.0 のための試験）で確かめる"""

    def setUp(self):
        self.table = surface.parse_allowlist(allowlist_data())
        self.plain = profiles()
        self.split = profiles(SPLIT_ON)
        self.observed = profiles(
            ("desktop-code", "entrypoints", ["desk-int"]),
            ("desktop-code", "unattended_entrypoints", ["desk-sched"]),
            ("cowork", "entrypoints", ["cowork-int"]),
            ("cowork", "unattended_entrypoints", ["cowork-sched"]),
            SPLIT_ON,
        )

    def decide(self, profiles=None, record_ok=True, tool_name="Bash", entrypoint="cli", base_kind="home", split_ok=None, seen=1, table=True):
        return surface.decide(self.plain if profiles is None else profiles, self.table if table else None, record_ok, tool_name, entrypoint,
                              base_kind, split_ok=split_ok, seen=seen)

    def check(self, result, name, provisional, reason, topology=None):
        self.assertEqual((result["name"], result["provisional"], result["reason"]), (name, provisional, reason))
        if topology is not None:
            self.assertEqual(result["topology"], topology)
        self.assertEqual(schema.validate(result, schema.SURFACE_RECORD), [])

    def test_rows(self):
        o = self.observed
        s = self.split
        vm = "mcp__workspace__bash"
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
            ("r5_host_work", dict(base_kind="work"), ("unknown", False, "side_base")),
            ("r6_desktop", dict(profiles=o, entrypoint="desk-int"), ("desktop-code", True, "host_desktop")),
            # LD-129 の (2): entrypoints に無い値は止める（人のいない動かし方の値・観測していない値・cowork の値・形の違う値・無い値）。
            # 今までは cli として通していた
            ("r6_desktop_unattended", dict(profiles=o, entrypoint="desk-sched"), ("unknown", False, "entrypoint")),
            ("r6_desktop_unobserved", dict(entrypoint="desk-int"), ("unknown", False, "entrypoint")),
            ("r7_cli", dict(), ("cli", False, "host_cli")),
            ("r7_sdk", dict(entrypoint="sdk-cli"), ("cli", False, "host_cli")),
            ("r7_cowork_value_on_host", dict(profiles=o, entrypoint="cowork-int"), ("unknown", False, "entrypoint")),
            ("r7_missing_entry", dict(entrypoint=None), ("unknown", False, "entrypoint")),
            ("r7_unknown_entry", dict(entrypoint="claude-vscode"), ("unknown", False, "entrypoint")),
            ("r7_case", dict(entrypoint="CLI"), ("unknown", False, "entrypoint")),
            ("r7_bad_shape", dict(entrypoint="cli "), ("unknown", False, "entrypoint")),
            ("r7_legacy_record", dict(tool_name=None), ("cli", False, "host_cli")),
            # hook_entrypoint の無い古い形の canary の記録（tool_name も無い）は止める
            ("r7_legacy_record_no_entry", dict(tool_name=None, entrypoint=None), ("unknown", False, "entrypoint")),
            ("r7_powershell", dict(tool_name="PowerShell"), ("cli", False, "host_cli")),
            # LD-129 の (3): 分かれた形を使わない表（0.1.0 の実物と同じ）では、仮想マシンのシェルは基点と照合より前に止める
            ("r8_vm_disabled", dict(tool_name=vm, base_kind="work", split_ok=True, entrypoint="cowork-int"), ("unknown", False, "disabled")),
            ("r8_vm_disabled_home", dict(tool_name=vm, split_ok=True), ("unknown", False, "disabled")),
            ("r8_vm_disabled_no_split", dict(tool_name=vm, base_kind="work"), ("unknown", False, "disabled")),
            ("r8_vm_home", dict(profiles=s, tool_name=vm, split_ok=True), ("unknown", False, "side_base")),
            ("r9_vm_split_fail", dict(profiles=s, tool_name=vm, base_kind="work", split_ok=False), ("unknown", False, "split_check")),
            ("r9_vm_split_none", dict(profiles=s, tool_name=vm, base_kind="work"), ("unknown", False, "split_check")),
            ("r10_cowork_unobserved", dict(profiles=s, tool_name=vm, base_kind="work", split_ok=True, entrypoint="cowork-int"), ("cowork", False, "vm_cowork")),
            ("r10_cowork_observed", dict(profiles=o, tool_name=vm, base_kind="work", split_ok=True, entrypoint="cowork-int"),
             ("cowork", True, "vm_cowork")),
            ("r10_cowork_unattended", dict(profiles=o, tool_name=vm, base_kind="work", split_ok=True, entrypoint="cowork-sched"),
             ("cowork", False, "vm_cowork")),
            ("r10_cowork_cli_value", dict(profiles=o, tool_name=vm, base_kind="work", split_ok=True, entrypoint="cli"), ("cowork", False, "vm_cowork")),
            ("r10_cowork_bad_entry", dict(profiles=o, tool_name=vm, base_kind="work", split_ok=True, entrypoint="cowork int"),
             ("cowork", False, "vm_cowork")),
        )
        for row_id, kwargs, expect in rows:
            with self.subTest(row=row_id):
                result = self.decide(**kwargs)
                self.check(result, *expect)
                # 対応の外の面（B03 が SURFACE_UNSUPPORTED で止める）は entrypoint と disabled の行だけ
                self.assertEqual(surface.is_unsupported(result), expect[2] in ("entrypoint", "disabled"))
        self.check(surface.decide(None, self.table, True, "Bash", "cli", "home"), "unknown", False, "profiles")
        self.assertEqual(surface.UNSUPPORTED_REASONS, ("entrypoint", "disabled"))
        self.assertTrue(set(surface.UNSUPPORTED_REASONS) < set(schema.SURFACE_REASONS))
        for value in (None, {}, "unknown", {"name": "cli", "reason": "entrypoint"}, {"name": "unknown", "reason": "tool"}):
            with self.subTest(not_unsupported=value):
                self.assertFalse(surface.is_unsupported(value))

    def test_host_entrypoints_are_the_only_ones_passed(self):
        # LD-129 の (2): 端末のシェルで面が決まるのは、host_entrypoints の値だけ（ほかは全部 entrypoint で止まる）
        o = self.observed
        for value in o.host_entrypoints():
            with self.subTest(value=value):
                self.assertIn(self.decide(profiles=o, entrypoint=value)["name"], ("cli", "desktop-code"))
        for value in ("cowork-int", "cowork-sched", "desk-sched", "sdk-ts", "claude-desktop", "remote", "x"):
            with self.subTest(stopped=value):
                self.assertEqual(self.decide(profiles=o, entrypoint=value)["reason"], "entrypoint")

    def test_fields(self):
        result = self.decide(profiles=self.observed, tool_name="mcp__workspace__bash", base_kind="work", split_ok=True, entrypoint="cowork-int")
        self.assertEqual((result["base"], result["topology"], result["side"], result["entrypoint"]), ("work", "split", "vm", "cowork-int"))
        result = self.decide()
        self.assertEqual((result["base"], result["topology"], result["side"], result["entrypoint"]), ("home", "same", "host", "cli"))
        # 形に合わない入口の値は記録しない（None）
        self.assertIsNone(self.decide(entrypoint="a" * 65)["entrypoint"])
        # 想定外の基点の種類は unknown（記録の base は home にそろえる）
        result = self.decide(base_kind="cloud")
        self.check(result, "unknown", False, "side_base")
        self.assertEqual(result["base"], "home")

    def test_provisional_follows_table(self):
        # 面として確認中を許すかは面の表の provisional の値（決定の値）に従う
        p = profiles(("desktop-code", "entrypoints", ["desk-int"]), ("desktop-code", "provisional", False, "decided"),
                     ("cowork", "entrypoints", ["cowork-int"]), ("cowork", "provisional", False, "decided"), SPLIT_ON)
        self.check(self.decide(profiles=p, entrypoint="desk-int"), "desktop-code", False, "host_desktop")
        self.check(self.decide(profiles=p, tool_name="mcp__workspace__bash", base_kind="work", split_ok=True, entrypoint="cowork-int"),
                   "cowork", False, "vm_cowork")


class Gates(unittest.TestCase):
    def setUp(self):
        self.plain = profiles()

    def test_dynamic_allowed(self):
        p = self.plain
        self.assertTrue(surface.dynamic_allowed(p, "cli", "home"))
        self.assertTrue(surface.dynamic_allowed(p, "desktop-code", "home"))
        self.assertTrue(surface.dynamic_allowed(p, "unknown", "home"))
        # Cowork（面が cowork か基点が work）は送信 0（U12）。unknown でも基点が work なら止める
        self.assertFalse(surface.dynamic_allowed(p, "cowork", "work"))
        self.assertFalse(surface.dynamic_allowed(p, "unknown", "work"))
        self.assertFalse(surface.dynamic_allowed(p, "cli", "work"))
        self.assertFalse(surface.dynamic_allowed(None, "cli", "home"))

    def test_customer_lookup(self):
        p = self.plain
        self.assertTrue(surface.customer_lookup_allowed(p, "cli", "home"))
        self.assertTrue(surface.customer_lookup_allowed(p, "unknown", "home"))
        self.assertFalse(surface.customer_lookup_allowed(p, "cowork", "work"))
        self.assertFalse(surface.customer_lookup_allowed(p, "unknown", "work"))
        self.assertFalse(surface.customer_lookup_allowed(None, "cli", "home"))
        # none と観測されたときだけ照会する。none でも assumed・relay と観測なら照会しない（L5）
        self.assertTrue(surface.customer_lookup_allowed(profiles(("cowork", "egress_tls_relay", "none")), "cowork", "work"))
        self.assertFalse(surface.customer_lookup_allowed(profiles(("cowork", "egress_tls_relay", "none", "assumed")), "cowork", "work"))
        # relay の面の表は読み込みで止まる（invariants。下の test_relay_is_refused_on_read）。形の確かめを経ない表でも照会しない
        relay = set_fact(profiles_fixture(), "cowork", "egress_tls_relay", "relay")
        self.assertFalse(surface.customer_lookup_allowed(surface.Profiles(relay), "cowork", "work"))

    def test_relay_is_refused_on_read(self):
        # LD-128 の (5) の L-4・N-3: 中継の扱い（自身・自社の承認の問の文に中継を出す）を実装するまで、relay の面の表は
        # lint を回さずに置いても、読み込みが SurfaceError で止まる（observed でも assumed でも）
        for status in ("observed", "assumed"):
            with self.subTest(status=status):
                data = set_fact(profiles_fixture(), "cowork", "egress_tls_relay", "relay", status)
                self.assertTrue(any("egress_tls_relay" in error for error in surface.invariants(data)))
                self.assertTrue(surface.profile_errors(data))
                with self.assertRaises(surface.SurfaceError):
                    surface.parse_profiles(data)
        # none と unknown は読める（印によらない）
        for value, status in (("none", "observed"), ("none", "assumed"), ("unknown", "assumed"), ("unknown", "observed")):
            with self.subTest(value=value, status=status):
                p = surface.parse_profiles(set_fact(profiles_fixture(), "cowork", "egress_tls_relay", value, status))
                self.assertEqual(p.value("cowork", "egress_tls_relay"), value)
        self.assertEqual(surface.EGRESS_ALLOWED, ("none", "unknown"))
        self.assertTrue(set(surface.EGRESS_ALLOWED) < set(surface.EGRESS_VALUES))

    def test_is_remote(self):
        for value, expect in (("true", True), (" TRUE ", True), ("True", True), ("false", False), ("1", False), ("", False), (None, False)):
            with self.subTest(value=value):
                self.assertEqual(surface.is_remote(value, self.plain), expect)
                self.assertEqual(surface.is_remote(value), expect)
        self.assertEqual(surface.remote_env_name(), "CLAUDE_CODE_REMOTE")


class Helpers(unittest.TestCase):
    def test_os_family(self):
        rows = (("win32", "windows"), ("cygwin", "windows"), ("msys", "windows"), ("MINGW64_NT-10.0-26300", "windows"),
                ("MSYS_NT-10.0", "windows"), ("CYGWIN_NT-10.0", "windows"), ("darwin", "darwin"), ("Darwin", "darwin"),
                ("linux", "linux"), ("Linux", "linux"), ("FreeBSD", "other"), ("", "other"), (None, "other"))
        for text, expect in rows:
            with self.subTest(text=text):
                self.assertEqual(surface.os_family(text), expect)
                self.assertIn(surface.os_family(text), schema.OS_FAMILIES)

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
            ("/sessions/s/mnt/.remote-plugins/p/bug-bounty/0.1.0/", "/sessions/s/mnt/.remote-plugins/p/bug-bounty/0.1.0"),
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
        self.assertEqual(surface.clean_version("2.1.330"), "2.1.330")
        for bad in ("2.1", "2.1.330-beta", "v2.1.330", "2.1.330 (Claude Code)", "", None):
            with self.subTest(version=bad):
                self.assertIsNone(surface.clean_version(bad))
        rows = (("2.1.330 (Claude Code)\n", "2.1.330"), ("v2.1.330", "2.1.330"), ("2.1.330", "2.1.330"),
                ("2.1.330-beta.1 (Claude Code)", None), ("claude 2.1.330", None), ("", None), (None, None))
        for text, expect in rows:
            with self.subTest(output=text):
                self.assertEqual(surface.version_from_output(text), expect)

    def test_record_names(self):
        self.assertEqual((surface.ANCHOR_NAME, surface.SPLIT_WINDOW_NAME, surface.CANARY_SEEN_DIR, surface.CANARY_FAIL_NAME,
                          surface.HOOKRUN_DIR, surface.SEALED_SPLIT_DIR),
                         ("split.json", "split-window.json", "canary-seen", "canary.fail", "hookrun", "split"))
        self.assertEqual(surface.CANARY_FAIL_MARKS, ("w_location", "entry_shape", "anchor_write", "digest", "os_shape"))
        self.assertEqual((surface.READ_RETRY_INTERVAL_MS, surface.HOOK_LINE_TTL_S, surface.HOOK_COPY_MAX_BYTES), (200, 60, 16 * 1024 * 1024))
        # 写しを読む上限は端末の正本の上限（guard.HOOK_LOG_MAX_BYTES）と同じ（12 の N8）
        self.assertEqual(surface.HOOK_COPY_MAX_BYTES, guard.HOOK_LOG_MAX_BYTES)


if __name__ == "__main__":
    unittest.main()
