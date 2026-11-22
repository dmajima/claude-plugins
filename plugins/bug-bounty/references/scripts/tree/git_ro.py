# git の読み取り専用の呼び出し表（08-impl-contracts の 2.1 の 7・2.3・4.2、INV-43、LD-46〔U-09〕、AC-02 (vii)・AC-55）
# - git を起動するのはこのモジュールだけ。呼び出しは表（CALLS）の ID と検査した引数だけで作り、任意の引数の git は作らない
# - 全命令に GLOBAL_FLAGS（--no-optional-locks・-c core.fsmonitor=false・-c core.pager=cat）を付ける（LD-46）
# - --no-ext-diff・--no-textconv は diff の機構を持つ命令（DIFF_FLAG_COMMANDS）にだけ付ける。ほかの命令
#   （NO_DIFF_FLAG_COMMANDS）は受け付けない。status に付けるなら --ignore-submodules=all も付ける（LD-46）
# - 実機の確認（2026-11-23・git 2.41.0.windows.2・workspace/tmp/t106-ld46/）で、固定のフラグでは止まらない経路が 3 つあった
#   (1) status・diff・diff-files・diff-index は作業ツリーの内容を読み直すとき、対象の .git/config の filter.<名前>.clean を実行する
#       → 表に入れない（WORKTREE_CONTENT_COMMANDS）。tree_guard は status の代わりに ls-files -s と自前のハッシュを使う
#   (2) log・show は log.showSignature=true のとき gpg.program を実行する → --no-show-signature を必須にする
#   (3) 部分 clone の遅延取得は、対象の .git/config の remote.<名前>.uploadpack などを実行する（rev-parse <oid>^{commit}・
#       merge-base --is-ancestor・cat-file で確認）→ LD-53: 環境に GIT_ALLOW_PROTOCOL=none と GIT_NO_LAZY_FETCH=1
#       （-c protocol.allow=never は対象の protocol.<名前>.allow=always に負ける。GIT_NO_LAZY_FETCH は git 2.44 以降で有効）
# - safe.directory で止められたときは上書きせず UNSAFE_REPOSITORY として返す（呼び手が「検査不能」にする。INV-43）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import subprocess
import threading

from core import envpolicy, paths, safe_io

# ---- 固定のフラグと環境 ----

GLOBAL_FLAGS = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.pager=cat")
DIFF_FLAGS = ("--no-ext-diff", "--no-textconv")
STATUS_FLAGS = ("--ignore-submodules=all",)
SIGNATURE_FLAGS = ("--no-show-signature",)

# 子プロセスの git に固定で渡す環境（envpolicy.child_env の extra。GIT_ で始まるものは envpolicy.CHILD_GIT_FIXED と同じ値）。
# GIT_ALLOW_PROTOCOL・GIT_NO_LAZY_FETCH は LD-53。LC_ALL=C は git の失敗の文言を英語にそろえるため
FIXED_ENV = (
    ("GIT_TERMINAL_PROMPT", "0"),
    ("GIT_PAGER", "cat"),
    ("GIT_CONFIG_NOSYSTEM", "1"),
    ("GIT_ALLOW_PROTOCOL", "none"),
    ("GIT_NO_LAZY_FETCH", "1"),
    ("LC_ALL", "C"),
)

# 実機で --no-ext-diff・--no-textconv を受け付けた命令（diff の機構を持つ）
DIFF_FLAG_COMMANDS = frozenset(("log", "show", "diff", "diff-files", "diff-index", "diff-tree", "rev-list"))
# 受け付けない命令（実機で終了 129「unknown option」。rev-parse は終了 0 のまま 2 つを出力に混ぜる）。LD-46 の一覧
NO_DIFF_FLAG_COMMANDS = frozenset(
    ("status", "ls-files", "rev-parse", "check-ignore", "merge-base", "cat-file", "config", "for-each-ref", "ls-tree", "symbolic-ref")
)
# 作業ツリーの内容を読み直し、対象の .git/config の filter を実行し得る命令（固定のフラグで止まらない）。表に入れない
WORKTREE_CONTENT_COMMANDS = frozenset(("status", "diff", "diff-files", "diff-index"))
# 署名の検証で gpg.program を実行し得る命令（--no-show-signature が要る）
SIGNATURE_COMMANDS = frozenset(("log", "show"))
# 表に置いてよい命令（読み取りだけ）
READ_SUBCOMMANDS = (DIFF_FLAG_COMMANDS | NO_DIFF_FLAG_COMMANDS) - WORKTREE_CONTENT_COMMANDS
# 表に置いてはならない引数（内容の変換・外部の実行・サブモジュールの再帰）
FORBIDDEN_ARGS = frozenset(
    ("--ext-diff", "--textconv", "--filters", "--show-signature", "--recurse-submodules", "--upload-pack", "--receive-pack", "--exec")
)
# 呼び出しごとの -c で上書きしてはならない設定（固定のフラグの値）
PROTECTED_CONFIG = frozenset(("core.fsmonitor", "core.pager"))

