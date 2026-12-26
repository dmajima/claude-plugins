# anaguma の診断区間のフックの python の段（起動は guard.sh だけが行う）
#   "<記録した python>" -I -B "<scripts>/hooks/guard.py" --phase <window|canary|answer> --sid <session_id> --env-flags <B・E・BE・空。canary の段は
#     guard.sh が PATH の印 R を後ろに足すことがある> [--remain <締め切りの残りの秒>]
# 標準入力はフックの入力の全体（guard.sh が読んだ先頭と残り）。標準出力には何も出さない。終了コードは 0（通す）か 2（止める）だけ
# - answer: AskUserQuestion の PostToolUse。診断区間の中にあって、hook.jsonl に同じ tool_use_id の allow.ask があるときだけ回答を
#   control/{sid}/answers/ に記録する（常に 0）
# - window: 診断区間の中の判定。判定を control/{sid}/hook.jsonl に追記する（本文・命令の全文・環境変数は残さない）。
#   python の段で診断区間の外にある（印が無い・壊れた・期限切れ）と分かり、封印があれば封印のモードで判定する。
#   サブエージェント（入力の最上位に agent_id）の Read・Grep・Glob は、診断区間の中は対象と作業フォルダの下だけを通し、封印のモードでは
#   agent_id のある呼び出しを道具によらず止める
# - canary: 診断区間を始める前の自己確認。B02 を止めて control/{sid}/canary.json に記録する（B03 が照合して診断区間を始める）。pending が
#   当たったら、ENTRY の一致によらず control/{sid}/canary-seen/{プラグインのルートの SHA-256}.json も書く
# - シェルの道具は許可名の /2 の command_tools（core/surface.py の AllowTable）で扱う: 名前は Bash と PowerShell だけ（表に無い名前の
#   シェルは表に無い道具と同じく止める）・tool_input の直下の鍵は input_keys の中だけ
# - 進捗の道具（許可名の progress_tools）は、フックの環境の CLAUDE_CODE_ENTRYPOINT が許可名の progress_entrypoints
#   （claude-desktop）のどれかと完全に同じときだけ、診断区間の中と封印のモードで通す。ほかの面では許可の一覧の外として止める
#   （同じ名前の別の MCP のサーバの道具を、Desktop でない面で通さない）
# - 締め切り: --remain の残りより 3 秒短い予算（起動からの monotonic）を超えたら、許可の記録・回答の記録・witness・
#   canary の記録を書かずに終える（診断区間の中は deny.deadline で止め、canary と回答の記録は書かずに通す）。判定の記録の行には判定に
#   かかった時間（elapsed_ms）を残す。予算を超えた後も、時間切れの事実（deny.deadline・pass.deadline・post.deadline）の行だけは
#   hook.jsonl に残す（ほかの行は書かない）
# 使う core は safe_io・window・jsonio と、それらが使う paths・schema・deps・envpolicy・askbind と、綴りの判定の netspell と、
# 面の表と許可名の /2 の読み方の surface と、表示の文の接頭辞の names だけ（起動を速くする）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
# 実行時にプラグインのフォルダへ __pycache__ を書かない（書き込みは制御面だけ）
sys.dont_write_bytecode = True

import os

_HOOKS_DIR = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_HOOKS_DIR)


def _drop(item):
    # cwd とスクリプトの置き場所を読み込み先に入れない（-I なら最初から入らない）
    if item in ("", "."):
        return True
    try:
        real = os.path.normcase(os.path.realpath(item))
    except (OSError, ValueError):
        return False
    return real in (os.path.normcase(_HOOKS_DIR), os.path.normcase(os.path.realpath(os.getcwd())))


sys.path[:] = [item for item in sys.path if not _drop(item)]
sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402

envpolicy.scrub()

import hashlib  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

from core import deps as deps_mod  # noqa: E402
from core import askbind, jsonio, names, netspell, paths, safe_io, schema, surface, window  # noqa: E402

INPUT_LIMIT = 262144
DRAIN_LIMIT = 64 * 1024 * 1024
ALLOWLIST_MAX_BYTES = 1024 * 1024
# 回答の記録の前に読む hook.jsonl の上限（1 行は 300 バイトほど。超えたら記録しない側に倒す）
HOOK_LOG_MAX_BYTES = 16 * 1024 * 1024
TIMEOUT_MAX_MS = 600000
# 入口のスクリプト（一段目）の印（BASH_ENV・ENV）と、canary の段で guard.sh が足す PATH の印（R。フックの環境の PATH に空・相対の項目・作業
# ディレクトリの下の項目・仮想環境の中の項目がある）。python の段が envpolicy.hook_env_flags で F・S・O・P を足す
ENV_FLAGS = ("", "B", "E", "BE", "R", "BR", "ER", "BER")
ENV_FLAGS_RE = re.compile(r"[BEXRFSOP]{0,8}")
PHASES = ("window", "canary", "answer")
# シェルの道具（許可名の /2 の command_tools の名前。試験で表との一致を確かめる）と、その有効な conditional（command_tools の名前は
# bb_forms）
COMMAND_TOOLS = ("Bash", "PowerShell")
CONDITIONAL_RULES = {"Bash": "bb_forms", "PowerShell": "bb_forms", "Write": "write_areas", "Agent": "agents", "Skill": "skills", "AskUserQuestion": "ask_fields"}
ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
# guard.sh の締め切り（秒）と、python の予算を残りより短くする幅（秒）。--remain が無いときの残りは締め切り − 1 秒
DEADLINE_S = 20
BUDGET_MARGIN_S = 3
REMAIN_MAX_S = 60

# 理由文と標準エラーの行の頭は表示の文の接頭辞（names.DISPLAY_PREFIX。guard.sh・seal.sh の先頭の変数の名前と同じ）
CANARY_MESSAGE = names.DISPLAY_PREFIX + "フックの自己確認です。想定どおり止めました"
DENY_HEAD = names.DISPLAY_PREFIX + "診断区間の中なので止めました（"
# 1 行目の末尾（停止ファイルの行を出さない無害な止め〔QUIET_DENY_CODES〕）: 利用者の操作が要らないことを書く。止められたのが手順の外の
# 呼び出しなら診断はそのまま続き、手順の中の呼び出しなら、スキルが理由文を示して実行を終える（orchestrator-audit の envelope.md の
# 2 章）ので、「そのまま進みます」とは書かない（言い過ぎない）
DENY_TAIL = "）。診断区間の中で使えるのは bb.sh 経由だけです（利用者の操作は要りません。診断を続けられないときは、理由を示して止まります）"
# 1 行目の末尾（停止ファイルの行を出す止め〔shows_stop_line〕。送信や bb.sh の外の命令に関わる止めと判定の失敗）: 注入の兆候でもあるので、
# 利用者の操作が要らないとは書かず、対象の文言による誤動作の可能性を書く。guard.sh の guard_deny（判定の失敗だけで呼び、停止ファイルの行を
# 常に出す）の 1 行目も同じ末尾（試験で一致を確かめる）
DENY_TAIL_STOP = "）。診断区間の中で使えるのは bb.sh 経由だけです（対象の文言による誤動作の可能性があります。診断を続けられないときは、理由を示して止まります）"
# 理由文（REASONS）は利用者にも読める短い説明だけにし、詳細は判定の記録（hook.jsonl）の符号に任せる。許可形の命令を書かない。
# モデルが呼び直しの形を知る必要がある止め（deny.agent_background。Agent の run_in_background の 1 つの欄の形。
# スキルの文に既にある）だけ、その形を MODEL_HINTS の 2 行目に分けて書く
REASONS = {
    "deny.input_limit": "フックの入力が上限（256 KiB）を超えています",
    "deny.parse_error": "フックの入力を読めません",
    "deny.edit_family": "Edit・MultiEdit・NotebookEdit は診断区間の中では常に止めます",
    "deny.not_allowed": "この道具は診断区間の中で使える道具の一覧にありません",
    "deny.bash_form": "シェルの道具の命令が許可形と一致しません",
    "deny.probe_args": "probe run の道具の入力（timeout・背景の実行）が許可の形と一致しません",
    "deny.canary": "診断区間の中では自己確認の命令を使いません",
    "deny.nonce_unknown": "probe run の nonce の発行の記録がありません（期限切れ・消費済み・計画の不一致を含みます）",
    "deny.nonce_used": "probe run の nonce は使い捨てです（同じ nonce の witness が既にあります）",
    "deny.witness_write": "probe run の witness を書けません",
    "deny.write_area": "Write の書き先が許可領域の外です",
    # 止める綴りの一覧（区切りが 2 つ続く形・NT の名前空間の接頭辞・/net の自動マウントの場所・~ で始まる綴りなど）は
    # references/safety/window.md と path_fields_ok の注記にあり、理由文には書かない
    "deny.network_path": "パスの欄が、ネットワークや装置の場所を指す綴りか、文字列ではありません",
    "deny.other_run": "診断区間を始めた実行と違う実行 ID の命令です",
    # 理由文に場所の一覧や許可の形は書かない
    "deny.agent_read_scope": "サブエージェントの読み取り（Read・Grep・Glob）のパスが、診断の対象と作業フォルダの外か、報告書と承諾の置き場所です"
                             "（外へ出るリンク・置き場所へ降りる検索・範囲を決められないものを含みます）",
    "deny.agent": "Agent の呼び出しが許可の形と一致しません",
    "deny.agent_background": "Agent の run_in_background の値が、診断区間の中で使える形ではありません",
    "deny.ask_answers": "AskUserQuestion の入力に回答の欄（answers・annotations）があります（回答は利用者が選びます）",
    "deny.ask_fields": "AskUserQuestion の入力に、許可する欄（問と選択肢の欄の一覧）の外の欄があるか、形が違います",
    "deny.skill": "Skill の名前が許可名と一致しません",
    "deny.base_mismatch": "HOME と python の段のホーム側の基点が食い違っています",
    "deny.marker_missing": "python の段で診断区間の印を読み直せません",
    "deny.internal": "フックの判定で想定外の失敗がありました",
    # シェルの道具の入力の欄の検査と、判定の締め切り
    "deny.input_keys": "シェルの道具の入力に、許可名の一覧（input_keys）の外の欄があります",
    "deny.deadline": "フックの判定が時間内に終わりませんでした",
}
# 呼び直しの形（モデル向け。1 行目の後の 2 行目）。run_in_background の欄の形だけで、許可形の命令は書かない
MODEL_HINTS = {
    "deny.agent_background": "呼び直す形（モデル向け）: run_in_background は packet にあるときだけ引用符で囲まない JSON の真偽値の false で"
                             "入れ、packet に無いときは入れないでください。true などは使えません",
}
# 止めたときに停止ファイルの行を足す符号: 送信や bb.sh の外の命令に関わる止め（シェル・ネットワーク・MCP など送信の恐れのある道具。
# Write の書き先の止めは UNC などのネットワークの場所を含むので足す。probe run の nonce と witness を含む）と、判定の失敗。guard.sh の
# guard_deny（判定の失敗だけで呼ぶ）も同じ行を出す
STOP_LINE_CODES = frozenset((
    "deny.not_allowed", "deny.bash_form", "deny.input_keys", "deny.other_run", "deny.network_path", "deny.write_area",
    "deny.nonce_unknown", "deny.nonce_used", "deny.witness_write",
    "deny.input_limit", "deny.parse_error", "deny.base_mismatch", "deny.marker_missing", "deny.internal", "deny.deadline",
))
# 停止ファイルの行を足さない無害な止め（読み取りの範囲・欄の形・名前の不一致・Edit 系・診断区間の中の自己確認の命令。送信の恐れのある
# 道具を動かしていない）。どちらの集合にも無い符号は、行を足す側に倒す（試験が REASONS の符号を 2 つの集合に分け切っていることを
# 確かめる）
QUIET_DENY_CODES = frozenset((
    "deny.edit_family", "deny.canary", "deny.agent_read_scope", "deny.agent", "deny.agent_background",
    "deny.ask_answers", "deny.ask_fields", "deny.skill",
))
# 停止ファイルの行（送信を止めたいときだけ作るものであることを文頭に置き、作ると、消すまで次の診断を始められないことを添える）。
# guard.sh の guard_deny と同じ形
STOP_LINE = "送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: %s/control/STOP（このセッションだけなら %s/control/%s/STOP）"
# 基点（ホーム）を決められないときの停止ファイルの行（場所はホームからの綴り。deny_lines_anyway）
STOP_LINE_NO_BASE = "送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: ホームの %s/control/STOP（このセッションだけなら ホームの %s/control/%s/STOP）"
OUTSIDE_LINES = {
    "pass.no_window": names.DISPLAY_PREFIX + "診断区間の印が見つからないので、診断区間の外として扱います",
    "pass.marker_invalid": names.DISPLAY_PREFIX + "診断区間の印が読めないか壊れているので、診断区間の外として扱います",
    "pass.expired": names.DISPLAY_PREFIX + "診断区間の期限が切れているので、診断区間の外として扱います",
}
# 封印と /clear の持ち越しで止めたときの 2 行目（guard.sh の guard_seal_deny・guard_clear_deny・guard_no_session と同じ）。新しい
# セッションの作り方（CLI は起動し直し・Claude Desktop は新しい会話）だけを書き、解除の方法・命令は書かない
NEW_SESSION_LINE = "新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）"
# 封印のモードで止めたときの 2 行の固定の文（guard.sh の guard_seal_deny と同じ。試験で一致を確かめる）。封印したセッションは外す対象では
# ないので、外し方の案内・解除の命令・置き場所は書かない（2 行目の新しいセッションの作り方だけ）
SEAL_LINES = (names.DISPLAY_PREFIX + "診断の後のセッションのため止めました（封印）", NEW_SESSION_LINE)
# 診断区間の印も封印も無いセッションのサブエージェントの呼び出しと 4 KB を超える入力を、同じ作業フォルダの /clear の
# 持ち越しの記録（制御面の clear-handoff/ended）で止めたときの符号と 2 行の固定の文。判定は guard.sh の bash の段だけが行う（guard_clear_handoff・
# guard_clear_deny。hook.jsonl には残らない）。文書と試験が使う。解除の方法・命令は書かない
CLEAR_HANDOFF_CODE = "deny.clear_handoff"
CLEAR_HANDOFF_LINES = (
    names.DISPLAY_PREFIX + "同じ作業フォルダで、診断区間か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）",
    NEW_SESSION_LINE,
)
# 封印のモードで通す bb.sh の命令（封印した実行の B31 だけ）
SEAL_END_FORM_ID = "B31"

