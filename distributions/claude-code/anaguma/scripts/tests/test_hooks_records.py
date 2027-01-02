"""制御面の記録の見本（fixtures/records-0.1.0/。0.1.0 の公開の時の形を凍結したもの）の試験。

今の版のフック（seal.mjs・guard.mjs）・seal.sh release・core/window が見本を読めること、片づけと release が版の違う記録（schema の版を上げた写し）を消さないことを
確かめる（制御面の記録の互換の規則。scripts/records-compat.md）。見本は書き換えない。記録の形を変える版では、新しい版の見本を別のフォルダに足し、
この試験の行を足す。見本の時刻（2026-12-01T00:00:00Z）は固定で、時刻に頼る行は、置くときに今の時刻へずらす。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import re
import time
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

from core import paths, safe_io, window  # noqa: E402
import test_hooks_seal as seal_tests  # noqa: E402

FIXTURES = os.path.join(_TESTS, "fixtures", "records-0.1.0")
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
SUCC = "8676ca15-0000-4000-8000-000000000002"
RUN = "r20261201T000000Z-0a1b2c3d"
# 見本の時刻（2026-12-01T00:00:00Z）と、見本の pending の nonce（見本を作ったときの値。nonce_sha256 の元）
EPOCH = 1796083200
NONCE = "0" * 32


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8", newline="") as handle:
        return handle.read()


class Records010(seal_tests.LeftoverBase):
    def put(self, path, text):
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        self.write_text(path, text)
        return path

    def other_version(self, text):
        """schema の版を 1 つ上げた写し（版の違う記録）"""
        return re.sub(r'"schema":"(bb\.[a-z-]+)/1"', r'"schema":"\1/2"', text, count=1)

    def test_fixtures_are_one_line_json(self):
        # 見本は 1 行の JSON（鍵は辞書順。区切りの空白なし）で、今の版が書く形の名前（schema）を持つ
        names = sorted(os.listdir(FIXTURES))
        self.assertEqual(names, ["clear-ended.json", "clear-started.json", "pending.json", "released.json", "resumed.json", "seal-carried.json",
                                 "seal.json", "window.json"])
        for name in names:
            with self.subTest(name=name):
                text = fixture(name)
                self.assertTrue(text.endswith("\n"))
                self.assertEqual(text.count("\n"), 1)
                data = json.loads(text)
                self.assertEqual(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n", text)
                self.assertTrue(data["schema"].endswith("/1"), data["schema"])

    def test_python_reads_the_records(self):
        # core/window が見本の封印・持ち越した封印・診断区間の印・pending を壊れた記録とせずに読む
        self.clock.t = float(EPOCH + 10)
        self.put(paths.seal_path(self.deps, SID), fixture("seal.json"))
        self.put(paths.seal_path(self.deps, SUCC), fixture("seal-carried.json"))
        self.put(paths.window_path(self.deps, SID), fixture("window.json"))
        pending = json.loads(fixture("pending.json"))
        self.put(os.path.join(paths.pending_dir(self.deps), pending["nonce_sha256"] + ".json"), fixture("pending.json"))
        seal, status = window.read_seal(self.deps, SID)
        self.assertEqual((status, seal["run_id"]), (window.STATUS_OK, RUN))
        seal, status = window.read_seal(self.deps, SUCC)
        self.assertEqual((status, seal.get("carried_from")), (window.STATUS_OK, SID))
        # 診断区間の印は形を確かめて読める（壊れた記録〔invalid〕でない。見本の時刻とファイルの更新時刻の差で、期限の状態は今と違ってよい）
        win, status = window.read_window(self.deps, SID)
        self.assertNotEqual(status, window.STATUS_INVALID)
        self.assertEqual(win["target_realpath"], "C:/t/repo")
        record, status = window.read_pending(self.deps, NONCE)
        self.assertEqual(status, window.STATUS_OK)
        self.assertEqual(record["run_id"], RUN)

    def test_hooks_use_the_records(self):
        # 見本の封印で封印のモードになり（Bash は止め、Read は通す）、SessionEnd が移し、resume が中身を変えずに戻す。release は一覧に出す
        # （端末の確かめを通した起動。ここでは外さない）
        seal_path = self.put(paths.seal_path(self.deps, SID), fixture("seal.json"))
        self.assert_seal_denied(self.pre(SID, self.work_a, "Bash", {"command": "rm -rf /"}, agent=False))
        self.assertEqual(self.pre(SID, self.work_a, agent=False), (0, "", ""))
        self.assertEqual(self.end(extra={"reason": "prompt_input_exit"}), (0, "", ""))
        self.assertFalse(os.path.lexists(seal_path))
        rc, out, err = self.run_hook("SessionStart", seal_tests.session_input(SID, "SessionStart", {"source": "resume"}))
        self.assertEqual((rc, out, err), (0, "", ""))
        with open(seal_path, encoding="utf-8", newline="") as handle:
            self.assertEqual(handle.read(), fixture("seal.json"))
        rc, out, _err = self.release("no\n", tty=True)
        self.assertEqual(rc, 0)
        self.assertIn("実行の ID: " + RUN, out)
        self.assertIn("封印を置いた時刻（UTC）: 2026-12-01T00:00:00.000Z", out)
        # 見本の /clear の持ち越しの記録（時刻を今にずらす）で、新しいセッションに封印を持ち越す
        ended = json.loads(fixture("clear-ended.json"))
        ended["epoch"] = int(time.time())
        ended["cwd_key"] = safe_io.to_slash(self.work_a)
        self.put(self.record("ended", SID), json.dumps(ended, sort_keys=True, separators=(",", ":")) + "\n")
        rc, out, _err = self.start(SUCC)
        self.assertEqual(rc, 0)
        self.assertEqual(window.read_seal(self.deps, SUCC)[0]["run_id"], RUN)

    def test_tidy_and_release_keep_other_versions(self):
        # 片づけ（SessionStart の seal_tidy・PreToolUse の guard_tidy）と release は、版の違う記録（期限切れの形でも）を消さない。今の版の
        # 期限切れの印（見本の時刻のまま）は片づける。封印・sealed-ended・再開した印・外した事実の記録には、版によらず触れない
        other_sid = seal_tests.new_sid(290)
        kept = [
            self.put(paths.window_path(self.deps, other_sid), self.other_version(fixture("window.json")).replace(SID, other_sid)),
            self.put(os.path.join(paths.pending_dir(self.deps), "f" * 64 + ".json"), self.other_version(fixture("pending.json"))),
            self.put(paths.seal_path(self.deps, SID), self.other_version(fixture("seal.json"))),
            self.put(paths.sealed_ended_path(self.deps, SUCC), self.other_version(fixture("seal-carried.json"))),
            self.put(os.path.join(paths.session_dir(self.deps, SID), "resumed"), self.other_version(fixture("resumed.json"))),
            self.put(os.path.join(paths.sealed_ended_dir(self.deps), "released", SID + ".1796083200.1.1.json"), fixture("released.json")),
        ]
        expired_now = self.put(paths.window_path(self.deps, seal_tests.new_sid(291)), fixture("window.json").replace(SID, seal_tests.new_sid(291)))
        rc, _out, err = self.start(seal_tests.new_sid(292), extra={"source": "startup"})
        self.assertEqual((rc, err), (0, ""))
        self.assertFalse(os.path.lexists(expired_now))
        self.assertEqual(self.pre(seal_tests.new_sid(293), self.work_a, "Bash", {"command": "ls"}, agent=False), (0, "", ""))
        self.assertEqual(self.release()[0], 2)
        for path in kept:
            with self.subTest(kept=path):
                self.assertTrue(os.path.isfile(path))

    def test_tidy_moves_only_broken_handoff_records(self):
        # 見本の形の /clear の持ち越しの記録（時刻の欄がある）は、ファイルの更新が古くても壊れた記録として broken へ移さない（時刻の欄で時間の
        # 2 倍より古ければ消し、新しければ残す。今までの規則のまま）。同じ置き場所の壊れた記録（0 バイト）だけを、更新から 120 秒を過ぎたら移す
        old_ended = self.put(self.record("ended", SID), fixture("clear-ended.json"))
        fresh = json.loads(fixture("clear-started.json"))
        fresh["epoch"] = int(time.time())
        fresh_started = self.put(self.record("started", SUCC), json.dumps(fresh, sort_keys=True, separators=(",", ":")) + "\n")
        broken = self.put(self.record("ended", seal_tests.new_sid(294)), "")
        for path in (old_ended, fresh_started, broken):
            self.age(path, 600)
        rc, _out, err = self.start(seal_tests.new_sid(295), extra={"source": "startup"})
        self.assertEqual((rc, err), (0, ""))
        self.assertFalse(os.path.lexists(old_ended))
        self.assertTrue(os.path.isfile(fresh_started))
        self.assertFalse(os.path.lexists(broken))
        moved = self.handoff_names("broken")
        self.assertEqual(len(moved), 1)
        self.assertTrue(moved[0].startswith("ended.%s.json." % seal_tests.new_sid(294)), moved)


if __name__ == "__main__":
    unittest.main()
