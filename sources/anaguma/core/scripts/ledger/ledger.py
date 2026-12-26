# 指摘台帳の唯一の書き手（B20・B22）
# - 台帳: {対象フォルダ}/ledger.jsonl（1 行 = seq・prev・ts・run_id・op・finding。今の状態は finding_id ごとの最後の行）。
#   連鎖の末尾は登録簿に記録し、読むたびに全体の連鎖と行の形・遷移を確かめる（不一致は検査不能。終了コード 12）
# - B20 `ledger ingest --run <R> --inbox <I>`: inbox のエージェントの応答の最後の ```json ブロックだけを取り出して検査する。
#   ID（観点・規則・勧告・候補）は packet の一覧の中だけ（一覧外は blocked）。引用は対象の内容と照合し（CRLF・BOM・Shift-JIS・
#   UTF-16・Unicode の正規化・巨大・バイナリ）、一致しなければ未検証として取り込まない。行番号・CWE などの ID・版・数値は
#   スクリプトが引用の位置・知識資産・照会の結果から入れる（LLM の値を使わない）。文章の欄はマスクしてから入れる
# - 不正な出力（取り出せない・形が違う）は packet ごとに 1 回だけ再発行（B17）を促し、2 回目も不正なら blocked
# - 受ける inbox: 今待っている packet（作業の状態 tmp/work.json で発行済み・実行記録に取り込みの終わり
#   〔ok か blocked〕が無い）の、今の試行の inbox（out-<P>.txt。B17 の再発行は out-<P>-retry.txt）だけを 1 回だけ受ける
#   （判定は inventory/work.py の ingest_gate）。受けない inbox は、作業の状態・台帳・実行記録（不正の記録を含む）・検証キューを
#   変えない。無害な重複と遅れた知らせ（取り込み済み〔同じ packet の 2 回目の知らせ〕・今の試行でない inbox・不正と記録した試行の
#   2 回目。SOFT_REFUSALS）は、終了コード 0・data.status refused で、next に今の待ち（待っている packet の Write と ledger ingest）
#   か B16 を出す（1 つの packet の扱いで済む失敗で、実行全体を終わらせない）。未発行・名前の形の外・
#   報告書（report_rendered）の後・上限で「未完了」にした packet は、使い方の誤り（終了コード 2。IngestRefused。理由コードは
#   足さない。B03 の 2 回目と同じ扱い）で止める
# - packet は inventory/work.py の bb.packet/1（viewpoint_ids・rule_ids・advisory_ids・candidate_ids・target_refs・candidates・
#   packages・targets）。inbox は out-<P>.txt（再発行は out-<P>-retry.txt）。取り込みで指摘になったものは、
#   finding-verifier に回す検証キュー（作業フォルダの tmp/verify-queue.json。bb.verify-queue/1。B16 が読む）に足す
# - 観点ごとの判定（網羅の閉包の材料）は実行記録の event（ledger_ingest の coverage）に残す（coverage.merge_records で読む）
# - B22 `retest select --run <R>`: retest の対象を選び（受容済み・誤検知・修正確認済みは対象外と警告）、修正確認待ちにする
# - 判定に効く書き込みは状態の写像表（25 セル）と遷移の表で検査し、不整合は取り込まない。判定不能は状態を進めない
#
# ほかのモジュールが使う関数（報告書・NSM・受容・retest の判定）:
#   load(deps, ctx) → {status, problems, rows, count, findings, order, by_fingerprint}
#   current_findings(deps, run_id) → (ctx, view)
#   mask_text(text) → (マスク後の文, 検出の並び)   ※ secret-patterns.json・pii-patterns.json の既知の形式だけ
#   decode_bytes(data)・locate_quote(text, quote, near_line)・read_target_text(ctx, rel)
#   commit(deps, ctx, make_changes)（judge.py の回帰結果の書き込み。make_changes(findings) → [(op, finding, by)]）
#   record_regressions(deps, ctx, results)・apply_suppressions(deps, ctx, effective, today)・select_for_retest(deps, ctx, state)
#
# finding の欄は、指摘の基本の欄に、エージェントの検査の記録 analysis（rationale・検証した経路の所在）と finding-verifier の
# 検査の記録 verification を足した（報告書の根拠と不確実性の欄に使う）。
# 任意の欄 dynamic_hint は動的な再確認の手掛かり（B24 が要求を作る）で、形が合わない hint は欄だけを捨てて
# 取り込みの記録（hints_dropped）に残す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import re

from core import BBError, jsonio, knowledge, names, output, outputs, paths, registry, safe_io, schema, window
from core import deps as deps_mod
from inventory import work as work_mod
from ledger import coverage, fingerprint, severity, state_map
from runlog import run_log

LEDGER_NAME = "ledger.jsonl"
OPS = ("create", "update", "transition", "regression", "suppress", "withdraw")
AREAS = ("static", "config", "deps")
AGENT_AREAS = {"static-reviewer": "static", "config-auditor": "config", "dependency-analyst": "deps"}
VERIFIER = "finding-verifier"
AGENTS = tuple(sorted(AGENT_AREAS)) + (VERIFIER,)
CONFIDENCE_LEVELS = ("tentative", "firm", "confirmed")
_CONFIDENCE_RANK = {"tentative": 0, "firm": 1, "confirmed": 2}
CEILING_LEVELS = {"推定": "tentative", "追跡済み": "firm", "再現済み": "confirmed", "判定不能": "tentative"}
BY = ("audit", "verifier", "retest_select", "regression", "acceptance", "acceptance_removed", "expiry", "redetect")
VERDICTS = ("finding", "clean", "blocked", "not_applicable", "out_of_scope")
DECISIONS = ("confirm", "withdraw", "downgrade", "needs_human")
GATE_VALUES = ("pass", "fail", "unknown", "n_a")
GATES = ("q1", "q2", "q3", "q4", "q5", "q6", "q7")
EXPOSURES = severity.EXPOSURES
DATA_CLASSES = severity.DATA_CLASSES

INBOX_MAX_BYTES = 4 * 1024 * 1024
FILE_MAX_BYTES = 2 * 1024 * 1024
PACKET_MAX_BYTES = 16 * 1024 * 1024
INTEL_MAX_BYTES = 256 * 1024 * 1024
QUOTE_MAX_LINES = 20
QUOTE_MAX_CHARS = 64 * 1024
SNIPPET_MAX_BYTES = 2048
TEXT_MAX_CHARS = 8000
NOTE_MAX_CHARS = 2000
TITLE_MAX_CHARS = 300
MAX_ITEMS = 500
MAX_DATAFLOW = 20
MAX_REJECTED_IN_DATA = 50
INTEL_RESULTS_FILE = "intel-results.json"  # intel/intel_net.py の RESULTS_FILE（B19 の結果。作業フォルダの tmp/）
INTEL_RESULTS_SCHEMA = "bb.intel-results/1"
VERIFY_QUEUE_FILE = "verify-queue.json"  # inventory/work.py の VERIFY_QUEUE_FILE（B16 が finding-verifier の packet を作る）
VERIFY_QUEUE_SCHEMA = "bb.verify-queue/1"
MASK_PREFIX = "［伏せた値"
PII_PREFIX = "［個人情報"
CARD_PREFIX = "［カード番号"
# 文章の欄から除く見えない文字（双方向の制御・ゼロ幅・語の結合子・BOM。報告書の表示の偽装を防ぐ）
_HIDDEN = frozenset(
    [chr(code) for code in range(0x202A, 0x202F)]
    + [chr(code) for code in range(0x2066, 0x206A)]
    + [chr(0x200B), chr(0x200C), chr(0x200D), chr(0x200E), chr(0x200F), chr(0x2060), chr(0x061C), chr(0xFEFF)]
)

_FENCE = re.compile(r"```json[ \t]*\n(.*?)\n[ \t]*```", re.S)
_CODE = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
_SHORT_ID = r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}"
_PATTERNS = {}


class LedgerError(BBError):
    def __init__(self, message, exit_code=1):
        BBError.__init__(self, message, exit_code=exit_code)


class IngestRefused(LedgerError):
    """B20 が受けない inbox のうち、使い方の誤り（終了コード 2）で止めるもの（未発行・名前の形の外・報告書の後・
    上限で「未完了」にした packet）。作業の状態・台帳・実行記録・検証キューを変えていない。data は {packet_id, status: refused,
    refused: 理由の符号（inventory/work.py の REFUSED_LABELS の鍵）, waiting: 今待っている packet}。無害な重複と遅れた知らせ
    （SOFT_REFUSALS）は、この例外でなく終了コード 0 の封筒にする"""

    def __init__(self, message, data):
        BBError.__init__(self, message, exit_code=2, data=data)


# ---- 数値の欄の形 ----


class _Number(schema.Spec):
    def check(self, value, path, errors):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(path + ": 数でない")


def _nullable_enum(values):
    return schema.Nullable(schema.Str(enum=values))


_ID_LIST = schema.Arr(schema.Str(min_len=1, max_len=128), max_items=64)
_TEXT = schema.Str(max_len=TEXT_MAX_CHARS * 2)
_PATH = schema.Str(min_len=1, max_len=1024)
_LINE = schema.Nullable(schema.Int(minimum=1))

