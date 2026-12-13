# core/safe_io の試験（AC-02 (v)・INV-46・2.1 の 12。リンク非追従・実体パスの封じ込め・対象の配下の拒否）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import shutil
import stat
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, safe_io  # noqa: E402


def make_dir_link(src, dst):
    """フォルダのリンクを作る（Windows は junction、POSIX は symlink）。作れなければ False"""
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(src, dst)
        else:
            os.symlink(src, dst, target_is_directory=True)
        return True
    except (OSError, AttributeError, ImportError):
        return False


class SafeIOBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-safeio-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.outside)
        self.roots = safe_io.Roots([self.home])
        safe_io.ensure_dir(self.home, self.roots)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def assertKind(self, kind, function, *args, **kwargs):
        with self.assertRaises(safe_io.SafeIOError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.kind, kind)
        return caught.exception


class Containment(SafeIOBase):
    def test_write_read_inside(self):
        folder = safe_io.ensure_dir(os.path.join(self.home, "control", "s1"), self.roots)
        path = os.path.join(folder, "window.json")
        data = safe_io.write_json(path, {"b": 1, "a": "日本"}, self.roots)
        self.assertEqual(data, b'{"a":"\xe6\x97\xa5\xe6\x9c\xac","b":1}\n')
        self.assertEqual(safe_io.read_json(path, base=self.home), {"a": "日本", "b": 1})
        self.assertEqual(os.listdir(folder), ["window.json"])

    def test_write_outside_refused(self):
        target = os.path.join(self.outside, "x.json")
        self.assertKind("outside", safe_io.write_bytes, target, b"x", self.roots)
        self.assertKind("outside", safe_io.ensure_dir, os.path.join(self.outside, "d"), self.roots)
        self.assertFalse(os.path.exists(target))

    def test_dotdot_escape_refused(self):
        sneaky = os.path.join(self.home, "..", "..", "x.json")
        self.assertKind("outside", safe_io.write_bytes, sneaky, b"x", self.roots)

    def test_target_inside_base_refused(self):
        target = safe_io.ensure_dir(os.path.join(self.home, "repo", "target"), self.roots)
        roots = safe_io.Roots([self.home], deny=[target])
        self.assertKind("denied", safe_io.write_bytes, os.path.join(target, "a.txt"), b"x", roots)
        self.assertKind("denied", safe_io.ensure_dir, os.path.join(target, "sub"), roots)
        self.assertKind("denied", safe_io.append_bytes, os.path.join(target, "a.txt"), b"x", roots)
        self.assertEqual(os.listdir(target), [])
        safe_io.write_bytes(os.path.join(self.home, "repo", "ok.txt"), b"x", roots)

    def test_no_base_refused(self):
        with self.assertRaises(safe_io.SafeIOError):
            safe_io.Roots([None, ""])

    def test_is_within(self):
        a = os.path.join(self.tmp, "a")
        self.assertTrue(safe_io.is_within(os.path.join(a, "b"), a))
        self.assertTrue(safe_io.is_within(a, a))
        self.assertFalse(safe_io.is_within(os.path.join(self.tmp, "ab"), a))
        self.assertFalse(safe_io.is_within(self.tmp, a))


