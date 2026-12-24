# 計画と計画ダイジェスト（B14）
# - plan.json（対象フォルダの runs/{run_id}/。書いた直後にハッシュを登録簿に記録する）と計画本文（8 行以内）
# - plan_hash は plan_hash と body を除いた正規化 JSON の SHA-256。retest の変種（最大 2）も同じ規則で計算する
# - 外部照会の送信内訳（件数と一覧の要約。intel lockfiles の結果）を本文の 4 行目に出す
# - 動的確認（retest・範囲の登録の所有確認）は予定所要 = 件数 × 間隔 + 件数 × 1 秒。540 秒を超える分は次の実行に分ける。
#   probe の期限 = 予定所要 + 60 秒（上限 540 秒）、probe を起動する Bash の timeout = min(600,000, (期限 + 30) × 1,000)
# - 検査の状態: フック・権限モード・Claude Code の版を毎回表示する（0.1.0 は権限モードを拒否に使わない）
# - 保持の期限を過ぎた記録があれば、削除の提案を 1 行足す（質問にしない。自動では消さない）
# - retest の本文の 2 行目（内容）に、計画の dynamic.requests の要求の群（指摘・確認のクラス・メソッド・経路・パラメータの
#   名前が同じもの）ごとに経路・パラメータ・確認のクラス・件数を出す。送る値は出さず、確認のクラスの名前で
#   示す。版の識別子の要求は「版の確認」。群が多い・経路が長いときは確認のクラスごとの件数でまとめ、要求ごとの詳細は計画の
#   ファイル（dynamic.requests）に残す。表示は計画ダイジェストに含まれる要求だけから作る（承認と表示を食い違わせない）。
#   手掛かりから作った要求（hint_run_id のあるもの）があれば「参照系の確認は監査の時点〈run_id〉のコード」を足す
# - 検証環境の要求（版の要求と確認クラス）には、送信路と同じく承諾の許可された行為（allowed_actions）を当て、外れる要求は計画に
#   入れない（CONSENT_SCOPE。承認の画面に、送信路が止める要求を出さない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re
from datetime import datetime, timezone

import scope as common
from core import BBError, fixedtext, jsonio, knowledge, netpolicy, output, outputs, reasons, registry, retention, safe_io, schema
from core import deps as deps_mod
from runlog import run_log
from scope import consent as consent_mod
from scope import scope_guard

AREAS = scope_guard.AREAS
MODES = ("audit", "retest", "scope")
MAX_BODY_LINES = 8
MAX_VARIANTS = 2
INTEL_DEPS_FILE = "intel-deps.json"
INTEL_DEPS_SCHEMA = "bb.intel-deps/1"
INVENTORY_FILE = "inventory.json"
PREFLIGHT_FILE = "preflight.json"
DYNAMIC_REQUESTS_FILE = "dynamic-requests.json"
DYNAMIC_REQUESTS_SCHEMA = "bb.dynamic-requests/1"
OWNERSHIP_CLASS = "OWNERSHIP"
# 版の識別子を取る要求の check_class（ledger/judge.py の VERSION_CHECK_CLASS・probe_net の VERSION_CLASS と同じ値）
VERSION_CLASS = "VERSION"
# ヘッダ注入の確認。値の中の符号化した改行だけを除いた写しで宛先を判定する（probe_net の HDRINJ_CLASS・_ENCODED_NEWLINE と同じ）
HDRINJ_CLASS = "DYN-A-HDRINJ"
_ENCODED_NEWLINE = re.compile(r"%0[dDaA]")
# 承諾の許可された行為（allowed_actions）に無い要求の理由コード（送信路の _item_gate と同じ）
CONSENT_SCOPE = "CONSENT_SCOPE"
PERMISSION_MODES_WITHOUT_HARNESS = ("auto", "bypassPermissions")
HARNESS_NOTE = "ハーネスの確認なし。承認は承認画面の記録だけ"
# 承認画面の要求の表示。群の数・経路・パラメータの名前の長さがこの上限以内で、表示できる文字（ASCII の
# 印字できる文字）だけのときに群ごとに出し、超えれば確認のクラスごとの件数でまとめる
MAX_LISTED_GROUPS = 5
MAX_LISTED_PATH = 80
MAX_LISTED_PARAMS = 64
VERSION_LABEL = "版の確認"
OWNERSHIP_LABEL = "所有確認"
NOT_SENT = "状態を変える要求・ログイン・フォーム送信・負荷・総当たりは送らない"
DETAIL_IN_PLAN = "要求ごとの経路とパラメータは記録先の plan.json の dynamic.requests"
# 手掛かりから作った要求の古さの表示。〈run_id〉は要求の hint_run_id（手掛かりを記録した監査の run_id）
HINT_TIME = "参照系の確認は監査の時点 %s のコード"
MAX_HINT_RUNS = 3
_PRINTABLE = re.compile(r"[\x21-\x7e]+")

# ---- 送る値の束縛 ----
# (a) B24（ledger/judge.py の static_recheck）は tmp/dynamic-requests.json の SHA-256 を実行記録の retest_static（STATIC_EVENT）の
#     requests_sha256 に残す。B14 は、同じ実行の最後の retest_static と一致したときだけ要求を読む（B24 を飛ばして置いた・後から
#     差し替えた要求を計画に入れない）
# (b) 要求の形の不変条件（request_shape_problem。計画〔B14〕と送信路〔probe_net の _one〕で同じ関数）。値を作るのは B24 の
#     active_values の 1 か所だけなので、計画に入る要求はその形に限る。外れた要求は計画に入れず、送らない（OUT_OF_SCOPE）
# (c) 受動・能動の要求の URL は、B24 が join_url で作る形（環境の base_urls[0] の起点と経路の後ろに、手掛かりの経路の形〔VERSION_ROUTE。
#     % を含まず、. と .. の区切りが無い〕を足したもの）に限る（route_problem）。(a) の束縛が破られても、経路の中の値（%27・%22・%3C・
#     %3B・%20 などの符号化した文字や、; ' ( ) などの文字）を送らない。(b) と同じく計画と送信路の両方で照らす
STATIC_EVENT = "retest_static"
UNBOUND_NOTE = "動的な再確認の要求が、静的の再検査（retest static）の記録と一致しないため、計画に入れませんでした（動的確認は実施しません）"
# 版の経路（kind が path の version_source の name。ledger の HINT_ROUTE と同じ形。scope は ledger を import しない。試験で一致を確かめる）。
# 受動・能動の要求の経路（base_url の経路からの相対。route_problem）も同じ形と長さの上限（ledger の HINT_ROUTE_MAX と同じ値）
VERSION_ROUTE = r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?)?"
ROUTE_MAX = 256
# 能動の要求のパラメータの名前（ledger の HINT_PARAM と同じ形。B24 は名前を符号化せずに入れる）
_PARAM_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}")
# 能動の値の目印（bb + 16 桁の 16 進。request_token の値）
_ACTIVE_TOKEN = re.compile(r"bb([0-9a-f]{16})")
SHAPE_KINDS = ("ownership", "version", "passive", "active")


