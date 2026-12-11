# core/gitshape の試験（LD-99 の (3)(4)(6)(7)・LD-106 の (5)(6)。git の探索の形の判定。git を呼ばない）
# - LD-106 の (5): Windows でない OS の受け入れの判定の権限（_access の偽物）。(6): core.worktree の綴りの完全一致
# - canonical_value: gitfile・commondir の値（末尾の CR・LF を除いたバイト列）の正規の形。Windows と、ほかの OS の規則の両方
# - head_form_ok・gitfile_value・strip_line_end: git と同じ切り出しと、進む側の厳しい形
# - locate・vet_value: 基点と結んで字句どおりに解いた経路でもネットワークの綴りを確かめてから（netspell.path_network の base）、
#   元の綴りのまま部分ごとに lstat する（lstat の偽物で、リンクの下とネットワークの綴りのパスを一度も lstat しないことを確かめる）
# - 綴りは区切りの文字とドライブの文字を chr から組み立てる。ホスト名は予約のドメインだけ
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import gitshape, netspell  # noqa: E402

B = chr(92)
DRIVE = chr(67) + ":"
HOST = "attacker.example"


def enc(text):
    return text.encode("utf-8")


class CanonicalValue(unittest.TestCase):
    """正規の形でない値は受けない（INVALID の NONCANONICAL）。ネットワークの綴りは NETWORK"""

    ACCEPTED_BOTH = (
        ("commondir", "../..", False, 2, []),
        ("submodule", "../.git/modules/sub", False, 1, [".git", "modules", "sub"]),
        ("relative-down", "sub/.git", False, 0, ["sub", ".git"]),
        ("inner-space", "my repo/.git", False, 0, ["my repo", ".git"]),
        ("japanese", "リポジトリ/.git", False, 0, ["リポジトリ", ".git"]),
    )
    REFUSED_BOTH = (
        ("empty", b""),
        ("invalid-utf8", b"ev\xffil"),
        ("nul", b"a\x00b"),
        ("cr", b"a\rb"),
        ("lf", b"a\nb"),
        ("vt", b"a\x0bb"),
        ("ff", b"a\x0cb"),
        ("del", b"a\x7fb"),
        ("nel", enc("a" + chr(0x85) + "b")),
        ("line-separator", enc("evil" + chr(0x2028) + "x")),
        ("paragraph-separator", enc("evil" + chr(0x2029) + "x")),
        ("leading-space", b" evil"),
        ("trailing-space", b"evil "),
        ("leading-tab", b"\tevil"),
        ("leading-ideographic-space", enc(chr(0x3000) + "evil")),
        ("trailing-nbsp", enc("evil" + chr(0xA0))),
        ("bom", enc(chr(0xFEFF) + "evil")),
        ("zero-width-space", enc("ev" + chr(0x200B) + "il")),
        ("bidi-override", enc("ev" + chr(0x202E) + "il")),
        ("quoted", b'"evil"'),
        ("inner-quote", b'ev"il'),
        ("double-separator", b"a//b"),
        ("trailing-separator", b"a/b/"),
        ("dot", b"./a"),
        ("inner-dot", b"a/./b"),
        ("only-dot", b"."),
        ("dotdot-after-name", b"a/../b"),
        ("trailing-dotdot", b"a/.."),
        ("trailing-dot-part", b"repo./x"),
        ("trailing-space-part", b"repo /x"),
        ("leading-space-part", b"a/ b"),
        ("three-dots", b"..."),
    )

    def check(self, data, windows):
        return gitshape.canonical_value(data, windows=windows)

    def test_accepted(self):
        for windows in (True, False):
            for row_id, text, absolute, up, parts in self.ACCEPTED_BOTH:
                with self.subTest(id=row_id, windows=windows):
                    value, problem = self.check(enc(text), windows)
                    self.assertIsNone(problem)
                    self.assertEqual((value.text, value.absolute, value.up, value.parts), (text, absolute, up, parts))

    def test_absolute_forms(self):
        value, problem = self.check(b"/home/u/repo/.git/worktrees/wt", False)
        self.assertEqual((problem, value.absolute, value.drive, value.parts), (None, True, "", ["home", "u", "repo", ".git", "worktrees", "wt"]))
        for text in (DRIVE + "/Users/u/repo/.git", DRIVE + B + "Users" + B + "u" + B + "repo" + B + ".git"):
            with self.subTest(text=text):
                value, problem = self.check(enc(text), True)
                self.assertEqual((problem, value.absolute, value.drive, value.parts), (None, True, DRIVE, ["Users", "u", "repo", ".git"]))
        # ほかの OS では \ はファイル名の文字（git も同じに読む）
        value, problem = self.check(enc("a" + B + "b"), False)
        self.assertEqual((problem, value.parts), (None, ["a" + B + "b"]))

    def test_refused(self):
        for windows in (True, False):
            for row_id, data in self.REFUSED_BOTH:
                with self.subTest(id=row_id, windows=windows):
                    self.assertEqual(self.check(data, windows), (None, gitshape.INVALID))
        self.assertEqual(self.check(b"/a/../b", False), (None, gitshape.INVALID))

    def test_refused_on_windows(self):
        rows = (
            ("driveless-backslash", B + "Users" + B + "x"),
            ("driveless-slash", "/Users/x"),
            ("drive-relative", DRIVE + "relative"),
            ("drive-only", DRIVE),
            ("colon-in-relative", "a:b"),
            ("colon-after-drive", DRIVE + "/a:b"),
            ("less-than", "a<b"),
            ("pipe", "a|b"),
            ("star", "a*b"),
            ("question", "a?b"),
            ("device", "x/NUL"),
            ("device-extension", "x/con.txt"),
            ("device-com", "COM1/x"),
            ("device-superscript", "lpt" + chr(0xB9)),
            ("double-backslash-inner", "a" + B * 2 + "b"),
            ("trailing-backslash", "a" + B),
        )
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.assertEqual(self.check(enc(text), True), (None, gitshape.INVALID))
        for text in ("/Users/x", "a:b", "x/NUL", "a<b"):
            with self.subTest(posix=text):
                value, problem = self.check(enc(text), False)
                self.assertIsNone(problem, text)

    def test_network(self):
        rows = (
            ("unc", B * 2 + HOST + B + "s"),
            ("slash", "/" * 2 + HOST + "/s"),
            ("nt", B + "??" + B + "UNC" + B + HOST),
            ("extended", B * 2 + "?" + B + "UNC" + B + HOST),
            ("leading-space-unc", " " + B * 2 + HOST + B + "s"),
            ("ideographic-space-unc", chr(0x3000) + "/" * 2 + HOST),
        )
        for windows in (True, False):
            for row_id, text in rows:
                with self.subTest(id=row_id, windows=windows):
                    self.assertEqual(self.check(enc(text), windows), (None, gitshape.NETWORK))
        # N4: Windows でない OS の /net は、正規化した綴りでも当たる
        for text in ("/net/" + HOST + "/s", "/./net/" + HOST, "/usr/../net/" + HOST, "/NET/" + HOST):
            with self.subTest(posix=text):
                self.assertEqual(self.check(enc(text), False), (None, gitshape.NETWORK))


