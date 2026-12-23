# entry/bb.sh の bash の段の安全の試験（LD-89 の (1)(4)(5)・LD-87 の (5)）
# - B32（window close）は、制御面・セッション・nonce・witness・pending のフォルダがリンク（シンボリックリンク・junction）なら、
#   その中を消さずに終了コード 13 で止める。リンク先のファイルは残る。封印（seal.json）は消さない
# - bb.sh は環境を除くより前に、BASH_ENV・ENV・環境の関数・SHELLOPTS・BASHOPTS・PS4 の有無を数え、BB_TOOL_ENV_<文字> の
#   名前で python に渡す（受け継いだ同じ名前は消す）。値は渡さない
# HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて、利用者のホーム側の基点に触れない。ネットワークは使わない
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

from core import envpolicy, jsonio, safe_io, window  # noqa: E402

BB = os.path.join(_SCRIPTS, "entry", "bb.sh")
RUN = "r20261123T010203Z-1a2b3c4d"
OTHER_RUN = "r20261123T010203Z-99999999"
NONCE = "0123456789abcdef0123456789abcdef"
DATA_REL = (".claude", ".local", "plugins", "anaguma")
ENVELOPE_KEYS = ["bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data"]


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


@unittest.skipIf(BASH is None, "bash が見つからない")
class SafetyBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-shs-"))
        self.home = safe_io.to_slash(os.path.join(self.tmp, "home"))
        os.makedirs(self.home)
        self.cwd = os.path.join(self.tmp, "cwd")
        os.makedirs(self.cwd)
        self.base = os.path.join(self.home, *DATA_REL)
        self.control = os.path.join(self.base, "control")
        self.env = envpolicy.child_env()
        self.env["HOME"] = self.home
        self.env["USERPROFILE"] = self.home

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def bb(self, *args, **extra_env):
        env = dict(self.env)
        env.update(extra_env)
        done = subprocess.run(
            [BASH, BB] + list(args),
            cwd=self.cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), 1, "標準出力は封筒 1 行だけ: %r %r" % (lines, done.stderr))
        envelope = json.loads(lines[0])
        self.assertEqual(list(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["exit"], envelope["ok"]), (done.returncode, done.returncode == 0))
        return done.returncode, envelope

    def write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))

    def link_dir(self, target, link):
        """Windows はシンボリックリンクの代わりに junction（権限が要らない）でフォルダのリンクを作る"""
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(target, link)
            return
        os.symlink(target, link, target_is_directory=True)


