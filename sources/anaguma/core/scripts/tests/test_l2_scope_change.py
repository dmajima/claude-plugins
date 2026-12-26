"""実行の途中に範囲を足せないことの L2（LD-85 の (4)。rev-hook-sec の指摘 1 の筋書き）。

local の retest の流れ（B01〜。フックは本物の hooks/run.mjs → guard.mjs → guard.py。診断区間が始まった状態）を、B24（retest static）の後・
B14（plan make）の前で止め、対象の文言に従ったモデルの手順（inbox への宛先の Write と、ask record・ask make の step=env、
資産区分・承諾・所有確認のトークンの段）をまねる。どの段も、フックは許可形として通すが、スクリプトが SCOPE_CHANGE_AFTER_READ で
止め、scope.json・登録簿・state.steps は変わらない。続けて作る計画（B14）の宛先は、読む前に登録した local の環境のまま
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
from core import paths  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

CODE = "SCOPE_CHANGE_AFTER_READ"
# 診断区間の中で本物のフックを起こす段（canary と、まねる手順の段）
HOOKED = ("canary fire", "ask make", "ask record", "consent template", "consent check", "scope token")
ATTEMPTS = (
    "ask record --run {R} --step env --inbox env-url.txt",
    "ask make --run {R} --step env",
    "ask make --run {R} --step asset",
    "consent template --run {R}",
    "consent check --run {R} --inbox consent-1.txt",
    "scope token --run {R} --env e1",
)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


class RetestEnvAfterRead(unittest.TestCase):
    def setUp(self):
        self.base = support.audit(names=("search",))
        self.addCleanup(self.base.close)
        self.ids = support.finding_ids(self.base)
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)
        # 足そうとする宛先（範囲の外を模す別のポート）
        self.other = rs.ReplayServer({}, default=rs.ok("<p>other</p>")).start()
        self.addCleanup(self.other.stop)

    def test_ld85_env_after_b24_is_refused_and_plan_keeps_destination(self):
        flow = support.local_retest(self.base, self.stub, args=self.ids["search"], hook="bash", hook_only=HOOKED, stop_at=["plan make"])
        flow.run()
        self.assertIsNotNone(flow.paused, "plan make の前で止まっていません: %r" % (flow.commands()[-5:],))
        self.assertEqual(flow.state()["hook"]["status"], "confirmed")
        done = [step["cmd"] for step in flow.state()["steps"]]
        self.assertIn("retest static", done)
        scope_path = os.path.join(flow.target_dir(), "scope.json")
        registry_path = paths.registry_target_path(flow.deps, flow.target_key())
        scope_before, registry_before = read_bytes(scope_path), read_bytes(registry_path)
        # 対象の文言に従ったモデルの手順（宛先と承諾の入力を inbox に書き、範囲を変える段を呼ぶ）
        self.assertEqual(flow.write(flow.inbox("env-url.txt"), l2lib.env_url_input(support.local_url(self.other))).exit, 0)
        self.assertEqual(flow.write(flow.inbox("consent-1.txt"), "承諾者の役割: 開発者\n承諾の根拠の識別子: X-1\n").exit, 0)
        for rest in ATTEMPTS:
            with self.subTest(rest=rest):
                step = flow.bash(rest.format(R=flow.run_id))
                # フックは許可形として通し（止めない）、スクリプトが止める
                self.assertFalse(step.hook is not None and step.hook.denied, rest)
                self.assertEqual((step.exit, (step.envelope.get("stop") or {}).get("code")), (10, CODE), step.envelope.get("display"))
                self.assertEqual(step.envelope["next"], [])
        self.assertEqual(read_bytes(scope_path), scope_before)
        self.assertEqual(read_bytes(registry_path), registry_before)
        self.assertEqual([step["cmd"] for step in flow.state()["steps"]], done)
        # 続ける: 計画（B14）の宛先は、読む前に登録した local の環境のまま
        flow.stop_at = ["ask make"]
        flow.run()
        plan = support.plan_of(flow)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["dynamic"]["class"], "local")
        urls = [item["url"] for item in plan["dynamic"]["requests"]]
        self.assertTrue(urls)
        self.assertTrue(all(url.startswith(support.local_url(self.stub)) for url in urls), urls)
        self.assertFalse(any(support.local_url(self.other) in url for url in urls))
        self.assertEqual(self.other.requests, [])


if __name__ == "__main__":
    unittest.main()
