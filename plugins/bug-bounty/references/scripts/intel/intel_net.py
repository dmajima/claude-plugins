"""依存の照会（B19 `intel query`）。OSV・KEV・EPSS への唯一の送信路〔INV-39・SC-10・AC-19〕。

- 宛先は固定（intel_parse.DESTINATIONS）。https・443 だけ。リダイレクトを追わない。証明書を検証する
  （社内 CA は scope.json の network.ca_file で明示したときだけ使う。tls_verify が false でも検証は外さない）
- 送るのは、公開レジストリのパッケージの名前・版・エコシステム（OSV の querybatch）と、OSV の応答に含まれる
  公開の ID（OSV の記録の ID・CVE の ID）だけ〔INV-12〕。対象の内容・パス・非公開の名前は送らない
- 「0 件」と「照会できなかった」を区別する。失敗は再試行 → キャッシュ（取得日つき）→ 未照会（LOOKUP_FAILED）〔spec 5.1・INV-13〕
- キャッシュは取得から 86,400 秒以内を新しいとする（ちょうど 24 時間は新しい）。期限切れは古さを示して使う〔0.3・AC-19〕
- 送信の実体は Deps.http_fetch（既定は default_http_fetch）。試験は差し替えて、実際の通信をしない〔7.2〕
- Cowork（面が cowork か基点が work。面と基点は B03 の面の判定の記録 state.json の surface と、起動した venv の場所から求めた
  基点の種類〔core/paths.py の base_kind〕）の顧客の資産は、外向きの経路に TLS の
  中継が無いと観測されるまで照会しない（判定は core/surface.py の customer_lookup_allowed。全件を未照合
  〔out_of_release_scope・OUT_OF_RELEASE_SCOPE の細目 egress_tls_relay〕にし、何も送らない。12 の 3.7・LD-119 の (3)）。
  照会の失敗（LOOKUP_FAILED）の表示には、Cowork のときだけ外向きの許可先の案内の 1 行を足す（LD-119 の (2)）
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import time
import urllib.parse

from core import BBError, jsonio, knowledge, output, paths, registry, safe_io, schema, surface, window
from core import reasons as reasons_mod
from core import deps as deps_mod
from intel import intel_parse
from intel import lockfile

DEST_OSV = intel_parse.DEST_OSV
DEST_KEV = intel_parse.DEST_KEV
DEST_EPSS = intel_parse.DEST_EPSS

OSV_QUERYBATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_VULN_URL_PREFIX = "https://api.osv.dev/v1/vulns/"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
EPSS_URL = "https://api.first.org/data/v1/epss"
USER_AGENT = "bug-bounty-plugin (+https://github.com/dmajima/claude-plugins)"

CACHE_TTL_S = 86400  # 取り決めの 0.3「照会のキャッシュ」
CACHE_SCHEMA = "bb.intel-cache/1"
CACHE_MAX_BYTES = 32 * 1024 * 1024
RESULTS_SCHEMA = "bb.intel-results/1"

# 送信の上限（本モジュールで決定。取り決めの 0.3 に値が無い。試験は limits で小さくする）
DEFAULT_LIMITS = {
    "osv_batch": 500,                 # querybatch の 1 回の照会数
    "osv_max_pages": 50,              # 1 回の querybatch の続きのページの上限
    "osv_max_details": 2000,          # vulns/{id} の取得の上限（1 実行）
    "epss_batch": 50,                 # EPSS の 1 回の CVE の数
    "timeout_s": 10.0,                # 1 要求の待ち（0.3 の「1 要求の待ち」と同じ値）
    "attempts": 2,                    # 再試行を含む試行の回数
    "retry_wait_s": 1.0,
    "retry_after_max_s": 5.0,         # Retry-After がこれより長ければ待たずに失敗とする
    "max_bytes_querybatch": 16 * 1024 * 1024,
    "max_bytes_vuln": 4 * 1024 * 1024,
    "max_bytes_kev": 16 * 1024 * 1024,
    "max_bytes_epss": 2 * 1024 * 1024,
}
RETRY_KINDS = frozenset(["timeout", "connect", "protocol", "http_429", "http_5xx"])
_FRESHNESS_RANK = {"fresh": 0, "cache_fresh": 1, "cache_stale": 2}

# Cowork の照会（12 の 3.7・LD-119 の (2)(3)）。理由コードと細目は reason-codes.json の OUT_OF_RELEASE_SCOPE の egress_tls_relay
RELEASE_SCOPE_CODE = "OUT_OF_RELEASE_SCOPE"
RELEASE_SCOPE_STATUS = "out_of_release_scope"
EGRESS_DETAIL = "egress_tls_relay"
EGRESS_HOLD_LINE = "Cowork では、外向きの経路に TLS の中継が無いと確かめるまで、顧客の資産の依存を照会しません（何も送っていません）"
EGRESS_HOLD_IMPACT = "%d 件のパッケージは照会していません（未照合）"
EGRESS_HOLD_NEXT = "顧客の資産の依存の照会は Claude Code の CLI か Desktop の Code の面で行う"
COWORK_EGRESS_LINE = "Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）"
# 面の判定の記録が無い実行（B03 の前・面を記録しない版の B03）の面と基点の種類（probe の NO_SURFACE と同じ）
NO_SURFACE = (surface.UNKNOWN, "home")


class FetchError(Exception):
    """送信の失敗の種類（timeout・connect・tls・protocol・too_large・address・proxy・redirect・http_429・
    http_5xx・http_<4xx>・policy・not_approved・error）。応答の本文は持たない。"""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


# ---------------------------------------------------------------- 送信の実体（既定）


def is_public_address(text):
    """接続してよい公開のアドレスか（ループバック・私設・リンクローカル・マルチキャスト・予約・未指定は接続しない。IPv4 射影は IPv4 で判定）。"""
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
    """Deps.resolver の既定の実体（名前解決。重複を除いた順の列）。"""
    out = []
    for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        address = info[4][0]
        if address not in out:
            out.append(address)
    return out


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """判定したアドレスに接続し、SNI と証明書の検証は元の名前で行う（名前を解決し直さない）。"""

    def __init__(self, host, port, address, context, timeout):
        super().__init__(host, port, timeout=timeout, context=context)
        self._bb_address = address
        self._bb_context = context

    def connect(self):
        sock = socket.create_connection((self._bb_address, self.port), self.timeout)
        try:
            self.sock = self._bb_context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def _parse_proxy(value):
    """scope.json の network.proxy（http://host:port。userinfo なし）。不正なら None と誤りの印を返す。"""
    if value in (None, ""):
        return None, False
    if not isinstance(value, str):
        return None, True
    parts = urllib.parse.urlsplit(value)
    try:
        port = parts.port or 80
    except ValueError:
        return None, True
    if (parts.scheme != "http" or parts.username is not None or parts.password is not None or not parts.hostname
            or parts.path not in ("", "/") or parts.query or parts.fragment):
        return None, True
    return (parts.hostname, port), False


