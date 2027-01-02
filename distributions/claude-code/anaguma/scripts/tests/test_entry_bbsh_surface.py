# bb.sh の bash の段の面と起動の試験（12-desktop-cowork-design の 3.6・3.8.1、LD-112 の (5)・LD-118・LD-120・LD-129・LD-133）
# - クラウドのセッション（CLAUDE_CODE_REMOTE）と入口の値の一覧（BB_ENTRYPOINTS）の SURFACE_UNSUPPORTED（Cowork とチャットを止める仕組み）
# - Codex のセッション（CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方）の SURFACE_UNSUPPORTED（細目 host_codex。サブコマンドによらず、
#   引数の形・クラウドの印・入口の値より前に、作業フォルダもホームの下のものも作る前に止める。CodexHost）
# - LD-133（U20）: B01 の --base work（Cowork の分かれた形）は形に無い（使い方の誤り）。作業フォルダはホーム側の基点だけで探す
# - sha256sum か shasum の無い PATH・フックが使う Node.js か、対象の読み取りに使う Git の無い PATH と古い版・HOME が空のときの USERPROFILE・ENTRY の字句の正規化（. と ..）・起動の部品 bb-start.sh（FT-SF2）・
#   data.entry とフックの CLAUDE_PLUGIN_ROOT の綴りの一致（I-d）・基点の下のフォルダのリンク（L-5）・setup_venv.sh の場所の形
# - LD-133 の (A)（x20 の M1）: bb.sh・setup_venv.sh・teardown_venv.sh は、最初の外部の命令の前に PATH から空・相対の項目と、作業
#   ディレクトリ・CLAUDE_PROJECT_DIR の下の項目を除く（根とホームとホームの上は除く場所にしない）。3 つの写しは同じ
# HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて、利用者のホーム側の基点に触れない。ネットワークは使わない
# 子の環境は envpolicy.child_env の最小の環境なので、CLI の B01 の入口の値（CLAUDE_CODE_ENTRYPOINT=cli）を足して渡す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import hook_testlib  # noqa: E402
from core import envpolicy, fixedtext, jsonio, names, output, paths, reasons, safe_io, surface  # noqa: E402
from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402
from tree import git_ro  # noqa: E402
from test_entry_bbsh import BASH  # noqa: E402  （Git Bash か POSIX の bash の探し方は bb.sh の試験と同じ）

BB = os.path.join(_SCRIPTS, "entry", "bb.sh")
SETUP = os.path.join(_SCRIPTS, "setup", "setup_venv.sh")
TEARDOWN = os.path.join(_SCRIPTS, "setup", "teardown_venv.sh")
PLUGIN = paths.plugin_root()
# 起動の部品の場所（各スキルの scripts/start/。x20 の H4・U22）
START_NAMES = ("orchestrator-audit", "maintain-references")
START_REL = ("scripts", "start", "bb-start.sh")
STARTS = [os.path.join(PLUGIN, "skills", name, *START_REL) for name in START_NAMES]
RUN = "r20261129T010203Z-1a2b3c4d"
NONCE = "0123456789abcdef0123456789abcdef"
REL = (".claude", ".local", "plugins", "anaguma")
ENVELOPE_KEYS = ["bb", "cmd", "run_id", "ok", "exit", "stop", "reasons", "display", "next", "data"]
START = ["session", "start", "--mode", "audit"]
# PATH の整えの写しの目印（bb.sh・setup_venv.sh・teardown_venv.sh で同じ中身）
BLOCK_HEAD = "# ---- PATH の整え（bb.sh・setup_venv.sh・teardown_venv.sh の同じ写し。"
BLOCK_TAIL = "# ---- PATH の整え（ここまで）----"
# 偽の命令（動いたら印のファイルに名前を足す）
FAKES = ("date", "od", "mkdir", "rm", "sleep", "sha256sum", "shasum", "python3", "python", "cygpath", "mv", "cat", "uname", "node", "git", "git.exe")


def text_of(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def bb_text():
    return text_of(BB)


def bb_constant(name):
    match = re.search(r"^%s='([^']*)'$" % name, bb_text(), re.M)
    return match.group(1) if match else None


def path_block(path):
    """PATH の整えの写し（目印の行から終わりの行まで）"""
    text = text_of(path)
    start = text.find(BLOCK_HEAD)
    end = text.find(BLOCK_TAIL)
    if start < 0 or end < 0:
        return None
    return text[start:end + len(BLOCK_TAIL)]


def unsupported(detail, cmd="session start"):
    """bash の段の SURFACE_UNSUPPORTED の封筒（細目つき。表示は 3 要素だけ。cmd は B01 のほかで止めたときの命令の語）"""
    stop = reasons.book().stop("SURFACE_UNSUPPORTED", detail=detail)
    return output.envelope(cmd, None, 10, stop=stop, reasons=["SURFACE_UNSUPPORTED"], display=reasons.display_lines(stop))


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
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-surface-sh-"))
        self.home = safe_io.to_slash(os.path.join(self.tmp, "home"))
        os.makedirs(self.home)
        self.home_base = os.path.join(self.home, *REL)
        self.w = os.path.join(self.tmp, "W")
        os.makedirs(os.path.join(self.w, "target"))
        self.env = envpolicy.child_env()
        self.env["HOME"] = self.home
        self.env["USERPROFILE"] = self.home
        self.env.pop("CLAUDE_CODE_REMOTE", None)
        self.env.pop("CLAUDE_PROJECT_DIR", None)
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

    @property
    def staged(self):
        """一時のホームをアカウントのホームとみなす、写しの bb.sh（B01 が、ホームの確かめで止まらない）"""
        return os.path.join(hook_testlib.staged(), "scripts", "entry", "bb.sh")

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
    def test_base_work_is_not_a_form(self):
        # LD-133（U20）: --base work（Cowork の分かれた形）は形に無い。使い方の誤り（終了コード 2）で、作業フォルダを作らない
        for argv in (START + ["--base", "work"], START + ["--base", "home"], ["session", "start", "--base", "work", "--mode", "audit"],
                     START + ["--base", "work", "--run", RUN]):
            with self.subTest(argv=argv):
                self.assertEqual(self.bb(*argv)[0], 2)
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))
        self.assertFalse(os.path.exists(self.home_base))

    def test_python_forms(self):
        for argv in (["session", "start", "--mode", "retest", "--base", "work", "--run", RUN], START + ["--base", "work"]):
            with self.subTest(argv=argv):
                with self.assertRaises(dispatch.UsageError):
                    dispatch.classify(argv)
        self.assertEqual(dispatch.classify(["session", "start", "--mode", "retest", "--run", RUN]), ("B01", {"M": "retest", "R": RUN}))

    def test_messages_match_python(self):
        # 基点の綴りは先頭の名前の変数から組み立てる（名前は core/names.py の PLUGIN_NAME と同じ）
        self.assertEqual(bb_constant("BB_PLUGIN_NAME"), names.PLUGIN_NAME)
        self.assertIn('\nBB_BASE_REL=".claude/.local/plugins/$BB_PLUGIN_NAME"\n', bb_text())
        self.assertEqual(REL, names.DATA_ROOT_RELATIVE)
        self.assertIn("python3-venv", bb_constant("BB_MSG_SETUP"))
        # L-5 の範囲と文（bash の段と python の段で同じ）
        self.assertEqual(tuple(bb_constant("BB_BASE_SUBDIRS").split(" ")), paths.BASE_SUBDIRS)
        self.assertEqual(bb_constant("BB_MSG_BASE_LINK"), dispatch.BASE_LINK_MESSAGE)
        # 分かれた形の部品は bash の段に残っていない
        for name in ("--base", "bb_split_enabled", "bb_check_work", "bb_use_work_folder", "BB_MSG_W=", "BB_MSG_W_PLUGIN", "BB_MSG_WORK_BOTH", "BB_DIGEST_PARTS", "BB_VCS_MARKERS"):
            with self.subTest(name=name):
                self.assertNotIn(name, bb_text())


class Remote(ShBase):
    def test_cloud_session_is_stopped_before_work_folders(self):
        expected = unsupported("remote")
        for value in ("true", " TRUE ", "True\n", "\ttrue"):
            with self.subTest(value=value):
                env = dict(self.env, CLAUDE_CODE_REMOTE=value)
                # クラウドの印は、入口の値より先に見る（入口の値が一覧に無くても細目は remote）
                for extra in ({}, {"CLAUDE_CODE_ENTRYPOINT": "remote"}):
                    code, envelope = self.bb(*START, env=dict(env, **extra))
                    self.assertEqual((code, envelope), (10, expected))
        self.assertFalse(os.path.exists(self.home_base))
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))

    def test_other_values_go_on(self):
        # クラウドの印でない値は、入口の値の確かめも通って、その後の確かめ（sha256sum の無い PATH の 13）まで進む
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        for value in ("false", "", "1", "yes", "truee"):
            with self.subTest(value=value):
                code, env = self.bb(*START, env=dict(self.env, CLAUDE_CODE_REMOTE=value, PATH=empty))
                self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assertFalse(os.path.exists(self.home_base))

    def test_names_match_the_profiles(self):
        profiles = surface.load_profiles()
        self.assertEqual(profiles.unsupported("remote_env"), "CLAUDE_CODE_REMOTE")
        self.assertEqual(profiles.unsupported("remote_value"), "true")
        self.assertIn("${CLAUDE_CODE_REMOTE-}", bb_text())
        item = reasons.book().get("SURFACE_UNSUPPORTED")
        self.assertEqual((bb_constant("BB_SU_WHAT"), bb_constant("BB_SU_IMPACT"), bb_constant("BB_SU_NEXT")), (item["what"], item["impact"], item["next"]))
        # LD-129 の (2): bash の段の入口の値の一覧は、面の表の cli と desktop-code の entrypoints と同じ並び
        self.assertEqual(tuple(bb_constant("BB_ENTRYPOINTS").split(" ")), profiles.host_entrypoints())
        self.assertIn("${CLAUDE_CODE_ENTRYPOINT-}", bb_text())
        # 細目は bash の段の 3 つ（クラウド・入口の値・Codex のセッション）。python の段の細目もこの中
        self.assertEqual(reasons.book().detail_ids["SURFACE_UNSUPPORTED"], ["remote", "entrypoint", "host_codex"])
        self.assertTrue(set(dispatch.UNSUPPORTED_DETAILS.values()) <= {"entrypoint"})
        for detail in ("remote", "entrypoint", "host_codex"):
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
                # どの --mode でも同じ。全部の形は値が無いときと知らない値で回す
                forms = [START]
                if value in (None, "claude-vscode"):
                    forms += [["session", "start", "--mode", "refresh"], ["session", "start", "--mode", "selftest"]]
                for argv in forms:
                    code, envelope = self.bb(*argv, env=env)
                    self.assertEqual((code, envelope), (10, expected), argv)
        self.assertFalse(os.path.exists(self.home_base))
        self.assertFalse(os.path.exists(os.path.join(self.w, ".claude")))

    def test_listed_values_go_on(self):
        # 一覧の値は入口の値の確かめを通る（sha256sum の無い PATH で、その後の確かめの 13 で止まる）
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        for value in surface.load_profiles().host_entrypoints():
            with self.subTest(value=value):
                env = dict(self.env, CLAUDE_CODE_ENTRYPOINT=value, PATH=empty)
                code, envelope = self.bb(*START, env=env)
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assertFalse(os.path.exists(self.home_base))

    def test_only_session_start_reads_it(self):
        # B02 以降の bash の段は入口の値を見ない（B03 はフックの環境の入口の値で決める）。作業フォルダには B01 が書く実行の状態を置く
        # （ふだんの形。B02 は作業フォルダを、B32 は制御面の記録だけを見て、state.json は読まない）
        from core import window

        self.write(os.path.join(self.home_base, "work", RUN, "state.json"), jsonio.jsonl_line(window.new_state(RUN, "audit")))
        env = dict(self.env)
        env.pop("CLAUDE_CODE_ENTRYPOINT")
        code, envelope = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, env=env)
        self.assertEqual((code, envelope["data"]), (13, {"canary": "executed"}))
        code, envelope = self.bb("window", "close", "--run", RUN, env=env)
        self.assertEqual(code, 0)


