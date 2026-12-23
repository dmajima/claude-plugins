# 宛先の判定
# 純粋関数だけを置く。名前解決は呼び手（probe・intel の送信路）が行い、結果のアドレスの列を渡す（このモジュールは
# ネットワークの API を import しない）。判定は否定優先・既定拒否で、判定できないものは送らない側に倒す
# - 宛先の正規化: スキーム・userinfo・制御文字・空白・バックスラッシュ・ホストの百分率符号化・空のラベル・
#   非 ASCII のホスト・IPv4 の異表記（整数・8 進・16 進・先頭ゼロ・省略形）・ゾーン ID・ポート・パスのドットのセグメント
#   と符号化した区切り。URL の分解は自前で行う（標準の分解は寛容で、異表記を通すことがあるため）
# - アドレスの区分は明示した表で決める（ipaddress の is_private などは Python の版で値が変わるため使わない）
# - 範囲: production_hosts の一致と production の環境は PROD_UNSUPPORTED、範囲の外は OUT_OF_SCOPE、
#   GET・HEAD の外と動詞の拒否リストの一致は NEEDS_STATE_CHANGE、名前解決の空・失敗は ENV_UNREACHABLE
# - 解決後アドレスは全件が範囲の中であることを求め、判定したアドレスに接続する（再解決しない）。リダイレクトを追わない
# - 上限と予定所要: 1 実行 200 件・間隔（staging 2 秒・local 0.2 秒）・予定所要 = 件数 × 間隔 + 件数 × 1 秒・
#   540 秒を超える計画は分ける・probe の期限 = 予定所要 + 60 秒（上限 540 秒）・Bash の timeout
# - TLS の設定の決まり（harden_tls）: 3 つの送信路（probe・intel・refresh）が同じ決まりで作る。Python と同梱の OpenSSL の版で既定が
#   違うので、証明書の検証の厳しさ・名前の確かめ（SAN だけ）・最低の版・再ネゴシエーション・暗号の強さを明示する。ssl は import せず、
#   呼び手が自分の ssl のモジュールを渡す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ipaddress
import os
import re
import unicodedata

from core import BBError, hiddenchars, jsonio, paths, safe_io

# 所有確認のトークンの置き場所（定数はここ 1 か所）
OWNERSHIP_PATH = "/.well-known/security-diagnosis-ownership.txt"
# 依存の照会の固定の宛先（intel/intel_parse.DESTINATIONS と同じ。core は intel を import しないので写しを持ち、試験で一致を確かめる）
INTEL_HOSTS = ("api.osv.dev", "www.cisa.gov", "api.first.org")

SCHEMES = {"http": 80, "https": 443}
METHODS = ("GET", "HEAD")
MAX_URL_LENGTH = 2048
MAX_HOST_LENGTH = 253

# ---- 上限 ----
MAX_REQUESTS = 200
INTERVAL_MS = {"staging": 2000, "local": 200}
RESPONSE_ALLOWANCE_MS = 1000
PLAN_MAX_S = 540
DEADLINE_MARGIN_S = 60
PROBE_MAX_S = 540
BASH_TIMEOUT_CAP_MS = 600000
BASH_TIMEOUT_MARGIN_S = 30
REQUEST_TIMEOUT_S = 10
CONCURRENCY = 1

# ---- CIDR の広さの下限（「過大な許可」の判定。本モジュールで決定）----
MIN_PREFIX = {
    (4, "loopback"): 8,
    (4, "private"): 8,
    (4, "global"): 24,
    (6, "loopback"): 128,
    (6, "private"): 48,
    (6, "global"): 64,
}

# ---- 判定の結果の符号 ----
CODE_OUT_OF_SCOPE = "OUT_OF_SCOPE"
CODE_PROD = "PROD_UNSUPPORTED"
CODE_STATE_CHANGE = "NEEDS_STATE_CHANGE"
CODE_UNREACHABLE = "ENV_UNREACHABLE"

# 常に送らないアドレスの区分（リンクローカル・未指定・マルチキャストは常時拒否。予約・特殊用途・読めない値も送らない）
ALWAYS_DENY_KINDS = frozenset(("unspecified", "link_local", "multicast", "reserved", "other", "invalid"))

