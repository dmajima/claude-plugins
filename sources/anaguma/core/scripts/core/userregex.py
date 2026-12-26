# 利用者が書く正規表現（範囲の環境の version_source の pattern）のうち、Python の版（3.9 から）で受け方か意味の違う書き方を
# 見つける。登録（scope/ask.py の version_source_problem）と送信路（probe/probe_net.py の safe_version_pattern）が、re.compile の
# 前にこの 1 つの関数で断り、どの版で登録しても、どの版の送信路でも、同じ入力を同じに扱う
# - 断る書き方と版の違い:
#   - 所有の量指定（*+・++・?+・{m,n}+）とアトミックな組（(?>…)）: 3.11 から受け、3.10 までは誤り
#   - \z: 3.14 から受け（\Z と同じ）、3.13 までは誤り
#   - 式の先頭でない全体の inline flag（a(?i)b・組の中や | の後ろの (?i) など）: 3.11 から誤り、3.10 までは警告だけで式の全体に効く
#   - 条件の組（(?(1)…|…)）: 3.12 から組の番号を ASCII の数字だけで読み、3.9 は無い組の番号で RuntimeError を出す
#   - \N{名前}: 引ける文字の名前が Python の Unicode の版で違う
#   - ASCII でない組の名前（(?P<名前>…)・(?P=名前)）: 識別子に使える文字が Unicode の版で違う
#   - inline flag の t: 3.13 で無くなった（3.12 までは受ける）
# - 形を確かめられないので断る書き方: inline flag の x（空白と # の注記の読み方を変える）と L（文字列の式ではどの版も誤り）・
#   知らない拡張の組（(? の後ろが決まった形でない）・閉じていない文字クラス・注記・組の名前
# - 文字クラス（[…]）の中は \N だけを見る（量指定と組の記号はクラスの中では文字）。注記（(?#…)）は項目に数えない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

# 版によらず同じに読む inline flag の文字（- は範囲つきの組でフラグを外す印）
FLAG_LETTERS = "aimsu"
# 量指定の {…}（{m}・{m,}・{,n}・{m,n}・{,}。{} と数字の無い形は文字の { として読まれる）
_REPEAT_BRACE = re.compile(r"\{(?:[0-9]+|[0-9]*,[0-9]*)\}")
_GROUP_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _skip_to(pattern, index, closer):
    """index から、\\ の後ろの 1 文字を飛ばしながら closer を探す（見つからなければ None）"""
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            index += 2
            continue
        if char == closer:
            return index
        index += 1
    return None


def _class_end(pattern, start):
    """文字クラスの閉じの位置と、見つけた書き方（無ければ None）。最初の ] は文字（[]a]・[^]a]）"""
    index = start + 1
    if pattern.startswith("^", index):
        index += 1
    first = True
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            if pattern[index + 1:index + 2] == "N":
                return None, "named_char"
            index += 2
        elif char == "]" and not first:
            return index, None
        else:
            index += 1
        first = False
    return None, "unterminated"


def _group(pattern, index, depth, at_start):
    """( から始まる組の頭を読む。(次の位置, 深さの増分, 項目か, 見つけた書き方)"""
    if not pattern.startswith("(?", index):
        return index + 1, 1, True, None
    mark = pattern[index + 2:index + 3]
    if mark == "#":
        end = _skip_to(pattern, index + 3, ")")
        if end is None:
            return None, 0, False, "unterminated"
        return end + 1, 0, False, None
    if mark == ">":
        return None, 0, False, "atomic"
    if mark == "(":
        return None, 0, False, "conditional"
    if mark in ("=", "!", ":"):
        return index + 3, 1, True, None
    if mark == "<":
        if pattern[index + 3:index + 4] in ("=", "!"):
            return index + 4, 1, True, None
        return None, 0, False, "extension"
    if mark == "P":
        kind = pattern[index + 3:index + 4]
        if kind not in ("<", "="):
            return None, 0, False, "extension"
        end = pattern.find(">" if kind == "<" else ")", index + 4)
        if end < 0:
            return None, 0, False, "unterminated"
        if not _GROUP_NAME.fullmatch(pattern[index + 4:end]):
            return None, 0, False, "group_name"
        return end + 1, (1 if kind == "<" else 0), True, None
    if mark == "-" or mark.isalpha():
        end = index + 2
        while end < len(pattern) and pattern[end] not in ":)":
            end += 1
        if end >= len(pattern):
            return None, 0, False, "unterminated"
        if any(letter not in FLAG_LETTERS + "-" for letter in pattern[index + 2:end]):
            return None, 0, False, "flag_letter"
        if pattern[end] == ")":
            # 全体の inline flag は式の先頭（深さ 0 の最初の選択肢で、項目の前）だけ。項目に数えない
            if depth or not at_start:
                return None, 0, False, "global_flag"
            return end + 1, 0, False, None
        return end + 1, 1, True, None
    return None, 0, False, "extension"


def version_dependent(pattern):
    """Python の版で受け方か意味の違う書き方の種類（無ければ None）。文字列でなければ None（呼び手が先に断る）"""
    if not isinstance(pattern, str):
        return None
    index, depth = 0, 0
    at_start = True  # 式の先頭（深さ 0 の最初の選択肢で、まだ項目が無い）
    after_repeat = False  # 直前の字句が量指定（すぐ後ろの + は 3.11 から所有の量指定）
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            escaped = pattern[index + 1:index + 2]
            if escaped == "z":
                return "end_z"
            if escaped == "N":
                return "named_char"
            index += 2
        elif char == "[":
            end, found = _class_end(pattern, index)
            if found is not None:
                return found
            index = end + 1
        elif char == "(":
            index, step, item, found = _group(pattern, index, depth, at_start)
            if found is not None:
                return found
            depth += step
            if not item:
                continue
        elif char == ")":
            depth -= 1
            index += 1
        elif char in "*+?" or (char == "{" and _REPEAT_BRACE.match(pattern, index)):
            if after_repeat and char == "+":
                return "possessive"
            # 量指定の直後の ? は非貪欲の印（その後ろの + は、どの版でも二重の量指定の誤り）
            after_repeat = not (after_repeat and char == "?")
            index = _REPEAT_BRACE.match(pattern, index).end() if char == "{" else index + 1
            at_start = False
            continue
        else:
            index += 1
        at_start = False
        after_repeat = False
    return None
