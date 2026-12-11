# 対象の設定の基準のハッシュ（08-impl-contracts の 2.3・5.2 の config_baseline、U7・LD-24・SC-1・AC-45・INV-35）
# - 対象の .claude/・.mcp.json・.claude-plugin/・CLAUDE.md・.vscode/ の内容を、改行コード（CRLF と CR を LF に）・
#   パス区切り（\ を / に）・列挙の順（パスの昇順）・パスの Unicode（NFC）で正規化して 1 つの SHA-256 にする
#   → CRLF と LF・区切り・順序の違いだけなら一致し、内容の 1 バイトの変更・ファイルの追加と削除・種類の変更は不一致（LD-24）
# - 名前は大文字小文字を区別せずに探す（.Claude/ も含める。Windows では同じものとして harness が読む）
# - .claude/.local/ と .claude/worktrees/（変わりやすい領域）は含めない
# - リンク（シンボリックリンク・junction・reparse point）はリンクの文字列を含め、先が対象の中なら先の内容も同じパスの下に含める
#   （harness はリンクを追って読むので、CLAUDE.md → AGENTS.md のような対象の中のリンクの先の変更も検出する）。
#   先が対象の外のリンク・循環するリンクは「計算できない」（対象の外を読まない。T17）
# - フォルダそのものは含めない（空のフォルダの有無は harness の動作を変えない）。空のファイルは含める
# - 読むだけで、対象に書き込まない。上限の超過・読めないファイルは「計算できない」（uncomputable）にし、一致とみなさない
# - 不一致のときに返すのは変わったパスの名前だけで、内容は返さない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import stat
import unicodedata

from core import jsonio, safe_io, schema

SCHEMA_TAG = "bb.config-baseline/1"
CONFIG_NAMES = (".claude", ".mcp.json", ".claude-plugin", "CLAUDE.md", ".vscode")
# 基準から除く領域（設定の名前の直下の子。大文字小文字を区別しない）
VOLATILE = {".claude": (".local", "worktrees")}
DEFAULT_LIMITS = {"entries": 2000, "bytes": 32 * 1024 * 1024, "file_bytes": 4 * 1024 * 1024, "depth": 16}

KIND_FILE = "f"
KIND_LINK = "l"
KIND_OTHER = "o"

# 走査の 1 項目の種類（検出の表示にも使う）
ITEM_DIR = "dir"
ITEM_FILE = "file"
ITEM_LINK = "link"
ITEM_OTHER = "other"

STATUS_OK = "ok"
STATUS_UNCOMPUTABLE = "uncomputable"

# compare の結果
UNRECORDED = "unrecorded"
MATCH = "match"
CHANGED = "changed"
UNCOMPUTABLE = "uncomputable"
COMPARE_STATUSES = (UNRECORDED, MATCH, CHANGED, UNCOMPUTABLE)

# 計算できない理由
REASON_LABELS = {
    "too_many_entries": "ファイルが多すぎる",
    "too_many_bytes": "合計の大きさが上限を超える",
    "file_too_large": "大きすぎるファイルがある",
    "too_deep": "フォルダが深すぎる",
    "list_failed": "フォルダの一覧を読めない",
    "stat_failed": "ファイルの情報を読めない",
    "read_failed": "ファイルを読めない",
    "link_unreadable": "リンクの先の綴りを読めない",
    "link_outside": "対象の外を指すリンクがある",
    "link_cycle": "循環するリンクがある",
    "changed_during_read": "読む間に変わった",
}

_WANTED = dict((name.lower(), name) for name in CONFIG_NAMES)
_VOLATILE_LOWER = dict((name, tuple(child.lower() for child in children)) for name, children in VOLATILE.items())


class ScanStop(Exception):
    """走査をやめる（計算できない）。reason は REASON_LABELS の鍵、path は対象の中の相対パス"""

    def __init__(self, reason, path=None):
        Exception.__init__(self, reason)
        self.reason = reason
        self.path = path


class _Budget(object):
    def __init__(self, limits):
        self.limits = limits
        self.entries = 0
        self.bytes = 0

    def add_entry(self, rel):
        self.entries += 1
        if self.entries > self.limits["entries"]:
            raise ScanStop("too_many_entries", rel)

    def add_bytes(self, size, rel):
        self.bytes += size
        if self.bytes > self.limits["bytes"]:
            raise ScanStop("too_many_bytes", rel)


# ---- 一覧と種類（読み取りだけ。リンクを追わない）----


def kind_of_stat(st):
    """lstat の結果の種類（ITEM_*）。junction と reparse point はリンクと同じに扱う（2.1 の 12）"""
    attrs = getattr(st, "st_file_attributes", 0) or 0
    if stat.S_ISLNK(st.st_mode) or attrs & safe_io.FILE_ATTRIBUTE_REPARSE_POINT:
        return ITEM_LINK
    if stat.S_ISDIR(st.st_mode):
        return ITEM_DIR
    if stat.S_ISREG(st.st_mode):
        return ITEM_FILE
    return ITEM_OTHER


