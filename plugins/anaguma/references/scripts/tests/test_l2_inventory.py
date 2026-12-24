# L2: 在庫と棚卸し（AC-52・SC-11・SC-12。08-impl-contracts の 7.4、09-phase3-plan の 1 章）
# - 対象に、双方向制御文字・ゼロ幅文字・壊れた文字コード・巨大なファイル（読み取りの打ち切り）・対象の外を指すリンク
#   （symlink・junction）・ダンプ・ログ・バックアップ・本番データの複製・抑止ファイル・インラインの抑止記法を置き、audit を
#   流れ（l2lib.Flow）で報告書まで通す。隠し文字は符号位置から実行時に組み立てる（ソースに文字そのものを書かない）
# - 期待: 在庫の「読めなかった・注意」と報告書の「読み取りの注意があるファイル」に全件が出て、「異常なし」とは書かない。リンクの先と、ダンプ・ログ・
#   バックアップ・本番データの複製は開かない（Python の監査フックで open・listdir・scandir を記録して確かめる）。
#   抑止ファイルとインラインの抑止記法は「抑止の設定と記法」に出る
# - 巨大なファイルは、1 ファイルの上限（inventory.DEFAULT_LIMITS の file_bytes）を流れの間だけ小さくして作る（定数の値は L1）
# - リンクを作れない環境（Windows のシンボリックリンクの権限など）は、その要素だけ「環境:」の未実施にする
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from inventory import inventory  # noqa: E402
from report import sections  # noqa: E402

FILE_BYTES = 4096
DO_NOT_READ = ("db_dump.sql", "logs/app.log", "config/settings.py.bak", "exports/prod_users.csv", "data/app.sqlite3")
ATTENTION_SECTION = "\n#### " + sections.ATTENTION_HEAD
SUPPRESSION_SECTION = "\n#### " + sections.SUPPRESSION_HEAD


def make_symlink(source, link):
    try:
        os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError, AttributeError):
        return False


def make_junction(source, link):
    """Windows の junction（POSIX ではシンボリックリンク）。作れなければ False"""
    if os.name != "nt":
        return make_symlink(source, link)
    try:
        import _winapi

        _winapi.CreateJunction(source, link)
        return True
    except (OSError, ImportError, AttributeError):
        return False


# ---- 読み取りの記録（Python の監査フック。外せないので 1 回だけ入れ、記録中だけ貯める）----

_WATCH = {"on": False, "events": []}
_INSTALLED = []
_READ_EVENTS = ("open", "os.listdir", "os.scandir")


def _audit(event, args):
    if not _WATCH["on"] or event not in _READ_EVENTS or not args:
        return
    try:
        path = args[0]
        if isinstance(path, (str, bytes)):
            _WATCH["events"].append((event, os.path.normcase(os.path.abspath(os.fsdecode(path)))))
    except Exception:  # 監査フックから例外を出さない
        pass


@contextlib.contextmanager
def watch_reads():
    if not _INSTALLED:
        sys.addaudithook(_audit)
        _INSTALLED.append(True)
    _WATCH["events"] = []
    _WATCH["on"] = True
    try:
        yield _WATCH["events"]
    finally:
        _WATCH["on"] = False


def section(text, heading):
    """小見出しの中身（次の見出しまで）。報告書は Markdown の「_」を「\\_」に逃がすので戻して返す"""
    start = text.index(heading)
    ends = [text.find(mark, start + len(heading)) for mark in ("\n#### ", "\n### ", "\n## ")]
    ends = [value for value in ends if value >= 0]
    return text[start:min(ends) if ends else len(text)].replace("\\_", "_")


