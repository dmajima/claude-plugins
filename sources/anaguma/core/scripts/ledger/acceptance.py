# 受容・誤検知の提案ファイルの検査と採用（B21）
# - 提案ファイル: 対象の中の {対象}/.anaguma/acceptance.json（信頼しない入力。読み取りだけで、対象に書かない）
# - 正本: 対象フォルダの acceptance.json（判定に効くファイル。書いた直後にハッシュを登録簿に記録し、読むたびに照合する）
# - 項目の検査: 指紋の完全一致（64 桁の小文字の 16 進）だけ。前方一致・部分一致・ワイルドカード・全抑制は無効。
#   理由・承認者の役割・発行日・期限が無い項目、期限が発行から 365 日を超える項目、発行日が未来の項目は無効
# - スキーマ違反・壊れたファイル・巨大なファイルは抑制として扱わない（ファイル全体を無効にする）
# - 基準: 確かめた項目ごとのハッシュを正本に残し（ファイル全体のハッシュは basis_sha256）、基準から変わった・増えた項目は、
#   対話で確かめるまで「未確認の受容」として未対応のまま扱う。変わっていない受容は非対話でも有効
# - High 以上の新しい受容は 3 件まで確かめる候補にし、超える分は「未確認の受容」のまま。重大度が未分類・未評価の受容も、
#   Medium・Low の一括の採用に混ぜず、同じく 1 件ずつ確かめる候補にする（重大度が分からないので低く扱わない）
# - 提案ファイルから消えた受容と、期限の切れた受容は、確かめずに抑制を解く（安全側）
# - 台帳への反映（状態の受容・誤検知と、抑制の解除）は ledger.py の apply_suppressions が行う（台帳の唯一の書き手）
#
# 呼び出し:
#   B21 `acceptance check --run <R>`（1 回目。B11 の質問の前）→ 検査・消えた受容と期限切れの解除・質問の候補を
#     tmp/acceptance-check.json に書く（対話のときだけ。非対話は候補を出さず、変わった・増えた受容は未確認の受容）。
#     対象がまだ登録簿に無い初回は「候補なし」で終了コード 0
#   B21（2 回目。B12 の asset・rerun の回答の後）→ tmp/acceptance-answer.json の confirmed の項目を採用する
#   adopt(deps, run_id, fingerprints)（スクリプトからの採用。試験と、回答の file を使わない呼び手のため）
#   報告書の「受容済み」節 → summary(findings, today, run_id)
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
from datetime import timedelta

from core import BBError, jsonio, names, output, paths, registry, safe_io, schema, window
from core import deps as deps_mod
from ledger import ledger as ledger_mod
from ledger import severity
from runlog import run_log

# 提案ファイルの対象のルートからの相対（フォルダの名前は core/names.py）
PROPOSAL_REL = (names.PROPOSAL_DIR, "acceptance.json")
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
    """正本を読む。(正本か None, 状態)。登録簿と一致しない・登録の無いものは使わない"""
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
            row["severity"] = severity.level_of(finding)
            row["malicious"] = severity.malicious(finding)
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


def individual(level):
    """1 件ずつ確かめる受容の重大度か: High 以上と、段の決まらない重大度（未分類・未評価・一覧の外・無い）。重大度の分からない
    指摘を「High 未満」の一括の採用に混ぜない"""
    return severity.at_least(level, "high") or not severity.rated(level)


def confirm_candidates(items):
    """確かめる候補: High 以上と未分類・未評価の新しい（変わった・増えた）受容は 1 件ずつ 3 件まで（重大度の並びの順〔High 以上の後に
    未分類・未評価〕・悪性と報告された部品が先・finding_id の順）、残りは overflow（未確認の受容のまま）。Medium と Low の新しい受容は lower"""
    pending = [row for row in items if row["status"] == "unconfirmed"]
    high = [row for row in pending if individual(row.get("severity"))]
    high.sort(key=lambda row: (-severity.order_rank(row.get("severity")), not row.get("malicious"), row.get("finding_id") or ""))
    lower = [row for row in pending if not individual(row.get("severity"))]
    lower.sort(key=lambda row: row.get("finding_id") or "")
    return {"high": high[:CONFIRM_HIGH_MAX], "high_overflow": high[CONFIRM_HIGH_MAX:], "lower": lower}


