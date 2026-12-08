# 報告書 2 ファイルの生成（08-impl-contracts の 2.3・3.2 の B28・3.4・4.3、spec 7.4・7.5・8.3・8.5、付録 F の F-4・F-6・F-7・F-9、
#   SC-12・SC-14・INV-11・INV-13・INV-19・INV-50、AC-16・AC-17・AC-29・AC-42・AC-43・AC-49・AC-50、LD-01・LD-10・LD-19・LD-27）
# - B28 `report render --run <R>`: 指摘台帳の今の状態・この実行の記録・作業フォルダの材料から、
#   {対象フォルダ}/reports/{run_id}/summary.md（要約。共有しやすい形。コード・所在・再現手順を含めない。50 行以内）と
#   detail.md（詳細。取扱注意。ヘッダ → 冒頭の注記 → 1 要約 → 2 実施概要 → 3 指摘一覧 → 4 指摘詳細 → 5 網羅の状況 →
#   6 撤回・受容 → 7 付録）を作る。台帳は変えない（実行記録に report_rendered の出来事を 1 行足すだけ）
# - 数値・ID・版・引用はスクリプトの出力（台帳・実行記録・登録簿と照合した記録・知識資産）だけを使う。総合判定の語を出さない。
#   判定不能・未実施・未照合を「該当なし」「解消」と書かない（INV-13）。理由コードは詳細にだけ出し、一覧には先頭 1 件の短い表示
# - Cowork（state.json の surface の面が cowork か基点が work）の retest は、動的確認を「未実施（この版の範囲外）」と書き
#   （OUT_OF_RELEASE_SCOPE の細目 cowork_dynamic）、B19 が照会しなかった顧客の資産の依存（細目 egress_tls_relay）も数える
#   （12-desktop-cowork-design の 3.7・LD-119）
# - 固定文は fixed-texts.json の逐語（core/fixedtext）。対象由来・エージェント・利用者の文は mask.py で伏せてから、
#   コードブロックに入れるか記号を逃がして埋め込む。書く前に 2 ファイルの全体をもう一度走査し、伏せ残しがあれば全体を伏せる（INV-11）
# - 台帳か実行記録の連鎖が登録簿と一致しなければ検査不能（終了コード 12。INV-50）。報告書は書かない
# - 次の手順: audit・retest は tree verify（B30）、report-only は session end（B31）〔3.4〕
#
# 読む材料（無い・読めないものは「記録なし」と書き、黙って省かない）:
#   state.json（args・hook・attended）・登録簿と照合した scope.json・consent.json・runs/<R>/plan.json（scope の読み手を使う）・
#   台帳（ledger.jsonl）と断片（evidence/。ハッシュを照合）・この実行の実行記録（ledger_ingest・retest_selected・
#   acceptance_checked・probe_capability の出来事）・作業フォルダの tmp/ の preflight.json（B05）・inventory.json（B15）・
#   intel-deps.json（B18）・intel-results.json（B19）・work.json（B16）・知識資産（観点表・出典一覧）と参照資料の鮮度
#   （refresh/refresh_scan の freshness_summary。期限切れでも止めない〔LD-27〕）
# - 取り込みの終わっていない packet（H-1。LD-131 の補いの (c)）: 発行済み（work.json）で実行記録に取り込みの終わり（ok か blocked）
#   が無い packet は、作業フォルダの packets/ の packet の観点とファイルを、上限の未判定（_limit_records）と同じ形で未判定にする
#   （その段は SKIPPED〔取り込みの終わっていない packet〕、観点は「異常なし」にしない）。冒頭の注記に件数、詳細の冒頭に一覧を出す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timezone

import scope as scope_common
from core import BBError, fixedtext, jsonio, knowledge, output, paths, reasons, safe_io, schema, surface, window
from core import deps as deps_mod
from inventory import inventory as inventory_mod
from inventory import work as work_mod
from ledger import acceptance, coverage, severity, state_map
from ledger import ledger as ledger_mod
from refresh import refresh_scan
from report import mask
from runlog import run_log
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard

CMD = "report render"
REPORTS_DIR = "reports"
SUMMARY_NAME = "summary.md"
DETAIL_NAME = "detail.md"
SUMMARY_MAX_LINES = 50
TOP_N = 3
IDS_SHOWN = 3
EVENT_NAME = "report_rendered"
TMP_MAX_BYTES = 256 * 1024 * 1024
MASKED_SLOT = "{{masked_count}}"
# 作業フォルダの tmp/ のほかの担当の出力（名前と schema は書き手のモジュールの定数と同じ）
TMP_DOCS = {
    "preflight": ("preflight.json", "bb.preflight/1"),  # preflight/preflight.py の RECORD_NAME・SCHEMA
    "inventory": (inventory_mod.INVENTORY_FILE, inventory_mod.SCHEMA),
    "intel_deps": ("intel-deps.json", "bb.intel-deps/1"),  # intel/lockfile.py の DEPS_FILE・DEPS_SCHEMA
    "intel_results": (ledger_mod.INTEL_RESULTS_FILE, ledger_mod.INTEL_RESULTS_SCHEMA),
    "work": ("work.json", "bb.work/1"),  # inventory/work.py の WORK_FILE・SCHEMA
}

# ---- 表示のラベル（内部の符号は日本語のラベルだけで出す〔F-7〕）----

ASSET_LABELS = {"self": "自身", "company": "自社", "customer": "顧客（受託開発先）"}
# 顧客の資産の網羅の行（AC-48・LD-76 の (2)。audit と retest の両方。版を約束しない形）。detail の 5 部の 3 要素の影響は、一覧が
# null なので場面の文（retest は計画〔B14〕と同じ scope/consent.py の文、audit は下の文）
CUSTOMER_DYNAMIC_LINE = "顧客の動的確認: 未対応"
CUSTOMER_DYNAMIC_AUDIT_IMPACT = "動的確認を行わず、静的・依存・設定の診断だけを行う"
# Cowork の網羅の行（12 の 3.7・LD-119 の (1)(3)。原則 6: 未実施を「解消」と書かない）。面は state.json の surface（B03 の
# surface.decide の結果）、動的確認の可否は core/surface.py の dynamic_allowed。retest で Cowork のときだけ出す
RELEASE_SCOPE_CODE = "OUT_OF_RELEASE_SCOPE"
RELEASE_SCOPE_RESULT = "未実施（この版の範囲外）"
COWORK_DYNAMIC_DETAIL = "cowork_dynamic"
COWORK_DYNAMIC_LINE = "Cowork の動的確認: " + RELEASE_SCOPE_RESULT
COWORK_DYNAMIC_NEXT = "動的確認は Claude Code の CLI か Desktop の Code の面で行う"  # probe/__init__.py の COWORK_DYNAMIC_NEXT と同じ文
# B19 が Cowork の顧客の資産で照会しなかった依存（intel/intel_net.py の RELEASE_SCOPE_STATUS・EGRESS_DETAIL・EGRESS_HOLD_NEXT）
INTEL_WITHHELD_STATUS = "out_of_release_scope"
COWORK_EGRESS_DETAIL = "egress_tls_relay"
COWORK_EGRESS_NEXT = "顧客の資産の依存の照会は Claude Code の CLI か Desktop の Code の面で行う"
INTEL_WITHHELD_LABEL = "照会していない依存（Cowork の顧客の資産）"
# 面の判定の記録が無い実行（B03 の前・面を記録しない版の B03）の面と基点の種類（probe・intel の NO_SURFACE と同じ）
NO_SURFACE = (surface.UNKNOWN, "home")
# 顧客の承諾の記録の役割の符号の表示名（表示だけ。記録と封筒の値は変えない）。access_admin・delegate は scope/ask.py の ③ の
# 選択肢と references/ops/consent-template.md の 4 章の語、operator（scope/consent.py の VERIFIED_BY_ROLE）は同じ文書の「受託側
# （利用者）」。一覧に無い符号はそのまま出さない
ROLE_LABELS = {"access_admin": "顧客のアクセス管理者", "delegate": "委任を受けた顧客の担当者", consent_mod.VERIFIED_BY_ROLE: "受託側（利用者）"}
ROLE_NOT_LISTED = "一覧に無い値（承諾の記録を確かめてください）"
# scope/consent.py の period_text の先頭の語（詳細の「- 期間:」の見出しと重ねない）
PERIOD_WORD = "期間 "
AREA_LABELS = {"static": "静的", "deps": "依存", "config": "設定"}
MODE_LABELS = {"audit": "診断（audit）", "retest": "再確認（retest）"}
REPORT_ONLY_LABEL = "報告書の再生成（report-only）"
EXPOSURE_LABELS = {"public_unauth": "公開・認証不要", "public_auth": "公開・認証あり", "internal": "内部", "unknown": "不明"}
DATA_LABELS = {"personal": "個人情報", "credential": "認証情報", "payment": "決済", "other": "その他", "unknown": "不明"}
IPA_RISK_LABELS = {"high": "高", "mid": "中", "low": "低"}
IPA_MODE_LABELS = {"active": "能動", "passive": "受動"}
STRICT_LABELS = {"exposure": "露出", "data_class": "扱うデータ"}
VERSION_LABELS = {"verified": "確認済み", "declared": "申告のみ（版は未検証）", "unverifiable": "確認不能"}
BASIS_LABELS = {
    "seed_match": "seed の一致（経路は未追跡）",
    "dataflow_traced": "入力から処理までの経路を、照合した引用で追跡",
    "outside_seed": "seed の外で見つけた候補（所在つき）",
    "advisory_match": "依存の助言と名前・版が一致",
    "verifier_confirm": "検証（finding-verifier）で確認",
    "verifier_downgrade": "検証で確度を下げた",
    "verifier_needs_human": "検証で人の確認が要るとされた",
    "regression": "再確認（retest）の結果",
}
DECISION_LABELS = {"confirm": "確認", "withdraw": "撤回", "downgrade": "確度を下げる", "needs_human": "人の確認が要る"}
GATE_LABELS = {"pass": "通過", "fail": "不通過", "unknown": "不明", "n_a": "対象外"}
RAISED_LABELS = {"kev": "KEV 掲載（悪用の報告あり）", "epss": "EPSS の値あり"}
WHO_LABELS = {"static": "開発の担当者", "config": "開発と運用の担当者", "deps": "依存関係を管理する開発の担当者"}
WHEN_LABELS = {
    "critical": "直ちに",
    "high": "次のリリースまで",
    "medium": "計画的に（次の改修の機会）",
    "low": "余裕のあるときに",
    "unclassified": "人が重大度を決めてから",
    "unrated": "人が重大度を決めてから",
}
UNSEEN_LABELS = {
    "static": "コードの静的な読解に基づきます。実行時の設定・データ・前段の防御（WAF など）は見ていません",
    "config": "設定ファイルの記述に基づきます。実環境の設定の状態は見ていません",
    "deps": "依存の記録の名前と版の一致に基づきます。実際に呼ばれる経路（到達性）は確かめていません",
}
EVIDENCE_LABELS = {
    "none": "保存していません（秘密の形の検出などは値を残しません）",
    "missing": "ファイルがありません（保持の期限で削除済みの可能性があります）",
    "mismatch": "ハッシュが台帳と一致しないため、載せません",
    "too_large": "2 KiB を超えるため、載せません",
    "unreadable": "読めないため、載せません",
}
SEVERITY_ROWS = ("critical", "high", "medium", "low", "unclassified", "unrated")
MAIN_SEVERITIES = ("critical", "high", "medium", "low")
STATE_COLUMNS = ("open", "fix_pending", "fixed", "accepted")
LISTED_STATES = ("open", "fix_pending", "fixed")
ACTIVE_STATES = ("open", "fix_pending")
CONTRACT_ITEMS = ("個人データの扱い", "契約終了時の返却と削除")  # scope/consent.py の contract_warnings の項目名
LANG_FENCES = {"python": "python", "javascript": "javascript", "typescript": "typescript", "vue": "vue", "csharp": "csharp"}
VERSION_ASSETS = (
    ("viewpoints", "観点表"),
    ("standards", "基準対応"),
    ("compromised", "既知の侵害版の一覧"),
    ("dynamic-classes", "動的確認のクラス表"),
    ("sources", "出典一覧"),
)

# ---- 固定の文（固定文の ID を持たない、本モジュールの決まった言い回し）----

HOOK_NOTE = "フック未稼働。書き込みは事後検出のみ"  # evidence/report-structure.md の 2 章・3.4 の 2
TOOLS_TEXT = "併用ツールなし。静的レビューは AI の読解（手動レビュー相当）"  # F-6・spec 4.9
CVSS_LEGEND = "この版は CVSS の自己評価を出しません"  # F-6・AC-49
DETECTION_NOTE = "秘密と個人情報の検出は既知の形式に限ります。形式の外の値は伏せられないことがあります"  # AC-17・masking.md
IMPACT_NOTE = "確かめていない影響は断定しません。業務への影響は、対象の利用者と扱うデータに照らして人が確かめてください"
BENCH_NOTE = "観点ごとの誤検知率の実測（誤検知ベンチ）は、この報告書に含みません（ベンチ未測定として扱います）"
MANUAL_NOTE = "手動確認の観点表を参照"  # AC-50・F-6
OUT_OF_SCOPE_RESULT = "判定不能（範囲外）"  # spec 8.2 の P3・AC-50
NOT_REVIEWED_RELEASE = "対象外"  # 観点表の版区分「対象外」（本プラグインの診断の対象にしない）
DNP_IMPACT = "静的な再検査では検出条件が消えており、修正は入っている見込みです。ただし動的な再確認が済むまで「修正確認済み」にしません"
PENDING_FILES_SHOWN = 10  # 詳細の冒頭の、取り込みの終わっていない packet のファイルの表示の上限（残りは件数）
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")