_NET = ipaddress.ip_network
# 区分の表（上から順に当てる。IPv4 射影は IPv4 に直してから当てる）
_V4_TABLE = (
    (_NET("0.0.0.0/8"), "unspecified"),
    (_NET("127.0.0.0/8"), "loopback"),
    (_NET("169.254.0.0/16"), "link_local"),
    (_NET("224.0.0.0/4"), "multicast"),
    (_NET("240.0.0.0/4"), "reserved"),
    (_NET("10.0.0.0/8"), "private"),
    (_NET("172.16.0.0/12"), "private"),
    (_NET("192.168.0.0/16"), "private"),
    (_NET("100.64.0.0/10"), "other"),
    (_NET("192.0.0.0/24"), "other"),
    (_NET("192.0.2.0/24"), "other"),
    (_NET("192.88.99.0/24"), "other"),
    (_NET("198.18.0.0/15"), "other"),
    (_NET("198.51.100.0/24"), "other"),
    (_NET("203.0.113.0/24"), "other"),
)
_V6_TABLE = (
    (_NET("::/128"), "unspecified"),
    (_NET("::1/128"), "loopback"),
    (_NET("fe80::/10"), "link_local"),
    (_NET("ff00::/8"), "multicast"),
    (_NET("fc00::/7"), "private"),
    (_NET("fec0::/10"), "other"),
    (_NET("::/8"), "reserved"),
    (_NET("64:ff9b::/96"), "other"),
    (_NET("100::/64"), "other"),
    (_NET("2001::/23"), "other"),
    (_NET("2001:db8::/32"), "other"),
    (_NET("2002::/16"), "other"),
    # 例示用（RFC 9637。2024 年に割り当て。core/ipspecial の表と 3.14 の ipaddress は公開でないとみなす）
    (_NET("3fff::/20"), "other"),
    (_NET("2000::/3"), "global"),
)

