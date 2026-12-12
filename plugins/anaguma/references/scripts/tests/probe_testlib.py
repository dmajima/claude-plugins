"""probe の試験（test_probe_*.py）の共通の部品。実際の通信をしない（transport・resolver・時計を差し替える。7.2）。

- FakeTime: 壁の時計と単調な時計（sleep で両方が進む）
- FakeResolver・FakeTransport: 名前解決と送信の偽物（呼び出しを数える。送信の回数をスタブの受信件数の代わりにする）
- Fixture: 範囲・承諾・診断区間・計画・承認を登録簿と照合が通る形で用意し、B25（probe prepare）と B26（probe run）を呼ぶ
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
from datetime import timedelta

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, netpolicy, paths, safe_io, window  # noqa: E402
from probe import probe_net, witness  # noqa: E402
from runlog import run_log  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import plan as plan_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

RUN_ID = lib.RUN_ID
NOW = lib.NOW
SID = "sess-probe-01"
PRIVATE_IP = "10.20.30.40"
PUBLIC_IP = "93.184.216.34"
STAGING_HOST = "staging.example.com"
TOKEN_NONCE = "0123456789abcdef0123456789abcdef"
load_table = lib.load_table
# B25・B26 の面の照らし直しを通す環境（CLI の入口の値。B01 と同じ規則。probe.surface_problem）
SURFACE_ENV = {"CLAUDE_CODE_ENTRYPOINT": "cli"}

ENVS = {
    "staging_private": {"class": "staging", "url": "https://staging.example.com/", "cidrs": ["10.0.0.0/8"], "condition": "yes"},
    "staging_public": {"class": "staging", "url": "https://staging.example.com/", "cidrs": [], "condition": "yes"},
    # base_url に経路がある検証環境（LD-59 の (5): 手掛かりの route と版の経路は、この経路からの相対）
    "staging_app": {"class": "staging", "url": "https://staging.example.com/app/", "cidrs": ["10.0.0.0/8"], "condition": "yes"},
    "staging_condition_unknown": {"class": "staging", "url": "https://staging.example.com/", "cidrs": ["10.0.0.0/8"], "condition": "unknown"},
    "production": {"class": "production", "url": "https://staging.example.com/", "cidrs": ["10.0.0.0/8"], "condition": "yes"},
    "local": {"class": "local", "url": "http://127.0.0.1:8080/", "cidrs": ["127.0.0.0/8", "::1/128"], "declaration": True},
    "local_name": {"class": "local", "url": "http://localhost:8080/", "cidrs": ["127.0.0.0/8", "::1/128"], "declaration": True},
    "local_undeclared": {"class": "local", "url": "http://127.0.0.1:8080/", "cidrs": ["127.0.0.0/8", "::1/128"], "declaration": False},
}
# 環境の名前 → 既定の名前解決
RESOLVE = {
    "staging_private": {STAGING_HOST: [PRIVATE_IP]},
    "staging_public": {STAGING_HOST: [PUBLIC_IP]},
    "staging_app": {STAGING_HOST: [PRIVATE_IP]},
    "staging_condition_unknown": {STAGING_HOST: [PRIVATE_IP]},
    "production": {STAGING_HOST: [PRIVATE_IP]},
    "local": {},
    "local_name": {"localhost": ["::1", "127.0.0.1"]},
    "local_undeclared": {},
}


class FakeTime(object):
    """壁の時計（now）と単調な時計（monotonic）。sleep と advance で両方が同じだけ進む。呼ぶと壁の時計の値を返す"""

    def __init__(self, now=NOW):
        self.wall = now
        self.mono = 1000.0
        self.sleeps = []
        self.on_advance = None

    def __call__(self):
        return self.wall

    def now(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.advance(seconds)

    def advance(self, seconds):
        self.mono += seconds
        self.wall = self.wall + timedelta(seconds=seconds)


class FakeResolver(object):
    """名前解決の偽物。値が関数なら呼び出しの回数を渡して呼ぶ（判定の後に別のアドレスに変わる名前などを作る）"""

    def __init__(self, table):
        self.table = dict(table)
        self.calls = []

    def __call__(self, host, port):
        self.calls.append((host, port))
        value = self.table.get(host)
        if value is None:
            raise OSError("名前を解決できない（試験）")
        if callable(value):
            return list(value(len(self.calls)))
        return list(value)


def response(status=200, headers=(), body=b"", elapsed_s=0.05, truncated=False, tls=None, error=None, on_send=None):
    """FakeTransport が返す応答の指定（error は TransportError の種類）"""
    return {"status": status, "headers": list(headers), "body": body, "elapsed_s": elapsed_s, "truncated": truncated, "tls": tls, "error": error, "on_send": on_send}


class FakeTransport(object):
    """送信の偽物。script の順に応答を返し（尽きたら default）、送信の回数と要求を記録する。応答の待ちの分だけ時計を進める"""

    def __init__(self, time, script=(), default=None):
        self.time = time
        self.script = list(script)
        self.default = default or response()
        self.calls = []
        self.spans = []

    def __call__(self, request):
        self.calls.append(request)
        spec = self.script.pop(0) if self.script else self.default
        if callable(spec):
            spec = spec(request, len(self.calls))
        began = self.time.monotonic()
        self.time.advance(spec.get("elapsed_s", 0.05))
        self.spans.append((began, self.time.monotonic()))
        if spec.get("on_send") is not None:
            spec["on_send"](request, len(self.calls))
        if spec.get("error"):
            raise probe_net.TransportError(spec["error"])
        return probe_net.Response(spec.get("status", 200), spec.get("headers", []), spec.get("body", b""), spec.get("truncated", False), spec.get("tls"))


def staging_actions():
    """検証環境で使える確認クラスの ID と版の要求（VERSION）（承諾の記録の allowed_actions と同じ作り。scope/ask.py の _allowed_actions）"""
    out = []
    for class_id, item in probe_net.classes_table().items():
        if probe_net.class_allows(item, "staging", "GET") or probe_net.class_allows(item, "staging", "HEAD"):
            out.append(class_id)
    return sorted(out + [probe_net.VERSION_CLASS])


def env_doc(name, today, env_id="e1", token=None):
    spec = ENVS[name]
    target = netpolicy.parse_url(spec["url"])
    return {
        "env_id": env_id,
        "class": spec["class"],
        "base_urls": [target.url],
        "allow": {"hosts": [target.host], "cidrs": list(spec.get("cidrs", [])), "ports": [target.port]},
        "local_declaration": {"at": jsonio.iso_utc(NOW), "run_id": RUN_ID, "choice_sha256": "c" * 64} if spec.get("declaration") else None,
        "condition": {"answer": spec["condition"], "at": jsonio.iso_utc(NOW)} if spec.get("condition") else None,
        "admin_can_change": "yes",
        "layers": [],
        "edge_present": None,
        "ownership": {"method": "well_known", "token": token, "verified_at": None} if token else None,
        "version_source": None,
        "consent_ref": None if spec["class"] == "local" else "consent.json",
        "answers_valid_until": (today + timedelta(days=90)).isoformat(),
    }


def token_doc(today):
    return {"issued": (today - timedelta(days=1)).isoformat(), "expires": (today + timedelta(days=30)).isoformat(), "nonce_sha256": jsonio.sha256_hex(TOKEN_NONCE)}


def token_body(today, host=STAGING_HOST, env_id="e1", nonce=TOKEN_NONCE):
    lines = ["host=" + host, "env=" + env_id, "issued=" + (today - timedelta(days=1)).isoformat(), "expires=" + (today + timedelta(days=30)).isoformat(), "nonce=" + nonce]
    return ("\n".join(lines) + "\n").encode("ascii")


def luhn_number(prefix="400000000000000"):
    """Luhn に通る合成の番号（試験の中で組み立てる。ファイルに書かない）"""
    for check in range(10):
        candidate = prefix + str(check)
        total = 0
        for index, ch in enumerate(reversed(candidate)):
            value = int(ch)
            if index % 2 == 1:
                value *= 2
                if value > 9:
                    value -= 9
            total += value
        if total % 10 == 0:
            return candidate
    raise AssertionError("Luhn の番号を作れない")


class Fixture(object):
    """B25・B26 を呼べる一式。既定は自身の資産・検証環境（プライベート）・対話・フックの記録あり・診断区間あり"""

    def __init__(
        self,
        env="staging_private",
        requests=None,
        variants=None,
        window_open=True,
        asset_class="self",
        attended="interactive",
        consent=True,
        token=False,
        approval=True,
        hook="confirmed",
        approval_offset_s=10,
        permission_mode="default",
        production_hosts=None,
        version_source=None,
    ):
        self.home = lib.Home(mode="retest", attended=attended)
        self.stop_created_at = None
        self.time = FakeTime(NOW)
        self.home.clock = self.time
        # B25・B26 は面を照らし直すので、CLI の入口の値を渡す（面ごとの行は test_probe_request_shape.py）
        self.deps = self.home.deps.replace(now=self.time.now, monotonic=self.time.monotonic, sleep=self.time.sleep,
                                           env=dict(SURFACE_ENV))
        self.home.deps = self.deps
        self.env_name = env
        self.home.set_target(hook=hook)
        state = self.state()
        self.target_key = state["target_key"]
        self.today = NOW.date()
        customer_name = "株式会社サンプル" if asset_class == "customer" else None
        self.loc = common.location(self.deps, state, asset_class=asset_class, customer_name=customer_name, create=True)
        customer = scope_guard.customer_block(customer_name) if customer_name else None
        doc = scope_guard.new_scope(self.deps, state, asset_class, customer, None)
        doc["environments"] = [env_doc(env, self.today, token=token_doc(self.today) if token else None)]
        doc["environments"][0]["version_source"] = version_source
        doc["production_hosts"] = list(production_hosts or [])
        scope_guard.save_scope(self.deps, self.loc, doc, RUN_ID)
        self.scope_doc = doc
        if consent and ENVS[env]["class"] != "local":
            data = {
                "approver_role": "情報システム部長",
                "basis_ref": "TICKET-42",
                "start": (self.today - timedelta(days=1)).isoformat(),
                "end": (self.today + timedelta(days=30)).isoformat(),
                "hours": None,
                "input_sha256": "e" * 64,
            }
            record = consent_mod.env_record(self.deps, RUN_ID, data, asset_class if asset_class != "customer" else "self", staging_actions())
            consent_mod.save_consent(self.deps, self.loc, record, RUN_ID)
        self.window_open = window_open
        if window_open:
            self.open_window(permission_mode)
        klass = "local" if ENVS[env]["class"] == "local" else "staging"
        if callable(requests):
            self.requests = requests(self)
        else:
            self.requests = requests if requests is not None else self.default_requests()
        self.ownership_first = any(item["check_class"] == plan_mod.OWNERSHIP_CLASS for item in self.requests)
        self.plan = self.make_plan(self.requests, variants or [], klass)
        self.plan_hash = self.plan["plan_hash"]
        if approval:
            self.write_approval(self.plan_hash, approval_offset_s, permission_mode)
        self.resolver = FakeResolver(RESOLVE.get(env, {}))
        self.transport = FakeTransport(self.time)
        self.deps = self.deps.replace(resolver=self.resolver, transport=self.transport)
        self.home.deps = self.deps
        self.time.advance(20)

    # ---- 材料 ----

    def close(self):
        self.home.close()

    def state(self):
        return window.load_state(self.deps, RUN_ID)

    def update_state(self, **fields):
        return self.home.update_state(**fields)

    def base_url(self):
        return netpolicy.parse_url(ENVS[self.env_name]["url"]).origin()

    def finding(self, number):
        return "BB-%s-%04d" % (self.target_key[:8], number)

    def request(self, number, path, check_class="DYN-P-HEADERS", method="GET", derive=None, finding=True):
        return {
            "plan_item_id": "i%04d" % number,
            "finding_id": self.finding(number) if finding else None,
            "method": method,
            "url": self.base_url() + path,
            "check_class": check_class,
            "derive": derive,
        }

    def ownership_request(self):
        return {
            "plan_item_id": "i0000",
            "finding_id": None,
            "method": "GET",
            "url": netpolicy.ownership_url(ENVS[self.env_name]["url"]),
            "check_class": plan_mod.OWNERSHIP_CLASS,
            "derive": "ownership_token",
        }

    def default_requests(self):
        return [self.request(1, "/a"), self.request(2, "/b", method="HEAD")]

    def open_window(self, permission_mode="default"):
        venv = {"python": "C:/bb-test/venv/python.exe", "pyvenv_cfg": "C:/bb-test/venv/pyvenv.cfg", "pyvenv_cfg_sha256": "0" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, RUN_ID)),
            "inbox": safe_io.to_slash(paths.inbox_dir(self.deps, RUN_ID)),
            "workspace": safe_io.to_slash(paths.workspace_dir(self.deps, RUN_ID)),
        }
        capability = {"deny_effective": True, "permission_mode": permission_mode, "agent_context": "main", "canary_at": jsonio.iso_utc(self.time.now())}
        window.create_window(self.deps, SID, RUN_ID, "retest", venv, "C:/bb-test/plugin/references/scripts/entry/bb.sh", work, capability)
        self.update_state(session_id=SID)

    def make_plan(self, requests, variants, klass):
        plan = {
            "schema": "bb.plan/1",
            "run_id": RUN_ID,
            "mode": "retest",
            "target_key": self.target_key,
            "created_at": jsonio.iso_utc(NOW),
            "areas": [],
            "inventory_sha256": None,
            "intel": {"query": False, "destinations": [], "public_count": 0, "excluded_count": 0, "list_sha256": None},
            "dynamic": common.dynamic_block("e1", klass, requests, self.ownership_first),
            "variants": [],
            "deferred": 0,
            "limits": netpolicy.limits_copy(),
            "body": ["計画（試験）"],
        }
        for raw in variants:
            variant = {"label": raw["label"], "finding_ids": [self.finding(number) for number in raw["numbers"]]}
            variant["plan_hash"] = common.variant_digest(plan, variant)
            plan["variants"].append(variant)
        plan["plan_hash"] = common.plan_digest(plan)
        errors = plan_mod.validate_plan(plan)
        if errors:
            raise AssertionError("試験の計画の形が違う: %s" % errors[0])
        common.write_registered(self.deps, self.loc, common.run_rel(RUN_ID, "plan.json"), "plan", plan, RUN_ID)
        return plan

    def write_approval(self, plan_hash, offset_s=10, permission_mode="default", **overrides):
        created = NOW + timedelta(seconds=offset_s)
        approval = {
            "schema": "bb.approval/1",
            "run_id": RUN_ID,
            "plan_hash": plan_hash,
            "question_hash": "b" * 64,
            "choice": "実施（試験）",
            "created_at": jsonio.iso_utc(created),
            "expires_at": jsonio.iso_utc(created + timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
            "used_at": None,
            "permission_mode": permission_mode,
            "local_declaration": False,
        }
        approval.update(overrides)
        common.write_registered(self.deps, self.loc, common.run_rel(RUN_ID, "approval.json"), "approval", approval, RUN_ID)
        return approval

    def read_approval(self):
        return common.read_registered(self.deps, self.loc, common.run_rel(RUN_ID, "approval.json"))

    def write_witness(self, nonce, plan_hash=None, bash_timeout_ms=None, sid=SID, **overrides):
        """フック（guard.py）が書く witness の写し"""
        record = {
            "schema": "bb.witness/1",
            "run_id": RUN_ID,
            "plan_hash": plan_hash or self.plan_hash,
            "nonce_sha256": jsonio.sha256_hex(nonce),
            "session_id": sid,
            "permission_mode": "default",
            "agent_context": "main",
            "tool_use_id": "toolu_test",
            "bash_timeout_ms": bash_timeout_ms if bash_timeout_ms is not None else self.timeout_ms(plan_hash),
            "observed_at": jsonio.iso_utc(self.time.now()),
            "consumed_at": None,
        }
        record.update(overrides)
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.witness_dir(self.deps, sid), roots)
        safe_io.write_json(paths.witness_path(self.deps, sid, nonce), record, roots)
        return record

    def timeout_ms(self, plan_hash=None):
        import probe

        dynamic, _label = probe.approved_dynamic(self.plan, plan_hash or self.plan_hash)
        if dynamic is None:
            # 計画に無い plan_hash（書き換えた witness の行）は計画の値を使う
            dynamic = self.plan["dynamic"]
        return int(dynamic["bash_timeout_ms"])

    def stop_file(self, which="global"):
        path = paths.global_stop_path(self.deps) if which == "global" else paths.session_stop_path(self.deps, SID)
        roots = paths.roots(self.deps)
        safe_io.ensure_dir(os.path.dirname(path), roots)
        safe_io.write_bytes(path, b"", roots)
        return path

    # ---- 呼び出し ----

    def prepare(self):
        return lib.call(witness, ["probe", "prepare", "--run", RUN_ID], self.deps)

    def nonce_of(self, envelope):
        command = envelope["next"][0]["command"]
        match = re.search(r"--nonce ([0-9a-f]{32})$", command)
        if match is None:
            raise AssertionError("probe run の命令がありません: %r" % command)
        return match.group(1)

    def argv(self, nonce, plan_hash=None):
        return ["probe", "run", "--run", RUN_ID, "--plan-hash", plan_hash or self.plan_hash, "--nonce", nonce]

    def run(self, nonce, plan_hash=None):
        return lib.call(probe_net, self.argv(nonce, plan_hash), self.deps)

    def run_dispatch(self, nonce, plan_hash=None):
        return lib.call_dispatch(self.argv(nonce, plan_hash), self.deps)

    def prepare_and_run(self, witness_kwargs=None, plan_hash=None):
        """B25 → （フックが書く）witness → B26。(B25 の封筒, B26 の終了コード, B26 の封筒, nonce)"""
        code, prepared = self.prepare()
        if code != 0 or not prepared["data"].get("prepared"):
            return prepared, code, None, None
        nonce = self.nonce_of(prepared)
        if self.window_open and witness_kwargs is not False:
            self.write_witness(nonce, plan_hash, **(witness_kwargs or {}))
        self.time.advance(1)
        code, env = self.run(nonce, plan_hash)
        return prepared, code, env, nonce

    # ---- 観測 ----

    def sent(self):
        return len(self.transport.calls)

    def log_ctx(self):
        return run_log.target_context(self.deps, RUN_ID)

    def runlog_rows(self):
        loaded = run_log.load(self.deps, self.log_ctx())
        if loaded["status"] != run_log.STATUS_OK:
            raise AssertionError("実行記録の連鎖が壊れている: %r" % (loaded["problems"][:3],))
        return loaded["rows"]

    def rows_of(self, kind):
        return [row["data"] for row in self.runlog_rows() if row["type"] == kind]

    def events(self, name):
        return [data for data in self.rows_of("event") if data.get("name") == name]

    def results(self):
        path = self.loc.path(common.run_rel(RUN_ID, "probe-results.json"))
        return safe_io.read_json(path, base=self.loc.target_dir, missing_ok=True)

    def all_file_bytes(self):
        """一時の領域のすべてのファイルの中身（応答の本文が残っていないことを確かめる）"""
        chunks = []
        for folder, _dirs, files in os.walk(self.home.root):
            for name in files:
                with open(os.path.join(folder, name), "rb") as handle:
                    chunks.append(handle.read())
        return b"\n".join(chunks)


# ---- 表の行から場面を組み立てる（test_probe_run.py の表）----

BODY_CANARY = "bb-probe-body-canary-7f3a"
# 能動の要求は B24 の形（param 1 つで、値が目印 bb + 16 桁の 16 進から作った値。scope/plan.py の request_shape_problem）だけを送る。
# 表の行の既定の目印と、クエリの値を記録に残さないことを確かめる目印（ac47 の out-002）
ACTIVE_TOKEN = lib.ACTIVE_TOKEN
active_query = lib.active_query
QUERY_TOKEN = "9c1e0f2a3b4c5d6e"
QUERY_CANARY = "bb" + QUERY_TOKEN
ACTIVE_CLASSES = ("DYN-A-XSS-REFL", "DYN-A-REDIRECT", "DYN-A-HDRINJ", "DYN-A-ERROR")
FIXTURE_KEYS = ("env", "window_open", "asset_class", "attended", "consent", "token", "approval", "hook", "approval_offset_s", "permission_mode", "production_hosts")


def body_of(spec):
    """応答の本文の指定（文字列か、部品の並び）。合成の個人情報は実行の中で組み立てる"""
    if spec is None:
        return b""
    parts = spec if isinstance(spec, list) else [spec]
    out = []
    for part in parts:
        if isinstance(part, str):
            out.append(part)
        elif part.get("canary"):
            out.append(BODY_CANARY)
        elif part.get("email"):
            out.append("someone@example.com")
        elif part.get("phone"):
            out.append("090-0000-0000")
        elif part.get("card") == "valid":
            out.append(luhn_number())
        elif part.get("card") == "invalid":
            number = luhn_number()
            out.append(number[:-1] + str((int(number[-1]) + 1) % 10))
        elif "pad" in part:
            out.append("x" * int(part["pad"]))
        elif part.get("token") == "valid":
            out.append(token_body(NOW.date()).decode("ascii"))
        elif part.get("token") == "wrong_nonce":
            out.append(token_body(NOW.date(), nonce="f" * 32).decode("ascii"))
        else:
            raise AssertionError("本文の部品の指定が違う: %r" % (part,))
    return "".join(out).encode("utf-8")


def _apply_stop(fx, which):
    if which:
        fx.stop_file(which)
        fx.stop_created_at = jsonio.iso_utc(fx.time.now())


def advance_of(value):
    """B25 から B26 までの秒数（TTL・TTL-1・TTL+1 は nonce の期限からの相対。値を表に書き写さない）"""
    if isinstance(value, (int, float)):
        return value
    import probe

    match = re.fullmatch(r"TTL([+-][0-9]+)?", value)
    if match is None:
        raise AssertionError("advance_s の指定が違う: %r" % (value,))
    return probe.NONCE_TTL_S + int(match.group(1) or 0)


def _response_spec(fx, raw):
    raw = dict(raw or {})
    which = raw.pop("stop_file", None)
    spec = response(
        status=raw.get("status", 200),
        headers=[tuple(item) for item in raw.get("headers", [])],
        body=body_of(raw.get("body")),
        elapsed_s=raw.get("elapsed_s", 0.05),
        error=raw.get("error"),
        on_send=(lambda request, count, which=which: _apply_stop(fx, which)) if which else None,
    )
    if raw.get("error"):
        spec["status"] = None
    return spec


def _requests_of(fx, specs):
    """表の行の要求。能動のクラスで path の無い行と active_param のある行は、B24 の形のクエリを付ける（path の後ろに ?param=値）"""
    out = []
    for item in specs:
        if item.get("ownership"):
            out.append(fx.ownership_request())
            continue
        check_class = item.get("class", "DYN-P-HEADERS")
        path = item.get("path", "/p%d" % item["n"])
        if "active_param" in item or ("path" not in item and check_class in ACTIVE_CLASSES):
            path += "?" + active_query(check_class, item.get("active_param", "v"), item.get("token", ACTIVE_TOKEN))
        out.append(fx.request(item["n"], path, check_class, item.get("method", "GET"), item.get("derive")))
    return out


def _one_byte(value):
    return value[:-1] + ("0" if value[-1] != "0" else "1")


def _mutate(fx, name, value):
    roots = paths.roots(fx.deps)
    if name == "approval_used":
        fx.write_approval(fx.plan_hash, used_at=jsonio.iso_utc(NOW + timedelta(seconds=15)))
    elif name == "approval_plan_one_byte":
        fx.write_approval(_one_byte(fx.plan_hash))
    elif name == "approve_variant":
        fx.write_approval(fx.plan["variants"][int(value)]["plan_hash"])
    elif name == "plan_tamper":
        path = fx.loc.path(common.run_rel(RUN_ID, "plan.json"))
        data = safe_io.read_bytes(path, base=fx.loc.target_dir)
        safe_io.write_bytes(path, data.replace(b"\xe8\xa8\x88\xe7\x94\xbb", b"\xe5\xa4\x89\xe6\x9b\xb4"), fx.loc.roots(fx.deps))
    elif name == "consent_actions":
        doc, _status = consent_mod.load_consent(fx.deps, fx.loc)
        doc["allowed_actions"] = list(value)
        consent_mod.save_consent(fx.deps, fx.loc, doc, RUN_ID)
    elif name == "proxy":
        doc, _status, _loc = scope_guard.load_scope(fx.deps, fx.state(), fx.loc)
        doc["network"]["proxy"] = value
        scope_guard.save_scope(fx.deps, fx.loc, doc, RUN_ID)
    elif name == "stop_file":
        fx.stop_file(value)
    elif name == "lock_age_s":
        safe_io.ensure_dir(paths.shared_locks_dir(fx.deps), roots)
        lock = os.path.join(paths.shared_locks_dir(fx.deps), fx.target_key + ".lock")
        safe_io.create_exclusive(lock, b"{}\n", roots)
        safe_io.set_mtime(lock, fx.deps.now_epoch() - int(value), roots)
    elif name == "resolve":
        table = {}
        for host, seq in value.items():
            if isinstance(seq, dict):
                answers = [list(item) for item in seq["seq"]]
                table[host] = lambda count, answers=answers: answers[min(count, len(answers)) - 1]
            else:
                table[host] = list(seq)
        fx.resolver.table.update(table)
    else:
        raise AssertionError("場面の変更の指定が違う: " + name)


def _witness_kwargs(fx, spec):
    if spec in (None, "write"):
        return {}
    if spec == "none":
        return False
    out = {}
    for name, value in spec.items():
        if name == "plan_hash" and value == "one_byte":
            out["plan_hash"] = _one_byte(fx.plan_hash)
        elif name == "consumed_at":
            out["consumed_at"] = jsonio.iso_utc(fx.time.now())
        elif name == "observed_offset_s":
            out["observed_at"] = jsonio.iso_utc(fx.time.now() + timedelta(seconds=value))
        else:
            out[name] = value
    return out


def run_scenario(spec):
    """表の 1 行を実行して観測を返す（B25 → witness → B26。twice は同じ命令を 2 回）"""
    fixture_args = dict((key, spec["fixture"][key]) for key in FIXTURE_KEYS if key in spec.get("fixture", {}))
    if "requests" in spec:
        # 要求の並びは対象鍵（finding_id の先頭）が決まってから作る
        fixture_args["requests"] = lambda holder: _requests_of(holder, spec["requests"])
    if spec.get("variants"):
        fixture_args["variants"] = spec["variants"]
    fx = Fixture(**fixture_args)
    observed = {"fx": fx}
    try:
        fx.transport.script = [_response_spec(fx, item) for item in spec.get("script", [])]
        if spec.get("default_response") is not None:
            fx.transport.default = _response_spec(fx, spec["default_response"])
        for item in spec.get("mutate", []):
            _mutate(fx, item[0], item[1] if len(item) > 1 else None)
        run_hash = fx.plan_hash
        if spec.get("run_hash", "").startswith("variant:"):
            run_hash = fx.plan["variants"][int(spec["run_hash"].split(":", 1)[1])]["plan_hash"]
        code, prepared = fx.prepare()
        observed["prepare_exit"] = code
        observed["prepare"] = prepared
        observed["prepared"] = bool(prepared["data"].get("prepared"))
        if spec.get("nonce") == "random":
            nonce = "9" * 32
        elif observed["prepared"]:
            nonce = fx.nonce_of(prepared)
        else:
            nonce = None
        observed["nonce"] = nonce
        observed["timeout_ms"] = prepared["next"][0]["timeout_ms"] if observed["prepared"] else None
        if nonce is None and not spec.get("run_without_prepare"):
            observed["sent"] = fx.sent()
            return observed
        if nonce is None:
            nonce = "9" * 32
        if fx.window_open:
            kwargs = _witness_kwargs(fx, spec.get("witness"))
            if kwargs is not False:
                kwargs.setdefault("plan_hash", run_hash)
                fx.write_witness(nonce, **kwargs)
        fx.time.advance(advance_of(spec.get("advance_s", 1)))
        for item in spec.get("pre_run", []):
            # B26 の直前の変更（ロックの古さなど、B26 の時刻からの相対で作るもの）
            _mutate(fx, item[0], item[1] if len(item) > 1 else None)
        if spec.get("dispatch"):
            code, env = fx.run_dispatch(nonce, run_hash)
        else:
            code, env = fx.run(nonce, run_hash)
        if spec.get("twice"):
            fx.time.advance(1)
            code, env = fx.run(nonce, run_hash)
        observed.update({"exit": code, "env": env, "sent": fx.sent()})
        try:
            observed["results"] = fx.results()
        except Exception:
            observed["results"] = None
        return observed
    except BaseException:
        fx.close()
        raise
