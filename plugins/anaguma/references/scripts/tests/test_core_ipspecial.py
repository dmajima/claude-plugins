"""IP アドレスの区分の表（core/ipspecial.py）の試験。

- Table: 表の形（厳密な CIDR・区分は nonpublic と special・同じ範囲を 2 回書かない・出典の RFC）と、接頭辞の長い行が勝つこと
- Fixed: 固定の行。3.9 と 3.14 の ipaddress で判定が分かれる値と、特別な用途の範囲の境目の値を、版によらない期待で固定する
- NotLaxer: 3.14 の ipaddress の判定の写し（REF_*。3.14.4 の ipaddress の定数）と全区間で比べる。区間は表と写しの範囲の境目で
  分け、各区間の先頭の値を見る（区分はどちらも範囲の所属だけで決まり、区間の中では変わらない。IPv4 射影は射影した IPv4 の
  区間で見る）。送信路の公開（is_public）は写しの公開に含まれ、lint の許可（is_nonpublic）は写しの公開でないものか
  マルチキャストに含まれる（3.14 の判定より緩くない）。3.14 で動いているときは、写しと動いている ipaddress の一致も見る
- SameTable: 送信路（intel_net・refresh_net の is_public_address）と lint（synthetic.ip_allowed）が同じ表を使う
公開のアドレスと特別な用途のアドレスは lint（checks/synthetic.py）に当たるので、区切りを , と ; にして書き、実行時に戻す
（ip()。この試験も同じ検査に掛かる）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ipaddress
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from checks import synthetic  # noqa: E402
from core import ipspecial  # noqa: E402
from intel import intel_net  # noqa: E402
from refresh import refresh_net  # noqa: E402

N, S, P = ipspecial.NONPUBLIC, ipspecial.SPECIAL, ipspecial.PUBLIC


def ip(text):
    """, を . に、; を : に戻す（lint に当たる値をソースに書かないため）"""
    return text.replace(",", ".").replace(";", ":")


FIXED = (
    # IPv4 の公開でない範囲（3.9 の ipaddress は 192.0.0.0/24 の 192.0.0.8 から先を公開とみなした）
    ("0.0.0.0", N), ("0.255.255.255", N), ("10.0.0.1", N), ("100.64.0.1", N), ("100.127.255.255", N), ("127.0.0.1", N),
    ("169.254.169.254", N), ("172.16.0.1", N), ("172.31.255.255", N), ("192.0.0.0", N), ("192.0.0.8", N), ("192.0.0.11", N),
    ("192.0.0.100", N), ("192.0.0.170", N), ("192.0.0.171", N), ("192.0.0.255", N), ("192.0.2.1", N), ("192.168.1.1", N),
    ("198.18.0.1", N), ("198.19.255.255", N), ("198.51.100.7", N), ("203.0.113.9", N), ("224.0.0.1", N),
    ("239.255.255.255", N), ("240.0.0.1", N), ("255.255.255.255", N),
    # IPv4 の特別な用途で globally reachable が真（3.14 の ipaddress は公開とみなす。送信路は接続せず、lint は指摘する）
    (ip("192,0,0,9"), S), (ip("192,0,0,10"), S), (ip("192,31,196,1"), S), (ip("192,52,193,1"), S), (ip("192,88,99,1"), S),
    (ip("192,88,99,2"), S), (ip("192,175,48,1"), S),
    # IPv4 の公開（範囲の境目のすぐ外）
    ("8.8.8.8", P), ("1.2.3.4", P), (ip("9,255,255,255"), P), (ip("11,0,0,0"), P), (ip("100,63,255,255"), P),
    (ip("100,128,0,0"), P), (ip("126,255,255,255"), P), (ip("128,0,0,0"), P), (ip("169,253,255,255"), P),
    (ip("169,255,0,0"), P), (ip("172,15,255,255"), P), (ip("172,32,0,0"), P), (ip("191,255,255,255"), P),
    (ip("192,0,1,0"), P), (ip("192,0,3,0"), P), (ip("192,167,255,255"), P), (ip("192,169,0,0"), P),
    (ip("198,17,255,255"), P), (ip("198,20,0,0"), P), (ip("223,255,255,255"), P),
    # IPv4 の読まない値（先頭ゼロ・8 進・16 進・省略形・範囲の外・ASCII でない数字・空白・空）
    ("010.0.0.1", None), ("09.09.09.09", None), ("0x7f.0.0.1", None), ("1.2.3", None), ("1.2.3.4.5", None),
    ("256.1.1.1", None), ("１.２.３.４", None), (" 1.2.3.4", None), ("", None),
    # IPv4 射影の IPv6 は射影した IPv4 で判定する（3.9 の ipaddress は公開の IPv4 の射影も公開でないとみなした）
    ("::ffff:10.0.0.1", N), ("::ffff:127.0.0.1", N), ("::ffff:192.0.0.8", N), ("::ffff:8.8.8.8", P),
    (ip(";;ffff;9,9,9,9"), P), (ip(";;ffff;192,0,0,9"), S), ("::ffff:a00:1", N),
    # IPv6 の公開でない範囲（3.9 の ipaddress は 64:ff9b:1::/48・2002::/16・3fff::/20 を公開とみなした）
    ("::", N), ("::1", N), ("64:ff9b:1::1", N), ("100::1", N), ("100::ffff:ffff:ffff:ffff", N), ("2001::1", N),
    ("2001:1::4", N), ("2001:2::1", N), ("2001:10::1", N), ("2001:40::1", N), ("2001:1ff:ffff:ffff:ffff:ffff:ffff:ffff", N),
    ("2001:db8::1", N), ("2002::1", N), ("3fff::1", N), ("3fff:fff:ffff:ffff:ffff:ffff:ffff:ffff", N), ("fc00::1", N),
    ("fd12:3456::1", N), ("fe80::1", N), ("febf::1", N), ("ff02::1", N), ("ff0e::1", N),
    # IPv6 の特別な用途（globally reachable が真か、公開のユニキャストの割り当ての外。3.14 の ipaddress は DNS-SD の SRP の
    # エニーキャストを除いて公開とみなす）
    (ip("64;ff9b;;1"), S), (ip("2001;1;;1"), S), (ip("2001;1;;2"), S), (ip("2001;1;;3"), S), (ip("2001;3;;1"), S),
    (ip("2001;4;112;;1"), S), (ip("2001;20;;1"), S), (ip("2001;2f;;1"), S), (ip("2001;30;;1"), S), (ip("2001;3f;;1"), S),
    (ip("2620;4f;8000;;1"), S), (ip("5f00;;1"), S), (ip(";;2"), S), (ip(";;1,2,3,4"), S), (ip("100;0;0;1;;1"), S),
    (ip("1fff;ffff;;"), S), (ip("4000;;1"), S), (ip("fe00;;1"), S), (ip("fec0;;1"), S),
    # IPv6 の公開
    ("2001:4860:4860::8888", P), ("2606:4700::1111", P), (ip("2000;;1"), P), (ip("2001;200;;1"), P),
    (ip("2620;4f;7fff;ffff;;"), P), (ip("3fff;1000;;1"), P), (ip("3fff;ffff;ffff;ffff;ffff;ffff;ffff;ffff"), P),
    # IPv6 の読まない値（ゾーン ID・射影の IPv4 の先頭ゼロ・形の誤り・空白・角括弧）
    ("fe80::1%eth0", None), ("::ffff:010.0.0.1", None), ("1::2::3", None), ("12345::", None), ("::g", None),
    ("1:2:3:4:5:6:7:8:9", None), ("::1 ", None), ("[::1]", None),
)

# 3.14.4 の ipaddress の定数の写し（IPv4 射影の範囲は射影した IPv4 で判定するので IPv6 の側には入れない）
REF_V4_PRIVATE = ("0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
                  "192.0.0.170/31", "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
                  "240.0.0.0/4", "255.255.255.255/32")
REF_V4_PRIVATE_EXCEPTIONS = (ip("192,0,0,9/32"), ip("192,0,0,10/32"))
REF_V4_SHARED = ("100.64.0.0/10",)  # is_private も is_global も偽
REF_V4_MULTICAST = ("224.0.0.0/4",)
REF_V6_PRIVATE = ("::1/128", "::/128", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20",
                  "fc00::/7", "fe80::/10")
REF_V6_PRIVATE_EXCEPTIONS = (ip("2001;1;;1/128"), ip("2001;1;;2/128"), ip("2001;3;;/32"), ip("2001;4;112;;/48"),
                             ip("2001;20;;/28"), ip("2001;30;;/28"))
REF_V6_MULTICAST = ("ff00::/8",)
MAPPED_V6 = "::ffff:0:0/96"


def _nets(texts):
    return tuple(ipaddress.ip_network(text) for text in texts)


class Ref(object):
    """3.14 の ipaddress の is_global と is_multicast の写し（IPv4 射影は射影した IPv4 で判定する。3.14 と同じ）"""

    def __init__(self):
        self.private = {4: _nets(REF_V4_PRIVATE), 6: _nets(REF_V6_PRIVATE)}
        self.exceptions = {4: _nets(REF_V4_PRIVATE_EXCEPTIONS), 6: _nets(REF_V6_PRIVATE_EXCEPTIONS)}
        self.shared = {4: _nets(REF_V4_SHARED), 6: ()}
        self.multicast = {4: _nets(REF_V4_MULTICAST), 6: _nets(REF_V6_MULTICAST)}

    @staticmethod
    def _unmap(address):
        mapped = address.ipv4_mapped if address.version == 6 else None
        return mapped if mapped is not None else address

    def is_global(self, address):
        address = self._unmap(address)
        version = address.version
        private = any(address in net for net in self.private[version]) and \
            not any(address in net for net in self.exceptions[version])
        return not private and not any(address in net for net in self.shared[version])

    def is_multicast(self, address):
        address = self._unmap(address)
        return any(address in net for net in self.multicast[address.version])

    def networks(self, version):
        found = []
        for table in (self.private, self.exceptions, self.shared, self.multicast):
            found.extend(table[version])
        return found


REF = Ref()


def segment_starts(version):
    """表と写しの範囲の境目で分けた区間の先頭（IPv6 は射影の範囲を除き、射影は IPv4 の区間で見る）"""
    rows = ipspecial.V4_ROWS if version == 4 else ipspecial.V6_ROWS
    networks = [ipaddress.ip_network(cidr) for cidr, _kind, _note in rows] + REF.networks(version)
    if version == 6:
        networks += [ipaddress.ip_network(ipspecial.V6_GLOBAL_UNICAST), ipaddress.ip_network(MAPPED_V6)]
    top = 2 ** (32 if version == 4 else 128)
    starts = {0}
    for network in networks:
        starts.add(int(network.network_address))
        end = int(network.broadcast_address) + 1
        if end < top:
            starts.add(end)
    make = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address
    mapped = ipaddress.ip_network(MAPPED_V6)
    return [make(value) for value in sorted(starts) if version == 4 or make(value) not in mapped]


def mapped_of(address):
    """IPv4 アドレスの射影（::ffff:a.b.c.d）"""
    return ipaddress.IPv6Address(int(ipaddress.IPv6Address("::ffff:0:0")) + int(address))


def all_points():
    points = segment_starts(4) + segment_starts(6)
    return points + [mapped_of(point) for point in segment_starts(4)]


class Table(unittest.TestCase):
    def test_rows(self):
        for version, rows in ((4, ipspecial.V4_ROWS), (6, ipspecial.V6_ROWS)):
            seen = set()
            for cidr, kind, note in rows:
                with self.subTest(cidr=cidr):
                    network = ipaddress.ip_network(cidr, strict=True)
                    self.assertEqual(network.version, version)
                    self.assertIn(kind, (N, S))
                    self.assertNotIn(network, seen)
                    seen.add(network)
                    self.assertIn("RFC ", note)
        self.assertEqual(ipaddress.ip_network(ipspecial.V6_GLOBAL_UNICAST).prefixlen, 3)
        self.assertEqual(ipspecial.KINDS, (N, S, P))

    def test_longest_prefix_wins(self):
        self.assertEqual(ipspecial.classify("192.0.0.11"), N)
        self.assertEqual(ipspecial.classify(ip("192,0,0,9")), S)
        self.assertEqual(ipspecial.classify("2001:1::4"), N)
        self.assertEqual(ipspecial.classify(ip("2001;1;;1")), S)

    def test_parse_objects_and_types(self):
        self.assertEqual(ipspecial.parse(ipaddress.ip_address("10.0.0.1")), ipaddress.IPv4Address("10.0.0.1"))
        self.assertEqual(ipspecial.parse(ipaddress.IPv6Address("::ffff:10.0.0.1")), ipaddress.IPv4Address("10.0.0.1"))
        self.assertEqual(ipspecial.parse("::1"), ipaddress.IPv6Address("::1"))
        for value in (None, 5, b"10.0.0.1", ["10.0.0.1"]):
            with self.subTest(value=value):
                self.assertIsNone(ipspecial.parse(value))
                self.assertIsNone(ipspecial.classify(value))
                self.assertFalse(ipspecial.is_public(value))
                self.assertFalse(ipspecial.is_nonpublic(value))


class Fixed(unittest.TestCase):
    def test_fixed_rows(self):
        for value, expected in FIXED:
            with self.subTest(value=value):
                self.assertEqual(ipspecial.classify(value), expected)
                self.assertEqual(ipspecial.is_public(value), expected == P)
                self.assertEqual(ipspecial.is_nonpublic(value), expected == N)


class NotLaxer(unittest.TestCase):
    def test_not_laxer_than_314(self):
        for point in all_points():
            with self.subTest(point=str(point)):
                kind = ipspecial.classify(point)
                self.assertIn(kind, ipspecial.KINDS)
                if kind == P:
                    # 送信路が接続するのは、3.14 の判定でも公開のユニキャスト
                    self.assertTrue(REF.is_global(point) and not REF.is_multicast(point))
                if kind == N:
                    # lint が許すのは、3.14 の判定でも公開でないかマルチキャスト
                    self.assertTrue(not REF.is_global(point) or REF.is_multicast(point))

    def test_mapped_follows_ipv4(self):
        for point in segment_starts(4):
            with self.subTest(point=str(point)):
                self.assertEqual(ipspecial.classify(mapped_of(point)), ipspecial.classify(point))

    def test_reference_matches_running_314(self):
        # 写しの誤りを見つける（写しは 3.14.4 の定数。ほかの版の ipaddress は判定が違うので比べない）
        if sys.version_info[:2] != (3, 14):
            self.skipTest("環境: 写しと動いている ipaddress の一致は 3.14 でだけ確かめる（今は %d.%d）" % sys.version_info[:2])
        for point in all_points():
            with self.subTest(point=str(point)):
                self.assertEqual(REF.is_global(point), point.is_global)
                self.assertEqual(REF.is_multicast(point), point.is_multicast)


class SameTable(unittest.TestCase):
    def test_send_paths_and_lint_use_the_table(self):
        values = [value for value, _expected in FIXED] + [str(point) for point in all_points()]
        for value in values:
            with self.subTest(value=value):
                kind = ipspecial.classify(value)
                self.assertEqual(intel_net.is_public_address(value), kind == P)
                self.assertEqual(refresh_net.is_public_address(value), kind == P)
                self.assertEqual(synthetic.ip_allowed(value), None if kind is None else kind == N)


if __name__ == "__main__":
    unittest.main()
