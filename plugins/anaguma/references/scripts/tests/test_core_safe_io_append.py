# core/safe_io の追記の試験（append_bytes・append_jsonl と、追記の開き方の _open_append）
# - 複数のプロセスが同じファイルへ同時に追記しても、行が欠けず・壊れず・重ならない（python の書き手と、guard.sh の締め切りの行と同じ形の
#   bash の printf と >> の書き手の混在）。Windows は追記だけの権利のハンドル（_winapi.CreateFile と msvcrt.open_osfhandle）、POSIX は O_APPEND
# - ASCII でないパス（日本語の利用者名など）でも正しい場所に書く。Windows の古い版の Python は _winapi.CreateFile が別の場所を指すので、
#   そのときだけ os.open を使う
# - 開いた fd は書く位置を持たず（位置を先頭へ動かしても末尾に足す）、継承しない。Windows で求める権利は FILE_APPEND_DATA だけ
# - 開く前と後の確かめ（リンクを拒む・別のファイルへの差し替えを見つける）・権利の拒否・長いパスは、新しい開き方でも前と同じに働き、
#   表示にパスを出さない
# 書くのは一時フォルダの中だけ。ネットワークは使わない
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

from core import envpolicy, safe_io  # noqa: E402

# Win32 の定まった値（試験の期待。本体の定数とは別に持ち、本体の定数の書き換えも見つける）
FILE_WRITE_DATA = 0x0002
FILE_APPEND_DATA = 0x0004
GENERIC_WRITE = 0x40000000
GENERIC_ALL = 0x10000000
SHARE_READ_WRITE = 0x0001 | 0x0002
OPEN_ALWAYS = 4

# 同時の追記の形: python の書き手の数と 1 つの書き手の行の数、bash の書き手の行の数。直す前の開き方（Windows の CPython の O_APPEND は
# 「末尾へ動かす」と「書く」に分かれる）では、この形で 1 割前後の行が欠け、壊れた行も出た
WRITERS = 8
LINES = 60
BASH_LINES = 120
WAIT_S = 120

# python の書き手（-I -B -c で起こす）: 準備ができたら ready を出し、標準入力の 1 行を待ってから、ほかの書き手と一斉に追記する。
# 行の長さは書き手と番号で変える（長さの違う行どうしが重なると、欠けるか壊れる）
WORKER = (
    "import sys\n"
    "sys.stdout.reconfigure(encoding='utf-8')\n"
    "sys.stderr.reconfigure(encoding='utf-8')\n"
    "sys.path[:0] = [sys.argv[1]]\n"
    "from core import safe_io\n"
    "roots = safe_io.Roots([sys.argv[2]])\n"
    "path, writer, count = sys.argv[3], int(sys.argv[4]), int(sys.argv[5])\n"
    "sys.stdout.write('ready\\n')\n"
    "sys.stdout.flush()\n"
    "sys.stdin.readline()\n"
    "for seq in range(count):\n"
    "    safe_io.append_jsonl(path, {'pad': 'p' * ((writer * 37 + seq * 11) % 200), 'seq': seq, 'writer': writer}, roots)\n"
)
# bash の書き手: guard.sh の guard_deadline_log と同じ形の行を、組み込みの printf で 1 行ずつ >> で足す（elapsed_ms に行の番号を入れる）
BASH_WORKER = r'''f=$1 n=$2 i=0
printf 'ready\n'
read -r _
while [ "$i" -lt "$n" ]; do
  printf '{"at":"%s","code":"%s","command_sha256":null,"decision":"%s","elapsed_ms":%s,"schema":"bb.hook/1","tool":"%s","tool_use_id":%s}\n' \
    "2026-12-23T00:00:00Z" deny.deadline deny "$i" Bash null >>"$f"
  i=$((i + 1))
done
'''


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


class AppendBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-append-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.outside)
        self.roots = safe_io.Roots([self.home])
        self.control = safe_io.ensure_dir(os.path.join(self.home, "control", "s1"), self.roots)
        self.path = os.path.join(self.control, "hook.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def assertKind(self, kind, function, *args, **kwargs):
        with self.assertRaises(safe_io.SafeIOError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.kind, kind)
        return caught.exception

    def content(self, path):
        with open(path, "rb") as handle:
            return handle.read()

    def put(self, path, data):
        with open(path, "wb") as handle:
            handle.write(data)


class ConcurrentAppend(AppendBase):
    """複数のプロセスが同じ hook.jsonl へ同時に追記しても、行が欠けず・壊れず・重ならない（bash の >> の書き手との混在を含む）"""

    def setUp(self):
        AppendBase.setUp(self)
        self.procs = []

    def tearDown(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=WAIT_S)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    try:
                        stream.close()
                    except OSError:
                        pass
        AppendBase.tearDown(self)

    def start(self, argv):
        proc = subprocess.Popen(argv, cwd=self.tmp, env=envpolicy.child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        self.procs.append(proc)
        return proc

    @unittest.skipIf(BASH is None, "環境: bash が見つからない（Windows は Git Bash を入れる）")
    def test_python_and_bash_lines_neither_lost_nor_broken(self):
        for writer in range(WRITERS):
            self.start([sys.executable, "-I", "-B", "-c", WORKER, _SCRIPTS, self.home, self.path, str(writer), str(LINES)])
        self.start([BASH, "-c", BASH_WORKER, "bash", safe_io.to_slash(self.path), str(BASH_LINES)])
        for proc in self.procs:
            if proc.stdout.readline().strip() != "ready":
                _out, err = proc.communicate(timeout=WAIT_S)
                self.fail("書き手が始められない（終了コード %s）: %s" % (proc.returncode, err.strip()[-400:]))
        # 全員の準備ができてから一斉に始める
        for proc in self.procs:
            proc.stdin.write("go\n")
            proc.stdin.flush()
        codes, notes = [], []
        for proc in self.procs:
            _out, err = proc.communicate(timeout=WAIT_S)
            codes.append(proc.returncode)
            if err.strip():
                notes.append(err.strip()[-400:])
        self.assertEqual(codes, [0] * (WRITERS + 1), notes)
        data = self.content(self.path)
        rows = data.split(b"\n")
        python_rows, bash_rows, broken = set(), set(), 0
        for raw in rows[:-1]:
            try:
                row = json.loads(raw.decode("utf-8"))
            except ValueError:
                broken += 1
                continue
            if isinstance(row, dict) and sorted(row) == ["pad", "seq", "writer"] and \
                    row["pad"] == "p" * ((row["writer"] * 37 + row["seq"] * 11) % 200):
                python_rows.add((row["writer"], row["seq"]))
            elif isinstance(row, dict) and row.get("schema") == "bb.hook/1" and row.get("code") == "deny.deadline":
                bash_rows.add(row["elapsed_ms"])
            else:
                broken += 1
        summary = "python の行 %d/%d・bash の行 %d/%d・壊れた行 %d・行 %d" % (
            len(python_rows), WRITERS * LINES, len(bash_rows), BASH_LINES, broken, len(rows) - 1)
        self.assertEqual((len(python_rows), len(bash_rows), broken, len(rows) - 1), (WRITERS * LINES, BASH_LINES, 0, WRITERS * LINES + BASH_LINES),
                         summary + " " + " ".join(notes))
        # 最後の行も改行で終わり、CR が混ざらない（バイナリで書く）
        self.assertEqual((rows[-1], data.count(b"\r")), (b"", 0))


class AppendHandle(AppendBase):
    """追記の fd: 書く位置を持たず、継承しない。Windows で求める権利は追記だけで、書く位置を持つ権利を求めない"""

    def test_no_write_position_and_not_inherited(self):
        safe_io.append_bytes(self.path, b"first\n", self.roots)
        fd = safe_io._open_append(self.path, safe_io.FILE_MODE)
        try:
            self.assertFalse(os.get_inheritable(fd))
            # 位置を先頭へ動かしても、書いた行は末尾に足される（上書きしない）。fsync と fstat も通る
            os.lseek(fd, 0, os.SEEK_SET)
            self.assertEqual(os.write(fd, b"second\n"), 7)
            os.fsync(fd)
            self.assertTrue(stat.S_ISREG(os.fstat(fd).st_mode))
        finally:
            os.close(fd)
        self.assertEqual(self.content(self.path), b"first\nsecond\n")

    def fakes(self, calls, fd_error=None):
        """Windows の部品（_winapi と msvcrt）の代わり。呼び出しを calls に残す"""

        class FakeWinapi(object):
            @staticmethod
            def CreateFile(*args):
                calls.append(("CreateFile",) + args)
                return 7001

            @staticmethod
            def CloseHandle(handle):
                calls.append(("CloseHandle", handle))

        class FakeMsvcrt(object):
            @staticmethod
            def open_osfhandle(handle, flags):
                calls.append(("open_osfhandle", handle, flags))
                if fd_error is not None:
                    raise fd_error
                return 42

        return (mock.patch.object(safe_io, "IS_WINDOWS", True), mock.patch.object(safe_io, "_winapi", FakeWinapi, create=True),
                mock.patch.object(safe_io, "msvcrt", FakeMsvcrt, create=True))

    def test_windows_requests_only_append_right(self):
        # Windows の開き方の形（どの OS でも、Windows の部品の代わりを置いて確かめる）: 求める権利は FILE_APPEND_DATA だけで、書く位置を
        # 持つ権利（FILE_WRITE_DATA・GENERIC_WRITE・GENERIC_ALL）を含まない。共有は読みと書きだけ（削除を含めない）・無ければ作る・
        # 継承しない（security_attributes は 0）。fd にする flags に、CRT が書く前に末尾へ動かす O_APPEND と、文字の変換の O_TEXT を含めない
        calls = []
        first, second, third = self.fakes(calls)
        with first, second, third:
            self.assertEqual(safe_io._open_append(r"C:\x\hook.jsonl", safe_io.FILE_MODE), 42)
        self.assertEqual([call[0] for call in calls], ["CreateFile", "open_osfhandle"])
        _name, path, access, share, security, disposition, _attributes, template = calls[0]
        self.assertEqual((path, access, share, security, disposition, template),
                         (r"C:\x\hook.jsonl", FILE_APPEND_DATA, SHARE_READ_WRITE, 0, OPEN_ALWAYS, 0))
        self.assertEqual(access & (FILE_WRITE_DATA | GENERIC_WRITE | GENERIC_ALL), 0)
        self.assertEqual(calls[1][1], 7001)
        self.assertEqual(calls[1][2] & (os.O_APPEND | getattr(os, "O_TEXT", 0)), 0)

    def test_windows_closes_handle_when_fd_fails(self):
        # ハンドルを fd にできなければ、ハンドルを閉じてから止める。append_bytes は例外の種類とパスの長さだけを示す io にする
        calls = []
        first, second, third = self.fakes(calls, fd_error=OSError(24, "too many open files"))
        with first, second, third:
            error = self.assertKind("io", safe_io.append_bytes, self.path, b"x\n", self.roots)
            self.assertEqual(error.message, "追記のために開けません: OSError（パスは %d 文字）" % safe_io._path_length(self.path))
        self.assertEqual([call[0] for call in calls], ["CreateFile", "open_osfhandle", "CloseHandle"])
        self.assertEqual(calls[2], ("CloseHandle", 7001))
        self.assertFalse(os.path.lexists(self.path))


class NonAsciiPaths(AppendBase):
    NAMES = ("日本語の利用者", "ü é", "한글", "絵文字\U0001f600")

    def test_lines_go_to_the_right_place(self):
        # 追記した行が正しいファイルに入り、別の綴りのフォルダやファイルが増えない（古い版の Python では別の場所を指していた）
        for name in self.NAMES:
            with self.subTest(name=name):
                roots = safe_io.Roots([os.path.join(self.tmp, name)])
                folder = safe_io.ensure_dir(os.path.join(self.tmp, name, "control"), roots)
                path = os.path.join(folder, "記録.jsonl")
                for text in (b"first\n", b"second\n"):
                    safe_io.append_bytes(path, text, roots)
                self.assertEqual(self.content(path), b"first\nsecond\n")
                self.assertEqual(os.listdir(folder), ["記録.jsonl"])
        self.assertEqual(sorted(os.listdir(self.tmp)), sorted(["home", "outside"] + list(self.NAMES)))

    def opened_with(self, path, create_file):
        """Windows の部品の代わりを置いて開いたときの、開いた手段の並び（CreateFile は、見分けの綴りを除いた呼び出し）"""
        calls = []

        class FakeWinapi(object):
            @staticmethod
            def CreateFile(*args):
                if args[0].startswith("\ud800"):
                    self.assertEqual((args[1], args[4]), (0, 3), "見分けは、権利を求めず、作らない")
                    return create_file(args[0])
                calls.append("CreateFile")
                return 7001

            @staticmethod
            def CloseHandle(_handle):
                calls.append("CloseHandle")

        class FakeMsvcrt(object):
            @staticmethod
            def open_osfhandle(_handle, _flags):
                return 42

        def fake_open(dest, flags, mode):
            self.assertEqual(dest, path)
            self.assertTrue(flags & os.O_APPEND and flags & os.O_CREAT and mode == safe_io.FILE_MODE)
            calls.append("os.open")
            return 43

        with mock.patch.object(safe_io, "IS_WINDOWS", True), mock.patch.object(safe_io, "_winapi", FakeWinapi, create=True), \
                mock.patch.object(safe_io, "msvcrt", FakeMsvcrt, create=True), mock.patch.object(safe_io.os, "open", fake_open):
            safe_io._open_append(path, safe_io.FILE_MODE)
        return calls

    def test_old_python_uses_the_other_way(self):
        # 広い文字を渡せない版（UTF-8 にできない綴りで UnicodeEncodeError）の、ASCII でないパスだけが os.open になる
        def narrow(text):
            return text.encode("utf-8")

        def wide(_text):
            raise OSError(22, "invalid name")

        rows = ((r"C:\日本語\hook.jsonl", narrow, ["os.open"]), (r"C:\日本語\hook.jsonl", wide, ["CreateFile"]),
                (r"C:\x\hook.jsonl", narrow, ["CreateFile"]), (r"C:\x\hook.jsonl", wide, ["CreateFile"]),
                (r"C:\日本語\hook.jsonl", lambda _text: 5, ["CloseHandle", "CreateFile"]))
        for path, create_file, expected in rows:
            with self.subTest(path=path, expected=expected):
                self.assertEqual(self.opened_with(path, create_file), expected)


class AppendChecks(AppendBase):
    """開く前と後の確かめは、新しい開き方でも前と同じに働く（リンク・別のファイルへの差し替え・権利の拒否・フォルダ・長いパス）。
    表示にパスを出さない"""

    def test_swap_before_open_refused(self):
        # 確かめた後・開く前に、別のファイルが同じ名前へ置き換わると、開いた fd が開く前の lstat と食い違い、書かずに止める
        safe_io.append_bytes(self.path, b"a\n", self.roots)
        other = os.path.join(self.control, "other.jsonl")
        self.put(other, b"other\n")
        real = safe_io._refuse_non_regular

        def check_then_swap(dest):
            seen = real(dest)
            os.replace(other, dest)
            return seen

        with mock.patch.object(safe_io, "_refuse_non_regular", check_then_swap):
            error = self.assertKind("link", safe_io.append_bytes, self.path, b"b\n", self.roots)
        self.assertEqual(error.message, "追記先が入れ替わりました（パスは %d 文字）" % safe_io._path_length(self.path))
        self.assertEqual(self.content(self.path), b"other\n")
        # 止めた後もハンドルを閉じている（Windows は共有に削除を含めないので、閉じ忘れると消せない）
        os.remove(self.path)
        self.assertFalse(os.path.lexists(self.path))

    def test_swap_while_open(self):
        # 開いている間の差し替え: Windows は共有に削除を含めないので名前の変更が通らず、行は元のファイルに入る。POSIX は名前の変更が通り、
        # 開いた後の lstat が開いた fd と食い違うので、書かずに止める
        safe_io.append_bytes(self.path, b"a\n", self.roots)
        other = os.path.join(self.control, "other.jsonl")
        self.put(other, b"other\n")
        real_fstat = os.fstat
        outcome = []

        def fstat_then_swap(fd):
            if not outcome:
                try:
                    os.replace(other, self.path)
                    outcome.append("swapped")
                except PermissionError:
                    outcome.append("blocked")
            return real_fstat(fd)

        with mock.patch.object(safe_io.os, "fstat", fstat_then_swap):
            if os.name == "nt":
                safe_io.append_bytes(self.path, b"b\n", self.roots)
            else:
                error = self.assertKind("link", safe_io.append_bytes, self.path, b"b\n", self.roots)
                self.assertEqual(error.message, "追記先が入れ替わりました（パスは %d 文字）" % safe_io._path_length(self.path))
        if os.name == "nt":
            self.assertEqual(outcome, ["blocked"])
            self.assertEqual((self.content(self.path), self.content(other)), (b"a\nb\n", b"other\n"))
            # 書いた後はハンドルを閉じている（消せる）
            os.remove(self.path)
        else:
            self.assertEqual(outcome, ["swapped"])
            self.assertEqual(self.content(self.path), b"other\n")

    def test_file_link_refused(self):
        victim = os.path.join(self.outside, "victim.jsonl")
        self.put(victim, b"keep\n")
        try:
            os.symlink(victim, self.path)
        except (OSError, NotImplementedError):
            self.skipTest("環境: ファイルのシンボリックリンクを作れない（Windows は開発者モードか権限が要る）")
        error = self.assertKind("link", safe_io.append_bytes, self.path, b"x\n", self.roots)
        self.assertEqual(error.message, "書き込み先がリンクです（パスは %d 文字）" % safe_io._path_length(self.path))
        self.assertEqual(self.content(victim), b"keep\n")

    def test_folder_refused(self):
        folder = safe_io.ensure_dir(self.path, self.roots)
        error = self.assertKind("not_file", safe_io.append_bytes, folder, b"x\n", self.roots)
        self.assertEqual(error.message, "書き込み先が通常のファイルではありません（パスは %d 文字）" % safe_io._path_length(folder))

    def test_open_refused_by_rights(self):
        # 開けない（Windows は読み取り専用の属性、POSIX は権限）ときは、例外の種類とパスの長さだけを示す io で止め、元のファイルを変えない
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("環境: root は権限で拒まれない")
        safe_io.append_bytes(self.path, b"a\n", self.roots)
        os.chmod(self.path, stat.S_IREAD)
        try:
            error = self.assertKind("io", safe_io.append_bytes, self.path, b"b\n", self.roots)
        finally:
            os.chmod(self.path, stat.S_IREAD | stat.S_IWRITE)
        self.assertEqual(error.message, "追記のために開けません: PermissionError（パスは %d 文字）" % safe_io._path_length(self.path))
        self.assertEqual(self.content(self.path), b"a\n")

    def test_new_file_mode(self):
        # 追記で作ったファイル: POSIX は 0600。Windows は読み取り専用の属性を持たない（os.open の 0o600 と同じ）
        safe_io.append_bytes(self.path, b"a\n", self.roots)
        st = os.lstat(self.path)
        if os.name == "nt":
            self.assertEqual(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_READONLY, 0)
            self.assertTrue(st.st_mode & stat.S_IWRITE)
        else:
            self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)

    def test_long_path_like_replace(self):
        # Windows で長いパスを使えないときの上限を超える長さのパス: 追記は置き換えの書き込みと同じに振る舞う。長いパスを使える python と
        # 設定なら両方とも書け、使えなければ両方とも長いパスの案内つきの io で止まる（表示にパスを出さない）
        size = safe_io.WINDOWS_MAX_PATH + 5 - safe_io._path_length(self.control) - 1
        if not 20 <= size <= 240:
            self.skipTest("環境: 一時フォルダの長さで形を作れない")
        long_a = os.path.join(self.control, "a" * (size - 6) + ".jsonl")
        long_b = os.path.join(self.control, "b" * (size - 6) + ".jsonl")
        self.assertEqual(safe_io._path_length(long_a), safe_io.WINDOWS_MAX_PATH + 5)

        def outcome(function, path, data):
            try:
                function(path, data, self.roots)
            except safe_io.SafeIOError as exc:
                return exc
            return None

        appended = outcome(safe_io.append_bytes, long_a, b"x\n")
        replaced = outcome(safe_io.write_bytes, long_b, b"y\n")
        self.assertEqual(appended is None, replaced is None, (appended and appended.message, replaced and replaced.message))
        if appended is None:
            safe_io.append_bytes(long_a, b"z\n", self.roots)
            self.assertEqual((safe_io.read_bytes(long_a), safe_io.read_bytes(long_b)), (b"x\nz\n", b"y\n"))
            return
        hint = "パスが %d 文字で、Windows で長いパスを使えないときの上限（%d 文字）に届きます" % (
            safe_io.WINDOWS_MAX_PATH + 5, safe_io.WINDOWS_MAX_PATH)
        for error, what in ((appended, "追記のために開けません"), (replaced, "置き換えられません")):
            self.assertEqual(error.kind, "io")
            self.assertRegex(error.message, r"\A%s: [A-Za-z]+（%s" % (re.escape(what), re.escape(hint)))
            self.assertNotIn("aaaaaaaaaa", error.message)
            self.assertNotIn("bbbbbbbbbb", error.message)


if __name__ == "__main__":
    unittest.main()