TIMEOUT_S = 30
OUT_LIMIT = 32 * 1024 * 1024
ERR_LIMIT = 64 * 1024
ERR_KEEP = 4096

# ---- 結果の種類 ----

OK = "ok"
FAILED = "failed"
UNSAFE_REPOSITORY = "unsafe_repository"
NOT_REPOSITORY = "not_repository"
GIT_MISSING = "git_missing"
UNSAFE_GIT_PATH = "unsafe_git_path"
TIMEOUT = "timeout"
OUTPUT_LIMIT = "output_limit"
EXEC_ERROR = "exec_error"

# ---- 引数の形（オプションに見える値・リビジョンの記法・パスの指定の魔法を通さない）----

_REV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,127}")
_HEX_PREFIX = re.compile(r"[0-9a-f]{4,64}")
_RELPATH = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._/-]{0,255}")


def _valid_rev(value):
    if not isinstance(value, str) or not _REV.fullmatch(value):
        return False
    if ".." in value or "//" in value or "/." in value:
        return False
    return not value.endswith((".", "/", ".lock"))


def _valid_hex_prefix(value):
    return isinstance(value, str) and bool(_HEX_PREFIX.fullmatch(value))


def _valid_relpath(value):
    if not isinstance(value, str) or not _RELPATH.fullmatch(value):
        return False
    parts = value.split("/")
    if parts[-1] == "":
        parts = parts[:-1]
    return bool(parts) and all(part not in ("", ".", "..") for part in parts)


PARAM_KINDS = {"rev": _valid_rev, "hex_prefix": _valid_hex_prefix, "relpath": _valid_relpath}
_SAMPLE = {"rev": "HEAD", "hex_prefix": "abcd", "relpath": "x"}


class Call(object):
    """呼び出し表の 1 行。params は (引数の形, 書式) の組。ok_codes は「完了」と扱う終了コード"""

    __slots__ = ("call_id", "sub", "fixed", "params", "ok_codes", "config", "purpose")

    def __init__(self, call_id, sub, fixed=(), params=(), ok_codes=(0,), config=(), purpose=""):
        self.call_id = call_id
        self.sub = sub
        self.fixed = tuple(fixed)
        self.params = tuple(params)
        self.ok_codes = tuple(ok_codes)
        self.config = tuple(config)
        self.purpose = purpose