def pct_encode(text):
    """百分率符号化（ASCII の英数字と -._~ のほかはすべて UTF-8 の %XX にする）。B24 が送る値に使う唯一の符号化"""
    out = []
    for byte in text.encode("utf-8"):
        ch = chr(byte)
        out.append(ch if ch.isascii() and (ch.isalnum() or ch in "-._~") else "%%%02X" % byte)
    return "".join(out)


def join_url(base, route, param=None, value=None):
    """環境の base_url の経路の後ろに route（/ から始まる相対）を足し、param があれば ?param=値（値は pct_encode）を付けた URL。
    base_url を読めなければ None（B24 の要求の URL と、版の要求の URL の照らしに使う）"""
    try:
        target = netpolicy.parse_url(base)
    except netpolicy.UrlRejected:
        return None
    query = "%s=%s" % (param, pct_encode(value)) if param is not None else ""
    return netpolicy.build_url(target.scheme, target.host, target.host_kind, target.port, target.path.rstrip("/") + route, query)


def active_values(class_id, token):
    """能動の確認で送る値。[(derive, 値)]。値は token（request_token の 16 桁の 16 進）だけから決まり、モデルが値を
    書く経路は無い。IPA の検査文字列は使わない。derive は probe が判定に使う役割の ID（probe と合わせた値）。B24 が値を作り、
    計画と送信路が形を照らす（request_shape_problem）"""
    marker = "bb" + token
    if class_id == "DYN-A-XSS-REFL":
        return [("reflection", marker + "<\"'>")]
    if class_id == "DYN-A-REDIRECT":
        return [("location", "https://%s.invalid/" % marker)]
    if class_id == "DYN-A-HDRINJ":
        return [("header_injection", "%s\r\nX-BB-Probe: %s" % (marker, marker))]
    if class_id == "DYN-A-ERROR":
        return [("error_markers", marker + "x")]
    return []


def version_route(env):
    """版の識別子を取る要求の経路（kind が header は /、path は name〔base_url の経路からの相対〕）。環境に version_source が無い・
    形が違えば None"""
    source = env.get("version_source") if isinstance(env, dict) else None
    if not isinstance(source, dict):
        return None
    if source.get("kind") == "header":
        return "/"
    if source.get("kind") != "path":
        return None
    route = source.get("name")
    if not schema.matches(VERSION_ROUTE, route) or any(part in (".", "..") for part in route.split("/")):
        return None
    return route


def version_url(env):
    """版の要求の URL（環境の base_urls[0] と version_route。クエリなし）。決められなければ None"""
    route = version_route(env)
    base_urls = env.get("base_urls") if isinstance(env, dict) else None
    if route is None or not isinstance(base_urls, list) or not base_urls or not isinstance(base_urls[0], str):
        return None
    return join_url(base_urls[0], route)


def _canonical_problem(url):
    """URL が netpolicy の組み立て直しと同じ綴り（正規の形）なら None"""
    try:
        target = netpolicy.parse_url(url)
    except netpolicy.UrlRejected:
        return "url"
    return None if target.url == url else "not_canonical"


def route_problem(url, env):
    """受動・能動の要求の URL の起点（スキーム・ホスト・ポート）が環境の base_urls[0] と同じで、経路が base_urls[0] の経路（末尾の / を
    除く）の後ろに手掛かりの経路の形（VERSION_ROUTE。% を含まず、. と .. の区切りが無い。ROUTE_MAX 文字まで）を足したものか。合えば
    None、外れたら route。B24 の join_url が作る形だけを通し、経路の中の値（符号化した文字・; ' ( ) など）を送らない（計画と送信路で同じ）"""
    try:
        base = netpolicy.parse_url(env["base_urls"][0])
        target = netpolicy.parse_url(url)
    except (KeyError, IndexError, TypeError, netpolicy.UrlRejected):
        return "route"
    prefix = base.path.rstrip("/")
    if target.origin() != base.origin() or not target.path.startswith(prefix):
        return "route"
    route = target.path[len(prefix):]
    if len(route) > ROUTE_MAX or not schema.matches(VERSION_ROUTE, route) or any(part in (".", "..") for part in route.split("/")):
        return "route"
    return None


def request_shape_problem(item, env, kind):
    """要求の形の不変条件（計画と送信路で同じ）。合えば None、外れたら細目の符号。kind は SHAPE_KINDS:
    - ownership（所有確認）: 環境の base_urls[0] の所有確認の URL（netpolicy.ownership_url）と同じ
    - version（版）: 環境の version_source から作った URL（version_url。クエリなし）と同じ
    - passive（受動のクラス）: クエリもフラグメントも無く、正規の綴りで、経路が route_problem の形
    - active（能動のクラス）: 経路が route_problem の形で、param がちょうど 1 つ、値がそのクラスの active_values の値を pct_encode した
      形と同じ（目印は bb + 16 桁の 16 進）。ヘッダ注入は値の中の符号化した改行を除いた写し（destination_check_url）が正規の綴り"""
    url = item.get("url") if isinstance(item, dict) else None
    if not isinstance(url, str) or "#" in url:
        return "url"
    if kind == "ownership":
        try:
            expected = netpolicy.ownership_url(env["base_urls"][0])
        except (KeyError, IndexError, TypeError, netpolicy.UrlRejected):
            return "ownership_url"
        return None if url == expected else "ownership_url"
    if kind == "version":
        expected = version_url(env)
        return None if expected is not None and url == expected else "version_url"
    if kind == "passive":
        if "?" in url:
            return "query"
        return _canonical_problem(url) or route_problem(url, env)
    if kind != "active":
        return "kind"
    check_url, _query = destination_check_url(item)
    problem = _canonical_problem(check_url) or route_problem(check_url, env)
    if problem is not None:
        return problem
    _base, sep, query = url.partition("?")
    name, eq, raw = query.partition("=")
    if not sep or not eq or "&" in query or not _PARAM_NAME.fullmatch(name):
        return "param"
    found = _ACTIVE_TOKEN.search(raw)
    values = active_values(item.get("check_class"), found.group(1)) if found else []
    if len(values) != 1 or pct_encode(values[0][1]) != raw:
        return "value"
    return None


def bound_requests_digest(deps, run_id, state):
    """B24 が同じ実行の実行記録の最後の retest_static に残した tmp/dynamic-requests.json の SHA-256（無い・読めない・連鎖が
    壊れているときは None。None のときは要求を読まない）"""
    try:
        view = run_log.load(deps, run_log.target_context(deps, run_id, state))
    except BBError:
        return None
    if view["status"] != run_log.STATUS_OK:
        return None
    for event in reversed(view["events"]):
        if event.get("name") == STATIC_EVENT:
            digest = event.get("requests_sha256")
            return digest if schema.matches(schema.SHA256, digest) else None
    return None


