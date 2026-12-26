# フックの所要時間を測る道具（開発者・メンテナが手で回す。診断の手順と自己試験からは使わない）
#   <venv の python> -I -B scripts/hooks/tests/measure_hooks.py [--runs N] [--bash <bash の場所>] [--warm] [--json]
#     [--only <場面,…>] [--plugin-root <別の写しのプラグインの根。直す前と後を比べるとき>]
# 一時のホームに制御面の記録を作り、フックの登録（hooks/hooks.json。.claude-plugin/plugin.json の hooks が別の設定を指す古い写しは、その設定）の
# 各イベントの起動の行を Claude Code と同じく bash -c で起こして、起動から終わりまでの時間（ミリ秒）を測り、場面ごとの p50・p95・p99・最大を出す
# （百分位は小さい順に並べた ceil(比 × 回数) 番目の値。回数が 100 より少ないと p99 は最大と同じ）。共有のランチャーを使う行は、ホームを環境変数で
# 替えられないので、入口を台（drive.mjs。ホームだけを一時の場所に替えて、本番の入口をそのまま読み込む）に替え、本物のホームで探される目印を外す。
# 測る bash のフォルダを PATH の先頭に足す（PATH で bash を探す前の形の写しを --plugin-root で比べるときに、その行の bash が測る bash と同じものに
# なるようにする）。利用者のホーム側の基点には触れない。ネットワークは使わない
# 場面（names）:
#   pre-none          PreToolUse（制御面に記録が無い。ランチャーが目印を見るだけで、node を起こさずに終わる。ふだんの道具の呼び出し）
#   pre-other-seal    PreToolUse（ほかのセッションの封印が残っている。node を起こし、診断区間の外として通す）
#   pre-expired       PreToolUse（ほかのセッションの期限切れの印と期限切れの pending。片づける回。回ごとに作り直す）
#   pre-sealed-read   PreToolUse（自分のセッションの封印。Read を封印のモードで通す）
#   pre-sealed-deny   PreToolUse（自分のセッションの封印。Bash を封印のモードで止める）
#   pre-window-fast   PreToolUse（自分のセッションの診断区間の中。Read を高速経路で通す）
#   pre-window-python PreToolUse（自分のセッションの診断区間の中。Edit を python の段で止める。venv の python で回したときだけ）
#   end-sealed        SessionEnd（自分のセッションの封印を sealed-ended へ移す。回ごとに作り直す）
#   end-window        SessionEnd（封印と期限の内の診断区間の印〔対象の実体パスつき〕と実行の state.json がある。対象の場所には触れずに移す）
#   end-clear         SessionEnd（reason が clear。/clear の持ち越しの記録を書き、封印は残す）
# SessionEnd のフックは、Claude Code が全体に短い時間の予算（既定 1.5 秒。プラグインの timeout では上がらない）を当てるので、end-* の p95 が
# それより十分に短いことを確かめる
#   start-resume      SessionStart（resume。sealed-ended から封印を戻す。回ごとに作り直す）
#   start-startup     SessionStart（startup。ほかのセッションの 8 時間より前の封印が残っているときの知らせ）
# --warm: 測る間、別の bash を 1 つ起こしたままにする（Windows の Git Bash は、同じ利用者の MSYS の処理が 1 つでも生きていると起動が速い。
#   Git Bash の端末を開いているかどうかで、ふだんの値が変わる）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import tempfile
import time

_HERE = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(os.path.dirname(_HERE))
sys.path[:0] = [_SCRIPTS]

from core import envpolicy, names, paths  # noqa: E402

PLUGIN = paths.plugin_root()
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
OTHER = "9c2a1f00-0000-4000-8000-000000000001"
RUN = "r20261123T010203Z-1a2b3c4d"
DEFAULT_RUNS = 30
WARMUP_RUNS = 2


def find_bash(explicit=None):
    """Git Bash か POSIX の bash の絶対パス（PATH の絶対の項目だけを探す。作業ディレクトリと相対の項目は探さない。Windows は bash.exe だけを
    探し、System32 と WindowsApps の bash は WSL を起動するので使わない。Git for Windows の既定の場所を先に見る）"""
    if explicit:
        return explicit
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [r"C:\Program Files\Git\bin"] + folders
        for folder in folders:
            drive, rest = os.path.splitdrive(folder)
            if "system32" in folder.lower() or "windowsapps" in folder.lower() or not drive or not rest.startswith(("\\", "/")):
                continue
            candidate = os.path.join(folder, "bash.exe")
            if os.path.isfile(candidate):
                return candidate
        return None
    return shutil.which("bash", path=os.pathsep.join(folder for folder in folders if os.path.isabs(folder)))