def candidate_label(row):
    """確かめる候補の短い表示（指摘の ID・種類・期限。悪性と報告された部品は、気付かずに採用しないように、そう書く。理由の文は description に置く）"""
    kind = "受容" if row["entry"]["kind"] == "accepted" else "誤検知"
    mark = "（悪性のコードの報告）" if row.get("malicious") else ""
    return "%s%s を%s（期限 %s）" % (row.get("finding_id") or row["entry"]["fingerprint"][:12], mark, kind, row["entry"]["expires"])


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


def apply(deps, ctx, confirmed_fps=(), today=None, interactive=False, expected=None, lower_only=()):
    """正本を更新し、台帳に抑制を反映する。confirmed_fps は対話で確かめた指紋（非対話は空）。
    expected（指紋 → 質問を作ったときの項目のハッシュ）を渡すと、確かめた後に提案の内容が変わった項目は採用しない。
    lower_only（指紋の集まり）は Medium と Low の一括の採用で確かめた指紋で、計算し直した Medium と Low（confirm の lower）に残るときだけ
    採用する（質問の後に重大度が High 以上・未分類・未評価に変わった項目は、1 件ずつ確かめる側の項目なので採用しない）。
    提案ファイルが無効・読めないときは、正本を変えずに確かめた抑制だけを残す（壊れたファイルを抑制として扱わない）"""
    result = check(deps, ctx, today=today)
    # 確かめてよいのは候補に出した項目だけ（High 以上の新しい受容は 3 件まで。超える分は渡されても未確認のまま）。一括の採用の項目は
    # 計算し直した lower の中だけ
    offered = set(row["entry"]["fingerprint"] for row in result["confirm"]["high"] + result["confirm"]["lower"])
    lower_offered = set(row["entry"]["fingerprint"] for row in result["confirm"]["lower"])
    lower_only = set(lower_only)
    confirmed_fps = set(fp for fp in (confirmed_fps if interactive else ()) if fp in (lower_offered if fp in lower_only else offered))
    if expected is not None:
        current = dict((row["entry"]["fingerprint"], row.get("entry_sha256")) for row in result["items"] if row["entry"] is not None)
        confirmed_fps = set(fp for fp in confirmed_fps if expected.get(fp) is not None and current.get(fp) == expected.get(fp))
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
        lines.append("受容・誤検知の提案ファイル: ありません（{対象}/%s）" % "/".join(PROPOSAL_REL))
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
        lines.append("1 件ずつ確かめる新しい受容（High 以上と未分類・未評価）の候補: %d 件" % len(confirm["high"]))
    if confirm["high_overflow"]:
        lines.append("1 件ずつ確かめる新しい受容（High 以上と未分類・未評価）のうち %d 件は 3 件を超えるため「未確認の受容」として未対応のまま扱います"
                     % len(confirm["high_overflow"]))
    applied = result.get("applied") or {}
    if applied.get("released"):
        lines.append("提案ファイルから消えた・期限の切れた受容 %d 件の抑制を解き、未対応に戻しました" % applied["released"])
    return lines


# ---- 質問との受け渡し（scope/ask.py の B11・B12 と形を合わせる）----
#   書く: 作業フォルダの tmp/acceptance-check.json（bb.acceptance-check/1）
#         {run_id, created_at, phase, status, candidates: [{key, label, description}], lower: [key], overflow,
#          mapping: {key: {fingerprints, entry_sha256}}, applied}。key は指摘の finding_id。candidates は High 以上と未分類・
#          未評価の新しい（変わった・増えた）受容を 1 件ずつ 3 件まで（重大度の並びの順）、lower は Medium と Low の新しい受容の key
#          （質問ではまとめて採用する選択肢になる）、overflow は 3 件を超えた 1 件ずつ確かめる受容の数（未確認の受容のまま）。
#          非対話・対象の初回（登録簿に無い）・この実行で回答を反映した後は、candidates と lower を空にする
#   読む: tmp/acceptance-answer.json（bb.acceptance-answer/1。scope/ask.py の B11・B12 が書く）
#         {run_id, mode, question_hash, confirmed, lower_all_keys, unconfirmed, overflow, at}。lower_all_keys は一括の採用（Medium と Low を
#         まとめて採用）で採った、質問の時の lower の key（confirmed にも入る。無い回答は空として扱う）
#   B12 の後にもう一度 B21 を呼ぶと（B12 の next）、対話の回答の confirmed の key の項目を採用する
#   （質問を作った後に提案の内容が変わった項目は採用しない。一括の採用の項目は、採用の時に計算し直した lower に残るものだけを採る。
#   mode が non_interactive の回答は採用しない）

