# 環境変数の方針
# 環境変数を読むのはこのモジュールだけ（os.environ・os.getenv の使用は AST で検査される）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os

from core import netspell

# 読んでよい名前。CLAUDE_PLUGIN_ROOT は hooks/guard.py の ENTRY の照合だけに使う。
# PWD（呼び出し元の bash の論理パス）は保存先のリンクの検査（core/paths.py の storage_cwd）だけに使う（CHILD_BASE には足さない）
# CLAUDE_CODE_REMOTE（クラウドのセッションの印）は B01 の面の判定（SURFACE_UNSUPPORTED。止める向き）だけに使う
# CLAUDE_CONFIG_DIR（Claude Code の設定のフォルダ）は B01 の残った封印の数え方（entry/dispatch.py の _projects_dirs）で、会話の記録の
# 更新時刻を見る場所を足すだけに使う（中身は読まず、ホームから下の綴りのリンクとその下のリンクはたどらない。使えない綴り・ネットワークや
# 装置の場所・ホームの外なら、その場所に触れずに数えない側に倒す。セッションの始まりのフックの知らせと同じ数え方）
READ_ALLOWED = (
    "HOME",
    "USERPROFILE",
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_ENTRYPOINT",
    "PWD",
    "CLAUDE_CODE_REMOTE",
    "CLAUDE_CONFIG_DIR",
)
HOOK_ONLY_ALLOWED = ("CLAUDE_PLUGIN_ROOT",)

# 起動の直後に消す集合（大文字と小文字の両方。比較は大文字にそろえて行う）
SCRUB_EXACT = ("BASH_ENV", "ENV")
SCRUB_PREFIXES = ("SSL_CERT_", "LD_", "DYLD_", "GIT_")
SCRUB_SUFFIXES = ("_PROXY",)

# 子プロセスに渡す最小の環境の元（git の設定の探索に HOME・USERPROFILE が要る）
CHILD_BASE = ("PATH", "HOME", "USERPROFILE")
# Windows の動作に要る変数（危険な上書きの集合とは別の扱いで、子プロセスにそのまま引き継ぐ）
# 外すと Windows の部品が %SystemDrive% などを展開できず、cwd に「%SystemDrive%」のフォルダを作ってキャッシュを書く
# （試験の cwd がプラグインの木やリポジトリの直下なら、そこを書き換える。git の cwd は対象なので対象への書き込みになる）
# 子プロセスへの引き継ぎだけに読み、判定には使わない
WINDOWS_RUNTIME = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT")
# GIT_ で始まる変数のうち、git 用に固定して渡してよいものと、その固定の値（起動の直後に消す集合からの除外）
# 初めの 3 つは、git に対話させず・ページャを使わせず・システムの設定を読ませない固定の環境。GIT_ALLOW_PROTOCOL=none と
# GIT_NO_LAZY_FETCH=1 は、部分クローンの遅延取得が対象の .git/config の命令を実行する経路を塞ぐ。どれも決まった値のときだけ渡せる
CHILD_GIT_FIXED = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_PAGER": "cat",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_ALLOW_PROTOCOL": "none",
    "GIT_NO_LAZY_FETCH": "1",
}
# GIT_CEILING_DIRECTORIES は、tree/git_ro が確かめた値（確かめた根か作業用のフォルダの親）を child_env の
# git_ceiling で渡すときだけ渡せる（extra では渡せない）。値は ceiling_allowed の形に限る
CHILD_GIT_CEILING = "GIT_CEILING_DIRECTORIES"

