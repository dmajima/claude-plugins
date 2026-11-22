"""囲むシンボルの抽出（08-impl-contracts の 2.3 の inventory/symbols.py・AC-23・AC-51・LD-37）。

- 3 言語: Python・JavaScript/TypeScript（.vue は script と script setup の中だけ。行番号は元のファイルのまま）・C#
- 文字列とコメントを空白に置き換えてから宣言を探す（文字列とコメントの中の関数風の語を拾わない）。行と桁の位置は変えない
- 戻り値は外側から "." でつないだ名前（例 "UserService.find"）。名前空間（C# の namespace・TypeScript の namespace）は
  含めない。seed の外の言語（.cshtml・.razor・PHP など）と、見つからないときは空文字（指紋は所在と抜粋だけになる。AC-51）
- 行の扱い: その行の始めで開いている名前つきの区画と、その行で最初に開く名前つきの区画（宣言の行）。デコレータ
  （Python・TypeScript の @）と属性（C# の [...]）だけの行は、続く宣言に付ける
- 純粋関数で、ファイルを読まない（text は呼び手が渡す）。seed 走査（inventory/seed.py）と指紋（ledger/fingerprint.py）が使う

公開する関数: language_of(path)・enclosing_symbol(language, text, line)・symbol_for(path, text, line)・
symbol_table(language, text)（行ごとの表。同じファイルの多くの行を引くとき）・vue_script_view(text)
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

# 拡張子と言語（knowledge/viewpoints-seeds.json の seeds.languages の globs と同じ。試験で一致を確かめる）
LANGUAGE_EXTENSIONS = (
    ("python", (".py",)),
    ("javascript", (".js", ".mjs", ".cjs", ".jsx")),
    ("typescript", (".ts", ".tsx", ".mts", ".cts")),
    ("vue", (".vue",)),
    ("csharp", (".cs",)),
)
LANGUAGES = tuple(language for language, _ in LANGUAGE_EXTENSIONS)
SYMBOL_MAX_CHARS = 256
HEADER_MAX_CHARS = 240   # 区画の見出し（{ の前の文）を見る長さの上限（正規表現の所要を抑える）
ATTACH_LOOKAHEAD = 20    # デコレータ・属性の行から続く宣言を探す行数
NEST_MAX = 64            # テンプレート文字列・補間の入れ子の上限（超えたら残りを文字列として扱う）

_KEEP = re.compile(r"[^\r\n]")


def _mask(segment):
    """改行を残して空白に置き換える（行と桁の位置を変えない）。"""
    return _KEEP.sub(" ", segment)


def language_of(path):
    """パスの拡張子から seed の言語（python・javascript・typescript・vue・csharp）。ほかは None。大文字小文字を区別しない。"""
    if not isinstance(path, str):
        return None
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for language, extensions in LANGUAGE_EXTENSIONS:
        for extension in extensions:
            if name.endswith(extension):
                return language
    return None


# ---------------------------------------------------------------- Vue の単一ファイル

_VUE_OPEN = re.compile(r"<script\b[^>]*>", re.IGNORECASE)
_VUE_CLOSE = re.compile(r"</script\s*>", re.IGNORECASE)


def vue_script_view(text):
    """.vue の script と script setup の中だけを残し、ほか（template・style・タグ）を空白にした同じ長さの文字列。"""
    out = []
    pos = 0
    length = len(text)
    while pos <= length:
        opened = _VUE_OPEN.search(text, pos)
        if opened is None:
            out.append(_mask(text[pos:]))
            break
        out.append(_mask(text[pos:opened.end()]))
        closed = _VUE_CLOSE.search(text, opened.end())
        end = closed.start() if closed is not None else length
        out.append(text[opened.end():end])
        if closed is None:
            break
        pos = end
    return "".join(out)


# ---------------------------------------------------------------- 文字列とコメントの置き換え

_PY_PLAIN = re.compile(r"[^#'\"]+")
_PY_TRIPLE = {"'''": re.compile(r"'''(?:[^\\]|\\[\s\S])*?(?:'''|\Z)"),
              '"""': re.compile(r'"""(?:[^\\]|\\[\s\S])*?(?:"""|\Z)')}
_PY_SINGLE = {"'": re.compile(r"'(?:[^'\\\n]|\\[\s\S])*(?:'|(?=\n)|\Z)"),
              '"': re.compile(r'"(?:[^"\\\n]|\\[\s\S])*(?:"|(?=\n)|\Z)')}


