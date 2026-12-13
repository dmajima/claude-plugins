# IP アドレスの区分の表（IANA の特別な用途のアドレスの登録簿〔IPv4・IPv6〕に基づく、Python の版によらない明示の表）
# 送信路（intel/intel_net.py・refresh/refresh_net.py）の「接続してよい公開のアドレス」と、合成データの lint（checks/synthetic.py）の
# 「試験や例に書いてよいアドレス」を、この 1 か所の表で決める。ipaddress の is_private・is_global などは使わない（Python の版で
# 値が変わる。2024 年からの修正〔CVE-2024-4032 ほか〕の前後で、IPv4 射影の IPv6・192.0.0.0/24・2001::/23 の中の例外・2002::/16・
# 3fff::/20 の判定が違う）
# - 区分（classify の値）:
#   nonpublic: 公開でない範囲。登録簿で globally reachable が偽のもの（私設・ループバック・リンクローカル・例示・機器の試験など）、
#     N/A で 3.14 の ipaddress も公開でないとみなすもの、マルチキャスト、IPv4 の予約
#   special: 特別な用途の範囲のうち、登録簿で globally reachable が真か N/A のもの（エニーキャスト・AS112・AMT・NAT64 の既知の
#     接頭辞など）と、登録簿と 3.14 の ipaddress の判定が分かれるもの。IPv6 の 2000::/3 の外で表に無いもの（未割り当て・予約・
#     廃止したサイトローカル・IPv4 互換）も special
#   public: どれにも当たらない公開のユニキャスト（IPv4 は表の外のすべて。IPv6 は 2000::/3 の中で表の外）
# - 重なる行は接頭辞の長い行が勝つ（192.0.0.0/24 の中の 192.0.0.9/32 など）。IPv4 射影の IPv6（::ffff:a.b.c.d）は射影した IPv4 で
#   判定する
# - 読めない値は None（呼び手は止める側に倒す）。IPv4 は 10 進の 4 組だけを読み、先頭ゼロ・8 進・16 進・省略形・ASCII でない数字を
#   読まない（Python 3.9.5 より前の ipaddress は先頭ゼロを 10 進として読むので、自前で確かめる）。IPv6 はゾーン ID（%）を読まない
# - 使い方: 送信路は is_public が真のアドレスにだけ接続する（special にも接続しない）。lint は is_nonpublic が真の値だけを許す
#   （special と public を指摘する）。どちらも 3.14 の ipaddress の判定より緩くない（tests/test_core_ipspecial.py が、3.14 の判定の
#   写しと全区間で比べる）。登録簿が変わったら、行と試験を同じコミットで直す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ipaddress
import re

NONPUBLIC = "nonpublic"
SPECIAL = "special"
PUBLIC = "public"
KINDS = (NONPUBLIC, SPECIAL, PUBLIC)

