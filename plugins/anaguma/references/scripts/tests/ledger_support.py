"""実行記録と指摘台帳の試験（test_runlog_*.py・test_ledger_*.py）の共通の部品。ネットワークを使わない。

- Env: 一時のホーム側の基点・対象・登録簿・state.json・作業フォルダを作り、Deps（時計を進められる）を持つ
- 対象のファイル・packet・inbox（エージェントの応答）の組み立て
- 表（tests/tables/）の読み込み
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

from core import paths, registry, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from runlog import run_log  # noqa: E402

TESTS = os.path.join(SCRIPTS, "tests")
TABLES = os.path.join(TESTS, "tables")
RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261124T010203Z-2b3c4d5e"
RUN3 = "r20261125T010203Z-3c4d5e6f"
START = datetime(2026, 11, 23, 1, 2, 3, tzinfo=timezone.utc)
JST = timezone(timedelta(hours=9))


def load_table(name):
    with open(os.path.join(TABLES, name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, start=START):
        self.value = start

    def now(self):
        return self.value

    def sleep(self, seconds):
        self.value = self.value + timedelta(seconds=seconds)

    def advance(self, **kwargs):
        self.value = self.value + timedelta(**kwargs)


class Env(object):
    """一時の環境。target_files は {相対パス: バイト列か文字列}"""

    def __init__(self, asset_class="self", local_tz=timezone.utc, register=True):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-ledger-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, sleep=self.clock.sleep, local_tz=local_tz, home_base=self.home, env={})
        self.target = os.path.join(self.tmp, "target")
        os.makedirs(self.target)
        self.key = paths.target_key(self.target)
        self.data_root = paths.home_base(self.deps)
        self.target_dir = paths.target_dir(self.data_root, self.target, self.key)
        self.asset_class = asset_class
        if register:
            registry.ensure_target(self.deps, self.key, self.target, asset_class, None, self.data_root, "home", self.target_dir)
        else:
            safe_io.ensure_dir(self.data_root, paths.roots(self.deps))
        self.start_run(RUN)

    def set_attended(self, value):
        state = window.load_state(self.deps, self.run_id)
        state["attended"] = {"value": value, "reason": None}
        window.save_state(self.deps, self.run_id, state)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start_run(self, run_id, mode="audit", args=None):
        self.run_id = run_id
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.work_dir(self.deps, run_id), roots)
        for folder in (paths.inbox_dir, paths.workspace_dir, paths.packets_dir, paths.tmp_dir):
            safe_io.ensure_dir(folder(self.deps, run_id), roots)
        state = window.new_state(run_id, mode)
        state.update(
            {
                "target_realpath": safe_io.to_slash(self.target),
                "target_key": self.key,
                "data_root": safe_io.to_slash(self.data_root),
                "data_root_kind": "home",
                "args": args,
                "attended": {"value": "interactive", "reason": None},
            }
        )
        window.save_state(self.deps, run_id, state)
        return run_id

    def ctx(self, run_id=None):
        return run_log.target_context(self.deps, run_id or self.run_id)

    def write_target(self, rel, content):
        path = os.path.join(self.target, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = content.encode("utf-8") if isinstance(content, str) else content
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def write_packet(self, packet_id, doc, issue=True):
        """packet のファイルを書く。issue が真なら、B16・B17 の発行の写しとして、作業の状態（tmp/work.json）にその packet を発行済み
        （attempt は doc の値。無ければ 1）として記録する（H-1: B20 は今待っている packet の今の試行の inbox だけを受ける）"""
        doc = dict(doc)
        doc.setdefault("packet_id", packet_id)
        doc.setdefault("run_id", self.run_id)
        path = os.path.join(paths.packets_dir(self.deps, self.run_id), packet_id + ".json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)
        if issue:
            attempt = doc.get("attempt") if isinstance(doc.get("attempt"), int) and not isinstance(doc.get("attempt"), bool) else 1
            self.issue(packet_id, attempt, doc.get("area"), doc.get("agent"))
        return path

    def work_path(self):
        return os.path.join(paths.tmp_dir(self.deps, self.run_id), "work.json")

    def issue(self, packet_id, attempt=1, area=None, agent=None, status=None):
        """作業の状態（inventory/work.py の bb.work/1 の、B20 と B31 と報告書が読む欄）に packet を記録する。status を渡さなければ、
        1 回目は issued、再発行（attempt 2 以上）は reissued"""
        path = self.work_path()
        work = None
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                work = json.load(handle)
        if not isinstance(work, dict) or work.get("run_id") != self.run_id:
            work = {"schema": "bb.work/1", "run_id": self.run_id, "limit": None, "used": {"launches": 0, "retries": 0}, "packets": []}
        record = next((item for item in work["packets"] if item.get("id") == packet_id), None)
        if record is None:
            record = {"id": packet_id, "area": area, "agent": agent, "files": []}
            work["packets"].append(record)
        record.update(status=status or ("issued" if attempt <= 1 else "reissued"), attempt=attempt)
        if area is not None:
            record["area"] = area
        if agent is not None:
            record["agent"] = agent
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(work, handle, ensure_ascii=False)
        return work

    def write_inbox(self, name, text):
        path = os.path.join(paths.inbox_dir(self.deps, self.run_id), name)
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8"))
        return path

    def write_intel(self, doc):
        path = os.path.join(paths.tmp_dir(self.deps, self.run_id), "intel-results.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)
        return path

    def ledger_path(self):
        return os.path.join(self.target_dir, "ledger.jsonl")

    def runlog_path(self, run_id=None):
        return os.path.join(self.target_dir, "runs", run_id or self.run_id, "runlog.jsonl")


def agent_response(doc, body="## 結果\n本文の見出し構造（省略）\n"):
    """エージェントの最終の応答（本文 + 最後の ```json ブロック）"""
    return body + "\n```json\n" + json.dumps(doc, ensure_ascii=False, indent=2) + "\n```\n"


def call_main(main, argv, deps):
    """サブコマンドの main を呼び、(終了コード, 封筒) を返す（標準出力の 1 行を読む）。
    差し替える標準出力は reconfigure を持つ TextIOWrapper にする（呼び出しの中で import されるモジュールが先頭で
    sys.stdout.reconfigure を呼んでも壊れないように）"""
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="utf-8", newline="\n")
    with contextlib.redirect_stdout(out):
        code = main(argv, deps)
    out.flush()
    lines = raw.getvalue().decode("utf-8").splitlines()
    return code, (json.loads(lines[-1]) if lines else None)


def item(viewpoint_id, path, quote, candidate_id=None, verdict="finding", **extra):
    doc = {
        "candidate_id": candidate_id,
        "verdict": verdict,
        "viewpoint_id": viewpoint_id,
        "rule_id": extra.pop("rule_id", None),
        "path": path,
        "quote": quote,
        "rationale": extra.pop("rationale", "入力が連結されて SQL に渡る"),
        "dataflow": extra.pop("dataflow", []),
        "exposure": extra.pop("exposure", "public_unauth"),
        "data_class": extra.pop("data_class", "personal"),
        "base_risk": extra.pop("base_risk", "high"),
        "remediation": extra.pop(
            "remediation", {"diff": "- 連結\n+ プレースホルダ", "root_fix": "プレースホルダにする", "mitigation": "権限を最小にする", "regression_test": "def test_x(): pass"}
        ),
        "advisory_ids": extra.pop("advisory_ids", []),
    }
    doc.update(extra)
    return doc


def output_doc(packet_id, items, coverage=None, agent="static-reviewer"):
    return {"schema": "bb.agent-output/1", "packet_id": packet_id, "agent": agent, "items": items, "coverage": coverage or []}


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (dt.microsecond // 1000)


def make_finding(env, number=1, state="open", regression=None, confidence="firm", level="high", suppression=None, fingerprint=None, run_id=None, created=None):
    """台帳に直接入れる指摘（取り込みを通さない試験用。形は ledger.FINDING に合わせる）"""
    run_id = run_id or env.run_id
    created = created or iso(env.clock.now())
    finding_id = "BB-%s-%04d" % (env.key[:8], number)
    fp = fingerprint or ("%064x" % (number + 1000))
    history = [{"value": "open", "at": created, "run_id": run_id, "by": "audit"}]
    if state != "open":
        by = {"fix_pending": "retest_select", "fixed": "regression", "accepted": "acceptance", "withdrawn": "verifier"}[state]
        if state == "fixed":
            history.append({"value": "fix_pending", "at": created, "run_id": run_id, "by": "retest_select"})
        history.append({"value": state, "at": created, "run_id": run_id, "by": by})
    return {
        "finding_id": finding_id,
        "fingerprint": fp,
        "target_key": env.key,
        "asset_class": env.asset_class,
        "customer_key": None,
        "area": "static",
        "class": {"viewpoint_id": "VP-ASW-01", "rule_id": None, "cwe": ["CWE-89"], "owasp": [], "asvs": [], "ipa": [], "health_check": []},
        "title": "SQL インジェクション（src/a.py）",
        "location": {"kind": "file", "path": "src/a.py", "line_start": 1, "line_end": 1, "symbol": "", "config_key": None, "package": None},
        "snippet": None,
        "detection": {
            "rule_id": None,
            "class": "VP-ASW-01",
            "location": {"path": "src/a.py", "line_start": 1, "line_end": 1, "symbol": ""},
            "fingerprint": fp,
            "condition": {"kind": "quote", "path": "src/a.py"},
        },
        "confidence": {"level": confidence, "basis": "seed_match", "history": [{"level": confidence, "at": created, "run_id": run_id, "reason": "seed_match"}]},
        "severity": {
            "level": level,
            "source": "decision_table",
            "basis": {"base_risk": "high", "exposure": "internal", "data_class": "other", "row_id": None, "assumed_strict": [], "label_source": None},
            "raised_by": [],
        },
        "state": {"value": state, "since": created, "history": history},
        "last_regression": regression,
        "remediation": {"diff": "", "root_fix": "", "mitigation": "", "regression_test": ""},
        "suppression": suppression,
        "source": None,
        "introduced_by": None,
        "analysis": None,
        "verification": None,
        "created_at": created,
        "updated_at": created,
        "first_run_id": run_id,
        "last_run_id": run_id,
    }


CALL_SITE = {"path": "src/use.py", "line_start": 3, "line_end": 4, "note": "影響する機能の呼び出し"}


def make_package(env, number=1, level="medium", confidence="firm", listed=True, flow=None, **extra):
    """依存の勧告の指摘。listed は KEV に載っているか（None は、掲載を確かめられなかった）。flow は、影響する機能を呼び出す所の記録があるか
    （既定は、確度が推定でなければある）"""
    finding = make_finding(env, number, confidence=confidence, level=level, **extra)
    finding["area"] = "deps"
    finding["severity"]["source"] = "advisory"
    finding["source"] = {
        "advisory_id": "GHSA-0000-0000-%04d" % number, "aliases": [], "withdrawn": False, "cvss": [], "epss": None, "fetched_at": None, "data_source": "osv",
        "kev": {"listed": listed, "date_added": None, "due_date": None, "catalog_version": None},
    }
    traced = confidence != "tentative" if flow is None else flow
    finding["analysis"] = {
        "agent": "dependency-analyst", "packet_id": "p0001", "candidate_id": None, "rationale": "", "dataflow": [dict(CALL_SITE)] if traced else [], "dataflow_unverified": 0,
        "quote_occurrences": 1,
    }
    return finding


def regression(result, run_id=RUN, at=None, k=None, n=None, version_check="verified", range_="staging", confidence=None, reasons=None):
    return {
        "result": result,
        "k": k,
        "n": n,
        "at": at or iso(START),
        "run_id": run_id,
        "version_check": version_check,
        "range": range_,
        "reasons": list(reasons or []),
        "confidence": confidence,
        "static_outlook": None,
    }


def seed_ledger(env, findings):
    """指摘を create の行として台帳に書く（状態の遷移の検査は新規の open だけを通すので、ほかの状態は開いた後に遷移させる）"""
    from ledger import ledger as ledger_mod

    ctx = env.ctx()
    opened = []
    for finding in findings:
        first = dict(finding)
        first["state"] = {"value": "open", "since": finding["created_at"], "history": [finding["state"]["history"][0]]}
        first["last_regression"] = None
        first["suppression"] = None
        opened.append(first)
    ledger_mod.commit(env.deps, ctx, lambda current: [("create", item) for item in opened])
    rest = [finding for finding in findings if finding["state"]["value"] != "open" or finding["last_regression"] is not None or finding["suppression"] is not None]
    if rest:

        def later(current):
            changes = []
            for finding in rest:
                if finding["state"]["value"] == "fixed":
                    step = dict(finding)
                    step["state"] = {"value": "fix_pending", "since": finding["created_at"], "history": finding["state"]["history"][:2]}
                    step["last_regression"] = None
                    changes.append(("transition", step))
                changes.append(("transition", finding))
            return changes

        ledger_mod.commit(env.deps, ctx, later)
    return ctx
