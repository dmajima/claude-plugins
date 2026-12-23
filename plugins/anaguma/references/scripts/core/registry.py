# 登録簿
# registry/targets/{target_key}.json に、保存先の固定・判定に効くファイルのハッシュ・連鎖の末尾・finding_id の連番を持つ
# 書き込みは一時ファイルからの置き換え（safe_io）と registry/locks/{target_key}.lock の排他。読むたびに形を検査する
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re

from core import BBError, jsonio, paths, safe_io, schema

LOCK_STALE_S = 600
LOCK_RETRY = 50
LOCK_WAIT_S = 0.1
MAX_SEQ = 999999

FILE_OK = "ok"
FILE_UNREGISTERED = "unregistered"
FILE_MISMATCH = "mismatch"
FILE_MISSING = "missing"

_FINDING = re.compile(r"BB-([0-9a-f]{8})-([0-9]{4,6})")


class RegistryCorrupt(BBError):
    """登録簿が壊れている（検査不能。終了コード 12）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=12)


class RegistryLockError(BBError):
    """登録簿の排他を取れない（記録の書き込み不能。終了コード 13）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=13)


class LookupFailed(BBError):
    """finding_id から対象を 1 件に絞れない（ARG_INVALID。candidates に候補の対象名）"""

    def __init__(self, message, candidates):
        BBError.__init__(self, message, exit_code=10, reasons=["ARG_INVALID"])
        self.candidates = list(candidates)


# 対象の鍵が同じで、登録の実体パスの綴りが今の対象と違うときの表示（%s は鍵の先頭の 8 文字。登録簿のファイルと対象フォルダの名前の
# 末尾と同じ。パスそのものは出さない。対象の名前が入り得るため）。理由コードは持たない（登録簿の食い違いと同じ、終了コード 12）
TARGET_MISMATCH_MESSAGE = (
    "登録簿のこの対象の鍵（先頭の 8 文字: %s）には、綴りの違うフォルダが登録されています（別のフォルダが同じ鍵になったときのほか、"
    "同じフォルダの名前の大文字と小文字だけを変えたときも止まります）。前の登録の範囲・承諾・台帳を使わずに止めました。"
    "次の手段: 名前を変えたのなら、元の綴りに戻してください。今の綴りで続けるときは、プラグインの references/ops/incident.md の "
    "7 章の 5 の手順で前の登録を外してから、範囲と承諾を登録し直してください"
)


class RegistryTargetMismatch(BBError):
    """対象の鍵が同じで、登録の実体パスの綴りが今の対象と違う（別の対象として扱い、前の登録を使わない。終了コード 12）"""

    def __init__(self, target_key):
        BBError.__init__(self, TARGET_MISMATCH_MESSAGE % str(target_key)[:8], exit_code=12)


def check_target(entry, target_realpath):
    """登録（entry。None なら None のまま）の実体パスの綴りが、今の対象の実体パス（target_realpath。区切りを / にして比べる）と
    同じなら entry を返し、違えば RegistryTargetMismatch。対象の鍵は実体パスを os.path.normcase にした綴りの SHA-256 で、
    Windows の Python 3.10 までの normcase（str.lower）は、NTFS では別の名前の 2 つのフォルダ（ケルビン記号の K と k など）を
    同じ綴りにする。鍵が同じでも、別の対象の範囲と承諾を受け継がないように、文字単位で比べて止める（大文字と小文字だけ
    名前を変えた同じフォルダも止める）"""
    if entry is not None and entry.get("target_realpath") != safe_io.to_slash(target_realpath):
        raise RegistryTargetMismatch(entry.get("target_key"))
    return entry


def _roots(deps):
    return paths.roots(deps)


def _now(deps):
    return jsonio.iso_utc(deps.now())


# ---- 排他 ----


