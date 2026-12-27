"""報告書と手順書に写す文から、名前で秘密と分かる値（「パスワード「…」」「token=…」「Cookie: …」など）を伏せる。

値の始まりと終わりを先に読み、値の全体で決める。値とみなすのは、英字と、数字か記号を含む 8 文字以上（password: の後ろは全て）。
残すのは、値の代わりに書く物（変数の名前・場所・資料・ケースの ID など。evidence-policy.md 5.3）の形に、全体が合うものだけ。
迷うものは伏せる。入口の伏せ字（scripts/run/named-values.mjs）は、テストが出した文を扱うので、残すものが違う。
"""

import re

_NAME = re.compile(
    r"(?P<jar>cookie|クッキー|session(?:[_-]?id)?|セッション ?ID)|(?P<word>password)|(?P<status>pass(?![a-z_-]))|"
    r"パスワード|暗証番号|トークン|シークレット|認証コード|API ?キー|アクセスキー|(?<![a-z])(?:PW|Bearer)(?![a-z])|"
    r"pass(?:wd|code|phrase)?|secret|token|api[ _-]?key|(?P<header>authorization)",
    re.IGNORECASE,
)
# 名前の続き（欄・の値・_id・（変更後）など）と、画面の項目名や JSON の名前を閉じる記号。「を」より先は、別の話になる（「を入力:」の
# ように、すぐ : が続くときを除く）。
_REST = re.compile(
    r"(?:(?!を)[\w-]){0,40}+(?:[（(][^()（）\n]{1,20}[）)])?(?:(?:\\?[」』】\"'`\])）]){1,2}(?:(?!を)[\w-]){0,10}+)?"
    r"(?:を\w{1,10}(?=[^\S\n]*[:：]))?"
)
# 値との間。区切りの記号・助詞・囲みの始まり、コードの次の引数（fill('#password', '…') など）と、認可の方式の名前。
_MARK = re.compile(
    r"[^\S\n]*+(?:[:：][^\S\n]*\n[^\S\n]*(?=[!-~]{8,}[^\S\n]*(?:\n|$))|"  # 次の行が、値だけの行
    r"(?:[:：=＝|｜→]|[-=]>|[はにをがへ]、?)[^\S\n]*+|(?=[「『（(])|(?<=\s)(?:is|was|to|as)[^\S\n]++)|"
    r"(?<=[\"']),[^\S\n]*(?=\\*[\"'])|\.(?:fill|type|pressSequentially)\((?=\\*[\"'`])"
)
_SCHEME = re.compile(r"[\"'`「]?(?:Bearer|Basic|Digest|Token)[^\S\n]+(?=[!-~])", re.IGNORECASE)
_SPACE = re.compile(r"[」』】\"'`\])）]?(?:欄|の値|として)?[^\S\n]+")  # 空白だけで続く書き方（パスワード … でログインする）
_CHAIN = re.compile(r"[」』）\"'`)]{0,2}\s?(?:から|→|->|=>|と|または|か|、|, )\s?")  # 値が続く書き方（… から … に変える）
_ANOTHER = re.compile(r"[\w.-]{1,40}[\"'`]?(?::|=(?=[^\s=]))")  # 続きが、別の名前の値（… と token=…）
_WORDS = re.compile(r"authenticat|authoriz|credential|challenge", re.IGNORECASE)  # Bearer や Basic の後ろに来る、ふつうの語

# --- 値の範囲 ---------------------------------------------------------------------------------------------

_LONG = 300  # これより長い値は、形を見ずに伏せる
_PAIRS = {"「": "」", "『": "』", "（": "）", "(": ")", '"': '"', "'": "'", "`": "`"}
_OPEN = re.compile(r"\\*[「『（(\"'`]")
_AFTER = r"[\s,;:)\]}>&|./\\\"'`\u3000-\uffef]"  # 閉じる記号の後ろに来るもの。ほかが続けば、値の途中（Summer'26 など）
_CLOSED = re.compile(_AFTER)
_ENDED = re.compile(r"[\s,;)\]}]|$")
_BOX = re.compile(r"(?:[{\[]\s?){1,3}\\*\"")  # JSON の入れ物の始まり
_QUOTES = re.compile(r"\\*[\"'`「（(]{0,2}")
_RUN = re.compile(  # 囲みの無い値。空白と日本語の前までで、詰めて書いた次の項目や引数（,name: や &name=）の前でも終わる
    r"(?:[!#-%(-+\--:<-_a-~]|[,;&](?![\"'`]?[\w.-]{1,40}[\"'`]?[:=])|[\"'`](?!" + _AFTER + r"|$))++"
)
_TRAIL = ";,.'\"`)]}>|"  # 値の後ろの、文の区切りと閉じる記号


