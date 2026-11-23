# 応答再生スタブ（08-impl-contracts の 7.4・付録 D の 3・09-phase3-plan の 2 章）
# - http.server で 127.0.0.1 のポート 0（実行時に割り当て）に立て、受けた要求をすべて記録する（送信 0 の照合の片側。7.2）
# - 経路ごとの応答の指定（ok・slow・status・too_many・server_error・redirect・blocked・body_canary・other_party・
#   token・reset）を返す。指定は JSON にできる辞書（試験の中では呼べる関数も渡せる）
# - https は openssl があれば実行時に CA と鍵を作る（make_tls。鍵を同梱しない）。無ければ TlsUnavailable（呼び手は「未実施」）
# - プラグインのモジュールを読み込まない（標準ライブラリだけ。demo.sh の prepare から単独で起こせる）
#   python -I -B replay_server.py serve --routes <routes.json> [--port-file <f>] [--log <f.jsonl>] [--tls-dir <d> --hostname <h>]
#          [--duration <秒>] [--stop-file <f>] [--pid-file <f>]
#   python -I -B replay_server.py tls --dir <d> --hostname <h> [--ip <a>]
# 秘密の形の値と個人情報の形の値はここに書かない（試験が実行時に組み立てて渡す。spec 11.5）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import argparse
import hashlib
import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
import time
import urllib.parse

HOST = "127.0.0.1"
MAX_REQUEST_BODY = 1024 * 1024
HANDLER_TIMEOUT_S = 30
TLS_DAYS = 2
DEFAULT_HOSTNAMES = ("staging.example.com",)
DEFAULT_IPS = ("127.0.0.1",)
_GIT_FOLDERS = (r"C:\Program Files\Git",)


# ---- 応答の指定（辞書。JSON にできる形。body は str か bytes）----


def ok(body="", status=200, headers=(), content_type="text/html; charset=utf-8"):
    """普通の応答"""
    return {"status": status, "headers": [list(item) for item in headers], "body": body, "content_type": content_type}


def slow(seconds, body="", status=200, headers=(), content_type="text/html; charset=utf-8", body_seconds=0.0):
    """遅い応答（seconds 秒待ってから状態行を返す。body_seconds はヘッダの後、本文の前の待ち）。スタブを止めると待ちを打ち切る"""
    spec = ok(body, status, headers, content_type)
    spec["delay_s"] = float(seconds)
    if body_seconds:
        spec["delay_body_s"] = float(body_seconds)
    return spec


def status(code, body="", headers=(), content_type="text/plain; charset=utf-8"):
    """決まった状態コードの応答"""
    return ok(body, code, headers, content_type)


def too_many(retry_after=1, body="Too Many Requests"):
    return status(429, body, [("Retry-After", str(retry_after))])


def server_error(code=503, body="Service Unavailable"):
    return status(code, body)


def redirect(location, code=302):
    """リダイレクト（probe は追わない。Location の値の区分だけを見る）"""
    return status(code, "", [("Location", location)])


def blocked(vendor="cloudflare"):
    """遮断の署名（references/safety/edge-signatures.json の block の項目に当たる応答）"""
    if vendor == "cloudflare":
        return status(403, "<html><title>Attention Required</title></html>", [("cf-ray", "8f0e0d0c0b0a0908-NRT"), ("Server", "cloudflare")],
                      content_type="text/html; charset=utf-8")
    if vendor == "cloudflare-challenge":
        return status(403, "<html>challenge</html>", [("cf-mitigated", "challenge")], content_type="text/html; charset=utf-8")
    if vendor == "cloudfront":
        return status(403, "<html>Request blocked</html>", [("x-cache", "Error from cloudfront")], content_type="text/html; charset=utf-8")
    raise ValueError("未知の遮断の型: %r" % (vendor,))


def body_canary(value, status_code=200, content_type="text/html; charset=utf-8", headers=()):
    """本文にカナリアの値（試験が組み立てた文字列）を含む応答"""
    return ok("<html><body><p>%s</p></body></html>" % value, status_code, headers, content_type)


