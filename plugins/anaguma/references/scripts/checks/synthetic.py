"""合成データの検査。

fixture・evals・デモ（対象の決めは distribution.py の「検査の対象」の節の (3)）の値が許可の集合の中にあること。
値の許可はこのモジュールの定数に理由つきで置く:
- FQDN（URL のホスト・メールのドメイン・よく使う TLD の裸のホスト名）: RFC 2606・6761 の予約名（.test・.example・.invalid・
  .localhost と example.com・example.net・example.org）・localhost・許可台帳の実在ドメイン（そのサブドメインを含む）。
  許可台帳は、intel_net・refresh_net の固定の照会先の URL のホストと knowledge/sources.json の URL のホストと、
  intel/lockfile.py の公開レジストリの定数のホスト
- IP アドレス: core/ipspecial の表で nonpublic のもの（ループバック・RFC 5737 の例示・私設・リンクローカル・予約・
  マルチキャストなど。表は送信路と同じで、Python の版によらない。IPv4 射影は射影した IPv4 で判定する）。特別な用途の範囲のうち
  globally reachable が真のもの（エニーキャストなど）と公開のアドレスは指摘する。試験のファイル（tests/ の下）に限り、
  REPRESENTATIVE_PUBLIC_ADDRESSES の代表の公開アドレスも許す
- 電話番号（evidence/pii-patterns.json の形）: 先頭 3 桁より後ろの数字がすべて 0 のもの（実在の番号に当たらない形）
- カード番号（pii-patterns.json の形・Luhn の検査に通るもの・発行者の番号の範囲にあるもの）: 決済事業者の公開の試験用の番号だけ
- 秘密らしい値（evidence/secret-patterns.json の形式の型。鍵と値の形の型は試験のコードにも当たるので除く）: 0 件。秘密の形の値は
  実行時に組み立て、ファイルに書かない
違反の内容には値を出さない（種類と所在だけ。秘密と個人情報の形の値を画面に出さないため）。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import ipaddress
import json
import re
import unicodedata

from checks import distribution
from core import ipspecial

PII = "references/evidence/pii-patterns.json"
SECRETS = "references/evidence/secret-patterns.json"
SOURCES = "references/knowledge/sources.json"
# 許可台帳: 固定の照会先の URL のホスト（文字列の定数の URL と *_HOST の定数）を持つモジュール
LEDGER_MODULES = ("references/scripts/intel/intel_net.py", "references/scripts/refresh/refresh_net.py",
                  "references/scripts/report/links.py")  # links は報告書に入れる外部の資料のページの決まった形（通信はしない）
# 許可台帳: 公開レジストリの定数（名前に PUBLIC を含み HOSTS で終わる定数）のホストを持つモジュール。
# 試験は本体が定数として持つ公開レジストリの名前で、公開レジストリの判定を確かめる
REGISTRY_MODULES = ("references/scripts/intel/lockfile.py",)
# RFC 2606・6761 の予約名（例示と試験のための名前で、実在の第三者に当たらない）
RESERVED_TLDS = ("test", "example", "invalid", "localhost")
RESERVED_DOMAINS = ("example.com", "example.net", "example.org")
# 公開の判定は公開のアドレスでしか試せず、予約された公開の範囲は無い。試験のファイル（tests/ の下）に限り、
# 次の代表の公開アドレスを許す（試験は偽の送信路で動き、値を外に送らない）。足すときはここに足し、理由を書く
REPRESENTATIVE_PUBLIC_ADDRESSES = frozenset(ipaddress.ip_address(value) for value in (
    "8.8.8.8", "2001:4860:4860::8888",              # 公開の DNS のアドレス（公開・CIDR の外の代表）
    "2606:4700::1111",                              # 公開の DNS の IPv6（IPv6 の公開の代表）
    "1.2.3.4",                                      # 公開のアドレスの判定の行の代表
    "151.101.1.1",                                  # 照会先の名前の解決の結果の代表（公開の CDN のアドレス）
    "93.184.216.34", "93.184.0.0", "93.184.216.0",  # 範囲の CIDR とその網のアドレスの代表（かつての例示のドメインの公開アドレス）
))
# 秘密の形式の型だけを使う（kv_・url_userinfo・conn_string_password・xml_password は試験のコードの代入にも当たる）
SECRET_SKIP_PREFIXES = ("kv_",)
SECRET_SKIP = ("url_userinfo", "conn_string_password", "xml_password")
# 決済事業者の公開の試験用のカード番号（Stripe・PayPal・各ブランドの開発者向けの文書の番号）
PUBLIC_TEST_CARDS = frozenset((
    "4242424242424242", "4111111111111111", "4012888888881881", "4000056655665556", "4222222222222",
    "5555555555554444", "5105105105105100", "2223003122003222", "5200828282828210",
    "378282246310005", "371449635398431", "6011111111111117", "6011000990139424",
    "30569309025904", "38520000023237", "3056930009020004", "3530111333300000", "3566002020360505",
    "6200000000000005",
))
CARD_PREFIX = re.compile(r"4|5[1-5]|2(?:2[2-9][1-9]|2[3-9][0-9]|[3-6][0-9]{2}|7[01][0-9]|720)|3[47]|30[0-5]|3[689]|35(?:2[89]|[3-8][0-9])|6011|64[4-9]|65|62")
URL = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://([^/?#\s\"'<>()\[\]{}|\\^`]+)")
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+@([A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+)")
BARE_TLDS = ("com", "net", "org", "jp", "gov", "edu", "uk", "de", "fr", "cn", "ru", "us", "xyz", "site", "online", "cloud", "dev")
BARE_HOST = re.compile(r"(?<![A-Za-z0-9._%+@/\-])((?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:" + "|".join(BARE_TLDS) +
                       r"))(?![A-Za-z0-9\-])")
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?")
IPV4 = re.compile(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])")
IPV6 = re.compile(r"(?<![0-9A-Fa-f:.])(?:[0-9A-Fa-f]{0,4}:){2,7}(?:(?:[0-9]{1,3}\.){3}[0-9]{1,3}|[0-9A-Fa-f]{0,4})(?![0-9A-Fa-f:.])")


def in_scope(rel):
    """対象は試験（検体を含む）・evals・デモ（決めは distribution.py の「検査の対象」の節の (3)）"""
    return distribution.is_synthetic_target(rel)


def _compile(pattern):
    flags = 0
    for name in pattern.get("flags") or []:
        flags |= getattr(re, name)
    return re.compile(pattern["regex"], flags)


def _patterns(root, rel):
    text = distribution.text_of(root, rel)
    try:
        return [(item, _compile(item)) for item in json.loads(text)["patterns"]]
    except (TypeError, ValueError, KeyError, re.error):
        return None


def _hosts_of(value):
    return [match.group(1) for match in URL.finditer(value)]


def _module_tree(root, rel):
    text = distribution.text_of(root, rel)
    if text is None:
        return None
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def ledger_hosts(root=None):
    """許可台帳の実在ドメイン"""
    root = distribution.pin(root)
    hosts = set()
    for rel in LEDGER_MODULES:
        tree = _module_tree(root, rel)
        for node in ast.walk(tree) if tree is not None else ():
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for host in _hosts_of(node.value):
                    hosts.add(_host_name(host))
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and \
                    any(isinstance(target, ast.Name) and target.id.endswith("_HOST") for target in node.targets):
                hosts.add(node.value.value.lower())
    for rel in REGISTRY_MODULES:
        tree = _module_tree(root, rel)
        for node in tree.body if tree is not None else ():
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and "PUBLIC" in target.id and
                                                    target.id.endswith("HOSTS") for target in node.targets):
                for value in ast.walk(node.value):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        hosts.add(_host_name(value.value))
    text = distribution.text_of(root, SOURCES)
    try:
        data = json.loads(text) if text is not None else None
    except ValueError:
        data = None
    stack = [data]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, str):
            hosts.update(_host_name(host) for host in _hosts_of(value))
    hosts.discard(None)
    return hosts


def _host_name(authority):
    """URL の authority からホスト名（小文字）を取り出す。名前でなければ None"""
    host = authority.rsplit("@", 1)[-1]
    if host.startswith("["):
        return None
    host = unicodedata.normalize("NFKC", host.split(":", 1)[0]).lower().rstrip(".")
    labels = host.split(".")
    if host == "localhost":
        return host
    if len(labels) < 2 or not all(LABEL.fullmatch(label) for label in labels) or not labels[-1].isalpha():
        return None
    return host


def domain_allowed(host, ledger):
    labels = host.split(".")
    if host == "localhost" or labels[-1] in RESERVED_TLDS:
        return True
    if any(host == domain or host.endswith("." + domain) for domain in RESERVED_DOMAINS):
        return True
    return any(host == known or host.endswith("." + known) for known in ledger)


def ip_allowed(value, in_tests=False):
    """IP として読めて許可の外（core/ipspecial の nonpublic でない。試験のファイルでは代表の公開アドレスを除く）なら False。
    読めなければ None（読み方は ipspecial.parse。IPv4 射影の IPv6〔::ffff:a.b.c.d〕は、射影した IPv4 と同じアドレスとして扱う）"""
    address = ipspecial.parse(value)
    if address is None:
        return None
    if in_tests and address in REPRESENTATIVE_PUBLIC_ADDRESSES:
        return True
    return ipspecial.is_nonpublic(address)


def _luhn(digits):
    total = 0
    for index, char in enumerate(reversed(digits)):
        number = int(char)
        if index % 2:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def phone_allowed(value):
    digits = re.sub(r"[^0-9]", "", value)
    if value.startswith("+81"):
        digits = "0" + digits[2:]
    return set(digits[3:]) <= {"0"}


def scan_text(rel, text, ledger, pii, secrets):
    problems = []

    def add(index, rule, detail):
        problems.append(distribution.violation(rel, distribution.line_of(text, index), rule, detail))

    # URL のホストが IP アドレスのときは、下の IPV4・IPV6 の走査が見る（同じ値を 2 件にしない）
    for match in URL.finditer(text):
        host = _host_name(match.group(1))
        if host is not None and not domain_allowed(host, ledger):
            add(match.start(), "synthetic.fqdn", "URL のホスト %s が許可の集合の外（RFC 2606 の予約名か許可台帳の実在ドメインにする）" % host)
    for match in EMAIL.finditer(text):
        host = _host_name(match.group(1))
        if host is not None and not domain_allowed(host, ledger):
            add(match.start(), "synthetic.email", "メールのドメイン %s が許可の集合の外" % host)
    for match in BARE_HOST.finditer(text):
        host = _host_name(match.group(1))
        if host is not None and not domain_allowed(host, ledger):
            add(match.start(), "synthetic.fqdn", "ホスト名 %s が許可の集合の外" % host)
    in_tests = distribution.is_test(rel)
    detail = "公開のユニキャストの IP アドレス（ループバックか RFC 5737 にする。試験で公開の代表が要るときは REPRESENTATIVE_PUBLIC_ADDRESSES に理由つきで足す）"
    v6_spans = []
    for match in IPV6.finditer(text):
        if ip_allowed(match.group(0), in_tests) is not None:
            v6_spans.append(match.span())
        if ip_allowed(match.group(0), in_tests) is False:
            add(match.start(), "synthetic.ip", detail)
    for match in IPV4.finditer(text):
        # IPv4 射影の IPv6（::ffff:a.b.c.d）の中の IPv4 は、IPv6 として 1 回だけ数える
        if any(start <= match.start() and match.end() <= end for start, end in v6_spans):
            continue
        if ip_allowed(match.group(0), in_tests) is False:
            add(match.start(), "synthetic.ip", detail)
    for item, compiled in pii:
        kind = item.get("kind")
        for match in compiled.finditer(text):
            value = match.group(0)
            if kind == "phone" and not phone_allowed(value):
                add(match.start(), "synthetic.phone", "電話番号の形の値（先頭 3 桁より後ろをすべて 0 にした形だけを使う）")
            elif kind == "card_number":
                digits = re.sub(r"[^0-9]", "", value)
                if _luhn(digits) and CARD_PREFIX.match(digits) and digits not in PUBLIC_TEST_CARDS:
                    add(match.start(), "synthetic.card", "カード番号の形の値（決済事業者の公開の試験用の番号だけを使う）")
    for item, compiled in secrets:
        for match in compiled.finditer(text):
            add(match.start(), "synthetic.secret", "秘密の形式（%s）の値の直書き（実行時に組み立てる）" % item.get("id"))
    return problems


def check(root=None):
    root = distribution.pin(root)
    pii = _patterns(root, PII)
    secrets = _patterns(root, SECRETS)
    problems = []
    if pii is None:
        problems.append(distribution.violation(PII, 0, "synthetic.patterns", "個人情報の形式の一覧を読めない（fail-closed）"))
    if secrets is None:
        problems.append(distribution.violation(SECRETS, 0, "synthetic.patterns", "秘密の形式の一覧を読めない（fail-closed）"))
    if problems:
        return problems
    pii = [(item, compiled) for item, compiled in pii if item.get("kind") in ("phone", "card_number")]
    secrets = [(item, compiled) for item, compiled in secrets
               if not str(item.get("id", "")).startswith(SECRET_SKIP_PREFIXES) and item.get("id") not in SECRET_SKIP]
    ledger = ledger_hosts(root)
    for item in distribution.text_entries(root):
        if in_scope(item.rel):
            problems.extend(scan_text(item.rel, item.text, ledger, pii, secrets))
    return problems
