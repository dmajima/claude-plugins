# 読み書きの唯一の窓口
# - リンク非追従: POSIX は O_NOFOLLOW、Windows は開く前の lstat と開いた後の fstat の一致
# - junction と reparse point は FILE_ATTRIBUTE_REPARSE_POINT で検出し、シンボリックリンクと同じに扱う
# - 実体パスの封じ込め: 書き込みはホーム側の基点とデータ面の基点の中だけ。対象の実体パスの配下は拒む。例外は成果物の置き場所
#   （core/outputs.py。対象のリポジトリの .agent/.local の下）で、リポジトリのルートを基点にし、書ける領域を Roots の within で
#   その 1 つのフォルダの中に狭める（ルートから各部分のリンクを確かめ、リポジトリの本体には書けない）
# - 基点の確かめの順: 基点から各部分を lstat で確かめてから realpath を呼ぶ（経路の途中のリンク・junction を
#   realpath がたどる前に止める。リンクの先がネットワークの場所でも、たどる前に止まる）。どの基点の綴りの中にも無い綴りは、
#   realpath を呼ばずに outside で拒む
# - フォルダは 0700、ファイルは 0600（POSIX）。一時ファイルからの置き換え。追記は fsync まで
# - 追記の開き方: POSIX は O_APPEND。Windows は追記だけの権利（FILE_APPEND_DATA だけ）のハンドルを _winapi.CreateFile で開き、
#   msvcrt.open_osfhandle でバイナリの fd にする（CPython の Windows の O_APPEND は、書くたびに「末尾へ動かす」と「書く」の 2 つに分かれ、
#   複数のプロセスの同時の追記で行が欠け・壊れる。追記だけの権利のハンドルは書く位置を持たず、システムが末尾へ書く）。ctypes は使わない。
#   求める権利はこの 1 つだけ: 開いた後の os.fstat（属性を読む）は権利を求めなくても通り（CreateFile は権利 0 のハンドルでも属性を読める）、
#   os.fsync は追記の権利で通る（2026-12-23 に Windows 11 の Python 3.9.8 と 3.14.4 で確かめた）。書く位置を持つ権利（FILE_WRITE_DATA・
#   GENERIC_WRITE）は、足すと書いた位置に書くハンドルになり、同時の追記がまた欠けるので足さない。
#   古い版の Python（3.9 で確かめた）の _winapi.CreateFile は、パスを UTF-8 のバイト列のまま ANSI のパスとして渡すので、ASCII でない
#   パス（日本語の利用者名など）が別の場所を指す。その版では、ASCII でないパスだけを os.open の O_APPEND で開く（正しい場所に書く。
#   複数のプロセスが同時に追記すると行が欠け得る。版の名前でなく振る舞いで見分ける〔_wide_create_file〕）
# - 一時ファイルは書き先と同じフォルダの「.<16 桁の乱数>.tmp」（書き先の名前を含めず、深い置き場所でもパスを長くしない）
# - 表示（SafeIOError の文）には、どの種類（link・missing・not_dir・not_file・outside・denied・too_large・io）でもパスそのものを
#   出さない（パスには顧客と対象の名前が入り得る）。拒否の種類を文で示し、パスの長さだけを添える（_path_note）。書き込みの失敗（io）は
#   例外の種類とパスの長さで、Windows で長いパスを使えないときの上限に届いて失敗したときは、長いパスの案内を添える（_io_error）。
#   Windows の長さは Windows の数え方（UTF-16 の単位）で数える
# 書き込みの open・os.replace・os.remove・os.mkdir などファイルを変える呼び出しはこのモジュールの中だけに置く
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import secrets
import stat

from core import BBError, jsonio

IS_WINDOWS = os.name == "nt"
if IS_WINDOWS:
    import _winapi
    import msvcrt