def _read_limited(response, max_bytes, deadline):
    length = response.getheader("Content-Length")
    if length is not None and length.isdigit() and int(length) > max_bytes:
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


def default_http_fetch(network=None, resolver=None):
    """Deps.http_fetch の既定の実体を作る。

    呼び方: fetch(method=, url=, headers=, body=, timeout_s=, max_bytes=) -> (status, headers〔小文字の鍵〕, body)。
    失敗は FetchError(kind)。リダイレクトは追わず 3xx をそのまま返す。プロキシ（network.proxy）があれば CONNECT で
    つなぎ、証明書は宛先の名前で検証する（このとき解決後アドレスの検査は無い）。"""
    network = network if isinstance(network, dict) else {}
    proxy, proxy_invalid = _parse_proxy(network.get("proxy"))
    ca_file = network.get("ca_file")
    resolve = resolver or default_resolver
    context_holder = []

    def context():
        if not context_holder:
            ctx = ssl.create_default_context(cafile=ca_file) if isinstance(ca_file, str) and ca_file else \
                ssl.create_default_context()
            ctx.check_hostname = True
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            context_holder.append(ctx)
        return context_holder[0]

    def fetch(method, url, headers, body, timeout_s, max_bytes):
        if proxy_invalid:
            raise FetchError("proxy")
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != "https" or parts.username is not None or parts.password is not None
                or parts.fragment or not parts.hostname):
            raise FetchError("policy")
        try:
            port = parts.port or 443
        except ValueError:
            raise FetchError("policy")
        target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        deadline = time.monotonic() + timeout_s * 6
        try:
            if proxy is None:
                addresses = resolve(parts.hostname, port)
                if not addresses or not all(is_public_address(item) for item in addresses):
                    raise FetchError("address")
                connection = _PinnedHTTPSConnection(parts.hostname, port, addresses[0], context(), timeout_s)
            else:
                connection = http.client.HTTPSConnection(proxy[0], proxy[1], timeout=timeout_s, context=context())
                connection.set_tunnel(parts.hostname, port)
            try:
                connection.request(method, target, body=body, headers=headers)
                response = connection.getresponse()
                status = response.status
                response_headers = {key.lower(): value for key, value in response.getheaders()}
                data = _read_limited(response, max_bytes, deadline)
            finally:
                connection.close()
        except FetchError:
            raise
        except socket.timeout:
            raise FetchError("timeout")
        except ssl.SSLError:
            raise FetchError("tls")
        except ssl.CertificateError:
            raise FetchError("tls")
        except http.client.HTTPException:
            raise FetchError("protocol")
        except OSError:
            raise FetchError("connect")
        return status, response_headers, data

    return fetch


# ---------------------------------------------------------------- 宛先の固定


def osv_vuln_url(vid):
    if not intel_parse.is_id(vid):
        raise FetchError("policy")
    return OSV_VULN_URL_PREFIX + urllib.parse.quote(vid, safe="-._")


def epss_url(cves):
    if not cves or not all(intel_parse.is_cve(cve) for cve in cves):
        raise FetchError("policy")
    return EPSS_URL + "?cve=" + ",".join(cves)


def fixed_url_ok(destination, method, url):
    """送る URL が固定の宛先の形に完全に一致するか（宛先の追加・変更の経路を作らない）。"""
    if destination == DEST_OSV:
        if method == "POST":
            return url == OSV_QUERYBATCH_URL
        if method == "GET" and url.startswith(OSV_VULN_URL_PREFIX):
            vid = urllib.parse.unquote(url[len(OSV_VULN_URL_PREFIX):])
            return intel_parse.is_id(vid) and url == OSV_VULN_URL_PREFIX + urllib.parse.quote(vid, safe="-._")
        return False
    if destination == DEST_KEV:
        return method == "GET" and url == KEV_URL
    if destination == DEST_EPSS:
        prefix = EPSS_URL + "?cve="
        if method != "GET" or not url.startswith(prefix):
            return False
        cves = url[len(prefix):].split(",")
        return all(intel_parse.is_cve(cve) for cve in cves)
    return False


def _osv_query(dep, token):
    query = {"package": {"ecosystem": dep["ecosystem"], "name": dep["name"]}, "version": dep["version"]}
    if token is not None:
        query["page_token"] = token
    return query


def _retry_after(headers, default):
    value = (headers or {}).get("retry-after")
    if isinstance(value, str) and value.strip().isdigit():
        return float(value.strip())
    return default


