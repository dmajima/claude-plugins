"""鮮度の走査と点検の報告（B33 `refresh scan`・`refresh report`）。

根拠: 仕様書 5.3・8.1・8.5、付録 C の AC-27・AC-28、付録 F の F-8、LD-01・LD-04・LD-27・LD-51、取り決めの 2.3・3.2 の B33。

- 走査（scan）: 知識資産の鮮度の 6 欄を持つ項目（資料の項目。core.knowledge の items と tables）ごとに、確認日と
  層ごとの確認間隔から期限切れを判定する。today は Deps.now を Deps.local_tz の日付にしたもの。today が
  next_review_due より後なら期限切れ（当日は期限内）。欄の欠け・日付の形の誤り・未来の確認日・
  last_reviewed + review_interval_days と next_review_due の不一致は「欄の不正」。どちらも止めない
- 許可リスト（fetch_targets）: 点検の取得先は、sources.json の auto_check が true で、取得方法が構造化（api・atom）で、
  利用条件の確認が yes の出典の fetch_urls と、compromised.json の check_urls（その取り出しの型を extract に持つ
  同じ条件の出典があるもの）だけ。URL は取り出しの型（EXTRACTORS）の形に全体一致するものだけ。refresh_net もこれを使う
- 報告（report）: 走査と取得の結果（refresh_net が作業フォルダに書いたもの）を合わせ、資料の項目を 4 区分（要更新・
  要確認・異常なし・点検不能）のちょうど 1 つに分け、先頭 1 行に状態（完了・一部失敗・失敗）と件数を出す。
  40 行以内・質問なし・資料への書き込みなし。取得した本文の自由文を出さない（版・日付・件数だけを出す）
- 比較の基準（前回の値）: 定期実行は状態を持たないので、資産に記録した値を基準にする。上流のコミットは出典台帳
  （provenance.json）の commit。上流のリリース・Atom・侵害版の勧告の更新日時は、確認日（last_reviewed）と自動の
  点検日（last_checked）の新しいほうの日付で、その日を含めて以後の変化を「変化あり」にする（見逃さない側）
- 警告（監視の監視の 45 日・資料ごとの確認間隔の超過）は 0.1.x（LD-01・LD-27）。本版は判定と表示だけ
- ネットワークの API を import しない（INV-39。取得は refresh_net だけ）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import calendar
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from core import BBError, hiddenchars, jsonio, knowledge, output, paths, safe_io, schema, window
from core import deps as deps_mod

SCAN_SCHEMA = "bb.refresh-scan/1"
FETCH_SCHEMA = "bb.refresh-fetch/1"
SCAN_FILE = "refresh-scan.json"
FETCH_FILE = "refresh-fetch.json"
MAX_LINES = 40  # F-8
STRUCTURED_METHODS = ("api", "atom")
COMPROMISED_KIND = "compromised_list"
BLIND_SPOT_INTERVALS = 2  # 「2 か月続けて失敗」の近似: 前回の成功が確認間隔の 2 回分より古いか記録なし
VERB_FORMS = {"scan": "refresh scan", "fetch": "refresh fetch", "report": "refresh report"}

# ---- 取得した値の形（refresh_net が取り出し、報告が検査する。値はここが正本）----

GHSA_ID = r"GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}"
RECORD_ID = r"[A-Z][A-Z0-9]{0,15}-[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
ALIAS_ID = r"[A-Z][A-Z0-9]{0,15}-[A-Za-z0-9][A-Za-z0-9._:-]{0,63}"
TAG = r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}"
TIMESTAMP = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
SHA1 = r"[0-9a-f]{40}"
MAX_IDS = 200  # 1 件の勧告の別名の件数の上限
MAX_LIST_ITEMS = 5  # per_page=1 の一覧の件数の上限
MAX_FEED_ENTRIES = 1000
_GH_OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_GH_REPO = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}"
_HOST = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:[.][a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"

# 取り出しの型（sources.json の extract の ID）。URL はこの形に全体一致するものだけを取得する
EXTRACTORS = {
    "osv_record": {
        "format": "json",
        "pattern": r"https://api[.]osv[.]dev/v1/vulns/(?P<id>" + RECORD_ID + ")",
    },
    "ghsa_record": {
        "format": "json",
        "pattern": r"https://api[.]github[.]com/(?:advisories|repos/" + _GH_OWNER + "/" + _GH_REPO
        + r"/security-advisories)/(?P<id>" + GHSA_ID + ")",
    },
    "github_commit": {
        "format": "json",
        "pattern": r"https://api[.]github[.]com/repos/" + _GH_OWNER + "/" + _GH_REPO + r"/commits[?]per_page=1",
    },
    "github_release": {
        "format": "json",
        "pattern": r"https://api[.]github[.]com/repos/" + _GH_OWNER + "/" + _GH_REPO + r"/releases[?]per_page=1",
    },
    "atom_feed": {
        "format": "atom",
        "pattern": r"https://" + _HOST + r"(?:/[A-Za-z0-9._~%-]+)*/?(?:[?][A-Za-z0-9._~%=&-]*)?",
    },
}
# compromised.json の check_urls に使える型（勧告の記録だけ）
CHECK_EXTRACTORS = ("osv_record", "ghsa_record")
_COMPILED = dict((name, re.compile(spec["pattern"])) for name, spec in EXTRACTORS.items())

# 結果の符号（列挙は英小文字。日本語は表示で付ける）
OUTCOMES = ("ok", "failed", "manual")
FAIL_KINDS = (
    "timeout", "connect", "tls", "protocol", "partial", "too_large", "too_many", "address", "policy", "error",
    "http_5xx", "moved", "format", "content_type", "encoding", "xml_doctype", "robots_unreachable",
    "count_limit", "time_limit", "size_limit", "no_result",
)
MANUAL_KINDS = ("robots_disallow", "auth_required", "redirect_offsite")
_HTTP_KIND = re.compile(r"http_[1-4][0-9]{2}")
KIND_LABEL = {
    "timeout": "時間切れ",
    "connect": "接続の失敗",
    "tls": "証明書・TLS の失敗",
    "protocol": "応答の誤り",
    "partial": "部分応答",
    "too_large": "大きさの上限の超過",
    "too_many": "件数の上限の超過",
    "address": "接続先のアドレスの拒否",
    "policy": "取得の条件の外",
    "error": "想定外の失敗",
    "http_5xx": "サーバの誤り（5xx）",
    "moved": "移転（同じドメインへのリダイレクト）",
    "format": "形式の変化",
    "content_type": "形式の変化（種類）",
    "encoding": "形式の変化（圧縮）",
    "xml_doctype": "DOCTYPE・ENTITY を含む XML の拒否",
    "robots_unreachable": "robots.txt を確かめられない",
    "count_limit": "要求の件数の上限",
    "time_limit": "時間の上限",
    "size_limit": "総量の上限",
    "no_result": "取得の記録なし",
    "robots_disallow": "robots.txt が拒否",
    "auth_required": "認証が要る",
    "redirect_offsite": "別のドメインへのリダイレクト",
}

CATEGORIES = ("update", "confirm", "ok", "unchecked")
CATEGORY_LABEL = {"update": "要更新", "confirm": "要確認", "ok": "異常なし", "unchecked": "点検不能"}
STATUS_LABEL = {"complete": "完了", "partial": "一部失敗", "failed": "失敗"}

PROC_EXPIRED = "references/knowledge/README.md の「更新の手順」"
PROC_UPSTREAM = "references/ops/refresh-routine.md の 4 章の 4（取り込みは references/provenance/provenance.md の 7 章）"
PROC_COMPROMISED = "references/ops/refresh-routine.md の 4 章の 2（2 つ以上の一次情報の一致と人の確認）"
PROC_MANUAL = "references/ops/refresh-routine.md の 2 章（手動確認の枠）"
PROC_SOURCES = "references/knowledge/README.md の「自動点検の範囲」"

CONFIRM_TEXT = {
    "terms_unknown": "確認不能（利用条件が未確認のため取得していません。手動確認が必要）",
    "terms_no": "確認不能（利用条件が自動取得を禁じるため取得していません。手動確認が必要）",
    "not_auto": "自動点検の対象外（手動確認が必要）",
    "config_mismatch": "確認不能（自動点検の設定と取得方法が合いません。手動確認が必要）",
    "no_targets": "確認不能（取得先がありません。fetch_urls と extract を確かめる）",
    "baseline_missing": "比較の基準がありません（出典台帳 provenance.json に記録したコミットが無い）",
}

# 表示に使わない文字: 共有の隠し文字の表（core/hiddenchars。制御文字・行と段落の区切り・幅の無い文字・書字方向の制御・BOM・
# タグ文字・Unicode の Cf のすべてなど。LD-109 の (5)）と、表に入らない改行・タブ・CR（前のこの節の一覧と同じく空白にする）
_LINE_CONTROLS = ("\t", "\n", "\r")


def _is_hidden(ch):
    return ch in _LINE_CONTROLS or hiddenchars.is_hidden(ch)


# ---- 小さな部品 ----


def _clean(text, limit=None):
    """表示に使う資産の文字列（制御文字・隠し文字を空白に）。長ければ切って「…」を付ける"""
    if not isinstance(text, str):
        return ""
    value = re.sub(r"\s+", " ", "".join(" " if _is_hidden(ch) else ch for ch in text)).strip()
    if limit is not None and len(value) > limit:
        value = value[: limit - 1] + "…"
    return value


def _date_or_none(value):
    try:
        return jsonio.parse_date(value)
    except jsonio.JsonError:
        return None


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _list(doc, key):
    value = doc.get(key) if isinstance(doc, dict) else None
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _item_id(item, index):
    value = item.get("id")
    if isinstance(value, str) and 0 < len(value) <= 128 and not any(_is_hidden(ch) for ch in value):
        return value
    return "#%d" % index


def _ids_text(ids, shown=3):
    ids = list(ids)
    text = "・".join(ids[:shown])
    if len(ids) > shown:
        text += " ほか %d 件" % (len(ids) - shown)
    return text


def _kinds_text(counter):
    parts = []
    for kind, number in sorted(counter.items()):
        label = KIND_LABEL.get(kind)
        if label is None:
            label = "HTTP " + kind[5:] if _HTTP_KIND.fullmatch(kind or "") else "その他"
        parts.append("%s %d" % (label, number))
    return "・".join(parts)


def local_today(deps):
    """利用者の地域の今日（Deps.now を Deps.local_tz の日付に）"""
    tz = deps.local_tz or timezone.utc
    return deps.now().astimezone(tz).date()


def next_run_date(today):
    """次回予定日（月次の目安）: 翌月の同じ日。その月に無い日は月末にする（1 月 31 日 → 2 月 28 日か 29 日）"""
    year = today.year + (1 if today.month == 12 else 0)
    month = 1 if today.month == 12 else today.month + 1
    last = calendar.monthrange(year, month)[1]
    return today.replace(year=year, month=month, day=min(today.day, last))


def timestamp_date(stamp, tz):
    """取得した時刻（TIMESTAMP の形の UTC）の地域の日付"""
    moment = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return moment.astimezone(tz or timezone.utc).date()


# ---- 走査（AC-27）----


def judge_item(item, today):
    """(状態, 不正の欄, 確認日, 期限)。状態は valid・expired・invalid。期限の当日は valid"""
    problems = list(knowledge.missing_freshness(item))
    reviewed = _date_or_none(item.get("last_reviewed"))
    due = _date_or_none(item.get("next_review_due"))
    if reviewed is None and "last_reviewed" not in problems:
        problems.append("last_reviewed")
    if due is None and "next_review_due" not in problems:
        problems.append("next_review_due")
    if reviewed is not None and reviewed > today:
        problems.append("future")
    interval = item.get("review_interval_days")
    if reviewed is not None and due is not None and _is_int(interval) and interval >= 1:
        if reviewed + timedelta(days=interval) != due:
            problems.append("inconsistent")
    if problems:
        return "invalid", problems, reviewed, due
    if today > due:
        return "expired", problems, reviewed, due
    return "valid", problems, reviewed, due


def _unit(asset, unit_id, item, today):
    state, problems, reviewed, due = judge_item(item, today)
    tier = item.get("tier")
    return {
        "asset": asset,
        "id": unit_id,
        "tier": tier if tier in knowledge.TIER_DAYS else None,
        "last_reviewed": reviewed.isoformat() if reviewed is not None else None,
        "next_review_due": due.isoformat() if due is not None else None,
        "state": state,
        "problems": problems,
    }


def summarize(units, asset_errors=()):
    """件数と最も古い確認日（報告書の「参照資料の鮮度」欄の材料。AC-27）"""
    summary = {"total": 0, "valid": 0, "expired": 0, "invalid": 0, "oldest_reviewed": None, "by_asset": {},
               "asset_errors": list(asset_errors)}
    for unit in units:
        entry = summary["by_asset"].setdefault(unit["asset"], {"total": 0, "expired": 0, "invalid": 0, "oldest_reviewed": None})
        for holder in (summary, entry):
            holder["total"] += 1
            if unit["state"] in ("expired", "invalid"):
                holder[unit["state"]] += 1
            reviewed = unit["last_reviewed"]
            if reviewed is not None and (holder["oldest_reviewed"] is None or reviewed < holder["oldest_reviewed"]):
                holder["oldest_reviewed"] = reviewed
        if unit["state"] == "valid":
            summary["valid"] += 1
    return summary


def scan(today, loader=None, names=None):
    """資料の項目の一覧と件数。資産を読めないときは asset_errors に名前を入れて続ける（止めない）"""
    load = loader or knowledge.load
    units = []
    errors = []
    for name in names or knowledge.ASSETS:
        try:
            data = load(name)
            listed = knowledge.items(name, data)
            tables = knowledge.tables(name, data)
        except BBError:
            errors.append(name)
            continue
        for index, item in enumerate(listed):
            units.append(_unit(name, _item_id(item, index), item, today))
        for where, table in tables:
            units.append(_unit(name, where, table, today))
    return {"today": today.isoformat(), "units": units, "asset_errors": errors, "summary": summarize(units, errors)}


def last_success(sources_items, today):
    """前回の成功日（出典一覧の last_checked の最新。AC-28・F-8）。欠落・形式の不正・未来の日付は状態が不明"""
    found = []
    invalid = False
    future = False
    for item in sources_items:
        value = item.get("last_checked")
        if value is None:
            continue
        parsed = _date_or_none(value)
        if parsed is None:
            invalid = True
        elif parsed > today:
            future = True
        else:
            found.append(parsed)
    if invalid:
        return {"state": "invalid", "date": None}
    if future:
        return {"state": "future", "date": None}
    if not found:
        return {"state": "missing", "date": None}
    return {"state": "ok", "date": max(found).isoformat()}


def last_success_text(info):
    if info["state"] == "ok":
        return "前回の成功日: " + info["date"]
    reason = {
        "missing": "出典一覧の last_checked に記録がありません",
        "invalid": "出典一覧の last_checked の形が不正です",
        "future": "出典一覧の last_checked が未来の日付です",
    }[info["state"]]
    return "前回の成功日: 点検の状態が不明（%s）" % reason


def freshness_summary(today, loader=None):
    """報告書の「参照資料の鮮度」欄と冒頭の行の材料（最も古い確認日・期限切れの件数・前回の成功日）"""
    result = scan(today, loader)
    load = loader or knowledge.load
    try:
        sources_items = knowledge.items("sources", load("sources"))
    except BBError:
        sources_items = []
    summary = dict(result["summary"])
    summary["last_success"] = last_success(sources_items, today)
    return summary


# ---- 許可リスト（取得の対象）----


def url_safe(url):
    """固定の URL として扱える綴りか（https・ASCII・userinfo とポートとフラグメントなし・.. と // なし）"""
    if not isinstance(url, str) or not (12 <= len(url) <= 2048) or not url.startswith("https://"):
        return False
    if any(not (0x21 <= ord(ch) <= 0x7E) for ch in url) or "#" in url or "\\" in url:
        return False
    rest = url[len("https://"):]
    authority = re.split(r"[/?]", rest, 1)[0]
    if not authority or "@" in authority or ":" in authority:
        return False
    tail = rest[len(authority):]
    path = tail.split("?", 1)[0]
    if "//" in path or "/./" in path or "/../" in path or path.endswith("/.") or path.endswith("/.."):
        return False
    lowered = url.lower()
    return not any(code in lowered for code in ("%2e", "%2f", "%5c", "%00"))


