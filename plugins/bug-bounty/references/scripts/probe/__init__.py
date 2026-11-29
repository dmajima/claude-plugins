# 動的確認の送信路（probe）の共通の部品（08-impl-contracts の 2.3・3.2 の B25・B26・4.1・4.4・5.4・5.5・5.9、
# SC-3・SC-5・SC-6・SC-7、AC-05・AC-07・AC-08・AC-11）
# - 停止ファイル（STOP）: 全セッション共通の control/STOP と、セッションごとの control/{sid}/STOP。各要求の前に両方を見る。
#   作るのは利用者だけで、probe は作らない。作り方は OS ごとに出す（Git Bash・macOS・Linux は touch、PowerShell は
#   New-Item、cmd は type nul）。開始のときに残っていれば始めず、削除を促す
# - PID ファイル: 窓があれば control/{sid}/probe.pid、窓の無い local は work/{run_id}/probe.pid（4.1）
# - 実行の材料（Context）: state.json・範囲・計画・承認・承諾。判定に効くファイルは登録簿と一致するものだけを使う（INV-49）
# - 承認した plan_hash の範囲（計画の値なら計画の dynamic、変種の値なら変種の指摘に絞った dynamic）
# - 送る前の門（gate）: 計画・承認の束縛（SC-7 の R-3）・範囲・資産区分（顧客は送らない）・環境区分（production は送らない）・
#   対話（非対話は送らない）・承諾・local の申告。どれか 1 つでも欠ければ送らない（fail-closed）
# - 面の関門（surface_gate。gate の最初と、B25・B26 の停止ファイルの確かめの前）: 動的確認を始めてよい面かを、B03 の面の判定の
#   記録（state.json の surface）・起動した venv の場所から求めた基点の種類（core/paths.py の base_kind）と面の表（core/surface.py
#   の dynamic_allowed）で決める。Cowork（面が cowork か基点が work）は 0.1.0 では送らない（U12・LD-119 の (1)。
#   OUT_OF_RELEASE_SCOPE の細目 cowork_dynamic。retest は静的の再検査だけを続ける）
# ネットワークを使わない（INV-39。送信は probe_net だけ）。書き込みは core/safe_io と scope・runlog の関数だけを通す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os

import scope as scope_common
from core import BBError, jsonio, netpolicy, output, paths, reasons, registry, safe_io, schema, surface, window
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard

NONCE_TTL_S = 300
RESULTS_NAME = "probe-results.json"
RESULTS_SCHEMA = "bb.probe-results/1"
PID_NAME = "probe.pid"
OWNERSHIP_CLASS = plan_mod.OWNERSHIP_CLASS
NOT_SENT_IMPACT = "動的確認の送信は 0 件です。回帰の結果は、動的確認を行わなかったものとして判定します"
LOCAL_HOOK_NOTE = "フック未確認（local）: フックの記録が無いまま、ローカルへの確認を行います（ローカルは記録を求めず、記録と報告書に残します）"
CLASS_LABELS = {"local": "ローカル", "staging": "検証環境"}
# 面の関門（U12・LD-119 の (1)）。理由コードと細目は reason-codes.json の OUT_OF_RELEASE_SCOPE の cowork_dynamic
RELEASE_SCOPE_CODE = "OUT_OF_RELEASE_SCOPE"
COWORK_DYNAMIC = "cowork_dynamic"
COWORK_DYNAMIC_LINE = "Cowork の実行のため、動的確認をしません（この版の範囲外。送信は 0 件）"
COWORK_DYNAMIC_RETEST = "静的の再検査は続けます"
COWORK_DYNAMIC_NEXT = "動的確認は Claude Code の CLI か Desktop の Code の面で行う"
# 面の判定の記録が無い実行（B03 の前・面を記録しない版の B03）の面と基点の種類（基点の既定は pending の base_kind と同じ）
NO_SURFACE = (surface.UNKNOWN, "home")


