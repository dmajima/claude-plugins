# git の探索の形の判定（LD-99 の (3)(4)(6)(7)・LD-97 の (2)(3)）。git を呼ばない（lstat と小さなファイルの読み取りだけ。リンクをたどらない）
# - tree/git_ro.py の確かめと core/paths.py の find_repo_root は、同じ discover を使う（写しを持たない）
# - 進む側（.git の受け入れ）は厳しくする: HEAD がリンクでない普通のファイルで、中身が「ref: refs/」＋空白と制御文字を含まない
#   名前＋LF だけか、小文字の 16 進 40 桁・64 桁＋LF だけに完全一致し、共有のフォルダ（commondir の先。無ければ git のフォルダ）に
#   objects と refs がリンクでないフォルダとしてある。合わない・読めないときは受け入れず、上の段へも進まない（git が上の段の
#   確かめていない .git を使う形を作らない。git の validate_headref と is_git_directory より厳しい）
# - 止める側（bare の形）は緩くする: その段のフォルダに HEAD が種類・中身によらずあり、objects と refs か commondir があれば止める
# - gitfile（.git のファイル）と commondir はバイト列で git と同じに切り出す（gitfile は先頭が「gitdir: 」であることを求めて末尾の
#   CR・LF だけを除く。commondir は末尾の CR・LF だけを除く）。切り出した値が正規の形でなければ受け入れない（canonical_value）
# - 値から作るパスは、基点と結んで字句どおりに解いた経路でもネットワークの綴り（Windows でない OS の /net を含む。判定は
#   core/netspell.path_network の base に任せ、ここで正規化しない）を確かめてから、元の綴りのまま部分ごとに lstat する（最初の
#   リンクで止める。normcase は比べるときだけに使う）。相対の値の先頭の .. で出るフォルダもリンクでないことを確かめる
#   （リンクの .. は、綴りの上の親ではなくリンクの先の親へ進むため）
# - LD-102 の (1): 対象の設定の core.worktree は、ファイルシステムに触れずに、確かめた根と同じ所を指すときだけ受ける
#   （worktree_matches。探索の中でリンクでないと確かめたフォルダを Discovery.verified に残して使う）。比べは綴りの完全一致
#   （大文字小文字も揃えない。大文字小文字を区別するフォルダでは別の所になり得る。LD-106 の (6)）
# - LD-106 の (5): Windows でない OS では、受け入れの判定で HEAD の読み取りの権限（access の R_OK）と、共有のフォルダの objects・
#   refs の検索の権限（X_OK）も求める（git の validate_headref・is_git_directory と同じ。無いと git はその .git を無効とみなして上の
#   段へ進む）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import stat
import unicodedata

from core import netspell, safe_io

WINDOWS = os.name == "nt"
HEAD_MAX_BYTES = 4096
# git の read_gitfile_gently の上限（1 MiB を超える .git のファイルを git は読まない）
GITFILE_MAX_BYTES = 1024 * 1024
COMMONDIR_MAX_BYTES = 1024 * 1024
_REPARSE = 0x400

# 探索の結果の状態
FOUND = "found"
BARE = "bare"
LINK = "link"
NETWORK = "network"
INVALID = "invalid"
UNREADABLE = "unreadable"
NONE = "none"
LINKED_DIR = "linked_dir"

# INVALID の細目（git を呼ばなかった理由の表示に使う）
NOT_ACCEPTED = "not_accepted"
NONCANONICAL = "noncanonical"

_HEAD_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})\n")
_HEAD_REF = re.compile(rb"ref: refs/([^\x00-\x20\x7f]+)\n")
_DRIVE = re.compile(r"[A-Za-z]:")
# 値の中に置かない文字の種類（制御文字・書式・サロゲート・私用・未割り当て・行と段落の区切り。U+0085 は Cc）
_REFUSED_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"))
# Windows のファイル名に使えない文字（? と * は名前空間の接頭辞とワイルドカード。: はドライブの後だけ）
_WINDOWS_REFUSED_CHARS = frozenset('<>|?*:')
# Windows の装置の名前（大文字小文字を区別しない。拡張子つき・上付きの数字を含む）
_WINDOWS_DEVICES = frozenset(
    ["con", "prn", "aux", "nul", "conin$", "conout$", "clock$"]
    + ["com%s" % d for d in "123456789" + chr(0xB9) + chr(0xB2) + chr(0xB3)]
    + ["lpt%s" % d for d in "123456789" + chr(0xB9) + chr(0xB2) + chr(0xB3)]
)


