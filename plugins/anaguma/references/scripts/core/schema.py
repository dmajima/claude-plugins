# 5 章の形の検査器（手書き。型・必須・列挙・長さ・未知の欄の拒否）と、0.2 の名前の形
# 使い方: errors = validate(obj, SPEC)。空なら合格。ほかのモジュールは同じ部品で自分の形を定義してよい
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from core import jsonio

# 0.2 の名前の形（bash 3.2 の [[ =~ ]] と re.fullmatch で同じ意味になる形だけ）
RUN_ID = r"r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}"
SESSION_ID = r"[A-Za-z0-9._-]{1,128}"
NONCE = r"[0-9a-f]{32}"
PLAN_HASH = r"[0-9a-f]{64}"
FINDING_ID = r"BB-[0-9a-f]{8}-[0-9]{4,6}"
REPORT_ID = RUN_ID
TARGET_KEY = r"[0-9a-f]{64}"
INBOX_NAME = r"[a-z0-9][a-z0-9_-]{0,47}[.](json|txt)"
PACKET = r"p[0-9]{4}"
ENV_ID = r"e[0-9]{1,3}"
STEP = r"(asset|approve|env|layers|retest|rerun)"
SHA256 = r"[0-9a-f]{64}"
PERMISSION_MODE = r"[A-Za-z]{1,32}"

_COMPILED = {}


def _re(pattern):
    compiled = _COMPILED.get(pattern)
    if compiled is None:
        compiled = re.compile(pattern)
        _COMPILED[pattern] = compiled
    return compiled


def matches(pattern, value):
    """value が文字列で pattern に全体一致するか"""
    return isinstance(value, str) and _re(pattern).fullmatch(value) is not None


def is_run_id(value):
    return matches(RUN_ID, value)


def is_session_id(value):
    # 「.」と「..」はフォルダ名として使えないので形が合っても拒む
    return matches(SESSION_ID, value) and value not in (".", "..")


def is_nonce(value):
    return matches(NONCE, value)


def is_target_key(value):
    return matches(TARGET_KEY, value)


class Spec(object):
    def check(self, value, path, errors):
        raise NotImplementedError


class Any(Spec):
    def check(self, value, path, errors):
        return


class Null(Spec):
    def check(self, value, path, errors):
        if value is not None:
            errors.append(path + ": null でない")


class Bool(Spec):
    def check(self, value, path, errors):
        if not isinstance(value, bool):
            errors.append(path + ": 真偽でない")


class Int(Spec):
    def __init__(self, minimum=None, maximum=None):
        self.minimum = minimum
        self.maximum = maximum

    def check(self, value, path, errors):
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(path + ": 整数でない")
            return
        if self.minimum is not None and value < self.minimum:
            errors.append(path + ": 下限より小さい")
        if self.maximum is not None and value > self.maximum:
            errors.append(path + ": 上限より大きい")


class Str(Spec):
    def __init__(self, pattern=None, enum=None, min_len=0, max_len=4096):
        self.pattern = pattern
        self.enum = tuple(enum) if enum is not None else None
        self.min_len = min_len
        self.max_len = max_len

    def check(self, value, path, errors):
        if not isinstance(value, str):
            errors.append(path + ": 文字列でない")
            return
        if len(value) < self.min_len:
            errors.append(path + ": 短すぎる")
        if self.max_len is not None and len(value) > self.max_len:
            errors.append(path + ": 長すぎる")
        if self.enum is not None and value not in self.enum:
            errors.append(path + ": 列挙の外")
        if self.pattern is not None and not matches(self.pattern, value):
            errors.append(path + ": 形が違う")


class Const(Spec):
    def __init__(self, value):
        self.value = value

    def check(self, value, path, errors):
        if value != self.value or type(value) is not type(self.value):
            errors.append(path + ": 決まった値でない")


class Time(Spec):
    def check(self, value, path, errors):
        if not jsonio.is_time(value):
            errors.append(path + ": 時刻の形でない")


class Date(Spec):
    def check(self, value, path, errors):
        try:
            jsonio.parse_date(value)
        except jsonio.JsonError:
            errors.append(path + ": 日付の形でない")


class OneOf(Spec):
    def __init__(self, *specs):
        self.specs = specs

    def check(self, value, path, errors):
        last = []
        for spec in self.specs:
            trial = []
            spec.check(value, path, trial)
            if not trial:
                return
            last = trial
        errors.append(path + ": どの形にも合わない（" + "・".join(last[:2]) + "）")


def Nullable(spec):
    return OneOf(Null(), spec)


