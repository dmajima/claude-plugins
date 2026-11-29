# 開始前の検査（08-impl-contracts の 2.3・3.2 の B05・B13・4.2・6.2・6.3、spec 5.5 の D19、SC-1・SC-15・SC-16・U7・U8、
#   AC-13・AC-45・INV-17・INV-18・INV-34・INV-35・INV-41・LD-12・LD-24・LD-34・LD-35・LD-40・LD-44・LD-48・LD-71・LD-82・LD-91・LD-99）
# - B05 `preflight run --run <R>`
#   1. 記録した venv の元の python（base_executable・base_prefix）と venv の python の実体が対象の配下なら終了コード 13
#   2. 対象の .claude/・.mcp.json・.claude-plugin/・CLAUDE.md・.vscode/ の検出（有無・空・リンク・サブフォルダ・大文字小文字）。
#      cwd が対象の配下なら、対象のルートから cwd までの各フォルダを調べる。.claude/ の settings.json と settings.local.json は
#      JSON として読み、env の上書きはキー名だけを残す（値は残さない）。disableAllHooks・フックの有無も記録する
#   3. 作業領域（cwd）と対象のルートにある記録の無い .venv を示す（使わない）
#   4. 保存先の決定（4.2。除外の確認の git は cwd 側のリポジトリで呼び、対象では呼ばない。リンクの検査は実体パスにする前の経路
#      〔os.getcwd() の絶対パスと、採れるなら PWD〕で行い、場所は実体パスで決める〔LD-71〕）
#   4b. 対象のリモート（tree の git_ro の remote_url。読み取りだけ。対象がリポジトリの外なら git を呼ばない）を読み、登録簿と一致する
#      scope があれば target.remote と比べる。非対話で違う（追加・削除を含む）・読めないときは、範囲を確認済みとして扱わない
#      （SCOPE_UNCONFIRMED。F-2「範囲の差分があれば停止」。同じ場所に別のリポジトリが置かれた可能性があるため安全側に倒す）。
#      対話では止めず、tmp/preflight.json の remote に残して②の計画の本文に出す
#   4c. git_ro が確かめの結果として git を呼ばなかったとき（対象のリモートの読み取り・保存先の除外の確認）は、その理由の細目
#      （include・alternates・正規の形でない値・.git の受け入れの不合格・git の版など）を表示に出す（LD-99 の (9)）
#   5. 対話・非対話の判定（mode）と D19 の判定（6.2 の順。最初に当たったコードを stop に、同時に当たったものを others に）
#   6. cwd が対象の配下なら基準のハッシュ（baseline）を計算し、確認済みの scope の config_baseline と比べる
#   7. 権限モードと版（client_version）の表示の材料（B2）と、計画本文の起動位置の行（F-3 の 5 行目）を作る
#   8. 作業フォルダの tmp/preflight.json・state.json と窓の印（data_root・target_realpath・attended）に書く
#   （登録簿の新しい登録は作らない。初回は区分と顧客名が未定で対象フォルダを決められないので、scope の担当が state の保存先で
#   登録する。固定した保存先が条件を外れたときだけ、registry.resolve_location が今の決定で固定し直す〔LD-40〕）
# - B13 `mode downgrade --run <R>`: 以後を非対話として扱い、tmp/preflight.json の検査の結果から非対話の関門を評価し直す
# - 対象に書き込まない。対象のスクリプトと設定に書かれたコマンドを実行しない（claude --version は対象の外の実体だけ）
# - 顧客の承諾の開始の条件（5.3）は、確認済みの scope が顧客のときだけここで確かめる。条件の正本は scope/consent.py の
#   gate_codes で、ここから呼ぶ（preflight → scope の向き。scope は preflight を import せず、tmp/preflight.json を読む）
# - 区分が未定（対話の初回）のときは、区分ごとの判定（by_asset）を tmp/preflight.json に残し、①の回答の記録（B12）がそれを使う
# - tmp/preflight.json の最上位の launch_line・baseline_status・cwd_in_target・baseline・client_version は、scope の計画本文
#   （B14 の 5 行目と 7 行目）と②の承認での基準の記録（B12）が読む。remote（recorded・current・status: match・changed・unknown・
#   reason。登録簿と一致する scope があるときだけ。無ければ null）は計画本文の 1 行目と再実行の差分（scope_guard.preflight_remote）が読む
# - 確認中（12-desktop-cowork-design の 3.2.2・LD-113）: B03 の面の判定（state.surface）・窓（state.hook と窓の印）・面の表から
#   mode.provisional_allowed を決めて mode.decide に渡す。確認中は「質問を出してよい側」として D19 の関門を評価し（範囲の確定へ
#   段の順を進める）、基準・承認・承諾の記録は B12 の結び付けを経るまでどの段もしない
# - Cowork（面が cowork か基点が work。LD-126 の (2) の K1）の非対話は、登録した範囲を確認済みとして扱わない（範囲を使うたびに、
#   その実行で結び付いた ① と ② を求める。SCOPE_UNCONFIRMED）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
from datetime import timezone

from core import BBError, envpolicy, fixedtext, jsonio, output, paths, reasons, registry, retest_hint, safe_io, schema, surface, window
from core import deps as deps_mod
from preflight import baseline, client_version, mode
from scope import consent as scope_consent
from tree import git_ro

SCHEMA = "bb.preflight/1"
RECORD_NAME = "preflight.json"
RECORD_MAX_READ = 8 * 1024 * 1024
CMD_RUN = "preflight run"
CMD_DOWNGRADE = "mode downgrade"
MODES = ("audit", "retest")

SCOPE_FILE = "scope.json"
CONSENT_FILE = "consent.json"
SCOPE_SCHEMA = "bb.scope/1"

POSITION_OUTSIDE = "outside"
POSITION_INSIDE = "inside"
POSITION_ANCESTOR = "ancestor"
POSITIONS = (POSITION_OUTSIDE, POSITION_INSIDE, POSITION_ANCESTOR)
POSITION_LABELS = {
    POSITION_OUTSIDE: "対象の外",
    POSITION_INSIDE: "対象の中",
    POSITION_ANCESTOR: "対象の親フォルダ（対象の外として扱う）",
}

ASSET_SELF = "self"
ASSET_COMPANY = "company"
ASSET_CUSTOMER = "customer"
ASSET_UNKNOWN = "unknown"
ASSET_CLASSES = (ASSET_SELF, ASSET_COMPANY, ASSET_CUSTOMER)
KNOWN_AREAS = ("static", "deps", "config")

# 顧客 × 対話 × cwd が対象の配下で、見つかれば開始しない設定（AC-45。CLAUDE.md は示して続行を確かめる）
STOP_NAMES = (".claude", ".mcp.json", ".claude-plugin")
SETTINGS_NAMES = ("settings.json", "settings.local.json")
SETTINGS_MAX_BYTES = 1024 * 1024
MAX_LISTED = 50
DISPLAY_NAMES = 5

PHASE_RUN = "run"
PHASE_PREAPPROVED = "preapproved_only"
PHASE_NOT_RUN = "not_run"
PHASE_STOP = "stop"

CONSENT_CODES = ("CONSENT_MISSING", "CONSENT_EXPIRED", "CONSENT_SCOPE", "AI_PROCESSING_UNCONFIRMED", "CONTRACT_UNCONFIRMED")

# 対象のリモートと scope の記録（target.remote）の比べ方。値の形は scope の記録と同じ（userinfo を除き、前後の空白を除き、2,048 字まで）
REMOTE_MATCH = "match"
REMOTE_CHANGED = "changed"
REMOTE_UNKNOWN = "unknown"
REMOTE_STATUSES = (REMOTE_MATCH, REMOTE_CHANGED, REMOTE_UNKNOWN)
REMOTE_MAX = 2048
NO_REMOTE_LABEL = "なし"
# next に起動手順（検出した対象の実際の絶対パス）を足すコード（6.3）
START_HINT_CODES = ("CWD_IN_TARGET", "TARGET_CONFIG_CHANGED", "TARGET_ENV_OVERRIDE")

HOOK_CONFIRMED = "confirmed"
HOOK_NOT_CONFIRMED = "not_confirmed"
HOOK_MAYBE_DISABLED = "maybe_disabled"
HOOK_LABELS = {HOOK_CONFIRMED: "有効", HOOK_NOT_CONFIRMED: "未確認", HOOK_MAYBE_DISABLED: "無効の可能性"}
RESIDUAL_MODES = ("auto", "bypassPermissions")
UNKNOWN_MODE_LABEL = "不明"

ROOT_REASON_LABELS = {
    "excluded": "作業ディレクトリのリポジトリ。.claude/.local/ が .gitignore で除外されている",
    "fixed": "登録簿に固定した保存先",
    "no_repo": "作業ディレクトリがリポジトリの外のため、ホーム側",
    "repo_is_target": "診断対象のリポジトリそのものには置かないため、ホーム側",
    "not_excluded": "リポジトリの .claude/.local/ が .gitignore で除外されていないため、ホーム側。.gitignore は編集していません",
    "exclusion_unknown": "リポジトリの除外を確かめられないため、ホーム側。.gitignore は編集していません",
    "link_in_path": "作業ディレクトリの経路にリンクがあるため、ホーム側",
    # LD-97 の (2)（paths.find_repo_root が git の探索の順で bare の形の段を見つけた）
    "bare_repository": "作業ディレクトリの経路に bare の形のフォルダがあるため、ホーム側",
    "invalid_git_dir": "作業ディレクトリの経路で最初に見つかった .git が有効な git のフォルダでないため、ホーム側",
}

_SAFE_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}")
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
_MARKER = re.compile("〈[^〈〉]*〉")


# ---- 小さな部品 ----


