# 利用者が見る成果物（報告書と承諾）の置き場所
# - 基準: 対象のパスを含む Git のリポジトリのルートの直下（paths.find_repo_root の厳しい形で受け入れたものだけ）。対象がリポジトリで
#   ない・.git の形を確かめられないときは、ホームの直下。どちらも相対は names.OUTPUT_ROOT_RELATIVE（.agent/.local/plugins/<名前>）
# - 対象のリポジトリの本体（コード・設定・ハーネス）には書かない。書けるのは、決めた 1 つのフォルダの中だけ（safe_io.Roots の within。
#   ルートから各部分がリンクでないことを確かめる）
# - 名前: 対象のフォルダの名前（リポジトリのルートならリポジトリ名、ルートの下やリポジトリの外のフォルダならサイト名）。大文字と
#   小文字・日本語を保ち、フォルダ名に使えない文字だけを置き換える。同じ基準の下で別の対象と重なるとき（と、対象の中に報告書を
#   書けずにホーム側へ置くとき）だけ、対象の鍵の先頭 8 文字を付ける
# - 決めた場所は registry/outputs/{target_key}.json に記録し、次からも同じ名前を使う（登録簿の targets/ の形は変えない。前の版の
#   スクリプトはこのフォルダを読まない）
# - 中の形: {名前}/consents/（承諾の記録と承諾書の写し）・{名前}/yyyyMMdd_reports/（報告書）
# - 報告書のファイル名: Report_{名前}_yyyyMMdd.html・summary.md・detail.md。同じ日の 2 回目の実行からは、どれにも同じ番号
#   （_2・_3…）を付けて前の報告書を上書きしない。同じ実行でもう一度作ったときは、その実行の同じ名前に書き直す
# - .gitignore で除外されているかは置き場所の決定に使わない（除外されていなければ、実行の最後に警告する。tree/git_ro の
#   output_exclusion）
# - 実行 ID と報告書の対応は、内部の記録 {対象フォルダ}/runs/{run_id}/report.json に置く（bb.report/1）。版 0.1.0 が作った
#   {対象フォルダ}/reports/{run_id}/ も、報告書のある実行として数える
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unicodedata

from core import BBError, hiddenchars, jsonio, names, paths, registry, safe_io, schema

KIND_REPO = "repo"
KIND_HOME = "home"
CONSENTS_DIR = "consents"
REPORTS_SUFFIX = "_reports"
RECORD_SCHEMA = "bb.output/1"
REPORT_SCHEMA = "bb.report/1"
REPORT_NAME = "report.json"
LEGACY_REPORTS_DIR = "reports"  # 版 0.1.0 の報告書の置き場所（対象フォルダの直下）
# その報告書に、どの診断範囲の記載があるか（診断・再確認・どちらも無い〔report-only〕）。次の報告書が、前に診断した実行を案内するのに使う
COVERAGE_AUDIT, COVERAGE_RETEST, COVERAGE_NONE = "audit", "retest", "none"
LOCK_NAME = "outputs"
DEFAULT_NAME = "target"
NAME_MAX_CHARS = 64
NAME_MAX_BYTES = 180  # ファイル名は「Report_」と日付と拡張子が付くので、255 バイトに余裕を持たせる
_FORBIDDEN = frozenset('<>:"/\\|?*')
_REPORTS_DIR = re.compile(r"([0-9]{8})" + REPORTS_SUFFIX)
_DETAIL_FILE = re.compile(r"detail(?:_([1-9][0-9]{0,3}))?\.md")

