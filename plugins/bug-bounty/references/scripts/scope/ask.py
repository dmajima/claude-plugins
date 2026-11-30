# 質問・回答・承認の記録（08-impl-contracts の 2.3・3.2 の B11・B12、5.5、付録 F の F-2、SC-6・SC-7、AC-08・AC-09）
# - AskUserQuestion の内容を作る（1 呼び出し 4 問以内・各 3 択以内・本文 8 行以内・先頭の選択肢は安全側・肯定の選択肢の
#   label に宛先と件数と run_id の末尾 4 桁を入れて毎回違う文面にする・「今後は確認しない」は置かない）
# - 発行した質問は作業フォルダの tmp/ask-{step}.json に記録し（questions の正規化 JSON の SHA-256 = question_hash）、
#   回答を記録したら対象フォルダの runs/{run_id}/ask-{step}.json に写す。非対話と mode downgrade の後は発行しない
# - 回答（inbox の answer-{step}.json）は、発行した question_hash で未使用であること、selected が発行した label の中に
#   あることを確かめる。Other は肯定にしない。選んだ選択肢の description の全文を実行記録に逐語で残す
# - 承認（approval.json）は計画ダイジェストに束縛し、作成 + 600 秒で失効し、probe が使うと使い捨てになる
# - retest の計画の承認の本文は計画の body（2 行目に要求の群ごとの経路・パラメータ・確認のクラス・件数。LD-54 の (2)）。
#   変種の選択肢にはその変種の計画の要求の件数を出し、変種を選ばせるときは承認の件数を「最大」と書く
# - 動的環境の登録（step=env・layers）: local は質問なし。他は 4 問以内（自社の担当者が設定を変更できるか・環境の条件の
#   1 問・公開アドレスなら所有確認の手段）。宛先の URL は入力要求（inbox の env-url.txt）で取る
# - 宛先の入力には任意の版の取り方（version_source。kind が header か path・name・pattern。LD-70）を書ける。読む側
#   （ledger/judge.py の version_request・probe/probe_net.py の version_of）と同じ規則で登録の前に確かめ、合わなければ
#   環境を登録しない（VERSION_UNVERIFIED）。書かなければ null で、版の確認は申告のみ
# - 範囲を変える step（asset・env・layers）は、その実行で対象を読む段の後なら、ask make も ask record も状態と登録簿を変えずに
#   止める（LD-85。SCOPE_CHANGE_AFTER_READ。判定は consent.scope_change_refusal）
# - 回答の結び付け（LD-86 の (3)(5)）: 窓を開いた実行（state.hook が confirmed）は、全 step の ask record で、AskUserQuestion の
#   回答の記録（PostToolUse の記録のフックが control/{state.session_id}/answers/ に書く。core/askbind）のうち、発行の後に記録され・
#   問のハッシュが発行と一致し・未使用で・回答が inbox と一致する 1 件があるときだけ受け付けて使用済みにする。無い・食い違う・
#   使用済み・2 件以上は、状態を変えずに ANSWER_NOT_BOUND で止める（同じ質問を出し直さない）。窓を開いていない実行は今までどおり
#   受け付け、実行記録と発行の記録に answer_binding: none を残す（env の宛先の入力〔env-url.txt〕は入力要求で、結び付けの外）
# - 問の文の必須の項目（LD-86 の (4)）: 承認（approve・retest）の問の文の 1 行目の末尾に、送信先（スキーム・ホスト・ポート）と
#   計画ダイジェストの先頭 12 桁を括弧で足す（件数・確認クラス・区分は計画本文の行にあるので足さない。行の数は変えない）。env の
#   ① の問の文に、登録する宛先（スキーム・ホスト・ポート・経路）と版の取り方を足す。問の文は問のハッシュに入るので、モデルが
#   省けば記録の問のハッシュが発行と合わず、承認・登録にならない
# - 確認中（12-desktop-cowork-design の 3.2.2・LD-113）: B11 は最初の 1 回だけ質問を発行し（state の provisional_issued に問の
#   ハッシュと時刻を先に書く）、2 回目と、照らし直しに落ちた後は MODE_UNDETERMINED で止める。B12 は、その最初の問の回答が
#   フックの記録と結び付いた（answer_binding: hook）ときだけ、回答を記録する前に対話（attended_bound）に上げる（scope.promote）。
#   宛先の入力（env-url.txt）は質問ではないので、最初の質問の前でも受ける
# - 分かれた形（Cowork）の結び付けは、時計の幅と読み直しの上限を面の表から取る（scope.boundary_tolerance。LD-117）
# - Cowork（LD-126 の (2)(3)・U12）: ① の呼び出しに前回からの差分の問を入れる（範囲を使うたびに ① と ② を求める K1）。② は、
#   その実行で結び付いた ① の区分だけで作り、問の文に記録の要点（区分・顧客・承諾書・期間）と、自身・自社なら対象の中の
#   Claude Code の設定の数（tree の recorded_target_config。相対パスは隠し文字・制御文字・長さで確かめ、合わなければ数だけ）を
#   入れ、B12 で今の記録の要点が問の文と一致するときだけ承認を記録する。顧客の資産は対象の中に設定の物が 1 つでもある（数え
#   切れないを含む）と CWD_IN_TARGET（細目 cowork_target_config）で止める。local（127.0.0.1）の動的環境は登録しない
#   （OUT_OF_RELEASE_SCOPE の細目 cowork_local）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import unicodedata
from datetime import timedelta

import scope as common
from core import BBError, askbind, fixedtext, hiddenchars, jsonio, netpolicy, output, paths, reasons, registry, safe_io, schema
from core import deps as deps_mod
from scope import consent as consent_mod
from scope import plan as plan_mod
from scope import scope_guard

STEPS = ("asset", "approve", "env", "layers", "retest", "rerun")
ASK_SCHEMA = "bb.ask/1"
ANSWER_SCHEMA = "bb.answer/1"
ENV_URL_INPUT = "env-url.txt"
ACCEPTANCE_CHECK_FILE = "acceptance-check.json"
ACCEPTANCE_ANSWER_FILE = "acceptance-answer.json"
MAX_QUESTIONS = 4
MAX_OPTIONS = 3
MAX_BODY_LINES = 8
MAX_ACCEPTANCE = 3
ANSWER_MAX_BYTES = 64 * 1024
LOCAL_DECLARATION = "この宛先は、自分が端末上で起動したプロセスで、転送（ポート転送・トンネル・リモート開発の転送）ではないと申告します。"
# 承認を記録できないときの案内。質問の回数の上限（audit・retest は 2 回以内）があるので、この実行の中で聞き直さず最初からやり直す
RESTART = "/bug-bounty:audit（か retest）を最初からやり直してください（質問の回数の上限があるため、この実行では聞き直しません）"
RESTART_PLAN_CHANGED = "計画が質問の後に変わったか、読めないため、承認を記録しません。" + RESTART
RESTART_PLAN_STALE = "計画の作成から %d 秒を過ぎたため、承認を記録しません。" + RESTART
RESTART_SAME_TIME = "承認の時刻が計画の作成の時刻より後ではないため、承認を記録しません。" + RESTART
# 同じ時刻の中止の停止（NOT_APPROVED）の影響の文（一覧の影響は空なので、場面ごとに呼び手が書く）
SAME_TIME_IMPACT = "承認を記録していないため、この実行では診断を始めません"
SAME_TIME_IMPACT_RETEST = "承認を記録していないため、動的確認をしません（静的の再検査は続けます）"
# retest の承認を記録できなかったときに足す文（next は静的の再検査〔B23〕。動的確認は次の retest で行う。LD-58 の (1)）
RETEST_CONTINUE = "この実行は動的確認をせず、静的の再検査を続けます（動的確認は、この実行を終えた後に retest をやり直してください）"
# 承認の問の文の 1 行目に足す計画ダイジェストの桁数（LD-86 の (4)）
PLAN_DIGEST_HEAD = 12
# 回答が AskUserQuestion の回答の記録と結び付かないときの display の 1 行目（core/askbind.bind の理由ごと。3 要素の前に出す）
BINDING_TEXT = {
    "no_session": "窓を開いたセッションが実行の状態に無いため、AskUserQuestion の回答の記録と照らせません",
    "missing": "この質問への AskUserQuestion の回答の記録（フックの記録）がありません",
    "duplicate": "同じ質問への AskUserQuestion の回答の記録が 2 件以上あります（同じ質問を出し直しています）",
    "used": "この質問への AskUserQuestion の回答の記録は使用済みです",
    "unparsed": "回答を選択肢に分けられません（複数選択の区切りか、回答の並びの形が想定と合いません）。選んだ項目を落とさないよう、回答を記録しません",
    "mismatch": "inbox の回答が、利用者が AskUserQuestion で答えた記録と一致しません",
}
# 質問を出し直したときに、前の発行への未使用の回答の記録を捨てた旨（LD-95 の (5)。件数を差し込む）
DISCARDED_LINE = "同じ質問を出し直したため、前の質問への回答の記録 %d 件を使用済み（中止）にしました"
# 確認中の止め（12 の 3.2.2 の 4・6）。MODE_UNDETERMINED の 3 要素の前に出す 1 行と、影響の文
PROVISIONAL_LINES = {
    "issued": "確認中（CLAUDE_CODE_SESSION_ATTENDED が無い面）のため、最初の確認の回答がフックの記録と結び付くまで、ほかの質問を出さず回答も記録しません",
    "failed": "対話の根拠（最初の確認の回答の記録と窓）を照らし直せないため、確認中に戻しました。質問を出さず回答も記録しません",
    "fresh": "確認中（CLAUDE_CODE_SESSION_ATTENDED が無い面）のため、この実行で出した最初の質問への回答だけを記録します",
}
PROVISIONAL_IMPACT = "質問を出していない・回答を記録していない（範囲・承諾・承認を変えていない）"
# Cowork の local の拒否（U12・LD-119 の (1)。OUT_OF_RELEASE_SCOPE の細目 cowork_local）
RELEASE_SCOPE_CODE = "OUT_OF_RELEASE_SCOPE"
COWORK_LOCAL = "cowork_local"
COWORK_LOCAL_LINE = "Cowork の仮想マシンの 127.0.0.1 は、端末の上の検証環境ではありません。local の動的環境を登録しません"
COWORK_LOCAL_IMPACT = "動的環境を登録していない（送信は 0 件）"
COWORK_LOCAL_NEXT = "local の動的確認は Claude Code の CLI か Desktop の Code の面で行う"
# Cowork の範囲の持ち越し（K1。LD-126 の (2)）
COWORK_ASSET_LINE = "Cowork では、登録した範囲を使うたびに、この実行の ①（資産区分）の確認への回答が要ります。① の回答がこの実行のフックの記録と結び付いていないため、計画の承認の質問を出しません"
COWORK_POINTS_CHANGED = "範囲の記録の要点（区分・顧客・承諾書・期間）が質問の後に変わったか、読めないため、承認を記録しません。" + RESTART
COWORK_ASSET_UNBOUND = "この実行の ①（資産区分）の回答の結び付けを確かめられないため、承認を記録しません。" + RESTART
# Cowork の対象の中の Claude Code の設定（LD-126 の (3)・N6・N7。tree の recorded_target_config の数）
CONFIG_SHOWN = 3
CONFIG_PATH_MAX = 200
# 問の文の括弧と並びの区切りに使う文字（相対パスに含まれれば出さずに数だけにする）
_CONFIG_BREAKS = ("（", "）", "／", "・")
TARGET_CONFIG_DETAIL = "cowork_target_config"
TARGET_CONFIG_LINE = (
    "Cowork では、顧客の資産の対象の中に Claude Code の設定（CLAUDE.md・CLAUDE.local.md・.claude/・.mcp.json・.claude-plugin/）が"
    "あると診断しません（%s）"
)
TARGET_CONFIG_UNKNOWN = "対象の中の Claude Code の設定を数え切れていない（開始前の記録が無い・読めない・検査不能）"
TARGET_CONFIG_NEXT = (
    "Cowork では対象を作業フォルダの中に置くので、Claude Code の設定を含まない写しを置き直すか、Claude Code の CLI か Desktop の"
    " Code の面で対象の外のフォルダから実行する"
)
# 宛先の入力の雛形。返事は行ごとに最初のコロンで見出しと値に分けるので、見出しの（…）の中にコロンを書かない
# （雛形の行を写して値を足した返事も読めるようにする）
ENV_URL_TEMPLATE = (
    "動的確認の宛先を、次の形で 1 メッセージに書いてください。",
    "検証環境の URL（http か https で始まる 1 つ）:",
    "本番のホスト（任意。カンマ区切り。ここに書いたホストには送りません）:",
    "許可するアドレスの範囲（任意。プライベートアドレスの検証環境は CIDR で書きます）:",
    "版の取り方（任意。「header 応答ヘッダの名前 正規表現」か「path / で始まる経路 正規表現」。書かなければ版の確認は申告のみです）:",
)
# 版の取り方（scope.json の environments[].version_source。08 の 5.2・LD-55・LD-70）。見出しの後ろに「種類 名前 正規表現」を
# 空白で区切って書く（正規表現は 2 つ目の区切りより後ろのすべて）。最初の組（組が無ければ全体の一致）が版の識別子になる
VERSION_HEADING = "版の取り方"
VERSION_KINDS = ("header", "path")
# 応答ヘッダの名前は RFC 9110 の token の文字だけ（64 文字まで）。小文字にして保存する（probe は小文字の名前で引く）
VERSION_HEADER = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,64}")
# 認証・セッションの値を運ぶヘッダは取り先にしない（取り出した値は実行記録に残る。秘密を記録に出さない）
VERSION_HEADER_DENY = ("auth", "cookie", "token", "session", "csrf", "xsrf", "secret", "passw", "api-key", "apikey")
# 経路は dynamic_hint の route と同じ規則（ledger/ledger.py の HINT_ROUTE・HINT_ROUTE_MAX と、. と .. の区切りなし。scope は
# ledger を import しない〔依存の向き〕ので写しを持ち、tests/test_scope_version_source.py が一致を確かめる）
VERSION_ROUTE = r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?)?"
VERSION_ROUTE_MAX = 256
VERSION_PATTERN_MAX = 200
# 送信路が使える正規表現の形（probe/probe_net.py の safe_version_pattern と同じ規則の写し。登録したのに送信路が使えず、
# 版の確認が確認不能になる取り方を作らない。一致は試験が確かめる）
_VERSION_QUANTIFIED_GROUP = re.compile(r"\)[*+?{]")
_VERSION_QUANTIFIER = re.compile(r"(?<![\\(])[*+?]|(?<!\\)\{[0-9]")
VERSION_QUANTIFIERS_MAX = 3
VERSION_PROBLEMS = {
    "incomplete": "種類・名前・正規表現の 3 つを空白で区切って書きます",
    "kind": "種類は header か path です",
    "header_name": "応答ヘッダの名前は英数字と ! # $ % & ' * + - . ^ _ ` | ~ だけの 64 文字までです",
    "header_sensitive": "認証・セッションの値を運ぶヘッダ（Set-Cookie・Authorization など）からは取りません",
    "route": "経路は / で始まり、英数字と . _ ~ - の区切りだけの %d 文字までです（. と .. の区切り・クエリは書けません）" % VERSION_ROUTE_MAX,
    "pattern_length": "正規表現は %d 文字までです" % VERSION_PATTERN_MAX,
    "pattern_chars": "正規表現に制御文字・書式の文字を書けません",
    "pattern_syntax": "正規表現として読めません",
    "pattern_slow": "繰り返しのかかった組か、%d 個以上の量指定のある正規表現は使えません（送信路が遅くならない形だけを使います）"
    % (VERSION_QUANTIFIERS_MAX + 1),
}

