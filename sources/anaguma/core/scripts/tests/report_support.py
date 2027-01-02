"""報告書の試験（test_report_*.py）の共通の部品。ネットワークを使わない。

- 秘密と個人情報の形のカナリア（ファイルに書かず、実行時に組み立てる〔spec 11.5〕）と、変形（符号化）の作り方
- 表の文の部品（[["text", 文字列], ["canary", 名前], ["encoded", 符号, 名前], ["cp", 符号位置]]）から文を組み立てる
- Markdown のコードブロックの内と外の分け方・表の行のセルの取り出し
- HTML の報告書の読み取り（PageReader）と、形の誤り（page_problems。閉じタグ・id・リンクの先・読み込み・CSP）の一覧
- 報告書のある実行の記録（bb.report/1）だけを置く（報告書を作らずに、報告の有無を見る所の材料にする）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import binascii
import collections
import hashlib
import html.parser
import os
import re

from core import outputs

# 16 進にしたときに数字だけの並びが長くならない文字（カード番号の形に偶然当たらないように）
_HEX_SAFE = ("jJkKlLmMnNoOzZ" * 3)[:36]


def canaries():
    """名前 → 値（str か bytes）。値はここで組み立て、ファイルに書かない"""
    return {
        "github": "gh" + "p_" + _HEX_SAFE,
        "aws": "AK" + "IA" + "JKLMNOPQRSTUVWXY",
        "email": "taro.yamada" + "@" + "example" + ".com",
        # Luhn の検査に通るカード番号の形（試験用の番号）
        "card": "4111" + "1111" * 3,
        "password_kv": "user_pass" + "word: " + "Tr0ub4dor-3xyz",
        "password_value": "Tr0ub4dor-3xyz",
        "hex64_luhn": "ab" + "4111" + "1111" * 3 + "c" * 46,
        "bearer23": "Bea" + "rer " + "Q" * 23,
        "bearer23_value": "Q" * 23,
        "bearer24": "Bea" + "rer " + "Q" * 24,
        "bearer24_value": "Q" * 24,
        "bearer25": "Bea" + "rer " + "Q" * 25,
        "bearer25_value": "Q" * 25,
        # base64url にしたときに - か _ が現れる値（標準の base64 では解けない。base64url の塊を解く経路を見分ける。ac16-025）
        "bearer_tilde": "Bea" + "rer " + "Q~" * 10,
        "bearer_tilde_value": "Q~" * 10,
        "binary": bytes(range(1, 31)) + bytes(range(200, 230)),
    }


def add_report_record(target_dir, run_id, roots, day="20261101", coverage=outputs.COVERAGE_AUDIT):
    """{対象フォルダ}/runs/<run_id>/report.json を置く（報告書のファイルは作らない）"""
    names = {"html": "Report_app_%s.html" % day, "summary": "summary.md", "detail": "detail.md"}
    digests = dict((name, "0" * 64) for name in names)
    folder = os.path.join(target_dir, "output", day + "_reports")
    outputs.save_report(target_dir, run_id, folder, names, digests, 0, "2026-11-01T00:00:00.000Z", roots, coverage)


def _data(value):
    return value if isinstance(value, bytes) else value.encode("utf-8")


ENCODERS = {
    "percent": lambda value: "".join("%%%02X" % byte for byte in _data(value)),
    "base64": lambda value: base64.b64encode(_data(value)).decode("ascii"),
    "base64url": lambda value: base64.urlsafe_b64encode(_data(value)).decode("ascii").rstrip("="),
    "hex": lambda value: binascii.hexlify(_data(value)).decode("ascii"),
    "uescape": lambda value: "".join("\\u%04x" % ord(ch) for ch in _data(value).decode("utf-8")),
    "entity": lambda value: "".join("&#%d;" % ord(ch) for ch in _data(value).decode("utf-8")),
}


def value_of(ref, table=None):
    """名前か [符号, 名前] の値"""
    table = table or canaries()
    if isinstance(ref, list):
        return ENCODERS[ref[0]](table[ref[1]])
    value = table[ref]
    return value if isinstance(value, str) else value.decode("latin-1")


def build(parts, table=None):
    """部品の並び（か文字列）から文を組み立てる"""
    if isinstance(parts, str):
        return parts
    table = table or canaries()
    out = []
    for part in parts:
        kind = part[0]
        if kind == "text":
            out.append(part[1])
        elif kind == "canary":
            out.append(value_of(part[1], table))
        elif kind == "encoded":
            out.append(ENCODERS[part[1]](table[part[2]]))
        elif kind == "cp":
            out.append(chr(part[1]))
        else:
            raise ValueError("未知の部品: %r" % (part,))
    return "".join(out)


_FENCE = re.compile(r"(`{3,})([A-Za-z0-9]*)$")


def split_fences(text):
    """(コードブロックの外の文, コードブロックの中の文)。開いた囲いと同じ長さ以上のバッククォートだけの行で閉じる"""
    outside = []
    inside = []
    fence = None
    for line in text.split("\n"):
        if fence is None:
            match = _FENCE.match(line)
            if match:
                fence = match.group(1)
                continue
            outside.append(line)
        else:
            if line.startswith("`") and line.strip("`") == "" and len(line) >= len(fence):
                fence = None
                continue
            inside.append(line)
    return "\n".join(outside), "\n".join(inside)


def table_cells(line):
    """表の 1 行のセル（逃がした | で区切らない）"""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    cells = []
    current = []
    index = 0
    while index < len(body):
        ch = body[index]
        if ch == "\\" and index + 1 < len(body):
            current.append(body[index : index + 2])
            index += 2
            continue
        if ch == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        index += 1
    cells.append("".join(current).strip())
    return cells


# ---- HTML の報告書 ----

VOID_TAGS = frozenset(("meta", "input", "br", "hr", "img", "link", "base"))
# 報告書に使わないタグと属性（外部の読み込み・属性の中のスクリプトとスタイル・送信）
LOADING_TAGS = frozenset(("img", "link", "iframe", "frame", "object", "embed", "applet", "base", "svg", "math", "video", "audio", "source", "track", "portal"))
ACTIVE_ATTRIBUTES = frozenset(("style", "src", "srcset", "action", "formaction", "ping", "background", "poster", "srcdoc", "data"))


class PageReader(html.parser.HTMLParser):
    """タグの対応・属性・文を集める（文は、コードの中〔pre〕と外を分ける）"""

    def __init__(self):
        super(PageReader, self).__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
        self.tags = []  # [(名前, 属性の辞書)]
        self.raw = {"style": [], "script": []}
        self.text = []
        self.code = []

    def handle_starttag(self, tag, attrs):
        if len(attrs) != len(dict(attrs)):
            self.errors.append("属性の重なり: %s" % tag)
        self.tags.append((tag, dict(attrs)))
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.errors.append("閉じタグの食い違い: %s（%s 行）" % (tag, self.getpos()[0]))

    def handle_data(self, data):
        if self.stack and self.stack[-1] in self.raw:
            self.raw[self.stack[-1]].append(data)
        elif "pre" in self.stack:
            self.code.append(data)
        else:
            self.text.append(data)

    def attrs(self, name):
        return [attrs[name] for _tag, attrs in self.tags if name in attrs]

    def with_class(self, name):
        """class に name を持つ要素の属性の並び"""
        return [attrs for _tag, attrs in self.tags if name in (attrs.get("class") or "").split()]


def read_page(page):
    reader = PageReader()
    reader.feed(page)
    reader.close()
    return reader


def digest_source(text):
    """CSP に書く、埋め込んだ文のハッシュ"""
    return "'sha256-%s'" % base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def page_problems(page):
    """HTML の報告書の形の誤りの並び（無ければ空）: 閉じタグ・id の重なり・ページの中のリンクと参照の先・外部の読み込み・外へのリンクの
    印・埋め込んだ 2 つと CSP の一致"""
    reader = read_page(page)
    problems = list(reader.errors) + ["閉じていないタグ: " + tag for tag in reader.stack]
    ids = collections.Counter(reader.attrs("id"))
    problems += ["id の重なり: " + value for value, count in sorted(ids.items()) if count > 1]
    for tag, attrs in reader.tags:
        if tag in LOADING_TAGS:
            problems.append("使わないタグ: " + tag)
        problems += ["使わない属性: %s %s" % (tag, name) for name in attrs if name in ACTIVE_ATTRIBUTES or name.startswith("on")]
        href = attrs.get("href")
        if href is not None and href.startswith("#"):
            if href[1:] not in ids:
                problems.append("リンクの先が無い: " + href)
        elif href is not None and (tag != "a" or not href.startswith("https://") or (attrs.get("target"), attrs.get("rel")) != ("_blank", "noopener noreferrer")):
            problems.append("外へのリンクの形: " + href)
        for name in ("aria-controls", "aria-labelledby", "for", "form"):
            if name in attrs and attrs[name] not in ids:
                problems.append("参照の先が無い: %s=%s" % (name, attrs[name]))
    if [len(reader.raw[name]) for name in ("style", "script")] != [1, 1]:
        problems.append("style と script が 1 つずつでない")
    else:
        policy = [attrs.get("content") for _tag, attrs in reader.tags if attrs.get("http-equiv") == "Content-Security-Policy"]
        wanted = "default-src 'none'; style-src %s; script-src %s; base-uri 'none'; form-action 'none'" % (
            digest_source(reader.raw["style"][0]), digest_source(reader.raw["script"][0])
        )
        if policy != [wanted]:
            problems.append("CSP が埋め込んだ物と合わない: %r" % (policy,))
        elif page.index("Content-Security-Policy") > page.index("<style>"):
            problems.append("CSP が style の後ろにある")
    return problems
