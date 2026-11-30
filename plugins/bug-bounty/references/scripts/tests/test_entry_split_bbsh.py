# bb.sh の bash の段の Desktop 対応の試験（12-desktop-cowork-design の 3.4.2・3.6・3.8.1、LD-112 の (5)・LD-115・LD-118・LD-120）
# - B01 の --base work: 作業フォルダ W の確かめ（core/paths.work_folder_problems と同じ規則。同じ偽物で bash と python を突き合わせる）
# - B02 以降の作業フォルダの探し（ホーム側の基点・作業ディレクトリの W の基点・両方にあれば止める）
# - クラウドのセッション（CLAUDE_CODE_REMOTE）の SURFACE_UNSUPPORTED・sha256sum か shasum の無い PATH・HOME が空のときの USERPROFILE
# - ENTRY の字句の正規化（. と ..）・起動の部品 bb-start.sh（FT-SF2）・data.entry とフックの CLAUDE_PLUGIN_ROOT の綴りの一致（I-d）
# - setup_venv.sh の hookrun/<run_id> と venv の部品の表示
# - LD-129 の (2)(3): B01 の入口の値の一覧（BB_ENTRYPOINTS）と、--base work の面の表の印（cowork の enabled）での SURFACE_UNSUPPORTED。
#   0.1.0 の実物の表は分かれた形を止めるので、--base work の W の確かめなど分かれた形の bash の段の試験は、印を真にしたプラグインの写し
#   （split_support.shared_split_plugin）の bb.sh で回す（0.2.0 のために残す）
# HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて、利用者のホーム側の基点に触れない。ネットワークは使わない
# 子の環境は envpolicy.child_env の最小の環境なので、CLI の B01 の入口の値（CLAUDE_CODE_ENTRYPOINT=cli）を足して渡す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

import split_support as ss  # noqa: E402
from core import envpolicy, fixedtext, output, paths, plugindigest, reasons, safe_io, schema, surface  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402
from test_entry_bbsh import BASH  # noqa: E402  （Git Bash か POSIX の bash の探し方は bb.sh の試験と同じ）

BB = os.path.join(_SCRIPTS, "entry", "bb.sh")
SETUP = os.path.join(_SCRIPTS, "setup", "setup_venv.sh")
PLUGIN = paths.plugin_root()
STARTS = [os.path.join(PLUGIN, "skills", name, "scripts", "bb-start.sh") for name in ("orchestrator-audit", "maintain-references")]
RUN = "r20261129T010203Z-1a2b3c4d"
NONCE = "0123456789abcdef0123456789abcdef"
REL = (".claude", ".local", "plugins", "bug-bounty")
ENVELOPE_KEYS = ["bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data"]
WORK_START = ["session", "start", "--mode", "audit", "--base", "work"]


def bb_text():
    with open(BB, "r", encoding="utf-8") as handle:
        return handle.read()


def bb_constant(name):
    match = re.search(r"^%s='([^']*)'$" % name, bb_text(), re.M)
    return match.group(1) if match else None


def split_root():
    """分かれた形を有効にしたプラグインの写しのルート（印を真にした試験用の表。LD-129 の (3)）"""
    return ss.shared_split_plugin()


def split_bb():
    """その写しの bb.sh"""
    return os.path.join(split_root(), "references", "scripts", "entry", "bb.sh")


def unsupported(detail):
    """B01 の bash の段の SURFACE_UNSUPPORTED の封筒（細目つき。表示は 3 要素だけ）"""
    stop = reasons.book().stop("SURFACE_UNSUPPORTED", detail=detail)
    return output.envelope("session start", None, 10, stop=stop, reasons=["SURFACE_UNSUPPORTED"], display=reasons.display_lines(stop))


def link_dir(target, link):
    """Windows はシンボリックリンクの代わりに junction（権限が要らない）でフォルダのリンクを作る"""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(target, link)
        return
    os.symlink(target, link, target_is_directory=True)