def _close(text, opened):
    """囲みを閉じる位置。引用符は、開いたときと同じ数の \\ が付いたもの。無ければ -1。"""
    begin, slashes = opened.end(), len(opened[0]) - 1
    line = text.find("\n", begin, begin + _LONG)
    stop = begin + _LONG if line < 0 else line
    at = begin
    for _ in range(20):
        at = text.find(_PAIRS[opened[0][-1]], at, stop)
        if at < 0:
            break
        inner = text[begin:at]
        count = len(inner) - len(inner.rstrip("\\"))
        if (count == slashes if slashes else count % 2 == 0) and (at + 1 >= len(text) or _CLOSED.match(text, at + 1)):
            return at - slashes
        at += 1
    return -1


def _read(text, begin):
    """値の範囲 (始まり, 終わり, 囲まれているか)。日本語の混ざる囲みは文とみて、先頭の語だけを読む。"""
    for _ in range(2):
        opened = _OPEN.match(text, begin)
        if not opened:
            break
        if text[begin - 1] == ":" and _ENDED.match(text, opened.end()):
            return begin, begin, False  # 名前を閉じる引用符（getByLabel('Password:').first() など）
        end = _close(text, opened)
        inner = text[opened.end():max(end, 0)]
        if re.fullmatch(r"[!-~](?:[ -~]*[!-~])?", inner) and not _OPEN.match(inner):
            return opened.end(), end, True
        begin = opened.end()
    found = _RUN.match(text, begin)
    return begin, found.end() if found else begin, False


# --- 残してよいもの ---------------------------------------------------------------------------------------

