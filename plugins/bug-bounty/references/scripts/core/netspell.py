# ネットワークや装置の場所を指す綴りの判定（文字列だけで決め、ファイルシステムに触れない。LD-88・LD-93）
# - network_spelling: LD-88 の判定（hooks/guard.py の network_spelling と同じ規則）。先頭の 2 文字がどちらも区切り
#   （/ と \ の混在を含む）か、区切り 1 つ・? 2 つ・区切りで始まる NT の名前空間の接頭辞
# - link_target_network: リンクの文字列（os.readlink の値）の判定（LD-93 の (1)。tree の B06 が使う）。
#   Windows の os.readlink は、ローカルの絶対パスを指すリンク（junction と絶対パスのシンボリックリンク）にも拡張長の接頭辞
#   （区切り 2 つ・?・区切り）を付けて返す。接頭辞の直後がドライブ文字とコロン（続いて区切りか終わり）の形だけをローカルとして
#   扱い、そのほかの接頭辞の形（UNC・ボリュームの GUID・GLOBALROOT・装置の名前空間など）は止める側に倒す。
#   加えて、区切り 1 つで始まる NT のオブジェクトの名前空間の根（Device・GLOBAL??・DosDevices）も当たる（リンクの先は NT の
#   パスとして解かれるので、接頭辞が無くても遠隔の場所に届く）
# - 割り当てたネットワークドライブのドライブ文字を指すリンクは、文字列では見分けられない（判定の外。ops/env-guide.md の
#   SymlinkEvaluation の推奨で補う）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

# Windows の綴りでは / と \ を同じ区切りとして扱う（ほかの OS でも同じ規則で止める側に倒す）
SEPARATORS = ("/", "\\")
# 拡張長の接頭辞（区切り・区切り・?・区切り）か NT の接頭辞（区切り・?・?・区切り）の直後が、ドライブ文字とコロンと
# 区切り（か終わり）の形。Windows の readlink がローカルの絶対パスに付ける形
_LOCAL_DRIVE = re.compile(r"[/\\](?:[/\\][?]|[?][?])[/\\][A-Za-z]:(?:[/\\]|\Z)")
# 区切り 1 つで始まる NT のオブジェクトの名前空間の根（大文字小文字を区別しない）
NT_ROOTS = frozenset(("device", "global??", "dosdevices"))


def network_spelling(value):
    """LD-88: 先頭の 2 文字がどちらも区切りの綴り（UNC・拡張長の接頭辞・装置の名前空間・/ 2 つで始まるホストの綴り）か、
    区切り 1 つ・? 2 つ・区切りで始まる NT の名前空間の綴りか（文字列だけ）"""
    if not isinstance(value, str) or len(value) < 2 or value[0] not in SEPARATORS:
        return False
    if value[1] in SEPARATORS:
        return True
    return len(value) >= 4 and value[1:3] == "??" and value[3] in SEPARATORS


def _nt_root(value):
    """区切り 1 つで始まり、最初の部分が NT のオブジェクトの名前空間の根か"""
    if len(value) < 2 or value[0] not in SEPARATORS or value[1] in SEPARATORS:
        return False
    rest = value[1:]
    end = len(rest)
    for separator in SEPARATORS:
        index = rest.find(separator)
        if index != -1:
            end = min(end, index)
    return rest[:end].lower() in NT_ROOTS


def local_drive_spelling(value):
    """拡張長か NT の接頭辞の直後がドライブ文字の綴り（Windows の readlink がローカルの絶対パスに付ける形）か"""
    return isinstance(value, str) and _LOCAL_DRIVE.match(value) is not None


def link_target_network(value):
    """LD-93 の (1): リンクの文字列（os.readlink の値）が、ネットワークや装置の場所を指す綴りか（文字列だけ。リンクを
    たどらない）。読めない（None）・空は False（記録は従来どおり）"""
    if not isinstance(value, str) or not value:
        return False
    if local_drive_spelling(value):
        return False
    return network_spelling(value) or _nt_root(value)
