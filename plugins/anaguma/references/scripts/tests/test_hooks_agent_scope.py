# サブエージェントの読み取りの範囲の試験（H-2・L-1。LD-131 の補い。hooks/guard.py の agent_read_ok・subagent_call と guard.sh の高速経路）
# - 表（tables/ld131_agent_read_scope.json）: 診断区間の中で、入力の最上位に agent_id がある Read・Grep・Glob は、パスの欄の実体パスが診断区間の印の
#   target_realpath か作業フォルダ（work.root）の下のときだけ通す（ほかは deny.agent_read_scope）。agent_id の無い呼び出しは今のまま
# - 直接: target_realpath が無いときは止める・agent_id の形・~ で始まる値・理由文（場所と許可の形を書かない）・ネットワークの綴りは
#   ファイルシステムに触れる前に止める（LD-88 の検査が先）・判定の記録
# - リンク: POSIX のシンボリックリンクと Windows の junction で、対象と作業フォルダの外へ出る読み取りを止める（realpath の後で包含を
#   見る）。I-d（LD-131 の補い 2）: リンクを作れるはずの環境（Windows の junction・Windows でない OS のシンボリックリンク）で作れなければ
#   失敗にする。Windows のシンボリックリンク（開発者モードが要る）は、作れなければ環境の未実施
# - bash の段（guard_fast_ok）: "agent_id" の鍵の形がある Read・Grep・Glob は高速経路で通さない（python の段が範囲を見る）。bash の段が
#   通すものは python の段も通す
# 制御面と対象は一時フォルダに作る（利用者のホーム側の基点に触れない）。ネットワークは使わない（ホスト名は予約のドメインだけ）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import time
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

from core import jsonio, names, netspell, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402
from test_hooks_paths import BASH, forbid_fs, run_bash  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261123T010204Z-5e6f7a8b"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
# フックの plugin_root（関門の文書の例外の根）は、試験している木の実物のプラグインの根（references/verify/gate.md がある）
ROOT = safe_io.to_slash(paths.plugin_root())
ENTRY = ROOT + "/references/scripts/entry/bb.sh"
GATE = ROOT + "/references/verify/gate.md"
AGENT = {"agent_id": "a329dd7b878100ed6", "agent_type": "anaguma:static-reviewer"}
WINDOWS = os.name == "nt"


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


