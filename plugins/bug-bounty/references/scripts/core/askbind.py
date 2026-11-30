# AskUserQuestion の問と回答の結び付け（LD-86 の (1)(3)(4)。R-3・R-4）。ask make（B11）・ask record（B12）と、AskUserQuestion の
# PostToolUse の記録のフック（hooks/guard.py）が同じ関数を使う。core の外を import しない（2.2）
# - 問の正規形: 各問の question・header・options（label と description）・multiSelect を、問と選択肢の順序どおりに並べたもの。
#   欄を省かない（欠けた欄・型の違う欄があれば AskShapeError で、ハッシュを作らない）。ほかの欄は正規形に入れない（観測する
#   まで止めない。unknown_fields で一覧にできる）。questions_sha256 = 正規形の正規化 JSON の SHA-256（ask make の question_hash）
# - 回答の 1 件分: {"question_sha256", "kind", "labels", "other_sha256"}（欄を省かない）。kind は label（1 つ選んだ）・labels
#   （複数選択で label だけ）・other（自由記入がある。複数選択では一緒に選んだ label も labels に入れる）・none（回答なし）・
#   unparsed（複数選択の回答を選択肢に分けられない・1 つだけ選ぶ問への配列。結び付けない。LD-95 の (1)・LD-129 の (5)）。labels は
#   発行した選択肢の順。自由記入の本文は残さず、NFC にして前後の空白を除いた文字列の SHA-256 だけを残す
#   - フックの側: AskUserQuestion の回答（問の文 → 文字列か文字列の配列）から answer_item・answer_items・build_record。1 つだけ
#     選ぶ問は文字列。複数選択は、CLI が label を ", " でつないだ 1 つの文字列（自由記入も同じ区切りで後ろに付く）、Desktop の Code
#     の面が文字列の配列（自由記入が先頭、続いて選んだ label）。配列は要素ごとに label と完全一致で照らす（split_list。LD-129 の
#     (5)）。どちらの形でも 1 件分の形は同じ
#   - B12 の側: inbox の回答（selected・other）から selection_item。両者が一致するときだけ受け付ける（bind）
# - 記録: control/{session_id}/answers/{tool_use_id}.json（bb.answer-record/1。書くのは記録のフック。窓が開いているときだけ）。
#   使用済みの印: control/{session_id}/answers-used/{tool_use_id}.json（bb.answer-used/1。reason は bound〔B12 が結び付けた〕か
#   reissued〔質問の出し直しで捨てた回答。LD-95 の (5)〕。O_EXCL で作る。消すのは B31）。
#   2 つの置き場所の組み立て（answers_dir・answer_path・answers_used_dir・answers_used_path）はこのモジュールだけに置く
# - 記録の時刻の条件（LD-95 の (4)）: 発行の時刻 ≤ recorded_at、窓の確認の時刻 ≤ recorded_at、recorded_at ≤ 今（ミリ秒の単位で比べる）
# - 分かれた形（Cowork。記録を書くフックは端末、読む B12 は仮想マシン。LD-117 の (3)(4)）: 呼び手が時計の幅（skew_s。面の表の
#   cowork.skew_tolerance_s）と読み直しの上限（retry_ms。cowork.read_retry_ms）を渡す。時刻の 3 つの比べに幅を置き、その発行への
#   記録が無ければ surface.READ_RETRY_INTERVAL_MS おきに最長 retry_ms 読み直す。CLI・Code の面は両方 0（今のまま）
# - 対話の昇格（12-desktop-cowork-design の 3.2.2・LD-113）: 確認中（attended の provisional が真）の最初の回答が結び付いたら、
#   attended を attended_bound（bound に tool_use_id・問のハッシュ・step・時刻）にする（bound_attended）。使うたびに根拠
#   （回答の記録・使用済みの印・窓の確認の時刻より後）を照らし（basis_problem）、外れたら確認中に戻す（provisional_again。
#   rebind_failed に理由）。窓の印の有効さは呼び手（scope）が照らす（core/window はこのモジュールを読むので、ここから読まない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import itertools
import os
import unicodedata
from datetime import timedelta

from core import jsonio, paths, safe_io, schema, surface

