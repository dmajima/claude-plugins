# B03 の照合（core/window.check_canary）の試験（AC-11・SC-7・INV-31。5.9 の合格の条件）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
OTHER_RUN = "r20261123T010203Z-99999999"


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % self.count


def canary_record(run, nonce, sid, observed):
    return {
        "schema": "bb.canary/1",
        "run_id": run,
        "nonce_sha256": jsonio.sha256_hex(nonce),
        "session_id": sid,
        "permission_mode": "default",
        "agent_context": "main",
        "agent_id": None,
        "env_flags": "",
        "tool_use_id": "toolu_01",
        "observed_at": jsonio.iso_utc(observed),
        "decision": "deny",
    }


class CanaryTable(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-canary-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check_row(self, row_id, spec):
        home = os.path.join(self.tmp, row_id, ".claude", ".local", "plugins", "bug-bounty")
        clock = Clock()
        deps = Deps(now=clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=home, env={})
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.work_dir(deps, RUN), roots)
        nonce = window.issue_pending(deps, RUN, "C:/p/references/scripts/entry/bb.sh")
        issued = clock.now()
        if spec.get("pending") == "missing":
            window.remove_pending(deps, nonce)
        clock.t += 1
        observed = clock.now() + timedelta(seconds=spec.get("observed_offset", 0))
        if spec.get("observed_offset", 0) < 0:
            observed = issued + timedelta(seconds=spec["observed_offset"])
        for index in range(spec.get("records", 1)):
            folder_sid = "s%d" % (index + 1)
            record_sid = "sX" if spec.get("folder") == "other" else folder_sid
            run = OTHER_RUN if spec.get("record_run") == "other" else RUN
            record_nonce = "f" * 32 if spec.get("record_nonce") == "other" else nonce
            record = canary_record(run, record_nonce, record_sid, observed)
            record.update(spec.get("record", {}))
            for name in spec.get("drop", []):
                record.pop(name, None)
            safe_io.ensure_dir(paths.session_dir(deps, folder_sid), roots)
            safe_io.write_json(paths.canary_path(deps, folder_sid), record, roots)
        if spec.get("ran"):
            safe_io.write_bytes(paths.canary_ran_path(deps, RUN), b"", roots)
        advance = spec.get("advance")
        if advance == "ttl":
            clock.t = issued.timestamp() + window.PENDING_TTL_S
        elif advance == "ttl+1":
            clock.t = issued.timestamp() + window.PENDING_TTL_S + 1
        return window.check_canary(deps, RUN, nonce)

    def test_ac11_rows(self):
        table = load_table("ac11_canary_check.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                result = self.check_row(row["id"], row["input"])
                self.assertEqual(result["confirmed"], row["expect"]["confirmed"])
                self.assertEqual(result["detail"], row["expect"]["detail"])
                if result["confirmed"]:
                    self.assertEqual(result["session_id"], "s1")
                    self.assertEqual(result["agent_context"], "main")


if __name__ == "__main__":
    unittest.main()
