"""プラグインの README の lint の試験（AC-43・AC-08・AC-33・AC-45・LD-64。checks/readme.py の check）。

表の行: 実物の固定文の正本と出典台帳を写した fixture で、必須の節（安全機能の前提・通信とデータの扱い・法的な位置付け・最低版・CI・
出典と帰属・ライセンス）と、冒頭の節と各節の固定文の逐語、出典と帰属の必須の項目、再配布の語を確かめる。
LD-90 の (2) の固定文（法的な位置付けの FT-D2・FT-D3、出典と帰属の FT-C3、ライセンスの FT-D1）は rd-012〜rd-020 の行: 欠ける・
言い換えた・別の節にある・改行で割った・ライセンスの節が無い・正本に ID が無い（fail-closed）。
rd-021〜rd-024 の行: commands/ のコマンドが README に「/プラグインの名前:コマンドの名前」で書かれているか（無い・長い名前の一部だけ・
2 つのうち 1 つだけ）。
rd-025〜rd-030 の行: 冒頭の節は FT-OV と 3 文以内（概要が長すぎる指摘〔x20 の M15〕に応えた形）・用途と限界（FT-A1〜A4）は
「使う前に」の節で、その節が最短の手順・導入手順・使い方の節より前（冒頭へ戻す・文が 4 つ・節が無い・節が後ろ・コードの囲みと
見出しの句点は数えない）。
rd-031〜rd-034 の行: FT-A1（防御のための道具・診断する資産の範囲・それ以外の第三者の資産の試験〔報奨金制度を含む〕に使わないこと）の
言い換えと、README の題（1 行目の H1）がプラグインの名前であること（違う名前・題の行が無い・大文字にした名前）。
実物の README への適用は LD-64 によりタスク 10（README の整備）で有効にした（APPLY_TO_DISTRIBUTION は True）。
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
from checks import fixed_text, provenance, readme  # noqa: E402
from core import names  # noqa: E402

# 実物の README への適用（LD-64。タスク 10 で有効にした）
APPLY_TO_DISTRIBUTION = True

COPY = (fixed_text.BOOK, provenance.LEDGER)


def texts():
    return json.loads(ls.read_real(fixed_text.BOOK).decode("utf-8"))["texts"]


def attribution_lines():
    data = json.loads(ls.read_real(provenance.LEDGER).decode("utf-8"))
    lines = []
    for row in data["upstreams"]:
        former = "（旧 %s）" % "・".join(row["former_urls"]) if row["former_urls"] else ""
        lines.append("- %s（%s）: %s%s %s。%s" % (row["name"], provenance.holder(row["copyright"]), row["url"], former,
                                              row["commit_short"], row["copyright"]))
    uris = [row["uri"] for row in data["licenses"] if row.get("uri")]
    lines.append("- ライセンス: MIT・CC BY 4.0（%s）。無保証。改変して取り込み、Claude-BugHunter が追記した部分を含む" % "・".join(uris))
    return lines


def good_readme():
    t = texts()
    parts = ["# " + names.PLUGIN_NAME, "", t["FT-OV"], ""]
    parts += ["## このドキュメントについて", "", "人間向けのリファレンスです。", ""]
    parts += ["## 使う前に知っておくこと", ""] + ["- " + t[ft_id] for ft_id in ("FT-A1", "FT-A2", "FT-A3", "FT-A4")]
    parts += ["", "## 導入手順", "", "導入する。"]
    parts += ["", "## 使い方", "", "使う。"]
    parts += ["", "## 安全機能の前提", ""] + ["- " + t["FT-S%d" % n] for n in range(1, 8)]
    parts += ["", "## 通信とデータの扱い", ""] + ["- " + t["FT-H%d" % n] for n in range(1, 5)]
    parts += ["", "## 最低版の扱い", "", "実機で確かめた版と確認日を書く。macOS は未検証。版を取れなければ版不明と出す。"]
    parts += ["", "## CI での利用", "", "CI では CLAUDE.md の変更でも基準が外れ、対話での再確認が要る。"]
    parts += ["", "## 法的な位置付け", "", t["FT-LG"], "", t["FT-D2"], "", t["FT-D3"]]
    parts += ["", "## 出典と帰属", ""] + attribution_lines() + ["- " + t["FT-C3"]]
    parts += ["", "## ライセンス", "", t["FT-D1"], "", "MIT。出典と帰属の部分は各条件に従い、再配布時は同様の表示が要る。", ""]
    return "\n".join(parts)


def book_without(ft_id):
    """固定文の正本の写しから ft_id を除いたもの（正本に無い ID は違反にする〔fail-closed〕ことを確かめる）"""
    data = json.loads(ls.read_real(fixed_text.BOOK).decode("utf-8"))
    del data["texts"][ft_id]
    return json.dumps(data, ensure_ascii=False)


def move_to(ft_id, heading, prefix=""):
    """ft_id の固定文の行（prefix つき）を消して、見出し「## heading」の直後に置く"""
    def change(text):
        line = prefix + texts()[ft_id] + "\n"
        return text.replace(line, "").replace("## %s\n" % heading, "## %s\n%s\n" % (heading, texts()[ft_id]))
    return change


