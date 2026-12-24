# 範囲と承諾（B04・B07〜B12・B14）の共通の部品
# - 引数の形の照合（dispatch が形を確かめた後でも、直接の呼び出しで同じ形だけを受ける）
# - 実行の状態（state.json）・この実行だけの作業の記録（作業フォルダの tmp/scope-run.json。スクリプト専用）
# - 対象フォルダの場所（登録簿の target_dir。顧客と分かったときに、まだ何も登録していなければ customers/ の下へ移す）
# - 判定に効くファイルの読み書き（登録簿のハッシュとの照合）・3 要素の封筒・実行記録への出来事の追記
# - 成果物の置き場所（報告書と承諾。core/outputs.py。対象フォルダ〔内部の記録〕とは別の場所）のファイルの読み書き
# scope・承諾・計画・承認の記録に書くのは scope の各モジュールだけ。書き込みはすべて core/safe_io を通す
#
# ほかのモジュールとの受け渡し（作業フォルダの tmp/ のファイルは無ければ「未取得」として扱う）
# - 読む: state.json の attended.value（B05。無ければ判定不能 = MODE_UNDETERMINED）・hook（B03）・data_root と data_root_kind（B05）
#         tmp/preflight.json（B05）: launch_line・baseline_status（unrecorded・match・changed）・cwd_in_target・
#           baseline {sha256, paths, computed_at}・client_version（無ければ state.attended.client_version）
#         tmp/inventory.json（B15）の languages・tmp/intel-deps.json（B18）
#         tmp/acceptance-check.json（B21）: {run_id, candidates: [{key, label, description}]}（High 以上と未分類・未評価の新規。3 件まで聞く）
#         tmp/dynamic-requests.json（retest の選択）: {schema "bb.dynamic-requests/1", run_id, env_id,
#           requests: [{finding_id, method, url, check_class, derive}], variants: [{label, finding_ids}]}（変種は 2 つまで）
# - 書く: tmp/acceptance-answer.json {run_id, question_hash, confirmed, lower_all_keys, unconfirmed, at}（B12 asset。B21 の続きが読む。
#         lower_all_keys は一括の採用で採った質問の時の Medium と Low の key）
#         tmp/scope-run.json（この実行だけの資産区分・承諾の入力・動的環境の登録の途中）・tmp/ask-{step}.json（発行の記録）
# - 渡す関数: scope_guard.load_scope・check_destination・consume_approval・check_approval・verify_token_response・
#   dynamic_codes（probe・preflight）/ consent.load_consent・gate_codes・contract_warnings（preflight・report）/
#   plan.load_plan・b2_line・harness_note（probe・report・runlog）
# - 対話の判定の見方:
#   - attended_value は記録の値のまま（確認中は undetermined。新しい呼び手は既定で非対話の側に倒れる）
#   - 確認中の段（provisional_stage）: fresh（最初の質問の前）・issued（最初の質問を出した後、結び付く前）・failed（結び付いた
#     対話が照らし直しに落ちて戻った）。質問を出せるのは対話か fresh だけ（may_ask・flow_attended）。承認・承諾・基準・環境の
#     登録・受容の記録は、B12 が回答をフックの記録に結び付けた後だけ書く
#   - load_state は attended_bound の根拠を毎回照らし（checked_attended）、外れたら確認中に戻して state と診断区間の印に書く
#   - 確認中の audit は、登録した範囲があっても最初の質問を ① にする（rebind_required。① の呼び出しに前回からの差分の問を入れる）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os

from core import BBError, askbind, jsonio, netpolicy, output, outputs, paths, reasons, registry, safe_io, schema, window

RUN_FILE = "scope-run.json"
RUN_SCHEMA = "bb.scope-run/1"
INBOX_MAX_BYTES = 64 * 1024
RUN_FILE_MAX_BYTES = 4 * 1024 * 1024