RECORD_SCHEMA = "bb.answer-record/1"
USED_SCHEMA = "bb.answer-used/1"
KINDS = ("label", "labels", "other", "none", "unparsed")
# 使用済みの印の理由（bound: B12 が結び付けた・reissued: 同じ step の質問を出し直したときに捨てた回答）
USED_REASONS = ("bound", "reissued")
SOURCES = ("tool_input.answers", "tool_response")
QUESTION_FIELDS = ("question", "header", "options", "multiSelect")
OPTION_FIELDS = ("label", "description")
# tool_use_id はファイル名にするので、英数字と _ - だけ（「.」で始まる名前・区切りを作らない）
TOOL_USE_ID = r"[A-Za-z0-9_-]{1,128}"
ANSWERS_DIR = "answers"
USED_DIR = "answers-used"
MAX_QUESTIONS = 16
MAX_OPTIONS = 16
# 複数選択の回答を label に分けるのは、選択肢がこの数までのとき（並べ方を数え上げる。ask make は 3 択以内、AskUserQuestion は 4 択以内）
MAX_SPLIT_OPTIONS = 4
# AskUserQuestion の複数選択の回答を 1 つの文字列で返す面（CLI）の区切り（実機で確かめた形。Desktop の Code の面は文字列の配列で
# 返す〔split_list〕。LD-129 の (5)）
SEPARATOR = ", "
RECORD_MAX_BYTES = 256 * 1024
# bind の理由（ask record が、結び付かないときの display の文をこの理由で選ぶ）
NOT_BOUND = ("no_session", "missing", "duplicate", "used", "unparsed", "mismatch")

# 対話の昇格（12 の 3.2.2）。理由の値は preflight/mode.py の REASON_MISSING などと同じ（core は preflight を読まないので写しを
# 持ち、tests/test_scope_provisional.py が一致を確かめる）
REASON_BOUND = "attended_bound"
REASON_DOWNGRADED = "downgraded"
UNSET_REASONS = ("attended_missing", "attended_empty", "attended_unexpected")
# 照らし直しに落ちた理由（attended の rebind_failed）: 窓が閉じた・bound の欄の形が違う・回答の記録が無い・使用済みの印が無い・
# 記録か印が窓の確認の時刻より前
REBIND_PROBLEMS = ("window_closed", "bound_invalid", "record_missing", "used_missing", "before_window")

_SHA = schema.Str(pattern=schema.SHA256)
ITEM_SPEC = schema.Obj(
    required={
        "question_sha256": _SHA,
        "kind": schema.Str(enum=KINDS),
        "labels": schema.Arr(schema.Str(max_len=2000), max_items=MAX_OPTIONS),
        "other_sha256": schema.Nullable(_SHA),
    }
)
RECORD_SPEC = schema.Obj(
    required={
        "schema": schema.Const(RECORD_SCHEMA),
        "tool_use_id": schema.Str(pattern=TOOL_USE_ID),
        "recorded_at": schema.Time(),
        "questions_sha256": _SHA,
        "answers": schema.Arr(ITEM_SPEC, min_items=1, max_items=MAX_QUESTIONS),
        "source": schema.Str(enum=SOURCES),
    }
)
USED_SPEC = schema.Obj(
    required={
        "schema": schema.Const(USED_SCHEMA),
        "tool_use_id": schema.Str(pattern=TOOL_USE_ID),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "step": schema.Str(pattern=schema.STEP),
        "used_at": schema.Time(),
        "reason": schema.Str(enum=USED_REASONS),
    }
)
# attended_bound の根拠（attended の bound の欄。B12 が確認中の最初の回答を結び付けたときに書く）
BOUND_SPEC = schema.Obj(
    required={
        "tool_use_id": schema.Str(pattern=TOOL_USE_ID),
        "question_sha256": _SHA,
        "step": schema.Str(pattern=schema.STEP),
        "bound_at": schema.Time(),
    }
)


class AskShapeError(ValueError):
    """問・回答の形が正規形にできない（ハッシュと記録を作らない）"""


# ---- 問の正規形 ----


def _text(value, where):
    if not isinstance(value, str):
        raise AskShapeError(where + " が文字列ではありません")
    return value


