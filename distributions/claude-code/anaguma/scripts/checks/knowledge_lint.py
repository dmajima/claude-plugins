"""知識資産の鮮度の検査。欄の名前と項目の場所は references/knowledge/schema.md が正本で、
項目の場所（ITEM_PATHS・TABLE_PATHS）と層の確認間隔（TIER_DAYS）は core/knowledge.py の定数を使う（同じ表を 2 か所に持たない）。

項目（と表の全体）ごとに、鮮度の 6 欄（version・last_reviewed・next_review_due・source_urls・tier・review_interval_days）を確かめる:
- version は空でない文字列、source_urls は https:// で始まる文字列の空でない配列
- last_reviewed と next_review_due は ISO 8601 の日付（YYYY-MM-DD）。last_reviewed は今日より後でない（未来日は不正）
- tier は monthly・yearly・multiyear のどれかで、review_interval_days はその層の確認間隔（35・400・1,095）
- next_review_due は last_reviewed + review_interval_days（更新の手順の 3。計算し直していない値を見つける）
期限切れ（今日 > next_review_due）は違反にしない（止めない。refresh_scan の期限切れの一覧と点検の報告に出す。利用者の報告書には出さない）。

出典の利用条件（knowledge.terms）: sources.json の各出典は、根拠の確認（terms_checked は今日より後でない日付・terms_status は
空でない文字列・terms_urls は https:// で始まる URL の空でない配列）と許容する用途（use は core/knowledge.SOURCE_USES のどれか・
use_scope と use_conditions は空でない文字列）を持つ。分ける前の欄（terms_ok・terms）は置かない。use が自動点検の用途
（AUTO_FETCH_USES）でない出典（保留・不採用）は auto_check を true にしない。report_notice は置くなら空でない文字列。

既知の侵害版の一覧（knowledge.compromised）: compromised.json の entries の各項目は、持ち主の判定で「使う」となったもの
だけ（adoption.verdict が use・adoption.decided は今日より後でない日付）。matching.enabled が false の項目（注記だけ）は置かない。
id は CMP-<番号>（勧告の別名に入れて、悪性と報告された部品を見分けるため。core/knowledge.COMPROMISED_PREFIX）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import datetime
import json
import re

from checks import distribution
from core import knowledge

KNOWLEDGE = "references/knowledge/"
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _date(value):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        return None
    try:
        return datetime.date(int(value[:4]), int(value[5:7]), int(value[8:10]))
    except ValueError:
        return None


def freshness_problems(item, today):
    """1 項目の鮮度の 6 欄の違反の内容の一覧"""
    problems = []
    version = item.get("version")
    if not isinstance(version, str) or not version.strip():
        problems.append("version が空でない文字列でない")
    urls = item.get("source_urls")
    if not isinstance(urls, list) or not urls or not all(isinstance(url, str) and url.startswith("https://") for url in urls):
        problems.append("source_urls が https:// で始まる URL の空でない配列でない")
    reviewed = _date(item.get("last_reviewed"))
    due = _date(item.get("next_review_due"))
    if reviewed is None:
        problems.append("last_reviewed が日付（YYYY-MM-DD）でない")
    elif reviewed > today:
        problems.append("last_reviewed が今日より後（未来日は不正）")
    if due is None:
        problems.append("next_review_due が日付（YYYY-MM-DD）でない")
    tier = item.get("tier")
    interval = item.get("review_interval_days")
    if tier not in knowledge.TIER_DAYS:
        problems.append("tier が %s のどれでもない" % "・".join(sorted(knowledge.TIER_DAYS)))
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 1:
        problems.append("review_interval_days が 1 以上の整数でない")
    elif tier in knowledge.TIER_DAYS and interval != knowledge.TIER_DAYS[tier]:
        problems.append("review_interval_days が層 %s の確認間隔 %d でない" % (tier, knowledge.TIER_DAYS[tier]))
    elif reviewed is not None and due is not None and due != reviewed + datetime.timedelta(days=interval):
        problems.append("next_review_due が last_reviewed + review_interval_days でない（計算し直す）")
    return problems


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def terms_problems(item, today):
    """出典 1 件の根拠の確認と許容する用途の違反の内容の一覧"""
    problems = []
    for name in knowledge.RETIRED_SOURCE_FIELDS:
        if name in item:
            problems.append("%s は使わない（根拠の確認と許容する用途の欄に分ける）" % name)
    checked = _date(item.get("terms_checked"))
    if checked is None:
        problems.append("terms_checked が日付（YYYY-MM-DD）でない")
    elif checked > today:
        problems.append("terms_checked が今日より後（未来日は不正）")
    if not _text(item.get("terms_status")):
        problems.append("terms_status が空でない文字列でない")
    urls = item.get("terms_urls")
    if not isinstance(urls, list) or not urls or not all(isinstance(url, str) and url.startswith("https://") for url in urls):
        problems.append("terms_urls が https:// で始まる URL の空でない配列でない")
    use = item.get("use")
    if use not in knowledge.SOURCE_USES:
        problems.append("use が %s のどれでもない" % "・".join(knowledge.SOURCE_USES))
    for name in ("use_scope", "use_conditions"):
        if not _text(item.get(name)):
            problems.append("%s が空でない文字列でない" % name)
    if item.get("auto_check") is True and use in knowledge.SOURCE_USES and use not in knowledge.AUTO_FETCH_USES:
        problems.append("use が %s の出典の auto_check が true（自動点検は %s だけ）" % (use, "・".join(knowledge.AUTO_FETCH_USES)))
    if "report_notice" in item and not _text(item.get("report_notice")):
        problems.append("report_notice が空でない文字列でない")
    return problems


def adoption_problems(entry, today):
    """既知の侵害版の 1 項目の違反の内容の一覧（持ち主の判定で「使う」となった項目だけを置く。ID の形は、悪性の部品の見分けに使う）"""
    problems = []
    if not re.fullmatch(knowledge.COMPROMISED_PREFIX + "[0-9]+", str(entry.get("id"))):
        problems.append("id が %s<番号> の形でない" % knowledge.COMPROMISED_PREFIX)
    adoption = entry.get("adoption")
    if not isinstance(adoption, dict) or adoption.get("verdict") != "use":
        problems.append("adoption.verdict が use でない（持ち主の判定で「使う」となった項目だけを置く）")
    else:
        decided = _date(adoption.get("decided"))
        if decided is None:
            problems.append("adoption.decided が日付（YYYY-MM-DD）でない")
        elif decided > today:
            problems.append("adoption.decided が今日より後（未来日は不正）")
    matching = entry.get("matching")
    if isinstance(matching, dict) and matching.get("enabled") is not True:
        problems.append("matching.enabled が true でない（照合に使わない注記だけの項目は置かない）")
    return problems


CONTENT_RULES = {
    "sources": ("knowledge.terms", terms_problems),
    "compromised": ("knowledge.compromised", adoption_problems),
}


def check(root=None, today=None):
    """today（datetime.date）を渡さなければ端末の今日の日付"""
    root = distribution.pin(root)
    today = datetime.date.today() if today is None else today
    problems = []
    for name in knowledge.ASSETS:
        rel = KNOWLEDGE + name + ".json"
        text = distribution.text_of(root, rel)
        if text is None:
            problems.append(distribution.violation(rel, 0, "knowledge.asset", "知識資産が無い"))
            continue
        try:
            data = json.loads(text)
            items = [(str(item.get("id", "#%d" % index)), item) for index, item in enumerate(knowledge.items(name, data))]
            rows = items + list(knowledge.tables(name, data))
        except (ValueError, knowledge.KnowledgeError, AttributeError):
            problems.append(distribution.violation(rel, 0, "knowledge.asset", "知識資産を読めないか、項目の配列が無い"))
            continue
        rule = CONTENT_RULES.get(name)
        for position, (where, item) in enumerate(rows):
            details = [("knowledge.freshness", detail) for detail in freshness_problems(item, today)]
            # 内容の規則は項目（配列の要素）にだけ当てる（表の全体には当てない）
            if rule is not None and position < len(items):
                details += [(rule[0], detail) for detail in rule[1](item, today)]
            if not details:
                continue
            found = text.find('"id": "%s"' % where)
            line = distribution.line_of(text, found) if found >= 0 else 0
            for rule_name, detail in details:
                problems.append(distribution.violation(rel, line, rule_name, "%s: %s" % (where, detail)))
    return problems
