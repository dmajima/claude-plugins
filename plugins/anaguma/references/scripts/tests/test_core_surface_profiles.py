# 実物の面の表（references/safety/surface-profiles.json）と許可名の /2 の値と印の試験（12-desktop-cowork-design の 3.1.3・LD-124・
# LD-128 の (6)・LD-129・LD-133・13-desktop-contracts の 1.2・1.3・2.1・6 章）
# - RealProfiles: 観測で変わらない所（形・決定の値・写しに観測の値を入れても読めること・REMOTE の名前の読み取りの許可）
# - ObservationState: 観測で変わる所（今の値と印）。実物の観測の値に依る試験は、このクラスだけに集める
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

import surface_support as ss  # noqa: E402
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
        self.assertEqual([p.value(name, "provisional") for name in surface.SURFACES], [False, True])
        for name in surface.SURFACES:
            with self.subTest(surface=name):
                self.assertEqual(p.status(name, "provisional"), "decided")
                self.assertTrue(p.fact(name, "provisional")["decided"]["ref"])
        self.assertEqual(p.status("cli", "entrypoints"), "observed")
        self.assertEqual(p.entrypoints("cli"), ("cli", "sdk-cli"))
        # LD-133（U20）: Cowork の面は表に無い（入口の値の一覧に無い値と CLAUDE_CODE_REMOTE で止まる）
        self.assertEqual(sorted(ss.profiles_data()["surfaces"]), ["cli", "desktop-code"])
        self.assertIsNone(p.fact("cowork", "entrypoints"))

    def test_remote_name_is_readable(self):
        # B01 が python で読めること（READ_ALLOWED にある名前。名前が観測で変わっても成り立つ）
        self.assertIn(self.profiles.unsupported("remote_env"), envpolicy.READ_ALLOWED)
        self.assertEqual(surface.remote_env_name(self.profiles), self.profiles.unsupported("remote_env"))
        self.assertFalse(surface.is_remote(None, self.profiles))
        self.assertTrue(surface.is_remote(self.profiles.unsupported("remote_value"), self.profiles))

    def test_observed_values_on_a_copy(self):
        p = ss.profiles_with(("desktop-code", "unattended_entrypoints", ["x-sched"]))
        self.assertEqual(p.unattended("desktop-code"), ("x-sched",))
        # 写しを変えても実物の読み込み（キャッシュ）は変わらない
        self.assertEqual(surface.load_profiles().unattended("desktop-code"), ())


class ObservationState(unittest.TestCase):
    """観測で変わる所（LD-124・LD-128 の (6)）。実機の観測の記録で、面の表（surface-profiles.json）と許可名（window-allowlist.json）
    の値を直すコミットでは、このクラスの期待を同じコミットで直す（ほかの試験は実物の観測の値に依らない。手順は 13-desktop-contracts の
    6 章）。assumed は 0 件（test_lint_surface_gate.py の APPLY_TO_DISTRIBUTION は True）"""

    def setUp(self):
        self.profiles = surface.load_profiles()
        self.table = surface.load_allowlist()

    def test_initial_marks(self):
        p = self.profiles
        # LD-129 の (6): Desktop の Code の面（Local のセッション）の入口の値は vchecks/D の観測（2.1.330・2026-11-30）。
        # 人のいない動かし方の入口の値は、一覧に無い値を止める決定（LD-129 の (2)）で観測を待たない
        self.assertEqual(p.entrypoints("desktop-code"), ("claude-desktop",))
        self.assertEqual(p.unattended("desktop-code"), ())
        self.assertEqual(p.status("desktop-code", "entrypoints"), "observed")
        self.assertEqual(p.status("desktop-code", "unattended_entrypoints"), "decided")
        self.assertIn("LD-129", p.fact("desktop-code", "unattended_entrypoints")["decided"]["ref"])
        observed = p.fact("desktop-code", "entrypoints")["observed"]
        self.assertEqual((observed["client_version"], observed["date"]), ("2.1.330", "2026-11-30"))
        self.assertIn("vchecks/D/results.md", observed["ref"])
        self.assertIn("1796015764830235-45557-19829-ups.json", observed["ref"])
        self.assertEqual(p.host_entrypoints(), ("cli", "sdk-cli", "claude-desktop"))

    def test_remote_values(self):
        # LD-129 の (2): 止める向きにだけ使う値なので、観測を公開の前提にしない決定（通すかは入口の値の一覧が決める）
        p = self.profiles
        self.assertEqual((p.unsupported("remote_env"), p.unsupported("remote_value")), ("CLAUDE_CODE_REMOTE", "true"))
        for field in ("remote_env", "remote_value"):
            with self.subTest(field=field):
                self.assertEqual(p.data["unsupported"][field]["status"], "decided")
                self.assertIn("LD-129", p.data["unsupported"][field]["decided"]["ref"])

    def test_no_assumed(self):
        # 公開の関門で数える assumed は 0 件（面の表と許可名の両方）
        self.assertEqual(self.profiles.assumed(), [])
        self.assertEqual([where for where, status, _spec in self.table.tool_status() if status == "assumed"], [])

    def test_tool_statuses_and_keys(self):
        # 許可名の観測で変わる所（PowerShell の印・鍵の一覧・入力の欄。12 の 3.3.1）
        t = self.table
        statuses = dict((where, status) for where, status, _spec in t.tool_status())
        self.assertEqual(statuses["command_tools.Bash"], "observed")
        # PowerShell は CLI の観測（vchecks/A/logs/R13-ps.hook.jsonl・2.1.317・2026-11-30）の鍵だけ。観測していない timeout などは足さない
        self.assertEqual(statuses["command_tools.PowerShell"], "observed")
        observed = t.command_tools["PowerShell"]["observed"]
        self.assertEqual((observed["client_version"], observed["date"]), ("2.1.317", "2026-11-30"))
        self.assertIn("R13-ps.hook.jsonl", observed["ref"])
        self.assertEqual(t.input_keys("PowerShell"), frozenset(("command", "description")))
        for role in ("timeout", "background"):
            with self.subTest(role=role):
                self.assertIsNone(t.input_field("PowerShell", role))
        # LD-133（U20）: Cowork の仮想マシンのシェルは許可名に無い
        self.assertNotIn("command_tools.mcp__workspace__bash", statuses)


if __name__ == "__main__":
    unittest.main()