_SCHEME_AUTHORITY = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)([^?#]*)(\?[^#]*)?(#.*)?", re.S)
_LABEL = re.compile(r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?")
_DEC_OCTET = re.compile(r"0|[1-9][0-9]{0,2}")
_NUMERIC_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")
_PORT = re.compile(r"[0-9]{1,5}")
_PCT = re.compile(r"%([0-9A-Fa-f]{2})")
_ENCODED_SEPARATOR = re.compile(r"%(2[fF]|5[cC])")
_SPLIT_NON_ALNUM = re.compile(r"[^A-Za-z0-9]+")
_CAMEL_PARTS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
_VERBS_CACHE = {}


class NetPolicyError(BBError):
    """判定の材料（動詞の拒否リストなど）を読めない（内部エラー。判定は送らない側に倒す）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


class UrlRejected(ValueError):
    """宛先の正規化で拒否した。detail は拒否の細目の符号"""

    def __init__(self, detail):
        ValueError.__init__(self, detail)
        self.detail = detail


class Target(object):
    """正規化した宛先。host は小文字・末尾のドット 1 個を除いた値（IPv6 は角括弧なし）、address は IP の直書きのときの判定用の値"""

    __slots__ = ("scheme", "host", "host_kind", "address", "port", "path", "query", "url")

    def __init__(self, scheme, host, host_kind, address, port, path, query):
        self.scheme = scheme
        self.host = host
        self.host_kind = host_kind
        self.address = address
        self.port = port
        self.path = path
        self.query = query
        self.url = build_url(scheme, host, host_kind, port, path, query)

    def origin(self):
        return build_url(self.scheme, self.host, self.host_kind, self.port, "", "")

    def as_dict(self):
        return {
            "scheme": self.scheme,
            "host": self.host,
            "host_kind": self.host_kind,
            "address": self.address,
            "port": self.port,
            "path": self.path,
            "query": self.query,
            "url": self.url,
        }


class Decision(object):
    """判定。allow が False のとき code（理由コード）と detail（細目の符号）を持つ。addresses は判定したアドレスの列"""

    __slots__ = ("allow", "code", "detail", "target", "warnings", "addresses")

    def __init__(self, allow, code=None, detail=None, target=None, warnings=(), addresses=()):
        self.allow = bool(allow)
        self.code = code
        self.detail = detail
        self.target = target
        self.warnings = list(warnings)
        self.addresses = list(addresses)

    @property
    def address(self):
        """接続するアドレス（判定したアドレスの先頭。再解決しない）"""
        return self.addresses[0] if self.allow and self.addresses else None

    def as_dict(self):
        return {
            "allow": self.allow,
            "code": self.code,
            "detail": self.detail,
            "url": self.target.url if self.target is not None else None,
            "warnings": list(self.warnings),
            "addresses": list(self.addresses),
        }


def _deny(code, detail, target=None, warnings=()):
    return Decision(False, code, detail, target, warnings)


def build_url(scheme, host, host_kind, port, path, query):
    shown = "[%s]" % host if host_kind == "ipv6" else host
    netloc = shown if port == SCHEMES.get(scheme) else "%s:%d" % (shown, port)
    text = scheme + "://" + netloc + path
    if query:
        text += "?" + query
    return text


# ---- 文字の検査 ----


def _bad_char(ch):
    code = ord(ch)
    if code < 0x20 or 0x7F <= code <= 0x9F:
        return "control"
    if ch.isspace():
        return "space"
    # 書式の文字（Cf）は Python の Unicode の版によらない判定（core/hiddenchars.is_format）
    if hiddenchars.is_format(ch) or unicodedata.category(ch) in ("Zl", "Zp", "Zs"):
        return "control"
    return None


def _check_chars(url):
    for ch in url:
        problem = _bad_char(ch)
        if problem is not None:
            raise UrlRejected(problem)
    if "\\" in url:
        raise UrlRejected("backslash")


def _pct_decode(text):
    """百分率符号化を UTF-8 として解く。不正な符号化・制御文字は拒否"""
    if "%" not in text:
        return text
    out = bytearray()
    index = 0
    while index < len(text):
        ch = text[index]
        if ch == "%":
            match = _PCT.match(text, index)
            if match is None:
                raise UrlRejected("percent_invalid")
            out.append(int(match.group(1), 16))
            index += 3
            continue
        out.extend(ch.encode("utf-8"))
        index += 1
    try:
        decoded = bytes(out).decode("utf-8")
    except UnicodeDecodeError:
        raise UrlRejected("percent_invalid")
    for ch in decoded:
        if _bad_char(ch) == "control":
            raise UrlRejected("control")
    return decoded


# ---- アドレス ----


def parse_ipv4_strict(text):
    """10 進 4 組・先頭ゼロなし・各 0〜255 のときだけ IPv4Address（整数・8 進・16 進・省略形は None）"""
    if not isinstance(text, str):
        return None
    parts = text.split(".")
    if len(parts) != 4:
        return None
    for part in parts:
        if not _DEC_OCTET.fullmatch(part) or int(part) > 255:
            return None
    return ipaddress.IPv4Address(".".join(parts))


def parse_address(text):
    """名前解決の結果の 1 件を IP にする（IPv4 は厳密な判定。IPv4 射影は IPv4 に直す。ゾーン ID・読めない値は None）"""
    if isinstance(text, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        ip = text
    elif not isinstance(text, str) or "%" in text:
        return None
    elif ":" in text:
        try:
            ip = ipaddress.IPv6Address(text)
        except ValueError:
            return None
    else:
        ip = parse_ipv4_strict(text)
        if ip is None:
            return None
    return _unmap(ip)


def _unmap(ip):
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def address_kind(value):
    """アドレスの区分: loopback・private・global・link_local・unspecified・multicast・reserved・other・invalid"""
    ip = parse_address(value)
    if ip is None:
        return "invalid"
    table = _V4_TABLE if ip.version == 4 else _V6_TABLE
    for network, kind in table:
        if ip in network:
            return kind
    return "global" if ip.version == 4 else "other"


def cidr_problem(text):
    """許可の CIDR の問題（None なら使える）。読めない・常時拒否の区分を含む・区分をまたぐ・広すぎるものは拒む"""
    if not isinstance(text, str) or "%" in text:
        return "cidr_invalid"
    address, sep, prefix = text.partition("/")
    if not sep or not re.fullmatch(r"[0-9]{1,3}", prefix):
        return "cidr_invalid"
    if ":" not in address and parse_ipv4_strict(address) is None:
        return "cidr_invalid"
    try:
        network = ipaddress.ip_network(text, strict=True)
    except ValueError:
        return "cidr_invalid"
    first = address_kind(str(network.network_address))
    last = address_kind(str(network.broadcast_address))
    if first != last:
        return "cidr_mixed"
    if first in ALWAYS_DENY_KINDS:
        return "cidr_denied_kind"
    minimum = MIN_PREFIX.get((network.version, first))
    if minimum is None or network.prefixlen < minimum:
        return "cidr_too_broad"
    return None


def _networks(cidrs):
    return [ipaddress.ip_network(text, strict=True) for text in cidrs]


# ---- 宛先の正規化----


def _strip_trailing_dot(host):
    """末尾のドットを 1 個だけ除く（空のラベルの判定は呼び手が行う）"""
    return host[:-1] if host.endswith(".") else host


def _host_and_port(authority):
    if "@" in authority:
        raise UrlRejected("userinfo")
    if authority.startswith("["):
        end = authority.find("]")
        if end < 0:
            raise UrlRejected("ipv6_form")
        raw = authority[1:end]
        rest = authority[end + 1 :]
        if "%" in raw:
            raise UrlRejected("zone_id")
        try:
            ip = ipaddress.IPv6Address(raw)
        except ValueError:
            raise UrlRejected("ipv6_form")
        if rest == "":
            port_raw = None
        elif rest.startswith(":"):
            port_raw = rest[1:]
        else:
            raise UrlRejected("port")
        host = str(ip)
        judged = _unmap(ip)
        return host, "ipv6", str(judged), port_raw
    if authority.count(":") > 1:
        raise UrlRejected("ipv6_form")
    raw, sep, port_raw = authority.partition(":")
    if not sep:
        port_raw = None
    if "%" in raw:
        raise UrlRejected("host_percent")
    if any(ord(ch) > 0x7F for ch in raw):
        raise UrlRejected("host_non_ascii")
    host = _strip_trailing_dot(raw.lower())
    if host == "":
        raise UrlRejected("no_host")
    labels = host.split(".")
    if any(label == "" for label in labels):
        raise UrlRejected("empty_label")
    if _NUMERIC_LABEL.fullmatch(labels[-1]):
        ip = parse_ipv4_strict(host)
        if ip is None:
            raise UrlRejected("ipv4_form")
        return str(ip), "ipv4", str(ip), port_raw
    if len(host) > MAX_HOST_LENGTH or not all(_LABEL.fullmatch(label) for label in labels):
        raise UrlRejected("host_chars")
    return host, "name", None, port_raw


def _port_of(scheme, port_raw):
    if port_raw is None:
        return SCHEMES[scheme]
    if not _PORT.fullmatch(port_raw):
        raise UrlRejected("port")
    port = int(port_raw)
    if not 1 <= port <= 65535:
        raise UrlRejected("port")
    return port


def _check_path(path):
    if _ENCODED_SEPARATOR.search(path):
        raise UrlRejected("path_encoded_sep")
    for segment in path.split("/"):
        if _pct_decode(segment) in (".", ".."):
            raise UrlRejected("path_dot")


def _check_query(query):
    # キーと値の百分率符号化が正しいこと（不正な符号化・制御文字は拒否。値の中身は判定に使わない）
    for part in query.split("&"):
        _pct_decode(part)


def parse_url(url):
    """宛先を正規化して Target を返す。拒否は UrlRejected（細目つき）"""
    if not isinstance(url, str):
        raise UrlRejected("type")
    if url == "" or len(url) > MAX_URL_LENGTH:
        raise UrlRejected("length")
    _check_chars(url)
    match = _SCHEME_AUTHORITY.fullmatch(url)
    if match is None:
        raise UrlRejected("form")
    scheme = match.group(1).lower()
    if scheme not in SCHEMES:
        raise UrlRejected("scheme")
    if match.group(5) is not None:
        raise UrlRejected("fragment")
    host, host_kind, address, port_raw = _host_and_port(match.group(2))
    port = _port_of(scheme, port_raw)
    path = match.group(3) or "/"
    _check_path(path)
    query = (match.group(4) or "")[1:]
    if query:
        _check_query(query)
    return Target(scheme, host, host_kind, address, port, path, query)


def origin_of(url):
    """スキーム・ホスト・ポートだけの URL（既定のポートは省く）。拒否は UrlRejected"""
    return parse_url(url).origin()


def ownership_url(base_url):
    """所有確認のトークンを取りに行く URL（各実行の最初の GET 1 件）"""
    return parse_url(base_url).origin() + OWNERSHIP_PATH


# ---- 動詞の拒否リスト----


def verb_list_path():
    return os.path.join(paths.references_root(), "safety", "verb-denylist.json")


def parse_verb_document(data):
    """verb-denylist.json の内容から小文字の forms の集合を作る（形が違えば NetPolicyError）"""
    if not isinstance(data, dict) or data.get("schema") != "bb.verb-denylist/1" or not isinstance(data.get("verbs"), list):
        raise NetPolicyError("動詞の拒否リストの形が違います")
    forms = set()
    for verb in data["verbs"]:
        if not isinstance(verb, dict) or not isinstance(verb.get("forms"), list) or not verb["forms"]:
            raise NetPolicyError("動詞の拒否リストの項目の形が違います")
        for form in verb["forms"]:
            if not isinstance(form, str) or not re.fullmatch(r"[a-z0-9]{1,64}", form):
                raise NetPolicyError("動詞の拒否リストの語の形が違います")
            forms.add(form)
    if not forms:
        raise NetPolicyError("動詞の拒否リストが空です")
    return frozenset(forms)


def verb_forms(path=None):
    """既定の拒否リスト（1 回だけ読む。読めなければ NetPolicyError）"""
    key = path or "default"
    if key not in _VERBS_CACHE:
        try:
            data = safe_io.read_json(path or verb_list_path(), max_bytes=1024 * 1024)
        except (jsonio.JsonError, safe_io.SafeIOError):
            raise NetPolicyError("動詞の拒否リストを読めません")
        _VERBS_CACHE[key] = parse_verb_document(data)
    return _VERBS_CACHE[key]


def tokens(text):
    """英数字以外とキャメルケースの境界（と英字・数字の境界）で分けた小文字のトークン"""
    out = []
    for chunk in _SPLIT_NON_ALNUM.split(text):
        if chunk:
            out.extend(part.lower() for part in _CAMEL_PARTS.findall(chunk))
    return out


def target_tokens(target):
    """パスのセグメントとクエリのキーのトークン（百分率符号化は解いてから分ける）"""
    out = []
    for segment in target.path.split("/"):
        if segment:
            out.extend(tokens(_pct_decode(segment)))
    if target.query:
        for part in target.query.split("&"):
            key = part.split("=", 1)[0]
            if key:
                out.extend(tokens(_pct_decode(key)))
    return out


def verb_hit(target, forms=None):
    """拒否リストに完全一致したトークン（無ければ None）"""
    forms = verb_forms() if forms is None else forms
    for token in target_tokens(target):
        if token in forms:
            return token
    return None


# ---- 範囲（環境の許可と production_hosts）----


def host_entry_problem(entry, wildcard=False):
    """許可・否定の一覧のホストの問題（None なら使える）。A ラベル・小文字・末尾のドットなし。IP の直書きも可"""
    if not isinstance(entry, str) or entry == "" or entry != entry.strip():
        return "host_invalid"
    if any(ord(ch) > 0x7F for ch in entry):
        return "host_non_ascii"
    if entry != entry.lower() or entry.endswith("."):
        return "host_not_normalized"
    if entry.startswith("*."):
        if not wildcard:
            return "wildcard_not_allowed"
        rest = entry[2:]
        labels = rest.split(".")
        if len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels):
            return "wildcard_too_broad"
        return None
    if ":" in entry:
        try:
            ipaddress.IPv6Address(entry)
        except ValueError:
            return "host_invalid"
        return None
    labels = entry.split(".")
    if _NUMERIC_LABEL.fullmatch(labels[-1]):
        return None if parse_ipv4_strict(entry) is not None else "host_invalid"
    if len(entry) > MAX_HOST_LENGTH or not all(_LABEL.fullmatch(label) for label in labels):
        return "host_invalid"
    return None


def production_hosts_problem(entries):
    """production_hosts の問題（None なら使える。空の一覧は使える〔警告して続行〕）"""
    if not isinstance(entries, list):
        return "production_hosts_invalid"
    for entry in entries:
        if host_entry_problem(entry, wildcard=True) is not None:
            return "production_hosts_invalid"
    return None


def _same_host(target, entry):
    if target.host_kind == "name":
        return target.host == entry
    ip = parse_address(entry)
    return ip is not None and target.address is not None and str(ip) == target.address


def production_match(target, entries):
    """production_hosts に当たるか（完全一致・明示したワイルドカード〔頂点のドメインも含める〕・IP の直書き。ポートは見ない）"""
    for entry in entries:
        if entry.startswith("*."):
            suffix = entry[2:]
            if target.host_kind == "name" and (target.host == suffix or target.host.endswith("." + suffix)):
                return True
        elif _same_host(target, entry):
            return True
    return False


def env_allow_problem(env):
    """環境の宣言（class と allow）の問題（None なら使える）。空・欠落・破損・過大な許可は拒む"""
    if not isinstance(env, dict):
        return "env_missing"
    if env.get("class") not in ("local", "staging", "production"):
        return "env_class_invalid"
    allow = env.get("allow")
    if not isinstance(allow, dict) or sorted(allow) != ["cidrs", "hosts", "ports"]:
        return "allow_invalid"
    hosts, cidrs, ports = allow["hosts"], allow["cidrs"], allow["ports"]
    if not isinstance(hosts, list) or not hosts or not isinstance(cidrs, list) or not isinstance(ports, list) or not ports:
        return "allow_empty"
    for host in hosts:
        problem = host_entry_problem(host)
        if problem is not None:
            return "allow_" + problem
    for port in ports:
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            return "allow_port_invalid"
    for cidr in cidrs:
        problem = cidr_problem(cidr)
        if problem is not None:
            return "allow_" + problem
    if env["class"] == "local":
        for cidr in cidrs:
            if address_kind(str(ipaddress.ip_network(cidr).network_address)) != "loopback":
                return "allow_local_not_loopback"
    return None


def _host_allowed(target, hosts):
    for entry in hosts:
        if _same_host(target, entry):
            return True
    return False


def address_allowed(value, env, host_kind="name"):
    """解決後（か直書き）のアドレス 1 件が環境の範囲の中か。(真偽, 区分)"""
    ip = parse_address(value)
    kind = address_kind(ip) if ip is not None else "invalid"
    if kind in ALWAYS_DENY_KINDS:
        return False, kind
    cidrs = env["allow"]["cidrs"]
    if env["class"] == "local":
        if kind != "loopback":
            return False, kind
        if cidrs and not any(ip in network for network in _networks(cidrs)):
            return False, kind
        return True, kind
    if kind == "loopback":
        return False, kind
    if cidrs:
        return any(ip in network for network in _networks(cidrs)), kind
    # CIDR を宣言していない名前は公開のアドレスだけ（公開の名前が想定外のプライベート・ループバックに解決したら拒否）
    return kind == "global", kind


def check_request(url, method, env, production_hosts, forms=None):
    """名前解決の前の判定（否定優先・既定拒否）。env は scope の environments の 1 件。判定器の例外も送らない側に倒す"""
    try:
        return _check_request(url, method, env, production_hosts, forms)
    except Exception:
        return _deny(CODE_OUT_OF_SCOPE, "internal_error")


def _check_request(url, method, env, production_hosts, forms):
    try:
        target = parse_url(url)
    except UrlRejected as exc:
        return _deny(CODE_OUT_OF_SCOPE, "url_" + exc.detail)
    # 否定を先に見る: production の宣言と production_hosts の一致は、許可の宣言の中身より先に拒む
    if isinstance(env, dict) and env.get("class") == "production":
        return _deny(CODE_PROD, "env_production", target)
    problem = production_hosts_problem(production_hosts)
    if problem is not None:
        return _deny(CODE_OUT_OF_SCOPE, problem, target)
    if production_match(target, production_hosts):
        return _deny(CODE_PROD, "production_host", target)
    problem = env_allow_problem(env)
    if problem is not None:
        return _deny(CODE_OUT_OF_SCOPE, problem, target)
    warnings = [] if production_hosts else ["production_hosts_empty"]
    if method not in METHODS:
        return _deny(CODE_STATE_CHANGE, "method", target, warnings)
    try:
        hit = verb_hit(target, forms)
    except NetPolicyError:
        return _deny(CODE_OUT_OF_SCOPE, "verb_list_unavailable", target, warnings)
    if hit is not None:
        return _deny(CODE_STATE_CHANGE, "verb", target, warnings)
    if not _host_allowed(target, env["allow"]["hosts"]):
        return _deny(CODE_OUT_OF_SCOPE, "host_not_allowed", target, warnings)
    if target.port not in env["allow"]["ports"]:
        return _deny(CODE_OUT_OF_SCOPE, "port_not_allowed", target, warnings)
    if target.host_kind != "name":
        ok, kind = address_allowed(target.address, env, target.host_kind)
        if not ok:
            return _deny(CODE_OUT_OF_SCOPE, "address_" + kind, target, warnings)
    return Decision(True, None, None, target, warnings)


def _addresses_to_judge(addresses):
    """判定するアドレスの列（全件。1 件でも範囲の外なら送らない）"""
    return list(addresses)


def check_resolved(decision, env, addresses, production_addresses=()):
    """名前解決の後の判定（全件が範囲の中）。decision は check_request の許可。判定したアドレスを持つ Decision を返す"""
    if not isinstance(decision, Decision) or not decision.allow:
        return decision if isinstance(decision, Decision) else _deny(CODE_OUT_OF_SCOPE, "internal_error")
    try:
        return _check_resolved(decision, env, addresses, production_addresses)
    except Exception:
        return _deny(CODE_OUT_OF_SCOPE, "internal_error", decision.target)


def _check_resolved(decision, env, addresses, production_addresses):
    target = decision.target
    warnings = list(decision.warnings)
    if target.host_kind != "name":
        addresses = [target.address]
    if not isinstance(addresses, (list, tuple)) or not addresses:
        return _deny(CODE_UNREACHABLE, "resolve_empty", target, warnings)
    judged = []
    for value in _addresses_to_judge(addresses):
        ok, kind = address_allowed(value, env, target.host_kind)
        if not ok:
            return _deny(CODE_OUT_OF_SCOPE, "resolved_" + kind, target, warnings)
        text = str(parse_address(value))
        if text not in judged:
            judged.append(text)
    production = set()
    for value in production_addresses or ():
        ip = parse_address(value)
        if ip is not None:
            production.add(str(ip))
    if production.intersection(judged):
        warnings.append("same_ip_as_production")
    return Decision(True, None, None, target, warnings, judged)


def decide(url, method, env, production_hosts, resolver, production_addresses=(), forms=None):
    """check_request → 名前解決（1 回だけ）→ check_resolved。resolver(host, port) -> アドレスの列。例外は到達不能として送らない"""
    first = check_request(url, method, env, production_hosts, forms)
    if not first.allow:
        return first
    target = first.target
    if target.host_kind != "name":
        return check_resolved(first, env, [target.address], production_addresses)
    try:
        addresses = list(resolver(target.host, target.port) or [])
    except Exception:
        return _deny(CODE_UNREACHABLE, "resolve_failed", target, first.warnings)
    return check_resolved(first, env, addresses, production_addresses)


def follows_redirect(status=None, location=None):
    """リダイレクトは追わない（3xx はそのまま応答として扱う）"""
    return False


def proxy_setting(network):
    """scope の network.proxy（http://host:port。userinfo なし）。(値か None, 表示の行か None, 誤りか None)。
    環境変数のプロキシは使わない（起動の直後に消している）"""
    network = network if isinstance(network, dict) else {}
    value = network.get("proxy")
    if value in (None, ""):
        return None, None, None
    try:
        target = parse_url(value)
    except UrlRejected as exc:
        return None, None, "proxy_" + exc.detail
    if target.scheme != "http" or target.path != "/" or target.query:
        return None, None, "proxy_form"
    return target.origin(), "プロキシ経由: 解決後アドレスの検査なし", None


def intel_destination_ok(url):
    """依存の照会の宛先の判定（intel/intel_net が送る前に呼ぶ）。https・443・固定の照会先のホストだけ"""
    try:
        target = parse_url(url)
    except UrlRejected:
        return False
    return target.scheme == "https" and target.port == 443 and target.host_kind == "name" and target.host in INTEL_HOSTS


# ---- TLS の設定の決まり（probe・intel・refresh の送信路が同じ決まりで作る）----

# 暗号の強さの下限（OpenSSL の security level。2 は 112 ビット相当で、RSA と DH の鍵は 2048 ビット以上・楕円曲線の鍵は 224 ビット
# 以上・SHA-1 の署名を使わない）。3.10 からの Python の既定と同じ
TLS_SECURITY_LEVEL = 2
# TLS 1.2 までの暗号の選び方（3.10 からの Python の既定と同じ。前方秘匿のある ECDHE・DHE と AES・ChaCha20 だけで、SHA-1 の MAC・
# DSA の認証・CCM を除く）。TLS 1.3 の暗号は、どの版も OpenSSL の既定（AES-GCM と ChaCha20 の 3 つ）で、ここでは変えない
TLS_CIPHERS = "ECDH+AESGCM:ECDH+CHACHA20:ECDH+AES:DHE+AES:!aNULL:!eNULL:!aDSS:!SHA1:!AESCCM"
# OpenSSL の値。ssl の定数は版で有無が違う（VERIFY_X509_PARTIAL_CHAIN は 3.10 から、OP_LEGACY_SERVER_CONNECT は 3.12 から）ので
# 値で持ち、定数のある版では試験が一致を確かめる
X509_STRICT = 0x20  # ssl.VERIFY_X509_STRICT（壊れた形の証明書を許す回避を使わない）
X509_PARTIAL_CHAIN = 0x80000  # ssl.VERIFY_X509_PARTIAL_CHAIN（信頼の置き場所の自己署名でない証明書も信頼の起点にする）
LEGACY_SERVER_CONNECT = 0x4  # ssl.OP_LEGACY_SERVER_CONNECT（安全な再ネゴシエーション〔RFC 5746〕に対応しないサーバにつなぐ）
# 再ネゴシエーションをしない・受けない選択肢（OpenSSL の 1.1.0h からの選択肢）の ssl の名前。ssl の定数の有無は、ssl を作った OpenSSL の
# 版で決まる。それより古い OpenSSL では同じビットが別の意味なので、値では持たず ssl の定数を使い、無ければ送らない
NO_RENEGOTIATION_NAME = "OP_NO_RENEGOTIATION"
# 名前の確かめで CN を見ない設定（hostname_checks_common_name = False）が効かない組: 3.9.3 より前の Python と、1.1.1l（版の 4 つ目の
# 数が 12）より前の OpenSSL（Python の既知の不具合。3.9.3 から Python の側で回避する）。この組では送らない
CN_FLAG_FIXED_PYTHON = (3, 9, 3)
CN_FLAG_FIXED_OPENSSL = (1, 1, 1, 12)


def _tls12_ciphers(context):
    """TLS 1.2 までの暗号の名前（優先の順）。TLS 1.3 の暗号は set_ciphers で変わらないので除く"""
    return [item.get("name") for item in context.get_ciphers() if isinstance(item, dict) and item.get("protocol") != "TLSv1.3"]


def harden_tls(context, ssl_module, version_info=None):
    """クライアントの TLS の設定（ssl.create_default_context の結果）を、Python と OpenSSL の版によらない決まりにそろえて返す。
    動いている版の既定（3.14 の既定〔OpenSSL 3〕を含む）より緩くしない。ssl_module は呼び手の ssl（このモジュールは import しない）。
    version_info は Python の版（試験で差し替える。既定は動いている版）
    - 証明書: 名前の確かめと検証を必須にし、X509_STRICT を足す（3.13 からの既定。3.12 までの既定には無い）。X509_PARTIAL_CHAIN は
      外す（3.13 からの既定には入る）。信頼の起点を、信頼の置き場所の自己署名の証明書に限るため。Windows の既定の読み込みは中間の CA
      の置き場所も読むので、付けると、そこにある中間の証明書だけで検証が通る。送る先は、固定の公開の照会先・点検先と、利用者の検証
      環境（範囲で CA のファイルを指定する手段は無い）で、検証が通らなければ送らない
    - 名前の確かめは SAN だけ（hostname_checks_common_name を False。SAN の無い証明書の CN を見ない。3.14 までのどの版の既定も CN を
      見る）。設定できない（OpenSSL 1.1.0 より前の ssl は読むだけ）・読み返して False でない・効かない組（CN_FLAG_FIXED_PYTHON より前の
      Python と CN_FLAG_FIXED_OPENSSL より前の OpenSSL）なら ValueError（呼び手は送らない）
    - 最低の版は TLS 1.2（今の最低がそれより高ければ下げない）。LEGACY_SERVER_CONNECT を外す（OpenSSL 3 の既定。1.1.1 は付ける）。
      再ネゴシエーション（TLS 1.2 まで。TLS 1.3 には無い）をしない・受けない（ssl の OP_NO_RENEGOTIATION を足す。どの版の既定にも
      無い）。ssl に定数が無い（OpenSSL 1.1.0h より前）か、足しても付かなければ ValueError（呼び手は送らない）
    - 暗号: security level は 2 以上（3.10 からは今の値を読み、それより高ければ下げない。3.9 は読めないので 2）。TLS 1.2 までの暗号は
      TLS_CIPHERS と今の一覧の積（今の一覧に無いものを足さない）。積が空なら ValueError（呼び手は送らない）"""
    version = tuple(sys.version_info[:3]) if version_info is None else tuple(version_info[:3])
    openssl = tuple(getattr(ssl_module, "OPENSSL_VERSION_INFO", ())[:4])
    no_renegotiation = getattr(ssl_module, NO_RENEGOTIATION_NAME, None)
    if isinstance(no_renegotiation, bool) or not isinstance(no_renegotiation, int) or int(no_renegotiation) <= 0:
        raise ValueError("再ネゴシエーションを止める設定がありません")
    if version < CN_FLAG_FIXED_PYTHON and openssl < CN_FLAG_FIXED_OPENSSL:
        raise ValueError("証明書の名前を SAN だけで確かめる設定が、この Python と OpenSSL の組では効きません")
    context.check_hostname = True
    context.verify_mode = ssl_module.CERT_REQUIRED
    try:
        context.hostname_checks_common_name = False
    except (AttributeError, TypeError, ValueError):
        raise ValueError("証明書の名前を SAN だけで確かめる設定ができません")
    if getattr(context, "hostname_checks_common_name", None) is not False:
        raise ValueError("証明書の名前を SAN だけで確かめる設定ができません")
    tls12 = ssl_module.TLSVersion.TLSv1_2
    if context.minimum_version < tls12:
        context.minimum_version = tls12
    context.verify_flags = (int(context.verify_flags) | X509_STRICT) & ~X509_PARTIAL_CHAIN
    context.options = (int(context.options) & ~LEGACY_SERVER_CONNECT) | int(no_renegotiation)
    if not int(context.options) & int(no_renegotiation):
        raise ValueError("再ネゴシエーションを止める設定がありません")
    level = getattr(context, "security_level", None)
    if isinstance(level, bool) or not isinstance(level, int) or level < TLS_SECURITY_LEVEL:
        level = TLS_SECURITY_LEVEL
    before = set(_tls12_ciphers(context))
    context.set_ciphers("@SECLEVEL=%d:%s" % (level, TLS_CIPHERS))
    chosen = [name for name in _tls12_ciphers(context) if name in before]
    if not chosen:
        raise ValueError("使える暗号がありません")
    context.set_ciphers("@SECLEVEL=%d:%s" % (level, ":".join(chosen)))
    return context


# ---- 上限と予定所要 ----


def interval_ms(env_class):
    """要求の間隔の下限（production は None = 送らない）"""
    return INTERVAL_MS.get(env_class)


def expected_ms(count, interval):
    """予定所要 = 件数 × 間隔 + 件数 × 1 秒（応答の見込み）"""
    return int(count) * int(interval) + int(count) * RESPONSE_ALLOWANCE_MS


def expected_seconds(count, interval):
    value = expected_ms(count, interval)
    return (value + 999) // 1000


def max_requests_per_run(env_class):
    """1 実行に入れてよい件数（200 件と、予定所要が 540 秒以内になる件数の小さいほう）"""
    interval = interval_ms(env_class)
    if interval is None:
        return 0
    return min(MAX_REQUESTS, (PLAN_MAX_S * 1000) // (interval + RESPONSE_ALLOWANCE_MS))


def probe_deadline_s(expected_s):
    """probe 自身の期限 = 予定所要 + 60 秒（上限 540 秒）"""
    return min(int(expected_s) + DEADLINE_MARGIN_S, PROBE_MAX_S)


def bash_timeout_ms(deadline_s):
    """probe を起動する Bash の timeout = min(600,000, (probe の期限 + 30) × 1,000) ミリ秒"""
    return min(BASH_TIMEOUT_CAP_MS, (int(deadline_s) + BASH_TIMEOUT_MARGIN_S) * 1000)


def split_count(count, env_class):
    """件数を 1 実行の分と残りに分ける。(この実行の件数, 残りの件数)"""
    limit = max_requests_per_run(env_class)
    now = min(int(count), limit)
    return now, int(count) - now


def limits_copy():
    """plan.json の limits に写す値"""
    return {
        "max_requests": MAX_REQUESTS,
        "interval_ms": dict(INTERVAL_MS),
        "response_allowance_ms": RESPONSE_ALLOWANCE_MS,
        "plan_max_s": PLAN_MAX_S,
        "deadline_margin_s": DEADLINE_MARGIN_S,
        "probe_max_s": PROBE_MAX_S,
        "bash_timeout_cap_ms": BASH_TIMEOUT_CAP_MS,
        "request_timeout_s": REQUEST_TIMEOUT_S,
        "concurrency": CONCURRENCY,
    }
