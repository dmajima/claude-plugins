# 報告書と封筒の秘匿
# - マスクの実装は 1 つ: 既知の形式（references/evidence/secret-patterns.json・pii-patterns.json）の当て方と伏せ方は
#   ledger/ledger.py の mask_text が正本で、ここはそれを呼ぶ（report → ledger の向き。ledger から report は呼ばない）
# - ここに足すのは報告書と封筒に固有の処理だけ:
#   1. 変形した値の走査（変形を含む秘匿の走査）: 百分率符号化・\u と \x の逃がし・HTML の文字参照を解いた行と、
#      base64・base64url・16 進の塊を解いた文にも同じ形式を当て、当たれば伏せる（解いた行は伏せた形に置き換え、
#      塊は「符号化された値」の印に置き換える）
#   2. 機械の値（32・40・64 桁の 16 進・run_id・finding_id・bb.sh の命令・ENTRY〔bb.sh の絶対パスの綴り〕）だけの文字列は
#      封筒で変えない（16 進やプラグインの場所の中の数字の並びがカード番号や電話番号の形に偶然当たり、next の命令や照合の値が
#      壊れないように。ENTRY は B01 の data.entry と next の命令の中で同じ綴りでなければならない）
#   3. Markdown への埋め込み: 隠し文字と制御文字を見える印にし、伏せてから、対象由来・エージェント・利用者の文を
#      コードブロックに入れるか、記号を逃がして 1 行に入れる（HTML にしたときにタグやリンクとして働かないように）
# - 封筒の sanitizer（core/output.py の configure に entry/dispatch.py が渡す形）は mask_text(text) -> text。
#   例外を外に出さない（検査ができないときは、その文字列を伏せた印に置き換える。fail-closed）
# - 報告書の側（report_render.py）は mask・mask_with_findings・inline・cell・code_block を使う。こちらは検査が
#   できなければ MaskError（終了コード 1）で止め、報告書を書かない
# - 検出は既知の形式に限る（形式の外の秘密と個人情報は漏れ得る。報告書の章頭に注記する）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import binascii
import html
import re

from core import BBError, hiddenchars, schema
from ledger import ledger as ledger_mod

MASK_PREFIX = ledger_mod.MASK_PREFIX
PII_PREFIX = ledger_mod.PII_PREFIX
CARD_PREFIX = ledger_mod.CARD_PREFIX
MARKERS = (MASK_PREFIX, PII_PREFIX, CARD_PREFIX)
# 検査ができないときに文字列ごと置き換える印（伏せた印なので、もう一度伏せ直されない）
REDACTED = MASK_PREFIX + ": 秘匿の検査ができないため表示しません］"
NESTED = MASK_PREFIX + ": 符号化を重ねた値を含む行のため表示しません］"
MASK_PASSES = 4  # 符号化を重ねた値を解いて伏せる回数の上限
ENCODED_LABELS = ("base64", "16 進")
TOKEN_MIN_CHARS = 20      # 解く塊の最短（短い語を符号として読まない）
DECODED_MIN_CHARS = 8     # 解いた文の最短
PRINTABLE_RATIO = 0.9     # 解いた文を「文」とみなす印字可能な文字の割合
CELL_MAX_CHARS = 40       # 表の 1 セル
ELLIPSIS = "…"
FENCE_LANGS = ("text", "diff", "python", "javascript", "typescript", "vue", "csharp", "json", "yaml")