# 危険な上書きの集合（TARGET_ENV_OVERRIDE。読み込み先・接続先を変える変数〔PATH・PYTHON*・LD_*・*_PROXY など〕に、HOME・USERPROFILE と
# CLAUDE_ で始まる変数を足した）。さらに、フックの bash を乗っ取る経路（環境の関数〔BASH_FUNC_*〕・SHELLOPTS・BASHOPTS・PS4）を足した
# 集合はこの定数 1 か所に置く
DANGEROUS_OVERRIDE_EXACT = ("PATH", "BASH_ENV", "ENV", "NODE_OPTIONS", "HOME", "USERPROFILE", "SHELLOPTS", "BASHOPTS", "PS4")
DANGEROUS_OVERRIDE_PREFIXES = ("PYTHON", "CLAUDE_", "LD_", "DYLD_", "GIT_", "SSL_CERT_", "BASH_FUNC_")
DANGEROUS_OVERRIDE_SUFFIXES = ("_PROXY",)
# 診断区間を始めない条件のうち、フックの python の段が自分の環境で確かめる名前と印の文字。
# BASH_ENV・ENV（B・E）はフックの入口（hooks/run.mjs）が確かめる（python を起こすときには外してあるため）
HOOK_ENV_FLAGS = (("F", "BASH_FUNC_", True), ("S", "SHELLOPTS", False), ("O", "BASHOPTS", False), ("P", "PS4", False))
# canary の段で、フックの Node.js の段（hooks/places.mjs の pathMarked）が足す、フックの環境の PATH の印（空・相対の項目か、綴りに . か .. の段がある項目か、入り口の作業ディレクトリ・
# CLAUDE_PROJECT_DIR・入力の cwd の下の項目か、仮想環境の中の項目がある。フックの設定の command は PATH で bash を探さないが、bb.sh を起こす
# モデルの命令の bash は PATH で探すので、そこに置かれた bash が bb.sh より先に動き得る）。B03 は canary の記録の env_flags が空のときだけ合格
HOOK_PATH_FLAG = "R"
# bb.sh が環境を除くより前に数えた、bb.sh を起動した Bash の道具の環境の印。bb.sh は印の文字ごとに
# BB_TOOL_ENV_<文字> という名前の変数を作る（受け継いだ同じ名前は先に消す）。ここでは名前の有無だけを見る（値は読まない）
ENTRY_ENV_PREFIX = "BB_TOOL_ENV_"
ENTRY_ENV_LETTERS = "BEFSOP"
# 印の文字が表す変数の名前（B03 の表示に名前だけを並べる。値は出さない）
ENTRY_ENV_NAMES = (("B", "BASH_ENV"), ("E", "ENV"), ("F", "BASH_FUNC_*（環境の関数）"), ("S", "SHELLOPTS"), ("O", "BASHOPTS"), ("P", "PS4"))


def _environ(environ):
    return os.environ if environ is None else environ


def _match(name, exact, prefixes, suffixes):
    upper = name.upper()
    if upper in exact:
        return True
    for prefix in prefixes:
        if upper.startswith(prefix):
            return True
    for suffix in suffixes:
        if upper.endswith(suffix):
            return True
    return False


def is_scrub_target(name):
    """起動の直後に消す変数か"""
    return _match(name, SCRUB_EXACT, SCRUB_PREFIXES, SCRUB_SUFFIXES)


def is_dangerous_override(name):
    """対象の設定の env が上書きすると開始しない変数か（TARGET_ENV_OVERRIDE）"""
    return _match(name, DANGEROUS_OVERRIDE_EXACT, DANGEROUS_OVERRIDE_PREFIXES, DANGEROUS_OVERRIDE_SUFFIXES)


def scrub(environ=None):
    """危険な変数を環境から消し、消した名前（値は返さない）を昇順で返す"""
    env = _environ(environ)
    removed = []
    for name in list(env.keys()):
        if is_scrub_target(name):
            try:
                del env[name]
            except KeyError:
                continue
            removed.append(name)
    return sorted(removed)


def get(name, environ=None):
    """許可名の変数を読む。許可名の外は ValueError"""
    if name not in READ_ALLOWED:
        raise ValueError("読み取りを許可していない環境変数: " + name)
    return _environ(environ).get(name)


def get_plugin_root(environ=None):
    """フックの ENTRY の照合にだけ使う"""
    return _environ(environ).get(HOOK_ONLY_ALLOWED[0])


