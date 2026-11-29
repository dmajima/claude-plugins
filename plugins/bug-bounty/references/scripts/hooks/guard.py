# bug-bounty の窓のフックの python の段（08-impl-contracts の 3.3。起動は guard.sh だけが行う）
#   "<記録した python>" -I -B "<scripts>/hooks/guard.py" --phase <window|canary|answer> --sid <session_id> --env-flags <B・E・BE・空>
#     [--remain <締め切りの残りの秒>]
# 標準入力はフックの入力の全体（guard.sh が読んだ先頭と残り）。標準出力には何も出さない。終了コードは 0（通す）か 2（止める）だけ
# - answer: AskUserQuestion の PostToolUse。窓が開いていて、hook.jsonl に同じ tool_use_id の allow.ask があるときだけ回答を
#   control/{sid}/answers/ に記録する（LD-86 の (1)・LD-95 の (2)。常に 0）
# - window: 窓の中の判定（3.3 の 1〜10）。判定を control/{sid}/hook.jsonl に追記する（本文・命令の全文・環境変数は残さない）。
#   python の段で窓が開いていない（印が無い・壊れた・期限切れ）と分かり、封印があれば封印のモードで判定する（LD-87 の (2)）
# - canary: 窓を開く前の自己確認。B02 を止めて control/{sid}/canary.json に記録する（B03 が照合して窓を開く。LD-43）。pending が
#   当たったら、ENTRY の一致によらず control/{sid}/canary-seen/{プラグインのルートの SHA-256}.json も書く（LD-122 の (1)）
# - シェルの道具は許可名の /2 の command_tools（core/surface.py の AllowTable）で扱う: 錨の無いセッションは side が host の名前だけ
#   （vm の名前は表に無い道具と同じく止める）・tool_input の直下の鍵は input_keys の中だけ（LD-114 の (2)(3)）
# - 締め切り（LD-121 の (3)）: --remain の残りより 3 秒短い予算（起動からの monotonic）を超えたら、許可の記録・回答の記録・witness・
#   canary の記録を書かずに終える（窓の中は deny.deadline で止め、canary と回答の記録は書かずに通す）。判定の記録の行には判定に
#   かかった時間（elapsed_ms）を残す（LD-121 の (5)）
# 使う core は safe_io・window・jsonio と、それらが使う paths・schema・deps・envpolicy・askbind と、綴りの判定の netspell と、
# 面の表と許可名の /2 の読み方の surface だけ（起動を速くする。2.2）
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
from core import askbind, jsonio, netspell, paths, safe_io, schema, surface, window  # noqa: E402

INPUT_LIMIT = 262144
DRAIN_LIMIT = 64 * 1024 * 1024
ALLOWLIST_MAX_BYTES = 1024 * 1024
# LD-95 の (2): 回答の記録の前に読む hook.jsonl の上限（1 行は 300 バイトほど。超えたら記録しない側に倒す）
HOOK_LOG_MAX_BYTES = 16 * 1024 * 1024
TIMEOUT_MAX_MS = 600000
# hooks.json の段の印（BASH_ENV・ENV）。python の段が envpolicy.hook_env_flags で F・S・O・P を足す（LD-56 の (2)）
ENV_FLAGS = ("", "B", "E", "BE")
ENV_FLAGS_RE = re.compile(r"[BEXFSOP]{0,8}")
PHASES = ("window", "canary", "answer")
# 錨の無いセッションのシェルの道具（許可名の /2 の command_tools の side が host の名前。試験で表との一致を確かめる）と、
# その有効な conditional（command_tools の名前は bb_forms。13-desktop-contracts の 2.2）
COMMAND_TOOLS = ("Bash", "PowerShell")
CONDITIONAL_RULES = {"Bash": "bb_forms", "PowerShell": "bb_forms", "Write": "write_areas", "Agent": "agents", "Skill": "skills", "AskUserQuestion": "ask_fields"}
ENTRY_FORBIDDEN = ('"', "$", "`", "\\")
# LD-121: guard.sh の締め切り（秒）と、python の予算を残りより短くする幅（秒）。--remain が無いときの残りは締め切り − 1 秒
DEADLINE_S = 20
BUDGET_MARGIN_S = 3
REMAIN_MAX_S = 60

