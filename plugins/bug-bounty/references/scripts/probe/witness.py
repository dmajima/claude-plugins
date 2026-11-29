# nonce の発行と、witness・発行の記録の照合と消費（probe の側。08-impl-contracts の 2.3・3.2 の B25・3.3 の 7・4.1・4.4・5.9、
# SC-7、AC-11・INV-31・INV-33）
# - 発行の記録: 窓があれば control/{sid}/nonce/{sha256(nonce)}.json（schema bb.nonce/1。期限は発行から 300 秒）。
#   窓の無い local（フック未確認）は state.json の local_nonce に置く（制御面に書かない。4.1）
# - witness: フック（hooks/guard.py）が B26 の許可形を見て control/{sid}/witness/{sha256(nonce)}.json に書く
# - probe（B26）は、local 以外では発行の記録と witness の両方を求める。run_id・plan_hash・nonce_sha256 の一致、witness の
#   observed_at が発行の後で期限内、どちらも未消費を確かめ、両方に consumed_at を書いてから送る。無ければ送信 0
#   （HOOK_NOT_CONFIRMED）。local は witness の有無を記録するだけで送る（「フック未確認（local）」を記録と報告書に出す）
# - 「記録がある = フックが生きている」は確かめられない（X。フックが止まった状態で記録を偽造する経路は塞げない）。
#   環境の不備の検出として扱う（SC-7）
# B25 `probe prepare --run <R>`: 停止ファイル（2 か所）と送る前の門を確かめてから nonce を発行し、probe run の命令と
# Bash の timeout（next の timeout_ms。計画の予定所要 + 余裕。上限 600,000）・停止ファイルの作り方を返す。
# 面の関門（probe.surface_gate。Cowork は 0.1.0 では送らない）は停止ファイルの確かめより前に見る（送らない面では、残った
# 停止ファイルで手順を止めず、retest は静的の再検査の続き〔after_steps〕へ進める。U12）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timedelta

import probe
import scope as scope_common
from core import BBError, jsonio, output, paths, safe_io, schema, window
from core import deps as deps_mod
from scope import plan as plan_mod
from runlog import run_log

NONCE_TTL_S = probe.NONCE_TTL_S
# 1 セッションの制御面に残す発行の記録の上限（本モジュールで決定。超えたら古いものから消して新しいものを置く）
NONCE_KEEP_MAX = 8
CONTROL = "control"
STATE = "state"
RECORD_MAX_BYTES = 65536


# ---- 発行 ----


def new_record(run_id, plan_hash, nonce, now):
    return {
        "schema": "bb.nonce/1",
        "run_id": run_id,
        "plan_hash": plan_hash,
        "nonce_sha256": jsonio.sha256_hex(nonce),
        "issued_at": jsonio.iso_utc(now),
        "expires_at": jsonio.iso_utc(now + timedelta(seconds=NONCE_TTL_S)),
        "consumed_at": None,
    }


def sweep(deps, sid, room=1):
    """制御面の発行の記録と witness の掃除。期限を過ぎた・壊れた・名前の合わない記録と、対の発行の記録の無い witness を消し、
    これから置く room 件を足しても上限（NONCE_KEEP_MAX）を超えないように古いものから消す。消した発行の記録の数を返す
    （期限ちょうどは残す。消した記録の nonce は、フックも probe も以後は通さない）"""
    roots = paths.roots(deps)
    now = deps.now()
    nonce_folder = paths.nonce_dir(deps, sid)
    witness_folder = paths.witness_dir(deps, sid)
    live = []
    removed = 0
    for name in safe_io.listdir(nonce_folder):
        if name.startswith(".") or not name.endswith(".json"):
            continue
        path = os.path.join(nonce_folder, name)
        record, _why = _read_control(deps, path, schema.NONCE_RECORD)
        times = _times(record, ("issued_at", "expires_at")) if record is not None else None
        if record is None or times is None or name != record["nonce_sha256"] + ".json" or now > times[1]:
            removed += _remove_pair(deps, roots, nonce_folder, witness_folder, name)
            continue
        live.append((times[0], name))
    live.sort()
    while live and len(live) + room > NONCE_KEEP_MAX:
        _issued, name = live.pop(0)
        removed += _remove_pair(deps, roots, nonce_folder, witness_folder, name)
    kept = set(name for _issued, name in live)
    for name in safe_io.listdir(witness_folder):
        if name.endswith(".json") and not name.startswith(".") and name not in kept:
            _remove(os.path.join(witness_folder, name), roots)
    return removed