# 0.1.0 の呼び出し表。diff の機構を持つ命令と作業ツリーの内容を読み直す命令は使わない
CALLS = dict(
    (call.call_id, call)
    for call in (
        Call("toplevel", "rev-parse", ("--show-toplevel",), purpose="作業ツリーの最上位（tree_guard・B04）"),
        Call("git_dir", "rev-parse", ("--absolute-git-dir",), purpose="git のフォルダ（tree_guard）"),
        Call("common_dir", "rev-parse", ("--git-common-dir",), purpose="共有の git のフォルダ。相対で返ることがある（tree_guard・除外の確認）"),
        Call("head", "rev-parse", ("--verify", "-q", "HEAD"), ok_codes=(0, 1), purpose="HEAD（1 は最初のコミットの前）"),
        Call("is_shallow", "rev-parse", ("--is-shallow-repository",), purpose="浅い clone か（版確認）"),
        Call(
            "rev_commit",
            "rev-parse",
            ("--verify", "-q"),
            params=(("rev", "{}^{{commit}}"),),
            ok_codes=(0, 1),
            purpose="版の識別子をコミットに解く（版確認。1 は解けない・曖昧）",
        ),
        Call("disambiguate", "rev-parse", (), params=(("hex_prefix", "--disambiguate={}"),), purpose="短縮 SHA の候補（版確認）"),
        Call(
            "is_ancestor",
            "merge-base",
            ("--is-ancestor",),
            params=(("rev", "{}"), ("rev", "{}")),
            ok_codes=(0, 1),
            purpose="祖先関係（0 は祖先か同一・1 は祖先でない）",
        ),
        Call("index_entries", "ls-files", ("-z", "-s"), purpose="索引の内容（モード・blob・段・パス）"),
        Call("untracked", "ls-files", ("-z", "--others", "--exclude-standard"), purpose="未追跡の一覧（無視は除く）"),
        Call("tracked_under", "ls-files", ("-z", "--"), params=(("relpath", "{}"),), purpose="パスの下の追跡済みのファイル（除外の確認）"),
        Call(
            "check_ignore",
            "check-ignore",
            ("-v", "--"),
            params=(("relpath", "{}"),),
            ok_codes=(0, 1),
            config=("-c", "core.quotePath=false"),
            purpose="除外の出どころ（除外の確認。-q と -v は同時に使えない）",
        ),
        Call(
            "remote_url",
            "config",
            ("--get", "remote.origin.url"),
            ok_codes=(0, 1),
            purpose="remote.origin.url（scope の target.remote。userinfo を除いて返す）",
        ),
    )
)


class RawResult(object):
    """実行器の返り値。kind は実行の段の失敗（None は git が終わった）"""

    __slots__ = ("code", "out", "err", "kind")

    def __init__(self, code, out, err, kind=None):
        self.code = code
        self.out = out
        self.err = err
        self.kind = kind


class GitResult(object):
    """run の返り値。kind が OK のときだけ out を使う"""

    __slots__ = ("call_id", "argv", "code", "out", "err", "kind")

    def __init__(self, call_id, argv, code, out, err, kind):
        self.call_id = call_id
        self.argv = argv
        self.code = code
        self.out = out
        self.err = err
        self.kind = kind

    @property
    def ok(self):
        return self.kind == OK

    def summary(self):
        """記録と封筒に出してよい形（出力の本文と標準エラーを含めない）"""
        return {"call": self.call_id, "kind": self.kind, "code": self.code}


def build_argv(call, params=()):
    """git に渡す引数（実行ファイルの後ろ）を組み立てる。形の違う引数は ValueError"""
    params = tuple(params)
    if len(params) != len(call.params):
        raise ValueError("git の呼び出しの引数の数が違う: " + call.call_id)
    argv = list(GLOBAL_FLAGS) + list(call.config) + [call.sub]
    if call.sub in DIFF_FLAG_COMMANDS:
        argv.extend(DIFF_FLAGS)
    if call.sub in SIGNATURE_COMMANDS:
        argv.extend(SIGNATURE_FLAGS)
    if call.sub == "status":
        argv.extend(STATUS_FLAGS)
    argv.extend(call.fixed)
    for (kind, template), value in zip(call.params, params):
        check = PARAM_KINDS.get(kind)
        if check is None or not check(value):
            raise ValueError("git の呼び出しの引数の形が違う: %s（%s）" % (call.call_id, kind))
        argv.append(template.format(value))
    return argv


def git_env(environ=None):
    """git に渡す最小の環境（envpolicy.child_env に固定の値を足す）"""
    return envpolicy.child_env(extra=dict(FIXED_ENV), environ=environ)


