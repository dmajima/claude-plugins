# 実物の面の表（references/safety/surface-profiles.json）と許可名の /2 の値と印の試験（12-desktop-cowork-design の 3.1.3・LD-124・
# LD-128 の (6)・13-desktop-contracts の 1.2・1.3・2.1・6 章）
# - RealProfiles: 観測で変わらない所（形・決定の値・写しに観測の値を入れても読めること・REMOTE の名前の読み取りの許可）
# - ObservationState: 観測で変わる所（今の assumed の値と印）。実物の assumed の値に依る試験は、このクラスだけに集める
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import split_support as ss  # noqa: E402
from core import envpolicy, surface  # noqa: E402


class RealProfiles(unittest.TestCase):
    """観測で変わらない所（面の表の形・決定の値）"""

    def setUp(self):
        self.profiles = surface.load_profiles()

    def test_file_exists(self):
        # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)）
        self.assertTrue(os.path.isfile(surface.profiles_path()), "surface-profiles.json がありません（配布物の欠け）")
        self.assertEqual(surface.profile_errors(ss.profiles_data()), [])

    def test_decided_values(self):
        p = self.profiles
        self.assertEqual([p.value(name, "base") for name in surface.SURFACES], ["home", "home", "work"])
        self.assertEqual([p.value(name, "provisional") for name in surface.SURFACES], [False, True, True])
        self.assertEqual([p.value(name, "dynamic") for name in surface.SURFACES], ["allowed", "allowed", "none"])
        for name in surface.SURFACES:
            for field in ("base", "provisional", "dynamic"):
                with self.subTest(surface=name, field=field):
                    self.assertEqual(p.status(name, field), "decided")
                    self.assertTrue(p.fact(name, field)["decided"]["ref"])
        self.assertEqual((p.value("cowork", "skew_tolerance_s"), p.value("cowork", "read_retry_ms")), (5, 2000))
        self.assertEqual(p.status("cli", "entrypoints"), "observed")
        self.assertEqual(p.entrypoints("cli"), ("cli", "sdk-cli"))
        # LD-129 の (3): 0.1.0 は分かれた形を止める（cowork の enabled は偽の決定。真にするのは 0.2.0 の対応のコミット）
        self.assertIs(p.value("cowork", "enabled"), False)
        self.assertEqual(p.status("cowork", "enabled"), "decided")
        self.assertIn("LD-129", p.fact("cowork", "enabled")["decided"]["ref"])
        self.assertFalse(p.split_enabled())

    def test_remote_name_is_readable(self):
        # B01 が python で読めること（READ_ALLOWED にある名前。名前が観測で変わっても成り立つ）
        self.assertIn(self.profiles.unsupported("remote_env"), envpolicy.READ_ALLOWED)
        self.assertEqual(surface.remote_env_name(self.profiles), self.profiles.unsupported("remote_env"))
        self.assertFalse(surface.is_remote(None, self.profiles))
        self.assertTrue(surface.is_remote(self.profiles.unsupported("remote_value"), self.profiles))

    def test_observed_values_on_a_copy(self):
        p = ss.profiles_with(("cowork", "entrypoints", ["x-task"]), ("desktop-code", "unattended_entrypoints", ["x-sched"]))
        self.assertEqual(p.entrypoints("cowork"), ("x-task",))
        self.assertEqual(p.unattended("desktop-code"), ("x-sched",))
        self.assertNotIn("surfaces.cowork.entrypoints", p.assumed())
        # 写しを変えても実物の読み込み（キャッシュ）は変わらない
        real = ss.profiles_data()["surfaces"]["cowork"]["entrypoints"]["value"]
        self.assertEqual(surface.load_profiles().entrypoints("cowork"), tuple(real))