class MaskError(BBError):
    """秘匿の検査ができない（形式の一覧が読めない・検査の誤り）。報告書を書かない（終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


# ---- 機械の値（封筒で変えない文字列）----

_PROTECTED = re.compile(
    "|".join(
        (
            r"[0-9a-f]{32}",
            r"[0-9a-f]{40}",
            r"[0-9a-f]{64}",
            schema.RUN_ID,
            schema.FINDING_ID,
            # bb.sh の命令（許可の形。ENTRY に " と制御文字を含まず、REST は英数字と ._- の語だけ）
            r'bash "[^"\x00-\x1f\x7f]+"(?: [A-Za-z0-9._-]+)+',
            # ENTRY だけの文字列（B01 の data.entry。上の命令の中の ENTRY と同じ文字の範囲の、/entry/bb.sh で終わる絶対パス）。
            # 命令だけを素通しにすると、プラグインの場所にカード番号の形の数字の並びがあるとき data.entry だけが伏せられ、
            # data.entry で組み立てる命令が next の命令と食い違う
            r'(?:/|[A-Za-z]:/)[^"\x00-\x1f\x7f]*/entry/bb\.sh',
        )
    )
)


def is_protected(text):
    """機械の値だけの文字列か（封筒の sanitizer はこれを変えない）"""
    return isinstance(text, str) and _PROTECTED.fullmatch(text) is not None


# ---- 隠し文字と制御文字（ソースに文字そのものを書かず、符号位置の範囲から実行時に組み立てる）----
# 隠し文字の表は core/hiddenchars の 1 つ（前のこのモジュールの一覧と Unicode の Cf のすべて）を、tree/git_ro の
# has_control_characters・tree/tree_guard の表示の置き換えと共有する。改行とタブは表に入らない（CR は先に LF にそろえる）

# ASCII だけの文字列の速い経路（表の中の ASCII の制御文字）
_ASCII_TABLE = dict((code, "［U+%04X］" % code) for code in range(0x80) if hiddenchars.is_hidden(chr(code)))


def _mark(ch):
    return "［U+%04X］" % ord(ch) if hiddenchars.is_hidden(ch) else ch


def scrub(text):
    """改行を LF にそろえ、隠し文字の表（core/hiddenchars。制御文字〔改行とタブを除く〕・方向の制御・幅の無い文字・タグ文字・
    書式の文字など）の文字を見える印（［U+202E］など）にする"""
    if not isinstance(text, str):
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.isascii():
        return text.translate(_ASCII_TABLE)
    return "".join(_mark(ch) for ch in text)


# ---- 変形した値の走査 ----

_LINE_HINT = re.compile(
    r"%[0-9A-Fa-f]{2}|\\u[0-9A-Fa-f]{4}|\\x[0-9A-Fa-f]{2}|&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});"
)
_PERCENT_RUN = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
_HEX_ESCAPE_RUN = re.compile(r"(?:\\x[0-9A-Fa-f]{2})+")
_UNICODE_ESCAPE = re.compile(r"\\u([0-9A-Fa-f]{4})")
# 塊の本体に = を含めない（key=値 の形の値だけを塊にする。= は末尾の詰め物だけ）
_TOKEN = re.compile(r"[A-Za-z0-9+/_-]{%d,}={0,2}" % TOKEN_MIN_CHARS)
_HEX_TOKEN = re.compile(r"(?:[0-9A-Fa-f]{2})+")
_B64_STD = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_B64_URL = re.compile(r"[A-Za-z0-9_-]+={0,2}")


def _bytes_of(run, width):
    r"""%41%42（width 3）・\x41\x42（width 4）の並びのバイト列"""
    return bytes(int(run[index + width - 2 : index + width], 16) for index in range(0, len(run), width))


def _unicode_char(match):
    code = int(match.group(1), 16)
    if 0xD800 <= code <= 0xDFFF:
        return match.group(0)
    return chr(code)


def decode_escapes(line):
    """百分率符号化・\\x・\\u の逃がし・HTML の文字参照を 1 回ずつ解いた文"""
    text = _PERCENT_RUN.sub(lambda match: _bytes_of(match.group(0), 3).decode("utf-8", "replace"), line)
    text = _HEX_ESCAPE_RUN.sub(lambda match: _bytes_of(match.group(0), 4).decode("utf-8", "replace"), text)
    text = _UNICODE_ESCAPE.sub(_unicode_char, text)
    return html.unescape(text)


def _mask_decoded_lines(text):
    """逃がしを解くと既知の形式に当たる行を、解いて伏せた形に置き換える（行の中の文脈ごと見る）"""
    if not _LINE_HINT.search(text):
        return text, []
    out = []
    found = []
    for line in text.split("\n"):
        if _LINE_HINT.search(line):
            decoded = decode_escapes(line)
            if decoded != line:
                masked, hits = ledger_mod.mask_text(decoded)
                if hits:
                    out.append(scrub(masked).replace("\n", " "))
                    found.extend(dict(hit, transform="escape") for hit in hits)
                    continue
        out.append(line)
    return "\n".join(out), found


def _decode_candidates(token):
    """塊を解いたバイト列の候補 [(符号の名前, バイト列)]（16 進・base64・base64url）"""
    out = []
    if len(token) % 2 == 0 and _HEX_TOKEN.fullmatch(token):
        try:
            out.append(("16 進", binascii.unhexlify(token)))
        except (binascii.Error, ValueError):
            pass
    stripped = token.rstrip("=")
    if stripped and "=" not in stripped:
        padded = stripped + "=" * (-len(stripped) % 4)
        if _B64_STD.fullmatch(token):
            try:
                out.append(("base64", base64.b64decode(padded, validate=True)))
            except (binascii.Error, ValueError):
                pass
        if ("-" in token or "_" in token) and _B64_URL.fullmatch(token):
            try:
                out.append(("base64", base64.urlsafe_b64decode(padded)))
            except (binascii.Error, ValueError):
                pass
    return out


def _readable(data):
    """バイト列が UTF-8 の文として読めれば文（印字可能な文字が 9 割以上・8 文字以上）、読めなければ None"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if len(text) < DECODED_MIN_CHARS:
        return None
    printable = sum(1 for ch in text if ch.isprintable() or ch in "\n\t\r")
    return text if printable >= PRINTABLE_RATIO * len(text) else None


