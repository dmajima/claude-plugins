# サブコマンドの表と、bb.sh の段の後の python の処理
# - 形は REST_FORMS の表に全体一致（順序違い・重複・余分・省略は使い方の誤り = 終了コード 2）
# - session start（B01）・canary check（B03）・session end（B31）の python の段はここで処理する
# - ほかは担当のモジュールの main(argv, deps=None) に渡す（argv は REST の語の並びのまま）
# - 想定外の例外は終了コード 1 と短い封筒にする（traceback を出さない）
# Desktop 対応:
# - B03 は面を surface.decide で決め（state.surface と診断区間の印の surface）、canary-seen をその実行の run_id だけ数える。診断区間を始めるときは
#   attended と provisional_issued を判定の前に戻す
# 0.1.0 の面の絞り込み（bash の段の B01 が先に止め、ここはその後の段）:
# - B03 の判定が対応の外の面（surface.is_unsupported。フックの環境の入口の値が一覧に無い。Cowork とチャットを含む）なら、診断区間を始めずに
#   SURFACE_UNSUPPORTED（細目 entrypoint。終了コード 10・session end へ）で止め、state の surface に残す
# - その実行の B04〜B30 は、state の surface が対応の外の面なら SURFACE_UNSUPPORTED で止める（知らない面で診断を進めない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import platform
import re

from core import BBError, deps as deps_mod, envpolicy, fixedtext, jsonio, names, netspell, output, outputs, paths, reasons, registry, safe_io, schema, surface, window

# 命令の形の部品（M は B01 の --mode の値）
PARTS = {
    "R": schema.RUN_ID,
    "N": schema.NONCE,
    "H": schema.PLAN_HASH,
    "I": schema.INBOX_NAME,
    "P": schema.PACKET,
    "E": schema.ENV_ID,
    "S": schema.STEP,
    "M": r"(audit|retest|refresh|selftest)",
}

# REST の形（B01 からの順）。診断区間の中の許可形（window-allowlist.json の bb_forms）と同じ形
REST_FORMS = (
    ("B01", "session start --mode <M>"),
    ("B02", "canary fire --run <R> --nonce <N>"),
    ("B03", "canary check --run <R> --nonce <N>"),
    ("B04", "args validate --run <R> --inbox <I>"),
    ("B05", "preflight run --run <R>"),
    ("B06", "tree snapshot --run <R>"),
    ("B07", "scope show --run <R>"),
    ("B08", "consent template --run <R>"),
    ("B09", "consent check --run <R> --inbox <I>"),
    ("B10", "scope token --run <R> --env <E>"),
    ("B11", "ask make --run <R> --step <S>"),
    ("B12", "ask record --run <R> --step <S> --inbox <I>"),
    ("B13", "mode downgrade --run <R>"),
    ("B14", "plan make --run <R>"),
    ("B15", "inventory scan --run <R>"),
    ("B16", "work next --run <R>"),
    ("B17", "work retry --run <R> --packet <P>"),
    ("B18", "intel lockfiles --run <R>"),
    ("B19", "intel query --run <R>"),
    ("B20", "ledger ingest --run <R> --inbox <I>"),
    ("B21", "acceptance check --run <R>"),
    ("B22", "retest select --run <R>"),
    ("B23", "retest version --run <R>"),
    ("B24", "retest static --run <R>"),
    ("B25", "probe prepare --run <R>"),
    ("B26", "probe run --run <R> --plan-hash <H> --nonce <N>"),
    ("B27", "retest judge --run <R>"),
    ("B28", "report render --run <R>"),
    ("B29", "ledger nsm --run <R>"),
    ("B30", "tree verify --run <R>"),
    ("B31", "session end --run <R>"),
    ("B32", "window close --run <R>"),
    ("B33", "refresh scan --run <R>"),
    ("B33", "refresh fetch --run <R>"),
    ("B33", "refresh report --run <R>"),
    ("B34", "selftest"),
)
# bash だけで処理する形（python には来ない）
BASH_ONLY = ("B02", "B32", "B34")
# B01 は bb.sh が作った run_id を足して python を起動する（python の側だけの形）
PY_B01_FORM = "session start --mode <M> --run <R>"

USAGE_MESSAGE = "bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）"
INTERNAL_MESSAGE = "内部エラーです。送信はしていません"
MISSING_MESSAGE = "このサブコマンドを処理するモジュールがまだありません（内部エラー。送信はしていません）"
# 封筒の秘匿の検査を読み込めないとき（同梱の部品が無い・読み込みで失敗した）。検査なしで出してよいのはこの固定の文だけで、
# 命令は実行しない（検査を黙って外した封筒を出さない）
SANITIZER_MESSAGE = "内部エラーです（封筒の秘匿の検査を読み込めないため、命令を実行していません）。送信はしていません"
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
# 診断区間を始めた実行で診断区間が無くなったときに止める形（B31 は通す。B32 は bash の段だけ）
WINDOW_FORMS = tuple("B%02d" % number for number in range(4, 31))
# 対象を読む段（scope/consent.py の READ_STEP_IDS と同じ並び。試験で一致を確かめる）
READ_FORMS = tuple("B%02d" % number for number in list(range(15, 21)) + list(range(22, 31)))
WINDOW_LOST_MESSAGE = "診断区間が終わったため止めました（診断区間の印が無い・診断区間を終えた・期限切れ）。この実行は session end で終えてください"
# B03 の再実行（診断区間の許可形にも無い）
CANARY_TWICE_MESSAGE = "bb.sh の使い方の誤りです（canary check は 1 つの実行で 1 回だけ使います）"
# bb.sh を起動した Bash の道具の環境に、診断区間を始めない条件の変数があった（名前だけを入れる）
ENTRY_ENV_MESSAGE = "bb.sh を起動した Bash の道具の環境に %s があるため、診断区間を始めませんでした"
# フックの環境の PATH の印（envpolicy.HOOK_PATH_FLAG）が canary の記録にあり、B03 が診断区間を始めなかったとき（フックの命令は PATH で bash を
# 探さないが、bb.sh を起こすモデルの命令の bash は、ふつうはフックと同じ項目の PATH で探される）
HOOK_PATH_MESSAGE = ("フックの環境の PATH に、空か相対の項目（. を含む。綴りに . か .. の段がある項目も）・作業ディレクトリか CLAUDE_PROJECT_DIR の下の"
                     "項目・仮想環境の中の項目があるため、診断区間を始めませんでした（bb.sh を起こす命令の bash は PATH で探すので、そこに置かれた bash が"
                     "先に動き得ます）。PATH を直した端末から Claude Code を起動し直してください")
