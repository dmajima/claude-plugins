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

# ---- 面と分かれた形の名前（12-desktop-cowork-design の 3.1・3.4。形の取り決めは 13-desktop-contracts の 4 章）----
# 入口の値（CLAUDE_CODE_ENTRYPOINT）・版（数字と点だけ。N9・I-4）・道具の名前・bb.sh の uname -s の形
ENTRYPOINT = r"[A-Za-z0-9._-]{1,64}"
CLIENT_VERSION = r"[0-9]{1,4}[.][0-9]{1,4}[.][0-9]{1,6}"
TOOL_NAME = r"[A-Za-z0-9_.:-]{1,128}"
UNAME = r"[A-Za-z0-9._-]{1,64}"
SURFACE_NAMES = ("cli", "desktop-code", "cowork", "unknown")
# 窓が開くのは面が決まったときだけ（unknown では窓を開かない）
WINDOW_SURFACES = ("cli", "desktop-code", "cowork")
TOPOLOGIES = ("same", "split")
BASE_KINDS = ("home", "work")
# シェルの道具の側とパスの綴りの側（host は端末、vm は仮想マシン）
SIDES = ("host", "vm")
OS_FAMILIES = ("windows", "darwin", "linux", "other")
# 分かれた形の canary の段が W に残す印（canary.fail。B03 はこの印だけを固定の表示に写す。L4）
CANARY_FAIL_MARKS = ("w_location", "entry_shape", "anchor_write", "digest", "os_shape")
# surface.decide の結果の理由（13-desktop-contracts の 3 章の表の行）。entrypoint・disabled は対応の外の面（LD-129 の (2)(3)。
# 端末のシェルの入口の値が一覧に無い・分かれた形を使わない表。surface.UNSUPPORTED_REASONS）
SURFACE_REASONS = ("profiles", "no_record", "copies", "tool", "side_base", "split_check", "host_desktop", "host_cli", "vm_cowork",
                   "entrypoint", "disabled")
# フックの判定の記録の行の符号（判定の語 + 点で区切った 1〜3 個の部分。例 allow.form.B04・post.recorded）
HOOK_CODE = r"(allow|deny|pass|post)([.][A-Za-z0-9_]{1,64}){1,3}"

# 錨の要約（canary.json と端末の窓の写しに入れる。錨の run_id は入れ物の run_id と同じなので重ねて書かない）
ANCHOR_SUMMARY = Obj(required={"created_at": Time(), "base_vm": BASH_SAFE_PATH, "plugin_root_sha256": Str(pattern=SHA256)})

