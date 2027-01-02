# 手順の段の表と L2 の試験の写しの突き合わせ（l2lib.AUDIT_AFTER・RETEST_AFTER）
# - L2 の試験は、封筒の next が空のときの次の命令を l2lib の写しで決めて流れを回す。モデルが従うのは Markdown の表
#   （orchestrator-audit の flow-audit.md・flow-retest.md の 1 章と、audit-retest の procedures.md の 1.4）なので、表の行が誤る・欠けると、
#   写しのままの L2 の試験は通ってしまう。両方を読み、食い違いがあれば落とす
# - 表の読み方: 行の「実行するもの」の B 番号（entry/dispatch.py の REST_FORMS で命令の名前にする。B11・B12 は行の中の --step の値を
#   付ける）を出てくる順に並べ、その命令の次として認めるのは、同じ行の後ろの命令と、「次」の欄の命令（`…` の中）と、「次」の欄が
#   指す順の行の最初の命令。条件による違いの表（flow-audit.md の 3 章）の行は、行の中の命令の並びだけを使う
# - 写しから表へ: 写しの行（前の命令 → 次の命令）は、どれかの表の行で認められていること
# - 表から写しへ: 1 章の「次」の欄の命令は、その行のどれかの命令の写しの値であること。行の最後の命令に写しがあれば、その値は「次」の
#   欄の命令か、「次」の欄が指す行の最初の命令であること。procedures.md の 1.4 の行は、写しの値と同じであること
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import l2lib  # noqa: E402
from entry import dispatch  # noqa: E402

SKILLS = os.path.join(l2lib.PLUGIN_ROOT, "skills")
FLOW_AUDIT = os.path.join(SKILLS, "orchestrator-audit", "references", "flow-audit.md")
FLOW_RETEST = os.path.join(SKILLS, "orchestrator-audit", "references", "flow-retest.md")
RETEST_PROCEDURES = os.path.join(SKILLS, "audit-retest", "references", "procedures.md")
# 1.4 の表で、audit-scope env（動的環境の登録・承諾の入力）の「完了」の 1 行の後の次。写しでは、その段の命令ごとの行になっている
ENV_DONE_LABEL = "audit-scope env の「完了」の 1 行"
ENV_STEP_KEYS = ("ask make:env", "ask make:layers", "ask record:env", "ask record:layers", "consent check", "scope token")
# 表に行の無い写しの行（理由つき）。B17 の封筒は必ず next を持つ（再発行の packet か上限の停止）ので、next が空のときの次は手順に無い
UNDOCUMENTED = {("audit", "work retry"): "B17 の封筒は必ず next を持つ（写しの行は L2 の流れの保険）"}

_B_CODE = re.compile(r"B([0-9]{2})")
_STEP = re.compile(r"--step ([a-z]+)")
_TICKS = re.compile(r"`([^`]*)`")
_STEP_REF = re.compile(r"(?<![0-9A-Za-z])([0-9]{1,2})(?![0-9])(?! ?[行回件秒問桁日])")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def command_names():
    """B 番号 → 命令の名前（REST の先頭の 2 語。B33 のように形が複数ある番号は使わない）"""
    found = {}
    for form_id, form in dispatch.REST_FORMS:
        found.setdefault(form_id, []).append(" ".join(form.split(" ")[:2]))
    return dict((form_id, names[0]) for form_id, names in found.items() if len(names) == 1)


def section_rows(text, heading):
    """heading で始まる見出しの節の、表の行（見出しの行と区切りの行を除く）のセルの並び"""
    lines = text.split("\n")
    start = next((index for index, line in enumerate(lines) if line.startswith(heading)), None)
    if start is None:
        return None
    rows = []
    for line in lines[start + 1:]:
        if line.startswith("#"):
            break
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if all(set(cell) <= set("-: ") for cell in cells):
                continue
            rows.append(cells)
    return rows[1:] if rows else rows


