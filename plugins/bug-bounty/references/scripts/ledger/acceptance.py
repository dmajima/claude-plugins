# 受容・誤検知の提案ファイルの検査と採用（08-impl-contracts の 1.1・3.2 の B21、SC-14・INV-36・AC-44・LD-13・LD-18）
# - 提案ファイル: 対象の中の {対象}/.bug-bounty/acceptance.json（信頼しない入力。読み取りだけで、対象に書かない）
# - 正本: 対象フォルダの acceptance.json（判定に効くファイル。書いた直後にハッシュを登録簿に記録し、読むたびに照合する）
# - 項目の検査: 指紋の完全一致（64 桁の小文字の 16 進）だけ。前方一致・部分一致・ワイルドカード・全抑制は無効。
#   理由・承認者の役割・発行日・期限が無い項目、期限が発行から 365 日を超える項目、発行日が未来の項目は無効
# - スキーマ違反・壊れたファイル・巨大なファイルは抑制として扱わない（ファイル全体を無効にする）
# - 基準: 確かめた項目ごとのハッシュを正本に残し（ファイル全体のハッシュは basis_sha256）、基準から変わった・増えた項目は、
#   対話で確かめるまで「未確認の受容」として未対応のまま扱う。変わっていない受容は非対話でも有効（LD-13）
# - High 以上の新しい受容は 3 件まで確かめる候補にし、超える分は「未確認の受容」のまま（LD-18）
# - 提案ファイルから消えた受容と、期限の切れた受容は、確かめずに抑制を解く（安全側）
# - 台帳への反映（状態の受容・誤検知と、抑制の解除）は ledger.py の apply_suppressions が行う（台帳の唯一の書き手）
#
# 呼び出し:
#   B21 `acceptance check --run <R>` → main（検査・消えた受容と期限切れの解除・確かめる候補の一覧）
#   B12（step=asset）の回答の記録の後 → adopt(deps, run_id, fingerprints)（確かめた項目を正本に写して台帳に反映する）
#   報告書の「受容済み」節 → summary(findings, today, run_id)
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
from datetime import timedelta

from core import BBError, jsonio, output, registry, safe_io, schema
from core import deps as deps_mod
from ledger import ledger as ledger_mod
from ledger import severity
from runlog import run_log

PROPOSAL_REL = (".bug-bounty", "acceptance.json")
PROPOSAL_SCHEMA = "bb.acceptance-proposal/1"
CANONICAL_NAME = "acceptance.json"
CANONICAL_SCHEMA = "bb.acceptance/1"
PROPOSAL_MAX_BYTES = 1024 * 1024
MAX_ENTRIES = 2000
EXPIRY_MAX_DAYS = 365
CONFIRM_HIGH_MAX = 3
KINDS = ("accepted", "false_positive")
TEXT_MAX = 1000

FILE_OK = "ok"
FILE_MISSING = "missing"
FILE_INVALID = "invalid"

ENTRY_FIELDS = ("fingerprint", "kind", "reason", "approver_role", "issued", "expires")
OPTIONAL_FIELDS = ("finding_id", "note")
ENTRY_LABELS = {
    "not_object": "項目がオブジェクトでない",
    "unknown_field": "未知の欄",
    "fingerprint_missing": "指紋が無い",
    "fingerprint_prefix": "指紋の前方一致（64 桁でない）",
    "fingerprint_wildcard": "ワイルドカード・全抑制",
    "fingerprint_form": "指紋の形が違う",
    "kind": "種類が違う",
    "reason_missing": "理由が無い",
    "approver_missing": "承認者の役割が無い",
    "issued_missing": "発行日が無い",
    "expires_missing": "期限が無い",
    "date_form": "日付の形が違う",
    "issued_future": "発行日が未来",
    "expires_before_issued": "期限が発行日より前",
    "expires_too_far": "期限が発行から 365 日を超える",
    "too_long": "文が長すぎる",
    "duplicate": "同じ指紋の重複",
    "finding_id_form": "finding_id の形が違う",
}
STATUS_LABELS = {
    "effective": "有効",
    "unconfirmed": "未確認の受容",
    "expired": "期限切れ",
    "no_match": "指紋の一致する指摘なし（コードが変わった・指摘が無い）",
    "invalid": "無効",
}
_WILDCARD = re.compile(r"[*?%]|^(all|any|\.\*)$", re.I)


