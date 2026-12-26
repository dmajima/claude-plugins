"""プラグインのフォルダに __pycache__ を書かない起動（LD-68。INV-40 の「-I -B で起動」・scripts/CLAUDE.md の利用ルールの 6）。

- 起動の形: bb.sh・setup/setup_venv.sh・run/run_via_job.sh・hooks/tests/test_hooks.sh と、フックの hooks/python.mjs の python の起動と、
  試験の python から python を起こす箇所（sys.executable と -I の並び）は、すべて -I -B（-I は PYTHONDONTWRITEBYTECODE も無視する）
- 実際の起動: プラグインの写し（一時のフォルダ。__pycache__ と、起動の台のほかの tests を除く）のフック（入口から guard.py まで。
  canary の段と診断区間の段）・bb.sh（記録した python へ渡す段）・run_via_job.sh（コードの中の保護の無いスクリプト）を起動し、写しに
  __pycache__ も .pyc もできない。最後に -B を付けない起動で写しに .pyc ができることを確かめ、検出が効いていることを示す
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import glob
import os
import platform
import re
import secrets
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
for _path in (_TESTS, _SCRIPTS):
    if _path not in sys.path:
        sys.path[:0] = [_path]

import l2lib  # noqa: E402
from core import deps as deps_mod  # noqa: E402
from core import envpolicy, paths, safe_io  # noqa: E402
from entry import dispatch  # noqa: E402

SHELL_LAUNCHERS = ("entry/bb.sh", "setup/setup_venv.sh", "run/run_via_job.sh", "hooks/tests/test_hooks.sh")
# フックの処理のうち、python を起こす部品（引数の並びは単引用符の綴り）
HOOK_LAUNCHER = "hooks/python.mjs"
# -I が独立した語として現れる行（python の起動とその説明）。どれも -I -B であること
_FLAG_I = re.compile(r"(?:^|\s)-I(?:\s|$)")
_QUOTE = '"'
# 試験の python から python を起こす箇所の引数の並び（ここに綴りを直接書かない。この行が検査に当たらないように組み立てる）
_ARG_I = _QUOTE + "-" + "I" + _QUOTE
_ARG_I_B = re.compile(re.escape(_ARG_I) + r",\s*" + re.escape(_QUOTE + "-B" + _QUOTE))
SID = "bytecode-sess-01"
PROBE = (
    "import sys\n"
    "if hasattr(sys.stdout, 'reconfigure'):\n"
    "    sys.stdout.reconfigure(encoding='utf-8')\n"
    "if hasattr(sys.stderr, 'reconfigure'):\n"
    "    sys.stderr.reconfigure(encoding='utf-8')\n"
    "import os\n"
    "sys.path[:0] = [os.path.dirname(os.path.realpath(__file__))]\n"
    "from core import paths, safe_io, schema\n"
    "from ledger import ledger\n"
    "sys.stdout.write('imported\\n')\n"
)


def caches(root):
    """root の下の __pycache__ のフォルダと .pyc のファイル（相対パス）"""
    found = []
    for folder, dirs, files in os.walk(root):
        for name in dirs:
            if name == "__pycache__":
                found.append(os.path.relpath(os.path.join(folder, name), root).replace("\\", "/"))
        for name in files:
            if name.endswith((".pyc", ".pyo")):
                found.append(os.path.relpath(os.path.join(folder, name), root).replace("\\", "/"))
    return sorted(found)


class LaunchFlags(unittest.TestCase):
    def test_ac55_python_launch_flags(self):
        for rel in SHELL_LAUNCHERS:
            with self.subTest(file=rel):
                with open(os.path.join(_SCRIPTS, *rel.split("/")), "r", encoding="utf-8") as handle:
                    lines = handle.read().splitlines()
                launches = [line for line in lines if _FLAG_I.search(line)]
                self.assertTrue(launches, "python の起動が見つからない")
                for line in launches:
                    self.assertIn(" -I -B ", " " + line + " ", line.strip())
        with self.subTest(file=HOOK_LAUNCHER):
            with open(os.path.join(_SCRIPTS, *HOOK_LAUNCHER.split("/")), "r", encoding="utf-8") as handle:
                text = handle.read()
            self.assertEqual((text.count("'-I'"), text.count("['-I', '-B', ")), (1, 1), "python の起動が 1 か所でないか、-I -B で始まらない")
        for path in sorted(glob.glob(os.path.join(_TESTS, "*.py"))):
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            with self.subTest(file=os.path.basename(path)):
                self.assertEqual(text.count(_ARG_I), len(_ARG_I_B.findall(text)), "python から python を起こす引数に -B が無い")


class NoBytecode(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない"))
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-bytecode-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.copy = os.path.join(self.tmp, "plugin")
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")
        for name in (".claude-plugin", "hooks", "references", "scripts"):
            shutil.copytree(os.path.join(l2lib.PLUGIN_ROOT, name), os.path.join(self.copy, name), ignore=ignore)
        self.scripts = os.path.join(self.copy, "scripts")
        os.makedirs(os.path.join(self.scripts, "hooks", "tests"))
        for name in ("drive.mjs", "swap.mjs"):
            shutil.copyfile(os.path.join(_SCRIPTS, "hooks", "tests", name), os.path.join(self.scripts, "hooks", "tests", name))
        self.home = os.path.join(self.tmp, "home")
        self.cwd = os.path.join(self.tmp, "ws")
        os.makedirs(self.home)
        os.makedirs(self.cwd)
        self.env = envpolicy.child_env()
        self.env["HOME"] = safe_io.to_slash(self.home)
        self.env["USERPROFILE"] = self.home

    def run_bash(self, argv):
        return subprocess.run(
            [l2lib.BASH] + list(argv), cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=120,
        )

    def test_ac55_no_pycache_after_launch(self):
        self.assertEqual(caches(self.copy), [])
        deps = deps_mod.default_deps(home_base=os.path.join(self.home, *deps_mod.HOME_BASE_RELATIVE), env={})
        now = deps.now()
        run_id = "r%s-%s" % (now.strftime("%Y%m%dT%H%M%SZ"), secrets.token_hex(4))
        venv = paths.venv_dir(deps, run_id)
        os.makedirs(venv)
        with open(os.path.join(venv, "pyvenv.cfg"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("home = %s\nversion = %s\n" % (safe_io.to_slash(sys.base_prefix), platform.python_version()))
        # B01 の python の段（写しの cli.py の綴りで ENTRY を写しの bb.sh にする。記録する python は試験の python）
        interp = dispatch.Interp(sys.executable, venv, sys.base_prefix, getattr(sys, "_base_executable", None), platform.python_version(),
                                 os.path.join(self.scripts, "entry", "cli.py"))
        start = dispatch.session_start(deps, "audit", run_id, interp)
        entry = start["data"]["entry"]
        nonce = start["data"]["canary"]["nonce"]
        self.assertTrue(safe_io.same_path(entry, os.path.join(self.scripts, "entry", "bb.sh")))
        hooks = l2lib.HookRunner(self.home, plugin_root=self.copy, cwd=self.cwd)
        # canary の段（写しの guard.py が止めて記録する）→ B03 で診断区間が始まる → 診断区間の段（写しの guard.py が通す）
        fired = hooks.run(SID, "Bash", {"command": 'bash "%s" canary fire --run %s --nonce %s' % (entry, run_id, nonce), "timeout": 600000})
        self.assertEqual(fired.exit_code, 2, fired.stderr)
        checked = dispatch.canary_check(deps, run_id, nonce)
        self.assertEqual(checked["data"]["hook"], "confirmed")
        allowed = hooks.run(SID, "Bash", {"command": 'bash "%s" preflight run --run %s' % (entry, run_id), "timeout": 600000})
        self.assertEqual(allowed.exit_code, 0, allowed.stderr)
        # bb.sh の python の段（記録した python に -I -B で渡す。state の無い段は python の側で止まる）
        done = self.run_bash([os.path.join(self.scripts, "entry", "bb.sh"), "canary", "check", "--run", run_id, "--nonce", nonce])
        self.assertEqual(len([line for line in done.stdout.splitlines() if line.startswith("{")]), 1, done.stderr)
        # run_via_job.sh（コードの中に __pycache__ の保護を持たないスクリプトでも、-B で書かない）
        probe = os.path.join(self.scripts, "bb_bytecode_probe.py")
        with open(probe, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(PROBE)
        done = self.run_bash([os.path.join(self.scripts, "run", "run_via_job.sh"), safe_io.to_slash(sys.executable), safe_io.to_slash(probe)])
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "imported"), done.stderr)
        self.assertEqual(caches(self.copy), [])
        # 対照: -B を付けずに同じスクリプトを起こすと、写しに .pyc ができる（検出が効いている）。
        # -B の無い引数の並びは引数の検査（LaunchFlags）に当たらないように綴りを組み立てる
        unguarded = subprocess.run([sys.executable, "-" + "I", probe], cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(unguarded.returncode, 0, unguarded.stderr)
        self.assertTrue(any(item.startswith("scripts/core/__pycache__") for item in caches(self.copy)))


if __name__ == "__main__":
    unittest.main()