class _Lock(object):
    def __init__(self, deps, target_key):
        self.deps = deps
        self.path = os.path.join(paths.registry_locks_dir(deps), target_key + ".lock")
        self.held = False

    def __enter__(self):
        roots = _roots(self.deps)
        safe_io.ensure_dir(paths.registry_locks_dir(self.deps), roots)
        body = jsonio.jsonl_line({"at": _now(self.deps)})
        for _ in range(LOCK_RETRY):
            if safe_io.create_exclusive(self.path, body, roots):
                self.held = True
                return self
            mtime = safe_io.mtime_nofollow(self.path)
            if mtime is not None and mtime + LOCK_STALE_S < self.deps.now_epoch():
                safe_io.remove_file(self.path, roots)
                continue
            self.deps.sleep(LOCK_WAIT_S)
        raise RegistryLockError("登録簿の排他を取れません: " + safe_io.to_slash(self.path))

    def __exit__(self, exc_type, exc, tb):
        if self.held:
            try:
                safe_io.remove_file(self.path, _roots(self.deps))
            except BBError:
                pass
        return False


_LOCK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def lock(deps, name):
    """登録簿の下の記録（targets のほか）の排他（registry/locks/{name}.lock。with で使う）。target_key だけの名前は、登録簿の
    読み書きが内側で使うので渡さない"""
    if not _LOCK_NAME.fullmatch(name) or schema.is_target_key(name):
        raise ValueError("排他の名前の形が違う")
    return _Lock(deps, name)


# ---- 読み書き ----


def load(deps, target_key):
    """対象の登録を読む（無ければ None）。形が違えば RegistryCorrupt"""
    path = paths.registry_target_path(deps, target_key)
    try:
        entry = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=8 * 1024 * 1024, missing_ok=True)
    except jsonio.JsonError:
        raise RegistryCorrupt("登録簿が JSON として読めません: " + safe_io.to_slash(path))
    except safe_io.SafeIOError as exc:
        raise RegistryCorrupt("登録簿を読めません（%s）: %s" % (exc.kind, safe_io.to_slash(path)))
    if entry is None:
        return None
    errors = schema.validate(entry, schema.REGISTRY_TARGET)
    if errors or entry.get("target_key") != target_key:
        raise RegistryCorrupt("登録簿の形が違います: " + safe_io.to_slash(path))
    return entry


def _save(deps, entry):
    errors = schema.validate(entry, schema.REGISTRY_TARGET)
    if errors:
        raise BBError("登録簿に書く値の形が違います: " + errors[0], exit_code=1)
    roots = _roots(deps)
    safe_io.ensure_dir(paths.registry_targets_dir(deps), roots)
    safe_io.write_json(paths.registry_target_path(deps, entry["target_key"]), entry, roots)


def _update(deps, target_key, mutate):
    with _Lock(deps, target_key):
        entry = load(deps, target_key)
        if entry is None:
            raise BBError("対象が登録簿にありません", exit_code=12)
        result = mutate(entry)
        entry["updated_at"] = _now(deps)
        _save(deps, entry)
        return entry if result is None else result


def list_target_keys(deps):
    names = safe_io.listdir(paths.registry_targets_dir(deps))
    keys = []
    for name in names:
        if name.endswith(".json") and schema.is_target_key(name[:-5]):
            keys.append(name[:-5])
    return keys


def ensure_target(deps, target_key, target_realpath, asset_class, customer_key, data_root, data_root_kind, target_dir):
    """対象を登録する（無いときだけ作る。保存先は最初の決定で固定する）。登録の内容を返す。既にある登録は、実体パスの綴りが
    今の対象と同じときだけ返す（違えば RegistryTargetMismatch。check_target）"""
    with _Lock(deps, target_key):
        entry = load(deps, target_key)
        if entry is not None:
            return check_target(entry, target_realpath)
        now = _now(deps)
        entry = {
            "schema": "bb.registry-target/1",
            "target_key": target_key,
            "target_realpath": safe_io.to_slash(target_realpath),
            "asset_class": asset_class,
            "customer_key": customer_key,
            "data_root": safe_io.to_slash(data_root),
            "data_root_kind": data_root_kind,
            "target_dir": safe_io.to_slash(target_dir),
            "files": {},
            "chains": {},
            "seq_next": 1,
            "created_at": now,
            "updated_at": now,
        }
        _save(deps, entry)
        return entry


