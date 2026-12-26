"""内部の ID の lint の試験（checks/internal_ids.py の check）。

表の行: 決定と取り決めの番号・ユーザーの決定の番号・設計の安全の管理の番号（事案の一覧に無いもの）・レビューの番号・設計の文書の
名前と文書を指す語・作業の担当の名前を、Markdown の本文で見つけること（id-001〜id-025）。配布物の識別子（試験の名前・表のファイル名・
行の ID・ファイル名）と配布物で定義された ID（観点・出典・動的確認のクラス・固定文・段の名前・事案・外部の ID）と、ID に似た別の
綴り（文字コードとハッシュの名前・U+XXXX・版・git の命令・URL の日付）は通すこと（id-026〜id-028）。JSON は文の値と説明の欄の値
だけを見て、鍵と構造の欄の識別子だけの値は通し、読めない JSON は本文のすべてを見ること（id-029〜id-034）。Python は注記・docstring・
表示の文・f 文字列を見て識別子は通し、字句に分けられないソースは本文のすべてを見ること（id-035〜id-040）。シェルは注記と表示の文を
見ること（id-041〜id-043）。試験のフォルダと、見る種類の外のファイルは通すこと（id-044〜id-046）。観測の記録への参照
（記録の名前の綴り）を見つけ、綴りの一部だけは通すこと（id-047〜id-049）。tests という名のフォルダの下は、置き場所によらず
通すこと（id-050）。Node.js のファイルは本文のすべてを見て、共有の部品は通すこと（id-051・id-052）。
ID の綴りはこの試験のファイルにも書かない（試験のファイルも同じ形で確かめる）。綴りは実行時に文字列をつないで組み立てる。
実物: プラグインの配布物で違反 0 件。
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
from checks import internal_ids  # noqa: E402

# 実物の配布物への適用（受け持ちの全員の直しが終わるまでは違反が残る。先に入れるときは False にする）
APPLY_TO_DISTRIBUTION = True

# 見つける綴り（つないで作る）
H = "-"
DECISION = "L" + "D" + H + "52"
CRITERION = "A" + "C" + H + "24"
INVARIANT = "I" + "NV" + H + "49"
USER = "U" + "27"
USER_HYPHEN = "U" + H + "14"
SAFETY = "S" + "C" + H + "7"
SAFETY_TWO = "S" + "C" + H + "12"
INCIDENT = "S" + "C" + H + "01"
REVIEW = "x" + "20 の M7"
UX = "U" + "X" + H + "4"
ITEM = "H" + H + "1 の (b)"
DOC_NAME = "0" + "8" + H + "impl" + H + "contracts"
DOC_NUMBER = "1" + "2 の 3.2.2"
SPEC_BOOK = "仕様" + "書 8.2"
APPENDIX = "付" + "録 F"
MERGED = "統合" + "版"
CONTRACT = "実装の" + "取り決め"
CONTRACT_SECTION = "取り" + "決めの 0.3"
SPEC = "sp" + "ec 5.2"
WORKER = "W" + "1"
TASK_OWNER = "T" + "3" + H + "03"
TASK = "タス" + "ク 10"
AGENT = "fix" + H + "docs"
AGENT_REVIEW = "rev" + H + "x20" + H + "arch"
OWNER_ONLY = "T" + "1" + H + "11"
OBSERVATION = "v" + "checks/"

DOC = "references/x.md"
DATA = "references/y.json"
CODE = ls.SCRIPTS + "core/x.py"
SHELL = ls.SCRIPTS + "entry/x.sh"
INCIDENTS = {internal_ids.INCIDENTS: json.dumps({"incidents": {INCIDENT: {"label": "x"}, "FW-01": {"label": "y"}}})}


def doc(text, extra=None):
    files = {DOC: text}
    files.update(extra or {})
    return files


def data(obj):
    return {DATA: json.dumps(obj, ensure_ascii=False, indent=2)}


ROWS = (
    ("id-001", doc("内部の番号の無い文書です。\n"), []),
    # 決定と取り決めの番号・ユーザーの決定の番号・設計の安全の管理の番号
    ("id-002", doc("上限は " + DECISION + " で決めた。\n"), ["ids.decision"]),
    ("id-003", doc("受け入れの基準（" + CRITERION + " (a)）\n"), ["ids.decision"]),
    ("id-004", doc("照合する（" + INVARIANT + "）\n"), ["ids.decision"]),
    ("id-005", doc("ユーザーの決定（" + USER + "）\n"), ["ids.decision"]),
    ("id-006", doc("ユーザーの決定（" + USER_HYPHEN + "）\n"), ["ids.decision"]),
    # 番号の中の項目（英大文字 1 字とハイフンと番号）も、レビューの番号と同じ形として別に数える
    ("id-007", doc("設計の安全の管理（" + SAFETY + " の R" + H + "1）\n"), ["ids.decision", "ids.review"]),
    # 事案の一覧にある ID だけを通す。一覧に無い 2 桁の番号と、一覧を読めないときの事案の ID は違反
    ("id-008", doc(SAFETY_TWO + " と " + INCIDENT + "\n", INCIDENTS), ["ids.decision"]),
    ("id-009", doc("事案 " + INCIDENT + "\n"), ["ids.decision"]),
    # レビューの番号
    ("id-010", doc("指摘（" + REVIEW + "）に応えた\n"), ["ids.review"]),
    ("id-011", doc("予算（" + UX + "）\n"), ["ids.review"]),
    ("id-012", doc("取り込みの待ち（" + ITEM + "）\n"), ["ids.review"]),
    # 設計の文書の名前と文書を指す語
    ("id-013", doc("（" + DOC_NAME + " の 2.3）\n"), ["ids.document"]),
    ("id-014", doc("確認中（" + DOC_NUMBER + " の 6）\n"), ["ids.document"]),
    ("id-015", doc(SPEC_BOOK + " の設定監査\n"), ["ids.document"]),
    ("id-016", doc(APPENDIX + " の項目\n"), ["ids.document"]),
    ("id-017", doc(MERGED + " の節\n"), ["ids.document"]),
    ("id-018", doc(CONTRACT + " の論理名\n"), ["ids.document"]),
    ("id-019", doc("上限（" + CONTRACT_SECTION + "）\n"), ["ids.document"]),
    ("id-020", doc("判定（" + SPEC + "）\n"), ["ids.document"]),
    # 作業の担当の名前
    ("id-021", doc("担当 " + WORKER + "\n"), ["ids.assignee"]),
    ("id-022", doc("担当（" + TASK_OWNER + "）\n"), ["ids.assignee"]),
    ("id-023", doc(TASK + " で有効にした\n"), ["ids.assignee"]),
    ("id-024", doc("文書の担当（AI。" + AGENT + "）\n"), ["ids.assignee"]),
    ("id-025", doc("レビュー（" + AGENT_REVIEW + "）\n"), ["ids.assignee"]),
    # 識別子と配布物で定義された ID と、ID に似た別の綴り
    ("id-026", doc("`test_ac54_rows`・`ac54_inventory_budget.json`・行 ac25-008・case-08_not_from_command.md・"
                   "test_netpolicy_destination.DestinationTable.test_ac04_rows\n"), []),
    ("id-027", doc("VP-INC-SC-12・C-SC-12・SRC-IPA-ALERT・DYN-P-COOKIE・STATIC-SQLI・FT-SC1・FT-B2.hook・B01〜B34・CWE-79・"
                   "IPA-ASW-10-(ii)・OWASP A03:2025・CVE-2024-3094・R05・P1・Q7・PV-001・UP-CBH・L1・FW-01\n", INCIDENTS), []),
    ("id-028", doc("UTF-8・SHA-256・U+2028・Windows 11 の CLI・終了コード 10 の LIMIT_EXCEEDED・0.1.0・git rev-parse・x86_64・"
                   "https://blog.example.org/posts/2024-12-11-attack-analysis/・タスク 1 つ・CC-BY-4.0\n"), []),
    # JSON: 文の値と説明の欄の値を見る。鍵と構造の欄の識別子だけの値は見ない
    ("id-029", data({"note": "上限（" + DECISION + "）"}), ["ids.decision"]),
    ("id-030", data({DECISION: {"status": "ok"}}), []),
    ("id-031", data({"owner": OWNER_ONLY, "refs": [DECISION, INVARIANT]}), []),
    ("id-032", data({"note": OWNER_ONLY}), ["ids.assignee"]),
    ("id-033", data({"items": [{"what": REVIEW + " の直し"}, {"id": "a", "steps": ["照合（" + INVARIANT + "）"]}]}),
     ["ids.decision", "ids.review"]),
    ("id-034", {DATA: '{"note": "' + DECISION + '",\n'}, ["ids.decision"]),
    # Python: 注記・docstring・表示の文・f 文字列を見る。識別子は見ない
    ("id-035", {CODE: ls.py("# 上限（" + DECISION + "）\nLIMIT = 1\n")}, ["ids.decision"]),
    ("id-036", {CODE: ls.py('def f():\n    """在庫（' + INVARIANT + '）"""\n    return 1\n')}, ["ids.decision"]),
    ("id-037", {CODE: ls.py('MESSAGE = "止めた（' + CRITERION + '）"\n')}, ["ids.decision"]),
    ("id-038", {CODE: ls.py('def f(name):\n    return f"{name} は ' + USER + ' で決めた"\n')}, ["ids.decision"]),
    ("id-039", {CODE: ls.py(WORKER + " = 1\n" + USER + "x = " + WORKER + "\n")}, []),
    ("id-040", {CODE: ls.py('TEXT = """' + DECISION + "\n")}, ["ids.decision"]),
    # シェル: 注記と表示の文を見る
    ("id-041", {SHELL: "#!/usr/bin/env bash\n# 上限（" + DECISION + "）\n"}, ["ids.decision"]),
    ("id-042", {SHELL: "#!/usr/bin/env bash\nprintf '止めた（" + CRITERION + "）\\n'\n"}, ["ids.decision"]),
    ("id-043", {SHELL: "#!/usr/bin/env bash\nBB_LIMIT=1\nprintf '%s\\n' \"$BB_LIMIT\"\n"}, []),
    # 試験のフォルダ（試験の表の欄と試験の名前の番号は識別子）と、見る種類の外のファイル
    ("id-044", {ls.SCRIPTS + "tests/test_x.py": ls.py("# " + DECISION + "\n"),
                ls.SCRIPTS + "tests/tables/ac54_x.json": json.dumps({"ac": CRITERION, "note": "（" + INVARIANT + "）"})}, []),
    ("id-045", {ls.SCRIPTS + "hooks/tests/test_hooks.sh": "#!/usr/bin/env bash\n# " + DECISION + "\n"}, []),
    ("id-046", {"references/licenses/x.txt": DECISION + "\n"}, []),
    # 観測の記録への参照（記録の名前の綴り）は、面の表の observed の ref の形でも見つける。中の項目は別に数える
    ("id-047", data({"observed": {"ref": OBSERVATION + "D の D" + H + "5 の記録（logs/x.jsonl）"}}), ["ids.observation", "ids.review"]),
    ("id-048", doc("観測の記録（" + OBSERVATION + "A の R1）\n"), ["ids.observation"]),
    # 綴りの一部だけ（スラッシュの無い名前・ほかの語の中）は数えない
    ("id-049", doc("checks/ の検査と prechecks/x と " + "v" + "checks の語\n"), []),
    # tests という名のフォルダの下は、置き場所によらず対象の外
    ("id-050", {"skills/x/tests/case.md": "（" + DECISION + "）\n", "references/tests/y.json": json.dumps({"note": INVARIANT})}, []),
    ("id-051", {ls.SCRIPTS + "hooks/guard.mjs": "// 上限（" + DECISION + "）\nconst text = '" + CRITERION + "'\n"}, ["ids.decision", "ids.decision"]),
    ("id-052", {ls.SCRIPTS + "_shared/launch/entry.mjs": "// " + DECISION + "\n"}, []),
)