# 基準がリポジトリにならなかった理由（paths.find_repo_root の理由と、本モジュールの理由）
REASON_REPO = "target_repo"
REASON_NO_REPO = "no_repo"
REASON_UNUSABLE = "path_unusable"  # .agent から下の途中に、リンクかフォルダでない物がある
REASON_UNWRITABLE = "unwritable"  # フォルダを作れない（読み取り専用など）
# 対象がリポジトリなのにホーム側へ置くときに、利用者へ示す文
FALLBACK_LABELS = {
    "link_in_path": "対象の .git がリンクなので、ホーム側に置きます",
    "bare_repository": "対象の経路に bare の形のフォルダがあるので、ホーム側に置きます",
    "invalid_git_dir": "対象の .git の形を確かめられないので、ホーム側に置きます",
    REASON_UNUSABLE: "対象の %s までの途中にリンクかフォルダでない物があるので、ホーム側に置きます" % names.OUTPUT_ROOT_SLASH,
    REASON_UNWRITABLE: "対象の %s にフォルダを作れないので、ホーム側に置きます" % names.OUTPUT_ROOT_SLASH,
}
# 一度ホーム側に決めたら、同じ対象ではその場所を使い続ける理由（途中で基準が変わって、承諾の記録を見失わないように）
STICKY_REASONS = (REASON_UNUSABLE, REASON_UNWRITABLE)

RECORD = schema.Obj(
    required={
        "schema": schema.Const(RECORD_SCHEMA),
        "target_key": schema.Str(pattern=schema.TARGET_KEY),
        "target_realpath": schema.Str(min_len=1, max_len=4096),
        "kind": schema.Str(enum=(KIND_REPO, KIND_HOME)),
        "reason": schema.Str(min_len=1, max_len=64),
        "base": schema.Str(min_len=1, max_len=4096),
        "name": schema.Str(min_len=1, max_len=NAME_MAX_CHARS + 16),
        "created_at": schema.Time(),
        "updated_at": schema.Time(),
    }
)
REPORT_FILES = ("summary", "detail", "html")  # 書く順（名前の長い HTML を最後に）
MAX_REPORTS_PER_DAY = 1000
REPORT_LOCK_SUFFIX = ".reports"  # 番号を選んでから書き終えるまでの排他の名前（対象の鍵の後ろに付ける）


def _per_file(spec):
    """報告書のファイルごとの値（要約と詳細は必ずあり、HTML は作った実行だけ）"""
    return schema.Obj(required={"summary": spec, "detail": spec}, optional={"html": spec})


REPORT = schema.Obj(
    required={
        "schema": schema.Const(REPORT_SCHEMA),
        "run_id": schema.Str(pattern=schema.RUN_ID),
        "created_at": schema.Time(),
        "dir": schema.Str(min_len=1, max_len=4096),
        "files": _per_file(schema.Str(min_len=1, max_len=255)),
        "sha256": _per_file(schema.Str(pattern=schema.SHA256)),
        "ledger_seq": schema.Int(minimum=0),
        "coverage": schema.Str(enum=(COVERAGE_AUDIT, COVERAGE_RETEST, COVERAGE_NONE)),
    }
)


# ---- 名前 ----


def _clip(text, reserve=0):
    """名前の上限に切る（reserve は、後ろに足す分として空けておく文字数）"""
    text = text[: NAME_MAX_CHARS - reserve]
    while len(text.encode("utf-8", "replace")) > NAME_MAX_BYTES - reserve:
        text = text[:-1]
    return text


def folder_name(text):
    """フォルダ名とファイル名に使う対象の名前。NFC にそろえ、隠し文字と制御文字を除き、使えない文字を _ にし、前後の空白と末尾の .
    を除く。空・. だけは target、Windows の予約名（拡張子つきを含む）は前に _ を付ける"""
    value = unicodedata.normalize("NFC", text if isinstance(text, str) else "")
    out = []
    for ch in value:
        if hiddenchars.is_hidden(ch) or 0xD800 <= ord(ch) <= 0xDFFF:
            continue
        category = unicodedata.category(ch)
        if ch in _FORBIDDEN or category in ("Cc", "Zl", "Zp"):
            out.append("_")
        elif category == "Zs":
            out.append(" ")
        else:
            out.append(ch)
    value = _clip(" ".join("".join(out).split())).rstrip(" .")
    if value.strip("._ ") == "":
        return DEFAULT_NAME
    if value.split(".", 1)[0].rstrip(" ").lower() in paths.RESERVED_NAMES:
        value = "_" + value
    return value


def target_name(target_realpath):
    """対象のフォルダの名前（ドライブの根など、名前の無い対象は target）"""
    return folder_name(os.path.basename(safe_io.realpath(target_realpath).rstrip("\\/")))


