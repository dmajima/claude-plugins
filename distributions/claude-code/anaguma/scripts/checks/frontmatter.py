"""スキル・エージェント・コマンドの frontmatter の検査。

yaml は使えないので、先頭の「---」から次の「---」までを「鍵: 値」の 1 行ずつとして自前で読む（入れ子・複数行の値は書式の違反）。
引用符で囲まない値の「: 」・「 #」と、先頭の YAML の印（[ { & * ! | > % @ `）も書式の違反にする（Claude Code は YAML として読むので、
読めない frontmatter のスキル・エージェント・コマンドは読み込まれない）。
- スキル: 鍵は name・description・compatibility・user-invocable・disallowed-tools だけ。name はフォルダ名、user-invocable は false、
  compatibility は要るランタイムと最低版（どのスキルも bb.sh を使う。COMPATIBILITY の名前と版を含み、500 字以内）、
  description は 300 字以内（入口のほかは 150 字以上）。入口は SKIP when と除く 4 つの用途を含む。
  disallowed-tools は入口（orchestrator-audit）と maintain-references だけが決まった集合で持ち、ほかの 6 本は持たない。
  allowed-tools と hooks は置かない
- エージェント: 鍵は name・description・model・tools の 4 つ。name はファイル名、tools は Read・Grep・Glob だけ
- コマンド: 一覧（COMMANDS）にある名前だけ。鍵は description・argument-hint・disable-model-invocation で、description は
  60 字以内。argument-hint はどのコマンドにもコマンドごとに決まった値で置く（audit・retest は README の使い方と同じ引数・値・並びの
  形〔60 字の目安を超える理由は AUDIT_HINT の上の注記〕、引数を取らない check-refs は「（引数なし）」。本文が $ARGUMENTS を渡すので、補完の欄で
  引数の有無が分かるように〔extension-toolkit の ADR-023〕）。disable-model-invocation は 3 つのコマンドすべてに true で置く
  （診断・再確認・点検は利用者がコマンドで起動し、モデルの判断で起動しない）。本文は $ARGUMENTS を、そのコマンドの起動するスキルに渡す
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import distribution
from core import names

ENTRY_SKILL = "orchestrator-audit"
SKILL_KEYS = ("name", "description", "compatibility", "user-invocable", "disallowed-tools")
SKILL_REQUIRED = ("name", "description", "compatibility", "user-invocable")
# compatibility に含める語（bb.sh とフックが要るランタイムと、その最低版。README の「動作要件」と同じ）
COMPATIBILITY = ("Bash 4", "Python 3.9", "Git 2.38", "Node.js 24")
COMPATIBILITY_MAX = 500
DISALLOWED = {
    "orchestrator-audit": ("Edit", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch"),
    "maintain-references": ("Write", "Edit", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch"),
}
DESCRIPTION_MAX = 300
DESCRIPTION_MIN = 150
# 入口の description の要素
ENTRY_PHRASES = ("自社", "承諾", "SKIP when", "承諾のない第三者", "報奨金", "攻撃の自動化", "本番への送信", "未対応")
AGENT_KEYS = ("name", "description", "model", "tools")
AGENT_TOOLS = ("Read", "Grep", "Glob")
COMMAND_KEYS = ("description", "argument-hint", "disable-model-invocation")
COMMAND_REQUIRED = ("description",)
COMMAND_DESCRIPTION_MAX = 60
# コマンド → (起動するスキル, argument-hint〔None は置かない〕, disable-model-invocation: true が要るか)
# audit・retest の argument-hint は、README の「使い方」のスラッシュコマンドの形と同じ引数・同じ値を同じ並びで示す（areas の値と、
# CI の非対話の実行に使う --non-interactive を含む）。extension-toolkit の argument-policy の表示の目安（60 字）を超える（audit 88 字・
# retest 76 字）のは、補完の欄で引数の形と値を読み違えないように全部を示すためで、表示が省かれても、引数はスキルが作業フォルダに書き
# 写した後にスクリプト（bb.sh の args validate）が検証し、未知の引数は止まる。1 つの引数に絞らないのも意図した例外: 対象のパスと診断の
# 種類（retest は対象の指摘）を、質問を出さない非対話（CI）でも渡せるようにするため
AUDIT_HINT = "[target=<対象の絶対パス>] [areas=static,deps,config|scope-only|report-only] [--non-interactive]"
RETEST_HINT = "[target=<対象の絶対パス>] [<指摘 ID>|ids=<ID,...>|report=<報告 ID>] [--non-interactive]"
COMMANDS = {
    "audit": (names.qualified("orchestrator-audit"), AUDIT_HINT, True),
    "retest": (names.qualified("orchestrator-audit"), RETEST_HINT, True),
    "check-refs": (names.qualified("maintain-references"), "（引数なし）", True),
}

_LINE = re.compile(r"([A-Za-z][A-Za-z0-9_-]*):(?:[ \t]+(.*))?")
# 引用符で囲まない値の先頭に来ると、YAML が別の意味に読む印（extension-toolkit の description-guide の 4.1.3）
_YAML_START = tuple("[{&*!|>%@`")


def _yaml_problem(value):
    """引用符で囲まない値が、Claude Code の YAML の読み取りで別の意味に読まれる形（「: 」・「 #」・先頭の印）の説明。無ければ None。
    引用符で囲んだ値は見ない（囲まない「（例: …）」の値は YAML の対応付けの誤りになる）"""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return None
    if ": " in value or value.endswith(":"):
        return "値に「: 」がある（YAML では対応付けの印になる。言い換えるか、値の全体を二重引用符で囲む）"
    if " #" in value:
        return "値に「 #」がある（YAML では注釈の始まりになる。言い換えるか、値の全体を二重引用符で囲む）"
    if value.startswith(_YAML_START):
        return "値の先頭が YAML の印（%s）である（値の全体を二重引用符で囲む）" % value[0]
    return None


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse(text):
    """(fields, end_line, problems)。fields は鍵 → 値（文字列）。frontmatter が無ければ fields は None。
    problems は [(行, 内容)]（書式の違反）"""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---":
        return None, 0, [(1, "先頭に frontmatter（--- の行）が無い")]
    fields = {}
    problems = []
    for index in range(1, len(lines)):
        raw = lines[index].rstrip("\r")
        number = index + 1
        if raw == "---":
            return fields, number, problems
        if not raw.strip():
            continue
        match = _LINE.fullmatch(raw)
        if match is None:
            problems.append((number, "「鍵: 値」の 1 行の形でない（入れ子・複数行の値は使わない）"))
            continue
        key, value = match.group(1), (match.group(2) or "").strip()
        if key in fields:
            problems.append((number, "鍵 %s が重なっている" % key))
        if value in ("|", ">", "|-", ">-") or not value:
            problems.append((number, "鍵 %s の値が 1 行の文字列でない" % key))
        else:
            problem = _yaml_problem(value)
            if problem is not None:
                problems.append((number, "鍵 %s の%s" % (key, problem)))
        fields[key] = _unquote(value)
    return None, 0, [(1, "frontmatter の終わり（--- の行）が無い")]


def body_of(text, end_line):
    return "\n".join(text.split("\n")[end_line:])


def _tools(value):
    return [part.strip() for part in value.split(",") if part.strip()]


def _common(rel, fields, problems, allowed_keys, required):
    found = []
    for key in fields:
        if key not in allowed_keys:
            found.append(distribution.violation(rel, 1, "frontmatter.key", "鍵 %s は置かない（使ってよい鍵: %s）" % (key, "・".join(allowed_keys))))
    for key in required:
        if key not in fields:
            found.append(distribution.violation(rel, 1, "frontmatter.missing", "鍵 %s が無い" % key))
    for line, detail in problems:
        found.append(distribution.violation(rel, line, "frontmatter.syntax", detail))
    return found


def check_skill(rel, text):
    folder = rel.split("/")[1]
    fields, _end, problems = parse(text)
    if fields is None:
        return [distribution.violation(rel, line, "frontmatter.syntax", detail) for line, detail in problems]
    found = _common(rel, fields, problems, SKILL_KEYS, SKILL_REQUIRED)
    if "name" in fields and fields["name"] != folder:
        found.append(distribution.violation(rel, 1, "frontmatter.name", "name がフォルダ名 %s と違う" % folder))
    if "user-invocable" in fields and fields["user-invocable"] != "false":
        found.append(distribution.violation(rel, 1, "frontmatter.invocable", "user-invocable は false にする"))
    compatibility = fields.get("compatibility")
    if compatibility is not None:
        missing = [word for word in COMPATIBILITY if word not in compatibility]
        if missing:
            found.append(distribution.violation(rel, 1, "frontmatter.compatibility", "compatibility に %s が無い" % "・".join(missing)))
        if len(compatibility) > COMPATIBILITY_MAX:
            found.append(distribution.violation(rel, 1, "frontmatter.compatibility",
                                                "compatibility が %d 字で %d 字を超える" % (len(compatibility), COMPATIBILITY_MAX)))
    description = fields.get("description", "")
    if len(description) > DESCRIPTION_MAX:
        found.append(distribution.violation(rel, 1, "frontmatter.description", "description が %d 字で 300 字を超える" % len(description)))
    if folder == ENTRY_SKILL:
        for phrase in ENTRY_PHRASES:
            if phrase not in description:
                found.append(distribution.violation(rel, 1, "frontmatter.entry", "入口の description に「%s」が無い" % phrase))
    elif description and len(description) < DESCRIPTION_MIN:
        found.append(distribution.violation(rel, 1, "frontmatter.description", "description が %d 字で 150 字に満たない" % len(description)))
    expected = DISALLOWED.get(folder)
    actual = fields.get("disallowed-tools")
    if expected is None and actual is not None:
        found.append(distribution.violation(rel, 1, "frontmatter.disallowed", "disallowed-tools は入口と maintain-references だけに付ける"))
    elif expected is not None:
        tools = _tools(actual or "")
        if sorted(tools) != sorted(expected) or len(set(tools)) != len(tools):
            found.append(distribution.violation(rel, 1, "frontmatter.disallowed", "disallowed-tools は %s にする" % ", ".join(expected)))
    return found


def check_agent(rel, text):
    stem = rel.rsplit("/", 1)[-1][: -len(".md")]
    fields, _end, problems = parse(text)
    if fields is None:
        return [distribution.violation(rel, line, "frontmatter.syntax", detail) for line, detail in problems]
    found = _common(rel, fields, problems, AGENT_KEYS, AGENT_KEYS)
    if "name" in fields and fields["name"] != stem:
        found.append(distribution.violation(rel, 1, "frontmatter.name", "name がファイル名 %s と違う" % stem))
    if "tools" in fields:
        tools = _tools(fields["tools"])
        if sorted(tools) != sorted(AGENT_TOOLS) or len(set(tools)) != len(tools):
            found.append(distribution.violation(rel, 1, "frontmatter.tools", "tools は Read, Grep, Glob だけにする"))
    if len(fields.get("description", "")) > DESCRIPTION_MAX:
        found.append(distribution.violation(rel, 1, "frontmatter.description", "description が 300 字を超える"))
    return found


def check_command(rel, text):
    stem = rel.rsplit("/", 1)[-1][: -len(".md")]
    fields, end, problems = parse(text)
    if fields is None:
        return [distribution.violation(rel, line, "frontmatter.syntax", detail) for line, detail in problems]
    spec = COMMANDS.get(stem)
    if spec is None:
        return [distribution.violation(rel, 1, "frontmatter.command", "コマンド %s は一覧に無い（使ってよい名前: %s）" % (stem, "・".join(sorted(COMMANDS))))]
    target, hint, model_off = spec
    found = _common(rel, fields, problems, COMMAND_KEYS, COMMAND_REQUIRED)
    if len(fields.get("description", "")) > COMMAND_DESCRIPTION_MAX:
        found.append(distribution.violation(rel, 1, "frontmatter.description", "コマンドの description は 60 字以内"))
    if hint is None and "argument-hint" in fields:
        found.append(distribution.violation(rel, 1, "frontmatter.hint", "引数を取らないコマンドに argument-hint を置かない"))
    elif hint is not None and fields.get("argument-hint") != hint:
        found.append(distribution.violation(rel, 1, "frontmatter.hint", "argument-hint は %s にする" % hint))
    invocation = fields.get("disable-model-invocation")
    if (invocation is not None and invocation != "true") or (model_off and invocation != "true"):
        found.append(distribution.violation(rel, 1, "frontmatter.invocation",
                                            "disable-model-invocation は true にする（%s には必ず置く。モデルの判断で起動しない）" % stem
                                            if model_off else "disable-model-invocation は置くなら true にする"))
    body = body_of(text, end)
    if target not in body or "$ARGUMENTS" not in body:
        found.append(distribution.violation(rel, end + 1, "frontmatter.body", "本文は $ARGUMENTS を %s に渡すだけにする" % target))
    return found


def check(root=None):
    """skills/*/SKILL.md・agents/*.md・commands/*.md の frontmatter の違反"""
    root = distribution.pin(root)
    problems = []
    for item in distribution.text_entries(root):
        parts = item.rel.split("/")
        if len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md":
            problems.extend(check_skill(item.rel, item.text))
        elif len(parts) == 2 and parts[0] == "agents" and parts[1].endswith(".md"):
            problems.extend(check_agent(item.rel, item.text))
        elif len(parts) == 2 and parts[0] == "commands" and parts[1].endswith(".md"):
            problems.extend(check_command(item.rel, item.text))
    return problems