class AcceptanceError(BBError):
    def __init__(self, message, exit_code=1):
        BBError.__init__(self, message, exit_code=exit_code)


# ---- 項目の検査 ----


def entry_sha256(entry):
    """項目の基準のハッシュ（検査した欄だけの正規化 JSON）"""
    return jsonio.sha256_obj(dict((name, entry.get(name)) for name in ENTRY_FIELDS))


def check_entry(raw, today):
    """1 項目の検査。(正規化した項目か None, 誤りの符号の並び)"""
    if not isinstance(raw, dict):
        return None, ["not_object"]
    problems = []
    if any(name not in ENTRY_FIELDS + OPTIONAL_FIELDS for name in raw):
        problems.append("unknown_field")
    value = raw.get("fingerprint")
    if not isinstance(value, str) or not value:
        problems.append("fingerprint_missing")
    elif _WILDCARD.search(value):
        problems.append("fingerprint_wildcard")
    elif re.fullmatch(r"[0-9a-f]{1,63}", value):
        problems.append("fingerprint_prefix")
    elif not schema.matches(schema.SHA256, value):
        problems.append("fingerprint_form")
    if raw.get("kind") not in KINDS:
        problems.append("kind")
    for name, code in (("reason", "reason_missing"), ("approver_role", "approver_missing")):
        text = raw.get(name)
        if not isinstance(text, str) or not text.strip():
            problems.append(code)
        elif len(text) > TEXT_MAX:
            problems.append("too_long")
    dates = {}
    for name, code in (("issued", "issued_missing"), ("expires", "expires_missing")):
        if raw.get(name) in (None, ""):
            problems.append(code)
            continue
        try:
            dates[name] = jsonio.parse_date(raw[name])
        except jsonio.JsonError:
            problems.append("date_form")
    if "issued" in dates and dates["issued"] > today:
        problems.append("issued_future")
    if "issued" in dates and "expires" in dates:
        if dates["expires"] < dates["issued"]:
            problems.append("expires_before_issued")
        elif dates["expires"] > dates["issued"] + timedelta(days=EXPIRY_MAX_DAYS):
            problems.append("expires_too_far")
    if raw.get("finding_id") is not None and not schema.matches(schema.FINDING_ID, raw.get("finding_id")):
        problems.append("finding_id_form")
    if raw.get("note") is not None and (not isinstance(raw.get("note"), str) or len(raw["note"]) > TEXT_MAX):
        problems.append("too_long")
    if problems:
        return None, sorted(set(problems))
    entry = dict((name, raw[name]) for name in ENTRY_FIELDS)
    entry["reason"] = entry["reason"].strip()
    entry["approver_role"] = entry["approver_role"].strip()
    entry["finding_id"] = raw.get("finding_id")
    return entry, []


def parse_proposal(data, today):
    """提案ファイルのバイト列を検査する。{status, detail, sha256, entries: [{entry, problems, index}]}。
    スキーマ違反・壊れたファイルは status=invalid で、項目を 1 つも有効にしない"""
    result = {"status": FILE_INVALID, "detail": None, "sha256": jsonio.sha256_hex(data), "entries": []}
    try:
        doc = jsonio.loads(data)
    except jsonio.JsonError:
        result["detail"] = "not_json"
        return result
    if not isinstance(doc, dict) or doc.get("schema") != PROPOSAL_SCHEMA:
        result["detail"] = "schema"
        return result
    if sorted(doc) != ["entries", "schema"] or not isinstance(doc["entries"], list):
        result["detail"] = "schema"
        return result
    if len(doc["entries"]) > MAX_ENTRIES:
        result["detail"] = "too_many"
        return result
    seen = {}
    for index, raw in enumerate(doc["entries"]):
        entry, problems = check_entry(raw, today)
        if entry is not None:
            if entry["fingerprint"] in seen:
                problems = ["duplicate"]
                result["entries"][seen[entry["fingerprint"]]]["problems"] = ["duplicate"]
                result["entries"][seen[entry["fingerprint"]]]["entry"] = None
                entry = None
            else:
                seen[entry["fingerprint"]] = len(result["entries"])
        result["entries"].append({"index": index, "entry": entry, "problems": problems})
    result["status"] = FILE_OK
    return result


