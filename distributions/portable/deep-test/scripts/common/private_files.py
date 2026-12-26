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

# 報告書と手順書に写す文で、名前から秘密と分かる値（「パスワード「…」を入れる」「token=…」「Set-Cookie: …」など）。
# 値は、英字と数字を含む 8 文字以上だけ。「8 文字以上」のような説明は残す。
# 1 つ目の群は値の前、2 つ目の群は値。
NAMED_VALUES = re.compile(
    r"((?:パスワード|暗証番号|トークン|pass(?:word|wd)?|secret|token|api[_-]?key|cookie|session(?:[_-]?id)?)"
    r"[\w-]{0,40}\s*(?:[:：=＝]|は|に|「|『)\s*[「『\"']?(?:[\w.!#$%&*+^`|~-]{1,80}=)?)"
    r"(?![^\s「」『』]{0,80}\*{4})"  # 伏せ字にした値
    r"(?!(?-i:[A-Z][A-Z0-9]{0,40}_[A-Z0-9_]{0,80})(?![!-~]))"  # 環境変数の名前（E2E_PASS など）
    r"(?!https?://|\d{4}-\d{2}-\d{2})"  # URL と日時
    r"(?![\w.!#$%&*+^`|~-]{1,80}=[^=\s])"  # 値の短い Cookie と属性（Max-Age=3600 など）
    r"((?=[!-~]{0,80}[0-9])(?=[!-~]{0,80}[A-Za-z])[!-~]{8,}(?<![;,'\")\]}]))",  # 後ろに続く区切りは、値に含めない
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
