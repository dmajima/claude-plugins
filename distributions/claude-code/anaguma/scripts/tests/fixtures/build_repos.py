# AC-01 の 4 版の fixture のリポジトリ（修正前・修正後・一部修正・経路移動。合成のコードだけ）を作る（08-impl-contracts の 7.4）
# - 追跡・未追跡・無視・空のフォルダ・CRLF・Shift-JIS を含む。git の版は v0（修正前）と v1（その版）の 2 コミット、walk は git なしの同じ内容
# - git の書き込みの命令（init・add・commit）は準備にだけ使う。HOME は呼び手が渡す一時のフォルダにし、利用者の設定に触れない
#   （GIT_CONFIG_NOSYSTEM・GIT_CEILING_DIRECTORIES を付け、上のフォルダのリポジトリを探さない）
# - 細工した .git/config（fsmonitor・pager・外部 diff・textconv）はここでは作らない（試験の中でだけ作る。INV-43）
# - tests/tree_testlib.py が読み込み、demo.sh の prepare は CLI で使う:
#   python -I -B build_repos.py --dest <フォルダ> [--versions before,after,partial,moved] [--walk] [--with-deps] [--home <フォルダ>]
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import argparse
import json
import os
import shutil
import subprocess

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

# 依存の段の材料（任意。tests/fixtures/snapshots/ の OSV・KEV・EPSS の合成の記録と名前と版を合わせてある。合成のパッケージ名だけ）
DEPS_FILES = {
    "requirements.txt": "bb-fixture-web==1.2.0\nbb-fixture-yaml==3.1.0\nbb-fixture-safe==2.0.0\n",
}
# 動的な再確認の手掛かりの根拠の材料（任意。経路 /search・パラメータ q が引用に現れる。合成のコードで、実行しない）
WEB_SEARCH = (
    "from flask import Flask, request\n\n"
    "app = Flask(__name__)\n\n\n"
    "@app.route(\"/search\")\n"
    "def search():\n"
    "    q = request.args.get(\"q\", \"\")\n"
    "    return \"<p>results for \" + q + \"</p>\"\n"
)
WEB_SEARCH_FIXED = (
    "from markupsafe import escape\n"
    "from flask import Flask, request\n\n"
    "app = Flask(__name__)\n\n\n"
    "@app.route(\"/search\")\n"
    "def search():\n"
    "    q = request.args.get(\"q\", \"\")\n"
    "    return \"<p>results for \" + str(escape(q)) + \"</p>\"\n"
)
WEB_FILES = {"web.py": WEB_SEARCH}

GIT_USER = ("-c", "user.name=bb-fixture", "-c", "user.email=bb-fixture@example.invalid", "-c", "commit.gpgsign=false",
            "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main")
_GIT_FOLDERS = (r"C:\Program Files\Git\cmd", r"C:\Program Files\Git\bin")


def write(path, data):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(path, "wb") as handle:
        handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def version_files(name, extra=None):
    """その版の追跡するファイル（相対パス → 内容）。extra は足すファイル（DEPS_FILES など）"""
    if name not in VERSIONS:
        raise ValueError("未知の版: %r" % (name,))
    files = dict(COMMON_FILES)
    if name == "after":
        files["app.py"] = APP_AFTER
    elif name == "partial":
        files["app.py"] = APP_PARTIAL
    elif name == "moved":
        files["app.py"] = APP_MOVED
        files["lib/db.py"] = APP_BEFORE
    files.update(extra or {})
    return files


def add_unmanaged(path):
    """未追跡・無視・空のフォルダを置く（AC-01 の fixture の要素）"""
    write(os.path.join(path, "notes.txt"), "untracked\n")
    write(os.path.join(path, "debug.log"), "ignored\n")
    write(os.path.join(path, "build", "out.bin"), b"\x00\x01\x02ignored")
    os.makedirs(os.path.join(path, "empty"))


def find_git(path_value=None):
    """git の実行ファイル（PATH、無ければ Git for Windows の既定の場所）。無ければ None"""
    found = shutil.which("git", path=path_value) if path_value is not None else shutil.which("git")
    if found:
        return found
    if os.name == "nt":
        for folder in _GIT_FOLDERS:
            candidate = os.path.join(folder, "git.exe")
            if os.path.isfile(candidate):
                return candidate
    return None


