# 場所の決定（08-impl-contracts の 4.1〜4.3）。書き込みはしない（2.3）
# - ホーム側の基点・制御面・作業フォルダ・登録簿の場所と、canary-seen の場所（13-desktop-contracts の 4.1）
# - 基点の下の work・pending・control・registry のリンクの確かめ（LD-128 の (5) の L-5。bb.sh の bash の段が同じ確かめを先に行う）
# - データ面の基点の解決（4.2。git を呼ばない。除外の確認だけ呼び手が渡す関数を使う）
# - 対象・顧客のフォルダ名（4.3）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unicodedata

from core import envpolicy, gitshape, jsonio, names, safe_io, schema

# データ面の基点のリポジトリのルートからの相対（名前は core/names.py）
DATA_ROOT_RELATIVE = names.DATA_ROOT_RELATIVE
SLUG_MAX = 32
RESERVED_NAMES = tuple(["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(1, 10)] + ["lpt%d" % i for i in range(1, 10)])
_NON_SLUG = re.compile(r"[^a-z0-9]+")

# 除外の確認の関数（呼び手が渡す）の返り値
EXCLUDED = "excluded"
NOT_EXCLUDED = "not_excluded"
UNKNOWN = "unknown"

_PLUGIN_VERSION = []


# ---- プラグインの中の場所（__file__ の実体パスから求める。CLAUDE_PLUGIN_ROOT に頼らない）----


def scripts_root():
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def references_root():
    return os.path.dirname(scripts_root())


def plugin_root():
    return os.path.dirname(references_root())


def plugin_version():
    """.claude-plugin/plugin.json の version（読めなければ "unknown"）"""
    if not _PLUGIN_VERSION:
        version = "unknown"
        try:
            data = safe_io.read_json(os.path.join(plugin_root(), ".claude-plugin", "plugin.json"), max_bytes=65536)
            if isinstance(data, dict) and isinstance(data.get("version"), str) and data["version"]:
                version = data["version"][:64]
        except Exception:
            version = "unknown"
        _PLUGIN_VERSION.append(version)
    return _PLUGIN_VERSION[0]


# ---- ホーム側の基点（4.1）----


def home_base(deps):
    return safe_io.realpath(deps.home_base)


def control_dir(deps):
    return os.path.join(home_base(deps), "control")


def _sid(sid):
    if not schema.is_session_id(sid):
        raise ValueError("session_id の形が違う")
    return sid


def _run(run_id):
    if not schema.is_run_id(run_id):
        raise ValueError("run_id の形が違う")
    return run_id


def _nonce(nonce):
    if not schema.is_nonce(nonce):
        raise ValueError("nonce の形が違う")
    return nonce


def session_dir(deps, sid):
    return os.path.join(control_dir(deps), _sid(sid))


def window_path(deps, sid):
    return os.path.join(session_dir(deps, sid), "window.json")


def canary_path(deps, sid):
    return os.path.join(session_dir(deps, sid), "canary.json")


def nonce_dir(deps, sid):
    return os.path.join(session_dir(deps, sid), "nonce")


def witness_dir(deps, sid):
    return os.path.join(session_dir(deps, sid), "witness")


def nonce_path(deps, sid, nonce):
    return os.path.join(nonce_dir(deps, sid), jsonio.sha256_hex(_nonce(nonce)) + ".json")


def witness_path(deps, sid, nonce):
    return os.path.join(witness_dir(deps, sid), jsonio.sha256_hex(_nonce(nonce)) + ".json")


def hook_log_path(deps, sid):
    return os.path.join(session_dir(deps, sid), "hook.jsonl")


def probe_pid_path(deps, sid):
    return os.path.join(session_dir(deps, sid), "probe.pid")


def global_stop_path(deps):
    return os.path.join(control_dir(deps), "STOP")


def session_stop_path(deps, sid):
    return os.path.join(session_dir(deps, sid), "STOP")


def seal_path(deps, sid):
    """封印（LD-87）。B03 が診断区間を始めるときに置き、診断区間を終えても消さない。SessionEnd のフックが sealed-ended へ移す"""
    return os.path.join(session_dir(deps, sid), "seal.json")


def sealed_ended_dir(deps):
    return os.path.join(home_base(deps), "sealed-ended")


def sealed_ended_path(deps, sid):
    """終わったセッションの封印（SessionStart の resume のフックが control/{sid}/seal.json へ戻す。自動では消さない）"""
    return os.path.join(sealed_ended_dir(deps), _sid(sid) + ".json")


def pending_dir(deps):
    return os.path.join(home_base(deps), "pending")


def pending_path(deps, nonce):
    return os.path.join(pending_dir(deps), jsonio.sha256_hex(_nonce(nonce)) + ".json")


def shared_dir(deps):
    return os.path.join(home_base(deps), "shared")


def shared_locks_dir(deps):
    return os.path.join(shared_dir(deps), "locks")


def shared_rate_dir(deps):
    return os.path.join(shared_dir(deps), "rate")


def git_empty_root(deps):
    """tree/git_ro が git の版と対象の設定を git に読ませるときの作業用の空のフォルダの置き場所（LD-99 の (1)。呼び出しごとに
    この下に新しいフォルダを作り、使い終えたら消す。対象の中・対象の .git の中には作らない）"""
    return os.path.join(shared_dir(deps), "git-empty")


def work_root(deps):
    return os.path.join(home_base(deps), "work")


def work_dir(deps, run_id):
    return os.path.join(work_root(deps), _run(run_id))


def inbox_dir(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "inbox")


def workspace_dir(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "workspace")


def packets_dir(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "packets")


def tmp_dir(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "tmp")


def venv_dir(deps, run_id):
    return os.path.join(work_dir(deps, run_id), ".venv")


def venv_json_path(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "venv.json")


def state_json_path(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "state.json")


def canary_ran_path(deps, run_id):
    return os.path.join(work_dir(deps, run_id), "canary.ran")


# ---- canary-seen の場所（13-desktop-contracts の 4.1。pending のある基点の下）----
CANARY_SEEN_DIR = "canary-seen"
_ROOT_SHA256 = re.compile(r"[0-9a-f]{64}")


def canary_seen_dir(deps, sid):
    return os.path.join(session_dir(deps, sid), CANARY_SEEN_DIR)


def canary_seen_path(deps, sid, plugin_root_sha256):
    """canary-seen（bb.canary-seen/1）。名前はプラグインのルートの正規化した綴りの SHA-256"""
    if not isinstance(plugin_root_sha256, str) or not _ROOT_SHA256.fullmatch(plugin_root_sha256):
        raise ValueError("plugin_root_sha256 の形が違う")
    return os.path.join(canary_seen_dir(deps, sid), plugin_root_sha256 + ".json")


def registry_dir(deps):
    return os.path.join(home_base(deps), "registry")


def registry_targets_dir(deps):
    return os.path.join(registry_dir(deps), "targets")


def registry_locks_dir(deps):
    return os.path.join(registry_dir(deps), "locks")


def registry_target_path(deps, target_key):
    if not schema.is_target_key(target_key):
        raise ValueError("target_key の形が違う")
    return os.path.join(registry_targets_dir(deps), target_key + ".json")


def roots(deps, data_root=None, target_realpath=None):
    """書き込みを許す基点（ホーム側の基点とデータ面の基点）と、拒む領域（対象）"""
    return safe_io.Roots([home_base(deps), data_root], deny=[target_realpath] if target_realpath else [])


def home_in_target(deps, target_realpath):
    """ホーム側の基点が対象の配下にあるか（INV-46。あれば状態をどこにも置けない）"""
    return safe_io.is_within(home_base(deps), safe_io.realpath(target_realpath))


# ---- 対象と顧客のフォルダ名（4.3）----


def target_key(target_realpath):
    """対象の実体パスを normcase した文字列の SHA-256"""
    return jsonio.sha256_hex(os.path.normcase(safe_io.realpath(target_realpath)))


def customer_key(name):
    return jsonio.sha256_hex(unicodedata.normalize("NFC", name))


def _ascii_lower(text):
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in text)


def slug(text):
    """NFC → 英大文字を小文字に → 小文字の英数字以外を - に → 連続を 1 つに → 前後の - を除く → 32 文字で切る。
    空と Windows の予約名（拡張子つきを含む）は前に x- を付ける"""
    value = _ascii_lower(unicodedata.normalize("NFC", text))
    value = _NON_SLUG.sub("-", value).strip("-")[:SLUG_MAX]
    if value == "":
        return "x-"
    for reserved in RESERVED_NAMES:
        if value == reserved or value.startswith(reserved + "-"):
            return "x-" + value
    return value


def target_dir_name(target_realpath, key=None):
    key = key or target_key(target_realpath)
    base = os.path.basename(safe_io.realpath(target_realpath).rstrip("\\/")) or "root"
    return "%s-%s" % (slug(base), key[:8])


def customer_dir_name(name):
    return "%s-%s" % (slug(name), customer_key(name)[:8])


def target_dir(data_root, target_realpath, key=None, customer_name=None):
    """{データ面の基点}/targets/{対象名} か {データ面の基点}/customers/{顧客名}/targets/{対象名}"""
    name = target_dir_name(target_realpath, key)
    if customer_name is None:
        return os.path.join(data_root, "targets", name)
    return os.path.join(data_root, "customers", customer_dir_name(customer_name), "targets", name)


# ---- データ面の基点の解決（4.2）----


def find_repo_root(cwd, boundary=None):
    """cwd から上へ .git を lstat で探す（LD-97 の (2)・LD-99 の (4)。tree/git_ro と同じ core/gitshape.discover を使い、写しを
    持たない）。(ルート, 理由) を返す:
    - 各段で、先にその段のフォルダ自身が bare の形（HEAD が種類・中身によらずあり、objects と refs か commondir がある）なら
      (None, "bare_repository")
    - たどる段のフォルダか .git がリンク・junction なら (None, "link_in_path")
    - 最初に見つかった .git を厳しい形（HEAD・共有のフォルダの objects と refs・gitfile と commondir の正規の形の値）でだけ
      受け入れ、受け入れたら (ルート, "found")。受け入れなければ、上へ続けずに (None, "invalid_git_dir")
    - boundary を渡すとそのフォルダより上は見ない（試験で一時フォルダの外のリポジトリを拾わないための境）。見つからなければ
      (None, "no_repo")
    - たどる段のフォルダか .git を lstat できなければ OSError（呼び手が止める。storage_cwd は終了コード 13）"""
    found = gitshape.discover(cwd, boundary=boundary, linked_dirs=lambda path: safe_io.is_link_like(path))
    if found.status == gitshape.UNREADABLE and found.label in (".", ".git"):
        raise OSError("リポジトリの探索の経路を確かめられません")
    if found.status == gitshape.FOUND:
        return found.root, "found"
    if found.status == gitshape.BARE:
        return None, "bare_repository"
    if found.status == gitshape.LINKED_DIR or (found.status == gitshape.LINK and found.label == ".git"):
        return None, "link_in_path"
    if found.status == gitshape.NONE:
        return None, "no_repo"
    return None, "invalid_git_dir"


# ---- 実体パスにする前の経路のリンクの検査（LD-71）----
# 保存先の場所は実体パスで決めるが、リンクの検査は実体パスにする前の経路で行う（実体パスにするとリンクが消える）。
# - cwd（本番は os.getcwd() の絶対パス）: cmd・PowerShell から junction の中で起動した Windows では junction が残る
# - 環境変数 PWD（呼び出し元の bash の論理パス）: POSIX の os.getcwd() は物理パスを返し、Git Bash も子プロセスの作業ディレクトリを
#   実体パスにして渡すので、bash で辿ったリンクは PWD にだけ残る
# PWD は、その実体パスが cwd の実体パスと同じディレクトリを指すときだけ採る。偽りの PWD は保存先をホームの側にしか動かせない
PWD_VAR = "PWD"


def adopt_pwd(cwd, pwd):
    """リンクの検査に採る PWD の絶対パス。無い・空・文字列でない・相対パス・読めない・実体パスが cwd の実体パスと違う → None"""
    if not isinstance(pwd, str) or not pwd or not os.path.isabs(pwd):
        return None
    try:
        if not os.path.isdir(pwd) or not safe_io.same_path(pwd, cwd):
            return None
        return os.path.abspath(pwd)
    except (OSError, ValueError):
        return None


def has_link_in_path(path, boundary=None):
    """path から find_repo_root と同じ範囲（見つかったリポジトリのルートまで。無ければ最上位か boundary まで）にリンク・junction があるか"""
    return find_repo_root(path, boundary)[1] == "link_in_path"


def storage_cwd(deps, cwd, boundary=None):
    """resolve_data_root に渡す作業ディレクトリ（4.2 の 2・LD-71）。cwd は実体パスにする前の作業ディレクトリ。
    cwd の経路か、採った PWD（Deps.env）の経路にリンクがあれば、その経路を返す（resolve_data_root は link_in_path でホーム側）。
    無ければ cwd の実体パスを返す（除外・入れ子・対象との関係などの判定は実体パスのままで、順序と結果を変えない）。
    cwd の経路を調べられなければ OSError（呼び手が止める）。PWD の経路を調べられなければ PWD を使わない"""
    given = os.path.abspath(cwd)
    if has_link_in_path(given, boundary):
        return given
    env = deps.env if isinstance(deps.env, dict) else {}
    pwd = adopt_pwd(given, envpolicy.get(PWD_VAR, env))
    if pwd is not None:
        try:
            if has_link_in_path(pwd, boundary):
                return pwd
        except (OSError, ValueError):
            pass
    return safe_io.realpath(given)


def _related(a, b):
    return safe_io.is_within(a, b) or safe_io.is_within(b, a)


def _home_decision(deps, reason, repo_root=None):
    return {
        "data_root": home_base(deps),
        "kind": "home",
        "repo_root": repo_root,
        "reason": reason,
        "notice": reason in ("not_excluded", "exclusion_unknown", "link_in_path", "fixed_invalid"),
    }


def _impossible(reason):
    return {"data_root": None, "kind": None, "repo_root": None, "reason": reason, "notice": True}


def resolve_data_root(deps, cwd, target_realpath, check_excluded=None, boundary=None):
    """4.2 の 1〜6。check_excluded(repo_root) は EXCLUDED・NOT_EXCLUDED・UNKNOWN を返す関数（preflight が git_ro で作る）"""
    target_real = safe_io.realpath(target_realpath)
    if home_in_target(deps, target_real):
        return _impossible("home_in_target")
    root, why = find_repo_root(cwd, boundary)
    if root is None:
        return _home_decision(deps, why)
    root_real = safe_io.realpath(root)
    if _related(root_real, target_real):
        return _home_decision(deps, "repo_is_target", root_real)
    state = UNKNOWN
    if check_excluded is not None:
        try:
            state = check_excluded(root_real)
        except Exception:
            state = UNKNOWN
    if state == EXCLUDED:
        data_root = os.path.join(root_real, *DATA_ROOT_RELATIVE)
        if safe_io.is_within(safe_io.realpath(data_root), target_real):
            return _home_decision(deps, "repo_is_target", root_real)
        return {"data_root": data_root, "kind": "repo", "repo_root": root_real, "reason": "excluded", "notice": False}
    if state == NOT_EXCLUDED:
        return _home_decision(deps, "not_excluded", root_real)
    return _home_decision(deps, "exclusion_unknown", root_real)


def _fixed_repo_still_valid(fixed_data_root, target_real, check_excluded):
    parts = list(DATA_ROOT_RELATIVE)
    repo_root = fixed_data_root
    for expected in reversed(parts):
        head, tail = os.path.split(repo_root)
        if os.path.normcase(tail) != os.path.normcase(expected):
            return None
        repo_root = head
    if not safe_io.is_dir_nofollow(repo_root):
        return None
    root, why = find_repo_root(repo_root)
    if root is None or not safe_io.same_path(root, repo_root):
        return None
    if os.path.normcase(safe_io.realpath(repo_root)) != os.path.normcase(os.path.abspath(repo_root)):
        return None
    if _related(safe_io.realpath(repo_root), target_real):
        return None
    if check_excluded is None:
        return None
    try:
        if check_excluded(safe_io.realpath(repo_root)) != EXCLUDED:
            return None
    except Exception:
        return None
    return safe_io.realpath(repo_root)


def decide_data_root(deps, cwd, target_realpath, check_excluded=None, fixed=None, boundary=None):
    """4.2 の 1〜7。fixed は登録簿に固定した {"data_root", "data_root_kind"}（無ければ None）。
    固定した場所が条件を外れたら使わず、警告（warnings に fixed_invalid と元の場所）を付けて今の決定を使う（LD-40）"""
    current = resolve_data_root(deps, cwd, target_realpath, check_excluded, boundary)
    current["warnings"] = []
    current["fixed_used"] = False
    if not fixed:
        return current
    target_real = safe_io.realpath(target_realpath)
    if current["kind"] is None:
        return current
    kind = fixed.get("data_root_kind")
    fixed_root = fixed.get("data_root")
    if kind == "home" and fixed_root and safe_io.same_path(fixed_root, home_base(deps)):
        decision = _home_decision(deps, "fixed")
        decision["warnings"] = []
        decision["fixed_used"] = True
        return decision
    if kind == "repo" and fixed_root:
        repo_root = _fixed_repo_still_valid(os.path.abspath(fixed_root), target_real, check_excluded)
        if repo_root is not None:
            return {
                "data_root": os.path.join(repo_root, *DATA_ROOT_RELATIVE),
                "kind": "repo",
                "repo_root": repo_root,
                "reason": "fixed",
                "notice": False,
                "warnings": [],
                "fixed_used": True,
            }
    current["warnings"] = [{"code": "fixed_invalid", "previous": safe_io.to_slash(fixed_root or "")}]
    current["notice"] = True
    return current


# ---- 基点の下のフォルダ（LD-128 の (5) の L-5。bb.sh の bash の段も同じ確かめを先に行う）----
# 基点の下の、無いかリンクでないフォルダであることを求める場所（bb.sh の BB_BASE_SUBDIRS と同じ並び）
BASE_SUBDIRS = ("work", "pending", "control", "registry")


def base_dirs_problem(base):
    """LD-128 の (5) の L-5: 基点の下の work・pending・control・registry のどれかが、リンクかフォルダでない物か（無いのはよい）"""
    for name in BASE_SUBDIRS:
        path = os.path.join(base, name)
        if safe_io.exists(path) and not safe_io.is_dir_nofollow(path):
            return True
    return False
