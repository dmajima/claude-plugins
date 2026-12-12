# パスの欄の文字列の検査の試験（LD-88。hooks/guard.py の network_spelling・path_fields_ok・write_allowed と guard.sh の高速経路）
# - L1 の表（tables/ld88_network_paths.json）: realpath・lstat・stat・open などを、表の綴りで呼ばれたら失敗する偽物に
#   差し替えて decide_window を回し、UNC・\\?\UNC\・\\.\pipe\・//host・混在の綴りが、ファイルシステムに触れずに止まる
# - 直接の関数（write_allowed・path_fields_ok）は、どの呼び出しでも失敗する偽物の下で、ネットワークの綴りを止める
# - guard.sh の高速経路の検査（guard_fast_ok）と python の段の突き合わせ: bash の段が通す入力は python の段も通す
# - Windows でない OS の規則（LD-98 の補い・LD-100 の (1)・LD-103）は、netspell.WINDOWS と bash の OSTYPE を差し替えて、どの OS の
#   上でも回す（/net の先頭の綴り・. と .. を解いた綴り・フックの入力の cwd と結んだ相対の綴り・cwd が分からないときの相対の綴り）
# 名前解決・ネットワークは使わない（偽物が呼ばれた時点で失敗にする。ホスト名は予約のドメインだけ）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import builtins
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy, jsonio, netspell, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
ROOT = "C:/plug"
ENTRY = ROOT + "/references/scripts/entry/bb.sh"
GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")

# ファイルシステムに触れる関数（os.path の述語は Windows では stat を通らない高速の実装があるので、述語も差し替える）
FS_TARGETS = (
    ("os.path", "realpath"),
    ("os", "lstat"),
    ("os", "stat"),
    ("os", "open"),
    ("os", "listdir"),
    ("os", "scandir"),
    ("os", "readlink"),
    ("os.path", "exists"),
    ("os.path", "lexists"),
    ("os.path", "isdir"),
    ("os.path", "isfile"),
    ("os.path", "islink"),
    ("builtins", "open"),
    ("io", "open"),
)
_MODULES = {"os": os, "os.path": os.path, "builtins": builtins, "io": io}


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


def _fold(text):
    return text.replace("\\", "/").lower()


class Touched(AssertionError):
    """偽物が呼ばれた（ファイルシステムに触れた）"""


@contextlib.contextmanager
def forbid_fs(prefix=None):
    """FS_TARGETS を差し替える。prefix が None ならどの呼び出しでも失敗、文字列なら第 1 引数がその綴りで始まるときだけ失敗
    （/ と \\ と大文字小文字を区別しない）。呼ばれた記録（関数名と引数）を返す"""
    calls = []
    originals = {}

    def make(module_name, name, original):
        def fake(*args, **kwargs):
            target = args[0] if args else kwargs.get("path", kwargs.get("file"))
            try:
                text = os.fspath(target) if not isinstance(target, int) else None
            except TypeError:
                text = None
            if isinstance(text, bytes):
                text = text.decode("utf-8", "replace")
            if prefix is None or (isinstance(text, str) and _fold(text).startswith(_fold(prefix))):
                calls.append((module_name + "." + name, text))
                raise Touched("%s.%s(%r)" % (module_name, name, text))
            return original(*args, **kwargs)
        return fake

    patches = []
    for module_name, name in FS_TARGETS:
        module = _MODULES[module_name]
        original = getattr(module, name)
        originals[(module_name, name)] = original
        patches.append(mock.patch.object(module, name, make(module_name, name, original)))
    with contextlib.ExitStack() as stack:
        for patch in patches:
            stack.enter_context(patch)
        yield calls


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class PathBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-paths-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.inbox = paths.inbox_dir(self.deps, RUN)
        self.workspace = paths.workspace_dir(self.deps, RUN)
        for folder in (self.inbox, self.workspace):
            safe_io.ensure_dir(folder, self.roots)
        self.allow = guard.load_allowlist()
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, RUN)),
            "inbox": safe_io.to_slash(self.inbox),
            "workspace": safe_io.to_slash(self.workspace),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        self.win = window.create_window(self.deps, SID, RUN, "retest", venv, ENTRY, work, capability)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fill(self, value):
        if isinstance(value, str):
            return value.replace("@INBOX@", safe_io.to_slash(self.inbox))
        return value

    def tool_input(self, tool, field, value):
        data = {}
        if tool == "Write":
            data["content"] = "c"
        elif tool == "Grep":
            data["pattern"] = "x"
        elif tool == "Glob" and field == "path":
            data["pattern"] = "*"
        if value is not None:
            data[field] = value
        return data

    def raw(self, tool, tool_input):
        # cwd は / で始まる絶対パス（LD-103・LD-104: Windows でない OS では、相対のパスの欄をこの cwd と結んで判定する。Windows の
        # 規則では cwd を見ない）
        data = {
            "session_id": SID,
            "transcript_path": "t.jsonl",
            "cwd": "/srv/somewhere",
            "permission_mode": "default",
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": tool_input,
            "tool_use_id": "toolu_01",
        }
        return json.dumps(data, ensure_ascii=False).encode("utf-8")