RUN_DOC = schema.Obj(
    required={
        "schema": schema.Const(RUN_SCHEMA),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "asset": schema.Nullable(schema.Obj(extra=True)),
        "consent_input": schema.Nullable(schema.Obj(extra=True)),
        "env_draft": schema.Nullable(schema.Obj(extra=True)),
        "notes": schema.Obj(extra=True),
    }
)


class UsageError(BBError):
    """bb.sh の使い方の誤り（終了コード 2。スキルの誤り）"""

    def __init__(self, message):
        BBError.__init__(self, "bb.sh の使い方の誤りです（%s）" % message, exit_code=2)


# ---- 引数 ----


def parse_argv(argv, verbs, options=()):
    """argv が verbs（固定の語）と options（(フラグ, 値の形の名前〔schema.matches が読む〕) の並び）に全体一致すれば {フラグ: 値} を返す"""
    argv = list(argv)
    verbs = list(verbs)
    if len(argv) != len(verbs) + 2 * len(options) or argv[: len(verbs)] != verbs:
        raise UsageError(" ".join(verbs) + " の形")
    values = {}
    rest = argv[len(verbs) :]
    for index, (flag, pattern) in enumerate(options):
        name, value = rest[2 * index], rest[2 * index + 1]
        if name != flag or not schema.matches(pattern, value):
            raise UsageError(" ".join(verbs) + " の " + flag)
        values[flag] = value
    return values


# ---- 実行の状態 ----


def load_state(deps, run_id):
    """state.json（無ければ 13、壊れていれば 12）。作業フォルダが無ければ 13。attended_bound の根拠を照らし直した値を返す
    （checked_attended）"""
    if not safe_io.is_dir_nofollow(paths.work_dir(deps, run_id)):
        raise BBError("作業フォルダが見つかりません: " + safe_io.to_slash(paths.work_dir(deps, run_id)), exit_code=13)
    return checked_attended(deps, window.load_state(deps, run_id))


def save_state(deps, run_id, state):
    return window.save_state(deps, run_id, state)


def attended_record(state):
    """state.json の attended（無い・形の外は空の辞書）"""
    return state.get("attended") if isinstance(state.get("attended"), dict) else {}


def attended_value(state):
    """対話・非対話の判定（B05 が state.json に書いた値）。--non-interactive の引数があれば非対話。無ければ判定不能。
    確認中は記録の値（undetermined）のまま。attended_bound を名乗る値は形が合うときだけ対話（根拠の照らし直しは load_state）"""
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    attended = attended_record(state)
    value = attended.get("value")
    if value not in ("interactive", "non_interactive", "undetermined"):
        value = "undetermined"
    if value == "interactive" and askbind.claims_bound(attended) and not askbind.is_bound(attended):
        value = "undetermined"
    if value == "interactive" and args.get("non_interactive") is True:
        value = "non_interactive"
    return value


def non_interactive_code(value):
    """非対話の理由コード（判定不能は MODE_UNDETERMINED）"""
    return "MODE_UNDETERMINED" if value == "undetermined" else "NON_INTERACTIVE"


# ---- 確認中と対話の昇格 ----

PROVISIONAL_FRESH = "fresh"
PROVISIONAL_ISSUED = "issued"
PROVISIONAL_FAILED = "failed"


def provisional_stage(state):
    """確認中の段（確認中でなければ None。--non-interactive の引数があれば None）: fresh（最初の質問の前）・issued（最初の
    質問を出した後。state の provisional_issued がある）・failed（照らし直しに落ちて戻った。attended の rebind_failed）"""
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    attended = attended_record(state)
    if args.get("non_interactive") is True or not askbind.is_provisional(attended):
        return None
    if attended.get("rebind_failed"):
        return PROVISIONAL_FAILED
    if state.get("provisional_issued") is not None:
        return PROVISIONAL_ISSUED
    return PROVISIONAL_FRESH


def may_ask(state):
    """質問（AskUserQuestion）を出してよいか: 対話か、確認中で最初の質問の前"""
    return attended_value(state) == "interactive" or provisional_stage(state) == PROVISIONAL_FRESH