@unittest.skipIf(BASH is None, "環境: bash が見つからない")
class ShBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-split-sh-"))
        self.home = safe_io.to_slash(os.path.join(self.tmp, "home"))
        os.makedirs(self.home)
        self.home_base = os.path.join(self.home, *REL)
        self.w = os.path.join(self.tmp, "W")
        os.makedirs(os.path.join(self.w, "target"))
        self.w_base = os.path.join(self.w, *REL)
        self.env = envpolicy.child_env()
        self.env["HOME"] = self.home
        self.env["USERPROFILE"] = self.home
        self.env.pop("CLAUDE_CODE_REMOTE", None)
        # LD-129 の (2): B01 は入口の値が一覧に無いと止めるので、CLI の値を渡す（無い・ほかの値の行は EntrypointRule）
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "cli"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_sh(self, script, *args, cwd=None, env=None, timeout=120):
        done = subprocess.run(
            [BASH, script] + list(args),
            cwd=cwd or self.w,
            env=env or self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return done.returncode, done.stdout.splitlines(), done.stderr

    def bb(self, *args, script=BB, cwd=None, env=None, timeout=120):
        code, lines, stderr = self.run_sh(script, *args, cwd=cwd, env=env, timeout=timeout)
        self.assertEqual(len(lines), 1, "標準出力は封筒 1 行だけ: %r %r" % (lines, stderr))
        envelope = json.loads(lines[0])
        self.assertEqual(list(envelope), ENVELOPE_KEYS)
        self.assertEqual((envelope["exit"], envelope["ok"]), (code, code == 0))
        return code, envelope

    def write(self, path, data="x\n"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path


class Forms(ShBase):
    def test_base_work_form(self):
        # LD-129 の (3): 0.1.0 の実物の面の表（cowork の enabled が false）では、形に合う --base work は W の確かめより前に
        # SURFACE_UNSUPPORTED（細目 split）で止まる（今までは W の確かめまで進んだ）
        code, env = self.bb(*WORK_START)
        self.assertEqual((code, env), (10, unsupported("split")))
        # 印を真にした写しでは W の確かめまで進む（開発の木の写しのプラグインは書けるので plugin_writable で止まる）
        code, env = self.bb(*WORK_START, script=split_bb())
        self.assertEqual((code, env["cmd"], env["data"]), (13, "session start", {"work_folder": ["plugin_writable"]}))
        for argv in (["session", "start", "--mode", "audit", "--base"], ["session", "start", "--mode", "audit", "--base", "home"],
                     WORK_START + ["x"], ["session", "start", "--base", "work", "--mode", "audit"], ["session", "start", "--mode", "audit", "--base", "work", "--run", RUN]):
            with self.subTest(argv=argv):
                self.assertEqual(self.bb(*argv)[0], 2)
                self.assertEqual(self.bb(*argv, script=split_bb())[0], 2)
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))
        self.assertFalse(os.path.exists(self.home_base))

    def test_python_forms(self):
        self.assertEqual(dispatch.classify(["session", "start", "--mode", "retest", "--base", "work", "--run", RUN]),
                         ("B01", {"M": "retest", "R": RUN, "BASE": "work"}))
        with self.assertRaises(dispatch.UsageError):
            dispatch.classify(WORK_START)
        # 窓の中の許可形には当たらない（B01 は窓の前の命令）
        allow = guard.load_allowlist()
        command = 'bash "%s/%s" %s' % (safe_io.to_slash(PLUGIN), allow.entry_relative, " ".join(WORK_START))
        self.assertIsNone(guard.match_command(command, safe_io.to_slash(PLUGIN), allow, allow.forms))

    def test_messages_match_python(self):
        self.assertEqual(bb_constant("BB_MSG_W"), dispatch.WORK_FOLDER_MESSAGE)
        self.assertEqual(bb_constant("BB_MSG_W_PLUGIN"), dispatch.PLUGIN_WRITABLE_MESSAGE)
        self.assertEqual(tuple(bb_constant("BB_VCS_MARKERS").split(" ")), paths.VCS_MARKERS)
        self.assertEqual(bb_constant("BB_BASE_REL"), "/".join(REL))
        match = re.search(r"^  for part in (.*); do$", bb_text(), re.M)
        parts = tuple("" if part == "''" else part for part in match.group(1).split(" "))
        self.assertEqual(parts, paths.PLUGIN_READONLY_PARTS)
        self.assertIn("python3-venv", bb_constant("BB_MSG_SETUP"))
        # L-3・L-5 の範囲と上限と文（bash の段と python の段で同じ）
        self.assertEqual(tuple(bb_constant("BB_BASE_SUBDIRS").split(" ")), paths.BASE_SUBDIRS)
        self.assertEqual(tuple(bb_constant("BB_DIGEST_PARTS").split(" ")), plugindigest.DIGEST_PARTS)
        self.assertEqual(int(re.search(r"^BB_TREE_MAX=([0-9]+)$", bb_text(), re.M).group(1)), plugindigest.MAX_FILES)
        self.assertEqual(bb_constant("BB_MSG_BASE_LINK"), dispatch.BASE_LINK_MESSAGE)


