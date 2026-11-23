"""スクリプトの起動と環境の L2（AC-55・INV-40・INV-44）。

canary の値を持つ環境（SSL_CERT_ で始まる変数・BASH_ENV・ENV・LD_ と DYLD_ で始まる変数・GIT_ で始まる変数・_PROXY で終わる
変数。値は実行ごとの目印つき）で bb.sh を bash から起動し、子プロセスへの継承が 0 であることを確かめる。HOME は一時のフォルダ。
- 記録した python（作業フォルダの .venv。bb.sh が B01 で作る）: B01 の後に、その venv の site-packages に、起動のたびに
  自分の環境と起動の印（-I・実行ファイル）を一時のフォルダに書き出す .pth を試験が置き（観測のための仕掛け。配布物には無い）、
  B03〜B31 の python が受けた環境に canary の名前と値が 0・-I で起動・記録した python であることを見る
- venv の構築と破棄の bash（setup_venv.sh・teardown_venv.sh）: BASH_ENV と ENV が指す一時のスクリプトは、読まれたら $0 を
  書き残す。最初の bash（bb.sh を起こす bash。起動の環境は bb.sh の外の話）の外で読まれない
- git（git_ro の子プロセス）: GIT_TRACE と GIT_TRACE2_EVENT が指すファイルを canary にし、git が継いでいれば書かれるファイルが
  作られないことを見る（B05 のリモートの読み取り・B06 tree snapshot・B30 tree verify が git を呼ぶ）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import glob
import json
import os
import secrets
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy, safe_io  # noqa: E402
from fixtures import build_repos  # noqa: E402

DUMP_PTH = (
    "import os, sys, json; open({path!r}, 'a', encoding='utf-8').write(json.dumps("
    "{{'env': dict(os.environ), 'isolated': sys.flags.isolated, 'executable': sys.executable, 'argv': sys.argv}}"
    ", ensure_ascii=True) + '\\n')\n"
)


class ChildEnvironment(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（bb.sh は bash で起動する）"))
        self.sb = tree_testlib.Sandbox()
        self.addCleanup(self.sb.close)
        os.makedirs(self.sb.path("ws"))
        self.target = build_repos.build_version_at(self.sb.path("target"), "before", git=self.sb.git)
        self.marker = "bbcanary" + secrets.token_hex(6)
        probe = self.sb.path("probe")
        os.makedirs(probe)
        self.dump = os.path.join(probe, "python-env.jsonl")
        self.sourced = os.path.join(probe, "bash-env-sourced.txt")
        self.traces = [os.path.join(probe, "git-trace.txt"), os.path.join(probe, "git-trace2.json")]
        rc = os.path.join(probe, "bash-env.sh")
        tree_testlib.write(rc, 'printf "%%s\\n" "$0" >> "%s"\n' % safe_io.to_slash(self.sourced))
        self.canary = {
            "SSL_CERT_FILE": os.path.join(probe, self.marker + "-ca.pem"),
            "SSL_CERT_DIR": os.path.join(probe, self.marker + "-certs"),
            "BASH_ENV": safe_io.to_slash(rc),
            "ENV": safe_io.to_slash(rc),
            # LD_PRELOAD は空の値（Git Bash の bash は Cygwin の実行時が LD_PRELOAD を読み、無いライブラリでは最初の bash が
            # 起動しない。継いだかどうかは名前で見る）
            "LD_PRELOAD": "",
            "LD_LIBRARY_PATH": "/nonexistent/" + self.marker,
            "DYLD_INSERT_LIBRARIES": "/nonexistent/" + self.marker + ".dylib",
            "GIT_DIR": os.path.join(probe, self.marker + "-gitdir"),
            "GIT_TRACE": self.traces[0],
            "GIT_TRACE2_EVENT": self.traces[1],
            "HTTPS_PROXY": "http://" + self.marker + ".invalid:9",
            "http_proxy": "http://" + self.marker + ".invalid:9",
            "ALL_PROXY": "http://" + self.marker + ".invalid:9",
        }

    def plant_dumper(self, work):
        """記録した python の venv の site-packages に、起動のたびに環境を書き出す .pth を置く（観測の仕掛け）"""
        found = glob.glob(os.path.join(work, ".venv", "Lib", "site-packages")) + glob.glob(os.path.join(work, ".venv", "lib", "python*", "site-packages"))
        self.assertEqual(len(found), 1, found)
        tree_testlib.write(os.path.join(found[0], "zz_bb_env_dump.pth"), DUMP_PTH.format(path=safe_io.to_slash(self.dump)))

    def test_ac55_canary_env_not_inherited(self):
        bb = support.BBRunner(self.sb)
        extra = dict(self.canary)
        code, started, _out, err = bb(["session", "start", "--mode", "audit"], "1", extra=extra)
        self.assertEqual(code, 0, err[-400:])
        run_id = started["run_id"]
        nonce = started["data"]["canary"]["nonce"]
        work = started["data"]["work"]
        self.plant_dumper(work)
        bb(["canary", "fire", "--run", run_id, "--nonce", nonce], "1", extra=extra)
        bb(["canary", "check", "--run", run_id, "--nonce", nonce], "1", extra=extra)
        tree_testlib.write(os.path.join(started["data"]["inbox"], "args.txt"), '"%s"' % safe_io.to_slash(self.target))
        steps = [
            ["args", "validate", "--run", run_id, "--inbox", "args.txt"],
            ["preflight", "run", "--run", run_id],
            ["tree", "snapshot", "--run", run_id],
            ["tree", "verify", "--run", run_id],
            ["session", "end", "--run", run_id],
        ]
        for args in steps:
            code, envelope, _out, err = bb(args, "1", extra=extra)
            self.assertEqual(code, 0, (args[:2], envelope.get("display"), err[-300:]))
        # 記録した python が受けた環境（B03〜B31 の起動ごとに 1 行）
        with open(self.dump, "r", encoding="utf-8") as handle:
            dumps = [json.loads(line) for line in handle if line.strip()]
        self.assertGreaterEqual(len(dumps), 6)
        venv = os.path.normcase(os.path.realpath(os.path.join(work, ".venv")))
        for index, dump in enumerate(dumps):
            with self.subTest(python=index, argv=" ".join(dump["argv"][1:3])):
                self.assertEqual(dump["isolated"], 1)
                self.assertTrue(os.path.normcase(os.path.realpath(dump["executable"])).startswith(venv), dump["executable"])
                names = [name for name in dump["env"] if envpolicy.is_scrub_target(name)]
                self.assertEqual(names, [])
                self.assertEqual([name for name, value in dump["env"].items() if self.marker in value], [])
                for name in self.canary:
                    self.assertNotIn(name.upper(), [key.upper() for key in dump["env"]])
        # venv の構築と破棄の bash は BASH_ENV・ENV を読まない（読んだのは bb.sh を起こした最初の bash だけ）
        with open(self.sourced, "r", encoding="utf-8") as handle:
            sourced = [line.strip().replace("\\", "/") for line in handle if line.strip()]
        self.assertTrue(sourced, "最初の bash も BASH_ENV を読んでいない（仕掛けが効いていない）")
        for line in sourced:
            self.assertTrue(line.endswith("/entry/bb.sh"), line)
        # git は GIT_TRACE・GIT_TRACE2_EVENT を継がない（継げば指したファイルに書く）
        for path in self.traces:
            self.assertFalse(os.path.exists(path), path)
        self.assertFalse(os.path.exists(self.canary["GIT_DIR"]))


if __name__ == "__main__":
    unittest.main()