def flow_attended(state):
    """利用者の手順（skill）に封筒の data.attended で返す値・計画を作る形: 質問を出せる確認中は interactive（範囲の確定へ
    段の順を進める。承認・承諾・基準・登録の記録は B12 の結び付けを経るので、結び付く前には書かれない）。ほかは attended_value"""
    return "interactive" if may_ask(state) else attended_value(state)


def rebind_required(state):
    """その実行で ①（資産区分）を最初に求めるか: 確認中の audit（scope-only を含む。report-only を除く）で、最初の質問の前
    （最初の質問は ①。登録した範囲があっても先に求める）。retest は求めない（確認中の Code の面の retest の
    最初の質問は計画の承認）"""
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    if args.get("report_only"):
        return False
    return state.get("mode") == "audit" and provisional_stage(state) == PROVISIONAL_FRESH


def window_open(deps, state):
    """その実行が診断区間の中にあるか（state.hook が confirmed で、state の session_id の診断区間の印が有効で同じ run_id）"""
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    sid = state.get("session_id")
    if hook.get("status") != "confirmed" or not schema.is_session_id(sid):
        return False
    try:
        win, status = window.read_window(deps, sid)
    except BBError:
        return False
    return status == window.STATUS_OK and isinstance(win, dict) and win.get("run_id") == state.get("run_id")


def bound_problem(deps, state):
    """attended_bound の根拠の照らし直し。None（根拠がある）か理由（askbind.REBIND_PROBLEMS）"""
    if not window_open(deps, state):
        return "window_closed"
    hook = state["hook"]
    return askbind.basis_problem(deps, state["session_id"], attended_record(state), hook.get("at"), state.get("run_id"))


def _window_attended(attended):
    """診断区間の印に書く attended（value と reason だけ。preflight/mode.window_view と同じ形）"""
    reason = attended.get("reason")
    return {"value": attended.get("value"), "reason": reason if isinstance(reason, str) and len(reason) <= 256 else None}


def checked_attended(deps, state):
    """attended_bound を名乗る値の根拠を照らし、外れたら確認中に戻した state を返す（戻した値を state.json と診断区間の印に書く。
    書けなくても、この呼び出しでは確認中として扱う）。ほかの値はそのまま"""
    attended = attended_record(state)
    if not askbind.claims_bound(attended):
        return state
    problem = bound_problem(deps, state) if askbind.is_bound(attended) else "bound_invalid"
    if problem is None:
        return state
    state["attended"] = askbind.provisional_again(attended, problem)
    try:
        window.save_state(deps, state["run_id"], state)
        window.update_window(deps, state["run_id"], attended=_window_attended(state["attended"]))
    except (BBError, safe_io.SafeIOError, ValueError):
        pass
    return state


def promote(deps, run_id, state, tool_use_id, question_sha256, step):
    """確認中の最初の回答が結び付いたら、回答を記録する前に対話（attended_bound）に上げ、state.json と診断区間の印に書く。
    上げた state か None（診断区間の外にある・形が作れない。上げない）"""
    if not window_open(deps, state):
        return None
    try:
        attended = askbind.bound_attended(attended_record(state), tool_use_id, question_sha256, step, now_iso(deps))
    except ValueError:
        return None
    attended["at"] = attended["bound"]["bound_at"]
    attended["by"] = "ask record"
    state["attended"] = attended
    window.save_state(deps, run_id, state)
    window.update_window(deps, run_id, attended=_window_attended(attended))
    return state


def today(deps):
    """利用者の地域の日付（承諾の期間とトークンの比較に使う）"""
    return deps.now().astimezone(deps.local_tz).date()


def now_iso(deps):
    return jsonio.iso_utc(deps.now())