def mask_python(text):
    """Python のコメントと文字列（三重引用符を含む）を空白にする。"""
    out = []
    i = 0
    n = len(text)
    while i < n:
        plain = _PY_PLAIN.match(text, i)
        if plain is not None:
            out.append(plain.group(0))
            i = plain.end()
            continue
        ch = text[i]
        if ch == "#":
            end = text.find("\n", i)
            end = n if end < 0 else end
        else:
            quote = text[i:i + 3]
            matcher = _PY_TRIPLE.get(quote) or _PY_SINGLE[ch]
            end = matcher.match(text, i).end()
        out.append(_mask(text[i:end]))
        i = end
    return "".join(out)


_JS_PLAIN = re.compile(r"[^'\"`/\n]+")
_JS_QUOTED = {"'": re.compile(r"'(?:[^'\\\n]|\\[\s\S])*(?:'|(?=\n)|\Z)"),
              '"': re.compile(r'"(?:[^"\\\n]|\\[\s\S])*(?:"|(?=\n)|\Z)')}
_JS_REGEX_PREV = frozenset("(,=:[!&|?{};~+-*%<>^")
_JS_REGEX_WORDS = frozenset(["return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
                             "instanceof", "yield", "await"])
_JS_TAIL_WORD = re.compile(r"[A-Za-z_$][\w$]*$")


def _js_regex_allowed(last):
    if last == "":
        return True
    if last[-1] in _JS_REGEX_PREV:
        return True
    word = _JS_TAIL_WORD.search(last)
    return word is not None and word.group(0) in _JS_REGEX_WORDS


def _js_regex_end(text, i):
    """i の / から始まる正規表現リテラルの終わり（同じ行で閉じなければ None）。"""
    j = i + 1
    n = len(text)
    in_class = False
    while j < n:
        ch = text[j]
        if ch == "\n":
            return None
        if ch == "\\":
            j += 2
            continue
        if in_class:
            if ch == "]":
                in_class = False
        elif ch == "[":
            in_class = True
        elif ch == "/":
            j += 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            return j
        j += 1
    return None


def _js_skip_comment(text, i):
    """i の / が // か /* なら、その終わり。違えば None。"""
    nxt = text[i + 1:i + 2]
    if nxt == "/":
        end = text.find("\n", i)
        return len(text) if end < 0 else end
    if nxt == "*":
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    return None


def _js_template_end(text, i, depth=0):
    """i の ` から始まるテンプレート文字列の終わり（${...} の入れ子を含む）。"""
    n = len(text)
    j = i + 1
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "`":
            return j + 1
        if ch == "$" and text[j + 1:j + 2] == "{":
            j = _js_expression_end(text, j + 2, depth + 1)
            continue
        j += 1
    return n


def _js_expression_end(text, j, depth):
    """${ の後ろの式の終わり（対応する } の次）。"""
    n = len(text)
    if depth > NEST_MAX:
        return n
    braces = 1
    while j < n:
        ch = text[j]
        if ch in _JS_QUOTED:
            j = _JS_QUOTED[ch].match(text, j).end()
            continue
        if ch == "`":
            j = _js_template_end(text, j, depth + 1)
            continue
        if ch == "/":
            end = _js_skip_comment(text, j)
            if end is not None:
                j = end
                continue
        if ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
            if braces == 0:
                return j + 1
        j += 1
    return n


def mask_js(text):
    """JavaScript・TypeScript のコメント・文字列・テンプレート文字列・正規表現リテラルを空白にする。"""
    out = []
    i = 0
    n = len(text)
    last = ""
    while i < n:
        plain = _JS_PLAIN.match(text, i)
        if plain is not None:
            segment = plain.group(0)
            out.append(segment)
            stripped = segment.rstrip()
            if stripped:
                last = stripped[-32:]
            i = plain.end()
            continue
        ch = text[i]
        if ch == "\n":
            out.append(ch)
            i += 1
            continue
        if ch in _JS_QUOTED:
            end = _JS_QUOTED[ch].match(text, i).end()
            last = "a"
        elif ch == "`":
            end = _js_template_end(text, i)
            last = "a"
        else:
            end = _js_skip_comment(text, i)
            if end is None:
                end = _js_regex_end(text, i) if _js_regex_allowed(last) else None
                if end is None:
                    out.append(ch)
                    last = "/"
                    i += 1
                    continue
                last = "a"
        out.append(_mask(text[i:end]))
        i = end
    return "".join(out)


