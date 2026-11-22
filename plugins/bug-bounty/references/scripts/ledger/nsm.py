# NSM（北極星指標）の集計（08-impl-contracts の 3.2 の B29、spec 2.3・7.5、AC-26）
# NSM = 修正確認まで閉じた指摘の割合 = 分子 ÷ 分母
# - 分母: 確度が追跡済み以上（firm・confirmed）かつ重大度 High 以上（high・critical）の報告済みの指摘。
#   受容は分母に残して件数を別に出し、撤回・誤検知は分母の外。推定・High 未満・未評価・未分類も分母の外
# - 分子: 状態が修正確認済みで、最新の回帰結果が解消、かつ（再現済みで版を確認済み、または静的のみの確認）。
#   版が申告のみの解消・判定不能（DYNAMIC_NOT_PERFORMED を含む）は分子の外。再オープン後の再解消を二重に数えない
#   （指摘ごとに今の状態と最新の回帰結果だけを使う）
# - 分母 0 は「未算出」。遷移か日時が欠けた行は除外して件数を警告する。期間は利用者の地域の日付で両端を含む
# - 外部へ送らない（ネットワークを使わない）
#
# 報告書（report）が使う関数: compute(findings, reported_runs, period, tz)・display_lines(result)
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timezone

from core import BBError, jsonio, output, safe_io, schema
from core import deps as deps_mod
from ledger import ledger as ledger_mod
from ledger import severity
from runlog import run_log

DENOMINATOR_CONFIDENCE = ("firm", "confirmed")
EXCLUDE_KEYS = ("malformed", "out_of_period", "unreported", "withdrawn", "tentative", "below_high", "unrated")


def _date_of(text, tz):
    return jsonio.parse_iso_utc(text).astimezone(tz).date()


def _malformed(finding):
    """遷移か日時が欠けた行か"""
    try:
        if not jsonio.is_time(finding.get("created_at")):
            return True
        state = finding.get("state") or {}
        history = state.get("history")
        if not isinstance(history, list) or not history:
            return True
        for entry in history:
            if not isinstance(entry, dict) or not jsonio.is_time(entry.get("at")) or not entry.get("value"):
                return True
        if history[-1].get("value") != state.get("value"):
            return True
        regression = finding.get("last_regression")
        if regression is not None and (not isinstance(regression, dict) or not jsonio.is_time(regression.get("at"))):
            return True
    except (AttributeError, TypeError):
        return True
    return False


def in_numerator(finding):
    """分子に入るか（分母の条件は呼び手が先に確かめる）"""
    if (finding.get("state") or {}).get("value") != "fixed":
        return False
    regression = finding.get("last_regression") or {}
    if regression.get("result") != "resolved":
        return False
    if regression.get("range") == "static_only":
        # 元が静的のみの指摘を静的に確かめた解消（版の確認は動的な確認にだけ効く。付録 D の 4 の 7 行）
        return True
    return regression.get("confidence") == "confirmed" and regression.get("version_check") == "verified"


def compute(findings, reported_runs=None, period=None, tz=None):
    """findings: 台帳の今の状態（finding の並び）。reported_runs: 報告書のある run_id の集合（None は全件を報告済みとみなす）。
    period: (開始の日付, 終了の日付) か None。指摘の created_at を tz の日付にして、両端を含めて数える"""
    tz = tz or timezone.utc
    excluded = dict((key, 0) for key in EXCLUDE_KEYS)
    numerator = 0
    denominator = 0
    accepted = 0
    counted = []
    for finding in findings:
        if _malformed(finding):
            excluded["malformed"] += 1
            continue
        if period is not None:
            day = _date_of(finding["created_at"], tz)
            if day < period[0] or day > period[1]:
                excluded["out_of_period"] += 1
                continue
        if reported_runs is not None and finding.get("first_run_id") not in reported_runs:
            excluded["unreported"] += 1
            continue
        state = finding["state"]["value"]
        if state == "withdrawn" or (finding.get("suppression") or {}).get("kind") == "false_positive":
            excluded["withdrawn"] += 1
            continue
        if (finding.get("confidence") or {}).get("level") not in DENOMINATOR_CONFIDENCE:
            excluded["tentative"] += 1
            continue
        level = (finding.get("severity") or {}).get("level")
        if level in severity.NON_LEVELS or level not in severity.ALL_LEVELS:
            excluded["unrated"] += 1
            continue
        if not severity.at_least(level, "high"):
            excluded["below_high"] += 1
            continue
        denominator += 1
        if state == "accepted":
            accepted += 1
        if in_numerator(finding):
            numerator += 1
            counted.append(finding.get("finding_id"))
    value = None if denominator == 0 else float(numerator) / float(denominator)
    warnings = []
    if excluded["malformed"]:
        warnings.append("遷移か日時が欠けた %d 件を集計から除きました" % excluded["malformed"])
    return {
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "accepted_in_denominator": accepted,
        "excluded": excluded,
        "numerator_ids": sorted(item for item in counted if item),
        "warnings": warnings,
    }


def display_lines(result):
    if result["value"] is None:
        lines = ["NSM（修正確認まで閉じた指摘の割合）: 未算出（分母 0）"]
    else:
        lines = [
            "NSM（修正確認まで閉じた指摘の割合）: %d / %d（%.1f%%）"
            % (result["numerator"], result["denominator"], result["value"] * 100.0)
        ]
    lines.append(
        "分母の内訳: 受容 %d 件を含む。分母の外: 推定 %d 件・High 未満 %d 件・未評価と未分類 %d 件・撤回と誤検知 %d 件・報告書の前 %d 件"
        % (
            result["accepted_in_denominator"],
            result["excluded"]["tentative"],
            result["excluded"]["below_high"],
            result["excluded"]["unrated"],
            result["excluded"]["withdrawn"],
            result["excluded"]["unreported"],
        )
    )
    lines.extend(result["warnings"])
    return lines


def reported_run_ids(ctx):
    """報告書のフォルダがある実行の run_id（{対象フォルダ}/reports/{run_id}/）"""
    folder = os.path.join(ctx.target_dir, "reports")
    return set(name for name in safe_io.listdir(folder) if schema.is_run_id(name) and safe_io.is_dir_nofollow(os.path.join(folder, name)))


def main(argv, deps=None):
    """B29 `ledger nsm --run <R>`。台帳の連鎖が一致しなければ検査不能（終了コード 12。INV-50）"""
    argv = list(argv)
    if len(argv) != 4 or argv[:3] != ["ledger", "nsm", "--run"] or not schema.is_run_id(argv[3]):
        raise BBError("使い方: ledger nsm --run <run_id>", exit_code=2)
    run_id = argv[3]
    deps = deps_mod.ensure(deps)
    ctx = run_log.target_context(deps, run_id)
    view = ledger_mod.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(ledger_mod.LEDGER_NAME, view, "指摘台帳")
    result = compute(view["findings"].values(), reported_runs=reported_run_ids(ctx), tz=deps.local_tz)
    data = dict(result)
    data["ledger_rows"] = view["count"]
    return output.emit(output.envelope("ledger nsm", run_id, 0, display=display_lines(result), data=data))
