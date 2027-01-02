# 承諾（B08・B09）
# - 承諾の記録の入力要求の雛形（顧客・自身または自社の検証環境）と、返事の検査（定型・雛形のまま・参照なし・承諾書のファイル）
#   不正は 1 回だけ再提示し、なお不足なら開始しない（顧客は CONSENT_MISSING。検証環境は NO_ENV）
# - 承諾の期間は聞かず、記録しない。今日が承諾書の期間の中かは、承諾書の範囲の問（B11 の ⑤。「今日の日付を許しているか」）で人が
#   確かめ、記録済みの承諾を使う実行では、承認の画面に記録した日を示す
# - 値は利用者が書いたものだけを使い、対象のリポジトリや過去の文脈から埋めない。返事の本文は残さず、ハッシュだけを残す
# - 承諾の記録（consent.json）の形と、開始の条件（顧客は静的を含む全フェーズで必須。評価の順の理由コード）
# - 置き場所は成果物の置き場所の consents/（core/outputs.py）: consent.json（判定に使う正本。登録簿と照合する）・
#   consent_yyyyMMdd.md（人が読む写し）・承諾書の写し（入力要求の任意の欄で渡されたときだけ。中身は読み取らず、そのまま写す。
#   渡されなければ、置く場所を画面で示す）
# - 承諾者の権限と承諾書の真正性はプラグインが検証できない（申告の記録）
# - 範囲を変える段の前の検査: その実行で対象を読む段を通った後は、範囲・資産区分・承諾・所有確認のトークンを変える段
#   （ask make・ask record の step=asset・env・layers、B08・B09、B10）を、状態と登録簿を変えずに止める（SCOPE_CHANGE_AFTER_READ）。
#   ask・scope_guard も使うので、どちらからも import できるこのモジュールに置く
# - 顧客の承諾の入力を受け付けた画面（B09）には FT-W を出す。個人データの取り決めと終了時の返却・削除は ⑥（この後の承認の
#   質問）で決まり、それまでは未確認のため（報告書より前に示す。固定文は FT-W の差し込みを使い、増やさない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unicodedata

import scope as common
from core import BBError, fixedtext, hiddenchars, jsonio, names, netspell, output, outputs, paths, reasons, registry, safe_io, schema
from core import deps as deps_mod

# 承諾の記録（成果物の置き場所からの相対）と、人が読む写しの名前（後ろに日付を付ける）
CONSENT_REL = outputs.CONSENTS_DIR + "/consent.json"
READABLE_STEM = "consent_"
# 承諾書の写し: 受けるファイルの種類と大きさの上限
DOCUMENT_EXTENSIONS = (
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".rtf", ".txt", ".md", ".eml", ".msg", ".htm", ".html",
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".heic",
)
DOCUMENT_MAX_BYTES = 32 * 1024 * 1024
MAX_COPIES = 1000
PHASES = ("static", "deps", "config", "dynamic")
CUSTOMER_PHASES = ("static", "deps", "config")
MAX_VALUE_LENGTH = 200
MAX_PATH_LENGTH = 1024
INPUT_NAMES = ("consent-1.txt", "consent-2.txt")
SELF_DECLARED = "self_declared"
PERIOD_NOTE = "期間は承諾書で確かめてください"
VERIFIED_BY_ROLE = "operator"

