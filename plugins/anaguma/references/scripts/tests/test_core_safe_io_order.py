# safe_io の基点の確かめの順の試験（LD-93 の (2)）。経路の途中のリンク・junction を、realpath がたどる前に lstat で止める
# - 読み取り（read_bytes の base）・書き込み（write_bytes などの _resolve_for_write）・フォルダの作成（ensure_dir）
# - realpath を、リンクの下の綴りで呼ばれたら失敗する偽物に差し替えて、呼ばれずに link で止まることを確かめる
# - どの基点の綴りの中にも無い綴りは、realpath を呼ばずに outside で拒む（基点から確かめられない綴りをたどらない）
# - 基点を別の綴り（基点の上のリンク。利用者の環境の junction など）で渡したときは、その綴りから各部分を確かめる
# Windows は junction（権限が要らない）、ほかの OS はシンボリックリンクでフォルダのリンクを作る。作れなければ「環境」で
# 未実施にする。リンクの先はローカルの一時フォルダだけ（ネットワークは使わない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import shutil
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import safe_io  # noqa: E402


def _fold(text):
    return os.path.normcase(os.path.abspath(text))


class Followed(AssertionError):
    """realpath が、たどってはいけない綴り（リンクの下・基点の外）で呼ばれた"""


@contextlib.contextmanager
def realpath_must_not_follow(*prefixes):
    """os.path.realpath を、prefixes のどれかとその下の綴りで呼ばれたら失敗する偽物に差し替える（ほかの綴りは元の関数に渡す）"""
    original = os.path.realpath
    calls = []
    folded = [_fold(prefix) for prefix in prefixes]

    def fake(path, *args, **kwargs):
        text = _fold(os.fspath(path))
        for prefix in folded:
            if text == prefix or text.startswith(prefix + os.sep):
                calls.append(text)
                raise Followed(text)
        return original(path, *args, **kwargs)

    with mock.patch.object(os.path, "realpath", fake):
        yield calls


def make_dir_link(target, link):
    """ローカルのフォルダへのリンク（Windows は junction、ほかはシンボリックリンク）。作れなければ False"""
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(target, link)
        else:
            os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError, ImportError, AttributeError):
        return False


def remove_link(link):
    """リンクそのものだけを外す（先には触れない）"""
    try:
        if os.name == "nt" and os.path.isdir(link):
            os.rmdir(link)
        elif os.path.lexists(link):
            os.unlink(link)
    except OSError:
        pass


