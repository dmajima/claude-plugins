# 動的確認の唯一の送信路（08-impl-contracts の 0.3・2.3・3.2 の B26・4.4・5.7・5.9、SC-3・SC-4・SC-5・SC-6・SC-7・SC-12・
# SC-13・SC-21、AC-06・AC-07・AC-08・AC-10・AC-11・AC-17・AC-47、INV-02・INV-05〜09・INV-21・INV-26〜29・INV-33）
# B26 `probe run --run <R> --plan-hash <H> --nonce <N>`。条件が 1 つでも欠ければ送らない（fail-closed）
# - 最初に面の関門（probe.surface_gate。Cowork は 0.1.0 では送らない。U12・LD-119 の (1)。細目 cowork_dynamic）
# - 送る前に全部を確かめる: 停止ファイル（2 か所）・計画と承認の束縛（今の計画ダイジェスト・使い捨て・計画より後で新しい）・
#   範囲と資産区分（顧客は送らない）・環境区分（local・staging だけ）・対話・承諾・握手（local 以外は発行の記録と witness
#   の両方）・Bash の timeout（next の timeout_ms 以上）・対象単位のロック
# - 各要求の前: 停止ファイル（2 か所）・期限（予定所要 + 60 秒。上限 540 秒。Bash の timeout より先に終わる）・間隔
#   （staging 2 秒・local 0.2 秒以上。共有のレートの状態を含む）・宛先（名前解決の後の全アドレスが範囲の中。判定した
#   アドレスに接続し、解決し直さない）・記録の先行書き込み（intent を fsync。書けなければ送らない）
# - 送るのは GET・HEAD だけ（ほかのメソッドの経路を持たない）。本文・認証の情報・Cookie を送らない。リダイレクトを追わない
#   （3xx はそのまま応答として扱う）。SNI と証明書の検証は元の名前。プロキシは使わない（範囲に proxy があれば送らない）
# - 応答本文は保存せず、標準出力に返さない。導出値（derived）だけを実行記録と probe-results.json に残す
# - 再現の判定（LD-55）: probe がクラスごとに verdict（reproduced・not_reproduced・inconclusive）を決めて derived に入れる。
#   受動（HEADERS・COOKIE・TLS）は derive の規則か観点 ID、能動（U10 の 6 クラス。AUTHZ は 0.1.x で送らない）は計画の
#   要求のクエリの値の目印と観察の署名（references/safety/observe-signatures.json）。SQL 注入の比較は同じ指摘の 4 件
#   （derive が役割）がそろってから同じ verdict を 4 行に書く。前提の崩れは precondition と inconclusive
# - 計画の要求はそのまま送る（URL・値を作り直さない）。ヘッダ注入の確認だけは、クエリの値の中の符号化した改行を除いた写しで
#   宛先を判定する（netpolicy はクエリの値の制御文字を拒むため。送るのは元の URL）
# - 版の要求（finding_id なし・kind が version か確認クラスが VERSION）は環境の version_source で derived.version_id を取る
# - 遮断器（breaker.py）で止める。止めた後は送らず、自動で再開しない。遮断されても回避しない
# ネットワークの API を import するのはこのモジュールだけ（INV-39）。既定の送信の実体は socket・ssl・http.client で、
# 試験は Deps.transport・Deps.resolver・時計を差し替えて実際の通信をしない（7.2）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import http.client
import os
import re
import socket
import ssl
import time
import urllib.parse
from datetime import datetime, timezone

import probe
import scope as scope_common
from core import BBError, fixedtext, jsonio, knowledge, netpolicy, output, paths, reasons, safe_io, schema
from core import deps as deps_mod
from probe import breaker, witness
from runlog import run_log
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard

REQUEST_TIMEOUT_S = netpolicy.REQUEST_TIMEOUT_S
MAX_BODY_BYTES = 1024 * 1024
MAX_ADDRESS_ATTEMPTS = 4
LOCK_STALE_S = 600
RATE_SCHEMA = "bb.rate/1"
RECORD_MAX_BYTES = 65536
PRODUCTION_RESOLVE_MAX = 16
USER_AGENT = "bug-bounty-plugin/%s (+https://github.com/dmajima/claude-plugins)"
OWNERSHIP_CLASS = probe.OWNERSHIP_CLASS
OWNERSHIP_ITEM_ID = "i0000"

# 確認クラスごとの既定の導出（plan の requests[].derive が null のとき）
DERIVE_DEFAULTS = {
    "DYN-P-HEADERS": "headers",
    "DYN-P-COOKIE": "cookies",
    "DYN-P-TLS": "tls",
    "DYN-P-DIRLIST": "dirlist",
    "DYN-A-REDIRECT": "location",
    "DYN-A-ERROR": "error_markers",
    "DYN-A-XSS-REFL": "reflection",
    "DYN-A-PATH": "fingerprint",
    "DYN-A-SQLI-CMP": "fingerprint",
    "DYN-A-HDRINJ": "fingerprint",
    "DYN-A-AUTHZ": "status_only",
    OWNERSHIP_CLASS: "ownership_token",
}
DERIVE_IDS = ("headers", "cookies", "tls", "dirlist", "location", "error_markers", "reflection", "fingerprint", "status_only", "ownership_token")

# 能動の確認（U10・LD-54 の (3)）。要求は B24 が作った計画の URL をそのまま送り、probe は応答を観察して再現を判定する
# （送る値を probe で作り直さない）。目印は要求のクエリの値から読む: XSS は < " ' を含む値、REDIRECT は .invalid で
# 終わるホストの URL の値、HDRINJ は値の中の改行の後の「名前: 値」。ERROR と PATH は観察の署名
# （references/safety/observe-signatures.json）。SQLI-CMP は同じ指摘の 4 件（derive が役割）を比べる
ACTIVE_OBSERVE = {
    "DYN-A-XSS-REFL": "xss",
    "DYN-A-REDIRECT": "redirect",
    "DYN-A-HDRINJ": "hdrinj",
    "DYN-A-ERROR": "error",
    "DYN-A-SQLI-CMP": "sqli",
    "DYN-A-PATH": "path",
}
# 0.1.0 では送らない確認クラス（U10: 認可は 0.1.x）
RELEASE_EXCLUDED_CLASSES = ("DYN-A-AUTHZ",)
SQLI_CLASS = "DYN-A-SQLI-CMP"
SQLI_ROLES = ("sqli_original", "sqli_original_repeat", "sqli_true", "sqli_false")
HDRINJ_CLASS = "DYN-A-HDRINJ"
# 版の識別子を取る要求（LD-55 の (2)。finding_id なし。kind が version か、確認クラスが VERSION）
VERSION_CLASS = "VERSION"
# derive が null のときの受動のクラスの既定の判断の規則（COOKIE の観点はどちらもセッションの Cookie の Secure）
CLASS_DEFAULT_RULES = {"DYN-P-COOKIE": "cookie_secure"}

# 再現の判断の規則（ledger/judge.py が読む verdict。plan の requests[].derive に規則の ID か観点 ID を入れる。
# どちらでもないとき〔確認クラスの ID・表に無い観点〕は inconclusive。対象を特定できない観点〔VP-CFG-04 など〕と、
# 観測できないもの〔TLS の古い版が残っているか〕を規則にしない。非再現を修正の証拠にするかは judge が決める）
VERDICT_RULES = (
    "frame_protection",
    "csp_present",
    "hsts_present",
    "nosniff",
    "server_version_hidden",
    "cookie_secure",
    "cookie_httponly",
    "https_valid",
)
VIEWPOINT_RULES = {
    "VP-ASW-09": "frame_protection",
    "VP-ASW-05": "csp_present",
    "VP-ASW-04": "cookie_secure",
    "VP-WHC-K": "cookie_secure",
    "VP-IPA20-07": "https_valid",
}
# 2xx でだけ判断する規則（エラーやリダイレクトの応答のヘッダは表示する頁の設定と限らない）
RULES_NEED_2XX = ("frame_protection", "csp_present", "nosniff")
VERDICTS = ("reproduced", "not_reproduced", "inconclusive")
_VERSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,127}")
_QUANTIFIED_GROUP = re.compile(r"\)[*+?{]")
_QUANTIFIER = re.compile(r"(?<![\\(])[*+?]|(?<!\\)\{[0-9]")
VERSION_TEXT_MAX = 128
VERSION_QUANTIFIERS_MAX = 3

_MIME = re.compile(r"[a-z0-9][a-z0-9.+-]{0,63}/[a-z0-9][a-z0-9.+-]{0,63}")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_SAFE_NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}")
_HEADER_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_VERSION_LIKE = re.compile(r"[0-9]+[.][0-9]+")
_MAX_AGE = re.compile(r"max-age\s*=\s*\"?([0-9]{1,12})", re.IGNORECASE)
_SCHEME_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{0,31}:")
REFERRER_TOKENS = (
    "no-referrer",
    "no-referrer-when-downgrade",
    "origin",
    "origin-when-cross-origin",
    "same-origin",
    "strict-origin",
    "strict-origin-when-cross-origin",
    "unsafe-url",
)
# 一覧表示らしい応答の目印（初版。照合は本文の先頭を小文字にしたものへの部分一致。値は残さない）
LISTING_MARKERS = (
    ("index_of_title", "<title>index of /"),
    ("index_of_heading", "<h1>index of /"),
    ("directory_listing_for", "directory listing for /"),
    ("to_parent_directory", "[to parent directory]"),
)
SCAN_WINDOW_BYTES = 65536
_ENCODED_NEWLINE = re.compile(r"%0[dDaA]")
_AUTHORITY = re.compile(r"([A-Za-z][A-Za-z0-9+.-]{0,31}):?//([^/?#\\]*)")
_INJECTED_NAME = re.compile(r"[A-Za-z0-9-]{1,64}")
SPECIAL_CHARS = ("<", ">", '"', "'")
MAX_PARAMS = 16
MAX_COOKIES = 32
MAX_HEADER_NAMES = 64


