# 分かれた形の canary の段の試験（hooks/guard.py の decide_split_canary。12-desktop-cowork-design の 3.4.3・5.1・LD-114 の (4)・
# LD-115 の (3)・LD-116・LD-117 の (1)・LD-122・M1・M3・M8・N3・N9）
# 1 つの一時フォルダ W を端末の綴りと仮想マシンの綴りの 2 通りで読む偽物（tests/split_support.SplitTree）の上で、pending の探し直し・
# canary-seen・ENTRY の型・W の置き場所・OS と綴り・ダイジェスト・書く順（錨 → canary.json。どちらも O_EXCL）・canary.fail の印を確かめる。
# W の置き場所の本物の確かめ（w_location_problem）は、OS・realpath・stat を差し替えて表で確かめる
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import split_support as ss  # noqa: E402
from core import jsonio, paths, safe_io, schema, surface, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261129T000000Z-1a2b3c4d"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
NONCE = "0123456789abcdef0123456789abcdef"
DIGEST = "d" * 64
PATTERN = r"/sessions/s/mnt/\.remote-plugins/plugin_[a-z]+/bug-bounty/[0-9.]+"
HOST_ROOT_TAIL = "0.1.0"


class FakeChecks(object):
    def __init__(self, location=True, digest=DIGEST):
        self.location = location
        self.value = digest
        self.calls = []

    def w_location(self, work_folder, deps, plugin_root):
        self.calls.append(("w_location", work_folder))
        return self.location

    def digest(self):
        self.calls.append(("digest",))
        return self.value