def to_slash(path):
    return path.replace("\\", "/")


def hooks_file(plugin):
    """プラグインの根 plugin の Claude Code のフックの設定の場所（マニフェストの hooks が指すもの。鍵が無ければ既定の hooks/hooks.json）"""
    with open(os.path.join(plugin, ".claude-plugin", "plugin.json"), encoding="utf-8") as handle:
        relative = json.load(handle).get("hooks")
    if not relative:
        return os.path.join(plugin, "hooks", "hooks.json")
    return os.path.join(plugin, *relative.split("/"))


def lines(plugin):
    """プラグインの根 plugin のフックの登録の、各イベントの起動の行と、記録が無いときの行（none）。共有のランチャーを使う行は、入口を台に替えて
    目印を外す。記録が無いときの行は、本番の入口のまま、どのプラグインのものでもない名前の目印を渡して、ランチャーだけで終わる所を測る"""
    with open(hooks_file(plugin), encoding="utf-8") as handle:
        hooks = json.load(handle)["hooks"]
    table = dict((event, hooks[event][0]["hooks"][0]["command"]) for event in ("PreToolUse", "SessionEnd", "SessionStart"))
    table["none"] = table["PreToolUse"].replace("/plugins/%s/" % names.PLUGIN_NAME, "/plugins/%s-none/" % names.PLUGIN_NAME)
    for event in ("PreToolUse", "SessionEnd", "SessionStart"):
        if "/hooks/run.mjs" in table[event]:
            table[event] = table[event].split(' ".claude/', 1)[0].replace("/hooks/run.mjs", "/scripts/hooks/tests/drive.mjs")
    return table


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