# ---- 材料の読み込み ----


def _tz(deps):
    return deps.local_tz or timezone.utc


def _local_date(text, tz):
    if not isinstance(text, str) or not text:
        return "日付不明"
    if len(text) == 10:
        return text
    try:
        return jsonio.parse_iso_utc(text).astimezone(tz).date().isoformat()
    except jsonio.JsonError:
        return "日付不明"


def _local_time(moment, tz):
    local = moment.astimezone(tz)
    offset = local.strftime("%z") or "+0000"
    return "%s（UTC%s:%s）" % (local.strftime("%Y-%m-%d %H:%M"), offset[:3], offset[3:5])


def _read_tmp(deps, run_id, key):
    """作業フォルダの tmp/ のほかの担当の出力。(文書か None, 状態: ok・missing・invalid)"""
    name, schema_name = TMP_DOCS[key]
    path = os.path.join(paths.tmp_dir(deps, run_id), name)
    try:
        doc = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=TMP_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, "invalid"
    if doc is None:
        return None, "missing"
    if not isinstance(doc, dict) or doc.get("schema") != schema_name or doc.get("run_id") != run_id:
        return None, "invalid"
    return doc, "ok"


def _evidence(ctx, finding):
    """台帳の断片（evidence/{finding_id}/{sha256}.txt）。(本文か None, 状態)。ハッシュが台帳と一致するものだけを使う"""
    snippet = finding.get("snippet")
    if not isinstance(snippet, dict):
        return None, "none"
    path = ledger_mod.evidence_path(ctx, finding["finding_id"], snippet["evidence_id"])
    try:
        data = safe_io.read_bytes(path, base=ctx.target_dir, max_bytes=ledger_mod.SNIPPET_MAX_BYTES, missing_ok=True)
    except safe_io.SafeIOError as exc:
        return None, ("too_large" if exc.kind == "too_large" else "unreadable")
    if data is None:
        return None, "missing"
    if jsonio.sha256_hex(data) != snippet.get("sha256"):
        return None, "mismatch"
    try:
        return data.decode("utf-8"), "ok"
    except UnicodeDecodeError:
        return None, "unreadable"


def _previous_report(ctx, run_id):
    names = [name for name in safe_io.listdir(ctx.path_of(REPORTS_DIR)) if schema.is_run_id(name) and name != run_id]
    return max(names) if names else None


def _entry(deps, run_id):
    """next の命令の ENTRY（窓の印の綴り。無ければこの木の実体パス）。命令に入れられない文字を含めば None"""
    entry = scope_common.entry_spelling(deps, run_id)
    if not isinstance(entry, str) or any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _asset_versions():
    out = []
    for name, label in VERSION_ASSETS:
        try:
            doc = knowledge.load(name)
        except BBError:
            out.append((label, "読めません"))
            continue
        version = doc.get("asset_version")
        text = str(version) if version not in (None, "") else "版の記載なし"
        if isinstance(doc.get("last_updated"), str) and doc["last_updated"]:
            text += "（%s）" % doc["last_updated"]
        out.append((label, text))
    return out


def surface_of(state, base_kind=None):
    """B03 の面の判定の記録（state.json の surface。surface.decide の結果）の (面の名前, 基点の種類)。無ければ NO_SURFACE。
    base_kind（collect が core/paths.py の base_kind で起動した venv の場所から求めた基点の種類）が work なら、記録によらず
    基点は work（probe.surface_of と同じ規則）"""
    record = state.get("surface") if isinstance(state, dict) else None
    if isinstance(record, dict) and not schema.validate(record, schema.SURFACE_RECORD):
        name, base = record["name"], record["base"]
    else:
        name, base = NO_SURFACE
    if base_kind == "work":
        base = "work"
    return name, base


def cowork_dynamic_off(state, base_kind=None):
    """Cowork（面が cowork か基点が work）で、動的確認を始めない面か（判定は core/surface.py の dynamic_allowed。面の表を
    読めないときは、送信路も送らないので始めない側〔未実施〕として書く）。Cowork でなければ偽"""
    name, base = surface_of(state, base_kind)
    if name != "cowork" and base != "work":
        return False
    try:
        return not surface.dynamic_allowed(surface.load_profiles(), name, base)
    except surface.SurfaceError:
        return True


def pending_packets(deps, run_id, work, events):
    """H-1 の (c): 取り込みの終わっていない packet（inventory/work.py の outstanding）と、その範囲。観点は packet のファイルの
    viewpoint_ids（候補の観点を含む）、ファイルは packet の files のパス。packet のファイルを読めないときは、観点を None（報告書が
    その段の観点すべてで補う）、ファイルを作業の状態の files にする"""
    out = []
    for item in work_mod.outstanding(work, events):
        packet = ledger_mod.load_packet(deps, run_id, item["id"])
        if packet is None:
            out.append(dict(item, viewpoints=None))
            continue
        files = [entry["path"] for entry in packet.doc.get("files") or [] if isinstance(entry, dict) and isinstance(entry.get("path"), str)]
        out.append(dict(item, viewpoints=sorted(packet.viewpoint_ids), files=files or item["files"]))
    return out