# ドライブ文字・UNC の綴りは試験のデータにそのまま書かずに組み立てる
DRIVE = "C" + ":"
B = chr(92)
INTERP = {"python": DRIVE + "/home/hookrun/r/.venv/Scripts/python.exe", "pyvenv_cfg": DRIVE + "/home/hookrun/r/.venv/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}


class SplitCanaryBase(unittest.TestCase):
    def setUp(self):
        self.tree = ss.SplitTree()
        self.addCleanup(self.tree.close)
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-splitc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = ss.FakeClock()
        self.deps = Deps(now=self.clock.now, monotonic=self.clock.monotonic, local_tz=timezone.utc, home_base=self.home, env={})
        safe_io.ensure_dir(self.home, paths.roots(self.deps))
        self.plugin_root = os.path.join(self.tmp, "plugins", "bug-bounty", HOST_ROOT_TAIL)
        self.allow = guard.load_allowlist()
        self.profiles = ss.profiles_with(("cowork", "vm_plugin_root_pattern", PATTERN))
        self.checks = FakeChecks()
        self.pending = self.tree.write_pending(RUN, NONCE, clock=self.clock, plugin_digest=DIGEST)
        self.clock.advance(1)

    def raw(self, command=None, tool="mcp__workspace__bash", **extra):
        command = command or 'bash "%s" canary fire --run %s --nonce %s' % (self.tree.entry(), RUN, NONCE)
        data = {"session_id": SID, "cwd": self.tree.vm_root, "permission_mode": "default", "hook_event_name": "PreToolUse",
                "tool_name": tool, "tool_input": {"command": command}, "tool_use_id": "toolu_b02"}
        data.update(extra)
        return json.dumps(data).encode("utf-8")

    def run_canary(self, raw=None, base=None, client="2.1.330 (Claude Code)", profiles=None, checks=None, interpreter=INTERP, hook_os="windows",
                   budget=None, deps=None, env_flags=""):
        base = self.tree.base_host() if base is None else base
        return guard.decide_split_canary(raw or self.raw(), SID, env_flags, deps or self.deps, self.plugin_root, base,
                                         client, self.allow, profiles or self.profiles, budget, checks or self.checks, interpreter, hook_os)

    def wdeps(self):
        return self.deps.replace(home_base=self.tree.base_host())

    def anchor(self):
        path = paths.anchor_path(self.deps, SID)
        return safe_io.read_json(path) if os.path.exists(path) else None

    def canary(self):
        path = paths.canary_path(self.wdeps(), SID)
        return safe_io.read_json(path) if os.path.exists(path) else None

    def fail_mark(self):
        path = paths.canary_fail_path(self.wdeps(), SID)
        return safe_io.read_json(path)["mark"] if os.path.exists(path) else None

    def seen(self):
        return window.canary_seen_roots(self.wdeps(), SID, RUN)


class Happy(SplitCanaryBase):
    def test_writes_anchor_then_canary(self):
        decision = self.run_canary()
        self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.canary", [guard.CANARY_MESSAGE]))
        anchor = self.anchor()
        self.assertEqual(schema.validate(anchor, schema.ANCHOR), [])
        self.assertEqual((anchor["run_id"], anchor["entry"], anchor["base_vm"], anchor["file_view"]), (RUN, self.tree.entry(), self.tree.base_vm(), "vm"))
        self.assertEqual(anchor["base"], safe_io.to_slash(self.tree.base_host()))
        self.assertEqual(anchor["nonce_sha256"], jsonio.sha256_hex(NONCE))
        self.assertEqual((anchor["python"], anchor["pyvenv_cfg_sha256"]), (INTERP["python"], INTERP["pyvenv_cfg_sha256"]))
        self.assertEqual(anchor["plugin_root_sha256"], surface.plugin_root_sha256(self.plugin_root))
        self.assertEqual(anchor["client_version"], "2.1.330")
        record = self.canary()
        self.assertEqual(schema.validate(record, schema.CANARY_SPLIT), [])
        self.assertEqual(record["anchor"], guard.anchor_summary(anchor))
        self.assertEqual((record["topology"], record["tool_name"], record["hook_os"], record["plugin_digest"]), ("split", "mcp__workspace__bash", "windows", DIGEST))
        self.assertEqual(record["base_host"], anchor["base"])
        self.assertEqual(self.seen(), {surface.plugin_root_sha256(self.plugin_root)})
        self.assertIsNone(self.fail_mark())
        # 錨はホーム側の基点に、canary.json と canary-seen は W の基点に（ホームに canary.json を書かない）
        self.assertFalse(os.path.exists(paths.canary_path(self.deps, SID)))
        # 判定の記録の正本（ホーム）と写し（W）に同じ行
        primary = open(paths.hook_log_path(self.deps, SID), encoding="utf-8").read()
        copy = open(paths.hook_log_path(self.wdeps(), SID), encoding="utf-8").read()
        self.assertEqual(primary, copy)
        self.assertIn('"code":"deny.canary"', primary)

    def test_version_shape(self):
        for client, want in (("2.1.330 (Claude Code)", "2.1.330"), ("v2.1.330", "2.1.330"), ("2.1", None), ("x 2.1.330", None), ("-", None), ("", None)):
            with self.subTest(client=client):
                shutil.rmtree(paths.session_dir(self.deps, SID), ignore_errors=True)
                shutil.rmtree(paths.session_dir(self.wdeps(), SID), ignore_errors=True)
                self.run_canary(client=client)
                self.assertEqual(self.anchor()["client_version"], want)
                self.assertEqual(self.canary().get("client_version"), want)

    def test_env_flags(self):
        # 設計の 6 章の L1（分かれた形の canary の BASH_ENV の印）: hooks.json の入り口の B・E（と処理の環境の F・S・O・P）が canary.json
        # の env_flags にそのまま残る（B03 は空のときだけ合格）。形の外の値は X
        for flags, want in (("", ""), ("B", "B"), ("E", "E"), ("BE", "BE"), ("BEF", "BEF"), ("Q", "X"), ("B\n", "X")):
            with self.subTest(flags=flags):
                shutil.rmtree(paths.session_dir(self.deps, SID), ignore_errors=True)
                shutil.rmtree(paths.session_dir(self.wdeps(), SID), ignore_errors=True)
                self.assertEqual(self.run_canary(env_flags=flags).code, "deny.canary")
                self.assertEqual(self.canary()["env_flags"], want)


class Refusals(SplitCanaryBase):
    def assert_passed(self, decision, mark=None, seen=True):
        self.assertEqual(decision.exit_code, 0)
        self.assertIsNone(self.anchor())
        self.assertIsNone(self.canary())
        self.assertEqual(self.fail_mark(), mark)
        self.assertEqual(bool(self.seen()), seen)

    def test_l6_conditions(self):
        entry = self.tree.entry()
        rows = (
            ("host-tool", self.raw(tool="Bash")),
            ("not-canary", self.raw('bash "%s" canary check --run %s --nonce %s' % (entry, RUN, NONCE))),
            ("other-nonce", self.raw('bash "%s" canary fire --run %s --nonce %s' % (entry, RUN, "f" * 32))),
            ("other-run", self.raw('bash "%s" canary fire --run %s --nonce %s' % (entry, "r20261129T000000Z-99999999", NONCE))),
            ("other-entry", self.raw('bash "%s" canary fire --run %s --nonce %s' % (self.tree.entry("/elsewhere/bug-bounty/0.1.0"), RUN, NONCE))),
            ("unreadable", b"{"),
            ("other-session", self.raw(session_id="other-session")),
        )
        for name, raw in rows:
            with self.subTest(row=name):
                decision = self.run_canary(raw)
                self.assertEqual(decision.exit_code, 0)
                self.assertIsNone(self.anchor())
                self.assertIsNone(self.canary())
                self.assertEqual(self.seen(), set())

    def test_own_anchor_exists(self):
        # 自分の錨があるときの B02 は bash の段が先に 0 で通す（L6）。python の段に来ても、錨の O_EXCL に負けて canary.json を書かない
        self.run_canary()
        shutil.rmtree(paths.session_dir(self.wdeps(), SID))
        decision = self.run_canary()
        self.assertEqual(decision.exit_code, 0)
        self.assertIsNone(self.canary())
        self.assertEqual(self.fail_mark(), "anchor_write")

    def test_bad_base_spelling(self):
        for base in ("relative/.claude/.local/plugins/bug-bounty", self.tree.host("x"), "//host/share/W/.claude/.local/plugins/bug-bounty",
                     self.tree.base_host() + "\x01", ""):
            with self.subTest(base=base):
                decision = self.run_canary(base=base)
                self.assertEqual(decision.exit_code, 0)
                self.assertIsNone(self.anchor())

    def test_expired_pending(self):
        self.clock.advance(window.PENDING_TTL_S + 1)
        self.assert_passed(self.run_canary(), seen=False)

    def test_pending_must_be_work_shape(self):
        path = os.path.join(self.tree.base_host(), "pending", jsonio.sha256_hex(NONCE) + ".json")
        record = dict(self.pending)
        del record["uname"]
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(jsonio.canonical(record))
        self.assert_passed(self.run_canary(), seen=False)

    def test_w_location(self):
        self.assert_passed(self.run_canary(checks=FakeChecks(location=False)), mark="w_location")

    def test_entry_shape(self):
        rows = (
            ("pattern-null", ss.profiles_data(), None),
            ("pattern-assumed", ss.set_fact(ss.profiles_data(), "cowork", "vm_plugin_root_pattern", PATTERN, "assumed"), None),
            ("pattern-other", ss.set_fact(ss.profiles_data(), "cowork", "vm_plugin_root_pattern", r"/opt/plugins/[a-z]+"), None),
        )
        for name, data, _ in rows:
            with self.subTest(row=name):
                shutil.rmtree(paths.session_dir(self.wdeps(), SID), ignore_errors=True)
                self.assert_passed(self.run_canary(profiles=surface.parse_profiles(data)), mark="entry_shape")
        # 版のフォルダ名が端末の CLAUDE_PLUGIN_ROOT と違う
        shutil.rmtree(paths.session_dir(self.wdeps(), SID), ignore_errors=True)
        self.plugin_root = os.path.join(self.tmp, "plugins", "bug-bounty", "0.0.9")
        self.assert_passed(self.run_canary(), mark="entry_shape")

    def test_entry_under_w(self):
        # W の中の偽の bb.sh を ENTRY にした pending（W の仮想マシンの綴りの下）は型の外れ
        entry = self.tree.vm("fake", "bug-bounty", "0.1.0", "references", "scripts", "entry", "bb.sh")
        self.tree.write_pending(RUN, NONCE, clock=self.clock, entry=entry, plugin_digest=DIGEST)
        profiles = ss.profiles_with(("cowork", "vm_plugin_root_pattern", r"/sessions/.*"))
        self.assert_passed(self.run_canary(self.raw('bash "%s" canary fire --run %s --nonce %s' % (entry, RUN, NONCE)), profiles=profiles), mark="entry_shape")

    def test_os_shape(self):
        # フックが仮想マシンと同じ OS（フックも仮想マシンの中で動く形）・bb.sh の OS が面の表の vm_os でない
        self.assert_passed(self.run_canary(hook_os="linux"), mark="os_shape")
        shutil.rmtree(paths.session_dir(self.wdeps(), SID), ignore_errors=True)
        self.tree.write_pending(RUN, NONCE, clock=self.clock, uname="Darwin", plugin_digest=DIGEST)
        self.assert_passed(self.run_canary(), mark="os_shape")

    def test_digest(self):
        self.assert_passed(self.run_canary(checks=FakeChecks(digest="e" * 64)), mark="digest")

    def test_not_hookrun_python(self):
        # フックの python が hookrun の venv でなければ錨を書かない
        decision = self.run_canary(interpreter=None)
        self.assertEqual(decision.exit_code, 0)
        self.assertIsNone(self.anchor())

    def test_over_budget(self):
        decision = self.run_canary(budget=guard.Budget(3, ss.FakeClock().monotonic))
        self.assertEqual((decision.exit_code, decision.code), (0, "pass.deadline"))
        self.assertIsNone(self.anchor())
        self.assertEqual(self.seen(), set())


class WriteOrder(SplitCanaryBase):
    def test_anchor_failure_keeps_canary_unwritten(self):
        # M1: 錨を書けない（O_EXCL に負けた・書けない）ときは canary.json を書かずに通す（canary.fail は anchor_write）
        real = safe_io.create_exclusive

        def refuse(path, data, roots, mode=safe_io.FILE_MODE):
            if os.path.basename(path) == paths.ANCHOR_NAME:
                return False
            return real(path, data, roots, mode)

        with mock.patch.object(safe_io, "create_exclusive", side_effect=refuse):
            decision = self.run_canary()
        self.assertEqual(decision.exit_code, 0)
        self.assertIsNone(self.canary())
        self.assertEqual(self.fail_mark(), "anchor_write")
        self.assertEqual(len(self.seen()), 1)

    def test_canary_failure_keeps_anchor(self):
        # canary.json を書けなければ錨を残し、止めて記録の行を足す（そのセッションは窓を開けない側）
        safe_io.ensure_dir(paths.session_dir(self.wdeps(), SID), paths.roots(self.wdeps()))
        os.makedirs(paths.canary_path(self.wdeps(), SID))
        decision = self.run_canary()
        self.assertEqual(decision.exit_code, 2)
        self.assertIn("canary.json", decision.lines[-1])
        self.assertIsNotNone(self.anchor())

    def test_w_control_link_stays_inside(self):
        # 設計の 6 章の L1（INV-S2）: W の control/{sid} をリンクにしても、書き込みが W の外へ出ない（canary-seen を書けないので何も
        # 書かずに通す。錨も書かない）
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        session = paths.session_dir(self.wdeps(), SID)
        os.makedirs(os.path.dirname(session), exist_ok=True)
        try:
            os.symlink(outside, session, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("シンボリックリンクを作れない環境")
        decision = self.run_canary()
        self.assertEqual(decision.exit_code, 0)
        self.assertEqual(os.listdir(outside), [])
        self.assertIsNone(self.anchor())

    def test_two_copies(self):
        # 同じプラグインの 2 つの写し（版のフォルダ名は同じ）が同時に来た形: 先の写しが錨と canary.json を書き、後の写しは錨の O_EXCL に
        # 負けて canary.json を書かず、canary-seen を書いて通す（B03 は 2 つを数える。canary.fail は anchor_write）
        first = self.run_canary()
        winner = self.plugin_root
        self.plugin_root = os.path.join(self.tmp, "synced", "bug-bounty", HOST_ROOT_TAIL)
        second = self.run_canary()
        self.assertEqual((first.exit_code, second.exit_code), (2, 0))
        self.assertEqual(self.anchor()["plugin_root_sha256"], surface.plugin_root_sha256(winner))
        self.assertEqual(self.fail_mark(), "anchor_write")
        self.assertEqual(len(self.seen()), 2)


class Location(unittest.TestCase):
    """w_location_problem（M8）を OS・realpath・stat を差し替えて確かめる"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-wloc-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.homedir = os.path.join(self.tmp, "home")
        self.home = os.path.join(self.homedir, ".claude", ".local", "plugins", "bug-bounty")
        os.makedirs(self.home)
        self.deps = Deps(home_base=self.home, env={})
        self.w = os.path.join(self.tmp, "work", "W")
        os.makedirs(os.path.join(self.w, ".claude", ".local", "plugins", "bug-bounty"))
        self.root = os.path.join(self.tmp, "plugins", "bug-bounty", "0.1.0")

    def problem(self, w=None, platform=None, realpath=None, stat=None):
        platform = platform or ("win32" if os.name == "nt" else "darwin")
        return guard.w_location_problem(w or self.w, self.deps, self.root, platform=platform, realpath=realpath, stat=stat)

    def same_dev(self, path):
        class St(object):
            st_dev = 1
        return St()

    def test_ok(self):
        self.assertIsNone(self.problem(stat=self.same_dev))

    def test_other_os(self):
        self.assertEqual(self.problem(platform="linux", stat=self.same_dev), "os")

    def test_network_and_subst(self):
        self.assertEqual(self.problem(w="//host/share/W", stat=self.same_dev), "network")
        if os.name == "nt":
            # SUBST・ネットワークへの割り当て: 綴りのドライブ文字と実体パスのドライブ文字が違う・UNC に解ける
            other = "Z" if self.w[0].upper() != "Z" else "Y"
            self.assertEqual(self.problem(realpath=lambda p: other + ":" + B + "real" + B + "W", stat=self.same_dev), "volume")
            self.assertEqual(self.problem(realpath=lambda p: B + B + "server" + B + "share" + B + "W", stat=self.same_dev), "network")

    def test_darwin_volume(self):
        class Other(object):
            st_dev = 2

        def stat(path):
            return Other() if path == self.w or os.path.realpath(path) == os.path.realpath(self.w) else self.same_dev(path)

        if os.name != "nt":
            self.assertEqual(self.problem(platform="darwin", stat=stat), "volume")
            self.assertEqual(self.problem(platform="darwin", realpath=lambda p: "/Volumes/usb/W", stat=self.same_dev), "volume")

    def test_sync_names(self):
        for name in ("OneDrive", "OneDrive - Contoso", "Dropbox", "iCloud Drive", "Google Drive", "CloudStorage"):
            with self.subTest(name=name):
                w = os.path.join(self.tmp, name, "W")
                os.makedirs(os.path.join(w, ".claude", ".local", "plugins", "bug-bounty"))
                self.assertEqual(self.problem(w=w, stat=self.same_dev), "sync")

    def test_overlap(self):
        # W がホームそのもの・ホームを含む・ホーム側の基点や CLAUDE_PLUGIN_ROOT の下
        self.assertIn(self.problem(w=self.homedir, stat=self.same_dev), ("overlap", "home", "claude"))
        self.assertIn(self.problem(w=self.tmp, stat=self.same_dev), ("overlap", "home", "claude"))
        inside = os.path.join(self.home, "W")
        os.makedirs(os.path.join(inside, ".claude", ".local", "plugins", "bug-bounty"))
        self.assertEqual(self.problem(w=inside, stat=self.same_dev), "overlap")

    def test_claude_shape(self):
        # N3: W/.claude の直下が .local だけ、.local の直下が plugins だけ
        for extra in (("settings.json",), (".local", "x"), ("CLAUDE.md",)):
            with self.subTest(extra=extra):
                path = os.path.join(self.w, ".claude", *extra)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("{}")
                self.assertEqual(self.problem(stat=self.same_dev), "claude")
                os.remove(path)
        self.assertIsNone(self.problem(stat=self.same_dev))


if __name__ == "__main__":
    unittest.main()