_STR = schema.Str
_OBSERVE_NAME = r"[A-Za-z_][A-Za-z0-9_.-]{0,63}"  # ledger.HINT_PARAM と同じ形（scope は ledger を import しない）
REQUEST_SPEC = schema.Obj(
    required={
        "plan_item_id": _STR(pattern=r"i[0-9]{4}"),
        "finding_id": schema.Nullable(_STR(pattern=schema.FINDING_ID)),
        "method": _STR(enum=netpolicy.METHODS),
        "url": _STR(min_len=1, max_len=netpolicy.MAX_URL_LENGTH),
        "check_class": _STR(min_len=1, max_len=64),
        "derive": schema.Nullable(_STR(min_len=1, max_len=64)),
    },
    # B24 の要求から写す欄: hint_run_id は手掛かりを記録した監査の run_id（承認画面の「参照系の確認は監査の時点
    # 〈run_id〉のコード」）、observe_name は受動の確認で観察する名前（DYN-P-COOKIE の Cookie の名前。probe はその名前だけを見る）
    optional={
        "hint_run_id": schema.Nullable(_STR(pattern=schema.RUN_ID)),
        "observe_name": schema.Nullable(_STR(pattern=_OBSERVE_NAME)),
    },
)
DYNAMIC_SPEC = schema.Obj(
    required={
        "env_id": _STR(pattern=schema.ENV_ID),
        "class": _STR(enum=("local", "staging")),
        "requests": schema.Arr(REQUEST_SPEC, min_items=1, max_items=netpolicy.MAX_REQUESTS),
        "count": schema.Int(minimum=1, maximum=netpolicy.MAX_REQUESTS),
        "interval_ms": schema.Int(minimum=1),
        "expected_s": schema.Int(minimum=0, maximum=netpolicy.PLAN_MAX_S),
        "deadline_s": schema.Int(minimum=1, maximum=netpolicy.PROBE_MAX_S),
        "bash_timeout_ms": schema.Int(minimum=1, maximum=netpolicy.BASH_TIMEOUT_CAP_MS),
        "ownership_first": schema.Bool(),
    }
)
PLAN_SPEC = schema.Obj(
    required={
        "schema": schema.Const("bb.plan/1"),
        "run_id": _STR(pattern=schema.RUN_ID),
        "mode": _STR(enum=MODES),
        "target_key": _STR(pattern=schema.TARGET_KEY),
        "created_at": schema.Time(),
        "areas": schema.Arr(_STR(enum=AREAS), max_items=len(AREAS)),
        "inventory_sha256": schema.Nullable(_STR(pattern=schema.SHA256)),
        "intel": schema.Obj(
            required={
                "query": schema.Bool(),
                "destinations": schema.Arr(_STR(min_len=1, max_len=253), max_items=8),
                "public_count": schema.Int(minimum=0),
                "excluded_count": schema.Int(minimum=0),
                "list_sha256": schema.Nullable(_STR(pattern=schema.SHA256)),
            }
        ),
        "dynamic": schema.Nullable(DYNAMIC_SPEC),
        "variants": schema.Arr(
            schema.Obj(
                required={
                    "label": _STR(min_len=1, max_len=80),
                    "finding_ids": schema.Arr(_STR(pattern=schema.FINDING_ID), min_items=1, max_items=netpolicy.MAX_REQUESTS),
                    "plan_hash": _STR(pattern=schema.PLAN_HASH),
                }
            ),
            max_items=MAX_VARIANTS,
        ),
        "deferred": schema.Int(minimum=0),
        "limits": schema.Obj(extra=True),
        "body": schema.Arr(_STR(min_len=1, max_len=2000), min_items=1, max_items=MAX_BODY_LINES),
        "plan_hash": _STR(pattern=schema.PLAN_HASH),
    }
)

_AREA_LABELS = {"static": "静的", "deps": "依存", "config": "設定"}
_ASSET_LABELS = {"self": "自分または自社", "company": "自分または自社", "customer": "受託開発先の顧客"}
_CLASS_LABELS = {"local": "ローカル", "staging": "検証環境"}
_MARK = re.compile("〈[^〉]*〉")


# ---- 検査の状態と記録の注記 ----


def hook_value(hook):
    """フックの状態の表示（有効 / 未確認 / 無効の可能性）"""
    if isinstance(hook, dict) and hook.get("status") == "confirmed":
        return "有効"
    if isinstance(hook, dict) and hook.get("detail") == "executed":
        return "無効の可能性"
    return "未確認"


def b2_line(hook, permission_mode, client_version):
    """計画本文の検査の状態の 1 行（FT-B2。差し込みの印〈…〉を括弧ごと表示する値に置き換え〔fixed-texts.json の注記〕、
    該当する文を足す）。B05 の preflight.json の b2.line と同じ形。権限モードでは拒否しない"""
    text = fixedtext.get("FT-B2.status")
    values = [hook_value(hook), permission_mode or "不明", client_version or "版不明"]
    parts = []
    last = 0
    for index, match in enumerate(_MARK.finditer(text)):
        parts.append(text[last : match.start()])
        parts.append(values[index] if index < len(values) else "不明")
        last = match.end()
    parts.append(text[last:])
    line = "".join(parts)
    if hook_value(hook) != "有効":
        line += fixedtext.get("FT-B2.hook")
    if permission_mode in PERMISSION_MODES_WITHOUT_HARNESS:
        line += fixedtext.get("FT-B2.mode")
    return line


def harness_note(permission_mode):
    """実行記録の先頭行と、詳細の「診断方法」に付ける注記（auto・bypassPermissions のとき）"""
    return HARNESS_NOTE if permission_mode in PERMISSION_MODES_WITHOUT_HARNESS else None


# ---- 材料（ほかのサブコマンドの出力。無ければ「未取得」として扱う）----


def intel_material(deps, run_id, areas, mode):
    """intel lockfiles（B18）の結果から計画の intel を作る。依存の診断をしないとき・結果が無いときは照会しない"""
    blank = {"query": False, "destinations": [], "public_count": 0, "excluded_count": 0, "list_sha256": None}
    if mode != "audit" or "deps" not in areas:
        return blank, "not_in_areas"
    doc, _digest, why = common.read_tmp_json(deps, run_id, INTEL_DEPS_FILE)
    if doc is None:
        return blank, why
    if not isinstance(doc, dict) or doc.get("schema") != INTEL_DEPS_SCHEMA or doc.get("run_id") != run_id:
        return blank, "invalid"
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    public = counts.get("public")
    excluded = counts.get("excluded")
    destinations = doc.get("destinations")
    digest = doc.get("list_sha256")
    if (
        isinstance(public, bool)
        or not isinstance(public, int)
        or isinstance(excluded, bool)
        or not isinstance(excluded, int)
        or not isinstance(destinations, list)
        or not all(isinstance(item, str) and item in netpolicy.INTEL_HOSTS for item in destinations)
        or not schema.matches(schema.SHA256, digest)
    ):
        return blank, "invalid"
    intel = {
        "query": public > 0 and bool(destinations),
        "destinations": list(destinations) if public > 0 else [],
        "public_count": public,
        "excluded_count": excluded,
        "list_sha256": digest,
    }
    return intel, None


def inventory_material(deps, run_id):
    """在庫（B15）のハッシュと技術スタック（languages の欄があれば）"""
    doc, digest, _why = common.read_tmp_json(deps, run_id, INVENTORY_FILE, max_bytes=256 * 1024 * 1024)
    languages = []
    if isinstance(doc, dict) and isinstance(doc.get("languages"), list):
        languages = [item for item in doc["languages"] if isinstance(item, str)][:8]
    return digest, languages


def preflight_material(deps, run_id):
    """開始前の検査（B05）の結果（tmp/preflight.json。launch_line・baseline_status・cwd_in_target・baseline・client_version）"""
    doc, _digest, _why = common.read_tmp_json(deps, run_id, PREFLIGHT_FILE, max_bytes=8 * 1024 * 1024)
    return doc if isinstance(doc, dict) else {}


