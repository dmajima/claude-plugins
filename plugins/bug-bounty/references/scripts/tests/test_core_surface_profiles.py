# 実物の面の表（references/safety/surface-profiles.json）の値と印の試験（12-desktop-cowork-design の 3.1.3・LD-124・
# 13-desktop-contracts の 1.2・1.3）
# - 観測した値（cli の入口の値）・決定の値（base・provisional・dynamic）・assumed の値（Desktop の面の入口の値・分かれた形の欄・REMOTE）
# - 0.1.0 の最初の値（desktop-code と cowork の入口の値は空・vm_plugin_root_pattern は null・egress_tls_relay は unknown）
# - REMOTE の名前が envpolicy の READ_ALLOWED にあること・実物の表の写しに観測の値を入れても読めること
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
    def setUp(self):
        self.profiles = surface.load_profiles()

    def test_file_exists(self):
        # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)）
        self.assertTrue(os.path.isfile(surface.profiles_path()), "surface-profiles.json がありません（配布物の欠け）")
        self.assertEqual(surface.profile_errors(ss.profiles_data()), [])

    def test_initial_marks(self):
        p = self.profiles
        self.assertEqual(p.entrypoints("cli"), ("cli", "sdk-cli"))
        self.assertEqual(p.status("cli", "entrypoints"), "observed")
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
        self.assertEqual(p.value("cowork", "hook_base_sources"), ["project_dir", "input_cwd"])
        self.assertEqual(p.value("cowork", "file_view"), "vm")
        self.assertEqual(p.value("cowork", "vm_os"), "linux")
        self.assertEqual((p.value("cowork", "skew_tolerance_s"), p.value("cowork", "read_retry_ms")), (5, 2000))
        self.assertEqual(p.unsupported("remote_env"), "CLAUDE_CODE_REMOTE")
        self.assertEqual(p.unsupported("remote_value"), "true")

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

    def test_assumed_list_and_versions(self):
        assumed = self.profiles.assumed()
        self.assertIn("surfaces.cowork.entrypoints", assumed)
        self.assertIn("unsupported.remote_env", assumed)
        self.assertNotIn("surfaces.cli.entrypoints", assumed)
        self.assertEqual(self.profiles.observed_versions("cli"), {"2.1.317"})
        self.assertEqual(self.profiles.observed_versions("cowork"), set())

    def test_remote_name_is_readable(self):
        # B01 が python で読めること（READ_ALLOWED にある名前）
        self.assertIn(self.profiles.unsupported("remote_env"), envpolicy.READ_ALLOWED)
        self.assertEqual(surface.remote_env_name(self.profiles), "CLAUDE_CODE_REMOTE")
        self.assertFalse(surface.is_remote(None, self.profiles))
        self.assertTrue(surface.is_remote("true", self.profiles))

    def test_gates_on_the_real_table(self):
        # 0.1.0 の実物の表では、Cowork は動的確認をせず、顧客の資産の照会もしない（U12・L5）
        p = self.profiles
        self.assertFalse(surface.dynamic_allowed(p, "cowork", "work"))
        self.assertFalse(surface.customer_lookup_allowed(p, "cowork", "work"))
        self.assertTrue(surface.dynamic_allowed(p, "cli", "home"))
        self.assertTrue(surface.customer_lookup_allowed(p, "cli", "home"))

    def test_observed_values_on_a_copy(self):
        p = ss.profiles_with(("cowork", "entrypoints", ["x-task"]), ("desktop-code", "unattended_entrypoints", ["x-sched"]))
        self.assertEqual(p.entrypoints("cowork"), ("x-task",))
        self.assertEqual(p.unattended("desktop-code"), ("x-sched",))
        self.assertNotIn("surfaces.cowork.entrypoints", p.assumed())
        # 写しを変えても実物の読み込み（キャッシュ）は変わらない
        self.assertEqual(surface.load_profiles().entrypoints("cowork"), ())


if __name__ == "__main__":
    unittest.main()
