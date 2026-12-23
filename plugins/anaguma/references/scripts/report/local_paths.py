# 報告書の文から、利用者の端末の場所の綴りを外す
# - エージェントには対象の根を絶対パスで渡しているので、説明や修正案の文に、利用者名やフォルダの構成が入り得る。顧客に渡す HTML にも
#   詳細にも、ローカルの絶対パスを載せない（evidence/report-structure.md の 7 章）
# - 置き換えるのは、対象の根・作業フォルダ・診断の記録の保存先・ホームの 4 つ。対象の中の場所は相対パスにし、ほかは名前に置き換える
# - 綴りは、区切りの / と \（重ねたものを含む）、Windows のドライブの C: と /c・/mnt/c を同じに扱う
# - 相対パスの途中（src/root/a.py の /root など）には当てない。/root や /app のように部分が 1 つだけの場所は、利用者の情報を含まず、
#   URL の経路と見分けられないので、置き換えない（ドライブの付いた場所は 1 つでも置き換える）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

TARGET = "対象のフォルダ"
_SEPARATORS = re.compile(r"[\\/]+")
_DRIVE = re.compile(r"([A-Za-z]):")
_START = r"(?<![A-Za-z0-9_.~-])"  # 名前の続きでない所（相対パスの途中に当てない）
_END = r"(?:([\\/]+)|(?![A-Za-z0-9_-]|\.[A-Za-z0-9]))"  # 区切りか、名前が続かない所（似た名前の別のフォルダに当てない）


def _pattern(path):
    """path の綴りの正規表現（ドライブの根・/ だけの場所と、ドライブが無く部分が 1 つだけの場所は None。広すぎて置き換えられない）"""
    parts = [part for part in _SEPARATORS.split(path) if part]
    drive = _DRIVE.fullmatch(parts[0]) if parts else None
    head = ""
    if drive is not None:
        letter = "[%s%s]" % (drive.group(1).upper(), drive.group(1).lower())  # ドライブの文字は、どの OS でも大文字小文字を区別しない
        head = r"(?:%s:|/(?:mnt/)?%s(?=[\\/]))" % (letter, letter)
        parts = parts[1:]
    if len(parts) < (1 if drive is not None else 2):
        return None
    return _START + head + "".join(r"[\\/]+" + re.escape(part) for part in parts) + _END


class Hider(object):
    """places は [(名前, 絶対パス)]。長い綴りから先に当てる（ホームの下の対象を、ホームより先に置き換える）"""

    def __init__(self, places=()):
        flags = re.IGNORECASE if os.name == "nt" else 0
        self.rules = []
        for name, path in sorted(places, key=lambda item: -len(item[1] or "")):
            pattern = _pattern(path) if isinstance(path, str) else None
            if pattern is not None:
                self.rules.append((re.compile(pattern, flags), name))

    def text(self, value):
        for regex, name in self.rules:
            shown = "（%s）" % name
            if name == TARGET:
                value = regex.sub(lambda match, shown=shown: "" if match.group(1) else shown, value)
            else:
                value = regex.sub(lambda match, shown=shown: shown + ("/" if match.group(1) else ""), value)
        return value

    def deep(self, value):
        """辞書と並びの中の文もすべて置き換えた写し"""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return dict((key, self.deep(item)) for key, item in value.items())
        if isinstance(value, list):
            return [self.deep(item) for item in value]
        return value
