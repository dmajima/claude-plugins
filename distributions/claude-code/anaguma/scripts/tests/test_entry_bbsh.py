# entry/bb.sh と setup/ の試験（bash で起動する。3.2 の形・2.4 の終了コード・2.5 の封筒・INV-40・INV-42・B02・B32・B01〜B31 の流れ）
# HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて、利用者のホーム側の基点に触れない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
for _path in (_TESTS, _SCRIPTS):
    if _path not in sys.path:
        sys.path[:0] = [_path]

import hook_testlib  # noqa: E402
from core import envpolicy, fixedtext, jsonio, reasons, safe_io, window  # noqa: E402
from entry import dispatch  # noqa: E402

BB = os.path.join(_SCRIPTS, "entry", "bb.sh")
SETUP = os.path.join(_SCRIPTS, "setup", "setup_venv.sh")
TEARDOWN = os.path.join(_SCRIPTS, "setup", "teardown_venv.sh")
RUN = "r20261123T010203Z-1a2b3c4d"
NONCE = "0123456789abcdef0123456789abcdef"
SAMPLES = {"R": RUN, "N": NONCE, "H": "ab" * 32, "I": "args.txt", "P": "p0001", "E": "e1", "S": "approve", "M": "audit"}
DATA_REL = (".claude", ".local", "plugins", "anaguma")


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）。
    Windows で Git の bin\\bash.exe に当たったときは、同じ Git の usr\\bin\\bash.exe を使う。bin\\bash.exe は PATH の先頭に Git の
    mingw64\\bin・usr\\bin を足してから usr\\bin\\bash.exe を起動する包みで、PATH を差し替える試験（sha256sum の無い PATH など）が
    成り立たない（PATH に Git の usr\\bin が無いシェル〔PowerShell など〕から試験を起動すると、ここに当たる）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\usr\bin")
        folders.append(r"C:\Program Files\Git\bin")
    found = shutil.which("bash", path=os.pathsep.join(folders))
    if found and os.name == "nt":
        folder = os.path.dirname(os.path.normpath(found))
        inner = os.path.join(os.path.dirname(folder), "usr", "bin", "bash.exe")
        if os.path.basename(folder).lower() == "bin" and os.path.isfile(inner):
            found = inner
    return found


BASH = find_bash()


def sample_rest(form):
    return [SAMPLES[token[1:-1]] if token.startswith("<") else token for token in form.split(" ")]


def bb_text_constant(name):
    """bb.sh の固定文の定数（NAME='…' の行）の値（無ければ None）"""
    with open(BB, "r", encoding="utf-8") as handle:
        match = re.search(r"^%s='([^']*)'$" % name, handle.read(), re.M)
    return match.group(1) if match else None


@unittest.skipIf(BASH is None, "bash が見つからない")
class BbShBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-sh-"))
        self.home = safe_io.to_slash(os.path.join(self.tmp, "home"))
        os.makedirs(self.home)
        # 子プロセスの cwd は一時フォルダにする（プラグインの木やリポジトリの直下を cwd にしない）
        self.cwd = os.path.join(self.tmp, "cwd")
        os.makedirs(self.cwd)
        self.base = os.path.join(self.home, *DATA_REL)
        self.env = envpolicy.child_env()
        self.env["HOME"] = self.home
        self.env["USERPROFILE"] = self.home
        # LD-129 の (2): B01 は bb.sh の環境の入口の値が一覧に無いと止めるので、CLI の対話のセッションの値を渡す
        # （無い・ほかの値の行は test_entry_split_bbsh の EntrypointRule）
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "cli"

    def tearDown(self):
        try:
            self.assert_cwd_clean()
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)

    def assert_cwd_clean(self):
        # Windows の部品が %SystemDrive% を展開できないと、cwd に「%SystemDrive%」のフォルダを作ってキャッシュを書く
        self.assertEqual([name for name in os.listdir(self.cwd) if "%" in name], [])

    def bash(self, script, *args, **kwargs):
        done = subprocess.run(
            [BASH, script] + list(args),
            cwd=self.cwd,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=kwargs.get("timeout", 120),
        )
        lines = done.stdout.splitlines()
        return done.returncode, lines, done.stderr

    # 起こす bb.sh（診断を始める試験〔Flow〕だけ、写しにする）
    entry = BB

    def bb(self, *args, **kwargs):
        code, lines, stderr = self.bash(self.entry, *args, **kwargs)
        self.assertEqual(len(lines), 1, "標準出力は封筒 1 行だけ: %r %r" % (lines, stderr))
        env = json.loads(lines[0])
        self.assertEqual(list(env), ["bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data"])
        self.assertEqual((env["exit"], env["ok"]), (code, code == 0))
        return code, env

    def work(self, run=RUN):
        return os.path.join(self.base, "work", run)

    def write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))