def approved_destinations(plan_intel, deps_list_sha256, preapproval, run_id, attended):
    """送ってよい宛先の集合と、送れないときの理由コード（NOT_APPROVED）。

    - 計画が照会を含み（plan.json の intel.query が true）、送る一覧のハッシュが計画の list_sha256 と一致すること
    - scope.json の intel_preapproval があること。対話の実行では、この実行で「照会して実行」を選んだもの（run_id が一致）
      であること。非対話（判定不能を含む）は事前承認の宛先だけを使う〔spec 5.5・取り決め 5.2〕
    - 宛先は計画と事前承認の両方にあり、固定の宛先の中のものだけ。OSV が入らなければ何も送らない"""
    nothing = frozenset()
    if not isinstance(plan_intel, dict) or plan_intel.get("query") is not True:
        return nothing, "NOT_APPROVED"
    if not isinstance(deps_list_sha256, str) or plan_intel.get("list_sha256") != deps_list_sha256:
        return nothing, "NOT_APPROVED"
    if not isinstance(preapproval, dict):
        return nothing, "NOT_APPROVED"
    if attended == "interactive" and preapproval.get("run_id") != run_id:
        return nothing, "NOT_APPROVED"
    planned = plan_intel.get("destinations")
    approved = preapproval.get("destinations")
    if not isinstance(planned, list) or not isinstance(approved, list):
        return nothing, "NOT_APPROVED"
    allowed = frozenset(item for item in planned if item in approved and item in intel_parse.DESTINATIONS)
    if DEST_OSV not in allowed:
        return nothing, "NOT_APPROVED"
    return allowed, None


# ---------------------------------------------------------------- キャッシュ


class FileCache:
    """データ面の cache/intel/{source}/{鍵}.json〔取り決め 4.3〕。ファイル名は論理の鍵の SHA-256。

    read_bytes(path) -> bytes か None（無い）、write_bytes(path, data) は本番では core.safe_io の置き換えの書き込み。"""

    def __init__(self, root, read_bytes, write_bytes):
        self.root = root.rstrip("/")
        self._read = read_bytes
        self._write = write_bytes

    def path(self, source, key):
        return "%s/%s/%s.json" % (self.root, source, hashlib.sha256(key.encode("utf-8")).hexdigest())

    def get(self, source, key):
        try:
            data = self._read(self.path(source, key))
        except Exception:  # 読めないキャッシュは無いものとして扱う
            return None
        if data is None:
            return None
        try:
            return intel_parse.load_json(data, CACHE_MAX_BYTES)
        except intel_parse.ParseError:
            return None

    def put(self, source, key, entry):
        self._write(self.path(source, key), intel_parse.canonical_bytes(entry))


class MemoryCache:
    """試験と、データ面が決まらないときの一時のキャッシュ（ファイルに書かない）。"""

    def __init__(self, entries=None):
        self.entries = dict(entries or {})

    def get(self, source, key):
        value = self.entries.get((source, key))
        return None if value is None else json.loads(json.dumps(value))

    def put(self, source, key, entry):
        self.entries[(source, key)] = json.loads(json.dumps(entry))


def _query_cache_data(data, _key):
    if not isinstance(data, dict):
        raise intel_parse.ParseError("cache_shape")
    result = intel_parse._parse_query_result({"vulns": data.get("vulns")})
    if result is None or result["next_page_token"] is not None:
        raise intel_parse.ParseError("cache_shape")
    return {"vulns": result["vulns"]}


# ---------------------------------------------------------------- 照会の本体


def _worst_freshness(values):
    values = [value for value in values if value]
    return max(values, key=lambda v: _FRESHNESS_RANK[v]) if values else None


def _oldest(values):
    values = [value for value in values if value]
    return min(values) if values else None