# ---- 保持（削除の提案の 1 行）----


def _iso_of_epoch(value):
    return jsonio.iso_utc(datetime.fromtimestamp(value, timezone.utc))


def _run_time(run_id):
    stamp = run_id[1:16]
    try:
        return jsonio.iso_utc(datetime.strptime(stamp, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc))
    except ValueError:
        return None


def _folder_time(path):
    st = safe_io.lstat_or_none(path)
    return _iso_of_epoch(st.st_mtime) if st is not None else None


def retention_items(loc, consent_doc, place=None):
    """記録の日付（runs/ は実行の時刻、報告書のフォルダと evidence/ は最終更新、承諾の記録は作成）。place は成果物の置き場所
    （yyyyMMdd_reports と consents。無ければ対象フォルダの記録だけ）"""
    items = []
    if loc is None:
        return items
    for name in safe_io.listdir(loc.path("runs")):
        if schema.is_run_id(name):
            created = _run_time(name)
            if created:
                items.append({"kind": "run_record", "created_at": created, "path": "runs/" + name})
    # 版 0.1.0 の報告書のフォルダ（対象フォルダの reports/<run_id>/）と、今の報告書のフォルダ（成果物の置き場所の yyyyMMdd_reports/）
    for name in safe_io.listdir(loc.path(outputs.LEGACY_REPORTS_DIR)):
        path = "%s/%s" % (outputs.LEGACY_REPORTS_DIR, name)
        updated = _folder_time(loc.path(path)) if schema.is_run_id(name) else None
        if updated is not None:
            items.append({"kind": "report_copy", "updated_at": updated, "path": path})
    for name in safe_io.listdir(place.dir) if place is not None else []:
        updated = _folder_time(place.path(name)) if outputs.is_reports_dir_name(name) else None
        if updated is not None:
            items.append({"kind": "report_copy", "updated_at": updated, "path": name})
    for finding in safe_io.listdir(loc.path("evidence")):
        if not schema.matches(schema.FINDING_ID, finding):
            continue
        for name in safe_io.listdir(loc.path("evidence/" + finding)):
            mtime = safe_io.mtime_nofollow(loc.path("evidence/%s/%s" % (finding, name)))
            if mtime is not None:
                items.append({"kind": "evidence", "updated_at": _iso_of_epoch(mtime), "path": "evidence/%s/%s" % (finding, name)})
    if isinstance(consent_doc, dict) and consent_doc.get("created_at"):
        items.append({"kind": "consent", "created_at": consent_doc["created_at"], "path": consent_mod.CONSENT_REL})
    return items


def retention_line(deps, loc, scope_doc, consent_doc, place=None):
    items = retention_items(loc, consent_doc, place)
    props = retention.proposals(items, common.today(deps), deps.local_tz, (scope_doc or {}).get("retention"))
    return retention.summary_line(props), len(props)


# ---- 動的確認の計画（retest・範囲の登録の所有確認）----


def _dynamic_classes():
    try:
        doc = knowledge.load("dynamic-classes")
    except BBError:
        return {}
    table = {}
    for item in knowledge.items("dynamic-classes", doc):
        class_id = knowledge.field("dynamic-classes", item, "class_id")
        if isinstance(class_id, str):
            table[class_id] = item
    return table


def _class_allows(item, env_class, method):
    methods = knowledge.field("dynamic-classes", item, "method") or []
    allowed = knowledge.field("dynamic-classes", item, "env_allowed") or []
    return method in methods and env_class in allowed and not knowledge.field("dynamic-classes", item, "static_only")


def _class_kind(item):
    return knowledge.field("dynamic-classes", item, "kind")


def _ownership_request(env):
    """所有確認のトークンの GET 1 件（公開アドレスで、トークンを発行した環境だけ）"""
    ownership = env.get("ownership") if isinstance(env.get("ownership"), dict) else {}
    if scope_guard.address_class_of(env) != "global" or ownership.get("method") != "well_known" or not ownership.get("token"):
        return None
    return {
        "plan_item_id": "i0000",
        "finding_id": None,
        "method": "GET",
        "url": netpolicy.ownership_url(env["base_urls"][0]),
        "check_class": OWNERSHIP_CLASS,
        "derive": "ownership_token",
    }


def _version_request(raw, env):
    """B24 が置いた版の識別子を取る要求か（kind が version・finding_id なし・check_class が VERSION で、
    環境に version_source がある）。finding_id の無い要求のうち、計画に入れるのはこれ（と所有確認）だけ"""
    return (
        raw.get("kind") == "version"
        and raw.get("finding_id") is None
        and raw.get("check_class") == VERSION_CLASS
        and isinstance((env or {}).get("version_source"), dict)
    )


def destination_check_url(item):
    """(宛先の判定に渡す URL, 送るクエリか None)。probe_net.destination_check_url と同じ判定（2 か所で同じにする。
    tests/test_scope_flow.py の HdrinjCheckUrl が一致を確かめる）。ヘッダ注入の確認だけは、クエリの値の中の符号化した
    改行（%0D・%0A）を除いた写しで判定する（netpolicy はクエリの値の制御文字を拒むため）。計画に入れるのは B24 の URL の
    まま。改行を許すのは値の中だけで、鍵の中の改行・フラグメントのある URL は写しを作らない（そのまま判定に通らない）"""
    url = item.get("url")
    if item.get("check_class") != HDRINJ_CLASS or not isinstance(url, str) or "?" not in url or "#" in url:
        return url, None
    base, _sep, query = url.partition("?")
    if not _ENCODED_NEWLINE.search(query):
        return url, None
    parts = []
    for part in query.split("&"):
        key, sep, value = part.partition("=")
        if _ENCODED_NEWLINE.search(key):
            return url, None
        parts.append(key + sep + _ENCODED_NEWLINE.sub("", value))
    return base + "?" + "&".join(parts), query


def planning_consent(deps, run_id, consent_doc, consent_input, asset_class):
    """計画の段で使う検証環境の承諾: 記録が足りなければ、この実行で検査を通った入力（承認のときに記録する）で代える"""
    if not consent_mod.env_consent_codes(consent_doc):
        return consent_doc
    if _env_consent_input(consent_input, asset_class):
        return consent_mod.env_record(deps, run_id, consent_input, asset_class, [])
    return consent_doc


def _env_consent_input(consent_input, asset_class):
    """この実行の検証環境の承諾の入力（自身・自社）があるか（承認のときに記録する。scope/ask.py の _record_env_consent と同じ条件）"""
    return isinstance(consent_input, dict) and consent_input.get("kind") == "env" and asset_class in ("self", "company")


def allowed_actions(env_class_value):
    """承諾の記録の許可された行為（確認クラスのうち、その環境で使えるものと、版の識別子を取る要求〔VERSION〕）。承認のときに、
    この実行の承諾の入力をこの値で記録する（scope/ask.py の _allowed_actions はこの関数）。送信路は検証環境の要求にこの一覧を当てる"""
    try:
        doc = knowledge.load("dynamic-classes")
        items = knowledge.items("dynamic-classes", doc)
    except BBError:
        return []
    out = []
    for item in items:
        class_id = knowledge.field("dynamic-classes", item, "class_id")
        allowed = knowledge.field("dynamic-classes", item, "env_allowed") or []
        if isinstance(class_id, str) and env_class_value in allowed and not knowledge.field("dynamic-classes", item, "static_only"):
            out.append(class_id)
    if out:
        out.append(VERSION_CLASS)
    return sorted(out)[:64]


