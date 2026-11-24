# 対象の不変の記録と比較（08-impl-contracts の 2.3・3.2 の B06・B30、SC-2・INV-01・AC-01）
# - git 方式（対象が git の作業ツリーの最上位）: HEAD・索引の内容（ls-files -s。stat の情報を含まない）・未追跡の一覧・
#   追跡と未追跡のファイルの内容の SHA-256・git のフォルダの中（索引を除く。objects と lfs は名前が内容のハッシュなので
#   大きさと mtime）。無視されたファイルは記録しない
# - 読まないファイル（evidence/do-not-read.json に名前が当たるダンプ・ログ・バックアップ・本番データの複製）は、どちらの方式
#   でも内容を開かず、大きさと mtime を記録する（SC-12・AC-52・LD-78）。一覧を読めなければ git 方式は検査不能
# - walk 方式（git の管理外・対象がリポジトリの下のフォルダ・git が無い）: ファイルの大きさと mtime、フォルダとリンクの有無
# - 上限の超過・safe.directory による停止・git の失敗・時間切れは「検査不能」（unverifiable）。「差分 0」と書かない
# - status は呼ばない（対象の .git/config の filter を固定のフラグで止められない。git_ro の WORKTREE_CONTENT_COMMANDS）
# - リンク・junction・reparse point は追わない（先を読まず、リンクの文字列だけを記録する。2.1 の 12）
# - 記録したリンク（経路の途中のリンクと .git のリンクを含む）の文字列が、ネットワークや装置の場所の綴り（core/netspell の
#   link_target_network）なら、B06 は診断を止める（TARGET_LINK_NETWORK・終了コード 10。LD-93 の (1)）。判定は lstat と
#   readlink の文字列だけで、表示と data は該当の数と対象の中の相対パスだけ（リンクの先の文字列は出さない）。
#   Windows でない OS の /net は、文字列をリンクのあるフォルダと結んで . と .. を字句どおりに解いた経路でも判定する
#   （LD-100 の (2)）。対象の外を指すローカルのリンクは止めない（在庫の注意の節で示す）
# - git_ro が .git の値（gitdir の行・設定の値・alternates の行など）にネットワークや装置の場所の綴りを見つけて git を
#   呼ばなかったとき（NETWORK_PATH）も、所の名前を記録して同じく止める（LD-96 の (3)）。後の段（B15・B16・B17 の関門。
#   inventory.diagnosis_gate）は記録の link_network.count を読み、1 以上なら止める（LD-96 の (2)）
# - 書き込みは作業フォルダ（B06・B30）と、対象フォルダの runs/{run_id}/（B30。登録簿の target_dir があるとき）だけ
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import re
import stat

from core import BBError, jsonio, netspell, output, paths, reasons, registry, safe_io, schema, window
from core import deps as deps_mod
from tree import git_ro

SCHEMA = "bb.tree/1"

# 上限（08-impl-contracts の 0.3 の「ファイル 20,000」「256 MiB」に合わせて T1-06 で決めた値。試験は limits の注入で小さくする）
MAX_ENTRIES = 20000
MAX_GIT_ENTRIES = 20000
MAX_HASH_BYTES = 256 * 1024 * 1024
DEADLINE_S = 90
DEFAULT_LIMITS = {"entries": MAX_ENTRIES, "git_entries": MAX_GIT_ENTRIES, "hash_bytes": MAX_HASH_BYTES, "deadline_s": DEADLINE_S}
RECORD_MAX_READ = 64 * 1024 * 1024
CHANGES_IN_DATA = 50
CHANGES_IN_DISPLAY = 10
# LD-93 の (1): ネットワークや装置の場所を指すリンクで B06 を止める理由コードと、data・表示に出す相対パスの数
LINK_NETWORK_CODE = "TARGET_LINK_NETWORK"
LINKS_IN_DATA = 50
LINKS_IN_DISPLAY = 10

METHOD_GIT = "git"
METHOD_WALK = "walk"
STATUS_OK = "ok"
STATUS_UNVERIFIABLE = "unverifiable"
UNCHANGED = "unchanged"
CHANGED = "changed"
UNVERIFIABLE = "unverifiable"

BEFORE_NAME = "tree-before.json"
AFTER_NAME = "tree-after.json"