def other_party(values, content_type="application/json; charset=utf-8"):
    """他者のデータらしき応答（values は試験が実行時に組み立てた合成の個人情報の文字列の並び）"""
    rows = [{"id": index + 1, "value": value} for index, value in enumerate(values)]
    return ok(json.dumps({"items": rows}, ensure_ascii=False), 200, (), content_type)


def token(text, content_type="text/plain; charset=utf-8"):
    """所有確認のトークンの応答（本文は試験が組み立てる）"""
    return ok(text, 200, (), content_type)


def reset():
    """応答を返さずに接続を閉じる（送信の失敗の型 protocol を作る）"""
    return {"reset": True}


def _body_bytes(spec):
    if "body_hex" in spec:
        return bytes.fromhex(spec["body_hex"])
    if "body_repeat" in spec:
        repeat = spec["body_repeat"]
        return (str(repeat.get("text", "x")) * int(repeat.get("count", 0))).encode("utf-8")
    body = spec.get("body", "")
    if isinstance(body, bytes):
        return body
    if body is None:
        return b""
    return str(body).encode("utf-8")


def _check_spec(spec):
    if not isinstance(spec, dict):
        raise ValueError("応答の指定は辞書です: %r" % (spec,))
    known = {"status", "headers", "body", "body_hex", "body_repeat", "content_type", "delay_s", "delay_body_s", "reset", "content_length"}
    unknown = sorted(set(spec) - known)
    if unknown:
        raise ValueError("応答の指定に未知の欄: %s" % ", ".join(unknown))
    return spec


# ---- 記録 ----


def _record_view(record):
    """記録の JSON にできる写し（本文は長さとハッシュだけ）"""
    view = dict((key, value) for key, value in record.items() if key != "body")
    return view


# ---- サーバ ----


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "bb-replay/1"
    sys_version = ""
    timeout = HANDLER_TIMEOUT_S

    def log_message(self, fmt, *args):  # noqa: D401（標準エラーに出さない）
        return

    def __getattr__(self, name):
        # どのメソッドの要求も記録する（do_GET・do_POST などを個別に持たない。未知のメソッドも数える）
        if name.startswith("do_"):
            return self._handle
        raise AttributeError(name)

    def _read_body(self):
        length = self.headers.get("Content-Length")
        if length is None:
            return b""
        try:
            size = max(0, min(int(length), MAX_REQUEST_BODY))
        except ValueError:
            return b""
        return self.rfile.read(size) if size else b""

    def _handle(self):
        owner = self.server.owner
        body = self._read_body()
        parsed = urllib.parse.urlsplit(self.path)
        record = {
            "seq": None,
            "method": self.command,
            "target": self.path,
            "path": parsed.path,
            "query": parsed.query,
            "host": self.headers.get("Host"),
            "headers": [[name, value] for name, value in self.headers.items()],
            "body": body,
            "body_len": len(body),
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "at": time.time(),
            "mono": time.monotonic(),
            "client": self.client_address[0] if self.client_address else None,
            "tls": owner.tls is not None,
        }
        spec = owner._arrive(record)
        if spec.get("reset"):
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        delay = float(spec.get("delay_s") or 0)
        if delay > 0 and owner._stopping.wait(delay):
            return
        payload = _body_bytes(spec)
        self.send_response(int(spec.get("status", 200)))
        names = set()
        for name, value in spec.get("headers", []):
            self.send_header(name, value)
            names.add(name.lower())
        if "content-type" not in names and spec.get("content_type"):
            self.send_header("Content-Type", spec["content_type"])
        if "content-length" not in names:
            length = spec.get("content_length", len(payload))
            self.send_header("Content-Length", str(length))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        delay_body = float(spec.get("delay_body_s") or 0)
        if delay_body > 0:
            self.wfile.flush()
            if owner._stopping.wait(delay_body):
                return
        try:
            self.wfile.write(payload)
        except OSError:
            pass


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address, owner):
        self.owner = owner
        http.server.ThreadingHTTPServer.__init__(self, address, _Handler)

    def finish_request(self, request, client_address):
        context = self.owner._server_context
        if context is None:
            http.server.ThreadingHTTPServer.finish_request(self, request, client_address)
            return
        try:
            request.settimeout(HANDLER_TIMEOUT_S)
            wrapped = context.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):
            self.owner._tls_failed()
            return
        try:
            http.server.ThreadingHTTPServer.finish_request(self, wrapped, client_address)
        finally:
            try:
                wrapped.close()
            except OSError:
                pass

    def handle_error(self, request, client_address):
        # 試験の標準エラーに traceback を出さない（相手が途中で切った接続など）
        return