class CodexHost(ShBase):
    """Codex のセッション（bb.sh の環境に CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方があり、どちらも空でない）は、B01（どの --mode でも。
    診断・再確認・参照資料の点検の C1・自己試験の形）も、B02 から先の命令・selftest・形に無い引数も、サブコマンドによらず、引数の形・クラウドの
    印・入口の値・sha256sum・Python の仮想環境の確かめより前に、作業フォルダもホームの下のものも作る前に SURFACE_UNSUPPORTED（細目
    host_codex）で止まる。何が起きたかは細目の文、影響と次の手段は項目の文。封筒の cmd は止めた命令の語"""

    # Codex のモデルのシェルの環境の形（スレッドの ID は UUID、道具の呼び出しの ID は exec- と UUID。値は合成）
    THREAD = "019b4c2e-7a10-7d3e-9b2a-5c8d1e0f3a6b"
    CALL = "exec-019b4c2e-7a11-7f00-8c3d-2e4f6a8b0c1d"
    MODES = ("audit", "retest", "refresh", "selftest")

    def codex_env(self, **extra):
        env = dict(self.env, CODEX_THREAD_ID=self.THREAD, CODEX_TOOL_CALL_ID=self.CALL, CODEX_CI="1")
        # Codex のモデルのシェルには Claude Code の入口の値が無い
        env.pop("CLAUDE_CODE_ENTRYPOINT", None)
        env.update(extra)
        return env

    def assert_nothing_made(self):
        # ホームの下に何も作らない（.claude も無い）。作業ディレクトリにも足さない
        self.assertEqual(os.listdir(self.home), [])
        self.assertEqual(os.listdir(self.w), ["target"])
        self.assertEqual(os.listdir(os.path.join(self.w, "target")), [])

    def test_every_mode_stops_before_anything(self):
        expected = unsupported("host_codex")
        self.assertEqual(expected["display"][0], "何が起きたか: " + bb_constant("BB_SU_CODEX_WHAT"))
        for mode in self.MODES:
            with self.subTest(mode=mode):
                code, envelope = self.bb("session", "start", "--mode", mode, env=self.codex_env())
                self.assertEqual((code, envelope), (10, expected))
        self.assert_nothing_made()

    def test_codex_comes_first(self):
        # クラウドの印・入口の値（一覧の値・ほかの値）・sha256sum の無い PATH・有効な仮想環境があっても、細目は host_codex
        expected = unsupported("host_codex")
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        rows = (("remote", {"CLAUDE_CODE_REMOTE": "true"}), ("entrypoint_cli", {"CLAUDE_CODE_ENTRYPOINT": "cli"}),
                ("entrypoint_other", {"CLAUDE_CODE_ENTRYPOINT": "claude-vscode"}), ("no_sha_tool", {"PATH": empty}),
                ("virtual_env", {"VIRTUAL_ENV": safe_io.to_slash(os.path.join(self.tmp, "some-env"))}),
                ("not_ci", {"CODEX_CI": ""}))
        for name, extra in rows:
            with self.subTest(row=name):
                code, envelope = self.bb(*START, env=self.codex_env(**extra))
                self.assertEqual((code, envelope), (10, expected))
        self.assert_nothing_made()

    def test_both_names_are_needed(self):
        # どちらか 1 つだけ・空の値は Codex と見なさず、後の確かめに進む（入口の値が無ければ細目 entrypoint、一覧の値なら sha256sum の
        # 無い PATH の 13）
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        rows = (("thread_only", {"CODEX_THREAD_ID": self.THREAD}), ("call_only", {"CODEX_TOOL_CALL_ID": self.CALL}),
                ("both_empty", {"CODEX_THREAD_ID": "", "CODEX_TOOL_CALL_ID": ""}),
                ("thread_empty", {"CODEX_THREAD_ID": "", "CODEX_TOOL_CALL_ID": self.CALL}),
                ("call_empty", {"CODEX_THREAD_ID": self.THREAD, "CODEX_TOOL_CALL_ID": ""}))
        for name, extra in rows:
            with self.subTest(row=name, entrypoint=None):
                env = dict(self.env, **extra)
                env.pop("CLAUDE_CODE_ENTRYPOINT")
                self.assertEqual(self.bb(*START, env=env), (10, unsupported("entrypoint")))
            with self.subTest(row=name, entrypoint="cli"):
                code, envelope = self.bb(*START, env=dict(self.env, PATH=empty, **extra))
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assert_nothing_made()

    def test_start_parts_stop_the_same(self):
        # 入口のスキルの起動の部品（orchestrator-audit の B01 と maintain-references の C1）を通しても同じ
        expected = unsupported("host_codex")
        for start, mode in ((STARTS[0], "audit"), (STARTS[0], "retest"), (STARTS[1], "refresh")):
            with self.subTest(start=os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(start)))), mode=mode):
                code, envelope = self.bb("session", "start", "--mode", mode, script=start, env=self.codex_env())
                self.assertEqual((code, envelope), (10, expected))
        self.assert_nothing_made()

    def test_every_subcommand_stops(self):
        # B02 から先の命令・selftest・形に無い引数・引数の無い起動も、サブコマンドによらず host_codex で止まる（作業フォルダに実行の状態が
        # あっても読まない。何も足さない）。封筒の cmd は止めた命令の語（形の確かめより前なので、語の形でなければ ?）
        rows = (
            (["canary", "fire", "--run", RUN, "--nonce", NONCE], "canary fire"),
            (["canary", "check", "--run", RUN, "--nonce", NONCE], "canary check"),
            (["window", "close", "--run", RUN], "window close"),
            (["session", "end", "--run", RUN], "session end"),
            (["tree", "snapshot", "--run", RUN], "tree snapshot"),
            (["probe", "run", "--run", RUN, "--plan-hash", "a" * 64, "--nonce", NONCE], "probe run"),
            (["selftest"], "selftest"),
            (["session", "start", "--mode", "audit", "--base", "work"], "session start"),
            (["no-such", "words"], "?"),
            ([], "?"),
        )
        for argv, cmd in rows:
            with self.subTest(argv=argv):
                code, envelope = self.bb(*argv, env=self.codex_env())
                self.assertEqual((code, envelope), (10, unsupported("host_codex", cmd)))
        self.assert_nothing_made()
        # 作業フォルダに実行の状態があっても、B02 は進まない（state.json を読まず、何も書かない）
        from core import window

        state = os.path.join(self.home_base, "work", RUN, "state.json")
        self.write(state, jsonio.jsonl_line(window.new_state(RUN, "audit")))
        before = sorted(os.listdir(os.path.dirname(state)))
        code, envelope = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, env=self.codex_env())
        self.assertEqual((code, envelope), (10, unsupported("host_codex", "canary fire")))
        self.assertEqual(sorted(os.listdir(os.path.dirname(state))), before)

    def test_text_matches_the_book(self):
        # 何が起きたかは reason-codes.json の細目の what の逐語。確かめは bb_main の最初で、サブコマンドによらず掛かる（引数の形の確かめより前）
        details = dict((item["id"], item) for item in reasons.book().get("SURFACE_UNSUPPORTED")["details"])
        self.assertEqual(bb_constant("BB_SU_CODEX_WHAT"), details["host_codex"]["what"])
        text = bb_text()
        self.assertIn('[ -n "${CODEX_THREAD_ID-}" ] && [ -n "${CODEX_TOOL_CALL_ID-}" ]', text)
        main = text[text.index("\nbb_main() {"):]
        main = main[: main.index("\n}\n")]
        self.assertIn("\n  if bb_is_codex; then\n", main)
        self.assertNotIn('"session start" ] && bb_is_codex', main)
        for later in ("[ $# -ge 1 ]", "BB_FORMS", "bb_unsupported remote", "bb_unsupported entrypoint", "bb_init_paths", "bb_selftest",
                      "bb_session_start"):
            with self.subTest(later=later):
                self.assertLess(main.index("bb_unsupported host_codex"), main.index(later))