class Links(SafeIOBase):
    def test_link_component_refused(self):
        real = safe_io.ensure_dir(os.path.join(self.home, "realdir"), self.roots)
        link = os.path.join(self.home, "linked")
        if not make_dir_link(real, link):
            self.skipTest("フォルダのリンクを作れない環境")
        self.assertKind("link", safe_io.write_bytes, os.path.join(link, "x.json"), b"x", self.roots)
        self.assertKind("link", safe_io.ensure_dir, os.path.join(link, "sub"), self.roots)
        self.assertEqual(os.listdir(real), [])

    def test_link_to_outside_refused(self):
        link = os.path.join(self.home, "out")
        if not make_dir_link(self.outside, link):
            self.skipTest("フォルダのリンクを作れない環境")
        with self.assertRaises(safe_io.SafeIOError):
            safe_io.write_bytes(os.path.join(link, "x.json"), b"x", self.roots)
        self.assertEqual(os.listdir(self.outside), [])

    def test_destination_link_refused_and_removed_safely(self):
        victim = os.path.join(self.outside, "victim")
        os.makedirs(victim)
        with open(os.path.join(victim, "keep.txt"), "w", encoding="utf-8") as handle:
            handle.write("keep")
        link = os.path.join(self.home, "state.json")
        if not make_dir_link(victim, link):
            self.skipTest("フォルダのリンクを作れない環境")
        self.assertTrue(safe_io.is_link_like(link))
        self.assertKind("link", safe_io.write_bytes, link, b"x", self.roots)
        self.assertKind("link", safe_io.append_bytes, link, b"x", self.roots)
        self.assertKind("link", safe_io.read_bytes, link)
        self.assertTrue(safe_io.remove_file(link, self.roots))
        self.assertFalse(os.path.lexists(link))
        self.assertEqual(os.listdir(victim), ["keep.txt"])

    def test_read_through_link_with_base_refused(self):
        real = safe_io.ensure_dir(os.path.join(self.home, "r2"), self.roots)
        safe_io.write_bytes(os.path.join(real, "a.txt"), b"a", self.roots)
        link = os.path.join(self.home, "l2")
        if not make_dir_link(real, link):
            self.skipTest("フォルダのリンクを作れない環境")
        self.assertKind("link", safe_io.read_bytes, os.path.join(link, "a.txt"), base=self.home)


class ReadWrite(SafeIOBase):
    def test_read_limits(self):
        path = os.path.join(self.home, "ten.bin")
        safe_io.write_bytes(path, b"0123456789", self.roots)
        self.assertEqual(safe_io.read_bytes(path, max_bytes=10), b"0123456789")
        self.assertKind("too_large", safe_io.read_bytes, path, max_bytes=9)
        self.assertIsNone(safe_io.read_bytes(os.path.join(self.home, "none"), missing_ok=True))
        self.assertIsNone(safe_io.read_bytes(os.path.join(self.home, "no", "dir", "x"), base=self.home, missing_ok=True))
        self.assertKind("missing", safe_io.read_bytes, os.path.join(self.home, "none"))
        self.assertKind("outside", safe_io.read_bytes, os.path.join(self.outside, "x"), base=self.home)
        self.assertKind("not_file", safe_io.read_bytes, self.home)

    def test_read_json_strict(self):
        path = os.path.join(self.home, "dup.json")
        safe_io.write_bytes(path, b'{"a":1,"a":2}', self.roots)
        with self.assertRaises(jsonio.JsonError):
            safe_io.read_json(path)

    def test_append_and_exclusive(self):
        path = os.path.join(self.home, "log.jsonl")
        safe_io.append_jsonl(path, {"seq": 1}, self.roots)
        safe_io.append_jsonl(path, {"seq": 2}, self.roots)
        self.assertEqual(safe_io.read_bytes(path), b'{"seq":1}\n{"seq":2}\n')
        lock = os.path.join(self.home, "x.lock")
        self.assertTrue(safe_io.create_exclusive(lock, b"1", self.roots))
        self.assertFalse(safe_io.create_exclusive(lock, b"2", self.roots))
        self.assertEqual(safe_io.read_bytes(lock), b"1")

    def test_replace_keeps_no_temp(self):
        path = os.path.join(self.home, "s.json")
        for index in range(3):
            safe_io.write_json(path, {"i": index}, self.roots)
        self.assertEqual(sorted(os.listdir(self.home)), ["s.json"])
        self.assertEqual(safe_io.read_json(path), {"i": 2})

    def test_remove_and_clear(self):
        folder = safe_io.ensure_dir(os.path.join(self.home, "nonce"), self.roots)
        for name in ("a.json", "b.json"):
            safe_io.write_bytes(os.path.join(folder, name), b"x", self.roots)
        self.assertEqual(safe_io.clear_dir_files(folder, self.roots), 2)
        self.assertFalse(os.path.exists(folder))
        self.assertFalse(safe_io.remove_file(os.path.join(self.home, "absent"), self.roots))
        self.assertKind("not_file", safe_io.remove_file, safe_io.ensure_dir(os.path.join(self.home, "d"), self.roots), self.roots)

    def test_set_mtime(self):
        path = os.path.join(self.home, "m.json")
        safe_io.write_bytes(path, b"x", self.roots)
        safe_io.set_mtime(path, 1795400000, self.roots)
        self.assertEqual(int(safe_io.mtime_nofollow(path)), 1795400000)

    @unittest.skipIf(os.name == "nt", "Windows は権限を変えない（4.6）")
    def test_posix_modes(self):
        folder = safe_io.ensure_dir(os.path.join(self.home, "p"), self.roots)
        path = os.path.join(folder, "f.json")
        safe_io.write_bytes(path, b"x", self.roots)
        self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


