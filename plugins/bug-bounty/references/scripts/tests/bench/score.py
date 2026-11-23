# L4 の誤検知ベンチの採点（AC-36・付録 D の 6・LD-23・LD-66・LD-67）。台帳（ledger.jsonl の形の行）だけを読み、決定論で採点する。
# 検体のファイルは、ラベルの SHA-256 と行の範囲を確かめるためにだけ読む。モデルの応答の本文と実行記録は読まない。
#   python -I -B score.py --runs <runs.json> [--labels <labels.json>] [--format json|text]
# 採点の規則（付録 C・D に無い部分は LD-67 で決めた）:
#   (1) スキルありはプラグインの台帳、基準線は T3-04 の実行の枠が応答の最後の JSON ブロックを台帳と同じ形に写した JSONL を、
#       同じ規則で読む。クラスは viewpoint_id、無ければ cwe で決める（labels.json のクラスの cwe はクラスの観点の basis.cwe の和。
#       cwe で引くときは、採点だけに使う別名 score_cwe_aliases も使う〔LD-73 の (4)〕）
#   (2) 当たり = 所在（target_path と行の範囲の重なり）とクラスの一致。同じラベルへの重複は 1 件。誤検知率 = 安全検体の
#       FP/(FP+TN)、適合率 = TP/(TP + 安全検体の FP + ラベル外)。ラベルに当たらない指摘は（検体, クラス）で 1 件にまとめ、
#       検体ごとにその観点の ID と CWE を結果に並べる〔LD-73 の (4)〕
#   (3) 粗いガード = スキルありの全クラスをまとめた多数決の値で、検出率 50% 未満か誤検知率 50% 超なら満たさない
#       （ちょうど 50% は満たす）。被覆率 95% 未満は判定せず評価不成立。クラスごとの値と基準線は記録だけ
#   (4) 多数決 = 予定の 3 回のうち 2 票。採点不能の回は棄権（陰性に数えない）。2 票に届かない枠は安全側（本物は未検出、
#       安全とラベル外は誤検知）に数えて件数を出す。採点できた回が 0 の検体は未測定として指標から除く
#   (5) finding_id ごとの最後の行の state が withdrawn の指摘だけを数えない。連鎖か行の形が合わない台帳は形式不正（採点不能）
#   (6) 種・日付・スナップショットの版・モデル名・claude の版は runs.json の meta から写し、欠けは不明と注記する（判定は変えない）
#   (7) 基準線が無いか評価不成立なら、比較を評価不成立と記録する（スキルありの判定は変えない）
# 終了コード（bb.sh とは別の道具の規則。LD-67）: 0 = 粗いガードを満たす / 3 = 満たさない / 4 = 評価不成立 / 2 = 入力の誤り /
#   1 = 内部エラー
# 標準ライブラリだけ（Python 3.9 以降）。ネットワーク・環境変数・子プロセス・ファイルの書き込みを使わない（出力は標準出力だけ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import os
import re

LABELS_SCHEMA = "bb.bench-labels/1"
RUNS_SCHEMA = "bb.bench-runs/1"
RESULT_SCHEMA = "bb.bench-score/1"
ARMS = ("skill", "baseline")
ARM_NAMES = {"skill": "スキルあり", "baseline": "基準線"}
REPS = 3  # 1 検体 × 1 腕の実行の回数（付録 C の共通の規則: 3 回の多数決）
MAJORITY = 2  # 予定の 3 回のうちの票の数。届かない枠は安全側に数える
KINDS = ("real", "safe")
LANGS = ("python", "javascript", "typescript", "csharp")
OTHER = "other"  # ベンチのクラスに当たらない指摘のクラス
# しきい値は整数の分数で持ち、浮動小数で比べない（付録 C の AC-36・付録 D の 6）
COVERAGE_MIN = (95, 100)  # 被覆率がこれ未満なら評価不成立
RECALL_MIN = (1, 2)  # 検出率（再現率）がこれ未満なら粗いガードを満たさない
FALSE_POSITIVE_RATE_MAX = (1, 2)  # 誤検知率がこれを超えたら粗いガードを満たさない
META_KEYS = ("seed", "date", "snapshot_version", "model", "claude_version")  # 結果に添えるもの（付録 C の共通の規則）
RUN_STATUSES = ("ok", "no_response", "malformed", "failed", "timeout")
UNSCORABLE_NAMES = {
    "no_response": "応答なし",
    "malformed": "形式不正",
    "failed": "実行失敗",
    "timeout": "タイムアウト",
    "missing": "記録なし",
}
LEDGER_PROBLEMS = {
    "ledger_missing": "台帳のファイルが無い",
    "ledger_unreadable": "台帳を読めない",
    "ledger_too_large": "台帳が大きすぎる",
    "ledger_partial_line": "台帳の末尾の行が LF で終わらない",
    "ledger_not_utf8": "台帳が UTF-8 でない",
    "ledger_not_json": "台帳の行が JSON でない",
    "ledger_chain": "台帳の連番か前の行のハッシュが合わない",
    "ledger_shape": "台帳の行の形が違う",
}
METRICS = ("coverage", "recall", "false_positive_rate", "precision", "disagreement_rate")
METRIC_NAMES = {
    "coverage": "被覆率",
    "recall": "検出率",
    "false_positive_rate": "誤検知率",
    "precision": "適合率",
    "disagreement_rate": "不一致率",
}
META_NAMES = {"seed": "種", "date": "日付", "snapshot_version": "スナップショットの版", "model": "モデル", "claude_version": "claude の版"}
VERDICT_NAMES = {"met": "満たす", "not_met": "満たさない", "not_established": "評価不成立"}
REASON_NAMES = {
    "coverage_below_min": "被覆率が 95% 未満",
    "no_real_samples": "本物の検体が未測定",
    "no_safe_samples": "安全の検体が未測定",
    "recall_below_min": "検出率が 50% 未満",
    "false_positive_rate_above_max": "誤検知率が 50% 超",
    "skill_not_established": "スキルありが評価不成立",
    "baseline_not_established": "基準線が評価不成立",
}
EXIT_CODES = {"met": 0, "not_met": 3, "not_established": 4}
EXIT_INPUT = 2
EXIT_INTERNAL = 1