# 面の判定の記録（state.json の surface。B03 が surface.decide の結果を書く）
SURFACE_RECORD = Obj(
    required={
        "name": Str(enum=SURFACE_NAMES),
        "provisional": Bool(),
        "base": Str(enum=BASE_KINDS),
        "topology": Str(enum=TOPOLOGIES),
        "side": Nullable(Str(enum=SIDES)),
        "entrypoint": Nullable(Str(pattern=ENTRYPOINT)),
        "reason": Str(enum=SURFACE_REASONS),
    },
    optional={"client_version": Nullable(Str(pattern=CLIENT_VERSION))},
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

# steps_before: B03 の前に手順が進んでいた実行（LD-94 の (3)。canary の記録が合っても窓を開かない）
# 2 行目は面と分かれた形の B03・B04〜B30 の不合格（13-desktop-contracts の 4.11）: canary-seen が 2 つ以上・道具の名前が表に無い・
# シェルの側と基点の種類の食い違い・錨の要約と自分の基点・時計の幅・ダイジェスト・OS と綴りの形・B03 の allow の行が無い・
# B04〜B30 の allow の行が無い・面の表を読めない。surface_unsupported は対応の外の面（LD-129 の (2)(3)。B03 が SURFACE_UNSUPPORTED で
# 実行を止める）
HOOK_DETAILS = ("no_record", "executed", "no_permission_mode", "env_flags", "expired", "unsafe_paths", "steps_before",
                "copies", "tool_unknown", "side_base", "anchor_mismatch", "clock_skew", "digest_mismatch", "shape_mismatch",
                "open_line", "hook_line", "surface_table", "surface_unsupported")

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
                },
                # mark: 分かれた形の canary の段が W に残した canary.fail の印（B03 が写す。13-desktop-contracts の 4.11）
                optional={"mark": Nullable(Str(enum=CANARY_FAIL_MARKS))},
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
    # surface: B03 の面の判定（surface.decide）。provisional_issued: 確認中の最初の質問の発行（12 の 3.2.2 の 4。B03 が消す）。
    # hook_lines_used: 分かれた形の B04〜B30 が使った判定の記録の行（12 の N8。同じ行を 2 回使わない）
    optional={
        "read_steps": Arr(Str(pattern=r"B[0-9]{2}"), max_items=64),
        "steps_started": Arr(Str(pattern=r"B[0-9]{2}"), max_items=64),
        "surface": Nullable(SURFACE_RECORD),
        "provisional_issued": Nullable(Obj(required={"question_sha256": Str(pattern=SHA256), "issued_at": Time()})),
        "hook_lines_used": Arr(
            Obj(required={"command_sha256": Str(pattern=SHA256), "at": Time()}, optional={"tool_use_id": Nullable(Str(max_len=256))}),
            max_items=10000,
        ),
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
    # 面と分かれた形の bb.sh の側の記録（12 の 3.4.2 の 7）。フックは読まない（INV-S6）。views は基点の 2 つの綴り
    optional={
        "surface": Str(enum=WINDOW_SURFACES),
        "topology": Str(enum=TOPOLOGIES),
        "views": Obj(required={"vm": PATH_STR, "host": Nullable(PATH_STR)}),
    },
)

# 分かれた形の B01（--base work）は 4 つの任意の欄を全部書く（PENDING_WORK。13-desktop-contracts の 4.2）
_PENDING_WORK_FIELDS = {
    "base_kind": Str(enum=BASE_KINDS),
    "base_vm": BASH_SAFE_PATH,
    "uname": Str(pattern=UNAME),
    "plugin_digest": Str(pattern=SHA256),
}

