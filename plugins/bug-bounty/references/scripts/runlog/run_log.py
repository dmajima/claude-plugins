# 実行記録（08-impl-contracts の 2.3・4.3・4.5・5.7、SC-13・INV-06・INV-22・INV-26・INV-29・INV-50、AC-07・AC-47）
# - {対象フォルダ}/runs/{run_id}/runlog.jsonl に 1 行ずつ追記する（連番 seq と前の行の SHA-256 prev。fsync まで）
# - 追記のたびに全体の連鎖と登録簿の末尾（行数・最後の行の SHA-256）を確かめ、追記の後に末尾を登録簿に書く
# - 連鎖の検証は改ざんの検出であって防止ではない（欠番・重複・並べ替え・削除・切り詰め・途中までの行・改ざん）
# - 照合の集計: 計画・送信・応答・タイムアウト・結果不明・計画外・停止理由。intent だけで result の無い行は「結果不明」
# - 連鎖の部品（target_context・read_chain・append_rows・verify_bytes）は指摘台帳（ledger/ledger.py）も使う
#
# 行の 1 件 = 正規化 JSON + LF。prev は前の行のバイト列（LF を含む）の SHA-256 で、最初の行は 0 が 64 個
# 書き込みと追記は safe_io だけを通す。実行記録に書くのはこのモジュールだけ（2.2）
#
# 報告書（report）と probe が使う関数:
#   target_context(deps, run_id)                       → 対象の文脈（TargetContext）
#   append_event(deps, ctx, name, fields)               → event の行（plan_created・answer_recorded など）
#   append_intent(deps, ctx, plan_item_id, request_id, method, url, dest_ip)  → 送る前の intent（書けなければ送らない）
#   append_result(deps, ctx, request_id, status, elapsed_ms, derived, error)  → result
#   append_stop(deps, ctx, reason)                      → stop
#   append_capability(deps, ctx, permission_witness, egress, source_restriction, proxy)
#                                                       → probe の強制の強さと witness の権限モード（event の probe_capability）
#   append_summary(deps, ctx, planned_ids)              → 照合の集計の行
#   capability_of(load の結果)                          → 報告書の実施概要の強制の強さ・権限モード・ハーネスの注記
#   load(deps, ctx, run_id=None, planned_ids=None)      → {status, problems, rows, header, collation}
#   collate(rows, planned_ids) と collation_lines(c)    → 照合の集計と表示の行
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

from core import BBError, jsonio, paths, registry, safe_io, schema, window

RUNLOG_NAME = "runlog.jsonl"
ZERO = jsonio.ZERO_HASH
CHAIN_MAX_BYTES = 64 * 1024 * 1024
ROW_MAX_BYTES = 256 * 1024
MAX_PROBLEMS = 50

# 連鎖の排他（登録簿の排他と同じ作り。名前を分けて入れ子にしても待ち合わない）
LOCK_STALE_S = 600
LOCK_RETRY = 50
LOCK_WAIT_S = 0.1

STATUS_OK = "ok"
STATUS_UNCHECKABLE = "uncheckable"

TYPES = ("header", "event", "intent", "result", "stop", "summary")
STOP_REASONS = (
    "user_stop",
    "deadline",
    "breaker_403_429_timeout",
    "breaker_5xx",
    "breaker_latency",
    "breaker_edge",
    "other_party_data",
    "write_failure",
)
STOP_LABELS = {
    "user_stop": "利用者の停止（STOP）",
    "deadline": "期限",
    "breaker_403_429_timeout": "遮断器（403・429・タイムアウトの連続）",
    "breaker_5xx": "遮断器（5xx）",
    "breaker_latency": "遮断器（応答時間の悪化）",
    "breaker_edge": "遮断器（WAF・CDN の遮断の兆候）",
    "other_party_data": "他者のデータらしき応答",
    "write_failure": "記録の書き込みの失敗",
}
ATTENDED = ("interactive", "non_interactive", "undetermined")
ATTENDED_LABELS = {"interactive": "対話", "non_interactive": "非対話", "undetermined": "判定不能"}
HARNESS_MODES = ("auto", "bypassPermissions")
HARNESS_NOTE = "ハーネスの確認なし。承認は承認画面の記録だけ"
CLIENT_UNKNOWN = "版不明"
ENFORCEMENT = {
    "wrapper": ("bb.sh",),
    "hook": ("enabled", "unconfirmed"),
    "egress": ("declared", "none"),
    "source_restriction": ("declared", "none", "unknown"),
    "proxy": (None, "no_resolved_address_check"),
}
METHODS = ("GET", "HEAD")