# 検査不能の細目（英小文字の符号）と表示の日本語（6.4 の「検査不能」の語に添える）
REASON_LABELS = {
    "target_unknown": "対象が決まっていません",
    "target_missing": "対象がありません",
    "target_not_dir": "対象がフォルダではありません",
    "target_link": "対象がリンクです",
    "limit_entries": "記録の件数が上限を超えました",
    "limit_git_entries": "git のフォルダの記録の件数が上限を超えました",
    "limit_hash_bytes": "内容を読む量が上限を超えました",
    "deadline": "時間の上限を超えました",
    "safe_directory": "git が safe.directory の規則で読み取りを止めました（上書きしません）",
    "git_error": "git の読み取りが失敗しました",
    "git_network": "git の値（.git の gitdir の行・設定の値・alternates の行）かリンクがネットワークや装置の場所を指すので、git を呼んでいません",
    "git_metadata_link": "git が読む経路にリンクがあり、値を確かめられないので、git を呼んでいません",
    "git_bare": "git の探索の経路に bare の形のフォルダがあるので、git を呼んでいません",
    "git_dir_link": ".git がリンクです",
    "toplevel_mismatch": "git の作業ツリーの最上位が対象と違います",
    "index_unparsed": "git の索引の一覧が読めません",
    "unreadable_root": "対象か git のフォルダを一覧できません",
    "no_before": "事前の記録がありません",
    "before_invalid": "事前の記録が読めません",
    "record_invalid": "記録の形が違います",
    "target_changed": "事前と事後で対象が違います",
    "do_not_read_unavailable": "読まないファイルの一覧（do-not-read.json）を読めません",
}

# 読まないファイルの一覧（照合は名前だけで、大文字小文字を区別しない。suffixes は名前の末尾、names は名前の全体の一致）
DO_NOT_READ_SCHEMA = "bb.do-not-read/1"
DO_NOT_READ_MAX_BYTES = 1024 * 1024
_DO_NOT_READ_RULES = []

