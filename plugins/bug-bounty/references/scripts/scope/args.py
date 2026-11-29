# 引数の解釈と検証（08-impl-contracts の 2.3・3.2 の B04、付録 F の F-1、6.2 の 1、LD-82・LD-91）
# - inbox の args.txt（$ARGUMENTS の逐語）を読む。区切りは空白、二重引用符でまとめる、バックスラッシュは文字のまま
#   （シェルの意味を持たない）。未知の引数・重複・併用不可は黙って捨てず ARG_INVALID（3 要素）で止める
# - audit: target=<パス>（または先頭の 1 つのパス）/ areas=static,deps,config / report-only / scope-only / --non-interactive
#   retest: [finding-id] / ids=<ID,...> / report=<報告 ID> / target=<パス> / --non-interactive（retest の先頭の語は指摘 ID で、
#   パスを対象として読まない）
# - 対象の省略: cwd が Git の管理下ならそのルートを対象にし、管理下でなければ need_target を返す。モデルは利用者に対象の
#   パスを入力で聞き（AskUserQuestion にしない）、返事を inbox の target.txt に書いてもう一度呼ぶ
# - retest の対象（LD-82）: target= があればそれ（audit の target= と同じ扱い。相対パスは cwd から。cwd より優先）。指摘 ID・
#   ids=・report= はその対象の中から選び、target= の対象のものでなければ、どちらかを黙って捨てず ARG_INVALID で止める
#   （8 桁が同じ別の対象があっても target= の対象に決まる）。target= が無ければ指摘 ID（登録簿の対象鍵の 8 桁）か報告 ID から
#   引く（ちょうど 1 件のときだけ）。どれも無ければ audit と同じく cwd の Git のルート。cwd から決めた対象に範囲が登録されて
#   いなければ、display に 3 要素（次の手段: target= で対象を指定する）を足して続ける（止めない。範囲の確認は B05・B07 が行う）
# - その実行は args の cwd_scope_missing を真にする。B05・B13 は、止める封筒の次の手段に同じ手段を足し、起動手順の target= に
#   cwd から決めたパスを入れず置き場所の文にする（LD-91。途中の封筒の display は届かないことがある）。共有の文と欄の名前は
#   core/retest_hint.py（preflight は scope.args を読まないため）
# - 結果は state.json の args・target_realpath・target_key に書く（作業フォルダ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unicodedata

import scope as common
from core import BBError, jsonio, output, paths, registry, retest_hint, safe_io, schema
from core import deps as deps_mod
from scope import scope_guard

AREAS = ("static", "deps", "config")
AUDIT_KEYS = ("target", "areas")
RETEST_KEYS = ("ids", "report", "target")
FLAGS = {"audit": ("--non-interactive", "report-only", "scope-only"), "retest": ("--non-interactive",)}
TARGET_REPLY = "target.txt"
MAX_ARGS_LENGTH = 4096
MAX_SHOWN = 40
MAX_IDS = 200
RETEST_NEXT = "retest の有効な引数: [finding-id] / ids=<ID,...> / report=<報告 ID> / target=<絶対パス> / --non-interactive"
# cwd から決めた対象の出どころ（retest で範囲が未登録なら 3 要素を足す。LD-82）
CWD_SOURCES = ("cwd_git_root", "cwd_repo_root")
# 3 要素の形は F-5 の 3 行（何が起きたか・影響・次の手段）に合わせる。止めないので理由コードは作らない（一覧は閉じている。AC-24）。
# 次の手段（retest_hint.UNREGISTERED_NEXT）と、B04 が args に残す欄の名前（retest_hint.CWD_SCOPE_MISSING）は core/retest_hint.py
UNREGISTERED_WHAT = "作業ディレクトリから決めた対象（%s）に、登録された範囲がありません"
UNREGISTERED_IMPACT = "この対象のままでは範囲の確認で止まり、指摘を確かめません"