_CS_PLAIN = re.compile(r"[^'\"/@$\n]+")
_CS_CHAR = re.compile(r"'(?:[^'\\\n]|\\[^\n]{1,10}?)'")
_CS_REGULAR = re.compile(r'"(?:[^"\\\n]|\\[\s\S])*(?:"|(?=\n)|\Z)')


def _cs_skip_comment(text, i):
    nxt = text[i + 1:i + 2]
    if nxt == "/":
        end = text.find("\n", i)
        return len(text) if end < 0 else end
    if nxt == "*":
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    return None


def _cs_string_end(text, i, verbatim, interpolated, depth=0):
    """i の " から始まる文字列（逐語・補間・生の文字列リテラルを含む）の終わり。"""
    n = len(text)
    run = 0
    while i + run < n and text[i + run] == '"':
        run += 1
    if run >= 3 and not verbatim:
        # 生の文字列リテラル（C# 11）。逐語（@""""）は "" が引用符の逃がしなので生の文字列にしない
        closing = '"' * run
        end = text.find(closing, i + run)
        return n if end < 0 else end + run
    j = i + 1
    while j < n:
        ch = text[j]
        if not verbatim and ch == "\\":
            j += 2
            continue
        if ch == '"':
            if verbatim and text[j + 1:j + 2] == '"':
                j += 2
                continue
            return j + 1
        if ch == "\n" and not verbatim:
            return j
        if interpolated and ch == "{":
            if text[j + 1:j + 2] == "{":
                j += 2
                continue
            j = _cs_expression_end(text, j + 1, depth + 1)
            continue
        j += 1
    return n


def _cs_expression_end(text, j, depth):
    n = len(text)
    if depth > NEST_MAX:
        return n
    braces = 1
    while j < n:
        ch = text[j]
        if ch == '"' or (ch in "@$" and text[j + 1:j + 2] in ('"', "@", "$")):
            start, verbatim, interpolated = _cs_string_prefix(text, j)
            if start is not None:
                j = _cs_string_end(text, start, verbatim, interpolated, depth + 1)
                continue
        if ch == "'":
            matched = _CS_CHAR.match(text, j)
            if matched is not None:
                j = matched.end()
                continue
        if ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
            if braces == 0:
                return j + 1
        j += 1
    return n


def _cs_string_prefix(text, i):
    """i の @・$・" から始まる文字列の (" の位置, 逐語か, 補間か)。文字列でなければ (None, False, False)。"""
    j = i
    verbatim = False
    interpolated = False
    while j < len(text) and text[j] in "@$" and j - i < 4:
        if text[j] == "@":
            verbatim = True
        else:
            interpolated = True
        j += 1
    if j < len(text) and text[j] == '"':
        return j, verbatim, interpolated
    return None, False, False


def mask_csharp(text):
    """C# のコメント・文字列（逐語 @""・補間 $""・生の文字列 \"\"\"）・文字リテラルを空白にする。"""
    out = []
    i = 0
    n = len(text)
    while i < n:
        plain = _CS_PLAIN.match(text, i)
        if plain is not None:
            out.append(plain.group(0))
            i = plain.end()
            continue
        ch = text[i]
        end = None
        if ch == "\n":
            out.append(ch)
            i += 1
            continue
        if ch == "/":
            end = _cs_skip_comment(text, i)
        elif ch == "'":
            matched = _CS_CHAR.match(text, i)
            end = matched.end() if matched is not None else None
        else:
            start, verbatim, interpolated = _cs_string_prefix(text, i)
            if start is not None:
                end = _cs_string_end(text, start, verbatim, interpolated)
        if end is None:
            out.append(ch)
            i += 1
            continue
        out.append(_mask(text[i:end]))
        i = end
    return "".join(out)


# ---------------------------------------------------------------- 宣言の見出し

_JS_CLASS = re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)[^{};=]*$")
_JS_FUNCTION = re.compile(r"\bfunction\b\s*\*?\s*([A-Za-z_$][\w$]*)\s*(?:<[^{}]*>)?\s*\([\s\S]*\)\s*(?::[^{}]*)?$")
_JS_ARROW_TAIL = (r"(?:async\b\s*)?(?:function\b[\s\S]*|(?:<[^{}()]*>\s*)?\([\s\S]*\)\s*(?::[^{}=]*)?=>"
                  r"|[A-Za-z_$][\w$]*\s*=>)\s*$")