def _now(deps):
    return jsonio.iso_utc(deps.now())


def _today(deps):
    tz = deps.local_tz or timezone.utc
    return deps.now().astimezone(tz).date()


def _slash(path):
    return safe_io.to_slash(path) if path else path


def display_key(name):
    """env のキー名の表示（記号・制御文字・隠し文字を含む名前は名前を出さず長さだけ）"""
    if isinstance(name, str) and _SAFE_KEY.fullmatch(name):
        return name
    return "（記号を含む名前 %d 文字）" % (len(name) if isinstance(name, str) else 0)


def _unique(items):
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def sort_run_codes(codes):
    """実行単位のコードを 6.2 の評価の順に並べる（重複を除く）"""
    order = list(reasons.RUN_ORDER)

    def rank(code):
        return (order.index(code), code) if code in order else (len(order), code)

    return sorted(_unique(codes), key=rank)


def _names_text(names, limit=DISPLAY_NAMES):
    names = list(names)
    text = "・".join(names[:limit])
    if len(names) > limit:
        text += "（ほか %d 件）" % (len(names) - limit)
    return text


# ---- 起動位置 ----


def cwd_position(cwd_real, target_real):
    """cwd が対象と同じか配下 → inside、対象が cwd の配下（cwd が祖先）→ ancestor、ほか → outside（LD-48）"""
    if safe_io.is_within(cwd_real, target_real):
        return POSITION_INSIDE
    if safe_io.is_within(target_real, cwd_real):
        return POSITION_ANCESTOR
    return POSITION_OUTSIDE


def chain_dirs(target_real, cwd_real, position):
    """調べるフォルダ: 対象のルートと、cwd が対象の配下ならルートから cwd までの各フォルダ"""
    dirs = [target_real]
    if position != POSITION_INSIDE:
        return dirs
    rel = os.path.relpath(cwd_real, target_real)
    if rel in (".", ""):
        return dirs
    current = target_real
    for part in rel.split(os.sep):
        if part in ("", ".", ".."):
            break
        current = os.path.join(current, part)
        dirs.append(current)
    return dirs


# ---- 対象の設定の検出（読むだけ）----


def _is_dir(path):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return baseline.kind_of_stat(st) == baseline.ITEM_DIR


def _item_record(expected, actual, path, rel):
    item = {"name": expected, "actual": actual, "path": rel, "kind": None, "case_differs": actual != expected, "unreadable": False}
    try:
        st = baseline.lstat(path, rel)
    except baseline.ScanStop:
        item["unreadable"] = True
        return item
    if st is None:
        item["unreadable"] = True
        return item
    item["kind"] = baseline.kind_of_stat(st)
    if item["kind"] == baseline.ITEM_DIR:
        try:
            names = baseline.listdir(path, rel)
        except baseline.ScanStop:
            item["unreadable"] = True
            return item
        item["empty"] = not names
        item["entries"] = len(names)
        item["subdirs"] = any(_is_dir(os.path.join(path, name)) for name in names)
    elif item["kind"] == baseline.ITEM_FILE:
        item["empty"] = st.st_size == 0
        item["size"] = int(st.st_size)
    return item


def _settings_base(rel):
    return {
        "path": rel,
        "status": "ok",
        "env_count": 0,
        "env_keys": [],
        "dangerous_env_keys": [],
        "disable_all_hooks": False,
        "hooks": False,
        "permissions": False,
        "keys": [],
    }


def settings_record(base_real, path, rel):
    """1 つの settings の検出の記録。status は ok・link・not_file・too_large・unreadable・invalid_json・not_object・invalid_env"""
    record = _settings_base(rel)
    try:
        st = baseline.lstat(path, rel)
    except baseline.ScanStop:
        st = None
    if st is None:
        record["status"] = "unreadable"
        return record
    kind = baseline.kind_of_stat(st)
    if kind == baseline.ITEM_LINK:
        record["status"] = "link"
        return record
    if kind != baseline.ITEM_FILE:
        record["status"] = "not_file"
        return record
    try:
        data = safe_io.read_bytes(path, base=base_real, max_bytes=SETTINGS_MAX_BYTES)
    except safe_io.SafeIOError as exc:
        record["status"] = "too_large" if exc.kind == "too_large" else "unreadable"
        return record
    try:
        obj = jsonio.loads(data)
    except jsonio.JsonError:
        record["status"] = "invalid_json"
        return record
    if not isinstance(obj, dict):
        record["status"] = "not_object"
        return record
    record["keys"] = sorted(display_key(key) for key in obj)[:MAX_LISTED]
    record["disable_all_hooks"] = bool(obj.get("disableAllHooks"))
    record["hooks"] = bool(obj.get("hooks"))
    record["permissions"] = "permissions" in obj
    env = obj.get("env")
    if env is None:
        return record
    if not isinstance(env, dict):
        record["status"] = "invalid_env"
        return record
    names = sorted(env)
    record["env_count"] = len(names)
    record["env_keys"] = [display_key(name) for name in names][:MAX_LISTED]
    record["dangerous_env_keys"] = sorted(set(display_key(name) for name in names if envpolicy.is_dangerous_override(name)))
    return record


def inspect_settings(base_real, claude_dir, claude_rel):
    """.claude/ の直下の settings.json・settings.local.json（大文字小文字を区別しない）"""
    try:
        names = baseline.listdir(claude_dir, claude_rel)
    except baseline.ScanStop:
        record = _settings_base(claude_rel + "/settings.json")
        record["status"] = "unreadable"
        return [record]
    wanted = set(name.lower() for name in SETTINGS_NAMES)
    found = []
    for actual in names:
        if actual.lower() in wanted:
            found.append(settings_record(base_real, os.path.join(claude_dir, actual), claude_rel + "/" + actual))
    return found


def scan_dirs(base_real, dirs):
    """dirs の各フォルダの設定の項目と settings。(items, settings, problems)。
    problems の env は、危険な環境変数の上書きの有無を確かめられなくなる問題か（フォルダの一覧・.claude/ が読めない）"""
    items = []
    settings = []
    problems = []
    for dir_path in dirs:
        rel_dir = baseline.relative(base_real, dir_path)
        try:
            found = baseline.find_items(dir_path, rel_dir)
        except baseline.ScanStop as stop:
            problems.append({"path": rel_dir or ".", "reason": stop.reason, "env": True})
            continue
        for expected, actual, path, rel in found:
            item = _item_record(expected, actual, path, rel)
            items.append(item)
            if item["unreadable"]:
                problems.append({"path": rel, "reason": "unreadable", "env": expected == ".claude"})
            if expected != ".claude":
                continue
            if item["kind"] == baseline.ITEM_DIR and not item["unreadable"]:
                settings.extend(inspect_settings(base_real, path, rel))
            elif item["kind"] == baseline.ITEM_LINK:
                record = _settings_base(rel + "/settings.json")
                record["status"] = "link_parent"
                settings.append(record)
    return items, settings, problems


def find_venvs(cwd_real, target_real):
    """作業領域（cwd）と対象のルートの .venv（記録した venv は作業フォルダにあるので、ここにあるものは記録が無い）"""
    found = []
    seen = []
    for where, base in (("cwd", cwd_real), ("target", target_real)):
        path = os.path.join(base, ".venv")
        if any(safe_io.same_path(path, other) for other in seen):
            continue
        seen.append(path)
        try:
            st = os.lstat(path)
        except OSError:
            continue
        found.append({"where": where, "path": _slash(path), "kind": baseline.kind_of_stat(st)})
    return found


def scan(target_real, cwd_real, position):
    """開始前の検査の事実（読むだけ）"""
    dirs = chain_dirs(target_real, cwd_real, position)
    items, settings, problems = scan_dirs(target_real, dirs)
    ok_settings = [record for record in settings if record["status"] == "ok"]
    facts = {
        "position": position,
        "scanned": [baseline.relative(target_real, path) or "." for path in dirs],
        "items": items,
        "settings": settings,
        "problems": problems,
        "config_found": any(item["name"] in STOP_NAMES for item in items),
        "claude_md": any(item["name"] == "CLAUDE.md" for item in items),
        "env_override_keys": sorted(set(key for record in ok_settings for key in record["dangerous_env_keys"])),
        "unverifiable_settings": [record["path"] for record in settings if record["status"] != "ok"],
        "disable_all_hooks": any(record["disable_all_hooks"] for record in ok_settings),
        "hooks": any(record["hooks"] for record in ok_settings),
        "venvs": find_venvs(cwd_real, target_real),
        "cwd_side": None,
    }
    facts["env_override"] = bool(facts["env_override_keys"] or facts["unverifiable_settings"] or any(problem["env"] for problem in problems))
    if position == POSITION_ANCESTOR:
        side_items, side_settings, side_problems = scan_dirs(cwd_real, [cwd_real])
        facts["cwd_side"] = {"items": side_items, "settings": side_settings, "problems": side_problems}
    return facts


# ---- 顧客の承諾の開始の条件（5.3。確認済みの scope が顧客のときだけ）----


def consent_codes(consent, status, today, areas=KNOWN_AREAS):
    """顧客の承諾の記録（consent.json）の開始の条件を満たさないコード（6.2 の 7〜11 の順。空なら合格）。
    条件の正本は scope/consent.py の gate_codes（承諾の担当）で、ここは診断の各フェーズ（areas）について確かめて合わせるだけ。
    登録簿と一致しない・登録の無い記録は使わない（CONSENT_MISSING。INV-49）"""
    doc = consent if status == registry.FILE_OK and isinstance(consent, dict) else None
    codes = []
    for area in areas or KNOWN_AREAS:
        codes.extend(scope_consent.gate_codes(ASSET_CUSTOMER, doc, today, area))
    return sort_run_codes(code for code in codes if code in CONSENT_CODES)


