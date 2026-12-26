"""Prepare or render a local meeting in an existing shared task."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import os
import re
import runpy
import subprocess
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "skills"
# 進捗の「独立査読　必須」の記録。「決定・制約」の行に書いたものも、単独の行も数える。
REVIEW_REQUIRED = re.compile(r"^[ \t]*- (?:決定・制約[ \t\u3000].*)?独立査読[ \t\u3000]*必須", re.M)
# 索引にあると、作業領域の中のファイルになり得る名前。綴り（大文字と小文字）の違う名前と、Windows の短い名前（AGENT~1 など）も、
# 同じディレクトリに取り出される。.agent そのものが索引にあれば、サブモジュールかリンクである。
IN_AREA = re.compile(rb"\.agent\Z|(?:\.agent|ag[^/]*~\d+)/(?:\.local|lo[^/]*~\d+)(?:/|\Z)", re.I)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def git_environment():
    """git に渡す環境。GIT_ の変数を外し、信頼するリポジトリの指定（safe.directory）だけを残す。

    隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、所有者の違うリポジトリを、GIT_CONFIG_COUNT の組で使えるようにする。
    部分的な複製に足りないものを、案件の設定が決める取得先（命令のこともある）へ取りに行かせない。誤りの行を見分けるので、文面は訳させない。
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    count = os.environ.get("GIT_CONFIG_COUNT", "")
    pairs = [(os.environ.get(f"GIT_CONFIG_KEY_{i}", ""), os.environ.get(f"GIT_CONFIG_VALUE_{i}"))
             for i in range(int(count) if re.fullmatch(r"[0-9]{1,3}", count) else 0)]
    trusted = [value for key, value in pairs if key.lower() == "safe.directory" and value is not None]
    for i, value in enumerate(trusted):
        env.update({"GIT_CONFIG_COUNT": str(len(trusted)), f"GIT_CONFIG_KEY_{i}": "safe.directory", f"GIT_CONFIG_VALUE_{i}": value})
    env.update(GIT_ALLOW_PROTOCOL="none", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return env


def check_git_boundary(root, task=None, files=()):
    """対象の作業ツリー自身の索引を見る。呼び出し元の GIT_ の環境変数には従わない。

    作業領域に追跡済みのファイルがあれば止まる。作業フォルダ task と、その中で使う files が、全て除外の設定に入っているかは、
    止めずに真偽で返す（尋ねるのは、呼び出した手順の側）。使うファイルだけを除外した案件と、フォルダの中の一部だけ除外を
    取り消した案件があるので、両方を確かめる。task が無いときと、Git の外では、None を返す。
    """
    for base in (root, *root.parents):
        try:
            (base / ".git").lstat()
        except FileNotFoundError:
            continue
        require(base == root, "Expected Git root")
        break
    else:
        return None  # 明示された、Git の外のプロジェクト。

    env = git_environment()
    # 開いたリポジトリに置かれた git を動かさない。Windows は、作業ディレクトリの実行ファイルを PATH より先に探す。PATH に「.」が
    # あれば、どの OS でも作業ディレクトリから探すので、作業ディレクトリもこのプラグインの場所にする。
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    os.chdir(SKILLS.parent)

    def git(*args, accepted=(0,)):
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "-c", "core.fsmonitor=false", *args], env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
        )
        # 読めないものがあると、一覧から落とし、誤りを書いたまま 0 で終わることがある。
        failed = re.search(rb"^(?:error|fatal|BUG): ", result.stderr, re.M)
        require(result.returncode in accepted and not failed, "Git failed")
        return result.stdout

    top = git("rev-parse", "--show-toplevel").rstrip(b"\r\n").decode("utf-8")
    require(root.samefile(top), "Expected Git root")
    listed = git("ls-files", "-z", "--", ":(icase).agent", ":(icase)ag*~*").split(b"\0")
    require(not any(IN_AREA.match(name) for name in listed), "Tracked workspace files")
    if task is None:
        return None
    names = [task.relative_to(root).as_posix() + "/", *(path.relative_to(root).as_posix() for path in files)]
    # 除外されているものだけが、1 行に 1 つ返る。1 つも無ければ、終了コードが 1 になる。
    return git("check-ignore", "--no-index", "--", *names, accepted=(0, 1)).count(b"\n") == len(names)


def child(root, name):
    require(re.fullmatch(r'[^/\\:*?"<>|\x00-\x1f]+', name) and not name.endswith((" ", "."))
            and not re.match(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name, re.I), "Unsafe path")
    path = root / name
    require(not path.is_symlink() and path.resolve() == path, "Linked path")
    return path


def read_bytes(path):
    require(path.is_file() and path.stat().st_nlink == 1, "Missing or linked input")
    return path.read_bytes()


def decode_text(raw):
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    require(text.strip() and "\x00" not in text, "Invalid text input")
    return text