def commands_in(cell, names):
    """セルの B 番号を出てくる順に命令の名前にする（B11・B12 は行の中の --step の値ごとに「ask make:値」の形にする）。同じ命令が
    何度出ても並びに残す（「B20 → B16」のような並びの順を保つ）"""
    steps = _STEP.findall(cell)
    out = []
    for match in _B_CODE.finditer(cell):
        form_id = "B" + match.group(1)
        name = names.get(form_id)
        if name is None:
            continue
        if form_id in ("B11", "B12"):
            out.extend("%s:%s" % (name, step) for step in steps)
        else:
            out.append(name)
    return out


def explicit_commands(cell):
    """セルの `…` の中の bb.sh の命令の名前（先頭の 2 語。--step があれば ask make の形）"""
    out = []
    for text in _TICKS.findall(cell):
        words = text.split(" ")
        if len(words) < 2 or not re.fullmatch(r"[a-z]+", words[0]) or not re.fullmatch(r"[a-z]+", words[1]):
            continue
        name = " ".join(words[:2])
        step = _STEP.search(text)
        out.append("%s:%s" % (name, step.group(1)) if step and name in ("ask make", "ask record") else name)
    return out


def step_refs(cell):
    """「次」の欄が指す順の番号（`…` の中と B 番号を除いた文の中の 1〜2 桁の数。数を数える語の前の数は除く）"""
    text = _B_CODE.sub(" ", _TICKS.sub(" ", cell))
    return [int(value) for value in _STEP_REF.findall(text)]


def order_of(cell):
    match = re.match(r"([0-9]{1,2})", cell)
    return int(match.group(1)) if match else None


class Flow(object):
    """1 つの流れ（audit か retest）の表の行: (順, 命令の並び, 「次」の欄の命令, 「次」の欄の順の番号)"""

    def __init__(self, rows, names, column_next=3, extra_rows=()):
        self.rows = []
        for cells in rows:
            self.rows.append((order_of(cells[0]), commands_in(cells[2], names), explicit_commands(cells[column_next]), step_refs(cells[column_next])))
        self.extra = [commands_in(" ".join(cells), names) for cells in extra_rows]

    def first_of(self, order):
        for number, commands, _explicit, _refs in self.rows:
            if number == order and commands:
                return commands[0]
        return None

    def targets(self, row):
        _number, _commands, explicit, refs = row
        return set(explicit) | set(command for command in (self.first_of(ref) for ref in refs) if command)

    def allowed(self, prev):
        """prev の次として表が認める命令の集合（prev が出てくるどの位置の後ろの命令も数える）"""
        found = set()
        for row in self.rows:
            commands = row[1]
            if prev in commands:
                found.update(commands[commands.index(prev) + 1:])
                found.update(self.targets(row))
        for commands in self.extra:
            if prev in commands:
                found.update(commands[commands.index(prev) + 1:])
        return found


def check(kind, flow, after):
    """食い違いの一覧（空なら一致）"""
    problems = []
    for prev, nxt in sorted(after.items()):
        if (kind, prev) in UNDOCUMENTED or (kind == "retest" and prev in ENV_STEP_KEYS):
            continue
        if nxt not in flow.allowed(prev):
            problems.append("%s: 写しの %s → %s が表に無い" % (kind, prev, nxt))
    for row in flow.rows:
        number, commands, explicit, _refs = row
        values = set(after[command] for command in commands if command in after)
        for command in explicit:
            if command not in values:
                problems.append("%s: 表の %s の行の次の %s が写しに無い（写しの値 %s）" % (kind, number, command, sorted(values)))
        if commands and commands[-1] in after and after[commands[-1]] not in flow.targets(row):
            problems.append("%s: 表の %s の行の最後の %s の次が、写しでは %s（表の次は %s）"
                            % (kind, number, commands[-1], after[commands[-1]], sorted(flow.targets(row))))
    return problems


def check_procedures(rows, names, after):
    """procedures.md の 1.4 の行と写しの一致"""
    problems = []
    for cells in rows:
        explicit = explicit_commands(cells[1])
        if not explicit:
            continue
        if cells[0] == ENV_DONE_LABEL:
            keys = ENV_STEP_KEYS
        else:
            keys = commands_in(cells[0], names)
        if not keys:
            problems.append("1.4: 命令の分からない行（%s）" % cells[0])
        for key in keys:
            if after.get(key) != explicit[0]:
                problems.append("1.4: %s の次は表では %s、写しでは %s" % (key, explicit[0], after.get(key)))
    return problems