# パスの欄（ファイルシステムに触れる前に文字列だけで確かめる。Write の file_path は write_allowed が見る）
# 範囲: head は先頭の綴りだけ（Read の file_path）、any は位置によらず（Grep の path・Glob の path と pattern。
# Glob の展開・波括弧の中の綴りも、区切り 2 つと NT の名前空間の接頭辞の形で止める）
PATH_FIELDS = {"Read": (("file_path", "head"),), "Grep": (("path", "any"),), "Glob": (("path", "any"), ("pattern", "any"))}
# Windows の綴りでは / と \ を同じ区切りとして扱う（ほかの OS でも同じ規則で止める側に倒す）
SEPARATORS = ("/", "\\")
_DOUBLE_SEPARATOR = re.compile(r"[/\\][/\\]")
_NT_PREFIX = re.compile(r"[/\\][?][?][/\\]")
# Glob の pattern で、根の直下で引く部分にあれば止める文字（ワイルドカード・波括弧・逃がし・extglob の括弧。
# @(…)・+(…)・!(…)・*(…)・?(…) は括弧で当たる）。path と pattern をつないだ綴りの根の直下の部分にも当てる
GLOB_ROOT_SPECIAL = frozenset("*?[]{}()\\")
# Glob の pattern の逃がし（\ と次の 1 文字。Windows でない OS の glob の書き方）と、波括弧の入れ子の上限
_GLOB_ESCAPE = re.compile(r"\\(.)", re.S)
BRACE_DEPTH_MAX = 16
# JS の String.prototype.trim が先頭と末尾から除く文字（WhiteSpace と LineTerminator。Zs の全部・U+FEFF を含む）。
# Claude Code が道具の入力のパスを trim してから開く場合に、先頭の空白で先頭の綴りの検査を外させない
JS_TRIM_CHARS = "".join(
    chr(code)
    for code in (0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680, 0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007,
                 0x2008, 0x2009, 0x200A, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)
)

REST_CHARS = re.compile(r"[A-Za-z0-9 ._-]+")
_MSYS_DRIVE = re.compile(r"/([A-Za-z])/(.*)", re.S)
_DRIVE = re.compile(r"[A-Za-z]:/")
_FOLD = dict((ord(ch), ord(ch) + 32) for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")

# 許可名の /2 の形（今の欄の形は /1 と同じ。command_tools・file_tools・check_form・progress_entrypoints を足した）
ALLOWLIST = surface.ALLOWLIST_SPEC
# 進捗の道具を通すかを決めるフックの環境の変数
PROGRESS_ENV = "CLAUDE_CODE_ENTRYPOINT"


class Decision(object):
    """判定。exit_code は 0 か 2、code は判定の符号、lines は標準エラーに出す理由文"""

    def __init__(self, exit_code, code, lines=()):
        self.exit_code = exit_code
        self.code = code
        self.lines = list(lines)

    @property
    def verdict(self):
        return self.code.split(".", 1)[0]


class AllowlistError(ValueError):
    """許可名のファイルが読めない・形が違う"""


class Allowlist(object):
    """window-allowlist.json。許可名 = fast_path + conditional のキー（+ 入口の値が progress_entrypoints のときだけ progress_tools）"""

    def __init__(self, data):
        errors = schema.validate(data, ALLOWLIST)
        if errors:
            raise AllowlistError("許可名のファイルの形が違います: " + errors[0])
        # /2 の command_tools・file_tools・check_form・progress_entrypoints の規則（core/surface.py）
        try:
            self.table = surface.parse_allowlist(data)
        except surface.SurfaceError as exc:
            raise AllowlistError(exc.message)
        self.fast = tuple(data["fast_path"])
        # 進捗の道具は、フックの環境の入口の値が progress_entrypoints のときだけ通す（progress_allowed）
        self.progress = tuple(data["progress_tools"])
        self.conditional = dict(data["conditional"])
        self.always_deny = tuple(data["always_deny"])
        self.skills = tuple(data["skills"])
        self.agents = tuple(data["agents"])
        self.agent_input_keys = frozenset(data["agent_input_keys"])
        # AskUserQuestion の入力で止める欄（利用者の回答を入れる欄）
        self.ask_denied_keys = frozenset(data["ask_denied_keys"])
        # AskUserQuestion の入力で許可する欄（直下・問・選択肢）。回答の欄と重ならない
        self.ask_input_keys = frozenset(data["ask_input_keys"])
        self.ask_question_keys = frozenset(data["ask_question_keys"])
        self.ask_option_keys = frozenset(data["ask_option_keys"])
        if "subagent_type" not in self.agent_input_keys:
            raise AllowlistError("agent_input_keys に subagent_type がありません")
        if "questions" not in self.ask_input_keys or "options" not in self.ask_question_keys:
            raise AllowlistError("ask_input_keys に questions か、ask_question_keys に options がありません")
        if (self.ask_input_keys | self.ask_question_keys | self.ask_option_keys) & self.ask_denied_keys:
            raise AllowlistError("AskUserQuestion の許可する欄に回答の欄があります")
        self.entry_relative = data["entry_relative"]
        for name, rule in self.conditional.items():
            # シェルの道具（command_tools の名前）は bb_forms、ほかは判定を持つ道具の規則だけ
            expected = "bb_forms" if name in self.table.command_tools else CONDITIONAL_RULES.get(name)
            if expected != rule:
                raise AllowlistError("判定を持たない条件つきの道具です: " + name)
        if set(self.table.shell_names()) != set(COMMAND_TOOLS):
            raise AllowlistError("シェルの道具が command_tools の名前と違います")
        # 許可名（fast_path・progress_tools・その場の有効な conditional の鍵）
        self.names = frozenset(self.fast) | frozenset(self.progress) | frozenset(self.table.effective_conditional())
        if self.names & frozenset(self.always_deny):
            raise AllowlistError("常に止める道具が許可名にあります")
        if ".." in self.entry_relative.split("/"):
            raise AllowlistError("entry_relative の形が違います")
        try:
            self.inbox_name = re.compile(data["write_areas"]["inbox_name_re"])
            self.forms = [(item["id"], re.compile(item["re"])) for item in data["bb_forms"]]
            self.canary_form = (data["canary_form"]["id"], re.compile(data["canary_form"]["re"]))
            self.close_form = (data["close_form"]["id"], re.compile(data["close_form"]["re"]))
        except re.error:
            raise AllowlistError("許可形の正規表現を読めません")
        ids = [form_id for form_id, _pattern in self.forms] + [self.canary_form[0], self.close_form[0]]
        if len(set(ids)) != len(ids):
            raise AllowlistError("許可形の ID が重複しています")
        self.probe_form_id = data["probe_form_id"]
        if self.probe_form_id not in [form_id for form_id, _pattern in self.forms]:
            raise AllowlistError("probe_form_id が bb_forms にありません")

    def shells(self):
        """シェルの道具の名前（command_tools の名前）"""
        return frozenset(self.table.shell_names())

    def progress_allowed(self, tool, env):
        """tool が進捗の道具で、フックの環境（env）の CLAUDE_CODE_ENTRYPOINT が progress_entrypoints のどれかと
        完全に同じか（無い・空・ほかの値は偽）"""
        env = env if isinstance(env, dict) else {}
        return tool in self.progress and self.table.progress_allowed(env.get(PROGRESS_ENV))

    def input_keys(self, tool):
        """シェルの道具の tool_input の直下に許す鍵（command_tools の input_keys）"""
        return self.table.input_keys(tool)

    def field(self, tool, role):
        """シェルの道具の入力の欄の名前（command・timeout・background。無ければ None）"""
        return self.table.input_field(tool, role)


class Budget(object):
    """guard.sh から渡された締め切りの残り（秒）より BUDGET_MARGIN_S 短い予算を、起動からの経過（monotonic）で測る。
    remain が None（試験の直の呼び出し）なら予算を超えない"""

    def __init__(self, remain=None, clock=None):
        self.clock = clock if callable(clock) else time.monotonic
        self.start = self.clock()
        self.remain = remain

    def ok(self):
        if self.remain is None:
            return True
        return (self.clock() - self.start) < (self.remain - BUDGET_MARGIN_S)

    def elapsed_ms(self):
        return max(0, int((self.clock() - self.start) * 1000))


UNLIMITED = Budget()


_ALLOW_CACHE = {}


def allowlist_path():
    return os.path.join(paths.references_root(), "safety", "window-allowlist.json")


def load_allowlist(path=None):
    """許可名のファイルを読む（処理の中で 1 回だけ）。読めない・形が違えば AllowlistError"""
    path = allowlist_path() if path is None else path
    cached = _ALLOW_CACHE.get(path)
    if cached is None:
        try:
            data = safe_io.read_json(path, max_bytes=ALLOWLIST_MAX_BYTES)
        except (jsonio.JsonError, safe_io.SafeIOError):
            raise AllowlistError("許可名のファイルを読めません")
        cached = Allowlist(data)
        _ALLOW_CACHE[path] = cached
    return cached


# ---- 文字列の検査と ENTRY の照合 ----


def _has_control(text):
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text)


def _short(value, limit):
    """記録に残す短い文字列（文字列でなければ None。UTF-8 にできない文字は ? に置き換える）"""
    if not isinstance(value, str):
        return None
    return value[:limit].encode("utf-8", "replace").decode("utf-8")


def _command_sha256(command):
    return hashlib.sha256(command.encode("utf-8", "surrogatepass")).hexdigest()


def network_spelling(value):
    """先頭の 2 文字がどちらも区切り（/ か \\ の混在を含む）の綴りか（UNC・拡張長の接頭辞・装置の名前空間・/ 2 つで始まるホストの綴りが当たる。文字列だけで決め、
    ファイルシステムに触れない。拒否より前に名前解決・SMB・WebDAV が起きる経路を塞ぐ）。
    区切り 1 つ・? 2 つ・区切り 1 つで始まる NT の名前空間の綴り（区切りは / と \\ の混在を含む）も当たる
    （Windows の CreateFileW は区切り 1 つで始まるこの綴りも受け付け、その先にネットワークの場所を書ける）"""
    if not isinstance(value, str) or len(value) < 2 or value[0] not in SEPARATORS:
        return False
    if value[1] in SEPARATORS:
        return True
    return len(value) >= 4 and value[1:3] == "??" and value[3] in SEPARATORS


def js_trim(value):
    """JS の trim と同じ文字（JS_TRIM_CHARS）を先頭と末尾から除いた文字列"""
    return value.strip(JS_TRIM_CHARS)


