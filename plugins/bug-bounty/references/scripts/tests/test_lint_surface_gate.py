"""公開の関門の lint の試験（12-desktop-cowork-design の 3.1.3・LD-124 の (2)・13-desktop-contracts の 6 章。
checks/surface_lint.py の check_release_gate）。

表の行: 面の表と許可名の assumed の値を 1 件ずつ違反にすること・全部を observed か decided にした fixture では 0 件・
形が違う・読めないときも違反（関門を通さない）。
実物: 0.1.0 の面の表と許可名は実機の観測の前なので assumed を含む。ふだんの自己試験を落とさないよう APPLY_TO_DISTRIBUTION は
False にし、実物に当てるメソッドを作らない（checks/CLAUDE.md の利用ルール 9）。公開の前に、観測で assumed を 0 件にしたコミットで
True にする。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
import split_support as ss  # noqa: E402
from checks import surface_lint  # noqa: E402
from core import surface  # noqa: E402

# 公開の関門を実物に当てるか（観測で assumed が 0 件になったら True にする。LD-124 の (2)）
APPLY_TO_DISTRIBUTION = False


def all_observed_profiles():
    """面の表の assumed の値を、どれも観測の参照つきの observed にした辞書"""
    data = ss.profiles_data()
    for name in surface.SURFACES:
        for field, fact in data["surfaces"][name].items():
            if fact["status"] == "assumed":
                fact["status"] = "observed"
                fact["observed"] = dict(ss.TEST_OBSERVED)
    for fact in data["unsupported"].values():
        if fact["status"] == "assumed":
            fact["status"] = "observed"
            fact["observed"] = dict(ss.TEST_OBSERVED)
    return data


def all_observed_allowlist():
    data = ss.allowlist_data()
    for group in ("command_tools", "file_tools"):
        for spec in data[group].values():
            if spec["status"] == "assumed":
                spec["status"] = "observed"
                spec["observed"] = dict(ss.TEST_OBSERVED)
    return data


def tree(profiles=None, allowlist=None, raw_profiles=None):
    files = {
        surface_lint.PROFILES: raw_profiles if raw_profiles is not None else json.dumps(profiles or ss.profiles_data(), ensure_ascii=False),
        surface_lint.ALLOWLIST: json.dumps(allowlist or ss.allowlist_data(), ensure_ascii=False),
    }
    return files


def assumed_count():
    return len(surface.parse_profiles(ss.profiles_data()).assumed()) + sum(
        1 for _where, status, _spec in surface.parse_allowlist(ss.allowlist_data()).tool_status() if status == "assumed")


class ReleaseGate(unittest.TestCase):
    def test_all_observed_passes(self):
        with ls.Tree(tree(all_observed_profiles(), all_observed_allowlist())) as root:
            self.assertEqual(ls.render(surface_lint.check_release_gate(root)), "")

    def test_each_assumed_value_is_a_violation(self):
        with ls.Tree(tree()) as root:
            found = surface_lint.check_release_gate(root)
        self.assertEqual(len(found), assumed_count())
        self.assertTrue(found)
        self.assertEqual(set(ls.rules(found)), {"surface.gate"})
        details = " ".join(item.detail for item in found)
        for where in ("surfaces.cowork.vm_plugin_root_pattern", "unsupported.remote_env", "command_tools.mcp__workspace__bash",
                      "command_tools.PowerShell"):
            with self.subTest(where=where):
                self.assertIn(where, details)

    def test_one_assumed_value(self):
        profiles = all_observed_profiles()
        ss.set_fact(profiles, "cowork", "egress_tls_relay", "none", "assumed")
        with ls.Tree(tree(profiles, all_observed_allowlist())) as root:
            found = surface_lint.check_release_gate(root)
        self.assertEqual(len(found), 1)
        self.assertIn("surfaces.cowork.egress_tls_relay", found[0].detail)
        allowlist = all_observed_allowlist()
        allowlist["file_tools"]["Write"]["status"] = "assumed"
        allowlist["file_tools"]["Write"].pop("observed")
        with ls.Tree(tree(all_observed_profiles(), allowlist)) as root:
            found = surface_lint.check_release_gate(root)
        self.assertEqual([item.detail.split(" ")[0] for item in found], ["file_tools.Write"])

    def test_broken_files_do_not_pass(self):
        broken = all_observed_profiles()
        broken["surfaces"]["cli"]["entrypoints"].pop("observed")
        rows = (
            ("observed_without_ref", tree(broken, all_observed_allowlist())),
            ("unreadable", tree(None, all_observed_allowlist(), raw_profiles="{")),
            ("allowlist_v1", tree(all_observed_profiles(), dict(all_observed_allowlist(), schema="bb.window-allowlist/1"))),
        )
        for row_id, files in rows:
            with self.subTest(row=row_id):
                with ls.Tree(files) as root:
                    self.assertTrue(surface_lint.check_release_gate(root))

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(surface_lint.check_release_gate()), "")


if __name__ == "__main__":
    unittest.main()