def canonical_question(question):
    """1 問の正規形（{"question", "header", "options": [{"label", "description"}], "multiSelect"}）。欄が欠けている・型が違えば
    AskShapeError。正規形に入れない欄は捨てる（unknown_fields で一覧にできる）"""
    if not isinstance(question, dict):
        raise AskShapeError("問がオブジェクトではありません")
    for name in QUESTION_FIELDS:
        if name not in question:
            raise AskShapeError("問に %s の欄がありません" % name)
    options = question["options"]
    if not isinstance(options, list) or not options or len(options) > MAX_OPTIONS:
        raise AskShapeError("options が 1〜%d 個の配列ではありません" % MAX_OPTIONS)
    canon = []
    for option in options:
        if not isinstance(option, dict):
            raise AskShapeError("選択肢がオブジェクトではありません")
        for name in OPTION_FIELDS:
            if name not in option:
                raise AskShapeError("選択肢に %s の欄がありません" % name)
        canon.append({"label": _text(option["label"], "label"), "description": _text(option["description"], "description")})
    if not isinstance(question["multiSelect"], bool):
        raise AskShapeError("multiSelect が真偽ではありません")
    return {
        "question": _text(question["question"], "question"),
        "header": _text(question["header"], "header"),
        "options": canon,
        "multiSelect": question["multiSelect"],
    }


def canonical_questions(questions):
    """questions の正規形（問の順のまま）。空・多すぎる・形が違えば AskShapeError"""
    if not isinstance(questions, list) or not questions or len(questions) > MAX_QUESTIONS:
        raise AskShapeError("questions が 1〜%d 個の配列ではありません" % MAX_QUESTIONS)
    return [canonical_question(question) for question in questions]


def questions_sha256(questions):
    """問の正規形の正規化 JSON の SHA-256（ask make の question_hash・記録の questions_sha256）"""
    return jsonio.sha256_obj(canonical_questions(questions))


def question_sha256(text):
    """問の文（question の欄）の SHA-256"""
    return jsonio.sha256_hex(_text(text, "question"))


def unknown_fields(questions):
    """正規形に入れない欄の所在（"questions[0].preview"・"questions[0].options[1].preview" の形。形が違う問は飛ばす）"""
    found = []
    if not isinstance(questions, list):
        return found
    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            continue
        found.extend("questions[%d].%s" % (index, name) for name in sorted(question) if name not in QUESTION_FIELDS)
        options = question.get("options")
        if not isinstance(options, list):
            continue
        for position, option in enumerate(options):
            if isinstance(option, dict):
                found.extend("questions[%d].options[%d].%s" % (index, position, name) for name in sorted(option) if name not in OPTION_FIELDS)
    return found


# ---- 回答の 1 件分 ----


def normalize_other(text):
    """自由記入の比べ方（NFC にして前後の空白を除く）。None・空・空白だけは None"""
    if text is None:
        return None
    value = unicodedata.normalize("NFC", _text(text, "自由記入")).strip()
    return value or None


def other_sha256(text):
    value = normalize_other(text)
    return None if value is None else jsonio.sha256_hex(value)


def _labels_of(question):
    """選択肢の label（発行の順・重複を除く）"""
    labels = []
    for option in question["options"]:
        if option["label"] not in labels:
            labels.append(option["label"])
    return labels


def _ordered(chosen, labels):
    chosen = set(chosen)
    return [label for label in labels if label in chosen]


def _item(question_text, kind, labels=(), other=None):
    return {
        "question_sha256": question_sha256(question_text),
        "kind": kind,
        "labels": list(labels),
        "other_sha256": other_sha256(other) if kind in ("other", "unparsed") else None,
    }


def _mentions_label(raw, labels):
    """回答の文字列に、選択肢の label がそのまま含まれるか（区切りの違う複数選択の疑い）"""
    return any(label and label in raw for label in labels)


