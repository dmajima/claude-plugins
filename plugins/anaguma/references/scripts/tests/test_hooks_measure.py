"""フックの所要時間を測る道具（hooks/tests/measure_hooks.py）の試験。

道具はフックの設定（plugin.json の hooks が指す adapters/claude-code.json）の各イベントの command（hooks[event][0]["hooks"][0]["command"]）を
Claude Code と同じく bash -c で起こし（command を動かしている bash 自身〔$BASH〕が入口のスクリプトを起こす）、場面ごとの終了コードを確かめながら時間を測る。設定の形や
入口のスクリプト・guard.sh・seal.sh の振る舞いが変わって道具が壊れると、公開の関門で初めて分かるので、ふだんの試験で 1 回ずつ回し、期待の
終了コードと違う回（problems）が無いことと、出力の欄（p50・p95・p99・最大）を確かめる（command から入口と本体までの統合の試験にもなる）。
利用者のホーム側の基点には触れない（道具が一時のホームを作る）。ネットワークは使わない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import subprocess
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402

TOOL = os.path.join(_SCRIPTS, "hooks", "tests", "measure_hooks.py")
# 一段目だけ・ほかのセッションの封印で guard.sh を起こす・期限切れの記録の片づけ・SessionEnd の 2 つの形・startup の知らせ
SCENES = ("pre-none", "pre-other-seal", "pre-expired", "end-sealed", "end-clear", "start-startup")


class MeasureTool(unittest.TestCase):
    def test_one_run_has_no_problems(self):
        done = subprocess.run([sys.executable, "-I", "-B", TOOL, "--runs", "1", "--only", ",".join(SCENES), "--json"], env=envpolicy.child_env(),
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=_TESTS)
        if done.returncode == 1 and "bash が見つかりません" in done.stderr:
            self.skipTest("環境: bash が無い")
        self.assertEqual(done.returncode, 0, done.stderr[:500])
        summary = json.loads(done.stdout)
        self.assertEqual(summary["runs"], 1)
        rows = dict((row["name"], row) for row in summary["results"])
        self.assertEqual(sorted(rows), sorted(SCENES))
        for name in SCENES:
            with self.subTest(scene=name):
                row = rows[name]
                self.assertEqual(row["problems"], [])
                self.assertEqual(row["runs"], 1)
                for key in ("p50_ms", "p95_ms", "p99_ms", "max_ms"):
                    self.assertIsInstance(row[key], float)
                    self.assertGreaterEqual(row[key], 0.0)
                self.assertLessEqual(row["p50_ms"], row["max_ms"])

    def test_text_output_has_the_columns(self):
        # 表の出力は、場面・p50・p95・p99・最大の列（文書の表の条件と値の元）
        done = subprocess.run([sys.executable, "-I", "-B", TOOL, "--runs", "1", "--only", "pre-none"], env=envpolicy.child_env(),
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=300, cwd=_TESTS)
        if done.returncode == 1 and "bash が見つかりません" in done.stderr:
            self.skipTest("環境: bash が無い")
        self.assertEqual(done.returncode, 0, done.stderr[:500])
        lines = done.stdout.split("\n")
        self.assertIn("回数: 1", lines[0])
        header = [line for line in lines if line.startswith("場面")]
        self.assertEqual(len(header), 1)
        self.assertEqual(header[0].split()[1:], ["p50", "ms", "p95", "ms", "p99", "ms", "最大", "ms"])
        self.assertTrue(any(line.startswith("pre-none") for line in lines))


if __name__ == "__main__":
    unittest.main()