_JS_VARIABLE = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]*)?=\s*" + _JS_ARROW_TAIL)
_JS_ASSIGNED = re.compile(r"(?:^|[\s;,(])(?:[A-Za-z_$][\w$]*\.)*(#?[A-Za-z_$][\w$]*)\s*(?::[^=]*)?=\s*" + _JS_ARROW_TAIL)
_JS_PROPERTY = re.compile(r"(?:^|[\s,{])([A-Za-z_$][\w$]*)\s*:\s*" + _JS_ARROW_TAIL)
_JS_METHOD = re.compile(
    r"(?:^|[\s;}])(?:(?:public|private|protected|static|async|get|set|readonly|override|abstract|declare|accessor)\s+)*"
    r"\*?\s*(#?[A-Za-z_$][\w$]*)\s*(?:<[^{}]*>)?\s*\([\s\S]*\)\s*(?::[^{}=]*)?$")
_JS_NOT_NAMES = frozenset([
    "if", "for", "while", "switch", "catch", "with", "function", "return", "typeof", "new", "else", "do", "try",
    "finally", "await", "yield", "import", "export", "super", "in", "of", "case", "default", "throw", "delete", "void",
    "async", "const", "let", "var",
])

_CS_TYPE = re.compile(r"\b(?:class|struct|interface|enum|record(?:\s+(?:class|struct))?)\s+([A-Za-z_]\w*)[^{}]*$")
_CS_METHOD = re.compile(
    r"([A-Za-z_]\w*)\s*(?:<[^{}()]*>)?\s*\([\s\S]*\)\s*(?::\s*(?:base|this)\s*\([\s\S]*\))?\s*(?:where\s[^{}]*)?$")
_CS_PROPERTY = re.compile(
    r"(?:^|\s)(?:(?:public|private|protected|internal|static|virtual|override|abstract|sealed|new|readonly|required|"
    r"unsafe|extern|partial)\s+)+[\w<>\[\],.?:\s]*?\s([A-Za-z_]\w*)\s*$")
_CS_NEW_BEFORE = re.compile(r"\bnew\s+[\w.<>,\s]*$")
_CS_NOT_NAMES = frozenset([
    "if", "for", "foreach", "while", "switch", "catch", "using", "lock", "fixed", "return", "new", "typeof", "sizeof",
    "nameof", "default", "checked", "unchecked", "when", "base", "this", "get", "set", "init", "add", "remove", "else",
    "do", "try", "finally", "namespace", "operator", "stackalloc", "await", "throw", "in", "is", "as", "where",
])


def _balanced(header):
    """丸括弧が閉じているか（呼び出しの引数の中の関数 `describe("x", function () {` をメソッドの宣言と取り違えない）。"""
    return header.count("(") == header.count(")")


def _header_name_js(header):
    for pattern in (_JS_CLASS, _JS_FUNCTION, _JS_VARIABLE, _JS_PROPERTY, _JS_ASSIGNED, _JS_METHOD):
        matched = pattern.search(header)
        if matched is None or matched.group(1) in _JS_NOT_NAMES:
            continue
        if pattern is _JS_METHOD and not _balanced(header):
            continue
        return matched.group(1)
    return None


def _header_name_cs(header):
    matched = _CS_TYPE.search(header)
    if matched is not None:
        return matched.group(1)
    matched = _CS_METHOD.search(header)
    if (matched is not None and matched.group(1) not in _CS_NOT_NAMES and _balanced(header)
            and not _CS_NEW_BEFORE.search(header[:matched.start(1)])):
        return matched.group(1)
    matched = _CS_PROPERTY.search(header)
    if matched is not None and matched.group(1) not in _CS_NOT_NAMES:
        return matched.group(1)
    return None


# ---------------------------------------------------------------- 行ごとの表

_BRACE_EVENTS = re.compile(r"[{};\n]")


def _brace_table(masked, header_name):
    """{ } の区画から行ごとの表を作る。戻り値 (行の始めの名前の並び, その行で最初に開いた名前)。添字は 1 始まりの行。"""
    count = masked.count("\n") + 1
    names_at = [()] * (count + 2)
    opened = [None] * (count + 2)
    stack = []
    line = 1
    segment_start = 0
    for event in _BRACE_EVENTS.finditer(masked):
        ch = event.group(0)
        pos = event.start()
        if ch == "\n":
            line += 1
            names_at[line] = tuple(name for name in stack if name)
            continue
        if ch == "{":
            header = masked[max(segment_start, pos - HEADER_MAX_CHARS):pos].strip()
            name = header_name(header) if header else None
            stack.append(name)
            if name and opened[line] is None:
                opened[line] = name
        elif ch == "}" and stack:
            stack.pop()
        segment_start = pos + 1
    return names_at, opened


