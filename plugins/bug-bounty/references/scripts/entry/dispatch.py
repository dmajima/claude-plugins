# サブコマンドの表（08-impl-contracts の 3.2）と、bb.sh の段の後の python の処理
# - 形は 3.2 の表に全体一致（順序違い・重複・余分・省略は使い方の誤り = 終了コード 2）
# - session start（B01）・canary check（B03）・session end（B31）の python の段はここで処理する
# - ほかは担当のモジュールの main(argv, deps=None) に渡す（argv は REST の語の並びのまま）
# - 想定外の例外は終了コード 1 と短い封筒にする（traceback を出さない。2.1 の 11）
# Desktop 対応（12-desktop-cowork-design の 3.1.2・3.2.2 の 2・3.4.2・3.4.3 の 7・3.4.4 の 7・3.5。形は 13-desktop-contracts）:
# - python の側の基点は、起動した venv の場所（<基点>/work/<R>/.venv）から求める（launch_deps。環境変数と引数から渡さない）。
#   ホーム側の基点でなければ作業フォルダ W の基点として W の確かめ（core/paths.work_folder_problems）をもう一度行う
# - B01 の --base work は、pending に作業フォルダの基点の欄（base_kind・base_vm・uname・plugin_digest）を書く
# - B03 は面を surface.decide で決め（state.surface と窓の印の surface・topology・views）、canary-seen をその実行の run_id だけ
#   数える。分かれた形（pending の base_kind が work）では、canary の記録の読み直し・時計の幅・錨の要約と自分の基点の実体パス・
#   ダイジェスト・OS と綴り・フックの開く段の allow の行（allow.open）を照らし、確かめてから判定の記録の写しを空にする。
#   窓を開くときは attended と provisional_issued を判定の前に戻す（M5）
# - 分かれた形で窓を開いた実行の B04〜B30 は、判定の記録の写しで自分の命令の allow の行を探して使用済みとして残し、無ければ
#   HOOK_NOT_CONFIRMED で止める（N1・N8）
# 0.1.0 の面の絞り込み（LD-129 の (2)(3)。bash の段の B01 が先に止め、ここはその後の段）:
# - B01 の --base work は、面の表の cowork の enabled が偽なら SURFACE_UNSUPPORTED（細目 split）で止める（作業フォルダの確かめより前）
# - B03 の判定が対応の外の面（surface.is_unsupported。端末のシェルの入口の値が一覧に無い・仮想マシンのシェル）なら、窓を開かずに
#   SURFACE_UNSUPPORTED（細目 entrypoint・split。終了コード 10・session end へ）で止め、state の surface に残す
# - その実行の B04〜B30 は、state の surface が対応の外の面なら SURFACE_UNSUPPORTED で止める（知らない面で診断を進めない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import platform
from datetime import timedelta

from core import BBError, deps as deps_mod, envpolicy, fixedtext, hiddenchars, jsonio, output, paths, plugindigest, reasons, registry, safe_io, schema, surface, window

# 3.1 の部品（M は B01 の --mode の値）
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

# REST の形（3.2 の表のとおりの順）。窓の中の許可形（window-allowlist.json の bb_forms）と同じ形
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
# B01 の任意の --base work（12 の 3.4.2 の 1・5。Cowork で作業フォルダ W の基点を使う。窓の前の命令なので窓の許可形には無い）。
# bb.sh の形と、bb.sh が run_id を足した python の側の形
REST_B01_WORK_FORM = "session start --mode <M> --base work"
PY_B01_WORK_FORM = "session start --mode <M> --base work --run <R>"

USAGE_MESSAGE = "bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）"
INTERNAL_MESSAGE = "内部エラーです。送信はしていません"
MISSING_MESSAGE = "このサブコマンドを処理するモジュールがまだありません（内部エラー。送信はしていません）"
_ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
# 窓を開いた実行で窓が無くなったときに止める形（LD-56 の (1)。B31 は通す。B32 は bash の段だけ）
WINDOW_FORMS = tuple("B%02d" % number for number in range(4, 31))
# 対象を読む段（LD-85。scope/consent.py の READ_STEP_IDS と同じ並び。試験で一致を確かめる）
READ_FORMS = tuple("B%02d" % number for number in list(range(15, 21)) + list(range(22, 31)))
WINDOW_LOST_MESSAGE = "窓が閉じられたため止めました（窓の印が無い・閉じられた・期限切れ）。この実行は session end で終えてください"
# LD-87 の (5): B03 の再実行（窓の許可形にも無い）
CANARY_TWICE_MESSAGE = "bb.sh の使い方の誤りです（canary check は 1 つの実行で 1 回だけ使います）"
# LD-89 の (1): bb.sh を起動した Bash の道具の環境に、窓を開かない条件の変数があった（名前だけを入れる）
ENTRY_ENV_MESSAGE = "bb.sh を起動した Bash の道具の環境に %s があるため、窓を開きませんでした"
# LD-94 の (3)・LD-98 の (3): B03 の前に手順が進んでいた実行（state.steps に session start のほかの段がある・read_steps か
# steps_started が空でない）
STEPS_BEFORE_MESSAGE = "canary check の前に手順が進んでいたため、窓を開きませんでした（窓を開くには、新しい実行を session start から手順どおりに進めてください）"
# LD-87: 窓を開いて封印を置いた実行の B31 の display の最後の 1 行（窓を閉じた後も、そのセッションは封印のモード）
SEALED_SESSION_MESSAGE = "このセッションは診断の後のため、続きの作業は新しいセッションで行ってください"
# H-1 の (d): B31 で packet の結果の取り込みを確かめられなかったとき（想定外の失敗。B31 は止めない）
NOT_INGESTED_UNCHECKED = "packet の結果の取り込みを確かめられません。この実行の結果を「異常なし」と読まないでください"
# 窓の消失の封筒の影響の文（LD-94 の補い）。窓を開いたセッションに封印が残っていれば、そのセッションは封印のモードで、
# フックが読み取りなどの一部の道具（window.md の 8 章）と、その実行の session end のほかを止める。封印が無ければ
# （SessionEnd のフックが移した・利用者が外した）、窓の外の道具の呼び出しはフックが止めない
WINDOW_LOST_IMPACT_SEALED = "窓が閉じられた後の手順を実行していない（窓を開いたセッションは封印のモードで、読み取りなどの一部の道具と、この実行の session end のほかの呼び出しはフックが止める）"
WINDOW_LOST_IMPACT_UNSEALED = "窓が閉じられた後の手順を実行していない（窓を開いたセッションの封印も無いため、窓の外の道具の呼び出しはフックが止めない）"