def set_fields(deps, target_key, **fields):
    """asset_class・customer_key・data_root・data_root_kind・target_dir を書き換える（固定を解き直すとき）"""
    allowed = ("asset_class", "customer_key", "data_root", "data_root_kind", "target_dir")
    unknown = sorted(set(fields) - set(allowed))
    if unknown:
        raise ValueError("書き換えられない欄: " + ", ".join(unknown))

    def mutate(entry):
        for name, value in fields.items():
            if name in ("data_root", "target_dir") and value is not None:
                value = safe_io.to_slash(value)
            entry[name] = value

    return _update(deps, target_key, mutate)


def touch(deps, target_key):
    """updated_at だけを進める（session end）"""
    return _update(deps, target_key, lambda entry: None)


def fixed_location(entry):
    """decide_data_root に渡す固定の保存先"""
    if not entry:
        return None
    return {"data_root": entry["data_root"], "data_root_kind": entry["data_root_kind"]}


# ---- 固定した保存先が条件を外れたとき ----
# 判定は paths.decide_data_root（書かない。保存先の条件を固定の場所に当て直し、外れたら warnings に fixed_invalid）。
# 登録簿の書き換えはここ（保存先の固定は登録簿の責務）。今の決定で固定し直し、files と chains を消して
# 範囲の確認からやり直させる（元の保存先のファイルは登録と照合できなくなるので使われない。消しはしない）


def relocated_target_dir(entry, data_root):
    """元の対象フォルダの、保存先からの相対の形（targets/{対象名} か customers/{顧客名}/targets/{対象名}）を新しい保存先の下に作る"""
    old_root = os.path.abspath(entry["data_root"])
    old_dir = os.path.abspath(entry["target_dir"])
    if safe_io.is_within(old_dir, old_root) and os.path.normcase(old_dir) != os.path.normcase(old_root):
        parts = os.path.relpath(old_dir, old_root).replace("\\", "/").split("/")
        if parts[0] in ("targets", "customers") and not any(part in ("", ".", "..") for part in parts):
            return os.path.join(data_root, *parts)
    return paths.target_dir(data_root, entry["target_realpath"], entry["target_key"])


def refix_location(deps, target_key, data_root, data_root_kind):
    """今の決定の保存先で固定し直す。files と chains を消し（範囲の確認からやり直す）、seq_next は残す（finding_id を重ねない）。
    (新しい登録, 元の {"data_root", "data_root_kind", "target_dir"}) を返す。元の保存先のファイルには触れない"""
    if data_root_kind not in ("repo", "home") or not data_root:
        raise ValueError("保存先の決定の形が違う")
    with _Lock(deps, target_key):
        entry = load(deps, target_key)
        if entry is None:
            raise BBError("対象が登録簿にありません", exit_code=12)
        previous = {"data_root": entry["data_root"], "data_root_kind": entry["data_root_kind"], "target_dir": entry["target_dir"]}
        entry["target_dir"] = safe_io.to_slash(relocated_target_dir(entry, data_root))
        entry["data_root"] = safe_io.to_slash(data_root)
        entry["data_root_kind"] = data_root_kind
        entry["files"] = {}
        entry["chains"] = {}
        entry["updated_at"] = _now(deps)
        _save(deps, entry)
        return entry, previous