PROBLEM_TEXT = {
    "encoding": "引数を UTF-8 として読めません",
    "control": "引数に使えない文字があります",
    "too_long": "引数が長すぎます",
    "unclosed_quote": "二重引用符が閉じていません",
    "unknown": "未知の引数です: %s",
    "duplicate": "同じ引数が 2 回あります: %s",
    "conflict": "併用できない引数です: %s",
    "empty_value": "値が空です: %s",
    "areas_invalid": "areas= に書けるのは static・deps・config だけです（重複なし）",
    "positional_extra": "対象は 1 つだけ指定できます",
    "target_chars": "対象のパスに使えない文字があります（\" と制御文字を含むパスは扱いません）",
    "target_missing": "対象のフォルダが見つかりません",
    "target_not_dir": "対象にはフォルダを指定してください",
    "target_reply_unexpected": "対象のパスの入力を求めていません",
    "target_reply_lines": "対象のパスは 1 行で書いてください",
    "finding_id_form": "指摘 ID の形が違います（BB-xxxxxxxx-nnnn）",
    "finding_not_found": "指摘 ID に当たる対象が登録簿にありません",
    "finding_ambiguous": "指摘 ID に当たる対象が複数あります: %s",
    "finding_other_target": "指摘 ID が target= の対象のものではありません: %s",
    "ids_mixed_targets": "ids= の指摘が複数の対象にまたがっています",
    "ids_too_many": "ids= の指摘が多すぎます（%d 件まで）" % MAX_IDS,
    "report_form": "報告 ID の形が違います",
    "report_not_found": "報告 ID に当たる対象が見つかりません",
    "report_ambiguous": "報告 ID に当たる対象が複数あります",
    "report_other_target": "報告 ID の報告が target= の対象にありません",
    # 12-desktop-cowork-design の 3.4.2 の 4（作業フォルダ W の基点の実行だけ。core/paths.work_target_problem の鍵）
    "target_is_work": "対象には作業フォルダ（W）そのものではなく、その中のフォルダを指定してください",
    "target_outside_work": "Cowork では、対象は作業フォルダ（W）の中に置いてください",
    "target_not_direct": "Cowork では、対象は作業フォルダ（W）の直下に置いてください（W の中の深い所のフォルダは対象にできません）",
}


class ArgProblem(ValueError):
    def __init__(self, problem, detail=None):
        ValueError.__init__(self, problem)
        self.problem = problem
        self.detail = detail

    def text(self):
        template = PROBLEM_TEXT.get(self.problem, self.problem)
        if "%s" in template:
            return template % _shown(self.detail or "")
        return template


def _shown(text):
    text = str(text)
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN] + "…"


def _bad_char(ch):
    code = ord(ch)
    if ch in "\t\n\r":
        return False
    return code < 0x20 or 0x7F <= code <= 0x9F or unicodedata.category(ch) in ("Cf", "Zl", "Zp")


def split_args(text):
    """語に分ける。区切りは空白、二重引用符の中は空白を含めて 1 語（引用符は取り除く）、バックスラッシュは文字のまま"""
    if len(text) > MAX_ARGS_LENGTH:
        raise ArgProblem("too_long")
    if any(_bad_char(ch) for ch in text):
        raise ArgProblem("control")
    tokens = []
    current = []
    started = False
    quoted = False
    for ch in text:
        if quoted:
            if ch == '"':
                quoted = False
            else:
                current.append(ch)
            continue
        if ch == '"':
            quoted = True
            started = True
            continue
        if ch.isspace():
            if started:
                tokens.append("".join(current))
                current = []
                started = False
            continue
        current.append(ch)
        started = True
    if quoted:
        raise ArgProblem("unclosed_quote")
    if started:
        tokens.append("".join(current))
    return tokens


def _set_once(values, key, value):
    if key in values:
        raise ArgProblem("duplicate", key)
    values[key] = value