CHECK_FILE = "acceptance-check.json"
CHECK_SCHEMA = "bb.acceptance-check/1"
ANSWER_FILE = "acceptance-answer.json"
ANSWER_SCHEMA = "bb.acceptance-answer/1"
LABEL_MAX = 60
DESCRIPTION_MAX = 500
TMP_MAX_BYTES = 4 * 1024 * 1024


def _kind_text(kind):
    return "受容" if kind == "accepted" else "誤検知"


def question_candidates(result):
    """質問の材料: (candidates〔High 以上と未分類・未評価の新しい受容を 1 件ずつ。3 件まで〕, lower〔Medium と Low の新しい受容の key〕,
    overflow〔3 件を超えた 1 件ずつ確かめる受容の数〕, mapping〔key → 指紋と、質問を作ったときの項目のハッシュ〕)"""
    confirm = result["confirm"]
    candidates = []
    mapping = {}
    for row in confirm["high"]:
        entry = row["entry"]
        key = row["finding_id"]
        label = "%s を%s（%s・期限 %s）" % (key, _kind_text(entry["kind"]), severity.label(row.get("severity")), entry["expires"])
        description = "理由: %s。承認者の役割: %s。採用すると、指紋が同じ間は%s" % (
            ledger_mod._clean_text(entry["reason"], 160),
            ledger_mod._clean_text(entry["approver_role"], 60),
            "「受容済み」として未対応の一覧から外します" if entry["kind"] == "accepted" else "誤検知（撤回）として扱います",
        )
        candidates.append({"key": key, "label": label[:LABEL_MAX], "description": description[:DESCRIPTION_MAX]})
        mapping[key] = {"fingerprints": [entry["fingerprint"]], "entry_sha256": {entry["fingerprint"]: row["entry_sha256"]}}
    lower = []
    for row in confirm["lower"]:
        key = row["finding_id"]
        lower.append(key)
        mapping[key] = {"fingerprints": [row["entry"]["fingerprint"]], "entry_sha256": {row["entry"]["fingerprint"]: row["entry_sha256"]}}
    return candidates, lower, len(confirm["high_overflow"]), mapping


def check_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), CHECK_FILE)


def answer_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), ANSWER_FILE)


def _read_tmp(deps, run_id, path):
    try:
        return safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=TMP_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None


def read_check(deps, run_id):
    doc = _read_tmp(deps, run_id, check_path(deps, run_id))
    if not isinstance(doc, dict) or doc.get("schema") != CHECK_SCHEMA or doc.get("run_id") != run_id:
        return None
    if not isinstance(doc.get("mapping"), dict) or not isinstance(doc.get("candidates"), list):
        return None
    return doc


def read_answer(deps, run_id):
    """B12 の対話の回答（無い・形が違う・非対話の記録のときは None）"""
    doc = _read_tmp(deps, run_id, answer_path(deps, run_id))
    if not isinstance(doc, dict) or doc.get("schema") != ANSWER_SCHEMA or doc.get("run_id") != run_id:
        return None
    if doc.get("mode", "interactive") != "interactive":
        return None
    if not schema.matches(schema.SHA256, doc.get("question_hash")) or not jsonio.is_time(doc.get("at")):
        return None
    if not isinstance(doc.get("confirmed"), list) or not all(isinstance(key, str) for key in doc["confirmed"]):
        return None
    # 一括の採用の鍵（無い回答は空として扱う。形が違えば回答を読まない）
    bulk = doc.get("lower_all_keys", [])
    if not isinstance(bulk, list) or not all(isinstance(key, str) for key in bulk):
        return None
    return doc