def send_actions(consent_doc, consent_input, asset_class, env_class_value):
    """送信路（probe_net の _item_gate）が要求に当てる承諾の許可された行為。検証環境だけで、ローカルは None（当てない）。
    この実行の承諾の入力は、承認のときに allowed_actions の値で記録されるので、その値を使う。ほかは記録した承諾の値"""
    if env_class_value != "staging":
        return None
    if _env_consent_input(consent_input, asset_class):
        return allowed_actions(env_class_value)
    return list((consent_doc or {}).get("allowed_actions") or [])


def dynamic_material(deps, run_id, mode, scope_doc, consent_doc, state, attended, asset_class, notes=None):
    """(dynamic か None, 変種の材料, 理由コードの列, 除いた要求の数, 分けた要求の数)。notes（リスト）を渡すと、表示に足す行を足す
    （B24 の記録と一致しない要求を読まなかったときの UNBOUND_NOTE）"""
    if mode not in ("retest", "scope"):
        return None, [], [], 0, 0
    today = common.today(deps)
    consent_input = common.load_run_doc(deps, run_id).get("consent_input")
    consent_doc = planning_consent(deps, run_id, consent_doc, consent_input, asset_class)
    hook_confirmed = isinstance(state.get("hook"), dict) and state["hook"].get("status") == "confirmed"
    requests_doc = None
    if mode == "retest":
        requests_doc, digest, why = common.read_tmp_json(deps, run_id, DYNAMIC_REQUESTS_FILE)
        if requests_doc is not None and (digest is None or digest != bound_requests_digest(deps, run_id, state)
                                         or not isinstance(requests_doc, dict) or requests_doc.get("run_id") != run_id):
            # B24 が同じ実行の実行記録に残した SHA-256 と一致しない要求（B24 を飛ばして置いた・後から差し替えた・別の実行の）は
            # 読まない
            requests_doc, why = None, "unbound"
            if notes is not None:
                notes.append(UNBOUND_NOTE)
        if requests_doc is None or not isinstance(requests_doc, dict) or requests_doc.get("schema") != DYNAMIC_REQUESTS_SCHEMA:
            if asset_class == "customer":
                # 顧客の資産は動的確認をしない。動的な再確認の要求が無くても、計画にその理由を出す
                return None, [], [consent_mod.CUSTOMER_DYNAMIC_CODE], 0, 0
            return None, [], ["DYNAMIC_NOT_PERFORMED"] if why != "missing" else [], 0, 0
        env_id = requests_doc.get("env_id")
    else:
        envs = [env for env in (scope_doc or {}).get("environments", []) if _ownership_request(env) is not None]
        env_id = envs[0]["env_id"] if envs else None
        if env_id is None:
            return None, [], [], 0, 0
    env = scope_guard.env_by_id(scope_doc, env_id) if schema.matches(schema.ENV_ID, env_id) else None
    codes = scope_guard.dynamic_codes(asset_class, env, attended, hook_confirmed, consent_doc, today, phase="plan")
    if codes:
        return None, [], codes, 0, 0
    klass = scope_guard.env_class(env)
    klass = "local" if klass == "local_undeclared" else klass
    consent_ok = klass == "local" or not consent_mod.env_consent_codes(consent_doc)
    # 承諾の許可された行為（検証環境だけ）。送信路と同じく版の要求と確認クラスに当て、外れる要求は計画に入れない（CONSENT_SCOPE。
    # 承認の画面に、送信路が止める要求を出さない）
    actions = send_actions(consent_doc, consent_input, asset_class, klass)
    ownership_mode, ownership_code = scope_guard.env_ownership(env, asset_class, consent_ok, today)
    effective = scope_guard.effective_env(env)
    production_hosts = scope_doc.get("production_hosts") or []
    planned = []
    excluded = 0
    item_codes = []
    first = _ownership_request(env)
    if first is not None:
        planned.append(first)
    classes = _dynamic_classes()
    source = requests_doc.get("requests") if mode == "retest" and isinstance(requests_doc.get("requests"), list) else []
    for raw in source:
        if not isinstance(raw, dict):
            excluded += 1
            continue
        method = raw.get("method")
        url = raw.get("url")
        check_class = raw.get("check_class")
        finding_id = raw.get("finding_id")
        if _version_request(raw, env):
            # 版の要求は受動の観察 1 件（確認クラスの表と所有の確認の対象外。宛先の判定は下で同じく通す）
            if any(entry["check_class"] == VERSION_CLASS for entry in planned):
                excluded += 1
                continue
            if actions is not None and VERSION_CLASS not in actions:
                # 版の要求にも承諾の許可された行為を当てる（probe_net の _item_gate と同じ）
                excluded += 1
                item_codes.append(CONSENT_SCOPE)
                continue
            shape_kind = "version"
        elif not schema.matches(schema.FINDING_ID, finding_id) or not isinstance(check_class, str):
            excluded += 1
            continue
        else:
            item = classes.get(check_class)
            if item is None or not _class_allows(item, klass, method):
                excluded += 1
                # 表に無いクラスと static_only のクラスはこの版の範囲の外、ほかは状態を変える確認が要る形（probe_net の _item_gate と
                # 同じ分け方）
                out_of_release = item is None or knowledge.field("dynamic-classes", item, "static_only")
                item_codes.append("OUT_OF_RELEASE_SCOPE" if out_of_release else "NEEDS_STATE_CHANGE")
                continue
            if actions is not None and check_class not in actions:
                # 承諾の許可された行為に無い確認クラス（probe_net の _item_gate と同じ順で、所有の確認より前）
                excluded += 1
                item_codes.append(CONSENT_SCOPE)
                continue
            if _class_kind(item) == "active" and ownership_mode != "active":
                excluded += 1
                item_codes.append(ownership_code or "OWNERSHIP_UNVERIFIED")
                continue
            shape_kind = _class_kind(item)
        check_url, _query = destination_check_url(raw)
        decision = netpolicy.check_request(check_url, method, effective, production_hosts)
        if not decision.allow:
            excluded += 1
            item_codes.append(decision.code)
            continue
        if request_shape_problem(raw, env, shape_kind) is not None:
            # 要求の形の不変条件（受動・版はクエリなしの正規の URL、能動は param 1 つで値が目印の形）
            excluded += 1
            item_codes.append(netpolicy.CODE_OUT_OF_SCOPE)
            continue
        planned_url = decision.target.url
        if check_url != url:
            # ヘッダ注入: 写しが正規の形のときだけ、B24 の URL（写しとの違いは値の中の %0D・%0A だけ）をそのまま入れる
            if planned_url != check_url or len(url) > netpolicy.MAX_URL_LENGTH:
                excluded += 1
                item_codes.append(netpolicy.CODE_OUT_OF_SCOPE)
                continue
            planned_url = url
        derive = raw.get("derive")
        planned.append(
            {
                "plan_item_id": "i%04d" % (len(planned) + (0 if first is not None else 1)),
                "finding_id": finding_id,
                "method": method,
                "url": planned_url,
                "check_class": check_class,
                "derive": derive if isinstance(derive, str) and derive else None,
            }
        )
        # 手掛かりから作った要求だけ、手掛かりの監査の run_id と観察する名前を写す（値の無い欄は持たない）
        if schema.matches(schema.RUN_ID, raw.get("hint_run_id")):
            planned[-1]["hint_run_id"] = raw["hint_run_id"]
        if schema.matches(_OBSERVE_NAME, raw.get("observe_name")):
            planned[-1]["observe_name"] = raw["observe_name"]
    if not any(entry["finding_id"] for entry in planned):
        # 指摘の要求が 1 件も残らなければ、版の要求だけを送らない（版確認は動的な再確認だけに効く）
        planned = [entry for entry in planned if entry["check_class"] != VERSION_CLASS]
    if not planned:
        return None, [], item_codes or (["DYNAMIC_NOT_PERFORMED"] if mode == "retest" else []), excluded, 0
    now_count, rest = netpolicy.split_count(len(planned), klass)
    dynamic = common.dynamic_block(env["env_id"], klass, planned[:now_count], first is not None)
    variants = []
    if mode == "retest":
        for raw in (requests_doc.get("variants") or [])[:MAX_VARIANTS]:
            if not isinstance(raw, dict) or not isinstance(raw.get("label"), str) or not isinstance(raw.get("finding_ids"), list):
                continue
            ids = [fid for fid in raw["finding_ids"] if schema.matches(schema.FINDING_ID, fid)]
            ids = [fid for fid in ids if any(item.get("finding_id") == fid for item in dynamic["requests"])]
            if ids:
                variants.append({"label": raw["label"][:80], "finding_ids": sorted(set(ids))})
    return dynamic, variants, item_codes, excluded, rest