def url_host(url):
    return re.split(r"[/?]", url[len("https://"):], 1)[0].lower()


def url_path(url):
    rest = url[len("https://"):]
    tail = rest[len(re.split(r"[/?]", rest, 1)[0]):]
    if not tail:
        return "/"
    return tail if tail.startswith("/") else "/" + tail


def match_extractor(url, allowed):
    """URL が全体一致する取り出しの型（allowed の順。合わなければ None）"""
    if not url_safe(url):
        return None
    for name in allowed:
        if name in _COMPILED and _COMPILED[name].fullmatch(url):
            return name
    return None


def url_record_id(extract, url):
    """勧告の記録の URL の ID（osv_record・ghsa_record だけ。ほかは None）"""
    found = _COMPILED[extract].fullmatch(url) if extract in _COMPILED else None
    if found is None or "id" not in found.groupdict():
        return None
    return found.group("id")


def eligible_source(item):
    """自動で取得してよい出典か（auto_check が true・構造化・利用条件の確認が yes）"""
    return item.get("auto_check") is True and item.get("fetch_method") in STRUCTURED_METHODS and item.get("terms_ok") == "yes"


def _add_target(targets, rejected, url, extract, source_id, entry_id, where, owner, index):
    current = targets.get(url)
    if current is None:
        current = {"url": url, "host": url_host(url), "path": url_path(url), "extract": extract,
                   "record_id": url_record_id(extract, url), "source_ids": [], "entry_ids": []}
        targets[url] = current
    elif current["extract"] != extract:
        rejected.append({"where": where, "id": owner, "index": index, "reason": "conflict"})
        return
    if source_id not in current["source_ids"]:
        current["source_ids"].append(source_id)
    if entry_id is not None and entry_id not in current["entry_ids"]:
        current["entry_ids"].append(entry_id)