def split_multi(raw, labels):
    """複数選択の回答の文字列を (選んだ label の集合, 自由記入か None, 分けられたか) に分ける。
    - label を SEPARATOR でつないだ並びに全体が一致すれば、その label だけ（並べ方は問わない）
    - でなければ、label の並びの間か前後に自由記入を 1 つ挟んだ形のうち、label の多いもの（自由記入は label と違う空でない文字列）
    - どの形にも合わず、label を含まない文字列は、自由記入だけの回答
    - 分け方が 1 つに決まらない・どの形にも合わないのに label を含む（区切りが違う疑い）・選択肢が多すぎて数え上げないときは、
      分けられない（第 3 の値が False）。利用者の選択を落とさないよう、結び付けない（LD-95 の (1)）"""
    if len(labels) > MAX_SPLIT_OPTIONS:
        return frozenset(), raw, not _mentions_label(raw, labels)
    exact = set()
    mixed = {}
    for size in range(1, len(labels) + 1):
        for seq in itertools.permutations(labels, size):
            if raw == SEPARATOR.join(seq):
                exact.add(frozenset(seq))
            for cut in range(size + 1):
                head = SEPARATOR.join(seq[:cut])
                tail = SEPARATOR.join(seq[cut:])
                prefix = head + SEPARATOR if head else ""
                suffix = SEPARATOR + tail if tail else ""
                if len(raw) <= len(prefix) + len(suffix) or not raw.startswith(prefix) or not raw.endswith(suffix):
                    continue
                middle = normalize_other(raw[len(prefix) : len(raw) - len(suffix)])
                if middle is not None and middle not in labels:
                    mixed.setdefault(size, set()).add((frozenset(seq), middle))
    if exact:
        return (next(iter(exact)), None, True) if len(exact) == 1 else (frozenset(), raw, False)
    if mixed:
        best = mixed[max(mixed)]
        if len(best) == 1:
            chosen, other = next(iter(best))
            return chosen, other, True
        return frozenset(), raw, False
    return frozenset(), raw, not _mentions_label(raw, labels)


def split_list(raw, labels):
    """複数選択の回答の文字列の配列（Desktop の Code の面の形。自由記入〔その他〕が先頭、続いて選んだ label。LD-129 の (5)）を
    (選んだ label の集合, 自由記入か None, 分けられたか) に分ける。
    - 要素ごとに選択肢の label と完全一致で照らす。label でない要素は自由記入（normalize_other を通す。1 つまで）。要素の順は問わない
    - 文字列でない要素・空の文字列か空白だけの要素・同じ要素の重なり・自由記入が 2 つ以上のときは、分けられない（第 3 の値が
      False。利用者の選択を落とさないよう、結び付けない）。空の配列は呼び手が none にする"""
    chosen = set()
    other = None
    seen = set()
    for element in raw:
        if not isinstance(element, str) or element in seen:
            return frozenset(), None, False
        seen.add(element)
        if element in labels:
            chosen.add(element)
            continue
        note = normalize_other(element)
        if note is None or other is not None:
            return frozenset(), None, False
        other = note
    return frozenset(chosen), other, True


def _list_text(raw):
    """分けられない配列の回答の other_sha256 の元（正規化 JSON の文字列。比べには使わず、本文は SHA-256 にだけ入る）。JSON に
    できない値（Python から直に渡した値）は AskShapeError"""
    try:
        return jsonio.canonical(raw)
    except (TypeError, ValueError, RecursionError):
        raise AskShapeError("回答の配列を JSON にできません")


def answer_item(question, raw):
    """フックの側の 1 件分。raw は AskUserQuestion の回答（その問の回答が無ければ None）: 文字列か、複数選択の文字列の配列
    （LD-129 の (5)。空の配列は none。1 つだけ選ぶ問への配列は、空の配列も含めて unparsed）"""
    canon = canonical_question(question)
    text = canon["question"]
    if raw is None:
        return _item(text, "none")
    labels = _labels_of(canon)
    if isinstance(raw, list):
        if not canon["multiSelect"]:
            return _item(text, "unparsed", (), _list_text(raw))
        if not raw:
            return _item(text, "none")
        chosen, other, parsed = split_list(raw, labels)
        if not parsed:
            return _item(text, "unparsed", (), _list_text(raw))
    else:
        raw = _text(raw, "回答")
        if normalize_other(raw) is None:
            return _item(text, "none")
        if not canon["multiSelect"]:
            if raw in labels:
                return _item(text, "label", [raw])
            return _item(text, "other", (), raw)
        chosen, other, parsed = split_multi(raw, labels)
        if not parsed:
            return _item(text, "unparsed", (), raw)
    if other is None:
        return _item(text, "labels", _ordered(chosen, labels))
    return _item(text, "other", _ordered(chosen, labels), other)


