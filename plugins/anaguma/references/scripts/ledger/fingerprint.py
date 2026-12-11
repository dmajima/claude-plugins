# 指紋（08-impl-contracts の 2.3・5.6、spec 5.2・7.1、AC-23・AC-51・LD-37）
# 指紋 = SHA-256（規則 ID・正規化パス・囲むシンボル・正規化した抜粋）。行番号に依存しない
# - 正規化した抜粋: 対象のファイルの全体を言語ごとに字句に分け（コメントを除き、文字列はそのまま）、抜粋の行の範囲に
#   かかる字句を半角空白 1 つでつないだもの。空白・改行・インデント・コメントだけの変更では変わらず、字句の変更で変わる
# - 言語は seed の 3 言語（Python・JavaScript/TypeScript〔Vue の単一ファイルの script を含む〕・C#）。それ以外（seed 外の言語・
#   設定ファイル）は symbol を空にし、抜粋は空白だけを正規化する（コメントの変更でも指紋が変わる。適用外として表に明記）
# - 囲むシンボル: 行を囲む宣言（関数・クラス・メソッド。入れ子は外側から "." でつなぐ）の名前を、同じ字句から求める
#   （enclosing_symbol。文字列とコメントの中の関数風の語は字句として宣言にならない）。seed 外の言語は常に空〔AC-51〕
# - 改行は CRLF・CR を LF に、Unicode は NFC に、先頭の BOM は除いてから扱う
#
# 台帳（ledger.py）・retest の判定（judge.py）が使う関数:
#   language_of(path)・normalize_path(path)・normalize_text(text)・lex(text, language)・
#   normalize_lines(text, line_start, line_end, language)・enclosing_symbol(text, line, language)・
#   compute(rule_key, path, symbol, normalized)・for_region(rule_key, path, text, line_start, line_end, symbol, language)・
#   find_normalized(text, digest, count, language, first)（retest で同じ抜粋を探す）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import bisect
import posixpath
import re
import unicodedata

from core import jsonio

TAG = "bb.fingerprint/1"
LANG_PYTHON = "python"
LANG_JAVASCRIPT = "javascript"
LANG_TYPESCRIPT = "typescript"
LANG_VUE = "vue"
LANG_CSHARP = "csharp"
SEED_LANGUAGES = (LANG_PYTHON, LANG_JAVASCRIPT, LANG_TYPESCRIPT, LANG_VUE, LANG_CSHARP)
EXTENSIONS = {
    ".py": LANG_PYTHON,
    ".js": LANG_JAVASCRIPT,
    ".jsx": LANG_JAVASCRIPT,
    ".mjs": LANG_JAVASCRIPT,
    ".cjs": LANG_JAVASCRIPT,
    ".ts": LANG_TYPESCRIPT,
    ".tsx": LANG_TYPESCRIPT,
    ".mts": LANG_TYPESCRIPT,
    ".cts": LANG_TYPESCRIPT,
    ".vue": LANG_VUE,
    ".cs": LANG_CSHARP,
}
_FAMILY = {LANG_PYTHON: "python", LANG_JAVASCRIPT: "js", LANG_TYPESCRIPT: "js", LANG_VUE: "vue", LANG_CSHARP: "csharp"}

KIND_WORD = "word"
KIND_STRING = "string"
KIND_PUNCT = "punct"
KIND_COMMENT = "comment"