class WorkFolderParity(ShBase):
    """bash の段と python の段の W の確かめが、同じ偽物で同じ問題の鍵を返す（分かれた形を有効にした写しの bb.sh で。LD-129 の (3)）"""

    def assert_both(self, key):
        code, env = self.bb(*WORK_START, script=split_bb())
        self.assertEqual((code, env["data"]), (13, {"work_folder": [key]}), env)
        self.assertEqual(env["display"], [dispatch.PLUGIN_WRITABLE_MESSAGE if key == "plugin_writable" else dispatch.WORK_FOLDER_MESSAGE])
        # python の側も同じ鍵（開発の木の写しのプラグインは書けるので、実物の W_OK の確かめのまま）
        found = paths.work_folder_problems(self.w, split_root(), self.home_base)
        self.assertEqual(found[0] if found else None, key)
        # 止めたときは作業フォルダを作らない
        self.assertFalse(os.path.exists(os.path.join(self.w_base, "work")))
        self.assertFalse(os.path.exists(os.path.join(self.home_base, "work")))

    def test_clean_folder_reaches_the_plugin_check(self):
        self.assert_both("plugin_writable")
        for name in (".DS_Store", "desktop.ini", "Thumbs.db"):
            self.write(os.path.join(self.w, name))
        os.makedirs(os.path.join(self.w, ".claude", ".local", "plugins", "other", "x"))
        self.assert_both("plugin_writable")

    def test_rules(self):
        rows = [
            ("root_entry", lambda: self.write(os.path.join(self.w, "notes.txt"))),
            ("root_entry", lambda: os.makedirs(os.path.join(self.w, ".Claude"))),
            ("vcs_marker", lambda: os.makedirs(os.path.join(self.w, ".git"))),
            ("vcs_marker", lambda: self.write(os.path.join(self.w, ".git"), "gitdir: x\n")),
            ("vcs_marker", lambda: self.write(os.path.join(self.tmp, ".hg"))),
            ("vcs_marker", lambda: self.write(os.path.join(self.w, "_FOSSIL_"))),
            ("claude_contents", lambda: self.write(os.path.join(self.w, ".claude", "settings.json"), "{}\n")),
            ("claude_contents", lambda: self.write(os.path.join(self.w, ".claude", "CLAUDE.md"))),
            ("claude_contents", lambda: self.write(os.path.join(self.w, ".claude", ".local", "x.txt"))),
            ("claude_contents", lambda: self.write(os.path.join(self.w, *REL))),
        ]
        for key, make in rows:
            with self.subTest(key=key, make=make):
                make()
                try:
                    self.assert_both(key)
                finally:
                    for name in os.listdir(self.w):
                        if name != "target":
                            path = os.path.join(self.w, name)
                            shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
                    hg = os.path.join(self.tmp, ".hg")
                    if os.path.exists(hg):
                        os.remove(hg)

    def test_links(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        link_dir(outside, os.path.join(self.w, "linked"))
        self.assert_both("root_entry")

    def test_home_overlap(self):
        # W がホームそのもの・ホームが W の下（W の基点がホーム側の基点と重なる）
        os.rmdir(os.path.join(self.w, "target"))
        self.w = self.home
        self.w_base = self.home_base
        self.assert_both("home_overlap")
        self.w = self.tmp
        self.w_base = os.path.join(self.tmp, *REL)
        self.assert_both("home_overlap")


class Remote(ShBase):
    def test_cloud_session_is_stopped_before_work_folders(self):
        expected = unsupported("remote")
        for value in ("true", " TRUE ", "True\n", "\ttrue"):
            with self.subTest(value=value):
                env = dict(self.env, CLAUDE_CODE_REMOTE=value)
                # クラウドの印は、入口の値と分かれた形の印より先に見る（入口の値が一覧に無くても細目は remote）
                for argv, script, extra in ((["session", "start", "--mode", "audit"], BB, {}), (WORK_START, BB, {}), (WORK_START, split_bb(), {}),
                                            (["session", "start", "--mode", "audit"], BB, {"CLAUDE_CODE_ENTRYPOINT": "remote"})):
                    code, envelope = self.bb(*argv, script=script, env=dict(env, **extra))
                    self.assertEqual((code, envelope), (10, expected))
        self.assertFalse(os.path.exists(self.home_base))
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))

    def test_other_values_go_on(self):
        for value in ("false", "", "1", "yes", "truee"):
            with self.subTest(value=value):
                code, env = self.bb(*WORK_START, script=split_bb(), env=dict(self.env, CLAUDE_CODE_REMOTE=value))
                self.assertEqual((code, env["data"]), (13, {"work_folder": ["plugin_writable"]}))

    def test_names_match_the_profiles(self):
        profiles = surface.load_profiles()
        self.assertEqual(profiles.unsupported("remote_env"), "CLAUDE_CODE_REMOTE")
        self.assertEqual(profiles.unsupported("remote_value"), "true")
        self.assertIn("${CLAUDE_CODE_REMOTE-}", bb_text())
        item = reasons.book().get("SURFACE_UNSUPPORTED")
        self.assertEqual((bb_constant("BB_SU_WHAT"), bb_constant("BB_SU_IMPACT"), bb_constant("BB_SU_NEXT")), (item["what"], item["impact"], item["next"]))
        # LD-129 の (2)(3): bash の段の入口の値の一覧と、面の表の印を読む文字の形は、面の表・core/surface と同じ
        self.assertEqual(tuple(bb_constant("BB_ENTRYPOINTS").split(" ")), profiles.host_entrypoints())
        self.assertEqual(bb_constant("BB_RE_SPLIT_ENABLED"), surface.BASH_ENABLED_RE)
        self.assertIn("${CLAUDE_CODE_ENTRYPOINT-}", bb_text())
        # 細目は bash の段の 3 つ（クラウド・入口の値・分かれた形）。python の段の細目もこの中
        self.assertEqual(reasons.book().detail_ids["SURFACE_UNSUPPORTED"], ["remote", "entrypoint", "split"])
        self.assertTrue(set(dispatch.UNSUPPORTED_DETAILS.values()) <= {"entrypoint", "split"})
        for detail in ("remote", "entrypoint", "split"):
            with self.subTest(detail=detail):
                self.assertIn("bb_unsupported %s" % detail, bb_text())