class Home(object):
    """一時のホームと制御面の記録"""

    def __init__(self, root):
        self.root = root
        self.home = os.path.join(root, "home")
        self.base = os.path.join(self.home, ".claude", ".local", "plugins", names.PLUGIN_NAME)
        self.work = os.path.join(root, "work-dir")
        # 診断の対象の場所（PATH から除く場所。中は空）
        self.target = os.path.join(root, "target")
        os.makedirs(self.work, exist_ok=True)
        os.makedirs(os.path.join(self.target, "bin"), exist_ok=True)

    def reset(self):
        shutil.rmtree(self.base, ignore_errors=True)
        os.makedirs(self.base)

    def seal(self, sid, where="control", age=None):
        """封印を置く（age 秒を渡すと、その秒だけ前に置いた形にする〔更新時刻〕）"""
        record = '{"created_at":"2026-12-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' % (RUN, sid)
        if where == "control":
            path = os.path.join(self.base, "control", sid, "seal.json")
        else:
            path = os.path.join(self.base, "sealed-ended", sid + ".json")
        write(path, record)
        if age is not None:
            when = time.time() - age
            os.utime(path, (when, when))

    def state(self, target):
        """その実行の作業フォルダの state.json（段を 30 回進めた大きさ。対象の実体パスは最後の鍵）"""
        steps = [{"at": "2026-12-01T00:00:%02d.000Z" % index, "cmd": "work next"} for index in range(30)]
        record = {"schema": "bb.state/1", "run_id": RUN, "mode": "retest", "session_id": SID, "steps": steps, "target_realpath": to_slash(target)}
        write(os.path.join(self.base, "work", RUN, "state.json"), json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")

    def window(self, sid, created, expires, python="x", cfg="y", cfg_sha="a" * 64, target=None):
        record = {"schema": "bb.window/1", "session_id": sid, "run_id": RUN, "mode": "retest", "python": to_slash(python),
                  "pyvenv_cfg": to_slash(cfg), "pyvenv_cfg_sha256": cfg_sha, "created_epoch": created, "expires_epoch": expires,
                  "entry": to_slash(os.path.join(PLUGIN, "scripts", "entry", "bb.sh")),
                  "work": {"root": "C:/w", "inbox": "C:/w/inbox", "workspace": "C:/w/workspace"}, "data_root": None,
                  "target_realpath": None if target is None else to_slash(target),
                  "capability": {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": "2026-12-01T00:00:00.000Z"},
                  "attended": {"value": "undetermined", "reason": None}, "plugin_version": "0.1.0"}
        write(os.path.join(self.base, "control", sid, "window.json"), json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")

    def pending(self, name, expires_at):
        record = {"schema": "bb.pending/1", "run_id": RUN, "nonce_sha256": name, "entry": "e", "issued_at": "2020-01-01T00:00:00.000Z",
                  "expires_at": expires_at}
        write(os.path.join(self.base, "pending", name + ".json"), json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")


def pre_input(sid, tool, tool_input):
    return json.dumps({"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "permission_mode": "default",
                       "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": "toolu_m"}, separators=(",", ":"))


def session_input(sid, event, **extra):
    data = {"session_id": sid, "transcript_path": "t.jsonl", "cwd": "x", "hook_event_name": event}
    data.update(extra)
    return json.dumps(data, separators=(",", ":"))


def scenarios(home):
    """(名前, 起動の行の名前, 入力, 準備, 準備を回ごとに行うか, 期待の終了コード)"""
    now = int(time.time())
    rows = []

    def none():
        home.reset()

    def other_seal():
        home.reset()
        home.seal(OTHER)

    def other_old_seal():
        # 知らせが数える形（8 時間より前に置いた封印。会話の記録は無い）
        home.reset()
        home.seal(OTHER, age=9 * 3600)

    def expired():
        home.reset()
        home.window(OTHER, now - 7200, now - 3600)
        home.pending("a" * 64, "2020-01-01T00:10:00.000Z")

    def sealed():
        home.reset()
        home.seal(SID)

    def window_fast():
        home.reset()
        home.window(SID, now - 10, now + 3000)

    def end_sealed():
        home.reset()
        home.seal(SID)

    def end_window():
        home.reset()
        home.seal(SID)
        home.window(SID, now - 10, now + 3000, target=home.target)
        home.state(home.target)

    def start_resume():
        home.reset()
        home.seal(SID, where="ended")

    rows.append(("pre-none", "none", pre_input(SID, "Bash", {"command": "ls"}), none, False, 0))
    rows.append(("pre-other-seal", "PreToolUse", pre_input(SID, "Bash", {"command": "ls"}), other_seal, False, 0))
    rows.append(("pre-expired", "PreToolUse", pre_input(SID, "Bash", {"command": "ls"}), expired, True, 0))
    rows.append(("pre-sealed-read", "PreToolUse", pre_input(SID, "Read", {"file_path": "C:/x/a.txt"}), sealed, False, 0))
    rows.append(("pre-sealed-deny", "PreToolUse", pre_input(SID, "Bash", {"command": "rm -rf /"}), sealed, False, 2))
    rows.append(("pre-window-fast", "PreToolUse", pre_input(SID, "Read", {"file_path": "C:/x/a.txt"}), window_fast, False, 0))
    venv_cfg = os.path.join(sys.prefix, "pyvenv.cfg")
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix) and os.path.isfile(venv_cfg):
        def window_python():
            home.reset()
            home.window(SID, now - 10, now + 3000, python=sys.executable, cfg=venv_cfg, cfg_sha=sha256_file(venv_cfg))

        rows.append(("pre-window-python", "PreToolUse", pre_input(SID, "Edit", {"file_path": "x"}), window_python, False, 2))
    rows.append(("end-sealed", "SessionEnd", session_input(SID, "SessionEnd", reason="prompt_input_exit"), end_sealed, True, 0))
    rows.append(("end-window", "SessionEnd", session_input(SID, "SessionEnd", reason="prompt_input_exit"), end_window, True, 0))
    rows.append(("end-clear", "SessionEnd", session_input(SID, "SessionEnd", reason="clear"), end_sealed, True, 0))
    rows.append(("start-resume", "SessionStart", session_input(SID, "SessionStart", source="resume"), start_resume, True, 0))
    rows.append(("start-startup", "SessionStart", session_input(SID, "SessionStart", source="startup"), other_old_seal, False, 0))
    return rows


def percentile(values, ratio):
    ordered = sorted(values)
    index = max(0, int(math.ceil(ratio * len(ordered))) - 1)
    return ordered[index]


def run_once(bash, command, text, env, cwd):
    started = time.perf_counter()
    done = subprocess.run([bash, "-c", command], input=text, env=env, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=120)
    return (time.perf_counter() - started) * 1000.0, done.returncode, done.stderr


def msys_processes():
    """Windows で生きている Git の MSYS の処理の数（tasklist の bash.exe と sh.exe。数えられなければ None）"""
    if os.name != "nt":
        return None
    try:
        done = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    count = 0
    for line in done.stdout.splitlines():
        name = line.split(",")[0].strip('"').lower()
        if name in ("bash.exe", "sh.exe", "mintty.exe", "sleep.exe"):
            count += 1
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(prog="measure_hooks.py")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    parser.add_argument("--bash", default=None)
    parser.add_argument("--warm", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--only", default=None, help="カンマ区切りの場面の名前")
    parser.add_argument("--plugin-root", default=None, help="測るプラグインの根（既定はこのファイルのあるプラグイン）")
    args = parser.parse_args(argv)
    bash = find_bash(args.bash)
    if bash is None:
        sys.stderr.write("bash が見つかりません\n")
        return 1
    plugin = os.path.realpath(args.plugin_root) if args.plugin_root else PLUGIN
    root = os.path.realpath(tempfile.mkdtemp(prefix="bb-measure-"))
    home = Home(root)
    env = envpolicy.child_env()
    env["HOME"] = to_slash(home.home)
    env["USERPROFILE"] = home.home
    env["CLAUDE_PLUGIN_ROOT"] = to_slash(plugin)
    env["DRIVE_HOME"] = home.home
    # 測る bash のフォルダを PATH の先頭に足す（今の形の行は /bin/bash を起こすので PATH を使わない。PATH で bash を探す前の形の写しを比べるときに、
    # その行の bash を測る bash にそろえる）
    env["PATH"] = os.path.dirname(os.path.abspath(bash)) + os.pathsep + env.get("PATH", "")
    # Git Bash の /tmp を、消えない一時フォルダにする（一時のホームを指させない）
    env["TMP"] = env["TEMP"] = tempfile.gettempdir()
    table = lines(plugin)
    anchor = None
    results = []
    only = set(args.only.split(",")) if args.only else None
    before = msys_processes()
    try:
        if args.warm:
            anchor = subprocess.Popen([bash, "-c", "read -r _"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      env=env, encoding="utf-8", errors="replace")
            time.sleep(1.0)
        for name, line, text, prepare, each, want_rc in scenarios(home):
            if only is not None and name not in only:
                continue
            times = []
            problems = []
            prepare()
            for index in range(WARMUP_RUNS + args.runs):
                if each and index > 0:
                    prepare()
                elapsed, rc, err = run_once(bash, table[line], text, env, home.work)
                if rc != want_rc:
                    problems.append("終了コード %d（期待 %d）: %s" % (rc, want_rc, err.strip()[:160]))
                if index >= WARMUP_RUNS:
                    times.append(elapsed)
            results.append({"name": name, "runs": len(times), "p50_ms": round(percentile(times, 0.5), 1), "p95_ms": round(percentile(times, 0.95), 1),
                            "p99_ms": round(percentile(times, 0.99), 1), "max_ms": round(max(times), 1), "problems": problems[:3]})
    finally:
        if anchor is not None:
            try:
                anchor.stdin.close()
                anchor.wait(timeout=30)
            except (OSError, subprocess.SubprocessError):
                anchor.kill()
        shutil.rmtree(root, ignore_errors=True)
    version = subprocess.run([bash, "-c", 'printf "%s" "$BASH_VERSION"'], env=env, capture_output=True, encoding="utf-8", errors="replace",
                             timeout=60).stdout
    summary = {"os": platform.platform(), "bash": to_slash(bash), "bash_version": version, "runs": args.runs, "warm": bool(args.warm),
               "msys_processes_before": before, "plugin": to_slash(plugin), "results": results}
    if args.json:
        sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
        return 0
    sys.stdout.write("OS: %s / bash: %s（%s）/ 回数: %d / warm: %s / 測る前の MSYS の処理: %s\nプラグイン: %s\n" % (
        summary["os"], summary["bash"], version, args.runs, "あり" if args.warm else "なし", before, summary["plugin"]))
    sys.stdout.write("%-18s %8s %8s %8s %8s\n" % ("場面", "p50 ms", "p95 ms", "p99 ms", "最大 ms"))
    for row in results:
        sys.stdout.write("%-18s %8.1f %8.1f %8.1f %8.1f%s\n" % (row["name"], row["p50_ms"], row["p95_ms"], row["p99_ms"], row["max_ms"],
                                                                ("  " + " / ".join(row["problems"])) if row["problems"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
