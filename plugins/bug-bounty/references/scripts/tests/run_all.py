# 試験の入口（08-impl-contracts の 7.1・7.7）。記録した venv の python と -I で起動する
#   python -I tests/run_all.py [--seed N] [--repeat N] [--pattern test_*.py]
#   python -I tests/run_all.py --selftest --run <run_id> --hooks <test_hooks.sh の終了コードか missing>
# 実行の順は種から作った乱数で並べ替え、種を表示する。--selftest は 2 回（種と種 + 1）回し、封筒 1 行を標準出力に出す
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
# 自己試験（B34）でプラグインのフォルダへ __pycache__ を書かない
sys.dont_write_bytecode = True

import os

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)


def _drop(item):
    if item in ("", "."):
        return True
    try:
        return os.path.normcase(os.path.realpath(item)) == os.path.normcase(os.path.realpath(os.getcwd()))
    except (OSError, ValueError):
        return False


sys.path[:] = [item for item in sys.path if not _drop(item)]
sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402

envpolicy.scrub()

import argparse  # noqa: E402
import platform  # noqa: E402
import random  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

MAX_LISTED = 50


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            for case in _flatten(item):
                yield case
        else:
            yield item


def run_once(seed, pattern, stream):
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=_TESTS, pattern=pattern, top_level_dir=_TESTS)
    cases = list(_flatten(suite))
    random.Random(seed).shuffle(cases)
    runner = unittest.TextTestRunner(stream=stream, verbosity=1)
    return runner.run(unittest.TestSuite(cases))


def _summary(seed, result):
    return {
        "seed": seed,
        "tests": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
    }


def _failed_ids(result):
    return [case.id() for case, _trace in result.failures + result.errors]


def _parse(argv):
    parser = argparse.ArgumentParser(prog="run_all.py", add_help=True)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--pattern", default="test_*.py")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--run", default=None)
    parser.add_argument("--hooks", default="missing")
    return parser.parse_args(argv)


def _hooks_result(value):
    if value.isdigit():
        return {"result": "pass" if int(value) == 0 else "fail", "exit": int(value)}
    return {"result": "not_run", "exit": None}


def main(argv=None):
    args = _parse(sys.argv[1:] if argv is None else argv)
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 2 ** 31)
    repeat = 2 if args.selftest else max(1, args.repeat)
    stream = sys.stderr
    runs = []
    failed = []
    for index in range(repeat):
        result = run_once(seed + index, args.pattern, stream)
        runs.append(_summary(seed + index, result))
        for test_id in _failed_ids(result):
            if test_id not in failed:
                failed.append(test_id)
    tests_ok = all(item["failures"] == 0 and item["errors"] == 0 for item in runs)
    if not args.selftest:
        for item in runs:
            sys.stdout.write("seed=%(seed)d tests=%(tests)d failures=%(failures)d errors=%(errors)d skipped=%(skipped)d\n" % item)
        for test_id in failed[:MAX_LISTED]:
            sys.stdout.write("FAILED " + test_id + "\n")
        return 0 if tests_ok else 1
    from core import output, schema

    hooks = _hooks_result(args.hooks)
    ok = tests_ok and hooks["result"] == "pass"
    exit_code = 0 if ok else 1
    run_id = args.run if schema.is_run_id(args.run) else None
    display = [
        "自己試験: %s（種 %d・%d 回）" % ("全件成功" if ok else "失敗あり", seed, repeat),
        "フックの試験（test_hooks.sh）: %s" % {"pass": "成功", "fail": "失敗", "not_run": "未実施（失敗として扱います）"}[hooks["result"]],
    ]
    data = {
        "seed": seed,
        "runs": runs,
        "failed": failed[:MAX_LISTED],
        "failed_count": len(failed),
        "hooks": hooks,
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python_version": platform.python_version(),
        "claude_version": None,
        "snapshot_version": None,
    }
    env = output.envelope("selftest", run_id, exit_code, display=display, data=data)
    return output.emit(env)


if __name__ == "__main__":
    sys.exit(main())
