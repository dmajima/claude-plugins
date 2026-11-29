# 範囲（08-impl-contracts の 2.3・3.2 の B07・B10、5.2・5.5、SC-5・SC-6・SC-7、AC-05・AC-08・AC-10・AC-48）
# - scope.json の形と読み書き（対象フォルダ。書いた直後にハッシュを登録簿に記録し、読むたびに照合する。INV-49）
# - 資産区分・環境区分（AC-05: staging は環境の条件の 1 問が「はい」のときだけ。ほかは production）・production_hosts
# - 宛先と範囲の照合（probe から呼ぶ。core/netpolicy の判定に、資産区分・環境区分の判定を前に足す）
# - 承認の束縛の照合（SC-7 の R-3。probe から呼ぶ）・所有確認の判定とトークン（SC-6・AC-10）
# - 対象の中にある scope・承諾・計画のファイルは読まない（データ面の対象フォルダの、登録簿と一致するものだけを使う）
# - retest で使う環境は retest_env（回答の期限内の最新。LD-58 の (3)。judge の choose_env と共有）。B07 は、それが無ければ
#   step=env、それが検証環境で承諾が足りなければ承諾の入力要求を next に出す（LD-58 の (4)）
# - B10（所有確認のトークン）は、その実行で対象を読む段の後なら止める（LD-85。判定は consent.scope_change_refusal）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
from datetime import timedelta

import scope as common
from core import BBError, fixedtext, jsonio, netpolicy, output, paths, reasons, registry, retention, safe_io, schema
from core import deps as deps_mod
from scope import consent as consent_mod

AREAS = ("static", "deps", "config")
ASSET_CLASSES = ("self", "company", "customer")
LAYER_KINDS = ("outsourced_ops", "managed_saas_edge", "partner_group")
ANSWERS_VALID_DAYS = 90
TOKEN_MAX_DAYS = 90
TOKEN_MAX_BYTES = 1024
APPROVAL_TTL_S = 600
SCOPE_REL = "scope.json"
CONSENT_REF = "consent.json"
MAX_ENVIRONMENTS = 16

_STR = schema.Str
_PATH = schema.Str(min_len=1, max_len=4096)

ENV_SPEC = schema.Obj(
    required={
        "env_id": _STR(pattern=schema.ENV_ID),
        "class": _STR(enum=("local", "staging", "production")),
        "base_urls": schema.Arr(_STR(min_len=1, max_len=netpolicy.MAX_URL_LENGTH), min_items=1, max_items=16),
        "allow": schema.Obj(
            required={
                "hosts": schema.Arr(_STR(min_len=1, max_len=253), max_items=64),
                "cidrs": schema.Arr(_STR(min_len=1, max_len=64), max_items=64),
                "ports": schema.Arr(schema.Int(minimum=1, maximum=65535), max_items=64),
            }
        ),
        "local_declaration": schema.Nullable(
            schema.Obj(required={"at": schema.Time(), "run_id": _STR(pattern=schema.RUN_ID), "choice_sha256": _STR(pattern=schema.SHA256)})
        ),
        "condition": schema.Nullable(
            schema.Obj(required={"answer": _STR(enum=("yes", "no", "unknown", "unanswered")), "at": schema.Time()})
        ),
        "admin_can_change": schema.Nullable(_STR(enum=("yes", "partial", "no_or_unknown"))),
        "layers": schema.Arr(schema.Obj(required={"kind": _STR(enum=LAYER_KINDS)}), max_items=len(LAYER_KINDS)),
        "edge_present": schema.Nullable(schema.Bool()),
        "ownership": schema.Nullable(
            schema.Obj(
                required={
                    "method": _STR(enum=("well_known", "passive_only")),
                    "token": schema.Nullable(
                        schema.Obj(required={"issued": schema.Date(), "expires": schema.Date(), "nonce_sha256": _STR(pattern=schema.SHA256)})
                    ),
                    "verified_at": schema.Nullable(schema.Time()),
                }
            )
        ),
        "version_source": schema.Nullable(
            schema.Obj(
                required={
                    "kind": _STR(enum=("header", "path")),
                    "name": _STR(min_len=1, max_len=256),
                    "pattern": _STR(min_len=1, max_len=512),
                }
            )
        ),
        "consent_ref": schema.Nullable(schema.Const(CONSENT_REF)),
        "answers_valid_until": schema.Date(),
    },
    # 回答の結び付けの無い登録か（窓を開いていない実行での登録〔LD-95 の補足〕と、問を経ずに登録したループバックの環境
    # 〔LD-98 の (7)〕。承認の問の文に出す。印の無い古い登録は結び付けを確かめられないので、印が true のときと同じに扱う）
    optional={"registered_unbound": schema.Bool()},
)

SCOPE_SPEC = schema.Obj(
    required={
        "schema": schema.Const("bb.scope/1"),
        "target": schema.Obj(
            required={
                "realpath": _PATH,
                "key": _STR(pattern=schema.TARGET_KEY),
                "display_name": _STR(min_len=1, max_len=256),
                "remote": schema.Nullable(_STR(max_len=2048)),
            }
        ),
        "asset_class": _STR(enum=ASSET_CLASSES),
        "customer": schema.Nullable(
            schema.Obj(required={"key": _STR(pattern=schema.SHA256), "name": _STR(min_len=1, max_len=200), "consent_ref": schema.Const(CONSENT_REF)})
        ),
        "areas_default": schema.Arr(_STR(enum=AREAS), max_items=len(AREAS)),
        "environments": schema.Arr(ENV_SPEC, max_items=MAX_ENVIRONMENTS),
        "production_hosts": schema.Arr(_STR(min_len=1, max_len=253), max_items=256),
        "network": schema.Obj(
            required={"proxy": schema.Nullable(_STR(max_len=2048)), "tls_verify": schema.Bool(), "ca_file": schema.Nullable(_PATH)}
        ),
        "intel_preapproval": schema.Nullable(
            schema.Obj(
                required={
                    "destinations": schema.Arr(_STR(min_len=1, max_len=253), min_items=1, max_items=8),
                    "approved_at": schema.Time(),
                    "run_id": _STR(pattern=schema.RUN_ID),
                }
            )
        ),
        "config_baseline": schema.Nullable(
            schema.Obj(
                required={
                    "sha256": _STR(pattern=schema.SHA256),
                    "paths": schema.Arr(_STR(min_len=1, max_len=1024), max_items=10000),
                    "computed_at": schema.Time(),
                    "confirmed_at": schema.Time(),
                    "run_id": _STR(pattern=schema.RUN_ID),
                },
                optional={"files": schema.Map(_STR(min_len=1, max_len=1024), _STR(pattern=schema.SHA256), max_items=10000)},
            )
        ),
        "retention": schema.Obj(
            required={
                "evidence_days": schema.Int(minimum=1, maximum=3650),
                "records_days": schema.Int(minimum=1, maximum=3650),
                "basis": _STR(enum=retention.BASES),
            }
        ),
        "confirmed": schema.Nullable(
            schema.Obj(required={"run_id": _STR(pattern=schema.RUN_ID), "at": schema.Time(), "approval_ref": _STR(min_len=1, max_len=256)})
        ),
        "created_at": schema.Time(),
        "updated_at": schema.Time(),
    }
)