CANARY_MESSAGE = "bug-bounty: フックの自己確認です。想定どおり止めました"
DENY_HEAD = "bug-bounty: 診断の窓の中なので止めました（"
DENY_TAIL = "）。窓の中で使えるのは bb.sh 経由だけです"
# 理由文には許可形の命令を書かない（LD-56 の (1)）。止めた理由の短い説明だけ
REASONS = {
    "deny.input_limit": "フックの入力が上限（256 KiB）を超えています",
    "deny.parse_error": "フックの入力を読めません",
    "deny.edit_family": "Edit・MultiEdit・NotebookEdit は窓の中では常に止めます",
    "deny.not_allowed": "この道具は窓の中で使える道具の一覧にありません",
    "deny.bash_form": "Bash・PowerShell の命令が許可形と一致しません",
    "deny.probe_args": "probe run の道具の入力（timeout・背景の実行）が許可の形と一致しません",
    "deny.canary": "窓の中では自己確認の命令を使いません",
    "deny.nonce_unknown": "probe run の nonce の発行の記録がありません（期限切れ・消費済み・計画の不一致を含みます）",
    "deny.nonce_used": "probe run の nonce は使い捨てです（同じ nonce の witness が既にあります）",
    "deny.witness_write": "probe run の witness を書けません",
    "deny.write_area": "Write の書き先が許可領域の外です",
    "deny.network_path": "パスの欄が、UNC などのネットワークや装置の場所の綴り（区切りが 2 つ続く形・NT の名前空間の接頭辞・Windows でない OS の /net の自動マウントの場所。/net は . と .. を解いた綴りと、作業ディレクトリと結んだ相対の綴りでも見ます。作業ディレクトリが分からないときは . と .. を含む相対の綴りも止めます。Windows でない OS では ~ で始まる綴りも止めます。Glob は path と pattern をつないだ綴りでも見ます）を含むか、文字列ではありません",
    "deny.other_run": "窓を開いた実行と違う実行 ID の命令です",
    "deny.agent": "Agent の呼び出しが許可の形と一致しません",
    "deny.ask_answers": "AskUserQuestion の入力に回答の欄（answers・annotations）があります（回答は利用者が選びます）",
    "deny.ask_fields": "AskUserQuestion の入力に、許可する欄（問と選択肢の欄の一覧）の外の欄があるか、形が違います",
    "deny.skill": "Skill の名前が許可名と一致しません",
    "deny.base_mismatch": "HOME と python の段のホーム側の基点が食い違っています",
    "deny.marker_missing": "python の段で窓の印を読み直せません",
    "deny.internal": "フックの判定で想定外の失敗がありました",
    # LD-114 の (2)(3)・LD-121・LD-125（13-desktop-contracts の 4.9 の O2 が決める符号）
    "deny.input_keys": "シェルの道具の入力に、許可名の一覧（input_keys）の外の欄があります",
    "deny.side": "このセッションでは、このシェルの道具を使いません（作業フォルダの側のシェルだけを使います）",
    "deny.deadline": "フックの判定が時間内に終わりませんでした",
    "deny.open": "窓を開く段の記録（端末の封印・窓の写し・判定の記録）を書けません",
    "deny.pre_open": "窓を開く前は、bb.sh の命令は窓を開く命令（canary check）の形だけを使います",
}
OUTSIDE_LINES = {
    "pass.no_window": "bug-bounty: 窓の印が見つからないので、窓の外として扱います",
    "pass.marker_invalid": "bug-bounty: 窓の印が読めないか壊れているので、窓の外として扱います",
    "pass.expired": "bug-bounty: 窓の期限が切れているので、窓の外として扱います",
}
# LD-87 の (2): 封印のモードで止めたときの 2 行の固定の文（guard.sh の guard_seal_deny と同じ。解除の方法・命令は書かない）
SEAL_LINES = ("bug-bounty: 診断の後のセッションのため止めました（封印）", "新しいセッションで作業してください")
# 封印のモードで通す bb.sh の命令（封印した実行の B31 だけ）
SEAL_END_FORM_ID = "B31"

# LD-88: パスの欄（ファイルシステムに触れる前に文字列だけで確かめる。Write の file_path は write_allowed が見る）
# 範囲: head は先頭の綴りだけ（Read の file_path）、any は位置によらず（Grep の path・Glob の path と pattern。LD-94 の (1)。
# Glob の展開・波括弧の中の綴りも、区切り 2 つと NT の名前空間の接頭辞の形で止める）
PATH_FIELDS = {"Read": (("file_path", "head"),), "Grep": (("path", "any"),), "Glob": (("path", "any"), ("pattern", "any"))}
# Windows の綴りでは / と \ を同じ区切りとして扱う（ほかの OS でも同じ規則で止める側に倒す）
SEPARATORS = ("/", "\\")
_DOUBLE_SEPARATOR = re.compile(r"[/\\][/\\]")
_NT_PREFIX = re.compile(r"[/\\][?][?][/\\]")
# LD-105 の (1)(3): Glob の pattern で、根の直下で引く部分にあれば止める文字（ワイルドカード・波括弧・逃がし・extglob の括弧。
# @(…)・+(…)・!(…)・*(…)・?(…) は括弧で当たる）。LD-106 の (7): path と pattern をつないだ綴りの根の直下の部分にも当てる
GLOB_ROOT_SPECIAL = frozenset("*?[]{}()\\")
# LD-105 の補い: Glob の pattern の逃がし（\ と次の 1 文字。Windows でない OS の glob の書き方）と、波括弧の入れ子の上限
_GLOB_ESCAPE = re.compile(r"\\(.)", re.S)
BRACE_DEPTH_MAX = 16
# LD-98 の (1): JS の String.prototype.trim が先頭と末尾から除く文字（WhiteSpace と LineTerminator。Zs の全部・U+FEFF を含む）。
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

