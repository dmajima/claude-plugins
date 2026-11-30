"""公開の関門の lint の試験（12-desktop-cowork-design の 3.1.3・LD-124 の (2)・LD-128 の (6)・13-desktop-contracts の 6 章。
checks/surface_lint.py の check_release_gate）。

表の行: 面の表と許可名の assumed の値を 1 件ずつ違反にすること（全部を assumed にした偽物の表で数える。実物の印に依らない）・
全部を observed か decided にした fixture では 0 件・形が違う・読めないときも違反（関門を通さない）。
実物: 観測（vchecks/A・vchecks/D）と LD-129 の決定で、関門で数える assumed が 0 件になったので APPLY_TO_DISTRIBUTION を True に
した（Cowork は 0.1.0 では対応の外で、cowork の enabled が false の間は cowork の欄と side が vm の道具を数えない。LD-129 の (3)(6)）。
ふだんの自己試験も実物に当て、assumed が 1 件でも戻れば test_distribution が落ちる。関門を有効にする前の動かし方（checks/CLAUDE.md の
利用ルール 9・10）:
- 公開の手順: 環境変数 BB_RELEASE_GATE=1 で run_all.py を回す（APPLY_TO_DISTRIBUTION によらず実物に当てる）
- 観測で assumed を 0 件にしたコミット: APPLY_TO_DISTRIBUTION を True にする。assumed が 0 件なのに False のままなら、メタ試験
  （ReleaseGateFlag）が落ちる（関門の有効化の漏れで、assumed が残ったまま公開できる形を塞ぐ。LD-128 の (6)）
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

# 公開の関門を実物に当てるか（観測で assumed が 0 件になったら True にする。LD-124 の (2)。2026-11-30 に 0 件になった）
APPLY_TO_DISTRIBUTION = True
# 公開の手順で関門を実物に当てる環境変数（値が 1 のとき。試験の中だけで読む）
GATE_ENV = "BB_RELEASE_GATE"
GATE_REQUESTED = os.environ.get(GATE_ENV) == "1"


def _set_status(fact, status):
    fact.pop("observed", None)
    fact.pop("decided", None)
    fact["status"] = status
    if status == "observed":
        fact["observed"] = dict(ss.TEST_OBSERVED)
    elif status == "decided":
        fact["decided"] = dict(ss.TEST_DECIDED)


def _profiles_facts(data):
    for name in surface.SURFACES:
        for fact in data["surfaces"][name].values():
            yield fact
    for fact in data["unsupported"].values():
        yield fact


def all_observed_profiles():
    """面の表の assumed の値を、どれも観測の参照つきの observed にした辞書"""
    data = ss.profiles_data()
    for fact in _profiles_facts(data):
        if fact["status"] == "assumed":
            _set_status(fact, "observed")
    return data


def all_observed_allowlist():
    data = ss.allowlist_data()
    for group in ("command_tools", "file_tools"):
        for spec in data[group].values():
            if spec["status"] == "assumed":
                spec["status"] = "observed"
                spec["observed"] = dict(ss.TEST_OBSERVED)
    return data


def all_assumed_profiles(split=True):
    """面の表の全部の値を assumed にした偽物（実物の今の印に依らずに、関門の数えを確かめる）。split が真なら cowork の enabled の
    値を真にする（分かれた形を対応の内として、cowork の欄も数える。LD-129 の (3)(6)）"""
    data = ss.profiles_data()
    for fact in _profiles_facts(data):
        _set_status(fact, "assumed")
    data["surfaces"]["cowork"]["enabled"]["value"] = bool(split)
    return data


def split_observed_profiles():
    """all_observed_profiles の cowork の enabled を真にした表（cowork の欄も関門で数える）"""
    data = all_observed_profiles()
    data["surfaces"]["cowork"]["enabled"]["value"] = True
    return data


def all_assumed_allowlist():
    data = ss.allowlist_data()
    for group in ("command_tools", "file_tools"):
        for spec in data[group].values():
            spec.pop("observed", None)
            spec["status"] = "assumed"
    return data


def tree(profiles=None, allowlist=None, raw_profiles=None):
    files = {
        surface_lint.PROFILES: raw_profiles if raw_profiles is not None else json.dumps(profiles or ss.profiles_data(), ensure_ascii=False),
        surface_lint.ALLOWLIST: json.dumps(allowlist or ss.allowlist_data(), ensure_ascii=False),
    }
    return files


class ReleaseGate(unittest.TestCase):
    def test_all_observed_passes(self):
        with ls.Tree(tree(all_observed_profiles(), all_observed_allowlist())) as root:
            self.assertEqual(ls.render(surface_lint.check_release_gate(root)), "")

    def test_each_assumed_value_is_a_violation(self):
        profiles = all_assumed_profiles()
        allowlist = all_assumed_allowlist()
        self.assertEqual(surface.profile_errors(profiles), [])
        self.assertEqual(surface.allowlist_errors(allowlist), [])
        where = [where for where, _fact in surface.parse_profiles(profiles).facts()]
        where += ["%s.%s" % (group, name) for group in ("command_tools", "file_tools") for name in sorted(allowlist[group])]
        with ls.Tree(tree(profiles, allowlist)) as root:
            found = surface_lint.check_release_gate(root)
        # 全部の値が 1 件ずつ違反になる（面の表の欄・unsupported・command_tools と file_tools の名前ごと）
        self.assertEqual(len(found), len(where))
        self.assertEqual(set(ls.rules(found)), {"surface.gate"})
        self.assertEqual(sorted(item.detail.split(" ")[0] for item in found), sorted(where))
        for item in found:
            with self.subTest(where=item.detail.split(" ")[0]):
                self.assertIn("assumed", item.detail)

    def test_split_disabled_skips_cowork(self):
        # LD-129 の (3)(6): cowork の enabled が偽の間は、cowork の欄（enabled を除く）と side が vm の command_tools を数えない
        profiles = all_assumed_profiles(split=False)
        allowlist = all_assumed_allowlist()
        where = [where for where, _fact in surface.parse_profiles(profiles).facts()
                 if not where.startswith("surfaces.cowork.") or where == "surfaces.cowork.enabled"]
        where += ["%s.%s" % (group, name) for group in ("command_tools", "file_tools") for name in sorted(allowlist[group])
                  if allowlist[group][name].get("side") != "vm"]
        with ls.Tree(tree(profiles, allowlist)) as root:
            found = surface_lint.check_release_gate(root)
        self.assertEqual(sorted(item.detail.split(" ")[0] for item in found), sorted(where))
        self.assertIn("command_tools.Bash", where)
        self.assertNotIn("command_tools.mcp__workspace__bash", where)
        self.assertNotIn("surfaces.cowork.topology", where)

    def test_unreadable_profiles_count_vm_tools(self):
        # 面の表を読めないときは、分かれた形を対応の内として数える（関門を緩めない）
        with ls.Tree(tree(None, all_assumed_allowlist(), raw_profiles="{")) as root:
            found = [item.detail.split(" ")[0] for item in surface_lint.check_release_gate(root)]
        self.assertIn("command_tools.mcp__workspace__bash", found)

    def test_one_assumed_value(self):
        profiles = split_observed_profiles()
        ss.set_fact(profiles, "cowork", "egress_tls_relay", "none", "assumed")
        with ls.Tree(tree(profiles, all_observed_allowlist())) as root:
            found = surface_lint.check_release_gate(root)
        self.assertEqual(len(found), 1)
        self.assertIn("surfaces.cowork.egress_tls_relay", found[0].detail)
        # 同じ値も、cowork の enabled が偽なら数えない（対応の外の面）
        profiles["surfaces"]["cowork"]["enabled"]["value"] = False
        with ls.Tree(tree(profiles, all_observed_allowlist())) as root:
            self.assertEqual(ls.render(surface_lint.check_release_gate(root)), "")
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

    # checks/traceability.py の試験の索引は「if 定数:」の形だけを読むので、定数の枝と環境変数の枝を分ける（定数が True なら索引にも載る）
    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.check_distribution()
    elif GATE_REQUESTED:
        def test_distribution(self):
            self.check_distribution()

    def check_distribution(self):
        self.assertEqual(ls.render(surface_lint.check_release_gate()), "")


class ReleaseGateFlag(unittest.TestCase):
    """メタ試験（LD-128 の (6)）: 実物の assumed が 0 件になったのに APPLY_TO_DISTRIBUTION が False のままなら落とす"""

    def test_flag_follows_the_real_state(self):
        found = surface_lint.check_release_gate()
        if not found:
            self.assertTrue(APPLY_TO_DISTRIBUTION, "面の表と許可名の assumed が 0 件になった。test_lint_surface_gate.py の "
                                                   "APPLY_TO_DISTRIBUTION を True にして、公開の関門を有効にする")
        else:
            # assumed（か形の誤り）が残る間は、関門を有効にした版を公開しない（True のままなら test_distribution が落ちる）
            self.assertEqual(set(ls.rules(found)), {"surface.gate"}, ls.render(found))

    def test_env_name(self):
        # 公開の手順で使う環境変数の名前（13-desktop-contracts の 6 章と同じ）
        self.assertEqual(GATE_ENV, "BB_RELEASE_GATE")


if __name__ == "__main__":
    unittest.main()
