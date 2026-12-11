# guard.sh（bash の段）と guard.py（python の段）の照合の突き合わせ（3.1 の 3・3.3 の 5b。試験のレビューの推奨）
# guard.sh を「source guard.sh --source-only」で読み込み、同じ入力の表で ENTRY の正規化・ENTRY の照合・B32 の判定を比べる
# - 正規化と照合（1,024 バイト以内）: 両方の段で同じ結果
# - B32: bash の段が通す入力は python の段も通す（bash の段は保守的で、通さない入力は python の段が判定する）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import subprocess
import tempfile
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import envpolicy, jsonio  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

GUARD_SH = os.path.join(_SCRIPTS, "hooks", "guard.sh")
RELATIVE = "references/scripts/entry/bb.sh"
RUN = "r20261123T010203Z-1a2b3c4d"
OTHER_RUN = "r20261123T010203Z-99999999"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


def run_bash(body, args, root=None):
    """guard.sh の関数を読み込んだ bash で body を実行し、標準出力の行を返す"""
    script = 'source "$GUARD_SH_PATH" --source-only || exit 3\n' + body
    env = envpolicy.child_env()
    env["GUARD_SH_PATH"] = GUARD_SH.replace("\\", "/")
    if root is not None:
        env["CLAUDE_PLUGIN_ROOT"] = root
    done = subprocess.run(
        [BASH, "-c", script, "guard-parity"] + list(args),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if done.returncode != 0:
        raise AssertionError("bash の実行に失敗: %s %s" % (done.returncode, done.stderr[:300]))
    return done.stdout.split("\n")[:-1]


def fold(text):
    return text.translate(dict((ord(ch), ord(ch) + 32) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"))


ENTRY_ROWS = (
    ("C:/plug", "C:/plug/references/scripts/entry/bb.sh"),
    ("C:/plug", "c:/PLUG/references/scripts/entry/bb.sh"),
    ("C:/plug", "/c/plug/references/scripts/entry/bb.sh"),
    ("C:/plug", "C://plug//references/scripts/entry/bb.sh"),
    ("C:\\plug\\", "C:/plug/references/scripts/entry/bb.sh"),
    ("/c/plug", "C:/plug/references/scripts/entry/bb.sh"),
    ("C:/plug", "C:/plug/references/scripts/entry/other/bb.sh"),
    ("C:/plug", "C:/plug/./references/scripts/entry/bb.sh"),
    ("C:/plug", "C:/plug/x/../references/scripts/entry/bb.sh"),
    ("C:/plug", "~/plug/references/scripts/entry/bb.sh"),
    ("C:/plug", "C:/plug/references/scripts/entry/bb.sh/"),
    ("C:/plug", "C:/plug/references/scripts/entry/bb.sh$x"),
    ("C:/plug", "C:/plug/references/scripts/entry/bb.sh`x`"),
    ("C:/plug", ""),
    ("", "/references/scripts/entry/bb.sh"),
    ("plug", "plug/references/scripts/entry/bb.sh"),
    ("/srv/plug", "/srv/plug/references/scripts/entry/bb.sh"),
    ("/srv/plug", "/SRV/plug/references/scripts/entry/bb.sh"),
    ("/srv/plug", "/srv//plug/references/scripts/entry/bb.sh"),
    ("/a/plug", "/a/plug/references/scripts/entry/bb.sh"),
    ("/a/plug", "A:/plug/references/scripts/entry/bb.sh"),
    ("C:/プラグ", "C:/プラグ/references/scripts/entry/bb.sh"),
    ("C:/plug x", "C:/plug x/references/scripts/entry/bb.sh"),
    ("D:/plug", "C:/plug/references/scripts/entry/bb.sh"),
)


@unittest.skipIf(BASH is None, "bash が見つからない")
class EntryParity(unittest.TestCase):
    def test_normalize(self):
        texts = sorted(set([root for root, _entry in ENTRY_ROWS] + [entry for _root, entry in ENTRY_ROWS if entry]))
        texts += ["/c", "/cd/x", "//srv//share", "C:\\a/b\\c", "/" + "/" * 50 + "x"]
        lines = run_bash('for p in "$@"; do guard_normalize "$p"; printf "%s\\n" "$GUARD_NORM"; done', texts)
        self.assertEqual(len(lines), len(texts))
        for text, line in zip(texts, lines):
            with self.subTest(text=text):
                want = guard.normalize_entry(text)
                if guard._DRIVE.match(want):
                    self.assertEqual(fold(line), fold(want))
                else:
                    self.assertEqual(line, want)

    def test_entry_ok(self):
        body = 'while [ $# -gt 1 ]; do CLAUDE_PLUGIN_ROOT=$1; if guard_entry_ok "$2"; then echo yes; else echo no; fi; shift 2; done'
        args = []
        for root, entry in ENTRY_ROWS:
            args += [root, entry]
        long_entry = "C:/plug/" + "a/" * 600 + "references/scripts/entry/bb.sh"
        args += ["C:/plug/" + "a/" * 600, long_entry]
        lines = run_bash(body, args)
        self.assertEqual(len(lines), len(ENTRY_ROWS) + 1)
        for (root, entry), line in zip(ENTRY_ROWS, lines):
            with self.subTest(root=root, entry=entry):
                self.assertEqual(line == "yes", guard.entry_matches(entry, root, RELATIVE))
        # 1,024 バイトを超える綴りは bash の段で扱わない（python の段だけが判定する）
        self.assertEqual(lines[-1], "no")
        self.assertTrue(guard.entry_matches(long_entry, "C:/plug/" + "a/" * 600, RELATIVE))


def head(tool, tool_input, run_first=True):
    data = {"session_id": SID, "cwd": "x", "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "t"}
    if not run_first:
        data = {"session_id": SID, "tool_input": tool_input, "tool_name": tool}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@unittest.skipIf(BASH is None, "bash が見つからない")
class CloseParity(unittest.TestCase):
    ROOT = "C:/plug"

    def rows(self):
        entry = self.ROOT + "/" + RELATIVE
        b32 = 'bash "%s" window close --run %s' % (entry, RUN)
        return (
            ("ok", head("Bash", {"command": b32, "description": "d"}), True),
            ("powershell", head("PowerShell", {"command": b32}), True),
            ("msys_entry", head("Bash", {"command": b32.replace("C:/plug", "/c/plug")}), True),
            ("other_run", head("Bash", {"command": 'bash "%s" window close --run %s' % (entry, OTHER_RUN)}), False),
            ("other_entry", head("Bash", {"command": b32.replace("/entry/", "/entry/x/")}), False),
            ("trailing_space", head("Bash", {"command": b32 + " "}), False),
            ("chained", head("Bash", {"command": b32 + " && rm -rf x"}), False),
            ("nested_command", head("Bash", {"command": "cat x", "x": {"command": b32}}), False),
            ("nested_first", head("Bash", {"x": {"command": b32}, "command": "cat x"}), False),
            ("nested_tool_input", head("Bash", {"x": {"tool_input": {"command": b32}}, "command": "cat x"}), False),
            ("description_first", head("Bash", {"description": "d", "command": b32}), None),
            ("input_before_name", head("Bash", {"command": b32}, run_first=False), None),
            ("tool_read", head("Read", {"command": b32}), False),
            ("escaped_slash", head("Bash", {"command": b32}).replace("/plug", "\\/plug"), None),
            # LD-114 の (2): tool_input の直下の鍵は input_keys の中だけ（bash の段も鍵の並びを照らす。python の段は deny.input_keys）
            ("extra_key", head("Bash", {"command": b32, "description": "d", "x": 1}), False),
            ("background_key", head("Bash", {"command": b32, "run_in_background": False}), False),
            # PowerShell の input_keys は観測した command・description（vchecks/A の R13-ps）。一覧の外の鍵は上の 2 行と同じく止める
            ("powershell_description", head("PowerShell", {"command": b32, "description": "d"}), True),
            ("duplicate_key", head("Bash", {"command": b32, "description": "d"}).replace('"description":"d"', '"description":"d","description":"e"'), False),
            # LD-114 の (3): 錨の無いセッションでは vm の名前のシェルを通さない
            ("vm_tool", head("mcp__workspace__bash", {"command": b32}), False),
        )

    def test_bash_close_implies_python_close(self):
        rows = self.rows()
        body = (
            'GUARD_W_RUN=%s\n'
            'for h in "$@"; do GUARD_HEAD=$h; GUARD_MALFORMED=; GUARD_COMPLETE=1; guard_head_tool; '
            'if guard_close_ok; then echo yes; else echo no; fi; done' % RUN
        )
        lines = run_bash(body, [raw for _name, raw, _want in rows], root=self.ROOT)
        self.assertEqual(len(lines), len(rows))
        allow = guard.load_allowlist()
        # 止めたときの理由文に要るホーム側の基点だけを持つ注入口（ファイルは作らない）
        deps = Deps(home_base=os.path.join(tempfile.gettempdir(), "bb-parity-unused"), env={})
        for (name, raw, want_bash), line in zip(rows, lines):
            with self.subTest(row=name):
                try:
                    data = jsonio.loads(raw)
                except jsonio.JsonError:
                    # 重複した鍵は python の段で読めない入力（deny.parse_error）
                    data = {"tool_name": None}
                decision, _command = guard._decide_command(data, {"run_id": RUN}, SID, deps, self.ROOT, allow) if data["tool_name"] in guard.COMMAND_TOOLS else (None, None)
                python_close = decision is not None and decision.code == "allow.close"
                if line == "yes":
                    self.assertTrue(python_close, "bash の段だけが通した")
                if want_bash is not None:
                    self.assertEqual(line == "yes", want_bash)
                if name in ("description_first", "input_before_name"):
                    self.assertTrue(python_close)
                if name in ("extra_key", "background_key"):
                    self.assertEqual(decision.code, "deny.input_keys")

    def test_incomplete_head_is_not_closed_in_bash(self):
        # 入力の全体が先頭 4 KB に収まらない（GUARD_COMPLETE が空）ときは bash の段で通さない（python の段が鍵の一覧で判定する）
        entry = self.ROOT + "/" + RELATIVE
        raw = head("Bash", {"command": 'bash "%s" window close --run %s' % (entry, RUN), "description": "d"})
        body = 'GUARD_W_RUN=%s\nGUARD_HEAD=$1; GUARD_MALFORMED=; GUARD_COMPLETE=; guard_head_tool; if guard_close_ok; then echo yes; else echo no; fi' % RUN
        self.assertEqual(run_bash(body, [raw], root=self.ROOT), ["no"])


if __name__ == "__main__":
    unittest.main()