# 場所と名前の 1 段。語の後ろに、4 桁までの番号が付いてよい（accounts-v2・oauth2・Account・{id}・TC-SEC-001）。英字と数字が
# 入り混じる語は、値とみなす。
_WORD = (
    r"(?:(?:[a-z]+|[A-Z][a-z]+|[A-Z]{2,12})(?:[A-Z][a-z]+)*\d{0,4}|[A-Z]?\d{1,4}|20\d{6}|\d{6}|(?:e2e|k8s|i18n|l10n|a11y)\d{0,4}|"
    r"\{\w{1,40}\}|:\w{1,40})"
)
_STEP = _WORD + r"?(?:[-_.~]" + _WORD + r"?){0,20}"
_QUERY = r"(?:\?[\w.-]{1,40}=" + _STEP + r"(?:&[\w.-]{1,40}=" + _STEP + r"){0,9})?(?:#" + _STEP + r")?"
_METHOD = (
    r"(?:JW[TSE]|OAuth ?\d?|OIDC|SAML\d?|[HREP]S(?:256|384|512)|SHA-?\d{1,3}|PBKDF2|AES-?\d{3}|base(?:32|64)(?:url)?|"
    r"bcrypt|scrypt|argon2(?:id|i|d)?)"
)
_EXTENSION = (
    r"(?:md|ya?ml|json|txt|csv|tsv|xlsx?|docx?|pdf|ini|conf|toml|html?|png|log|"
    r"[cm]?[jt]sx?|vue|py|rb|go|java|kt|cs|php|sql|sh|ps1|css)"
)
_KEPT = re.compile(
    "(?:" + "|".join((
        r".{0,4}\*{3,8}.{0,4}|\*{3}[A-Z_]{2,40}\*{3}",  # 伏せ字にした値
        r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|\$env:[A-Z_][A-Z0-9_]*|%[A-Z_][A-Z0-9_]*%",  # 変数の名前
        r"\{\{[^\s{}]+\}\}|\{[A-Za-z_]+\}",  # 置き換えの印
        r"(?:\$[A-Z_][A-Z0-9_]*|\$\{[^\s{}]+\})(?:/" + _STEP + r"){0,20}",
        r"(?:process|import\.meta)\.env\.\w+|os\.environ\S*|os\.getenv\S*",
        r"https?://[\w.:\[\]-]+(?:/" + _STEP + r"){0,20}" + _QUERY,  # 場所。1 段だけなら、値のこともある
        r"(?:~|\.{0,2})(?:/" + _STEP + r"){2,20}" + _QUERY + r"|\.[a-z][\w-]*(?:/" + _STEP + r"){1,20}|[A-Za-z]:\\.+",
        r"(?:" + _STEP + r"/){0,20}" + _WORD + r"(?:[-_]" + _WORD + r"){0,20}\." + _EXTENSION + r"(?::\d{1,5}(?:[-:]\d{1,5})?)?",  # 資料とコード
        r"(?:" + _STEP + r"/){0,20}\.env(?:\.[a-z][\w-]{0,20}){0,3}",
        r"--[a-z]+(?:-[a-z0-9]{1,12}){0,8}(?:-\*)?",  # CSS の変数
        r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:T?\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?",  # 日時
        r"(?:TC|REQ|RISK|EXT|EP|TF|HS)(?:-[A-Z]{1,12}){0,3}-\d{1,6}(?:-[A-Z]?\d{1,3})?|R\d{8}-\d{6}",  # ケースと実行の ID
        r"__(?:Host|Secure)-[\w-]+",  # Cookie の名前
        _METHOD + r"(?:[-/+.](?:" + _METHOD + r"|[a-z]{1,12}|\d{1,3})){0,5}",  # 方式の名前
        r"v?\d+(?:\.\d+){1,3}(?:[-+.][a-z]+\.?\d{0,3})?",  # 版
    )) + r")[;,.'\"`)\]}>|]*"
)
_PATTERN = re.compile(  # 正規表現と、文字の範囲（[A-Za-z0-9_-] など。範囲と記号だけでできたもの）
    r"\^?(?:[\w-]{0,12}\[\^?(?:[a-z]-[a-z]|[A-Z]-[A-Z]|\d-\d|!-~|\\.|[^\w\s\]\\]|_)++\]|\\[dwsbDWS]|\(\?[=!:<])|(?:a-z|A-Z|0-9){2,}"
)
_IN_TEXT = re.compile("|".join((  # 後ろの文まで見て、値でないと分かるもの
    # <E2E_PASS の値> など
    r"<(?:[^<>\n]{0,80}[\u3000-\uffef][^<>\n]{0,80}|[A-Z][A-Z0-9_]*|[a-z]+(?:[-_ ][a-z]+|[A-Z][a-z]+){0,8}\d?)>",
    # 取り方の文（vault-prod-01 から取得する など）
    r"[a-z]{2,20}(?:[-_.](?:[a-z]{1,20}|\d{1,4})){1,8}\s{0,3}(?:を参照|という名前|の保管|の手順|(?:から|で)(?:取得|取る|読))",
    # 送り先のメールアドレス
    r"[\w.+-]{1,64}@(?:[\w-]{1,63}\.){1,5}[A-Za-z]{2,24}\s{0,3}"
    r"(?:(?:に|へ|宛に|宛てに)\s{0,3}(?:届|送|通知)|で\s{0,3}(?:ログイン|サインイン))",
    r"\d{1,5}\s?(?:文字|桁|字|回|分|秒|時間|日|件)|\d{1,3}(?:,\d{3})*[\u3000-\uffef%]|\d{1,2}:\d{2}(?::\d{2})?(?![\w:])",  # 数と単位、時刻
    r"</?(?:input|button|label|select|textarea|form|div|span|br)[\s/>]|\[object(?:\s|%20|\+)\w+\]",  # 画面の部品と、[object Object]
)))
# 不合格の理由に使う語（scripts/run/named-values.mjs と同じ。変えるときは両方を直す）。password: の後ろで、1 つも無い文と、知らない
# 語で始まる文は、値とみなす。
_REASONS = frozenset((
    "required optional missing empty blank null none undefined nan true false yes no valid invalid expired active inactive "
    "idle enabled disabled locked unlocked revoked rejected accepted denied forbidden unauthorized unauthenticated "
    "authenticated anonymous pending closed started stopped ended terminated created updated deleted removed changed "
    "unchanged unset present absent found error failed failure fails success unknown mismatch mismatched match matches "
    "matched same different wrong incorrect bad weak http strong short long shorter longer small smaller large larger greater "
    "min max minimum maximum length least most exceeded exceeds limit format type string number boolean object array "
    "character characters char chars letter letters digit digits numbers uppercase lowercase symbol symbols special must "
    "should cannot cant not dont doesnt isnt allowed taken expected received malformed timeout logged signed refreshed issued "
    "connected disconnected online offline focus hover checked visible hidden enter please provide choose select confirm "
    "bearer basic digest jwt httponly secure samesite lax strict path domain expires partitioned priority "
    "common similar numeric alphabetic alphanumeric guessable predictable size reused recently "
    "compromised breached leaked blacklisted blocklisted blocked banned suspended dictionary strength policy rotated"
).split())
_OTHERS = frozenset((
    "a an the this that it its your you my is are was were be been has have had do does did can could may might will would "
    "use used using try again and or but with without of for to from in into on at by as if only one two three too very more "
    "less than equal already other another new old current previous field value input user name email id login log out sign "
    "session sessions token tokens cookie cookies password passwords passwd secret key code credentials credential auth "
    "authentication authorization api access refresh server client request response message validation err http https contain "
    "contains include includes consist between after before until up grant scope signature audience issuer csrf nonce "
    "algorithm same_site max age these those our records entirely username"
).split())
# Cookie のヘッダーに並ぶ、属性か、名前と値の組。後ろの区切りまで
_ATTRIBUTE = r"Expires=[a-z]{3}, [\w :-]+GMT|(?:Path|Domain|Expires|Max-Age|SameSite|Priority)=[^\s;,\"\u3000-\uffef]*|HttpOnly|Secure|Partitioned"
_OCTETS = (  # 組の値。末尾の = だけのもの（名前の無い base64 の値）と、閉じる記号で始まるものは、組とみない
    r"\"[^\"\n,;]+\"|(?:\*{4,8}|=*(?!\.+(?:\s|$)|[=;,&\"'`\\)\]}>|*])[!-~])(?:[^\s;,\"\u3000-\uffef]|,(?!\s?[^\s=;,\"]{1,80}=))*+"
)
_PAIR = re.compile(
    r"(?:" + _ATTRIBUTE + r"|[\w.!#$%*+^`|~-]+=(?P<value>" + _OCTETS + r"))(?P<more>[^\S\n]*[;,][^\S\n]*)?", re.IGNORECASE | re.ASCII
)
_TOKEN = re.compile(  # JSON の括弧・項目の名前・文字列
    r"[{}\[\]]|\\*\"(?:(?P<key>(?:[^\"\\\n]|\\+[^\"\\])*+)\\*\"\s*:|(?P<value>(?:[^\"\\\n]|\\+[^\"\\])*+)\\*\")"
)
_PUBLIC = re.compile(  # 値を伏せない項目
    r"(?:user|account|member|customer|tenant|org)[\w-]*|name|e?mail|role|scope|plan|locale|lang|theme|path|domain|url|type|"
    r"status|message|expires\w*|\w*_?at",
    re.IGNORECASE,
)


