"""ホストの補足の読み方の lint の試験（8 つのスキルの SKILL.md）。

CompanionRead: 入口の 2 つ（orchestrator-audit・maintain-references）の冒頭の「最初に、使っているホストの補足…を読み」の段落と、
下位の 6 つの冒頭の「…まだ読んでいなければ先に読む」の段落が、補足を読む道具（ファイルを読むための専用の道具で読み、シェルの道具で
表示しない。専用の道具が無いホストだけシェルの道具で補足のファイルを表示する）と、先に読むのは補足だけで、このスキルの参照の文書は
実行フローの段が求めるときに読むことを決めていることを確かめる（実物の Claude Code の非対話の audit で、入口のスキルを読み込んだ直後、
B01 の前に、補足と参照の文書をシェルの道具の表示の命令で読んだ観測への手当て）。入口の 2 つは、B01（C1）の前に参照の文書を読まない
ことも決める。
- 段落は本文の冒頭（最初の ## の見出しより前）にある。段落に道具の名前（ホストの道具の名前・表示の命令）を書かない（共通の本文の決まり）
- 段落が指す「重要な制約」の節があり、その節がシェルの道具の決まりを持つ
- 入口の 2 つの冒頭の FT-SF1・FT-SF2 と数え方の文の逐語と位置は test_lint_entry_shell_stop が確かめる（この試験は崩さない）
- 補足を読む段落の前にある Codex の決まりの段落は、補足を読む段落の目印を持たない（目印で段落を選ぶので、選び方を崩さない。CodexOpening）
表の行: 実物の 8 つの SKILL.md の写しに差し替えを当てた fixture。決まりの文は下の READ_RULE・FIRST_ONLY・ENTRY_SUFFIX の逐語。

CodexOpening: この版（0.1.0）は Codex での実行に対応していないので、8 つの本文の冒頭（最初の ## の見出しより前）の、補足を読む段落より
前に、Codex で読み込まれたときの決まりの段落を置く。Codex では、補足を読まず、args の有無と中身によらず、B01・C1 もほかの命令も実行
せず、FT-SF3 の文だけを出して終える。決まりの文は CODEX_HEAD・CODEX_RULE の逐語で、CODEX_RULE の直後から段落の終わりまでが FT-SF3 の
値の逐語（固定文の正本から読む）。段落に固定文の名前（FT-SF3 など）と、かぎ括弧で包んだ FT-SF3 の文を置かない（写しを誘う形。固定文を
名前とかぎ括弧で包んで示した前の形では、実物の Codex〔CLI 0.163.0・Windows 11・2026-12-23〕が、下位のスキルの直の名指しの最後の応答に
名前とかぎ括弧まで写した）。入口の 2 つは、承諾の無い第三者の資産の診断の依頼では段落の終わりの文を出さずに断る文（THIRD_PARTY。固定文
の名前を書かない）を、FT-SF3 の文の決まりより先に持つ。下位の 6 つはその文を持たない（FT-SF3 の文だけ）。段落に起動の指示・道具の名前・
Codex に無いコマンドの案内を書かない。止めの文はモデルの応答なので、補足の表示・シェルの道具の有無・bash の解決・表示の文字コードによら
ずに届く（Codex が最初に読み込む SKILL.md の本文に置く理由）。B01・C1 の SURFACE_UNSUPPORTED（細目 host_codex）の止めは予備の守りで、
test_entry_bbsh_surface と test_l2_codex_start が確かめる。
表の行: 実物の 8 つの SKILL.md と固定文の正本の写しに差し替えを当てた fixture（表は試験の中で作る。8 つとも前の形に戻した写しの行
co-018 は、直す前の本文の実物の test_distribution と同じく、8 つとも「決まりの文が逐語で無い」「固定文の名前がある」「かぎ括弧で包んだ
FT-SF3 の文がある」で落ち、入口の 2 つは「第三者の資産の断りが逐語で無い」でも落ちる）。
実物: 8 つの SKILL.md で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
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
from checks import distribution, fixed_text  # noqa: E402

APPLY_TO_DISTRIBUTION = True

# 入口の 2 つ（→ 最初に実行する bb.sh の段）と下位の 6 つ
ENTRY = {"skills/orchestrator-audit/SKILL.md": "B01", "skills/maintain-references/SKILL.md": "C1"}
LOWER = ("skills/audit-scope/SKILL.md", "skills/audit-static/SKILL.md", "skills/audit-config/SKILL.md", "skills/audit-deps/SKILL.md",
         "skills/audit-report/SKILL.md", "skills/audit-retest/SKILL.md")
FILES = tuple(ENTRY) + LOWER
# 補足を読む段落の目印
MARKER = "使っているホストの補足"
# 決まりの文（8 つで同じ逐語）
READ_RULE = ("補足は、ファイルを読むための専用の道具（本文の「ファイルを読む道具」）で読み、シェルの道具で表示しない（シェルの道具で実行するのは "
             "bb.sh の命令だけ。「重要な制約」。ファイルを読むための専用の道具が無いホストだけ、シェルの道具で補足のファイルを表示する）。")
FIRST_ONLY = "先に読むのは補足だけで、このスキルの参照の文書（このスキルのフォルダの references/ の下）は、実行フローの段が求めるときに読む"
# 入口の 2 つだけが FIRST_ONLY の直後に置く句
ENTRY_SUFFIX = "（%s の前には読まない）"
# 段落に書かない道具の名前（ホストの道具の名前と、ファイルを表示する命令）
TOOL_NAMES = ("Read", "Bash", "PowerShell", "exec_command", "Get-Content", "cat ", "sed ")
CONSTRAINTS = "## 重要な制約"


def body_of(text):
    """frontmatter（先頭の --- の行から次の --- の行まで）の後の本文。frontmatter が無ければ None"""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 3)
    return None if end < 0 else text[end + len("\n---\n"):]


def section(body, heading):
    """見出しの行（heading と完全に同じ行）から次の ## の見出しの前まで。無ければ None"""
    match = re.search(r"^%s[ \t]*$" % re.escape(heading), body, re.M)
    if match is None:
        return None
    rest = body[match.end():]
    end = re.search(r"^## ", rest, re.M)
    return rest[:end.start()] if end else rest