# B03 の前に手順が進んでいた実行（state.steps に session start のほかの段がある・read_steps か
# steps_started が空でない）
STEPS_BEFORE_MESSAGE = "canary check の前に手順が進んでいたため、診断区間を始めませんでした（診断区間を始めるには、新しい実行を session start から手順どおりに進めてください）"
# 診断区間を始めて封印を置いた実行の B31 の display の最後の 1 行（診断区間を終えた後も、そのセッションは封印のモード）
SEALED_SESSION_MESSAGE = "このセッションは診断の後のため、続きの作業は新しいセッションで行ってください"
# B31 で packet の結果の取り込みを確かめられなかったとき（想定外の失敗。B31 は止めない）
NOT_INGESTED_UNCHECKED = "packet の結果の取り込みを確かめられません。この実行の結果を「異常なし」と読まないでください"
# 診断区間の消失の封筒の影響の文。診断区間を始めたセッションに封印が残っていれば、そのセッションは封印のモードで、
# フックが読み取りなどの一部の道具（window.md の 8 章）と、その実行の session end のほかを止める。封印が無ければ
# （SessionEnd のフックが移した・利用者が外した）、診断区間の外の道具の呼び出しはフックが止めない
WINDOW_LOST_IMPACT_SEALED = "診断区間が終わった後の手順を実行していない（診断区間を始めたセッションは封印のモードで、読み取りなどの一部の道具と、この実行の session end のほかの呼び出しはフックが止める）"
WINDOW_LOST_IMPACT_UNSEALED = "診断区間が終わった後の手順を実行していない（診断区間を始めたセッションの封印も無いため、診断区間の外の道具の呼び出しはフックが止めない）"
# B01 の表示の、ほかのセッションの残った封印の 1 行（件数と外し方の案内だけ。session_id とパスと外す命令の場所は出さず、手順の文書を
# 示す。数え方は leftover_seals）。括弧の中の文は seal.sh の起動の知らせ（seal_leftover_notice）と同じ（試験で一致を確かめる）
LEFTOVER_SEALS_MESSAGE = (
    "ほかのセッションの封印が %d 件残っています（端末を閉じたなどで、セッションの終わりの処理が届かなかったときに残ります。"
    "封印を置いてからも会話の記録の最後の更新からも 8 時間を過ぎたものだけを数えています）。"
    "診断中か、診断の後に開いたままのセッションがほかに無ければ、Claude Code の外の端末（Windows は Git Bash の端末）で外せます"
    "（手順はプラグインの references/ops/incident.md の 4 章の先頭）"
)
# 残った封印に数えない、開いたままかもしれないセッションの目安（封印を置いてから・会話の記録を更新してからの秒数。診断区間の最長と同じ
# 8 時間。seal.sh の SEAL_RECENT_S と同じ値）
LEFTOVER_SEAL_RECENT_S = 28800
# seal.sh と同じ形で読む: ほかのセッションの封印の、続きのセッションの印の欄（SEAL_RE_CARRIED）・session_id の形のフォルダの名前
# （SEAL_RE_SID_NAME。fullmatch で使う）・封印を読む上限（SEAL_FILE_MAX。超える封印の carried_from は使わない）。どれも試験で seal.sh の値との
# 一致を確かめる
_CARRIED_FROM = re.compile(r'"carried_from":"([A-Za-z0-9._-]{1,128})"')
_SID_NAME = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_SEAL_READ_MAX = 65536
# CLAUDE_CONFIG_DIR の綴りの形（区切りを / にした後）。Windows はドライブ文字・コロン・区切りで始まる絶対パスだけを使う
_CONFIG_DRIVE = re.compile(r"^[A-Za-z]:/")
# ホームの下かを比べるときに大文字と小文字をそろえる表（Windows と macOS。ASCII の英字だけ）
_ASCII_LOWER = dict((code, code + 32) for code in range(ord("A"), ord("Z") + 1))

# ---- Desktop 対応の固定の文----
# 基点の下の work・pending・control・registry のリンク（bb.sh の BB_MSG_BASE_LINK と同じ文）
BASE_LINK_MESSAGE = "基点の下の work・pending・control・registry のどれかがリンク（シンボリックリンク・junction）かフォルダでないので止めました"
# B01 で bash の作業フォルダと python のホーム側の基点が食い違う（CLI の HOME と USERPROFILE の違い）
HOME_MISMATCH_MESSAGE = "bash が作った作業フォルダと python のホーム側の基点が食い違います（HOME と USERPROFILE を確かめてください）"
# B03 の不合格の表示（診断区間を始めない。HOOK_NOT_CONFIRMED）
COPIES_MESSAGE = names.PLUGIN_NAME + " が 2 つ有効です（Desktop から同期した写しと CLI で入れた写しなど）。片方を無効にしてください"
SURFACE_TABLE_MESSAGE = "面の表か許可名（references/safety の surface-profiles.json・window-allowlist.json）を読めないため、診断区間を始めませんでした"
TOOL_UNKNOWN_MESSAGE = "フックが見たシェルの道具の名前が許可名の表にないため、診断区間を始めませんでした"
# B03 の不合格の原因の例の 1 行（CLI の B03 にも出す）
NOT_CONFIRMED_CAUSE_MESSAGE = "診断区間を始めませんでした。原因の例: フックと bb.sh のホームが違う（HOME・USERPROFILE）・端末の bash と python・同じプラグインの 2 つの写し・フックの無効化（詳しくは references/ops/incident.md の 4 章）"
# surface.decide の不合格の理由 → state.hook.detail（entrypoint は対応の外の面で、B03 は
# SURFACE_UNSUPPORTED で止める）
SURFACE_DETAILS = {"profiles": "surface_table", "copies": "copies", "tool": "tool_unknown", "entrypoint": "surface_unsupported"}
DETAIL_MESSAGES = {"copies": COPIES_MESSAGE, "surface_table": SURFACE_TABLE_MESSAGE, "tool_unknown": TOOL_UNKNOWN_MESSAGE}

# ---- 0.1.0 の面の絞り込み（理由コード SURFACE_UNSUPPORTED の細目と表示の 1 行目）----
SURFACE_UNSUPPORTED = "SURFACE_UNSUPPORTED"
# surface.decide の対応の外の理由 → SURFACE_UNSUPPORTED の細目（bash の段の B01 の細目 remote・entrypoint と同じ名前）
UNSUPPORTED_DETAILS = {"entrypoint": "entrypoint"}
# 表示の 1 行目（entrypoint の %s は、形を確かめた入口の値〔[A-Za-z0-9._-] の 64 文字まで〕の「値」の、か、無いか形が違う）
UNSUPPORTED_MESSAGES = {
    "entrypoint": "フックの環境の入口の値（CLAUDE_CODE_ENTRYPOINT）が%sため止めました（この版で使える面は Claude Code の CLI と Claude Desktop の Code の面だけです）",
}
UNSUPPORTED_ENTRY_SHOWN = "「%s」の"
UNSUPPORTED_ENTRY_NONE = "無いか形が違う"
# B03 と B04〜B30 の停止の影響の文（B01 の一覧の影響の文〔作業フォルダを作っていない〕は、作業フォルダを作った後の段に合わない）
UNSUPPORTED_IMPACT = "診断を始めていない（診断区間を始めていない。この実行は session end で終える）"
UNSUPPORTED_RUN_MESSAGE = "この実行は、B03（canary check）で対応の外の面と判定されたため止めました"


class UsageError(BBError):
    def __init__(self, message=USAGE_MESSAGE):
        BBError.__init__(self, message, exit_code=2)


# ---- 形の照合 ----