class TransportError(Exception):
    """送信の失敗の種類（method・address・scheme・connect・timeout・tls・tls_verify・tls_config・protocol・error）。本文を持たない"""

    def __init__(self, kind):
        Exception.__init__(self, kind)
        self.kind = kind


class Request(object):
    """1 回の送信。address は判定した IP（名前を解決し直さない）。target はパスとクエリ"""

    __slots__ = ("method", "scheme", "host", "port", "target", "address", "headers", "timeout_s", "max_bytes")

    def __init__(self, method, scheme, host, port, target, address, headers, timeout_s=REQUEST_TIMEOUT_S, max_bytes=MAX_BODY_BYTES):
        self.method = method
        self.scheme = scheme
        self.host = host
        self.port = port
        self.target = target
        self.address = address
        self.headers = dict(headers)
        self.timeout_s = timeout_s
        self.max_bytes = max_bytes


class Response(object):
    """応答（本文は導出のためだけに持ち、保存も表示もしない）。tls は https のときの接続の情報"""

    __slots__ = ("status", "headers", "body", "truncated", "tls")

    def __init__(self, status, headers, body=b"", truncated=False, tls=None):
        self.status = status
        self.headers = list(headers)
        self.body = bytes(body or b"")
        self.truncated = bool(truncated)
        self.tls = tls


# ---- 送信の実体（既定）----


def default_resolver(host, port):
    """Deps.resolver の既定の実体（名前解決。重複を除いた順の列）"""
    out = []
    for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        address = info[4][0]
        if address not in out:
            out.append(address)
    return out


def default_connector(address, port, timeout):
    """判定したアドレスへの接続（IP の直書きだけを渡すので名前解決は起きない）"""
    return socket.create_connection((address, port), timeout)


def tls_context(ca_file=None):
    """証明書を検証する TLS の設定（検証を外す経路を持たない。範囲の tls_verify が false でも外さない）。TLS 1.2 以上"""
    if isinstance(ca_file, str) and ca_file:
        context = ssl.create_default_context(cafile=ca_file)
    else:
        context = ssl.create_default_context()
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _set_timeout(sock, seconds):
    if sock is None:
        return
    try:
        sock.settimeout(max(0.05, seconds))
    except (OSError, AttributeError):
        pass


def _short_token(value):
    return value if isinstance(value, str) and _TOKEN.fullmatch(value) else None


def _tls_info(sock):
    """接続の版・暗号スイート・証明書の期限（取れなければ None）"""
    try:
        version = sock.version()
        cipher = sock.cipher()
        cert = sock.getpeercert()
    except (OSError, ValueError, AttributeError):
        return None
    not_after = None
    if isinstance(cert, dict) and isinstance(cert.get("notAfter"), str):
        try:
            not_after = int(ssl.cert_time_to_seconds(cert["notAfter"]))
        except (ValueError, OverflowError):
            not_after = None
    bits = cipher[2] if isinstance(cipher, tuple) and len(cipher) > 2 and isinstance(cipher[2], int) else None
    return {
        "version": _short_token(version),
        "cipher": _short_token(cipher[0]) if isinstance(cipher, tuple) and cipher else None,
        "bits": bits,
        "not_after_epoch": not_after,
    }


def _read_body(response, request, sock, deadline, clock):
    """本文を上限まで読む（超えた分は読まずに切る）。1 要求の待ちの上限を過ぎたら timeout"""
    if request.method == "HEAD":
        return b"", False
    chunks = []
    total = 0
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            raise TransportError("timeout")
        _set_timeout(sock, remaining)
        want = min(65536, request.max_bytes + 1 - total)
        if want <= 0:
            break
        chunk = response.read(want)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    data = b"".join(chunks)
    if len(data) > request.max_bytes:
        return data[: request.max_bytes], True
    return data, False


def default_transport(ca_file=None, connector=None, context=None, clock=None):
    """Deps.transport の既定の実体を作る。send(Request) -> Response。失敗は TransportError(種類)。
    connector(address, port, timeout) と context（TLS の設定）と clock（単調な時計）は試験で差し替える"""
    connect = connector or default_connector
    monotonic = clock or time.monotonic
    holder = [context] if context is not None else []

    def tls():
        if not holder:
            try:
                holder.append(tls_context(ca_file))
            except (OSError, ValueError, ssl.SSLError):
                raise TransportError("tls_config")
        return holder[0]

    def send(request):
        if request.method not in netpolicy.METHODS:
            raise TransportError("method")
        if netpolicy.parse_address(request.address) is None:
            raise TransportError("address")
        if request.scheme not in ("http", "https"):
            raise TransportError("scheme")
        deadline = monotonic() + request.timeout_s
        state = {"connected": False}

        def create_connection(_address, timeout=None, source_address=None):
            sock = connect(request.address, request.port, request.timeout_s)
            state["connected"] = True
            return sock

        if request.scheme == "https":
            conn = http.client.HTTPSConnection(request.host, request.port, timeout=request.timeout_s, context=tls())
        else:
            conn = http.client.HTTPConnection(request.host, request.port, timeout=request.timeout_s)
        # 判定したアドレスに接続する（http.client が名前を解決し直さないように接続の関数を差し替える）。SNI と Host は元の名前
        conn._create_connection = create_connection
        try:
            try:
                conn.request(request.method, request.target, headers=request.headers)
                sock = conn.sock
                info = _tls_info(sock) if request.scheme == "https" else None
                _set_timeout(sock, deadline - monotonic())
                response = conn.getresponse()
                status = response.status
                headers = [(str(name), str(value)) for name, value in response.getheaders()]
                body, truncated = _read_body(response, request, sock, deadline, monotonic)
            finally:
                conn.close()
        except TransportError:
            raise
        except socket.timeout:
            raise TransportError("timeout")
        except ssl.SSLCertVerificationError:
            raise TransportError("tls_verify")
        except ssl.SSLError:
            raise TransportError("tls")
        except http.client.HTTPException:
            raise TransportError("protocol")
        except OSError:
            raise TransportError("protocol" if state["connected"] else "connect")
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            raise TransportError("protocol")
        return Response(status, headers, body, truncated, info)

    return send


# ---- 導出（応答から判定に要る特徴だけを取り出す。本文とヘッダの値そのものは残さない）----


def _first(hmap, name):
    values = hmap.get(name) or []
    return values[0] if values else None


def content_type_of(hmap):
    """(mime, charset)。形の外の値は other"""
    value = _first(hmap, "content-type")
    if value is None:
        return None, None
    parts = value.split(";")
    mime = parts[0].strip().lower()
    mime = mime if _MIME.fullmatch(mime) else "other"
    charset = None
    for part in parts[1:]:
        key, sep, item = part.partition("=")
        if sep and key.strip().lower() == "charset":
            item = item.strip().strip('"').lower()
            charset = item if _TOKEN.fullmatch(item) else "other"
    return mime, charset


def _base(kind, response, hmap):
    mime, _charset = content_type_of(hmap)
    return {"kind": kind, "bytes": len(response.body), "truncated": response.truncated, "content_type": mime}


def _text(body, limit=SCAN_WINDOW_BYTES):
    return bytes(body[:limit]).decode("latin-1").lower()


def _header_summary(value):
    if value is None:
        return {"present": False, "version_like": None, "sha256": None}
    return {"present": True, "version_like": bool(_VERSION_LIKE.search(value)), "sha256": jsonio.sha256_hex(value)}


def derive_headers(response, hmap):
    security = {}
    csp = hmap.get("content-security-policy") or []
    security["content-security-policy"] = {
        "present": bool(csp),
        "count": len(csp),
        "frame_ancestors": any("frame-ancestors" in value.lower() for value in csp) if csp else None,
        "sha256": jsonio.sha256_hex("\n".join(csp)) if csp else None,
    }
    xfo = _first(hmap, "x-frame-options")
    if xfo is None:
        xfo_value = None
    else:
        token = xfo.strip().lower()
        xfo_value = token if token in ("deny", "sameorigin") else "other"
    security["x-frame-options"] = {"present": xfo is not None, "value": xfo_value}
    hsts = _first(hmap, "strict-transport-security")
    max_age = None
    if hsts is not None:
        match = _MAX_AGE.search(hsts)
        max_age = int(match.group(1)) if match else None
    security["strict-transport-security"] = {
        "present": hsts is not None,
        "max_age": max_age,
        "include_subdomains": "includesubdomains" in hsts.lower() if hsts is not None else None,
        "preload": "preload" in hsts.lower() if hsts is not None else None,
    }
    xcto = _first(hmap, "x-content-type-options")
    security["x-content-type-options"] = {"present": xcto is not None, "nosniff": xcto.strip().lower() == "nosniff" if xcto is not None else None}
    referrer = _first(hmap, "referrer-policy")
    referrer_value = None
    if referrer is not None:
        tokens = [token.strip().lower() for token in referrer.split(",") if token.strip()]
        known = [token for token in tokens if token in REFERRER_TOKENS]
        referrer_value = known[-1] if known else "other"
    security["referrer-policy"] = {"present": referrer is not None, "value": referrer_value}
    security["permissions-policy"] = {"present": bool(hmap.get("permissions-policy"))}
    mime, charset = content_type_of(hmap)
    security["content-type"] = {"present": mime is not None, "mime": mime, "charset": charset}
    security["server"] = _header_summary(_first(hmap, "server"))
    security["x-powered-by"] = _header_summary(_first(hmap, "x-powered-by"))
    return {"security": security}