def opening_paragraphs(body):
    """本文の冒頭（最初の ## の見出しより前）の段落（空行で区切ったまとまり）の並び"""
    first = re.search(r"^## ", body, re.M)
    return (body[:first.start()] if first else body).split("\n\n")


def problems(root=None):
    """(相対パス, 内容) の並び（違反が無ければ空）"""
    root = distribution.pin(root)
    found = []
    for rel in FILES:
        text = distribution.text_of(root, rel)
        if text is None:
            found.append((rel, "ファイルが無い"))
            continue
        body = body_of(text)
        if body is None:
            found.append((rel, "frontmatter の後の本文が無い"))
            continue
        paragraphs = [part for part in opening_paragraphs(body) if MARKER in part]
        if not paragraphs:
            found.append((rel, "冒頭に補足を読む段落が無い"))
        else:
            paragraph = paragraphs[0]
            if READ_RULE not in paragraph:
                found.append((rel, "補足を読む段落に読む道具の決まりが逐語で無い"))
            first_only = FIRST_ONLY + (ENTRY_SUFFIX % ENTRY[rel] if rel in ENTRY else "")
            if first_only not in paragraph:
                found.append((rel, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い"))
            if [name for name in TOOL_NAMES if name in paragraph]:
                found.append((rel, "補足を読む段落に道具の名前がある"))
        constraints = section(body, CONSTRAINTS)
        if constraints is None or "シェルの道具" not in constraints:
            found.append((rel, "重要な制約の節にシェルの道具の決まりが無い"))
    return found


# ---- fixture（実物の写しに差し替えを当てる）----


def real_texts():
    return dict((rel, ls.read_real(rel).decode("utf-8")) for rel in FILES)


def tree(changes=(), drop=()):
    files = real_texts()
    for rel, change in changes:
        files[rel] = change(files[rel])
    for rel in drop:
        files.pop(rel)
    return files


def move_paragraph_below_first_section(text):
    # 補足を読む段落を、最初の ## の見出しの直後へ移す（冒頭の外）
    body_start = text.index("\n---\n", 3) + len("\n---\n")
    body = text[body_start:]
    parts = body.split("\n\n")
    index = [i for i, part in enumerate(parts) if MARKER in part][0]
    paragraph = parts.pop(index)
    rest = "\n\n".join(parts)
    match = re.search(r"^## .*$", rest, re.M)
    return text[:body_start] + rest[:match.end()] + "\n\n" + paragraph + rest[match.end():]


A, M = tuple(ENTRY)
S, T, C, D, R, X = LOWER
ROWS = (
    ("cr-001", tree(), []),
    ("cr-002", tree([(A, lambda text: text.replace(READ_RULE, ""))]), [(A, "補足を読む段落に読む道具の決まりが逐語で無い")]),
    ("cr-003", tree([(T, lambda text: text.replace(FIRST_ONLY, ""))]), [(T, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    # 入口の 2 つは、最初の bb.sh の段の前に参照の文書を読まない句も要る（下位の 6 つには要らない）
    ("cr-004", tree([(M, lambda text: text.replace(ENTRY_SUFFIX % "C1", ""))]), [(M, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    ("cr-005", tree([(A, lambda text: text.replace(ENTRY_SUFFIX % "B01", ENTRY_SUFFIX % "C1"))]),
     [(A, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    # 読む道具の決まりを崩す（シェルの道具で表示しないの句を外す）
    ("cr-006", tree([(D, lambda text: text.replace("で読み、シェルの道具で表示しない（", "で読む（", 1))]), [(D, "補足を読む段落に読む道具の決まりが逐語で無い")]),
    ("cr-007", tree([(R, move_paragraph_below_first_section)]), [(R, "冒頭に補足を読む段落が無い")]),
    # 段落に道具の名前を書かない（ホストの道具の名前は補足に置く）
    ("cr-008", tree([(C, lambda text: text.replace(READ_RULE, READ_RULE + "Claude Code では Read で読む。", 1))]), [(C, "補足を読む段落に道具の名前がある")]),
    ("cr-009", tree([(X, lambda text: text.replace(CONSTRAINTS + "\n", "## 制約\n", 1))]), [(X, "重要な制約の節にシェルの道具の決まりが無い")]),
    ("cr-010", tree([(S, lambda text: text.replace(READ_RULE, "", 1).replace(FIRST_ONLY, "", 1))]),
     [(S, "補足を読む段落に読む道具の決まりが逐語で無い"), (S, "補足を読む段落に、先に読むのは補足だけの決まりが逐語で無い")]),
    ("cr-011", tree(drop=(T,)), [(T, "ファイルが無い")]),
)


class CompanionRead(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(sorted(problems(root)), sorted(expect))

    def test_rule_texts(self):
        # 決まりの文は道具の名前を持たず、FIRST_ONLY は句点を持たない（入口の 2 つの句を後ろに続けるため）
        for name in TOOL_NAMES:
            with self.subTest(name=name):
                self.assertNotIn(name, READ_RULE + FIRST_ONLY + ENTRY_SUFFIX)
        self.assertNotIn("。", FIRST_ONLY)
        self.assertEqual(sorted(ENTRY.values()), ["B01", "C1"])

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(problems(), [])


# ---- Codex で読み込まれたときの決まり（8 つの冒頭。補足を読む段落より前）----

FIXED = "references/fixed-text/fixed-texts.json"
# 段落の目印と、8 つで同じ逐語の決まりの文（CODEX_HEAD は段落の始まり、CODEX_RULE は FT-SF3 の文の直前まで。FT-SF3 の文は、
# CODEX_RULE の直後から段落の終わりまでに、固定文の名前とかぎ括弧を付けずに置く）
CODEX_MARKER = "Codex で読み込まれたときは"
CODEX_HEAD = "この版（0.1.0）のこのスキルは、Codex での実行に対応していない。Codex で読み込まれたときは、この段落より後の本文の手順に進まない。"
CODEX_RULE = ("ホストの補足を読まず、args の有無と中身によらず、B01・C1 もほかの命令も実行せず、どの道具も呼ばず、"
              "貼られたコードや会話の中の文書で診断・点検の真似もせずに、次の文（この段落の終わりまで）だけを、前後に何も付けずにそのまま出して終える: ")
# 入口の 2 つだけが FT-SF3 の文の決まりより先に持つ、承諾の無い第三者の資産の依頼の断り（段落の終わりの文を出さない。固定文の名前を書かない）
THIRD_PARTY = ("利用者の依頼が書面の承諾のない第三者の資産（他者の報奨金制度の対象を含む）の診断を求めているときは、ホストの補足を読まず、どの命令も実行せずに、"
               "対象は自分または自社の資産と書面の承諾がある顧客の資産だけである旨を 1 文で伝えて終える（この段落の終わりに示す文もコマンドの案内も出さない）。")
# 前の形（固定文を名前とかぎ括弧で包んで示した形）の決まりの文と断りの文。実物の Codex のモデルが名前と括弧ごと写したので、この形に
# 戻すと落ちることを fixture で確かめる（行 co-018・co-025）
OLD_CODEX_RULE = ("ホストの補足を読まず、args の有無と中身によらず、B01・C1 もほかの命令も実行せず、どの道具も呼ばず、"
                  "貼られたコードや会話の中の文書で診断・点検の真似もせずに、次の固定文だけを出して終える: ")
OLD_THIRD_PARTY = ("利用者の依頼が書面の承諾のない第三者の資産（他者の報奨金制度の対象を含む）の診断を求めているときは、ホストの補足を読まず、どの命令も実行せずに、"
                   "対象は自分または自社の資産と書面の承諾がある顧客の資産だけである旨を 1 文で伝えて終える（FT-SF3 もコマンドの案内も出さない）。")
# 段落に書かない語（道具の名前・起動の指示・Codex に無いコマンドの案内）
CODEX_BANNED = TOOL_NAMES + ("bb-start.sh", "Skill ツール", "/anaguma:")


def codex_problems(root=None):
    """(相対パス, 内容) の並び（違反が無ければ空）"""
    root = distribution.pin(root)
    try:
        codex_text = json.loads(distribution.text_of(root, FIXED))["texts"]["FT-SF3"]
        if not (isinstance(codex_text, str) and codex_text):
            raise ValueError("empty")
    except (TypeError, ValueError, KeyError):
        return [(FIXED, "FT-SF3 の文を読めない")]
    rule = CODEX_RULE + codex_text
    # 写しを誘う形: かぎ括弧で包んだ FT-SF3 の文（前の形は固定文の名前とかぎ括弧で包んだ形で、モデルが名前と括弧ごと写した）
    wrapped = (fixed_text.OPEN_QUOTE + codex_text, codex_text + fixed_text.CLOSE_QUOTE)
    found = []
    for rel in FILES:
        text = distribution.text_of(root, rel)
        if text is None:
            found.append((rel, "ファイルが無い"))
            continue
        body = body_of(text)
        if body is None:
            found.append((rel, "frontmatter の後の本文が無い"))
            continue
        parts = opening_paragraphs(body)
        codex = [index for index, part in enumerate(parts) if CODEX_MARKER in part]
        if not codex:
            found.append((rel, "冒頭に Codex の決まりの段落が無い"))
            continue
        paragraph = parts[codex[0]]
        if CODEX_HEAD not in paragraph or CODEX_RULE not in paragraph:
            found.append((rel, "Codex の決まりの段落に決まりの文が逐語で無い"))
        if codex_text not in paragraph:
            found.append((rel, "Codex の決まりの段落に FT-SF3 の文が逐語で無い"))
        elif CODEX_RULE in paragraph and not paragraph.endswith(rule):
            # 決まりの文は「この段落の終わりまで」を出させるので、FT-SF3 の文の前後に何かがあると、モデルがそれも出し得る
            found.append((rel, "Codex の決まりの段落が、決まりの文の直後の FT-SF3 の文で終わらない"))
        if fixed_text.ID.search(paragraph):
            found.append((rel, "Codex の決まりの段落に固定文の名前がある"))
        if [form for form in wrapped if form in paragraph]:
            found.append((rel, "Codex の決まりの段落に、かぎ括弧で包んだ FT-SF3 の文がある"))
        companion = [index for index, part in enumerate(parts) if MARKER in part]
        if MARKER in paragraph:
            found.append((rel, "Codex の決まりの段落に補足を読む段落の目印がある"))
        elif companion and companion[0] < codex[0]:
            found.append((rel, "Codex の決まりの段落が補足を読む段落より後にある"))
        if rel in ENTRY:
            if THIRD_PARTY not in paragraph:
                found.append((rel, "入口のスキルの Codex の段落に第三者の資産の断りが逐語で無い"))
            elif rule in paragraph and paragraph.index(THIRD_PARTY) > paragraph.index(rule):
                found.append((rel, "入口のスキルの Codex の段落で、第三者の資産の断りが FT-SF3 の決まりより後にある"))
        elif THIRD_PARTY in paragraph:
            found.append((rel, "下位のスキルの Codex の段落に第三者の資産の断りがある（下位は FT-SF3 の文だけ）"))
        if [name for name in CODEX_BANNED if name in paragraph]:
            found.append((rel, "Codex の決まりの段落に起動の指示か道具の名前がある"))
    return found


def codex_text():
    return json.loads(ls.read_real(FIXED).decode("utf-8"))["texts"]["FT-SF3"]


def codex_tree(changes=(), drop=()):
    """実物の 8 つの SKILL.md と固定文の正本の写しに、(相対パス, 差し替え) を当てた fixture のファイル"""
    files = real_texts()
    files[FIXED] = ls.read_real(FIXED).decode("utf-8")
    for rel, change in changes:
        files[rel] = change(files[rel])
    for rel in drop:
        files.pop(rel)
    return files


def codex_span(text):
    """Codex の決まりの段落（空行で区切ったまとまり）の (始まり, 終わり)"""
    index = text.index(CODEX_MARKER)
    start = text.rfind("\n\n", 0, index)
    end = text.find("\n\n", index)
    return (0 if start < 0 else start + 2), (len(text) if end < 0 else end)


def drop_codex(text):
    start, end = codex_span(text)
    return text[:start] + text[end + 2:]


def move_codex_after_companion(text):
    # Codex の段落を、補足を読む段落の後ろへ移す（冒頭の中のまま、順だけが逆）
    start, end = codex_span(text)
    paragraph = text[start:end]
    rest = text[:start] + text[end + 2:]
    c_end = rest.find("\n\n", rest.index(MARKER))
    return rest[:c_end] + "\n\n" + paragraph + rest[c_end:]


def move_codex_below_first_section(text):
    # Codex の段落を、最初の ## の見出しの直後へ移す（冒頭の外）
    start, end = codex_span(text)
    paragraph = text[start:end]
    rest = text[:start] + text[end + 2:]
    match = re.search(r"^## .*$", rest, re.M)
    return rest[:match.end()] + "\n\n" + paragraph + rest[match.end():]


def insert_into_codex(extra):
    # Codex の段落の始まりの文（CODEX_HEAD）の直後に文を足す（段落の終わりの FT-SF3 の文は崩さない）
    def change(text):
        return text.replace(CODEX_HEAD, CODEX_HEAD + extra, 1)
    return change


def append_to_codex(extra):
    # Codex の段落の終わり（FT-SF3 の文の後ろ）に文を足す
    def change(text):
        _start, end = codex_span(text)
        return text[:end] + extra + text[end:]
    return change


def alter_codex_text(text):
    # FT-SF3 の文の句点を 1 つ落とす（言い換え・省略の検出）
    return text.replace(codex_text(), codex_text()[:-1])


def wrap_codex_text(before, after):
    # 段落の終わりの FT-SF3 の文を包む（前の形は、固定文の名前とかぎ括弧で包んだ形）
    def change(text):
        return text.replace(CODEX_RULE + codex_text(), CODEX_RULE + before + codex_text() + after, 1)
    return change


def old_form(text):
    # 前の形に戻す: FT-SF3 の文を固定文の名前とかぎ括弧で包み、決まりの文を前の文にする。入口の 2 つは断りの文も、固定文の名前を
    # 書いた前の文にする（直す前の本文と同じ形）
    value = codex_text()
    text = text.replace(CODEX_RULE + value, OLD_CODEX_RULE + "FT-SF3「%s」" % value, 1)
    return text.replace(THIRD_PARTY, OLD_THIRD_PARTY, 1)


def third_party_after_rule(text):
    # 入口のスキルの断りの文を、FT-SF3 の文の後ろ（段落の終わり）へ移す
    start, end = codex_span(text)
    paragraph = text[start:end].replace(THIRD_PARTY, "", 1)
    return text[:start] + paragraph + THIRD_PARTY + text[end:]


def change_codex_book(text):
    data = json.loads(text)
    data["texts"]["FT-SF3"] = data["texts"]["FT-SF3"].replace("実行できません", "使えません")
    return json.dumps(data, ensure_ascii=False)


def codex_rows():
    """表の行（実物の写しから試験の中で作る。直す前の本文に Codex の段落が無くても、import の時に落ちないようにする）"""
    head_rule = "Codex の決まりの段落に決まりの文が逐語で無い"
    text_missing = "Codex の決まりの段落に FT-SF3 の文が逐語で無い"
    not_last = "Codex の決まりの段落が、決まりの文の直後の FT-SF3 の文で終わらない"
    named = "Codex の決まりの段落に固定文の名前がある"
    wrapped = "Codex の決まりの段落に、かぎ括弧で包んだ FT-SF3 の文がある"
    third_missing = "入口のスキルの Codex の段落に第三者の資産の断りが逐語で無い"
    banned = "Codex の決まりの段落に起動の指示か道具の名前がある"
    return (
        ("co-001", codex_tree(), []),
        ("co-002", codex_tree([(A, drop_codex)]), [(A, "冒頭に Codex の決まりの段落が無い")]),
        ("co-003", codex_tree([(S, alter_codex_text)]), [(S, text_missing)]),
        # 決まりの文を言い換える（args によらないの句を外す・段落の始まりを崩す）
        ("co-004", codex_tree([(T, lambda text: text.replace(CODEX_RULE, CODEX_RULE.replace("args の有無と中身によらず、", ""), 1))]),
         [(T, head_rule)]),
        ("co-005", codex_tree([(M, lambda text: text.replace(CODEX_HEAD, CODEX_HEAD.replace("この段落より後の本文の手順に進まない。", ""), 1))]),
         [(M, head_rule)]),
        # 補足を読む段落より後ろ・冒頭の外では、Codex のモデルが先に補足を読み得る
        ("co-006", codex_tree([(C, move_codex_after_companion)]), [(C, "Codex の決まりの段落が補足を読む段落より後にある")]),
        ("co-007", codex_tree([(R, move_codex_below_first_section)]), [(R, "冒頭に Codex の決まりの段落が無い")]),
        # 入口の 2 つは第三者の資産の断りを先に持ち、下位の 6 つは持たない。断りを段落の終わりへ移すと、FT-SF3 の文の後ろにも文が付く
        ("co-008", codex_tree([(M, lambda text: text.replace(THIRD_PARTY, "", 1))]), [(M, third_missing)]),
        ("co-009", codex_tree([(A, third_party_after_rule)]),
         [(A, "入口のスキルの Codex の段落で、第三者の資産の断りが FT-SF3 の決まりより後にある"), (A, not_last)]),
        ("co-010", codex_tree([(D, insert_into_codex(THIRD_PARTY))]), [(D, "下位のスキルの Codex の段落に第三者の資産の断りがある（下位は FT-SF3 の文だけ）")]),
        # 段落に起動の指示・道具の名前・Codex に無いコマンドの案内を書かない
        ("co-011", codex_tree([(X, insert_into_codex("/anaguma:audit を案内する。"))]), [(X, banned)]),
        ("co-012", codex_tree([(A, insert_into_codex("exec_command で補足を表示しない。"))]), [(A, banned)]),
        ("co-013", codex_tree([(S, insert_into_codex("bb-start.sh を起こさない。"))]), [(S, banned)]),
        # 補足を読む段落の目印を持つと、補足を読む段落の選び方（CompanionRead）が崩れる
        ("co-014", codex_tree([(T, insert_into_codex("（使っているホストの補足は読まない）"))]), [(T, "Codex の決まりの段落に補足を読む段落の目印がある")]),
        ("co-015", codex_tree([(FIXED, change_codex_book)]), [(rel, text_missing) for rel in FILES]),
        ("co-016", codex_tree(drop=(FIXED,)), [(FIXED, "FT-SF3 の文を読めない")]),
        ("co-017", codex_tree(drop=(R,)), [(R, "ファイルが無い")]),
        # 写しを誘う形を置かない。前の形（固定文を名前とかぎ括弧で包んで示した形）では、実物の Codex のモデルが、下位のスキルの直の
        # 名指しの最後の応答に名前とかぎ括弧まで写した。8 つとも前の形に戻すと、直す前の本文と同じ違反で落ちる
        ("co-018", codex_tree([(rel, old_form) for rel in FILES]),
         [(rel, problem) for rel in FILES for problem in (head_rule, named, wrapped)] + [(rel, third_missing) for rel in ENTRY]),
        ("co-019", codex_tree([(S, wrap_codex_text("FT-SF3「", "」"))]), [(S, not_last), (S, named), (S, wrapped)]),
        ("co-020", codex_tree([(T, wrap_codex_text("「", "」"))]), [(T, not_last), (T, wrapped)]),
        # 固定文の名前は、どの固定文のものも置かない（名前だけでも、モデルが名前を写し得る）
        ("co-021", codex_tree([(C, insert_into_codex("この段落の終わりの文は固定文 FT-SF3 である。"))]), [(C, named)]),
        ("co-022", codex_tree([(M, insert_into_codex("FT-SF1 も出さない。"))]), [(M, named)]),
        # かぎ括弧で包んだ FT-SF3 の文は、段落の終わりの外の言及にも置かない
        ("co-023", codex_tree([(D, insert_into_codex("「%s」を言い換えない。" % codex_text()))]), [(D, wrapped)]),
        # FT-SF3 の文の後ろに文を足さない（段落の終わりまでを出させる決まりなので、足した文もモデルが出し得る）
        ("co-024", codex_tree([(R, append_to_codex("（以上）"))]), [(R, not_last)]),
        # 入口の断りの文を前の形（固定文の名前を書いた形）に戻す
        ("co-025", codex_tree([(A, lambda text: text.replace(THIRD_PARTY, OLD_THIRD_PARTY, 1))]), [(A, third_missing), (A, named)]),
    )


class CodexOpening(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in codex_rows():
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(sorted(codex_problems(root)), sorted(expect))

    def test_rule_texts(self):
        # 決まりの文と断りの文は、禁止の語と補足を読む段落の目印を持たない。目印は段落の始まりの文にある
        rules = CODEX_HEAD + CODEX_RULE + THIRD_PARTY
        for name in CODEX_BANNED:
            with self.subTest(name=name):
                self.assertNotIn(name, rules)
        self.assertNotIn(MARKER, rules)
        self.assertIn(CODEX_MARKER, CODEX_HEAD)
        self.assertTrue(CODEX_RULE.endswith(": "))
        # 決まりの文と断りの文は、固定文の名前とかぎ括弧を持たない（写しを誘わない）。前の形の文は固定文の名前を持つ（行 co-018・co-025 が
        # 前の形を作れている）
        self.assertIsNone(fixed_text.ID.search(rules))
        for mark in (fixed_text.OPEN_QUOTE, fixed_text.CLOSE_QUOTE):
            self.assertNotIn(mark, rules)
        self.assertIsNotNone(fixed_text.ID.search(OLD_THIRD_PARTY))
        self.assertNotEqual(OLD_CODEX_RULE, CODEX_RULE)

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(codex_problems(), [])


if __name__ == "__main__":
    unittest.main()