# ---- D19 の判定（純粋関数）----


def evaluate(attended, position, asset=None, scope_confirmed=False, config_found=False, claude_md=False,
             env_override=False, baseline_status=None, consent_codes=(), remote_status=None, provisional=False, cowork=False):
    """D19（spec 5.5 の表）と 6.2 の順の判定。attended は mode の値（形の外は判別できないとして扱う）。
    asset は self・company・customer・unknown（出所不明）か None（対話の初回で未定）。
    baseline_status は baseline.compare の status（cwd が対象の配下のときだけ意味を持つ）。
    remote_status は確認済みの範囲に記録したリモートと今の対象のリモートの比較（match・changed・unknown か None）。
    非対話で changed・unknown なら、範囲を確認済みとして扱わない（SCOPE_UNCONFIRMED。F-2 の「範囲の差分があれば停止」）。
    provisional は確認中（attended が undetermined のときだけ効く）: 「質問を出してよい側」として関門を評価する（12 の 3.2.2 の 3）。
    cowork は Cowork の実行: 非対話は登録した範囲を確認済みとして扱わない（K1。LD-126 の (2)）"""
    if attended not in mode.VALUES:
        attended = mode.UNDETERMINED
    provisional = provisional is True and attended == mode.UNDETERMINED
    interactive = attended == mode.INTERACTIVE or provisional
    cowork_rebind = bool(cowork) and not interactive and bool(scope_confirmed)
    if cowork_rebind:
        scope_confirmed = False
    inside = position == POSITION_INSIDE
    remote_differs = scope_confirmed and remote_status in (REMOTE_CHANGED, REMOTE_UNKNOWN)
    hits = []
    if inside and env_override:
        hits.append("TARGET_ENV_OVERRIDE")
    if not interactive and (not scope_confirmed or remote_differs):
        hits.append("SCOPE_UNCONFIRMED")
    if asset == ASSET_UNKNOWN:
        hits.append("ASSET_CLASS_UNKNOWN")
    if inside:
        if asset == ASSET_CUSTOMER:
            if not interactive or config_found:
                hits.append("CWD_IN_TARGET")
        elif asset in (ASSET_SELF, ASSET_COMPANY):
            if not interactive:
                if baseline_status in (baseline.CHANGED, baseline.UNCOMPUTABLE):
                    hits.append("TARGET_CONFIG_CHANGED")
                elif baseline_status != baseline.MATCH:
                    hits.append("CWD_IN_TARGET")
        elif not interactive:
            hits.append("CWD_IN_TARGET")
    if asset == ASSET_CUSTOMER:
        hits.extend(code for code in consent_codes if code in CONSENT_CODES)
    codes = sort_run_codes(hits)
    start = not codes
    warnings = []
    if inside and interactive:
        warnings.append("cwd_in_target")
    if inside and claude_md:
        warnings.append("claude_md_present")
    if start and inside and interactive and asset == ASSET_CUSTOMER:
        warnings.append("customer_cwd_in_target")
    if position == POSITION_ANCESTOR:
        warnings.append("cwd_is_ancestor")
    if remote_differs:
        warnings.append("remote_changed" if remote_status == REMOTE_CHANGED else "remote_unknown")
    needs_confirmation = start and inside and interactive and (asset in (None, ASSET_SELF, ASSET_COMPANY) or claude_md)
    dynamic_reasons = []
    if not start:
        phases = {"static": PHASE_STOP, "query": PHASE_STOP, "dynamic": PHASE_STOP}
    else:
        phases = {
            "static": PHASE_RUN,
            "query": PHASE_RUN if interactive else PHASE_PREAPPROVED,
            "dynamic": PHASE_RUN if interactive else PHASE_NOT_RUN,
        }
        if asset == ASSET_CUSTOMER:
            phases["dynamic"] = PHASE_NOT_RUN
            dynamic_reasons.append("CUSTOMER_DYNAMIC_UNSUPPORTED")
        if not interactive:
            dynamic_reasons.append(mode.CODES[attended])
    return {
        "start": start,
        "stop_code": codes[0] if codes else None,
        "codes": codes,
        "phases": phases,
        "dynamic_reasons": dynamic_reasons,
        "needs_confirmation": needs_confirmation,
        "warnings": warnings,
        "asset": asset,
        "asset_pending": interactive and asset is None,
        "attended": attended,
        "provisional": provisional,
        "cowork_rebind": cowork_rebind,
        "position": position,
    }


# ---- 表示の材料 ----


def _settings_notes(settings, prefix):
    own = [record for record in settings if record["path"].startswith(prefix + "/")]
    notes = []
    if any(record["hooks"] for record in own):
        notes.append("フック")
    if any(record["disable_all_hooks"] for record in own):
        notes.append("disableAllHooks")
    count = sum(record["env_count"] for record in own)
    if count:
        notes.append("env %d 件" % count)
    danger = sorted(set(key for record in own for key in record["dangerous_env_keys"]))
    if danger:
        notes.append("危険な env: " + _names_text(danger))
    if any(record["status"] != "ok" for record in own):
        notes.append("読めない設定あり")
    return notes


def items_summary(items, settings):
    """検出した設定の 1 行の要約（例「.claude/（フック・env 2 件）・CLAUDE.md」。無ければ「なし」）"""
    parts = []
    for item in items:
        label = item["path"] + ("/" if item["kind"] == baseline.ITEM_DIR else "")
        notes = []
        if item["kind"] == baseline.ITEM_LINK:
            notes.append("リンク")
        if item.get("empty"):
            notes.append("空")
        if item.get("case_differs"):
            notes.append("名前の大文字小文字が違う")
        if item.get("unreadable"):
            notes.append("読めない")
        if item["name"] == ".claude":
            notes.extend(_settings_notes(settings, item["path"]))
        parts.append(label + ("（" + "・".join(notes) + "）" if notes else ""))
    return "・".join(parts) if parts else "なし"


def baseline_text(compare_result, current=None, interactive=True):
    if compare_result is None:
        return None
    status = compare_result["status"]
    if status == baseline.UNRECORDED:
        # 承認で記録する旨は、承認がある対話のときだけ添える（F-3 の 5 行目）
        return "未記録（承認すると記録する。非対話は基準と一致するときだけ続行）" if interactive else "未記録"
    if status == baseline.MATCH:
        return "一致"
    if status == baseline.CHANGED:
        if compare_result["changed"]:
            return "変更あり（" + _names_text(compare_result["changed"]) + "）"
        return "変更あり（変わったパスを特定できません）"
    reason = current.get("reason") if isinstance(current, dict) else None
    return "計算できない（" + baseline.reason_label(reason) + "）"


# scope の計画本文（B14）が launch_line の後ろに「（基準: …）」を足す基準の状態（それ以外の状態は launch_line に書く）
LABELED_BASELINE = (baseline.UNRECORDED, baseline.MATCH, baseline.CHANGED)


def plan_line(facts, decision, compare_result, current, first):
    """計画本文の 5 行目（起動位置と対象の Claude 設定）。初回と基準の変化があるときだけ強調する（emphasize）。
    text は基準の比較までを含む 1 行。launch_line は基準の状態（baseline_status）を除いた 1 行で、scope の計画本文が状態を足す。
    顧客の資産では基準を使わないので baseline_status は null"""
    position = facts["position"]
    texts = ["起動位置は" + POSITION_LABELS[position], "対象の設定: " + items_summary(facts["items"], facts["settings"])]
    side = facts.get("cwd_side")
    if position == POSITION_ANCESTOR and side:
        texts.append("起動位置の設定: " + items_summary(side["items"], side["settings"]))
    status = None
    launch = list(texts)
    if position == POSITION_INSIDE:
        if decision["asset"] == ASSET_CUSTOMER:
            texts.append("基準: 顧客の資産では使わない")
            launch.append("基準: 顧客の資産では使わない")
        else:
            shown = dict(compare_result or {"status": baseline.UNRECORDED, "changed": []})
            if isinstance(current, dict) and current.get("status") != baseline.STATUS_OK:
                # 今の設定のハッシュを計算できなければ、記録の有無によらず「計算できない」と示す（承認しても記録できない）
                shown["status"] = baseline.UNCOMPUTABLE
            status = shown["status"]
            # 確認中は、結び付いた承認で基準を記録するので対話の文（12 の 3.2.2 の 3）
            interactive = decision.get("attended") == mode.INTERACTIVE or decision.get("provisional") is True
            texts.append("基準: " + baseline_text(shown, current, interactive))
            if status not in LABELED_BASELINE:
                launch.append("基準: " + baseline_text(shown, current, interactive))
    changed = status == baseline.CHANGED
    head = "起動位置と対象の Claude 設定: "
    return {
        "text": head + "。".join(texts),
        "emphasize": bool(first or changed),
        "launch_line": head + "。".join(launch),
        "baseline_status": status if status in LABELED_BASELINE else None,
    }


def window_confirmed(state, sid):
    """確認中の条件の「窓が開いた」: state.hook が confirmed で、その実行の有効な窓の印（find_window_by_run が見つけた sid）が
    state の session_id と同じ"""
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    return hook.get("status") == "confirmed" and sid is not None and sid == state.get("session_id")


def surface_profiles():
    """面の表（読めない・形が違えば None。確認中を許さない側）"""
    try:
        return surface.load_profiles()
    except BBError:
        return None


