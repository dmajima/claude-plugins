# core/netspell の試験（LD-88・LD-93 の (1)）。リンクの文字列と、パスの欄の綴りの判定を、文字列だけで確かめる
# - ファイルシステムに触れない。綴りは試験の中で区切りの文字から組み立てる（ネットワークの綴りをそのまま書かない）。
#   ホスト名は予約のドメインだけ
# - network_spelling は hooks/guard.py の network_spelling と同じ結果になる（LD-88 と同じ判定）
# - link_target_network は、Windows の os.readlink がローカルの絶対パスに付ける形（拡張長か NT の接頭辞の直後のドライブ文字）
#   だけを通し、そのほかの接頭辞の形・区切り 1 つで始まる NT のオブジェクトの名前空間の根を止める
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import netspell  # noqa: E402
from hooks import guard  # noqa: E402

B = chr(92)
F = "/"
HOST = "attacker.example"
DRIVE = "C" + ":"
EXT = B + B + "?" + B
NT = B + "??" + B
VOLUME = "Volume{01234567-89ab-cdef-0123-456789abcdef}"

# (ID, 綴り, link_target_network の期待, network_spelling の期待)
ROWS = (
    # ネットワーク（UNC・拡張長の UNC・NT の接頭辞・/ 2 つのホスト・混在）
    ("unc-dir", B + B + HOST + B + "s", True, True),
    ("unc-file", B + B + HOST + B + "s" + B + "f.txt", True, True),
    ("slash-host", F + F + HOST + F + "s", True, True),
    ("mixed-1", B + F + HOST + F + "s", True, True),
    ("mixed-2", F + B + HOST + B + "s", True, True),
    ("ext-unc", EXT + "UNC" + B + HOST + B + "s", True, True),
    ("ext-unc-lower", EXT + "unc" + B + HOST + B + "s", True, True),
    ("ext-unc-slash", F + F + "?" + F + "UNC" + F + HOST + F + "s", True, True),
    ("nt-unc", NT + "UNC" + B + HOST + B + "s", True, True),
    ("nt-unc-mixed", F + "??" + F + "UNC" + B + HOST, True, True),
    ("nt-unc-mixed-2", B + "??" + F + "UNC" + F + HOST, True, True),
    ("two-separators", B + B, True, True),
    # 装置の名前空間・ドライブ文字でない拡張長の形（止める側に倒す）
    ("device-pipe", B + B + "." + B + "pipe" + B + "x", True, True),
    ("device-drive", B + B + "." + B + DRIVE + B + "x", True, True),
    ("ext-volume", EXT + VOLUME + B + "x", True, True),
    ("ext-globalroot", EXT + "GLOBALROOT" + B + "Device" + B + "Mup" + B + HOST + B + "s", True, True),
    ("ext-drive-relative", EXT + DRIVE + "x", True, True),
    ("nt-volume", NT + VOLUME + B + "x", True, True),
    # 区切り 1 つで始まる NT のオブジェクトの名前空間の根（guard の判定には当たらない。リンクの先は NT のパスとして解かれる）
    ("nt-device-mup", B + "Device" + B + "Mup" + B + HOST + B + "s", True, False),
    ("nt-global", B + "GLOBAL??" + B + "UNC" + B + HOST + B + "s", True, False),
    ("nt-dosdevices", B + "DosDevices" + B + "UNC" + B + HOST, True, False),
    ("nt-device-lower-slash", F + "device" + F + "mup" + F + HOST, True, False),
    ("nt-device-only", B + "Device", True, False),
    # ローカル（Windows の readlink が junction・絶対パスのシンボリックリンクに返す形）
    ("ext-drive", EXT + DRIVE + B + "Users" + B + "x", False, True),
    ("ext-drive-root", EXT + DRIVE + B, False, True),
    ("ext-drive-end", EXT + DRIVE, False, True),
    ("ext-drive-lower", EXT + "c:" + B + "x", False, True),
    ("ext-drive-slash", F + F + "?" + F + DRIVE + F + "x", False, True),
    ("nt-drive", NT + DRIVE + B + "x", False, True),
    ("nt-drive-slash", F + "??" + F + DRIVE + F + "x", False, True),
    # ローカル（相対・絶対・ドライブ）
    ("relative", "docs", False, False),
    ("relative-up", ".." + B + "outside", False, False),
    ("relative-dot", "." + B + "x", False, False),
    ("relative-slash-up", ".." + F + ".." + F + "x", False, False),
    ("posix-absolute", F + "tmp" + F + "x", False, False),
    ("rooted", B + "Users" + B + "x", False, False),
    ("drive-absolute", DRIVE + B + "x", False, False),
    ("drive-slash", DRIVE + F + "x", False, False),
    ("device-word-relative", "Device" + B + "Mup", False, False),
    ("devices-not-root", B + "Devices" + B + "x", False, False),
    ("question-not-prefix", B + "??x", False, False),
    ("single-separator", B, False, False),
    ("empty", "", False, False),
)


class Spellings(unittest.TestCase):
    def test_link_target_network_rows(self):
        for row_id, value, link_expected, _spelling in ROWS:
            with self.subTest(id=row_id):
                self.assertIs(netspell.link_target_network(value), link_expected)

    def test_network_spelling_rows(self):
        for row_id, value, _link, spelling_expected in ROWS:
            with self.subTest(id=row_id):
                self.assertIs(netspell.network_spelling(value), spelling_expected)

    def test_same_rule_as_guard(self):
        # LD-88 と同じ判定（hooks/guard.py の network_spelling と同じ結果）
        for row_id, value, _link, _spelling in ROWS:
            with self.subTest(id=row_id):
                self.assertIs(netspell.network_spelling(value), guard.network_spelling(value))

    def test_local_drive_spelling(self):
        for row_id, value, link_expected, spelling_expected in ROWS:
            with self.subTest(id=row_id):
                expected = spelling_expected and not link_expected
                self.assertIs(netspell.local_drive_spelling(value), expected)

    def test_not_strings(self):
        for value in (None, 0, b"//x", [B + B]):
            with self.subTest(value=repr(value)):
                self.assertFalse(netspell.link_target_network(value))
                self.assertFalse(netspell.network_spelling(value))
                self.assertFalse(netspell.local_drive_spelling(value))

    def test_does_not_touch_filesystem(self):
        # 判定は文字列だけ（os の関数を呼ばれたら失敗する偽物の下でも同じ結果）
        from unittest import mock

        def boom(*args, **kwargs):
            raise AssertionError("ファイルシステムに触れた")

        with mock.patch.object(os, "lstat", boom), mock.patch.object(os, "stat", boom), \
                mock.patch.object(os, "readlink", boom), mock.patch.object(os.path, "realpath", boom):
            for row_id, value, link_expected, _spelling in ROWS:
                with self.subTest(id=row_id):
                    self.assertIs(netspell.link_target_network(value), link_expected)


if __name__ == "__main__":
    unittest.main()