def _write_check(deps, run_id, phase, status, candidates, lower, overflow, mapping, proposal, applied):
    doc = {
        "schema": CHECK_SCHEMA,
        "run_id": run_id,
        "created_at": jsonio.iso_utc(deps.now()),
        "phase": phase,
        "status": status,
        "proposal": proposal,
        "candidates": candidates,
        "lower": lower,
        "overflow": overflow,
        "mapping": mapping,
        "applied": applied,
    }
    safe_io.write_json(check_path(deps, run_id), doc, paths.roots(deps))
    return doc


def _pending_answer(previous, answer):
    """この実行の検査の後に書かれた、まだ反映していない回答か"""
    if previous is None or answer is None:
        return False
    if (previous.get("applied") or {}).get("question_hash") == answer["question_hash"]:
        return False
    try:
        return jsonio.parse_iso_utc(answer["at"]) >= jsonio.parse_iso_utc(previous["created_at"])
    except (jsonio.JsonError, KeyError, TypeError):
        return False


def _no_target(deps, run_id, state):
    """対象がまだ登録簿に無い（初回）: 台帳に指摘が無いので確かめる候補は無い。提案ファイルの形だけを示して終了コード 0"""
    today = deps.now().astimezone(deps.local_tz).date()
    target = state.get("target_realpath")
    proposal = {"status": FILE_MISSING, "detail": None, "sha256": None, "entries": []}
    if target:
        proposal = read_proposal(run_log.TargetContext(run_id, state["target_key"], None, None, target), today)
    summary_doc = {"status": proposal["status"], "detail": proposal["detail"], "sha256": proposal["sha256"]}
    _write_check(deps, run_id, "checked", "no_target", [], [], 0, {}, summary_doc, None)
    entries = len(proposal["entries"])
    invalid = sum(1 for slot in proposal["entries"] if slot["entry"] is None)
    display = ["受容の確認: 対象の台帳がまだ無いため、確かめる受容の候補はありません（提案の項目 %d 件・無効 %d 件。指摘ができた後の実行で確かめます）" % (entries, invalid)]
    data = {
        "phase": "checked",
        "status": "no_target",
        "proposal": summary_doc,
        "candidates": [],
        "lower": [],
        "overflow": 0,
        "items": [],
        "confirm": {"high": [], "high_overflow": 0, "lower": []},
    }
    return output.envelope("acceptance check", run_id, 0, display=display, data=data)