_PY_DEF = re.compile(r"[ \t]*(?:async[ \t]+)?def[ \t]+([^\W\d]\w*)")
_PY_CLASS = re.compile(r"[ \t]*class[ \t]+([^\W\d]\w*)")
_PY_OPENERS = "([{"
_PY_CLOSERS = ")]}"


def _python_table(masked):
    lines = masked.split("\n")
    count = len(lines)
    names_at = [()] * (count + 2)
    opened = [None] * (count + 2)
    stack = []
    depth = 0
    continued = False
    for index, raw in enumerate(lines, 1):
        line = raw.rstrip("\r")
        if depth == 0 and not continued and line.strip():
            expanded = line.expandtabs(8)
            indent = len(expanded) - len(expanded.lstrip())
            while stack and stack[-1][0] >= indent:
                stack.pop()
            names_at[index] = tuple(name for _, name in stack)
            matched = _PY_DEF.match(line) or _PY_CLASS.match(line)
            if matched is not None:
                opened[index] = matched.group(1)
                stack.append((indent, matched.group(1)))
        else:
            names_at[index] = tuple(name for _, name in stack)
        depth += sum(line.count(ch) for ch in _PY_OPENERS) - sum(line.count(ch) for ch in _PY_CLOSERS)
        depth = max(depth, 0)
        continued = line.rstrip().endswith("\\")
    return names_at, opened


_DECORATOR_LINE = re.compile(r"\s*@")
_ATTRIBUTE_LINE = re.compile(r"\s*\[[^\]]*\]\s*$|\s*\[[^\]]*\]\s*\[")


class SymbolTable(object):
    """1 ファイルの行ごとの表。at(line) が囲むシンボル（無ければ空文字）。"""

    def __init__(self, language, masked_lines, names_at, opened):
        self.language = language
        self.lines = masked_lines
        self.names_at = names_at
        self.opened = opened

    def _attached(self, line):
        """デコレータ・属性だけの行なら、続く宣言の行の番号（無ければ None）。"""
        if line < 1 or line > len(self.lines):
            return None
        text = self.lines[line - 1]
        if self.language == "csharp":
            if not _ATTRIBUTE_LINE.match(text):
                return None
        elif not _DECORATOR_LINE.match(text):
            return None
        last = min(len(self.lines), line + ATTACH_LOOKAHEAD)
        for candidate in range(line + 1, last + 1):
            if self.opened[candidate] is not None and self.names_at[candidate] == self.names_at[line]:
                return candidate
        return None

    def _brace_below(self, line):
        """宣言の行の次の行が { で始まる形（C# の Allman 形式など）なら、その { の行の番号（無ければ None）。"""
        if self.language == "python" or self.opened[line] is not None:
            return None
        last = min(len(self.lines), line + 3)
        for candidate in range(line + 1, last + 1):
            stripped = self.lines[candidate - 1].strip()
            if not stripped:
                continue
            if (stripped.startswith("{") and self.opened[candidate] is not None
                    and self.names_at[candidate] == self.names_at[line]):
                return candidate
            return None
        return None

    def at(self, line):
        if not isinstance(line, int) or isinstance(line, bool) or line < 1 or line > len(self.lines):
            return ""
        target = self._attached(line) or self._brace_below(line) or line
        names = list(self.names_at[target])
        if self.opened[target]:
            names.append(self.opened[target])
        symbol = ".".join(names)
        return symbol[:SYMBOL_MAX_CHARS]


class _EmptyTable(object):
    def at(self, line):
        return ""


def symbol_table(language, text):
    """language（language_of の値）の text の行ごとの表。seed の外の言語は常に空文字を返す表。"""
    if not isinstance(text, str) or language not in LANGUAGES:
        return _EmptyTable()
    if language == "python":
        masked = mask_python(text)
        names_at, opened = _python_table(masked)
    elif language == "csharp":
        masked = mask_csharp(text)
        names_at, opened = _brace_table(masked, _header_name_cs)
    else:
        source = vue_script_view(text) if language == "vue" else text
        masked = mask_js(source)
        names_at, opened = _brace_table(masked, _header_name_js)
    return SymbolTable(language, masked.split("\n"), names_at, opened)


def enclosing_symbol(language, text, line):
    """text の line 行目（1 始まり）を囲むシンボル。seed の外の言語・範囲外の行・見つからないときは空文字。"""
    return symbol_table(language, text).at(line)


def symbol_for(path, text, line):
    """パスの拡張子で言語を決めて enclosing_symbol を引く。"""
    return enclosing_symbol(language_of(path), text, line)