def _remove(path, roots):
    """在るときだけ消す（フォルダの無いパスは safe_io が拒むので先に確かめる）"""
    return safe_io.exists(path) and safe_io.remove_file(path, roots)


def _remove_pair(deps, roots, nonce_folder, witness_folder, name):
    _remove(os.path.join(witness_folder, name), roots)
    return 1 if _remove(os.path.join(nonce_folder, name), roots) else 0


def issue(deps, ctx, plan_hash, env_class):
    """nonce を発行して記録する。(nonce, 記録, 置き場所)。置き場所は control（窓の制御面）か state（窓の無い local）。
    窓が無く local でもないときは (None, None, None)（フックが握手を書けないので送らない）"""
    if ctx.window_sid is None and env_class != "local":
        return None, None, None
    nonce = deps.token_hex(16)
    if not schema.is_nonce(nonce):
        raise BBError("nonce を作れません", exit_code=1)
    record = new_record(ctx.run_id, plan_hash, nonce, deps.now())
    if schema.validate(record, schema.NONCE_RECORD):
        raise BBError("nonce の発行の記録の形が違います", exit_code=1)
    if ctx.window_sid is not None:
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.nonce_dir(deps, ctx.window_sid), roots)
        sweep(deps, ctx.window_sid)
        safe_io.write_json(paths.nonce_path(deps, ctx.window_sid, nonce), record, roots)
        return nonce, record, CONTROL
    window.update_state(deps, ctx.run_id, local_nonce=record)
    return nonce, record, STATE


# ---- 照合 ----


class Handshake(object):
    """握手の照合の結果。ok のときだけ送ってよい。witness は照合に通った witness（local で無いときは None）"""

    __slots__ = ("ok", "code", "detail", "issue", "where", "witness", "witness_detail")

    def __init__(self, ok, code=None, detail=None, issue=None, where=None, witness=None, witness_detail=None):
        self.ok = bool(ok)
        self.code = code
        self.detail = detail
        self.issue = issue
        self.where = where
        self.witness = witness
        self.witness_detail = witness_detail


def _read_control(deps, path, spec):
    """(記録か None, 読めない理由か None)。リンクを追わず、ホーム側の基点の中だけを読む"""
    if not safe_io.exists(path):
        return None, "missing"
    try:
        record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=RECORD_MAX_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, "unreadable"
    if schema.validate(record, spec):
        return None, "invalid"
    return record, None


def _times(record, names):
    try:
        return [jsonio.parse_iso_utc(record[name]) for name in names]
    except (KeyError, jsonio.JsonError):
        return None


def issue_problem(record, run_id, plan_hash, digest, now):
    """発行の記録の問題（None なら使える）。期限ちょうどは使える"""
    if record.get("run_id") != run_id:
        return "issue_other_run"
    if record.get("plan_hash") != plan_hash:
        return "issue_plan_mismatch"
    if record.get("nonce_sha256") != digest:
        return "issue_nonce_mismatch"
    if record.get("consumed_at") is not None:
        return "issue_consumed"
    times = _times(record, ("issued_at", "expires_at"))
    if times is None:
        return "issue_invalid"
    issued, expires = times
    if expires != issued + timedelta(seconds=NONCE_TTL_S):
        return "issue_invalid"
    if now < issued:
        return "issue_future"
    if now > expires:
        return "issue_expired"
    return None


def witness_problem(record, issue_record, sid, now):
    """witness の問題（None なら使える）。observed_at は発行の後・期限内・今以前"""
    if record.get("run_id") != issue_record["run_id"]:
        return "witness_other_run"
    if record.get("plan_hash") != issue_record["plan_hash"]:
        return "witness_plan_mismatch"
    if record.get("nonce_sha256") != issue_record["nonce_sha256"]:
        return "witness_nonce_mismatch"
    if record.get("session_id") != sid:
        return "witness_other_session"
    if record.get("consumed_at") is not None:
        return "witness_consumed"
    observed = _times(record, ("observed_at",))
    window_times = _times(issue_record, ("issued_at", "expires_at"))
    if observed is None or window_times is None:
        return "witness_invalid"
    if observed[0] < window_times[0]:
        return "witness_before_issue"
    if observed[0] > window_times[1]:
        return "witness_expired"
    if observed[0] > now:
        return "witness_future"
    return None