class EntrypointRule(ShBase):
    """LD-129 の (2): B01 は bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が一覧（cli・sdk-cli・claude-desktop）の値と完全に同じときだけ進む。
    無い・空・ほかの値（大文字小文字・前後の空白の違いを含む）は、作業フォルダを作る前に SURFACE_UNSUPPORTED（細目 entrypoint）"""

    STOPPED = (None, "", "claude-vscode", "sdk-ts", "CLI", " cli", "cli ", "Claude-Desktop", "claude-desktop-x", "cowork", "remote", "cli;x")

    def test_unknown_values_stop_before_work_folders(self):
        expected = unsupported("entrypoint")
        for value in self.STOPPED:
            with self.subTest(value=value):
                env = dict(self.env)
                if value is None:
                    env.pop("CLAUDE_CODE_ENTRYPOINT")
                else:
                    env["CLAUDE_CODE_ENTRYPOINT"] = value
                # どの --mode でも、--base work（分かれた形の印より前）でも同じ。全部の形は値が無いときと知らない値で回す
                forms = [["session", "start", "--mode", "audit"]]
                if value in (None, "claude-vscode"):
                    forms += [["session", "start", "--mode", "refresh"], ["session", "start", "--mode", "selftest"], WORK_START]
                for argv in forms:
                    code, envelope = self.bb(*argv, env=env)
                    self.assertEqual((code, envelope), (10, expected), argv)
        self.assertFalse(os.path.exists(self.home_base))
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))

    def test_listed_values_go_on(self):
        # 一覧の値は入口の値の確かめを通る（sha256sum の無い PATH で、その後の確かめの 13 で止まる。--base work は分かれた形の印で止まる）
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        for value in surface.load_profiles().host_entrypoints():
            with self.subTest(value=value):
                env = dict(self.env, CLAUDE_CODE_ENTRYPOINT=value, PATH=empty)
                code, envelope = self.bb("session", "start", "--mode", "audit", env=env)
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
                code, envelope = self.bb(*WORK_START, env=env)
                self.assertEqual((code, envelope), (10, unsupported("split")))
        self.assertFalse(os.path.exists(self.home_base))

    def test_only_session_start_reads_it(self):
        # B02 以降の bash の段は入口の値を見ない（B03 はフックの環境の入口の値で決める）
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        env = dict(self.env)
        env.pop("CLAUDE_CODE_ENTRYPOINT")
        code, envelope = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, env=env)
        self.assertEqual((code, envelope["data"]), (13, {"canary": "executed"}))
        code, envelope = self.bb("window", "close", "--run", RUN, env=env)
        self.assertEqual(code, 0)


class SplitMarker(ShBase):
    """LD-129 の (3): bb.sh の bb_split_enabled は、面の表の cowork の enabled を文字の形（BB_RE_SPLIT_ENABLED）で読み、true のときだけ
    --base work を通す。無い・リンク・形に当たらない・true でないときは止める。bb.sh から関数を取り出し、BB_SCRIPTS を一時フォルダに
    した小さな bash で、python の同じ意味の形（core/surface.PY_ENABLED_RE）と突き合わせる"""

    def setUp(self):
        ShBase.setUp(self)
        self.scripts = os.path.join(self.tmp, "plugin", "references", "scripts")
        os.makedirs(self.scripts)
        self.table = os.path.join(self.tmp, "plugin", "references", "safety", "surface-profiles.json")
        match = re.search(r"^bb_split_enabled\(\) \{\n.*?^\}\n", bb_text(), re.M | re.S)
        self.assertIsNotNone(match)
        lines = [
            "BB_RE_SPLIT_ENABLED='%s'" % bb_constant("BB_RE_SPLIT_ENABLED"),
            "BB_SCRIPTS='%s'" % safe_io.to_slash(self.scripts),
            match.group(0),
            "if bb_split_enabled; then echo on; else echo off; fi",
        ]
        self.harness = self.write(os.path.join(self.tmp, "harness.sh"), "\n".join(lines) + "\n")

    def answer(self):
        code, lines, stderr = self.run_sh(self.harness, cwd=self.tmp)
        self.assertEqual(code, 0, stderr)
        return lines

    def test_rows_agree_with_python(self):
        real = ss.profiles_data()
        rows = (
            ("real", json.dumps(real, ensure_ascii=False, indent=2), "off"),
            ("on", None, "on"),
            ("spaces", '{"surfaces": {"cowork":\n  {\n    "enabled" : {"value" :  true , "status": "decided"}}}}', "off"),
            ("tight", '{"surfaces":{"cowork":{"enabled":{"value":true,"status":"decided"}}}}', "on"),
            ("not_first", '{"surfaces": {"cowork": {"base": {"value": "work"}, "enabled": {"value": true}}}}', "off"),
            ("status_first", '{"surfaces": {"cowork": {"enabled": {"status": "decided", "value": true}}}}', "off"),
            ("string", '{"surfaces": {"cowork": {"enabled": {"value": "true", "status": "decided"}}}}', "off"),
            ("first_match_wins", '{"surfaces": {"cowork": {"enabled": {"value": false, "x": 1}}}, "cowork": {"enabled": {"value": true, "x": 1}}}', "off"),
        )
        for row_id, text, expect in rows:
            with self.subTest(row=row_id):
                if text is None:
                    with open(os.path.join(split_root(), "references", "safety", "surface-profiles.json"), "r", encoding="utf-8") as handle:
                        text = handle.read()
                self.write(self.table, text)
                self.assertEqual(self.answer(), [expect])
                match = surface.PY_ENABLED_RE.search(text)
                self.assertEqual("on" if match and match.group(1) == "true" else "off", expect)

    def test_missing_and_link_are_off(self):
        self.assertEqual(self.answer(), ["off"])
        target = self.write(os.path.join(self.tmp, "elsewhere.json"), '{"cowork": {"enabled": {"value": true, "status": "decided"}}}')
        os.makedirs(os.path.dirname(self.table))
        try:
            os.symlink(target, self.table)
        except (OSError, NotImplementedError):
            self.skipTest("環境: ファイルのシンボリックリンクを作れない（Windows の権限）")
        self.assertEqual(self.answer(), ["off"])

    def test_real_table_stops_before_the_work_folder_checks(self):
        # 実物の表では、W に問題があっても W の確かめより前に止まる（作業フォルダを作らない。W の中を変えない）
        notes = self.write(os.path.join(self.w, "notes.txt"))
        code, env = self.bb(*WORK_START)
        self.assertEqual((code, env), (10, unsupported("split")))
        self.assertEqual(sorted(os.listdir(self.w)), ["notes.txt", "target"])
        self.assertTrue(os.path.exists(notes))


