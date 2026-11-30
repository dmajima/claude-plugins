"""面の表の lint の試験（12-desktop-cowork-design の 3.1.3・5.1 の lint の行・13-desktop-contracts の 6 章。
checks/surface_lint.py の check_profiles）。

表の行: 実物の面の表の写しに変異を当てた fixture で、欄ごとの入れ物の形・面ごとの欄・値の形・0.1.0 の不変条件・
remote_env が READ_ALLOWED にあること・cowork の egress_tls_relay が none か unknown だけ（relay は中継の扱いを実装するまで置かない。
LD-128 の (5) の L-4）・cowork の enabled が false で bb.sh の読む文字の形（LD-129 の (3)）を確かめる。ファイルが無い・JSON として
読めない（重複した鍵を含む）ときは違反。
実物: プラグインの面の表で違反 0 件。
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

APPLY_TO_DISTRIBUTION = True


def tree(change=None, raw=None):
    if raw is not None:
        return {surface_lint.PROFILES: raw}
    data = ss.profiles_data()
    if change is not None:
        change(data)
    return {surface_lint.PROFILES: json.dumps(data, ensure_ascii=False)}


def fact(name, field, **update):
    def apply(data):
        data["surfaces"][name][field].update(update)
    return apply


ROWS = (
    ("sp-001", tree(), []),
    ("sp-002", {}, ["surface.profiles"]),
    ("sp-003", tree(raw="{"), ["surface.profiles"]),
    ("sp-004", tree(raw='{"schema": "bb.surface-profiles/1", "schema": "bb.surface-profiles/1"}'), ["surface.profiles"]),
    ("sp-005", tree(lambda d: d["surfaces"].pop("cowork")), ["surface.profiles"]),
    ("sp-006", tree(fact("cowork", "topology", status="guessed")), ["surface.profiles"]),
    ("sp-007", tree(lambda d: d["surfaces"]["cli"]["entrypoints"].pop("observed")), ["surface.profiles"]),
    ("sp-008", tree(fact("cli", "provisional", value=True)), ["surface.profiles"]),
    ("sp-009", tree(fact("cowork", "dynamic", value="allowed")), ["surface.profiles"]),
    ("sp-010", tree(lambda d: ss.set_fact(d, "desktop-code", "entrypoints", ["sdk-cli"])), ["surface.profiles"]),
    ("sp-011", tree(lambda d: d["unsupported"]["remote_env"].update({"value": "BB_REMOTE"})), ["surface.profiles"]),
    ("sp-012", tree(lambda d: ss.set_fact(d, "cowork", "entrypoints", ["x-task"])), []),
    ("sp-013", tree(lambda d: ss.set_fact(d, "cowork", "vm_plugin_root_pattern", "[")), ["surface.profiles"]),
    # LD-128 の (5) の L-4: 中継の扱いを実装するまで relay を置かない（observed でも assumed でも）。none と unknown は置ける
    ("sp-014", tree(lambda d: ss.set_fact(d, "cowork", "egress_tls_relay", "relay")), ["surface.profiles"]),
    ("sp-015", tree(lambda d: ss.set_fact(d, "cowork", "egress_tls_relay", "relay", "assumed")), ["surface.profiles"]),
    ("sp-016", tree(lambda d: ss.set_fact(d, "cowork", "egress_tls_relay", "none")), []),
    ("sp-017", tree(lambda d: ss.set_fact(d, "cowork", "egress_tls_relay", "unknown", "assumed")), []),
    # LD-129 の (3): 0.1.0 は分かれた形を止める（cowork の enabled が true の表は配らない）。bb.sh が読む文字の形（cowork の最初の欄・
    # value が入れ物の最初の鍵）でない表も違反（bash の段が読めずに止める側に倒れるが、JSON の値と食い違う）
    ("sp-018", tree(lambda d: ss.set_fact(d, "cowork", "enabled", True, "decided")), ["surface.profiles"]),
    ("sp-019", tree(lambda d: d["surfaces"]["cowork"].update({"enabled": d["surfaces"]["cowork"].pop("enabled")})), ["surface.profiles"]),
    ("sp-020", tree(lambda d: d["surfaces"]["cowork"].update({"enabled": {"status": "decided", "value": False, "decided": {"ref": "x"}}})),
     ["surface.profiles"]),
    ("sp-021", tree(lambda d: d["surfaces"]["cowork"].pop("enabled")), ["surface.profiles"]),
)


class Profiles(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    found = surface_lint.check_profiles(root)
                    self.assertEqual(sorted(set(ls.rules(found))), sorted(set(expect)), ls.render(found))

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(surface_lint.check_profiles()), "")


if __name__ == "__main__":
    unittest.main()
