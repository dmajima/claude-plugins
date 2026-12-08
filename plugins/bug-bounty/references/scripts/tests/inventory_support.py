"""inventory の試験（test_inventory_*.py）の共通の部品。対象は一時フォルダに作り、実際の対象に触れない。

- 表の本文の展開: 隠し文字と秘密の形の値は表に書かず、試験の中で組み立てる（{U+202E} は文字、{AWS_KEY} などは秘密の形）
- TempHome: 一時のホーム側の基点・対象・データ面の基点・state.json・登録簿・計画（plan.json）を作る
- 封筒の取り出し（main の標準出力の 1 行）・リンクの作成（作れなければ None）
- 取り込みの記録の写し（record_ingest・settle）: B20 が実行記録に書く ledger_ingest の出来事のうち、B16・B17 が読む欄（H-1。
  B16・B17 は取り込みの終わっていない packet があると次を発行しない）
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import datetime
import io
import json
import os
import re
import shutil
import tempfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

import scope as scope_common  # noqa: E402
from core import jsonio, paths, registry, safe_io, window  # noqa: E402
from core import deps as deps_mod  # noqa: E402
from scope import consent as scope_consent  # noqa: E402
from scope import scope_guard  # noqa: E402

TESTS = os.path.join(SCRIPTS, "tests")
TABLES = os.path.join(TESTS, "tables")
NOW = datetime.datetime(2026, 11, 23, 4, 0, 0, 0, tzinfo=datetime.timezone.utc)
RUN_ID = "r20261123T040000Z-0a1b2c3d"

_TOKEN = re.compile(r"\{(U\+[0-9A-F]{4,6}|[A-Z_]+)\}")
# 秘密の形の値（実行時に組み立てる。表と試験のファイルに秘密の形を書かない〔7.1〕）
_SECRETS = {
    "AWS_KEY": lambda: "AK" + "IA" + "QZ" * 8,
    "GH_TOKEN": lambda: "gh" + "p_" + "aB3" * 12,
    "PRIVATE_KEY_HEADER": lambda: "-" * 5 + "BEGIN RSA " + "PRIVATE KEY" + "-" * 5,
    "PASSWORD_ASSIGN": lambda: "pass" + "word = \"" + "x7Rq" * 3 + "\"",
}


def expand(text):
    """表の本文の {U+XXXX}（文字）と {名前}（秘密の形の値）を実行時に展開する。"""

    def repl(matched):
        token = matched.group(1)
        if token.startswith("U+"):
            return chr(int(token[2:], 16))
        if token in _SECRETS:
            return _SECRETS[token]()
        raise ValueError("未知の展開: " + token)

    return _TOKEN.sub(repl, text)


def secret_value(name):
    return _SECRETS[name]()


def content(spec):
    """表の 1 ファイルの中身（bytes）。text・lines・hex・size（埋める大きさ）と encoding・newline を読む。"""
    if isinstance(spec, str):
        return expand(spec).encode("utf-8")
    if "hex" in spec:
        return bytes.fromhex(spec["hex"])
    if "size" in spec:
        fill = spec.get("fill", "x")
        line = spec.get("line")
        if line:
            body = (expand(line) + "\n") * (spec["size"] // (len(line) + 1) + 1)
            return body[:spec["size"]].encode("utf-8")
        return (fill * spec["size"]).encode("utf-8")
    if "lines" in spec:
        text = spec.get("newline", "\n").join(expand(line) for line in spec["lines"])
    else:
        text = expand(spec.get("text", ""))
    data = text.encode(spec.get("encoding", "utf-8"))
    if spec.get("bom"):
        data = {"utf-8": b"\xef\xbb\xbf", "utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}[spec["bom"]] + data
    return data


def load_table(name):
    with open(os.path.join(TABLES, name), encoding="utf-8") as handle:
        return json.load(handle)


def clock(value=NOW):
    return lambda: value


class Ticker(object):
    """進める時計（monotonic）。呼ぶたびに step 秒進む。"""

    def __init__(self, step=0.0):
        self.value = 1000.0
        self.step = step

    def __call__(self):
        self.value += self.step
        return self.value


def make_link(source, link, directory):
    """リンクを作る（POSIX はシンボリックリンク、Windows のフォルダは作れなければ junction）。作れなければ None、作れたら種類。"""
    try:
        os.symlink(source, link, target_is_directory=directory)
        return "symlink"
    except (OSError, NotImplementedError, AttributeError):
        pass
    if os.name == "nt" and directory:
        try:
            import _winapi
            _winapi.CreateJunction(source, link)
            return "junction"
        except (OSError, ImportError, AttributeError):
            return None
    return None


def capture(function, *args, **kwargs):
    """main を呼び、(終了コード, 封筒) を返す（標準出力はちょうど 1 行）。"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = function(*args, **kwargs)
    lines = out.getvalue().splitlines()
    if len(lines) != 1:
        raise AssertionError("封筒が 1 行ではありません: %r" % out.getvalue()[:500])
    return code, json.loads(lines[0])