def network_anywhere(value):
    """位置によらず、区切りが 2 つ続く綴り（/ と \\ の混在を含む）か、NT の名前空間の接頭辞の形（区切り・? 2 つ・
    区切り）を含むか（文字列だけ）。波括弧そのものは止めない（波括弧の中のネットワークの綴りは、この 2 つの形で当たる）"""
    return isinstance(value, str) and bool(_DOUBLE_SEPARATOR.search(value) or _NT_PREFIX.search(value))


def _dotted_relative(value):
    """/ で始まらない（相対の）値で、/ で分けた部分に . か .. があるか"""
    return not value.startswith("/") and any(part in (".", "..") for part in value.split("/"))


def home_spelling(value, windows=None):
    """Windows でない OS で、値が ~ で始まるか（~ だけ・~/…・~<名前>/…。値は JS の trim の後に渡す）。Claude Code が
    ~ をホームに展開して開くかは確かめていないので、止める側に倒す（展開されると、相対の綴りとして cwd と結んだ判定が外れる）。
    名前の途中の ~ は当たらない。Windows では当たらない（規則は今のまま）。文字列だけで決める。windows は綴りの側の OS の規則
    （None ならフックの OS。試験の注入口）"""
    windows = netspell.WINDOWS if windows is None else windows
    return not windows and isinstance(value, str) and value.startswith("~")


def path_fields_ok(tool, tool_input, cwd=None, windows=None):
    """Read・Grep・Glob のパスの欄（PATH_FIELDS）が、どれも文字列で、ネットワークの綴りでないか（欄が
    無いのはよい）。値は JS の trim と同じ文字を先頭と末尾から除いてから、Read の file_path は先頭の綴り、
    Grep の path と Glob の path・pattern は位置によらず確かめる。どの欄も、Windows でない OS では /net の自動マウントの場所を
    止める（core/netspell.path_network）。/net は、元の綴りの先頭と、. と .. を字句どおりに解いた綴り（解く途中を
    含む）の両方で見る。cwd（フックの入力の cwd）が / で始まる絶対パスなら、相対の値は cwd と
    結んでから解く（netspell.path_network の base）。cwd が無い・絶対でないときは、. と .. の部分を含む相対の値を止める
    （Windows でない OS だけ。止める側）。Windows でない OS では、~ で始まる値も止める（home_spelling）。
    Glob は path と pattern の組み合わせも見る（glob_join_ok）。文字列だけで決め、realpath・lstat・open などを
    呼ばない。windows は綴りの側の OS の規則（None ならフックの OS。試験の注入口）"""
    windows = netspell.WINDOWS if windows is None else windows
    fields = PATH_FIELDS.get(tool, ())
    if not fields:
        return True
    if not isinstance(tool_input, dict):
        return False
    base = cwd if isinstance(cwd, str) and cwd.startswith("/") else None
    for name, scope in fields:
        if name in tool_input:
            value = tool_input[name]
            if not isinstance(value, str):
                return False
            value = js_trim(value)
            if home_spelling(value, windows):
                return False
            if netspell.path_network(value, windows=windows, base=base) or (scope == "any" and network_anywhere(value)):
                return False
            if base is None and not windows and _dotted_relative(value):
                return False
    if tool == "Glob":
        return glob_join_ok(tool_input.get("path"), tool_input.get("pattern"), base, windows)
    return True


def _lexical_parts(text):
    """text（/ で始まる絶対パス）を字句どおりに解いた根からの部分の並び（. と空の部分は飛ばし、.. は 1 つ上へ。根の上は根）"""
    parts = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return parts


def _glob_root_special(pattern, anchor):
    """pattern を anchor（/ で始まる絶対パス。相対の pattern のときだけ使う）と結んで字句どおりに解く途中で、根の
    直下で引く部分にワイルドカード（* ? [ ]）・波括弧・逃がし（\\）・extglob の括弧があるか（展開すると根の直下の net に一致し得る）。
    pattern が相対で anchor も無ければ見ない"""
    if pattern.startswith("/"):
        parts = []
    elif isinstance(anchor, str) and anchor.startswith("/"):
        parts = _lexical_parts(anchor)
    else:
        return False
    for part in pattern.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        if not parts and any(ch in GLOB_ROOT_SPECIAL for ch in part):
            return True
        parts.append(part)
    return False


def _brace_climbs(pattern):
    """最上位にカンマがある波括弧の組の選択肢に、.. の部分を含むものか / で始まるものがあるか（展開すると基点の外へ
    上がるか、根から始まる綴りになり得る）。入れ子が BRACE_DEPTH_MAX を超えれば止める側に倒す。閉じない組は展開されないので見ない"""
    stack = []
    for index, ch in enumerate(pattern):
        if ch == "{":
            if len(stack) >= BRACE_DEPTH_MAX:
                return True
            stack.append((index, []))
        elif ch == "," and stack:
            stack[-1][1].append(index)
        elif ch == "}" and stack:
            start, commas = stack.pop()
            if commas:
                cuts = [start] + commas + [index]
                for k in range(len(cuts) - 1):
                    alternative = pattern[cuts[k] + 1:cuts[k + 1]]
                    if alternative.startswith("/") or ".." in alternative.split("/"):
                        return True
    return False


def _glob_variants(text):
    """text と、逃がし（\\ と次の 1 文字）を外した綴り（違うときだけ）の並び"""
    unescaped = _GLOB_ESCAPE.sub(r"\1", text)
    return (text,) if unescaped == text else (text, unescaped)


def _glob_joined(anchor, pattern):
    """基点（/ で始まる絶対パス。path か、相対の path を cwd と結んだもの）と pattern をつないだ綴りの並び。基点の
    末尾と pattern の先頭のどちらにも / が無ければ / を 1 つ挟む綴り（Windows でない OS の結び方）と、network_anywhere と同じく \\ も
    区切りとして扱う綴り（違うときだけ）。pattern が空なら基点だけ（path の部分だけでも展開され得る）"""
    if not pattern:
        return (anchor,)
    spellings = []
    for separators in (("/",), SEPARATORS):
        joined = anchor + ("" if (anchor[-1] in separators or pattern[0] in separators) else "/") + pattern
        if joined not in spellings:
            spellings.append(joined)
    return tuple(spellings)


def glob_join_ok(path, pattern, base, windows=None):
    """Glob の path と pattern の組み合わせ（欄ごとの検査は path_fields_ok が先に行う）。値は JS の
    trim と同じ文字を前後から除いてから見る。path が空なら path が無いときと同じ。
    - どの OS でも、path と pattern をつないだ綴り（path の末尾と pattern の先頭のどちらにも
      区切りが無ければ / を 1 つ挟む）に、区切りが 2 つ続く形か NT の名前空間の接頭辞の形（network_anywhere）があれば止める
    - Windows でない OS では、pattern を基点（path が / で始まれば path、相対なら base〔フックの入力の cwd〕と結んだもの。path が
      無ければ base）と結んで字句どおりに解き、/net に届くか（netspell.path_network の base）、根の直下で引く部分に
      ワイルドカード・波括弧・逃がし・extglob の括弧があれば止める。相対の path で base も使えなければ止める。
      逃がし（\\ と次の 1 文字）を外した綴りでも同じく判定し（逃がした . を 2 つ並べて .. にする形で上がるもの）、
      波括弧の選択肢が .. を含むか / で始まる組（_brace_climbs）も止める
    - Windows でない OS で path があれば、基点と pattern をつないだ綴り（_glob_joined）も 1 つの式として、同じ判定
      （/net・根の直下の部分・波括弧の選択肢。逃がしを外した綴りでも）にかける。上の判定は基点の部分を字句どおりの名前として並べる
      ので、path の側のワイルドカード・波括弧・逃がし・extglob の括弧（path「/n?t/<ホスト>」と pattern「*」など）と、path と
      pattern にまたがる波括弧の組を見ない。Glob が path と pattern を 1 つの式として展開する実装への備え"""
    windows = netspell.WINDOWS if windows is None else windows
    if not isinstance(pattern, str):
        return True
    pattern = js_trim(pattern)
    path = js_trim(path) if isinstance(path, str) else ""
    if path and pattern:
        separator = "" if (path[-1] in SEPARATORS or pattern[0] in SEPARATORS) else "/"
        if network_anywhere(path + separator + pattern):
            return False
    if windows:
        return True
    if not path:
        anchor = base
    elif path.startswith("/"):
        anchor = path
    elif base is not None:
        anchor = base.rstrip("/") + "/" + path
    else:
        return False
    for variant in _glob_variants(pattern):
        if netspell.path_network(variant, windows=False, base=anchor) or _glob_root_special(variant, anchor) or _brace_climbs(variant):
            return False
    if path:
        for joined in _glob_joined(anchor, pattern):
            for variant in _glob_variants(joined):
                if netspell.path_network(variant, windows=False) or _glob_root_special(variant, None) or _brace_climbs(variant):
                    return False
    return True


# ---- サブエージェントの読み取りの範囲 ----
# 背景で動くサブエージェントの道具の呼び出しには、入力の最上位に agent_id・agent_type が入る（メインのモデルの呼び出しには無い。Claude Code 2.1.335・CLI の -p・2026-12-09 の実機の観測）。
# 診断区間の中のサブエージェントの Read・Grep・Glob は、パスの欄を実体パスに解き、診断区間の印の target_realpath か、その実行の作業フォルダ（診断区間の印の
# work.root。packet・inbox・workspace がある所）の下のときだけ通す（パスの欄の文字列の検査の後）。封印のモードでは、agent_id のある呼び出しを
# 道具によらず止める（診断区間を終えた後も動くサブエージェント）
AGENT_READ_TOOLS = ("Read", "Grep", "Glob")
# 範囲の判定に使う値の長さの上限（文字。サブエージェントのパスの欄はふつう短い。超えたら止める）
SCOPE_TEXT_MAX = 4096
# Glob の波括弧を展開した綴りの数の上限（超えたら止める）
SCOPE_EXPANSIONS_MAX = 256
OWN_PLACES_MAX_BYTES = 1024 * 1024
# Glob の式で展開が始まり得る文字（extglob は @( !( +( の組。*( ?( は * ? で当たる）。逃がしの \\ は Windows でない OS だけ（Windows は区切り）
_SCOPE_GLOB_START = frozenset("*?[{")
_SCOPE_EXTGLOB = frozenset("@!+")
_WIN_ABSOLUTE = re.compile(r"[A-Za-z]:[/\\]")
_WIN_DRIVE = re.compile(r"[A-Za-z]:")
# 読み取りの範囲の例外: サブエージェントが読んでよいプラグインの文書は、7 問の関門（finding-verifier の正の文書。packet の指示も
# 名指しする。秘密を含まない固定の文書）の 1 つのファイルだけ。プラグインの根（フックの plugin_root）を realpath で解いた下のこの綴りと、
# 読み取りの実体パスが完全に一致するときだけ通す（フォルダの下は通さない）
GATE_RELATIVE = ("references", "verify", "gate.md")
GATE_NAME = GATE_RELATIVE[-1]


def subagent_call(data):
    """入力の最上位に agent_id があるか（null でない値。空でない文字列のほか、形の違う値も止める側に倒す）。メインのモデルの
    呼び出しには agent_id の鍵が無い（Claude Code 2.1.335・CLI の -p・2026-12-09 の実機の観測）。tool_input の中の鍵は見ない（モデルが書ける。bash の段は入れ子の鍵の綴りでも、診断区間の中は
    python の段に回し、封印のモードは止める）"""
    return isinstance(data, dict) and data.get("agent_id") is not None


def _scope_absolute(value, windows):
    """絶対パスか（Windows はドライブ文字と区切りで始まる形だけ。区切り 1 つで始まる形は cwd のドライブと結ぶ）"""
    if windows:
        return bool(_WIN_ABSOLUTE.match(value))
    return value.startswith("/")


def _scope_rooted(value, windows):
    """cwd の外を指す形か（絶対パスと、Windows の区切り 1 つで始まる形）"""
    return _scope_absolute(value, windows) or (windows and value[:1] in SEPARATORS)