class Extraction(unittest.TestCase):
    """git と同じ切り出し（gitfile は先頭が「gitdir: 」・末尾の CR と LF だけを除く。commondir は末尾の CR と LF だけ）"""

    def test_gitfile_value(self):
        rows = (
            (b"gitdir: ../x\n", b"../x"),
            (b"gitdir: ../x\r\n", b"../x"),
            (b"gitdir: ../x\n\n\r", b"../x"),
            (b"gitdir:  evil\n", b" evil"),
            (b"gitdir: evil \n", b"evil "),
            (b"gitdir: a\nsecond line\n", b"a\nsecond line"),
            (b"gitdir:x\n", None),
            (b"GITDIR: x\n", None),
            (b" gitdir: x\n", None),
            (b"gitdir: \n", None),
            (b"", None),
        )
        for data, expected in rows:
            with self.subTest(data=data):
                self.assertEqual(gitshape.gitfile_value(data), expected)

    def test_strip_line_end(self):
        self.assertEqual(gitshape.strip_line_end(b" common\r\n"), b" common")
        self.assertEqual(gitshape.strip_line_end(b"common\x0b\n"), b"common\x0b")
        self.assertEqual(gitshape.strip_line_end(b"\n\r\n"), b"")

    def test_head_form(self):
        oid40 = b"0123456789abcdef0123456789abcdef01234567"
        oid64 = oid40 + b"0123456789abcdef01234567"
        accepted = (b"ref: refs/heads/main\n", b"ref: refs/heads/feature/x-1\n", enc("ref: refs/heads/機能\n"), oid40 + b"\n", oid64 + b"\n")
        refused = (
            b" ref: refs/heads/main\n", b"ref:refs/heads/main\n", b"ref:  refs/heads/main\n", b"ref:\trefs/heads/main\n",
            b"ref:\x0brefs/heads/main\n", enc("ref:" + chr(0x3000) + "refs/heads/main\n"), b"ref: refs/heads/main",
            b"ref: refs/heads/main\r\n", b"ref: refs/heads/main\n\n", b"ref: refs/\n", b"ref: refs/heads/ma in\n",
            enc("ref: refs/heads/ma" + chr(0xA0) + "in\n"), enc("ref: refs/heads/m" + chr(0x200B) + "\n"),
            b"ref: heads/main\n", oid40.upper() + b"\n", oid40 + b" x\n", oid40, oid40[:39] + b"\n", b"ref: refs/heads/\xff\n", b"",
        )
        for data in accepted:
            with self.subTest(accepted=data):
                self.assertTrue(gitshape.head_form_ok(data))
        for data in refused:
            with self.subTest(refused=data):
                self.assertFalse(gitshape.head_form_ok(data))