# 許可名の /2 の形（今の欄の形は /1 と同じ。command_tools・file_tools・check_form を足した。13-desktop-contracts の 2 章）
ALLOWLIST = surface.ALLOWLIST_SPEC


class Decision(object):
    """判定。exit_code は 0 か 2、code は 6.4 の符号、lines は標準エラーに出す理由文"""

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
    """window-allowlist.json（5.11）。許可名 = fast_path + progress_tools + conditional のキー"""

    def __init__(self, data):
        errors = schema.validate(data, ALLOWLIST)
        if errors:
            raise AllowlistError("許可名のファイルの形が違います: " + errors[0])
        # /2 の command_tools・file_tools・check_form の規則（core/surface.py）。表は分かれた形の判定で使う
        try:
            self.table = surface.parse_allowlist(data)
        except surface.SurfaceError as exc:
            raise AllowlistError(exc.message)
        self.fast = tuple(data["fast_path"]) + tuple(data["progress_tools"])
        self.conditional = dict(data["conditional"])
        self.always_deny = tuple(data["always_deny"])
        self.skills = tuple(data["skills"])
        self.agents = tuple(data["agents"])
        self.agent_input_keys = frozenset(data["agent_input_keys"])
        # LD-86 の (2): AskUserQuestion の入力で止める欄（利用者の回答を入れる欄）
        self.ask_denied_keys = frozenset(data["ask_denied_keys"])
        # LD-95 の (3): AskUserQuestion の入力で許可する欄（直下・問・選択肢）。回答の欄と重ならない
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
        if set(self.table.names_on("host")) != set(COMMAND_TOOLS):
            raise AllowlistError("錨の無いセッションのシェルの道具が command_tools の host の名前と違います")
        # 錨の無いセッションの許可名（LD-114 の (3)。vm の名前は表に無い道具と同じく止める）
        self.names = self.names_for("host")
        if (self.names | self.names_for("vm")) & frozenset(self.always_deny):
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

    def names_for(self, side):
        """そのセッションの側（host・vm）の許可名（fast_path + progress_tools + その場の有効な conditional の鍵。13-desktop-contracts の 2.2）"""
        return frozenset(self.fast) | frozenset(self.table.effective_conditional(side))

    def shells(self, side):
        """そのセッションの側のシェルの道具の名前（command_tools の side）"""
        return frozenset(self.table.names_on(side))

    def input_keys(self, tool):
        """シェルの道具の tool_input の直下に許す鍵（command_tools の input_keys）"""
        return self.table.input_keys(tool)

    def field(self, tool, role):
        """シェルの道具の入力の欄の名前（command・timeout・background。無ければ None）"""
        return self.table.input_field(tool, role)