# 連鎖の不一致の符号（英小文字）と表示
PROBLEM_LABELS = {
    "unreadable": "読めない",
    "missing_file": "登録簿に末尾があるのにファイルが無い",
    "unregistered": "登録簿に末尾の記録が無い",
    "partial_line": "途中までの行",
    "empty_line": "空の行",
    "not_json": "JSON として読めない行",
    "not_canonical": "正規化 JSON でない行",
    "bad_shape": "形の違う行",
    "first_seq": "先頭の連番が 1 でない",
    "first_prev": "先頭の前行ハッシュが 0 でない",
    "seq_gap": "欠番",
    "seq_order": "連番の重複・逆転",
    "prev_mismatch": "前行ハッシュの不一致",
    "tail_seq": "登録簿の行数と不一致",
    "tail_hash": "登録簿の末尾のハッシュと不一致",
    "run_mismatch": "別の実行の行",
    "header_position": "header の位置の誤り",
}

_EVENT_NAME = r"[a-z][a-z0-9_]{0,47}"
_SHORT_ID = r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}"
_ERROR_KIND = r"[a-z][a-z0-9_]{0,31}"
_URL = re.compile(
    r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]{0,15})://(?P<authority>[^/?#]*)(?P<path>[^?#]*)(?:\?(?P<query>[^#]*))?(?:#.*)?",
    re.S,
)


class ChainBroken(BBError):
    """連鎖が登録簿の末尾と合わない・壊れている（検査不能。終了コード 12。INV-50）"""

    def __init__(self, rel, check, what="記録"):
        BBError.__init__(
            self,
            "%sの連鎖が一致しません（検査不能）: %s" % (what, problem_summary(check)),
            exit_code=12,
            data={"chain": rel, "problems": check["problems"][:MAX_PROBLEMS]},
        )
        self.check = check


# ---- 対象の文脈 ----


class TargetContext(object):
    """対象の文脈。target_dir は登録簿に固定した対象フォルダ（4.2 の 7・4.3）"""

    __slots__ = ("run_id", "target_key", "target_dir", "data_root", "target_realpath", "asset_class", "customer_key", "mode")

    def __init__(self, run_id, target_key, target_dir, data_root, target_realpath, asset_class=None, customer_key=None, mode=None):
        self.run_id = run_id
        self.target_key = target_key
        self.target_dir = target_dir
        self.data_root = data_root
        self.target_realpath = target_realpath
        self.asset_class = asset_class
        self.customer_key = customer_key
        self.mode = mode

    def roots(self, deps):
        return paths.roots(deps, data_root=self.data_root, target_realpath=self.target_realpath)

    def path_of(self, rel):
        return os.path.join(self.target_dir, *rel.split("/"))


def target_context(deps, run_id, state=None):
    """state.json と登録簿から対象の文脈を作る。対象が未定なら終了コード 1、登録簿に無ければ 12"""
    state = window.load_state(deps, run_id) if state is None else state
    key = state.get("target_key")
    if not schema.is_target_key(key):
        raise BBError("対象が決まっていません（args validate と preflight run の後に呼んでください）", exit_code=1)
    entry = registry.load(deps, key)
    if entry is None:
        raise BBError("対象が登録簿にありません（検査不能）", exit_code=12)
    return TargetContext(
        run_id,
        key,
        entry["target_dir"],
        entry["data_root"],
        state.get("target_realpath") or entry["target_realpath"],
        entry.get("asset_class"),
        entry.get("customer_key"),
        state.get("mode"),
    )