# ---- ファイル ----


def proposal_path(ctx):
    return os.path.join(ctx.target_realpath, *PROPOSAL_REL)


def read_proposal(ctx, today):
    """対象の中の提案ファイルを読む（リンクを追わない・対象の外を読まない・1 MiB まで）"""
    path = proposal_path(ctx)
    try:
        data = safe_io.read_bytes(path, base=ctx.target_realpath, max_bytes=PROPOSAL_MAX_BYTES, missing_ok=True)
    except safe_io.SafeIOError as exc:
        return {"status": FILE_INVALID, "detail": exc.kind, "sha256": None, "entries": []}
    if data is None:
        return {"status": FILE_MISSING, "detail": None, "sha256": None, "entries": []}
    return parse_proposal(data, today)


CANONICAL = schema.Obj(
    required={
        "schema": schema.Const(CANONICAL_SCHEMA),
        "target_key": schema.Str(pattern=schema.TARGET_KEY),
        "basis_sha256": schema.Nullable(schema.Str(pattern=schema.SHA256)),
        "entries": schema.Arr(
            schema.Obj(
                required={
                    "fingerprint": schema.Str(pattern=schema.SHA256),
                    "kind": schema.Str(enum=KINDS),
                    "reason": schema.Str(min_len=1, max_len=TEXT_MAX * 2),
                    "approver_role": schema.Str(min_len=1, max_len=TEXT_MAX * 2),
                    "issued": schema.Date(),
                    "expires": schema.Date(),
                    "finding_id": schema.Nullable(schema.Str(pattern=schema.FINDING_ID)),
                    "entry_sha256": schema.Str(pattern=schema.SHA256),
                    "confirmed_at": schema.Time(),
                    "run_id": schema.Str(pattern=schema.RUN_ID),
                }
            ),
            max_items=MAX_ENTRIES,
        ),
        "updated_at": schema.Time(),
        "run_id": schema.Str(pattern=schema.RUN_ID),
    }
)


def read_canonical(deps, ctx):
    """正本を読む。(正本か None, 状態)。登録簿と一致しない・登録の無いものは使わない（INV-49）"""
    obj, status = registry.read_registered(deps, ctx.target_key, ctx.target_dir, CANONICAL_NAME)
    if obj is None:
        return None, status
    if schema.validate(obj, CANONICAL) or obj.get("target_key") != ctx.target_key:
        return None, registry.FILE_MISMATCH
    return obj, status


# ---- 判定 ----


def evaluate(proposal, canonical, findings, today):
    """提案の項目ごとの状態（effective・unconfirmed・expired・no_match・invalid）と変化（unchanged・changed・added）、
    正本にあって提案に無い項目（removed）を返す。findings は台帳の今の状態（finding_id → finding）"""
    by_fp = {}
    for finding in findings.values():
        by_fp.setdefault(finding.get("fingerprint"), finding)
    confirmed = dict((entry["fingerprint"], entry) for entry in (canonical or {}).get("entries", []))
    items = []
    present = set()
    for slot in proposal.get("entries", []):
        entry = slot["entry"]
        row = {"index": slot["index"], "problems": list(slot["problems"]), "entry": entry, "finding_id": None, "severity": None}
        if entry is None:
            row.update({"status": "invalid", "change": None})
            items.append(row)
            continue
        present.add(entry["fingerprint"])
        digest = entry_sha256(entry)
        previous = confirmed.get(entry["fingerprint"])
        if previous is None:
            change = "added"
        elif previous["entry_sha256"] == digest:
            change = "unchanged"
        else:
            change = "changed"
        finding = by_fp.get(entry["fingerprint"])
        row["change"] = change
        row["entry_sha256"] = digest
        if finding is not None:
            row["finding_id"] = finding.get("finding_id")
            row["severity"] = (finding.get("severity") or {}).get("level")
        if jsonio.parse_date(entry["expires"]) < today:
            row["status"] = "expired"
        elif finding is None:
            row["status"] = "no_match"
        elif change == "unchanged":
            row["status"] = "effective"
        else:
            row["status"] = "unconfirmed"
        items.append(row)
    removed = [entry for fp, entry in sorted(confirmed.items()) if fp not in present]
    return items, removed


