# 報告書 3 ファイルの生成（B28）
# - B28 `report render --run <R>`: 指摘台帳の今の状態・この実行の記録・作業フォルダの材料から、
#   summary.md（要約。共有しやすい形。コード・所在・再現手順を含めない。50 行以内）と、detail.md（詳細。取扱注意。受託側の手元の
#   記録と理由コードも載せる）と、HTML（Report_{対象の名前}_yyyyMMdd.html。顧客への報告とエンジニアの確認に使う。report_html.py）を
#   作る。台帳は変えない（実行記録に report_rendered の出来事を 1 行足すだけ）
# - 3 つのファイルは、同じ章立てと節の名前を使う（outline.py: 1 総括 → 2 診断の概要 → 3 診断結果 → 4 指摘の詳細 → 5 診断範囲 → 付録）。
#   要約は、その中の 5 つの節の抜き出し
# - 指摘は、同じ内容（観点か依存のパッケージ）を 1 つの親にまとめ、該当箇所を子として並べる（集約は grouping.py、中身は
#   findings.py）。件数は、指摘（親）・該当箇所（子）・指摘 ID（台帳の 1 件ごと）の 3 つを、どれの数か分かるように書く
# - 置き場所は成果物の置き場所（core/outputs.py。対象のリポジトリの直下の .agent/.local の下か、ホーム側）の
#   yyyyMMdd_reports/。同じ日の 2 回目の実行からは番号を付け、前の報告書を上書きしない。実行 ID との対応は、対象フォルダの
#   runs/{run_id}/report.json に残す（報告書を書いた後、出来事を足す前に書く）
# - 数値・ID・版・引用はスクリプトの出力（台帳・実行記録・登録簿と照合した記録・知識資産）だけを使う。総合判定の語を出さない。
#   判定不能・未実施・未照合を「該当なし」「解消」と書かない。理由コードは詳細にだけ出し、一覧には先頭 1 件の短い表示
# - 固定文は fixed-texts.json の逐語（core/fixedtext）。対象由来・エージェント・利用者の文は mask.py で伏せてから、
#   コードブロックに入れるか記号を逃がして埋め込む。書く前に全体をもう一度走査し、伏せ残しがあれば、Markdown は全体を伏せ、
#   HTML は作らない（HTML は文字参照を解いて伏せ直すとタグが壊れるため。要約と詳細は書き、画面に理由を出す）
# - 台帳か実行記録の連鎖が登録簿と一致しなければ検査不能（終了コード 12）。報告書は書かない
# - 次の手順: audit・retest は tree verify（B30）、report-only は session end（B31）
#
# 読む材料（無い・読めないものは「記録なし」と書き、黙って省かない）:
#   state.json（args・hook・attended）・登録簿と照合した scope.json・consent.json・runs/<R>/plan.json（scope の読み手を使う）・
#   台帳（ledger.jsonl）と断片（evidence/。ハッシュを照合）・この実行の実行記録（ledger_ingest・retest_selected・
#   acceptance_checked・probe_capability の出来事）・作業フォルダの tmp/ の preflight.json（B05）・inventory.json（B15）・
#   intel-deps.json（B18）・intel-results.json（B19）・work.json（B16）・知識資産（観点表・出典一覧）と参照資料の確認日
#   （refresh/refresh_scan の freshness_summary。最も古い確認日・欄の不正の件数・読めない資産だけを受け取る。確認の目安
#   〔next_review_due〕を過ぎた資料の件数と点検の記録 last_checked は報告書に出さない。目安を過ぎても止めない）
# - 取り込みの終わっていない packet: 発行済み（work.json）で実行記録に取り込みの終わり（ok か blocked）
#   が無い packet は、作業フォルダの packets/ の packet の観点とファイルを、上限の未判定（_limit_records）と同じ形で未判定にする
#   （その段は「未実施（取り込みの終わっていない packet）」、観点は「異常なし」にしない）。留意事項に件数、診断範囲の章に一覧を出す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timezone

import scope as scope_common
from core import BBError, fixedtext, jsonio, knowledge, names, output, outputs, paths, reasons, registry, safe_io, schema, window
from core import deps as deps_mod
from inventory import inventory as inventory_mod
from inventory import work as work_mod
from ledger import coverage, fingerprint, severity, state_map
from ledger import ledger as ledger_mod
from refresh import refresh_scan
from report import findings as findings_mod
from report import consequences, grouping, local_paths, mask, outline, parts, report_html, sections
from report.parts import See, Text
from report.parts import count_of as _count
from report.parts import dict_of as _dict
from report.parts import join_text as _join
from report.sections import AREA_LABELS, CUSTOMER_DYNAMIC_LINE, CVSS_LEGEND, MANUAL_NOTE, NOT_REVIEWED_RELEASE, REPORT_ONLY_LABEL, WHEN_LABELS, WHEN_UNKNOWN  # noqa: F401（CVSS_LEGEND は試験が読む）
from runlog import run_log
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard

CMD = "report render"
SUMMARY_MAX_LINES = 50
NUMBERS_SHOWN = 10  # 文の中に並べる番号の数（残りは件数）
FIXED_VERSIONS_SHOWN = 8
TOP_N = 3
REST_SHOWN = 5  # 優先対応事項に入らなかった指摘の、題名を並べる数（残りは件数）
IDS_SHOWN = 3
EVENT_NAME = "report_rendered"
TREE_RECORD, TREE_SCHEMA = "tree-before.json", "bb.tree/1"  # 開始前の対象の記録（tree/tree_guard.py の BEFORE_NAME と SCHEMA）
TMP_MAX_BYTES = 256 * 1024 * 1024
MASKED_SLOT = "{{masked_count}}"
HTML_SKIPPED = "HTML の報告書は作りませんでした（秘匿の検査で、伏せ残しの疑いのある文が見つかったため）。要約と詳細を使ってください"
HTML_FAILED = "HTML の報告書は書けませんでした（%s）。要約と詳細を使ってください"
# 作業フォルダの tmp/ のほかの担当の出力（名前と schema は書き手のモジュールの定数と同じ）
TMP_DOCS = {
    "preflight": ("preflight.json", "bb.preflight/1"),  # preflight/preflight.py の RECORD_NAME・SCHEMA
    "inventory": (inventory_mod.INVENTORY_FILE, inventory_mod.SCHEMA),
    "intel_deps": ("intel-deps.json", "bb.intel-deps/1"),  # intel/lockfile.py の DEPS_FILE・DEPS_SCHEMA
    "intel_results": (ledger_mod.INTEL_RESULTS_FILE, ledger_mod.INTEL_RESULTS_SCHEMA),
    "work": ("work.json", "bb.work/1"),  # inventory/work.py の WORK_FILE・SCHEMA
    "retest_static": ("retest-static.json", "bb.retest-static/1"),  # ledger/judge.py の STATIC_FILE・STATIC_SCHEMA
}

# ---- 表示のラベル（内部の符号は日本語のラベルだけで出す）----

# 顧客の承諾の記録の役割の符号の表示名（表示だけ。記録と封筒の値は変えない）。access_admin・delegate は scope/ask.py の ③ の
# 選択肢と references/ops/consent-template.md の 4 章の語、operator（scope/consent.py の VERIFIED_BY_ROLE）は同じ文書の「受託側
# （利用者）」。一覧に無い符号はそのまま出さない
ROLE_LABELS = {"access_admin": "顧客のアクセス管理者", "delegate": "委任を受けた顧客の担当者", consent_mod.VERIFIED_BY_ROLE: "受託側（利用者）"}
ROLE_NOT_LISTED = "一覧に無い値（承諾の記録を確かめてください）"
KIND_NAMES = {"audit": "診断", "retest": "再確認"}  # 報告書の種別（命令の名前を書かない）
DEVELOPER, AUDITOR = "開発担当者", "診断担当者"
WHO_LABELS = {"static": DEVELOPER, "config": "開発・運用担当者", "deps": "開発担当者（依存関係の管理）"}
# 顧客の資産の報告書に添える、「担当」の読み方（どちらの会社かは決めていない）
WHO_NOTE = "。「担当」は役割です。どちらの会社が行うかは、契約と体制に合わせて決めてください"
READ_NAMES = {"static": "コード", "config": "設定", "deps": "依存の記録"}  # 診断の種類ごとの、読んだ物の名前
WHEN_GUESS = "修正を依頼する前"  # 推定の指摘の確認の目安
# 未実施の診断項目を診断するときに、変えること（未実施の理由ごと。ほかの理由は、同じ条件での再実行）
UNDONE_STEPS = (("area_not_selected", "診断の種類を加えて"), ("not_queried", "依存の照会を承認して"), ("limit_exceeded", "範囲を絞って"))
# 対応が必要な該当箇所の、状態と確度の組（この順に並べる）と、要ること（findings.need_of）の言い方
STATE_ROWS = (("open", False), ("open", True), ("fix_pending", False), ("fix_pending", True))
NEED_NOTES = {
    findings_mod.NEED_FIX: "修正が必要",
    findings_mod.NEED_CONFIRM: "診断担当者の確認が必要",
    findings_mod.NEED_RECHECK: "再確認が必要",
}
SEVERITY_ROWS = ("critical", "high", "medium", "low", "unclassified", "unrated")
MAIN_SEVERITIES = ("critical", "high", "medium", "low")
STATE_COLUMNS = ("open", "fix_pending", "fixed", "accepted")
# 件数の表の列（状態, 推定だけか）。全体の状況の図の行と同じ分け方にして、同じ名前の数が食い違わないようにする
COUNT_COLUMNS = STATE_ROWS + (("fixed", False),)
LISTED_STATES = ("open", "fix_pending", "fixed")
ACTIVE_STATES = grouping.ACTIVE_STATES
RESULT_ORDER = ("resolved", "partial", "unresolved", "indeterminate", None)  # 再確認の結果を並べる順（None は、判定の記録なし）
CONTRACT_ITEMS = ("個人データの扱い", "契約終了時の返却と削除")  # scope/consent.py の contract_warnings の項目名
COMPACT_ROWS = 4  # 要約を詰めるときの、診断していない範囲の表の行の数（残りは件数）
CHAPTER_NOTE = "章の番号（「3 診断結果」など）は、HTML の報告書のもの"  # 要約だけを読む人への、章の指す先

# ---- 固定の文（固定文の ID を持たない、本モジュールの決まった言い回し）----

HOOK_NOTE = "フック未稼働。書き込みは事後検出のみ"  # references/evidence/report-structure.md の 2 章
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")


# ---- 材料の読み込み ----


def _tz(deps):
    return deps.local_tz or timezone.utc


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


def _previous_report(ctx, run_id, coverage=None):
    """この実行より前の、報告書のある最新の実行（無ければ None）。coverage を渡せば、その種類の診断範囲を載せた報告書だけから選ぶ"""
    runs = [name for name in outputs.reported_runs(ctx.target_dir) if name != run_id]
    if coverage is not None:
        runs = [name for name in runs if (outputs.load_report(ctx.target_dir, name) or {}).get("coverage") == coverage]
    return max(runs) if runs else None