class Budget(object):
    """LD-121 の (3): guard.sh から渡された締め切りの残り（秒）より BUDGET_MARGIN_S 短い予算を、起動からの経過（monotonic）で測る。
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


# ---- 文字列の検査と ENTRY の照合（3.1）----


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
    """LD-88: 先頭の 2 文字がどちらも区切り（/ か \\ の混在を含む）の綴りか（UNC・拡張長の接頭辞・装置の名前空間・/ 2 つで始まるホストの綴りが当たる。文字列だけで決め、
    ファイルシステムに触れない。拒否より前に名前解決・SMB・WebDAV が起きる経路を塞ぐ）。
    LD-88 の補い: 区切り 1 つ・? 2 つ・区切り 1 つで始まる NT の名前空間の綴り（区切りは / と \\ の混在を含む）も当たる
    （Windows の CreateFileW は区切り 1 つで始まるこの綴りも受け付け、その先にネットワークの場所を書ける）"""
    if not isinstance(value, str) or len(value) < 2 or value[0] not in SEPARATORS:
        return False
    if value[1] in SEPARATORS:
        return True
    return len(value) >= 4 and value[1:3] == "??" and value[3] in SEPARATORS


def js_trim(value):
    """LD-98 の (1): JS の trim と同じ文字（JS_TRIM_CHARS）を先頭と末尾から除いた文字列"""
    return value.strip(JS_TRIM_CHARS)


def network_anywhere(value):
    """LD-94 の (1): 位置によらず、区切りが 2 つ続く綴り（/ と \\ の混在を含む）か、NT の名前空間の接頭辞の形（区切り・? 2 つ・
    区切り）を含むか（文字列だけ）。波括弧そのものは止めない（波括弧の中のネットワークの綴りは、この 2 つの形で当たる）"""
    return isinstance(value, str) and bool(_DOUBLE_SEPARATOR.search(value) or _NT_PREFIX.search(value))


def _dotted_relative(value):
    """LD-103 の (1): / で始まらない（相対の）値で、/ で分けた部分に . か .. があるか"""
    return not value.startswith("/") and any(part in (".", "..") for part in value.split("/"))


def home_spelling(value):
    """LD-107 の (4): Windows でない OS で、値が ~ で始まるか（~ だけ・~/…・~<名前>/…。値は JS の trim の後に渡す）。Claude Code が
    ~ をホームに展開して開くかは確かめていないので、止める側に倒す（展開されると、相対の綴りとして cwd と結んだ判定が外れる）。
    名前の途中の ~ は当たらない。Windows では当たらない（規則は今のまま）。文字列だけで決める"""
    return not netspell.WINDOWS and isinstance(value, str) and value.startswith("~")


def path_fields_ok(tool, tool_input, cwd=None):
    """LD-88・LD-94・LD-98: Read・Grep・Glob のパスの欄（PATH_FIELDS）が、どれも文字列で、ネットワークの綴りでないか（欄が
    無いのはよい）。値は JS の trim と同じ文字を先頭と末尾から除いてから（LD-98 の (1)）、Read の file_path は先頭の綴り、
    Grep の path と Glob の path・pattern は位置によらず確かめる。どの欄も、Windows でない OS では /net の自動マウントの場所を
    止める（core/netspell.path_network。LD-98 の補い）。/net は、元の綴りの先頭と、. と .. を字句どおりに解いた綴り（解く途中を
    含む）の両方で見る（LD-100 の (1)）。LD-103 の (1): cwd（フックの入力の cwd）が / で始まる絶対パスなら、相対の値は cwd と
    結んでから解く（netspell.path_network の base）。cwd が無い・絶対でないときは、. と .. の部分を含む相対の値を止める
    （Windows でない OS だけ。止める側）。LD-107 の (4): Windows でない OS では、~ で始まる値も止める（home_spelling）。
    LD-104〜LD-106: Glob は path と pattern の組み合わせも見る（glob_join_ok）。文字列だけで決め、realpath・lstat・open などを
    呼ばない"""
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
            if home_spelling(value):
                return False
            if netspell.path_network(value, base=base) or (scope == "any" and network_anywhere(value)):
                return False
            if base is None and not netspell.WINDOWS and _dotted_relative(value):
                return False
    if tool == "Glob":
        return glob_join_ok(tool_input.get("path"), tool_input.get("pattern"), base)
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
    """LD-105 の (1)(3): pattern を anchor（/ で始まる絶対パス。相対の pattern のときだけ使う）と結んで字句どおりに解く途中で、根の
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
    """LD-105 の補い: 最上位にカンマがある波括弧の組の選択肢に、.. の部分を含むものか / で始まるものがあるか（展開すると基点の外へ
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
    """LD-105 の補い: text と、逃がし（\\ と次の 1 文字）を外した綴り（違うときだけ）の並び"""
    unescaped = _GLOB_ESCAPE.sub(r"\1", text)
    return (text,) if unescaped == text else (text, unescaped)


def _glob_joined(anchor, pattern):
    """LD-106 の (7): 基点（/ で始まる絶対パス。path か、相対の path を cwd と結んだもの）と pattern をつないだ綴りの並び。基点の
    末尾と pattern の先頭のどちらにも / が無ければ / を 1 つ挟む綴り（Windows でない OS の結び方）と、LD-105 の (2) と同じく \\ も
    区切りとして扱う綴り（違うときだけ）。pattern が空なら基点だけ（path の部分だけでも展開され得る）"""
    if not pattern:
        return (anchor,)
    spellings = []
    for separators in (("/",), SEPARATORS):
        joined = anchor + ("" if (anchor[-1] in separators or pattern[0] in separators) else "/") + pattern
        if joined not in spellings:
            spellings.append(joined)
    return tuple(spellings)


def glob_join_ok(path, pattern, base):
    """LD-104・LD-105・LD-106 の (7): Glob の path と pattern の組み合わせ（欄ごとの検査は path_fields_ok が先に行う）。値は JS の
    trim と同じ文字を前後から除いてから見る。path が空なら path が無いときと同じ。
    - LD-105 の (2)（LD-104 の (2) を含む）: どの OS でも、path と pattern をつないだ綴り（path の末尾と pattern の先頭のどちらにも
      区切りが無ければ / を 1 つ挟む）に、区切りが 2 つ続く形か NT の名前空間の接頭辞の形（network_anywhere）があれば止める
    - Windows でない OS では、pattern を基点（path が / で始まれば path、相対なら base〔フックの入力の cwd〕と結んだもの。path が
      無ければ base）と結んで字句どおりに解き、/net に届くか（LD-104 の (1)。netspell.path_network の base）、根の直下で引く部分に
      ワイルドカード・波括弧・逃がし・extglob の括弧があれば止める（LD-105 の (1)(3)）。相対の path で base も使えなければ止める。
      LD-105 の補い: 逃がし（\\ と次の 1 文字）を外した綴りでも同じく判定し（逃がした . を 2 つ並べて .. にする形で上がるもの）、
      波括弧の選択肢が .. を含むか / で始まる組（_brace_climbs）も止める
    - LD-106 の (7): Windows でない OS で path があれば、基点と pattern をつないだ綴り（_glob_joined）も 1 つの式として、同じ判定
      （/net・根の直下の部分・波括弧の選択肢。逃がしを外した綴りでも）にかける。上の判定は基点の部分を字句どおりの名前として並べる
      ので、path の側のワイルドカード・波括弧・逃がし・extglob の括弧（path「/n?t/<ホスト>」と pattern「*」など）と、path と
      pattern にまたがる波括弧の組を見ない。Glob が path と pattern を 1 つの式として展開する実装への備え"""
    if not isinstance(pattern, str):
        return True
    pattern = js_trim(pattern)
    path = js_trim(path) if isinstance(path, str) else ""
    if path and pattern:
        separator = "" if (path[-1] in SEPARATORS or pattern[0] in SEPARATORS) else "/"
        if network_anywhere(path + separator + pattern):
            return False
    if netspell.WINDOWS:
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
        if netspell.path_network(variant, base=anchor) or _glob_root_special(variant, anchor) or _brace_climbs(variant):
            return False
    if path:
        for joined in _glob_joined(anchor, pattern):
            for variant in _glob_variants(joined):
                if netspell.path_network(variant) or _glob_root_special(variant, None) or _brace_climbs(variant):
                    return False
    return True


def _below_spelling(file_path, area):
    """file_path の綴りが area（窓の印の work.inbox・work.workspace）の綴りの配下か（文字列だけ。Windows は os.path.normcase で
    大文字小文字と区切りの / と \\ をそろえる）。area がネットワークの綴りなら不可"""
    if not isinstance(area, str) or not area or network_spelling(area) or _has_control(area):
        return False
    want = os.path.normcase(area).rstrip(os.sep)
    return bool(want) and os.path.normcase(file_path).startswith(want + os.sep)


def usable_session_id(sid):
    """窓の鍵に使える session_id（0.2 の形で「.」で始まらない。「.」で始まるフォルダは hooks.json の走査に掛からない）"""
    return schema.is_session_id(sid) and not sid.startswith(".")


def normalize_entry(text):
    """3.1 の 3 の正規化（文字列だけ。ファイルシステムを見ない）: バックスラッシュを / に →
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
    """3.1 の 1・2: 制御文字なし・" がちょうど 2 個・先頭が bash "・2 個目の " の直後が半角空白 1 つ・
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
    """3.1 の 1〜4。forms は (form_id, 正規表現) の並びで、REST に全体一致した最初の (form_id, REST) を返す（無ければ None）"""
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
    """3.3 の窓の中の 1・2。(入力, None) か (None, 6.4 の符号)"""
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
    """main か subagent:<agent_type>（サブエージェントの呼び出しには agent_id・agent_type が入る〔V3・V4〕）"""
    agent_type = data.get("agent_type")
    if data.get("agent_id") is None and agent_type is None:
        return "main"
    if not isinstance(agent_type, str) or not agent_type:
        agent_type = "?"
    return _short("subagent:" + agent_type, 256)


# ---- 理由文と記録 ----


def deny_lines(reason, deps, sid):
    """止めたときの理由文（2 行）: 止めた理由と固定の文「窓の中で使えるのは bb.sh 経由だけ」・停止ファイルの場所。
    許可形の命令（窓を閉じる命令を含む）は書かない（LD-56 の (1)）"""
    base = safe_io.to_slash(paths.home_base(deps))
    return [
        DENY_HEAD + reason + DENY_TAIL,
        "送信を止める停止ファイル: %s/control/STOP（このセッションだけなら %s/control/%s/STOP）" % (base, base, sid),
    ]


def _deny(code, deps, sid, reason_key=None):
    return Decision(2, code, deny_lines(REASONS[reason_key or code], deps, sid))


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


def log_decision(deps, sid, tool, decision, command=None, tool_use_id=None, budget=None):
    """判定を control/{sid}/hook.jsonl に追記する（道具名・判定・符号・命令の SHA-256・tool_use_id だけ）。
    セッションのフォルダが無ければ書かない。予算を超えていれば書かない（LD-121 の (3)。許可の記録は呼び手が先に止めに替える）。
    失敗は判定を変えず、理由文に 1 行を足す"""
    if budget is not None and not budget.ok():
        return
    if not safe_io.is_dir_nofollow(paths.session_dir(deps, sid)):
        return
    record = hook_record(deps, tool, decision, command, tool_use_id, budget)
    try:
        safe_io.append_jsonl(paths.hook_log_path(deps, sid), record, paths.roots(deps))
    except Exception:
        decision.lines.append("bug-bounty: フックの判定の記録（hook.jsonl）を書けませんでした（判定は変えていません）")


# ---- 窓の中の判定（3.3 の 4〜9）----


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
    """3.3 の 8: 絶対パスで、親の実体パスが印の work.inbox と等しい（直下で名前が 0.2 の形）か work.workspace の配下。
    ホーム側の基点から親までの各部分がリンク・junction でない。既存のファイルがリンク・通常のファイル以外なら不可。
    LD-88: ファイルシステムに触れる前に文字列で決める。ネットワークの綴りは止め、inbox・workspace の綴りの接頭辞と
    一致したものだけ実体パスを確かめる。LD-107 の (4): Windows でない OS で ~ で始まる値は止める（home_spelling。印の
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