def check(deps, ctx, plan_hash, nonce, env_class):
    """握手の照合（消費しない）。local 以外は、窓の制御面の発行の記録と witness の両方が要る（無ければ HOOK_NOT_CONFIRMED）。
    local は発行の記録（制御面か state.json）が要り（無ければ NOT_APPROVED）、witness は有無を記録するだけ"""
    missing_code = "NOT_APPROVED" if env_class == "local" else "HOOK_NOT_CONFIRMED"
    if not schema.is_nonce(nonce) or not schema.matches(schema.PLAN_HASH, plan_hash):
        return Handshake(False, missing_code, "nonce_form")
    digest = jsonio.sha256_hex(nonce)
    now = deps.now()
    sid = ctx.window_sid
    found = None
    where = None
    first_problem = None
    if sid is not None:
        record, why = _read_control(deps, paths.nonce_path(deps, sid, nonce), schema.NONCE_RECORD)
        if record is not None:
            found, where = record, CONTROL
        else:
            first_problem = "issue_" + why
    if found is None and env_class == "local":
        # 窓の無い local の発行の記録は state.json。照合のときに読み直す（ロックを取った後の最新の状態で消費を確かめる）
        record = window.load_state(deps, ctx.run_id).get("local_nonce")
        if isinstance(record, dict) and not schema.validate(record, schema.NONCE_RECORD) and record.get("nonce_sha256") == digest:
            found, where = record, STATE
    if found is None:
        return Handshake(False, missing_code, first_problem or ("no_window" if sid is None else "issue_missing"))
    problem = issue_problem(found, ctx.run_id, plan_hash, digest, now)
    if problem is not None:
        return Handshake(False, missing_code, problem)
    witness = None
    witness_detail = "no_window"
    if sid is not None:
        record, why = _read_control(deps, paths.witness_path(deps, sid, nonce), schema.WITNESS)
        if record is None:
            witness_detail = "witness_" + why
        else:
            witness_detail = witness_problem(record, found, sid, now)
            if witness_detail is None:
                witness = record
    if env_class != "local":
        if where != CONTROL:
            return Handshake(False, "HOOK_NOT_CONFIRMED", "issue_not_in_control")
        if witness is None:
            return Handshake(False, "HOOK_NOT_CONFIRMED", witness_detail)
    return Handshake(True, None, None, found, where, witness, witness_detail)


def consume(deps, ctx, nonce, handshake):
    """発行の記録と witness に consumed_at を書く（使い捨て。書けなければ例外で、送らない）。書いた時刻を返す"""
    if not handshake.ok:
        raise BBError("照合に通っていない握手は消費しません", exit_code=1)
    at = jsonio.iso_utc(deps.now())
    record = dict(handshake.issue)
    record["consumed_at"] = at
    roots = paths.roots(deps)
    if handshake.where == CONTROL:
        safe_io.write_json(paths.nonce_path(deps, ctx.window_sid, nonce), record, roots)
    else:
        window.update_state(deps, ctx.run_id, local_nonce=record)
    if handshake.witness is not None:
        witnessed = dict(handshake.witness)
        witnessed["consumed_at"] = at
        safe_io.write_json(paths.witness_path(deps, ctx.window_sid, nonce), witnessed, roots)
    return at


# ---- B25 probe prepare ----


def run_mode(ctx):
    """計画のモード（retest・scope）。計画を読めないときは実行のモード（state.json）で決める"""
    if isinstance(ctx.plan, dict):
        return ctx.plan.get("mode")
    args = ctx.state.get("args") if isinstance(ctx.state.get("args"), dict) else {}
    return "scope" if args.get("scope_only") else ctx.state.get("mode")


def after_steps(ctx):
    """probe の後の命令（retest は版確認へ。範囲の登録の所有確認はスキルが続きを決める）"""
    if run_mode(ctx) == "retest":
        return [output.bash_next(ctx.entry(), "retest version --run " + ctx.run_id)]
    return []