class Forms(BbShBase):
    def test_usage_errors(self):
        cases = [
            [],
            ["foo", "bar"],
            ["session", "start", "--mode", "audit", "extra"],
            ["session", "start", "--mode", "audit;", "x"],
            ["session", "start", "--mode", "audit", "--run", RUN],
            ["preflight", "run", "--run", "bad"],
            ["canary", "check", "--nonce", NONCE, "--run", RUN],
            ["args", "validate", "--run", RUN, "--inbox", "../x.json"],
            ["selftest", "now"],
            ["preflight run", "--run", RUN],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, env = self.bb(*argv)
                self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(os.path.join(self.base, "work")))

    def test_forms_agree_with_dispatch(self):
        # 3.2 の REST の形は bash の段でも通る（作業フォルダが無いので python の段の前で 13。B32 は 0）
        for form_id, form in dispatch.REST_FORMS:
            if form_id in ("B01", "B34"):
                continue
            with self.subTest(form=form):
                code, env = self.bb(*sample_rest(form))
                self.assertEqual(code, 0 if form_id == "B32" else 13)
                self.assertEqual(env["run_id"], RUN)


class BashOnly(BbShBase):
    def test_window_close_removes_only_that_run(self):
        control = os.path.join(self.base, "control")
        s1 = os.path.join(control, "s1")
        self.write(os.path.join(s1, "window.json"), '{"run_id":"%s","schema":"bb.window/1"}\n' % RUN)
        for rel in ("nonce/a.json", "witness/b.json", "canary.json", "hook.jsonl"):
            self.write(os.path.join(s1, *rel.split("/")), "{}\n")
        self.write(os.path.join(control, "s2", "window.json"), '{"run_id":"r20261123T010203Z-99999999"}\n')
        self.write(os.path.join(self.base, "pending", "x.json"), '{"run_id":"%s"}\n' % RUN)
        self.write(os.path.join(self.base, "pending", "y.json"), '{"run_id":"r20261123T010203Z-99999999"}\n')
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 1}))
        remaining = sorted(os.path.relpath(os.path.join(d, f), s1).replace(os.sep, "/") for d, _, files in os.walk(s1) for f in files)
        self.assertEqual(remaining, ["hook.jsonl"])
        self.assertTrue(os.path.exists(os.path.join(control, "s2", "window.json")))
        self.assertEqual(sorted(os.listdir(os.path.join(self.base, "pending"))), ["y.json"])

    def test_canary_fire_leaves_trace_and_points_to_check(self):
        os.makedirs(self.work())
        for _ in range(2):
            code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE)
            self.assertEqual((code, env["data"]), (13, {"canary": "executed"}))
            self.assertEqual(
                [step["command"] for step in env["next"]],
                ['bash "%s" canary check --run %s --nonce %s' % (safe_io.to_slash(BB), RUN, NONCE)],
            )
            self.assertTrue(os.path.exists(os.path.join(self.work(), "canary.ran")))


