# 診断区間の印と pending の canary と実行の状態（08-impl-contracts の 4.4・5.8・5.9・5.12、SC-7・SC-8・INV-48）
# - 診断区間の印 control/{sid}/window.json の作成・延長・終了・run_id からの検索・期限の判定
# - 封印 control/{sid}/seal.json（LD-87。B03 が診断区間を始めるときに置き、診断区間を終えても消さない）の作成と読み取り
# - pending の canary（pending/{sha256(nonce)}.json）の発行と、canary の記録の照合（B03）
# - 作業フォルダの state.json の読み書き（スクリプトだけが書く）
# - 面の判定の bb.sh の側の部品（12-desktop-cowork-design の 3.1・13-desktop-contracts の 4 章）: canary-seen の数え（その実行の
#   run_id だけ。I-b）・診断区間の印の surface（B03 の判定。フックは読まない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timedelta

from core import BBError, askbind, envpolicy, jsonio, paths, safe_io, schema

WINDOW_IDLE_S = 3600
WINDOW_MAX_S = 28800
PENDING_TTL_S = 600

STATUS_OK = "ok"
STATUS_MISSING = "missing"
STATUS_INVALID = "invalid"
STATUS_EXPIRED = "expired"
STATUS_FUTURE = "future_mtime"

# bash が読む欄（5.8）
BASH_FIELDS = ("python", "pyvenv_cfg", "pyvenv_cfg_sha256", "created_epoch", "expires_epoch")

# 封印（LD-87。置き場所は paths.seal_path・paths.sealed_ended_path）。bash の段（guard.sh）は run_id と session_id だけを読む。
# SessionEnd のフック（seal.sh）が sealed-ended/{sid}.json へ移し、SessionStart（resume）のフックが戻す。
# sealed-ended は自動では消さない（ローカルデータの削除は手動）。
# 任意の欄 carried_from（LD-132 の補いの I-5）: seal.sh が /clear の後の新しいセッションに持ち越して作った封印の、前のセッションの session_id
# （新しいセッションの SessionEnd が、前のセッションの control の封印を sealed-ended へ移すのに使う）。B03 が置く封印には入れない
SEAL = schema.Obj(
    required={
        "schema": schema.Const("bb.seal/1"),
        "session_id": schema.Str(pattern=schema.SESSION_ID),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "created_at": schema.Time(),
    },
    optional={"carried_from": schema.Str(pattern=schema.SESSION_ID)},
)