class Arr(Spec):
    def __init__(self, item, min_items=0, max_items=10000):
        self.item = item
        self.min_items = min_items
        self.max_items = max_items

    def check(self, value, path, errors):
        if not isinstance(value, list):
            errors.append(path + ": 配列でない")
            return
        if len(value) < self.min_items:
            errors.append(path + ": 要素が少ない")
        if self.max_items is not None and len(value) > self.max_items:
            errors.append(path + ": 要素が多すぎる")
        for index, item in enumerate(value):
            self.item.check(item, "%s[%d]" % (path, index), errors)


class Obj(Spec):
    """required の欄は必須、optional の欄は任意。それ以外の欄は拒否（extra=True で許す）"""

    def __init__(self, required=None, optional=None, extra=False):
        self.required = dict(required or {})
        self.optional = dict(optional or {})
        self.extra = extra

    def check(self, value, path, errors):
        if not isinstance(value, dict):
            errors.append(path + ": オブジェクトでない")
            return
        for name, spec in self.required.items():
            if name not in value:
                errors.append("%s.%s: 必須の欄が無い" % (path, name))
                continue
            spec.check(value[name], "%s.%s" % (path, name), errors)
        for name, spec in self.optional.items():
            if name in value:
                spec.check(value[name], "%s.%s" % (path, name), errors)
        if not self.extra:
            for name in value:
                if name not in self.required and name not in self.optional:
                    errors.append("%s.%s: 未知の欄" % (path, name))


class Map(Spec):
    """鍵が key の形の文字列、値が value の形のオブジェクト"""

    def __init__(self, key, value, max_items=100000):
        self.key = key
        self.value = value
        self.max_items = max_items

    def check(self, value, path, errors):
        if not isinstance(value, dict):
            errors.append(path + ": オブジェクトでない")
            return
        if self.max_items is not None and len(value) > self.max_items:
            errors.append(path + ": 要素が多すぎる")
        for name, item in value.items():
            self.key.check(name, "%s{%s}" % (path, "key"), errors)
            self.value.check(item, "%s.%s" % (path, name), errors)


def validate(obj, spec, path="$"):
    """誤りの一覧を返す（空なら合格）"""
    errors = []
    spec.check(obj, path, errors)
    return errors


# ---- core が読み書きするファイルの形（5.8・5.9・5.10・5.12）----

PATH_STR = Str(min_len=1, max_len=4096)
# bash が読む欄（5.8）: エスケープの要らない値に限る（" と \ と制御文字を含めない）
BASH_SAFE_PATH = Str(pattern=r"[^\x00-\x1f\x7f\"\\]{1,4096}", max_len=4096)

# ---- 面の名前（12-desktop-cowork-design の 3.1。形の取り決めは 13-desktop-contracts の 4 章）----
# 入口の値（CLAUDE_CODE_ENTRYPOINT）・版（数字と点だけ。N9・I-4）・道具の名前の形
ENTRYPOINT = r"[A-Za-z0-9._-]{1,64}"
CLIENT_VERSION = r"[0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,6}"
TOOL_NAME = r"[A-Za-z0-9_.:-]{1,128}"
SURFACE_NAMES = ("cli", "desktop-code", "unknown")
# 診断区間が始まるのは面が決まったときだけ（unknown では診断区間を始めない）
WINDOW_SURFACES = ("cli", "desktop-code")
# surface.decide の結果の理由（13-desktop-contracts の 3 章の表の行）。entrypoint は対応の外の面（LD-129 の (2)。
# 端末のシェルの入口の値が一覧に無い。surface.UNSUPPORTED_REASONS）
SURFACE_REASONS = ("profiles", "no_record", "copies", "tool", "host_desktop", "host_cli", "entrypoint")
# フックの判定の記録の行の符号（判定の語 + 点で区切った 1〜3 個の部分。例 allow.form.B04・post.recorded）
HOOK_CODE = r"(allow|deny|pass|post)([.][A-Za-z0-9_]{1,64}){1,3}"

# 面の判定の記録（state.json の surface。B03 が surface.decide の結果を書く）
SURFACE_RECORD = Obj(
    required={
        "name": Str(enum=SURFACE_NAMES),
        "provisional": Bool(),
        "entrypoint": Nullable(Str(pattern=ENTRYPOINT)),
        "reason": Str(enum=SURFACE_REASONS),
    }
)

VENV = Obj(
    required={
        "schema": Const("bb.venv/1"),
        "run_id": Str(pattern=RUN_ID),
        "python": BASH_SAFE_PATH,
        "python_realpath": PATH_STR,
        "pyvenv_cfg": BASH_SAFE_PATH,
        "pyvenv_cfg_sha256": Str(pattern=SHA256),
        "base_executable": Nullable(PATH_STR),
        "base_prefix": PATH_STR,
        "python_version": Str(min_len=1, max_len=64),
        "created_at": Time(),
    }
)

