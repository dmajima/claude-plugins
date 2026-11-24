# AskUserQuestion の問と回答の結び付け（LD-86 の (1)(3)(4)。R-3・R-4）。ask make（B11）・ask record（B12）と、AskUserQuestion の
# PostToolUse の記録のフック（hooks/guard.py）が同じ関数を使う。core の外を import しない（2.2）
# - 問の正規形: 各問の question・header・options（label と description）・multiSelect を、問と選択肢の順序どおりに並べたもの。
#   欄を省かない（欠けた欄・型の違う欄があれば AskShapeError で、ハッシュを作らない）。ほかの欄は正規形に入れない（観測する
#   まで止めない。unknown_fields で一覧にできる）。questions_sha256 = 正規形の正規化 JSON の SHA-256（ask make の question_hash）
# - 回答の 1 件分: {"question_sha256", "kind", "labels", "other_sha256"}（欄を省かない）。kind は label（1 つ選んだ）・labels
#   （複数選択で label だけ）・other（自由記入がある。複数選択では一緒に選んだ label も labels に入れる）・none（回答なし）・
#   unparsed（複数選択の回答を選択肢に分けられない。結び付けない。LD-95 の (1)）。labels は発行した選択肢の順。自由記入の本文は
#   残さず、NFC にして前後の空白を除いた文字列の SHA-256 だけを残す
#   - フックの側: AskUserQuestion の回答（問の文 → 文字列。複数選択は label を ", " でつないだもの。区切りは V15 で要確認）から
#     answer_item・answer_items・build_record
#   - B12 の側: inbox の回答（selected・other）から selection_item。両者が一致するときだけ受け付ける（bind）
# - 記録: control/{session_id}/answers/{tool_use_id}.json（bb.answer-record/1。書くのは記録のフック。窓が開いているときだけ）。
#   使用済みの印: control/{session_id}/answers-used/{tool_use_id}.json（bb.answer-used/1。reason は bound〔B12 が結び付けた〕か
#   reissued〔質問の出し直しで捨てた回答。LD-95 の (5)〕。O_EXCL で作る。消すのは B31）。
#   2 つの置き場所の組み立て（answers_dir・answer_path・answers_used_dir・answers_used_path）はこのモジュールだけに置く
# - 記録の時刻の条件（LD-95 の (4)）: 発行の時刻 ≤ recorded_at、窓の確認の時刻 ≤ recorded_at、recorded_at ≤ 今（ミリ秒の単位で比べる）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import itertools
import os
import unicodedata

from core import jsonio, paths, safe_io, schema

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
# AskUserQuestion の複数選択の回答の区切り（Claude Agent SDK の文書の形。実機の形は V15 で確かめる）
SEPARATOR = ", "
RECORD_MAX_BYTES = 256 * 1024
# bind の理由（ask record が、結び付かないときの display の文をこの理由で選ぶ）
NOT_BOUND = ("no_session", "missing", "duplicate", "used", "unparsed", "mismatch")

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


def answer_item(question, raw):
    """フックの側の 1 件分。raw は AskUserQuestion の回答の文字列（その問の回答が無ければ None）"""
    canon = canonical_question(question)
    text = canon["question"]
    if raw is None:
        return _item(text, "none")
    raw = _text(raw, "回答")
    if normalize_other(raw) is None:
        return _item(text, "none")
    labels = _labels_of(canon)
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
    """フックの側の回答の記録の answers（問の順）。answers は AskUserQuestion の回答（問の文 → 文字列）。
    問の文が重なる・回答の鍵に問の文の外がある・値が文字列でないときは AskShapeError（記録しない）"""
    canon = canonical_questions(questions)
    texts = [question["question"] for question in canon]
    if len(set(texts)) != len(texts):
        raise AskShapeError("同じ文の問が 2 つあり、回答を問に結び付けられません")
    if not isinstance(answers, dict):
        raise AskShapeError("回答が「問の文 → 文字列」の対応ではありません")
    for key, value in answers.items():
        if not isinstance(key, str) or key not in texts:
            raise AskShapeError("回答の鍵に、問の文に無いものがあります")
        if not isinstance(value, str):
            raise AskShapeError("回答の値が文字列ではありません")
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


def fresh_records(deps, sid, question_hash, issued_at, window_at):
    """その発行への記録: 問のハッシュが一致し、発行の時刻 ≤ recorded_at・窓の確認の時刻 ≤ recorded_at・recorded_at ≤ 今
    （ミリ秒の単位。窓の前に置いた記録と、未来の時刻の記録を数えない。LD-95 の (4)）。時刻が読めなければ空"""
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
        if issued <= at and opened <= at and at <= now:
            found.append(doc)
    return found


def bind(deps, sid, question_hash, issued_at, window_at, expected, run_id, step):
    """inbox の回答（expected: selection_item の問の順の並び）に結び付く記録を探し、使用済みにする。(記録, None) か
    (None, 理由)。window_at は窓の確認の時刻（実行の状態の hook.at）。理由は NOT_BOUND のどれか: 窓のセッションが無い
    （no_session）・その発行への記録（fresh_records）が無い（missing）・どれも使用済み（used）・未使用のものが 2 件以上
    （duplicate。同じ質問を 2 回以上出した。選ばせない）・複数選択の回答を選択肢に分けられない（unparsed）・回答が一致しない（mismatch）"""
    if not schema.is_session_id(sid):
        return None, "no_session"
    found = fresh_records(deps, sid, question_hash, issued_at, window_at)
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


def discard(deps, sid, question_hash, issued_at, window_at, run_id, step):
    """同じ step の質問を出し直すときに、前の発行への未使用の記録を使用済み（reissued。中止の扱い）にする（LD-95 の (5)。
    捨てた回答を後で結び付けない）。印を付けた tool_use_id の並び（窓のセッションが無ければ空）"""
    if not schema.is_session_id(sid):
        return []
    discarded = []
    for doc in fresh_records(deps, sid, question_hash, issued_at, window_at):
        if not is_used(deps, sid, doc["tool_use_id"]) and mark_used(deps, sid, doc["tool_use_id"], run_id, step, reason="reissued"):
            discarded.append(doc["tool_use_id"])
    return discarded
