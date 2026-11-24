# サブコマンドの表（08-impl-contracts の 3.2）と、bb.sh の段の後の python の処理
# - 形は 3.2 の表に全体一致（順序違い・重複・余分・省略は使い方の誤り = 終了コード 2）
# - session start（B01）・canary check（B03）・session end（B31）の python の段はここで処理する
# - ほかは担当のモジュールの main(argv, deps=None) に渡す（argv は REST の語の並びのまま）
# - 想定外の例外は終了コード 1 と短い封筒にする（traceback を出さない。2.1 の 11）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import platform

from core import BBError, deps as deps_mod, envpolicy, fixedtext, jsonio, output, paths, reasons, registry, safe_io, schema, window

# 3.1 の部品（M は B01 の --mode の値）
PARTS = {
    "R": schema.RUN_ID,
    "N": schema.NONCE,
    "H": schema.PLAN_HASH,
    "I": schema.INBOX_NAME,
    "P": schema.PACKET,
    "E": schema.ENV_ID,
    "S": schema.STEP,
    "M": r"(audit|retest|refresh|selftest)",
}

# REST の形（3.2 の表のとおりの順）。窓の中の許可形（window-allowlist.json の bb_forms）と同じ形
REST_FORMS = (
    ("B01", "session start --mode <M>"),
    ("B02", "canary fire --run <R> --nonce <N>"),
    ("B03", "canary check --run <R> --nonce <N>"),
    ("B04", "args validate --run <R> --inbox <I>"),
    ("B05", "preflight run --run <R>"),
    ("B06", "tree snapshot --run <R>"),
    ("B07", "scope show --run <R>"),
    ("B08", "consent template --run <R>"),
    ("B09", "consent check --run <R> --inbox <I>"),
    ("B10", "scope token --run <R> --env <E>"),
    ("B11", "ask make --run <R> --step <S>"),
    ("B12", "ask record --run <R> --step <S> --inbox <I>"),
    ("B13", "mode downgrade --run <R>"),
    ("B14", "plan make --run <R>"),
    ("B15", "inventory scan --run <R>"),
    ("B16", "work next --run <R>"),
    ("B17", "work retry --run <R> --packet <P>"),
    ("B18", "intel lockfiles --run <R>"),
    ("B19", "intel query --run <R>"),
    ("B20", "ledger ingest --run <R> --inbox <I>"),
    ("B21", "acceptance check --run <R>"),
    ("B22", "retest select --run <R>"),
    ("B23", "retest version --run <R>"),
    ("B24", "retest static --run <R>"),
    ("B25", "probe prepare --run <R>"),
    ("B26", "probe run --run <R> --plan-hash <H> --nonce <N>"),
    ("B27", "retest judge --run <R>"),
    ("B28", "report render --run <R>"),
    ("B29", "ledger nsm --run <R>"),
    ("B30", "tree verify --run <R>"),
    ("B31", "session end --run <R>"),
    ("B32", "window close --run <R>"),
    ("B33", "refresh scan --run <R>"),
    ("B33", "refresh fetch --run <R>"),
    ("B33", "refresh report --run <R>"),
    ("B34", "selftest"),
)
# bash だけで処理する形（python には来ない）
BASH_ONLY = ("B02", "B32", "B34")
# B01 は bb.sh が作った run_id を足して python を起動する（python の側だけの形）
PY_B01_FORM = "session start --mode <M> --run <R>"