# ---- 連鎖の排他 ----


class ChainLock(object):
    """連鎖のファイルの追記の排他（registry/locks/{target_key}.chain-{rel の SHA-256 の先頭 16 桁}.lock）"""

    def __init__(self, deps, target_key, rel):
        self.deps = deps
        name = "%s.chain-%s.lock" % (target_key, jsonio.sha256_hex(rel)[:16])
        self.path = os.path.join(paths.registry_locks_dir(deps), name)
        self.held = False

    def __enter__(self):
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.registry_locks_dir(self.deps), roots)
        body = jsonio.jsonl_line({"at": jsonio.iso_utc(self.deps.now())})
        for _ in range(LOCK_RETRY):
            if safe_io.create_exclusive(self.path, body, roots):
                self.held = True
                return self
            mtime = safe_io.mtime_nofollow(self.path)
            if mtime is not None and mtime + LOCK_STALE_S < self.deps.now_epoch():
                safe_io.remove_file(self.path, roots)
                continue
            self.deps.sleep(LOCK_WAIT_S)
        raise BBError("記録の排他を取れません（記録の書き込み不能）: " + safe_io.to_slash(self.path), exit_code=13)

    def __exit__(self, exc_type, exc, tb):
        if self.held:
            try:
                safe_io.remove_file(self.path, paths.roots(self.deps))
            except BBError:
                pass
        return False


# ---- 連鎖の検証 ----


def line_hash(line):
    """行のバイト列（LF を含む）の SHA-256"""
    return jsonio.sha256_hex(bytes(line))


def split_lines(data):
    """(LF で終わる行のバイト列の並び, 末尾の LF の無い残り〔無ければ None〕)"""
    lines = []
    start = 0
    size = len(data)
    while start < size:
        index = data.find(b"\n", start)
        if index < 0:
            return lines, data[start:]
        lines.append(data[start : index + 1])
        start = index + 1
    return lines, None


def _problem(code, line=None, detail=None):
    item = {"code": code, "line": line}
    if detail is not None:
        item["detail"] = detail
    return item


def _result(problems, rows, count, last_seq, tail):
    return {
        "status": STATUS_UNCHECKABLE if problems else STATUS_OK,
        "problems": problems,
        "rows": rows,
        "count": count,
        "seq": last_seq,
        "tail": tail,
    }


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def verify_bytes(data, recorded, row_check=None):
    """連鎖のファイルの中身を検証する。recorded は登録簿の末尾（{seq, tail_sha256} か None）。
    row_check(row, index) は行の形の誤りの一覧を返す関数（無ければ seq と prev だけを見る）。
    返り値: {status: ok|uncheckable, problems: [{code, line}], rows, count, seq, tail}"""
    problems = []
    rows = []
    lines, rest = split_lines(bytes(data or b""))
    expected = 1
    prev_hash = ZERO
    last_seq = 0
    for index, line in enumerate(lines, 1):
        body = line[:-1]
        current = line_hash(line)
        if not body.strip():
            problems.append(_problem("empty_line", index))
            prev_hash = current
            expected += 1
            continue
        try:
            row = jsonio.loads(body)
        except jsonio.JsonError:
            problems.append(_problem("not_json", index))
            prev_hash = current
            expected += 1
            continue
        if not isinstance(row, dict):
            problems.append(_problem("bad_shape", index))
            prev_hash = current
            expected += 1
            continue
        if jsonio.canonical_bytes(row) != body:
            problems.append(_problem("not_canonical", index))
        seq = row.get("seq")
        if not _is_int(seq) or seq < 1:
            problems.append(_problem("bad_shape", index, "seq"))
            seq = expected
        elif index == 1 and seq != 1:
            problems.append(_problem("first_seq", index))
        elif seq > expected:
            problems.append(_problem("seq_gap", index))
        elif seq < expected:
            problems.append(_problem("seq_order", index))
        prev = row.get("prev")
        if index == 1:
            if prev != ZERO:
                problems.append(_problem("first_prev", index))
        elif prev != prev_hash:
            problems.append(_problem("prev_mismatch", index))
        if row_check is not None:
            for code in row_check(row, index):
                problems.append(_problem(code, index))
        rows.append(row)
        prev_hash = current
        expected = seq + 1
        last_seq = seq
    if rest is not None:
        problems.append(_problem("partial_line", len(lines) + 1))
    count = len(lines)
    tail = line_hash(lines[-1]) if lines else None
    if recorded is None:
        if count or rest is not None:
            problems.append(_problem("unregistered"))
    else:
        if recorded.get("seq") != count:
            problems.append(_problem("tail_seq", None, "%s/%s" % (count, recorded.get("seq"))))
        if count and recorded.get("tail_sha256") != tail:
            problems.append(_problem("tail_hash"))
        elif not count and recorded.get("seq"):
            problems.append(_problem("tail_hash"))
    return _result(problems, rows, count, last_seq, tail)