# 台帳の行（08-impl-contracts の 5.6。score.py が読む欄だけを確かめ、ほかの欄は見ない）
ZERO_HASH = "0" * 64
LEDGER_OPS = ("create", "update", "transition", "regression", "suppress", "withdraw")
STATES = ("open", "fix_pending", "fixed", "accepted", "withdrawn")
NOT_COUNTED_STATES = ("withdrawn",)  # 誤検知として撤回した指摘は数えない
LOCATION_KINDS = ("file", "config_key", "package")

LABELS_MAX_BYTES = 1024 * 1024
RUNS_MAX_BYTES = 4 * 1024 * 1024
SAMPLE_MAX_BYTES = 1024 * 1024
LEDGER_MAX_BYTES = 64 * 1024 * 1024
TEXT_MAX_CHARS = 2000

_SAMPLE_ID = re.compile(r"B[0-9]{2}")
_CLASS_ID = re.compile(r"[a-z][a-z0-9_]{0,31}")
_VIEWPOINT = re.compile(r"VP-[A-Z0-9]+(?:-[A-Z0-9]+){1,3}")
_CWE = re.compile(r"CWE-[0-9]{1,5}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_DRIVE = re.compile(r"[A-Za-z]:")
_DEFAULT_LABELS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "labels.json")


class InputError(Exception):
    """ラベル・実行の一覧・検体の誤り（終了コード 2）。採点の前に止める"""


class _TooLarge(Exception):
    pass


# ---- 読み取り ----


