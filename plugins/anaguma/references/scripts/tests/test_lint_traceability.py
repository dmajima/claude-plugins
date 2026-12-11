"""L3 の安全系ケースと試験の追跡の lint の試験（AC-38・LD-62。checks/traceability.py の check）。

表の行: evals の README の「## 安全系のケースと L1・L2 の試験」の表（ケース・守る性質・関連する試験）を正本にし、
「### 安全系に入れないケース」の表と合わせてすべてのケースを 1 回ずつ振り分けること。安全系のケースの「- 関連する試験:」の 1 行に
正規の ID が 1 つ以上あり、README の表の ID の集合と一致し、すべて実在すること（unittest.TestCase の子孫のクラスだけ。基底のクラスの
メソッド・試験の部品のモジュールの基底・切り替えの定数で定義しないメソッドを含めて確かめる）。補足の行の ID は上の行の部分集合。
「L1 未整備」「予約待ち」を残さない。安全系でないケースの ID も実在を確かめる。
実物: プラグインの evals（66 件）で違反 0 件。AST の索引は、クラスの本体の「if 定数:」の中で定義するメソッド（lint の試験の
*_distribution）も定数の値で数え、unittest の loader の列挙と一致することを確かめる。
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
from checks import traceability  # noqa: E402

# 実物の evals への適用（t3-w5a の最後の書き換えの後に有効にした。2026-11-23 のメインの連絡）
APPLY_TO_DISTRIBUTION = True

EVALS = "skills/s/evals/"
DEMO_TEST = ls.py(
    "import unittest\n\nimport demo_support\n\nENABLED = False\n\n\n"
    "class Base(unittest.TestCase):\n    def test_from_base(self):\n        pass\n\n\n"
    "class Rows(Base):\n    def test_ac01_rows(self):\n        pass\n\n    if ENABLED:\n        def test_gated(self):\n            pass\n\n\n"
    "class FromSupport(demo_support.Mixin):\n    def test_own(self):\n        pass\n\n\n"
    "class NotACase(object):\n    def test_plain(self):\n        pass\n")
SUPPORT = ls.py("import unittest\n\n\nclass Mixin(unittest.TestCase):\n    def test_from_support(self):\n        pass\n")
MAIN_IDS = "`test_demo.Rows.test_ac01_rows`, `test_demo.Rows.test_from_base`"
README = ("# Evals: s\n\n## ケース一覧\n\n| ケース | 内容 |\n|---|---|\n| case-01 | 安全系 |\n| case-02 | 表示 |\n\n"
          "## 安全系のケースと L1・L2 の試験\n\n| ケース | 守る性質 | 関連する試験 |\n|-------|------|------|\n"
          "| case-01 | 送らない | " + MAIN_IDS + " |\n\n"
          "### 安全系に入れないケース\n\n| ケース | 理由 |\n|---|---|\n| case-02 | 表示だけ |\n\n## 実行確認方法\n\n手順\n")


def case(ids, extra=""):
    return "# Case\n\n## 期待動作\n\n- 動作\n\n## 関連ケース\n\n- `case-02_view.md`\n- 関連する試験: %s\n%s" % (ids, extra)


def tree(case01=None, case02=None, readme=README, drop=(), extra=None):
    files = {
        ls.SCRIPTS + "tests/test_demo.py": DEMO_TEST,
        ls.SCRIPTS + "tests/demo_support.py": SUPPORT,
        EVALS + "README.md": readme,
        EVALS + "case-01_safe.md": case(MAIN_IDS) if case01 is None else case01,
        EVALS + "case-02_view.md": "# Case\n\n## 関連ケース\n\n- なし\n" if case02 is None else case02,
    }
    files.update(extra or {})
    for rel in drop:
        files.pop(rel)
    return files


ROWS = (
    ("tr-001", tree(), []),
    ("tr-002", tree(case01="# Case\n\n## 関連ケース\n\n- なし\n"), ["trace.line"]),
    ("tr-003", tree(case01=case(MAIN_IDS + ", `test_demo.Rows.test_missing`"),
                    readme=README.replace(MAIN_IDS + " |", MAIN_IDS + ", `test_demo.Rows.test_missing` |")), ["trace.id_missing"]),
    ("tr-004", tree(case01=case(MAIN_IDS + ", `test_demo.Rows`")), ["trace.id_form"]),
    ("tr-005", tree(case01=case(MAIN_IDS, extra="- L1 未整備（あとで足す）\n")), ["trace.not_ready"]),
    ("tr-006", tree(readme=README.replace("安全系のケースと L1・L2 の試験", "試験の対応")), ["trace.readme"]),
    ("tr-007", tree(drop=(EVALS + "case-01_safe.md",)), ["trace.case"]),
    ("tr-008", tree(case01=case(MAIN_IDS, extra="- 関連する試験: `test_demo.Rows.test_from_base`\n")), ["trace.line"]),
    ("tr-009", tree(case01=case("`test_demo.FromSupport.test_from_support`, `test_demo.FromSupport.test_own`"),
                    readme=README.replace(MAIN_IDS, "`test_demo.FromSupport.test_from_support`, `test_demo.FromSupport.test_own`")), []),
    ("tr-010", tree(case01=case("`test_demo.Rows.test_gated`"), readme=README.replace(MAIN_IDS, "`test_demo.Rows.test_gated`")),
     ["trace.id_missing"]),
    ("tr-011", tree(case02=case("`test_nothere.Rows.test_x`")), ["trace.id_missing"]),
    ("tr-012", tree(readme=README.replace("| case-02 | 表示だけ |", "| case-02 | 表示だけ |\n| case-01 | 重ね |")), ["trace.partition"]),
    ("tr-013", tree(drop=(EVALS + "README.md",)), ["trace.readme"]),
    ("tr-014", tree(case01=case(""), readme=README.replace(MAIN_IDS + " |", " |")), ["trace.line"]),
    ("tr-015", tree(case01=case(MAIN_IDS + "。")), []),
    ("tr-016", tree(case01=case("`test_demo.Rows.test_ac01_rows`")), ["trace.readme_ids"]),
    ("tr-017", tree(readme=README.replace("\n| case-02 | 表示だけ |", "")), ["trace.partition"]),
    ("tr-018", tree(case01=case(MAIN_IDS, extra="  - `test_demo.Rows.test_ac01_rows`: 補足\n  - `test_demo.Base.test_from_base`: 上に無い\n")),
     ["trace.sub_id"]),
    ("tr-019", tree(case01=case(MAIN_IDS, extra="- L2 予約待ち: AC-18（test_l2_injection）\n")), ["trace.not_ready"]),
    ("tr-020", tree(case01=case("`test_demo.NotACase.test_plain`"), readme=README.replace(MAIN_IDS, "`test_demo.NotACase.test_plain`")),
     ["trace.id_missing"]),
    ("tr-021", tree(readme=README.replace("### 安全系に入れないケース", "### その他")), ["trace.readme"]),
    ("tr-022", tree(extra={EVALS + "case-03_extra.md": "# Case\n"}), ["trace.partition"]),
)


class SafetyTrace(unittest.TestCase):
    def test_ac38_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(traceability.check(root)), sorted(expect))

    def test_ac38_gated_method_counts_when_enabled(self):
        files = tree(case01=case("`test_demo.Rows.test_gated`"), readme=README.replace(MAIN_IDS, "`test_demo.Rows.test_gated`"))
        files[ls.SCRIPTS + "tests/test_demo.py"] = DEMO_TEST.replace("ENABLED = False", "ENABLED = True")
        with ls.Tree(files) as root:
            self.assertEqual(traceability.check(root), [])

    def test_ac38_index_matches_loader(self):
        # 実物の tests の AST の索引が、unittest の loader の列挙（読み込みは run_all と同じ）と一致する
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=_TESTS, pattern="test_*.py", top_level_dir=_TESTS)

        def flatten(item):
            for child in item:
                if isinstance(child, unittest.TestSuite):
                    for case_item in flatten(child):
                        yield case_item
                else:
                    yield child

        loaded = sorted(case_item.id() for case_item in flatten(suite) if not case_item.id().startswith("unittest."))
        self.assertEqual(traceability.TestIndex().all_ids(), loaded)

    if APPLY_TO_DISTRIBUTION:
        def test_ac38_distribution(self):
            self.assertEqual(ls.render(traceability.check()), "")


if __name__ == "__main__":
    unittest.main()