def fetch_targets(sources_doc, compromised_doc):
    """refresh_net の許可リスト。{"targets": [...URL の昇順], "rejected": [{"where", "id", "index", "reason"}]}。
    check_urls は、その取り出しの型を extract に持つ取得の条件を満たすデータ源（kind が compromised_list でない出典。
    SRC-OSV・SRC-GHSA）があるときだけ対象にする（侵害版の一覧の利用条件はデータ源の条件による）"""
    targets = {}
    rejected = []
    covering = {}
    providers = {}
    for position, item in enumerate(_list(sources_doc, "sources")):
        sid = _item_id(item, position)
        if not eligible_source(item):
            continue
        extracts = [name for name in (item.get("extract") or []) if isinstance(name, str) and name in EXTRACTORS]
        for name in extracts:
            covering.setdefault(name, []).append(sid)
            if item.get("kind") != COMPROMISED_KIND:
                providers.setdefault(name, []).append(sid)
        urls = item.get("fetch_urls")
        for index, url in enumerate(urls if isinstance(urls, list) else []):
            extract = match_extractor(url, extracts)
            if extract is None:
                rejected.append({"where": "sources", "id": sid, "index": index, "reason": "no_extractor"})
                continue
            _add_target(targets, rejected, url, extract, sid, None, "sources", sid, index)
    for position, entry in enumerate(_list(compromised_doc, "entries")):
        cid = _item_id(entry, position)
        urls = entry.get("check_urls")
        for index, url in enumerate(urls if isinstance(urls, list) else []):
            extract = match_extractor(url, CHECK_EXTRACTORS)
            if extract is None:
                rejected.append({"where": "compromised", "id": cid, "index": index, "reason": "no_extractor"})
                continue
            if not providers.get(extract):
                rejected.append({"where": "compromised", "id": cid, "index": index, "reason": "not_covered"})
                continue
            for sid in covering[extract]:
                _add_target(targets, rejected, url, extract, sid, cid, "compromised", cid, index)
    ordered = []
    for url in sorted(targets):
        target = targets[url]
        target["source_ids"] = sorted(target["source_ids"])
        target["entry_ids"] = sorted(target["entry_ids"])
        ordered.append(target)
    return {"targets": ordered, "rejected": rejected}


