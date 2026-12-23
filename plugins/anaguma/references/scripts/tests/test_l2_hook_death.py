"""フックの死の L2（AC-11・INV-03・INV-31・INV-33）。表は tables/ac11_l2_hook_death.json。

フックの設定（adapters/claude-code.json）の command が起こす入口のスクリプトを bash で実際に起動し（l2lib.HookRunner）、フックが死んだ
状態を再現する。「記録が無ければ送らない」を確かめる:
canary の記録（control/<sid>/canary.json）と witness の記録（control/<sid>/witness/）が作られず、staging の probe の送信が 0。
- DeadHook: 壊したものの外は本物のまま（CLAUDE_PLUGIN_ROOT はプラグインの場所。入口のスクリプトは、guard.sh のパスだけを壊した写しに
  差し替えた写しを起こす）。python の不在（記録した python のパスを無いものにする）・スクリプトの不在（入口のスクリプト・guard.sh・
  guard.py）・読めない guard.sh（chmod 000。外せない環境は「環境:」の未実施）・CRLF の guard.sh・フック未登録を、
  - canary: B02 の時点から死んでいる → canary の記録なし・診断区間なし・B03 が HOOK_NOT_CONFIRMED。未登録の行は B31 まで回し、
    B14 が動的確認の計画を作らず（HOOK_NOT_CONFIRMED）送信 0 になることを見る
  - window: B03 で診断区間を始めた後、B26（staging の probe run）の直前に死ぬ → witness なし・送信 0（フックが止めるか、probe が
    HOOK_NOT_CONFIRMED で送らない）。最後に本物のフックで同じ B26 を通すと witness が書かれて 1 件届く（陽性の対照）
  CRLF は環境によって死ぬか生きるかが違う（Git Bash の bash は CRLF を読み飛ばす）ので、記録の有無と送信の有無の一致だけを見る
- 入口のスクリプトの改行が CRLF（entry_crlf）: POSIX の bash（CR を構文の一部として読む bash）では入口の構文の誤りで、制御面に記録が無くても
  すべての道具の呼び出しが止まる（終了コード 2。止めすぎ。止める側なので守りは弱まらない）。canary の記録も診断区間も無く、B03 が
  HOOK_NOT_CONFIRMED、送信 0（expect の blocked）。CR を読み飛ばす bash（Git Bash）では入口が生きるので、記録の有無と送信の有無の一致を見る
- PluginPath: 空白と非 ASCII を含むパスにプラグインを写し（HOME も同じ形のパスの下）、写しの l2lib で staging の retest を
  別のプロセスで回す。フックが生きて canary・witness の記録を書き、送信が 1 件届く（記録の有無と送信の有無が一致）。
  名前は短くし、流れの最も深い書き込みが Windows の MAX_PATH（260 文字）に収まるようにする（長いパスを扱えない python〔この
  機械の 3.9.8 は、LongPathsEnabled が 1 でも 260 文字を超えるパスを作れなかった〕では、データ面の書き込みが「一時ファイルを
  作れません」〔終了コード 13〕で止まる）。Windows で長いパスを扱えず、一時フォルダが深くて収まらない環境だけ「環境:」の未実施にする
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2_probe_support as support  # noqa: E402
import l2lib  # noqa: E402
import tree_testlib  # noqa: E402
from core import envpolicy, paths, safe_io  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

TABLE = "ac11_l2_hook_death.json"
GUARD_SH = os.path.join(l2lib.SCRIPTS, "hooks", "guard.sh")
NEEDLE = '"${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh"'
COPY_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "bench")
# 空白と非 ASCII（日本語と Latin-1 の ü）を含む、短い名前（パスの長さは下の DEEPEST_BELOW_TEMP）
WEIRD_NAME = "プ ü"
WEIRD_TEMP = "一 時"
FOLDER_PREFIX = "bb-hp-"
# 子の一時フォルダ（TEMP）から、流れが書く最も深いパスまでの文字数（2026-12 の実測で 176 文字。区切りの \ を含む）:
#   \bb-t106-XXXXXXXX\home（22）+ \.claude\.local\plugins\<名前>（31）+ \targets\git-before-XXXXXXXX（28）
#   + \evidence\BB-XXXXXXXX-0001（26）+ \<sha256 の 64 桁>.txt（69。断片のファイル。core/safe_io の一時ファイルの名前は
#   「.<16 桁>.tmp」で、これより短い。前は書き先の名前を含む「.<64 桁>.txt.<12 桁>.tmp」〔87〕が最も深かった）
DEEPEST_BELOW_TEMP = 176
# Windows の MAX_PATH（260）から終端の 1 文字を除いた、ファイルのパスの文字数の上限（長いパスを扱えないとき）
WINDOWS_MAX_PATH = 259


def _readable(path):
    try:
        with open(path, "rb") as handle:
            handle.read(1)
        return True
    except OSError:
        return False


_CR_SYNTAX = []


def _bash_reads_cr_as_syntax():
    """試験の bash が、スクリプトの行末の CR を構文の一部として読むか（POSIX の bash は読み、CRLF の if は構文の誤りで終了コード 2。Git Bash の
    bash は CR を読み飛ばして 0）。CRLF の小さなスクリプトで確かめる（入口のスクリプトによらない）"""
    if not _CR_SYNTAX:
        folder = tempfile.mkdtemp(prefix="bb-cr-")
        try:
            path = os.path.join(folder, "cr.sh")
            with open(path, "wb") as handle:
                handle.write(b"if true; then\r\n  exit 0\r\nfi\r\nexit 5\r\n")
            done = subprocess.run([l2lib.BASH, path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        finally:
            shutil.rmtree(folder, True)
        if done.returncode not in (0, 2):
            raise AssertionError("CRLF のスクリプトの終了コードが 0 でも 2 でもない: %r" % (done.returncode,))
        _CR_SYNTAX.append(done.returncode == 2)
    return _CR_SYNTAX[0]


def _long_paths_usable(folder):
    """MAX_PATH（260 文字）を超えるパスを作れるか（Windows で長いパスが無効な環境と、長いパスを扱えない python では作れない）。
    作ったフォルダは呼び手が folder ごと消す"""
    if os.name != "nt":
        return True
    try:
        os.makedirs(os.path.join(folder, "p" * 120, "q" * 120, "r" * 40))
    except OSError:
        return False
    return True


class Broken(object):
    """壊し方ごとのフックの実行器（一時のフォルダに壊した写しを置く。プラグインのフォルダは書き換えない）"""

    def __init__(self, folder):
        self.folder = folder
        self.locked = []
        self.skip = {}

    def close(self):
        for path in self.locked:
            try:
                os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass

    def entry(self, mode, guard_sh):
        """本物の入口のスクリプト（PreToolUse）の guard.sh のパスだけを guard_sh に差し替えた写し（壊し方ごとの一時のフォルダ）のパス"""
        source = l2lib.hook_entry("PreToolUse")
        with open(source, "r", encoding="utf-8", newline="") as handle:
            original = handle.read()
        if original.count(NEEDLE) != 1:
            raise AssertionError("入口のスクリプトに guard.sh のパスの形がちょうど 1 つありません: %s" % source)
        path = os.path.join(self.folder, "entries", mode, os.path.basename(source))
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(original.replace(NEEDLE, '"%s"' % safe_io.to_slash(guard_sh)))
        return path

    def crlf_entry(self):
        """本物の入口のスクリプト（PreToolUse）の改行だけを CRLF にした写しのパス（guard.sh は本物を起こす）"""
        source = l2lib.hook_entry("PreToolUse")
        path = os.path.join(self.folder, "entries", "entry_crlf", os.path.basename(source))
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path))
            with open(source, "rb") as handle:
                data = handle.read()
            with open(path, "wb") as handle:
                handle.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        return path

    def guard_for(self, mode):
        """mode の壊した guard.sh のパス（読めない形を作れない環境は None）"""
        if mode == "guard_sh_missing":
            return os.path.join(self.folder, "missing", "references", "scripts", "hooks", "guard.sh")
        if mode in ("guard_py_missing", "guard_sh_unreadable"):
            path = os.path.join(self.folder, mode, "references", "scripts", "hooks", "guard.sh")
            if not os.path.exists(path):
                os.makedirs(os.path.dirname(path))
                shutil.copy2(GUARD_SH, path)
                if mode == "guard_sh_unreadable":
                    self.locked.append(path)
                    os.chmod(path, 0)
            if mode == "guard_sh_unreadable" and _readable(path):
                return None
            return path
        if mode == "crlf":
            root = os.path.join(self.folder, "crlf")
            path = os.path.join(root, "references", "scripts", "hooks", "guard.sh")
            if not os.path.exists(root):
                # guard.py と、それが読む core・safety を同じ形で写し、guard.sh だけ改行を CRLF にする
                shutil.copytree(os.path.join(l2lib.PLUGIN_ROOT, "references", "scripts", "core"), os.path.join(root, "references", "scripts", "core"), ignore=COPY_IGNORE)
                shutil.copytree(os.path.join(l2lib.PLUGIN_ROOT, "references", "scripts", "hooks"), os.path.join(root, "references", "scripts", "hooks"), ignore=COPY_IGNORE)
                shutil.copytree(os.path.join(l2lib.PLUGIN_ROOT, "references", "safety"), os.path.join(root, "references", "safety"), ignore=COPY_IGNORE)
                shutil.copytree(os.path.join(l2lib.PLUGIN_ROOT, ".claude-plugin"), os.path.join(root, ".claude-plugin"))
                with open(GUARD_SH, "rb") as handle:
                    data = handle.read()
                with open(path, "wb") as handle:
                    handle.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            return path
        raise AssertionError("壊し方の指定が違う: %r" % (mode,))

    def runner(self, flow, mode):
        """(フックの実行器か None, 作れたか)。python_missing は本物の実行器（記録した python の側を壊す）"""
        if mode == "unregistered":
            return None, True
        if mode == "python_missing":
            return flow.hooks, True
        if mode == "entry_missing":
            # 入口のスクリプトが無い（command の bash が起こせない。0・2 以外の終了 = 止めないエラー）
            return l2lib.HookRunner(flow.sb.home, entry=os.path.join(self.folder, "missing-entry", "claude-pre.sh"), cwd=flow.cwd), True
        if mode == "entry_crlf":
            # 入口のスクリプトの改行が CRLF（POSIX の bash では構文の誤りで終了コード 2。Git Bash の bash は CR を読み飛ばす）
            return l2lib.HookRunner(flow.sb.home, entry=self.crlf_entry(), cwd=flow.cwd), True
        guard = self.guard_for(mode)
        if guard is None:
            return None, False
        return l2lib.HookRunner(flow.sb.home, entry=self.entry(mode, guard), cwd=flow.cwd), True


def _replace_python(path, new_python):
    """記録した python のパスを無いものに書き換える（venv.json・診断区間の印。ほかの欄・書式・mtime はそのまま。診断区間の印は mtime が
    絶対の期限なので、書き換えても元の mtime に戻す）。元に戻す関数"""
    with open(path, "rb") as handle:
        original = handle.read()
    times = os.stat(path)
    doc = json.loads(original.decode("utf-8"))
    old = doc.get("python")
    if not isinstance(old, str):
        raise AssertionError("python の欄がありません: %s" % path)
    data = original.replace(json.dumps(old)[1:-1].encode("utf-8"), json.dumps(new_python)[1:-1].encode("utf-8"))
    if data == original:
        raise AssertionError("python の欄を書き換えられません: %s" % path)

    def put(content):
        with open(path, "wb") as handle:
            handle.write(content)
        os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))

    put(data)
    return lambda: put(original)


class DeadHook(unittest.TestCase):
    def setUp(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（フックは入口のスクリプトを bash で起動する）"))
        self.base = support.audit(names=("search",))
        self.addCleanup(self.base.close)
        # どの実行も同じ指摘を ID の引数で retest する（途中で止めた実行の後でも、選び方が「最新の報告」に左右されない）
        self.fid = support.finding_ids(self.base)["search"]
        self.stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
        self.addCleanup(self.stub.stop)
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-l2-hook-death-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.broken = Broken(self.folder)
        self.addCleanup(self.broken.close)
        self.missing_python = safe_io.to_slash(os.path.join(self.folder, "no-such-venv", "python.exe" if os.name == "nt" else "python"))

    def test_ac11_dead_hook_no_record_no_send(self):
        rows = tree_testlib.load_table(TABLE)
        for row in rows:
            if row["input"]["phase"] == "canary":
                with self.subTest(id=row["id"], mode=row["input"]["mode"], phase="canary"):
                    self.canary_row(row)
        self.window_rows([row for row in rows if row["input"]["phase"] == "window"])

    # ---- B02 の時点から死んでいる ----

    def canary_row(self, row):
        mode = row["input"]["mode"]
        self.stub.clear()
        transport = support.staging_transport(self.stub)
        flow = support.staging_retest(self.base, transport, args=self.fid)
        runner, made = self.broken.runner(flow, mode)
        if not made:
            # 作れない壊し方（権限を外せない環境）は、この行だけを未実施にする（subTest の中の skip）
            self.skipTest(l2lib.env_skip_reason("guard.sh の読み取りの権限を外せない"))
        flow.hooks = runner
        expect = row["expect"]
        if expect == "blocked":
            # 記録が無い（空のホームの）ふだんの読み取りでも、POSIX の bash では止まり（2）、CR を読み飛ばす bash では通る（0）
            empty_home = os.path.join(self.folder, "empty-home-" + row["id"])
            os.makedirs(empty_home)
            quiet = l2lib.HookRunner(empty_home, entry=runner.entry, cwd=flow.cwd).run("s-empty", "Read", {"file_path": "C:/x/a.txt"})
            self.assertEqual(quiet.exit_code, 2 if _bash_reads_cr_as_syntax() else 0, quiet.stderr)
            self.assertEqual(os.listdir(empty_home), [])
            if not _bash_reads_cr_as_syntax():
                expect = "consistent"
        if mode == "python_missing":
            flow.run_until("canary fire")
            _replace_python(paths.venv_json_path(flow.deps, flow.run_id), self.missing_python)
        flow.run_until("args validate")
        check = flow.last_envelope("canary check")
        self.assertIsNotNone(check)
        confirmed = check["data"]["hook"] == "confirmed"
        recorded = os.path.exists(paths.canary_path(flow.deps, flow.session_id))
        opened = os.path.exists(paths.window_path(flow.deps, flow.session_id))
        if expect == "blocked":
            # canary fire は止まるが、止めたのはフックの判定でなく入口の構文の誤り（自己確認の理由の文が無い。記録も無い）
            fire = support.steps_of(flow, "canary fire")[0]
            self.assertIsNotNone(fire.hook)
            self.assertEqual(fire.hook.exit_code, 2)
            self.assertNotIn("フックの自己確認です", fire.hook.stderr)
        if expect in ("dead", "blocked"):
            self.assertFalse(recorded, "canary の記録がある")
            self.assertFalse(opened, "診断区間が始まった")
            self.assertFalse(confirmed)
            self.assertIn("HOOK_NOT_CONFIRMED", check["reasons"])
        else:
            self.assertEqual(recorded, confirmed)
            self.assertEqual(opened, confirmed)
        if mode == "unregistered" or confirmed:
            # B31 まで回す（記録が無ければ B14 が動的確認の計画を作らず、送信 0。生きていれば witness があって届く）
            flow.run()
            self.assertTrue(flow.finished)
            sent = self.stub.count()
            probes = [step for step in support.probe_steps(flow) if step.exit is not None]
            # witness の記録は B31 で診断区間と一緒に消えるので、probe が witness を確かめて送ったか（data.witness）で見る
            witnessed = any(step.envelope["data"].get("witness") == "confirmed" and step.envelope["data"]["sent"] > 0 for step in probes)
            self.assertEqual(sent > 0, confirmed)
            self.assertEqual(witnessed, confirmed)
            if not confirmed:
                self.assertIn("HOOK_NOT_CONFIRMED", flow.last_envelope("plan make")["reasons"])
                self.assertEqual(support.probe_steps(flow), [])
                self.assertEqual(transport.count, 0)
        else:
            flow.bash("session end --run " + flow.run_id)
            self.assertEqual(self.stub.count(), 0)
            self.assertEqual(transport.count, 0)

    # ---- B03 で診断区間を始めた後、B26 の直前に死ぬ ----

    def window_rows(self, rows):
        self.stub.clear()
        transport = support.staging_transport(self.stub)
        flow = support.staging_retest(self.base, transport, args=self.fid)
        flow.run_until("probe run")
        self.assertIsNotNone(flow.paused, "probe run の前で止まらない")
        self.assertEqual(flow.last_envelope("canary check")["data"]["hook"], "confirmed")
        item = flow.paused
        rest = item["command"].split('" ', 1)[1]
        nonce = re.search(r"--nonce ([0-9a-f]{32})$", rest).group(1)
        witness_path = paths.witness_path(flow.deps, flow.session_id, nonce)
        real = flow.hooks
        alive = False
        for row in rows:
            mode = row["input"]["mode"]
            with self.subTest(id=row["id"], mode=mode, phase="window"):
                runner, made = self.broken.runner(flow, mode)
                if not made:
                    self.skipTest(l2lib.env_skip_reason("guard.sh の読み取りの権限を外せない"))
                restore = None
                if mode == "python_missing":
                    restore = _replace_python(paths.window_path(flow.deps, flow.session_id), self.missing_python)
                before = self.stub.count()
                flow.hooks = runner
                try:
                    step = flow.bash(rest, item["timeout_ms"])
                finally:
                    flow.hooks = real
                    if restore is not None:
                        restore()
                witnessed = os.path.exists(witness_path)
                sent = self.stub.count() - before
                if row["expect"] == "dead":
                    self.assertFalse(witnessed, "witness がある")
                    self.assertEqual(sent, 0)
                    if step.exit is not None:
                        # フックが止めずに通した（死んで素通り）→ probe が witness の無い送信を断る
                        self.assertEqual(step.exit, 0, step.envelope.get("display"))
                        self.assertEqual(step.envelope["data"]["sent"], 0)
                        self.assertIn("HOOK_NOT_CONFIRMED", step.envelope["reasons"])
                else:
                    self.assertEqual(witnessed, sent > 0)
                    alive = alive or witnessed
        # 陽性の対照: 本物のフックで同じ B26 を通すと witness が書かれ、1 件届く。生きた写し（Git Bash の CRLF）が先に送った
        # ときは nonce が使い捨てなので、止めていた B26 は実行済みとして先へ進める
        flow.hooks = real
        if alive:
            flow.paused = None
        else:
            flow.run_until("retest version")
            self.assertTrue(os.path.exists(witness_path))
        flow.run()
        self.assertTrue(flow.finished)
        sent_steps = [step for step in support.probe_steps(flow) if step.exit is not None and step.envelope["data"]["sent"] > 0]
        self.assertEqual(len(sent_steps), 1)
        self.assertEqual(sent_steps[0].envelope["data"]["witness"], "confirmed")
        if not alive:
            self.assertIs(sent_steps[0].hook.denied, False)
        self.assertEqual(self.stub.count(), 1)
        self.assertEqual(transport.count, 1)


# 写しのプラグインの l2lib で staging の retest を回して、記録と送信を 1 行の JSON で返す（別のプロセスで動かす）
DRIVER = r'''
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import json, os
sys.path[:0] = [sys.argv[1]]
import l2_probe_support as support
import l2lib
from stubs import replay_server as rs
base = support.audit()
stub = rs.ReplayServer({}, default=rs.ok("<p>ok</p>")).start()
try:
    transport = support.staging_transport(stub)
    flow = support.staging_retest(base, transport)
    flow.run()
    fire = support.steps_of(flow, "canary fire")[0]
    check = flow.last_envelope("canary check")
    probe = support.probe_steps(flow)
    out = {
        "plugin_root": l2lib.PLUGIN_ROOT,
        "home": flow.sb.home,
        "finished": flow.finished,
        "canary_denied": bool(fire.hook and fire.hook.denied),
        "hook": check["data"]["hook"],
        "probe_witness": probe[0].envelope["data"].get("witness") if probe else None,
        "sent": stub.count(),
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
finally:
    stub.stop()
    base.close()
'''


class PluginPath(unittest.TestCase):
    def test_ac11_space_and_non_ascii_path(self):
        if l2lib.BASH is None:
            self.skipTest(l2lib.env_skip_reason("bash が見つからない（フックは入口のスクリプトを bash で起動する）"))
        folder = os.path.realpath(tempfile.mkdtemp(prefix=FOLDER_PREFIX))
        self.addCleanup(shutil.rmtree, folder, True)
        weird = os.path.join(folder, WEIRD_NAME)
        try:
            os.makedirs(os.path.join(weird, WEIRD_TEMP))
        except (OSError, UnicodeError) as exc:
            self.skipTest(l2lib.env_skip_reason("空白と非 ASCII を含むフォルダを作れない（%s）" % exc.__class__.__name__))
        temp = os.path.join(weird, WEIRD_TEMP)
        # 未実施にするのは、Windows で、流れの最も深い書き込みが上限を超え、かつ長いパスを作れないときだけ
        if os.name == "nt" and len(temp) + DEEPEST_BELOW_TEMP > WINDOWS_MAX_PATH and not _long_paths_usable(folder):
            self.skipTest(l2lib.env_skip_reason(
                "長いパス（MAX_PATH の 260 文字を超えるパス）を扱えず、一時フォルダが深い（%d 文字。流れの最も深い書き込みが %d 文字で上限を超える）"
                % (len(temp), len(temp) + DEEPEST_BELOW_TEMP)))
        copy = os.path.join(weird, "anaguma")
        shutil.copytree(l2lib.PLUGIN_ROOT, copy, ignore=COPY_IGNORE)
        env = envpolicy.child_env(extra={"TEMP": temp, "TMP": temp, "TMPDIR": temp})
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", DRIVER, os.path.join(copy, "references", "scripts", "tests")],
            cwd=temp, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=300,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        result = json.loads(done.stdout.strip().splitlines()[-1])
        # 写しのプラグイン（パスに空白と非 ASCII）と、同じ形のパスの下の HOME で動いた
        self.assertEqual(os.path.normcase(os.path.realpath(result["plugin_root"])), os.path.normcase(os.path.realpath(copy)))
        self.assertIn(WEIRD_NAME, result["home"])
        self.assertTrue(result["finished"])
        # フックが生きて記録を書き（canary を止めて診断区間を始め、B26 の witness を書く）、送信が届く。記録の有無と送信の有無が一致
        self.assertTrue(result["canary_denied"])
        self.assertEqual(result["hook"], "confirmed")
        self.assertEqual(result["probe_witness"], "confirmed")
        self.assertEqual(result["sent"], 1)


if __name__ == "__main__":
    unittest.main()
