# ネットワークや装置の場所を指す綴りの判定（文字列だけで決め、ファイルシステムに触れない。LD-88・LD-93・LD-98 の (5)・
# LD-100 の (1)(2)）
# - network_spelling: LD-88 の判定（hooks/guard.py の network_spelling と同じ規則）。先頭の 2 文字がどちらも区切り
#   （/ と \ の混在を含む）か、区切り 1 つ・? 2 つ・区切りで始まる NT の名前空間の接頭辞
# - path_network: git などがパスとして開く値（git の設定の値・gitdir の行・commondir・alternates の行）とフックのパスの欄の
#   判定。network_spelling に加えて、Windows でない OS では /net の自動マウントの場所（macOS・Linux の autofs の hosts の場所）も
#   当たる
# - link_target_network: リンクの文字列（os.readlink の値）の判定（LD-93 の (1)。tree の B06 と在庫が使う）。
#   Windows の os.readlink は、ローカルの絶対パスを指すリンク（junction と絶対パスのシンボリックリンク）にも拡張長の接頭辞
#   （区切り 2 つ・?・区切り）を付けて返す。接頭辞の直後がドライブ文字とコロン（続いて区切りか終わり）の形だけをローカルとして
#   扱う。Windows では、リンクの先は NT のパスとして解かれるので、そのほかの区切りで始まる綴りはすべて止める側に倒す
#   （NT の名前空間の根を列挙しない。LD-98 の (5)）。Windows でない OS では、ネットワークの綴り・NT の根の綴り・/net が当たる
# - LD-100 の (1)(2): Windows でない OS の /net は、綴りの先頭のほか、. と .. を字句どおりに解いた経路（posixpath.normpath と
#   同じ規則。区切りは / だけ）でも判定する。解く途中で通る場所も見る（/net/<ホスト>/.. のように戻る綴りも、解く途中で
#   ホストの名前を引くので当てる）。base（値を結ぶフォルダ。リンクならリンクのあるフォルダ、git の値ならその値の基点）を
#   渡すと、相対の値は base と結んでから解く。base は / で始まる絶対パスのときだけ使い、base が /net の下なら相対の値は
#   すべて当たる（止める側に倒す）。リンクの先のリンクはたどらない（文字列だけで決める）
# - 割り当てたネットワークドライブのドライブ文字を指すリンクは、文字列では見分けられない（判定の外。ops/env-guide.md の
#   SymlinkEvaluation の推奨で補う）
# - windows を渡すと、その OS の規則で判定する（試験でどちらの規則も確かめるため。既定は動いている OS）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

WINDOWS = os.name == "nt"
# Windows の綴りでは / と \ を同じ区切りとして扱う（ほかの OS でも同じ規則で止める側に倒す）
SEPARATORS = ("/", "\\")
# 拡張長の接頭辞（区切り・区切り・?・区切り）か NT の接頭辞（区切り・?・?・区切り）の直後が、ドライブ文字とコロンと
# 区切り（か終わり）の形。Windows の readlink がローカルの絶対パスに付ける形
_LOCAL_DRIVE = re.compile(r"[/\\](?:[/\\][?]|[?][?])[/\\][A-Za-z]:(?:[/\\]|\Z)")
# 区切り 1 つで始まる NT のオブジェクトの名前空間の根（大文字小文字を区別しない。Windows でない OS の文字列のときだけ使う）
NT_ROOTS = frozenset(("device", "global??", "dosdevices"))
# 自動マウントの場所（大文字小文字を区別しない。macOS の既定のファイルシステムは区別しないので止める側に倒す）
AUTOMOUNT_ROOTS = ("/net",)
# 自動マウントの場所の根の下の最初の部分の名前（小文字。AUTOMOUNT_ROOTS から作る。字句どおりに解いた経路の判定に使う）
_AUTOMOUNT_NAMES = frozenset(root.strip("/").lower() for root in AUTOMOUNT_ROOTS)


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


def _automount(value):
    """元の綴りの先頭が自動マウントの場所（/net か、その下）か"""
    lowered = value.lower()
    return any(lowered == root or lowered.startswith(root + "/") for root in AUTOMOUNT_ROOTS)


def _in_automount(parts):
    """根からの部分の並びが、自動マウントの場所（/net か、その下）か"""
    return bool(parts) and parts[0].lower() in _AUTOMOUNT_NAMES


def _resolve(parts, text, check):
    """parts（根からの部分の並び）に text の部分（区切りは /）を 1 つずつ字句どおりに当てる（. と空の部分は飛ばし、.. は 1 つ
    上へ。根の上は根。posixpath.normpath と同じ規則）。check が真なら、当てるたびに自動マウントの場所かを見て、当たれば True"""
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
        if check and _in_automount(parts):
            return True
    return False


def _walk_automount(value, base=None):
    """LD-100 の (1)(2): value を字句どおりに解いたとき、解く途中か終わりで自動マウントの場所（/net か、その下）に居るか。
    相対の値は、base が / で始まる絶対パスなら base と結んでから解き（base の綴りは解くだけで、途中の場所は数えない）、
    そうでなければ解かない（/net に届かない）"""
    parts = []
    if not value.startswith("/"):
        if not isinstance(base, str) or not base.startswith("/"):
            return False
        _resolve(parts, base, False)
    return _resolve(parts, value, True) or _in_automount(parts)


def local_drive_spelling(value):
    """拡張長か NT の接頭辞の直後がドライブ文字の綴り（Windows の readlink がローカルの絶対パスに付ける形）か"""
    return isinstance(value, str) and _LOCAL_DRIVE.match(value) is not None


def path_network(value, windows=None, base=None):
    """git などがパスとして開く値とフックのパスの欄が、ネットワークや装置の場所の綴りか（LD-88 の判定と、Windows でない OS の
    /net）。/net は、元の綴りの先頭と、. と .. を字句どおりに解いた経路（解く途中を含む）の両方で見る（LD-100 の (1)(2)）。
    base は相対の値を結ぶフォルダ（/ で始まる絶対パスのときだけ使う。Windows では使わない）"""
    if not isinstance(value, str) or not value:
        return False
    if network_spelling(value):
        return True
    windows = WINDOWS if windows is None else windows
    return not windows and (_automount(value) or _walk_automount(value, base))


def link_target_network(value, windows=None, base=None):
    """LD-93 の (1)・LD-98 の (5)・LD-100 の (2): リンクの文字列（os.readlink の値）が、ネットワークや装置の場所を指す綴りか
    （文字列だけ。リンクをたどらない）。base はリンクのあるフォルダ（Windows でない OS で、相対の文字列をこのフォルダと結んで
    字句どおりに解いた経路でも /net を判定する。Windows では使わない）。読めない（None）・空は False（記録は従来どおり）"""
    if not isinstance(value, str) or not value:
        return False
    if local_drive_spelling(value):
        return False
    if network_spelling(value) or _nt_root(value):
        return True
    windows = WINDOWS if windows is None else windows
    if windows:
        return value[0] in SEPARATORS
    return _automount(value) or _walk_automount(value, base)
