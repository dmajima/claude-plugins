# entry/dispatch の試験（3.2 の形の全体一致・終了コード 2・担当のモジュールが無いときの 1・例外の封筒・2.4）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import builtins
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, paths, safe_io, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from entry import dispatch  # noqa: E402

RUN = "r20261123T010203Z-1a2b3c4d"
SAMPLES = {"R": RUN, "N": "0123456789abcdef0123456789abcdef", "H": "ab" * 32, "I": "args.txt", "P": "p0001", "E": "e1", "S": "approve", "M": "audit"}


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


def sample_rest(form):
    return " ".join(SAMPLES[token[1:-1]] if token.startswith("<") else token for token in form.split(" "))


class FormsTable(unittest.TestCase):
    def test_ac11_rows(self):
        table = load_table("ac11_dispatch_forms.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                text = row["argv"]
                for part in ("R", "N", "H"):
                    text = text.replace("<%s>" % part, SAMPLES[part])
                argv = text.split(" ") if text else []
                if row["expect"] == "usage":
                    with self.assertRaises(dispatch.UsageError):
                        dispatch.classify(argv)
                else:
                    self.assertEqual(dispatch.classify(argv)[0], row["expect"])

    def test_rest_regexes_match_samples(self):
        ids = sorted(set(form_id for form_id, _form in dispatch.REST_FORMS))
        self.assertEqual(len(ids), 34)
        for form_id, form in dispatch.REST_FORMS:
            with self.subTest(form=form):
                rest = sample_rest(form)
                self.assertTrue(any(re.fullmatch(regex, rest) for regex in dispatch.rest_regexes(form_id)))
                self.assertFalse(any(re.fullmatch(regex, rest + " x") for regex in dispatch.rest_regexes(form_id)))
                self.assertFalse(any(re.fullmatch(regex, " " + rest) for regex in dispatch.rest_regexes(form_id)))

    def test_every_python_form_has_a_handler(self):
        for form_id, form in dispatch.REST_FORMS:
            if form_id in dispatch.BASH_ONLY or form_id in ("B01", "B03", "B31"):
                continue
            with self.subTest(form_id=form_id):
                # 担当のモジュールは並行して書かれているので、読み込みの失敗は数えず、表の対応の欠けだけを見る
                try:
                    dispatch.module_main(form_id, form.split(" "))
                except Exception as exc:
                    self.assertNotIn("担当のモジュールがありません", str(exc))
        with self.assertRaises(ImportError):
            dispatch.module_main("B99", ["x", "y"])


class MainBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-disp-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.deps = Deps(now=lambda: datetime(2026, 11, 23, 1, 2, 3, tzinfo=timezone.utc), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_work(self):
        safe_io.ensure_dir(paths.work_dir(self.deps, RUN), self.roots)
        window.save_state(self.deps, RUN, window.new_state(RUN, "audit"))

    def call(self, argv):
        out = io.StringIO()
        code = dispatch.main(argv, deps=self.deps, out=out)
        lines = out.getvalue().splitlines()
        return code, lines, (json.loads(lines[0]) if lines else None)


class Main(MainBase):
    def test_usage_error(self):
        for argv, cmd in ((["nope"], "?"), (["preflight", "run"], "preflight run"), (["selftest"], "selftest"), ([], "?")):
            with self.subTest(argv=argv):
                code, lines, env = self.call(argv)
                self.assertEqual((code, len(lines), env["exit"], env["ok"], env["cmd"]), (2, 1, 2, False, cmd))
                self.assertEqual(env["reasons"], [])

    def test_missing_work_is_13(self):
        code, lines, env = self.call(["preflight", "run", "--run", RUN])
        self.assertEqual((code, env["exit"], env["run_id"]), (13, 13, RUN))

    def test_missing_module_is_1(self):
        self.make_work()
        with mock.patch.object(dispatch, "module_main", side_effect=ImportError("x")):
            code, lines, env = self.call(["plan", "make", "--run", RUN])
        self.assertEqual((code, env["display"]), (1, [dispatch.MISSING_MESSAGE]))

    def test_handler_success_records_step(self):
        self.make_work()
        seen = []

        def handler(argv, deps):
            seen.append(list(argv))
            return 0

        with mock.patch.object(dispatch, "module_main", return_value=handler):
            code, lines, env = self.call(["scope", "show", "--run", RUN])
        self.assertEqual((code, lines), (0, []))
        self.assertEqual(seen, [["scope", "show", "--run", RUN]])
        self.assertEqual(window.load_state(self.deps, RUN)["steps"][-1]["cmd"], "scope show")

    def test_unexpected_exception_hides_details(self):
        self.make_work()

        def handler(argv, deps):
            raise RuntimeError("secret-value-1234")

        with mock.patch.object(dispatch, "module_main", return_value=handler):
            code, lines, env = self.call(["scope", "show", "--run", RUN])
        self.assertEqual((code, env["display"]), (1, [dispatch.INTERNAL_MESSAGE]))
        self.assertNotIn("secret-value-1234", lines[0])
        self.assertNotIn("Traceback", lines[0])

    def test_bberror_keeps_exit_code(self):
        self.make_work()

        def handler(argv, deps):
            raise BBError("連鎖が一致しません", exit_code=12)

        with mock.patch.object(dispatch, "module_main", return_value=handler):
            code, lines, env = self.call(["ledger", "nsm", "--run", RUN])
        self.assertEqual((code, env["exit"], env["display"]), (12, 12, ["連鎖が一致しません"]))

    def test_non_int_handler_result_is_1(self):
        self.make_work()
        with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: None):
            code, lines, env = self.call(["scope", "show", "--run", RUN])
        self.assertEqual(code, 1)

    def test_window_extended_on_each_call(self):
        self.make_work()
        calls = []
        with mock.patch.object(dispatch.window, "extend_for_run", side_effect=lambda deps, run_id, sid=None: calls.append(run_id)):
            with mock.patch.object(dispatch, "module_main", return_value=lambda argv, deps: 0):
                self.call(["scope", "show", "--run", RUN])
        self.assertEqual(calls, [RUN])


class SanitizerLoad(MainBase):
    """封筒の秘匿の検査（report/mask.py の mask_text）を読み込めないときは、黙って検査を外さない。命令を実行せず、固定の文だけの
    封筒（終了コード 1）を出す。ImportError のほかの読み込みの失敗でも、traceback ではなく封筒を出す"""

    def blocked(self, error):
        real = builtins.__import__

        def fake(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "report.mask" or (name == "report" and fromlist and "mask" in fromlist):
                raise error
            return real(name, globals, locals, fromlist, level)

        return mock.patch("builtins.__import__", new=fake)

    def run_blocked(self, patcher):
        self.make_work()
        seen = []

        def handler(argv, deps):
            seen.append(list(argv))
            return 0

        with mock.patch.object(dispatch, "module_main", return_value=handler):
            with patcher:
                code, lines, env = self.call(["scope", "show", "--run", RUN])
        return seen, code, lines, env

    def assert_stopped(self, seen, code, lines, env):
        self.assertEqual(seen, [], "検査なしで命令を実行しない")
        self.assertEqual((code, len(lines), env["exit"], env["ok"]), (1, 1, 1, False))
        self.assertEqual(env["display"], [dispatch.SANITIZER_MESSAGE])
        self.assertEqual((env["reasons"], env["next"], env["data"]), ([], [], {}))
        self.assertNotIn("Traceback", lines[0])
        # 段を起動していない（steps_started に B07 を足していない）
        self.assertNotIn("B07", window.load_state(self.deps, RUN).get("steps_started", []))

    def test_import_error_stops_without_running(self):
        self.assert_stopped(*self.run_blocked(self.blocked(ImportError("no mask"))))

    def test_other_exception_still_emits_envelope(self):
        # 読み込みの途中の想定外の例外（モジュールの先頭の処理の失敗など）でも、封筒 1 行を出して止める
        self.assert_stopped(*self.run_blocked(self.blocked(RuntimeError("secret-value-1234"))))

    def test_missing_function_stops(self):
        from report import mask

        self.assert_stopped(*self.run_blocked(mock.patch.object(mask, "mask_text", None)))

    def test_loader_raises_instead_of_returning_none(self):
        with self.blocked(ImportError("no mask")):
            with self.assertRaises(ImportError):
                dispatch._load_sanitizer()

    def test_loaded_sanitizer_is_used(self):
        # 読み込めたときは、命令の封筒に秘匿の検査を通す（configure に渡した関数が使われる）
        self.make_work()
        calls = []

        def fake_mask(text):
            calls.append(text)
            return text

        def handler(argv, deps):
            return dispatch.output.emit(dispatch.output.envelope("scope show", RUN, 0, display=["表示"]))

        with mock.patch.object(dispatch, "_load_sanitizer", return_value=fake_mask):
            with mock.patch.object(dispatch, "module_main", return_value=handler):
                with mock.patch("sys.stdout", new=io.StringIO()):
                    dispatch.main(["scope", "show", "--run", RUN], deps=self.deps, out=io.StringIO())
        self.assertIn("表示", calls)


if __name__ == "__main__":
    unittest.main()