CLASS = schema.Obj(
    required={
        "viewpoint_id": schema.Str(min_len=1, max_len=64),
        "rule_id": schema.Nullable(schema.Str(min_len=1, max_len=64)),
        "cwe": _ID_LIST,
        "owasp": _ID_LIST,
        "asvs": _ID_LIST,
        "ipa": _ID_LIST,
        "health_check": _ID_LIST,
    }
)
PACKAGE = schema.Obj(
    required={
        "ecosystem": schema.Str(min_len=1, max_len=64),
        "name": schema.Str(min_len=1, max_len=256),
        "version": schema.Str(min_len=1, max_len=64),
    }
)
LOCATION = schema.Obj(
    required={
        "kind": schema.Str(enum=("file", "config_key", "package")),
        "path": _PATH,
        "line_start": _LINE,
        "line_end": _LINE,
        "symbol": schema.Str(max_len=512),
        "config_key": schema.Nullable(schema.Str(min_len=1, max_len=512)),
        "package": schema.Nullable(PACKAGE),
    }
)
SNIPPET = schema.Nullable(
    schema.Obj(
        required={
            "evidence_id": schema.Str(pattern=schema.SHA256),
            "sha256": schema.Str(pattern=schema.SHA256),
            "bytes": schema.Int(minimum=0, maximum=SNIPPET_MAX_BYTES),
        }
    )
)
DETECTION = schema.Obj(
    required={
        "rule_id": schema.Nullable(schema.Str(min_len=1, max_len=64)),
        "class": schema.Str(min_len=1, max_len=64),
        "location": schema.Obj(required={"path": _PATH, "line_start": _LINE, "line_end": _LINE, "symbol": schema.Str(max_len=512)}),
        "fingerprint": schema.Str(pattern=schema.SHA256),
        "condition": schema.Obj(required={"kind": schema.Str(enum=("quote", "advisory"))}, extra=True),
    }
)
CONFIDENCE = schema.Obj(
    required={
        "level": schema.Str(enum=CONFIDENCE_LEVELS),
        "basis": schema.Str(min_len=1, max_len=64),
        "history": schema.Arr(
            schema.Obj(
                required={
                    "level": schema.Str(enum=CONFIDENCE_LEVELS),
                    "at": schema.Time(),
                    "run_id": schema.Str(pattern=schema.RUN_ID),
                    "reason": schema.Str(min_len=1, max_len=64),
                }
            ),
            min_items=1,
        ),
    }
)
SEVERITY = schema.Obj(
    required={
        "level": schema.Str(enum=severity.ALL_LEVELS),
        "source": schema.Str(enum=severity.SOURCES),
        "basis": schema.Obj(
            required={
                "base_risk": _nullable_enum(severity.BASE_RISKS),
                "exposure": _nullable_enum(EXPOSURES),
                "data_class": _nullable_enum(DATA_CLASSES),
                "row_id": schema.Nullable(schema.Str(min_len=1, max_len=64)),
                "assumed_strict": schema.Arr(schema.Str(enum=("exposure", "data_class")), max_items=2),
                "label_source": schema.Nullable(schema.Str(min_len=1, max_len=128)),
            }
        ),
        "raised_by": schema.Arr(schema.Str(enum=("kev", "epss")), max_items=2),
    }
)
STATE = schema.Obj(
    required={
        "value": schema.Str(enum=state_map.STATES),
        "since": schema.Time(),
        "history": schema.Arr(
            schema.Obj(
                required={
                    "value": schema.Str(enum=state_map.STATES),
                    "at": schema.Time(),
                    "run_id": schema.Str(pattern=schema.RUN_ID),
                    "by": schema.Str(enum=BY),
                }
            ),
            min_items=1,
        ),
    }
)
LAST_REGRESSION = schema.Nullable(
    schema.Obj(
        required={
            "result": schema.Str(enum=state_map.REGRESSION_RESULTS),
            "k": schema.Nullable(schema.Int(minimum=0)),
            "n": schema.Nullable(schema.Int(minimum=0)),
            "at": schema.Time(),
            "run_id": schema.Str(pattern=schema.RUN_ID),
            "version_check": _nullable_enum(("verified", "declared", "unverifiable")),
            "range": _nullable_enum(("static_only", "local", "staging")),
            "reasons": schema.Arr(schema.Str(pattern=_CODE.pattern), max_items=40),
            "confidence": _nullable_enum(CONFIDENCE_LEVELS),
            "static_outlook": schema.Nullable(schema.Const("likely_resolved")),
        }
    )
)
REMEDIATION = schema.Obj(required={"diff": _TEXT, "root_fix": _TEXT, "mitigation": _TEXT, "regression_test": _TEXT})
SUPPRESSION = schema.Nullable(
    schema.Obj(
        required={
            "kind": schema.Str(enum=("accepted", "false_positive")),
            "reason": schema.Str(min_len=1, max_len=TEXT_MAX_CHARS),
            "approver_role": schema.Str(min_len=1, max_len=TEXT_MAX_CHARS),
            "expires": schema.Nullable(schema.Date()),
            "fingerprint": schema.Str(pattern=schema.SHA256),
            "source_sha256": schema.Str(pattern=schema.SHA256),
            "confirmed_at": schema.Time(),
        }
    )
)
SOURCE = schema.Nullable(
    schema.Obj(
        required={
            "advisory_id": schema.Str(pattern=_SHORT_ID),
            "aliases": schema.Arr(schema.Str(pattern=_SHORT_ID), max_items=64),
            "withdrawn": schema.Bool(),
            "cvss": schema.Arr(
                schema.Obj(
                    required={
                        "version": schema.Nullable(schema.Str(min_len=1, max_len=16)),
                        "vector": schema.Str(min_len=1, max_len=512),
                        "score": schema.Nullable(_Number()),
                        "source": schema.Nullable(schema.Str(min_len=1, max_len=128)),
                        "fetched_at": schema.Nullable(schema.Str(min_len=1, max_len=64)),
                        "note": schema.Const(severity.CVSS_NOTE),
                    }
                ),
                max_items=8,
            ),
            "kev": schema.Nullable(
                schema.Obj(
                    required={
                        "listed": schema.Nullable(schema.Bool()),
                        "date_added": schema.Nullable(schema.Str(max_len=32)),
                        "due_date": schema.Nullable(schema.Str(max_len=32)),
                        "catalog_version": schema.Nullable(schema.Str(max_len=32)),
                    }
                )
            ),
            "epss": schema.Nullable(
                schema.Obj(required={"score": _Number(), "percentile": schema.Nullable(_Number()), "date": schema.Nullable(schema.Str(max_len=32))})
            ),
            "fetched_at": schema.Nullable(schema.Str(min_len=1, max_len=64)),
            "data_source": schema.Str(min_len=1, max_len=32),
        }
    )
)
_LOCATED = schema.Obj(required={"path": _PATH, "line_start": schema.Int(minimum=1), "line_end": schema.Int(minimum=1)})
ANALYSIS = schema.Nullable(
    schema.Obj(
        required={
            "agent": schema.Str(enum=AGENTS),
            "packet_id": schema.Str(pattern=schema.PACKET),
            "candidate_id": schema.Nullable(schema.Str(pattern=_SHORT_ID)),
            "rationale": _TEXT,
            "dataflow": schema.Arr(
                schema.Obj(required={"path": _PATH, "line_start": schema.Int(minimum=1), "line_end": schema.Int(minimum=1), "note": _TEXT}),
                max_items=MAX_DATAFLOW,
            ),
            "dataflow_unverified": schema.Int(minimum=0),
            "quote_occurrences": schema.Int(minimum=1),
        }
    )
)
VERIFICATION = schema.Nullable(
    schema.Obj(
        required={
            "decision": schema.Str(enum=DECISIONS),
            "requested": schema.Str(enum=DECISIONS),
            "gates": schema.Obj(required=dict((gate, schema.Str(enum=GATE_VALUES)) for gate in GATES)),
            "confidence": schema.Str(enum=("tentative", "firm")),
            "note": _TEXT,
            "evidence": schema.Arr(_LOCATED, max_items=MAX_DATAFLOW),
            "evidence_unverified": schema.Int(minimum=0),
            "at": schema.Time(),
            "run_id": schema.Str(pattern=schema.RUN_ID),
            "packet_id": schema.Str(pattern=schema.PACKET),
        }
    )
)
# 動的な再確認の手掛かり（static-reviewer・config-auditor の出力の任意の欄 dynamic_hint）。B24（ledger/judge.py）が
# 環境の base_urls と合わせて要求を作る。経路は base_url からの相対で / から始まり、メソッドは GET だけ。根拠の所在は
# 引用を対象の内容と照合した位置。形が合わないものは欄だけを捨てて記録する（指摘は取り込む）
# クラスは能動の 4 つ（param は入力値を送る名前）か、B24 が要求を作れる受動の 3 つ（値を送らず、route の応答を
# 観察する。param は DYN-P-COOKIE だけが観察する Cookie の名前を持て、ほかは null）。認可（DYN-A-AUTHZ）は要求を作らず、
# DYN-P-DIRLIST は判断の規則が無いので入れない。SQL 注入とパス・トラバーサルは動的に確かめない（static_only の
# STATIC-SQLI・STATIC-PATH）ので、その手掛かりは形の違う手掛かり（hint_shape）として捨てる
# 台帳に入れる hint には、記録した監査の run_id と、根拠のファイルの記録の時点のハッシュ（evidence.sha256）を持たせる
# （B24 はハッシュが変わった手掛かりから能動の要求を作らない。承認画面は run_id を出す）
HINT_ACTIVE_CLASSES = ("DYN-A-XSS-REFL", "DYN-A-REDIRECT", "DYN-A-HDRINJ", "DYN-A-ERROR")
HINT_PASSIVE_CLASSES = ("DYN-P-HEADERS", "DYN-P-COOKIE", "DYN-P-TLS")
HINT_CLASSES = HINT_ACTIVE_CLASSES + HINT_PASSIVE_CLASSES
HINT_NAMED_PASSIVE = ("DYN-P-COOKIE",)  # param に観察する名前（Cookie の名前）を持てる受動のクラス
HINT_CONFIG_ONLY = ("DYN-P-HEADERS",)  # 設定の指摘だけが持てるクラス（コードの指摘を関係の無い応答ヘッダで再現にしない）
HINT_ROUTE = r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?)?"
HINT_ROUTE_MAX = 256
HINT_PARAM = r"[A-Za-z_][A-Za-z0-9_.-]{0,63}"
# 根拠にしない引用（文書のファイルと、すべての行がコメントの引用）
HINT_DOC_SUFFIXES = (".md", ".markdown", ".rst", ".txt", ".adoc")
_HINT_COMMENT_LINE = re.compile(r"\s*(?:#|//|/\*|\*|<!--|--|;)")
# 受動の確認の観点の表（台帳と B24 の 1 か所）: 観点 → (確認クラス, メソッド, 判断の規則の ID)。
# 表に無い観点（VP-CFG-04・VP-TLS-01〜04 など）は確かめる中身を特定できないので、受動の手掛かりを台帳が捨てる
PASSIVE_RULES = {
    "VP-ASW-09": ("DYN-P-HEADERS", "GET", "frame_protection"),
    "VP-ASW-05": ("DYN-P-HEADERS", "GET", "csp_present"),
    "VP-ASW-04": ("DYN-P-COOKIE", "GET", "cookie_secure"),
    "VP-IPA20-07": ("DYN-P-TLS", "HEAD", "https_valid"),
}
# 判断の規則ごとに確かめる中身（probe の判断の規則と同じ。関係の無い Cookie・ヘッダで再現にしない）
PASSIVE_TARGETS = {
    "frame_protection": "応答ヘッダの X-Frame-Options（DENY・SAMEORIGIN）か Content-Security-Policy の frame-ancestors（2xx の応答だけ）",
    "csp_present": "応答ヘッダの Content-Security-Policy の有無（2xx の応答だけ）",
    "cookie_secure": "手掛かりの param の名前の Cookie の Secure 属性（https の応答だけ。名前が無い手掛かりは応答の Cookie）",
    "https_valid": "https の証明書の検証（信頼の連鎖とホスト名。probe の送信の検証が通ること）",
}
HINT_EVIDENCE = schema.Obj(
    required={"path": _PATH, "line_start": schema.Int(minimum=1), "line_end": schema.Int(minimum=1), "sha256": schema.Str(pattern=schema.SHA256)}
)
DYNAMIC_HINT = schema.Obj(
    required={
        "class_id": schema.Str(enum=HINT_CLASSES),
        "method": schema.Const("GET"),
        "route": schema.Str(pattern=HINT_ROUTE, min_len=1, max_len=HINT_ROUTE_MAX),
        "param": schema.Nullable(schema.Str(pattern=HINT_PARAM)),
        "evidence": HINT_EVIDENCE,
        "run_id": schema.Str(pattern=schema.RUN_ID),
    }
)


def hint_basis_sha256(text):
    """手掛かりの根拠のファイルの内容のハッシュ（read_target_text の正規化した本文の UTF-8 の SHA-256。B24 も同じ形で比べる）"""
    return jsonio.sha256_hex(text.encode("utf-8"))


def hint_problem(hint):
    """台帳の形の dynamic_hint の検査（None なら合格。B24 も要求を作る前に使う）。スキーマに加えて、能動のクラスは
    param が要り、受動のクラスは名前を持てるクラスのほかは param が null、経路に . と .. のセグメントが無いこと"""
    if not isinstance(hint, dict) or schema.validate(hint, DYNAMIC_HINT):
        return "hint_shape"
    if hint["class_id"] in HINT_ACTIVE_CLASSES and hint["param"] is None:
        return "hint_shape"
    if hint["class_id"] in HINT_PASSIVE_CLASSES and hint["class_id"] not in HINT_NAMED_PASSIVE and hint["param"] is not None:
        return "hint_shape"
    if any(part in (".", "..") for part in hint["route"].split("/")):
        return "hint_route"
    return None


FINDING = schema.Obj(
    required={
        "finding_id": schema.Str(pattern=schema.FINDING_ID),
        "fingerprint": schema.Str(pattern=schema.SHA256),
        "target_key": schema.Str(pattern=schema.TARGET_KEY),
        "asset_class": _nullable_enum(("self", "company", "customer")),
        "customer_key": schema.Nullable(schema.Str(pattern=schema.SHA256)),
        "area": schema.Str(enum=AREAS),
        "class": CLASS,
        "title": schema.Str(min_len=1, max_len=TITLE_MAX_CHARS),
        "location": LOCATION,
        "snippet": SNIPPET,
        "detection": DETECTION,
        "confidence": CONFIDENCE,
        "severity": SEVERITY,
        "state": STATE,
        "last_regression": LAST_REGRESSION,
        "remediation": REMEDIATION,
        "suppression": SUPPRESSION,
        "source": SOURCE,
        "introduced_by": schema.Nullable(schema.Str(pattern=schema.FINDING_ID)),
        "analysis": ANALYSIS,
        "verification": VERIFICATION,
        "created_at": schema.Time(),
        "updated_at": schema.Time(),
        "first_run_id": schema.Str(pattern=schema.RUN_ID),
        "last_run_id": schema.Str(pattern=schema.RUN_ID),
    },
    optional={"dynamic_hint": schema.Nullable(DYNAMIC_HINT)},
)
ROW = schema.Obj(
    required={
        "seq": schema.Int(minimum=1),
        "prev": schema.Str(pattern=schema.SHA256),
        "ts": schema.Time(),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "op": schema.Str(enum=OPS),
        "finding": schema.Obj(extra=True),
    }
)


def finding_errors(finding, smap=None):
    """finding の形と、状態 × 最新の回帰結果の組の誤り（空なら合格）"""
    errors = schema.validate(finding, FINDING, "$.finding")
    if errors:
        return errors
    code = (smap or state_map.load()).check(finding)
    if code is not None:
        return ["$.finding.state: " + code]
    if finding["state"]["history"][-1]["value"] != finding["state"]["value"]:
        return ["$.finding.state.history: 最後の遷移と状態が合わない"]
    return []


def row_checker(ctx, smap=None):
    """台帳の行の検査（連鎖の検証と追記の両方に使う。1 回の読み取りごとに作り直す。前の行からの遷移も確かめる）"""
    smap = smap or state_map.load()
    seen = {}

    def check(row, index):
        codes = []
        if schema.validate(row, ROW):
            return ["bad_shape"]
        finding = row["finding"]
        if finding_errors(finding, smap):
            return ["bad_shape"]
        if finding["target_key"] != ctx.target_key or not finding["finding_id"].startswith("BB-" + ctx.target_key[:8] + "-"):
            codes.append("bad_shape")
        previous = seen.get(finding["finding_id"])
        if row["op"] == "create":
            if previous is not None or finding["state"]["value"] != "open":
                codes.append("bad_transition")
        elif previous is None:
            codes.append("bad_transition")
        else:
            if previous["fingerprint"] != finding["fingerprint"] or previous["created_at"] != finding["created_at"]:
                codes.append("bad_transition")
            if not smap.check_transition(previous["state"]["value"], finding["state"]["value"]):
                codes.append("bad_transition")
        seen[finding["finding_id"]] = finding
        return codes

    return check


# ---- 読み取り ----


def load(deps, ctx, smap=None):
    """台帳を読む。status が uncheckable のときは、その台帳に頼る表示を「検査不能」にする"""
    check = run_log.read_chain(deps, ctx, LEDGER_NAME, row_checker(ctx, smap))
    findings = {}
    order = []
    for row in check["rows"]:
        finding = row.get("finding")
        if not isinstance(finding, dict) or not isinstance(finding.get("finding_id"), str):
            continue
        if finding["finding_id"] not in findings:
            order.append(finding["finding_id"])
        findings[finding["finding_id"]] = finding
    view = dict(check)
    view["findings"] = findings
    view["order"] = order
    view["by_fingerprint"] = dict((finding.get("fingerprint"), fid) for fid, finding in findings.items())
    return view


def current_findings(deps, run_id):
    """(対象の文脈, 台帳の読み取りの結果)。連鎖が一致しなければ ChainBroken（終了コード 12）"""
    ctx = run_log.target_context(deps, run_id)
    view = load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(LEDGER_NAME, view, "指摘台帳")
    return ctx, view


# ---- マスク（secret-patterns.json・pii-patterns.json の既知の形式だけ）----


def _flags(names):
    value = 0
    for name in names or []:
        value |= getattr(re, name)
    return value


def _patterns():
    if "loaded" in _PATTERNS:
        return _PATTERNS["loaded"]
    folder = os.path.join(paths.references_root(), "evidence")
    try:
        secret_rules = safe_io.read_json(os.path.join(folder, "secret-patterns.json"), max_bytes=1024 * 1024)
        pii = safe_io.read_json(os.path.join(folder, "pii-patterns.json"), max_bytes=1024 * 1024)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise LedgerError("秘匿の形式の一覧を読めません（マスクできないので取り込みません）")
    try:
        labels = dict((kind["id"], kind["label"]) for kind in secret_rules["kinds"])
        pii_kinds = dict((kind["id"], kind) for kind in pii["kinds"])
        compiled = []
        for item in secret_rules["patterns"]:
            compiled.append(("secret", item["kind"], re.compile(item["regex"], _flags(item["flags"])), list(item["value_groups"]), None))
        for item in pii["patterns"]:
            compiled.append(("pii", item["kind"], re.compile(item["regex"], _flags(item["flags"])), list(item["value_groups"]), item.get("validate")))
        loaded = {
            "patterns": compiled,
            "labels": labels,
            "pii_kinds": pii_kinds,
            "always_full": set(secret_rules["always_full"]),
            "boundary": int(secret_rules["mask"]["boundary_chars"]),
            "head": int(secret_rules["mask"]["head_chars"]),
            "tail": int(secret_rules["mask"]["tail_chars"]),
        }
    except (KeyError, TypeError, ValueError, re.error, AttributeError):
        raise LedgerError("秘匿の形式の一覧の形が違います（マスクできないので取り込みません）")
    _PATTERNS["loaded"] = loaded
    return loaded