class Prerequisites(ShBase):
    def test_sha_tool_is_required(self):
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        code, envelope = self.bb(*START, env=dict(self.env, PATH=empty))
        self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assertFalse(os.path.exists(self.home_base))

    def tool_folder(self, name, node=None, git="echo git version 2.38.0"):
        """sha256sum と、node と git（中身がその行のスクリプト。None なら置かない）だけがあるフォルダを作り、PATH の値を返す"""
        folder = os.path.join(self.tmp, name)
        for tool, line in (("sha256sum", "exit 1"), ("node", node), ("git.exe" if os.name == "nt" else "git", git)):
            if line is not None:
                os.chmod(self.write(os.path.join(folder, tool), "#!/bin/sh\n%s\n" % line), 0o755)
        return folder

    def real_node(self, name="tools-real", **tools):
        """sha256sum と git と、本物の node だけがある PATH の値。ほかの命令が無いので、開始前の確かめを全部通ると、作業フォルダを作れない 13 で止まる"""
        folder, node = self.tool_folder(name, **tools), shutil.which("node")
        if os.name == "nt":
            return folder + os.pathsep + os.path.dirname(node)
        if not os.path.lexists(os.path.join(folder, "node")):
            os.symlink(node, os.path.join(folder, "node"))
        return folder

    def assert_goes_on(self, *argv, **options):
        code, envelope = self.bb(*(argv or START), **options)
        self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_WORK")]))

    def assert_node_stops(self, path, *modes, **changes):
        for argv in modes or (START, ["session", "start", "--mode", "retest"], ["selftest"]):
            with self.subTest(path=os.path.basename(path), argv=argv[-1]):
                code, envelope = self.bb(*argv, env=dict(self.env, PATH=path, **changes))
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_NODE")]))
                self.assertFalse(os.path.exists(self.home_base))

    def test_node_is_required(self):
        # フックが使う Node.js が無ければ、待ちの印（pending）はもちろん作業フォルダも作る前に止める
        self.assert_node_stops(self.tool_folder("tools-missing"))

    @unittest.skipIf(os.name == "nt", "環境: 偽の node はスクリプトで作る（Windows のランチャーは node.exe だけを使う）")
    def test_node_must_be_usable(self):
        # 古い・版を読めない・起動できない node も、無いのと同じに止める
        rows = (("too_old", "echo v22.21.0"), ("one_below", "echo v23.11.1"), ("unreadable", "echo node"), ("bare_number", "echo 24.0.0"),
                ("silent", ":"), ("fails", "exit 1"))
        for name, node in rows:
            self.assert_node_stops(self.tool_folder("tools-" + name, node), START)

    def test_node_in_the_working_directory_is_not_used(self):
        # 作業ディレクトリの中の node は、フックのランチャーと同じく使わない（対象のリポジトリに置かれた node を動かさない）
        tools = self.tool_folder("tools-own")
        if os.name == "nt":
            link_dir(os.path.dirname(shutil.which("node")), os.path.join(self.w, "nodejs"))
        else:
            os.chmod(self.write(os.path.join(self.w, "nodejs", "node"), "#!/bin/sh\necho v24.0.0\n"), 0o755)
        self.assert_node_stops(tools + os.pathsep + os.path.join(self.w, "nodejs"), START)

    def test_node_goes_on(self):
        # 使える node があれば、次の確かめ（命令の無い PATH なので作業フォルダを作れない 13）まで進む。node の動作を変える変数は、
        # ランチャーが外してから起こす。参照資料の点検（refresh）は診断区間を始めないので、node が無くても進む
        self.assert_goes_on(env=dict(self.env, PATH=self.real_node(), NODE_OPTIONS="--require ./no-such-file.js"), script=self.staged)
        for version in () if os.name == "nt" else ("v24.0.0", "v26.3.1"):
            with self.subTest(version=version):
                self.assert_goes_on(env=dict(self.env, PATH=self.tool_folder("tools-" + version, "echo %s; echo same" % version)))
        self.assert_goes_on("session", "start", "--mode", "refresh", env=dict(self.env, PATH=self.tool_folder("tools-refresh")))

    def assert_home_stops(self, *argv, **options):
        code, envelope = self.bb(*(argv or START), **options)
        self.assertEqual((code, envelope["display"], envelope["run_id"]), (13, [bb_constant("BB_MSG_HOME_ACCOUNT")], None))
        self.assertFalse(os.path.exists(self.home_base))

    def test_home_must_be_the_accounts(self):
        # フックは OS のアカウントのホームで記録を探すので、bb.sh のホーム（この試験では一時の場所）が違えば、何も作る前に止める。診断区間を
        # 始めない参照資料の点検と、一時の記録だけを使う自己試験は止めない
        env = dict(self.env, PATH=self.real_node())
        for mode in ("audit", "retest"):
            with self.subTest(mode=mode):
                self.assert_home_stops("session", "start", "--mode", mode, env=env)
        for argv in (["session", "start", "--mode", "refresh"], ["selftest"]):
            with self.subTest(argv=argv):
                self.assert_goes_on(*argv, env=env)

    def test_home_is_compared_by_place(self):
        # リンクの綴りの違いは、どちらの側でも同じ場所とみなす。アカウントのホームを確かめられなければ止める（写しの bb.sh は、DRIVE_HOME を
        # アカウントのホームとみなす）
        link, other = os.path.join(self.tmp, "link"), os.path.join(self.tmp, "other")
        link_dir(self.home, link)
        os.makedirs(other)
        env = dict(self.env, PATH=self.real_node())
        with self.subTest(account="link"):
            self.assert_goes_on(env=dict(env, DRIVE_HOME=link), script=self.staged)
        with self.subTest(own="link"):
            self.assert_goes_on(env=dict(env, DRIVE_HOME=self.home, HOME=safe_io.to_slash(link), USERPROFILE=safe_io.to_slash(link)), script=self.staged)
        for account in (other, os.path.dirname(self.home), os.path.join(self.tmp, "missing")):
            with self.subTest(account=account):
                self.assert_home_stops(env=dict(env, DRIVE_HOME=account), script=self.staged)
        if os.name != "nt":  # Windows では、フォルダの無い USERPROFILE を、bb.sh が先に別の文（BB_MSG_HOME）で止める
            missing = os.path.join(self.tmp, "missing-own")
            with self.subTest(own="missing"):
                self.assert_home_stops(env=dict(env, DRIVE_HOME=self.home, HOME=missing), script=self.staged)
                self.assertFalse(os.path.exists(missing))

    @unittest.skipIf(os.name == "nt", "環境: 偽の node はスクリプトで作る（Windows のランチャーは node.exe だけを使う）")
    def test_home_answer_must_be_same(self):
        # node の答えの 2 行目が same のほか（無い・違う語・前後に文字がある）なら、同じ場所とみなさない
        for index, answer in enumerate(("", "echo other", "echo unknown", "echo 'same '", "echo not-same", "echo same; echo x")):
            with self.subTest(answer=answer):
                self.assert_home_stops(env=dict(self.env, PATH=self.tool_folder("tools-answer-%d" % index, "echo v24.0.0\n" + answer)))

    def test_git_is_required(self):
        # 対象の読み取りに使う Git が無い・起動できないなら、診断区間を始める前に、何も作らずに止める。対象を読まない参照資料の点検は止めない
        for name, git in (("missing", None), ("fails", "echo git version 2.50.0; exit 1")):
            env = dict(self.env, PATH=self.real_node("tools-git-" + name, git=git))
            for mode in ("audit", "retest"):
                with self.subTest(git=name, mode=mode):
                    code, envelope = self.bb("session", "start", "--mode", mode, env=env, script=self.staged)
                    self.assertEqual((code, envelope["display"], envelope["run_id"]), (13, [bb_constant("BB_MSG_GIT")], None))
                    self.assertFalse(os.path.exists(self.home_base))
            self.assert_goes_on("session", "start", "--mode", "refresh", env=env)

    def test_git_version_is_read_like_the_reader(self):
        # 版の読み方と最低の版は、対象を読む側（git_ro）と同じ
        self.assertEqual(re.findall(r"^BB_GIT_MIN=([0-9.]+)$", bb_text(), re.M), [".".join(map(str, git_ro.MIN_GIT_VERSION))])
        rows = (("git version 2.38", True), ("git version 2.38.1.windows.1", True), ("git version 2.39.5 (Apple Git-154)", True),
                ("git version 2.100.0", True), ("git version 3.0.0", True), ("git version 2.37.9", False), ("git version 1.99.0", False),
                ("git version 2.38-rc0", False), ("git version two", False), ("git 2.50.0", False), ("", False))
        for index, (text, usable) in enumerate(rows):
            with self.subTest(text=text):
                self.assertEqual(git_ro.version_ok(text + "\n"), usable)
                env = dict(self.env, PATH=self.real_node("tools-git-%d" % index, git="echo '%s'" % text))
                code, envelope = self.bb(*START, env=env, script=self.staged)
                self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_WORK" if usable else "BB_MSG_GIT")]))

    def test_git_is_not_run_in_the_working_directory(self):
        # 作業ディレクトリは対象のリポジトリのこともあるので、そこでは git を起こさない
        env = dict(self.env, PATH=self.real_node("tools-git-place", git='[ "$PWD" = / ] && echo git version 2.38.0'))
        self.assert_goes_on(env=env, script=self.staged)

    def test_missing_plugin_files_are_told(self):
        # 開始前の確かめが使うファイルの欠けた写しでは、Node.js が無いとは言わずに、入れ直しを勧める（何も作らない）
        parts = re.search(r"^BB_START_PARTS='([^']+)'$", bb_text(), re.M).group(1).split()
        env = dict(self.env, PATH=self.real_node())
        for index, missing in enumerate(parts):
            root = os.path.join(self.tmp, "copy-%d" % index, "scripts")
            for part in ["entry/bb.sh"] + parts:
                if part != missing:
                    os.makedirs(os.path.dirname(os.path.join(root, part)), exist_ok=True)
                    shutil.copyfile(os.path.join(_SCRIPTS, part), os.path.join(root, part))
            for argv in (START, ["selftest"]):
                with self.subTest(missing=missing, argv=argv[-1]):
                    code, envelope = self.bb(*argv, env=env, script=os.path.join(root, "entry", "bb.sh"))
                    self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_PARTS")]))
                    self.assertFalse(os.path.exists(self.home_base))

    def test_node_version_matches_the_hooks(self):
        # bb.sh の最低の版は、フックの共有の入口（ランチャーの部品）が求める版と同じ
        entry = text_of(os.path.join(_SCRIPTS, "_shared", "launch", "entry.mjs"))
        self.assertEqual(re.findall(r"^const minimumNode = ([0-9]+)$", entry, re.M), re.findall(r"^BB_NODE_MIN=([0-9]+)$", bb_text(), re.M))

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
        self.assertIn("ホームの決め方: MSYS・Cygwin のホームは USERPROFILE だけ", text)