# 入力要求の雛形（顧客は顧客名・承諾書の識別子・承諾書のファイル〔任意〕。検証環境は承諾者の役割・承諾の根拠の識別子）
CUSTOMER_TEMPLATE = (
    "顧客の承諾の記録を、次の形で 1 メッセージに書いてください。氏名は書かず、役割で書きます。",
    "顧客名（組織名）:",
    "承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）:",
    "承諾書のファイル（任意。手元のファイルの絶対パス。写しを保存先の consents フォルダに置きます）:",
)
ENV_TEMPLATE = (
    "検証環境の承諾の記録を、次の形で 1 メッセージに書いてください。氏名は書かず、役割で書きます。",
    "承諾者の役割:",
    "承諾の根拠の識別子（稟議・チケット・契約書の番号など。自社が単独で管理する検証環境に限り「参照なし（自己申告）」と書けます）:",
)
REQUIRED = {
    "customer": ("customer_name", "document_ref"),
    "env": ("approver_role", "basis_ref"),
}
# 書かなくてよい欄（空欄と「なし」などの定型の値は、書かなかったものとして扱う）
OPTIONAL = {"customer": ("document_file",), "env": ()}
# 欄の見出しの頭（長いものから当てる）
FIELD_LABELS = (
    ("basis_ref", ("承諾の根拠の識別子", "承諾の根拠", "根拠の識別子")),
    ("document_ref", ("承諾書の識別子",)),
    ("document_file", ("承諾書のファイル",)),
    ("approver_role", ("承諾者の役割",)),
    ("customer_name", ("顧客名",)),
)
FIELD_NAMES = {
    "customer_name": "顧客名",
    "document_ref": "承諾書の識別子",
    "document_file": "承諾書のファイル",
    "approver_role": "承諾者の役割",
    "basis_ref": "承諾の根拠の識別子",
}
PROBLEM_TEXT = {
    "missing": "空欄です",
    "duplicate": "2 回書かれています",
    "control": "使えない文字があります",
    "too_long": "長すぎます（%d 文字まで）" % MAX_VALUE_LENGTH,
    "template": "雛形のままです",
    "boilerplate": "「なし」「N/A」などの定型の値は使えません",
    "reference_none": "「参照なし」はこの資産では使えません（自社が単独で管理する検証環境だけ）",
    "file_not_absolute": "手元のファイルの絶対パスで書いてください",
    "file_network": "ネットワークの場所は読みません（手元に写してから、そのパスを書いてください）",
    "file_type": "受けられない種類のファイルです（PDF・Word・Excel・PowerPoint・テキスト・メール・画像）",
    "file_missing": "ファイルが見つからないか、リンクです",
    "file_too_large": "ファイルが大きすぎます（%d MiB まで）" % (DOCUMENT_MAX_BYTES // (1024 * 1024)),
    "file_unreadable": "ファイルを読めません",
    "encoding": "文字コードを読めません（UTF-8 で書いてください）",
}
_BOILERPLATE = frozenset(
    (
        "なし",
        "無し",
        "ナシ",
        "特になし",
        "とくになし",
        "該当なし",
        "n/a",
        "na",
        "none",
        "null",
        "nil",
        "-",
        "--",
        "ー",
        "―",
        "—",
        "不明",
        "未定",
        "tbd",
        "空欄",
        "?",
        "？",
        "省略",
        "未記入",
        "x",
        "xx",
        "xxx",
        "...",
        "…",
        # 前の値を指す書き方（顧客名・承諾書の識別子は毎回その値を書いてもらう。過去の文脈から埋めない）
        "同上",
        "同前",
        "上に同じ",
        "上記と同じ",
        "前回と同じ",
        "前回同様",
        "前回のとおり",
        "前回通り",
    )
)
_REFERENCE_NONE = ("参照なし", "参照なし(自己申告)", "参照なし（自己申告）", "参照無し")
_TEMPLATE_VALUES = ("yyyy-mm-dd", "契約書番号・メールの件名とスレッド id・チケット番号など")
_COLONS = (":", "：")

_STR = schema.Str
_ANSWERS = {
    "diagnosis_allowed": ("yes", "partial", "no", "unknown"),
    "ai_processing_allowed": ("yes", "partial", "no", "unknown"),
    "personal_data": ("yes", "no", "unknown", "not_applicable"),
    "return_deletion": ("yes", "no", "unknown", "not_applicable"),
}


def _contract_item(answers):
    return schema.Obj(
        required={"answer": _STR(enum=answers), "date": schema.Nullable(schema.Date()), "ref": schema.Nullable(_STR(min_len=1, max_len=512))}
    )


# 承諾書の写し（写した名前・元の名前・ハッシュ・大きさ。置いた場所は同じ consents/）
DOCUMENT_SPEC = schema.Obj(
    required={
        "name": _STR(min_len=1, max_len=255),
        "stored_as": _STR(min_len=1, max_len=255),
        "sha256": _STR(pattern=schema.SHA256),
        "bytes": schema.Int(minimum=0, maximum=DOCUMENT_MAX_BYTES),
    }
)
CONSENT_SPEC = schema.Obj(
    required={
        "schema": schema.Const("bb.consent/2"),
        "asset_class": _STR(enum=("self", "company", "customer")),
        "customer": schema.Nullable(schema.Obj(required={"name": _STR(min_len=1, max_len=MAX_VALUE_LENGTH), "key": _STR(pattern=schema.SHA256)})),
        "document_ref": _STR(min_len=1, max_len=512),
        "basis_ref": schema.Nullable(_STR(min_len=1, max_len=512)),
        "document": schema.Nullable(DOCUMENT_SPEC),
        "approver_role": _STR(min_len=1, max_len=MAX_VALUE_LENGTH),
        "allowed_phases": schema.Arr(_STR(enum=PHASES), min_items=1, max_items=len(PHASES)),
        "allowed_actions": schema.Arr(_STR(min_len=1, max_len=64), max_items=64),
        "scope_coverage": schema.Nullable(_STR(enum=("full", "partial"))),
        "contract": schema.Nullable(schema.Obj(required=dict((name, _contract_item(values)) for name, values in _ANSWERS.items()))),
        "verified_by_role": schema.Nullable(_STR(min_len=1, max_len=64)),
        "verified_at": schema.Nullable(schema.Time()),
        "approver_authority_confirmed": schema.Nullable(schema.Bool()),
        "input_sha256": _STR(pattern=schema.SHA256),
        "run_id": _STR(pattern=schema.RUN_ID),
        "created_at": schema.Time(),
    }
)


# ---- 記録の形と開始の条件 ----


def validate_consent(doc):
    """形と意味の検査（誤りの一覧。空なら使える）"""
    errors = schema.validate(doc, CONSENT_SPEC)
    if errors:
        return errors
    if len(set(doc["allowed_phases"])) != len(doc["allowed_phases"]):
        errors.append("$.allowed_phases: 重複")
    if doc["asset_class"] == "customer":
        for name in ("customer", "scope_coverage", "contract", "verified_by_role", "verified_at", "approver_authority_confirmed"):
            if doc[name] is None:
                errors.append("$.%s: 顧客は必須" % name)
        if "dynamic" in doc["allowed_phases"]:
            errors.append("$.allowed_phases: 顧客は 0.1.0 で動的確認を持てない")
    else:
        if doc["customer"] is not None:
            errors.append("$.customer: 自身・自社に顧客は無い")
        if doc["basis_ref"] is None:
            errors.append("$.basis_ref: 自身・自社は必須")
        if doc["document"] is not None:
            errors.append("$.document: 承諾書の写しは顧客の資産だけ")
    return errors


def load_consent(deps, loc):
    """(承諾の記録か None, 状態)。登録簿と一致し、形の通るものだけを返す"""
    if loc is None:
        return None, registry.FILE_MISSING
    doc, status = common.read_output_registered(deps, loc, CONSENT_REL)
    if status != registry.FILE_OK:
        return None, status
    if validate_consent(doc):
        return None, "invalid"
    return doc, registry.FILE_OK


def read_for_entry(deps, entry):
    """登録簿の対象の登録（entry）から承諾の記録を読む（開始前の検査〔B05〕用。(obj か None, 状態)。形は確かめない）"""
    return common.read_output_registered(deps, common.Location(entry), CONSENT_REL)


def recorded_day(doc, tz):
    """承諾を記録した日（利用者の地域の日付。YYYY-MM-DD）"""
    return jsonio.parse_iso_utc(doc["created_at"]).astimezone(tz).date().isoformat()


def record_text(doc, tz):
    """記録した承諾の 1 行（承諾書か根拠の参照と、記録した日。期間は記録しないので、承諾書で確かめてもらう）"""
    if not isinstance(doc, dict) or validate_consent(doc):
        return "未記録"
    reference = "参照なし（自己申告）" if doc["document_ref"] == SELF_DECLARED else doc["document_ref"]
    return "%s（%s に記録。%s）" % (reference, recorded_day(doc, tz), PERIOD_NOTE)


def _confirmed(item):
    """yes で日付のある回答だけを確認済みとする（日付の無い yes は未確認）"""
    return isinstance(item, dict) and item.get("answer") == "yes" and bool(item.get("date"))


def gate_codes(asset_class, doc, phase="static"):
    """顧客の資産の開始の条件を満たさない理由コード（評価の順。空なら開始できる）。自身・自社の静的・依存・設定は承諾の記録を求めない"""
    if asset_class != "customer":
        return []
    codes = []
    if phase == "dynamic":
        codes.append("CUSTOMER_DYNAMIC_UNSUPPORTED")
    if not isinstance(doc, dict) or validate_consent(doc) or doc["asset_class"] != "customer":
        codes.append("CONSENT_MISSING")
        return reasons.book().sort(codes)
    if doc["approver_authority_confirmed"] is not True or not doc["verified_by_role"] or not doc["verified_at"]:
        codes.append("CONSENT_MISSING")
    contract = doc["contract"]
    diagnosis = contract["diagnosis_allowed"]["answer"]
    # 範囲外（CONSENT_SCOPE）: ⑤ が一部のみ・AI 処理の了解が一部のみ・診断の種類が許可の外。⑤ が含まない・不明は CONTRACT_UNCONFIRMED
    if (
        diagnosis == "partial"
        or (doc["scope_coverage"] != "full" and diagnosis == "yes")
        or (phase != "dynamic" and phase not in doc["allowed_phases"])
        or contract["ai_processing_allowed"]["answer"] == "partial"
    ):
        codes.append("CONSENT_SCOPE")
    if not _confirmed(contract["ai_processing_allowed"]):
        codes.append("AI_PROCESSING_UNCONFIRMED")
    if not _confirmed(contract["diagnosis_allowed"]):
        codes.append("CONTRACT_UNCONFIRMED")
    return reasons.book().sort(codes)


# 顧客の資産の動的確認の未対応。顧客の資産の retest で動的のフェーズに当たる場面（B05 の封筒・B11 と B12 の
# 動的環境の入力・B14 の計画）は、固定文 FT-M.customer と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素を display に出す。何が起きたか・
# 次の手段は理由コードの一覧の逐語、影響は一覧が null（場面から作る）なので retest の文（B14 の未実施の 3 要素と同じ）。
# preflight が読める scope のモジュールはこれだけなので、ここに置く
CUSTOMER_DYNAMIC_CODE = "CUSTOMER_DYNAMIC_UNSUPPORTED"
RETEST_STATIC_ONLY_IMPACT = "動的確認を行わず、静的の再検査だけを行う"


def customer_dynamic_lines(others=()):
    """[FT-M.customer, 何が起きたか, 影響, 次の手段]。others は同時に当たった理由コード（3 要素の others に入れる）"""
    stop = reasons.book().stop(CUSTOMER_DYNAMIC_CODE, impact=RETEST_STATIC_ONLY_IMPACT, others=others)
    return [fixedtext.get("FT-M.customer")] + reasons.display_lines(stop)


def env_consent_codes(doc):
    """自身・自社の検証環境（local 以外）の承諾の記録の不足（空なら足りる）"""
    if not isinstance(doc, dict) or validate_consent(doc) or doc["asset_class"] == "customer":
        return ["NO_ENV"]
    if "dynamic" not in doc["allowed_phases"]:
        return ["CONSENT_SCOPE"]
    return []


# FT-W の〈〉に入れる項目名（report/report_render.py の CONTRACT_ITEMS と同じ値）
CONTRACT_ITEM_NAMES = ("個人データの扱い", "契約終了時の返却と削除")


def contract_warnings(doc):
    """個人データの取り決め・終了時の返却と削除が未確認の項目名（FT-W・FT-L に出す。続行はできる）"""
    if not isinstance(doc, dict) or not isinstance(doc.get("contract"), dict):
        return []
    names = []
    if not _confirmed(doc["contract"]["personal_data"]):
        names.append(CONTRACT_ITEM_NAMES[0])
    if not _confirmed(doc["contract"]["return_deletion"]):
        names.append(CONTRACT_ITEM_NAMES[1])
    return names


def warning_line(names):
    """FT-W の差し込み（〈…〉を未確認の項目名に置き換える）"""
    text = fixedtext.get("FT-W")
    start = text.find("〈")
    end = text.find("〉", start)
    if start < 0 or end < 0:
        return text
    return text[:start] + "・".join(names) + text[end + 1 :]


# ---- 範囲を変える段の前の検査 ----

# 対象を読む段（B15〜B20・B22〜B30）。dispatch が state.read_steps に残す段の ID（起動した時点で、終了コードによらず記録）と、
# state.steps に残す命令の名前（終了コード 0 で終えたもの）の両方で数える（read_steps が無い古い状態は steps だけ）。
# read_steps は読む段だけを記録する欄なので、形の分からない要素も読んだ印として数える（止める側に倒す）。
# B21（acceptance check）は範囲の確定の段で ① の前に呼ぶので数えない
READ_STEP_IDS = tuple("B%02d" % number for number in list(range(15, 21)) + list(range(22, 31)))
READ_STEP_CMDS = (
    "inventory scan",
    "work next",
    "work retry",
    "intel lockfiles",
    "intel query",
    "ledger ingest",
    "retest select",
    "retest version",
    "retest static",
    "probe prepare",
    "probe run",
    "retest judge",
    "report render",
    "ledger nsm",
    "tree verify",
)
# ask make・ask record のうち範囲を変える step（approve・retest・rerun は範囲を変えないので対象外）
SCOPE_CHANGE_STEPS = ("asset", "env", "layers")
SCOPE_CHANGE_CODE = "SCOPE_CHANGE_AFTER_READ"


def read_steps(state):
    """その実行で起動した・通った対象を読む段（state.read_steps の段の ID と、state.steps の命令の名前。無ければ空）"""
    if not isinstance(state, dict):
        return []
    steps = state.get("steps") if isinstance(state.get("steps"), list) else []
    done = [step["cmd"] for step in steps if isinstance(step, dict) and step.get("cmd") in READ_STEP_CMDS]
    started = state.get("read_steps")
    if isinstance(started, list):
        done.extend(item if isinstance(item, str) else jsonio.canonical(item)[:64] for item in started)
    elif started is not None:
        done.append("read_steps")
    return done


def scope_change_refusal(cmd, run_id, state):
    """範囲を変える段を、その実行で対象を読む段の後に呼んだときの停止の封筒（終了コード 10。何も書かない）。読む前なら None。
    display は止めた理由と次の手段（3 要素）だけ。次の手段には、この対象の scope-only の起動の形を足す"""
    done = read_steps(state)
    if not done:
        return None
    target = state.get("target_realpath")
    next_extra = '（この対象: %s target="%s" scope-only）' % (names.command("audit"), target) if isinstance(target, str) and target else None
    return common.stop_envelope(cmd, run_id, SCOPE_CHANGE_CODE, next_extra=next_extra, data={"refused": cmd, "read_steps": sorted(set(done))})


# ---- 入力要求の返事の検査 ----


def _normalize(value):
    return unicodedata.normalize("NFKC", value).strip()


def _split_lines(text):
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [line for line in lines if line]
    if len(lines) == 1:
        for separator in (" / ", "／", " | "):
            if separator in lines[0]:
                return [part.strip() for part in lines[0].split(separator) if part.strip()]
    return lines


def _field_of(label):
    label = _normalize(label)
    for name, heads in FIELD_LABELS:
        for head in heads:
            if label.startswith(head):
                return name
    return None


def _split_label(line):
    positions = [line.find(colon) for colon in _COLONS if colon in line]
    if not positions:
        return None, None
    cut = min(positions)
    return line[:cut], line[cut + 1 :]


def parse_input(text):
    """返事の本文を欄ごとに分ける。({欄: 値}, [重複した欄])"""
    values = {}
    duplicates = []
    for line in _split_lines(text):
        label, value = _split_label(line)
        if label is None:
            continue
        name = _field_of(label)
        if name is None:
            continue
        if name in values:
            duplicates.append(name)
            continue
        values[name] = value
    return values, duplicates


def _has_control(value):
    for ch in value:
        # 書式の文字（Cf）は Python の Unicode の版によらない判定（core/hiddenchars.is_format。3.9 で未割り当ての文字も当てる）
        if ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F or hiddenchars.is_format(ch) or unicodedata.category(ch) in ("Zl", "Zp"):
            return True
    return False


def value_problem(value):
    """1 つの値の問題（None なら使える）"""
    if value is None:
        return "missing"
    normalized = _normalize(value)
    if normalized == "":
        return "missing"
    if _has_control(normalized):
        return "control"
    if len(normalized) > MAX_VALUE_LENGTH:
        return "too_long"
    lowered = normalized.lower()
    if "〈" in normalized or "〉" in normalized or lowered in _TEMPLATE_VALUES:
        return "template"
    if lowered in _BOILERPLATE:
        return "boilerplate"
    return None


def is_reference_none(value):
    return isinstance(value, str) and _normalize(value) in [_normalize(item) for item in _REFERENCE_NONE]


def document_problem(path):
    """承諾書のファイルの欄の値の問題（None なら写せる）。中身は解釈しない"""
    if netspell.path_network(path):
        return "file_network"
    if not os.path.isabs(path):
        return "file_not_absolute"
    if os.path.splitext(path)[1].lower() not in DOCUMENT_EXTENSIONS:
        return "file_type"
    try:
        if not safe_io.is_file_nofollow(path):
            return "file_missing"
    except (OSError, ValueError):
        return "file_missing"
    return None


def _strip_quotes(value):
    """エクスプローラーの「パスのコピー」が付ける前後の二重引用符を外す"""
    value = value.strip()
    return value[1:-1].strip() if len(value) >= 2 and value[0] == value[-1] == '"' else value


def _optional_value(name, value):
    """書かなくてよい欄の (値か None, 問題か None)"""
    if value is None or _normalize(value) == "" or _normalize(value).lower() in _BOILERPLATE:
        return None, None
    # パスは NFKC にそろえない（全角の文字などを含む名前のファイルを開けなくなるため）
    path = _strip_quotes(value)
    if _has_control(path):
        return None, "control"
    if len(path) > MAX_PATH_LENGTH:
        return None, "too_long"
    problem = document_problem(path)
    return (None, problem) if problem else (path, None)


def check_input(text, kind, allow_self_declared=False):
    """返事を検査して ({欄: 値}, [{"field", "problem"}]) を返す。kind は customer か env"""
    if text is None:
        return {}, [{"field": None, "problem": "encoding"}]
    raw, duplicates = parse_input(text)
    errors = [{"field": name, "problem": "duplicate"} for name in duplicates]
    values = {}
    for name in REQUIRED[kind]:
        value = raw.get(name)
        if name in ("document_ref", "basis_ref") and is_reference_none(value):
            if kind == "env" and allow_self_declared:
                values[name] = SELF_DECLARED
            else:
                errors.append({"field": name, "problem": "reference_none"})
            continue
        problem = value_problem(value)
        if problem is not None:
            errors.append({"field": name, "problem": problem})
            continue
        values[name] = _normalize(value)
    for name in OPTIONAL[kind]:
        values[name], problem = _optional_value(name, raw.get(name))
        if problem is not None:
            errors.append({"field": name, "problem": problem})
    return values, errors


def error_lines(errors):
    lines = []
    for error in errors:
        name = FIELD_NAMES.get(error["field"], "返事")
        lines.append("  %s: %s" % (name, PROBLEM_TEXT.get(error["problem"], error["problem"])))
    return lines


# ---- 記録を作る（B12 の承認のときに ask.py が呼ぶ）----


def customer_record(deps, run_id, consent_input, approver, coverage, contract_selected):
    """顧客の承諾の記録。approver は access_admin・delegate、coverage は full・partial・unknown、
    contract_selected は ⑥ で選んだ項目（ai・personal・return）の集合"""
    today = common.today(deps).isoformat()
    ref = consent_input["document_ref"]

    def item(selected):
        return {"answer": "yes", "date": today, "ref": ref} if selected else {"answer": "unknown", "date": None, "ref": None}

    diagnosis = {"full": "yes", "partial": "partial"}.get(coverage, "unknown")
    contract = {
        "diagnosis_allowed": {"answer": diagnosis, "date": today if diagnosis != "unknown" else None, "ref": ref if diagnosis != "unknown" else None},
        "ai_processing_allowed": item("ai" in contract_selected),
        "personal_data": item("personal" in contract_selected),
        "return_deletion": item("return" in contract_selected),
    }
    name = consent_input["customer_name"]
    return {
        "schema": "bb.consent/2",
        "asset_class": "customer",
        "customer": {"name": name, "key": paths.customer_key(name)},
        "document_ref": ref,
        "basis_ref": None,
        # 承諾書の写しは save_consent が置いてから入れる
        "document": None,
        "approver_role": approver,
        "allowed_phases": list(CUSTOMER_PHASES),
        "allowed_actions": [],
        "scope_coverage": "full" if coverage == "full" else "partial",
        "contract": contract,
        "verified_by_role": VERIFIED_BY_ROLE,
        "verified_at": common.now_iso(deps),
        "approver_authority_confirmed": approver in ("access_admin", "delegate"),
        "input_sha256": consent_input["input_sha256"],
        "run_id": run_id,
        "created_at": common.now_iso(deps),
    }


def env_record(deps, run_id, consent_input, asset_class, allowed_actions):
    """自身・自社の検証環境の承諾の記録（local 以外の動的確認）"""
    basis = consent_input["basis_ref"]
    return {
        "schema": "bb.consent/2",
        "asset_class": asset_class,
        "customer": None,
        "document_ref": basis,
        "basis_ref": basis,
        "document": None,
        "approver_role": consent_input["approver_role"],
        "allowed_phases": list(PHASES),
        "allowed_actions": list(allowed_actions)[:64],
        "scope_coverage": None,
        "contract": None,
        "verified_by_role": None,
        "verified_at": None,
        "approver_authority_confirmed": None,
        "input_sha256": consent_input["input_sha256"],
        "run_id": run_id,
        "created_at": common.now_iso(deps),
    }


def document_info(path):
    """承諾書のファイルの {name, sha256, bytes}（B09 が入力の時に求め、B12 が写すときに同じ物か確かめる）。(情報か None, 問題か None)"""
    try:
        data = safe_io.read_bytes(path, max_bytes=DOCUMENT_MAX_BYTES)
    except safe_io.SafeIOError as exc:
        return None, {"too_large": "file_too_large", "missing": "file_missing", "link": "file_missing", "not_file": "file_missing"}.get(
            exc.kind, "file_unreadable"
        )
    except (OSError, ValueError):
        return None, "file_unreadable"
    return {"name": os.path.basename(path)[:255], "sha256": jsonio.sha256_hex(data), "bytes": len(data)}, None


def _document_name(path):
    """写しの名前（元の名前のまま。使えない文字だけを置き換え、拡張子は残す）"""
    stem, extension = os.path.splitext(os.path.basename(path))
    return outputs.folder_name(stem) + extension.lower()


def _numbered(folder, name, data):
    """folder の中で使える名前: 無い名前か、中身が同じファイルの名前。別の中身の同じ名前があれば _2 から番号を付ける（上書きしない）"""
    stem, extension = os.path.splitext(name)
    for number in range(1, MAX_COPIES):
        candidate = name if number == 1 else "%s_%d%s" % (stem, number, extension)
        path = os.path.join(folder, candidate)
        if not safe_io.exists(path):
            return candidate, False
        try:
            if safe_io.read_bytes(path, max_bytes=DOCUMENT_MAX_BYTES) == data:
                return candidate, True
        except safe_io.SafeIOError:
            continue
    raise safe_io.SafeIOError("exists", "同じ名前のファイルの番号が上限に達しました")


def _put(place, name, data):
    """consents/ に置く（同じ中身があれば書かない）。置いた名前"""
    folder = place.path(outputs.CONSENTS_DIR)
    stored, same = _numbered(folder, name, data)
    if not same:
        safe_io.write_bytes(os.path.join(folder, stored), data, place.roots())
    return stored


def _failure(exc):
    """画面に出す失敗の理由（OSError の文にはパスが入るので、種類だけにする）"""
    return str(exc) if isinstance(exc, safe_io.SafeIOError) else exc.__class__.__name__


def _store_document(place, source):
    """承諾書のファイルを、入力の時と同じ中身のときだけ consents/ へ写す。(記録の document か None, 写せなかった理由の文か None)"""
    path = source["path"]
    try:
        data = safe_io.read_bytes(path, max_bytes=DOCUMENT_MAX_BYTES)
    except (safe_io.SafeIOError, OSError, ValueError):
        return None, "ファイルを読めません"
    if jsonio.sha256_hex(data) != source["sha256"]:
        return None, "入力の後にファイルの中身が変わりました"
    try:
        stored = _put(place, _document_name(path), data)
    except (safe_io.SafeIOError, OSError) as exc:
        return None, _failure(exc)
    return {"name": source["name"], "stored_as": stored, "sha256": source["sha256"], "bytes": len(data)}, None


_ANSWER_LABELS = {
    "yes": "確認済み", "partial": "一部のみ", "no": "許していない", "unknown": "未確認", "not_applicable": "該当なし",
}
_APPROVER_LABELS = {"access_admin": "顧客のアクセス管理者", "delegate": "委任を受けた顧客の担当者"}
_PHASE_LABELS = {"static": "静的", "deps": "依存", "config": "設定", "dynamic": "動的確認"}
_MD_SPECIAL = frozenset("\\`*_[]<>|&~#")


def _cell(value):
    """人が読む写しの表のセル（改行と隠し文字を除き、記号を逃がす）"""
    text = " ".join("".join(" " if hiddenchars.is_hidden(ch) else ch for ch in str(value)).split())
    return "".join("\\" + ch if ch in _MD_SPECIAL else ch for ch in text)


def _answer(item):
    text = _ANSWER_LABELS.get(item["answer"], item["answer"])
    return "%s（%s）" % (text, item["date"]) if item.get("date") else text


def readable(doc, target_name, tz):
    """承諾の記録の、人が読む写し（Markdown）"""
    customer = doc["asset_class"] == "customer"
    rows = [("資産の区分", "受託開発先の顧客の資産" if customer else "自分または自社の資産（検証環境）")]
    if customer:
        contract = doc["contract"]
        rows += [("顧客", doc["customer"]["name"]), ("承諾書の識別子", doc["document_ref"])]
        document = doc["document"]
        if document is None:
            rows.append(("承諾書の写し", "ありません（このフォルダに置いてください）"))
        else:
            rows.append(("承諾書の写し", "%s（%d バイト・SHA-256 %s）" % (document["stored_as"], document["bytes"], document["sha256"])))
        rows += [
            ("承諾者", _APPROVER_LABELS.get(doc["approver_role"], doc["approver_role"])),
            ("承諾書の範囲（この診断の対象・種類・記録の日）", "許している" if doc["scope_coverage"] == "full" else "一部のみ"),
            ("AI サービスでの処理", _answer(contract["ai_processing_allowed"])),
            ("個人データの取り決め", _answer(contract["personal_data"])),
            ("返却・削除の取り決め", _answer(contract["return_deletion"])),
        ]
    else:
        basis = "参照なし（自己申告）" if doc["basis_ref"] == SELF_DECLARED else doc["basis_ref"]
        rows += [("承諾者の役割", doc["approver_role"]), ("承諾の根拠", basis)]
    rows += [
        ("許可された診断", "・".join(_PHASE_LABELS.get(phase, phase) for phase in doc["allowed_phases"])),
        ("記録した日", recorded_day(doc, tz)),
        ("実行 ID", doc["run_id"]),
    ]
    lines = [
        "# 承諾の記録（%s）" % _cell(target_name),
        "",
        "利用者の申告と確認の結果の写しです。承諾者の権限と承諾書の真正性は、プラグインでは確かめられません。%s。" % PERIOD_NOTE,
        "判定に使う正本は同じフォルダの consent.json です（書き換えると、次の診断で使えなくなります）。",
        "",
        "| 項目 | 内容 |",
        "|---|---|",
    ]
    return "\n".join(lines + ["| %s | %s |" % (_cell(name), _cell(value)) for name, value in rows]) + "\n"


def save_consent(deps, loc, doc, run_id, source=None):
    """承諾の記録を consents/ に置く。source は承諾書のファイル（B09 が確かめた {path, name, sha256, bytes}。無ければ None）。
    (書いた記録, 画面に出す行)。承諾書を写せなくても記録は残し、置く場所を行で示す"""
    doc = dict(doc)
    errors = validate_consent(doc)
    if errors:
        raise BBError("承諾の記録に書く値の形が違います: " + errors[0], exit_code=1)
    place = common.output_of(deps, loc, create=True)
    folder = place.path(outputs.CONSENTS_DIR)
    safe_io.ensure_dir(folder, place.roots())
    shown = safe_io.to_slash(folder)
    lines = ["承諾の記録の保存先: " + shown]
    if place.fallback_line():
        lines.append(place.fallback_line())
    if source is not None:
        doc["document"], problem = _store_document(place, source)
        if problem:
            lines.append("承諾書の写しを保存できませんでした（%s）" % problem)
        else:
            lines.append("承諾書の写し: " + doc["document"]["stored_as"])
    if doc["asset_class"] == "customer" and doc["document"] is None:
        lines.append("承諾書の写し（ファイル）は、上の保存先のフォルダに置いてください")
    common.write_output_registered(deps, loc, place, CONSENT_REL, "consent", doc, run_id)
    day = common.today(deps).strftime("%Y%m%d")
    try:
        _put(place, "%s%s.md" % (READABLE_STEM, day), readable(doc, place.name, deps.local_tz).encode("utf-8"))
    except (safe_io.SafeIOError, OSError) as exc:
        lines.append("承諾の記録の、人が読む写しを保存できませんでした（%s）。判定に使う記録は保存しました" % _failure(exc))
    return doc, lines


# ---- B08・B09 ----


def _asset_of(deps, state, run_doc):
    """この実行の資産区分（この実行の ① の回答が先。無ければ登録済みの scope）"""
    asset = run_doc.get("asset") if isinstance(run_doc.get("asset"), dict) else None
    if asset and asset.get("class") in ("self", "company", "customer"):
        return asset["class"]
    from scope import scope_guard

    try:
        doc, _status, _loc = scope_guard.load_scope(deps, state)
    except BBError:
        doc = None
    return doc["asset_class"] if doc else None


def _kind_of(asset_class):
    if asset_class == "customer":
        return "customer"
    if asset_class in ("self", "company"):
        return "env"
    return None


def _missing_code(kind):
    return "CONSENT_MISSING" if kind == "customer" else "NO_ENV"


def _impact(kind):
    return None if kind == "customer" else "動的確認を始めていない"


def _self_declared_allowed(run_doc):
    """「参照なし（自己申告）」は、自社の担当者が設定を変更でき（①=できる）、第三者の層が無い検証環境だけ"""
    draft = run_doc.get("env_draft") if isinstance(run_doc.get("env_draft"), dict) else {}
    return draft.get("admin_can_change") == "yes" and not draft.get("layers")


def template(deps, run_id):
    cmd = "consent template"
    state = common.load_state(deps, run_id)
    refused = scope_change_refusal(cmd, run_id, state)
    if refused is not None:
        return refused
    run_doc = common.load_run_doc(deps, run_id)
    kind = _kind_of(_asset_of(deps, state, run_doc))
    if kind is None:
        raise BBError("資産区分が決まっていません（ask make --step asset の後に呼んでください）", exit_code=1)
    attended = common.attended_value(state)
    if attended != "interactive":
        return common.stop_envelope(
            cmd, run_id, _missing_code(kind), impact=_impact(kind), display=["非対話では承諾の記録の入力要求に答えられないため、開始しません"]
        )
    attempts = state.get("consent_attempts") or 0
    if attempts >= len(INPUT_NAMES):
        return common.stop_envelope(cmd, run_id, _missing_code(kind), impact=_impact(kind), display=["承諾の記録の入力の再提示は 1 回までです"])
    name = INPUT_NAMES[min(attempts, len(INPUT_NAMES) - 1)]
    lines = list(CUSTOMER_TEMPLATE if kind == "customer" else ENV_TEMPLATE)
    path = common.inbox_path(deps, run_id, name)
    entry = common.entry_spelling(deps, run_id)
    next_steps = [output.write_next(safe_io.to_slash(path)), output.bash_next(entry, "consent check --run %s --inbox %s" % (run_id, name))]
    data = {"kind": kind, "inbox_name": name, "inbox": safe_io.to_slash(path), "template": lines, "attempt": attempts + 1}
    return output.envelope(cmd, run_id, 0, display=lines, next_=next_steps, data=data)


def check(deps, run_id, inbox_name):
    cmd = "consent check"
    state = common.load_state(deps, run_id)
    refused = scope_change_refusal(cmd, run_id, state)
    if refused is not None:
        return refused
    run_doc = common.load_run_doc(deps, run_id)
    asset_class = _asset_of(deps, state, run_doc)
    kind = _kind_of(asset_class)
    if kind is None:
        raise BBError("資産区分が決まっていません（ask make --step asset の後に呼んでください）", exit_code=1)
    attended = common.attended_value(state)
    if attended != "interactive":
        return common.stop_envelope(
            cmd, run_id, _missing_code(kind), impact=_impact(kind), display=["非対話では承諾の記録の入力要求に答えられないため、開始しません"]
        )
    data_bytes = common.read_inbox_bytes(deps, run_id, inbox_name)
    text = common.decode_text(data_bytes)
    values, errors = check_input(text, kind, allow_self_declared=(kind == "env" and _self_declared_allowed(run_doc)))
    document = None
    if values.get("document_file") and not errors:
        document, problem = document_info(values["document_file"])
        if problem:
            errors.append({"field": "document_file", "problem": problem})
        else:
            document["path"] = values["document_file"]
    entry = common.entry_spelling(deps, run_id)
    if errors:
        before = state.get("consent_attempts") or 0
        state["consent_attempts"] = before + 1
        common.save_state(deps, run_id, state)
        lines = ["承諾の記録の入力に足りない・正しくない欄があります:"] + error_lines(errors)
        data = {"kind": kind, "accepted": False, "errors": errors, "attempt": before + 1}
        if before >= 1:
            return common.stop_envelope(cmd, run_id, _missing_code(kind), impact=_impact(kind), display=lines, data=data)
        name = INPUT_NAMES[1]
        path = common.inbox_path(deps, run_id, name)
        lines.append("もう一度、次の形で書いてください（再提示は 1 回だけです）:")
        lines.extend(CUSTOMER_TEMPLATE if kind == "customer" else ENV_TEMPLATE)
        data.update({"retry": True, "inbox_name": name, "inbox": safe_io.to_slash(path)})
        next_steps = [output.write_next(safe_io.to_slash(path)), output.bash_next(entry, "consent check --run %s --inbox %s" % (run_id, name))]
        return output.envelope(cmd, run_id, 0, display=lines, next_=next_steps, data=data)
    record = dict((name, value) for name, value in values.items() if name != "document_file")
    record.update({"kind": kind, "document": document, "input_sha256": jsonio.sha256_hex(data_bytes), "at": common.now_iso(deps)})
    run_doc["consent_input"] = record
    common.save_run_doc(deps, run_id, run_doc)
    display = []
    data = {"kind": kind, "accepted": True, "attempt": (state.get("consent_attempts") or 0) + 1}
    if kind == "customer":
        loc = common.location(deps, state, asset_class="customer", customer_name=values["customer_name"], create=True)
        from scope import ask

        ask.flush_records(deps, run_id, loc)
        display.append(
            "承諾の記録（入力）: 顧客 %s・承諾書 %s%s"
            % (values["customer_name"], values["document_ref"], "・承諾書のファイル " + document["name"] if document else "")
        )
        display.append("承諾者・承諾書の範囲・契約の確認と実行の承認は、次の質問で確かめます")
        # 個人データの取り決め・終了時の返却と削除は ⑥（次の質問）で決まる。それまでは未確認なので FT-W を出す
        display.append(warning_line(list(CONTRACT_ITEM_NAMES)))
        data["target_dir"] = loc.target_dir
    else:
        basis = "参照なし（自己申告）" if values["basis_ref"] == SELF_DECLARED else values["basis_ref"]
        display.append("承諾の記録（入力）: 承諾者の役割 %s・根拠 %s" % (values["approver_role"], basis))
    display.append("承諾者の権限と承諾書の真正性はプラグインでは確かめられません（申告の記録です）")
    from scope import scope_guard

    next_steps = []
    pending = scope_guard.rerun_pending(deps, common.load_state(deps, run_id), run_doc)
    if pending:
        # 再実行で差分があるときは、承諾の入力の後に rerun の 1 問を出す（B07 の next は承諾の入力を先にする）
        next_steps.append(output.bash_next(entry, "ask make --run %s --step rerun" % run_id))
        data["rerun_required"] = sorted(set(diff["kind"] for diff in pending))
    return output.envelope(cmd, run_id, 0, display=display, next_=next_steps, data=data)


# ---- 入口（entry/dispatch の module_main が呼ぶ）----


def main(argv, deps=None):
    """B08 `consent template --run <R>`・B09 `consent check --run <R> --inbox <I>`"""
    deps = deps_mod.ensure(deps)
    argv = list(argv)
    if argv[:2] == ["consent", "template"]:
        values = common.parse_argv(argv, ["consent", "template"], [("--run", schema.RUN_ID)])
        return output.emit(template(deps, values["--run"]))
    if argv[:2] == ["consent", "check"]:
        values = common.parse_argv(argv, ["consent", "check"], [("--run", schema.RUN_ID), ("--inbox", schema.INBOX_NAME)])
        return output.emit(check(deps, values["--run"], values["--inbox"]))
    raise common.UsageError("consent template / consent check の形")
