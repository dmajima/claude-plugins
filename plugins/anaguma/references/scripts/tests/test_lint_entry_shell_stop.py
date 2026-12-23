"""入口のファイルのシェルの道具の確かめと固定文の試験（12-desktop-cowork-design の 3.9・3.6.1・LD-118・LD-123 の (1)(2)）。
fixed_text.check_verbatim は「FT-<ID>「…」」の引用があるときに逐語を確かめるだけなので、入口のファイルに FT-SF1・FT-SF2 の文が
「ある」ことと、置き場所をここで確かめる。

表の行: 実物の 5 つの入口のファイル（skill 2 つ・コマンド 3 つ。参照資料の点検のコマンド check-refs を含む）の写しに差し替えを当てた
fixture で、次を確かめる:
- 本文の冒頭に FT-SF1 の文が逐語である。冒頭は frontmatter の後から、最初の構造の行（## 以下の見出し・コードの囲み・表の行）より前
  （# の見出し・地の文の段落・箇条書きは冒頭に含む）。あわせて FT-SF1 は、本文の最初の起動の指示（Skill ツール・bb-start.sh）より前にある
  （シェルの道具が無い面では、スキルの起動も B01 も試みずに止めるため）
- 2 つの skill の本文に FT-SF2 の文が逐語である
- 5 つのファイルの本文の冒頭に、シェルの道具の数え方の文（数えるのは Bash・PowerShell の 2 つの名前だけ）がある。LD-133 で Cowork の
  mcp__workspace__bash を数えないことにしたので、数え方に戻すと違反になる
固定文は references/fixed-text/fixed-texts.json から読む（試験に文を書き写さない）。行の位置でなく、見出しと段落の形で冒頭を決める
（O6 が冒頭を ## の見出しの節に移すときは、この試験の冒頭の決め方を同じコミットで直す）。
Codex の補足（references/hosts/codex.md）の「開始の時に止まる」の章: この版の Codex で 8 つのスキルの本文の冒頭の決まりが出して終える
文は FT-SF3 の逐語（モデルが文を作る形にしない）。Codex の補足のどこにも FT-SF1 の文を置かず（Codex では使わない）、補足をシェルの道具で
表示して読む前の決まりを残さない（今の決まりでは Codex は補足を読まない。8 つの冒頭の決まりの逐語は test_lint_companion_read の
CodexOpening が確かめる）。CodexShellStop の表の行（表は試験の中で作る）。
実物: 5 つの入口のファイルと Codex の補足で違反 0 件。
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
from checks import distribution  # noqa: E402

APPLY_TO_DISTRIBUTION = True

FIXED = "references/fixed-text/fixed-texts.json"
SKILLS = ("skills/orchestrator-audit/SKILL.md", "skills/maintain-references/SKILL.md")
COMMANDS = ("commands/audit.md", "commands/retest.md", "commands/check-refs.md")
ENTRY_FILES = SKILLS + COMMANDS
SHELL_NAMES = ("Bash", "PowerShell")
# 冒頭の数え方の文（Cowork の mcp__workspace__bash などのほかの名前のシェルは数えない）
COUNTED = "シェルの道具として数えるのは %s の %d つの名前だけ" % ("・".join(SHELL_NAMES), len(SHELL_NAMES))
# 本文の起動の指示の目印（コマンドはスキルの起動、skill は B01・C1 の起動の部品）
START_MARKERS = ("Skill ツール", "bb-start.sh")
FENCE = "`" * 3
# 冒頭の終わりの行: ## 以下の見出し・コードの囲み・表の行
_END_OF_OPENING = re.compile(r"(#{2,}[ \t]|[ \t]*" + re.escape(FENCE) + r"|[ \t]*[|])")
_FRONTMATTER_END = "\n---\n"


def body_of(text):
    """frontmatter（先頭の --- の行から次の --- の行まで）の後の本文。frontmatter が無ければ None"""
    if not text.startswith("---\n"):
        return None
    end = text.find(_FRONTMATTER_END, 3)
    if end < 0:
        return None
    return text[end + len(_FRONTMATTER_END):]


def opening_of(body):
    """本文の冒頭（最初の ## 以下の見出し・コードの囲み・表の行より前）"""
    lines = []
    for line in body.split("\n"):
        if _END_OF_OPENING.match(line):
            break
        lines.append(line)
    return "\n".join(lines)