def entry_spelling(deps, run_id):
    """ENTRY（next の命令に使う bb.sh の綴り）。有効な診断区間があれば B01 の綴り、無ければこの木の実体パス（診断区間が無いときはフックが照合しない）"""
    try:
        _sid, win, _status = window.find_window_by_run(deps, run_id)
    except BBError:
        win = None
    if win is not None and isinstance(win.get("entry"), str):
        return win["entry"]
    return safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))


def permission_mode(deps, run_id):
    """canary の記録から得た権限モード（診断区間の印の capability）。診断区間が無ければ None（表示と記録だけ。拒否に使わない）"""
    try:
        _sid, win, _status = window.find_window_by_run(deps, run_id)
    except BBError:
        return None
    if win is None:
        return None
    return (win.get("capability") or {}).get("permission_mode")


# ---- この実行だけの作業の記録（tmp/scope-run.json）----


def run_file_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), RUN_FILE)


def new_run_doc(run_id):
    return {"schema": RUN_SCHEMA, "run_id": run_id, "asset": None, "consent_input": None, "env_draft": None, "notes": {}}


def load_run_doc(deps, run_id):
    path = run_file_path(deps, run_id)
    try:
        doc = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=RUN_FILE_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("実行の作業の記録（scope-run.json）が読めません", exit_code=12)
    if doc is None:
        return new_run_doc(run_id)
    if schema.validate(doc, RUN_DOC) or doc.get("run_id") != run_id:
        raise BBError("実行の作業の記録（scope-run.json）の形が違います", exit_code=12)
    return doc


def save_run_doc(deps, run_id, doc):
    errors = schema.validate(doc, RUN_DOC)
    if errors:
        raise BBError("実行の作業の記録に書く値の形が違います: " + errors[0], exit_code=1)
    roots = paths.roots(deps)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    safe_io.write_json(run_file_path(deps, run_id), doc, roots)
    return doc


def read_tmp_json(deps, run_id, name, max_bytes=64 * 1024 * 1024):
    """作業フォルダの tmp/ のほかのサブコマンドの出力（無ければ None。読めなければ None と理由）"""
    path = os.path.join(paths.tmp_dir(deps, run_id), name)
    try:
        data = safe_io.read_bytes(path, base=paths.home_base(deps), max_bytes=max_bytes, missing_ok=True)
    except safe_io.SafeIOError:
        return None, None, "unreadable"
    if data is None:
        return None, None, "missing"
    try:
        return jsonio.loads(data), jsonio.sha256_hex(data), None
    except jsonio.JsonError:
        return None, None, "invalid"


# ---- inbox ----


def inbox_path(deps, run_id, name):
    if not schema.matches(schema.INBOX_NAME, name):
        raise UsageError("inbox の名前の形")
    return os.path.join(paths.inbox_dir(deps, run_id), name)


def read_inbox_bytes(deps, run_id, name, max_bytes=INBOX_MAX_BYTES):
    """inbox のファイルをリンクを追わずに読む（直下だけ）。無い・リンク・大きすぎるときは使い方の誤り"""
    path = inbox_path(deps, run_id, name)
    try:
        data = safe_io.read_bytes(path, base=paths.inbox_dir(deps, run_id), max_bytes=max_bytes, missing_ok=True)
    except safe_io.SafeIOError as exc:
        raise BBError("inbox のファイルを読めません（%s）: %s" % (exc.kind, name), exit_code=2)
    if data is None:
        raise BBError("inbox のファイルがありません（先に Write で書いてください）: " + name, exit_code=2)
    return data


def decode_text(data):
    """UTF-8（BOM なし）として読む。読めなければ None"""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


# ---- 対象フォルダ ----


class Location(object):
    """登録簿の対象の登録（entry）から求めた対象フォルダの場所"""

    def __init__(self, entry):
        self.entry = entry
        self.target_key = entry["target_key"]
        self.target_dir = entry["target_dir"]
        self.data_root = entry["data_root"]
        self.target_realpath = entry["target_realpath"]
        self.asset_class = entry["asset_class"]
        self.customer_key = entry["customer_key"]

    def roots(self, deps):
        return paths.roots(deps, data_root=self.data_root, target_realpath=self.target_realpath)

    def path(self, rel):
        return os.path.join(self.target_dir, *rel.split("/"))


