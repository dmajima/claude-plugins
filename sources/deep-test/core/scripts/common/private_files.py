"""パスワードやログイン状態が入り得る物の見分け。証跡として記録しない。

scripts/run/private-files.mjs と同じ規則にする（変えるときは両方を直す。試験が、同じ検体で一致を確かめる）。
"""

import os
import re

# 中身を見るのは、ここまで。これより大きい文書と zip は、確かめられないので、入り得る物とみなす。
SIZE_LIMIT = 32 * 1024 * 1024
DOCUMENTS = (".zip", ".txt", ".log", ".md", ".json", ".xml", ".html", ".htm", ".yaml", ".yml", ".csv")
# 動画に写った値は見分けられない。利用者が渡し、本人が確かめた録画だけは、呼び出し側が除く。
RECORDING = "動画"
BY_NAME = {
    **dict.fromkeys((".trace", ".network", ".stacks"), "トレース"), ".har": "通信の記録",
    **dict.fromkeys(
        (".webm", ".mp4", ".mov", ".mkv", ".avi", ".wmv", ".m4v", ".mpg", ".mpeg", ".gif", ".3gp", ".ogv", ".flv"),
        RECORDING,
    ),
}

# Playwright の操作の記録と画面の構造は、入力欄に入れた値をそのまま含む。JSON の中では引用符の前に \ が付き、詳しい記録（DEBUG）
# では間に色の指定が入る。
# 1 つ目の群は値の前、2 つ目の群は値。伏せ字にした値には合わない。
TYPED_VALUES = (
    re.compile(
        r'((?:-|pw:api)(?:\s|(?:\x1b|\\u001b)?\[[\d;]*m)+(?:fill|elementHandle\.type)\(\\?")'
        r'(?![^"\n]*\*{4})((?:[^"\\]|\\[^"])+)'
    ),
    re.compile(
        r'(\btextbox \\?"(?=[^"\n]*(?:pass|パスワード|暗証|secret|token|トークン))[^"\n]*"'
        r'(?: \[[^\]\n]*\])*: (?:\\?")?)(?!\S*\*{4})([^\s\\"]+)',
        re.IGNORECASE,
    ),
)

# 値の代わりに書く物。取り方・保管先・変数の名前まで伏せると、手順を実行できなくなる（evidence-policy.md 5.3）。
_END = r"(?=[;,.'\"`)\]}>]{0,4}(?![!-~]))"  # 語の終わり。閉じる記号は、続いてよい
_STEP = r"[a-z0-9._{}:~*-]{0,80}(?:[A-Z][a-z0-9._{}:~*-]{1,80}){0,9}"  # 場所の 1 段（api・v1・{id}・Account など）
_NOT_VALUES = "|".join((
    r"[^\s「」『』]{0,80}\*{4}|[\"'`(]",  # 伏せ字にした値と、値を囲む記号
    r"(?-i:[A-Z][A-Z0-9]{0,40}_[A-Z0-9_]{0,80}|\$(?:env:)?[A-Z_][A-Z0-9_]{0,80})" + _END,  # 環境変数の名前
    r"\$?\{{1,2}[^\s{}]{1,80}\}|%\w{1,80}%|<[^<>\n]{1,80}>",  # 置き換えの印
    r"(?:process|import\.meta)\.env\b|os\.(?:environ|getenv)\b",
    r"\\[dwsb]|\[[^\]\s]{1,80}\]|\^(?:[(\[.\\]|\S{0,80}\$" + _END + r")|(?-i:(?:a-z|A-Z|0-9){2,3})",  # 正規表現と、文字の範囲
    r"https?://|[A-Z]:\\",  # 場所（URL と、C:\ で始まるもの）
    r"(?-i:(?:~|\.{0,2})/" + _STEP + r"(?:/" + _STEP + r"){0,20}" + _END + r")",  # 場所（/api/v1/login・./docs/a.md など）
    r"(?-i:[a-z.][a-z0-9._-]{0,80}(?:/" + _STEP + r"){1,20}" + _END + r")",  # 場所（docs/accounts.md など）
    r"(?:[\w.-]{1,80}\.(?:md|ya?ml|json|txt|csv|tsv|xlsx?|docx?|pdf|ini|conf|toml|html?)|\.env[\w.-]{0,40})" + _END,  # 資料の名前
    r"[\w.+-]{1,64}@[\w.-]{1,80}\.[a-z]{2,24}" + _END,  # 送り先
    r"\d{4}-\d{2}-\d{2}|(?-i:(?:TC|REQ|RISK|EXT|EP|TF|HS)-[A-Z0-9])",  # 日時と、ケースなどの ID
    r"__(?:Host|Secure)-",  # Cookie の名前の決まり
    r"(?-i:JW[TSE]|OAuth|OIDC|SAML|[HREP]S(?:256|384|512)|SHA-?\d|PBKDF2|AES-?\d)|base(?:32|64)",  # 方式の名前
    r"[!-~]{1,80}\s{0,3}(?:を参照|という名前|の保管|の手順|(?:から|で)(?:取得|取る|読))",  # 取り方の文
))
_SHORT_PAIR = r"[\w.!#$%*+^`|~-]{1,80}=[A-Za-z0-9%/+.:@-]{1,7}" + _END  # 値の短い Cookie と属性（Max-Age=3600 など）