class _QueryRun:
    def __init__(self, fetch, now, sleep, cache, allowed, limits, dest_check, withheld=False):
        self.fetch = fetch
        self.sleep = sleep or (lambda seconds: None)
        self.cache = cache
        # withheld: この版の範囲外で照会しない（Cowork の顧客の資産）。宛先を空にし、全件を未照合にする
        self.withheld = bool(withheld)
        self.allowed = frozenset() if self.withheld else frozenset(intel_parse.DESTINATIONS if allowed is None else allowed)
        self.limits = dict(DEFAULT_LIMITS)
        self.limits.update(limits or {})
        self.dest_check = dest_check
        self.started = now()
        self.started_text = intel_parse.format_timestamp(self.started)
        self.today = self.started.date()
        self.now = now
        self.requests = {dest: 0 for dest in intel_parse.DESTINATIONS}
        self.errors = {dest: {} for dest in intel_parse.DESTINATIONS}
        self.cache_write_errors = 0

    def note_error(self, destination, kind):
        self.errors[destination][kind] = self.errors[destination].get(kind, 0) + 1

    # -------------------------------------------------- 送信

    def send(self, destination, method, url, body, max_bytes):
        if destination not in self.allowed:
            raise FetchError("not_approved")
        if not fixed_url_ok(destination, method, url):
            raise FetchError("policy")
        if self.dest_check is not None and self.dest_check(url) is not True:
            raise FetchError("policy")
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        attempt = 0
        while True:
            attempt += 1
            self.requests[destination] += 1
            wait = self.limits["retry_wait_s"]
            try:
                status, response_headers, data = self.fetch(method=method, url=url, headers=dict(headers), body=body,
                                                            timeout_s=self.limits["timeout_s"], max_bytes=max_bytes)
            except FetchError as exc:
                kind = exc.kind
            except Exception:  # 送信の実体の想定外の失敗は種類だけを残す（本文・traceback を残さない）
                kind = "error"
            else:
                if isinstance(status, bool) or not isinstance(status, int) or not isinstance(data, (bytes, bytearray)):
                    kind = "error"
                elif status == 200:
                    if len(data) > max_bytes:
                        kind = "too_large"
                    else:
                        return bytes(data)
                elif status == 429:
                    kind = "http_429"
                    wait = _retry_after(response_headers, wait)
                elif 500 <= status <= 599:
                    kind = "http_5xx"
                elif 300 <= status <= 399:
                    kind = "redirect"
                else:
                    kind = "http_%d" % status
            if kind in RETRY_KINDS and attempt < self.limits["attempts"] and wait <= self.limits["retry_after_max_s"]:
                self.sleep(wait)
                continue
            self.note_error(destination, kind)
            raise FetchError(kind)

    # -------------------------------------------------- キャッシュ

    def cache_get(self, source, key, validate):
        if self.cache is None:
            return None
        try:
            entry = self.cache.get(source, key)
        except Exception:
            return None
        if (not isinstance(entry, dict) or entry.get("schema") != CACHE_SCHEMA or entry.get("source") != source
                or entry.get("key") != key):
            return None
        fetched = intel_parse.parse_timestamp(entry.get("fetched_at"))
        if fetched is None:
            return None
        age = (self.started - fetched).total_seconds()
        if age < 0:
            return None  # 未来の取得日時は使わない
        try:
            data = validate(entry.get("data"), key)
        except intel_parse.ParseError:
            return None
        return {"data": data, "fetched_at": intel_parse.format_timestamp(fetched), "age_s": age,
                "fresh": age <= CACHE_TTL_S}

    def cache_put(self, source, key, data, data_source):
        if self.cache is None:
            return
        entry = {"schema": CACHE_SCHEMA, "source": source, "key": key, "fetched_at": self.started_text,
                 "data_source": data_source, "data": data}
        try:
            self.cache.put(source, key, entry)
        except Exception:  # キャッシュは補助。書けなくても照会の結果は使う
            self.cache_write_errors += 1

    # -------------------------------------------------- OSV

    def osv_queries(self, deps):
        states = [None] * len(deps)
        stale = {}
        need = []
        for index, dep in enumerate(deps):
            cached = self.cache_get("osv-query", intel_parse.dep_key(dep), _query_cache_data)
            if cached is not None and cached["fresh"]:
                states[index] = {"status": "ok", "vulns": cached["data"]["vulns"], "freshness": "cache_fresh",
                                 "fetched_at": cached["fetched_at"], "age_s": cached["age_s"]}
            else:
                stale[index] = cached
                need.append(index)
        batch = max(1, int(self.limits["osv_batch"]))
        for start in range(0, len(need), batch):
            chunk = need[start:start + batch]
            collector = intel_parse.QueryCollector(len(chunk), self.limits["osv_max_pages"])
            error = None
            while True:
                pending = collector.pending()
                if not pending:
                    break
                body = json.dumps({"queries": [_osv_query(deps[chunk[j]], token) for j, token in pending]},
                                  ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                try:
                    data = self.send(DEST_OSV, "POST", OSV_QUERYBATCH_URL, body, self.limits["max_bytes_querybatch"])
                    results = intel_parse.parse_querybatch(data, len(pending), self.limits["max_bytes_querybatch"])
                except FetchError as exc:
                    error = exc.kind
                    collector.fail(pending)
                    break
                except intel_parse.ParseError as exc:
                    error = exc.detail
                    self.note_error(DEST_OSV, exc.detail)
                    collector.fail(pending)
                    break
                collector.add_page(pending, results)
            for j, index in enumerate(chunk):
                vulns = collector.result(j)
                dep = deps[index]
                if vulns is not None:
                    states[index] = {"status": "ok", "vulns": vulns, "freshness": "fresh",
                                     "fetched_at": self.started_text, "age_s": 0.0}
                    self.cache_put("osv-query", intel_parse.dep_key(dep), {"vulns": vulns}, OSV_QUERYBATCH_URL)
                elif stale.get(index) is not None:
                    cached = stale[index]
                    states[index] = {"status": "ok", "vulns": cached["data"]["vulns"], "freshness": "cache_stale",
                                     "fetched_at": cached["fetched_at"], "age_s": cached["age_s"],
                                     "error": error or "incomplete"}
                else:
                    states[index] = {"status": "failed", "error": error or "incomplete"}
        return states

    def osv_details(self, ids):
        out = {}
        fetched = 0
        for vid in sorted(ids, key=intel_parse.id_sort_key):
            cached = self.cache_get("osv-vuln", vid, intel_parse.sanitize_vuln)
            if cached is not None and cached["fresh"]:
                out[vid] = {"record": cached["data"], "freshness": "cache_fresh", "fetched_at": cached["fetched_at"]}
                continue
            record = None
            if fetched < self.limits["osv_max_details"]:
                fetched += 1
                try:
                    data = self.send(DEST_OSV, "GET", osv_vuln_url(vid), None, self.limits["max_bytes_vuln"])
                    record = intel_parse.parse_vuln(data, vid, self.limits["max_bytes_vuln"])
                except FetchError:
                    record = None
                except intel_parse.ParseError as exc:
                    self.note_error(DEST_OSV, exc.detail)
                    record = None
            else:
                self.note_error(DEST_OSV, "detail_limit")
            if record is not None:
                out[vid] = {"record": record, "freshness": "fresh", "fetched_at": self.started_text}
                self.cache_put("osv-vuln", vid, record, OSV_VULN_URL_PREFIX)
            elif cached is not None:
                out[vid] = {"record": cached["data"], "freshness": "cache_stale", "fetched_at": cached["fetched_at"]}
            else:
                out[vid] = None
        return out

    # -------------------------------------------------- KEV・EPSS

    def kev(self):
        """KEV の状態。取得できず、キャッシュも無ければ None（「未掲載」と読ませない）。"""
        def validate(data, _key):
            return intel_parse.sanitize_kev(data, self.today)

        cached = self.cache_get("kev", "catalog", validate)
        if cached is not None and cached["fresh"]:
            return self._kev_state(cached["data"], cached["fetched_at"], "cache_fresh"), "cache_fresh"
        if DEST_KEV not in self.allowed:
            if cached is not None:
                return self._kev_state(cached["data"], cached["fetched_at"], "cache_stale"), "cache_stale"
            return None, "not_approved"
        try:
            data = self.send(DEST_KEV, "GET", KEV_URL, None, self.limits["max_bytes_kev"])
            doc = intel_parse.parse_kev(data, self.today, self.limits["max_bytes_kev"])
        except FetchError:
            doc = None
        except intel_parse.ParseError as exc:
            self.note_error(DEST_KEV, exc.detail)
            doc = None
        if doc is not None:
            self.cache_put("kev", "catalog", doc, KEV_URL)
            return self._kev_state(doc, self.started_text, "fresh"), "fresh"
        if cached is not None:
            return self._kev_state(cached["data"], cached["fetched_at"], "cache_stale"), "cache_stale"
        return None, "failed"

    @staticmethod
    def _kev_state(doc, fetched_at, freshness):
        return {"doc": doc, "index": intel_parse.kev_index(doc), "fetched_at": fetched_at, "freshness": freshness}

    def epss(self, cves):
        def validate(data, key):
            return intel_parse.sanitize_epss_entry(data, key, self.today)

        out = {}
        stale = {}
        need = []
        for cve in cves:
            cached = self.cache_get("epss", cve, validate)
            if cached is not None and cached["fresh"]:
                out[cve] = dict(cached["data"], fetched_at=cached["fetched_at"], freshness="cache_fresh")
            else:
                stale[cve] = cached
                need.append(cve)
        if need and DEST_EPSS not in self.allowed:
            for cve in need:
                out[cve] = self._epss_fallback(cve, stale.get(cve), "not_approved")
            return out
        batch = max(1, int(self.limits["epss_batch"]))
        for start in range(0, len(need), batch):
            chunk = need[start:start + batch]
            parsed = None
            detail = None
            try:
                data = self.send(DEST_EPSS, "GET", epss_url(chunk), None, self.limits["max_bytes_epss"])
                parsed = intel_parse.parse_epss(data, chunk, self.today, self.limits["max_bytes_epss"])
            except FetchError as exc:
                detail = exc.kind
            except intel_parse.ParseError as exc:
                detail = exc.detail
                self.note_error(DEST_EPSS, exc.detail)
            for cve in chunk:
                entry = parsed.get(cve) if parsed is not None else None
                if entry is not None and entry["status"] in ("ok", "missing"):
                    out[cve] = dict(entry, fetched_at=self.started_text, freshness="fresh")
                    self.cache_put("epss", cve, entry, EPSS_URL)
                else:
                    out[cve] = self._epss_fallback(cve, stale.get(cve),
                                                   entry["detail"] if entry is not None else detail)
        return out

    @staticmethod
    def _epss_fallback(cve, cached, detail):
        if cached is not None:
            return dict(cached["data"], fetched_at=cached["fetched_at"], freshness="cache_stale")
        return {"cve": cve, "status": "unknown", "detail": detail}

    # -------------------------------------------------- まとめ

    def run(self, public, compromised_doc):
        deps = []
        invalid = []
        seen = set()
        for item in public:
            dep = {"ecosystem": item.get("ecosystem"), "name": item.get("name"), "version": item.get("version")}
            if not intel_parse.valid_package(dep["ecosystem"], dep["name"], dep["version"]):
                invalid.append(dep)
                continue
            key = intel_parse.dep_key(dep)
            if key not in seen:
                seen.add(key)
                deps.append(dep)
        deps.sort(key=lambda d: (d["ecosystem"], d["name"], d["version"]))
        if self.withheld:
            states = [{"status": RELEASE_SCOPE_STATUS} for _ in deps]
        elif DEST_OSV in self.allowed:
            states = self.osv_queries(deps)
        else:
            states = [{"status": "not_approved"} for _ in deps]
        ids = set()
        for state in states:
            if state["status"] == "ok":
                ids.update(vuln["id"] for vuln in state["vulns"])
        details = self.osv_details(ids) if ids else {}
        packages = []
        for dep, state in zip(deps, states):
            packages.append(self._package(dep, state, details))
        cves = sorted({cve for pkg in packages for adv in pkg["advisories"] for cve in intel_parse.advisory_cves(adv)},
                      key=intel_parse.id_sort_key)
        kev_state, kev_status = (None, "not_used")
        epss_map = {}
        if cves:
            kev_state, kev_status = self.kev()
            epss_map = self.epss(cves)
        entries = intel_parse.compromised_entries(compromised_doc) if compromised_doc is not None else []
        for pkg in packages:
            annotated = []
            for adv in pkg["advisories"]:
                adv = intel_parse.annotate_exploitation(adv, kev_state, epss_map, self.today)
                adv["compromised"] = intel_parse.match_compromised_ids(entries, [adv["advisory_id"]] + adv["aliases"])
                annotated.append(adv)
            annotated.sort(key=intel_parse.exploitation_sort_key)
            pkg["advisories"] = annotated
        for dep in invalid:
            packages.append({"ecosystem": dep["ecosystem"], "name": dep["name"], "version": dep["version"],
                             "status": "invalid", "advisory_count": None, "advisories": [], "withdrawn_excluded": [],
                             "freshness": None, "fetched_at": None, "age_s": None, "error": "invalid_package",
                             "reasons": ["UNSUPPORTED_FORMAT"]})
        return self._document(packages, kev_state, kev_status, epss_map, cves)

    def _package(self, dep, state, details):
        base = {"ecosystem": dep["ecosystem"], "name": dep["name"], "version": dep["version"]}
        if state["status"] in ("not_approved", RELEASE_SCOPE_STATUS):
            code = "NOT_APPROVED" if state["status"] == "not_approved" else RELEASE_SCOPE_CODE
            base.update({"status": state["status"], "advisory_count": None, "advisories": [], "withdrawn_excluded": [],
                         "freshness": None, "fetched_at": None, "age_s": None, "error": None,
                         "reasons": [code]})
            return base
        if state["status"] == "failed":
            base.update({"status": "failed", "advisory_count": None, "advisories": [], "withdrawn_excluded": [],
                         "freshness": None, "fetched_at": None, "age_s": None, "error": state["error"],
                         "reasons": ["LOOKUP_FAILED"]})
            return base
        records = []
        record_meta = {}
        unavailable = []
        for vuln in state["vulns"]:
            detail = details.get(vuln["id"])
            if detail is None:
                unavailable.append(vuln["id"])
            else:
                records.append(detail["record"])
                record_meta[detail["record"]["id"]] = detail
        advisories, withdrawn = intel_parse.merge_advisories(records, dep["ecosystem"], dep["name"], unavailable)
        for adv in advisories:
            metas = [record_meta[rid] for rid in adv["record_ids"] if rid in record_meta]
            adv["fetched_at"] = _oldest(meta["fetched_at"] for meta in metas)
            adv["freshness"] = _worst_freshness(meta["freshness"] for meta in metas)
            adv["data_source"] = "osv"
            for item in adv["cvss"]:
                meta = record_meta.get(item["source"])
                item["fetched_at"] = meta["fetched_at"] if meta is not None else None
        partial = bool(unavailable)
        base.update({
            "status": "partial" if partial else "ok",
            "advisory_count": len(advisories),
            "advisories": advisories,
            "withdrawn_excluded": withdrawn,
            "freshness": state["freshness"],
            "fetched_at": state["fetched_at"],
            "age_s": state["age_s"],
            "error": state.get("error") if not partial else (state.get("error") or "detail_unavailable"),
            "reasons": ["LOOKUP_FAILED"] if partial else [],
        })
        return base

    def _document(self, packages, kev_state, kev_status, epss_map, cves):
        advisories = [adv for pkg in packages for adv in pkg["advisories"]]
        counts = {
            "packages": len(packages),
            "ok": sum(1 for p in packages if p["status"] == "ok"),
            "partial": sum(1 for p in packages if p["status"] == "partial"),
            "failed": sum(1 for p in packages if p["status"] == "failed"),
            "not_approved": sum(1 for p in packages if p["status"] == "not_approved"),
            "out_of_release_scope": sum(1 for p in packages if p["status"] == RELEASE_SCOPE_STATUS),
            "invalid": sum(1 for p in packages if p["status"] == "invalid"),
            "with_advisories": sum(1 for p in packages if p["advisories"]),
            "advisories": len(advisories),
            "cache_stale": sum(1 for p in packages if p["freshness"] == "cache_stale"),
            "kev_listed": sum(1 for a in advisories if a["kev_status"] == "listed"),
            "kev_unknown": sum(1 for a in advisories if a["kev_status"] == "unknown"),
            "epss_unknown": sum(1 for a in advisories if a["epss_status"] == "unknown"),
            "epss_missing": sum(1 for a in advisories if a["epss_status"] == "missing"),
            "compromised": sum(1 for a in advisories if a["compromised"]),
        }
        reasons = []
        reason_counts = {}
        if counts["out_of_release_scope"]:
            reasons.append(RELEASE_SCOPE_CODE)
            reason_counts[RELEASE_SCOPE_CODE] = counts["out_of_release_scope"]
        if counts["not_approved"]:
            reasons.append("NOT_APPROVED")
            reason_counts["NOT_APPROVED"] = counts["not_approved"]
        if counts["invalid"]:
            reasons.append("UNSUPPORTED_FORMAT")
            reason_counts["UNSUPPORTED_FORMAT"] = counts["invalid"]
        lookup_failed = counts["failed"] + counts["partial"]
        if lookup_failed or counts["kev_unknown"] or counts["epss_unknown"]:
            reasons.append("LOOKUP_FAILED")
            reason_counts["LOOKUP_FAILED"] = lookup_failed
        kev_source = {"destination": DEST_KEV, "requests": self.requests[DEST_KEV], "status": kev_status,
                      "errors": dict(sorted(self.errors[DEST_KEV].items()))}
        if kev_state is not None:
            age, stale = intel_parse.kev_age(kev_state["doc"], self.today)
            kev_source.update({"catalog_version": kev_state["doc"]["catalogVersion"],
                               "date_released": kev_state["doc"]["dateReleased"], "count": kev_state["doc"]["count"],
                               "age_days": age, "stale": stale, "fetched_at": kev_state["fetched_at"]})
        epss_status = {"ok": 0, "missing": 0, "unknown": 0}
        for cve in cves:
            entry = epss_map.get(cve)
            epss_status[entry["status"] if entry is not None else "unknown"] += 1
        return {
            "schema": RESULTS_SCHEMA,
            "created_at": self.started_text,
            "packages": packages,
            "counts": counts,
            "reasons": reasons,
            "reason_counts": reason_counts,
            "sources": {
                "osv": {"destination": DEST_OSV, "requests": self.requests[DEST_OSV],
                        "errors": dict(sorted(self.errors[DEST_OSV].items()))},
                "kev": kev_source,
                "epss": {"destination": DEST_EPSS, "requests": self.requests[DEST_EPSS], "cves": len(cves),
                         "ok": epss_status["ok"], "missing": epss_status["missing"],
                         "unknown": epss_status["unknown"], "errors": dict(sorted(self.errors[DEST_EPSS].items()))},
            },
            "query_summary": {"requests": sum(self.requests.values()),
                              "by_destination": {dest: self.requests[dest] for dest in intel_parse.DESTINATIONS}},
            "cache_write_errors": self.cache_write_errors,
        }


def run_query(public, fetch, now, sleep=None, cache=None, allowed=None, limits=None, dest_check=None,
              compromised_doc=None, withheld=False):
    """公開の依存の一覧（lockfile.collect の public）を照会して、結果の文書を返す。送信はここからだけ行う。

    fetch: Deps.http_fetch の形。now: () -> aware datetime（UTC）。sleep: 再試行の待ち（Deps.sleep）。
    cache: get(source, key)・put(source, key, entry) を持つもの（FileCache・MemoryCache）か None。
    allowed: 送ってよい宛先（approved_destinations の結果）。dest_check: url -> True のときだけ送る（core.netpolicy の判定）。
    withheld: この版の範囲外で照会しない（Cowork の顧客の資産）。何も送らず、全件を未照合（out_of_release_scope）にする。"""
    run = _QueryRun(fetch, now, sleep, cache, allowed, limits, dest_check, withheld)
    return run.run(public, compromised_doc)


def impact_lines(doc):
    """表示の行（影響の件数）。件数は結果の文書の counts と一致させる〔UX-5・AC-29〕。"""
    counts = doc["counts"]
    lines = []
    failed = counts["failed"] + counts["partial"]
    if failed:
        lines.append("%d 件のパッケージが判定不能で、『該当なし』ではありません" % failed)
    if counts.get("out_of_release_scope"):
        lines.append("%d 件のパッケージは照会していません（この版の範囲外。未照合で、『該当なし』ではありません）" % counts["out_of_release_scope"])
    if counts["not_approved"]:
        lines.append("%d 件のパッケージは照会していません（照会の承認がありません）" % counts["not_approved"])
    if counts["kev_unknown"]:
        lines.append("%d 件の助言は KEV の掲載を確かめられず、『未掲載』ではありません" % counts["kev_unknown"])
    if counts["epss_unknown"]:
        lines.append("%d 件の助言は EPSS の値を取得できませんでした" % counts["epss_unknown"])
    if counts["cache_stale"]:
        lines.append("%d 件のパッケージは期限切れのキャッシュ（取得日つき）の結果です" % counts["cache_stale"])
    return lines


# ---------------------------------------------------------------- B19 `intel query --run <R>`

RESULTS_FILE = "intel-results.json"
DEPS_MAX_BYTES = 256 * 1024 * 1024


def results_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), RESULTS_FILE)


