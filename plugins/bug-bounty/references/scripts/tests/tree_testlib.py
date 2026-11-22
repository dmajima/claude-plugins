# tree の試験（test_tree_*.py）の共通の部品（T1-06）
# - 使い捨てのリポジトリは試験の一時フォルダの中だけに作る。git の HOME も一時フォルダにし、利用者の設定に触れない
# - git の書き込みの命令（init・add・commit など）は準備にだけ使い、git_ro（読み取りの表）を通さない
# - 上のフォルダのリポジトリを探さないよう、準備と試験用の実行器には GIT_CEILING_DIRECTORIES を付ける
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

from core import BBError  # noqa: E402,F401（試験から tl.BBError で使う）
from core import deps as deps_mod  # noqa: E402
from core import envpolicy, safe_io  # noqa: E402
from tree import git_ro  # noqa: E402

TABLES = os.path.join(SCRIPTS, "tests", "tables")
RUN_ID = "r20261123T010203Z-1a2b3c4d"


def load_table(name):
    with open(os.path.join(TABLES, name), "r", encoding="utf-8") as f:
        table = json.load(f)
    if table.get("batch", "first") != "first":
        return []
    return table["rows"]


def write(path, data):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def append(path, text):
    with open(path, "ab") as f:
        f.write(text.encode("utf-8"))


def rmtree_force(path):
    """読み取り専用の git のオブジェクトを含むフォルダを消す（試験の一時フォルダの中だけ）"""

    def retry(func, target, exc_info):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)


def marker_script(script_path, marker_path):
    """実行されたら marker を作る sh のスクリプト（git の hook・filter・textconv などに差し込む）"""
    m = marker_path.replace("\\", "/")
    write(script_path, "#!/bin/sh\necho ran > '%s'\ncat >/dev/null 2>&1 || true\nexit 0\n" % m)
    os.chmod(script_path, 0o755)
    return script_path.replace("\\", "/")


def raw_digest(root):
    """試験の側の独立した記録（.git/index を含むすべてのファイルのバイト列とフォルダ）。読み取りだけ"""
    found = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in dirnames:
            rel = os.path.relpath(os.path.join(dirpath, name), root).replace("\\", "/")
            found[rel] = ("d",)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            st = os.lstat(full)
            with open(full, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            found[os.path.relpath(full, root).replace("\\", "/")] = ("f", st.st_size, st.st_mtime_ns, digest)
    return found


def shift_mtime(path, seconds=5):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + int(seconds * 1000000000)))