def _is_kept(text, begin, value):
    return len(value) <= _LONG and bool(_KEPT.fullmatch(value) or _PATTERN.match(value) or _IN_TEXT.match(text, begin))


def _is_secret(value):
    """英字と、数字か記号を含む 8 文字以上。どちらも無い乱数は、末尾の = と、大文字と小文字の細かな入れ替わりで見分ける。"""
    if len(value) > _LONG:
        return True
    plain = value.replace("****", "")  # 前に伏せた所は、記号とみない
    if len(plain) < 8 or not re.search(r"[A-Za-z]", plain):
        return False
    changes = len(re.findall(r"[a-z](?=[A-Z])|[A-Z](?=[a-z])", plain))
    mixed = changes >= len(plain) * 0.37 and re.search(r"[A-Z](?![a-z])", plain)
    return bool(mixed or re.search(r"[0-9!$%^&*?]", plain) or re.search(r"\w={1,2}$", value))


def _is_value(word):
    return _is_secret(word) and not _is_kept(word, 0, word)


# --- 伏せる -----------------------------------------------------------------------------------------------

_DIRECT = {"": "bare", '"': "quoted", "'": "quoted", '\\"': "quoted"}
_PLAIN = re.compile(r"[<>=]*\d{1,3}(?:[-~/]\d{1,3})?|[A-Za-z]+(?:[-_./|,:+](?:[A-Za-z]+|\d{1,3}))*")
_SENTENCE = re.compile(r"[ !#-_a-~]{0,200}")  # 英語の文。引用符と日本語の前まで


def _parts(word):
    """つないだ語（too_short・validation.required・TokenExpired）を分ける。数は除く。"""
    for part in re.split(r"[\W_]+", word):
        known = part.lower() in _REASONS or part.lower() in _OTHERS
        yield from (piece.lower() for piece in ([part] if known else re.split(r"(?<=[a-z])(?=[A-Z])", part)) if piece and not piece.isdigit())