def _entry(deps, run_id):
    """next の命令の ENTRY（診断区間の印の綴り。無ければこの木の実体パス）。命令に入れられない文字を含めば None"""
    entry = scope_common.entry_spelling(deps, run_id)
    if not isinstance(entry, str) or any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _compromised_count():
    """既知の侵害版の一覧の件数（読めなければ None）"""
    try:
        entries = knowledge.load("compromised").get("entries")
    except BBError:
        return None
    return len(entries) if isinstance(entries, list) else None


def _compromised_names():
    """既知の侵害版の一覧の項目の ID → もとになった勧告の ID（GHSA・CVE・OSV の順。一覧を読めなければ空）"""
    try:
        entries = knowledge.load("compromised").get("entries")
    except BBError:
        return {}
    out = {}
    for entry in entries if isinstance(entries, list) else []:
        found = _dict(_dict(entry).get("identifiers"))
        out[_dict(entry).get("id")] = [name for kind in ("ghsa", "cve", "mal", "pysec", "osv") for name in found.get(kind) or [] if isinstance(name, str)]
    return out


def pending_packets(deps, run_id, work, events):
    """取り込みの終わっていない packet（inventory/work.py の outstanding）と、その範囲。観点は packet のファイルの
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


def _local_places(deps, ctx, run_id):
    """報告書の文から外す、利用者の端末の場所 [(名前, 絶対パス)]"""
    home = os.path.abspath(deps.home_base)
    for _part in names.DATA_ROOT_RELATIVE:
        home = os.path.dirname(home)
    places = [(local_paths.TARGET, ctx.target_realpath), ("作業フォルダ", paths.work_dir(deps, run_id)), ("診断の記録の保存先", ctx.target_dir), ("ホーム", home)]
    if not safe_io.same_path(ctx.data_root, deps.home_base):
        # 保存先が作業領域のリポジトリの側なら、そのリポジトリの場所も外す
        places.append(("作業領域", _above(ctx.data_root)))
    return places


def _above(data_root):
    """保存先の基点から、names.DATA_ROOT_RELATIVE の部分を外した所"""
    folder = os.path.abspath(data_root)
    for _part in names.DATA_ROOT_RELATIVE:
        folder = os.path.dirname(folder)
    return folder


def _tree_record(deps, run_id):
    """開始前の対象の記録（B06）の、版に要る欄だけ {method, git}（無い・読めない・別の実行の物は None）"""
    work = paths.work_dir(deps, run_id)
    try:
        doc = safe_io.read_json(os.path.join(work, TREE_RECORD), base=work, max_bytes=TMP_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != TREE_SCHEMA or doc.get("run_id") != run_id:
        return None
    return {"method": doc.get("method"), "git": doc.get("git")}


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
    tmp["tree"] = _tree_record(deps, run_id)
    try:
        sources = knowledge.items("sources")
    except BBError:
        sources = []
    table = severity.load()
    today = now.astimezone(tz).date()
    previous = _previous_report(ctx, run_id)
    audited = _previous_report(ctx, run_id, outputs.COVERAGE_AUDIT)
    return {
        "run_id": run_id,
        "ctx": ctx,
        "local_places": _local_places(deps, ctx, run_id),
        "state": state,
        "args": args,
        "mode": state["mode"],
        "report_only": args.get("report_only") is True,
        "covers": outputs.COVERAGE_NONE if args.get("report_only") is True else outputs.COVERAGE_RETEST if state["mode"] == "retest" else outputs.COVERAGE_AUDIT,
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
        # 取り込みの終わっていない packet（作業の状態と実行記録の取り込みの出来事から）
        "pending": pending_packets(deps, run_id, tmp["work"], loaded["events"]),
        "freshness": refresh_scan.freshness_summary(today),
        "viewpoints": knowledge.items("viewpoints"),
        "sources": sources,
        "compromised_count": _compromised_count(),
        "compromised_names": _compromised_names(),
        "decision_notices": list(table.notices),
        "decision_status": table.status,
        "previous_report": previous,
        # 前回の報告書を指す文（実行 ID と、置き場所のフォルダとファイルの名前）
        "previous_label": outputs.report_label(ctx.target_dir, previous) if previous else None,
        "audited_label": outputs.report_label(ctx.target_dir, audited) if audited else None,  # 前に診断した実行（診断範囲を載せた報告書）
        "attended": scope_common.attended_value(state),
        "permission_mode": scope_common.permission_mode(deps, run_id),
        "entry": _entry(deps, run_id),
    }


# ---- 文の部品 ----


def _package_key(package):
    """依存の鍵（エコシステム, 名前, 版）"""
    return tuple(str(package.get(field)) for field in ("ecosystem", "name", "version"))


def _numbers(items):
    """番号の並び（多ければ、後ろは数で示す）"""
    more = len(items) - NUMBERS_SHOWN
    return _join(items[:NUMBERS_SHOWN] + (["ほか %d" % more] if more > 0 else []))


def role_label(code):
    """顧客の承諾の記録の役割の表示名。記録が無ければ「記録なし」、一覧に無い符号はそのまま出さない"""
    if not isinstance(code, str) or not code:
        return "記録なし"
    return ROLE_LABELS.get(code, ROLE_NOT_LISTED)


class Report(sections.ReportSections):
    """材料から 3 つのファイルの中身を作る（純粋。書き込みなし）"""

    def __init__(self, m):
        self.m = m
        self.smap = state_map.load()
        self.book = reasons.book()
        self.today = m["today"]
        self.tz = m["tz"]
        self.vp = dict((item.get("id"), item) for item in m["viewpoints"] if isinstance(item, dict))
        self.hider = local_paths.Hider(m.get("local_places") or ())
        views = [self._view(self.hider.deep(finding)) for finding in m["findings"]]
        views.sort(key=lambda view: severity.priority_key(view["finding"]))
        self.views = views
        self.listed = [view for view in views if view["state"] in LISTED_STATES]
        waiting_ids = set(view["id"] for view in self.listed if findings_mod.is_waiting(view))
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
        # 取り込みの終わっていない packet（網羅の前に読む）
        self.pending = [item for item in m.get("pending") or [] if isinstance(item, dict) and isinstance(item.get("id"), str)]
        self.lost = self._unrecorded()
        self.coverage = self._coverage()
        self.customer = self._customer()
        # この実行の再検査の要素（指摘の ID → 要素の並び。再確認だけ）
        rows = [row for row in _dict(m["tmp"].get("retest_static")).get("findings") or [] if isinstance(row, dict)]
        self.rechecked = dict((row.get("finding_id"), [element for element in row.get("elements") or [] if isinstance(element, dict)]) for row in rows)
        # 指摘（親）と該当箇所（子）: 重大度の高い順。推定だけの親は後ろの組に分け、この順に番号を付ける。KEV に載った物がある親は、推定だけでも
        # 重大度の順に入れる（該当するか分からなくても High として扱い、先に確かめるため）
        self.finding_content = findings_mod.FindingContent(self)
        groups = grouping.build(self.listed)
        self.main_groups = [group for group in groups if not findings_mod.group_waiting(group) or self.has_kev(group)]
        self.waiting_groups = [group for group in groups if findings_mod.group_waiting(group) and not self.has_kev(group)]
        self.groups = grouping.assign_numbers(self.main_groups + self.waiting_groups)
        self.contents = [self.finding_content.group(group) for group in self.groups]
        self.spots = [spot for group in self.groups for spot in group.spots]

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
            "confidence": severity.confidence_of(finding),
            "level": severity.level_of(finding),
            "area": finding["area"],
            "regression": regression,
            "codes": self._codes((regression or {}).get("reasons")),
            "viewpoint": self.vp.get(finding["class"]["viewpoint_id"]) or {},
        }

    def local_date(self, text):
        return findings_mod.local_date(text, self.tz)

    def _what(self, code):
        return self.book.get(code)["what"]

    def _next(self, code):
        return self.book.get(code)["next"]

    def dynamic_not_performed(self, view):
        regression = view["regression"] or {}
        return regression.get("result") == "indeterminate" and "DYNAMIC_NOT_PERFORMED" in view["codes"] and regression.get("static_outlook") == "likely_resolved"

    def status_text(self, view):
        """一覧の状態欄（写像表の表示。判定不能は先頭 1 件の短い表示を足す。DYNAMIC_NOT_PERFORMED は、静的な再検査の見込みを足す）"""
        text = view["display"]
        regression = view["regression"] or {}
        if self.dynamic_not_performed(view):
            return text + "・コードでは解消の見込み"
        if regression.get("result") == "indeterminate" and view["codes"]:
            return text + "・" + self._what(view["codes"][0])
        return text

    def checked_text(self, view):
        """修正を確認した範囲（静的のみ・検証環境。修正を含む版かを確かめていなければ、その旨を添える）"""
        regression = view["regression"] or {}
        found = (self.smap.range_labels or {}).get(regression.get("range")) or "記録なし"
        return found + ("（%s）" % self.smap.version_declared if regression.get("version_check") == "declared" else "")

    # ---- 診断範囲（網羅の閉包）----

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
            # 取り込みの終わっていない packet のある段は「実施済み」としない（「未実施（取り込みの終わっていない packet）」）
            if area in pending_areas:
                skips[area] = coverage.NOT_INGESTED
                continue
            # 依存の段は、照会の失敗の記録（依存の packet の取り込みで足したもの）があれば「実施済み」としない
            # （「未実施（照会の失敗。影響 N 件）」）
            failed = coverage.lookup_failed_area(records) if area == "deps" else None
            if failed is not None:
                skips[area] = failed
                continue
            # 選んだ診断の種類でも、その種類の観点に判定の記録が 1 件も無ければ「実施済み」としない
            if any(area in ((self.vp.get(vid) or {}).get("areas") or []) for vid in records):
                continue
            if area == "deps" and (intel.get("query") is not True or m["tmp"]["intel_results"] is None):
                skips[area] = "not_queried"
            elif self._no_files(area):
                skips[area] = "no_files"
            else:
                skips[area] = "undetermined"
        return skips

    def _no_files(self, area):
        """その段の packet の計画が済んで 1 件も無い（診断する種類のファイルが対象に見つからなかった）か"""
        phase = _dict(_dict(_dict(self.m["tmp"]["work"]).get("phases")).get(area))
        return area != "deps" and phase.get("planned") is True and phase.get("packets") == 0

    def _limit_records(self, records, skips):
        """上限で止めた段（limit_exceeded）の観点すべてに、未判定の記録（limit_exceeded）を 1 件ずつ足した写しと、足した観点の
        ID の集合。同じ段のほかの packet が「異常なし」を記録していても、未完了の packet の分を黙って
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
        """取り込みの終わっていない packet の観点（packet のファイルの viewpoint_ids。読めなければその段の観点すべて）に、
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

    def _lost_records(self, records):
        """照合では当たったのに指摘に入っていない依存（self.lost）があるとき、依存の観点に未判定の記録（unrecorded）を 1 件ずつ足した写し。解釈の担当が
        「異常なし」と書いていても、「指摘なし」にしない（_pending_records と同じ形）。元の records は変えない"""
        merged = dict((vid, list(entries)) for vid, entries in records.items())
        for vid, item in self.vp.items() if self.lost else ():
            if "deps" in (item.get("areas") or []):
                merged.setdefault(vid, []).append({"result": "blocked", "reason": coverage.UNRECORDED})
        return merged

    def _coverage(self):
        m = self.m
        if m["mode"] == "retest":
            return self._retest_coverage()
        areas = [] if m["report_only"] else [area for area in coverage.AREAS if area in (m["args"].get("areas") or [])]
        records = self._records()
        skips = self._area_skips(areas, records)
        records, limited = self._limit_records(records, skips)
        records, waiting = self._pending_records(records)
        records = self._lost_records(records)
        closure = coverage.closure(m["viewpoints"], areas, records, area_skips=skips, mode="audit")
        # 台帳に残る指摘（直していない・受容）のある観点。この実行で検出しなくても「指摘なし」とは書かない
        active = set(view["finding"]["class"]["viewpoint_id"] for view in self.active)
        accepted = set(view["finding"]["class"]["viewpoint_id"] for view in self.accepted)
        withdrawn = set(view["finding"]["class"]["viewpoint_id"] for view in self.withdrawn)
        for row in closure["rows"]:
            vid = row["viewpoint_id"]
            row["standing"] = "以前の指摘あり" if vid in active else "受容した指摘あり" if vid in accepted else None
            if row["result"] == "finding" and vid not in active and (vid in accepted or vid in withdrawn):
                row["settled"] = row["standing"] or "撤回した指摘あり"
            blocked = row.get("blocked_reasons") or []
            # 上限で止めた段の観点の未実施は、ほかの未判定の理由より上限を先に示す（「未実施（診断全体の上限で未完了）」）
            if row["viewpoint_id"] in limited and row["result"] == "not_performed" and "limit_exceeded" in blocked:
                row["reason"] = "limit_exceeded"
            # 取り込みの終わっていない packet の観点の未実施は、上限の次に先に示す
            elif row["viewpoint_id"] in waiting and row["result"] == "not_performed" and coverage.NOT_INGESTED in blocked:
                row["reason"] = coverage.NOT_INGESTED
            elif row["result"] == "not_performed" and coverage.UNRECORDED in blocked:
                row["reason"] = coverage.UNRECORDED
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

    def coverage_head(self):
        """診断範囲の見出しの語。未実施・一部未判定・判定不能が 1 件でも残れば「完了」と書かない"""
        return "診断範囲: " + ("未完了" if self.coverage["annotated"] else "完了")

    def _coverage_counts(self, outside=0):
        """判定が終わっていない物の数の文（在る物だけ。outside は、あわせて書く対象外の数）"""
        cov = self.coverage
        rows = (
            ("未実施", len(cov["not_performed"]), "項目"), ("対象外", outside, "項目"),
            ("一部未判定", len(cov["partial"]), "項目"), ("一覧に無い判定の記録", len(cov["unknown"]), "件"),
        )
        return _join("%s %d %s" % row for row in rows if row[1])

    def _retest_counts(self):
        """再確認の対象の (判定した数, 判定不能の数, 未実施の数)"""
        items = self.coverage["items"]
        judged = sum(1 for item in items if item["performed"] and item["result"] != "indeterminate")
        return judged, sum(1 for item in items if item["result"] == "indeterminate"), sum(1 for item in items if not item["performed"])

    def coverage_line(self):
        """診断範囲の 1 行（画面に出す短い形）"""
        cov = self.coverage
        head = self.coverage_head()
        if cov["kind"] == "retest":
            if not cov["selected"]:
                return head + "（再確認の対象の記録がありません）"
            return "%s（再確認の対象 %d 件: 判定 %d 件・判定不能 %d 件・未実施 %d 件）" % ((head, len(cov["items"])) + self._retest_counts())
        if self.m["report_only"]:
            return head + "（この実行では診断していません）"
        left = self._coverage_counts()
        return head + ("（%s）" % left if left else "")

    def reason_label(self, row):
        code = row.get("reason")
        if code == "area_not_selected" and self.m["report_only"]:
            return "この実行は報告書の再生成で、診断をしていない"
        return coverage.reason_label(code) if code else "理由の記録なし"

    def row_result(self, row):
        result = row["result"]
        if result == "not_performed":
            return (row["standing"] + "・" if row.get("standing") else "") + "未実施（%s）" % self.reason_label(row)
        if result == "clean" and row.get("standing"):
            return row["standing"] + "（今回の診断では検出なし）"
        if row.get("settled"):
            return row["settled"] + "（対応が必要な指摘はなし）"
        if result == "unsupported" and row.get("release") == NOT_REVIEWED_RELEASE:
            return "対象外（診断の対象としない）"
        return coverage.LABELS.get(result, result)

    def row_group(self, row):
        result = row["result"]
        if result == "unsupported":
            return MANUAL_NOTE
        group = coverage.REPORT_GROUPS.get(result, result)
        if result == "not_performed":
            return group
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
            word = "承諾の記録あり"
            # 承諾の期間は記録しないので、記録した日と、期間を承諾書で確かめる旨を出す（期間内とは書かない）
            day = consent_mod.recorded_day(consent, self.tz)
            recorded = "%s。%s" % (day, consent_mod.PERIOD_NOTE)
            names = consent_mod.contract_warnings(consent)
        else:
            word = "承諾の記録なし"
            recorded = day = "なし"
            names = list(CONTRACT_ITEMS)
        name = block.get("name") or ((consent or {}).get("customer") or {}).get("name") or "名前の記録なし"
        return {
            "name": name,
            "word": word,
            "recorded": recorded,
            "recorded_day": day,  # 顧客に渡す HTML の表紙（期間を承諾書で確かめる旨は、受託側が見る詳細に出す）
            "document_ref": self.hider.text((consent or {}).get("document_ref") or "記録なし"),
            "approver_role": role_label((consent or {}).get("approver_role")),
            "verified_by_role": role_label((consent or {}).get("verified_by_role")),
            "warnings": names,
            "ft_w": consent_mod.warning_line(names) if names else None,
        }

    # ---- 留意事項 ----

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
        """取り込みの終わっていない packet の注記（ファイルの所在は、診断範囲の章の一覧だけに出す）"""
        if not self.pending:
            return None
        return ("取り込みの終わっていない packet が %d 件あります（エージェントの結果を台帳に取り込む前に報告書を作りました）。"
                "その packet の範囲（ファイルと診断項目）は未判定で、「指摘なし」に数えていません" % len(self.pending))

    def notes(self, operator=True):
        """この実行の注記の行（固定文は逐語のまま）。参照資料の行は、欄の不正か読めない資産があるときだけ。operator=False は、契約の未確認の
        警告と、参照資料の欄の不正（資料の確認日などの記入の問題）を除く（顧客に渡す HTML と、渡すことのある要約）"""
        lines = []
        reference = sections.reference_note(self.m["freshness"], operator)
        if reference:
            lines.append(reference)
        if not self.hook_confirmed:
            lines.append(HOOK_NOTE)
        for ft in self.k_notes:
            lines.append(fixedtext.get(ft))
        if operator and self.customer and self.customer["ft_w"]:
            lines.append(self.customer["ft_w"])
        if self.expired:
            lines.append("受容の期限切れで未対応に戻した指摘: %d 件" % len(self.expired))
        unknown = [view for view in self.active if severity.kev_unknown(view["finding"])]
        if unknown:
            lines.append(sections.KEV_UNKNOWN_NOTE % len(unknown))
        if self.m["report_only"]:
            lines.append("この実行は%sです。診断はしていません（台帳の今の状態を示します）" % REPORT_ONLY_LABEL)
        limit = self.limit_info()
        if limit:
            lines.append(limit)
        pending = self.pending_line()
        if pending:
            lines.append(pending)
        if self.m["asset_class"] == "customer":
            lines.append(CUSTOMER_DYNAMIC_LINE)
        return lines

    # ---- 件数 ----

    @staticmethod
    def column_of(spot):
        """該当箇所の (状態, 推定だけか)。1 か所に指摘が 2 件以上あれば、いちばん進んでいない状態にする"""
        return findings_mod.state_of(spot.views), findings_mod.need_of(spot) == findings_mod.NEED_CONFIRM

    @staticmethod
    def column_name(state, tentative):
        return findings_mod.STATE_LABELS.get(state, state) + ("（推定）" if tentative else "")

    def state_tally(self, spots):
        """該当箇所の状態の内訳（「未対応 3・未対応（推定）1・修正確認済み 1」。図の行・件数の表と同じ分け方）"""
        return findings_mod.tally([self.column_of(spot) for spot in spots], lambda column: self.column_name(*column), COUNT_COLUMNS)

    def counts(self):
        """件数の表の材料: (列 [(状態, 推定だけか)], 行 [(重大度, 列ごとの該当箇所の数)])。重大度は、その箇所のいちばん高いもの。推定の列は、当たる
        箇所があるときだけ（受容と撤回は集約の外なので、表に入れず、下の注記に書く）"""
        cells = [(findings_mod.level_of(spot.views), self.column_of(spot)) for spot in self.spots]
        columns = [column for column in COUNT_COLUMNS if not column[1] or any(found == column for _level, found in cells)]
        rows = [(level, [sum(1 for cell in cells if cell == (level, column)) for column in columns]) for level in SEVERITY_ROWS]
        return columns, [(level, row) for level, row in rows if level in MAIN_SEVERITIES or any(row)]

    def active_groups(self):
        """未対応・修正確認待ちの該当箇所がある指摘（親）"""
        return [group for group in self.groups if any(view["state"] in ACTIVE_STATES for view in group.views)]

    def active_spots(self):
        return [spot for spot in self.spots if any(view["state"] in ACTIVE_STATES for view in spot.views)]

    def facts(self):
        return {
            "groups": len(self.groups),
            "spots": len(self.spots),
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

    def kind_text(self):
        """報告書の種別（HTML の表紙・要約と詳細の先頭）"""
        return "報告書の再生成" if self.m["report_only"] else KIND_NAMES.get(self.m["mode"], self.m["mode"])

    def created_text(self):
        return sections.local_time(self.m["now"], self.tz)

    def accepted_sentence(self):
        """受容した指摘の数の文（無ければ空）。修正したものと読み違えないように、件数の文には必ず添える"""
        if not self.accepted:
            return ""
        return "このほか、受容した指摘が %d 件あります（修正したものではありません）。" % len(self.accepted)

    def state_rows(self):
        """対応が必要な該当箇所の、状態と確度ごとの並び [(名前, 要ること, 該当箇所)]（在る物だけ。STATE_ROWS の順）。文と HTML の図が同じ数に
        なるように使う"""
        rows = []
        for column in STATE_ROWS:
            spots = [spot for spot in self.active_spots() if self.column_of(spot) == column]
            if spots:
                rows.append((self.column_name(*column), NEED_NOTES[findings_mod.need_of(spots[0])], spots))
        return rows

    def guess_groups(self):
        """対応が必要な該当箇所が、すべて推定の指摘（親）"""
        return [group for group in self.active_groups() if findings_mod.group_waiting(group)]

    def status_sentence(self):
        """全体の状況の文: 対応が必要な指摘（親）の数と重大度・該当箇所の状態の内訳・受容した数"""
        groups = self.active_groups()
        if not groups:
            return "対応が必要な指摘は 0 件です。" + self.accepted_sentence()
        levels = findings_mod.tally([findings_mod.level_of(group.views) for group in groups], severity.label, SEVERITY_ROWS)
        places = self.state_tally(self.active_spots())
        guesses = len(self.guess_groups())
        text = "対応が必要な指摘は %d 件です（%s重大度の内訳: %s）。該当箇所は %d か所です（状態の内訳: %s）。" % (
            len(groups), "うち推定だけのもの %d 件。" % guesses if guesses else "", levels, len(self.active_spots()), places
        )
        return text + self.accepted_sentence()

    def premise(self):
        """結果の前提の文（どこまで診断した結果か・だれの診断か）。件数から離すと件数だけが伝わるので、全体の状況の中に置く"""
        cov = self.coverage
        if cov["kind"] == "retest":
            words = findings_mod.tally([item["result"] if item["performed"] else None for item in cov["items"]], self._result_name, RESULT_ORDER)
            head = "再確認の対象 %d 件の結果は、%s です" % (len(cov["items"]), words) if cov["items"] else "再確認の対象の記録がありません"
        elif self.m["report_only"]:
            head = "この報告書は、記録に残る指摘の今の状態を示すもので、新しい診断はしていません"
        else:
            skipped = _join(AREA_LABELS[area] for area in coverage.AREAS if cov["area_status"][area]["reason"] in sections.NOTHING_DONE)
            head = "診断項目 %d 項目のうち、%d 項目を判定した結果です%s" % (len(cov["rows"]), self.coverage_shares()[0], "（%sの診断はしていません）" % skipped if skipped else "")
        lost = "%sが %d 件あります（「診断担当者の対応事項」を参照）。" % (sections.UNRECORDED_HEAD, len(self.lost)) if self.lost else ""
        return lost + head + "。AI による診断で、人の専門家による確認は含みません。"

    def _result_name(self, result):
        """再確認の結果の名前（判定の記録が無ければ「未実施」）"""
        return self.smap.result_label(result) if result else "未実施"

    def method_sentence(self):
        """どう診断したかの文（留意事項の先頭に置く）。人の確認・動いているシステム・悪用の有無について、確認していないことを先に書く。
        読んだ物は、この実行で行った診断の種類だけを書く（選んでいない種類や、診断するファイルが無かった種類まで読んだと読まれないように）"""
        cov = self.coverage
        read = []
        if cov["kind"] == "audit" and not self.m["report_only"]:
            read = [READ_NAMES[area] for area in coverage.AREAS if cov["area_status"][area]["status"] == "performed" and not self._no_files(area)]
        sent = _count(_dict(self.m["collation"]).get("sent"))
        tried = "動いている検証環境へ送った確認の要求は %d 件です" % sent if sent else "動いているシステムに要求は送っていません"
        return "AI がリポジトリの中身%sを読んで行った診断です。人の専門家による確認は含みません。%s。実際に悪用されたかどうかは確認していません。" % (
            "（%s）" % _join(read) if read else "", tried
        )

    def coverage_shares(self):
        """診断項目の内訳（判定した・未実施・対象外の数）。診断の報告書だけ（再確認と、報告書だけの実行は None）"""
        cov = self.coverage
        if cov["kind"] != "audit" or self.m["report_only"]:
            return None
        judged = sum(1 for row in cov["rows"] if row["result"] in ("clean", "finding"))
        undone = len(cov["not_performed"])
        return judged, undone, len(cov["rows"]) - judged - undone

    def coverage_sentence(self):
        """診断範囲の文（どこまで判定したか。未実施と対象外の規模が分かるように、全体の数と並べる）"""
        cov = self.coverage
        head = self.coverage_head() + "。"
        if cov["kind"] == "retest":
            if not cov["selected"]:
                return head + "再確認の対象の記録がありません。"
            judged, undetermined, missing = self._retest_counts()
            return head + "再確認の対象 %d 件のうち、%d 件を判定しました（判定不能 %d 件・未実施 %d 件）。" % (len(cov["items"]), judged, undetermined, missing)
        if self.m["report_only"]:
            where = "診断範囲は、診断を行った実行の報告書（%s）を参照してください。" % self.m["audited_label"] if self.m["audited_label"] else ""
            return head + "この実行は%sで、診断はしていません。%s" % (REPORT_ONLY_LABEL, where)
        judged, _undone, outside = self.coverage_shares()
        shown = self._coverage_counts(outside)
        text = "%s診断項目 %d 項目のうち、%d 項目を判定しました%s。" % (head, len(cov["rows"]), judged, "（%s）" % shown if shown else "")
        return text + ("ほかに、リポジトリの内容から判定できない項目が %d 項目あります（対象外）。" % len(cov["fixed_notes"]) if cov["fixed_notes"] else "")

    def count_table(self):
        """要約と詳細の、件数の表。状態を行にし、重大度は内訳で書く（列を 5 つ以内にしたまま、全体の状況の図と同じ行・同じ数にする）。
        重大度が決まっていないものは、在るときだけ別の欄に分ける（1 つの欄が長くなりすぎないように）"""
        columns, rows = self.counts()
        heads = [("重大度の内訳", [index for index, (level, _row) in enumerate(rows) if level in MAIN_SEVERITIES])]
        rest = [index for index, (level, _row) in enumerate(rows) if level not in MAIN_SEVERITIES]
        heads += [("重大度が未定のもの", rest)] if rest else []

        def line(name, values):
            kinds = [_join("%s %d" % (severity.label(rows[index][0]), values[index]) for index in indexes if values[index]) or "―" for _head, indexes in heads]
            return "| %s | %d か所 | %s |" % (name, sum(values), " | ".join(kinds))

        lines = ["| 状態 | 該当箇所 | %s |" % " | ".join(head for head, _indexes in heads), "|---|---|%s" % ("---|" * len(heads))]
        lines += [line(self.column_name(*column), [row[index] for _level, row in rows]) for index, column in enumerate(columns)]
        return lines + [line("合計", [sum(row) for _level, row in rows])]

    def count_notes(self):
        """件数の表の読み方（表の単位・直した物を含む全体の数・推定と判定不能の箇所の番号・表に入れていない受容と撤回）"""
        notes = ["表の数は、該当箇所の数です（1 つの指摘に、該当箇所が 2 か所以上あることがあります）。"]
        if self.groups:
            head = "修正確認済みを含めると、" if len(self.active_spots()) < len(self.spots) else ""
            notes.append("%s指摘 %d 件・該当箇所 %d か所（指摘 ID %d 件）です。" % (head, len(self.groups), len(self.spots), len(self.listed)))
        tentative = [spot.number for spot in self.spots if findings_mod.has_waiting(spot)]
        if tentative:
            notes.append("推定の指摘がある該当箇所: %s。" % _numbers(tentative))
        unknown = frozenset(view["id"] for view in self.indeterminate)
        unjudged = [spot.number for spot in self.spots if any(view["id"] in unknown for view in spot.views)]
        if unjudged:
            notes.append("再確認で判定不能だった該当箇所: %s。" % _numbers(unjudged))
        closed = _join(("受容した指摘 %d 件" % len(self.accepted) if self.accepted else "", "撤回した指摘（誤検知）%d 件" % len(self.withdrawn) if self.withdrawn else ""))
        if closed:
            notes.append("%sは、この表に入れていません（件数は、指摘 ID の数です）。" % closed)
        return notes

    # ---- 優先対応事項 ----

    def fixed_versions(self, package, advisory_id):
        """この実行の照会の結果から、その版の勧告の修正済みの版の並び（照会の結果に無ければ None）"""
        results = _dict(self.m["tmp"]["intel_results"])
        wanted = tuple(str(package.get(name)).lower() for name in ("ecosystem", "name", "version"))
        for item in results.get("packages") or []:
            if not isinstance(item, dict) or tuple(str(item.get(name)).lower() for name in ("ecosystem", "name", "version")) != wanted:
                continue
            for advisory in item.get("advisories") or []:
                if isinstance(advisory, dict) and advisory_id in [advisory.get("advisory_id")] + list(advisory.get("aliases") or []):
                    return [version for version in advisory.get("fixed_versions") or [] if isinstance(version, str)][:FIXED_VERSIONS_SHOWN]
        return None

    def fixes_of(self, views):
        """依存の指摘の、修正済みの版の文（照会元の値。どの勧告が直る版かを添える。指摘した版ごとに違えば、分けて書く。照会の結果に 1 つも無ければ空）"""
        fixes, lacking = {}, {}  # 指摘した版 → {修正済みの版の文: 勧告の ID の並び}・指摘した版 → 記録の無い勧告の数
        # 同じ版の部品が 2 つ以上の依存の記録にあると、同じ勧告が並ぶ。同じ事案の勧告（侵害版の一覧の項目と、もとになった勧告など）と一緒に、1 回だけ数える
        for members in self.finding_content.incidents([view for view in views if grouping.package_of(view)]):
            found = {}
            for view in members:
                package, advisory = grouping.package_of(view), (view["finding"].get("source") or {}).get("advisory_id")
                version, known = package.get("version"), _join(self.fixed_versions(package, advisory) or [])
                found[version] = found.get(version, False) or bool(known)
                rows = fixes.setdefault(version, {})
                if known and advisory not in rows.setdefault(known, []):
                    rows[known].append(advisory)
            for version, recorded in found.items():
                lacking[version] = lacking.get(version, 0) + (0 if recorded else 1)
        if not any(fixes.values()):
            return ""

        def advisories(ids):
            return _join(ids[:IDS_SHOWN] + (["ほか %d 件" % (len(ids) - IDS_SHOWN)] if len(ids) > IDS_SHOWN else []))

        def text_of(version):
            rows = fixes[version]
            shown = ["%s（%s）" % (known, advisories(ids)) for known, ids in list(rows.items())[:IDS_SHOWN]]
            shown += ["ほか %d とおり（該当箇所の欄にあります）" % (len(rows) - IDS_SHOWN)] if len(rows) > IDS_SHOWN else []
            parts_of = ["、".join(shown)] if shown else []
            parts_of += ["どの勧告も直る版に更新してください"] if len(rows) > 1 else []
            parts_of += ["修正済みの版の記録が無い勧告が %d 件あります" % lacking[version]] if lacking[version] else []
            return "。".join(parts_of)

        texts = dict((version, text_of(version)) for version in fixes)
        if len(set(texts.values())) == 1:
            return next(iter(texts.values()))
        return "。".join("版 %s: %s" % pair for pair in texts.items())

    def impact_sentence(self, group, views):
        """想定される影響の文（views は group の指摘。親の観点の、対応が必要な指摘から決める。句点なし）"""
        views = findings_mod.unresolved([view for view in views if grouping.key_of(view) == group.key] or views)
        first = max(views, key=lambda view: severity.order_rank(view["level"]))
        finding = first["finding"]
        if first["area"] == "deps" or (finding.get("severity") or {}).get("source") == "advisory":
            if any(self.finding_content.is_malicious(view) for view in views):
                return "悪性のコードを含むと報告された部品を使い続けることになり、情報を盗まれる・端末やサーバを操作されるおそれがあります"
            listed = [view for view in views if self.is_kev(view)]
            known = ""
            if listed:
                used = any(severity.applies(view["finding"]) for view in listed)
                known = "（KEV 掲載: 実際に悪用された報告があります。%s）" % ("影響する機能を呼び出す所も、コードで確認しました" if used else "影響を受ける条件に該当するかは、まだ確認できていません")
            return "公開されている弱点（既知の脆弱性）のある部品を使い続けることになり、その弱点を突かれるおそれがあります" + known
        text = consequences.of(finding["class"]["viewpoint_id"])
        if text is None:
            return "影響の大きさは、人が確認する必要があります"
        if first["level"] in severity.NON_LEVELS:
            return text + "（重大度の入力が欠けているか本プラグインの基準で決められないため、大きさは人が確認する必要があります）"
        return text

    def priority_note(self):
        """優先対応事項の下に添える断り（影響は一般的な説明・「担当」は役割）"""
        reproduced = any(view["confidence"] == "confirmed" for _group, views in self.recommended()[:TOP_N] for view in views)
        return consequences.caveat(reproduced) + (WHO_NOTE if self.customer else "")

    @staticmethod
    def firm_views(group):
        """対応が必要で、確度が追跡済み以上の指摘（指摘の親か、該当箇所の）"""
        return [view for view in group.views if view["state"] in ACTIVE_STATES and view["confidence"] in ("firm", "confirmed")]

    def main_task(self, group):
        """指摘で先に行うことと、その対象の指摘 (NEED_FIX・NEED_CONFIRM・NEED_RECHECK か None, 指摘の並び)。優先対応事項・対応の目安・診断担当者の
        対応事項は、どれもこれを使う（重ねたり、食い違ったりしないように）。
        未対応で追跡済み以上のものがあれば修正。無ければ、KEV に載った推定の確認（該当するか分からなくても急ぐ。同じ部品のほかの推定も一緒に確認する）と、
        修正確認待ちの再確認のうち、重大度の高い方（同じなら推定の確認）。どちらも無ければ、推定の確認"""
        firm = self.firm_views(group)
        waiting = [view for view in group.views if findings_mod.is_waiting(view)]
        if any(view["state"] == "open" for view in firm):
            return findings_mod.NEED_FIX, firm
        listed = [view for view in waiting if self.is_kev(view)]
        if listed and not (firm and severity.order_rank(findings_mod.level_of(firm)) > severity.order_rank(findings_mod.level_of(listed))):
            return findings_mod.NEED_CONFIRM, waiting
        if firm:
            return findings_mod.NEED_RECHECK, firm
        return (findings_mod.NEED_CONFIRM, waiting) if waiting else (None, [])

    def weighed_views(self, group):
        """優先対応事項の並びと重大度、修正の目安を決める指摘: 確度が追跡済み以上のもの（先に行うことの対象でなくても入れる。一覧の重大度と順に
        そろえるため）と、KEV に載った推定のもの（High として扱うため）、先に行うことの対象"""
        chosen = frozenset(view["id"] for view in self.firm_views(group) + self.main_task(group)[1])
        return [view for view in group.views if view["id"] in chosen or (findings_mod.is_waiting(view) and self.is_kev(view))]

    @staticmethod
    def urgent(views):
        """推定の指摘の確認を急ぐか（重大度が High 以上の指摘がある。KEV に載った指摘は、どれも High 以上）"""
        return any(severity.at_least(view["level"], "high") for view in views)

    def first_step(self, views):
        """修正を待たずに行う対応の (対応内容, 短い名前)（無ければ None）"""
        if any(self.finding_content.is_malicious(view) for view in views):
            return consequences.MALICIOUS_STEP
        steps = [consequences.FIRST_STEPS.get(view["finding"]["class"]["viewpoint_id"]) for view in views if view["state"] == "open"]
        return next((step for step in steps if step), None)

    def left_step(self, group):
        """修正確認済みだけの指摘に残る、コードの外の対応 (対応内容, 短い名前)（無ければ None）。対応の欄を、ただの「不要」にしないために使う"""
        return next((step for step in (self.finding_content.unchecked_step(view) for view in group.views) if step), None)

    def unchecked_steps(self):
        """直した（という申告のある）物に残る、済んだかを確かめていない、コードの外の対応 [(対応内容, 該当箇所の番号の並び)]"""
        found = {}
        for spot in self.spots:
            for step in dict.fromkeys(step[0] for step in (self.finding_content.unchecked_step(view) for view in spot.views) if step):
                found.setdefault(step, []).append(spot.number)
        return list(found.items())

    def handling(self, group):
        """指摘の (対応内容, 対応の目安, 担当)。先に行うこと（main_task）から決める。対応が要らなければ None"""
        task, views = self.main_task(group)
        if task is None:
            return None
        if task == findings_mod.NEED_CONFIRM:
            return "推定の確認", "直ちに" if self.urgent(views) else WHEN_GUESS, AUDITOR
        if task == findings_mod.NEED_RECHECK:
            return "再確認", WHEN_LABELS.get(findings_mod.level_of(views), WHEN_UNKNOWN), AUDITOR
        when = WHEN_LABELS.get(findings_mod.level_of(self.weighed_views(group)), WHEN_UNKNOWN)
        action, short = ("部品の更新・置き換え", "更新") if group.kind == grouping.KIND_PACKAGE else ("修正", "修正")
        first = self.first_step(views)
        if first:
            action = "%s、%s" % (first[0], action)
            when = when if when == WHEN_LABELS["critical"] else "%sは%s、%sは%s" % (first[1], WHEN_LABELS["critical"], short, when)
        return action, when, WHO_LABELS.get(views[0]["area"], DEVELOPER)

    def recommended(self):
        """優先対応事項にする指摘: 対応が必要で、確度が追跡済み以上か KEV に載った該当箇所がある親と、先に行うことの対象 [(親, 指摘の並び)]。並びは、
        weighed_views の重さで、同じなら一覧の順（修正確認済みの指摘は順を上げない。KEV に載っていない推定の指摘は、推定の確認を先に行う親でだけ
        数える）"""
        out = [(group, self.main_task(group)[1]) for group in self.main_groups]
        return sorted((item for item in out if item[1]), key=lambda item: (grouping.weight(self.weighed_views(item[0])), item[0].number))

    def _recommended_titles(self, group, views):
        """(優先対応事項の題名の並び, 親の指摘の題名か)。対象の指摘が、親の観点の物でない（同じ場所に当たった別の観点の物だけ）なら、その
        観点の名前にする"""
        keys = []
        for view in views:
            key = grouping.key_of(view)
            keys += [key] if key not in keys else []
        if group.key in keys:
            return [self.finding_content.title(group)], True
        return [self.finding_content.key_title(key, views) for key in keys], False

    def recommendation_items(self):
        """優先対応事項の材料（指摘の親ごとに、上位 3 件。文は伏せる前）"""
        items = []
        for group, views in self.recommended()[:TOP_N]:
            chosen = frozenset(view["id"] for view in views)
            spots = [spot for spot in group.spots if any(view["id"] in chosen for view in spot.views)]
            unsure = [spot for spot in group.spots if findings_mod.spot_waiting(spot) and spot not in spots]
            guess = "。推定" if self.main_task(group)[0] == findings_mod.NEED_CONFIRM else ""
            weighed = self.weighed_views(group)
            ids = [view["id"] for view in views[:IDS_SHOWN]]
            more = "ほか %d 件" % (len(views) - IDS_SHOWN) if len(views) > IDS_SHOWN else ""
            titles, own = self._recommended_titles(group, views)
            action, when, who = self.handling(group)
            items.append(
                {
                    "number": group.number,
                    "level": findings_mod.level_of(weighed),
                    "who": who,
                    "title": _join(titles) + ("" if own else "（指摘 %d の該当箇所）" % group.number),
                    "action": action,
                    "what": "指摘 %d%s%s" % (group.number, "" if own else " の該当箇所にある", "".join("「%s」" % title for title in titles)),
                    "ids": "該当箇所 %d か所（%s%s）。指摘 ID %s" % (len(spots), _numbers([spot.number for spot in spots]), guess, _join(ids + [more])),
                    "fixed": self.fixes_of(weighed),
                    "spots": spots,
                    "unsure": unsure,
                    "when": when,
                    "impact": self.impact_sentence(group, weighed),
                }
            )
        return items

    def rest_groups(self):
        """優先対応事項に入らなかった、対応が必要な指摘。推定だけの指摘も含む（優先対応事項と足すと、全体の状況の「対応が必要な指摘」の数に
        なる）"""
        top = frozenset(group.number for group, _views in self.recommended()[:TOP_N])
        return [group for group in self.active_groups() if group.number not in top]

    def rest_item(self):
        """優先対応事項に入らなかった、対応が必要な指摘の、数・題名・対応の文（無ければ None）。推定だけの指摘は、対応内容が「推定の確認」になる"""
        rest = self.rest_groups()
        if not rest:
            return None
        guesses = frozenset(group.number for group in self.guess_groups())
        named = ["指摘 %d「%s」（%s）" % (group.number, self.finding_content.title(group), self.handling_text(group)) for group in rest[:REST_SHOWN]]
        if len(rest) > REST_SHOWN:
            hidden = ["%d" % group.number for group in rest[REST_SHOWN:] if group.number in guesses]
            named.append("ほか %d 件%s" % (len(rest) - REST_SHOWN, "（うち推定だけのものは、指摘 %s）" % _numbers(hidden) if hidden else ""))
        return See("このほか、対応が必要な指摘が %d 件あります: %s。該当箇所は" % (len(rest), "、".join(named)), "list", "にあります。")

    def handling_text(self, group):
        """指摘の対応を 1 つの括弧に入れる短い形（「修正／計画的に／開発担当者」。KEV に載った物があれば、先に書く）"""
        text = findings_mod.HANDLING_SEP.join(value.partition("（")[0] for value in self.handling(group))
        return (findings_mod.KEV_MARK + "。" if self.has_kev(group) else "") + text

    def recheck_targets(self):
        """再確認が必要な該当箇所と、その対象の指摘 [(箇所, 指摘の並び)]: 確度が追跡済み以上の指摘が、どれも修正確認待ちの箇所（同じ箇所に推定の未対応が
        あっても落とさない）。優先対応事項の「再確認」に出したものは除く"""
        shown = frozenset(group.number for group, _views in self.recommended()[:TOP_N] if self.main_task(group)[0] == findings_mod.NEED_RECHECK)
        out = [(spot, self.firm_views(spot)) for spot in self.active_spots() if spot.group.number not in shown]
        return [(spot, firm) for spot, firm in out if firm and all(view["state"] == "fix_pending" for view in firm)]

    def _recorded(self, bad):
        """依存の指摘の記録 {(エコシステム, 名前, 版, 依存の記録のパス): 勧告の名前の集合}。修正確認済みは数えない（取り込めていれば未対応に戻るので、今も
        当たるなら書き落とされている）。bad は悪性の報告の分を見るときで、検証の AI が誤検知にしたものも、同じ理由で数えない"""
        found = {}
        for finding in self.m["findings"]:
            package = finding["location"].get("package")
            if package and finding["state"]["value"] != "fixed" and not (bad and ledger_mod.withdrawn_by_ai(finding)):
                names = findings_mod.incident_names(finding.get("source") or {}, self.m.get("compromised_names"))
                found.setdefault(_package_key(package) + (finding["location"]["path"],), set()).update(names)
        return found

    def _unrecorded(self):
        """この実行の照合（依存の棚卸しと照会）で、勧告か侵害版の一覧に当たったのに、指摘に入っていないものがある依存 [(名前, 版, 依存の記録のパス,
        侵害された版か)]（侵害された版が先）。解釈の担当の書き落としと、引用の不一致で取り込めなかったものを、黙って落とさないために使う"""
        deps, results = _dict(self.m["tmp"]["intel_deps"]), _dict(self.m["tmp"]["intel_results"])
        places = dict((_package_key(package), [place["path"] for place in package.get("locations") or []]) for package in deps.get("public") or [])
        wanted = [(_package_key(match), {"advisory_id": match.get("entry_id")}, [match.get("path")]) for match in deps.get("compromised") or []]
        wanted += [(_package_key(package), advisory, []) for package in results.get("packages") or [] for advisory in package.get("advisories") or []]
        known = dict((bad, self._recorded(bad)) for bad in (False, True))
        lost = {}
        for package, advisory, paths_of in wanted:
            bad = severity.malicious({"source": advisory}) or bool(advisory.get("compromised"))
            names = findings_mod.incident_names(advisory, self.m.get("compromised_names"))
            # 公開の取得元の分（places）と、一覧に当たった所（社内の取得元・同梱など、照会しない分も含む）の両方を見る
            for path in dict.fromkeys(fingerprint.normalize_path(path) for path in places.get(package, []) + paths_of if isinstance(path, str)):
                if not names & known[bad].get(package + (path,), frozenset()):
                    lost[package[1:] + (path,)] = lost.get(package[1:] + (path,), False) or bad
        return sorted((item + (bad,) for item, bad in lost.items()), key=lambda item: (not item[3],) + item[:3])

    def harmful_now(self):
        """この実行の再確認で見つかった侵害された版で、対応が必要な指摘に入っていないもの [(名前, 版, 依存の記録のパス, True)]（普通の脆弱性を直そうとして、
        侵害された版に上げたときなど）。上げる前と同じ事案の版なら、その指摘が未対応のまま優先対応事項に出るので除く"""
        recorded, found = self._recorded(True), []
        for view in self.views:
            package = grouping.package_of(view)
            if package is None:
                continue  # 依存でない指摘（コード・設定）には、版が無い
            own = findings_mod.incident_names(view["finding"].get("source") or {}, self.m.get("compromised_names"))
            for element in self.rechecked.get(view["id"], []):
                key = _package_key(dict(package, version=element.get("version"))) + (element.get("path"),)
                known = any(name.startswith(severity.MALICIOUS_PREFIXES) for name in recorded.get(key, ()))
                if element.get("listed") and not own.intersection(element["listed"]) and not known:
                    found.append(key[1:] + (True,))
        return list(dict.fromkeys(found))

    @staticmethod
    def _package_texts(found, places):
        """依存の並び [(名前, 版, 依存の記録のパス, 侵害された版と書くか)] の文。要約（places=False）には所在を書かないので、同じ版は 1 つにまとめる"""
        texts = []
        for name, version, path, bad in found:
            notes = (["侵害された版"] if bad else []) + ([path] if places else [])
            texts.append("%s %s%s" % (name, version, "（%s）" % "。".join(notes) if notes else ""))
        return list(dict.fromkeys(texts))

    def follow_up_items(self, places=True):
        """診断担当者の対応事項（再確認で見つかった侵害された版・指摘に入っていない依存・推定の指摘の確認・修正確認待ちの再確認・コードの外の対応の確認・未実施の診断）。優先対応事項とは
        別に、あれば必ず出す。places=False（要約）では、依存の記録のパスを書かない"""
        items = []
        harmful = self.harmful_now()
        if harmful:
            items.append(
                {
                    "what": "再確認で見つかった依存への対応（%s）: %s" % ("、".join(self._package_texts(harmful, places)), consequences.MALICIOUS_STEP[0]),
                    "when": "直ちに",
                    "reason": "侵害された版の一覧に当たりますが、対応が必要な指摘に入っていないため（もう一度診断すると、指摘になります）",
                }
            )
        lost = self.lost
        if lost:
            shown = lost[: max(IDS_SHOWN, min(NUMBERS_SHOWN, sum(1 for item in lost if item[3])))]  # 侵害された版は、なるべく全部並べる
            texts = self._package_texts(shown, places) + (["ほか %d 件" % (len(lost) - len(shown))] if len(lost) > len(shown) else [])
            items.append(
                {
                    "what": "%s %d 件の確認（%s）" % (sections.UNRECORDED_HEAD, len(lost), "、".join(texts)),
                    "when": "直ちに",
                    "reason": "依存の記録の照合では当たっていますが、対応が必要な指摘として記録されていないため",
                }
            )
        # 優先対応事項の「推定の確認」に出した指摘（KEV に載った推定のもの）は、重ねて書かない
        asked = frozenset(view["id"] for group, views in self.recommended()[:TOP_N] if self.main_task(group)[0] == findings_mod.NEED_CONFIRM for view in views)
        waiting = [view for view in self.waiting if view["id"] not in asked]
        if waiting:
            left = frozenset(view["id"] for view in waiting)
            numbers = [spot.number for spot in self.spots if any(view["id"] in left for view in spot.views)]
            levels = findings_mod.tally([view["level"] for view in waiting], severity.label, SEVERITY_ROWS)
            where = "%s該当箇所 %s。" % ("優先対応事項のほかに、" if asked else "", _numbers(numbers))
            listed = sum(1 for view in waiting if self.is_kev(view))
            items.append(
                {
                    "what": "推定の指摘の確認と、確度の見直し（%s指摘 ID %d 件: %s%s）" % (where, len(waiting), levels, "。うち %s %d 件" % (findings_mod.KEV_MARK, listed) if listed else ""),
                    "when": "直ちに（重大度が High 以上の指摘を含むため）" if self.urgent(waiting) else WHEN_GUESS,
                    "reason": "確認前に修正を依頼すると、不要な対応に工数を使うため（ほかの該当箇所の修正は、待たずに進められます）",
                }
            )
        targets = self.recheck_targets()
        if targets:
            level = max((findings_mod.level_of(firm) for _spot, firm in targets), key=severity.order_rank)
            items.append(
                {
                    "what": "修正確認待ちの再確認（該当箇所 %s）" % _numbers([spot.number for spot, _firm in targets]),
                    "when": WHEN_LABELS.get(level, WHEN_UNKNOWN),
                    "reason": "修正されたかを、まだ判定できていないため",
                }
            )
        steps = self.unchecked_steps()
        if steps:
            items.append(
                {
                    "what": "直した指摘の、コードの外の対応が済んだかの確認（%s）" % "、".join("該当箇所 %s: %s" % (_numbers(numbers), step) for step, numbers in steps),
                    "when": "直ちに",
                    "reason": "再確認ではコードと設定だけを見るので、済んだかが分からないため（済んでいなければ、直ちに行ってください）",
                }
            )
        cov = self.coverage
        if cov["kind"] == "retest":
            # 修正確認待ちの指摘は、上の再確認か優先対応事項に出している。残り（台帳に無い指摘など）だけを書く
            left = [item["id"] for item in cov["pending"] if item["view"] is None or item["view"]["state"] != "fix_pending"]
            if left:
                items.append({"what": "判定できていない再確認の対象 %d 件の再確認（%s）" % (len(left), _numbers(left)), "when": "次の診断の機会", "reason": "判定の記録が無いため"})
        elif cov["not_performed"] and not self.m["report_only"]:
            codes = frozenset(row.get("reason") for row in cov["not_performed"])
            steps = "、".join(text for code, text in UNDONE_STEPS if code in codes)
            items.append(
                {"what": "未実施の診断項目 %d 項目の診断（%s再実行）" % (len(cov["not_performed"]), steps), "when": "次の診断の機会", "reason": "診断していない範囲が残っているため"}
            )
        return items

    @staticmethod
    def is_kev(view):
        return severity.kev_listed(view["finding"])

    def has_kev(self, group):
        """対応が必要な指摘（無ければ全部）に、KEV に載った物があるか"""
        return any(self.is_kev(view) for view in findings_mod.unresolved(group.views))

    @staticmethod
    def priority_empty_items():
        """優先対応事項が 0 件のときの文（問題が無いと読まれないように、診断していない範囲の場所を示す。推定の指摘は rest_item が数える）"""
        return [Text("確度が「追跡済み」以上で、対応が必要な指摘は 0 件です。"), See("診断していない範囲は", "limits", "を参照してください。")]

    def priority_lines(self, joined=False, places=True):
        """優先対応事項の行。続けて、入らなかった指摘の数と、診断担当者の対応事項を必ず出す（3 件で全部に見えないように）。joined は、診断担当者の
        対応事項を 1 行にまとめる（要約を詰めるとき）。places=False は、所在を書かない（要約）"""
        lines = []
        for item in self.recommendation_items():
            notes = [item["ids"]]
            if item["fixed"]:
                notes.append("%s: %s" % (findings_mod.FIXED_IN_LABEL, item["fixed"]))
            if item["unsure"]:
                notes.append("ほかに推定の %s は、診断担当者の確認後に対応" % _numbers([spot.number for spot in item["unsure"]]))
            what = mask.inline("%s（%s）" % (item["what"], "。".join(notes)))
            heads = "。".join("%s: %s" % pair for pair in zip(findings_mod.HANDLING_HEADS, (item["action"], item["when"], item["who"])))
            lines.append("%d. %s。%s。%s: %s。" % (len(lines) + 1, what, heads, findings_mod.IMPACT_HEAD, item["impact"]))
        lines += ["- %s。" % self.priority_note()] if lines else parts.markdown(self.priority_empty_items())
        rest = self.rest_item()
        lines += parts.markdown([rest]) if rest else []
        follow = ["%s。対応の目安: %s。理由: %s。" % (mask.inline(item["what"]), item["when"], item["reason"]) for item in self.follow_up_items(places)]
        if joined and len(follow) > 1:
            follow = ["".join("(%d) %s" % (index, text) for index, text in enumerate(follow, 1))]
        return lines + ["- %sの対応事項: %s" % (AUDITOR, text) for text in follow]

    # ---- 診断していない範囲と制約 ----

    def outside_rows(self, here=True):
        """診断していない範囲の表の行（範囲・件数・扱い）。here=False は、内訳を載せない要約の形（場所として報告書の章を示す）"""
        cov = self.coverage
        m = self.m
        below = "下の一覧" if here else outline.point("coverage")
        by_hand = "必要なものは、手動で確認"
        rows = [("リポジトリの内容から判定できない項目", "%d 項目" % len(cov["fixed_notes"]), "対象外（%s%s）" % ("診断項目の数とは別。" if cov["kind"] == "audit" else "", by_hand))]
        if cov["kind"] == "audit":
            outside = self.coverage_shares()[2] if not m["report_only"] else sum(1 for row in cov["rows"] if row["result"] == "unsupported")
            if outside:
                rows.append(("この診断で扱わない診断項目", "%d 項目" % outside, "対象外（%s）" % by_hand))
            if cov["partial"]:
                rows.append(("一部だけ判定した診断項目", "%d 項目" % len(cov["partial"]), "指摘あり（残りは未判定）"))
            if cov["not_performed"]:
                rows.append(("未実施の診断項目", "%d 項目" % len(cov["not_performed"]), "未実施（理由は%s）" % below))
            skipped = [AREA_LABELS[area] for area in coverage.AREAS if cov["area_status"][area]["status"] == "skipped"]
            if skipped:
                rows.append(("未実施の診断の種類", "%d 種類（%s）" % (len(skipped), _join(skipped)), "未実施（理由は「%s」）" % outline.section("covered") if here else "未実施（理由は%s）" % below))
        else:
            if cov["pending"]:
                rows.append(("判定できていない再確認の対象", "%d 件" % len(cov["pending"]), "判定不能・未実施"))
        inventory = m["tmp"]["inventory"]
        if isinstance(inventory, dict):
            counts = _dict(inventory.get("counts"))
            if _count(counts.get("attention")):
                rows.append((sections.ATTENTION_HEAD, "%d 件" % counts["attention"], "注意の記録あり（%s）" % below))
            external = _dict(_dict(inventory.get("out_of_release_scope")).get("seed_language"))
            total = sum(_count(value) for value in external.values())
            if total:
                rows.append(("この診断で扱わない言語のファイル", "%d 件" % total, "対象外"))
            if _count(counts.get("skipped_dirs")):
                rows.append(("生成物・依存などのフォルダ", "%d か所" % counts["skipped_dirs"], "対象外（読んでいません）"))
        deferred = self._deferred_lockfiles()
        if deferred:
            rows.append(("この診断で扱わない形式の依存の記録", "%d ファイル" % deferred, "対象外"))
        failed, not_approved = self._intel_failures()
        if failed:
            rows.append(("照会に失敗した依存", "%d 件" % failed, "判定不能（照会の失敗）"))
        if not_approved:
            rows.append(("照会していない依存", "%d 件" % not_approved, "未実施（照会の承認なし）"))
        return rows

    def outside_table(self, limit=None):
        """要約に載せる、診断していない範囲の表"""
        rows = self.outside_rows(here=False)
        lines = ["| 範囲 | 件数 | 扱い |", "|---|---|---|"]
        shown = rows if limit is None else rows[:limit]
        for name, count, how in shown:
            lines.append("| %s | %s | %s |" % (mask.cell(name), mask.cell(count), mask.cell(how)))
        if limit is not None and len(rows) > limit:
            lines.append("| ほかの範囲 | %d 件 | %s |" % (len(rows) - limit, outline.point("coverage")))
        return lines

    # ---- 要約 ----

    def display_name(self):
        scope = self.m["scope"] or {}
        target = scope.get("target") or {}
        name = target.get("display_name")
        if not name:
            name = os.path.basename((self.m["ctx"].target_realpath or "").rstrip("\\/")) or "対象"
        return name

    def meta_line(self):
        return "対象: %s・種別: %s・実行 ID: %s・作成日時: %s" % (mask.inline(self.display_name()), self.kind_text(), self.m["run_id"], self.created_text())

    def summary_body(self, name, compact):
        """要約の節の中身。compact は 50 行に収めるための詰め方の段（0〜2）"""
        if name == "status":
            return [self.status_sentence() + self.premise()]
        if name == "priority":
            return self.priority_lines(joined=compact >= 2, places=False)
        if name == "notes":
            # 契約の未確認の警告は受託側が見る物なので、顧客に渡すことのある要約には入れない（画面と詳細に出す）
            notes = self.notes(operator=False)
            joined = ["- " + "／".join(notes)] if notes and compact >= 2 else ["- " + note for note in notes]
            return parts.markdown(self.reading_items()) + joined
        if name == "counts":
            return self.count_table() + ["", "".join(self.count_notes())]
        return ["- " + fixedtext.get("FT-R1"), "- " + fixedtext.get("FT-R2"), ""] + self.outside_table(limit=COMPACT_ROWS if compact else None)

    def summary_lines(self):
        """要約（50 行以内。節は outline.DIGEST）。収まらなければ、診断していない範囲の表を詰め（段 1）、この実行の注記を 1 行にまとめる（段 2）"""
        lines = []
        for compact in (0, 1, 2):
            lines = ["# セキュリティ診断 報告書（要約）: %s" % mask.inline(self.display_name()), fixedtext.get("FT-F2"), "", "- %s・%s" % (self.meta_line(), CHAPTER_NOTE)]
            if self.customer:
                lines.append("- 顧客: %s（%s）" % (mask.inline(self.customer["name"]), self.customer["word"]))
            for name in outline.DIGEST:
                lines += ["", "## " + outline.section(name)] + self.summary_body(name, compact)
            if len(lines) <= SUMMARY_MAX_LINES:
                return lines
        return lines

    # ---- 詳細 ----

    def submission_lines(self, markdown=True):
        """提出前の確認（顧客の資産。固定文 L・3 項目・確認者の役割と日付の記入欄・事実の件数・固定文 W）"""
        box = "- [ ] " if markdown else "- "
        customer = self.customer
        lines = [fixedtext.get("FT-L")]
        lines.append(box + "確度が「推定」の指摘の扱い（対応が必要な推定 %d 件）" % len(self.waiting))
        lines.append(box + "秘密と個人情報のマスク（伏せた値 %s 件。既知の形式だけを検出）" % MASKED_SLOT)
        lines.append(box + "取扱注意の表示と共有先")
        if markdown:
            lines.append("- 確認者の役割: （記入）")
            lines.append("- 確認日: （記入）")
        else:
            lines.append("- 確認者の役割と確認日を記録してください（質問はしません）")
        names = customer["warnings"] if customer else []
        lines.append(
            "- 事実の件数: 対応が必要な推定 %d 件・判定不能 %d 件・契約の未確認の項目 %d 件%s"
            % (len(self.waiting), len(self.indeterminate), len(names), "（%s）" % _join(names) if names else "")
        )
        if customer and customer["ft_w"]:
            lines.append(customer["ft_w"])
        return lines

    def header_lines(self):
        m = self.m
        lines = ["# セキュリティ診断 報告書（詳細）: %s" % mask.inline(self.display_name()), fixedtext.get("FT-F1"), "", "- " + self.meta_line()]
        if m["previous_report"]:
            lines.append("- 前回の報告書: %s" % mask.inline(self.previous_text()))
        if self.customer:
            lines += ["", "## 顧客と承諾"] + parts.markdown(self.customer_items()) + ["", "## 提出前の確認"] + self.submission_lines()
        return lines

    def list_table(self, contents):
        """指摘（親）の行の下に、該当箇所（子）の行を並べる。題名と所在は省略しない"""
        if not contents:
            return ["（0 件）"]
        lines = ["| 番号 | 指摘と該当箇所 | 重大度 | 確度 | 状態 |", "|---|---|---|---|---|"]
        for content in contents:
            lines.append(
                "| **%d** | **%s**（該当箇所 %d か所。%s対応: %s） | %s | %s | %s |"
                % (
                    content.number,
                    mask.inline(content.title),
                    len(content.spots),
                    findings_mod.KEV_MARK + "。" if content.kev else "",
                    mask.inline(findings_mod.HANDLING_SEP.join(content.handling)) if content.handling else findings_mod.nothing_left(content, "不要"),
                    severity.label(content.level),
                    findings_mod.confidence_tally(content),
                    self.state_tally(content.group.spots),
                )
            )
            for spot in content.spots:
                lines.append(
                    "| %s | %s・%s | %s | %s | %s |"
                    % (
                        spot.number,
                        mask.inline(spot.place + ("（ほかに: %s）" % _join(spot.also) if spot.also else "")),
                        _join(row[0] for row in spot.rows),
                        severity.label(spot.level),
                        state_map.confidence_label(spot.confidence),
                        mask.cell(self.spot_status(spot)),
                    )
                )
        return lines

    def spot_status(self, spot):
        """該当箇所の状態の文（指摘が 1 件なら写像表の表示、2 件以上なら ID ごとの状態の内訳）"""
        texts = [row[4] for row in spot.rows]
        if len(set(texts)) == 1:
            return texts[0]
        return findings_mod.tally(
            [view["state"] for view in spot.spot.views], lambda state: findings_mod.STATE_LABELS.get(state, state), STATE_COLUMNS
        )

    def listed_contents(self):
        """指摘一覧の 2 つの組 [(組の名前, 指摘の並び)]"""
        apart = frozenset(group.number for group in self.waiting_groups)
        main = [content for content in self.contents if content.number not in apart]
        note = sections.KEV_GUESS_NOTE if any(content.waiting for content in main) else ""
        return [(sections.LIST_GROUPS[0] + note, main), (sections.LIST_GROUPS[1], [content for content in self.contents if content.number in apart])]

    def list_lines(self):
        lines = ["%s%s" % (sections.ORDER_NOTE, sections.NUMBER_NOTE)]
        for title, contents in self.listed_contents():
            lines += ["", "#### " + title] + self.list_table(contents)
        return lines

    # ---- 指摘の詳細 ----

    def regression_label(self, view):
        regression = view["regression"] or {}
        result = regression.get("result")
        text = self.smap.result_label(result)
        if result == "partial":
            text += " %s/%s" % (regression.get("k", "?"), regression.get("n", "?"))
        if result == "indeterminate" and view["codes"]:
            text += "（" + self._what(view["codes"][0]) + "）"
        return text

    def spot_detail(self, content):
        """該当箇所（子）の節: 該当コード → 問題点 → 修正案・テスト案 → 再確認の結果 → 判定の根拠（ID の表・重大度の根拠・確度の根拠）"""
        lines = ["##### %s %s" % (content.number, mask.inline(content.place))]
        names = dict((row[0], row[1]) for row in content.rows)
        for heading, items in (
            ("該当コードと問題点", content.basis), (findings_mod.PROPOSAL_HEAD, findings_mod.gather(content.remedy, content.tests, content.absent)), (findings_mod.RECHECK_HEAD, content.recheck),
        ):
            if items:
                lines += ["", "###### " + heading] + parts.markdown_blocks(items, names)
        lines += ["", "###### " + findings_mod.GROUNDS_HEAD, "| 指摘 ID | 内容 | 重大度 | 確度 | 状態 |", "|---|---|---|---|---|"]
        for finding_id, what, level, confidence, status in content.rows:
            lines.append(
                "| %s | %s | %s | %s | %s |"
                % (finding_id, mask.inline(what), severity.label(level), state_map.confidence_label(confidence), mask.cell(status))
            )
        return lines + [""] + parts.markdown_blocks(findings_mod.gather(content.severity, content.grounds), names)

    def group_detail(self, content):
        """指摘（親）の節: 要点 → 想定される影響 → 対策 → 該当箇所 → 修正後の確認方法 → 参考情報"""
        lines = ["### 指摘 %d %s" % (content.number, mask.inline(content.title)), "", "| 項目 | 内容 |", "|---|---|"]
        lines += ["| %s | %s |" % (name, mask.inline(value)) for name, value in content.rows]
        lines += [""] + parts.markdown(content.overview)
        for heading, items in ((findings_mod.IMPACT_HEAD, content.impact), (findings_mod.REMEDY_HEAD, content.remedy)):
            if items:
                lines += ["", "#### " + heading] + parts.markdown(items)
        lines += ["", "#### " + findings_mod.SPOTS_HEAD]
        for spot in content.spots:
            lines += [""] + self.spot_detail(spot)
        for heading, items in ((findings_mod.VERIFY_HEAD, content.verify), (findings_mod.RELATED_HEAD, content.related)):
            if items:
                lines += ["", "#### " + heading] + parts.markdown(items)
        return lines

    def common_lines(self):
        """4 章の初めの、共通の留意事項（指摘が無ければ、その旨）"""
        if self.listed:
            return parts.markdown(self.finding_content.common_items())
        return ["指摘は 0 件です。" + self.accepted_sentence()]

    # ---- 詳細 ----

    def detail_lines(self):
        """詳細。章と節は outline.CHAPTERS の順。節の中の小見出しは #### にする"""

        def flow(items):
            return parts.markdown(items, level=4)

        bodies = {
            "status": [self.status_sentence() + self.premise()],
            "priority": self.priority_lines(),
            "notes": flow(self.note_items()),
            "target": flow(self.target_items()),
            "method": flow(self.method_items()),
            "criteria": flow(self.criteria_items()),
            "counts": self.count_table() + ["", "".join(self.count_notes())],
            "list": self.list_lines(),
            "closed": flow(self.suppression_items()),
            "common": self.common_lines(),
            "covered": flow(self.covered_items()),
            "limits": flow(self.limit_items()),
            "results": flow(self.result_items()),
            "terms": flow(self.term_items()),
            "sources": flow(self.source_items()),
            "disclaimer": flow(self.disclaimer_items()),
        }
        lines = self.header_lines()
        for chapter, _number, _title, names in outline.CHAPTERS:
            lines += ["", "## " + outline.chapter(chapter)]
            for name, title in names:
                lines += ["", "### " + title] + bodies[name]
            if chapter == "details":
                for content in self.contents:
                    lines += [""] + self.group_detail(content)
        return lines


