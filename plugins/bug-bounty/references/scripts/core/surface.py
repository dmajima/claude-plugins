# 面の表と許可名の /2 の読み方・面の判定（12-desktop-cowork-design の 3.1・3.3.1・3.7・LD-112・LD-114・LD-119・LD-124。
# 欄の名前と意味の取り決めは 13-desktop-contracts）
# - 面の表 references/safety/surface-profiles.json: 欄ごとの事実の入れ物（value・status〔assumed・observed・decided〕と
#   observed か decided の参照）と、0.1.0 の不変条件（invariants）
# - 許可名の /2 references/safety/window-allowlist.json: command_tools（側・tool_input の鍵の一覧・入力の欄の名前）・file_tools・
#   check_form と、その場の有効な conditional（effective_conditional）
# - 面の判定（decide。決まらない・食い違う・表を読めないときは unknown）と、動的確認・顧客の資産の照会の可否
# - LD-129 の (2)(3): 端末のシェルの入口の値は cli と desktop-code の entrypoints（観測した値）だけを通し、ほかの値・値が無いときは
#   unknown（reason は entrypoint）。分かれた形（仮想マシンのシェル）は面の表の cowork の enabled が真のときだけ（0.1.0 は偽で、
#   reason は disabled）。この 2 つの unknown は対応の外の面で、B03 は SURFACE_UNSUPPORTED で実行を止める（UNSUPPORTED_REASONS）
# - 記録の名前・記録に入れる前の値の形の確かめ（入口の値・版）・OS の種類・プラグインのルートの綴りの SHA-256
# core のほかを import しない（hooks/guard.py から読むので軽く保つ）。ファイルを書かない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import re

from core import BBError, jsonio, paths, safe_io, schema

PROFILES_SCHEMA = "bb.surface-profiles/1"
ALLOWLIST_SCHEMA = "bb.window-allowlist/2"
SURFACES = ("cli", "desktop-code", "cowork")
UNKNOWN = "unknown"
# decide の unknown のうち、対応の外の面（LD-129 の (2)(3)。B03 は窓の無いまま進めず、SURFACE_UNSUPPORTED で実行を止める）。
# entrypoint: 端末のシェルの入口の値が cli と desktop-code の entrypoints に無い（値が無い・形に合わないときも）。
# disabled: 仮想マシンのシェル（分かれた形）で、面の表の cowork の enabled が偽
UNSUPPORTED_REASONS = ("entrypoint", "disabled")
STATUSES = ("assumed", "observed", "decided")
# 許可名の値は観測だけで決める（決定で足す道具の名前は無い）
TOOL_STATUSES = ("assumed", "observed")
DYNAMIC_VALUES = ("allowed", "none")
EGRESS_VALUES = ("unknown", "none", "relay")
# 0.1.0 の面の表に置いてよい egress_tls_relay の値（relay は、中継があるときに自身・自社の承認の問の文へ中継を出す扱い
# 〔12 の 3.7・LD-119 の (3)〕を実装するまで置かない。LD-128 の (5) の L-4・N-3。読み込みと lint の両方で拒む）
EGRESS_ALLOWED = ("none", "unknown")
HOOK_BASE_SOURCES = ("project_dir", "input_cwd")
MAX_BYTES = 1024 * 1024

# 読み直しの間隔・判定の記録の行の期限・写しを読む上限（12 の 3.4.4 の 7・3.5 の 2。面の表には置かない定数）
READ_RETRY_INTERVAL_MS = 200
HOOK_LINE_TTL_S = 60
HOOK_COPY_MAX_BYTES = 16 * 1024 * 1024

# 記録の名前（13-desktop-contracts の 4.1。パスの関数は core/paths.py が作る）
ANCHOR_NAME = "split.json"
SPLIT_WINDOW_NAME = "split-window.json"
CANARY_SEEN_DIR = "canary-seen"
CANARY_FAIL_NAME = "canary.fail"
HOOKRUN_DIR = "hookrun"
# 封印の後の錨の置き場（sealed-ended/split/{sid}.json。13-desktop-contracts の 8 章の (1)）
SEALED_SPLIT_DIR = "split"
CANARY_FAIL_MARKS = schema.CANARY_FAIL_MARKS

# 12 の N2: 実行されるものを変える鍵は、シェルの道具の input_keys に足さない（lint と読み込みの両方で止める）
FORBIDDEN_INPUT_KEYS = ("env", "environment", "cwd", "workdir", "working_directory", "shell", "stdin", "input", "prefix",
                        "dangerouslyDisableSandbox", "sandbox")