class CloseLinks(SafetyBase):
    def session(self, name="s1", run=RUN):
        folder = os.path.join(self.control, name)
        self.write(os.path.join(folder, "window.json"), '{"run_id":"%s","schema":"bb.window/1"}\n' % run)
        return folder

    def outside(self, name):
        folder = os.path.join(self.tmp, name)
        self.write(os.path.join(folder, "a.json"), "{}\n")
        return folder

    def test_normal_close_keeps_the_seal(self):
        # LD-87 の (5): B32 は診断区間を終えるが封印は残す
        s1 = self.session()
        for rel in ("nonce/a.json", "witness/b.json", "canary.json", "seal.json", "hook.jsonl"):
            self.write(os.path.join(s1, *rel.split("/")), "{}\n")
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 1}))
        self.assertEqual(sorted(os.listdir(s1)), ["hook.jsonl", "nonce", "seal.json", "witness"])

    def test_linked_nonce_and_witness_are_not_followed(self):
        for sub in ("nonce", "witness"):
            with self.subTest(sub=sub):
                shutil.rmtree(self.control, ignore_errors=True)
                s1 = self.session()
                outside = self.outside("outside-" + sub)
                self.link_dir(outside, os.path.join(s1, sub))
                code, env = self.bb("window", "close", "--run", RUN)
                self.assertEqual(code, 13)
                self.assertIn("リンク", env["display"][0])
                self.assertNotIn("window close", env["display"][0])
                self.assertTrue(os.path.isfile(os.path.join(outside, "a.json")))
                # リンクのあるセッションの中は何も消さない（診断区間の印も残る）
                self.assertTrue(os.path.isfile(os.path.join(s1, "window.json")))

    def test_linked_session_and_control_are_not_followed(self):
        # セッションのフォルダそのものがリンク
        outside = self.outside("outside-session")
        self.write(os.path.join(outside, "window.json"), '{"run_id":"%s"}\n' % RUN)
        self.write(os.path.join(outside, "nonce", "n.json"), "{}\n")
        self.link_dir(outside, os.path.join(self.control, "s1"))
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual(code, 13)
        self.assertEqual(sorted(os.listdir(outside)), ["a.json", "nonce", "window.json"])
        self.assertTrue(os.path.isfile(os.path.join(outside, "nonce", "n.json")))
        # 制御面のフォルダそのものがリンク
        shutil.rmtree(self.base, ignore_errors=True)
        elsewhere = self.outside("outside-control")
        self.write(os.path.join(elsewhere, "s1", "window.json"), '{"run_id":"%s"}\n' % RUN)
        self.link_dir(elsewhere, self.control)
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual(code, 13)
        self.assertTrue(os.path.isfile(os.path.join(elsewhere, "s1", "window.json")))

    def test_link_in_other_session_does_not_matter(self):
        # ほかの実行のセッションのリンクは、この実行の B32 を止めない（その中には触れない）
        s1 = self.session()
        s2 = self.session("s2", OTHER_RUN)
        outside = self.outside("outside-other")
        self.link_dir(outside, os.path.join(s2, "nonce"))
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 1}))
        self.assertFalse(os.path.exists(os.path.join(s1, "window.json")))
        self.assertTrue(os.path.isfile(os.path.join(outside, "a.json")))

    def test_linked_pending_is_not_followed(self):
        self.session()
        outside = self.outside("outside-pending")
        self.write(os.path.join(outside, "x.json"), '{"run_id":"%s"}\n' % RUN)
        self.link_dir(outside, os.path.join(self.base, "pending"))
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual(code, 13)
        self.assertTrue(os.path.isfile(os.path.join(outside, "x.json")))


FAKE_PYTHON = r"""#!/bin/sh
# 偽の python: 受け取った環境の BB_TOOL_ENV_ の名前だけを並べた封筒を 1 行出す（値は出さない）
names=$(env | sed -n 's/^\(BB_TOOL_ENV_[A-Za-z0-9_]*\)=.*/\1/p' | sort | tr '\n' ' ')
printf '{"bb":"1","cmd":"canary check","run_id":null,"ok":true,"exit":0,"stop":null,"reasons":[],"display":[],"next":[],"data":{"names":"%s"}}\n' "$names"
"""


