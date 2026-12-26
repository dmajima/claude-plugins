"""照会結果の解釈。純粋関数だけを置き、ネットワークもファイルも使わない。

- OSV: querybatch の応答（ID と modified だけ・ページング）と vulns/{id} の記録（別名・取り下げ・CVSS のベクトル）
- 別名（CVE・GHSA・OSV の ID）の統合と、取り下げた記録の除外
- CISA KEV の JSON フィードと FIRST EPSS の API の応答（欠損と古い日付）
- 既知の侵害版の一覧（references/knowledge/compromised.json）との照合

応答は構造化された欄だけを、形と長さを確かめてから採る。自由文（summary・details）は採らない。
形の誤りは ParseError にし、呼び手は「照会できなかった」として扱う（「0 件」と区別する）。
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import datetime
import json
import re

from core import jsonio

ECOSYSTEM_PYPI = "PyPI"
ECOSYSTEM_NPM = "npm"
ECOSYSTEMS = (ECOSYSTEM_PYPI, ECOSYSTEM_NPM)

# 固定の照会先（宛先の名前）。計画（plan.json の intel.destinations）と事前承認（scope.json の intel_preapproval）もこの名前で持つ
DEST_OSV = "api.osv.dev"
DEST_KEV = "www.cisa.gov"
DEST_EPSS = "api.first.org"
DESTINATIONS = (DEST_OSV, DEST_KEV, DEST_EPSS)

# OSV の querybatch のページング: 1 クエリで 1,000 件、または全体で 3,000 件を超えると next_page_token が付く
OSV_PAGE_PER_QUERY = 1000
OSV_PAGE_PER_BATCH = 3000

# 古い日付の目安（本モジュールで決定）。超えたら値を使い、古いことを示す
EPSS_STALE_DAYS = 7
KEV_STALE_DAYS = 30
# 未来の日付の許容（時差の吸収）。超えたら不正として扱う
FUTURE_TOLERANCE_DAYS = 1

# 長さ・件数の上限
MAX_ALIASES = 64
MAX_SEVERITY = 8
MAX_CWE = 16
MAX_AFFECTED = 64
MAX_RANGES = 16
MAX_EVENTS = 64
MAX_FIXED_OUT = 16
MAX_PAGE_TOKEN = 4096
MAX_KEV_ENTRIES = 100000

ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{0,31}-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
CVE_RE = re.compile(r"CVE-([0-9]{4})-([0-9]{4,19})")
GHSA_RE = re.compile(r"GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}")
CWE_RE = re.compile(r"CWE-[0-9]{1,6}")
_CVSS3_RE = re.compile(r"CVSS:3\.[01](?:/[A-Za-z]{1,3}:[A-Za-z]{1,8}){1,40}")
_CVSS4_RE = re.compile(r"CVSS:4\.0(?:/[A-Za-z]{1,3}:[A-Za-z]{1,8}){1,60}")
_CVSS2_RE = re.compile(r"AV:[LANP]/AC:[HML]/Au:[MSN]/C:[NPC]/I:[NPC]/A:[NPC](?:/[A-Za-z]{1,3}:[A-Za-z]{1,8}){0,20}")
_PYPI_NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,198}[A-Za-z0-9])?")
_NPM_NAME_RE = re.compile(r"(?:@[A-Za-z0-9~][A-Za-z0-9._~-]{0,100}/)?[A-Za-z0-9~][A-Za-z0-9._~-]{0,213}")
_PKG_VERSION_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._+!-]{0,63}")
_AFFECTED_VERSION_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._+!:~-]{0,63}")
_ECOSYSTEM_RE = re.compile(r"[A-Za-z][A-Za-z0-9 ._:-]{0,63}")
_TS_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})")
_DATE_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_KEV_VERSION_RE = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
_MODEL_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}")
_PAGE_TOKEN_RE = re.compile(r"[\x21-\x7e]{1,%d}" % MAX_PAGE_TOKEN)
_SEVERITY_LABELS = {"CRITICAL": "critical", "HIGH": "high", "MODERATE": "medium", "MEDIUM": "medium", "LOW": "low"}
_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_RANGE_TYPES = ("ECOSYSTEM", "SEMVER")


class ParseError(ValueError):
    """応答の形が想定と違う（不正な JSON・欠けた欄・上限の超過など）。呼び手は照会の失敗として扱う。"""

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


# ---------------------------------------------------------------- 共通


def _reject_constant(name):
    raise ValueError("非数値の定数: " + name)


def load_json(body, max_bytes=None):
    """応答の本文（bytes）を JSON として読む。UTF-8 だけ（先頭の BOM は許す）。NaN・Infinity と、桁数の多すぎる整数
    （core/jsonio.MAX_INT_DIGITS。Python の版によらない）は受け付けない。"""
    if not isinstance(body, (bytes, bytearray)):
        raise ParseError("not_bytes")
    if max_bytes is not None and len(body) > max_bytes:
        raise ParseError("too_large")
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        raise ParseError("encoding")
    if text.startswith("\ufeff"):
        text = text[1:]
    try:
        return json.loads(text, parse_constant=_reject_constant, parse_int=jsonio.parse_int)
    except (ValueError, RecursionError):
        raise ParseError("invalid_json")


def canonical_bytes(obj):
    """正規化 JSON（core/jsonio.canonical と同じ規則）の UTF-8。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def parse_timestamp(text):
    """RFC 3339 の時刻（Z か ±hh:mm）を UTC の aware datetime にする。形が違えば None。"""
    if not isinstance(text, str) or len(text) > 40:
        return None
    m = _TS_RE.fullmatch(text)
    if m is None:
        return None
    year, month, day, hour, minute, second, frac, zone = m.groups()
    try:
        micro = int((frac or "0").ljust(6, "0")[:6])
        value = datetime.datetime(int(year), int(month), int(day), int(hour), int(minute), int(second),
                                  micro, tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    if zone != "Z":
        offset = datetime.timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6]))
        value = value - offset if zone[0] == "+" else value + offset
    return value


