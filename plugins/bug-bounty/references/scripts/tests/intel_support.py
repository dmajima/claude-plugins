"""intel の試験（test_intel_*.py）の共通の部品。実際の通信をしない。

- FakeHttp: Deps.http_fetch の偽物。OSV（querybatch のページング・vulns/{id}）・KEV・EPSS を返し、呼び出しを全部記録する
- 表の読み込み・lockfile の中身の組み立て・一時のホーム側の基点（main の結合の試験）
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import datetime
import json
import os
import shutil
import tempfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path[:0] = [SCRIPTS]

from core import paths, registry, safe_io, window  # noqa: E402
from core import deps as deps_mod  # noqa: E402
from intel import intel_net, intel_parse, lockfile  # noqa: E402

TESTS = os.path.join(SCRIPTS, "tests")
TABLES = os.path.join(TESTS, "tables")
NOW = datetime.datetime(2026, 11, 23, 3, 0, 0, 0, tzinfo=datetime.timezone.utc)
RUN_ID = "r20261123T030000Z-1a2b3c4d"


def load_table(name):
    with open(os.path.join(TABLES, name), encoding="utf-8") as handle:
        return json.load(handle)


def clock(value=NOW):
    return lambda: value


def const_value(spec):
    """表の境界値（定数 + 差）。値を表に書き写さない〔7.3〕。"""
    if isinstance(spec, int):
        return spec
    holders = {"lockfile": lockfile, "intel_parse": intel_parse, "intel_net": intel_net}
    module, _, name = spec["const"].partition(".")
    return getattr(holders[module], name) + spec.get("plus", 0)


# ---------------------------------------------------------------- lockfile の中身


def _generate(spec):
    kind = spec["generate"]
    count = spec.get("count", 0)
    if kind == "requirements":
        return "\n".join("pkg%05d==1.0.%d" % (i, i) for i in range(count)) + "\n"
    if kind == "package-lock":
        packages = {"": {"name": "big-app", "version": "1.0.0"}}
        for i in range(count):
            name = "pkg%05d" % i
            packages["node_modules/" + name] = {
                "version": "1.0.%d" % i, "resolved": "https://registry.npmjs.org/%s/-/%s-1.0.%d.tgz" % (name, name, i)}
        return json.dumps({"name": "big-app", "lockfileVersion": 3, "packages": packages}, indent=2)
    if kind == "pnpm-lock":
        lines = ["lockfileVersion: '9.0'", "", "packages:", ""]
        for i in range(count):
            lines.extend(["  pkg%05d@1.0.%d:" % (i, i), "    resolution: {integrity: sha512-x%d}" % i, ""])
        return "\n".join(lines)
    if kind == "deep_json":
        depth = spec["depth"]
        return "[" * depth + "]" * depth
    if kind == "marker_line":
        length = const_value(spec["length"])
        head = "pkg==1.0 ; extra == '"
        return head + "x" * (length - len(head) - 1) + "'\n"
    raise ValueError("未知の生成: " + kind)


def build_content(spec):
    """表の 1 ファイルの中身（bytes）。lines・text・json・hex・generate と encoding・newline を読む。"""
    if "hex" in spec:
        return bytes.fromhex(spec["hex"])
    if "generate" in spec:
        text = _generate(spec)
    elif "json" in spec:
        text = json.dumps(spec["json"], ensure_ascii=False, indent=2)
    elif "lines" in spec:
        text = spec.get("newline", "\n").join(spec["lines"])
    else:
        text = spec.get("text", "")
    return text.encode(spec.get("encoding", "utf-8"))


class TableReader:
    """lockfile.collect の read_file の偽物。read_failure・read_exception・read_returns の指定も再現する。"""

    def __init__(self, files):
        self.files = files
        self.contents = {}
        self.reads = []
        for path, spec in files.items():
            if not any(key in spec for key in ("read_failure", "read_exception", "read_returns")):
                self.contents[path] = build_content(spec)

    def __call__(self, rel, max_bytes):
        self.reads.append(rel)
        spec = self.files.get(rel)
        if spec is None:
            raise lockfile.ReadFailure("not_found")
        if "read_failure" in spec:
            raise lockfile.ReadFailure(spec["read_failure"])
        if spec.get("read_exception"):
            raise RuntimeError("読み手の失敗")
        if "read_returns" in spec:
            return "文字列"
        return self.contents[rel]


# ---------------------------------------------------------------- 偽の送信の実体


def kev_doc(entries, released=NOW.date(), count=None, version="2026.11.20"):
    doc = {"title": "CISA Catalog of Known Exploited Vulnerabilities", "catalogVersion": version,
           "dateReleased": released.isoformat() + "T15:00:00.0000Z",
           "count": len(entries) if count is None else count, "vulnerabilities": entries}
    return doc


def kev_entry(cve, added="2024-01-02", due="2024-01-23", ransomware="Unknown"):
    return {"cveID": cve, "vendorProject": "Vendor", "product": "Product", "vulnerabilityName": "name",
            "dateAdded": added, "shortDescription": "自由文（採らない）", "requiredAction": "x",
            "dueDate": due, "knownRansomwareCampaignUse": ransomware, "notes": "", "cwes": []}


def osv_record(vid, aliases=(), package=("PyPI", "requests"), fixed=None, vector=None, label=None, withdrawn=None,
               modified="2026-11-01T00:00:00Z"):
    doc = {"schema_version": "1.6.0", "id": vid, "aliases": list(aliases), "modified": modified,
           "published": "2026-01-01T00:00:00Z", "summary": "採らない自由文", "details": "採らない本文",
           "references": [{"type": "WEB", "url": "https://example.invalid/advisory"}],
           "affected": [{"package": {"ecosystem": package[0], "name": package[1]},
                         "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}] +
                                     ([{"fixed": fixed}] if fixed else [])}]}]}
    if vector:
        doc["severity"] = [{"type": "CVSS_V3" if vector.startswith("CVSS:3") else "CVSS_V4", "score": vector}]
    if label:
        doc["database_specific"] = {"severity": label, "cwe_ids": ["CWE-79"]}
    if withdrawn:
        doc["withdrawn"] = withdrawn
    return doc


class FakeHttp:
    """Deps.http_fetch の偽物。呼び出し（method・url・headers・body）を全部記録する。

    vulns: (ecosystem, name, version) -> [ID]。records: ID -> OSV の記録。kev: KEV の文書か None（404）。
    epss: CVE -> 行（cve・epss・percentile・date）。failures: [{"target": querybatch|vuln|kev|epss, "kind": ...,
    "times": 回数（省略で毎回）, "after": 先に通す回数}]。ページングは OSV と同じ規則（1 クエリ・全体の上限）。"""

    def __init__(self, vulns=None, records=None, kev=None, epss=None, failures=None,
                 page_per_query=intel_parse.OSV_PAGE_PER_QUERY, page_per_batch=intel_parse.OSV_PAGE_PER_BATCH):
        self.vulns = dict(vulns or {})
        self.records = dict(records or {})
        self.kev = kev
        self.epss = dict(epss or {})
        self.failures = [dict(rule, seen=0, used=0) for rule in (failures or [])]
        self.page_per_query = page_per_query
        self.page_per_batch = page_per_batch
        self.calls = []

    def count(self, target):
        return sum(1 for call in self.calls if call["target"] == target)

    def _target(self, method, url):
        if method == "POST" and url == intel_net.OSV_QUERYBATCH_URL:
            return "querybatch"
        if method == "GET" and url.startswith(intel_net.OSV_VULN_URL_PREFIX):
            return "vuln"
        if method == "GET" and url == intel_net.KEV_URL:
            return "kev"
        if method == "GET" and url.startswith(intel_net.EPSS_URL + "?"):
            return "epss"
        return "other"

    def _failure(self, target):
        for rule in self.failures:
            if rule["target"] != target:
                continue
            rule["seen"] += 1
            if rule["seen"] <= rule.get("after", 0):
                continue
            if rule.get("times") is not None and rule["used"] >= rule["times"]:
                continue
            rule["used"] += 1
            return rule["kind"]
        return None

    def __call__(self, method, url, headers, body, timeout_s, max_bytes):
        target = self._target(method, url)
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body,
                           "target": target, "timeout_s": timeout_s, "max_bytes": max_bytes})
        kind = self._failure(target)
        if kind is not None:
            return self._fail(kind, max_bytes)
        if target == "querybatch":
            return 200, {"content-type": "application/json"}, self._querybatch(body)
        if target == "vuln":
            vid = url[len(intel_net.OSV_VULN_URL_PREFIX):]
            record = self.records.get(vid)
            if record is None:
                return 404, {}, b'{"code":5,"message":"Bug not found."}'
            return 200, {}, json.dumps(record).encode("utf-8")
        if target == "kev":
            if self.kev is None:
                return 404, {}, b""
            return 200, {}, json.dumps(self.kev).encode("utf-8")
        if target == "epss":
            cves = url.split("?cve=", 1)[1].split(",")
            rows = [self.epss[cve] for cve in cves if cve in self.epss]
            doc = {"status": "OK", "status-code": 200, "version": "1.0", "access": "public", "total": len(rows),
                   "offset": 0, "limit": 100, "data": rows}
            return 200, {}, json.dumps(doc).encode("utf-8")
        return 404, {}, b""

    @staticmethod
    def _fail(kind, max_bytes):
        if kind in ("timeout", "connect", "tls", "protocol", "address"):
            raise intel_net.FetchError(kind)
        if kind == "error":
            raise RuntimeError("送信の実体の想定外の失敗")
        if kind == "http_429":
            return 429, {"retry-after": "1"}, b""
        if kind == "http_429_long":
            return 429, {"retry-after": "3600"}, b""
        if kind == "http_503":
            return 503, {}, b"Service Unavailable"
        if kind == "http_403":
            return 403, {}, b"<html>blocked</html>"
        if kind == "redirect":
            return 301, {"location": "https://evil.example/"}, b""
        if kind == "invalid_json":
            return 200, {}, b"{not json"
        if kind == "truncated":
            return 200, {}, b'{"results": ['
        if kind == "wrong_count":
            return 200, {}, b'{"results": []}'
        if kind == "too_large":
            return 200, {}, b" " * (max_bytes + 1)
        raise ValueError("未知の故障: " + kind)

    def _querybatch(self, body):
        doc = json.loads(body.decode("utf-8"))
        budget = self.page_per_batch
        results = []
        for query in doc["queries"]:
            key = (query["package"]["ecosystem"], query["package"]["name"], query["version"])
            ids = self.vulns.get(key, [])
            start = int(query["page_token"].split(":", 1)[1]) if "page_token" in query else 0
            take = max(0, min(self.page_per_query, len(ids) - start, budget))
            budget -= take
            result = {}
            if take:
                result["vulns"] = [{"id": vid, "modified": "2026-11-01T00:00:00Z"} for vid in ids[start:start + take]]
            if start + take < len(ids):
                result["next_page_token"] = "p:%d" % (start + take)
            results.append(result)
        return json.dumps({"results": results}).encode("utf-8")

    def sent_text(self):
        """送った URL と本文の全部（非公開の名前が無いことの確かめに使う）。"""
        parts = []
        for call in self.calls:
            parts.append(call["url"])
            if call["body"] is not None:
                parts.append(call["body"].decode("utf-8"))
        return "\n".join(parts)


def dep(ecosystem, name, version):
    return {"ecosystem": ecosystem, "name": name, "version": version}


# ---------------------------------------------------------------- 一時のホーム側の基点（main の結合の試験）


class TempHome:
    """一時のホーム側の基点・対象・データ面の基点を作り、state.json・在庫・登録簿を置く。"""

    def __init__(self, http_fetch=None, now=NOW):
        self.root = tempfile.mkdtemp(prefix="bb-intel-")
        self.home = os.path.join(self.root, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.target = os.path.join(self.root, "target")
        self.data_root = os.path.join(self.root, "data", ".claude", ".local", "plugins", "bug-bounty")
        self.target_roots = safe_io.Roots([self.target])
        safe_io.ensure_dir(self.target, self.target_roots)
        self.deps = deps_mod.default_deps(now=clock(now), home_base=self.home, sleep=lambda seconds: None,
                                          http_fetch=http_fetch)
        self.roots = paths.roots(self.deps, data_root=self.data_root)
        for folder in (paths.inbox_dir(self.deps, RUN_ID), paths.workspace_dir(self.deps, RUN_ID),
                       paths.tmp_dir(self.deps, RUN_ID), self.data_root):
            safe_io.ensure_dir(folder, self.roots)
        self.target_key = paths.target_key(self.target)
        self.target_dir = paths.target_dir(self.data_root, self.target, self.target_key)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write_target(self, rel, data):
        path = os.path.join(self.target, *rel.split("/"))
        safe_io.ensure_dir(os.path.dirname(path), self.target_roots)
        safe_io.write_bytes(path, data, self.target_roots)

    def write_inventory(self, relpaths):
        path = os.path.join(paths.tmp_dir(self.deps, RUN_ID), lockfile.INVENTORY_FILE)
        safe_io.write_json(path, {"schema": "bb.inventory/1", "lockfiles": [{"path": rel} for rel in relpaths]},
                           self.roots)

    def write_state(self, attended="interactive", data_root=True):
        state = window.new_state(RUN_ID, "audit")
        state["target_realpath"] = safe_io.to_slash(safe_io.realpath(self.target))
        state["target_key"] = self.target_key
        state["data_root"] = safe_io.to_slash(self.data_root) if data_root else None
        state["data_root_kind"] = "home" if data_root else None
        state["attended"] = {"value": attended, "reason": "試験"}
        window.save_state(self.deps, RUN_ID, state)
        return state

    def register(self, scope=None, plan=None):
        registry.ensure_target(self.deps, self.target_key, self.target, "self", None, self.data_root, "home",
                               self.target_dir)
        if scope is not None:
            registry.write_registered(self.deps, self.target_key, self.target_dir, "scope.json", "scope", scope,
                                      RUN_ID, data_root=self.data_root, target_realpath=self.target)
        if plan is not None:
            registry.write_registered(self.deps, self.target_key, self.target_dir, "runs/%s/plan.json" % RUN_ID,
                                      "plan", plan, RUN_ID, data_root=self.data_root, target_realpath=self.target)

    def read_tmp(self, name):
        return safe_io.read_json(os.path.join(paths.tmp_dir(self.deps, RUN_ID), name), base=self.home,
                                 max_bytes=64 * 1024 * 1024)
