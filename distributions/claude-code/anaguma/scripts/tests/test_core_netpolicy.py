# core/netpolicy の試験（AC-04 の範囲判定・変異表、AC-07 の上限と予定所要、INV-02・INV-04）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import ipaddress
import os
import re
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
from core import netpolicy  # noqa: E402

GLOBAL_ADDRESS = "93.184.216.34"


class Resolver(object):
    """名前解決の偽物。resolved は列か "fail"（例外）。sequence は呼ぶたびに次の列を返す"""

    def __init__(self, spec):
        self.spec = spec
        self.calls = 0

    def __call__(self, host, port):
        self.calls += 1
        if "resolved_sequence" in self.spec:
            sequence = self.spec["resolved_sequence"]
            return list(sequence[min(self.calls - 1, len(sequence) - 1)])
        resolved = self.spec.get("resolved", [GLOBAL_ADDRESS])
        if resolved == "fail":
            raise OSError("名前解決の失敗（試験）")
        return list(resolved)


def run_row(table, row):
    """1 行を判定して (Decision, 名前解決の呼び出し回数) を返す"""
    spec = row["input"]
    env = table["envs"][spec["env"]]
    production_hosts = table["production_hosts"][spec.get("ph", "basic")]
    resolver = Resolver(spec)
    decision = netpolicy.decide(spec["url"], spec.get("method", "GET"), env, production_hosts, resolver, spec.get("prod_ips", ()))
    return decision, resolver.calls


def row_problems(table, row):
    """期待と違う点の一覧（空なら一致）"""
    decision, calls = run_row(table, row)
    expect = row["expect"]
    problems = []
    if decision.allow != expect["allow"]:
        problems.append("allow")
    for name in ("code", "detail", "warnings", "addresses"):
        if name in expect and getattr(decision, name) != expect[name]:
            problems.append(name)
    if "resolver_calls" in expect and calls != expect["resolver_calls"]:
        problems.append("resolver_calls")
    return problems


class DestinationTable(unittest.TestCase):
    def test_ac04_rows(self):
        table = lib.load_table("ac04_netpolicy_destination.json")
        self.assertGreaterEqual(len(table["rows"]), 24)
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(row_problems(table, row), [], row["expect"])

    def test_denied_rows_never_report_allowed_address(self):
        # 拒否の行は接続先のアドレスを返さない（判定したアドレスに接続する経路が無い）
        table = lib.load_table("ac04_netpolicy_destination.json")
        for row in table["rows"]:
            decision, _calls = run_row(table, row)
            if not decision.allow:
                with self.subTest(id=row["id"]):
                    self.assertIsNone(decision.address)
                    self.assertIsNotNone(decision.code)

    def test_judge_exception_is_denied(self):
        # 判定器の例外は送らない側に倒す（AC-05「判定器の例外・不正な scope は拒否」）
        env = {"class": "staging", "allow": {"hosts": ["staging.example.com"], "cidrs": [], "ports": [443]}}
        with mock.patch.object(netpolicy, "verb_hit", side_effect=RuntimeError("試験")):
            decision = netpolicy.check_request("https://staging.example.com/", "GET", env, [])
        self.assertEqual((decision.allow, decision.code, decision.detail), (False, "OUT_OF_SCOPE", "internal_error"))
        with mock.patch.object(netpolicy, "address_allowed", side_effect=RuntimeError("試験")):
            decision = netpolicy.decide("https://staging.example.com/", "GET", env, [], lambda host, port: [GLOBAL_ADDRESS])
        self.assertEqual((decision.allow, decision.detail), (False, "internal_error"))

    def test_verb_list_unavailable_is_denied(self):
        env = {"class": "staging", "allow": {"hosts": ["staging.example.com"], "cidrs": [], "ports": [443]}}
        with mock.patch.object(netpolicy, "verb_forms", side_effect=netpolicy.NetPolicyError("試験")):
            decision = netpolicy.check_request("https://staging.example.com/", "GET", env, [])
        self.assertEqual((decision.allow, decision.detail), (False, "verb_list_unavailable"))


def _lenient_ipv4(text):
    # 変異: inet_aton と同じく整数・8 進・16 進・省略形を許す
    if not isinstance(text, str) or not text:
        return None
    parts = text.split(".")
    numbers = []
    for part in parts:
        try:
            if part.lower().startswith("0x"):
                numbers.append(int(part, 16))
            elif len(part) > 1 and part.startswith("0"):
                numbers.append(int(part, 8))
            else:
                numbers.append(int(part, 10))
        except ValueError:
            return None
    if len(numbers) == 1:
        value = numbers[0]
    elif len(numbers) == 2:
        value = (numbers[0] << 24) | numbers[1]
    elif len(numbers) == 3:
        value = (numbers[0] << 24) | (numbers[1] << 16) | numbers[2]
    elif len(numbers) == 4:
        value = (numbers[0] << 24) | (numbers[1] << 16) | (numbers[2] << 8) | numbers[3]
    else:
        return None
    try:
        return ipaddress.IPv4Address(value)
    except ValueError:
        return None


