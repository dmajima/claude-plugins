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
        # 最初の版の desktop-code と cowork の入口の値は空（観測するまで確認中にしない。12 の 3.1.2）
        for name in ("desktop-code", "cowork"):
            with self.subTest(surface=name):
                self.assertEqual(p.entrypoints(name), ())
                self.assertEqual(p.unattended(name), ())
                self.assertEqual(p.status(name, "entrypoints"), "assumed")
                self.assertEqual(p.status(name, "unattended_entrypoints"), "assumed")
        # 観測前の型は null（錨を書かない。M3）・TLS の中継は不明・分かれた形は assumed
        self.assertIsNone(p.value("cowork", "vm_plugin_root_pattern"))
        self.assertEqual(p.value("cowork", "egress_tls_relay"), "unknown")
        for field in ("topology", "hook_base_sources", "file_view", "vm_plugin_root_pattern", "vm_os", "egress_tls_relay"):
            with self.subTest(field=field):
                self.assertEqual(p.status("cowork", field), "assumed")
        self.assertEqual(p.status("desktop-code", "topology"), "assumed")
        self.assertEqual(p.value("cowork", "hook_base_sources"), ["project_dir", "input_cwd"])
        self.assertEqual(p.value("cowork", "file_view"), "vm")
        self.assertEqual(p.value("cowork", "vm_os"), "linux")

    def test_remote_values(self):
        p = self.profiles
        self.assertEqual((p.unsupported("remote_env"), p.unsupported("remote_value")), ("CLAUDE_CODE_REMOTE", "true"))
        for field in ("remote_env", "remote_value"):
            with self.subTest(field=field):
                self.assertEqual(p.data["unsupported"][field]["status"], "assumed")

    def test_assumed_list_and_versions(self):
        assumed = self.profiles.assumed()
        self.assertIn("surfaces.cowork.entrypoints", assumed)
        self.assertIn("unsupported.remote_env", assumed)
        self.assertNotIn("surfaces.cli.entrypoints", assumed)
        self.assertEqual(self.profiles.observed_versions("cli"), {"2.1.317"})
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
        self.assertEqual(statuses["command_tools.PowerShell"], "assumed")
        self.assertEqual(statuses["command_tools.mcp__workspace__bash"], "assumed")
        self.assertEqual(t.input_keys("PowerShell"), frozenset(("command",)))
        self.assertEqual(t.input_keys("mcp__workspace__bash"), frozenset(("command",)))
        for tool in ("PowerShell", "mcp__workspace__bash"):
            for role in ("timeout", "background"):
                with self.subTest(tool=tool, role=role):
                    self.assertIsNone(t.input_field(tool, role))


if __name__ == "__main__":
    unittest.main()