def _is_reason(sentence, whole):
    """不合格の理由の文か。whole なら、文の全ての語が、英字だけの語か短い数であることも見る。"""
    words = [word.strip("\"'`()[]{}<>.,:;!?") for word in re.sub(r"['’]", "", sentence.replace("(s)", "s")).split()]
    words = [word for word in words if word]
    if not words or whole and not all(_PLAIN.fullmatch(word) for word in words):
        return False
    return all(part in _REASONS or part in _OTHERS for part in _parts(words[0])) and any(part in _REASONS for word in words for part in _parts(word))


def _pairs(text, begin):
    """Cookie のヘッダーに並ぶ組のうち、伏せる範囲と、並びの終わり。"""
    spans, at = [], begin
    while pair := _PAIR.match(text, at):
        at = pair.end()
        if pair["value"]:
            left, value = pair.start("value"), pair["value"].rstrip(_TRAIL)
            if _is_secret(value) and not _is_kept(text, left, value):
                spans.append((left, left + len(value)))
        if not pair["more"]:
            chain = _CHAIN.match(text, at)
            if not chain:
                break
            at = chain.end()
    return spans, at


def _spans(text, start, name, direct):
    """start から始まる値のうち、伏せる範囲。direct は、password の直後に : か = が続く形。"""
    spans, scheme = [], _SCHEME.match(text, start)
    start = scheme.end() if scheme else start
    for _ in range(20):
        begin, end, quoted = _read(text, start)
        value = text[begin:end] if quoted else text[begin:end].rstrip(_TRAIL)
        if value and not _is_kept(text, begin, text[begin:end]):
            if direct and (quoted or direct == "bare"):
                sentence = value if quoted else _SENTENCE.match(text, begin)[0]
                if not quoted and _is_reason(sentence, False):
                    # 理由の文に混ざる、値らしい語。次の名前の前まで
                    another = _NAME.search(sentence)
                    words = re.finditer(r"[^\s()]+", sentence[:another.start()] if another else sentence)
                    return [(begin + word.start(), begin + word.end()) for word in words if _is_value(word[0]) and not _PLAIN.fullmatch(word[0])]
                secret = not _is_reason(sentence, True)
            elif name["header"] and scheme:
                secret = len(value) >= 8 and not _WORDS.match(value)
            else:
                secret = any(_is_value(word) for word in value.split(" "))
            if secret:
                spans.append((begin, begin + len(value)))
        chain = _CHAIN.match(text, end)
        if end == begin or not chain or _ANOTHER.match(text, chain.end()):
            break
        start, direct = chain.end(), None
    return spans


def _inside(text, start):
    """JSON の入れ物（{…} と […]）の中にある文字列のうち、伏せる範囲と、入れ物の終わり。"""
    spans, depth, at, key = [], 0, start, ""
    for token in _TOKEN.finditer(text, start, start + 4000):
        depth += {"{": 1, "[": 1, "}": -1, "]": -1}.get(token[0], 0)
        at, key = token.end(), token["key"] or key
        if token["value"] and not _PUBLIC.fullmatch(key) and _is_value(token["value"]) and not _is_reason(token["value"], True):
            spans.append(token.span("value"))
        if depth <= 0:
            break
    return spans, at


def _starts(text, name):
    """名前の後ろで、値の始まり得る所と、password の直後の形（bare は password: …、quoted は "password": …）。"""
    space = None if name["status"] else _SPACE.match(text, name.end())
    if space:
        yield space.end(), None
    for at in range(name.end(), _REST.match(text, name.end()).end() + 1):
        mark = _MARK.match(text, at)
        # pass は、試験の結果にも使う。結果の表の、次の列は見ない。
        if mark and not (name["status"] and mark[0].strip() in ("|", "｜")):
            direct = name["word"] and mark[0].strip() in (":", "：", "=", "＝") and _DIRECT.get(text[name.end():at])
            yield mark.end(), direct


def mask_named_values(text, mask):
    """名前で秘密と分かる値を mask で伏せた文と、伏せた件数。"""
    out, done, count, at, seen = [], 0, 0, 0, 0
    while name := _NAME.search(text, at):
        at = name.end()
        for start, direct in _starts(text, name):
            first = _QUOTES.match(text, start).end()
            box = _BOX.match(text, start) or _BOX.match(text, first)
            if box or name["jar"] and _PAIR.match(text, first):
                if first < seen:
                    break  # この並びは、前の名前で見た
                spans, seen = _inside(text, box.start()) if box else _pairs(text, first)
            else:
                spans = _spans(text, start, name, direct)
            for left, right in spans:
                out += [text[done:left], mask(text[left:right])]
                done = at = right
            count += len(spans)
            if spans:
                break
    return "".join(out) + text[done:], count