def load_documents():
    """sources・compromised（知識資産）と provenance（出典台帳）。読めないものは None と名前の一覧"""
    docs = {}
    errors = []
    for name in ("sources", "compromised"):
        try:
            docs[name] = knowledge.load(name)
        except BBError:
            docs[name] = None
            errors.append(name)
    try:
        docs["provenance"] = safe_io.read_json(os.path.join(paths.references_root(), "provenance", "provenance.json"),
                                               max_bytes=8 * 1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        docs["provenance"] = None
    return docs, errors


# ---- 取得の記録の検査 ----

_TS = schema.Str(pattern=TIMESTAMP)
_ID = schema.Str(pattern=ALIAS_ID, max_len=80)
VALUE_SPECS = {
    "osv_record": schema.Obj(required={"id": _ID, "modified": _TS, "withdrawn": schema.Nullable(_TS),
                                       "aliases": schema.Arr(_ID, max_items=MAX_IDS)}),
    "ghsa_record": schema.Obj(required={"id": _ID, "modified": _TS, "withdrawn": schema.Nullable(_TS),
                                        "aliases": schema.Arr(_ID, max_items=MAX_IDS)}),
    "github_commit": schema.Obj(required={"sha": schema.Str(pattern=SHA1), "date": _TS}),
    "github_release": schema.Obj(required={"present": schema.Bool(), "tag": schema.Nullable(schema.Str(pattern=TAG)),
                                           "tag_valid": schema.Bool(), "published": schema.Nullable(_TS),
                                           "prerelease": schema.Bool()}),
    "atom_feed": schema.Obj(required={"updated": schema.Nullable(_TS),
                                      "entries": schema.Int(minimum=0, maximum=MAX_FEED_ENTRIES),
                                      "latest": schema.Nullable(_TS)}),
}
RESULT_SPEC = schema.Obj(required={
    "url": schema.Str(min_len=12, max_len=2048),
    "extract": schema.Str(enum=tuple(EXTRACTORS)),
    "outcome": schema.Str(enum=OUTCOMES),
    "kind": schema.Nullable(schema.Str(max_len=32)),
    "status": schema.Nullable(schema.Int(minimum=100, maximum=599)),
    "attempted": schema.Bool(),
    "value": schema.Nullable(schema.Obj(extra=True)),
})
FETCH_SPEC = schema.Obj(required={
    "schema": schema.Const(FETCH_SCHEMA),
    "run_id": schema.Nullable(schema.Str(pattern=schema.RUN_ID)),
    "created_at": schema.Nullable(schema.Time()),
    "user_agent": schema.Str(min_len=1, max_len=256),
    "requests": schema.Int(minimum=0),
    "bytes": schema.Int(minimum=0),
    "limits": schema.Obj(extra=True),
    "robots": schema.Arr(schema.Obj(required={
        "host": schema.Str(min_len=1, max_len=253),
        "state": schema.Str(enum=("rules", "unavailable", "unreachable", "skipped")),
        "status": schema.Nullable(schema.Int(minimum=100, maximum=599)),
        "kind": schema.Nullable(schema.Str(max_len=32)),
    }), max_items=1000),
    "results": schema.Arr(RESULT_SPEC, max_items=10000),
    "counts": schema.Obj(extra=True),
    "asset_errors": schema.Arr(schema.Str(max_len=64), max_items=16),
})


def result_errors(result):
    """1 件の結果の形の誤り（空なら合格）。outcome と kind と value の組み合わせも確かめる"""
    errors = schema.validate(result, RESULT_SPEC)
    if errors:
        return errors
    outcome = result["outcome"]
    kind = result["kind"]
    if outcome == "ok":
        if kind is not None or result["value"] is None:
            return ["ok の組み合わせ"]
        return schema.validate(result["value"], VALUE_SPECS[result["extract"]])
    if result["value"] is not None:
        return ["失敗に値がある"]
    if outcome == "failed" and not (kind in FAIL_KINDS or _HTTP_KIND.fullmatch(kind or "")):
        return ["失敗の種類が一覧の外"]
    if outcome == "manual" and kind not in MANUAL_KINDS:
        return ["手動確認の種類が一覧の外"]
    return []


def index_results(fetch_doc, plan, run_id=None):
    """(URL → 結果, 記録の状態)。状態は ok・missing・invalid。許可リストの外の URL の結果があれば全体を invalid"""
    if fetch_doc is None:
        return {}, "missing"
    if schema.validate(fetch_doc, FETCH_SPEC):
        return {}, "invalid"
    if run_id is not None and fetch_doc.get("run_id") != run_id:
        return {}, "invalid"
    expected = dict((target["url"], target["extract"]) for target in plan["targets"])
    results = {}
    for result in fetch_doc["results"]:
        if result_errors(result) or expected.get(result["url"]) != result["extract"] or result["url"] in results:
            return {}, "invalid"
        results[result["url"]] = result
    return results, "ok"


# ---- 報告（AC-28・F-8）----


def _upstream_commits(provenance_doc):
    commits = {}
    for upstream in _list(provenance_doc, "upstreams"):
        source_id = upstream.get("source_id")
        commit = upstream.get("commit")
        if isinstance(source_id, str) and schema.matches(SHA1, commit):
            commits[source_id] = {"commit": commit, "short": commit[:7]}
    return commits


def _known_ids(entry):
    known = set()
    identifiers = entry.get("identifiers")
    if isinstance(identifiers, dict):
        for values in identifiers.values():
            if isinstance(values, list):
                known.update(value for value in values if isinstance(value, str))
    return known


class _Context(object):
    def __init__(self, today, tz, sources_doc, compromised_doc, provenance_doc):
        self.today = today
        self.tz = tz or timezone.utc
        self.sources = {}
        for position, item in enumerate(_list(sources_doc, "sources")):
            self.sources.setdefault(_item_id(item, position), item)
        self.entries = {}
        for position, entry in enumerate(_list(compromised_doc, "entries")):
            self.entries.setdefault(_item_id(entry, position), entry)
        self.commits = _upstream_commits(provenance_doc)
        holders = sorted(sid for sid, item in self.sources.items() if item.get("kind") == COMPROMISED_KIND)
        self.compromised_checked = self.sources[holders[0]].get("last_checked") if holders else None

    def baseline(self, item, extra_checked=None):
        """比較の基準の日（確認日と自動の点検日の新しいほう。未来・不正の日付は使わない）"""
        dates = []
        for value in (item.get("last_reviewed"), item.get("last_checked"), extra_checked):
            parsed = _date_or_none(value)
            if parsed is not None and parsed <= self.today:
                dates.append(parsed)
        return max(dates) if dates else None

    def on_or_after(self, stamp, baseline):
        return stamp is not None and (baseline is None or timestamp_date(stamp, self.tz) >= baseline)


def _new_finding():
    return {"confirm": [], "changes": [], "entry_changes": [], "failures": Counter(), "manual": Counter(),
            "unverified": Counter(), "compromised": []}


def _eval_entry(ctx, cid, targets, outcome):
    """侵害版の一覧の 1 項目: 勧告の記録の更新日時・取り下げ・別名を基準の日と比べる（変化は人の確認待ち）。
    取得の失敗は「確かめられなかった」に数える。robots.txt の拒否などの取得しない判断（manual）は出典の行に出し、
    その項目の URL が 1 件も確かめられなかったときだけ「確かめられなかった」に数える"""
    finding = _new_finding()
    entry = ctx.entries[cid]
    baseline = ctx.baseline(entry, ctx.compromised_checked)
    known = _known_ids(entry)
    checked = 0
    held = Counter()
    for target in targets:
        result = outcome[target["url"]]
        if result["outcome"] == "manual":
            held[result["kind"]] += 1
            continue
        if result["outcome"] != "ok":
            finding["unverified"][result["kind"]] += 1
            continue
        checked += 1
        value = result["value"]
        withdrawn = value["withdrawn"] is not None and ctx.on_or_after(value["withdrawn"], baseline)
        if ctx.on_or_after(value["modified"], baseline) or withdrawn:
            finding["entry_changes"].append({
                "extract": target["extract"],
                "withdrawn": value["withdrawn"] is not None,
                "aliases_added": len(set(value["aliases"]) - known - {value["id"]}),
                "no_baseline": baseline is None,
            })
    if held and not checked:
        finding["unverified"].update(held)
    return finding


def _eval_source(ctx, sid, targets, outcome, changed_entries):
    finding = _new_finding()
    item = ctx.sources[sid]
    structured = item.get("fetch_method") in STRUCTURED_METHODS
    auto = item.get("auto_check") is True
    terms = item.get("terms_ok")
    if structured and terms == "no":
        finding["confirm"].append("terms_no")
        return finding
    if structured and terms != "yes":
        finding["confirm"].append("terms_unknown")
        return finding
    if structured and not auto:
        finding["confirm"].append("not_auto")
        return finding
    if auto and not structured:
        finding["confirm"].append("config_mismatch")
        return finding
    if not auto:
        return finding  # HTML・PDF は手動確認の枠（期限切れだけを見る）
    if not targets:
        finding["confirm"].append("no_targets")
    baseline = ctx.baseline(item)
    for target in targets:
        result = outcome[target["url"]]
        if result["outcome"] == "manual":
            finding["manual"][result["kind"]] += 1
            continue
        if result["outcome"] != "ok":
            finding["failures"][result["kind"]] += 1
            continue
        value = result["value"]
        extract = target["extract"]
        if extract == "github_commit":
            recorded = ctx.commits.get(sid)
            if recorded is None:
                if "baseline_missing" not in finding["confirm"]:
                    finding["confirm"].append("baseline_missing")
            elif value["sha"] != recorded["commit"]:
                finding["changes"].append({"kind": "commit", "sha7": value["sha"][:7],
                                           "date": timestamp_date(value["date"], ctx.tz).isoformat()})
        elif extract == "github_release":
            if value["present"] and ctx.on_or_after(value["published"], baseline):
                finding["changes"].append({"kind": "release", "tag": value["tag"], "prerelease": value["prerelease"],
                                           "date": timestamp_date(value["published"], ctx.tz).isoformat()})
        elif extract == "atom_feed":
            latest = value["latest"] or value["updated"]
            if ctx.on_or_after(latest, baseline):
                finding["changes"].append({"kind": "feed", "entries": value["entries"],
                                           "date": timestamp_date(latest, ctx.tz).isoformat()})
    if item.get("kind") == COMPROMISED_KIND and changed_entries:
        finding["compromised"] = list(changed_entries)
        finding["confirm"].append("compromised_changes")
    return finding


def category_of(unit, finding):
    """4 区分のちょうど 1 つ（要確認 > 要更新 > 点検不能 > 異常なし の順に最初に当たったもの）"""
    finding = finding or {}
    if finding.get("confirm") or finding.get("manual") or finding.get("entry_changes"):
        return "confirm"
    if finding.get("changes") or unit["state"] in ("expired", "invalid"):
        return "update"
    if finding.get("failures") or finding.get("unverified"):
        return "unchecked"
    return "ok"


def _has_content(finding):
    if not finding:
        return False
    return any(finding[key] for key in ("confirm", "changes", "entry_changes", "failures", "manual"))


def _change_text(change):
    if change["kind"] == "commit":
        return "新しいコミット %s（%s）" % (change["sha7"], change["date"])
    if change["kind"] == "release":
        tag = change["tag"] if change["tag"] is not None else "（表示しない形の版名）"
        return "新しいリリース %s%s（%s）" % (tag, "（プレリリース）" if change["prerelease"] else "", change["date"])
    return "新しい項目（最新 %s・%d 件）" % (change["date"], change["entries"])


def _affects(item, default=""):
    values = [_clean(value, 60) for value in (item.get("affects") or []) if isinstance(value, str)]
    values = [value for value in values if value]
    if not values:
        return default
    text = "・".join(values[:3])
    return text + (" ほか %d 件" % (len(values) - 3) if len(values) > 3 else "")


def _source_line(ctx, unit, finding, category):
    sid = unit["id"]
    item = ctx.sources.get(sid, {})
    recorded = ctx.commits.get(sid)
    version = "%s（出典台帳のコミット）" % recorded["short"] if recorded else _clean(item.get("version"), 40)
    parts = []
    procedure = PROC_SOURCES
    for reason in finding["confirm"]:
        if reason == "compromised_changes":
            parts.append("人の確認待ち %d 件（%s）" % (len(finding["compromised"]), _ids_text(finding["compromised"], 6)))
            procedure = PROC_COMPROMISED
        else:
            parts.append(CONFIRM_TEXT[reason])
            procedure = PROC_MANUAL if reason.startswith("terms") or reason == "not_auto" else PROC_SOURCES
    if finding["manual"]:
        parts.append("確認不能（%s。手動確認が必要）" % _kinds_text(finding["manual"]))
        procedure = PROC_MANUAL
    for change in finding["changes"]:
        parts.append(_change_text(change))
        procedure = PROC_UPSTREAM
    if unit["state"] == "expired":
        parts.append("確認の期限 %s を過ぎています" % unit["next_review_due"])
    elif unit["state"] == "invalid":
        parts.append("鮮度の欄が不正です")
    if finding["failures"]:
        parts.append("ほかに取得失敗 %d 件（%s）" % (sum(finding["failures"].values()), _kinds_text(finding["failures"])))
    if not finding["changes"] and not finding["confirm"] and not finding["manual"] and unit["state"] in ("expired", "invalid"):
        procedure = PROC_EXPIRED
    return "- %s %s %s: 現在の版 %s / 原典の変化: %s / 影響: %s / 手順: %s" % (
        CATEGORY_LABEL[category], sid, _clean(item.get("title"), 50) or "（題名なし）", version or "（記録なし）",
        "・".join(parts), _affects(item, "（記録なし）"), procedure)


def _entry_line(ctx, unit, finding):
    entry = ctx.entries.get(unit["id"], {})
    changes = finding["entry_changes"]
    distinct = len(set(change["extract"] for change in changes))
    if any(change["no_baseline"] for change in changes):
        basis = "比較の基準なし"
    elif distinct >= 2:
        basis = "%d つの一次情報で変化" % distinct
    else:
        basis = "一次情報 1 件だけ"
    text = "更新 %d 件（%s）" % (len(changes), basis)
    withdrawn = sum(1 for change in changes if change["withdrawn"])
    aliases = sum(change["aliases_added"] for change in changes)
    if withdrawn:
        text += "・取り下げ %d" % withdrawn
    if aliases:
        text += "・別名の追加 %d" % aliases
    if unit["state"] == "expired":
        text += "・確認の期限 %s を過ぎています" % unit["next_review_due"]
    if finding["unverified"]:
        text += "・ほかに確かめられなかった取得 %d 件" % sum(finding["unverified"].values())
    return "- 要確認 %s %s: 現在の版 %s / 原典の変化: %s / 人の確認待ち / 影響: compromised.json / 手順: %s" % (
        unit["id"], _clean(entry.get("name"), 50) or "（名前なし）", _clean(entry.get("version"), 40) or "（記録なし）",
        text, PROC_COMPROMISED)


def _asset_order(asset):
    """行の並び: 出典一覧の項目（メンテナが見る単位）→ 侵害版の一覧の項目 → ほかの資産（行の上限で省くのは後ろから）"""
    if asset == "sources":
        return 0
    if asset == "compromised":
        return 1
    return 2 + (knowledge.ASSETS.index(asset) if asset in knowledge.ASSETS else len(knowledge.ASSETS))


def _aggregate_lines(rows):
    """期限切れ・欄の不正だけの項目を資産ごとに 1 行にまとめる"""
    groups = {}
    for unit, finding in rows:
        groups.setdefault((unit["asset"], unit["state"]), []).append((unit, finding))
    lines = []
    for asset, state in sorted(groups, key=lambda key: (_asset_order(key[0]), key[1])):
        members = groups[(asset, state)]
        ids = [unit["id"] for unit, _finding in members]
        unverified = sum(1 for _unit, finding in members if finding and finding.get("unverified"))
        note = "（うち今回確かめられなかった %d 件）" % unverified if unverified else ""
        if state == "expired":
            oldest = min(unit["last_reviewed"] for unit, _finding in members)
            lines.append("- 要更新 期限切れ %s.json: %d 件%s（最も古い確認日 %s。%s） / 手順: %s" % (
                asset, len(members), note, oldest, _ids_text(ids), PROC_EXPIRED))
        else:
            lines.append("- 要更新 鮮度の欄の不正 %s.json: %d 件%s（%s） / 手順: %s" % (
                asset, len(members), note, _ids_text(ids), PROC_EXPIRED))
    return lines


def _blind_spots(ctx, rows):
    spots = []
    for unit, finding in rows:
        if unit["asset"] != "sources" or not finding or not finding["failures"]:
            continue
        item = ctx.sources.get(unit["id"], {})
        checked = _date_or_none(item.get("last_checked"))
        interval = item.get("review_interval_days")
        limit = BLIND_SPOT_INTERVALS * (interval if _is_int(interval) and interval >= 1 else 35)
        if checked is None or checked > ctx.today:
            spots.append("%s（前回の成功の記録なし）" % unit["id"])
        elif (ctx.today - checked).days > limit:
            spots.append("%s（前回の成功 %s）" % (unit["id"], checked.isoformat()))
    return spots


def _fit(lines, budget):
    """行を budget 行以内に収める（超える分は「ほか N 件」の 1 行にまとめる）"""
    if len(lines) <= budget:
        return list(lines)
    keep = max(budget - 1, 0)
    rest = lines[keep:]
    counts = Counter(line.split(" ", 2)[1] for line in rest if line.startswith("- "))
    detail = "・".join("%s %d" % (label, counts[label]) for label in sorted(counts))
    return list(lines[:keep]) + ["- ほか %d 行（%s。行の上限のため省略）" % (len(rest), detail)]


def _actions(categories_seen, ctx, rows, success):
    actions = []
    if any(finding and finding.get("entry_changes") for _unit, finding in rows):
        actions.append("侵害版の一覧の変化を一次情報で照合する（2 つ以上の一次情報の一致と人の確認があるまで採らない）")
    if any(finding and finding.get("changes") for _unit, finding in rows):
        actions.append("上流の新しいコミット・リリースを確かめ、取り込むかを人が判断する")
    if any(unit["state"] in ("expired", "invalid") for unit, _finding in rows):
        actions.append("期限切れ・欄の不正の資料を一次情報で確かめ、version・last_reviewed・next_review_due を改める")
    if any(finding and (finding.get("confirm") or finding.get("manual")) and not finding.get("compromised")
           for _unit, finding in rows):
        actions.append("確認不能の出典を手動で確かめる")
    if "unchecked" in categories_seen or any(finding and finding.get("failures") for _unit, finding in rows):
        actions.append("取得できなかった出典を手動で確かめ、次回の点検の結果を見る")
    if success["state"] != "ok":
        actions.append("点検の報告を確かめたら、リリースで sources.json の last_checked を記入する")
    return actions[:3]


def build_report(today, tz, scanned, plan, results, fetch_state, sources_doc, compromised_doc, provenance_doc,
                 asset_errors=()):
    """報告の行（40 行以内）・件数・状態。results は index_results の結果（URL → 結果）"""
    ctx = _Context(today, tz, sources_doc, compromised_doc, provenance_doc)
    outcome = {}
    for target in plan["targets"]:
        result = results.get(target["url"])
        if result is None:
            result = {"url": target["url"], "extract": target["extract"], "outcome": "failed", "kind": "no_result",
                      "status": None, "attempted": False, "value": None}
        outcome[target["url"]] = result
    by_source = {}
    by_entry = {}
    for target in plan["targets"]:
        for sid in target["source_ids"]:
            by_source.setdefault(sid, []).append(target)
        for cid in target["entry_ids"]:
            by_entry.setdefault(cid, []).append(target)
    entry_findings = dict((cid, _eval_entry(ctx, cid, by_entry.get(cid, []), outcome)) for cid in ctx.entries)
    changed = sorted(cid for cid, finding in entry_findings.items() if finding["entry_changes"])
    source_findings = dict((sid, _eval_source(ctx, sid, by_source.get(sid, []), outcome, changed)) for sid in ctx.sources)

    rows = []
    for unit in scanned["units"]:
        finding = None
        if unit["asset"] == "sources":
            finding = source_findings.get(unit["id"])
        elif unit["asset"] == "compromised":
            finding = entry_findings.get(unit["id"])
        rows.append((unit, finding))
    rows.sort(key=lambda row: (_asset_order(row[0]["asset"]), row[0]["id"]))
    counts = dict((name, 0) for name in CATEGORIES)
    listed = dict((name, []) for name in CATEGORIES)
    individual = {"update": [], "confirm": []}
    aggregate = []
    unchecked_sources = []
    unchecked_entries = []
    for unit, finding in rows:
        category = category_of(unit, finding)
        counts[category] += 1
        listed[category].append(unit["asset"] + ":" + unit["id"])
        if category in ("update", "confirm"):
            if unit["asset"] == "compromised" and finding and finding["entry_changes"]:
                individual["confirm"].append(_entry_line(ctx, unit, finding))
            elif unit["asset"] == "sources" and _has_content(finding):
                individual[category].append(_source_line(ctx, unit, finding, category))
            else:
                aggregate.append((unit, finding))
        elif category == "unchecked":
            if unit["asset"] == "sources":
                unchecked_sources.append((unit, finding))
            else:
                unchecked_entries.append(unit["id"])
    for name in asset_errors:
        counts["unchecked"] += 1
        listed["unchecked"].append(name + ":（資産）")

    unchecked_lines = []
    for unit, finding in unchecked_sources:
        item = ctx.sources.get(unit["id"], {})
        failed = finding["failures"] + finding["unverified"]
        checked = _date_or_none(item.get("last_checked"))
        unchecked_lines.append("- 点検不能 LOOKUP_FAILED %s %s: 取得失敗 %d 件（%s） / 前回の成功: %s" % (
            unit["id"], _clean(item.get("title"), 50), sum(failed.values()), _kinds_text(failed),
            checked.isoformat() if checked is not None else "記録なし"))
    if unchecked_entries:
        unchecked_lines.append("- 点検不能 LOOKUP_FAILED compromised.json: 確かめられなかった項目 %d 件（%s）" % (
            len(unchecked_entries), _ids_text(unchecked_entries, 6)))
    if asset_errors:
        unchecked_lines.append("- 点検不能 資産を読めません: %s" % "・".join(asset_errors))
    if fetch_state != "ok" and plan["targets"]:
        unchecked_lines.append("- 点検不能 LOOKUP_FAILED 取得の記録が%s（refresh fetch の結果を使えません）" % (
            "ありません" if fetch_state == "missing" else "壊れています"))

    sources_items = list(ctx.sources.values())
    success = last_success(sources_items, today)
    spots = _blind_spots(ctx, rows)
    attempted = [outcome[target["url"]] for target in plan["targets"]]
    failed_all = bool(attempted) and all(result["outcome"] == "failed" for result in attempted)
    lookup_failed = bool(fetch_state != "ok" and plan["targets"]) or any(
        finding and (finding["failures"] or finding["unverified"]) for _unit, finding in rows)
    any_failure = lookup_failed or bool(asset_errors)
    if (fetch_state != "ok" and plan["targets"]) or failed_all or "sources" in asset_errors:
        status = "failed"
    elif any_failure:
        status = "partial"
    else:
        status = "complete"

    header = "鮮度点検 %s: %s / %s" % (today.isoformat(), STATUS_LABEL[status], "・".join(
        "%s %d" % (CATEGORY_LABEL[name], counts[name]) for name in CATEGORIES))
    tail = "%s / 次回予定日（月次の目安）: %s" % (last_success_text(success), next_run_date(today).isoformat())
    actions = _actions(set(name for name in CATEGORIES if counts[name]), ctx, rows, success)
    action_lines = ["次にすること %d: %s" % (index + 1, text) for index, text in enumerate(actions)] or ["次にすること: なし"]
    spot_lines = ["点検の死角（今回の取得に失敗し、前回の成功が無いか確認間隔の 2 回分より古い）: " + _ids_text(spots, 6)] if spots else []
    unchecked_lines = _fit(unchecked_lines, 7)
    fixed = 1 + len(unchecked_lines) + len(spot_lines) + len(action_lines) + 1
    items = _fit(individual["update"] + _aggregate_lines(aggregate) + individual["confirm"], MAX_LINES - fixed)
    lines = [header] + items + unchecked_lines + spot_lines + action_lines + [tail]
    reasons = ["LOOKUP_FAILED"] if lookup_failed else []
    data = {
        "status": status,
        "counts": counts,
        "lines": len(lines),
        "fetch_record": fetch_state,
        "last_success": success,
        "next_run": next_run_date(today).isoformat(),
        "items": dict((name, listed[name][:50]) for name in ("update", "confirm", "unchecked")),
        "blind_spots": len(spots),
    }
    return {"lines": lines, "status": status, "counts": counts, "reasons": reasons, "data": data}


# ---- サブコマンド（B33 の scan・report）----


def run_argument(argv, verb):
    """argv（REST の語の並び）から run_id を取り出す（形が違えば使い方の誤り = 終了コード 2）"""
    expected = VERB_FORMS[verb].split(" ")
    if (not isinstance(argv, (list, tuple)) or len(argv) != 4 or list(argv[:2]) != expected or argv[2] != "--run"
            or not schema.is_run_id(argv[3])):
        raise BBError("bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）", exit_code=2)
    return argv[3]


def require_refresh(deps, run_id):
    """点検の実行（session start --mode refresh）の作業フォルダと状態を確かめる"""
    if not safe_io.is_dir_nofollow(paths.work_dir(deps, run_id)):
        raise BBError("作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）", exit_code=13)
    state = window.load_state(deps, run_id)
    if state.get("mode") != "refresh":
        raise BBError("点検の実行ではありません（session start --mode refresh で始めた実行だけで使えます）", exit_code=2)
    return state


def entry_from_argv0(argv0):
    """B01 の data.entry と同じ綴り（cli.py の綴りから求める。entry/dispatch と同じ規則）。求められなければ None"""
    if not isinstance(argv0, str) or not argv0:
        return None
    entry = safe_io.to_slash(os.path.join(os.path.dirname(os.path.abspath(argv0)), "bb.sh"))
    if any(ch in entry for ch in ('"', "$", "`", "\\")) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    if "/./" in entry or "/../" in entry or entry.startswith("~") or not entry.endswith("/entry/bb.sh"):
        return None
    return entry if safe_io.is_file_nofollow(entry) else None


def next_steps(argv0, run_id, rest):
    entry = entry_from_argv0(sys.argv[0] if argv0 is None else argv0)
    return [output.bash_next(entry, rest + " --run " + run_id)] if entry else []


def scan_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), SCAN_FILE)


