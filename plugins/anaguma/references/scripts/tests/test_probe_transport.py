# 既定の送信の実体（probe_net.default_transport）の L1（SC-3・INV-02・INV-05・INV-26・INV-39）。
# 接続の関数と TLS の設定と時計を差し替え、偽のソケットに決まった応答を返させる（実際の通信をしない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import errno
import io
import os
import socket
import ssl
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from probe import probe_net  # noqa: E402

NETWORK_MODULES = ("socket", "ssl", "http", "urllib.request", "ftplib", "smtplib", "asyncio", "socketserver", "xmlrpc", "telnetlib", "poplib", "imaplib")


class FakeSocket(object):
    """送ったバイト列を残し、決まった応答のバイト列を makefile で返すソケットの偽物"""

    def __init__(self, reply):
        self.reply = reply
        self.sent = b""
        self.timeouts = []
        self.closed = False

    def sendall(self, data):
        self.sent += bytes(data)

    def makefile(self, mode="rb", *args, **kwargs):
        return io.BytesIO(self.reply)

    def settimeout(self, value):
        self.timeouts.append(value)

    def setsockopt(self, *args):
        return None

    def close(self):
        self.closed = True


class FakeTLSSocket(FakeSocket):
    def __init__(self, inner, server_hostname):
        FakeSocket.__init__(self, inner.reply)
        self.inner = inner
        self.server_hostname = server_hostname

    def sendall(self, data):
        self.inner.sendall(data)

    def version(self):
        return "TLSv1.3"

    def cipher(self):
        return ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)

    def getpeercert(self):
        return {"notAfter": "Dec 23 12:00:00 2026 GMT"}


class FakeContext(object):
    """TLS の設定の偽物（http.client が参照する欄を持つ）。wrap_socket の server_hostname を残す"""

    def __init__(self):
        self.verify_mode = ssl.CERT_REQUIRED
        self.check_hostname = True
        self.post_handshake_auth = None
        self.wrapped = []

    def set_alpn_protocols(self, protocols):
        return None

    def wrap_socket(self, sock, server_hostname=None, **kwargs):
        wrapped = FakeTLSSocket(sock, server_hostname)
        self.wrapped.append(wrapped)
        return wrapped


class Connector(object):
    def __init__(self, reply=b"", error=None):
        self.reply = reply
        self.error = error
        self.calls = []
        self.sockets = []

    def __call__(self, address, port, timeout):
        self.calls.append((address, port, timeout))
        if self.error is not None:
            raise self.error
        sock = FakeSocket(self.reply)
        self.sockets.append(sock)
        return sock


class Clock(object):
    def __init__(self, step=0.0):
        self.value = 100.0
        self.step = step

    def __call__(self):
        self.value += self.step
        return self.value


def http_reply(status=200, reason="OK", headers=(), body=b""):
    lines = ["HTTP/1.1 %d %s" % (status, reason)]
    lines.extend("%s: %s" % item for item in headers)
    if not any(name.lower() == "content-length" for name, _value in headers):
        lines.append("Content-Length: %d" % len(body))
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def request(method="GET", scheme="http", host="staging.example.com", port=8080, target="/p?q=1", address="10.20.30.40", max_bytes=1024):
    headers = {"User-Agent": "anaguma/test", "Accept": "*/*", "Connection": "close"}
    return probe_net.Request(method, scheme, host, port, target, address, headers, timeout_s=10, max_bytes=max_bytes)