def _luhn(digits):
    total = 0
    for position, ch in enumerate(reversed(digits)):
        value = ord(ch) - 48
        if position % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _value_span(match, groups):
    for name in groups:
        try:
            start, end = match.span(name)
        except IndexError:
            continue
        if start >= 0 and end > start:
            return start, end
    if groups:
        return None
    return match.span()


def _replacement(value, family, kind, table):
    if family == "pii":
        spec = table["pii_kinds"].get(kind, {})
        label = spec.get("label", kind)
        if spec.get("mask") == "last4":
            digits = "".join(ch for ch in value if ch.isdigit())
            return "%s: 末尾 %s］" % (CARD_PREFIX, digits[-4:])
        return "%s: %s］" % (PII_PREFIX, label)
    label = table["labels"].get(kind, kind)
    if kind in table["always_full"]:
        return "%s: %s］" % (MASK_PREFIX, label)
    if len(value) < table["boundary"]:
        return "%s: %s・%d 文字］" % (MASK_PREFIX, label, len(value))
    return "%s%s: %s・%d 文字］%s" % (value[: table["head"]], MASK_PREFIX, label, len(value), value[-table["tail"] :])


def mask_text(text):
    """既知の形式の秘密と個人情報を伏せる。(マスク後の文, [{family, kind, length}])。
    当たりが重なるときは先の形式の種別でまとめる。伏せた後の文（［伏せた値…］）は伏せ直さない"""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else "", []
    table = _patterns()
    spans = []
    for family, kind, regex, groups, validate in table["patterns"]:
        for match in regex.finditer(text):
            span = _value_span(match, groups)
            if span is None:
                continue
            start, end = span
            value = text[start:end]
            if MASK_PREFIX in value or PII_PREFIX in value or CARD_PREFIX in value:
                continue
            if validate == "luhn" and not _luhn("".join(ch for ch in value if ch.isdigit())):
                continue
            merged = False
            for slot in spans:
                if start < slot[1] and end > slot[0]:
                    slot[0] = min(slot[0], start)
                    slot[1] = max(slot[1], end)
                    merged = True
                    break
            if not merged:
                spans.append([start, end, family, kind])
    if not spans:
        return text, []
    spans.sort(key=lambda slot: slot[0])
    merged_spans = []
    for slot in spans:
        if merged_spans and slot[0] < merged_spans[-1][1]:
            merged_spans[-1][1] = max(merged_spans[-1][1], slot[1])
            continue
        merged_spans.append(slot)
    out = []
    position = 0
    found = []
    for start, end, family, kind in merged_spans:
        value = text[start:end]
        out.append(text[position:start])
        out.append(_replacement(value, family, kind, table))
        found.append({"family": family, "kind": kind, "length": len(value)})
        position = end
    out.append(text[position:])
    return "".join(out), found


def _clean_text(value, limit):
    """エージェントの文章の欄: 制御文字（改行とタブを除く）を除き、長さを切り、マスクする"""
    if not isinstance(value, str):
        return ""
    text = "".join(ch for ch in value if ch in "\n\t" or (ord(ch) >= 0x20 and ord(ch) != 0x7F and ch not in _HIDDEN))
    text = text[:limit]
    return mask_text(text)[0]


def truncate_utf8(text, limit):
    """UTF-8 で limit バイト以内に切る（多バイト文字の途中で切らない）"""
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", errors="ignore")


# ---- 対象のファイルの読み取りと引用の照合 ----


def decode_bytes(data):
    """(本文, None) か (None, 理由)。UTF-8（BOM の有無）・UTF-16（BOM の有無）・Shift-JIS（CP932）を扱い、
    バイナリ（NUL を含む）と読めない文字コードは理由を返す"""
    data = bytes(data)
    candidates = []
    if data.startswith(b"\xef\xbb\xbf"):
        candidates.append("utf-8-sig")
    elif data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        candidates.append("utf-16")
    elif b"\x00" in data:
        half = len(data) // 2
        if len(data) >= 2 and len(data) % 2 == 0 and half:
            even = data[0::2].count(0)
            odd = data[1::2].count(0)
            if odd >= half * 0.3 and even == 0:
                candidates.append("utf-16-le")
            elif even >= half * 0.3 and odd == 0:
                candidates.append("utf-16-be")
        if not candidates:
            return None, "binary"
    else:
        candidates.extend(["utf-8", "cp932"])
    for encoding in candidates:
        try:
            text = data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        if "\x00" in text:
            return None, "binary"
        return text, None
    return None, "undecodable"


def _do_not_read_rules():
    if "dnr" in _PATTERNS:
        return _PATTERNS["dnr"]
    try:
        doc = safe_io.read_json(os.path.join(paths.references_root(), "evidence", "do-not-read.json"), max_bytes=1024 * 1024)
        rules = []
        for category in doc["categories"]:
            rules.append(
                (
                    [suffix.lower() for suffix in category.get("suffixes", [])],
                    [re.compile(pattern, re.I) for pattern in category.get("names", [])],
                )
            )
    except (jsonio.JsonError, safe_io.SafeIOError, KeyError, TypeError, re.error):
        raise LedgerError("読まない対象の一覧を読めません")
    _PATTERNS["dnr"] = rules
    return rules


def is_do_not_read(name):
    lowered = name.lower()
    for suffixes, names in _do_not_read_rules():
        if any(lowered.endswith(suffix) for suffix in suffixes):
            return True
        if any(pattern.fullmatch(name) for pattern in names):
            return True
    return False


_READ_REASONS = {"missing": "missing", "link": "link", "too_large": "too_large", "not_file": "not_file", "outside": "outside"}


def _excluded_by_real_name(target, path, parts):
    """Windows の短い名前（8.3。例: AGENT~1）で書かれたパスが、実体の名前では読まない所なら、その理由（読めた後に呼ぶ。途中にリンクが
    無いことは、読む段で確かめてある）"""
    if os.name != "nt" or not any("~" in part for part in parts):
        return None
    real = os.path.relpath(os.path.realpath(path), os.path.realpath(target)).replace("\\", "/").split("/")
    if ".git" in real or names.in_output_root(real):
        return "path_excluded"
    return "do_not_read" if is_do_not_read(real[-1]) else None


def read_target_text(ctx, rel, cache=None):
    """対象の中のファイルを読み（リンクを追わない・2 MiB まで・読まない対象を開かない）、(正規化した本文, None) か (None, 理由)"""
    try:
        rel = fingerprint.normalize_path(rel)
    except ValueError:
        return None, "path_invalid"
    if cache is not None and rel in cache:
        return cache[rel]
    parts = rel.split("/")
    # .git と、本プラグインの成果物（報告書・承諾の記録・承諾書の写し。前の報告書や契約の本文を、対象のコードの引用にしない）は読まない
    if ".git" in parts or names.in_output_root(parts):
        result = (None, "path_excluded")
    elif is_do_not_read(parts[-1]):
        result = (None, "do_not_read")
    else:
        path = os.path.join(ctx.target_realpath, *parts)
        try:
            data = safe_io.read_bytes(path, base=ctx.target_realpath, max_bytes=FILE_MAX_BYTES)
        except safe_io.SafeIOError as exc:
            result = (None, _READ_REASONS.get(exc.kind, "unreadable"))
        else:
            why = _excluded_by_real_name(ctx.target_realpath, path, parts)
            text, why = decode_bytes(data) if why is None else (None, why)
            result = (fingerprint.normalize_text(text), None) if text is not None else (None, why)
    if cache is not None:
        cache[rel] = result
    return result