O_BINARY = getattr(os, "O_BINARY", 0)
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
O_NOINHERIT = getattr(os, "O_NOINHERIT", 0)
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
DIR_MODE = 0o700
FILE_MODE = 0o600
DEFAULT_MAX_READ = 16 * 1024 * 1024
# 一時ファイルの名前の乱数のバイト数（名前は「.<16 桁>.tmp」。同じフォルダの中に O_EXCL で作り、os.replace で置き換えるので、
# 一意さは乱数と O_EXCL で、置き換えの原子性は同じフォルダの中の os.replace で保つ）
TEMP_TOKEN_BYTES = 8
# Windows で長いパスを使えないとき（LongPathsEnabled が 0 の既定か、長いパスを扱えない python）のパスの文字数の上限。
# ファイルは MAX_PATH の 260 文字（終端を含むので 259 文字まで）、フォルダは 248 文字（CreateDirectory の上限）
WINDOWS_MAX_PATH = 260
WINDOWS_MAX_DIR = 248
# Windows の追記のハンドル（_open_append）の値（Win32 の定まった値）: 追記だけの権利（書く位置を持たない）・共有は読みと書きだけ
# （CPython の os.open と同じ。ほかのプロセスの読みと追記を妨げず、削除を含めないので、開いている間はほかの処理が名前の変更で追記先を
# 差し替えられない）・無ければ作る・ふつうの属性
WINDOWS_FILE_APPEND_DATA = 0x0004
WINDOWS_SHARE_READ_WRITE = 0x0001 | 0x0002
WINDOWS_OPEN_ALWAYS = 4
WINDOWS_OPEN_EXISTING = 3  # _wide_create_file の見分けだけに使う（作らない）
WINDOWS_FILE_ATTRIBUTE_NORMAL = 0x0080


class SafeIOError(BBError):
    """読み書きの拒否・失敗。kind は missing・link・outside・denied・not_file・not_dir・too_large・exists・io"""

    def __init__(self, kind, message, exit_code=13):
        BBError.__init__(self, message, exit_code=exit_code)
        self.kind = kind


def _path_length(path):
    """パスの文字数。Windows は Windows の数え方（UTF-16 の単位。補助面の文字〔絵文字など〕は 2）で数え、上限の判定と表示が
    同じ数を使う。ほかは Python の文字数"""
    if IS_WINDOWS:
        return len(path.encode("utf-16-le", "surrogatepass")) // 2
    return len(path)


def _path_note(path):
    """拒否の表示に添えるパスの長さ（「（パスは N 文字）」）。パスそのものは出さない"""
    return "（パスは %d 文字）" % _path_length(path)


def _too_long(path, exc, limit):
    """Windows で、長いパスを使えずに失敗したらしいか（長さが上限に届き、FileNotFoundError か winerror 206〔名前が長すぎる〕）"""
    return IS_WINDOWS and _path_length(path) >= limit and (isinstance(exc, FileNotFoundError) or getattr(exc, "winerror", None) == 206)


def _io_error(what, exc, path, limit=None):
    """書き込みの失敗の SafeIOError（io）。例外の種類とパスの長さを示し、パスそのものは出さない。Windows で上限（既定は
    ファイルの WINDOWS_MAX_PATH。フォルダは WINDOWS_MAX_DIR を渡す）に届いて失敗したときは、長いパスの案内を添える"""
    limit = WINDOWS_MAX_PATH if limit is None else limit
    if _too_long(path, exc, limit):
        detail = ("パスが %d 文字で、Windows で長いパスを使えないときの上限（%d 文字）に届きます。長いパスを有効にするか、"
                  "ホーム・作業の場所・顧客と対象の名前を短くしてください" % (_path_length(path), limit))
    else:
        detail = "パスは %d 文字" % _path_length(path)
    return SafeIOError("io", "%s: %s（%s）" % (what, exc.__class__.__name__, detail))


def to_slash(path):
    """表示と JSON 用に区切りを / にする（Windows だけ。POSIX の \\ は文字のまま）"""
    if os.sep != "/":
        return path.replace(os.sep, "/")
    return path


def realpath(path):
    return os.path.realpath(os.path.abspath(path))


def _key(path):
    return os.path.normcase(path)


def is_within(child, parent):
    """child が parent と同じか配下か（実体パスどうしを渡す。Windows は大文字小文字を区別しない）"""
    c = _key(child)
    p = _key(parent)
    if c == p:
        return True
    if not p.endswith(os.sep):
        p = p + os.sep
    return c.startswith(p)


def same_path(a, b):
    return _key(realpath(a)) == _key(realpath(b))


def _is_link_stat(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0) or 0
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)


def lstat_or_none(path):
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