_STR = schema.Str
OPTION_SPEC = schema.Obj(required={"label": _STR(min_len=1, max_len=200), "description": _STR(min_len=1, max_len=2000)})
QUESTION_SPEC = schema.Obj(
    required={
        "question": _STR(min_len=1, max_len=8000),
        "header": _STR(min_len=1, max_len=12),
        "options": schema.Arr(OPTION_SPEC, min_items=2, max_items=MAX_OPTIONS),
        "multiSelect": schema.Bool(),
    }
)
ASK_SPEC = schema.Obj(
    required={
        "schema": schema.Const(ASK_SCHEMA),
        "run_id": _STR(pattern=schema.RUN_ID),
        "step": _STR(enum=STEPS),
        "questions": schema.Arr(QUESTION_SPEC, min_items=1, max_items=MAX_QUESTIONS),
        "question_hash": _STR(pattern=schema.SHA256),
        "plan_hash": schema.Nullable(_STR(pattern=schema.PLAN_HASH)),
        "issued_at": schema.Time(),
        "used_at": schema.Nullable(schema.Time()),
        "question_ids": schema.Arr(_STR(min_len=1, max_len=32), min_items=1, max_items=MAX_QUESTIONS),
        # 受容の候補の符号は "accept:" + 指紋（128 字まで）
        "option_codes": schema.Arr(schema.Arr(_STR(min_len=1, max_len=160), min_items=2, max_items=MAX_OPTIONS), min_items=1, max_items=MAX_QUESTIONS),
        "answer": schema.Nullable(schema.Obj(extra=True)),
    }
)
ANSWER_SPEC = schema.Obj(
    required={
        "schema": schema.Const(ANSWER_SCHEMA),
        "question_hash": _STR(pattern=schema.SHA256),
        "answers": schema.Arr(
            schema.Obj(
                required={
                    "index": schema.Int(minimum=0, maximum=MAX_QUESTIONS - 1),
                    "selected": schema.Arr(_STR(min_len=1, max_len=200), max_items=MAX_OPTIONS),
                    "other": schema.Nullable(_STR(max_len=2000)),
                }
            ),
            min_items=1,
            max_items=MAX_QUESTIONS,
        ),
    }
)


class AnswerInvalid(BBError):
    """回答の形・照合の誤り（スキルの誤り。終了コード 2。記録しない）"""

    def __init__(self, message):
        BBError.__init__(self, "回答を記録できません（%s）" % message, exit_code=2)


def _suffix(run_id):
    return "#" + run_id[-4:]


def _option(label, description, code):
    return {"label": label, "description": description}, code


def _question(qid, question, header, options, multi=False):
    """(AskUserQuestion の 1 問, 問の ID, 選択肢の符号の並び)。問は 5 欄を常に書く（multiSelect も省かない。core/askbind の正規形）"""
    return {"question": question, "header": header, "options": [item for item, _code in options], "multiSelect": multi}, qid, [code for _item, code in options]


# ---- 問の文の必須の項目（LD-86 の (4)）----


def _host_text(target):
    return "[%s]" % target.host if target.host_kind == "ipv6" else target.host


def origin_text(url):
    """スキーム・ホスト・ポート（既定のポートも省かない）。読めない URL は None"""
    try:
        target = netpolicy.parse_url(url)
    except netpolicy.UrlRejected:
        return None
    return "{}://{}:{}".format(target.scheme, _host_text(target), target.port)


def destinations(plan_doc):
    """計画の送信先（スキーム・ホスト・ポート。外部照会の宛先〔https・443 だけ。intel_net〕と動的確認の要求の宛先。重なりを除く）"""
    found = []
    intel = plan_doc.get("intel") if isinstance(plan_doc.get("intel"), dict) else {}
    if intel.get("query"):
        found.extend("https://%s:443" % host for host in intel.get("destinations") or [] if isinstance(host, str))
    dynamic = plan_doc.get("dynamic") if isinstance(plan_doc.get("dynamic"), dict) else {}
    for item in dynamic.get("requests") or []:
        text = origin_text(item.get("url")) if isinstance(item, dict) else None
        if text is not None:
            found.append(text)
    unique = []
    for text in found:
        if text not in unique:
            unique.append(text)
    return unique


def env_consent_text(run_doc):
    """この実行で入力した検証環境の承諾（自身・自社）の期間（承認のときに記録するもの。計画本文は記録済みの承諾しか示さない
    ので、承認の問の文に足して結び付ける。LD-95 の (6)）。入力が無ければ None"""
    consent_input = run_doc.get("consent_input") if isinstance(run_doc, dict) else None
    if isinstance(consent_input, dict) and consent_input.get("kind") == "env":
        return "承諾 期間 %s〜%s（この実行の入力）" % (consent_input.get("start"), consent_input.get("end"))
    return None


def unbound_env_text(plan_doc, scope_doc):
    """計画の動的環境が、回答の結び付けの無い登録ならその旨。結び付けの無い登録は、窓を開いていない実行での登録（LD-95 の
    補足）と、問を経ずに登録したループバックの環境（窓を開いた実行でも。LD-98 の (7)）。印の無い環境（印を付ける前の登録）も、
    結び付けを確かめられないので同じに扱う"""
    dynamic = plan_doc.get("dynamic")
    if not isinstance(dynamic, dict) or not isinstance(scope_doc, dict):
        return None
    env = scope_guard.env_by_id(scope_doc, dynamic.get("env_id"))
    if env is None or env.get("registered_unbound") is False:
        return None
    return "環境 %s は回答の結び付けの無い登録" % env["env_id"]


def binding_suffix(plan_doc, extra=()):
    """承認の問の文の 1 行目の末尾に足す括弧（送信先・extra〔承諾の期間・登録の印〕・計画ダイジェストの先頭。件数・確認クラス・
    区分は計画本文の行にある）"""
    parts = []
    shown = destinations(plan_doc)
    if shown:
        parts.append("送信先 " + "・".join(shown))
    parts.extend(item for item in extra if item)
    parts.append("計画 " + plan_doc["plan_hash"][:PLAN_DIGEST_HEAD])
    return "（" + "／".join(parts) + "）"


def approval_suffix(plan_doc, run_doc=None, scope_doc=None, extra=()):
    """承認の問の文の 1 行目の末尾の結び付けの括弧（B11 の approval_text と、B12 の K1 の照らしが同じ関数で作る）。extra は
    Cowork の記録の要点と対象の中の設定の数（K1・N7）"""
    parts = (env_consent_text(run_doc), unbound_env_text(plan_doc, scope_doc)) + tuple(extra)
    return binding_suffix(plan_doc, parts)


def approval_text(plan_doc, run_doc=None, scope_doc=None, extra=()):
    """承認の問の文: 計画本文（8 行以内）の 1 行目の末尾に必須の項目（approval_suffix）を足したもの（行の数は変えない）"""
    lines = list(plan_doc["body"][:MAX_BODY_LINES])
    lines[0] = lines[0] + approval_suffix(plan_doc, run_doc, scope_doc, extra)
    return "\n".join(lines)


# ---- Cowork の範囲の持ち越し（K1）と対象の中の設定（N6・N7）----


def scope_points(asset_class, consent_doc, consent_input):
    """Cowork の ② の問の文に入れる、使う範囲の記録の要点（区分。顧客は顧客名・承諾書・期間。LD-126 の (2)・LD-95 の (6) の
    形）。この実行で承諾を入力したときは入力の値、ほかは記録した承諾の値。作れなければ None"""
    if asset_class in ("self", "company"):
        return "記録の要点 区分 自分または自社"
    if asset_class != "customer":
        return None
    if isinstance(consent_input, dict) and consent_input.get("kind") == "customer":
        values = (consent_input.get("customer_name"), consent_input.get("document_ref"), consent_input.get("start"), consent_input.get("end"))
    elif isinstance(consent_doc, dict) and not consent_mod.validate_consent(consent_doc) and consent_doc["asset_class"] == "customer":
        values = (consent_doc["customer"]["name"], consent_doc["document_ref"], consent_doc["period"]["start"], consent_doc["period"]["end"])
    else:
        return None
    if not all(isinstance(value, str) and value for value in values):
        return None
    return "記録の要点 区分 受託開発先の顧客・顧客 %s・承諾書 %s・期間 %s〜%s" % values


def config_path_ok(rel):
    """② の問の文に出してよい対象の中の相対パスか（N7）: 1〜200 字・隠し文字（core/hiddenchars）・制御文字・表せない文字
    （サロゲート）・置き換えの文字（tree が隠し文字と表せない文字を U+FFFD にした印）・問の括弧と並びの区切りの文字を含まない"""
    if not isinstance(rel, str) or not 0 < len(rel) <= CONFIG_PATH_MAX or hiddenchars.has_hidden(rel) or chr(0xFFFD) in rel:
        return False
    if any(unicodedata.category(ch) in ("Cc", "Cs") for ch in rel):
        return False
    return not any(mark in rel for mark in _CONFIG_BREAKS)


def target_config_material(deps, run_id):
    """開始前の記録（tree-before.json）の対象の中の Claude Code の設定の物の数え（O8 の recorded_target_config）。
    (数か None, 先頭の相対パスか None, 数え終えたか)。数は記録が無い・読めないとき None。相対パスは先頭 CONFIG_SHOWN 件が
    どれも config_path_ok のときだけ（1 つでも合わなければ数だけを出す）"""
    try:
        from tree import tree_guard

        summary, problem = tree_guard.recorded_target_config(deps, run_id)
    except (BBError, ImportError, AttributeError, TypeError, ValueError):
        # 数えの部品や記録を読めないときは、数え切れていないとして扱う（顧客は止め、自身・自社は問の文に出す）
        return None, None, False
    if not isinstance(summary, dict):
        return None, None, False
    shown = list(summary.get("paths") or [])[:CONFIG_SHOWN]
    if not all(config_path_ok(rel) for rel in shown):
        shown = None
    return summary.get("count"), shown, problem is None


def _paths_text(count, shown):
    if not shown:
        return ""
    text = "・".join(shown)
    if count > len(shown):
        text += " ほか %d 件" % (count - len(shown))
    return ": " + text


def target_config_text(count, shown, complete):
    """自身・自社の ② の問の文に足す項目（数え終えて 0 件なら None）。数え切れていないときは、その旨と見つけた数"""
    if not isinstance(count, int) or isinstance(count, bool):
        return TARGET_CONFIG_UNKNOWN
    if complete and count == 0:
        return None
    head = "対象の中の Claude Code の設定 %d 件" % count if complete else "対象の中の Claude Code の設定 %d 件以上（数え切れていない）" % count
    return head + _paths_text(count, shown)


def customer_config_stop(cmd, run_id, count, shown, complete):
    """Cowork の顧客の資産の対象の中に設定の物がある（数え切れていないを含む）ときの停止（CWD_IN_TARGET の細目
    cowork_target_config。LD-126 の (3)）。止めなくてよければ None"""
    if isinstance(count, int) and not isinstance(count, bool) and complete and count == 0:
        return None
    if isinstance(count, int) and not isinstance(count, bool) and complete:
        found = "%d 件%s" % (count, _paths_text(count, shown))
    else:
        found = TARGET_CONFIG_UNKNOWN
    return common.stop_envelope(
        cmd, run_id, "CWD_IN_TARGET", detail=TARGET_CONFIG_DETAIL, next_extra=TARGET_CONFIG_NEXT, display=[TARGET_CONFIG_LINE % found],
        data={"target_config": {"count": count, "complete": bool(complete)}},
    )