# ---- 置き場所 ----


def output_home(deps):
    """ホーム側の基準: ホーム（ホーム側の基点の綴りから names.DATA_ROOT_RELATIVE の部分を外した所）の下の names.OUTPUT_ROOT_RELATIVE。
    ホーム側の基点と同じホームを使う（Windows は USERPROFILE の下。別に決めて食い違わせない）"""
    home = os.path.abspath(deps.home_base)
    for part in reversed(names.DATA_ROOT_RELATIVE):
        home, tail = os.path.split(home)
        if os.path.normcase(tail) != os.path.normcase(part):
            raise BBError("ホーム側の基点の形が違うため、成果物の置き場所を決められません", exit_code=13)
    return safe_io.realpath(os.path.join(home, *names.OUTPUT_ROOT_RELATIVE))


class Output(object):
    """成果物の置き場所。dir は {基準}/.agent/.local/plugins/<名前>/{対象の名前}。anchor は途中のリンクを確かめる起点（リポジトリの
    ルートか、ホーム側の基準）"""

    __slots__ = ("kind", "reason", "anchor", "base", "name", "dir")

    def __init__(self, kind, reason, anchor, base, name):
        self.kind = kind
        self.reason = reason
        self.anchor = anchor
        self.base = base
        self.name = name
        self.dir = os.path.join(base, name)

    def path(self, rel):
        return os.path.join(self.dir, *rel.split("/"))

    def roots(self):
        """書き込みの基点。anchor から各部分を確かめ、書けるのは dir の中だけ"""
        return safe_io.Roots([self.anchor], within=[self.dir])

    def fallback_line(self):
        """対象がリポジトリなのにホーム側へ置く理由の文（無ければ None）"""
        return FALLBACK_LABELS.get(self.reason) if self.kind == KIND_HOME else None


def _same_spelling(a, b):
    """同じ綴りのパスか。対象の中の経路は、リンクの確かめの前に実体パスへ解かない（リンクの先がネットワークの場所でもたどらない）
    ように、文字列だけで比べる"""
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _plain(anchor, path):
    """anchor から path までの途中に、リンクかフォルダでない物が無いか（無いフォルダは後で作る）。リンクの先には触れない"""
    current = anchor
    for part in os.path.relpath(path, anchor).split(os.sep):
        current = os.path.join(current, part)
        try:
            if safe_io.lstat_or_none(current) is None:
                return True
        except OSError:
            return False
        if not safe_io.is_dir_nofollow(current):
            return False
    return True


def _usable(anchor, base, name):
    """置き場所として使えるか（承諾を置くフォルダまでの途中に、リンクかフォルダでない物が無い）"""
    return _plain(anchor, os.path.join(base, name, CONSENTS_DIR))


def locate(deps, target_realpath, boundary=None):
    """(kind, reason, anchor, base)。対象のリポジトリの直下か、ホーム側"""
    target = safe_io.realpath(target_realpath)
    try:
        root, why = paths.find_repo_root(target, boundary)
    except OSError:
        root, why = None, "invalid_git_dir"
    if root is None:
        home = output_home(deps)
        return KIND_HOME, why, home, home
    real = safe_io.realpath(root)
    return KIND_REPO, REASON_REPO, real, os.path.join(real, *names.OUTPUT_ROOT_RELATIVE)


# ---- 決めた場所の記録 ----


def records_dir(deps):
    return os.path.join(paths.registry_dir(deps), "outputs")


def record_path(deps, target_key):
    if not schema.is_target_key(target_key):
        raise ValueError("target_key の形が違う")
    return os.path.join(records_dir(deps), target_key + ".json")