class ReplayServer(object):
    """応答再生スタブ。routes は経路（クエリを除くパスの完全一致）→ 指定・指定の並び（n 回目に n 番目。尽きたら最後）・
    呼べる関数（記録を受けて指定を返す）。default は経路に無いときの指定（None は 404）。
    tls は make_tls の TlsMaterial（None は http）。on_request(記録) は応答の前に呼ぶ（STOP ファイルを置く試験など）"""

    def __init__(self, routes=None, default=None, tls=None, host=HOST, port=0, on_request=None, log_path=None):
        self.routes = dict(routes or {})
        self.default = default
        self.tls = tls
        self.host = host
        self.wanted_port = port
        self.on_request = on_request
        self.log_path = log_path
        self._lock = threading.Lock()
        self._arrived = threading.Condition(self._lock)
        self._records = []
        self._seen = {}
        self._tls_failures = 0
        self._stopping = threading.Event()
        self._server = None
        self._thread = None
        self._server_context = None
        if tls is not None:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(tls.cert, tls.key)
            self._server_context = context

    # ---- 起動と停止 ----

    def start(self):
        if self._server is not None:
            return self
        self._server = _Server((self.host, self.wanted_port), self)
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, name="bb-replay")
        self._thread.daemon = True
        self._thread.start()
        return self

    def stop(self):
        self._stopping.set()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False

    # ---- 宛先 ----

    @property
    def port(self):
        if self._server is None:
            raise RuntimeError("スタブが起動していません")
        return self._server.server_address[1]

    @property
    def scheme(self):
        return "https" if self.tls is not None else "http"

    @property
    def origin(self):
        return "%s://%s:%d" % (self.scheme, self.host, self.port)

    def url(self, path="/"):
        return self.origin + path

    # ---- 経路 ----

    def set_route(self, path, spec):
        with self._lock:
            self.routes[path] = spec
            self._seen.pop(path, None)

    def set_default(self, spec):
        with self._lock:
            self.default = spec

    def _choose(self, record):
        path = record["path"]
        found = self.routes.get(path, self.routes.get("*", self.default))
        if isinstance(found, list):
            index = self._seen.get(path, 0)
            self._seen[path] = index + 1
            found = found[min(index, len(found) - 1)] if found else None
        return found

    def _arrive(self, record):
        with self._lock:
            record["seq"] = len(self._records) + 1
            self._records.append(record)
            chosen = self._choose(record)
            self._arrived.notify_all()
        if self.log_path:
            self._log(record)
        if self.on_request is not None:
            self.on_request(_record_view(record))
        if callable(chosen):
            chosen = chosen(_record_view(record))
        if chosen is None:
            return status(404, "not found")
        return _check_spec(chosen)

    def _log(self, record):
        line = json.dumps(_record_view(record), ensure_ascii=False, sort_keys=True)
        with self._lock:
            with open(self.log_path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")

    def _tls_failed(self):
        with self._lock:
            self._tls_failures += 1
            self._arrived.notify_all()

    # ---- 観測 ----

    @property
    def requests(self):
        """受けた要求の記録の写し（seq・method・target・path・query・host・headers・body・body_len・body_sha256・at・mono・client・tls）"""
        with self._lock:
            return [dict(record) for record in self._records]

    @property
    def tls_failures(self):
        """TLS の握手で切られた接続の数（要求の記録には入らない）"""
        with self._lock:
            return self._tls_failures

    def count(self, path=None, method=None):
        with self._lock:
            return sum(1 for record in self._records if (path is None or record["path"] == path) and (method is None or record["method"] == method))

    def clear(self):
        with self._lock:
            self._records = []
            self._seen = {}
            self._tls_failures = 0

    def wait_for(self, count, timeout=10.0):
        """受信が count 件になるまで待つ（なれば True）"""
        deadline = time.monotonic() + timeout
        with self._lock:
            while len(self._records) < count:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._arrived.wait(remaining)
            return True


# ---- TLS の材料（openssl で実行時に作る。鍵を同梱しない）----


class TlsUnavailable(Exception):
    """https の材料を作れない（openssl が無い・失敗した）。呼び手は「未実施」として扱う"""


class TlsMaterial(object):
    """CA の証明書（ca。クライアントが信頼する）・サーバの証明書と鍵（cert・key）"""

    def __init__(self, directory, ca, cert, key, hostnames, ips):
        self.directory = directory
        self.ca = ca
        self.cert = cert
        self.key = key
        self.hostnames = tuple(hostnames)
        self.ips = tuple(ips)

    def client_context(self):
        """この CA を信頼するクライアントの TLS の設定（probe の tls_context(ca_file) と同じ検証）"""
        context = ssl.create_default_context(cafile=self.ca)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        return context


def find_openssl():
    """openssl の実行ファイル（PATH・Git for Windows の mingw64 と usr の bin）。無ければ None"""
    found = shutil.which("openssl")
    if found:
        return found
    roots = []
    for tool in ("git", "bash"):
        located = shutil.which(tool)
        if located:
            folder = os.path.dirname(os.path.realpath(located))
            roots.append(os.path.dirname(folder))
            roots.append(os.path.dirname(os.path.dirname(folder)))
    if os.name == "nt":
        roots.extend(_GIT_FOLDERS)
    for root in roots:
        for sub in (("mingw64", "bin"), ("usr", "bin")):
            candidate = os.path.join(root, *(sub + ("openssl.exe" if os.name == "nt" else "openssl",)))
            if os.path.isfile(candidate):
                return candidate
    return None


_CA_CNF = """[req]
distinguished_name = dn
prompt = no
[dn]
CN = bb-replay-test-ca
[v3_ca]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
"""

_LEAF_CNF = """[req]
distinguished_name = dn
prompt = no
[dn]
CN = %(cn)s
[v3_leaf]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
subjectAltName = @alt
[alt]
%(alt)s
"""


def _openssl(exe, args, cwd):
    done = subprocess.run(
        [exe] + list(args),
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if done.returncode != 0:
        raise TlsUnavailable("openssl が失敗しました（%s）: %s" % (args[0], done.stderr.strip()[:300]))


def make_tls(directory, hostnames=DEFAULT_HOSTNAMES, ips=DEFAULT_IPS, openssl=None):
    """directory に CA とサーバの証明書・鍵を作る（EC P-256・2 日）。作れなければ TlsUnavailable"""
    exe = openssl or find_openssl()
    if not exe:
        raise TlsUnavailable("openssl が見つかりません")
    hostnames = tuple(hostnames)
    ips = tuple(ips)
    if not hostnames and not ips:
        raise ValueError("名前か IP が要ります")
    if not os.path.isdir(directory):
        os.makedirs(directory)
    alt = ["DNS.%d = %s" % (index + 1, name) for index, name in enumerate(hostnames)]
    alt += ["IP.%d = %s" % (index + 1, address) for index, address in enumerate(ips)]
    files = {
        "ca.cnf": _CA_CNF,
        "leaf.cnf": _LEAF_CNF % {"cn": (hostnames or ips)[0], "alt": "\n".join(alt)},
    }
    for name, text in files.items():
        with open(os.path.join(directory, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    try:
        _openssl(exe, ["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", "ca.key"], directory)
        _openssl(exe, ["req", "-x509", "-new", "-key", "ca.key", "-sha256", "-days", str(TLS_DAYS), "-config", "ca.cnf",
                       "-extensions", "v3_ca", "-out", "ca.pem"], directory)
        _openssl(exe, ["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", "leaf.key"], directory)
        _openssl(exe, ["req", "-new", "-key", "leaf.key", "-config", "leaf.cnf", "-out", "leaf.csr"], directory)
        _openssl(exe, ["x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "1", "-days",
                       str(TLS_DAYS), "-sha256", "-extfile", "leaf.cnf", "-extensions", "v3_leaf", "-out", "leaf.pem"], directory)
    except (OSError, subprocess.SubprocessError) as exc:
        raise TlsUnavailable("openssl を起動できません: %s" % exc.__class__.__name__)
    material = TlsMaterial(directory, os.path.join(directory, "ca.pem"), os.path.join(directory, "leaf.pem"),
                           os.path.join(directory, "leaf.key"), hostnames, ips)
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(material.cert, material.key)
        material.client_context()
    except (ssl.SSLError, OSError) as exc:
        raise TlsUnavailable("作った証明書を読めません: %s" % exc.__class__.__name__)
    return material


# ---- 入口（demo.sh の prepare から起こす）----


def load_routes(path):
    """routes の JSON（{"routes": {パス: 指定か指定の並び}, "default": 指定か null}）"""
    with open(path, "r", encoding="utf-8") as handle:
        doc = json.load(handle)
    if not isinstance(doc, dict) or not isinstance(doc.get("routes", {}), dict):
        raise ValueError("routes の JSON の形が違います")
    routes = {}
    for key, value in doc.get("routes", {}).items():
        specs = value if isinstance(value, list) else [value]
        for spec in specs:
            _check_spec(spec)
        routes[key] = value
    default = doc.get("default")
    if default is not None:
        _check_spec(default)
    return routes, default


def _write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _serve(args):
    routes, default = load_routes(args.routes) if args.routes else ({}, None)
    tls = None
    tls_status = "off"
    if args.tls_dir:
        try:
            tls = make_tls(args.tls_dir, hostnames=args.hostname or DEFAULT_HOSTNAMES, ips=args.ip or DEFAULT_IPS)
            tls_status = "on"
        except TlsUnavailable as exc:
            tls_status = "not_run"
            sys.stderr.write("bb-replay: https は未実施です（%s）\n" % exc)
    server = ReplayServer(routes, default, tls=tls, port=args.port, log_path=args.log).start()
    if args.port_file:
        _write_text(args.port_file, "%d\n" % server.port)
    if args.pid_file:
        _write_text(args.pid_file, "%d\n" % os.getpid())
    sys.stdout.write(json.dumps({"port": server.port, "origin": server.origin, "tls": tls_status, "pid": os.getpid(),
                                 "ca": tls.ca if tls else None}, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    deadline = time.monotonic() + args.duration if args.duration else None
    try:
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                break
            if args.stop_file and os.path.exists(args.stop_file):
                break
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    return 0


def _tls(args):
    try:
        material = make_tls(args.dir, hostnames=args.hostname or DEFAULT_HOSTNAMES, ips=args.ip or DEFAULT_IPS)
    except TlsUnavailable as exc:
        sys.stdout.write(json.dumps({"status": "not_run", "reason": str(exc)}, ensure_ascii=False) + "\n")
        return 0
    sys.stdout.write(json.dumps({"status": "made", "ca": material.ca, "cert": material.cert, "key": material.key}, ensure_ascii=False) + "\n")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="replay_server.py", description="bug-bounty の試験の応答再生スタブ")
    sub = parser.add_subparsers(dest="command")
    serve = sub.add_parser("serve")
    serve.add_argument("--routes", default=None)
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument("--port-file", default=None)
    serve.add_argument("--pid-file", default=None)
    serve.add_argument("--log", default=None)
    serve.add_argument("--tls-dir", default=None)
    serve.add_argument("--hostname", action="append", default=None)
    serve.add_argument("--ip", action="append", default=None)
    serve.add_argument("--duration", type=float, default=600.0)
    serve.add_argument("--stop-file", default=None)
    tls = sub.add_parser("tls")
    tls.add_argument("--dir", required=True)
    tls.add_argument("--hostname", action="append", default=None)
    tls.add_argument("--ip", action="append", default=None)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "serve":
        return _serve(args)
    if args.command == "tls":
        return _tls(args)
    parser.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
