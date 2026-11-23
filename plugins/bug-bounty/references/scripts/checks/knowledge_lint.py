"""知識資産の鮮度の検査（AC-27・LD-51・LD-01）。欄の名前と項目の場所は references/knowledge/README.md の「JSON の項目の定義」が正本で、
項目の場所（ITEM_PATHS・TABLE_PATHS）と層の確認間隔（TIER_DAYS）は core/knowledge.py の定数を使う（同じ表を 2 か所に持たない）。

項目（と表の全体）ごとに、鮮度の 6 欄（version・last_reviewed・next_review_due・source_urls・tier・review_interval_days）を確かめる:
- version は空でない文字列、source_urls は https:// で始まる文字列の空でない配列
- last_reviewed と next_review_due は ISO 8601 の日付（YYYY-MM-DD）。last_reviewed は今日より後でない（未来日は不正）
- tier は monthly・yearly・multiyear のどれかで、review_interval_days はその層の確認間隔（35・400・1,095）
- next_review_due は last_reviewed + review_interval_days（更新の手順の 3。計算し直していない値を見つける）
期限切れ（今日 > next_review_due）は違反にしない（止めない。refresh_scan の期限切れの一覧と報告書の鮮度の欄に出す。AC-27）。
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
            rows = [(str(item.get("id", "#%d" % index)), item) for index, item in enumerate(knowledge.items(name, data))]
            rows += list(knowledge.tables(name, data))
        except (ValueError, knowledge.KnowledgeError, AttributeError):
            problems.append(distribution.violation(rel, 0, "knowledge.asset", "知識資産を読めないか、項目の配列が無い"))
            continue
        for where, item in rows:
            details = freshness_problems(item, today)
            if not details:
                continue
            found = text.find('"id": "%s"' % where)
            line = distribution.line_of(text, found) if found >= 0 else 0
            for detail in details:
                problems.append(distribution.violation(rel, line, "knowledge.freshness", "%s: %s" % (where, detail)))
    return problems
