# 試験の入口（08-impl-contracts の 7.1・7.7、LD-63）。記録した venv の python と -I -B で起動する（LD-68）
#   python -I -B tests/run_all.py [--seed N] [--repeat N] [--pattern test_*.py]
#   python -I -B tests/run_all.py --selftest --run <run_id> --hooks <test_hooks.sh の終了コードか missing>
# 実行の順は種から作った乱数で並べ替え、種を表示する。--selftest は 2 つの種（種と種 + 1）を別のプロセスで並列に回し、
# 各回の所要時間・skip の ID と理由・python と claude の版・スナップショットの版を封筒 1 行にして標準出力に出す
# skip の扱い（LD-63 の (2)）: 資産の欠け（理由に「まだ無い」「まだありません」）は失敗に数える。それ以外（環境による。
# 先頭が「環境: 」の理由を推奨）は「未実施」として ID と理由を出す（T3-04 の Linux の selftest で埋める）
# Windows の錨（start_msys_anchor）: Git Bash の /tmp（fstab の usertemp）は、同じ利用者の MSYS の処理がひとつも生きていないときに最初に
# 起きた処理の環境（TMP・TEMP、無ければ USERPROFILE）で決まり、生きている間はほかの MSYS の処理と共有される。試験は TMP・TEMP を
# 渡さずに USERPROFILE を一時のホームにして bash を起こすことがあり、それが最初の処理になると /tmp が一時のホームを指し、試験が消した後に
# 起きる bash が「could not find /tmp, please create!」を標準エラーに出す。そこで、試験を始める前に、この処理と同じ環境の bash を 1 つ
# 起こして終わりまで生かしておく（標準入力のパイプを閉じると終わる。この処理が異常に終わってもパイプが閉じて終わる）。--no-anchor で
# 起こさない（錨の無い形を確かめるとき）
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
import json  # noqa: E402
import platform  # noqa: E402
import random  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

MAX_LISTED = 50
# 1 回（1 つの種）の上限。止まった試験を見つけるためのもので、ほかの処理で混んだ端末でも届かない長さにする
WORKER_TIMEOUT_S = 3600
# selftest の試験の出力（bb.sh の bb_selftest がこの実行の作業フォルダの tmp に書く名前。試験で bb.sh と突き合わせる）。
# 失敗したときは bb.sh が venv だけを消して作業フォルダを残すので、その場所を表示に出す（x20 の infra の L9）
KEPT_LOGS = ("test_hooks.out", "run_all.err")
# 資産の欠けの skip（失敗に数える）の理由の目印
MISSING_MARKERS = ("まだ無い", "まだない", "まだありません")
ENV_PREFIX = "環境: "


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


def skip_kind(reason):
    """skip の理由の区分: missing_asset（資産の欠け。失敗に数える）か not_run（環境による未実施）"""
    text = str(reason or "")
    return "missing_asset" if any(marker in text for marker in MISSING_MARKERS) else "not_run"


def _skips(result):
    found = {"missing_asset": [], "not_run": []}
    for case, reason in result.skipped:
        found[skip_kind(reason)].append({"id": case.id(), "reason": str(reason)})
    return found


def _failed_ids(result):
    return [case.id() for case, _trace in result.failures + result.errors]


def summarize(seed, result, seconds):
    """1 回の結果の要約（JSON にできる形）"""
    skips = _skips(result)
    return {
        "seed": seed,
        "tests": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "not_run": len(skips["not_run"]),
        "missing_assets": len(skips["missing_asset"]),
        "seconds": round(seconds, 1),
        "failed_ids": _failed_ids(result),
        "not_run_items": skips["not_run"],
        "missing_items": skips["missing_asset"],
    }


def run_ok(summary):
    return summary.get("worker_error") is None and summary["failures"] == 0 and summary["errors"] == 0 and summary["missing_assets"] == 0


def _parse(argv):
    parser = argparse.ArgumentParser(prog="run_all.py", add_help=True)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--pattern", default="test_*.py")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--run", default=None)
    parser.add_argument("--hooks", default="missing")
    parser.add_argument("--no-anchor", action="store_true", help="Windows の錨の bash を起こさない")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def find_msys_bash(windows=None, path=None):
    """Windows の Git Bash（MSYS の bash）の絶対パスか None。PATH（path を渡せばその値）の絶対の項目（ドライブか UNC の根から始まる綴り）だけを
    順に見て、bash.exe を os.path.isfile で探す（作業ディレクトリ・相対の項目は探さない。PATHEXT の bash.bat・bash.cmd も探さない。
    shutil.which は Windows で作業ディレクトリを先に探すことがあるので使わない）。System32 と WindowsApps の bash は WSL を起こすので使わない。
    PATH に無ければ Git for Windows の既定の場所を見る。Windows でなければ None"""
    windows = os.name == "nt" if windows is None else windows
    if not windows:
        return None
    value = envpolicy.get("PATH") if path is None else path
    folders = [folder for folder in (value or "").split(os.pathsep) if folder]
    folders += [r"C:\Program Files\Git\usr\bin", r"C:\Program Files\Git\bin"]
    for folder in folders:
        lowered = folder.lower()
        if "system32" in lowered or "windowsapps" in lowered:
            continue
        drive, rest = os.path.splitdrive(folder)
        if not drive or not rest.startswith(("\\", "/")):
            continue
        candidate = os.path.join(folder, "bash.exe")
        if os.path.isfile(candidate):
            return candidate
    return None