class TempNameAndLongPath(SafeIOBase):
    """一時ファイルの名前（.<16 桁>.tmp。書き先の名前を含めない）と、書き込みの失敗の表示（例外の種類とパスの長さ。パスそのものは
    出さない。Windows で長いパスを使えないときの上限に届いた失敗には案内を添える）。Python 3.9.8 は Windows で 260 文字を超える
    パスを作れず、書き先の名前を含む一時ファイル（evidence の .<sha256>.txt.<12 桁>.tmp）が先に上限に届いていた"""

    def test_temp_name_short_and_same_folder(self):
        calls = []
        real_replace = os.replace

        def spy(src, dst, *args, **kwargs):
            calls.append((src, dst))
            return real_replace(src, dst, *args, **kwargs)

        folder = safe_io.ensure_dir(os.path.join(self.home, "evidence", "BB-00000000-0001"), self.roots)
        long_name = "e" * 64 + ".txt"
        with mock.patch.object(safe_io.os, "replace", spy):
            safe_io.write_bytes(os.path.join(folder, long_name), b"x", self.roots)
            safe_io.write_bytes(os.path.join(folder, "s.json"), b"y", self.roots)
        self.assertEqual(len(calls), 2)
        for src, dst in calls:
            # 書き先と同じフォルダ（原子的な置き換え）で、名前は書き先によらず 21 文字
            self.assertRegex(os.path.basename(src), r"\A\.[0-9a-f]{16}\.tmp\Z")
            self.assertEqual(os.path.dirname(src), os.path.dirname(dst))
        self.assertNotEqual(calls[0][0], calls[1][0])
        self.assertEqual(sorted(os.listdir(folder)), sorted([long_name, "s.json"]))

    def test_error_display_length_not_path(self):
        class NameTooLong(OSError):
            winerror = 206

        long_path = "C:/" + "a" * 300
        with mock.patch.object(safe_io, "IS_WINDOWS", True):
            hit = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), long_path)
            folder = safe_io._io_error("フォルダを作れません", NameTooLong(), "C:/" + "a" * 250, safe_io.WINDOWS_MAX_DIR)
            other = safe_io._io_error("一時ファイルを作れません", PermissionError(13, "x"), long_path)
            short = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), "C:/" + "a" * 100)
        with mock.patch.object(safe_io, "IS_WINDOWS", False):
            posix = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), long_path)
        self.assertEqual((hit.kind, hit.exit_code), ("io", 13))
        self.assertEqual(hit.message, "一時ファイルを作れません: FileNotFoundError（パスが 303 文字で、Windows で長いパスを使えないときの"
                                      "上限（260 文字）に届きます。長いパスを有効にするか、ホーム・作業の場所・顧客と対象の名前を短くしてください）")
        self.assertIn("パスが 253 文字で、Windows で長いパスを使えないときの上限（248 文字）に届きます", folder.message)
        self.assertEqual(other.message, "一時ファイルを作れません: PermissionError（パスは 303 文字）")
        self.assertEqual(short.message, "一時ファイルを作れません: FileNotFoundError（パスは 103 文字）")
        self.assertEqual(posix.message, "一時ファイルを作れません: FileNotFoundError（パスは 303 文字）")
        for error in (hit, folder, other, short, posix):
            self.assertNotIn("aaaa", error.message)
            self.assertNotIn("\n", error.message)

    def test_windows_length_counts_utf16_units(self):
        # Windows の長さは Windows の数え方（UTF-16 の単位。補助面の文字は 2）で上限に当て、表示も同じ数にする。ほかの OS は
        # Python の文字数
        emoji = chr(0x1F600)
        over = "C:/" + emoji * 130  # Python の文字数 133・UTF-16 の単位 263
        under = "C:/" + emoji * 128  # 131・259
        with mock.patch.object(safe_io, "IS_WINDOWS", True):
            self.assertEqual((safe_io._path_length(over), safe_io._path_length(under)), (263, 259))
            self.assertEqual(safe_io._path_length("a" + chr(0xD800) + "b"), 3)
            hit = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), over)
            miss = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), under)
        with mock.patch.object(safe_io, "IS_WINDOWS", False):
            posix = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), over)
        self.assertEqual(hit.message, "一時ファイルを作れません: FileNotFoundError（パスが 263 文字で、Windows で長いパスを使えないときの"
                                      "上限（260 文字）に届きます。長いパスを有効にするか、ホーム・作業の場所・顧客と対象の名前を短くしてください）")
        self.assertEqual(miss.message, "一時ファイルを作れません: FileNotFoundError（パスは 259 文字）")
        self.assertEqual(posix.message, "一時ファイルを作れません: FileNotFoundError（パスは 133 文字）")

    def test_folder_not_seen_after_mkdir_shows_length_not_path(self):
        # 作った直後にフォルダが見えない（競合か、長いパスを扱えない python）ときも、パスそのものを出さず、ほかの書き込みの失敗と
        # 同じ形（例外の種類とパスの長さ。Windows で上限に届けば案内）で止める
        name = "BB-00000000-0001"
        folder = os.path.join(self.home, "evidence", name)
        real_lstat = safe_io.lstat_or_none

        def unseen(path):
            return None if os.path.basename(path) == name else real_lstat(path)

        with mock.patch.object(safe_io, "lstat_or_none", unseen):
            error = self.assertKind("io", safe_io.ensure_dir, folder, self.roots)
        self.assertEqual(error.exit_code, 13)
        self.assertEqual(error.message, "フォルダを作れません: FileNotFoundError（パスは %d 文字）" % safe_io._path_length(folder))
        self.assertNotIn(name, error.message)
        self.assertNotIn("evidence", error.message)
        with mock.patch.object(safe_io, "lstat_or_none", unseen), mock.patch.object(safe_io, "IS_WINDOWS", True), \
                mock.patch.object(safe_io, "WINDOWS_MAX_DIR", 10):
            error = self.assertKind("io", safe_io.ensure_dir, folder, self.roots)
        self.assertIn("Windows で長いパスを使えないときの上限（10 文字）に届きます", error.message)
        self.assertNotIn(name, error.message)

    def test_temp_create_failure(self):
        real_open = os.open

        def failing(path, *args, **kwargs):
            if str(path).endswith(".tmp"):
                raise FileNotFoundError(2, "x")
            return real_open(path, *args, **kwargs)

        with mock.patch.object(safe_io.os, "open", failing):
            error = self.assertKind("io", safe_io.write_bytes, os.path.join(self.home, "s.json"), b"x", self.roots)
        self.assertEqual(error.message, "一時ファイルを作れません: FileNotFoundError（パスは %d 文字）" % (len(self.home) + 1 + 21))
        self.assertEqual(os.listdir(self.home), [])

    def test_replace_failure_too_long(self):
        path = os.path.join(self.home, "r.json")

        def failing(src, dst, *args, **kwargs):
            raise FileNotFoundError(2, "x")

        # 一時ファイルの名前は書き先より短いことがあり、長いパスを使えないときは置き換えで初めて失敗する（上限を短くして形を作る）
        with mock.patch.object(safe_io, "IS_WINDOWS", True), mock.patch.object(safe_io, "WINDOWS_MAX_PATH", 10), \
                mock.patch.object(safe_io.os, "replace", failing):
            error = self.assertKind("io", safe_io.write_bytes, path, b"x", self.roots)
        self.assertTrue(error.message.startswith("置き換えられません: FileNotFoundError（パスが "), error.message)
        self.assertIn("上限（10 文字）に届きます", error.message)
        self.assertEqual(os.listdir(self.home), [])
        # 上限に届かない置き換えの失敗は、今までどおり OSError のまま上がる（一時ファイルは残さない）
        with mock.patch.object(safe_io.os, "replace", failing):
            with self.assertRaises(FileNotFoundError):
                safe_io.write_bytes(path, b"x", self.roots)
        self.assertEqual(os.listdir(self.home), [])