class RecordedPython(BbShBase):
    def state_json(self, run_id=RUN):
        """B01 が書く実行の状態（対象の決まる前の形）。bb.sh は state.json の無い作業フォルダの python の段を止める（bb_target_path）"""
        self.write(os.path.join(self.work(), "state.json"), jsonio.jsonl_line(window.new_state(run_id, "audit")))

    def venv_json(self, **overrides):
        cfg = os.path.join(self.work(), ".venv", "pyvenv.cfg")
        self.write(cfg, "home = x\n")
        with open(cfg, "rb") as handle:
            digest = jsonio.sha256_hex(handle.read())
        record = {
            "schema": "bb.venv/1",
            "run_id": RUN,
            "python": safe_io.to_slash(sys.executable),
            "python_realpath": safe_io.to_slash(sys.executable),
            "pyvenv_cfg": safe_io.to_slash(cfg),
            "pyvenv_cfg_sha256": digest,
            "base_executable": None,
            "base_prefix": safe_io.to_slash(sys.base_prefix),
            "python_version": "3.9.0",
            "created_at": "2026-11-23T01:02:03.000Z",
        }
        record.update(overrides)
        self.write(os.path.join(self.work(), "venv.json"), jsonio.jsonl_line(record))

    def test_refuses_unverified_python(self):
        os.makedirs(self.work())
        self.state_json()
        code, env = self.bb("canary", "check", "--run", RUN, "--nonce", NONCE)
        self.assertEqual((code, env["display"]), (13, [bb_text_constant("BB_MSG_VENV")]))
        bash_message = env["display"]
        for overrides in ({"pyvenv_cfg_sha256": "0" * 64}, {"run_id": "r20261123T010203Z-99999999"}, {"python": safe_io.to_slash(os.path.join(self.tmp, "nope.exe"))}):
            with self.subTest(overrides=list(overrides)):
                self.venv_json(**overrides)
                code, env = self.bb("canary", "check", "--run", RUN, "--nonce", NONCE)
                self.assertEqual((code, env["display"]), (13, bash_message))

    def test_missing_state_stops_in_bash(self):
        # state.json の無い作業フォルダは、記録した python の確かめと python の段より前に止める（対象の実体パスを PATH から除けないため）
        self.real_venv()
        code, env = self.bb("canary", "check", "--run", RUN, "--nonce", NONCE, timeout=300)
        self.assertEqual((code, env["display"]), (13, [bb_text_constant("BB_MSG_TARGET_PATH")]))

    def real_venv(self):
        """作業フォルダの .venv に本物の venv を作り、venv.json に記録する。python の段の基点は起動した venv の場所から求める
        （12-desktop-cowork-design の 3.4.2 の 6）ので、記録する python は作業フォルダの venv のものにする（試験の python の
        sys.prefix の形〔selftest ではホーム側の基点の work/<run_id>/.venv〕に頼らない）"""
        venv = os.path.join(self.work(), ".venv")
        done = subprocess.run([sys.executable, "-I", "-B", "-m", "venv", "--without-pip", venv], stdin=subprocess.DEVNULL, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr)
        python = os.path.join(venv, "Scripts", "python.exe") if os.name == "nt" else os.path.join(venv, "bin", "python")
        cfg = os.path.join(venv, "pyvenv.cfg")
        with open(cfg, "rb") as handle:
            digest = jsonio.sha256_hex(handle.read())
        self.venv_record(python=safe_io.to_slash(python), python_realpath=safe_io.to_slash(python), pyvenv_cfg=safe_io.to_slash(cfg),
                         pyvenv_cfg_sha256=digest)

    def venv_record(self, **overrides):
        record = {
            "schema": "bb.venv/1",
            "run_id": RUN,
            "base_executable": None,
            "base_prefix": safe_io.to_slash(sys.base_prefix),
            "python_version": "3.9.0",
            "created_at": "2026-11-23T01:02:03.000Z",
        }
        record.update(overrides)
        self.write(os.path.join(self.work(), "venv.json"), jsonio.jsonl_line(record))

    def test_hands_over_to_recorded_python(self):
        self.real_venv()
        # bash の段が読める state.json（対象の決まる前の形）だが、run_id が違う。python の段まで届き、python が 12 を返す（bash の段の文とは違う）
        self.state_json(run_id="r20261123T010203Z-99999999")
        code, env = self.bb("canary", "check", "--run", RUN, "--nonce", NONCE, timeout=300)
        self.assertEqual(code, 12, env)
        self.assertIn("state.json", env["display"][0])
        self.assertNotIn(env["display"][0], (bb_text_constant("BB_MSG_VENV"), bb_text_constant("BB_MSG_NO_WORK"), bb_text_constant("BB_MSG_TARGET_PATH")))