class Order(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-sio-order-"))
        self.base = os.path.join(self.tmp, "base")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(os.path.join(self.base, "plain"))
        os.makedirs(os.path.join(self.outside, "sub"))
        with open(os.path.join(self.outside, "sub", "f.txt"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("outside\n")
        self.links = []
        self.link = os.path.join(self.base, "link")
        self.make_link(self.outside, self.link)
        self.roots = safe_io.Roots([self.base])

    def tearDown(self):
        for link in reversed(self.links):
            remove_link(link)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_link(self, target, link):
        if not make_dir_link(target, link):
            self.skipTest("環境: フォルダのリンクを作れない")
        self.links.append(link)

    def assert_stop(self, kind, func, *prefixes):
        with realpath_must_not_follow(*(prefixes or (self.link,))) as calls:
            with self.assertRaises(safe_io.SafeIOError) as caught:
                func()
        self.assertEqual(caught.exception.kind, kind)
        self.assertEqual(calls, [])
        return caught.exception

    def outside_listing(self):
        return sorted(os.listdir(os.path.join(self.outside, "sub")))

    def test_read_through_link_stops_before_realpath(self):
        path = os.path.join(self.link, "sub", "f.txt")
        self.assert_stop("link", lambda: safe_io.read_bytes(path, base=self.base))
        self.assert_stop("link", lambda: safe_io.read_json(path, base=self.base, missing_ok=True))
        self.assert_stop("link", lambda: safe_io.read_text(path, base=self.base))

    def test_write_through_link_stops_before_realpath(self):
        self.assert_stop("link", lambda: safe_io.write_bytes(os.path.join(self.link, "sub", "new.txt"), b"x", self.roots))
        self.assert_stop("link", lambda: safe_io.append_bytes(os.path.join(self.link, "sub", "f.txt"), b"x", self.roots))
        self.assert_stop("link", lambda: safe_io.create_exclusive(os.path.join(self.link, "sub", "new.txt"), b"x", self.roots))
        self.assert_stop("link", lambda: safe_io.remove_file(os.path.join(self.link, "sub", "f.txt"), self.roots))
        self.assert_stop("link", lambda: safe_io.set_mtime(os.path.join(self.link, "sub", "f.txt"), 0, self.roots))
        self.assertEqual(self.outside_listing(), ["f.txt"])

    def test_ensure_dir_through_link_stops_before_realpath(self):
        self.assert_stop("link", lambda: safe_io.ensure_dir(os.path.join(self.link, "sub", "deeper"), self.roots))
        self.assertFalse(os.path.exists(os.path.join(self.outside, "sub", "deeper")))

    def test_outside_spelling_refused_without_realpath(self):
        # 基点の綴りの外は、基点から確かめられないので realpath を呼ばずに拒む（その先にリンクがあってもたどらない）
        path = os.path.join(self.outside, "sub", "f.txt")
        error = self.assert_stop("outside", lambda: safe_io.read_bytes(path, base=self.base), self.outside)
        self.assertEqual(error.exit_code, 1)
        self.assert_stop("outside", lambda: safe_io.read_json(path, base=self.base, missing_ok=True), self.outside)
        self.assert_stop("outside", lambda: safe_io.write_bytes(os.path.join(self.outside, "sub", "new.txt"), b"x", self.roots),
                         self.outside)
        self.assert_stop("outside", lambda: safe_io.ensure_dir(os.path.join(self.outside, "new"), self.roots), self.outside)
        self.assertEqual(self.outside_listing(), ["f.txt"])
        self.assertFalse(os.path.exists(os.path.join(self.outside, "new")))

    def test_plain_paths_still_work(self):
        with realpath_must_not_follow(self.link) as calls:
            safe_io.ensure_dir(os.path.join(self.base, "plain", "a", "b"), self.roots)
            safe_io.write_bytes(os.path.join(self.base, "plain", "a", "b", "f.txt"), b"x", self.roots)
            self.assertEqual(safe_io.read_bytes(os.path.join(self.base, "plain", "a", "b", "f.txt"), base=self.base), b"x")
            # 無い場所の読み取りは missing（missing_ok なら None）のまま
            self.assertIsNone(safe_io.read_bytes(os.path.join(self.base, "plain", "nope", "f.txt"), base=self.base, missing_ok=True))
            with self.assertRaises(safe_io.SafeIOError) as caught:
                safe_io.read_bytes(os.path.join(self.base, "plain", "nope", "f.txt"), base=self.base)
            self.assertEqual(caught.exception.kind, "missing")
        self.assertEqual(calls, [])

    def test_alias_base_spelling(self):
        # 基点を、基点の上のリンク（利用者の環境）を通る綴りで渡す。その綴りの下の各部分を確かめ、ふつうの読み書きは通す
        alias = os.path.join(self.tmp, "alias")
        self.make_link(self.base, alias)
        roots = safe_io.Roots([alias])
        with realpath_must_not_follow(self.link, os.path.join(alias, "link")) as calls:
            folder = safe_io.ensure_dir(os.path.join(alias, "plain", "z"), roots)
            self.assertTrue(safe_io.same_path(folder, os.path.join(self.base, "plain", "z")))
            safe_io.write_bytes(os.path.join(alias, "plain", "z", "f.txt"), b"y", roots)
            self.assertEqual(safe_io.read_bytes(os.path.join(alias, "plain", "z", "f.txt"), base=alias), b"y")
            # 基点の綴りが実体パスのとき（渡した綴りの外で実体パスの中）も、実体パスから各部分を確かめて読む
            self.assertEqual(safe_io.read_bytes(os.path.join(self.base, "plain", "z", "f.txt"), base=alias), b"y")
        self.assertEqual(calls, [])
        # 渡した綴りの下のリンクも、realpath の前に止まる
        prefixes = (os.path.join(alias, "link"), self.link)
        self.assert_stop("link", lambda: safe_io.write_bytes(os.path.join(alias, "link", "sub", "new.txt"), b"x", roots), *prefixes)
        self.assert_stop("link", lambda: safe_io.ensure_dir(os.path.join(alias, "link", "sub", "d"), roots), *prefixes)
        self.assert_stop("link", lambda: safe_io.read_bytes(os.path.join(alias, "link", "sub", "f.txt"), base=alias), *prefixes)
        self.assert_stop("link", lambda: safe_io.read_bytes(os.path.join(self.link, "sub", "f.txt"), base=alias), *prefixes)
        self.assertEqual(self.outside_listing(), ["f.txt"])

    def test_fake_is_effective(self):
        with realpath_must_not_follow(self.link) as calls:
            with self.assertRaises(Followed):
                os.path.realpath(os.path.join(self.link, "sub"))
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