def cookie_name(value):
    """Set-Cookie の値の Cookie の名前（最初の ; の前の、= の前。前後の空白を除く。値は返さない）"""
    return value.partition(";")[0].split("=", 1)[0].strip()


def derive_cookies(response, hmap):
    out = []
    values = hmap.get("set-cookie") or []
    for value in values[:MAX_COOKIES]:
        _head, _sep, rest = value.partition(";")
        name = cookie_name(value)
        attrs = {}
        for part in rest.split(";"):
            key, sep, item = part.partition("=")
            key = key.strip().lower()
            if key:
                attrs[key] = item.strip().lower() if sep else ""
        samesite = attrs.get("samesite")
        if samesite is not None:
            samesite = samesite if samesite in ("strict", "lax", "none") else "other"
        out.append(
            {
                "name": name if _SAFE_NAME.fullmatch(name) else None,
                "name_sha256": jsonio.sha256_hex(name),
                "secure": "secure" in attrs,
                "httponly": "httponly" in attrs,
                "samesite": samesite,
                "has_expiry": "expires" in attrs or "max-age" in attrs,
                "domain_present": "domain" in attrs,
                "path_present": "path" in attrs,
            }
        )
    return {"cookies": out, "count": len(values)}


def derive_tls(response, scheme, now):
    info = response.tls
    if scheme != "https" or not isinstance(info, dict):
        return {"scheme": scheme, "tls": None}
    not_after = info.get("not_after_epoch")
    date = None
    days_left = None
    if isinstance(not_after, int):
        try:
            moment = datetime.fromtimestamp(not_after, timezone.utc)
            date = moment.date().isoformat()
            days_left = (moment.date() - now.astimezone(timezone.utc).date()).days
        except (OverflowError, OSError, ValueError):
            date = None
    return {
        "scheme": scheme,
        "tls": {"version": info.get("version"), "cipher": info.get("cipher"), "bits": info.get("bits"), "not_after": date, "days_left": days_left},
    }


def derive_dirlist(response):
    text = _text(response.body, 16384)
    for signature, marker in LISTING_MARKERS:
        if marker in text:
            return {"listing_like": True, "signature": signature}
    return {"listing_like": False, "signature": None}


def classify_location(value, target):
    """遷移先の種類（same_origin・other_origin・relative・non_http・invalid）。値は残さない"""
    if value is None:
        return None
    value = value.strip()
    if value == "" or len(value) > 4096 or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        return "invalid"
    if value.startswith("//") or value.startswith("\\\\") or value.startswith("/\\") or value.startswith("\\/"):
        # スキームを省いた別の宛先（ブラウザは同じスキームの別のホストとして扱う）
        absolute = target.scheme + ":" + value.replace("\\", "/")
    elif _SCHEME_PREFIX.match(value):
        if not value.lower().startswith(("http:", "https:")):
            return "non_http"
        absolute = value
    else:
        return "relative"
    try:
        other = netpolicy.parse_url(absolute)
    except netpolicy.UrlRejected:
        # 厳密に読めない絶対 URL は、同じ宛先と確かめられないので別の宛先として扱う（安全側）
        return "other_origin"
    if (other.scheme, other.host, other.port) == (target.scheme, target.host, target.port):
        return "same_origin"
    return "other_origin"


def meta_refresh_url(text):
    """本文（小文字にしたもの）の meta refresh の遷移先の文字列（url= が無ければ空文字、meta refresh が無ければ None）。
    タグの中だけを、長さを限って調べる"""
    start = 0
    for _ in range(32):
        index = text.find("<meta", start)
        if index < 0:
            return None
        end = text.find(">", index, index + 1024)
        tag = text[index : end if end >= 0 else index + 1024]
        start = index + 5
        if "http-equiv" not in tag or "refresh" not in tag:
            continue
        position = tag.find("url=")
        if position < 0:
            return ""
        rest = tag[position + 4 :].lstrip(" '\"")
        stop = len(rest)
        for ch in ("'", '"', " ", ";"):
            found = rest.find(ch)
            if 0 <= found < stop:
                stop = found
        return rest[:stop]
    return None


def _meta_refresh(text, target):
    """本文の meta refresh の遷移先の種類（無ければ None）"""
    value = meta_refresh_url(text)
    if value is None:
        return None
    return classify_location(value, target) if value else "invalid"


def derive_location(response, hmap, target):
    location = _first(hmap, "location")
    kind = classify_location(location, target) if location is not None else None
    meta = _meta_refresh(_text(response.body, 16384), target)
    return {"location": {"present": location is not None, "kind": kind}, "meta_refresh": {"present": meta is not None, "kind": meta}}


def derive_error_markers(response, observe=None):
    """エラーの詳細の露出の署名（references/safety/observe-signatures.json の error）に当たった ID"""
    observe = observe or breaker.load_observe()
    found = observe.hits("error", response.body)
    return {"markers": found, "count": len(found)}


def _escaped_forms(value):
    base = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return [
        base.replace('"', "&quot;").replace("'", "&#x27;"),
        base.replace('"', "&quot;").replace("'", "&#39;"),
        base.replace('"', "&#34;").replace("'", "&#39;"),
    ]


def derive_reflection(response, target):
    """クエリの値が本文にそのまま出たか（raw）・HTML のエスケープをして出たか（escaped）。値は残さない"""
    text = bytes(response.body).decode("utf-8", "replace")
    params = []
    for part in (target.query.split("&") if target.query else [])[:MAX_PARAMS]:
        key, _sep, raw = part.partition("=")
        value = urllib.parse.unquote_plus(raw)
        special = any(ch in value for ch in SPECIAL_CHARS)
        shown = urllib.parse.unquote_plus(key)
        params.append(
            {
                "key": shown if _SAFE_NAME.fullmatch(shown) else None,
                "key_sha256": jsonio.sha256_hex(shown),
                "special": special,
                "raw": (value in text) if len(value) >= 3 else None,
                "escaped": any(form in text for form in _escaped_forms(value)) if special else None,
            }
        )
    return {"params": params}


def _header_names(response):
    names = []
    for name, _value in response.headers:
        lowered = name.strip().lower()
        if _HEADER_NAME.fullmatch(lowered) and lowered not in names:
            names.append(lowered)
    return sorted(names)[:MAX_HEADER_NAMES]


def derive_fingerprint(response):
    return {"sha256": jsonio.sha256_hex(response.body), "header_names": _header_names(response)}


def derive_status_only(response):
    return {"sha256": jsonio.sha256_hex(response.body)}


def is_version_request(item):
    """版の識別子を取る要求か（LD-55 の (2)。finding_id が無く、kind が version か確認クラスが VERSION）"""
    return item.get("finding_id") is None and (item.get("kind") == "version" or item.get("check_class") == VERSION_CLASS)


def derive_id(item):
    """要求の導出の ID（plan の derive。無い・一覧の外は確認クラスの既定。所有確認の要求は常に ownership_token、
    版の要求は常に version で、ほかの要求にこの 2 つは使わない）"""
    check_class = item.get("check_class")
    if check_class == OWNERSHIP_CLASS:
        return "ownership_token"
    if is_version_request(item):
        return "version"
    value = item.get("derive")
    if value in DERIVE_IDS and value != "ownership_token":
        return value
    return DERIVE_DEFAULTS.get(check_class, "status_only")


def derive(kind, response, target, now, observe=None):
    """kind の導出値（共通の bytes・truncated・content_type つき）。ownership_token と version は呼び手が値を足す"""
    hmap = breaker.header_map(response.headers)
    out = _base(kind, response, hmap)
    if kind == "headers":
        out.update(derive_headers(response, hmap))
    elif kind == "cookies":
        out.update(derive_cookies(response, hmap))
    elif kind == "tls":
        out.update(derive_tls(response, target.scheme, now))
    elif kind == "dirlist":
        out.update(derive_dirlist(response))
    elif kind == "location":
        out.update(derive_location(response, hmap, target))
    elif kind == "error_markers":
        out.update(derive_error_markers(response, observe))
    elif kind == "reflection":
        out.update(derive_reflection(response, target))
    elif kind == "fingerprint":
        out.update(derive_fingerprint(response))
    elif kind in ("status_only", "ownership_token"):
        out.update(derive_status_only(response) if kind == "status_only" else {})
    return out


# ---- 再現の判断と版の識別子（ledger/judge.py の classify_dynamic・版確認が読む欄）----


def verdict_rule(item):
    """受動の要求の判断の規則（derive が規則の ID ならそれ、観点 ID なら対応の規則、null ならクラスの既定、
    どれでもなければ None = inconclusive）"""
    value = item.get("derive")
    if value in VERDICT_RULES:
        return value
    if value in VIEWPOINT_RULES:
        return VIEWPOINT_RULES[value]
    if value is None:
        return CLASS_DEFAULT_RULES.get(item.get("check_class"))
    return None