class Git(object):
    """準備用の git（書き込みの命令を含む）。home は git の HOME（一時のフォルダ）、ceiling は上のリポジトリを探さない境。
    env は子プロセスの環境の元（PATH と、Windows では SystemRoot・SystemDrive・WINDIR を含めること）"""

    def __init__(self, home, ceiling, env, exe=None):
        self.exe = exe or find_git(env.get("PATH"))
        if self.exe is None:
            raise RuntimeError("git が見つかりません（fixture のリポジトリは git で作ります）")
        self.home = home
        self.ceiling = ceiling
        self.env = dict(env)

    def __call__(self, args, cwd):
        env = dict(self.env)
        env.update({"HOME": self.home, "USERPROFILE": self.home, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CEILING_DIRECTORIES": self.ceiling,
                    "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
        done = subprocess.run(
            [self.exe] + list(GIT_USER) + list(args),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if done.returncode != 0:
            raise AssertionError("準備の git が失敗しました: %r: %s" % (list(args), done.stderr.strip()))
        return done


def init_repo(git, path, files, message):
    """files（相対パス → 内容）を書いてコミットしたリポジトリを作る（git は Git か tree_testlib.Sandbox.git の形の呼べるもの）"""
    if not os.path.isdir(path):
        os.makedirs(path)
    git(["init", "-q"], path)
    git(["config", "core.autocrlf", "false"], path)
    for rel, data in sorted(files.items()):
        write(os.path.join(path, *rel.split("/")), data)
    if files:
        git(["add", "-A"], path)
        git(["commit", "-q", "-m", message], path)
    return path


def build_version_at(path, name, git=None, extra=None, unmanaged=True):
    """path に 1 版を作る。git（呼べるもの）を渡すと v0（修正前）と v1（その版）の 2 コミットのリポジトリ、None なら git なしの同じ内容。
    extra は全版に足すファイル（DEPS_FILES など。v0 から入れる）。unmanaged は未追跡・無視・空のフォルダを置くか"""
    if git is not None:
        init_repo(git, path, dict(COMMON_FILES, **(extra or {})), "v0")
        if name != "before":
            for rel, data in sorted(version_files(name, extra).items()):
                write(os.path.join(path, *rel.split("/")), data)
            git(["add", "-A"], path)
            git(["commit", "-q", "-m", "v1 " + name], path)
    else:
        os.makedirs(path)
        for rel, data in sorted(version_files(name, extra).items()):
            write(os.path.join(path, *rel.split("/")), data)
    if unmanaged:
        add_unmanaged(path)
    return path


def build_all(dest, git=None, versions=VERSIONS, extra=None, prefix=None):
    """dest の下に版ごとのフォルダ（<prefix><版>。prefix の既定は git なら git-、なければ walk-）を作り、{版: パス} を返す"""
    prefix = ("git-" if git is not None else "walk-") if prefix is None else prefix
    made = {}
    for name in versions:
        made[name] = build_version_at(os.path.join(dest, prefix + name), name, git=git, extra=extra)
    return made


def _child_env():
    """CLI の子プロセスの環境（envpolicy.child_env の最小の環境。Windows では SystemRoot・SystemDrive・WINDIR を含む。
    無いと cwd に %SystemDrive% の残骸ができる）。環境変数は envpolicy を通して読む"""
    scripts = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    if scripts not in sys.path:
        sys.path[:0] = [scripts]
    from core import envpolicy

    return envpolicy.child_env()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="build_repos.py", description="AC-01 の 4 版の fixture のリポジトリを作る")
    parser.add_argument("--dest", required=True)
    parser.add_argument("--versions", default=",".join(VERSIONS))
    parser.add_argument("--walk", action="store_true", help="git なしの同じ内容を作る")
    parser.add_argument("--with-deps", action="store_true", help="依存の段の材料（requirements.txt）を足す")
    parser.add_argument("--with-web", action="store_true", help="動的な再確認の手掛かりの材料（web.py）を足す")
    parser.add_argument("--home", default=None, help="git の HOME（既定は dest の下の .fixture-home）")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    versions = tuple(item for item in args.versions.split(",") if item)
    for name in versions:
        if name not in VERSIONS:
            parser.error("未知の版: %s" % name)
    dest = os.path.realpath(args.dest)
    if not os.path.isdir(dest):
        os.makedirs(dest)
    git = None
    if not args.walk:
        home = os.path.realpath(args.home) if args.home else os.path.join(dest, ".fixture-home")
        if not os.path.isdir(home):
            os.makedirs(home)
        git = Git(home, dest, _child_env())
    extra = {}
    if args.with_deps:
        extra.update(DEPS_FILES)
    if args.with_web:
        extra.update(WEB_FILES)
    made = build_all(dest, git=git, versions=versions, extra=extra or None)
    sys.stdout.write(json.dumps({"dest": dest, "versions": dict((name, path.replace("\\", "/")) for name, path in made.items())},
                                ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