def confirm_candidates(items):
    """確かめる候補: High 以上の新しい（変わった・増えた）受容は 3 件まで（重大度の高い順・finding_id の順）、
    残りは overflow（未確認の受容のまま）。High 未満の新しい受容は lower"""
    pending = [row for row in items if row["status"] == "unconfirmed"]
    high = [row for row in pending if severity.at_least(row.get("severity"), "high")]
    high.sort(key=lambda row: (-severity.rank(row.get("severity")), row.get("finding_id") or ""))
    lower = [row for row in pending if not severity.at_least(row.get("severity"), "high")]
    lower.sort(key=lambda row: row.get("finding_id") or "")
    return {"high": high[:CONFIRM_HIGH_MAX], "high_overflow": high[CONFIRM_HIGH_MAX:], "lower": lower}


def candidate_label(row):
    """確かめる候補の短い表示（指摘の ID・種類・期限。理由の文は description に置く）"""
    kind = "受容" if row["entry"]["kind"] == "accepted" else "誤検知"
    return "%s を%s（期限 %s）" % (row.get("finding_id") or row["entry"]["fingerprint"][:12], kind, row["entry"]["expires"])


def check(deps, ctx, today=None, view=None):
    """B21 の検査の本体（書き込みなし）"""
    today = today or deps.now().astimezone(deps.local_tz).date()
    view = view or ledger_mod.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(ledger_mod.LEDGER_NAME, view, "指摘台帳")
    proposal = read_proposal(ctx, today)
    canonical, canonical_status = read_canonical(deps, ctx)
    items, removed = evaluate(proposal, canonical, view["findings"], today)
    return {
        "today": today.isoformat(),
        "proposal": {"status": proposal["status"], "detail": proposal["detail"], "sha256": proposal["sha256"]},
        "canonical_status": canonical_status,
        "basis_sha256": (canonical or {}).get("basis_sha256"),
        "items": items,
        "removed": removed,
        "confirm": confirm_candidates(items),
        "view": view,
        "canonical": canonical,
    }


def _canonical_entries(result, confirmed_fps, deps, run_id):
    """正本に残す項目: 前回までに確かめて変わっていない項目と、今回確かめた項目（期限切れ・無効を除く）"""
    now = jsonio.iso_utc(deps.now())
    keep = dict((entry["fingerprint"], entry) for entry in (result["canonical"] or {}).get("entries", []))
    entries = []
    for row in result["items"]:
        entry = row["entry"]
        if entry is None or row["status"] in ("invalid", "expired"):
            continue
        fp = entry["fingerprint"]
        if row["change"] == "unchanged" and fp in keep:
            entries.append(keep[fp])
        elif row["status"] in ("unconfirmed", "no_match") and fp in confirmed_fps:
            masked = dict(entry)
            masked["reason"] = ledger_mod.mask_text(entry["reason"])[0]
            masked["approver_role"] = ledger_mod.mask_text(entry["approver_role"])[0]
            masked.update({"entry_sha256": row["entry_sha256"], "confirmed_at": now, "run_id": run_id})
            entries.append(masked)
        elif row["change"] == "changed" and fp in keep:
            # 変わった項目は確かめるまで前回の内容も効かせない（未確認の受容）
            continue
    entries.sort(key=lambda entry: entry["fingerprint"])
    return entries


def _write_canonical(deps, ctx, result, entries):
    doc = {
        "schema": CANONICAL_SCHEMA,
        "target_key": ctx.target_key,
        "basis_sha256": result["proposal"]["sha256"],
        "entries": entries,
        "updated_at": jsonio.iso_utc(deps.now()),
        "run_id": ctx.run_id,
    }
    errors = schema.validate(doc, CANONICAL)
    if errors:
        raise AcceptanceError("受容の正本に書く値の形が違います: " + errors[0])
    registry.write_registered(
        deps, ctx.target_key, ctx.target_dir, CANONICAL_NAME, "acceptance", doc, ctx.run_id, data_root=ctx.data_root, target_realpath=ctx.target_realpath
    )
    return doc