def agent_allowed(tool_input, allow):
    """3.3 の 9: subagent_type が agents の 4 つと完全一致（モデルが書いた文字列のまま。LD-30）。
    tool_input の鍵は観測した鍵（agent_input_keys〔V17〕）だけで、run_in_background は false のときだけ（LD-56 の (4)。
    無い・true は背景の実行になり、窓を閉じた後も動き続ける）。isolation（worktree・remote）などの未知の欄は止める"""
    if not isinstance(tool_input, dict) or not set(tool_input) <= allow.agent_input_keys:
        return False
    if tool_input.get("run_in_background") is not False:
        return False
    subagent = tool_input.get("subagent_type")
    return isinstance(subagent, str) and subagent in allow.agents


def ask_check(tool_input, allow):
    """LD-86 の (2)・LD-95 の (3): AskUserQuestion の tool_input を確かめる。通すなら None、止めるなら符号。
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
    """LD-120 の (1): bash の段（guard.sh の guard_home・hooks.json の一段目・seal.sh・bb.sh）がホームに使う綴り（確かめられなければ
    None）。Windows では、HOME が空か、フォルダとして無いなら USERPROFILE（それも空かフォルダとして無ければ None）。ほかの OS は
    HOME のまま（空なら None）。MSYS の綴り（/c/…）はドライブ文字の綴りに直してから確かめる"""
    env = env if isinstance(env, dict) else {}
    windows = os.name == "nt" if windows is None else windows
    home = env.get("HOME")
    home = home if isinstance(home, str) else ""
    if windows:
        home = normalize_entry(home) if home else ""
        if not home or not os.path.isdir(home):
            profile = env.get("USERPROFILE")
            home = normalize_entry(profile) if isinstance(profile, str) and profile else ""
            if not home or not os.path.isdir(home):
                return None
    return home or None


def base_mismatch(deps):
    """LD-56 の (5): bash の段が使うホームの基点（bash_home。LD-120 の (1) の規則）と、python の段のホーム側の基点（Windows は
    USERPROFILE）が食い違うか。bash の段がホームを確かめられないときは比べない（bash の段は窓の外として通す）"""
    home = bash_home(deps.env)
    if home is None:
        return False
    try:
        bash_base = os.path.realpath(os.path.join(home, *deps_mod.HOME_BASE_RELATIVE))
    except (OSError, ValueError):
        return True
    return os.path.normcase(bash_base) != os.path.normcase(paths.home_base(deps))


def record_witness(data, sid, deps, run_id, plan_hash, nonce, timeout_ms, budget=None):
    """B26: 制御面の発行の記録（run_id・plan_hash が一致・期限内・未消費）を確かめて witness を書く（5.9）。
    書けたら None、だめなら 6.4 の符号（deny.nonce_unknown・deny.witness_write。予算を超えたら書かずに deny.deadline）"""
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
    """シェルの道具の入力の検査（3.3 の 7・LD-56 の (6)・LD-114 の (2)）。(命令の文字列か None, 止める符号か None)。command の欄は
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
    """3.3 の 7（シェルの道具。錨の無いセッションは Bash・PowerShell）。(判定, 命令の文字列か None)。command の欄は tool_input の
    直下にちょうど 1 回だけ（入れ子の command は止める。LD-56 の (6)）、直下の鍵は input_keys の中だけ（LD-114 の (2)）。
    B32 は窓の印の run_id と一致するときだけ（LD-56 の (1)）"""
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
    # LD-94 の (2): 窓の中の bb.sh の命令（B04〜B31）は、--run が窓の印の run_id と一致するときだけ通す
    # （別のセッションの実行を閉じる・状態を動かす呼び出しを止める。B26 は nonce の束縛に加えて）
    if option_values(rest).get("--run") != win.get("run_id"):
        return _deny("deny.other_run", deps, sid), command
    if form_id == allow.probe_form_id:
        # input.timeout が無い道具（PowerShell・mcp__workspace__bash）は B26 を止める（12 の 3.3.2）。背景の欄は input_keys に無ければ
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
    """LD-87 の (2): 封印のモードの判定（guard.sh の guard_sealed と同じ規則）。(判定, 命令の文字列か None)。
    通すのは高速許可の道具（Read・Grep・Glob はパスの欄の検査つき）・AskUserQuestion（回答の欄と許可する欄の一覧の検査つき）と、
    封印した実行の B31 だけ。ほかは SEAL_LINES で止める"""
    denied = Decision(2, "deny.sealed", list(SEAL_LINES))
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
    if tool == "AskUserQuestion":
        # LD-86 の (2)・LD-95 の (3) の検査つきで通す
        if ask_allowed(tool_input, allow):
            return Decision(0, "allow.sealed_ask"), None
        return denied, None
    if tool not in allow.shells("host") or not isinstance(tool_input, dict):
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
    """LD-121 の (3): 予算を超えたら許可を止めに替える（許可の記録を書かない。guard.sh の締め切りと同じ向き）"""
    if decision.exit_code == 0 and decision.verdict == "allow" and not budget.ok():
        return _deny("deny.deadline", deps, sid)
    return decision