def _text(lines):
    return "\n".join(lines).rstrip("\n") + "\n"


def compose(m):
    """(要約の本文, 詳細の本文, Report)。伏せ残しの走査と伏せた印の数の差し込みは finalize が行う"""
    report = Report(m)
    return _text(report.summary_lines()), _text(report.detail_lines()), report


def finalize(summary, detail):
    """書く前の最後の走査（文の単位は mask.blocks）: 伏せ残しがあればその単位を伏せ、なお残れば書かない。伏せた印の数を差し込む"""
    residual = 0
    texts = []
    for text in (summary, detail):
        blocks = mask.blocks(text)
        for index, block in enumerate(blocks):
            found = mask.scan(block)
            if found:
                residual += len(found)
                blocks[index] = mask.mask(block)
                if mask.scan(blocks[index]):
                    raise mask.MaskError("報告書に伏せられない値が残るため、書きません")
        texts.append("\n".join(blocks))
    count = sum(mask.count_markers(text) for text in texts)
    texts = [text.replace(MASKED_SLOT, "%d" % count) for text in texts]
    return texts[0], texts[1], count, residual


def compose_html(report):
    """(HTML の本文か None, 伏せ残しの数)。埋め込んだ文のどれかに伏せ残しが見つかれば、HTML を作らない。文は 1 つずつ走査する
    （離れた 2 つの文をつないで当たると、対象の文だけで HTML を作らせないことができてしまう）"""
    page, embedded = report_html.build(report)
    found = sum(len(mask.scan(text)) for text in embedded)
    return (None, found) if found else (page, 0)


