# 網羅の閉包
# 観点表（references/knowledge/viewpoints.json）の全項目に、次のどれか 1 つを必ず付ける。黙って穴を消さない
#   clean（異常なし）・finding（指摘あり）・not_applicable（対象外）・out_of_scope（範囲外）・
#   unsupported（対象外〔この診断では扱わない〕）・not_performed（未実施。理由の符号つき）
# - 版区分が 0.1.0 でない項目: 0.1.x・0.2.0・対象外 → unsupported、範囲外 → out_of_scope（「リポジトリの内容から判定できない項目」に出し、表の行にしない）
# - この実行の診断の種類（areas）に当たらない項目 → not_performed（area_not_selected）
# - 判定の記録（台帳の取り込み）が無い項目は未判定 → not_performed（undetermined）。blocked の記録は not_performed（blocked）
# - 取り込みの終わっていない packet（発行したのに結果を台帳に取り込んでいない）の観点には、報告書（report_render）が
#   blocked（not_ingested）の記録を足す。ほかの packet の clean があっても「異常なし」にしない（上限の limit_exceeded と同じ形）。
#   照合では勧告か侵害版の一覧に当たったのに、指摘に入っていない依存があるときの、依存の観点も同じ（unrecorded）
# - LLM が提案した除外（not_applicable・out_of_scope）は blocked として受け取る（取り込みの側で変換する）
# - 対象外（not_applicable）はスクリプトが範囲の規則で決めて、呼び手が not_applicable に渡す
# - retest でだけ使う観点（coverage_scope が retest）は audit の閉包に入れず、other_mode に件数を出す
# - 判定の記録の観点の ID が観点表に無いとき（観点表から消えた）は unknown_viewpoints に出す
#
# 報告書（report）が使う関数: closure(...)・labels・REPORT_GROUPS・reason_label(code)・lookup_failed_area(records)
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

RESULTS = ("clean", "finding", "not_applicable", "out_of_scope", "unsupported", "not_performed")
LABELS = {
    "clean": "指摘なし",
    "finding": "指摘あり",
    "not_applicable": "対象外",
    "out_of_scope": "範囲外",
    "unsupported": "対象外（この診断では扱わない）",
    "not_performed": "未実施",
}
# 報告書の診断範囲（項目別の結果）の区分の語（実施済み = 指摘なし・指摘あり / 対象外 = 対象外・範囲外 / 未実施）
REPORT_GROUPS = {
    "clean": "実施済み",
    "finding": "実施済み",
    "not_applicable": "対象外",
    "out_of_scope": "対象外",
    "unsupported": "対象外（この診断では扱わない）",
    "not_performed": "未実施",
}
REASON_LABELS = {
    "area_not_selected": "診断の種類を選んでいない",
    "undetermined": "判定の記録なし",
    "no_files": "この版で調べられる種類のファイルが無い",
    "blocked": "判定できなかった（エージェントの出力の不正・判定の保留）",
    "llm_exclusion": "エージェントの除外の提案（スクリプトの範囲の規則で決めていない）",
    "limit_exceeded": "診断全体の上限で未完了",
    "not_ingested": "取り込みの終わっていない packet",
    "unrecorded": "照合では当たったのに、対応が必要な指摘に入っていない依存がある",
    "not_queried": "照会していない",
    "unverified_quote": "引用を対象の内容と照合できなかった",
    "finding_unverified": "「指摘あり」の記録に、照合できた指摘が無い",
    "id_outside_packet": "packet が示した一覧の外の ID",
    "viewpoint_unknown": "診断項目の一覧に無いか、この版で判定しない項目",
    "location_missing": "所在が無い",
    "out_of_release_language": "調べるパターンの無い言語",
    "lookup_failed": "照会の失敗",
}
DETERMINED = ("finding", "clean", "blocked")
# 取り込みの終わっていない packet の未判定の理由の符号（report/report_render.py が packet の観点に足す）
NOT_INGESTED = "not_ingested"
UNRECORDED = "unrecorded"  # 依存の照合では当たったのに、指摘に入っていない（同じく、報告書が依存の観点に足す）
AREAS = ("static", "config", "deps")
RELEASE_CURRENT = "0.1.0"
RELEASE_OUT_OF_SCOPE = "範囲外"
# 照会の失敗の理由の符号。照会に失敗した依存の数（影響の件数）を「lookup_failed:<件数>」の形で持ち、
# 表示は「照会の失敗。影響 N 件」にする（依存の段の観点の取り込みで ledger.py が足す）
LOOKUP_FAILED = "lookup_failed"


def lookup_failed_reason(count):
    """照会の失敗の理由の符号（影響の件数つき）"""
    return "%s:%d" % (LOOKUP_FAILED, count)


def _lookup_failed_count(code):
    """照会の失敗の理由の符号なら影響の件数、違えば None"""
    if isinstance(code, str) and code.startswith(LOOKUP_FAILED + ":"):
        count = code[len(LOOKUP_FAILED) + 1 :]
        if count.isascii() and count.isdigit():
            return int(count)
    return None