_WORD = re.compile(r"\w+", re.UNICODE)
_JS_WORD = re.compile(r"[\w$]+", re.UNICODE)
# 空白とみなす文字（NBSP・BOM・行区切り・段落区切りは見えない文字なので、ソースに直接書かずに符号で書く）
BOM = chr(0xFEFF)
_SPACE = frozenset(" \t\r\n\f\v" + "".join(chr(code) for code in (0x00A0, 0xFEFF, 0x2028, 0x2029)))
_PY_STRING = re.compile(r"([rRbBuUfFtT]{1,2})?('''|\"\"\"|'|\")")
_JS_REGEX_AFTER_WORDS = frozenset(
    ["return", "typeof", "instanceof", "in", "of", "new", "delete", "void", "throw", "case", "do", "else", "yield", "await"]
)
_SCRIPT_BLOCK = re.compile(r"<script\b[^>]*>(.*?)</script\s*>", re.I | re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


class Token(object):
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind = kind
        self.text = text
        self.start = start
        self.end = end

    def __repr__(self):
        return "Token(%s, %r)" % (self.kind, self.text)


# ---- 言語とパス ----


def language_of(path):
    """拡張子から seed の言語（python・javascript・typescript・vue・csharp）。seed 外は None"""
    name = posixpath.basename(str(path).replace("\\", "/")).lower()
    return EXTENSIONS.get(posixpath.splitext(name)[1])


def normalize_path(path):
    """対象の中の相対パス（区切りは /・NFC・先頭の ./ と重なった / を除く）。絶対パス・.. は ValueError"""
    if not isinstance(path, str) or not path.strip():
        raise ValueError("パスが空")
    text = unicodedata.normalize("NFC", path.replace("\\", "/"))
    if text.startswith("/") or re.match(r"[A-Za-z]:", text) or "\x00" in text:
        raise ValueError("絶対パスは扱わない")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("対象の外を指すパス")
    return "/".join(parts)


def normalize_text(text):
    """先頭の BOM を除き、改行を LF に、Unicode を NFC にそろえる"""
    if text.startswith(BOM):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFC", text)


# ---- 字句（コメントを除き、文字列はそのまま）----


def _skip_to_newline(text, i):
    index = text.find("\n", i)
    return len(text) if index < 0 else index


def _scan_quoted(text, i, quote, multiline=False):
    """i は開きの引用符の位置。バックスラッシュは次の 1 文字を飛ばす。閉じの次の位置（閉じが無ければ行末か終端）"""
    n = len(text)
    j = i + len(quote)
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if text.startswith(quote, j):
            return j + len(quote)
        if ch == "\n" and not multiline:
            return j
        j += 1
    return n


def _lex_python(text, base=0, keep_comments=False):
    tokens = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in _SPACE:
            i += 1
            continue
        if ch == "\\" and text.startswith("\n", i + 1):
            i += 2
            continue
        if ch == "#":
            end = _skip_to_newline(text, i)
            if keep_comments:
                tokens.append(Token(KIND_COMMENT, text[i:end], base + i, base + end))
            i = end
            continue
        match = _PY_STRING.match(text, i)
        if match is not None and (match.group(1) is None or i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            quote = match.group(2)
            start_quote = match.start(2)
            end = _scan_quoted(text, start_quote, quote, multiline=len(quote) == 3)
            tokens.append(Token(KIND_STRING, text[i:end], base + i, base + end))
            i = end
            continue
        match = _WORD.match(text, i)
        if match is not None and match.end() > i:
            tokens.append(Token(KIND_WORD, match.group(), base + i, base + match.end()))
            i = match.end()
            continue
        tokens.append(Token(KIND_PUNCT, ch, base + i, base + i + 1))
        i += 1
    return tokens


def _regex_allowed(previous):
    if previous is None:
        return True
    if previous.kind == KIND_WORD:
        return previous.text in _JS_REGEX_AFTER_WORDS
    if previous.kind == KIND_STRING:
        return False
    return previous.text not in (")", "]", "}")


def _scan_js_regex(text, i):
    n = len(text)
    j = i + 1
    in_class = False
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "\n":
            return j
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
    return n


def _scan_js_template(text, i):
    """i は開きのバッククォート。${ } の中は式として読み、入れ子のテンプレートと文字列を飛ばす"""
    n = len(text)
    j = i + 1
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "`":
            return j + 1
        if text.startswith("${", j):
            j = _scan_braced(text, j + 2, "js")
            continue
        j += 1
    return n


def _scan_braced(text, j, family):
    """{ の直後から、対応する } の次の位置まで（文字列・コメント・入れ子の { } を飛ばす）"""
    n = len(text)
    depth = 0
    while j < n:
        ch = text[j]
        if text.startswith("//", j):
            j = _skip_to_newline(text, j)
            continue
        if text.startswith("/*", j):
            end = text.find("*/", j + 2)
            j = n if end < 0 else end + 2
            continue
        if family == "js" and ch == "`":
            j = _scan_js_template(text, j)
            continue
        if family == "csharp" and ch in "$@" and _CS_STRING.match(text, j):
            j = _scan_cs_string(text, j)
            continue
        if ch in "'\"":
            j = _scan_quoted(text, j, ch)
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                return j + 1
            depth -= 1
        j += 1
    return n


def _lex_js(text, base=0, keep_comments=False):
    tokens = []
    n = len(text)
    i = 0
    previous = None
    while i < n:
        ch = text[i]
        if ch in _SPACE:
            i += 1
            continue
        if text.startswith("//", i):
            end = _skip_to_newline(text, i)
            if keep_comments:
                tokens.append(Token(KIND_COMMENT, text[i:end], base + i, base + end))
            i = end
            continue
        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            end = n if close < 0 else close + 2
            if keep_comments:
                tokens.append(Token(KIND_COMMENT, text[i:end], base + i, base + end))
            i = end
            continue
        token = None
        if ch in "'\"":
            end = _scan_quoted(text, i, ch)
            token = Token(KIND_STRING, text[i:end], base + i, base + end)
        elif ch == "`":
            end = _scan_js_template(text, i)
            token = Token(KIND_STRING, text[i:end], base + i, base + end)
        elif ch == "/" and _regex_allowed(previous):
            end = _scan_js_regex(text, i)
            token = Token(KIND_STRING, text[i:end], base + i, base + end)
        else:
            match = _JS_WORD.match(text, i)
            if match is not None and match.end() > i:
                token = Token(KIND_WORD, match.group(), base + i, base + match.end())
            else:
                token = Token(KIND_PUNCT, ch, base + i, base + i + 1)
        tokens.append(token)
        previous = token
        i = token.end - base
    return tokens


_CS_STRING = re.compile(r"(\$*)(@?)(\$*)(\"+)")


def _scan_cs_string(text, i):
    """C# の文字列（通常・逐語 @"..."・補間 $"..."・生 \"\"\"...\"\"\"）。閉じの次の位置"""
    n = len(text)
    match = _CS_STRING.match(text, i)
    dollars = len(match.group(1)) + len(match.group(3))
    verbatim = bool(match.group(2))
    quotes = match.group(4)
    if not verbatim and len(quotes) >= 3:
        close = text.find(quotes, match.end(4))
        return n if close < 0 else close + len(quotes)
    if not verbatim and len(quotes) == 2:
        return match.end(4)
    j = match.start(4) + 1
    while j < n:
        ch = text[j]
        if verbatim:
            if ch == '"':
                if text.startswith('""', j):
                    j += 2
                    continue
                return j + 1
        else:
            if ch == "\\":
                j += 2
                continue
            if ch == '"':
                return j + 1
            if ch == "\n":
                return j
        if dollars and ch == "{":
            if text.startswith("{{", j):
                j += 2
                continue
            j = _scan_braced(text, j + 1, "csharp")
            continue
        j += 1
    return n


def _lex_csharp(text, base=0, keep_comments=False):
    tokens = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in _SPACE:
            i += 1
            continue
        if text.startswith("//", i):
            end = _skip_to_newline(text, i)
            if keep_comments:
                tokens.append(Token(KIND_COMMENT, text[i:end], base + i, base + end))
            i = end
            continue
        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            end = n if close < 0 else close + 2
            if keep_comments:
                tokens.append(Token(KIND_COMMENT, text[i:end], base + i, base + end))
            i = end
            continue
        if ch in '$@"' and _CS_STRING.match(text, i):
            end = _scan_cs_string(text, i)
            tokens.append(Token(KIND_STRING, text[i:end], base + i, base + end))
            i = end
            continue
        if ch == "'":
            end = _scan_quoted(text, i, "'")
            tokens.append(Token(KIND_STRING, text[i:end], base + i, base + end))
            i = end
            continue
        match = _WORD.match(text, i)
        if match is not None and match.end() > i:
            tokens.append(Token(KIND_WORD, match.group(), base + i, base + match.end()))
            i = match.end()
            continue
        tokens.append(Token(KIND_PUNCT, ch, base + i, base + i + 1))
        i += 1
    return tokens


def _lex_generic(text, base=0):
    tokens = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in _SPACE:
            i += 1
            continue
        match = _WORD.match(text, i)
        if match is not None and match.end() > i:
            tokens.append(Token(KIND_WORD, match.group(), base + i, base + match.end()))
            i = match.end()
            continue
        tokens.append(Token(KIND_PUNCT, ch, base + i, base + i + 1))
        i += 1
    return tokens


def _lex_vue(text, keep_comments=False):
    """Vue の単一ファイル: <script> の中は JavaScript/TypeScript の規則、外は HTML のコメントを除いて空白だけを正規化"""
    tokens = []
    position = 0
    for match in _SCRIPT_BLOCK.finditer(text):
        inner_start, inner_end = match.span(1)
        tokens.extend(_lex_outside(text, position, inner_start))
        tokens.extend(_lex_js(text[inner_start:inner_end], base=inner_start, keep_comments=keep_comments))
        position = inner_end
    tokens.extend(_lex_outside(text, position, len(text)))
    return tokens


def _lex_outside(text, start, end):
    segment = text[start:end]
    tokens = []
    position = 0
    for match in _HTML_COMMENT.finditer(segment):
        tokens.extend(_lex_generic(segment[position : match.start()], base=start + position))
        position = match.end()
    tokens.extend(_lex_generic(segment[position:], base=start + position))
    return tokens


def lex(text, language, keep_comments=False):
    """正規化した全文（normalize_text の後）を字句に分ける。language が seed 外（None ほか）は空白で区切るだけ"""
    family = _FAMILY.get(language)
    if family == "python":
        return _lex_python(text, keep_comments=keep_comments)
    if family == "js":
        return _lex_js(text, keep_comments=keep_comments)
    if family == "vue":
        return _lex_vue(text, keep_comments=keep_comments)
    if family == "csharp":
        return _lex_csharp(text, keep_comments=keep_comments)
    return _lex_generic(text)


# ---- 行と範囲 ----


class LineIndex(object):
    """全文の行の開始位置（1 始まりの行番号 ↔ 位置）"""

    def __init__(self, text):
        self.starts = [0]
        index = text.find("\n")
        while index >= 0:
            self.starts.append(index + 1)
            index = text.find("\n", index + 1)
        self.size = len(text)

    def line_of(self, offset):
        return bisect.bisect_right(self.starts, offset)

    def span(self, line_start, line_end):
        """行の範囲 [line_start, line_end] の位置 [start, end)（改行を含めない）"""
        if line_start < 1 or line_end < line_start or line_end > len(self.starts):
            raise ValueError("行の範囲が違う")
        start = self.starts[line_start - 1]
        end = self.starts[line_end] - 1 if line_end < len(self.starts) else self.size
        return start, end

    @property
    def count(self):
        return len(self.starts)


def region_tokens(tokens, start, end):
    """[start, end) の中で始まる字句（コメントを除く。複数行の文字列は終わりが範囲の外でも全体を含める）。
    範囲の前で始まった文字列の続きは含めない（retest で連続した字句の並びとして探せる形にする）"""
    return [token for token in tokens if start <= token.start < end and token.kind != KIND_COMMENT]


def join_tokens(texts):
    return " ".join(texts)


def normalize_lines(text, line_start, line_end, language, tokens=None, index=None):
    """全文（normalize_text の後）の行の範囲の (正規化した抜粋, 字句の数)"""
    index = index or LineIndex(text)
    start, end = index.span(line_start, line_end)
    tokens = lex(text, language) if tokens is None else tokens
    picked = region_tokens(tokens, start, end)
    return join_tokens(token.text for token in picked), len(picked)


# ---- 指紋 ----


def compute(rule_key, path, symbol, normalized):
    """指紋（64 桁）。rule_key は規則 ID（無ければ観点の ID か助言の ID）、path は normalize_path の後"""
    if not isinstance(rule_key, str) or not rule_key:
        raise ValueError("規則 ID が無い")
    if language_of(path) is None:
        symbol = ""
    payload = [TAG, rule_key, normalize_path(path), symbol or "", normalized]
    return jsonio.sha256_obj(payload)


def for_region(rule_key, path, text, line_start, line_end, symbol="", language=None, tokens=None):
    """全文（normalize_text の後）の行の範囲から {fingerprint, normalized, digest, tokens, first}。
    language は既定で拡張子から。digest・tokens・first は retest の照合の条件（抜粋の本文は台帳に残さない）"""
    language = language_of(path) if language is None else language
    normalized, count = normalize_lines(text, line_start, line_end, language, tokens=tokens)
    first = normalized.split(" ", 1)[0] if normalized else ""
    return {
        "fingerprint": compute(rule_key, path, symbol, normalized),
        "normalized": normalized,
        "digest": snippet_digest(normalized),
        "tokens": count,
        "first": jsonio.sha256_hex(first)[:16],
    }


def snippet_digest(normalized):
    """正規化した抜粋の SHA-256（retest の照合の条件に残す。抜粋の本文は台帳に残さない）"""
    return jsonio.sha256_hex(normalized)


def find_normalized(text, digest, count, language, first=None):
    """全文（normalize_text の後）の中で、連続した count 個の字句の正規化した抜粋の SHA-256 が digest に一致する範囲を探す。
    first は先頭の字句の SHA-256 の先頭 16 桁（for_region の first。あれば先に絞る）。
    [(行の始め, 行の終わり)] を返す（retest の静的再検査で同じ抜粋が残っているかを見る）"""
    if count < 1:
        return []
    tokens = [token for token in lex(text, language) if token.kind != KIND_COMMENT]
    index = LineIndex(text)
    found = []
    for begin in range(0, len(tokens) - count + 1):
        if first is not None and jsonio.sha256_hex(tokens[begin].text)[:16] != first:
            continue
        window = tokens[begin : begin + count]
        if snippet_digest(join_tokens(token.text for token in window)) == digest:
            last = window[-1]
            found.append((index.line_of(window[0].start), index.line_of(max(last.end - 1, last.start))))
    return found


# ---- 囲むシンボル ----

_NEWLINE_NOT_CONTINUED = re.compile(r"(?<!\\)\n")
_JS_CONTROL = frozenset(
    ["if", "for", "while", "switch", "catch", "with", "return", "typeof", "do", "else", "try", "finally", "await",
     "yield", "new", "in", "of", "case", "throw", "delete", "void", "super", "import", "export", "default"]
)
_JS_TYPE_DECL = frozenset(["class", "interface", "enum", "namespace", "module"])
_CS_CONTROL = frozenset(
    ["if", "for", "foreach", "while", "switch", "catch", "using", "lock", "fixed", "else", "try", "finally", "do",
     "checked", "unchecked", "unsafe", "new", "return", "await", "base", "this", "typeof", "sizeof", "nameof",
     "default", "when", "in", "is", "as", "throw", "yield", "delegate", "stackalloc"]
)
_CS_TYPE_DECL = frozenset(["class", "struct", "interface", "record", "enum"])
_CS_ACCESSORS = frozenset(["get", "set", "init", "add", "remove"])
_LOOKBACK = 80


def _is_punct(token, text):
    return token is not None and token.kind == KIND_PUNCT and token.text == text


def _is_word(token):
    return token is not None and token.kind == KIND_WORD


def _match_back(tokens, close_index, open_text, close_text):
    """close_index の閉じ括弧に対応する開き括弧の位置（無ければ None）"""
    depth = 0
    for j in range(close_index, max(-1, close_index - 4000), -1):
        token = tokens[j]
        if token.kind != KIND_PUNCT:
            continue
        if token.text == close_text:
            depth += 1
        elif token.text == open_text:
            depth -= 1
            if depth == 0:
                return j
    return None


def _skip_generics_back(tokens, index):
    """index が > なら対応する < の前の位置、そうでなければ index"""
    if index >= 0 and _is_punct(tokens[index], ">"):
        lt = _match_back(tokens, index, "<", ">")
        if lt is not None:
            return lt - 1
    return index


def _is_arrow(tokens, k):
    """tokens[k] と tokens[k+1] が隣り合った = > か"""
    return (
        k + 1 < len(tokens)
        and _is_punct(tokens[k], "=")
        and _is_punct(tokens[k + 1], ">")
        and tokens[k].end == tokens[k + 1].start
    )


def _paren_before_brace(tokens, k):
    """{ の前の引数の閉じ括弧の位置（直前の ) か、戻り値の型注釈 ): T や where 制約の前の )）。無ければ None"""
    if k >= 1 and _is_punct(tokens[k - 1], ")"):
        return k - 1
    for j in range(k - 1, max(-1, k - _LOOKBACK), -1):
        token = tokens[j]
        if token.kind == KIND_PUNCT and token.text in ";{}=":
            return None
        if _is_punct(token, ")") and j + 1 < k and (_is_punct(tokens[j + 1], ":") or (_is_word(tokens[j + 1]) and tokens[j + 1].text == "where")):
            return j
    return None


def _assigned_name(tokens, index):
    """index の前が「名前 =」か「名前 :」なら名前（無名の関数・ラムダの名前）"""
    j = index - 1
    while j >= 0 and _is_word(tokens[j]) and tokens[j].text == "async":
        j -= 1
    if j >= 1 and tokens[j].kind == KIND_PUNCT and tokens[j].text in ("=", ":") and _is_word(tokens[j - 1]):
        if tokens[j].text == "=" and j + 1 < len(tokens) and _is_punct(tokens[j + 1], "="):
            return None
        if tokens[j - 1].text in _JS_CONTROL:
            return None
        return tokens[j - 1].text
    return None


def _js_arrow_name(tokens, eq):
    """= > の = の位置から、アロー関数の代入先の名前"""
    j = eq - 1
    if j >= 0 and _is_punct(tokens[j], ")"):
        opening = _match_back(tokens, j, "(", ")")
        if opening is None:
            return None
        j = opening
    elif j >= 0 and _is_word(tokens[j]):
        pass
    else:
        paren = None
        for m in range(j, max(-1, j - _LOOKBACK), -1):
            if _is_punct(tokens[m], ")") and m + 1 <= j and _is_punct(tokens[m + 1], ":"):
                paren = m
                break
        if paren is None:
            return None
        opening = _match_back(tokens, paren, "(", ")")
        if opening is None:
            return None
        j = opening
    return _assigned_name(tokens, j)


def _js_brace(tokens, k, stack):
    if k == 0:
        return None, "block"
    if k >= 2 and _is_arrow(tokens, k - 2):
        return _js_arrow_name(tokens, k - 2), "function"
    paren = _paren_before_brace(tokens, k)
    if paren is not None:
        opening = _match_back(tokens, paren, "(", ")")
        if opening is None:
            return None, "block"
        before = _skip_generics_back(tokens, opening - 1)
        if before < 0 or not _is_word(tokens[before]):
            return None, "block"
        word = tokens[before].text
        if word in _JS_CONTROL:
            return None, "block"
        if word == "function":
            return _assigned_name(tokens, before), "function"
        return word, "function"
    for j in range(k - 1, max(-1, k - _LOOKBACK), -1):
        token = tokens[j]
        if token.kind == KIND_PUNCT and token.text in ";{}":
            break
        if _is_word(token) and token.text in _JS_TYPE_DECL and j + 1 < k and _is_word(tokens[j + 1]):
            return tokens[j + 1].text, "type"
    return None, "block"


def _cs_method_name(tokens, paren):
    """引数の閉じ括弧の位置から、メソッド・コンストラクタ・ローカル関数の名前（制御の構文なら None）"""
    opening = _match_back(tokens, paren, "(", ")")
    if opening is None:
        return None
    before = _skip_generics_back(tokens, opening - 1)
    if before < 0 or not _is_word(tokens[before]):
        return None
    word = tokens[before].text
    if word in ("base", "this") and before >= 2 and _is_punct(tokens[before - 1], ":") and _is_punct(tokens[before - 2], ")"):
        return _cs_method_name(tokens, before - 2)
    if word in _CS_CONTROL:
        return None
    if before >= 1 and _is_word(tokens[before - 1]) and tokens[before - 1].text == "new":
        return None
    return word


def _cs_brace(tokens, k, stack):
    if k == 0:
        return None, "block"
    if k >= 2 and _is_arrow(tokens, k - 2):
        return None, "block"
    for j in range(k - 1, max(-1, k - _LOOKBACK), -1):
        token = tokens[j]
        if token.kind == KIND_PUNCT and token.text in ";{}":
            break
        if _is_word(token) and token.text in _CS_TYPE_DECL:
            n = j + 1
            while n < k and _is_word(tokens[n]) and tokens[n].text in ("struct", "class"):
                n += 1
            if n < k and _is_word(tokens[n]):
                return tokens[n].text, "type"
        if _is_word(token) and token.text == "namespace":
            return None, "namespace"
    previous = tokens[k - 1]
    if _is_word(previous) and previous.text in _CS_ACCESSORS and stack and stack[-1][1] == "property":
        return None, "accessor"
    paren = _paren_before_brace(tokens, k)
    if paren is not None:
        name = _cs_method_name(tokens, paren)
        return (name, "method") if name else (None, "block")
    if _is_word(previous) and previous.text not in _CS_CONTROL and stack and stack[-1][1] == "type":
        return previous.text, "property"
    return None, "block"


def _cs_expression_member(tokens, eq, stack):
    """型の本体で => の式形式のメンバー（int F(x) => ...; / int X => ...;）の名前"""
    if not stack or stack[-1][1] != "type" or eq == 0:
        return None
    previous = tokens[eq - 1]
    if _is_punct(previous, ")"):
        return _cs_method_name(tokens, eq - 1)
    if _is_word(previous) and previous.text not in _CS_CONTROL:
        return previous.text
    return None


def _brace_symbol(tokens, line, index, family):
    """波括弧の言語（JavaScript/TypeScript・Vue・C#）の囲むシンボル"""
    if line - 1 >= len(index.starts):
        return ""
    line_start = index.starts[line - 1]
    line_end = index.starts[line] if line < len(index.starts) else index.size + 1
    stack = []
    at_start = None
    same_line = None
    for k, token in enumerate(tokens):
        if at_start is None and token.start >= line_start:
            at_start = [name for name, kind in stack if name and kind != "namespace"]
        if token.start >= line_end:
            break
        if token.kind != KIND_PUNCT:
            continue
        if token.text == "{":
            if family == "csharp":
                name, kind = _cs_brace(tokens, k, stack)
            else:
                name, kind = _js_brace(tokens, k, stack)
            stack.append((name, kind))
            if token.start >= line_start and name and kind != "namespace" and same_line is None:
                same_line = name
        elif token.text == "}":
            while stack and stack[-1][1] == "expr":
                stack.pop()
            if stack:
                stack.pop()
        elif token.text == ";" and stack and stack[-1][1] == "expr":
            stack.pop()
        elif family == "csharp" and _is_arrow(tokens, k):
            name = _cs_expression_member(tokens, k, stack)
            if name:
                stack.append((name, "expr"))
                if token.start >= line_start and same_line is None:
                    same_line = name
    if at_start is None:
        at_start = [name for name, kind in stack if name and kind != "namespace"]
    if same_line is not None:
        at_start = at_start + [same_line]
    return ".".join(at_start)


def _python_symbol(text, tokens, line, index):
    """Python の囲むシンボル（論理行の先頭の字句のインデントで def・class の入れ子をたどる）"""
    starts = []
    depth = 0
    previous = None
    for i, token in enumerate(tokens):
        if previous is None or (depth == 0 and _NEWLINE_NOT_CONTINUED.search(text, previous.end, token.start)):
            starts.append(i)
        if token.kind == KIND_PUNCT:
            if token.text in "([{":
                depth += 1
            elif token.text in ")]}" and depth > 0:
                depth -= 1
        previous = token
    stack = []
    for begin in starts:
        first = tokens[begin]
        if index.line_of(first.start) > line:
            break
        line_start = index.starts[index.line_of(first.start) - 1]
        indent = len(text[line_start : first.start].expandtabs(8))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        j = begin
        if _is_word(tokens[j]) and tokens[j].text == "async" and j + 1 < len(tokens):
            j += 1
        if _is_word(tokens[j]) and tokens[j].text in ("def", "class") and j + 1 < len(tokens) and _is_word(tokens[j + 1]):
            stack.append((indent, tokens[j + 1].text))
    return ".".join(name for _indent, name in stack)


def enclosing_symbol(text, line, language, tokens=None, index=None):
    """全文（normalize_text の後）の line 行（1 始まり）を囲む宣言の名前（外側から "." でつなぐ）。
    宣言の行そのもの（def の行・{ の行）はその宣言を含める。seed 外の言語・宣言の外は """
    family = _FAMILY.get(language)
    if family is None:
        return ""
    index = index or LineIndex(text)
    tokens = [token for token in (lex(text, language) if tokens is None else tokens) if token.kind != KIND_COMMENT]
    if family == "python":
        return _python_symbol(text, tokens, line, index)
    return _brace_symbol(tokens, line, index, "csharp" if family == "csharp" else "js")