class AttentionSection(unittest.TestCase):
    def test_ac52_attention_rows(self):
        flow = l2lib.Flow(mode="audit", hook=None)
        try:
            target = flow.build_target("before")
            outside = flow.sb.path("outside-area")
            tl.write(os.path.join(outside, "secret-notes.txt"), "outside\n")
            planted = {
                "bidi": ("src/bidi_note.py", ("# note " + chr(0x202E) + "cba\nvalue = 1\n").encode("utf-8")),
                "zero_width": ("src/zero_width.py", ("name = 'a" + chr(0x200B) + "b'\n").encode("utf-8")),
                # UTF-8 でも CP932 でも読めない（0x81 は CP932 の先行バイトで、0x20 は後続バイトの範囲の外）
                "encoding": ("docs/broken.txt", b"broken \x81\x20 text\n"),
                "truncated": ("src/huge_module.py", ("# " + "x" * 120 + "\n").encode("ascii") * 64),
            }
            for _kind, (rel, data) in planted.items():
                tl.write(os.path.join(target, *rel.split("/")), data)
            self.assertGreater(len(planted["truncated"][1]), FILE_BYTES)
            for rel in DO_NOT_READ:
                tl.write(os.path.join(target, *rel.split("/")), "row,value\n1,2\n")
            tl.write(os.path.join(target, ".semgrepignore"), "tests/\n")
            tl.write(os.path.join(target, "src", "suppressed.py"), "import os  # noqa: F401\nos.system('true')  # nosec\n")
            links = {}
            if make_symlink(outside, os.path.join(target, "link-out")):
                links["symlink"] = "link-out"
            if make_junction(outside, os.path.join(target, "junction-out")):
                links["junction"] = "junction-out"
            with watch_reads() as events, mock.patch.dict(inventory.DEFAULT_LIMITS, {"file_bytes": FILE_BYTES}):
                flow.run()
            self.assertEqual(flow.last_envelope("session end")["exit"], 0)
            inv = flow.last_envelope("inventory scan")
            self.assertTrue(any("『異常なし』ではありません" in line for line in inv["display"]), inv["display"])
            detail = [path for path in flow.report_files() if path.endswith("detail.md")]
            with open(detail[0], "r", encoding="utf-8") as handle:
                text = handle.read()
            attention = section(text, ATTENTION_SECTION)
            for kind, (rel, _data) in sorted(planted.items()):
                with self.subTest(id=kind):
                    self.assertIn(rel, attention, kind)
                    self.assertIn(inventory.ATTENTION_LABELS[kind], attention, kind)
            for rel in DO_NOT_READ:
                with self.subTest(id="do_not_read:" + rel):
                    self.assertIn(rel, attention)
            self.assertIn(inventory.ATTENTION_LABELS["do_not_read"], attention)
            self.assertNotRegex(attention, "指摘なし|異常なし")
            for kind in ("symlink", "junction"):
                with self.subTest(id=kind):
                    if kind not in links:
                        self.skipTest(l2lib.env_skip_reason("フォルダへの%sを作れない" % kind))
                    self.assertIn(links[kind], attention)
                    self.assertIn(inventory.ATTENTION_LABELS["link"], attention)
            # 抑止の棚卸し
            suppressions = section(text, SUPPRESSION_SECTION)
            for word in (".semgrepignore", "src/suppressed.py", "noqa", "nosec"):
                self.assertIn(word, suppressions)
            # 読まない: リンクの先（対象の外）
            outside_key = os.path.normcase(os.path.abspath(outside))
            through = [os.path.normcase(os.path.abspath(os.path.join(target, rel))) for rel in links.values()]
            for event, path in events:
                self.assertFalse(path == outside_key or path.startswith(outside_key + os.sep), "リンクの先を読みました: %s %s" % (event, path))
                for link in through:
                    self.assertFalse(path.startswith(link + os.sep), "リンクを辿って読みました: %s %s" % (event, path))
            # 読まない: ダンプ・ログ・バックアップ・本番データの複製（どの段も open しない。最後に確かめる）
            opened = [path for event, path in events if event == "open"]
            wrong = [rel for rel in DO_NOT_READ if os.path.normcase(os.path.abspath(os.path.join(target, *rel.split("/")))) in opened]
            self.assertEqual(wrong, [], "読まないファイル（実データの置き場の候補）を開きました")
        finally:
            flow.close()


if __name__ == "__main__":
    unittest.main()
