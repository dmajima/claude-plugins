# bb.sh の selftest（B34）が、失敗のときに試験の出力（その実行の作業フォルダの tmp の test_hooks.out・run_all.err）を消さずに
# 残し、成功のときは作業フォルダを片付けること（x20 の infra の L9）
# - プラグインを一時フォルダに写し、写しの tests/run_all.py と hooks/tests/test_hooks.sh を、決まった結果を返す小さな偽物に
#   差し替えて、写しの bb.sh selftest を起動する（本物の試験は回さない。venv の構築と session start・session end は本物）
# - HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて、利用者のホーム側の基点に触れない。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

from core import envpolicy, paths, safe_io  # noqa: E402
from test_entry_bbsh import BASH, bb_text_constant  # noqa: E402

import run_all  # noqa: E402

REL = (".claude", ".local", "plugins", "bug-bounty")
HOOKS_TEXT = "フックの試験の出力（偽物）"
RUN_ALL_TEXT = "run_all の試験の出力（偽物）"
# 偽の run_all.py: 同じフォルダの fake_result.json の {"exit": 終了コード, "line": 封筒の行を出すか} に従い、標準エラーに 1 行を書き、
# line が真なら封筒の形の 1 行を標準出力に出して、その終了コードで終える
FAKE_RUN_ALL = (
    "import sys\n"
    "sys.stdout.reconfigure(encoding='utf-8')\n"
    "sys.stderr.reconfigure(encoding='utf-8')\n"
    "import json\n"
    "import os\n"
    "with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fake_result.json'), 'r', encoding='utf-8') as handle:\n"
    "    want = json.load(handle)\n"
    "sys.stderr.write(%r + '\\n')\n"
    "if want['line']:\n"
    "    run = sys.argv[sys.argv.index('--run') + 1]\n"
    "    sys.stdout.write(json.dumps({'bb': '1', 'cmd': 'selftest', 'run_id': run, 'ok': want['exit'] == 0, 'exit': want['exit']}) + '\\n')\n"
    "sys.exit(want['exit'])\n" % RUN_ALL_TEXT
)
FAKE_HOOKS = "#!/usr/bin/env bash\nprintf '%%s\\n' '%s'\nexit 0\n" % HOOKS_TEXT


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class SelftestKeepsLogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-selftest-"))
        plugin = os.path.join(cls.tmp, "plugin")
        shutil.copytree(paths.plugin_root(), plugin, ignore=shutil.ignore_patterns("__pycache__"))
        scripts = os.path.join(plugin, "references", "scripts")
        cls.bb = os.path.join(scripts, "entry", "bb.sh")
        cls.result = os.path.join(scripts, "tests", "fake_result.json")
        _write(os.path.join(scripts, "tests", "run_all.py"), FAKE_RUN_ALL)
        _write(os.path.join(scripts, "hooks", "tests", "test_hooks.sh"), FAKE_HOOKS)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        name = self._testMethodName
        home = os.path.join(self.tmp, "home-" + name)
        os.makedirs(home)
        self.work_root = os.path.join(home, *REL, "work")
        self.cwd = os.path.join(self.tmp, "cwd-" + name)
        os.makedirs(self.cwd)
        self.env = envpolicy.child_env()
        self.env["HOME"] = safe_io.to_slash(home)
        self.env["USERPROFILE"] = safe_io.to_slash(home)
        self.env.pop("CLAUDE_CODE_REMOTE", None)
        self.env.pop("CLAUDE_PROJECT_DIR", None)
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "cli"

    def selftest(self, exit_code, line=True):
        with open(self.result, "w", encoding="utf-8") as handle:
            json.dump({"exit": exit_code, "line": line}, handle)
        done = subprocess.run([BASH, self.bb, "selftest"], cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=300)
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), 1, "標準出力は封筒 1 行だけ: %r %r" % (lines, done.stderr))
        runs = sorted(os.listdir(self.work_root)) if os.path.isdir(self.work_root) else []
        return done.returncode, json.loads(lines[0]), runs, done.stderr

    def assert_logs_kept(self, runs):
        self.assertEqual(len(runs), 1, runs)
        work = os.path.join(self.work_root, runs[0])
        # venv だけを消し、試験の出力を残す
        self.assertFalse(os.path.exists(os.path.join(work, ".venv")))
        for name, text in zip(run_all.KEPT_LOGS, (HOOKS_TEXT, RUN_ALL_TEXT)):
            with self.subTest(log=name):
                with open(os.path.join(work, "tmp", name), "r", encoding="utf-8") as handle:
                    self.assertIn(text, handle.read())

    def test_failed_selftest_keeps_logs(self):
        code, envelope, runs, stderr = self.selftest(1)
        self.assertEqual((code, envelope["exit"]), (1, 1), stderr)
        self.assert_logs_kept(runs)
        self.assertEqual(envelope["run_id"], runs[0])

    def test_unreadable_result_keeps_logs(self):
        code, envelope, runs, stderr = self.selftest(1, line=False)
        self.assertEqual((code, envelope["display"]), (1, [bb_text_constant("BB_MSG_SELFTEST_NOOUT")]), stderr)
        self.assertIn("tmp/test_hooks.out", envelope["display"][0])
        self.assert_logs_kept(runs)

    def test_passed_selftest_removes_the_work_folder(self):
        code, envelope, runs, stderr = self.selftest(0)
        self.assertEqual((code, envelope["exit"]), (0, 0), stderr)
        self.assertEqual(runs, [])


if __name__ == "__main__":
    unittest.main()