def read_chain(deps, ctx, rel, row_check=None):
    """対象フォルダの連鎖のファイル（rel は対象フォルダからの相対パス）を読み、登録簿の末尾と照合する"""
    recorded = registry.get_chain(deps, ctx.target_key, rel)
    path = ctx.path_of(rel)
    try:
        data = safe_io.read_bytes(path, base=ctx.target_dir, max_bytes=CHAIN_MAX_BYTES, missing_ok=True)
    except safe_io.SafeIOError as exc:
        return _result([_problem("unreadable", None, exc.kind)], [], 0, 0, None)
    if data is None:
        if recorded is None or not recorded.get("seq"):
            return _result([], [], 0, 0, None)
        return _result([_problem("missing_file")], [], 0, 0, None)
    return verify_bytes(data, recorded, row_check)


def problem_summary(check):
    """不一致の短い表示（符号の種類と件数）"""
    codes = []
    for item in check.get("problems", []):
        label = PROBLEM_LABELS.get(item["code"], item["code"])
        if label not in codes:
            codes.append(label)
    if not codes:
        return "なし"
    return "・".join(codes) + "（%d 件）" % len(check["problems"])


def append_rows(deps, ctx, rel, make_rows, row_check=None, what="記録"):
    """連鎖のファイルに行を足す。make_rows(check) は足す行の body（seq と prev を除く欄）の並びを返す。
    連鎖が壊れていれば ChainBroken（終了コード 12）で、何も書かない。書いた行の並びを返す"""
    roots = ctx.roots(deps)
    with ChainLock(deps, ctx.target_key, rel):
        check = read_chain(deps, ctx, rel, row_check)
        if check["status"] != STATUS_OK:
            raise ChainBroken(rel, check, what)
        bodies = list(make_rows(check))
        if not bodies:
            return []
        seq = check["count"]
        prev = check["tail"] or ZERO
        rows = []
        lines = []
        for body in bodies:
            seq += 1
            row = dict(body)
            row["seq"] = seq
            row["prev"] = prev
            if row_check is not None:
                errors = row_check(row, seq)
                if errors:
                    raise BBError("%sに書く行の形が違います: %s" % (what, errors[0]), exit_code=1)
            line = jsonio.jsonl_line(row)
            if len(line) > ROW_MAX_BYTES:
                raise BBError("%sに書く行が大きすぎます" % what, exit_code=1)
            rows.append(row)
            lines.append(line)
            prev = line_hash(line)
        path = ctx.path_of(rel)
        safe_io.ensure_dir(os.path.dirname(path), roots)
        safe_io.append_bytes(path, b"".join(lines), roots)
        registry.update_chain(deps, ctx.target_key, rel, seq, prev)
        return rows


# ---- URL の記録の形（INV-29）----