def surface_of(state, deps=None):
    """B03 の面の判定の記録（state.json の surface。surface.decide の結果）の (面の名前, 基点の種類)。無ければ NO_SURFACE。
    deps を渡すと、起動した python の venv の場所から求めた基点の種類（core/paths.py の base_kind）も見て、記録とどちらかが work
    なら work にする（B03 を飛ばした実行でも Cowork の基点を見落とさない。base_kind が None なら記録のまま）"""
    record = state.get("surface") if isinstance(state, dict) else None
    if isinstance(record, dict) and not schema.validate(record, schema.SURFACE_RECORD):
        name, base = record["name"], record["base"]
    else:
        name, base = NO_SURFACE
    if deps is not None and paths.base_kind(deps) == "work":
        base = "work"
    return name, base


def dynamic_allowed(state, deps=None):
    """動的確認を始めてよい面か（判定は core/surface.py の dynamic_allowed。面と基点の種類は surface_of。面の表を読めなければ
    SurfaceError〔終了コード 1〕で、送らない）"""
    name, base = surface_of(state, deps)
    return surface.dynamic_allowed(surface.load_profiles(), name, base)


# ---- 停止ファイル（STOP）----


def stop_targets(deps, sid=None):
    """[(表示の名前, パス)]。全セッション共通は常に、セッションごとは session_id があるとき"""
    out = [("全セッション共通", paths.global_stop_path(deps))]
    if schema.is_session_id(sid):
        out.append(("このセッションだけ", paths.session_stop_path(deps, sid)))
    return out


def stop_present(deps, sid=None):
    """残っている停止ファイルのパスの並び（中身は見ない。リンクやフォルダでも在れば止める側に倒す）"""
    return [path for _label, path in stop_targets(deps, sid) if safe_io.exists(path)]


def _is_windows(nt=None):
    return os.name == "nt" if nt is None else bool(nt)


def create_commands(path, nt=None):
    """停止ファイルの作り方（OS ごと。付録 E の A の 2）"""
    slash = safe_io.to_slash(path)
    if _is_windows(nt):
        return [
            'Git Bash: touch "%s"' % slash,
            'PowerShell: New-Item -ItemType File -Path "%s"' % slash,
            'cmd: type nul > "%s"' % slash.replace("/", "\\"),
        ]
    return ['touch "%s"' % slash]


def remove_commands(path, nt=None):
    slash = safe_io.to_slash(path)
    if _is_windows(nt):
        return [
            'Git Bash: rm "%s"' % slash,
            'PowerShell: Remove-Item -Path "%s"' % slash,
            'cmd: del "%s"' % slash.replace("/", "\\"),
        ]
    return ['rm "%s"' % slash]


def stop_lines(deps, sid=None, nt=None):
    """承認画面・止めたときの理由文に出す停止ファイルの案内（パスと OS ごとの作り方）"""
    lines = ["止めるとき: 次のどちらかの停止ファイルを作ってください（別のターミナルからでもよい）。probe は各要求の前に両方を確かめ、最長で送信の間隔 + 10 秒で止まります"]
    for label, path in stop_targets(deps, sid):
        lines.append("停止ファイル（%s）: %s" % (label, " ／ ".join(create_commands(path, nt))))
    return lines


def leftover_lines(present, nt=None):
    lines = ["停止ファイルが残っているので、動的確認を始めません。消してから、新しい実行で始め直してください（古い停止ファイルを無視すると、本物の停止の指示も無視することになるため）"]
    for path in present:
        lines.append("消す: " + " ／ ".join(remove_commands(path, nt)))
    return lines


def leftover_envelope(cmd, run_id, present, nt=None):
    """開始のときに停止ファイルが残っている（始めず、削除を促す。終了コード 13。送信 0）"""
    data = {"sent": 0, "stop_files": [safe_io.to_slash(path) for path in present]}
    return output.envelope(cmd, run_id, 13, display=leftover_lines(present, nt), data=data)


# ---- PID ファイル ----


def pid_path(deps, run_id, sid=None):
    """窓があればセッションの制御面、窓が無ければ作業フォルダ（4.1・4.4）"""
    if schema.is_session_id(sid):
        return paths.probe_pid_path(deps, sid)
    return os.path.join(paths.work_dir(deps, run_id), PID_NAME)