def cowork_approval_parts(cmd, deps, run_id, asset_class, consent_doc, consent_input):
    """Cowork の ② の問の文に足す項目（記録の要点・自身と自社の対象の中の設定の数）と、止めた封筒か None。顧客の資産は
    対象の中に設定の物があれば（数え切れないを含む）止める（LD-126 の (3)）"""
    points = scope_points(asset_class, consent_doc, consent_input)
    if points is None:
        return (), common.stop_envelope(cmd, run_id, "CONSENT_MISSING", display=["顧客の承諾の記録の要点（顧客名・承諾書・期間）を読めません"])
    count, shown, complete = target_config_material(deps, run_id)
    if asset_class == "customer":
        stopped = customer_config_stop(cmd, run_id, count, shown, complete)
        return (points,), stopped
    return (points, target_config_text(count, shown, complete)), None


def question_text(record, qid):
    """発行の記録の問の文（問の ID から。無ければ None）"""
    ids = record.get("question_ids") or []
    if qid not in ids:
        return None
    question = record["questions"][ids.index(qid)]
    return question.get("question") if isinstance(question, dict) else None


def bound_suffix(record, plan_doc):
    """結び付いた承認の問の文の 1 行目から、計画本文の 1 行目（plan_hash で縛った計画の body の先頭）の後ろ（結び付けの括弧）を
    位置で切り出す。対象の実体パスやリモートの値（計画本文の 1 行目に入る。対象を作った者が決められる）の中の同じ字句は、括弧の
    項目に数えない（rev-impl-core の L-1・LD-128）。形が合わなければ None"""
    text = question_text(record, "approval")
    body = plan_doc.get("body") if isinstance(plan_doc, dict) else None
    head = body[0] if isinstance(body, list) and body and isinstance(body[0], str) else None
    if not isinstance(text, str) or head is None:
        return None
    first = text.split("\n", 1)[0]
    if not first.startswith(head):
        return None
    return first[len(head):]


def cowork_points_problem(deps, state, run_doc, record, plan_doc, loc, today):
    """K1 の B12 の照らし（Cowork の承認）: この実行で結び付いた ① があり、今の記録から作り直した結び付けの括弧（記録の要点・
    対象の中の設定の数・承諾の期間・登録の印・送信先・計画ダイジェストの先頭）が、結び付いた承認の問の文の 1 行目の括弧と
    完全に一致するか（括弧は bound_suffix で位置で切り出す。項目の中の「／」〔顧客名など〕で分け方が崩れないよう、括弧の全体で
    比べる）。None（記録してよい）か display の 1 行"""
    asset = bound_asset(deps, state, run_doc)
    if asset is None:
        return COWORK_ASSET_UNBOUND
    consent_input = consent_doc = None
    if asset["class"] == "customer":
        _recorded_ok, consent_input, consent_doc = _customer_consent_state(deps, loc, run_doc, today)
    extra, stopped = cowork_approval_parts("ask record", deps, state["run_id"], asset["class"], consent_doc, consent_input)
    if stopped is not None:
        return COWORK_POINTS_CHANGED
    scope_doc, _status, _loc = scope_guard.load_scope(deps, state, loc)
    actual = bound_suffix(record, plan_doc)
    if actual is None or actual != approval_suffix(plan_doc, run_doc, scope_doc, extra):
        return COWORK_POINTS_CHANGED
    return None


def bound_asset(deps, state, run_doc):
    """この実行の ① の結び付いた回答（scope.bound_asset。K1）"""
    return common.bound_asset(deps, state, run_doc)


def version_text(source):
    """env の問の文の版の取り方（経路か応答ヘッダの名前。正規表現は出さない）"""
    if not isinstance(source, dict):
        return "版の取り方 なし（版の確認は申告のみ）"
    if source.get("kind") == "header":
        return "版の取り方 応答ヘッダ %s" % source.get("name")
    return "版の取り方 経路 %s" % source.get("name")


def env_destination_text(draft):
    """env の ① の問の文に足す括弧（登録する宛先〔スキーム・ホスト・ポート・経路〕と版の取り方）"""
    target = netpolicy.parse_url(draft["url"])
    shown = "{}://{}:{}{}".format(target.scheme, _host_text(target), target.port, target.path)
    return "（登録する宛先 %s／%s）" % (shown, version_text(draft.get("version_source")))


# ---- 場面ごとの質問 ----


def acceptance_question(candidates, lower):
    """受容の確認（複数選択。LD-18: High 以上の新しい受容を 3 件まで。3 件に満たなければ High 未満の新しい受容をまとめて採用する
    選択肢と「どれも採用しない」を足す）。確かめる候補が無ければ None"""
    options = [_option(item["label"][:60], item["description"][:500], "accept:" + item["key"]) for item in candidates[:MAX_ACCEPTANCE]]
    if lower and len(options) < MAX_OPTIONS:
        options.append(
            _option(
                "High 未満の新しい受容 %d 件をまとめて採用" % len(lower),
                "重大度が High 未満の新しい・変わった受容を、提案ファイルのとおり採用します",
                "lower_all",
            )
        )
    if options and len(options) < MAX_OPTIONS:
        options.append(_option("どれも採用しない", "選んだもの以外は「未確認の受容」として未対応のまま扱います", "none"))
    if len(options) < 2:
        return None
    return _question(
        "acceptance",
        "対象の中の受容ファイルの新しい・変わった受容のうち、採用を確かめたものを選んでください（選ばなかったもの・ここに出ないものは「未確認の受容」として未対応のまま扱います）",
        "受容の確認",
        options,
        multi=True,
    )


def asset_questions(state, run_id, remote, acceptance, unreadable=False, rerun=None):
    """① の呼び出し（資産区分・Cowork と確認中の再実行は前回からの差分・受容の確認。4 問以内）"""
    target = state.get("target_realpath")
    # LD-106 の (11): 読めないリモート（git を使えない・値に制御文字がある）は「リモートなし」と分けて示す（値は出さない）
    shown = "リモートを読めない" if unreadable else (remote or "リモートなし")
    first = _question(
        "asset_class",
        "① 診断する対象の区分を選んでください。対象: %s（%s）。自社・自身の資産か、書面の承諾がある受託開発先の顧客の資産だけを診断します"
        % (target, shown),
        "対象の区分",
        [
            _option("それ以外・分からない", "診断しません（承諾のない第三者の資産には使えません）", "unknown"),
            # label は scope の ASSET_LABEL_*（K1 の bound_asset が結び付いた回答の label から区分を照らす）
            _option(common.ASSET_LABEL_SELF + " " + _suffix(run_id), "自分か自社が管理する資産として診断します", "self"),
            _option(common.ASSET_LABEL_CUSTOMER, "書面の承諾がある顧客の資産として診断します（静的を含めて承諾の記録が要ります）", "customer"),
        ],
    )
    questions = [first]
    if rerun is not None:
        questions.append(rerun)
    if acceptance is not None:
        questions.append(acceptance)
    return questions


def _approval_option_texts(plan_doc, run_id, local):
    intel = plan_doc["intel"]
    suffix = _suffix(run_id)
    declaration = " " + LOCAL_DECLARATION if local else ""
    note = "この承認は記録で、権限の証明ではありません。"
    if plan_doc["mode"] == "audit" and intel["query"]:
        destinations = "・".join(intel["destinations"])
        return [
            _option("中止", "診断を始めません", "abort"),
            _option(
                "照会して実行（%d 宛先へ %d 件・%s）" % (len(intel["destinations"]), intel["public_count"], suffix),
                "公開パッケージ %d 件の名前と版を %s へ送って診断します。ソースコードは送りません。%s%s"
                % (intel["public_count"], destinations, note, declaration),
                "run_with_intel",
            ),
            _option("照会せず実行（%s）" % suffix, "外部照会をせずに診断します（依存は「未照会」と表示します）。" + note + declaration, "run_without_intel"),
        ]
    if plan_doc["mode"] == "scope":
        return [
            _option("中止", "範囲を登録しません", "abort"),
            _option("登録する（%s）" % suffix, "範囲と承諾の記録を登録します。" + note + declaration, "run_without_intel"),
        ]
    return [
        _option("中止", "診断を始めません", "abort"),
        _option("実行（外部照会なし・%s）" % suffix, "外部照会をせずに診断します。" + note + declaration, "run_without_intel"),
    ]


def consent_points(consent_input):
    """⑤ の問の文に入れる、この実行で入力した顧客の承諾の要点（顧客名・承諾書の参照・期間。問のハッシュで結び付ける。
    LD-95 の (6)）。入力が無ければ空"""
    if not (isinstance(consent_input, dict) and consent_input.get("kind") == "customer"):
        return ""
    return "（顧客 %s・承諾書 %s・期間 %s〜%s）" % (
        consent_input.get("customer_name"),
        consent_input.get("document_ref"),
        consent_input.get("start"),
        consent_input.get("end"),
    )


def customer_questions(consent_input=None):
    return [
        _question(
            "approver",
            "③ 承諾書で確かめた承諾者を選んでください（承諾者の権限と承諾書の真正性はプラグインでは確かめられず、申告の記録になります）",
            "承諾者",
            [
                _option("確認できない・分からない", "診断しません", "unknown"),
                _option("顧客のアクセス管理者", "承諾書で、承諾者が対象のアクセス管理者であることを確かめました", "access_admin"),
                _option("委任を受けた顧客の担当者", "承諾書で、承諾者がアクセス管理者から委任を受けていることを確かめました", "delegate"),
            ],
        ),
        _question(
            "coverage",
            "⑤ 承諾書%s・受託契約・NDA は、この診断の対象・種類（静的・依存・設定）・今日の日付を許していますか" % consent_points(consent_input),
            "承諾書の範囲",
            [
                _option("含まない・不明", "診断しません", "unknown"),
                _option("一部のみ", "承諾書の範囲に絞って登録し直すまで診断しません", "partial"),
                _option("許す", "承諾書がこの診断を許しています", "full"),
            ],
        ),
        _question(
            "contract",
            "⑥ 顧客との契約で確かめた項目をすべて選んでください（AI サービスでの処理の了解は必須です）",
            "契約の確認",
            [
                _option("AI サービスでの処理", "対象のコード・結果を AI サービス（Claude Code の提供元）で処理してよい（必須）", "ai"),
                _option("個人データの取り決め", "個人データの取り決めがある、または個人データを扱わない", "personal"),
                _option("返却・削除の取り決め", "契約終了時の返却・削除の取り決めがある", "return"),
            ],
            multi=True,
        ),
    ]


def approve_questions(plan_doc, run_id, with_customer, run_doc=None, scope_doc=None, extra=()):
    local = isinstance(plan_doc.get("dynamic"), dict) and plan_doc["dynamic"]["class"] == "local"
    approval = _question("approval", approval_text(plan_doc, run_doc, scope_doc, extra), "実行の承認", _approval_option_texts(plan_doc, run_id, local))
    consent_input = (run_doc or {}).get("consent_input") if isinstance(run_doc, dict) else None
    return (customer_questions(consent_input) if with_customer else []) + [approval]


RERUN_LABELS = {
    "remote_changed": "リモートの変更",
    "remote_unknown": "リモートを読めない",
    "config_changed": "対象の Claude 設定の変更",
    "consent_expired": "承諾の期限切れ",
    "consent_not_started": "承諾の開始前",
    "answers_expired": "動的環境の回答の期限切れ",
}


def rerun_question(diffs, run_id):
    """前回からの差分の確認の 1 問（rerun の呼び出しと、Cowork・確認中の ① の呼び出しの 2 問目。差分が無ければ None）"""
    if not diffs:
        return None
    shown = "・".join(sorted(set(RERUN_LABELS.get(diff["kind"], diff["kind"]) for diff in diffs)))
    return _question(
        "rerun",
        "前回の実行から次の差分があります: %s。確かめたうえで続けますか" % shown,
        "前回との差分",
        [
            _option("中止", "診断を始めません", "abort"),
            _option("差分を確かめて続行（%s）" % _suffix(run_id), "差分を確かめました。続けて実行の承認に進みます", "continue"),
        ],
    )


def rerun_questions(diffs, run_id, acceptance=None):
    """再実行の 1 回（差分の確認と、受容ファイルの新しい・変わった受容の確認。どちらか片方だけのこともある）"""
    questions = []
    rerun = rerun_question(diffs, run_id)
    if rerun is not None:
        questions.append(rerun)
    if acceptance is not None:
        questions.append(acceptance)
    return questions


def env_questions(draft, run_id):
    host = draft["host"]
    questions = [
        _question(
            "admin",
            "① 自社の担当者が、%s の OS・Web サーバの設定を自分で変更できますか%s" % (host, env_destination_text(draft)),
            "設定の変更",
            [
                _option("できない・分からない", "動的確認をしません（環境を登録しません）", "no_or_unknown"),
                _option("一部だけ", "関与する層を次に確かめます", "partial"),
                _option("できる（%s）" % _suffix(run_id), "自社の担当者が設定を変更できます", "yes"),
            ],
        ),
        _question(
            "condition",
            "② この環境は、本番データの複製を含まず、実在の外部連携先に接続せず、本番とデータ・認証情報を共有していませんか",
            "環境の条件",
            [
                _option("分からない", "本番相当として扱い、動的確認をしません", "unknown"),
                _option("いいえ（どれかに当たる）", "本番相当として扱い、動的確認をしません", "no"),
                _option("はい", "検証環境として扱います", "yes"),
            ],
        ),
    ]
    if draft["address_class"] == "global":
        questions.append(
            _question(
                "ownership",
                "④ 公開アドレスの所有確認の手段を選んでください（ドメインの管理の確認で、承諾の代わりではありません）",
                "所有確認",
                [
                    _option("受動的確認のみ", "トークンを置かず、受動的な確認だけを行います", "passive_only"),
                    _option("これから配置", "トークンを発行して置いてから確認します", "will_place"),
                    _option("トークン配置済み", "発行済みのトークンが置いてあります", "placed"),
                ],
            )
        )
    return questions