def check_envelope(deps, run_id):
    """B21 の本体。1 回目（質問の前）は検査と候補の書き出し、B12 の回答の後の呼び出しは確かめた項目の採用"""
    # 対話の判定は照らし直し（scope.checked_attended）を通す。受容では interactive が緩い側（確かめた
    # 項目を採用する側）なので、attended_bound の根拠（回答の記録・使用済みの印）が消えた・変わったら確認中に戻した state で
    # 判定し、採用しない。scope は ledger を読まないので、関数の中で import しても循環しない
    import scope as scope_common

    state = scope_common.checked_attended(deps, window.load_state(deps, run_id))
    if not schema.is_target_key(state.get("target_key")):
        raise BBError("対象が決まっていません（args validate と preflight run の後に呼んでください）", exit_code=1)
    if registry.load(deps, state["target_key"]) is None:
        return _no_target(deps, run_id, state)
    ctx = run_log.target_context(deps, run_id, state)
    interactive = scope_common.attended_value(state) == "interactive"
    previous = read_check(deps, run_id)
    answer = read_answer(deps, run_id)
    applied_marker = (previous or {}).get("applied")
    if interactive and _pending_answer(previous, answer):
        keys = [key for key in answer["confirmed"] if key in previous["mapping"]]
        # 一括の採用の鍵（回答の lower_all_keys と、質問の時に一括の選択肢にだけ出した Medium と Low の鍵）は、計算し直した lower の中だけで採る
        bulk = set(answer.get("lower_all_keys") or []) | set(key for key in previous.get("lower") or [] if isinstance(key, str))
        fingerprints = set()
        lower_only = set()
        expected = {}
        for key in keys:
            fingerprints.update(previous["mapping"][key]["fingerprints"])
            if key in bulk:
                lower_only.update(previous["mapping"][key]["fingerprints"])
            expected.update(previous["mapping"][key]["entry_sha256"])
        result = apply(deps, ctx, confirmed_fps=fingerprints, interactive=True, expected=expected, lower_only=lower_only)
        phase = "applied"
        applied_marker = {"question_hash": answer["question_hash"], "at": jsonio.iso_utc(deps.now()), "keys": sorted(keys), "confirmed": len(result["confirmed"])}
    else:
        result = apply(deps, ctx, confirmed_fps=(), interactive=False)
        phase = "checked"
    confirm = result["confirm"]
    overflow = len(confirm["high_overflow"])
    if phase == "checked" and interactive and applied_marker is None and result["proposal"]["status"] == FILE_OK:
        candidates, lower, overflow, mapping = question_candidates(result)
        status = "ok"
    else:
        candidates, lower, mapping = [], [], {}
        status = "answered" if applied_marker else ("non_interactive" if not interactive else "ok")
    _write_check(deps, run_id, phase, status, candidates, lower, overflow, mapping, result["proposal"], applied_marker)
    data = {
        "phase": phase,
        "status": status,
        "proposal": result["proposal"],
        "canonical_status": result["canonical_status"],
        "basis_sha256": result["basis_sha256"],
        "items": [_row_view(row) for row in result["items"]],
        "removed": [entry["fingerprint"] for entry in result["removed"]],
        "candidates": candidates,
        "lower": lower,
        "overflow": overflow,
        "confirm": {
            "high": [dict(_row_view(row), label=candidate_label(row)) for row in confirm["high"]],
            "high_overflow": len(confirm["high_overflow"]),
            "lower": [dict(_row_view(row), label=candidate_label(row)) for row in confirm["lower"]],
        },
        "applied": result["applied"],
        "confirmed": len(result["confirmed"]),
    }
    run_log.append_event(
        deps,
        ctx,
        "acceptance_checked",
        {
            "phase": phase,
            "proposal_status": result["proposal"]["status"],
            "proposal_sha256": result["proposal"]["sha256"],
            "items": len(result["items"]),
            "unconfirmed": sum(1 for row in result["items"] if row["status"] == "unconfirmed"),
            "candidates": len(candidates),
            "lower": len(lower),
            "confirmed": len(result["confirmed"]),
            "released": result["applied"].get("released", 0),
        },
    )
    display = display_lines(result)
    if phase == "applied":
        display.append("受容の確認: 確かめた %d 件を採用しました（選ばなかった項目は「未確認の受容」として未対応のまま扱います）" % len(result["confirmed"]))
    elif candidates or lower:
        display.append(
            "受容の確認: 質問で 1 件ずつ確かめる候補（High 以上と未分類・未評価）%d 件（3 件まで）・Medium と Low %d 件（まとめて採用の選択肢）"
            % (len(candidates), len(lower))
        )
    elif not interactive and any(row["status"] == "unconfirmed" for row in result["items"]):
        display.append("非対話のため受容の確認の質問は出さず、変わった・増えた受容は「未確認の受容」として未対応のまま扱います")
    return output.envelope("acceptance check", run_id, 0, display=display, data=data)


def main(argv, deps=None):
    """B21 `acceptance check --run <R>`: 提案ファイルの検査・消えた受容と期限切れの解除・質問の候補の書き出し。
    B12（asset）の回答の後にもう一度呼ぶと、確かめた項目を採用する"""
    argv = list(argv)
    if len(argv) != 4 or argv[:3] != ["acceptance", "check", "--run"] or not schema.is_run_id(argv[3]):
        raise BBError("使い方: acceptance check --run <run_id>", exit_code=2)
    deps = deps_mod.ensure(deps)
    return output.emit(check_envelope(deps, argv[3]))
