"""報告書の試験（test_report_*.py）の共通の部品。ネットワークを使わない。

- 秘密と個人情報の形のカナリア（ファイルに書かず、実行時に組み立てる〔spec 11.5〕）と、変形（符号化）の作り方
- 表の文の部品（[["text", 文字列], ["canary", 名前], ["encoded", 符号, 名前], ["cp", 符号位置]]）から文を組み立てる
- Markdown のコードブロックの内と外の分け方・表の行のセルの取り出し
- 報告書のある実行の記録（bb.report/1）だけを置く（報告書を作らずに、報告の有無を見る所の材料にする）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import binascii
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


def add_report_record(target_dir, run_id, roots, day="20261101"):
    """{対象フォルダ}/runs/<run_id>/report.json を置く（報告書のファイルは作らない）"""
    names = {"html": "Report_app_%s.html" % day, "summary": "summary.md", "detail": "detail.md"}
    digests = dict((name, "0" * 64) for name in names)
    folder = os.path.join(target_dir, "output", day + "_reports")
    outputs.save_report(target_dir, run_id, folder, names, digests, 0, "2026-11-01T00:00:00.000Z", roots)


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