class Prerequisites(ShBase):
    def test_sha_tool_is_required(self):
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        env = dict(self.env, PATH=empty)
        # --base work は分かれた形を有効にした写しで（実物の表では印で先に止まる。EntrypointRule.test_listed_values_go_on）
        for argv, script in ((["session", "start", "--mode", "audit"], BB), (WORK_START, split_bb())):
            with self.subTest(argv=argv):
                code, envelope = self.bb(*argv, script=script, env=env)
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assertFalse(os.path.exists(self.home_base))

    def test_empty_home_without_fallback_is_13(self):
        env = dict(self.env, HOME="", USERPROFILE="")
        code, envelope = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, env=env)
        self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_HOME")]))


class HomeRule(ShBase):
    """LD-120 の補い 3（LD-128 の (1)・H-1）: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない）。POSIX は HOME"""

    def fire(self, env, cwd=None):
        return self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, env=env, cwd=cwd)

    def other_base(self, name):
        other = os.path.join(self.tmp, name)
        os.makedirs(os.path.join(other, *REL, "work", RUN))
        return other

    @unittest.skipIf(os.name != "nt", "環境: USERPROFILE の規則は Windows（MSYS・Cygwin）だけ")
    def test_windows_uses_userprofile_only(self):
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        # Git Bash は空の HOME を <作業ディレクトリ>/= に変える。そのフォルダが在っても、その下を基点にしない
        planted = os.path.join(self.w, "=", *REL, "work", RUN)
        os.makedirs(planted)
        other = self.other_base("other-home")
        rows = [("empty", dict(self.env, HOME="")), ("other_folder", dict(self.env, HOME=safe_io.to_slash(other))), ("missing", dict(self.env))]
        rows[2][1].pop("HOME", None)
        for name, env in rows:
            with self.subTest(row=name):
                trace = os.path.join(self.home_base, "work", RUN, "canary.ran")
                if os.path.exists(trace):
                    os.remove(trace)
                code, envelope = self.fire(env)
                self.assertEqual((code, envelope["data"]), (13, {"canary": "executed"}))
                self.assertTrue(os.path.exists(trace))
                self.assertFalse(os.path.exists(os.path.join(planted, "canary.ran")))
                self.assertFalse(os.path.exists(os.path.join(other, *REL, "work", RUN, "canary.ran")))

    @unittest.skipIf(os.name != "nt", "環境: USERPROFILE の規則は Windows（MSYS・Cygwin）だけ")
    def test_windows_without_userprofile_is_13(self):
        other = self.other_base("other-home")
        missing = dict(self.env, HOME=safe_io.to_slash(other))
        missing.pop("USERPROFILE", None)
        for name, env in (("unset", missing), ("not_a_folder", dict(self.env, HOME=safe_io.to_slash(other), USERPROFILE=os.path.join(self.tmp, "nope")))):
            with self.subTest(row=name):
                code, envelope = self.fire(env)
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_HOME")]))
        self.assertFalse(os.path.exists(os.path.join(other, *REL, "work", RUN, "canary.ran")))

    @unittest.skipIf(os.name == "nt", "環境: HOME の規則は POSIX だけ")
    def test_posix_uses_home(self):
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        other = self.other_base("other-profile")
        code, envelope = self.fire(dict(self.env, USERPROFILE=other))
        self.assertEqual((code, envelope["data"]), (13, {"canary": "executed"}))
        self.assertTrue(os.path.exists(os.path.join(self.home_base, "work", RUN, "canary.ran")))
        self.assertFalse(os.path.exists(os.path.join(other, *REL, "work", RUN, "canary.ran")))
        code, envelope = self.fire(dict(self.env, HOME="", USERPROFILE=self.home))
        self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_HOME")]))

    def test_rule_text_in_bb_sh(self):
        text = bb_text()
        self.assertIn("msys* | cygwin*)\n      home=${USERPROFILE:-}", text)
        self.assertIn("LD-120 の補い 3", text)


class WorkLookup(ShBase):
    def test_canary_fire_finds_the_work_base(self):
        os.makedirs(os.path.join(self.w_base, "work", RUN))
        code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE)
        self.assertEqual((code, env["data"]), (13, {"canary": "executed"}))
        self.assertTrue(os.path.exists(os.path.join(self.w_base, "work", RUN, "canary.ran")))
        self.assertFalse(os.path.exists(self.home_base))

    def test_both_bases_stop(self):
        for base in (self.w_base, self.home_base):
            os.makedirs(os.path.join(base, "work", RUN))
        for argv in (["canary", "fire", "--run", RUN, "--nonce", NONCE], ["preflight", "run", "--run", RUN], ["session", "end", "--run", RUN]):
            with self.subTest(argv=argv):
                code, env = self.bb(*argv)
                self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_WORK_BOTH")]))
        for base in (self.w_base, self.home_base):
            self.assertFalse(os.path.exists(os.path.join(base, "work", RUN, "canary.ran")))
            self.assertTrue(os.path.isdir(os.path.join(base, "work", RUN)))

    def test_same_folder_through_two_spellings_is_one(self):
        # 作業ディレクトリがホームそのもの（W の基点の綴りがホーム側の基点と同じフォルダ）は 1 つに数える（CLI の今の扱い）
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, cwd=self.home)
        self.assertEqual((code, env["data"]), (13, {"canary": "executed"}))

    def test_missing_everywhere(self):
        code, env = self.bb("preflight", "run", "--run", RUN)
        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_NO_WORK")]))

    def test_window_close_in_the_work_base(self):
        os.makedirs(os.path.join(self.w_base, "work", RUN))
        for base in (self.w_base, self.home_base):
            self.write(os.path.join(base, "control", "s1", "window.json"), '{"run_id":"%s","schema":"bb.window/1"}\n' % RUN)
            self.write(os.path.join(base, "control", "s1", "seal.json"), "{}\n")
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 1}))
        self.assertFalse(os.path.exists(os.path.join(self.w_base, "control", "s1", "window.json")))
        # ほかの基点（ホーム側）の印には触れない・封印は残る
        self.assertTrue(os.path.exists(os.path.join(self.home_base, "control", "s1", "window.json")))
        self.assertTrue(os.path.exists(os.path.join(self.w_base, "control", "s1", "seal.json")))
        # 両方に作業フォルダがあれば両方で閉じる（閉じる向き）
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        self.write(os.path.join(self.w_base, "control", "s1", "window.json"), '{"run_id":"%s","schema":"bb.window/1"}\n' % RUN)
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 2}))

    def test_session_end_removes_the_work_base_folder(self):
        os.makedirs(os.path.join(self.w_base, "work", RUN))
        code, env = self.bb("session", "end", "--run", RUN)
        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_VENV_END")]))
        self.assertFalse(os.path.exists(os.path.join(self.w_base, "work", RUN)))

    def test_network_working_directory_is_not_a_candidate(self):
        # 綴りの判定は文字列だけで、OS に渡さない（作業ディレクトリをネットワークの綴りにはできないので、関数の規則を本文で確かめる）
        self.assertIn('if [ -n "$w" ] && ! bb_network_spelling "$w"; then', bb_text())