def _quote_lines(quote):
    lines = [line.rstrip(" \t\f\v") for line in fingerprint.normalize_text(quote).split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def _nearest(spans, near_line):
    if near_line is None:
        return spans[0]
    return min(spans, key=lambda span: (0 if span[0] <= near_line <= span[1] else min(abs(span[0] - near_line), abs(span[1] - near_line)), span[0]))


def quote_spans(text, quote):
    """正規化した本文 text の中の引用 quote の行の範囲の並び [(始め, 終わり)]。引用が使えないか、見つからなければ誤りの符号（文字列）。
    改行の違い・行末の空白・前後の空行・インデントの違い・Unicode の合成の違い（NFC）を同じとみなす"""
    if not isinstance(quote, str) or len(quote) > QUOTE_MAX_CHARS:
        return "quote_too_long"
    lines = _quote_lines(quote)
    if not lines:
        return "quote_empty"
    if len(lines) > QUOTE_MAX_LINES:
        return "quote_too_long"
    file_lines = [line.rstrip(" \t\f\v") for line in text.split("\n")]
    hay = "\n".join(file_lines)
    needle = "\n".join(lines)
    index = fingerprint.LineIndex(hay)
    spans = []
    start = 0
    while len(spans) < 1000:
        position = hay.find(needle, start)
        if position < 0:
            break
        spans.append((index.line_of(position), index.line_of(position + len(needle) - 1)))
        start = position + 1
    if not spans:
        stripped = [line.strip() for line in lines]
        count = len(stripped)
        for begin in range(0, len(file_lines) - count + 1):
            window = [line.strip() for line in file_lines[begin : begin + count]]
            if count == 1:
                ok = stripped[0] in window[0]
            else:
                ok = (
                    window[0].endswith(stripped[0])
                    and window[-1].startswith(stripped[-1])
                    and window[1:-1] == stripped[1:-1]
                )
            if ok:
                spans.append((begin + 1, begin + count))
                if len(spans) >= 1000:
                    break
    return sorted(set(spans)) or "unverified_quote"


def locate_quote(text, quote, near_line=None):
    """引用の位置 {line_start, line_end, occurrences} か {error}。同じ引用が複数あるときは near_line（候補の行）に近いもの、無ければ最初のもの"""
    spans = quote_spans(text, quote)
    if isinstance(spans, str):
        return {"error": spans}
    chosen = _nearest(spans, near_line)
    return {"line_start": chosen[0], "line_end": chosen[1], "occurrences": len(spans)}


def verify_quote(ctx, rel, quote, cache=None, near_line=None):
    """(相対パス, 本文, 位置) か (None, None, 理由)"""
    text, why = read_target_text(ctx, rel, cache)
    if text is None:
        return None, None, why
    located = locate_quote(text, quote, near_line)
    if "error" in located:
        return None, None, located["error"]
    return fingerprint.normalize_path(rel), text, located


# ---- エージェントの出力 ----

_ITEM = schema.Obj(
    required={
        "candidate_id": schema.Nullable(schema.Str(pattern=_SHORT_ID)),
        "verdict": schema.Str(enum=VERDICTS),
        "viewpoint_id": schema.Str(min_len=1, max_len=64),
    },
    optional={
        "rule_id": schema.Nullable(schema.Str(min_len=1, max_len=64)),
        "path": schema.Nullable(schema.Str(min_len=1, max_len=1024)),
        "quote": schema.Nullable(schema.Str(max_len=QUOTE_MAX_CHARS)),
        "rationale": schema.Nullable(schema.Str(max_len=TEXT_MAX_CHARS * 4)),
        "dataflow": schema.Arr(
            schema.Obj(
                required={"path": schema.Str(min_len=1, max_len=1024), "quote": schema.Str(max_len=QUOTE_MAX_CHARS)},
                optional={"note": schema.Nullable(schema.Str(max_len=NOTE_MAX_CHARS * 4))},
            ),
            max_items=MAX_DATAFLOW,
        ),
        "exposure": schema.Str(enum=EXPOSURES),
        "data_class": schema.Str(enum=DATA_CLASSES),
        # 本プラグインの基準の危険度（影響と前提条件。IPA の危険度・能動受動は受け取らない）
        "base_risk": _nullable_enum(severity.BASE_RISKS),
        "remediation": schema.Obj(
            optional=dict((name, schema.Nullable(schema.Str(max_len=TEXT_MAX_CHARS * 4))) for name in ("diff", "root_fix", "mitigation", "regression_test"))
        ),
        "advisory_ids": schema.Arr(schema.Str(pattern=_SHORT_ID), max_items=16),
        # 形は _dynamic_hint が確かめる（合わないときに出力の全体を不正にしない。欄だけを捨てる）
        "dynamic_hint": schema.Any(),
    },
)
AGENT_OUTPUT = schema.Obj(
    required={
        "schema": schema.Const("bb.agent-output/1"),
        "packet_id": schema.Str(pattern=schema.PACKET),
        "agent": schema.Str(enum=tuple(sorted(AGENT_AREAS))),
        "items": schema.Arr(_ITEM, max_items=MAX_ITEMS),
        "coverage": schema.Arr(
            schema.Obj(
                required={
                    "viewpoint_id": schema.Str(min_len=1, max_len=64),
                    "paths": schema.Arr(schema.Str(min_len=1, max_len=1024), max_items=10000),
                    "result": schema.Str(enum=VERDICTS),
                }
            ),
            max_items=MAX_ITEMS,
        ),
    }
)
VERIFIER_OUTPUT = schema.Obj(
    required={
        "schema": schema.Const("bb.verifier-output/1"),
        "packet_id": schema.Str(pattern=schema.PACKET),
        "agent": schema.Const(VERIFIER),
        "verdicts": schema.Arr(
            schema.Obj(
                required={
                    "target_ref": schema.Str(pattern=_SHORT_ID),
                    "gates": schema.Obj(required=dict((gate, schema.Str(enum=GATE_VALUES)) for gate in GATES)),
                    "decision": schema.Str(enum=DECISIONS),
                    "confidence": schema.Str(enum=("tentative", "firm")),
                    "evidence": schema.Arr(
                        schema.Obj(required={"path": schema.Str(min_len=1, max_len=1024), "quote": schema.Str(max_len=QUOTE_MAX_CHARS)}),
                        max_items=MAX_DATAFLOW,
                    ),
                    "note": schema.Str(max_len=NOTE_MAX_CHARS * 4),
                }
            ),
            max_items=MAX_ITEMS,
        ),
    }
)


def last_json_block(text):
    """応答の最後の ```json ブロックの中身（無ければ None）"""
    blocks = list(_FENCE.finditer(text.replace("\r\n", "\n").replace("\r", "\n")))
    if not blocks:
        return None
    return blocks[-1].group(1)


def parse_output(text):
    """(出力, None) か (None, 不正の理由)"""
    block = last_json_block(text)
    if block is None:
        return None, "no_json_block"
    try:
        doc = jsonio.loads(block)
    except jsonio.JsonError:
        return None, "not_json"
    if not isinstance(doc, dict):
        return None, "schema"
    spec = VERIFIER_OUTPUT if doc.get("schema") == "bb.verifier-output/1" else AGENT_OUTPUT
    errors = schema.validate(doc, spec)
    if errors:
        return None, "schema"
    return doc, None


# ---- packet（inventory/work.py が作る。読む欄だけを取り出す）----


def candidate_viewpoints(cand):
    """候補の観点の ID の並び（inventory/work.py の候補は viewpoint_ids の配列。単数の viewpoint_id も読む）"""
    out = []
    if isinstance(cand, dict):
        for value in list(cand.get("viewpoint_ids") or []) + [cand.get("viewpoint_id")]:
            if isinstance(value, str) and value not in out:
                out.append(value)
    return out


class Packet(object):
    """packet（inventory/work.py の bb.packet/1）から ledger が使う一覧。出力に書いてよい ID は
    viewpoint_ids・rule_ids・advisory_ids・candidate_ids・target_refs（一覧の外は blocked）"""

    def __init__(self, doc):
        self.doc = doc
        self.packet_id = doc.get("packet_id")
        self.agent = doc.get("agent")
        self.area = doc.get("area")
        self.attempt = doc.get("attempt") if isinstance(doc.get("attempt"), int) and not isinstance(doc.get("attempt"), bool) else 1
        self.candidates = {}
        for cand in doc.get("candidates") or []:
            if isinstance(cand, dict) and isinstance(cand.get("candidate_id"), str):
                self.candidates[cand["candidate_id"]] = cand
        for cand_id in doc.get("candidate_ids") or []:
            if isinstance(cand_id, str):
                self.candidates.setdefault(cand_id, {"candidate_id": cand_id})
        self.viewpoint_ids = self._ids("viewpoint_ids", "viewpoints", "viewpoint_id")
        self.rule_ids = self._ids("rule_ids", "rules", "rule_id")
        self.advisory_ids = self._ids("advisory_ids", "advisories", "advisory_id")
        for cand in self.candidates.values():
            self.viewpoint_ids.update(candidate_viewpoints(cand))
            for name, target in (("rule_id", self.rule_ids), ("advisory_id", self.advisory_ids)):
                if isinstance(cand.get(name), str):
                    target.add(cand[name])
            for advisory in cand.get("advisory_ids") or []:
                if isinstance(advisory, str):
                    self.advisory_ids.add(advisory)
        self.targets = {}
        for target in doc.get("targets") or []:
            if isinstance(target, dict) and isinstance(target.get("target_ref"), str):
                self.targets[target["target_ref"]] = target
            elif isinstance(target, str):
                self.targets[target] = {"target_ref": target}
        for ref in doc.get("target_refs") or []:
            if isinstance(ref, str):
                self.targets.setdefault(ref, {"target_ref": ref})
        self.packages = [pkg for pkg in doc.get("packages") or [] if isinstance(pkg, dict)]

    def _ids(self, list_name, objects_name, key):
        out = set()
        for value in self.doc.get(list_name) or []:
            if isinstance(value, str):
                out.add(value)
        for value in self.doc.get(objects_name) or []:
            if isinstance(value, str):
                out.add(value)
            elif isinstance(value, dict):
                for name in (key, "id"):
                    if isinstance(value.get(name), str):
                        out.add(value[name])
        return out


def packet_path(deps, run_id, packet_id):
    return os.path.join(paths.packets_dir(deps, run_id), packet_id + ".json")


def load_packet(deps, run_id, packet_id):
    """packet を読む（無い・読めないときは None）"""
    try:
        doc = safe_io.read_json(packet_path(deps, run_id, packet_id), base=paths.work_dir(deps, run_id), max_bytes=PACKET_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if not isinstance(doc, dict):
        return None
    packet = Packet(doc)
    if packet.packet_id is not None and packet.packet_id != packet_id:
        return None
    return packet


def _same_path(candidate_path, rel):
    if candidate_path is None:
        return True
    try:
        return fingerprint.normalize_path(candidate_path) == rel
    except ValueError:
        return False


def _candidate_lines(cand):
    if not isinstance(cand, dict):
        return None
    start = cand.get("line_start", cand.get("line"))
    end = cand.get("line_end", start)
    if isinstance(start, int) and isinstance(end, int) and not isinstance(start, bool) and not isinstance(end, bool) and 1 <= start <= end:
        return start, end
    return None


# ---- 知識資産 ----


def viewpoint_table():
    if "viewpoints" not in _PATTERNS:
        _PATTERNS["viewpoints"] = dict((item.get("id"), item) for item in knowledge.items("viewpoints"))
    return _PATTERNS["viewpoints"]


def secret_seed_ids():
    """秘密の形の seed（file_items の kind が secret）の ID。一致した値を断片に残さない"""
    if "secret_seeds" not in _PATTERNS:
        data = knowledge.load("viewpoints-seeds")
        ids = set()
        for item in (data.get("seeds") or {}).get("file_items") or []:
            if isinstance(item, dict) and item.get("kind") == "secret" and isinstance(item.get("id"), str):
                ids.add(item["id"])
        _PATTERNS["secret_seeds"] = ids
    return _PATTERNS["secret_seeds"]


def _ceiling(viewpoint, mode="audit"):
    value = (viewpoint.get("confidence_ceiling") or {}).get(mode)
    return CEILING_LEVELS.get(value, "tentative")


def _cap(level, ceiling):
    return level if _CONFIDENCE_RANK[level] <= _CONFIDENCE_RANK[ceiling] else ceiling


def _class_of(viewpoint, rule_id, extra_cwe=()):
    basis = viewpoint.get("basis") or {}

    def ids(name):
        return [value for value in (basis.get(name) or []) if isinstance(value, str)][:64]

    cwe = ids("cwe")
    for value in extra_cwe:
        if isinstance(value, str) and value not in cwe and len(cwe) < 64:
            cwe.append(value)
    return {
        "viewpoint_id": viewpoint["id"],
        "rule_id": rule_id,
        "cwe": cwe,
        "owasp": ids("owasp"),
        "asvs": ids("asvs"),
        "ipa": ids("ipa"),
        "health_check": [value for value in (viewpoint.get("health_check") or []) if isinstance(value, str)][:64],
    }


# ---- 断片（evidence/{finding_id}/{sha256}.txt）----


def evidence_path(ctx, finding_id, digest):
    return ctx.path_of("evidence/%s/%s.txt" % (finding_id, digest))


def write_snippet(deps, ctx, finding_id, text, line_start, line_end):
    """本文の行の範囲をマスクして 2 KiB までに切り、断片のファイルに書く。台帳の snippet の欄を返す"""
    lines = text.split("\n")[line_start - 1 : line_end]
    masked = truncate_utf8(mask_text("\n".join(lines))[0], SNIPPET_MAX_BYTES)
    data = masked.encode("utf-8")
    digest = jsonio.sha256_hex(data)
    path = evidence_path(ctx, finding_id, digest)
    roots = ctx.roots(deps)
    safe_io.ensure_dir(os.path.dirname(path), roots)
    if not safe_io.is_file_nofollow(path):
        safe_io.write_bytes(path, data, roots)
    return {"evidence_id": digest, "sha256": digest, "bytes": len(data)}


# ---- 書き込み ----


def _now(deps):
    return jsonio.iso_utc(deps.now())


def _transition(finding, value, by, now, run_id):
    if finding["state"]["value"] != value:
        finding["state"] = {
            "value": value,
            "since": now,
            "history": finding["state"]["history"] + [{"value": value, "at": now, "run_id": run_id, "by": by}],
        }
        return True
    return False


def _set_confidence(finding, level, reason, now, run_id):
    if finding["confidence"]["level"] == level:
        return False
    finding["confidence"] = {
        "level": level,
        "basis": reason,
        "history": finding["confidence"]["history"] + [{"level": level, "at": now, "run_id": run_id, "reason": reason}],
    }
    return True


def commit(deps, ctx, make_changes):
    """台帳に行を足す。make_changes(findings) は [(op, finding)] を返す（findings は排他の中で読み直した今の状態）。
    行は形・状態の写像・遷移を確かめてから書く（不整合は LedgerError で何も書かない）。書いた行を返す"""
    smap = state_map.load()
    checker = row_checker(ctx, smap)

    def make_rows(check):
        current = {}
        for row in check["rows"]:
            current[row["finding"]["finding_id"]] = row["finding"]
        bodies = []
        for op, finding in make_changes(current):
            if op not in OPS:
                raise LedgerError("台帳の操作が違います: " + str(op))
            errors = finding_errors(finding, smap)
            if errors:
                raise LedgerError("台帳に書く指摘の形が違います: " + errors[0])
            previous = current.get(finding["finding_id"])
            before = None if previous is None else previous["state"]["value"]
            if op == "create" and previous is not None:
                raise LedgerError("同じ finding_id の指摘があります: " + finding["finding_id"])
            if not smap.check_transition(before, finding["state"]["value"]):
                raise LedgerError("台帳が受け付けない遷移です: %s → %s" % (before, finding["state"]["value"]))
            bodies.append({"ts": _now(deps), "run_id": ctx.run_id, "op": op, "finding": finding})
            current[finding["finding_id"]] = finding
        return bodies

    return run_log.append_rows(deps, ctx, LEDGER_NAME, make_rows, checker, what="指摘台帳")


# ---- 取り込み（B20）----


class _Ingest(object):
    def __init__(self, deps, ctx, run_id, packet_id, agent):
        self.deps = deps
        self.ctx = ctx
        self.run_id = run_id
        self.packet_id = packet_id
        self.agent = agent
        self.now = _now(deps)
        self.cache = {}
        self.coverage = []
        self.rejected = []
        self.drafts = []
        self.verifications = []
        self.hints_dropped = []
        self.unsure = set()  # 悪性の報告があるかを、照会で確かめ切れなかった依存の指摘の指紋

    def reject(self, index, reason, viewpoint_id=None):
        self.rejected.append({"index": index, "reason": reason})
        if viewpoint_id:
            self.coverage.append({"viewpoint_id": viewpoint_id, "result": "blocked", "reason": reason})

    def cover(self, viewpoint_id, result, reason=None):
        self.coverage.append({"viewpoint_id": viewpoint_id, "result": result, "reason": reason})


def _dataflow(ingest, steps):
    verified = []
    unverified = 0
    for step in steps or []:
        rel, _text, located = verify_quote(ingest.ctx, step.get("path"), step.get("quote"), ingest.cache)
        if rel is None:
            unverified += 1
            continue
        verified.append(
            {"path": rel, "line_start": located["line_start"], "line_end": located["line_end"], "note": _clean_text(step.get("note") or "", NOTE_MAX_CHARS)}
        )
    return verified, unverified


def _remediation(item):
    raw = item.get("remediation") or {}
    return dict((name, _clean_text(raw.get(name) or "", TEXT_MAX_CHARS)) for name in ("diff", "root_fix", "mitigation", "regression_test"))


def _severity_inputs(item):
    return dict((name, item[name]) for name in ("base_risk", "exposure", "data_class") if name in item)


def _title(viewpoint, rel, symbol, extra=None):
    place = rel + ((" の " + symbol) if symbol else "")
    text = "%s（%s）" % (viewpoint.get("title") or viewpoint["id"], place)
    if extra:
        text = "%s: %s" % (text, extra)
    return text[:TITLE_MAX_CHARS]


def _base_finding(ingest, area, viewpoint, rule_id, location, detection, confidence, sev, item, analysis, extra_cwe=(), source=None, title_extra=None):
    now = ingest.now
    return {
        "finding_id": None,
        "fingerprint": detection["fingerprint"],
        "target_key": ingest.ctx.target_key,
        "asset_class": ingest.ctx.asset_class,
        "customer_key": ingest.ctx.customer_key,
        "area": area,
        "class": _class_of(viewpoint, rule_id, extra_cwe),
        "title": _title(viewpoint, location["path"], location["symbol"], title_extra),
        "location": location,
        "snippet": None,
        "detection": detection,
        "confidence": {
            "level": confidence[0],
            "basis": confidence[1],
            "history": [{"level": confidence[0], "at": now, "run_id": ingest.run_id, "reason": confidence[1]}],
        },
        "severity": sev,
        "state": {"value": "open", "since": now, "history": [{"value": "open", "at": now, "run_id": ingest.run_id, "by": "audit"}]},
        "last_regression": None,
        "remediation": _remediation(item),
        "suppression": None,
        "source": source,
        "introduced_by": None,
        "analysis": analysis,
        "verification": None,
        "created_at": now,
        "updated_at": now,
        "first_run_id": ingest.run_id,
        "last_run_id": ingest.run_id,
    }


def _quote_finding(ingest, index, item, packet, area, viewpoint):
    rule_id = item.get("rule_id")
    candidate = packet.candidates.get(item.get("candidate_id")) if item.get("candidate_id") else None
    near = _candidate_lines(candidate)
    rel, text, located = verify_quote(ingest.ctx, item.get("path"), item.get("quote"), ingest.cache, near[0] if near else None)
    if rel is None:
        return None, located
    language = fingerprint.language_of(rel)
    region = (located["line_start"], located["line_end"])
    if near is not None and near[1] <= fingerprint.LineIndex(text).count and near[0] <= located["line_end"] and near[1] >= located["line_start"]:
        if _same_path(candidate.get("path"), rel):
            # seed の候補の行を指紋の範囲にする（エージェントの引用の行数の揺れで指紋が変わらないように）
            region = near
    symbol = fingerprint.enclosing_symbol(text, region[0], language) if language else ""
    rule_key = rule_id or viewpoint["id"]
    fp = fingerprint.for_region(rule_key, rel, text, region[0], region[1], symbol, language)
    flow, unverified = _dataflow(ingest, item.get("dataflow"))
    if item.get("candidate_id") is None:
        level, basis = "tentative", "outside_seed"
    elif flow and not unverified:
        level, basis = "firm", "dataflow_traced"
    else:
        level, basis = "tentative", "seed_match"
    level = _cap(level, _ceiling(viewpoint))
    location = {
        "kind": "config_key" if (candidate or {}).get("config_key") else "file",
        "path": rel,
        "line_start": located["line_start"],
        "line_end": located["line_end"],
        "symbol": symbol,
        "config_key": (candidate or {}).get("config_key") if isinstance((candidate or {}).get("config_key"), str) else None,
        "package": None,
    }
    detection = {
        "rule_id": rule_id,
        "class": viewpoint["id"],
        "location": {"path": rel, "line_start": region[0], "line_end": region[1], "symbol": symbol},
        "fingerprint": fp["fingerprint"],
        "condition": {
            "kind": "quote",
            "path": rel,
            "language": language,
            "seed": rule_id,
            "digest": fp["digest"],
            "tokens": fp["tokens"],
            "first": fp["first"],
        },
    }
    analysis = {
        "agent": ingest.agent,
        "packet_id": ingest.packet_id,
        "candidate_id": item.get("candidate_id"),
        "rationale": _clean_text(item.get("rationale") or "", TEXT_MAX_CHARS),
        "dataflow": flow,
        "dataflow_unverified": unverified,
        "quote_occurrences": located["occurrences"],
    }
    sev = severity.decide(_severity_inputs(item))
    finding = _base_finding(ingest, area, viewpoint, rule_id, location, detection, (level, basis), sev, item, analysis)
    hint, problem = _dynamic_hint(ingest, item, packet, area, viewpoint)
    if hint is not None:
        finding["dynamic_hint"] = hint
    elif problem is not None:
        ingest.hints_dropped.append({"index": index, "reason": problem})
    snippet = None if rule_id in secret_seed_ids() else (text, located["line_start"], located["line_end"])
    return finding, snippet


def _hint_viewpoints(class_id):
    """動的な再確認のクラスが扱う観点の ID（知識資産の dynamic-classes.json。読めなければ空で、どの hint も通さない）"""
    if "hint_viewpoints" not in _PATTERNS:
        table = {}
        try:
            for item in knowledge.items("dynamic-classes"):
                found = knowledge.field("dynamic-classes", item, "class_id")
                if isinstance(found, str):
                    table[found] = set(value for value in item.get("viewpoints") or [] if isinstance(value, str))
        except BBError:
            table = {}
        _PATTERNS["hint_viewpoints"] = table
    return _PATTERNS["hint_viewpoints"].get(class_id, set())


def _hint_paths(packet):
    """packet の files と context_files の相対パス（packet の paths と、files・context_files の path。形の違うものは除く）"""
    doc = getattr(packet, "doc", None) if not isinstance(packet, dict) else packet
    doc = doc if isinstance(doc, dict) else {}
    values = list(doc.get("paths") or [])
    for name in ("files", "context_files"):
        values.extend(entry.get("path") if isinstance(entry, dict) else entry for entry in doc.get(name) or [])
    out = set()
    for value in values:
        try:
            out.add(fingerprint.normalize_path(value))
        except (AttributeError, TypeError, ValueError):
            continue
    return out


def _hint_quote_ok(rel, quote):
    """手掛かりの根拠にしてよい引用か（文書のファイルでなく、すべての行がコメントの引用でない）"""
    if rel.lower().endswith(HINT_DOC_SUFFIXES):
        return False
    lines = [line for line in quote.splitlines() if line.strip()]
    return bool(lines) and not all(_HINT_COMMENT_LINE.match(line) for line in lines)


def _dynamic_hint(ingest, item, packet, area, viewpoint):
    """エージェントの出力の dynamic_hint を検査する。(台帳に入れる hint か None, 捨てた理由か None)。
    欄は class_id・method・route・param・evidence（path と quote）だけ。送る値の欄は無い（値は B24 が実行の nonce から
    作る。モデルが書いた値の欄は未知の欄として捨てる）。取り込むのは次をすべて満たすものだけ:
    - 経路と名前の形（能動は param が要る。受動は DYN-P-COOKIE の Cookie の名前のほかは null）
    - クラスが指摘の観点を扱う（能動は知識資産の dynamic-classes.json、受動は PASSIVE_RULES の表。B24 と同じ）。
      DYN-P-HEADERS は設定の指摘だけ（hint_area）
    - 根拠の引用を対象の内容と照合でき、そのファイルが packet の files か context_files にある（hint_unverified）
    - 根拠が文書・コメントだけの引用でなく、経路の各セグメントと param が根拠か dataflow の引用に現れる（hint_basis）"""
    raw = item.get("dynamic_hint")
    if raw is None:
        return None, None
    if not isinstance(raw, dict) or sorted(raw) != ["class_id", "evidence", "method", "param", "route"]:
        return None, "hint_shape"
    evidence = raw["evidence"]
    if not isinstance(evidence, dict) or sorted(evidence) != ["path", "quote"]:
        return None, "hint_shape"
    if not isinstance(evidence["path"], str) or not isinstance(evidence["quote"], str) or not isinstance(raw["route"], str):
        return None, "hint_shape"
    route = raw["route"]
    if not schema.matches(HINT_ROUTE, route) or len(route) > HINT_ROUTE_MAX:
        return None, "hint_route"
    # 根拠の所在は引用の照合の後に入れる（ここでは仮の位置とハッシュで、ほかの欄の形だけを見る）
    placeholder = {"path": "x", "line_start": 1, "line_end": 1, "sha256": "0" * 64}
    draft = {"class_id": raw["class_id"], "method": raw["method"], "route": route, "param": raw["param"], "evidence": placeholder, "run_id": ingest.run_id}
    problem = hint_problem(draft)
    if problem is not None:
        return None, problem
    class_id = raw["class_id"]
    if class_id in HINT_CONFIG_ONLY and area != "config":
        return None, "hint_area"
    if class_id in HINT_PASSIVE_CLASSES:
        if (PASSIVE_RULES.get(viewpoint["id"]) or (None,))[0] != class_id:
            return None, "hint_class"
    elif viewpoint["id"] not in _hint_viewpoints(class_id):
        return None, "hint_class"
    allowed = _hint_paths(packet)
    rel, text, located = verify_quote(ingest.ctx, evidence["path"], evidence["quote"], ingest.cache)
    if rel is None or rel not in allowed:
        return None, "hint_unverified"
    if not _hint_quote_ok(rel, evidence["quote"]):
        return None, "hint_basis"
    quotes = [evidence["quote"]]
    for step in item.get("dataflow") or []:
        if not isinstance(step, dict) or not isinstance(step.get("quote"), str):
            continue
        step_rel, _step_text, _step_located = verify_quote(ingest.ctx, step.get("path"), step["quote"], ingest.cache)
        if step_rel is not None and step_rel in allowed and _hint_quote_ok(step_rel, step["quote"]):
            quotes.append(step["quote"])
    words = [part for part in route.split("/") if part] + ([raw["param"]] if raw["param"] is not None else [])
    if any(not any(word in quote for quote in quotes) for word in words):
        return None, "hint_basis"
    found = {"path": rel, "line_start": located["line_start"], "line_end": located["line_end"], "sha256": hint_basis_sha256(text)}
    hint = dict(draft, method="GET", evidence=found)
    return (hint, None) if hint_problem(hint) is None else (None, "hint_shape")


def _intel_index(deps, run_id):
    path = os.path.join(paths.tmp_dir(deps, run_id), INTEL_RESULTS_FILE)
    try:
        doc = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=INTEL_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != INTEL_RESULTS_SCHEMA:
        return None
    index = {}
    for package in doc.get("packages") or []:
        if not isinstance(package, dict):
            continue
        for advisory in package.get("advisories") or []:
            if not isinstance(advisory, dict) or not isinstance(advisory.get("advisory_id"), str):
                continue
            for name in [advisory["advisory_id"]] + [alias for alias in advisory.get("aliases") or [] if isinstance(alias, str)]:
                index.setdefault(name, []).append((package, advisory))
    return index


def _intel_failed(deps, run_id):
    """照会の結果（B19）で照会に失敗した依存の件数（counts の failed と partial。報告書の「照会に失敗した依存」と同じ数え方）。
    結果のファイルが無い・読めない・形が違うときは 0（取り込みの既存の扱いのまま）"""
    path = os.path.join(paths.tmp_dir(deps, run_id), INTEL_RESULTS_FILE)
    try:
        doc = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=INTEL_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return 0
    if not isinstance(doc, dict) or doc.get("schema") != INTEL_RESULTS_SCHEMA:
        return 0
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    by_counts = sum(value for value in (counts.get("failed"), counts.get("partial")) if isinstance(value, int) and not isinstance(value, bool) and value > 0)
    by_packages = sum(1 for package in doc.get("packages") or [] if isinstance(package, dict) and package.get("status") in ("failed", "partial"))
    return max(by_counts, by_packages)


def advisory_index(deps, run_id, packet):
    """勧告の ID（と別名）→ [(依存, 勧告)]（同じ勧告に当たる依存は、版ごとに全部）。照会の結果（B19）を先に使い、packet の packages の勧告と
    既知の侵害版の一致（compromised の項目の ID）で補う"""
    index = _intel_index(deps, run_id) or {}
    queried = frozenset(index)
    for package in packet.packages:
        for advisory in package.get("advisories") or []:
            if not isinstance(advisory, dict) or not isinstance(advisory.get("advisory_id"), str):
                continue
            for name in [advisory["advisory_id"]] + [alias for alias in advisory.get("aliases") or [] if isinstance(alias, str)]:
                if name not in queried:
                    index.setdefault(name, []).append((package, advisory))
        for entry_id in package.get("compromised") or []:
            if isinstance(entry_id, str):
                index.setdefault(entry_id, []).append((package, {"advisory_id": entry_id, "aliases": [], "data_source": "compromised"}))
    return index


def _package_key(package):
    return package.get("ecosystem"), package.get("name"), package.get("version")


def _written_in(quote, package, version=True):
    """引用に、依存の名前（と版）が書いてあるか。版は、ほかの版の一部（11.0.1 や 1.0.1-beta の中の 1.0.1）では当てない"""
    _ecosystem, name, number = _package_key(package)
    if not isinstance(name, str) or name.lower() not in quote.lower():
        return False
    return not version or re.search(r"(?<![0-9A-Za-z.])%s(?![0-9A-Za-z+-]|\.(?:[0-9]|post|dev))" % re.escape(str(number)), quote) is not None


def _quoted_packages(entries, packet, rel, text, item, located):
    """勧告に当たる依存 entries のうち、引用が指すもの [(依存, 勧告, 位置)]（決まらなければ空）。同じ部品の版が 2 つ以上あると（package-lock.json の
    入れ子など）、同じ勧告が版ごとに当たる。packet が版ごとに持つ所在の行が、引用の範囲にあるものを選ぶ（引用が 2 つの版にまたがれば、どちらも
    選ぶ）。所在で決まらなければ、引用に書いてある名前と版で決める。版が 1 つだけなら、引用によらずそれにする"""
    packages = {}
    for package, advisory in entries:
        packages.setdefault(_package_key(package), (package, advisory))
    spans = quote_spans(text, item["quote"])
    places = {}
    for package in packet.packages:
        for place in package.get("locations") or []:
            if isinstance(place, dict) and isinstance(place.get("path"), str) and fingerprint.normalize_path(place["path"]) == rel and isinstance(place.get("line"), int):
                places.setdefault(_package_key(package), []).append(place["line"])
    found = []
    for key, pair in packages.items():
        span = next((span for span in spans for line in places.get(key, []) if span[0] <= line <= span[1]), None)
        if span:
            found.append(pair + ({"line_start": span[0], "line_end": span[1], "occurrences": len(spans)},))
    if found:
        return found
    if len(packages) == 1:
        (key, pair), = packages.items()
        if places.get(key) and not _written_in(item["quote"], pair[0]):
            # 引用が、勧告に当たらない別の版の記載など。packet の所在の行から、版が書いてある行まで（package-lock.json は次の行）を示す
            first = places[key][0]
            rows = text.split("\n")[first - 1 : first + 2]
            last = next((first + index for index, row in enumerate(rows) if str(key[2]) in row), first)
            located = {"line_start": first, "line_end": last, "occurrences": 1}
        return [pair + (located,)]
    for version in (True, False):
        written = [pair + (located,) for pair in packages.values() if _written_in(item["quote"], pair[0], version)]
        if len(written) == 1:
            return written
    return []


def _source_of(advisory):
    """台帳に残す、照会元の記録。既知の侵害版の一覧の項目に当たる勧告（照会の段が compromised に項目の ID を付ける）は、その ID も別名に入れる。一覧の
    版に無い版でも、侵害された版として扱うため（references/knowledge/compromised.json の osv_result）"""
    aliases = [alias for alias in advisory.get("aliases") or [] if isinstance(alias, str)]
    listed = [name for name in advisory.get("compromised") or [] if isinstance(name, str) and name not in aliases]
    kev = None
    if advisory.get("kev_status") in ("listed", "not_listed", "unknown"):
        detail = advisory.get("kev") or {}
        kev = {
            "listed": {"listed": True, "not_listed": False}.get(advisory["kev_status"]),
            "date_added": detail.get("date_added") if isinstance(detail.get("date_added"), str) else None,
            "due_date": detail.get("due_date") if isinstance(detail.get("due_date"), str) else None,
            "catalog_version": detail.get("catalog_version") if isinstance(detail.get("catalog_version"), str) else None,
        }
    epss = None
    detail = advisory.get("epss") or {}
    if advisory.get("epss_status") == "ok" and isinstance(detail.get("score"), (int, float)) and not isinstance(detail.get("score"), bool):
        epss = {"score": detail["score"], "percentile": detail.get("percentile"), "date": detail.get("date")}
    cvss = []
    for item in advisory.get("cvss") or []:
        if isinstance(item, dict) and isinstance(item.get("vector"), str):
            cvss.append(
                {
                    "version": item.get("version") if isinstance(item.get("version"), str) else None,
                    "vector": item["vector"][:512],
                    "score": item.get("score") if isinstance(item.get("score"), (int, float)) and not isinstance(item.get("score"), bool) else None,
                    "source": item.get("source") if isinstance(item.get("source"), str) else None,
                    "fetched_at": item.get("fetched_at") if isinstance(item.get("fetched_at"), str) else None,
                    "note": severity.CVSS_NOTE,
                }
            )
    return {
        "advisory_id": advisory["advisory_id"],
        "aliases": (listed + aliases)[:64],
        "withdrawn": False,
        "cvss": cvss[:8],
        "kev": kev,
        "epss": epss,
        "fetched_at": advisory.get("fetched_at") if isinstance(advisory.get("fetched_at"), str) else None,
        "data_source": advisory.get("data_source") if isinstance(advisory.get("data_source"), str) else "osv",
    }


def _advisory_finding(ingest, item, viewpoint, rel, package, advisory, place):
    """依存の勧告の指摘 1 件（package の版の、rel の place の行の記載）"""
    ecosystem, name, version = _package_key(package)
    normalized = "%s %s %s" % (ecosystem, name, version)
    rule_key = "advisory:" + advisory["advisory_id"]
    fp = fingerprint.compute(rule_key, rel, "", normalized)
    if advisory.get("detail_status", "ok") != "ok" or advisory.get("compromised", []) is None:
        ingest.unsure.add(fp)  # 勧告の詳細（別名）を取れなかった・侵害版の一覧を読めなかった
    flow, unverified = _dataflow(ingest, item.get("dataflow"))
    level, basis = ("firm", "dataflow_traced") if flow and not unverified else ("tentative", "advisory_match")
    level = _cap(level, _ceiling(viewpoint))
    location = {
        "kind": "package",
        "path": rel,
        "line_start": place["line_start"],
        "line_end": place["line_end"],
        "symbol": "",
        "config_key": None,
        "package": {"ecosystem": ecosystem[:64], "name": name[:256], "version": version[:64]},
    }
    detection = {
        "rule_id": None,
        "class": viewpoint["id"],
        "location": {"path": rel, "line_start": place["line_start"], "line_end": place["line_end"], "symbol": ""},
        "fingerprint": fp,
        "condition": {
            "kind": "advisory",
            "path": rel,
            "ecosystem": ecosystem,
            "name": name,
            "version": version,
            "advisory_id": advisory["advisory_id"],
        },
    }
    analysis = {
        "agent": ingest.agent,
        "packet_id": ingest.packet_id,
        "candidate_id": item.get("candidate_id"),
        "rationale": _clean_text(item.get("rationale") or "", TEXT_MAX_CHARS),
        "dataflow": flow,
        "dataflow_unverified": unverified,
        "quote_occurrences": place["occurrences"],
    }
    return _base_finding(
        ingest,
        "deps",
        viewpoint,
        None,
        location,
        detection,
        (level, basis),
        severity.from_advisory(advisory),
        item,
        analysis,
        extra_cwe=[value for value in advisory.get("cwe_ids") or [] if isinstance(value, str)],
        source=_source_of(advisory),
        title_extra="%s %s（%s）" % (name, version, advisory["advisory_id"]),
    )


def _advisory_findings(ingest, item, packet, viewpoint, intel):
    """依存の勧告の指摘（勧告と、それに当たる依存の版ごとに 1 件）。[(finding, snippet)] か (None, 理由)"""
    rel, text, located = verify_quote(ingest.ctx, item.get("path"), item.get("quote"), ingest.cache)
    if rel is None:
        return None, located
    out = []
    done = set()
    for advisory_id in item.get("advisory_ids") or []:
        entries = intel.get(advisory_id) or []
        if not entries:
            return None, "advisory_unknown"
        chosen = _quoted_packages(entries, packet, rel, text, item, located)
        if not chosen:
            return None, "ambiguous_package"
        for package, advisory, place in chosen:
            key = _package_key(package)
            if not all(isinstance(value, str) and value for value in key):
                return None, "advisory_unknown"
            if (advisory["advisory_id"], key) in done:
                continue
            done.add((advisory["advisory_id"], key))
            out.append((_advisory_finding(ingest, item, viewpoint, rel, package, advisory, place), (text, place["line_start"], place["line_end"])))
    if not out:
        return None, "advisory_unknown"
    return out, None


def _check_ids(item, packet):
    if item["viewpoint_id"] not in packet.viewpoint_ids:
        return "id_outside_packet"
    if item.get("rule_id") is not None and item["rule_id"] not in packet.rule_ids:
        return "id_outside_packet"
    if any(advisory not in packet.advisory_ids for advisory in item.get("advisory_ids") or []):
        return "id_outside_packet"
    if item.get("candidate_id") is not None and item["candidate_id"] not in packet.candidates:
        return "id_outside_packet"
    return None


def _process_agent(ingest, doc, packet):
    area = AGENT_AREAS[doc["agent"]]
    table = viewpoint_table()
    judged = set()
    found = set()
    intel = None
    intel_loaded = False
    for index, item in enumerate(doc["items"]):
        vid = item["viewpoint_id"]
        problem = _check_ids(item, packet)
        if problem:
            ingest.reject(index, problem, vid if vid in packet.viewpoint_ids else None)
            continue
        if item.get("candidate_id"):
            judged.add(item["candidate_id"])
        verdict = item["verdict"]
        if verdict in ("not_applicable", "out_of_scope"):
            ingest.reject(index, "llm_exclusion", vid)
            continue
        if verdict == "blocked":
            ingest.cover(vid, "blocked", "blocked")
            continue
        if verdict == "clean":
            ingest.cover(vid, "clean")
            continue
        viewpoint = table.get(vid)
        if viewpoint is None or viewpoint.get("release") != "0.1.0":
            ingest.reject(index, "viewpoint_unknown", vid)
            continue
        if not item.get("path") or item.get("quote") is None:
            ingest.reject(index, "location_missing", vid)
            continue
        if item.get("advisory_ids"):
            if item.get("dynamic_hint") is not None:
                ingest.hints_dropped.append({"index": index, "reason": "hint_not_applicable"})
            if not intel_loaded:
                intel = advisory_index(ingest.deps, ingest.run_id, packet)
                intel_loaded = True
            built, why = _advisory_findings(ingest, item, packet, viewpoint, intel)
            if built is None:
                ingest.reject(index, why, vid)
                continue
            for finding, snippet in built:
                ingest.drafts.append((finding, snippet))
        else:
            finding, snippet = _quote_finding(ingest, index, item, packet, area, viewpoint)
            if finding is None:
                ingest.reject(index, snippet, vid)
                continue
            ingest.drafts.append((finding, snippet))
        found.add(vid)
        ingest.cover(vid, "finding")
    for entry in doc["coverage"]:
        vid = entry["viewpoint_id"]
        if vid not in packet.viewpoint_ids:
            ingest.rejected.append({"index": None, "reason": "id_outside_packet"})
            continue
        if entry["result"] in ("not_applicable", "out_of_scope"):
            ingest.cover(vid, "blocked", "llm_exclusion")
        elif entry["result"] == "blocked":
            ingest.cover(vid, "blocked", "blocked")
        elif entry["result"] == "finding" and vid not in found:
            # 網羅の欄だけで「指摘あり」にしない（照合できた指摘が無ければ未判定）
            ingest.cover(vid, "blocked", "finding_unverified")
        else:
            ingest.cover(vid, entry["result"])
    covered = set(entry["viewpoint_id"] for entry in ingest.coverage)
    for cand_id, cand in sorted(packet.candidates.items()):
        if cand_id in judged:
            continue
        for vid in candidate_viewpoints(cand):
            ingest.cover(vid, "blocked", "undetermined")
            covered.add(vid)
    for vid in sorted(packet.viewpoint_ids):
        if vid not in covered:
            ingest.cover(vid, "blocked", "undetermined")
    if area == "deps":
        # 照会に失敗した依存があるとき（B19 の照会の結果の失敗と一部失敗）、依存の段の観点のエージェントの clean を、そのまま
        # 網羅の値にしない。照会の失敗の未判定の記録を足す: clean だけの観点は未実施（照会の失敗。影響 N 件）、
        # 指摘のある観点は一部未判定になる。全件が失敗したときは依存の packet が出ないので、ここには来ない
        failed = _intel_failed(ingest.deps, ingest.run_id)
        if failed:
            reason = coverage.lookup_failed_reason(failed)
            for vid in sorted(packet.viewpoint_ids):
                if "deps" in ((table.get(vid) or {}).get("areas") or []):
                    ingest.cover(vid, "blocked", reason)


def _keep_known(before, after, unsure):
    """照会で確かめられなかった再検出では、前に確かめた事を残す（照会の失敗で、重大度の引き上げを黙って消さないため）。
    - KEV の「掲載あり」: 前のカタログの版も残るので、いつの一覧かは分かる。未掲載と分かったときと、CVE が無くて一覧の対象でないときは、残さない
    - 悪性の報告の別名（MAL- と、侵害版の一覧の項目）: unsure（別名か一覧を読めなかった）のときだけ残す。照会できて無くなっていれば、残さない"""
    if severity.kev_listed({"source": before}) and severity.kev_unknown({"source": after}):
        after = dict(after, kev=copy.deepcopy(before["kev"]))
    if unsure and before:
        names = [name for name in before["aliases"] if name.startswith(severity.MALICIOUS_PREFIXES) and name not in after["aliases"]]
        after = dict(after, aliases=(names + after["aliases"])[:64])
    return after


def withdrawn_by_ai(finding):
    """検証の AI の判断で撤回した指摘か（人が受容の記録で誤検知と決めたものを除く。受容の期限が切れた後の撤回には、受容の記録が残ることがある）"""
    return finding["state"]["value"] == "withdrawn" and (finding.get("suppression") or {}).get("kind") != "false_positive"


def _merge_redetected(existing, draft, ingest):
    """同じ指紋の指摘の再検出: 所在・分析・修正案を新しくし、確度と重大度は下げない。
    修正確認済み・修正確認待ちは未対応に戻す（再発・修正の申告後も検出）。受容・誤検知はそのまま（悪性と報告された部品を、検証の AI が誤検知に
    していたときを除く）"""
    merged = copy.deepcopy(existing)
    merged["location"] = draft["location"]
    merged["detection"] = draft["detection"]
    merged["analysis"] = draft["analysis"]
    merged["title"] = draft["title"]
    if any(draft["remediation"].values()):
        merged["remediation"] = draft["remediation"]
    if draft["source"] is not None:
        merged["source"] = _keep_known(existing.get("source"), draft["source"], draft["fingerprint"] in ingest.unsure)
    # 手掛かりは再検出の出力のものだけを残す（null・欄なし・形が合わず捨てた再検出は、前の手掛かりも消す）
    if draft.get("dynamic_hint") is not None:
        merged["dynamic_hint"] = draft["dynamic_hint"]
    else:
        merged.pop("dynamic_hint", None)
    if _CONFIDENCE_RANK[draft["confidence"]["level"]] > _CONFIDENCE_RANK[merged["confidence"]["level"]]:
        _set_confidence(merged, draft["confidence"]["level"], draft["confidence"]["basis"], ingest.now, ingest.run_id)
    if severity.rank(draft["severity"]["level"]) > severity.rank(merged["severity"]["level"]):
        merged["severity"] = draft["severity"]
    merged["last_run_id"] = ingest.run_id
    merged["updated_at"] = ingest.now
    op = "update"
    # 検証の AI が誤検知にした後で、悪性と報告された部品と分かったものも、未対応に戻す（人が誤検知と決めたものはそのまま）
    mistaken = withdrawn_by_ai(merged) and severity.malicious(merged)
    if merged["state"]["value"] in ("fixed", "fix_pending") or mistaken:
        _transition(merged, "open", "redetect", ingest.now, ingest.run_id)
        op = "transition"
    return op, merged


def _adopt_call_sites(finding, evidence, unverified):
    """依存の指摘を検証が追跡済みと確定したとき: 分析に照合済みの経路が無ければ、検証の引用のうち依存の記録の外にあるものを、影響する機能を呼び出す所
    として入れる（検証は、経路の全段を引用で示せたときだけ追跡済みを返す）。照合できない引用が混ざっていれば入れない"""
    sites = [dict(step, note="別の AI による検証で示された所") for step in evidence if step["path"] != finding["location"]["path"]]
    if sites and not unverified and finding.get("analysis") and not severity.path_known(finding):
        finding["analysis"].update({"dataflow": sites, "dataflow_unverified": 0})


def _apply_verdicts(ingest, doc, packet, current):
    """finding-verifier の判定を指摘に反映する（却下には照合できた所在が要る）。撤回で移った先が拒否のセル（誤検知 × 解消）に
    当たるときだけ最新の回帰結果を null にする"""
    changes = []
    table = viewpoint_table()
    for index, verdict in enumerate(doc["verdicts"]):
        ref = verdict["target_ref"]
        if packet.targets and ref not in packet.targets:
            ingest.rejected.append({"index": index, "reason": "id_outside_packet"})
            continue
        finding = current.get(ref)
        if finding is None:
            matches = [f for f in current.values() if (f.get("analysis") or {}).get("candidate_id") == ref and f.get("last_run_id") == ingest.run_id]
            finding = matches[-1] if matches else None
        if finding is None:
            ingest.rejected.append({"index": index, "reason": "target_unknown"})
            continue
        evidence = []
        unverified = 0
        for step in verdict["evidence"]:
            rel, _text, located = verify_quote(ingest.ctx, step["path"], step["quote"], ingest.cache)
            if rel is None:
                unverified += 1
                continue
            evidence.append({"path": rel, "line_start": located["line_start"], "line_end": located["line_end"]})
        requested = verdict["decision"]
        decision = requested
        if requested == "confirm" and any(verdict["gates"][gate] == "fail" for gate in GATES):
            decision = "needs_human"
        if requested == "withdraw" and (not evidence or severity.malicious(finding)):
            # 悪性と報告された部品は、使われていないことを理由に誤検知にできない。取り下げるかは人が決める（受容の記録の誤検知）
            decision = "needs_human"
        updated = copy.deepcopy(finding)
        viewpoint = table.get(updated["class"]["viewpoint_id"]) or {}
        current_level = updated["confidence"]["level"]
        if current_level != "confirmed":
            if decision == "confirm":
                level = _cap(verdict["confidence"], _ceiling(viewpoint))
                if updated["area"] == "deps" and level == "firm":
                    # 依存は、呼び出す所を引用で示せなければ、確度を上げない（KEV に載ったものの重大度が、これで変わる）
                    _adopt_call_sites(updated, evidence, unverified)
                    level = level if severity.path_known(updated) else current_level
                _set_confidence(updated, level, "verifier_confirm", ingest.now, ingest.run_id)
            elif decision in ("downgrade", "needs_human"):
                _set_confidence(updated, "tentative", "verifier_" + decision, ingest.now, ingest.run_id)
        updated["verification"] = {
            "decision": decision,
            "requested": requested,
            "gates": dict(verdict["gates"]),
            "confidence": verdict["confidence"],
            "note": _clean_text(verdict["note"], NOTE_MAX_CHARS),
            "evidence": evidence,
            "evidence_unverified": unverified,
            "at": ingest.now,
            "run_id": ingest.run_id,
            "packet_id": ingest.packet_id,
        }
        updated["updated_at"] = ingest.now
        op = "update"
        if decision == "withdraw" and updated["state"]["value"] == "open":
            _transition(updated, "withdrawn", "verifier", ingest.now, ingest.run_id)
            # 再発で未対応 × 解消に戻った指摘の撤回は誤検知 × 解消（拒否のセル）になるので、そのときだけ最新の回帰結果を外す
            # （許すセルでは残す。前の結果は台帳の連鎖の前の行に残る）
            if not state_map.load().is_valid("withdrawn", state_map.StateMap.result_of(updated)):
                updated["last_regression"] = None
            op = "withdraw"
        changes.append((op, updated))
        current[updated["finding_id"]] = updated
    return changes


def _prior_invalid(deps, ctx, packet_id):
    view = run_log.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(run_log.rel_path(ctx.run_id), view, "実行記録")
    return sum(1 for event in view["events"] if event.get("name") == "ledger_ingest" and event.get("packet_id") == packet_id and event.get("status") == "invalid")


_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")


def _entry_spelling(deps, run_id):
    """next の命令の ENTRY（B01 の綴り）。診断区間の印の entry を使い、診断区間が無ければスクリプトの場所から求める
    （診断区間が無いとき、フックは許可形を照合しない。inventory/inventory.py の entry_for と同じ扱い）。
    命令に入れられない文字を含む綴りは None（next を出さない）"""
    _sid, win, _status = window.find_window_by_run(deps, run_id)
    if isinstance(win, dict) and isinstance(win.get("entry"), str):
        entry = win["entry"]
    else:
        entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


# B20 が受けない inbox のうち、無害な重複と遅れた知らせ。終了コード 0・data.status refused で、
# next に今の待ち（待っている packet の Write と ledger ingest）か B16 を出す。ほかの理由は IngestRefused（終了コード 2）
SOFT_REFUSALS = ("ingested", "not_current_attempt", "attempt_ingested")


def _soft_refusal(deps, run_id, inbox_name, code, waiting, data):
    """無害な重複・遅れた知らせの封筒（終了コード 0。何も書かない）。今の試行の結果を待つ packet があれば、その Write と
    ledger ingest を next に出す（今の待ちに戻す）。無ければ B16（再発行を待つ packet があれば、B16 が B17 を出す）"""
    entry = _entry_spelling(deps, run_id)
    display = ["この知らせは取り込みません: %s は%s。作業の状態・台帳・実行記録は変えていません" % (inbox_name, work_mod.REFUSED_LABELS[code])]
    if waiting:
        first = waiting[0]
        inbox_path = safe_io.to_slash(os.path.join(paths.inbox_dir(deps, run_id), first["inbox"]))
        display.append("今待っている packet %s（inbox: %s）に戻ります。その packet のサブエージェントの完了の知らせを待ち、届いた最終の"
                       "応答の全文を inbox に書いてから、ledger ingest を実行してください" % (first["id"], first["inbox"]))
        next_steps = [output.write_next(inbox_path),
                      output.bash_next(entry, "ledger ingest --run %s --inbox %s" % (run_id, first["inbox"]))] if entry else []
    else:
        display.append("今、結果の取り込みを待っている packet はありません。next の work next に進んでください")
        next_steps = [output.bash_next(entry, "work next --run " + run_id)] if entry else []
    return output.envelope("ledger ingest", run_id, 0, display=display, next_=next_steps, data=data)


def _awaited_packet(deps, ctx, run_id, inbox_name):
    """inbox が今待っている packet の今の試行のものなら (その packet の ID, None)。無害な重複と遅れた知らせ
    （SOFT_REFUSALS）なら (packet の ID, 終了コード 0 の封筒)。ほかは IngestRefused（終了コード 2）。
    判定は作業の状態（tmp/work.json）と実行記録の出来事（ledger_ingest・report_rendered）だけを読み、何も書かない"""
    view = run_log.load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(run_log.rel_path(run_id), view, "実行記録")
    work = work_mod.load_work(deps, run_id)
    packet_id, code = work_mod.ingest_gate(work, view["events"], inbox_name)
    if code is None:
        return packet_id, None
    # 報告書の後は、どの packet の取り込みも待たない
    waiting = [] if code == "after_report" else [item for item in work_mod.outstanding(work, view["events"]) if item["stage"] == "ingest"]
    data = {"packet_id": packet_id, "status": "refused", "refused": code, "waiting": [item["id"] for item in waiting]}
    if code in SOFT_REFUSALS:
        return packet_id, _soft_refusal(deps, run_id, inbox_name, code, waiting, data)
    if waiting:
        now = "今待っている packet: " + "・".join("%s（inbox: %s）" % (item["id"], item["inbox"]) for item in waiting)
    else:
        now = "今、結果の取り込みを待っている packet はありません"
    message = ("bb.sh の使い方の誤りです（ledger ingest は、今待っている packet の今の試行の inbox を 1 回だけ受けます）: %s は"
               "%s。%s。作業の状態・台帳・実行記録は変えていません" % (inbox_name, work_mod.REFUSED_LABELS[code], now))
    raise IngestRefused(message, data)


def _read_inbox(deps, run_id, name):
    path = os.path.join(paths.inbox_dir(deps, run_id), name)
    try:
        data = safe_io.read_bytes(path, base=paths.inbox_dir(deps, run_id), max_bytes=INBOX_MAX_BYTES, missing_ok=True)
    except safe_io.SafeIOError as exc:
        return None, "inbox_" + exc.kind
    if data is None:
        return None, "inbox_missing"
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return None, "inbox_encoding"


def ingest(deps, run_id, inbox_name):
    """B20 の本体。封筒を返す（今待っている packet の今の試行の inbox でなければ、無害な重複と遅れた知らせは終了コード 0 の
    refused の封筒、ほかは IngestRefused）"""
    ctx = run_log.target_context(deps, run_id)
    packet_id, refused = _awaited_packet(deps, ctx, run_id, inbox_name)
    if refused is not None:
        return refused
    text, why = _read_inbox(deps, run_id, inbox_name)
    doc = None
    if text is not None:
        doc, why = parse_output(text)
    if doc is not None and doc["packet_id"] != packet_id:
        doc, why = None, "packet_mismatch"
    packet = load_packet(deps, run_id, packet_id) if packet_id else None
    if doc is not None and packet is None:
        doc, why = None, "packet_missing"
    if doc is not None and packet.agent is not None and packet.agent != doc["agent"]:
        doc, why = None, "agent_mismatch"
    entry = _entry_spelling(deps, run_id)
    if doc is None:
        return _invalid_envelope(deps, ctx, run_id, packet_id, packet, why, entry)
    session = _Ingest(deps, ctx, run_id, packet_id, doc["agent"])
    created = []
    updated = []
    withdrawn = []
    if doc["agent"] == VERIFIER:
        holder = {}

        def make(current):
            changes = _apply_verdicts(session, doc, packet, dict(current))
            holder["changes"] = changes
            return changes

        commit(deps, ctx, make)
        for op, finding in holder.get("changes", []):
            (withdrawn if op == "withdraw" else updated).append(finding["finding_id"])
    else:
        _process_agent(session, doc, packet)
        view = load(deps, ctx)
        if view["status"] != run_log.STATUS_OK:
            raise run_log.ChainBroken(LEDGER_NAME, view, "指摘台帳")
        prepared = []
        seen = set()
        for finding, snippet in session.drafts:
            if finding["fingerprint"] in seen:
                continue
            seen.add(finding["fingerprint"])
            existing_id = view["by_fingerprint"].get(finding["fingerprint"])
            finding["finding_id"] = existing_id or _allocate(deps, ctx)
            if snippet is not None:
                finding["snippet"] = write_snippet(deps, ctx, finding["finding_id"], *snippet)
            prepared.append((finding, snippet))

        committed = []

        def make(current):
            changes = []
            by_fp = dict((f["fingerprint"], f) for f in current.values())
            for draft, snippet in prepared:
                existing = by_fp.get(draft["fingerprint"])
                if existing is None:
                    changes.append(("create", draft))
                    created.append(draft["finding_id"])
                    committed.append(draft)
                    continue
                if existing["finding_id"] != draft["finding_id"] and snippet is not None:
                    # 読んだ後に別の実行が同じ指紋を足した: 断片を既存の ID の下に書き直す
                    draft["snippet"] = write_snippet(deps, ctx, existing["finding_id"], *snippet)
                op, merged = _merge_redetected(existing, draft, session)
                merged["snippet"] = draft["snippet"] if draft["snippet"] is not None else existing.get("snippet")
                changes.append((op, merged))
                updated.append(merged["finding_id"])
                committed.append(merged)
            return changes

        commit(deps, ctx, make)
        queue_for_verifier(deps, run_id, packet_id, committed)
    counts = {
        "created": len(created),
        "updated": len(updated),
        "withdrawn": len(withdrawn),
        "rejected": len(session.rejected),
        "blocked": sum(1 for entry_ in session.coverage if entry_["result"] == "blocked"),
        "clean": sum(1 for entry_ in session.coverage if entry_["result"] == "clean"),
    }
    run_log.append_event(
        deps,
        ctx,
        "ledger_ingest",
        {
            "packet_id": packet_id,
            "agent": doc["agent"],
            "status": "ok",
            "counts": counts,
            "coverage": session.coverage,
            "rejected": session.rejected[:MAX_REJECTED_IN_DATA],
            "hints_dropped": session.hints_dropped[:MAX_REJECTED_IN_DATA],
            "findings": sorted(set(created + updated + withdrawn)),
        },
    )
    display = [
        "台帳の取り込み（%s）: 新規 %d 件・更新 %d 件・撤回 %d 件・取り込まなかった項目 %d 件（未検証の引用など）・未判定 %d 件"
        % (packet_id, counts["created"], counts["updated"], counts["withdrawn"], counts["rejected"], counts["blocked"])
    ]
    data = {
        "packet_id": packet_id,
        "agent": doc["agent"],
        "status": "ok",
        "counts": counts,
        "rejected": session.rejected[:MAX_REJECTED_IN_DATA],
        "hints_dropped": session.hints_dropped[:MAX_REJECTED_IN_DATA],
        "created": created,
        "updated": updated,
        "withdrawn": withdrawn,
    }
    next_steps = [output.bash_next(entry, "work next --run " + run_id)] if entry else []
    return output.envelope("ledger ingest", run_id, 0, display=display, next_=next_steps, data=data)


def _allocate(deps, ctx):
    return registry.allocate_finding_id(deps, ctx.target_key)


def verify_queue_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), VERIFY_QUEUE_FILE)