def hook_input(tool, tool_input, cwd, agent=True, **extra):
    """観測（vchecks/A・H）の鍵の並びの入力。サブエージェントの呼び出しは permission_mode の後に agent_id・agent_type が入る"""
    data = {"session_id": SID, "transcript_path": "t.jsonl", "cwd": cwd, "prompt_id": "p1", "permission_mode": "default"}
    if agent:
        data.update(AGENT)
    data.update({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_01"})
    data.update(extra)
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def make_dir_link(target, link):
    """フォルダのシンボリックリンク（作れなければ False）"""
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        return False
    return os.path.islink(link)


# I-d（LD-131 の補い 2）: リンクを作れるはずの環境（Windows の junction・Windows でない OS のシンボリックリンク）で作れなければ、試験を
# 失敗にする（空の合格を避ける）。Windows のシンボリックリンクは開発者モードが要るので、作れなければ今のまま環境の未実施
SYMLINKS_EXPECTED = not WINDOWS


def require_dir_link(test, target, link):
    """フォルダのシンボリックリンクを作る。作れなければ、作れるはずの環境では失敗、Windows では環境の未実施"""
    if make_dir_link(target, link):
        return
    if not SYMLINKS_EXPECTED:
        test.skipTest("環境: Windows のシンボリックリンクは開発者モードが要る（junction の試験で確かめる）")
    test.fail("シンボリックリンクを作れるはずの環境で作れない: " + link)


def require_junction(test, target, link):
    """Windows の junction を作る（権限が要らないので、作れなければ失敗）"""
    import _winapi

    try:
        _winapi.CreateJunction(target, link)
    except OSError as exc:
        test.fail("junction を作れるはずの環境で作れない: %s（%s）" % (link, exc))


class ScopeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-scope-"))
        self.links = []
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)
        self.work = paths.work_dir(self.deps, RUN)
        for folder in ("packets", "inbox", "workspace"):
            safe_io.ensure_dir(os.path.join(self.work, folder), self.roots)
        safe_io.ensure_dir(os.path.join(paths.work_dir(self.deps, RUN2), "packets"), self.roots)
        self.parent = os.path.join(self.tmp, "customers", "acme")
        self.target = os.path.join(self.parent, "target")
        self.other = os.path.join(self.tmp, "customers", "other")
        self.userhome = os.path.join(self.tmp, "userhome")
        for folder in (os.path.join(self.target, "src"), self.other, os.path.join(self.userhome, ".ssh")):
            os.makedirs(folder)
        for path, text in ((os.path.join(self.target, "src", "a.py"), "x\n"), (os.path.join(self.target, "README.md"), "r\n"),
                           (os.path.join(self.other, "report.md"), "other customer\n"), (os.path.join(self.userhome, ".ssh", "id_rsa"), "k\n")):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        self.allow = guard.load_allowlist()

    def tearDown(self):
        # リンクそのものだけを先に外す（junction の先を消さない）
        for link in self.links:
            try:
                if WINDOWS and os.path.isdir(link):
                    os.rmdir(link)
                else:
                    os.remove(link)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_window(self, target=True):
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(self.work),
            "inbox": safe_io.to_slash(os.path.join(self.work, "inbox")),
            "workspace": safe_io.to_slash(os.path.join(self.work, "workspace")),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        return window.create_window(self.deps, SID, RUN, "audit", venv, ENTRY, work, capability,
                                    target_realpath=safe_io.to_slash(self.target) if target else None)

    def fill(self, value):
        if isinstance(value, str):
            replacements = (
                ("@G@", GATE),
                ("@V@", ROOT + "/references/verify"),
                ("@PL@", ROOT),
                ("@W2@", safe_io.to_slash(paths.work_dir(self.deps, RUN2))),
                ("@T@", safe_io.to_slash(self.target)),
                ("@P@", safe_io.to_slash(self.parent)),
                ("@W@", safe_io.to_slash(self.work)),
                ("@O@", safe_io.to_slash(self.other)),
                ("@U@", safe_io.to_slash(self.userhome)),
                ("@B@", safe_io.to_slash(self.home)),
                ("@SID@", SID),
            )
            for token, text in replacements:
                value = value.replace(token, text)
            return value
        if isinstance(value, list):
            return [self.fill(item) for item in value]
        if isinstance(value, dict):
            return dict((key, self.fill(item)) for key, item in value.items())
        return value

    def decide(self, tool, tool_input, cwd=None, agent=True, **extra):
        raw = hook_input(tool, tool_input, safe_io.to_slash(self.target) if cwd is None else cwd, agent, **extra)
        return guard.decide_window(raw, SID, self.deps, ROOT, self.allow)

    def log_lines(self):
        path = paths.hook_log_path(self.deps, SID)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def assert_scope_denied(self, decision):
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent_read_scope"))
        # 読み取りの範囲の止め（無害な止め）なので、停止ファイルの行を足さない 1 行
        self.assertEqual(len(decision.lines), 1)
        self.assertIn(guard.REASONS["deny.agent_read_scope"], decision.lines[0])
        self.assertTrue(decision.lines[0].endswith(guard.DENY_TAIL))
        # LD-56 の (1): 理由文に場所の一覧・許可の形・命令を書かない
        text = "\n".join(decision.lines)
        for place in (self.target, self.other, self.userhome, self.work, self.parent):
            self.assertNotIn(safe_io.to_slash(place), text)
            self.assertNotIn(place, text)
        for forbidden in ("window close", 'bash "', "--run", "target_realpath"):
            self.assertNotIn(forbidden, text)


class SearchIntoOwnOutput(ScopeBase):
    """サブエージェントの検索が、在る成果物の置き場所の中へ降りる形（起点が途中のフォルダ・Grep の glob が途中のフォルダを選ぶ）を止める"""

    DENIED = (
        ("Grep", {"path": "@T@/.agent"}), ("Grep", {"path": "@T@/.agent/.local"}), ("Grep", {"path": "@T@/.agent/.local/plugins/"}), ("Grep", {"path": "@T@", "glob": ".AGENT"}),
        ("Grep", {"path": "@T@/sub/.agent"}), ("Grep", {"path": "@T@", "glob": "*"}), ("Grep", {"path": "@T@", "glob": "**/*"}), ("Grep", {"path": "@T@", "glob": "**"}),
        ("Grep", {"path": "@T@", "glob": ".agent/**"}), ("Grep", {"path": "@T@", "glob": "*.py .agent/**"}), ("Grep", {"path": "@T@", "glob": "*.py,.local"}),
        ("Grep", {"path": "@T@", "glob": "{src,.agent}/**"}), ("Grep", {"path": "@T@", "glob": "**/plugins"}), ("Grep", {"path": "@T@", "glob": "/.agent/.local"}),
        ("Grep", {"path": "@T@", "glob": ".agen[t]"}), ("Grep", {"path": "@T@", "glob": ".agen?"}), ("Grep", {"path": "@T@", "glob": "\\.agent"}), ("Grep", {"path": "@T@", "glob": ".AGENT/*"}),
        ("Grep", {"path": "@T@/sub", "glob": "*"}), ("Grep", {"path": "@T@", "glob": 3}), ("Grep", {"path": "@T@", "glob": "{a..b,*}"}), ("Grep", {"path": "@T@", "glob": "{.agent}/**"}), ("Grep", {"path": "@T@", "glob": "{{x,.agent}}/**"}), ("Grep", {"glob": "*"}),
        ("Glob", {"pattern": "**/*.md", "path": "@T@/.agent"}), ("Glob", {"pattern": ".agent/**"}), ("Glob", {"pattern": "@T@/.agent/.local/**"}),
    )
    ALLOWED = (
        ("Grep", {"path": "@T@"}), ("Grep", {}), ("Grep", {"path": "@T@", "glob": "*.py"}), ("Grep", {"path": "@T@", "glob": "**/*.{js,ts}"}), ("Grep", {"path": "@T@", "glob": "src/**"}),
        ("Grep", {"path": "@T@", "glob": "!.agent/**"}), ("Grep", {"path": "@T@", "glob": ""}), ("Grep", {"path": "@T@/src", "glob": "*"}), ("Grep", {"path": "@T@", "glob": "*.md"}),
        ("Grep", {"path": "@T@/src/.agent", "glob": "*"}), ("Glob", {"pattern": "**/*.md", "path": "@T@"}), ("Glob", {"pattern": "*.py"}), ("Read", {"file_path": "@T@/.agent/tools.md"}),
    )

    SELECTS = (
        ("*", True), ("**", True), ("**/*", True), (".agent", True), (".agent/", True), ("/.agent", True), (".local", True), ("/.local", False), ("plugins", True),
        (".agent/**", True), (".agent/*", True), ("**/.local/**", True), ("**/plugins", True), (".agent/**/anaguma", True), (".agent/**/x", False), ("*/*/*", True),
        (".a?ent", True), (".agent/.local/plugins/anaguma/app", False), (".agent/.local/plugins/anaguma/**", False),
        ("*.py", False), ("**/*.py", False), ("src/**", False), ("agent", False), (".agent2", False), ("*/", True), ("/", False), ("", False), ("a**a", True), (".agent**", True),
        (".agent/**/", True), ("*?*?*?*?*?*?*?*?", False),
    )

    def places(self, body):
        """在庫が書く、入れ子の置き場所の一覧（body が文字列なら、そのまま書く）"""
        folder = os.path.join(self.work, "tmp")
        safe_io.ensure_dir(folder, self.roots)
        with open(os.path.join(folder, names.OWN_PLACES_FILE), "w", encoding="utf-8") as handle:
            handle.write(body if isinstance(body, str) else json.dumps({"schema": names.OWN_PLACES_SCHEMA, "run_id": RUN, "places": body}))

    def test_places_of_nested_repositories(self):
        """置き場所が、対象の中の別のリポジトリにだけあるとき: 在庫の一覧から、そこへ降りる glob を止める。ほかの所を選ぶ glob は通す"""
        self.open_window()
        nested = "sub/deep/.agent/.local/plugins/anaguma"
        os.makedirs(os.path.join(self.target, *nested.split("/"), "app"))
        denied = ("*", "**", "**/*", "**/.local/**", ".local", "sub/**", "*/*/.agent/**", "sub/deep/.agent/.local", "sub/deep/*", "SUB/**")
        allowed = ("*.py", "src/**", "sub", "sub/deep", "deep", ".agent/**", "/.agent/.local", "*/.agent/**", "sub/deep/.agent/.local/plugins/anaguma/app")

        def rows(globs, path="@T@"):
            return [("Grep", {"path": path, "glob": item}) for item in globs]

        no, yes = (2, "deny.agent_read_scope"), (0, "allow.fast")
        # 一覧がまだ無ければ（在庫の前。サブエージェントはまだ動かない）、glob つきの Grep を止める
        self.check(rows(("*.py", "sub/**")), no)
        self.places([nested])
        self.check(rows(denied), no)
        self.check(rows(allowed), yes)
        self.check(rows(("*", "deep/**", "deep/.agent/**"), "@T@/sub"), no)
        self.check(rows(("*",), "@T@/src") + [("Grep", {"path": "@T@"}), ("Grep", {"path": "@T@/sub/deep"}), ("Glob", {"pattern": "**/*.md"})], yes)
        self.check([("Grep", {"path": "@T@/sub/deep/.agent"}), ("Glob", {"pattern": "sub/deep/.agent/**"})], no)
        # 一覧にあっても、もう無い所は見ない。一覧を読めなければ、glob つきの Grep を止める
        self.places(["gone/.agent/.local/plugins/anaguma"])
        self.check(rows(("*",)), yes)
        for broken in ("{", "[]", '{"schema": "bb.own-places/9", "places": []}', '{"schema": "bb.own-places/1", "places": [3]}'):
            self.places(broken)
            self.check(rows(("*.py",)), no)
            self.check([("Grep", {"path": "@T@"}), ("Glob", {"pattern": "*.py"})], yes)

    def test_selects(self):
        """Grep の glob の 1 つの式が、置き場所かその途中のフォルダを選ぶか"""
        for pattern, expected in self.SELECTS:
            with self.subTest(pattern=pattern):
                self.assertEqual(guard._glob_selects(pattern, names.OUTPUT_ROOT_SLASH), expected)

    def test_globs_that_cannot_be_read(self):
        """ripgrep と同じに読めない書き方（文字の組・逃がし・Windows の区切り・閉じない波括弧）は、決めずに止める。分け方は空白（JS の
        trim と同じ文字）と、波括弧の外のカンマ"""
        for value in ("{[{],*}", "{[.,]local,*.md}", "[{],*", "[!]a]local *.md", "**\\*", "\\.agent", "*.[jt]s", "{a,*", "a},*", "*.py}{", "x" * 5000, "a\nb", None, 3):
            with self.subTest(value=str(value)[:20]):
                self.assertIsNone(guard._grep_globs(value))
        rows = (
            ("*.py", ["*.py"]), ("*.py *.md", ["*.md", "*.py"]), ("*.py,*.md", ["*.md", "*.py"]), ("a\ufeff*", ["*", "a"]), ("a\u3000*", ["*", "a"]), ("*.{js,ts}", ["*.js", "*.ts"]),
            ("{a}/**", ["a/**"]), ("{a,b},*", ["*", "a", "b"]), (" , ", []),
        )
        for value, expected in rows:
            with self.subTest(value=value):
                self.assertEqual(sorted(guard._grep_globs(value)), expected)

    def test_long_patterns_do_not_hang(self):
        """後戻りの多い書き方の長い式でも、すぐ決まる（時間切れで検査を抜けられない）"""
        os.makedirs(os.path.join(self.target, *names.OUTPUT_ROOT_RELATIVE, "app"))
        self.open_window()
        self.places([])
        rows = ("**?" * 1300 + "z", "*?" * 14 + "z", "**/?" * 9 + "z", "{" + ",".join("**?**?**?**?**?**?**?**?**?%dz" % n for n in range(120)) + "}", "x?*" * 1000)
        for pattern in rows:
            with self.subTest(pattern=pattern[:40]):
                start = time.monotonic()
                decision = self.decide("Grep", {"pattern": "x", "path": self.fill("@T@"), "glob": pattern})
                self.assertLess(time.monotonic() - start, 5)
                self.assertEqual(decision.code, "allow.fast")

    def check(self, rows, expected):
        for tool, given in rows:
            with self.subTest(tool=tool, given=given):
                tool_input = dict({"pattern": "x"} if tool == "Grep" else {}, **self.fill(given))
                decision = self.decide(tool, tool_input)
                self.assertEqual((decision.exit_code, decision.code), expected)
                if decision.exit_code:
                    self.assert_scope_denied(decision)

    def test_rows(self):
        self.open_window()
        self.places([])
        os.makedirs(os.path.join(self.target, "src", ".agent"))
        os.makedirs(os.path.join(self.target, "sub"))
        allowed, denied = (0, "allow.fast"), (2, "deny.agent_read_scope")
        # 置き場所が無ければ、途中のフォルダを起点にしても、glob を付けても止めない（中に読んではいけない物が無い）
        self.check(self.DENIED[:9], allowed)
        for folder in (self.target, os.path.join(self.target, "sub")):
            os.makedirs(os.path.join(folder, *names.OUTPUT_ROOT_RELATIVE, "app", "consents"))
        self.check(self.DENIED, denied)
        self.check(self.ALLOWED, allowed)
        # 起点の大文字小文字の違う綴りは、同じフォルダを指す所（大文字小文字を区別しない所）でだけ止める
        same = os.path.exists(os.path.join(self.target, ".AGENT"))
        self.check([("Grep", {"path": "@T@/.AGENT/.local"})], denied if same else allowed)
        # メインの会話の読み取りは、この範囲の確かめの外
        self.assertEqual(self.decide("Grep", {"pattern": "x", "path": self.fill("@T@/.agent")}, agent=False).code, "allow.fast")


class AgentScopeTable(ScopeBase):
    def test_ld131_rows(self):
        self.open_window()
        table = load_table("ld131_agent_read_scope.json")
        self.assertGreaterEqual(len(table["rows"]), 86)
        self.assertTrue(os.path.isfile(GATE), "関門の文書が無い")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                spec = self.fill(row["input"])
                cwd = spec.get("cwd", safe_io.to_slash(self.target))
                before = len(self.log_lines())
                decision = self.decide(spec["tool"], spec["tool_input"], cwd, spec.get("agent", True))
                # expect_posix: Windows でない OS では、LD-88 の段（LD-105 の補い。波括弧の選択肢の ..）が範囲の確かめより先に止める行
                expect = row["expect_posix"] if not WINDOWS and "expect_posix" in row else row["expect"]
                self.assertEqual((decision.exit_code, decision.code), (expect["exit"], expect["code"]))
                logged = self.log_lines()
                self.assertEqual(len(logged), before + 1)
                self.assertEqual(logged[-1]["code"], expect["code"])
                if expect["code"] == "deny.agent_read_scope":
                    self.assert_scope_denied(decision)
                elif expect["exit"] == 2:
                    # 停止ファイルの行は、送信の恐れのある止め（ネットワークの場所の綴りなど）と判定の失敗だけに足す
                    self.assertEqual(len(decision.lines), 2 if guard.shows_stop_line(expect["code"]) else 1)
                    self.assertIn(guard.REASONS[expect["code"]], decision.lines[0])
                else:
                    self.assertEqual(decision.lines, [])

    def test_rows_cover_each_tool_and_both_callers(self):
        # 表の形の確かめ: 3 つの道具のそれぞれに、通す行・止める行・agent_id の無い行がある
        rows = load_table("ld131_agent_read_scope.json")["rows"]
        for tool in guard.AGENT_READ_TOOLS:
            with self.subTest(tool=tool):
                mine = [row for row in rows if row["input"]["tool"] == tool]
                self.assertTrue(any(row["expect"]["code"] == "allow.fast" and row["input"].get("agent", True) for row in mine))
                self.assertTrue(any(row["expect"]["code"] == "deny.agent_read_scope" for row in mine))
                self.assertTrue(any(row["input"].get("agent", True) is False for row in mine))


class AgentScopeDirect(ScopeBase):
    def test_target_missing_stops_agent_reads(self):
        # target_realpath が無い（B05 の前）ときは、対象の中も作業フォルダの中も止める。agent_id の無い呼び出しは今のまま
        self.open_window(target=False)
        for tool, tool_input in (("Read", {"file_path": safe_io.to_slash(os.path.join(self.target, "src", "a.py"))}),
                                 ("Read", {"file_path": safe_io.to_slash(os.path.join(self.work, "packets", "p1.json"))}),
                                 ("Grep", {"pattern": "x"}), ("Glob", {"pattern": "**/*.py"})):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assert_scope_denied(self.decide(tool, tool_input))
                self.assertEqual(self.decide(tool, tool_input, agent=False).code, "allow.fast")

    def test_agent_id_forms(self):
        # 最上位の agent_id が null でなければサブエージェントの呼び出し（空の文字列・形の違う値も止める側）。null と、tool_input の中の
        # 鍵（モデルが書ける）は agent_id の無い呼び出し
        self.open_window()
        outside = {"file_path": safe_io.to_slash(os.path.join(self.other, "report.md"))}
        cwd = safe_io.to_slash(self.target)
        for value in ("a1", "", 7, True, ["a"], {"x": 1}):
            with self.subTest(agent_id=value):
                raw = hook_input("Read", outside, cwd, agent=False, agent_id=value)
                self.assert_scope_denied(guard.decide_window(raw, SID, self.deps, ROOT, self.allow))
        raw = hook_input("Read", outside, cwd, agent=False, agent_id=None, agent_type=None)
        self.assertEqual(guard.decide_window(raw, SID, self.deps, ROOT, self.allow).code, "allow.fast")
        nested = dict(outside, agent_id="a1")
        self.assertEqual(self.decide("Read", nested, agent=False).code, "allow.fast")
        self.assertTrue(guard.subagent_call({"agent_id": "a"}))
        self.assertFalse(guard.subagent_call({"agent_type": "x"}))
        self.assertFalse(guard.subagent_call({"tool_input": {"agent_id": "a"}}))
        self.assertFalse(guard.subagent_call(None))

    def test_other_fast_tools_are_not_scoped(self):
        # 範囲を見るのは Read・Grep・Glob だけ（ToolSearch などはパスを持たない）
        self.open_window()
        for tool, tool_input in (("ToolSearch", {"query": "select:Read"}), ("TaskStop", {"task_id": "t"}), ("SubagentHandback", {"message": "m"})):
            with self.subTest(tool=tool):
                self.assertEqual(self.decide(tool, tool_input).code, "allow.fast")

    def test_tilde_values(self):
        # ~ で始まる値は、Windows でない OS では LD-107 の (4) の文字列の検査が止め（deny.network_path）、Windows では範囲の判定が止める
        # （Claude Code が ~ を展開するかを確かめていない）
        self.open_window()
        expected = "deny.agent_read_scope" if netspell.WINDOWS else "deny.network_path"
        for tool, tool_input in (("Read", {"file_path": "~/.ssh/id_rsa"}), ("Grep", {"pattern": "x", "path": "~"}),
                                 ("Glob", {"pattern": "~/*"}), ("Glob", {"pattern": "*", "path": "~/x"})):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self.decide(tool, tool_input).code, expected)
        # 名前の途中の ~ は対象の中の名前
        self.assertEqual(self.decide("Read", {"file_path": "src/a~b.py"}).code, "allow.fast")

    def test_network_spellings_do_not_touch_the_filesystem(self):
        # LD-88: ネットワークの綴りは、範囲の判定（realpath）より前に文字列で止める。cwd がネットワークの綴りのときの相対の値も、
        # 結んだ綴りを文字列で止める（realpath を呼ばない）
        self.open_window()
        unc = "\\\\attacker.example\\s"
        rows = (
            ("Read", {"file_path": unc + "\\x"}, safe_io.to_slash(self.target), "deny.network_path", unc),
            ("Glob", {"pattern": "*", "path": "//attacker.example/s"}, safe_io.to_slash(self.target), "deny.network_path", "//attacker.example"),
            ("Read", {"file_path": "a.py"}, unc, "deny.agent_read_scope", unc),
            ("Grep", {"pattern": "x"}, "//attacker.example/s", "deny.agent_read_scope", "//attacker.example"),
            ("Glob", {"pattern": "*.py"}, "//attacker.example/s", "deny.agent_read_scope", "//attacker.example"),
        )
        for tool, tool_input, cwd, code, prefix in rows:
            with self.subTest(tool=tool, tool_input=tool_input, cwd=cwd):
                with forbid_fs(prefix) as calls:
                    decision = self.decide(tool, tool_input, cwd)
                self.assertEqual(calls, [])
                self.assertEqual(decision.code, code)

    def test_outside_paths_are_not_resolved(self):
        # 字句どおりに整えた綴りが対象と作業フォルダの外なら、realpath を呼ばずに止める（外の綴りでファイルシステムに触れない）
        self.open_window()
        outside = safe_io.to_slash(os.path.join(self.other, "report.md"))
        with forbid_fs(safe_io.to_slash(self.other)) as calls:
            decision = self.decide("Read", {"file_path": outside})
        self.assertEqual(calls, [])
        self.assert_scope_denied(decision)

    def test_decisions_are_logged(self):
        self.open_window()
        self.decide("Read", {"file_path": safe_io.to_slash(os.path.join(self.other, "report.md"))})
        line = self.log_lines()[-1]
        self.assertEqual((line["tool"], line["decision"], line["code"]), ("Read", "deny", "deny.agent_read_scope"))
        self.assertNotIn(safe_io.to_slash(self.other), json.dumps(line, ensure_ascii=False))

    @unittest.skipUnless(WINDOWS, "環境: Windows の綴り（ドライブ文字だけの相対・区切り 1 つで始まる形）は Windows だけ")
    def test_windows_drive_forms(self):
        self.open_window()
        drive = os.path.splitdrive(self.target)[0]
        # ドライブ文字だけの相対（C:x）はどの cwd と結ぶかが決まらないので止める
        self.assert_scope_denied(self.decide("Read", {"file_path": drive + "src\\a.py"}))
        self.assert_scope_denied(self.decide("Glob", {"pattern": drive + "*.py"}))
        # 区切り 1 つで始まる形はドライブの根から（対象の外）
        self.assert_scope_denied(self.decide("Read", {"file_path": "\\Windows\\win.ini"}))
        self.assert_scope_denied(self.decide("Glob", {"pattern": "\\*", "path": safe_io.to_slash(self.target)}))
        # 区切りの \ と / の混在・大文字小文字の違いは同じ場所
        mixed = self.target.replace("\\", "/").upper() + "\\src/a.py"
        self.assertEqual(self.decide("Read", {"file_path": mixed}).code, "allow.fast")
        self.assertEqual(self.decide("Glob", {"pattern": "src\\*.py", "path": self.target}).code, "allow.fast")

    def test_helpers(self):
        windows = WINDOWS
        self.assertIsNone(guard._brace_expansions("{" * (guard.BRACE_DEPTH_MAX + 1) + "a,b" + "}" * (guard.BRACE_DEPTH_MAX + 1)))
        self.assertIsNone(guard._brace_expansions("{a,b}" * 9))
        self.assertEqual(sorted(guard._brace_expansions("x{a,b{c,d}}y")), ["xay", "xbcy", "xbdy"])
        self.assertEqual(guard._brace_expansions("{a}"), ["{a}"])
        self.assertIsNone(guard._brace_expansions("{.,{..,x}}"))
        self.assertEqual(guard._glob_start("a/b@(c)", False), 3)
        self.assertEqual(guard._glob_start("a/b(c)", False), 6)
        self.assertEqual(guard._glob_start("a\\b", True), 1)
        self.assertEqual(guard._glob_start("a\\b", False), 3)
        self.assertIsNone(guard._glob_folder("/x/*/..", False))
        self.assertIsNone(guard.agent_read_texts("Read", {"file_path": "a" * (guard.SCOPE_TEXT_MAX + 1)}, safe_io.to_slash(self.target), windows))
        self.assertIsNone(guard.agent_read_texts("Read", {"file_path": "a" + chr(1)}, safe_io.to_slash(self.target), windows))
        self.assertIsNone(guard.agent_read_texts("Grep", {"pattern": "x", "path": 7}, safe_io.to_slash(self.target), windows))
        self.assertIsNone(guard.agent_read_texts("Bash", {"command": "x"}, safe_io.to_slash(self.target), windows))
        self.assertFalse(guard.agent_read_ok("Read", {"file_path": "a.py"}, safe_io.to_slash(self.target), None))
        self.assertFalse(guard.agent_read_ok("Read", {"file_path": "a.py"}, safe_io.to_slash(self.target), {"target_realpath": "//h/s", "work": {"root": safe_io.to_slash(self.work)}}))


