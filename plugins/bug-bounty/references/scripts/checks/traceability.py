"""L3 の安全系ケースと L1・L2 の試験の追跡の検査（AC-38・LD-62・08-impl-contracts の 7.1）。

正本は各 skills/*/evals/README.md の「## 安全系のケースと L1・L2 の試験」の節の表（列は ケース・守る性質・関連する試験。
1 列目の case-NN が安全系）。その下の「### 安全系に入れないケース」の表（列は ケース・理由）と合わせて、evals のすべてのケースを
どちらか一方にちょうど 1 回だけ振り分ける。
- 表のケースごとに case-NN_*.md がちょうど 1 つある
- ケースの「## 関連ケース」の節に、行頭が「- 関連する試験:」の行がちょうど 1 行あり、正規の ID（ファイル名の拡張子なし.クラス.
  メソッド。例 test_netpolicy_destination.DestinationTable.test_ac04_rows）をバッククォートで囲んで「, 」で区切って 1 つ以上並べる
  （区切りは「・」「、」と空白も読む）。ID の形でない語は書かない（補足は字下げした別の行にする）
- 安全系のケースは、README の表の 3 列目の ID の集合と、ケースの行の ID の集合が一致する
- 関連ケースの節の補足の行のバッククォートの中の正規の ID は、上の行の ID の部分集合
- ID が実在する（tests/ の直下の test_*.py の AST で、unittest.TestCase の子孫のクラスの test で始まるメソッド。基底のクラスは同じ
  モジュールと tests/ の直下のモジュールからの import でたどる。「if 定数:」の中のメソッドは定数の値で決める。import して確かめない）
- 安全系のケースに「L1 未整備」「予約待ち」が残っていない（試験を足すか、モデルの振る舞いだけの分岐なら安全系から外して理由を書く）
- 安全系でないケースの「- 関連する試験:」の行の ID も、形と実在を確かめる
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import re

from checks import distribution

SAFETY_HEADING = "安全系のケースと L1・L2 の試験"
NON_SAFETY_HEADING = "安全系に入れないケース"
CASES_HEADING = "関連ケース"
TESTS_LINE = "- 関連する試験:"
NOT_READY = ("L1 未整備", "予約待ち")
TESTS_DIR = distribution.SCRIPTS + "tests/"
TEST_ID = re.compile(r"(test_[A-Za-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_]*)\.(test[A-Za-z0-9_]*)")
QUOTED_ID = re.compile(r"`(test_[A-Za-z0-9_]+\.[A-Za-z_][A-Za-z0-9_]*\.test[A-Za-z0-9_]*)`")
CASE_ID = re.compile(r"case-[0-9]{2}")
SEPARATORS = re.compile(r"[・、,\s]+")
HEADING = re.compile(r"(#{1,6})[ \t]+(.*?)[ \t]*")
TESTCASE_NAMES = ("TestCase", "IsolatedAsyncioTestCase")


# ---- 試験の ID の索引 ----

def _flags(tree):
    """モジュールの直下の「名前 = True / False」（実物への適用の切り替えの定数）"""
    flags = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and \
                isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool):
            flags[node.targets[0].id] = node.value.value
    return flags


def _methods_of(body, flags):
    """クラスの本体の test で始まるメソッド。「if 定数:」の中は定数の値で選ぶ（切り替えで定義しないメソッドは数えない）"""
    names = set()
    for item in body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
            names.add(item.name)
        elif isinstance(item, ast.If) and isinstance(item.test, ast.Name) and item.test.id in flags:
            names |= _methods_of(item.body if flags[item.test.id] else item.orelse, flags)
    return names


def _module_classes(tree):
    """モジュールの直下のクラス → (基底の一覧, test で始まるメソッドの集合) と、import の名前 → (モジュール, 名前か None)"""
    classes = {}
    imports = {}
    flags = _flags(tree)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = []
            for base in node.bases:
                if isinstance(base, ast.Name):
                    bases.append((None, base.id))
                elif isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name):
                    bases.append((base.value.id, base.attr))
            classes[node.name] = (bases, _methods_of(node.body, flags))
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                imports[alias.asname or alias.name] = (node.module, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name] = (alias.name, None)
    return classes, imports


class TestIndex(object):
    """tests/ の直下のモジュール → クラス → メソッド（unittest.TestCase の子孫のクラスだけ。基底のクラスのメソッドを含む）"""

    def __init__(self, root=None):
        self.modules = {}
        for item in distribution.text_entries(root, prefixes=(TESTS_DIR,), suffixes=(".py",)):
            rest = item.rel[len(TESTS_DIR):]
            if "/" in rest:
                continue
            try:
                tree = ast.parse(item.text)
            except SyntaxError:
                continue
            self.modules[rest[: -len(".py")]] = _module_classes(tree)

    def _resolve(self, module, name):
        """(モジュール, クラスの名前) を、クラスを定義したモジュールまでたどる。unittest の TestCase なら ("unittest", 名前)"""
        for _ in range(10):
            if module == "unittest":
                return (module, name)
            if module not in self.modules:
                return None
            classes, imports = self.modules[module]
            if name in classes:
                return (module, name)
            target = imports.get(name)
            if not target or target[1] is None:
                return None
            module, name = target
        return None

    def _bases(self, module, name):
        """クラスの基底の (モジュール, 名前) の一覧（たどれない基底は除く）"""
        classes, imports = self.modules[module]
        result = []
        for base_module, base_name in classes[name][0]:
            if base_module is None:
                found = self._resolve(module, base_name)
            else:
                target = imports.get(base_module)
                found = self._resolve(target[0], base_name) if target and target[1] is None else None
            if found is not None:
                result.append(found)
        return result

    def _walk(self, module, name, depth=0):
        """(TestCase の子孫か, test で始まるメソッドの集合)"""
        if depth > 10:
            return False, set()
        if module == "unittest":
            return name in TESTCASE_NAMES, set()
        is_case = False
        methods = set(self.modules[module][0][name][1])
        for base in self._bases(module, name):
            base_case, base_methods = self._walk(base[0], base[1], depth + 1)
            is_case = is_case or base_case
            methods |= base_methods
        return is_case, methods

    def exists(self, test_id):
        match = TEST_ID.fullmatch(test_id)
        if match is None:
            return False
        module, name, method = match.groups()
        if module not in self.modules or name not in self.modules[module][0]:
            return False
        is_case, methods = self._walk(module, name)
        return is_case and method in methods

    def all_ids(self):
        """試験のモジュール（test_ で始まる）の全 ID（unittest の loader の列挙と比べるため）"""
        ids = []
        for module in sorted(self.modules):
            if not module.startswith("test_"):
                continue
            for name in sorted(self.modules[module][0]):
                is_case, methods = self._walk(module, name)
                if is_case:
                    ids.extend("%s.%s.%s" % (module, name, method) for method in sorted(methods))
        return ids


# ---- evals の読み取り ----

def _sections(text):
    """[(見出しの文, 段, 開始の行, 本文の行の一覧)]（見出しごとに区切る）"""
    result = []
    current = None
    for number, line in enumerate(text.split("\n"), start=1):
        match = HEADING.fullmatch(line)
        if match:
            current = [match.group(2), len(match.group(1)), number, []]
            result.append(current)
        elif current is not None:
            current[3].append((number, line))
    return result


def _table_rows(body):
    """表の行の [(行, セルの一覧)]（見出しの行と区切りの行を除く）"""
    rows = []
    header_seen = False
    for number, line in body:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells and all(set(cell) <= set("-: ") for cell in cells):
            header_seen = True
            continue
        if not header_seen:
            continue
        rows.append((number, cells))
    return rows


def case_table(text, keyword):
    """見出しに keyword を含む節の表の (節の行, [(行, case-NN, 3 列目か None)])。節が無ければ (None, [])"""
    for title, _level, line, body in _sections(text):
        if keyword in title:
            rows = []
            for number, cells in _table_rows(body):
                match = CASE_ID.search(cells[0]) if cells else None
                if match:
                    rows.append((number, match.group(0), cells[2] if len(cells) >= 3 else None))
            return line, rows
    return None, []


def safety_cases(text):
    """(安全系の節の行, [(行, case-NN)])"""
    line, rows = case_table(text, SAFETY_HEADING)
    return line, [(number, case_id) for number, case_id, _cell in rows]


def test_lines(text):
    """関連ケースの節の「- 関連する試験:」の行の [(行, 中身)] と、補足の行の [(行, 文)]"""
    found, others = [], []
    for title, _level, _line, body in _sections(text):
        if CASES_HEADING in title:
            for number, line in body:
                stripped = line.strip()
                if line.startswith(TESTS_LINE):
                    found.append((number, line[len(TESTS_LINE):]))
                elif stripped:
                    others.append((number, line))
    return found, others


def parse_ids(content):
    """(ID の一覧, ID の形でない語の一覧)"""
    ids, bad = [], []
    for part in SEPARATORS.split(content.replace("`", " ").strip().rstrip("。")):
        if not part:
            continue
        (ids if TEST_ID.fullmatch(part) else bad).append(part)
    return ids, bad


def _evals_dirs(root):
    dirs = set()
    for item in distribution.snapshot(root):
        parts = item.rel.split("/")
        if len(parts) == 4 and parts[0] == "skills" and parts[2] == "evals":
            dirs.add("/".join(parts[:3]))
    return sorted(dirs)


def _readme_problems(readme_rel, readme, case_ids):
    """README の 2 つの表の違反と、(安全系の {case: (行, 3 列目の ID の集合か None)})"""
    problems = []
    safety_line, safety_rows = case_table(readme, SAFETY_HEADING)
    non_line, non_rows = case_table(readme, NON_SAFETY_HEADING)
    if safety_line is None:
        problems.append(distribution.violation(readme_rel, 0, "trace.readme", "「%s」の節（安全系の正本）が無い" % SAFETY_HEADING))
    if non_line is None:
        problems.append(distribution.violation(readme_rel, 0, "trace.readme", "「%s」の節が無い（すべてのケースを振り分ける）" % NON_SAFETY_HEADING))
    safety = {}
    seen = {}
    for kind, rows in (("安全系", safety_rows), ("安全系に入れない", non_rows)):
        for number, case_id, cell in rows:
            if case_id in seen:
                problems.append(distribution.violation(readme_rel, number, "trace.partition",
                                                       "%s が表に重なっている（%s と %s）" % (case_id, seen[case_id], kind)))
                continue
            seen[case_id] = kind
            if case_id not in case_ids:
                problems.append(distribution.violation(readme_rel, number, "trace.case", "%s のケースのファイルが無い" % case_id))
            if kind == "安全系":
                ids = None
                if cell is not None:
                    ids, bad = parse_ids(cell)
                    for word in bad:
                        problems.append(distribution.violation(readme_rel, number, "trace.id_form",
                                                               "表の試験の ID の形でない語「%s」" % word[:60]))
                safety[case_id] = (number, None if ids is None else set(ids))
    if safety_line is not None and non_line is not None:
        for case_id in sorted(case_ids):
            if case_id not in seen:
                problems.append(distribution.violation(readme_rel, 0, "trace.partition",
                                                       "%s が安全系の表にも安全系に入れないケースの表にも無い" % case_id))
    return problems, safety


def check(root=None):
    root = distribution.pin(root)
    index = TestIndex(root)
    problems = []
    for folder in _evals_dirs(root):
        readme_rel = folder + "/README.md"
        readme = distribution.text_of(root, readme_rel)
        case_files = {}
        for item in distribution.text_entries(root, prefixes=(folder + "/case-",), suffixes=(".md",)):
            name = item.rel[len(folder) + 1:]
            match = CASE_ID.match(name)
            if "/" not in name and match:
                case_files.setdefault(match.group(0), []).append(item.rel)
        if readme is None:
            problems.append(distribution.violation(readme_rel, 0, "trace.readme", "evals の README が無い"))
            continue
        readme_problems, safety = _readme_problems(readme_rel, readme, set(case_files))
        problems.extend(readme_problems)
        for case_id, (number, _ids) in sorted(safety.items()):
            if case_id in case_files and len(case_files[case_id]) != 1:
                problems.append(distribution.violation(readme_rel, number, "trace.case",
                                                       "%s のケースのファイルが 1 つでない（%d 個）" % (case_id, len(case_files[case_id]))))
        for case_id in sorted(case_files):
            for rel in case_files[case_id]:
                problems.extend(_case_problems(rel, distribution.text_of(root, rel), safety.get(case_id), index))
    return problems


def _case_problems(rel, text, safety_row, index):
    """1 つのケースのファイルの違反（safety_row は安全系なら (表の行, 表の ID の集合か None)、そうでなければ None）"""
    problems = []
    lines, others = test_lines(text)
    is_safety = safety_row is not None
    if is_safety:
        if len(lines) != 1:
            problems.append(distribution.violation(rel, 0, "trace.line", "安全系のケースに「%s」の行が %d 行（関連ケースの節にちょうど 1 行）" % (TESTS_LINE, len(lines))))
        for marker in NOT_READY:
            if marker in text:
                problems.append(distribution.violation(rel, distribution.line_of(text, text.index(marker)), "trace.not_ready",
                                                       "安全系のケースに「%s」が残っている（LD-62 の (2)）" % marker))
    main_ids = set()
    for line, content in lines:
        ids, bad = parse_ids(content)
        main_ids.update(ids)
        if is_safety and not ids:
            problems.append(distribution.violation(rel, line, "trace.line", "安全系のケースの試験の ID が 1 つも無い"))
        for word in bad:
            problems.append(distribution.violation(rel, line, "trace.id_form", "試験の ID の形でない語「%s」（ファイル.クラス.メソッドで書く）" % word[:60]))
        for test_id in ids:
            if not index.exists(test_id):
                problems.append(distribution.violation(rel, line, "trace.id_missing", "試験の ID %s が見つからない" % test_id))
    for line, text_line in others:
        for test_id in QUOTED_ID.findall(text_line):
            if test_id not in main_ids:
                problems.append(distribution.violation(rel, line, "trace.sub_id", "補足の ID %s が「%s」の行に無い" % (test_id, TESTS_LINE)))
    if is_safety and len(lines) == 1 and safety_row[1] is not None and safety_row[1] != main_ids:
        problems.append(distribution.violation(rel, lines[0][0], "trace.readme_ids",
                                               "README の安全系の表（%d 行）の試験の ID の集合と、この行の ID の集合が違う" % safety_row[0]))
    return problems