# ---- 計画本文（8 行以内）----


def remote_text(current, recorded, difference):
    """1 行目の括弧の中: 今のリモート。B05 の照合（preflight.json の remote.status）が changed・unknown のときはその旨を足す
    （② の承認で差分を確かめる。非対話は B05 が止める）"""
    if difference == "unknown":
        return "リモートを読めない（範囲の記録: %s）" % (recorded or "リモートなし")
    shown = current or "リモートなし"
    if difference == "changed":
        return "%s。範囲の記録（%s）と違う" % (shown, recorded or "リモートなし")
    return shown


def _target_line(remote, asset_class, state, consent_doc, consent_input, tz):
    """1 行目（対象・リモート・区分。顧客は承諾）。remote は remote_text の文（今の値。scope の記録ではない。初回は scope が無い）。
    この実行で承諾を入力した（更新した）ときは、記録した古い承諾ではなく新しい入力を出す"""
    target = state.get("target_realpath")
    line = "対象: %s（%s）・区分 %s" % (target, remote or "リモートなし", _ASSET_LABELS.get(asset_class, "未確認"))
    if asset_class == "customer":
        if isinstance(consent_input, dict) and consent_input.get("kind") == "customer":
            line += "・顧客 %s・承諾書 %s（承諾者と、今日が承諾の期間の中かは次の質問で確かめる）" % (
                consent_input["customer_name"],
                consent_input["document_ref"],
            )
        elif consent_doc is not None:
            line += "・顧客 %s・承諾 %s・%s" % (
                consent_doc["customer"]["name"],
                {"access_admin": "顧客のアクセス管理者", "delegate": "委任を受けた担当者"}.get(consent_doc["approver_role"], consent_doc["approver_role"]),
                consent_mod.record_text(consent_doc, tz),
            )
        else:
            line += "・承諾の記録なし"
    return line


def _launch_line(preflight):
    line = preflight.get("launch_line") if isinstance(preflight.get("launch_line"), str) else None
    if not line:
        return "起動位置と対象の Claude 設定: 未確認（開始前の検査の結果がありません）"
    status = preflight.get("baseline_status")
    labels = {"unrecorded": "未記録", "match": "一致", "changed": "変更あり"}
    if status in labels:
        line += "（基準: %s）" % labels[status]
        if status == "unrecorded" and preflight.get("cwd_in_target") is True:
            line += "。承認すると記録する。非対話は基準と一致するときだけ続行"
    return line


def _intel_line(intel, why):
    if intel["query"]:
        return "外部照会: 公開パッケージ %d 件の名前と版を %s へ送る。非公開 %d 件は除外。ソースコードは送らない" % (
            intel["public_count"],
            "・".join(intel["destinations"]),
            intel["excluded_count"],
        )
    if why == "not_in_areas":
        return "外部照会: なし（依存の診断をしません）"
    if why is not None:
        return "外部照会: なし（依存の一覧がありません。照会しません）"
    return "外部照会: なし（照会の対象の公開パッケージが 0 件。非公開 %d 件は除外）" % intel["excluded_count"]


def storage_line(loc, place):
    """保存先の 1 行（診断の記録の対象フォルダと、報告書と承諾の置き場所）"""
    if loc is None:
        return "保存先: 未決定"
    return "保存先: 報告書と承諾は %s、診断の記録は %s（対象のリポジトリの本体は変えない）" % (
        safe_io.to_slash(place.dir) if place is not None else "未決定", loc.target_dir)


def audit_body(remote, asset_class, state, consent_doc, consent_input, tz, areas, languages, intel, intel_why, preflight, loc, b2, place=None):
    stack = "・".join(languages) if languages else "未取得"
    kinds = "・".join(_AREA_LABELS[area] for area in areas) if areas else "なし"
    return [
        _target_line(remote, asset_class, state, consent_doc, consent_input, tz),
        "診断の種類: %s（技術スタック: %s）" % (kinds, stack),
        "道具: 併用ツールなし。" + fixedtext.get("FT-R1"),
        _intel_line(intel, intel_why),
        _launch_line(preflight),
        storage_line(loc, place),
        b2,
        fixedtext.get("FT-B1"),
    ]


def scope_body(scope_doc, remote, asset_class, state, consent_doc, consent_input, tz, dynamic, preflight, loc, b2, place=None):
    envs = len(scope_doc["environments"]) if scope_doc else 0
    if dynamic is not None:
        ownership = "所有確認: %s の well-known のトークンを GET 1 件で確かめる（ドメインの管理の確認で、承諾の代わりではない）" % (
            netpolicy.parse_url(dynamic["requests"][0]["url"]).host
        )
    else:
        ownership = "所有確認: なし"
    return [
        _target_line(remote, asset_class, state, consent_doc, consent_input, tz),
        "登録の内容: 資産区分・承諾の記録・動的環境 %d 件（範囲の登録だけで、診断はしない）" % envs,
        ownership,
        "外部照会: なし（範囲の登録だけ）",
        _launch_line(preflight),
        storage_line(loc, place),
        b2,
        fixedtext.get("FT-B1"),
    ]


def request_route(item):
    """(経路, パラメータの名前の組) を計画の要求の URL から取る（値は取らない）。ヘッダ注入は宛先の判定と同じ写し
    （値の中の符号化した改行を除いたもの）から取る。読めなければ (None, ())"""
    check_url, _query = destination_check_url(item)
    try:
        target = netpolicy.parse_url(check_url)
    except netpolicy.UrlRejected:
        return None, ()
    names = []
    for part in target.query.split("&") if target.query else []:
        name = part.partition("=")[0]
        if name not in names:
            names.append(name)
    return target.path, tuple(names)