def collect(deps, run_id):
    """報告書の材料を読む（書き込みなし）。台帳か実行記録の連鎖が一致しなければ ChainBroken（終了コード 12）"""
    state = window.load_state(deps, run_id)
    if state.get("mode") not in ("audit", "retest"):
        raise BBError("report render は audit と retest だけで使います", exit_code=2)
    ctx = run_log.target_context(deps, run_id, state)
    view = ledger_mod.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(ledger_mod.LEDGER_NAME, view, "指摘台帳")
    loaded = run_log.load(deps, ctx)
    if loaded["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(run_log.rel_path(run_id), loaded, "実行記録")
    tz = _tz(deps)
    now = deps.now()
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    scope_doc, scope_status, loc = scope_guard.load_scope(deps, state)
    consent_doc, consent_status = consent_mod.load_consent(deps, loc)
    plan_doc, plan_status, _loc = plan_mod.load_plan(deps, state, run_id)
    findings = [view["findings"][fid] for fid in view["order"]]
    tmp = {}
    tmp_status = {}
    for key in TMP_DOCS:
        tmp[key], tmp_status[key] = _read_tmp(deps, run_id, key)
    try:
        sources = knowledge.items("sources")
    except BBError:
        sources = []
    table = severity.load()
    today = now.astimezone(tz).date()
    return {
        "run_id": run_id,
        "ctx": ctx,
        "state": state,
        "args": args,
        "mode": state["mode"],
        "report_only": args.get("report_only") is True,
        "now": now,
        "today": today,
        "tz": tz,
        "asset_class": ctx.asset_class or (scope_doc or {}).get("asset_class"),
        "scope": scope_doc,
        "scope_status": scope_status,
        "consent": consent_doc,
        "consent_status": consent_status,
        "plan": plan_doc,
        "plan_status": plan_status,
        "findings": findings,
        "ledger_rows": view["count"],
        "evidence": dict((finding["finding_id"], _evidence(ctx, finding)) for finding in findings),
        "events": loaded["events"],
        "header": loaded["header"],
        "collation": loaded["collation"],
        "capability": run_log.capability_of(loaded),
        "tmp": tmp,
        "tmp_status": tmp_status,
        # 取り込みの終わっていない packet（H-1 の (c)。作業の状態と実行記録の取り込みの出来事から）
        "pending": pending_packets(deps, run_id, tmp["work"], loaded["events"]),
        "freshness": refresh_scan.freshness_summary(today),
        "viewpoints": knowledge.items("viewpoints"),
        "sources": sources,
        "asset_versions": _asset_versions(),
        "decision_notices": list(table.notices),
        "decision_status": table.status,
        "plugin_version": paths.plugin_version(),
        "previous_report": _previous_report(ctx, run_id),
        "attended": scope_common.attended_value(state),
        "permission_mode": scope_common.permission_mode(deps, run_id),
        "entry": _entry(deps, run_id),
        # 起動した venv の場所から求めた基点の種類（home・work・None。Cowork の網羅の行の判定だけに使う）
        "base_kind": paths.base_kind(deps),
    }


# ---- 文の部品 ----


def _join(items, sep="・"):
    return sep.join(item for item in items if item)


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _dict(value):
    """ほかの担当の出力の欄（形が違えば空として扱う。黙って値を作らない）"""
    return value if isinstance(value, dict) else {}


def _line_numbers(value, limit=10):
    if not isinstance(value, list):
        return ""
    return _join("%d" % item for item in value[:limit] if isinstance(item, int) and not isinstance(item, bool))


def role_label(code):
    """顧客の承諾の記録の役割の表示名。記録が無ければ「記録なし」、一覧に無い符号はそのまま出さない"""
    if not isinstance(code, str) or not code:
        return "記録なし"
    return ROLE_LABELS.get(code, ROLE_NOT_LISTED)


def period_label(text):
    """承諾の期間の文（consent.period_text）から、見出しと重なる先頭の「期間 」を除いたもの"""
    return text[len(PERIOD_WORD) :] if isinstance(text, str) and text.startswith(PERIOD_WORD) else text


class Report(object):
    """材料から 2 ファイルの本文を作る（純粋。書き込みなし）"""

    def __init__(self, m):
        self.m = m
        self.smap = state_map.load()
        self.book = reasons.book()
        self.today = m["today"]
        self.tz = m["tz"]
        self.vp = dict((item.get("id"), item) for item in m["viewpoints"] if isinstance(item, dict))
        views = [self._view(finding) for finding in m["findings"]]
        views.sort(key=lambda view: severity.priority_key(view["finding"]))
        self.views = views
        self.listed = [view for view in views if view["state"] in LISTED_STATES]
        waiting_ids = set(view["id"] for view in self.listed if view["state"] == "open" and view["confidence"] == "tentative")
        self.waiting = [view for view in self.listed if view["id"] in waiting_ids]
        self.confirmed = [view for view in self.listed if view["id"] not in waiting_ids]
        self.active = [view for view in self.listed if view["state"] in ACTIVE_STATES]
        self.accepted = [view for view in views if view["state"] == "accepted"]
        self.withdrawn = [view for view in views if view["state"] == "withdrawn"]
        self.expired = [view for view in views if view["note"] == "acceptance_expired"]
        self.tentative = [view for view in self.listed if view["confidence"] == "tentative"]
        self.indeterminate = [view for view in self.listed if (view["regression"] or {}).get("result") == "indeterminate"]
        hook = m["state"].get("hook")
        self.hook_confirmed = isinstance(hook, dict) and hook.get("status") == "confirmed"
        record = m["tmp"]["preflight"] or {}
        self.k_notes = [ft for ft in ("FT-K1", "FT-K2") if ft in (record.get("report_notes") or [])]
        # 取り込みの終わっていない packet（H-1 の (c)。網羅の前に読む）
        self.pending = [item for item in m.get("pending") or [] if isinstance(item, dict) and isinstance(item.get("id"), str)]
        self.coverage = self._coverage()
        # Cowork の retest は動的確認をしない（U12。網羅の行に「未実施（この版の範囲外）」を出す）
        self.cowork_dynamic = self.coverage["kind"] == "retest" and cowork_dynamic_off(m["state"], m.get("base_kind"))
        self.customer = self._customer()
        self.groups = self._groups()

    # ---- 指摘の見方 ----

    def _codes(self, codes):
        usable = []
        for code in codes or []:
            if isinstance(code, str) and self.book.is_known(code) and self.book.get(code)["since"] == reasons.RELEASE and code not in usable:
                usable.append(code)
        return self.book.sort(usable) if usable else []

    def _view(self, finding):
        state, note = self.smap.effective_state(finding, self.today)
        regression = finding.get("last_regression") if isinstance(finding.get("last_regression"), dict) else None
        return {
            "finding": finding,
            "id": finding["finding_id"],
            "state": state,
            "note": note,
            "display": self.smap.display(finding, self.today, self.tz),
            "confidence": finding["confidence"]["level"],
            "level": finding["severity"]["level"],
            "area": finding["area"],
            "regression": regression,
            "codes": self._codes((regression or {}).get("reasons")),
            "viewpoint": self.vp.get(finding["class"]["viewpoint_id"]) or {},
        }

    def _vp_title(self, view):
        return view["viewpoint"].get("title") or view["finding"]["class"]["viewpoint_id"]

    def _what(self, code):
        return self.book.get(code)["what"]

    def _next(self, code):
        return self.book.get(code)["next"]

    def _dnp(self, view):
        regression = view["regression"] or {}
        return regression.get("result") == "indeterminate" and "DYNAMIC_NOT_PERFORMED" in view["codes"] and regression.get("static_outlook") == "likely_resolved"

    def status_text(self, view):
        """一覧の状態欄（写像表の表示。判定不能は先頭 1 件の短い表示を足す。DYNAMIC_NOT_PERFORMED は静的所見を足す）"""
        text = view["display"]
        regression = view["regression"] or {}
        if self._dnp(view):
            return text + "・静的所見: 解消の見込み"
        if regression.get("result") == "indeterminate" and view["codes"]:
            return text + "・" + self._what(view["codes"][0])
        return text

    # ---- 網羅の状況 ----

    def _records(self):
        return coverage.merge_records(self.m["events"])

    def _area_skips(self, areas, records):
        m = self.m
        work = m["tmp"]["work"]
        inventory = m["tmp"]["inventory"]
        skips = {}
        limited_areas = set()
        if isinstance(inventory, dict) and inventory.get("complete") is False:
            limited_areas.update(areas)
        if isinstance(work, dict) and isinstance(work.get("limit"), dict):
            for packet in work.get("packets") or []:
                if isinstance(packet, dict) and packet.get("status") == "incomplete" and packet.get("area") in areas:
                    limited_areas.add(packet["area"])
        intel = (m["plan"] or {}).get("intel") or {}
        pending_areas = set(item.get("area") for item in self.pending)
        for area in areas:
            if area in limited_areas:
                skips[area] = "limit_exceeded"
                continue
            # H-1 の (c): 取り込みの終わっていない packet のある段は「実施済み」としない（SKIPPED〔取り込みの終わっていない packet〕）
            if area in pending_areas:
                skips[area] = coverage.NOT_INGESTED
                continue
            # 依存の段は、照会の失敗の記録（依存の packet の取り込みで足したもの）があれば「実施済み」としない
            # （SKIPPED〔照会の失敗。影響 N 件〕。LD-74 の (1)）
            failed = coverage.lookup_failed_area(records) if area == "deps" else None
            if failed is not None:
                skips[area] = failed
                continue
            # 選んだ診断の種類でも、その種類の観点に判定の記録が 1 件も無ければ「実施済み」としない
            if any(area in ((self.vp.get(vid) or {}).get("areas") or []) for vid in records):
                continue
            if area == "deps" and (intel.get("query") is not True or m["tmp"]["intel_results"] is None):
                skips[area] = "not_queried"
            else:
                skips[area] = "undetermined"
        return skips

    def _limit_records(self, records, skips):
        """上限で止めた段（limit_exceeded）の観点すべてに、未判定の記録（limit_exceeded）を 1 件ずつ足した写しと、足した観点の
        ID の集合（LD-79 の (5)）。同じ段のほかの packet が「異常なし」を記録していても、未完了の packet の分を黙って
        「異常なし」にしない（指摘ありは一部未判定、それ以外は未実施）。元の records は変えない"""
        limited = set(area for area, reason in skips.items() if reason == "limit_exceeded")
        if not limited:
            return records, set()
        merged = dict((vid, list(entries)) for vid, entries in records.items())
        added = set()
        for vid, item in self.vp.items():
            if limited.intersection(item.get("areas") or []):
                merged.setdefault(vid, []).append({"result": "blocked", "reason": "limit_exceeded"})
                added.add(vid)
        return merged, added

    def _pending_records(self, records):
        """H-1 の (c): 取り込みの終わっていない packet の観点（packet のファイルの viewpoint_ids。読めなければその段の観点すべて）に、
        未判定の記録（not_ingested）を 1 件ずつ足した写しと、足した観点の ID の集合。同じ観点にほかの packet の「異常なし」が
        あっても、取り込んでいない packet の分を黙って「異常なし」にしない（_limit_records と同じ形。指摘ありは一部未判定、それ
        以外は未実施）。元の records は変えない"""
        if not self.pending:
            return records, set()
        merged = dict((vid, list(entries)) for vid, entries in records.items())
        added = set()
        for item in self.pending:
            vids = item.get("viewpoints")
            if not isinstance(vids, list):
                vids = [vid for vid, info in self.vp.items() if item.get("area") in (info.get("areas") or [])]
            for vid in vids:
                if isinstance(vid, str) and vid not in added:
                    merged.setdefault(vid, []).append({"result": "blocked", "reason": coverage.NOT_INGESTED})
                    added.add(vid)
        return merged, added

    def _coverage(self):
        m = self.m
        if m["mode"] == "retest":
            return self._retest_coverage()
        areas = [] if m["report_only"] else [area for area in coverage.AREAS if area in (m["args"].get("areas") or [])]
        records = self._records()
        skips = self._area_skips(areas, records)
        records, limited = self._limit_records(records, skips)
        records, waiting = self._pending_records(records)
        closure = coverage.closure(m["viewpoints"], areas, records, area_skips=skips, mode="audit")
        for row in closure["rows"]:
            blocked = row.get("blocked_reasons") or []
            # 上限で止めた段の観点の未実施は、ほかの未判定の理由より上限を先に示す（「未実施（診断全体の上限で未完了）」）
            if row["viewpoint_id"] in limited and row["result"] == "not_performed" and "limit_exceeded" in blocked:
                row["reason"] = "limit_exceeded"
            # 取り込みの終わっていない packet の観点の未実施は、上限の次に先に示す（H-1 の (c)）
            elif row["viewpoint_id"] in waiting and row["result"] == "not_performed" and coverage.NOT_INGESTED in blocked:
                row["reason"] = coverage.NOT_INGESTED
        return {
            "kind": "audit",
            "areas": areas,
            "skips": skips,
            "area_status": coverage.area_status(areas, skips),
            "rows": closure["rows"],
            "fixed_notes": closure["fixed_notes"],
            "not_performed": closure["not_performed"],
            "unknown": closure["unknown_viewpoints"],
            "partial": [row for row in closure["rows"] if row.get("partial")],
            "annotated": closure["annotated"],
        }

    def _retest_coverage(self):
        selected = None
        for event in self.m["events"]:
            if event.get("name") == "retest_selected" and isinstance(event.get("finding_ids"), list):
                selected = [fid for fid in event["finding_ids"] if isinstance(fid, str)]
        by_id = dict((view["id"], view) for view in self.views)
        items = []
        for fid in selected or []:
            view = by_id.get(fid)
            regression = (view or {}).get("regression") or {}
            if view is None:
                items.append({"id": fid, "view": None, "performed": False, "result": None, "text": "台帳に無い指摘"})
            elif regression.get("run_id") == self.m["run_id"]:
                items.append({"id": fid, "view": view, "performed": True, "result": regression.get("result"), "text": self.regression_label(view)})
            else:
                items.append({"id": fid, "view": view, "performed": False, "result": None, "text": "未実施（この実行の判定の記録なし）"})
        pending = [item for item in items if not item["performed"] or item["result"] == "indeterminate"]
        closure = coverage.closure(self.m["viewpoints"], [], {}, mode="audit")
        return {
            "kind": "retest",
            "selected": selected,
            "items": items,
            "pending": pending,
            "fixed_notes": closure["fixed_notes"],
            "rows": [],
            "not_performed": [],
            "unknown": [],
            "partial": [],
            "annotated": selected is None or not selected or bool(pending),
        }

    def coverage_line(self, where=None):
        """網羅の状況の 1 行。where は一覧の置き場所の案内（要約では詳細の冒頭、詳細の冒頭では下）"""
        cov = self.coverage
        if cov["kind"] == "retest":
            if not cov["selected"]:
                return "網羅の状況: 注記付き（再確認の対象の記録がありません）"
            judged = sum(1 for item in cov["items"] if item["performed"] and item["result"] != "indeterminate")
            undetermined = sum(1 for item in cov["items"] if item["result"] == "indeterminate")
            missing = sum(1 for item in cov["items"] if not item["performed"])
            state = "注記付き" if cov["annotated"] else "完了"
            return "網羅の状況: %s（再確認の対象 %d 件: 判定 %d 件・判定不能 %d 件・未実施 %d 件）" % (state, len(cov["items"]), judged, undetermined, missing)
        if not cov["annotated"]:
            return "網羅の状況: 完了"
        parts = ["未実施 %d 件" % len(cov["not_performed"])]
        if cov["partial"]:
            parts.append("一部未判定 %d 件" % len(cov["partial"]))
        if cov["unknown"]:
            parts.append("観点表に無い判定の記録 %d 件" % len(cov["unknown"]))
        if where:
            return "網羅の状況: 注記付き（%s。%s）" % (_join(parts), where)
        return "網羅の状況: 注記付き（%s）" % _join(parts)

    def reason_label(self, row):
        code = row.get("reason")
        if code == "area_not_selected" and self.m["report_only"]:
            return "この実行は報告書の再生成で、診断をしていない"
        return coverage.reason_label(code) if code else "理由の記録なし"

    def row_result(self, row):
        result = row["result"]
        if result == "not_performed":
            return "未実施（%s）" % self.reason_label(row)
        if result == "unsupported" and row.get("release") == NOT_REVIEWED_RELEASE:
            return "対象外（本プラグインの診断の対象にしない）"
        return coverage.LABELS.get(result, result)

    def row_group(self, row):
        result = row["result"]
        if result == "unsupported":
            return MANUAL_NOTE
        group = coverage.REPORT_GROUPS.get(result, result)
        if result == "not_performed":
            return "SKIPPED（%s）" % self.reason_label(row)
        if row.get("partial"):
            return group + "（一部未判定）"
        return group

    # ---- 顧客 ----

    def _customer(self):
        m = self.m
        if m["asset_class"] != "customer":
            return None
        block = (m["scope"] or {}).get("customer") or {}
        consent = m["consent"]
        if consent is not None:
            state = consent_mod.period_state(consent, self.today)
            word = "承諾あり（期間内）" if state is None else "承諾あり（期間外）"
            period = consent_mod.period_text(consent, self.today)
            names = consent_mod.contract_warnings(consent)
        else:
            word = "承諾の記録なし"
            period = "未記録"
            names = list(CONTRACT_ITEMS)
        name = block.get("name") or ((consent or {}).get("customer") or {}).get("name") or "名前の記録なし"
        return {
            "name": name,
            "word": word,
            "period": period,
            "document_ref": (consent or {}).get("document_ref") or "記録なし",
            "approver_role": role_label((consent or {}).get("approver_role")),
            "verified_by_role": role_label((consent or {}).get("verified_by_role")),
            "warnings": names,
            "ft_w": consent_mod.warning_line(names) if names else None,
        }

    # ---- 冒頭の注記 ----

    def freshness_line(self):
        fresh = self.m["freshness"] or {}
        line = "参照資料の鮮度: 最も古い確認日 %s・期限切れ %d 件" % (fresh.get("oldest_reviewed") or "不明", _count(fresh.get("expired")))
        if _count(fresh.get("invalid")):
            line += "・欄の不正 %d 件" % fresh["invalid"]
        if fresh.get("asset_errors"):
            line += "・読めない資産 %d 件" % len(fresh["asset_errors"])
        return line

    def limit_info(self):
        work = self.m["tmp"]["work"]
        inventory = self.m["tmp"]["inventory"]
        if isinstance(work, dict) and isinstance(work.get("limit"), dict):
            limit = work["limit"]
            return "診断全体の上限（%s）で止めたため、packet %d 件が未完了です" % (limit.get("label") or "上限", _count(limit.get("incomplete")))
        if isinstance(inventory, dict) and inventory.get("complete") is False:
            return "在庫が上限で打ち切られたため、診断は未完了です"
        return None

    def pending_line(self):
        """H-1 の (c): 取り込みの終わっていない packet の注記（要約と詳細の冒頭。ファイルの所在は詳細の冒頭の一覧だけに出す）"""
        if not self.pending:
            return None
        return ("取り込みの終わっていない packet が %d 件あります（エージェントの結果を台帳に取り込む前に報告書を作りました）。"
                "その packet の範囲（ファイルと観点）は未判定で、「異常なし」に数えていません" % len(self.pending))

    def pending_text(self, item):
        """詳細の冒頭の、取り込みの終わっていない packet の 1 行（packet・担当・段・試行・待ちの種類・ファイル・観点の数）"""
        files = [path for path in item.get("files") or [] if isinstance(path, str)]
        shown = _join(mask.inline(path) for path in files[:PENDING_FILES_SHOWN])
        if len(files) > PENDING_FILES_SHOWN:
            shown += "・ほか %d 件" % (len(files) - PENDING_FILES_SHOWN)
        stage = "結果の取り込み待ち" if item.get("stage") == "ingest" else "出力の不正を記録し、再発行待ち"
        if isinstance(item.get("viewpoints"), list):
            scope = "観点 %d 件" % len(item["viewpoints"])
        else:
            scope = "packet のファイルを読めないため、その段の観点すべて"
        return "%s（%s・%s の段・%d 回目の試行・%s）: ファイル %d 件（%s）・%s" % (
            mask.inline(item["id"]),
            mask.inline(item.get("agent") or "担当の記録なし"),
            work_mod.PHASE_LABELS.get(item.get("area"), "段の記録なし"),
            _count(item.get("attempt")),
            stage,
            len(files),
            shown or "記録なし",
            scope,
        )

    def notes(self, detail=False):
        """冒頭の注記の行（固定文は逐語のまま）"""
        lines = [self.freshness_line()]
        if not self.hook_confirmed:
            lines.append(HOOK_NOTE)
        for ft in self.k_notes:
            lines.append(fixedtext.get(ft))
        if self.customer and self.customer["ft_w"]:
            lines.append(self.customer["ft_w"])
        if self.expired:
            lines.append("受容の期限切れで未対応に戻した指摘: %d 件" % len(self.expired))
        if self.m["report_only"]:
            lines.append("この実行は%sです。診断はしていません（台帳の今の状態を示します）" % REPORT_ONLY_LABEL)
        limit = self.limit_info()
        if limit:
            lines.append(limit)
        pending = self.pending_line()
        if pending:
            lines.append(pending)
        lines.append(self.coverage_line("一覧は下と 5 部" if detail else "一覧は詳細の冒頭の注記と 5 部"))
        if self.m["asset_class"] == "customer":
            lines.append(CUSTOMER_DYNAMIC_LINE)
        return lines

    # ---- 件数 ----

    def counts(self):
        table = dict((level, dict((state, 0) for state in STATE_COLUMNS)) for level in SEVERITY_ROWS)
        for view in self.views:
            if view["state"] in STATE_COLUMNS and view["level"] in table:
                table[view["level"]][view["state"]] += 1
        return table

    def facts(self):
        return {
            "findings": len(self.listed),
            "active": len(self.active),
            "waiting": len(self.waiting),
            "tentative": len(self.tentative),
            "indeterminate": len(self.indeterminate),
            "accepted": len(self.accepted),
            "withdrawn": len(self.withdrawn),
            "acceptance_expired": len(self.expired),
            "not_performed": len(self.coverage["not_performed"]) if self.coverage["kind"] == "audit" else len(self.coverage["pending"]),
            "annotated": self.coverage["annotated"],
            "by_severity": dict((level, sum(1 for view in self.active if view["level"] == level)) for level in SEVERITY_ROWS),
        }

    def conclusion(self):
        parts = []
        for level in SEVERITY_ROWS:
            count = sum(1 for view in self.active if view["level"] == level)
            if count:
                parts.append("%s %d" % (severity.label(level), count))
        text = "台帳の未対応・修正確認待ちの指摘は %d 件%s" % (len(self.active), "（%s）" % _join(parts) if parts else "")
        if self.waiting:
            text += "で、うち人の確認待ち（推定）は %d 件" % len(self.waiting)
        return text + "、" + self.coverage_line().replace("網羅の状況: ", "網羅の状況は") + "です。"

    def count_table(self):
        table = self.counts()
        lines = ["| 重大度 | 未対応 | 修正確認待ち | 修正確認済み | 受容 |", "|---|---|---|---|---|"]
        totals = dict((state, 0) for state in STATE_COLUMNS)
        for level in SEVERITY_ROWS:
            row = table[level]
            if level not in MAIN_SEVERITIES and not any(row.values()):
                continue
            lines.append("| %s | %s |" % (severity.label(level), " | ".join("%d" % row[state] for state in STATE_COLUMNS)))
            for state in STATE_COLUMNS:
                totals[state] += row[state]
        lines.append("| 合計 | %s |" % " | ".join("%d" % totals[state] for state in STATE_COLUMNS))
        return lines

    def count_note(self):
        return "誤検知（撤回）: %d 件。人の確認待ち（推定かつ未対応）: %d 件。判定不能: %d 件" % (len(self.withdrawn), len(self.waiting), len(self.indeterminate))

    # ---- 上位 3 提言 ----

    def _groups(self):
        """確認済み（追跡済み以上）の未対応・修正確認待ちを観点ごとにまとめ、並び順（KEV → EPSS → 重大度）の先頭から"""
        groups = []
        index = {}
        for view in self.active:
            if view["confidence"] not in ("firm", "confirmed"):
                continue
            key = view["finding"]["class"]["viewpoint_id"]
            if key not in index:
                index[key] = len(groups)
                groups.append([])
            groups[index[key]].append(view)
        return groups

    def _impact_sentence(self, views):
        first = views[0]
        finding = first["finding"]
        if first["area"] == "deps" or (finding.get("severity") or {}).get("source") == "advisory":
            kev = any(((view["finding"].get("source") or {}).get("kev") or {}).get("listed") is True for view in views)
            return "既知の脆弱性の助言がある版が使われ続けます%s" % ("（KEV 掲載: 悪用の報告あり）" if kev else "")
        basis = (finding.get("severity") or {}).get("basis") or {}
        if first["level"] in severity.NON_LEVELS:
            return "重大度の入力が欠けているか表に無い種別のため、影響の大きさは人が確かめる必要があります"
        return "重大度 %s の根拠（露出: %s、扱うデータ: %s）に当たる欠陥が残ります" % (
            severity.label(first["level"]),
            EXPOSURE_LABELS.get(basis.get("exposure"), "不明"),
            DATA_LABELS.get(basis.get("data_class"), "不明"),
        )

    def recommendations(self):
        lines = []
        for views in self.groups[:TOP_N]:
            first = views[0]
            ids = [view["id"] for view in views[:IDS_SHOWN]]
            more = "ほか %d 件" % (len(views) - IDS_SHOWN) if len(views) > IDS_SHOWN else ""
            pending_only = all(view["state"] == "fix_pending" for view in views)
            action = "の修正を retest で確かめる" if pending_only else "を修正する"
            lines.append(
                "%d. 誰が: %s。何を: %sの指摘 %d 件（%s）%s。目安: %s。放置したときの影響: %s。"
                % (
                    len(lines) + 1,
                    WHO_LABELS.get(first["area"], "開発の担当者"),
                    mask.inline(self._vp_title(first)),
                    len(views),
                    _join(ids + [more]),
                    action,
                    WHEN_LABELS.get(first["level"], "人が重大度を決めてから"),
                    self._impact_sentence(views),
                )
            )
        if len(lines) < TOP_N and self.waiting:
            lines.append(
                "%d. 誰が: 診断の担当者。何を: 人の確認待ち（推定）の指摘 %d 件を確かめ、確度を見直す。目安: 是正を依頼する前。"
                "放置したときの影響: 確かめていない指摘で是正を依頼すると、誤った対応に工数を使います。" % (len(lines) + 1, len(self.waiting))
            )
        undone = self.facts()["not_performed"]
        if len(lines) < TOP_N and undone:
            what = "判定できていない再確認の対象 %d 件を確かめる" if self.coverage["kind"] == "retest" else "未実施の %d 件を、範囲を絞って再実行して確かめる"
            lines.append(
                ("%d. 誰が: 診断の担当者。何を: " + what + "。目安: 次の診断の機会。放置したときの影響: 確かめていない範囲が残ったままです。")
                % (len(lines) + 1, undone)
            )
        if not lines:
            lines.append("提言の元になる確認済みの指摘は 0 件です（推定の指摘と調べていない範囲は、この要約の表で確かめてください）。")
        return lines

    # ---- 調べていない範囲 ----

    def outside_rows(self):
        cov = self.coverage
        m = self.m
        rows = [("リポジトリと IaC から見えない範囲", "%d 項目" % len(cov["fixed_notes"]), OUT_OF_SCOPE_RESULT)]
        if cov["kind"] == "audit":
            unsupported = [row for row in cov["rows"] if row["result"] == "unsupported" and row.get("release") != NOT_REVIEWED_RELEASE]
            excluded = [row for row in cov["rows"] if row["result"] == "unsupported" and row.get("release") == NOT_REVIEWED_RELEASE]
            if unsupported:
                rows.append(("この版では未対応の観点", "%d 項目" % len(unsupported), "対象外（この版では未対応）"))
            if excluded:
                rows.append(("診断の対象にしない観点", "%d 項目" % len(excluded), "対象外（メモリ安全系など）"))
            if cov["not_performed"]:
                rows.append(("未実施の観点", "%d 項目" % len(cov["not_performed"]), "SKIPPED（理由は詳細の冒頭）"))
            skipped = [AREA_LABELS[area] for area in coverage.AREAS if cov["area_status"][area]["status"] == "skipped"]
            if skipped:
                rows.append(("選んでいない・未実施の診断の種類", _join(skipped), "SKIPPED（理由は詳細の 5 部）"))
        else:
            if cov["pending"]:
                rows.append(("判定できていない再確認の対象", "%d 件" % len(cov["pending"]), "判定不能・未実施"))
            if self.cowork_dynamic:
                rows.append(("Cowork の動的確認", self.cowork_dynamic_count(), RELEASE_SCOPE_RESULT))
        inventory = m["tmp"]["inventory"]
        if isinstance(inventory, dict):
            counts = _dict(inventory.get("counts"))
            if _count(counts.get("attention")):
                rows.append(("読めなかった・注意のファイル", "%d 件" % counts["attention"], "注意の記録あり（詳細の 5 部）"))
            external = _dict(_dict(inventory.get("out_of_release_scope")).get("seed_language"))
            total = sum(_count(value) for value in external.values())
            if total:
                rows.append(("seed の無い言語のファイル", "%d 件" % total, "対象外（この版では未対応）"))
        deferred = self._deferred_lockfiles()
        if deferred:
            rows.append(("この版で未確認の形式の依存の記録", "%d ファイル" % deferred, "対象外（この版では未対応）"))
        failed, not_approved = self._intel_failures()
        if failed:
            rows.append(("照会に失敗した依存", "%d 件" % failed, "判定不能（照会の失敗）"))
        if not_approved:
            rows.append(("照会していない依存", "%d 件" % not_approved, "未実施（照会の承認なし）"))
        withheld = self._intel_withheld()
        if withheld:
            rows.append((INTEL_WITHHELD_LABEL, "%d 件" % withheld, RELEASE_SCOPE_RESULT))
        return rows

    def cowork_dynamic_count(self):
        """Cowork で送らなかった動的確認の計画の要求の件数（計画が無ければ「計画なし」）"""
        dynamic = (self.m["plan"] or {}).get("dynamic")
        if isinstance(dynamic, dict) and isinstance(dynamic.get("count"), int) and not isinstance(dynamic.get("count"), bool):
            return "計画 %d 件" % dynamic["count"]
        return "計画なし"

    def _intel_withheld(self):
        """B19 が Cowork の顧客の資産で照会しなかった依存の件数（counts の out_of_release_scope と、状態の数のうち大きいほう）"""
        doc = self.m["tmp"]["intel_results"]
        if not isinstance(doc, dict):
            return 0
        by_counts = _count(_dict(doc.get("counts")).get(INTEL_WITHHELD_STATUS))
        packages = doc.get("packages") if isinstance(doc.get("packages"), list) else []
        by_packages = sum(1 for package in packages if isinstance(package, dict) and package.get("status") == INTEL_WITHHELD_STATUS)
        return max(by_counts, by_packages)

    def detail_label(self, code, detail):
        """理由コードの細目の表示名（reason-codes.json の details の label。無ければ細目の ID）"""
        for item in self.book.get(code).get("details") or []:
            if isinstance(item, dict) and item.get("id") == detail:
                return item.get("label") or detail
        return detail

    def _deferred_lockfiles(self):
        doc = self.m["tmp"]["intel_deps"]
        if isinstance(doc, dict):
            return _count(_dict(doc.get("counts")).get("deferred_files"))
        inventory = self.m["tmp"]["inventory"]
        if isinstance(inventory, dict):
            return _count(_dict(inventory.get("out_of_release_scope")).get("lockfile_format"))
        return 0

    def _intel_failures(self):
        doc = self.m["tmp"]["intel_results"]
        if not isinstance(doc, dict):
            return 0, 0
        counts = _dict(doc.get("counts"))
        return _count(counts.get("failed")) + _count(counts.get("partial")), _count(counts.get("not_approved"))

    def outside_table(self, limit=None):
        rows = self.outside_rows()
        lines = ["| 範囲 | 件数 | 扱い |", "|---|---|---|"]
        shown = rows if limit is None else rows[:limit]
        for name, count, how in shown:
            lines.append("| %s | %s | %s |" % (mask.cell(name), mask.cell(count), mask.cell(how)))
        if limit is not None and len(rows) > limit:
            lines.append("| ほかの範囲 | %d 件 | 詳細の 5 部を参照 |" % (len(rows) - limit))
        return lines

    # ---- 要約（summary.md と詳細の 1 部）----

    def display_name(self):
        scope = self.m["scope"] or {}
        target = scope.get("target") or {}
        name = target.get("display_name")
        if not name:
            name = os.path.basename((self.m["ctx"].target_realpath or "").rstrip("\\/")) or "対象"
        return name

    def meta_line(self):
        mode = REPORT_ONLY_LABEL if self.m["report_only"] else MODE_LABELS.get(self.m["mode"], self.m["mode"])
        return "対象: %s・資産の区分: %s・実行: %s（%s）・作成: %s" % (
            mask.inline(self.display_name()),
            ASSET_LABELS.get(self.m["asset_class"], "記録なし"),
            self.m["run_id"],
            mode,
            _local_time(self.m["now"], self.tz),
        )

    def summary_sections(self, level, compact=0):
        """要約の本文（level は見出しの # の数）。compact は 50 行に収めるための詰め方の段（0〜2）"""
        mark = "#" * level
        lines = [mark + " 結論", self.conclusion(), ""]
        lines += [mark + " 件数（重大度 × 状態）"] + self.count_table() + ["", self.count_note(), ""]
        lines += [mark + " 上位 3 提言"] + self.recommendations() + [""]
        lines += [mark + " 調べていない範囲", "- " + fixedtext.get("FT-R1"), "- " + fixedtext.get("FT-R2"), ""]
        lines += self.outside_table(limit=None if compact < 1 else 4) + [""]
        lines += [mark + " この結果の読み方"] + ["- " + fixedtext.get(ft) for ft in ("FT-C1", "FT-C2", "FT-C3")]
        return lines

    def summary_lines(self):
        """要約（50 行以内）。収まらなければ、調べていない範囲の表を詰め（段 1）、冒頭の注記を 1 行にまとめる（段 2）"""
        for compact in (0, 1, 2):
            head = ["# 診断の要約（%s）" % mask.inline(self.display_name()), fixedtext.get("FT-F2"), "", "- " + self.meta_line()]
            if self.customer:
                head.append("- 顧客: %s（%s）" % (mask.inline(self.customer["name"]), self.customer["word"]))
            notes = self.notes()
            if compact >= 2:
                head.append("- " + "／".join(notes))
            else:
                head.extend("- " + note for note in notes)
            lines = head + [""] + self.summary_sections(2, compact)
            if len(lines) <= SUMMARY_MAX_LINES:
                return lines
        return lines

    # ---- 詳細 ----

    def submission_lines(self, markdown=True):
        """提出前の確認（顧客の資産。固定文 L・3 項目・確認者の役割と日付の記入欄・事実の件数・固定文 W）"""
        box = "- [ ] " if markdown else "- "
        customer = self.customer
        lines = [fixedtext.get("FT-L")]
        lines.append(box + "確度が「推定」の指摘の扱い（推定 %d 件）" % len(self.tentative))
        lines.append(box + "秘密と個人情報のマスク（伏せた値 %s 件。既知の形式だけを検出）" % MASKED_SLOT)
        lines.append(box + "取扱注意の表示と共有先")
        if markdown:
            lines.append("- 確認者の役割: （記入）")
            lines.append("- 確認日: （記入）")
        else:
            lines.append("- 確認者の役割と確認日を記録してください（質問はしません）")
        names = customer["warnings"] if customer else []
        lines.append(
            "- 事実の件数: 推定 %d 件・判定不能 %d 件・契約の未確認の項目 %d 件%s"
            % (len(self.tentative), len(self.indeterminate), len(names), "（%s）" % _join(names) if names else "")
        )
        if customer and customer["ft_w"]:
            lines.append(customer["ft_w"])
        return lines

    def header_lines(self):
        m = self.m
        lines = ["# 診断の報告書（詳細）", fixedtext.get("FT-F1"), "", "- " + self.meta_line()]
        if m["previous_report"]:
            lines.append("- 前回の報告書: %s" % m["previous_report"])
        if self.customer:
            customer = self.customer
            lines += [
                "",
                "## 顧客と承諾",
                "- 顧客: %s（%s）" % (mask.inline(customer["name"]), customer["word"]),
                "- 承諾の参照: %s" % mask.inline(customer["document_ref"]),
                "- 期間: %s" % mask.inline(period_label(customer["period"])),
                "- 承諾者の役割: %s・承諾書を確かめた者の役割: %s" % (mask.inline(customer["approver_role"]), mask.inline(customer["verified_by_role"])),
                "",
                "## 提出前の確認",
            ] + self.submission_lines()
        return lines

    def detail_notes(self):
        lines = ["## 冒頭の注記"] + ["- " + note for note in self.notes(detail=True)]
        work = self.m["tmp"]["work"]
        if isinstance(work, dict) and isinstance(work.get("limit"), dict):
            stop = self.book.stop("LIMIT_EXCEEDED", impact=self.limit_info())
            lines += ["  - " + line for line in reasons.display_lines(stop)]
        if self.pending:
            lines.append("- 取り込みの終わっていない packet の一覧（%d 件。範囲は未判定）:" % len(self.pending))
            lines += ["  - " + self.pending_text(item) for item in self.pending]
        cov = self.coverage
        if cov["kind"] == "audit" and cov["not_performed"]:
            groups = []
            index = {}
            for row in cov["not_performed"]:
                label = self.reason_label(row)
                if label not in index:
                    index[label] = len(groups)
                    groups.append((label, []))
                groups[index[label]][1].append(row)
            lines.append("- 未実施の観点の一覧（%d 件）:" % len(cov["not_performed"]))
            for label, rows in groups:
                lines.append("  - %s（%d 件）: %s" % (label, len(rows), _join(mask.inline(row["viewpoint_id"]) for row in rows)))
        if cov["kind"] == "retest" and cov["pending"]:
            lines.append("- 判定できていない再確認の対象: %s" % _join(item["id"] for item in cov["pending"]))
        return lines

    def overview_lines(self):
        m = self.m
        cov = self.coverage
        if m["report_only"]:
            kinds = "この実行では診断していません（台帳の今の状態を示します）"
        elif cov["kind"] == "retest":
            kinds = "再確認（修正の後の静的な再検査と、条件を満たすときの動的な再確認）"
        else:
            kinds = _join(AREA_LABELS[area] for area in cov["areas"]) or "選んでいません"
        start = None
        for step in m["state"].get("steps") or []:
            if step.get("cmd") == "session start":
                start = step.get("at")
                break
        lines = [
            "- 対象: %s（資産の区分: %s）" % (mask.inline(self.display_name()), ASSET_LABELS.get(m["asset_class"], "記録なし")),
            "- 診断の種類: " + kinds,
            "- 道具: " + TOOLS_TEXT,
            "- 外部照会の内訳: " + self.intel_text(),
            "- 期間: %s 〜 %s" % (_local_time(jsonio.parse_iso_utc(start), self.tz) if jsonio.is_time(start) else "開始の記録なし", _local_time(m["now"], self.tz)),
            "- 対話・非対話: %s" % run_log.ATTENDED_LABELS.get(m["attended"], "判定不能"),
            "- " + self.b2_line(),
        ]
        lines += self.permission_lines()
        collation = m["collation"]
        if isinstance(collation, dict) and (collation.get("sent") or collation.get("planned")):
            lines += ["- " + line for line in run_log.collation_lines(collation)]
        inventory = m["tmp"]["inventory"]
        if isinstance(inventory, dict):
            lines += ["- " + line for line in self.inventory_summary(inventory)]
        elif not m["report_only"]:
            lines.append("- 在庫: 記録がありません（%s）" % ("読めません" if m["tmp_status"]["inventory"] == "invalid" else "この実行では作っていません"))
        lines += [
            "- 誤検知の測定: " + BENCH_NOTE,
            "- 版: プラグイン %s・Claude Code %s" % (mask.inline(m["plugin_version"]), mask.inline(self.client_version())),
            "- 参照資料の版: " + _join("%s %s" % (label, mask.inline(text)) for label, text in m["asset_versions"]),
            "- " + self.freshness_line() + "・" + refresh_scan.last_success_text((m["freshness"] or {}).get("last_success") or {"state": "missing", "date": None}),
        ]
        return lines

    @staticmethod
    def inventory_summary(inventory):
        """在庫（B15）の件数の行（件数は在庫の counts と同じ。判定不能・未実施を言い換えない）"""
        counts = inventory.get("counts") if isinstance(inventory.get("counts"), dict) else {}
        lines = [
            "在庫: ファイル %d 件（読んだ %d 件・seed を当てた %d 件・seed の候補 %d 件）%s"
            % (
                _count(counts.get("files")),
                _count(counts.get("read")),
                _count(counts.get("scanned")),
                _count(counts.get("candidates")),
                "" if inventory.get("complete") is not False else "。上限で打ち切り（未完了）",
            )
        ]
        by_kind = counts.get("attention_by_kind") if isinstance(counts.get("attention_by_kind"), dict) else {}
        if _count(counts.get("attention")):
            detail = _join("%s %d" % (inventory_mod.ATTENTION_LABELS.get(kind, "注意"), _count(count)) for kind, count in sorted(by_kind.items()))
            lines.append("読めなかった・注意: %d 件（%s。一覧は 5 部）" % (counts["attention"], detail or "内訳の記録なし"))
        external = _dict(_dict(inventory.get("out_of_release_scope")).get("seed_language"))
        if external:
            lines.append(
                "この版で seed の無い言語・テンプレートのファイル: %d 件（%s。対象外（この版では未対応））"
                % (sum(_count(value) for value in external.values()), _join("%s %d" % (mask.inline(name), _count(value)) for name, value in sorted(external.items())))
            )
        deferred = _count(_dict(inventory.get("out_of_release_scope")).get("lockfile_format"))
        if deferred:
            lines.append("この版で未確認の形式の依存の記録: %d ファイル（対象外（この版では未対応））" % deferred)
        if _count(counts.get("skipped_dirs")):
            lines.append("生成物・依存などのフォルダとして読まなかったもの: %d か所" % counts["skipped_dirs"])
        if _count(counts.get("claude_ide")):
            lines.append("対象の中の Claude Code・IDE の設定: %d ファイル" % counts["claude_ide"])
        if _count(counts.get("suppression_files")) or _count(counts.get("suppression_inline")):
            lines.append("抑止の設定と記法: ファイル %d・記法 %d か所（一覧は 5 部）" % (_count(counts.get("suppression_files")), _count(counts.get("suppression_inline"))))
        languages = [item for item in inventory.get("languages") or [] if isinstance(item, str)]
        if languages:
            lines.append("技術スタック（在庫）: " + _join(mask.inline(item) for item in languages))
        return lines

    def client_version(self):
        m = self.m
        record = m["tmp"]["preflight"] or {}
        if isinstance(record.get("client_version"), str) and record["client_version"]:
            return record["client_version"]
        attended = m["state"].get("attended") if isinstance(m["state"].get("attended"), dict) else {}
        if isinstance(attended.get("client_version"), str) and attended["client_version"]:
            return attended["client_version"]
        header = m["header"] or {}
        return header.get("client_version") or run_log.CLIENT_UNKNOWN

    def b2_line(self):
        record = self.m["tmp"]["preflight"] or {}
        b2 = record.get("b2") if isinstance(record.get("b2"), dict) else {}
        if isinstance(b2.get("line"), str) and b2["line"]:
            return b2["line"]
        return plan_mod.b2_line(self.m["state"].get("hook"), self.m["permission_mode"], self.client_version())

    def permission_lines(self):
        capability = self.m["capability"]
        if not isinstance(capability, dict):
            mode = self.m["permission_mode"]
            note = plan_mod.harness_note(mode)
            return ["- 権限モードの記録: %s%s" % (mask.inline(mode or "記録なし"), "（%s）" % note if note else "")]
        permission = capability.get("permission_mode") or {}
        text = "- 権限モードの記録: canary %s・probe %s" % (
            mask.inline(permission.get("canary") or "記録なし"),
            mask.inline(permission.get("witness") or "送信なし"),
        )
        if capability.get("harness_note"):
            text += "（%s）" % capability["harness_note"]
        return [text]

    def intel_text(self):
        m = self.m
        results = m["tmp"]["intel_results"]
        intel = (m["plan"] or {}).get("intel") or {}
        if isinstance(results, dict):
            summary = results.get("query_summary") or {}
            by_destination = summary.get("by_destination") or {}
            parts = ["%s %d 回" % (mask.inline(dest), _count(count)) for dest, count in sorted(by_destination.items())]
            counts = results.get("counts") or {}
            failed, not_approved = self._intel_failures()
            withheld = self._intel_withheld()
            # Cowork の顧客の資産で照会しなかった件数は、あるときだけ足す（ほかの実行の文は変えない）
            extra = "・Cowork の顧客の資産で照会していない %d 件（この版の範囲外）" % withheld if withheld else ""
            return "照会 %d 回（%s）。パッケージ %d 件（助言あり %d 件・照会の失敗 %d 件・照会の承認なし %d 件%s）。送ったのはパッケージの名前・版・エコシステムと公開の ID だけです" % (
                _count(summary.get("requests")),
                _join(parts) or "宛先の記録なし",
                _count(counts.get("packages")),
                _count(counts.get("with_advisories")),
                failed,
                not_approved,
                extra,
            )
        if m["mode"] == "audit" and "deps" not in self.coverage.get("areas", []):
            return "依存の診断をしていないため、照会していません（0 件）"
        if intel.get("query") is False:
            return "照会していません（照会せずに実行。0 件）"
        return "照会の記録がありません"

    def list_table(self, views):
        if not views:
            return ["（0 件）"]
        lines = ["| ID | 題名 | 重大度 | 確度 | 状態 |", "|---|---|---|---|---|"]
        for view in views:
            lines.append(
                "| %s | %s | %s | %s | %s |"
                % (
                    view["id"],
                    mask.cell(view["finding"]["title"]),
                    severity.label(view["level"]),
                    state_map.confidence_label(view["confidence"]),
                    mask.cell(self.status_text(view)),
                )
            )
        return lines

    def list_lines(self):
        lines = ["並び順: KEV の掲載 → EPSS → 重大度（優先度の軸は設けず、引き上げの理由を詳細に示します）", ""]
        lines += ["### 確認済み"] + self.list_table(self.confirmed) + [""]
        lines += ["### 人の確認待ち（推定かつ未対応）"] + self.list_table(self.waiting)
        return lines

    # ---- 指摘詳細 ----

    def location_text(self, finding, limit=None, start=False):
        location = finding["location"]
        lines_ = ""
        if location.get("line_start"):
            if location.get("line_end") and location["line_end"] != location["line_start"]:
                lines_ = "（%d〜%d 行）" % (location["line_start"], location["line_end"])
            else:
                lines_ = "（%d 行）" % location["line_start"]
        if location.get("kind") == "package" and isinstance(location.get("package"), dict):
            package = location["package"]
            text = "%s %s（%s）・%s%s" % (package.get("name"), package.get("version"), package.get("ecosystem"), location.get("path"), lines_)
        elif location.get("kind") == "config_key" and location.get("config_key"):
            text = "%s の設定 %s%s" % (location.get("path"), location["config_key"], lines_)
        else:
            text = "%s%s%s" % (location.get("path"), lines_, (" の " + location["symbol"]) if location.get("symbol") else "")
        return mask.inline(text, limit, start)

    def source_text(self, finding):
        klass = finding["class"]
        ids = [klass["viewpoint_id"]] + list(klass.get("cwe") or [])[:2] + list(klass.get("owasp") or [])[:1] + list(klass.get("asvs") or [])[:1]
        source = finding.get("source") or {}
        if source.get("advisory_id"):
            ids.insert(1, source["advisory_id"])
        return mask.cell(_join(ids))

    def heading_rows(self, view):
        finding = view["finding"]
        confidence = state_map.confidence_label(view["confidence"])
        if view["confidence"] == "tentative":
            confidence += "（人の確認の前に是正要求へ使わない）"
        rows = [
            ("ID", view["id"]),
            ("資産の区分", ASSET_LABELS.get(finding.get("asset_class") or self.m["asset_class"], "記録なし")),
            ("重大度", severity.label(view["level"])),
            ("確度", confidence),
            ("状態", mask.cell(view["display"])),
            ("所在", self.location_text(finding, mask.CELL_MAX_CHARS)),
            ("出典", self.source_text(finding)),
        ]
        raised = [RAISED_LABELS.get(item, item) for item in (finding.get("severity") or {}).get("raised_by") or []]
        if raised:
            rows.append(("引き上げ理由", mask.cell(_join(raised))))
        return ["| 項目 | 内容 |", "|---|---|"] + ["| %s | %s |" % row for row in rows]

    def point_text(self, view):
        finding = view["finding"]
        location = finding["location"]
        if location.get("kind") == "package" and isinstance(location.get("package"), dict):
            source = finding.get("source") or {}
            text = "依存 %sに、助言 %s があります。" % (
                self.location_text(finding),
                mask.inline(source.get("advisory_id") or "記録なし"),
            )
        else:
            text = "%sで、観点「%s」に当たる記述を検出しました。" % (self.location_text(finding, start=True), mask.inline(self._vp_title(view)))
        text += "確度は%sです。" % state_map.confidence_label(view["confidence"])
        if finding.get("introduced_by"):
            text += "修正によって生じた新しい指摘です（元の指摘: %s）。" % finding["introduced_by"]
        return text

    def basis_lines(self, view):
        finding = view["finding"]
        lines = ["- 所在: " + self.location_text(finding)]
        text, status = self.m["evidence"].get(view["id"], (None, "none"))
        if text is not None:
            lines.append("- 対象の内容の逐語の引用（スクリプトが照合し、伏せたもの）:")
            lines.append(mask.code_block(ledger_mod.truncate_utf8(mask.mask(text), ledger_mod.SNIPPET_MAX_BYTES), self._fence_lang(finding)))
        else:
            lines.append("- 断片: " + EVIDENCE_LABELS.get(status, EVIDENCE_LABELS["unreadable"]))
        analysis = finding.get("analysis") or {}
        flow = [step for step in analysis.get("dataflow") or [] if isinstance(step, dict)]
        if flow:
            lines.append(
                "- 経路（照合済みの引用の所在）: "
                + " → ".join(mask.inline("%s（%s〜%s 行）" % (step.get("path"), step.get("line_start"), step.get("line_end"))) for step in flow)
            )
        if analysis.get("rationale"):
            lines.append("- エージェントの説明（文は未検証。引用と経路の所在はスクリプトが照合済み）:")
            lines.append(mask.code_block(analysis["rationale"]))
        return lines

    def _fence_lang(self, finding):
        condition = (finding.get("detection") or {}).get("condition") or {}
        return LANG_FENCES.get(condition.get("language"), "text")

    def impact_lines(self, view):
        finding = view["finding"]
        sev = finding.get("severity") or {}
        basis = sev.get("basis") or {}
        label = severity.label(view["level"])
        lines = []
        if sev.get("source") == "advisory":
            source_label = "（%s）" % mask.inline(basis["label_source"]) if basis.get("label_source") else ""
            lines.append("- 重大度 %s: 照会元の区分%s" % (label, source_label))
            if view["level"] == "unrated":
                lines.append("- 照会元に重大度の区分が無いため「未評価」です（低くは付けていません）")
            source = finding.get("source") or {}
            for item in source.get("cvss") or []:
                if isinstance(item, dict):
                    lines.append("- CVSS（照会元の値・FIRST の仕様・未検算）: " + mask.inline(self._cvss_text(item)))
            lines.append("- " + self._kev_text(source.get("kev")))
            lines.append("- " + self._epss_text(source.get("epss")))
        elif view["level"] == "unrated":
            lines.append("- 重大度 未評価: 決定表の入力（IPA の危険度・露出・扱うデータ）が欠けたため、低くは付けていません")
        elif view["level"] == "unclassified":
            lines.append("- 重大度 未分類: 決定表に無い種別です。人が重大度を決めてください")
        else:
            mode = IPA_MODE_LABELS.get(basis.get("ipa_mode"))
            lines.append(
                "- 重大度 %s: 決定表の行 %s（IPA の危険度 %s%s・露出 %s・扱うデータ %s）"
                % (
                    label,
                    mask.inline(basis.get("row_id") or "記録なし"),
                    IPA_RISK_LABELS.get(basis.get("ipa_risk"), "不明"),
                    "（%s）" % mode if mode else "",
                    EXPOSURE_LABELS.get(basis.get("exposure"), "不明"),
                    DATA_LABELS.get(basis.get("data_class"), "不明"),
                )
            )
        strict = [STRICT_LABELS.get(axis, axis) for axis in basis.get("assumed_strict") or []]
        if strict:
            lines.append("- %s が不明のため、厳しい側の値で評価しました" % _join(strict))
        lines.append("- " + IMPACT_NOTE)
        return lines

    @staticmethod
    def _cvss_text(item):
        return "%s %s（スコア %s・出典 %s・取得 %s）" % (
            item.get("version") or "版の記載なし",
            item.get("vector"),
            item.get("score") if item.get("score") is not None else "記載なし",
            item.get("source") or "記載なし",
            item.get("fetched_at") or "記載なし",
        )

    @staticmethod
    def _kev_text(kev):
        if not isinstance(kev, dict):
            return "KEV: 照会の記録がありません"
        catalog = kev.get("catalog_version") or "版の記載なし"
        if kev.get("listed") is True:
            return "KEV: 掲載あり（追加 %s・期限 %s・カタログ %s）" % (kev.get("date_added") or "記載なし", kev.get("due_date") or "記載なし", catalog)
        if kev.get("listed") is False:
            return "KEV: 掲載なし（カタログ %s）" % catalog
        return "KEV: 掲載を確かめられませんでした（未掲載とは限りません）"

    @staticmethod
    def _epss_text(epss):
        if not isinstance(epss, dict):
            return "EPSS: 値の記録がありません"
        return "EPSS: %s（パーセンタイル %s・%s）" % (
            epss.get("score"),
            epss.get("percentile") if epss.get("percentile") is not None else "記載なし",
            epss.get("date") or "日付の記載なし",
        )

    def remediation_lines(self, view):
        finding = view["finding"]
        remediation = finding.get("remediation") or {}
        lines = []
        for name, label, lang in (("diff", "差分", "diff"), ("root_fix", "根本的解決", "text"), ("mitigation", "保険的対策", "text")):
            value = remediation.get(name)
            if isinstance(value, str) and value.strip():
                lines.append("- %s（エージェントの案。未検証）:" % label)
                lines.append(mask.code_block(value, lang))
            else:
                lines.append("- %s: 案がありません" % label)
        fix = view["viewpoint"].get("fix")
        if isinstance(fix, str) and fix:
            lines.append("- 観点表の修正方針（参考）: " + mask.inline(fix))
        same = [other["id"] for other in self.listed if other["id"] != view["id"] and other["finding"]["class"]["viewpoint_id"] == finding["class"]["viewpoint_id"]]
        if same:
            lines.append("- 横展開の確認: 同じ観点の指摘がほかに %d 件あります（%s）。同じ作りの箇所もあわせて直してください" % (len(same), _join(same[:IDS_SHOWN] + (["ほか %d 件" % (len(same) - IDS_SHOWN)] if len(same) > IDS_SHOWN else []))))
        lines.append("- 対象には書き込んでいません。修正は利用者が行ってください")
        return lines

    def regression_test_lines(self, view):
        lines = []
        verify = view["viewpoint"].get("verify")
        if isinstance(verify, str) and verify:
            lines.append("- 確かめ方（観点表。非破壊の確認だけ）: " + mask.inline(verify))
        test = (view["finding"].get("remediation") or {}).get("regression_test")
        if isinstance(test, str) and test.strip():
            lines.append("- 恒久テストのコード案（エージェントの案。未検証）:")
            lines.append(mask.code_block(test))
        else:
            lines.append("- 恒久テストのコード案: 案がありません")
        return lines

    def regression_label(self, view):
        regression = view["regression"] or {}
        result = regression.get("result")
        text = self.smap.result_label(result)
        if result == "partial":
            text += " %s/%s" % (regression.get("k", "?"), regression.get("n", "?"))
        if result == "indeterminate" and view["codes"]:
            text += "（" + self._what(view["codes"][0]) + "）"
        return text

    def regression_lines(self, view):
        regression = view["regression"]
        if not regression:
            return []
        parts = [_local_date(regression.get("at"), self.tz), "版の確認: " + VERSION_LABELS.get(regression.get("version_check"), "記録なし")]
        range_label = (self.smap.range_labels or {}).get(regression.get("range"))
        if range_label:
            parts.append("確認の範囲: " + range_label)
        if regression.get("confidence"):
            parts.append("解消の確度: " + state_map.confidence_label(regression["confidence"]))
        lines = ["- 最新の回帰結果: %s（%s）" % (self.regression_label(view), _join(parts))]
        codes = view["codes"]
        if not codes:
            return lines
        first = codes[0]
        if self._dnp(view):
            lines.append(
                "- 判定不能（理由: %s）。静的所見: 解消の見込み。影響: %s。次の手段: %s" % (self._what(first), DNP_IMPACT, self._next(first))
            )
        else:
            impact = "この指摘の回帰結果は判定不能です。修正の確認とは数えず、状態は進めていません" if regression.get("result") == "indeterminate" else "回帰結果の判定の前提に当たる理由です"
            lines += ["- 何が起きたか: " + self._what(first), "- 影響: " + impact, "- 次の手段: " + self._next(first)]
        lines.append("- 理由コード: %s%s" % (first, "（ほか: %s）" % _join(codes[1:]) if len(codes) > 1 else ""))
        return lines

    def uncertainty_lines(self, view):
        finding = view["finding"]
        confidence = finding.get("confidence") or {}
        lines = ["- 確度の根拠: " + BASIS_LABELS.get(confidence.get("basis"), "記録の理由（ほか）")]
        history = [item for item in confidence.get("history") or [] if isinstance(item, dict)]
        if len(history) > 1:
            lines.append(
                "- 確度の履歴: "
                + " → ".join("%s（%s）" % (state_map.confidence_label(item.get("level")), _local_date(item.get("at"), self.tz)) for item in history)
            )
        lines.append("- 見ていない範囲: " + UNSEEN_LABELS.get(view["area"], UNSEEN_LABELS["static"]))
        analysis = finding.get("analysis") or {}
        if _count(analysis.get("dataflow_unverified")):
            lines.append("- 経路の引用のうち %d 件は対象の内容と照合できず、根拠に使っていません" % analysis["dataflow_unverified"])
        if _count(analysis.get("quote_occurrences")) > 1:
            lines.append("- 同じ引用が %d 箇所にあります（所在は候補の行に最も近い 1 箇所）" % analysis["quote_occurrences"])
        verification = finding.get("verification")
        if isinstance(verification, dict):
            gates = verification.get("gates") or {}
            gate_text = _join("%s %s" % (gate.upper(), GATE_LABELS.get(gates.get(gate), "記録なし")) for gate in ledger_mod.GATES)
            lines.append(
                "- 検証（7 問の関門）: 判断 %s（求めた判断: %s）・%s"
                % (DECISION_LABELS.get(verification.get("decision"), "記録なし"), DECISION_LABELS.get(verification.get("requested"), "記録なし"), gate_text)
            )
            if _count(verification.get("evidence_unverified")):
                lines.append("- 検証の引用のうち %d 件は対象の内容と照合できず、使っていません" % verification["evidence_unverified"])
            if isinstance(verification.get("note"), str) and verification["note"].strip():
                lines.append("- 検証の注記（文は未検証）:")
                lines.append(mask.code_block(verification["note"]))
        else:
            lines.append("- 検証（finding-verifier）の記録はありません")
        lines += self.regression_lines(view)
        return lines

    def finding_detail(self, view):
        finding = view["finding"]
        lines = ["### %s %s" % (view["id"], mask.inline(finding["title"])), ""] + self.heading_rows(view)
        viewpoint = view["viewpoint"]
        if viewpoint.get("ipa_derived") and isinstance(viewpoint.get("attribution"), str) and viewpoint["attribution"]:
            lines += ["", "出典の注記: " + mask.inline(viewpoint["attribution"])]
        lines += ["", "#### 要点", self.point_text(view), ""]
        lines += ["#### 根拠"] + self.basis_lines(view) + [""]
        lines += ["#### 影響"] + self.impact_lines(view) + [""]
        lines += ["#### 修正案"] + self.remediation_lines(view) + [""]
        lines += ["#### 回帰テスト手順"] + self.regression_test_lines(view) + [""]
        lines += ["#### 不確実性"] + self.uncertainty_lines(view)
        return lines

    def legend_lines(self):
        notices = _join(self.m["decision_notices"])
        lines = []
        if self.views:
            lines += ["- " + fixedtext.get("FT-E1"), "- " + fixedtext.get("FT-E2")]
        lines.append("- " + DETECTION_NOTE)
        lines.append(
            "- 重大度（自社のコード）: 決定表による（%s）。%s。表に無い種別は「未分類」、入力が欠けたものは「未評価」で、低くは付けていません"
            % (notices or "注記なし", CVSS_LEGEND)
        )
        if self.m["decision_status"] == "draft":
            lines.append("- 重大度の決定表は案です（値は多角レビューで確かめる前のもの）")
        lines.append("- 重大度（依存）: 照会元の区分。CVSS は照会元の値（版・ベクトル・出典・取得日）を FIRST の仕様のまま示し、未検算です")
        return lines

    def details_lines(self):
        lines = self.legend_lines()
        if not self.listed:
            return lines + ["", "（指摘は 0 件です）"]
        for view in self.confirmed + self.waiting:
            lines += [""] + self.finding_detail(view)
        return lines

    # ---- 網羅の状況 ----

    def customer_dynamic_lines(self):
        """顧客の資産の網羅の行（AC-48・LD-76 の (2)）: 「顧客の動的確認: 未対応」・固定文 FT-M.customer・3 要素・理由コード。
        自身・自社の資産は空"""
        if self.m["asset_class"] != "customer":
            return []
        impact = consent_mod.RETEST_STATIC_ONLY_IMPACT if self.coverage["kind"] == "retest" else CUSTOMER_DYNAMIC_AUDIT_IMPACT
        stop = self.book.stop(consent_mod.CUSTOMER_DYNAMIC_CODE, impact=impact)
        lines = ["", CUSTOMER_DYNAMIC_LINE, "- " + fixedtext.get("FT-M.customer")] + ["- " + line for line in reasons.display_lines(stop)]
        return lines + ["- 理由コード: " + consent_mod.CUSTOMER_DYNAMIC_CODE]

    def cowork_dynamic_lines(self):
        """Cowork の動的確認の網羅の行（12 の 3.7・LD-119 の (1)）: 「Cowork の動的確認: 未実施（この版の範囲外）」・3 要素・
        理由コードと細目。retest で Cowork のときだけ（ほかは空）"""
        if not self.cowork_dynamic:
            return []
        stop = self.book.stop(RELEASE_SCOPE_CODE, impact=consent_mod.RETEST_STATIC_ONLY_IMPACT, detail=COWORK_DYNAMIC_DETAIL, next_extra=COWORK_DYNAMIC_NEXT)
        lines = ["", COWORK_DYNAMIC_LINE] + ["- " + line for line in reasons.display_lines(stop)]
        return lines + ["- 理由コード: %s（細目: %s）" % (RELEASE_SCOPE_CODE, self.detail_label(RELEASE_SCOPE_CODE, COWORK_DYNAMIC_DETAIL))]

    def coverage_lines(self):
        cov = self.coverage
        lines = [self.coverage_line()]
        if cov["kind"] == "retest":
            previous = self.m["previous_report"]
            lines.append("この実行は再確認（retest）です。観点表の網羅は、診断（audit）の報告書を参照してください（前回の報告書: %s）" % (previous or "記録なし"))
            lines += self.customer_dynamic_lines()
            lines += self.cowork_dynamic_lines()
            lines += ["", "### 再確認の対象"]
            if not cov["items"]:
                lines.append("（再確認の対象の記録がありません）")
            else:
                lines += ["| ID | 題名 | 結果 |", "|---|---|---|"]
                for item in cov["items"]:
                    title = item["view"]["finding"]["title"] if item["view"] else "台帳に無い指摘"
                    lines.append("| %s | %s | %s |" % (mask.cell(item["id"]), mask.cell(title), mask.cell(item["text"])))
        else:
            if self.m["report_only"]:
                previous = self.m["previous_report"]
                lines.append("この実行は%sで、観点表の診断をしていません。診断を行った実行の網羅の状況は、その報告書を参照してください（前回の報告書: %s）" % (REPORT_ONLY_LABEL, previous or "記録なし"))
            lines += self.customer_dynamic_lines()
            lines += ["", "### 診断の種類", "| 診断の種類 | 状況 |", "|---|---|"]
            for area in coverage.AREAS:
                status = cov["area_status"][area]
                if status["status"] == "performed":
                    text = "実施済み"
                else:
                    text = "SKIPPED（%s）" % self.reason_label({"reason": status["reason"]})
                lines.append("| %s | %s |" % (AREA_LABELS[area], mask.cell(text)))
            lines += ["", "### 観点表の項目", "| 観点 ID | 観点 | 結果 | 区分 |", "|---|---|---|---|"]
            for row in cov["rows"]:
                lines.append(
                    "| %s | %s | %s | %s |"
                    % (mask.cell(row["viewpoint_id"]), mask.cell(row.get("title") or row["viewpoint_id"]), mask.cell(self.row_result(row)), mask.cell(self.row_group(row)))
                )
            unsupported = [row for row in cov["rows"] if row["result"] == "unsupported"]
            if unsupported:
                stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="観点表の %d 項目は、この版では判定していません" % len(unsupported))
                lines += ["", "対象外（この版では未対応）の項目について:"] + ["- " + line for line in reasons.display_lines(stop)] + ["- 理由コード: OUT_OF_RELEASE_SCOPE"]
            if cov["unknown"]:
                lines += ["", "### 観点表に無い判定の記録", "- " + _join(mask.inline(vid) for vid in cov["unknown"]) + "（観点表から消えた観点の記録。判定に使っていません）"]
        lines += ["", "### リポジトリと IaC から見えない範囲（%s）" % OUT_OF_SCOPE_RESULT]
        for row in cov["fixed_notes"]:
            item = self.vp.get(row["viewpoint_id"]) or {}
            detection = item.get("detection")
            lines.append(
                "- %s %s: %s%s"
                % (
                    mask.inline(row["viewpoint_id"]),
                    mask.inline(row.get("title") or row["viewpoint_id"]),
                    OUT_OF_SCOPE_RESULT,
                    "（%s）" % mask.inline(detection) if isinstance(detection, str) and detection else "",
                )
            )
        lines += self.inventory_lines()
        lines += self.intel_lines()
        return lines

    def inventory_lines(self):
        inventory = self.m["tmp"]["inventory"]
        lines = ["", "### 読めなかった・注意"]
        if not isinstance(inventory, dict):
            lines.append("- 在庫の記録がありません（この実行では在庫を作っていません）")
            return lines + ["", "### 対象内の抑止の棚卸し", "- 在庫の記録がありません"]
        attention = [item for item in inventory.get("attention") or [] if isinstance(item, dict)]
        if not attention:
            lines.append("- 在庫の範囲で、注意の記録は 0 件です")
        for item in attention:
            detail = []
            if _count(item.get("count")):
                detail.append("%d 件" % item["count"])
            if _line_numbers(item.get("lines")):
                detail.append("行 " + _line_numbers(item.get("lines")))
            lines.append(
                "- %s: %s%s"
                % (mask.inline(item.get("path") or "所在なし"), inventory_mod.ATTENTION_LABELS.get(item.get("kind"), "注意"), "（%s）" % _join(detail) if detail else "")
            )
        lines += ["", "### 対象内の抑止の棚卸し"]
        suppressions = inventory.get("suppressions") or {}
        files = [item for item in suppressions.get("files") or [] if isinstance(item, dict)]
        inline_items = [item for item in suppressions.get("inline") or [] if isinstance(item, dict)]
        if not files and not inline_items:
            lines.append("- 在庫の範囲で、抑止の設定ファイルと記法は 0 件です")
        for item in files:
            lines.append("- 抑止の設定ファイル: %s（%s）" % (mask.inline(item.get("path") or "所在なし"), mask.inline(item.get("tool") or "種類の記録なし")))
        for item in inline_items:
            lines.append(
                "- 抑止の記法: %s（%s・%d か所%s）"
                % (
                    mask.inline(item.get("path") or "所在なし"),
                    mask.inline(item.get("tool") or "種類の記録なし"),
                    _count(item.get("count")),
                    "・行 " + _line_numbers(item.get("lines")) if _line_numbers(item.get("lines")) else "",
                )
            )
        external = (inventory.get("out_of_release_scope") or {}).get("seed_language") or {}
        if isinstance(external, dict) and external:
            lines += ["", "### この版で seed の無い言語"]
            for language, count in sorted(external.items()):
                lines.append("- %s: %d 件（対象外（この版では未対応）。%s）" % (mask.inline(language), _count(count), MANUAL_NOTE))
            total = sum(_count(count) for count in external.values())
            stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="%d 件のファイルは seed で走査していません" % total, detail="seed_language")
            lines += ["  - " + line for line in reasons.display_lines(stop)] + ["  - 理由コード: OUT_OF_RELEASE_SCOPE（細目: seed の無い言語）"]
        return lines

    def intel_lines(self):
        lines = []
        deferred = self._deferred_lockfiles()
        deps_doc = self.m["tmp"]["intel_deps"]
        unsupported = _count(((deps_doc or {}).get("reason_counts") or {}).get("UNSUPPORTED_FORMAT")) if isinstance(deps_doc, dict) else 0
        failed, not_approved = self._intel_failures()
        withheld = self._intel_withheld()
        if not (deferred or unsupported or failed or not_approved or withheld):
            return lines
        lines += ["", "### 依存の記録と照会"]
        if deferred:
            stop = self.book.stop("OUT_OF_RELEASE_SCOPE", impact="%d ファイルの依存の記録は、この版では読まず、照会していません" % deferred, detail="lockfile_format")
            lines += ["- この版で未確認の形式の依存の記録: %d ファイル（対象外（この版では未対応））" % deferred] + ["  - " + line for line in reasons.display_lines(stop)]
        if unsupported:
            stop = self.book.stop("UNSUPPORTED_FORMAT", impact="%d 件の依存の記録を読めず、照会していません" % unsupported)
            lines += ["- 読めない依存の記録: %d 件" % unsupported] + ["  - " + line for line in reasons.display_lines(stop)]
        if failed:
            stop = self.book.stop("LOOKUP_FAILED", impact="%d 件のパッケージの照会に失敗し、助言の有無を判定できていません" % failed)
            lines += ["- 照会に失敗した依存: %d 件（判定不能）" % failed] + ["  - " + line for line in reasons.display_lines(stop)]
        if not_approved:
            stop = self.book.stop("NOT_APPROVED", impact="%d 件のパッケージは照会していません" % not_approved)
            lines += ["- 照会していない依存: %d 件（未実施）" % not_approved] + ["  - " + line for line in reasons.display_lines(stop)]
        if withheld:
            stop = self.book.stop(RELEASE_SCOPE_CODE, impact="%d 件のパッケージは照会していません（未照合）" % withheld, detail=COWORK_EGRESS_DETAIL, next_extra=COWORK_EGRESS_NEXT)
            lines += ["- %s: %d 件（%s）" % (INTEL_WITHHELD_LABEL, withheld, RELEASE_SCOPE_RESULT)] + ["  - " + line for line in reasons.display_lines(stop)]
            lines.append("  - 理由コード: %s（細目: %s）" % (RELEASE_SCOPE_CODE, self.detail_label(RELEASE_SCOPE_CODE, COWORK_EGRESS_DETAIL)))
        return lines

    # ---- 撤回・受容 ----

    def suppression_lines(self):
        result = acceptance.summary([view["finding"] for view in self.views], self.today, self.m["run_id"])
        delta = result["delta"]
        lines = [
            "### 受容済み",
            "- 抑制の件数: 受容 %d 件・誤検知 %d 件（この実行での増減: 受容・誤検知に +%d 件・抑制の解除 %d 件・期限切れで未対応に戻した %d 件）"
            % (result["counts"]["accepted"], result["counts"]["false_positive"], delta["added"], delta["removed"], delta["expired"]),
        ]
        unconfirmed = None
        for event in self.m["events"]:
            if event.get("name") == "acceptance_checked" and isinstance(event.get("unconfirmed"), int):
                unconfirmed = event["unconfirmed"]
        if unconfirmed:
            lines.append("- 未確認の受容（対話で確かめるまで未対応のまま扱います）: %d 件" % unconfirmed)
        for view in self.accepted:
            lines += self._suppressed_item(view, "受容")
        if self.expired:
            lines += ["", "### 受容の期限切れ（未対応に戻したもの）"]
            for view in self.expired:
                lines += self._suppressed_item(view, "受容の期限切れ")
        lines += ["", "### 撤回（誤検知）"]
        if not self.withdrawn:
            lines.append("- 撤回した指摘は 0 件です")
        for view in self.withdrawn:
            finding = view["finding"]
            verification = finding.get("verification") if isinstance(finding.get("verification"), dict) else {}
            suppression = finding.get("suppression") if isinstance(finding.get("suppression"), dict) else {}
            lines.append("- %s（撤回 %s）" % (view["id"], _local_date((finding.get("state") or {}).get("since"), self.tz)))
            lines.append("  - 元の信号: %s（観点 %s・所在 %s）" % (mask.inline(finding["title"]), mask.inline(finding["class"]["viewpoint_id"]), self.location_text(finding)))
            evidence = [step for step in verification.get("evidence") or [] if isinstance(step, dict)]
            if evidence:
                lines.append(
                    "  - 反証（所在）: "
                    + _join((mask.inline("%s（%s〜%s 行）" % (step.get("path"), step.get("line_start"), step.get("line_end"))) for step in evidence), "・")
                )
            elif suppression.get("kind") == "false_positive":
                lines.append("  - 反証（所在）: 受容・誤検知の提案ファイルによる撤回（承認者の役割: %s）" % mask.inline(suppression.get("approver_role") or "記録なし"))
            else:
                lines.append("  - 反証（所在）: 記録がありません")
            if isinstance(verification.get("note"), str) and verification["note"].strip():
                lines.append("  - 誤検知の原因（検証の注記。文は未検証）: " + mask.inline(verification["note"]))
            elif suppression.get("reason"):
                lines.append("  - 誤検知の原因（提案ファイルの理由）: " + mask.inline(suppression["reason"]))
        return lines

    def _suppressed_item(self, view, label):
        finding = view["finding"]
        suppression = finding.get("suppression") if isinstance(finding.get("suppression"), dict) else {}
        return [
            "- %s（%s・期限 %s）: %s" % (view["id"], label, suppression.get("expires") or "記録なし", mask.inline(finding["title"])),
            "  - 理由: " + mask.inline(suppression.get("reason") or "記録なし"),
            "  - 承認者の役割: " + mask.inline(suppression.get("approver_role") or "記録なし"),
        ]

    # ---- 付録 ----

    def appendix_lines(self):
        lines = ["- " + fixedtext.get(ft) for ft in ("FT-D1", "FT-D2", "FT-D3", "FT-D4")]
        lines += [
            "",
            "### 用語",
            "| 用語 | 意味 |",
            "|---|---|",
            "| 推定 | パターンの一致だけ。経路の追跡が途中で切れたもの |",
            "| 追跡済み | 入力源から危険な処理までの経路をコードで追跡したもの |",
            "| 再現済み | 検証環境で非破壊に再現したもの |",
            "| 判定不能 | 前提の確認が通らず、修正の確認に数えないもの |",
            "| 未実施 | この実行で判定していないもの（異常なしの意味ではない） |",
            "| 受容 | 理由・承認者の役割・期限つきで対応を見送ったもの |",
        ]
        versions = [("プラグイン", self.m["plugin_version"]), ("Claude Code", self.client_version())] + list(self.m["asset_versions"])
        lines += ["", "### 版", "| 項目 | 版 |", "|---|---|"]
        lines += ["| %s | %s |" % (mask.cell(name), mask.cell(text)) for name, text in versions]
        if self.m["decision_status"] == "draft":
            lines.append("| 重大度の決定表 | 案（多角レビューの前） |")
        lines += ["", "### 出典とデータ源"] + self.source_lines()
        return lines

    def _used_source_ids(self):
        ids = []
        views = self.listed + self.accepted + self.withdrawn
        for view in views:
            for sid in view["viewpoint"].get("source_ids") or []:
                if isinstance(sid, str) and sid not in ids:
                    ids.append(sid)
        for row in self.coverage["fixed_notes"]:
            for sid in (self.vp.get(row["viewpoint_id"]) or {}).get("source_ids") or []:
                if isinstance(sid, str) and sid not in ids:
                    ids.append(sid)
        deps_used = any(view["area"] == "deps" for view in views) or isinstance(self.m["tmp"]["intel_results"], dict)
        if deps_used:
            for sid in ("SRC-OSV", "SRC-CISA-KEV", "SRC-EPSS", "SRC-FIRST-CVSS"):
                if sid not in ids:
                    ids.append(sid)
            aliases = []
            for view in views:
                source = view["finding"].get("source") or {}
                aliases += [source.get("advisory_id") or ""] + list(source.get("aliases") or [])
            if any(isinstance(item, str) and item.startswith("GHSA-") for item in aliases) and "SRC-GHSA" not in ids:
                ids.append("SRC-GHSA")
        return ids

    def source_lines(self):
        by_id = dict((item.get("id"), item) for item in self.m["sources"] if isinstance(item, dict))
        ids = [sid for sid in self._used_source_ids() if sid in by_id]
        if not ids:
            return ["- この報告書が参照した出典の記録はありません"]
        lines = ["| ID | 名称 | 確認日 | 利用条件 |", "|---|---|---|---|"]
        full = []
        for sid in ids:
            item = by_id[sid]
            terms = item.get("terms") if isinstance(item.get("terms"), str) else "記載なし"
            lines.append("| %s | %s | %s | %s |" % (mask.cell(sid), mask.cell(item.get("title") or sid), mask.cell(item.get("last_reviewed") or "記載なし"), mask.cell(terms)))
            if mask.cell(terms) != mask.inline(terms):
                full.append("- %s: %s" % (mask.inline(sid), mask.inline(terms)))
        if full:
            lines += ["", "利用条件の全文（表で切り詰めたもの）:"] + full
        dates = self.fetch_dates()
        if dates:
            lines += ["", "照会の取得日:"] + ["- " + line for line in dates]
        return lines

    def fetch_dates(self):
        out = []
        stamps = []
        for view in self.listed + self.accepted + self.withdrawn:
            source = view["finding"].get("source") or {}
            if isinstance(source.get("fetched_at"), str):
                stamps.append(source["fetched_at"])
        if stamps:
            out.append("依存の助言（%s）: %s 〜 %s" % ("OSV ほか", mask.inline(min(stamps)), mask.inline(max(stamps))))
        results = self.m["tmp"]["intel_results"]
        kev = ((results or {}).get("sources") or {}).get("kev") if isinstance(results, dict) else None
        if isinstance(kev, dict) and kev.get("catalog_version"):
            out.append("KEV: カタログ %s（公開 %s）" % (mask.inline(str(kev["catalog_version"])), mask.inline(str(kev.get("date_released") or "記載なし"))))
        return out

    # ---- 2 ファイル ----

    def detail_lines(self):
        lines = self.header_lines()
        lines += [""] + self.detail_notes()
        lines += ["", "## 1 要約"] + self.summary_sections(3)
        lines += ["", "## 2 実施概要"] + self.overview_lines()
        lines += ["", "## 3 指摘一覧"] + self.list_lines()
        lines += ["", "## 4 指摘詳細"] + self.details_lines()
        lines += ["", "## 5 網羅の状況"] + self.coverage_lines()
        lines += ["", "## 6 撤回・受容"] + self.suppression_lines()
        lines += ["", "## 7 付録"] + self.appendix_lines()
        return lines


