# 報告書に入れる外部の資料へのリンク
# - URL は、ここの決まった形（https の公開ページ）か、知識資産（standards.json・viewpoints.json・sources.json）の URL だけを使う。
#   台帳の値（勧告の ID・CVE・パッケージの名前と版・CVSS のベクトル）は、形の合うものだけを当てはめ、合わなければリンクを付けずに
#   文だけを出す（対象の lockfile や照会の応答の文字列を、そのまま URL にしない）
# - API の URL（知識資産の出典の記録）は、人が読むページの URL に置き換える
# - ここは文字列を組み立てるだけで、通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re
from urllib.parse import quote

from core import BBError, knowledge
from report.parts import AID_CVSS, Links

_GHSA = r"GHSA(?:-[0-9a-z]{4}){3}"
_CVE = r"CVE-[0-9]{4}-[0-9]{4,19}"
_OSV = r"[A-Z][A-Z0-9]{1,15}-[0-9]{4}-[A-Za-z0-9-]{1,64}"  # PYSEC-・MAL-・GO-・RUSTSEC- など（年を含む形）
_CVSS = re.compile(r"CVSS:(3\.0|3\.1|4\.0)(?:/[A-Z][A-Za-z]{0,2}:[A-Z][a-z]{0,5}){4,40}")
_VERSION = r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}"
_PACKAGES = {
    "pypi": (r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9])?", "https://pypi.org/project/%s/%s/"),
    "npm": (r"(?:@[a-z0-9~-][a-z0-9._~-]{0,100}/)?[A-Za-z0-9~-][A-Za-z0-9._~-]{0,126}", "https://www.npmjs.com/package/%s/v/%s"),
    "nuget": (r"[A-Za-z0-9_](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9_])?", "https://www.nuget.org/packages/%s/%s"),
}
KEV_PAGE = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
EPSS_PAGE = "https://www.first.org/epss/"
# API の URL → 人が読むページ（前から順に当てる）
_READABLE = (
    (re.compile(r"https://api\.github\.com/repos/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)/security-advisories/(%s)" % _GHSA), r"https://github.com/\1/\2/security/advisories/\3"),
    (re.compile(r"https://api\.osv\.dev/v1/vulns/([A-Za-z0-9-]+)"), r"https://osv.dev/vulnerability/\1"),
    (re.compile(r"https://api\.osv\.dev/.*"), "https://osv.dev/"),
    (re.compile(r"https://services\.nvd\.nist\.gov/.*"), "https://nvd.nist.gov/"),
    (re.compile(r"https://www\.cisa\.gov/sites/default/files/feeds/known_exploited_vulnerabilities\.json"), KEV_PAGE),
    (re.compile(r"https://api\.first\.org/data/v1/epss"), EPSS_PAGE),
)


def readable(url):
    """知識資産の出典の URL を、人が読むページの URL にする（API でなければそのまま）"""
    for pattern, replacement in _READABLE:
        if pattern.fullmatch(url):
            return pattern.sub(replacement, url)
    return url


def advisory_url(advisory_id):
    """勧告か CVE の ID のページ（形の合わない ID と、プラグインの一覧の項目の ID は None）"""
    if not isinstance(advisory_id, str):
        return None
    if re.fullmatch(_GHSA, advisory_id):
        return "https://github.com/advisories/" + advisory_id
    if re.fullmatch(_CVE, advisory_id):
        return "https://nvd.nist.gov/vuln/detail/" + advisory_id
    if re.fullmatch(_OSV, advisory_id) and not advisory_id.startswith("CVE-"):
        return "https://osv.dev/vulnerability/" + advisory_id
    return None


COMPROMISED_ENTRY = "本プラグインの侵害版の一覧の %s"


def advisory_links(source, reported=()):
    """勧告と別名（CVE など）へのリンク。reported は、指摘の ID が本プラグインの侵害版の一覧の項目のときの、その項目がもとにした勧告の ID。一覧の番号は、
    読み手が出どころを確かめられないので、勧告の後ろに、一覧の番号と分かる形で置く"""
    ids = []
    for value in [source.get("advisory_id")] + list(source.get("aliases") or []) + list(reported):
        if isinstance(value, str) and value and value not in ids:
            ids.append(value)
    if not ids:
        return Links("勧告", (("記録なし", None),))
    listed = [value for value in ids if value.startswith(knowledge.COMPROMISED_PREFIX)]
    found = [(value, advisory_url(value)) for value in ids if value not in listed]
    return Links("勧告", tuple(found + [(COMPROMISED_ENTRY % value, None) for value in listed]))


def cvss_links(item, text):
    """CVSS の値（照会元の値の文）と、FIRST の計算機で同じベクトルを開くリンク"""
    label = "CVSS（照会元の値・FIRST の仕様・未検算）"
    match = _CVSS.fullmatch(item.get("vector") or "")
    if match is None:
        return Links(label, ((text, None),))
    return Links(label, ((text, None), (AID_CVSS, "https://www.first.org/cvss/calculator/%s#%s" % (match.group(1), match.group(0)))))


def kev_url(source):
    """KEV の一覧で、その CVE を探すページ（CVE の無い勧告は一覧のページ）"""
    for value in [source.get("advisory_id")] + list(source.get("aliases") or []):
        if isinstance(value, str) and re.fullmatch(_CVE, value):
            return "%s?search_api_fulltext=%s" % (KEV_PAGE, value)
    return KEV_PAGE


def package_url(package):
    """公開のレジストリのパッケージの版のページ（知らないエコシステム・形の合わない名前と版は None）"""
    if not isinstance(package, dict):
        return None
    entry = _PACKAGES.get(str(package.get("ecosystem")).lower())
    name, version = package.get("name"), package.get("version")
    if entry is None or not isinstance(name, str) or not isinstance(version, str):
        return None
    if not re.fullmatch(entry[0], name) or not re.fullmatch(_VERSION, version):
        return None
    return entry[1] % (quote(name, safe="@/"), quote(version, safe=""))


def package_links(group):
    """依存の指摘（親）の、使っている版のレジストリのページ（公開のレジストリの形に合う版だけ。無ければ None）"""
    items = []
    for view in group.views:
        package = view["finding"]["location"].get("package")
        url = package_url(package)
        item = ("%s %s" % (package["name"], package["version"]), url) if url else None
        if item and item not in items:
            items.append(item)
    return Links("パッケージ", tuple(items)) if items else None


def standard_links(ids):
    """基準の ID（CWE・OWASP・ASVS）と、名前・原典のページ [(表示, URL か None)]"""
    try:
        table = dict((item.get("id"), item) for item in knowledge.items("standards"))
    except BBError:
        table = {}
    out = []
    for value in ids:
        item = table.get(value) or {}
        url = item.get("url")
        name = item.get("name_ja") or item.get("name_en")
        shown = "%s %s" % (value, name) if name else value
        out.append((shown, url if isinstance(url, str) and url.startswith("https://") else None))
    return out
