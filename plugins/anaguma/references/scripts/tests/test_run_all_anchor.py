"""tests/run_all.py の Windows の錨（start_msys_anchor・stop_msys_anchor）の試験。

Git Bash の /tmp（fstab の usertemp）は、同じ利用者の MSYS の処理がひとつも生きていないときに最初に起きた処理の環境で決まり、
生きている間はほかの MSYS の処理と共有される。錨（run_all.py と同じ環境の bash）が生きている間は、TMP・TEMP を渡さずに
USERPROFILE を一時のフォルダにして起こした bash でも、/tmp がその一時のフォルダにならない（試験が消した後に「could not find /tmp」を
出さない）。錨は標準入力を閉じると終わる。Windows でない・Git Bash が無いときは錨を起こさない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import run_all  # noqa: E402
from core import envpolicy  # noqa: E402


class Anchor(unittest.TestCase):
    def test_not_windows(self):
        # Windows でなければ起こさない（止めるのも何もしない）
        self.assertIsNone(run_all.find_msys_bash(windows=False))
        self.assertIsNone(run_all.start_msys_anchor(windows=False))
        run_all.stop_msys_anchor(None)

    def test_option(self):
        # --no-anchor で起こさない形を選べる（錨の無い形を確かめるとき）
        self.assertTrue(run_all._parse(["--no-anchor"]).no_anchor)
        self.assertFalse(run_all._parse([]).no_anchor)

    @unittest.skipUnless(os.name == "nt", "環境: 錨は Windows の Git Bash だけ")
    def test_anchor_keeps_tmp_away_from_test_homes(self):
        bash = run_all.find_msys_bash()
        if bash is None:
            self.skipTest("環境: Git Bash が無い")
        self.assertNotIn("system32", bash.lower())
        anchor = run_all.start_msys_anchor()
        self.assertIsNotNone(anchor)
        home = os.path.realpath(tempfile.mkdtemp(prefix="bb-anchor-"))
        try:
            self.assertIsNone(anchor.poll())
            env = envpolicy.child_env()
            env["USERPROFILE"] = home
            env["HOME"] = home
            for name in ("TMP", "TEMP"):
                env.pop(name, None)
            done = subprocess.run([bash, "-c", "/usr/bin/cygpath -w /tmp"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr[:300])
            tmp = done.stdout.strip().rstrip("\\")
            self.assertTrue(tmp)
            self.assertNotEqual(os.path.normcase(tmp), os.path.normcase(home))
        finally:
            run_all.stop_msys_anchor(anchor)
            shutil.rmtree(home, ignore_errors=True)
        # 標準入力を閉じると終わる
        self.assertIsNotNone(anchor.returncode)


if __name__ == "__main__":
    unittest.main()
