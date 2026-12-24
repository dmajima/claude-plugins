"""retest の判定の試験（test_ledger_judge_*.py）の共通の部品。ネットワークを使わない。

- content_of: 表のファイルの指定（行の並び・{json}・{binary}・files の名前）をバイト列にする
- build_finding: 修正前の内容から、台帳の取り込み（ledger.py）と同じ関数で検出条件（指紋・抜粋の SHA-256・字句の数・
  囲むシンボル・seed の規則）を作った指摘
- FakeRepo: git_ro の実行器の偽物（rev-parse・merge-base・ls-files の読み取りだけ。表の repos の状態から返す）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import os

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

import ledger_support as support  # noqa: E402
from ledger import fingerprint  # noqa: E402
from tree import git_ro  # noqa: E402

ADVISORY_ID = "GHSA-test-0001"


def content_of(table, spec):
    """表のファイルの指定をバイト列にする"""
    if isinstance(spec, str):
        spec = table["files"][spec]
    if isinstance(spec, list):
        return ("\n".join(spec) + "\n").encode("utf-8")
    if isinstance(spec, dict) and "json" in spec:
        return (json.dumps(spec["json"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if isinstance(spec, dict) and spec.get("binary"):
        return b"\x00\x01\x02" * 10
    raise ValueError("表のファイルの指定の形が違う")


def confirmed(finding, run_id):
    """元の確度を再現済み（動的確認済み）にする"""
    at = finding["created_at"]
    finding["confidence"] = {"level": "confirmed", "basis": "dynamic_reproduced", "history": [{"level": "confirmed", "at": at, "run_id": run_id, "reason": "dynamic_reproduced"}]}
    return finding


def needs_human(finding, run_id):
    """finding-verifier の判断が needs_human（誤検知候補を含む）"""
    finding["verification"] = {
        "decision": "needs_human",
        "requested": "withdraw",
        "gates": dict(("q%d" % number, "unknown") for number in range(1, 8)),
        "confidence": "tentative",
        "note": "根拠の経路を確かめられない",
        "evidence": [],
        "evidence_unverified": 1,
        "at": finding["created_at"],
        "run_id": run_id,
        "packet_id": "p0001",
    }
    return finding


def build_finding(env, number, spec, before, state="fix_pending"):
    """修正前の内容 before（相対パス → バイト列）から台帳と同じ形の指摘を作る"""
    finding = support.make_finding(env, number, state=state)
    rel = spec["path"]
    if spec["kind"] == "advisory":
        package = {"ecosystem": spec["ecosystem"], "name": spec["name"], "version": spec["version"]}
        advisory_id = spec.get("advisory_id", ADVISORY_ID)
        fp = fingerprint.compute("advisory:" + advisory_id, rel, "", "%s %s %s" % (spec["ecosystem"], spec["name"], spec["version"]))
        finding.update(fingerprint=fp, area="deps")
        if "source" in spec:
            finding["source"] = dict(spec["source"], advisory_id=advisory_id)
        finding["location"] = {"kind": "package", "path": rel, "line_start": 1, "line_end": 1, "symbol": "", "config_key": None, "package": package}
        finding["detection"] = {
            "rule_id": None,
            "class": "VP-INC-SC-01",
            "location": {"path": rel, "line_start": 1, "line_end": 1, "symbol": ""},
            "fingerprint": fp,
            "condition": dict({"kind": "advisory", "path": rel, "advisory_id": advisory_id}, **package),
        }
        return finding
    text = fingerprint.normalize_text(before[rel].decode("utf-8"))
    start, end = spec["lines"]
    language = fingerprint.language_of(rel)
    symbol = fingerprint.enclosing_symbol(text, start, language) if language else ""
    rule = spec.get("rule")
    region = fingerprint.for_region(rule or spec["viewpoint"], rel, text, start, end, symbol, language)
    finding.update(fingerprint=region["fingerprint"], area=spec.get("area", "static"))
    finding["class"] = dict(finding["class"], viewpoint_id=spec["viewpoint"], rule_id=rule)
    finding["location"] = {"kind": "file", "path": rel, "line_start": start, "line_end": end, "symbol": symbol, "config_key": None, "package": None}
    condition = {
        "kind": spec.get("condition_kind", "quote"),
        "path": rel,
        "language": language,
        "seed": rule,
        "digest": region["digest"],
        "tokens": region["tokens"],
        "first": region["first"],
    }
    for name in spec.get("drop", []):
        condition.pop(name, None)
    finding["detection"] = {
        "rule_id": rule,
        "class": spec["viewpoint"],
        "location": {"path": rel, "line_start": start, "line_end": end, "symbol": symbol},
        "fingerprint": region["fingerprint"],
        "condition": condition,
    }
    return finding


class FakeRepo(object):
    """表の repos の 1 件を git の振る舞いにする。commits は名前 → 親の並び、oids は名前の識別子の上書き"""

    def __init__(self, spec, index=None, failure=None):
        self.spec = spec
        self.failure = failure
        overrides = spec.get("oids") or {}
        self.oids = dict((name, overrides.get(name) or hashlib.sha1(name.encode("utf-8")).hexdigest()) for name in spec["commits"])
        self.parents = dict((self.oids[name], [self.oids[parent] for parent in parents]) for name, parents in spec["commits"].items())
        self.tags = dict((tag, self.oids[name]) for tag, name in (spec.get("tags") or {}).items())
        self.blobs = list(spec.get("blobs") or [])
        self.index = index or {}
        self.calls = []

    def oid(self, name):
        return self.oids[name]

    def ancestors(self, oid):
        seen = set()
        stack = [oid]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(self.parents.get(current, []))
        return seen

    def __call__(self, argv, cwd):
        self.calls.append(list(argv))
        assert tuple(argv[: len(git_ro.GLOBAL_FLAGS)]) == git_ro.GLOBAL_FLAGS
        if self.failure == "missing":
            return (None, "", "", git_ro.GIT_MISSING)
        if self.failure == "not_repository":
            return (128, "", "fatal: not a git repository (or any of the parent directories): .git\n", None)
        if self.failure == "dubious":
            return (128, "", "fatal: detected dubious ownership in repository at '/x'\n", None)
        sub = argv[len(git_ro.GLOBAL_FLAGS)]
        rest = argv[len(git_ro.GLOBAL_FLAGS) + 1 :]
        if sub == "rev-parse" and rest == ["--verify", "-q", "HEAD"]:
            head = self.spec.get("head")
            return (0, self.oid(head) + "\n", "", None) if head else (1, "", "", None)
        if sub == "rev-parse" and rest == ["--is-shallow-repository"]:
            return (0, "true\n" if self.spec.get("shallow") else "false\n", "", None)
        if sub == "rev-parse" and len(rest) == 1 and rest[0].startswith("--disambiguate="):
            prefix = rest[0].split("=", 1)[1]
            names = [oid for oid in list(self.parents) + self.blobs if oid.startswith(prefix)]
            return (0, "".join(name + "\n" for name in sorted(names)), "", None)
        if sub == "rev-parse" and len(rest) == 3 and rest[:2] == ["--verify", "-q"] and rest[2].endswith("^{commit}"):
            name = rest[2][: -len("^{commit}")]
            if name.startswith("refs/tags/"):
                found = self.tags.get(name[len("refs/tags/") :])
                return (0, found + "\n", "", None) if found else (1, "", "", None)
            matches = [oid for oid in self.parents if oid.startswith(name)] if all(ch in "0123456789abcdef" for ch in name) else []
            if len(matches) > 1:
                return (1, "", "error: short object ID %s is ambiguous\n" % name, None)
            return (0, matches[0] + "\n", "", None) if matches else (1, "", "", None)
        if sub == "merge-base" and rest[:1] == ["--is-ancestor"] and len(rest) == 3:
            return (0 if rest[1] in self.ancestors(rest[2]) else 1, "", "", None)
        if sub == "ls-files" and rest == ["-z", "-s"]:
            out = "".join("100644 %s 0\t%s\0" % (oid, path) for path, oid in sorted(self.index.items()))
            return (0, out, "", None)
        raise AssertionError("表に無い git の呼び出し: %r" % (argv,))