def answer_items(questions, answers):
    """フックの側の回答の記録の answers（問の順）。answers は AskUserQuestion の回答（問の文 → 文字列か文字列の配列）。
    問の文が重なる・回答の鍵に問の文の外がある・値が文字列でも配列でもないときは AskShapeError（記録しない）。配列の要素の形の
    違い（文字列でない要素など）は answer_item が unparsed にする（記録はするが結び付けない）"""
    canon = canonical_questions(questions)
    texts = [question["question"] for question in canon]
    if len(set(texts)) != len(texts):
        raise AskShapeError("同じ文の問が 2 つあり、回答を問に結び付けられません")
    if not isinstance(answers, dict):
        raise AskShapeError("回答が「問の文 → 回答」の対応ではありません")
    for key, value in answers.items():
        if not isinstance(key, str) or key not in texts:
            raise AskShapeError("回答の鍵に、問の文に無いものがあります")
        if not isinstance(value, (str, list)):
            raise AskShapeError("回答の値が文字列でも配列でもありません")
    return [answer_item(question, answers.get(question["question"])) for question in canon]


def selection_item(question, selected, other):
    """B12 の側の 1 件分。selected は inbox の回答の selected（label の並び）、other は自由記入（無ければ None）"""
    canon = canonical_question(question)
    text = canon["question"]
    if not isinstance(selected, list) or not all(isinstance(label, str) for label in selected):
        raise AskShapeError("selected が文字列の配列ではありません")
    labels = _labels_of(canon)
    if any(label not in labels for label in selected) or len(set(selected)) != len(selected):
        raise AskShapeError("selected に発行していない・重なった label があります")
    if normalize_other(other) is not None:
        # 1 つだけ選ぶ問の自由記入は label を伴わない（フックの側も labels は空）。並べ替えずに比べる
        return _item(text, "other", _ordered(selected, labels) if canon["multiSelect"] else list(selected), other)
    if not selected:
        return _item(text, "none")
    if canon["multiSelect"]:
        return _item(text, "labels", _ordered(selected, labels))
    if len(selected) != 1:
        raise AskShapeError("1 つだけ選ぶ問で複数を選んでいます")
    return _item(text, "label", list(selected))


# ---- 回答の記録 ----


def validate_record(doc):
    """記録の形と kind ごとの欄の組み合わせの検査（誤りの一覧。空なら使える）"""
    errors = schema.validate(doc, RECORD_SPEC)
    if errors:
        return errors
    for index, item in enumerate(doc["answers"]):
        where = "$.answers[%d]" % index
        kind, labels, other = item["kind"], item["labels"], item["other_sha256"]
        if len(set(labels)) != len(labels):
            errors.append(where + ".labels: 重複")
        if kind == "label" and (len(labels) != 1 or other is not None):
            errors.append(where + ": label は labels が 1 つで other_sha256 が null")
        elif kind == "labels" and (not labels or other is not None):
            errors.append(where + ": labels は labels が 1 つ以上で other_sha256 が null")
        elif kind == "other" and other is None:
            errors.append(where + ": other は other_sha256 が要る")
        elif kind == "none" and (labels or other is not None):
            errors.append(where + ": none は labels が空で other_sha256 が null")
        elif kind == "unparsed" and (labels or other is None):
            errors.append(where + ": unparsed は labels が空で other_sha256 が要る")
    return errors


def build_record(tool_use_id, recorded_at, questions, answers, source):
    """回答の記録 1 件（bb.answer-record/1）。形が作れなければ AskShapeError（記録しない）"""
    if not schema.matches(TOOL_USE_ID, tool_use_id):
        raise AskShapeError("tool_use_id の形が違います")
    if not jsonio.is_time(recorded_at):
        raise AskShapeError("recorded_at の形が違います")
    if source not in SOURCES:
        raise AskShapeError("source が " + "・".join(SOURCES) + " のどれでもありません")
    record = {
        "schema": RECORD_SCHEMA,
        "tool_use_id": tool_use_id,
        "recorded_at": recorded_at,
        "questions_sha256": questions_sha256(questions),
        "answers": answer_items(questions, answers),
        "source": source,
    }
    errors = validate_record(record)
    if errors:
        raise AskShapeError("記録の形が違います: " + errors[0])
    return record


# ---- 置き場所と読み書き（safe_io の規則。リンクを追わない・ホーム側の基点の中だけ）----


def _tool_use_id(value):
    if not schema.matches(TOOL_USE_ID, value):
        raise ValueError("tool_use_id の形が違う")
    return value