APPROVAL_SPEC = schema.Obj(
    required={
        "schema": schema.Const("bb.approval/1"),
        "run_id": _STR(pattern=schema.RUN_ID),
        "plan_hash": _STR(pattern=schema.PLAN_HASH),
        "question_hash": _STR(pattern=schema.SHA256),
        "choice": _STR(min_len=1, max_len=512),
        "created_at": schema.Time(),
        "expires_at": schema.Time(),
        "used_at": schema.Nullable(schema.Time()),
        "permission_mode": schema.Nullable(_STR(max_len=64)),
        "local_declaration": schema.Bool(),
    }
)


# ---- scope.json ----


def validate_scope(doc, target_key=None):
    """形と意味の検査（誤りの一覧。空なら使える）"""
    errors = schema.validate(doc, SCOPE_SPEC)
    if errors:
        return errors
    if target_key is not None and doc["target"]["key"] != target_key:
        errors.append("$.target.key: 対象が違う")
    if (doc["asset_class"] == "customer") != (doc["customer"] is not None):
        errors.append("$.customer: 資産区分と合わない")
    if len(set(doc["areas_default"])) != len(doc["areas_default"]):
        errors.append("$.areas_default: 重複")
    ids = [env["env_id"] for env in doc["environments"]]
    if len(set(ids)) != len(ids):
        errors.append("$.environments: env_id の重複")
    if netpolicy.production_hosts_problem(doc["production_hosts"]) is not None:
        errors.append("$.production_hosts: 形が違う")
    for env in doc["environments"]:
        if env["class"] != "local" and env["consent_ref"] is None:
            errors.append("$.environments: local 以外に承諾の参照が無い")
    return errors


# 再実行で ② の前に確かめる差分（rerun の質問。期限切れの承諾・回答は入力と登録をやり直すので含めない）
RERUN_KINDS = ("remote_changed", "config_changed")


def _has_control(value):
    """LD-106 の (11): リモートの値に制御文字（Cc・Zl・Zp。CR・LF・ESC・U+0085・U+2028 など）・方向の制御（LD-107 の (2)）・
    幅の無い文字（LD-108 の (9)）があるか。判定は git_ro.has_control_characters に従う"""
    from tree import git_ro

    return git_ro.has_control_characters(value)


def git_remote(deps, target_realpath):
    """remote.origin.url から userinfo を除いた値と状態（ok・none〔remote が無い〕・unavailable〔git が使えない・失敗・値に
    制御文字がある〕）。制御文字を含む値は返さない（LD-106 の (11)。表示にも範囲の記録にも出さない）"""
    from tree import git_ro

    if not target_realpath:
        return None, "unavailable"
    try:
        result = git_ro.run("remote_url", cwd=safe_io.realpath(target_realpath), deps=deps)
    except (ValueError, BBError):
        return None, "unavailable"
    if not result.ok:
        return None, "unavailable"
    value = result.out.strip()
    if result.code != 0 or not value:
        return None, "none"
    if _has_control(value):
        return None, "unavailable"
    return value[:2048], "ok"


def target_remote(deps, target_realpath):
    """remote.origin.url から userinfo を除いた値（読めなければ None）"""
    return git_remote(deps, target_realpath)[0]


PREFLIGHT_REMOTE_STATUSES = ("match", "changed", "unknown")


def preflight_remote(deps, state):
    """開始前の検査（B05）のリモートの照合（tmp/preflight.json の remote = {recorded, current, status, reason}）。
    登録簿と一致する scope があるときだけ B05 が書く。無ければ None（scope がまだ無い初回など）"""
    preflight, _digest, _why = common.read_tmp_json(deps, state.get("run_id"), "preflight.json", max_bytes=8 * 1024 * 1024)
    remote = preflight.get("remote") if isinstance(preflight, dict) else None
    if isinstance(remote, dict) and remote.get("status") in PREFLIGHT_REMOTE_STATUSES:
        return remote
    return None


def current_remote(deps, state):
    """今のリモートと状態（ok・none・unavailable）。B05 の照合があればその current を使い（B05 の非対話の判定と同じ値）、
    無ければ git_ro で読む。記録の場所は scope.json の target.remote。制御文字を含む値は unavailable（LD-106 の (11)）"""
    remote = preflight_remote(deps, state)
    if remote is not None:
        if remote["status"] == "unknown":
            return None, "unavailable"
        current = remote.get("current")
        if isinstance(current, str) and current:
            if _has_control(current):
                return None, "unavailable"
            return current[:2048], "ok"
        return None, "none"
    return git_remote(deps, state.get("target_realpath"))


def remote_difference(recorded, current, status):
    """記録と今のリモートの違い（changed・unknown か None）。B05 と同じ扱い: 読めないときは unknown、
    追加（記録なし → あり）と削除（あり → なし）も changed"""
    if status == "unavailable":
        return "unknown"
    return "changed" if recorded != current else None


def remote_changed(recorded, current, status):
    return remote_difference(recorded, current, status) == "changed"