class AgentScopeLinks(ScopeBase):
    """リンク・junction で対象と作業フォルダの外へ出る読み取りを止める（realpath の後で包含を見る）。中に留まるリンクは通す"""

    def check_links(self, out_link, in_link):
        self.open_window()
        target = safe_io.to_slash(self.target)
        name_out = os.path.basename(out_link)
        name_in = os.path.basename(in_link)
        rows = (
            ("Read", {"file_path": target + "/" + name_out + "/report.md"}, "deny.agent_read_scope"),
            ("Read", {"file_path": name_out + "/report.md"}, "deny.agent_read_scope"),
            ("Grep", {"pattern": "x", "path": target + "/" + name_out}, "deny.agent_read_scope"),
            ("Glob", {"pattern": name_out + "/*", "path": target}, "deny.agent_read_scope"),
            ("Glob", {"pattern": "*.md", "path": target + "/" + name_out}, "deny.agent_read_scope"),
            ("Read", {"file_path": target + "/" + name_in + "/a.py"}, "allow.fast"),
            ("Glob", {"pattern": name_in + "/*.py", "path": target}, "allow.fast"),
        )
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, tool_input=tool_input):
                decision = self.decide(tool, tool_input)
                self.assertEqual(decision.code, code)
                if code != "allow.fast":
                    self.assert_scope_denied(decision)
        # agent_id の無い呼び出しは今のまま（リンクの下も範囲で縛らない）
        self.assertEqual(self.decide("Read", {"file_path": target + "/" + name_out + "/report.md"}, agent=False).code, "allow.fast")

    def test_link_to_the_own_output_folder(self):
        """対象の中の別の名前のリンクから、報告書と承諾の置き場所を読む形も止める（実体パスで見る）"""
        own = os.path.join(self.target, *(".agent", ".local", "plugins", "anaguma", "app"))
        os.makedirs(own)
        link = os.path.join(self.target, "docs")
        (require_junction if WINDOWS else require_dir_link)(self, own, link)
        self.links.append(link)
        self.open_window()
        self.assert_scope_denied(self.decide("Read", {"file_path": safe_io.to_slash(link) + "/consents/consent.json"}))
        self.assert_scope_denied(self.decide("Glob", {"pattern": "docs/*"}))

    def test_posix_symlink(self):
        out_link = os.path.join(self.target, "link-out")
        in_link = os.path.join(self.target, "link-in")
        require_dir_link(self, self.other, out_link)
        self.links.append(out_link)
        require_dir_link(self, os.path.join(self.target, "src"), in_link)
        self.links.append(in_link)
        self.check_links(out_link, in_link)
        # ファイルのリンクで外へ出る形と、作業フォルダの中のリンクで外へ出る形
        file_link = os.path.join(self.target, "secret.txt")
        os.symlink(os.path.join(self.other, "report.md"), file_link)
        self.links.append(file_link)
        self.assert_scope_denied(self.decide("Read", {"file_path": safe_io.to_slash(file_link)}))
        work_link = os.path.join(self.work, "workspace", "lnk")
        os.symlink(self.other, work_link, target_is_directory=True)
        self.links.append(work_link)
        self.assert_scope_denied(self.decide("Read", {"file_path": safe_io.to_slash(work_link) + "/report.md"}))

    @unittest.skipUnless(WINDOWS, "環境: junction は Windows だけ")
    def test_windows_junction(self):
        out_link = os.path.join(self.target, "j-out")
        in_link = os.path.join(self.target, "j-in")
        require_junction(self, self.other, out_link)
        self.links.append(out_link)
        require_junction(self, os.path.join(self.target, "src"), in_link)
        self.links.append(in_link)
        self.check_links(out_link, in_link)
        work_link = os.path.join(self.work, "workspace", "j")
        require_junction(self, self.other, work_link)
        self.links.append(work_link)
        self.assert_scope_denied(self.decide("Read", {"file_path": safe_io.to_slash(work_link) + "/report.md"}))