def answers_dir(deps, sid):
    return os.path.join(paths.session_dir(deps, sid), ANSWERS_DIR)


def answer_path(deps, sid, tool_use_id):
    return os.path.join(answers_dir(deps, sid), _tool_use_id(tool_use_id) + ".json")


def answers_used_dir(deps, sid):
    return os.path.join(paths.session_dir(deps, sid), USED_DIR)


def answers_used_path(deps, sid, tool_use_id):
    return os.path.join(answers_used_dir(deps, sid), _tool_use_id(tool_use_id) + ".json")


def write_record(deps, sid, record):
    """記録を 1 件書く（同じ tool_use_id の記録があれば書き換えずに False）。形が違えば AskShapeError"""
    errors = validate_record(record)
    if errors:
        raise AskShapeError("記録の形が違います: " + errors[0])
    roots = paths.roots(deps)
    safe_io.ensure_dir(answers_dir(deps, sid), roots)
    return safe_io.create_exclusive(answer_path(deps, sid, record["tool_use_id"]), jsonio.jsonl_line(record), roots)


def read_record(deps, sid, tool_use_id):
    """記録を 1 件読む（無い・読めない・形が違う・ファイル名と tool_use_id が食い違うときは None）"""
    try:
        doc = safe_io.read_json(answer_path(deps, sid, tool_use_id), base=paths.home_base(deps), max_bytes=RECORD_MAX_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError, ValueError):
        return None
    if validate_record(doc) or doc.get("tool_use_id") != tool_use_id:
        return None
    return doc


def list_records(deps, sid):
    """そのセッションの記録（読める・形の通るものだけ。ファイル名の順）"""
    records = []
    for name in safe_io.listdir(answers_dir(deps, sid)):
        if not name.endswith(".json"):
            continue
        tool_use_id = name[: -len(".json")]
        if not schema.matches(TOOL_USE_ID, tool_use_id):
            continue
        doc = read_record(deps, sid, tool_use_id)
        if doc is not None:
            records.append(doc)
    return records


def is_used(deps, sid, tool_use_id):
    """使用済みの印があるか（リンク・フォルダでも在れば使用済みとして扱う）"""
    return safe_io.exists(answers_used_path(deps, sid, tool_use_id))


def read_used(deps, sid, tool_use_id):
    """使用済みの印を 1 件読む（無い・読めない・形が違う・ファイル名と tool_use_id が食い違うときは None）"""
    try:
        doc = safe_io.read_json(answers_used_path(deps, sid, tool_use_id), base=paths.home_base(deps), max_bytes=RECORD_MAX_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError, ValueError):
        return None
    if schema.validate(doc, USED_SPEC) or doc.get("tool_use_id") != tool_use_id:
        return None
    return doc


def mark_used(deps, sid, tool_use_id, run_id, step, reason="bound"):
    """使用済みの印を O_EXCL で作る（作れたら True、既にあれば False）。reason は USED_REASONS のどれか"""
    marker = {
        "schema": USED_SCHEMA,
        "tool_use_id": tool_use_id,
        "run_id": run_id,
        "step": step,
        "used_at": jsonio.iso_utc(deps.now()),
        "reason": reason,
    }
    if schema.validate(marker, USED_SPEC):
        raise AskShapeError("使用済みの印の形が違います")
    roots = paths.roots(deps)
    safe_io.ensure_dir(answers_used_dir(deps, sid), roots)
    return safe_io.create_exclusive(answers_used_path(deps, sid, tool_use_id), jsonio.jsonl_line(marker), roots)


def _time_or_none(text):
    try:
        return jsonio.parse_iso_utc(text)
    except jsonio.JsonError:
        return None


def _width(skew_s):
    """時計の幅（0〜60 秒の整数だけ。ほかは 0 = 幅なし）"""
    if isinstance(skew_s, bool) or not isinstance(skew_s, int) or not 0 <= skew_s <= 60:
        return timedelta(0)
    return timedelta(seconds=skew_s)


def within(at, lower, now, skew_s=0):
    """記録の時刻 at が「lower の並び（発行・窓の確認）のどれ ≤ at」かつ「at ≤ now」か（どれも datetime。分かれた形は
    skew_s 秒の幅を両方の向きに置く。LD-117 の (4)）"""
    width = _width(skew_s)
    return all(item - width <= at for item in lower) and at <= now + width