def queue_for_verifier(deps, run_id, packet_id, findings):
    """finding-verifier に回す指摘を検証キュー（作業フォルダの tmp/verify-queue.json。B16 が読む）に足す。
    static・config・deps の packet の取り込みで指摘になったもの（未対応・修正確認待ち）だけ。同じ指摘は 1 回だけ"""
    path = verify_queue_path(deps, run_id)
    try:
        doc = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=PACKET_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise LedgerError("検証キュー（verify-queue.json）を読めません")
    if doc is not None and (not isinstance(doc, dict) or doc.get("schema") != VERIFY_QUEUE_SCHEMA or doc.get("run_id") != run_id or not isinstance(doc.get("items"), list)):
        raise LedgerError("検証キュー（verify-queue.json）の形が違います")
    items = list(doc["items"]) if doc is not None else []
    known = set(item.get("target_ref") for item in items if isinstance(item, dict))
    added = 0
    for finding in findings:
        if finding["state"]["value"] not in ("open", "fix_pending") or finding["finding_id"] in known:
            continue
        known.add(finding["finding_id"])
        items.append(
            {
                "target_ref": finding["finding_id"],
                "source_packet": packet_id,
                "area": finding["area"],
                "path": finding["location"]["path"],
                "line_start": finding["location"]["line_start"],
                "line_end": finding["location"]["line_end"],
                "viewpoint_id": finding["class"]["viewpoint_id"],
                "rule_id": finding["class"]["rule_id"],
                "advisory_ids": [finding["source"]["advisory_id"]] if finding.get("source") else [],
            }
        )
        added += 1
    if added or doc is None:
        queue = {"schema": VERIFY_QUEUE_SCHEMA, "run_id": run_id, "updated_at": jsonio.iso_utc(deps.now()), "items": items}
        safe_io.write_json(path, queue, paths.roots(deps))
    return added