# 報告書を書けなかったときの例外（ディスクの満杯や、開いている途中のファイルの置き換えの失敗は OSError のまま上がる）
WRITE_ERRORS = (safe_io.SafeIOError, OSError)


def _failure(exc):
    """画面に出す失敗の理由（OSError の文にはパスが入るので、種類だけにする）"""
    return str(exc) if isinstance(exc, safe_io.SafeIOError) else exc.__class__.__name__


def _discard(folder, files, roots):
    """この実行の古いか途中のファイルを消す（消せなくても続ける）"""
    for name in files:
        try:
            safe_io.remove_file(os.path.join(folder, name), roots)
        except WRITE_ERRORS:
            pass


def _write_files(place, m, texts, last):
    """place の yyyyMMdd_reports/ に書く。(フォルダ, {書いた物: 名前}, HTML を書けなかった理由か None)。書けなければ、途中まで書いた物を消して
    例外（WRITE_ERRORS）を上げる。last（ほかに書く場所が無い）なら、HTML だけの失敗では止めずに、要約と詳細を残す"""
    roots = place.roots()
    folder, files = outputs.choose_report(place, m["ctx"].target_dir, m["run_id"], m["today"])
    done, problem = {}, None
    try:
        safe_io.ensure_dir(folder, roots)
        for key in outputs.REPORT_FILES:
            if key not in texts:
                continue
            try:
                safe_io.write_text(os.path.join(folder, files[key]), texts[key], roots)
            except WRITE_ERRORS as exc:
                if key != "html" or not last:
                    raise
                problem = _failure(exc)
                continue
            done[key] = files[key]
    except WRITE_ERRORS:
        _discard(folder, done.values(), roots)
        raise
    # 作り直しで HTML を書かなかったときは、同じ名前の前の HTML を残さない（要約・詳細と中身が食い違うため）
    _discard(folder, [name for key, name in files.items() if key not in done], roots)
    return folder, done, problem