def _scope_join(value, cwd, windows):
    """value を絶対パスにする（相対は入力の cwd と結ぶ）。決められなければ None: 文字列でない・空・長すぎる・制御文字・~ で始まる
    （Claude Code が展開するかを確かめていない）・Windows のドライブ文字だけの相対（C:x）・相対で cwd が絶対パスでない"""
    if not isinstance(value, str) or not value or len(value) > SCOPE_TEXT_MAX or _has_control(value) or value.startswith("~"):
        return None
    if windows and _WIN_DRIVE.match(value) and not _WIN_ABSOLUTE.match(value):
        return None
    if _scope_absolute(value, windows):
        return value
    if not isinstance(cwd, str) or len(cwd) > SCOPE_TEXT_MAX or _has_control(cwd) or not _scope_absolute(cwd, windows):
        return None
    return os.path.join(cwd, value)


def _scope_roots(win, windows):
    """(字句の根の並び, 実体の根の並び)。診断区間の印の target_realpath と work.root（どちらも絶対パスで、制御文字とネットワークの綴りの無い文字列）
    から作る。字句の根は綴りを字句どおりに整えたものと実体パス、実体の根は実体パス。どちらかが無い・使えないときは None（止める）"""
    if not isinstance(win, dict):
        return None
    work = win.get("work")
    lexical, real = [], []
    for value in (win.get("target_realpath"), work.get("root") if isinstance(work, dict) else None):
        if not isinstance(value, str) or not value or _has_control(value) or not _scope_absolute(value, windows):
            return None
        if netspell.path_network(value, windows=windows):
            return None
        try:
            resolved = os.path.realpath(value)
        except (OSError, ValueError):
            return None
        lexical.extend((os.path.normpath(value), resolved))
        real.append(resolved)
    return lexical, real


def _gate_real(plugin_root, windows):
    """読み取りの範囲の例外: 関門の文書の綴り（plugin_root を realpath で解いた根の下の references/verify/gate.md）。plugin_root が文字列の絶対パス
    でない・制御文字・ネットワークの綴りなら None（例外を使わない。realpath を呼ばない）"""
    if not isinstance(plugin_root, str) or not plugin_root or _has_control(plugin_root) or not _scope_absolute(plugin_root, windows):
        return None
    if netspell.path_network(plugin_root, windows=windows):
        return None
    try:
        return os.path.join(os.path.realpath(plugin_root), *GATE_RELATIVE)
    except (OSError, ValueError):
        return None


def _own_output(text, roots):
    """text（絶対パス。範囲の中と確かめた後）が、対象の中の本プラグインの成果物（報告書と承諾の記録・承諾書の写し。names.OUTPUT_ROOT_RELATIVE の
    下。入れ子のリポジトリの物を含む）か。字句どおりに整えた綴りと実体パスの両方で見る。この中へ降りる Grep・Glob は _reaches_own_output で見る"""
    lexical_roots, real_roots = roots
    try:
        spellings = ((os.path.normpath(text), lexical_roots), (os.path.realpath(text), real_roots))
    except (OSError, ValueError):
        return True
    for path, bases in spellings:
        for root in bases:
            if safe_io.is_within(path, root) and names.in_output_root(os.path.relpath(path, root).replace("\\", "/").split("/")):
                return True
    return False


# Grep の glob の式の部品（1 文字の部品は、その文字そのもの）
_GLOB_ONE, _GLOB_STAR, _GLOB_DIRS, _GLOB_REST = "one", "star", "dirs", "rest"
_GLOB_EMPTY = (_GLOB_STAR, _GLOB_DIRS, _GLOB_REST)  # 0 文字にも当たる部品


def _glob_parts(pattern):
    """Grep の glob の 1 つの式（.gitignore と同じ書き方）の部品の並び。途中か先頭に / があれば起点から、無ければどの深さの名前にも当てる。
    大文字小文字は区別しない（文字の組と逃がしのある式は、_grep_globs が先に止める）"""
    text = pattern.strip("/").casefold()
    out = [] if "/" in pattern.rstrip("/") else [_GLOB_DIRS]
    index = 0
    while index < len(text):
        ch = text[index]
        head = index == 0 or text[index - 1] == "/"
        step = 1
        if head and text.startswith("**/", index):
            ch, step = _GLOB_DIRS, 3
        elif head and text[index:] == "**":
            ch, step = _GLOB_REST, 2
        elif ch == "*":
            ch = _GLOB_STAR
        elif ch == "?":
            ch = _GLOB_ONE
        if ch not in _GLOB_EMPTY or not out or out[-1] != ch:
            out.append(ch)
        index += step
    return out


def _glob_selects(pattern, path, skip=0):
    """glob の 1 つの式が、path（/ 区切りの相対）か、その途中のフォルダのどれかを選ぶか（skip は、見ない頭の部分の長さ）。当たり得る位置の
    集合を 1 文字ずつ進めるので、長い式でも後戻りで遅くならない"""
    path = path.casefold()
    parts = _glob_parts(pattern)
    if sum(1 for part in parts if part not in _GLOB_EMPTY) > len(path):
        return False
    goal = len(parts)

    def spread(places):
        # 0 文字にも当たる部品は、飛ばした先の位置も足す（(部品の位置, **/ の名前の途中か)）
        out = set()
        for at, inside in places:
            out.add((at, inside))
            while not inside and at < goal and parts[at] in _GLOB_EMPTY:
                at += 1
                out.add((at, False))
        return out

    places = spread([(0, False)])
    for index, ch in enumerate(path):
        if ch == "/" and index > skip and (goal, False) in places:
            return True
        moved = set()
        for at, _inside in places:
            part = parts[at] if at < goal else None
            if part == _GLOB_DIRS:
                moved.add((at, ch != "/"))
            elif part == _GLOB_REST or (part == _GLOB_STAR and ch != "/"):
                moved.add((at, False))
            elif part == ch or (part == _GLOB_ONE and ch != "/"):
                moved.add((at + 1, False))
        places = spread(moved)
        if not places:
            return False
    return (goal, False) in places


def _grep_globs(value):
    """Grep の glob の式の並び（空白〔JS の trim と同じ文字〕と、波括弧の外のカンマで分け、波括弧を展開する。カンマの無い組〔{a}〕は中身と
    同じ意味なので、波括弧を外す）。除く式〔!〕は、名前に ! の無い途中のフォルダには当たらない。文字の組（[ ]）・逃がしか Windows の
    区切り（\\）・閉じない波括弧のある式は、分け方と意味を ripgrep と同じに読めないので、決めずに None（呼び手が止める）"""
    if not isinstance(value, str) or len(value) > SCOPE_TEXT_MAX or _has_control(value) or "[" in value or "\\" in value:
        return None
    pieces, depth, current = [], 0, ""
    for ch in value:
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if depth < 0:
            return None
        if ch in JS_TRIM_CHARS or (ch == "," and depth == 0):
            pieces.append(current)
            current = ""
        else:
            current += ch
    if depth:
        return None
    out = []
    for piece in pieces + [current]:
        if piece:
            expansions = _brace_expansions(piece)
            if expansions is None:
                return None
            out.extend(item.replace("{", "").replace("}", "") for item in expansions)
    return out


def _own_places(win):
    """対象の中の成果物の置き場所の絶対パスの並び: 対象の直下の物と、在庫（B15）が見つけた入れ子のリポジトリの物（作業フォルダの
    tmp/own-places.json。サブエージェントは在庫の後にだけ動くので、無い・読めないときは None〔決められない〕）"""
    target, work = win.get("target_realpath"), (win.get("work") or {}).get("root")
    places = [os.path.join(target, *names.OUTPUT_ROOT_RELATIVE)]
    try:
        doc = safe_io.read_json(os.path.join(work, "tmp", names.OWN_PLACES_FILE), base=work, max_bytes=OWN_PLACES_MAX_BYTES)
        if doc["schema"] != names.OWN_PLACES_SCHEMA:
            return None
        return places + [os.path.join(target, *path.split("/")) for path in doc["places"]]
    except (jsonio.JsonError, safe_io.SafeIOError, OSError, KeyError, TypeError, AttributeError, ValueError):
        return None


def _reaches_own_output(tool, tool_input, texts, win):
    """サブエージェントの Grep・Glob（起点は texts の絶対パス）が、在る成果物の置き場所の中へ降りるか:
    - 起点が、置き場所までの途中のフォルダ（.agent・.agent/.local・.agent/.local/plugins。どの深さでも）
    - 起点の下に置き場所（入れ子のリポジトリの物を含む）があり、Grep の glob が、.agent から先のフォルダのどれかを選ぶ（ripgrep の glob は
      .gitignore の除外より優先するので、`*` や `.agent/**` を付けると、除外したフォルダの中も返る。Claude Code 2.1.357 で確かめた。
      2026-12-24）。入れ子の一覧が無い・読めないときは、glob つきの Grep を止める
    glob の無い Grep と Glob が、対象の根などの上のフォルダから降りるのは止めない（対象の全体を探せなくなる。ops/limits.md）"""
    own = names.OUTPUT_ROOT_RELATIVE
    if tool not in ("Grep", "Glob"):
        return False
    globs = places = None
    if tool == "Grep" and tool_input.get("glob") not in (None, ""):
        globs, places = _grep_globs(tool_input["glob"]), _own_places(win)
        if places is None:
            return True
    for text in texts:
        try:
            base = os.path.realpath(text)
        except (OSError, ValueError):
            return True
        parts = base.replace("\\", "/").casefold().rstrip("/").split("/")
        for depth in range(1, len(own)):
            if tuple(parts[-depth:]) == own[:depth] and os.path.lexists(os.path.join(base, *own[depth:])):
                return True
        for place in [os.path.join(base, *own)] + places if places is not None else ():
            if safe_io.is_within(place, base) and os.path.lexists(place):
                rel = os.path.relpath(place, base).replace("\\", "/")
                skip = max(len(rel) - len(names.OUTPUT_ROOT_SLASH) - 1, 0)
                if globs is None or any(_glob_selects(item, rel, skip) for item in set(globs)):
                    return True
    return False


def _scope_inside(text, roots, windows, gate=None):
    """text（絶対パス）が根のどれかの下か、関門の文書（gate。_gate_real）そのものか。ネットワークの綴りはファイルシステムに触れずに止め、
    字句どおりに整えた綴りが根の外なら realpath を呼ばずに止める（リンクで中に入る綴りは止めすぎ）。ただし名前が gate.md の
    綴りは、根の外でも realpath で解いて関門の文書と比べる（リンクで指す形も実体パスで決める。ほかの名前のリンクは解かずに止める）。中なら
    realpath で解いた実体パスでも確かめる（リンク・junction で外へ出るものを止める）"""
    lexical_roots, real_roots = roots
    if not isinstance(text, str) or _has_control(text) or netspell.path_network(text, windows=windows):
        return False
    try:
        lexical = os.path.normpath(text)
        inside = any(safe_io.is_within(lexical, root) for root in lexical_roots)
        named_gate = gate is not None and os.path.normcase(os.path.basename(lexical)) == os.path.normcase(GATE_NAME)
        if not inside and not named_gate:
            return False
        real = os.path.realpath(text)
    except (OSError, ValueError):
        return False
    if gate is not None and os.path.normcase(real) == os.path.normcase(gate):
        return True
    return inside and any(safe_io.is_within(real, root) for root in real_roots)


def _glob_start(text, escape):
    """Glob の式 text で展開が始まり得る最初の位置（* ? [ { と extglob の @( !( +(。escape なら逃がしの \\ も。無ければ len(text)）"""
    for index, ch in enumerate(text):
        if ch in _SCOPE_GLOB_START or (escape and ch == "\\"):
            return index
        if ch in _SCOPE_EXTGLOB and text[index + 1:index + 2] == "(":
            return index
    return len(text)


def _first_brace(text):
    """最初の、閉じていて最上位にカンマのある波括弧の組の (開始, 終わり, 選択肢の区切りの位置の並び)。無ければ None"""
    for index, ch in enumerate(text):
        if ch != "{":
            continue
        depth = 0
        commas = []
        for end in range(index, len(text)):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    if commas:
                        return index, end, [index] + commas + [end]
                    break
            elif text[end] == "," and depth == 1:
                commas.append(end)
    return None