class RefusalDisplay(SafeIOBase):
    """拒否と失敗の表示（SafeIOError の文）は、どの種類（link・missing・not_dir・not_file・outside・denied・too_large・io）でも
    パスそのものを出さない（パスには顧客と対象の名前が入り得る）。種類を文で示し、パスの長さ（Windows は UTF-16 の単位）だけを添える"""

    MARK = "acme-secret-slug"

    def assertShown(self, error, path=None):
        """表示に名前の目印・一時フォルダの綴り・改行が無く、末尾がパスの長さ（path を渡せばその長さ）"""
        message = error.message
        for hidden in (self.MARK, self.tmp, safe_io.to_slash(self.tmp)):
            self.assertNotIn(hidden, message)
        self.assertNotIn("\n", message)
        if path is None:
            self.assertRegex(message, r"（パスは [0-9]+ 文字）\Z")
        else:
            self.assertTrue(message.endswith("（パスは %d 文字）" % safe_io._path_length(path)), message)

    def test_each_kind_without_path(self):
        mark = safe_io.ensure_dir(os.path.join(self.home, self.MARK), self.roots)
        # outside（書き込みと読み取りの基点の外）
        out = os.path.join(self.outside, self.MARK)
        error = self.assertKind("outside", safe_io.write_bytes, os.path.join(out, "x.json"), b"x", self.roots)
        self.assertEqual(error.message, "書き込みの基点の外です（パスは %d 文字）" % safe_io._path_length(out))
        self.assertShown(self.assertKind("outside", safe_io.read_bytes, os.path.join(out, "x.json"), base=self.home), out)
        self.assertShown(self.assertKind("outside", safe_io.ensure_dir, os.path.join(out, "d"), self.roots), os.path.join(out, "d"))
        # missing（経路のフォルダ・読む先・消す先・時刻を変える先・基点）
        error = self.assertKind("missing", safe_io.read_bytes, os.path.join(mark, "no", "x.json"), base=self.home)
        self.assertEqual(error.message, "フォルダがありません（パスは %d 文字）" % safe_io._path_length(os.path.join(mark, "no")))
        absent = os.path.join(mark, "x.json")
        self.assertShown(self.assertKind("missing", safe_io.read_bytes, absent), absent)
        self.assertShown(self.assertKind("missing", safe_io.remove_file, absent, self.roots, missing_ok=False), absent)
        self.assertShown(self.assertKind("missing", safe_io.set_mtime, absent, 1795400000, self.roots), absent)
        gone = os.path.join(self.tmp, self.MARK + "-base")
        error = self.assertKind("missing", safe_io.write_bytes, os.path.join(gone, "x.json"), b"x", safe_io.Roots([gone]))
        self.assertEqual(error.message, "基点がありません（パスは %d 文字）" % safe_io._path_length(gone))
        # not_dir（経路の途中が通常のファイル）
        plain = os.path.join(mark, "plain")
        safe_io.write_bytes(plain, b"x", self.roots)
        error = self.assertKind("not_dir", safe_io.write_bytes, os.path.join(plain, "x.json"), b"x", self.roots)
        self.assertEqual(error.message, "経路がフォルダではありません（パスは %d 文字）" % safe_io._path_length(plain))
        # not_file（書き先・読む先・消す先がフォルダ）
        self.assertShown(self.assertKind("not_file", safe_io.write_bytes, mark, b"x", self.roots), mark)
        self.assertShown(self.assertKind("not_file", safe_io.read_bytes, mark), mark)
        self.assertShown(self.assertKind("not_file", safe_io.remove_file, mark, self.roots), mark)
        # too_large・文字コードの違い
        odd = os.path.join(mark, "odd.txt")
        safe_io.write_bytes(odd, b"\xff\xfe", self.roots)
        self.assertShown(self.assertKind("too_large", safe_io.read_bytes, odd, max_bytes=1), odd)
        self.assertShown(self.assertKind("io", safe_io.read_text, odd), odd)
        # denied（対象の配下）
        roots = safe_io.Roots([self.home], deny=[mark])
        error = self.assertKind("denied", safe_io.write_bytes, os.path.join(mark, "a.txt"), b"x", roots)
        self.assertEqual(error.message, "対象の配下には書き込みません（パスは %d 文字）" % safe_io._path_length(os.path.join(mark, "a.txt")))

    def test_links_without_path(self):
        real = safe_io.ensure_dir(os.path.join(self.home, "real"), self.roots)
        link = os.path.join(self.home, self.MARK)
        if not make_dir_link(real, link):
            self.skipTest("フォルダのリンクを作れない環境")
        error = self.assertKind("link", safe_io.write_bytes, os.path.join(link, "x.json"), b"x", self.roots)
        self.assertEqual(error.message, "経路にリンクがあります（パスは %d 文字）" % safe_io._path_length(link))
        self.assertShown(self.assertKind("link", safe_io.ensure_dir, os.path.join(link, "sub"), self.roots), link)
        self.assertShown(self.assertKind("link", safe_io.read_bytes, os.path.join(link, "a.txt"), base=self.home), link)
        self.assertShown(self.assertKind("link", safe_io.write_bytes, link, b"x", self.roots), link)
        self.assertShown(self.assertKind("link", safe_io.append_bytes, link, b"x", self.roots), link)
        self.assertShown(self.assertKind("link", safe_io.read_bytes, link), link)

    def test_long_path_hint_is_kept_for_io(self):
        # 書き込みの失敗（io）は今までどおり例外の種類と長さ（上限に届けば長いパスの案内）。拒否の表示と同じく名前を出さない
        long_path = os.path.join(self.tmp, self.MARK, "a" * 300)
        with mock.patch.object(safe_io, "IS_WINDOWS", True):
            error = safe_io._io_error("一時ファイルを作れません", FileNotFoundError(2, "x"), long_path)
        self.assertNotIn(self.MARK, error.message)
        self.assertIn("に届きます", error.message)

    def test_no_path_in_the_source(self):
        # 文にパス（to_slash の綴り）を入れる SafeIOError は無い（拒否を足すときも _path_note か _io_error を使う）
        with open(safe_io.__file__, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual(re.findall(r"SafeIOError\([^\n]*to_slash", source), [])
        self.assertGreater(source.count("_path_note("), 20)


if __name__ == "__main__":
    unittest.main()