def lookup_failed_area(records):
    """判定の記録（merge_records の結果）にある照会の失敗の理由の符号（影響の件数が最も大きいもの。無ければ None）。
    報告書が「診断の種類」の依存の行を「実施済み」にしないために使う。全件が失敗したときは依存の packet が
    出ず記録も無いので、既存の扱いのまま"""
    found = None
    for entries in (records or {}).values():
        for entry in entries or []:
            count = _lookup_failed_count(entry.get("reason")) if isinstance(entry, dict) else None
            if count is not None and (found is None or count > found):
                found = count
    return None if found is None else lookup_failed_reason(found)


def reason_label(code):
    count = _lookup_failed_count(code)
    if count is not None:
        return "%s。影響 %d 件" % (REASON_LABELS[LOOKUP_FAILED], count)
    return REASON_LABELS.get(code, code)


def _aggregate(records):
    """1 つの観点の判定の記録 [{result, reason}] をまとめる: 指摘あり > 未判定の部分あり > 異常なし"""
    results = [record.get("result") for record in records]
    reasons = sorted(set(record.get("reason") for record in records if record.get("result") == "blocked" and record.get("reason")))
    partial = "blocked" in results
    if "finding" in results:
        return "finding", None, partial, reasons
    if "blocked" in results:
        return "not_performed", (reasons[0] if reasons else "blocked"), False, reasons
    if "clean" in results:
        return "clean", None, False, []
    return "not_performed", "undetermined", False, []


def closure(viewpoints, areas, determinations, not_applicable=None, area_skips=None, mode="audit"):
    """viewpoints: 観点表の項目（viewpoints.json の items）。areas: この実行の診断の種類（static・config・deps）。
    determinations: 観点の ID → 判定の記録の並び [{result: finding|clean|blocked, reason}]（台帳の取り込みの記録から）。
    not_applicable: 観点の ID → 対象外の理由（スクリプトの範囲の規則）。area_skips: 診断の種類 → 未実施の理由の符号。
    返り値: {rows, fixed_notes, other_mode, unknown_viewpoints, counts, not_performed, annotated}"""
    areas = [area for area in (areas or []) if area in AREAS]
    determinations = dict(determinations or {})
    not_applicable = dict(not_applicable or {})
    area_skips = dict(area_skips or {})
    rows = []
    fixed_notes = []
    other_mode = []
    known = set()
    for item in viewpoints:
        vid = item.get("id")
        known.add(vid)
        scope = item.get("coverage_scope")
        release = item.get("release")
        base = {"viewpoint_id": vid, "title": item.get("title"), "areas": list(item.get("areas") or []), "release": release}
        if scope == "fixed_note" or release == RELEASE_OUT_OF_SCOPE:
            fixed_notes.append(dict(base, result="out_of_scope", reason=None))
            continue
        if scope != mode:
            other_mode.append(vid)
            continue
        if release != RELEASE_CURRENT:
            rows.append(dict(base, result="unsupported", reason="OUT_OF_RELEASE_SCOPE", partial=False, blocked_reasons=[]))
            continue
        item_areas = [area for area in base["areas"] if area in AREAS]
        selected = [area for area in item_areas if area in areas]
        if vid in not_applicable:
            rows.append(dict(base, result="not_applicable", reason=not_applicable[vid], partial=False, blocked_reasons=[]))
            continue
        if not selected:
            rows.append(dict(base, result="not_performed", reason="area_not_selected", partial=False, blocked_reasons=[]))
            continue
        records = determinations.get(vid) or []
        if not records:
            skipped = [area_skips[area] for area in selected if area in area_skips]
            if skipped and len(skipped) == len(selected):
                rows.append(dict(base, result="not_performed", reason=skipped[0], partial=False, blocked_reasons=[]))
                continue
        result, reason, partial, blocked = _aggregate(records)
        rows.append(dict(base, result=result, reason=reason, partial=partial, blocked_reasons=blocked))
    unknown = sorted(vid for vid in determinations if vid not in known)
    counts = dict((result, 0) for result in RESULTS)
    for row in rows:
        counts[row["result"]] += 1
    not_performed = [row for row in rows if row["result"] == "not_performed"]
    return {
        "rows": rows,
        "fixed_notes": fixed_notes,
        "other_mode": other_mode,
        "unknown_viewpoints": unknown,
        "counts": counts,
        "not_performed": not_performed,
        "annotated": bool(not_performed) or bool(unknown) or any(row.get("partial") for row in rows),
    }


def area_status(areas, area_skips=None):
    """診断の種類ごとの状況: performed（実施済み）か skipped（未実施。理由の符号つき）"""
    area_skips = dict(area_skips or {})
    status = {}
    for area in AREAS:
        if area not in (areas or []):
            status[area] = {"status": "skipped", "reason": "area_not_selected"}
        elif area in area_skips:
            status[area] = {"status": "skipped", "reason": area_skips[area]}
        else:
            status[area] = {"status": "performed", "reason": None}
    return status


def merge_records(events):
    """台帳の取り込みの記録（実行記録の event の ledger_ingest の coverage の並び）を観点の ID ごとにまとめる"""
    merged = {}
    for event in events:
        if not isinstance(event, dict) or event.get("name") != "ledger_ingest":
            continue
        for entry in event.get("coverage") or []:
            if not isinstance(entry, dict) or not isinstance(entry.get("viewpoint_id"), str):
                continue
            if entry.get("result") not in DETERMINED:
                continue
            merged.setdefault(entry["viewpoint_id"], []).append({"result": entry["result"], "reason": entry.get("reason")})
    return merged
