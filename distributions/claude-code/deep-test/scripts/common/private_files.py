"""パスワードやログイン状態が入り得る物の見分け。証跡として記録しない。

scripts/run/private-files.mjs と同じ規則にする（変えるときは両方を直す。試験が、同じ検体で一致を確かめる）。
"""

import os
import re

# これより大きい記録は、中身を確かめられないので、入り得る物とみなす。
SIZE_LIMIT = 32 * 1024 * 1024
# 動画に写った値は見分けられない。利用者が渡し、本人が確かめた録画だけは、呼び出し側が除く。
RECORDING = "動画"
BY_NAME = {
    ".trace": "トレース", ".network": "トレース", ".har": "通信の記録",
    **dict.fromkeys((".webm", ".mp4", ".mov", ".mkv", ".avi"), RECORDING),
}
TEXTS = (".txt", ".log", ".md", ".json", ".xml", ".html", ".htm", ".yaml", ".yml", ".csv")

# Playwright の操作の記録と画面の構造は、入力欄に入れた値をそのまま含む。JSON の中では引用符の前に \ が付き、詳しい記録（DEBUG）
# では間に色の指定が入る。
# 1 つ目の群は値の前、2 つ目の群は値。伏せ字にした値には合わない。
TYPED_VALUES = (
    re.compile(
        r'((?:-|pw:api)(?:\s|(?:\x1b|\\u001b)?\[[\d;]*m)+(?:fill|elementHandle\.type)\(\\?")'
        r'(?![^"\n]*\*{4})((?:[^"\\]|\\[^"])+)'
    ),
    re.compile(
        r'(\btextbox \\?"[^"\n]*(?:pass|パスワード|暗証|secret|token|トークン)[^"\n]*"'
        r'(?: \[[^\]\n]*\])*: (?:\\?")?)(?!\S*\*{4})([^\s\\"]+)',
        re.IGNORECASE,
    ),
)


def _kind_of(extension, data):
    if data.startswith(b"PK\x03\x04"):
        if re.search(rb"\.(?:trace|network)", data):
            return "トレース"
        return "実行の記録" if b"report.jsonl" in data else None
    if extension not in TEXTS:
        return None
    text = data.decode("utf-8", errors="replace")
    if "playwrightReportBase64" in text:
        return "HTML レポート"
    if re.match(r'\s*\{\s*"cookies"\s*:\s*\[', text) and re.search(r'"origins"\s*:', text):
        return "ログイン状態"
    return "入力した値を含む記録" if any(shape.search(text) for shape in TYPED_VALUES) else None


def private_kind(path):
    """入り得る物なら、その種類。そうでなければ None。ファイルが無ければ、名前だけで答える。"""
    extension = os.path.splitext(path)[1].lower()
    if extension in BY_NAME:
        return BY_NAME[extension]
    if (extension != ".zip" and extension not in TEXTS) or not os.path.isfile(path):
        return None
    if os.path.getsize(path) > SIZE_LIMIT:
        return "大きすぎて確かめられない記録"
    with open(path, "rb") as source:
        return _kind_of(extension, source.read())