USAGE_MESSAGE = "bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）"
INTERNAL_MESSAGE = "内部エラーです。送信はしていません"
MISSING_MESSAGE = "このサブコマンドを処理するモジュールがまだありません（内部エラー。送信はしていません）"
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
# 窓を開いた実行で窓が無くなったときに止める形（LD-56 の (1)。B31 は通す。B32 は bash の段だけ）
WINDOW_FORMS = tuple("B%02d" % number for number in range(4, 31))
# 対象を読む段（LD-85。scope/consent.py の READ_STEP_IDS と同じ並び。試験で一致を確かめる）
READ_FORMS = tuple("B%02d" % number for number in list(range(15, 21)) + list(range(22, 31)))
WINDOW_LOST_MESSAGE = "窓が閉じられたため止めました（窓の印が無い・閉じられた・期限切れ）。この実行は session end で終えてください"
# LD-87 の (5): B03 の再実行（窓の許可形にも無い）
CANARY_TWICE_MESSAGE = "bb.sh の使い方の誤りです（canary check は 1 つの実行で 1 回だけ使います）"
# LD-89 の (1): bb.sh を起動した Bash の道具の環境に、窓を開かない条件の変数があった（名前だけを入れる）
ENTRY_ENV_MESSAGE = "bb.sh を起動した Bash の道具の環境に %s があるため、窓を開きませんでした"
# LD-94 の (3)・LD-98 の (3): B03 の前に手順が進んでいた実行（state.steps に session start のほかの段がある・read_steps か
# steps_started が空でない）
STEPS_BEFORE_MESSAGE = "canary check の前に手順が進んでいたため、窓を開きませんでした（窓を開くには、新しい実行を session start から手順どおりに進めてください）"
# LD-87: 窓を開いて封印を置いた実行の B31 の display の最後の 1 行（窓を閉じた後も、そのセッションは封印のモード）
SEALED_SESSION_MESSAGE = "このセッションは診断の後のため、続きの作業は新しいセッションで行ってください"
# 窓の消失の封筒の影響の文（LD-94 の補い）。窓を開いたセッションに封印が残っていれば、そのセッションは封印のモードで、
# フックが読み取りなどの一部の道具（window.md の 8 章）と、その実行の session end のほかを止める。封印が無ければ
# （SessionEnd のフックが移した・利用者が外した）、窓の外の道具の呼び出しはフックが止めない
WINDOW_LOST_IMPACT_SEALED = "窓が閉じられた後の手順を実行していない（窓を開いたセッションは封印のモードで、読み取りなどの一部の道具と、この実行の session end のほかの呼び出しはフックが止める）"
WINDOW_LOST_IMPACT_UNSEALED = "窓が閉じられた後の手順を実行していない（窓を開いたセッションの封印も無いため、窓の外の道具の呼び出しはフックが止めない）"


class UsageError(BBError):
    def __init__(self, message=USAGE_MESSAGE):
        BBError.__init__(self, message, exit_code=2)


# ---- 形の照合 ----


def match_form(argv, form):
    """語ごとに照合し、部品の値の辞書を返す（合わなければ None）"""
    tokens = form.split(" ")
    if len(tokens) != len(argv):
        return None
    values = {}
    for token, arg in zip(tokens, argv):
        if not isinstance(arg, str):
            return None
        if token.startswith("<") and token.endswith(">"):
            part = token[1:-1]
            if not schema.matches(PARTS[part], arg):
                return None
            values[part] = arg
        elif token != arg:
            return None
    return values


def rest_regexes(form_id):
    """form_id の REST の完全な正規表現（bash の [[ =~ ]] と re.fullmatch で同じ意味。window-allowlist.json と照合する）"""
    result = []
    for fid, form in REST_FORMS:
        if fid != form_id:
            continue
        parts = []
        for token in form.split(" "):
            if token.startswith("<") and token.endswith(">"):
                parts.append("(" + PARTS[token[1:-1]] + ")")
            else:
                parts.append(token)
        result.append(" ".join(parts))
    return result


def classify(argv):
    """(form_id, 値) を返す。bash だけの形・B01 の REST の形（run の無いもの）・合わない形は UsageError"""
    values = match_form(argv, PY_B01_FORM)
    if values is not None:
        return "B01", values
    for form_id, form in REST_FORMS:
        values = match_form(argv, form)
        if values is None:
            continue
        if form_id in BASH_ONLY or form_id == "B01":
            raise UsageError("このサブコマンドは bb.sh の段で処理します（python には渡しません）")
        return form_id, values
    raise UsageError()