def resolve_git(path_value):
    """PATH から git の実体を探す。相対の要素（cwd を含む）は使わない。見つからなければ None"""
    names = ("git.exe",) if os.name == "nt" else ("git",)
    for entry in (path_value or "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or not os.path.isabs(entry):
            continue
        for name in names:
            candidate = os.path.join(entry, name)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return safe_io.realpath(candidate)
    return None


def _kill(proc):
    try:
        proc.kill()
    except OSError:
        pass


def _drain(stream, parts, limit, over, proc):
    size = 0
    try:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            size += len(chunk)
            if size <= limit:
                parts.append(chunk)
            elif over is not None and not over:
                over.append(True)
                _kill(proc)
    except (OSError, ValueError):
        pass


def _spawn(exe, argv, cwd, env, timeout_s=TIMEOUT_S, out_limit=OUT_LIMIT):
    """git を 1 回起動する（shell なし・標準入力なし・時間と出力の上限つき）"""
    try:
        proc = subprocess.Popen(
            [exe] + list(argv),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, ValueError):
        return RawResult(None, "", "", EXEC_ERROR)
    out_parts = []
    err_parts = []
    over = []
    readers = [
        threading.Thread(target=_drain, args=(proc.stdout, out_parts, out_limit, over, proc)),
        threading.Thread(target=_drain, args=(proc.stderr, err_parts, ERR_LIMIT, None, proc)),
    ]
    for reader in readers:
        reader.daemon = True
        reader.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(proc)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    for reader in readers:
        reader.join(5)
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except (OSError, ValueError):
            pass
    if timed_out:
        kind = TIMEOUT
    elif over:
        kind = OUTPUT_LIMIT
    else:
        kind = None
    return RawResult(proc.returncode, "".join(out_parts), "".join(err_parts), kind)


def default_runner(argv, cwd, environ=None):
    """Deps.git の既定の実体（7.2）"""
    env = git_env(environ)
    exe = resolve_git(env.get("PATH"))
    if exe is None:
        return RawResult(None, "", "", GIT_MISSING)
    if safe_io.is_within(exe, safe_io.realpath(cwd)):
        # 対象の中の git は使わない（PATH の要素が対象を指すとき）
        return RawResult(None, "", "", UNSAFE_GIT_PATH)
    return _spawn(exe, argv, cwd, env)


def _runner(deps):
    fn = getattr(deps, "git", None) if deps is not None else None
    if fn is not None:
        return fn
    environ = getattr(deps, "env", None) if deps is not None else None
    if environ is None:
        return default_runner
    return lambda argv, cwd: default_runner(argv, cwd, environ=environ)


def _normalize(raw):
    if isinstance(raw, RawResult):
        return raw
    if isinstance(raw, tuple) and len(raw) in (3, 4):
        return RawResult(*raw)
    raise TypeError("git の実行器の返り値の形が違う")


def classify(call, raw):
    """終了コードと標準エラーから結果の種類を決める（文言は LC_ALL=C の英語）"""
    if raw.kind:
        return raw.kind
    if raw.code in call.ok_codes:
        return OK
    err = raw.err or ""
    if "detected dubious ownership" in err:
        return UNSAFE_REPOSITORY
    if "not a git repository" in err:
        return NOT_REPOSITORY
    return FAILED


def run(call_id, params=(), cwd=None, deps=None):
    """表の ID と引数で git を読み取りだけに使う。cwd は絶対パス"""
    call = CALLS.get(call_id)
    if call is None:
        raise ValueError("呼び出し表に無い git の呼び出し: %r" % (call_id,))
    argv = build_argv(call, params)
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        raise ValueError("git の cwd は絶対パスに限る")
    raw = _normalize(_runner(deps)(list(argv), cwd))
    kind = classify(call, raw)
    out = raw.out or ""
    if kind == OK and call.call_id == "remote_url":
        out = strip_userinfo(out)
    return GitResult(call.call_id, argv, raw.code, out, (raw.err or "")[:ERR_KEEP], kind)


# ---- 呼び出し表の静的な検査（INV-43・LD-46。tests と checks から呼ぶ）----


def table_violations(calls=None):
    """呼び出し表の違反の一覧（空なら合格）"""
    calls = CALLS if calls is None else calls
    problems = []
    for call_id in sorted(calls):
        call = calls[call_id]
        where = "%s（git %s）" % (call_id, call.sub)
        if call.call_id != call_id:
            problems.append(where + ": ID が表の鍵と違う")
        try:
            argv = build_argv(call, [_SAMPLE.get(kind, "") for kind, _ in call.params])
        except ValueError as exc:
            problems.append(where + ": 引数を組み立てられない: " + str(exc))
            continue
        if tuple(argv[: len(GLOBAL_FLAGS)]) != GLOBAL_FLAGS:
            problems.append(where + ": 固定のフラグが先頭に無い")
        if call.sub not in READ_SUBCOMMANDS:
            problems.append(where + ": 読み取りの命令の一覧に無い")
        if call.sub in WORKTREE_CONTENT_COMMANDS:
            problems.append(where + ": 作業ツリーの内容を読み直す命令（filter を実行し得る）")
        has_diff = [flag in argv for flag in DIFF_FLAGS]
        if call.sub in DIFF_FLAG_COMMANDS and not all(has_diff):
            problems.append(where + ": --no-ext-diff・--no-textconv が無い")
        if call.sub in NO_DIFF_FLAG_COMMANDS and any(has_diff):
            problems.append(where + ": --no-ext-diff・--no-textconv を受け付けない命令に付けている")
        if call.sub in SIGNATURE_COMMANDS and SIGNATURE_FLAGS[0] not in argv:
            problems.append(where + ": --no-show-signature が無い")
        if call.sub == "status" and STATUS_FLAGS[0] not in argv:
            problems.append(where + ": --ignore-submodules=all が無い")
        if call.sub == "config" and (len(call.fixed) != 2 or call.fixed[0] != "--get"):
            problems.append(where + ": config は --get <鍵> の形だけ")
        for arg in argv:
            if arg in FORBIDDEN_ARGS:
                problems.append(where + ": 使わない引数 " + arg)
        if len(call.config) % 2 != 0:
            problems.append(where + ": 呼び出しごとの -c の形が違う")
        for i in range(0, len(call.config) - 1, 2):
            flag, setting = call.config[i], call.config[i + 1]
            key = setting.split("=", 1)[0].lower()
            if flag != "-c" or "=" not in setting or key in PROTECTED_CONFIG:
                problems.append(where + ": 呼び出しごとの -c が固定の設定を上書きするか形が違う")
        if argv.index(call.sub) != len(GLOBAL_FLAGS) + len(call.config):
            problems.append(where + ": 命令の位置が違う")
        if not call.ok_codes or 128 in call.ok_codes or 129 in call.ok_codes:
            problems.append(where + ": 完了と扱う終了コードに git の失敗（128・129）を含めている")
    return problems


# ---- 出力の解釈 ----


def split_nul(out):
    """-z の出力を要素の一覧にする（空の要素は捨てる）"""
    return [part for part in (out or "").split("\0") if part != ""]


_MODE = re.compile(r"[0-7]{6}")
_OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def parse_index_entries(out):
    """ls-files -z -s の各要素「<mode> <oid> <stage>\t<path>」を (mode, oid, stage, path) の一覧にする。形が違えば ValueError"""
    entries = []
    for record in split_nul(out):
        meta, sep, path = record.partition("\t")
        fields = meta.split(" ")
        if not sep or not path or len(fields) != 3:
            raise ValueError("ls-files -s の形が違う")
        mode, oid, stage = fields
        if not _MODE.fullmatch(mode) or not _OID.fullmatch(oid) or stage not in ("0", "1", "2", "3"):
            raise ValueError("ls-files -s の形が違う")
        entries.append((mode, oid, int(stage), path))
    return entries


_CHECK_IGNORE = re.compile(r"(.*?):([0-9]+):(.*)\t(.*)")
_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote(text):
    """git の C 形式の引用（"..." と \\ の符号・8 進）を戻す。引用でなければそのまま"""
    if len(text) < 2 or not (text.startswith('"') and text.endswith('"')):
        return text
    body = text[1:-1]
    out = bytearray()
    i = 0
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out.extend(ch.encode("utf-8"))
            i += 1
            continue
        nxt = body[i + 1 : i + 2]
        if nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 2
        elif re.fullmatch(r"[0-7]{3}", body[i + 1 : i + 4] or ""):
            out.append(int(body[i + 1 : i + 4], 8) & 0xFF)
            i += 4
        else:
            out.extend(ch.encode("utf-8"))
            i += 1
    return out.decode("utf-8", "replace")


def parse_check_ignore(out):
    """check-ignore -v の 1 行「<出どころ>:<行>:<パターン>\t<パス>」を読む。読めなければ None"""
    lines = [line for line in (out or "").split("\n") if line]
    if len(lines) != 1:
        return None
    match = _CHECK_IGNORE.fullmatch(lines[0])
    if match is None:
        return None
    source, line, pattern, path = match.groups()
    return {
        "source": _unquote(source),
        "line": int(line),
        "pattern": pattern,
        "path": _unquote(path),
        "negated": pattern.startswith("!"),
    }


_URL_USERINFO = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/@]*@)?(.*)")
_SCP_USERINFO = re.compile(r"[^@/:]+@([^/:]+:.*)")