def _effective_map(entries, result):
    """台帳に効かせる抑制: 正本の項目のうち、提案に同じ内容で残り、期限内のもの（指紋 → 抑制）"""
    statuses = dict((row["entry"]["fingerprint"], row) for row in result["items"] if row["entry"] is not None)
    effective = {}
    for entry in entries:
        row = statuses.get(entry["fingerprint"])
        if row is None or row["status"] == "expired":
            continue
        if row["entry_sha256"] != entry["entry_sha256"]:
            continue
        effective[entry["fingerprint"]] = {
            "kind": entry["kind"],
            "reason": entry["reason"],
            "approver_role": entry["approver_role"],
            "expires": entry["expires"],
            "fingerprint": entry["fingerprint"],
            "source_sha256": result["proposal"]["sha256"] or result["basis_sha256"] or entry["entry_sha256"],
            "confirmed_at": entry["confirmed_at"],
        }
    return effective


def apply(deps, ctx, confirmed_fps=(), today=None, interactive=False):
    """正本を更新し、台帳に抑制を反映する。confirmed_fps は対話で確かめた指紋（非対話は空）。
    提案ファイルが無効・読めないときは、正本を変えずに確かめた抑制だけを残す（壊れたファイルを抑制として扱わない）"""
    result = check(deps, ctx, today=today)
    # 確かめてよいのは候補に出した項目だけ（High 以上の新しい受容は 3 件まで。超える分は渡されても未確認のまま。LD-18）
    offered = set(row["entry"]["fingerprint"] for row in result["confirm"]["high"] + result["confirm"]["lower"])
    confirmed_fps = set(confirmed_fps if interactive else ()) & offered
    if result["proposal"]["status"] == FILE_INVALID:
        entries = list((result["canonical"] or {}).get("entries", []))
        effective = {}
        written = False
    elif result["proposal"]["status"] == FILE_MISSING:
        entries = []
        effective = {}
        written = result["canonical"] is not None
        if written:
            _write_canonical(deps, ctx, result, entries)
    else:
        entries = _canonical_entries(result, confirmed_fps, deps, ctx.run_id)
        changed = result["canonical"] is None or entries != result["canonical"].get("entries") or result["proposal"]["sha256"] != result["basis_sha256"]
        written = False
        if changed and (entries or result["canonical"] is not None):
            _write_canonical(deps, ctx, result, entries)
            written = True
        effective = _effective_map(entries, result)
    applied = ledger_mod.apply_suppressions(deps, ctx, effective, today or deps.now().astimezone(deps.local_tz).date())
    result["applied"] = applied
    result["canonical_written"] = written
    result["confirmed"] = sorted(confirmed_fps)
    return result


def adopt(deps, run_id, fingerprints, today=None):
    """B12（step=asset）の回答の後に呼ぶ: 対話で確かめた指紋を正本に写し、台帳に反映する"""
    ctx = run_log.target_context(deps, run_id)
    result = apply(deps, ctx, confirmed_fps=fingerprints, today=today, interactive=True)
    run_log.append_event(deps, ctx, "acceptance_adopted", {"confirmed": len(result["confirmed"]), "applied": result["applied"]})
    return result


# ---- 報告書の「受容済み」節 ----