def load_record(deps, target_key):
    """決めた場所の記録（無い・読めない・形が違えば None。場所は毎回決め直せるので、壊れた記録で止めない）"""
    try:
        doc = safe_io.read_json(record_path(deps, target_key), base=paths.home_base(deps), max_bytes=65536, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if doc is None or schema.validate(doc, RECORD) or doc["target_key"] != target_key:
        return None
    return doc if folder_name(doc["name"]) == doc["name"] else None


def _taken(deps, target_key, base, name):
    """同じ基準の下の同じ名前（大文字小文字を区別しない）を、別の対象が使っているか"""
    for item in safe_io.listdir(records_dir(deps)):
        key = item[:-5] if item.endswith(".json") else ""
        if key == target_key or not schema.is_target_key(key):
            continue
        other = load_record(deps, key)
        if other is not None and other["name"].casefold() == name.casefold() and _same_spelling(other["base"], base):
            return True
    return False


def recorded_folder(deps, target_key):
    """決めた場所の (記録, フォルダ, 途中が使えるか)。フォルダは、途中にリンクかフォルダでない物が無く、もう在るときだけ（ほかは
    None）。記録が無ければ (None, None, True)"""
    record = load_record(deps, target_key)
    if record is None:
        return None, None, True
    anchor = record["base"]
    if record["kind"] == KIND_REPO:
        for _part in names.OUTPUT_ROOT_RELATIVE:
            anchor = os.path.dirname(anchor)
    folder = os.path.join(record["base"], record["name"])
    if not _plain(anchor, folder):
        return record, None, False
    return record, folder if safe_io.lstat_or_none(folder) is not None else None, True


def _keyed_name(target_key, target_realpath):
    """対象の鍵の先頭を付けた名前（付けた後も名前の上限に収める）"""
    suffix = "-" + target_key[:8]
    return _clip(target_name(target_realpath), len(suffix)).rstrip(" .") + suffix


def _free_name(deps, target_key, target_realpath, base):
    """base の下で使う名前（別の対象が使っている名前なら、対象の鍵の先頭を付ける）"""
    name = target_name(target_realpath)
    return _keyed_name(target_key, target_realpath) if _taken(deps, target_key, base, name) else name


def _choose(deps, target_key, target_realpath, boundary):
    kind, reason, anchor, base = locate(deps, target_realpath, boundary)
    record = load_record(deps, target_key)
    if record is not None and record["target_realpath"] != safe_io.to_slash(safe_io.realpath(target_realpath)):
        record = None
    if record is not None and record["kind"] == KIND_HOME and record["reason"] in STICKY_REASONS and kind == KIND_REPO:
        home = output_home(deps)
        kind, reason, anchor, base = KIND_HOME, record["reason"], home, home
    if record is not None and _same_spelling(record["base"], base):
        name = record["name"]
    else:
        name = _free_name(deps, target_key, target_realpath, base)
    if kind == KIND_REPO and not _usable(anchor, base, name):
        home = output_home(deps)
        return _home_choice(deps, target_key, target_realpath, REASON_UNUSABLE, home)
    return Output(kind, reason, anchor, base, name)


def _home_choice(deps, target_key, target_realpath, reason, home):
    return Output(KIND_HOME, reason, home, home, _free_name(deps, target_key, target_realpath, home))


def resolve(deps, target_key, target_realpath, boundary=None):
    """置き場所を決める（書かない。表示と、記録した承諾の読み取りに使う）"""
    return _choose(deps, target_key, target_realpath, boundary)


def _save_record(deps, target_key, target_realpath, output):
    now = jsonio.iso_utc(deps.now())
    before = load_record(deps, target_key)
    doc = {
        "schema": RECORD_SCHEMA,
        "target_key": target_key,
        "target_realpath": safe_io.to_slash(safe_io.realpath(target_realpath)),
        "kind": output.kind,
        "reason": output.reason,
        "base": safe_io.to_slash(output.base),
        "name": output.name,
        "created_at": before["created_at"] if before else now,
        "updated_at": now,
    }
    errors = schema.validate(doc, RECORD)
    if errors:
        raise BBError("成果物の置き場所の記録の形が違います: " + errors[0], exit_code=1)
    roots = paths.roots(deps)
    safe_io.ensure_dir(records_dir(deps), roots)
    safe_io.write_json(record_path(deps, target_key), doc, roots)


def prepare(deps, target_key, target_realpath, boundary=None):
    """書く前に呼ぶ: 置き場所を決め、フォルダを作り、決めた場所を記録して返す。対象のリポジトリの中にフォルダを作れなければ
    （読み取り専用など）、ホーム側に置く（長い診断の最後に報告書を失わないため）。ホーム側にも作れなければ SafeIOError"""
    with registry.lock(deps, LOCK_NAME):
        output = _choose(deps, target_key, target_realpath, boundary)
        try:
            safe_io.ensure_dir(output.dir, output.roots())
        except safe_io.SafeIOError:
            if output.kind != KIND_REPO:
                raise
            output = _home_choice(deps, target_key, target_realpath, REASON_UNWRITABLE, output_home(deps))
            safe_io.ensure_dir(output.dir, output.roots())
        _save_record(deps, target_key, target_realpath, output)
        return output


def home_side(deps, target_key, target_realpath):
    """対象の中に報告書を書けなかったときの、ホーム側の置き場所（フォルダを作って返す）。決めた場所の記録は変えない（対象の中にある
    承諾の記録を見失わないように）。記録に残らない名前がほかの対象の名前と重なると、2 つの対象の報告書が同じフォルダに混ざるので、
    いつも対象の鍵を付ける"""
    home = output_home(deps)
    output = Output(KIND_HOME, REASON_UNWRITABLE, home, home, _keyed_name(target_key, target_realpath))
    safe_io.ensure_dir(output.dir, output.roots())
    return output


def relative_in(target_realpath, deps, target_key):
    """決めた場所が対象の中にあるとき、対象からの相対（/ 区切り。末尾に / を付ける）。対象の外・記録なしは None。対象の不変の比較
    （tree/tree_guard）が、本プラグインの書いた物を対象の変化に数えないために使う"""
    record = load_record(deps, target_key)
    if record is None or record["kind"] != KIND_REPO:
        return None
    target = safe_io.realpath(target_realpath)
    folder = os.path.join(record["base"], record["name"])
    if not safe_io.is_within(os.path.abspath(folder), target) or _same_spelling(folder, target):
        return None
    return safe_io.to_slash(os.path.relpath(os.path.abspath(folder), target)) + "/"


# ---- 報告書のフォルダと、実行 ID との対応 ----


def reports_dir_name(day):
    """報告書のフォルダの名前（yyyyMMdd_reports。day は利用者の地域の日付）"""
    return day.strftime("%Y%m%d") + REPORTS_SUFFIX


def is_reports_dir_name(name):
    return isinstance(name, str) and _REPORTS_DIR.fullmatch(name) is not None


def report_file_names(name, stamp, number=1):
    """報告書のファイル名（stamp は yyyyMMdd。number は同じ日の何番目の実行か。2 からは番号を付ける）"""
    suffix = "" if number == 1 else "_%d" % number
    return {
        "html": "Report_%s_%s%s.html" % (name, stamp, suffix),
        "summary": "summary%s.md" % suffix,
        "detail": "detail%s.md" % suffix,
    }


def choose_report(output, target_dir, run_id, day):
    """この実行の報告書の (フォルダ, {html・summary・detail: ファイル名})。この実行の報告書がもうあれば同じ所、無ければ day の
    フォルダの中でどのファイルも無い番号。選んでから書き終えるまで、呼び手が registry.lock で排他する"""
    record = load_report(target_dir, run_id)
    if record is not None:
        folder = os.path.join(output.dir, os.path.basename(record["dir"]))
        day_part = _REPORTS_DIR.fullmatch(os.path.basename(folder))
        numbered = _DETAIL_FILE.fullmatch(record["files"]["detail"])
        if day_part and numbered and _same_spelling(folder, record["dir"]) and _plain(output.dir, folder):
            return folder, report_file_names(output.name, day_part.group(1), int(numbered.group(1) or 1))
    folder = output.path(reports_dir_name(day))
    if not _plain(output.dir, folder):
        raise safe_io.SafeIOError("not_dir", "報告書のフォルダがリンクかファイルです")
    for number in range(1, MAX_REPORTS_PER_DAY):
        files = report_file_names(output.name, day.strftime("%Y%m%d"), number)
        if not any(safe_io.exists(os.path.join(folder, name)) for name in files.values()):
            return folder, files
    raise safe_io.SafeIOError("exists", "同じ日の報告書の番号が上限に達しました")


def save_report(target_dir, run_id, folder, files, digests, ledger_seq, now, roots, coverage):
    """その実行の報告書の記録を書く（報告書のファイルを書き終えた後に呼ぶ）"""
    doc = {
        "schema": REPORT_SCHEMA,
        "run_id": run_id,
        "created_at": now,
        "dir": safe_io.to_slash(folder),
        "files": dict(files),
        "sha256": dict(digests),
        "ledger_seq": ledger_seq,
        "coverage": coverage,
    }
    errors = schema.validate(doc, REPORT)
    if errors:
        raise BBError("報告書の記録の形が違います: " + errors[0], exit_code=1)
    path = report_record_path(target_dir, run_id)
    safe_io.ensure_dir(os.path.dirname(path), roots)
    safe_io.write_json(path, doc, roots)


def report_label(target_dir, run_id):
    """報告書を指す短い文（実行 ID と、分かるなら置き場所の名前）。報告書の「前回の報告書」に使う。ローカルの絶対パスは入れない"""
    record = load_report(target_dir, run_id)
    if record is None:
        return run_id
    files = record["files"]
    return "%s（%s/%s）" % (run_id, os.path.basename(record["dir"]), files.get("html") or files["detail"])


def report_record_path(target_dir, run_id):
    return os.path.join(target_dir, "runs", run_id, REPORT_NAME)


def load_report(target_dir, run_id):
    """その実行の報告書の記録（bb.report/1。無い・読めない・形が違えば None）"""
    if not schema.is_run_id(run_id):
        return None
    try:
        doc = safe_io.read_json(report_record_path(target_dir, run_id), base=target_dir, max_bytes=65536, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None
    if doc is None or schema.validate(doc, REPORT) or doc["run_id"] != run_id:
        return None
    return doc


def unknown_reports(output, target_dir):
    """置き場所の yyyyMMdd_reports/ と直下にある物のうち、この端末の診断の記録（runs/*/report.json）に無い物の
    [(フォルダの名前か None〔直下〕, 数)]。
    対象のリポジトリに初めから入っていた偽の報告書を、本プラグインの物と取り違えないための知らせに使う（名前や拡張子を変えた物も数える）。
    ファイルの名前は対象の側が決められるので返さない。フォルダの名前は 8 桁の数字と _reports だけで、大文字小文字の違う綴りも見る
    （大文字小文字を区別しない所では、そこへ書くことになるため）。リンクのフォルダは、中を見ずに 1 と数える"""
    known = set()
    for run_id in safe_io.listdir(os.path.join(target_dir, "runs")):
        record = load_report(target_dir, run_id)
        if record is not None:
            known.update(os.path.normcase(os.path.join(record["dir"], name)) for name in record["files"].values())
    found, direct = [], 0
    for day in sorted(safe_io.listdir(output.dir)):
        folder = output.path(day)
        if not is_reports_dir_name(day.lower()):
            direct += 1 if day.lower() != CONSENTS_DIR else 0
            continue
        count = 1
        if safe_io.is_dir_nofollow(folder):
            count = sum(1 for name in safe_io.listdir(folder) if os.path.normcase(os.path.join(folder, name)) not in known)
        if count:
            found.append((day.lower(), count))
    return found + ([(None, direct)] if direct else [])


def has_report(target_dir, run_id):
    """その実行の報告書があるか（記録か、版 0.1.0 のフォルダ）"""
    if not schema.is_run_id(run_id):
        return False
    return load_report(target_dir, run_id) is not None or safe_io.is_dir_nofollow(os.path.join(target_dir, LEGACY_REPORTS_DIR, run_id))


def reported_runs(target_dir):
    """報告書のある実行の run_id（昇順）"""
    found = set(name for name in safe_io.listdir(os.path.join(target_dir, "runs")) if load_report(target_dir, name) is not None)
    legacy = os.path.join(target_dir, LEGACY_REPORTS_DIR)
    found.update(name for name in safe_io.listdir(legacy) if schema.is_run_id(name) and safe_io.is_dir_nofollow(os.path.join(legacy, name)))
    return sorted(found)
