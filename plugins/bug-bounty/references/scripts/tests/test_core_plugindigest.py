# core/plugindigest の試験（12-desktop-cowork-design の 3.5 の 2・LD-117 の (5)・13-desktop-contracts の 4.2）
# - 形: 版の行と「<SHA-256 か link・other>  <相対パス>」の行を相対パスの順に並べた全体の SHA-256（フックも同じ関数を使う）
# - 中身・名前・リンクの違いで変わる。__pycache__ と .pyc・.pyo は入れない。名前は NFC にそろえる
# - 部分が無い・リンク・名前に制御文字・上限を超えるときは DigestError（終了コード 13）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import shutil
import tempfile
import unicodedata
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import paths, plugindigest  # noqa: E402


class DigestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-digest-"))
        self.root = os.path.join(self.tmp, "plugin")
        self.write("hooks/hooks.json", b"{}\n")
        self.write("references/safety/a.json", b"[1]\n")
        self.write("references/scripts/entry/bb.sh", b"#!/usr/bin/env bash\n")
        self.write("references/other.md", b"not in the digest\n")
        self.write("skills/x/SKILL.md", b"not in the digest\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, data=b"x\n"):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        return path


class Format(DigestBase):
    def test_documented_format(self):
        lines = []
        for rel, data in (("hooks/hooks.json", b"{}\n"), ("references/safety/a.json", b"[1]\n"), ("references/scripts/entry/bb.sh", b"#!/usr/bin/env bash\n")):
            lines.append("%s  %s\n" % (hashlib.sha256(data).hexdigest(), rel))
        expected = hashlib.sha256(("bb.plugin-digest/1\n" + "".join(lines)).encode("utf-8")).hexdigest()
        self.assertEqual(plugindigest.plugin_digest(self.root), expected)
        self.assertEqual([rel for rel, _value in plugindigest.entries(self.root)],
                         ["hooks/hooks.json", "references/safety/a.json", "references/scripts/entry/bb.sh"])

    def test_changes(self):
        first = plugindigest.plugin_digest(self.root)
        self.assertEqual(plugindigest.plugin_digest(self.root), first)
        path = self.write("references/scripts/entry/bb.sh", b"#!/usr/bin/env bash\necho changed\n")
        changed = plugindigest.plugin_digest(self.root)
        self.assertNotEqual(changed, first)
        os.rename(path, path + ".old")
        self.assertNotEqual(plugindigest.plugin_digest(self.root), changed)
        # 対象の外の場所（references の直下・skills）は効かない
        before = plugindigest.plugin_digest(self.root)
        self.write("references/other.md", b"changed\n")
        self.write("skills/y/SKILL.md", b"new\n")
        self.assertEqual(plugindigest.plugin_digest(self.root), before)

    def test_bytecode_is_skipped(self):
        before = plugindigest.plugin_digest(self.root)
        self.write("references/scripts/core/__pycache__/x.cpython-312.pyc", b"\0")
        self.write("references/scripts/core/y.pyc", b"\0")
        self.write("hooks/z.pyo", b"\0")
        self.assertEqual(plugindigest.plugin_digest(self.root), before)

    def test_names_are_nfc(self):
        decomposed = unicodedata.normalize("NFD", "ガ.json")
        composed = unicodedata.normalize("NFC", "ガ.json")
        self.write("references/safety/" + decomposed, b"1\n")
        try:
            names = [rel for rel, _value in plugindigest.entries(self.root)]
        finally:
            os.remove(os.path.join(self.root, "references", "safety", decomposed))
        self.assertIn("references/safety/" + composed, names)


class Refusals(DigestBase):
    def test_missing_part(self):
        shutil.rmtree(os.path.join(self.root, "hooks"))
        with self.assertRaises(plugindigest.DigestError) as caught:
            plugindigest.plugin_digest(self.root)
        self.assertEqual(caught.exception.exit_code, 13)
        for root in (None, "", os.path.join(self.tmp, "nope")):
            with self.subTest(root=root):
                with self.assertRaises(plugindigest.DigestError):
                    plugindigest.plugin_digest(root)

    def test_control_characters_in_names(self):
        if os.name == "nt":
            self.skipTest("環境: Windows のファイル名に制御文字を使えない")
        self.write("hooks/bad" + chr(10) + "name", b"x")
        with self.assertRaises(plugindigest.DigestError):
            plugindigest.plugin_digest(self.root)

    def test_limits(self):
        with mock.patch.object(plugindigest, "MAX_FILES", 2):
            with self.assertRaises(plugindigest.DigestError):
                plugindigest.plugin_digest(self.root)
        with mock.patch.object(plugindigest, "MAX_TOTAL_BYTES", 10):
            with self.assertRaises(plugindigest.DigestError):
                plugindigest.plugin_digest(self.root)

    def test_links_are_not_followed(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "secret.txt"), "wb") as handle:
            handle.write(b"secret\n")
        link = os.path.join(self.root, "references", "scripts", "linked")
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(outside, link)
        else:
            os.symlink(outside, link, target_is_directory=True)
        found = dict(plugindigest.entries(self.root))
        self.assertEqual(found["references/scripts/linked"], "link")
        self.assertNotIn("references/scripts/linked/secret.txt", found)
        # 部分そのものがリンクなら作らない
        if os.name == "nt":
            os.rmdir(link)
        else:
            os.remove(link)
        shutil.rmtree(os.path.join(self.root, "hooks"))
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(outside, os.path.join(self.root, "hooks"))
        else:
            os.symlink(outside, os.path.join(self.root, "hooks"), target_is_directory=True)
        with self.assertRaises(plugindigest.DigestError):
            plugindigest.plugin_digest(self.root)


class RealPlugin(unittest.TestCase):
    def test_copy_has_the_same_digest(self):
        # 同じ中身の写し（仮想マシンから見えるプラグインと端末の写しの関係）は同じダイジェスト
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-digest-copy-"))
        try:
            root = paths.plugin_root()
            copy = os.path.join(tmp, "plugin")
            for part in plugindigest.DIGEST_PARTS:
                shutil.copytree(os.path.join(root, *part.split("/")), os.path.join(copy, *part.split("/")),
                                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
            self.assertEqual(plugindigest.plugin_digest(copy), plugindigest.plugin_digest(root))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