# (範囲, 区分, 出典と名前)。出典は登録簿の各行が参照する RFC の番号
V4_ROWS = (
    ("0.0.0.0/8", NONPUBLIC, "RFC 791・RFC 1122: この網・この機器"),
    ("10.0.0.0/8", NONPUBLIC, "RFC 1918: 私設"),
    ("100.64.0.0/10", NONPUBLIC, "RFC 6598: 共有のアドレス空間"),
    ("127.0.0.0/8", NONPUBLIC, "RFC 1122: ループバック"),
    ("169.254.0.0/16", NONPUBLIC, "RFC 3927: リンクローカル"),
    ("172.16.0.0/12", NONPUBLIC, "RFC 1918: 私設"),
    ("192.0.0.0/24", NONPUBLIC, "RFC 6890: IETF のプロトコルの割り当て（RFC 7335・RFC 7600・RFC 8880 の割り当てを含む）"),
    ("192.0.0.9/32", SPECIAL, "RFC 7723: PCP のエニーキャスト（globally reachable が真）"),
    ("192.0.0.10/32", SPECIAL, "RFC 8155: TURN のエニーキャスト（globally reachable が真）"),
    ("192.0.2.0/24", NONPUBLIC, "RFC 5737: 例示（TEST-NET-1）"),
    ("192.31.196.0/24", SPECIAL, "RFC 7535: AS112-v4（globally reachable が真）"),
    ("192.52.193.0/24", SPECIAL, "RFC 7450: AMT（globally reachable が真）"),
    ("192.88.99.0/24", SPECIAL, "RFC 7526: 廃止した 6to4 の中継のエニーキャスト（RFC 6751 の 6a44 の中継を含む。3.14 の ipaddress は公開とみなす）"),
    ("192.168.0.0/16", NONPUBLIC, "RFC 1918: 私設"),
    ("192.175.48.0/24", SPECIAL, "RFC 7534: AS112 の直接の委任（globally reachable が真）"),
    ("198.18.0.0/15", NONPUBLIC, "RFC 2544: 機器の性能の試験"),
    ("198.51.100.0/24", NONPUBLIC, "RFC 5737: 例示（TEST-NET-2）"),
    ("203.0.113.0/24", NONPUBLIC, "RFC 5737: 例示（TEST-NET-3）"),
    ("224.0.0.0/4", NONPUBLIC, "RFC 5771: マルチキャスト"),
    ("240.0.0.0/4", NONPUBLIC, "RFC 1112: 予約（RFC 919・RFC 8190 の限定ブロードキャスト 255.255.255.255 を含む）"),
)
V6_ROWS = (
    ("::/128", NONPUBLIC, "RFC 4291: 未指定"),
    ("::1/128", NONPUBLIC, "RFC 4291: ループバック"),
    ("64:ff9b::/96", SPECIAL, "RFC 6052: IPv4 と IPv6 の変換の既知の接頭辞（NAT64。globally reachable が真）"),
    ("64:ff9b:1::/48", NONPUBLIC, "RFC 8215: IPv4 と IPv6 の変換（局所の利用）"),
    ("100::/64", NONPUBLIC, "RFC 6666: 捨てるだけの範囲"),
    ("2001::/23", NONPUBLIC, "RFC 2928: IETF のプロトコルの割り当て（RFC 4380 の Teredo・RFC 4843 の廃止した ORCHID を含む）"),
    ("2001:1::1/128", SPECIAL, "RFC 7723: PCP のエニーキャスト（globally reachable が真）"),
    ("2001:1::2/128", SPECIAL, "RFC 8155: TURN のエニーキャスト（globally reachable が真）"),
    ("2001:1::3/128", SPECIAL, "RFC 9665: DNS-SD の SRP のエニーキャスト（globally reachable が真）"),
    ("2001:2::/48", NONPUBLIC, "RFC 5180: 機器の性能の試験"),
    ("2001:3::/32", SPECIAL, "RFC 7450: AMT（globally reachable が真）"),
    ("2001:4:112::/48", SPECIAL, "RFC 7535: AS112-v6（globally reachable が真）"),
    ("2001:20::/28", SPECIAL, "RFC 7343: ORCHIDv2（globally reachable が真）"),
    ("2001:30::/28", SPECIAL, "RFC 9374: ドローンの識別子の DET（globally reachable が真）"),
    ("2001:db8::/32", NONPUBLIC, "RFC 3849: 例示"),
    ("2002::/16", NONPUBLIC, "RFC 3056: 6to4（登録簿は N/A。3.14 の ipaddress は公開でないとみなす）"),
    ("2620:4f:8000::/48", SPECIAL, "RFC 7534: AS112 の直接の委任（globally reachable が真）"),
    ("3fff::/20", NONPUBLIC, "RFC 9637: 例示"),
    ("5f00::/16", SPECIAL, "RFC 9602: SRv6 の SID（登録簿は偽だが、3.14 の ipaddress は公開とみなす。2000::/3 の外）"),
    ("fc00::/7", NONPUBLIC, "RFC 4193: 一意のローカル"),
    ("fe80::/10", NONPUBLIC, "RFC 4291: リンクローカル"),
    ("ff00::/8", NONPUBLIC, "RFC 4291: マルチキャスト"),
)
# IPv6 の公開のユニキャストの割り当て（IANA の IPv6 のアドレス空間の登録簿・RFC 4291）。外で表に無いものは special
V6_GLOBAL_UNICAST = "2000::/3"

_V4_TABLE = tuple((ipaddress.ip_network(cidr), kind) for cidr, kind, _note in V4_ROWS)
_V6_TABLE = tuple((ipaddress.ip_network(cidr), kind) for cidr, kind, _note in V6_ROWS)
_V6_UNICAST = ipaddress.ip_network(V6_GLOBAL_UNICAST)
_DEC_OCTET = re.compile(r"0|[1-9][0-9]{0,2}")
_V6_TEXT = re.compile(r"[0-9A-Fa-f:.]{2,45}")


def _parse_v4(text):
    """10 進の 4 組・先頭ゼロなし・各 0〜255 のときだけ IPv4Address"""
    parts = text.split(".")
    if len(parts) != 4:
        return None
    for part in parts:
        if not _DEC_OCTET.fullmatch(part) or int(part) > 255:
            return None
    return ipaddress.IPv4Address(text)


def _parse_v6(text):
    """16 進・コロン・（末尾の IPv4 の）ドットだけの IPv6。末尾の IPv4 も厳密に確かめる。ゾーン ID は読まない"""
    if not _V6_TEXT.fullmatch(text):
        return None
    if "." in text and _parse_v4(text.rsplit(":", 1)[-1]) is None:
        return None
    try:
        return ipaddress.IPv6Address(text)
    except ValueError:
        return None


def parse(value):
    """IP アドレスにする（IPv4 射影の IPv6 は IPv4 に直す）。文字列か ipaddress のアドレス。読めなければ None"""
    if isinstance(value, ipaddress.IPv4Address):
        return value
    if isinstance(value, ipaddress.IPv6Address):
        ip = value
    elif not isinstance(value, str):
        return None
    elif ":" in value:
        ip = _parse_v6(value)
    else:
        return _parse_v4(value)
    if ip is None:
        return None
    mapped = ip.ipv4_mapped
    return mapped if mapped is not None else ip


def classify(value):
    """区分（NONPUBLIC・SPECIAL・PUBLIC）。読めなければ None"""
    ip = parse(value)
    if ip is None:
        return None
    best = None
    for network, kind in (_V4_TABLE if ip.version == 4 else _V6_TABLE):
        if ip in network and (best is None or network.prefixlen > best[0].prefixlen):
            best = (network, kind)
    if best is not None:
        return best[1]
    if ip.version == 4 or ip in _V6_UNICAST:
        return PUBLIC
    return SPECIAL


def is_public(value):
    """送信路が接続してよい公開のユニキャストか（special・nonpublic・読めない値は偽）"""
    return classify(value) == PUBLIC


def is_nonpublic(value):
    """公開でない範囲か（lint が試験や例に許す値。special・public・読めない値は偽）"""
    return classify(value) == NONPUBLIC