def apply_decision(deps, target_key, decision):
    """decide_data_root の決定（fixed に登録簿の固定を渡して決めたもの）を登録簿に当てる。
    返り値 {"entry", "relocated", "previous"}:
    - 登録が無い: entry は None（登録は最初の書き込みで scope が作る）
    - 固定を使った（fixed_used）: そのまま
    - 固定が条件を外れた（warnings に fixed_invalid）: 今の決定で固定し直し、relocated を真に、previous に元の場所"""
    if not decision or decision.get("kind") not in ("repo", "home") or not decision.get("data_root"):
        raise BBError("状態を置ける保存先がありません", exit_code=13)
    entry = load(deps, target_key)
    if entry is None:
        return {"entry": None, "relocated": False, "previous": None}
    if decision.get("fixed_used"):
        return {"entry": entry, "relocated": False, "previous": None}
    if any(warning.get("code") == "fixed_invalid" for warning in decision.get("warnings") or []):
        entry, previous = refix_location(deps, target_key, decision["data_root"], decision["kind"])
        return {"entry": entry, "relocated": True, "previous": previous}
    if safe_io.same_path(decision["data_root"], entry["data_root"]):
        return {"entry": entry, "relocated": False, "previous": None}
    raise BBError("登録簿に固定した保存先と今の決定が食い違います（固定の場所を渡して決め直してください）", exit_code=1)


def resolve_location(deps, target_key, cwd, target_realpath, check_excluded=None, boundary=None):
    """保存先の決定を 1 回で行う: 登録簿の固定を読み、paths.decide_data_root で決め、外れていれば固定し直す。
    返り値 {"decision", "entry", "relocated", "previous"}。状態をどこにも置けなければ終了コード 13。登録の実体パスの綴りが
    今の対象と違えば、固定も使わずに止める（RegistryTargetMismatch。check_target）"""
    entry = check_target(load(deps, target_key), target_realpath)
    decision = paths.decide_data_root(deps, cwd, target_realpath, check_excluded=check_excluded, fixed=fixed_location(entry), boundary=boundary)
    result = apply_decision(deps, target_key, decision)
    result["decision"] = decision
    return result


def _rel(rel_path):
    if not isinstance(rel_path, str) or rel_path == "" or rel_path.startswith("/") or "\\" in rel_path:
        raise ValueError("登録簿の相対パスの形が違う")
    parts = rel_path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("登録簿の相対パスの形が違う")
    return rel_path


def register_file(deps, target_key, rel_path, kind, data, run_id):
    """判定に効くファイルを書いた直後に、そのバイト列のハッシュを登録する"""
    rel_path = _rel(rel_path)
    if kind not in schema.REGISTRY_FILE_KINDS:
        raise ValueError("登録できない種類: " + str(kind))
    digest = jsonio.sha256_hex(bytes(data))

    def mutate(entry):
        entry["files"][rel_path] = {"sha256": digest, "kind": kind, "written_at": _now(deps), "run_id": run_id}

    _update(deps, target_key, mutate)
    return digest


def verify_file(deps, target_key, rel_path, data):
    """読んだバイト列が登録と一致するか。FILE_OK・FILE_UNREGISTERED・FILE_MISMATCH"""
    rel_path = _rel(rel_path)
    entry = load(deps, target_key)
    if entry is None or rel_path not in entry["files"]:
        return FILE_UNREGISTERED
    if entry["files"][rel_path]["sha256"] != jsonio.sha256_hex(bytes(data)):
        return FILE_MISMATCH
    return FILE_OK


def write_registered(deps, target_key, target_dir, rel_path, kind, obj, run_id, data_root=None, target_realpath=None, roots=None):
    """判定に効くファイルを書き（正規化 JSON）、続けてハッシュを登録する。書いたバイト列を返す。target_dir は rel_path の起点のフォルダ
    （対象フォルダか、成果物の置き場所〔core/outputs.py。書き込みの基点 roots を渡す〕）"""
    rel_path = _rel(rel_path)
    roots = roots or paths.roots(deps, data_root=data_root, target_realpath=target_realpath)
    path = os.path.join(target_dir, *rel_path.split("/"))
    safe_io.ensure_dir(os.path.dirname(path), roots)
    data = safe_io.write_json(path, obj, roots)
    register_file(deps, target_key, rel_path, kind, data, run_id)
    return data