def read_deps_doc(deps, run_id):
    """B18 の依存の一覧を読む。送る一覧のハッシュを計算し直して一致を確かめる（書き換えられた一覧を送らない）。"""
    path = lockfile.deps_path(deps, run_id)
    try:
        data = safe_io.read_bytes(path, base=paths.home_base(deps), max_bytes=DEPS_MAX_BYTES, missing_ok=True)
        doc = None if data is None else jsonio.loads(data)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("依存の一覧（intel-deps.json）が読めません", exit_code=12)
    if doc is None:
        raise BBError("依存の一覧がありません（intel lockfiles の後に呼んでください）", exit_code=1)
    if (not isinstance(doc, dict) or doc.get("schema") != lockfile.DEPS_SCHEMA or doc.get("run_id") != run_id
            or not isinstance(doc.get("public"), list) or not all(isinstance(item, dict) for item in doc["public"])):
        raise BBError("依存の一覧の形が違います", exit_code=12)
    if doc.get("list_sha256") != lockfile.list_sha256(doc["public"]):
        raise BBError("依存の一覧が書き換えられています（送る一覧のハッシュが一致しません）", exit_code=12)
    return doc, jsonio.sha256_hex(data)


def read_registered(deps, state, rel_path):
    """判定に効くファイル（plan.json・scope.json）を登録簿と照合して読む。一致しなければ None（使わない〔INV-49〕）。"""
    target_key = state.get("target_key")
    if not target_key:
        return None
    entry = registry.load(deps, target_key)
    if entry is None:
        return None
    obj, status = registry.read_registered(deps, target_key, entry["target_dir"], rel_path)
    return obj if status == registry.FILE_OK and isinstance(obj, dict) else None