def _text(lines):
    return "\n".join(lines).rstrip("\n") + "\n"


def compose(m):
    """(要約の本文, 詳細の本文, Report)。伏せ残しの走査と伏せた印の数の差し込みは finalize が行う"""
    report = Report(m)
    return _text(report.summary_lines()), _text(report.detail_lines()), report


def finalize(summary, detail):
    """書く前の最後の走査: 伏せ残しがあれば文書の全体を伏せ、なお残れば書かない。伏せた印の数を差し込む"""
    residual = 0
    texts = []
    for text in (summary, detail):
        found = mask.scan(text)
        if found:
            residual += len(found)
            text = mask.mask(text)
            if mask.scan(text):
                raise mask.MaskError("報告書に伏せられない値が残るため、書きません")
        texts.append(text)
    count = sum(mask.count_markers(text) for text in texts)
    texts = [text.replace(MASKED_SLOT, "%d" % count) for text in texts]
    return texts[0], texts[1], count, residual


def write_reports(deps, ctx, run_id, summary, detail):
    folder = ctx.path_of("%s/%s" % (REPORTS_DIR, run_id))
    roots = ctx.roots(deps)
    safe_io.ensure_dir(folder, roots)
    summary_path = os.path.join(folder, SUMMARY_NAME)
    detail_path = os.path.join(folder, DETAIL_NAME)
    safe_io.write_text(summary_path, summary, roots)
    safe_io.write_text(detail_path, detail, roots)
    return safe_io.to_slash(folder), safe_io.to_slash(summary_path), safe_io.to_slash(detail_path)


