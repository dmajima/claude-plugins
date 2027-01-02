"""プラグインの名前の一致の検査。名前は core/names.py の PLUGIN_NAME の 1 か所に置き、ほかはそこと一致させる。

名前は、検査する配布物の core/names.py を AST で読んで得る（import しない。fixture の配布物でも同じに試せる）。
- naming.manifest: .claude-plugin/plugin.json の name が PLUGIN_NAME で、homepage が core/names.py の REPOSITORY_URL
- naming.python: core/names.py に PLUGIN_NAME の文字列の代入がちょうど 1 つある。実行時の Python（試験と検体を除く）の文字列の
  定数（docstring を除く。注記は AST に無い）に名前を書くのは core/names.py だけ（ほかは names から組み立てる）
- naming.shell: 名前を使うシェルのファイル（SHELL_FILES）に「<変数>='<名前>'」の行がちょうど 1 つあり、その変数を使う行より前に
  ある。注記の行（# で始まる行）を除いて、ほかの行に名前を書かない。SHELL_FILES の外のシェルのファイル（試験と共有の部品を除く）は、
  注記の行を除いて名前を書かない（名前が要るなら SHELL_FILES に足して変数から組み立てる）。evals のデモ（EVALS_SHELL_FILES）は配布物に
  入らないので、evals を持つ根でだけ同じに見る
- naming.node: フックの入口と共通処理（hooks/ と scripts/ の .mjs。試験と共有の部品を除く）で名前を書くのは「const PLUGIN = '<名前>'」の行
  （先頭の export は付けてよい）だけで、1 つのファイルに 1 つまで。その行の値は名前と同じ。注記の行（// で始まる行）は見ない
- naming.text: 文書と JSON（試験を除く）の綴りが名前と一致する。コマンド（/<名前>:<commands/ のコマンド>）・スキルとエージェントの
  名前空間（<名前>:<skills/ のスキルか agents/ のエージェント>）・状態と成果物の置き場所（.claude/.local/plugins/<名前> と
  .agent/.local/plugins/<名前>）・プラグインの
  キャッシュ（plugins/cache/<マーケットプレイス>/<名前>/）・導入の指定（/plugin install <名前>@）・
  表示の文の接頭辞（固定文の正本の値の頭の「<名前>: 」と、文書の「」の中の頭の「<名前>: 」。git のファイルの書式の語
  〔FORMAT_WORDS〕は除く）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import json
import re

from checks import distribution

NAMES_PY = distribution.SCRIPTS + "core/names.py"
MANIFEST = ".claude-plugin/plugin.json"
FIXED_TEXTS = "references/fixed-text/fixed-texts.json"
# 名前を使うシェルのファイル → 先頭に置く名前の変数（このファイルではここだけに名前を書く）
SHELL_FILES = {
    distribution.SCRIPTS + "entry/bb.sh": "BB_PLUGIN_NAME",
    distribution.SCRIPTS + "hooks/seal.sh": "SEAL_PLUGIN_NAME",
    distribution.SCRIPTS + "setup/setup_venv.sh": "PLUGIN_NAME",
    distribution.SCRIPTS + "setup/teardown_venv.sh": "PLUGIN_NAME",
    "skills/orchestrator-audit/scripts/start/bb-start.sh": "start_name",
    "skills/maintain-references/scripts/start/bb-start.sh": "start_name",
}
# evals のデモ（配布物に入らない。evals を持つ根でだけ見る）
EVALS_SHELL_FILES = {"skills/orchestrator-audit/evals/demo.sh": "plugin_name"}
# フックの入口と共通処理の置き場所と、名前を書く 1 行
NODE_PLACES = ("hooks/", distribution.SCRIPTS)
NODE_DEFINITION = "const PLUGIN = '%s'"
# 文書の「」の中の頭の「<語>: 」のうち、プラグインの名前でない語（git の .git ファイルと HEAD の書式の語）
FORMAT_WORDS = ("gitdir", "ref")
_WORD = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_STATE = re.compile(r"\.(?:claude|agent)[/\\]+\.local[/\\]+plugins[/\\]+(" + _WORD + ")")
_CACHE = re.compile(r"plugins[/\\]+cache[/\\]+[^/\\\s`\"']+[/\\]+(" + _WORD + r")[/\\]")
_INSTALL = re.compile(r"/plugin install (" + _WORD + ")@")
_QUOTED_PREFIX = re.compile(r"「([a-z][a-z0-9._-]*): ")
_PREFIX = re.compile(r"([a-z][a-z0-9._-]*): ")
_COMMENT = re.compile(r"[ \t]*#")
_NODE_COMMENT = re.compile(r"[ \t]*//")
_NODE_ANY = re.compile(r"(?:export )?const PLUGIN\b")


def _constants(tree, name):
    """最上位の「name = 値」の値の並び（文字列の定数でなければ None）"""
    values = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            values.append(node.value.value if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) else None)
    return values


def repository_url(root):
    """core/names.py の REPOSITORY_URL（読めない・ちょうど 1 つでなければ None）"""
    text = distribution.text_of(root, NAMES_PY)
    try:
        values = _constants(ast.parse(text), "REPOSITORY_URL") if text is not None else []
    except SyntaxError:
        values = []
    return values[0] if len(values) == 1 else None


def plugin_name(root):
    """(名前, 違反)。core/names.py の最上位の PLUGIN_NAME = "<文字列>" がちょうど 1 つでなければ名前は None（fail-closed）"""
    text = distribution.text_of(root, NAMES_PY)
    if text is None:
        return None, [distribution.violation(NAMES_PY, 0, "naming.python", "core/names.py が無い（プラグインの名前の置き場所）")]
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None, [distribution.violation(NAMES_PY, 0, "naming.python", "core/names.py を構文として読めない")]
    values = _constants(tree, "PLUGIN_NAME")
    if len(values) != 1 or not values[0] or not re.fullmatch(_WORD, values[0]):
        return None, [distribution.violation(NAMES_PY, 0, "naming.python",
                                             "core/names.py に PLUGIN_NAME の文字列の代入がちょうど 1 つ無い（形の合う名前の文字列 1 つ）")]
    return values[0], []


def _check_manifest(root, name):
    text = distribution.text_of(root, MANIFEST)
    try:
        data = json.loads(text) if text is not None else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return [distribution.violation(MANIFEST, 0, "naming.manifest", "plugin.json が無いか JSON の辞書でない")]
    problems = []
    if data.get("name") != name:
        problems.append(distribution.violation(MANIFEST, 0, "naming.manifest", "plugin.json の name が core/names.py の PLUGIN_NAME（%s）と違う" % name))
    url = repository_url(root)
    if url is None or data.get("homepage") != url:
        problems.append(distribution.violation(MANIFEST, 0, "naming.manifest", "plugin.json の homepage が core/names.py の REPOSITORY_URL と違う"))
    return problems


def _docstring_ids(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None) or []
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                found.add(id(body[0].value))
    return found


def _check_python(root, name):
    problems = []
    lowered = name.lower()
    for item in distribution.code_entries(root, runtime=True):
        if item.rel == NAMES_PY:
            continue
        try:
            tree = ast.parse(item.text)
        except SyntaxError:
            continue
        skip = _docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip and lowered in node.value.lower():
                problems.append(distribution.violation(item.rel, node.lineno, "naming.python",
                                                       "文字列にプラグインの名前を書いている（core/names.py の PLUGIN_NAME から組み立てる）"))
    return problems


def _shell_lines(text):
    """(行番号, 行) の一覧（注記の行を除く）"""
    return [(number, line) for number, line in enumerate(text.split("\n"), start=1) if not _COMMENT.match(line)]


def _check_shell(root, name):
    problems = []
    lowered = name.lower()
    named = dict(SHELL_FILES)
    if distribution.has_evals(root):
        named.update(EVALS_SHELL_FILES)
    for rel, variable in sorted(named.items()):
        text = distribution.text_of(root, rel)
        if text is None:
            problems.append(distribution.violation(rel, 0, "naming.shell", "名前を使うシェルのファイルが無い（SHELL_FILES を直す）"))
            continue
        definition = "%s='%s'" % (variable, name)
        lines = _shell_lines(text)
        defined = [number for number, line in lines if line == definition]
        if len(defined) != 1:
            problems.append(distribution.violation(rel, 0, "naming.shell", "先頭の名前の変数の行（%s）がちょうど 1 つ無い" % definition))
        use = re.compile(r"\$\{?" + re.escape(variable) + r"(?![A-Za-z0-9_])")
        used = [number for number, line in lines if use.search(line)]
        if defined and used and used[0] < defined[0]:
            problems.append(distribution.violation(rel, used[0], "naming.shell", "名前の変数 %s を定義より前に使っている" % variable))
        for number, line in lines:
            if lowered in line.lower() and line != definition:
                problems.append(distribution.violation(rel, number, "naming.shell", "名前を変数（%s）からでなく書いている" % variable))
    for item in distribution.text_entries(root, suffixes=(".sh",)):
        if item.rel in named or distribution.is_test(item.rel) or distribution.is_shared(item.rel):
            continue
        for number, line in _shell_lines(item.text):
            if lowered in line.lower():
                problems.append(distribution.violation(item.rel, number, "naming.shell",
                                                       "名前を書いている（名前が要るなら SHELL_FILES に足し、先頭の変数から組み立てる）"))
    return problems


def _check_node(root, name):
    problems = []
    lowered = name.lower()
    definition = NODE_DEFINITION % name
    for item in distribution.text_entries(root, prefixes=NODE_PLACES, suffixes=(".mjs",)):
        if distribution.is_test(item.rel) or distribution.is_shared(item.rel):
            continue
        defined = 0
        for number, line in enumerate(item.text.split("\n"), start=1):
            if _NODE_COMMENT.match(line):
                continue
            if line in (definition, "export " + definition):
                defined += 1
                if defined > 1:
                    problems.append(distribution.violation(item.rel, number, "naming.node", "名前の定数の行が 2 つある"))
            elif _NODE_ANY.match(line):
                problems.append(distribution.violation(item.rel, number, "naming.node", "名前の定数の行が「%s」の形でない" % definition))
            elif lowered in line.lower():
                problems.append(distribution.violation(item.rel, number, "naming.node", "名前を定数（PLUGIN）からでなく書いている"))
    return problems


def _names_of(root):
    """(コマンドの名前, スキルとエージェントの名前)"""
    commands, members = set(), set()
    for item in distribution.snapshot(root):
        parts = item.rel.split("/")
        if len(parts) == 2 and parts[0] == "commands" and parts[1].endswith(".md"):
            commands.add(parts[1][: -len(".md")])
        elif len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md":
            members.add(parts[1])
        elif len(parts) == 2 and parts[0] == "agents" and parts[1].endswith(".md"):
            members.add(parts[1][: -len(".md")])
    return sorted(commands), sorted(members)


def _alternation(words):
    return "(?:" + "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True)) + ")"


def _text_patterns(root):
    """(正規表現, 何の綴りか) の一覧。group(1) が名前の位置"""
    commands, members = _names_of(root)
    patterns = [(_STATE, "状態の置き場所"), (_CACHE, "プラグインのキャッシュ"), (_INSTALL, "導入の指定")]
    if commands:
        patterns.append((re.compile(r"(?<![\w.-])/(" + _WORD + "):" + _alternation(commands) + r"(?![\w-])"), "コマンド"))
    if members:
        patterns.append((re.compile(r"(?<![\w./\\-])(" + _WORD + "):" + _alternation(members) + r"(?![\w-])"), "スキル・エージェントの名前空間"))
    return patterns


def _check_text(root, name):
    problems = []
    patterns = _text_patterns(root)
    for item in distribution.doc_entries(root, suffixes=(".md", ".json")):
        text = item.text
        for pattern, label in patterns:
            for match in pattern.finditer(text):
                if match.group(1) != name:
                    problems.append(distribution.violation(item.rel, distribution.line_of(text, match.start()), "naming.text",
                                                           "%sの綴りの名前 %s がプラグインの名前（%s）と違う" % (label, match.group(1), name)))
        for match in _QUOTED_PREFIX.finditer(text):
            if match.group(1) != name and match.group(1) not in FORMAT_WORDS:
                problems.append(distribution.violation(item.rel, distribution.line_of(text, match.start()), "naming.text",
                                                       "表示の文の接頭辞 %s: がプラグインの名前（%s）と違う" % (match.group(1), name)))
    for value in _fixed_texts(root):
        match = _PREFIX.match(value)
        if match and match.group(1) != name:
            problems.append(distribution.violation(FIXED_TEXTS, 0, "naming.text", "表示の文の接頭辞 %s: がプラグインの名前（%s）と違う" % (match.group(1), name)))
    return problems


def _json_of(root, rel):
    text = distribution.text_of(root, rel)
    try:
        return json.loads(text) if text is not None else None
    except ValueError:
        return None


def _fixed_texts(root):
    data = _json_of(root, FIXED_TEXTS)
    texts = data.get("texts") if isinstance(data, dict) else None
    return [value for value in (texts or {}).values() if isinstance(value, str)]


def check(root=None):
    root = distribution.pin(root)
    name, problems = plugin_name(root)
    if name is None:
        return problems
    return (_check_manifest(root, name) + _check_python(root, name) + _check_shell(root, name) + _check_node(root, name) + _check_text(root, name))