class InternalIds(unittest.TestCase):
    def test_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(internal_ids.check(root)), sorted(expect))

    def test_line_and_word(self):
        # 違反は行と見つけた綴りを示す。同じ行の 2 つの ID は 2 件
        text = "一行目\n上限（" + DECISION + "・" + INVARIANT + "）\n三行目 " + SPEC_BOOK + "\n"
        with ls.Tree(doc(text)) as root:
            found = internal_ids.check(root)
        self.assertEqual([(item.path, item.line) for item in found], [(DOC, 2), (DOC, 2), (DOC, 3)])
        self.assertIn("「" + DECISION + "」", found[0].detail)
        self.assertIn("「" + INVARIANT + "」", found[1].detail)

    def test_lines_in_code_and_data(self):
        # Python の複数行の docstring と JSON の値は、ファイルの中の行を示す
        source = ls.py('def f():\n    """一行目\n    二行目（' + DECISION + '）\n    """\n    return 1\n')
        expected = source.split("\n").index("    二行目（" + DECISION + "）") + 1
        value = data({"a": 1, "list": ["x y", "照合（" + INVARIANT + "）"]})[DATA]
        with ls.Tree({CODE: source, DATA: value}) as root:
            found = sorted((item.path, item.line) for item in internal_ids.check(root))
        self.assertEqual(found, sorted([(CODE, expected), (DATA, value.split("\n").index('    "照合（' + INVARIANT + '）"') + 1)]))

    def test_incidents_from_knowledge(self):
        # 通す事案の ID は知識資産の正本の incidents の鍵（SC で始まるもの）から読む
        ids = internal_ids.incident_ids()
        self.assertIn(INCIDENT, ids)
        self.assertTrue(all(item.startswith("S" + "C" + H) for item in ids))
        self.assertNotIn(SAFETY_TWO, ids)

    def test_this_file_has_no_ids(self):
        # この試験と検査のファイル自身は、ID を書かずに綴りを組み立てる（同じ形で確かめる）
        for rel in (ls.SCRIPTS + "tests/test_lint_internal_ids.py", ls.SCRIPTS + "checks/internal_ids.py"):
            with self.subTest(rel=rel):
                text = ls.read_real(rel).decode("utf-8")
                self.assertEqual(internal_ids.scan(rel, text), [])

    if APPLY_TO_DISTRIBUTION:
        def test_distribution(self):
            self.assertEqual(ls.render(internal_ids.check()), "")


if __name__ == "__main__":
    unittest.main()