def start_msys_anchor(windows=None):
    """Windows の錨: この処理と同じ環境の Git Bash を 1 つ起こし、標準入力のパイプを開いたまま生かす（Popen か None）。Git Bash が無い・
    Windows でない・起こせないときは None（試験はそのまま回る）"""
    bash = find_msys_bash(windows)
    if bash is None:
        return None
    try:
        return subprocess.Popen([bash, "-c", "read -r _"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                cwd=tempfile.gettempdir(), encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return None


def stop_msys_anchor(proc):
    """錨の標準入力を閉じて終わりを待つ（終わらなければ止める）"""
    if proc is None:
        return
    try:
        proc.stdin.close()
    except (OSError, ValueError):
        pass
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass


def _hooks_result(value):
    if value.isdigit():
        return {"result": "pass" if int(value) == 0 else "fail", "exit": int(value)}
    return {"result": "not_run", "exit": None}


def _worker(seed, pattern):
    """1 つの種を回し、要約の JSON を標準出力の 1 行に出す（試験の出力は標準エラー）"""
    started = time.monotonic()
    result = run_once(seed, pattern, sys.stderr)
    sys.stdout.write(json.dumps(summarize(seed, result, time.monotonic() - started), ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0


def _worker_failed(seed, why, seconds):
    return {"seed": seed, "tests": 0, "failures": 0, "errors": 1, "skipped": 0, "not_run": 0, "missing_assets": 0,
            "seconds": round(seconds, 1), "failed_ids": ["run_all.worker(seed=%d): %s" % (seed, why)], "not_run_items": [],
            "missing_items": [], "worker_error": why}


def run_parallel(seeds, pattern, err_stream):
    """種ごとに別のプロセスで回す（並列）。各回の要約の並び。試験の出力は種ごとにまとめて err_stream に写す"""
    folder = tempfile.mkdtemp(prefix="bb-runall-")
    try:
        procs = []
        for seed in seeds:
            err_path = os.path.join(folder, "seed-%d.err" % seed)
            err_file = open(err_path, "w", encoding="utf-8", errors="replace")
            argv = [sys.executable, "-I", "-B", os.path.join(_TESTS, "run_all.py"), "--worker", "--seed", str(seed), "--pattern", pattern]
            proc = subprocess.Popen(argv, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err_file,
                                    encoding="utf-8", errors="replace")
            procs.append((seed, proc, err_file, err_path, time.monotonic()))
        summaries = []
        for seed, proc, err_file, err_path, started in procs:
            try:
                out, _ = proc.communicate(timeout=WORKER_TIMEOUT_S)
                why = None if proc.returncode == 0 else "終了コード %d" % proc.returncode
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate()
                why = "時間切れ（%d 秒）" % WORKER_TIMEOUT_S
            finally:
                err_file.close()
            summary = None
            lines = [line for line in (out or "").splitlines() if line.startswith("{")]
            if why is None and lines:
                try:
                    summary = json.loads(lines[-1])
                except ValueError:
                    why = "要約を読めません"
            elif why is None:
                why = "要約がありません"
            summaries.append(summary if summary is not None else _worker_failed(seed, why, time.monotonic() - started))
            with open(err_path, "r", encoding="utf-8", errors="replace") as handle:
                err_stream.write("==== seed %d ====\n" % seed)
                shutil.copyfileobj(handle, err_stream)
        err_stream.flush()
        return summaries
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _versions():
    """python・claude・スナップショットの版（読めなければ None）"""
    claude = {"version": None, "display": None, "status": "not_checked"}
    try:
        from core import deps as deps_mod
        from preflight import client_version

        found = client_version.resolve(deps_mod.default_deps())
        claude = {"version": found.get("version"), "display": found.get("display"), "status": found.get("status")}
    except Exception as exc:
        claude = {"version": None, "display": None, "status": "error:" + exc.__class__.__name__}
    snapshot = None
    try:
        sys.path[:0] = [_TESTS]
        from stubs import snapshot_fetch

        snapshot = snapshot_fetch.snapshot_version()
    except Exception:
        snapshot = None
    return platform.python_version(), claude, snapshot


def _unique(items, key):
    seen = set()
    out = []
    for item in items:
        value = item[key] if isinstance(item, dict) else item
        if value in seen:
            continue
        seen.add(value)
        out.append(item)
    return out


def kept_logs_dir(run_id):
    """失敗した selftest の試験の出力を bb.sh が残す場所（その実行の作業フォルダの tmp。/ 区切り）。求められなければ None"""
    if run_id is None:
        return None
    try:
        from core import deps as deps_mod
        from core import paths, safe_io

        return safe_io.to_slash(paths.tmp_dir(deps_mod.default_deps(), run_id))
    except Exception:
        return None


def selftest_data(seed, runs, hooks, seconds, versions, kept=None):
    """selftest の封筒の data と表示（runs は各回の要約。versions は (python, claude, snapshot)。kept は失敗のときに試験の出力を
    残す場所〔kept_logs_dir〕で、失敗のときだけ表示と data.kept_logs に出す）"""
    python_version, claude, snapshot = versions
    failed = _unique([test_id for item in runs for test_id in item["failed_ids"]], None)
    missing = _unique([entry for item in runs for entry in item["missing_items"]], "id")
    not_run = _unique([entry for item in runs for entry in item["not_run_items"]], "id")
    tests_ok = all(run_ok(item) for item in runs)
    ok = tests_ok and hooks["result"] == "pass"
    data = {
        "seed": seed,
        "parallel": True,
        "seconds": round(seconds, 1),
        "runs": [dict((key, item[key]) for key in ("seed", "tests", "failures", "errors", "skipped", "not_run", "missing_assets", "seconds")) for item in runs],
        "failed": failed[:MAX_LISTED],
        "failed_count": len(failed),
        "missing_assets": missing[:MAX_LISTED],
        "missing_assets_count": len(missing),
        "not_run": not_run[:MAX_LISTED],
        "not_run_count": len(not_run),
        "hooks": hooks,
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python_version": python_version,
        "claude_version": claude.get("version"),
        "claude_status": claude.get("status"),
        "snapshot_version": snapshot.get("text") if isinstance(snapshot, dict) else None,
        "kept_logs": [kept + "/" + name for name in KEPT_LOGS] if kept and not ok else None,
    }
    times = "・".join("%.1f 秒" % item["seconds"] for item in runs)
    display = [
        "自己試験: %s（種 %d・%d 回を並列・各回 %s・全体 %.1f 秒）" % ("全件成功" if ok else "失敗あり", seed, len(runs), times, seconds),
        "フックの試験（test_hooks.sh）: %s" % {"pass": "成功", "fail": "失敗", "not_run": "未実施（失敗として扱います）"}[hooks["result"]],
    ]
    if failed:
        display.append("失敗 %d 件（data.failed に ID）" % len(failed))
    if missing:
        display.append("資産の欠けによる skip %d 件（失敗として扱います。data.missing_assets に ID と理由）" % len(missing))
    if not_run:
        display.append("未実施 %d 件（環境による。data.not_run に ID と理由）: %s" % (len(not_run), "・".join(entry["id"] for entry in not_run[:5])
                                                                         + ("ほか" if len(not_run) > 5 else "")))
    if data["kept_logs"]:
        display.append("試験の出力を残しました（失敗の調べに使う。自動では消しません）: %s" % "・".join(data["kept_logs"]))
    display.append("版: python %s・claude %s・スナップショット %s" % (python_version, claude.get("display") or "版不明", data["snapshot_version"] or "なし"))
    return ok, data, display


def main(argv=None):
    args = _parse(sys.argv[1:] if argv is None else argv)
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 2 ** 31)
    if args.worker:
        return _worker(seed, args.pattern)
    # 種ごとの worker は親の錨の生きている間に回る（worker は錨を起こさない）
    anchor = None if args.no_anchor else start_msys_anchor()
    try:
        return _main(args, seed)
    finally:
        stop_msys_anchor(anchor)


def _main(args, seed):
    if not args.selftest:
        runs = []
        for index in range(max(1, args.repeat)):
            started = time.monotonic()
            result = run_once(seed + index, args.pattern, sys.stderr)
            runs.append(summarize(seed + index, result, time.monotonic() - started))
        for item in runs:
            sys.stdout.write(("seed=%(seed)d tests=%(tests)d failures=%(failures)d errors=%(errors)d skipped=%(skipped)d "
                              "not_run=%(not_run)d missing_assets=%(missing_assets)d seconds=%(seconds).1f\n") % item)
        for test_id in _unique([test_id for item in runs for test_id in item["failed_ids"]], None)[:MAX_LISTED]:
            sys.stdout.write("FAILED " + test_id + "\n")
        for entry in _unique([entry for item in runs for entry in item["missing_items"]], "id")[:MAX_LISTED]:
            sys.stdout.write("MISSING " + entry["id"] + " " + entry["reason"] + "\n")
        for entry in _unique([entry for item in runs for entry in item["not_run_items"]], "id")[:MAX_LISTED]:
            sys.stdout.write("NOT_RUN " + entry["id"] + " " + entry["reason"] + "\n")
        return 0 if all(run_ok(item) for item in runs) else 1
    from core import output, schema

    started = time.monotonic()
    runs = run_parallel([seed, seed + 1], args.pattern, sys.stderr)
    seconds = time.monotonic() - started
    hooks = _hooks_result(args.hooks)
    run_id = args.run if schema.is_run_id(args.run) else None
    ok, data, display = selftest_data(seed, runs, hooks, seconds, _versions(), kept=kept_logs_dir(run_id))
    env = output.envelope("selftest", run_id, 0 if ok else 1, display=display, data=data)
    return output.emit(env)


if __name__ == "__main__":
    sys.exit(main())