def parse_tokens(tokens, mode):
    """語の並びを解釈して正規化した引数の辞書にする（対象のパスの実在はまだ見ない）"""
    flags = FLAGS[mode]
    keys = AUDIT_KEYS if mode == "audit" else RETEST_KEYS
    seen_flags = set()
    values = {}
    positional = []
    for token in tokens:
        if token in flags:
            if token in seen_flags:
                raise ArgProblem("duplicate", token)
            seen_flags.add(token)
            continue
        if "=" in token and not token.startswith(("/", "\\")) and (mode == "retest" or token.split("=", 1)[0] in keys):
            key, value = token.split("=", 1)
            if key not in keys:
                raise ArgProblem("unknown", key + "=")
            if value == "":
                raise ArgProblem("empty_value", key + "=")
            _set_once(values, key, value)
            continue
        if token.startswith("-"):
            raise ArgProblem("unknown", token)
        if "=" in token and mode == "audit" and token.split("=", 1)[0].isidentifier():
            raise ArgProblem("unknown", token.split("=", 1)[0] + "=")
        positional.append(token)
    if len(positional) > 1:
        raise ArgProblem("positional_extra")
    result = {"mode": mode, "non_interactive": "--non-interactive" in seen_flags}
    if mode == "audit":
        if positional and "target" in values:
            raise ArgProblem("conflict", "target= と対象のパス")
        report_only = "report-only" in seen_flags
        scope_only = "scope-only" in seen_flags
        if report_only and scope_only:
            raise ArgProblem("conflict", "report-only と scope-only")
        if "areas" in values and (report_only or scope_only):
            raise ArgProblem("conflict", "areas= と " + ("report-only" if report_only else "scope-only"))
        areas = list(AREAS)
        if "areas" in values:
            items = values["areas"].split(",")
            if any(item not in AREAS for item in items) or len(set(items)) != len(items):
                raise ArgProblem("areas_invalid")
            areas = [area for area in AREAS if area in items]
        result.update(
            {
                "target_arg": values.get("target", positional[0] if positional else None),
                "areas": [] if (report_only or scope_only) else areas,
                "report_only": report_only,
                "scope_only": scope_only,
                "finding_ids": [],
                "report_id": None,
            }
        )
        return result
    ids = []
    if positional:
        if "ids" in values:
            raise ArgProblem("conflict", "指摘 ID と ids=")
        ids = [positional[0]]
    elif "ids" in values:
        ids = values["ids"].split(",")
    if ids and "report" in values:
        raise ArgProblem("conflict", "指摘 ID と report=")
    if len(ids) > MAX_IDS:
        raise ArgProblem("ids_too_many")
    for item in ids:
        if not schema.matches(schema.FINDING_ID, item):
            raise ArgProblem("finding_id_form")
    if len(set(ids)) != len(ids):
        raise ArgProblem("duplicate", "ids=")
    report_id = values.get("report")
    if report_id is not None and not schema.is_run_id(report_id):
        raise ArgProblem("report_form")
    result.update(
        {
            "target_arg": values.get("target"),
            "areas": list(AREAS),
            "report_only": False,
            "scope_only": False,
            "finding_ids": ids,
            "report_id": report_id,
        }
    )
    return result


# ---- 対象の決定 ----


def resolve_path(text, cwd):
    """利用者が書いた対象のパスを実体パスにする（相対は cwd から。" と制御文字を含むパスは扱わない）"""
    if text is None or text == "" or '"' in text or any(_bad_char(ch) or ch in "\t\n\r" for ch in text):
        raise ArgProblem("target_chars")
    path = text if os.path.isabs(text) else os.path.join(cwd, text)
    real = safe_io.realpath(path)
    if not safe_io.exists(real):
        raise ArgProblem("target_missing")
    if not safe_io.is_dir_nofollow(real):
        raise ArgProblem("target_not_dir")
    # 実体パスにも " と（区切りを / にした後の）\ を残さない（5.1。JSON と表示のパスの約束）
    if '"' in real or "\\" in safe_io.to_slash(real):
        raise ArgProblem("target_chars")
    return real


def cwd_root(deps, cwd):
    """cwd の Git の作業ツリーの最上位（無ければ None）。git が使えないときは .git を lstat で探す"""
    from tree import git_ro

    try:
        kind, root = git_ro.worktree_root(os.path.abspath(cwd), deps=deps)
    except (ValueError, BBError):
        kind, root = git_ro.EXEC_ERROR, None
    if kind == git_ro.OK and root:
        return root, "cwd_git_root"
    if kind == git_ro.NOT_REPOSITORY:
        return None, None
    found, _why = paths.find_repo_root(cwd)
    if found is not None:
        return safe_io.realpath(found), "cwd_repo_root"
    return None, None


def _target_of_findings(deps, ids):
    keys = []
    entry = None
    for finding_id in ids:
        try:
            found = registry.find_by_finding_id(deps, finding_id)
        except registry.LookupFailed as exc:
            if exc.candidates:
                raise ArgProblem("finding_ambiguous", "・".join(exc.candidates))
            raise ArgProblem("finding_not_found")
        if found["target_key"] not in keys:
            keys.append(found["target_key"])
            entry = found
    if len(keys) != 1:
        raise ArgProblem("ids_mixed_targets")
    return entry