def read_registered(deps, target_key, target_dir, rel_path, max_bytes=8 * 1024 * 1024, base=None):
    """判定に効くファイルを読み、登録と照合する。(obj か None, 状態) を返す。
    状態が FILE_OK のときだけ obj を使ってよい（一致しない・登録が無い → 「未確認」として使わない）。base は経路のリンクを
    確かめる起点（既定は target_dir。成果物の置き場所はリポジトリのルートを渡す）"""
    rel_path = _rel(rel_path)
    path = os.path.join(target_dir, *rel_path.split("/"))
    try:
        data = safe_io.read_bytes(path, base=base or target_dir, max_bytes=max_bytes, missing_ok=True)
    except safe_io.SafeIOError as exc:
        return None, (FILE_MISSING if exc.kind == "missing" else FILE_MISMATCH)
    if data is None:
        return None, FILE_MISSING
    status = verify_file(deps, target_key, rel_path, data)
    if status != FILE_OK:
        return None, status
    try:
        return jsonio.loads(data), FILE_OK
    except jsonio.JsonError:
        return None, FILE_MISMATCH


def update_chain(deps, target_key, rel_path, seq, tail_sha256):
    """連鎖のファイルの末尾（行数・最後の行の SHA-256）を記録する"""
    rel_path = _rel(rel_path)
    if not schema.matches(schema.SHA256, tail_sha256) or isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("連鎖の末尾の形が違う")

    def mutate(entry):
        entry["chains"][rel_path] = {"seq": seq, "tail_sha256": tail_sha256, "updated_at": _now(deps)}

    _update(deps, target_key, mutate)


def get_chain(deps, target_key, rel_path):
    """記録した連鎖の末尾（無ければ None）"""
    rel_path = _rel(rel_path)
    entry = load(deps, target_key)
    if entry is None:
        return None
    return entry["chains"].get(rel_path)


# ---- finding_id ----


def format_finding_id(target_key, seq):
    if not schema.is_target_key(target_key) or isinstance(seq, bool) or not isinstance(seq, int) or not 1 <= seq <= MAX_SEQ:
        raise ValueError("finding_id を作れない値")
    return "BB-%s-%04d" % (target_key[:8], seq)


def allocate_finding_id(deps, target_key):
    """対象ごとの連番で finding_id を採番する（台帳だけが呼ぶ）"""
    box = []

    def mutate(entry):
        seq = entry["seq_next"]
        if seq > MAX_SEQ:
            raise BBError("finding_id の連番が上限に達しました", exit_code=1)
        entry["seq_next"] = seq + 1
        box.append(seq)

    _update(deps, target_key, mutate)
    return format_finding_id(target_key, box[0])


def find_by_finding_id(deps, finding_id):
    """ID の 8 桁で targets/ を前方一致で探し、ちょうど 1 件のときだけ登録の内容を返す。
    0 件・2 件以上は LookupFailed（ARG_INVALID。候補の対象名を持つ）"""
    match = _FINDING.fullmatch(finding_id) if isinstance(finding_id, str) else None
    if match is None:
        raise LookupFailed("finding_id の形が違います", [])
    prefix = match.group(1)
    keys = [key for key in list_target_keys(deps) if key.startswith(prefix)]
    if len(keys) == 1:
        entry = load(deps, keys[0])
        if entry is not None:
            return entry
    names = []
    for key in keys:
        try:
            entry = load(deps, key)
        except RegistryCorrupt:
            entry = None
        names.append(os.path.basename(entry["target_dir"]) if entry else key[:8])
    if not keys:
        raise LookupFailed("finding_id に当たる対象が登録簿にありません", [])
    raise LookupFailed("finding_id に当たる対象が複数あります", names)