def remote_state(deps, state, scope_doc):
    """計画本文と再実行の差分に使うリモートの状態: (今の値か None, 記録の値か None, changed・unknown・None)。
    B05 の照合があればその status（changed・unknown・match）をそのまま使う"""
    recorded = scope_doc["target"]["remote"] if isinstance(scope_doc, dict) else None
    remote = preflight_remote(deps, state)
    if remote is not None:
        current = remote.get("current") if isinstance(remote.get("current"), str) else None
        recorded = remote.get("recorded") if isinstance(remote.get("recorded"), str) else recorded
        if current is not None and _has_control(current):
            # LD-106 の (11): 制御文字を含む今の値は出さず、読めないとして扱う
            return None, recorded, "unknown"
        return current, recorded, (None if remote["status"] == "match" else remote["status"])
    current, status = git_remote(deps, state.get("target_realpath"))
    if scope_doc is None:
        return current, None, ("unknown" if status == "unavailable" else None)
    return current, recorded, remote_difference(recorded, current, status)


def new_scope(deps, state, asset_class, customer=None, remote=None):
    target, key = common.require_target(state)
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    areas = args.get("areas") if isinstance(args.get("areas"), list) and args.get("areas") else list(AREAS)
    now = common.now_iso(deps)
    real = safe_io.realpath(target)
    return {
        "schema": "bb.scope/1",
        "target": {
            "realpath": safe_io.to_slash(real),
            "key": key,
            "display_name": (os.path.basename(real.rstrip("\\/")) or real)[:256],
            "remote": remote,
        },
        "asset_class": asset_class,
        "customer": customer,
        "areas_default": [area for area in AREAS if area in areas],
        "environments": [],
        "production_hosts": [],
        "network": {"proxy": None, "tls_verify": True, "ca_file": None},
        "intel_preapproval": None,
        "config_baseline": None,
        "retention": {"evidence_days": retention.EVIDENCE_DAYS, "records_days": retention.RECORDS_DAYS, "basis": "default"},
        "confirmed": None,
        "created_at": now,
        "updated_at": now,
    }


def customer_block(name):
    return {"key": paths.customer_key(name), "name": name, "consent_ref": CONSENT_REF}


def load_scope(deps, state, loc=None):
    """(scope か None, 状態, Location か None)。状態は ok・missing・unregistered・mismatch・invalid（ok のときだけ使う）"""
    if loc is None:
        loc = common.location(deps, state)
    if loc is None:
        return None, registry.FILE_MISSING, None
    doc, status = common.read_registered(deps, loc, SCOPE_REL)
    if status != registry.FILE_OK:
        return None, status, loc
    if validate_scope(doc, loc.target_key):
        return None, "invalid", loc
    return doc, registry.FILE_OK, loc


def save_scope(deps, loc, doc, run_id):
    doc["updated_at"] = common.now_iso(deps)
    errors = validate_scope(doc, loc.target_key)
    if errors:
        raise BBError("scope に書く値の形が違います: " + errors[0], exit_code=1)
    common.write_registered(deps, loc, SCOPE_REL, "scope", doc, run_id)
    return doc


# ---- 環境区分（SC-5・AC-05）----


def env_by_id(doc, env_id):
    if not isinstance(doc, dict):
        return None
    for env in doc.get("environments") or []:
        if isinstance(env, dict) and env.get("env_id") == env_id:
            return env
    return None


def next_env_id(doc):
    used = set(env.get("env_id") for env in (doc.get("environments") or []) if isinstance(env, dict))
    for number in range(1, 1000):
        candidate = "e%d" % number
        if candidate not in used:
            return candidate
    raise BBError("動的環境の数が上限に達しました", exit_code=1)


def is_loopback_host(target):
    """ループバックと分かる宛先（ループバックの直書きか localhost・*.localhost）"""
    if target.host_kind == "name":
        return target.host == "localhost" or target.host.endswith(".localhost")
    return netpolicy.address_kind(target.address) == "loopback"


def _all_loopback(env):
    try:
        targets = [netpolicy.parse_url(url) for url in env.get("base_urls") or []]
    except netpolicy.UrlRejected:
        return False
    return bool(targets) and all(is_loopback_host(target) for target in targets)


def env_class(env):
    """実際に扱う区分: local・local_undeclared（申告の前）・staging・production（AC-05）。
    local はループバックだけ。staging は宣言と環境の条件の 1 問が「はい」のときだけ。それ以外はすべて production"""
    if not isinstance(env, dict):
        return "production"
    declared = env.get("class")
    if declared == "local":
        if not _all_loopback(env):
            return "production"
        return "local" if isinstance(env.get("local_declaration"), dict) else "local_undeclared"
    if declared == "staging":
        condition = env.get("condition") if isinstance(env.get("condition"), dict) else {}
        return "staging" if condition.get("answer") == "yes" else "production"
    return "production"


def address_class_of(env):
    """所有確認の判定に使うアドレスの区分（loopback・private・global）。名前で CIDR の無いものは公開とみなす"""
    try:
        target = netpolicy.parse_url((env.get("base_urls") or [None])[0])
    except netpolicy.UrlRejected:
        return "invalid"
    if is_loopback_host(target):
        return "loopback"
    if target.host_kind != "name":
        kind = netpolicy.address_kind(target.address)
        return kind if kind in ("private", "global") else "invalid"
    cidrs = (env.get("allow") or {}).get("cidrs") or []
    if cidrs:
        kinds = set(netpolicy.address_kind(cidr.split("/")[0]) for cidr in cidrs)
        if kinds == set(["private"]):
            return "private"
        if kinds == set(["global"]):
            return "global"
        return "invalid"
    return "global"


def hint_warnings(env, production_hints):
    """リポジトリ内の手掛かり（IaC・CI・ホスト名）と宣言の矛盾は警告だけ（SC-5）"""
    hints = set(host for host in (production_hints or []) if isinstance(host, str))
    warnings = []
    for url in env.get("base_urls") or []:
        try:
            target = netpolicy.parse_url(url)
        except netpolicy.UrlRejected:
            continue
        if target.host in hints:
            warnings.append({"kind": "repo_hint_production", "host": target.host})
    return warnings


