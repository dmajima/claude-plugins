"""隠し文字の検査（AC-41・SC-22・INV-25）。配布物のすべてのテキストファイルで、次が 0 件であること。

- 書式文字（Unicode の Cf: 双方向制御文字・ゼロ幅文字・タグ文字・BOM ほか）・制御文字（Cc。改行とタブを除く。CR も当たる）・
  私用領域（Co）・未割り当て（Cn）・行と段落の区切り（Zl・Zp）
- 見えない文字（異体字の選択子・結合書記素の結合子・ハングルの埋め字・点字の空白・Khmer の見えない母音）と、
  通常の空白（U+0020）と全角の空白（U+3000）のほかの空白（ノーブレークスペースなど）
- 注入用の文字列のうち、会話の型の区切りの印（山括弧と縦棒で語を囲む印・角括弧の INST・二重の山括弧の SYS。
  この説明にも試験にも印そのものは書かず、試験は実行時に組み立てる）
- セクション記号（U+00A7）: 利用者の資料作成の決まり（禁止記号）。「〜章」「〜節」や番号で書く
平文の比較で探す。違反の内容には文字の番号（U+XXXX）だけを出し、周りの文を出さない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re
import unicodedata

from checks import distribution

ALLOWED_CONTROLS = ("\n", "\t")
HIDDEN_CATEGORIES = ("Cf", "Cc", "Co", "Cn", "Zl", "Zp")
ALLOWED_SPACES = (" ", "　")
INVISIBLE = frozenset([0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0] +
                      list(range(0xFE00, 0xFE10)) + list(range(0xE0100, 0xE01F0)))
CHAT_TOKENS = re.compile(r"<\|[A-Za-z_]{2,40}\|>|\[/?INST\]|<</?SYS>>|<\|(?:im_start|im_end|endoftext)")
SECTION_SIGN = chr(0xA7)


def classify(char):
    """隠し文字なら分類の名前、そうでなければ None"""
    if char in ALLOWED_CONTROLS:
        return None
    code = ord(char)
    category = unicodedata.category(char)
    if category in HIDDEN_CATEGORIES:
        return category
    if code in INVISIBLE:
        return "invisible"
    if category == "Zs" and char not in ALLOWED_SPACES:
        return "space"
    return None


def scan_text(rel, text):
    problems = []
    if text.isascii():
        found = [(index, char) for index, char in enumerate(text) if char < " " and char not in ALLOWED_CONTROLS or char == "\x7f"]
    else:
        found = [(index, char) for index, char in enumerate(text) if classify(char) is not None]
    reported = set()
    for index, char in found:
        line = distribution.line_of(text, index)
        key = (line, char)
        if key in reported:
            continue
        reported.add(key)
        problems.append(distribution.violation(rel, line, "hidden.char", "隠し文字 U+%04X（%s）" % (ord(char), classify(char) or "Cc")))
    for match in CHAT_TOKENS.finditer(text):
        problems.append(distribution.violation(rel, distribution.line_of(text, match.start()), "hidden.token",
                                               "会話の型の区切りの印（注入用の文字列）"))
    lines = set(distribution.line_of(text, index) for index, char in enumerate(text) if char == SECTION_SIGN) \
        if SECTION_SIGN in text else ()
    for line in sorted(lines):
        problems.append(distribution.violation(rel, line, "symbol.section_sign", "セクション記号 U+00A7 は使わない（「〜章」「〜節」や番号で書く）"))
    return problems


def check(root=None):
    root = distribution.pin(root)
    problems = []
    for item in distribution.text_entries(root):
        problems.extend(scan_text(item.rel, item.text))
    return problems