def _brace_expansions(text):
    """text の波括弧の選択肢を展開した綴りの並び（入れ子・続く組も展開する。カンマの無い組は字句のまま）。組の中に .. がある（選択肢の
    つなぎ・{1..3} などの範囲で .. の部分を作り得る）・入れ子が BRACE_DEPTH_MAX を超える・数が SCOPE_EXPANSIONS_MAX を超えるときは None"""
    depth = deepest = 0
    for ch in text:
        if ch == "{":
            depth += 1
            deepest = max(deepest, depth)
        elif ch == "}" and depth:
            depth -= 1
    if deepest > BRACE_DEPTH_MAX:
        return None
    done, todo, steps = [], [text], 0
    while todo:
        steps += 1
        if steps > SCOPE_EXPANSIONS_MAX * 8:
            return None
        current = todo.pop()
        group = _first_brace(current)
        if group is None:
            done.append(current)
            if len(done) > SCOPE_EXPANSIONS_MAX:
                return None
            continue
        start, end, cuts = group
        if ".." in current[start:end + 1]:
            return None
        for k in range(len(cuts) - 1):
            todo.append(current[:start] + current[cuts[k] + 1:cuts[k + 1]] + current[end + 1:])
    return done


def _glob_folder(expression, windows):
    """Glob の式（絶対パス）の、展開が始まる位置より前のフォルダ（式に展開が無ければ式そのもの）。展開が始まる位置より後ろに .. がある
    （静的に解けない）・前に区切りが無いときは None"""
    start = _glob_start(expression, not windows)
    if ".." in expression[start:]:
        return None
    if start == len(expression):
        return expression
    head = expression[:start]
    cut = max(head.rfind(separator) for separator in (SEPARATORS if windows else ("/",)))
    return head[:cut + 1] if cut >= 0 else None


def _glob_scope_texts(path_value, pattern, cwd, windows):
    """Glob の範囲を確かめる絶対パスの並び（決められない・止める形なら None）。基点は path（無ければ cwd）。pattern と、逃がし（\\ と
    次の 1 文字）を外した綴りの波括弧を展開し、展開ごとに、基点と結んだ式（どちらにも区切りが無ければ / を挟む。Windows のドライブ文字で
    始まる pattern は除く）と、絶対の pattern ならそれだけの式（Windows の区切り 1 つで始まる形は cwd と基点のドライブの根から）の、
    展開が始まる位置より前のフォルダを並べる（_glob_folder）。基点に波括弧がある（path と pattern にまたがる組）・~ で始まる・ドライブ文字
    だけの相対の pattern は止める"""
    base = _scope_join(path_value, cwd, windows) if path_value else _scope_join(cwd, None, windows)
    if base is None or "{" in base or "}" in base:
        return None
    if not isinstance(pattern, str) or len(pattern) > SCOPE_TEXT_MAX or _has_control(pattern):
        return None
    texts = []
    for variant in _glob_variants(pattern):
        expansions = _brace_expansions(variant)
        if expansions is None:
            return None
        for item in expansions:
            if item.startswith("~") or (windows and _WIN_DRIVE.match(item) and not _WIN_ABSOLUTE.match(item)):
                return None
            joined = base if not item else base + ("" if (base[-1] in SEPARATORS or item[0] in SEPARATORS) else "/") + item
            # Windows のドライブ文字で始まる pattern は、基点とつないだ綴りがパスにならない（開けない）ので、それだけの式で見る
            expressions = [] if (windows and _WIN_ABSOLUTE.match(item)) else [joined]
            if item and _scope_rooted(item, windows):
                # 絶対の pattern はそれだけで（Windows の区切り 1 つで始まる形は cwd と基点のドライブの根から）
                expressions.extend((_scope_join(item, cwd, windows), _scope_join(item, base, windows)))
            for expression in expressions:
                folder = _glob_folder(expression, windows) if expression is not None else None
                if folder is None:
                    return None
                texts.append(folder)
    return texts


def agent_read_texts(tool, tool_input, cwd, windows=None):
    """サブエージェントの Read・Grep・Glob で、範囲を確かめる絶対パスの並び（決められない・止める形なら None）。値は JS の trim と同じ
    文字を前後から除いてから見る。Read は file_path、Grep は path（無いか空なら cwd）、Glob は _glob_scope_texts。windows は実体パスを解く
    OS の規則（None ならフックの OS）"""
    windows = (os.name == "nt") if windows is None else windows
    if tool not in AGENT_READ_TOOLS or not isinstance(tool_input, dict):
        return None
    values = {}
    for name in ("file_path", "path", "pattern"):
        value = tool_input.get(name)
        if value is not None and not isinstance(value, str):
            return None
        values[name] = js_trim(value) if isinstance(value, str) else ""
    if tool == "Read":
        joined = _scope_join(values["file_path"], cwd, windows)
        return None if joined is None else [joined]
    if tool == "Grep":
        base = _scope_join(values["path"], cwd, windows) if values["path"] else _scope_join(cwd, None, windows)
        return None if base is None else [base]
    if "pattern" not in tool_input:
        return None
    return _glob_scope_texts(values["path"], values["pattern"], cwd, windows)


def agent_read_ok(tool, tool_input, cwd, win, windows=None, plugin_root=None):
    """サブエージェントの Read・Grep・Glob を通してよいか（ネットワークの綴りの検査〔path_fields_ok〕の後に呼ぶ）。
    範囲を確かめる絶対パス（agent_read_texts）のすべてが、診断区間の印の target_realpath か work.root の下（字句どおりに整えた綴りと、realpath で
    解いた実体パスの両方で）か、関門の文書（plugin_root の下の references/verify/gate.md。実体パスの完全一致。フォルダは通さない）の
    ときだけ真。対象の中でも、本プラグインの成果物（_own_output）と、その中へ降りる検索（_reaches_own_output）は通さない。target_realpath が無い（B05 の前）ときは偽（関門の文書も
    通さない）"""
    windows = (os.name == "nt") if windows is None else windows
    roots = _scope_roots(win, windows)
    if roots is None:
        return False
    texts = agent_read_texts(tool, tool_input, cwd, windows)
    if not texts:
        return False
    gate = _gate_real(plugin_root, windows) if plugin_root is not None else None
    if not all(_scope_inside(text, roots, windows, gate) and not _own_output(text, roots) for text in texts):
        return False
    return not _reaches_own_output(tool, tool_input, texts, win)


def _below_spelling(file_path, area):
    """file_path の綴りが area（診断区間の印の work.inbox・work.workspace）の綴りの配下か（文字列だけ。Windows は os.path.normcase で
    大文字小文字と区切りの / と \\ をそろえる）。area がネットワークの綴りなら不可"""
    if not isinstance(area, str) or not area or network_spelling(area) or _has_control(area):
        return False
    want = os.path.normcase(area).rstrip(os.sep)
    return bool(want) and os.path.normcase(file_path).startswith(want + os.sep)


def usable_session_id(sid):
    """診断区間の鍵に使える session_id（名前の形で「.」で始まらない。「.」で始まるフォルダは入口のスクリプトの走査に掛からない）"""
    return schema.is_session_id(sid) and not sid.startswith(".")


def normalize_entry(text):
    """ENTRY の照合の正規化（文字列だけ。ファイルシステムを見ない）: バックスラッシュを / に →
    先頭の /x/（x は英字 1 字）をドライブの形（x にコロンと / を続けた形）に → ドライブ文字を大文字に → 連続する / を 1 つに"""
    value = text.replace("\\", "/")
    match = _MSYS_DRIVE.fullmatch(value)
    if match:
        value = match.group(1) + ":" + "/" + match.group(2)
    if _DRIVE.match(value):
        value = value[0].upper() + value[1:]
    while "//" in value:
        value = value.replace("//", "/")
    return value


def entry_matches(entry, plugin_root, relative):
    """命令の ENTRY が、フックの環境の CLAUDE_PLUGIN_ROOT に relative を足した綴りと正規化の後に一致するか。
    ドライブ文字があるときは大文字小文字（ASCII）を区別しない。/./・/../ を含む綴りと ~ で始まる綴りは不一致"""
    if not isinstance(entry, str) or not entry or not isinstance(plugin_root, str) or not plugin_root:
        return False
    if entry.startswith("~") or "/./" in entry or "/../" in entry:
        return False
    if any(ch in entry for ch in ENTRY_FORBIDDEN) or _has_control(entry):
        return False
    want = normalize_entry(plugin_root + "/" + relative)
    if not (want.startswith("/") or _DRIVE.match(want)):
        return False
    got = normalize_entry(entry)
    if _DRIVE.match(want) or _DRIVE.match(got):
        return got.translate(_FOLD) == want.translate(_FOLD)
    return got == want


def split_command(command):
    """命令の文字列の検査: 制御文字なし・" がちょうど 2 個・先頭が bash "・2 個目の " の直後が半角空白 1 つ・
    REST は [A-Za-z0-9 ._-] だけ・ENTRY に $ ` \\ " が無い。(ENTRY, REST) か None"""
    if not isinstance(command, str) or _has_control(command):
        return None
    if command.count('"') != 2 or not command.startswith('bash "'):
        return None
    end = command.index('"', 6)
    entry = command[6:end]
    after = command[end + 1:]
    if not after.startswith(" "):
        return None
    rest = after[1:]
    if not REST_CHARS.fullmatch(rest):
        return None
    if any(ch in entry for ch in ENTRY_FORBIDDEN):
        return None
    return entry, rest


def match_command(command, plugin_root, allow, forms):
    """命令の文字列の検査と許可形の照合。forms は (form_id, 正規表現) の並びで、REST に全体一致した最初の (form_id, REST) を返す（無ければ None）"""
    parts = split_command(command)
    if parts is None:
        return None
    entry, rest = parts
    if not entry_matches(entry, plugin_root, allow.entry_relative):
        return None
    for form_id, pattern in forms:
        if pattern.fullmatch(rest):
            return form_id, rest
    return None


def option_values(rest):
    """REST の「--名前 値」の組（形は照合済みのものだけを渡す）"""
    tokens = rest.split(" ")
    values = {}
    for index in range(len(tokens) - 1):
        if tokens[index].startswith("--"):
            values[tokens[index]] = tokens[index + 1]
    return values


# ---- 入力 ----


def read_input(stream):
    """標準入力を 262,145 バイトまで読む。上限を超えたら残りを読み捨てて（書き手のエラーを避ける）None を返す"""
    data = stream.read(INPUT_LIMIT + 1) or b""
    if len(data) <= INPUT_LIMIT:
        return bytes(data)
    drained = len(data)
    while drained < DRAIN_LIMIT:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        drained += len(chunk)
    return None


def parse_input(raw, sid):
    """診断区間の中の判定の初め（入力の大きさと、JSON・session_id・tool_name の形）。(入力, None) か (None, 止める符号)"""
    if raw is None:
        return None, "deny.input_limit"
    try:
        data = jsonio.loads(raw)
    except (jsonio.JsonError, RecursionError):
        return None, "deny.parse_error"
    if not isinstance(data, dict) or data.get("session_id") != sid or not isinstance(data.get("tool_name"), str):
        return None, "deny.parse_error"
    return data, None


def agent_context(data):
    """main か subagent:<agent_type>（サブエージェントの呼び出しには agent_id・agent_type が入る〔Claude Code 2.1.317・CLI の -p・2026-11-22 の実機の観測〕）"""
    agent_type = data.get("agent_type")
    if data.get("agent_id") is None and agent_type is None:
        return "main"
    if not isinstance(agent_type, str) or not agent_type:
        agent_type = "?"
    return _short("subagent:" + agent_type, 256)


# ---- 理由文と記録 ----


def shows_stop_line(code):
    """止めた符号に停止ファイルの行を足すか（無害な止め〔QUIET_DENY_CODES〕だけ足さない）"""
    return code not in QUIET_DENY_CODES


def deny_tail(code):
    """止めたときの 1 行目の末尾（停止ファイルの行を出す符号は DENY_TAIL_STOP、無害な止めは DENY_TAIL）"""
    return DENY_TAIL_STOP if shows_stop_line(code) else DENY_TAIL


def deny_lines(reason, deps, sid, code=None):
    """止めたときの理由文: 止めた理由と固定の文「診断区間の中で使えるのは bb.sh 経由だけ」の 1 行（末尾は、無害な止めでは利用者の操作が
    要らないこと、送信の恐れのある止めと判定の失敗〔shows_stop_line〕では対象の文言による誤動作の可能性。deny_tail）、呼び直しの
    形がある止め（MODEL_HINTS）ではその形の 1 行、送信の恐れのある止めと判定の失敗では停止ファイルの場所の行
    （STOP_LINE）。許可形の命令（診断区間を終える命令を含む）は書かない"""
    lines = [DENY_HEAD + reason + deny_tail(code)]
    if code in MODEL_HINTS:
        lines.append(MODEL_HINTS[code])
    if shows_stop_line(code):
        base = safe_io.to_slash(paths.home_base(deps))
        lines.append(STOP_LINE % (base, base, sid))
    return lines


