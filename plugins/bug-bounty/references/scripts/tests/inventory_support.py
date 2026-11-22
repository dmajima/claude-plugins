"""inventory の試験（test_inventory_*.py）の共通の部品。対象は一時フォルダに作り、実際の対象に触れない。

- 表の本文の展開: 隠し文字と秘密の形の値は表に書かず、試験の中で組み立てる（{U+202E} は文字、{AWS_KEY} などは秘密の形）
- TempHome: 一時のホーム側の基点・対象・データ面の基点・state.json・登録簿・計画（plan.json）を作る
- 封筒の取り出し（main の標準出力の 1 行）・リンクの作成（作れなければ None）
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

from core import jsonio, paths, registry, safe_io, window  # noqa: E402
from core import deps as deps_mod  # noqa: E402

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

    def write_state(self, areas=None, session_id=None):
        state = window.new_state(RUN_ID, "audit")
        state["target_realpath"] = safe_io.to_slash(self.target_real)
        state["target_key"] = self.target_key
        state["data_root"] = safe_io.to_slash(self.data_root)
        state["data_root_kind"] = "home"
        state["attended"] = {"value": "interactive", "reason": "試験"}
        state["session_id"] = session_id
        if areas is not None:
            state["args"] = {"areas": list(areas)}
        window.save_state(self.deps, RUN_ID, state)
        return state

    def register_plan(self, areas=("static", "config", "deps"), query=False, inventory_sha256=None, plan_hash=None):
        registry.ensure_target(self.deps, self.target_key, self.target, "self", None, self.data_root, "home",
                               self.target_dir)
        plan = {"schema": "bb.plan/1", "run_id": RUN_ID, "mode": "audit", "target_key": self.target_key,
                "created_at": jsonio.iso_utc(NOW), "areas": list(areas), "inventory_sha256": inventory_sha256,
                "intel": {"query": query, "destinations": [], "public_count": 0, "excluded_count": 0,
                          "list_sha256": None},
                "dynamic": None, "variants": [], "limits": {}, "body": [], "plan_hash": plan_hash or "a" * 64}
        registry.write_registered(self.deps, self.target_key, self.target_dir, "runs/%s/plan.json" % RUN_ID, "plan",
                                  plan, RUN_ID, data_root=self.data_root, target_realpath=self.target)
        return plan

    def tmp_path(self, name):
        return os.path.join(paths.tmp_dir(self.deps, RUN_ID), name)

    def read_tmp(self, name):
        return safe_io.read_json(self.tmp_path(name), base=self.home, max_bytes=64 * 1024 * 1024)

    def write_tmp(self, name, obj):
        safe_io.write_json(self.tmp_path(name), obj, self.roots)

    def read_packet(self, packet_id):
        path = os.path.join(paths.packets_dir(self.deps, RUN_ID), packet_id + ".json")
        return safe_io.read_json(path, base=self.home, max_bytes=64 * 1024 * 1024)