# 第三者が関与する層の種類（関与する層の 2 問目の選択肢。前段の層〔managed_saas_edge〕は 1 問目で 1 つ選ばせる）
THIRD_PARTY_LAYERS = ("outsourced_ops", "partner_group")


def layers_questions():
    """関与する層（① が「一部だけ」の環境。LD-95 の (1)）。各 3 択以内（AC-30）に「無い」の明示の選択肢を置くため 2 問に分ける。
    最も判定に効く前段の層（非再現を修正の証拠にしない）は、複数選択の区切りに頼らない 1 つ選ぶ問にする。何も選ばない・
    自由記入・「無い」とほかを同時に選んだ答えは「分からない」として、関与するものとして記録する（layer_choice）"""
    return [
        _question(
            "edge",
            "関与する層 1: この環境の前段に、事業者が管理する層（マネージド・SaaS・WAF・CDN）がありますか（ある・分からないときは、非再現を修正の証拠にしません）",
            "前段の層",
            [
                _option("分からない", "前段の層があるものとして扱います（非再現を修正の証拠にしません）", "unknown"),
                _option("ある", "事業者が管理する層が前段にあります（非再現を修正の証拠にしません）", "yes"),
                _option("無い", "事業者が管理する層を通らずに、配信元に直接届きます", "no"),
            ],
        ),
        _question(
            "layers",
            "関与する層 2: 第三者が関与する層をすべて選んでください（第三者が関与する層は、その管理者の承諾か事業者のポリシーの許可範囲が要ります。何も選ばないときは、分からないとして両方が関与するものと扱います）",
            "第三者の層",
            [
                _option("運用委託", "運用を委託している事業者が関与します", "outsourced_ops"),
                _option("取引先・グループ会社の環境", "取引先・グループ会社の環境が関与します", "partner_group"),
                _option("関与する第三者は無い", "自社だけが管理している環境です", "none"),
            ],
            multi=True,
        ),
    ]


def layer_choice(answers):
    """関与する層の 2 問の答え → (層の種類の並び〔LAYER_KINDS の順〕, edge_present, 分からないとして扱った問の見出し)。
    1 問目は「ある」「無い」以外（分からない・自由記入・答えなし）を前段の層ありとし、2 問目は「無い」だけを選んだときだけ
    第三者なしとする（何も選ばない・自由記入・「無い」とほかの同時の選択は、両方の種類ありとする）"""
    unknown = []
    edge = _single(answers, "edge", "unknown")
    if edge not in ("yes", "no"):
        edge = "unknown"
        unknown.append("前段の層")
    item = answers.get("layers") or {"codes": [], "other": False}
    codes = list(item["codes"])
    if codes == ["none"] and not item["other"]:
        third = []
    elif codes and "none" not in codes and not item["other"]:
        third = [kind for kind in THIRD_PARTY_LAYERS if kind in codes]
    else:
        third = list(THIRD_PARTY_LAYERS)
        unknown.append("第三者の層")
    kinds = (["managed_saas_edge"] if edge != "no" else []) + third
    return [kind for kind in scope_guard.LAYER_KINDS if kind in kinds], edge != "no", unknown


def retest_questions(plan_doc, run_id, ask_target, run_doc=None, scope_doc=None):
    """retest の質問（① 再確認の対象〔変種があるとき〕・計画の承認）。本文は計画の body（2 行目に要求の群ごとの経路・
    パラメータ・確認のクラス・件数〔plan.content_line〕）。変種の選択肢には、その変種の計画（承認が結び付く計画ダイジェスト
    の計画）の要求の件数を出し、① を出すときの承認の件数は「最大」と書く（選んだ変種の分だけを送るため）"""
    questions = []
    dynamic = plan_doc["dynamic"]
    if ask_target and plan_doc["variants"]:
        options = [_option("中止", "再確認をしません", "abort")]
        for index, variant in enumerate(plan_doc["variants"][: MAX_OPTIONS - 1]):
            count = common.variant_plan(plan_doc, variant)["dynamic"]["count"]
            options.append(_option(variant["label"][:60], "指摘 %d 件を再確認します（要求 %d 件）" % (len(variant["finding_ids"]), count), "variant:%d" % index))
        if len(options) >= 2:
            questions.append(_question("target", "① 再確認する対象を選んでください（既定は最新の報告の未解消すべて）", "再確認の対象", options))
    host = netpolicy.parse_url(dynamic["requests"][0]["url"]).host
    declaration = " " + LOCAL_DECLARATION if dynamic["class"] == "local" else ""
    narrowed = bool(questions)
    questions.append(
        _question(
            "approval",
            approval_text(plan_doc, run_doc, scope_doc),
            "計画の承認",
            [
                _option("実施しない", "動的確認をしません（静的の再検査は続けます）", "abort"),
                _option(
                    "実施（%s へ GET/HEAD %s%d 件・%s）" % (host, "最大 " if narrowed else "", dynamic["count"], _suffix(run_id)),
                    "計画のとおり GET と HEAD だけを送ります（%s最長 %d 秒。STOP ファイルで止められます）。この承認は記録で、権限の証明ではありません。%s"
                    % ("① で選んだ対象の要求だけ。" if narrowed else "", dynamic["deadline_s"], declaration),
                    "run",
                ),
            ],
        )
    )
    return questions


# ---- 発行の記録 ----


def ask_tmp_path(deps, run_id, step):
    return os.path.join(paths.tmp_dir(deps, run_id), "ask-%s.json" % step)


def issue(deps, run_id, step, built, plan_hash=None):
    questions = [item[0] for item in built]
    record = {
        "schema": ASK_SCHEMA,
        "run_id": run_id,
        "step": step,
        "questions": questions,
        # 問の正規形の SHA-256（AskUserQuestion の記録のフックと同じ関数。LD-86 の (4)）
        "question_hash": askbind.questions_sha256(questions),
        "plan_hash": plan_hash,
        "issued_at": common.now_iso(deps),
        "used_at": None,
        "question_ids": [item[1] for item in built],
        "option_codes": [item[2] for item in built],
        "answer": None,
    }
    errors = schema.validate(record, ASK_SPEC)
    if errors:
        raise BBError("質問の形が違います: " + errors[0], exit_code=1)
    roots = paths.roots(deps)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    safe_io.write_json(ask_tmp_path(deps, run_id, step), record, roots)
    common.log_event(deps, run_id, "question_issued", {"step": step, "question_hash": record["question_hash"], "plan_hash": plan_hash})
    return record


def discard_previous(deps, run_id, step, state):
    """同じ step の質問を出し直す前に、前の発行への未使用の回答の記録を使用済み（中止）にする（LD-95 の (5)。窓を開いた
    実行だけ）。捨てた記録の tool_use_id の並び"""
    if not window_opened(state):
        return []
    try:
        previous = load_issued(deps, run_id, step)
    except BBError:
        previous = None
    if previous is None:
        return []
    skew, _retry = common.boundary_tolerance(state)
    discarded = askbind.discard(
        deps, state.get("session_id"), previous["question_hash"], previous["issued_at"], window_confirmed_at(state), run_id, step, skew
    )
    if discarded:
        common.log_event(
            deps, run_id, "answer_discarded", {"step": step, "question_hash": previous["question_hash"], "tool_use_ids": discarded, "reason": "reissued"}
        )
    return discarded


def mark_provisional_issued(deps, run_id, state, built):
    """確認中の最初の質問を発行する前に、state の provisional_issued（問のハッシュと時刻）を書く（12 の 3.2.2 の 4。発行の記録を
    書けなくても 2 回目を出させない向き。書けなければ発行しない）"""
    questions = [item[0] for item in built]
    state["provisional_issued"] = {"question_sha256": askbind.questions_sha256(questions), "issued_at": common.now_iso(deps)}
    common.save_state(deps, run_id, state)


def _issue(deps, run_id, step, state, built, plan_hash=None):
    """質問を発行して ask make の封筒を返す（出し直しのときは、前の発行への未使用の回答を捨てた旨を display に出す）。
    確認中で最初の質問の前なら、先に provisional_issued を書く"""
    discarded = discard_previous(deps, run_id, step, state)
    if common.provisional_stage(state) == common.PROVISIONAL_FRESH:
        mark_provisional_issued(deps, run_id, state, built)
    record = issue(deps, run_id, step, built, plan_hash)
    return _ask_envelope(deps, run_id, step, record, display=[DISCARDED_LINE % len(discarded)] if discarded else ())


def provisional_refusal(cmd, run_id, stage, step):
    """確認中の止め（2 回目の質問・最初の問の外の回答・照らし直しに落ちた後。MODE_UNDETERMINED。12 の 3.2.2 の 4・6）"""
    line = PROVISIONAL_LINES.get(stage, PROVISIONAL_LINES["issued"])
    return common.stop_envelope(cmd, run_id, "MODE_UNDETERMINED", impact=PROVISIONAL_IMPACT, display=[line], data={"step": step, "provisional": stage})


def load_issued(deps, run_id, step):
    path = ask_tmp_path(deps, run_id, step)
    try:
        record = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=1024 * 1024, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("発行した質問の記録が読めません", exit_code=12)
    if record is None:
        return None
    if schema.validate(record, ASK_SPEC) or record["run_id"] != run_id or record["step"] != step:
        raise BBError("発行した質問の記録の形が違います", exit_code=12)
    try:
        digest = askbind.questions_sha256(record["questions"])
    except askbind.AskShapeError:
        digest = None
    if digest != record["question_hash"]:
        raise BBError("発行した質問の記録が書き換えられています", exit_code=12)
    return record


def flush_records(deps, run_id, loc):
    """回答を記録した質問を対象フォルダの runs/{run_id}/ask-{step}.json に写す（対象フォルダが決まってから）"""
    if loc is None:
        return 0
    count = 0
    for step in STEPS:
        try:
            record = load_issued(deps, run_id, step)
        except BBError:
            continue
        if record is None or record["used_at"] is None:
            continue
        common.write_record(deps, loc, common.run_rel(run_id, "ask-%s.json" % step), record)
        count += 1
    return count


def _ask_envelope(deps, run_id, step, record, display=()):
    entry = common.entry_spelling(deps, run_id)
    name = "answer-%s.json" % step
    answer_path = safe_io.to_slash(common.inbox_path(deps, run_id, name))
    template = {"schema": ANSWER_SCHEMA, "question_hash": record["question_hash"], "answers": [
        {"index": index, "selected": [], "other": None} for index in range(len(record["questions"]))
    ]}
    data = {
        "step": step,
        "ask": {"questions": record["questions"]},
        "question_hash": record["question_hash"],
        "plan_hash": record["plan_hash"],
        "answer_inbox": answer_path,
        "answer_template": template,
    }
    next_steps = [
        output.ask_next(),
        output.write_next(answer_path),
        output.bash_next(entry, "ask record --run %s --step %s --inbox %s" % (run_id, step, name)),
    ]
    return output.envelope("ask make", run_id, 0, display=list(display), next_=next_steps, data=data)


def _no_question(cmd, run_id, display, reason_codes=(), data=None, next_=()):
    payload = {"ask": None}
    payload.update(data or {})
    return output.envelope(cmd, run_id, 0, reasons=list(reason_codes), display=list(display), next_=list(next_), data=payload)


def _customer_dynamic_display(state):
    """顧客の資産の動的環境の場面の display。retest は固定文 FT-M.customer と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素
    （LD-76 の (1)。宛先を求めず、登録もしない）。retest の外（登録の段を通らない）は固定文だけ"""
    if state.get("mode") == "retest":
        return consent_mod.customer_dynamic_lines()
    return [fixedtext.get("FT-M.customer")]


# ---- 状況の材料 ----


def _pending_asset(run_doc):
    asset = run_doc.get("asset") if isinstance(run_doc.get("asset"), dict) else {}
    return asset.get("class")


def _acceptance_key(value):
    return isinstance(value, str) and 0 < len(value) <= 128 and all(ch.isalnum() or ch in "-_.:" for ch in value)


def acceptance_material(deps, run_id):
    """受容・誤検知の提案ファイルの確かめる候補（acceptance check〔B21〕が tmp/acceptance-check.json に書く）。
    (High 以上の新しい受容の候補〔3 件まで〕, High 未満の新しい受容の鍵, 3 件を超えた数)"""
    doc, _digest, _why = common.read_tmp_json(deps, run_id, ACCEPTANCE_CHECK_FILE, max_bytes=4 * 1024 * 1024)
    if not isinstance(doc, dict) or doc.get("run_id") != run_id:
        return [], [], 0
    candidates = []
    for item in doc.get("candidates") if isinstance(doc.get("candidates"), list) else []:
        if (
            isinstance(item, dict)
            and _acceptance_key(item.get("key"))
            and isinstance(item.get("label"), str)
            and item["label"]
            and isinstance(item.get("description"), str)
            and item["description"]
            and item["key"] not in [seen["key"] for seen in candidates]
        ):
            candidates.append(item)
    lower = []
    for key in doc.get("lower") if isinstance(doc.get("lower"), list) else []:
        if _acceptance_key(key) and key not in lower and key not in [item["key"] for item in candidates]:
            lower.append(key)
    overflow = doc.get("overflow") if isinstance(doc.get("overflow"), int) and not isinstance(doc.get("overflow"), bool) else 0
    overflow = max(0, overflow) + max(0, len(candidates) - MAX_ACCEPTANCE)
    return candidates[:MAX_ACCEPTANCE], lower, overflow


def _acceptance_question_for(deps, run_id):
    candidates, lower, _overflow = acceptance_material(deps, run_id)
    return acceptance_question(candidates, lower)