def is_link_like(path):
    """シンボリックリンク・junction・reparse point なら True（無ければ False）"""
    st = lstat_or_none(path)
    return st is not None and _is_link_stat(st)


def exists(path):
    return lstat_or_none(path) is not None


def is_dir_nofollow(path):
    st = lstat_or_none(path)
    return st is not None and not _is_link_stat(st) and stat.S_ISDIR(st.st_mode)


def is_file_nofollow(path):
    st = lstat_or_none(path)
    return st is not None and not _is_link_stat(st) and stat.S_ISREG(st.st_mode)


def mtime_nofollow(path):
    """リンクでない通常のファイルの mtime（無い・リンクなら None）"""
    st = lstat_or_none(path)
    if st is None or _is_link_stat(st) or not stat.S_ISREG(st.st_mode):
        return None
    return st.st_mtime


class Roots(object):
    """書き込みを許す基点（bases。実体パス）と、書き込みを拒む領域（deny。対象の実体パス）。given は渡された基点の綴り
    （abspath。realpath の前に各部分を確かめる起点に使う）。within を渡すと、書ける領域を基点の下のその場所の中だけに狭める
    （基点からその場所までの途中のフォルダは ensure_dir が作れるが、ファイルは置けない）"""

    def __init__(self, bases, deny=(), within=()):
        self.bases = [realpath(b) for b in bases if b]
        self.given = [os.path.abspath(b) for b in bases if b]
        self.deny = [realpath(d) for d in deny if d]
        self.within = [os.path.abspath(w) for w in within if w]
        if not self.bases:
            raise SafeIOError("outside", "書き込みの基点がありません")

    def base_of(self, real):
        for base in self.bases:
            if is_within(real, base):
                return base
        return None


def _check_components(base, real_dir):
    """base から real_dir までの各部分がリンク・junction でなくフォルダであることを確かめる"""
    if _key(real_dir) == _key(base):
        parts = []
    else:
        parts = os.path.relpath(real_dir, base).split(os.sep)
    current = base
    st = lstat_or_none(current)
    if st is None:
        raise SafeIOError("missing", "基点がありません" + _path_note(current))
    if _is_link_stat(st) or not stat.S_ISDIR(st.st_mode):
        raise SafeIOError("link", "基点がフォルダでないかリンクです" + _path_note(current))
    for part in parts:
        if part in ("", ".", ".."):
            raise SafeIOError("outside", "基点の外を指すパスです")
        current = os.path.join(current, part)
        st = lstat_or_none(current)
        if st is None:
            raise SafeIOError("missing", "フォルダがありません" + _path_note(current))
        if _is_link_stat(st):
            raise SafeIOError("link", "経路にリンクがあります" + _path_note(current))
        if not stat.S_ISDIR(st.st_mode):
            raise SafeIOError("not_dir", "経路がフォルダではありません" + _path_note(current))


def _check_deny(real, roots):
    for denied in roots.deny:
        if is_within(real, denied):
            raise SafeIOError("denied", "対象の配下には書き込みません" + _path_note(real))
    within = getattr(roots, "within", ())
    if within and not any(is_within(real, allowed) for allowed in within):
        raise SafeIOError("denied", "決めた置き場所の外には書き込みません" + _path_note(real))


def _check_given(base, absolute_dir):
    """渡された綴りの経路が基点の中にあるときは、その綴りの各部分もリンクでないことを確かめる"""
    if is_within(absolute_dir, base):
        _check_components(base, absolute_dir)


def _precheck_given(base, absolute_dir, allow_missing=False):
    """realpath を呼ぶ前に、渡された綴りが base の綴りの中なら、base の下の各部分を上から lstat で確かめる
    （経路の途中のリンク・junction を、realpath がたどる前に止める）。リンクの先の部分は lstat しない。base そのものは見ない
    （基点の綴りは呼び手が決める。基点の上のリンクは利用者の環境として通す）。allow_missing なら、無い部分から先は見ない
    （ensure_dir が作る）"""
    if not is_within(absolute_dir, base) or _key(absolute_dir) == _key(base):
        return
    current = base
    for part in os.path.relpath(absolute_dir, base).split(os.sep):
        if part in ("", ".", ".."):
            raise SafeIOError("outside", "基点の外を指すパスです")
        current = os.path.join(current, part)
        st = lstat_or_none(current)
        if st is None:
            if allow_missing:
                return
            raise SafeIOError("missing", "フォルダがありません" + _path_note(current))
        if _is_link_stat(st):
            raise SafeIOError("link", "経路にリンクがあります" + _path_note(current))
        if not stat.S_ISDIR(st.st_mode):
            raise SafeIOError("not_dir", "経路がフォルダではありません" + _path_note(current))