def _mask_encoded_tokens(text):
    """base64・16 進の塊を解いた文が既知の形式に当たれば、塊を「符号化された値」の印に置き換える"""
    found = []

    def replace(match):
        token = match.group(0)
        for label, data in _decode_candidates(token):
            decoded = _readable(data)
            if decoded is None:
                continue
            hits = ledger_mod.mask_text(decoded)[1]
            if hits:
                found.extend(dict(hit, transform=label) for hit in hits)
                return "%s: 符号化された値（%s）・%d 文字］" % (MASK_PREFIX, label, len(token))
        return token

    return _TOKEN.sub(replace, text), found


# ---- 伏せる ----


def _mask_once(text):
    """1 回分の (伏せた文, 検出)。変形した値は 1 段だけ解く"""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else "", []
    try:
        masked, hits = ledger_mod.mask_text(text)
        found = [dict(hit, transform=None) for hit in hits]
        masked, more = _mask_decoded_lines(masked)
        found.extend(more)
        masked, more = _mask_encoded_tokens(masked)
        found.extend(more)
    except BBError as exc:
        raise MaskError("秘匿の検査ができません（%s）。伏せられないので書きません" % exc.message)
    except (re.error, ValueError, TypeError, KeyError) as exc:
        raise MaskError("秘匿の検査ができません（%s）。伏せられないので書きません" % exc.__class__.__name__)
    return masked, found


def mask_with_findings(text):
    """(伏せた文, 検出 [{family, kind, length, transform}])。transform は None（そのまま）・escape・base64・16 進。
    伏せた後の文（［伏せた値…］など）は伏せ直さない。検査ができなければ MaskError。
    符号化を重ねた値は、解いて伏せるたびに次の段が現れるので、当たりが無くなるまで繰り返す（MASK_PASSES 回まで）。それでも当たる行は、
    行ごと印に置き換える。伏せた文をもう一度走査すると、必ず空になる（対象の文 1 つで報告書を作れなくされないため）"""
    masked, found = _mask_once(text)
    hits = found
    for _pass in range(MASK_PASSES - 1):
        if not hits:
            return masked, found
        masked, hits = _mask_once(masked)
        found = found + hits
    if hits and _mask_once(masked)[1]:
        masked = "\n".join(NESTED if _mask_once(line)[1] else line for line in masked.split("\n"))
        if _mask_once(masked)[1]:
            masked = NESTED
    return masked, found


def mask(text):
    """伏せた文（報告書の側。検査ができなければ MaskError）"""
    return mask_with_findings(text)[0]


def scan(text):
    """伏せずに検出だけを返す（書く前の最後の走査。空なら伏せ残しなし）"""
    return mask_with_findings(text)[1]