# 報告書と手順書に写す文で、名前から秘密と分かる値（「パスワード「…」を入れる」「token=…」「Set-Cookie: …」など）。
# 値は、英字と数字を含む 8 文字以上だけ。「8 文字以上」のような説明は残す。
# 1 つ目の群は値の前、2 つ目の群は値。
NAMED_VALUES = re.compile(
    r"((?:パスワード|暗証番号|トークン|シークレット|認証コード|セッション ?ID|(?<![A-Za-z])PW(?![A-Za-z])|"
    r"pass(?:word|wd)?|secret|token|api[ _-]?key|cookie|session(?:[_-]?id)?)"
    r"[\w-]{0,40}(?:[」』】\"'`\])）][\w-]{0,10})?"  # 画面の項目名（「パスワード」欄に …）と、JSON の名前
    r"\s*(?:[:：=＝]|は|に|を|が|「|『|（|\()\s*[「『\"'`(]?(?:[\w.!#$%&*+^`|~-]{1,80}=)?)"
    r"(?!" + _NOT_VALUES + r"|" + _SHORT_PAIR + r")"
    r"((?=[!-~]{0,80}[0-9])(?=[!-~]{0,80}[A-Za-z])[!-~]{8,}(?<![;,'\")\]}`]))",  # 後ろに続く区切りは、値に含めない
    re.IGNORECASE,
)
# password の後ろは、値の条件を付けずに、日本語の文の前までを伏せる。値の代わりに書く物と、不合格の理由を言う語は残す。
PASSWORD_VALUES = re.compile(
    r"(password\s*[:=]\s*[\"'`]?)(?!" + _NOT_VALUES + r"|(?:must|should|cannot|is|are|required|invalid|incorrect|wrong|missing|"
    r"empty|expired|too|null|undefined|none|true|false)(?![\w-]))([^\s\u3000-\uffef]+)",
    re.IGNORECASE,
)


def _beside_trace(path):
    """展開したトレースでは、*.trace の隣の resources/ に、画面と通信の中身が入る。"""
    folder = os.path.dirname(os.path.abspath(path))
    trace = os.path.dirname(folder)
    return (
        os.path.basename(folder) == "resources"
        and os.path.isdir(trace)
        and any(name.lower().endswith(".trace") for name in os.listdir(trace))
    )


def _kind_of(data):
    """名前を変えた物も見つけるために、拡張子によらず、中身の形で見分ける。"""
    if data.startswith(b"PK\x03\x04"):
        if re.search(rb"\.(?:trace|network)", data):
            return "トレース"
        return "実行の記録" if b"report.jsonl" in data else None
    # Windows の古いシェルは、出力をファイルに書くときに UTF-16 にする。
    text = data.decode("utf-16" if data.startswith(b"\xff\xfe") else "utf-8-sig", errors="replace")
    if "playwrightReportBase64" in text:
        return "HTML レポート"
    if re.match(r'\s*\{\s*"cookies"\s*:\s*\[', text) and re.search(r'"origins"\s*:', text):
        return "ログイン状態"
    if re.match(r'\s*\{\s*"log"\s*:\s*\{', text) and re.search(r'"entries"\s*:\s*\[', text):
        return "通信の記録"
    return "入力した値を含む記録" if any(shape.search(text) for shape in TYPED_VALUES) else None


def private_kind(path):
    """入り得る物なら、その種類。そうでなければ None。ファイルが無ければ、名前だけで答える。"""
    extension = os.path.splitext(path)[1].lower()
    if extension in BY_NAME:
        return BY_NAME[extension]
    if not os.path.isfile(path):
        return None
    if _beside_trace(path):
        return "トレース"
    if os.path.getsize(path) > SIZE_LIMIT and extension in DOCUMENTS:
        return "大きすぎて確かめられない記録"
    with open(path, "rb") as source:
        return _kind_of(source.read(SIZE_LIMIT))
