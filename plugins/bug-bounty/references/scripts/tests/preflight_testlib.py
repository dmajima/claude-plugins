# preflight の試験（test_preflight_*.py）の共通の部品（T1-07）
# - 一時フォルダの中に、ホーム側の基点・作業フォルダ・対象・作業領域を作る（利用者のホームと設定に触れない）
# - git と claude --version は偽物を注入する（本物の git をリポジトリの中で起動しない。claude を起動しない）
# - 保存先の解決が一時フォルダの外のリポジトリを拾わないよう、run_envelope に boundary を渡す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import os
import shutil
import stat
import tempfile
from datetime import datetime, timedelta, timezone

SCRIPTS = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if SCRIPTS not in sys.path:
    sys.path[:0] = [SCRIPTS]

from core import jsonio, paths, registry, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from tree import git_ro  # noqa: E402

TABLES = os.path.join(SCRIPTS, "tests", "tables")
RUN = "r20261123T030000Z-0a1b2c3d"
SID = "sess-t107"
NOW = datetime(2026, 11, 23, 3, 0, 0, tzinfo=timezone.utc)
VERSION_OUTPUT = "2.1.317 (Claude Code)\n"


def load_table(name):
    with open(os.path.join(TABLES, name), "r", encoding="utf-8") as handle:
        table = json.load(handle)
    if table.get("batch", "first") != "first":
        return []
    return table["rows"]


def write(path, data):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(path, "wb") as handle:
        handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def dir_link(source, link):
    """フォルダのリンクを作る（Windows は junction、POSIX は symlink）。作れなければ False"""
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(source, link)
        else:
            os.symlink(source, link, target_is_directory=True)
    except (OSError, ImportError, AttributeError):
        return False
    return True


def build_tree(root, spec):
    """spec: {"files": {相対パス: 文字列}, "bytes": {相対パス: 16 進}, "dirs": [相対パス], "links": [{"link", "to"}]}"""
    for rel in spec.get("dirs", []):
        os.makedirs(os.path.join(root, *rel.split("/")), exist_ok=True)
    for rel, text in sorted(spec.get("files", {}).items()):
        write(os.path.join(root, *rel.split("/")), text)
    for rel, hexdata in sorted(spec.get("bytes", {}).items()):
        write(os.path.join(root, *rel.split("/")), bytes.fromhex(hexdata))
    made = True
    for link in spec.get("links", []):
        source = os.path.join(root, *link["to"].split("/"))
        os.makedirs(source, exist_ok=True)
        dest = os.path.join(root, *link["link"].split("/"))
        parent = os.path.dirname(dest)
        if not os.path.isdir(parent):
            os.makedirs(parent)
        made = dir_link(source, dest) and made
    return made