def require_target(state):
    """B04 が決めた対象（無ければ内部エラー。呼び出しの順の誤り）"""
    target = state.get("target_realpath")
    key = state.get("target_key")
    if not target or not schema.is_target_key(key):
        raise BBError("対象が決まっていません（args validate の後に呼んでください）", exit_code=1)
    return target, key


RELOCATE_MAX_FILE = 256 * 1024 * 1024
RELOCATE_MAX_FILES = 100000


def _walk_files(root):
    """root の配下の通常のファイルの相対パス（/ 区切り）と、リンク・junction の相対パス（辿らない）"""
    files = []
    links = []
    stack = [""]
    while stack:
        rel = stack.pop()
        folder = os.path.join(root, *rel.split("/")) if rel else root
        for name in safe_io.listdir(folder):
            child_rel = name if not rel else rel + "/" + name
            child = os.path.join(folder, name)
            if safe_io.is_link_like(child):
                links.append(child_rel)
            elif safe_io.is_dir_nofollow(child):
                stack.append(child_rel)
            elif safe_io.is_file_nofollow(child):
                files.append(child_rel)
            else:
                links.append(child_rel)
    return sorted(files), sorted(links)


def relocate(deps, entry, desired, fields):
    """対象フォルダを desired に移す（顧客と分かったときの customers/{顧客名}/targets/{対象名}/ への移動）。
    登録簿の files・chains は対象フォルダからの相対パスなので、中身を変えずに写せば照合はそのまま通る。
    リンクがある・移し先に既にファイルがあるときは移さず、登録の欄だけを直す。写し終えて登録を直してから元を消す"""
    old = entry["target_dir"]
    roots = paths.roots(deps, data_root=entry["data_root"], target_realpath=entry["target_realpath"])
    files, links = _walk_files(old) if safe_io.is_dir_nofollow(old) else ([], [])
    occupied = safe_io.is_dir_nofollow(desired) and bool(_walk_files(desired)[0])
    if links or occupied or len(files) > RELOCATE_MAX_FILES:
        return registry.set_fields(deps, entry["target_key"], **fields), False
    for rel in files:
        data = safe_io.read_bytes(os.path.join(old, *rel.split("/")), base=old, max_bytes=RELOCATE_MAX_FILE)
        destination = os.path.join(desired, *rel.split("/"))
        safe_io.ensure_dir(os.path.dirname(destination), roots)
        safe_io.write_bytes(destination, data, roots)
    safe_io.ensure_dir(desired, roots)
    moved = dict(fields)
    moved["target_dir"] = desired
    entry = registry.set_fields(deps, entry["target_key"], **moved)
    for rel in files:
        safe_io.remove_file(os.path.join(old, *rel.split("/")), roots)
    folders = sorted(set(os.path.dirname(rel) for rel in files if "/" in rel), key=lambda item: -item.count("/"))
    for folder in folders:
        parts = folder.split("/")
        while parts:
            path = os.path.join(old, *parts)
            if safe_io.is_dir_nofollow(path):
                safe_io.remove_empty_dir(path, roots)
            parts = parts[:-1]
    if safe_io.is_dir_nofollow(old):
        safe_io.remove_empty_dir(old, roots)
    return entry, True