class WorkLookup(ShBase):
    def test_missing_work_folder(self):
        code, env = self.bb("preflight", "run", "--run", RUN)
        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_NO_WORK")]))

    def test_working_directory_base_is_not_used(self):
        # LD-133: 作業ディレクトリの .claude/.local/plugins/anaguma（Cowork の W の基点だった場所）は探さない。ホーム側の基点だけ
        w_work = os.path.join(self.w, *REL, "work", RUN)
        os.makedirs(w_work)
        for argv in (["canary", "fire", "--run", RUN, "--nonce", NONCE], ["preflight", "run", "--run", RUN], ["session", "end", "--run", RUN]):
            with self.subTest(argv=argv):
                code, env = self.bb(*argv)
                self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_NO_WORK")]))
        self.assertTrue(os.path.isdir(w_work))
        self.assertEqual(os.listdir(w_work), [])

    def test_window_close_uses_the_home_base_only(self):
        w_base = os.path.join(self.w, *REL)
        for base in (w_base, self.home_base):
            self.write(os.path.join(base, "control", "s1", "window.json"), '{"run_id":"%s","schema":"bb.window/1"}\n' % RUN)
        code, env = self.bb("window", "close", "--run", RUN)
        self.assertEqual((code, env["data"]), (0, {"closed": 1}))
        self.assertFalse(os.path.exists(os.path.join(self.home_base, "control", "s1", "window.json")))
        self.assertTrue(os.path.exists(os.path.join(w_base, "control", "s1", "window.json")))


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
        # FT-SF2 の頭の名前は先頭の変数（start_name）から組み立て、残りは逐語（名前は core/names.py の PLUGIN_NAME と同じ）
        sf2 = fixedtext.get("FT-SF2")
        self.assertTrue(sf2.startswith(names.DISPLAY_PREFIX))
        self.assertIn("\nstart_name='%s'\n" % names.PLUGIN_NAME, text)
        self.assertIn("start_message=\"$start_name\"'%s'" % sf2[len(names.PLUGIN_NAME):], text)

    def test_scripts_folder_of_the_skills(self):
        # スキルのスクリプトは、入口の 2 つのスキルの直下の scripts/ にある起動の部品だけ。references/ の下にスクリプトを置かない
        skills = os.path.join(PLUGIN, "skills")
        for name in sorted(os.listdir(skills)):
            with self.subTest(skill=name):
                self.assertEqual(os.path.isdir(os.path.join(skills, name, "scripts")), name in START_NAMES)
                self.assertFalse(os.path.exists(os.path.join(skills, name, "references", "scripts")))
        for start in STARTS:
            with self.subTest(start=start):
                self.assertTrue(os.path.isfile(start))

    def test_hands_over_to_bb_sh(self):
        os.makedirs(os.path.join(self.home_base, "work", RUN))
        for name, start in zip(START_NAMES, STARTS):
            for spelled in (start, os.path.join(PLUGIN, ".", "skills", name, *START_REL)):
                with self.subTest(start=spelled):
                    code, env = self.bb("canary", "fire", "--run", RUN, "--nonce", NONCE, script=spelled)
                    self.assertEqual((code, env["data"]), (13, {"canary": "executed"}))
                    self.assertEqual(env["next"][0]["command"], 'bash "%s" canary check --run %s --nonce %s' % (safe_io.to_slash(BB), RUN, NONCE))

    def test_missing_bb_sh_is_ft_sf2(self):
        fake = os.path.join(self.tmp, "plugin", "skills", "orchestrator-audit", *START_REL)
        elsewhere = os.path.join(self.tmp, "other", "bb-start.sh")
        for path in (fake, elsewhere):
            os.makedirs(os.path.dirname(path))
            shutil.copyfile(STARTS[0], path)
        for path, argv, cmd in ((fake, START, "session start"), (elsewhere, ["selftest"], "selftest"), (fake, ["x"], "?")):
            with self.subTest(path=path, argv=argv):
                code, env = self.bb(*argv, script=path)
                self.assertEqual((code, env["cmd"], env["display"], env["next"]), (13, cmd, [fixedtext.get("FT-SF2")], []))

    def test_data_entry_matches_the_hook(self):
        # I-d: CLAUDE_SKILL_DIR から作る起動の部品の data.entry が、フックの CLAUDE_PLUGIN_ROOT と entry_relative を正規化した綴りと
        # 一致する（Windows はバックスラッシュの綴り、POSIX は / の綴り。末尾の区切りの有無によらない）
        plugin = hook_testlib.staged()
        skill_dir = os.path.join(plugin, "skills", "orchestrator-audit")
        code, env = self.bb("session", "start", "--mode", "selftest", script=skill_dir + "/" + "/".join(START_REL), cwd=self.tmp, timeout=300)
        self.assertEqual(code, 0, env)
        entry = env["data"]["entry"]
        try:
            allow = guard.load_allowlist()
            self.assertEqual(entry, safe_io.to_slash(self.staged))
            for root in (plugin, safe_io.to_slash(plugin), plugin + os.sep):
                with self.subTest(root=root):
                    self.assertTrue(guard.entry_matches(entry, root, allow.entry_relative))
        finally:
            self.assertEqual(self.bb("session", "end", "--run", env["run_id"], script=self.staged, cwd=self.tmp, timeout=300)[0], 0)


class SetupShapes(ShBase):
    def work(self, run=RUN):
        folder = os.path.join(self.home_base, "work", run)
        os.makedirs(folder, exist_ok=True)
        return safe_io.to_slash(folder)

    def test_path_shapes(self):
        # LD-133: 受け付けるのは work/<run_id> だけ（Cowork のフックの python の hookrun/<run_id> も断る）
        for bad in (os.path.join(self.home_base, "hookrun", RUN), os.path.join(self.home_base, "work", "bad"),
                    os.path.join(self.home, ".claude", ".local", "plugins", "other", "work", RUN), os.path.join(self.home_base, "works", RUN)):
            with self.subTest(path=bad):
                os.makedirs(bad, exist_ok=True)
                self.assertEqual(self.run_sh(SETUP, safe_io.to_slash(bad))[0], 1)
                self.assertFalse(os.path.exists(os.path.join(bad, ".venv")))
        self.assertIn("/work/r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$", text_of(SETUP))
        self.assertNotIn("hookrun", text_of(SETUP))

    def test_existing_venv_without_record_is_refused(self):
        folder = self.work()
        self.write(os.path.join(folder, ".venv", "marker.txt"))
        code, lines, _stderr = self.run_sh(SETUP, folder)
        self.assertEqual((code, lines), (3, []))

    def test_venv_parts_message(self):
        # venv の部品の無い python（-m venv が失敗する偽物）。表示に「venv の部品（Debian 系では python3-venv）」を出す。偽物は作業
        # ディレクトリの外に置く（作業ディレクトリの下の項目は PATH から除かれる）
        fake = os.path.join(self.tmp, "fake-python")
        script = self.write(os.path.join(fake, "python3"), "#!/bin/sh\ncase \"$*\" in *\"-m venv\"*) exit 1 ;; esac\nprintf '3.12'\n")
        os.chmod(script, 0o755)
        env = dict(self.env, PATH=fake + os.pathsep + (envpolicy.get("PATH") or ""))
        code, lines, stderr = self.run_sh(SETUP, self.work(), env=env)
        self.assertEqual((code, lines), (5, []), stderr)
        self.assertIn("python3-venv", stderr)

    def test_py_launcher_only_on_windows(self):
        # x20 の impl の L8・infra の M7: PATH に python3・python が無く py ランチャだけがあるとき、Windows（MSYS・Cygwin）では
        # py -3 で版を確かめて venv を作る。ほかの OS では py を探さない。偽の py は引数の先頭の 4 つを記録し、-3 なら残りの引数で
        # 本物の python を起動する（py の版の選び方と同じ）。PATH は偽の py の場所だけにする
        fake = os.path.join(self.tmp, "only-py")
        log = os.path.join(self.tmp, "py-args")
        script = self.write(os.path.join(fake, "py"), '#!/bin/sh\nprintf "%%s|%%s|%%s|%%s\\n" "$1" "$2" "$3" "$4" >>"%s"\n'
                            '[ "$1" = "-3" ] || exit 9\nshift\nexec "%s" "$@"\n' % (safe_io.to_slash(log), safe_io.to_slash(sys.executable)))
        os.chmod(script, 0o755)
        folder = self.work()
        code, lines, stderr = self.run_sh(SETUP, folder, env=dict(self.env, PATH=fake), timeout=300)
        if os.name == "nt":
            self.assertEqual((code, lines), (0, []), stderr)
            self.assertTrue(os.path.isfile(os.path.join(folder, ".venv", "pyvenv.cfg")))
            with open(log, "r", encoding="utf-8") as handle:
                self.assertEqual(handle.read().splitlines(), ["-3|-I|-B|-c", "-3|-I|-B|-m"])
        else:
            self.assertEqual((code, lines), (4, []), stderr)
            self.assertIn("python3・python の順", stderr)
            self.assertFalse(os.path.exists(log))
            self.assertFalse(os.path.exists(os.path.join(folder, ".venv")))


class BaseLinks(ShBase):
    """LD-128 の (5) の L-5: 基点の下の work・pending・control・registry のリンクは、B01 が作業フォルダと venv を作る前に止める"""

    def test_home_base_links_stop_b01_and_selftest(self):
        for name in paths.BASE_SUBDIRS:
            with self.subTest(name=name):
                outside = os.path.join(self.tmp, "outside-" + name)
                os.makedirs(outside, exist_ok=True)
                os.makedirs(self.home_base, exist_ok=True)
                link = os.path.join(self.home_base, name)
                link_dir(outside, link)
                try:
                    for argv in (START, ["selftest"]):
                        code, env = self.bb(*argv, cwd=self.tmp, script=self.staged)
                        self.assertEqual((code, env["display"]), (13, [bb_constant("BB_MSG_BASE_LINK")]), argv)
                    self.assertEqual(os.listdir(outside), [])
                finally:
                    if os.name == "nt":
                        os.rmdir(link)
                    else:
                        os.remove(link)