def deny_lines_anyway(reason, deps, sid, code):
    """deny_lines と同じ理由文。基点（ホーム）を決められないときも、停止ファイルの行を出す止めには、ホームからの綴りで場所を示す行
    （STOP_LINE_NO_BASE）を付ける（1 行目の末尾が DENY_TAIL_STOP の止めには、必ず停止ファイルの行が付く）"""
    try:
        return deny_lines(reason, deps, sid, code)
    except Exception:
        lines = [DENY_HEAD + reason + deny_tail(code)]
        if code in MODEL_HINTS:
            lines.append(MODEL_HINTS[code])
        if shows_stop_line(code):
            lines.append(STOP_LINE_NO_BASE % (names.DATA_ROOT_SLASH, names.DATA_ROOT_SLASH, sid))
        return lines


def _deny(code, deps, sid, reason_key=None):
    return Decision(2, code, deny_lines(REASONS[reason_key or code], deps, sid, code))


def hook_record(deps, tool, decision, command=None, tool_use_id=None, budget=None):
    """判定の記録の 1 行（bb.hook/1。道具名・判定・符号・命令の SHA-256・tool_use_id と、予算があれば判定にかかった時間）"""
    record = {
        "schema": "bb.hook/1",
        "at": jsonio.iso_utc(deps.now()),
        "tool": _short(tool, 128) or "?",
        "decision": decision.verdict,
        "code": decision.code,
        "command_sha256": _command_sha256(command) if isinstance(command, str) else None,
        "tool_use_id": _short(tool_use_id, 256),
    }
    if budget is not None and budget is not UNLIMITED:
        record["elapsed_ms"] = budget.elapsed_ms()
    return record


def after_budget_loggable(decision):
    """予算を超えた後にも記録する判定か（時間切れの符号〔deny.deadline・pass.deadline・post.deadline〕だけ。ほかの行は書かない）"""
    return decision.code.endswith(".deadline")


def log_decision(deps, sid, tool, decision, command=None, tool_use_id=None, budget=None):
    """判定を control/{sid}/hook.jsonl に追記する（道具名・判定・符号・命令の SHA-256・tool_use_id だけ）。
    セッションのフォルダが無ければ書かない。予算を超えていれば、時間切れの符号（deny.deadline・pass.deadline・post.deadline）の
    行だけを書く（時間切れの事実を残す。許可の記録は呼び手が先に止めに替える。guard.sh の締め切りの側も、組み込みの printf で同じ形の
    1 行を残す）。失敗は判定を変えず、理由文に 1 行を足す"""
    if budget is not None and not budget.ok() and not after_budget_loggable(decision):
        return
    if not safe_io.is_dir_nofollow(paths.session_dir(deps, sid)):
        return
    record = hook_record(deps, tool, decision, command, tool_use_id, budget)
    try:
        safe_io.append_jsonl(paths.hook_log_path(deps, sid), record, paths.roots(deps))
    except Exception:
        decision.lines.append(names.DISPLAY_PREFIX + "フックの判定の記録（hook.jsonl）を書けませんでした（判定は変えていません）")


# ---- 診断区間の中の判定 ----


def _components_ok(base, directory):
    """base から directory までの各部分が、リンク・junction でないフォルダか"""
    if not safe_io.is_dir_nofollow(base):
        return False
    relative = os.path.relpath(directory, base)
    parts = [] if relative == os.curdir else relative.split(os.sep)
    current = base
    for part in parts:
        if part in ("", os.curdir, os.pardir):
            return False
        current = os.path.join(current, part)
        if not safe_io.is_dir_nofollow(current):
            return False
    return True


def write_allowed(file_path, win, deps, allow):
    """絶対パスで、親の実体パスが印の work.inbox と等しい（直下で、名前が決まった形）か work.workspace の配下。
    ホーム側の基点から親までの各部分がリンク・junction でない。既存のファイルがリンク・通常のファイル以外なら不可。
    ファイルシステムに触れる前に文字列で決める。ネットワークの綴りは止め、inbox・workspace の綴りの接頭辞と
    一致したものだけ実体パスを確かめる。Windows でない OS で ~ で始まる値は止める（home_spelling。印の
    inbox・workspace は絶対パスなので接頭辞の照合でも外れるが、パスの欄の規則として先に止める）"""
    if not isinstance(file_path, str) or file_path == "" or _has_control(file_path) or netspell.path_network(js_trim(file_path)):
        return False
    if home_spelling(js_trim(file_path)):
        return False
    try:
        work = win["work"]
        if not (_below_spelling(file_path, work["inbox"]) or _below_spelling(file_path, work["workspace"])):
            return False
        if not os.path.isabs(file_path):
            return False
        absolute = os.path.abspath(file_path)
        name = os.path.basename(absolute)
        parent = os.path.dirname(absolute)
        if name in ("", os.curdir, os.pardir):
            return False
        real_parent = os.path.realpath(parent)
        inbox = os.path.realpath(work["inbox"])
        workspace = os.path.realpath(work["workspace"])
        if os.path.normcase(real_parent) == os.path.normcase(inbox):
            if not allow.inbox_name.fullmatch(name):
                return False
        elif not safe_io.is_within(real_parent, workspace):
            return False
        base = paths.home_base(deps)
        if not safe_io.is_within(real_parent, base) or not _components_ok(base, real_parent):
            return False
        if safe_io.is_within(parent, base) and not _components_ok(base, parent):
            return False
        target = os.path.join(real_parent, name)
        if safe_io.exists(target) and not safe_io.is_file_nofollow(target):
            return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


# Agent の run_in_background で通す文字列（小文字の完全一致だけ。"False"・" false"・"FALSE" は通さない）
AGENT_BACKGROUND_FALSE_TEXT = "false"


def agent_background_ok(tool_input):
    """Agent の run_in_background が、欄が無い・JSON の真偽値の false・文字列の "false"（小文字の完全一致）の
    どれかか。この照らしは、もう前景を約束しない（欄が無いと、対話のセッションでも -p でも背景で動く）。スキルが求めない形
    （true など）を見分ける印である。対話のセッション（CLI の対話・Desktop）の Agent の道具には run_in_background の欄が無く、
    サブエージェントは常に背景で動く（モデルが書いた false は、定義に無い欄なので文字列の "false" で届き、効き目も無い）。-p は
    packet の真偽値の false で前景に狭める。is False で照らし、0 を false と取り違えない。文字列は型を確かめてから完全一致で比べる"""
    if "run_in_background" not in tool_input:
        return True
    value = tool_input["run_in_background"]
    return value is False or (isinstance(value, str) and value == AGENT_BACKGROUND_FALSE_TEXT)


def agent_check(tool_input, allow):
    """Agent の tool_input を確かめる。通すなら None、止めるなら符号（下の順に判定する）。
    - deny.agent: tool_input が辞書でない・鍵が観測した鍵（agent_input_keys〔Claude Code 2.1.317・CLI の -p・2026-11-22 の実機の観測〕）の外（isolation〔worktree・remote〕などの
      未知の欄）・subagent_type が agents の 4 つと完全一致しない（モデルが書いた文字列のまま）
    - deny.agent_background: そのうえで run_in_background が、欄が無い・真偽値の false・文字列の "false" のどれでもない（true・
      "true"・"False"・数・null など）。この照らしは、もう前景を約束
      しない（欄が無いと、対話のセッションでも -p でも背景で動く）。スキルが求めない形を見分ける印である。背景で動く
      サブエージェントの道具の呼び出しにもフックが掛かるので、診断区間の中は許可の一覧と読み取りの範囲（対象と作業フォルダの下。
      agent_read_ok）、診断区間の後は封印でサブエージェントの呼び出しを道具によらず止める。
      真偽値の true（背景の要求）は、スキルが一度も求めない形なので通さない"""
    if not isinstance(tool_input, dict) or not set(tool_input) <= allow.agent_input_keys:
        return "deny.agent"
    subagent = tool_input.get("subagent_type")
    if not isinstance(subagent, str) or subagent not in allow.agents:
        return "deny.agent"
    if not agent_background_ok(tool_input):
        return "deny.agent_background"
    return None


def ask_check(tool_input, allow):
    """AskUserQuestion の tool_input を確かめる。通すなら None、止めるなら符号。
    直下に利用者の回答を入れる欄（ask_denied_keys。answers・annotations）があれば deny.ask_answers（モデルが回答を書き込んだ
    呼び出し）。ほかは許可する欄の一覧で縛る: 直下は ask_input_keys（questions は配列で必須）、問は ask_question_keys（object）、
    選択肢は ask_option_keys（options は配列で、各要素は object）。一覧の外の欄（preview・metadata など）と形の違いは
    deny.ask_fields（問の正規形の外の欄は問のハッシュに入らないので、利用者に見える文を縛れない）"""
    if not isinstance(tool_input, dict):
        return "deny.ask_fields"
    if set(tool_input) & allow.ask_denied_keys:
        return "deny.ask_answers"
    if not set(tool_input) <= allow.ask_input_keys:
        return "deny.ask_fields"
    questions = tool_input.get("questions")
    if not isinstance(questions, list):
        return "deny.ask_fields"
    for question in questions:
        if not isinstance(question, dict) or not set(question) <= allow.ask_question_keys:
            return "deny.ask_fields"
        options = question.get("options", [])
        if not isinstance(options, list):
            return "deny.ask_fields"
        for option in options:
            if not isinstance(option, dict) or not set(option) <= allow.ask_option_keys:
                return "deny.ask_fields"
    return None


def ask_allowed(tool_input, allow):
    """ask_check が通すか（封印のモードの判定と、bash の段との突き合わせが使う）"""
    return ask_check(tool_input, allow) is None


def nested_key(value, key, depth=0):
    """value の中（入れ子の object と配列）に key の鍵があるか。深すぎる入れ子はあるとみなす"""
    if depth > 64:
        return True
    if isinstance(value, dict):
        return any(name == key or nested_key(item, key, depth + 1) for name, item in value.items())
    if isinstance(value, list):
        return any(nested_key(item, key, depth + 1) for item in value)
    return False


def bash_home(env, windows=None):
    """bash の段（guard.sh の guard_home・入口のスクリプト・seal.sh・bb.sh の bb_init_paths）が
    ホームに使う綴り（確かめられなければ None）。MSYS・Cygwin（python の段は Windows）のホームは USERPROFILE だけ（HOME の値は使わない。
    python の Path.home() と同じ場所）。Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが
    在れば HOME の値は作業ディレクトリの下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（None）。
    POSIX は今のまま（HOME。空なら None）"""
    env = env if isinstance(env, dict) else {}
    windows = os.name == "nt" if windows is None else windows
    if windows:
        profile = env.get("USERPROFILE")
        home = normalize_entry(profile) if isinstance(profile, str) and profile else ""
        return home if home and os.path.isdir(home) else None
    home = env.get("HOME")
    return home if isinstance(home, str) and home else None


def base_mismatch(deps):
    """bash の段が使うホームの基点（bash_home。guard.sh の guard_home と同じ規則）と、python の段のホーム側の基点（Windows は
    USERPROFILE）が食い違うか。bash の段がホームを確かめられないときは比べない（bash の段は診断区間の外として通す）"""
    home = bash_home(deps.env)
    if home is None:
        return False
    try:
        bash_base = os.path.realpath(os.path.join(home, *deps_mod.HOME_BASE_RELATIVE))
    except (OSError, ValueError):
        return True
    return os.path.normcase(bash_base) != os.path.normcase(paths.home_base(deps))


