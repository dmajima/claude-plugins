# フックの設定（hooks/hooks.json）と、フックを試験から起こす部品
# - 登録された起動の行（command）は、共有のランチャー（scripts/_shared/launch/launch.sh）に、種類・入口（hooks/run.mjs）・機能の ID・事象を渡す。
#   目印は、入口の隣の一覧（hooks/launch.txt）にある。行と一覧の形は checks/surface_lint.py が確かめる
# - 試験は、本番の入口をそのまま読み込む台（hooks/tests/drive.mjs）を node で起こす。替えるのはホームだけで、環境変数 DRIVE_HOME で渡す
#   （本番の入口は、ホームを OS のアカウントから求めるので、環境変数では替わらない）。目印は、台が DRIVE_HOME の下で見る
# - ランチャーから起こすとき（PATH の整えと作業ディレクトリを確かめる行）は、台を入口として起こす（ランチャーは目印を本物のホームで探すが、台の
#   隣には一覧が無いので、探さない）
# - 綴りの判定だけを確かめるときは、共通処理を続けて呼ぶ台（hooks/tests/call.mjs）を使う
# - bb.sh で診断（B01）を始める試験は、プラグインの写し（staged）の bb.sh を使う。B01 は、一時のホームが OS のアカウントのホームと違うので
#   止まる。写しは、開始前の確かめを起こす先だけを台（hooks/tests/home.mjs）に替えてある
# 試験の外では使わない（ファイルを書かない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import atexit
import functools
import json
import os
import re
import shutil
import subprocess
import tempfile

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402

PLUGIN = os.path.dirname(_SCRIPTS)
HOOKS_REL = "hooks/hooks.json"
LAUNCHER = os.path.join(_SCRIPTS, "_shared", "launch", "launch.sh")
DRIVE = os.path.join(_SCRIPTS, "hooks", "tests", "drive.mjs")
CALL = os.path.join(_SCRIPTS, "hooks", "tests", "call.mjs")
# 起動の行の、種類と機能の ID
_LINE = re.compile(r'launch\.sh" (guard|lifecycle) "[^"]*/hooks/run\.mjs" ([a-z-]+) ')
# 一時のホームで起こすときの一時フォルダ（試験の一時のホームの外の、消えないフォルダ）。Git Bash の /tmp は、同じ利用者の MSYS の処理が
# ひとつも生きていないときに最初に起きた処理の環境（TMP・TEMP、無ければ USERPROFILE）で決まり、生きている間はほかの処理と共有される
STABLE_TEMP = tempfile.gettempdir()


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()
NODE = shutil.which("node", path=envpolicy.get("PATH"))


def load(plugin_root=PLUGIN):
    """フックの設定（辞書）"""
    with open(os.path.join(plugin_root, *HOOKS_REL.split("/")), "r", encoding="utf-8") as handle:
        return json.load(handle)


def handler(event, plugin_root=PLUGIN):
    """event の登録（1 件）"""
    return load(plugin_root)["hooks"][event][0]["hooks"][0]


def feature(event, plugin_root=PLUGIN):
    """event の (種類, 機能の ID)"""
    match = _LINE.search(handler(event, plugin_root)["command"])
    if match is None:
        raise AssertionError("フックの起動の行の形が違う: %s" % event)
    return match.group(1), match.group(2)


def hook_argv(event):
    """event のフックを、台から起こす引数の並び。環境には hook_env を使う"""
    return [NODE, DRIVE] + list(feature(event))


def stopped(code):
    """守りが、判定できずに止めたときの標準エラー。理由の符号の後ろに、共有の一覧（reasons.txt。1 行が「<符号> <直し方>」）の直し方が付く"""
    with open(os.path.join(_SCRIPTS, "_shared", "launch", "reasons.txt"), encoding="utf-8") as handle:
        return "[window-guard] blocked: %s\n" % next(line for line in handle.read().splitlines() if line.startswith(code + " "))


def launch_argv(event, plugin_root=PLUGIN):
    """event のフックを、ランチャーを通して起こす引数の並び（登録と同じく特権モードの bash で起こす）。plugin_root は、起こす写しの場所"""
    kind, name = feature(event)
    launcher, drive = [os.path.join(plugin_root, os.path.relpath(path, PLUGIN)).replace("\\", "/") for path in (LAUNCHER, DRIVE)]
    return [BASH, "-p", launcher, kind, drive, name, event]


def hook_env(home, base=None, **extra):
    """一時のホームでフックを起こす環境。base が無ければ最小の環境（envpolicy.child_env）に足す"""
    env = dict(envpolicy.child_env() if base is None else base)
    env.update({"DRIVE_HOME": home, "HOME": home.replace("\\", "/"), "USERPROFILE": home, "TMP": STABLE_TEMP, "TEMP": STABLE_TEMP,
                "CLAUDE_PLUGIN_ROOT": PLUGIN.replace("\\", "/")})
    env.update(extra)
    return dict((name, value) for name, value in env.items() if value is not None)


def run_hook(event, text, home, cwd=None, argv=None, timeout=120, **extra):
    """event のフックに text（文字列かバイト列）を渡して起こし、終わった処理（subprocess.CompletedProcess）を返す。cwd の既定は、ランチャーが
    移る先と同じく、プラグインの中（試験を起こした場所が一時のホームの上でも、結果が変わらない）"""
    data = text.encode("utf-8") if isinstance(text, str) else text
    done = subprocess.run(argv or hook_argv(event), input=data, env=hook_env(home, **extra), cwd=cwd or PLUGIN, capture_output=True, timeout=timeout)
    done.stdout = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    done.stderr = done.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    return done


@functools.lru_cache(maxsize=None)
def staged():
    """診断（B01）を始められる、プラグインの写しの根（プロセスに 1 つ。終わるときに消す）。写しの bb.sh は、環境変数 DRIVE_HOME（無ければ
    bb.sh のホーム）をアカウントのホームとみなす。ほかは配布物と同じ"""
    folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-staged-"))
    atexit.register(shutil.rmtree, folder, True)
    root = os.path.join(folder, "plugin")
    shutil.copytree(PLUGIN, root, ignore=shutil.ignore_patterns("__pycache__"))
    entry = os.path.join(root, "scripts", "entry", "bb.sh")
    with open(entry, "r", encoding="utf-8", newline="") as handle:
        parts = handle.read().split("/entry/node_version.mjs\"")
    if len(parts) != 2:
        raise AssertionError("bb.sh の、開始前の確かめを起こす所が 1 つでない: %d" % (len(parts) - 1))
    with open(entry, "w", encoding="utf-8", newline="") as handle:
        handle.write("/hooks/tests/home.mjs\"".join(parts))
    return root


def call(calls, system=None):
    """綴りの判定（[名前, 引数...] の並び）を 1 つの node で続けて呼び、結果の並びを返す。system は場所の綴りの規則（windows か posix）"""
    done = subprocess.run([NODE, CALL], input=json.dumps({"system": system, "calls": calls}), env=envpolicy.child_env(), capture_output=True,
                          encoding="utf-8", errors="replace", timeout=120)
    if done.returncode != 0:
        raise AssertionError("台の実行に失敗: %s %s" % (done.returncode, done.stderr[:600]))
    results = json.loads(done.stdout)
    if len(results) != len(calls):
        raise AssertionError("結果の数が違う: %d と %d" % (len(results), len(calls)))
    return results