def cache_for(deps, state):
    """データ面の cache/intel/ のキャッシュ。データ面が決まっていなければファイルに書かない一時のキャッシュ。"""
    data_root = state.get("data_root")
    if not data_root:
        return MemoryCache(), "memory"
    roots = paths.roots(deps, data_root=data_root, target_realpath=state.get("target_realpath"))

    def read_bytes(path):
        try:
            return safe_io.read_bytes(path, base=data_root, max_bytes=CACHE_MAX_BYTES, missing_ok=True)
        except safe_io.SafeIOError:
            return None

    def write_bytes(path, data):
        safe_io.ensure_dir(os.path.dirname(path), roots)
        safe_io.write_bytes(path, data, roots)

    root = safe_io.to_slash(os.path.join(data_root, "cache", "intel"))
    return FileCache(root, read_bytes, write_bytes), "data_root"


def netpolicy_check():
    """core.netpolicy の宛先の判定を、送る前に通す〔AC-02 (iii)〕。netpolicy の intel_destination_ok(url) -> bool を使う。
    その関数がまだ無い版では None を返し、固定の URL の完全一致（fixed_url_ok）と、default_http_fetch の解決後アドレスの
    全件判定（is_public_address）だけで送る。どちらだったかは結果の文書の netpolicy に残す。"""
    try:
        from core import netpolicy
    except ImportError:
        return None, "unavailable"
    check = getattr(netpolicy, "intel_destination_ok", None)
    if not callable(check):
        return None, "unavailable"

    def dest_check(url):
        try:
            return check(url) is True
        except Exception:  # 判定の失敗は送らない側
            return False

    return dest_check, "checked"