def match_form(argv, form):
    """語ごとに照合し、部品の値の辞書を返す（合わなければ None）"""
    tokens = form.split(" ")
    if len(tokens) != len(argv):
        return None
    values = {}
    for token, arg in zip(tokens, argv):
        if not isinstance(arg, str):
            return None
        if token.startswith("<") and token.endswith(">"):
            part = token[1:-1]
            if not schema.matches(PARTS[part], arg):
                return None
            values[part] = arg
        elif token != arg:
            return None
    return values


def rest_regexes(form_id):
    """form_id の REST の完全な正規表現（bash の [[ =~ ]] と re.fullmatch で同じ意味。window-allowlist.json と照合する）"""
    result = []
    for fid, form in REST_FORMS:
        if fid != form_id:
            continue
        parts = []
        for token in form.split(" "):
            if token.startswith("<") and token.endswith(">"):
                parts.append("(" + PARTS[token[1:-1]] + ")")
            else:
                parts.append(token)
        result.append(" ".join(parts))
    return result


def classify(argv):
    """(form_id, 値) を返す。bash だけの形・B01 の REST の形（run の無いもの）・合わない形は UsageError"""
    values = match_form(argv, PY_B01_FORM)
    if values is not None:
        return "B01", values
    for form_id, form in REST_FORMS:
        values = match_form(argv, form)
        if values is None:
            continue
        if form_id in BASH_ONLY or form_id == "B01":
            raise UsageError("このサブコマンドは bb.sh の段で処理します（python には渡しません）")
        return form_id, values
    raise UsageError()


def _cmd_of(argv):
    words = [arg for arg in argv[:2] if isinstance(arg, str) and arg.isalpha() and arg.islower()]
    if words and words[0] == "selftest":
        return "selftest"
    return " ".join(words) if len(words) == 2 else "?"


# ---- 担当のモジュール（importlib を使わない。import 文で固定する）----


def module_main(form_id, argv):
    """form_id を担当するモジュールの main を返す（無ければ ImportError）"""
    if form_id == "B04":
        from scope import args as module
    elif form_id == "B05":
        from preflight import preflight as module
    elif form_id in ("B06", "B30"):
        from tree import tree_guard as module
    elif form_id in ("B07", "B10"):
        from scope import scope_guard as module
    elif form_id in ("B08", "B09"):
        from scope import consent as module
    elif form_id in ("B11", "B12"):
        from scope import ask as module
    elif form_id == "B13":
        from preflight import mode as module
    elif form_id == "B14":
        from scope import plan as module
    elif form_id == "B15":
        from inventory import inventory as module
    elif form_id in ("B16", "B17"):
        from inventory import work as module
    elif form_id == "B18":
        from intel import lockfile as module
    elif form_id == "B19":
        from intel import intel_net as module
    elif form_id in ("B20", "B22"):
        from ledger import ledger as module
    elif form_id == "B21":
        from ledger import acceptance as module
    elif form_id in ("B23", "B24", "B27"):
        from ledger import judge as module
    elif form_id == "B25":
        from probe import witness as module
    elif form_id == "B26":
        from probe import probe_net as module
    elif form_id == "B28":
        from report import report_render as module
    elif form_id == "B29":
        from ledger import nsm as module
    elif form_id == "B33" and argv[1] == "fetch":
        from refresh import refresh_net as module
    elif form_id == "B33":
        from refresh import refresh_scan as module
    else:
        raise ImportError("担当のモジュールがありません: " + form_id)
    main = getattr(module, "main", None)
    if not callable(main):
        raise ImportError("main がありません: " + form_id)
    return main


def _load_sanitizer():
    """封筒の秘匿の検査（report/mask.py の mask_text(text) -> text）。同梱の部品なので、読み込めない・関数が無いときは
    例外のまま上げる（呼び手の main は検査なしの封筒を出さず、SANITIZER_MESSAGE の封筒で止める）"""
    from report import mask

    function = getattr(mask, "mask_text", None)
    if not callable(function):
        raise ImportError("封筒の秘匿の検査の関数がありません")
    return function


def _fixed_only(text):
    """秘匿の検査を読み込めなかったときの封筒にだけ使う（中身は固定の文と形を確かめた語だけなので、そのまま出す）"""
    return text


# ---- 共通の確認 ----


class Interp(object):
    """起動した python の情報（B01 が venv.json を書くのに使う。試験では偽の値を渡す）"""

    def __init__(self, executable, prefix, base_prefix, base_executable, version, argv0):
        self.executable = executable
        self.prefix = prefix
        self.base_prefix = base_prefix
        self.base_executable = base_executable
        self.version = version
        self.argv0 = argv0

    @classmethod
    def current(cls):
        return cls(
            sys.executable,
            sys.prefix,
            sys.base_prefix,
            getattr(sys, "_base_executable", None),
            platform.python_version(),
            sys.argv[0] if sys.argv else "",
        )


def require_work(deps, run_id):
    """作業フォルダが python の求めたホーム側の基点にあるか（無ければ食い違いか終わった実行。終了コード 13）"""
    work = paths.work_dir(deps, run_id)
    if not safe_io.is_dir_nofollow(work):
        raise BBError("作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）: " + safe_io.to_slash(work), exit_code=13)
    return work