def mask_text(text):
    """封筒の sanitizer（core/output.py が封筒の文字列ごとに呼ぶ）。text -> text。例外を外に出さない。
    機械の値だけの文字列はそのまま返す。検査ができないときは文字列を伏せた印に置き換える（fail-closed）"""
    if not isinstance(text, str) or not text:
        return text
    if is_protected(text):
        return text
    try:
        return mask_with_findings(text)[0]
    except Exception:
        return REDACTED


def count_markers(text):
    """文の中の伏せた印の数（伏せた値・個人情報・カード番号）"""
    if not isinstance(text, str):
        return 0
    return sum(text.count(prefix) for prefix in MARKERS)


# ---- Markdown への埋め込み ----

_MD_SPECIAL = frozenset("\\`*_[]<>|&~")
_LEADING_MARK = re.compile(r"[#+=-]")
_LEADING_NUMBER = re.compile(r"[0-9]+(?=[.)])")
_BACKTICKS = re.compile(r"`+")
_FENCE_LINE = re.compile(r"(`{3,})[A-Za-z0-9]*")


def escape_markdown(text, start=False):
    """1 行の文の Markdown の記号を逃がす（強調・コード・リンク・HTML・表の区切り・取り消し線・文字参照）。
    start（行頭に置く文）のときは、見出し・箇条・番号つきの箇条の印になる先頭の文字も逃がす"""
    out = "".join("\\" + ch if ch in _MD_SPECIAL else ch for ch in text)
    if not start:
        return out
    if _LEADING_MARK.match(out):
        return "\\" + out
    number = _LEADING_NUMBER.match(out)
    if number:
        return out[: number.end()] + "\\" + out[number.end() :]
    return out


def _fit(plain, limit, start=False):
    """逃がした後の長さが limit 以内になるように末尾を切り、切ったら … を付ける"""
    escaped = escape_markdown(plain, start)
    if len(escaped) <= limit:
        return escaped
    cut = plain[:limit]
    while cut:
        cut = cut[:-1]
        escaped = escape_markdown(cut.rstrip() + ELLIPSIS, start)
        if len(escaped) <= limit:
            return escaped
    return ELLIPSIS


def one_line(text):
    """1 行に埋め込む文: 隠し文字を印に → 伏せる → 空白を 1 つに → もう一度伏せる（行をつなぐと形ができる値が残らないように）"""
    return mask(" ".join(mask(scrub(text)).split()))


def blocks(text):
    """Markdown の走査の単位の並び（つなぐと元の文）: コードの囲いは囲いごとに 1 つ、ほかは 1 行ずつ。離れた 2 つの文をまたいで当たり、
    間の文まで伏せてしまうことがないように"""
    out, inside, fence = [], [], None
    for line in text.split("\n"):
        if fence is None:
            match = _FENCE_LINE.fullmatch(line)
            if match is None:
                out.append(line)
            else:
                fence, inside = match.group(1), [line]
            continue
        inside.append(line)
        if line == fence:
            out.append("\n".join(inside))
            fence = None
    if fence is not None:
        out.append("\n".join(inside))
    return out


def inline(text, limit=None, start=False):
    """対象由来・エージェント・利用者の文を 1 行に埋め込む形: 隠し文字を印に → 伏せる → 空白を 1 つに → 記号を逃がす。
    limit を渡すと、逃がした後の長さを limit 以内に切る。start は行頭に置くとき"""
    plain = one_line(text)
    if limit is None:
        return escape_markdown(plain, start)
    return _fit(plain, limit, start)


def cell(text, limit=CELL_MAX_CHARS):
    """表の 1 セル（40 字以内）"""
    return inline(text, limit)


def code_block(text, lang="text"):
    """複数行の文をコードブロックにする: 隠し文字を印に → 伏せる → 中の最長のバッククォートより長い囲いで囲む。
    HTML にしても中身はエスケープされた文字としてだけ現れる"""
    body = mask(scrub(text))
    longest = max([len(match.group(0)) for match in _BACKTICKS.finditer(body)] or [0])
    fence = "`" * max(3, longest + 1)
    info = lang if lang in FENCE_LANGS else "text"
    if not body.endswith("\n"):
        body += "\n"
    return fence + info + "\n" + body + fence