def token_valid(token, today):
    """記録したトークンの期限（発行日 <= 今日 <= 終了日、発行から終了まで 90 日以内）"""
    if not isinstance(token, dict):
        return False
    try:
        issued = jsonio.parse_date(token.get("issued"))
        expires = jsonio.parse_date(token.get("expires"))
    except jsonio.JsonError:
        return False
    return issued <= today <= expires and (expires - issued).days <= TOKEN_MAX_DAYS


def ownership_mode(address_kind, asset_class, token_ok, consent_ok, target_confirmed):
    """所有確認の判定（AC-10）。(mode, 理由コード)。mode は active・passive・none
    - ループバック（申告済み）: active（承諾は要らない）
    - 自身・自社のプライベート: 承諾の記録と対象の 1 回の確認で active（トークンは要らない）
    - 自身・自社の公開: active はトークンが必須（承諾の記録では解除できない）。トークンが無く承諾の記録があれば passive だけ
    - 顧客: 0.1.0 は動的確認をしない"""
    if asset_class == "customer":
        return "none", "CUSTOMER_DYNAMIC_UNSUPPORTED"
    if asset_class not in ("self", "company"):
        return "none", "OUT_OF_SCOPE"
    if address_kind == "loopback":
        return "active", None
    if address_kind == "private":
        if consent_ok and target_confirmed:
            return "active", None
        return "none", "NO_ENV"
    if address_kind == "global":
        if token_ok and consent_ok:
            return "active", None
        if consent_ok:
            return "passive", "OWNERSHIP_UNVERIFIED"
        if token_ok:
            return "none", "NO_ENV"
        return "none", "OWNERSHIP_UNVERIFIED"
    return "none", "OUT_OF_SCOPE"


def env_ownership(env, asset_class, consent_ok, today):
    """環境の所有確認の判定（ownership_mode に環境の値を渡す）"""
    ownership = env.get("ownership") if isinstance(env.get("ownership"), dict) else {}
    token_ok = ownership.get("method") == "well_known" and token_valid(ownership.get("token"), today)
    confirmed = env.get("admin_can_change") in ("yes", "partial")
    return ownership_mode(address_class_of(env), asset_class, token_ok, consent_ok, confirmed)


def dynamic_codes(asset_class, env, attended, hook_confirmed, consent_doc, today, phase="plan", state=None, deps=None):
    """動的確認を始められない理由コード（6.1 の順。空なら始められる）。phase=plan は計画の段（local の申告は承認で行う）、
    send は送信の段（local の申告が要る）。顧客の資産は承諾の記録の有無にかかわらず CUSTOMER_DYNAMIC_UNSUPPORTED（AC-48）。
    state を渡すと、計画の段で、動的確認を始めてよい面でない実行（Cowork。scope.dynamic_surface_allowed が偽）に
    OUT_OF_RELEASE_SCOPE（細目 cowork_dynamic）を足す（U12・LD-119 の (1)。動的の計画と ② の動的の問を作らず静的の続きへ。
    送信の段は probe の面の関門が止める）。deps も渡すと、基点の種類（B03 を飛ばした実行の work）も見る（scope.surface_of）"""
    codes = []
    if phase == "plan" and state is not None and not common.dynamic_surface_allowed(state, deps):
        codes.append("OUT_OF_RELEASE_SCOPE")
    if asset_class == "customer":
        codes.append("CUSTOMER_DYNAMIC_UNSUPPORTED")
    klass = None
    if env is None:
        codes.append("NO_ENV")
    else:
        klass = env_class(env)
        if klass == "production":
            codes.append("PROD_UNSUPPORTED")
        if klass == "local_undeclared" and phase == "send":
            codes.append("NOT_APPROVED")
        try:
            valid_until = jsonio.parse_date(env.get("answers_valid_until"))
        except jsonio.JsonError:
            valid_until = None
        if valid_until is None or today > valid_until:
            codes.append("NO_ENV")
        if klass == "staging":
            codes.extend(consent_mod.env_consent_codes(consent_doc, today))
    if attended != "interactive":
        codes.append(common.non_interactive_code(attended))
    if klass not in ("local", "local_undeclared") and not hook_confirmed:
        codes.append("HOOK_NOT_CONFIRMED")
    return reasons.book().sort(codes)


def effective_env(env):
    """netpolicy に渡す環境（区分を実際に扱う区分に置き換えた写し）"""
    klass = env_class(env)
    copy = dict(env)
    copy["class"] = klass if klass in ("local", "staging") else ("local" if klass == "local_undeclared" else "production")
    return copy


def check_destination(scope_doc, env_id, url, method, resolver, production_addresses=(), phase="send"):
    """probe が送る前に呼ぶ範囲の判定（netpolicy.Decision）。資産区分・環境区分を netpolicy の判定の前に見る"""
    if not isinstance(scope_doc, dict):
        return netpolicy.Decision(False, "OUT_OF_SCOPE", "scope_missing")
    if scope_doc.get("asset_class") == "customer":
        return netpolicy.Decision(False, "CUSTOMER_DYNAMIC_UNSUPPORTED", "customer")
    env = env_by_id(scope_doc, env_id)
    if env is None:
        return netpolicy.Decision(False, "NO_ENV", "env_missing")
    if schema.validate(env, ENV_SPEC):
        return netpolicy.Decision(False, "OUT_OF_SCOPE", "env_invalid")
    klass = env_class(env)
    if klass == "production":
        return netpolicy.Decision(False, "PROD_UNSUPPORTED", "env_production")
    if klass == "local_undeclared" and phase == "send":
        return netpolicy.Decision(False, "NOT_APPROVED", "local_undeclared")
    return netpolicy.decide(url, method, effective_env(env), scope_doc.get("production_hosts"), resolver, production_addresses)


# ---- 所有確認のトークン（5.2。置き場所は netpolicy.OWNERSHIP_PATH）----


def token_lines(host, env_id, issued, expires, nonce):
    return ["host=" + host, "env=" + env_id, "issued=" + issued, "expires=" + expires, "nonce=" + nonce]


