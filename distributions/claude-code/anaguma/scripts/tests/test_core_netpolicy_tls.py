"""TLS の設定の決まり（core/netpolicy.harden_tls）と、3 つの送信路（probe・intel・refresh）の tls_context の試験。

- Constants: 値で持つ OpenSSL の定数が、定数のある版の ssl の値と同じ
- Rules: 偽の設定で決まりの各項目（今の値より緩くしない形）を確かめる。3.9 のように security_level を読めない版・システムの決まりが
  厳しい版・TLS 1.3 だけの最低の版・使える暗号が無いとき・再ネゴシエーションを止める定数が無い ssl・CN を見ない設定ができないか
  効かない版（どれも送らない）
- SendPaths: 3 つの送信路の設定が同じで、動いている版の既定（3.14 の既定〔OpenSSL 3〕を含む）より緩くない。3.10 からの Python の
  既定の暗号の選び方（前方秘匿・SHA-1 の MAC なし）・再ネゴシエーションをしない・名前の確かめは SAN だけ
- Handshake: 127.0.0.1 の応答再生スタブ（tests/stubs/replay_server.py）に probe の送信の実体でつなぐ。EC の証明書は通り、1024 ビットの
  RSA の鍵の証明書は止まる（security level 2。3.9 の既定〔level 1〕では通る）。SAN の無い証明書は、CN が名前と同じでも止まる（CN を
  見る設定に戻すと通る）。外部には通信しない
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import ssl
import tempfile
import types
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2lib  # noqa: E402
from core import netpolicy  # noqa: E402
from intel import intel_net  # noqa: E402
from probe import probe_net  # noqa: E402
from refresh import refresh_net  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

MASK64 = (1 << 64) - 1
SEND_PATHS = (("probe", probe_net.tls_context), ("intel", intel_net.tls_context), ("refresh", refresh_net.tls_context))


def tls12(context):
    return [item["name"] for item in context.get_ciphers() if item["protocol"] != "TLSv1.3"]


def tls13(context):
    return [item["name"] for item in context.get_ciphers() if item["protocol"] == "TLSv1.3"]


def summary(context):
    return {
        "check_hostname": context.check_hostname,
        "verify_mode": context.verify_mode,
        "minimum": int(context.minimum_version),
        "flags": int(context.verify_flags),
        "options": int(context.options) & MASK64,
        "ciphers": tls12(context),
        "tls13": tls13(context),
        "level": getattr(context, "security_level", None),
        "common_name": context.hostname_checks_common_name,
    }


def fake_ssl(no_renegotiation=True, openssl=(3, 0, 0, 19, 0)):
    """harden_tls が読む ssl の名前だけを持つ偽物（再ネゴシエーションの定数の有無と OpenSSL の版を変える）"""
    module = types.SimpleNamespace(CERT_REQUIRED=ssl.CERT_REQUIRED, TLSVersion=ssl.TLSVersion, OPENSSL_VERSION_INFO=openssl)
    if no_renegotiation:
        module.OP_NO_RENEGOTIATION = ssl.OP_NO_RENEGOTIATION
    return module


class Constants(unittest.TestCase):
    def test_values_match_ssl(self):
        self.assertEqual(netpolicy.X509_STRICT, int(ssl.VERIFY_X509_STRICT))
        # 3.10 からの定数（3.9 には無い）と 3.12 からの定数。ある版で値を比べる
        if hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
            self.assertEqual(netpolicy.X509_PARTIAL_CHAIN, int(ssl.VERIFY_X509_PARTIAL_CHAIN))
        if hasattr(ssl, "OP_LEGACY_SERVER_CONNECT"):
            self.assertEqual(netpolicy.LEGACY_SERVER_CONNECT, int(ssl.OP_LEGACY_SERVER_CONNECT))
        self.assertEqual(netpolicy.TLS_SECURITY_LEVEL, 2)
        self.assertEqual(netpolicy.TLS_CIPHERS, "ECDH+AESGCM:ECDH+CHACHA20:ECDH+AES:DHE+AES:!aNULL:!eNULL:!aDSS:!SHA1:!AESCCM")
        # 再ネゴシエーションを止める選択肢は ssl の定数で引く（値で持たない。古い OpenSSL では同じビットが別の意味）
        self.assertEqual(netpolicy.NO_RENEGOTIATION_NAME, "OP_NO_RENEGOTIATION")
        self.assertFalse(hasattr(netpolicy, "NO_RENEGOTIATION"))
        # CN を見ない設定が効かない組の境目（3.9.3 より前の Python と 1.1.1l より前の OpenSSL）
        self.assertEqual((netpolicy.CN_FLAG_FIXED_PYTHON, netpolicy.CN_FLAG_FIXED_OPENSSL), ((3, 9, 3), (1, 1, 1, 12)))


class FakeContext(object):
    """ssl.SSLContext の偽物。set_ciphers は、TLS_CIPHERS なら PY の並び、名前の並びならその名前にする"""

    PY = ["ECDHE-ECDSA-AES256-GCM-SHA384", "ECDHE-RSA-AES256-GCM-SHA384", "ECDHE-RSA-CHACHA20-POLY1305", "DHE-RSA-AES128-GCM-SHA256"]

    def __init__(self, names, level=None, minimum=ssl.TLSVersion.MINIMUM_SUPPORTED, flags=0x8000, options=0x20000, common_name=True):
        self.names = list(names)
        self.calls = []
        self.check_hostname = False
        self.verify_mode = ssl.CERT_OPTIONAL
        if common_name is not None:
            self.hostname_checks_common_name = common_name
        self.minimum_version = minimum
        self.verify_flags = flags
        self.options = options
        if level is not None:
            self.security_level = level

    def get_ciphers(self):
        return [{"name": name, "protocol": "TLSv1.2"} for name in self.names] + [{"name": "TLS_AES_256_GCM_SHA384", "protocol": "TLSv1.3"}]

    def set_ciphers(self, spec):
        self.calls.append(spec)
        _level, _sep, rest = spec.partition(":")
        self.names = list(self.PY) if rest == netpolicy.TLS_CIPHERS else rest.split(":")


class Rules(unittest.TestCase):
    def test_without_security_level_like_39(self):
        # 3.9 の既定（暗号の一覧が広く、security_level を読めない・最低の版が無い・LEGACY_SERVER_CONNECT が付く）
        context = FakeContext(FakeContext.PY[::-1] + ["AES128-SHA", "ECDHE-RSA-AES128-SHA"], options=0x20000 | 0x4)
        self.assertIs(netpolicy.harden_tls(context, ssl), context)
        self.assertEqual(context.calls, ["@SECLEVEL=2:" + netpolicy.TLS_CIPHERS, "@SECLEVEL=2:" + ":".join(FakeContext.PY)])
        self.assertEqual(context.names, FakeContext.PY)
        self.assertEqual((context.check_hostname, context.verify_mode), (True, ssl.CERT_REQUIRED))
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        # LEGACY_SERVER_CONNECT を外し、再ネゴシエーションをしない選択肢を足す。名前の確かめは SAN だけ（CN を見ない）
        self.assertEqual((context.verify_flags, context.options), (0x8000 | 0x20, 0x20000 | int(ssl.OP_NO_RENEGOTIATION)))
        self.assertIs(context.hostname_checks_common_name, False)

    def test_like_314_partial_chain_is_removed(self):
        # 3.13 からの既定（X509_STRICT と X509_PARTIAL_CHAIN。security level 2）
        context = FakeContext(FakeContext.PY, level=2, minimum=ssl.TLSVersion.TLSv1_2, flags=0x8000 | 0x20 | 0x80000)
        netpolicy.harden_tls(context, ssl)
        self.assertEqual(context.verify_flags, 0x8000 | 0x20)
        self.assertEqual(context.calls[-1], "@SECLEVEL=2:" + ":".join(FakeContext.PY))
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_never_lower_than_now(self):
        # システムの決まりが厳しい（security level 3・TLS 1.3 だけ・暗号が少ない）ときは、それより緩くしない
        narrow = [FakeContext.PY[0], "ECDHE-ECDSA-AES128-SHA"]
        context = FakeContext(narrow, level=3, minimum=ssl.TLSVersion.TLSv1_3)
        netpolicy.harden_tls(context, ssl)
        self.assertEqual(context.calls[-1], "@SECLEVEL=3:" + FakeContext.PY[0])
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_3)
        # 低い level（1）と古い最低の版（TLS 1.0）は上げる
        context = FakeContext(FakeContext.PY, level=1, minimum=ssl.TLSVersion.TLSv1)
        netpolicy.harden_tls(context, ssl)
        self.assertTrue(context.calls[-1].startswith("@SECLEVEL=2:"))
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_no_usable_cipher(self):
        # 今の一覧と決まりの積が空なら ValueError（呼び手は送らない）
        context = FakeContext(["AES128-SHA", "DES-CBC3-SHA"])
        with self.assertRaises(ValueError):
            netpolicy.harden_tls(context, ssl)
        # 照会と点検の送信路は、接続の前に tls の失敗にする（動的確認の送信路は tls_config。test_probe_transport の偽の接続で見る）
        url = "https://api.osv.dev/v1/vulns/PYSEC-2026-3"
        fetchers = (("intel", lambda: intel_net.default_http_fetch({}, lambda host, port: ["93.184.216.34"]), intel_net.FetchError),
                    ("refresh", lambda: refresh_net.default_http_fetch(lambda host, port: ["93.184.216.34"]), refresh_net.FetchError))
        for name, make, error in fetchers:
            with self.subTest(path=name):
                with mock.patch.object(netpolicy, "harden_tls", side_effect=ValueError("使える暗号がありません")):
                    with self.assertRaises(error) as caught:
                        make()(method="GET", url=url, headers={}, body=None, timeout_s=1, max_bytes=10)
                self.assertEqual(caught.exception.kind, "tls")
        with mock.patch.object(netpolicy, "harden_tls", side_effect=ValueError("使える暗号がありません")):
            send = probe_net.default_transport(connector=lambda address, port, timeout: self.fail("接続しない"))
            with self.assertRaises(probe_net.TransportError) as caught:
                send(probe_net.Request("GET", "https", l2lib.STAGING_HOST, 443, "/", l2lib.PRIVATE_IP, {}))
        self.assertEqual(caught.exception.kind, "tls_config")

    def test_renegotiation_is_refused_on_every_version(self):
        # 3.9 の既定（options の LEGACY_SERVER_CONNECT あり）でも 3.14 の既定でも、再ネゴシエーションをしない選択肢を足す（どの版の
        # 既定にも無い）。ほかの選択肢のビットは残す
        for options in (0x20000 | 0x4, 0x82520050):
            with self.subTest(options=hex(options)):
                context = FakeContext(FakeContext.PY, options=options)
                netpolicy.harden_tls(context, ssl)
                self.assertEqual(context.options, (options & ~0x4) | int(ssl.OP_NO_RENEGOTIATION))

    def test_missing_settings_refuse_before_changing(self):
        # 決まりを満たせない ssl・設定では ValueError（呼び手は送らない）。定数と版の確かめは、設定を変える前に行う
        rows = (
            ("no_renegotiation_constant", fake_ssl(no_renegotiation=False), None),
            ("cn_flag_broken_pair", fake_ssl(openssl=(1, 1, 1, 9, 15)), (3, 9, 2)),
        )
        for name, module, version in rows:
            with self.subTest(row=name):
                context = FakeContext(FakeContext.PY)
                with self.assertRaises(ValueError):
                    netpolicy.harden_tls(context, module, version_info=version)
                self.assertEqual((context.check_hostname, context.hostname_checks_common_name, context.calls), (False, True, []))
        # 境目: 3.9.3 からの Python か、1.1.1l からの OpenSSL なら効くので通す
        for version, openssl in (((3, 9, 3), (1, 1, 1, 9, 15)), ((3, 9, 2), (1, 1, 1, 12, 15)), ((3, 14, 4), (3, 0, 0, 19, 0))):
            with self.subTest(python=version, openssl=openssl):
                context = FakeContext(FakeContext.PY)
                netpolicy.harden_tls(context, fake_ssl(openssl=openssl), version_info=version)
                self.assertIs(context.hostname_checks_common_name, False)

    def test_cn_flag_that_cannot_be_set_refuses(self):
        # CN を見ない設定ができない ssl（OpenSSL 1.1.0 より前の ssl は読むだけの属性）・設定しても読み返して False にならない設定は送らない
        class ReadOnly(FakeContext):
            @property
            def hostname_checks_common_name(self):
                return True

        class Ignored(FakeContext):
            @property
            def hostname_checks_common_name(self):
                return True

            @hostname_checks_common_name.setter
            def hostname_checks_common_name(self, value):
                pass

        for kind in (ReadOnly, Ignored):
            with self.subTest(context=kind.__name__):
                with self.assertRaises(ValueError):
                    netpolicy.harden_tls(kind(FakeContext.PY, common_name=None), ssl)

    def test_option_that_does_not_stick_refuses(self):
        # 再ネゴシエーションをしない選択肢が付かない設定（足しても読み返して無い）は送らない
        class Dropping(FakeContext):
            @property
            def options(self):
                return self._options

            @options.setter
            def options(self, value):
                self._options = int(value) & ~int(ssl.OP_NO_RENEGOTIATION)

        with self.assertRaises(ValueError):
            netpolicy.harden_tls(Dropping(FakeContext.PY), ssl)


class SendPaths(unittest.TestCase):
    def test_three_paths_are_the_same(self):
        summaries = [(name, summary(make())) for name, make in SEND_PATHS]
        for name, value in summaries[1:]:
            with self.subTest(path=name):
                self.assertEqual(value, summaries[0][1])

    def test_rules_on_the_running_version(self):
        for name, make in SEND_PATHS:
            context = make()
            with self.subTest(path=name, python="%d.%d" % sys.version_info[:2], openssl=ssl.OPENSSL_VERSION):
                self.assertTrue(context.check_hostname)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                self.assertGreaterEqual(int(context.minimum_version), int(ssl.TLSVersion.TLSv1_2))
                self.assertTrue(int(context.verify_flags) & netpolicy.X509_STRICT)
                self.assertFalse(int(context.verify_flags) & netpolicy.X509_PARTIAL_CHAIN)
                self.assertFalse(int(context.options) & netpolicy.LEGACY_SERVER_CONNECT)
                self.assertTrue(int(context.options) & int(ssl.OP_NO_RENEGOTIATION))
                self.assertIs(context.hostname_checks_common_name, False)
                level = getattr(context, "security_level", None)
                if level is not None:
                    self.assertGreaterEqual(level, netpolicy.TLS_SECURITY_LEVEL)
                # 3.10 からの既定の選び方: 前方秘匿（ECDHE・DHE）で、SHA-1 の MAC（名前の末尾が -SHA）・DSA の認証・CCM が無い
                names = tls12(context)
                self.assertTrue(names)
                for cipher in names:
                    self.assertTrue(cipher.startswith(("ECDHE-", "DHE-")), cipher)
                    self.assertFalse(cipher.endswith("-SHA"), cipher)
                    self.assertNotIn("DSS", cipher)
                    self.assertNotIn("CCM", cipher)

    def test_not_laxer_than_the_running_default(self):
        # 動いている版の create_default_context（3.14 では 3.13 からの既定）より緩くしない。PARTIAL_CHAIN と LEGACY_SERVER_CONNECT
        # を外すのは厳しくする向き
        default = ssl.create_default_context()
        hardened = probe_net.tls_context()
        lowest = int(ssl.TLSVersion.TLSv1_2) if int(default.minimum_version) < 0 else int(default.minimum_version)
        self.assertGreaterEqual(int(hardened.minimum_version), lowest)
        kept_flags = int(default.verify_flags) & ~netpolicy.X509_PARTIAL_CHAIN
        self.assertEqual(int(hardened.verify_flags) & kept_flags, kept_flags)
        kept_options = int(default.options) & MASK64 & ~netpolicy.LEGACY_SERVER_CONNECT
        self.assertEqual(int(hardened.options) & MASK64 & kept_options, kept_options)
        # 再ネゴシエーションをしない選択肢と、CN を見ない名前の確かめは、どの版の既定にも無い（厳しくする向き）
        self.assertFalse(int(default.options) & int(ssl.OP_NO_RENEGOTIATION))
        self.assertTrue(int(hardened.options) & int(ssl.OP_NO_RENEGOTIATION))
        self.assertEqual((default.hostname_checks_common_name, hardened.hostname_checks_common_name), (True, False))
        self.assertLessEqual(set(tls12(hardened)), set(tls12(default)))
        self.assertEqual(tls13(hardened), tls13(default))
        if hasattr(default, "security_level"):
            self.assertGreaterEqual(hardened.security_level, max(default.security_level, netpolicy.TLS_SECURITY_LEVEL))
        # 暗号は 3.10 からの選び方と今の一覧の積で、3.10 からの選び方の順
        scratch = ssl.create_default_context()
        scratch.set_ciphers("@SECLEVEL=2:" + netpolicy.TLS_CIPHERS)
        self.assertEqual(tls12(hardened), [name for name in tls12(scratch) if name in set(tls12(default))])

    def test_ca_file_is_kept(self):
        # CA のファイルを渡した設定（試験のスタブ）も同じ決まり
        folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-tlsr-"))
        self.addCleanup(shutil.rmtree, folder, True)
        try:
            material = rs.make_tls(folder)
        except rs.TlsUnavailable as exc:
            self.skipTest(l2lib.env_skip_reason("https の材料を作れない（%s）" % exc))
        for name, context in (("probe", probe_net.tls_context(material.ca)), ("intel", intel_net.tls_context(material.ca))):
            with self.subTest(path=name):
                self.assertEqual(summary(context), summary(refresh_net.tls_context()))


class Handshake(unittest.TestCase):
    """127.0.0.1 の応答再生スタブに、probe の送信の実体（tls_context(ca_file) と元の名前での検証）でつなぐ"""

    def setUp(self):
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-tlsh-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        try:
            self.material = rs.make_tls(self.folder)
        except rs.TlsUnavailable as exc:
            self.skipTest(l2lib.env_skip_reason("https の材料を作れない（%s）" % exc))

    def _send(self, context=None, server_context=None):
        """スタブに 1 件送る（context は送る側の TLS の設定。None なら probe の tls_context(ca_file)。server_context はスタブの
        サーバの側の設定を差し替える）"""
        stub = rs.ReplayServer({"/": rs.ok("secure")}, tls=self.material)
        if server_context is not None:
            stub._server_context = server_context
        stub.start()
        self.addCleanup(stub.stop)
        transport = l2lib.redirect_transport(l2lib.stub_route(stub), ca_file=self.material.ca, context=context)
        request = probe_net.Request("GET", "https", l2lib.STAGING_HOST, 443, "/", l2lib.PRIVATE_IP, {"User-Agent": "bb-test"})
        return stub, transport(request)

    def _weak_server_context(self):
        """同じ CA が署名した 1024 ビットの RSA の鍵の証明書（名前と拡張は EC の証明書と同じ）を出すサーバの側の設定。3.10 からの
        既定（security level 2）は 1024 ビットの鍵を読み込めないので、試験のサーバの側だけ level 0 にする"""
        exe = rs.find_openssl()
        if not exe:
            self.skipTest(l2lib.env_skip_reason("openssl が無い"))
        try:
            rs._openssl(exe, ["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:1024", "-out", "weak.key"], self.folder)
            rs._openssl(exe, ["req", "-new", "-key", "weak.key", "-config", "leaf.cnf", "-out", "weak.csr"], self.folder)
            rs._openssl(exe, ["x509", "-req", "-in", "weak.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "2", "-days",
                              str(rs.TLS_DAYS), "-sha256", "-extfile", "leaf.cnf", "-extensions", "v3_leaf", "-out", "weak.pem"],
                        self.folder)
        except rs.TlsUnavailable as exc:
            self.skipTest(l2lib.env_skip_reason("1024 ビットの RSA の証明書を作れない（%s）" % exc))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.set_ciphers("DEFAULT:@SECLEVEL=0")
        context.load_cert_chain(os.path.join(self.folder, "weak.pem"), os.path.join(self.folder, "weak.key"))
        return context

    # SAN の無い証明書の設定（スタブの証明書と同じ拡張から subjectAltName だけを除いた形。CN は送る先の名前）
    NOSAN_CNF = ("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = %s\n[v3_leaf]\nbasicConstraints = critical,CA:FALSE\n"
                 "keyUsage = critical,digitalSignature,keyEncipherment\nextendedKeyUsage = serverAuth\nsubjectKeyIdentifier = hash\n"
                 "authorityKeyIdentifier = keyid,issuer\n")

    def _nosan_server_context(self):
        """同じ CA が署名した、SAN の無い証明書（鍵はスタブの証明書と同じ。CN は l2lib.STAGING_HOST）を出すサーバの側の設定"""
        exe = rs.find_openssl()
        if not exe:
            self.skipTest(l2lib.env_skip_reason("openssl が無い"))
        with open(os.path.join(self.folder, "nosan.cnf"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.NOSAN_CNF % l2lib.STAGING_HOST)
        try:
            rs._openssl(exe, ["req", "-new", "-key", "leaf.key", "-config", "nosan.cnf", "-out", "nosan.csr"], self.folder)
            rs._openssl(exe, ["x509", "-req", "-in", "nosan.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "3", "-days",
                              str(rs.TLS_DAYS), "-sha256", "-extfile", "nosan.cnf", "-extensions", "v3_leaf", "-out", "nosan.pem"],
                        self.folder)
        except rs.TlsUnavailable as exc:
            self.skipTest(l2lib.env_skip_reason("SAN の無い証明書を作れない（%s）" % exc))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(os.path.join(self.folder, "nosan.pem"), os.path.join(self.folder, "leaf.key"))
        return context

    def test_certificate_without_san_is_refused(self):
        server = self._nosan_server_context()
        # 決まりの設定は SAN の無い証明書の CN を見ないので、CN が送る先の名前と同じでも、版によらず名前の確かめで止まる
        with self.assertRaises(probe_net.TransportError) as caught:
            self._send(server_context=server)
        self.assertEqual(caught.exception.kind, "tls_verify")
        # 対照: 同じ決まりの設定で CN を見る形に戻すと通る（止めたのは CN を見ないことだけで、証明書の形と信頼の起点は通る）
        relaxed = probe_net.tls_context(self.material.ca)
        relaxed.hostname_checks_common_name = True
        stub, response = self._send(context=relaxed, server_context=server)
        self.assertEqual((response.status, response.body, stub.count()), (200, b"secure", 1))

    def test_strict_compliant_certificate_passes(self):
        # スタブの EC P-256 の証明書（X509_STRICT の形に合う）は、版によらず検証を通る
        _stub, response = self._send()
        self.assertEqual((response.status, response.body), (200, b"secure"))

    def test_weak_rsa_key_is_refused(self):
        server = self._weak_server_context()
        # 決まりの設定（probe の tls_context。security level 2）は、版によらず 1024 ビットの鍵の証明書で止まり、要求は届かない
        # （証明書の検証の誤り。OpenSSL 1.1.1l と 3.0.19 のどちらも verify_code 66「EE certificate key too weak」）
        with self.assertRaises(probe_net.TransportError) as caught:
            self._send(server_context=server)
        self.assertEqual(caught.exception.kind, "tls_verify")
        # 対照: 動いている版の既定。3.9 の既定（security level 1）は通し、3.10 からの既定（level 2）は止める
        plain = ssl.create_default_context(cafile=self.material.ca)
        if hasattr(plain, "security_level"):
            with self.assertRaises(probe_net.TransportError) as caught:
                self._send(context=plain, server_context=server)
            self.assertEqual(caught.exception.kind, "tls_verify")
        else:
            stub, response = self._send(context=plain, server_context=server)
            self.assertEqual((response.status, stub.count()), (200, 1))


if __name__ == "__main__":
    unittest.main()