def is_cowork(state, deps=None):
    """Cowork の実行か（B03 の面の判定の記録の面が cowork か、基点が work。deps を渡すと、起動した python の venv の場所から求めた
    基点の種類〔core/paths.base_kind〕が work でも work。B03 を飛ばした実行の備え）。scope の is_cowork と同じ規則（preflight は
    scope を scope.consent のほかに読まないので写しを持ち、tests/test_scope_provisional.py と test_scope_cowork.py が一致を確かめる）"""
    record = state.get("surface") if isinstance(state, dict) else None
    if isinstance(record, dict) and not schema.validate(record, schema.SURFACE_RECORD):
        name, base = record["name"], record["base"]
    else:
        name, base = "unknown", "home"
    if deps is not None and paths.base_kind(deps) == "work":
        base = "work"
    return name == "cowork" or base == "work"


def hook_key(state, disable_all_hooks=False):
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    if hook.get("status") == "confirmed":
        return HOOK_CONFIRMED
    if hook.get("detail") == "executed" or disable_all_hooks:
        return HOOK_MAYBE_DISABLED
    return HOOK_NOT_CONFIRMED


def _fill(template, values):
    parts = _MARKER.split(template)
    markers = len(parts) - 1
    out = [parts[0]]
    for index in range(markers):
        out.append(values[index] if index < len(values) else "")
        out.append(parts[index + 1])
    return "".join(out)


def b2_material(hook, permission_mode, version_display):
    """検査の状態（B2）の材料と、固定文 FT-B2 を差し込んで組み立てた 1 行"""
    status = fixedtext.get("FT-B2.status")
    line = _fill(status, [HOOK_LABELS[hook], permission_mode or UNKNOWN_MODE_LABEL, version_display])
    if hook != HOOK_CONFIRMED:
        line += fixedtext.get("FT-B2.hook")
    if permission_mode in RESIDUAL_MODES:
        line += fixedtext.get("FT-B2.mode")
    return {
        "hook": hook,
        "hook_label": HOOK_LABELS[hook],
        "permission_mode": permission_mode,
        "client_version": version_display,
        "add_hook_text": hook != HOOK_CONFIRMED,
        "add_mode_text": permission_mode in RESIDUAL_MODES,
        "line": line,
    }


def _canary_permission_mode(deps, run_id):
    """窓が開いていない（フック未確認）ときの、canary の記録の permission_mode"""
    for sid in window.list_sessions(deps):
        path = paths.canary_path(deps, sid)
        try:
            record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=65536, missing_ok=True)
        except (jsonio.JsonError, safe_io.SafeIOError):
            continue
        if not isinstance(record, dict) or schema.validate(record, schema.CANARY):
            continue
        if record["run_id"] == run_id and record["session_id"] == sid and schema.matches(schema.PERMISSION_MODE, record.get("permission_mode")):
            return record["permission_mode"]
    return None


def permission_mode_of(deps, run_id, win):
    if isinstance(win, dict):
        value = win.get("capability", {}).get("permission_mode")
        if schema.matches(schema.PERMISSION_MODE, value):
            return value
    return _canary_permission_mode(deps, run_id)


def entry_of(win):
    """next の命令に使う ENTRY（窓の印の綴り。窓が無ければ scripts の実体パスから作る。使えない文字があれば None）"""
    entry = win.get("entry") if isinstance(win, dict) else None
    if not isinstance(entry, str) or not entry:
        entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def start_hint(run_mode, target_real, cwd_scope_missing=False):
    """CWD_IN_TARGET・TARGET_CONFIG_CHANGED・TARGET_ENV_OVERRIDE の next に足す起動手順（対象の実際の絶対パス入り。6.3）。
    retest も audit と同じく target= で対象を渡す（LD-82。作業領域から引数なしで起動すると、作業領域の Git のルートが対象になる）。
    cwd から決めた対象に範囲が無い retest（cwd_scope_missing）は、そのパス（作業領域のことがある）を target= に入れず、
    置き場所の文にする（LD-91 の (2)）"""
    target = safe_io.to_slash(target_real)
    if run_mode == "retest" and cwd_scope_missing:
        return "起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、%s を実行する" % retest_hint.RETEST_TARGET_COMMAND
    if run_mode == "retest":
        return '起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、/bug-bounty:retest target="%s" を実行する' % target
    return '起動手順: 対象の外のフォルダ（作業領域）で claude を起動し、/bug-bounty:audit target="%s" を実行する' % target


def _cwd_scope_missing_of(state):
    """retest で target=・指摘 ID・report= が無く、cwd から決めた対象に範囲が無かった実行か（B04 が 3 要素を出した。LD-91）。
    B04 が state.json の args に残した印を読む（scope.args は読まない。共有の名前は core/retest_hint.py）"""
    return retest_hint.scope_missing_run(state)


# ---- 実行の状態・venv・登録簿・scope ----


def _flags(state):
    """B04 が正規化した引数（state.json の args）から、判定に使う指定を取り出す"""
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    areas = args.get("areas")
    if not (isinstance(areas, list) and areas and all(area in KNOWN_AREAS for area in areas)):
        areas = None
    return {
        # 非対話の指定は値が真偽でなくても指定があれば非対話に倒す（安全側）
        "non_interactive": bool(args.get("non_interactive")),
        "scope_only": args.get("scope_only") is True,
        "report_only": args.get("report_only") is True,
        "areas": list(areas) if areas else None,
    }


def _require_mode(state):
    if state.get("mode") not in MODES:
        raise BBError("この実行の種類（%s）では開始前の検査を使いません" % state.get("mode"), exit_code=2)


def _target_of(state):
    target = state.get("target_realpath")
    if not isinstance(target, str) or not target:
        raise BBError("対象が決まっていません。先に args validate で対象を確かめてください", exit_code=2)
    real = safe_io.realpath(target)
    if not safe_io.is_dir_nofollow(real):
        raise BBError("対象のフォルダが見つかりません: " + safe_io.to_slash(real), exit_code=13)
    return real


