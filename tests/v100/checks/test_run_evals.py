"""評価例を動かす道具（run_evals.py）の試験。

評価例の中の命令は、受け取った内容である。動かす前に、命令の一覧を人に見せられることを確かめる（guides/eval-guide.md の 10.2 節）。
検体は一時ディレクトリに作り、リポジトリには書かない。

    <仮想環境の python> -I -B tests/v100/checks/test_run_evals.py
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
from pathlib import Path
import subprocess
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[3] / "sources/extension-toolkit/core/scripts/evals/run_evals.py"


class RunEvals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="run evals 検体 ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.output = self.root / "result.json"

    def case(self, name, command, **fields):
        lines = ["---", "runnable: true", "command: |", *("  " + line for line in command.split("\n")), *(f"{key}: {value}" for key, value in fields.items()), "---", "", f"# {name}", ""]
        path = self.root / "evals" / f"case-{name}.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join(lines), encoding="utf-8", newline="\n")

    def run_evals(self, *more):
        done = subprocess.run([sys.executable, "-I", "-B", str(RUNNER), "--target", str(self.root / "evals"), "--output", str(self.output), "--scope-root", str(self.root), *more],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        return done, json.loads(self.output.read_text(encoding="utf-8"))

    def test_list_shows_every_command_and_runs_none(self):
        self.case("01_one", "echo 一つ目 > ran-1\necho 二行目", cwd=".", env="{ DRY_RUN: '1' }")
        self.case("02_two", "echo 二つ目 > ran-2", requires_destructive="true")
        done, result = self.run_evals("--list")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(item["status"], item.get("command")) for item in result["results"]], [("listed", "echo 一つ目 > ran-1\necho 二行目\n"), ("skipped", None)])
        self.assertEqual((result["listed"], result["runnable"], result["passed"]), (1, 0, 0))
        for text in ("| echo 一つ目 > ran-1", "| echo 二行目", "DRY_RUN", str(self.root)):
            self.assertIn(text, done.stdout)
        self.assertEqual(list(self.root.glob("**/ran-*")), [])

        done, result = self.run_evals("--list", "--allow-destructive")
        self.assertEqual([item["status"] for item in result["results"]], ["listed", "listed"])
        self.assertEqual(list(self.root.glob("**/ran-*")), [])

    def test_list_does_not_print_control_or_invisible_characters(self):
        # 端末の表示を消す制御文字や、向きを変える文字で、見せる命令を偽れないこと
        path = self.root / "evals" / "case-01_odd.md"
        path.parent.mkdir()
        path.write_text('---\nrunnable: true\ncommand: "echo a\\e[2K\\u202Eb"\n---\n', encoding="utf-8", newline="\n")
        done, _ = self.run_evals("--list")
        self.assertIn(r"| echo a\u001b[2K\u202eb", done.stdout)
        self.assertNotIn("\x1b", done.stdout)
        self.assertNotIn("\u202e", done.stdout)

    def test_without_list_the_commands_run(self):
        self.case("01_run", "echo 動いた", expect_output_regex="['^動いた$']")
        self.case("02_fail", "exit 3")
        self.case("03_outside", "echo x > ran-outside", cwd="..")
        done, result = self.run_evals()
        self.assertEqual(done.returncode, 1)
        self.assertEqual([item["status"] for item in result["results"]], ["passed", "failed", "failed"])
        self.assertEqual((result["listed"], result["runnable"], result["passed"], result["failed"]), (0, 3, 1, 2))
        self.assertEqual(list(self.root.parent.glob("ran-outside")), [])


if __name__ == "__main__":
    unittest.main()