PENDING = Obj(
    required={
        "schema": Const("bb.pending/1"),
        "run_id": Str(pattern=RUN_ID),
        "nonce_sha256": Str(pattern=SHA256),
        "entry": PATH_STR,
        "issued_at": Time(),
        "expires_at": Time(),
    },
    optional=_PENDING_WORK_FIELDS,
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
    # 面の判定の材料（新しいフックは CLI でも書く）と、分かれた形の欄（13-desktop-contracts の 4.3）
    optional={
        "tool_name": Str(pattern=TOOL_NAME),
        "hook_entrypoint": Nullable(Str(pattern=ENTRYPOINT)),
        "hook_attended": Nullable(Str(pattern=r"[A-Za-z0-9]{0,8}")),
        "hook_os": Str(enum=OS_FAMILIES),
        "topology": Str(enum=TOPOLOGIES),
        "anchor": ANCHOR_SUMMARY,
        "base_host": PATH_STR,
        "plugin_digest": Str(pattern=SHA256),
        "client_version": Nullable(Str(pattern=CLIENT_VERSION)),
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

# ---- 分かれた形の記録（12 の 3.4.3〜3.4.5・3.1.5。置き場・書き手・読み手は 13-desktop-contracts の 4.1）----

# 分かれた形の pending（B01 の --base work が書き、フックの分かれた形の canary の段と B03 が照らす）
PENDING_WORK = Obj(required=dict(PENDING.required, base_kind=Const("work"), base_vm=_PENDING_WORK_FIELDS["base_vm"],
                                 uname=_PENDING_WORK_FIELDS["uname"], plugin_digest=_PENDING_WORK_FIELDS["plugin_digest"]))

# 分かれた形の canary.json（フックが W に O_EXCL で書く。B03 が照らす）
CANARY_SPLIT = Obj(
    required=dict(
        CANARY.required,
        tool_name=CANARY.optional["tool_name"],
        hook_entrypoint=CANARY.optional["hook_entrypoint"],
        hook_os=CANARY.optional["hook_os"],
        topology=Const("split"),
        anchor=ANCHOR_SUMMARY,
        base_host=PATH_STR,
        plugin_digest=Str(pattern=SHA256),
    ),
    optional={"hook_attended": CANARY.optional["hook_attended"], "client_version": CANARY.optional["client_version"]},
)

# canary-seen（pending のある基点の control/{sid}/canary-seen/{plugin_root_sha256}.json。L1・I-b）
CANARY_SEEN = Obj(
    required={
        "schema": Const("bb.canary-seen/1"),
        "run_id": Str(pattern=RUN_ID),
        "plugin_root_sha256": Str(pattern=SHA256),
        "observed_at": Time(),
    }
)

# canary.fail（W の control/{sid}/canary.fail。決まった印だけ。L4）
CANARY_FAIL = Obj(
    required={
        "schema": Const("bb.canary-fail/1"),
        "run_id": Str(pattern=RUN_ID),
        "mark": Str(enum=CANARY_FAIL_MARKS),
        "at": Time(),
    }
)

# 錨（ホームの control/{sid}/split.json。フックだけが書き、フックだけが読む）。bash の段が読むのは run_id・file_view・entry・
# python・pyvenv_cfg・pyvenv_cfg_sha256（入れ子のオブジェクトを持たないので「"鍵":"値"」の正規表現が一意に当たる）。
# skip_paths: canary の段でフックが見た綴り（W・文字列の確かめを通った候補〔CLAUDE_PROJECT_DIR・入力の cwd〕と、MSYS・Cygwin では
# それぞれを子のシェルで cd した後の PWD〔論理と物理〕）。後の段のフックと seal.sh が、PATH の除外と「基点が候補・W の下か」の
# 確かめに、ファイルシステムに触れずに使う（LD-128 の (1)(3)。rev-impl-hooks の M-2・L-4）
ANCHOR = Obj(
    required={
        "schema": Const("bb.split/1"),
        "session_id": Str(pattern=SESSION_ID),
        "run_id": Str(pattern=RUN_ID),
        "nonce_sha256": Str(pattern=SHA256),
        "base": PATH_STR,
        "base_real": PATH_STR,
        "base_vm": BASH_SAFE_PATH,
        "file_view": Str(enum=SIDES),
        "entry": BASH_SAFE_PATH,
        "python": BASH_SAFE_PATH,
        "pyvenv_cfg": BASH_SAFE_PATH,
        "pyvenv_cfg_sha256": Str(pattern=SHA256),
        "plugin_root_sha256": Str(pattern=SHA256),
        "plugin_digest": Str(pattern=SHA256),
        "client_version": Nullable(Str(pattern=CLIENT_VERSION)),
        "skip_paths": Arr(BASH_SAFE_PATH, min_items=1, max_items=12),
        "created_at": Time(),
    }
)

# 端末の窓の写し（ホームの control/{sid}/split-window.json。時刻は端末の時計の秒。bash の段が読むのは run_id・created_epoch・expires_epoch）
SPLIT_WINDOW = Obj(
    required={
        "schema": Const("bb.split-window/1"),
        "session_id": Str(pattern=SESSION_ID),
        "run_id": Str(pattern=RUN_ID),
        "created_epoch": Int(minimum=0),
        "updated_epoch": Int(minimum=0),
        "expires_epoch": Int(minimum=0),
        "anchor": ANCHOR_SUMMARY,
    }
)

# フックの判定の記録の 1 行（control/{sid}/hook.jsonl の正本と W の写し。elapsed_ms は判定にかかった時間〔LD-121 の (5)〕）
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
    "bb.canary-fail/1": CANARY_FAIL,
    "bb.split/1": ANCHOR,
    "bb.split-window/1": SPLIT_WINDOW,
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
