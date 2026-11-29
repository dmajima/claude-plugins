"""点検の取得（B33 `refresh fetch`）。点検の唯一の送信路。

根拠: 仕様書 5.3、SC-23、付録 B の 9.6 (1)、付録 C の AC-28・AC-56、INV-38・INV-39、LD-04、取り決めの 2.3・3.2 の B33。

- 宛先は refresh_scan.fetch_targets の許可リスト（資産の固定の URL）と、そのホストの robots.txt だけ。GET だけ。
  認証の情報・Cookie を送らない（認証が要るページは取得しない）。リダイレクトを追わない（別のドメインへは「要確認」、
  同じドメインへは移転として点検不能）
- robots.txt はホストごとに 1 回取得する（RFC 9309）。拒否されたページは取得しない。robots.txt を確かめられない
  （5xx・429・時間切れ・リダイレクト・大きすぎる・規則が多すぎる）ときは全体を拒否とみなして取得しない。
  4xx（429 を除く）は制限なしとみなす
- 上限: 1 要求の待ち 10 秒・1 実行の時間・要求の件数（robots.txt を含む総ページ数）・応答の大きさ・総量・応答の中の件数。
  同じホストへの要求は間隔を空ける（月 1 回・低負荷）
- 証明書を検証する（TLS 1.2 以上）。名前解決の結果がすべて公開のアドレスのときだけ、そのアドレスに接続する
- DOCTYPE と ENTITY を含む XML は解析せずに拒否する
- 本文はデータとして扱い、保存も転載もしない。取り出すのは版・日付・件数・形を確かめた ID だけ（本文の自由文を残さない）
- User-Agent はプラグイン名・版・リポジトリの URL だけ（利用者の連絡先などの個人の情報を入れない）
- 送信の実体は Deps.http_fetch（既定は default_http_fetch）。試験は差し替えて、実際の通信をしない〔7.2〕
- Cowork（state.json の surface の面が cowork か基点が work。基点は起動した venv の場所〔paths.base_kind〕でも見る）で取得に
  失敗した対象があれば、表示に外向きの許可先の案内の 1 行を足す（12-desktop-cowork-design の 3.7・LD-119 の (2)。届かなければ
  未照合のままで、取得の扱いは変えない）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import http.client
import ipaddress
import re
import socket
import ssl
import time
import urllib.parse
import xml.etree.ElementTree as ElementTree
from collections import Counter
from datetime import datetime, timedelta, timezone

from core import jsonio, output, paths, safe_io, schema, surface
from core import deps as deps_mod
from refresh import refresh_scan

PRODUCT = "bug-bounty-plugin-refresh"
REPOSITORY_URL = "https://github.com/dmajima/claude-plugins"
# robots.txt の user-agent の照合に使う製品名（大文字と小文字を区別しない）
ROBOTS_TOKENS = ("bug-bounty-plugin-refresh", "bug-bounty-plugin")

# 上限（本モジュールで決定。1 要求の待ちは取り決めの 0.3。試験は limits で小さくする）
DEFAULT_LIMITS = {
    "timeout_s": 10.0,                 # 1 要求の待ち
    "total_s": 300.0,                  # 1 実行の取得の時間
    "max_requests": 64,                # 要求の件数（robots.txt を含む総ページ数）
    "total_bytes": 32 * 1024 * 1024,   # 1 実行で受け取る総量
    "interval_s": 1.0,                 # 同じホストへの要求の間隔
    "attempts": 2,                     # 再試行を含む試行の回数（時間切れ・接続の失敗・5xx だけ）
    "retry_wait_s": 2.0,
}
MAX_BYTES = {
    "osv_record": 4 * 1024 * 1024,
    "ghsa_record": 2 * 1024 * 1024,
    "github_commit": 1024 * 1024,
    "github_release": 2 * 1024 * 1024,
    "atom_feed": 2 * 1024 * 1024,
}
ROBOTS_MAX_BYTES = 512 * 1024
ROBOTS_MAX_RULES = 2000
ROBOTS_MAX_PATTERN = 512
ACCEPT = {
    "osv_record": "application/json",
    "ghsa_record": "application/vnd.github+json",
    "github_commit": "application/vnd.github+json",
    "github_release": "application/vnd.github+json",
    "atom_feed": "application/atom+xml",
}
GITHUB_API_HOST = "api.github.com"
GITHUB_API_VERSION = "2022-11-28"
RETRY_KINDS = ("timeout", "connect", "http_5xx")
LIMIT_KINDS = ("count_limit", "time_limit", "size_limit")
ATOM = "{http://www.w3.org/2005/Atom}"
# Cowork の外向きの許可先の案内（intel/intel_net.py の COWORK_EGRESS_LINE と同じ文。照会と点検の宛先の 4 つ）
COWORK_EGRESS_LINE = "Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）"
# 面の判定の記録が無い実行（B03 の前・面を記録しない版の B03）の面と基点の種類（probe・intel_net の NO_SURFACE と同じ）
NO_SURFACE = (surface.UNKNOWN, "home")


def is_cowork(state, deps=None):
    """Cowork の実行か（state.json の surface〔B03 の surface.decide の結果〕の面が cowork か基点が work。
    core/surface.py の dynamic_allowed・customer_lookup_allowed と同じ分け方）。deps を渡すと、起動した python の venv の
    場所から求めた基点の種類（core/paths.py の base_kind）が work のときも真（probe.surface_of と同じ規則）。記録が無ければ偽"""
    record = state.get("surface") if isinstance(state, dict) else None
    if isinstance(record, dict) and not schema.validate(record, schema.SURFACE_RECORD):
        name, base = record["name"], record["base"]
    else:
        name, base = NO_SURFACE
    if deps is not None and paths.base_kind(deps) == "work":
        base = "work"
    return name == "cowork" or base == "work"


class FetchError(Exception):
    """送信の失敗の種類（timeout・connect・tls・protocol・partial・too_large・address・policy・error）。本文は持たない"""

    def __init__(self, kind):
        Exception.__init__(self, kind)
        self.kind = kind


class ParseError(Exception):
    """取り出しの失敗の種類（format・content_type・xml_doctype・too_many）。本文は持たない"""

    def __init__(self, kind="format"):
        Exception.__init__(self, kind)
        self.kind = kind


def user_agent():
    """識別できる User-Agent（プラグイン名・版・リポジトリの URL。個人の連絡先を入れない）"""
    version = paths.plugin_version()
    if not isinstance(version, str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,32}", version):
        version = "unknown"
    return "%s/%s (+%s)" % (PRODUCT, version, REPOSITORY_URL)


# ---------------------------------------------------------------- 送信の実体（既定）


def is_public_address(text):
    """接続してよい公開のアドレスか（ループバック・私設・リンクローカル・マルチキャスト・予約・未指定は接続しない）"""
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if (address.is_loopback or address.is_private or address.is_link_local or address.is_multicast
            or address.is_reserved or address.is_unspecified):
        return False
    return address.is_global


def default_resolver(host, port):
    """Deps.resolver の既定の実体（名前解決。重複を除いた順の列）"""
    found = []
    for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        address = info[4][0]
        if address not in found:
            found.append(address)
    return found


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """判定したアドレスに接続し、SNI と証明書の検証は元の名前で行う（名前を解決し直さない）"""

    def __init__(self, host, port, address, context, timeout):
        http.client.HTTPSConnection.__init__(self, host, port, timeout=timeout, context=context)
        self._bb_address = address
        self._bb_context = context

    def connect(self):
        sock = socket.create_connection((self._bb_address, self.port), self.timeout)
        try:
            self.sock = self._bb_context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def _read_limited(response, max_bytes, deadline):
    length = response.getheader("Content-Length")
    if length is not None and length.strip().isdigit() and int(length.strip()) > max_bytes:
        raise FetchError("too_large")
    chunks = []
    total = 0
    while True:
        if time.monotonic() > deadline:
            raise FetchError("timeout")
        chunk = response.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FetchError("too_large")
        chunks.append(chunk)
    return b"".join(chunks)


def default_http_fetch(resolver=None):
    """Deps.http_fetch の既定の実体を作る。

    呼び方: fetch(method=, url=, headers=, body=, timeout_s=, max_bytes=) -> (status, headers〔小文字の鍵〕, body)。
    失敗は FetchError(kind)。GET だけで、本文を送らない。リダイレクトは追わず 3xx をそのまま返す。プロキシを使わない。
    2xx 以外の応答の本文は読まない"""
    resolve = resolver or default_resolver
    holder = []

    def context():
        if not holder:
            ctx = ssl.create_default_context()
            ctx.check_hostname = True
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            holder.append(ctx)
        return holder[0]

    def fetch(method, url, headers, body, timeout_s, max_bytes):
        if method != "GET" or body is not None or not refresh_scan.url_safe(url):
            raise FetchError("policy")
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None
                or parts.fragment):
            raise FetchError("policy")
        try:
            port = parts.port or 443
        except ValueError:
            raise FetchError("policy")
        if port != 443:
            raise FetchError("policy")
        target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        deadline = time.monotonic() + timeout_s * 3
        try:
            addresses = resolve(parts.hostname, port)
            if not addresses or not all(is_public_address(item) for item in addresses):
                raise FetchError("address")
            connection = _PinnedHTTPSConnection(parts.hostname, port, addresses[0], context(), timeout_s)
            try:
                connection.request("GET", target, headers=dict(headers))
                response = connection.getresponse()
                status = response.status
                response_headers = dict((key.lower(), value) for key, value in response.getheaders())
                data = _read_limited(response, max_bytes, deadline) if 200 <= status <= 299 else b""
            finally:
                connection.close()
        except FetchError:
            raise
        except (socket.timeout, TimeoutError):
            raise FetchError("timeout")
        except http.client.IncompleteRead:
            raise FetchError("partial")
        except (ssl.SSLError, ssl.CertificateError):
            raise FetchError("tls")
        except http.client.HTTPException:
            raise FetchError("protocol")
        except OSError:
            raise FetchError("connect")
        return status, response_headers, data

    return fetch


# ---------------------------------------------------------------- 取り出し（版・日付・件数・ID だけ）

_TS_IN = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:[.][0-9]{1,9})?(Z|[+-][0-9]{2}:?[0-9]{2})")


def normalize_timestamp(text):
    """RFC 3339 の時刻を UTC の YYYY-MM-DDTHH:MM:SSZ にする（形が違えば ParseError）"""
    if not isinstance(text, str) or len(text) > 40:
        raise ParseError()
    found = _TS_IN.fullmatch(text)
    if found is None:
        raise ParseError()
    year, month, day, hour, minute, second = (int(value) for value in found.groups()[:6])
    zone = found.group(7)
    if zone == "Z":
        tz = timezone.utc
    else:
        digits = zone[1:].replace(":", "")
        hours, minutes = int(digits[:2]), int(digits[2:])
        if hours > 23 or minutes > 59:
            raise ParseError()
        offset = timedelta(hours=hours, minutes=minutes)
        tz = timezone(offset if zone[0] == "+" else -offset)
    if not 1990 <= year <= 2999:
        raise ParseError()
    try:
        moment = datetime(year, month, day, hour, minute, min(second, 59), tzinfo=tz)
    except ValueError:
        raise ParseError()
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _need(condition, kind="format"):
    if not condition:
        raise ParseError(kind)


def _optional_time(value):
    return None if value is None else normalize_timestamp(value)


def _alias_values(values):
    _need(isinstance(values, list))
    _need(len(values) <= refresh_scan.MAX_IDS, "too_many")
    return set(value for value in values if isinstance(value, str) and re.fullmatch(refresh_scan.ALIAS_ID, value))


def parse_osv_record(doc, expected_id):
    """OSV の記録の modified・withdrawn・aliases（extract_ids の osv_record）"""
    _need(isinstance(doc, dict) and isinstance(expected_id, str) and doc.get("id") == expected_id)
    aliases = doc.get("aliases")
    found = _alias_values([] if aliases is None else aliases)
    found.discard(expected_id)
    return {"id": expected_id, "modified": normalize_timestamp(doc.get("modified")),
            "withdrawn": _optional_time(doc.get("withdrawn")), "aliases": sorted(found)}


def parse_ghsa_record(doc, expected_id):
    """GitHub の勧告の updated_at・withdrawn_at・identifiers（extract_ids の ghsa_record）"""
    _need(isinstance(doc, dict) and isinstance(expected_id, str) and doc.get("ghsa_id") == expected_id)
    identifiers = doc.get("identifiers")
    identifiers = [] if identifiers is None else identifiers
    _need(isinstance(identifiers, list))
    _need(len(identifiers) <= refresh_scan.MAX_IDS, "too_many")
    found = _alias_values([item.get("value") for item in identifiers if isinstance(item, dict)])
    cve = doc.get("cve_id")
    if isinstance(cve, str) and re.fullmatch(refresh_scan.ALIAS_ID, cve):
        found.add(cve)
    found.discard(expected_id)
    return {"id": expected_id, "modified": normalize_timestamp(doc.get("updated_at")),
            "withdrawn": _optional_time(doc.get("withdrawn_at")), "aliases": sorted(found)}


def parse_github_commit(doc):
    """最新のコミットの sha とコミットの日付（extract_ids の github_commit）"""
    _need(isinstance(doc, list))
    _need(len(doc) <= refresh_scan.MAX_LIST_ITEMS, "too_many")
    _need(len(doc) >= 1 and isinstance(doc[0], dict))
    sha = doc[0].get("sha")
    _need(isinstance(sha, str) and re.fullmatch(refresh_scan.SHA1, sha))
    commit = doc[0].get("commit")
    _need(isinstance(commit, dict) and isinstance(commit.get("committer"), dict))
    return {"sha": sha, "date": normalize_timestamp(commit["committer"].get("date"))}


def parse_github_release(doc):
    """最新のリリースの tag_name と published_at（リリースが無ければ present が false。extract_ids の github_release）"""
    _need(isinstance(doc, list))
    _need(len(doc) <= refresh_scan.MAX_LIST_ITEMS, "too_many")
    if not doc:
        return {"present": False, "tag": None, "tag_valid": False, "published": None, "prerelease": False}
    item = doc[0]
    _need(isinstance(item, dict) and isinstance(item.get("tag_name"), str))
    prerelease = item.get("prerelease", False)
    _need(isinstance(prerelease, bool))
    valid = re.fullmatch(refresh_scan.TAG, item["tag_name"]) is not None
    return {"present": True, "tag": item["tag_name"] if valid else None, "tag_valid": valid,
            "published": _optional_time(item.get("published_at")), "prerelease": prerelease}


def looks_like_xml(body):
    return body[:512].lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<")


def xml_guard(body):
    """DOCTYPE と ENTITY を含む XML を、解析の前に拒否する（大文字と小文字を区別しない）。UTF-8 以外の XML も拒否する"""
    lowered = bytes(body).lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ParseError("xml_doctype")
    if b"\x00" in body or body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise ParseError("format")


def _atom_time(element):
    if element is None or element.text is None:
        return None
    return normalize_timestamp(element.text.strip())


def parse_atom_feed(body):
    """Atom の feed の updated・項目の件数・最新の項目の updated（解析の前に xml_guard を通すこと）"""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise ParseError("format")
    declared = re.match(r"\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']", text.lstrip(chr(0xFEFF)))
    if declared and declared.group(1).lower() not in ("utf-8", "utf8"):
        raise ParseError("format")
    try:
        root = ElementTree.fromstring(body)
    except (ElementTree.ParseError, ValueError):
        raise ParseError("format")
    _need(root.tag == ATOM + "feed")
    entries = root.findall(ATOM + "entry")
    _need(len(entries) <= refresh_scan.MAX_FEED_ENTRIES, "too_many")
    latest = None
    for entry in entries:
        stamp = _atom_time(entry.find(ATOM + "updated"))
        if stamp is not None and (latest is None or stamp > latest):
            latest = stamp
    return {"updated": _atom_time(root.find(ATOM + "updated")), "entries": len(entries), "latest": latest}


def _mime(value):
    if not isinstance(value, str) or not value.strip():
        return None
    return value.split(";", 1)[0].strip().lower()


def _is_json_mime(mime):
    return mime == "application/json" or mime.endswith("+json")


def _is_xml_mime(mime):
    return mime in ("application/xml", "text/xml") or mime.endswith("+xml")


def extract_value(target, body, mime):
    """応答の本文から取り出しの型の値を作る（本文そのものは返さない）"""
    extract = target["extract"]
    xmlish = looks_like_xml(body) or (mime is not None and _is_xml_mime(mime))
    if xmlish:
        xml_guard(body)
    if refresh_scan.EXTRACTORS[extract]["format"] == "atom":
        _need(xmlish, "content_type")
        return parse_atom_feed(body)
    _need(not xmlish and (mime is None or _is_json_mime(mime)), "content_type")
    try:
        doc = jsonio.loads(body)
    except (jsonio.JsonError, RecursionError):
        raise ParseError("format")
    if extract == "osv_record":
        return parse_osv_record(doc, target["record_id"])
    if extract == "ghsa_record":
        return parse_ghsa_record(doc, target["record_id"])
    if extract == "github_commit":
        return parse_github_commit(doc)
    if extract == "github_release":
        return parse_github_release(doc)
    raise ParseError("format")


def _offsite(location, host):
    """リダイレクトの行き先が別のホストか（行き先が分からないときも別のホストとして扱う）"""
    if not isinstance(location, str) or not location.strip():
        return True
    try:
        parts = urllib.parse.urlsplit(location.strip())
        other = (parts.hostname or "").lower()
    except ValueError:
        return True
    if not parts.scheme and not parts.netloc:
        return False
    return other != host


def classify_response(target, status, headers, body, max_bytes):
    """(outcome, kind, value)。outcome は ok・failed・manual"""
    if 300 <= status <= 399:
        if _offsite(headers.get("location"), target["host"]):
            return "manual", "redirect_offsite", None
        return "failed", "moved", None
    if status in (401, 407):
        return "manual", "auth_required", None
    if 500 <= status <= 599:
        return "failed", "http_5xx", None
    if status != 200:
        return "failed", "http_%d" % status, None
    if len(body) > max_bytes:
        return "failed", "too_large", None
    length = headers.get("content-length")
    if length is not None:
        if not length.strip().isdigit():
            return "failed", "protocol", None
        if int(length.strip()) != len(body):
            return "failed", "partial", None
    encoding = headers.get("content-encoding")
    if encoding is not None and encoding.strip().lower() not in ("", "identity"):
        return "failed", "encoding", None
    try:
        value = extract_value(target, body, _mime(headers.get("content-type")))
    except ParseError as exc:
        return "failed", exc.kind, None
    return "ok", None, value


# ---------------------------------------------------------------- robots.txt（RFC 9309）


def parse_robots(text):
    """群の並び [(user-agent の製品名の並び, [(allow か, パターン)])]。読めない行と未知の欄は無視する"""
    groups = []
    agents = []
    rules = []
    in_rules = False
    count = 0
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "user-agent":
            if in_rules:
                groups.append((agents, rules))
                agents, rules, in_rules = [], [], False
            token = value.split("/", 1)[0].strip().lower()
            if token:
                agents.append(token)
        elif key in ("allow", "disallow"):
            if not agents:
                continue
            in_rules = True
            if not value or len(value) > ROBOTS_MAX_PATTERN or value[0] not in "/*":
                continue
            count += 1
            if count > ROBOTS_MAX_RULES:
                raise ParseError("too_many")
            rules.append((key == "allow", value))
    if agents:
        groups.append((agents, rules))
    return groups


def _glob(pattern, text):
    """* だけを特別に扱う全体一致（バックトラックの点を 1 つだけ持つ線形に近い方法）"""
    p = t = 0
    star = -1
    mark = 0
    while t < len(text):
        if p < len(pattern) and pattern[p] != "*" and pattern[p] == text[t]:
            p += 1
            t += 1
        elif p < len(pattern) and pattern[p] == "*":
            star = p
            mark = t
            p += 1
        elif star != -1:
            p = star + 1
            mark += 1
            t = mark
        else:
            return False
    while p < len(pattern) and pattern[p] == "*":
        p += 1
    return p == len(pattern)


def _robots_match(pattern, path):
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    if not path.startswith(body.split("*", 1)[0]):
        return False
    if "*" not in body:
        return path == body if anchored else True
    return _glob(body if anchored else body + "*", path)


def robots_allows(groups, path, tokens=ROBOTS_TOKENS):
    """path（パスとクエリ）を取得してよいか。自分の製品名の群、無ければ * の群に従い、最も長い一致の規則を使う
    （同じ長さなら allow）。当たる群も規則も無ければ取得してよい"""
    if path == "/robots.txt":
        return True
    wanted = set(token.lower() for token in tokens)
    matched = [rules for agents, rules in groups if wanted.intersection(agents)]
    if not matched:
        matched = [rules for agents, rules in groups if "*" in agents]
    best = None
    for rules in matched:
        for allow, pattern in rules:
            if _robots_match(pattern, path):
                key = (len(pattern), allow)
                if best is None or key > best:
                    best = key
    return True if best is None else best[1]


# ---------------------------------------------------------------- 取得の本体


class _Skip(Exception):
    def __init__(self, kind):
        Exception.__init__(self, kind)
        self.kind = kind


class _Run(object):
    def __init__(self, fetch, monotonic, sleep, limits, agent):
        self.fetch = fetch
        self.monotonic = monotonic or time.monotonic
        self.sleep = sleep or (lambda seconds: None)
        self.limits = dict(DEFAULT_LIMITS)
        self.limits.update(limits or {})
        self.agent = agent
        self.started = self.monotonic()
        self.requests = 0
        self.bytes = 0
        self.last = {}
        self.robots = {}

    def budget(self):
        if self.monotonic() - self.started > self.limits["total_s"]:
            return "time_limit"
        if self.requests >= self.limits["max_requests"]:
            return "count_limit"
        if self.bytes >= self.limits["total_bytes"]:
            return "size_limit"
        return None

    def _headers(self, host, accept):
        headers = {"User-Agent": self.agent, "Accept": accept, "Accept-Encoding": "identity", "Connection": "close"}
        if host == GITHUB_API_HOST:
            headers["X-GitHub-Api-Version"] = GITHUB_API_VERSION
        return headers

    def request(self, host, url, accept, max_bytes):
        """1 回の GET。上限に当たれば _Skip、送信の失敗は FetchError。(status, headers〔小文字の鍵〕, body)"""
        kind = self.budget()
        if kind is not None:
            raise _Skip(kind)
        last = self.last.get(host)
        if last is not None:
            wait = self.limits["interval_s"] - (self.monotonic() - last)
            if wait > 0:
                self.sleep(wait)
        self.requests += 1
        try:
            status, headers, body = self.fetch(method="GET", url=url, headers=self._headers(host, accept), body=None,
                                               timeout_s=self.limits["timeout_s"], max_bytes=max_bytes)
        except FetchError:
            raise
        except Exception:  # 送信の実体の想定外の失敗は種類だけを残す（本文・traceback を残さない）
            raise FetchError("error")
        finally:
            self.last[host] = self.monotonic()
        if (isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599
                or not isinstance(body, (bytes, bytearray)) or not isinstance(headers, (dict, type(None)))):
            raise FetchError("protocol")
        self.bytes += len(body)
        return status, dict((str(key).lower(), str(value)) for key, value in (headers or {}).items()), bytes(body)

    def get(self, host, url, accept, max_bytes, classify):
        """再試行つきの取得。classify(status, headers, body) -> (outcome, kind, value)。
        (outcome, kind, status, value, attempted) を返す"""
        attempts = max(1, int(self.limits["attempts"]))
        previous = None
        for attempt in range(1, attempts + 1):
            try:
                status, headers, body = self.request(host, url, accept, max_bytes)
            except _Skip as skip:
                return previous if previous is not None else ("failed", skip.kind, None, None, False)
            except FetchError as exc:
                result = ("failed", exc.kind, None, None, True)
            else:
                outcome, kind, value = classify(status, headers, body)
                result = (outcome, kind, status, value, True)
            if result[0] == "failed" and result[1] in RETRY_KINDS and attempt < attempts and self.budget() is None:
                previous = result
                self.sleep(self.limits["retry_wait_s"])
                continue
            return result
        return previous

    def robots_for(self, host):
        if host in self.robots:
            return self.robots[host]
        holder = {}

        def classify(status, headers, body):
            if 200 <= status <= 299:
                if len(body) > ROBOTS_MAX_BYTES:
                    return "failed", "too_large", None
                try:
                    holder["groups"] = parse_robots(body.decode("utf-8", errors="replace"))
                except ParseError as exc:
                    return "failed", exc.kind, None
                return "ok", None, None
            if 400 <= status <= 499 and status != 429:
                return "manual", "unavailable", None
            if 500 <= status <= 599:
                return "failed", "http_5xx", None
            return "failed", "http_%d" % status, None

        outcome, kind, status, _value, attempted = self.get(host, "https://%s/robots.txt" % host, "text/plain",
                                                            ROBOTS_MAX_BYTES, classify)
        if outcome == "ok":
            state = {"state": "rules", "status": status, "kind": None, "groups": holder["groups"]}
        elif outcome == "manual":
            state = {"state": "unavailable", "status": status, "kind": None, "groups": []}
        elif kind in LIMIT_KINDS and not attempted:
            state = {"state": "skipped", "status": None, "kind": kind, "groups": []}
        else:
            state = {"state": "unreachable", "status": status, "kind": kind, "groups": []}
        self.robots[host] = state
        return state

    def fetch_target(self, target):
        extract = target["extract"]
        base = {"url": target["url"], "extract": extract, "status": None, "attempted": False, "value": None}
        robots = self.robots_for(target["host"])
        if robots["state"] == "skipped":
            return dict(base, outcome="failed", kind=robots["kind"])
        if robots["state"] == "unreachable":
            return dict(base, outcome="failed", kind="robots_unreachable")
        if robots["state"] == "rules" and not robots_allows(robots["groups"], target["path"]):
            return dict(base, outcome="manual", kind="robots_disallow")
        limit = MAX_BYTES[extract]
        outcome, kind, status, value, attempted = self.get(
            target["host"], target["url"], ACCEPT[extract], limit,
            lambda status, headers, body: classify_response(target, status, headers, body, limit))
        return dict(base, outcome=outcome, kind=kind, status=status, value=value, attempted=attempted)


def run_fetch(targets, fetch, monotonic=None, sleep=None, limits=None, agent=None):
    """許可リストの対象を順に取得して、取得の記録（refresh_scan.FETCH_SPEC の形）を返す。送信はここからだけ行う"""
    run = _Run(fetch, monotonic, sleep, limits, agent or user_agent())
    results = [run.fetch_target(target) for target in targets]
    robots = [{"host": host, "state": state["state"], "status": state["status"], "kind": state["kind"]}
              for host, state in sorted(run.robots.items())]
    counts = Counter(result["outcome"] for result in results)
    return {
        "schema": refresh_scan.FETCH_SCHEMA,
        "run_id": None,
        "created_at": None,
        "user_agent": run.agent,
        "requests": run.requests,
        "bytes": run.bytes,
        "limits": dict(run.limits),
        "robots": robots,
        "results": results,
        "counts": {"targets": len(results), "ok": counts["ok"], "failed": counts["failed"], "manual": counts["manual"]},
        "asset_errors": [],
    }


# ---------------------------------------------------------------- B33 `refresh fetch --run <R>`


def main(argv, deps=None, argv0=None):
    """B33 の fetch。許可リストの出典を取得し、作業フォルダの tmp/refresh-fetch.json に記録を書いて封筒を出す"""
    deps = deps_mod.ensure(deps)
    run_id = refresh_scan.run_argument(argv, "fetch")
    state = refresh_scan.require_refresh(deps, run_id)
    docs, errors = refresh_scan.load_documents()
    plan = refresh_scan.fetch_targets(docs["sources"], docs["compromised"])
    fetch = deps.http_fetch if deps.http_fetch is not None else default_http_fetch(deps.resolver)
    doc = run_fetch(plan["targets"], fetch, deps.monotonic, deps.sleep)
    doc["run_id"] = run_id
    doc["created_at"] = jsonio.iso_utc(deps.now())
    doc["asset_errors"] = list(errors)
    path = refresh_scan.fetch_path(deps, run_id)
    safe_io.write_json(path, doc, paths.roots(deps))
    counts = doc["counts"]
    display = ["点検の取得: 対象 %d 件（取得 %d・手動確認 %d・失敗 %d）・要求 %d 件" % (
        counts["targets"], counts["ok"], counts["manual"], counts["failed"], doc["requests"])]
    if counts["failed"] and is_cowork(state, deps):
        display.append(COWORK_EGRESS_LINE)
    data = {
        "fetch_file": safe_io.to_slash(path),
        "counts": counts,
        "requests": doc["requests"],
        "robots": dict((item["host"], item["state"]) for item in doc["robots"]),
        "user_agent": doc["user_agent"],
        "rejected": len(plan["rejected"]),
        "asset_errors": doc["asset_errors"],
    }
    reasons = ["LOOKUP_FAILED"] if counts["failed"] else []
    env = output.envelope("refresh fetch", run_id, 0, reasons=reasons, display=display,
                          next_=refresh_scan.next_steps(argv0, run_id, "refresh report"), data=data)
    return output.emit(env)