def _invalid_envelope(deps, ctx, run_id, packet_id, packet, why, entry):
    """不正な出力: 1 回目は再発行（B17）を促し、2 回目は blocked（packet の候補と観点を未判定として記録）"""
    prior = _prior_invalid(deps, ctx, packet_id) if packet_id else 1
    attempt = max(prior + 1, (packet.attempt if packet is not None else 1))
    final = attempt >= 2 or packet_id is None
    coverage = []
    if final and packet is not None:
        viewpoints = set(packet.viewpoint_ids)
        for cand in packet.candidates.values():
            viewpoints.update(candidate_viewpoints(cand))
        coverage = [{"viewpoint_id": vid, "result": "blocked", "reason": "blocked"} for vid in sorted(viewpoints)]
    status = "blocked" if final else "invalid"
    run_log.append_event(
        deps,
        ctx,
        "ledger_ingest",
        {"packet_id": packet_id, "agent": packet.agent if packet is not None else None, "status": status, "reason": why, "attempt": attempt, "coverage": coverage},
    )
    if final:
        display = ["エージェントの出力が 2 回とも不正のため、この packet は未判定（blocked）として記録しました（理由: %s）" % why]
        next_steps = [output.bash_next(entry, "work next --run " + run_id)] if entry else []
    else:
        display = ["エージェントの出力が不正です（理由: %s）。同じ packet を 1 回だけ出し直します" % why]
        next_steps = [output.bash_next(entry, "work retry --run %s --packet %s" % (run_id, packet_id))] if entry and packet_id else []
    data = {"packet_id": packet_id, "status": status, "reason": why, "attempt": attempt, "blocked_viewpoints": len(coverage)}
    return output.envelope("ledger ingest", run_id, 0, display=display, next_=next_steps, data=data)