# ---- Desktop 対応の固定の文（12-desktop-cowork-design の 3.1.5・3.4.2・3.4.4 の 7・3.4.5・3.6.2・N9）----
# 作業フォルダ W の確かめ（bb.sh の bash の段の BB_MSG_W・BB_MSG_W_PLUGIN と同じ文。試験で突き合わせる）
WORK_FOLDER_MESSAGE = "Cowork では、Git のリポジトリの外に空の診断用のフォルダを作って接続し、対象はその中に置いてください"
PLUGIN_WRITABLE_MESSAGE = "プラグインのフォルダが仮想マシンから書き換えられるため止めました"
# 基点の下の work・pending・control・registry のリンク（LD-128 の (5) の L-5。bb.sh の BB_MSG_BASE_LINK と同じ文）
BASE_LINK_MESSAGE = "基点の下の work・pending・control・registry のどれかがリンク（シンボリックリンク・junction）かフォルダでないので止めました"
# B01 で bash の作業フォルダと python の基点の種類が食い違う（CLI の HOME と USERPROFILE の違いは今の文のまま）
HOME_MISMATCH_MESSAGE = "bash が作った作業フォルダと python のホーム側の基点が食い違います（HOME と USERPROFILE を確かめてください）"
WORK_BASE_IS_HOME_MESSAGE = "--base work の作業フォルダの基点がホーム側の基点と同じです（Cowork では、作業フォルダ W を、ホームそのもの・ホームの祖先・~/.claude の下ではない所に作ってください。ホームの下のフォルダでかまいません）"
# B02 以降で、作業フォルダ W の基点の条件が外れた（W の直下・W/.claude・版管理の印・プラグインのフォルダが変わった）か、CLI の
# HOME と USERPROFILE が違う
WORK_BASE_LOST_MESSAGE = "作業フォルダの基点を確かめられないので止めました（Cowork では W の直下・W/.claude の中身・版管理の印・プラグインのフォルダを、CLI では HOME と USERPROFILE を確かめてください）"
# B03 の不合格の表示（窓を開かない。HOOK_NOT_CONFIRMED）
COPIES_MESSAGE = "bug-bounty が 2 つ有効です（Desktop から同期した写しと CLI で入れた写しなど）。片方を無効にしてください"
SURFACE_TABLE_MESSAGE = "面の表か許可名（references/safety の surface-profiles.json・window-allowlist.json）を読めないため、窓を開きませんでした"
TOOL_UNKNOWN_MESSAGE = "フックが見たシェルの道具の名前が許可名の表にないため、窓を開きませんでした"
SIDE_BASE_MESSAGE = "シェルの道具の側と基点の種類が合わないため、窓を開きませんでした（Cowork のシェルでは session start に --base work を付け、CLI と Code の面では付けません）"
# B03 の不合格の原因の例の 1 行（設計 3.8.1 の最後の項の並び。LD-120 の (3) とその補い 2 で、CLI の B03 にも出す）。
# LD-129 の (1)(3): 0.1.0 の面（CLI と Desktop の Code の面）に合わせ、Cowork の --base work と作業フォルダ（W）の置き場所を例から
# 外した（分かれた形は B01・B03 が SURFACE_UNSUPPORTED で止める。分かれた形の原因は SPLIT_DETAIL_MESSAGES・CANARY_FAIL_MESSAGES の行が出す）
SPLIT_CAUSE_MESSAGE = "窓を開きませんでした。原因の例: フックと bb.sh のホームが違う（HOME・USERPROFILE）・端末の bash と python・同じプラグインの 2 つの写し・フックの無効化（詳しくは references/ops/incident.md の 4 章）"
SPLIT_DETAIL_MESSAGES = {
    "anchor_mismatch": "フックの記録の作業フォルダの基点と、bb.sh の基点が違います",
    "clock_skew": "端末と仮想マシンの時計のずれが、面の表の時計の幅を超えています",
    "digest_mismatch": "フックが見たプラグインの中身と、仮想マシンのプラグインの中身が違います（版を合わせてください）",
    "shape_mismatch": "フックと bb.sh の OS と綴りの形が、面の表の想定と違います",
    "open_line": "フックが窓を開く段の記録（判定の記録の写しの allow の行）が見つかりません",
}
# canary.fail の決まった印（L4。印のほかの中身は出さない）
CANARY_FAIL_MESSAGES = {
    "w_location": "フックが作業フォルダ（W）の置き場所か W/.claude の中身を受け付けませんでした（W はローカルの固定のドライブの、同期のフォルダの外で、ホームそのもの・ホームの祖先・~/.claude の下ではない所に置き〔ホームの下のフォルダでかまいません〕、W/.claude には .local だけを置いてください）",
    "entry_shape": "フックが bb.sh の綴り（ENTRY）の形を受け付けませんでした（仮想マシンから見えるプラグインの置き場の型が未観測か、版のフォルダ名が違います）",
    "anchor_write": "フックが端末の記録（錨）を書けませんでした（同じセッションで別の canary が先に記録したか、端末のホーム側の基点に書けません）",
    "digest": "フックが見たプラグインの中身と、仮想マシンのプラグインの中身が違います（版を合わせてください）",
    "os_shape": "フックと bb.sh の OS と綴りの形が、面の表の想定と違います",
}
VERSION_MESSAGE = "フックの側の Claude Code の版（%s）は、面の表で観測した版（%s）と違います（止めていません。観測の記録を確かめてください）"
# B04〜B30 で判定の記録の写しに自分の命令の allow の行が無い（12 の 3.4.4 の 7）
HOOK_LINE_MESSAGE = "フックの判定の記録が見つからないため止めました"
HOOK_LINE_IMPACT = "フックが通した記録を確かめられない命令を実行していない（窓を開いたセッションは封印のモードのまま。続きの作業は新しいセッションで行う）"
# surface.decide の不合格の理由 → state.hook.detail（13-desktop-contracts の 4.11。split_check は照合ごとの detail。entrypoint・
# disabled は対応の外の面で、B03 は SURFACE_UNSUPPORTED で止める。LD-129 の (2)(3)）
SURFACE_DETAILS = {"profiles": "surface_table", "copies": "copies", "tool": "tool_unknown", "side_base": "side_base",
                   "entrypoint": "surface_unsupported", "disabled": "surface_unsupported"}