def redact_url(url):
    """記録に残す URL: userinfo とフラグメントを除き、クエリは値を残さずキー名まで（a=1&b=2 → a=&b=）"""
    if not isinstance(url, str):
        raise ValueError("URL が文字列でない")
    for ch in url:
        if ord(ch) < 0x21 or ord(ch) == 0x7F:
            raise ValueError("URL に空白か制御文字がある")
    match = _URL.fullmatch(url)
    if match is None:
        raise ValueError("URL の形が違う")
    host = match.group("authority").rsplit("@", 1)[-1]
    text = "%s://%s%s" % (match.group("scheme").lower(), host, match.group("path"))
    query = match.group("query")
    if query is not None:
        keys = [part.split("=", 1)[0] + "=" for part in query.split("&") if part != ""]
        text += "?" + "&".join(keys)
    return text


def is_redacted(url):
    try:
        return redact_url(url) == url
    except ValueError:
        return False


# ---- 行の形（5.7）----

_PERMISSION = schema.Nullable(schema.Str(pattern=schema.PERMISSION_MODE))
HEADER = schema.Obj(
    required={
        "plugin_version": schema.Str(min_len=1, max_len=64),
        "client_version": schema.Str(min_len=1, max_len=64),
        "attended": schema.Str(enum=ATTENDED),
        "permission_mode": schema.Obj(required={"canary": _PERMISSION, "witness": _PERMISSION}),
        "harness_note": schema.Nullable(schema.Str(min_len=1, max_len=200)),
        "asset_class": schema.Nullable(schema.Str(enum=("self", "company", "customer"))),
        "enforcement": schema.Obj(
            required={
                "wrapper": schema.Str(enum=ENFORCEMENT["wrapper"]),
                "hook": schema.Str(enum=ENFORCEMENT["hook"]),
                "egress": schema.Str(enum=ENFORCEMENT["egress"]),
                "source_restriction": schema.Str(enum=ENFORCEMENT["source_restriction"]),
                "proxy": schema.Nullable(schema.Str(enum=ENFORCEMENT["proxy"][1:])),
            }
        ),
        "data_root_kind": schema.Nullable(schema.Str(enum=("repo", "home"))),
    }
)
EVENT = schema.Obj(required={"name": schema.Str(pattern=_EVENT_NAME)}, extra=True)
INTENT = schema.Obj(
    required={
        "plan_item_id": schema.Str(pattern=_SHORT_ID),
        "request_id": schema.Str(pattern=_SHORT_ID),
        "method": schema.Str(enum=METHODS),
        "url_redacted": schema.Str(min_len=1, max_len=2048),
        "dest_ip": schema.Nullable(schema.Str(min_len=1, max_len=64)),
    }
)
RESULT = schema.Obj(
    required={
        "request_id": schema.Str(pattern=_SHORT_ID),
        "status": schema.Nullable(schema.Int(minimum=100, maximum=599)),
        "elapsed_ms": schema.Int(minimum=0),
        "derived": schema.Nullable(schema.Obj(extra=True)),
        "error": schema.Nullable(schema.Str(pattern=_ERROR_KIND)),
    }
)
STOP = schema.Obj(required={"reason": schema.Str(enum=STOP_REASONS), "at": schema.Time()})
SUMMARY = schema.Obj(extra=True)
DATA_SPECS = {"header": HEADER, "event": EVENT, "intent": INTENT, "result": RESULT, "stop": STOP, "summary": SUMMARY}
ROW = schema.Obj(
    required={
        "seq": schema.Int(minimum=1),
        "prev": schema.Str(pattern=schema.SHA256),
        "ts": schema.Time(),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "type": schema.Str(enum=TYPES),
        "data": schema.Obj(extra=True),
    }
)