# steps_before: B03 の前に手順が進んでいた実行（LD-94 の (3)。canary の記録が合っても診断区間を始めない）
# 2 行目は面の B03 の不合格（13-desktop-contracts の 4.11）: canary-seen が 2 つ以上・道具の名前が表に無い・面の表を読めない。
# surface_unsupported は対応の外の面（LD-129 の (2)。B03 が SURFACE_UNSUPPORTED で実行を止める）
HOOK_DETAILS = ("no_record", "executed", "no_permission_mode", "env_flags", "expired", "unsafe_paths", "steps_before",
                "copies", "tool_unknown", "surface_table", "surface_unsupported")

STATE = Obj(
    required={
        "schema": Const("bb.state/1"),
        "run_id": Str(pattern=RUN_ID),
        "mode": Str(enum=("audit", "retest", "refresh", "selftest")),
        "session_id": Nullable(Str(pattern=SESSION_ID)),
        "hook": Nullable(
            Obj(
                required={
                    "status": Str(enum=("confirmed", "not_confirmed")),
                    "detail": Nullable(Str(enum=HOOK_DETAILS)),
                    "at": Time(),
                }
            )
        ),
        "args": Nullable(Obj(extra=True)),
        "target_realpath": Nullable(PATH_STR),
        "target_key": Nullable(Str(pattern=TARGET_KEY)),
        "data_root": Nullable(PATH_STR),
        "data_root_kind": Nullable(Str(enum=("repo", "home"))),
        "attended": Nullable(Obj(extra=True)),
        "consent_attempts": Int(minimum=0),
        "budgets": Obj(extra=True),
        "steps": Arr(Obj(required={"cmd": Str(min_len=1, max_len=64), "at": Time()}, extra=True), max_items=100000),
        "local_nonce": Nullable(Obj(extra=True)),
    },
    # steps_started: 起動した B04〜B30 の段の ID（LD-98 の (3)。終了コードによらず、起動の時点で dispatch が足す）
    # surface: B03 の面の判定（surface.decide）。provisional_issued: 確認中の最初の質問の発行（12 の 3.2.2 の 4。B03 が消す）
    optional={
        "read_steps": Arr(Str(pattern=r"B[0-9]{2}"), max_items=64),
        "steps_started": Arr(Str(pattern=r"B[0-9]{2}"), max_items=64),
        "surface": Nullable(SURFACE_RECORD),
        "provisional_issued": Nullable(Obj(required={"question_sha256": Str(pattern=SHA256), "issued_at": Time()})),
    },
)

WINDOW = Obj(
    required={
        "schema": Const("bb.window/1"),
        "session_id": Str(pattern=SESSION_ID),
        "run_id": Str(pattern=RUN_ID),
        "mode": Str(enum=("audit", "retest", "refresh", "selftest")),
        "python": BASH_SAFE_PATH,
        "pyvenv_cfg": BASH_SAFE_PATH,
        "pyvenv_cfg_sha256": Str(pattern=SHA256),
        "created_epoch": Int(minimum=0),
        "expires_epoch": Int(minimum=0),
        "entry": PATH_STR,
        "work": Obj(required={"root": PATH_STR, "inbox": PATH_STR, "workspace": PATH_STR}),
        "data_root": Nullable(PATH_STR),
        "target_realpath": Nullable(PATH_STR),
        "capability": Obj(
            required={
                "deny_effective": Bool(),
                "permission_mode": Nullable(Str(pattern=PERMISSION_MODE)),
                "agent_context": Nullable(Str(min_len=1, max_len=256)),
                "canary_at": Nullable(Time()),
            }
        ),
        "attended": Obj(
            required={
                "value": Str(enum=("interactive", "non_interactive", "undetermined")),
                "reason": Nullable(Str(max_len=256)),
            }
        ),
        "plugin_version": Str(min_len=1, max_len=64),
    },
    # 面の bb.sh の側の記録（12 の 3.4.2 の 7。B03 の判定）。フックは読まない
    optional={"surface": Str(enum=WINDOW_SURFACES)},
)

PENDING = Obj(
    required={
        "schema": Const("bb.pending/1"),
        "run_id": Str(pattern=RUN_ID),
        "nonce_sha256": Str(pattern=SHA256),
        "entry": PATH_STR,
        "issued_at": Time(),
        "expires_at": Time(),
    }
)

CANARY = Obj(
    required={
        "schema": Const("bb.canary/1"),
        "run_id": Str(pattern=RUN_ID),
        "nonce_sha256": Str(pattern=SHA256),
        "session_id": Str(pattern=SESSION_ID),
        "permission_mode": Nullable(Str(max_len=256)),
        "agent_context": Str(min_len=1, max_len=256),
        "agent_id": Nullable(Str(max_len=256)),
        "env_flags": Str(max_len=8),
        "tool_use_id": Nullable(Str(max_len=256)),
        "observed_at": Time(),
        "decision": Const("deny"),
    },
    # 面の判定の材料（13-desktop-contracts の 4.3。hook_attended は記録と表示だけで、判定に使わない）
    optional={
        "tool_name": Str(pattern=TOOL_NAME),
        "hook_entrypoint": Nullable(Str(pattern=ENTRYPOINT)),
        "hook_attended": Nullable(Str(pattern=r"[A-Za-z0-9]{0,8}")),
    },
)