def write_acceptance_answer(deps, run_id, mode, question_hash=None, answers=None):
    """受容の確認の答え（tmp/acceptance-answer.json。B21 がもう一度呼ばれたときに読んで正本に写す）。
    非対話は質問を出さず、全件を未確認の受容として書く（LD-13）。確かめる候補が無ければ書かない"""
    candidates, lower, overflow = acceptance_material(deps, run_id)
    keys = [item["key"] for item in candidates]
    if not keys and not lower:
        return None
    confirmed = []
    if mode == "interactive" and answers is not None and "acceptance" in answers:
        codes = answers["acceptance"]["codes"]
        confirmed = [key for key in keys if "accept:" + key in codes]
        if "lower_all" in codes:
            confirmed.extend(lower)
    doc = {
        "schema": "bb.acceptance-answer/1",
        "run_id": run_id,
        "mode": mode,
        "question_hash": question_hash,
        "confirmed": confirmed,
        "unconfirmed": [key for key in keys + lower if key not in confirmed],
        "overflow": overflow,
        "at": common.now_iso(deps),
    }
    roots = paths.roots(deps)
    safe_io.write_json(os.path.join(paths.tmp_dir(deps, run_id), ACCEPTANCE_ANSWER_FILE), doc, roots)
    return doc


def _customer_consent_state(deps, loc, run_doc, today):
    """(記録した承諾が開始の条件を満たすか, この実行の入力要求の結果)"""
    consent_doc, _status = consent_mod.load_consent(deps, loc)
    recorded_ok = consent_doc is not None and not consent_mod.gate_codes("customer", consent_doc, today, "static")
    consent_input = run_doc.get("consent_input")
    if not (isinstance(consent_input, dict) and consent_input.get("kind") == "customer"):
        consent_input = None
    return recorded_ok, consent_input, consent_doc


# ---- B11 ask make ----


def make(deps, run_id, step):
    cmd = "ask make"
    state = common.load_state(deps, run_id)
    common.require_target(state)
    if step in consent_mod.SCOPE_CHANGE_STEPS:
        refused = consent_mod.scope_change_refusal(cmd, run_id, state)
        if refused is not None:
            return refused
    if not common.may_ask(state):
        stage = common.provisional_stage(state)
        if stage is not None:
            # 確認中の 2 回目の質問・照らし直しに落ちた後（12 の 3.2.2 の 4・6）
            return provisional_refusal(cmd, run_id, stage, step)
        attended = common.attended_value(state)
        code = common.non_interactive_code(attended)
        # 非対話は受容を確かめず、新しい・変わった受容は未確認の受容のまま（LD-13）
        acceptance = write_acceptance_answer(deps, run_id, "non_interactive")
        return _no_question(cmd, run_id, ["非対話のため質問を出しません（承認が要る処理は行いません）"], [code], {"step": step, "acceptance": acceptance})
    run_doc = common.load_run_doc(deps, run_id)
    # 対象の登録を先に作る（実行記録に質問の発行を残すため。顧客と分かったら承諾の入力の後に customers/ へ移す）
    common.location(deps, state, create=bool(state.get("data_root")))
    scope_doc, _status, loc = scope_guard.load_scope(deps, state)
    today = common.today(deps)
    if step == "asset":
        remote, remote_status = scope_guard.current_remote(deps, state)
        rerun = None
        if scope_doc is not None and common.rebind_required(state, deps) and state.get("mode") == "audit":
            # Cowork と確認中は、登録した範囲を使う前に ① を求めるので、前回からの差分の問を ① の呼び出しに入れる（K1。質問の回数の上限の内）
            rerun = rerun_question(scope_guard.rerun_pending(deps, state, run_doc), run_id)
        built = asset_questions(
            state, run_id, remote, _acceptance_question_for(deps, run_id), unreadable=remote_status == "unavailable", rerun=rerun
        )
        return _issue(deps, run_id, step, state, built)
    if step == "rerun":
        consent_doc, _cs = consent_mod.load_consent(deps, loc)
        diffs = scope_guard.scope_diffs(deps, state, scope_doc, consent_doc, today) if scope_doc else []
        built = rerun_questions(diffs, run_id, _acceptance_question_for(deps, run_id))
        if not built:
            return _no_question(cmd, run_id, ["前回からの差分も、確かめる受容もありません（質問を出しません）"], data={"step": step})
        return _issue(deps, run_id, step, state, built)
    if step in ("approve", "retest"):
        plan_doc, plan_status, loc = plan_mod.load_plan(deps, state, run_id)
        if plan_doc is None:
            raise BBError("計画がありません（plan make の後に呼んでください）", exit_code=1)
        asset_class = _pending_asset(run_doc) or (scope_doc["asset_class"] if scope_doc else None)
        if step == "retest":
            if plan_doc["dynamic"] is None:
                return _no_question(cmd, run_id, ["動的確認の計画が無いため、計画の承認の質問を出しません（静的の再検査は続けます）"], data={"step": step})
            args = state.get("args") if isinstance(state.get("args"), dict) else {}
            ask_target = not args.get("finding_ids") and not args.get("report_id")
            built = retest_questions(plan_doc, run_id, ask_target, run_doc, scope_doc)
            return _issue(deps, run_id, step, state, built, plan_doc["plan_hash"])
        cowork = common.is_cowork(state, deps)
        if cowork:
            # K1: Cowork の ② は、この実行で結び付いた ① の区分だけで作る（登録簿の区分に戻らない。LD-126 の (2)）
            asset = bound_asset(deps, state, run_doc)
            if asset is None:
                return common.stop_envelope(cmd, run_id, "ASSET_CLASS_UNKNOWN", display=[COWORK_ASSET_LINE], data={"step": step})
            asset_class = asset["class"]
        pending = scope_guard.rerun_pending(deps, state, run_doc)
        if pending:
            # 再実行で差分があるときは ② の前に rerun の 1 問を答えてもらう（B07 の next が承諾の入力を先にしたときも抜けない）
            entry = common.entry_spelling(deps, run_id)
            return _no_question(
                cmd,
                run_id,
                ["前回からの差分の確認がまだです。先に差分の質問に答えてください"],
                data={"step": step, "rerun_required": sorted(set(diff["kind"] for diff in pending))},
                next_=[output.bash_next(entry, "ask make --run %s --step rerun" % run_id)],
            )
        with_customer = False
        consent_input = consent_doc = None
        if asset_class == "customer":
            recorded_ok, consent_input, consent_doc = _customer_consent_state(deps, loc, run_doc, today)
            if not recorded_ok and consent_input is None:
                # 承諾の入力は対象を読む前の範囲の確定の段だけで受け付ける（LD-85）。ここで入力要求に戻さない
                return common.stop_envelope(cmd, run_id, "CONSENT_MISSING", display=["顧客の承諾の記録がありません"])
            # この実行で承諾を入力し直したとき（更新）は、記録が有効でも ③⑤⑥ を聞いて新しい承諾を記録する
            with_customer = consent_input is not None or not recorded_ok
        extra = ()
        if cowork:
            extra, stopped = cowork_approval_parts(cmd, deps, run_id, asset_class, consent_doc, consent_input)
            if stopped is not None:
                return stopped
        built = approve_questions(plan_doc, run_id, with_customer, run_doc, scope_doc, extra)
        return _issue(deps, run_id, step, state, built, plan_doc["plan_hash"])
    if step == "env":
        asset_class = _pending_asset(run_doc) or (scope_doc["asset_class"] if scope_doc else None)
        if asset_class == "customer":
            return _no_question(cmd, run_id, _customer_dynamic_display(state), [consent_mod.CUSTOMER_DYNAMIC_CODE], {"step": step})
        if scope_doc is None:
            raise BBError("範囲が未登録です（ask make --step asset の後に呼んでください）", exit_code=1)
        draft = run_doc.get("env_draft") if isinstance(run_doc.get("env_draft"), dict) else None
        if draft is None or draft.get("registered"):
            path = safe_io.to_slash(common.inbox_path(deps, run_id, ENV_URL_INPUT))
            entry = common.entry_spelling(deps, run_id)
            next_steps = [output.write_next(path), output.bash_next(entry, "ask record --run %s --step env --inbox %s" % (run_id, ENV_URL_INPUT))]
            return _no_question(cmd, run_id, list(ENV_URL_TEMPLATE), data={"step": step, "need_input": True, "inbox": path, "template": list(ENV_URL_TEMPLATE)}, next_=next_steps)
        return _issue(deps, run_id, step, state, env_questions(draft, run_id))
    if step == "layers":
        draft = run_doc.get("env_draft") if isinstance(run_doc.get("env_draft"), dict) else None
        if draft is None or not draft.get("env_id"):
            raise BBError("関与する層を確かめる動的環境がありません（ask record --step env の後に呼んでください）", exit_code=1)
        return _issue(deps, run_id, step, state, layers_questions())
    raise common.UsageError("未知の step")


# ---- 回答の照合 ----


def read_answer(deps, run_id, inbox_name, record):
    """回答を読んで照合し、(問の ID → {符号の列, 選んだ label, 選んだ description, Other の有無}, 読んだ回答の JSON) を返す"""
    data = common.read_inbox_bytes(deps, run_id, inbox_name, max_bytes=ANSWER_MAX_BYTES)
    try:
        answer = jsonio.loads(data)
    except jsonio.JsonError:
        raise AnswerInvalid("JSON として読めません")
    if schema.validate(answer, ANSWER_SPEC):
        raise AnswerInvalid("回答の形が違います")
    if answer["question_hash"] != record["question_hash"]:
        raise AnswerInvalid("発行した質問と question_hash が違います")
    if record["used_at"] is not None:
        raise AnswerInvalid("この質問の回答は記録済みです（使い回しはできません）")
    indexes = sorted(item["index"] for item in answer["answers"])
    if indexes != list(range(len(record["questions"]))):
        raise AnswerInvalid("問ごとにちょうど 1 つの回答が要ります")
    result = {}
    for item in answer["answers"]:
        question = record["questions"][item["index"]]
        labels = [option["label"] for option in question["options"]]
        if len(set(item["selected"])) != len(item["selected"]):
            raise AnswerInvalid("同じ選択肢が 2 回あります")
        if not question["multiSelect"] and len(item["selected"]) > 1:
            raise AnswerInvalid("1 つだけ選ぶ問で複数を選んでいます")
        for label in item["selected"]:
            if label not in labels:
                raise AnswerInvalid("発行していない選択肢です")
        other = item["other"] is not None and item["other"].strip() != ""
        positions = [labels.index(label) for label in item["selected"]]
        codes = [record["option_codes"][item["index"]][position] for position in positions]
        result[record["question_ids"][item["index"]]] = {
            "codes": [] if (other and not question["multiSelect"]) else codes,
            "labels": list(item["selected"]),
            "descriptions": [question["options"][position]["description"] for position in positions],
            "other": other,
        }
    return result, answer


def window_opened(state):
    """その実行で窓を開いたか（B03 が state.hook を confirmed にした。回答の記録はこのときだけ書かれる）"""
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    return hook.get("status") == "confirmed"


def window_confirmed_at(state):
    """窓の確認の時刻（B03 が state.hook.at に書いた値。回答の記録はこれより前のものを数えない。LD-95 の (4)）"""
    hook = state.get("hook") if isinstance(state.get("hook"), dict) else {}
    return hook.get("at")


def bind_answer(deps, run_id, state, record, answer):
    """inbox の回答を AskUserQuestion の回答の記録に結び付ける（LD-86 の (3)(5)）。(結び付けの記録, 止めた封筒か None)。
    窓を開いていない実行は結び付けられないので {"answer_binding": "none"}。照らす session_id は実行の状態から取る"""
    if not window_opened(state):
        return {"answer_binding": "none"}, None
    by_index = dict((item["index"], item) for item in answer["answers"])
    try:
        expected = [
            askbind.selection_item(question, by_index[index]["selected"], by_index[index]["other"]) for index, question in enumerate(record["questions"])
        ]
    except (askbind.AskShapeError, KeyError):
        raise AnswerInvalid("回答を問に結び付けられません")
    # 分かれた形は、境界をまたぐ記録の時計の幅と読み直しの上限を置く（LD-117 の (3)(4)。CLI・Code の面は 0）
    skew, retry = common.boundary_tolerance(state)
    doc, why = askbind.bind(
        deps, state.get("session_id"), record["question_hash"], record["issued_at"], window_confirmed_at(state), expected, run_id, record["step"],
        skew_s=skew, retry_ms=retry,
    )
    if doc is None:
        stopped = common.stop_envelope(
            "ask record", run_id, "ANSWER_NOT_BOUND", display=[BINDING_TEXT[why]], data={"step": record["step"], "binding": why}
        )
        return None, stopped
    return {"answer_binding": "hook", "tool_use_id": doc["tool_use_id"], "source": doc["source"]}, None


def _single(answers, qid, default):
    """1 つだけ選ぶ問の符号（未選択・Other は default = 安全側）"""
    item = answers.get(qid)
    if not item or not item["codes"]:
        return default
    return item["codes"][0]


def _mark_used(deps, run_id, record, answers, binding):
    """発行の記録を使用済みにし、回答と結び付け（answer_binding: hook〔tool_use_id・source〕か none）を発行の記録と実行記録に残す"""
    record = dict(record)
    now = common.now_iso(deps)
    record["used_at"] = now
    record["answer"] = {
        "recorded_at": now,
        "items": [
            {"question_id": qid, "labels": item["labels"], "descriptions": item["descriptions"], "other_given": item["other"]}
            for qid, item in sorted(answers.items())
        ],
        "binding": dict(binding),
    }
    roots = paths.roots(deps)
    safe_io.write_json(ask_tmp_path(deps, run_id, record["step"]), record, roots)
    event = {"step": record["step"], "question_hash": record["question_hash"], "choices": record["answer"]["items"]}
    event.update(binding)
    common.log_event(deps, run_id, "answer_recorded", event)
    return record