class EntryEnvMarks(SafetyBase):
    def setUp(self):
        SafetyBase.setUp(self)
        work = os.path.join(self.base, "work", RUN)
        fake = os.path.join(self.tmp, "fakebin", "python")
        self.write(fake, FAKE_PYTHON.replace("\r\n", "\n"))
        os.chmod(fake, 0o755)
        cfg = os.path.join(work, ".venv", "pyvenv.cfg")
        self.write(cfg, "home = x\n")
        with open(cfg, "rb") as handle:
            digest = jsonio.sha256_hex(handle.read())
        record = {
            "schema": "bb.venv/1",
            "run_id": RUN,
            "python": safe_io.to_slash(fake),
            "python_realpath": safe_io.to_slash(fake),
            "pyvenv_cfg": safe_io.to_slash(cfg),
            "pyvenv_cfg_sha256": digest,
            "base_executable": None,
            "base_prefix": safe_io.to_slash(sys.base_prefix),
            "python_version": "3.9.0",
            "created_at": "2026-11-23T01:02:03.000Z",
        }
        self.write(os.path.join(work, "venv.json"), jsonio.jsonl_line(record))
        # B01 が書く実行の状態（対象の決まる前の形）。bb.sh は state.json が無い作業フォルダの python の段を止める
        self.write(os.path.join(work, "state.json"), jsonio.jsonl_line(window.new_state(RUN, "audit")))
        self.empty = safe_io.to_slash(os.path.join(self.tmp, "empty-env.sh"))
        self.write(self.empty, "")

    def names(self, **extra_env):
        code, env = self.bb("canary", "check", "--run", RUN, "--nonce", NONCE, **extra_env)
        self.assertEqual(code, 0)
        return env["data"]["names"].split()

    def test_clean_environment_has_no_marks(self):
        self.assertEqual(self.names(), [])

    def test_each_mark(self):
        rows = (
            ({"BASH_ENV": self.empty}, ["BB_TOOL_ENV_B"]),
            ({"ENV": self.empty}, ["BB_TOOL_ENV_E"]),
            ({"BASH_FUNC_bb_probe%%": "() { :; }"}, ["BB_TOOL_ENV_F"]),
            ({"SHELLOPTS": "braceexpand:hashall:interactive-comments"}, ["BB_TOOL_ENV_S"]),
            ({"BASHOPTS": "extglob"}, ["BB_TOOL_ENV_O"]),
            ({"PS4": "+ "}, ["BB_TOOL_ENV_P"]),
            ({"BASH_ENV": self.empty, "ENV": self.empty, "PS4": "+ ", "BASHOPTS": "extglob"}, ["BB_TOOL_ENV_B", "BB_TOOL_ENV_E", "BB_TOOL_ENV_O", "BB_TOOL_ENV_P"]),
        )
        for extra, want in rows:
            with self.subTest(names=sorted(extra)):
                self.assertEqual(self.names(**extra), want)

    def test_inherited_marks_are_replaced(self):
        # 受け継いだ BB_TOOL_ENV_ の名前は消し、bb.sh が数えた印だけを渡す（印を消して隠すことも、偽の印を残すこともしない）
        self.assertEqual(self.names(BB_TOOL_ENV_B="1", BB_TOOL_ENV_X="1", bb_tool_env_p="1"), [])
        self.assertEqual(self.names(BB_TOOL_ENV_E="1", PS4="+ "), ["BB_TOOL_ENV_P"])


class EntryEnvFlagsPolicy(unittest.TestCase):
    """envpolicy.entry_env_flags（B03 が使う。名前の有無だけを見る）と、表示に使う名前の並び"""

    def test_names_only(self):
        self.assertEqual(envpolicy.entry_env_flags({}), "")
        self.assertEqual(envpolicy.entry_env_flags({"PATH": "x", "BB_TOOL_ENV_": "1", "BB_TOOL_ENV_X": "1", "BB_TOOL_ENV_BE": "1"}), "")
        self.assertEqual(envpolicy.entry_env_flags({"BB_TOOL_ENV_B": ""}), "B")
        self.assertEqual(envpolicy.entry_env_flags({"bb_tool_env_p": "1", "BB_TOOL_ENV_E": "1"}), "EP")
        # bash が子へ渡し直す関数・SHELLOPTS・BASHOPTS・PS4 は、この処理の環境でも数える（hook_env_flags と同じ）
        self.assertEqual(envpolicy.entry_env_flags({"BASH_FUNC_x%%": "() { :; }", "SHELLOPTS": "x", "BB_TOOL_ENV_O": "1"}), "FSO")
        self.assertEqual(envpolicy.entry_env_flags({"BB_TOOL_ENV_" + letter: "1" for letter in "PSOFEB"}), "BEFSOP")

    def test_display_names(self):
        self.assertEqual(envpolicy.entry_env_names(""), [])
        self.assertEqual(envpolicy.entry_env_names(None), [])
        self.assertEqual(envpolicy.entry_env_names("BP"), ["BASH_ENV", "PS4"])
        self.assertEqual(len(envpolicy.entry_env_names("BEFSOP")), 6)

    def test_read_allowed_is_unchanged(self):
        # 印の名前は読んでよい名前の一覧（AC-02 (iv)）に足さない（値は読まない）
        for name in envpolicy.READ_ALLOWED:
            self.assertFalse(name.startswith(envpolicy.ENTRY_ENV_PREFIX))


if __name__ == "__main__":
    unittest.main()
