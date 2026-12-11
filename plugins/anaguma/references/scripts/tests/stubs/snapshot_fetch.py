# 照会（intel query）と点検（refresh fetch）の Deps.http_fetch の偽物（08-impl-contracts の 7.2・7.4、LD-65）
# - tests/fixtures/snapshots/ の合成のスナップショット（実際の応答の形に合わせたもの。外部に通信しない）を返す
# - 形は http_fetch(method, url, headers, body, timeout_s, max_bytes) -> (状態コード, ヘッダの辞書, 本文の bytes)。
#   送信の失敗は FetchError（intel は intel_net.FetchError、refresh は refresh_net.FetchError）
# - 故障（AC-19 の 6 種: タイムアウト・429・5xx・不正 JSON・ページング途中の失敗・遮断）は failures の規則で作る
#   （tests/intel_support.FakeHttp と同じ形: [{"target", "kind", "times", "after"}]。target は宛先の種類か URL の完全一致）
# - 呼び出し（method・url・headers・body・target）を全部記録する（送った URL と本文に非公開の名前が無いことを確かめる）
# - snapshot_version() はスナップショットの版（形式の版と作成日）。selftest（run_all.py）が結果に添える
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import json
import os
import re

_HERE = os.path.dirname(os.path.realpath(__file__))
_TESTS = os.path.dirname(_HERE)
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

SNAPSHOTS = os.path.join(_TESTS, "fixtures", "snapshots")
VERSION_FILE = os.path.join(SNAPSHOTS, "VERSION.json")
MODES = ("intel", "refresh")

# 故障の種類（intel_support.FakeHttp と同じ名前。blocked は WAF・CDN の遮断の署名つきの 403）
RAISE_KINDS = ("timeout", "connect", "tls", "protocol", "address")
FAIL_KINDS = RAISE_KINDS + ("error", "http_429", "http_429_long", "http_500", "http_503", "http_403", "blocked", "redirect",
                            "invalid_json", "truncated", "wrong_count", "too_large")


def snapshot_version(path=VERSION_FILE):
    """スナップショットの版 {"format_version", "created", "kind", "text"}。読めなければ None"""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            doc = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != "bb.snapshots/1":
        return None
    version = doc.get("format_version")
    created = doc.get("created")
    if not isinstance(version, str) or not isinstance(created, str):
        return None
    return {"format_version": version, "created": created, "kind": doc.get("kind"), "text": "%s（%s・%s）" % (version, created, doc.get("kind"))}


def _load(rel, root):
    path = os.path.join(root, *rel.split("/"))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return None


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def _fill(obj, values):
    """型の {id}・{commit} を置き換えた写し"""
    if isinstance(obj, str):
        out = obj
        for key, value in values.items():
            out = out.replace("{%s}" % key, value)
        return out
    if isinstance(obj, list):
        return [_fill(item, values) for item in obj]
    if isinstance(obj, dict):
        return dict((key, _fill(item, values)) for key, item in obj.items())
    return obj