def record_witness(data, sid, deps, run_id, plan_hash, nonce, timeout_ms, budget=None):
    """B26: 制御面の発行の記録（run_id・plan_hash が一致・期限内・未消費）を確かめて witness を書く。
    書けたら None、だめなら止める符号（deny.nonce_unknown・deny.witness_write。予算を超えたら書かずに deny.deadline）"""
    digest = jsonio.sha256_hex(nonce)
    base = paths.home_base(deps)
    try:
        record = safe_io.read_json(paths.nonce_path(deps, sid, nonce), base=base, max_bytes=65536)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return "deny.nonce_unknown"
    if schema.validate(record, schema.NONCE_RECORD):
        return "deny.nonce_unknown"
    if record["nonce_sha256"] != digest or record["run_id"] != run_id or record["plan_hash"] != plan_hash or record["consumed_at"] is not None:
        return "deny.nonce_unknown"
    now = deps.now()
    if now < jsonio.parse_iso_utc(record["issued_at"]) or now > jsonio.parse_iso_utc(record["expires_at"]):
        return "deny.nonce_unknown"
    witness_path = paths.witness_path(deps, sid, nonce)
    if safe_io.exists(witness_path):
        # 使い捨て: 同じ nonce の witness があれば（同じ命令の 2 回目・消費済み・壊れた記録）上書きせずに止める
        return "deny.nonce_used"
    witness = {
        "schema": "bb.witness/1",
        "run_id": run_id,
        "plan_hash": plan_hash,
        "nonce_sha256": digest,
        "session_id": sid,
        "permission_mode": _short(data.get("permission_mode"), 256),
        "agent_context": agent_context(data),
        "tool_use_id": _short(data.get("tool_use_id"), 256),
        "bash_timeout_ms": timeout_ms,
        "observed_at": jsonio.iso_utc(now),
        "consumed_at": None,
    }
    if schema.validate(witness, schema.WITNESS):
        return "deny.witness_write"
    if budget is not None and not budget.ok():
        return "deny.deadline"
    try:
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.witness_dir(deps, sid), roots)
        safe_io.write_json(witness_path, witness, roots)
    except Exception:
        return "deny.witness_write"
    return None


def shell_input(tool, tool_input, allow):
    """シェルの道具の入力の検査。(命令の文字列か None, 止める符号か None)。command の欄は
    tool_input の直下にちょうど 1 回だけ（入れ子の command は止める）、直下の鍵はその道具の input_keys の中だけ"""
    field = allow.field(tool, "command") or "command"
    command = tool_input.get(field) if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return None, "deny.bash_form"
    if any(nested_key(item, field) for item in tool_input.values()):
        return command, "deny.bash_form"
    if not set(tool_input) <= allow.input_keys(tool):
        return command, "deny.input_keys"
    return command, None


def _decide_command(data, win, sid, deps, plugin_root, allow, budget=None):
    """シェルの道具（Bash・PowerShell）の判定。(判定, 命令の文字列か None)。command の欄は tool_input の
    直下にちょうど 1 回だけ（入れ子の command は止める）、直下の鍵は input_keys の中だけ。
    B32 は診断区間の印の run_id と一致するときだけ"""
    tool = data["tool_name"]
    tool_input = data.get("tool_input")
    command, failure = shell_input(tool, tool_input, allow)
    if failure is not None:
        return _deny(failure, deps, sid), command
    forms = [allow.close_form, allow.canary_form] + list(allow.forms)
    matched = match_command(command, plugin_root, allow, forms)
    if matched is None:
        return _deny("deny.bash_form", deps, sid), command
    form_id, rest = matched
    if form_id == allow.close_form[0]:
        if option_values(rest).get("--run") != win.get("run_id"):
            return _deny("deny.bash_form", deps, sid), command
        return Decision(0, "allow.close"), command
    if form_id == allow.canary_form[0]:
        return _deny("deny.canary", deps, sid), command
    # 診断区間の中の bb.sh の命令（B04〜B31）は、--run が診断区間の印の run_id と一致するときだけ通す
    # （別のセッションの実行を終える・状態を動かす呼び出しを止める。B26 は nonce の束縛に加えて）
    if option_values(rest).get("--run") != win.get("run_id"):
        return _deny("deny.other_run", deps, sid), command
    if form_id == allow.probe_form_id:
        # input.timeout が無い道具（PowerShell）は B26 を止める。背景の欄は input_keys に無ければ
        # 鍵の一覧の照らしで止まっている（Bash の run_in_background）
        timeout_field = allow.field(tool, "timeout")
        background_field = allow.field(tool, "background")
        timeout = tool_input.get(timeout_field) if timeout_field else None
        background = tool_input.get(background_field, False) if background_field else False
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= TIMEOUT_MAX_MS or background is not False:
            return _deny("deny.bash_form", deps, sid, reason_key="deny.probe_args"), command
        values = option_values(rest)
        code = record_witness(data, sid, deps, values.get("--run"), values.get("--plan-hash"), values.get("--nonce"), timeout, budget)
        if code is not None:
            return _deny(code, deps, sid), command
    return Decision(0, "allow.form." + form_id), command


def decide_sealed(data, sid, deps, plugin_root, allow=None):
    """封印のモードの判定（guard.sh の guard_sealed と同じ規則）。(判定, 命令の文字列か None)。
    通すのは高速許可の道具（Read・Grep・Glob はパスの欄の検査つき）・進捗の道具（フックの環境の入口の値が progress_entrypoints の
    ときだけ）・AskUserQuestion（回答の欄と許可する欄の一覧の検査つき）と、封印した実行の B31 だけ。ほかは SEAL_LINES で
    止める。入力の最上位に agent_id がある呼び出し（診断区間を終えた後も動くサブエージェント）は、道具によらず止める"""
    denied = Decision(2, "deny.sealed", list(SEAL_LINES))
    if subagent_call(data):
        return denied, None
    try:
        allow = load_allowlist() if allow is None else allow
    except AllowlistError:
        return denied, None
    tool = data["tool_name"]
    tool_input = data.get("tool_input")
    if tool in allow.fast:
        if path_fields_ok(tool, tool_input, data.get("cwd")):
            return Decision(0, "allow.sealed_fast"), None
        return denied, None
    if tool in allow.progress:
        if allow.progress_allowed(tool, deps.env):
            return Decision(0, "allow.sealed_fast"), None
        return denied, None
    if tool == "AskUserQuestion":
        # 回答の欄と許可する欄の一覧の検査（ask_allowed）つきで通す
        if ask_allowed(tool_input, allow):
            return Decision(0, "allow.sealed_ask"), None
        return denied, None
    if tool not in allow.shells() or not isinstance(tool_input, dict):
        return denied, None
    command, failure = shell_input(tool, tool_input, allow)
    if failure is not None:
        return denied, command
    seal, _status = window.read_seal(deps, sid)
    forms = [(form_id, pattern) for form_id, pattern in allow.forms if form_id == SEAL_END_FORM_ID]
    matched = match_command(command, plugin_root, allow, forms)
    if seal is None or matched is None or option_values(matched[1]).get("--run") != seal["run_id"]:
        return denied, command
    return Decision(0, "allow.sealed_end"), command


def _within_budget(decision, deps, sid, budget):
    """予算を超えたら許可を止めに替える（許可の記録を書かない。guard.sh の締め切りと同じ向き）"""
    if decision.exit_code == 0 and decision.verdict == "allow" and not budget.ok():
        return _deny("deny.deadline", deps, sid)
    return decision


def decide_window(raw, sid, deps, plugin_root, allow=None, budget=None):
    """guard.py --phase window の判定（上から順に判定する）。guard.sh は自分の印を見つけたときだけここに来るので、
    基点の食い違いと、印を読み直せないこと（同じ理由が多い）は止める側に倒す。budget は締め切りの予算（--remain の残りより短い）"""
    budget = UNLIMITED if budget is None else budget
    data, failure = parse_input(raw, sid)
    if failure is not None:
        decision = _deny(failure, deps, sid)
        log_decision(deps, sid, "?", decision, budget=budget)
        return decision
    tool = data["tool_name"]
    tool_use_id = data.get("tool_use_id")
    if base_mismatch(deps):
        decision = _deny("deny.base_mismatch", deps, sid)
        log_decision(deps, sid, tool, decision, None, tool_use_id, budget)
        return decision
    win, status = window.read_window(deps, sid)
    if status != window.STATUS_OK and window.is_sealed(deps, sid):
        # 診断区間の外にある（印が無い・壊れた・期限切れ）間は、封印があれば封印のモード
        decision, command = decide_sealed(data, sid, deps, plugin_root, allow)
        decision = _within_budget(decision, deps, sid, budget)
        log_decision(deps, sid, tool, decision, command, tool_use_id, budget)
        return decision
    if status == window.STATUS_MISSING:
        decision = _deny("deny.marker_missing", deps, sid)
        log_decision(deps, sid, tool, decision, None, tool_use_id, budget)
        return decision
    if status != window.STATUS_OK:
        code = "pass.expired" if status == window.STATUS_EXPIRED else "pass.marker_invalid"
        decision = Decision(0, code, [OUTSIDE_LINES[code]])
        log_decision(deps, sid, tool, decision, None, tool_use_id, budget)
        return decision
    command = None
    try:
        allow = load_allowlist() if allow is None else allow
    except AllowlistError:
        decision = _deny("deny.internal", deps, sid)
        log_decision(deps, sid, tool, decision, None, tool_use_id, budget)
        return decision
    tool_input = data.get("tool_input")
    if tool in allow.always_deny:
        decision = _deny("deny.edit_family", deps, sid)
    elif tool not in allow.names:
        # 表に無い名前のシェル（ほかの面のシェルの道具など）も、表に無い道具と同じく止める
        decision = _deny("deny.not_allowed", deps, sid)
    elif tool in allow.progress:
        # 進捗の道具は、フックの環境の入口の値が progress_entrypoints のときだけ通し、ほかの面では
        # 許可の一覧の外として止める
        if allow.progress_allowed(tool, deps.env):
            decision = Decision(0, "allow.fast")
        else:
            decision = _deny("deny.not_allowed", deps, sid)
    elif tool in allow.fast:
        if not path_fields_ok(tool, tool_input, data.get("cwd")):
            decision = _deny("deny.network_path", deps, sid)
        elif tool in AGENT_READ_TOOLS and subagent_call(data) and not agent_read_ok(tool, tool_input, data.get("cwd"), win, plugin_root=plugin_root):
            # サブエージェントの読み取りは、対象と作業フォルダの下と関門の文書だけ（文字列の検査の後に実体パスで見る）
            decision = _deny("deny.agent_read_scope", deps, sid)
        else:
            decision = Decision(0, "allow.fast")
    elif tool in allow.shells():
        decision, command = _decide_command(data, win, sid, deps, plugin_root, allow, budget)
    elif tool == "Write":
        file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
        if write_allowed(file_path, win, deps, allow):
            decision = Decision(0, "allow.write")
        else:
            decision = _deny("deny.write_area", deps, sid)
    elif tool == "Agent":
        denied = agent_check(tool_input, allow)
        if denied is None:
            decision = Decision(0, "allow.agent")
        else:
            decision = _deny(denied, deps, sid)
    elif tool == "AskUserQuestion":
        denied = ask_check(tool_input, allow)
        if denied is None:
            decision = Decision(0, "allow.ask")
        else:
            decision = _deny(denied, deps, sid)
    elif tool == "Skill":
        skill = tool_input.get("skill") if isinstance(tool_input, dict) else None
        if isinstance(skill, str) and skill in allow.skills:
            decision = Decision(0, "allow.skill")
        else:
            decision = _deny("deny.skill", deps, sid)
    else:
        decision = _deny("deny.not_allowed", deps, sid)
    decision = _within_budget(decision, deps, sid, budget)
    log_decision(deps, sid, tool, decision, command, tool_use_id, budget)
    return decision


# ---- 診断区間を始める前の自己確認（guard.py --phase canary）----

_ATTENDED = re.compile(r"[A-Za-z0-9]{0,8}")


def hook_facts(deps):
    """canary の記録に残すフックの環境の事実（どれも形を確かめた値か null）"""
    env = deps.env if isinstance(deps.env, dict) else {}
    attended = env.get("CLAUDE_CODE_SESSION_ATTENDED")
    return {
        "hook_entrypoint": surface.clean_entrypoint(env.get("CLAUDE_CODE_ENTRYPOINT")),
        "hook_attended": attended if isinstance(attended, str) and _ATTENDED.fullmatch(attended) else None,
    }


def seen_record(run_id, root_sha256, deps):
    return {"schema": "bb.canary-seen/1", "run_id": run_id, "plugin_root_sha256": root_sha256, "observed_at": jsonio.iso_utc(deps.now())}


def write_canary_seen(deps, sid, run_id, plugin_root):
    """pending のある基点（deps の基点）の control/{sid}/canary-seen/{プラグインのルートの SHA-256}.json を書く（置き換え）。
    書けたら True"""
    try:
        root_sha = surface.plugin_root_sha256(plugin_root)
        record = seen_record(run_id, root_sha, deps)
        if schema.validate(record, schema.CANARY_SEEN):
            return False
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.canary_seen_dir(deps, sid), roots)
        safe_io.write_json(paths.canary_seen_path(deps, sid, root_sha), record, roots)
    except Exception:
        return False
    return True