class EntryFold(ShBase):
    def fired_entry(self, script, cwd=None):
        os.makedirs(os.path.join(self.home_base, "work", RUN), exist_ok=True)
        code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, script=script, cwd=cwd)
        self.assertEqual(code, 13, env)
        command = env["next"][0]["command"]
        return command[len('bash "'):command.index('" canary check')]

    def test_dots_are_folded(self):
        want = safe_io.to_slash(BB)
        entry_dir = os.path.dirname(BB)
        for script in (os.path.join(entry_dir, "..", "entry", ".", "bb.sh"), entry_dir + "/./bb.sh", os.path.dirname(entry_dir) + "//entry/bb.sh"):
            with self.subTest(script=script):
                self.assertEqual(self.fired_entry(script), want)

    def test_relative_spelling(self):
        # 相対の綴りは作業ディレクトリの綴り（Git Bash では /<ドライブ>/ の形）に結んでから畳む。比べるのはフックの正規化の後
        got = self.fired_entry(os.path.join("..", "entry", "bb.sh"), cwd=os.path.join(_SCRIPTS, "setup"))
        self.assertNotIn("/../", got)
        self.assertEqual(guard.normalize_entry(got).lower(), guard.normalize_entry(safe_io.to_slash(BB)).lower())

    @unittest.skipIf(os.name == "nt", "環境: シンボリックリンクと .. の組み合わせは POSIX で確かめる")
    def test_fold_that_points_elsewhere_is_refused(self):
        os.symlink(os.path.dirname(BB), os.path.join(self.tmp, "L"))
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        # L/.. は字句では一時フォルダ、実体では scripts。字句で畳んだ綴りは起動された bb.sh を指さないので使わない
        code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, script=os.path.join(self.tmp, "L", "..", "entry", "bb.sh"))
        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_HOME")]))


class StartPart(ShBase):
    def test_two_copies_are_the_same(self):
        with open(STARTS[0], "rb") as one, open(STARTS[1], "rb") as two:
            first = one.read()
            self.assertEqual(first, two.read())
        text = first.decode("utf-8")
        self.assertNotIn(b"\r", first)
        # 関数を作らず、環境の変数を変えない（bb.sh の環境の印を変えない）
        self.assertIsNone(re.search(r"^\s*(export|unset|declare|local)\b|\(\)\s*\{", text, re.M))
        self.assertIn("'%s'" % fixedtext.get("FT-SF2"), text)

    def test_hands_over_to_bb_sh(self):
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        for start in STARTS:
            for spelled in (start, os.path.join(PLUGIN, ".", "skills", os.path.basename(os.path.dirname(os.path.dirname(start))), "scripts", "bb-start.sh")):
                with self.subTest(start=spelled):
                    code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, script=spelled)
                    self.assertEqual((code, env["data"]), (13, {"canary": "executed"}))
                    self.assertEqual(env["next"][0]["command"], 'bash "%s" canary check --run %s --nonce %s' % (safe_io.to_slash(BB), RUN, NONCE))

    def test_missing_bb_sh_is_ft_sf2(self):
        fake = os.path.join(self.tmp, "plugin", "skills", "orchestrator-audit", "scripts", "bb-start.sh")
        elsewhere = os.path.join(self.tmp, "other", "bb-start.sh")
        for path in (fake, elsewhere):
            os.makedirs(os.path.dirname(path))
            shutil.copyfile(STARTS[0], path)
        for path, argv, cmd in ((fake, ["session", "start", "--mode", "audit"], "session start"), (elsewhere, ["selftest"], "selftest"), (fake, ["x"], "?")):
            with self.subTest(path=path, argv=argv):
                code, env = self.bb(*argv, script=path)
                self.assertEqual((code, env["cmd"], env["display"], env["next"]), (13, cmd, [fixedtext.get("FT-SF2")], []))

    def test_data_entry_matches_the_hook(self):
        # I-d: CLAUDE_SKILL_DIR から作る起動の部品の data.entry が、フックの CLAUDE_PLUGIN_ROOT と entry_relative を正規化した綴りと
        # 一致する（Windows はバックスラッシュの綴り、POSIX は / の綴り。末尾の区切りの有無によらない）
        skill_dir = os.path.join(PLUGIN, "skills", "orchestrator-audit")
        code, env = self.bb("session", "start", "--mode", "selftest", script=skill_dir + "/scripts/bb-start.sh", cwd=self.tmp, timeout=300)
        self.assertEqual(code, 0, env)
        entry = env["data"]["entry"]
        try:
            allow = guard.load_allowlist()
            self.assertEqual(entry, safe_io.to_slash(BB))
            for root in (PLUGIN, safe_io.to_slash(PLUGIN), PLUGIN + os.sep):
                with self.subTest(root=root):
                    self.assertTrue(guard.entry_matches(entry, root, allow.entry_relative))
        finally:
            self.assertEqual(self.bb("session", "end", "--run", env["run_id"], script=BB, cwd=self.tmp, timeout=300)[0], 0)