def summary(findings, today=None, run_id=None):
    """抑制の件数と内訳（受容・誤検知・期限切れで戻したもの）と、この実行での増減"""
    accepted = []
    false_positive = []
    added = 0
    removed = 0
    expired_back = 0
    for finding in findings:
        state = (finding.get("state") or {}).get("value")
        suppression = finding.get("suppression")
        if state == "accepted" and suppression:
            accepted.append(finding.get("finding_id"))
        elif state == "withdrawn" and suppression and suppression.get("kind") == "false_positive":
            false_positive.append(finding.get("finding_id"))
        for entry in (finding.get("state") or {}).get("history", []):
            if run_id is None or entry.get("run_id") != run_id:
                continue
            if entry.get("by") == "acceptance" and entry.get("value") in ("accepted", "withdrawn"):
                added += 1
            elif entry.get("by") == "acceptance_removed":
                removed += 1
            elif entry.get("by") == "expiry":
                expired_back += 1
    return {
        "accepted": sorted(item for item in accepted if item),
        "false_positive": sorted(item for item in false_positive if item),
        "counts": {"accepted": len(accepted), "false_positive": len(false_positive)},
        "delta": {"added": added, "removed": removed, "expired": expired_back},
    }


# ---- B21 ----


def _row_view(row):
    entry = row["entry"] or {}
    return {
        "index": row["index"],
        "status": row["status"],
        "change": row.get("change"),
        "problems": row["problems"],
        "finding_id": row.get("finding_id"),
        "severity": row.get("severity"),
        "kind": entry.get("kind"),
        "expires": entry.get("expires"),
        "fingerprint": entry.get("fingerprint"),
    }


def display_lines(result):
    lines = []
    proposal = result["proposal"]
    if proposal["status"] == FILE_MISSING:
        lines.append("受容・誤検知の提案ファイル: ありません（{対象}/.bug-bounty/acceptance.json）")
    elif proposal["status"] == FILE_INVALID:
        lines.append("受容・誤検知の提案ファイル: 形が違うため抑制として扱いません（%s）" % (proposal["detail"] or "不明"))
    counts = {}
    for row in result["items"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    if result["items"]:
        lines.append(
            "受容・誤検知の項目: "
            + "・".join("%s %d 件" % (STATUS_LABELS[key], counts[key]) for key in ("effective", "unconfirmed", "expired", "no_match", "invalid") if counts.get(key))
        )
    confirm = result["confirm"]
    if confirm["high"]:
        lines.append("High 以上の新しい受容で確かめる候補: %d 件" % len(confirm["high"]))
    if confirm["high_overflow"]:
        lines.append("High 以上の新しい受容のうち %d 件は 3 件を超えるため「未確認の受容」として未対応のまま扱います" % len(confirm["high_overflow"]))
    applied = result.get("applied") or {}
    if applied.get("released"):
        lines.append("提案ファイルから消えた・期限の切れた受容 %d 件の抑制を解き、未対応に戻しました" % applied["released"])
    return lines


def main(argv, deps=None):
    """B21 `acceptance check --run <R>`: 提案ファイルの検査と、消えた受容・期限切れの解除（確かめた抑制は変えない）"""
    argv = list(argv)
    if len(argv) != 4 or argv[:3] != ["acceptance", "check", "--run"] or not schema.is_run_id(argv[3]):
        raise BBError("使い方: acceptance check --run <run_id>", exit_code=2)
    run_id = argv[3]
    deps = deps_mod.ensure(deps)
    ctx = run_log.target_context(deps, run_id)
    result = apply(deps, ctx, confirmed_fps=(), interactive=False)
    confirm = result["confirm"]
    data = {
        "proposal": result["proposal"],
        "canonical_status": result["canonical_status"],
        "basis_sha256": result["basis_sha256"],
        "items": [_row_view(row) for row in result["items"]],
        "removed": [entry["fingerprint"] for entry in result["removed"]],
        "confirm": {
            "high": [dict(_row_view(row), label=candidate_label(row)) for row in confirm["high"]],
            "high_overflow": len(confirm["high_overflow"]),
            "lower": [dict(_row_view(row), label=candidate_label(row)) for row in confirm["lower"]],
        },
        "applied": result["applied"],
    }
    run_log.append_event(
        deps,
        ctx,
        "acceptance_checked",
        {
            "proposal_status": result["proposal"]["status"],
            "proposal_sha256": result["proposal"]["sha256"],
            "items": len(result["items"]),
            "unconfirmed": sum(1 for row in result["items"] if row["status"] == "unconfirmed"),
            "released": result["applied"].get("released", 0),
        },
    )
    return output.emit(output.envelope("acceptance check", run_id, 0, display=display_lines(result), data=data))