_ENTRY_LIST = schema.Arr(schema.Str(pattern=schema.ENTRYPOINT), max_items=32)
OBSERVED_SPEC = schema.Obj(
    required={
        "ref": schema.Str(min_len=1, max_len=512),
        "client_version": schema.Str(pattern=schema.CLIENT_VERSION),
        "date": schema.Date(),
    }
)
DECIDED_SPEC = schema.Obj(required={"ref": schema.Str(min_len=1, max_len=256)})
FACT_SPEC = schema.Obj(
    required={"value": schema.Any(), "status": schema.Str(enum=STATUSES)},
    optional={"observed": OBSERVED_SPEC, "decided": DECIDED_SPEC, "note": schema.Str(min_len=1, max_len=512)},
)
# 面の表の欄 → 値の形
VALUE_SPECS = {
    # cowork だけの欄。分かれた形（B01 の --base work・仮想マシンのシェルの段）を使うか（LD-129 の (3)。0.1.0 は偽〔lint の
    # 規則〕。真にした表は 0.2.0 のための試験だけが使う）。bb.sh は表の文字の形で読むので、cowork の最初の欄・値の最初の鍵に置く
    # （surface_lint.check_profiles と BASH_ENABLED_RE）
    "enabled": schema.Bool(),
    "entrypoints": _ENTRY_LIST,
    "unattended_entrypoints": _ENTRY_LIST,
    "base": schema.Str(enum=schema.BASE_KINDS),
    "provisional": schema.Bool(),
    "dynamic": schema.Str(enum=DYNAMIC_VALUES),
    "topology": schema.Str(enum=schema.TOPOLOGIES),
    "hook_base_sources": schema.Arr(schema.Str(enum=HOOK_BASE_SOURCES), min_items=1, max_items=len(HOOK_BASE_SOURCES)),
    "file_view": schema.Str(enum=schema.SIDES),
    "vm_plugin_root_pattern": schema.Nullable(schema.Str(min_len=1, max_len=1024)),
    "vm_os": schema.Str(enum=schema.OS_FAMILIES),
    "egress_tls_relay": schema.Str(enum=EGRESS_VALUES),
    "skew_tolerance_s": schema.Int(minimum=0, maximum=60),
    "read_retry_ms": schema.Int(minimum=0, maximum=10000),
}
_COMMON = ("entrypoints", "base", "provisional", "dynamic", "topology")
_SPLIT = ("hook_base_sources", "file_view", "vm_plugin_root_pattern", "vm_os", "egress_tls_relay", "skew_tolerance_s", "read_retry_ms")
# 面ごとの欄（ちょうどこの欄を持つ。cowork だけが分かれた形の欄と enabled を持つ）
SURFACE_FIELDS = {
    "cli": _COMMON,
    "desktop-code": _COMMON + ("unattended_entrypoints",),
    "cowork": ("enabled",) + _COMMON + ("unattended_entrypoints",) + _SPLIT,
}
# bb.sh（bash の段の B01）が面の表の文字から cowork の enabled を読む形（13-desktop-contracts の 1.2。bash の [[ =~ ]] と
# python の re.search で同じ意味。最初に当たった所を読み、当たらなければ偽として止める）。surface_lint が、この形で読んだ値が
# JSON として読んだ値と同じことを確かめる
BASH_ENABLED_RE = r'"cowork":[[:space:]]*[{][[:space:]]*"enabled":[[:space:]]*[{][[:space:]]*"value":[[:space:]]*(true|false)[[:space:]]*,'
PY_ENABLED_RE = re.compile(BASH_ENABLED_RE.replace("[[:space:]]", r"\s"))
UNSUPPORTED_SPECS = {
    "remote_env": schema.Str(pattern=r"[A-Z][A-Z0-9_]{0,63}"),
    "remote_value": schema.Str(min_len=1, max_len=64),
}
PROFILES_SPEC = schema.Obj(
    required={
        "schema": schema.Const(PROFILES_SCHEMA),
        "source": schema.Str(min_len=1, max_len=512),
        "note": schema.Arr(schema.Str(min_len=1, max_len=1024), max_items=32),
        "surfaces": schema.Obj(required=dict((name, schema.Obj(extra=True)) for name in SURFACES)),
        "unsupported": schema.Obj(required=dict((name, schema.Obj(extra=True)) for name in UNSUPPORTED_SPECS)),
    }
)

