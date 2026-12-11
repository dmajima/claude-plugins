# claude --version の読み取り（08-impl-contracts の 2.1 の 7・2.3・7.2、LD-34・SC-9・SC-16・AC-13・V13）
# - 版は表示と記録だけに使う。見つからない・起動できない・時間切れ・解析できないときは「版不明」で、判定は止めない
#   （動的確認の可否は版でなく能力〔canary の記録〕で決める。OP-4）
# - PATH の要素の順に claude の実体を探す（相対の要素と空の要素は使わない。Windows は claude.exe だけ）。
#   最初に見つかった実体が対象の配下なら実行しない（対象由来のコードを実行しない。T4）
# - shell なし・引数は固定の --version・標準入力なし・標準エラーは捨てる・5 秒で打ち切り・出力は 64 KiB まで・
#   環境は envpolicy.child_env の最小の環境・作業フォルダは実体のフォルダ（cwd が対象の中でも対象で起動しない）
# - このパッケージで subprocess を import するのはこのモジュールだけ（2.1 の 7）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import subprocess
import threading

from core import envpolicy, safe_io

UNKNOWN_LABEL = "版不明"
TIMEOUT_S = 5.0
KILL_WAIT_S = 2.0
OUT_LIMIT = 64 * 1024
MAX_LINES = 8
MAX_LINE_LEN = 200

STATUS_OK = "ok"
STATUS_NOT_FOUND = "not_found"
STATUS_UNSAFE_PATH = "unsafe_path"
STATUS_EXEC_ERROR = "exec_error"
STATUS_TIMEOUT = "timeout"
STATUS_OUTPUT_LIMIT = "output_limit"
STATUS_EXIT_CODE = "exit_code"
STATUS_EMPTY = "empty"
STATUS_UNPARSED = "unparsed"
STATUS_READER_ERROR = "reader_error"

SOURCE_PATH = "path"
SOURCE_INJECTED = "injected"

# 版の形（例 2.1.317・2.1.317-beta.1）と、受け付ける行の形（行の全体に一致させる。ほかの文字を含む行は解析できない）
_VERSION = r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,6}(?:-[0-9A-Za-z][0-9A-Za-z.]{0,31})?"
_FORMS = (
    re.compile(r"v?(" + _VERSION + r")"),
    re.compile(r"v?(" + _VERSION + r")[ \t]*\([ \t]*claude[ -]code[ \t]*\)", re.IGNORECASE),
    re.compile(r"claude(?:[ -]code)?(?:[ \t]+version)?[ \t]*:?[ \t]*v?(" + _VERSION + r")", re.IGNORECASE),
)


def parse(text):
    """claude --version の出力から版を取り出す（先頭 8 行のうち、形が合う最初の行。合わなければ None）。
    実機の出力は「2.1.317 (Claude Code)」（V13）。版だけ・先頭の v・「Claude Code 2.1.317」の揺れも受け付ける"""
    if not isinstance(text, str) or not text or "\x00" in text:
        return None
    for line in text.splitlines()[:MAX_LINES]:
        stripped = line.strip()
        if not stripped or len(stripped) > MAX_LINE_LEN:
            continue
        for form in _FORMS:
            match = form.fullmatch(stripped)
            if match:
                return match.group(1)
    return None


def _names(windows):
    is_windows = os.name == "nt" if windows is None else bool(windows)
    return ("claude.exe",) if is_windows else ("claude",)


def _inside_any(path, areas):
    for area in areas:
        if area and safe_io.is_within(path, safe_io.realpath(area)):
            return True
    return False


def find_claude(path_value, avoid=(), windows=None):
    """PATH の要素の順に claude の実体を探す。(実体パスか None, 状態)。
    最初に見つかった候補（綴りか実体）が avoid（対象の実体パス）の配下なら実行しない（STATUS_UNSAFE_PATH）"""
    for raw in (path_value or "").split(os.pathsep):
        entry = raw.strip().strip('"')
        if not entry or not os.path.isabs(entry):
            continue
        for name in _names(windows):
            candidate = os.path.join(entry, name)
            if not os.path.isfile(candidate) or not os.access(candidate, os.X_OK):
                continue
            real = safe_io.realpath(candidate)
            if _inside_any(os.path.abspath(candidate), avoid) or _inside_any(real, avoid):
                return None, STATUS_UNSAFE_PATH
            return real, STATUS_OK
    return None, STATUS_NOT_FOUND


def _drain(stream, parts, limit, over):
    size = 0
    try:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            size += len(chunk)
            if size <= limit:
                parts.append(chunk)
            elif not over:
                over.append(True)
    except (OSError, ValueError):
        pass


def _kill(proc):
    try:
        proc.kill()
    except OSError:
        pass


def _spawn(argv, env, cwd, timeout_s=TIMEOUT_S, out_limit=OUT_LIMIT):
    """argv（配列）を 1 回起動し、(標準出力か None, 状態) を返す。時間切れは止めて None"""
    try:
        proc = subprocess.Popen(
            list(argv),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, ValueError):
        return None, STATUS_EXEC_ERROR
    parts = []
    over = []
    reader = threading.Thread(target=_drain, args=(proc.stdout, parts, out_limit, over))
    reader.daemon = True
    reader.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(proc)
        try:
            proc.wait(timeout=KILL_WAIT_S)
        except subprocess.TimeoutExpired:
            pass
    reader.join(KILL_WAIT_S)
    try:
        proc.stdout.close()
    except (OSError, ValueError):
        pass
    if timed_out:
        return None, STATUS_TIMEOUT
    if over:
        return None, STATUS_OUTPUT_LIMIT
    if proc.returncode != 0:
        return None, STATUS_EXIT_CODE
    return "".join(parts), STATUS_OK


def read_version_output(environ=None, avoid=(), timeout_s=TIMEOUT_S):
    """PATH の claude で `claude --version` を実行し、(標準出力か None, 状態, 実体パスか None) を返す（Deps.client_version の既定の実体）"""
    exe, status = find_claude(envpolicy.get("PATH", environ), avoid)
    if exe is None:
        return None, status, None
    env = envpolicy.child_env(environ=environ)
    out, status = _spawn([exe, "--version"], env, os.path.dirname(exe), timeout_s)
    return out, status, exe


def _result(version, status, source, path=None):
    return {
        "version": version,
        "display": version if version else UNKNOWN_LABEL,
        "status": status,
        "source": source,
        "path": safe_io.to_slash(path) if path else None,
    }


def resolve(deps=None, avoid=()):
    """版の表示の材料。{"version": 版か None, "display": 版か「版不明」, "status", "source", "path"}。
    deps.client_version（() → 出力の文字列か None）があればそれを使う（試験の偽の出力）。例外は「版不明」にする"""
    reader = getattr(deps, "client_version", None) if deps is not None else None
    if reader is not None:
        try:
            out = reader()
        except Exception:
            return _result(None, STATUS_READER_ERROR, SOURCE_INJECTED)
        if out is None:
            return _result(None, STATUS_NOT_FOUND, SOURCE_INJECTED)
        status = STATUS_OK
        path = None
        source = SOURCE_INJECTED
    else:
        environ = getattr(deps, "env", None) if deps is not None else None
        out, status, path = read_version_output(environ, avoid)
        source = SOURCE_PATH
        if out is None:
            return _result(None, status, source, path)
    if not isinstance(out, str) or not out.strip():
        return _result(None, STATUS_EMPTY, source, path)
    version = parse(out)
    if version is None:
        return _result(None, STATUS_UNPARSED, source, path)
    return _result(version, STATUS_OK, source, path)