def _cmd_of(argv):
    words = [arg for arg in argv[:2] if isinstance(arg, str) and arg.isalpha() and arg.islower()]
    if words and words[0] == "selftest":
        return "selftest"
    return " ".join(words) if len(words) == 2 else "?"


# ---- 担当のモジュール（importlib を使わない。import 文で固定する）----


def module_main(form_id, argv):
    """form_id を担当するモジュールの main を返す（無ければ ImportError）"""
    if form_id == "B04":
        from scope import args as module
    elif form_id == "B05":
        from preflight import preflight as module
    elif form_id in ("B06", "B30"):
        from tree import tree_guard as module
    elif form_id in ("B07", "B10"):
        from scope import scope_guard as module
    elif form_id in ("B08", "B09"):
        from scope import consent as module
    elif form_id in ("B11", "B12"):
        from scope import ask as module
    elif form_id == "B13":
        from preflight import mode as module
    elif form_id == "B14":
        from scope import plan as module
    elif form_id == "B15":
        from inventory import inventory as module
    elif form_id in ("B16", "B17"):
        from inventory import work as module
    elif form_id == "B18":
        from intel import lockfile as module
    elif form_id == "B19":
        from intel import intel_net as module
    elif form_id in ("B20", "B22"):
        from ledger import ledger as module
    elif form_id == "B21":
        from ledger import acceptance as module
    elif form_id in ("B23", "B24", "B27"):
        from ledger import judge as module
    elif form_id == "B25":
        from probe import witness as module
    elif form_id == "B26":
        from probe import probe_net as module
    elif form_id == "B28":
        from report import report_render as module
    elif form_id == "B29":
        from ledger import nsm as module
    elif form_id == "B33" and argv[1] == "fetch":
        from refresh import refresh_net as module
    elif form_id == "B33":
        from refresh import refresh_scan as module
    else:
        raise ImportError("担当のモジュールがありません: " + form_id)
    main = getattr(module, "main", None)
    if not callable(main):
        raise ImportError("main がありません: " + form_id)
    return main


def _load_sanitizer():
    """封筒の秘匿の検査（report/mask.py の mask_text(text) -> text）。まだ無ければ None"""
    try:
        from report import mask
    except ImportError:
        return None
    function = getattr(mask, "mask_text", None)
    return function if callable(function) else None


# ---- 共通の確認 ----


class Interp(object):
    """起動した python の情報（B01 が venv.json を書くのに使う。試験では偽の値を渡す）"""

    def __init__(self, executable, prefix, base_prefix, base_executable, version, argv0):
        self.executable = executable
        self.prefix = prefix
        self.base_prefix = base_prefix
        self.base_executable = base_executable
        self.version = version
        self.argv0 = argv0

    @classmethod
    def current(cls):
        return cls(
            sys.executable,
            sys.prefix,
            sys.base_prefix,
            getattr(sys, "_base_executable", None),
            platform.python_version(),
            sys.argv[0] if sys.argv else "",
        )


def require_work(deps, run_id):
    """作業フォルダが python の求めたホーム側の基点にあるか（無ければ食い違いか終わった実行。終了コード 13）"""
    work = paths.work_dir(deps, run_id)
    if not safe_io.is_dir_nofollow(work):
        raise BBError("作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）: " + safe_io.to_slash(work), exit_code=13)
    return work


