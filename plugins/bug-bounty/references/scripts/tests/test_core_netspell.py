# core/netspell の試験（LD-88・LD-93 の (1)・LD-98 の (5)）。リンクの文字列と、パスの欄・git の値の綴りの判定を、文字列だけで
# 確かめる
# - ファイルシステムに触れない。綴りは試験の中で区切りの文字から組み立てる（ネットワークの綴りをそのまま書かない）。
#   ホスト名は予約のドメインだけ
# - network_spelling は hooks/guard.py の network_spelling と同じ結果になる（LD-88 と同じ判定）
# - link_target_network は、Windows の規則（拡張長か NT の接頭辞の直後のドライブ文字の形だけをローカルとして通し、ほかの
#   区切りで始まる綴りはすべて止める）と、Windows でない OS の規則（ネットワークの綴り・NT の根・/net）を、windows を渡して
#   どの OS でも確かめる。既定（渡さない）は動いている OS の規則
# - path_network は、network_spelling と、Windows でない OS の /net（自動マウントの場所）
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

# (ID, 綴り, link_target_network の Windows の期待, Windows でない OS の期待, network_spelling の期待)
ROWS = (
    # ネットワーク（UNC・拡張長の UNC・NT の接頭辞・/ 2 つのホスト・混在）
    ("unc-dir", B + B + HOST + B + "s", True, True, True),
    ("unc-file", B + B + HOST + B + "s" + B + "f.txt", True, True, True),
    ("slash-host", F + F + HOST + F + "s", True, True, True),
    ("mixed-1", B + F + HOST + F + "s", True, True, True),
    ("mixed-2", F + B + HOST + B + "s", True, True, True),
    ("ext-unc", EXT + "UNC" + B + HOST + B + "s", True, True, True),
    ("ext-unc-lower", EXT + "unc" + B + HOST + B + "s", True, True, True),
    ("ext-unc-slash", F + F + "?" + F + "UNC" + F + HOST + F + "s", True, True, True),
    ("nt-unc", NT + "UNC" + B + HOST + B + "s", True, True, True),
    ("nt-unc-mixed", F + "??" + F + "UNC" + B + HOST, True, True, True),
    ("nt-unc-mixed-2", B + "??" + F + "UNC" + F + HOST, True, True, True),
    ("two-separators", B + B, True, True, True),
    # 装置の名前空間・ドライブ文字でない拡張長の形（止める側に倒す）
    ("device-pipe", B + B + "." + B + "pipe" + B + "x", True, True, True),
    ("device-drive", B + B + "." + B + DRIVE + B + "x", True, True, True),
    ("ext-volume", EXT + VOLUME + B + "x", True, True, True),
    ("ext-globalroot", EXT + "GLOBALROOT" + B + "Device" + B + "Mup" + B + HOST + B + "s", True, True, True),
    ("ext-drive-relative", EXT + DRIVE + "x", True, True, True),
    ("nt-volume", NT + VOLUME + B + "x", True, True, True),
    # 区切り 1 つで始まる NT のオブジェクトの名前空間の根（guard の判定には当たらない）
    ("nt-device-mup", B + "Device" + B + "Mup" + B + HOST + B + "s", True, True, False),
    ("nt-global", B + "GLOBAL??" + B + "UNC" + B + HOST + B + "s", True, True, False),
    ("nt-dosdevices", B + "DosDevices" + B + "UNC" + B + HOST, True, True, False),
    ("nt-device-lower-slash", F + "device" + F + "mup" + F + HOST, True, True, False),
    ("nt-device-only", B + "Device", True, True, False),
    # LD-98 の (5): Windows では、列挙の外の NT の根（Sessions の下の DosDevices など）も区切りで始まるので止める。
    # Windows でない OS では、区切り 1 つで始まるふつうの絶対パス（/net を除く）はローカル
    ("nt-sessions", B + "Sessions" + B + "1" + B + "DosDevices" + B + "x" + B + "UNC" + B + HOST, True, False, False),
    ("rooted", B + "Users" + B + "x", True, False, False),
    ("posix-absolute", F + "tmp" + F + "x", True, False, False),
    ("devices-not-root", B + "Devices" + B + "x", True, False, False),
    ("question-not-prefix", B + "??x", True, False, False),
    ("single-separator", B, True, False, False),
    ("network-word", F + "network" + F + "x", True, False, False),
    # LD-98 の (5): 自動マウントの場所（/net）は、Windows でない OS でもネットワーク側
    ("net-automount", F + "net" + F + HOST + F + "s", True, True, False),
    ("net-upper", F + "NET" + F + HOST, True, True, False),
    ("net-root", F + "net", True, True, False),
    # ローカル（Windows の readlink が junction・絶対パスのシンボリックリンクに返す形）
    ("ext-drive", EXT + DRIVE + B + "Users" + B + "x", False, False, True),
    ("ext-drive-root", EXT + DRIVE + B, False, False, True),
    ("ext-drive-end", EXT + DRIVE, False, False, True),
    ("ext-drive-lower", EXT + "c:" + B + "x", False, False, True),
    ("ext-drive-slash", F + F + "?" + F + DRIVE + F + "x", False, False, True),
    ("nt-drive", NT + DRIVE + B + "x", False, False, True),
    ("nt-drive-slash", F + "??" + F + DRIVE + F + "x", False, False, True),
    # ローカル（相対・ドライブの絶対）
    ("relative", "docs", False, False, False),
    ("relative-up", ".." + B + "outside", False, False, False),
    ("relative-dot", "." + B + "x", False, False, False),
    ("relative-slash-up", ".." + F + ".." + F + "x", False, False, False),
    ("drive-absolute", DRIVE + B + "x", False, False, False),
    ("drive-slash", DRIVE + F + "x", False, False, False),
    ("device-word-relative", "Device" + B + "Mup", False, False, False),
    ("net-relative", "net" + F + HOST, False, False, False),
    ("empty", "", False, False, False),
)