def _target_of_report(deps, report_id):
    matches = []
    for key in registry.list_target_keys(deps):
        try:
            entry = registry.load(deps, key)
        except BBError:
            continue
        if entry and safe_io.is_dir_nofollow(os.path.join(entry["target_dir"], "reports", report_id)):
            matches.append(entry)
    if not matches:
        raise ArgProblem("report_not_found")
    if len(matches) > 1:
        raise ArgProblem("report_ambiguous")
    return matches[0]


def _findings_in_target(deps, ids, key):
    """retest で target= と指摘 ID を併せたとき（LD-82）: どの ID の 8 桁も target= の対象鍵の先頭と同じで、その対象が登録簿に
    あること。8 桁が同じ別の対象が登録簿にあっても、target= の対象に決まる"""
    for finding_id in ids:
        if not key.startswith(finding_id.split("-")[1]):
            raise ArgProblem("finding_other_target", finding_id)
    if registry.load(deps, key) is None:
        raise ArgProblem("finding_not_found")


def _report_in_target(deps, report_id, key):
    """retest で target= と report= を併せたとき（LD-82）: その報告のフォルダが target= の対象のフォルダの reports/ にあること
    （同じ報告 ID が別の対象にあっても、target= の対象に決まる）"""
    entry = registry.load(deps, key)
    if entry is None or not safe_io.is_dir_nofollow(os.path.join(entry["target_dir"], "reports", report_id)):
        raise ArgProblem("report_other_target")


def decide_target(deps, parsed, cwd):
    """(実体パスか None, 出どころ)。None は need_target。target= は audit・retest とも cwd より優先する。retest で target= と
    指摘 ID・report= を併せたときは、target= が対象を決め、指摘 ID・report= はその対象の中から選ぶ（LD-82）"""
    if parsed["target_arg"] is not None:
        target = resolve_path(parsed["target_arg"], cwd)
        if parsed["mode"] == "retest" and parsed["finding_ids"]:
            _findings_in_target(deps, parsed["finding_ids"], paths.target_key(target))
        elif parsed["mode"] == "retest" and parsed["report_id"]:
            _report_in_target(deps, parsed["report_id"], paths.target_key(target))
        return target, "arg"
    if parsed["mode"] == "retest" and parsed["finding_ids"]:
        entry = _target_of_findings(deps, parsed["finding_ids"])
        return resolve_path(entry["target_realpath"], cwd), "finding_id"
    if parsed["mode"] == "retest" and parsed["report_id"]:
        entry = _target_of_report(deps, parsed["report_id"])
        return resolve_path(entry["target_realpath"], cwd), "report"
    return cwd_root(deps, cwd)


def cwd_scope_missing(deps, args, target):
    """retest で target=・指摘 ID・report= が無く、cwd から決めた対象に範囲が登録されていないか（LD-82）。
    範囲の登録は登録簿の scope.json の記録で見る。登録簿を読めないときは偽（範囲の確認は B05・B07 が行う）"""
    if args["mode"] != "retest" or args["target_source"] not in CWD_SOURCES or target is None:
        return False
    try:
        entry = registry.load(deps, paths.target_key(target))
    except BBError:
        return False
    return entry is None or scope_guard.SCOPE_REL not in entry["files"]


def unregistered_lines(target):
    """B04 の display に足す 3 要素（LD-82）"""
    return [
        "何が起きたか: " + UNREGISTERED_WHAT % safe_io.to_slash(target),
        "影響: " + UNREGISTERED_IMPACT,
        "次の手段: " + retest_hint.UNREGISTERED_NEXT,
    ]


def _store(deps, run_id, state, args, target):
    state["args"] = args
    if target is not None:
        state["target_realpath"] = safe_io.to_slash(target)
        state["target_key"] = paths.target_key(target)
    else:
        state["target_realpath"] = None
        state["target_key"] = None
    common.save_state(deps, run_id, state)


def _invalid(run_id, mode, problem, data=None):
    display = ["引数の誤り: " + problem.text()]
    return common.stop_envelope(
        "args validate", run_id, "ARG_INVALID", display=display, next_extra=RETEST_NEXT if mode == "retest" else None, data=data or {"problem": problem.problem}
    )