# ---- 許可名の /2 の形（今の欄の形は hooks/guard.py の ALLOWLIST と同じ。schema の値だけ /2）----
_TOOL_NAME = schema.Str(pattern=schema.TOOL_NAME)
_FORM = schema.Obj(required={"id": schema.Str(pattern=r"B[0-9]{2}"), "re": schema.Str(min_len=1, max_len=1024)})
_KEY = schema.Str(pattern=r"[A-Za-z_][A-Za-z0-9_]{0,63}")
COMMAND_TOOL_SPEC = schema.Obj(
    required={
        "side": schema.Str(enum=schema.SIDES),
        "status": schema.Str(enum=TOOL_STATUSES),
        "input_keys": schema.Arr(_KEY, min_items=1, max_items=16),
        "input": schema.Obj(required={"command": _KEY, "timeout": schema.Nullable(_KEY), "background": schema.Nullable(_KEY)}),
    },
    optional={"observed": OBSERVED_SPEC, "note": schema.Str(min_len=1, max_len=512)},
)
FILE_TOOL_SPEC = schema.Obj(
    required={
        "kind": schema.Str(enum=("read", "write")),
        "paths": schema.Arr(schema.Obj(required={"key": _KEY, "scope": schema.Str(enum=("head", "any", "write"))}), min_items=1, max_items=4),
        "status": schema.Str(enum=TOOL_STATUSES),
    },
    optional={"observed": OBSERVED_SPEC, "note": schema.Str(min_len=1, max_len=512)},
)
ALLOWLIST_SPEC = schema.Obj(
    required={
        "schema": schema.Const(ALLOWLIST_SCHEMA),
        "observed": schema.Obj(
            required={
                "client_version": schema.Str(min_len=1, max_len=64),
                "date": schema.Date(),
                "source": schema.Str(min_len=1, max_len=512),
            }
        ),
        "fast_path": schema.Arr(_TOOL_NAME, max_items=64),
        "progress_tools": schema.Arr(_TOOL_NAME, max_items=64),
        "conditional": schema.Map(_TOOL_NAME, schema.Str(enum=("bb_forms", "write_areas", "agents", "skills", "ask_fields")), max_items=16),
        "ask_denied_keys": schema.Arr(schema.Str(pattern=r"[a-z_]{1,64}"), min_items=1, max_items=16),
        # LD-95 の (3): AskUserQuestion の入力で許可する欄（直下・問・選択肢。観測で足りない欄が分かったら、観測から足す）
        "ask_input_keys": schema.Arr(schema.Str(pattern=r"[A-Za-z_]{1,64}"), min_items=1, max_items=16),
        "ask_question_keys": schema.Arr(schema.Str(pattern=r"[A-Za-z_]{1,64}"), min_items=1, max_items=16),
        "ask_option_keys": schema.Arr(schema.Str(pattern=r"[A-Za-z_]{1,64}"), min_items=1, max_items=16),
        "always_deny": schema.Arr(_TOOL_NAME, min_items=1, max_items=64),
        "skills": schema.Arr(schema.Str(pattern=r"bug-bounty:[a-z0-9-]{1,64}"), min_items=1, max_items=16),
        "agents": schema.Arr(schema.Str(pattern=r"bug-bounty:[a-z0-9-]{1,64}"), min_items=1, max_items=16),
        "agent_input_keys": schema.Arr(schema.Str(pattern=r"[a-z_]{1,64}"), min_items=1, max_items=16),
        "write_areas": schema.Obj(
            required={
                "inbox": schema.Const("direct"),
                "workspace": schema.Const("below"),
                "inbox_name_re": schema.Str(min_len=1, max_len=256),
            }
        ),
        "entry_relative": schema.Str(pattern=r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*", max_len=256),
        "bb_forms": schema.Arr(_FORM, min_items=1, max_items=64),
        "canary_form": _FORM,
        "close_form": _FORM,
        "probe_form_id": schema.Str(pattern=r"B[0-9]{2}"),
        "command_tools": schema.Map(_TOOL_NAME, COMMAND_TOOL_SPEC, max_items=8),
        "file_tools": schema.Map(_TOOL_NAME, FILE_TOOL_SPEC, max_items=8),
        "check_form": _FORM,
    }
)

_MSYS_DRIVE = re.compile(r"/([A-Za-z])(/.*)?", re.S)
_CYGDRIVE = re.compile(r"/cygdrive/([A-Za-z])(/.*)?", re.S)
_DRIVE = re.compile(r"([A-Za-z]):(/.*)?", re.S)
_SLASHES = re.compile(r"/{2,}")
_VERSION_LINE = re.compile(r"v?(" + schema.CLIENT_VERSION + r")(?:[ \t]*[(][ \t]*claude[ -]code[ \t]*[)])?", re.I)
_CACHE = {}


class SurfaceError(BBError):
    """面の表・許可名の /2 が読めない・形が違う・不変条件に合わない（内部エラー。終了コード 1）"""

    def __init__(self, message):
        BBError.__init__(self, message, exit_code=1)


# ---- 値の形の確かめ（記録の前と表示の前に使う）----


def clean_entrypoint(value):
    """入口の値（CLAUDE_CODE_ENTRYPOINT）が形に合えばその値、合わなければ None"""
    return value if schema.matches(schema.ENTRYPOINT, value) else None


def clean_version(value):
    """版の文字列が数字と点だけの形（例 2.1.330）ならその値、合わなければ None（12 の I-4）"""
    return value if schema.matches(schema.CLIENT_VERSION, value) else None


def version_from_output(text):
    """claude --version の出力の最初の行から版を取り出す（例「2.1.330 (Claude Code)」→「2.1.330」。合わなければ None）"""
    if not isinstance(text, str):
        return None
    lines = text.strip().splitlines()
    match = _VERSION_LINE.fullmatch(lines[0].strip()) if lines else None
    return match.group(1) if match else None


def os_family(text):
    """sys.platform の値（win32・cygwin・msys・darwin・linux）と uname -s の値（Linux・Darwin と、Windows の Git Bash・MSYS2・
    Cygwin の名前〔mingw・msys・cygwin で始まる〕）を windows・darwin・linux・other にそろえる"""
    if not isinstance(text, str):
        return "other"
    lower = text.strip().lower()
    if lower.startswith(("win32", "windows", "cygwin", "msys", "mingw")):
        return "windows"
    if lower.startswith("darwin"):
        return "darwin"
    if lower.startswith("linux"):
        return "linux"
    return "other"


def normalize_root(root):
    """プラグインのルートの綴りを字句で正規化する（\\ を /・MSYS と cygdrive の綴りをドライブ文字に・ドライブ文字を大文字・
    続く / を 1 つ・末尾の / を除く）。ファイルシステムを見ない"""
    if not isinstance(root, str) or root == "":
        raise ValueError("プラグインのルートの綴りがありません")
    text = root.replace("\\", "/")
    match = _CYGDRIVE.fullmatch(text) or _MSYS_DRIVE.fullmatch(text)
    if match:
        text = match.group(1) + ":" + (match.group(2) or "/")
    text = _SLASHES.sub("/", text)
    drive = _DRIVE.fullmatch(text)
    if drive:
        text = drive.group(1).upper() + ":" + (drive.group(2) or "/")
    if len(text) > 1 and text.endswith("/") and not (len(text) == 3 and text[1] == ":"):
        text = text.rstrip("/") or "/"
    return text


def plugin_root_sha256(root):
    """canary-seen の名前と、錨・canary.json の plugin_root_sha256（正規化した綴りの UTF-8 の SHA-256。3.1.5）"""
    return hashlib.sha256(normalize_root(root).encode("utf-8", "surrogatepass")).hexdigest()


# ---- 面の表 ----


def _fact_errors(where, fact, value_spec, statuses):
    errors = schema.validate(fact, FACT_SPEC, where)
    if errors:
        return errors
    errors = schema.validate(fact["value"], value_spec, where + ".value")
    status = fact["status"]
    if status not in statuses:
        errors.append(where + ".status: この欄では使えない印")
    if ("observed" in fact) != (status == "observed"):
        errors.append(where + ".observed: status が observed のときだけ書き、そのときは必須")
    if ("decided" in fact) != (status == "decided"):
        errors.append(where + ".decided: status が decided のときだけ書き、そのときは必須")
    return errors


def profile_errors(data):
    """面の表の形の誤りの一覧（空なら合格）。不変条件（invariants）は形が合ったときだけ確かめる"""
    errors = schema.validate(data, PROFILES_SPEC)
    if errors:
        return errors
    for name in SURFACES:
        profile = data["surfaces"][name]
        expected = SURFACE_FIELDS[name]
        for field in sorted(set(profile) - set(expected)):
            errors.append("$.surfaces.%s.%s: この面に無い欄" % (name, field))
        for field in expected:
            where = "$.surfaces.%s.%s" % (name, field)
            if field not in profile:
                errors.append(where + ": 必須の欄が無い")
                continue
            errors.extend(_fact_errors(where, profile[field], VALUE_SPECS[field], STATUSES))
    for field, spec in UNSUPPORTED_SPECS.items():
        errors.extend(_fact_errors("$.unsupported." + field, data["unsupported"][field], spec, STATUSES))
    if not errors:
        errors.extend(invariants(data))
    return errors


def invariants(data):
    """0.1.0 の不変条件（lint と読み込みの両方で確かめる。形が合った面の表に使う）"""
    surfaces = data["surfaces"]
    errors = []

    def value(name, field):
        return surfaces[name][field]["value"]

    if value("cli", "provisional") is not False:
        errors.append("cli の provisional は false（LD-113 の (1)。CLI の対話の判定を変えない）")
    if value("cowork", "base") != "work":
        errors.append("cowork の base は work（U13）")
    if value("cowork", "dynamic") != "none":
        errors.append("cowork の dynamic は none（U12。0.1.0 の Cowork では動的確認をしない）")
    if value("cowork", "egress_tls_relay") not in EGRESS_ALLOWED:
        errors.append("cowork の egress_tls_relay は none か unknown（relay は、中継があるときに自身・自社の承認の問の文へ中継を出す扱いを"
                      "実装するまで置かない。LD-128 の (5) の L-4）")
    for name in ("cli", "desktop-code"):
        if value(name, "base") != "home":
            errors.append("%s の base は home（LD-115 の (1)）" % name)
    seen = {}
    for name in SURFACES:
        entries = value(name, "entrypoints")
        unattended = value(name, "unattended_entrypoints") if "unattended_entrypoints" in surfaces[name] else []
        for item in entries:
            if item in seen:
                errors.append("入口の値 %s が %s と %s の両方の entrypoints にある（面を決められない）" % (item, seen[item], name))
            seen[item] = name
        if len(set(entries)) != len(entries) or len(set(unattended)) != len(unattended):
            errors.append("%s の入口の値の一覧に重複がある" % name)
        both = sorted(set(entries) & set(unattended))
        if both:
            errors.append("%s の入口の値 %s が entrypoints と unattended_entrypoints の両方にある（LD-113 の (3)）" % (name, "・".join(both)))
    sources = value("cowork", "hook_base_sources")
    if len(set(sources)) != len(sources):
        errors.append("cowork の hook_base_sources に重複がある")
    pattern = value("cowork", "vm_plugin_root_pattern")
    if pattern is not None:
        try:
            re.compile(pattern)
        except re.error:
            errors.append("cowork の vm_plugin_root_pattern を正規表現として読めない")
    return errors


class Profiles(object):
    """形と不変条件を確かめた面の表"""

    def __init__(self, data):
        self.data = data

    def fact(self, surface, field):
        """欄の入れ物（{value, status, ...}）。その面に無い欄は None"""
        profile = self.data["surfaces"].get(surface)
        return None if profile is None else profile.get(field)

    def value(self, surface, field, default=None):
        fact = self.fact(surface, field)
        return default if fact is None else fact["value"]

    def status(self, surface, field):
        fact = self.fact(surface, field)
        return None if fact is None else fact["status"]

    def entrypoints(self, surface):
        return tuple(self.value(surface, "entrypoints", ()))

    def unattended(self, surface):
        return tuple(self.value(surface, "unattended_entrypoints", ()))

    def host_entrypoints(self):
        """端末のシェルで通す入口の値（cli と desktop-code の entrypoints。LD-129 の (2)。bb.sh の BB_ENTRYPOINTS と同じ並び）"""
        return self.entrypoints("cli") + self.entrypoints("desktop-code")

    def split_enabled(self):
        """分かれた形（Cowork の --base work・仮想マシンのシェル）を使うか（cowork の enabled が真。LD-129 の (3)。0.1.0 は偽）"""
        return self.value("cowork", "enabled") is True

    def unsupported(self, field):
        return self.data["unsupported"][field]["value"]

    def facts(self):
        """(場所, 入れ物) の並び（面の表の全部の値。公開の関門の数えに使う）"""
        found = []
        for name in SURFACES:
            for field in SURFACE_FIELDS[name]:
                found.append(("surfaces.%s.%s" % (name, field), self.data["surfaces"][name][field]))
        for field in sorted(UNSUPPORTED_SPECS):
            found.append(("unsupported." + field, self.data["unsupported"][field]))
        return found

    def assumed(self):
        """status が assumed の値の場所の並び（LD-124 の (2)）"""
        return [where for where, fact in self.facts() if fact["status"] == "assumed"]

    def release_assumed(self):
        """公開の関門で数える assumed の値の場所（LD-124 の (2)・LD-129 の (6)）。cowork の enabled が偽なら、cowork の欄は対応の外の
        面の値なので数えない（enabled そのものは数える）"""
        skip = "surfaces.cowork."
        return [where for where in self.assumed()
                if self.split_enabled() or not where.startswith(skip) or where == skip + "enabled"]

    def observed_versions(self, surface):
        """その面の observed の値に記録した Claude Code の版の集合（12 の N9。B03 の表示の比べに使う）"""
        found = set()
        for field in SURFACE_FIELDS.get(surface, ()):
            fact = self.fact(surface, field)
            if fact is not None and fact["status"] == "observed":
                found.add(fact["observed"]["client_version"])
        return found


def parse_profiles(data):
    errors = profile_errors(data)
    if errors:
        raise SurfaceError("面の表の形が違います: " + errors[0])
    return Profiles(data)


def profiles_path():
    return os.path.join(paths.references_root(), "safety", "surface-profiles.json")


def _read(path):
    try:
        return safe_io.read_json(path, max_bytes=MAX_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise SurfaceError("ファイルを読めません: " + os.path.basename(path))


def load_profiles(path=None):
    """面の表を読む（処理の中で 1 回だけ）。読めない・形が違えば SurfaceError"""
    path = profiles_path() if path is None else path
    key = ("profiles", path)
    if key not in _CACHE:
        _CACHE[key] = parse_profiles(_read(path))
    return _CACHE[key]


# ---- 許可名の /2 ----


def allowlist_errors(data):
    """許可名の /2 の形と、command_tools・file_tools・check_form の規則の誤りの一覧（今の欄の規則は guard.Allowlist が確かめる）"""
    errors = schema.validate(data, ALLOWLIST_SPEC)
    if errors:
        return errors
    conditional = data["conditional"]
    others = set(data["fast_path"]) | set(data["progress_tools"]) | set(data["always_deny"])
    hosts = 0
    for name in sorted(data["command_tools"]):
        spec = data["command_tools"][name]
        where = "$.command_tools.%s" % name
        if ("observed" in spec) != (spec["status"] == "observed"):
            errors.append(where + ".observed: status が observed のときだけ書き、そのときは必須")
        keys = spec["input_keys"]
        if len(set(keys)) != len(keys):
            errors.append(where + ".input_keys: 重複がある")
        bad = sorted(set(keys) & set(FORBIDDEN_INPUT_KEYS))
        if bad:
            errors.append(where + ".input_keys: 実行されるものを変える鍵 %s は足さない（12 の N2）" % "・".join(bad))
        if spec["input"]["command"] not in keys:
            errors.append(where + ".input.command: input_keys に無い")
        if spec["input"]["timeout"] is not None and spec["input"]["timeout"] not in keys:
            errors.append(where + ".input.timeout: input_keys に無い")
        if name in others:
            errors.append(where + ": 高速許可・進捗・常に止める道具の名前と重なる")
        if spec["side"] == "host":
            hosts += 1
            if conditional.get(name) != "bb_forms":
                errors.append(where + ": side が host の名前は conditional に bb_forms で入れる（錨の無いセッションの表を今のままにする）")
        elif name in conditional:
            errors.append(where + ": side が vm の名前は conditional に入れない（錨のあるセッションだけで足す。12 の M2）")
    if hosts == 0:
        errors.append("$.command_tools: side が host の名前が無い")
    for name in sorted(data["file_tools"]):
        spec = data["file_tools"][name]
        where = "$.file_tools.%s" % name
        if ("observed" in spec) != (spec["status"] == "observed"):
            errors.append(where + ".observed: status が observed のときだけ書き、そのときは必須")
        keys = [item["key"] for item in spec["paths"]]
        if len(set(keys)) != len(keys):
            errors.append(where + ".paths: 鍵の重複がある")
        scopes = set(item["scope"] for item in spec["paths"])
        if spec["kind"] == "read":
            if name not in data["fast_path"]:
                errors.append(where + ": 読み取りの道具は fast_path にある名前")
            if "write" in scopes:
                errors.append(where + ".paths: 読み取りの道具の scope は head か any")
        else:
            if conditional.get(name) != "write_areas":
                errors.append(where + ": 書き込みの道具は conditional に write_areas で入れる")
            if scopes != {"write"}:
                errors.append(where + ".paths: 書き込みの道具の scope は write")
        if name in data["command_tools"]:
            errors.append(where + ": シェルの道具の名前と重なる")
    form = data["check_form"]
    ids = [item["id"] for item in data["bb_forms"]] + [data["canary_form"]["id"], data["close_form"]["id"]]
    if form["id"] != "B03":
        errors.append("$.check_form.id: B03 にする（canary check）")
    if form["id"] in ids:
        errors.append("$.check_form.id: 窓の許可形・canary・close の ID と重なる")
    try:
        re.compile(form["re"])
    except re.error:
        errors.append("$.check_form.re: 正規表現として読めない")
    return errors


class AllowTable(object):
    """許可名の /2 の command_tools・file_tools・check_form と、その場の有効な conditional（13-desktop-contracts の 2.2）"""

    def __init__(self, data):
        self.conditional = dict(data["conditional"])
        self.command_tools = dict((name, dict(spec)) for name, spec in data["command_tools"].items())
        self.file_tools = dict((name, dict(spec)) for name, spec in data["file_tools"].items())
        self.check_form = (data["check_form"]["id"], re.compile(data["check_form"]["re"]))

    def side_of(self, tool):
        spec = self.command_tools.get(tool)
        return None if spec is None else spec["side"]

    def names_on(self, side):
        return tuple(sorted(name for name, spec in self.command_tools.items() if spec["side"] == side))

    def effective_conditional(self, side):
        """conditional から command_tools のすべての名前を除き、side の側の名前を bb_forms で足した表（12 の M2）"""
        table = dict((name, rule) for name, rule in self.conditional.items() if name not in self.command_tools)
        for name in self.names_on(side):
            table[name] = "bb_forms"
        return table

    def input_keys(self, tool):
        spec = self.command_tools.get(tool)
        return frozenset() if spec is None else frozenset(spec["input_keys"])

    def input_field(self, tool, role):
        """シェルの道具の入力の欄の名前（role は command・timeout・background。無い道具・無い欄は None）"""
        spec = self.command_tools.get(tool)
        return None if spec is None else spec["input"].get(role)

    def file_paths(self, tool):
        """ファイルの道具のパスの欄（(鍵, scope) の並び。無い道具は空）"""
        spec = self.file_tools.get(tool)
        return () if spec is None else tuple((item["key"], item["scope"]) for item in spec["paths"])

    def tool_status(self):
        """(場所, status, 入れ物) の並び（公開の関門の数え）"""
        found = []
        for group, table in (("command_tools", self.command_tools), ("file_tools", self.file_tools)):
            for name in sorted(table):
                found.append(("%s.%s" % (group, name), table[name]["status"], table[name]))
        return found


def parse_allowlist(data):
    errors = allowlist_errors(data)
    if errors:
        raise SurfaceError("許可名の /2 の形が違います: " + errors[0])
    return AllowTable(data)


def allowlist_path():
    return os.path.join(paths.references_root(), "safety", "window-allowlist.json")


def load_allowlist(path=None):
    """許可名の /2 を読む（処理の中で 1 回だけ）。読めない・形が違えば SurfaceError"""
    path = allowlist_path() if path is None else path
    key = ("allowlist", path)
    if key not in _CACHE:
        _CACHE[key] = parse_allowlist(_read(path))
    return _CACHE[key]


# ---- 面の判定（12 の 3.1.2。13-desktop-contracts の 3 章）----


def _result(name, provisional, base, topology, side, entrypoint, reason):
    return {"name": name, "provisional": bool(provisional), "base": base, "topology": topology, "side": side,
            "entrypoint": entrypoint, "reason": reason}


def decide(profiles, table, record_ok, tool_name, entrypoint, base_kind, split_ok=None, seen=1):
    """B03 の面の判定。record_ok: canary の記録が今の照合を通った。tool_name・entrypoint: canary.json の tool_name・
    hook_entrypoint（tool_name が無い記録は今の版のフックが書いたもので、端末のシェルとして扱う）。base_kind: B01 の基点の種類。
    split_ok: 仮想マシンのシェルのとき、分かれた形の照合がすべて通ったか。seen: その実行の canary-seen の数。
    決まらない・食い違う・表を読めないときは unknown（確認中を許さない）。
    LD-129 の (2): 端末のシェルは、入口の値が cli か desktop-code の entrypoints にあるときだけ面を決め、ほかの値・値が無い
    （hook_entrypoint の無い古い形の記録を含む）・形に合わないときは unknown（reason は entrypoint）。
    LD-129 の (3): 仮想マシンのシェルは、cowork の enabled が偽なら unknown（reason は disabled。基点の種類と分かれた形の照合より前）"""
    entry = clean_entrypoint(entrypoint)
    base = base_kind if base_kind in schema.BASE_KINDS else "home"
    if profiles is None or table is None:
        return _result(UNKNOWN, False, base, "same", None, entry, "profiles")
    if record_ok is not True:
        return _result(UNKNOWN, False, base, "same", None, entry, "no_record")
    if isinstance(seen, bool) or not isinstance(seen, int) or seen >= 2:
        return _result(UNKNOWN, False, base, "same", None, entry, "copies")
    if tool_name is None:
        side = "host"
    else:
        side = table.side_of(tool_name) if isinstance(tool_name, str) else None
    if side is None:
        return _result(UNKNOWN, False, base, "same", None, entry, "tool")
    if base_kind not in schema.BASE_KINDS:
        return _result(UNKNOWN, False, base, "same", side, entry, "side_base")
    if side == "host":
        if base_kind == "work":
            return _result(UNKNOWN, False, base, "same", side, entry, "side_base")
        if entry is not None and entry in profiles.entrypoints("desktop-code") and entry not in profiles.unattended("desktop-code"):
            return _result("desktop-code", profiles.value("desktop-code", "provisional") is True, base, "same", side, entry, "host_desktop")
        if entry is not None and entry in profiles.entrypoints("cli"):
            return _result("cli", False, base, "same", side, entry, "host_cli")
        return _result(UNKNOWN, False, base, "same", side, entry, "entrypoint")
    topology = profiles.value("cowork", "topology")
    if not profiles.split_enabled():
        return _result(UNKNOWN, False, base, topology, side, entry, "disabled")
    if base_kind != "work":
        return _result(UNKNOWN, False, base, topology, side, entry, "side_base")
    if split_ok is not True:
        return _result(UNKNOWN, False, base, topology, side, entry, "split_check")
    provisional = (profiles.value("cowork", "provisional") is True and entry is not None
                   and entry in profiles.entrypoints("cowork") and entry not in profiles.unattended("cowork"))
    return _result("cowork", provisional, base, topology, side, entry, "vm_cowork")


def is_unsupported(result):
    """decide の結果（か state.json の surface）が対応の外の面か（LD-129 の (2)(3)。B03 と B04〜B30 が実行を止める）"""
    return isinstance(result, dict) and result.get("name") == UNKNOWN and result.get("reason") in UNSUPPORTED_REASONS


def dynamic_allowed(profiles, surface_name, base_kind):
    """動的確認を始めてよい面か（LD-119）。基点が work か面が cowork なら cowork の dynamic（0.1.0 は none）。
    unknown で基点が home なら cli の値（今の扱い。フックの未確認のときの扱いは送信路の今の関門が決める）。表が無ければ偽"""
    if profiles is None:
        return False
    if base_kind == "work" or surface_name == "cowork":
        return profiles.value("cowork", "dynamic") == "allowed"
    name = surface_name if surface_name in ("cli", "desktop-code") else "cli"
    return profiles.value(name, "dynamic") == "allowed"


def customer_lookup_allowed(profiles, surface_name, base_kind):
    """顧客の資産の照会をしてよいか（12 の 3.7・L5）。基点が work か面が cowork なら、egress_tls_relay が none と観測された
    ときだけ真。ほかの面は真（今の扱い）。表が無ければ偽"""
    if profiles is None:
        return False
    if base_kind == "work" or surface_name == "cowork":
        fact = profiles.fact("cowork", "egress_tls_relay")
        return fact is not None and fact["status"] == "observed" and fact["value"] == "none"
    return True


def is_remote(value, profiles=None):
    """B01 のクラウドの判定（LD-112 の (5)）。前後の空白を除き小文字にそろえて、面の表の remote_value と比べる（止める向きに
    しか使わないので広めに当てる）"""
    expected = "true" if profiles is None else profiles.unsupported("remote_value")
    return isinstance(value, str) and value.strip().lower() == expected.strip().lower()


def remote_env_name(profiles=None):
    """クラウドの印の環境変数の名前（面の表の remote_env。envpolicy の READ_ALLOWED にある名前）"""
    return "CLAUDE_CODE_REMOTE" if profiles is None else profiles.unsupported("remote_env")
