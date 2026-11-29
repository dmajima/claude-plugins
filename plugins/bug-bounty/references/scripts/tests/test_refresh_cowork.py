"""点検の取得（B33 `refresh fetch`）の Cowork の案内の L1（12-desktop-cowork-design の 3.7・LD-119 の (2)）。

- Cowork（state.json の surface の面が cowork か基点が work）で取得に失敗した対象があれば、表示の最後に外向きの許可先の案内の
  1 行（intel_net と同じ文）を足す。取得の扱い（未照合・LOOKUP_FAILED）は変えない
- 失敗が無いとき・CLI と Code の面・面の記録の無い実行では足さない（表示は今のまま）
送信の実体は偽物（通信をしない）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import refresh_support as support  # noqa: E402
from core import paths, window  # noqa: E402
from intel import intel_net  # noqa: E402
from refresh import refresh_net, refresh_scan  # noqa: E402

RECORDS = {
    "cowork": {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"},
    "unknown_work": {"name": "unknown", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "split_check"},
    "cli": {"name": "cli", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": "cli", "reason": "host_cli"},
    "desktop": {"name": "desktop-code", "provisional": True, "base": "home", "topology": "same", "side": "host", "entrypoint": "test-desktop-entry", "reason": "host_desktop"},
}


def fetched(web, surface_name, base_kind=False):
    """(終了コード, 封筒)。surface_name は state.json の surface に置く記録（None なら欄を置かない）。base_kind に home・work・
    None を渡すと、起動した venv の場所から求めた基点の種類（paths.base_kind）をその値にする（False なら差し替えない）"""
    home = support.TempHome(http_fetch=web)
    try:
        if surface_name is not None:
            state = window.load_state(home.deps, support.RUN_ID)
            state["surface"] = dict(RECORDS[surface_name])
            window.save_state(home.deps, support.RUN_ID, state)
        cli = os.path.join(paths.scripts_root(), "entry", "cli.py")
        out = io.StringIO()
        argv = ["refresh", "fetch", "--run", support.RUN_ID]
        with contextlib.redirect_stdout(out):
            if base_kind is False:
                code = refresh_net.main(argv, home.deps, argv0=cli)
            else:
                with mock.patch.object(paths, "base_kind", return_value=base_kind):
                    code = refresh_net.main(argv, home.deps, argv0=cli)
        lines = out.getvalue().splitlines()
        return code, json.loads(lines[-1])
    finally:
        home.close()


def real_web():
    docs, errors = refresh_scan.load_documents()
    if errors:
        raise AssertionError("資産を読めない: %r" % errors)
    return support.RealAssetWeb(docs["provenance"])


class CoworkGuidance(unittest.TestCase):
    def test_ld119_failure_on_cowork_adds_guidance(self):
        for name in ("cowork", "unknown_work"):
            with self.subTest(surface=name):
                code, env = fetched(support.FakeWeb(), name)
                self.assertEqual(code, 0)
                self.assertGreater(env["data"]["counts"]["failed"], 0)
                self.assertEqual(env["reasons"], ["LOOKUP_FAILED"])
                self.assertEqual(env["display"][-1], refresh_net.COWORK_EGRESS_LINE)
                self.assertEqual(len(env["display"]), 2)

    def test_ld119_display_unchanged_elsewhere(self):
        # 失敗の無い Cowork と、CLI・Code の面・記録なしは今の 1 行だけ
        cases = [("cowork", real_web), (None, support.FakeWeb), ("cli", support.FakeWeb), ("desktop", support.FakeWeb), (None, real_web)]
        for name, make in cases:
            with self.subTest(surface=name, web=make.__name__):
                code, env = fetched(make(), name)
                self.assertEqual(code, 0)
                self.assertNotIn(refresh_net.COWORK_EGRESS_LINE, env["display"])
                self.assertEqual(len(env["display"]), 1)
                self.assertTrue(env["display"][0].startswith("点検の取得: 対象 "))
                if make is real_web:
                    self.assertEqual((env["data"]["counts"]["failed"], env["reasons"]), (0, []))

    def test_ld119_base_kind_work_without_record(self):
        # 面の記録が無くても、起動した venv の場所から求めた基点の種類が work なら案内を足す（home・None なら足さない）
        code, env = fetched(support.FakeWeb(), None, base_kind="work")
        self.assertEqual((code, env["display"][-1]), (0, refresh_net.COWORK_EGRESS_LINE))
        for kind in ("home", None):
            with self.subTest(kind=kind):
                code, env = fetched(support.FakeWeb(), None, base_kind=kind)
                self.assertEqual((code, len(env["display"])), (0, 1))

    def test_ld119_same_text_as_intel(self):
        self.assertEqual(refresh_net.COWORK_EGRESS_LINE, intel_net.COWORK_EGRESS_LINE)
        self.assertEqual(refresh_net.NO_SURFACE, intel_net.NO_SURFACE)
        self.assertFalse(refresh_net.is_cowork({}))
        self.assertFalse(refresh_net.is_cowork({"surface": None}))
        self.assertFalse(refresh_net.is_cowork({"surface": {"name": "cowork"}}))
        self.assertTrue(refresh_net.is_cowork({"surface": RECORDS["cowork"]}))
        self.assertTrue(refresh_net.is_cowork({"surface": RECORDS["unknown_work"]}))
        self.assertFalse(refresh_net.is_cowork({"surface": RECORDS["cli"]}))


if __name__ == "__main__":
    unittest.main()