DETAIL_MESSAGES = {"copies": COPIES_MESSAGE, "surface_table": SURFACE_TABLE_MESSAGE, "tool_unknown": TOOL_UNKNOWN_MESSAGE, "side_base": SIDE_BASE_MESSAGE}
# フックの開く段の allow の行の符号（13-desktop-contracts の 4.9。O2 が書く）と、窓の中の bb.sh の命令の符号の頭
OPEN_LINE_CODE = "allow.open"
FORM_LINE_PREFIX = "allow.form."

# ---- 0.1.0 の面の絞り込み（LD-129 の (2)(3)。理由コード SURFACE_UNSUPPORTED の細目と表示の 1 行目）----
SURFACE_UNSUPPORTED = "SURFACE_UNSUPPORTED"
# surface.decide の対応の外の理由 → SURFACE_UNSUPPORTED の細目（bash の段の B01 の細目 remote・entrypoint・split と同じ名前）
UNSUPPORTED_DETAILS = {"entrypoint": "entrypoint", "disabled": "split"}
# 表示の 1 行目（entrypoint の %s は、形を確かめた入口の値〔[A-Za-z0-9._-] の 64 文字まで〕の「値」の、か、無いか形が違う）
UNSUPPORTED_MESSAGES = {
    "entrypoint": "フックの環境の入口の値（CLAUDE_CODE_ENTRYPOINT）が%sため止めました（この版で使える面は Claude Code の CLI と Claude Desktop の Code の面だけです）",
    "split": "Cowork の分かれた形（--base work・仮想マシンのシェル）は、この版では使えないため止めました",
}
UNSUPPORTED_ENTRY_SHOWN = "「%s」の"
UNSUPPORTED_ENTRY_NONE = "無いか形が違う"
# B03 と B04〜B30 の停止の影響の文（B01 の一覧の影響の文〔作業フォルダを作っていない〕は、作業フォルダを作った後の段に合わない）
UNSUPPORTED_IMPACT = "診断を始めていない（窓を開いていない。この実行は session end で終える）"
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
    """(form_id, 値) を返す。bash だけの形・B01 の REST の形（run の無いもの）・合わない形は UsageError。
    B01 の --base work の形は、値に BASE（work）を足して返す"""
    values = match_form(argv, PY_B01_FORM)
    if values is not None:
        return "B01", values
    values = match_form(argv, PY_B01_WORK_FORM)
    if values is not None:
        values["BASE"] = "work"
        return "B01", values
    if match_form(argv, REST_B01_WORK_FORM) is not None:
        raise UsageError("このサブコマンドは bb.sh の段で処理します（python には渡しません）")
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
    """封筒の秘匿の検査（report/mask.py の mask_text(text) -> text）。まだ無ければ None"""
    try:
        from report import mask
    except ImportError:
        return None
    function = getattr(mask, "mask_text", None)
    return function if callable(function) else None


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
    """ENTRY（bb.sh の絶対パスの綴り）。cli.py の綴りから求め、実体パスにはしない（3.1 の 3 は文字列の比較）"""
    absolute = os.path.abspath(argv0)
    entry = safe_io.to_slash(os.path.join(os.path.dirname(absolute), "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        raise BBError("プラグインの場所に使えない文字があり、窓の中の命令を組み立てられません", exit_code=13)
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


# ---- python の側の基点（12 の 3.4.2 の 6）----


def launch_deps(prefix=None, home=None):
    """本番の注入口を作る。python の側の基点を、起動した venv の場所（sys.prefix。<基点>/work/<R>/.venv）から求め、環境変数と
    引数からは渡さない。(deps, 基点の種類)。種類は home（Path.home() の基点と同じ）・work（ほかの基点。W の確かめは呼び手）・
    None（venv の場所が基点の形でない。今の既定の基点を使い、作業フォルダの照合が食い違いを止める）"""
    prefix = sys.prefix if prefix is None else prefix
    home = deps_mod.default_home_base() if home is None else home
    base = paths.base_from_prefix(prefix)
    if base is None:
        return deps_mod.default_deps(), None
    if safe_io.same_path(base, home):
        return deps_mod.default_deps(), "home"
    return deps_mod.default_deps(home_base=base), "work"


def work_folder_error(problems, message=None):
    """W の確かめに外れたときの終了コード 13（表示は最初の問題の鍵で選ぶ固定の文〔bb.sh の bb_use_work_folder と同じ〕。
    data.work_folder に問題の鍵）"""
    if message is None:
        first = problems[0] if problems else None
        message = {paths.W_PLUGIN_WRITABLE: PLUGIN_WRITABLE_MESSAGE, paths.W_BASE_LINK: BASE_LINK_MESSAGE}.get(first, WORK_FOLDER_MESSAGE)
    return BBError(message, exit_code=13, data={"work_folder": list(problems)})


def check_work_base(deps, message=None):
    """作業フォルダ W の基点の確かめ（12 の 3.4.2 の 2 を python の側でもう一度）。外れたら work_folder_error"""
    work_folder = paths.work_folder_of_base(deps.home_base)
    problems = paths.work_folder_problems(work_folder, paths.plugin_root(), deps_mod.default_home_base()) if work_folder else [paths.W_NOT_ABSOLUTE]
    if problems:
        raise work_folder_error(problems, message)


def _check_launch(form_id, values, launched, deps):
    """本番の起動で、bash の作業フォルダの基点の種類と python の求めた基点の種類が合うか（B01 は --base の有無とも）"""
    if form_id == "B01":
        wanted = values.get("BASE", "home")
        if wanted == "work" and launched == "home":
            raise BBError(WORK_BASE_IS_HOME_MESSAGE, exit_code=13)
        if wanted != "work" and launched == "work":
            raise BBError(HOME_MISMATCH_MESSAGE, exit_code=13)
        return
    if launched == "work":
        check_work_base(deps, WORK_BASE_LOST_MESSAGE)


def _uname():
    """bb.sh の側の OS の名前（uname -s と同じ値。pending の uname。形に合わなければ unknown）"""
    name = os.uname().sysname if hasattr(os, "uname") else platform.system()
    return name if schema.matches(schema.UNAME, name) else "unknown"


def _work_pending_fields(deps):
    """--base work の B01 が pending に書く欄（13-desktop-contracts の 4.2）。基点の実体パス・uname・プラグインのダイジェスト"""
    return {
        "base_vm": safe_io.to_slash(paths.home_base(deps)),
        "uname": _uname(),
        "plugin_digest": plugindigest.plugin_digest(paths.plugin_root()),
    }


# ---- B01 session start（python の段）----


def split_disabled_error():
    """LD-129 の (3): 分かれた形を使わない面の表（cowork の enabled が偽か、表を読めない）での B01 の --base work の停止
    （終了コード 10。bash の段の B01 が先に止める。その写し）"""
    stop = reasons.book().stop(SURFACE_UNSUPPORTED, detail=UNSUPPORTED_DETAILS["disabled"])
    return BBError(UNSUPPORTED_MESSAGES["split"], exit_code=10, reasons=[SURFACE_UNSUPPORTED], stop=stop)


def split_enabled():
    """面の表の cowork の enabled が真か（読めない・形が違えば偽。止める向き）"""
    profiles, _table = surface_tables()
    return profiles is not None and profiles.split_enabled()


def session_start(deps, mode, run_id, interp, base_kind="home"):
    """B01。base_kind が work（--base work）なら、面の表の cowork の enabled が真のときだけ（LD-129 の (3)）、作業フォルダ W の基点の
    確かめを行い、pending に基点の欄を書く"""
    work = require_work(deps, run_id)
    roots = paths.roots(deps)
    venv = paths.venv_dir(deps, run_id)
    if not safe_io.same_path(interp.prefix, venv):
        raise BBError(HOME_MISMATCH_MESSAGE, exit_code=13)
    if base_kind == "work":
        if not split_enabled():
            raise split_disabled_error()
        check_work_base(deps)
    elif paths.base_dirs_problem(paths.home_base(deps)):
        # L-5: ホーム側の基点でも、基点の下の work・pending・control・registry のリンクは止める（bash の段が先に止める。その写し）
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
    data = {
        "run_id": run_id,
        "mode": mode,
        "entry": entry,
        "work": safe_io.to_slash(work),
        "inbox": safe_io.to_slash(paths.inbox_dir(deps, run_id)),
        "workspace": safe_io.to_slash(paths.workspace_dir(deps, run_id)),
        "swept": swept,
        "leftover_work": leftover,
        "canary": None,
    }
    if base_kind == "work":
        # L-3: プラグインのルートのマウントの読み取り専用の印は、観測の前の条件にせず記録だけに残す（確かめられなければ null）
        data["plugin_mount_read_only"] = paths.plugin_mount_read_only(paths.plugin_root())
    # 表示を先に作る（固定文が読めずに失敗したとき、pending を残さない）
    display = []
    if mode in ("audit", "retest") and _first_time(deps):
        display.extend([fixedtext.get("FT-SC1"), fixedtext.get("FT-SC2")])
    if leftover:
        display.append("前回までの実行で残った作業フォルダが %d 件あります（自動では消しません）: %s" % (leftover, safe_io.to_slash(paths.work_root(deps))))
    next_steps = []
    if mode in ("audit", "retest"):
        nonce = window.issue_pending(deps, run_id, entry, work=_work_pending_fields(deps) if base_kind == "work" else None)
        data["canary"] = {"nonce": nonce}
        rest = "--run %s --nonce %s" % (run_id, nonce)
        next_steps = [output.bash_next(entry, "canary fire " + rest), output.bash_next(entry, "canary check " + rest)]
    elif mode == "refresh":
        next_steps = [output.bash_next(entry, "refresh scan --run " + run_id)]
    return output.envelope("session start", run_id, 0, display=display, next_=next_steps, data=data)


# ---- B03 canary check ----


def steps_before_canary(state):
    """LD-94 の (3)・LD-98 の (3): B03 の前に手順が進んでいたか（state.steps に session start のほかの段がある、read_steps が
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
    """(面の表, 許可名の表)。読めない・形が違う方は None（surface.decide が unknown にする。13-desktop-contracts の 3 章の 1 行目）"""
    found = []
    for loader in (surface.load_profiles, surface.load_allowlist):
        try:
            found.append(loader())
        except BBError:
            found.append(None)
    return found[0], found[1]


def split_config(profiles):
    """分かれた形の時計の幅（INV-S4）・読み直しの時間（INV-S5。面の表の cowork）と間隔（surface の定数）"""
    return {
        "skew_s": int(profiles.value("cowork", "skew_tolerance_s")),
        "retry_ms": int(profiles.value("cowork", "read_retry_ms")),
        "interval_ms": surface.READ_RETRY_INTERVAL_MS,
    }


def _own_command(interp, rest):
    """bb.sh が自分の ENTRY と引数から作り直した命令の文字列（bash "<ENTRY>" <REST>）と、その SHA-256（UTF-8）"""
    entry = entry_spelling((interp or Interp.current()).argv0)
    command = 'bash "%s" %s' % (entry, rest)
    return jsonio.sha256_hex(command)


def _spelled(view):
    try:
        return surface.normalize_root(view)
    except ValueError:
        return None


def split_checks(deps, run_id, nonce, pending, record, profiles, sid, config, interp=None):
    """仮想マシンのシェルの canary の記録（分かれた形）の B03 の照合（12 の 3.1.2・3.4.3 の 7・3.4.4 の 7。13-desktop-contracts の
    3 章の split_ok）。(合格か, detail)。detail は anchor_mismatch・clock_skew・digest_mismatch・shape_mismatch・open_line"""
    if schema.validate(record, schema.CANARY_SPLIT) or schema.validate(pending, schema.PENDING_WORK):
        return False, "shape_mismatch"
    own = safe_io.to_slash(paths.home_base(deps))
    anchor = record["anchor"]
    # 錨の要約の基点（I1・INV-S1）と pending の基点が、自分の基点の実体パスと同じ（錨の run_id は canary.json の run_id）
    if anchor["base_vm"] != own or pending["base_vm"] != own:
        return False, "anchor_mismatch"
    skew = timedelta(seconds=config["skew_s"])
    issued = jsonio.parse_iso_utc(pending["issued_at"])
    created = jsonio.parse_iso_utc(anchor["created_at"])
    if created < issued - skew or created > deps.now() + skew:
        return False, "clock_skew"
    if record["plugin_digest"] != pending["plugin_digest"]:
        return False, "digest_mismatch"
    # OS と綴りが面の表の topology どおり（split なら、bb.sh の OS が vm_os で、フックの OS と違い、基点の 2 つの綴りが違う）
    own_os = surface.os_family(pending["uname"])
    host_view = _spelled(record["base_host"])
    if own_os != profiles.value("cowork", "vm_os") or host_view is None:
        return False, "shape_mismatch"
    alike = record["hook_os"] == own_os or host_view == _spelled(own)
    same = record["hook_os"] == own_os and host_view == _spelled(own)
    topology = profiles.value("cowork", "topology")
    if (topology == "split" and alike) or (topology != "split" and not same):
        return False, "shape_mismatch"
    # フックが開く段の最後に書いた B03 の allow の行（I-1・N1。分かれた形の B03 だけ）を、判定の記録の写しの中から読み直しの待ちつきで
    try:
        sha = _own_command(interp, "canary check --run %s --nonce %s" % (run_id, nonce))
    except BBError:
        return False, "open_line"
    ttl = timedelta(seconds=surface.HOOK_LINE_TTL_S)

    def attempt():
        now = deps.now()
        lines = window.read_hook_copy(deps, sid, surface.HOOK_COPY_MAX_BYTES)
        return window.find_hook_line(lines, OPEN_LINE_CODE, sha, max(issued - skew, now - ttl - skew), now + skew)

    try:
        line = window.read_retry(deps, attempt, config["retry_ms"], config["interval_ms"])
    except window.HookCopyTooLarge:
        return False, "open_line"
    if line is None:
        return False, "open_line"
    return True, None


def _views(deps, record):
    """bb.sh の窓の印の views（分かれた形の基点の 2 つの綴り。host は canary.json の base_host を、制御文字と隠し文字の表で確かめて
    から写す。合わなければ null。12 の 3.4.2 の 7・L4）"""
    host = record.get("base_host")
    if not isinstance(host, str) or not host or len(host) > 4096 or hiddenchars.has_hidden(host) or any(ord(ch) < 0x20 for ch in host):
        host = None
    return {"vm": safe_io.to_slash(paths.home_base(deps)), "host": host}


def _version_line(profiles, record):
    """N9: フックの側の Claude Code の版が、面の表の cowork の observed の版と違えば表示の 1 行（形の合わない版は出さない。I-4）"""
    version = surface.clean_version(record.get("client_version"))
    observed = sorted(profiles.observed_versions("cowork")) if profiles is not None else []
    if version is None or not observed or version in observed:
        return None
    return VERSION_MESSAGE % (version, "・".join(observed))


def canary_check(deps, run_id, nonce, entry_flags=None, interp=None):
    """B03。entry_flags は Bash の道具の環境の印（LD-89 の (1)。試験の注入口で、既定は envpolicy.entry_env_flags）。
    interp は分かれた形の命令の作り直しに使う bb.sh の綴り（cli.py の起動の綴り。既定は今の python）"""
    require_work(deps, run_id)
    state = window.load_state(deps, run_id)
    # LD-87 の (5): B03 は 1 つの実行で 1 回だけ（窓の中で再実行して state.hook を書き換え、窓の消失の検出を外す経路を塞ぐ）。
    # 状態を変えずに使い方の誤り（終了コード 2）で返す
    if state.get("hook") is not None:
        raise UsageError(CANARY_TWICE_MESSAGE)
    pending, _status = window.read_pending(deps, nonce)
    base_kind = window.pending_base_kind(pending)
    profiles, table = surface_tables()
    config = split_config(profiles) if base_kind == "work" and profiles is not None else None
    result = window.check_canary(deps, run_id, nonce, entry_flags, split=config)
    record = result["record"] or {}
    sid = result["session_id"] if result["confirmed"] else None
    # I-b: canary-seen はその実行の run_id のものだけ数える（2 つ以上なら同じプラグインの 2 つの写し）
    seen = len(window.canary_seen_roots(deps, sid, run_id)) if sid else 0
    tool_name = record.get("tool_name")
    side = "host" if tool_name is None else (table.side_of(tool_name) if table is not None else None)
    split_ok, split_detail = None, None
    # LD-129 の (3): 分かれた形を使わない表では照合を行わない（decide が disabled で止める）
    if result["confirmed"] and side == "vm" and base_kind == "work" and config is not None and seen < 2 and profiles.split_enabled():
        split_ok, split_detail = split_checks(deps, run_id, nonce, pending, record, profiles, sid, config, interp)
    decided = surface.decide(profiles, table, result["confirmed"], tool_name, record.get("hook_entrypoint"), base_kind, split_ok=split_ok, seen=seen)
    decided["client_version"] = surface.clean_version(record.get("client_version"))
    split = base_kind == "work"
    detail = result["detail"]
    if result["confirmed"] and decided["name"] == surface.UNKNOWN:
        detail = split_detail if decided["reason"] == "split_check" and split_detail else SURFACE_DETAILS.get(decided["reason"], "no_record")
    # LD-94 の (3): B03 の前に手順が進んでいた実行は、canary の記録が合っても合格にしない（窓の無いまま進んだ段を含む実行を
    # 「フック確認済み」にしない）。canary の記録が合わないときは、その理由（detail）のまま
    progressed = steps_before_canary(state)
    if result["confirmed"] and decided["name"] != surface.UNKNOWN and progressed:
        detail = "steps_before"
    opened = None
    if result["confirmed"] and decided["name"] != surface.UNKNOWN and not progressed:
        # M5（12 の 3.2.2 の 2）: 窓を開くときは、attended を判定の前（null）に戻し、provisional_issued を消す（窓の前に state.json に
        # 書かれた値を使わせない）。書けなければ窓を開かない（BBError のまま返る）
        state["attended"] = None
        state.pop("provisional_issued", None)
        window.save_state(deps, run_id, state)
        ready = True
        if split:
            # 12 の 3.4.4 の 7: allow の行を確かめた後に判定の記録の写しを空にする（窓の前に書かれた行を使わせない）
            try:
                window.clear_hook_copy(deps, sid)
            except (safe_io.SafeIOError, OSError):
                ready = False
                detail = "unsafe_paths"
        if ready:
            opened = _open_window(deps, run_id, state, result, pending, decided, record if split else None)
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
    marks = window.canary_fail_marks(deps, run_id) if split and opened is None else []
    if marks:
        state["hook"]["mark"] = marks[0]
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
        # LD-129 の (2)(3): 対応の外の面は、窓の無いまま診断を進めず、実行を止める（state の surface は B04〜B30 が見る）
        return unsupported_envelope("canary check", run_id, decided, data)
    reason_codes = [] if opened is not None else ["HOOK_NOT_CONFIRMED"]
    display = []
    if opened is None and result.get("entry_env_flags"):
        # LD-89 の (1): あった変数の名前だけを並べる（値は出さない）
        display.append(ENTRY_ENV_MESSAGE % "・".join(envpolicy.entry_env_names(result["entry_env_flags"])))
    if progressed:
        display.append(STEPS_BEFORE_MESSAGE)
    if opened is None and detail in DETAIL_MESSAGES:
        display.append(DETAIL_MESSAGES[detail])
    if split:
        if opened is None and detail in SPLIT_DETAIL_MESSAGES:
            display.append(SPLIT_DETAIL_MESSAGES[detail])
        display.extend(CANARY_FAIL_MESSAGES[mark] for mark in marks)
        if result["confirmed"]:
            line = _version_line(profiles, record)
            if line:
                display.append(line)
    if opened is None:
        # LD-120 の (3) とその補い 2: 不合格の原因の例の 1 行と incident.md への案内は、CLI の B03 にも出す
        display.append(SPLIT_CAUSE_MESSAGE)
    return output.envelope("canary check", run_id, 0, reasons=reason_codes, display=display, data=data)


def _open_window(deps, run_id, state, result, pending, decided, split_record):
    """窓の印・回答の記録の初期化・封印（今の B03 の順）。開けなければ None（開いた物は閉じる）。split_record は分かれた形の
    canary の記録（窓の印の views を作る。CLI は None）"""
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
            topology=decided["topology"],
            views=_views(deps, split_record) if split_record is not None else None,
        )
    except window.WindowUnsafe:
        return None
    # LD-95 の (4): 窓を開くときに、そのセッションの回答の記録（answers・answers-used）を消す（窓の前に置いた記録を、窓の中の
    # B12 に使わせない）。窓を開いた後に消す（窓の中ではモデルが制御面に書けない）。消せなければ窓を閉じて、開かなかった扱い
    try:
        window.clear_answers(deps, sid)
    except (safe_io.SafeIOError, OSError):
        window.close_window(deps, sid)
        return None
    # LD-87 の (1): 窓を開いたセッションに封印を置く（窓を閉じても残る）。置けなければ窓も閉じて、開かなかった扱いにする
    # （封印の無い窓を残さない。封印を先に置くと、窓を開けなかったときに静的・設定・依存まで止まるので後に置く）
    try:
        window.create_seal(deps, sid, run_id)
    except (window.WindowUnsafe, safe_io.SafeIOError):
        window.close_window(deps, sid)
        return None
    return opened


# ---- B31 session end（python の段。venv と作業フォルダの削除は bash の段）----


def sealed_by_run(deps, state):
    """その実行が窓を開いて封印を置き、封印がいまも残っているか（B03 の合格は封印を置けたときだけ。LD-87 の (1)）"""
    hook = state.get("hook") if isinstance(state, dict) and isinstance(state.get("hook"), dict) else {}
    sid = state.get("session_id") if isinstance(state, dict) else None
    return hook.get("status") == "confirmed" and schema.is_session_id(sid) and window.is_sealed(deps, sid)


def _not_ingested(deps, run_id, state):
    """H-1（LD-131 の補い）の (d): 取り込みの終わっていない packet の display の行と ID の並び（inventory/work.py の end_lines。
    B31 は止めないので、読み込みの失敗は確かめられない旨の行にする）"""
    try:
        from inventory import work as work_mod

        return work_mod.end_lines(deps, run_id, state)
    except Exception:
        return [NOT_INGESTED_UNCHECKED], []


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
            display.append("保存先: " + entry["target_dir"])
            if entry["asset_class"] == "customer":
                display.append(fixedtext.get("FT-L"))
    # H-1 の (d): 発行したのに結果を台帳に取り込んでいない packet を出す（その範囲は「異常なし」ではない）
    pending_lines, pending_ids = _not_ingested(deps, run_id, state)
    display.extend(pending_lines)
    if pending_ids:
        data["not_ingested"] = pending_ids
    # 窓を開かなかった実行（HOOK_NOT_CONFIRMED）には封印が無いので出さない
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
    """窓を開いた実行（state.hook が confirmed）で、B04〜B30 の前に窓を延ばせなかった（印が無い・閉じた・期限切れ・壊れた）か"""
    hook = state.get("hook") if isinstance(state, dict) else None
    return isinstance(hook, dict) and hook.get("status") == "confirmed" and form_id in WINDOW_FORMS and extended is None


def _fallback_entry():
    entry = safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))
    if any(ch in entry for ch in _ENTRY_FORBIDDEN) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in entry):
        return None
    return entry


def _sealed_quietly(deps, state):
    """窓の消失の封筒の影響の文を選ぶための、窓を開いたセッションの封印の有無（確かめられなければ無いとして扱い、
    フックが止めない側の文を出す。止める働きを言い過ぎない）"""
    try:
        return bool(sealed_by_run(deps, state))
    except Exception:
        return False


def window_lost_envelope(cmd, run_id, sealed=False):
    """LD-56 の (1): 終了コード 10（HOOK_NOT_CONFIRMED）で止め、session end へ進ませる。影響の文は、窓を開いたセッションに
    封印が残っているか（sealed）で選ぶ（LD-94 の補い。封印のモードでは窓の外の道具の呼び出しもフックが止める）"""
    impact = WINDOW_LOST_IMPACT_SEALED if sealed else WINDOW_LOST_IMPACT_UNSEALED
    stop = reasons.book().stop("HOOK_NOT_CONFIRMED", impact=impact)
    entry = _fallback_entry()
    next_steps = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    display = [WINDOW_LOST_MESSAGE] + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, display=display, next_=next_steps, data={"window": "lost"})


def split_window(state):
    """分かれた形で窓を開いた実行か（state.hook が confirmed で state.surface.topology が split。bb.sh は端末の錨を読めないので
    state で見分ける。12 の 3.4.4 の 7）"""
    hook = state.get("hook") if isinstance(state, dict) else None
    found = state.get("surface") if isinstance(state, dict) else None
    return isinstance(hook, dict) and hook.get("status") == "confirmed" and isinstance(found, dict) and found.get("topology") == "split"


def hook_line_check(deps, run_id, state, form_id, argv, interp=None):
    """12 の 3.4.4 の 7（H1 の (3)・N1・N8）: 分かれた形の B04〜B30 は、判定の記録の写しの中から、自分の命令（bash "<ENTRY>" <REST>）
    の SHA-256 の allow の行（code は allow.form.<段の ID>）を、窓の確認の時刻 − 幅より後・今 −（60 秒 + 幅）より後・今 + 幅より前・
    未使用の行として、200 ミリ秒おきに最長 2 秒（面の表の read_retry_ms）探す。見つかれば state.hook_lines_used に残して True。
    無い・写しが 16 MiB を超える・面の表を読めないときは False（呼び手が HOOK_NOT_CONFIRMED で止める）"""
    profiles, _table = surface_tables()
    if profiles is None:
        return False
    config = split_config(profiles)
    skew = timedelta(seconds=config["skew_s"])
    ttl = timedelta(seconds=surface.HOOK_LINE_TTL_S)
    sid = state.get("session_id")
    try:
        opened_at = jsonio.parse_iso_utc(state["hook"]["at"])
        sha = _own_command(interp, " ".join(argv))
    except (BBError, jsonio.JsonError, KeyError, TypeError):
        return False
    used = [window.hook_line_key(item) for item in state.get("hook_lines_used", []) if isinstance(item, dict)]
    code = FORM_LINE_PREFIX + form_id

    def attempt():
        now = deps.now()
        lines = window.read_hook_copy(deps, sid, surface.HOOK_COPY_MAX_BYTES)
        return window.find_hook_line(lines, code, sha, max(opened_at - skew, now - ttl - skew), now + skew, used)

    try:
        line = window.read_retry(deps, attempt, config["retry_ms"], config["interval_ms"])
    except window.HookCopyTooLarge:
        return False
    if line is None:
        return False
    item = {"command_sha256": line["command_sha256"], "at": line["at"]}
    if line.get("tool_use_id") is not None:
        item["tool_use_id"] = line["tool_use_id"]
    used_lines = state.get("hook_lines_used")
    state["hook_lines_used"] = (list(used_lines) if isinstance(used_lines, list) else []) + [item]
    window.save_state(deps, run_id, state)
    return True


def _note_hook_line(deps, run_id):
    """B04〜B30 の停止を state.hook.detail に hook_line と残す（status は confirmed のまま。窓の外の扱いに変えると、続く段が
    判定の記録の照らしを通らずに動くため）。残せなくても停止は変えない"""
    try:
        state = window.load_state(deps, run_id)
        if isinstance(state.get("hook"), dict):
            state["hook"]["detail"] = "hook_line"
            window.save_state(deps, run_id, state)
    except Exception:
        output.note("判定の記録が見つからない停止を state に残せませんでした")


def hook_line_envelope(cmd, run_id):
    """12 の 3.4.4 の 7: 判定の記録の写しに自分の命令の許可が無いときの停止（終了コード 10・HOOK_NOT_CONFIRMED。session end へ）"""
    stop = reasons.book().stop("HOOK_NOT_CONFIRMED", impact=HOOK_LINE_IMPACT)
    entry = _fallback_entry()
    next_steps = [output.bash_next(entry, "session end --run " + run_id)] if entry else []
    display = [HOOK_LINE_MESSAGE] + reasons.display_lines(stop)
    return output.envelope(cmd, run_id, 10, stop=stop, display=display, next_=next_steps, data={"window": "hook_line"})


def unsupported_line(decided):
    """対応の外の面の表示の 1 行目（入口の値は形を確かめた値だけを出す）"""
    detail = UNSUPPORTED_DETAILS.get(decided.get("reason"), "entrypoint")
    if detail != "entrypoint":
        return UNSUPPORTED_MESSAGES[detail]
    value = surface.clean_entrypoint(decided.get("entrypoint"))
    return UNSUPPORTED_MESSAGES["entrypoint"] % (UNSUPPORTED_ENTRY_SHOWN % value if value else UNSUPPORTED_ENTRY_NONE)


def unsupported_envelope(cmd, run_id, decided, data, message=None):
    """LD-129 の (2)(3): 対応の外の面の停止（B03 と、その実行の B04〜B30。終了コード 10・SURFACE_UNSUPPORTED・session end へ）。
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
    """起動する B04〜B30 の段の ID を state.steps_started に（LD-98 の (3)）、対象を読む段なら state.read_steps にも（LD-85）足す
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
    output.configure(sanitizer=_load_sanitizer())
    try:
        form_id, values = classify(argv)
        run_id = values.get("R")
        if deps is None:
            # 12 の 3.4.2 の 6: 本番は python の側の基点を venv の場所から求め、bash の作業フォルダの基点の種類と照らす
            deps, launched = launch_deps()
            _check_launch(form_id, values, launched, deps)
        if form_id == "B01":
            env = session_start(deps, values["M"], run_id, interp or Interp.current(), base_kind=values.get("BASE", "home"))
        elif form_id == "B03":
            env = canary_check(deps, run_id, values["N"], interp=interp)
        elif form_id == "B31":
            env = session_end(deps, run_id)
        else:
            require_work(deps, run_id)
            try:
                state = window.load_state(deps, run_id)
            except BBError:
                state = None
            # LD-94 の (3)（案 B）: B03 の前（state.hook が None の間）の B04〜B30 は動いたままで、フック未確認の実行と同じ扱い。
            # 窓の無いまま進んだ段を含む実行は、その後の B03 が合格にしない（steps_before_canary）
            # LD-129 の (2)(3): B03 が対応の外の面と判定した実行の B04〜B30 は、段を起動せずに止める（B31 は通す）
            if form_id in WINDOW_FORMS and unsupported_run(state):
                return output.emit(unsupported_envelope(cmd, run_id, state["surface"], {"surface": "unsupported"}, UNSUPPORTED_RUN_MESSAGE), out)
            if state is not None:
                try:
                    extended = window.extend_for_run(deps, run_id, state.get("session_id"))
                except BBError:
                    extended = None
                if window_lost(state, extended, form_id):
                    return output.emit(window_lost_envelope(cmd, run_id, _sealed_quietly(deps, state)), out)
                # 12 の 3.4.4 の 7: 分かれた形で窓を開いた実行の B04〜B30 は、フックの判定の記録の写しで自分の命令の許可を確かめる
                # （幻の窓の補いの検出。無ければ段を起動しない）
                if form_id in WINDOW_FORMS and split_window(state) and not hook_line_check(deps, run_id, state, form_id, argv, interp):
                    _note_hook_line(deps, run_id)
                    return output.emit(hook_line_envelope(cmd, run_id), out)
            if form_id in WINDOW_FORMS:
                # LD-98 の (3): B04〜B30 は、起動した時点で（終了コードによらず）state.steps_started に記録する（B03 の
                # steps_before が見る）。LD-85 の穴の補い: 対象を読む段は state.read_steps にも記録する（範囲を変える段の判定が、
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
