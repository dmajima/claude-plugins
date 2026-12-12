# 回答の記録の試験（LD-86。B31 が回答の記録を消すこと〔core/window.close_for_run〕）
# 制御面は一時のホームに作る（利用者のホーム側の基点に触れない）。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import askbind, jsonio, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
RUN2 = "r20261123T010204Z-5e6f7a8b"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
SID_OTHER = "9c2a1f00-0000-4000-8000-000000000001"


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class AnswersBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-answers-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=lambda n: "0" * (2 * n), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(self.home, self.roots)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def open_window(self, sid=SID, run=RUN):
        venv = {"python": "C:/v/Scripts/python.exe", "pyvenv_cfg": "C:/v/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {
            "root": safe_io.to_slash(paths.work_dir(self.deps, run)),
            "inbox": safe_io.to_slash(paths.inbox_dir(self.deps, run)),
            "workspace": safe_io.to_slash(paths.workspace_dir(self.deps, run)),
        }
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": jsonio.iso_utc(self.clock.now())}
        return window.create_window(self.deps, sid, run, "retest", venv, "C:/p/references/scripts/entry/bb.sh", work, capability)

    def put_answers(self, sid):
        for folder in (askbind.answers_dir(self.deps, sid), askbind.answers_used_dir(self.deps, sid)):
            safe_io.ensure_dir(folder, self.roots)
            safe_io.write_bytes(os.path.join(folder, "toolu_01.json"), b"{}\n", self.roots)

    def has_answers(self, sid):
        return any(os.path.exists(folder) for folder in (askbind.answers_dir(self.deps, sid), askbind.answers_used_dir(self.deps, sid)))


class SessionEndClearsAnswers(AnswersBase):
    def test_b31_clears_answers_of_that_run(self):
        self.open_window(SID, RUN)
        window.create_seal(self.deps, SID, RUN)
        self.open_window(SID_OTHER, RUN2)
        self.put_answers(SID)
        self.put_answers(SID_OTHER)
        self.assertEqual(window.close_for_run(self.deps, RUN), 1)
        self.assertFalse(self.has_answers(SID))
        # ほかの実行のセッションの記録には触れない。封印は残す（LD-87）
        self.assertTrue(self.has_answers(SID_OTHER))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.exists(paths.window_path(self.deps, SID_OTHER)))

    def test_b31_after_b32_uses_the_seal(self):
        # B32 で診断区間の印が消えた後の B31 も、封印の run_id で同じセッションの記録を消す
        self.open_window(SID, RUN)
        window.create_seal(self.deps, SID, RUN)
        self.put_answers(SID)
        self.assertTrue(window.close_window(self.deps, SID))
        self.assertTrue(self.has_answers(SID))
        self.assertEqual(window.close_for_run(self.deps, RUN), 0)
        self.assertFalse(self.has_answers(SID))
        self.assertTrue(window.is_sealed(self.deps, SID))
        # 封印の run_id が違えば消さない
        self.put_answers(SID)
        window.close_for_run(self.deps, RUN2)
        self.assertTrue(self.has_answers(SID))

    def test_linked_answers_folder_is_not_followed(self):
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "keep.json"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("{}\n")
        self.open_window(SID, RUN)
        target = askbind.answers_dir(self.deps, SID)
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(outside, target)
        else:
            os.symlink(outside, target, target_is_directory=True)
        window.close_for_run(self.deps, RUN)
        self.assertTrue(os.path.isfile(os.path.join(outside, "keep.json")))


if __name__ == "__main__":
    unittest.main()