# ---- B12 ask record（場面ごと）----


def _abort(cmd, run_id, deps, display, impact=None, next_rest=None):
    """中止（終了コード 0・NOT_APPROVED・承認を記録しない）。impact を渡すと、NOT_APPROVED の停止の 3 要素（stop）も付ける
    （同じ時刻の中止。stop が None にならないようにする）。next は既定で session end。retest の計画の承認の中止は
    next_rest に静的の再検査の命令（B23）を渡す（LD-58 の (1)）"""
    entry = common.entry_spelling(deps, run_id)
    data = {"approved": False}
    stop = None
    lines = list(display)
    if impact is not None:
        stop = reasons.book().stop("NOT_APPROVED", impact=impact)
        lines += reasons.display_lines(stop)
    rest = next_rest or "session end --run " + run_id
    return output.envelope(cmd, run_id, 0, stop=stop, reasons=["NOT_APPROVED"], display=lines, next_=[output.bash_next(entry, rest)], data=data)


def _record_acceptance(deps, run_id, record, answers):
    """受容の確認の問に答えたら答えを書き、B21 に正本へ写してもらう next を返す（問が無ければ (None, [])）"""
    if "acceptance" not in answers:
        return None, []
    doc = write_acceptance_answer(deps, run_id, "interactive", record["question_hash"], answers)
    if doc is None:
        return None, []
    entry = common.entry_spelling(deps, run_id)
    return doc, [output.bash_next(entry, "acceptance check --run " + run_id)]


def _asset_gate(deps, run_id, state, code):
    """開始前の検査（B05）が区分ごとに出した判定（tmp/preflight.json の by_asset）。B05 の時点では区分が未定なので、
    ① の回答の区分で止めるかをここで決める（D19: 顧客 × 対話 × cwd が対象の配下 × 対象の .claude/ などあり → CWD_IN_TARGET）"""
    preflight = plan_mod.preflight_material(deps, run_id)
    by_asset = preflight.get("by_asset") if isinstance(preflight.get("by_asset"), dict) else {}
    gate = by_asset.get(code) if isinstance(by_asset.get(code), dict) else None
    if gate is None or gate.get("start") is not False:
        return None
    book = reasons.book()
    stop_code = gate.get("stop_code")
    if not isinstance(stop_code, str) or not book.is_known(stop_code):
        stop_code = "CWD_IN_TARGET"
    others = [item for item in (gate.get("codes") or []) if isinstance(item, str) and book.is_known(item) and item != stop_code]
    next_extra = None
    if stop_code in ("CWD_IN_TARGET", "TARGET_CONFIG_CHANGED", "TARGET_ENV_OVERRIDE"):
        next_extra = '起動の手順: 別のフォルダで claude を起動し、/bug-bounty:audit target="%s" を実行する' % state.get("target_realpath")
    display = ["この区分では開始前の検査の条件を満たさないため、診断しません"]
    display.extend(item for item in (gate.get("warnings") or []) if isinstance(item, str))
    return common.stop_envelope("ask record", run_id, stop_code, others=others, next_extra=next_extra, display=display)


def record_asset(deps, run_id, state, run_doc, record, answers):
    cmd = "ask record"
    code = _single(answers, "asset_class", "unknown")
    if code not in ("self", "customer"):
        return common.stop_envelope(cmd, run_id, "ASSET_CLASS_UNKNOWN", display=["対象の区分が自社・自身でも承諾済みの顧客でもないため、診断しません"])
    rerun = "rerun" in record["question_ids"]
    if rerun and _single(answers, "rerun", "abort") != "continue":
        # Cowork・確認中の ① の呼び出しに入れた前回からの差分の問（K1）
        return _abort(cmd, run_id, deps, ["差分の確認が得られなかったため、始めません"])
    if code == "customer" and common.is_cowork(state, deps):
        # Cowork の顧客の資産は、対象の中に Claude Code の設定の物が 1 つでもあれば始めない（LD-126 の (3)。数え切れないを含む）
        count, shown, complete = target_config_material(deps, run_id)
        stopped = customer_config_stop(cmd, run_id, count, shown, complete)
        if stopped is not None:
            return stopped
    stopped = _asset_gate(deps, run_id, state, code)
    if stopped is not None:
        return stopped
    acceptance, acceptance_next = _record_acceptance(deps, run_id, record, answers)
    labels = answers["asset_class"]["labels"]
    binding = (record.get("answer") or {}).get("binding") or {}
    # 結び付けの印（K1 の ② が、この実行で結び付いた ① かを使用済みの印で照らす）
    run_doc["asset"] = {
        "class": code,
        "at": common.now_iso(deps),
        "label": labels[0] if labels else None,
        "binding": binding.get("answer_binding"),
        "tool_use_id": binding.get("tool_use_id"),
    }
    if rerun:
        run_doc["notes"]["rerun_confirmed_at"] = common.now_iso(deps)
    common.save_run_doc(deps, run_id, run_doc)
    entry = common.entry_spelling(deps, run_id)
    data = {"asset_class": code, "acceptance": acceptance}
    if code == "customer":
        today = common.today(deps)
        loc = common.location(deps, state)
        recorded_ok, _consent_input, _doc = _customer_consent_state(deps, loc, run_doc, today)
        scope_doc, _status, _loc = scope_guard.load_scope(deps, state, loc)
        if recorded_ok and scope_doc is not None and scope_doc["asset_class"] == "customer":
            flush_records(deps, run_id, loc)
            return output.envelope(cmd, run_id, 0, display=["区分: 受託開発先の顧客（記録済みの承諾を使います）"], next_=acceptance_next, data=data)
        next_steps = acceptance_next + [output.bash_next(entry, "consent template --run " + run_id)]
        return output.envelope(cmd, run_id, 0, display=["区分: 受託開発先の顧客。承諾の記録の入力に進みます"], next_=next_steps, data=data)
    loc = common.location(deps, state, asset_class="self", create=True)
    scope_doc, _status, loc = scope_guard.load_scope(deps, state, loc)
    remote, _remote_status = scope_guard.current_remote(deps, state)
    if scope_doc is None:
        scope_doc = scope_guard.new_scope(deps, state, "self", None, remote)
    else:
        scope_doc["asset_class"] = "self"
        scope_doc["customer"] = None
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    flush_records(deps, run_id, loc)
    data["target_dir"] = loc.target_dir
    return output.envelope(cmd, run_id, 0, display=["区分: 自分または自社の資産"], next_=acceptance_next, data=data)


def _customer_codes(answers):
    """③⑤⑥ の回答 → (承諾者, 範囲, 契約の選択, 開始しない理由コード)"""
    approver = _single(answers, "approver", "unknown")
    coverage = _single(answers, "coverage", "unknown")
    contract = answers.get("contract") or {"codes": [], "other": False}
    selected = set(code for code in contract["codes"])
    codes = []
    if approver not in ("access_admin", "delegate"):
        codes.append("CONSENT_MISSING")
    if coverage == "partial":
        codes.append("CONSENT_SCOPE")
    if "ai" not in selected:
        codes.append("AI_PROCESSING_UNCONFIRMED")
    if coverage != "full":
        codes.append("CONTRACT_UNCONFIRMED")
    return approver, coverage, selected, reasons.book().sort(codes)


def _preflight_baseline(deps, run_id):
    doc = plan_mod.preflight_material(deps, run_id)
    baseline = doc.get("baseline") if isinstance(doc.get("baseline"), dict) else None
    if doc.get("cwd_in_target") is not True or baseline is None:
        return None
    if not schema.matches(schema.SHA256, baseline.get("sha256")) or not jsonio.is_time(baseline.get("computed_at")):
        return None
    pathlist = baseline.get("paths")
    if not isinstance(pathlist, list) or not all(isinstance(item, str) and item for item in pathlist):
        return None
    result = {"sha256": baseline["sha256"], "paths": list(pathlist)[:10000], "computed_at": baseline["computed_at"]}
    files = baseline.get("files")
    if isinstance(files, dict) and files and all(
        isinstance(name, str) and name and schema.matches(schema.SHA256, digest) for name, digest in files.items()
    ):
        # パスごとの正規化したハッシュ（非対話で一致しないとき、変わったパスの名前だけを出すのに B05 が使う）
        result["files"] = dict(files)
    return result


def _allowed_actions(env_class_value):
    """承諾の記録の許可された行為（確認クラスのうち、その環境で使えるもの）"""
    try:
        from core import knowledge

        doc = knowledge.load("dynamic-classes")
        items = knowledge.items("dynamic-classes", doc)
    except BBError:
        return []
    out = []
    for item in items:
        class_id = knowledge.field("dynamic-classes", item, "class_id")
        allowed = knowledge.field("dynamic-classes", item, "env_allowed") or []
        if isinstance(class_id, str) and env_class_value in allowed and not knowledge.field("dynamic-classes", item, "static_only"):
            out.append(class_id)
    return sorted(out)[:64]


def _write_approval(deps, run_id, loc, plan_doc, plan_hash, record, choice_label, local):
    now = deps.now()
    approval = {
        "schema": "bb.approval/1",
        "run_id": run_id,
        "plan_hash": plan_hash,
        "question_hash": record["question_hash"],
        "choice": choice_label,
        "created_at": jsonio.iso_utc(now),
        "expires_at": jsonio.iso_utc(now + timedelta(seconds=scope_guard.APPROVAL_TTL_S)),
        "used_at": None,
        "permission_mode": common.permission_mode(deps, run_id),
        "local_declaration": bool(local),
    }
    if schema.validate(approval, scope_guard.APPROVAL_SPEC):
        raise BBError("承認の記録の形が違います", exit_code=1)
    common.write_registered(deps, loc, common.run_rel(run_id, "approval.json"), "approval", approval, run_id)
    common.log_event(
        deps,
        run_id,
        "approval_recorded",
        {"plan_hash": plan_hash, "question_hash": record["question_hash"], "choice": choice_label, "permission_mode": approval["permission_mode"]},
    )
    return approval


def _plan_fresh(deps, plan_doc):
    try:
        created = jsonio.parse_iso_utc(plan_doc["created_at"])
    except jsonio.JsonError:
        return False
    return 0 <= (deps.now() - created).total_seconds() <= scope_guard.APPROVAL_TTL_S


def _after_plan(deps, plan_doc):
    """今が計画の作成より後か。承認の記録は計画より後に作られたものだけが有効なので（check_approval・run_permission）、
    計画の作成と同じ時刻（ミリ秒まで同じ）以前には書かない。時刻は記録と同じミリ秒の形にそろえて比べる"""
    try:
        return jsonio.parse_iso_utc(jsonio.iso_utc(deps.now())) > jsonio.parse_iso_utc(plan_doc["created_at"])
    except (KeyError, jsonio.JsonError):
        return False


def _declare_local(deps, run_id, scope_doc, plan_doc, description):
    dynamic = plan_doc.get("dynamic")
    if not isinstance(dynamic, dict) or dynamic["class"] != "local":
        return False
    env = scope_guard.env_by_id(scope_doc, dynamic["env_id"])
    if env is None:
        return False
    env["local_declaration"] = {"at": common.now_iso(deps), "run_id": run_id, "choice_sha256": jsonio.sha256_hex(description)}
    return True


def _record_env_consent(deps, run_id, loc, run_doc, scope_doc, plan_doc):
    """この実行で入力した検証環境の承諾（自身・自社）を承認のときに記録する"""
    consent_input = run_doc.get("consent_input")
    if not (isinstance(consent_input, dict) and consent_input.get("kind") == "env") or scope_doc["asset_class"] not in ("self", "company"):
        return False
    klass = (plan_doc.get("dynamic") or {}).get("class") or "staging"
    record = consent_mod.env_record(deps, run_id, consent_input, scope_doc["asset_class"], _allowed_actions(klass))
    consent_mod.save_consent(deps, loc, record, run_id)
    return True