def status_precondition(status):
    """状態コードから分かる前提の崩れ（(verdict, precondition) か None）。404・410 は経路が無い、401・403 は認証の要る経路
    （0.1.0 の probe は認証の情報を送らない。ログインは状態を変える要求〔POST〕が要る）"""
    if status in (404, 410):
        return "inconclusive", "route_gone"
    if status in (401, 403):
        return "inconclusive", "needs_state_change"
    return None


def _missing_attr(cookies, attr):
    for value in cookies:
        attrs = [part.strip().split("=", 1)[0].strip().lower() for part in value.split(";")[1:]]
        if attr not in attrs:
            return True
    return False


def judge_rule(rule, response, hmap, target, observe_name=None):
    """受動の要求の (verdict, precondition)。決められないときは inconclusive（非再現を修正の証拠にしない側）。
    observe_name は要求の観察する名前（B24 の要求の欄。いまは DYN-P-COOKIE の Cookie の名前だけ。LD-59 の (2)）"""
    status = response.status
    pre = status_precondition(status)
    if pre is not None:
        return pre
    if rule is None or not 200 <= status <= 399:
        return "inconclusive", None
    if rule in RULES_NEED_2XX and not 200 <= status <= 299:
        return "inconclusive", None
    if rule == "frame_protection":
        xfo = (_first(hmap, "x-frame-options") or "").strip().lower()
        csp = " ".join(hmap.get("content-security-policy") or []).lower()
        return ("not_reproduced" if xfo in ("deny", "sameorigin") or "frame-ancestors" in csp else "reproduced"), None
    if rule == "csp_present":
        return ("not_reproduced" if hmap.get("content-security-policy") else "reproduced"), None
    if rule == "hsts_present":
        if target.scheme != "https":
            return "inconclusive", None
        hsts = _first(hmap, "strict-transport-security")
        match = _MAX_AGE.search(hsts) if hsts is not None else None
        return ("not_reproduced" if match and int(match.group(1)) > 0 else "reproduced"), None
    if rule == "nosniff":
        xcto = (_first(hmap, "x-content-type-options") or "").strip().lower()
        return ("not_reproduced" if xcto == "nosniff" else "reproduced"), None
    if rule == "server_version_hidden":
        shown = any(_VERSION_LIKE.search(value) for name in ("server", "x-powered-by") for value in hmap.get(name) or [])
        return ("reproduced" if shown else "not_reproduced"), None
    if rule in ("cookie_secure", "cookie_httponly"):
        cookies = hmap.get("set-cookie") or []
        if observe_name is not None:
            # 手掛かりの名前の Cookie だけで決める（関係の無い Cookie で再現にも解消にもしない。名前は大文字と小文字を区別する）
            if not isinstance(observe_name, str) or not observe_name:
                return "inconclusive", None
            cookies = [value for value in cookies if cookie_name(value) == observe_name]
        if not cookies:
            # Cookie（名前の指定があればその Cookie）はログインの後にだけ出ることがある（観測できない）
            return "inconclusive", "needs_state_change"
        if rule == "cookie_secure" and target.scheme != "https":
            return "inconclusive", None
        return ("reproduced" if _missing_attr(cookies, "secure" if rule == "cookie_secure" else "httponly") else "not_reproduced"), None
    if rule == "https_valid":
        # 証明書の検証が通った https の応答（検証の失敗は送信の誤り tls_verify になり、ここに来ない）
        if target.scheme != "https" or not isinstance(response.tls, dict):
            return "inconclusive", None
        return "not_reproduced", None
    return "inconclusive", None


def safe_version_pattern(pattern):
    """範囲の version_source の正規表現（利用者の入力）を、遅くならない形のときだけ使う。
    繰り返しのかかったグループと 4 個以上の量指定を断る（入力は 128 文字までに切る）。コンパイルできないもの（re.error と、
    繰り返しの数が大きすぎる OverflowError・入れ子が深すぎる RecursionError。LD-75 の (3)）も使えない取り方として None"""
    if not isinstance(pattern, str) or not pattern or len(pattern) > 512:
        return None
    if _QUANTIFIED_GROUP.search(pattern) or len(_QUANTIFIER.findall(pattern)) > VERSION_QUANTIFIERS_MAX:
        return None
    try:
        return re.compile(pattern)
    except (re.error, OverflowError, RecursionError):
        return None


def version_route(env, name):
    """kind path の版の経路（LD-59 の (5): 手掛かりの route と同じく base_url の経路からの相対）。B24（ledger/judge.py の
    join_url）と同じく、base_urls[0] の経路の末尾の / を除いたものに name を足す。決められなければ None"""
    base_urls = env.get("base_urls") if isinstance(env, dict) else None
    if not isinstance(base_urls, list) or not base_urls or not isinstance(base_urls[0], str) or not name.startswith("/"):
        return None
    try:
        base = netpolicy.parse_url(base_urls[0])
    except netpolicy.UrlRejected:
        return None
    return base.path.rstrip("/") + name


def version_of(env, response, hmap, target):
    """配備の版の識別子（環境の version_source。kind header はその名前のヘッダ、kind path は要求のパスが version_route
    のときの本文の先頭）。group(1)（無ければ group(0)）が識別子の形のときだけ返す。取れなければ None"""
    source = env.get("version_source") if isinstance(env, dict) else None
    if not isinstance(source, dict):
        return None
    regex = safe_version_pattern(source.get("pattern"))
    name = source.get("name")
    if regex is None or not isinstance(name, str):
        return None
    if source.get("kind") == "header":
        value = _first(hmap, name.strip().lower())
        text = value[:VERSION_TEXT_MAX] if value is not None else None
    elif source.get("kind") == "path":
        route = version_route(env, name)
        text = bytes(response.body[:VERSION_TEXT_MAX]).decode("utf-8", "replace") if route is not None and target.path == route else None
    else:
        text = None
    if not text:
        return None
    match = regex.search(text)
    if match is None:
        return None
    value = match.group(1) if match.groups() else match.group(0)
    return value if isinstance(value, str) and _VERSION_ID.fullmatch(value) else None


# ---- 能動の確認の判定（U10・LD-54 の (3)。目印は要求のクエリの値から読み、応答の本文は保存も出力もしない）----


def query_values(query):
    """クエリの値（百分率符号化を解いたもの）の並び（16 件まで）"""
    out = []
    for part in (query.split("&") if query else [])[:MAX_PARAMS]:
        _key, sep, raw = part.partition("=")
        if sep:
            out.append(urllib.parse.unquote_plus(raw))
    return out


def url_host(value):
    """絶対 URL かスキームを省いた URL（//…）の遷移先のホスト（小文字・末尾のドットなし。userinfo とポートを除く）。
    ブラウザが向かうホストを寛容に読む（厳密な判定の netpolicy とは別。読めなければ None）"""
    if not isinstance(value, str):
        return None
    text = value.strip().replace("\\", "/")
    if text.startswith("//"):
        text = "http:" + text
    match = _AUTHORITY.match(text)
    if match is None:
        return None
    authority = match.group(2).rsplit("@", 1)[-1]
    if authority.startswith("["):
        host = authority[1 : authority.find("]")] if "]" in authority else ""
    else:
        host = authority.split(":", 1)[0]
    host = host.lower().rstrip(".")
    return host or None


def injected_headers(values):
    """クエリの値の中の改行の後の「名前: 値」（ヘッダ注入の目印）。[(小文字の名前, 値)]"""
    out = []
    for value in values:
        lines = re.split(r"\r\n|\r|\n", value)
        for line in lines[1:]:
            name, sep, item = line.partition(":")
            name = name.strip()
            item = item.strip()
            if sep and _INJECTED_NAME.fullmatch(name) and len(item) >= 6:
                out.append((name.lower(), item))
    return out


def active_verdict(kind, response, hmap, query, observe):
    """能動の確認の (verdict, precondition)。kind は xss・redirect・hdrinj・error・path（sqli は群で決める）"""
    status = response.status
    if kind in ("error", "path"):
        if observe.hits(kind, response.body):
            return "reproduced", None
        pre = status_precondition(status)
        if pre is not None:
            return pre
        return ("inconclusive", None) if response.truncated else ("not_reproduced", None)
    pre = status_precondition(status)
    if pre is not None:
        return pre
    values = query_values(query)
    if kind == "xss":
        markers = [value for value in values if len(value) >= 3 and any(ch in value for ch in SPECIAL_CHARS)]
        if not markers:
            return "inconclusive", None
        text = bytes(response.body).decode("utf-8", "replace")
        if any(marker in text for marker in markers):
            return "reproduced", None
        return ("inconclusive", None) if response.truncated else ("not_reproduced", None)
    if kind == "redirect":
        hosts = [host for host in (url_host(value) for value in values) if host and host.endswith(".invalid")]
        if not hosts:
            return "inconclusive", None
        destinations = [url_host(_first(hmap, "location")), url_host(meta_refresh_url(_text(response.body, 16384)))]
        if any(destination in hosts for destination in destinations if destination):
            return "reproduced", None
        return "not_reproduced", None
    if kind == "hdrinj":
        expected = injected_headers(values)
        if not expected:
            return "inconclusive", None
        for name, value in expected:
            if any(value in seen for seen in hmap.get(name) or []):
                return "reproduced", None
        return "not_reproduced", None
    return "inconclusive", None