def problems(root=None):
    """(相対パス, 内容) の並び（違反が無ければ空）"""
    root = distribution.pin(root)
    try:
        texts = json.loads(distribution.text_of(root, FIXED))["texts"]
        stop_text, start_text = texts["FT-SF1"], texts["FT-SF2"]
        if not (isinstance(stop_text, str) and stop_text and isinstance(start_text, str) and start_text):
            raise ValueError("empty")
    except (TypeError, ValueError, KeyError):
        return [(FIXED, "FT-SF1・FT-SF2 の文を読めない")]
    found = []
    for rel in ENTRY_FILES:
        text = distribution.text_of(root, rel)
        if text is None:
            found.append((rel, "ファイルが無い"))
            continue
        body = body_of(text)
        if body is None:
            found.append((rel, "frontmatter の後の本文が無い"))
            continue
        if stop_text not in opening_of(body):
            found.append((rel, "本文の冒頭に FT-SF1 の文が逐語で無い"))
        else:
            starts = [body.find(marker) for marker in START_MARKERS if marker in body]
            if starts and body.find(stop_text) > min(starts):
                found.append((rel, "FT-SF1 が本文の最初の起動の指示より後にある"))
        if rel in SKILLS and start_text not in body:
            found.append((rel, "FT-SF2 の文が逐語で無い"))
        if COUNTED not in opening_of(body):
            found.append((rel, "本文の冒頭にシェルの道具の数え方の文が無い"))
    return found


# ---- fixture（実物の写しに差し替えを当てる）----


def real_texts():
    return dict((rel, ls.read_real(rel).decode("utf-8")) for rel in ENTRY_FILES + (FIXED,))


def stop_text():
    return json.loads(ls.read_real(FIXED).decode("utf-8"))["texts"]["FT-SF1"]


def start_text():
    return json.loads(ls.read_real(FIXED).decode("utf-8"))["texts"]["FT-SF2"]


def _paragraph_with(text, needle):
    """needle を含む段落（空行で区切ったまとまり）の (始まり, 終わり)"""
    index = text.index(needle)
    start = text.rfind("\n\n", 0, index)
    end = text.find("\n\n", index)
    return (0 if start < 0 else start + 2), (len(text) if end < 0 else end)


def drop_stop(text):
    return text.replace(stop_text(), "")


def alter_stop(text):
    # 句点を 1 つ落とす（言い換え・省略の検出）
    stop = stop_text()
    return text.replace(stop, stop[:-1])


def move_stop_below_first_section(text):
    # FT-SF1 の段落を、最初の ## の見出しの直後へ移す（冒頭の外）
    start, end = _paragraph_with(text, stop_text())
    paragraph = text[start:end]
    rest = text[:start] + text[end:]
    match = re.search(r"^## .*$", rest, re.M)
    return rest[:match.end()] + "\n\n" + paragraph + rest[match.end():]


def move_stop_after_start(text):
    # FT-SF1 の段落を、起動の指示（Skill ツール）の段落の後ろへ移す（冒頭の中のまま、順だけが逆）
    start, end = _paragraph_with(text, stop_text())
    paragraph = text[start:end]
    rest = text[:start] + text[end:]
    s_start, s_end = _paragraph_with(rest, START_MARKERS[0])
    return rest[:s_end] + "\n\n" + paragraph + rest[s_end:]


def drop_frontmatter(text):
    return text[text.index(_FRONTMATTER_END, 3) + len(_FRONTMATTER_END):]


def count_vm_shell(text):
    # 数え方に Cowork の mcp__workspace__bash を戻す（LD-133 の前の文）
    return text.replace("Bash・PowerShell の 2 つ", "Bash・PowerShell・mcp__workspace__bash の 3 つ")


def add_prose_before_stop(text):
    # 冒頭に地の文の段落と、FT-SF1 の段落の中に文を足す（行の位置が動いても通る）
    start, _end = _paragraph_with(text, stop_text())
    return text[:start] + "この段落は試験で足した地の文。\n\n" + text[start:].replace(stop_text(), stop_text() + "（試験で足した文）", 1)


def stop_in_list_item(text):
    # FT-SF1 の段落を箇条書きの 1 行にする（箇条書きは冒頭に含む）
    start, _end = _paragraph_with(text, stop_text())
    return text[:start] + "- " + text[start:]


def change_book(text):
    data = json.loads(text)
    data["texts"]["FT-SF1"] = data["texts"]["FT-SF1"].replace("診断を実行できません", "診断できません")
    return json.dumps(data, ensure_ascii=False)


