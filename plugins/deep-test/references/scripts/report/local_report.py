"""Validate a task's reviewed UTF-8 evidence and render one local report."""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True

import argparse
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import re
import stat

import yaml

skills = Path(__file__).resolve().parents[3] / "skills"
sys.path.insert(0, str(skills / "test-report/references/scripts/report"))
sys.path.insert(0, str(skills / "orchestrator-test/references/scripts/results"))
import results_manager as manager
from generate_markdown import build_markdown
from report_model import build_model, mask_secrets_in_text


class Refused(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Refused(message)


def inside(parent, relative, *, directory=False):
    path = parent
    for part in relative.split("/"):
        require(part and not re.search(r'[\\:*?"<>|\x00-\x1f]|[. ]$', part)
                and not re.match(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", part, re.I), "Invalid task path")
        path = path / part
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode)
                and not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                and path.resolve(strict=True) == path, "Links are not allowed")
    if directory:
        require(stat.S_ISDIR(info.st_mode), "Expected directory")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0, "Invalid input file")
    return path


def reviewed(path):
    text = path.read_text(encoding="utf-8")
    require(text.strip() and "\0" not in text, "Expected non-empty UTF-8 text")
    require(not mask_secrets_in_text(text)[1], "Review masking before reporting")
    return text


def invoke(function, args):
    # The existing CLI functions return JSON on stdout. Never replay raw input diagnostics.
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        function(args)
    return json.loads(output.getvalue())


def validate(directory):
    cases_path = inside(directory, "test-cases.yaml")
    results_path = inside(directory, "test-results.yaml")
    # The legacy loader normalizes malformed destructive flags to False.
    for case in yaml.safe_load(reviewed(cases_path))["cases"]:
        require(type(case.get("destructive", False)) is bool, "Expected a boolean destructive flag")
    reviewed(results_path)
    try:
        cases = manager.load_cases(str(cases_path))
        data = manager.load_results(str(results_path))
    except SystemExit as error:
        # The CLI loaders' raw diagnostics are intentionally suppressed by main().
        raise Refused("Review required inputs, encoding and YAML schema") from error
    require(cases["meta"].get("target") and cases["meta"]["target"] == data["meta"].get("target"),
            "Mismatched targets")
    ids = {case["id"] for case in cases["cases"]}
    for case in cases["cases"]:
        match = manager.CASE_ID_PATTERN.fullmatch(case["id"])
        require(match and manager.ID_PREFIX_TO_LEVEL[match[1]] == case.get("level"), "Invalid case ID or level")
        require(type(case["revision"]) is int and case["revision"] > 0 and case["title"]
                and case["review_status"] in {"draft", "approved"}
                and case["priority"] in {"low", "medium", "high"}, "Invalid case metadata")
    runs = {run["run_id"]: run for run in data["runs"]}
    require(runs and len(runs) == len(data["runs"]) and data["results"], "Missing or duplicate runs")
    for rid, run in runs.items():
        require(re.fullmatch(r"R\d{8}-\d{6}", rid) and run["status"] == "completed"
                and run["executed_at"] and run["finished_at"] and run["environment"]
                and run["mode"] in manager.MODES and run["scope"]
                and len(run["scope"]) == len(set(run["scope"])) and set(run["scope"]) <= ids,
                "Incomplete or invalid run")
    for result in data["results"]:
        errors, _ = manager.validate_record_payload(result, runs[result["run_id"]], [])
        require(not errors, "Invalid result or defect")
        for item in (result, result.get("defect") or {}):
            for ref in item.get("evidence") or []:
                require(ref.startswith("evidence/") and ref == ref.strip(), "Expected evidence/ path")
                evidence = inside(directory, ref)
                require(evidence.suffix.lower() in {".log", ".txt", ".md", ".json", ".csv"},
                        "Evidence needs separate review")
                reviewed(evidence)
    # Include passes until their recorded revision has been compared with the current case.
    args = argparse.Namespace(base=str(directory.parent), target=directory.name, run_id=None, mode="full", ids=None)
    checks = invoke(manager.cmd_validate, args)
    require(checks["ok"] and not checks["warnings"], "Review validation warnings")
    selection = invoke(manager.cmd_select, args)
    model = build_model(cases, data)
    model["results_path"] = "inputs/" + directory.name + "/test-results.yaml"
    return model, selection


def main():
    cli = argparse.ArgumentParser(allow_abbrev=False)
    cli.add_argument("--root", required=True, type=Path)
    cli.add_argument("--task", required=True)
    cli.add_argument("--target")
    cli.add_argument("--apply", action="store_true")
    args = cli.parse_args()
    require(re.fullmatch(r"[0-9]{8}_(?!00)[0-9]{2}_[^\W_][\w.-]{0,79}", args.task)
            and not args.task.endswith("."), "Invalid task ID")
    root = args.root.absolute()
    require(root.resolve(strict=True) == root, "Invalid root")
    task = inside(root, ".agent/.local/work/" + args.task, directory=True)
    progress = inside(task, "progress.md")
    require(progress.read_text(encoding="utf-8").strip(), "Empty progress")
    inputs = inside(task, "inputs", directory=True)
    target = args.target
    if target is None:
        names = [p.name for p in inputs.iterdir() if manager.SLUG_PATTERN.fullmatch(p.name)]
        require(len(names) == 1, "Specify --target")
        target = names[0]
    require(manager.SLUG_PATTERN.fullmatch(target), "Invalid target")
    directory = inside(inputs, target, directory=True)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        model, selection = validate(directory)
        today = date.today()
        content = build_markdown(model, today.isoformat()).replace("\u00a7", "セクション")
    retest, review = [], []
    for cid in selection["draft_cases"] + selection["cases"]:
        detail = selection["details"][cid]
        changed = detail["latest_case_revision"] not in (None, detail["revision"])
        if detail["latest_status"] == "pass" and not changed:
            continue
        needs_review = changed or detail["destructive"] or detail["review_status"] != "approved"
        (review if needs_review else retest).append(cid)
    content += ("\n## 次のテスト候補\n\n"
                "総合判定の対象は記録済みの実績です。未実行のケースは合格に含めません。"
                "合格後に改訂したケースは現行版の確認が必要です。\n\n"
                "- 再テスト・未実行　" + ("、".join(retest) or "なし") + "\n"
                "- 事前確認が必要なケース　" + ("、".join(review) or "なし") + "\n\n"
                "候補の抽出のみ。実行、承認、外部への送信は行っていません。\n")
    require(not mask_secrets_in_text(content)[1], "Review report masking")
    report = task / f"test-report_{target}_{today:%Y%m%d}.md"
    if args.apply:
        with report.open("x", encoding="utf-8", newline="\n") as f:
            f.write(content)
    print(json.dumps({"preview": not args.apply, "report": report.name, "verdict": model["verdict"],
                      "total": model["total"], "retest": retest, "review": review}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Refused as error:
        sys.exit(str(error))
    except FileExistsError:
        sys.exit("Report already exists")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError):
        sys.exit("Review required inputs, encoding and YAML schema")