def strip_userinfo(text):
    """remote の URL から userinfo（ユーザー名・パスワード・トークン）を除く"""
    url = (text or "").strip().split("\n")[-1].strip()
    if not url:
        return ""
    match = _URL_USERINFO.fullmatch(url)
    if match:
        return match.group(1) + match.group(3)
    match = _SCP_USERINFO.fullmatch(url)
    if match:
        return match.group(1)
    return url


def resolve_dir(out, cwd):
    """rev-parse のフォルダの出力（相対のことがある）を実体パスにする"""
    value = (out or "").strip()
    if not value:
        return None
    if not os.path.isabs(value):
        value = os.path.join(cwd, value)
    return safe_io.realpath(value)


# ---- 呼び手の向けの関数 ----


def worktree_root(cwd, deps=None):
    """(結果の種類, 作業ツリーの最上位の実体パスか None)"""
    result = run("toplevel", cwd=cwd, deps=deps)
    if not result.ok:
        return result.kind, None
    return OK, resolve_dir(result.out, cwd)


PROBE_RELPATH = ".claude/.local/plugins/bug-bounty/.bb-probe"
TRACKED_RELPATH = ".claude/.local/"


def _in_repo_source(source, repo_root, deps):
    """除外の出どころがリポジトリの中の .gitignore か .git/info/exclude か（グローバルの除外は数えない。LD-39）"""
    if not source:
        return False
    if not os.path.isabs(source) and not source.startswith(("/", "~")) and ":" not in source:
        parts = source.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return False
        return source == ".git/info/exclude" or parts[-1] == ".gitignore"
    common = run("common_dir", cwd=repo_root, deps=deps)
    if not common.ok:
        return False
    common_dir = resolve_dir(common.out, repo_root)
    return common_dir is not None and safe_io.same_path(source, os.path.join(common_dir, "info", "exclude"))