NONCE_RECORD = Obj(
    required={
        "schema": Const("bb.nonce/1"),
        "run_id": Str(pattern=RUN_ID),
        "plan_hash": Str(pattern=PLAN_HASH),
        "nonce_sha256": Str(pattern=SHA256),
        "issued_at": Time(),
        "expires_at": Time(),
        "consumed_at": Nullable(Time()),
    }
)

WITNESS = Obj(
    required={
        "schema": Const("bb.witness/1"),
        "run_id": Str(pattern=RUN_ID),
        "plan_hash": Str(pattern=PLAN_HASH),
        "nonce_sha256": Str(pattern=SHA256),
        "session_id": Str(pattern=SESSION_ID),
        "permission_mode": Nullable(Str(max_len=256)),
        "agent_context": Str(min_len=1, max_len=256),
        "tool_use_id": Nullable(Str(max_len=256)),
        "bash_timeout_ms": Nullable(Int(minimum=1, maximum=600000)),
        "observed_at": Time(),
        "consumed_at": Nullable(Time()),
    }
)

REGISTRY_FILE_KINDS = ("scope", "consent", "acceptance", "plan", "approval")

REGISTRY_TARGET = Obj(
    required={
        "schema": Const("bb.registry-target/1"),
        "target_key": Str(pattern=TARGET_KEY),
        "target_realpath": PATH_STR,
        "asset_class": Nullable(Str(enum=("self", "company", "customer"))),
        "customer_key": Nullable(Str(pattern=SHA256)),
        "data_root": PATH_STR,
        "data_root_kind": Str(enum=("repo", "home")),
        "target_dir": PATH_STR,
        "files": Map(
            Str(min_len=1, max_len=1024),
            Obj(
                required={
                    "sha256": Str(pattern=SHA256),
                    "kind": Str(enum=REGISTRY_FILE_KINDS),
                    "written_at": Time(),
                    "run_id": Str(pattern=RUN_ID),
                }
            ),
        ),
        "chains": Map(
            Str(min_len=1, max_len=1024),
            Obj(required={"seq": Int(minimum=0), "tail_sha256": Str(pattern=SHA256), "updated_at": Time()}),
        ),
        "seq_next": Int(minimum=1, maximum=999999),
        "created_at": Time(),
        "updated_at": Time(),
    }
)

# ---- 面の判定の材料の記録（12 の 3.1.5。置き場・書き手・読み手は 13-desktop-contracts の 4.1）----

# canary-seen（pending のある基点の control/{sid}/canary-seen/{plugin_root_sha256}.json。L1・I-b）
CANARY_SEEN = Obj(
    required={
        "schema": Const("bb.canary-seen/1"),
        "run_id": Str(pattern=RUN_ID),
        "plugin_root_sha256": Str(pattern=SHA256),
        "observed_at": Time(),
    }
)

# フックの判定の記録の 1 行（control/{sid}/hook.jsonl。elapsed_ms は判定にかかった時間〔LD-121 の (5)〕）
HOOK_LINE = Obj(
    required={
        "schema": Const("bb.hook/1"),
        "at": Time(),
        "tool": Str(min_len=1, max_len=128),
        "decision": Str(enum=("allow", "deny", "pass", "post")),
        "code": Str(pattern=HOOK_CODE),
        "command_sha256": Nullable(Str(pattern=SHA256)),
        "tool_use_id": Nullable(Str(max_len=256)),
    },
    optional={"elapsed_ms": Int(minimum=0)},
)

# schema の欄の値 → 形（core が持つものだけ。ほかのモジュールの形はそれぞれが持つ）
SPECS = {
    "bb.venv/1": VENV,
    "bb.state/1": STATE,
    "bb.window/1": WINDOW,
    "bb.pending/1": PENDING,
    "bb.canary/1": CANARY,
    "bb.nonce/1": NONCE_RECORD,
    "bb.witness/1": WITNESS,
    "bb.registry-target/1": REGISTRY_TARGET,
    "bb.canary-seen/1": CANARY_SEEN,
    "bb.hook/1": HOOK_LINE,
}


def validate_named(obj, expected=None):
    """obj の schema の欄で形を引いて検査する。expected を渡すと schema の値も確かめる"""
    if not isinstance(obj, dict):
        return ["$: オブジェクトでない"]
    name = obj.get("schema")
    if expected is not None and name != expected:
        return ["$.schema: 期待した schema でない"]
    spec = SPECS.get(name)
    if spec is None:
        return ["$.schema: 未知の schema"]
    return validate(obj, spec)
