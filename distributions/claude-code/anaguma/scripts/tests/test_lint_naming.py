"""プラグインの名前の一致の lint の試験（checks/naming.py の check）。

fixture の配布物は合成の名前（NAME。実物の名前と違う）で作り、lint が名前を配布物の core/names.py から読むことも確かめる。
表の行: plugin.json の name と homepage（nm-002・nm-003）・core/names.py の置き場所と形（nm-004〜nm-006）・実行時の Python の文字列
（nm-007〜nm-010。docstring・注記・試験は通す）・シェルの先頭の変数（nm-011〜nm-017。無い・別の値・2 つ・定義より前の使用・変数でない
綴り・一覧の外のシェル・試験のシェル）・文書と JSON の綴り（nm-018〜nm-030。コマンド・名前空間・状態の置き場所〔スラッシュと Windows の区切りの綴り。
フックの設定の目印を含む〕・キャッシュ・導入の指定・固定文の接頭辞・「」の中の接頭辞と git の書式の語・試験の文書は対象の外・
本プラグインのものでないコマンドと名前空間は当たらない）・フックの入口と共通処理の定数（nm-031〜nm-037。Node.js のファイルで名前を書くのは
const PLUGIN の行だけ。別の値・2 つ・ほかの行・試験と共有の部品は対象の外）・evals のデモ（nm-038・nm-039。evals を持つ根でだけ見る）。
実物: プラグインの配布物で違反 0 件。core/names.py の PLUGIN_NAME を lint が読む値と、import した値が同じ。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import naming  # noqa: E402
from core import names  # noqa: E402

# 合成の名前（実物の名前と違う。lint が配布物の core/names.py から名前を読むことを確かめる）
NAME = "kitsune"
DOC = "references/x.md"
BB = ls.SCRIPTS + "entry/bb.sh"
HOOKS = "hooks/hooks.json"
RUN = "hooks/run.mjs"
URL = "https://example.invalid/market"


def shell_text(variable, name=NAME):
    return "#!/usr/bin/env bash\n# 注記の行には %s を書いてよい\n%s='%s'\necho \"$%s\"\n" % (name, variable, name, variable)


def node_text(name=NAME):
    return "// 注記の行には %s を書いてよい\nconst PLUGIN = '%s'\nprocess.stdout.write(`${PLUGIN}: x`)\n" % (name, name)


def base_files():
    readme = ("# " + NAME + "\n\n"
              "`/" + NAME + ":audit` と Skill の `" + NAME + ":audit-static`・Agent の `" + NAME + ":static-reviewer`・subagent:" + NAME + ":static-reviewer。\n"
              "保存先は ~/.claude/.local/plugins/" + NAME + "/。キャッシュは ~/.claude/plugins/cache/<市場>/" + NAME + "/<版>/。\n"
              "/plugin install " + NAME + "@market と「" + NAME + ": 止めました」と「ref: refs/heads/main」。\n")
    hooks = {"hooks": {"PreToolUse": [{"hooks": [{"command": 'launch.sh guard run.mjs window-guard ".claude/.local/plugins/%s/pending/*.json"' % NAME}]}]}}
    files = {
        naming.MANIFEST: json.dumps({"name": NAME, "homepage": URL}),
        naming.NAMES_PY: ls.py('PLUGIN_NAME = "%s"\nNAMESPACE = PLUGIN_NAME + ":"\nREPOSITORY_URL = "%s"\n' % (NAME, URL)),
        "commands/audit.md": "x\n",
        "skills/audit-static/SKILL.md": "x\n",
        "agents/static-reviewer.md": "x\n",
        naming.FIXED_TEXTS: json.dumps({"texts": {"FT-SF1": NAME + ": この面では実行できません。", "FT-A1": "防御のための道具です。"}}, ensure_ascii=False),
        HOOKS: json.dumps(hooks, ensure_ascii=False),
        RUN: node_text(),
        "references/safety/allow.json": json.dumps({"skills": [NAME + ":audit-static"], "agents": [NAME + ":static-reviewer"]}),
        "README.md": readme,
        ls.SCRIPTS + "core/x.py": ls.py('from core import names\n\n# 注記の ' + NAME + '\nLABEL = names.PLUGIN_NAME\n\n\n'
                                        'def label():\n    """' + NAME + ' の説明（docstring は通す）"""\n    return LABEL\n'),
    }
    for rel, variable in naming.SHELL_FILES.items():
        files[rel] = shell_text(variable)
    return files


def tree(change=None, **extra):
    files = base_files()
    if change is not None:
        change(files)
    files.update(extra)
    return files


def edit(rel, old, new):
    def change(files):
        files[rel] = files[rel].replace(old, new)
    return change


def drop(rel):
    return lambda files: files.pop(rel)


ROWS = (
    ("nm-001", tree(), []),
    # plugin.json
    ("nm-002", tree(edit(naming.MANIFEST, '"name": "%s"' % NAME, '"name": "other"')), ["naming.manifest"]),
    ("nm-003", tree(edit(naming.MANIFEST, URL, URL + "/tree/main/plugins/" + NAME)), ["naming.manifest"]),
    # core/names.py（無い・2 つの代入・文字列でない値。名前が決まらなければほかは見ない）
    ("nm-004", tree(drop(naming.NAMES_PY)), ["naming.python"]),
    ("nm-005", tree(edit(naming.NAMES_PY, "NAMESPACE =", 'PLUGIN_NAME = "%s"\nNAMESPACE =' % NAME)), ["naming.python"]),
    ("nm-006", tree(edit(naming.NAMES_PY, 'PLUGIN_NAME = "%s"' % NAME, "PLUGIN_NAME = 1")), ["naming.python"]),
    # 実行時の Python の文字列（docstring と注記は通す。試験は対象の外）
    ("nm-007", tree(**{ls.SCRIPTS + "probe/y.py": ls.py('AGENT = "%s/1.0"\n' % NAME)}), ["naming.python"]),
    ("nm-008", tree(**{ls.SCRIPTS + "probe/y.py": ls.py('AGENT = "x/%%s" %% "%s"\n' % NAME.upper())}), ["naming.python"]),
    ("nm-009", tree(**{ls.SCRIPTS + "tests/test_y.py": ls.py('NAME = "%s"\n' % NAME)}), []),
    ("nm-010", tree(**{ls.SCRIPTS + "probe/y.py": ls.py('def f():\n    """%s の説明"""\n    return 1\n' % NAME)}), []),
    # シェルの先頭の変数
    ("nm-011", tree(edit(BB, "BB_PLUGIN_NAME='%s'\n" % NAME, "")), ["naming.shell"]),
    ("nm-012", tree(edit(BB, "BB_PLUGIN_NAME='%s'" % NAME, "BB_PLUGIN_NAME='other'")), ["naming.shell"]),
    ("nm-013", tree(edit(BB, "BB_PLUGIN_NAME='%s'\n" % NAME, "BB_PLUGIN_NAME='%s'\nBB_PLUGIN_NAME='%s'\n" % (NAME, NAME))), ["naming.shell"]),
    ("nm-014", tree(edit(BB, "BB_PLUGIN_NAME='%s'\necho \"$BB_PLUGIN_NAME\"\n" % NAME,
                         "echo \"$BB_PLUGIN_NAME\"\nBB_PLUGIN_NAME='%s'\n" % NAME)), ["naming.shell"]),
    ("nm-015", tree(edit(BB, 'echo "$BB_PLUGIN_NAME"', 'echo "%s: x"' % NAME)), ["naming.shell"]),
    ("nm-016", tree(**{ls.SCRIPTS + "run/x.sh": "#!/usr/bin/env bash\n# %s の注記\nbase=.claude/.local/plugins/%s\n" % (NAME, NAME)}), ["naming.shell"]),
    ("nm-017", tree(**{ls.SCRIPTS + "hooks/tests/test_x.sh": "#!/usr/bin/env bash\nTH_BASE=.claude/.local/plugins/%s\n" % NAME,
                       ls.SCRIPTS + "run/y.sh": "#!/usr/bin/env bash\n# %s の注記だけ\n" % NAME}), []),
    # 文書と JSON の綴り
    ("nm-018", tree(**{DOC: "`/other:audit` で診断する\n"}), ["naming.text"]),
    ("nm-019", tree(**{DOC: "Skill の other:audit-static と Agent の other:static-reviewer\n"}), ["naming.text", "naming.text"]),
    ("nm-020", tree(**{DOC: "保存先は ~/.claude/.local/plugins/other/ です\n"}), ["naming.text"]),
    ("nm-021", tree(**{"references/y.json": json.dumps({"path": "C:\\Users\\u\\.claude\\.local\\plugins\\other\\work"})}), ["naming.text"]),
    ("nm-022", tree(**{DOC: "キャッシュは ~/.claude/plugins/cache/<市場>/other/<版>/ です\n"}), ["naming.text"]),
    ("nm-023", tree(**{DOC: "/plugin install other@market で入れる\n"}), ["naming.text"]),
    ("nm-024", tree(edit(naming.FIXED_TEXTS, NAME + ": この面", "other: この面")), ["naming.text"]),
    ("nm-025", tree(edit(HOOKS, "plugins/%s/pending" % NAME, "plugins/other/pending")), ["naming.text"]),
    ("nm-026", tree(**{DOC: "「other: 止めました」と出る\n"}), ["naming.text"]),
    ("nm-027", tree(edit("references/safety/allow.json", NAME + ":audit-static", "other:audit-static")), ["naming.text"]),
    ("nm-028", tree(**{DOC: "「gitdir: ../x」と「ref: refs/heads/main」の形\n"}), []),
    ("nm-029", tree(**{ls.SCRIPTS + "tests/x.md": "`/other:audit` と other:audit-static\n"}), []),
    ("nm-030", tree(**{DOC: "`/other:review` と deep-code-review:code-review-security と skills/audit-static/SKILL.md\n"}), []),
    # フックの入口と共通処理（Node.js）: 名前を書くのは const PLUGIN の行だけ
    ("nm-031", tree(edit(RUN, "`${PLUGIN}: x`", "'%s: x'" % NAME)), ["naming.node"]),
    ("nm-032", tree(edit(RUN, "const PLUGIN = '%s'" % NAME, "const PLUGIN = 'other'")), ["naming.node"]),
    ("nm-033", tree(edit(RUN, "const PLUGIN = '%s'\n" % NAME, "const PLUGIN = '%s'\nconst PLUGIN = '%s'\n" % (NAME, NAME))), ["naming.node"]),
    ("nm-034", tree(**{ls.SCRIPTS + "hooks/guard.mjs": node_text().replace("const PLUGIN", "export const PLUGIN")}), []),
    ("nm-035", tree(**{ls.SCRIPTS + "hooks/guard.mjs": "const base = '.claude/.local/plugins/%s'\n" % NAME}), ["naming.node"]),
    ("nm-036", tree(**{ls.SCRIPTS + "hooks/tests/drive.mjs": "const base = '%s'\n" % NAME,
                       ls.SCRIPTS + "_shared/launch/entry.mjs": "const sample = '%s'\n" % NAME,
                       ls.SCRIPTS + "_shared/launch/launch.sh": "#!/bin/bash\nsample=%s\n" % NAME}), []),
    # 名前を使わないファイルには、定数の行が無くてよい
    ("nm-037", tree(**{ls.SCRIPTS + "hooks/result.mjs": "// %s の注記\nexport const done = 1\n" % NAME}), []),
    # evals のデモは、evals を持つ根でだけ見る
    ("nm-038", tree(**{"skills/audit-static/evals/README.md": "x\n", "skills/orchestrator-audit/evals/demo.sh": shell_text("plugin_name")}), []),
    ("nm-039", tree(**{"skills/orchestrator-audit/evals/demo.sh": "#!/usr/bin/env bash\nbase=.claude/.local/plugins/%s\n" % NAME}),
     ["naming.shell", "naming.shell"]),
)


class Naming(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(naming.check(root)), sorted(expect))

    def test_name_is_read_from_names_py(self):
        # lint は配布物の core/names.py から名前を読む（実物では import した値と同じ）。fixture では合成の名前
        name, problems = naming.plugin_name(None)
        self.assertEqual((name, problems), (names.PLUGIN_NAME, []))
        self.assertNotEqual(NAME, names.PLUGIN_NAME)
        with ls.Tree(tree()) as root:
            self.assertEqual(naming.plugin_name(root), (NAME, []))

    def test_names_derive_from_one_constant(self):
        # 名前から組み立てる綴り（core/names.py）
        self.assertEqual(names.DISPLAY_PREFIX, names.PLUGIN_NAME + ": ")
        self.assertEqual(names.NAMESPACE, names.PLUGIN_NAME + ":")
        self.assertEqual(names.command("audit"), "/" + names.PLUGIN_NAME + ":audit")
        self.assertEqual(names.qualified("static-reviewer"), names.PLUGIN_NAME + ":static-reviewer")
        self.assertEqual(names.DATA_ROOT_RELATIVE, (".claude", ".local", "plugins", names.PLUGIN_NAME))
        self.assertEqual(names.DATA_ROOT_SLASH, ".claude/.local/plugins/" + names.PLUGIN_NAME)
        self.assertEqual(names.PROPOSAL_DIR, "." + names.PLUGIN_NAME)
        self.assertEqual(names.ROBOTS_TOKENS, (names.PLUGIN_NAME + "-refresh", names.PLUGIN_NAME))

    def test_distribution(self):
        self.assertEqual(ls.render(naming.check()), "")


if __name__ == "__main__":
    unittest.main()
