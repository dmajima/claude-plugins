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

    def test_working_directory_is_not_searched(self):
        # 錨の bash は PATH の絶対の項目だけから bash.exe を探す: 作業ディレクトリ（selftest を打った場所。対象のリポジトリのこともある）・
        # 相対の項目・空の項目と、PATHEXT の bash.bat・bash.cmd は探さない
        work = os.path.realpath(tempfile.mkdtemp(prefix="bb-anchor-cwd-"))
        old = os.getcwd()
        try:
            os.makedirs(os.path.join(work, "rel"))
            for name in ("bash.exe", "bash.bat", "bash.cmd", os.path.join("rel", "bash.exe")):
                with open(os.path.join(work, name), "w", encoding="utf-8") as handle:
                    handle.write("x\n")
            os.chdir(work)
            found = run_all.find_msys_bash(windows=True, path=os.pathsep.join([".", "rel", ""]))
            if found is not None:
                self.assertTrue(os.path.isabs(found))
                self.assertFalse(os.path.normcase(os.path.realpath(found)).startswith(os.path.normcase(work)), found)
        finally:
            os.chdir(old)
            shutil.rmtree(work, ignore_errors=True)

    @unittest.skipUnless(os.name == "nt", "環境: ドライブの綴りの PATH の項目は Windows だけ")
    def test_absolute_folder_needs_bash_exe(self):
        # 絶対の項目でも、bash.exe の無いフォルダ（bash.bat だけ）は飛ばし、bash.exe があればその絶対パスを返す
        folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-anchor-bin-"))
        try:
            with open(os.path.join(folder, "bash.bat"), "w", encoding="utf-8") as handle:
                handle.write("x\n")
            found = run_all.find_msys_bash(windows=True, path=folder)
            self.assertNotEqual(os.path.normcase(os.path.dirname(found or "")), os.path.normcase(folder))
            with open(os.path.join(folder, "bash.exe"), "w", encoding="utf-8") as handle:
                handle.write("x\n")
            self.assertEqual(run_all.find_msys_bash(windows=True, path=folder), os.path.join(folder, "bash.exe"))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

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