def _envelope_reasons(report):
    codes = []
    for view in report.listed:
        codes += view["codes"]
    for key in ("intel_results", "intel_deps", "inventory"):
        doc = report.m["tmp"][key]
        if isinstance(doc, dict):
            codes += [code for code in doc.get("reasons") or [] if isinstance(code, str)]
    return report._codes(codes)


def render(deps, run_id):
    """B28 の本体。2 ファイルを書き、実行記録に report_rendered を足して封筒を返す"""
    m = collect(deps, run_id)
    summary, detail, report = compose(m)
    summary, detail, masked, residual = finalize(summary, detail)
    folder, summary_path, detail_path = write_reports(deps, m["ctx"], run_id, summary, detail)
    facts = report.facts()
    digests = {"summary": jsonio.sha256_hex(summary.encode("utf-8")), "detail": jsonio.sha256_hex(detail.encode("utf-8"))}
    line_counts = {"summary": summary.count("\n"), "detail": detail.count("\n")}
    run_log.append_event(
        deps,
        m["ctx"],
        EVENT_NAME,
        {
            "summary_sha256": digests["summary"],
            "detail_sha256": digests["detail"],
            "findings": facts["findings"],
            "tentative": facts["tentative"],
            "indeterminate": facts["indeterminate"],
            "not_performed": facts["not_performed"],
            "annotated": facts["annotated"],
            "masked": masked,
            "residual_masked": residual,
            "ledger_seq": m["ledger_rows"],
        },
    )
    display = [
        "報告書を作りました（要約は共有しやすい形、詳細は取扱注意）",
        "要約: " + summary_path,
        "詳細: " + detail_path,
        "指摘 %d 件（人の確認待ち %d 件・推定 %d 件・判定不能 %d 件）・%s"
        % (facts["findings"], facts["waiting"], facts["tentative"], facts["indeterminate"], report.coverage_line("一覧は詳細の冒頭の注記と 5 部")),
    ]
    if report.pending:
        # H-1 の (c): 取り込みの終わっていない packet の範囲を未判定として出したこと（「異常なし」に数えていない）
        display.append("取り込みの終わっていない packet %d 件（%s）は、結果を台帳に取り込んでいないため、その範囲を未判定として"
                       "報告書に出しました（「異常なし」に数えていません）" % (len(report.pending), _join(item["id"] for item in report.pending)))
    if report.customer:
        display.append("提出前の確認:")
        display += [line.replace(MASKED_SLOT, "%d" % masked) for line in report.submission_lines(markdown=False)]
    else:
        display.append("提出前の確認: 推定 %d 件・判定不能 %d 件。%s" % (facts["tentative"], facts["indeterminate"], fixedtext.get("FT-F2")))
    next_steps = []
    if m["entry"]:
        rest = ("session end --run " if m["report_only"] else "tree verify --run ") + run_id
        next_steps.append(output.bash_next(m["entry"], rest))
    data = {
        "report_dir": folder,
        "summary_path": summary_path,
        "detail_path": detail_path,
        "sha256": digests,
        "lines": line_counts,
        "facts": facts,
        "masked": masked,
        "residual_masked": residual,
        "previous_report": m["previous_report"],
        "ledger_rows": m["ledger_rows"],
        "not_ingested": [item["id"] for item in report.pending],
    }
    return output.envelope(CMD, run_id, 0, reasons=_envelope_reasons(report), display=display, next_=next_steps, data=data)


def main(argv, deps=None):
    """B28 `report render --run <R>`"""
    argv = list(argv)
    if len(argv) != 4 or argv[:3] != ["report", "render", "--run"] or not schema.is_run_id(argv[3]):
        raise BBError("使い方: report render --run <run_id>", exit_code=2)
    deps = deps_mod.ensure(deps)
    return output.emit(render(deps, argv[3]))