class GateLinks(ScopeBase):
    """H-2 の例外（関門の文書。メインの決定）: 実体パスの完全一致で決める。対象の外に置いた、関門の文書（のフォルダ）を指すリンクを通して
    名前が gate.md の綴りを読む形は通し、同じ名前の別のファイル・別のファイルを指す gate.md の名前のリンク・ほかの名前のリンク・フォルダは
    止める。リンクは試験の後に、リンクそのものだけを外す（先の実物のプラグインに触れない）"""

    def gate_rows(self, folder):
        return (
            ("Read", {"file_path": folder + "/gate.md"}, "allow.fast"),
            ("Read", {"file_path": folder + "/agent-output.md"}, "deny.agent_read_scope"),
            ("Read", {"file_path": folder + "/CLAUDE.md"}, "deny.agent_read_scope"),
            ("Grep", {"pattern": "x", "path": folder}, "deny.agent_read_scope"),
            ("Glob", {"pattern": "*.md", "path": folder}, "deny.agent_read_scope"),
            ("Glob", {"pattern": "**/*", "path": folder}, "deny.agent_read_scope"),
        )

    def check(self, rows):
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, tool_input=tool_input):
                decision = self.decide(tool, tool_input)
                self.assertEqual(decision.code, code)
                if code != "allow.fast":
                    self.assert_scope_denied(decision)

    @unittest.skipUnless(WINDOWS, "環境: junction は Windows だけ")
    def test_windows_junction_to_gate_folder(self):
        self.open_window()
        link = os.path.join(self.other, "vj")
        require_junction(self, os.path.dirname(os.path.realpath(GATE)), link)
        self.links.append(link)
        self.check(self.gate_rows(safe_io.to_slash(link)))

    def test_posix_symlinks(self):
        self.open_window()
        folder = os.path.join(self.other, "vd")
        require_dir_link(self, os.path.dirname(os.path.realpath(GATE)), folder)
        self.links.append(folder)
        self.check(self.gate_rows(safe_io.to_slash(folder)))
        # ファイルのリンク: 名前が gate.md で関門の文書を指すものは通し、ほかの名前のリンク（解かずに止める）と、gate.md の名前で別の
        # ファイルを指すリンクは止める
        same = os.path.join(self.other, "gate.md")
        renamed = os.path.join(self.other, "gate-copy.md")
        wrong_folder = os.path.join(self.other, "w")
        os.makedirs(wrong_folder)
        wrong = os.path.join(wrong_folder, "gate.md")
        for link, source in ((same, GATE), (renamed, GATE), (wrong, os.path.join(self.other, "report.md"))):
            os.symlink(os.path.realpath(source), link)
            self.links.append(link)
        self.check((
            ("Read", {"file_path": safe_io.to_slash(same)}, "allow.fast"),
            ("Read", {"file_path": safe_io.to_slash(renamed)}, "deny.agent_read_scope"),
            ("Read", {"file_path": safe_io.to_slash(wrong)}, "deny.agent_read_scope"),
        ))

    def test_same_name_elsewhere(self):
        # 同じ名前の別のファイル（対象の外・ほかの顧客のフォルダ）は止める。対象の中の gate.md は対象のファイルとして通す
        self.open_window()
        fake_folder = os.path.join(self.other, "references", "verify")
        os.makedirs(fake_folder)
        inner_folder = os.path.join(self.target, "docs")
        os.makedirs(inner_folder)
        for folder in (fake_folder, inner_folder):
            with open(os.path.join(folder, "gate.md"), "w", encoding="utf-8") as handle:
                handle.write("not the gate\n")
        self.check((
            ("Read", {"file_path": safe_io.to_slash(os.path.join(fake_folder, "gate.md"))}, "deny.agent_read_scope"),
            ("Read", {"file_path": safe_io.to_slash(os.path.join(inner_folder, "gate.md"))}, "allow.fast"),
        ))

    def test_plugin_root_through_link(self):
        # フックの plugin_root がリンク（Windows は junction）を通る綴りでも、根を実体パスに解いてから関門の文書の綴りを作る（実体パスの
        # 関門の文書を通し、同じフォルダのほかのファイルは止める）
        self.open_window()
        link = os.path.join(self.tmp, "plugin-link")
        if WINDOWS:
            require_junction(self, os.path.realpath(ROOT), link)
        else:
            require_dir_link(self, os.path.realpath(ROOT), link)
        self.links.append(link)
        cwd = safe_io.to_slash(self.target)
        for path, code in ((GATE, "allow.fast"), (ROOT + "/references/verify/agent-output.md", "deny.agent_read_scope")):
            with self.subTest(path=path):
                raw = hook_input("Read", {"file_path": path}, cwd)
                self.assertEqual(guard.decide_window(raw, SID, self.deps, safe_io.to_slash(link), self.allow).code, code)

    def test_unusable_plugin_root(self):
        # plugin_root が無い・ネットワークの綴り・相対のときは例外を使わない（関門の文書も止める。ネットワークの綴りの根を realpath で
        # 解かない）。錨のある段は今のまま（test_hooks_split_window の InWindow.test_agent_reads_are_stopped）
        self.open_window()
        raw = hook_input("Read", {"file_path": GATE}, safe_io.to_slash(self.target))
        for root in (None, "//attacker.example/s/plug", "\\\\attacker.example\\s\\plug", "plug", ""):
            with self.subTest(root=root):
                with forbid_fs("//attacker.example") as calls:
                    decision = guard.decide_window(raw, SID, self.deps, root, self.allow)
                self.assertEqual(calls, [])
                self.assert_scope_denied(decision)
        self.assertIsNone(guard._gate_real("//attacker.example/s", WINDOWS))
        self.assertEqual(os.path.normcase(guard._gate_real(ROOT, WINDOWS)), os.path.normcase(os.path.realpath(GATE)))