def entry_spelling(argv0):
    """ENTRY（bb.sh の絶対パスの綴り）。cli.py の綴りから求め、実体パスにはしない（3.1 の 3 は文字列の比較）"""
    absolute = os.path.abspath(argv0)
    entry = safe_io.to_slash(os.path.join(os.path.dirname(absolute), "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        raise BBError("プラグインの場所に使えない文字があり、窓の中の命令を組み立てられません", exit_code=13)
    if "/./" in entry or "/../" in entry or entry.startswith("~") or not entry.endswith("/entry/bb.sh"):
        raise BBError("プラグインの場所の綴りが想定と違います", exit_code=13)
    if not safe_io.is_file_nofollow(entry):
        raise BBError("bb.sh が見つかりません: " + entry, exit_code=13)
    return entry


def _first_time(deps):
    """最初の画面の 2 行（FT-SC1・SC2）を出すか。登録簿に対象が 1 件も無ければ初回とみなす"""
    return not registry.list_target_keys(deps)


def _venv_record(deps, run_id):
    try:
        record = safe_io.read_json(paths.venv_json_path(deps, run_id), base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("venv.json を読めません", exit_code=13)
    if schema.validate(record, schema.VENV) or record.get("run_id") != run_id:
        raise BBError("venv.json の形が違います", exit_code=13)
    return record


def _work_paths(deps, run_id):
    return {
        "root": safe_io.to_slash(paths.work_dir(deps, run_id)),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
    }


# ---- B01 session start（python の段）----


def session_start(deps, mode, run_id, interp):
    work = require_work(deps, run_id)
    roots = paths.roots(deps)
    venv = paths.venv_dir(deps, run_id)
    if not safe_io.same_path(interp.prefix, venv):
        raise BBError("bash が作った作業フォルダと python のホーム側の基点が食い違います（HOME と USERPROFILE を確かめてください）", exit_code=13)
    if mode != "selftest" and safe_io.exists(paths.global_stop_path(deps)):
        raise BBError(
            "停止ファイルが残っているので開始しません。削除してから始めてください: " + safe_io.to_slash(paths.global_stop_path(deps)),
            exit_code=13,
        )
    cfg_path = os.path.join(venv, "pyvenv.cfg")
    try:
        cfg = safe_io.read_bytes(cfg_path, base=work, max_bytes=65536)
    except safe_io.SafeIOError:
        raise BBError("venv の pyvenv.cfg を読めません", exit_code=13)
    record = {
        "schema": "bb.venv/1",
        "run_id": run_id,
        "python": safe_io.to_slash(os.path.abspath(interp.executable)),
        "python_realpath": safe_io.to_slash(safe_io.realpath(interp.executable)),
        "pyvenv_cfg": safe_io.to_slash(cfg_path),
        "pyvenv_cfg_sha256": jsonio.sha256_hex(cfg),
        "base_executable": safe_io.to_slash(safe_io.realpath(interp.base_executable)) if interp.base_executable else None,
        "base_prefix": safe_io.to_slash(safe_io.realpath(interp.base_prefix)),
        "python_version": interp.version,
        "created_at": jsonio.iso_utc(deps.now()),
    }
    if schema.validate(record, schema.VENV):
        raise BBError("venv のパスに使えない文字があります（\" と \\ と制御文字を含むパスは扱いません）", exit_code=13)
    entry = entry_spelling(interp.argv0)
    safe_io.write_json(paths.venv_json_path(deps, run_id), record, roots)
    for folder in (paths.inbox_dir(deps, run_id), paths.workspace_dir(deps, run_id), paths.packets_dir(deps, run_id), paths.tmp_dir(deps, run_id)):
        safe_io.ensure_dir(folder, roots)
    state = window.new_state(run_id, mode)
    state["steps"].append({"cmd": "session start", "at": jsonio.iso_utc(deps.now())})
    window.save_state(deps, run_id, state)
    swept = window.sweep(deps)
    leftover = window.leftover_work(deps, run_id)
    data = {
        "run_id": run_id,
        "mode": mode,
        "entry": entry,
        "work": safe_io.to_slash(work),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
        "swept": swept,
        "leftover_work": leftover,
        "canary": None,
    }
    # 表示を先に作る（固定文が読めずに失敗したとき、pending を残さない）
    display = []
    if mode in ("audit", "retest") and _first_time(deps):
        display.extend([fixedtext.get("FT-SC1"), fixedtext.get("FT-SC2")])
    if leftover:
        display.append("前回までの実行で残った作業フォルダが %d 件あります（自動では消しません）: %s" % (leftover, safe_io.to_slash(paths.work_root(deps))))
    next_steps = []
    if mode in ("audit", "retest"):
        nonce = window.issue_pending(deps, run_id, entry)
        data["canary"] = {"nonce": nonce}
        rest = "--run %s --nonce %s" % (run_id, nonce)
        next_steps = [output.bash_next(entry, "canary fire " + rest), output.bash_next(entry, "canary check " + rest)]
    elif mode == "refresh":
        next_steps = [output.bash_next(entry, "refresh scan --run " + run_id)]
    return output.envelope("session start", run_id, 0, display=display, next_=next_steps, data=data)


# ---- B03 canary check ----


def steps_before_canary(state):
    """LD-94 の (3)・LD-98 の (3): B03 の前に手順が進んでいたか（state.steps に session start のほかの段がある、read_steps が
    空でない、または steps_started〔起動した B04〜B30。終了コードによらない〕が空でない）。形の違う欄は進んでいたとして扱う
    （止める側に倒す）"""
    steps = state.get("steps")
    if not isinstance(steps, list):
        return True
    if any(not isinstance(step, dict) or step.get("cmd") != "session start" for step in steps):
        return True
    for field in ("read_steps", "steps_started"):
        started = state.get(field, [])
        if not isinstance(started, list) or started:
            return True
    return False


def canary_check(deps, run_id, nonce, entry_flags=None):
    """B03。entry_flags は Bash の道具の環境の印（LD-89 の (1)。試験の注入口で、既定は envpolicy.entry_env_flags）"""
    require_work(deps, run_id)
    state = window.load_state(deps, run_id)
    # LD-87 の (5): B03 は 1 つの実行で 1 回だけ（窓の中で再実行して state.hook を書き換え、窓の消失の検出を外す経路を塞ぐ）。
    # 状態を変えずに使い方の誤り（終了コード 2）で返す
    if state.get("hook") is not None:
        raise UsageError(CANARY_TWICE_MESSAGE)
    result = window.check_canary(deps, run_id, nonce, entry_flags)
    pending, _status = window.read_pending(deps, nonce)
    detail = result["detail"]
    # LD-94 の (3): B03 の前に手順が進んでいた実行は、canary の記録が合っても合格にしない（窓の無いまま進んだ段を含む実行を
    # 「フック確認済み」にしない）。canary の記録が合わないときは、その理由（detail）のまま
    progressed = steps_before_canary(state)
    if result["confirmed"] and progressed:
        detail = "steps_before"
    opened = None
    if result["confirmed"] and not progressed:
        venv = _venv_record(deps, run_id)
        capability = {
            "deny_effective": True,
            "permission_mode": result["permission_mode"],
            "agent_context": result["agent_context"],
            "canary_at": result["record"]["observed_at"],
        }
        try:
            opened = window.create_window(
                deps,
                result["session_id"],
                run_id,
                state["mode"],
                venv,
                pending["entry"],
                _work_paths(deps, run_id),
                capability,
            )
        except window.WindowUnsafe:
            detail = "unsafe_paths"
        if opened is not None:
            # LD-95 の (4): 窓を開くときに、そのセッションの回答の記録（answers・answers-used）を消す（窓の前に置いた記録を、窓の中の
            # B12 に使わせない）。窓を開いた後に消す（窓の中ではモデルが制御面に書けない）。消せなければ窓を閉じて、開かなかった扱い
            try:
                window.clear_answers(deps, result["session_id"])
            except (safe_io.SafeIOError, OSError):
                window.close_window(deps, result["session_id"])
                opened = None
                detail = "unsafe_paths"
        if opened is not None:
            # LD-87 の (1): 窓を開いたセッションに封印を置く（窓を閉じても残る）。置けなければ窓も閉じて、開かなかった扱いにする
            # （封印の無い窓を残さない。封印を先に置くと、窓を開けなかったときに静的・設定・依存まで止まるので後に置く）
            try:
                window.create_seal(deps, result["session_id"], run_id)
            except (window.WindowUnsafe, safe_io.SafeIOError):
                window.close_window(deps, result["session_id"])
                opened = None
                detail = "unsafe_paths"
    if pending is not None:
        window.remove_pending(deps, nonce)
    now = jsonio.iso_utc(deps.now())
    if opened is not None:
        state["session_id"] = result["session_id"]
        state["hook"] = {"status": "confirmed", "detail": None, "at": now}
    else:
        state["hook"] = {"status": "not_confirmed", "detail": detail, "at": now}
    state["steps"].append({"cmd": "canary check", "at": now})
    window.save_state(deps, run_id, state)
    data = {
        "hook": "confirmed" if opened is not None else "not_confirmed",
        "detail": None if opened is not None else detail,
        "session_id": result["session_id"] if opened is not None else None,
        "permission_mode": result["permission_mode"],
        "agent_context": result["agent_context"],
    }
    reason_codes = [] if opened is not None else ["HOOK_NOT_CONFIRMED"]
    display = []
    if opened is None and result.get("entry_env_flags"):
        # LD-89 の (1): あった変数の名前だけを並べる（値は出さない）
        display.append(ENTRY_ENV_MESSAGE % "・".join(envpolicy.entry_env_names(result["entry_env_flags"])))
    if progressed:
        display.append(STEPS_BEFORE_MESSAGE)
    return output.envelope("canary check", run_id, 0, reasons=reason_codes, display=display, data=data)


# ---- B31 session end（python の段。venv と作業フォルダの削除は bash の段）----


def sealed_by_run(deps, state):
    """その実行が窓を開いて封印を置き、封印がいまも残っているか（B03 の合格は封印を置けたときだけ。LD-87 の (1)）"""
    hook = state.get("hook") if isinstance(state, dict) and isinstance(state.get("hook"), dict) else {}
    sid = state.get("session_id") if isinstance(state, dict) else None
    return hook.get("status") == "confirmed" and schema.is_session_id(sid) and window.is_sealed(deps, sid)


def session_end(deps, run_id):
    require_work(deps, run_id)
    state = window.load_state(deps, run_id)
    closed = window.close_for_run(deps, run_id)
    display = []
    data = {"closed": closed, "data_root": state["data_root"], "target_dir": None}
    if state["target_key"]:
        entry = registry.load(deps, state["target_key"])
        if entry is not None:
            registry.touch(deps, state["target_key"])
            data["target_dir"] = entry["target_dir"]
            display.append("保存先: " + entry["target_dir"])
            if entry["asset_class"] == "customer":
                display.append(fixedtext.get("FT-L"))
    # 窓を開かなかった実行（HOOK_NOT_CONFIRMED）には封印が無いので出さない
    if sealed_by_run(deps, state):
        display.append(SEALED_SESSION_MESSAGE)
    state["steps"].append({"cmd": "session end", "at": jsonio.iso_utc(deps.now())})
    window.save_state(deps, run_id, state)
    return output.envelope("session end", run_id, 0, display=display, data=data)


# ---- 入口 ----


def _error_from(exc, cmd, run_id):
    display = [exc.message]
    if exc.stop is not None:
        display.extend(reasons.display_lines(exc.stop))
    try:
        env = output.envelope(cmd, run_id, exc.exit_code, stop=exc.stop, reasons=exc.reasons, display=display, data=exc.data)
    except BBError:
        env = output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    return env


def window_lost(state, extended, form_id):
    """窓を開いた実行（state.hook が confirmed）で、B04〜B30 の前に窓を延ばせなかった（印が無い・閉じた・期限切れ・壊れた）か"""
    hook = state.get("hook") if isinstance(state, dict) else None
    return isinstance(hook, dict) and hook.get("status") == "confirmed" and form_id in WINDOW_FORMS and extended is None


def _fallback_entry():
    entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _sealed_quietly(deps, state):
    """窓の消失の封筒の影響の文を選ぶための、窓を開いたセッションの封印の有無（確かめられなければ無いとして扱い、
    フックが止めない側の文を出す。止める働きを言い過ぎない）"""
    try:
        return bool(sealed_by_run(deps, state))
    except Exception:
        return False


def window_lost_envelope(cmd, run_id, sealed=False):
    """LD-56 の (1): 終了コード 10（HOOK_NOT_CONFIRMED）で止め、session end へ進ませる。影響の文は、窓を開いたセッションに
    封印が残っているか（sealed）で選ぶ（LD-94 の補い。封印のモードでは窓の外の道具の呼び出しもフックが止める）"""
    impact = WINDOW_LOST_IMPACT_SEALED if sealed else WINDOW_LOST_IMPACT_UNSEALED
    stop = reasons.book().stop("HOOK_NOT_CONFIRMED", impact=impact)
    entry = _fallback_entry()
    next_steps = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    display = [WINDOW_LOST_MESSAGE] + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, display=display, next_=next_steps, data={"window": "lost"})


def _record_started(deps, run_id, form_id):
    """起動する B04〜B30 の段の ID を state.steps_started に（LD-98 の (3)）、対象を読む段なら state.read_steps にも（LD-85）足す
    （同じ ID は 1 回だけ。起動の順。1 回の書き込み）。読めない・書けなければ BBError（呼び手は段を起動しない）"""
    state = window.load_state(deps, run_id)
    changed = False
    for field, wanted in (("steps_started", form_id in WINDOW_FORMS), ("read_steps", form_id in READ_FORMS)):
        if not wanted:
            continue
        started = state.get(field)
        started = list(started) if isinstance(started, list) else []
        if form_id not in started:
            state[field] = started + [form_id]
            changed = True
    if changed:
        window.save_state(deps, run_id, state)


def _record_step(deps, run_id, cmd):
    try:
        window.record_step(deps, run_id, cmd)
    except Exception:
        output.note("steps を記録できませんでした")


def main(argv, deps=None, out=None, interp=None):
    """argv（REST の語の並び）を処理して終了コードを返す。封筒は out（既定は標準出力）に 1 行で出す"""
    argv = list(argv)
    cmd = _cmd_of(argv)
    run_id = None
    output.configure(sanitizer=_load_sanitizer())
    try:
        deps = deps_mod.ensure(deps)
        form_id, values = classify(argv)
        run_id = values.get("R")
        if form_id == "B01":
            env = session_start(deps, values["M"], run_id, interp or Interp.current())
        elif form_id == "B03":
            env = canary_check(deps, run_id, values["N"])
        elif form_id == "B31":
            env = session_end(deps, run_id)
        else:
            require_work(deps, run_id)
            try:
                state = window.load_state(deps, run_id)
            except BBError:
                state = None
            # LD-94 の (3)（案 B）: B03 の前（state.hook が None の間）の B04〜B30 は動いたままで、フック未確認の実行と同じ扱い。
            # 窓の無いまま進んだ段を含む実行は、その後の B03 が合格にしない（steps_before_canary）
            if state is not None:
                try:
                    extended = window.extend_for_run(deps, run_id, state.get("session_id"))
                except BBError:
                    extended = None
                if window_lost(state, extended, form_id):
                    return output.emit(window_lost_envelope(cmd, run_id, _sealed_quietly(deps, state)), out)
            if form_id in WINDOW_FORMS:
                # LD-98 の (3): B04〜B30 は、起動した時点で（終了コードによらず）state.steps_started に記録する（B03 の
                # steps_before が見る）。LD-85 の穴の補い: 対象を読む段は state.read_steps にも記録する（範囲を変える段の判定が、
                # 読んだことを見落とさないように）。記録できなければ段を起動しない
                _record_started(deps, run_id, form_id)
            try:
                handler = module_main(form_id, argv)
            except ImportError:
                return output.emit(output.error_envelope(cmd, run_id, 1, MISSING_MESSAGE), out)
            code = handler(argv, deps)
            code = 1 if isinstance(code, bool) or not isinstance(code, int) else code
            if code == 0:
                _record_step(deps, run_id, cmd)
            return code
        return output.emit(env, out)
    except BBError as exc:
        return output.emit(_error_from(exc, cmd, run_id), out)
    except Exception as exc:
        output.note("想定外の例外: " + exc.__class__.__name__)
        return output.emit(output.error_envelope(cmd, run_id, 1, INTERNAL_MESSAGE), out)