class WindowUnsafe(BBError):
    """bash が読む欄にエスケープの要る値がある（診断区間を始めない。B03 の unsafe_paths）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=13)


def _roots(deps):
    return paths.roots(deps)


def _bash_safe(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 0
    if not isinstance(value, str) or value == "":
        return False
    for ch in value:
        if ch in ('"', "\\") or ord(ch) < 0x20 or ord(ch) == 0x7F:
            return False
    return True


def deadline(win, mtime):
    """診断区間の期限（expires_epoch・mtime + 3,600・作成 + 28,800 の最も早いもの）"""
    return min(int(win["expires_epoch"]), int(mtime) + WINDOW_IDLE_S, int(win["created_epoch"]) + WINDOW_MAX_S)


def read_window(deps, sid):
    """(印か None, 状態)。状態は ok・missing・invalid・expired・future_mtime。期限ちょうどは ok"""
    path = paths.window_path(deps, sid)
    if not safe_io.exists(path):
        return None, STATUS_MISSING
    mtime = safe_io.mtime_nofollow(path)
    if mtime is None:
        return None, STATUS_INVALID
    try:
        win = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, STATUS_INVALID
    if schema.validate(win, schema.WINDOW) or win.get("session_id") != sid:
        return None, STATUS_INVALID
    now = deps.now_epoch()
    if int(mtime) > now:
        return win, STATUS_FUTURE
    if now > deadline(win, mtime):
        return win, STATUS_EXPIRED
    return win, STATUS_OK


def list_sessions(deps):
    return [name for name in safe_io.listdir(paths.control_dir(deps)) if schema.is_session_id(name) and safe_io.is_dir_nofollow(os.path.join(paths.control_dir(deps), name))]


def find_window_by_run(deps, run_id, include_invalid=False):
    """run_id の診断区間を探して (sid, 印, 状態) を返す（無ければ (None, None, missing)）"""
    for sid in list_sessions(deps):
        win, status = read_window(deps, sid)
        if win is not None and win.get("run_id") == run_id:
            if status == STATUS_OK or include_invalid:
                return sid, win, status
    return None, None, STATUS_MISSING


def _write_window(deps, sid, win):
    roots = _roots(deps)
    safe_io.ensure_dir(paths.session_dir(deps, sid), roots)
    path = paths.window_path(deps, sid)
    safe_io.write_json(path, win, roots)
    safe_io.set_mtime(path, deps.now_epoch(), roots)


def create_window(deps, sid, run_id, mode, venv, entry, work, capability, attended=None, data_root=None, target_realpath=None,
                  surface=None):
    """診断区間の印を作る。venv は venv.json の内容。bash が読む欄が安全でなければ WindowUnsafe。
    surface は B03 の面の判定（13-desktop-contracts の 4.10。任意。フックは読まない）"""
    # 「.」で始まる名前は hooks.json の control/*/window.json の走査に掛からないので診断区間の鍵にしない（LD-56 のレビューの推奨）
    if not schema.is_session_id(sid) or sid.startswith("."):
        raise WindowUnsafe("session_id の形が違います")
    now = deps.now_epoch()
    win = {
        "schema": "bb.window/1",
        "session_id": sid,
        "run_id": run_id,
        "mode": mode,
        "python": venv.get("python"),
        "pyvenv_cfg": venv.get("pyvenv_cfg"),
        "pyvenv_cfg_sha256": venv.get("pyvenv_cfg_sha256"),
        "created_epoch": now,
        "expires_epoch": now + WINDOW_IDLE_S,
        "entry": entry,
        "work": dict(work),
        "data_root": data_root,
        "target_realpath": target_realpath,
        "capability": dict(capability),
        "attended": dict(attended or {"value": "undetermined", "reason": None}),
        "plugin_version": paths.plugin_version(),
    }
    if surface is not None:
        win["surface"] = surface
    for name in BASH_FIELDS:
        if not _bash_safe(win[name]):
            raise WindowUnsafe("診断区間の印の %s にエスケープの要る値があります" % name)
    errors = schema.validate(win, schema.WINDOW)
    if errors:
        raise WindowUnsafe("診断区間の印の形が違います: " + errors[0])
    _write_window(deps, sid, win)
    return win


def extend_window(deps, sid):
    """有効な診断区間の期限を延ばす（最終更新 + 3,600 秒。作成から最長 28,800 秒）。延ばした印か None"""
    win, status = read_window(deps, sid)
    if status != STATUS_OK:
        return None
    now = deps.now_epoch()
    win["expires_epoch"] = min(now + WINDOW_IDLE_S, int(win["created_epoch"]) + WINDOW_MAX_S)
    _write_window(deps, sid, win)
    return win


def extend_for_run(deps, run_id, sid=None):
    """bb.sh の呼び出しごとの延長（state.json の session_id があれば直接、無ければ探す）"""
    if sid is not None and schema.is_session_id(sid):
        win, status = read_window(deps, sid)
        if status == STATUS_OK and win.get("run_id") == run_id:
            return extend_window(deps, sid)
        return None
    found, win, status = find_window_by_run(deps, run_id)
    if found is None:
        return None
    return extend_window(deps, found)


def update_window(deps, run_id, **fields):
    """B05 が決めた data_root・target_realpath・attended を印に書く（有効な診断区間だけ）"""
    allowed = ("data_root", "target_realpath", "attended")
    unknown = sorted(set(fields) - set(allowed))
    if unknown:
        raise ValueError("書き換えられない欄: " + ", ".join(unknown))
    sid, win, status = find_window_by_run(deps, run_id)
    if sid is None:
        return None
    for name, value in fields.items():
        if name in ("data_root", "target_realpath") and value is not None:
            value = safe_io.to_slash(value)
        win[name] = value
    errors = schema.validate(win, schema.WINDOW)
    if errors:
        raise BBError("診断区間の印に書く値の形が違います: " + errors[0], exit_code=1)
    _write_window(deps, sid, win)
    return win


def _clear_session(deps, sid, remove_window=True):
    roots = _roots(deps)
    removed = 0
    if remove_window and safe_io.remove_file(paths.window_path(deps, sid), roots):
        removed += 1
    safe_io.remove_file(paths.canary_path(deps, sid), roots)
    safe_io.clear_dir_files(paths.nonce_dir(deps, sid), roots)
    safe_io.clear_dir_files(paths.witness_dir(deps, sid), roots)
    return removed


def close_window(deps, sid):
    """診断区間を終える（印・canary・nonce・witness を消し、hook.jsonl は残す）。印を消したら True"""
    return _clear_session(deps, sid) > 0


def clear_answers(deps, sid):
    """LD-86 の (3)・LD-95 の (4): 回答の記録（answers）と使用済みの印（answers-used）を消す（B31 と、診断区間を始めるときの B03。
    リンクは追わない）。消せなければ safe_io.SafeIOError"""
    roots = _roots(deps)
    safe_io.clear_dir_files(askbind.answers_dir(deps, sid), roots)
    safe_io.clear_dir_files(askbind.answers_used_dir(deps, sid), roots)


def close_for_run(deps, run_id):
    """run_id の診断区間（期限切れ・壊れたものを含む）と pending と canary の記録を消す。終えた診断区間の数を返す。
    診断区間の印か封印の run_id が一致するセッションの回答の記録も消す（LD-86 の (3)。B32 の後の B31 でも消す）。封印は消さない（LD-87）"""
    roots = _roots(deps)
    closed = 0
    for sid in list_sessions(deps):
        win, status = read_window(deps, sid)
        if win is not None and win.get("run_id") == run_id:
            closed += _clear_session(deps, sid)
            clear_answers(deps, sid)
            continue
        seal, _seal_status = read_seal(deps, sid)
        if seal is not None and seal["run_id"] == run_id:
            clear_answers(deps, sid)
        record = _read_canary(deps, sid)
        if record is not None and record.get("run_id") == run_id:
            safe_io.remove_file(paths.canary_path(deps, sid), roots)
    for name in safe_io.listdir(paths.pending_dir(deps)):
        path = os.path.join(paths.pending_dir(deps), name)
        record, status = _read_pending_file(deps, path)
        if record is not None and record.get("run_id") == run_id:
            safe_io.remove_file(path, roots)
    return closed


# ---- 封印（LD-87）----


def create_seal(deps, sid, run_id):
    """LD-87 の (1): B03 が診断区間を始めるときに、そのセッションの封印を置く（B31・B32・期限切れ・診断区間の消失では消さない）。
    既にあれば新しい実行の run_id で書き直す。書いた封印を返す"""
    if not schema.is_session_id(sid) or sid.startswith("."):
        raise WindowUnsafe("session_id の形が違います")
    record = {"schema": "bb.seal/1", "session_id": sid, "run_id": run_id, "created_at": jsonio.iso_utc(deps.now())}
    errors = schema.validate(record, SEAL)
    if errors:
        raise WindowUnsafe("封印の形が違います: " + errors[0])
    roots = _roots(deps)
    safe_io.ensure_dir(paths.session_dir(deps, sid), roots)
    safe_io.write_json(paths.seal_path(deps, sid), record, roots)
    return record


def read_seal(deps, sid):
    """(封印か None, 状態)。状態は ok・missing・invalid（リンク・壊れた・欄が欠ける・別のセッションのもの）"""
    path = paths.seal_path(deps, sid)
    if not safe_io.exists(path):
        return None, STATUS_MISSING
    try:
        record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, STATUS_INVALID
    if schema.validate(record, SEAL) or record.get("session_id") != sid:
        return None, STATUS_INVALID
    return record, STATUS_OK


def is_sealed(deps, sid):
    """封印のモードにするか（何かが封印の場所にあれば、壊れていても封印として扱う。止める側に倒す）"""
    return safe_io.exists(paths.seal_path(deps, sid))


# ---- pending の canary（5.9）----


def _read_pending_file(deps, path):
    if not path.endswith(".json"):
        return None, STATUS_INVALID
    try:
        record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, STATUS_INVALID
    if schema.validate(record, schema.PENDING):
        return None, STATUS_INVALID
    if os.path.basename(path) != record["nonce_sha256"] + ".json":
        return None, STATUS_INVALID
    if deps.now() > jsonio.parse_iso_utc(record["expires_at"]):
        return record, STATUS_EXPIRED
    return record, STATUS_OK


def issue_pending(deps, run_id, entry):
    """canary の nonce を発行し、pending に記録する。nonce（32 桁）を返す"""
    nonce = deps.token_hex(16)
    if not schema.is_nonce(nonce):
        raise BBError("nonce を作れません", exit_code=1)
    now = deps.now()
    record = {
        "schema": "bb.pending/1",
        "run_id": run_id,
        "nonce_sha256": jsonio.sha256_hex(nonce),
        "entry": entry,
        "issued_at": jsonio.iso_utc(now),
        "expires_at": jsonio.iso_utc(now + timedelta(seconds=PENDING_TTL_S)),
    }
    roots = _roots(deps)
    safe_io.ensure_dir(paths.pending_dir(deps), roots)
    safe_io.write_json(paths.pending_path(deps, nonce), record, roots)
    return nonce


def read_pending(deps, nonce):
    """(記録か None, 状態)。状態は ok・missing・invalid・expired（期限ちょうどは ok）"""
    path = paths.pending_path(deps, nonce)
    if not safe_io.exists(path):
        return None, STATUS_MISSING
    return _read_pending_file(deps, path)


def remove_pending(deps, nonce):
    return safe_io.remove_file(paths.pending_path(deps, nonce), _roots(deps))


def sweep(deps):
    """期限切れ・壊れた印と pending を消す（無効なものだけ。有効な診断区間には触れない）。件数を返す"""
    roots = _roots(deps)
    windows = 0
    for sid in list_sessions(deps):
        win, status = read_window(deps, sid)
        if status in (STATUS_INVALID, STATUS_EXPIRED, STATUS_FUTURE):
            windows += _clear_session(deps, sid)
    pendings = 0
    for name in safe_io.listdir(paths.pending_dir(deps)):
        path = os.path.join(paths.pending_dir(deps), name)
        if name.startswith("."):
            continue
        if safe_io.is_dir_nofollow(path):
            continue
        record, status = _read_pending_file(deps, path)
        if status != STATUS_OK:
            if safe_io.remove_file(path, roots):
                pendings += 1
    return {"windows": windows, "pendings": pendings}


def leftover_work(deps, current_run_id=None):
    """作業フォルダの残り（current_run_id を除く）の数。消さない"""
    count = 0
    for name in safe_io.listdir(paths.work_root(deps)):
        if name != current_run_id and schema.is_run_id(name):
            count += 1
    return count


def _read_canary(deps, sid):
    path = paths.canary_path(deps, sid)
    if not safe_io.is_file_nofollow(path):
        return None
    try:
        record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if schema.validate(record, schema.CANARY) or record.get("session_id") != sid:
        return None
    return record


def _fail(detail, **extra):
    result = {"confirmed": False, "detail": detail, "session_id": None, "permission_mode": None, "agent_context": None, "record": None}
    result.update(extra)
    return result


def _find_canaries(deps, run_id, digest):
    found = []
    for sid in list_sessions(deps):
        record = _read_canary(deps, sid)
        if record is not None and record["run_id"] == run_id and record["nonce_sha256"] == digest:
            found.append((sid, record))
    return found


def check_canary(deps, run_id, nonce, entry_flags=None):
    """B03 の照合（5.9）。合格の条件: pending があり期限内 / canary.json がちょうど 1 つ一致 /
    canary.ran が無い / permission_mode が [A-Za-z]{1,32} / agent_context がある / env_flags が空 /
    bb.sh を起動した Bash の道具の環境の印が空（LD-89 の (1)。entry_flags は試験の注入口で、既定は envpolicy.entry_env_flags）"""
    pending, status = read_pending(deps, nonce)
    if pending is None or pending.get("run_id") != run_id:
        return _fail("no_record")
    if status == STATUS_EXPIRED:
        return _fail("expired")
    if safe_io.exists(paths.canary_ran_path(deps, run_id)):
        return _fail("executed")
    digest = jsonio.sha256_hex(nonce)
    found = _find_canaries(deps, run_id, digest)
    if len(found) != 1:
        return _fail("no_record")
    sid, record = found[0]
    observed = jsonio.parse_iso_utc(record["observed_at"])
    issued = jsonio.parse_iso_utc(pending["issued_at"])
    if observed < issued or observed > deps.now():
        return _fail("no_record")
    if not schema.matches(schema.PERMISSION_MODE, record.get("permission_mode")):
        return _fail("no_permission_mode", session_id=sid)
    if record["env_flags"] != "":
        return _fail("env_flags", session_id=sid, permission_mode=record["permission_mode"])
    # フックの環境の検査と同じ扱い（detail も env_flags。どちらの側かは entry_env_flags の有無で分かる）
    flags = envpolicy.entry_env_flags() if entry_flags is None else entry_flags
    if flags:
        return _fail("env_flags", session_id=sid, permission_mode=record["permission_mode"], entry_env_flags=flags)
    return {
        "confirmed": True,
        "detail": None,
        "session_id": sid,
        "permission_mode": record["permission_mode"],
        "agent_context": record["agent_context"],
        "record": record,
    }


# ---- canary-seen（12 の 3.1.5。13-desktop-contracts の 4.4）----


def canary_seen_roots(deps, sid, run_id):
    """その実行の run_id の canary-seen のプラグインのルートの SHA-256 の集合（I-b。別の run_id の古い記録は数えない）。
    名前（{plugin_root_sha256}.json）と中身が合わない・形が違う・読めない記録は数えない"""
    if not schema.is_session_id(sid):
        return set()
    folder = paths.canary_seen_dir(deps, sid)
    found = set()
    for name in safe_io.listdir(folder):
        if not name.endswith(".json"):
            continue
        try:
            record = safe_io.read_json(os.path.join(folder, name), base=paths.home_base(deps), max_bytes=65536)
        except (jsonio.JsonError, safe_io.SafeIOError):
            continue
        if schema.validate(record, schema.CANARY_SEEN) or record["run_id"] != run_id:
            continue
        if name != record["plugin_root_sha256"] + ".json":
            continue
        found.add(record["plugin_root_sha256"])
    return found


# ---- state.json（5.12）----


def new_state(run_id, mode):
    return {
        "schema": "bb.state/1",
        "run_id": run_id,
        "mode": mode,
        "session_id": None,
        "hook": None,
        "args": None,
        "target_realpath": None,
        "target_key": None,
        "data_root": None,
        "data_root_kind": None,
        "attended": None,
        "consent_attempts": 0,
        "budgets": {},
        "steps": [],
        "local_nonce": None,
        # LD-85 の穴の補い: 対象を読む段（B15〜B20・B22〜B30）を起動した時点で、終了コードによらず dispatch が段の ID を足す
        "read_steps": [],
        # LD-98 の (3): 起動した B04〜B30 の段の ID（終了コードによらず、起動の時点で dispatch が足す。B03 の steps_before が見る）
        "steps_started": [],
    }


def load_state(deps, run_id):
    """state.json を読む。無ければ終了コード 13、形が違えば 12"""
    path = paths.state_json_path(deps, run_id)
    try:
        state = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=8 * 1024 * 1024, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("実行の状態（state.json）が読めません", exit_code=12)
    if state is None:
        raise BBError("実行の状態（state.json）がありません", exit_code=13)
    if schema.validate(state, schema.STATE) or state.get("run_id") != run_id:
        raise BBError("実行の状態（state.json）の形が違います", exit_code=12)
    return state


def save_state(deps, run_id, state):
    errors = schema.validate(state, schema.STATE)
    if errors or state.get("run_id") != run_id:
        raise BBError("実行の状態に書く値の形が違います: " + (errors[0] if errors else "run_id"), exit_code=1)
    roots = _roots(deps)
    safe_io.write_json(paths.state_json_path(deps, run_id), state, roots)
    return state


def update_state(deps, run_id, **fields):
    """state.json の欄を書き換える（schema と run_id は変えない）"""
    state = load_state(deps, run_id)
    for name, value in fields.items():
        if name in ("schema", "run_id") or name not in state:
            raise ValueError("書き換えられない欄: " + name)
        state[name] = value
    return save_state(deps, run_id, state)


def record_step(deps, run_id, cmd, state=None):
    """終えたサブコマンドと時刻を steps に足す"""
    state = load_state(deps, run_id) if state is None else state
    state["steps"].append({"cmd": cmd, "at": jsonio.iso_utc(deps.now())})
    return save_state(deps, run_id, state)