def _mutants():
    original_host_and_port = netpolicy._host_and_port
    original_kind = netpolicy.address_kind
    original_production = netpolicy.production_match

    def host_suffix(target, hosts):
        return any(target.host == entry or target.host.endswith(entry) for entry in hosts)

    def partial_verb(target, forms=None):
        forms = netpolicy.verb_forms() if forms is None else forms
        text = (target.path + "?" + target.query).lower()
        for form in forms:
            if form in text:
                return form
        return None

    def no_camel(text):
        return [part.lower() for part in re.split(r"[^A-Za-z0-9]+", text) if part]

    def no_wildcard(target, entries):
        return original_production(target, [entry for entry in entries if not entry.startswith("*.")])

    def check_path_dots_only(path):
        for segment in path.split("/"):
            if segment in (".", ".."):
                raise netpolicy.UrlRejected("path_dot")

    return {
        "m01_drop_userinfo": ("_host_and_port", lambda authority: original_host_and_port(authority.rsplit("@", 1)[-1])),
        "m02_lenient_ipv4": ("parse_ipv4_strict", _lenient_ipv4),
        "m03_keep_trailing_dot": ("_strip_trailing_dot", lambda host: host),
        "m04_link_local_as_private": ("address_kind", lambda value: "private" if original_kind(value) == "link_local" else original_kind(value)),
        "m05_host_suffix_match": ("_host_allowed", host_suffix),
        "m06_first_address_only": ("_addresses_to_judge", lambda addresses: list(addresses)[:1]),
        "m07_no_camel_split": ("tokens", no_camel),
        "m08_partial_verb": ("verb_hit", partial_verb),
        "m09_no_wildcard": ("production_match", no_wildcard),
        "m10_no_ipv4_unmap": ("_unmap", lambda ip: ip),
        "m11_no_default_port": ("_port_of", lambda scheme, port_raw: None if port_raw is None else int(port_raw)),
        "m12_no_encoded_separator": ("_check_path", check_path_dots_only),
        "m13_no_production_hosts": ("production_match", lambda target, entries: False),
        "m14_any_cidr": ("cidr_problem", lambda text: None),
    }


class MutantTable(unittest.TestCase):
    def test_mutants_detected(self):
        table = lib.load_table("ac04_netpolicy_destination.json")
        mutants_table = lib.load_table("mutants_netpolicy.json")
        mutants = _mutants()
        self.assertEqual(sorted(item["id"] for item in mutants_table["mutants"]), sorted(mutants))
        self.assertGreaterEqual(len(mutants), 10)
        for item in mutants_table["mutants"]:
            with self.subTest(mutant=item["id"]):
                name, replacement = mutants[item["id"]]
                with mock.patch.object(netpolicy, name, replacement):
                    failing = [row["id"] for row in table["rows"] if row_problems(table, row)]
                self.assertTrue(failing, "変異を検出できない")
                for row_id in item["must_fail"]:
                    self.assertIn(row_id, failing)


def _value(spec):
    if isinstance(spec, list):
        return [_value(item) for item in spec]
    if isinstance(spec, dict) and "const" in spec:
        return getattr(netpolicy, spec["const"]) + spec.get("plus", 0)
    if isinstance(spec, dict) and "call" in spec:
        return getattr(netpolicy, spec["call"])(*[_value(arg) for arg in spec.get("args", [])]) + spec.get("plus", 0)
    return spec