def write_reports(deps, m, texts):
    """報告書（{html・summary・detail: 本文}）を成果物の置き場所の yyyyMMdd_reports/ に書き、実行 ID との対応を記録する。対象の中に書けなければ、
    ホーム側に書く（長い診断の最後に報告書を失わないため。承諾の置き場所は変えない）。{"folder", "paths": {名前: 絶対パス}, "sha256": {…},
    "note": ホーム側に置いた理由の文か None, "html_problem": HTML を書けなかった理由か None}"""
    ctx = m["ctx"]
    place = outputs.prepare(deps, ctx.target_key, ctx.target_realpath)
    places = [place]
    with registry.lock(deps, ctx.target_key + outputs.REPORT_LOCK_SUFFIX):
        try:
            try:
                folder, files, problem = _write_files(place, m, texts, last=place.kind == outputs.KIND_HOME)
            except WRITE_ERRORS:
                if place.kind == outputs.KIND_HOME:
                    raise
                place = outputs.home_side(deps, ctx.target_key, ctx.target_realpath)
                places.append(place)
                folder, files, problem = _write_files(place, m, texts, last=True)
            digests = dict((key, jsonio.sha256_hex(texts[key].encode("utf-8"))) for key in files)
            try:
                outputs.save_report(
                    ctx.target_dir, m["run_id"], folder, files, digests, m["ledger_rows"], jsonio.iso_utc(m["now"]), ctx.roots(deps), m["covers"]
                )
            except WRITE_ERRORS:
                _discard(folder, files.values(), place.roots())
                raise
        except OSError as exc:
            raise safe_io.SafeIOError("io", "報告書を書けませんでした（%s）。ディスクの空きと、置き場所の権限を確かめてください" % _failure(exc))
    return {
        "folder": safe_io.to_slash(folder),
        "paths": dict((key, safe_io.to_slash(os.path.join(folder, name))) for key, name in files.items()),
        "sha256": digests,
        "note": place.fallback_line(),
        "html_problem": problem,
        "unknown": [item for item_place in places for item in outputs.unknown_reports(item_place, ctx.target_dir)],
    }