def decide_window(raw, sid, deps, plugin_root, allow=None, budget=None):
    """3.3 の guard.py --phase window（上から順に判定する）。guard.sh は自分の印を見つけたときだけここに来るので、
    基点の食い違い（LD-56 の (5)）と、印を読み直せないこと（同じ理由が多い）は止める側に倒す。budget は LD-121 の (3) の予算"""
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
        # LD-87 の (2): 窓が開いていない（印が無い・壊れた・期限切れ）間は、封印があれば封印のモード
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
        # LD-114 の (3): 錨の無いセッションの vm の名前のシェルも、表に無い道具と同じく止める
        decision = _deny("deny.not_allowed", deps, sid)
    elif tool in allow.fast:
        if path_fields_ok(tool, tool_input, data.get("cwd")):
            decision = Decision(0, "allow.fast")
        else:
            decision = _deny("deny.network_path", deps, sid)
    elif tool in allow.shells("host"):
        decision, command = _decide_command(data, win, sid, deps, plugin_root, allow, budget)
    elif tool == "Write":
        file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
        if write_allowed(file_path, win, deps, allow):
            decision = Decision(0, "allow.write")
        else:
            decision = _deny("deny.write_area", deps, sid)
    elif tool == "Agent":
        if agent_allowed(tool_input, allow):
            decision = Decision(0, "allow.agent")
        else:
            decision = _deny("deny.agent", deps, sid)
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