def read(path):
    return decode_text(read_bytes(path))


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare(task, workspace, source):
    parts = source.split("/")
    require(len(parts) == 2 and parts[0] == "inputs", "Expected inputs/<filename>")
    path = child(child(task, "inputs"), parts[1])
    ext = path.suffix.lower()
    require(ext in {".vtt", ".srt", ".txt"}, "Expected VTT, SRT or TXT")
    code = runpy.run_path(str(SKILLS / "transcript-converter/scripts/convert/convert_transcript.py"))
    try:
        fmt, segments = code["parse_transcript"](read(path), ext)
    except code["TeamsTimeError"] as exc:
        sys.exit(f"ERROR: {exc}")
    require(segments and all(s["text"].strip() and 0 <= s["startTime"] <= s["endTime"]
                             for s in segments), "Invalid or empty transcript")
    transcript = code["build_transcript_txt"](segments)
    metadata = code["build_metadata"](segments, fmt, path.stem)
    metadata["transcriptSHA256"] = digest(transcript)
    return {
        child(workspace, "transcript.txt"): transcript,
        child(workspace, "metadata.json"): json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
    }


def render(task, workspace, require_review=False):
    transcript = read_bytes(child(workspace, "transcript.txt"))
    decode_text(transcript)
    metadata = json.loads(read(child(workspace, "metadata.json")))
    transcript_hash = hashlib.sha256(transcript).hexdigest()
    require(metadata.get("transcriptSHA256") == transcript_hash, "Changed transcript")
    # Bind the review to the exact bytes that will be rendered, including any BOM or CRLF.
    raw = read_bytes(child(workspace, "minutes.json"))
    minutes = json.loads(raw.decode("utf-8-sig"))
    require(minutes["version"] == "2.0" and minutes["metadata"]["title"].strip(), "Invalid minutes")
    require(minutes["metadata"].get("transcriptSHA256") == transcript_hash, "Unrelated minutes")
    log = read(child(workspace, "verification-log.md"))
    minutes_hash = hashlib.sha256(raw).hexdigest()
    header = (f"# 突合検証ログ\n\n- transcriptSHA256 {transcript_hash}\n"
              f"- minutesSHA256 {minutes_hash}\n")
    require(log.startswith(header) and log[len(header):].strip(), "Missing or stale review")
    result = child(workspace, "review-result.json")
    if require_review or result.exists():
        require(result.is_file(), "Independent review required")
        review = json.loads(read(result))
        expected = {"transcriptSHA256": transcript_hash, "minutesSHA256": minutes_hash}
        require(isinstance(review, dict) and review.get("inputHashes") == expected
                and not log[len(header):].startswith("- responseSHA256 "), "Unrelated independent review")
        require(review.get("corrections") == [] and review.get("additions") == [],
                "Incomplete or unresolved independent review")
    minutes["metadata"].setdefault("location", "不明")
    agendas = minutes["agendas"]
    require(isinstance(agendas, list) and agendas and isinstance(minutes["actionItems"], list),
            "Expected agendas and actionItems")
    for agenda in agendas:
        require(agenda["title"].strip(), "Missing agenda title")
        for key in ("specifications", "discussions", "concerns", "conclusions"):
            items = agenda.get(key, [])
            require(isinstance(items, list) and all(isinstance(i, str) for i in items),
                    "Expected agenda lists")
    renderer = runpy.run_path(str(SKILLS / "md-renderer/scripts/output/generate_md.py"))
    return {child(task, "minutes.md"): renderer["render"](minutes)}


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("stage", choices=["prepare", "render"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--input")
    parser.add_argument("--require-review", action="store_true", help="Require a matching clean independent review for render")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    require((args.stage == "prepare") == (args.input is not None), "Use --input only with prepare")
    require(not args.require_review or args.stage == "render", "Use --require-review only with render")
    require(re.fullmatch(r"[0-9]{8}_(?!00)[0-9]{2}_[^\W_][\w.-]{0,79}", args.task) and not args.task.endswith("."), "Invalid task ID")
    root = args.root.absolute()
    require(root.resolve(strict=True) == root, "Invalid root")
    check_git_boundary(root)
    task = root
    for name in (".agent", ".local", "work", args.task):
        task = child(task, name)
    progress = child(task, "progress.md")
    snapshot = read(progress)
    required = args.require_review or bool(REVIEW_REQUIRED.search(snapshot))
    workspace = child(task, "workspace")
    outputs = (prepare(task, workspace, args.input) if args.stage == "prepare"
               else render(task, workspace, required))
    for path in outputs:
        require(not path.exists(), "Output already exists")
    sources = ([task / args.input] if args.stage == "prepare" else
               [workspace / name for name in ("transcript.txt", "metadata.json", "minutes.json", "verification-log.md")])
    ignored = check_git_boundary(root, task, [progress, *sources, *outputs])
    if args.apply:
        require(read(progress) == snapshot, "Progress changed")
        workspace.mkdir(exist_ok=True)
        for path, text in outputs.items():
            with open(path, "x", encoding="utf-8", newline="\n") as file:
                file.write(text)
    print(json.dumps({"preview": not args.apply, "task": args.task,
                      "outputs": [p.relative_to(task).as_posix() for p in outputs], "ignored": ignored},
                     ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, OverflowError,
            subprocess.SubprocessError):
        sys.exit("Check Git workspace, task, progress, inputs, schema, transcript hash, verification log and output conflicts.")