def lstat(path, rel=None):
    """lstat（無ければ None。読めなければ ScanStop）"""
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        raise ScanStop("stat_failed", rel)


def listdir(path, rel=None):
    """フォルダの名前の一覧（昇順）。読めなければ ScanStop（空と区別する）"""
    try:
        return sorted(os.listdir(path))
    except OSError:
        raise ScanStop("list_failed", rel)


def find_items(dir_path, rel_dir=""):
    """dir_path の直下で CONFIG_NAMES に大文字小文字を区別せずに一致する項目。
    (決まった名前, 実際の名前, 絶対パス, 対象の中の相対パス) の並び（決まった名前の順、同じ名前は実際の名前の順）"""
    found = []
    for actual in listdir(dir_path, rel_dir or "."):
        expected = _WANTED.get(actual.lower())
        if expected is not None:
            found.append((expected, actual, os.path.join(dir_path, actual), join_rel(rel_dir, actual)))
    found.sort(key=lambda item: (CONFIG_NAMES.index(item[0]), item[1]))
    return found


def join_rel(rel_dir, name):
    return name if not rel_dir else rel_dir + "/" + name


def relative(base_real, dir_path):
    """base_real から dir_path への相対パス（/ 区切り。同じなら空）"""
    rel = os.path.relpath(dir_path, base_real)
    if rel in (".", ""):
        return ""
    return rel.replace(os.sep, "/")


def readlink_text(path, rel=None):
    try:
        return os.readlink(path)
    except (OSError, ValueError, NotImplementedError):
        raise ScanStop("link_unreadable", rel)


def read_content(base_real, path, rel, limit):
    """リンクを追わずに読む（base_real の中だけ。経路にリンクが無いこと）"""
    try:
        return safe_io.read_bytes(path, base=base_real, max_bytes=limit)
    except safe_io.SafeIOError as exc:
        if exc.kind == "too_large":
            raise ScanStop("file_too_large", rel)
        if exc.kind in ("link", "missing", "not_file"):
            raise ScanStop("changed_during_read", rel)
        raise ScanStop("read_failed", rel)


# ---- 正規化とハッシュ ----


def normalize_path(rel):
    """パス区切りを / に、空と「.」の部分を除き、NFC にそろえる"""
    text = unicodedata.normalize("NFC", str(rel).replace("\\", "/"))
    return "/".join(part for part in text.split("/") if part not in ("", "."))


def normalize_content(kind, payload):
    """ファイルは改行コードを LF に（CRLF と CR）、リンクの文字列は区切りを / に。ほかは空"""
    data = bytes(payload or b"")
    if kind == KIND_FILE:
        return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if kind == KIND_LINK:
        return data.replace(b"\\", b"/")
    return b""


def entry_digest(kind, payload):
    return kind + ":" + hashlib.sha256(normalize_content(kind, payload)).hexdigest()


def build(entries):
    """(相対パス, 種類, 内容のバイト列) の並びから {"sha256", "paths", "files"} を作る。並びの順・区切り・改行コードに依存しない。
    files はパスごとの 64 桁の SHA-256（種類つきの内容のハッシュから作るので、内容が同じでもファイルとリンクは別の値）。
    正規化で同じパスになった項目は、両方のハッシュを並べて 1 つにする（どちらの変更も検出する）"""
    digests = {}
    for rel, kind, payload in entries:
        if kind not in (KIND_FILE, KIND_LINK, KIND_OTHER):
            raise ValueError("基準の項目の種類が違う: " + str(kind))
        path = normalize_path(rel)
        if not path:
            raise ValueError("基準の項目のパスが空")
        digests.setdefault(path, []).append(entry_digest(kind, payload))
    files = dict((path, jsonio.sha256_hex("+".join(sorted(values)))) for path, values in digests.items())
    paths = sorted(files)
    sha = jsonio.sha256_obj({"schema": SCHEMA_TAG, "files": [[path, files[path]] for path in paths]})
    return {"sha256": sha, "paths": paths, "files": files}


# ---- 走査 ----


def _key(path):
    return os.path.normcase(safe_io.realpath(path))


def _file_entry(base_real, path, rel, budget):
    data = read_content(base_real, path, rel, budget.limits["file_bytes"])
    budget.add_bytes(len(data), rel)
    return (rel, KIND_FILE, data)


def _link(base_real, path, rel, depth, budget, out, stack, skip=()):
    """リンクの文字列と、先が対象の中ならその内容（ファイルはリンクと同じパス、フォルダはパスの下）"""
    out.append((rel, KIND_LINK, os.fsencode(readlink_text(path, rel))))
    try:
        resolved = safe_io.realpath(path)
    except (OSError, ValueError):
        raise ScanStop("link_unreadable", rel)
    if not safe_io.is_within(resolved, base_real):
        raise ScanStop("link_outside", rel)
    st = lstat(resolved, rel)
    if st is None:
        # 先の無いリンク（harness も読めない）は文字列だけ
        return
    kind = kind_of_stat(st)
    if kind == ITEM_FILE:
        out.append(_file_entry(base_real, resolved, rel, budget))
    elif kind == ITEM_DIR:
        _walk(base_real, resolved, rel, depth + 1, budget, out, skip, stack)


