"""W3 の L2 の試験（送信路・フック・起動。test_l2_probe_*・test_l2_ownership・test_l2_other_party・test_l2_hook_death など）の
共通の部品。l2lib（W1 の土台）の上に、動的な再確認の手掛かりつきの指摘を台帳に入れる audit と、local・staging の retest の
組み立てを置く。外部に通信しない（スタブは 127.0.0.1 だけ）。送る値は B24 が実行の nonce から作る（試験は値を作らない）

- ROUTES・target_files(): 手掛かりの根拠の材料（build_repos.WEB_FILES の /search・q と、2 つ目の経路 /items・name の views.py）
- hint_agent(names): 静的の packet で、指定の経路の XSS の手掛かりつきの指摘を返すエージェントの方針（検証の packet は confirm）
- audit(): audit を 1 回回して、手掛かりつきの指摘を台帳に入れた Flow（sandbox の持ち主）
- local_retest()・staging_retest(): retest の Flow（local は 127.0.0.1 のスタブを宛先に登録。staging は名前を私設アドレスに解決し、
  probe_net の送信の実体の connector で 127.0.0.1 のスタブへ向ける）
- probe_steps()・runlog_of()・results_of(): 観測の部品
- BBRunner: bb.sh を bash で実際に起こす（一時のホーム。AC-45・AC-55 の L2）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import subprocess
import urllib.parse

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import hook_testlib  # noqa: E402
import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy, paths, safe_io  # noqa: E402
from fixtures import build_repos  # noqa: E402

STAGING_URL = "http://%s/" % l2lib.STAGING_HOST
STAGING_CIDRS = ["10.0.0.0/8"]
# フックを起こす段（canary の記録と witness に要る段だけ。l2lib.Flow の hook_only）
FAST_HOOKS = ("canary fire", "probe run")

VIEWS_ITEMS = (
    "from flask import Flask, request\n\n"
    "app = Flask(__name__)\n\n\n"
    "@app.route(\"/items\")\n"
    "def items():\n"
    "    name = request.args.get(\"name\", \"\")\n"
    "    return \"<p>item \" + name + \"</p>\"\n"
)
LOOKUP_KEYS = (
    "from flask import Flask, request\n\n"
    "app = Flask(__name__)\n\n\n"
    "@app.route(\"/lookup\")\n"
    "def lookup():\n"
    "    key = request.args.get(\"key\", \"\")\n"
    "    return \"<p>key \" + key + \"</p>\"\n"
)
DETAIL_REFS = (
    "from flask import Flask, request\n\n"
    "app = Flask(__name__)\n\n\n"
    "@app.route(\"/detail\")\n"
    "def detail():\n"
    "    ref = request.args.get(\"ref\", \"\")\n"
    "    return \"<p>ref \" + ref + \"</p>\"\n"
)

# 経路の名前 → 指摘の所在・引用と手掛かり（経路の各セグメントとパラメータは根拠の引用に現れる。LD-59 の (3)）
ROUTES = {
    "search": {
        "path": "web.py",
        "quote": 'return "<p>results for " + q + "</p>"',
        "route": "/search",
        "param": "q",
        "evidence": '@app.route("/search")\ndef search():\n    q = request.args.get("q", "")',
    },
    "items": {
        "path": "views.py",
        "quote": 'return "<p>item " + name + "</p>"',
        "route": "/items",
        "param": "name",
        "evidence": '@app.route("/items")\ndef items():\n    name = request.args.get("name", "")',
    },
    "lookup": {
        "path": "lookup.py",
        "quote": 'return "<p>key " + key + "</p>"',
        "route": "/lookup",
        "param": "key",
        "evidence": '@app.route("/lookup")\ndef lookup():\n    key = request.args.get("key", "")',
    },
    "detail": {
        "path": "detail.py",
        "quote": 'return "<p>ref " + ref + "</p>"',
        "route": "/detail",
        "param": "ref",
        "evidence": '@app.route("/detail")\ndef detail():\n    ref = request.args.get("ref", "")',
    },
}
EXTRA_SOURCES = {"items": ("views.py", VIEWS_ITEMS), "lookup": ("lookup.py", LOOKUP_KEYS), "detail": ("detail.py", DETAIL_REFS)}


def target_files(names=("search",), extra=None):
    """対象に足すファイル（手掛かりの根拠）。extra はさらに足すファイル"""
    files = dict(build_repos.WEB_FILES)
    for name in names:
        if name in EXTRA_SOURCES:
            rel, text = EXTRA_SOURCES[name]
            files[rel] = text
    files.update(extra or {})
    return files


def finding_ids(flow):
    """経路の名前 → 手掛かりつきの指摘の ID（台帳の最新の版から）"""
    found = {}
    for finding_id, finding in flow.findings().items():
        hint = finding.get("dynamic_hint")
        if not isinstance(hint, dict):
            continue
        for name, spec in ROUTES.items():
            if hint.get("route") == spec["route"]:
                found[name] = finding_id
    return found


def hint_item(name):
    spec = ROUTES[name]
    hint = {
        "class_id": "DYN-A-XSS-REFL",
        "method": "GET",
        "route": spec["route"],
        "param": spec["param"],
        "evidence": {"path": spec["path"], "quote": spec["evidence"]},
    }
    return l2lib.finding_item("VP-ASW-05", spec["path"], spec["quote"], dynamic_hint=hint,
                              rationale="入力がエスケープされずに応答の HTML に連結される（合成）")


def hint_agent(names=("search",)):
    """静的の packet（web.py などを含み、観点 VP-ASW-05 がある）で手掛かりつきの指摘を返す。ほかは clean、検証は confirm"""

    def agent(flow, packet, packet_doc):
        paths_shown = packet_doc.get("paths") or []
        viewpoints = packet_doc.get("viewpoint_ids") or []
        if packet_doc.get("area") == "static" and "VP-ASW-05" in viewpoints:
            items = [hint_item(name) for name in names if ROUTES[name]["path"] in paths_shown]
            if items:
                return l2lib.agent_response(l2lib.clean_output(packet_doc, items))
        return l2lib.clean_agent(flow, packet, packet_doc)

    return agent


class FlowFailure(AssertionError):
    pass


def audit(names=("search",), extra=None, version="before", hook=None, sandbox=None):
    """audit を 1 回回し、手掛かりつきの指摘（names の数）を台帳に入れた Flow を返す（hook の既定は None。retest の実行は
    自分の canary を持つので、audit にフックは要らない）。呼び手が close する"""
    flow = l2lib.Flow(mode="audit", agent=hint_agent(names), hook=hook, sandbox=sandbox)
    try:
        flow.build_target(version, extra=target_files(names, extra))
        flow.run()
        found = [finding for finding in flow.findings().values() if isinstance(finding.get("dynamic_hint"), dict)]
        if not flow.finished or len(found) != len(names):
            raise FlowFailure("audit で手掛かりつきの指摘を台帳に入れられませんでした: %r" % ([step.rest for step in flow.steps][-5:],))
        return flow
    except BaseException:
        flow.close()
        raise


def local_url(stub):
    return "http://127.0.0.1:%d/" % stub.port


def local_retest(base, stub, **kwargs):
    """local の retest（宛先は 127.0.0.1 のスタブ。フックの既定は None〔local は witness を求めない〕）"""
    inputs = {"env-url.txt": l2lib.env_url_input(local_url(stub))}
    inputs.update(kwargs.pop("inputs", {}) or {})
    kwargs.setdefault("hook", None)
    return l2lib.Flow(mode="retest", sandbox=base.sb, target=base.target, inputs=inputs, **kwargs)


def staging_transport(stub, extra_routes=None, ca_file=None):
    """staging の送信の実体（私設アドレス 10.20.30.40:80 → スタブ。extra_routes は (アドレス, ポート) → スタブの行を足す）"""
    mapping = l2lib.stub_route(stub)
    for (address, port), server in (extra_routes or {}).items():
        mapping[(address, port)] = ("127.0.0.1", server.port)
    return l2lib.redirect_transport(mapping, ca_file=ca_file)


def staging_retest(base, transport, resolver=None, url=STAGING_URL, cidrs=STAGING_CIDRS, **kwargs):
    """staging の retest（名前を私設アドレスに解決し、送信の実体でスタブへ向ける。フックの既定は bash〔witness が要る〕で、
    起こすのは canary（B02）と witness（B26）に要る段だけ〔FAST_HOOKS〕。フックそのものを試す試験は hook_only=None を渡す）"""
    inputs = {
        "env-url.txt": l2lib.env_url_input(url, cidrs=cidrs),
        "consent-1.txt": l2lib.env_consent_input(),
    }
    inputs.update(kwargs.pop("inputs", {}) or {})
    kwargs.setdefault("hook", "bash")
    kwargs.setdefault("hook_only", FAST_HOOKS)
    return l2lib.Flow(mode="retest", sandbox=base.sb, target=base.target, inputs=inputs,
                      resolver=resolver or l2lib.staging_resolver(), transport=transport, **kwargs)


def steps_of(flow, prefix):
    """REST がその語で始まる Bash の段（実行したもの・フックに止められたもの）"""
    return [step for step in flow.steps if step.tool == "Bash" and step.rest and step.rest.startswith(prefix)]


def probe_steps(flow):
    return steps_of(flow, "probe run")


def runlog_of(flow, kind=None):
    rows = flow.runlog_rows()
    return [row for row in rows if kind is None or row.get("type") == kind]


def events_of(flow, name):
    return [row["data"] for row in runlog_of(flow, "event") if (row.get("data") or {}).get("name") == name]


def results_of(flow, envelope):
    """probe run の封筒の data.results_file（probe-results.json）。無ければ None"""
    path = ((envelope or {}).get("data") or {}).get("results_file")
    if not path:
        return None
    return safe_io.read_json(path, base=flow.target_dir(), max_bytes=16 * 1024 * 1024)


def query_values(stub):
    """スタブが受けたクエリの値（URL 符号化を解いた値と符号化した綴りの両方）"""
    values = set()
    for record in stub.requests:
        for _key, value in urllib.parse.parse_qsl(record["query"], keep_blank_values=True):
            if value:
                values.add(value)
                values.add(urllib.parse.quote(value, safe=""))
                values.add(urllib.parse.quote_plus(value))
    return values


def plan_of(flow):
    """この実行の plan.json（登録簿の対象フォルダの runs の下。無ければ None）"""
    target_dir = flow.target_dir()
    path = os.path.join(target_dir, "runs", flow.run_id, "plan.json") if target_dir else None
    if not path or not os.path.isfile(path):
        return None
    return safe_io.read_json(path, base=target_dir, max_bytes=16 * 1024 * 1024)


def write_stop(flow, which="global"):
    """停止ファイル（利用者が作る。試験は利用者の代わり）。作ったパス"""
    deps = flow.deps
    path = paths.global_stop_path(deps) if which == "global" else paths.session_stop_path(deps, flow.session_id)
    roots = paths.roots(deps)
    safe_io.ensure_dir(os.path.dirname(path), roots)
    safe_io.write_bytes(path, b"", roots)
    return path


def text_of(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True) if not isinstance(value, str) else value


# ---- bb.sh を bash で起こす（AC-45・AC-55）----

# CLAUDE_CODE_SESSION_ATTENDED を置かないときの印
MISSING = object()


class BBRunner(object):
    """bb.sh を bash で起こす（HOME・USERPROFILE は一時のホーム。起動の環境は envpolicy.child_env の最小の環境に足す）。B01 から始めるので、
    一時のホームをアカウントのホームとみなす写し（hook_testlib.staged）の bb.sh を使う"""

    def __init__(self, sb):
        self.sb = sb
        self.entry = safe_io.to_slash(os.path.join(hook_testlib.staged(), "scripts", "entry", "bb.sh"))
        self.calls = []

    def env(self, attended, extra=None):
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(self.sb.home)
        env["USERPROFILE"] = self.sb.home
        env["CLAUDE_CODE_ENTRYPOINT"] = "cli"
        if attended is not MISSING:
            env["CLAUDE_CODE_SESSION_ATTENDED"] = attended
        env.update(extra or {})
        return env

    def __call__(self, args, attended="1", cwd=None, extra=None):
        done = subprocess.run(
            [l2lib.BASH, self.entry] + list(args), cwd=cwd or self.sb.path("ws"), env=self.env(attended, extra), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=180,
        )
        out = done.stdout
        err = done.stderr
        lines = [line for line in out.splitlines() if line.strip()]
        if len(lines) != 1:
            raise AssertionError("bb.sh の封筒が 1 行ではありません（%s）: %r %r" % (" ".join(args[:2]), out[:300], err[-300:]))
        envelope = json.loads(lines[0])
        self.calls.append((list(args), done.returncode, envelope, out, err))
        return done.returncode, envelope, out, err

    def start_run(self, target, attended="1", cwd=None):
        """B01 → B02 → B03 → （args.txt）→ B04。run_id"""
        code, started, _out, err = self(["session", "start", "--mode", "audit"], attended, cwd)
        if code != 0:
            raise AssertionError("B01 が失敗しました: %r %s" % (started.get("display"), err[-300:]))
        run_id = started["run_id"]
        nonce = started["data"]["canary"]["nonce"]
        code, _fired, _out, _err = self(["canary", "fire", "--run", run_id, "--nonce", nonce], attended, cwd)
        if code != 13:
            raise AssertionError("B02 はフックが無いので実行される（終了コード 13）はず: %r" % code)
        self(["canary", "check", "--run", run_id, "--nonce", nonce], attended, cwd)
        tree_testlib.write(os.path.join(started["data"]["inbox"], "args.txt"), '"%s"' % safe_io.to_slash(target))
        code, validated, _out, _err = self(["args", "validate", "--run", run_id, "--inbox", "args.txt"], attended, cwd)
        if code != 0:
            raise AssertionError("B04 が失敗しました: %r" % (validated.get("display"),))
        return run_id

    def preflight(self, run_id, attended="1", cwd=None):
        return self(["preflight", "run", "--run", run_id], attended, cwd)

    def end(self, run_id, attended="1", cwd=None):
        self(["session", "end", "--run", run_id], attended, cwd)