def request_groups(dynamic):
    """要求の群（指摘・確認のクラス・メソッド・経路・パラメータの名前が同じ要求）を最初に現れた順に並べる。
    各群は finding_id・check_class・method・path・params・count（件数の合計は dynamic.count と同じ）"""
    groups = []
    index = {}
    for item in dynamic["requests"]:
        path, params = request_route(item)
        key = (item["finding_id"], item["check_class"], item["method"], path, params)
        if key in index:
            groups[index[key]]["count"] += 1
            continue
        index[key] = len(groups)
        groups.append({"finding_id": item["finding_id"], "check_class": item["check_class"], "method": item["method"], "path": path, "params": params, "count": 1})
    return groups


def check_label(check_class, classes):
    """確認のクラスの名前（dynamic-classes.json の title。版の識別子の要求は「版の確認」、所有確認は「所有確認」、
    表に無いクラスは ID のまま）"""
    if check_class == VERSION_CLASS:
        return VERSION_LABEL
    if check_class == OWNERSHIP_CLASS:
        return OWNERSHIP_LABEL
    item = classes.get(check_class)
    title = knowledge.field("dynamic-classes", item, "title") if item is not None else None
    return title if isinstance(title, str) and title else check_class


def _listable(group):
    path = group["path"]
    params = "・".join(group["params"])
    return (
        isinstance(path, str)
        and len(path) <= MAX_LISTED_PATH
        and _PRINTABLE.fullmatch(path) is not None
        and len(params) <= MAX_LISTED_PARAMS
        and all(_PRINTABLE.fullmatch(name) for name in group["params"])
    )


def _group_text(group, classes):
    label = check_label(group["check_class"], classes)
    head = label if group["finding_id"] is None else "%s %s" % (group["finding_id"], label)
    route = "%s %s" % (group["method"], group["path"])
    if group["params"]:
        route += " のパラメータ %s" % "・".join(group["params"])
    return "%s: %s・%d 件" % (head, route, group["count"])


def hint_time_text(dynamic):
    """手掛かりから作った要求があれば「参照系の確認は監査の時点 〈run_id〉 のコード」（run_id は要求の
    hint_run_id を並べたもの。3 件まで出し、残りは件数）。無ければ None"""
    runs = sorted(set(item["hint_run_id"] for item in dynamic["requests"] if isinstance(item.get("hint_run_id"), str)))
    if not runs:
        return None
    shown = "・".join(runs[:MAX_HINT_RUNS]) + (" ほか %d 件" % (len(runs) - MAX_HINT_RUNS) if len(runs) > MAX_HINT_RUNS else "")
    return HINT_TIME % shown


def content_line(dynamic, classes=None):
    """retest の計画本文の 2 行目（「内容」の行）。群が MAX_LISTED_GROUPS 以内で、どの群の経路とパラメータの名前も
    表示できるときは群ごとに経路・パラメータ・確認のクラス・件数を出す。そうでなければ指摘 ID（3 件まで）と確認のクラス
    ごとの件数でまとめ、要求ごとの詳細は計画のファイルにあると書く。送る値（クエリの値）はどちらの形でも出さない。
    手掛かりから作った要求があれば、どちらの形でも監査の時点の文（hint_time_text）を送らないものの前に足す"""
    classes = _dynamic_classes() if classes is None else classes
    groups = request_groups(dynamic)
    hint = hint_time_text(dynamic)
    tail = (hint + "。" if hint else "") + NOT_SENT
    if len(groups) <= MAX_LISTED_GROUPS and all(_listable(group) for group in groups):
        detail = "／".join(_group_text(group, classes) for group in groups)
        return "内容: GET / HEAD のみ・計 %d 件（%s）。%s" % (dynamic["count"], detail, tail)
    ids = sorted(set(item["finding_id"] for item in dynamic["requests"] if item["finding_id"]))
    shown = "・".join(ids[:3]) + (" ほか %d 件" % (len(ids) - 3) if len(ids) > 3 else "")
    totals = {}
    for group in groups:
        label = check_label(group["check_class"], classes)
        totals[label] = totals.get(label, 0) + group["count"]
    counts = "／".join("%s %d 件" % (label, count) for label, count in totals.items())
    return "内容: 指摘 %s・GET / HEAD のみ・計 %d 件（確認のクラスごとの件数: %s。%s）。%s" % (shown or "なし", dynamic["count"], counts, DETAIL_IN_PLAN, tail)


def retest_body(scope_doc, state, consent_doc, tz, dynamic, codes, loc, b2, run_id):
    if dynamic is not None:
        env = scope_guard.env_by_id(scope_doc, dynamic["env_id"])
        host = netpolicy.parse_url(env["base_urls"][0]).host
        consent = "不要（ローカル）" if dynamic["class"] == "local" else consent_mod.record_text(consent_doc, tz)
        lines = [
            "対象: 区分 %s・ホスト %s・承諾 %s" % (_CLASS_LABELS[dynamic["class"]], host, consent),
            content_line(dynamic),
            "上限: 間隔 %s 秒以上・最長 %d 秒・遮断器（403・429・タイムアウトの連続 3 回 / 5xx 1 件 / 応答時間の急な悪化 / 遮断の兆候）"
            % (_seconds(dynamic["interval_ms"]), dynamic["deadline_s"]),
            fixedtext.get("FT-B3"),
            "データ: 変更しない・診断専用アカウント・他者のデータらしき応答は既知の形式だけ検出して停止・受信器は自社内",
            "記録先: %s" % (safe_io.to_slash(loc.path("runs/" + run_id)) if loc else "未決定"),
            b2,
        ]
        if dynamic["class"] != "local":
            lines.append(fixedtext.get("FT-B1"))
        return lines
    what = reasons.book().get(codes[0])["what"] if codes else "動的確認の要求がありません"
    return [
        "対象: %s" % state.get("target_realpath"),
        "内容: 静的の再検査だけ（動的確認は実施しない: %s）" % what,
        "記録先: %s" % (safe_io.to_slash(loc.path("runs/" + run_id)) if loc else "未決定"),
        b2,
    ]


def _seconds(ms):
    return ("%.1f" % (ms / 1000.0)).rstrip("0").rstrip(".")


# ---- B14 plan make ----


def validate_plan(doc):
    errors = schema.validate(doc, PLAN_SPEC)
    if errors:
        return errors
    if common.plan_digest(doc) != doc["plan_hash"]:
        errors.append("$.plan_hash: 計算し直した値と違う")
    return errors