class SetupHookrun(ShBase):
    def hookrun(self, run=RUN):
        folder = os.path.join(self.home_base, "hookrun", run)
        os.makedirs(folder, exist_ok=True)
        return safe_io.to_slash(folder)

    def test_path_shapes(self):
        for bad in (os.path.join(self.home_base, "hookrun", "bad"), os.path.join(self.home, ".claude", ".local", "plugins", "other", "hookrun", RUN),
                    os.path.join(self.home_base, "hookruns", RUN)):
            with self.subTest(path=bad):
                os.makedirs(bad, exist_ok=True)
                self.assertEqual(self.run_sh(SETUP, safe_io.to_slash(bad))[0], 1)
                self.assertFalse(os.path.exists(os.path.join(bad, ".venv")))

    def test_existing_venv_without_record_is_refused(self):
        folder = self.hookrun()
        self.write(os.path.join(folder, ".venv", "marker.txt"))
        code, lines, _stderr = self.run_sh(SETUP, folder)
        self.assertEqual((code, lines), (3, []))

    def test_builds_the_hook_python(self):
        folder = self.hookrun()
        code, lines, stderr = self.run_sh(SETUP, folder, timeout=300)
        self.assertEqual((code, lines), (0, []), stderr)
        self.assertTrue(os.path.isfile(os.path.join(folder, ".venv", "pyvenv.cfg")))

    def test_venv_parts_message(self):
        # venv の部品の無い python（-m venv が失敗する偽物）。表示に「venv の部品（Debian 系では python3-venv）」を出す
        fake = os.path.join(self.tmp, "fake-python")
        script = self.write(os.path.join(fake, "python3"), "#!/bin/sh\ncase \"$*\" in *\"-m venv\"*) exit 1 ;; esac\nprintf '3.12'\n")
        os.chmod(script, 0o755)
        env = dict(self.env, PATH=fake + os.pathsep + (envpolicy.get("PATH") or ""))
        code, lines, stderr = self.run_sh(SETUP, self.hookrun(), env=env)
        self.assertEqual((code, lines), (5, []), stderr)
        self.assertIn("python3-venv", stderr)


class TreeWalk(ShBase):
    """N-2: bb.sh の bb_tree_writable は、一覧できない（-r が無い）・たどれない（-x が無い）フォルダを、空として通さず書き換えられる
    側に数える（core/paths.plugin_tree_problem の OSError と同じ）。bb.sh から関数を取り出し、書き込みの権限の判定（bb_writable）を
    「書けない」に差し替えた小さな bash で、関数を直に呼んで確かめる（持ち主の規則に先に当たらないように）"""

    FUNCTIONS = ("bb_dir_listable", "bb_tree_writable", "bb_plugin_writable")

    def setUp(self):
        ShBase.setUp(self)
        self.root = os.path.join(self.tmp, "plugin")
        for rel in ("hooks/hooks.json", "references/safety/a.json", "references/scripts/entry/bb.sh", "references/scripts/core/x.py"):
            self.write(os.path.join(self.root, *rel.split("/")))
        text = bb_text()
        bodies = []
        for name in self.FUNCTIONS:
            match = re.search(r"^%s\(\) \{\n.*?^\}\n" % name, text, re.M | re.S)
            self.assertIsNotNone(match, name)
            bodies.append(match.group(0))
        lines = [
            "BB_TREE_MAX=%s" % re.search(r"^BB_TREE_MAX=([0-9]+)$", text, re.M).group(1),
            "BB_DIGEST_PARTS='%s'" % bb_constant("BB_DIGEST_PARTS"),
        ] + bodies + [
            "bb_writable() { return 1; }",
            'if [ -n "${2:-}" ]; then',
            '  bb_dir_listable() { [ "$1" != "$STUB_PATH" ] && [ -r "$1" ] && [ -x "$1" ]; }',
            "fi",
            'STUB_PATH=${2:-}',
            'if bb_plugin_writable "$1"; then echo writable; else echo clean; fi',
        ]
        self.harness = self.write(os.path.join(self.tmp, "harness.sh"), "\n".join(lines) + "\n")

    def walk(self, stub=""):
        code, lines, stderr = self.run_sh(self.harness, safe_io.to_slash(self.root), stub, cwd=self.tmp)
        self.assertEqual(code, 0, stderr)
        return lines

    def test_function_rows(self):
        self.assertEqual(self.walk(), ["clean"])
        for rel in ("references/scripts/core", "references/safety", "hooks"):
            with self.subTest(rel=rel):
                self.assertEqual(self.walk(safe_io.to_slash(self.root) + "/" + rel), ["writable"])

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "環境: フォルダの r と x の権限を外して確かめるのは root でない POSIX だけ")
    def test_permission_rows(self):
        folder = os.path.join(self.root, "references", "scripts", "core")
        for mode in (0o000, 0o300, 0o100, 0o400):
            with self.subTest(mode=oct(mode)):
                os.chmod(folder, mode)
                try:
                    self.assertEqual(self.walk(), ["writable"])
                    with mock.patch.object(paths, "plugin_writable", return_value=False):
                        self.assertTrue(paths.plugin_tree_problem(self.root))
                finally:
                    os.chmod(folder, 0o700)
        self.assertEqual(self.walk(), ["clean"])