# ---- 窓を開く前の自己確認（guard.py --phase canary）----

_ATTENDED = re.compile(r"[A-Za-z0-9]{0,8}")


def hook_facts(deps):
    """canary の記録に残すフックの環境の事実（13-desktop-contracts の 4.3。どれも形を確かめた値か null）"""
    env = deps.env if isinstance(deps.env, dict) else {}
    attended = env.get("CLAUDE_CODE_SESSION_ATTENDED")
    return {
        "hook_entrypoint": surface.clean_entrypoint(env.get("CLAUDE_CODE_ENTRYPOINT")),
        "hook_attended": attended if isinstance(attended, str) and _ATTENDED.fullmatch(attended) else None,
        "hook_os": surface.os_family(sys.platform),
    }


def seen_record(run_id, root_sha256, deps):
    return {"schema": "bb.canary-seen/1", "run_id": run_id, "plugin_root_sha256": root_sha256, "observed_at": jsonio.iso_utc(deps.now())}


def write_canary_seen(deps, sid, run_id, plugin_root):
    """LD-122 の (1): pending のある基点（deps の基点）の control/{sid}/canary-seen/{プラグインのルートの SHA-256}.json を書く（置き換え）。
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
    """B02 の形の命令の (ENTRY, run_id, nonce, 命令の文字列) か None（ENTRY の一致は見ない。窓の前の自己確認なので、鍵の一覧の
    照らし〔窓の中の規則〕は当てない。今の CLI の canary の段と同じく command の欄だけを見る）"""
    field = allow.field(tool, "command") or "command"
    command = tool_input.get(field) if isinstance(tool_input, dict) else None
    parts = split_command(command)
    if parts is None or not allow.canary_form[1].fullmatch(parts[1]):
        return None
    values = option_values(parts[1])
    return parts[0], values.get("--run"), values.get("--nonce"), command


def decide_canary(raw, sid, env_flags, deps, plugin_root, allow=None, budget=None):
    """B02 の形で pending があり run_id が一致して期限内なら、ENTRY の一致によらず canary-seen を書き（LD-122 の (1)）、ENTRY が
    フックの CLAUDE_PLUGIN_ROOT の bb.sh と一致すれば canary.json を書いて止める（同じルートの古い実行の記録は置き換える）。
    それ以外は通す（窓の外）。入力の上限・読めない入力は窓の中と同じく止める。予算を超えたら何も書かずに通す（LD-121 の (2)(3)）"""
    budget = UNLIMITED if budget is None else budget
    data, failure = parse_input(raw, sid)
    if failure is not None:
        return Decision(2, failure, [DENY_HEAD + REASONS[failure] + DENY_TAIL])
    passed = Decision(0, "pass.no_window")
    allow = load_allowlist() if allow is None else allow
    tool = data["tool_name"]
    if tool not in allow.shells("host"):
        return passed
    found = canary_parts(tool, data.get("tool_input"), allow)
    if found is None:
        return passed
    entry, run_id, nonce, command = found
    pending, status = window.read_pending(deps, nonce)
    if pending is None or status != window.STATUS_OK or pending.get("run_id") != run_id:
        return passed
    if not budget.ok():
        return Decision(0, "pass.deadline")
    seen = write_canary_seen(deps, sid, run_id, plugin_root)
    if not entry_matches(entry, plugin_root, allow.entry_relative):
        # ほかの写しのプラグインの bb.sh を指す命令（canary-seen だけを残す。B03 が 2 つ以上を数えたら窓を開かない）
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
        "topology": "same",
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
        decision.lines.append("bug-bounty: 自己確認の記録（canary.json）を書けませんでした（窓は開きません）")
    log_decision(deps, sid, tool, decision, command, data.get("tool_use_id"), budget)
    return decision


# ---- AskUserQuestion の回答の記録（guard.py --phase answer。PostToolUse）----


def ask_pre_allowed(deps, sid, tool_use_id):
    """LD-95 の (2): そのセッションの hook.jsonl に、同じ tool_use_id の AskUserQuestion の allow.ask（PreToolUse の窓の中の判定）が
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
    """(回答〔問の文 → 文字列〕, 出どころ) か (None, None)。入力の answers の欄を先に見て、無ければ tool_response の answers"""
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict) and isinstance(tool_input.get("answers"), dict):
        return tool_input["answers"], "tool_input.answers"
    response = data.get("tool_response")
    if isinstance(response, dict) and isinstance(response.get("answers"), dict):
        return response["answers"], "tool_response"
    return None, None