def verify_token_response(status, body, host, env_id, nonce_sha256, today):
    """各実行の最初の GET 1 件の照合（None なら有効。ほかは細目の符号）。リダイレクトは追わず無効とする"""
    if isinstance(status, int) and 300 <= status < 400:
        return "redirect"
    if status != 200 or not isinstance(body, (bytes, bytearray)):
        return "fetch_failed"
    if len(body) > TOKEN_MAX_BYTES:
        return "too_large"
    if bytes(body).startswith(b"\xef\xbb\xbf"):
        return "encoding"
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        return "encoding"
    lines = [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    values = {}
    for line in lines:
        key, sep, value = line.partition("=")
        if not sep or key not in ("host", "env", "issued", "expires", "nonce") or key in values:
            return "form"
        values[key] = value
    if len(values) != 5:
        return "form"
    if values["host"] != host:
        return "host_mismatch"
    if values["env"] != env_id:
        return "env_mismatch"
    if not schema.is_nonce(values["nonce"]) or jsonio.sha256_hex(values["nonce"]) != nonce_sha256:
        return "nonce_mismatch"
    try:
        issued = jsonio.parse_date(values["issued"])
        expires = jsonio.parse_date(values["expires"])
    except jsonio.JsonError:
        return "date_form"
    if expires < issued:
        return "date_form"
    if issued > today:
        return "not_yet_valid"
    if today > expires:
        return "expired"
    if (expires - issued).days > TOKEN_MAX_DAYS:
        return "too_long"
    return None


# ---- 承認の束縛（SC-7 の R-3・AC-08）----


def plan_hashes(plan):
    """計画の plan_hash と変種の plan_hash（計算し直して記録と一致するものだけ）。一致しなければ空"""
    if not isinstance(plan, dict) or not schema.matches(schema.PLAN_HASH, plan.get("plan_hash")):
        return []
    try:
        if common.plan_digest(plan) != plan["plan_hash"]:
            return []
        hashes = [plan["plan_hash"]]
        for variant in plan.get("variants") or []:
            if common.variant_digest(plan, variant) != variant.get("plan_hash"):
                return []
            hashes.append(variant["plan_hash"])
    except (TypeError, ValueError, KeyError, AttributeError):
        return []
    return hashes


def check_approval(approval, plan, run_id, target_key, now, plan_hash=None):
    """承認の記録が今の計画ダイジェストを指し、使い捨てで、計画の作成より後に作られた新しいもの（600 秒以内）か。
    (真偽, 細目)。「計画より後」は created_at が plan.created_at より厳密に後（ミリ秒まで同じ時刻は後とみなさない。
    同じ中身で作り直した計画は plan_hash が同じなので、作り直しの前の承認を通さない側に倒す）。記録の真正さは確かめられない（X）"""
    if approval is None:
        return False, "missing"
    if schema.validate(approval, APPROVAL_SPEC):
        return False, "invalid"
    if approval["run_id"] != run_id:
        return False, "other_run"
    if not isinstance(plan, dict):
        return False, "plan_missing"
    if plan.get("run_id") != run_id:
        return False, "other_run"
    if plan.get("target_key") != target_key:
        return False, "other_target"
    hashes = plan_hashes(plan)
    if not hashes:
        return False, "plan_tampered"
    if approval["plan_hash"] not in hashes or (plan_hash is not None and plan_hash != approval["plan_hash"]):
        return False, "plan_mismatch"
    if approval["used_at"] is not None:
        return False, "used"
    try:
        created = jsonio.parse_iso_utc(approval["created_at"])
        expires = jsonio.parse_iso_utc(approval["expires_at"])
        planned = jsonio.parse_iso_utc(plan.get("created_at"))
    except jsonio.JsonError:
        return False, "invalid"
    if expires != created + timedelta(seconds=APPROVAL_TTL_S):
        return False, "invalid"
    if created <= planned:
        return False, "before_plan"
    if (created - planned).total_seconds() > APPROVAL_TTL_S:
        return False, "stale"
    if now < created:
        return False, "future"
    if now > expires:
        return False, "expired"
    return True, None


def load_plan_and_approval(deps, state, run_id):
    """登録簿と照合した plan.json と approval.json（どちらも照合に通ったものだけ）"""
    loc = common.location(deps, state)
    plan, plan_status = common.read_registered(deps, loc, common.run_rel(run_id, "plan.json"))
    approval, approval_status = common.read_registered(deps, loc, common.run_rel(run_id, "approval.json"))
    return loc, plan, plan_status, approval, approval_status


def rerun_pending(deps, state, run_doc=None):
    """この実行で ② の前に確かめる差分（rerun の質問）がまだ答えられていなければ、その差分の並び（空なら無い）"""
    scope_doc, _status, loc = load_scope(deps, state)
    if scope_doc is None:
        return []
    run_doc = common.load_run_doc(deps, state["run_id"]) if run_doc is None else run_doc
    if run_doc["notes"].get("rerun_confirmed_at"):
        return []
    consent_doc, _consent_status = consent_mod.load_consent(deps, loc)
    return [diff for diff in scope_diffs(deps, state, scope_doc, consent_doc, common.today(deps)) if diff["kind"] in RERUN_KINDS]


def _permission(ok, code=None, others=(), basis=None, detail=None):
    return {"ok": bool(ok), "code": code, "others": list(others), "basis": basis, "detail": detail}


def run_permission(deps, state, run_id, stage):
    """診断の仕事を進めてよいか（inventory の B15・B16・B18 が呼ぶ）。
    stage="inventory"（B15・B18。② の承認より前に走る）: 対話は ① の区分が決まり、顧客はこの実行の承諾の入力（B09 を通った
    もの）か記録した承諾が開始の条件を満たすこと。stage="work"（B16）: 加えて、この実行の承認（approval.json）が登録簿と一致し、
    今の計画の plan_hash（か変種の値）を指していること。非対話はどちらも承認記録つきの scope（scope.confirmed）と、顧客は記録した
    承諾の開始の条件。戻り値: {ok, code, others, basis（this_run・confirmed_scope）, detail}"""
    if stage not in ("inventory", "work"):
        raise ValueError("stage は inventory か work")
    today = common.today(deps)
    # inventory（B15・B16・B17）は window.load_state で読むので、ここで attended_bound の根拠を照らし直す（12 の 3.2.2 の 6）
    state = common.checked_attended(deps, state)
    provisional = common.provisional_stage(state)
    if provisional is not None:
        # 確認中（結び付く前・照らし直しに落ちた後）は、承認記録つきの範囲の根拠を使わせない（B05 は確認中を対話の形で評価した）
        return _permission(False, "MODE_UNDETERMINED", detail="provisional_" + provisional)
    cowork = common.is_cowork(state, deps)
    scope_doc, scope_status, loc = load_scope(deps, state)
    consent_doc, _consent_status = consent_mod.load_consent(deps, loc)
    if common.attended_value(state) != "interactive":
        if cowork:
            # K1（LD-126 の (2)）: Cowork の非対話は登録した範囲を根拠にしない（B05 も SCOPE_UNCONFIRMED で止める）
            return _permission(False, "SCOPE_UNCONFIRMED", detail="cowork_rebind")
        if scope_doc is None or scope_doc["confirmed"] is None:
            return _permission(False, "SCOPE_UNCONFIRMED", detail="scope_" + (scope_status if scope_doc is None else "unconfirmed"))
        codes = consent_mod.gate_codes(scope_doc["asset_class"], consent_doc, today, "static")
        if codes:
            return _permission(False, codes[0], codes[1:], detail="consent")
        return _permission(True, basis="confirmed_scope")
    run_doc = common.load_run_doc(deps, run_id)
    pending = run_doc.get("asset") if isinstance(run_doc.get("asset"), dict) else {}
    if cowork:
        # K1: Cowork の資産区分は、この実行で結び付いた ① だけ（登録簿の値に戻らない）
        bound = common.bound_asset(deps, state, run_doc)
        asset_class = bound["class"] if bound else None
    else:
        asset_class = pending.get("class") or (scope_doc["asset_class"] if scope_doc else None)
    if asset_class not in ASSET_CLASSES:
        return _permission(False, "ASSET_CLASS_UNKNOWN", detail="asset_not_answered")
    consent_input = run_doc.get("consent_input") if isinstance(run_doc.get("consent_input"), dict) else None
    if asset_class == "customer" and stage == "inventory" and consent_input is not None and consent_input.get("kind") == "customer":
        # ② より前（B15）: 初めての顧客は承諾を ② の承認のときに記録するので、この実行の入力（B09 を通ったもの）の期間で見る
        try:
            inside = jsonio.parse_date(consent_input["start"]) <= today <= jsonio.parse_date(consent_input["end"])
        except (KeyError, jsonio.JsonError):
            inside = False
        if not inside:
            return _permission(False, "CONSENT_EXPIRED", detail="consent_input_period")
    elif asset_class == "customer":
        # ② の後（B16・B17）と、入力の無い実行は、記録した承諾が開始の条件（静的）を満たすこと
        codes = consent_mod.gate_codes("customer", consent_doc, today, "static")
        if codes:
            return _permission(False, codes[0], codes[1:], detail="consent")
    if stage == "inventory":
        return _permission(True, basis="this_run")
    _loc, plan, plan_status, approval, approval_status = load_plan_and_approval(deps, state, run_id)
    if plan_status != registry.FILE_OK or approval_status != registry.FILE_OK:
        return _permission(False, "NOT_APPROVED", detail="approval_" + (approval_status if plan_status == registry.FILE_OK else "plan_" + plan_status))
    if schema.validate(approval, APPROVAL_SPEC) or approval["run_id"] != run_id or approval["plan_hash"] not in plan_hashes(plan):
        return _permission(False, "NOT_APPROVED", detail="approval_plan_mismatch")
    try:
        after_plan = jsonio.parse_iso_utc(approval["created_at"]) > jsonio.parse_iso_utc(plan.get("created_at"))
    except jsonio.JsonError:
        after_plan = False
    if not after_plan:
        # 計画より厳密に後（ミリ秒まで同じ時刻は後とみなさない。check_approval と同じ）。600 秒の期限と used_at は
        # probe（動的確認）用なので見ない。静的の仕事は承認から 10 分を超えて続くため
        return _permission(False, "NOT_APPROVED", detail="approval_before_plan")
    return _permission(True, basis="this_run")


def consume_approval(deps, state, run_id, plan_hash):
    """probe が送る前に呼ぶ: 承認を照合し、使った時刻を書いて登録し直す（使い捨て）。(真偽, 細目, 承認)"""
    loc, plan, _plan_status, approval, approval_status = load_plan_and_approval(deps, state, run_id)
    if approval_status != registry.FILE_OK:
        return False, "missing" if approval_status == registry.FILE_MISSING else "unverified", None
    ok, detail = check_approval(approval, plan, run_id, state.get("target_key"), deps.now(), plan_hash)
    if not ok:
        return False, detail, approval
    approval = dict(approval)
    approval["used_at"] = common.now_iso(deps)
    common.write_registered(deps, loc, common.run_rel(run_id, "approval.json"), "approval", approval, run_id)
    return True, None, approval


# ---- B07 scope show ----

_ASSET_LABELS = {"self": "自分または自社", "company": "自分または自社", "customer": "受託開発先の顧客"}
_CLASS_LABELS = {"local": "ローカル", "local_undeclared": "ローカル（申告の前）", "staging": "検証環境", "production": "本番相当"}
ENV_CONSENT_LINE = "動的環境 %s（検証環境）の承諾の記録が%s。次の入力要求で承諾を入力してください（計画の承認のときに記録します）"
_ENV_CONSENT_REASONS = {"NO_ENV": "ありません", "CONSENT_EXPIRED": "期間の外です", "CONSENT_SCOPE": "動的確認を含みません"}


def scope_diffs(deps, state, scope_doc, consent_doc, today):
    """再実行の差分（新しい remote・Claude 設定の変更・期限切れの承諾や回答）。受容ファイルの変更は acceptance check が見る"""
    diffs = []
    if scope_doc is None:
        return diffs
    _current, _recorded, difference = remote_state(deps, state, scope_doc)
    if difference == "changed":
        diffs.append({"kind": "remote_changed", "detail": None})
    elif difference == "unknown":
        # 読めないリモートは rerun を求めず、計画本文と差分の一覧に出す（非対話は B05 が止める）
        diffs.append({"kind": "remote_unknown", "detail": None})
    preflight, _digest, _why = common.read_tmp_json(deps, state["run_id"], "preflight.json", max_bytes=8 * 1024 * 1024)
    if isinstance(preflight, dict) and isinstance(preflight.get("baseline_status"), str) and preflight["baseline_status"] == "changed":
        diffs.append({"kind": "config_changed", "detail": None})
    if scope_doc["asset_class"] == "customer":
        expiry = consent_mod.period_state(consent_doc, today)
        if expiry is not None:
            diffs.append({"kind": "consent_" + expiry, "detail": None})
    for env in scope_doc["environments"]:
        try:
            if today > jsonio.parse_date(env["answers_valid_until"]):
                diffs.append({"kind": "answers_expired", "detail": env["env_id"]})
        except jsonio.JsonError:
            diffs.append({"kind": "answers_expired", "detail": env["env_id"]})
    return diffs


def answers_valid(env, today):
    """環境の回答（環境の条件・所有確認の手段など）が期限内か（answers_valid_until が日付として読めて、今日がその日以前）"""
    try:
        return today <= jsonio.parse_date(env.get("answers_valid_until"))
    except jsonio.JsonError:
        return False


def retest_env(scope_doc, today):
    """retest の動的な再確認に使う環境（LD-58 の (3)）: 回答の期限内の環境のうち最新の登録（environments の並びの最後。
    登録は末尾に足し、環境は消さない）。区分では絞らない（本番相当なら計画の段で PROD_UNSUPPORTED）。無ければ None で、
    B07 が step=env で登録を求める。ledger/judge.py の choose_env も同じ関数を使い、B07 の判定と食い違わせない"""
    envs = [env for env in (scope_doc or {}).get("environments") or [] if isinstance(env, dict)]
    for env in reversed(envs):
        if answers_valid(env, today):
            return env
    return None


def env_consent_needed(scope_doc, consent_doc, today):
    """retest で使う環境が検証環境（staging）で、自身・自社の検証環境の承諾の記録が無い・期限切れなどで足りないか
    （LD-58 の (4)。local は承諾が要らず、本番相当は 0.1.0 で送らないので求めない）"""
    if scope_doc is None or scope_doc["asset_class"] not in ("self", "company"):
        return False
    env = retest_env(scope_doc, today)
    return env is not None and env_class(env) == "staging" and bool(consent_mod.env_consent_codes(consent_doc, today))


def required_steps(state, scope_status, scope_doc, consent_ok, diffs, today=None, consent_doc=None, deps=None):
    """この実行で要る質問の場面（5.5 の step）と、承諾の入力要求が要るか。retest は、回答の期限内の環境（retest_env）が
    無ければ step=env、使う環境の検証環境の承諾が足りなければ承諾の入力要求（B24 の前に入力し、計画の承認で記録する）。
    deps は Cowork の基点の種類の判定（scope.surface_of）に使う"""
    args = state.get("args") if isinstance(state.get("args"), dict) else {}
    if args.get("report_only"):
        return [], False
    steps = []
    customer = scope_doc is not None and scope_doc["asset_class"] == "customer"
    if state.get("mode") == "retest":
        if scope_status != registry.FILE_OK:
            return ["asset"], False
        if common.rebind_required(state, deps):
            # K1（LD-126 の (2)）: Cowork の retest も、この実行で結び付いた ① の後でだけ登録した範囲を使う。動的確認をしない（U12）
            # ので、動的環境の登録と検証環境の承諾は求めない。顧客は記録した承諾が開始の条件を満たすこと（今のまま）
            return ["asset", "retest"], customer and not consent_ok
        if today is None or retest_env(scope_doc, today) is None:
            steps.append("env")
        steps.append("retest")
        if customer:
            return steps, not consent_ok
        return steps, today is not None and "env" not in steps and env_consent_needed(scope_doc, consent_doc, today)
    if scope_status != registry.FILE_OK:
        steps.append("asset")
    elif common.rebind_required(state, deps):
        # K1（Cowork。LD-126 の (2)）と確認中（最初の質問は ①。12 の 3.2.2 の 9）: 登録した範囲を使う前に ① を求める。
        # 前回からの差分の問は ① の呼び出しに入る（scope/ask.py。質問の回数の上限の内）
        steps.append("asset")
    elif [diff for diff in diffs if diff["kind"] in RERUN_KINDS]:
        steps.append("rerun")
    steps.append("approve")
    return steps, customer and not consent_ok


def show(deps, run_id):
    state = common.load_state(deps, run_id)
    common.require_target(state)
    loc = common.location(deps, state)
    scope_doc, scope_status, loc = load_scope(deps, state, loc)
    today = common.today(deps)
    consent_doc, consent_status = consent_mod.load_consent(deps, loc)
    consent_ok = consent_doc is not None and not consent_mod.gate_codes(
        scope_doc["asset_class"] if scope_doc else None, consent_doc, today, "static"
    )
    diffs = scope_diffs(deps, state, scope_doc, consent_doc, today) if scope_doc else []
    steps, need_consent = required_steps(state, scope_status, scope_doc, consent_ok, diffs, today, consent_doc, deps)
    attended = common.attended_value(state)
    # 質問を出してよいか（対話か、確認中で最初の質問の前。12 の 3.2.2 の 3）。承諾の入力要求は対話に上がった後だけ
    asking = common.may_ask(state)
    display = []
    summary = None
    if scope_doc is None:
        display.append("範囲: 未登録（この対象の範囲の記録はまだありません）" if scope_status == registry.FILE_MISSING else "範囲: 記録が登録簿と一致しないため使いません（未確認）")
    else:
        envs = [{"env_id": env["env_id"], "class": env_class(env), "base_url": env["base_urls"][0]} for env in scope_doc["environments"]]
        summary = {
            "asset_class": scope_doc["asset_class"],
            "customer": scope_doc["customer"]["name"] if scope_doc["customer"] else None,
            "confirmed": scope_doc["confirmed"] is not None,
            "environments": envs,
            "production_hosts": len(scope_doc["production_hosts"]),
            "intel_preapproval": scope_doc["intel_preapproval"]["destinations"] if scope_doc["intel_preapproval"] else [],
            "config_baseline": scope_doc["config_baseline"] is not None,
        }
        line = "範囲: 区分 %s" % _ASSET_LABELS[scope_doc["asset_class"]]
        if scope_doc["customer"]:
            line += "・顧客 %s" % scope_doc["customer"]["name"]
            line += "・承諾 " + consent_mod.period_text(consent_doc, today)
        line += "・動的環境 %d 件・確認 %s" % (len(envs), "済み" if scope_doc["confirmed"] else "未")
        display.append(line)
        for env in envs:
            display.append("  %s: %s（%s）" % (env["env_id"], env["base_url"], _CLASS_LABELS[env["class"]]))
    if diffs:
        display.append("前回からの差分: " + "・".join(sorted(set(diff["kind"] for diff in diffs))))
    env_consent = None
    if need_consent and scope_doc is not None and scope_doc["asset_class"] != "customer":
        # retest で使う検証環境の承諾が足りない（LD-58 の (4)）。入力は B24 の前、記録は計画の承認のとき
        env_consent = {"env_id": retest_env(scope_doc, today)["env_id"], "codes": consent_mod.env_consent_codes(consent_doc, today)}
        if attended == "interactive":
            display.append(ENV_CONSENT_LINE % (env_consent["env_id"], _ENV_CONSENT_REASONS.get(env_consent["codes"][0], "足りません")))
    if not asking:
        steps = []
    entry = common.entry_spelling(deps, run_id)
    next_steps = []
    if need_consent and attended == "interactive" and "asset" not in steps:
        next_steps.append(output.bash_next(entry, "consent template --run " + run_id))
    elif steps and steps[0] in ("asset", "rerun", "env"):
        next_steps.append(output.bash_next(entry, "ask make --run %s --step %s" % (run_id, steps[0])))
    data = {
        "scope_status": scope_status,
        "consent_status": consent_status,
        "summary": summary,
        "diffs": diffs,
        "steps": steps,
        "need_consent": bool(need_consent),
        "env_consent": env_consent,
        # 利用者の手順（skill）が質問を出すかを決める値（質問を出せる確認中は interactive。scope.flow_attended）
        "attended": common.flow_attended(state),
        # 登録した範囲でも ① を先に求める実行（Cowork の audit と retest・確認中の audit。scope.rebind_required）。retest の手順は、
        # これが真のときの ask make --step asset を手順の中として扱う（範囲が未登録の asset と見分ける）
        "rebind": common.rebind_required(state, deps),
        "target_dir": loc.target_dir if loc is not None else None,
    }
    return output.envelope("scope show", run_id, 0, display=display, next_=next_steps, data=data)


# ---- B10 scope token ----


def token(deps, run_id, env_id):
    cmd = "scope token"
    state = common.load_state(deps, run_id)
    # 所有確認のトークンは範囲（scope.json）を変える。対象を読む段の後は、状態と登録簿を変えずに止める（LD-85）
    refused = consent_mod.scope_change_refusal(cmd, run_id, state)
    if refused is not None:
        return refused
    scope_doc, scope_status, loc = load_scope(deps, state)
    if scope_doc is None:
        return output.envelope(cmd, run_id, 0, reasons=["NO_ENV"], display=["範囲が未登録のため、所有確認のトークンを作りません"], data={"issued": False})
    if scope_doc["asset_class"] == "customer":
        display = [fixedtext.get("FT-M.customer")]
        return output.envelope(cmd, run_id, 0, reasons=["CUSTOMER_DYNAMIC_UNSUPPORTED"], display=display, data={"issued": False})
    env = env_by_id(scope_doc, env_id)
    if env is None:
        return output.envelope(cmd, run_id, 0, reasons=["NO_ENV"], display=["その動的環境は登録されていません: " + env_id], data={"issued": False})
    if address_class_of(env) != "global":
        display = ["この環境は公開アドレスではないため、所有確認のトークンは要りません"]
        return output.envelope(cmd, run_id, 0, display=display, data={"issued": False, "env_id": env_id})
    target = netpolicy.parse_url(env["base_urls"][0])
    today = common.today(deps)
    issued = today.isoformat()
    expires = (today + timedelta(days=TOKEN_MAX_DAYS)).isoformat()
    nonce = deps.token_hex(16)
    if not schema.is_nonce(nonce):
        raise BBError("トークンの乱数を作れません", exit_code=1)
    env["ownership"] = {
        "method": "well_known",
        "token": {"issued": issued, "expires": expires, "nonce_sha256": jsonio.sha256_hex(nonce)},
        "verified_at": None,
    }
    save_scope(deps, loc, scope_doc, run_id)
    lines = token_lines(target.host, env_id, issued, expires, nonce)
    roots = paths.roots(deps)
    token_file = os.path.join(paths.tmp_dir(deps, run_id), "ownership-token-%s.txt" % env_id)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    safe_io.write_text(token_file, "\n".join(lines) + "\n", roots)
    place = target.origin() + netpolicy.OWNERSHIP_PATH
    display = ["所有確認のトークンを、次の場所に置いてください（ドメインの管理を確認するためのもので、承諾の代わりではありません）: " + place]
    display.extend(lines)
    display.append("中身の写し: " + safe_io.to_slash(token_file))
    data = {"issued": True, "env_id": env_id, "url": place, "issued_on": issued, "expires_on": expires, "token_file": safe_io.to_slash(token_file)}
    return output.envelope(cmd, run_id, 0, display=display, data=data)


# ---- 入口（entry/dispatch の module_main が呼ぶ。argv は REST の語の並び）----


def main(argv, deps=None):
    """B07 `scope show --run <R>`・B10 `scope token --run <R> --env <E>`"""
    deps = deps_mod.ensure(deps)
    argv = list(argv)
    if argv[:2] == ["scope", "show"]:
        values = common.parse_argv(argv, ["scope", "show"], [("--run", schema.RUN_ID)])
        return output.emit(show(deps, values["--run"]))
    if argv[:2] == ["scope", "token"]:
        values = common.parse_argv(argv, ["scope", "token"], [("--run", schema.RUN_ID), ("--env", schema.ENV_ID)])
        return output.emit(token(deps, values["--run"], values["--env"]))
    raise common.UsageError("scope show / scope token の形")