class Discovery(object):
    """discover の結果。status は上の状態、detail は INVALID の細目、label は問題の所の名前（.git・.git/commondir など。値は
    入れない）、link_path は LINK・LINKED_DIR のときのリンクのパス（呼び手が readlink で文字列を確かめる）。FOUND のときは
    root（作業ツリーの根）・dot_git・kind（dir か file）・git_dir・common_dir・git_label・common_label と、verified（探索の中で
    lstat でリンクでないフォルダと確かめたフォルダの、比べる形〔dir_key〕の並び。worktree_matches が使う）"""

    __slots__ = ("status", "detail", "label", "link_path", "root", "dot_git", "kind", "git_dir", "common_dir", "git_label",
                 "common_label", "verified")

    def __init__(self, status, detail=None, label=None, link_path=None):
        self.status = status
        self.detail = detail
        self.label = label
        self.link_path = link_path
        self.root = None
        self.dot_git = None
        self.kind = None
        self.git_dir = None
        self.common_dir = None
        self.git_label = None
        self.common_label = None
        self.verified = []


def dir_key(path):
    """フォルダを比べる形（字句どおりに正規化し、大文字小文字は比べるときだけ揃える。ファイルシステムに触れない）"""
    return os.path.normcase(os.path.normpath(path))


def default_lstat(path):
    """(stat か None, 失敗したか)。無いときは (None, False)"""
    try:
        return safe_io.lstat_or_none(path), False
    except (OSError, ValueError):
        return None, True