def record_approve(deps, run_id, state, run_doc, record, answers):
    cmd = "ask record"
    plan_doc, _status, loc = plan_mod.load_plan(deps, state, run_id)
    if plan_doc is None or plan_doc["plan_hash"] != record["plan_hash"]:
        return _abort(cmd, run_id, deps, [RESTART_PLAN_CHANGED])
    if scope_guard.rerun_pending(deps, state, run_doc):
        return _abort(cmd, run_id, deps, ["前回からの差分の確認（rerun の質問）に答えていないため、承認を記録しません。" + RESTART])
    if common.is_cowork(state, deps):
        # K1: この実行で結び付いた ① の区分と今の記録の要点が、結び付いた承認の問の文と一致するときだけ記録する（LD-126 の (2)）
        problem = cowork_points_problem(deps, state, run_doc, record, plan_doc, loc, common.today(deps))
        if problem is not None:
            return _abort(cmd, run_id, deps, [problem])
    choice = _single(answers, "approval", "abort")
    item = answers.get("approval")
    today = common.today(deps)
    scope_doc, _scope_status, loc = scope_guard.load_scope(deps, state, loc)
    asset_class = _pending_asset(run_doc) or (scope_doc["asset_class"] if scope_doc else None)
    customer_doc = None
    if asset_class == "customer" and "approver" in answers:
        approver, coverage, selected, codes = _customer_codes(answers)
        if codes:
            return common.stop_envelope(cmd, run_id, codes[0], others=codes[1:], display=["顧客の承諾の確認が開始の条件を満たしません（記録しません）"])
        consent_input = run_doc.get("consent_input")
        if not (isinstance(consent_input, dict) and consent_input.get("kind") == "customer"):
            return common.stop_envelope(cmd, run_id, "CONSENT_MISSING", display=["承諾の記録の入力がありません"])
        customer_doc = consent_mod.customer_record(deps, run_id, consent_input, approver, coverage, selected)
    if choice == "abort":
        return _abort(cmd, run_id, deps, ["実施の承認が得られなかったため、始めません"])
    if not _after_plan(deps, plan_doc):
        # 承認は計画の作成より後に作られた新しいものだけが有効（check_approval・run_permission と同じ扱い）。書く前に止める
        return _abort(cmd, run_id, deps, [RESTART_SAME_TIME], impact=SAME_TIME_IMPACT)
    if isinstance(plan_doc.get("dynamic"), dict) and not _plan_fresh(deps, plan_doc):
        return _abort(cmd, run_id, deps, [RESTART_PLAN_STALE % scope_guard.APPROVAL_TTL_S])
    if customer_doc is not None:
        loc = common.location(deps, state, asset_class="customer", customer_name=customer_doc["customer"]["name"], create=True)
        consent_mod.save_consent(deps, loc, customer_doc, run_id)
    elif asset_class == "customer":
        consent_doc, _cs = consent_mod.load_consent(deps, loc)
        codes = consent_mod.gate_codes("customer", consent_doc, today, "static")
        if codes:
            return common.stop_envelope(cmd, run_id, codes[0], others=codes[1:], display=["記録した顧客の承諾が開始の条件を満たしません"])
        customer_doc = consent_doc
    scope_doc, _scope_status, loc = scope_guard.load_scope(deps, state, loc)
    remote, remote_status = scope_guard.current_remote(deps, state)
    if scope_doc is None:
        if asset_class == "customer":
            block = scope_guard.customer_block(customer_doc["customer"]["name"])
            scope_doc = scope_guard.new_scope(deps, state, "customer", block, remote)
        else:
            scope_doc = scope_guard.new_scope(deps, state, asset_class, None, remote)
    elif asset_class == "customer" and customer_doc is not None:
        scope_doc["asset_class"] = "customer"
        scope_doc["customer"] = scope_guard.customer_block(customer_doc["customer"]["name"])
    if remote_status in ("ok", "none"):
        # 承認の時点のリモートを記録する（差分は rerun の質問で確かめ済み。非対話は B05 がこの値と比べる）
        scope_doc["target"]["remote"] = remote
    description = item["descriptions"][0] if item and item["descriptions"] else ""
    local = _declare_local(deps, run_id, scope_doc, plan_doc, description)
    env_consent = _record_env_consent(deps, run_id, loc, run_doc, scope_doc, plan_doc)
    approval = _write_approval(deps, run_id, loc, plan_doc, plan_doc["plan_hash"], record, item["labels"][0], local)
    now = common.now_iso(deps)
    scope_doc["confirmed"] = {"run_id": run_id, "at": now, "approval_ref": common.run_rel(run_id, "approval.json")}
    if plan_doc["mode"] == "audit":
        if choice == "run_with_intel" and plan_doc["intel"]["query"]:
            scope_doc["intel_preapproval"] = {"destinations": list(plan_doc["intel"]["destinations"]), "approved_at": now, "run_id": run_id}
        else:
            scope_doc["intel_preapproval"] = None
    baseline = _preflight_baseline(deps, run_id) if asset_class in ("self", "company") else None
    if baseline is not None:
        baseline.update({"confirmed_at": now, "run_id": run_id})
        scope_doc["config_baseline"] = baseline
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    flush_records(deps, run_id, loc)
    display = ["承認を記録しました（%s）" % item["labels"][0]]
    if baseline is not None:
        display.append("対象の Claude 設定の基準を記録しました（非対話はこの基準と一致するときだけ続行します）")
    if customer_doc is not None:
        names = consent_mod.contract_warnings(customer_doc)
        if names:
            display.append(consent_mod.warning_line(names))
    data = {
        "approved": True,
        "choice": choice,
        "plan_hash": approval["plan_hash"],
        "expires_at": approval["expires_at"],
        "intel_preapproval": scope_doc["intel_preapproval"] is not None,
        "config_baseline_recorded": baseline is not None,
        "local_declaration": local,
        "env_consent_recorded": env_consent,
        "target_dir": loc.target_dir,
    }
    return output.envelope(cmd, run_id, 0, display=display, data=data)


def record_rerun(deps, run_id, state, run_doc, record, answers):
    """再実行の 1 回の回答（差分の確認があれば続行か中止、受容の確認があれば採用した受容を B21 に渡す）"""
    if "rerun" in record["question_ids"]:
        if _single(answers, "rerun", "abort") != "continue":
            return _abort("ask record", run_id, deps, ["差分の確認が得られなかったため、始めません"])
        run_doc["notes"]["rerun_confirmed_at"] = common.now_iso(deps)
        common.save_run_doc(deps, run_id, run_doc)
    acceptance, acceptance_next = _record_acceptance(deps, run_id, record, answers)
    flush_records(deps, run_id, common.location(deps, state))
    display = ["前回との差分を確かめました。実行の承認に進みます"] if "rerun" in record["question_ids"] else []
    if acceptance is not None:
        display.append("受容の確認を記録しました（採用 %d 件・未確認 %d 件）" % (len(acceptance["confirmed"]), len(acceptance["unconfirmed"])))
    data = {"confirmed": "rerun" in record["question_ids"], "acceptance": acceptance}
    return output.envelope("ask record", run_id, 0, display=display, next_=acceptance_next, data=data)


def record_retest(deps, run_id, state, run_doc, record, answers):
    """retest の ① 対象・② 計画の承認の回答。② の「実施しない」・承認の期限切れ（計画の作成から 600 秒）・同じ時刻は、
    動的確認だけをやめて next を静的の再検査（B23 retest version）にする（LD-58 の (1)）。① の「中止」（再確認をしない
    選択）と、計画・範囲が登録簿と食い違うときは session end"""
    cmd = "ask record"
    static_next = "retest version --run " + run_id
    plan_doc, _status, loc = plan_mod.load_plan(deps, state, run_id)
    if plan_doc is None or plan_doc["plan_hash"] != record["plan_hash"] or plan_doc["dynamic"] is None:
        return _abort(cmd, run_id, deps, [RESTART_PLAN_CHANGED])
    plan_hash = plan_doc["plan_hash"]
    if "target" in answers:
        target = _single(answers, "target", "abort")
        if target == "abort":
            return _abort(cmd, run_id, deps, ["再確認の対象が選ばれなかったため、動的確認をしません"])
        plan_hash = plan_doc["variants"][int(target.split(":", 1)[1])]["plan_hash"]
    if _single(answers, "approval", "abort") != "run":
        return _abort(cmd, run_id, deps, ["計画の承認が得られなかったため、動的確認をしません（静的の再検査は続けます）"], next_rest=static_next)
    if not _after_plan(deps, plan_doc):
        return _abort(cmd, run_id, deps, [RESTART_SAME_TIME, RETEST_CONTINUE], impact=SAME_TIME_IMPACT_RETEST, next_rest=static_next)
    if not _plan_fresh(deps, plan_doc):
        return _abort(cmd, run_id, deps, [RESTART_PLAN_STALE % scope_guard.APPROVAL_TTL_S, RETEST_CONTINUE], next_rest=static_next)
    scope_doc, _scope_status, loc = scope_guard.load_scope(deps, state, loc)
    if scope_doc is None:
        return _abort(cmd, run_id, deps, ["範囲が登録簿と一致しないため、承認を記録しません。" + RESTART])
    item = answers["approval"]
    local = _declare_local(deps, run_id, scope_doc, plan_doc, item["descriptions"][0])
    env_consent = _record_env_consent(deps, run_id, loc, run_doc, scope_doc, plan_doc)
    approval = _write_approval(deps, run_id, loc, plan_doc, plan_hash, record, item["labels"][0], local)
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    flush_records(deps, run_id, loc)
    data = {"approved": True, "plan_hash": plan_hash, "expires_at": approval["expires_at"], "local_declaration": local, "env_consent_recorded": env_consent}
    return output.envelope(cmd, run_id, 0, display=["計画の承認を記録しました（%s）" % item["labels"][0]], data=data)


# ---- 動的環境の登録 ----


def parse_env_input(text):
    """env-url.txt の返事（URL・本番のホスト・許可するアドレスの範囲・版の取り方）。見出しの無い 1 行は URL とみなす。
    版の取り方は見出しの後ろの文字列のまま返す（確かめるのは parse_version_source）"""
    values = {"url": None, "production_hosts": [], "cidrs": [], "version_source": None}
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    for line in lines:
        if line.lower().startswith(("http://", "https://")):
            # 見出しの無い URL の行（スキームのコロンを見出しの区切りと取り違えない）
            if values["url"] is None:
                values["url"] = line
            continue
        cut = [line.find(colon) for colon in (":", "：") if colon in line]
        if not cut:
            continue
        head = line[: min(cut)].strip()
        value = line[min(cut) + 1 :].strip()
        if head.startswith("検証環境の URL") or head.upper() == "URL":
            values["url"] = value
        elif head.startswith("本番のホスト"):
            values["production_hosts"] = [item.strip().lower() for item in value.replace("、", ",").split(",") if item.strip()]
        elif head.startswith("許可するアドレスの範囲"):
            values["cidrs"] = [item.strip() for item in value.replace("、", ",").split(",") if item.strip()]
        elif head.startswith(VERSION_HEADING):
            values["version_source"] = value
    return values


def version_source_problem(source):
    """登録する version_source の検査（問題の ID。None なら合格）。読む側と同じ規則: header の名前は token の文字・
    path の経路は手掛かりの route の規則（judge の version_request が要求を作れる形）・正規表現は 200 文字以内で読めて、
    送信路（probe の safe_version_pattern）が使える形。入力から作ったものと、登録の途中の下書きの両方に使う"""
    if not isinstance(source, dict) or sorted(source) != ["kind", "name", "pattern"]:
        return "incomplete"
    kind, name, pattern = source["kind"], source["name"], source["pattern"]
    if not all(isinstance(value, str) and value for value in (kind, name, pattern)):
        return "incomplete"
    if kind not in VERSION_KINDS:
        return "kind"
    if kind == "header":
        if not VERSION_HEADER.fullmatch(name) or name != name.lower():
            return "header_name"
        if any(word in name for word in VERSION_HEADER_DENY):
            return "header_sensitive"
    elif len(name) > VERSION_ROUTE_MAX or not schema.matches(VERSION_ROUTE, name) or any(part in (".", "..") for part in name.split("/")):
        return "route"
    if len(pattern) > VERSION_PATTERN_MAX:
        return "pattern_length"
    if any(unicodedata.category(char) in ("Cc", "Cf") for char in pattern):
        return "pattern_chars"
    try:
        re.compile(pattern)
    except (re.error, OverflowError, RecursionError, ValueError):
        return "pattern_syntax"
    if _VERSION_QUANTIFIED_GROUP.search(pattern) or len(_VERSION_QUANTIFIER.findall(pattern)) > VERSION_QUANTIFIERS_MAX:
        return "pattern_slow"
    return None


def parse_version_source(text):
    """版の取り方の欄（「種類 名前 正規表現」）。(version_source か None, 問題の ID か None)。欄が無い・空は (None, None)
    （登録しない。版の確認は申告のみ）。種類と応答ヘッダの名前は小文字にする（ヘッダの名前は token の文字を確かめてから）"""
    if text is None or not text.strip():
        return None, None
    parts = text.strip().split(None, 2)
    if len(parts) < 3:
        return None, "incomplete"
    kind, name, pattern = parts[0].lower(), parts[1], parts[2]
    if kind == "header" and VERSION_HEADER.fullmatch(name):
        name = name.lower()
    source = {"kind": kind, "name": name, "pattern": pattern}
    problem = version_source_problem(source)
    return (None, problem) if problem else (source, None)


def _version_line(source):
    """登録した版の取り方の表示の 1 行（正規表現は出さない。表示の秘匿の検査で形が変わることがあるため）"""
    if source["kind"] == "header":
        return "版の取り方を登録しました: 応答ヘッダ %s の値から版の識別子を取り出します" % source["name"]
    return "版の取り方を登録しました: 経路 %s の応答の本文の先頭から版の識別子を取り出します" % source["name"]


def _env_from_target(env_id, target, cidrs, today, version_source=None):
    if scope_guard.is_loopback_host(target):
        if target.host_kind == "name":
            loopback = ["127.0.0.0/8", "::1/128"]
        else:
            loopback = ["127.0.0.0/8"] if ":" not in target.address else ["::1/128"]
        klass, cidrs, consent_ref = "local", loopback, None
    else:
        klass, consent_ref = "staging", "consent.json"
    return {
        "env_id": env_id,
        "class": klass,
        "base_urls": [target.url],
        "allow": {"hosts": [target.host], "cidrs": list(cidrs), "ports": [target.port]},
        "local_declaration": None,
        "condition": None,
        "admin_can_change": None,
        "layers": [],
        "edge_present": None,
        "ownership": None,
        "version_source": dict(version_source) if version_source else None,
        "consent_ref": consent_ref,
        "answers_valid_until": (today + timedelta(days=scope_guard.ANSWERS_VALID_DAYS)).isoformat(),
    }


def cowork_local_refusal(cmd, run_id):
    """Cowork の local の動的環境の登録の拒否（OUT_OF_RELEASE_SCOPE の細目 cowork_local。終了コード 0 で、登録しない）"""
    stop = reasons.book().stop(RELEASE_SCOPE_CODE, impact=COWORK_LOCAL_IMPACT, detail=COWORK_LOCAL, next_extra=COWORK_LOCAL_NEXT)
    display = [COWORK_LOCAL_LINE] + reasons.display_lines(stop)
    return _no_question(cmd, run_id, display, [RELEASE_SCOPE_CODE], {"registered": False, "detail": COWORK_LOCAL})


