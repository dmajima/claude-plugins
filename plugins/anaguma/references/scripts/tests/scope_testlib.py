"""scope と core/netpolicy の試験（test_scope_*.py・test_core_netpolicy.py）の共通の部品。通信をしない。

- Home: 一時のホーム側の基点・作業フォルダ・対象（.git のあるフォルダ）・データ面の基点・state.json を作る
- Home.answer・hook_record: inbox の回答と、AskUserQuestion の回答の記録（PostToolUse の記録のフックの代わり。診断区間を始めた
  実行だけ。core/askbind で作る。LD-86）
- Clock・Tokens・FakeGit: 時計・乱数・git の偽物（Deps の注入口に渡す。7.2）
- call: サブコマンドの main を呼び、標準出力の封筒 1 行を読む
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

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, paths, safe_io, window  # noqa: E402
from core import deps as deps_mod  # noqa: E402

if _TESTS not in sys.path:
    sys.path.append(_TESTS)
import git_marker  # noqa: E402

TABLES = os.path.join(_TESTS, "tables")
RUN_ID = "r20261123T030000Z-1a2b3c4d"
NOW = datetime(2026, 11, 23, 3, 0, 0, tzinfo=timezone.utc)
JST = timezone(timedelta(hours=9))
# 診断区間を始めた実行の session_id（B03 が state.session_id に置く値の代わり。回答の記録の置き場所 control/{sid}/answers/ に使う）
SESSION_ID = "sess-scope-1"
# B24 の動的な再確認の要求のファイルと、その SHA-256 を残す実行記録の event（scope/plan.py の DYNAMIC_REQUESTS_FILE・STATIC_EVENT）
REQUESTS_FILE = "dynamic-requests.json"
STATIC_EVENT = "retest_static"
# 能動の要求の目印の素（16 桁の 16 進。B24 の request_token の値の代わり）
ACTIVE_TOKEN = "0123456789abcdef"


def active_value(class_id, token=ACTIVE_TOKEN):
    """B24（ledger/judge.py の active_values）が作る能動の値を百分率符号化した形（英数字と -._~ のほかを大文字の %XX にする）"""
    import urllib.parse

    from ledger import judge

    return urllib.parse.quote(judge.active_values(class_id, token)[0][1], safe="")


def active_query(class_id, param="v", token=ACTIVE_TOKEN):
    """B24 と同じ形の能動の要求のクエリ（param=値。param はちょうど 1 つ）"""
    return "%s=%s" % (param, active_value(class_id, token))


def claude_answers(questions, selections, other=None):
    """AskUserQuestion の回答の形（問の文 → 文字列）。selections は問ごとの label の並び（数は選択肢の位置）、other は問の位置 →
    自由記入。1 つだけ選ぶ問は label か自由記入（自由記入があればそれ）、複数選択は label と自由記入を ", " でつなぐ。何も無い問は鍵を置かない"""
    answers = {}
    for index, question in enumerate(questions):
        chosen = selections[index] if index < len(selections) else []
        labels = [question["options"][item]["label"] if isinstance(item, int) else item for item in chosen]
        note = (other or {}).get(index)
        if question["multiSelect"]:
            parts = labels + ([note] if note else [])
            text = ", ".join(parts) if parts else None
        else:
            text = note if note else (labels[0] if labels else None)
        if text is not None:
            answers[question["question"]] = text
    return answers


def load_table(name):
    with open(os.path.join(TABLES, name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    """進められる時計（aware datetime を返す）"""

    def __init__(self, now=NOW):
        self.value = now

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value = self.value + timedelta(seconds=seconds)


class Tokens(object):
    """決まった列の乱数（32 桁の 16 進）。上位の桁は 0 でなく f で埋める（B10 は数字が 11 桁以上続く nonce を捨てて引き直すので、
    0 の並びでは引く回数の上限で止まる。LD-136）"""

    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%x" % (0xABC000 + self.count)).rjust(nbytes * 2, "f")


class FakeGit(object):
    """git_ro の実行器の偽物。toplevel は cwd が root の配下のときだけ root を返し、remote は remote を返す"""

    def __init__(self, root=None, remote=None, missing=False):
        self.root = root
        self.remote = remote
        self.missing = missing
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((list(argv), cwd))
        if self.missing:
            return (None, "", "", "git_missing")
        if "--show-toplevel" in argv:
            if self.root and safe_io.is_within(safe_io.realpath(cwd), safe_io.realpath(self.root)):
                return (0, safe_io.to_slash(self.root) + "\n", "", None)
            return (128, "", "fatal: not a git repository (or any of the parent directories): .git\n", None)
        if "remote.origin.url" in argv:
            if self.remote:
                return (0, self.remote + "\n", "", None)
            return (1, "", "", None)
        return (1, "", "", None)


class Home(object):
    """一時のホーム側の基点・作業フォルダ・対象・データ面の基点"""

    def __init__(self, mode="audit", attended="interactive", local_tz=timezone.utc, now=NOW, remote=None, git_missing=False):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="bb-scope-"))
        self.home = os.path.join(self.root, "home", ".claude", ".local", "plugins", "anaguma")
        self.target = os.path.join(self.root, "target-repo")
        self.workarea = os.path.join(self.root, "workarea")
        self.data_root = os.path.join(self.root, "data", ".claude", ".local", "plugins", "anaguma")
        git_marker.make(self.target)
        os.makedirs(os.path.join(self.target, "src"))
        os.makedirs(self.workarea)
        self.clock = Clock(now)
        self.tokens = Tokens()
        self.git = FakeGit(root=self.target, remote=remote, missing=git_missing)
        self.deps = deps_mod.default_deps(
            now=self.clock, local_tz=local_tz, home_base=self.home, sleep=lambda seconds: None, token_hex=self.tokens, git=self.git, env={}
        )
        self.roots = paths.roots(self.deps, data_root=self.data_root)
        for folder in (
            paths.inbox_dir(self.deps, RUN_ID),
            paths.workspace_dir(self.deps, RUN_ID),
            paths.tmp_dir(self.deps, RUN_ID),
            paths.packets_dir(self.deps, RUN_ID),
            self.data_root,
        ):
            safe_io.ensure_dir(folder, self.roots)
        state = window.new_state(RUN_ID, mode)
        state["attended"] = None if attended is None else {"value": attended, "reason": "試験"}
        window.save_state(self.deps, RUN_ID, state)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # ---- 状態 ----

    def state(self):
        return window.load_state(self.deps, RUN_ID)

    def update_state(self, **fields):
        state = self.state()
        state.update(fields)
        window.save_state(self.deps, RUN_ID, state)
        return state

    def set_target(self, data_root=True, args=None, hook="confirmed"):
        """B04・B05 が書く欄を直接置く（その段の試験でないとき）"""
        real = safe_io.realpath(self.target)
        fields = {
            "target_realpath": safe_io.to_slash(real),
            "target_key": paths.target_key(real),
            "data_root": safe_io.to_slash(self.data_root) if data_root else None,
            "data_root_kind": "home" if data_root else None,
            "args": args
            or {"mode": self.state()["mode"], "areas": ["static", "deps", "config"], "report_only": False, "scope_only": False, "non_interactive": False},
        }
        if hook:
            fields["hook"] = {"status": hook, "detail": None, "at": jsonio.iso_utc(self.clock())}
        return self.update_state(**fields)

    # ---- 作業フォルダ ----

    def write_inbox(self, name, content):
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        path = os.path.join(paths.inbox_dir(self.deps, RUN_ID), name)
        safe_io.write_bytes(path, data, self.roots)
        return path

    def write_tmp(self, name, obj):
        path = os.path.join(paths.tmp_dir(self.deps, RUN_ID), name)
        safe_io.write_json(path, obj, self.roots)
        return path

    def write_requests(self, doc, bind=True):
        """tmp/dynamic-requests.json を書き、bind なら B24 と同じく、そのファイルの SHA-256 を実行記録の retest_static に残す（B14 は
        一致したときだけ要求を読む）。対象がまだ登録簿に無ければ、計画と同じ場所に登録する。ファイルの SHA-256 を返す"""
        from runlog import run_log
        import scope as common

        path = os.path.join(paths.tmp_dir(self.deps, RUN_ID), REQUESTS_FILE)
        data = safe_io.write_json(path, doc, self.roots)
        digest = jsonio.sha256_hex(data)
        if bind:
            state = self.state()
            common.location(self.deps, state, create=True)
            run_log.append_event(self.deps, run_log.target_context(self.deps, RUN_ID, state), STATIC_EVENT,
                                 {"static_sha256": "0" * 64, "requests_sha256": digest})
        return digest

    def write_intel(self, public=3, excluded=1):
        return self.write_tmp(
            "intel-deps.json",
            {
                "schema": "bb.intel-deps/1",
                "run_id": RUN_ID,
                "counts": {"public": public, "excluded": excluded},
                "list_sha256": "a" * 64,
                "destinations": ["api.osv.dev", "www.cisa.gov", "api.first.org"] if public else [],
            },
        )

    def answer(self, envelope, selections, other=None, hook_record=True):
        """ask make の封筒から回答を作って inbox に書く。selections は問ごとの label の並び（数は選択肢の位置）。
        hook_record が真で診断区間を始めた実行（state.hook が confirmed）なら、同じ回答の AskUserQuestion の記録も置く（hook_record）"""
        questions = envelope["data"]["ask"]["questions"]
        answers = []
        for index, chosen in enumerate(selections):
            labels = []
            for item in chosen:
                labels.append(questions[index]["options"][item]["label"] if isinstance(item, int) else item)
            answers.append({"index": index, "selected": labels, "other": (other or {}).get(index)})
        step = envelope["data"]["step"]
        doc = {"schema": "bb.answer/1", "question_hash": envelope["data"]["question_hash"], "answers": answers}
        self.write_inbox("answer-%s.json" % step, json.dumps(doc, ensure_ascii=False))
        if hook_record:
            # 1 回の発行への AskUserQuestion は 1 回（inbox を書き直す試験でも、利用者の回答の記録は最初の 1 件だけ）
            self.hook_record(envelope, selections, other, once=True)
        return "answer-%s.json" % step

    def hook_record(self, envelope, selections, other=None, tool_use_id=None, recorded_at=None, questions=None, sid=None, once=False,
                    answers=None):
        """AskUserQuestion の PostToolUse の記録のフックの代わりに、回答の記録を control/{sid}/answers/ に置く（core/askbind で作る）。
        sid を渡さないときは、診断区間を始めた実行（state.hook が confirmed）だけ置き、state.session_id が無ければ SESSION_ID を置く。
        recorded_at の既定はいまの時計の時刻（利用者が答えた時刻。発行の時刻以後・B12 の時刻以前）、questions の既定は封筒の
        data.ask.questions、answers（問の文 → 回答の文字列）の既定は selections と other から claude_answers で作る。
        once が真なら、その発行の後の同じ問の未使用の記録が既にあるときは置かない。置いた記録（置かなければ None）"""
        from core import askbind
        from scope import ask

        if sid is None:
            state = self.state()
            if not isinstance(state.get("hook"), dict) or state["hook"].get("status") != "confirmed":
                return None
            sid = state.get("session_id")
            if sid is None:
                sid = SESSION_ID
                self.update_state(session_id=sid)
        shown = questions if questions is not None else envelope["data"]["ask"]["questions"]
        issued = ask.load_issued(self.deps, RUN_ID, envelope["data"]["step"])
        if once and issued is not None:
            digest = askbind.questions_sha256(shown)
            after = jsonio.parse_iso_utc(issued["issued_at"])
            for doc in askbind.list_records(self.deps, sid):
                fresh = doc["questions_sha256"] == digest and jsonio.parse_iso_utc(doc["recorded_at"]) >= after
                if fresh and not askbind.is_used(self.deps, sid, doc["tool_use_id"]):
                    return None
        if recorded_at is None:
            recorded_at = jsonio.iso_utc(self.clock())
        self.hook_count = getattr(self, "hook_count", 0) + 1
        record = askbind.build_record(
            tool_use_id or "toolu_test_%04d" % self.hook_count,
            recorded_at,
            shown,
            claude_answers(shown, selections, other) if answers is None else answers,
            "tool_input.answers",
        )
        if not askbind.write_record(self.deps, sid, record):
            raise AssertionError("同じ tool_use_id の記録が既にあります: " + record["tool_use_id"])
        return record


# ---- 範囲と承諾の材料（表の短い指定から組み立てる）----

ENV_SPECS = {
    "staging_yes": {"declared": "staging", "url": "https://staging.example.com/", "condition": "yes"},
    "staging_no": {"declared": "staging", "url": "https://staging.example.com/", "condition": "no"},
    "staging_answers_expired": {"declared": "staging", "url": "https://staging.example.com/", "condition": "yes", "valid_days": -1},
    "production_declared": {"declared": "production", "url": "https://staging.example.com/", "condition": "yes"},
    "broad_allow": {"declared": "staging", "url": "https://staging.example.com/", "condition": "yes", "cidrs": ["0.0.0.0/0"]},
    "local_declared": {"declared": "local", "url": "http://127.0.0.1:8080/", "declaration": True},
    "local_undeclared": {"declared": "local", "url": "http://127.0.0.1:8080/", "declaration": False},
}


def env_doc(spec, today, env_id="e1"):
    """scope.json の environments の 1 件（宣言の区分・base_url・環境の条件・local の申告から）"""
    from core import netpolicy
    from scope import scope_guard

    if isinstance(spec, str):
        spec = ENV_SPECS[spec]
    target = netpolicy.parse_url(spec["url"])
    loopback = scope_guard.is_loopback_host(target)
    if "cidrs" in spec:
        cidrs = list(spec["cidrs"])
    elif spec["declared"] == "local" and loopback:
        cidrs = ["127.0.0.0/8", "::1/128"]
    elif target.host_kind != "name":
        cidrs = ["%s/32" % target.address]
    else:
        cidrs = []
    condition = spec.get("condition")
    env = {
        "env_id": env_id,
        "class": spec["declared"],
        "base_urls": [target.url],
        "allow": {"hosts": [target.host], "cidrs": cidrs, "ports": [target.port]},
        "local_declaration": {"at": jsonio.iso_utc(NOW), "run_id": RUN_ID, "choice_sha256": "c" * 64} if spec.get("declaration") else None,
        "condition": None if condition is None else {"answer": condition, "at": jsonio.iso_utc(NOW)},
        "admin_can_change": "yes",
        "layers": [],
        "edge_present": None,
        "ownership": None,
        "version_source": None,
        "consent_ref": None if spec["declared"] == "local" else "consent.json",
        "answers_valid_until": (today + timedelta(days=spec.get("valid_days", 90))).isoformat(),
    }
    if spec.get("break_allow"):
        env["allow"] = {"hosts": "staging.example.com"}
    return env


def pure_deps(now=NOW, local_tz=timezone.utc):
    return deps_mod.default_deps(now=Clock(now), local_tz=local_tz, home_base=os.path.join(_TESTS, "unused-home"), env={})


def customer_input(today, start=-1, end=30, name="株式会社サンプル", ref="SOW-2026-001"):
    return {
        "kind": "customer",
        "customer_name": name,
        "document_ref": ref,
        "start": (today + timedelta(days=start)).isoformat(),
        "end": (today + timedelta(days=end)).isoformat(),
        "hours": None,
        "input_sha256": "d" * 64,
    }


def customer_consent(deps, today, spec):
    """表の record の指定から顧客の承諾の記録を作る（None は記録なし）"""
    from scope import consent as consent_mod

    if spec is None:
        return None
    data = customer_input(today, spec.get("start", -1), spec.get("end", 30))
    selected = set(spec.get("contract", ["ai", "personal", "return"]))
    doc = consent_mod.customer_record(deps, RUN_ID, data, spec.get("approver", "access_admin"), spec.get("coverage", "full"), selected)
    if spec.get("unset"):
        doc[spec["unset"]] = None
    doc.update(spec.get("set", {}))
    if spec.get("ai_without_date"):
        doc["contract"]["ai_processing_allowed"]["date"] = None
    return doc


def env_consent(deps, today, kind):
    """自身・自社の検証環境の承諾の記録（valid・expired・missing・customer_valid）"""
    from scope import consent as consent_mod

    if kind == "missing":
        return None
    if kind == "customer_valid":
        return customer_consent(deps, today, {})
    start, end = (-60, -1) if kind == "expired" else (-1, 30)
    data = {
        "approver_role": "情報システム部長",
        "basis_ref": "TICKET-42",
        "start": (today + timedelta(days=start)).isoformat(),
        "end": (today + timedelta(days=end)).isoformat(),
        "hours": None,
        "input_sha256": "e" * 64,
    }
    return consent_mod.env_record(deps, RUN_ID, data, "self", [])


class Capture(object):
    """標準出力の受け皿（reconfigure を持つ。呼び出しの中で初めて読み込まれるモジュールの先頭の再構成を通すため）"""

    def __init__(self):
        self.stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline=chr(10))

    def text(self):
        self.stream.flush()
        return self.stream.buffer.getvalue().decode("utf-8")


def _lines(capture):
    text = capture.text()
    lines = text.splitlines()
    if len(lines) != 1:
        raise AssertionError("封筒が 1 行ではありません: %r" % (text[:500],))
    return json.loads(lines[0])


def call(module, argv, deps):
    """main を呼んで (終了コード, 封筒) を返す。標準出力はちょうど 1 行であること"""
    capture = Capture()
    with contextlib.redirect_stdout(capture.stream):
        code = module.main(list(argv), deps)
    return code, _lines(capture)


def call_dispatch(argv, deps):
    """entry/dispatch の main を通して呼ぶ（BBError の封筒も確かめるとき）"""
    from entry import dispatch

    capture = Capture()
    with contextlib.redirect_stdout(capture.stream):
        code = dispatch.main(list(argv), deps=deps)
    return code, _lines(capture)