class BaseLinks(ShBase):
    """LD-128 の (5) の L-5: 基点の下の work・pending・control・registry のリンクは、B01 が作業フォルダと venv を作る前に止める
    （ホーム側の基点でも Cowork の W の基点でも）"""

    def link(self, base, name):
        outside = os.path.join(self.tmp, "outside-" + name)
        os.makedirs(outside, exist_ok=True)
        os.makedirs(base, exist_ok=True)
        link_dir(outside, os.path.join(base, name))
        return outside

    def unlink(self, base, name):
        path = os.path.join(base, name)
        if os.name == "nt":
            os.rmdir(path)
        else:
            os.remove(path)

    def test_home_base_links_stop_b01_and_selftest(self):
        for name in paths.BASE_SUBDIRS:
            with self.subTest(name=name):
                outside = self.link(self.home_base, name)
                try:
                    for argv in (["session", "start", "--mode", "audit"], ["selftest"]):
                        code, env = self.bb(*argv, cwd=self.tmp)
                        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_BASE_LINK")]), argv)
                    self.assertEqual(os.listdir(outside), [])
                finally:
                    self.unlink(self.home_base, name)

    def test_work_base_links_stop_b01(self):
        # 分かれた形を有効にした写しの bb.sh で（LD-129 の (3)。0.2.0 のための試験）
        for name in paths.BASE_SUBDIRS:
            with self.subTest(name=name):
                outside = self.link(self.w_base, name)
                try:
                    code, env = self.bb(*WORK_START, script=split_bb())
                    self.assertEqual((code, env["display"], env["data"]), (13, [dispatch.BASE_LINK_MESSAGE], {"work_folder": ["base_link"]}))
                    # python の段も同じ鍵（W の確かめの最初の問題）
                    self.assertEqual(paths.work_folder_problems(self.w, split_root(), self.home_base)[0], paths.W_BASE_LINK)
                    self.assertEqual(os.listdir(outside), [])
                finally:
                    self.unlink(self.w_base, name)


class ReadOnlyPlugin(ShBase):
    """L-3: 書き込みのビットを外した写しでも、今の利用者が持ち主なら（chmod で書けるようにできるので）書き換えられる側に数え、
    --base work の B01 は作業フォルダを作る前に止める（POSIX の権限で確かめる）。持ち主でない読み取り専用のマウントで通る形は、
    python の段の偽物の試験（test_entry_split_session）と実機の確かめで見る"""

    def setUp(self):
        ShBase.setUp(self)
        self.copy = os.path.join(self.tmp, "plugin")
        # 分かれた形を有効にした写し（LD-129 の (3)。0.1.0 の実物の表は --base work を印で先に止める）
        ss.split_plugin_copy(self.copy)
        for folder, dirs, files in os.walk(self.copy):
            for name in files:
                path = os.path.join(folder, name)
                os.chmod(path, stat.S_IMODE(os.lstat(path).st_mode) & ~0o222)
        for folder, dirs, files in os.walk(self.copy, topdown=False):
            os.chmod(folder, stat.S_IMODE(os.lstat(folder).st_mode) & ~0o222)
        if any(os.access(os.path.join(self.copy, *part.split("/")) if part else self.copy, os.W_OK) for part in paths.PLUGIN_READONLY_PARTS):
            # setUp の skip では tearDown が走らないので、ここで片付ける
            self.tearDown()
            self.skipTest("環境: プラグインの写しを読み取り専用にできない（Windows か root で動いている）")

    def tearDown(self):
        self.writable_again()
        ShBase.tearDown(self)

    def writable_again(self):
        for folder, dirs, files in os.walk(self.copy):
            os.chmod(folder, 0o700)
            for name in files:
                os.chmod(os.path.join(folder, name), 0o600)

    def test_owned_read_only_copy_is_refused(self):
        entry = os.path.join(self.copy, "references", "scripts", "entry", "bb.sh")
        code, env = self.bb(*WORK_START, script=entry, timeout=300)
        self.assertEqual((code, env["display"], env["data"]), (13, [dispatch.PLUGIN_WRITABLE_MESSAGE], {"work_folder": ["plugin_writable"]}))
        self.assertFalse(os.path.exists(os.path.join(self.w_base, "work")))
        # python の段も同じ（W_OK は偽でも持ち主なので書き換えられる側）
        self.assertEqual(paths.work_folder_problems(self.w, self.copy, self.home_base), [paths.W_PLUGIN_WRITABLE])
        with mock.patch.object(paths.os, "geteuid", lambda: os.lstat(self.copy).st_uid + 1, create=True):
            # 持ち主でない利用者の見え方なら、読み取り専用の写しは通る（範囲の全部のファイルとフォルダが書けない）
            self.assertEqual(paths.work_folder_problems(self.w, self.copy, self.home_base), [])


if __name__ == "__main__":
    unittest.main()