def log_event(deps, ctx, name, fields, quiet=False):
    """実行記録に出来事を残す。quiet なら失敗しても上げない（送らない側の記録だけ）"""
    try:
        run_log.append_event(deps, run_log.target_context(deps, ctx.run_id, ctx.state), name, fields)
        return True
    except BBError:
        if not quiet:
            raise
        output.note("実行記録に %s を書けませんでした" % name)
        return False


def prepare(deps, run_id, nt=None):
    cmd = "probe prepare"
    ctx = probe.Context(deps, run_id)
    plan_hash = ctx.approval.get("plan_hash") if isinstance(ctx.approval, dict) else None
    result = probe.surface_gate(ctx)
    if result is None:
        present = probe.stop_present(deps, ctx.session_id)
        if present:
            return probe.leftover_envelope(cmd, run_id, present, nt)
        if schema.matches(schema.PLAN_HASH, plan_hash):
            result = probe.gate(ctx, plan_hash)
        else:
            result = probe.Gate(["NOT_APPROVED"], "approval_" + str(ctx.approval_status))
        if result.ok and result.env_class != "local" and ctx.window_sid is None:
            # 窓が無い（期限切れ・未確認）と、フックが握手を書けない。local 以外は送らない
            result = probe.Gate(["HOOK_NOT_CONFIRMED"], "no_window", result.dynamic, result.label, result.env, result.env_class)
    next_after = after_steps(ctx)
    if not result.ok:
        stop, ordered = probe.not_sent_stop(result.codes, detail=result.detail)
        log_event(deps, ctx, "probe_refused", {"stage": "prepare", "code": ordered[0], "detail": result.detail}, quiet=True)
        data = {"prepared": False, "detail": result.detail, "plan_hash": plan_hash if schema.matches(schema.PLAN_HASH, plan_hash) else None}
        display = probe.not_sent_lines(stop, retest=run_mode(ctx) == "retest")
        return output.envelope(cmd, run_id, 0, stop=stop, reasons=ordered, display=display, next_=next_after, data=data)
    nonce, record, where = issue(deps, ctx, plan_hash, result.env_class)
    dynamic = result.dynamic
    log_event(
        deps,
        ctx,
        "probe_prepared",
        {"plan_hash": plan_hash, "nonce_sha256": record["nonce_sha256"], "expires_at": record["expires_at"], "issued_in": where, "count": dynamic["count"]},
    )
    timeout_ms = int(dynamic["bash_timeout_ms"])
    rest = "probe run --run %s --plan-hash %s --nonce %s" % (run_id, plan_hash, nonce)
    pid_file = probe.pid_path(deps, run_id, ctx.window_sid)
    display = [
        "動的確認の準備ができました: %s・ホスト %s・GET / HEAD %d 件・最長 %d 秒。次の命令は Bash の timeout を %d ミリ秒にして、背景に回さずに実行します"
        % (probe.CLASS_LABELS.get(result.env_class, result.env_class), probe.host_of(result.env), dynamic["count"], dynamic["deadline_s"], timeout_ms)
    ]
    display.extend(probe.stop_lines(deps, ctx.session_id, nt))
    display.extend(probe.pid_lines(pid_file, nt))
    if result.env_class == "local" and ctx.window_sid is None:
        display.append(probe.LOCAL_HOOK_NOTE)
    note = plan_mod.harness_note(ctx.permission_mode)
    if note:
        display.append("権限モード %s: %s" % (ctx.permission_mode, note))
    data = {
        "prepared": True,
        "plan_hash": plan_hash,
        "variant": result.label,
        "env_class": result.env_class,
        "count": dynamic["count"],
        "deadline_s": dynamic["deadline_s"],
        "timeout_ms": timeout_ms,
        "nonce_expires_at": record["expires_at"],
        "issued_in": where,
        "witness_required": result.env_class != "local",
        "stop_files": [safe_io.to_slash(path) for _label, path in probe.stop_targets(deps, ctx.session_id)],
        "pid_file": safe_io.to_slash(pid_file),
    }
    return output.envelope(cmd, run_id, 0, display=display, next_=[output.bash_next(ctx.entry(), rest, timeout_ms)], data=data)


def main(argv, deps=None):
    """B25 `probe prepare --run <R>`"""
    deps = deps_mod.ensure(deps)
    values = scope_common.parse_argv(argv, ["probe", "prepare"], [("--run", schema.RUN_ID)])
    return output.emit(prepare(deps, values["--run"]))