_REPARSE = 0x400
_WINDOWS_DEVICE_NAMES = frozenset(
    ["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(1, 10)] + ["lpt%d" % i for i in range(1, 10)]
)


class _Stop(Exception):
    """記録を検査不能で打ち切る"""

    def __init__(self, reason, detail=None):
        Exception.__init__(self, reason)
        self.reason = reason
        self.detail = detail


class _Budget(object):
    def __init__(self, deps, limits):
        self.limits = limits
        self.remaining = int(limits["hash_bytes"])
        self.used = 0
        self.monotonic = deps.monotonic
        self.start = deps.monotonic()
        self.ticks = 0
        # LD-93 の (1): 文字列がネットワークや装置の場所の綴りのリンクの相対パス（記録を打ち切っても残す）
        self.network = []
        # LD-96 の (3): ネットワークや装置の場所を指す git の値の所の名前（.git・.git/config など。git_ro が返す）
        self.network_git = []

    def use(self, size):
        self.remaining -= size
        self.used += size

    def tick(self):
        self.ticks += 1
        if self.ticks % 64 == 0:
            self.check_time()

    def check_time(self):
        if self.monotonic() - self.start > self.limits["deadline_s"]:
            raise _Stop("deadline")


# ---- ファイルシステムの読み取り（リンクを追わない）----


def _is_link(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool((getattr(st, "st_file_attributes", 0) or 0) & _REPARSE)


def _lstat(path):
    """(stat か None, 失敗したか)。無いときは (None, False)"""
    try:
        return safe_io.lstat_or_none(path), False
    except OSError:
        return None, True


def _readlink(path):
    try:
        return safe_io.to_slash(os.readlink(path))
    except (OSError, ValueError, NotImplementedError):
        return None


def _note_network(budget, rel, text, folder):
    """LD-93 の (1): リンクの文字列がネットワークや装置の場所の綴りなら、その相対パスを覚える（文字列だけ。先をたどらない）。
    LD-100 の (2): folder はリンクのあるフォルダ（絶対パス）。Windows でない OS では、文字列をこのフォルダと結んで . と .. を
    字句どおりに解いた経路でも /net を判定する（core/netspell の link_target_network の base）"""
    if netspell.link_target_network(text, base=folder):
        budget.network.append(rel)


def _note_entry(budget, rel, entry, folder):
    if entry[0] == "l":
        _note_network(budget, rel, entry[1], folder)


def _is_device_name(name):
    if os.name != "nt":
        return False
    return name.split(".", 1)[0].rstrip(" ").lower() in _WINDOWS_DEVICE_NAMES


def _do_not_read_path():
    return os.path.join(paths.references_root(), "evidence", "do-not-read.json")


def _do_not_read_rules():
    """evidence/do-not-read.json の照合の規則 [(小文字の suffixes, names の正規表現)]。読めない・形が違えば検査不能（LD-78）"""
    if not _DO_NOT_READ_RULES:
        try:
            doc = safe_io.read_json(_do_not_read_path(), max_bytes=DO_NOT_READ_MAX_BYTES)
            if not isinstance(doc, dict) or doc.get("schema") != DO_NOT_READ_SCHEMA or not isinstance(doc.get("categories"), list):
                raise ValueError("schema")
            rules = []
            for category in doc["categories"]:
                if not isinstance(category, dict) or not isinstance(category.get("suffixes", []), list) or not isinstance(category.get("names", []), list):
                    raise ValueError("category")
                suffixes = tuple(s.lower() for s in category.get("suffixes", []) if isinstance(s, str) and s)
                names = [re.compile(n, re.IGNORECASE) for n in category.get("names", []) if isinstance(n, str) and n]
                rules.append((suffixes, names))
        except (jsonio.JsonError, safe_io.SafeIOError, ValueError, re.error):
            raise _Stop("do_not_read_unavailable")
        _DO_NOT_READ_RULES.append(rules)
    return _DO_NOT_READ_RULES[0]


def _is_do_not_read(name):
    """名前（パスの最後の要素）が読まないファイルに当たるか（中身を開かない。inventory の DoNotRead.match と同じ照合）"""
    lowered = name.lower()
    for suffixes, names in _do_not_read_rules():
        if suffixes and lowered.endswith(suffixes):
            return True
        if any(pattern.fullmatch(name) for pattern in names):
            return True
    return False


def _content_entry(path, st, budget):
    """通常のファイルの内容の記録 ["f", 大きさ, sha256]。読めなければ ["u", 大きさ, mtime_ns]"""
    if st.st_size > budget.remaining:
        raise _Stop("limit_hash_bytes")
    try:
        data = safe_io.read_bytes(path, max_bytes=budget.remaining)
    except safe_io.SafeIOError as exc:
        if exc.kind == "too_large":
            raise _Stop("limit_hash_bytes")
        if exc.kind == "missing":
            return ["x"]
        if exc.kind == "link":
            return ["lp"]
        return ["u", st.st_size, st.st_mtime_ns]
    budget.use(len(data))
    return ["f", len(data), hashlib.sha256(data).hexdigest()]


def _entry_for(path, name, budget, content, gitlink=False):
    """1 件の記録。content が True なら内容の SHA-256、False なら大きさと mtime。読まないファイル（do-not-read.json に名前が
    当たるもの）は content が True でも開かず、大きさと mtime（LD-78）"""
    st, failed = _lstat(path)
    if failed:
        return ["u"]
    if st is None:
        return ["x"]
    if _is_link(st):
        return ["l", _readlink(path)]
    if stat.S_ISDIR(st.st_mode):
        return ["m"] if gitlink else ["d"]
    if not stat.S_ISREG(st.st_mode) or _is_device_name(name):
        return ["o"]
    if content and not _is_do_not_read(name):
        return _content_entry(path, st, budget)
    return ["f", st.st_size, st.st_mtime_ns]


def _listdir(path):
    try:
        return sorted(os.listdir(path)), False
    except OSError:
        return [], True


def _walk(root, limit, limit_reason, budget, classify, skip, prefix=""):
    """root の下をリンクを追わずに歩く。classify(rel_parts, path, name) → 記録。skip(rel_parts) が True なら記録しない。
    prefix はネットワークの綴りのリンクを覚えるときの名前の頭（git のフォルダの .git/ など）"""
    entries = {}
    pending = [()]
    while pending:
        rel_dir = pending.pop()
        abs_dir = os.path.join(root, *rel_dir) if rel_dir else root
        names, failed = _listdir(abs_dir)
        if failed:
            if not rel_dir:
                # 起点を一覧できなければ記録は空になる。空の記録どうしを「差分 0」にしない
                raise _Stop("unreadable_root")
            entries["/".join(rel_dir)] = ["u"]
            continue
        subdirs = []
        for name in names:
            parts = rel_dir + (name,)
            if skip(parts):
                continue
            budget.tick()
            path = os.path.join(abs_dir, name)
            entry = classify(parts, path, name)
            entries["/".join(parts)] = entry
            _note_entry(budget, prefix + "/".join(parts), entry, abs_dir)
            if len(entries) > limit:
                raise _Stop(limit_reason)
            if entry == ["d"]:
                subdirs.append(parts)
        pending.extend(reversed(subdirs))
    return entries


def _skip_nested_index(parts):
    """walk 方式: 入れ子の .git の索引（IDE などが stat の情報を書き直す）を記録しない"""
    if len(parts) < 2 or parts[-2] != ".git":
        return False
    name = parts[-1]
    return name in ("index", "index.lock") or name.startswith("sharedindex.")


def _skip_git_area(parts):
    """git のフォルダの索引と fsmonitor の常駐の作業ファイルを記録しない（AC-01 の「.git/index を除く」）"""
    if parts and parts[0].startswith("fsmonitor--daemon"):
        return True
    name = parts[-1]
    parent = parts[:-1]
    root_level = len(parent) == 0 or (len(parent) == 2 and parent[0] == "worktrees") or (len(parent) >= 2 and parent[0] == "modules")
    return root_level and (name in ("index", "index.lock") or name.startswith("sharedindex."))


def _git_area_classifier(budget):
    def classify(parts, path, name):
        # objects と lfs の中は名前が内容のハッシュなので大きさと mtime で足りる（大きなパックを読まない）
        meta_only = parts[0] in ("objects", "lfs") or (parts[0] == "modules" and "objects" in parts)
        return _entry_for(path, name, budget, content=not meta_only)

    return classify


def _walk_classifier(budget):
    def classify(parts, path, name):
        return _entry_for(path, name, budget, content=False)

    return classify


# ---- 記録 ----


def _base_record(target_real, run_id, phase, deps, limits):
    return {
        "schema": SCHEMA,
        "run_id": run_id,
        "phase": phase,
        "taken_at": jsonio.iso_utc(deps.now()),
        "target_realpath": safe_io.to_slash(target_real),
        "method": None,
        "status": STATUS_OK,
        "reasons": [],
        "detail": None,
        "limits": dict(limits),
        "git": None,
        "entries": {},
        "git_entries": {},
        "counts": {"entries": 0, "git_entries": 0, "hashed_bytes": 0},
        "digest": None,
        # LD-93 の (1)・LD-96 の (3)（比べる対象の外。digest に入れない）
        "link_network": {"count": 0, "paths": [], "git": []},
    }


def _comparable(record):
    return {
        "method": record.get("method"),
        "git": None if record.get("git") is None else {"head": record["git"].get("head"), "index_sha256": record["git"].get("index_sha256")},
        "entries": record.get("entries"),
        "git_entries": record.get("git_entries"),
    }


def _finish(record):
    record["counts"]["entries"] = len(record["entries"])
    record["counts"]["git_entries"] = len(record["git_entries"])
    record["digest"] = jsonio.sha256_obj(_comparable(record))
    return record


def _unverifiable(record, reason, detail=None):
    record["status"] = STATUS_UNVERIFIABLE
    record["reasons"] = [reason]
    record["detail"] = detail
    record["entries"] = {}
    record["git_entries"] = {}
    record["git"] = None
    return _finish(record)


def _git_call(call_id, cwd, deps, budget=None):
    result = git_ro.run(call_id, cwd=cwd, deps=deps)
    if result.kind == git_ro.UNSAFE_REPOSITORY:
        raise _Stop("safe_directory", result.summary())
    if result.kind == git_ro.NETWORK_PATH:
        # LD-96 の (3): .git の値かリンクがネットワークや装置の場所を指すので、git_ro は git を呼んでいない
        if budget is not None:
            budget.network_git.extend(result.network)
        raise _Stop("git_network")
    if result.kind == git_ro.METADATA_LINK:
        raise _Stop("git_metadata_link")
    if result.kind == git_ro.BARE_REPOSITORY:
        raise _Stop("git_bare")
    if not result.ok:
        raise _Stop("git_error", result.summary())
    return result


def _decide_method(target_real, budget):
    """.git の有無で方式を決める（git を呼ばない）。.git が無ければ walk、リンクなら検査不能（文字列がネットワークや装置の
    場所の綴りなら覚える。LD-93 の (1)）"""
    marker = os.path.join(target_real, ".git")
    st, failed = _lstat(marker)
    if failed:
        raise _Stop("git_error", {"call": "lstat", "kind": "io", "code": None})
    if st is None:
        return METHOD_WALK
    if _is_link(st):
        _note_network(budget, ".git", _readlink(marker), target_real)
        raise _Stop("git_dir_link")
    if stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode):
        return METHOD_GIT
    return METHOD_WALK


def _safe_parts(rel, target_real):
    """git が返したパスを部分に分ける。空・.・..・Windows の : と \\ を含む・対象の外を指すなら None"""
    parts = tuple(rel.split("/"))
    if any(part in ("", ".", "..") for part in parts):
        return None
    if os.name == "nt" and any(":" in part or "\\" in part for part in parts):
        return None
    if not safe_io.is_within(os.path.abspath(os.path.join(target_real, *parts)), target_real):
        return None
    return parts


def _dir_ok_cache(target_real, budget):
    """追跡のパスの途中のフォルダがリンクでないか（字句の経路で確かめる。結果を覚える）。途中のリンクの文字列が
    ネットワークや装置の場所の綴りなら覚える（そのリンクが一覧に無いときも。LD-93 の (1)）"""
    known = {(): True}

    def ok(dir_parts):
        if dir_parts in known:
            return known[dir_parts]
        good = ok(dir_parts[:-1])
        if good:
            path = os.path.join(target_real, *dir_parts)
            st, failed = _lstat(path)
            good = (not failed) and st is not None and not _is_link(st) and stat.S_ISDIR(st.st_mode)
            if not failed and st is not None and _is_link(st):
                _note_network(budget, "/".join(dir_parts), _readlink(path), os.path.dirname(path))
        known[dir_parts] = good
        return good

    return ok


def _snapshot_git(record, target_real, deps, limits, budget):
    top = _git_call("toplevel", target_real, deps, budget)
    top_real = git_ro.resolve_dir(top.out, target_real)
    if top_real is None or not safe_io.same_path(top_real, target_real):
        # 対象の .git/config の core.worktree などで作業ツリーが対象の外を指す
        raise _Stop("toplevel_mismatch")
    git_dir = git_ro.resolve_dir(_git_call("git_dir", target_real, deps, budget).out, target_real)
    common_dir = git_ro.resolve_dir(_git_call("common_dir", target_real, deps, budget).out, target_real)
    head = _git_call("head", target_real, deps, budget)
    index = _git_call("index_entries", target_real, deps, budget)
    untracked = _git_call("untracked", target_real, deps, budget)
    budget.check_time()
    try:
        index_entries = git_ro.parse_index_entries(index.out)
    except ValueError:
        raise _Stop("index_unparsed")
    gitlinks = set()
    tracked = set()
    for mode, oid, stage, path in index_entries:
        tracked.add(path)
        if mode == "160000":
            gitlinks.add(path)
    untracked_paths = set(p.rstrip("/") for p in git_ro.split_nul(untracked.out))
    all_paths = sorted(tracked | untracked_paths)
    if len(all_paths) > limits["entries"]:
        raise _Stop("limit_entries")
    record["git"] = {
        "head": head.out.strip() if head.code == 0 and head.out.strip() else None,
        "index_sha256": jsonio.sha256_hex(index.out),
        "index_count": len(index_entries),
        "untracked_count": len(untracked_paths),
        "git_dir": safe_io.to_slash(git_dir) if git_dir else None,
        "common_dir": safe_io.to_slash(common_dir) if common_dir else None,
    }
    dir_ok = _dir_ok_cache(target_real, budget)
    entries = {}
    for rel in all_paths:
        budget.tick()
        parts = _safe_parts(rel, target_real)
        if parts is None:
            # 細工した索引の「../」「C:/」などは対象の外を指すので読まない
            entries[rel] = ["u"]
            continue
        if not dir_ok(parts[:-1]):
            entries[rel] = ["lp"]
            continue
        entries[rel] = _entry_for(os.path.join(target_real, *parts), parts[-1], budget, content=True, gitlink=rel in gitlinks)
        _note_entry(budget, rel, entries[rel], os.path.join(target_real, *parts[:-1]))
    record["entries"] = entries
    # git のフォルダ（worktree は共有のフォルダの中に自分のフォルダがある。別の場所なら両方を歩く）
    areas = []
    if common_dir:
        areas.append(common_dir)
    if git_dir and not (common_dir and safe_io.is_within(git_dir, common_dir)):
        areas.append(git_dir)
    git_entries = {}
    for i, area in enumerate(areas):
        st, failed = _lstat(area)
        if failed or st is None or _is_link(st) or not stat.S_ISDIR(st.st_mode):
            raise _Stop("git_error", {"call": "git_dir", "kind": "not_dir", "code": None})
        prefix = ".git/" if i == 0 else ".git-dir/"
        walked = _walk(area, limits["git_entries"], "limit_git_entries", budget, _git_area_classifier(budget), _skip_git_area,
                       prefix=prefix)
        for rel, entry in walked.items():
            git_entries[prefix + rel] = entry
        if len(git_entries) > limits["git_entries"]:
            raise _Stop("limit_git_entries")
    record["git_entries"] = git_entries


def take_snapshot(target, deps=None, limits=None, phase="before", run_id=None):
    """対象の記録を作る（読み取りだけ）。検査不能も記録として返す（status が unverifiable）"""
    deps = deps_mod.ensure(deps)
    limits = dict(DEFAULT_LIMITS, **(limits or {}))
    target_abs = os.path.abspath(target)
    record = _base_record(safe_io.realpath(target_abs), run_id, phase, deps, limits)
    st, failed = _lstat(target_abs)
    if failed or st is None:
        return _unverifiable(record, "target_missing")
    if _is_link(st):
        return _unverifiable(record, "target_link")
    if not stat.S_ISDIR(st.st_mode):
        return _unverifiable(record, "target_not_dir")
    target_real = safe_io.realpath(target_abs)
    budget = _Budget(deps, limits)
    try:
        method = _decide_method(target_real, budget)
        record["method"] = method
        if method == METHOD_GIT:
            _snapshot_git(record, target_real, deps, limits, budget)
        else:
            record["entries"] = _walk(target_real, limits["entries"], "limit_entries", budget, _walk_classifier(budget), _skip_nested_index)
        budget.check_time()
    except _Stop as stop:
        record = _unverifiable(record, stop.reason, stop.detail)
        record["link_network"] = _network_summary(budget)
        return record
    record["counts"]["hashed_bytes"] = budget.used
    record["link_network"] = _network_summary(budget)
    return _finish(record)


def _network_summary(budget):
    """LD-93 の (1)・LD-96 の (3): ネットワークや装置の場所を指すリンクの相対パスと git の値の所の名前（それぞれ重複を除いて
    昇順。count は両方の数の和。リンクの先と値の文字列は入れない）"""
    links = sorted(set(budget.network))
    git_values = sorted(set(budget.network_git))
    return {"count": len(links) + len(git_values), "paths": links[:LINKS_IN_DATA], "git": git_values[:LINKS_IN_DATA]}


# ---- 比較 ----


def _valid_record(record):
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        return False
    for name in ("status", "method", "entries", "git_entries", "target_realpath", "digest"):
        if name not in record:
            return False
    if not isinstance(record["entries"], dict) or not isinstance(record["git_entries"], dict):
        return False
    return record["digest"] == jsonio.sha256_obj(_comparable(record))


def _diff_area(before, after, area, prefix=""):
    changes = []
    for path in sorted(set(before) | set(after)):
        if path not in after:
            changes.append({"area": area, "path": prefix + path, "change": "removed"})
        elif path not in before:
            changes.append({"area": area, "path": prefix + path, "change": "added"})
        elif before[path] != after[path]:
            changes.append({"area": area, "path": prefix + path, "change": "modified"})
    return changes


def _counts(changes):
    counts = {"added": 0, "removed": 0, "modified": 0}
    for change in changes:
        counts[change["change"]] += 1
    return counts


def compare(before, after):
    """事前と事後の記録を比べる。result は unchanged・changed・unverifiable"""
    reasons = []
    for record in (before, after):
        if not _valid_record(record):
            reasons.append("record_invalid")
        elif record["status"] != STATUS_OK:
            reasons.extend(record.get("reasons") or ["record_invalid"])
    if not reasons and os.path.normcase(before["target_realpath"]) != os.path.normcase(after["target_realpath"]):
        reasons.append("target_changed")
    if reasons:
        return {"result": UNVERIFIABLE, "reasons": sorted(set(reasons)), "changes": [], "counts": _counts([])}
    changes = []
    if before["method"] != after["method"]:
        changes.append({"area": "meta", "path": ".git", "change": "added" if after["method"] == METHOD_GIT else "removed"})
    else:
        if before["method"] == METHOD_GIT:
            for key, label in (("head", "HEAD"), ("index_sha256", "（索引）")):
                if (before["git"] or {}).get(key) != (after["git"] or {}).get(key):
                    changes.append({"area": "meta", "path": label, "change": "modified"})
        changes.extend(_diff_area(before["entries"], after["entries"], "worktree"))
        changes.extend(_diff_area(before["git_entries"], after["git_entries"], "git"))
    return {"result": CHANGED if changes else UNCHANGED, "reasons": [], "changes": changes, "counts": _counts(changes)}


# ---- B06・B30 ----


def _target_of(state):
    target = state.get("target_realpath")
    if not target:
        raise _Stop("target_unknown")
    return target


def _work_record_path(deps, run_id, name):
    return os.path.join(paths.work_dir(deps, run_id), name)


def _roots(deps, state):
    return paths.roots(deps, state.get("data_root"), state.get("target_realpath"))


def _reason_text(reasons):
    labels = [REASON_LABELS.get(code, code) for code in reasons]
    return "・".join(labels) if labels else "不明"


def _method_text(record):
    return {"git": "git", "walk": "大きさと更新時刻"}.get(record.get("method"), "不明")


def _shown(rel):
    """表示と data に出す相対パス（対象の名前はデータ。制御文字・方向の制御・表せない文字は U+FFFD にする）"""
    out = []
    for ch in rel:
        code = ord(ch)
        if code < 0x20 or 0x7F <= code < 0xA0 or 0xD800 <= code <= 0xDFFF or 0x202A <= code <= 0x202E or 0x2066 <= code <= 0x2069:
            out.append("�")
        else:
            out.append(ch)
    return "".join(out)


def _network_envelope(cmd, run_id, record, data):
    """LD-93 の (1)・LD-96 の (3): ネットワークや装置の場所を指すリンクか git の値があれば診断を止める（終了コード 10。
    リンクの先と値の文字列は出さない）"""
    network = record["link_network"]
    git_values = network.get("git") or []
    links = network["count"] - len(git_values)
    book = reasons.book()
    stop = book.stop(LINK_NETWORK_CODE)
    display = []
    if links:
        display.append("対象の記録: ネットワークや装置の場所を指すリンクが %d 件あります（リンクの文字列だけで判定し、リンクの先は開いていません）"
                       % links)
        display.extend("  リンク: " + _shown(rel) for rel in network["paths"][:LINKS_IN_DISPLAY])
        if links > LINKS_IN_DISPLAY:
            display.append("  ほか %d 件" % (links - LINKS_IN_DISPLAY))
    if git_values:
        display.append("対象の記録: ネットワークや装置の場所を指す git の値が %d か所あります（値の文字列だけで判定し、git を呼んでいません）"
                       % len(git_values))
        display.extend("  git の値: " + _shown(label) for label in git_values[:LINKS_IN_DISPLAY])
    if record["status"] != STATUS_OK:
        display.append("対象の記録: 検査不能（%s）" % _reason_text(record["reasons"]))
    return output.envelope(cmd, run_id=run_id, exit_code=10, stop=stop, reasons=[LINK_NETWORK_CODE],
                           display=display + reasons.display_lines(stop), data=data, book=book)


def snapshot_envelope(run_id, deps=None, limits=None):
    """B06 `tree snapshot --run <R>`: 事前の記録を作業フォルダに書く。検査不能は終了コード 12。ネットワークや装置の場所を
    指すリンクがあれば TARGET_LINK_NETWORK で止める（終了コード 10。LD-93 の (1)）"""
    cmd = "tree snapshot"
    deps = deps_mod.ensure(deps)
    try:
        state = window.load_state(deps, run_id)
        try:
            target = _target_of(state)
        except _Stop as stop:
            record = _base_record("", run_id, "before", deps, dict(DEFAULT_LIMITS, **(limits or {})))
            record["target_realpath"] = None
            record = _unverifiable(record, stop.reason)
        else:
            record = take_snapshot(target, deps=deps, limits=limits, phase="before", run_id=run_id)
        path = _work_record_path(deps, run_id, BEFORE_NAME)
        safe_io.write_json(path, record, _roots(deps, state))
    except BBError as exc:
        return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    ok = record["status"] == STATUS_OK
    data = {
        "status": record["status"],
        "method": record["method"],
        "entries": record["counts"]["entries"],
        "git_entries": record["counts"]["git_entries"],
        "reasons": record["reasons"],
        "detail": record["detail"],
        "record": safe_io.to_slash(path),
        "link_network": {"count": record["link_network"]["count"], "paths": [_shown(rel) for rel in record["link_network"]["paths"]],
                         "git": [_shown(label) for label in record["link_network"].get("git") or []]},
    }
    if record["link_network"]["count"]:
        try:
            return _network_envelope(cmd, run_id, record, data)
        except BBError as exc:
            return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    if ok:
        display = ["対象の記録: %d 件（方式 %s・git のフォルダ %d 件）" % (data["entries"], _method_text(record), data["git_entries"])]
    else:
        display = ["対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります" % _reason_text(record["reasons"])]
    return output.envelope(cmd, run_id=run_id, exit_code=0 if ok else 12, display=display, data=data)


def _load_before(deps, run_id):
    path = _work_record_path(deps, run_id, BEFORE_NAME)
    try:
        record = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=RECORD_MAX_READ, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, "before_invalid"
    if record is None:
        return None, "no_before"
    if not _valid_record(record) or record.get("run_id") != run_id or record.get("phase") != "before":
        return None, "before_invalid"
    return record, None


def _persist(deps, state, run_id, before, after):
    """対象フォルダの runs/{run_id}/ に事前・事後の記録を写す（4.3。登録簿の target_dir があるときだけ）。
    写せなくても比較の結果は変えない（理由を data と display に出す）"""
    key = state.get("target_key")
    if not key or not schema.is_target_key(key):
        return {"persisted": False, "why": "no_target_key"}
    try:
        entry = registry.load(deps, key)
    except BBError:
        return {"persisted": False, "why": "registry_unreadable"}
    if not entry or not entry.get("target_dir"):
        return {"persisted": False, "why": "no_target_dir"}
    roots = _roots(deps, state)
    run_dir = os.path.join(entry["target_dir"], "runs", run_id)
    try:
        safe_io.ensure_dir(run_dir, roots)
        if before is not None:
            safe_io.write_json(os.path.join(run_dir, BEFORE_NAME), before, roots)
        safe_io.write_json(os.path.join(run_dir, AFTER_NAME), after, roots)
    except safe_io.SafeIOError as exc:
        return {"persisted": False, "why": "write_failed_" + exc.kind}
    return {"persisted": True, "run_dir": safe_io.to_slash(run_dir)}


def verify_envelope(run_id, deps=None, limits=None):
    """B30 `tree verify --run <R>`: 事後の記録を作って比べる。差分 0 は 0、差分あり・検査不能は 12"""
    cmd = "tree verify"
    deps = deps_mod.ensure(deps)
    try:
        state = window.load_state(deps, run_id)
        before, before_problem = _load_before(deps, run_id)
        try:
            target = _target_of(state)
        except _Stop as stop:
            after = _unverifiable(_base_record("", run_id, "after", deps, dict(DEFAULT_LIMITS, **(limits or {}))), stop.reason)
            after["target_realpath"] = None
        else:
            after = take_snapshot(target, deps=deps, limits=limits, phase="after", run_id=run_id)
        safe_io.write_json(_work_record_path(deps, run_id, AFTER_NAME), after, _roots(deps, state))
        problems = [] if before_problem is None else [before_problem]
        if after["status"] != STATUS_OK or after.get("target_realpath") is None:
            problems.extend(after["reasons"] or ["record_invalid"])
        if problems:
            verdict = {"result": UNVERIFIABLE, "reasons": sorted(set(problems)), "changes": [], "counts": _counts([])}
        else:
            verdict = compare(before, after)
        persisted = _persist(deps, state, run_id, before, after)
    except BBError as exc:
        return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    data = {
        "result": verdict["result"],
        "reasons": verdict["reasons"],
        "counts": verdict["counts"],
        "changes": verdict["changes"][:CHANGES_IN_DATA],
        "changes_total": len(verdict["changes"]),
        "method": after.get("method"),
        "entries": after["counts"]["entries"],
        "record": safe_io.to_slash(_work_record_path(deps, run_id, AFTER_NAME)),
    }
    data.update(persisted)
    if verdict["result"] == UNCHANGED:
        display = ["対象の不変: 差分 0（方式 %s・記録 %d 件）" % (_method_text(after), data["entries"])]
        exit_code = 0
    elif verdict["result"] == CHANGED:
        c = verdict["counts"]
        display = ["対象の不変: 差分あり（追加 %d・削除 %d・変更 %d）。対象が診断の間に変わりました" % (c["added"], c["removed"], c["modified"])]
        labels = {"added": "追加", "removed": "削除", "modified": "変更"}
        for change in verdict["changes"][:CHANGES_IN_DISPLAY]:
            display.append("  %s: %s" % (labels[change["change"]], change["path"]))
        if len(verdict["changes"]) > CHANGES_IN_DISPLAY:
            display.append("  ほか %d 件" % (len(verdict["changes"]) - CHANGES_IN_DISPLAY))
        exit_code = 12
    else:
        display = ["対象の不変: 検査不能（%s）。「差分 0」とは書きません" % _reason_text(verdict["reasons"])]
        exit_code = 12
    if not persisted["persisted"] and persisted["why"].startswith("write_failed"):
        display.append("記録を対象フォルダに写せませんでした（%s）" % persisted["why"])
    return output.envelope(cmd, run_id=run_id, exit_code=exit_code, display=display, data=data)


# ---- サブコマンドの入口（entry/dispatch の module_main が呼ぶ。argv は REST の語の並び）----


def main(argv, deps=None):
    """B06 `tree snapshot --run <R>`・B30 `tree verify --run <R>`。封筒を出して終了コードを返す"""
    argv = list(argv)
    if len(argv) != 4 or argv[0] != "tree" or argv[1] not in ("snapshot", "verify") or argv[2] != "--run" or not schema.is_run_id(argv[3]):
        raise BBError("使い方: tree snapshot --run <run_id> / tree verify --run <run_id>", exit_code=2)
    build = snapshot_envelope if argv[1] == "snapshot" else verify_envelope
    return output.emit(build(argv[3], deps=deps))