def pid_lines(path, nt=None):
    slash = safe_io.to_slash(path)
    if _is_windows(nt):
        how = "taskkill /PID <番号> /F（Git Bash の kill は Windows の PID に効かないので使わない）"
    else:
        how = "kill <番号>"
    return ["補助の止め方: 実行中は PID ファイル（%s）に番号を書きます。%s" % (slash, how)]


# ---- 実行の材料 ----


class Context(object):
    """B25・B26 の材料。判定に効くファイル（範囲・計画・承認・承諾）は登録簿と一致したものだけ（一致しなければ None と状態）"""

    def __init__(self, deps, run_id):
        state = scope_common.load_state(deps, run_id)
        scope_common.require_target(state)
        self.deps = deps
        self.run_id = run_id
        self.state = state
        self.scope_doc, self.scope_status, self.loc = scope_guard.load_scope(deps, state)
        if self.loc is not None:
            self.plan, self.plan_status, _loc = plan_mod.load_plan(deps, state, run_id)
            self.approval, self.approval_status = scope_common.read_registered(deps, self.loc, scope_common.run_rel(run_id, "approval.json"))
            self.consent_doc, self.consent_status = consent_mod.load_consent(deps, self.loc)
        else:
            self.plan, self.plan_status = None, registry.FILE_MISSING
            self.approval, self.approval_status = None, registry.FILE_MISSING
            self.consent_doc, self.consent_status = None, registry.FILE_MISSING
        self.attended = scope_common.attended_value(state)
        sid = state.get("session_id")
        self.session_id = sid if schema.is_session_id(sid) else None
        self.window = None
        if self.session_id is not None:
            win, status = window.read_window(deps, self.session_id)
            if status == window.STATUS_OK and win.get("run_id") == run_id:
                self.window = win

    @property
    def window_sid(self):
        """開いている窓の session_id（窓が無い・期限切れ・別の実行なら None）"""
        return self.session_id if self.window is not None else None

    @property
    def hook_confirmed(self):
        hook = self.state.get("hook")
        return isinstance(hook, dict) and hook.get("status") == "confirmed"

    @property
    def permission_mode(self):
        """canary の記録の権限モード（窓の印の capability。表示と記録だけで、拒否に使わない〔U5〕）"""
        if self.window is None:
            return None
        value = (self.window.get("capability") or {}).get("permission_mode")
        return value if schema.matches(schema.PERMISSION_MODE, value) else None

    def entry(self):
        return scope_common.entry_spelling(self.deps, self.run_id)

    def results_path(self):
        return self.loc.path(scope_common.run_rel(self.run_id, RESULTS_NAME)) if self.loc is not None else None


def approved_dynamic(plan, plan_hash):
    """plan_hash が計画の値なら計画の dynamic、変種の値なら変種の指摘に絞った dynamic（件数と予定所要は計算し直したもの）。
    (dynamic, 変種の名前) か (None, None)。計算し直した plan_hash が記録と合わない計画は使わない"""
    if not isinstance(plan, dict) or not isinstance(plan.get("dynamic"), dict) or not schema.matches(schema.PLAN_HASH, plan_hash):
        return None, None
    hashes = scope_guard.plan_hashes(plan)
    if plan_hash not in hashes:
        return None, None
    if plan_hash == plan["plan_hash"]:
        return plan["dynamic"], None
    for variant in plan.get("variants") or []:
        if variant.get("plan_hash") == plan_hash:
            narrowed = scope_common.variant_plan(plan, variant).get("dynamic")
            if not isinstance(narrowed, dict) or not narrowed.get("requests"):
                return None, None
            return narrowed, variant["label"]
    return None, None


class Gate(object):
    """送る前の門の結果。codes が空のときだけ送ってよい"""

    __slots__ = ("codes", "detail", "dynamic", "label", "env", "env_class")

    def __init__(self, codes, detail=None, dynamic=None, label=None, env=None, env_class=None):
        self.codes = list(codes)
        self.detail = detail
        self.dynamic = dynamic
        self.label = label
        self.env = env
        self.env_class = env_class

    @property
    def ok(self):
        return not self.codes