def location(deps, state, asset_class=None, customer_name=None, create=False):
    """対象フォルダの場所（Location か None）。
    - 登録が無いとき: create なら、B05 が決めた保存先（state.data_root）に登録を作る
    - asset_class を渡したとき: 登録の資産区分と顧客を合わせ、対象フォルダが区分に合う場所（自身・自社は targets/、
      顧客は customers/{顧客名}/targets/）でなければ中身ごと移す"""
    target, key = require_target(state)
    # 登録の実体パスの綴りが今の対象と違えば、前の登録の範囲と承諾を使わずに止める（registry.check_target。同じ鍵の別の対象）
    entry = registry.check_target(registry.load(deps, key), target)
    customer_key = paths.customer_key(customer_name) if asset_class == "customer" and customer_name else None
    if entry is not None and state.get("data_root") and not safe_io.same_path(state["data_root"], entry["data_root"]):
        # B05 が決めた保存先と登録簿の固定した保存先が違う（固定し直しの前）: 古い場所に書かない
        raise BBError("保存先が登録簿と食い違います（preflight run で保存先を決め直してください）: " + safe_io.to_slash(entry["data_root"]), exit_code=12)
    if entry is None:
        if not create:
            return None
        data_root = state.get("data_root")
        kind = state.get("data_root_kind")
        if not data_root or kind not in ("repo", "home"):
            raise BBError("保存先が決まっていません（preflight run の後に呼んでください）", exit_code=1)
        desired = paths.target_dir(data_root, target, key, customer_name if customer_key else None)
        entry = registry.ensure_target(deps, key, target, asset_class, customer_key, data_root, kind, desired)
        return Location(entry)
    if asset_class is not None and (entry["asset_class"] != asset_class or entry["customer_key"] != customer_key):
        fields = {"asset_class": asset_class, "customer_key": customer_key}
        if asset_class == "customer" and customer_key is None:
            # 顧客の名前がまだ分からない（① の直後）: 場所は変えない。承諾の記録の入力の後に移す
            return Location(entry)
        desired = paths.target_dir(entry["data_root"], target, key, customer_name if customer_key else None)
        if safe_io.same_path(desired, entry["target_dir"]):
            entry = registry.set_fields(deps, key, **fields)
        else:
            entry, _moved = relocate(deps, entry, desired, fields)
    return Location(entry)


def read_registered(deps, loc, rel):
    """判定に効くファイルを登録簿と照合して読む。(obj か None, 状態)。状態が ok のときだけ使ってよい"""
    if loc is None:
        return None, registry.FILE_MISSING
    obj, status = registry.read_registered(deps, loc.target_key, loc.target_dir, rel)
    if status == registry.FILE_OK and not isinstance(obj, dict):
        return None, registry.FILE_MISMATCH
    return obj, status


def write_registered(deps, loc, rel, kind, obj, run_id):
    """判定に効くファイルを書き、直後にハッシュを登録する"""
    return registry.write_registered(
        deps, loc.target_key, loc.target_dir, rel, kind, obj, run_id, data_root=loc.data_root, target_realpath=loc.target_realpath
    )


def output_of(deps, loc, create=False):
    """この対象の成果物の置き場所（outputs.Output）。create なら、フォルダを作って場所を記録する（書く前に呼ぶ）"""
    call = outputs.prepare if create else outputs.resolve
    return call(deps, loc.target_key, loc.target_realpath)


def read_output_registered(deps, loc, rel):
    """成果物の置き場所の、判定に効くファイル（承諾の記録）を登録簿と照合して読む。(obj か None, 状態)"""
    if loc is None:
        return None, registry.FILE_MISSING
    place = output_of(deps, loc)
    obj, status = registry.read_registered(deps, loc.target_key, place.dir, rel, base=place.anchor)
    if status == registry.FILE_OK and not isinstance(obj, dict):
        return None, registry.FILE_MISMATCH
    return obj, status


def write_output_registered(deps, loc, place, rel, kind, obj, run_id):
    """成果物の置き場所（output_of の create で用意したもの）に判定に効くファイルを書き、直後にハッシュを登録する"""
    return registry.write_registered(deps, loc.target_key, place.dir, rel, kind, obj, run_id, roots=place.roots())


def write_record(deps, loc, rel, obj):
    """判定に効かない記録（発行した質問の写しなど）を対象フォルダに書く"""
    roots = loc.roots(deps)
    path = loc.path(rel)
    safe_io.ensure_dir(os.path.dirname(path), roots)
    safe_io.write_json(path, obj, roots)
    return path