def data_errors(type_, data):
    """type ごとの data の形の誤り（空なら合格）"""
    spec = DATA_SPECS.get(type_)
    if spec is None:
        return ["$.type: 未知の行の種類"]
    errors = schema.validate(data, spec, "$.data")
    if type_ == "intent" and not errors and not is_redacted(data["url_redacted"]):
        errors.append("$.data.url_redacted: クエリの値か userinfo が残っている")
    return errors


def row_checker(run_id):
    """実行記録の行の検査（verify_bytes と append_rows の row_check）"""

    def check(row, index):
        codes = []
        if schema.validate(row, ROW) or data_errors(row.get("type"), row.get("data")):
            codes.append("bad_shape")
        if row.get("run_id") != run_id:
            codes.append("run_mismatch")
        if (index == 1) != (row.get("type") == "header"):
            codes.append("header_position")
        return codes

    return check


def rel_path(run_id):
    if not schema.is_run_id(run_id):
        raise ValueError("run_id の形が違う")
    return "runs/%s/%s" % (run_id, RUNLOG_NAME)


# ---- header ----


def build_header(
    plugin_version=None,
    client_version=None,
    attended=None,
    permission_canary=None,
    permission_witness=None,
    asset_class=None,
    hook_confirmed=False,
    data_root_kind=None,
    egress="declared",
    source_restriction="unknown",
    proxy=False,
):
    """header の data（5.7）。どちらかの権限モードが auto・bypassPermissions なら harness_note を付ける〔SC-7 の R-1・INV-19〕"""
    note = HARNESS_NOTE if (permission_canary in HARNESS_MODES or permission_witness in HARNESS_MODES) else None
    return {
        "plugin_version": plugin_version or paths.plugin_version(),
        "client_version": client_version or CLIENT_UNKNOWN,
        "attended": attended if attended in ATTENDED else "undetermined",
        "permission_mode": {"canary": permission_canary, "witness": permission_witness},
        "harness_note": note,
        "asset_class": asset_class,
        "enforcement": {
            "wrapper": "bb.sh",
            "hook": "enabled" if hook_confirmed else "unconfirmed",
            "egress": egress,
            "source_restriction": source_restriction,
            "proxy": "no_resolved_address_check" if proxy else None,
        },
        "data_root_kind": data_root_kind,
    }


def default_header(deps, ctx):
    """state.json と窓の印から作る header（probe は build_header で witness の値と強制の強さを渡す）"""
    state = window.load_state(deps, ctx.run_id)
    attended = None
    if isinstance(state.get("attended"), dict):
        attended = state["attended"].get("value")
    hook = state.get("hook") or {}
    permission = None
    sid, win, _status = window.find_window_by_run(deps, ctx.run_id)
    if isinstance(win, dict) and isinstance(win.get("capability"), dict):
        permission = win["capability"].get("permission_mode")
    client = None
    if isinstance(state.get("attended"), dict) and isinstance(state["attended"].get("client_version"), str):
        client = state["attended"]["client_version"][:64] or None
    return build_header(
        client_version=client,
        attended=attended,
        permission_canary=permission if schema.matches(schema.PERMISSION_MODE, permission) else None,
        asset_class=ctx.asset_class,
        hook_confirmed=hook.get("status") == "confirmed",
        data_root_kind=state.get("data_root_kind"),
    )


# ---- 追記 ----


def _body(deps, ctx, type_, data):
    return {"ts": jsonio.iso_utc(deps.now()), "run_id": ctx.run_id, "type": type_, "data": data}


def append(deps, ctx, type_, data, header=None):
    """実行記録に 1 行足す。まだ行が無ければ先に header を書く（header を渡さなければ default_header）。
    書けなければ例外（呼び手は送信しない。INV-06）。書いた行を返す"""
    if type_ not in TYPES:
        raise ValueError("行の種類が違う: " + str(type_))
    errors = data_errors(type_, data)
    if errors:
        raise BBError("実行記録に書く値の形が違います: " + errors[0], exit_code=1)
    if header is not None and data_errors("header", header):
        raise BBError("実行記録の header の形が違います", exit_code=1)
    rel = rel_path(ctx.run_id)

    def make_rows(check):
        if type_ == "header":
            if check["count"]:
                raise BBError("実行記録の header は先頭に 1 回だけ書きます", exit_code=1)
            return [_body(deps, ctx, "header", data)]
        bodies = []
        if not check["count"]:
            bodies.append(_body(deps, ctx, "header", header if header is not None else default_header(deps, ctx)))
        bodies.append(_body(deps, ctx, type_, data))
        return bodies

    rows = append_rows(deps, ctx, rel, make_rows, row_checker(ctx.run_id), what="実行記録")
    return rows[-1]