def compact(tool, tool_input, agent_key='"agent_id":"a1",', cwd="C:/t"):
    """Claude Code と同じく区切りに空白を入れない JSON。agent_key は permission_mode の後に入れる綴り（空ならメインのモデル）"""
    body = json.dumps(tool_input, ensure_ascii=False, separators=(",", ":"))
    return ('{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","permission_mode":"default",%s"hook_event_name":"PreToolUse",'
            '"tool_name":"%s","tool_input":%s,"tool_use_id":"t"}' % (SID, cwd, agent_key, tool, body))


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class AgentFastParity(ScopeBase):
    """bash の段（guard_fast_ok）は "agent_id" の鍵の形がある Read・Grep・Glob を高速経路で通さない。通すものは python の段
    （decide_window）も通す"""

    def rows(self):
        target = safe_io.to_slash(self.target)
        outside = safe_io.to_slash(os.path.join(self.other, "report.md"))
        inputs = (("Read", {"file_path": target + "/src/a.py"}), ("Read", {"file_path": outside}), ("Grep", {"pattern": "x", "path": target}),
                  ("Grep", {"pattern": "x"}), ("Glob", {"pattern": "**/*.py"}), ("Glob", {"pattern": "*", "path": safe_io.to_slash(self.other)}))
        rows = []
        for tool, tool_input in inputs:
            for name, key in (("plain", '"agent_id":"a1",'), ("spaces", '"agent_id" : "a1" ,'), ("tab", '"agent_id"\t:"a1",'),
                              ("null", '"agent_id":null,'), ("empty", '"agent_id":"",')):
                rows.append(("%s-%s-%s" % (tool, name, tool_input), compact(tool, tool_input, key, target), "no"))
            # 入れ子の鍵の形も回す（python の段は最上位だけを見るので、メインのモデルの呼び出しとして通す）
            nested = dict(tool_input, agent_id="a1")
            rows.append(("%s-nested-%s" % (tool, tool_input), compact(tool, nested, "", target), "no"))
            # 値の文字列の中の綴り（JSON の \" の逃がし）は鍵でない（メインのモデルの呼び出しは今のまま高速経路）
            mention = dict(tool_input)
            mention["pattern" if tool != "Read" else "x"] = '"agent_id":"a1"'
            rows.append(("%s-mention-%s" % (tool, tool_input), compact(tool, mention, "", target), None))
            rows.append(("%s-main-%s" % (tool, tool_input), compact(tool, tool_input, "", target), None))
        # 高速許可のほかの道具は、agent_id があっても guard_fast_ok は通す（範囲を見るのは Read・Grep・Glob だけ。診断区間の中の段は、印の期限の
        # 内と確かめてから通す。WindowFastDeferral）
        rows.append(("toolsearch-agent", compact("ToolSearch", {"query": "x"}, '"agent_id":"a1",', target), "yes"))
        return rows

    def test_bash_routes_agent_reads(self):
        self.open_window()
        rows = self.rows()
        body = ('OSTYPE=%s\nwhile IFS= read -r h; do GUARD_HEAD=$h; GUARD_COMPLETE=1; GUARD_MALFORMED=; guard_head_tool; '
                'if guard_fast_ok; then echo yes; else echo no; fi; done') % ("msys" if WINDOWS else "linux-gnu")
        lines = run_bash(body, [raw for _name, raw, _want in rows])
        self.assertEqual(len(lines), len(rows))
        for (name, raw, want), line in zip(rows, lines):
            with self.subTest(row=name):
                if want is not None:
                    self.assertEqual(line, want)
                decision = guard.decide_window(raw.encode("utf-8"), SID, self.deps, ROOT, self.allow)
                if line == "yes":
                    self.assertEqual(decision.exit_code, 0, "bash の段だけが通した: " + decision.code)
        # 対照: 鍵の形（"agent_id" と :）が無い・逃がされた綴りは当たらない。鍵の形は空白を挟んでも当たる
        probe = 'while IFS= read -r h; do GUARD_HEAD=$h; if guard_agent_key; then echo yes; else echo no; fi; done'
        samples = ('{"a":"x","agent_id":"y"}', '{"agent_id" :1}', '{"x":{"agent_id":1}}', '{"a":"\\"agent_id\\":1"}', '{"a":"agent_id"}',
                   '{"agent_ids":1}', '{"my_agent_id":1}', '{"agent_id"}')
        self.assertEqual(run_bash(probe, list(samples)), ["yes", "yes", "yes", "no", "no", "no", "no", "no"])


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class WindowFastDeferral(ScopeBase):
    """L-1（LD-131 の補い）: guard.sh の診断区間の段（guard_in_window）は、"agent_id" の鍵の形がある入力と、全体が先頭 4 KB に収まらない入力を、
    高速許可の道具でもすぐには通さず、印の期限の内と確かめてから通す。期限切れの印と封印のときは封印のモードで止める（期限を見る前に
    通すと、診断区間を終えた後も動くサブエージェントの呼び出しが封印のモードの判定に届かない）。python の段は動かさない（記録した python は無い）"""

    def run_window(self, rows, created_offset, sealed):
        now = int(time.time())
        self.clock.t = float(now + created_offset)
        self.open_window()
        if sealed:
            window.create_seal(self.deps, SID, RUN)
        marker = safe_io.to_slash(paths.window_path(self.deps, SID))
        body = (
            "OSTYPE=%s\nguard_launch_ok() { return 0; }\nGUARD_SID='%s'\nGUARD_BASE='%s'\nGUARD_SEAL='%s'\n"
            'while IFS= read -r h; do e=$(mktemp); ( GUARD_HEAD=${h:0:$GUARD_HEAD_MAX}; GUARD_COMPLETE=; [ "${#h}" -lt "$GUARD_HEAD_MAX" ] && GUARD_COMPLETE=1; '
            "GUARD_MALFORMED=; guard_in_window '%s' ) >/dev/null 2>\"$e\"; rc=$?; err=; IFS= read -r -d '' err <\"$e\"; rm -f \"$e\"; "
            'case $err in *"%s"*) echo "$rc:seal" ;; *) echo "$rc" ;; esac; done'
        ) % ("msys" if WINDOWS else "linux-gnu", SID, safe_io.to_slash(self.home), safe_io.to_slash(paths.seal_path(self.deps, SID)), marker,
             guard.SEAL_LINES[0])
        return run_bash(body, [raw for _name, raw, _want in rows])

    def rows(self):
        target = safe_io.to_slash(self.target)
        agent = '"agent_id":"a1",'
        big = "q" * 5000
        return (
            ("agent-toolsearch", compact("ToolSearch", {"query": "x"}, agent, target)),
            ("agent-handback-big", compact("SubagentHandback", {"message": big}, agent, target)),
            ("main-toolsearch-big", compact("ToolSearch", {"query": big}, "", target)),
            ("main-toolsearch", compact("ToolSearch", {"query": "x"}, "", target)),
            ("main-read", compact("Read", {"file_path": target + "/src/a.py"}, "", target)),
            ("agent-read", compact("Read", {"file_path": target + "/src/a.py"}, agent, target)),
        )

    def check(self, created_offset, sealed, want):
        rows = [(name, raw, None) for name, raw in self.rows()]
        lines = self.run_window(rows, created_offset, sealed)
        self.assertEqual(len(lines), len(rows))
        for (name, _raw, _none), line in zip(rows, lines):
            with self.subTest(row=name, sealed=sealed, created_offset=created_offset):
                self.assertEqual(line, want[name])

    def test_open_window(self):
        # 期限の内: 遅らせた高速経路の道具は通す。サブエージェントの Read は python の段へ（記録した python が無いので止まる。封印の文ではない）
        self.check(-10, False, {"agent-toolsearch": "0", "agent-handback-big": "0", "main-toolsearch-big": "0", "main-toolsearch": "0",
                                "main-read": "0", "agent-read": "2"})

    def test_expired_window_with_seal(self):
        # 期限切れの印と封印: サブエージェントの呼び出しと 4 KB に収まらない入力は封印のモードで止める。メインのモデルの短い入力は今のまま
        self.check(-(window.WINDOW_MAX_S + 100), True, {"agent-toolsearch": "2:seal", "agent-handback-big": "2:seal", "main-toolsearch-big": "2:seal",
                                                         "main-toolsearch": "0", "main-read": "0", "agent-read": "2:seal"})

    def test_expired_window_without_seal(self):
        # 期限切れの印だけ（封印が無い）: 診断区間の外として通す（今のまま）
        self.check(-(window.WINDOW_MAX_S + 100), False, {"agent-toolsearch": "0", "agent-handback-big": "0", "main-toolsearch-big": "0",
                                                          "main-toolsearch": "0", "main-read": "0", "agent-read": "0"})


if __name__ == "__main__":
    unittest.main()