class Sandbox(object):
    """試験の一時フォルダ。home は git の HOME、base はホーム側の基点"""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="bb-t106-")
        self.root = safe_io.realpath(self._tmp.name)
        self.home = os.path.join(self.root, "home")
        self.base = os.path.join(self.home, ".claude", ".local", "plugins", "bug-bounty")
        os.makedirs(self.home)
        allowed = envpolicy.allowed_env()
        self.git_exe = git_ro.resolve_git(allowed.get("PATH", ""))
        if self.git_exe is None:
            raise RuntimeError("git が見つかりません（tree の試験は git を使います）")
        self.env = {"PATH": allowed.get("PATH", ""), "HOME": self.home, "USERPROFILE": self.home}
        # Windows の部品は SystemDrive などが無いと cwd に %SystemDrive% のフォルダを作る（準備用の git は child_env を通らない）
        self.env.update(envpolicy.windows_runtime())

    def close(self):
        try:
            self._tmp.cleanup()
        except OSError:
            rmtree_force(self.root)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def deps(self, **overrides):
        values = {"home_base": self.base, "env": dict(self.env)}
        values.update(overrides)
        return deps_mod.default_deps(**values)

    def setup_env(self, extra=None):
        env = dict(self.env)
        env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CEILING_DIRECTORIES": self.root, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
        if extra:
            env.update(extra)
        return env

    def git(self, args, cwd, check=True, extra_env=None, plain=False):
        """準備用の git（書き込みの命令を含む）。plain は利用者名などの -c を付けない（仕掛けの確認用）"""
        prefix = [] if plain else [
            "-c", "user.name=t106", "-c", "user.email=t106@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main",
        ]
        proc = subprocess.run(
            [self.git_exe] + prefix + list(args),
            cwd=cwd,
            env=self.setup_env(extra_env),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if check and proc.returncode != 0:
            raise AssertionError("準備の git が失敗しました: %r: %s" % (list(args), proc.stderr.strip()))
        return proc

    def runner(self, extra_env=None):
        """Deps.git の試験用の実行器（git_ro の本番の環境に天井と extra を足す。引数の組み立ては git_ro のまま）"""

        def run(argv, cwd):
            env = git_ro.git_env(self.env)
            env["GIT_CEILING_DIRECTORIES"] = self.root
            if extra_env:
                env.update(extra_env)
            return git_ro._spawn(self.git_exe, argv, cwd, env)

        return run

    def init_repo(self, path, files, message="first"):
        """files（相対パス → 内容）を書いてコミットしたリポジトリを作る"""
        if not os.path.isdir(path):
            os.makedirs(path)
        self.git(["init", "-q"], path)
        self.git(["config", "core.autocrlf", "false"], path)
        for rel, data in sorted(files.items()):
            write(os.path.join(path, *rel.split("/")), data)
        if files:
            self.git(["add", "-A"], path)
            self.git(["commit", "-q", "-m", message], path)
        return path


# ---- AC-01 の 4 版の fixture（修正前・修正後・一部修正・経路移動。合成のコードだけ）----

APP_BEFORE = (
    "import sqlite3\n\n"
    "def find_user(conn, name):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT id FROM users WHERE name = '%s'\" % name)\n"
    "    return cur.fetchall()\n\n"
    "def find_order(conn, order_id):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT * FROM orders WHERE id = \" + order_id)\n"
    "    return cur.fetchall()\n"
)
APP_AFTER = (
    "import sqlite3\n\n"
    "def find_user(conn, name):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT id FROM users WHERE name = ?\", (name,))\n"
    "    return cur.fetchall()\n\n"
    "def find_order(conn, order_id):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT * FROM orders WHERE id = ?\", (order_id,))\n"
    "    return cur.fetchall()\n"
)
APP_PARTIAL = (
    "import sqlite3\n\n"
    "def find_user(conn, name):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT id FROM users WHERE name = ?\", (name,))\n"
    "    return cur.fetchall()\n\n"
    "def find_order(conn, order_id):\n"
    "    cur = conn.cursor()\n"
    "    cur.execute(\"SELECT * FROM orders WHERE id = \" + order_id)\n"
    "    return cur.fetchall()\n"
)
APP_MOVED = "from lib.db import find_order, find_user\n\n__all__ = [\"find_user\", \"find_order\"]\n"
VERSIONS = ("before", "after", "partial", "moved")

COMMON_FILES = {
    "README.md": b"# fixture\r\nCRLF \xe3\x81\xae\xe8\xa1\x8c\r\n",
    "docs/sjis.txt": "診断の対象（Shift-JIS）\n".encode("cp932"),
    ".gitignore": "*.log\nbuild/\n",
    "lib/__init__.py": "",
    "lib/util.py": "def clamp(v, lo, hi):\n    return max(lo, min(hi, v))\n",
    "app.py": APP_BEFORE,
}


def version_files(name):
    files = dict(COMMON_FILES)
    if name == "after":
        files["app.py"] = APP_AFTER
    elif name == "partial":
        files["app.py"] = APP_PARTIAL
    elif name == "moved":
        files["app.py"] = APP_MOVED
        files["lib/db.py"] = APP_BEFORE
    return files


def add_unmanaged(path):
    """未追跡・無視・空のフォルダを置く（AC-01 の fixture の要素）"""
    write(os.path.join(path, "notes.txt"), "untracked\n")
    write(os.path.join(path, "debug.log"), "ignored\n")
    write(os.path.join(path, "build", "out.bin"), b"\x00\x01\x02ignored")
    os.makedirs(os.path.join(path, "empty"))


def build_version(sb, name, git=True, tag=None):
    """AC-01 の 1 版を作る。git は v0（修正前）と v1（その版）の 2 コミット、walk は git なしの同じ内容"""
    path = sb.path("%s-%s%s" % ("git" if git else "walk", name, "" if tag is None else "-" + tag))
    if git:
        sb.init_repo(path, COMMON_FILES, message="v0")
        if name != "before":
            files = version_files(name)
            for rel, data in sorted(files.items()):
                write(os.path.join(path, *rel.split("/")), data)
            sb.git(["add", "-A"], path)
            sb.git(["commit", "-q", "-m", "v1 " + name], path)
    else:
        os.makedirs(path)
        for rel, data in sorted(version_files(name).items()):
            write(os.path.join(path, *rel.split("/")), data)
    add_unmanaged(path)
    return path