def exclusion_detail(repo_root, deps=None):
    """4.2 の 5 の除外の確認。{"state": paths.EXCLUDED・NOT_EXCLUDED・UNKNOWN, "reason": 符号, "source": 出どころか None}"""
    root = safe_io.realpath(repo_root)
    result = run("check_ignore", (PROBE_RELPATH,), cwd=root, deps=deps)
    if not result.ok:
        return {"state": paths.UNKNOWN, "reason": result.kind, "source": None}
    if result.code == 1:
        return {"state": paths.NOT_EXCLUDED, "reason": "not_ignored", "source": None}
    parsed = parse_check_ignore(result.out)
    if parsed is None:
        return {"state": paths.UNKNOWN, "reason": "unparsed", "source": None}
    if parsed["negated"]:
        return {"state": paths.NOT_EXCLUDED, "reason": "negated", "source": parsed["source"]}
    if not _in_repo_source(parsed["source"], root, deps):
        return {"state": paths.NOT_EXCLUDED, "reason": "outside_repo_source", "source": parsed["source"]}
    tracked = run("tracked_under", (TRACKED_RELPATH,), cwd=root, deps=deps)
    if not tracked.ok:
        return {"state": paths.UNKNOWN, "reason": tracked.kind, "source": parsed["source"]}
    if split_nul(tracked.out):
        return {"state": paths.NOT_EXCLUDED, "reason": "tracked_files", "source": parsed["source"]}
    return {"state": paths.EXCLUDED, "reason": "excluded", "source": parsed["source"]}


def check_excluded(repo_root, deps=None):
    """paths.resolve_data_root の check_excluded に渡す関数（preflight が deps を束ねて渡す）"""
    return exclusion_detail(repo_root, deps)["state"]