def surface_of(state, deps=None):
    """B03 の面の判定の記録（state.json の surface。surface.decide の結果）の (面の名前, 基点の種類)。無ければ NO_SURFACE。
    deps を渡すと、起動した python の venv の場所から求めた基点の種類（core/paths.py の base_kind）も見て、記録とどちらかが work
    なら work にする（probe.surface_of と同じ規則）"""
    record = state.get("surface") if isinstance(state, dict) else None
    if isinstance(record, dict) and not schema.validate(record, schema.SURFACE_RECORD):
        name, base = record["name"], record["base"]
    else:
        name, base = NO_SURFACE
    if deps is not None and paths.base_kind(deps) == "work":
        base = "work"
    return name, base


def is_cowork(state, deps=None):
    """Cowork の実行か（面が cowork か基点が work。core/surface.py の dynamic_allowed・customer_lookup_allowed と同じ分け方）"""
    name, base = surface_of(state, deps)
    return name == "cowork" or base == "work"


def customer_asset(deps, state, scope_doc):
    """顧客の資産か（登録簿の対象の資産の区分か、登録簿と照合した scope.json の値のどちらかが customer なら真）"""
    if isinstance(scope_doc, dict) and scope_doc.get("asset_class") == "customer":
        return True
    target_key = state.get("target_key")
    entry = registry.load(deps, target_key) if target_key else None
    return isinstance(entry, dict) and entry.get("asset_class") == "customer"