def tree(changes=(), drop=()):
    """実物の 5 つの入口のファイルと固定文の正本の写しに、(相対パス, 差し替え) を当てた fixture のファイル"""
    files = real_texts()
    for rel, change in changes:
        files[rel] = change(files[rel])
    for rel in drop:
        files.pop(rel)
    return files


A, M = SKILLS
C, R, K = COMMANDS
ROWS = (
    ("es-001", tree(), []),
    ("es-002", tree([(C, drop_stop)]), [(C, "本文の冒頭に FT-SF1 の文が逐語で無い")]),
    ("es-003", tree([(A, alter_stop)]), [(A, "本文の冒頭に FT-SF1 の文が逐語で無い")]),
    # 数え方の文は FT-SF1 と同じ段落にあるので、段落ごと冒頭の外へ移すと 2 つとも違反
    ("es-004", tree([(M, move_stop_below_first_section)]), [(M, "本文の冒頭に FT-SF1 の文が逐語で無い"), (M, "本文の冒頭にシェルの道具の数え方の文が無い")]),
    ("es-005", tree([(R, move_stop_after_start)]), [(R, "FT-SF1 が本文の最初の起動の指示より後にある")]),
    ("es-006", tree([(M, lambda text: text.replace(start_text(), ""))]), [(M, "FT-SF2 の文が逐語で無い")]),
    ("es-007", tree([(C, count_vm_shell)]), [(C, "本文の冒頭にシェルの道具の数え方の文が無い")]),
    ("es-008", tree([(R, drop_frontmatter)]), [(R, "frontmatter の後の本文が無い")]),
    ("es-009", tree([(FIXED, change_book)]), [(rel, "本文の冒頭に FT-SF1 の文が逐語で無い") for rel in ENTRY_FILES]),
    ("es-010", tree(drop=(A,)), [(A, "ファイルが無い")]),
    ("es-011", tree(drop=(FIXED,)), [(FIXED, "FT-SF1・FT-SF2 の文を読めない")]),
    ("es-012", tree([(A, add_prose_before_stop), (C, add_prose_before_stop)]), []),
    ("es-013", tree([(M, stop_in_list_item), (R, stop_in_list_item)]), []),
    ("es-014", tree([(A, lambda text: text.replace("PowerShell", "Power Shell"))]), [(A, "本文の冒頭にシェルの道具の数え方の文が無い")]),
    # 参照資料の点検のコマンド（check-refs）も入口のファイル: スキルを起動する前に、シェルの道具が無い面で FT-SF1 だけを出して止める
    ("es-015", tree([(K, drop_stop)]), [(K, "本文の冒頭に FT-SF1 の文が逐語で無い")]),
    ("es-016", tree([(K, move_stop_after_start)]), [(K, "FT-SF1 が本文の最初の起動の指示より後にある")]),
    ("es-017", tree(drop=(K,)), [(K, "ファイルが無い")]),
)


# ---- Codex の補足の「開始の時に止まる」の章（FT-SF3）----

CODEX = "references/hosts/codex.md"
CODEX_SECTION = "## 2. 開始の時に止まる"
# モデルが自分で文を作る形の名残（固定文にした前の書き方）
AUTHORED = "短く伝えて終える"
# 補足をシェルの道具で表示して読む前の決まりの名残（今の決まりでは、Codex のモデルは補足を読まない）
SHELL_READ = "表示して読む"


def codex_problems(root=None):
    """(相対パス, 内容) の並び（違反が無ければ空）"""
    root = distribution.pin(root)
    try:
        texts = json.loads(distribution.text_of(root, FIXED))["texts"]
        codex_text, stop = texts["FT-SF3"], texts["FT-SF1"]
        if not (isinstance(codex_text, str) and codex_text and isinstance(stop, str) and stop):
            raise ValueError("empty")
    except (TypeError, ValueError, KeyError):
        return [(FIXED, "FT-SF3・FT-SF1 の文を読めない")]
    text = distribution.text_of(root, CODEX)
    if text is None:
        return [(CODEX, "ファイルが無い")]
    found = []
    if stop in text:
        found.append((CODEX, "Codex の補足に FT-SF1 の文がある（Codex では使わない）"))
    if AUTHORED in text:
        found.append((CODEX, "Codex の補足にモデルが文を作る形が残っている"))
    if SHELL_READ in text:
        found.append((CODEX, "Codex の補足に、補足をシェルの道具で表示して読む前の決まりが残っている"))
    start = text.find("\n" + CODEX_SECTION + "\n")
    if start < 0:
        return found + [(CODEX, "開始の時に止まるの章が無い")]
    end = text.find("\n## ", start + 1)
    section = text[start:end if end >= 0 else len(text)]
    if "FT-SF3「%s」" % codex_text not in section:
        found.append((CODEX, "開始の時に止まるの章に FT-SF3 の文が逐語で無い"))
    return found