def check_venv(deps, run_id, target_real):
    """記録した venv の python の実体と元の python（base_executable・base_prefix）が対象の配下でないこと（SC-16・3.2 の B05）"""
    try:
        record = safe_io.read_json(paths.venv_json_path(deps, run_id), base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("venv.json を読めません", exit_code=13)
    if schema.validate(record, schema.VENV) or record.get("run_id") != run_id:
        raise BBError("venv.json の形が違います", exit_code=13)
    for name in ("python_realpath", "base_executable", "base_prefix"):
        value = record.get(name)
        if value and safe_io.is_within(safe_io.realpath(value), target_real):
            raise BBError(
                "記録した venv の python（%s）が対象の配下にあります。対象の外の python で起動し直してください: %s" % (name, safe_io.to_slash(value)),
                exit_code=13,
            )
    return {"checked": ["python_realpath", "base_executable", "base_prefix"], "ok": True}


def _cwd():
    """os.getcwd() の絶対パス。リンクの検査に使うので実体パスにしない（LD-71。実体パスは呼び手が求める）"""
    try:
        return os.path.abspath(os.getcwd())
    except OSError:
        raise BBError("作業ディレクトリを確かめられません", exit_code=13)


def decide_root(deps, key, cwd, target_real, boundary=None):
    """保存先の決定（4.2 の 1〜7。除外の確認は cwd 側のリポジトリで git_ro を使う）。cwd は実体パスにする前の作業ディレクトリ。
    リンクの検査は cwd と、採れるなら PWD の経路で行い、場所そのものは実体パスで決める（paths.storage_cwd。LD-71）。
    registry.resolve_location が登録簿の固定を読み、固定した保存先が条件を外れていれば今の決定で固定し直す（LD-40。files と chains を
    消し、範囲の確認からやり直す。元の場所は消さない）。{"decision", "entry", "relocated", "previous", "git_refusal"} を返す
    （git_refusal は、除外の確認で git_ro が確かめの結果として git を呼ばなかったときの {"kind", "detail"}。無ければ None。LD-99 の (9)）。
    状態をどこにも置けない・作業ディレクトリの経路を確かめられなければ終了コード 13"""
    refusals = []

    def check_excluded(root):
        detail = git_ro.exclusion_detail(root, deps)
        if detail["state"] == paths.UNKNOWN and detail.get("reason") in GIT_REFUSAL_KINDS:
            refusals[:] = [{"kind": detail["reason"], "detail": detail.get("detail")}]
        return detail["state"]

    try:
        chosen = paths.storage_cwd(deps, cwd, boundary)
    except OSError:
        raise BBError("作業ディレクトリの経路を確かめられません", exit_code=13)
    # ホーム側の基点が対象の配下にある組み合わせ（kind が None）は、呼び手が先に終了コード 13 で止めている（run_envelope）
    result = registry.resolve_location(deps, key, chosen, target_real, check_excluded=check_excluded, boundary=boundary)
    if result["decision"]["kind"] is None:
        raise BBError("ホーム側の基点が対象の配下にあるため、状態を置ける場所がありません（対象の外のホームで実行してください）", exit_code=13)
    result["git_refusal"] = refusals[0] if refusals else None
    return result


def _confirmed(value):
    return isinstance(value, dict) and schema.is_run_id(value.get("run_id")) and jsonio.is_time(value.get("at"))


def scope_info(deps, entry, relocated=False):
    """登録簿と一致する scope.json の要約（一致しない・登録が無い scope は使わない。INV-49）。
    固定した保存先が条件を外れたときは範囲の確認からやり直す（LD-40）ので読まない"""
    info = {
        "status": "no_entry", "confirmed": False, "asset_class": None, "config_baseline": None, "areas_default": None,
        "intel_preapproval": False, "remote": None,
    }
    if entry is None:
        return info
    if relocated:
        info["status"] = "relocated"
        return info
    obj, status = registry.read_registered(deps, entry["target_key"], entry["target_dir"], SCOPE_FILE)
    info["status"] = status
    if status != registry.FILE_OK:
        return info
    if not isinstance(obj, dict) or obj.get("schema") != SCOPE_SCHEMA:
        info["status"] = "invalid"
        return info
    asset = obj.get("asset_class")
    info["asset_class"] = asset if asset in ASSET_CLASSES else ASSET_UNKNOWN
    info["confirmed"] = _confirmed(obj.get("confirmed"))
    target = obj.get("target") if isinstance(obj.get("target"), dict) else {}
    remote = target.get("remote")
    info["remote"] = remote if isinstance(remote, str) and remote else None
    info["config_baseline"] = obj.get("config_baseline") if isinstance(obj.get("config_baseline"), dict) else None
    areas = obj.get("areas_default")
    if isinstance(areas, list) and areas and all(area in KNOWN_AREAS for area in areas):
        info["areas_default"] = list(areas)
    info["intel_preapproval"] = isinstance(obj.get("intel_preapproval"), dict)
    return info


def consent_info(deps, entry, scope, flags, today):
    """確認済みの scope が顧客のときの承諾の開始の条件（scope-only・report-only は承諾の登録・報告書の再生成なので確かめない）"""
    if scope["asset_class"] != ASSET_CUSTOMER or not scope["confirmed"] or entry is None:
        return {"applied": False, "status": None, "codes": []}
    if flags["scope_only"] or flags["report_only"]:
        return {"applied": False, "status": "skipped", "codes": []}
    obj, status = registry.read_registered(deps, entry["target_key"], entry["target_dir"], CONSENT_FILE)
    areas = flags["areas"] or scope["areas_default"] or list(KNOWN_AREAS)
    return {"applied": True, "status": status, "codes": consent_codes(obj, status, today, areas)}


def read_remote(deps, target_real):
    """今の対象の remote.origin.url（scope の記録と同じ読み方: tree の git_ro の remote_url〔userinfo を除く〕・前後の空白を除く・
    2,048 字まで）。{"value": 値か None, "read": 読めたか, "reason": 符号か None}。git_ro が git を呼ばなかったときは "detail" に
    その理由の細目（GitResult.detail。LD-99 の (9)）も入れる。
    対象がリポジトリの中に無ければ git を呼ばずに「リモートなし」。git が無い・失敗した・safe.directory で止められたときは読めない"""
    try:
        root, why = paths.find_repo_root(target_real)
    except OSError:
        root, why = None, "unreadable"
    if root is None and why == "no_repo":
        return {"value": None, "read": True, "reason": "no_repo"}
    try:
        result = git_ro.run("remote_url", cwd=target_real, deps=deps)
    except (ValueError, BBError):
        return {"value": None, "read": False, "reason": "exec_error"}
    if not result.ok:
        return {"value": None, "read": False, "reason": result.kind, "detail": result.detail}
    if result.code != 0:
        return {"value": None, "read": True, "reason": "no_remote"}
    value = result.out.strip()[:REMOTE_MAX]
    # LD-106 の (11): 制御文字を含む値は読めないとして扱い、表示にも記録にも出さない（git_ro も値を返さないが、B05 でも確かめる）
    if git_ro.has_control_characters(value):
        return {"value": None, "read": False, "reason": git_ro.CONTROL_CHARACTERS}
    return {"value": value or None, "read": True, "reason": None}


def compare_remote(recorded, current):
    """記録したリモート（scope の target.remote。値か None）と今のリモート（read_remote）を比べる"""
    if not current["read"]:
        status = REMOTE_UNKNOWN
    elif (recorded or None) == current["value"]:
        status = REMOTE_MATCH
    else:
        status = REMOTE_CHANGED
    compared = {"recorded": recorded or None, "current": current["value"], "status": status, "reason": current["reason"]}
    if current.get("detail"):
        compared["detail"] = current["detail"]
    return compared


def remote_check_of(scope, current):
    """登録簿と一致する scope があるときだけ、記録したリモートと今の値を比べる（無ければ None）"""
    if scope["status"] != registry.FILE_OK:
        return None
    return compare_remote(scope["remote"], current)


def judge(facts, attended_value, scope, consent, current, remote=None, provisional=False, cowork=False):
    """事実・モード・scope・承諾・リモートの比較から、今の判定と区分ごとの判定を作る（provisional は確認中、cowork は Cowork の
    実行。evaluate に渡す）"""
    position = facts["position"]
    compare_result = baseline.compare(scope["config_baseline"], current) if position == POSITION_INSIDE else None
    common = {
        "attended": attended_value,
        "position": position,
        "scope_confirmed": scope["confirmed"],
        "config_found": facts["config_found"],
        "claude_md": facts["claude_md"],
        "env_override": facts["env_override"],
        "baseline_status": compare_result["status"] if compare_result else None,
        "remote_status": remote["status"] if remote else None,
        "provisional": provisional,
        "cowork": cowork,
    }
    known = scope["asset_class"] if scope["status"] == registry.FILE_OK else None
    decision = evaluate(asset=known, consent_codes=consent["codes"], **common)
    first = not scope["confirmed"]
    decision["plan_line"] = plan_line(facts, decision, compare_result, current, first)
    by_asset = {}
    for asset in ASSET_CLASSES:
        codes = consent["codes"] if (asset == ASSET_CUSTOMER and known == ASSET_CUSTOMER) else ()
        item = evaluate(asset=asset, consent_codes=codes, **common)
        item["plan_line"] = plan_line(facts, item, compare_result, current, first)
        by_asset[asset] = item
    return compare_result, decision, by_asset


# ---- preflight.json ----

RECORD = schema.Obj(
    required={
        "schema": schema.Const(SCHEMA),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "cmd": schema.Str(enum=(CMD_RUN, CMD_DOWNGRADE)),
        "computed_at": schema.Time(),
        "run_mode": schema.Str(enum=MODES),
        "target_realpath": schema.PATH_STR,
        "target_key": schema.Str(pattern=schema.TARGET_KEY),
        "cwd": schema.PATH_STR,
        "position": schema.Str(enum=POSITIONS),
        "storage": schema.Obj(extra=True),
        "flags": schema.Obj(extra=True),
        "attended": schema.Obj(extra=True),
        "facts": schema.Obj(
            required={
                "position": schema.Str(enum=POSITIONS),
                "scanned": schema.Arr(schema.Str(min_len=1, max_len=4096)),
                "config_found": schema.Bool(),
                "claude_md": schema.Bool(),
                "env_override": schema.Bool(),
                "env_override_keys": schema.Arr(schema.Str(max_len=256)),
                "unverifiable_settings": schema.Arr(schema.Str(max_len=4096)),
                "disable_all_hooks": schema.Bool(),
                "hooks": schema.Bool(),
                "items": schema.Arr(schema.Obj(extra=True)),
                "settings": schema.Arr(schema.Obj(extra=True)),
                "problems": schema.Arr(schema.Obj(extra=True)),
                "venvs": schema.Arr(schema.Obj(extra=True)),
                "cwd_side": schema.Nullable(schema.Obj(extra=True)),
            }
        ),
        "baseline": schema.Nullable(schema.Obj(extra=True)),
        "scope": schema.Obj(extra=True),
        "consent": schema.Obj(extra=True),
        "decision": schema.Obj(extra=True),
        "by_asset": schema.Obj(extra=True),
        "client_version": schema.Str(min_len=1, max_len=64),
        "client": schema.Obj(extra=True),
        "launch_line": schema.Str(min_len=1, max_len=8192),
        "baseline_status": schema.Nullable(schema.Str(enum=LABELED_BASELINE)),
        "cwd_in_target": schema.Bool(),
        "b2": schema.Obj(extra=True),
        "venv_check": schema.Obj(extra=True),
        "report_notes": schema.Arr(schema.Str(enum=("FT-K1", "FT-K2"))),
        "remote_read": schema.Obj(
            required={
                "value": schema.Nullable(schema.Str(min_len=1, max_len=REMOTE_MAX)),
                "read": schema.Bool(),
                "reason": schema.Nullable(schema.Str(max_len=64)),
            },
            # LD-99 の (9): git_ro が git を呼ばなかった理由の細目（git_ro.DETAILS の 1 つか None）
            optional={"detail": schema.Nullable(schema.Str(enum=git_ro.DETAILS))},
        ),
        "remote": schema.Nullable(
            schema.Obj(
                required={
                    "recorded": schema.Nullable(schema.Str(min_len=1, max_len=REMOTE_MAX)),
                    "current": schema.Nullable(schema.Str(min_len=1, max_len=REMOTE_MAX)),
                    "status": schema.Str(enum=REMOTE_STATUSES),
                    "reason": schema.Nullable(schema.Str(max_len=64)),
                },
                optional={"detail": schema.Str(enum=git_ro.DETAILS)},
            )
        ),
    }
)


def report_notes(decision, compare_result):
    """報告書の冒頭の固定注記の材料（FT-K1: cwd が対象の配下で実行した。FT-K2: 非対話で基準と一致して続行した）"""
    notes = []
    if decision["position"] == POSITION_INSIDE:
        notes.append("FT-K1")
        matched = compare_result is not None and compare_result["status"] == baseline.MATCH
        interactive = decision["attended"] == mode.INTERACTIVE or decision.get("provisional") is True
        if decision["start"] and not interactive and matched:
            notes.append("FT-K2")
    return notes


def record_path(deps, run_id):
    """作業フォルダの tmp/preflight.json（スクリプト専用の領域。scope の計画本文と承認の記録が読む）"""
    return os.path.join(paths.tmp_dir(deps, run_id), RECORD_NAME)


def load_record(deps, run_id):
    """preflight.json（無ければ None。形が違えば検査不能の終了コード 12）"""
    try:
        record = safe_io.read_json(record_path(deps, run_id), base=paths.work_dir(deps, run_id), max_bytes=RECORD_MAX_READ, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("開始前の検査の記録（preflight.json）を読めません", exit_code=12)
    if record is None:
        return None
    if schema.validate(record, RECORD) or record.get("run_id") != run_id:
        raise BBError("開始前の検査の記録（preflight.json）の形が違います", exit_code=12)
    return record


def _scope_summary(scope):
    return {
        "status": scope["status"],
        "confirmed": scope["confirmed"],
        "asset_class": scope["asset_class"],
        "baseline_recorded": baseline.valid_recorded(scope["config_baseline"]),
        "intel_preapproval": scope["intel_preapproval"],
    }


def _baseline_part(current, compare_result):
    if current is None:
        return None
    part = dict(current)
    part["compare"] = compare_result
    return part


def _save_record(deps, run_id, record):
    errors = schema.validate(record, RECORD)
    if errors:
        raise BBError("開始前の検査の記録の形が違います: " + errors[0], exit_code=1)
    roots = paths.roots(deps)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    safe_io.write_json(record_path(deps, run_id), record, roots)


def _save_attended(deps, run_id, state, attended, extra=None):
    state["attended"] = attended
    for name, value in (extra or {}).items():
        state[name] = value
    window.save_state(deps, run_id, state)


# ---- 封筒 ----


def _storage_lines(storage):
    line = "保存先: " + storage["data_root"]
    label = ROOT_REASON_LABELS.get(storage["reason"])
    if label:
        line += "（" + label + "）"
    lines = [line]
    if storage.get("target_dir"):
        lines.append("対象のフォルダ: " + storage["target_dir"])
    for warning in storage.get("warnings") or []:
        if warning.get("code") == "fixed_invalid":
            lines.append(
                "登録簿に固定した保存先（%s）が条件を外れたため使わず、今の保存先で登録し直しました（元の場所のファイルは消していません）。"
                "範囲の確認からやり直します" % warning.get("previous")
            )
    return lines


REMOTE_REASON_LABELS = {
    git_ro.GIT_MISSING: "git が見つからない",
    git_ro.UNSAFE_REPOSITORY: "safe.directory で止められた",
    git_ro.UNSAFE_GIT_PATH: "対象の中の git は使わない",
    git_ro.TIMEOUT: "時間切れ",
    # LD-96 の (3): git_ro が .git の値を確かめて git を呼ばなかった
    git_ro.NETWORK_PATH: "git の値がネットワークの場所を指すので git を呼んでいない",
    git_ro.METADATA_LINK: "git が読む経路にリンクがあるので git を呼んでいない",
    # LD-97 の (2)
    git_ro.BARE_REPOSITORY: "git の探索の経路に bare の形のフォルダがあるので git を呼んでいない",
    # LD-106 の (11)（値は出さない）
    git_ro.CONTROL_CHARACTERS: "リモートの URL に制御文字（改行・エスケープなど）がある",
}
# LD-106 の (11): リモートの URL に制御文字があって読めないとして扱ったときの B05 の行（値は出さない）
REMOTE_CONTROL_LINE = "対象のリモートの URL に制御文字（改行・エスケープなど）があるため、読めないものとして扱います（値は表示も記録もしません）"

# LD-99 の (9): git_ro が METADATA_LINK で git を呼ばなかった理由の細目（GitResult.detail）ごとの文
GIT_DETAIL_LABELS = {
    git_ro.DETAIL_LINK: "git が読む経路にリンクがあるので git を呼んでいない",
    git_ro.DETAIL_UNREADABLE: "git が読む経路を読めない・一覧できないので git を呼んでいない",
    git_ro.DETAIL_LIMIT: "git のフォルダが件数か大きさの上限を超えたので git を呼んでいない",
    git_ro.DETAIL_INCLUDE: "git の設定に include（include.path・includeIf の path）があるので git を呼んでいない",
    git_ro.DETAIL_ALTERNATES: "objects/info/alternates に行があるので git を呼んでいない",
    git_ro.DETAIL_NONCANONICAL: ".git のファイルか commondir の値が正規の形でないので git を呼んでいない",
    git_ro.DETAIL_NOT_ACCEPTED: "最初に見つかった .git が有効な git のフォルダの形（HEAD・objects・refs）でないので git を呼んでいない",
    git_ro.DETAIL_GIT_VERSION: "git の版が 2.38 より古いか読めないので git を呼んでいない",
    git_ro.DETAIL_CONFIG: "git の設定を git が読めないので git を呼んでいない",
    git_ro.DETAIL_SCRATCH: "git の設定を確かめる作業用のフォルダを用意できないので git を呼んでいない",
    # LD-102 の (1)(2)
    git_ro.DETAIL_WORKTREE: "git の設定の core.worktree が確かめた作業ツリーの根と違う所を指すので git を呼んでいない",
    git_ro.DETAIL_PATH_SETTING: "git の設定に core.excludesFile か core.attributesFile があるので git を呼んでいない",
    # LD-106 の (1)(3)(4)(5)
    git_ro.DETAIL_CONFIG_KEY: "git の設定に、名前の形が普通でない鍵（小節の中の制御文字など）があるので git を呼んでいない",
    git_ro.DETAIL_PARTIAL_CLONE: "git の設定が部分 clone（extensions.partialClone・remote の promisor か partialCloneFilter）なので git を呼んでいない",
    git_ro.DETAIL_REMOTE_FILES: ".git の remotes か branches のフォルダに項目があるので git を呼んでいない",
    git_ro.DETAIL_REFSTORAGE: "git の設定の extensions.refStorage が files でない（reftable など）ので git を呼んでいない",
    git_ro.DETAIL_CEILING: "作業ツリーの根の親の綴り（区切りの文字 ; や : ・制御文字など）のため、git が上のフォルダを探さない天井"
                           "（GIT_CEILING_DIRECTORIES）を付けられないので git を呼んでいない",
    # LD-109 の (6)(9)
    git_ro.DETAIL_NAME_UNREPRESENTABLE: "git のフォルダの中に、UTF-8 で表せない名前（不正なバイト・対にならないサロゲート）のリンクか"
                                        "フォルダがあるので git を呼んでいない",
    git_ro.DETAIL_SPECIAL_FILE: "git のフォルダの中に、フォルダとふつうのファイルのほかの種類（FIFO・ソケット・装置）があるので git を呼んでいない",
    # LD-109 の (12)
    git_ro.DETAIL_SPARSE_INDEX: "git の索引が sparse の形（sparse index）なので git を呼んでいない（git は索引を読む段で tree のオブジェクトを"
                                ".git に書くため）",
    git_ro.DETAIL_SPLIT_INDEX: "git の索引が分割の形（split index）なので git を呼んでいない（git は索引を読む段で共有の索引の更新時刻を"
                               "書き換えるため）",
    git_ro.DETAIL_INDEX_UNREADABLE: "git の索引（index）の頭か拡張の並びが読めない形なので git を呼んでいない",
}
# git_ro が確かめの結果として git を呼ばなかった種類（B05 の表示に理由を出す）
GIT_REFUSAL_KINDS = (git_ro.NETWORK_PATH, git_ro.METADATA_LINK, git_ro.BARE_REPOSITORY)
# 理由ごとの次の手段（無ければ足さない）
_COPY_HINT = "clone し直した写しで診断できます"
GIT_REFUSAL_HINTS = {
    git_ro.DETAIL_INCLUDE: _COPY_HINT,
    git_ro.DETAIL_ALTERNATES: _COPY_HINT,
    git_ro.DETAIL_NONCANONICAL: _COPY_HINT,
    git_ro.DETAIL_NOT_ACCEPTED: _COPY_HINT,
    git_ro.DETAIL_CONFIG: _COPY_HINT,
    git_ro.DETAIL_WORKTREE: _COPY_HINT,
    git_ro.DETAIL_PATH_SETTING: _COPY_HINT,
    git_ro.DETAIL_GIT_VERSION: "git 2.38 以降を PATH に置いてください",
    # LD-106 の (1)(3)(4)(5)
    git_ro.DETAIL_CONFIG_KEY: _COPY_HINT,
    git_ro.DETAIL_PARTIAL_CLONE: "--filter を付けずに clone し直した写しで診断できます",
    git_ro.DETAIL_REMOTE_FILES: _COPY_HINT,
    git_ro.DETAIL_REFSTORAGE: "--ref-format=files を付けて clone し直した写しで診断できます",
    git_ro.DETAIL_CEILING: "名前に ; ・ : ・制御文字を含まないフォルダへ clone し直した写しで診断できます",
    # LD-109 の (6)(9)
    git_ro.DETAIL_NAME_UNREPRESENTABLE: _COPY_HINT,
    git_ro.DETAIL_SPECIAL_FILE: _COPY_HINT,
    # LD-109 の (12)
    git_ro.DETAIL_SPARSE_INDEX: _COPY_HINT,
    git_ro.DETAIL_SPLIT_INDEX: _COPY_HINT,
    git_ro.DETAIL_INDEX_UNREADABLE: _COPY_HINT,
}


def git_refusal_label(kind, detail=None):
    """git_ro の結果の種類（と細目）の表示の文（無ければ None）"""
    if kind == git_ro.METADATA_LINK and detail in GIT_DETAIL_LABELS:
        return GIT_DETAIL_LABELS[detail]
    return REMOTE_REASON_LABELS.get(kind)


def git_refusal_line(subject, kind, detail=None, hint=True):
    """git_ro が確かめの結果として git を呼ばなかったときの 1 行（LD-99 の (9)。ほかの種類は None）。hint は次の手段を足すか"""
    if kind not in GIT_REFUSAL_KINDS:
        return None
    line = "%sで git を呼んでいません（%s）" % (subject, git_refusal_label(kind, detail))
    if not hint:
        return line
    tail = GIT_REFUSAL_HINTS.get(detail) if kind == git_ro.METADATA_LINK else (_COPY_HINT if kind == git_ro.NETWORK_PATH else None)
    return line + ("。" + tail if tail else "")


def git_refusal_lines(current_remote, storage):
    """B05 の表示に足す、git を呼ばなかった理由の行（対象のリモートの読み取りと、保存先の除外の確認）。リモートの URL に
    制御文字があって読めないとして扱ったときも、その旨の行を足す（LD-106 の (11)。値は出さない）"""
    lines = []
    if current_remote and not current_remote.get("read"):
        if current_remote.get("reason") == git_ro.CONTROL_CHARACTERS:
            lines.append(REMOTE_CONTROL_LINE)
        line = git_refusal_line("対象", current_remote.get("reason"), current_remote.get("detail"))
        if line:
            lines.append(line)
    refusal = (storage or {}).get("git_refusal")
    if isinstance(refusal, dict) and storage.get("reason") == "exclusion_unknown":
        line = git_refusal_line("保存先の決定（作業ディレクトリのリポジトリ）", refusal.get("kind"), refusal.get("detail"), hint=False)
        if line:
            lines.append(line)
    return lines


def remote_line(remote, interactive):
    """リモートの差分の 1 行（違う・読めないときだけ。値は userinfo を除いた URL）。対話は②で確かめ、非対話は範囲を確認済みとして扱わない"""
    if not remote or remote["status"] not in (REMOTE_CHANGED, REMOTE_UNKNOWN):
        return None
    tail = "計画の承認（②）で確かめます" if interactive else "範囲を確認済みとして扱いません"
    if remote["status"] == REMOTE_CHANGED:
        return "対象のリモートが範囲の記録と違います（記録: %s / 今: %s）。同じ場所に別のリポジトリが置かれた可能性があるため、%s" % (
            remote["recorded"] or NO_REMOTE_LABEL,
            remote["current"] or NO_REMOTE_LABEL,
            tail,
        )
    reason = git_refusal_label(remote["reason"], remote.get("detail")) or "git の失敗"
    return "対象のリモートを読めないため（%s）、範囲の記録と同じ対象か確かめられません。%s" % (reason, tail)


def _detail_lines(codes, facts, compare_result, remote=None):
    lines = []
    line = remote_line(remote, False) if "SCOPE_UNCONFIRMED" in codes else None
    if line:
        lines.append(line)
    if "TARGET_ENV_OVERRIDE" in codes:
        if facts["env_override_keys"]:
            lines.append("対象の設定が上書きしている危険な環境変数（キー名だけ。値は出しません）: " + _names_text(facts["env_override_keys"], 20))
        env_problems = [problem["path"] for problem in facts["problems"] if problem.get("env")]
        if facts["unverifiable_settings"] or env_problems:
            names = list(facts["unverifiable_settings"]) + env_problems
            lines.append("読めない設定があり、危険な環境変数の上書きが無いことを確かめられません: " + _names_text(_unique(names)))
    if "TARGET_CONFIG_CHANGED" in codes and compare_result is not None:
        if compare_result["status"] == baseline.CHANGED and compare_result["changed"]:
            lines.append("基準から変わったパス（名前だけ。内容は出しません）: " + _names_text(compare_result["changed"], 20))
        elif compare_result["status"] == baseline.CHANGED:
            lines.append("基準から変わったパスを特定できません（どれかのファイルの内容が変わりました）")
        else:
            lines.append("基準と比べられません（対象の設定のハッシュを計算できない）")
    return lines


COWORK_REBIND_LINE = (
    "Cowork では、登録した範囲を使うたびに、その実行の ①（資産区分）と ②（承認）の確認への回答が要ります。"
    "非対話では登録した範囲を確認済みとして扱いません"
)


def _notice_lines(decision, facts, attended, hint=None, remote=None):
    lines = []
    # 確認中は、② の承認でリモートの差分を確かめる側（対話と同じ文）
    line = remote_line(remote, True) if mode.is_interactive(attended) or mode.is_provisional(attended) else None
    if line:
        lines.append(line)
    for venv in facts["venvs"]:
        lines.append("記録の無い .venv があります（使いません）: " + venv["path"])
    if decision["start"] and "customer_cwd_in_target" in decision["warnings"]:
        lines.append("警告: 顧客の資産を対象の中で起動しています。対象の設定（.claude/・.mcp.json・.claude-plugin/）は見つかりませんでした")
    if decision["start"] and decision["needs_confirmation"]:
        lines.append("対象の中で起動しています。対象の設定は診断側で動くことがあります。計画の承認（②）で続行を確かめます")
    if decision["start"] and decision["position"] == POSITION_INSIDE and facts["items"] and hint:
        # 対象の設定が見つかったときは、対象の外での起動を強く勧める（SC-1）
        lines.append("対象の設定が見つかったため、対象の外での起動を強く勧めます。" + hint)
    if not mode.is_interactive(attended):
        lines.append(mode.label(attended))
    return lines


def _stop_envelope(cmd, run_id, run_mode, target_real, decision, facts, compare_result, display_head, data, entry, remote=None,
                   cwd_scope_missing=False):
    book = reasons.book()
    code = decision["codes"][0]
    others = decision["codes"][1:]
    hint = start_hint(run_mode, target_real, cwd_scope_missing)
    if run_mode == "retest" and cwd_scope_missing:
        # B04 の 3 要素の次の手段を、止める封筒の次の手段にも載せる（LD-91 の (1)。途中の封筒の display は届かないことがある）。
        # 文として足すので、前の文が「。」で終わっていなければ「。」を挟む（理由コードの次の手段の逐語は変えない）
        stop = book.stop(code, others=others)
        parts = [retest_hint.carried_next(target_real)] + ([hint] if code in START_HINT_CODES else [])
        stop["next"] = retest_hint.join_sentences(stop["next"], parts)
    else:
        stop = book.stop(code, others=others, next_extra=hint if code in START_HINT_CODES else None)
    display = list(display_head) + _detail_lines(decision["codes"], facts, compare_result, remote) + reasons.display_lines(stop)
    if code not in START_HINT_CODES and any(other in START_HINT_CODES for other in others):
        display.append(hint)
    next_ = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    return output.envelope(cmd, run_id, 10, stop=stop, display=display, next_=next_, data=data)


def _data(record, record_file, decision):
    facts = record["facts"]
    compare_result = record["baseline"]["compare"] if record["baseline"] else None
    return {
        "decision": "continue" if decision["start"] else "stop",
        "record": safe_io.to_slash(record_file),
        "target_realpath": record["target_realpath"],
        "target_key": record["target_key"],
        "cwd": record["cwd"],
        "position": record["position"],
        "data_root": record["storage"]["data_root"],
        "data_root_kind": record["storage"]["kind"],
        "data_root_reason": record["storage"]["reason"],
        "target_dir": record["storage"].get("target_dir"),
        "attended": mode.window_view(record["attended"]),
        "attended_code": record["attended"].get("code"),
        # 確認中（最初の質問を 1 回だけ出せる。12 の 3.2.2）
        "attended_provisional": mode.is_provisional(record["attended"]),
        "asset": decision["asset"],
        "asset_pending": decision["asset_pending"],
        "codes": decision["codes"],
        "phases": decision["phases"],
        "dynamic_reasons": decision["dynamic_reasons"],
        "needs_confirmation": decision["needs_confirmation"],
        "warnings": decision["warnings"],
        "findings": {
            "items": [item["path"] for item in facts["items"]],
            "config_found": facts["config_found"],
            "claude_md": facts["claude_md"],
            "env_override_keys": facts["env_override_keys"],
            "unverifiable_settings": facts["unverifiable_settings"],
            "disable_all_hooks": facts["disable_all_hooks"],
            "hooks": facts["hooks"],
            "venvs": [venv["path"] for venv in facts["venvs"]],
        },
        "baseline": {"status": compare_result["status"], "changed": compare_result["changed"]} if compare_result else None,
        "client_version": record["client_version"],
        "b2": record["b2"],
        "plan_line": decision["plan_line"],
        "report_notes": record["report_notes"],
        "remote": record["remote"],
    }


def run_envelope(run_id, deps=None, cwd=None, boundary=None):
    """B05 の本体。cwd と boundary は試験だけが渡す（本番は os.getcwd()・境なし）。cwd は実体パスにする前の作業ディレクトリとして扱う
    （LD-71。保存先のリンクの検査はこの経路と PWD で行い、起動位置などの判定は実体パスで行う）"""
    cmd = CMD_RUN
    deps = deps_mod.ensure(deps)
    state = window.load_state(deps, run_id)
    _require_mode(state)
    target_real = _target_of(state)
    if paths.home_in_target(deps, target_real):
        raise BBError("ホーム側の基点が対象の配下にあるため、状態を置ける場所がありません（対象の外のホームで実行してください）", exit_code=13)
    venv_check = check_venv(deps, run_id, target_real)
    key = paths.target_key(target_real)
    flags = _flags(state)
    previous = None
    try:
        previous = load_record(deps, run_id)
    except BBError:
        previous = None
    if previous is not None and previous["target_realpath"] == safe_io.to_slash(target_real):
        # 窓の途中で cwd が変わっても、最初に調べた起動位置と保存先を使う（INV-48）
        cwd_given = previous["cwd"]
    else:
        previous = None
        cwd_given = os.path.abspath(cwd) if cwd is not None else _cwd()
    cwd_real = safe_io.realpath(cwd_given)
    position = cwd_position(cwd_real, target_real)
    win_sid, win, _win_status = window.find_window_by_run(deps, run_id)
    # 確認中を許すか（面の判定・窓・面の表。12 の 3.2.2 の 1）。CLI と面が unknown・cli は今の判定のまま
    provisional = mode.provisional_allowed(state.get("surface"), window_confirmed(state, win_sid), surface_profiles())
    attended = mode.decide(deps.env, flags["non_interactive"], state.get("attended"), provisional=provisional)
    attended["at"] = _now(deps)
    attended["by"] = cmd
    if previous is not None and previous["storage"].get("data_root") and previous["storage"].get("kind") in ("repo", "home"):
        # 同じ実行の 2 回目は、最初の決定（登録簿の固定し直しを含む）をそのまま使う
        root = dict(previous["storage"])
        entry = registry.load(deps, key)
    else:
        resolved = decide_root(deps, key, cwd_given, target_real, boundary)
        decision_root = resolved["decision"]
        entry = resolved["entry"]
        root = {
            "data_root": safe_io.to_slash(decision_root["data_root"]),
            "kind": decision_root["kind"],
            "reason": decision_root["reason"],
            "notice": bool(decision_root["notice"]),
            "repo_root": _slash(decision_root.get("repo_root")),
            "warnings": list(decision_root.get("warnings") or []),
            "fixed_used": bool(decision_root.get("fixed_used")),
            "relocated": bool(resolved["relocated"]),
            "previous": resolved["previous"],
            "git_refusal": resolved.get("git_refusal"),
        }
    # 登録があれば、その対象フォルダ（固定し直したときは新しい場所）を使う
    root["target_dir"] = entry["target_dir"] if entry else None
    relocated = bool(root.get("relocated")) or any(warning.get("code") == "fixed_invalid" for warning in root.get("warnings") or [])
    facts = scan(target_real, cwd_real, position)
    current = baseline.compute(target_real, chain_dirs(target_real, cwd_real, position)) if position == POSITION_INSIDE else None
    if current is not None:
        current["computed_at"] = _now(deps)
    scope = scope_info(deps, entry, relocated)
    consent = consent_info(deps, entry, scope, flags, _today(deps))
    # 今のリモートは毎回読み（B13 が読み直さずに使う）、登録簿と一致する scope があるときだけ記録と比べる
    current_remote = read_remote(deps, target_real)
    remote = remote_check_of(scope, current_remote)
    compare_result, decision, by_asset = judge(
        facts, attended["value"], scope, consent, current, remote, mode.is_provisional(attended), is_cowork(state, deps)
    )
    version = client_version.resolve(deps, avoid=[target_real])
    b2 = b2_material(hook_key(state, position == POSITION_INSIDE and facts["disable_all_hooks"]), permission_mode_of(deps, run_id, win), version["display"])
    record = {
        "schema": SCHEMA,
        "run_id": run_id,
        "cmd": cmd,
        "computed_at": _now(deps),
        "run_mode": state["mode"],
        "target_realpath": safe_io.to_slash(target_real),
        "target_key": key,
        "cwd": safe_io.to_slash(cwd_real),
        "position": position,
        "storage": root,
        "flags": flags,
        "attended": attended,
        "facts": facts,
        "baseline": _baseline_part(current, compare_result),
        "scope": _scope_summary(scope),
        "consent": consent,
        "decision": decision,
        "by_asset": by_asset,
        "client_version": version["display"],
        "client": version,
        "launch_line": decision["plan_line"]["launch_line"],
        "baseline_status": decision["plan_line"]["baseline_status"],
        "cwd_in_target": position == POSITION_INSIDE,
        "b2": b2,
        "venv_check": venv_check,
        "report_notes": report_notes(decision, compare_result),
        "remote": remote,
        "remote_read": current_remote,
    }
    _save_record(deps, run_id, record)
    extra = {"data_root": root["data_root"], "data_root_kind": root["kind"]}
    if not state.get("target_key"):
        extra["target_key"] = key
    _save_attended(deps, run_id, state, attended, extra)
    window.update_window(deps, run_id, data_root=root["data_root"], target_realpath=target_real, attended=mode.window_view(attended))
    data = _data(record, record_path(deps, run_id), decision)
    # LD-99 の (9): git を呼ばなかった理由（include・alternates・正規の形でない値・.git の受け入れの不合格・git の版など）
    head = _storage_lines(root) + git_refusal_lines(current_remote, root) + [decision["plan_line"]["text"]]
    if decision["cowork_rebind"]:
        head.append(COWORK_REBIND_LINE)
    entry_text = entry_of(win)
    if not decision["start"]:
        return _stop_envelope(
            cmd, run_id, state["mode"], target_real, decision, facts, compare_result, head, data, entry_text, remote, _cwd_scope_missing_of(state)
        )
    display = head + _notice_lines(decision, facts, attended, start_hint(state["mode"], target_real, _cwd_scope_missing_of(state)), remote)
    codes = decision["dynamic_reasons"] if state["mode"] == "retest" else []
    if scope_consent.CUSTOMER_DYNAMIC_CODE in codes:
        # 顧客の資産の retest: 動的確認をしない理由を固定文と 3 要素で示す（AC-48・LD-76 の (1)。止めずに静的の再検査へ進む）
        display.extend(scope_consent.customer_dynamic_lines([code for code in codes if code != scope_consent.CUSTOMER_DYNAMIC_CODE]))
    next_ = [output.bash_next(entry_text, "tree snapshot --run " + run_id)] if entry_text else []
    return output.envelope(cmd, run_id, 0, reasons=codes, display=display, next_=next_, data=data)


def downgrade_envelope(run_id, deps=None):
    """B13 の本体: 以後を非対話として扱い、B05 の記録があれば非対話の関門を評価し直す（当たれば終了コード 10）"""
    cmd = CMD_DOWNGRADE
    deps = deps_mod.ensure(deps)
    state = window.load_state(deps, run_id)
    _require_mode(state)
    attended = mode.downgrade(state.get("attended"))
    attended["at"] = _now(deps)
    attended["by"] = cmd
    record = load_record(deps, run_id)
    decision = None
    if record is not None:
        target = state.get("target_realpath")
        if not target or record["target_realpath"] != safe_io.to_slash(safe_io.realpath(target)):
            raise BBError("開始前の検査の記録が今の対象と違います。preflight run をやり直してください", exit_code=12)
        target_real = safe_io.realpath(target)
        entry = registry.load(deps, record["target_key"])
        relocated = any(warning.get("code") == "fixed_invalid" for warning in record["storage"].get("warnings") or [])
        scope = scope_info(deps, entry, relocated)
        flags = _flags(state)
        consent = consent_info(deps, entry, scope, flags, _today(deps))
        # B05 が読んだ今の値と、読み直した scope の記録を比べる（git を呼び直さない）
        remote = remote_check_of(scope, record["remote_read"])
        current = record["baseline"]
        if current is not None:
            current = dict((name, value) for name, value in current.items() if name != "compare")
        compare_result, decision, by_asset = judge(
            record["facts"], attended["value"], scope, consent, current, remote, cowork=is_cowork(state, deps)
        )
        record.update(
            {
                "cmd": cmd,
                "computed_at": _now(deps),
                "flags": flags,
                "attended": attended,
                "baseline": _baseline_part(current, compare_result),
                "scope": _scope_summary(scope),
                "consent": consent,
                "decision": decision,
                "by_asset": by_asset,
                "report_notes": report_notes(decision, compare_result),
                "launch_line": decision["plan_line"]["launch_line"],
                "baseline_status": decision["plan_line"]["baseline_status"],
                "remote": remote,
            }
        )
        _save_record(deps, run_id, record)
    _save_attended(deps, run_id, state, attended)
    window.update_window(deps, run_id, attended=mode.window_view(attended))
    head = [mode.label(attended), "以後は非対話として扱います。質問（AskUserQuestion）・動的確認・承認が要る照会は行いません"]
    if decision is not None and decision["cowork_rebind"]:
        head.append(COWORK_REBIND_LINE)
    win = None
    sid, found, status = window.find_window_by_run(deps, run_id)
    if sid is not None:
        win = found
    entry_text = entry_of(win)
    if decision is None:
        data = {"attended": mode.window_view(attended), "attended_code": attended["code"], "decision": None, "reevaluated": False}
        return output.envelope(cmd, run_id, 0, reasons=[attended["code"]], display=head, data=data)
    data = _data(record, record_path(deps, run_id), decision)
    data["reevaluated"] = True
    if not decision["start"]:
        return _stop_envelope(
            cmd, run_id, record["run_mode"], target_real, decision, record["facts"], compare_result, head, data, entry_text, remote,
            _cwd_scope_missing_of(state),
        )
    return output.envelope(cmd, run_id, 0, reasons=[attended["code"]], display=head, data=data)


# ---- サブコマンドの入口（entry/dispatch の module_main が呼ぶ。argv は REST の語の並び）----


def _emit(build, cmd, run_id, deps):
    try:
        env = build(run_id, deps)
    except BBError as exc:
        env = output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    return output.emit(env)


def main(argv, deps=None):
    """B05 `preflight run --run <R>`。封筒を出して終了コードを返す"""
    argv = list(argv)
    if len(argv) != 4 or argv[0] != "preflight" or argv[1] != "run" or argv[2] != "--run" or not schema.is_run_id(argv[3]):
        raise BBError("使い方: preflight run --run <run_id>", exit_code=2)
    return _emit(run_envelope, CMD_RUN, argv[3], deps)


def downgrade_main(argv, deps=None):
    """B13 `mode downgrade --run <R>`。封筒を出して終了コードを返す"""
    argv = list(argv)
    if len(argv) != 4 or argv[0] != "mode" or argv[1] != "downgrade" or argv[2] != "--run" or not schema.is_run_id(argv[3]):
        raise BBError("使い方: mode downgrade --run <run_id>", exit_code=2)
    return _emit(downgrade_envelope, CMD_DOWNGRADE, argv[3], deps)