class SetupScripts(BbShBase):
    def test_setup_refuses_unrecorded_venv(self):
        marker = os.path.join(self.work(), ".venv", "marker.txt")
        self.write(marker, "keep")
        code, lines, stderr = self.bash(SETUP, safe_io.to_slash(self.work()))
        self.assertEqual(code, 3)
        self.write(os.path.join(self.work(), "venv.json"), '{"pyvenv_cfg_sha256":"%s"}\n' % ("0" * 64))
        code, lines, stderr = self.bash(SETUP, safe_io.to_slash(self.work()))
        self.assertEqual(code, 3)
        self.assertTrue(os.path.exists(marker))
        self.assertEqual(lines, [])

    def test_path_guards(self):
        other = os.path.join(self.tmp, "notwork")
        marker = os.path.join(other, ".venv", "marker.txt")
        self.write(marker, "keep")
        self.assertEqual(self.bash(SETUP, safe_io.to_slash(other))[0], 1)
        self.assertEqual(self.bash(TEARDOWN, safe_io.to_slash(other))[0], 1)
        self.assertTrue(os.path.exists(marker))
        self.assertEqual(self.bash(SETUP)[0], 1)


def _references_ready():
    return os.path.isfile(reasons.default_path()) and os.path.isfile(fixedtext.default_path())


class Flow(BbShBase):
    def setUp(self):
        # 配布物の資産が無いときは skip せず失敗にする（LD-63 の (2)）。一時のフォルダを作る前に確かめる（setUp の失敗では tearDown が走らない）
        self.assertTrue(_references_ready(), "reason-codes.json か fixed-texts.json がありません（配布物の欠け）")
        BbShBase.setUp(self)
        # B01 は、一時のホームがアカウントのホームと違うと止まるので、同じとみなす写しの bb.sh を使う
        self.entry = os.path.join(hook_testlib.staged(), "scripts", "entry", "bb.sh")

    def test_audit_without_hook(self):
        code, start = self.bb("session", "start", "--mode", "audit", timeout=300)
        self.assertEqual(code, 0, start)
        run = start["run_id"]
        entry = start["data"]["entry"]
        self.assertEqual(entry, safe_io.to_slash(self.entry))
        self.assertEqual(len(start["display"]), 2)
        venv_record = safe_io.read_json(os.path.join(self.work(run), "venv.json"))
        # 記録した python が作業フォルダの venv のもの。POSIX の venv の python はシステムの python へのシンボリックリンクなので、
        # 実体パスにせず、置き場所（bin・Scripts のフォルダ）で確かめる
        self.assertTrue(safe_io.is_within(safe_io.realpath(os.path.dirname(venv_record["python"])), safe_io.realpath(os.path.join(self.work(run), ".venv"))))
        fire = start["next"][0]["command"]
        self.assertTrue(fire.startswith('bash "%s" canary fire ' % entry))
        code, fired = self.bb(*fire.split('" ', 1)[1].split(" "))
        self.assertEqual(code, 13)
        code, checked = self.bb(*fired["next"][0]["command"].split('" ', 1)[1].split(" "))
        self.assertEqual(code, 0)
        self.assertEqual((checked["reasons"], checked["data"]["detail"]), (["HOOK_NOT_CONFIRMED"], "executed"))
        self.assertEqual(self.bb("window", "close", "--run", run)[0], 0)
        code, end = self.bb("session", "end", "--run", run, timeout=300)
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.work(run)))

    def test_no_stray_systemdrive_folder(self):
        # 回帰: 子プロセスの環境に SystemRoot・SystemDrive を残し、cwd に「%SystemDrive%」を作らない
        # （setup_venv.sh が python3 を探すとき、pyenv-win の shim が Windows の部品を起動して作っていた）
        if os.name == "nt":
            for name in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR"):
                with self.subTest(name=name):
                    self.assertTrue(self.env.get(name))
        code, start = self.bb("session", "start", "--mode", "refresh", timeout=300)
        self.assertEqual(code, 0, start)
        self.assertEqual(self.bb("session", "end", "--run", start["run_id"], timeout=300)[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.cwd, "%SystemDrive%")))
        self.assert_cwd_clean()

    def test_start_refused_cleans_up(self):
        self.write(os.path.join(self.base, "control", "STOP"), "")
        code, env = self.bb("session", "start", "--mode", "audit", timeout=300)
        self.assertEqual(code, 13)
        self.assertIn("停止ファイル", env["display"][0])
        self.assertEqual(os.listdir(os.path.join(self.base, "work")), [])


if __name__ == "__main__":
    unittest.main()