def entry_spelling(argv0):
    """ENTRY（bb.sh の絶対パスの綴り）。cli.py の綴りから求め、実体パスにはしない（ENTRY の照合は文字列の比較）"""
    absolute = os.path.abspath(argv0)
    entry = safe_io.to_slash(os.path.join(os.path.dirname(absolute), "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        raise BBError("プラグインの場所に使えない文字があり、診断区間の中の命令を組み立てられません", exit_code=13)
    if "/./" in entry or "/../" in entry or entry.startswith("~") or not entry.endswith("/entry/bb.sh"):
        raise BBError("プラグインの場所の綴りが想定と違います", exit_code=13)
    if not safe_io.is_file_nofollow(entry):
        raise BBError("bb.sh が見つかりません: " + entry, exit_code=13)
    return entry


def _first_time(deps):
    """最初の画面の 2 行（FT-SC1・SC2）を出すか。登録簿に対象が 1 件も無ければ初回とみなす"""
    return not registry.list_target_keys(deps)


def _venv_record(deps, run_id):
    try:
        record = safe_io.read_json(paths.venv_json_path(deps, run_id), base=paths.home_base(deps), max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("venv.json を読めません", exit_code=13)
    if schema.validate(record, schema.VENV) or record.get("run_id") != run_id:
        raise BBError("venv.json の形が違います", exit_code=13)
    return record


def _work_paths(deps, run_id):
    return {
        "root": safe_io.to_slash(paths.work_dir(deps, run_id)),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
    }


# ---- B01 session start（python の段）----


def _home_of(deps):
    """ホーム: ホーム側の基点の綴り（bb.sh・フックと同じ規則で決めた場所。Windows は USERPROFILE の下）から names.DATA_ROOT_RELATIVE の
    部分を外した綴り。リンクは解かない（seal.sh の SEAL_HOME と同じく、~/.claude などがリンクでも、その綴りのまま会話の記録を探す）"""
    home = os.path.abspath(deps.home_base)
    for _part in names.DATA_ROOT_RELATIVE:
        home = os.path.dirname(home)
    return home


def _slashed(path):
    """区切りを / にし（Windows だけ。ほかの OS の \\ は文字のまま）、続く / を 1 つにして、末尾の / を外した綴り（根の / は残す。
    リンクは解かない）"""
    value = path.replace("\\", "/") if os.name == "nt" else path
    while "//" in value:
        value = value.replace("//", "/")
    if len(value) > 1 and value.endswith("/"):
        value = value[:-1]
    return value


def _config_root(home, config):
    """CLAUDE_CONFIG_DIR の値 config（空でない）から、会話の記録の projects を置く場所の綴りを返す。確かめられない値なら None（その場所に
    触れず、接続も起こさない）。seal.sh の seal_config_root と同じ規則で（試験で件数を突き合わせる）、次のとおり:
    - ネットワークや装置の場所の綴り（netspell.path_network。区切り 2 つ・区切りと ? 2 つで始まる綴りと、Windows でない OS の /net）は使わない
    - Windows は、区切りを / にしてドライブ文字・コロン・区切りで始まる絶対パスだけを使う（区切り 1 つで始まる綴りは、Git Bash と
      Claude Code で指す場所が違い、Python の版でも絶対パスかの扱いが違う）。ほかの OS は / で始まる絶対パスだけを使う
    - ホーム（home。リンクを解かない綴り）の下の値だけを使う（区切りをそろえて比べ、Windows と macOS は ASCII の英字の大文字と小文字を
      区別しない）。ホームの外を指す値は使わない（対象の設定の環境変数で値を変えられても、ホームの外の場所に触れない）
    - ホームの後ろの部分に . か .. があれば使わない。ホームから下の各部分を lstat で 1 つずつ確かめ、リンク（シンボリックリンク・junction）が
      あれば使わない（綴りの途中のリンクをたどらない）。無い・フォルダでない部分に当たれば、その下は見ない（projects は無いので飛ばされる）"""
    if netspell.path_network(config):
        return None
    value = _slashed(config)
    if os.name == "nt":
        if not _CONFIG_DRIVE.match(value):
            return None
    elif not value.startswith("/"):
        return None
    base = _slashed(home)
    fold = os.name == "nt" or sys.platform == "darwin"
    left = value.translate(_ASCII_LOWER) if fold else value
    right = base.translate(_ASCII_LOWER) if fold else base
    stem = right.rstrip("/")
    if left == right:
        rest = []
    elif left.startswith(stem + "/"):
        rest = value[len(stem) + 1:].split("/")
    else:
        return None
    if any(part in ("", ".", "..") for part in rest):
        return None
    current = base.rstrip("/")
    for part in rest:
        current = current + "/" + part
        if safe_io.is_link_like(current):
            return None
        if not safe_io.is_dir_nofollow(current):
            break
    if not rest:
        return base
    return base.rstrip("/") + "".join("/" + part for part in rest)


def _projects_dirs(deps):
    """会話の記録を探す場所: <ホーム>/.claude/projects と、CLAUDE_CONFIG_DIR（Claude Code の設定のフォルダ。あれば会話の記録はその下に
    置かれる）の projects（_config_root が使えると決めた綴り）。CLAUDE_CONFIG_DIR があっても使えない（綴りの形・ネットワークや装置の場所・
    ホームの外・. と ..・途中のリンク）ときは None（その場所を見ず、接続も起こさない。会話の記録を確かめられないので、呼び手は数えない）"""
    home = _home_of(deps)
    folders = [os.path.join(home, ".claude", "projects")]
    config = envpolicy.get("CLAUDE_CONFIG_DIR", deps.env)
    if config is None or config == "":
        return folders
    root = _config_root(home, config) if isinstance(config, str) else None
    if root is None:
        return None
    folders.append(os.path.join(root, "projects"))
    return folders


def _log_folders(folders):
    """会話の記録のフォルダ（projects の下の、. で始まらない名前のリンクでないフォルダ）の並び。ホームの綴り（<ホーム>/.claude を含む）の
    リンクはそのまま通す（CLAUDE_CONFIG_DIR のホームから下は、_config_root がリンクでないことを確かめてある）が、projects と、その下の
    リンクはたどらない。確かめられない（projects がリンクかフォルダでないか読めない・その下に
    リンクがある）ときは None（どのセッションの会話の記録も確かめられないので、呼び手は数えない。seal.sh の seal_talk_roots と同じ規則）。
    無い projects は飛ばす"""
    found = []
    for folder in folders:
        try:
            if not safe_io.exists(folder):
                continue
            if not safe_io.is_dir_nofollow(folder):
                return None
            listed = sorted(os.listdir(folder))
            for name in listed:
                if name.startswith("."):
                    continue
                path = os.path.join(folder, name)
                if safe_io.is_link_like(path):
                    return None
                if safe_io.is_dir_nofollow(path):
                    found.append(path)
        except OSError:
            return None
    return found


def _talk_maybe_open(logs, sid, limit):
    """sid の会話の記録（logs の各フォルダの <sid>.jsonl）から見て、開いたままかもしれないか: どれかの更新時刻が limit より後か、記録が
    リンクか通常のファイルでないか読めない（確かめられない）なら True。中身は読まず、リンクをたどらない（lstat だけ）"""
    for folder in logs:
        path = os.path.join(folder, sid + ".jsonl")
        try:
            if not safe_io.exists(path):
                continue
            stamp = safe_io.mtime_nofollow(path)
        except OSError:
            return True
        if stamp is None or stamp > limit:
            return True
    return False


def leftover_seals(deps):
    """ほかのセッションの残った封印の数（seal.sh の起動の知らせと同じ数え方。B01 は自分の session_id を知らないので、すべてをほかの
    セッションとして数える）。control/<sid>/seal.json に何かが在る（フォルダ・壊れたものも）セッションのうち、開いたままかもしれない
    ものと確かめられないものを除いた数で、除くのは次のどれかに当たるもの（seal.sh の seal_leftover_scan と同じ規則。試験で突き合わせる）:
    (a) セッションのフォルダか封印がリンク（リンクの先へは行かない。確かめられないので数えない）
    (b) 診断区間の印（control/<sid>/window.json）が在る
    (c) ほかのセッションの封印（session_id の形の名前のリンクでないフォルダの、リンクでない通常のファイルで、中の session_id がそのセッション）の
        carried_from がそのセッション（/clear の前のセッション。続きのセッションの封印がある間は数えない。自分を指す carried_from は効かない）
    (d) 封印の更新時刻が LEFTOVER_SEAL_RECENT_S 秒の内
    (e) 会話の記録（_projects_dirs の */<sid>.jsonl）の更新時刻が LEFTOVER_SEAL_RECENT_S 秒の内（中身は読まない。フォルダの名前が
        session_id の形でなければ見ない）か、会話の記録を確かめられない（CLAUDE_CONFIG_DIR が使えない値〔_config_root。綴りの形・ホームの外・
        途中のリンク〕・projects がリンクかフォルダでないか読めない・その下か記録がリンク・記録が通常のファイルでない）。開いたままかもしれない
        ので数えない（数えない側に倒す）"""
    control = paths.control_dir(deps)
    sids = [name for name in safe_io.listdir(control) if not name.startswith(".")]
    sealed = [sid for sid in sids
              if safe_io.is_dir_nofollow(os.path.join(control, sid)) and os.path.lexists(os.path.join(control, sid, "seal.json"))]
    if not sealed:
        return 0
    limit = deps.now().timestamp() - LEFTOVER_SEAL_RECENT_S
    carried = set()
    for sid in sids:
        path = os.path.join(control, sid, "seal.json")
        if not _SID_NAME.fullmatch(sid) or not safe_io.is_dir_nofollow(os.path.join(control, sid)) or not safe_io.is_file_nofollow(path):
            continue
        try:
            text = safe_io.read_bytes(path, base=paths.home_base(deps), max_bytes=_SEAL_READ_MAX).decode("utf-8", "replace")
        except (safe_io.SafeIOError, OSError):
            continue
        found = _CARRIED_FROM.search(text)
        if found and found.group(1) != sid and '"session_id":"%s"' % sid in text:
            carried.add(found.group(1))
    folders = _projects_dirs(deps)
    logs = None if folders is None else _log_folders(folders)
    count = 0
    for sid in sealed:
        if sid in carried or os.path.lexists(os.path.join(control, sid, "window.json")):
            continue
        seal_path = os.path.join(control, sid, "seal.json")
        placed = safe_io.lstat_or_none(seal_path)
        if placed is None or safe_io.is_link_like(seal_path) or placed.st_mtime > limit:
            continue
        if _SID_NAME.fullmatch(sid) and (logs is None or _talk_maybe_open(logs, sid, limit)):
            continue
        count += 1
    return count


def session_start(deps, mode, run_id, interp):
    """B01（作業フォルダと venv は bash の段が作った。venv.json・state.json・pending を書く）"""
    work = require_work(deps, run_id)
    roots = paths.roots(deps)
    venv = paths.venv_dir(deps, run_id)
    if not safe_io.same_path(interp.prefix, venv):
        raise BBError(HOME_MISMATCH_MESSAGE, exit_code=13)
    if paths.base_dirs_problem(paths.home_base(deps)):
        # 基点の下の work・pending・control・registry のリンクは止める（bash の段が先に止める。その写し）
        raise BBError(BASE_LINK_MESSAGE, exit_code=13)
    if mode != "selftest" and safe_io.exists(paths.global_stop_path(deps)):
        raise BBError(
            "停止ファイルが残っているので開始しません。削除してから始めてください: " + safe_io.to_slash(paths.global_stop_path(deps)),
            exit_code=13,
        )
    cfg_path = os.path.join(venv, "pyvenv.cfg")
    try:
        cfg = safe_io.read_bytes(cfg_path, base=work, max_bytes=65536)
    except safe_io.SafeIOError:
        raise BBError("venv の pyvenv.cfg を読めません", exit_code=13)
    record = {
        "schema": "bb.venv/1",
        "run_id": run_id,
        "python": safe_io.to_slash(os.path.abspath(interp.executable)),
        "python_realpath": safe_io.to_slash(safe_io.realpath(interp.executable)),
        "pyvenv_cfg": safe_io.to_slash(cfg_path),
        "pyvenv_cfg_sha256": jsonio.sha256_hex(cfg),
        "base_executable": safe_io.to_slash(safe_io.realpath(interp.base_executable)) if interp.base_executable else None,
        "base_prefix": safe_io.to_slash(safe_io.realpath(interp.base_prefix)),
        "python_version": interp.version,
        "created_at": jsonio.iso_utc(deps.now()),
    }
    if schema.validate(record, schema.VENV):
        raise BBError("venv のパスに使えない文字があります（\" と \\ と制御文字を含むパスは扱いません）", exit_code=13)
    entry = entry_spelling(interp.argv0)
    safe_io.write_json(paths.venv_json_path(deps, run_id), record, roots)
    for folder in (paths.inbox_dir(deps, run_id), paths.workspace_dir(deps, run_id), paths.packets_dir(deps, run_id), paths.tmp_dir(deps, run_id)):
        safe_io.ensure_dir(folder, roots)
    state = window.new_state(run_id, mode)
    state["steps"].append({"cmd": "session start", "at": jsonio.iso_utc(deps.now())})
    window.save_state(deps, run_id, state)
    swept = window.sweep(deps)
    leftover = window.leftover_work(deps, run_id)
    # ほかのセッションの残った封印（自己試験の実行では数えない）。数えられないときは表示を足さずに続ける（開始の知らせで、止めない）
    seals = 0
    if mode != "selftest":
        try:
            seals = leftover_seals(deps)
        except Exception as exc:
            output.note("残った封印を数えられませんでした: " + exc.__class__.__name__)
    data = {
        "run_id": run_id,
        "mode": mode,
        "entry": entry,
        "work": safe_io.to_slash(work),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
        "swept": swept,
        "leftover_work": leftover,
        "leftover_seals": seals,
        "canary": None,
    }
    # 表示を先に作る（固定文が読めずに失敗したとき、pending を残さない）
    display = []
    if mode in ("audit", "retest") and _first_time(deps):
        display.extend([fixedtext.get("FT-SC1"), fixedtext.get("FT-SC2")])
    if leftover:
        display.append("前回までの実行で残った作業フォルダが %d 件あります（自動では消しません）: %s" % (leftover, safe_io.to_slash(paths.work_root(deps))))
    if seals:
        display.append(LEFTOVER_SEALS_MESSAGE % seals)
    next_steps = []
    if mode in ("audit", "retest"):
        nonce = window.issue_pending(deps, run_id, entry)
        data["canary"] = {"nonce": nonce}
        rest = "--run %s --nonce %s" % (run_id, nonce)
        next_steps = [output.bash_next(entry, "canary fire " + rest), output.bash_next(entry, "canary check " + rest)]
    elif mode == "refresh":
        next_steps = [output.bash_next(entry, "refresh scan --run " + run_id)]
    return output.envelope("session start", run_id, 0, display=display, next_=next_steps, data=data)


# ---- B03 canary check ----


def steps_before_canary(state):
    """B03 の前に手順が進んでいたか（state.steps に session start のほかの段がある、read_steps が
    空でない、または steps_started〔起動した B04〜B30。終了コードによらない〕が空でない）。形の違う欄は進んでいたとして扱う
    （止める側に倒す）"""
    steps = state.get("steps")
    if not isinstance(steps, list):
        return True
    if any(not isinstance(step, dict) or step.get("cmd") != "session start" for step in steps):
        return True
    for field in ("read_steps", "steps_started"):
        started = state.get(field, [])
        if not isinstance(started, list) or started:
            return True
    return False


def surface_tables():
    """(面の表, 許可名の表)。読めない・形が違う方は None（surface.decide が unknown にする）"""
    found = []
    for loader in (surface.load_profiles, surface.load_allowlist):
        try:
            found.append(loader())
        except BBError:
            found.append(None)
    return found[0], found[1]


def canary_check(deps, run_id, nonce, entry_flags=None):
    """B03。entry_flags は Bash の道具の環境の印（試験の注入口で、既定は envpolicy.entry_env_flags）"""
    require_work(deps, run_id)
    state = window.load_state(deps, run_id)
    # B03 は 1 つの実行で 1 回だけ（診断区間の中で再実行して state.hook を書き換え、診断区間の消失の検出を外す経路を塞ぐ）。
    # 状態を変えずに使い方の誤り（終了コード 2）で返す
    if state.get("hook") is not None:
        raise UsageError(CANARY_TWICE_MESSAGE)
    pending, _status = window.read_pending(deps, nonce)
    profiles, table = surface_tables()
    result = window.check_canary(deps, run_id, nonce, entry_flags)
    record = result["record"] or {}
    sid = result["session_id"] if result["confirmed"] else None
    # canary-seen はその実行の run_id のものだけ数える（2 つ以上なら同じプラグインの 2 つの写し）
    seen = len(window.canary_seen_roots(deps, sid, run_id)) if sid else 0
    decided = surface.decide(profiles, table, result["confirmed"], record.get("tool_name"), record.get("hook_entrypoint"), seen=seen)
    detail = result["detail"]
    if result["confirmed"] and decided["name"] == surface.UNKNOWN:
        detail = SURFACE_DETAILS.get(decided["reason"], "no_record")
    # B03 の前に手順が進んでいた実行は、canary の記録が合っても合格にしない（診断区間の無いまま進んだ段を含む実行を
    # 「フック確認済み」にしない）。canary の記録が合わないときは、その理由（detail）のまま
    progressed = steps_before_canary(state)
    if result["confirmed"] and decided["name"] != surface.UNKNOWN and progressed:
        detail = "steps_before"
    opened = None
    if result["confirmed"] and decided["name"] != surface.UNKNOWN and not progressed:
        # 診断区間を始めるときは、attended を判定の前（null）に戻し、provisional_issued を消す（診断区間の前に state.json に
        # 書かれた値を使わせない）。書けなければ診断区間を始めない（BBError のまま返る）
        state["attended"] = None
        state.pop("provisional_issued", None)
        window.save_state(deps, run_id, state)
        opened = _open_window(deps, run_id, state, result, pending, decided)
        if opened is None:
            detail = "unsafe_paths"
    if pending is not None:
        window.remove_pending(deps, nonce)
    now = jsonio.iso_utc(deps.now())
    if opened is not None:
        state["session_id"] = result["session_id"]
        state["hook"] = {"status": "confirmed", "detail": None, "at": now}
    else:
        state["hook"] = {"status": "not_confirmed", "detail": detail, "at": now}
    state["surface"] = decided
    state["steps"].append({"cmd": "canary check", "at": now})
    window.save_state(deps, run_id, state)
    data = {
        "hook": "confirmed" if opened is not None else "not_confirmed",
        "detail": None if opened is not None else detail,
        "session_id": result["session_id"] if opened is not None else None,
        "permission_mode": result["permission_mode"],
        "agent_context": result["agent_context"],
    }
    if surface.is_unsupported(decided):
        # 対応の外の面は、診断区間の無いまま診断を進めず、実行を止める（state の surface は B04〜B30 が見る）
        return unsupported_envelope("canary check", run_id, decided, data)
    reason_codes = [] if opened is not None else ["HOOK_NOT_CONFIRMED"]
    display = []
    if opened is None and result.get("entry_env_flags"):
        # あった変数の名前だけを並べる（値は出さない）
        display.append(ENTRY_ENV_MESSAGE % "・".join(envpolicy.entry_env_names(result["entry_env_flags"])))
    if opened is None and envpolicy.HOOK_PATH_FLAG in (result.get("hook_env_flags") or ""):
        display.append(HOOK_PATH_MESSAGE)
    if progressed:
        display.append(STEPS_BEFORE_MESSAGE)
    if opened is None and detail in DETAIL_MESSAGES:
        display.append(DETAIL_MESSAGES[detail])
    if opened is None:
        # 不合格の原因の例の 1 行と incident.md への案内
        display.append(NOT_CONFIRMED_CAUSE_MESSAGE)
    return output.envelope("canary check", run_id, 0, reasons=reason_codes, display=display, data=data)


def _open_window(deps, run_id, state, result, pending, decided):
    """診断区間の印・回答の記録の初期化・封印（今の B03 の順）。始められなければ None（始めた診断区間は終える）"""
    venv = _venv_record(deps, run_id)
    capability = {
        "deny_effective": True,
        "permission_mode": result["permission_mode"],
        "agent_context": result["agent_context"],
        "canary_at": result["record"]["observed_at"],
    }
    sid = result["session_id"]
    try:
        opened = window.create_window(
            deps,
            sid,
            run_id,
            state["mode"],
            venv,
            pending["entry"],
            _work_paths(deps, run_id),
            capability,
            surface=decided["name"],
        )
    except window.WindowUnsafe:
        return None
    # 診断区間を始めるときに、そのセッションの回答の記録（answers・answers-used）を消す（診断区間の前に置いた記録を、診断区間の中の
    # B12 に使わせない）。診断区間を始めた後に消す（診断区間の中ではモデルが制御面に書けない）。消せなければ診断区間を終えて、始めなかった扱い
    try:
        window.clear_answers(deps, sid)
    except (safe_io.SafeIOError, OSError):
        window.close_window(deps, sid)
        return None
    # 診断区間を始めたセッションに封印を置く（診断区間を終えても残る）。置けなければ診断区間も終えて、始めなかった扱いにする
    # （封印の無い診断区間を残さない。封印を先に置くと、診断区間を始められなかったときに静的・設定・依存まで止まるので後に置く）
    try:
        window.create_seal(deps, sid, run_id)
    except (window.WindowUnsafe, safe_io.SafeIOError):
        window.close_window(deps, sid)
        return None
    return opened


# ---- B31 session end（python の段。venv と作業フォルダの削除は bash の段）----


def sealed_by_run(deps, state):
    """その実行が診断区間を始めて封印を置き、封印がいまも残っているか（B03 の合格は封印を置けたときだけ）"""
    hook = state.get("hook") if isinstance(state, dict) and isinstance(state.get("hook"), dict) else {}
    sid = state.get("session_id") if isinstance(state, dict) else None
    return hook.get("status") == "confirmed" and schema.is_session_id(sid) and window.is_sealed(deps, sid)


def _not_ingested(deps, run_id, state):
    """取り込みの終わっていない packet の display の行と ID の並び（inventory/work.py の end_lines。
    B31 は止めないので、読み込みの失敗は確かめられない旨の行にする）"""
    try:
        from inventory import work as work_mod

        return work_mod.end_lines(deps, run_id, state)
    except Exception:
        return [NOT_INGESTED_UNCHECKED], []


# 成果物（報告書と承諾）の置き場所の表示と、対象のリポジトリで git の管理から除外されていないときの警告（B31。置き場所は変えない）
OUTPUT_IGNORE_LINE = "/%s/%s/" % names.OUTPUT_ROOT_RELATIVE[:2]
OUTPUT_IGNORE_NEXT = "対象の .gitignore に「%s」の行を足してください（本プラグインは .gitignore を変えません）" % OUTPUT_IGNORE_LINE
OUTPUT_NOT_EXCLUDED = (
    "警告: 対象のリポジトリの .gitignore が %s を除外していません。報告書（未修正の脆弱性の情報）と承諾の記録が、git の管理に入る"
    "おそれがあります。%s" % (OUTPUT_IGNORE_LINE.strip("/") + "/", OUTPUT_IGNORE_NEXT)
)
OUTPUT_TRACKED = (
    "警告: 対象のリポジトリの %s の下に、git に登録済みのファイルがあります。報告書（未修正の脆弱性の情報）と承諾の記録を"
    "コミットしないでください。登録を外し（git rm --cached）、%s" % (OUTPUT_IGNORE_LINE.strip("/") + "/", OUTPUT_IGNORE_NEXT)
)
OUTPUT_UNREACHABLE = (
    "警告: 報告書と承諾の保存先（%s）までの途中に、リンクかフォルダでない物があります。中を確かめられないので、対象のリポジトリを確かめて"
    "ください"
)
# 置き場所は対象の中なので、git のほかの経路（公開フォルダ・コンテナ・納品）でも外へ出得る
OUTPUT_IN_TARGET = "この保存先は対象のリポジトリの中です。フォルダごとの公開・納品・コンテナのビルドに含めないでください"
OUTPUT_FILES_MAX = 20000  # 除外を確かめるファイルの数の上限（超えたら、除外済みとは言わずに「確かめられない」にする）
# この実行の報告書が、保存先（承諾の記録がある所）と別の所にあるとき（対象の中に書けず、ホーム側に置いたとき）
OUTPUT_ELSEWHERE = "この実行の報告書は、上の保存先に書けなかったので、別の所にあります: %s"
OUTPUT_UNCHECKED = (
    "警告: 対象のリポジトリで、%s が git の管理から除外されているかを確かめられませんでした。除外されていなければ、%s"
    % (OUTPUT_IGNORE_LINE.strip("/") + "/", OUTPUT_IGNORE_NEXT)
)


def _output_files(folder, prefix):
    """folder の下のファイルの相対（prefix を頭に付けた / 区切り。リンクは追わない）。OUTPUT_FILES_MAX 件を超えたら None"""
    found, pending = [], [(folder, prefix)]
    while pending:
        if len(found) > OUTPUT_FILES_MAX:
            return None
        current, rel = pending.pop()
        for name in safe_io.listdir(current):
            path = os.path.join(current, name)
            if safe_io.is_dir_nofollow(path):
                pending.append((path, rel + name + "/"))
            else:
                found.append(rel + name)
    return found if len(found) <= OUTPUT_FILES_MAX else None


def _report_elsewhere(run_id, target_dir, record):
    """この実行の報告書が、決めた保存先と別の所にあるときの知らせ（無ければ空の並び）"""
    report = outputs.load_report(target_dir, run_id) if target_dir else None
    if report is None or safe_io.is_within(os.path.abspath(report["dir"]), os.path.abspath(os.path.join(record["base"], record["name"]))):
        return []
    return [OUTPUT_ELSEWHERE % report["dir"]]


def _output_part(deps, state, run_id, target_dir):
    """(表示の行, data の欄)。この対象の成果物をまだ書いていなければ空。B31 は止めないので、確かめの失敗は「確かめられない」にする。
    置き場所までの途中のリンクは、たどる前に見つける（outputs.recorded_folder）"""
    record, folder, plain = outputs.recorded_folder(deps, state["target_key"])
    if record is None:
        return [], {}
    elsewhere = _report_elsewhere(run_id, target_dir, record)
    if not plain:
        shown = safe_io.to_slash(os.path.join(record["base"], record["name"]))
        return [OUTPUT_UNREACHABLE % shown] + elsewhere, {"output_dir": shown, "output_kind": record["kind"], "output_excluded": None}
    if folder is None:
        return elsewhere, {}
    folder = safe_io.to_slash(folder)
    lines = ["報告書と承諾の保存先: " + folder] + elsewhere
    data = {"output_dir": folder, "output_kind": record["kind"], "output_excluded": None}
    if record["kind"] != outputs.KIND_REPO:
        label = outputs.FALLBACK_LABELS.get(record["reason"])
        return lines + ([label] if label else []), data
    lines.append(OUTPUT_IN_TARGET)
    try:
        from tree import git_ro

        anchor = record["base"]
        for _part in names.OUTPUT_ROOT_RELATIVE:
            anchor = os.path.dirname(anchor)
        prefix = names.OUTPUT_ROOT_SLASH + "/" + record["name"] + "/"
        files = _output_files(folder, prefix)
        detail = {"state": paths.UNKNOWN, "reason": "too_many"} if files is None else git_ro.output_exclusion(anchor, files, deps)
    except Exception:
        detail = {"state": paths.UNKNOWN, "reason": "error"}
    data["output_excluded"] = detail["state"]
    if detail["state"] == paths.NOT_EXCLUDED:
        lines.append(OUTPUT_TRACKED if detail.get("reason") == "tracked_files" else OUTPUT_NOT_EXCLUDED)
    elif detail["state"] != paths.EXCLUDED:
        lines.append(OUTPUT_UNCHECKED)
    return lines, data


def session_end(deps, run_id):
    require_work(deps, run_id)
    state = window.load_state(deps, run_id)
    closed = window.close_for_run(deps, run_id)
    display = []
    data = {"closed": closed, "data_root": state["data_root"], "target_dir": None}
    if state["target_key"]:
        entry = registry.load(deps, state["target_key"])
        if entry is not None:
            registry.touch(deps, state["target_key"])
            data["target_dir"] = entry["target_dir"]
            display.append("診断の記録の保存先: " + entry["target_dir"])
            if entry["asset_class"] == "customer":
                display.append(fixedtext.get("FT-L"))
        try:
            lines, part = _output_part(deps, state, run_id, data["target_dir"])
        except Exception:
            lines, part = [OUTPUT_UNCHECKED], {}
        display.extend(lines)
        data.update(part)
    # 発行したのに結果を台帳に取り込んでいない packet を出す（その範囲は「異常なし」ではない）
    pending_lines, pending_ids = _not_ingested(deps, run_id, state)
    display.extend(pending_lines)
    if pending_ids:
        data["not_ingested"] = pending_ids
    # 診断区間を始めなかった実行（HOOK_NOT_CONFIRMED）には封印が無いので出さない
    if sealed_by_run(deps, state):
        display.append(SEALED_SESSION_MESSAGE)
    state["steps"].append({"cmd": "session end", "at": jsonio.iso_utc(deps.now())})
    window.save_state(deps, run_id, state)
    return output.envelope("session end", run_id, 0, display=display, data=data)


# ---- 入口 ----


def _error_from(exc, cmd, run_id):
    display = [exc.message]
    if exc.stop is not None:
        display.extend(reasons.display_lines(exc.stop))
    try:
        env = output.envelope(cmd, run_id, exc.exit_code, stop=exc.stop, reasons=exc.reasons, display=display, data=exc.data)
    except BBError:
        env = output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    return env


def window_lost(state, extended, form_id):
    """診断区間を始めた実行（state.hook が confirmed）で、B04〜B30 の前に診断区間を延ばせなかった（印が無い・診断区間が終わった・期限切れ・壊れた）か"""
    hook = state.get("hook") if isinstance(state, dict) else None
    return isinstance(hook, dict) and hook.get("status") == "confirmed" and form_id in WINDOW_FORMS and extended is None


def _fallback_entry():
    entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _sealed_quietly(deps, state):
    """診断区間の消失の封筒の影響の文を選ぶための、診断区間を始めたセッションの封印の有無（確かめられなければ無いとして扱い、
    フックが止めない側の文を出す。止める働きを言い過ぎない）"""
    try:
        return bool(sealed_by_run(deps, state))
    except Exception:
        return False


def window_lost_envelope(cmd, run_id, sealed=False):
    """終了コード 10（HOOK_NOT_CONFIRMED）で止め、session end へ進ませる。影響の文は、診断区間を始めたセッションに
    封印が残っているか（sealed）で選ぶ（封印のモードでは診断区間の外の道具の呼び出しもフックが止める）"""
    impact = WINDOW_LOST_IMPACT_SEALED if sealed else WINDOW_LOST_IMPACT_UNSEALED
    stop = reasons.book().stop("HOOK_NOT_CONFIRMED", impact=impact)
    entry = _fallback_entry()
    next_steps = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    display = [WINDOW_LOST_MESSAGE] + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, display=display, next_=next_steps, data={"window": "lost"})


def unsupported_line(decided):
    """対応の外の面の表示の 1 行目（入口の値は形を確かめた値だけを出す）"""
    detail = UNSUPPORTED_DETAILS.get(decided.get("reason"), "entrypoint")
    value = surface.clean_entrypoint(decided.get("entrypoint"))
    return UNSUPPORTED_MESSAGES[detail] % (UNSUPPORTED_ENTRY_SHOWN % value if value else UNSUPPORTED_ENTRY_NONE)


def unsupported_envelope(cmd, run_id, decided, data, message=None):
    """対応の外の面の停止（B03 と、その実行の B04〜B30。終了コード 10・SURFACE_UNSUPPORTED・session end へ）。
    decided は surface.decide の結果（state の surface）"""
    stop = reasons.book().stop(SURFACE_UNSUPPORTED, impact=UNSUPPORTED_IMPACT, detail=UNSUPPORTED_DETAILS.get(decided.get("reason"), "entrypoint"))
    entry = _fallback_entry()
    next_steps = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    display = [message or unsupported_line(decided)] + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, reasons=[SURFACE_UNSUPPORTED], display=display, next_=next_steps, data=data)


def unsupported_run(state):
    """B03 が対応の外の面と判定した実行か（state の surface。B04〜B30 を止める）"""
    return isinstance(state, dict) and surface.is_unsupported(state.get("surface"))


def _record_started(deps, run_id, form_id):
    """起動する B04〜B30 の段の ID を state.steps_started に、対象を読む段なら state.read_steps にも足す
    （同じ ID は 1 回だけ。起動の順。1 回の書き込み）。読めない・書けなければ BBError（呼び手は段を起動しない）"""
    state = window.load_state(deps, run_id)
    changed = False
    for field, wanted in (("steps_started", form_id in WINDOW_FORMS), ("read_steps", form_id in READ_FORMS)):
        if not wanted:
            continue
        started = state.get(field)
        started = list(started) if isinstance(started, list) else []
        if form_id not in started:
            state[field] = started + [form_id]
            changed = True
    if changed:
        window.save_state(deps, run_id, state)


def _record_step(deps, run_id, cmd):
    try:
        window.record_step(deps, run_id, cmd)
    except Exception:
        output.note("steps を記録できませんでした")


def main(argv, deps=None, out=None, interp=None):
    """argv（REST の語の並び）を処理して終了コードを返す。封筒は out（既定は標準出力）に 1 行で出す"""
    argv = list(argv)
    cmd = _cmd_of(argv)
    run_id = None
    try:
        sanitizer = _load_sanitizer()
    except Exception as exc:
        # 秘匿の検査を読み込めなければ、命令を実行せずに終了コード 1 で止める（ImportError に限らず、読み込みのどの失敗でも
        # 封筒を出す。出すのは固定の文だけ）
        output.note("封筒の秘匿の検査を読み込めません: " + exc.__class__.__name__)
        return output.emit(output.error_envelope(cmd, run_id, 1, SANITIZER_MESSAGE), out, sanitizer=_fixed_only)
    output.configure(sanitizer=sanitizer)
    try:
        form_id, values = classify(argv)
        run_id = values.get("R")
        if deps is None:
            # 本番の注入口（ホーム側の基点は core/deps の既定。bash の作業フォルダとの食い違いは require_work と B01 の venv の照合が止める）
            deps = deps_mod.default_deps()
        if form_id == "B01":
            env = session_start(deps, values["M"], run_id, interp or Interp.current())
        elif form_id == "B03":
            env = canary_check(deps, run_id, values["N"])
        elif form_id == "B31":
            env = session_end(deps, run_id)
        else:
            require_work(deps, run_id)
            try:
                state = window.load_state(deps, run_id)
            except BBError:
                state = None
            # B03 の前（state.hook が None の間）の B04〜B30 は動いたままで、フック未確認の実行と同じ扱い。
            # 診断区間の無いまま進んだ段を含む実行は、その後の B03 が合格にしない（steps_before_canary）
            # B03 が対応の外の面と判定した実行の B04〜B30 は、段を起動せずに止める（B31 は通す）
            if form_id in WINDOW_FORMS and unsupported_run(state):
                return output.emit(unsupported_envelope(cmd, run_id, state["surface"], {"surface": "unsupported"}, UNSUPPORTED_RUN_MESSAGE), out)
            if state is not None:
                try:
                    extended = window.extend_for_run(deps, run_id, state.get("session_id"))
                except BBError:
                    extended = None
                if window_lost(state, extended, form_id):
                    return output.emit(window_lost_envelope(cmd, run_id, _sealed_quietly(deps, state)), out)
            if form_id in WINDOW_FORMS:
                # B04〜B30 は、起動した時点で（終了コードによらず）state.steps_started に記録する（B03 の
                # steps_before が見る）。対象を読む段は state.read_steps にも記録する（範囲を変える段の判定が、
                # 読んだことを見落とさないように）。記録できなければ段を起動しない
                _record_started(deps, run_id, form_id)
            try:
                handler = module_main(form_id, argv)
            except ImportError:
                return output.emit(output.error_envelope(cmd, run_id, 1, MISSING_MESSAGE), out)
            code = handler(argv, deps)
            code = 1 if isinstance(code, bool) or not isinstance(code, int) else code
            if code == 0:
                _record_step(deps, run_id, cmd)
            return code
        return output.emit(env, out)
    except BBError as exc:
        return output.emit(_error_from(exc, cmd, run_id), out)
    except Exception as exc:
        output.note("想定外の例外: " + exc.__class__.__name__)
        return output.emit(output.error_envelope(cmd, run_id, 1, INTERNAL_MESSAGE), out)