def decide_answer(raw, sid, deps, budget=None):
    """LD-86 の (1): AskUserQuestion の PostToolUse。そのセッションの窓が開いていて、hook.jsonl に同じ tool_use_id の allow.ask
    （PreToolUse の判定。LD-95 の (2)）があるときだけ、問の正規形の SHA-256・選ばれた回答
    （選択肢の label と一致すればその label、一致しなければ other と自由記入の SHA-256）・tool_use_id・時刻を
    control/{sid}/answers/{tool_use_id}.json に書く（askbind.build_record・write_record。safe_io の規則）。自由記入と問の本文は
    残さない。回答が取れない・形が違う・tool_use_id の形が違う・allow.ask が無いときは記録しない。道具の呼び出しは止めない
    （常に終了コード 0）。判定の符号は hook.jsonl に残す（回答の中身は残さない）。予算を超えたら書かない（LD-121 の (3)）"""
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
        # LD-95 の (2): PreToolUse の allow.ask が無い（打ち切られた・素通りした・止めた・記録を読めない）呼び出しは記録しない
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
                    decision = Decision(0, "post.write_failed", ["bug-bounty: 回答の記録を書けませんでした（answers）"])
                else:
                    decision = Decision(0, "post.recorded" if written else "post.duplicate")
    log_decision(deps, sid, tool, decision, None, tool_use_id if isinstance(tool_use_id, str) else None, budget)
    return decision


# ---- 入口 ----

_REMAIN = re.compile(r"[0-9]{1,3}")


def parse_args(argv):
    """--phase X --sid Y --env-flags Z [--remain N] の固定の形（argparse を使わない。起動を速くし、余分な引数を受け付けない）。
    (段, session_id, 環境の印, 締め切りの残りの秒か None) か None。環境の印が 4 つの値の外なら X（B03 は合格にしない）。
    残りは 0〜REMAIN_MAX_S の整数（guard.sh の guard_remaining の値）"""
    if len(argv) not in (6, 8) or argv[0] != "--phase" or argv[2] != "--sid" or argv[4] != "--env-flags":
        return None
    remain = None
    if len(argv) == 8:
        if argv[6] != "--remain" or not _REMAIN.fullmatch(argv[7]) or int(argv[7]) > REMAIN_MAX_S:
            return None
        remain = int(argv[7])
    phase, sid, flags = argv[1], argv[3], argv[5]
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
        _write_lines(stderr, ["bug-bounty: フックの内部の誤りです（guard.py の引数の形が違います）"])
        return 2
    phase, sid, flags, remain = parsed
    try:
        deps = deps_mod.default_deps() if deps is None else deps
        # LD-121 の (3): 起動からの経過で測る予算（残りが無い直の呼び出しは締め切り − 1 秒を残りとする）
        budget = Budget(DEADLINE_S - 1 if remain is None else remain, getattr(deps, "monotonic", None))
        plugin_root = envpolicy.get_plugin_root() if plugin_root is None else plugin_root
        raw = read_input(sys.stdin.buffer if stdin is None else stdin)
        if phase == "window":
            decision = decide_window(raw, sid, deps, plugin_root, allow, budget)
        elif phase == "answer":
            decision = decide_answer(raw, sid, deps, budget)
        else:
            # hooks.json の段の印（B・E）に、この処理の環境の F・S・O・P を足す（LD-56 の (2)。B03 は空のときだけ合格）
            decision = decide_canary(raw, sid, flags + envpolicy.hook_env_flags(), deps, plugin_root, allow, budget)
    except Exception as exc:
        if phase == "window":
            decision = Decision(2, "deny.internal", [DENY_HEAD + REASONS["deny.internal"] + "・" + exc.__class__.__name__ + DENY_TAIL])
        elif phase == "answer":
            decision = Decision(0, "post.internal", ["bug-bounty: 回答の記録で想定外の失敗がありました（" + exc.__class__.__name__ + "。記録していません）"])
        else:
            decision = Decision(0, "pass.no_window", ["bug-bounty: フックの自己確認で想定外の失敗がありました（" + exc.__class__.__name__ + "）"])
    _write_lines(stderr, decision.lines)
    if phase == "answer":
        # PostToolUse は道具の呼び出しの後なので止めない（終了コード 2 は理由文をモデルに返すだけになる）
        return 0
    return decision.exit_code if decision.exit_code in (0, 2) else 2


if __name__ == "__main__":
    sys.exit(main())