class DefaultTransport(unittest.TestCase):
    def test_connects_to_the_judged_address_and_keeps_the_name_in_host(self):
        connector = Connector(http_reply(200, headers=[("Content-Type", "text/html")], body=b"hello"))
        send = probe_net.default_transport(connector=connector, clock=Clock())
        response = send(request())
        self.assertEqual(connector.calls, [("10.20.30.40", 8080, 10)])
        sent = connector.sockets[0].sent.decode("latin-1")
        self.assertTrue(sent.startswith("GET /p?q=1 HTTP/1.1\r\n"))
        self.assertIn("\r\nHost: staging.example.com:8080\r\n", sent)
        self.assertIn("\r\nUser-Agent: anaguma/test\r\n", sent)
        self.assertNotIn("Authorization", sent)
        self.assertNotIn("Cookie", sent)
        self.assertEqual((response.status, response.body, response.truncated), (200, b"hello", False))
        self.assertIn(("Content-Type", "text/html"), response.headers)

    def test_redirect_is_returned_not_followed(self):
        connector = Connector(http_reply(302, "Found", headers=[("Location", "https://evil.example/")]))
        response = probe_net.default_transport(connector=connector, clock=Clock())(request())
        self.assertEqual(response.status, 302)
        self.assertEqual(len(connector.calls), 1)

    def test_head_does_not_read_a_body(self):
        connector = Connector(http_reply(200, headers=[("Content-Length", "5")]))
        response = probe_net.default_transport(connector=connector, clock=Clock())(request(method="HEAD"))
        self.assertEqual((response.status, response.body), (200, b""))
        self.assertTrue(connector.sockets[0].sent.startswith(b"HEAD "))

    def test_body_is_cut_at_the_limit(self):
        connector = Connector(http_reply(200, body=b"a" * 3000))
        response = probe_net.default_transport(connector=connector, clock=Clock())(request(max_bytes=1000))
        self.assertEqual((len(response.body), response.truncated), (1000, True))

    def test_only_get_and_head(self):
        connector = Connector(http_reply())
        send = probe_net.default_transport(connector=connector, clock=Clock())
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "get"):
            with self.subTest(method=method):
                with self.assertRaises(probe_net.TransportError) as caught:
                    send(request(method=method))
                self.assertEqual(caught.exception.kind, "method")
        self.assertEqual(connector.calls, [])

    def test_address_must_be_an_ip(self):
        connector = Connector(http_reply())
        send = probe_net.default_transport(connector=connector, clock=Clock())
        for address in ("staging.example.com", None, "", "0x7f.1", "fe80::1%eth0"):
            with self.subTest(address=address):
                with self.assertRaises(probe_net.TransportError) as caught:
                    send(request(address=address))
                self.assertEqual(caught.exception.kind, "address")
        self.assertEqual(connector.calls, [])

    def test_failure_kinds(self):
        cases = (
            (Connector(error=ConnectionRefusedError()), "connect"),
            (Connector(error=socket.timeout()), "timeout"),
            # 3.9 の socket.timeout は OS の接続の時間切れ（TimeoutError。errno の ETIMEDOUT から作られる）と別の型（3.10 から同じ）。
            # 版によらず timeout にして、遮断器の連続の数え方をそろえる（3.9 で connect にすると、次のアドレスへ進み数えない）
            (Connector(error=TimeoutError()), "timeout"),
            (Connector(error=OSError(errno.ETIMEDOUT, "timed out")), "timeout"),
            (Connector(b"garbage\r\n\r\n"), "protocol"),
            (Connector(http_reply(999, "Weird")), "protocol"),
        )
        for connector, kind in cases:
            with self.subTest(kind=kind):
                with self.assertRaises(probe_net.TransportError) as caught:
                    probe_net.default_transport(connector=connector, clock=Clock())(request())
                self.assertEqual(caught.exception.kind, kind)

    def test_slow_body_times_out(self):
        connector = Connector(http_reply(200, body=b"b" * 200000))
        send = probe_net.default_transport(connector=connector, clock=Clock(step=4.0))
        with self.assertRaises(probe_net.TransportError) as caught:
            send(request(max_bytes=1024 * 1024))
        self.assertEqual(caught.exception.kind, "timeout")

    def test_https_uses_the_original_name_for_sni(self):
        context = FakeContext()
        connector = Connector(http_reply(200, body=b"ok"))
        send = probe_net.default_transport(connector=connector, context=context, clock=Clock())
        response = send(request(scheme="https", port=443, target="/"))
        self.assertEqual(connector.calls[0][:2], ("10.20.30.40", 443))
        self.assertEqual(context.wrapped[0].server_hostname, "staging.example.com")
        self.assertEqual(response.tls["version"], "TLSv1.3")
        self.assertEqual(response.tls["cipher"], "TLS_AES_256_GCM_SHA384")
        self.assertEqual(response.tls["bits"], 256)
        self.assertIsInstance(response.tls["not_after_epoch"], int)
        self.assertIn(b"\r\nHost: staging.example.com\r\n", connector.sockets[0].sent)

    def test_default_tls_context_verifies(self):
        context = probe_net.tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        # 検証の厳しさと暗号の強さは core/netpolicy.harden_tls の決まり（版によらない。tests/test_core_netpolicy_tls.py）
        self.assertTrue(int(context.verify_flags) & int(ssl.VERIFY_X509_STRICT))


class NetworkImports(unittest.TestCase):
    """probe のフォルダでネットワークの API を import するのは probe_net.py だけ（INV-39）"""

    def test_only_probe_net_imports_network_modules(self):
        folder = os.path.join(_SCRIPTS, "probe")
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            imported = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.append(node.module)
            network = [item for item in imported if any(item == module or item.startswith(module + ".") for module in NETWORK_MODULES)]
            with self.subTest(file=name):
                if name == "probe_net.py":
                    self.assertTrue(network)
                else:
                    self.assertEqual(network, [])

    def test_no_environment_reads_and_no_subprocess(self):
        folder = os.path.join(_SCRIPTS, "probe")
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                text = handle.read()
            with self.subTest(file=name):
                self.assertNotIn("os.environ", text)
                self.assertNotIn("os.getenv", text)
                self.assertNotIn("import subprocess", text)
                self.assertNotIn("open(", text)


if __name__ == "__main__":
    unittest.main()