def append_event(deps, ctx, name, fields=None):
    data = dict(fields or {})
    data["name"] = name
    return append(deps, ctx, "event", data)


def append_intent(deps, ctx, plan_item_id, request_id, method, url, dest_ip=None):
    """送る前の intent（fsync まで。書けなければ送らない〔INV-06〕）。URL はクエリの値を残さない〔INV-29〕"""
    data = {
        "plan_item_id": plan_item_id,
        "request_id": request_id,
        "method": method,
        "url_redacted": redact_url(url),
        "dest_ip": dest_ip,
    }
    return append(deps, ctx, "intent", data)


def append_result(deps, ctx, request_id, status, elapsed_ms, derived=None, error=None):
    """応答の導出値だけを残す（本文を含めない〔INV-26〕。error は種別の符号だけ）"""
    data = {"request_id": request_id, "status": status, "elapsed_ms": elapsed_ms, "derived": derived, "error": error}
    return append(deps, ctx, "result", data)


def append_stop(deps, ctx, reason):
    return append(deps, ctx, "stop", {"reason": reason, "at": jsonio.iso_utc(deps.now())})


def append_capability(deps, ctx, permission_witness=None, egress="declared", source_restriction="unknown", proxy=False, hook_confirmed=None):
    """probe の起動のときの強制の強さと witness の権限モード（header は先頭の 1 行で書き直せないので event で足す）。
    harness_note は header の canary の値と witness の値のどちらかが auto・bypassPermissions なら付ける"""
    check = read_chain(deps, ctx, rel_path(ctx.run_id), row_checker(ctx.run_id))
    if check["status"] != STATUS_OK:
        raise ChainBroken(rel_path(ctx.run_id), check, "実行記録")
    header = check["rows"][0]["data"] if check["rows"] else default_header(deps, ctx)
    canary = header["permission_mode"]["canary"]
    hook = header["enforcement"]["hook"] == "enabled" if hook_confirmed is None else hook_confirmed
    built = build_header(
        plugin_version=header["plugin_version"],
        client_version=header["client_version"],
        attended=header["attended"],
        permission_canary=canary,
        permission_witness=permission_witness if schema.matches(schema.PERMISSION_MODE, permission_witness) else None,
        asset_class=header["asset_class"],
        hook_confirmed=hook,
        data_root_kind=header["data_root_kind"],
        egress=egress,
        source_restriction=source_restriction,
        proxy=proxy,
    )
    fields = {"permission_mode": built["permission_mode"], "harness_note": built["harness_note"], "enforcement": built["enforcement"]}
    return append_event(deps, ctx, "probe_capability", fields)


def capability_of(loaded):
    """報告書の実施概要に出す強制の強さと権限モード（header に、最後の probe_capability の値を重ねる）"""
    header = loaded.get("header")
    if header is None:
        return None
    view = {"permission_mode": dict(header["permission_mode"]), "harness_note": header["harness_note"], "enforcement": dict(header["enforcement"])}
    for event in loaded.get("events") or []:
        if event.get("name") == "probe_capability":
            view = {"permission_mode": dict(event["permission_mode"]), "harness_note": event["harness_note"], "enforcement": dict(event["enforcement"])}
    return view