def read_again(deps, read, retry_ms=0):
    """read() が空でない値を返すまで、surface.READ_RETRY_INTERVAL_MS おきに最長 retry_ms 読み直す（retry_ms が 0 なら 1 回。
    分かれた形の共有のフォルダの遅れ。LD-117 の (3)）。待ちは deps.sleep で、待った合計で数える"""
    found = read()
    if isinstance(retry_ms, bool) or not isinstance(retry_ms, int) or retry_ms <= 0:
        return found
    waited = 0
    while not found and waited < retry_ms:
        pause = min(surface.READ_RETRY_INTERVAL_MS, retry_ms - waited)
        deps.sleep(pause / 1000.0)
        waited += pause
        found = read()
    return found


def fresh_records(deps, sid, question_hash, issued_at, window_at, skew_s=0):
    """その発行への記録: 問のハッシュが一致し、発行の時刻 ≤ recorded_at・窓の確認の時刻 ≤ recorded_at・recorded_at ≤ 今
    （ミリ秒の単位。窓の前に置いた記録と、未来の時刻の記録を数えない。LD-95 の (4)）。時刻が読めなければ空。
    skew_s は分かれた形の時計の幅（記録の時刻は端末の時計、ほかは仮想マシンの時計）"""
    issued = _time_or_none(issued_at)
    opened = _time_or_none(window_at)
    if issued is None or opened is None:
        return []
    now = jsonio.parse_iso_utc(jsonio.iso_utc(deps.now()))
    found = []
    for doc in list_records(deps, sid):
        if doc["questions_sha256"] != question_hash:
            continue
        at = jsonio.parse_iso_utc(doc["recorded_at"])
        if within(at, (issued, opened), now, skew_s):
            found.append(doc)
    return found


def bind(deps, sid, question_hash, issued_at, window_at, expected, run_id, step, skew_s=0, retry_ms=0):
    """inbox の回答（expected: selection_item の問の順の並び）に結び付く記録を探し、使用済みにする。(記録, None) か
    (None, 理由)。window_at は窓の確認の時刻（実行の状態の hook.at）。理由は NOT_BOUND のどれか: 窓のセッションが無い
    （no_session）・その発行への記録（fresh_records）が無い（missing）・どれも使用済み（used）・未使用のものが 2 件以上
    （duplicate。同じ質問を 2 回以上出した。選ばせない）・複数選択の回答を選択肢に分けられない（unparsed）・回答が一致しない（mismatch）。
    skew_s・retry_ms は分かれた形の時計の幅と読み直しの上限（CLI・Code の面は 0）。読み直すのは、その発行への記録が無いときだけ"""
    if not schema.is_session_id(sid):
        return None, "no_session"
    found = read_again(deps, lambda: fresh_records(deps, sid, question_hash, issued_at, window_at, skew_s), retry_ms)
    if not found:
        return None, "missing"
    unused = [doc for doc in found if not is_used(deps, sid, doc["tool_use_id"])]
    if not unused:
        return None, "used"
    if len(unused) > 1:
        return None, "duplicate"
    doc = unused[0]
    if any(item["kind"] == "unparsed" for item in doc["answers"]):
        return None, "unparsed"
    if doc["answers"] != list(expected):
        return None, "mismatch"
    if not mark_used(deps, sid, doc["tool_use_id"], run_id, step):
        return None, "used"
    return doc, None


def discard(deps, sid, question_hash, issued_at, window_at, run_id, step, skew_s=0):
    """同じ step の質問を出し直すときに、前の発行への未使用の記録を使用済み（reissued。中止の扱い）にする（LD-95 の (5)。
    捨てた回答を後で結び付けない）。印を付けた tool_use_id の並び（窓のセッションが無ければ空）。skew_s は bind と同じ幅
    （bind が数える記録を、捨てる側も数える）"""
    if not schema.is_session_id(sid):
        return []
    discarded = []
    for doc in fresh_records(deps, sid, question_hash, issued_at, window_at, skew_s):
        if not is_used(deps, sid, doc["tool_use_id"]) and mark_used(deps, sid, doc["tool_use_id"], run_id, step, reason="reissued"):
            discarded.append(doc["tool_use_id"])
    return discarded


