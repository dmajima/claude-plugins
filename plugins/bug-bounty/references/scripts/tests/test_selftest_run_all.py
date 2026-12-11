"""tests/run_all.py（selftest〔B34〕の python の段）の L1（AC-39・LD-63）。

skip の分類（資産の欠けは失敗・環境による skip は「未実施」）、1 回の要約、2 つの種を別のプロセスで並列に回す経路、
selftest の封筒の欄（種・各回の所要時間・skip の ID と理由・python と claude の版・スナップショットの版）を確かめる。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import run_all  # noqa: E402
from core import output  # noqa: E402


def _result(names):
    """名前の並び（pass・fail・error・env・missing）の小さな試験を回した unittest の結果（discover に拾われないよう関数の中で作る）"""

    class Sample(unittest.TestCase):
        def test_pass(self):
            pass

        def test_fail(self):
            self.fail("試験の失敗（合成）")

        def test_error(self):
            raise RuntimeError("試験の誤り（合成）")

        def test_env(self):
            self.skipTest("環境: openssl が無い（合成）")

        def test_missing(self):
            self.skipTest("知識資産がまだ無い（合成）")

    suite = unittest.TestSuite([Sample("test_" + name) for name in names])
    return unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)


VERSIONS = ("3.14.4", {"version": "2.1.317", "display": "2.1.317", "status": "ok"}, {"text": "1（2026-11-23・synthetic）"})


class SkipKinds(unittest.TestCase):
    def test_ac39_skip_kinds(self):
        for reason, kind in (
            ("fixed-texts.json がまだ無い", "missing_asset"),
            ("ledger がまだありません", "missing_asset"),
            ("scope がまだない", "missing_asset"),
            ("環境: openssl が無い", "not_run"),
            ("Windows は権限を変えない（4.6）", "not_run"),
            ("フォルダのリンクを作れない環境", "not_run"),
            ("", "not_run"),
            (None, "not_run"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(run_all.skip_kind(reason), kind)
        summary = run_all.summarize(7, _result(["pass", "fail", "error", "env", "missing"]), 1.234)
        self.assertEqual(
            [summary[key] for key in ("seed", "tests", "failures", "errors", "skipped", "not_run", "missing_assets", "seconds")],
            [7, 5, 1, 1, 2, 1, 1, 1.2],
        )
        self.assertEqual(len(summary["failed_ids"]), 2)
        self.assertTrue(summary["not_run_items"][0]["id"].endswith("test_env"))
        self.assertTrue(summary["missing_items"][0]["reason"].startswith("知識資産がまだ無い"))
        self.assertFalse(run_all.run_ok(summary))
        # 環境による未実施だけなら成功（未実施として出す）。資産の欠けだけでも失敗
        self.assertTrue(run_all.run_ok(run_all.summarize(1, _result(["pass", "env"]), 0.1)))
        self.assertFalse(run_all.run_ok(run_all.summarize(1, _result(["pass", "missing"]), 0.1)))
        json.dumps(summary)


class SelftestEnvelope(unittest.TestCase):
    def test_ac39_envelope_fields(self):
        runs = [run_all.summarize(seed, _result(["pass", "env"]), 2.5 + seed) for seed in (5, 6)]
        hooks = run_all._hooks_result("0")
        ok, data, display = run_all.selftest_data(5, runs, hooks, 9.75, VERSIONS)
        self.assertTrue(ok)
        self.assertEqual((data["seed"], data["parallel"], data["seconds"]), (5, True, 9.8))
        self.assertEqual([item["seed"] for item in data["runs"]], [5, 6])
        self.assertEqual([item["seconds"] for item in data["runs"]], [7.5, 8.5])
        self.assertEqual((data["not_run_count"], data["missing_assets_count"], data["failed_count"]), (1, 0, 0))
        self.assertTrue(data["not_run"][0]["id"].endswith("test_env"))
        self.assertTrue(data["not_run"][0]["reason"].startswith("環境: "))
        self.assertEqual((data["python_version"], data["claude_version"], data["snapshot_version"]), VERSIONS[0:1] + ("2.1.317", "1（2026-11-23・synthetic）"))
        self.assertIn("全件成功", display[0])
        self.assertIn("並列", display[0])
        self.assertTrue(any(line.startswith("未実施 1 件") for line in display))
        self.assertTrue(display[-1].startswith("版: python 3.14.4・claude 2.1.317・スナップショット 1（"))
        env = output.envelope("selftest", "r20261123T010203Z-1a2b3c4d", 0 if ok else 1, display=display, data=data)
        line = output.render(env)
        self.assertNotIn("\n", line)
        self.assertEqual(json.loads(line)["data"]["not_run_count"], 1)
        # フックの試験の失敗・未実施、試験の失敗・資産の欠け・別のプロセスの失敗は、どれも失敗あり
        for case in ("hooks_fail", "hooks_missing", "failure", "missing", "worker"):
            with self.subTest(case=case):
                bad_runs = list(runs)
                bad_hooks = hooks
                if case == "hooks_fail":
                    bad_hooks = run_all._hooks_result("1")
                elif case == "hooks_missing":
                    bad_hooks = run_all._hooks_result("missing")
                elif case == "failure":
                    bad_runs[1] = run_all.summarize(6, _result(["pass", "fail"]), 1.0)
                elif case == "missing":
                    bad_runs[1] = run_all.summarize(6, _result(["pass", "missing"]), 1.0)
                else:
                    bad_runs[1] = run_all._worker_failed(6, "時間切れ（試験）", 1.0)
                ok, data, display = run_all.selftest_data(5, bad_runs, bad_hooks, 3.0, VERSIONS)
                self.assertFalse(ok)
                self.assertIn("失敗あり", display[0])
                if case == "worker":
                    self.assertTrue(data["failed"][0].startswith("run_all.worker(seed=6)"))
        # claude の版が読めないときは「版不明」と出し、None を入れる
        ok, data, display = run_all.selftest_data(5, runs, hooks, 3.0, ("3.9.0", {"version": None, "display": "版不明", "status": "not_found"}, None))
        self.assertEqual((data["claude_version"], data["snapshot_version"]), (None, None))
        self.assertIn("claude 版不明", display[-1])

    def test_kept_logs_only_when_failed(self):
        # x20 の infra の L9: 失敗のときだけ、bb.sh が残す試験の出力（作業フォルダの tmp の 2 つ）の場所を表示と data.kept_logs に出す
        kept = "base/.claude/.local/plugins/bug-bounty/work/r20261123T010203Z-1a2b3c4d/tmp"
        runs = [run_all.summarize(seed, _result(["pass"]), 1.0) for seed in (5, 6)]
        ok, data, display = run_all.selftest_data(5, runs, run_all._hooks_result("0"), 2.0, VERSIONS, kept=kept)
        self.assertTrue(ok)
        self.assertIsNone(data["kept_logs"])
        self.assertFalse(any("試験の出力を残しました" in line for line in display))
        expected = [kept + "/test_hooks.out", kept + "/run_all.err"]
        self.assertEqual([kept + "/" + name for name in run_all.KEPT_LOGS], expected)
        for case, hooks_value in (("hooks_fail", "1"), ("hooks_missing", "missing")):
            with self.subTest(case=case):
                ok, data, display = run_all.selftest_data(5, runs, run_all._hooks_result(hooks_value), 2.0, VERSIONS, kept=kept)
                self.assertFalse(ok)
                self.assertEqual(data["kept_logs"], expected)
                lines = [line for line in display if "試験の出力を残しました" in line]
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].endswith(": " + "・".join(expected)), lines[0])
                self.assertTrue(display[-1].startswith("版: "))
        # 場所を求められない（kept が None）ときは出さない
        ok, data, display = run_all.selftest_data(5, runs, run_all._hooks_result("1"), 2.0, VERSIONS)
        self.assertFalse(ok)
        self.assertIsNone(data["kept_logs"])
        self.assertFalse(any("試験の出力を残しました" in line for line in display))
        # bb.sh の bb_selftest が tmp に書く名前と同じ
        with open(os.path.join(os.path.dirname(_TESTS), "entry", "bb.sh"), "r", encoding="utf-8") as handle:
            bb = handle.read()
        for name in run_all.KEPT_LOGS:
            with self.subTest(name=name):
                self.assertIn('"$BB_WORK/tmp/%s"' % name, bb)

    def test_ac39_parallel_workers(self):
        # 2 つの種を別のプロセスで回す経路（試験の無い型で回し、要約と標準エラーのまとめを確かめる）
        err = io.StringIO()
        runs = run_all.run_parallel([11, 12], "test_zz_no_such_file_*.py", err)
        self.assertEqual([item["seed"] for item in runs], [11, 12])
        for item in runs:
            with self.subTest(seed=item["seed"]):
                self.assertTrue(run_all.run_ok(item), item)
                self.assertEqual(item["tests"], 0)
                self.assertIsInstance(item["seconds"], float)
        text = err.getvalue()
        self.assertIn("==== seed 11 ====", text)
        self.assertIn("==== seed 12 ====", text)


if __name__ == "__main__":
    unittest.main()