# ---- 抑制（受容・誤検知。acceptance.py から呼ぶ）----


def apply_suppressions(deps, ctx, effective, today):
    """effective（指紋 → 抑制）を台帳に反映する。未対応の指摘は受容（誤検知は撤回）に、抑制の外れた受容は未対応に戻す。
    期限の切れた受容は未対応に戻し、期限切れの表示のために抑制の記録は残す。{suppressed, updated, released, skipped}。
    受容・誤検知に移した先が拒否のセル（受容 × 解消・誤検知 × 解消）に当たるときだけ最新の回帰結果を null にする"""
    counts = {"suppressed": 0, "updated": 0, "released": 0, "skipped": 0}
    smap = state_map.load()

    def make(current):
        changes = []
        now = _now(deps)
        for finding in current.values():
            fp = finding["fingerprint"]
            state = finding["state"]["value"]
            suppression = finding.get("suppression")
            wanted = effective.get(fp)
            if wanted is not None:
                target = "accepted" if wanted["kind"] == "accepted" else "withdrawn"
                if state == "open":
                    updated = copy.deepcopy(finding)
                    updated["suppression"] = dict(wanted)
                    _transition(updated, target, "acceptance", now, ctx.run_id)
                    # 再発で未対応 × 解消に戻った指摘は受容 × 解消・誤検知 × 解消（拒否のセル）になるので、そのときだけ
                    # 最新の回帰結果を外す（許すセルでは残す。前の結果は台帳の連鎖の前の行に残る）
                    if not smap.is_valid(target, state_map.StateMap.result_of(updated)):
                        updated["last_regression"] = None
                    updated["updated_at"] = now
                    changes.append(("suppress", updated))
                    counts["suppressed"] += 1
                elif state == target and suppression != wanted:
                    updated = copy.deepcopy(finding)
                    updated["suppression"] = dict(wanted)
                    updated["updated_at"] = now
                    changes.append(("suppress", updated))
                    counts["updated"] += 1
                elif state != target:
                    counts["skipped"] += 1
                continue
            if suppression is None:
                continue
            if state == "accepted":
                updated = copy.deepcopy(finding)
                expired = suppression.get("expires") and jsonio.parse_date(suppression["expires"]) < today
                if not expired:
                    updated["suppression"] = None
                _transition(updated, "open", "expiry" if expired else "acceptance_removed", now, ctx.run_id)
                updated["updated_at"] = now
                changes.append(("transition", updated))
                counts["released"] += 1
            elif state == "withdrawn" and suppression.get("kind") == "false_positive":
                updated = copy.deepcopy(finding)
                updated["suppression"] = None
                _transition(updated, "open", "acceptance_removed", now, ctx.run_id)
                updated["updated_at"] = now
                changes.append(("transition", updated))
                counts["released"] += 1
        return changes

    commit(deps, ctx, make)
    return counts