def surface_gate(ctx):
    """面の関門。動的確認を始めてよい面でなければ OUT_OF_RELEASE_SCOPE（細目 cowork_dynamic）の Gate、よければ None"""
    if dynamic_allowed(ctx.state, ctx.deps):
        return None
    return Gate([RELEASE_SCOPE_CODE], COWORK_DYNAMIC)


def gate(ctx, plan_hash):
    """面・計画・承認・範囲・資産区分・環境区分・対話・承諾を確かめる（どれも欠けていなければ送ってよい）。
    承認は確かめるだけで使わない（使い捨ての印は送る直前に scope_guard.consume_approval が書く）"""
    deps = ctx.deps
    blocked = surface_gate(ctx)
    if blocked is not None:
        return blocked
    if ctx.plan is None:
        return Gate(["NOT_APPROVED"], "plan_" + str(ctx.plan_status))
    if ctx.plan.get("mode") not in ("retest", "scope") or not isinstance(ctx.plan.get("dynamic"), dict):
        return Gate(["NOT_APPROVED"], "plan_without_dynamic")
    dynamic, label = approved_dynamic(ctx.plan, plan_hash)
    if dynamic is None:
        return Gate(["NOT_APPROVED"], "plan_hash_mismatch")
    if ctx.approval is None:
        return Gate(["NOT_APPROVED"], "approval_" + str(ctx.approval_status), dynamic, label)
    ok, detail = scope_guard.check_approval(ctx.approval, ctx.plan, ctx.run_id, ctx.state.get("target_key"), deps.now(), plan_hash)
    if not ok:
        return Gate(["NOT_APPROVED"], "approval_" + str(detail), dynamic, label)
    if ctx.scope_doc is None:
        return Gate(["OUT_OF_SCOPE"], "scope_" + str(ctx.scope_status), dynamic, label)
    env = scope_guard.env_by_id(ctx.scope_doc, dynamic["env_id"])
    codes = scope_guard.dynamic_codes(
        ctx.scope_doc["asset_class"], env, ctx.attended, ctx.hook_confirmed, ctx.consent_doc, scope_common.today(deps), phase="send"
    )
    if codes:
        return Gate(codes, "dynamic_codes", dynamic, label, env)
    klass = scope_guard.env_class(env)
    if klass != dynamic["class"]:
        return Gate(["OUT_OF_SCOPE"], "env_class_changed", dynamic, label, env)
    return Gate([], None, dynamic, label, env, klass)


def not_sent_stop(codes, impact=None, detail=None):
    """送信の未実施の主な理由（6.3 の 3 要素。先頭は 6.1 の順の先頭、残りは「ほか」）。detail が面の関門の細目（cowork_dynamic）で
    先頭が OUT_OF_RELEASE_SCOPE なら、3 要素に細目と次の手段（CLI か Code の面）を足す"""
    book = reasons.book()
    ordered = book.sort(list(codes))
    if detail == COWORK_DYNAMIC and ordered[0] == RELEASE_SCOPE_CODE:
        stop = book.stop(ordered[0], impact=impact or NOT_SENT_IMPACT, detail=COWORK_DYNAMIC, others=ordered[1:], next_extra=COWORK_DYNAMIC_NEXT)
        return stop, ordered
    return book.stop(ordered[0], impact=impact or NOT_SENT_IMPACT, others=ordered[1:]), ordered


def not_sent_lines(stop, retest=False):
    """送らなかったときの display（6.3 の 3 行。面の関門は先頭に 1 行を足す。retest は静的の再検査を続けることも書く）"""
    lines = reasons.display_lines(stop)
    if stop.get("detail") != COWORK_DYNAMIC:
        return lines
    head = COWORK_DYNAMIC_LINE + ("。" + COWORK_DYNAMIC_RETEST if retest else "")
    return [head] + lines


def host_of(env):
    """環境の最初の base_url のホスト（表示と所有確認の照合に使う。読めなければ「不明」）"""
    try:
        return netpolicy.parse_url(env["base_urls"][0]).host
    except (KeyError, IndexError, TypeError, ValueError, BBError):
        return "不明"


def now_iso(deps):
    return jsonio.iso_utc(deps.now())