def _precheck_roots(absolute_dir, roots, allow_missing=False):
    """書き込みの基点の綴り（実体パス、次に渡された綴り）のうち、渡された綴りを含むものから _precheck_given で
    確かめる。どの基点の綴りの中にも無ければ、realpath を呼ばずに outside で拒む（基点から確かめられない綴りをたどらない）"""
    for base in list(roots.bases) + list(getattr(roots, "given", ())):
        if is_within(absolute_dir, base):
            _precheck_given(base, absolute_dir, allow_missing)
            return
    raise SafeIOError("outside", "書き込みの基点の外です" + _path_note(absolute_dir))


def _resolve_for_write(path, roots):
    """書き込み先を検査し、(実体の親フォルダ, 書き込み先の絶対パス) を返す"""
    absolute = os.path.abspath(path)
    name = os.path.basename(absolute)
    if name in ("", ".", ".."):
        raise SafeIOError("outside", "ファイル名がありません")
    parent = os.path.dirname(absolute)
    # 経路の途中のリンクを realpath がたどる前に止める
    _precheck_roots(parent, roots)
    real_parent = realpath(parent)
    base = roots.base_of(real_parent)
    if base is None:
        raise SafeIOError("outside", "書き込みの基点の外です" + _path_note(real_parent))
    dest = os.path.join(real_parent, name)
    _check_deny(dest, roots)
    _check_given(base, parent)
    _check_components(base, real_parent)
    return real_parent, dest


def _refuse_non_regular(dest):
    st = lstat_or_none(dest)
    if st is None:
        return None
    if _is_link_stat(st):
        raise SafeIOError("link", "書き込み先がリンクです" + _path_note(dest))
    if not stat.S_ISREG(st.st_mode):
        raise SafeIOError("not_file", "書き込み先が通常のファイルではありません" + _path_note(dest))
    return st


def ensure_dir(path, roots):
    """フォルダを作る（0700）。基点の中だけで、経路の各部分がリンクでないことを確かめる。実体パスを返す"""
    absolute = os.path.abspath(path)
    # 経路の途中のリンクを realpath がたどる前に止める（無い部分から先は作るので見ない）
    _precheck_roots(absolute, roots, allow_missing=True)
    real = realpath(absolute)
    base = roots.base_of(real)
    if base is None:
        raise SafeIOError("outside", "書き込みの基点の外です" + _path_note(real))
    _check_deny(real, roots)
    if lstat_or_none(base) is None:
        try:
            os.makedirs(base, DIR_MODE)
        except FileExistsError:
            pass
        except OSError as exc:
            raise _io_error("基点を作れません", exc, base, WINDOWS_MAX_DIR)
    _check_components(base, base)
    walk = absolute if is_within(absolute, base) else real
    if _key(walk) == _key(base):
        return real
    current = base
    for part in os.path.relpath(walk, base).split(os.sep):
        if part in ("", ".", ".."):
            raise SafeIOError("outside", "基点の外を指すパスです")
        current = os.path.join(current, part)
        st = lstat_or_none(current)
        if st is None:
            try:
                os.mkdir(current, DIR_MODE)
            except FileExistsError:
                pass
            except OSError as exc:
                raise _io_error("フォルダを作れません", exc, current, WINDOWS_MAX_DIR)
            st = lstat_or_none(current)
            if st is None:
                # 作った（か、在った）はずのフォルダが見えない（競合か、長いパスを扱えない python）。ほかの書き込みの失敗と同じく、
                # 例外の種類（lstat の FileNotFoundError）とパスの長さだけを出す（パスには顧客と対象の名前が入り得る）
                raise _io_error("フォルダを作れません", FileNotFoundError(), current, WINDOWS_MAX_DIR)
        if _is_link_stat(st):
            raise SafeIOError("link", "経路にリンクがあります" + _path_note(current))
        if not stat.S_ISDIR(st.st_mode):
            raise SafeIOError("not_dir", "経路がフォルダではありません" + _path_note(current))
    return real


