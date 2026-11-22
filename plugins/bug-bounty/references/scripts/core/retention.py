# 保持の期限と削除の提案（08-impl-contracts の 0.3・AC-53・SC-12、付録 B の 9.7）
# 証拠・断片・報告書の副本は最終更新から 90 日、承諾・実行の記録は作成から 1 年、台帳の行は恒久
# 期限ちょうどは保持（90 日目は提案しない・91 日目から提案）。削除は提案だけで、自動削除しない
# 0.1.0 は計画本文の 1 行に使い、一覧のサブコマンドは 0.1.x
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from core import jsonio

EVIDENCE_DAYS = 90
RECORDS_DAYS = 365
BASES = ("default", "contract", "customer", "org_policy")
# 種類 → 期限の群（None は恒久）と、起点の欄
KINDS = {
    "evidence": ("evidence", "updated_at"),
    "snippet": ("evidence", "updated_at"),
    "report_copy": ("evidence", "updated_at"),
    "consent": ("records", "created_at"),
    "run_record": ("records", "created_at"),
    "ledger_row": (None, None),
}


def policy(retention=None):
    """scope の retention から使う日数を決める。短くするのは常に可、長くするのは basis が default 以外のときだけ"""
    retention = retention or {}
    basis = retention.get("basis", "default")
    if basis not in BASES:
        basis = "default"
    result = {"evidence_days": EVIDENCE_DAYS, "records_days": RECORDS_DAYS, "basis": basis, "clamped": []}
    for field, default in (("evidence_days", EVIDENCE_DAYS), ("records_days", RECORDS_DAYS)):
        value = retention.get(field, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            result["clamped"].append(field)
            continue
        if value > default and basis == "default":
            result["clamped"].append(field)
            continue
        result[field] = value
    return result


def age_days(timestamp, today, tz):
    """起点の時刻（UTC）を利用者の地域の日付にして、today（date）との差の日数"""
    return (today - jsonio.parse_iso_utc(timestamp).astimezone(tz).date()).days


def limit_days(kind, pol):
    group = KINDS[kind][0]
    if group is None:
        return None
    return pol["evidence_days"] if group == "evidence" else pol["records_days"]


def is_due(item, today, tz, pol=None):
    """削除を提案するか（期限の日数を過ぎたら True。台帳の行は常に False）"""
    pol = pol or policy()
    kind = item.get("kind")
    if kind not in KINDS:
        raise ValueError("保持の種類が違う: " + str(kind))
    limit = limit_days(kind, pol)
    if limit is None:
        return False
    return age_days(item[KINDS[kind][1]], today, tz) > limit


def proposals(items, today, tz, retention=None):
    """削除の提案の一覧（各項目に age_days と limit_days を足した写し）"""
    pol = policy(retention)
    result = []
    for item in items:
        if is_due(item, today, tz, pol):
            copy = dict(item)
            copy["age_days"] = age_days(item[KINDS[item["kind"]][1]], today, tz)
            copy["limit_days"] = limit_days(item["kind"], pol)
            result.append(copy)
    return result


def customer_end(items, customer_key):
    """顧客の契約終了時の削除の提案（その顧客の項目を台帳の行を除いてすべて）"""
    return [dict(item) for item in items if item.get("customer_key") == customer_key and KINDS.get(item.get("kind"), (None,))[0] is not None]


def summary_line(props):
    """計画本文の 1 行（提案が無ければ None）"""
    if not props:
        return None
    evidence = sum(1 for item in props if KINDS[item["kind"]][0] == "evidence")
    records = sum(1 for item in props if KINDS[item["kind"]][0] == "records")
    return "保持の期限を過ぎた記録: 証拠・断片・報告書の副本 %d 件、承諾・実行の記録 %d 件（削除は提案だけで、自動では消しません）" % (evidence, records)