def _walk(base_real, dir_path, rel, depth, budget, out, skip, stack):
    if depth > budget.limits["depth"]:
        raise ScanStop("too_deep", rel)
    key = _key(dir_path)
    if key in stack:
        raise ScanStop("link_cycle", rel)
    stack = stack + (key,)
    for name in listdir(dir_path, rel):
        if skip and name.lower() in skip:
            continue
        child = os.path.join(dir_path, name)
        child_rel = rel + "/" + name
        st = lstat(child, child_rel)
        if st is None:
            raise ScanStop("changed_during_read", child_rel)
        _item(base_real, child, child_rel, st, depth + 1, budget, out, (), stack)


def _item(base_real, path, rel, st, depth, budget, out, skip, stack):
    kind = kind_of_stat(st)
    if kind == ITEM_DIR:
        _walk(base_real, path, rel, depth, budget, out, skip, stack)
        return
    budget.add_entry(rel)
    if kind == ITEM_LINK:
        _link(base_real, path, rel, depth, budget, out, stack, skip)
    elif kind == ITEM_FILE:
        out.append(_file_entry(base_real, path, rel, budget))
    else:
        out.append((rel, KIND_OTHER, b""))


def collect(base_real, dirs, limits=None):
    """dirs（base_real の中のフォルダの絶対パス）の直下の設定の項目を走査し、(相対パス, 種類, 内容) の並びを返す"""
    limits = dict(DEFAULT_LIMITS, **(limits or {}))
    budget = _Budget(limits)
    entries = []
    for dir_path in dirs:
        rel_dir = relative(base_real, dir_path)
        for expected, _actual, path, rel in find_items(dir_path, rel_dir):
            st = lstat(path, rel)
            if st is None:
                raise ScanStop("changed_during_read", rel)
            _item(base_real, path, rel, st, 1, budget, entries, _VOLATILE_LOWER.get(expected, ()), ())
    return entries


def compute(base_real, dirs, limits=None):
    """基準のハッシュを計算する。{"status", "reason", "path", "sha256", "paths", "files", "count"}（計算できなければ sha256 は None）"""
    try:
        entries = collect(base_real, dirs, limits)
    except ScanStop as stop:
        return {"status": STATUS_UNCOMPUTABLE, "reason": stop.reason, "path": stop.path, "sha256": None, "paths": [], "files": {}, "count": 0}
    result = build(entries)
    result.update({"status": STATUS_OK, "reason": None, "path": None, "count": len(result["paths"])})
    return result


# ---- 記録した基準との比較 ----


def valid_recorded(recorded):
    """scope の config_baseline の形か（sha256 と paths が要る。files は任意で、形が違えば使わないだけ）"""
    if not isinstance(recorded, dict) or not schema.matches(schema.SHA256, recorded.get("sha256")):
        return False
    paths = recorded.get("paths")
    return isinstance(paths, list) and all(isinstance(path, str) and path for path in paths)


def recorded_files(recorded):
    """記録した基準のパスごとのハッシュ（相対パス → 64 桁の SHA-256）。無い・形が違えば None"""
    files = recorded.get("files") if isinstance(recorded, dict) else None
    if not isinstance(files, dict):
        return None
    if not all(isinstance(key, str) and key and schema.matches(schema.SHA256, value) for key, value in files.items()):
        return None
    return files


def _result(status, added=(), removed=(), modified=(), unlocated=False):
    changed = sorted(set(added) | set(removed) | set(modified))
    return {
        "status": status,
        "changed": changed,
        "added": sorted(added),
        "removed": sorted(removed),
        "modified": sorted(modified),
        "unlocated": bool(unlocated),
    }


def compare(recorded, current):
    """記録した基準（scope の config_baseline）と今の計算を比べる。status は unrecorded・match・changed・uncomputable。
    changed のときは、追加・削除・変更のパスの名前だけを返す（記録に files が無いときは追加と削除だけを特定できる）"""
    if not valid_recorded(recorded):
        return _result(UNRECORDED)
    if not isinstance(current, dict) or current.get("status") != STATUS_OK or not current.get("sha256"):
        return _result(UNCOMPUTABLE)
    if recorded["sha256"] == current["sha256"]:
        return _result(MATCH)
    old_paths = set(normalize_path(path) for path in recorded["paths"])
    new_paths = set(current["paths"])
    added = new_paths - old_paths
    removed = old_paths - new_paths
    modified = set()
    old_files = recorded_files(recorded)
    if old_files is not None:
        normalized = dict((normalize_path(key), value) for key, value in old_files.items())
        for path in new_paths & old_paths:
            if normalized.get(path) != current["files"].get(path):
                modified.add(path)
    unlocated = not (added or removed or modified)
    return _result(CHANGED, added, removed, modified, unlocated)


def reason_label(reason):
    return REASON_LABELS.get(reason, "読めない")