def make(deps, run_id):
    cmd = "plan make"
    state = common.load_state(deps, run_id)
    common.require_target(state)
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    if args.get("report_only"):
        raise common.UsageError("report-only では計画を作りません")
    mode = "scope" if args.get("scope_only") else state.get("mode")
    if mode not in MODES:
        raise common.UsageError("plan make は audit と retest だけで使います")
    # 確認中で最初の質問の前は、計画を対話の形で作る（retest の最初の質問は計画の承認。承認は B12 の結び付けを経る。
    # scope.flow_attended）
    attended = common.flow_attended(state)
    run_doc = common.load_run_doc(deps, run_id)
    consent_input = run_doc.get("consent_input")
    pending = run_doc.get("asset") if isinstance(run_doc.get("asset"), dict) else {}
    scope_doc, _status, loc = scope_guard.load_scope(deps, state)
    asset_class = pending.get("class") or (scope_doc["asset_class"] if scope_doc else None)
    if asset_class not in scope_guard.ASSET_CLASSES:
        raise BBError("資産区分が決まっていません（ask make --step asset の後に呼んでください）", exit_code=1)
    customer_name = None
    if asset_class == "customer":
        if isinstance(consent_input, dict) and consent_input.get("kind") == "customer":
            customer_name = consent_input["customer_name"]
        elif scope_doc and scope_doc["customer"]:
            customer_name = scope_doc["customer"]["name"]
    loc = common.location(deps, state, asset_class=asset_class, customer_name=customer_name, create=True)
    scope_doc, _status, loc = scope_guard.load_scope(deps, state, loc)
    consent_doc, _consent_status = consent_mod.load_consent(deps, loc)
    place = common.output_of(deps, loc)
    areas = list(args.get("areas") or []) if mode == "audit" else []
    areas = [area for area in AREAS if area in areas]
    intel, intel_why = intel_material(deps, run_id, areas, mode)
    inventory_sha256, languages = inventory_material(deps, run_id)
    preflight = preflight_material(deps, run_id)
    notes = []
    dynamic, variant_inputs, codes, excluded, deferred = dynamic_material(
        deps, run_id, mode, scope_doc, consent_doc, state, attended, asset_class, notes
    )
    attended_doc = state.get("attended") if isinstance(state.get("attended"), dict) else {}
    client_version = preflight.get("client_version") or attended_doc.get("client_version")
    b2 = b2_line(state.get("hook"), common.permission_mode(deps, run_id), client_version if isinstance(client_version, str) else None)
    remote = remote_text(*scope_guard.remote_state(deps, state, scope_doc))
    if mode == "audit":
        body = audit_body(
            remote, asset_class, state, consent_doc, consent_input, deps.local_tz, areas, languages, intel, intel_why, preflight, loc, b2, place
        )
    elif mode == "scope":
        body = scope_body(scope_doc, remote, asset_class, state, consent_doc, consent_input, deps.local_tz, dynamic, preflight, loc, b2, place)
    else:
        body = retest_body(scope_doc, state, consent_doc, deps.local_tz, dynamic, codes, loc, b2, run_id)
    plan = {
        "schema": "bb.plan/1",
        "run_id": run_id,
        "mode": mode,
        "target_key": loc.target_key,
        "created_at": common.now_iso(deps),
        "areas": areas,
        "inventory_sha256": inventory_sha256,
        "intel": intel,
        "dynamic": dynamic,
        "variants": [],
        "deferred": deferred,
        "limits": netpolicy.limits_copy(),
        "body": body[:MAX_BODY_LINES],
    }
    for raw in variant_inputs:
        variant = {"label": raw["label"], "finding_ids": raw["finding_ids"]}
        variant["plan_hash"] = common.variant_digest(plan, variant)
        plan["variants"].append(variant)
    plan["plan_hash"] = common.plan_digest(plan)
    errors = validate_plan(plan)
    if errors:
        raise BBError("計画の形が違います: " + errors[0], exit_code=1)
    rel = common.run_rel(run_id, "plan.json")
    common.write_registered(deps, loc, rel, "plan", plan, run_id)
    common.log_event(
        deps,
        run_id,
        "plan_created",
        {"plan_hash": plan["plan_hash"], "mode": mode, "intel_query": intel["query"], "dynamic_count": dynamic["count"] if dynamic else 0},
    )
    line, proposals = retention_line(deps, loc, scope_doc, consent_doc, place)
    display = list(plan["body"])
    if place.fallback_line():
        display.append(place.fallback_line())
    if line:
        display.append(line)
    if deferred:
        display.append("上限（1 実行の件数と予定所要 %d 秒）のため、%d 件は次の実行に分けます" % (netpolicy.PLAN_MAX_S, deferred))
    if excluded:
        display.append("計画に入れなかった要求: %d 件（範囲・確認クラス・所有確認・要求の形の条件に合わない）" % excluded)
    display.extend(notes)
    if asset_class == "customer" and consent_doc is not None:
        names = consent_mod.contract_warnings(consent_doc)
        if names:
            display.append(consent_mod.warning_line(names))
    item_codes = [code for code in codes if reasons.book().is_known(code)]
    stop = None
    if mode == "retest" and dynamic is None and item_codes:
        # 送信の未実施の主な理由（3 要素。実行は止めず、静的の再検査を続ける）
        ordered = reasons.book().sort(item_codes)
        stop = reasons.book().stop(ordered[0], impact=consent_mod.RETEST_STATIC_ONLY_IMPACT, others=ordered[1:])
        if "CUSTOMER_DYNAMIC_UNSUPPORTED" in ordered:
            display.append(fixedtext.get("FT-M.customer"))
        elif "PROD_UNSUPPORTED" in ordered:
            display.append(fixedtext.get("FT-M.production"))
        display.extend(reasons.display_lines(stop))
    entry = common.entry_spelling(deps, run_id)
    next_steps = []
    if attended == "interactive":
        step = "retest" if mode == "retest" else "approve"
        next_steps.append(output.bash_next(entry, "ask make --run %s --step %s" % (run_id, step)))
    data = {
        "plan_hash": plan["plan_hash"],
        "plan_file": safe_io.to_slash(loc.path(rel)),
        "mode": mode,
        "body": plan["body"],
        "intel": intel,
        "dynamic": None
        if dynamic is None
        else {
            "env_id": dynamic["env_id"],
            "class": dynamic["class"],
            "count": dynamic["count"],
            "expected_s": dynamic["expected_s"],
            "deadline_s": dynamic["deadline_s"],
            "bash_timeout_ms": dynamic["bash_timeout_ms"],
            "ownership_first": dynamic["ownership_first"],
        },
        "variants": [{"label": item["label"], "plan_hash": item["plan_hash"], "count": len(item["finding_ids"])} for item in plan["variants"]],
        "deferred": deferred,
        "excluded": excluded,
        "retention_proposals": proposals,
        "harness_note": harness_note(common.permission_mode(deps, run_id)),
    }
    return output.envelope(cmd, run_id, 0, stop=stop, reasons=item_codes, display=display, next_=next_steps, data=data)


def load_plan(deps, state, run_id):
    """登録簿と照合した plan.json（形と plan_hash も確かめる）。(plan か None, 状態, Location)"""
    loc = common.location(deps, state)
    plan, status = common.read_registered(deps, loc, common.run_rel(run_id, "plan.json"))
    if status != registry.FILE_OK:
        return None, status, loc
    if validate_plan(plan) or plan.get("run_id") != run_id or plan.get("target_key") != state.get("target_key"):
        return None, "invalid", loc
    return plan, registry.FILE_OK, loc


def main(argv, deps=None):
    """B14 `plan make --run <R>`"""
    deps = deps_mod.ensure(deps)
    values = common.parse_argv(argv, ["plan", "make"], [("--run", schema.RUN_ID)])
    return output.emit(make(deps, values["--run"]))
