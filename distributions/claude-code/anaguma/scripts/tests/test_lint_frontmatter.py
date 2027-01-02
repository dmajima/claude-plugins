"""frontmatter の lint の試験（AC-02 (i)(ii)・08-impl-contracts の 8.5・LD-28・LD-36。checks/frontmatter.py の check）。

表の行: スキル（name がフォルダ名・compatibility に要るランタイムと最低版がある・user-invocable は false・description は 300 字以内で入口のほかは 150 字以上・入口は SKIP when と
除く用途を含む・disallowed-tools は入口と maintain-references だけが決まった集合で持つ・allowed-tools と hooks を置かない）、
エージェント（鍵は 4 つ・tools は Read, Grep, Glob だけ）、コマンド（一覧の名前だけ・description は 60 字以内・argument-hint は
コマンドごとに決まった値で置く〔audit・retest は主な引数の形、引数を取らない check-refs は「（引数なし）」〕・disable-model-invocation は
3 つのコマンドすべてに true で置く〔x20 の M7〕・本文は $ARGUMENTS をそのコマンドのスキルに渡す）の形。
HintFollowsReadme: audit・retest の argument-hint が README の使い方のスラッシュコマンドの行と同じ引数・同じ値を同じ並びで持ち、
--non-interactive を含む（前の 2 つの形は並びか値が違い、この試験で落ちる）。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import frontmatter  # noqa: E402
from core import names  # noqa: E402

LONG = "内部スキルの説明。" * 18  # 162 字
ENTRY = "自社 承諾 SKIP when 承諾のない第三者の調査・報奨金の報告書作成・攻撃の自動化・本番への送信（本版は未対応）。" + "説明" * 20
ORCH = "Edit, MultiEdit, NotebookEdit, WebFetch, WebSearch"
MAINT = "Write, Edit, MultiEdit, NotebookEdit, WebFetch, WebSearch"
AGENT_BODY = "\n# 担当\n"
COMMAND_BODY = "\nSkill ツールで `anaguma:orchestrator-audit` を起動する。\n\n```text\naudit $ARGUMENTS\n```\n"
REFS_BODY = "\nSkill ツールで `anaguma:maintain-references` を起動する。\n\n```text\ncheck-refs $ARGUMENTS\n```\n"


NEEDS = "Bash 4 以上、Python 3.9 以上、Git 2.38 以上が要る。フックには Node.js 24 以上が要る"


def skill(name, extra="", description=LONG, invocable="false", needs=NEEDS):
    lines = ["name: " + name, "description: " + description] + (["compatibility: " + needs] if needs is not None else []) + ["user-invocable: " + invocable]
    return {"skills/%s/SKILL.md" % name: "---\n%s\n%s---\n# x\n" % ("\n".join(lines), extra)}


def agent(name, lines):
    return {"agents/%s.md" % name: "---\n" + lines + "---\n" + AGENT_BODY}


AUDIT_HINT = "[target=<対象の絶対パス>] [areas=static,deps,config|scope-only|report-only] [--non-interactive]"
RETEST_HINT = "[target=<対象の絶対パス>] [<指摘 ID>|ids=<ID,...>|report=<報告 ID>] [--non-interactive]"


def hint_keys(hint):
    """argument-hint の引数の名前の並び（「=」のある引数は「=」までの名前、ほかは scope-only・<指摘 ID> などの語）"""
    keys = []
    for part in re.split(r"[\[\]|]", hint):
        part = part.strip()
        if part:
            keys.append(part.split("=", 1)[0] + "=" if "=" in part else part)
    return keys


def usage_line(readme, name):
    """README の使い方のスラッシュコマンドの行（「/プラグインの名前:コマンドの名前 」で始まる行。ちょうど 1 行のときだけ）"""
    prefix = "/%s:%s " % (names.PLUGIN_NAME, name)
    lines = [line for line in readme.split("\n") if line.startswith(prefix)]
    return lines[0] if len(lines) == 1 else None


def hint_follows(hint, line):
    """hint の引数の名前が、line にどれも現れ、同じ並びか"""
    positions = [line.find(key) for key in hint_keys(hint)]
    return bool(positions) and min(positions) >= 0 and positions == sorted(set(positions))


def compact(text):
    """空白と二重引用符を除いた綴り（README の target="<…>" と argument-hint の target=<…> を同じに比べる）"""
    return re.sub(r'[\s"]', "", text)


def parts_of(text):
    """引数の形の並び（[ ] | で区切った、空白と引用符を除いた綴り）"""
    return [compact(part) for part in re.split(r"[\[\]|]", text) if part.strip()]


def same_parts(hint, line, name):
    """hint の引数の形（名前と値）の並びが、README の行（コマンドの名前の後ろ）の並びとちょうど同じか"""
    prefix = "/%s:%s " % (names.PLUGIN_NAME, name)
    return line is not None and line.startswith(prefix) and parts_of(hint) == parts_of(line[len(prefix):])


def command(name, description, hint, body=COMMAND_BODY, invocation="disable-model-invocation: true\n"):
    return {"commands/%s.md" % name: "---\ndescription: %s\nargument-hint: \"%s\"\n%s---\n%s" % (description, hint, invocation, body)}


def plain_command(name, lines, body=REFS_BODY):
    """argument-hint を決めずに、frontmatter の行をそのまま書くコマンド"""
    return {"commands/%s.md" % name: "---\n" + lines + "---\n" + body}


REFS_GOOD = "description: 参照資料の鮮度を点検する\nargument-hint: \"（引数なし）\"\ndisable-model-invocation: true\n"


GOOD_AGENT = "name: static-reviewer\ndescription: 静的レビュー担当\nmodel: sonnet\ntools: Read, Grep, Glob\n"

ROWS = (
    ("fm-001", skill("audit-static"), []),
    ("fm-002", {"skills/audit-static/SKILL.md": "---\nname: other\ndescription: %s\ncompatibility: %s\nuser-invocable: false\n---\n" % (LONG, NEEDS)}, ["frontmatter.name"]),
    ("fm-003", skill("audit-static", invocable="true"), ["frontmatter.invocable"]),
    ("fm-004", skill("audit-static", extra="allowed-tools: Bash\n"), ["frontmatter.key"]),
    ("fm-005", skill("audit-static", extra="disallowed-tools: Edit\n"), ["frontmatter.disallowed"]),
    ("fm-006", skill("orchestrator-audit", extra="disallowed-tools: Edit, MultiEdit, NotebookEdit, WebFetch\n", description=ENTRY),
     ["frontmatter.disallowed"]),
    ("fm-007", skill("orchestrator-audit", extra="disallowed-tools: %s\n" % ORCH, description=ENTRY.replace("SKIP when", "対象外")),
     ["frontmatter.entry"]),
    ("fm-008", skill("audit-static", description="長" * 301), ["frontmatter.description"]),
    ("fm-009", skill("audit-static", description="短い説明"), ["frontmatter.description"]),
    ("fm-010", agent("static-reviewer", GOOD_AGENT.replace("Glob", "Glob, Bash")), ["frontmatter.tools"]),
    ("fm-011", agent("static-reviewer", GOOD_AGENT + "permissionMode: bypassPermissions\n"), ["frontmatter.key"]),
    ("fm-012", agent("static-reviewer", GOOD_AGENT.replace("model: sonnet\n", "")), ["frontmatter.missing"]),
    ("fm-013", command("audit", "長" * 61, AUDIT_HINT), ["frontmatter.description"]),
    ("fm-014", command("audit", "診断する", "[path]"), ["frontmatter.hint"]),
    ("fm-015", command("retest", "再確認する", RETEST_HINT, body="\n本文\n"), ["frontmatter.body"]),
    ("fm-016", skill("audit-static", extra="hooks: x\n"), ["frontmatter.key"]),
    ("fm-017", agent("static-reviewer", GOOD_AGENT.replace("tools: Read, Grep, Glob\n", "tools:\n  - Read\n")),
     ["frontmatter.syntax", "frontmatter.syntax", "frontmatter.tools"]),
    ("fm-018", {"skills/audit-static/SKILL.md": "# 見出しだけ\n"}, ["frontmatter.syntax"]),
    ("fm-019", skill("maintain-references", extra="disallowed-tools: %s\n" % MAINT), []),
    ("fm-020", skill("orchestrator-audit", extra="disallowed-tools: %s\n" % ORCH, description=ENTRY), []),
    ("fm-021", agent("static-reviewer", GOOD_AGENT), []),
    ("fm-022", command("retest", "再確認する", RETEST_HINT), []),
    # 参照資料の点検のコマンド（check-refs）: 引数を取らず、maintain-references を起動し、モデルの判断で起動しない
    ("fm-023", plain_command("check-refs", REFS_GOOD), []),
    ("fm-024", plain_command("check-refs", REFS_GOOD.replace("disable-model-invocation: true\n", "")), ["frontmatter.invocation"]),
    ("fm-025", plain_command("check-refs", REFS_GOOD.replace("true", "false")), ["frontmatter.invocation"]),
    ("fm-026", plain_command("check-refs", REFS_GOOD.replace("（引数なし）", "[now]")), ["frontmatter.hint"]),
    # 本文が $ARGUMENTS を渡すので、引数を取らないコマンドにも argument-hint（「（引数なし）」）を置く（extension-toolkit の ADR-023）
    ("fm-033", plain_command("check-refs", REFS_GOOD.replace("argument-hint: \"（引数なし）\"\n", "")), ["frontmatter.hint"]),
    ("fm-027", plain_command("check-refs", REFS_GOOD, body=COMMAND_BODY), ["frontmatter.body"]),
    ("fm-028", plain_command("check-refs", REFS_GOOD, body=REFS_BODY.replace(" $ARGUMENTS", "")), ["frontmatter.body"]),
    ("fm-029", plain_command("refresh", REFS_GOOD), ["frontmatter.command"]),
    ("fm-030", plain_command("audit", "description: 診断する\n", body=COMMAND_BODY), ["frontmatter.hint", "frontmatter.invocation"]),
    ("fm-031", plain_command("audit", "description: 診断する\nargument-hint: \"%s\"\ndisable-model-invocation: true\n" % AUDIT_HINT, body=COMMAND_BODY), []),
    ("fm-032", plain_command("retest", "description: 再確認する\nargument-hint: \"%s\"\ndisable-model-invocation: yes\n" % RETEST_HINT, body=COMMAND_BODY),
     ["frontmatter.invocation"]),
    # x20 の M7: audit・retest も、モデルの判断で起動しない（disable-model-invocation: true が要る）。argument-hint は主な引数の形
    ("fm-034", command("audit", "診断する", AUDIT_HINT, invocation=""), ["frontmatter.invocation"]),
    ("fm-035", command("retest", "再確認する", RETEST_HINT, invocation=""), ["frontmatter.invocation"]),
    ("fm-036", command("audit", "診断する", "[target-path]"), ["frontmatter.hint"]),
    ("fm-037", command("retest", "再確認する", "[finding-id]"), ["frontmatter.hint"]),
    # 引用符で囲まない値の YAML の印: 「: 」は対応付け、「 #」は注釈の始まり、先頭の [ などは別の型に読まれる（Claude Code は YAML として
    # 読むので、読めない frontmatter は読み込まれない）。囲んだ値と、コロンの後に空白の無い綴り（/anaguma:audit）は通す
    ("fm-038", skill("audit-static", description=LONG + "（例: 注入）"), ["frontmatter.syntax"]),
    ("fm-039", agent("static-reviewer", GOOD_AGENT.replace("静的レビュー担当", "静的レビュー担当 #1")), ["frontmatter.syntax"]),
    ("fm-040", skill("audit-static", description="[" + LONG + "]"), ["frontmatter.syntax"]),
    ("fm-041", skill("audit-static", description="\"" + LONG + "（例: 注入）\""), []),
    ("fm-042", skill("audit-static", description=LONG + "（/anaguma:audit を案内）・C#"), []),
    # 要るランタイムと最低版（どのスキルも bb.sh とフックを使う）
    ("fm-044", skill("audit-static", needs=None), ["frontmatter.missing"]),
    ("fm-045", skill("audit-static", needs=NEEDS.replace("Git 2.38", "Git 2.25")), ["frontmatter.compatibility"]),
    ("fm-046", skill("audit-static", needs=NEEDS + "。" * 500), ["frontmatter.compatibility"]),
    ("fm-043", plain_command("check-refs", REFS_GOOD.replace("description: 参照資料の鮮度を点検する", "description: 点検: 参照資料")), ["frontmatter.syntax"]),
)


class Frontmatter(unittest.TestCase):
    def test_ac02_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(frontmatter.check(root)), sorted(expect))

    def test_ac02_distribution(self):
        self.assertEqual(ls.render(frontmatter.check()), "")


class HintFollowsReadme(unittest.TestCase):
    """audit・retest の argument-hint は、README の使い方のスラッシュコマンドの形と同じ引数・同じ値を同じ並びで持つ（areas の値と、
    CI の非対話の実行に使う --non-interactive を含む。extension-toolkit の argument-policy の 60 字の目安を超える理由は frontmatter.py の
    AUDIT_HINT の上の注記）"""

    def test_hint_follows_readme(self):
        readme = ls.read_real("README.md").decode("utf-8")
        for name, hint in (("audit", frontmatter.AUDIT_HINT), ("retest", frontmatter.RETEST_HINT)):
            with self.subTest(command=name):
                line = usage_line(readme, name)
                self.assertIsNotNone(line)
                self.assertTrue(hint_follows(hint, line), (hint, line))
                self.assertTrue(same_parts(hint, line, name), (hint, line))
                self.assertIn("--non-interactive", hint)
                self.assertEqual(frontmatter.COMMANDS[name][1], hint)
                self.assertEqual(hint, {"audit": AUDIT_HINT, "retest": RETEST_HINT}[name])

    def test_hint_follows_rejects_other_order(self):
        # 並びの違う形・README に無い引数や値は通さない（前の形は README と並びか値が違った）
        readme = ls.read_real("README.md").decode("utf-8")
        audit, retest = usage_line(readme, "audit"), usage_line(readme, "retest")
        self.assertFalse(hint_follows("[target=<絶対パス>] [areas=…|report-only|scope-only]", audit))
        self.assertFalse(hint_follows("[<finding-id>|ids=<ID,...>|report=<報告 ID>] [target=<絶対パス>]", retest))
        self.assertFalse(hint_follows("[target=<対象の絶対パス>] [mode=<x>]", audit))
        self.assertFalse(hint_follows("", audit))
        self.assertFalse(same_parts("[target=<対象の絶対パス>] [areas=<種類>|scope-only|report-only]", audit, "audit"))
        self.assertFalse(same_parts("[target=<対象の絶対パス>] [areas=static,deps|scope-only|report-only] [--non-interactive]", audit, "audit"))
        self.assertFalse(same_parts("[target=<対象の絶対パス>] [<指摘 ID>|ids=<ID,...>|report=<報告 ID>]", retest, "retest"))
        self.assertTrue(same_parts(RETEST_HINT, retest, "retest"))


if __name__ == "__main__":
    unittest.main()
