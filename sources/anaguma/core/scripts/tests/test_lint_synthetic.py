"""合成データの lint の試験（AC-32・LD-65 の (2)・LD-72・spec 11.5。checks/synthetic.py の check）。

表の行: fixture・evals・デモの FQDN・メール・IP・電話・カード番号が許可の集合の中で、秘密の形式の値の直書きが無いこと。
許可台帳は intel_net・refresh_net の固定の照会先の URL のホストと knowledge/sources.json の URL のホスト（LD-65 の (2)）と、
intel/lockfile.py の公開レジストリの定数のホスト（LD-72 の (2)）。代表の公開アドレスは試験のファイルだけで許す（LD-72 の (1)）。
公開のアドレス・実在らしい電話番号・カード番号・秘密の形の値はソースに書かず、実行時に組み立てる（この試験も同じ検査に掛かる）。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import synthetic  # noqa: E402

# 実物の配布物への適用（LD-72 の (1)〜(4) を反映し、試験の表の IDN を .test に替えた後に有効にした）
APPLY_TO_DISTRIBUTION = True

COPY = (synthetic.PII, synthetic.SECRETS)
LEDGER_HOST = "registry." + "sample-ledger" + ".org"
REGISTRY_HOST = "registry." + "sample-pkgs" + ".org"
VCS_HOST = "code." + "sample-vcs" + ".org"
PUBLIC_HOST = "evil" + "corp" + ".com"
FIXTURE = ls.SCRIPTS + "tests/tables/x.json"
LOCKFILE = ("_NPM_PUBLIC_HOSTS = frozenset(['%s'])\n_VCS_HOSTS = frozenset(['%s'])\n" % (REGISTRY_HOST, VCS_HOST))


def representative_ipv4():
    return ".".join(["8"] * 4)


def representative_ipv6():
    return ":".join(["2001", "4860", "4860", "", "8888"])


def other_public_ipv4():
    return ".".join(["9"] * 4)


def other_public_ipv6():
    return ":".join(["2001", "4860", "4860", "", "8844"])


def special_ipv4():
    """特別な用途で globally reachable が真の範囲（PCP のエニーキャスト）"""
    return ".".join(["192", "0", "0", "9"])


def special_ipv6():
    """特別な用途で globally reachable が真の範囲（DNS-SD の SRP のエニーキャスト。3.14 の ipaddress は公開でないとみなす）"""
    return ":".join(["2001", "1", "", "3"])


def unallocated_ipv6():
    """IPv6 の公開のユニキャストの割り当ての外（未割り当て）"""
    return ":".join(["4000", "", "1"])


def luhn_number(prefix, length):
    digits = [int(char) for char in prefix]
    while len(digits) < length - 1:
        digits.append(7)
    for check in range(10):
        candidate = digits + [check]
        total = 0
        for index, digit in enumerate(reversed(candidate)):
            if index % 2:
                digit *= 2
                if digit > 9:
                    digit -= 9
            total += digit
        if total % 10 == 0:
            return "".join(str(digit) for digit in candidate)
    raise AssertionError("unreachable")


def tree(text, rel=FIXTURE, copy_patterns=True):
    files = {synthetic.SOURCES: json.dumps({"sources": [{"url": "https://" + LEDGER_HOST + "/feed"}]}),
             synthetic.REGISTRY_MODULES[0]: ls.py(LOCKFILE), rel: text}
    return files, (COPY if copy_patterns else ())


ROWS = (
    ("sy-001", tree("https://staging.example.com/ a@example.invalid 127.0.0.1 192.0.2.1 198.51.100.7 203.0.113.9 localhost x.test\n"), []),
    ("sy-002", tree("https://" + PUBLIC_HOST + "/x\n"), ["synthetic.fqdn"]),
    ("sy-003", tree("someone@" + PUBLIC_HOST + "\n"), ["synthetic.email"]),
    ("sy-004", tree("addr " + other_public_ipv4() + "\n"), ["synthetic.ip"]),
    ("sy-005", tree("addr " + other_public_ipv6() + "\n"), ["synthetic.ip"]),
    ("sy-006", tree("tel " + "-".join(["090", "1234", "5678"]) + "\n"), ["synthetic.phone"]),
    ("sy-007", tree("tel " + "-".join(["090", "0000", "0000"]) + "\n"), []),
    ("sy-008", tree("card " + luhn_number("4" + "5" * 5, 16) + "\n"), ["synthetic.card"]),
    ("sy-009", tree("card " + "42" * 8 + "\n"), []),
    ("sy-010", tree("key " + "AKIA" + "Q" * 16 + "\n"), ["synthetic.secret"]),
    ("sy-011", tree("https://" + LEDGER_HOST + "/x https://a." + LEDGER_HOST + "/y\n"), []),
    ("sy-012", tree("https://" + PUBLIC_HOST + "/x\n", rel="references/x.md"), []),
    ("sy-013", tree("224.0.0.1 10.0.0.5 169.254.1.1 ::1 fe80::1 2001:db8::1\n"), []),
    ("sy-014", tree("host www." + PUBLIC_HOST + " を使う\n"), ["synthetic.fqdn"]),
    ("sy-015", tree("mapped ::ffff:10.0.0.1 と ::ffff:127.0.0.1\n"), []),
    ("sy-016", tree("version 1.2.3 と 2.41.0\n"), []),
    ("sy-017", tree("本文\n", copy_patterns=False), ["synthetic.patterns", "synthetic.patterns"]),
    ("sy-018", tree("https://" + PUBLIC_HOST + "/x\n", rel="skills/s/evals/case-01_x.md"), ["synthetic.fqdn"]),
    ("sy-019", tree("jwt " + "eyJ" + "a" * 10 + ".eyJ" + "b" * 10 + "." + "c" * 10 + "\n"), ["synthetic.secret"]),
    ("sy-020", tree("http://" + other_public_ipv4() + "/x と http://[" + other_public_ipv6() + "]:8080/\n"), ["synthetic.ip", "synthetic.ip"]),
    ("sy-021", tree("addr " + representative_ipv4() + " と " + representative_ipv6() + "\n"), []),
    ("sy-022", tree("addr " + representative_ipv4() + "\n", rel="skills/s/evals/case-01_x.md"), ["synthetic.ip"]),
    ("sy-023", tree("https://" + REGISTRY_HOST + "/pkg/-/pkg-1.0.0.tgz\n"), []),
    ("sy-024", tree("https://" + VCS_HOST + "/x\n"), ["synthetic.fqdn"]),
    ("sy-025", tree("addr " + representative_ipv4() + "\n", rel=ls.SCRIPTS + "tests/bench/samples/app.py"), []),
    ("sy-026", tree("mapped ::ffff:" + representative_ipv4() + "\n"), []),
    ("sy-027", tree("mapped ::ffff:" + other_public_ipv4() + "\n"), ["synthetic.ip"]),
    # IP の区分は core/ipspecial の表で、Python の版によらない（3.9 の ipaddress は sy-027 の射影を公開でないとみなし、
    # 次の 4 つを公開とみなした）
    ("sy-028", tree("192.0.0.8 2002::1 3fff::1 64:ff9b:1::1\n"), []),
    # 特別な用途で globally reachable が真の範囲は指摘する
    ("sy-029", tree("anycast " + special_ipv4() + " と " + special_ipv6() + "\n"), ["synthetic.ip", "synthetic.ip"]),
    # 先頭ゼロの IPv4 は読まない（3.9.5 より前の ipaddress は 10 進として読んだ）
    ("sy-030", tree("addr 09.09.09.09\n"), []),
    # IPv6 の公開のユニキャストの割り当ての外（未割り当て）は指摘する
    ("sy-031", tree("addr " + unallocated_ipv6() + "\n"), ["synthetic.ip"]),
)


class SyntheticData(unittest.TestCase):
    def test_ac32_fixture_rows(self):
        for row_id, (files, copy), expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files, copy=copy) as root:
                    self.assertEqual(ls.rules(synthetic.check(root)), sorted(expect))

    def test_ac32_values_not_reported(self):
        number = "-".join(["090", "1234", "5678"])
        files, copy = tree("tel " + number + "\n")
        with ls.Tree(files, copy=copy) as root:
            found = synthetic.check(root)
        self.assertEqual(len(found), 1)
        self.assertNotIn(number, found[0].detail)

    def test_ac32_ledger_hosts(self):
        # 許可台帳: 実物の intel_net・refresh_net の固定の照会先・sources.json の URL・lockfile.py の公開レジストリの定数のホスト
        hosts = synthetic.ledger_hosts()
        for host in ("api.osv.dev", "api.first.org", "www.cisa.gov", "api.github.com", "github.com", "registry.npmjs.org", "pypi.org"):
            with self.subTest(host=host):
                self.assertIn(host, hosts)

    if APPLY_TO_DISTRIBUTION:
        def test_ac32_distribution(self):
            self.assertEqual(ls.render(synthetic.check()), "")


if __name__ == "__main__":
    unittest.main()