def sqli_fingerprint(response):
    """SQL 注入の比較の応答の特徴（状態コード・長さ・本文のハッシュ。本文は残さない）"""
    return {"status": response.status, "bytes": len(response.body), "sha256": jsonio.sha256_hex(response.body)}


def sqli_verdict(members):
    """SQL 注入の比較（LD-54 の (3)）。members は {役割: 特徴か None（送れなかった・応答が無い）}。
    元の値を 2 回送って揺れれば baseline_unstable。真が元と同じで偽が違えば再現。4 件がそろわなければ inconclusive"""
    if any(role not in members for role in SQLI_ROLES):
        return "inconclusive", None
    if any(members[role] is None for role in SQLI_ROLES):
        return "inconclusive", "unreachable"
    for role in SQLI_ROLES:
        pre = status_precondition(members[role]["status"])
        if pre is not None:
            return pre
    original = members["sqli_original"]
    if not 200 <= original["status"] <= 299 or original["bytes"] == 0:
        # 元の値の応答に中身が無い（2xx でない・本文が空）と、比べても証拠にならない
        return "inconclusive", None
    if members["sqli_original_repeat"] != original:
        return "inconclusive", "baseline_unstable"
    if members["sqli_true"] == original and members["sqli_false"] != original:
        return "reproduced", None
    return "not_reproduced", None


def observe_kind(item):
    """要求の観察の種類（version・能動の種類・passive）"""
    if is_version_request(item):
        return "version"
    return ACTIVE_OBSERVE.get(item.get("check_class"), "passive")


def judgement(item, response, hmap, target, edge, env, observe=None, query=None):
    """judge が読む欄: verdict・origin_evidence・edge_signature・precondition・positive_control（0.1.0 は null）・version_id
    （版の要求だけ）。SQL 注入の比較の verdict は群がそろってから Session が書き直す。query は送ったクエリ（既定は target）"""
    observe = observe or breaker.load_observe()
    kind = observe_kind(item)
    version_id = None
    if kind == "version":
        verdict, precondition = status_precondition(response.status) or ("inconclusive", None)
        version_id = version_of(env, response, hmap, target)
    elif kind == "sqli":
        verdict, precondition = "inconclusive", None
    elif kind == "passive":
        verdict, precondition = judge_rule(verdict_rule(item), response, hmap, target, item.get("observe_name"))
    else:
        verdict, precondition = active_verdict(kind, response, hmap, target.query if query is None else query, observe)
    blocked = bool(edge.get("block"))
    status = response.status
    usable = 200 <= status <= 499 and status not in (401, 403, 404, 410, 429)
    return {
        "verdict": "inconclusive" if blocked else verdict,
        "origin_evidence": usable and not blocked and not edge.get("markers"),
        "edge_signature": blocked,
        "precondition": precondition,
        "positive_control": None,
        "version_id": version_id,
    }


def withheld_judgement(edge):
    """他者のデータらしき応答（本文を使わず、判断もしない）"""
    return {
        "verdict": "inconclusive",
        "origin_evidence": False,
        "edge_signature": bool(edge.get("block")),
        "precondition": None,
        "positive_control": None,
        "version_id": None,
    }


# ---- 対象単位のロック・共有のレートの状態・PID ----


class TargetLock(object):
    """対象単位のロック（shared/locks/{target_key}.lock を O_EXCL で作る。mtime + 600 秒を過ぎたら失効として取り直す）"""

    def __init__(self, deps, target_key):
        self.deps = deps
        self.path = os.path.join(paths.shared_locks_dir(deps), target_key + ".lock")
        self.held = False

    def acquire(self, run_id):
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.shared_locks_dir(self.deps), roots)
        body = jsonio.jsonl_line({"run_id": run_id, "at": jsonio.iso_utc(self.deps.now())})
        for _attempt in range(2):
            if safe_io.create_exclusive(self.path, body, roots):
                safe_io.set_mtime(self.path, self.deps.now_epoch(), roots)
                self.held = True
                return True
            mtime = safe_io.mtime_nofollow(self.path)
            if mtime is not None and self.deps.now_epoch() > int(mtime) + LOCK_STALE_S:
                safe_io.remove_file(self.path, roots)
                continue
            return False
        return False

    def release(self):
        if self.held:
            try:
                safe_io.remove_file(self.path, paths.roots(self.deps))
            except BBError:
                output.note("対象単位のロックを消せませんでした（%d 秒で失効します）" % LOCK_STALE_S)
            self.held = False


def rate_key(address, port):
    return jsonio.sha256_hex("%s|%d" % (address, port))


class RateState(object):
    """共有のレートの状態（shared/rate/{宛先の鍵}.json。最後に送った時刻）。別の実行・別のセッションからの送信とも間隔をあける"""

    def __init__(self, deps, key, interval_ms):
        self.deps = deps
        self.path = os.path.join(paths.shared_rate_dir(deps), key + ".json")
        self.interval_ms = int(interval_ms)

    def _now_ms(self):
        return int(self.deps.now().timestamp() * 1000)

    def wait_s(self):
        """次に送ってよいまでの秒数（0 以上・間隔以下）。読めない・壊れた状態は間隔をまるごと待つ（安全側）"""
        try:
            record = safe_io.read_json(self.path, base=paths.home_base(self.deps), max_bytes=4096, missing_ok=True)
        except (jsonio.JsonError, safe_io.SafeIOError):
            return self.interval_ms / 1000.0
        if record is None:
            return 0.0
        last = record.get("last_ms") if isinstance(record, dict) else None
        if isinstance(last, bool) or not isinstance(last, int):
            return self.interval_ms / 1000.0
        wait = last + self.interval_ms - self._now_ms()
        return max(0, min(wait, self.interval_ms)) / 1000.0

    def mark(self):
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.shared_rate_dir(self.deps), roots)
        safe_io.write_json(self.path, {"schema": RATE_SCHEMA, "last_ms": self._now_ms(), "interval_ms": self.interval_ms}, roots)


def write_pid(deps, path):
    safe_io.ensure_dir(os.path.dirname(path), paths.roots(deps))
    safe_io.write_bytes(path, ("%d\n" % os.getpid()).encode("ascii"), paths.roots(deps))


def remove_pid(deps, path):
    try:
        safe_io.remove_file(path, paths.roots(deps))
    except BBError:
        output.note("PID ファイルを消せませんでした")


# ---- 確認クラス ----


def classes_table():
    """確認クラスの表（読めなければ空。空のときはどの要求も送らない）"""
    try:
        doc = knowledge.load("dynamic-classes")
        items = knowledge.items("dynamic-classes", doc)
    except BBError:
        return {}
    table = {}
    for item in items:
        class_id = knowledge.field("dynamic-classes", item, "class_id")
        if isinstance(class_id, str):
            table[class_id] = item
    return table


def class_allows(item, env_class, method):
    methods = knowledge.field("dynamic-classes", item, "method") or []
    allowed = knowledge.field("dynamic-classes", item, "env_allowed") or []
    return method in methods and env_class in allowed and not knowledge.field("dynamic-classes", item, "static_only")


def class_kind(item):
    return knowledge.field("dynamic-classes", item, "kind")


# ---- 送信の手順 ----