class TempHome(object):
    """一時のホーム側の基点・対象・データ面の基点。write_target で対象のファイルを作る（試験の準備だけが書く）。"""

    def __init__(self, monotonic=None):
        self.root = tempfile.mkdtemp(prefix="bb-inventory-")
        self.home = os.path.join(self.root, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.target = os.path.join(self.root, "target")
        self.outside = os.path.join(self.root, "outside")
        self.data_root = os.path.join(self.root, "data", ".claude", ".local", "plugins", "bug-bounty")
        self.setup_roots = safe_io.Roots([self.target, self.outside])
        safe_io.ensure_dir(self.target, self.setup_roots)
        safe_io.ensure_dir(self.outside, self.setup_roots)
        self.deps = deps_mod.default_deps(now=clock(), home_base=self.home, sleep=lambda seconds: None,
                                          monotonic=monotonic or Ticker())
        self.roots = paths.roots(self.deps, data_root=self.data_root)
        for folder in (paths.inbox_dir(self.deps, RUN_ID), paths.workspace_dir(self.deps, RUN_ID),
                       paths.tmp_dir(self.deps, RUN_ID), paths.packets_dir(self.deps, RUN_ID), self.data_root):
            safe_io.ensure_dir(folder, self.roots)
        self.target_real = safe_io.realpath(self.target)
        self.target_key = paths.target_key(self.target)
        self.target_dir = paths.target_dir(self.data_root, self.target, self.target_key)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write_target(self, rel, data):
        path = os.path.join(self.target, *rel.split("/"))
        safe_io.ensure_dir(os.path.dirname(path), self.setup_roots)
        safe_io.write_bytes(path, data, self.setup_roots)
        return path

    def write_files(self, files):
        for rel, spec in sorted(files.items()):
            self.write_target(rel, content(spec))

    def write_outside(self, rel, data):
        path = os.path.join(self.outside, *rel.split("/"))
        safe_io.ensure_dir(os.path.dirname(path), self.setup_roots)
        safe_io.write_bytes(path, data, self.setup_roots)
        return path

    def write_tree_record(self, count=0, run_id=RUN_ID, status="ok"):
        """B06 の事前の記録（作業フォルダの tree-before.json）の、B15〜B17 の関門が読む欄だけ（LD-96 の (2)・LD-98 の (4)・
        LD-100 の (4)。status は B06 が済んだ記録と同じ ok が既定）"""
        path = os.path.join(paths.work_dir(self.deps, RUN_ID), "tree-before.json")
        safe_io.write_json(path, {"schema": "bb.tree/1", "run_id": run_id, "phase": "before", "status": status,
                                  "link_network": {"count": count, "paths": [], "git": []}}, self.roots)
        return path

    def write_state(self, areas=None, session_id=None, attended="interactive", asset="self", tree_record=True):
        """state.json と、① の資産区分の回答（scope の実行の記録。asset が None なら書かない）。tree_record が真なら、B06 を
        経た実行と同じく事前の記録（リンクの数 0）も置く（B15〜B17 の関門はこの記録を求める）"""
        if tree_record:
            self.write_tree_record()
        state = window.new_state(RUN_ID, "audit")
        state["target_realpath"] = safe_io.to_slash(self.target_real)
        state["target_key"] = self.target_key
        state["data_root"] = safe_io.to_slash(self.data_root)
        state["data_root_kind"] = "home"
        state["attended"] = {"value": attended, "reason": "試験"}
        state["session_id"] = session_id
        if areas is not None:
            state["args"] = {"areas": list(areas)}
        window.save_state(self.deps, RUN_ID, state)
        if asset is not None:
            self.record_asset(asset)
        return state

    def record_asset(self, asset_class):
        """① の回答（scope/ask.py の record_asset が書く形）"""
        doc = scope_common.load_run_doc(self.deps, RUN_ID)
        doc["asset"] = {"class": asset_class, "at": jsonio.iso_utc(NOW), "label": "試験"}
        scope_common.save_run_doc(self.deps, RUN_ID, doc)

    def record_consent_input(self, name="顧客A"):
        """この実行の承諾の入力要求（B09）を通った記録（kind が customer の consent_input）"""
        doc = scope_common.load_run_doc(self.deps, RUN_ID)
        doc["consent_input"] = self._consent_input(name)
        scope_common.save_run_doc(self.deps, RUN_ID, doc)

    @staticmethod
    def _consent_input(name, start="2026-11-01", end="2026-12-31"):
        return {"kind": "customer", "document_ref": "承諾書 2026-001", "customer_name": name, "start": start, "end": end,
                "hours": None, "input_sha256": "c" * 64}

    def record_customer_consent(self, name="顧客A", start="2026-11-01", end="2026-12-31"):
        """顧客の承諾の記録（scope/consent.py の customer_record と save_consent。対象フォルダを customers/ に移す）"""
        state = window.load_state(self.deps, RUN_ID)
        loc = scope_common.location(self.deps, state, asset_class="customer", customer_name=name, create=True)
        doc = scope_consent.customer_record(self.deps, RUN_ID, self._consent_input(name, start, end), "access_admin",
                                            "full", {"ai", "personal", "return"})
        scope_consent.save_consent(self.deps, loc, doc, RUN_ID)
        return doc

    def confirm_scope(self, asset_class="self", customer_name=None):
        """承認記録つきの範囲（scope.json の confirmed。非対話の開始の条件）"""
        state = window.load_state(self.deps, RUN_ID)
        loc = scope_common.location(self.deps, state, asset_class=asset_class, customer_name=customer_name, create=True)
        doc, _status, loc = scope_guard.load_scope(self.deps, state, loc)
        if doc is None:
            block = scope_guard.customer_block(customer_name) if asset_class == "customer" else None
            doc = scope_guard.new_scope(self.deps, state, asset_class, block, None)
        doc["confirmed"] = {"run_id": RUN_ID, "at": jsonio.iso_utc(NOW), "approval_ref": "runs/%s/approval.json" % RUN_ID}
        scope_guard.save_scope(self.deps, loc, doc, RUN_ID)
        return doc

    def _target_dir_now(self):
        entry = registry.load(self.deps, self.target_key)
        return entry["target_dir"] if entry is not None else self.target_dir

    def register_plan(self, areas=("static", "config", "deps"), query=False, inventory_sha256=None, approve=True):
        """計画（plan_hash は scope.plan_digest で計算する）と、approve なら計画に結び付いた承認の記録を登録簿に置く"""
        registry.ensure_target(self.deps, self.target_key, self.target, "self", None, self.data_root, "home",
                               self.target_dir)
        plan = {"schema": "bb.plan/1", "run_id": RUN_ID, "mode": "audit", "target_key": self.target_key,
                "created_at": jsonio.iso_utc(NOW - datetime.timedelta(seconds=60)), "areas": list(areas),
                "inventory_sha256": inventory_sha256,
                "intel": {"query": query, "destinations": [], "public_count": 0, "excluded_count": 0,
                          "list_sha256": None},
                "dynamic": None, "variants": [], "limits": {}, "body": []}
        plan["plan_hash"] = scope_common.plan_digest(plan)
        registry.write_registered(self.deps, self.target_key, self._target_dir_now(), "runs/%s/plan.json" % RUN_ID,
                                  "plan", plan, RUN_ID, data_root=self.data_root, target_realpath=self.target)
        if approve:
            self.register_approval(plan)
        return plan

    def register_approval(self, plan, plan_hash=None, created=None, run_id=RUN_ID):
        """承認の記録（scope/ask.py の _write_approval と同じ形。既定は計画の 30 秒後に作った今の計画の承認）"""
        created = created or (NOW - datetime.timedelta(seconds=30))
        approval = {"schema": "bb.approval/1", "run_id": run_id, "plan_hash": plan_hash or plan["plan_hash"],
                    "question_hash": "b" * 64, "choice": "実施する（試験）", "created_at": jsonio.iso_utc(created),
                    "expires_at": jsonio.iso_utc(created + datetime.timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
                    "used_at": None, "permission_mode": "default", "local_declaration": False}
        registry.write_registered(self.deps, self.target_key, self._target_dir_now(), "runs/%s/approval.json" % RUN_ID,
                                  "approval", approval, RUN_ID, data_root=self.data_root, target_realpath=self.target)
        return approval

    def approval_path(self):
        return os.path.join(self._target_dir_now(), "runs", RUN_ID, "approval.json")

    def tmp_path(self, name):
        return os.path.join(paths.tmp_dir(self.deps, RUN_ID), name)

    def read_tmp(self, name):
        return safe_io.read_json(self.tmp_path(name), base=self.home, max_bytes=64 * 1024 * 1024)

    def write_tmp(self, name, obj):
        safe_io.write_json(self.tmp_path(name), obj, self.roots)

    def read_packet(self, packet_id):
        path = os.path.join(paths.packets_dir(self.deps, RUN_ID), packet_id + ".json")
        return safe_io.read_json(path, base=self.home, max_bytes=64 * 1024 * 1024)


def record_ingest(home, packet_id, status="ok", attempt=1, agent="static-reviewer"):
    """B20 の取り込みの記録の写し（ledger/ledger.py が実行記録に書く ledger_ingest の出来事の、B16・B17・B31 が読む欄。
    ok は取り込み済み、invalid は 1 回目の不正〔B17 を待つ〕、blocked は 2 回目の不正〔取り込みの終わり〕）"""
    from runlog import run_log

    ctx = run_log.target_context(home.deps, RUN_ID)
    fields = {"packet_id": packet_id, "agent": agent, "status": status, "coverage": []}
    if status != "ok":
        fields["attempt"] = attempt
    run_log.append_event(home.deps, ctx, "ledger_ingest", fields)


def settle(home, retry=None):
    """B16・B17 の前の取り込みの写し（H-1）: 発行済みで今の試行の結果の取り込みを待つ packet に、B20 の取り込みの記録を足す。
    retry を渡すと、その packet だけを不正（invalid。B20 の next が B17 の形）にし、ほかには足さない。retry が無ければ、待っている
    packet すべてを取り込み済み（ok）にする。発行の順と予算を見る試験が、B20 を通さずに B16・B17 を続けて呼ぶために使う"""
    from inventory import work

    doc = safe_io.read_json(home.tmp_path(work.WORK_FILE), base=home.home, max_bytes=64 * 1024 * 1024, missing_ok=True)
    if not isinstance(doc, dict) or not any(packet.get("status") in work.ISSUED for packet in doc.get("packets") or []):
        return []
    done = []
    for item in work.outstanding(doc, work.run_events(home.deps, RUN_ID)):
        if item["stage"] != "ingest" or (retry is not None and item["id"] != retry):
            continue
        record_ingest(home, item["id"], "invalid" if retry is not None else "ok", item["attempt"], item["agent"] or "static-reviewer")
        done.append(item["id"])
    return done