def run_rel(run_id, name):
    return "runs/%s/%s" % (run_id, name)


# ---- 計画ダイジェスト（plan.py が作り、scope_guard・probe が照合する）----

PLAN_DIGEST_EXCLUDED = ("plan_hash", "body")


def plan_digest(plan):
    """plan_hash: plan_hash と body を除いた正規化 JSON の SHA-256"""
    return jsonio.sha256_obj(dict((key, value) for key, value in plan.items() if key not in PLAN_DIGEST_EXCLUDED))


def dynamic_block(env_id, klass, requests, ownership_first):
    """dynamic の欄（件数・間隔・予定所要・probe の期限・Bash の timeout は要求の列から計算する）"""
    interval = netpolicy.interval_ms(klass)
    count = len(requests)
    expected = netpolicy.expected_seconds(count, interval or 0)
    deadline = netpolicy.probe_deadline_s(expected)
    return {
        "env_id": env_id,
        "class": klass,
        "requests": list(requests),
        "count": count,
        "interval_ms": interval,
        "expected_s": expected,
        "deadline_s": deadline,
        "bash_timeout_ms": netpolicy.bash_timeout_ms(deadline),
        "ownership_first": bool(ownership_first),
    }


def variant_plan(plan, variant):
    """変種の計画: dynamic の要求を変種の finding_ids（と所有確認の 1 件）に絞り、件数と予定所要を計算し直したもの"""
    base = dict((key, value) for key, value in plan.items() if key not in PLAN_DIGEST_EXCLUDED + ("variants",))
    dynamic = plan.get("dynamic")
    if isinstance(dynamic, dict):
        ids = set(variant["finding_ids"])
        requests = [item for item in dynamic["requests"] if item.get("finding_id") is None or item.get("finding_id") in ids]
        base["dynamic"] = dynamic_block(dynamic["env_id"], dynamic["class"], requests, dynamic["ownership_first"])
    base["variant"] = variant["label"]
    return base


def variant_digest(plan, variant):
    return jsonio.sha256_obj(variant_plan(plan, variant))


# ---- 封筒 ----


def stop_envelope(cmd, run_id, code, impact=None, others=(), next_extra=None, display=(), data=None, next_=()):
    """実行単位の停止（終了コード 10）。3 要素は一覧の逐語（影響だけは呼び手が件数から作れる）"""
    book = reasons.book()
    stop = book.stop(code, impact=impact, others=others, next_extra=next_extra)
    lines = list(display) + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, reasons=[code] + list(others), display=lines, next_=next_, data=data, book=book)


def first_code(codes):
    """理由コードの一覧の順で並べた先頭（無ければ None）"""
    ordered = reasons.book().sort(list(codes))
    return (ordered[0], ordered[1:]) if ordered else (None, [])


# ---- 実行記録（runlog/run_log.py の唯一の書き手に渡す）----


def log_event(deps, run_id, name, data, state=None):
    """実行記録に出来事（question_issued・answer_recorded・approval_recorded・plan_created など）を残す。
    書き手は runlog/run_log.py（target_context(deps, run_id, state) と append_event(deps, ctx, name, fields)）。
    書き手が無い版では "unavailable"、対象がまだ登録簿に無いときは "no_target" を返して残さない（発行した質問と回答の
    逐語は作業フォルダの記録にあり、対象フォルダに写す）。追記の失敗（連鎖の不一致・書き込み不能）はそのまま上げる"""
    try:
        from runlog import run_log
    except ImportError:
        return "unavailable"
    append = getattr(run_log, "append_event", None)
    context = getattr(run_log, "target_context", None)
    if not callable(append) or not callable(context):
        return "unavailable"
    key = (state or {}).get("target_key") if state is not None else None
    if state is None:
        state = window.load_state(deps, run_id)
        key = state.get("target_key")
    if not schema.is_target_key(key) or registry.load(deps, key) is None:
        return "no_target"
    append(deps, context(deps, run_id, state), name, data)
    return "logged"