# (ID, 綴り, path_network の Windows の期待, Windows でない OS の期待)
PATH_ROWS = (
    ("unc", B + B + HOST + B + "s", True, True),
    ("slash-host", F + F + HOST + F + "s", True, True),
    ("nt-unc", NT + "UNC" + B + HOST, True, True),
    ("ext-drive", EXT + DRIVE + B + "x", True, True),
    ("net-automount", F + "net" + F + HOST + F + "s", False, True),
    ("net-upper", F + "NET" + F + HOST, False, True),
    ("net-root", F + "net", False, True),
    ("network-word", F + "network" + F + "x", False, False),
    ("posix-absolute", F + "tmp" + F + "x", False, False),
    ("rooted", B + "Users" + B + "x", False, False),
    ("nt-device-mup", B + "Device" + B + "Mup" + B + HOST, False, False),
    ("drive-absolute", DRIVE + F + "x", False, False),
    ("relative", "docs", False, False),
    ("empty", "", False, False),
)


class Spellings(unittest.TestCase):
    def test_link_target_network_rows(self):
        for row_id, value, on_windows, elsewhere, _spelling in ROWS:
            with self.subTest(id=row_id, windows=True):
                self.assertIs(netspell.link_target_network(value, windows=True), on_windows)
            with self.subTest(id=row_id, windows=False):
                self.assertIs(netspell.link_target_network(value, windows=False), elsewhere)
            with self.subTest(id=row_id, windows="default"):
                self.assertIs(netspell.link_target_network(value), on_windows if os.name == "nt" else elsewhere)

    def test_path_network_rows(self):
        for row_id, value, on_windows, elsewhere in PATH_ROWS:
            with self.subTest(id=row_id, windows=True):
                self.assertIs(netspell.path_network(value, windows=True), on_windows)
            with self.subTest(id=row_id, windows=False):
                self.assertIs(netspell.path_network(value, windows=False), elsewhere)
            with self.subTest(id=row_id, windows="default"):
                self.assertIs(netspell.path_network(value), on_windows if os.name == "nt" else elsewhere)

    def test_network_spelling_rows(self):
        for row_id, value, _on_windows, _elsewhere, spelling_expected in ROWS:
            with self.subTest(id=row_id):
                self.assertIs(netspell.network_spelling(value), spelling_expected)

    def test_same_rule_as_guard(self):
        # LD-88 と同じ判定（hooks/guard.py の network_spelling と同じ結果）
        for row_id, value, _on_windows, _elsewhere, _spelling in ROWS:
            with self.subTest(id=row_id):
                self.assertIs(netspell.network_spelling(value), guard.network_spelling(value))

    def test_local_drive_spelling(self):
        for row_id, value, on_windows, elsewhere, spelling_expected in ROWS:
            with self.subTest(id=row_id):
                expected = spelling_expected and not on_windows and not elsewhere
                self.assertIs(netspell.local_drive_spelling(value), expected)

    def test_not_strings(self):
        for value in (None, 0, b"//x", [B + B]):
            with self.subTest(value=repr(value)):
                for windows in (True, False):
                    self.assertFalse(netspell.link_target_network(value, windows=windows))
                    self.assertFalse(netspell.path_network(value, windows=windows))
                self.assertFalse(netspell.network_spelling(value))
                self.assertFalse(netspell.local_drive_spelling(value))

    def test_does_not_touch_filesystem(self):
        # 判定は文字列だけ（os の関数を呼ばれたら失敗する偽物の下でも同じ結果）
        from unittest import mock

        def boom(*args, **kwargs):
            raise AssertionError("ファイルシステムに触れた")

        with mock.patch.object(os, "lstat", boom), mock.patch.object(os, "stat", boom), \
                mock.patch.object(os, "readlink", boom), mock.patch.object(os.path, "realpath", boom):
            for row_id, value, on_windows, elsewhere, _spelling in ROWS:
                with self.subTest(id=row_id):
                    self.assertIs(netspell.link_target_network(value, windows=True), on_windows)
                    self.assertIs(netspell.link_target_network(value, windows=False), elsewhere)


if __name__ == "__main__":
    unittest.main()