def customer_withheld(deps, state, scope_doc):
    """顧客の資産の照会をこの版の範囲外として行わないか（判定は core/surface.py の customer_lookup_allowed。面の表を読めなければ
    SurfaceError〔終了コード 1〕で、送らない）"""
    if not customer_asset(deps, state, scope_doc):
        return False
    name, base = surface_of(state, deps)
    return not surface.customer_lookup_allowed(surface.load_profiles(), name, base)


def withheld_stop(doc):
    """照会しなかった理由の 3 要素（OUT_OF_RELEASE_SCOPE の細目 egress_tls_relay）"""
    count = doc["counts"].get("out_of_release_scope", 0)
    return reasons_mod.book().stop(RELEASE_SCOPE_CODE, impact=EGRESS_HOLD_IMPACT % count, detail=EGRESS_DETAIL, next_extra=EGRESS_HOLD_NEXT)


def main(argv, deps=None):
    """B19。B18 の一覧の公開の依存だけを照会し、作業フォルダの tmp/intel-results.json に結果を書いて封筒を出す。"""
    deps = deps_mod.ensure(deps)
    run_id = lockfile.run_argument(argv, "query")
    state = window.load_state(deps, run_id)
    deps_doc, deps_sha256 = read_deps_doc(deps, run_id)
    plan = read_registered(deps, state, "runs/%s/plan.json" % run_id)
    scope = read_registered(deps, state, "scope.json")
    attended = state.get("attended") if isinstance(state.get("attended"), dict) else {}
    allowed, refusal = approved_destinations((plan or {}).get("intel"), deps_doc["list_sha256"],
                                             (scope or {}).get("intel_preapproval"), run_id, attended.get("value"))
    withheld = customer_withheld(deps, state, scope)
    if withheld:
        # この版の範囲外として何も送らない（承認によらない。approval の送ってよい宛先も空にし、送らなかった理由を書く）
        allowed, refusal = frozenset(), RELEASE_SCOPE_CODE
    network = (scope or {}).get("network")
    network = network if isinstance(network, dict) else {}
    proxy, _proxy_invalid = _parse_proxy(network.get("proxy"))
    fetch = deps.http_fetch if deps.http_fetch is not None else default_http_fetch(network, deps.resolver)
    cache, cache_kind = cache_for(deps, state)
    dest_check, netpolicy_status = netpolicy_check()
    try:
        compromised = knowledge.load("compromised")
    except BBError:
        compromised = None
    doc = run_query(deps_doc["public"], fetch, deps.now, deps.sleep, cache, allowed, None, dest_check, compromised,
                    withheld=withheld)
    doc.update({
        "run_id": run_id,
        "deps_sha256": deps_sha256,
        "list_sha256": deps_doc["list_sha256"],
        "approval": {"allowed": sorted(allowed), "refusal": refusal},
        "release_scope": {"code": RELEASE_SCOPE_CODE, "detail": EGRESS_DETAIL} if withheld else None,
        "via_proxy": proxy is not None,
        "netpolicy": netpolicy_status,
        "cache": cache_kind,
    })
    out_path = results_path(deps, run_id)
    safe_io.write_json(out_path, doc, paths.roots(deps))
    display = impact_lines(doc)
    stop = None
    if withheld:
        stop = withheld_stop(doc)
        display += [EGRESS_HOLD_LINE] + reasons_mod.display_lines(stop)
    if "LOOKUP_FAILED" in doc["reasons"] and is_cowork(state, deps):
        display.append(COWORK_EGRESS_LINE)
    if proxy is not None:
        display.append("プロキシ経由: 解決後アドレスの検査なし")
    data = {
        "results_file": safe_io.to_slash(out_path),
        "counts": doc["counts"],
        "reason_counts": doc["reason_counts"],
        "lookup_failed": doc["reason_counts"].get("LOOKUP_FAILED", 0),
        "query_summary": doc["query_summary"],
        "approval": doc["approval"],
        "release_scope": doc["release_scope"],
        "via_proxy": doc["via_proxy"],
        "netpolicy": netpolicy_status,
    }
    env = output.envelope("intel query", run_id, 0, stop=stop, reasons=doc["reasons"], display=display, data=data)
    return output.emit(env)