def fetch_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), FETCH_FILE)


def _scan_main(deps, run_id, argv0):
    today = local_today(deps)
    result = scan(today)
    docs, _errors = load_documents()
    plan = fetch_targets(docs["sources"], docs["compromised"])
    sources_items = _list(docs["sources"], "sources")
    success = last_success(sources_items, today)
    doc = {
        "schema": SCAN_SCHEMA,
        "run_id": run_id,
        "today": result["today"],
        "created_at": jsonio.iso_utc(deps.now()),
        "summary": result["summary"],
        "units": result["units"],
        "last_success": success,
        "targets": len(plan["targets"]),
        "rejected": plan["rejected"],
    }
    path = scan_path(deps, run_id)
    safe_io.write_json(path, doc, paths.roots(deps))
    summary = result["summary"]
    display = ["鮮度の走査 %s: 資料の項目 %d 件・期限切れ %d 件・欄の不正 %d 件（最も古い確認日 %s）・取得の対象 %d 件" % (
        result["today"], summary["total"], summary["expired"], summary["invalid"],
        summary["oldest_reviewed"] or "記録なし", len(plan["targets"]))]
    data = {
        "scan_file": safe_io.to_slash(path),
        "today": result["today"],
        "summary": summary,
        "last_success": success,
        "targets": len(plan["targets"]),
        "rejected": len(plan["rejected"]),
    }
    env = output.envelope("refresh scan", run_id, 0, display=display, next_=next_steps(argv0, run_id, "refresh fetch"),
                          data=data)
    return output.emit(env)