class NetworkPathTable(PathBase):
    def test_ld88_rows(self):
        table = load_table("ld88_network_paths.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                spec = row["input"]
                value = self.fill(spec["value"])
                forbid = self.fill(spec.get("forbid", value))
                raw = self.raw(spec["tool"], self.tool_input(spec["tool"], spec["field"], value))
                with forbid_fs(forbid) as calls:
                    decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                self.assertEqual(calls, [])
                self.assertEqual((decision.exit_code, decision.code), (row["expect"]["exit"], row["expect"]["code"]))
                if decision.exit_code == 2:
                    self.assertEqual(len(decision.lines), 2)
                    self.assertNotIn("window close", "\n".join(decision.lines))

    def test_fake_is_effective(self):
        # 偽物が本当に差し替わっていること（差し替えが効かなければ上の表は何も確かめない）
        unc = "\\\\attacker.example\\s\\x"
        for module_name, name in FS_TARGETS:
            with self.subTest(target=module_name + "." + name):
                with forbid_fs(unc) as calls:
                    with self.assertRaises(Touched):
                        getattr(_MODULES[module_name], name)(unc)
                self.assertEqual(len(calls), 1)


class DirectFunctions(PathBase):
    NETWORK = (
        "\\\\attacker.example\\s\\x",
        "\\\\?\\UNC\\attacker.example\\s\\x",
        "\\\\.\\pipe\\x",
        "//attacker.example/s/x",
        "\\/attacker.example/s/x",
        "/\\attacker.example\\s\\x",
        "\\\\",
        "//",
        # LD-88 の補い: NT の名前空間の接頭辞（区切り・? 2 つ・区切り。混在を含む）
        "\\??\\UNC\\attacker.example\\s\\x",
        "/??/UNC/attacker.example/s/x",
        "\\??/C:/x",
        "/??\\C:\\x",
    )
    # NT の名前空間の接頭辞に似ているが当たらない綴り（? が 1 つ・区切りが続かない・先頭が区切りでない）
    NOT_NT = ("/?/x", "\\?\\x", "/??x", "??/x", "/?x/a.txt", "C:\\??\\x")
    # LD-98 の (1): JS の trim で除かれる文字（先頭の空白・全角空白・BOM・タブ）を前に置いたネットワークの綴り
    TRIM_PREFIXES = (" ", "\u3000", "\ufeff", "\t")
    TRIMMED = tuple(prefix + value for prefix in TRIM_PREFIXES
                    for value in ("//attacker.example/s/x", "\\\\attacker.example\\s\\x", "\\??\\UNC\\attacker.example\\s\\x", "  \t/??/C:/x"))

    def test_trimmed_head(self):
        with forbid_fs(None) as calls:
            for value in self.TRIMMED:
                with self.subTest(value=value):
                    self.assertTrue(guard.network_spelling(guard.js_trim(value)))
                    for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                        self.assertFalse(guard.path_fields_ok(tool, {field: value}))
                    self.assertFalse(guard.write_allowed(value + "/args.txt", self.win, self.deps, self.allow))
            # 末尾・途中にあるだけ、または除いた後がふつうのパスなら止めない
            for value in ("C:/x ", "C:/x\u3000", " C:/x", "\u3000a.txt", "\ufeffC:/x", "\tC:/x", "C:/a b/c.txt", " /home/x"):
                with self.subTest(value=value):
                    self.assertTrue(guard.path_fields_ok("Read", {"file_path": value}))
        self.assertEqual(calls, [])

    def test_trimmed_head_in_window_and_seal(self):
        # LD-98 の (1): Read の file_path の先頭の空白・全角空白・BOM・タブの 4 通りは、診断区間の中では deny.network_path、
        # 封印のモードでは deny.sealed（どちらもファイルシステムに触れない）
        for mode in ("window", "sealed"):
            if mode == "sealed":
                window.create_seal(self.deps, SID, RUN)
                window.close_window(self.deps, SID)
            for prefix in self.TRIM_PREFIXES:
                value = prefix + "\\\\attacker.example\\s\\x"
                with self.subTest(mode=mode, prefix=repr(prefix)):
                    raw = self.raw("Read", self.tool_input("Read", "file_path", value))
                    with forbid_fs(value) as calls:
                        decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                    self.assertEqual(calls, [])
                    self.assertEqual((decision.exit_code, decision.code), (2, "deny.network_path" if mode == "window" else "deny.sealed"))

    # LD-98 の補い: Windows でない OS で /net で始まる自動マウントの場所（core/netspell.path_network と同じ規則。大文字小文字を
    # 区別しない。trim の後の値で判定する）と、当たらない綴り
    AUTOMOUNT = ("/net/attacker.example/s/x", "/NET/attacker.example", "/net", "/Net/attacker.example/", " /net/attacker.example",
                 chr(0x3000) + "/net/attacker.example")
    NOT_AUTOMOUNT = ("/network/x", "/nets", "/home/net/x", "net/x", "src/net/*.py", "C:/net/x")
    # LD-100 の (1): . と .. を字句どおりに解くと /net に届く綴り（解く途中で /net を通って戻るもの・trim の前の空白つきを含む）と、
    # 解いても /net に届かない綴り（python の段が通す）
    DOTTED_AUTOMOUNT = ("/./net/attacker.example/s", "/usr/../net/attacker.example", "/../net/attacker.example",
                        "/tmp/../net/attacker.example/../../tmp", "/x/../NET/attacker.example/..", " /./net/attacker.example",
                        "/./net")
    DOTTED_LOCAL = ("/usr/./lib/x", "/x/..", "/x/.", "/net2/../x", "/a/b/../c", "src/../x", "./a.txt")

    def test_automount_on_other_os(self):
        with forbid_fs(None) as calls:
            with mock.patch.object(netspell, "WINDOWS", False):
                for value in self.AUTOMOUNT:
                    with self.subTest(value=value):
                        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                            self.assertFalse(guard.path_fields_ok(tool, {field: value}))
                        self.assertFalse(guard.write_allowed(value + "/args.txt", self.win, self.deps, self.allow))
                for value in self.NOT_AUTOMOUNT:
                    with self.subTest(value=value):
                        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                            self.assertTrue(guard.path_fields_ok(tool, {field: value}))
            # Windows では /net はドライブの根の下のフォルダの綴りで、ネットワークの場所ではない
            with mock.patch.object(netspell, "WINDOWS", True):
                for value in self.AUTOMOUNT:
                    with self.subTest(windows=value):
                        self.assertTrue(guard.path_fields_ok("Read", {"file_path": value}))
        self.assertEqual(calls, [])

    def test_automount_in_window_and_seal(self):
        # Windows でない OS では、診断区間の中は deny.network_path、封印のモードは deny.sealed（ファイルシステムに触れない）
        with mock.patch.object(netspell, "WINDOWS", False):
            for mode in ("window", "sealed"):
                if mode == "sealed":
                    window.create_seal(self.deps, SID, RUN)
                    window.close_window(self.deps, SID)
                for tool, field in (("Read", "file_path"), ("Glob", "path")):
                    with self.subTest(mode=mode, tool=tool):
                        value = "/net/attacker.example/s"
                        raw = self.raw(tool, self.tool_input(tool, field, value))
                        with forbid_fs(value) as calls:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                        self.assertEqual(calls, [])
                        self.assertEqual((decision.exit_code, decision.code), (2, "deny.network_path" if mode == "window" else "deny.sealed"))

    def test_dotted_automount_on_other_os(self):
        # LD-100 の (1): Windows でない OS では、. と .. を字句どおりに解いた綴りでも /net を止める（元の綴りの先頭と両方）。
        # 解いても /net に届かない綴りは止めない（相対の値は、作業ディレクトリが分かるとき。LD-103 の (1)）。Windows では /net を見ない
        with forbid_fs(None) as calls:
            with mock.patch.object(netspell, "WINDOWS", False):
                for value in self.DOTTED_AUTOMOUNT:
                    with self.subTest(value=value):
                        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                            self.assertFalse(guard.path_fields_ok(tool, {field: value}))
                            self.assertFalse(guard.path_fields_ok(tool, {field: value}, self.CWD_DEEP))
                        self.assertFalse(guard.write_allowed(value + "/args.txt", self.win, self.deps, self.allow))
                for value in self.DOTTED_LOCAL:
                    with self.subTest(value=value):
                        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                            self.assertTrue(guard.path_fields_ok(tool, {field: value}, self.CWD_DEEP))
            with mock.patch.object(netspell, "WINDOWS", True):
                for value in self.DOTTED_AUTOMOUNT:
                    with self.subTest(windows=value):
                        self.assertTrue(guard.path_fields_ok("Read", {"file_path": value}))
        self.assertEqual(calls, [])

    # LD-103 の (1): Windows でない OS では、フックの入力の cwd が / で始まる絶対パスなら、相対の値を cwd と結んで解いても /net を
    # 判定する。cwd が無い・絶対でないときは、. と .. の部分を含む相対の値を止める（止める側）。(cwd, 値, 通すか)
    CWD_SHALLOW = "/a/b"
    CWD_DEEP = "/a/b/c/d/e"
    UP = "../"
    NET = "net/attacker.example"
    CWD_ROWS = (
        (CWD_SHALLOW, UP * 2 + NET, False),
        (CWD_SHALLOW, UP * 2 + NET + "/s/*.py", False),
        (CWD_SHALLOW, UP * 9 + NET, False),
        (CWD_SHALLOW, UP * 2 + NET + "/" + UP * 2 + "tmp", False),
        (CWD_DEEP, UP * 2 + NET, True),
        (CWD_DEEP, UP * 2 + "src", True),
        (CWD_DEEP, "./" + UP + "x", True),
        ("/", NET, False),
        ("/", "./" + NET, False),
        ("/srv/p", "src/x", True),
        ("/srv/p", "./src/x", True),
        ("/srv/p", "src/../x", True),
        ("/srv/p", "**/*.py", True),
        ("/srv/p", "..", True),
        # 作業ディレクトリが /net の下なら、相対の値はすべて止める（止める側）
        ("/net/fs/p", "src", False),
        # cwd が無い・絶対でない（相対・ドライブ文字の綴り・空）: . と .. の部分を含む相対の値を止める
        (None, UP + "src", False),
        (None, "./a.txt", False),
        (None, "src/../x", False),
        (None, "src/.", False),
        (None, ".", False),
        (None, "..", False),
        (None, "src/x", True),
        (None, "**/*.py", True),
        (None, ".hidden/x", True),
        (None, "..x/y", True),
        (None, "x/...", True),
        ("x", UP + "src", False),
        ("C" + ":/x", UP + "src", False),
        ("", UP + "src", False),
        (7, UP + "src", False),
    )

    def test_relative_values_joined_with_cwd(self):
        fields = (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern"))
        with forbid_fs(None) as calls:
            with mock.patch.object(netspell, "WINDOWS", False):
                for cwd, value, allowed in self.CWD_ROWS:
                    for tool, field in fields:
                        with self.subTest(cwd=cwd, value=value, tool=tool, field=field):
                            self.assertIs(guard.path_fields_ok(tool, {field: value}, cwd), allowed)
                            # trim の前の空白つきでも同じ
                            self.assertIs(guard.path_fields_ok(tool, {field: " " + value}, cwd), allowed)
            # Windows では作業ディレクトリと結ばず、. と .. を含む相対の値も止めない（/net を見ない）
            with mock.patch.object(netspell, "WINDOWS", True):
                for cwd, value, _allowed in self.CWD_ROWS:
                    for tool, field in fields:
                        with self.subTest(windows=True, cwd=cwd, value=value, tool=tool):
                            self.assertTrue(guard.path_fields_ok(tool, {field: value}, cwd))
        self.assertEqual(calls, [])

    # LD-104: Glob の path と pattern の組み合わせ。(cwd, path, pattern, Windows でない OS で通すか, Windows で通すか)
    GLOB_ROWS = (
        # (1) Windows でない OS では、pattern を path を基点にしても解いて /net を判定する
        (CWD_DEEP, "/", NET + "/*", False, True),
        (CWD_DEEP, "/a", UP + "net/x/*", False, True),
        (CWD_DEEP, "/a/b", UP * 2 + NET + "/s/*", False, True),
        (CWD_DEEP, "/A/B", UP * 2 + "NET/attacker.example", False, True),
        (CWD_DEEP, "/a", UP + "net/x/" + UP * 2 + "tmp/*", False, True),
        (CWD_DEEP, "/a/b", "**/*.py", True, True),
        (CWD_DEEP, "/a/b/c/d", UP * 2 + "src/*.py", True, True),
        (CWD_DEEP, "/srv/net", "x/*", True, True),
        (CWD_DEEP, "/a", "/x/*", True, True),
        # path が相対なら cwd と結んだものを基点にする
        (CWD_SHALLOW, UP * 2, NET + "/*", False, True),
        (CWD_SHALLOW, "..", NET + "/*", True, True),
        (CWD_DEEP, "src", "*.py", True, True),
        ("/", "x", UP + NET, False, True),
        # path が相対で cwd も使えない（無い・相対・ドライブ文字の綴り）なら止める
        (None, "src", "*.py", False, True),
        ("x", "src", "*.py", False, True),
        ("C" + ":/x", "src", "*.py", False, True),
        # path が絶対なら cwd は要らない
        (None, "/a/b", "**/*.py", True, True),
        (None, "/", NET + "/*", False, True),
        # path が空は path が無いときと同じ（pattern は cwd を基点に見る。LD-103）
        ("/", "", NET + "/*", False, True),
        (CWD_DEEP, "", "*.py", True, True),
        # (2) path の末尾と pattern の先頭がどちらも区切り（/ と \ の組み合わせ・trim の後の形）はどの OS でも止める
        (CWD_DEEP, "/a/", "/x/*", False, False),
        (CWD_DEEP, "/a/", chr(92) + "x", False, False),
        (CWD_DEEP, "/a" + chr(92), "/x", False, False),
        (CWD_DEEP, chr(92), chr(92) + "attacker.example" + chr(92) + "s", False, False),
        (CWD_DEEP, "/", "/attacker.example/s/*", False, False),
        (CWD_DEEP, "/a/ ", " /x", False, False),
        (CWD_DEEP, "/a/" + chr(0x3000), chr(0xFEFF) + "/x", False, False),
        (CWD_DEEP, "/a/", "x/*", True, True),
        (CWD_DEEP, "/a", "/x", True, True),
    )

    def test_glob_path_and_pattern(self):
        with forbid_fs(None) as calls:
            for windows in (False, True):
                with mock.patch.object(netspell, "WINDOWS", windows):
                    for cwd, path, pattern, elsewhere, on_windows in self.GLOB_ROWS:
                        with self.subTest(windows=windows, cwd=cwd, path=path, pattern=pattern):
                            expected = on_windows if windows else elsewhere
                            self.assertIs(guard.path_fields_ok("Glob", {"path": path, "pattern": pattern}, cwd), expected)
                            self.assertIs(guard.path_fields_ok("Glob", {"pattern": pattern, "path": path}, cwd), expected)
                    # 片方の欄だけ・文字列でない欄は組み合わせを見ない（欄ごとの検査だけ）
                    self.assertTrue(guard.glob_join_ok(None, "/x", self.CWD_DEEP))
                    self.assertTrue(guard.glob_join_ok("/a/", None, self.CWD_DEEP))
                    self.assertTrue(guard.path_fields_ok("Glob", {"path": "/a/"}, self.CWD_DEEP))
        self.assertEqual(calls, [])

    # LD-105: Glob の pattern の展開と、path と pattern をつないだ綴り。(cwd, path, pattern, Windows でない OS で通すか, Windows で通すか)
    BS = chr(92)
    GLOB_EXPANSION_ROWS = (
        # (1) Windows でない OS: 基点と結んで字句どおりに解き、根の直下で引く部分にワイルドカード・波括弧・逃がしがあれば止める
        (CWD_DEEP, "/", "*/attacker.example/*", False, True),
        (CWD_DEEP, "/", "n?t/attacker.example/*", False, True),
        (CWD_DEEP, "/", "{net,x}/attacker.example/*", False, True),
        (CWD_DEEP, "/", "[n]et/attacker.example/*", False, True),
        (CWD_DEEP, "/", "ne[t]/attacker.example", False, True),
        (CWD_DEEP, "/", "**/*.py", False, True),
        (CWD_DEEP, "/a", "../*/attacker.example", False, True),
        (CWD_SHALLOW, "../..", "*/x", False, True),
        (CWD_DEEP, "/", "tmp/*.log", True, True),
        # LD-105 の (3): 根の直下の extglob の括弧（@(…)・+(…)・!(…)・*(…)・?(…)）
        (CWD_DEEP, "/", "@(net)/attacker.example/*", False, True),
        (CWD_DEEP, "/", "+(net)/attacker.example/*", False, True),
        (CWD_DEEP, "/", "!(x)/attacker.example/*", False, True),
        (CWD_DEEP, "/", "*(net)/attacker.example", False, True),
        (CWD_DEEP, "/", "?(net)/attacker.example", False, True),
        (CWD_DEEP, "/a", "../@(net)/attacker.example", False, True),
        (None, "", "/@(net)/attacker.example", False, True),
        (None, "", "/+(net)/attacker.example", False, True),
        (CWD_DEEP, "/a/b", "src/@(a|b)/*.py", True, True),
        (CWD_DEEP, "/a/b", "+(x)/*.py", True, True),
        (CWD_DEEP, "", "src/!(test)/*.py", True, True),
        # 逃がしは Windows では区切りなので、/ の後の \ は区切り 2 つの形（どの OS でも止まる）
        (CWD_DEEP, "/", BS + "net/attacker.example/*", False, False),
        # path の無い Glob の、/ で始まる pattern
        (None, "", "/*/attacker.example/*", False, True),
        (None, "", "/{net,x}/attacker.example", False, True),
        (None, "", "/n?t/attacker.example", False, True),
        (None, "", "/tmp/*.log", True, True),
        # 深い基点の下のワイルドカード・波括弧は通る
        (CWD_DEEP, "/a/b", "**/*.py", True, True),
        (CWD_DEEP, "/a/b", "**/*.{js,ts}", True, True),
        (CWD_DEEP, "/a/b", "{src,lib}/**/*.py", True, True),
        (CWD_DEEP, "/a/b", "{src/a,lib/b}/*.py", True, True),
        (CWD_DEEP, "", "**/*.{js,ts}", True, True),
        # 補い: 波括弧の選択肢が .. を含むか / で始まる・入れ子が深すぎる・逃がしを外すと上がる
        (CWD_DEEP, "/a", "{..,x}/net/attacker.example/*", False, True),
        (CWD_DEEP, "/a/b/c", "x/{y/../../..,z}/q", False, True),
        (CWD_DEEP, "/a/b", "{/net/attacker.example,x}/*", False, True),
        (CWD_DEEP, "/a/b", "{" * 17 + "x" + "}" * 17, False, True),
        (CWD_DEEP, "/a", BS + "." + BS + "./net/attacker.example", False, True),
        (CWD_DEEP, "/a/b", "{1..3}/*.py", True, True),
        (CWD_DEEP, "/a/b", "{x,y", True, True),
        # (2) どの OS でも: つないだ綴り（どちらにも区切りが無ければ / を挟む）が NT の名前空間の接頭辞の形
        (CWD_DEEP, BS, "??" + BS + "UNC" + BS + "attacker.example" + BS + "s" + BS + "*", False, False),
        (CWD_DEEP, "/", "??/UNC/attacker.example/s/*", False, False),
        (CWD_DEEP, "/a", "??/UNC/attacker.example", False, False),
        (CWD_DEEP, "/a/b", "??x/*.py", True, True),
    )

    def test_glob_expansion_and_joined_spelling(self):
        with forbid_fs(None) as calls:
            for windows in (False, True):
                with mock.patch.object(netspell, "WINDOWS", windows):
                    for cwd, path, pattern, elsewhere, on_windows in self.GLOB_EXPANSION_ROWS:
                        with self.subTest(windows=windows, cwd=cwd, path=path, pattern=pattern):
                            tool_input = {"pattern": pattern} if path == "" and cwd is None else {"path": path, "pattern": pattern}
                            self.assertIs(guard.path_fields_ok("Glob", tool_input, cwd), on_windows if windows else elsewhere)
        self.assertEqual(calls, [])

    # LD-106 の (7): Windows でない OS では、path と pattern をつないだ綴り（path が相対なら cwd と結んだもの）も 1 つの式として、
    # 根の直下の判定（ワイルドカード・波括弧・逃がし・extglob の括弧）・波括弧の選択肢の判定・逃がしを外した判定にかける（path の側の
    # 部分も展開されて根の直下の net に一致し得る）。(cwd, path, pattern, Windows でない OS で通すか, Windows で通すか)
    GLOB_PATH_ROWS = (
        # path の根の直下のワイルドカード・波括弧・逃がし・extglob の括弧
        (CWD_DEEP, "/n?t/attacker.example", "*", False, True),
        (CWD_DEEP, "/{net,x}/attacker.example", "*", False, True),
        (CWD_DEEP, "/[n]et/attacker.example", "*", False, True),
        (CWD_DEEP, "/ne[t]/attacker.example", "*", False, True),
        (CWD_DEEP, "/*/attacker.example", "*.txt", False, True),
        (CWD_DEEP, "/n" + BS + "et/attacker.example", "*", False, True),
        (CWD_DEEP, "/@(net)/attacker.example", "*", False, True),
        (CWD_DEEP, "/+(net)/attacker.example", "*", False, True),
        (CWD_DEEP, "/!(x)/attacker.example", "*", False, True),
        # .. で根に戻った直下・path と pattern の境で根の直下の部分が決まる形・pattern が空（path の式だけ）
        (CWD_DEEP, "/a/../n?t/attacker.example", "*", False, True),
        (CWD_DEEP, "/n?t", "attacker.example/*", False, True),
        (CWD_DEEP, "/n?t/", "attacker.example", False, True),
        (CWD_DEEP, "/n?t/attacker.example", "", False, True),
        # 逃がしを外すと .. で上がって /net に届く path（逃がした . を 2 つ並べた形）
        (CWD_DEEP, "/a/." + BS + "./net/attacker.example", "*", False, True),
        # path の波括弧の選択肢が .. を含む形と、波括弧の組が path と pattern にまたがり、選択肢が .. を含む形
        (CWD_DEEP, "/a/{b,../..}/net/attacker.example", "*", False, True),
        (CWD_DEEP, "/a/{x", "y,../../net}/attacker.example", False, True),
        # 相対の path は cwd と結んでから見る（cwd が / なら path の先頭が根の直下。.. で根まで戻る形）
        ("/", "n?t/attacker.example", "*", False, True),
        ("/", "{net,x}/attacker.example", "*", False, True),
        (CWD_SHALLOW, UP * 2 + "n?t/attacker.example", "*", False, True),
        (CWD_DEEP, "n?t/attacker.example", "*", True, True),
        # 深い path の下のワイルドカード・波括弧・逃がし・extglob の括弧は通る
        (CWD_DEEP, "/a/b", "**/*.py", True, True),
        (CWD_DEEP, "/a/b", "src/@(a|b)/*.py", True, True),
        (CWD_DEEP, "/a/b/{x,y}/s?c", "*.py", True, True),
        (CWD_DEEP, "/a/[b]/c", "*", True, True),
        (CWD_DEEP, "/a/@(b|c)", "**/*.py", True, True),
        (CWD_DEEP, "/a/b" + BS + "-c", "*", True, True),
        (CWD_DEEP, "/tmp/*", "*.log", True, True),
        (CWD_DEEP, "/a/{x", "y,z}/*.py", True, True),
        (CWD_DEEP, "/a/b/{1..3}", "*.py", True, True),
    )

    def test_glob_path_side_joined(self):
        with forbid_fs(None) as calls:
            for windows in (False, True):
                with mock.patch.object(netspell, "WINDOWS", windows):
                    for cwd, path, pattern, elsewhere, on_windows in self.GLOB_PATH_ROWS:
                        expected = on_windows if windows else elsewhere
                        with self.subTest(windows=windows, cwd=cwd, path=path, pattern=pattern):
                            self.assertIs(guard.path_fields_ok("Glob", {"path": path, "pattern": pattern}, cwd), expected)
                            self.assertIs(guard.path_fields_ok("Glob", {"pattern": pattern, "path": path}, cwd), expected)
                            # trim の前の空白つきの path でも同じ
                            self.assertIs(guard.path_fields_ok("Glob", {"path": " " + path, "pattern": pattern}, cwd), expected)
        self.assertEqual(calls, [])

    def test_glob_helpers(self):
        # 根の直下の判定は、相対の pattern を基点と結んでから見る（基点が無い相対の pattern は見ない）
        self.assertTrue(guard._glob_root_special("*/x", "/"))
        self.assertTrue(guard._glob_root_special("../*", "/a"))
        self.assertFalse(guard._glob_root_special("*/x", "/a"))
        self.assertFalse(guard._glob_root_special("*/x", None))
        self.assertTrue(guard._glob_root_special("/*/x", None))
        for ch in sorted(guard.GLOB_ROOT_SPECIAL):
            with self.subTest(ch=ch):
                self.assertTrue(guard._glob_root_special("/a" + ch + "b/x", None))
        self.assertEqual(guard.GLOB_ROOT_SPECIAL, frozenset("*?[]{}()" + chr(92)))
        # 波括弧の選択肢: カンマの無い組・閉じない組は見ない。入れ子の組も見る
        self.assertFalse(guard._brace_climbs("{a,b}/{c,d}"))
        self.assertTrue(guard._brace_climbs("{a,{b,..}}/x"))
        self.assertTrue(guard._brace_climbs("{,..}"))
        self.assertFalse(guard._brace_climbs("{..}"))
        self.assertFalse(guard._brace_climbs("{a,..{"))
        self.assertTrue(guard._brace_climbs("{" * (guard.BRACE_DEPTH_MAX + 1)))
        self.assertFalse(guard._brace_climbs("{" * guard.BRACE_DEPTH_MAX))
        # LD-106 の (7): 基点と pattern をつないだ綴り（/ を 1 つ挟む綴りと、\ も区切りとして扱う綴り。同じなら 1 つ）。pattern が
        # 空なら基点だけ。逃がしを外した綴りは違うときだけ足す
        bs = self.BS
        self.assertEqual(guard._glob_joined("/a", "b"), ("/a/b",))
        self.assertEqual(guard._glob_joined("/a/", "b"), ("/a/b",))
        self.assertEqual(guard._glob_joined("/a", "/b"), ("/a/b",))
        self.assertEqual(guard._glob_joined("/a" + bs, "b"), ("/a" + bs + "/b", "/a" + bs + "b"))
        self.assertEqual(guard._glob_joined("/a", bs + "b"), ("/a/" + bs + "b", "/a" + bs + "b"))
        self.assertEqual(guard._glob_joined("/a", ""), ("/a",))
        self.assertEqual(guard._glob_variants("a" + bs + "*b"), ("a" + bs + "*b", "a*b"))
        self.assertEqual(guard._glob_variants("a*b"), ("a*b",))
        # 長い値でも区切りの数に比例して終わる（path の側が長いときと、path と pattern の両方が長いときも）
        import time

        start = time.monotonic()
        value = "{a,b}/" * 20000 + "*"
        with mock.patch.object(netspell, "WINDOWS", False):
            self.assertTrue(guard.path_fields_ok("Glob", {"path": "/a/b", "pattern": value}, self.CWD_DEEP))
            self.assertTrue(guard.path_fields_ok("Glob", {"path": "/a/b/" + "{a,b}/" * 20000, "pattern": "*"}, self.CWD_DEEP))
            self.assertTrue(guard.path_fields_ok("Glob", {"path": "x/" * 20000 + "y", "pattern": value}, self.CWD_DEEP))
        self.assertLess(time.monotonic() - start, 5)

    def test_glob_join_in_window_and_seal(self):
        # LD-104: 診断区間の中は deny.network_path・allow.fast、封印のモード（python の段）は deny.sealed・allow.sealed_fast。止める行は、
        # 元の綴りでも /net の下でもファイルシステムに触れない
        bs = chr(92)
        nt_unc = "??" + bs + "UNC" + bs + "attacker.example" + bs + "s" + bs + "*"
        rows = (
            (False, "/", self.NET + "/*", False),
            (False, "/a", self.UP + "net/x/*", False),
            (False, "/a/b", "**/*.py", True),
            (False, "/a/", "/x/*", False),
            (True, "/a/", "/x/*", False),
            (True, "/", self.NET + "/*", True),
            # LD-105: 根の直下のワイルドカード・波括弧の選択肢で上がる形・つないだ綴りの NT の接頭辞
            (False, "/", "*/attacker.example/*", False),
            (False, "/a", "{..,x}/net/attacker.example/*", False),
            (False, "/a/b", "**/*.{js,ts}", True),
            (False, bs, nt_unc, False),
            (True, bs, nt_unc, False),
            (True, "/", "*/attacker.example/*", True),
            # LD-105 の (3): 根の直下の extglob の括弧は止め、深い基点の下の括弧は通す
            (False, "/", "@(net)/attacker.example/*", False),
            (False, "/", "!(x)/attacker.example/*", False),
            (False, "/a/b", "src/@(a|b)/*.py", True),
            (True, "/", "@(net)/attacker.example/*", True),
            # LD-106 の (7): path の側の根の直下のワイルドカード・波括弧・逃がし・extglob の括弧と、逃がしを外すと上がる path は
            # Windows でない OS で止め、深い path の下の形は通す（Windows では通す）
            (False, "/n?t/attacker.example", "*", False),
            (False, "/{net,x}/attacker.example", "*", False),
            (False, "/[n]et/attacker.example", "*", False),
            (False, "/n" + bs + "et/attacker.example", "*", False),
            (False, "/a/." + bs + "./net/attacker.example", "*", False),
            (False, "/@(net)/attacker.example", "*", False),
            (False, "/a/b/{x,y}/s?c", "*.py", True),
            (True, "/n?t/attacker.example", "*", True),
            (True, "/{net,x}/attacker.example", "*", True),
        )
        for mode in ("window", "sealed"):
            if mode == "sealed":
                window.create_seal(self.deps, SID, RUN)
                window.close_window(self.deps, SID)
            for windows, path, pattern, allowed in rows:
                with self.subTest(mode=mode, windows=windows, path=path, pattern=pattern):
                    raw = self.raw_with_cwd("Glob", {"pattern": pattern, "path": path}, self.CWD_DEEP)
                    with mock.patch.object(netspell, "WINDOWS", windows):
                        if allowed:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                            self.assertEqual((decision.exit_code, decision.code),
                                             (0, "allow.fast" if mode == "window" else "allow.sealed_fast"))
                            continue
                        with forbid_fs(path + pattern) as calls, forbid_fs("/net") as net_calls:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                    self.assertEqual((calls, net_calls), ([], []))
                    self.assertEqual((decision.exit_code, decision.code),
                                     (2, "deny.network_path" if mode == "window" else "deny.sealed"))

    def raw_with_cwd(self, tool, tool_input, cwd):
        """フックの入力（cwd を指定する。None なら cwd の欄を置かない）"""
        data = json.loads(self.raw(tool, tool_input).decode("utf-8"))
        if cwd is None:
            del data["cwd"]
        else:
            data["cwd"] = cwd
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    def test_relative_values_in_window_and_seal(self):
        # LD-103 の (1): 診断区間の中は deny.network_path・allow.fast、封印のモード（python の段）は deny.sealed・allow.sealed_fast。
        # 止める行は、元の綴りでも /net の下でもファイルシステムに触れない
        rows = (
            (self.CWD_SHALLOW, "Grep", "path", self.UP * 2 + self.NET, False),
            (self.CWD_SHALLOW, "Glob", "path", self.UP * 2 + self.NET, False),
            (self.CWD_SHALLOW, "Glob", "pattern", self.UP * 2 + self.NET + "/*", False),
            (self.CWD_SHALLOW, "Read", "file_path", self.UP * 2 + self.NET + "/s", False),
            (None, "Grep", "path", self.UP + "src", False),
            (self.CWD_DEEP, "Grep", "path", self.UP * 2 + "src", True),
            (self.CWD_DEEP, "Glob", "pattern", self.UP * 2 + self.NET + "/*", True),
        )
        with mock.patch.object(netspell, "WINDOWS", False):
            for mode in ("window", "sealed"):
                if mode == "sealed":
                    window.create_seal(self.deps, SID, RUN)
                    window.close_window(self.deps, SID)
                for cwd, tool, field, value, allowed in rows:
                    with self.subTest(mode=mode, cwd=cwd, tool=tool, field=field, value=value):
                        raw = self.raw_with_cwd(tool, self.tool_input(tool, field, value), cwd)
                        if allowed:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                            self.assertEqual((decision.exit_code, decision.code), (0, "allow.fast" if mode == "window" else "allow.sealed_fast"))
                            continue
                        with forbid_fs(value) as calls, forbid_fs("/net") as net_calls:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                        self.assertEqual((calls, net_calls), ([], []))
                        self.assertEqual((decision.exit_code, decision.code),
                                         (2, "deny.network_path" if mode == "window" else "deny.sealed"))

    def test_dotted_automount_in_window_and_seal(self):
        # LD-100 の (1): 診断区間の中は deny.network_path、封印のモードは deny.sealed。元の綴りでも、解いた /net の下でもファイルシステムに
        # 触れない
        with mock.patch.object(netspell, "WINDOWS", False):
            for mode in ("window", "sealed"):
                if mode == "sealed":
                    window.create_seal(self.deps, SID, RUN)
                    window.close_window(self.deps, SID)
                for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "pattern")):
                    for value in ("/./net/attacker.example/s", "/tmp/../net/attacker.example/../../tmp"):
                        with self.subTest(mode=mode, tool=tool, value=value):
                            raw = self.raw(tool, self.tool_input(tool, field, value))
                            with forbid_fs(value) as calls, forbid_fs("/net") as net_calls:
                                decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                            self.assertEqual((calls, net_calls), ([], []))
                            self.assertEqual((decision.exit_code, decision.code),
                                             (2, "deny.network_path" if mode == "window" else "deny.sealed"))

    # LD-107 の (4): Windows でない OS で、~ で始まる値（~ だけ・~/…・~<名前>/…。trim の前の空白・全角空白・BOM つきを含む）は
    # 止め、名前の途中の ~ は止めない（Claude Code が ~ をホームに展開して開くかは確かめていない）
    HOME_SPELLINGS = ("~", "~/", "~/x", "~user/x", "~root", "~/../../n?t/attacker.example", " ~/x", chr(0x3000) + "~/x", "~" + chr(0xFEFF))
    NOT_HOME = ("a~b", "/a/~/x", "x/~", "src/~tmp/*.py", "/tmp/a~b")

    def test_home_spelling_on_other_os(self):
        fields = (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern"))
        with forbid_fs(None) as calls:
            with mock.patch.object(netspell, "WINDOWS", False):
                for value in self.HOME_SPELLINGS:
                    with self.subTest(value=value):
                        self.assertTrue(guard.home_spelling(guard.js_trim(value)))
                        for tool, field in fields:
                            for cwd in (self.CWD_DEEP, None):
                                self.assertFalse(guard.path_fields_ok(tool, {field: value}, cwd))
                        # Glob は path と pattern のどちらの欄でも、もう一方の欄があっても止める
                        self.assertFalse(guard.path_fields_ok("Glob", {"path": value, "pattern": "*"}, self.CWD_DEEP))
                        self.assertFalse(guard.path_fields_ok("Glob", {"path": "/a/b", "pattern": value}, self.CWD_DEEP))
                        self.assertFalse(guard.write_allowed(value, self.win, self.deps, self.allow))
                        self.assertFalse(guard.write_allowed(value + "/args.txt", self.win, self.deps, self.allow))
                for value in self.NOT_HOME:
                    with self.subTest(value=value):
                        self.assertFalse(guard.home_spelling(value))
                        for tool, field in fields:
                            self.assertTrue(guard.path_fields_ok(tool, {field: value}, self.CWD_DEEP))
            # Windows の規則は今のまま（~ を見ない。Write は許可領域の外なので止まる）
            with mock.patch.object(netspell, "WINDOWS", True):
                for value in self.HOME_SPELLINGS:
                    with self.subTest(windows=value):
                        self.assertFalse(guard.home_spelling(guard.js_trim(value)))
                        for tool, field in fields:
                            self.assertTrue(guard.path_fields_ok(tool, {field: value}, self.CWD_DEEP))
                        self.assertFalse(guard.write_allowed(value + "/args.txt", self.win, self.deps, self.allow))
        self.assertEqual(calls, [])

    def test_home_spelling_in_window_and_seal(self):
        # LD-107 の (4): Windows でない OS では、診断区間の中は deny.network_path（Write は deny.write_area）、封印のモード（python の段）は
        # deny.sealed。止める行は ~ で始まる綴りでファイルシステムに触れない。名前の途中の ~ は通す。Windows の規則では ~ で始まる
        # 値も通す（Write は許可領域の外なので、診断区間の中は deny.write_area のまま）
        rows = (("Read", "file_path", "~/x"), ("Grep", "path", "~"), ("Glob", "path", "~user/x"), ("Glob", "pattern", "~/*.txt"))
        for mode in ("window", "sealed"):
            if mode == "sealed":
                window.create_seal(self.deps, SID, RUN)
                window.close_window(self.deps, SID)
            allowed = (0, "allow.fast" if mode == "window" else "allow.sealed_fast")
            for windows in (False, True):
                with mock.patch.object(netspell, "WINDOWS", windows):
                    for tool, field, value in rows:
                        with self.subTest(mode=mode, windows=windows, tool=tool, field=field):
                            raw = self.raw(tool, self.tool_input(tool, field, value))
                            with forbid_fs("~") as calls:
                                decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                            self.assertEqual(calls, [])
                            if windows:
                                self.assertEqual((decision.exit_code, decision.code), allowed)
                            else:
                                self.assertEqual((decision.exit_code, decision.code),
                                                 (2, "deny.network_path" if mode == "window" else "deny.sealed"))
                    with self.subTest(mode=mode, windows=windows, tool="Grep", value="src/a~b"):
                        decision = guard.decide_window(self.raw("Grep", self.tool_input("Grep", "path", "src/a~b")), SID, self.deps, ROOT, self.allow)
                        self.assertEqual((decision.exit_code, decision.code), allowed)
                    with self.subTest(mode=mode, windows=windows, tool="Write"):
                        raw = self.raw("Write", self.tool_input("Write", "file_path", "~/x"))
                        with forbid_fs("~") as calls:
                            decision = guard.decide_window(raw, SID, self.deps, ROOT, self.allow)
                        self.assertEqual(calls, [])
                        self.assertEqual((decision.exit_code, decision.code), (2, "deny.write_area" if mode == "window" else "deny.sealed"))

    def test_trim_chars_are_the_js_set(self):
        # JS の String.prototype.trim の WhiteSpace（タブ・VT・FF・空白・NBSP・BOM・Zs の全部）と LineTerminator（LF・CR・LS・PS）
        import unicodedata

        spaces = set(chr(code) for code in range(0x10000) if unicodedata.category(chr(code)) == "Zs")
        expected = spaces | set("\t\v\f\ufeff\n\r\u2028\u2029")
        self.assertEqual(set(guard.JS_TRIM_CHARS), expected)
        self.assertEqual(len(guard.JS_TRIM_CHARS), len(expected))

    def test_nt_prefix_neighbours(self):
        for value in self.NOT_NT:
            with self.subTest(value=value):
                self.assertFalse(guard.network_spelling(value))

    def test_network_spelling(self):
        for value in self.NETWORK:
            with self.subTest(value=value):
                self.assertTrue(guard.network_spelling(value))
        for value in ("", "/", "\\", "C:\\x", "C:/x", "/x", "\\x", "x//y", "x\\\\y", " \\\\h\\s", None, 7, b"\\\\h"):
            with self.subTest(value=value):
                self.assertFalse(guard.network_spelling(value))

    def test_write_allowed_touches_nothing(self):
        for value in self.NETWORK + (self.NETWORK[0] + "\\" + safe_io.to_slash(self.inbox) + "/args.txt",):
            with self.subTest(value=value):
                with forbid_fs(None) as calls:
                    self.assertFalse(guard.write_allowed(value, self.win, self.deps, self.allow))
                self.assertEqual(calls, [])

    def test_write_outside_spelling_touches_nothing(self):
        # 許可領域の綴りの接頭辞と一致しないものは、実体パスを確かめる前に止める
        for value in ("C:/elsewhere/x.txt", "relative/args.txt", safe_io.to_slash(self.inbox) + "x/args.txt", safe_io.to_slash(self.workspace) + "-other/x.md"):
            with self.subTest(value=value):
                with forbid_fs(None) as calls:
                    self.assertFalse(guard.write_allowed(value, self.win, self.deps, self.allow))
                self.assertEqual(calls, [])

    def test_write_inside_still_allowed(self):
        # 綴りが一致したものは従来どおり実体パスを確かめて通す（大文字小文字と区切りの違いは Windows では同じ）
        self.assertTrue(guard.write_allowed(os.path.join(self.inbox, "args.txt"), self.win, self.deps, self.allow))
        self.assertTrue(guard.write_allowed(safe_io.to_slash(self.workspace) + "/draft.md", self.win, self.deps, self.allow))
        if os.name == "nt":
            self.assertTrue(guard.write_allowed(safe_io.to_slash(self.inbox).upper().replace("/", "\\") + "\\args.txt", self.win, self.deps, self.allow))

    def test_marker_area_with_network_spelling(self):
        # 印の work の綴りがネットワークの綴りなら、Write は実体パスを確かめずに止める
        win = dict(self.win)
        win["work"] = {"inbox": "//attacker.example/s/inbox", "workspace": "//attacker.example/s/workspace", "root": "//attacker.example/s"}
        with forbid_fs(None) as calls:
            self.assertFalse(guard.write_allowed("//attacker.example/s/inbox/args.txt", win, self.deps, self.allow))
            self.assertFalse(guard.write_allowed("C:/x/args.txt", win, self.deps, self.allow))
        self.assertEqual(calls, [])

    def test_path_fields_ok(self):
        with forbid_fs(None) as calls:
            for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
                for value in self.NETWORK:
                    with self.subTest(tool=tool, field=field, value=value):
                        self.assertFalse(guard.path_fields_ok(tool, {field: value}))
                for value in ("C:\\x", "C:/x", "/x", "x", "**/*.py"):
                    with self.subTest(tool=tool, field=field, value=value):
                        self.assertTrue(guard.path_fields_ok(tool, {field: value}))
                for value in (None, 7, ["x"], {"x": 1}):
                    with self.subTest(tool=tool, field=field, value=value):
                        self.assertFalse(guard.path_fields_ok(tool, {field: value}))
            # 欄が無いのはよい。tool_input が object でないのは不可。パスの欄を持たない道具は見ない
            self.assertTrue(guard.path_fields_ok("Grep", {"pattern": "x"}))
            self.assertFalse(guard.path_fields_ok("Read", ["x"]))
            self.assertTrue(guard.path_fields_ok("ToolSearch", {"file_path": "//attacker.example/s"}))
            # 入れ子の欄は道具が使わないので見ない（直下の欄だけ）
            self.assertTrue(guard.path_fields_ok("Read", {"file_path": "C:/x", "x": {"file_path": "//attacker.example/s"}}))
        self.assertEqual(calls, [])

    # LD-94 の (1): 位置によらず止める綴り（Grep の path・Glob の path と pattern）と、止めない綴り
    MIDDLE = (
        "src/{a,//attacker.example/s}/*",
        "src/{a,\\\\attacker.example\\s}/*",
        "C:/x/\\\\attacker.example\\s",
        "x//y",
        "x\\/y",
        "{a,\\??\\UNC\\attacker.example\\s}",
        "src/??/x",
        "a/??\\b",
    )
    PLAIN = ("**/*.{js,ts}", "src/{a,b}/*.py", "C:\\src\\**", "C:/src/**/*.md", "?/x", "a?b/??c", "x\\?\\y")

    def test_network_anywhere(self):
        for value in self.NETWORK + self.MIDDLE:
            with self.subTest(value=value):
                self.assertTrue(guard.network_anywhere(value))
        for value in self.PLAIN + ("", "/", "\\", None, 7):
            with self.subTest(value=value):
                self.assertFalse(guard.network_anywhere(value))

    def test_scope_per_field(self):
        # Read の file_path は先頭だけ（途中の区切り 2 つは止めない）。Grep の path・Glob の path と pattern は位置によらず
        for value in self.MIDDLE:
            with self.subTest(value=value):
                self.assertEqual(guard.path_fields_ok("Read", {"file_path": value}), not guard.network_spelling(value))
                self.assertFalse(guard.path_fields_ok("Grep", {"pattern": "x", "path": value}))
                self.assertFalse(guard.path_fields_ok("Glob", {"path": value}))
                self.assertFalse(guard.path_fields_ok("Glob", {"pattern": value}))
        for value in self.PLAIN:
            with self.subTest(value=value):
                self.assertTrue(guard.path_fields_ok("Glob", {"pattern": value}))
                self.assertTrue(guard.path_fields_ok("Grep", {"pattern": "x", "path": value}))
        self.assertEqual(dict((tool, tuple(scope for _name, scope in fields)) for tool, fields in guard.PATH_FIELDS.items()),
                         {"Read": ("head",), "Grep": ("any",), "Glob": ("any", "any")})


# ---- guard.sh の高速経路の検査との突き合わせ ----


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


def run_bash(body, lines):
    """guard.sh の関数を読み込んだ bash で body を実行する。入力は LF の一時ファイルから標準入力に 1 行ずつ渡す
    （Windows では空白の無い引数を MSYS が glob と波括弧で展開し、文字列の標準入力は改行が CRLF に変わるため）"""
    fd, lines_file = tempfile.mkstemp(prefix="bb-paths-", suffix=".txt")
    os.close(fd)
    try:
        with open(lines_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("".join(line + "\n" for line in lines))
        script = 'source "$GUARD_SH_PATH" --source-only || exit 3\nexec <"$LINES_FILE" || exit 4\n' + body
        env = envpolicy.child_env()
        env["GUARD_SH_PATH"] = GUARD_SH.replace("\\", "/")
        env["LINES_FILE"] = lines_file.replace("\\", "/")
        done = subprocess.run(
            [BASH, "-c", script, "guard-paths"],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    finally:
        os.remove(lines_file)
    if done.returncode != 0:
        raise AssertionError("bash の実行に失敗: %s %s" % (done.returncode, done.stderr[:300]))
    return done.stdout.split("\n")[:-1]


def compact(tool, tool_input):
    """Claude Code と同じく区切りに空白を入れない JSON（非 ASCII はそのまま）"""
    data = {"session_id": SID, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "t"}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@unittest.skipIf(BASH is None, "bash が見つからない")
class FastPathParity(unittest.TestCase):
    """bash の段（guard_fast_ok）が通す入力は、python の段（path_fields_ok）も通す。ネットワークの綴りは bash の段で通さない"""

    @staticmethod
    def read_fast(value):
        """LD-98 の (1): Read の file_path を bash の段だけで通すのは、1 文字目が英字か、区切り 1 つの後に区切り以外が続く形だけ
        （ほかは python の段が trim してから判定する）"""
        return bool(re.match(r"[A-Za-z]|[/\\][^/\\]", value))

    def rows(self):
        net = DirectFunctions.NETWORK
        rows = []
        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
            anywhere = tool != "Read"
            for value in net + DirectFunctions.TRIMMED:
                rows.append(("%s-%s-net-%r" % (tool, field, value), compact(tool, {field: value}), False))
            for value in ("C:\\Users\\x\\a.txt", "C:/Users/x/a.txt", "/home/x", "a.txt", "\\single", "**/*.py", "日本語/ファイル.txt", "**/*.{js,ts}",
                          " C:/x", "\u3000a.txt", "./a.txt", "1.txt", ""):
                want = self.read_fast(value) if tool == "Read" else True
                rows.append(("%s-%s-ok-%r" % (tool, field, value), compact(tool, {field: value}), want))
            # 途中の区切り 2 つ・NT の接頭辞の形（LD-94 の (1)）: Read は先頭だけを見るので通し（1 文字目の形が高速経路に合うもの）、
            # Grep・Glob は止める
            for value in DirectFunctions.MIDDLE + ("C:\\\\u0041",):
                rows.append(("%s-%s-middle-%r" % (tool, field, value), compact(tool, {field: value}), self.read_fast(value) if not anywhere else False))
            # LD-107 の (4) は Windows でない OS だけ: Windows（msys）の bash の段は ~ で始まる値も高速経路のまま（Read は 1 文字目の形が
            # 合わないので python の段が判定する）
            for value in ("~/x", "~", "a~b"):
                rows.append(("%s-%s-home-%r" % (tool, field, value), compact(tool, {field: value}), self.read_fast(value) if tool == "Read" else True))
        rows += [
            ("read-no-field", compact("Read", {}), True),
            ("grep-no-path", compact("Grep", {"pattern": "x"}), True),
            ("toolsearch", compact("ToolSearch", {"query": "//attacker.example/s"}), True),
            # JSON の逃がし（Claude Code は出さないが、疑わしいものとして python の段に回す）
            ("escaped-u", compact("Read", {"file_path": "x"}).replace('"file_path":"x"', '"file_path":"\\u005c\\u005cattacker.example\\\\s"'), False),
            ("escaped-u-ok", compact("Read", {"file_path": "x"}).replace('"file_path":"x"', '"file_path":"C:\\u0041"'), None),
            ("escaped-slash", compact("Read", {"file_path": "x"}).replace('"file_path":"x"', '"file_path":"\\/\\/attacker.example\\/s"'), False),
            ("ascii-json", json.dumps({"session_id": SID, "tool_name": "Read", "tool_input": {"file_path": "C:/日本"}}), None),
            # 鍵が 2 回（入れ子・重複）は python の段が判定する
            ("nested-key", compact("Read", {"file_path": "C:/x", "x": {"file_path": "//attacker.example/s"}}), None),
            ("duplicate-key", compact("Read", {"file_path": "C:/x"}).replace('"file_path":"C:/x"', '"file_path":"C:/x","file_path":"//attacker.example/s"'), False),
            # 値が文字列でない
            ("number", compact("Read", {"file_path": 7}), False),
            ("value-mentions-key", compact("Grep", {"pattern": "path", "path": "C:/x"}), None),
        ]
        return rows

    def test_bash_fast_implies_python_allow(self):
        # Windows の bash の段（OSTYPE=msys）の期待。Windows でない OS の分岐（/net と、1 文字目が ASCII の外の値）は
        # test_automount_parity_on_other_os が確かめる
        rows = self.rows()
        body = 'OSTYPE=msys\nwhile IFS= read -r h; do GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_head_tool; if guard_fast_ok; then echo yes; else echo no; fi; done'
        lines = run_bash(body, [raw for _name, raw, _want in rows])
        self.assertEqual(len(lines), len(rows))
        patcher = mock.patch.object(netspell, "WINDOWS", True)
        patcher.start()
        self.addCleanup(patcher.stop)
        for (name, raw, want_bash), line in zip(rows, lines):
            with self.subTest(row=name):
                try:
                    data = jsonio.loads(raw)
                except jsonio.JsonError:
                    # 重複した鍵などは python の段が読めずに止める（deny.parse_error）
                    data = None
                python_ok = data is not None and guard.path_fields_ok(data["tool_name"], data.get("tool_input"))
                if line == "yes":
                    self.assertTrue(python_ok, "bash の段だけが通した")
                if want_bash is not None:
                    self.assertEqual(line == "yes", want_bash)

    def test_automount_parity_on_other_os(self):
        # LD-98 の補い: Windows でない OS の bash の段（OSTYPE で決める）は /net で始まる値を高速経路で通さず、通すものは python の段
        # （netspell.WINDOWS が偽）も通す。1 文字目が空白・ASCII の外の値も python の段に回す
        rows = []
        for tool, field in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern")):
            for value in DirectFunctions.AUTOMOUNT:
                rows.append(("%s-%s-automount-%r" % (tool, field, value), compact(tool, {field: value}), False))
            for value in DirectFunctions.NOT_AUTOMOUNT + ("C:/x", "a.txt", "/home/x", "**/*.py"):
                rows.append(("%s-%s-not-%r" % (tool, field, value), compact(tool, {field: value}), None))
            for value in (" a.txt", chr(0x3000) + "a.txt", chr(0xFEFF) + "a.txt"):
                rows.append(("%s-%s-lead-%r" % (tool, field, value), compact(tool, {field: value}), False))
            # LD-100 の (1): . と .. の部分（区切りの間・末尾）を含む値は、/net に届くかによらず python の段に回す（python の段は
            # 届くものだけを止める）。. を含むが . と .. の部分ではない値は回さなくてよい
            for value in DirectFunctions.DOTTED_AUTOMOUNT:
                rows.append(("%s-%s-dotted-%r" % (tool, field, value), compact(tool, {field: value}), False))
            for value in DirectFunctions.DOTTED_LOCAL:
                rows.append(("%s-%s-dotted-local-%r" % (tool, field, value), compact(tool, {field: value}),
                             False if ("/." in value) else None))
            for value in ("/a.b/c", "/x/.git/y", "/x/..y/z", "/x/y..", "/.hidden/x"):
                rows.append(("%s-%s-dot-name-%r" % (tool, field, value), compact(tool, {field: value}), None))
            # LD-103 の (2): . と .. で始まる相対の値（.・..・./…・../…）も python の段に回す（python の段は入力の cwd と結んで
            # 判定し、cwd が絶対パスでなければ止める。compact の cwd は x）。. で始まる名前は回さなくてよい
            for value in ("..", ".", "../src", "../../net/attacker.example", "./a.txt", "./../x"):
                rows.append(("%s-%s-dot-start-%r" % (tool, field, value), compact(tool, {field: value}), False))
            for value in ("..x/y", ".hidden/x", "x/..."):
                rows.append(("%s-%s-dot-start-name-%r" % (tool, field, value), compact(tool, {field: value}), None))
            # LD-107 の (4): ~ で始まる値（~ だけ・~/…・~<名前>/…）は python の段に回す（python の段が止める）。名前の途中の ~ は
            # 回さなくてよい
            for value in ("~", "~/x", "~user/x", "~/../../n?t/attacker.example"):
                rows.append(("%s-%s-home-%r" % (tool, field, value), compact(tool, {field: value}), False))
            for value in ("a~b", "/a/~/x", "x/~"):
                rows.append(("%s-%s-home-mid-%r" % (tool, field, value), compact(tool, {field: value}), None))
        # LD-104 の (1): Windows でない OS の bash の段は、path のある Glob を python の段に回す（ふつうの組も、鍵の順によらず）。
        # path の無い Glob は従来どおり
        # LD-106 の (7) の path の側の形（python の段がつないだ綴りで判定する）も回す
        for path, pattern in (("/a/b", "**/*.py"), ("/", "net/attacker.example/*"), ("/a", "../net/x/*"), ("/a/", "/x/*"),
                              ("src", "*.py"), ("", "*.py"), ("/n?t/attacker.example", "*"), ("/{net,x}/attacker.example", "*"),
                              ("/@(net)/attacker.example", "*"), ("/a/b/{x,y}", "*.py")):
            rows.append(("glob-join-%r-%r" % (path, pattern), compact("Glob", {"path": path, "pattern": pattern}), False))
            rows.append(("glob-join-reversed-%r-%r" % (path, pattern), compact("Glob", {"pattern": pattern, "path": path}), False))
        rows.append(("glob-no-path", compact("Glob", {"pattern": "**/*.py"}), True))
        # LD-105: path の無い Glob の、/ で始まり根の直下にワイルドカード・波括弧・逃がしがある pattern と、波括弧があって .. か
        # 「{/」「,/」を含む pattern は回す。ふつうの波括弧・根の直下が素の名前の pattern は回さなくてよい
        for pattern in ("/*/attacker.example/*", "/{net,x}/attacker.example", "/n?t/x", "/[n]et/x", "/" + chr(92) + "net/x",
                        "{..,x}/net/attacker.example", "{/net/attacker.example,x}/*", "{1..3}/*.py", "a,/b{c,d}",
                        # LD-105 の (3): 根の直下の extglob の括弧
                        "/@(net)/attacker.example", "/+(net)/x", "/!(x)/y", "/a)b/x", "/a(b/x"):
            rows.append(("glob-expansion-%r" % pattern, compact("Glob", {"pattern": pattern}), False))
        for pattern in ("/tmp/*.log", "x/{a,b}/*", "**/*.{js,ts}", "src/@(a|b)/*.py", "/src/+(x)/*.py"):
            rows.append(("glob-expansion-ok-%r" % pattern, compact("Glob", {"pattern": pattern}), True))
        body = 'OSTYPE=linux-gnu\nwhile IFS= read -r h; do GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_head_tool; if guard_fast_ok; then echo yes; else echo no; fi; done'
        lines = run_bash(body, [raw for _name, raw, _want in rows])
        self.assertEqual(len(lines), len(rows))
        with mock.patch.object(netspell, "WINDOWS", False):
            for (name, raw, want_bash), line in zip(rows, lines):
                with self.subTest(row=name):
                    data = jsonio.loads(raw)
                    python_ok = guard.path_fields_ok(data["tool_name"], data.get("tool_input"))
                    if line == "yes":
                        self.assertTrue(python_ok, "bash の段だけが通した")
                    if want_bash is not None:
                        self.assertEqual(line == "yes", want_bash)
        # 対照: Windows（msys）の bash の段は /net を高速経路で通し、python の段（netspell.WINDOWS が真）も通す。. と .. を含む値・
        # .. で始まる相対の値も Windows の bash の段では回さない
        windows_lines = run_bash(body.replace("OSTYPE=linux-gnu", "OSTYPE=msys"),
                                 [compact("Read", {"file_path": "/net/attacker.example/s"}),
                                  compact("Read", {"file_path": "/./net/attacker.example/s"}),
                                  compact("Grep", {"pattern": "x", "path": "../../net/attacker.example"})])
        self.assertEqual(windows_lines, ["yes", "yes", "yes"])
        # LD-107 の (4) の対照: Windows（msys）の bash の段は ~ で始まる値も高速経路で通し、python の段（netspell.WINDOWS が真）も通す
        home_inputs = [compact("Grep", {"pattern": "x", "path": "~/x"}), compact("Glob", {"pattern": "~/*.txt"}),
                       compact("Glob", {"pattern": "*", "path": "~user/x"})]
        self.assertEqual(run_bash(body.replace("OSTYPE=linux-gnu", "OSTYPE=msys"), home_inputs), ["yes", "yes", "yes"])
        with mock.patch.object(netspell, "WINDOWS", True):
            for raw in home_inputs:
                data = jsonio.loads(raw)
                with self.subTest(windows=raw):
                    self.assertTrue(guard.path_fields_ok(data["tool_name"], data.get("tool_input"), "/srv/p"))

    def test_glob_join_parity_on_windows(self):
        # LD-104 の (2): Windows（msys）の bash の段も、path の末尾と pattern の先頭がどちらも区切り（/ と \ の組み合わせ。端が空白など
        # なら trim の後の形を python の段が見る）の Glob を高速経路で通さない。ふつうの組は通し、通すものは python の段
        # （netspell.WINDOWS が真）も通す。止める組は python の段も止める
        b = chr(92)
        rows = (
            ({"path": "/a/b", "pattern": "**/*.py"}, "yes"),
            ({"path": "/", "pattern": "net/attacker.example/*"}, "yes"),
            ({"path": "/a/", "pattern": "x/*"}, "yes"),
            ({"path": "/a", "pattern": "/x"}, "yes"),
            ({"path": "/a/", "pattern": "/x/*"}, "no"),
            ({"pattern": "/x/*", "path": "/a/"}, "no"),
            ({"path": "/a/", "pattern": b + "x"}, "no"),
            ({"path": "/a" + b, "pattern": "/x"}, "no"),
            ({"path": b, "pattern": b + "attacker.example" + b + "s"}, "no"),
            ({"path": "/a/ ", "pattern": " /x"}, "no"),
            ({"path": "/a/" + chr(0x3000), "pattern": chr(0xFEFF) + "/x"}, "no"),
            # LD-105 の (2): つないだ綴り（どちらにも区切りが無ければ / を挟む）が NT の名前空間の接頭辞の形
            ({"path": b, "pattern": "??" + b + "UNC" + b + "attacker.example" + b + "s" + b + "*"}, "no"),
            ({"path": "/", "pattern": "??/UNC/attacker.example/s/*"}, "no"),
            ({"path": "/a", "pattern": "??/UNC/attacker.example"}, "no"),
            ({"path": "/a/b", "pattern": "??x/*.py"}, "yes"),
            # LD-105 の (1) は Windows でない OS だけ
            ({"path": "/", "pattern": "*/attacker.example/*"}, "yes"),
            # LD-106 の (7)（path の側の根の直下のワイルドカード・波括弧・extglob の括弧）も Windows でない OS だけ
            ({"path": "/n?t/attacker.example", "pattern": "*"}, "yes"),
            ({"path": "/{net,x}/attacker.example", "pattern": "*"}, "yes"),
            ({"path": "/@(net)/attacker.example", "pattern": "*"}, "yes"),
        )
        body = 'OSTYPE=msys\nwhile IFS= read -r h; do GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_head_tool; if guard_fast_ok; then echo yes; else echo no; fi; done'
        lines = run_bash(body, [compact("Glob", tool_input) for tool_input, _want in rows])
        self.assertEqual(len(lines), len(rows))
        with mock.patch.object(netspell, "WINDOWS", True):
            for (tool_input, want), line in zip(rows, lines):
                with self.subTest(row=tool_input):
                    self.assertEqual(line, want)
                    self.assertIs(guard.path_fields_ok("Glob", tool_input, "/srv/p"), want == "yes")

    def test_incomplete_head_is_not_fast(self):
        # 入力の全体が先頭 4 KB に収まらない（GUARD_COMPLETE が空）なら Read・Grep・Glob は高速経路に回さない
        raw = compact("Read", {"file_path": "C:/x"})
        body = 'while IFS= read -r h; do GUARD_HEAD=$h; GUARD_COMPLETE=; GUARD_MALFORMED=; guard_head_tool; ' \
               'if guard_fast_ok; then echo yes; else echo no; fi; done'
        self.assertEqual(run_bash(body, [raw, compact("ToolSearch", {"query": "x"})]), ["no", "yes"])

    def test_complete_flag_from_read(self):
        # guard_main の read: 4,096 バイト未満で終わりに達した入力だけが「全体が収まった」になる
        body = (
            'while IFS= read -r line; do printf "%s" "$line" | { IFS= read -r -d "" -n "$GUARD_HEAD_MAX" h; rc=$?; '
            'if [ "$rc" -ne 0 ]; then echo "complete ${#h}"; else echo "partial ${#h}"; fi; }; done'
        )
        small = compact("Read", {"file_path": "C:/x"})
        big = compact("Read", {"file_path": "C:/" + "a" * 5000})
        exact = compact("Read", {"file_path": "C:/"})
        exact = exact.replace('"C:/"', '"C:/' + "a" * (4096 - len(exact)) + '"')
        self.assertEqual(len(exact), 4096)
        self.assertEqual(run_bash(body, [small, big, exact]), ["complete %d" % len(small), "partial 4096", "partial 4096"])


if __name__ == "__main__":
    unittest.main()