class Session(object):
    """1 回の probe の送信（計画の要求を順に。止めたら残りは送らない）"""

    def __init__(self, deps, ctx, result, log_ctx, transport, resolver, signatures, pii, deadline_s, observe=None):
        self.deps = deps
        self.ctx = ctx
        self.dynamic = result.dynamic
        self.env = result.env
        self.klass = result.env_class
        self.scope_doc = ctx.scope_doc
        self.log_ctx = log_ctx
        self.transport = transport
        self.resolver = resolver
        self.signatures = signatures
        self.pii = pii
        self.observe = observe or breaker.load_observe()
        self.deadline_s = deadline_s
        # SQL 注入の比較の群（finding_id → {members: {役割: 特徴か None}, pending: [書いていない result], invalid}）。
        # 4 件の応答がそろってから同じ verdict を 4 行の result に書く（intent は送る前に書いて fsync する）
        self.sqli_groups = {}
        self.requests = list(self.dynamic["requests"])[: netpolicy.MAX_REQUESTS]
        floor = netpolicy.interval_ms(self.klass) or netpolicy.INTERVAL_MS["staging"]
        self.interval_ms = max(int(self.dynamic["interval_ms"]), int(floor))
        self.breaker = breaker.Breaker()
        self.classes = classes_table()
        self.today = scope_common.today(deps)
        consent_ok = self.klass == "local" or not consent_mod.env_consent_codes(ctx.consent_doc, self.today)
        self.ownership_mode, self.ownership_code = scope_guard.env_ownership(self.env, self.scope_doc["asset_class"], consent_ok, self.today)
        self.address_class = scope_guard.address_class_of(self.env)
        ownership = self.env.get("ownership") if isinstance(self.env.get("ownership"), dict) else {}
        self.token = ownership.get("token") if isinstance(ownership.get("token"), dict) else None
        self.ownership = {"planned": bool(self.dynamic["ownership_first"]), "result": None}
        self.items = []
        self.codes = []
        self.warnings = []
        self.stop = None
        self.attempts = 0
        self.edge_seen = False
        self.started = deps.monotonic()
        self.last_end = None
        self.production_addresses = []

    # ---- 止める ----

    def halt(self, reason, plan_item_id=None):
        if self.stop is not None:
            return
        self.stop = {"reason": reason, "at": jsonio.iso_utc(self.deps.now()), "plan_item_id": plan_item_id, "recorded": True}
        # まだ書いていない SQL 注入の比較の result を先に書く（群はそろわないので inconclusive）
        self.flush_groups()
        try:
            run_log.append_stop(self.deps, self.log_ctx, reason)
        except Exception:
            self.stop["recorded"] = False
            output.note("実行記録に停止の行を書けませんでした")

    # ---- SQL 注入の比較の群 ----

    def _sqli_role(self, item):
        if item.get("check_class") != SQLI_CLASS or item.get("finding_id") is None:
            return None
        return item.get("derive") if item.get("derive") in SQLI_ROLES else None

    def _defer(self, item, role, request_id, status, elapsed_ms, derived, error, record, fingerprint):
        """群の result を書かずに持つ。4 件がそろったら判定して書く。書けなければ False"""
        group = self.sqli_groups.setdefault(item["finding_id"], {"members": {}, "pending": [], "invalid": False})
        if role in group["members"] or (isinstance(derived, dict) and derived.get("kind") == "withheld"):
            # 同じ役割が 2 件ある（計画の形の誤り）・他者のデータらしき応答（比べない）。群は判定しない
            group["invalid"] = True
        group["members"][role] = fingerprint
        group["pending"].append((request_id, status, elapsed_ms, derived, error, record))
        record.update({"status": status, "elapsed_ms": elapsed_ms, "error": error, "derived": derived})
        if not group["invalid"] and all(name in group["members"] for name in SQLI_ROLES):
            return self._write_group(item["finding_id"])
        return True

    def _write_group(self, finding_id):
        group = self.sqli_groups.pop(finding_id, None)
        if group is None:
            return True
        if group["invalid"]:
            verdict, precondition = "inconclusive", None
        else:
            verdict, precondition = sqli_verdict(group["members"])
        ok = True
        for request_id, status, elapsed_ms, derived, error, record in group["pending"]:
            if isinstance(derived, dict) and derived.get("kind") != "withheld" and not derived.get("edge_signature"):
                derived["verdict"] = verdict
                derived["precondition"] = precondition
            if ok and not self._result(request_id, status, elapsed_ms, derived, error, record):
                ok = False
        return ok

    def flush_groups(self):
        """そろわなかった群の result を書く（inconclusive）。書けなければ False"""
        ok = True
        for finding_id in list(self.sqli_groups):
            if not self._write_group(finding_id):
                ok = False
        return ok

    def stop_code(self):
        if self.stop is not None and self.stop["reason"] in breaker.TRIPPING:
            return "BREAKER_TRIPPED"
        return None

    def fits(self, wait_s):
        """待ってから 1 要求の待ちの上限まで使っても期限の内側か（probe は自分の期限で必ず終わる）"""
        elapsed = self.deps.monotonic() - self.started
        return elapsed + wait_s + REQUEST_TIMEOUT_S <= self.deadline_s

    # ---- 記録 ----

    def _record(self, item):
        return {
            "plan_item_id": item.get("plan_item_id"),
            "finding_id": item.get("finding_id"),
            "check_class": item.get("check_class"),
            "method": item.get("method"),
            "url_redacted": _redacted(item.get("url")),
            "derive": derive_id(item),
            "sent": False,
            "attempts": 0,
            "status": None,
            "elapsed_ms": None,
            "error": None,
            "skip": None,
            "code": None,
            "detail": None,
            "derived": None,
        }

    def _skip(self, item, why, code=None, detail=None):
        record = self._record(item)
        record.update({"skip": why, "code": code, "detail": detail})
        self._finish(record)

    def _finish(self, record):
        if record["code"]:
            self.codes.append(record["code"])
        self.items.append(record)

    # ---- 要求ごとの門 ----

    def _item_gate(self, item):
        """(理由の符号, 理由コード) か None。None のときだけ宛先の判定に進む"""
        method = item.get("method")
        if method not in netpolicy.METHODS:
            return "method", "NEEDS_STATE_CHANGE"
        check_class = item.get("check_class")
        if check_class == OWNERSHIP_CLASS:
            if not (self.ownership["planned"] and item.get("plan_item_id") == OWNERSHIP_ITEM_ID and method == "GET" and item.get("finding_id") is None):
                return "class", "OUT_OF_SCOPE"
            if self.token is None:
                return "ownership", "OWNERSHIP_UNVERIFIED"
            return None
        if is_version_request(item):
            # 版の識別子の取得（受動の GET・HEAD 1 件。環境に version_source が登録されているときだけ）
            if not isinstance(self.env.get("version_source"), dict):
                return "class", "OUT_OF_SCOPE"
            return None
        if check_class in RELEASE_EXCLUDED_CLASSES:
            # 認可の確認は 0.1.x（U10）
            return "class", "OUT_OF_RELEASE_SCOPE"
        found = self.classes.get(check_class)
        if found is None:
            return "class", "OUT_OF_RELEASE_SCOPE"
        if not class_allows(found, self.klass, method):
            return "class", "NEEDS_STATE_CHANGE"
        if self.klass == "staging":
            actions = (self.ctx.consent_doc or {}).get("allowed_actions") or []
            if check_class not in actions:
                return "consent", "CONSENT_SCOPE"
        if class_kind(found) == "active":
            if self.ownership_mode != "active":
                return "ownership", self.ownership_code or "OWNERSHIP_UNVERIFIED"
            if self.address_class == "global" and (not self.ownership["planned"] or self.ownership["result"] != "verified"):
                # 公開アドレスは各実行の最初の GET 1 件で所有を確かめられたときだけ入力値を送る（INV-21）
                return "ownership", "OWNERSHIP_UNVERIFIED"
        return None

    # ---- 送信 ----

    def _own_wait(self):
        if self.last_end is None:
            return 0.0
        return max(0.0, self.last_end + self.interval_ms / 1000.0 - self.deps.monotonic())

    def _ready(self, item, rate, fallback):
        """間隔をあけ、停止ファイル（2 か所）と期限を確かめる。送ってよければ True"""
        wait = 0.0 if fallback else max(self._own_wait(), rate.wait_s())
        if not self.fits(wait):
            self.halt("deadline", item.get("plan_item_id"))
            return False
        if wait > 0:
            self.deps.sleep(wait)
        if probe.stop_present(self.deps, self.ctx.session_id):
            self.halt("user_stop", item.get("plan_item_id"))
            return False
        if not self.fits(0.0):
            self.halt("deadline", item.get("plan_item_id"))
            return False
        return True

    def _one(self, item):
        why = self._item_gate(item)
        if why is not None:
            self._skip(item, why[0], why[1])
            return
        check_url, original_query = destination_check_url(item)
        decision = scope_guard.check_destination(
            self.scope_doc, self.dynamic["env_id"], check_url, item.get("method"), self.resolver, self.production_addresses
        )
        if not decision.allow:
            self._skip(item, "destination", decision.code, decision.detail)
            return
        if "same_ip_as_production" in decision.warnings:
            self.warnings.append({"kind": "same_ip_as_production", "plan_item_id": item.get("plan_item_id")})
        target = decision.target
        # 送るクエリ（計画の URL のまま。ヘッダ注入は判定の写しから除いた符号化した改行を戻した元の値）
        send_query = original_query if original_query is not None else target.query
        log_url = item["url"] if original_query is not None else target.url
        record = self._record(item)
        for index, address in enumerate(decision.addresses[:MAX_ADDRESS_ATTEMPTS]):
            rate = RateState(self.deps, rate_key(address, target.port), self.interval_ms)
            if self.attempts >= netpolicy.MAX_REQUESTS:
                # 1 実行の件数の上限（計画の段で分けているので、ここに来るのは接続をし直した分だけ）
                if not record["sent"]:
                    record.update({"skip": "limit"})
                break
            if not self._ready(item, rate, fallback=index > 0):
                if not record["sent"]:
                    record.update({"skip": "stopped", "code": self.stop_code()})
                break
            outcome = self._attempt(item, record, target, address, rate, send_query, log_url)
            if outcome != "connect_failed":
                break
        if record["sent"] and record["error"] in ("connect",) and record["status"] is None:
            record["code"] = "ENV_UNREACHABLE"
        self._finish(record)

    def _attempt(self, item, record, target, address, rate, send_query, log_url):
        request_id = "q%04d" % (self.attempts + 1)
        try:
            run_log.append_intent(self.deps, self.log_ctx, item["plan_item_id"], request_id, item["method"], log_url, dest_ip=address)
        except Exception:
            # 記録を書けなければ送らない（INV-06）
            self.halt("write_failure", item.get("plan_item_id"))
            if not record["sent"]:
                record.update({"skip": "stopped"})
            return "halted"
        self.attempts += 1
        record["attempts"] += 1
        try:
            rate.mark()
        except Exception:
            # 共有のレートの状態を書けない（送らない。intent には送らなかった旨の result を付ける）
            self._result(request_id, None, 0, None, "not_sent", record)
            if not record["sent"]:
                record.update({"skip": "stopped"})
            self.halt("write_failure", item.get("plan_item_id"))
            return "halted"
        record["sent"] = True
        request = Request(
            item["method"],
            target.scheme,
            target.host,
            target.port,
            target.path + ("?" + send_query if send_query else ""),
            address,
            {"User-Agent": USER_AGENT % paths.plugin_version(), "Accept": "*/*", "Connection": "close"},
        )
        began = self.deps.monotonic()
        response = None
        error = None
        try:
            response = self.transport(request)
            if not isinstance(response, Response):
                raise TransportError("protocol")
        except TransportError as exc:
            response = None
            error = exc.kind if isinstance(exc.kind, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,31}", exc.kind) else "error"
        except Exception:
            response = None
            error = "error"
        elapsed_ms = max(0, int(round((self.deps.monotonic() - began) * 1000)))
        self.last_end = self.deps.monotonic()
        rate_failed = False
        try:
            rate.mark()
        except Exception:
            rate_failed = True
        derived = None
        other = {}
        edge = {"block": [], "markers": []}
        status = None
        fingerprint = None
        if response is not None:
            status = response.status
            try:
                derived, edge, other = self._derive(item, target, response, send_query)
                fingerprint = sqli_fingerprint(response)
            except Exception:
                # 導出の失敗（想定外）。結果の行を残してから止める（呼び手が内部エラーとして扱う）
                response = None
                self._result(request_id, status, elapsed_ms, None, "derive_failed", record)
                raise
            response = None
        role = self._sqli_role(item)
        if role is not None and error != "connect":
            # SQL 注入の比較は 4 件の応答がそろってから同じ verdict を書く
            written = self._defer(item, role, request_id, status, elapsed_ms, derived, error, record, fingerprint)
        else:
            written = self._result(request_id, status, elapsed_ms, derived, error, record)
        if not written:
            self.halt("write_failure", item.get("plan_item_id"))
            return "halted"
        if edge["block"] or edge["markers"]:
            self.edge_seen = True
        if other:
            # 所在と件数だけを残す（値・本文は残さない。AC-17）
            try:
                run_log.append_event(self.deps, self.log_ctx, "other_party_data", {"plan_item_id": item["plan_item_id"], "request_id": request_id, "counts": other})
            except Exception:
                output.note("実行記録に他者のデータらしき応答の件数を書けませんでした")
        if rate_failed:
            self.halt("write_failure", item.get("plan_item_id"))
            return "halted"
        if error == "connect":
            return "connect_failed"
        reason = self.breaker.observe(status, error, elapsed_ms, edge_block=bool(edge["block"]), other_party=bool(other))
        if reason is not None:
            self.halt(reason, item.get("plan_item_id"))
            record["code"] = "BREAKER_TRIPPED"
        return "done"

    def _result(self, request_id, status, elapsed_ms, derived, error, record):
        record.update({"status": status, "elapsed_ms": elapsed_ms, "error": error, "derived": derived})
        try:
            run_log.append_result(self.deps, self.log_ctx, request_id, status, elapsed_ms, derived, error)
        except Exception:
            return False
        return True

    def _derive(self, item, target, response, send_query=None):
        """(導出値, 遮断の兆候, 他者のデータらしき応答の件数)。本文は呼び手が捨てる"""
        edge = self.signatures.match(response.status, response.headers, response.body)
        other = self.pii.counts(response.body)
        kind = derive_id(item)
        hmap = breaker.header_map(response.headers)
        if other:
            derived = _base("withheld", response, hmap)
            derived["other_party"] = dict(other)
            derived.update(withheld_judgement(edge))
            if kind == "ownership_token":
                self.ownership["result"] = "withheld"
        else:
            derived = derive(kind, response, target, self.deps.now(), self.observe)
            derived.update(judgement(item, response, hmap, target, edge, self.env, self.observe, send_query))
            if kind == "ownership_token":
                result = self._verify_token(response)
                self.ownership["result"] = result
                derived["result"] = result
            role = self._sqli_role(item)
            if role is not None:
                derived["role"] = role
            if observe_kind(item) == "path":
                # 当たった署名の ID だけ（読めたファイルの中身は残さない。エラー表示は markers に同じ ID がある）
                derived["signatures"] = self.observe.hits("path", response.body)
        derived["edge"] = {"block": list(edge["block"]), "markers": list(edge["markers"])}
        return derived, edge, other

    def _verify_token(self, response):
        if self.token is None:
            return "no_token"
        host = probe.host_of(self.env)
        detail = scope_guard.verify_token_response(response.status, response.body, host, self.env["env_id"], self.token.get("nonce_sha256"), self.today)
        return "verified" if detail is None else detail

    def _resolve_production(self):
        """本番のホスト（ワイルドカードを除く）のアドレス（検証と宣言したホストが同じ IP に解決されたら警告するため。拒否しない）"""
        if self.klass != "staging":
            return
        out = []
        for host in (self.scope_doc.get("production_hosts") or [])[:PRODUCTION_RESOLVE_MAX]:
            if not isinstance(host, str) or host.startswith("*."):
                continue
            if netpolicy.parse_address(host) is not None:
                out.append(host)
                continue
            try:
                out.extend(list(self.resolver(host, 443) or [])[:8])
            except Exception:
                continue
        self.production_addresses = out[:64]

    def run(self):
        self._resolve_production()
        try:
            for item in self.requests:
                if self.stop is not None:
                    self._skip(item, "stopped", self.stop_code())
                    continue
                self._one(item)
        finally:
            # そろわなかった SQL 注入の比較の群の result を書く（想定外の例外のときも、intent だけの行を残さない）
            try:
                written = self.flush_groups()
            except Exception:
                written = False
            if not written and self.stop is None:
                self.halt("write_failure")
        return self


