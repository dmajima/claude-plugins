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
import re
import shutil
import stat
import subprocess
import tempfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

from core import BBError  # noqa: E402,F401（試験から tl.BBError で使う）
from core import deps as deps_mod  # noqa: E402
from core import envpolicy, names, safe_io  # noqa: E402
from tree import git_ro  # noqa: E402

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

from fixtures import build_repos  # noqa: E402
import git_marker  # noqa: E402

TABLES = os.path.join(SCRIPTS, "tests", "tables")
RUN_ID = "r20261123T010203Z-1a2b3c4d"


def load_table(name):
    """表の行（batch が first でも rest でも回す。LD-63 の (3)。行を黙って捨てない）"""
    with open(os.path.join(TABLES, name), "r", encoding="utf-8") as f:
        table = json.load(f)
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


# 報告書と承諾の置き場所に置いてよい物（{対象の名前}/ の下。ほかの名前の物があれば body_digest が AssertionError にする）
OWN_OUTPUT = re.compile(
    r"[^/]+(?:/consents(?:/(?:consent\.json|consent_[0-9]{8}(?:_[0-9]+)?\.md|[^/]+\.(?:pdf|docx?|txt)))?"
    r"|/[0-9]{8}_reports(?:/(?:Report_[^/]+_[0-9]{8}(?:_[0-9]+)?\.html|(?:summary|detail)(?:_[0-9]+)?\.md))?)?"
)


def body_digest(root, index=False):
    """対象のリポジトリの本体の記録（raw_digest から、報告書・承諾の置き場所 .agent/.local/plugins/<名前>/ と、そこまでの空のフォルダを
    除く。置き場所の外に 1 つでも書けば違いが出る）。置き場所の中は、決まった名前の物だけがあることを確かめる。.git/index は、git の読み取りが
    索引の時刻を整えることがあるので除く（index が真なら含める）"""
    found = raw_digest(root)
    if not index:
        found.pop(".git/index", None)
    own = names.OUTPUT_ROOT_SLASH
    strange = [rel for rel in found if rel.startswith(own + "/") and not OWN_OUTPUT.fullmatch(rel[len(own) + 1:])]
    if strange:
        raise AssertionError("報告書と承諾の置き場所に、決まった名前でない物があります: %r" % strange)
    found = dict((rel, value) for rel, value in found.items() if rel != own and not rel.startswith(own + "/"))
    parts = own.split("/")[:-1]
    for depth in range(len(parts), 0, -1):
        parent = "/".join(parts[:depth])
        if any(rel.startswith(parent + "/") for rel in found):
            break
        found.pop(parent, None)
    return found


def make_git_marker(path):
    """偽の git の実行器に答えさせる試験の、有効な形の .git の目印（tests/git_marker.make。LD-97 の (2)）。.git の場所を返す"""
    return git_marker.make(path)


def shift_mtime(path, seconds=5):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + int(seconds * 1000000000)))


class Sandbox(object):
    """試験の一時フォルダ。home は git の HOME、base はホーム側の基点"""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="bb-t106-")
        self.root = safe_io.realpath(self._tmp.name)
        self.home = os.path.join(self.root, "home")
        self.base = os.path.join(self.home, ".claude", ".local", "plugins", "anaguma")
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
        """Deps.git の試験用の実行器（git_ro の本番の環境に天井と extra を足す。引数の組み立ては git_ro のまま）。stdin は標準入力を
        読む呼び出し（git_ro の Call.stdin）のときだけ git_ro.run が名前つきで渡すバイト列（LD-107 の (1)）"""

        def run(argv, cwd, stdin=None):
            env = git_ro.git_env(self.env)
            env["GIT_CEILING_DIRECTORIES"] = self.root
            if extra_env:
                env.update(extra_env)
            return git_ro._spawn(self.git_exe, argv, cwd, env, stdin=stdin)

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
# 中身と作り方は tests/fixtures/build_repos.py（demo.sh の prepare と共用）。ここは Sandbox の上で作る入口と名前を保つ

APP_BEFORE = build_repos.APP_BEFORE
APP_AFTER = build_repos.APP_AFTER
APP_PARTIAL = build_repos.APP_PARTIAL
APP_MOVED = build_repos.APP_MOVED
VERSIONS = build_repos.VERSIONS
COMMON_FILES = build_repos.COMMON_FILES
version_files = build_repos.version_files
add_unmanaged = build_repos.add_unmanaged


def build_version(sb, name, git=True, tag=None):
    """AC-01 の 1 版を作る。git は v0（修正前）と v1（その版）の 2 コミット、walk は git なしの同じ内容"""
    path = sb.path("%s-%s%s" % ("git" if git else "walk", name, "" if tag is None else "-" + tag))
    return build_repos.build_version_at(path, name, git=sb.git if git else None)