SCAN_RECORD_SPEC = schema.Obj(required={
    "schema": schema.Const(SCAN_SCHEMA),
    "run_id": schema.Str(pattern=schema.RUN_ID),
    "today": schema.Date(),
    "created_at": schema.Time(),
}, extra=True)


def _report_today(deps, run_id):
    """走査の記録の today（無い・壊れた・今日から 1 日より離れたときは今日）と記録の状態"""
    today = local_today(deps)
    try:
        record = safe_io.read_json(scan_path(deps, run_id), base=paths.home_base(deps), max_bytes=16 * 1024 * 1024,
                                   missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return today, "invalid"
    if record is None:
        return today, "missing"
    if schema.validate(record, SCAN_RECORD_SPEC) or record["run_id"] != run_id:
        return today, "invalid"
    recorded = jsonio.parse_date(record["today"])
    if abs((recorded - today).days) > 1:
        return today, "invalid"
    return recorded, "ok"


def read_fetch_record(deps, run_id, plan):
    try:
        doc = safe_io.read_json(fetch_path(deps, run_id), base=paths.home_base(deps), max_bytes=64 * 1024 * 1024,
                                missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return {}, "invalid"
    return index_results(doc, plan, run_id)


def _report_main(deps, run_id, argv0):
    today, scan_state = _report_today(deps, run_id)
    docs, errors = load_documents()
    plan = fetch_targets(docs["sources"], docs["compromised"])
    results, fetch_state = read_fetch_record(deps, run_id, plan)
    scanned = scan(today)
    report = build_report(today, deps.local_tz, scanned, plan, results, fetch_state, docs["sources"],
                          docs["compromised"], docs["provenance"], asset_errors=sorted(set(errors) | set(scanned["asset_errors"])))
    data = dict(report["data"], scan_record=scan_state)
    env = output.envelope("refresh report", run_id, 0, reasons=report["reasons"], display=report["lines"],
                          next_=next_steps(argv0, run_id, "session end"), data=data)
    return output.emit(env)


def main(argv, deps=None, argv0=None):
    """B33 の scan と report（fetch は refresh_net）。argv は REST の語の並び"""
    deps = deps_mod.ensure(deps)
    verb = argv[1] if isinstance(argv, (list, tuple)) and len(argv) > 1 and argv[1] in ("scan", "report") else "scan"
    run_id = run_argument(argv, verb)
    require_refresh(deps, run_id)
    if verb == "scan":
        return _scan_main(deps, run_id, argv0)
    return _report_main(deps, run_id, argv0)