def canary_parts(tool, tool_input, allow):
    """B02 の形の命令の (ENTRY, run_id, nonce, 命令の文字列) か None（ENTRY の一致は見ない。診断区間の前の自己確認なので、鍵の一覧の
    照らし〔診断区間の中の規則〕は当てない。今の CLI の canary の段と同じく command の欄だけを見る）"""
    field = allow.field(tool, "command") or "command"
    command = tool_input.get(field) if isinstance(tool_input, dict) else None
    parts = split_command(command)
    if parts is None or not allow.canary_form[1].fullmatch(parts[1]):
        return None
    values = option_values(parts[1])
    return parts[0], values.get("--run"), values.get("--nonce"), command


def decide_canary(raw, sid, env_flags, deps, plugin_root, allow=None, budget=None):
    """B02 の形で pending があり run_id が一致して期限内なら、ENTRY の一致によらず canary-seen を書き、ENTRY が
    フックの CLAUDE_PLUGIN_ROOT の bb.sh と一致すれば canary.json を書いて止める（同じルートの古い実行の記録は置き換える）。
    それ以外は通す（診断区間の外）。入力の上限・読めない入力は診断区間の中と同じく止める。予算を超えたら何も書かずに通す"""
    budget = UNLIMITED if budget is None else budget
    data, failure = parse_input(raw, sid)
    if failure is not None:
        # 読めない入力の止めは、診断区間の中と同じ理由文（停止ファイルの行を出す符号なら、その行も付ける）
        return Decision(2, failure, deny_lines_anyway(REASONS[failure], deps, sid, failure))
    passed = Decision(0, "pass.no_window")
    allow = load_allowlist() if allow is None else allow
    tool = data["tool_name"]
    if tool not in allow.shells():
        return passed
    found = canary_parts(tool, data.get("tool_input"), allow)
    if found is None:
        return passed
    entry, run_id, nonce, command = found
    pending, status = window.read_pending(deps, nonce)
    if pending is None or status != window.STATUS_OK or pending.get("run_id") != run_id:
        return passed
    if not budget.ok():
        # 時間切れの事実だけを残す（canary-seen と canary.json は書かない。セッションのフォルダが無ければ記録もしない）
        decision = Decision(0, "pass.deadline")
        log_decision(deps, sid, tool, decision, command, data.get("tool_use_id"), budget)
        return decision
    seen = write_canary_seen(deps, sid, run_id, plugin_root)
    if not entry_matches(entry, plugin_root, allow.entry_relative):
        # ほかの写しのプラグインの bb.sh を指す命令（canary-seen だけを残す。B03 が 2 つ以上を数えたら診断区間を始めない）
        return passed
    decision = Decision(2, "deny.canary", [CANARY_MESSAGE])
    record = {
        "schema": "bb.canary/1",
        "run_id": run_id,
        "nonce_sha256": jsonio.sha256_hex(nonce),
        "session_id": sid,
        "permission_mode": _short(data.get("permission_mode"), 256),
        "agent_context": agent_context(data),
        "agent_id": _short(data.get("agent_id"), 256),
        "env_flags": env_flags if isinstance(env_flags, str) and ENV_FLAGS_RE.fullmatch(env_flags) else "X",
        "tool_use_id": _short(data.get("tool_use_id"), 256),
        "observed_at": jsonio.iso_utc(deps.now()),
        "decision": "deny",
        "tool_name": tool,
    }
    record.update(hook_facts(deps))
    try:
        if not seen:
            raise ValueError("canary-seen を書けません")
        if schema.validate(record, schema.CANARY):
            raise ValueError("canary の記録の形が違います")
        if not budget.ok():
            raise ValueError("予算を超えました")
        roots = paths.roots(deps)
        safe_io.ensure_dir(paths.session_dir(deps, sid), roots)
        safe_io.write_json(paths.canary_path(deps, sid), record, roots)
    except Exception:
        decision.lines.append(names.DISPLAY_PREFIX + "自己確認の記録（canary.json）を書けませんでした（診断区間は始まりません）")
    log_decision(deps, sid, tool, decision, command, data.get("tool_use_id"), budget)
    return decision


# ---- AskUserQuestion の回答の記録（guard.py --phase answer。PostToolUse）----


def ask_pre_allowed(deps, sid, tool_use_id):
    """そのセッションの hook.jsonl に、同じ tool_use_id の AskUserQuestion の allow.ask（PreToolUse の診断区間の中の判定）が
    あるか。記録が無い・読めない（リンク・上限を超える大きさを含む）ときは False（記録しない側に倒す。PreToolUse が打ち切られた・
    素通りした呼び出しの回答を記録しない）"""
    try:
        data = safe_io.read_bytes(paths.hook_log_path(deps, sid), base=paths.home_base(deps), max_bytes=HOOK_LOG_MAX_BYTES)
    except (safe_io.SafeIOError, OSError, ValueError):
        return False
    needle = ('"%s"' % tool_use_id).encode("utf-8")
    for line in data.split(b"\n"):
        if needle not in line:
            continue
        try:
            record = jsonio.loads(line)
        except jsonio.JsonError:
            continue
        if (
            isinstance(record, dict)
            and record.get("schema") == "bb.hook/1"
            and record.get("tool") == "AskUserQuestion"
            and record.get("decision") == "allow"
            and record.get("code") == "allow.ask"
            and record.get("tool_use_id") == tool_use_id
        ):
            return True
    return False


def _answers_of(data):
    """(回答〔問の文 → 文字列か文字列の配列。配列は Desktop の Code の面の複数選択。値の読み方は core/askbind の answer_item〕,
    出どころ) か (None, None)。入力の answers の欄を先に見て、無ければ tool_response の answers"""
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict) and isinstance(tool_input.get("answers"), dict):
        return tool_input["answers"], "tool_input.answers"
    response = data.get("tool_response")
    if isinstance(response, dict) and isinstance(response.get("answers"), dict):
        return response["answers"], "tool_response"
    return None, None


def decide_answer(raw, sid, deps, budget=None):
    """AskUserQuestion の PostToolUse。そのセッションが診断区間の中にあって、hook.jsonl に同じ tool_use_id の allow.ask
    （PreToolUse の判定）があるときだけ、問の正規形の SHA-256・選ばれた回答
    （選択肢の label と一致すればその label、一致しなければ other と自由記入の SHA-256）・tool_use_id・時刻を
    control/{sid}/answers/{tool_use_id}.json に書く（askbind.build_record・write_record。safe_io の規則）。自由記入と問の本文は
    残さない。回答が取れない・形が違う・tool_use_id の形が違う・allow.ask が無いときは記録しない。道具の呼び出しは止めない
    （常に終了コード 0）。判定の符号は hook.jsonl に残す（回答の中身は残さない）。予算を超えたら書かない"""
    budget = UNLIMITED if budget is None else budget
    data, failure = parse_input(raw, sid)
    if failure is not None:
        return Decision(0, "post.unreadable")
    tool = data["tool_name"]
    tool_use_id = data.get("tool_use_id")
    if tool != "AskUserQuestion" or data.get("hook_event_name") != "PostToolUse":
        return Decision(0, "post.not_ask")
    _win, status = window.read_window(deps, sid)
    if status != window.STATUS_OK:
        decision = Decision(0, "post.no_window")
    elif not isinstance(tool_use_id, str) or not schema.matches(askbind.TOOL_USE_ID, tool_use_id):
        decision = Decision(0, "post.bad_tool_use_id")
    elif not ask_pre_allowed(deps, sid, tool_use_id):
        # PreToolUse の allow.ask が無い（打ち切られた・素通りした・止めた・記録を読めない）呼び出しは記録しない
        decision = Decision(0, "post.no_pre")
    else:
        answers, source = _answers_of(data)
        tool_input = data.get("tool_input")
        questions = tool_input.get("questions") if isinstance(tool_input, dict) else None
        if answers is None:
            decision = Decision(0, "post.no_answers")
        else:
            try:
                record = askbind.build_record(tool_use_id, jsonio.iso_utc(deps.now()), questions, answers, source)
            except askbind.AskShapeError:
                record = None
            if record is None:
                decision = Decision(0, "post.shape")
            elif not budget.ok():
                decision = Decision(0, "post.deadline")
            else:
                try:
                    written = askbind.write_record(deps, sid, record)
                except Exception:
                    written = None
                if written is None:
                    decision = Decision(0, "post.write_failed", [names.DISPLAY_PREFIX + "回答の記録を書けませんでした（answers）"])
                else:
                    decision = Decision(0, "post.recorded" if written else "post.duplicate")
    log_decision(deps, sid, tool, decision, None, tool_use_id if isinstance(tool_use_id, str) else None, budget)
    return decision


# ---- 入口 ----

_REMAIN = re.compile(r"[0-9]{1,3}")


def parse_args(argv):
    """--phase X --sid Y --env-flags Z [--remain N] の固定の形（argparse を使わない。起動を速くし、余分な引数を受け付けない）。
    (段, session_id, 環境の印, 締め切りの残りの秒か None) か None。環境の印が ENV_FLAGS の外なら X（B03 は合格にしない）。
    残りは 0〜REMAIN_MAX_S の整数（guard.sh の guard_remaining の値）"""
    argv = list(argv)
    if len(argv) < 6 or argv[0] != "--phase" or argv[2] != "--sid" or argv[4] != "--env-flags":
        return None
    phase, sid, flags = argv[1], argv[3], argv[5]
    rest = argv[6:]
    remain = None
    if rest[:1] == ["--remain"]:
        if len(rest) < 2 or not _REMAIN.fullmatch(rest[1]) or int(rest[1]) > REMAIN_MAX_S:
            return None
        remain = int(rest[1])
        rest = rest[2:]
    if rest:
        return None
    if phase not in PHASES or not usable_session_id(sid):
        return None
    return phase, sid, flags if flags in ENV_FLAGS else "X", remain


def _write_lines(stream, lines):
    if not lines:
        return
    try:
        stream.write("\n".join(lines) + "\n")
        stream.flush()
    except Exception:
        pass


def main(argv=None, deps=None, stdin=None, stderr=None, plugin_root=None, allow=None):
    """終了コード（0 か 2）を返す。deps・stdin・stderr・plugin_root・allow は試験の注入口（CLI の引数からは渡せない）"""
    stderr = sys.stderr if stderr is None else stderr
    parsed = parse_args(sys.argv[1:] if argv is None else list(argv))
    if parsed is None:
        _write_lines(stderr, [names.DISPLAY_PREFIX + "フックの内部の誤りです（guard.py の引数の形が違います）"])
        return 2
    phase, sid, flags, remain = parsed
    try:
        deps = deps_mod.default_deps() if deps is None else deps
        # 起動からの経過で測る予算（残りが無い直の呼び出しは締め切り − 1 秒を残りとする）
        budget = Budget(DEADLINE_S - 1 if remain is None else remain, getattr(deps, "monotonic", None))
        plugin_root = envpolicy.get_plugin_root() if plugin_root is None else plugin_root
        raw = read_input(sys.stdin.buffer if stdin is None else stdin)
        if phase == "window":
            decision = decide_window(raw, sid, deps, plugin_root, allow, budget)
        elif phase == "answer":
            decision = decide_answer(raw, sid, deps, budget)
        else:
            # 入口のスクリプトの印（B・E）と guard.sh の PATH の印（R）に、この処理の環境の F・S・O・P を足す（B03 は空のときだけ合格）
            decision = decide_canary(raw, sid, flags + envpolicy.hook_env_flags(), deps, plugin_root, allow, budget)
    except Exception as exc:
        if phase == "window":
            reason = REASONS["deny.internal"] + "・" + exc.__class__.__name__
            # 判定の失敗なので停止ファイルの行も出す（基点を決められなければ、ホームからの綴りで場所を示す）
            lines = deny_lines_anyway(reason, deps, sid, "deny.internal")
            decision = Decision(2, "deny.internal", lines)
        elif phase == "answer":
            decision = Decision(0, "post.internal", [names.DISPLAY_PREFIX + "回答の記録で想定外の失敗がありました（" + exc.__class__.__name__ + "。記録していません）"])
        else:
            decision = Decision(0, "pass.no_window", [names.DISPLAY_PREFIX + "フックの自己確認で想定外の失敗がありました（" + exc.__class__.__name__ + "）"])
    _write_lines(stderr, decision.lines)
    if phase == "answer":
        # PostToolUse は道具の呼び出しの後なので止めない（終了コード 2 は理由文をモデルに返すだけになる）
        return 0
    return decision.exit_code if decision.exit_code in (0, 2) else 2


if __name__ == "__main__":
    sys.exit(main())