def append_summary(deps, ctx, planned_ids=None):
    """照合の集計の行を書く（ここまでの行から集計する）"""
    check = read_chain(deps, ctx, rel_path(ctx.run_id), row_checker(ctx.run_id))
    if check["status"] != STATUS_OK:
        raise ChainBroken(rel_path(ctx.run_id), check, "実行記録")
    summary = collate(check["rows"], planned_ids)
    return append(deps, ctx, "summary", summary)


# ---- 読み取りと照合 ----


def load(deps, ctx, run_id=None, planned_ids=None):
    """実行記録を読む。{status, problems, rows, header, events, collation}。
    status が uncheckable のときは、その記録に頼る表示を「検査不能」にする（件数 = 検出件数。INV-50）"""
    run_id = run_id or ctx.run_id
    check = read_chain(deps, ctx, rel_path(run_id), row_checker(run_id))
    rows = check["rows"]
    header = rows[0]["data"] if rows and rows[0].get("type") == "header" else None
    events = [row["data"] for row in rows if row.get("type") == "event"]
    return {
        "status": check["status"],
        "problems": check["problems"],
        "rows": rows,
        "header": header,
        "events": events,
        "collation": collate(rows, planned_ids) if check["status"] == STATUS_OK else None,
    }


def collate(rows, planned_ids=None):
    """照合の集計（5.7）: 計画・送信・応答・タイムアウト・誤り・結果不明・計画外・停止理由。
    intent だけで result の無い送信は unknown（結果不明）に数え、完了と数えない〔AC-07・INV-22〕"""
    planned = None if planned_ids is None else set(planned_ids)
    intents = {}
    results = {}
    duplicates = 0
    orphans = 0
    unplanned = 0
    responses = 0
    timeouts = 0
    errors = 0
    stops = []
    for row in rows:
        kind = row.get("type")
        data = row.get("data") if isinstance(row.get("data"), dict) else {}
        if kind == "intent":
            request_id = data.get("request_id")
            if request_id in intents:
                duplicates += 1
                continue
            intents[request_id] = data
            if planned is not None and data.get("plan_item_id") not in planned:
                unplanned += 1
        elif kind == "result":
            request_id = data.get("request_id")
            if request_id not in intents:
                orphans += 1
                continue
            if request_id in results:
                duplicates += 1
                continue
            results[request_id] = data
            if data.get("error") == "timeout":
                timeouts += 1
            elif data.get("error"):
                errors += 1
            else:
                responses += 1
        elif kind == "stop":
            stops.append(data.get("reason"))
    unknown = sum(1 for request_id in intents if request_id not in results)
    return {
        "planned": None if planned is None else len(planned),
        "sent": len(intents),
        "completed": len(results),
        "responses": responses,
        "timeouts": timeouts,
        "errors": errors,
        "unknown": unknown,
        "unplanned": unplanned,
        "orphan_results": orphans,
        "duplicates": duplicates,
        "stops": stops,
        "consistent": unknown == 0 and orphans == 0 and duplicates == 0 and unplanned == 0,
    }


def collation_lines(collation):
    """照合の表示の行（件数は集計と一致させる）"""
    planned = "—" if collation["planned"] is None else "%d" % collation["planned"]
    lines = [
        "送信の照合: 計画 %s 件・送信 %d 件・応答 %d 件・タイムアウト %d 件・誤り %d 件・結果不明 %d 件・計画外 %d 件"
        % (planned, collation["sent"], collation["responses"], collation["timeouts"], collation["errors"], collation["unknown"], collation["unplanned"])
    ]
    if collation["unknown"]:
        lines.append("結果不明の %d 件は、送ったかどうかと応答を確かめられず、完了とは数えていません" % collation["unknown"])
    if collation["stops"]:
        lines.append("停止理由: " + "・".join(STOP_LABELS.get(reason, str(reason)) for reason in collation["stops"]))
    if collation["orphan_results"] or collation["duplicates"]:
        lines.append("記録の不整合: 対応する intent の無い result %d 件・重複 %d 件" % (collation["orphan_results"], collation["duplicates"]))
    return lines