class SafePath(ShBase):
    """LD-133 の (A)（x20 の M1）: bb.sh・setup_venv.sh・teardown_venv.sh は、最初の外部の命令の前に PATH から空・相対の項目と、
    作業ディレクトリ（PWD）・CLAUDE_PROJECT_DIR の下の項目を除く。根・ホーム・ホームの上は除く場所にしない"""

    def setUp(self):
        ShBase.setUp(self)
        self.ran = os.path.join(self.tmp, "fake-ran")
        self.real_path = envpolicy.get("PATH") or os.environ.get("PATH", "")

    def fakes(self, folder):
        """folder に偽の命令を置く（動いたら印のファイルに名前を足し、失敗で終える）。folder を返す"""
        for name in FAKES:
            script = self.write(os.path.join(folder, name), '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 1\n' % (name, safe_io.to_slash(self.ran)))
            os.chmod(script, 0o755)
        return folder

    def ran_names(self):
        if not os.path.exists(self.ran):
            return []
        with open(self.ran, "r", encoding="utf-8") as handle:
            return handle.read().split()

    def path_with(self, *folders):
        return os.pathsep.join([safe_io.to_slash(folder) for folder in folders] + [self.real_path])

    @staticmethod
    def bash_path(path):
        """bash の PATH の項目の綴り（Windows の C:/x は MSYS の /c/x。空・相対の綴りはそのまま）"""
        text = safe_io.to_slash(path)
        match = re.match(r"^([A-Za-z]):(/.*)?$", text)
        if os.name == "nt" and match:
            return "/" + match.group(1).lower() + (match.group(2) or "/")
        return text

    def harness(self, script, entries, prelude=""):
        """script の PATH の整えの写しを取り出し、PATH を entries（bash の綴り）にして関数を呼んだ後の PATH を 1 行で出す小さな
        bash（引数は除く場所。prelude は関数を呼ぶ前に足す行）"""
        block = path_block(script)
        self.assertIsNotNone(block, script)
        body = block[:block.rindex(BLOCK_TAIL)]
        lines = [body, prelude, "PATH='%s'" % ":".join(entries), 'sp_safe_path "$@"', 'printf "%s\\n" "$PATH"']
        return self.write(os.path.join(self.tmp, "harness-%s.sh" % os.path.basename(script)), "\n".join(lines) + "\n")

    def run_harness(self, script, entries, *skips, env=None, prelude=""):
        code, lines, stderr = self.run_sh(self.harness(script, entries, prelude), *skips, cwd=self.tmp, env=env)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(lines), 1, lines)
        return lines[0]

    def physical(self, path):
        """bash で path に cd -P した後の綴り"""
        done = subprocess.run([BASH, "-c", 'cd -P -- "$1" && printf "%s" "$PWD"', "bash", safe_io.to_slash(path)], env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_physical_spellings_on_every_os(self):
        # すべての OS で、除く場所を子のシェルで cd した後の綴り（論理と物理）を足して比べる。MSYS・Cygwin でない OS の形を、OSTYPE を
        # linux-gnu にして確かめる: リンク（Windows は junction）の先の物理の綴りの項目と、.. を含む綴りの場所の下の項目を除く
        real = os.path.join(self.tmp, "real")
        os.makedirs(os.path.join(real, "bin"))
        link = os.path.join(self.tmp, "link")
        link_dir(real, link)
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other)
        try:
            real_bin = self.physical(os.path.join(real, "bin"))
            other_bin = self.physical(other)
            rows = (("link", safe_io.to_slash(link)), ("dot_dot", safe_io.to_slash(os.path.join(real, "bin")) + "/.."))
            for script in (BB, SETUP, TEARDOWN):
                for row_id, skip in rows:
                    with self.subTest(script=os.path.basename(script), row=row_id):
                        got = self.run_harness(script, [real_bin, other_bin], skip, prelude="OSTYPE=linux-gnu")
                        self.assertEqual(got, other_bin)
        finally:
            if os.name == "nt":
                os.rmdir(link)
            else:
                os.remove(link)

    def test_three_copies_are_the_same(self):
        blocks = [path_block(script) for script in (BB, SETUP, TEARDOWN)]
        self.assertIsNotNone(blocks[0])
        self.assertEqual(blocks[1], blocks[0])
        self.assertEqual(blocks[2], blocks[0])
        # 写しの直後に、作業ディレクトリと CLAUDE_PROJECT_DIR を渡して呼ぶ（最初の外部の命令より前）
        for script in (BB, SETUP, TEARDOWN):
            with self.subTest(script=os.path.basename(script)):
                text = text_of(script)
                after = text[text.index(BLOCK_TAIL) + len(BLOCK_TAIL):]
                self.assertTrue(after.startswith('\nsp_safe_path "$PWD" "${CLAUDE_PROJECT_DIR:-}"\n'), after[:80])

    def test_rows(self):
        project = os.path.join(self.tmp, "project")
        inner = os.path.join(project, "node_modules", ".bin")
        other = os.path.join(self.tmp, "tools", "bin")
        home_bin = os.path.join(self.home, "bin")
        for folder in (inner, other, home_bin):
            os.makedirs(folder, exist_ok=True)
        # 区切りの重なった綴り（a//b）の項目も、同じ場所として比べる
        doubled = self.bash_path(project).replace("/project", "//project") + "/dbl"
        entries = ["", ".", "rel/bin"] + [self.bash_path(item) for item in (inner, project, other, home_bin)] + [doubled]
        everything = [self.bash_path(item) for item in (inner, project, other, home_bin)] + [doubled]
        rows = (
            # 作業ディレクトリの下の項目（project 自身と node_modules/.bin）と、空・相対の項目を除く
            ("project", [project], [self.bash_path(item) for item in (other, home_bin)]),
            # 根は除く場所にしない（作業ディレクトリが / でも、絶対の項目は残る）
            ("root", ["/"], everything),
            # ホームとホームの上は除く場所にしない（ホームの下の、作業ディレクトリでない項目は残る）
            ("home", [self.home], everything),
            ("home_parent", [os.path.dirname(self.home)], everything),
            # ホームの下のフォルダが作業ディレクトリなら、その下の項目だけを除く
            ("under_home", [os.path.join(self.home, "bin")], [self.bash_path(item) for item in (inner, project, other)] + [doubled]),
            ("two_places", [project, os.path.join(self.tmp, "tools")], [self.bash_path(home_bin)]),
            ("none", [], everything),
        )
        if os.name == "nt":
            # ドライブの根（C:/）と MSYS のドライブの綴り（/c）も根として扱う
            drive = os.path.splitdrive(self.tmp)[0]
            rows += (("drive_root", [drive + "/"], everything), ("msys_drive", ["/" + drive[0].lower()], everything))
        for script in (BB, SETUP, TEARDOWN):
            for row_id, skips, kept in rows:
                with self.subTest(script=os.path.basename(script), row=row_id):
                    got = self.run_harness(script, entries, *[safe_io.to_slash(item) for item in skips])
                    self.assertEqual(got.split(":"), kept)
        if os.name == "nt":
            # ホームが別のドライブにあって、ドライブの根がホームの上でないときも、ドライブの根（区切りの重なった C:// の綴りを含む）は除く
            # 場所にしない（根の規則は、ホームの上の規則と別に効く）
            other = dict(self.env, USERPROFILE="Z:/x21-nohome", HOME="Z:/x21-nohome")
            for script in (BB, SETUP, TEARDOWN):
                with self.subTest(script=os.path.basename(script), row="drive_root_other_home"):
                    self.assertEqual(self.run_harness(script, entries, drive + "/", drive + "//", env=other).split(":"), everything)

    def test_mount_spelling_of_the_place(self):
        # Git Bash では、同じ場所に mount の表の別の綴り（%TEMP% の下は /tmp/...）とドライブの綴り（/c/...）がある。作業ディレクトリと PATH の
        # 項目の綴りがどちらの向きで違っても除く。ホームの上の場所を /c/... の綴りで渡したときは、どちらの綴りの項目も残す。Git Bash の
        # OSTYPE は、版によって msys か cygwin になる
        if os.name != "nt":
            self.skipTest("環境: mount の表の綴りは Windows の Git Bash だけ")
        project = os.path.join(self.tmp, "project")
        other = os.path.join(self.tmp, "tools", "bin")
        for folder in (os.path.join(project, "bin"), other):
            os.makedirs(folder)
        done = subprocess.run([BASH, "-c", 'cd -- "$1" && printf "%s" "$PWD"', "bash", safe_io.to_slash(project)], env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        mount, drive, kept = done.stdout, self.bash_path(project), self.bash_path(other)
        if mount.lower() == drive.lower():
            self.skipTest("環境: 一時フォルダが mount の表の別の綴りにならない")
        above_home = dict(self.env, USERPROFILE=safe_io.to_slash(os.path.join(project, "home")))
        inside = [drive + "/home/bin", mount + "/home/bin"]
        for script in (BB, SETUP, TEARDOWN):
            for kind in ("msys", "cygwin"):
                for row, place, entries, env, wanted in (("place_mount", mount, [drive + "/bin", kept], None, [kept]),
                                                         ("place_drive", drive, [mount + "/bin", kept], None, [kept]),
                                                         ("above_home", drive, inside, above_home, inside)):
                    with self.subTest(script=os.path.basename(script), ostype=kind, row=row):
                        self.assertEqual(self.run_harness(script, entries, place, env=env, prelude="OSTYPE=" + kind).split(":"), wanted)

    def test_network_spellings_are_compared_but_not_entered(self):
        # // で始まるネットワークの綴りの場所は、綴りの比べで除くが、MSYS・Cygwin の別の綴りを作るための cd をしない（接続を起こさない）
        other = os.path.join(self.tmp, "tools", "bin")
        os.makedirs(other)
        block = path_block(BB)
        self.assertLess(block.index("//*) continue ;;"), block.index("cd -- "))
        for script in (BB, SETUP, TEARDOWN):
            with self.subTest(script=os.path.basename(script)):
                got = self.run_harness(script, ["//nohost.invalid/share/bin", self.bash_path(other)], "//nohost.invalid/share")
                self.assertEqual(got, self.bash_path(other))

    def test_empty_result_is_dev_null(self):
        only = os.path.join(self.w, "bin")
        os.makedirs(only)
        for script in (BB, SETUP, TEARDOWN):
            with self.subTest(script=os.path.basename(script)):
                self.assertEqual(self.run_harness(script, ["", "x", self.bash_path(only)], safe_io.to_slash(self.w)), "/dev/null")

    def test_bb_sh_does_not_run_working_directory_commands(self):
        # 作業ディレクトリの下の bin・CLAUDE_PROJECT_DIR の下の bin に置いた偽の date・od・mkdir などが、B01 と B31 で動かない
        own = self.fakes(os.path.join(self.w, "bin"))
        project = os.path.join(self.tmp, "project")
        proj_bin = self.fakes(os.path.join(project, "tools"))
        env = dict(self.env, PATH=self.path_with(own, proj_bin), CLAUDE_PROJECT_DIR=safe_io.to_slash(project))
        code, envelope = self.bb("session", "start", "--mode", "selftest", env=env, script=self.staged, timeout=300)
        try:
            self.assertEqual(code, 0, envelope)
            self.assertEqual(self.ran_names(), [])
        finally:
            if envelope.get("run_id"):
                self.assertEqual(self.bb("session", "end", "--run", envelope["run_id"], env=env, script=self.staged, timeout=300)[0], 0)
        self.assertEqual(self.ran_names(), [])

    def test_setup_and_teardown_do_not_run_working_directory_commands(self):
        # setup_venv.sh の python3・python と、teardown_venv.sh の rm・sleep が、作業ディレクトリの偽物でない
        own = self.fakes(os.path.join(self.w, "bin"))
        folder = os.path.join(self.home_base, "work", RUN)
        os.makedirs(folder)
        env = dict(self.env, PATH=self.path_with(own))
        code, lines, stderr = self.run_sh(SETUP, safe_io.to_slash(folder), env=env, timeout=300)
        self.assertEqual((code, lines), (0, []), stderr)
        self.assertTrue(os.path.isfile(os.path.join(folder, ".venv", "pyvenv.cfg")))
        code, lines, stderr = self.run_sh(TEARDOWN, safe_io.to_slash(folder), env=env, timeout=300)
        self.assertEqual((code, lines), (0, []), stderr)
        self.assertFalse(os.path.exists(os.path.join(folder, ".venv")))
        self.assertEqual(self.ran_names(), [])


class PythonEnv(ShBase):
    """B01 は venv を作る前に、有効な Python の仮想環境（VIRTUAL_ENV・CONDA_PREFIX）と、起動した時の PATH の空・相対の項目・仮想環境の中の
    項目（親のフォルダに pyvenv.cfg がある項目）を組み込みだけで確かめ、あれば作業フォルダを作らずに止める（終了コード 13・BB_MSG_PYENV・
    data.python_env に種類）。そこに置いた偽の命令（python3・bash など）は動かない"""

    def setUp(self):
        ShBase.setUp(self)
        self.ran = os.path.join(self.tmp, "fake-ran")
        self.real_path = envpolicy.get("PATH") or os.environ.get("PATH", "")

    def ran_names(self):
        if not os.path.exists(self.ran):
            return []
        with open(self.ran, "r", encoding="utf-8") as handle:
            return handle.read().split()

    def fakes(self, folder):
        os.makedirs(folder, exist_ok=True)
        for name in FAKES + ("bash", "sh"):
            script = self.write(os.path.join(folder, name), '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 1\n' % (name, safe_io.to_slash(self.ran)))
            os.chmod(script, 0o755)
        return folder

    def venv_bin(self, root):
        """root/.venv（pyvenv.cfg と、偽の命令を置いた bin か Scripts）を作り、bin か Scripts の場所を返す"""
        venv = os.path.join(root, ".venv")
        self.write(os.path.join(venv, "pyvenv.cfg"), "home = /usr/bin\ninclude-system-site-packages = false\n")
        return self.fakes(os.path.join(venv, "Scripts" if os.name == "nt" else "bin"))

    def assert_stopped(self, kind, env, script=BB):
        code, envelope = self.bb(*START, env=env, script=script)
        self.assertEqual((code, envelope["display"], envelope["data"]), (13, [bb_constant("BB_MSG_PYENV")], {"python_env": kind}))
        self.assertIsNone(envelope["run_id"])
        self.assertFalse(os.path.exists(os.path.join(self.home_base, "work")))
        self.assertEqual(self.ran_names(), [])

    def test_active_virtual_environment(self):
        for name, kind in (("VIRTUAL_ENV", "virtual_env"), ("CONDA_PREFIX", "conda_prefix")):
            with self.subTest(name=name):
                self.assert_stopped(kind, dict(self.env, **{name: safe_io.to_slash(os.path.join(self.tmp, "some-env"))}))

    def test_target_venv_outside_the_working_directory_is_first_in_path(self):
        # 対象の .venv を有効にした端末から、作業領域（cwd）で起動した形。cwd の外なので PATH の整えでは除かれない
        folder = self.venv_bin(os.path.join(self.tmp, "target-repo"))
        self.assert_stopped("path_venv", dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(folder), self.real_path])))
        # PATH の途中にあっても同じ
        self.assert_stopped("path_venv", dict(self.env, PATH=os.pathsep.join([self.real_path, safe_io.to_slash(folder)])))

    def test_bash_in_the_first_path_item(self):
        # PATH の先頭の項目（仮想環境の中・相対）に bash がある形。bb.sh は子の bash を $BASH で起動するので、その bash も python3 も動かない
        # （bb.sh そのものを起動する bash は防げない。その前提は FT-S5）
        folder = self.venv_bin(os.path.join(self.tmp, "target-bash"))
        self.assertTrue(os.path.isfile(os.path.join(folder, "bash")))
        self.assert_stopped("path_venv", dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(folder), self.real_path])))
        self.fakes(os.path.join(self.w, "relbin"))
        for item in ("relbin", "."):
            with self.subTest(item=item):
                self.assert_stopped("path_relative", dict(self.env, PATH=os.pathsep.join([item, self.real_path])))

    def test_empty_items(self):
        # 空の項目（作業ディレクトリを探す）。Windows の環境からは渡せない（Git Bash が除く）ので、bash の中で PATH を変えてから bb.sh を起こす
        wrapper = self.write(os.path.join(self.tmp, "empty-wrapper.sh"), 'PATH=$1; export PATH; shift\nexec "$BASH" "$BB_UNDER_TEST" "$@"\n')
        env = dict(self.env, BB_UNDER_TEST=safe_io.to_slash(BB))
        for name, form in (("leading", ":%s"), ("trailing", "%s:"), ("middle", "/sep::%s")):
            with self.subTest(row=name):
                done = subprocess.run([BASH, "-c", 'printf "%s" "$PATH"'], env=self.env, stdin=subprocess.DEVNULL, capture_output=True,
                                      encoding="utf-8", errors="replace", timeout=60)
                path = form % done.stdout
                code, lines, stderr = self.run_sh(wrapper, path, *START, env=env)
                envelope = json.loads(lines[0])
                self.assertEqual((code, envelope["display"], envelope["data"]), (13, [bb_constant("BB_MSG_PYENV")], {"python_env": "path_relative"}), stderr)
                self.assertFalse(os.path.exists(os.path.join(self.home_base, "work")))

    def function_text(self, name):
        text = bb_text()
        body = text[text.index("\n%s() {" % name) + 1:]
        return body[: body.index("\n}\n") + 2]

    def env_check(self, path0, extra=""):
        """bb_python_env_ok だけを、起動した時の PATH を path0（bash の綴り）にして回す。(終了コード, 種類)"""
        script = self.write(os.path.join(self.tmp, "env-check.sh"), self.function_text("bb_python_env_ok") + "\n" + extra
                            + "BB_PATH0='%s'\nbb_python_env_ok\nprintf '%%s|%%s\\n' \"$?\" \"$BB_PYENV_KIND\"\n" % path0)
        code, lines, stderr = self.run_sh(script, cwd=self.tmp)
        self.assertEqual((code, len(lines)), (0, 1), stderr)
        rc, kind = lines[0].split("|")
        return int(rc), kind

    def test_ordinary_path_goes_on(self):
        # 仮想環境でない絶対の項目は止めない（その後の確かめ〔sha256sum の無い PATH の 13〕まで進む）。pyvenv.cfg が項目そのものにあっても
        # （項目の親に無ければ）止めない
        empty = os.path.join(self.tmp, "empty-path")
        os.makedirs(empty)
        self.write(os.path.join(empty, "pyvenv.cfg"), "home = /usr/bin\n")
        code, envelope = self.bb(*START, env=dict(self.env, PATH=empty))
        self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_SHA")]))
        self.assertEqual(self.ran_names(), [])

    def test_check_rows(self):
        # 確かめだけを回す表: // で始まるネットワークの綴りの項目は中を見ない（接続を起こさない）ので止めない。区切りの後ろの / も同じ場所。
        # 綴りに . か .. の段がある絶対の項目（/./・/../ を含む・末尾が /. か /..）は、ファイルシステムで解かずに相対の項目と同じに止める（末尾の
        # /. は親を 1 つずらして仮想環境の確かめを外し、字句の .. は場所を外に見せる。フックの canary の段〔hooks/places.mjs の pathMarked〕と同じ規則。ネット
        # ワークの綴りにも当てる）。名前が . で始まるだけの段（.hidden・..x）は当たらない
        venv_bin = safe_io.to_slash(self.venv_bin(os.path.join(self.tmp, "t-rows")))
        plain = safe_io.to_slash(os.path.join(self.tmp, "plain-bin"))
        os.makedirs(plain)
        if os.name == "nt":
            venv_bin = SafePath.bash_path(venv_bin)
            plain = SafePath.bash_path(plain)
        rows = (
            ("plain", plain, 0, ""),
            ("network", "//nohost.invalid/share/bin:" + plain, 0, ""),
            ("venv", venv_bin, 1, "path_venv"),
            ("venv_trailing_slash", venv_bin + "/", 1, "path_venv"),
            ("venv_later", plain + ":" + venv_bin, 1, "path_venv"),
            ("relative", "rel/bin:" + plain, 1, "path_relative"),
            ("dot", ".:" + plain, 1, "path_relative"),
            ("leading_empty", ":" + plain, 1, "path_relative"),
            ("trailing_empty", plain + ":", 1, "path_relative"),
            ("middle_empty", plain + "::" + plain, 1, "path_relative"),
            ("all_empty", "", 1, "path_relative"),
            ("venv_dot_tail", venv_bin + "/.", 1, "path_relative"),
            ("dotdot_middle", plain + "/../plain-bin", 1, "path_relative"),
            ("dot_middle", plain + "/./x:" + plain, 1, "path_relative"),
            ("dotdot_tail", plain + "/..", 1, "path_relative"),
            ("network_dot", "//nohost.invalid/share/./bin:" + plain, 1, "path_relative"),
            ("dot_names", plain + "/.hidden:" + plain + "/..x", 0, ""),
        )
        for name, path0, rc, kind in rows:
            with self.subTest(row=name):
                self.assertEqual(self.env_check(path0), (rc, kind))
        with self.subTest(row="virtual_env"):
            self.assertEqual(self.env_check(plain, "VIRTUAL_ENV=/x/venv\n"), (1, "virtual_env"))
        with self.subTest(row="conda_prefix"):
            self.assertEqual(self.env_check(plain, "CONDA_PREFIX=/x/conda\n"), (1, "conda_prefix"))

    def code_of(self, name):
        """関数の本体のうち、注記の行を除いた行"""
        return "\n".join(line for line in self.function_text(name).split("\n")[1:] if not line.strip().startswith("#"))

    def test_check_runs_before_any_command(self):
        # 確かめは B01 と B34 の最初（sha256sum の確かめ・基点の確かめ・作業フォルダと venv の作成より前）で、組み込みだけを使う
        text = bb_text()
        for function, later in (("bb_session_start", ("bb_has_sha_tool", "bb_base_dirs_ok", "bb_new_run", "bb_setup_new_venv")),
                                ("bb_selftest", ("bb_base_dirs_ok", "bb_new_run", "bb_setup_new_venv"))):
            with self.subTest(function=function):
                body = self.code_of(function)
                for word in later:
                    self.assertLess(body.index("bb_require_python_env "), body.index(word), word)
        self.assertIn("bb_python_env_ok || bb_fail 13", self.code_of("bb_require_python_env"))
        for name in ("bb_python_env_ok", "bb_require_python_env"):
            code = self.code_of(name)
            for word in ("$(", "`", "command ", "python3", " date", "ls ", "cd "):
                with self.subTest(function=name, word=word):
                    self.assertNotIn(word, code)
        # PATH の整えの前の値を、整えより前に控える
        self.assertLess(text.index("BB_PATH0=$PATH"), text.index('\nsp_safe_path "$PWD" "${CLAUDE_PROJECT_DIR:-}"\n'))

    def test_every_venv_maker_checks_first(self):
        # venv を作る関数（bb_setup_new_venv を呼ぶもの）は、どれも作業フォルダを作る前（bb_new_run より前）に確かめを通す。
        # 呼び手が増えても確かめを飛ばさない
        text = bb_text()
        makers = []
        for name in re.findall(r"^([a-z_]+)\(\) \{$", text, re.M):
            body = self.code_of(name)
            if name != "bb_setup_new_venv" and "bb_setup_new_venv " in body:
                makers.append(name)
                with self.subTest(function=name):
                    self.assertIn("bb_require_python_env ", body)
                    self.assertLess(body.index("bb_require_python_env "), body.index("bb_new_run"))
                    self.assertLess(body.index("bb_require_python_env "), body.index("bb_setup_new_venv "))
        self.assertEqual(sorted(makers), ["bb_selftest", "bb_session_start"])


