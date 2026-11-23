"""プラグインの README の lint の試験（AC-43・AC-08・AC-33・AC-45・LD-64。checks/readme.py の check）。

表の行: 実物の固定文の正本と出典台帳を写した fixture で、必須の節（安全機能の前提・通信とデータの扱い・法的な位置付け・最低版・CI・
出典と帰属）と、冒頭の節と各節の固定文の逐語、出典と帰属の必須の項目、再配布の語を確かめる。
実物の README への適用は LD-64 によりタスク 10（README の整備）で有効にする（それまで APPLY_TO_DISTRIBUTION は False）。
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

# 実物の README への適用（LD-64。タスク 10 でメインが True にする）
APPLY_TO_DISTRIBUTION = False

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
    parts = ["# bug-bounty", "", t["FT-OV"], ""]
    parts += [t[ft_id] for ft_id in ("FT-A1", "FT-A2", "FT-A3", "FT-A4")]
    parts += ["", "## 安全機能の前提", ""] + ["- " + t["FT-S%d" % n] for n in range(1, 8)]
    parts += ["", "## 通信とデータの扱い", ""] + ["- " + t["FT-H%d" % n] for n in range(1, 5)]
    parts += ["", "## 最低版の扱い", "", "実機で確かめた版と確認日を書く。macOS は未検証。版を取れなければ版不明と出す。"]
    parts += ["", "## CI での利用", "", "CI では CLAUDE.md の変更でも基準が外れ、対話での再確認が要る。"]
    parts += ["", "## 法的な位置付け", "", t["FT-LG"]]
    parts += ["", "## 出典と帰属", ""] + attribution_lines()
    parts += ["", "## ライセンス", "", "MIT。出典と帰属の部分は各条件に従い、再配布時は同様の表示が要る。", ""]
    return "\n".join(parts)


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