def _unknown_lines(found):
    """置き場所にある、この端末の記録に無いファイルの知らせ（無ければ空）"""
    if not found:
        return []
    where = _numbers(["%s に %d 件" % (folder or "置き場所の直下", count) for folder, count in found])
    return ["注意: 報告書の保存先に、この端末の診断の記録に無いファイルが %d 件あります（%s）。自分で置いた物でなければ、出所を確かめるまで開かず、渡さないでください"
            % (sum(count for _day, count in found), where)]


def _html_line(page, written):
    """画面の HTML の行（場所か、作らなかった理由）"""
    if page is None:
        return HTML_SKIPPED
    if "html" not in written["paths"]:
        return HTML_FAILED % written["html_problem"]
    return "HTML: " + written["paths"]["html"]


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
    """B28 の本体。3 ファイルを書き、実行記録に report_rendered を足して封筒を返す"""
    m = collect(deps, run_id)
    summary, detail, report = compose(m)
    summary, detail, masked, residual = finalize(summary, detail)
    texts = {"summary": summary, "detail": detail}
    page, page_residual = compose_html(report)
    if page is not None:
        texts["html"] = page
    written = write_reports(deps, m, texts)
    facts = report.facts()
    line_counts = dict((key, text.count("\n")) for key, text in texts.items())
    run_log.append_event(
        deps,
        m["ctx"],
        EVENT_NAME,
        {
            "html_sha256": written["sha256"].get("html"),
            "summary_sha256": written["sha256"]["summary"],
            "detail_sha256": written["sha256"]["detail"],
            "groups": facts["groups"],
            "spots": facts["spots"],
            "findings": facts["findings"],
            "tentative": facts["tentative"],
            "indeterminate": facts["indeterminate"],
            "not_performed": facts["not_performed"],
            "annotated": facts["annotated"],
            "masked": masked,
            "residual_masked": residual + page_residual,
            "ledger_seq": m["ledger_rows"],
        },
    )
    display = [
        "報告書を作りました（HTML は報告と確認の両方に使う形で取扱注意、要約は共有しやすい形、詳細は取扱注意）",
        _html_line(page, written),
        "要約: " + written["paths"]["summary"],
        "詳細: " + written["paths"]["detail"],
        "指摘 %d 件・該当箇所 %d か所（指摘 ID %d 件。対応が必要な推定 %d 件・判定不能 %d 件）・%s"
        % (facts["groups"], facts["spots"], facts["findings"], facts["waiting"], facts["indeterminate"], report.coverage_line()),
    ]
    if written["note"]:
        display.append(written["note"])
    display.extend(_unknown_lines(written["unknown"]))
    if residual:
        display.append("注意: 書く前の検査で、要約か詳細の %d か所を伏せ直しました（伏せる処理の漏れの見込み）。続けて出るときは Issue で知らせてください（報告書の中身は貼らない）" % residual)
    if report.pending:
        # 取り込みの終わっていない packet の範囲を未判定として出したこと（「指摘なし」に数えていない）
        display.append("取り込みの終わっていない packet %d 件（%s）は、結果を台帳に取り込んでいないため、その範囲を未判定として"
                       "報告書に出しました（「指摘なし」に数えていません）" % (len(report.pending), _join(item["id"] for item in report.pending)))
    if report.customer:
        display.append("提出前の確認:")
        display += [line.replace(MASKED_SLOT, "%d" % masked) for line in report.submission_lines(markdown=False)]
    else:
        display.append("提出前の確認: 対応が必要な推定 %d 件・判定不能 %d 件。%s" % (facts["waiting"], facts["indeterminate"], fixedtext.get("FT-F2")))
    next_steps = []
    if m["entry"]:
        rest = ("session end --run " if m["report_only"] else "tree verify --run ") + run_id
        next_steps.append(output.bash_next(m["entry"], rest))
    data = {
        "report_dir": written["folder"],
        "html_path": written["paths"].get("html"),
        "summary_path": written["paths"]["summary"],
        "detail_path": written["paths"]["detail"],
        "sha256": written["sha256"],
        "lines": line_counts,
        "facts": facts,
        "masked": masked,
        "residual_masked": residual + page_residual,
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