def hook_env_flags(environ=None):
    """フックの環境に HOOK_ENV_FLAGS の名前があれば、その印の文字を決まった順に並べて返す（無ければ空。値は読まない）"""
    names = [name.upper() for name in _environ(environ).keys()]
    flags = ""
    for flag, name, prefix in HOOK_ENV_FLAGS:
        if any(item.startswith(name) if prefix else item == name for item in names):
            flags += flag
    return flags


def entry_env_flags(environ=None):
    """bb.sh が渡した印（BB_TOOL_ENV_<文字> の名前）と、この処理の環境の F・S・O・P（bash は環境から取り込んだ
    関数・SHELLOPTS・BASHOPTS・PS4 を子へ渡し直す）を合わせ、印の文字を ENTRY_ENV_LETTERS の順に並べて返す（無ければ空。値は読まない）"""
    names = set(name.upper() for name in _environ(environ).keys())
    found = set(letter for letter in ENTRY_ENV_LETTERS if ENTRY_ENV_PREFIX + letter in names)
    found.update(hook_env_flags(environ))
    return "".join(letter for letter in ENTRY_ENV_LETTERS if letter in found)


def entry_env_names(flags):
    """印の文字の並びを、変数の名前の並びにする（表示用。値は含めない）"""
    return [name for letter, name in ENTRY_ENV_NAMES if letter in (flags or "")]


def allowed_env(environ=None):
    """許可名だけの写し（Deps.env の既定）"""
    env = _environ(environ)
    return dict((name, env[name]) for name in READ_ALLOWED if name in env)


def _is_windows(windows):
    return os.name == "nt" if windows is None else bool(windows)


def _upper_view(env):
    # Windows の環境変数の名前は大文字小文字を区別しない（os.environ は区別しないが、渡された dict は区別する）
    return dict((name.upper(), value) for name, value in env.items())


def windows_runtime(environ=None, windows=None):
    """Windows のときの WINDOWS_RUNTIME の値。environ に無い名前は元の環境（os.environ）から引き継ぐ。Windows でなければ空"""
    if not _is_windows(windows):
        return {}
    result = {}
    sources = [os.environ] if environ is None else [os.environ, environ]
    for source in sources:
        view = _upper_view(source)
        for name in WINDOWS_RUNTIME:
            if view.get(name):
                result[name] = view[name]
    return result


def ceiling_allowed(value, windows=None):
    """GIT_CEILING_DIRECTORIES に渡してよい値か: 文字列の絶対パス（Windows はドライブつき）で、正規化した形のまま。
    一覧の区切りの文字（os.pathsep）・制御文字・ネットワークや装置の場所の綴りを含まない"""
    if not isinstance(value, str) or not value or not os.path.isabs(value):
        return False
    if _is_windows(windows) and not os.path.splitdrive(value)[0]:
        return False
    if os.pathsep in value or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    if netspell.path_network(value):
        return False
    return os.path.normpath(value) == value


def child_env(extra=None, environ=None, windows=None, git_ceiling=None):
    """子プロセスに渡す最小の環境（CHILD_BASE と、Windows では WINDOWS_RUNTIME）。
    extra に危険な変数があれば ValueError（git 用の固定の変数は CHILD_GIT_FIXED の値のときだけ渡せる）。
    git_ceiling は tree/git_ro が確かめた GIT_CEILING_DIRECTORIES の値（ceiling_allowed の形でなければ ValueError。None は付けない）"""
    env = _environ(environ)
    view = _upper_view(env) if _is_windows(windows) else env
    result = dict((name, view[name]) for name in CHILD_BASE if name in view)
    result.update(windows_runtime(environ, windows))
    for name, value in (extra or {}).items():
        if not isinstance(value, str):
            raise ValueError("環境変数の値は文字列に限る: " + name)
        if is_scrub_target(name) and CHILD_GIT_FIXED.get(name) != value:
            raise ValueError("子プロセスに渡せない環境変数: " + name)
        result[name] = value
    if git_ceiling is not None:
        if not ceiling_allowed(git_ceiling, windows):
            raise ValueError("子プロセスに渡せない環境変数の値: " + CHILD_GIT_CEILING)
        result[CHILD_GIT_CEILING] = git_ceiling
    return result