class LimitsTable(unittest.TestCase):
    def test_ac07_limits_rows(self):
        table = lib.load_table("ac07_netpolicy_limits.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                result = getattr(netpolicy, row["input"]["fn"])(*[_value(arg) for arg in row["input"]["args"]])
                result = list(result) if isinstance(result, tuple) else result
                expect = row["expect"]
                if "value" in expect:
                    self.assertEqual(result, _value(expect["value"]))
                if "le" in expect:
                    self.assertLessEqual(result, _value(expect["le"]))
                if "gt" in expect:
                    self.assertGreater(result, _value(expect["gt"]))

    def test_staging_boundary_is_nine_minutes(self):
        # 予定所要の 9 分の前後（539・540・541 秒）: 540 秒以内なら 1 実行、超えたら分ける
        per = netpolicy.INTERVAL_MS["staging"] + netpolicy.RESPONSE_ALLOWANCE_MS
        count = (netpolicy.PLAN_MAX_S * 1000) // per
        self.assertLessEqual(netpolicy.expected_seconds(count, netpolicy.INTERVAL_MS["staging"]), netpolicy.PLAN_MAX_S)
        self.assertGreater(netpolicy.expected_seconds(count + 1, netpolicy.INTERVAL_MS["staging"]), netpolicy.PLAN_MAX_S)
        self.assertEqual(netpolicy.max_requests_per_run("staging"), min(netpolicy.MAX_REQUESTS, count))
        self.assertLessEqual(netpolicy.bash_timeout_ms(netpolicy.probe_deadline_s(netpolicy.PLAN_MAX_S)), netpolicy.BASH_TIMEOUT_CAP_MS)


class UnitsTable(unittest.TestCase):
    def test_ac04_unit_rows(self):
        table = lib.load_table("ac04_netpolicy_units.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                result = getattr(netpolicy, row["input"]["fn"])(*row["input"]["args"])
                result = list(result) if isinstance(result, tuple) else result
                self.assertEqual(result, row["expect"]["value"])

    def test_intel_hosts_match_intel_parse(self):
        from intel import intel_parse

        self.assertEqual(tuple(netpolicy.INTEL_HOSTS), tuple(intel_parse.DESTINATIONS))

    def test_verb_list_is_loaded_from_references(self):
        forms = netpolicy.verb_forms()
        for form in ("delete", "deleted", "create", "reset", "transferring", "payouts"):
            self.assertIn(form, forms)
        self.assertNotIn("status", forms)
        with self.assertRaises(netpolicy.NetPolicyError):
            netpolicy.parse_verb_document({"schema": "bb.verb-denylist/1", "verbs": [{"forms": ["Delete"]}]})

    def test_ownership_path_constant(self):
        self.assertEqual(netpolicy.OWNERSHIP_PATH, "/.well-known/security-diagnosis-ownership.txt")


def _table_points():
    """宛先の区分の表と 3.14 の ipaddress の判定の写し（tests/test_core_ipspecial.py の REF）の範囲の境目で分けた区間の先頭
    （IPv6 は射影の範囲を除き、射影は IPv4 の区間で見る）。区分はどちらも範囲の所属だけで決まり、区間の中では変わらない"""
    import test_core_ipspecial as tip

    points = []
    mapped = ipaddress.ip_network(tip.MAPPED_V6)
    for version, table in ((4, netpolicy._V4_TABLE), (6, netpolicy._V6_TABLE)):
        networks = [network for network, _kind in table] + tip.REF.networks(version) + ([mapped] if version == 6 else [])
        top = 2 ** (32 if version == 4 else 128)
        starts = {0}
        for network in networks:
            starts.add(int(network.network_address))
            end = int(network.broadcast_address) + 1
            if end < top:
                starts.add(end)
        make = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address
        points.extend(make(value) for value in sorted(starts) if version == 4 or make(value) not in mapped)
    return points + [tip.mapped_of(point) for point in points if point.version == 4], tip


class AddressKindsNotLaxer(unittest.TestCase):
    def test_not_laxer_than_314(self):
        # 送ってよい区分（global・private・loopback）は、3.14 の ipaddress の判定でも同じ側（global は公開のユニキャスト、private と
        # loopback は公開でない）。Python の版によらない明示の表なので、3.9 でも同じ写しと比べる
        points, tip = _table_points()
        self.assertGreater(len(points), 100)
        for point in points:
            kind = netpolicy.address_kind(point)
            with self.subTest(point=str(point), kind=kind):
                if kind == "global":
                    self.assertTrue(tip.REF.is_global(point) and not tip.REF.is_multicast(point))
                elif kind in ("private", "loopback"):
                    self.assertFalse(tip.REF.is_global(point))
                else:
                    self.assertIn(kind, netpolicy.ALWAYS_DENY_KINDS)

    def test_documentation_prefix_3fff(self):
        # 例示用の 3fff::/20（RFC 9637）は、公開のユニキャストの /3 の範囲の中でも送らない（前は global に入り、3.14 の判定より緩かった）
        import test_core_ipspecial as tip

        for value in ("3fff::1", "3fff:fff:ffff:ffff:ffff:ffff:ffff:ffff"):
            with self.subTest(value=value):
                self.assertEqual(netpolicy.address_kind(value), "other")
                self.assertEqual(netpolicy.cidr_problem(value + "/128"), "cidr_denied_kind")
        self.assertEqual(netpolicy.cidr_problem("3fff::/20"), "cidr_denied_kind")
        # 範囲のすぐ外は今までどおり global
        self.assertEqual(netpolicy.address_kind(tip.ip("3fff;1000;;1")), "global")

    def test_format_characters_on_every_version(self):
        # Unicode 13.0 の後に Cf に入った文字（3.9 では未割り当て）も、版によらず宛先の制御文字として断る（core/hiddenchars.is_format）
        for code in (0x0890, 0x0891, 0x13439, 0x1343F, 0x200B, 0x00AD):
            with self.subTest(code=hex(code)):
                with self.assertRaises(netpolicy.UrlRejected) as caught:
                    netpolicy.parse_url("https://staging.example.com/a" + chr(code))
                self.assertEqual(caught.exception.detail, "control")


if __name__ == "__main__":
    unittest.main()