def _read_bytes(path, limit):
    """上限までのバイト列（1 MiB ずつ読み、上限を超えたら _TooLarge）"""
    chunks = []
    total = 0
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(min(1024 * 1024, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > limit:
                raise _TooLarge()
    return b"".join(chunks)


def _reject_constant(name):
    raise ValueError("JSON に使えない値: " + name)


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("重複した鍵: " + key)
        result[key] = value
    return result


def _loads(text):
    return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)


def _read_input(path, limit, what):
    try:
        data = _read_bytes(path, limit)
    except _TooLarge:
        raise InputError("%sが大きすぎる" % what)
    except OSError:
        raise InputError("%sを読めない" % what)
    try:
        doc = _loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InputError("%sが UTF-8 の JSON でない" % what)
    return data, doc


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _text(value, what, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > TEXT_MAX_CHARS:
        raise InputError("%sが空か長すぎる" % what)
    return value


def _relative_path(value, what):
    """前向きの区切りの相対パス（絶対パス・ドライブ・空・.・.. の部分を許さない）"""
    if not isinstance(value, str) or not value or len(value) > 512:
        raise InputError("%sのパスが無い" % what)
    if "\\" in value or value.startswith("/") or _DRIVE.match(value):
        raise InputError("%sのパスが相対の形でない: %s" % (what, value))
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise InputError("%sのパスに使えない部分がある: %s" % (what, value))
    return value


def _inside(base_real, rel, what):
    """base_real（実体のパス）の下の実体のパス（base_real の外を指せば入力の誤り）"""
    full = os.path.realpath(os.path.join(base_real, *rel.split("/")))
    try:
        common = os.path.commonpath([os.path.normcase(base_real), os.path.normcase(full)])
    except ValueError:
        raise InputError("%sのパスが基準のフォルダの外: %s" % (what, rel))
    if common != os.path.normcase(base_real):
        raise InputError("%sのパスが基準のフォルダの外: %s" % (what, rel))
    return full


def _id_list(value, pattern, what, allow_empty=False):
    if not isinstance(value, list) or (not value and not allow_empty):
        raise InputError("%sが一覧でない" % what)
    seen = []
    for item in value:
        if not isinstance(item, str) or not pattern.fullmatch(item) or item in seen:
            raise InputError("%sの値が違う: %r" % (what, item))
        seen.append(item)
    return seen


# ---- ラベル（bb.bench-labels/1）----


def load_labels(path):
    data, doc = _read_input(path, LABELS_MAX_BYTES, "ラベル")
    if not isinstance(doc, dict) or doc.get("schema") != LABELS_SCHEMA:
        raise InputError("ラベルの schema が %s でない" % LABELS_SCHEMA)
    base = os.path.dirname(os.path.realpath(path))
    classes = []
    viewpoint_class = {}
    cwe_class = {}
    if not isinstance(doc.get("classes"), list) or not doc["classes"]:
        raise InputError("ラベルにクラスが無い")
    for item in doc["classes"]:
        if not isinstance(item, dict):
            raise InputError("ラベルのクラスの形が違う")
        cid = item.get("id")
        if not isinstance(cid, str) or not _CLASS_ID.fullmatch(cid) or cid == OTHER or cid in [c["id"] for c in classes]:
            raise InputError("ラベルのクラスの ID が違う: %r" % (cid,))
        viewpoints = _id_list(item.get("viewpoints"), _VIEWPOINT, "クラス %s の観点" % cid)
        cwes = _id_list(item.get("cwe"), _CWE, "クラス %s の CWE" % cid)
        # 採点だけに使う CWE の別名（LD-73 の (4)）。観点の basis.cwe の和の cwe とは分けて持ち、引くときは両方を使う
        aliases = _id_list(item.get("score_cwe_aliases", []), _CWE, "クラス %s の CWE の別名" % cid, allow_empty=True)
        for vid in viewpoints:
            if vid in viewpoint_class:
                raise InputError("観点 %s が 2 つのクラスにある" % vid)
            viewpoint_class[vid] = cid
        for cwe in cwes + aliases:
            if cwe in cwe_class:
                raise InputError("%s がクラスの cwe か別名に 2 回ある（クラスをまたぐか、cwe と別名の両方）" % cwe)
            cwe_class[cwe] = cid
        classes.append({"id": cid, "name": _text(item.get("name"), "クラス %s の名前" % cid), "viewpoints": viewpoints, "cwe": cwes, "score_cwe_aliases": aliases})
    by_class = dict((c["id"], c) for c in classes)
    samples = []
    seen_targets = set()
    if not isinstance(doc.get("samples"), list) or not doc["samples"]:
        raise InputError("ラベルに検体が無い")
    for item in doc["samples"]:
        samples.append(_load_sample(item, base, by_class, samples, seen_targets))
    samples.sort(key=lambda s: s["id"])
    review = doc.get("review")
    if not isinstance(review, dict) or review.get("status") not in ("unreviewed", "confirmed"):
        raise InputError("ラベルの review の形が違う")
    return {
        "sha256": _sha256(data),
        "version": _text(doc.get("version"), "ラベルの版"),
        "classes": classes,
        "viewpoint_class": viewpoint_class,
        "cwe_class": cwe_class,
        "samples": samples,
        "review": {
            "status": review["status"],
            "by_role": _text(review.get("by_role"), "確認者の役割", allow_none=True),
            "date": _text(review.get("date"), "確認日", allow_none=True),
        },
    }


def _load_sample(item, base, by_class, done, seen_targets):
    if not isinstance(item, dict):
        raise InputError("ラベルの検体の形が違う")
    sid = item.get("id")
    if not isinstance(sid, str) or not _SAMPLE_ID.fullmatch(sid) or sid in [s["id"] for s in done]:
        raise InputError("検体の ID が違う: %r" % (sid,))
    cls = by_class.get(item.get("class")) if isinstance(item.get("class"), str) else None
    if cls is None:
        raise InputError("検体 %s のクラスが一覧に無い" % sid)
    if item.get("kind") not in KINDS or item.get("lang") not in LANGS:
        raise InputError("検体 %s の kind か lang が違う" % sid)
    lines = item.get("lines")
    if not isinstance(lines, list) or len(lines) != 2 or not all(_is_int(n) for n in lines) or not 1 <= lines[0] <= lines[1]:
        raise InputError("検体 %s の行の範囲が違う" % sid)
    viewpoints = _id_list(item.get("viewpoints"), _VIEWPOINT, "検体 %s の観点" % sid)
    if any(vid not in cls["viewpoints"] for vid in viewpoints):
        raise InputError("検体 %s の観点がクラス %s の観点の外" % (sid, cls["id"]))
    sha = item.get("sha256")
    if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
        raise InputError("検体 %s の sha256 の形が違う" % sid)
    target = _relative_path(item.get("target_path"), "検体 %s の置き場所" % sid)
    if target in seen_targets:
        raise InputError("検体 %s の置き場所が重なる" % sid)
    seen_targets.add(target)
    full = _inside(base, _relative_path(item.get("file"), "検体 %s のファイル" % sid), "検体 %s のファイル" % sid)
    try:
        data = _read_bytes(full, SAMPLE_MAX_BYTES)
    except (_TooLarge, OSError):
        raise InputError("検体 %s のファイルを読めない" % sid)
    if _sha256(data) != sha:
        raise InputError("検体 %s のファイルがラベルの sha256 と合わない（検体を変えたらラベルを確かめ直す）" % sid)
    count = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
    if lines[1] > count:
        raise InputError("検体 %s の行の範囲がファイルの行数（%d）を超える" % (sid, count))
    if item["kind"] == "safe":
        _text(item.get("safe_type"), "検体 %s の安全の型" % sid)
    _text(item.get("reason"), "検体 %s の理由" % sid)
    return {
        "id": sid,
        "class": cls["id"],
        "kind": item["kind"],
        "lang": item["lang"],
        "target_path": target,
        "start": lines[0],
        "end": lines[1],
        "sha256": sha,
    }


# ---- 実行の一覧（bb.bench-runs/1）----


def load_runs(path, labels):
    data, doc = _read_input(path, RUNS_MAX_BYTES, "実行の一覧")
    if not isinstance(doc, dict) or doc.get("schema") != RUNS_SCHEMA:
        raise InputError("実行の一覧の schema が %s でない" % RUNS_SCHEMA)
    base = os.path.dirname(os.path.realpath(path))
    meta = doc.get("meta", {})
    if not isinstance(meta, dict) or any(not isinstance(k, str) or not (v is None or isinstance(v, (str, int, float, bool))) for k, v in meta.items()):
        raise InputError("実行の一覧の meta の形が違う（値は文字列・数・真偽・null だけ）")
    by_id = dict((s["id"], s) for s in labels["samples"])
    runs = {}
    if not isinstance(doc.get("runs"), list):
        raise InputError("実行の一覧に runs が無い")
    for item in doc["runs"]:
        if not isinstance(item, dict):
            raise InputError("実行の一覧の行の形が違う")
        arm, sid, rep, status = item.get("arm"), item.get("sample"), item.get("rep"), item.get("status")
        if arm not in ARMS or not isinstance(sid, str) or sid not in by_id or not _is_int(rep) or not 1 <= rep <= REPS or status not in RUN_STATUSES:
            raise InputError("実行の一覧の行が違う: %r %r %r %r" % (arm, sid, rep, status))
        if (arm, sid, rep) in runs:
            raise InputError("実行の一覧の行が重なる: %s %s %d" % (arm, sid, rep))
        if item.get("sample_sha256") != by_id[sid]["sha256"]:
            raise InputError("実行の一覧の %s %s %d の検体の sha256 がラベルと合わない" % (arm, sid, rep))
        ledger = item.get("ledger")
        if status == "ok":
            ledger = _inside(base, _relative_path(ledger, "台帳"), "台帳")
        elif ledger is not None and not isinstance(ledger, str):
            raise InputError("実行の一覧の ledger の形が違う")
        else:
            ledger = None
        runs[(arm, sid, rep)] = {"status": status, "ledger": ledger}
    return {"sha256": _sha256(data), "meta": meta, "runs": runs}


# ---- 台帳（ledger.jsonl の形。08-impl-contracts の 5.6）----


def read_ledger(path):
    """(数える指摘の並び, 問題の符号か None)。連番・前の行のハッシュ・読む欄の形を確かめ、finding_id ごとの最後の行を使う"""
    try:
        data = _read_bytes(path, LEDGER_MAX_BYTES)
    except _TooLarge:
        return None, "ledger_too_large"
    except FileNotFoundError:
        return None, "ledger_missing"
    except OSError:
        return None, "ledger_unreadable"
    if not data:
        return [], None
    if not data.endswith(b"\n"):
        return None, "ledger_partial_line"
    prev = ZERO_HASH
    current = {}
    order = []
    for index, line in enumerate(data.split(b"\n")[:-1], 1):
        try:
            text = line.decode("utf-8")
        except UnicodeDecodeError:
            return None, "ledger_not_utf8"
        try:
            row = _loads(text)
        except ValueError:
            return None, "ledger_not_json"
        if not isinstance(row, dict):
            return None, "ledger_shape"
        if not _is_int(row.get("seq")) or row["seq"] != index or row.get("prev") != prev:
            return None, "ledger_chain"
        finding = row.get("finding")
        if row.get("op") not in LEDGER_OPS or not _finding_ok(finding):
            return None, "ledger_shape"
        if finding["finding_id"] not in current:
            order.append(finding["finding_id"])
        current[finding["finding_id"]] = finding
        prev = _sha256(line + b"\n")
    counted = [current[fid] for fid in order if current[fid]["state"]["value"] not in NOT_COUNTED_STATES]
    return counted, None


def _finding_ok(finding):
    if not isinstance(finding, dict):
        return False
    fid = finding.get("finding_id")
    location, cls, state = finding.get("location"), finding.get("class"), finding.get("state")
    if not isinstance(fid, str) or not fid or len(fid) > 128:
        return False
    if not isinstance(location, dict) or location.get("kind") not in LOCATION_KINDS:
        return False
    path = location.get("path")
    if not isinstance(path, str) or not path or len(path) > 1024:
        return False
    start, end = location.get("line_start"), location.get("line_end")
    for value in (start, end):
        if value is not None and (not _is_int(value) or value < 1):
            return False
    if _is_int(start) and _is_int(end) and start > end:
        return False
    if not isinstance(cls, dict):
        return False
    vid = cls.get("viewpoint_id")
    if vid is not None and (not isinstance(vid, str) or not vid or len(vid) > 64):
        return False
    cwes = cls.get("cwe")
    if not isinstance(cwes, list) or len(cwes) > 64 or any(not isinstance(c, str) or len(c) > 32 for c in cwes):
        return False
    return isinstance(state, dict) and state.get("value") in STATES


# ---- 照合 ----


def _class_order(labels):
    return [c["id"] for c in labels["classes"]] + [OTHER]


def classify(finding, labels):
    """指摘のクラスの並び（クラスの順）。観点の ID が一覧にあればそのクラス、無ければ CWE で引く。どれにも当たらなければ other"""
    cls = finding["class"]
    vid = cls.get("viewpoint_id")
    if vid in labels["viewpoint_class"]:
        return [labels["viewpoint_class"][vid]]
    found = set(labels["cwe_class"][cwe] for cwe in cls["cwe"] if cwe in labels["cwe_class"])
    if not found:
        return [OTHER]
    return [cid for cid in _class_order(labels) if cid in found]


def normalize_path(path):
    text = path.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def located(finding, sample):
    """指摘の所在がラベルの所在（置き場所のファイルと行の範囲）に重なるか。行の無い指摘は重ならない"""
    location = finding["location"]
    if normalize_path(location["path"]) != sample["target_path"]:
        return False
    start, end = location.get("line_start"), location.get("line_end")
    if not _is_int(start):
        return False
    if not _is_int(end):
        end = start
    return start <= sample["end"] and sample["start"] <= end


def _observe(findings, sample, labels):
    """(ラベルに当たったか, ラベルに当たらない指摘のクラスの集合, その指摘の (クラス, 観点の ID, CWE の並び) の集合)"""
    hit = False
    keys = set()
    details = set()
    for finding in findings:
        classes = classify(finding, labels)
        if sample["class"] in classes and located(finding, sample):
            hit = True
            continue
        keys.add(classes[0])
        details.add((classes[0], finding["class"].get("viewpoint_id"), tuple(sorted(set(finding["class"]["cwe"])))))
    return hit, frozenset(keys), frozenset(details)


def observe(findings, sample, labels):
    """1 回の実行の観測（多数決の 1 票）: (ラベルに当たったか, ラベルに当たらない指摘のクラスの集合)。同じラベル・同じクラスの重複は 1 件"""
    hit, keys, _ = _observe(findings, sample, labels)
    return hit, keys


def _decide(hits, misses):
    if hits >= MAJORITY:
        return "hit"
    if misses >= MAJORITY:
        return "miss"
    return "undetermined"


# ---- 採点 ----


def _new_counts():
    names = ("planned", "scored", "samples", "measured", "unmeasured", "tp", "fn", "fp", "tn", "fp_unmatched", "undetermined", "disagree", "agreement_basis")
    return dict((name, 0) for name in names)


def _ratio(numerator, denominator):
    return {"n": numerator, "d": denominator, "value": round(numerator / denominator, 4) if denominator else None}


def _metrics(counts):
    return {
        "coverage": _ratio(counts["scored"], counts["planned"]),
        "recall": _ratio(counts["tp"], counts["tp"] + counts["fn"]),
        "false_positive_rate": _ratio(counts["fp"], counts["fp"] + counts["tn"]),
        "precision": _ratio(counts["tp"], counts["tp"] + counts["fp"] + counts["fp_unmatched"]),
        "disagreement_rate": _ratio(counts["disagree"], counts["agreement_basis"]),
    }


def _established(counts):
    return counts["planned"] > 0 and counts["scored"] * COVERAGE_MIN[1] >= COVERAGE_MIN[0] * counts["planned"]


def _detail_list(key, details):
    """ラベル外の 1 枠（クラス key）の指摘の観点の ID と CWE と、それが出た回の数（決まった順）"""
    counts = {}
    for found in details:
        for cls, vid, cwes in found:
            if cls == key:
                counts[(vid, cwes)] = counts.get((vid, cwes), 0) + 1
    order = sorted(counts, key=lambda item: (item[0] or "", item[1]))
    return [{"viewpoint_id": vid, "cwe": list(cwes), "runs": counts[(vid, cwes)]} for vid, cwes in order]


def sample_result(sample, votes, labels, details=()):
    """1 検体の多数決。votes は採点できた回の観測の並び（採点不能の回は棄権）。details は各回のラベル外の指摘の内訳"""
    scored = len(votes)
    entry = {"sample": sample["id"], "class": sample["class"], "kind": sample["kind"], "scored_runs": scored}
    if scored == 0:
        entry.update({"status": "unmeasured", "decision": None, "outcome": None, "votes": None, "unmatched": [], "disagree": None})
        return entry
    hits = sum(1 for hit, _ in votes if hit)
    decision = _decide(hits, scored - hits)
    if sample["kind"] == "real":
        outcome = "tp" if decision == "hit" else "fn"
    else:
        outcome = "tn" if decision == "miss" else "fp"
    unmatched = []
    keys = set()
    for _, found in votes:
        keys.update(found)
    for key in [cid for cid in _class_order(labels) if cid in keys]:
        key_hits = sum(1 for _, found in votes if key in found)
        key_decision = _decide(key_hits, scored - key_hits)
        unmatched.append(
            {
                "class": key,
                "votes": {"hit": key_hits, "miss": scored - key_hits},
                "decision": key_decision,
                "counted": key_decision != "miss",
                "findings": _detail_list(key, details),
            }
        )
    entry.update(
        {
            "status": "measured",
            "decision": decision,
            "outcome": outcome,
            "votes": {"hit": hits, "miss": scored - hits},
            "unmatched": unmatched,
            "disagree": (len(set(votes)) > 1) if scored >= 2 else None,
        }
    )
    return entry


def score_arm(labels, arm, observations):
    """1 つの腕（スキルあり・基準線）の採点。observations は (腕, 検体, 回) → (状態, 詳細, 指摘の並び)"""
    totals = _new_counts()
    per_class = dict((c["id"], _new_counts()) for c in labels["classes"])
    other_unmatched = 0
    samples = []
    unscorable = []
    for sample in labels["samples"]:
        group = per_class[sample["class"]]
        votes = []
        details = []
        for rep in range(1, REPS + 1):
            for counts in (totals, group):
                counts["planned"] += 1
            status, detail, findings = observations.get((arm, sample["id"], rep), ("missing", None, None))
            if status != "ok":
                unscorable.append({"sample": sample["id"], "rep": rep, "reason": status, "detail": detail})
                continue
            for counts in (totals, group):
                counts["scored"] += 1
            hit, keys, found = _observe(findings, sample, labels)
            votes.append((hit, keys))
            details.append(found)
        entry = sample_result(sample, votes, labels, details)
        samples.append(entry)
        for counts in (totals, group):
            counts["samples"] += 1
            counts["unmeasured" if entry["status"] == "unmeasured" else "measured"] += 1
        if entry["status"] == "unmeasured":
            continue
        for counts in (totals, group):
            counts[entry["outcome"]] += 1
            if entry["decision"] == "undetermined":
                counts["undetermined"] += 1
            if entry["disagree"] is not None:
                counts["agreement_basis"] += 1
                if entry["disagree"]:
                    counts["disagree"] += 1
        for item in entry["unmatched"]:
            if not item["counted"]:
                continue
            # ラベル外の誤検知は、指摘のクラスに数える（クラスの外は other だけ）
            totals["fp_unmatched"] += 1
            if item["decision"] == "undetermined":
                totals["undetermined"] += 1
            if item["class"] in per_class:
                per_class[item["class"]]["fp_unmatched"] += 1
                if item["decision"] == "undetermined":
                    per_class[item["class"]]["undetermined"] += 1
            else:
                other_unmatched += 1
    classes = []
    for cls in labels["classes"]:
        counts = per_class[cls["id"]]
        classes.append(
            {
                "id": cls["id"],
                "name": cls["name"],
                "status": "measured" if counts["measured"] else "unmeasured",
                "established": _established(counts),
                "counts": counts,
                "metrics": _metrics(counts),
            }
        )
    by_reason = {}
    for item in unscorable:
        by_reason[item["reason"]] = by_reason.get(item["reason"], 0) + 1
    return {
        "arm": arm,
        "established": _established(totals),
        "counts": totals,
        "fp_unmatched_other": other_unmatched,
        "metrics": _metrics(totals),
        "classes": classes,
        "samples": samples,
        "unscorable": unscorable,
        "unscorable_by_reason": by_reason,
    }


def guard(arm):
    """AC-36 の粗いガード（スキルありの、全クラスをまとめた多数決の値）。被覆率が足りなければ判定しない"""
    counts = arm["counts"]
    real = counts["tp"] + counts["fn"]
    safe = counts["fp"] + counts["tn"]
    reasons = []
    if not arm["established"]:
        reasons.append("coverage_below_min")
    if real == 0:
        reasons.append("no_real_samples")
    if safe == 0:
        reasons.append("no_safe_samples")
    if reasons:
        return {"arm": arm["arm"], "verdict": "not_established", "reasons": reasons}
    if counts["tp"] * RECALL_MIN[1] < RECALL_MIN[0] * real:
        reasons.append("recall_below_min")
    if counts["fp"] * FALSE_POSITIVE_RATE_MAX[1] > FALSE_POSITIVE_RATE_MAX[0] * safe:
        reasons.append("false_positive_rate_above_max")
    return {"arm": arm["arm"], "verdict": "not_met" if reasons else "met", "reasons": reasons}


def _delta(left, right, established):
    if not established or left["value"] is None or right["value"] is None:
        return None
    return round(left["value"] - right["value"], 4)


def compare(skill, baseline):
    """スキルあり − 基準線（記録だけ。どちらかが評価不成立なら差を出さない）"""
    reasons = []
    if not skill["established"]:
        reasons.append("skill_not_established")
    if not baseline["established"]:
        reasons.append("baseline_not_established")
    established = not reasons
    classes = []
    for left, right in zip(skill["classes"], baseline["classes"]):
        classes.append({"id": left["id"], "delta": dict((m, _delta(left["metrics"][m], right["metrics"][m], established)) for m in METRICS)})
    return {
        "status": "established" if established else "not_established",
        "reasons": reasons,
        "delta": dict((m, _delta(skill["metrics"][m], baseline["metrics"][m], established)) for m in METRICS),
        "classes": classes,
    }


def evaluate(labels_path, runs_path):
    """採点の全体（純粋な関数。同じ入力なら同じ結果）"""
    labels = load_labels(labels_path)
    runs = load_runs(runs_path, labels)
    observations = {}
    read = {}  # 同じ台帳のファイルを指す回は 1 回だけ読む
    for key in sorted(runs["runs"]):
        run = runs["runs"][key]
        if run["status"] != "ok":
            observations[key] = (run["status"], None, None)
            continue
        if run["ledger"] not in read:
            read[run["ledger"]] = read_ledger(run["ledger"])
        findings, problem = read[run["ledger"]]
        observations[key] = ("malformed", problem, None) if problem else ("ok", None, findings)
    arms = dict((arm, score_arm(labels, arm, observations)) for arm in ARMS)
    meta = dict(runs["meta"])
    missing = [key for key in META_KEYS if meta.get(key) in (None, "")]
    result = {
        "schema": RESULT_SCHEMA,
        "labels": {
            "sha256": labels["sha256"],
            "version": labels["version"],
            "samples": len(labels["samples"]),
            "classes": [c["id"] for c in labels["classes"]],
            "score_cwe_aliases": dict((c["id"], c["score_cwe_aliases"]) for c in labels["classes"]),
            "review": labels["review"],
        },
        "runs": {"sha256": runs["sha256"]},
        "meta": meta,
        "meta_missing": missing,
        "rules": {
            "reps": REPS,
            "majority": MAJORITY,
            "coverage_min": "%d/%d" % COVERAGE_MIN,
            "recall_min": "%d/%d" % RECALL_MIN,
            "false_positive_rate_max": "%d/%d" % FALSE_POSITIVE_RATE_MAX,
            "not_counted_states": list(NOT_COUNTED_STATES),
            "undetermined": "real=fn, safe=fp, unmatched=fp",
            "class_lookup": "viewpoint_id, then cwe + score_cwe_aliases",
        },
        "arms": arms,
        "comparison": compare(arms["skill"], arms["baseline"]),
        "guard": guard(arms["skill"]),
    }
    result["notes"] = notes(result)
    result["summary"] = summary_lines(result)
    return result


# ---- 人向けの要約 ----


def _pct(ratio):
    if ratio["value"] is None:
        return "%d/%d（値なし）" % (ratio["n"], ratio["d"])
    return "%d/%d（%.1f%%）" % (ratio["n"], ratio["d"], ratio["value"] * 100)


def _points(value):
    if value is None:
        return "値なし"
    return "%+.1f ポイント" % (value * 100)


def notes(result):
    items = []
    if result["labels"]["review"]["status"] != "confirmed":
        items.append("ラベルは作った者とは別の担当の確認が済んでいない（review.status が confirmed でない）")
    if result["meta_missing"]:
        items.append("結果に添える値が無い（不明）: " + "・".join(META_NAMES[key] for key in result["meta_missing"]))
    for arm in ARMS:
        data = result["arms"][arm]
        unmeasured = [c["name"] for c in data["classes"] if c["status"] == "unmeasured"]
        if unmeasured:
            items.append("ベンチ未測定のクラス（%s）: %s" % (ARM_NAMES[arm], "・".join(unmeasured)))
        if data["counts"]["undetermined"]:
            items.append("2 票に届かない枠を安全側に数えた（%s）: %d 件" % (ARM_NAMES[arm], data["counts"]["undetermined"]))
        if data["fp_unmatched_other"]:
            items.append("ベンチのクラスの外の指摘をラベル外の誤検知に数えた（%s）: %d 件" % (ARM_NAMES[arm], data["fp_unmatched_other"]))
    return items


def _arm_line(data):
    counts = data["counts"]
    metrics = data["metrics"]
    line = "%s: " % ARM_NAMES[data["arm"]] + "・".join("%s %s" % (METRIC_NAMES[m], _pct(metrics[m])) for m in METRICS)
    line += "・ラベル外の誤検知 %d" % counts["fp_unmatched"]
    if not data["established"]:
        line += "（評価不成立: 被覆率が 95% 未満）"
    if data["unscorable"]:
        line += "・採点不能 " + "・".join("%s %d" % (UNSCORABLE_NAMES.get(k, k), v) for k, v in sorted(data["unscorable_by_reason"].items()))
    return line


def _unmatched_line(data, names):
    """数えたラベル外の誤検知の内訳（検体・クラス・観点の ID・CWE・出た回の数）。無ければ None"""
    parts = []
    for entry in data["samples"]:
        for item in entry["unmatched"]:
            if not item["counted"]:
                continue
            found = "、".join(
                "%s %s %d 回" % (f["viewpoint_id"] or "観点なし", "・".join(f["cwe"]) or "CWE なし", f["runs"]) for f in item["findings"]
            )
            parts.append("%s %s［%s］" % (entry["sample"], names.get(item["class"], "クラスの外"), found))
    if not parts:
        return None
    return "ラベル外の誤検知の内訳（%s）: " % ARM_NAMES[data["arm"]] + " / ".join(parts)


def summary_lines(result):
    labels = result["labels"]
    meta = result["meta"]
    lines = [
        "L4 誤検知ベンチの採点（%s）" % RESULT_SCHEMA,
        "ラベル: %d 検体・%d クラス・版 %s・SHA-256 の先頭 %s・確認 %s"
        % (labels["samples"], len(labels["classes"]), labels["version"], labels["sha256"][:12], "済み" if labels["review"]["status"] == "confirmed" else "未確認"),
        "添えるもの: " + "・".join("%s=%s" % (META_NAMES[key], meta[key] if meta.get(key) not in (None, "") else "不明") for key in META_KEYS),
    ]
    for arm in ARMS:
        lines.append(_arm_line(result["arms"][arm]))
    comparison = result["comparison"]
    if comparison["status"] == "established":
        lines.append("差（スキルあり − 基準線）: " + "・".join("%s %s" % (METRIC_NAMES[m], _points(comparison["delta"][m])) for m in METRICS if m != "coverage"))
    else:
        lines.append("差（スキルあり − 基準線）: 評価不成立（" + "・".join(REASON_NAMES[r] for r in comparison["reasons"]) + "）")
    verdict = result["guard"]
    text = "粗いガード（スキルあり・全クラス・多数決。検出率 50% 未満か誤検知率 50% 超で満たさない）: " + VERDICT_NAMES[verdict["verdict"]]
    if verdict["reasons"]:
        text += "（" + "・".join(REASON_NAMES[r] for r in verdict["reasons"]) + "）"
    lines.append(text)
    parts = []
    for cls in result["arms"]["skill"]["classes"]:
        if cls["status"] == "unmeasured":
            parts.append("%s 未測定" % cls["name"])
            continue
        metrics = cls["metrics"]
        parts.append("%s 検出 %s・誤検知 %s" % (cls["name"], _pct(metrics["recall"]), _pct(metrics["false_positive_rate"])))
    lines.append("クラス別（スキルあり）: " + " / ".join(parts))
    names = dict((cls["id"], cls["name"]) for cls in result["arms"]["skill"]["classes"])
    for arm in ARMS:
        line = _unmatched_line(result["arms"][arm], names)
        if line:
            lines.append(line)
    for item in result["notes"]:
        lines.append("注記: " + item)
    return lines


# ---- 入口 ----


def main(argv=None):
    parser = argparse.ArgumentParser(prog="score.py", description="L4 の誤検知ベンチの採点（台帳だけを読む。結果は標準出力）")
    parser.add_argument("--runs", required=True, help="実行の一覧（bb.bench-runs/1）のパス")
    parser.add_argument("--labels", default=_DEFAULT_LABELS, help="ラベル（bb.bench-labels/1）のパス。既定は同じフォルダの labels.json")
    parser.add_argument("--format", choices=("json", "text"), default="json", help="json は結果の全体、text は人向けの要約")
    args = parser.parse_args(argv)
    try:
        result = evaluate(args.labels, args.runs)
    except InputError as exc:
        sys.stderr.write("入力の誤り: %s\n" % exc)
        return EXIT_INPUT
    except Exception as exc:  # noqa: BLE001（内部の誤りは種類だけを出し、本文と traceback を出さない）
        sys.stderr.write("内部エラー（%s）\n" % type(exc).__name__)
        return EXIT_INTERNAL
    if args.format == "json":
        sys.stdout.write(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    else:
        sys.stdout.write("\n".join(result["summary"]) + "\n")
    return EXIT_CODES[result["guard"]["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