class ObservationState(unittest.TestCase):
    """観測で変わる所（LD-124・LD-128 の (6)）。実機の観測の記録で、面の表（surface-profiles.json）と許可名（window-allowlist.json）
    の assumed の値を observed に直すコミットでは、このクラスの期待を同じコミットで直す（ほかの試験は実物の assumed の値に依らない。
    手順は 13-desktop-contracts の 6 章）。assumed が 0 件になったら、test_lint_surface_gate.py の APPLY_TO_DISTRIBUTION も
    True にする（ReleaseGateFlag が求める）"""

    def setUp(self):
        self.profiles = surface.load_profiles()
        self.table = surface.load_allowlist()

    def test_initial_marks(self):
        p = self.profiles
        # LD-129 の (6): Desktop の Code の面（Local のセッション）の入口の値と topology は vchecks/D の観測（2.1.330・2026-11-30）。
        # 人のいない動かし方の入口の値は、一覧に無い値を止める決定（LD-129 の (2)）で観測を待たない
        self.assertEqual(p.entrypoints("desktop-code"), ("claude-desktop",))
        self.assertEqual(p.unattended("desktop-code"), ())
        self.assertEqual((p.status("desktop-code", "entrypoints"), p.status("desktop-code", "topology")), ("observed", "observed"))
        self.assertEqual(p.value("desktop-code", "topology"), "same")
        self.assertEqual(p.status("desktop-code", "unattended_entrypoints"), "decided")
        self.assertIn("LD-129", p.fact("desktop-code", "unattended_entrypoints")["decided"]["ref"])
        for field in ("entrypoints", "topology"):
            with self.subTest(observed=field):
                observed = p.fact("desktop-code", field)["observed"]
                self.assertEqual((observed["client_version"], observed["date"]), ("2.1.330", "2026-11-30"))
                self.assertIn("vchecks/D/results.md", observed["ref"])
        self.assertIn("1796015764830235-45557-19829-ups.json", p.fact("desktop-code", "entrypoints")["observed"]["ref"])
        self.assertEqual(p.host_entrypoints(), ("cli", "sdk-cli", "claude-desktop"))
        # cowork の入口の値は空（観測するまで確認中にしない。12 の 3.1.2）。0.1.0 は対応の外で、観測を待つ値のまま
        self.assertEqual((p.entrypoints("cowork"), p.unattended("cowork")), ((), ()))
        for field in ("entrypoints", "unattended_entrypoints"):
            with self.subTest(cowork=field):
                self.assertEqual(p.status("cowork", field), "assumed")
        # 観測前の型は null（錨を書かない。M3）・TLS の中継は不明・分かれた形は assumed
        self.assertIsNone(p.value("cowork", "vm_plugin_root_pattern"))
        self.assertEqual(p.value("cowork", "egress_tls_relay"), "unknown")
        for field in ("topology", "hook_base_sources", "file_view", "vm_plugin_root_pattern", "vm_os", "egress_tls_relay"):
            with self.subTest(field=field):
                self.assertEqual(p.status("cowork", field), "assumed")
        self.assertEqual(p.value("cowork", "hook_base_sources"), ["project_dir", "input_cwd"])
        self.assertEqual(p.value("cowork", "file_view"), "vm")
        self.assertEqual(p.value("cowork", "vm_os"), "linux")

    def test_remote_values(self):
        # LD-129 の (2): 止める向きにだけ使う値なので、観測を公開の前提にしない決定（通すかは入口の値の一覧が決める）
        p = self.profiles
        self.assertEqual((p.unsupported("remote_env"), p.unsupported("remote_value")), ("CLAUDE_CODE_REMOTE", "true"))
        for field in ("remote_env", "remote_value"):
            with self.subTest(field=field):
                self.assertEqual(p.data["unsupported"][field]["status"], "decided")
                self.assertIn("LD-129", p.data["unsupported"][field]["decided"]["ref"])

    def test_assumed_list_and_versions(self):
        assumed = self.profiles.assumed()
        self.assertIn("surfaces.cowork.entrypoints", assumed)
        self.assertNotIn("unsupported.remote_env", assumed)
        self.assertNotIn("surfaces.cli.entrypoints", assumed)
        self.assertNotIn("surfaces.desktop-code.entrypoints", assumed)
        # 公開の関門で数える面の表の assumed は 0 件（cowork は enabled が偽の間は数えない。LD-129 の (3)(6)）
        self.assertEqual(self.profiles.release_assumed(), [])
        self.assertTrue(all(where.startswith("surfaces.cowork.") for where in assumed))
        self.assertEqual(self.profiles.observed_versions("cli"), {"2.1.317"})
        self.assertEqual(self.profiles.observed_versions("desktop-code"), {"2.1.330"})
        self.assertEqual(self.profiles.observed_versions("cowork"), set())

    def test_gates_on_the_real_table(self):
        # 0.1.0 の実物の表では、Cowork は動的確認をせず、顧客の資産の照会もしない（U12・L5。egress_tls_relay が none の observed に
        # なると照会の行が変わる）
        p = self.profiles
        self.assertFalse(surface.dynamic_allowed(p, "cowork", "work"))
        self.assertFalse(surface.customer_lookup_allowed(p, "cowork", "work"))
        self.assertTrue(surface.dynamic_allowed(p, "cli", "home"))
        self.assertTrue(surface.customer_lookup_allowed(p, "cli", "home"))

    def test_tool_statuses_and_keys(self):
        # 許可名の観測で変わる所（PowerShell と mcp__workspace__bash の印・鍵の一覧・入力の欄。12 の 3.3.1）
        t = self.table
        statuses = dict((where, status) for where, status, _spec in t.tool_status())
        self.assertEqual(statuses["command_tools.Bash"], "observed")
        # PowerShell は CLI の観測（vchecks/A/logs/R13-ps.hook.jsonl・2.1.317・2026-11-30）の鍵だけ。観測していない timeout などは足さない
        self.assertEqual(statuses["command_tools.PowerShell"], "observed")
        observed = t.command_tools["PowerShell"]["observed"]
        self.assertEqual((observed["client_version"], observed["date"]), ("2.1.317", "2026-11-30"))
        self.assertIn("R13-ps.hook.jsonl", observed["ref"])
        self.assertEqual(statuses["command_tools.mcp__workspace__bash"], "assumed")
        self.assertEqual(t.input_keys("PowerShell"), frozenset(("command", "description")))
        self.assertEqual(t.input_keys("mcp__workspace__bash"), frozenset(("command",)))
        for tool in ("PowerShell", "mcp__workspace__bash"):
            for role in ("timeout", "background"):
                with self.subTest(tool=tool, role=role):
                    self.assertIsNone(t.input_field(tool, role))


if __name__ == "__main__":
    unittest.main()