class _Stat(object):
    def __init__(self, mode, size=0):
        self.st_mode = mode
        self.st_size = size
        self.st_file_attributes = 0


class FakeTree(object):
    """lstat の偽物（パスの綴りどおりに引く。ネットワークの綴りやリンクの下を引いたら失敗する）"""

    def __init__(self, dirs=(), links=()):
        self.dirs = set(dirs)
        self.links = set(links)
        self.calls = []

    def __call__(self, path):
        self.calls.append(path)
        if netspell.network_spelling(path) or "/net/" in path.replace(B, "/").lower():
            raise AssertionError("ネットワークの綴りを lstat した: " + path)
        for link in self.links:
            if path.startswith(link + "/") or path.startswith(link + B):
                raise AssertionError("リンクの下を lstat した: " + path)
        if path in self.links:
            return _Stat(stat.S_IFLNK | 0o777), False
        if path in self.dirs:
            return _Stat(stat.S_IFDIR | 0o755), False
        return None, False


class Locate(unittest.TestCase):
    """基点と結んで字句どおりに解いた経路でネットワークの綴りを確かめてから lstat する（LD-99 の (7)。判定は netspell.path_network
    の base に任せる）。lstat は元の綴りで（(6)）"""

    def test_normalized_network_is_found_before_lstat(self):
        fake = FakeTree()
        rows = (
            ("/srv/repo/.git", b"../../../net/" + enc(HOST) + b"/s"),
            ("/srv/repo/.git", b"../../../../../../../../net/" + enc(HOST)),
            # 基点が /net の下なら、相対の値はすべて当たる（netspell の規則）
            ("/net/" + HOST + "/repo/.git", b"../x"),
        )
        for base, value in rows:
            with self.subTest(base=base, value=value):
                found = gitshape.locate(base, value, ".git", lstat=fake, windows=False)
                self.assertEqual((found.status, found.label), (gitshape.NETWORK, ".git"))
        self.assertEqual(fake.calls, [])

    def test_base_is_passed_to_netspell(self):
        # 自前の正規化を持たず、netspell.path_network に値と基点を渡す（Windows の規則では base を使わない）
        calls = []
        real = gitshape.netspell.path_network

        def spy(value, windows=None, base=None):
            calls.append((value, windows, base))
            return real(value, windows=windows, base=base)

        base = os.path.join(os.sep, "srv", "repo")
        target = os.path.join(os.sep, "srv", "x", ".git")
        fake = FakeTree(dirs=[base, os.path.dirname(target), target])
        with mock.patch.object(gitshape.netspell, "path_network", spy):
            found = gitshape.locate(base, b"../x/.git", ".git", lstat=fake, windows=False)
        self.assertEqual((found.status, found.git_dir), (gitshape.FOUND, target))
        self.assertIn(("../x/.git", False, base), calls)