def _redacted(url):
    try:
        return run_log.redact_url(url)
    except ValueError:
        return None


def destination_check_url(item):
    """(宛先の判定に渡す URL, 送るクエリか None)。ヘッダ注入の確認だけは、クエリの値の中の符号化した改行（%0D・%0A）を
    除いた写しで判定する（netpolicy はクエリの値の制御文字を拒むため）。送るのは計画の URL のまま（probe で作り直さない）。
    改行を許すのは値の中だけで、鍵の中の改行・フラグメントのある URL は写しを作らない（そのまま判定に通らない）"""
    url = item.get("url")
    if item.get("check_class") != HDRINJ_CLASS or not isinstance(url, str) or "?" not in url or "#" in url:
        return url, None
    base, _sep, query = url.partition("?")
    if not _ENCODED_NEWLINE.search(query):
        return url, None
    parts = []
    for part in query.split("&"):
        key, sep, value = part.partition("=")
        if _ENCODED_NEWLINE.search(key):
            return url, None
        parts.append(key + sep + _ENCODED_NEWLINE.sub("", value))
    return base + "?" + "&".join(parts), query


# ---- B26 probe run ----


def _deadline(dynamic, handshake):
    """probe 自身の期限（計画の値。上限 540 秒。witness の Bash の timeout の 30 秒前より先）"""
    value = min(int(dynamic["deadline_s"]), netpolicy.PROBE_MAX_S)
    witnessed = handshake.witness or {}
    bash_ms = witnessed.get("bash_timeout_ms")
    if isinstance(bash_ms, int) and not isinstance(bash_ms, bool) and bash_ms > 0:
        value = min(value, bash_ms // 1000 - netpolicy.BASH_TIMEOUT_MARGIN_S)
    return value


def results_doc(ctx, plan_hash, result, session=None, handshake=None, performed=True, refused=None, collation=None):
    dynamic = result.dynamic or {}
    doc = {
        "schema": probe.RESULTS_SCHEMA,
        "run_id": ctx.run_id,
        "plan_hash": plan_hash,
        "variant": result.label,
        "env_id": dynamic.get("env_id"),
        "env_class": result.env_class,
        "performed": performed,
        "refused": refused,
        "written_at": None,
        "deadline_s": session.deadline_s if session else None,
        "interval_ms": session.interval_ms if session else None,
        "witness": None,
        "ownership": session.ownership if session else None,
        "stop": session.stop if session else None,
        "reasons": [],
        "warnings": session.warnings if session else [],
        "items": session.items if session else [],
        "collation": collation,
    }
    if handshake is not None and handshake.ok:
        witnessed = handshake.witness or {}
        doc["witness"] = {
            "status": "confirmed" if handshake.witness is not None else "missing",
            "permission_mode": witnessed.get("permission_mode"),
            "agent_context": witnessed.get("agent_context"),
            "detail": None if handshake.witness is not None else handshake.witness_detail,
        }
    return doc


def write_results(deps, ctx, log_ctx, doc):
    """probe-results.json を書き、そのハッシュを実行記録に残す（judge はハッシュを連鎖つきの記録と照合できる）。パスを返す"""
    if ctx.loc is None:
        return None
    doc["written_at"] = jsonio.iso_utc(deps.now())
    path = ctx.results_path()
    roots = ctx.loc.roots(deps)
    safe_io.ensure_dir(os.path.dirname(path), roots)
    data = safe_io.write_json(path, doc, roots)
    if log_ctx is not None:
        run_log.append_event(deps, log_ctx, "probe_results", {"sha256": jsonio.sha256_hex(data), "items": len(doc["items"]), "performed": doc["performed"]})
    return path


def refused(deps, ctx, cmd, plan_hash, result, codes, detail, next_):
    """送らない（送信 0。終了コード 0 で、3 要素を stop に出す）"""
    stop, ordered = probe.not_sent_stop(codes, detail=detail)
    witness.log_event(deps, ctx, "probe_refused", {"stage": "run", "code": ordered[0], "detail": detail}, quiet=True)
    path = None
    try:
        log_ctx = run_log.target_context(deps, ctx.run_id, ctx.state)
        doc = results_doc(ctx, plan_hash, result, performed=False, refused={"code": ordered[0], "detail": detail})
        doc["reasons"] = ordered
        path = write_results(deps, ctx, log_ctx, doc)
    except BBError:
        output.note("probe-results.json を書けませんでした")
    data = {"sent": 0, "detail": detail, "plan_hash": plan_hash, "results_file": safe_io.to_slash(path) if path else None}
    display = probe.not_sent_lines(stop, retest=witness.run_mode(ctx) == "retest")
    return output.envelope(cmd, ctx.run_id, 0, stop=stop, reasons=ordered, display=display, next_=next_, data=data)


def _display(ctx, result, session, handshake, collation, path, ordered, stop):
    lines = ["動的確認（%s・ホスト %s）: 計画 %d 件" % (probe.CLASS_LABELS.get(result.env_class, result.env_class), probe.host_of(result.env), len(session.requests))]
    if collation is not None:
        lines.extend(run_log.collation_lines(collation))
    elif session.stop is not None:
        lines.append("停止理由: " + run_log.STOP_LABELS.get(session.stop["reason"], session.stop["reason"]))
    if session.stop is not None and session.stop["reason"] == breaker.STOP_OTHER_PARTY:
        lines.append(fixedtext.get("FT-G"))
    if session.stop is not None and session.stop["reason"] == "user_stop":
        lines.append("停止ファイルで止めました。再開は、停止ファイルを消してから新しい実行で行います（自動では再開しません）")
    if handshake.witness is None:
        lines.append(probe.LOCAL_HOOK_NOTE)
    if session.ownership["planned"]:
        if session.ownership["result"] == "verified":
            lines.append("所有確認: トークンを確かめました（ドメインの管理の確認であり、承諾の代わりではありません）")
        else:
            lines.append("所有確認: トークンを確かめられなかったため、入力値を送る確認（active）は行いませんでした（%s）" % (session.ownership["result"] or "未実施"))
    for warning in session.warnings:
        if warning["kind"] == "same_ip_as_production":
            lines.append("注意: 検証と宣言したホストが本番のホストと同じ IP に解決されました（CDN の共有 IP の可能性があるため止めていません）")
            break
    if session.edge_seen:
        lines.append("前段に WAF・CDN の手掛かりがありました。非再現は修正の証拠にしません")
    note = plan_mod.harness_note((handshake.witness or {}).get("permission_mode") or ctx.permission_mode)
    if note:
        lines.append(note)
    if stop is not None:
        lines.extend(reasons.display_lines(stop))
    if path:
        lines.append("導出値（応答の本文を含めない）: " + safe_io.to_slash(path))
    return lines


def run(deps, run_id, plan_hash, nonce, nt=None):
    cmd = "probe run"
    ctx = probe.Context(deps, run_id)
    # 面の関門は停止ファイルの確かめより前（B25 と同じ。送らない面では残った停止ファイルで手順を止めない）
    result = probe.surface_gate(ctx)
    if result is None:
        present = probe.stop_present(deps, ctx.session_id)
        if present:
            return probe.leftover_envelope(cmd, run_id, present, nt)
        result = probe.gate(ctx, plan_hash)
    next_after = witness.after_steps(ctx)
    if not result.ok:
        return refused(deps, ctx, cmd, plan_hash, result, result.codes, result.detail, next_after)
    network = ctx.scope_doc.get("network") if isinstance(ctx.scope_doc.get("network"), dict) else {}
    if network.get("proxy") not in (None, ""):
        # プロキシ経由では解決後のアドレスを確かめられない。0.1.0 の probe はプロキシを使わず、送らない
        return refused(deps, ctx, cmd, plan_hash, result, ["OUT_OF_SCOPE"], "proxy_unsupported", next_after)
    signatures = breaker.load_signatures()
    pii = breaker.load_pii()
    log_ctx = run_log.target_context(deps, run_id, ctx.state)
    lock = TargetLock(deps, ctx.state["target_key"])
    if not lock.acquire(run_id):
        display = ["同じ対象の動的確認が実行中のため、始めません。終わってから、新しい実行で始めてください（ロック: %s。%d 秒で失効）" % (safe_io.to_slash(lock.path), LOCK_STALE_S)]
        return output.envelope(cmd, run_id, 13, display=display, data={"sent": 0, "lock": safe_io.to_slash(lock.path)})
    pid_file = probe.pid_path(deps, run_id, ctx.window_sid)
    pid_written = False
    try:
        handshake = witness.check(deps, ctx, plan_hash, nonce, result.env_class)
        if not handshake.ok:
            return refused(deps, ctx, cmd, plan_hash, result, [handshake.code], handshake.detail, next_after)
        bash_ms = (handshake.witness or {}).get("bash_timeout_ms")
        if isinstance(bash_ms, int) and bash_ms < int(result.dynamic["bash_timeout_ms"]):
            # next の timeout_ms より短い Bash の timeout では、probe の期限より先に Bash が打ち切り、背景で送り続け得る
            raise BBError(
                "Bash の timeout（%d ミリ秒）が、probe prepare の next の timeout_ms（%d ミリ秒）より短いため送りません。probe prepare からやり直してください"
                % (bash_ms, int(result.dynamic["bash_timeout_ms"])),
                exit_code=2,
            )
        deadline_s = _deadline(result.dynamic, handshake)
        write_pid(deps, pid_file)
        pid_written = True
        witness.consume(deps, ctx, nonce, handshake)
        ok, detail, _used = scope_guard.consume_approval(deps, ctx.state, run_id, plan_hash)
        if not ok:
            return refused(deps, ctx, cmd, plan_hash, result, ["NOT_APPROVED"], "approval_" + str(detail), next_after)
        permission = (handshake.witness or {}).get("permission_mode")
        run_log.append_capability(deps, log_ctx, permission_witness=permission, hook_confirmed=handshake.witness is not None)
        run_log.append_event(
            deps,
            log_ctx,
            "probe_started",
            {
                "plan_hash": plan_hash,
                "variant": result.label,
                "env_id": result.dynamic["env_id"],
                "env_class": result.env_class,
                "count": len(result.dynamic["requests"]),
                "deadline_s": deadline_s,
                "witness": "confirmed" if handshake.witness is not None else "missing",
                "issued_in": handshake.where,
            },
        )
        transport = deps.transport or default_transport(ca_file=network.get("ca_file"))
        resolver = deps.resolver or default_resolver
        session = Session(deps, ctx, result, log_ctx, transport, resolver, signatures, pii, deadline_s)
        try:
            session.run()
        except BBError:
            raise
        except Exception as exc:
            output.note("想定外の例外で送信を止めました: " + exc.__class__.__name__)
            raise BBError("内部エラーで送信を止めました（それまでの送信は実行記録で照合できます）", exit_code=1)
        exit_code = 13 if session.stop is not None and session.stop["reason"] == "write_failure" else 0
        planned = [item.get("plan_item_id") for item in session.requests]
        collation = None
        try:
            collation = run_log.append_summary(deps, log_ctx, planned)["data"]
        except BBError:
            exit_code = 13
        codes = list(session.codes)
        if session.stop_code():
            codes.append(session.stop_code())
        if session.edge_seen:
            codes.append("EDGE_PRESENT")
        book = reasons.book()
        ordered = book.sort([code for code in codes if book.is_known(code)])
        stop = None
        if session.stop_code():
            sent = sum(1 for item in session.items if item["sent"])
            stop = book.stop(
                "BREAKER_TRIPPED",
                impact="計画 %d 件のうち %d 件を送ったところで止めました。残りは送らず、自動では再開しません" % (len(session.requests), sent),
                others=[code for code in ordered if code != "BREAKER_TRIPPED"],
            )
        doc = results_doc(ctx, plan_hash, result, session, handshake, performed=True, collation=collation)
        doc["reasons"] = ordered
        path = None
        try:
            path = write_results(deps, ctx, log_ctx, doc)
        except BBError:
            exit_code = 13
            output.note("probe-results.json を書けませんでした")
        display = _display(ctx, result, session, handshake, collation, path, ordered, stop)
        if exit_code == 13:
            display.append("記録の書き込みに失敗しました。送信は止めています（照合は実行記録の intent・result の行で確かめてください）")
        data = {
            "plan_hash": plan_hash,
            "variant": result.label,
            "env_class": result.env_class,
            "planned": len(session.requests),
            "sent": sum(1 for item in session.items if item["sent"]),
            "collation": collation,
            "stop": session.stop["reason"] if session.stop else None,
            "ownership": session.ownership["result"] if session.ownership["planned"] else None,
            "witness": "confirmed" if handshake.witness is not None else "missing",
            "results_file": safe_io.to_slash(path) if path else None,
        }
        return output.envelope(cmd, run_id, exit_code, stop=stop, reasons=ordered, display=display, next_=next_after if exit_code == 0 else [], data=data)
    finally:
        if pid_written:
            remove_pid(deps, pid_file)
        lock.release()


def main(argv, deps=None):
    """B26 `probe run --run <R> --plan-hash <H> --nonce <N>`"""
    deps = deps_mod.ensure(deps)
    values = scope_common.parse_argv(
        argv, ["probe", "run"], [("--run", schema.RUN_ID), ("--plan-hash", schema.PLAN_HASH), ("--nonce", schema.NONCE)]
    )
    return output.emit(run(deps, values["--run"], values["--plan-hash"], values["--nonce"]))
