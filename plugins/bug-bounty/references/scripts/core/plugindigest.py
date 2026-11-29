# プラグインのダイジェスト（12-desktop-cowork-design の 3.5 の 2・LD-117 の (5)。13-desktop-contracts の 4.2）
# - references/scripts・references/safety・hooks の中のファイルの「相対パス（/ 区切り・NFC）と中身の SHA-256」の行を、相対パスの
#   順に並べた全体の SHA-256。--base work の B01 が pending の plugin_digest に書き、フックの分かれた形の canary の段が端末の
#   写しで同じ関数で作って照らす（違えば錨を書かない）。CLI では作らない（同じファイルのため）
# - リンク・junction・reparse point はたどらず、中身を読まずに link の行として入れる。通常のファイルとフォルダのほか（FIFO など）は
#   other の行として入れる（どちらも両側で同じに見えるときだけ一致する）
# - __pycache__ のフォルダと .pyc・.pyo は入れない（-B で書かない作りだが、試験の実行などで片側にだけできることがあるため）
# - ファイルの数と大きさの合計に上限を置き、超えたら DigestError（作らない）。名前に制御文字があるときも DigestError
# - 標準ライブラリと core の BBError・safe_io（読み取りはリンクを追わない safe_io.read_bytes だけ）を使う（hooks/guard.py からも
#   読むので軽く保つ）。ファイルを書かない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import stat
import unicodedata

from core import BBError, safe_io

DIGEST_VERSION = "bb.plugin-digest/1"
# プラグインのルートからの相対（並びは相対パスの順に作り直すので、ここの順は結果に効かない）
DIGEST_PARTS = ("hooks", "references/safety", "references/scripts")
SKIP_DIRS = ("__pycache__",)
SKIP_SUFFIXES = (".pyc", ".pyo")
MAX_FILES = 20000
MAX_TOTAL_BYTES = 256 * 1024 * 1024
_REPARSE_POINT = 0x400


class DigestError(BBError):
    """ダイジェストを作れない（部分が無い・リンク・名前の形・上限・読めない）。終了コード 13"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=13)


def _is_link(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool((getattr(st, "st_file_attributes", 0) or 0) & _REPARSE_POINT)


def _clean_name(name):
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in name):
        raise DigestError("プラグインのファイルの名前に制御文字があります")
    return unicodedata.normalize("NFC", name)


def _file_sha256(path, budget):
    remaining = MAX_TOTAL_BYTES - budget[0]
    try:
        data = safe_io.read_bytes(path, max_bytes=max(0, remaining))
    except safe_io.SafeIOError as exc:
        if exc.kind == "too_large":
            raise DigestError("プラグインのファイルの大きさの合計が上限を超えます")
        raise DigestError("プラグインのファイルを読めません（" + exc.kind + "）")
    budget[0] += len(data)
    return hashlib.sha256(data).hexdigest()


def _walk(folder, rel, found, budget):
    try:
        names = sorted(os.listdir(folder))
    except OSError as exc:
        raise DigestError("プラグインのフォルダを読めません（" + exc.__class__.__name__ + "）")
    for name in names:
        clean = _clean_name(name)
        path = os.path.join(folder, name)
        child = rel + "/" + clean
        try:
            st = os.lstat(path)
        except OSError as exc:
            raise DigestError("プラグインのファイルを確かめられません（" + exc.__class__.__name__ + "）")
        if len(found) >= MAX_FILES:
            raise DigestError("プラグインのファイルの数が上限を超えます")
        if _is_link(st):
            found.append((child, "link"))
        elif stat.S_ISDIR(st.st_mode):
            if name not in SKIP_DIRS:
                _walk(path, child, found, budget)
        elif stat.S_ISREG(st.st_mode):
            if not name.endswith(SKIP_SUFFIXES):
                found.append((child, _file_sha256(path, budget)))
        else:
            found.append((child, "other"))


def entries(root):
    """(相対パス, SHA-256 か link・other) の並び（相対パスの順）。root はプラグインのルート"""
    if not isinstance(root, str) or not root:
        raise DigestError("プラグインのルートがありません")
    found = []
    budget = [0]
    for part in DIGEST_PARTS:
        top = os.path.join(root, *part.split("/"))
        try:
            st = os.lstat(top)
        except OSError:
            raise DigestError("プラグインのフォルダがありません: " + part)
        if _is_link(st) or not stat.S_ISDIR(st.st_mode):
            raise DigestError("プラグインのフォルダがリンクかフォルダでありません: " + part)
        _walk(top, part, found, budget)
    found.sort(key=lambda item: item[0])
    return found


def plugin_digest(root):
    """プラグインのダイジェスト（64 桁の小文字の 16 進）。作れなければ DigestError"""
    digest = hashlib.sha256()
    digest.update((DIGEST_VERSION + "\n").encode("utf-8"))
    for rel, value in entries(root):
        digest.update(("%s  %s\n" % (value, rel)).encode("utf-8", "surrogatepass"))
    return digest.hexdigest()