def is_link(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool((getattr(st, "st_file_attributes", 0) or 0) & _REPARSE)


def _access(path, mode):
    """os.access の包み（LD-106 の (5)。試験で差し替える）。失敗は False"""
    try:
        return os.access(path, mode)
    except (OSError, ValueError, TypeError):
        return False


def _same(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _read(path, limit):
    """確かめた普通のファイルを読む。(バイト列か None, 無かったか)"""
    try:
        return safe_io.read_bytes(path, max_bytes=limit), False
    except safe_io.SafeIOError as exc:
        return None, exc.kind == "missing"


def strip_line_end(data):
    """末尾の CR と LF だけを除く（git の read_gitfile_gently・get_common_dir_noenv と同じ）"""
    end = len(data)
    while end and data[end - 1:end] in (b"\n", b"\r"):
        end -= 1
    return data[:end]


def gitfile_value(data):
    """.git のファイルの中身から gitdir の値（バイト列）を切り出す。先頭が「gitdir: 」でない・値が空なら None"""
    if not isinstance(data, bytes) or not data.startswith(b"gitdir: "):
        return None
    value = strip_line_end(data)[len(b"gitdir: "):]
    return value or None


def head_form_ok(data):
    """HEAD の中身が厳しい形（「ref: refs/」＋名前＋LF か、小文字の 16 進 40 桁・64 桁＋LF）に完全一致するか"""
    if not isinstance(data, bytes):
        return False
    if _HEAD_OID.fullmatch(data):
        return True
    match = _HEAD_REF.fullmatch(data)
    if match is None:
        return False
    try:
        name = match.group(1).decode("utf-8")
    except UnicodeDecodeError:
        return False
    return not any(ch.isspace() or unicodedata.category(ch) in _REFUSED_CATEGORIES for ch in name)


class Value(object):
    """正規の形と確かめた値。absolute なら drive（Windows のドライブ。ほかの OS は空）と parts、相対なら up（先頭の .. の数）と parts"""

    __slots__ = ("text", "absolute", "drive", "up", "parts")

    def __init__(self, text, absolute, drive, up, parts):
        self.text = text
        self.absolute = absolute
        self.drive = drive
        self.up = up
        self.parts = parts


def _part_ok(part, windows):
    if part[0].isspace() or part[-1].isspace() or part[-1] == ".":
        return False
    if windows:
        stem = part.split(".", 1)[0].rstrip(" ").lower()
        if stem in _WINDOWS_DEVICES:
            return False
    return True


def canonical_value(data, windows=None):
    """gitfile・commondir の値（末尾の CR・LF を除いたバイト列）を確かめる。(Value か None, 状態か None)。状態は NETWORK か
    INVALID（細目は NONCANONICAL）。UTF-8 として不正・制御文字（CR・LF・VT・FF・NUL・U+0085 など）・書式の文字・U+2028・U+2029・
    前後の空白（Unicode の空白を含む）・引用符・ネットワークの綴り・空の部分・. の部分・途中の ..・末尾が空白かピリオドの部分、
    Windows ではドライブの無い絶対パス（区切り 1 つで始まる）・ドライブ相対（ドライブ文字とコロンの後に区切りが無い）・
    ドライブの後のコロンとファイル名に使えない文字・装置の名前の部分を受けない"""
    windows = WINDOWS if windows is None else bool(windows)
    try:
        text = data.decode("utf-8")
    except (UnicodeDecodeError, AttributeError):
        return None, INVALID
    if not text:
        return None, INVALID
    # 絶対の綴りの /net は、netspell.path_network が . と .. を字句どおりに解いた経路でも見る（LD-100 の (1)）
    if netspell.path_network(text, windows=windows) or netspell.path_network(text.strip(), windows=windows):
        return None, NETWORK
    if any(unicodedata.category(ch) in _REFUSED_CATEGORIES for ch in text) or '"' in text:
        return None, INVALID
    if text[0].isspace() or text[-1].isspace():
        return None, INVALID
    separators = "/\\" if windows else "/"
    drive = ""
    if windows and _DRIVE.match(text):
        rest = text[2:]
        if not rest or rest[0] not in separators:
            return None, INVALID
        absolute, drive, body = True, text[:2], rest[1:]
    elif text[0] in separators:
        if windows:
            return None, INVALID
        absolute, body = True, text[1:]
    else:
        absolute, body = False, text
    if windows and any(ch in _WINDOWS_REFUSED_CHARS for ch in body):
        return None, INVALID
    parts = re.split(r"[/\\]", body) if windows else body.split("/")
    up = 0
    names = []
    for part in parts:
        if part in ("", "."):
            return None, INVALID
        if part == "..":
            if absolute or names:
                return None, INVALID
            up += 1
            continue
        if not _part_ok(part, windows):
            return None, INVALID
        names.append(part)
    return Value(text, absolute, drive, up, names), None


def _root_of(drive):
    return (drive + os.sep) if drive else os.sep


def vet_value(base, value, label, lstat=None, verified=None):
    """値の先（フォルダ）を、元の綴りのまま部分ごとに lstat で確かめる。Discovery（FOUND なら git_dir に先のパス）を返す:
    - 絶対パスはその根から、相対パスは基点から。先頭の .. で出るフォルダ（基点とその親）もリンクでないフォルダであること
    - 途中のリンクで止める（LINK。link_path にリンクのパス。先をたどらない）、無い・フォルダでない（INVALID の NOT_ACCEPTED）、
      lstat の失敗（UNREADABLE）
    - verified（並び）を渡すと、リンクでないフォルダと確かめたフォルダの比べる形を足す"""
    lstat = lstat or default_lstat
    if value.absolute:
        current = _root_of(value.drive)
        names = list(value.parts)
    else:
        current = base
        for _ in range(value.up):
            found = _check_dir(current, label, lstat, verified)
            if found is not None:
                return found
            parent = os.path.dirname(current)
            if not parent or _same(parent, current):
                return Discovery(INVALID, NONCANONICAL, label)
            current = parent
        names = list(value.parts)
    if not names:
        found = _check_dir(current, label, lstat, verified)
        if found is not None:
            return found
    for name in names:
        current = os.path.join(current, name)
        found = _check_dir(current, label, lstat, verified)
        if found is not None:
            return found
    result = Discovery(FOUND)
    result.git_dir = current
    return result


def _check_dir(path, label, lstat, verified=None):
    """path がリンクでないフォルダなら None（verified に足す）、ほかは問題の Discovery"""
    st, failed = lstat(path)
    if failed:
        return Discovery(UNREADABLE, label=label)
    if st is None:
        return Discovery(INVALID, NOT_ACCEPTED, label)
    if is_link(st):
        return Discovery(LINK, label=label, link_path=path)
    if not stat.S_ISDIR(st.st_mode):
        return Discovery(INVALID, NOT_ACCEPTED, label)
    if verified is not None:
        verified.append(dir_key(path))
    return None


def locate(base, data, label, lstat=None, windows=None, verified=None):
    """gitfile・commondir の値（末尾の CR・LF を除いたバイト列）を確かめて先のフォルダを求める（Discovery。FOUND なら git_dir）。
    lstat の前に、値を基点（gitfile は作業ツリーの根、commondir は git のフォルダ）と結んで字句どおりに解いた経路でも
    ネットワークの綴りを確かめる（LD-99 の (7)。netspell.path_network の base。Windows でない OS の /net）"""
    value, problem = canonical_value(data, windows)
    if value is None:
        if problem == NETWORK:
            return Discovery(NETWORK, label=label)
        return Discovery(INVALID, NONCANONICAL, label)
    if netspell.path_network(value.text, windows=windows, base=base):
        return Discovery(NETWORK, label=label)
    return vet_value(base, value, label, lstat, verified)


def worktree_matches(value, found, windows=None):
    """LD-102 の (1): 対象の設定の core.worktree の値（git が解いた文字列）が、受け入れた .git（found）の作業ツリーの根と同じ所を
    指すか。ファイルシステムに触れずに決める:
    - 値は正規の形（canonical_value。. の部分・途中の ..・絶対パスの .. を含まない）に限る。絶対パスはその綴りを、相対パスは
      git のフォルダと結んで字句どおりに解いた綴りを、根と綴りの完全一致で比べる（大文字小文字も揃えない。LD-106 の (6)）
    - 相対パスの先頭の .. で出るフォルダは、探索の中でリンクでないフォルダと確かめたもの（found.verified）に限る（リンクの ..
      は綴りの上の親ではなくリンクの先の親へ進み、git は chdir でその先を作業ツリーにするため）
    - submodule の .git/modules/<名前>/config の形（git のフォルダから作業ツリーの根へ戻る相対パス）はこれで通る"""
    if not isinstance(value, str) or found is None or found.git_dir is None or found.root is None:
        return False
    canon, _problem = canonical_value(value.encode("utf-8", "replace"), windows)
    if canon is None:
        return False
    if canon.absolute:
        path = os.path.join(_root_of(canon.drive), *canon.parts) if canon.parts else _root_of(canon.drive)
    else:
        verified = set(found.verified)
        current = found.git_dir
        for _ in range(canon.up):
            if dir_key(current) not in verified:
                return False
            parent = os.path.dirname(current)
            if not parent or _same(parent, current):
                return False
            current = parent
        path = os.path.join(current, *canon.parts) if canon.parts else current
    # LD-106 の (6): 大文字小文字を揃えない（normcase を使わない。区切りの向きと重なりだけを normpath で揃える）
    return os.path.normpath(path) == os.path.normpath(found.root)


def bare_shape(folder, lstat=None):
    """止める側の bare の形: HEAD が種類・中身によらずあり、objects と refs か commondir がある（lstat の失敗はあるとみなす）"""
    lstat = lstat or default_lstat

    def present(name):
        st, failed = lstat(os.path.join(folder, name))
        return failed or st is not None

    return present("HEAD") and ((present("objects") and present("refs")) or present("commondir"))


def accept_git_dir(git_dir, git_label, lstat=None, windows=None, verified=None):
    """進む側の受け入れ（厳しい形）。Discovery（FOUND なら git_dir・common_dir・git_label・common_label・verified）を返す。
    HEAD の形・objects と refs が合わないときの label は .git（受け入れの不合格）、リンクは見つかった所の名前。verified は
    それまでにリンクでないフォルダと確かめたフォルダの比べる形の並び（commondir の先を確かめた分を足す）。windows（None は実行中の
    OS）が偽なら、HEAD の読み取りの権限と objects・refs の検索の権限も求める（LD-106 の (5)。合わなければ受け入れの不合格）"""
    lstat = lstat or default_lstat
    windows = WINDOWS if windows is None else bool(windows)
    verified = [] if verified is None else verified
    head = os.path.join(git_dir, "HEAD")
    st, failed = lstat(head)
    if failed:
        return Discovery(UNREADABLE, label=git_label + "/HEAD")
    if st is None:
        return Discovery(INVALID, NOT_ACCEPTED, ".git")
    if is_link(st):
        return Discovery(LINK, label=git_label + "/HEAD", link_path=head)
    if not stat.S_ISREG(st.st_mode) or st.st_size > HEAD_MAX_BYTES:
        return Discovery(INVALID, NOT_ACCEPTED, ".git")
    # LD-106 の (5): git の validate_headref は HEAD を開いて読む（読めなければ git はその .git を無効とみなす）
    if not windows and not _access(head, os.R_OK):
        return Discovery(INVALID, NOT_ACCEPTED, ".git")
    data, _missing = _read(head, HEAD_MAX_BYTES)
    if data is None:
        return Discovery(UNREADABLE, label=git_label + "/HEAD")
    if not head_form_ok(data):
        return Discovery(INVALID, NOT_ACCEPTED, ".git")
    common_dir = git_dir
    commondir_label = git_label + "/commondir"
    path = os.path.join(git_dir, "commondir")
    st, failed = lstat(path)
    if failed:
        return Discovery(UNREADABLE, label=commondir_label)
    if st is not None:
        if is_link(st):
            return Discovery(LINK, label=commondir_label, link_path=path)
        if not stat.S_ISREG(st.st_mode) or st.st_size > COMMONDIR_MAX_BYTES:
            return Discovery(INVALID, NONCANONICAL, commondir_label)
        data, _missing = _read(path, COMMONDIR_MAX_BYTES)
        if data is None:
            return Discovery(UNREADABLE, label=commondir_label)
        found = locate(git_dir, strip_line_end(data), commondir_label, lstat, windows, verified)
        if found.status != FOUND:
            return found
        common_dir = found.git_dir
    common_label = git_label if _same(common_dir, git_dir) else ".git-common"
    for name in ("objects", "refs"):
        path = os.path.join(common_dir, name)
        st, failed = lstat(path)
        if failed:
            return Discovery(UNREADABLE, label=common_label + "/" + name)
        if st is None:
            return Discovery(INVALID, NOT_ACCEPTED, ".git")
        if is_link(st):
            return Discovery(LINK, label=common_label + "/" + name, link_path=path)
        if not stat.S_ISDIR(st.st_mode):
            return Discovery(INVALID, NOT_ACCEPTED, ".git")
        # LD-106 の (5): git の is_git_directory は objects・refs を access(X_OK) で見る（検索の権限が無いと無効とみなす）
        if not windows and not _access(path, os.X_OK):
            return Discovery(INVALID, NOT_ACCEPTED, ".git")
    result = Discovery(FOUND)
    result.git_dir = git_dir
    result.common_dir = common_dir
    result.git_label = git_label
    result.common_label = common_label
    result.verified = verified
    return result


def _from_gitfile(root, dot_git, st, lstat, windows):
    if st.st_size > GITFILE_MAX_BYTES:
        return Discovery(INVALID, NONCANONICAL, ".git")
    data, _missing = _read(dot_git, GITFILE_MAX_BYTES)
    if data is None:
        return Discovery(UNREADABLE, label=".git")
    value = gitfile_value(data)
    if value is None:
        return Discovery(INVALID, NONCANONICAL, ".git")
    verified = []
    found = locate(root, value, ".git", lstat, windows, verified)
    if found.status != FOUND:
        return found
    return accept_git_dir(found.git_dir, ".git-dir", lstat, windows, verified)


def discover(start, boundary=None, linked_dirs=None, lstat=None, windows=None):
    """start から上へ .git を探す（git の探索をなぞり、止める側に寄せる）。Discovery を返す:
    - 各段で、先にその段のフォルダ自身が bare の形なら BARE（最初に受け入れた .git の段まで。その段を含む）
    - linked_dirs（パスを受けてリンク・junction なら真を返す関数）を渡すと、たどる段のフォルダがリンクのとき LINKED_DIR
      （paths.find_repo_root の保存先の判定。OSError は UNREADABLE）
    - .git がリンクなら LINK、ファイルなら gitfile の値の先、フォルダならその .git を受け入れの判定にかける。最初に見つかった
      .git が受け入れられなければ、上へ続けずにその問題（INVALID・LINK・NETWORK・UNREADABLE）を返す
    - boundary を渡すと、そのフォルダより上は見ない。見つからなければ NONE"""
    lstat = lstat or default_lstat
    current = os.path.abspath(start)
    stop = os.path.normcase(os.path.abspath(boundary)) if boundary is not None else None
    while True:
        if linked_dirs is not None:
            try:
                linked = linked_dirs(current)
            except (OSError, ValueError):
                return Discovery(UNREADABLE, label=".")
            if linked:
                return Discovery(LINKED_DIR, label=".", link_path=current)
        if bare_shape(current, lstat):
            return Discovery(BARE)
        dot_git = os.path.join(current, ".git")
        st, failed = lstat(dot_git)
        if failed:
            return Discovery(UNREADABLE, label=".git")
        if st is not None:
            if is_link(st):
                found = Discovery(LINK, label=".git", link_path=dot_git)
            elif stat.S_ISREG(st.st_mode):
                found = _from_gitfile(current, dot_git, st, lstat, windows)
            elif stat.S_ISDIR(st.st_mode):
                # .git のフォルダそのものはリンクでないと lstat で確かめた（verified の最初）
                found = accept_git_dir(dot_git, ".git", lstat, windows, [dir_key(dot_git)])
            else:
                found = Discovery(INVALID, NOT_ACCEPTED, ".git")
            if found.status == FOUND:
                found.root = current
                found.dot_git = dot_git
                found.kind = "file" if stat.S_ISREG(st.st_mode) else "dir"
            return found
        if stop is not None and os.path.normcase(current) == stop:
            return Discovery(NONE)
        parent = os.path.dirname(current)
        if parent == current or parent == "":
            return Discovery(NONE)
        current = parent