def _write_all(fd, data):
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise SafeIOError("io", "書き込めません")
        view = view[written:]


def _fchmod(fd, mode):
    if not IS_WINDOWS and hasattr(os, "fchmod"):
        os.fchmod(fd, mode)


def _fsync_dir(real_dir):
    if IS_WINDOWS:
        return
    try:
        fd = os.open(real_dir, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_bytes(path, data, roots, mode=FILE_MODE):
    """一時ファイルに書いて fsync し、置き換える（書き込み先がリンクなら拒む）"""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data は bytes")
    real_parent, dest = _resolve_for_write(path, roots)
    _refuse_non_regular(dest)
    tmp = os.path.join(real_parent, ".%s.tmp" % secrets.token_hex(TEMP_TOKEN_BYTES))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_BINARY | O_NOFOLLOW | O_CLOEXEC | O_NOINHERIT
    try:
        fd = os.open(tmp, flags, mode)
    except OSError as exc:
        raise _io_error("一時ファイルを作れません", exc, tmp)
    try:
        try:
            _fchmod(fd, mode)
            _write_all(fd, bytes(data))
            os.fsync(fd)
        finally:
            os.close(fd)
        _refuse_non_regular(dest)
        try:
            os.replace(tmp, dest)
        except OSError as exc:
            # 一時ファイルの名前は書き先より短いことがあるので、長いパスを使えないときは置き換えで初めて失敗する
            if _too_long(dest, exc, WINDOWS_MAX_PATH):
                raise _io_error("置き換えられません", exc, dest, WINDOWS_MAX_PATH)
            raise
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    _fsync_dir(real_parent)
    return dest


def write_text(path, text, roots, mode=FILE_MODE):
    return write_bytes(path, text.encode("utf-8"), roots, mode)


def write_json(path, obj, roots, mode=FILE_MODE):
    """正規化 JSON + LF の 1 行で書く。書いたバイト列を返す（登録簿のハッシュに使う）"""
    data = jsonio.jsonl_line(obj)
    write_bytes(path, data, roots, mode)
    return data


def _wide_create_file():
    """_winapi.CreateFile が、パスを広い文字（UTF-16）で渡す版か。UTF-8 にしてから渡す古い版だけが、単独のサロゲートで
    UnicodeEncodeError になる。名前に使えない文字を含む綴りなので、どちらの版でも何も開かず、作らない"""
    try:
        handle = _winapi.CreateFile("\ud800|", 0, WINDOWS_SHARE_READ_WRITE, 0, WINDOWS_OPEN_EXISTING, WINDOWS_FILE_ATTRIBUTE_NORMAL, 0)
    except UnicodeEncodeError:
        return False
    except OSError:
        return True
    _winapi.CloseHandle(handle)
    return True


def _open_append(dest, mode):
    """追記のために dest を開いた fd（無ければ作る）。POSIX は O_APPEND（書くたびにシステムが末尾へ書く）で、新しいファイルの権限は mode。
    Windows は、追記だけの権利のハンドルを _winapi.CreateFile で開いてから、msvcrt.open_osfhandle でバイナリの fd にする（モジュールの冒頭の
    「追記の開き方」。mode は使わず、ふつうの属性で作る〔os.open の 0o600 と同じく読み取り専用にしない〕。fd にできなければハンドルを閉じる）。
    パスを広い文字で渡せない古い版の Python で、ASCII でないパスのときだけは os.open を使う。
    リンクを開く前と後の確かめは呼び手が行う。ハンドルは継承しない"""
    if not IS_WINDOWS or (not dest.isascii() and not _wide_create_file()):
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | O_BINARY | O_NOFOLLOW | O_CLOEXEC | O_NOINHERIT
        return os.open(dest, flags, mode)
    handle = _winapi.CreateFile(dest, WINDOWS_FILE_APPEND_DATA, WINDOWS_SHARE_READ_WRITE, 0, WINDOWS_OPEN_ALWAYS,
                                WINDOWS_FILE_ATTRIBUTE_NORMAL, 0)
    try:
        return msvcrt.open_osfhandle(handle, os.O_WRONLY | O_BINARY)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise


def append_bytes(path, data, roots, mode=FILE_MODE):
    """追記して fsync する（書き込み先がリンクなら拒む。開く前後で同じファイルかを確かめる。複数のプロセスの同時の追記でも、1 回の追記は
    欠けず重ならない〔_open_append〕）"""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data は bytes")
    real_parent, dest = _resolve_for_write(path, roots)
    before = _refuse_non_regular(dest)
    try:
        fd = _open_append(dest, mode)
    except OSError as exc:
        raise _io_error("追記のために開けません", exc, dest)
    try:
        opened = os.fstat(fd)
        after = lstat_or_none(dest)
        if after is None or _is_link_stat(after) or not stat.S_ISREG(opened.st_mode):
            raise SafeIOError("link", "追記先が入れ替わりました" + _path_note(dest))
        if (after.st_dev, after.st_ino) != (opened.st_dev, opened.st_ino):
            raise SafeIOError("link", "追記先が入れ替わりました" + _path_note(dest))
        if before is not None and (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise SafeIOError("link", "追記先が入れ替わりました" + _path_note(dest))
        if before is None:
            _fchmod(fd, mode)
        _write_all(fd, bytes(data))
        os.fsync(fd)
    finally:
        os.close(fd)
    return dest


def append_jsonl(path, obj, roots):
    """JSONL の 1 行を追記し、書いた行のバイト列を返す"""
    line = jsonio.jsonl_line(obj)
    append_bytes(path, line, roots)
    return line


def create_exclusive(path, data, roots, mode=FILE_MODE):
    """無いときだけ作る（O_EXCL）。作れたら True、既にあれば False"""
    real_parent, dest = _resolve_for_write(path, roots)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | O_BINARY | O_NOFOLLOW | O_CLOEXEC | O_NOINHERIT
    try:
        fd = os.open(dest, flags, mode)
    except FileExistsError:
        return False
    except OSError as exc:
        raise _io_error("作れません", exc, dest)
    try:
        _fchmod(fd, mode)
        _write_all(fd, bytes(data))
        os.fsync(fd)
    finally:
        os.close(fd)
    return True


def remove_file(path, roots, missing_ok=True):
    """ファイルを消す（リンクならリンクそのものを消し、先には触れない）。フォルダは拒む。消したら True"""
    real_parent, dest = _resolve_for_write(path, roots)
    st = lstat_or_none(dest)
    if st is None:
        if missing_ok:
            return False
        raise SafeIOError("missing", "ファイルがありません" + _path_note(dest))
    if stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode):
        if _is_link_stat(st) and IS_WINDOWS:
            # Windows の junction はフォルダの形をとるので rmdir でリンクだけを外す
            try:
                os.rmdir(dest)
            except OSError as exc:
                raise SafeIOError("io", "消せません: " + exc.__class__.__name__)
            return True
        raise SafeIOError("not_file", "フォルダは消しません" + _path_note(dest))
    try:
        os.remove(dest)
    except FileNotFoundError:
        if missing_ok:
            return False
        raise SafeIOError("missing", "ファイルがありません" + _path_note(dest))
    except OSError as exc:
        raise SafeIOError("io", "消せません: " + exc.__class__.__name__)
    return True


def remove_empty_dir(path, roots):
    """空のフォルダを消す（リンクなら消さない）。消したら True"""
    real_parent, dest = _resolve_for_write(path, roots)
    st = lstat_or_none(dest)
    if st is None or _is_link_stat(st) or not stat.S_ISDIR(st.st_mode):
        return False
    try:
        os.rmdir(dest)
    except OSError:
        return False
    return True


def clear_dir_files(path, roots, suffix=None):
    """フォルダの直下の通常のファイル（とリンク）を消し、空になったらフォルダも消す。消した件数を返す"""
    if not is_dir_nofollow(path):
        return 0
    count = 0
    for name in listdir(path):
        if suffix is not None and not name.endswith(suffix):
            continue
        child = os.path.join(path, name)
        st = lstat_or_none(child)
        if st is None:
            continue
        if stat.S_ISDIR(st.st_mode) and not _is_link_stat(st):
            continue
        if remove_file(child, roots):
            count += 1
    remove_empty_dir(path, roots)
    return count


def set_mtime(path, epoch_seconds, roots):
    """mtime を注入した時計の値にそろえる（診断区間の印の期限の判定を時計の注入で試せるようにする）"""
    real_parent, dest = _resolve_for_write(path, roots)
    if _refuse_non_regular(dest) is None:
        raise SafeIOError("missing", "ファイルがありません" + _path_note(dest))
    try:
        os.utime(dest, (epoch_seconds, epoch_seconds))
    except OSError as exc:
        raise SafeIOError("io", "時刻を設定できません: " + exc.__class__.__name__)


def listdir(path):
    """フォルダの名前の一覧（昇順）。無い・リンク・フォルダでないときは空"""
    if not is_dir_nofollow(path):
        return []
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def _check_read_base(absolute, base):
    parent = os.path.dirname(absolute)
    # 渡された綴りが基点の綴り（渡された綴り、次に実体パス）の中なら、基点から各部分を lstat で確かめてから
    # realpath を呼ぶ。どちらの中にも無ければ realpath を呼ばずに outside で拒む（基点から確かめられない綴りをたどらない）
    given_base = os.path.abspath(base)
    real_base = realpath(base)
    if is_within(parent, given_base):
        _precheck_given(given_base, parent)
    elif is_within(parent, real_base):
        _precheck_given(real_base, parent)
    else:
        raise SafeIOError("outside", "読み取りの基点の外です" + _path_note(parent), exit_code=1)
    real_parent = realpath(parent)
    if not is_within(real_parent, real_base):
        raise SafeIOError("outside", "読み取りの基点の外です" + _path_note(real_parent), exit_code=1)
    _check_given(real_base, parent)
    _check_components(real_base, real_parent)


def read_bytes(path, base=None, max_bytes=DEFAULT_MAX_READ, missing_ok=False):
    """リンクを追わずに読む。base を渡すとその実体パスの中だけ・経路にリンクなしを確かめる"""
    absolute = os.path.abspath(path)
    if base is not None:
        try:
            _check_read_base(absolute, base)
        except SafeIOError as exc:
            if exc.kind == "missing" and missing_ok:
                return None
            raise
    before = lstat_or_none(absolute)
    if before is None:
        if missing_ok:
            return None
        raise SafeIOError("missing", "ファイルがありません" + _path_note(absolute), exit_code=1)
    if _is_link_stat(before):
        raise SafeIOError("link", "リンクは読みません" + _path_note(absolute), exit_code=1)
    if not stat.S_ISREG(before.st_mode):
        raise SafeIOError("not_file", "通常のファイルではありません" + _path_note(absolute), exit_code=1)
    flags = os.O_RDONLY | O_BINARY | O_NOFOLLOW | O_CLOEXEC | O_NOINHERIT
    try:
        fd = os.open(absolute, flags)
    except FileNotFoundError:
        if missing_ok:
            return None
        raise SafeIOError("missing", "ファイルがありません" + _path_note(absolute), exit_code=1)
    except OSError as exc:
        raise SafeIOError("io", "開けません: " + exc.__class__.__name__, exit_code=1)
    try:
        opened = os.fstat(fd)
        if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino) or not stat.S_ISREG(opened.st_mode):
            raise SafeIOError("link", "読む間にファイルが入れ替わりました" + _path_note(absolute), exit_code=1)
        chunks = []
        remaining = max_bytes + 1
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 1024 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if len(data) > max_bytes:
        raise SafeIOError("too_large", "上限を超える大きさです" + _path_note(absolute), exit_code=1)
    return data


def read_text(path, base=None, max_bytes=DEFAULT_MAX_READ, missing_ok=False, encoding="utf-8"):
    data = read_bytes(path, base=base, max_bytes=max_bytes, missing_ok=missing_ok)
    if data is None:
        return None
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        raise SafeIOError("io", "文字コードが違います" + _path_note(os.path.abspath(path)), exit_code=1)


def read_json(path, base=None, max_bytes=DEFAULT_MAX_READ, missing_ok=False):
    """JSON を厳しく読む（jsonio.loads）。読めなければ jsonio.JsonError"""
    data = read_bytes(path, base=base, max_bytes=max_bytes, missing_ok=missing_ok)
    if data is None:
        return None
    return jsonio.loads(data)
