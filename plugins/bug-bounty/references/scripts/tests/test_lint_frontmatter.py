"""frontmatter の lint の試験（AC-02 (i)(ii)・08-impl-contracts の 8.5・LD-28・LD-36。checks/frontmatter.py の check）。

表の行: スキル（name がフォルダ名・user-invocable は false・description は 300 字以内で入口のほかは 150 字以上・入口は SKIP when と
除く用途を含む・disallowed-tools は入口と maintain-references だけが決まった集合で持つ・allowed-tools と hooks を置かない）、
エージェント（鍵は 4 つ・tools は Read, Grep, Glob だけ）、コマンド（一覧の名前だけ・description は 60 字以内・argument-hint は
コマンドごとに決まった値で置く〔audit・retest は主な引数の形、引数を取らない check-refs は「（引数なし）」〕・disable-model-invocation は
3 つのコマンドすべてに true で置く〔x20 の M7〕・本文は $ARGUMENTS をそのコマンドのスキルに渡す）の形。
実物: プラグインの配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import frontmatter  # noqa: E402

LONG = "内部スキルの説明。" * 18  # 162 字
ENTRY = "自社 承諾 SKIP when 承諾のない第三者の調査・報奨金の報告書作成・攻撃の自動化・本番への送信（本版は未対応）。" + "説明" * 20
ORCH = "Edit, MultiEdit, NotebookEdit, WebFetch, WebSearch"
MAINT = "Write, Edit, MultiEdit, NotebookEdit, WebFetch, WebSearch"
AGENT_BODY = "\n# 担当\n"
COMMAND_BODY = "\nSkill ツールで `bug-bounty:orchestrator-audit` を起動する。\n\n```text\naudit $ARGUMENTS\n```\n"
REFS_BODY = "\nSkill ツールで `bug-bounty:maintain-references` を起動する。\n\n```text\ncheck-refs $ARGUMENTS\n```\n"


def skill(name, extra="", description=LONG, invocable="false"):
    return {"skills/%s/SKILL.md" % name: "---\nname: %s\ndescription: %s\nuser-invocable: %s\n%s---\n# x\n" % (name, description, invocable, extra)}


def agent(name, lines):
    return {"agents/%s.md" % name: "---\n" + lines + "---\n" + AGENT_BODY}


AUDIT_HINT = "[target=<絶対パス>] [areas=…|report-only|scope-only]"
RETEST_HINT = "[<finding-id>|ids=<ID,...>|report=<報告 ID>] [target=<絶対パス>]"


def command(name, description, hint, body=COMMAND_BODY, invocation="disable-model-invocation: true\n"):
    return {"commands/%s.md" % name: "---\ndescription: %s\nargument-hint: \"%s\"\n%s---\n%s" % (description, hint, invocation, body)}


def plain_command(name, lines, body=REFS_BODY):
    """argument-hint を決めずに、frontmatter の行をそのまま書くコマンド"""
    return {"commands/%s.md" % name: "---\n" + lines + "---\n" + body}


REFS_GOOD = "description: 参照資料の鮮度を点検する\nargument-hint: \"（引数なし）\"\ndisable-model-invocation: true\n"


GOOD_AGENT = "name: static-reviewer\ndescription: 静的レビュー担当\nmodel: sonnet\ntools: Read, Grep, Glob\n"

ROWS = (
    ("fm-001", skill("audit-static"), []),
    ("fm-002", {"skills/audit-static/SKILL.md": "---\nname: other\ndescription: %s\nuser-invocable: false\n---\n" % LONG}, ["frontmatter.name"]),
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
    # 読むので、読めない frontmatter は読み込まれない）。囲んだ値と、コロンの後に空白の無い綴り（/bug-bounty:audit）は通す
    ("fm-038", skill("audit-static", description=LONG + "（例: 注入）"), ["frontmatter.syntax"]),
    ("fm-039", agent("static-reviewer", GOOD_AGENT.replace("静的レビュー担当", "静的レビュー担当 #1")), ["frontmatter.syntax"]),
    ("fm-040", skill("audit-static", description="[" + LONG + "]"), ["frontmatter.syntax"]),
    ("fm-041", skill("audit-static", description="\"" + LONG + "（例: 注入）\""), []),
    ("fm-042", skill("audit-static", description=LONG + "（/bug-bounty:audit を案内）・C#"), []),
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


if __name__ == "__main__":
    unittest.main()