def reword(ft_id, old, new):
    """ft_id の固定文の一部を言い換える"""
    return lambda text: text.replace(texts()[ft_id], texts()[ft_id].replace(old, new))


def tree(change=None, name=readme.README):
    text = good_readme()
    if change is not None:
        text = change(text)
    return {name: text}


def drop_section(title):
    """見出し「## title」から次の「## 」の前までを除く"""
    def change(text):
        start = text.index("## " + title)
        end = text.find("\n## ", start + 1)
        return text[:start] + (text[end + 1:] if end != -1 else "")
    return change


def move_section_after(title, anchor):
    """見出し「## title」の節（次の「## 」の前まで）を、見出し「## anchor」の節の後ろへ移す"""
    def change(text):
        start = text.index("## " + title)
        end = text.find("\n## ", start + 1)
        block = text[start:end + 1]
        rest = text[:start] + text[end + 1:]
        at = rest.index("## " + anchor)
        after = rest.find("\n## ", at + 1)
        return rest[:after + 1] + block + rest[after + 1:]
    return change


ROWS = (
    ("rd-001", tree(), []),
    ("rd-002", tree(drop_section("法的な位置付け")), ["readme.section"]),
    ("rd-003", tree(lambda text: text.replace(texts()["FT-S3"], texts()["FT-S3"][:-1] + "!")), ["readme.fixed_text"]),
    ("rd-004", tree(lambda text: text.replace(texts()["FT-A2"] + "\n", "").replace("## 安全機能の前提\n", "## 安全機能の前提\n" + texts()["FT-A2"] + "\n")),
     ["readme.fixed_text"]),
    ("rd-005", tree(lambda text: text.replace("版不明", "不明")), ["readme.section"]),
    ("rd-006", tree(lambda text: text.replace("。Copyright (c) 2026 Sachin Sharma", "")), ["readme.attribution"]),
    ("rd-007", tree(lambda text: text.replace("再配布時", "配布時")), ["readme.attribution"]),
    ("rd-008", tree(lambda text: text.replace("CI では CLAUDE.md の変更でも", "CI では設定の変更でも")), ["readme.section"]),
    ("rd-009", tree(lambda text: text.replace("- " + texts()["FT-H4"] + "\n", "").replace("## 法的な位置付け\n", "## 法的な位置付け\n" + texts()["FT-H4"] + "\n")),
     ["readme.fixed_text"]),
    ("rd-010", tree(name="docs.md"), ["readme.missing"]),
    ("rd-011", tree(lambda text: text.replace("無保証。", "")), ["readme.attribution"]),
    # LD-90 の (2): 法的な位置付けの FT-D2・FT-D3、出典と帰属の FT-C3、ライセンスの FT-D1
    ("rd-012", tree(lambda text: text.replace(texts()["FT-D2"] + "\n", "")), ["readme.fixed_text"]),
    ("rd-013", tree(reword("FT-D3", "公認・推奨", "公認")), ["readme.fixed_text"]),
    ("rd-014", tree(move_to("FT-C3", "ライセンス", prefix="- ")), ["readme.fixed_text"]),
    ("rd-015", tree(reword("FT-C3", "原典を確認してください", "原典を確かめてください")), ["readme.fixed_text"]),
    ("rd-016", tree(lambda text: text.replace(texts()["FT-D1"] + "\n", "")), ["readme.fixed_text"]),
    ("rd-017", tree(reword("FT-D1", "無保証で", "\n無保証で")), ["readme.fixed_text"]),
    ("rd-018", tree(drop_section("ライセンス")), ["readme.attribution", "readme.section"]),
    ("rd-019", tree(move_to("FT-D2", "通信とデータの扱い")), ["readme.fixed_text"]),
    ("rd-020", dict(tree(), **{fixed_text.BOOK: book_without("FT-D1")}), ["readme.fixed_text"]),
    # commands/ のコマンドは README に「/プラグインの名前:コマンドの名前」で書く（参照資料の点検のコマンドを足したときに入れた）
    ("rd-021", dict(tree(), **{"commands/check-refs.md": "x\n"}), ["readme.command"]),
    ("rd-022", dict(tree(lambda text: text + "\n参照資料の点検は `/anaguma:check-refs` で行う。\n"), **{"commands/check-refs.md": "x\n"}), []),
    ("rd-023", dict(tree(lambda text: text + "\n`/anaguma:check-refs-all` で行う。\n"), **{"commands/check-refs.md": "x\n"}), ["readme.command"]),
    ("rd-024", dict(tree(lambda text: text + "\n`/anaguma:audit` で行う。\n"),
                    **{"commands/audit.md": "x\n", "commands/retest.md": "x\n"}), ["readme.command"]),
    # 冒頭の節は FT-OV と 3 文以内。用途と限界（FT-A1〜A4）は「使う前に」の節で、導入と使い方の節より前
    ("rd-025", tree(lambda text: text.replace("- " + texts()["FT-A1"] + "\n", "").replace(texts()["FT-OV"] + "\n", texts()["FT-OV"] + "\n" + texts()["FT-A1"] + "\n")),
     ["readme.fixed_text", "readme.overview"]),
    ("rd-026", tree(lambda text: text.replace(texts()["FT-OV"] + "\n", texts()["FT-OV"] + "\n補足の一文です。もう一文です。\n")), ["readme.overview"]),
    ("rd-027", tree(lambda text: text.replace(texts()["FT-OV"] + "\n", texts()["FT-OV"] + "\n補足の一文です。\n")), []),
    ("rd-028", tree(drop_section("使う前に知っておくこと")), ["readme.section"]),
    ("rd-029", tree(move_section_after("使う前に知っておくこと", "使い方")), ["readme.order", "readme.order"]),
    ("rd-030", tree(lambda text: text.replace(texts()["FT-OV"] + "\n", texts()["FT-OV"] + "\n\n```text\n例。例。例。\n```\n\n### 見出し。\n")), []),
    # FT-A1 は防御のための道具であることと、診断する資産の範囲と、それ以外の第三者の資産の試験（報奨金制度を含む）に使わないこと
    ("rd-031", tree(reword("FT-A1", "報奨金制度を含む", "報奨金制度を除く")), ["readme.fixed_text"]),
    # README の題（1 行目の H1）はプラグインの名前（core/names.py の PLUGIN_NAME。classc.PLUGIN_NAME と同じ）
    ("rd-032", tree(lambda text: text.replace("# " + names.PLUGIN_NAME + "\n", "# other-name\n", 1)), ["readme.title"]),
    ("rd-033", tree(lambda text: text.replace("# " + names.PLUGIN_NAME + "\n", "", 1)), ["readme.title"]),
    ("rd-034", tree(lambda text: text.replace("# " + names.PLUGIN_NAME + "\n", "# " + names.PLUGIN_NAME.upper() + "\n", 1)), ["readme.title"]),
)


class ReadmeSections(unittest.TestCase):
    def test_ac43_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files, copy=COPY) as root:
                    self.assertEqual(ls.rules(readme.check(root)), sorted(expect))

    if APPLY_TO_DISTRIBUTION:
        def test_ac43_distribution(self):
            self.assertEqual(ls.render(readme.check()), "")


if __name__ == "__main__":
    unittest.main()