class TargetPath(ShBase):
    """B03〜B31 は、その実行の state.json の対象の実体パス（target_realpath）も PATH から除く（作業ディレクトリの外にある対象の下の bin・
    有効にした venv などに置かれた sha256sum・python3・rm などを、記録した python の確かめと片付けで動かさない）"""

    def setUp(self):
        ShBase.setUp(self)
        self.ran = os.path.join(self.tmp, "fake-ran")
        self.real_path = envpolicy.get("PATH") or os.environ.get("PATH", "")

    def ran_names(self):
        if not os.path.exists(self.ran):
            return []
        with open(self.ran, "r", encoding="utf-8") as handle:
            return handle.read().split()

    def bb(self, *args, **options):
        return ShBase.bb(self, *args, **dict({"script": self.staged}, **options))

    def start(self):
        code, env = self.bb("session", "start", "--mode", "selftest", timeout=300)
        self.assertEqual(code, 0, env)
        return env["run_id"]

    def state_path(self, run):
        return os.path.join(self.home_base, "work", run, "state.json")

    def set_target(self, run, value):
        from core import deps as deps_mod
        from core import window

        deps = deps_mod.default_deps(home_base=self.home_base)
        window.update_state(deps, run, target_realpath=value)

    def target_with_fakes(self):
        target = os.path.join(self.tmp, "target-out")
        folder = os.path.join(target, "bin")
        os.makedirs(folder)
        for name in FAKES:
            script = self.write(os.path.join(folder, name), '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 1\n' % (name, safe_io.to_slash(self.ran)))
            os.chmod(script, 0o755)
        return target, folder

    def test_target_bin_is_not_used(self):
        run = self.start()
        target, folder = self.target_with_fakes()
        self.set_target(run, safe_io.to_slash(target))
        env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(folder), self.real_path]))
        # B07（python の段の結果は問わない。bash の段の記録した python の確かめで、対象の下の sha256sum を動かさない）
        code, envelope = self.bb("scope", "show", "--run", run, env=env)
        self.assertNotIn(envelope["display"][0], (bb_constant("BB_MSG_VENV"), bb_constant("BB_MSG_TARGET_PATH")), envelope)
        self.assertEqual(self.ran_names(), [])
        # B31（片付けの rm・sleep も対象の下のものを使わない）
        code, envelope = self.bb("session", "end", "--run", run, env=env, timeout=300)
        self.assertEqual(code, 0, envelope)
        self.assertFalse(os.path.exists(os.path.join(self.home_base, "work", run)))
        self.assertEqual(self.ran_names(), [])

    def test_unreadable_target_spelling_stops(self):
        # 綴りを読めない（\\ と \/ のほかの逃がし）state.json は、記録した python の確かめより前に止める（送信はしていない）
        run = self.start()
        try:
            path = self.state_path(run)
            with open(path, "rb") as handle:
                text = handle.read().decode("utf-8")
            self.assertIn('"target_realpath":null', text)
            with open(path, "wb") as handle:
                handle.write(text.replace('"target_realpath":null', '"target_realpath":"C:/x\\u0041"').encode("utf-8"))
            code, envelope = self.bb("scope", "show", "--run", run)
            self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_TARGET_PATH")]))
        finally:
            with open(self.state_path(run), "rb") as handle:
                text = handle.read().decode("utf-8")
            with open(self.state_path(run), "wb") as handle:
                handle.write(text.replace('"target_realpath":"C:/x\\u0041"', '"target_realpath":null').encode("utf-8"))
            self.assertEqual(self.bb("session", "end", "--run", run, timeout=300)[0], 0)

    def test_order_in_the_script(self):
        # B03〜B31 は、記録した python の確かめ（sha256sum）より前に対象の実体パスを PATH から除く（B32 は対象を読まない。
        # test_standard_rm_in_window_close_and_where_the_target_is_unknown）
        text = bb_text()
        for function, before in (("bb_python_cmd", "bb_load_venv"), ("bb_session_end", "bb_load_venv")):
            with self.subTest(function=function):
                body = text[text.index("\n%s() {" % function):]
                body = body[: body.index("\n}\n")]
                body = "\n".join(line for line in body.split("\n") if not line.strip().startswith("#"))
                self.assertLess(body.index("bb_target_path"), body.index(before))

    # ---- B32 と、state.json が無い・リンク・読めないとき ----

    def window_marker(self, run, session="s1"):
        """その実行の診断区間の印（B32 が消すもの）を置く"""
        path = os.path.join(self.home_base, "control", session, "window.json")
        self.write(path, '{"run_id":"%s","schema":"bb.window/1"}\n' % run)
        return path

    def fake_tools(self):
        """作業ディレクトリの外の場所に、記録した python の確かめと片付けの偽の命令（sha256sum・rm など）を置いた PATH の項目"""
        folder = os.path.join(self.tmp, "fake-tools")
        for name in FAKES:
            script = self.write(os.path.join(folder, name), '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 1\n' % (name, safe_io.to_slash(self.ran)))
            os.chmod(script, 0o755)
        return folder

    def replace_state(self, path, how, original):
        """state.json を how の形にする（escape: 読めない綴り・missing: 無い・folder: 普通のファイルでない・link: シンボリックリンク）"""
        if os.path.isdir(path) and not os.path.islink(path):
            os.rmdir(path)
        elif os.path.lexists(path):
            os.remove(path)
        if how == "escape":
            with open(path, "wb") as handle:
                handle.write(original.replace(b'"target_realpath":null', b'"target_realpath":"C:/x\\u0041"'))
        elif how == "folder":
            os.makedirs(path)
        elif how == "link":
            copy = os.path.join(self.tmp, "state-copy.json")
            with open(copy, "wb") as handle:
                handle.write(original)
            try:
                os.symlink(copy, path)
            except (OSError, NotImplementedError):
                self.skipTest("環境: ファイルのシンボリックリンクを作れない")

    def restore_state(self, path, original):
        if os.path.isdir(path) and not os.path.islink(path):
            os.rmdir(path)
        elif os.path.lexists(path):
            os.remove(path)
        with open(path, "wb") as handle:
            handle.write(original)

    def cd_logger(self):
        """bb.sh の cd を記録する環境の関数（BASH_FUNC_cd%%。引数を 1 行にして記録のファイルに足してから、組み込みの cd に渡す）。
        (環境に足す名前と値, 記録のファイル)"""
        log = os.path.join(self.tmp, "cd.log")
        value = "() { printf '%%s\\n' \"$*\" >>'%s'; builtin cd \"$@\"; }" % safe_io.to_slash(log)
        return {"BASH_FUNC_cd%%": value}, log

    def cd_lines(self, log):
        if not os.path.exists(log):
            return []
        with open(log, "r", encoding="utf-8") as handle:
            return handle.read().splitlines()

    def test_window_close_does_not_touch_the_target(self):
        # B32 は state.json の対象の実体パスを読まず、対象の場所へ cd しない（つながらないネットワークの場所の対象でも待たない）。
        # 消す命令は標準の PATH だけで引く（対象の下の bin が PATH の先頭にあっても、その rm を動かさない）。cd を記録する関数で、
        # 起動の直後の PATH の整え（作業ディレクトリ）の cd は記録され、対象への cd は無いことを確かめる。比べとして、同じ実行の B07
        # （python の段に渡す命令）は対象の実体パスを PATH から除くために対象へ cd する（記録の仕組みが対象への cd を見つけられること）
        run = self.start()
        try:
            target, folder = self.target_with_fakes()
            self.set_target(run, safe_io.to_slash(target))
            marker = self.window_marker(run)
            pending = self.pending_record(run)
            extra, log = self.cd_logger()
            env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(folder), self.real_path]))
            env.update(extra)
            code, envelope = self.bb("window", "close", "--run", run, env=env)
            self.assertEqual((code, envelope["display"], envelope["data"]), (0, [bb_constant("BB_MSG_CLOSED")], {"closed": 1}), envelope)
            self.assertFalse(os.path.exists(marker))
            self.assertFalse(os.path.exists(pending))
            self.assertEqual(self.ran_names(), [])
            lines = self.cd_lines(log)
            self.assertTrue(any(line.endswith("/W") for line in lines), lines)
            self.assertEqual([line for line in lines if os.path.basename(target) in line], [])
            os.remove(log)
            control = dict(self.env)
            control.update(extra)
            self.bb("scope", "show", "--run", run, env=control)
            self.assertTrue(any(os.path.basename(target) in line for line in self.cd_lines(log)), self.cd_lines(log))
        finally:
            self.assertEqual(self.bb("session", "end", "--run", run, timeout=300)[0], 0)

    def test_window_close_does_not_read_the_state(self):
        # B32 は python が壊れていても通る非常の出口で、state.json を読まない。state.json が読めない形（読めない綴り・無い・普通の
        # ファイルでない・リンク）でも、診断区間を終えて 0 で返る（印と pending は消え、PATH の先頭の偽の rm は動かない）
        run = self.start()
        path = self.state_path(run)
        with open(path, "rb") as handle:
            original = handle.read()
        env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(self.fake_tools()), self.real_path]))
        try:
            for how in ("escape", "missing", "folder", "link"):
                with self.subTest(state=how):
                    marker = self.window_marker(run)
                    pending = self.pending_record(run)
                    self.replace_state(path, how, original)
                    code, envelope = self.bb("window", "close", "--run", run, env=env)
                    self.assertEqual((code, envelope["display"], envelope["data"]), (0, [bb_constant("BB_MSG_CLOSED")], {"closed": 1}))
                    self.assertFalse(os.path.exists(marker))
                    self.assertFalse(os.path.exists(pending))
                    self.assertEqual(self.ran_names(), [])
        finally:
            self.restore_state(path, original)
            self.assertEqual(self.bb("session", "end", "--run", run, timeout=300)[0], 0)

    def pending_record(self, run, name="p1.json"):
        """その実行の pending（B32・B31 の bash の段が消すもの）を置く"""
        path = os.path.join(self.home_base, "pending", name)
        self.write(path, '{"run_id":"%s","schema":"bb.pending/1"}\n' % run)
        return path

    def test_session_end_closes_with_the_standard_rm(self):
        # B31 は state.json の対象の実体パスを読めない（無い・普通のファイルでない・リンク）ときも診断区間を終えて 13 で止まるが、対象を
        # PATH から除けないので、消す命令は標準の PATH だけで引く（PATH の先頭の偽の rm を起動しない）
        run = self.start()
        path = self.state_path(run)
        with open(path, "rb") as handle:
            original = handle.read()
        env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(self.fake_tools()), self.real_path]))
        try:
            for how in ("missing", "folder", "link"):
                with self.subTest(state=how):
                    marker = self.window_marker(run)
                    pending = self.pending_record(run)
                    self.replace_state(path, how, original)
                    code, envelope = self.bb("session", "end", "--run", run, env=env, timeout=300)
                    self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_TARGET_PATH")]))
                    self.assertFalse(os.path.exists(marker))
                    self.assertFalse(os.path.exists(pending))
                    self.assertTrue(os.path.isdir(os.path.join(self.home_base, "work", run)))
                    self.assertEqual(self.ran_names(), [])
        finally:
            self.restore_state(path, original)
            self.assertEqual(self.bb("session", "end", "--run", run, timeout=300)[0], 0)

    def test_without_work_folder_closes_with_the_standard_rm(self):
        # 作業フォルダの無い実行の B31・B32 も、対象の実体パスが分からないので、消す命令は標準の PATH だけで引く
        env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(self.fake_tools()), self.real_path]))
        for argv, want in ((["session", "end", "--run", RUN], (13, [bb_constant("BB_MSG_NO_WORK")])),
                           (["window", "close", "--run", RUN], (0, [bb_constant("BB_MSG_CLOSED")]))):
            with self.subTest(cmd=" ".join(argv[:2])):
                marker = self.window_marker(RUN)
                pending = self.pending_record(RUN)
                code, envelope = self.bb(*argv, env=env)
                self.assertEqual((code, envelope["display"]), want)
                self.assertFalse(os.path.exists(marker))
                self.assertFalse(os.path.exists(pending))
                self.assertEqual(self.ran_names(), [])

    def test_standard_rm_in_window_close_and_where_the_target_is_unknown(self):
        # 標準の PATH だけで引くのは、B32（常に）と、B31 の対象を PATH から除けなかった道（作業フォルダが無い・state.json を読めない）。
        # B31 のふつうの道（対象を除いた後）は今までどおり整えた PATH の rm
        text = bb_text()
        body = text[text.index("\nbb_rm() {"):]
        body = body[: body.index("\n}\n")]
        self.assertIn("command -p rm", body)
        close = text[text.index("\nbb_close_base() {"):]
        close = close[: close.index("\n}\n")]
        code = "\n".join(line for line in close.split("\n") if not line.strip().startswith("#"))
        self.assertNotRegex(code, r"(^|[\s;(])rm ")
        end = text[text.index("\nbb_session_end() {"):]
        end = end[: end.index("\n}\n")]
        self.assertEqual(end.count('bb_close_run "$run" std'), 2)
        # B32 は、作業フォルダと state.json を見ずに、常に std で終える（対象の実体パスを読まず、対象の場所へ cd しない）
        close_cmd = text[text.index("\nbb_window_close() {"):]
        close_cmd = close_cmd[: close_cmd.index("\n}\n")]
        code = "\n".join(line for line in close_cmd.split("\n") if not line.strip().startswith("#"))
        self.assertEqual((code.count("bb_close_run"), code.count('bb_close_run "$run" std')), (1, 1))
        for word in ("bb_target_path", "sp_safe_path", "cd ", "state.json", "BB_WORK", "BB_MSG_TARGET_PATH"):
            with self.subTest(word=word):
                self.assertNotIn(word, code)
        # 読めないときの B32 だけの文は無くした（B32 は state.json を読まない）
        self.assertIsNone(bb_constant("BB_MSG_CLOSE_TARGET"))

    def test_missing_or_linked_state_stops_before_the_python_check(self):
        # state.json が無い・普通のファイルでない・リンクの作業フォルダは、対象の除外を黙って飛ばさずに止める（記録した python の
        # 確かめの sha256sum も起動しない。終了コード 13・BB_MSG_TARGET_PATH）
        run = self.start()
        path = self.state_path(run)
        with open(path, "rb") as handle:
            original = handle.read()
        env = dict(self.env, PATH=os.pathsep.join([safe_io.to_slash(self.fake_tools()), self.real_path]))
        try:
            for how in ("missing", "folder", "link"):
                with self.subTest(state=how):
                    self.replace_state(path, how, original)
                    code, envelope = self.bb("scope", "show", "--run", run, env=env)
                    self.assertEqual((code, envelope["display"]), (13, [bb_constant("BB_MSG_TARGET_PATH")]))
                    self.assertEqual(self.ran_names(), [])
        finally:
            self.restore_state(path, original)
            self.assertEqual(self.bb("session", "end", "--run", run, timeout=300)[0], 0)

    def target_path_harness(self, work):
        """bb_target_path だけを回す小さな bash（sp_safe_path は受けた場所を 1 行出す偽物）。BB_WORK は work"""
        text = bb_text()
        consts = [re.search(r"^%s=.*$" % name, text, re.M).group(0) for name in ("BB_RE_TARGET_STR", "BB_RE_TARGET_NULL")]
        body = text[text.index("\nbb_target_path() {") + 1:]
        body = body[: body.index("\n}\n") + 2]
        lines = consts + ["sp_safe_path() {", "  printf 'SP|%s\\n' \"$1\"", "}", body, "BB_WORK='%s'" % safe_io.to_slash(work), "bb_target_path",
                          "printf 'RC|%s\\n' \"$?\""]
        return self.write(os.path.join(self.tmp, "target-path.sh"), "\n".join(lines) + "\n")

    def test_target_path_rows(self):
        # state.json の中身ごとの bb_target_path の結果（終了コードと、PATH から除く場所）。最上位の target_realpath は正規化 JSON の
        # 最後の鍵で、その後ろが値と閉じ括弧だけのときに読む。入れ子の同じ名前の鍵・後ろに続く文字・空・ほかの型は読まない（1）
        work = os.path.join(self.tmp, "tp-work")
        os.makedirs(work)
        state = os.path.join(work, "state.json")
        script = self.target_path_harness(work)
        rows = (
            ("null", '{"run_id":"r","schema":"bb.state/1","target_realpath":null}\n', (0, None)),
            ("string", '{"schema":"bb.state/1","target_realpath":"C:/t/x y"}\n', (0, "C:/t/x y")),
            ("escapes", '{"target_realpath":"a\\\\b\\/c"}\n', (0, "a\\b/c")),
            ("no_newline", '{"target_realpath":"/t"}', (0, "/t")),
            ("nested_then_null", '{"args":{"target_realpath":"/a"},"target_realpath":null}\n', (0, None)),
            ("unicode_escape", '{"target_realpath":"C:/x\\u0041"}\n', (1, None)),
            ("no_key", '{"schema":"bb.state/1"}\n', (1, None)),
            ("nested_only", '{"args":{"target_realpath":"/elsewhere"},"schema":"bb.state/1"}\n', (1, None)),
            ("trailing", '{"target_realpath":"/t"}x\n', (1, None)),
            ("empty", '{"target_realpath":""}\n', (1, None)),
            ("unterminated", '{"target_realpath":"/t}\n', (1, None)),
            ("number", '{"target_realpath":1}\n', (1, None)),
            ("missing", None, (1, None)),
        )
        for name, content, want in rows:
            with self.subTest(row=name):
                if os.path.lexists(state):
                    os.remove(state)
                if content is not None:
                    with open(state, "wb") as handle:
                        handle.write(content.encode("utf-8"))
                code, lines, stderr = self.run_sh(script, cwd=self.tmp)
                self.assertEqual(code, 0, stderr)
                rc = [int(line[3:]) for line in lines if line.startswith("RC|")]
                spot = [line[3:] for line in lines if line.startswith("SP|")]
                self.assertEqual((rc, spot), ([want[0]], [want[1]] if want[1] is not None else []), lines)
        with self.subTest(row="folder"):
            if os.path.lexists(state):
                os.remove(state)
            os.makedirs(state)
            code, lines, stderr = self.run_sh(script, cwd=self.tmp)
            self.assertEqual(lines, ["RC|1"], stderr)

    def test_target_realpath_is_the_last_key(self):
        # bb_target_path は「最上位の target_realpath は正規化 JSON の最後の鍵」に頼る。実行の状態の欄を足すときは、この前提を崩さない
        from core import schema as schema_mod

        names = list(schema_mod.STATE.required) + list(schema_mod.STATE.optional)
        self.assertEqual(max(names), "target_realpath")


if __name__ == "__main__":
    unittest.main()