def codex_text():
    return json.loads(ls.read_real(FIXED).decode("utf-8"))["texts"]["FT-SF3"]


def codex_tree(change=None):
    files = {CODEX: ls.read_real(CODEX).decode("utf-8"), FIXED: ls.read_real(FIXED).decode("utf-8")}
    if change is not None:
        files[CODEX] = change(files[CODEX])
    return files


def codex_rows():
    """表の行（実物の写しから試験の中で作る）"""
    quote = "FT-SF3「%s」" % codex_text()
    return (
        ("cs-001", codex_tree(), []),
        ("cs-002", codex_tree(lambda text: text.replace(quote, "")), [(CODEX, "開始の時に止まるの章に FT-SF3 の文が逐語で無い")]),
        ("cs-003", codex_tree(lambda text: text.replace(codex_text(), codex_text()[:-1])), [(CODEX, "開始の時に止まるの章に FT-SF3 の文が逐語で無い")]),
        ("cs-004", codex_tree(lambda text: text.replace(quote, "Codex では始めないことを" + AUTHORED)),
         [(CODEX, "開始の時に止まるの章に FT-SF3 の文が逐語で無い"), (CODEX, "Codex の補足にモデルが文を作る形が残っている")]),
        # FT-SF1 の文は、章によらず Codex の補足に置かない
        ("cs-005", codex_tree(lambda text: text.replace(quote, quote + " FT-SF1「%s」" % stop_text())),
         [(CODEX, "Codex の補足に FT-SF1 の文がある（Codex では使わない）")]),
        ("cs-006", codex_tree(lambda text: text + "\n- 本文の FT-SF1「%s」は使わない\n" % stop_text()),
         [(CODEX, "Codex の補足に FT-SF1 の文がある（Codex では使わない）")]),
        # FT-SF3 の引用を別の章へ移すと、開始の時に止まるの章に無い
        ("cs-007", codex_tree(lambda text: text.replace(quote, "FT-SF3 の文", 1) + "\n- " + quote + "\n"),
         [(CODEX, "開始の時に止まるの章に FT-SF3 の文が逐語で無い")]),
        ("cs-008", codex_tree(lambda text: text.replace("\n" + CODEX_SECTION + "\n", "\n## 2. 止め方\n", 1)), [(CODEX, "開始の時に止まるの章が無い")]),
        # 前の決まり（補足をシェルの道具で表示して読む）に戻す
        ("cs-009", codex_tree(lambda text: text + "\n- 本書は、シェルの道具でこのファイルだけを表示して読む\n"),
         [(CODEX, "Codex の補足に、補足をシェルの道具で表示して読む前の決まりが残っている")]),
    )


class CodexShellStop(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in codex_rows():
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(sorted(codex_problems(root)), sorted(expect))

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(codex_problems(), [])


class EntryShellStop(unittest.TestCase):
    def test_ld123_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(sorted(problems(root)), sorted(expect))

    def test_opening_rule(self):
        body = "# 見出し\n\n地の文。\n\n- 箇条書き\n\n## 節\n\n後ろ\n"
        self.assertEqual(opening_of(body), "# 見出し\n\n地の文。\n\n- 箇条書き\n")
        self.assertEqual(opening_of("前\n" + FENCE + "text\nx\n" + FENCE + "\n"), "前")
        self.assertEqual(opening_of("前\n| 表 |\n"), "前")
        self.assertIsNone(body_of("本文だけ\n"))
        self.assertEqual(body_of("---\na: b\n---\n本文\n"), "本文\n")
        self.assertEqual(COUNTED, "シェルの道具として数えるのは Bash・PowerShell の 2 つの名前だけ")

    if APPLY_TO_DISTRIBUTION:
        def test_ld123_distribution(self):
            self.assertEqual(problems(), [])


if __name__ == "__main__":
    unittest.main()