class VetValue(unittest.TestCase):
    """値の先を、元の綴りのまま部分ごとに lstat する（最初のリンクで止める・先頭の .. で出るフォルダもリンクでないこと）"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-gitshape-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def p(self, *parts):
        return os.path.join(self.tmp, *parts)

    def test_relative_exits_and_down(self):
        for path in (self.p("a", "root"), self.p("a", "Target.GIT")):
            os.makedirs(path)
        seen = []

        def spy(path):
            seen.append(path)
            return gitshape.default_lstat(path)

        value, _problem = gitshape.canonical_value(b"../Target.GIT", windows=os.name == "nt")
        found = gitshape.vet_value(self.p("a", "root"), value, ".git", lstat=spy)
        self.assertEqual(found.status, gitshape.FOUND)
        self.assertEqual(found.git_dir, self.p("a", "Target.GIT"))
        # 出るフォルダ（基点）と、下りる部分を元の綴りで lstat する
        self.assertEqual(seen, [self.p("a", "root"), self.p("a", "Target.GIT")])

    def test_link_on_the_way_stops(self):
        fake_root = os.sep + "base"
        root = os.path.join(fake_root, "w", "root")
        link = os.path.join(fake_root, "w", "mid")
        fake = FakeTree(dirs=[os.path.join(fake_root, "w"), root], links=[link])
        value, _problem = gitshape.canonical_value(b"../mid/real/.git", windows=False)
        found = gitshape.vet_value(root, value, ".git", lstat=fake)
        self.assertEqual((found.status, found.link_path), (gitshape.LINK, link))

    def test_exited_link_stops(self):
        # 基点そのものがリンクなら、.. はリンクの先の親へ進むので止める
        root = os.path.join(os.sep + "base", "linked")
        fake = FakeTree(links=[root])
        value, _problem = gitshape.canonical_value(b"../x/.git", windows=False)
        found = gitshape.vet_value(root, value, ".git", lstat=fake)
        self.assertEqual((found.status, found.link_path), (gitshape.LINK, root))

    def test_missing_and_not_dir(self):
        os.makedirs(self.p("root"))
        with open(self.p("file"), "w", encoding="utf-8") as handle:
            handle.write("x")
        for value in (b"../nowhere", b"../file"):
            with self.subTest(value=value):
                canon, _problem = gitshape.canonical_value(value, windows=os.name == "nt")
                found = gitshape.vet_value(self.p("root"), canon, ".git")
                self.assertEqual((found.status, found.detail), (gitshape.INVALID, gitshape.NOT_ACCEPTED))


class WorktreeMatches(unittest.TestCase):
    """LD-102 の (1): core.worktree の値が確かめた根と同じ所を指すか（ファイルシステムに触れない。lstat の偽物を一度も呼ばない）"""

    def found(self, root, git_dir, verified):
        result = gitshape.Discovery(gitshape.FOUND)
        result.root = root
        result.git_dir = git_dir
        result.verified = [gitshape.dir_key(path) for path in verified]
        return result

    def setUp(self):
        top = os.path.abspath(os.sep + "bbtop")
        self.super = os.path.join(top, "super")
        self.root = os.path.join(self.super, "deps", "lib")
        self.git_dir = os.path.join(self.super, ".git", "modules", "deps", "lib")
        # submodule の gitfile（gitdir: ../../.git/modules/deps/lib）を確かめたときに、リンクでないと確かめたフォルダ
        self.chain = [self.root, os.path.join(self.super, "deps"), os.path.join(self.super, ".git"),
                      os.path.join(self.super, ".git", "modules"), os.path.join(self.super, ".git", "modules", "deps"), self.git_dir]

    def test_submodule_form(self):
        found = self.found(self.root, self.git_dir, self.chain)
        touch = AssertionError("ファイルシステムに触れた")
        with mock.patch.object(os, "lstat", side_effect=touch), mock.patch.object(os, "stat", side_effect=touch):
            self.assertTrue(gitshape.worktree_matches("../../../../deps/lib", found))
        # 確かめていないフォルダ（.git/modules）を .. で出る形は受けない
        partial = self.found(self.root, self.git_dir, [path for path in self.chain if not path.endswith("modules")])
        self.assertFalse(gitshape.worktree_matches("../../../../deps/lib", partial))

    def test_absolute_and_case(self):
        # LD-106 の (6): 綴りの完全一致で比べる。前の期待（Windows では大文字小文字の違う綴りを通す）は (6) と合わない
        found = self.found(self.root, self.git_dir, self.chain)
        spelled = self.root.replace(os.sep, "/")
        self.assertTrue(gitshape.worktree_matches(spelled, found))
        self.assertFalse(gitshape.worktree_matches(spelled.upper(), found))
        # 相対の値も、部分の大文字小文字が違えば受けない
        self.assertFalse(gitshape.worktree_matches("../../../../DEPS/lib", found))

    def test_refused(self):
        found = self.found(self.root, self.git_dir, self.chain)
        rows = (None, "", "../../../../deps", "../../../../deps/lib/", "../../../../deps/./lib", "../../../../deps/x/../lib",
                "../../../../deps/lib ", " ../../../../deps/lib", '"../../../../deps/lib"', self.super.replace(os.sep, "/"),
                "../../../../../../../../../../deps/lib")
        for value in rows:
            with self.subTest(value=value):
                self.assertFalse(gitshape.worktree_matches(value, found))
        self.assertFalse(gitshape.worktree_matches("..", None))


class AcceptPermissions(unittest.TestCase):
    """LD-106 の (5): Windows でない OS の受け入れは、HEAD の読み取りの権限（R_OK）と、共有のフォルダの objects・refs の検索の権限
    （X_OK）も求める（git の validate_headref・is_git_directory と同じ）。権限は gitshape._access の偽物で見せる"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-gitshape-"))
        self.git_dir = os.path.join(self.tmp, ".git")
        for name in ("objects", "refs"):
            os.makedirs(os.path.join(self.git_dir, name))
        with open(os.path.join(self.git_dir, "HEAD"), "wb") as handle:
            handle.write(b"ref: refs/heads/main\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def accept(self, denied, windows):
        calls = []

        def access(path, mode):
            calls.append((os.path.basename(path), mode))
            return (os.path.basename(path), mode) not in denied

        with mock.patch.object(gitshape, "_access", access):
            found = gitshape.accept_git_dir(self.git_dir, ".git", windows=windows)
        return found, calls

    def test_posix_rules(self):
        rows = (
            ("all-allowed", set(), gitshape.FOUND),
            ("objects-not-searchable", {("objects", os.X_OK)}, gitshape.INVALID),
            ("refs-not-searchable", {("refs", os.X_OK)}, gitshape.INVALID),
            ("head-not-readable", {("HEAD", os.R_OK)}, gitshape.INVALID),
        )
        for row_id, denied, status in rows:
            with self.subTest(id=row_id):
                found, calls = self.accept(denied, windows=False)
                self.assertEqual(found.status, status)
                if status == gitshape.INVALID:
                    # 受け入れの不合格（上の段へも進まない）
                    self.assertEqual((found.detail, found.label), (gitshape.NOT_ACCEPTED, ".git"))
                else:
                    self.assertEqual(sorted(calls), [("HEAD", os.R_OK), ("objects", os.X_OK), ("refs", os.X_OK)])

    def test_windows_does_not_ask(self):
        found, calls = self.accept({("objects", os.X_OK), ("refs", os.X_OK), ("HEAD", os.R_OK)}, windows=True)
        self.assertEqual((found.status, calls), (gitshape.FOUND, []))


class BareShape(unittest.TestCase):
    """止める側の bare の形は緩い（HEAD は種類・中身によらない。objects と refs か commondir）"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-gitshape-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, name, entries):
        folder = os.path.join(self.tmp, name)
        os.makedirs(folder)
        for entry, kind in entries:
            path = os.path.join(folder, entry)
            if kind == "dir":
                os.makedirs(path)
            else:
                with open(path, "wb") as handle:
                    handle.write(kind)
        return folder

    def test_rows(self):
        rows = (
            ("garbage-head", [("HEAD", b"garbage"), ("objects", "dir"), ("refs", "dir")], True),
            ("head-dir", [("HEAD", "dir"), ("objects", "dir"), ("refs", "dir")], True),
            ("files-not-dirs", [("HEAD", b""), ("objects", b""), ("refs", b"")], True),
            ("commondir", [("HEAD", b"x"), ("commondir", b"..")], True),
            ("no-head", [("objects", "dir"), ("refs", "dir")], False),
            ("no-refs", [("HEAD", b"ref: refs/heads/main\n"), ("objects", "dir")], False),
        )
        for row_id, entries, expected in rows:
            with self.subTest(id=row_id):
                self.assertEqual(gitshape.bare_shape(self.make(row_id, entries)), expected)


if __name__ == "__main__":
    unittest.main()