# ---- 回帰結果（judge.py から呼ぶ）----


def record_regressions(deps, ctx, results):
    """results: [{finding_id, last_regression, state, confidence（level と reason か None）}]。
    状態 × 回帰結果の組と遷移を検査してから書く（判定不能は状態を進めない: 状態を渡さないか同じ状態）"""
    smap = state_map.load()

    def make(current):
        changes = []
        now = _now(deps)
        for result in results:
            finding = current.get(result.get("finding_id"))
            if finding is None:
                raise LedgerError("台帳に無い指摘です: " + str(result.get("finding_id")))
            updated = copy.deepcopy(finding)
            updated["last_regression"] = result["last_regression"]
            target = result.get("state") or updated["state"]["value"]
            if result["last_regression"]["result"] == "indeterminate" and target != updated["state"]["value"]:
                raise LedgerError("判定不能は状態を進めません: " + finding["finding_id"])
            _transition(updated, target, "regression", now, ctx.run_id)
            confidence = result.get("confidence")
            if confidence and _CONFIDENCE_RANK.get(confidence.get("level"), -1) > _CONFIDENCE_RANK[updated["confidence"]["level"]]:
                _set_confidence(updated, confidence["level"], confidence.get("reason") or "regression", now, ctx.run_id)
            updated["last_run_id"] = ctx.run_id
            updated["updated_at"] = now
            if smap.check(updated) is not None:
                raise LedgerError("状態と回帰結果の組が写像表の不整合のセルです: " + finding["finding_id"])
            changes.append(("regression", updated))
        return changes

    return commit(deps, ctx, make)


# ---- retest の対象（B22）----


def _args_selection(state):
    args = state.get("args") or {}
    ids = []
    for name in ("finding_ids", "ids"):
        value = args.get(name)
        if isinstance(value, list):
            ids.extend(item for item in value if isinstance(item, str))
    if isinstance(args.get("finding_id"), str):
        ids.append(args["finding_id"])
    report = args.get("report") or args.get("report_id")
    return ids, report if isinstance(report, str) else None


REPORT_EVENT = "report_rendered"  # report/report_render.py の EVENT_NAME（B28 が報告の完了に書く。ledger_seq は報告が映した台帳の行数）
UNRESOLVED_STATES = ("open", "fix_pending")


def report_records(deps, ctx):
    """報告の完了の記録: 報告書のある実行（core/outputs の reported_runs）ごとに、その実行記録の最後の report_rendered の ledger_seq（報告が
    映した台帳の行数。対象ごとに単調に増える）。{records: {run_id: ledger_seq}, unrecorded: [run_id], uncheckable: [run_id]}。
    unrecorded は完了の記録（ledger_seq）の無い報告（書いた後に止まった報告・記録を足す前の報告）、uncheckable は実行記録を
    検査できない報告（どちらも「最新」を決めるのに使わない）"""
    found = {"records": {}, "unrecorded": [], "uncheckable": []}
    for name in outputs.reported_runs(ctx.target_dir):
        log = run_log.load(deps, ctx, run_id=name)
        if log["status"] != run_log.STATUS_OK:
            found["uncheckable"].append(name)
            continue
        seqs = [event.get("ledger_seq") for event in log["events"] if event.get("name") == REPORT_EVENT]
        seq = seqs[-1] if seqs else None
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
            found["unrecorded"].append(name)
            continue
        found["records"][name] = seq
    return found


def latest_report(records):
    """最新の報告: 映した台帳の行数（ledger_seq）が最も大きい報告の (run_id, ledger_seq)。run_id の文字列の順は
    使わない（同じ秒の実行は時間の順にならない）。同じ行数の報告どうしは同じ台帳の時点を映すので、どれでも選ぶ指摘は同じ
    （表示の run_id だけを決めるために run_id の大きいほうにする）。無ければ (None, None)"""
    if not records:
        return None, None
    seq, run = max((seq, run) for run, seq in records.items())
    return run, seq


def _snapshot_ids(deps, ctx, seq):
    """台帳の 1〜seq 行目にある指摘の ID（その報告の時点で台帳にあった指摘）。台帳が報告の記録より短ければ検査不能"""
    view = load(deps, ctx)
    if view["status"] != run_log.STATUS_OK:
        raise run_log.ChainBroken(LEDGER_NAME, view, "指摘台帳")
    if seq > view["count"]:
        raise LedgerError("報告の完了の記録（台帳の %d 行）が台帳（%d 行）と合いません（検査不能）" % (seq, view["count"]), exit_code=12)
    return set(row["finding"]["finding_id"] for row in view["rows"] if row["seq"] <= seq)


def select_for_retest(deps, ctx, state):
    """retest の対象を決め、未対応の対象を修正確認待ちにする（retest の指定 = 修正の申告）。
    受容済み・誤検知・修正確認済み・台帳に無い ID は対象外（理由つき）。
    修正確認待ちに移すときは最新の回帰結果（last_regression）を null にする（修正確認待ち × 未解消・一部解消・解消は
    写像表の拒否のセル。前の回帰結果は台帳の連鎖の前の行に残る）。修正確認待ちのままの対象は行を書かない（台帳が受け付けた組のまま）。
    引数の無い既定の対象は「最新の報告の未解消すべて」: 最新の報告（完了の記録の台帳の行数が最も大きい報告）の
    時点で台帳にあった指摘のうち、いま未対応・修正確認待ちのもの（指摘の first_run_id・last_run_id の一致では選ばない）。報告を
    指定したとき（report=）は、その報告の時点の指摘から同じく選ぶ（完了の記録が無ければ 0 件）。完了の記録のある報告が無いときは
    台帳の未解消すべて。返り値の report・ledger_seq は使った報告、unrecorded・uncheckable は使わなかった報告の数"""
    ids, report = _args_selection(state)
    holder = {"selected": [], "excluded": [], "scope": None, "report": None, "ledger_seq": None, "unrecorded": 0, "uncheckable": 0}
    snapshot = None
    if ids:
        holder["scope"] = "ids"
    else:
        found = report_records(deps, ctx)
        holder["unrecorded"] = len(found["unrecorded"])
        holder["uncheckable"] = len(found["uncheckable"])
        if report:
            holder.update(scope="report", report=report, ledger_seq=found["records"].get(report))
        else:
            run, seq = latest_report(found["records"])
            holder.update(scope="latest_report" if run else "all_unresolved", report=run, ledger_seq=seq)
        if holder["scope"] != "all_unresolved":
            snapshot = set() if holder["ledger_seq"] is None else _snapshot_ids(deps, ctx, holder["ledger_seq"])

    def make(current):
        changes = []
        now = _now(deps)
        if ids:
            wanted = list(dict.fromkeys(ids))
        else:
            wanted = [
                fid
                for fid, finding in sorted(current.items())
                if finding["state"]["value"] in UNRESOLVED_STATES and (snapshot is None or fid in snapshot)
            ]
        for fid in wanted:
            finding = current.get(fid)
            if finding is None:
                holder["excluded"].append({"finding_id": fid, "reason": "unknown"})
                continue
            value = finding["state"]["value"]
            if value in ("accepted", "withdrawn", "fixed"):
                holder["excluded"].append({"finding_id": fid, "reason": value})
                continue
            holder["selected"].append(fid)
            if value == "open":
                updated = copy.deepcopy(finding)
                _transition(updated, "fix_pending", "retest_select", now, ctx.run_id)
                updated["last_regression"] = None
                updated["last_run_id"] = ctx.run_id
                updated["updated_at"] = now
                changes.append(("transition", updated))
        return changes

    commit(deps, ctx, make)
    return holder


_EXCLUDE_LABELS = {"accepted": "受容済み", "withdrawn": "誤検知（撤回）", "fixed": "修正確認済み", "unknown": "台帳に無い ID"}
_SCOPE_LABELS = {"latest_report": "最新の報告", "report": "指定した報告"}
EMPTY_IMPACT = "retest の対象が 0 件のため、この実行では指摘を確かめません"
EMPTY_NEXT = "確かめたい指摘の ID を指定して retest をやり直してください（指摘の ID は報告書の指摘一覧にあります）"


def _empty_reason(result):
    """対象 0 件の「何が起きたか」"""
    if result["scope"] == "report" and result["ledger_seq"] is None:
        return "指定した報告（%s）の完了の記録（台帳の位置）がありません" % result["report"]
    if result["scope"] in ("latest_report", "report"):
        return "%s（%s）の時点の指摘に、未解消（未対応・修正確認待ち）のものがありません" % (_SCOPE_LABELS[result["scope"]], result["report"])
    return "台帳に未解消（未対応・修正確認待ち）の指摘がありません"


def retest_select(deps, run_id):
    state = window.load_state(deps, run_id)
    ctx = run_log.target_context(deps, run_id, state)
    result = select_for_retest(deps, ctx, state)
    run_log.append_event(
        deps,
        ctx,
        "retest_selected",
        {"finding_ids": result["selected"], "excluded": result["excluded"], "scope": result["scope"], "report": result["report"], "ledger_seq": result["ledger_seq"]},
    )
    display = ["retest の対象: %d 件（修正確認待ちにしました）" % len(result["selected"])]
    if result["scope"] in ("latest_report", "report"):
        display.append("対象の選び方: %s（%s）の時点の指摘のうち、未解消（未対応・修正確認待ち）のもの" % (_SCOPE_LABELS[result["scope"]], result["report"]))
    elif result["scope"] == "all_unresolved":
        display.append("対象の選び方: 台帳の未解消（未対応・修正確認待ち）のすべて（完了の記録のある報告がありません）")
    if result["unrecorded"] or result["uncheckable"]:
        display.append(
            "対象の選び方に使わなかった報告: 完了の記録（台帳の位置）が無い %d 件・実行記録を検査できない %d 件" % (result["unrecorded"], result["uncheckable"])
        )
    for reason in ("accepted", "withdrawn", "fixed", "unknown"):
        count = sum(1 for item in result["excluded"] if item["reason"] == reason)
        if count:
            display.append("対象外: %s %d 件" % (_EXCLUDE_LABELS[reason], count))
    if any(item["reason"] == "accepted" for item in result["excluded"]):
        display.append("受容済みの指摘は retest の対象にしません（受容を外すには提案ファイルから消してください）")
    if not result["selected"] and result["scope"] != "ids":
        # 既定の選び方（と報告の指定）で 0 件のときは、理由と次の手段を 3 要素で出す
        display += ["何が起きたか: " + _empty_reason(result), "影響: " + EMPTY_IMPACT, "次の手段: " + EMPTY_NEXT]
    return output.envelope("retest select", run_id, 0, display=display, data=result)


# ---- 入口 ----


def main(argv, deps=None):
    """B20 `ledger ingest --run <R> --inbox <I>`・B22 `retest select --run <R>`"""
    argv = list(argv)
    deps = deps_mod.ensure(deps)
    if len(argv) == 6 and argv[:3] == ["ledger", "ingest", "--run"] and argv[4] == "--inbox" and schema.is_run_id(argv[3]) and schema.matches(schema.INBOX_NAME, argv[5]):
        return output.emit(ingest(deps, argv[3], argv[5]))
    if len(argv) == 4 and argv[:3] == ["retest", "select", "--run"] and schema.is_run_id(argv[3]):
        return output.emit(retest_select(deps, argv[3]))
    raise BBError("使い方: ledger ingest --run <run_id> --inbox <name> / retest select --run <run_id>", exit_code=2)