def _success(deps, run_id, args, target):
    entry = common.entry_spelling(deps, run_id)
    data = {"args": args, "need_target": args["need_target"], "target": args["target"], "target_key": paths.target_key(target) if target else None}
    if args["need_target"]:
        path = safe_io.to_slash(common.inbox_path(deps, run_id, TARGET_REPLY))
        display = ["対象のフォルダが決まりません。診断する対象のフォルダの絶対パスを、1 行で入力してもらってください（選択肢の質問にはしません）"]
        data["inbox"] = path
        next_steps = [output.write_next(path), output.bash_next(entry, "args validate --run %s --inbox %s" % (run_id, TARGET_REPLY))]
        return output.envelope("args validate", run_id, 0, display=display, next_=next_steps, data=data)
    labels = {"arg": "引数", "cwd_git_root": "作業ディレクトリの Git のルート", "cwd_repo_root": "作業ディレクトリのリポジトリのルート",
              "finding_id": "指摘 ID", "report": "報告 ID", "input": "入力"}
    display = ["対象: %s（%s）" % (args["target"], labels.get(args["target_source"], args["target_source"]))]
    if args.get(retest_hint.CWD_SCOPE_MISSING) is True:
        display += unregistered_lines(target)
    next_steps = [output.bash_next(entry, "preflight run --run " + run_id)]
    return output.envelope("args validate", run_id, 0, display=display, next_=next_steps, data=data)


def validate(deps, run_id, inbox_name, cwd=None):
    cwd = cwd or os.getcwd()
    state = common.load_state(deps, run_id)
    mode = state.get("mode")
    if mode not in ("audit", "retest"):
        raise common.UsageError("args validate は audit と retest だけで使います")
    raw = common.read_inbox_bytes(deps, run_id, inbox_name)
    previous = state.get("args") if isinstance(state.get("args"), dict) else None
    if inbox_name == TARGET_REPLY:
        if not previous or previous.get("need_target") is not True:
            return _invalid(run_id, mode, ArgProblem("target_reply_unexpected"))
        text = common.decode_text(raw)
        if text is None:
            return _invalid(run_id, mode, ArgProblem("encoding"))
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) != 1:
            return _invalid(run_id, mode, ArgProblem("target_reply_lines"))
        reply = lines[0]
        if len(reply) >= 2 and reply[0] == reply[-1] == '"':
            reply = reply[1:-1]
        try:
            target = resolve_path(reply, cwd)
        except ArgProblem as problem:
            return _invalid(run_id, mode, problem)
        args = dict(previous)
        args.update(
            {
                "target": safe_io.to_slash(target),
                "target_source": "input",
                "need_target": False,
                retest_hint.CWD_SCOPE_MISSING: False,
                "at": common.now_iso(deps),
            }
        )
        problem = paths.work_target_problem(deps, state, target)
        if problem:
            return _invalid(run_id, mode, ArgProblem(problem))
        _store(deps, run_id, state, args, target)
        return _success(deps, run_id, args, target)
    text = common.decode_text(raw)
    if text is None:
        return _invalid(run_id, mode, ArgProblem("encoding"))
    try:
        parsed = parse_tokens(split_args(text), mode)
        target, source = decide_target(deps, parsed, cwd)
    except ArgProblem as problem:
        return _invalid(run_id, mode, problem)
    args = dict(parsed)
    del args["target_arg"]
    args.update(
        {
            "target": safe_io.to_slash(target) if target else None,
            "target_source": source,
            "need_target": target is None,
            "raw_sha256": jsonio.sha256_hex(raw),
            "at": common.now_iso(deps),
        }
    )
    args[retest_hint.CWD_SCOPE_MISSING] = cwd_scope_missing(deps, args, target)
    problem = paths.work_target_problem(deps, state, target) if target is not None else None
    if problem:
        return _invalid(run_id, mode, ArgProblem(problem))
    _store(deps, run_id, state, args, target)
    return _success(deps, run_id, args, target)


def main(argv, deps=None):
    """B04 `args validate --run <R> --inbox <I>`"""
    deps = deps_mod.ensure(deps)
    values = common.parse_argv(argv, ["args", "validate"], [("--run", schema.RUN_ID), ("--inbox", schema.INBOX_NAME)])
    return output.emit(validate(deps, values["--run"], values["--inbox"]))