class SnapshotFetch(object):
    """Deps.http_fetch の偽物。mode は intel（OSV の querybatch・vulns・KEV・EPSS）か refresh（出典と侵害版の URL・robots.txt）。
    overrides は URL → (状態コード, ヘッダ, 本文) か、それを返す関数（url, method, body）。failures は故障の規則の並び"""

    def __init__(self, mode="intel", root=SNAPSHOTS, failures=None, overrides=None, provenance=None, page_per_query=None,
                 page_per_batch=None):
        if mode not in MODES:
            raise ValueError("mode は intel か refresh: %r" % (mode,))
        from intel import intel_parse

        self.mode = mode
        self.root = root
        self.failures = [dict(rule, seen=0, used=0) for rule in (failures or [])]
        for rule in self.failures:
            if rule["kind"] not in FAIL_KINDS:
                raise ValueError("未知の故障: %r" % (rule["kind"],))
        self.overrides = dict(overrides or {})
        self.page_per_query = intel_parse.OSV_PAGE_PER_QUERY if page_per_query is None else page_per_query
        self.page_per_batch = intel_parse.OSV_PAGE_PER_BATCH if page_per_batch is None else page_per_batch
        self.calls = []
        index = _load("osv/index.json", root) or {"packages": []}
        self.vulns = dict(((item["ecosystem"], item["name"], item["version"]), list(item["vulns"])) for item in index["packages"])
        self.kev = _load("kev/known_exploited_vulnerabilities.json", root)
        self.epss = dict((row["cve"], row) for row in (_load("epss/rows.json", root) or {"rows": []})["rows"])
        self.templates = _load("refresh/templates.json", root) or {}
        self.commits = self._commits(provenance)

    # ---- 観測 ----

    def count(self, target):
        return sum(1 for call in self.calls if call["target"] == target)

    def urls(self):
        return [call["url"] for call in self.calls]

    def sent_text(self):
        """送った URL と本文の全部"""
        parts = []
        for call in self.calls:
            parts.append(call["url"])
            if call["body"] is not None:
                parts.append(call["body"].decode("utf-8", "replace"))
        return "\n".join(parts)

    # ---- 宛先の種類 ----

    def target_of(self, method, url):
        if self.mode == "intel":
            from intel import intel_net

            if method == "POST" and url == intel_net.OSV_QUERYBATCH_URL:
                return "querybatch"
            if method == "GET" and url.startswith(intel_net.OSV_VULN_URL_PREFIX):
                return "vuln"
            if method == "GET" and url == intel_net.KEV_URL:
                return "kev"
            if method == "GET" and url.startswith(intel_net.EPSS_URL + "?"):
                return "epss"
            return "other"
        from refresh import refresh_scan

        if re.fullmatch(r"https://[^/]+/robots[.]txt", url):
            return "robots"
        extract = refresh_scan.match_extractor(url, tuple(refresh_scan.EXTRACTORS))
        return extract or "other"

    # ---- 故障 ----

    def _failure(self, target, url):
        for rule in self.failures:
            if rule["target"] not in (target, url):
                continue
            rule["seen"] += 1
            if rule["seen"] <= rule.get("after", 0):
                continue
            if rule.get("times") is not None and rule["used"] >= rule["times"]:
                continue
            rule["used"] += 1
            return rule["kind"]
        return None

    def _error_class(self):
        if self.mode == "intel":
            from intel import intel_net

            return intel_net.FetchError
        from refresh import refresh_net

        return refresh_net.FetchError

    def _fail(self, kind, max_bytes):
        if kind in RAISE_KINDS:
            raise self._error_class()(kind)
        if kind == "error":
            raise RuntimeError("送信の実体の想定外の失敗（試験）")
        if kind == "http_429":
            return 429, {"retry-after": "1"}, b""
        if kind == "http_429_long":
            return 429, {"retry-after": "3600"}, b""
        if kind == "http_500":
            return 500, {}, b"Internal Server Error"
        if kind == "http_503":
            return 503, {}, b"Service Unavailable"
        if kind == "http_403":
            return 403, {}, b"<html>forbidden</html>"
        if kind == "blocked":
            return 403, {"cf-ray": "8f0e0d0c0b0a0908-NRT", "server": "cloudflare", "content-type": "text/html"}, b"<html><title>Attention Required</title></html>"
        if kind == "redirect":
            return 301, {"location": "https://elsewhere.example/"}, b""
        if kind == "invalid_json":
            return 200, {"content-type": "application/json"}, b"{not json"
        if kind == "truncated":
            return 200, {"content-type": "application/json"}, b'{"results": ['
        if kind == "wrong_count":
            return 200, {"content-type": "application/json"}, b'{"results": []}'
        if kind == "too_large":
            return 200, {"content-type": "application/json"}, b" " * (max_bytes + 1)
        raise ValueError("未知の故障: " + kind)

    # ---- 呼び出し ----

    def __call__(self, method, url, headers, body, timeout_s, max_bytes):
        target = self.target_of(method, url)
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body, "target": target,
                           "timeout_s": timeout_s, "max_bytes": max_bytes})
        kind = self._failure(target, url)
        if kind is not None:
            return self._fail(kind, max_bytes)
        if url in self.overrides:
            found = self.overrides[url]
            return found(url, method, body) if callable(found) else found
        if self.mode == "intel":
            return self._intel(target, url, body)
        return self._refresh(target, url)

    # ---- intel ----

    def _intel(self, target, url, body):
        from intel import intel_net

        if target == "querybatch":
            return 200, {"content-type": "application/json"}, self._querybatch(body)
        if target == "vuln":
            record = _load("osv/vulns/%s.json" % url[len(intel_net.OSV_VULN_URL_PREFIX):], self.root)
            if record is None:
                return 404, {"content-type": "application/json"}, b'{"code":5,"message":"Bug not found."}'
            return 200, {"content-type": "application/json"}, _json_bytes(record)
        if target == "kev":
            if self.kev is None:
                return 404, {}, b""
            return 200, {"content-type": "application/json"}, _json_bytes(self.kev)
        if target == "epss":
            cves = url.split("?cve=", 1)[1].split(",") if "?cve=" in url else []
            rows = [self.epss[cve] for cve in cves if cve in self.epss]
            doc = {"status": "OK", "status-code": 200, "version": "1.0", "access": "public", "total": len(rows), "offset": 0,
                   "limit": 100, "data": rows}
            return 200, {"content-type": "application/json"}, _json_bytes(doc)
        return 404, {}, b""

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
                result["vulns"] = []
                for vid in ids[start:start + take]:
                    record = _load("osv/vulns/%s.json" % vid, self.root) or {}
                    result["vulns"].append({"id": vid, "modified": record.get("modified", "2026-11-01T00:00:00Z")})
            if start + take < len(ids):
                result["next_page_token"] = "p:%d" % (start + take)
            results.append(result)
        return _json_bytes({"results": results})

    # ---- refresh ----

    def _commits(self, provenance):
        """出典台帳の上流 → 記録したコミット（変化なしの応答に使う）"""
        if provenance is None:
            from core import paths

            path = os.path.join(paths.references_root(), "provenance", "provenance.json")
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    provenance = json.load(handle)
            except (OSError, ValueError):
                provenance = {}
        found = {}
        for upstream in provenance.get("upstreams", []) if isinstance(provenance, dict) else []:
            url = upstream.get("url") if isinstance(upstream, dict) else None
            commit = upstream.get("commit") if isinstance(upstream, dict) else None
            if isinstance(url, str) and "github.com/" in url and isinstance(commit, str):
                found[url.split("github.com/", 1)[1].strip("/")] = commit
        return found

    def _refresh(self, target, url):
        if target == "robots":
            return 404, {}, b""
        if target == "osv_record":
            vid = url.rsplit("/", 1)[1]
            record = _load("osv/vulns/%s.json" % vid, self.root)
            doc = record if record is not None else _fill(copy.deepcopy(self.templates.get("osv_record", {})), {"id": vid})
            return 200, {"content-type": "application/json; charset=utf-8"}, _json_bytes(doc)
        if target == "ghsa_record":
            ghsa = url.rsplit("/", 1)[1]
            record = _load("github/advisories/%s.json" % ghsa, self.root)
            doc = record if record is not None else _fill(copy.deepcopy(self.templates.get("github_advisory", {})), {"id": ghsa})
            return 200, {"content-type": "application/vnd.github+json"}, _json_bytes(doc)
        if target == "github_commit":
            repo = re.match(r"https://api[.]github[.]com/repos/([^/]+/[^/]+)/commits", url).group(1)
            commit = self.commits.get(repo)
            if commit is None:
                return 404, {}, b""
            doc = _fill(copy.deepcopy(self.templates.get("github_commits", [])), {"commit": commit})
            return 200, {"content-type": "application/vnd.github+json"}, _json_bytes(doc)
        if target == "github_release":
            return 200, {"content-type": "application/vnd.github+json"}, _json_bytes(self.templates.get("github_releases", []))
        if target == "atom_feed":
            feed = ('<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><updated>2026-11-01T00:00:00Z</updated>'
                    "<entry><updated>2026-11-01T00:00:00Z</updated></entry></feed>")
            return 200, {"content-type": "application/atom+xml"}, feed.encode("utf-8")
        return 404, {}, b""