def flows(audit_text, retest_text):
    names = command_names()
    audit_rows = section_rows(audit_text, "## 1.")
    retest_rows = section_rows(retest_text, "## 1.")
    conditions = section_rows(audit_text, "## 3.")
    audit = Flow(audit_rows, names, extra_rows=conditions)
    # retest の 1〜4 は audit の 1〜4 と同じ（flow-retest.md の 1 章の 1 行目）。audit の 1〜4 の行を、retest の順の番号の表で読む
    shared = [cells for cells in audit_rows if order_of(cells[0]) in (1, 2, 3, 4)]
    retest = Flow(shared + retest_rows, names)
    return audit, retest, names


class FlowTables(unittest.TestCase):
    def setUp(self):
        self.audit_text = read(FLOW_AUDIT)
        self.retest_text = read(FLOW_RETEST)
        self.procedures_text = read(RETEST_PROCEDURES)

    def problems(self, audit_text=None, retest_text=None, procedures_text=None, audit_after=None, retest_after=None):
        audit, retest, names = flows(audit_text or self.audit_text, retest_text or self.retest_text)
        rows = section_rows(procedures_text or self.procedures_text, "### 1.4")
        self.assertTrue(audit.rows and retest.rows and rows, "表を読めません")
        return (check("audit", audit, l2lib.AUDIT_AFTER if audit_after is None else audit_after)
                + check("retest", retest, l2lib.RETEST_AFTER if retest_after is None else retest_after)
                + check_procedures(rows, names, l2lib.RETEST_AFTER if retest_after is None else retest_after))

    def test_tables_and_copies_agree(self):
        self.assertEqual(self.problems(), [])

    def test_tables_are_read(self):
        # 空の表で合格にしない（行と命令を読めていること）
        audit, retest, _names = flows(self.audit_text, self.retest_text)
        self.assertGreaterEqual(len(audit.rows), 11)
        self.assertIn("inventory scan", audit.first_of(6) or "")
        self.assertEqual(retest.first_of(6), "retest select")
        self.assertIn("ask record:retest", retest.rows[[row[0] for row in retest.rows].index(8)][1])
        self.assertEqual(len(section_rows(self.procedures_text, "### 1.4")), 7)

    def test_changed_table_row_is_found(self):
        # 表の行を変える（B22 の後の次を retest version にする・B04 の次を消す・1.4 の B12 の次を変える）と落ちる
        changed = self.retest_text.replace("| `retest static --run <R>` |", "| `retest version --run <R>` |", 1)
        self.assertNotEqual(changed, self.retest_text)
        self.assertTrue(self.problems(retest_text=changed))
        changed = self.audit_text.replace("next の B05（空なら `preflight run --run <R>`）", "next の B05（空なら `scope show --run <R>`）", 1)
        self.assertNotEqual(changed, self.audit_text)
        self.assertTrue(self.problems(audit_text=changed))
        changed = self.procedures_text.replace("| `probe prepare --run <R>` |", "| `retest version --run <R>` |", 1)
        self.assertNotEqual(changed, self.procedures_text)
        self.assertTrue(self.problems(procedures_text=changed))

    def test_changed_copy_is_found(self):
        # 写しの行を変えると落ちる（表に無い次・表の次と違う値）
        for name, after in (
            ("audit", dict(l2lib.AUDIT_AFTER, **{"intel lockfiles": "work next"})),
            ("audit", dict(l2lib.AUDIT_AFTER, **{"tree verify": "report render"})),
            ("retest", dict(l2lib.RETEST_AFTER, **{"retest static": "probe prepare"})),
            ("retest", dict(l2lib.RETEST_AFTER, **{"ask record:retest": "retest version"})),
        ):
            with self.subTest(kind=name, after=sorted(set(after.items()) - set((l2lib.AUDIT_AFTER if name == "audit" else l2lib.RETEST_AFTER).items()))):
                if name == "audit":
                    self.assertTrue(self.problems(audit_after=after))
                else:
                    self.assertTrue(self.problems(retest_after=after))


if __name__ == "__main__":
    unittest.main()