def record_env_input(deps, run_id, state, run_doc, inbox_name):
    cmd = "ask record"
    scope_doc, _status, loc = scope_guard.load_scope(deps, state)
    if scope_doc is None:
        raise BBError("範囲が未登録です（ask make --step asset の後に呼んでください）", exit_code=1)
    if scope_doc["asset_class"] == "customer":
        return _no_question(cmd, run_id, _customer_dynamic_display(state), [consent_mod.CUSTOMER_DYNAMIC_CODE])
    text = common.decode_text(common.read_inbox_bytes(deps, run_id, inbox_name))
    values = parse_env_input(text or "")
    try:
        target = netpolicy.parse_url(values["url"])
    except netpolicy.UrlRejected as exc:
        return _no_question(cmd, run_id, ["宛先の URL を使えません（%s）。登録しません" % exc.detail], ["OUT_OF_SCOPE"], {"registered": False})
    if target.query:
        return _no_question(cmd, run_id, ["宛先の URL にクエリは書けません。登録しません"], ["OUT_OF_SCOPE"], {"registered": False})
    if scope_guard.is_loopback_host(target) and common.is_cowork(state, deps):
        # U12・LD-119 の (1): 仮想マシンの 127.0.0.1 は端末の上の検証環境ではないので、Cowork では local を登録しない（何も書かない）
        return cowork_local_refusal(cmd, run_id)
    production = list(scope_doc["production_hosts"])
    for host in values["production_hosts"]:
        if netpolicy.host_entry_problem(host, wildcard=True) is not None:
            return _no_question(cmd, run_id, ["本番のホストの書き方が違います: " + host[:60]], ["OUT_OF_SCOPE"], {"registered": False})
        if host not in production:
            production.append(host)
    if netpolicy.production_match(target, production):
        return _no_question(cmd, run_id, [fixedtext.get("FT-M.production")], ["PROD_UNSUPPORTED"], {"registered": False})
    cidrs = []
    for cidr in values["cidrs"]:
        if netpolicy.cidr_problem(cidr) is not None:
            return _no_question(cmd, run_id, ["許可するアドレスの範囲を使えません（広すぎる・形が違う）: " + cidr[:60]], ["OUT_OF_SCOPE"], {"registered": False})
        cidrs.append(cidr)
    if target.host_kind != "name" and not cidrs:
        cidrs = ["%s/%d" % (target.address, 32 if ":" not in target.address else 128)]
    version_source, problem = parse_version_source(values["version_source"])
    if problem is not None:
        display = ["版の取り方を使えません（%s）。登録しません" % VERSION_PROBLEMS[problem]]
        return _no_question(cmd, run_id, display, ["VERSION_UNVERIFIED"], {"registered": False, "version_source_problem": problem})
    today = common.today(deps)
    scope_doc["production_hosts"] = production
    if scope_guard.is_loopback_host(target):
        env = _env_from_target(scope_guard.next_env_id(scope_doc), target, [], today, version_source)
        # 問を経ずに登録するので、窓を開いた実行でも回答の結び付けの無い登録（LD-98 の (7)。承認の問の文に印を出す）
        env["registered_unbound"] = True
        scope_doc["environments"].append(env)
        scope_guard.save_scope(deps, loc, scope_doc, run_id)
        run_doc["env_draft"] = {"env_id": env["env_id"], "registered": True, "host": target.host, "address_class": "loopback"}
        common.save_run_doc(deps, run_id, run_doc)
        display = ["ローカルの動的環境を登録しました: %s（質問はありません。初回の計画の承認で、端末上のプロセスであることを申告します）" % target.url]
        if version_source is not None:
            display.append(_version_line(version_source))
        data = {"registered": True, "env_id": env["env_id"], "class": "local", "version_source": env["version_source"]}
        return output.envelope(cmd, run_id, 0, display=display, data=data)
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    probe_env = _env_from_target("e0", target, cidrs, today)
    draft = {
        "registered": False,
        "url": target.url,
        "host": target.host,
        "port": target.port,
        "cidrs": cidrs,
        "address_class": scope_guard.address_class_of(probe_env),
        "version_source": version_source,
        "at": common.now_iso(deps),
    }
    if draft["address_class"] == "invalid":
        return _no_question(cmd, run_id, ["宛先のアドレスの区分を決められません（予約・特殊用途のアドレス）。登録しません"], ["OUT_OF_SCOPE"], {"registered": False})
    run_doc["env_draft"] = draft
    common.save_run_doc(deps, run_id, run_doc)
    entry = common.entry_spelling(deps, run_id)
    next_steps = [output.bash_next(entry, "ask make --run %s --step env" % run_id)]
    return output.envelope(cmd, run_id, 0, display=["宛先を受け付けました: %s。登録の質問に進みます" % target.url], next_=next_steps, data={"registered": False, "draft": draft})


def record_env(deps, run_id, state, run_doc, record, answers):
    cmd = "ask record"
    draft = run_doc.get("env_draft") if isinstance(run_doc.get("env_draft"), dict) else None
    scope_doc, _status, loc = scope_guard.load_scope(deps, state)
    if draft is None or draft.get("registered") or scope_doc is None:
        raise BBError("登録の途中の動的環境がありません（env-url.txt の入力から始めてください）", exit_code=1)
    admin = _single(answers, "admin", "no_or_unknown")
    condition = _single(answers, "condition", "unknown")
    ownership = _single(answers, "ownership", "passive_only") if "ownership" in answers else None
    if condition not in ("yes", "no", "unknown"):
        condition = "unanswered"
    if admin == "no_or_unknown":
        run_doc["env_draft"] = None
        common.save_run_doc(deps, run_id, run_doc)
        flush_records(deps, run_id, loc)
        return _no_question(cmd, run_id, ["自社の担当者が設定を変更できない・分からないため、動的環境を登録しません"], ["NO_ENV"], {"registered": False})
    today = common.today(deps)
    target = netpolicy.parse_url(draft["url"])
    # 下書きの版の取り方は入力の時点で確かめたもの。書き換えられて規則に合わなければ登録しない
    version_source = draft.get("version_source")
    if version_source is not None and version_source_problem(version_source) is not None:
        raise BBError("登録の途中の動的環境の版の取り方の形が違います（env-url.txt の入力から始めてください）", exit_code=1)
    env = _env_from_target(scope_guard.next_env_id(scope_doc), target, draft["cidrs"], today, version_source)
    env["condition"] = {"answer": condition, "at": common.now_iso(deps)}
    env["admin_can_change"] = admin
    env["registered_unbound"] = not window_opened(state)
    if ownership is not None:
        env["ownership"] = {"method": "well_known" if ownership in ("will_place", "placed") else "passive_only", "token": None, "verified_at": None}
    scope_doc["environments"].append(env)
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    draft.update({"registered": True, "env_id": env["env_id"], "admin_can_change": admin, "layers": [], "layers_pending": admin == "partial"})
    run_doc["env_draft"] = draft
    common.save_run_doc(deps, run_id, run_doc)
    flush_records(deps, run_id, loc)
    entry = common.entry_spelling(deps, run_id)
    display = ["動的環境を登録しました: %s（%s）" % (env["env_id"], target.url)]
    if env["version_source"] is not None:
        display.append(_version_line(env["version_source"]))
    item_codes = []
    production = scope_guard.env_class(env) == "production"
    if production:
        # 0.1.0 は本番相当に送らないので、承諾の雛形と所有確認のトークンを求めない（LD-58 の (2)）
        display.append("環境の条件が「はい」でないため、本番相当として扱い、動的確認をしません")
        display.append(fixedtext.get("FT-M.production"))
        item_codes.append("PROD_UNSUPPORTED")
    next_steps = []
    if admin == "partial":
        next_steps.append(output.bash_next(entry, "ask make --run %s --step layers" % run_id))
    elif not production:
        next_steps.append(output.bash_next(entry, "consent template --run " + run_id))
    if ownership == "will_place" and not production:
        next_steps.append(output.bash_next(entry, "scope token --run %s --env %s" % (run_id, env["env_id"])))
    data = {"registered": True, "env_id": env["env_id"], "class": scope_guard.env_class(env), "version_source": env["version_source"]}
    return output.envelope(cmd, run_id, 0, reasons=item_codes, display=display, next_=next_steps, data=data)


def record_layers(deps, run_id, state, run_doc, record, answers):
    draft = run_doc.get("env_draft") if isinstance(run_doc.get("env_draft"), dict) else None
    scope_doc, _status, loc = scope_guard.load_scope(deps, state)
    env = scope_guard.env_by_id(scope_doc, draft.get("env_id")) if draft and scope_doc else None
    if env is None:
        raise BBError("関与する層を記録する動的環境がありません", exit_code=1)
    selected, edge_present, unknown = layer_choice(answers)
    env["layers"] = [{"kind": kind} for kind in selected]
    env["edge_present"] = edge_present
    scope_guard.save_scope(deps, loc, scope_doc, run_id)
    draft.update({"registered": True, "layers": selected, "layers_pending": False})
    run_doc["env_draft"] = draft
    common.save_run_doc(deps, run_id, run_doc)
    flush_records(deps, run_id, loc)
    entry = common.entry_spelling(deps, run_id)
    display = ["関与する層を記録しました（%d 件）" % len(selected)]
    if unknown:
        display.append("分からない・答えの無い層（%s）は、関与するものとして記録しました" % "・".join(unknown))
    if scope_guard.env_class(env) == "production":
        # 本番相当の環境は承諾の雛形を求めない（LD-58 の (2)。record_env と同じ）
        display.append(fixedtext.get("FT-M.production"))
        return output.envelope("ask record", run_id, 0, reasons=["PROD_UNSUPPORTED"], display=display, data={"layers": selected})
    next_steps = [output.bash_next(entry, "consent template --run " + run_id)]
    return output.envelope("ask record", run_id, 0, display=display, next_=next_steps, data={"layers": selected})


# ---- B12 ask record ----


def record(deps, run_id, step, inbox_name):
    cmd = "ask record"
    state = common.load_state(deps, run_id)
    common.require_target(state)
    if step in consent_mod.SCOPE_CHANGE_STEPS:
        refused = consent_mod.scope_change_refusal(cmd, run_id, state)
        if refused is not None:
            return refused
    env_input = step == "env" and inbox_name.endswith(".txt")
    stage = common.provisional_stage(state)
    attended = common.attended_value(state)
    if attended != "interactive":
        if stage is None:
            code = common.non_interactive_code(attended)
            acceptance = write_acceptance_answer(deps, run_id, "non_interactive")
            return _no_question(cmd, run_id, ["非対話のため回答を記録しません"], [code], {"step": step, "acceptance": acceptance})
        # 確認中: 最初の問の回答（結び付けて上げる）と、最初の質問の前の宛先の入力（質問ではない）だけを受ける（12 の 3.2.2 の 5）
        if not (stage == common.PROVISIONAL_ISSUED or (stage == common.PROVISIONAL_FRESH and env_input)):
            return provisional_refusal(cmd, run_id, stage, step)
    run_doc = common.load_run_doc(deps, run_id)
    if env_input:
        return record_env_input(deps, run_id, state, run_doc, inbox_name)
    issued = load_issued(deps, run_id, step)
    if issued is None:
        raise AnswerInvalid("この step の質問を発行していません（ask make の後に呼んでください）")
    promoting = attended != "interactive"
    if promoting and (state.get("provisional_issued") or {}).get("question_sha256") != issued["question_hash"]:
        return provisional_refusal(cmd, run_id, stage, step)
    answers, answer = read_answer(deps, run_id, inbox_name, issued)
    # 利用者の回答の記録と結び付けてから使用済みにする（結び付かなければ何も書かずに止める。LD-86 の (3)）
    binding, stopped = bind_answer(deps, run_id, state, issued, answer)
    if stopped is not None:
        return stopped
    if promoting:
        # 確認中の最初の回答がフックの記録と結び付いたら、回答を記録する前に対話（attended_bound）に上げる（LD-113 の (3)）
        promoted = None
        if binding.get("answer_binding") == "hook":
            promoted = common.promote(deps, run_id, state, binding["tool_use_id"], issued["question_hash"], step)
        if promoted is None:
            return provisional_refusal(cmd, run_id, stage, step)
        state = promoted
        common.log_event(deps, run_id, "attended_bound", {"step": step, "question_hash": issued["question_hash"], "tool_use_id": binding["tool_use_id"]})
    issued = _mark_used(deps, run_id, issued, answers, binding)
    if step == "asset":
        return record_asset(deps, run_id, state, run_doc, issued, answers)
    if step == "approve":
        return record_approve(deps, run_id, state, run_doc, issued, answers)
    if step == "rerun":
        return record_rerun(deps, run_id, state, run_doc, issued, answers)
    if step == "retest":
        return record_retest(deps, run_id, state, run_doc, issued, answers)
    if step == "env":
        return record_env(deps, run_id, state, run_doc, issued, answers)
    return record_layers(deps, run_id, state, run_doc, issued, answers)


# ---- 入口（entry/dispatch の module_main が呼ぶ）----


def main(argv, deps=None):
    """B11 `ask make --run <R> --step <S>`・B12 `ask record --run <R> --step <S> --inbox <I>`"""
    deps = deps_mod.ensure(deps)
    argv = list(argv)
    if argv[:2] == ["ask", "make"]:
        values = common.parse_argv(argv, ["ask", "make"], [("--run", schema.RUN_ID), ("--step", schema.STEP)])
        return output.emit(make(deps, values["--run"], values["--step"]))
    if argv[:2] == ["ask", "record"]:
        values = common.parse_argv(argv, ["ask", "record"], [("--run", schema.RUN_ID), ("--step", schema.STEP), ("--inbox", schema.INBOX_NAME)])
        return output.emit(record(deps, values["--run"], values["--step"], values["--inbox"]))
    raise common.UsageError("ask make / ask record の形")