def snapshot(root):
    """対象の木の独立した記録（フォルダ・ファイルの大きさと mtime と内容のハッシュ・リンク）。読み取りだけ"""
    found = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in list(dirnames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace("\\", "/")
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode) or (getattr(st, "st_file_attributes", 0) or 0) & 0x400:
                found[rel] = ("l",)
                dirnames.remove(name)
            else:
                found[rel] = ("d", st.st_mtime_ns)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            st = os.lstat(full)
            with open(full, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            found[os.path.relpath(full, root).replace("\\", "/")] = ("f", st.st_size, st.st_mtime_ns, digest)
    return found


class FakeGit(object):
    """Deps.git の偽物。check-ignore と config --get remote.origin.url の結果を決めて返し、呼び出しを数える（本物の git を起動しない）。
    remote は None（設定なし。終了コード 1）か値。remote_fail は git の失敗（kind は git_ro の種類か None で、None は終了 128）"""

    def __init__(self, excluded=False, remote=None):
        self.excluded = excluded
        self.remote = remote
        self.remote_fail = False
        self.remote_kind = None
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((list(argv), cwd))
        if "check-ignore" in argv:
            if self.excluded:
                return git_ro.RawResult(0, ".gitignore:1:.claude/.local/\t.claude/.local/plugins/bug-bounty/.bb-probe\n", "", None)
            return git_ro.RawResult(1, "", "", None)
        if "ls-files" in argv:
            return git_ro.RawResult(0, "", "", None)
        if "config" in argv and "remote.origin.url" in argv:
            if self.remote_fail:
                return git_ro.RawResult(None if self.remote_kind else 128, "", "fatal: bad config", self.remote_kind)
            if self.remote is None:
                return git_ro.RawResult(1, "", "", None)
            return git_ro.RawResult(0, self.remote + "\n", "", None)
        return git_ro.RawResult(128, "", "fatal: not a git repository", None)

    def remote_calls(self):
        return [cwd for argv, cwd in self.calls if "config" in argv and "remote.origin.url" in argv]


class Sandbox(object):
    """一時フォルダ。home はホーム、base はホーム側の基点、target は対象、ws は作業領域（cwd の既定）"""

    def __init__(self, prefix="bb-t107-"):
        self.root = safe_io.realpath(tempfile.mkdtemp(prefix=prefix))
        self.home = os.path.join(self.root, "home")
        self.base = os.path.join(self.home, ".claude", ".local", "plugins", "bug-bounty")
        self.target = os.path.join(self.root, "proj", "app")
        self.ws = os.path.join(self.root, "ws")
        for path in (self.home, self.target, self.ws):
            os.makedirs(path)
        self.git = FakeGit()
        self.version_output = VERSION_OUTPUT
        self.env = {"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_ENTRYPOINT": "cli", "PATH": ""}
        self.now = NOW

    def close(self):
        def retry(func, target, exc_info):
            try:
                os.chmod(target, stat.S_IWRITE)
                func(target)
            except OSError:
                pass

        if sys.version_info >= (3, 12):
            shutil.rmtree(self.root, onexc=retry)
        else:
            shutil.rmtree(self.root, onerror=retry)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def deps(self, **overrides):
        values = {
            "now": lambda: self.now,
            "local_tz": timezone.utc,
            "monotonic": lambda: 0.0,
            "sleep": lambda seconds: None,
            "token_hex": lambda n: "ab" * n,
            "home_base": self.base,
            "env": dict(self.env),
            "git": self.git,
            "client_version": lambda: self.version_output,
        }
        values.update(overrides)
        return Deps(**values)

    def roots(self):
        return paths.roots(self.deps())

    # ---- 実行の作業フォルダ ----

    def venv_record(self, base_prefix=None, base_executable=None):
        deps = self.deps()
        venv = paths.venv_dir(deps, RUN)
        cfg = os.path.join(venv, "pyvenv.cfg")
        python = os.path.join(venv, "Scripts", "python.exe")
        return {
            "schema": "bb.venv/1",
            "run_id": RUN,
            "python": safe_io.to_slash(python),
            "python_realpath": safe_io.to_slash(python),
            "pyvenv_cfg": safe_io.to_slash(cfg),
            "pyvenv_cfg_sha256": "0" * 64,
            "base_executable": safe_io.to_slash(base_executable) if base_executable else None,
            "base_prefix": safe_io.to_slash(base_prefix or self.path("pybase")),
            "python_version": "3.9.0",
            "created_at": jsonio.iso_utc(self.now),
        }

    def make_run(self, mode="audit", target=None, args=None, attended=None, hook="confirmed", venv=None):
        deps = self.deps()
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.work_dir(deps, RUN), roots)
        for folder in (paths.inbox_dir(deps, RUN), paths.workspace_dir(deps, RUN), paths.packets_dir(deps, RUN), paths.tmp_dir(deps, RUN)):
            safe_io.ensure_dir(folder, roots)
        safe_io.write_json(paths.venv_json_path(deps, RUN), venv or self.venv_record(), roots)
        state = window.new_state(RUN, mode)
        target_value = self.target if target is None else target
        state["target_realpath"] = safe_io.to_slash(target_value) if target_value else None
        state["args"] = args if args is not None else {}
        state["attended"] = attended
        if hook is not None:
            state["hook"] = {"status": hook, "detail": None if hook == "confirmed" else "no_record", "at": jsonio.iso_utc(self.now)}
        window.save_state(deps, RUN, state)
        return state

    def set_state(self, **fields):
        return window.update_state(self.deps(), RUN, **fields)

    def open_window(self, permission_mode="default", sid=SID):
        deps = self.deps()
        work = {
            "root": safe_io.to_slash(paths.work_dir(deps, RUN)),
            "inbox": safe_io.to_slash(paths.inbox_dir(deps, RUN)),
            "workspace": safe_io.to_slash(paths.workspace_dir(deps, RUN)),
        }
        capability = {"deny_effective": True, "permission_mode": permission_mode, "agent_context": "main", "canary_at": jsonio.iso_utc(self.now)}
        entry = "C:/plugins/bug-bounty/references/scripts/entry/bb.sh"
        win = window.create_window(deps, sid, RUN, "audit", self.venv_record(), entry, work, capability)
        state = window.load_state(deps, RUN)
        state["session_id"] = sid
        window.save_state(deps, RUN, state)
        return win

    # ---- 登録簿と scope・承諾 ----

    def register(self, asset="self", confirmed=True, config_baseline=None, customer=None, data_root=None, kind="home", extra_scope=None, remote=None):
        deps = self.deps()
        target = safe_io.realpath(self.target)
        key = paths.target_key(target)
        root = data_root or paths.home_base(deps)
        target_dir = paths.target_dir(root, target, key, customer)
        registry.ensure_target(deps, key, target, asset, None, root, kind, target_dir)
        scope = {
            "schema": "bb.scope/1",
            "target": {"realpath": safe_io.to_slash(target), "key": key, "display_name": "app", "remote": remote},
            "asset_class": asset,
            "customer": None if customer is None else {"key": paths.customer_key(customer), "name": customer, "consent_ref": "consent.json"},
            "areas_default": ["static", "deps", "config"],
            "environments": [],
            "production_hosts": [],
            "network": {"proxy": None, "tls_verify": True, "ca_file": None},
            "intel_preapproval": None,
            "config_baseline": config_baseline,
            "retention": {"evidence_days": 90, "records_days": 365, "basis": "default"},
            "confirmed": {"run_id": RUN, "at": jsonio.iso_utc(self.now - timedelta(days=1)), "approval_ref": "runs/%s/approval.json" % RUN} if confirmed else None,
            "created_at": jsonio.iso_utc(self.now - timedelta(days=1)),
            "updated_at": jsonio.iso_utc(self.now - timedelta(days=1)),
        }
        scope.update(extra_scope or {})
        registry.write_registered(deps, key, target_dir, "scope.json", "scope", scope, RUN, data_root=root, target_realpath=target)
        return key, target_dir

    def consent(self, key, target_dir, **overrides):
        record = {
            "schema": "bb.consent/1",
            "asset_class": "customer",
            "customer": {"name": "Acme", "key": paths.customer_key("Acme")},
            "document_ref": "CONTRACT-2026-001",
            "basis_ref": "CONTRACT-2026-001",
            "approver_role": "access_admin",
            "period": {"start": "2026-11-01", "end": "2026-12-31", "hours": None},
            "allowed_phases": ["static", "deps", "config"],
            "allowed_actions": [],
            "scope_coverage": "full",
            "contract": {
                "diagnosis_allowed": {"answer": "yes", "date": "2026-11-01", "ref": "CONTRACT-2026-001"},
                "ai_processing_allowed": {"answer": "yes", "date": "2026-11-01", "ref": "CONTRACT-2026-001"},
                "personal_data": {"answer": "not_applicable", "date": "2026-11-01", "ref": None},
                "return_deletion": {"answer": "yes", "date": "2026-11-01", "ref": None},
            },
            "verified_by_role": "pm",
            "verified_at": jsonio.iso_utc(self.now - timedelta(days=2)),
            "approver_authority_confirmed": True,
            "input_sha256": "1" * 64,
            "run_id": RUN,
            "created_at": jsonio.iso_utc(self.now - timedelta(days=2)),
        }
        record.update(overrides)
        deps = self.deps()
        registry.write_registered(deps, key, target_dir, "consent.json", "consent", record, RUN, target_realpath=safe_io.realpath(self.target))
        return record