def format_timestamp(value):
    """UTC の `YYYY-MM-DDTHH:MM:SS.sssZ`。"""
    value = value.astimezone(datetime.timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (value.microsecond // 1000)


def _normalize_ts(text):
    value = parse_timestamp(text)
    return None if value is None else format_timestamp(value)


def parse_date(text):
    """`YYYY-MM-DD` か、日付で始まる RFC 3339 の時刻を datetime.date にする。形が違えば None。"""
    if not isinstance(text, str):
        return None
    if len(text) > 10:
        value = parse_timestamp(text)
        return None if value is None else value.date()
    m = _DATE_RE.fullmatch(text)
    if m is None:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def is_id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def is_cve(value):
    return isinstance(value, str) and CVE_RE.fullmatch(value) is not None


def pypi_normalize(name):
    """PEP 503 の正規化（小文字にし、`-`・`_`・`.` の連続を `-` 1 つにする）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def valid_package(ecosystem, name, version):
    """送ってよい形の (エコシステム・名前・版) か。lockfile と intel_net の両方で同じ規則を使う。"""
    if not isinstance(name, str) or not isinstance(version, str):
        return False
    if _PKG_VERSION_RE.fullmatch(version) is None:
        return False
    if ecosystem == ECOSYSTEM_PYPI:
        return _PYPI_NAME_RE.fullmatch(name) is not None and name == pypi_normalize(name)
    if ecosystem == ECOSYSTEM_NPM:
        return _NPM_NAME_RE.fullmatch(name) is not None
    return False


def valid_pypi_name(name):
    return isinstance(name, str) and _PYPI_NAME_RE.fullmatch(name) is not None


def valid_npm_name(name):
    return isinstance(name, str) and _NPM_NAME_RE.fullmatch(name) is not None


def valid_version(version):
    return isinstance(version, str) and _PKG_VERSION_RE.fullmatch(version) is not None


def dep_key(dep):
    """依存の鍵（キャッシュと照合に使う）。"""
    return "\x00".join((dep["ecosystem"], dep["name"], dep["version"]))


def id_sort_key(value):
    """ID の並び順: CVE（年・番号の数値順）→ GHSA → ほか（文字列順）。"""
    m = CVE_RE.fullmatch(value)
    if m is not None:
        return (0, int(m.group(1)), int(m.group(2)), value)
    if GHSA_RE.fullmatch(value) is not None:
        return (1, 0, 0, value)
    return (2, 0, 0, value)


def _id_list(raw, exclude=None):
    """ID の配列から形の正しいものだけを、重複を除いて上限まで採る。"""
    out = []
    if not isinstance(raw, list):
        return out
    seen = set()
    for item in raw:
        if not is_id(item) or item == exclude or item in seen:
            continue
        seen.add(item)
        out.append(item)
        if len(out) >= MAX_ALIASES:
            break
    return out


# ---------------------------------------------------------------- OSV querybatch


def _parse_query_result(raw):
    """querybatch の results の 1 件。形が違えば None（その照会だけ失敗とする）。"""
    if not isinstance(raw, dict):
        return None
    vulns_raw = raw.get("vulns", [])
    if vulns_raw is None:
        vulns_raw = []
    if not isinstance(vulns_raw, list):
        return None
    vulns = []
    for item in vulns_raw:
        if not isinstance(item, dict) or not is_id(item.get("id")):
            return None
        modified = item.get("modified")
        if modified is not None:
            modified = _normalize_ts(modified)
            if modified is None:
                return None
        vulns.append({"id": item["id"], "modified": modified})
    token = raw.get("next_page_token")
    if token in (None, ""):
        token = None
    elif not isinstance(token, str) or _PAGE_TOKEN_RE.fullmatch(token) is None:
        return None
    return {"vulns": vulns, "next_page_token": token}


def parse_querybatch(body, count, max_bytes=None):
    """querybatch の応答を読む。戻り値は長さ count の list で、各要素は {"vulns", "next_page_token"} か、
    その照会の形が違うときは None。全体の形が違えば ParseError。"""
    doc = load_json(body, max_bytes)
    if not isinstance(doc, dict) or not isinstance(doc.get("results"), list):
        raise ParseError("shape")
    results = doc["results"]
    if len(results) != count:
        raise ParseError("result_count")
    return [_parse_query_result(item) for item in results]


class QueryCollector:
    """querybatch のページを集める（純粋）。pending() が次に送る (番号, page_token) の列を返す。

    次のページの取得に失敗した照会と、max_pages までに終わらなかった照会は、それまでのページの結果を捨てて失敗にする
    （途中までの結果を完全として扱わない）。
    """

    def __init__(self, count, max_pages):
        self._count = count
        self._ids = [dict() for _ in range(count)]
        self._token = [None] * count
        self._failed = [False] * count
        self._started = False
        self.pages = 0
        self.max_pages = max_pages

    def pending(self):
        if not self._started:
            return [(index, None) for index in range(self._count)]
        return [(index, token) for index, token in enumerate(self._token)
                if token is not None and not self._failed[index]]

    def add_page(self, sent, results):
        if len(sent) != len(results):
            raise ValueError("sent と results の長さが違う")
        self._started = True
        self.pages += 1
        for (index, _sent_token), result in zip(sent, results):
            if result is None:
                self._fail_one(index)
                continue
            ids = self._ids[index]
            for vuln in result["vulns"]:
                if vuln["id"] not in ids or (vuln["modified"] or "") > (ids[vuln["id"]] or ""):
                    ids[vuln["id"]] = vuln["modified"]
            # 全体の上限で処理されなかった照会は、同じ位置の token が返ることがある。繰り返しは max_pages で止める
            self._token[index] = result["next_page_token"]
        if self.pages >= self.max_pages:
            for index, token in enumerate(self._token):
                if token is not None:
                    self._fail_one(index)

    def fail(self, sent):
        self._started = True
        for index, _token in sent:
            self._fail_one(index)

    def _fail_one(self, index):
        self._failed[index] = True
        self._token[index] = None

    def result(self, index):
        """集め終えた照会は [{"id", "modified"}]（ID の順）、失敗・未完了は None。"""
        if not self._started or self._failed[index] or self._token[index] is not None:
            return None
        ids = self._ids[index]
        return [{"id": key, "modified": ids[key]} for key in sorted(ids, key=id_sort_key)]


# ---------------------------------------------------------------- OSV の記録


def _vector_ok(kind, vector):
    if not isinstance(vector, str) or len(vector) > 256:
        return False
    if kind == "CVSS_V3":
        return _CVSS3_RE.fullmatch(vector) is not None
    if kind == "CVSS_V4":
        return _CVSS4_RE.fullmatch(vector) is not None
    if kind == "CVSS_V2":
        return _CVSS2_RE.fullmatch(vector) is not None
    return False


def cvss_version(vector):
    if vector.startswith("CVSS:"):
        return vector[5:8]
    return "2.0"


def _severity_list(raw):
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        score = item.get("score")
        if _vector_ok(kind, score) and {"type": kind, "score": score} not in out:
            out.append({"type": kind, "score": score})
        if len(out) >= MAX_SEVERITY:
            break
    return out


def _database_specific(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    label = raw.get("severity")
    if isinstance(label, str) and label.upper() in _SEVERITY_LABELS:
        out["severity"] = label.upper()
    cwes = []
    if isinstance(raw.get("cwe_ids"), list):
        for cwe in raw["cwe_ids"]:
            if isinstance(cwe, str) and CWE_RE.fullmatch(cwe) and cwe not in cwes:
                cwes.append(cwe)
            if len(cwes) >= MAX_CWE:
                break
    if cwes:
        out["cwe_ids"] = cwes
    return out


def _affected_list(raw):
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw[:MAX_AFFECTED]:
        if not isinstance(item, dict) or not isinstance(item.get("package"), dict):
            continue
        ecosystem = item["package"].get("ecosystem")
        name = item["package"].get("name")
        if not isinstance(ecosystem, str) or _ECOSYSTEM_RE.fullmatch(ecosystem) is None:
            continue
        if not isinstance(name, str) or not 0 < len(name) <= 214 or any(ord(ch) < 0x21 for ch in name):
            continue
        ranges = []
        raw_ranges = item.get("ranges") if isinstance(item.get("ranges"), list) else []
        for rng in raw_ranges[:MAX_RANGES]:
            if not isinstance(rng, dict) or rng.get("type") not in _RANGE_TYPES or not isinstance(rng.get("events"), list):
                continue
            events = []
            for event in rng["events"][:MAX_EVENTS]:
                if not isinstance(event, dict):
                    continue
                for key in ("fixed", "last_affected"):
                    value = event.get(key)
                    if isinstance(value, str) and _AFFECTED_VERSION_RE.fullmatch(value):
                        events.append({key: value})
            if events:
                ranges.append({"type": rng["type"], "events": events})
        entry = {"package": {"ecosystem": ecosystem, "name": name}, "ranges": ranges}
        severity = _severity_list(item.get("severity"))
        if severity:
            entry["severity"] = severity
        out.append(entry)
    return out


def sanitize_vuln(doc, expected_id):
    """OSV の記録から構造化された欄だけを、形を確かめて写す（自由文は写さない）。
    出力も同じ形なので、キャッシュの読み直しにも同じ関数を使う。ID が要求と違えば ParseError。"""
    if not isinstance(doc, dict):
        raise ParseError("shape")
    vid = doc.get("id")
    if not is_id(vid) or vid != expected_id:
        raise ParseError("id_mismatch")
    out = {"id": vid, "aliases": _id_list(doc.get("aliases"), exclude=vid)}
    # 取り下げの印は、形の正しい時刻があるときだけ認める（不正な値で指摘を隠さない側）
    withdrawn = _normalize_ts(doc.get("withdrawn")) if doc.get("withdrawn") is not None else None
    out["withdrawn"] = withdrawn
    out["modified"] = _normalize_ts(doc.get("modified")) if doc.get("modified") is not None else None
    out["published"] = _normalize_ts(doc.get("published")) if doc.get("published") is not None else None
    out["severity"] = _severity_list(doc.get("severity"))
    out["database_specific"] = _database_specific(doc.get("database_specific"))
    out["affected"] = _affected_list(doc.get("affected"))
    return out


def parse_vuln(body, expected_id, max_bytes=None):
    """GET /v1/vulns/{id} の応答を読む。"""
    return sanitize_vuln(load_json(body, max_bytes), expected_id)


def _same_package(affected_package, ecosystem, name):
    if affected_package.get("ecosystem") != ecosystem:
        return False
    other = affected_package.get("name", "")
    if ecosystem == ECOSYSTEM_PYPI:
        return pypi_normalize(other) == pypi_normalize(name)
    return other == name


def _fixed_for(record, ecosystem, name):
    fixed = []
    for entry in record.get("affected", []):
        if not _same_package(entry["package"], ecosystem, name):
            continue
        for rng in entry.get("ranges", []):
            for event in rng["events"]:
                value = event.get("fixed")
                if value is not None and value not in fixed:
                    fixed.append(value)
    return fixed


def _cvss_for(record, ecosystem, name):
    items = list(record.get("severity", []))
    for entry in record.get("affected", []):
        if _same_package(entry["package"], ecosystem, name):
            items.extend(entry.get("severity", []))
    return items


def stub_advisory(vid):
    """記録の詳細を取得できなかった ID（ID だけを示し、判定不能として扱う）。"""
    return {
        "advisory_id": vid, "aliases": [], "record_ids": [vid], "detail_status": "unavailable",
        "cvss": [], "severity_label": None, "cwe_ids": [], "fixed_versions": [],
        "modified": None, "published": None,
    }


def _merge_group(group, ecosystem, name):
    names = set()
    for record in group:
        names.add(record["id"])
        names.update(record["aliases"])
    ordered = sorted(names, key=id_sort_key)
    primary = ordered[0]
    group = sorted(group, key=lambda rec: id_sort_key(rec["id"]))
    cvss = []
    seen_vectors = set()
    label = None
    cwes = []
    fixed = []
    modified = None
    published = None
    for record in group:
        for sev in _cvss_for(record, ecosystem, name):
            if sev["score"] in seen_vectors:
                continue
            seen_vectors.add(sev["score"])
            cvss.append({"version": cvss_version(sev["score"]), "vector": sev["score"], "score": None,
                         "source": record["id"]})
        raw_label = record.get("database_specific", {}).get("severity")
        if raw_label is not None:
            level = _SEVERITY_LABELS[raw_label]
            if label is None or _SEVERITY_RANK[level] < _SEVERITY_RANK[label["level"]]:
                label = {"level": level, "source": record["id"]}
        for cwe in record.get("database_specific", {}).get("cwe_ids", []):
            if cwe not in cwes:
                cwes.append(cwe)
        for value in _fixed_for(record, ecosystem, name):
            if value not in fixed:
                fixed.append(value)
        if record["modified"] is not None and (modified is None or record["modified"] > modified):
            modified = record["modified"]
        if record["published"] is not None and (published is None or record["published"] < published):
            published = record["published"]
    return {
        "advisory_id": primary,
        "aliases": ordered[1:],
        "record_ids": [record["id"] for record in group],
        "detail_status": "ok",
        "cvss": cvss,
        "severity_label": label,
        "cwe_ids": sorted(cwes)[:MAX_CWE],
        "fixed_versions": fixed[:MAX_FIXED_OUT],
        "modified": modified,
        "published": published,
    }


def merge_advisories(records, ecosystem, name, unavailable=()):
    """1 つの依存に当たった OSV の記録（sanitize_vuln の出力）を別名でまとめる。

    取り下げた記録は統合の前に除き、その ID を withdrawn_ids に返す。詳細を取得できなかった ID は、
    ほかの記録の別名に含まれていなければ stub_advisory で残す（消さない）。
    戻り値: (advisories, withdrawn_ids)。advisories は代表 ID の順。"""
    active = [rec for rec in records if rec["withdrawn"] is None]
    withdrawn_ids = sorted({rec["id"] for rec in records if rec["withdrawn"] is not None}, key=id_sort_key)
    parent = {}

    def find(key):
        parent.setdefault(key, key)
        root = key
        while parent[root] != root:
            root = parent[root]
        while parent[key] != root:
            parent[key], key = root, parent[key]
        return root

    def union(first, second):
        a, b = find(first), find(second)
        if a != b:
            if id_sort_key(a) <= id_sort_key(b):
                parent[b] = a
            else:
                parent[a] = b

    for record in active:
        find(record["id"])
        for alias in record["aliases"]:
            union(record["id"], alias)
    groups = {}
    for record in active:
        groups.setdefault(find(record["id"]), []).append(record)
    advisories = [_merge_group(group, ecosystem, name) for group in groups.values()]
    known = set()
    for adv in advisories:
        names = {adv["advisory_id"]} | set(adv["aliases"])
        if names & set(unavailable) and not any(is_cve(vid) for vid in names):
            adv["detail_status"] = "partial"  # まとめた記録に詳細を取得できなかったものがあり、CVE があるかも分からない
        known.update(names)
    known.update(withdrawn_ids)
    for vid in sorted(set(unavailable), key=id_sort_key):
        if vid not in known:
            advisories.append(stub_advisory(vid))
            known.add(vid)
    advisories.sort(key=lambda adv: id_sort_key(adv["advisory_id"]))
    return advisories, withdrawn_ids


# ---------------------------------------------------------------- CISA KEV


def sanitize_kev(doc, today):
    """KEV の JSON フィードから照合に使う欄だけを写す。件数の不一致・形の誤り・未来の日付は ParseError
    （一部が欠けたフィードで「未掲載」と読ませない）。出力も同じ形で、キャッシュの読み直しに使う。"""
    if not isinstance(doc, dict) or not isinstance(doc.get("vulnerabilities"), list):
        raise ParseError("shape")
    vulns = doc["vulnerabilities"]
    if len(vulns) > MAX_KEV_ENTRIES:
        raise ParseError("too_many")
    count = doc.get("count")
    if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count != len(vulns)):
        raise ParseError("count_mismatch")
    released = parse_date(doc.get("dateReleased"))
    if released is not None and (released - today).days > FUTURE_TOLERANCE_DAYS:
        raise ParseError("future_date")
    version = doc.get("catalogVersion")
    out_vulns = []
    seen = set()
    for item in vulns:
        if not isinstance(item, dict) or not is_cve(item.get("cveID")):
            raise ParseError("entry")
        cve = item["cveID"]
        if cve in seen:
            continue
        seen.add(cve)
        added = parse_date(item.get("dateAdded"))
        due = parse_date(item.get("dueDate"))
        ransomware = item.get("knownRansomwareCampaignUse")
        out_vulns.append({
            "cveID": cve,
            "dateAdded": None if added is None else added.isoformat(),
            "dueDate": None if due is None else due.isoformat(),
            "knownRansomwareCampaignUse": ransomware if ransomware in ("Known", "Unknown") else None,
        })
    return {
        "catalogVersion": version if isinstance(version, str) and _KEV_VERSION_RE.fullmatch(version) else None,
        "dateReleased": None if released is None else released.isoformat(),
        "count": len(out_vulns),
        "vulnerabilities": out_vulns,
    }


def parse_kev(body, today, max_bytes=None):
    return sanitize_kev(load_json(body, max_bytes), today)


def kev_index(kev_doc):
    return {item["cveID"]: item for item in kev_doc["vulnerabilities"]}


def kev_age(kev_doc, today):
    """KEV の版の日付からの経過日数と、古いか。日付が無ければ古いとする（新しさを確かめられない）。"""
    released = parse_date(kev_doc.get("dateReleased"))
    if released is None:
        return None, True
    age = (today - released).days
    return age, age > KEV_STALE_DAYS


# ---------------------------------------------------------------- FIRST EPSS


def _epss_value(raw):
    if isinstance(raw, bool):
        return None
    try:
        if isinstance(raw, (int, float)):
            value = float(raw)
        elif isinstance(raw, str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,12})?(?:[eE]-?[0-9]{1,3})?", raw):
            value = float(raw)
        else:
            return None
    except OverflowError:
        # 309 桁以上の整数は float にできない（値の不正。呼び手は ParseError の epss_value にする）
        return None
    if not 0.0 <= value <= 1.0:
        return None
    return value


def sanitize_epss_entry(entry, cve, today):
    """EPSS の 1 件（キャッシュの形）を確かめる。status は ok（値あり）か missing（EPSS に値が無い）。"""
    if not isinstance(entry, dict) or entry.get("cve") != cve or not is_cve(cve):
        raise ParseError("epss_entry")
    if entry.get("status") == "missing":
        return {"cve": cve, "status": "missing"}
    if entry.get("status") != "ok":
        raise ParseError("epss_entry")
    score = _epss_value(entry.get("epss"))
    percentile = _epss_value(entry.get("percentile"))
    day = parse_date(entry.get("date"))
    if score is None or percentile is None or day is None:
        raise ParseError("epss_value")
    if (day - today).days > FUTURE_TOLERANCE_DAYS:
        raise ParseError("future_date")
    model = entry.get("model_version")
    if not (isinstance(model, str) and _MODEL_VERSION_RE.fullmatch(model)):
        model = None
    return {"cve": cve, "status": "ok", "epss": score, "percentile": percentile,
            "date": day.isoformat(), "model_version": model}


def parse_epss(body, requested, today, max_bytes=None):
    """EPSS の API の応答を読む。戻り値は requested の各 CVE について
    {"status": "ok", ...} / {"status": "missing"}（応答が完全で、その CVE の行が無い）/
    {"status": "unknown", "detail": ...}（応答が不完全・その行の値が不正）。全体の形が違えば ParseError。"""
    doc = load_json(body, max_bytes)
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), list):
        raise ParseError("shape")
    code = doc.get("status-code")
    if code is not None and code != 200:
        raise ParseError("status")
    data = doc["data"]
    total = doc.get("total")
    offset = doc.get("offset", 0)
    complete = True
    if isinstance(total, int) and not isinstance(total, bool):
        start = offset if isinstance(offset, int) and not isinstance(offset, bool) else 0
        if start != 0 or total > len(data):
            complete = False
    top_model = doc.get("model_version")
    wanted = set(requested)
    out = {}
    for row in data:
        if not isinstance(row, dict) or not is_cve(row.get("cve")):
            raise ParseError("row")
        cve = row["cve"]
        if cve not in wanted or cve in out:
            continue
        entry = {"cve": cve, "status": "ok", "epss": row.get("epss"), "percentile": row.get("percentile"),
                 "date": row.get("date"), "model_version": row.get("model_version", top_model)}
        try:
            out[cve] = sanitize_epss_entry(entry, cve, today)
        except ParseError as exc:
            out[cve] = {"cve": cve, "status": "unknown", "detail": exc.detail}
    for cve in requested:
        if cve not in out:
            out[cve] = {"cve": cve, "status": "missing"} if complete else {"cve": cve, "status": "unknown",
                                                                           "detail": "incomplete"}
    return out


def epss_age(entry, today):
    day = parse_date(entry.get("date"))
    if day is None:
        return None, True
    age = (today - day).days
    return age, age > EPSS_STALE_DAYS


# ---------------------------------------------------------------- 悪用の情報の付与


def advisory_cves(advisory):
    names = [advisory["advisory_id"]] + list(advisory["aliases"])
    return sorted({name for name in names if is_cve(name)}, key=id_sort_key)


def annotate_exploitation(advisory, kev, epss, today):
    """勧告に KEV と EPSS の状態を付ける。

    kev: None（フィードを取得できなかった）か {"doc", "index", "fetched_at", "freshness"}
    epss: CVE → parse_epss の 1 件（無い CVE は unknown として扱う）か None
    KEV を確かめられなかった勧告は kev_status=unknown（「未掲載」と読ませない）、CVE の無い勧告は not_applicable。詳細を取れなかった勧告（一部だけの
    ときを含む）は、CVE があるかも分からないので、KEV は unknown にする（重大度に効くので、「対象でない」と読ませない）。"""
    out = dict(advisory)
    cves = advisory_cves(advisory)
    out["cves"] = cves
    if not cves:
        kev_status = "not_applicable" if advisory.get("detail_status") == "ok" else "unknown"
        out.update({"kev_status": kev_status, "kev": None, "epss_status": "not_applicable", "epss": None})
        return out
    if kev is None:
        out["kev_status"] = "unknown"
        out["kev"] = None
    else:
        listed = [kev["index"][cve] for cve in cves if cve in kev["index"]]
        if listed:
            item = listed[0]
            age, stale = kev_age(kev["doc"], today)
            out["kev_status"] = "listed"
            out["kev"] = {
                "cve": item["cveID"], "date_added": item["dateAdded"], "due_date": item["dueDate"],
                "ransomware": item["knownRansomwareCampaignUse"], "catalog_version": kev["doc"]["catalogVersion"],
                "date_released": kev["doc"]["dateReleased"], "age_days": age, "stale": stale,
                "fetched_at": kev["fetched_at"], "freshness": kev["freshness"],
            }
        else:
            out["kev_status"] = "not_listed"
            out["kev"] = None
    best = None
    unknown = False
    for cve in cves:
        entry = (epss or {}).get(cve)
        if entry is None or entry["status"] == "unknown":
            unknown = True
            continue
        if entry["status"] == "ok" and (best is None or entry["epss"] > best["epss"]):
            best = entry
    if best is not None:
        age, stale = epss_age(best, today)
        out["epss_status"] = "ok"
        out["epss"] = {
            "cve": best["cve"], "score": best["epss"], "percentile": best["percentile"], "date": best["date"],
            "model_version": best["model_version"], "age_days": age, "stale": stale,
            "fetched_at": best.get("fetched_at"), "freshness": best.get("freshness"),
        }
    else:
        out["epss_status"] = "unknown" if unknown else "missing"
        out["epss"] = None
    return out


def exploitation_sort_key(advisory):
    """並び順（KEV → EPSS → 重大度）。判定不能は同じ段の後ろに置く。"""
    kev_rank = {"listed": 0, "unknown": 1, "not_listed": 2, "not_applicable": 2}.get(advisory.get("kev_status"), 1)
    epss = advisory.get("epss") or {}
    score = epss.get("score")
    label = advisory.get("severity_label") or {}
    return (kev_rank, -(score if score is not None else -1.0), _SEVERITY_RANK.get(label.get("level"), 4),
            id_sort_key(advisory["advisory_id"]))


# ---------------------------------------------------------------- 既知の侵害版


_COMPROMISED_ECOSYSTEMS = {"pypi": ECOSYSTEM_PYPI, "npm": ECOSYSTEM_NPM}


def compromised_entries(doc):
    """references/knowledge/compromised.json から機械的な照合に使う項目を取り出す。
    items[] の形（ecosystem・name・versions・advisory）と、entries[] の形
    （ ecosystem・package・compromised_versions・identifiers・matching.enabled）の両方を読む。"""
    if not isinstance(doc, dict):
        return []
    rows = doc.get("entries") if isinstance(doc.get("entries"), list) else doc.get("items")
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        matching = row.get("matching")
        if isinstance(matching, dict) and matching.get("enabled") is not True:
            continue
        name = row["package"] if "package" in row else row.get("name")
        versions = row["compromised_versions"] if "compromised_versions" in row else row.get("versions")
        ids = []
        identifiers = row.get("identifiers")
        if isinstance(identifiers, dict):
            for values in identifiers.values():
                if isinstance(values, list):
                    ids.extend(value for value in values if is_id(value))
        if is_id(row.get("advisory")):
            ids.append(row["advisory"])
        eco_raw = row.get("ecosystem")
        ecosystem = _COMPROMISED_ECOSYSTEMS.get(eco_raw.lower()) if isinstance(eco_raw, str) else None
        out.append({
            "entry_id": row.get("id") if isinstance(row.get("id"), str) else None,
            "ecosystem": ecosystem,
            "name": name if isinstance(name, str) else None,
            "versions": [v for v in versions if isinstance(v, str)] if isinstance(versions, list) else [],
            "ids": sorted(set(ids), key=id_sort_key),
        })
    return out


def match_compromised_deps(entries, deps):
    """依存（ecosystem・name・version を持つ辞書）のうち、侵害版の一覧の名前と版に完全一致するもの。"""
    table = {}
    for entry in entries:
        if entry["ecosystem"] is None or entry["name"] is None:
            continue
        name = pypi_normalize(entry["name"]) if entry["ecosystem"] == ECOSYSTEM_PYPI else entry["name"]
        for version in entry["versions"]:
            table.setdefault((entry["ecosystem"], name, version), []).append(entry["entry_id"])
    out = []
    for dep in deps:
        name = dep.get("name")
        version = dep.get("version")
        ecosystem = dep.get("ecosystem")
        if not isinstance(name, str) or not isinstance(version, str):
            continue
        key_name = pypi_normalize(name) if ecosystem == ECOSYSTEM_PYPI else name
        for entry_id in table.get((ecosystem, key_name, version), []):
            out.append({"entry_id": entry_id, "ecosystem": ecosystem, "name": name, "version": version,
                        "path": dep.get("path"), "line": dep.get("line")})
    return out


def match_compromised_ids(entries, names):
    """照会の結果の ID（別名を含む）が侵害版の一覧の識別子に当たる項目の ID〔compromised.json の osv_result の規則〕。"""
    wanted = set(names)
    return sorted({entry["entry_id"] for entry in entries if entry["entry_id"] and wanted & set(entry["ids"])})