# ---- 対話の昇格（attended_bound）と確認中（12 の 3.2.2・LD-113）----


def is_provisional(attended):
    """確認中か（value が undetermined で provisional が真。B13 の後は確認中でない）"""
    return (
        isinstance(attended, dict)
        and attended.get("value") == "undetermined"
        and attended.get("provisional") is True
        and attended.get("reason") != REASON_DOWNGRADED
    )


def claims_bound(attended):
    """attended_bound を名乗る値か（形によらない。照らし直しの対象）"""
    return isinstance(attended, dict) and attended.get("reason") == REASON_BOUND


def is_bound(attended):
    """結び付きで上がった対話の形か（value が interactive・reason が attended_bound・bound の欄が BOUND_SPEC）。根拠の照らし
    直しは basis_problem"""
    return claims_bound(attended) and attended.get("value") == "interactive" and not schema.validate(attended.get("bound"), BOUND_SPEC)


def bound_attended(previous, tool_use_id, question_sha256, step, bound_at):
    """確認中の attended を、結び付いた最初の回答で対話（attended_bound）に上げた値。before に確認中の理由を残す。
    形が作れなければ ValueError（上げない）"""
    if not is_provisional(previous):
        raise ValueError("確認中ではありません")
    bound = {"tool_use_id": tool_use_id, "question_sha256": question_sha256, "step": step, "bound_at": bound_at}
    if schema.validate(bound, BOUND_SPEC):
        raise ValueError("結び付きの記録の形が違います")
    before = previous.get("reason") if previous.get("reason") in UNSET_REASONS else UNSET_REASONS[0]
    entry = previous.get("entrypoint")
    return {
        "value": "interactive",
        "reason": REASON_BOUND,
        "code": None,
        "entrypoint": entry if isinstance(entry, str) else None,
        "provisional": False,
        "before": before,
        "bound": bound,
    }


def provisional_again(attended, problem):
    """照らし直しに落ちた attended_bound を確認中に戻した値（rebind_failed に理由。最初の質問は出し済みなので、呼び手は
    2 回目の質問を出さない）"""
    if problem not in REBIND_PROBLEMS:
        problem = "bound_invalid"
    before = attended.get("before") if isinstance(attended, dict) else None
    entry = attended.get("entrypoint") if isinstance(attended, dict) else None
    return {
        "value": "undetermined",
        "reason": before if before in UNSET_REASONS else UNSET_REASONS[0],
        "code": "MODE_UNDETERMINED",
        "entrypoint": entry if isinstance(entry, str) else None,
        "provisional": True,
        "rebind_failed": problem,
    }


def basis_problem(deps, sid, attended, window_at, run_id, skew_s=0, retry_ms=0):
    """attended_bound の根拠の照らし直し（12 の 3.2.2 の 6。窓が開いていることは呼び手が照らす）。None（根拠がある）か
    REBIND_PROBLEMS の理由: bound の欄の形が違う（bound_invalid）・その tool_use_id の回答の記録が無い・読めない・問のハッシュが
    違う（record_missing）・使用済みの印が無い・B12 の結び付けの印でない・別の実行か step の印（used_missing）・記録・印・結び付けの
    時刻が窓の確認の時刻より前（before_window。記録の時刻は端末の時計なので分かれた形は skew_s の幅）"""
    if not is_bound(attended) or not schema.is_session_id(sid):
        return "bound_invalid"
    opened = _time_or_none(window_at)
    if opened is None:
        return "before_window"
    bound = attended["bound"]
    tool_use_id = bound["tool_use_id"]
    record = read_again(deps, lambda: read_record(deps, sid, tool_use_id), retry_ms)
    if record is None or record["questions_sha256"] != bound["question_sha256"]:
        return "record_missing"
    used = read_used(deps, sid, tool_use_id)
    if used is None or used["reason"] != "bound" or used["run_id"] != run_id or used["step"] != bound["step"]:
        return "used_missing"
    recorded = jsonio.parse_iso_utc(record["recorded_at"])
    used_at = _time_or_none(used["used_at"])
    bound_at = _time_or_none(bound["bound_at"])
    if recorded + _width(skew_s) < opened or used_at is None or used_at < opened or bound_at is None or bound_at < opened:
        return "before_window"
    return None
