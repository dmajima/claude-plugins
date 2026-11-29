# 対象の不変の記録と比較（08-impl-contracts の 2.3・3.2 の B06・B30、SC-2・INV-01・AC-01）
# - git 方式（対象が git の作業ツリーの最上位）: HEAD・索引の内容（ls-files -s。stat の情報を含まない）・未追跡の一覧・
#   追跡と未追跡のファイルの内容の SHA-256・git のフォルダの中（索引を除く。objects と lfs は名前が内容のハッシュなので
#   大きさと mtime）。無視されたファイルは記録しない
# - LD-107 の (1): git に作業ツリーをたどらせない（ls-files --others を使わない。git は未追跡のフォルダの入れ子の .git を読み、
#   その先を開く。git が降りるフォルダを走査でなぞる確かめは、名前の照合・大文字小文字・reparse point の扱いで食い違う）。
#   未追跡の一覧は、作業ツリーの走査（下の LD-106 の (2)）で集めたファイルとリンクから、索引の項目と gitlink の下と入れ子の
#   リポジトリの下を除いたものとし、無視の判定だけを git check-ignore --no-index --stdin -z（git_ro の ignored_paths。作業ツリーを
#   一覧せず、祖先のフォルダの .gitignore を開くだけ）に聞く。入れ子のリポジトリ（<フォルダ>/.git を git と同じ綴りで lstat して
#   当たり、それが一覧の項目のどれかと同じ項目〔装置と番号〕のフォルダ。索引の項目を下に持たないもの）は中へ降りずにフォルダ 1 件に
#   する（記録の形を前の git の一覧に近く保つため。安全の判定ではない。LD-108 の (4)・LD-109 の (4) で、lstat が当たらない綴りの
#   違う名前は畳まずに中を載せる）。リンク（junction を含む）はたどらず 1 件にする（前の Git for Windows の一覧は junction の下を
#   載せた）
# - LD-109 の (2): 作業ツリーの走査は、最初の git の呼び出し（git_ro の中の版と設定の読み取りを含む）より前に動かす（走査は
#   git の結果を使わない）。作業ツリーのリンクを経る形は、どの git よりも前に止まる
# - LD-109 の (4): 走査はフォルダごとに <フォルダ>/.git と <フォルダ>/.gitignore を git と同じ綴りで lstat し直す（ファイル
#   システムに git と同じ引き方で答えさせ、大文字小文字・書式の文字・フォルダごとの大文字小文字の区別の見分けに頼らない）。
#   <フォルダ>/.gitignore の lstat がリンク・reparse point か普通でない種類なら、LD-108 の (1) と同じく止める。名前の照合
#   （core/gitprobe の dot_git_name・ignore_file_name）は止める側の備えとして残す
# - LD-109 の (7)(8): リンクの文字列は、記録には戻せる形で書き（UTF-8 で表せないときは ["l", \\ を \\\\ にして表せないバイトを
#   \\xNN にした文字列, "b"]。印 b で表せる文字列の記録と取り違えない）、ネットワークの判定は今の形（サロゲートを U+FFFD にした
#   文字列）で行う。判定は (相対パス, 文字列) ごとに 1 回（走査と記録で読んだ文字列が違えば、記録の文字列も判定する）
# - LD-108 の (1)(2)(3): 無視の判定の git を呼ぶ前の走査で、名前が .gitignore に当たる項目がリンク・junction・reparse point か普通
#   でない種類なら止め（git が開いてたどる・待つため。ignore_file_unverified か worktree_link_network）、すべてのリンクの文字列の
#   ネットワークの判定を済ませ（当たれば worktree_link_network。無視される所と入れ子の下を含む）、UTF-8 で表せない名前は
#   name_unrepresentable の検査不能にする（walk 方式と git のフォルダの記録も同じ）。B30 の差分の行と data の changes のパスは
#   表示の置き換え（_shown）を通す（LD-108 の (6)）
# - 読まないファイル（evidence/do-not-read.json に名前が当たるダンプ・ログ・バックアップ・本番データの複製）は、どちらの方式
#   でも内容を開かず、大きさと mtime を記録する（SC-12・AC-52・LD-78）。一覧を読めなければ git 方式は検査不能
# - walk 方式（git の管理外・対象がリポジトリの下のフォルダ・git が無い）: ファイルの大きさと mtime、フォルダとリンクの有無
# - 上限の超過・safe.directory による停止・git の失敗・時間切れは「検査不能」（unverifiable）。「差分 0」と書かない
# - status は呼ばない（対象の .git/config の filter を固定のフラグで止められない。git_ro の WORKTREE_CONTENT_COMMANDS）
# - リンク・junction・reparse point は追わない（先を読まず、リンクの文字列だけを記録する。2.1 の 12）
# - 記録したリンク（経路の途中のリンクと .git のリンクを含む）の文字列が、ネットワークや装置の場所の綴り（core/netspell の
#   link_target_network）なら、B06 は診断を止める（TARGET_LINK_NETWORK・終了コード 10。LD-93 の (1)）。判定は lstat と
#   readlink の文字列だけで、表示と data は該当の数と対象の中の相対パスだけ（リンクの先の文字列は出さない）。
#   Windows でない OS の /net は、文字列をリンクのあるフォルダと結んで . と .. を字句どおりに解いた経路でも判定する
#   （LD-100 の (2)）。対象の外を指すローカルのリンクは止めない（在庫の注意の節で示す）
# - git_ro が .git の値（gitdir の行・設定の値・alternates の行など）にネットワークや装置の場所の綴りを見つけて git を
#   呼ばなかったとき（NETWORK_PATH）も、所の名前を記録して同じく止める（LD-96 の (3)）。後の段（B15・B16・B17 の関門。
#   inventory.diagnosis_gate）は記録の link_network.count を読み、1 以上なら止める（LD-96 の (2)）
# - LD-106 の (2): 作業ツリーを lstat だけでたどり（リンクに降りない・最上位の .git を除く・git が無視するフォルダの中も見る。
#   件数の上限は記録の entries と別の MAX_WORKTREE_WALK で、本当の歯止めは時間の上限）、名前が .git に当たる項目を
#   core/gitprobe で確かめる（LD-107 の (1) の後も多層の備えとして残す）。ネットワークや装置の場所の綴りなら所の名前を覚えて止め
#   （nested_git_network。B06 は TARGET_LINK_NETWORK）、確かめられなければ検査不能（nested_git_unverified。表示と data は
#   対象の中の相対パスだけ）。どちらも無視の判定の git を呼ばない。走査が上限か時間の上限を超えたときも検査不能（limit_worktree・
#   deadline。表示に、大きなフォルダを含まない写しで診断できる旨を添える）
# - LD-106 の (12): git_ro が METADATA_LINK で git を呼ばなかったときは、細目（GitResult.detail）を記録の detail に残し、
#   B06・B30 の検査不能の表示を細目ごとの文（GIT_DETAIL_LABELS。preflight と同じ文）にする
# - LD-126 の (3)・N6（Claude Desktop の Cowork では対象を作業ディレクトリの中に置くので、Claude Code が対象の中の入れ子の
#   CLAUDE.md・.claude を読み込み得る）: 対象の中の Claude Code の設定の物（TARGET_CONFIG_NAMES）を、今の走査に重ねて、どの深さ
#   でも名前だけで数える（一覧の名前だけを見る。リンクをたどらず、リンクの項目もその名前の 1 件に数える）。名前は、書式の文字
#   （Unicode の Cf）を除き、末尾の空白とピリオドを除いて、大文字小文字によらずに比べる（大文字小文字を区別しないファイルシステムの
#   綴りの違う名前を数える側に倒す。_config_kind）。記録の target_config に、数・種類ごとの数・対象の中の相対パス（生の綴りの昇順の
#   先頭 TARGET_CONFIG_IN_DATA 件を、記録の detail の paths と同じく表示の置き換え〔_shown。隠し文字・制御文字・表せない文字を
#   U+FFFD〕に通したもの）・数え終えたか（complete。記録の status が ok のときだけ真。検査不能で打ち切った記録の数は、それまでに
#   見つけた分）を残す（比べる対象の外。digest に入れない）。走査の止め・上限・時間の上限・リンクの判定は変えない。数える所は記録の
#   走査が歩く所と同じ: git 方式は作業ツリーの走査（git が無視するフォルダと入れ子のリポジトリの作業ツリーを含む）と、対象の最上位の
#   .git のフォルダの走査（対象の外の git のフォルダは数えない）、walk 方式は対象のすべて。git 方式で 1 件に畳んだ入れ子のリポジトリの .git の中と、記録から外す git の
#   索引・fsmonitor の常駐の作業ファイルの所は数えない（走査が降りない）。B06 の表示は変えない。読む側（Cowork の顧客の資産の
#   CWD_IN_TARGET の細目 cowork_target_config の停止と、自身・自社の承認の問の文）は recorded_target_config で読む
# - 書き込みは作業フォルダ（B06・B30）と、対象フォルダの runs/{run_id}/（B30。登録簿の target_dir があるとき）だけ
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import re
import stat
import unicodedata

from core import BBError, gitprobe, jsonio, netspell, output, paths, reasons, registry, safe_io, schema, window
from core import deps as deps_mod
from tree import git_ro

SCHEMA = "bb.tree/1"

# 上限（08-impl-contracts の 0.3 の「ファイル 20,000」「256 MiB」に合わせて T1-06 で決めた値。試験は limits の注入で小さくする）
MAX_ENTRIES = 20000
MAX_GIT_ENTRIES = 20000
MAX_HASH_BYTES = 256 * 1024 * 1024
DEADLINE_S = 90
# LD-106 の (2): 入れ子の .git の確かめの走査（git が無視するフォルダの中を含み、フォルダも数える）の件数の上限。記録の entries
# （2 万）と別にする（2 万のままだと node_modules を持つ JavaScript のプロジェクトの多くが止まる）。本当の歯止めは時間の上限
# （deadline_s）。超えたら検査不能（limit_worktree）で、表示に WALK_HINT を添える
MAX_WORKTREE_WALK = 500000
WALK_HINT = "node_modules・ビルドの出力などを含まない写しで診断できます"
# LD-108 の (8): 無視の判定（git check-ignore）の標準入力の上限（パスの綴りの合計。超えたら検査不能 limit_ignore_input）
IGNORE_INPUT_LIMIT = 32 * 1024 * 1024
# 走査が見つけた確かめられない所の細目（記録の reasons の並びの順。detail の paths に相対パスを並べ、表示は「確かめられない所」）
UNVERIFIED_REASONS = ("name_unrepresentable", "ignore_file_unverified", "nested_git_unverified")
DEFAULT_LIMITS = {"entries": MAX_ENTRIES, "git_entries": MAX_GIT_ENTRIES, "hash_bytes": MAX_HASH_BYTES, "deadline_s": DEADLINE_S,
                  "worktree_walk": MAX_WORKTREE_WALK}
RECORD_MAX_READ = 64 * 1024 * 1024
CHANGES_IN_DATA = 50
CHANGES_IN_DISPLAY = 10
# LD-93 の (1): ネットワークや装置の場所を指すリンクで B06 を止める理由コードと、data・表示に出す相対パスの数
LINK_NETWORK_CODE = "TARGET_LINK_NETWORK"
LINKS_IN_DATA = 50
LINKS_IN_DISPLAY = 10
# LD-126 の (3)・N6: 数える Claude Code の設定の物の名前（記録の target_config の kinds の鍵。比べるときは _config_kind の規則）と、
# 記録と data に出す相対パスの数
TARGET_CONFIG_NAMES = ("CLAUDE.md", "CLAUDE.local.md", ".claude", ".mcp.json", ".claude-plugin")
TARGET_CONFIG_IN_DATA = 50
TARGET_CONFIG_KEYS = ("complete", "count", "kinds", "paths")
# 表示と判定で、表せない文字・見えない文字の代わりに置く文字（U+FFFD）
REPLACEMENT = chr(0xFFFD)

METHOD_GIT = "git"
METHOD_WALK = "walk"
STATUS_OK = "ok"
STATUS_UNVERIFIABLE = "unverifiable"
UNCHANGED = "unchanged"
CHANGED = "changed"
UNVERIFIABLE = "unverifiable"

BEFORE_NAME = "tree-before.json"
AFTER_NAME = "tree-after.json"

# 検査不能の細目（英小文字の符号）と表示の日本語（6.4 の「検査不能」の語に添える）
REASON_LABELS = {
    "target_unknown": "対象が決まっていません",
    "target_missing": "対象がありません",
    "target_not_dir": "対象がフォルダではありません",
    "target_link": "対象がリンクです",
    "limit_entries": "記録の件数が上限を超えました",
    "limit_worktree": "入れ子の .git を確かめる走査の件数（git が無視するフォルダの中とフォルダを含む）が上限を超えました",
    "limit_git_entries": "git のフォルダの記録の件数が上限を超えました",
    "limit_hash_bytes": "内容を読む量が上限を超えました",
    "deadline": "時間の上限を超えました",
    "safe_directory": "git が safe.directory の規則で読み取りを止めました（上書きしません）",
    "git_error": "git の読み取りが失敗しました",
    "git_network": "git の値（.git の gitdir の行・設定の値・alternates の行）かリンクがネットワークや装置の場所を指すので、git を呼んでいません",
    "git_metadata_link": "git が読む経路にリンクがあり、値を確かめられないので、git を呼んでいません",
    "git_bare": "git の探索の経路に bare の形のフォルダがあるので、git を呼んでいません",
    "git_dir_link": ".git がリンクです",
    "nested_git_network": "作業ツリーの中の入れ子の .git（リンク・gitdir の行・commondir・git が読む所のリンク）がネットワークや装置の場所を指すので、未追跡の一覧に git を呼んでいません",
    "nested_git_unverified": "作業ツリーの中の入れ子の .git か一覧できない所を確かめられないので、未追跡の一覧に git を呼んでいません",
    # LD-108 の (1)(2)(3)(8)
    "worktree_link_network": "作業ツリーの中のリンク（git が無視するフォルダと入れ子のリポジトリの中を含む）がネットワークや装置の場所を指すので、未追跡の一覧に git を呼んでいません",
    "ignore_file_unverified": "作業ツリーの中の .gitignore がリンク・junction・reparse point か普通でない種類（FIFO など）なので、無視の判定に git を呼んでいません（git は .gitignore を開いてたどるため）",
    "name_unrepresentable": "UTF-8 で表せない名前（不正なバイト・対にならないサロゲート）の項目があるので、記録できません",
    "limit_ignore_input": "無視の判定に git へ渡すパスの量が上限（32 MiB）を超えました",
    "toplevel_mismatch": "git の作業ツリーの最上位が対象と違います",
    "index_unparsed": "git の索引の一覧が読めません",
    "unreadable_root": "対象か git のフォルダを一覧できません",
    "no_before": "事前の記録がありません",
    "before_invalid": "事前の記録が読めません",
    "record_invalid": "記録の形が違います",
    "target_changed": "事前と事後で対象が違います",
    "do_not_read_unavailable": "読まないファイルの一覧（do-not-read.json）を読めません",
}

# LD-106 の (12): git_ro が METADATA_LINK で git を呼ばなかった細目（GitResult.detail）ごとの文。B06・B30 の検査不能の表示で、
# git_metadata_link の文の代わりに出す（無い・知らない細目は REASON_LABELS の文のまま）。preflight の GIT_DETAIL_LABELS と同じ文
# （tree は preflight を読み込まない〔preflight が tree の git_ro を読み込むので、読み込むと循環になる〕ので写しを持ち、
# 試験〔test_tree_guard の MetadataDetailLabels〕で一致と git_ro.DETAILS の網羅を確かめる）
GIT_DETAIL_LABELS = {
    git_ro.DETAIL_LINK: "git が読む経路にリンクがあるので git を呼んでいない",
    git_ro.DETAIL_UNREADABLE: "git が読む経路を読めない・一覧できないので git を呼んでいない",
    git_ro.DETAIL_LIMIT: "git のフォルダが件数か大きさの上限を超えたので git を呼んでいない",
    git_ro.DETAIL_INCLUDE: "git の設定に include（include.path・includeIf の path）があるので git を呼んでいない",
    git_ro.DETAIL_ALTERNATES: "objects/info/alternates に行があるので git を呼んでいない",
    git_ro.DETAIL_NONCANONICAL: ".git のファイルか commondir の値が正規の形でないので git を呼んでいない",
    git_ro.DETAIL_NOT_ACCEPTED: "最初に見つかった .git が有効な git のフォルダの形（HEAD・objects・refs）でないので git を呼んでいない",
    git_ro.DETAIL_GIT_VERSION: "git の版が 2.38 より古いか読めないので git を呼んでいない",
    git_ro.DETAIL_CONFIG: "git の設定を git が読めないので git を呼んでいない",
    git_ro.DETAIL_SCRATCH: "git の設定を確かめる作業用のフォルダを用意できないので git を呼んでいない",
    git_ro.DETAIL_WORKTREE: "git の設定の core.worktree が確かめた作業ツリーの根と違う所を指すので git を呼んでいない",
    git_ro.DETAIL_PATH_SETTING: "git の設定に core.excludesFile か core.attributesFile があるので git を呼んでいない",
    git_ro.DETAIL_CONFIG_KEY: "git の設定に、名前の形が普通でない鍵（小節の中の制御文字など）があるので git を呼んでいない",
    git_ro.DETAIL_PARTIAL_CLONE: "git の設定が部分 clone（extensions.partialClone・remote の promisor か partialCloneFilter）なので git を呼んでいない",
    git_ro.DETAIL_REMOTE_FILES: ".git の remotes か branches のフォルダに項目があるので git を呼んでいない",
    git_ro.DETAIL_REFSTORAGE: "git の設定の extensions.refStorage が files でない（reftable など）ので git を呼んでいない",
    git_ro.DETAIL_CEILING: "作業ツリーの根の親の綴り（区切りの文字 ; や : ・制御文字など）のため、git が上のフォルダを探さない天井"
                           "（GIT_CEILING_DIRECTORIES）を付けられないので git を呼んでいない",
    # LD-109 の (6)(9)
    git_ro.DETAIL_NAME_UNREPRESENTABLE: "git のフォルダの中に、UTF-8 で表せない名前（不正なバイト・対にならないサロゲート）のリンクか"
                                        "フォルダがあるので git を呼んでいない",
    git_ro.DETAIL_SPECIAL_FILE: "git のフォルダの中に、フォルダとふつうのファイルのほかの種類（FIFO・ソケット・装置）があるので git を呼んでいない",
    # LD-109 の (12)
    git_ro.DETAIL_SPARSE_INDEX: "git の索引が sparse の形（sparse index）なので git を呼んでいない（git は索引を読む段で tree のオブジェクトを"
                                ".git に書くため）",
    git_ro.DETAIL_SPLIT_INDEX: "git の索引が分割の形（split index）なので git を呼んでいない（git は索引を読む段で共有の索引の更新時刻を"
                               "書き換えるため）",
    git_ro.DETAIL_INDEX_UNREADABLE: "git の索引（index）の頭か拡張の並びが読めない形なので git を呼んでいない",
}

# 読まないファイルの一覧（照合は名前だけで、大文字小文字を区別しない。suffixes は名前の末尾、names は名前の全体の一致）
DO_NOT_READ_SCHEMA = "bb.do-not-read/1"
DO_NOT_READ_MAX_BYTES = 1024 * 1024
_DO_NOT_READ_RULES = []

_REPARSE = 0x400
_WINDOWS_DEVICE_NAMES = frozenset(
    ["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(1, 10)] + ["lpt%d" % i for i in range(1, 10)]
)


class _Stop(Exception):
    """記録を検査不能で打ち切る。reasons は記録に残す細目の並び（省けば reason の 1 つ。LD-108 の (1)(3) で、走査が見つけた
    種類の違う問題を並べて出すため）"""

    def __init__(self, reason, detail=None, reasons=None):
        Exception.__init__(self, reason)
        self.reason = reason
        self.reasons = list(reasons) if reasons else [reason]
        self.detail = detail


class _Budget(object):
    def __init__(self, deps, limits):
        self.limits = limits
        self.remaining = int(limits["hash_bytes"])
        self.used = 0
        self.monotonic = deps.monotonic
        self.start = deps.monotonic()
        self.ticks = 0
        # LD-93 の (1): 文字列がネットワークや装置の場所の綴りのリンクの相対パス（記録を打ち切っても残す）
        self.network = []
        # LD-96 の (3): ネットワークや装置の場所を指す git の値の所の名前（.git・.git/config など。git_ro が返す）
        self.network_git = []
        # LD-108 の (2)・LD-109 の (8): リンクの文字列を判定した (相対パス, 文字列) と、当たったか（走査と記録の両方で同じリンクを
        # 見るので、同じ文字列なら 1 回だけ判定する。読み直した文字列が違えば判定し直す）
        self.judged = {}
        # LD-126 の (3): 名前が対象の設定の物に当たった項目の対象の中の相対パス → 種類（TARGET_CONFIG_NAMES の値）。記録を打ち切っても
        # 残す（同じ項目を 2 つの走査で見ても 1 件）
        self.config = {}

    def use(self, size):
        self.remaining -= size
        self.used += size

    def tick(self):
        self.ticks += 1
        if self.ticks % 64 == 0:
            self.check_time()

    def check_time(self):
        if self.monotonic() - self.start > self.limits["deadline_s"]:
            raise _Stop("deadline")


# ---- ファイルシステムの読み取り（リンクを追わない）----


def _is_link(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool((getattr(st, "st_file_attributes", 0) or 0) & _REPARSE)


def _lstat(path):
    """(stat か None, 失敗したか)。無いときは (None, False)"""
    try:
        return safe_io.lstat_or_none(path), False
    except OSError:
        return None, True


def _representable(text):
    """UTF-8 で表せる文字列か（LD-108 の (3)。Linux の不正なバイトを表すサロゲート・Windows の対にならないサロゲートを含まない）"""
    try:
        text.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _readlink(path):
    """リンクの文字列（区切りは /。UTF-8 で表せない部分〔サロゲート〕はそのまま。判定には _link_judged、記録には _link_entry の
    形にして使う）。読めなければ None"""
    try:
        return safe_io.to_slash(os.readlink(path))
    except (OSError, ValueError, NotImplementedError):
        return None


def _link_judged(text):
    """ネットワークの綴りの判定に使う形（LD-108 の (3) のまま。サロゲートを U+FFFD にする。区切りの文字は変わらないので、判定には
    響かない）"""
    if not isinstance(text, str) or _representable(text):
        return text
    return "".join(REPLACEMENT if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)


def _link_entry(text):
    """LD-109 の (7): リンクの記録（戻せる形）。表せる文字列（と読めない None）は ["l", 文字列] のまま。UTF-8 で表せないときは
    ["l", 戻せる形, "b"]: 元のバイト列（os.fsencode。Windows でない OS は surrogateescape で戻した不正なバイト、Windows は
    surrogatepass で符号化した対にならないサロゲート）の \\ を \\\\ にしてから、UTF-8 として解いて表せないバイトを \\xNN にした
    文字列（どのバイト列にも 1 つに決まる）。3 つ目の印 b で、もともと \\x と 16 進を含む表せる文字列の記録と取り違えない。表せない
    バイトだけが違うリンクの差し替えも、記録の違いとして B30 が見る（前後の記録は同じ版で作る）"""
    if not isinstance(text, str) or _representable(text):
        return ["l", text]
    try:
        data = os.fsencode(text)
    except UnicodeEncodeError:
        data = text.encode("utf-8", "surrogatepass")
    return ["l", data.replace(b"\\", b"\\\\").decode("utf-8", "backslashreplace"), "b"]


def _readlink_judged(path):
    """判定に使う形のリンクの文字列（git を呼ぶ前の走査と core/gitprobe に渡す）"""
    return _link_judged(_readlink(path))


def _note_network(budget, rel, text, folder):
    """LD-93 の (1): リンクの文字列（_link_judged の形）がネットワークや装置の場所の綴りなら、その相対パスを覚える（文字列だけ。
    先をたどらない）。LD-100 の (2): folder はリンクのあるフォルダ（絶対パス）。Windows でない OS では、文字列をこのフォルダと
    結んで . と .. を字句どおりに解いた経路でも /net を判定する（core/netspell の link_target_network の base）。
    LD-108 の (2)・LD-109 の (8): (相対パス, 文字列) ごとに 1 回だけ判定し（git を呼ぶ前の走査と記録の両方で見るため。読み直した
    文字列が違えば判定し直す）、当たったかを返す"""
    key = (rel, text)
    if key not in budget.judged:
        hit = bool(netspell.link_target_network(text, base=folder))
        budget.judged[key] = hit
        if hit:
            budget.network.append(rel)
    return budget.judged[key]


def _link_judge(budget, rel, folder):
    """記録の段で読んだリンクの文字列（_link_judged の形）を判定する関数（_entry_for の judge）"""
    return lambda text: _note_network(budget, rel, text, folder)


def _is_device_name(name):
    if os.name != "nt":
        return False
    return name.split(".", 1)[0].rstrip(" ").lower() in _WINDOWS_DEVICE_NAMES


def _do_not_read_path():
    return os.path.join(paths.references_root(), "evidence", "do-not-read.json")


def _do_not_read_rules():
    """evidence/do-not-read.json の照合の規則 [(小文字の suffixes, names の正規表現)]。読めない・形が違えば検査不能（LD-78）"""
    if not _DO_NOT_READ_RULES:
        try:
            doc = safe_io.read_json(_do_not_read_path(), max_bytes=DO_NOT_READ_MAX_BYTES)
            if not isinstance(doc, dict) or doc.get("schema") != DO_NOT_READ_SCHEMA or not isinstance(doc.get("categories"), list):
                raise ValueError("schema")
            rules = []
            for category in doc["categories"]:
                if not isinstance(category, dict) or not isinstance(category.get("suffixes", []), list) or not isinstance(category.get("names", []), list):
                    raise ValueError("category")
                suffixes = tuple(s.lower() for s in category.get("suffixes", []) if isinstance(s, str) and s)
                names = [re.compile(n, re.IGNORECASE) for n in category.get("names", []) if isinstance(n, str) and n]
                rules.append((suffixes, names))
        except (jsonio.JsonError, safe_io.SafeIOError, ValueError, re.error):
            raise _Stop("do_not_read_unavailable")
        _DO_NOT_READ_RULES.append(rules)
    return _DO_NOT_READ_RULES[0]


def _is_do_not_read(name):
    """名前（パスの最後の要素）が読まないファイルに当たるか（中身を開かない。inventory の DoNotRead.match と同じ照合）"""
    lowered = name.lower()
    for suffixes, names in _do_not_read_rules():
        if suffixes and lowered.endswith(suffixes):
            return True
        if any(pattern.fullmatch(name) for pattern in names):
            return True
    return False


def _content_entry(path, st, budget):
    """通常のファイルの内容の記録 ["f", 大きさ, sha256]。読めなければ ["u", 大きさ, mtime_ns]"""
    if st.st_size > budget.remaining:
        raise _Stop("limit_hash_bytes")
    try:
        data = safe_io.read_bytes(path, max_bytes=budget.remaining)
    except safe_io.SafeIOError as exc:
        if exc.kind == "too_large":
            raise _Stop("limit_hash_bytes")
        if exc.kind == "missing":
            return ["x"]
        if exc.kind == "link":
            return ["lp"]
        return ["u", st.st_size, st.st_mtime_ns]
    budget.use(len(data))
    return ["f", len(data), hashlib.sha256(data).hexdigest()]


def _entry_for(path, name, budget, content, gitlink=False, judge=None):
    """1 件の記録。content が True なら内容の SHA-256、False なら大きさと mtime。読まないファイル（do-not-read.json に名前が
    当たるもの）は content が True でも開かず、大きさと mtime（LD-78）。リンクは _link_entry の形（["l", 文字列] か、表せない
    文字列の ["l", 戻せる形, "b"]。LD-109 の (7)）で、judge（_link_judge）があれば、記録した文字列と同じ読み取りの文字列（判定の
    形）で判定する（LD-109 の (8)）"""
    st, failed = _lstat(path)
    if failed:
        return ["u"]
    if st is None:
        return ["x"]
    if _is_link(st):
        text = _readlink(path)
        if judge is not None:
            judge(_link_judged(text))
        return _link_entry(text)
    if stat.S_ISDIR(st.st_mode):
        return ["m"] if gitlink else ["d"]
    if not stat.S_ISREG(st.st_mode) or _is_device_name(name):
        return ["o"]
    if content and not _is_do_not_read(name):
        return _content_entry(path, st, budget)
    return ["f", st.st_size, st.st_mtime_ns]


def _listdir(path):
    try:
        return sorted(os.listdir(path)), False
    except OSError:
        return [], True


def _walk(root, limit, limit_reason, budget, classify, skip, prefix=""):
    """root の下をリンクを追わずに歩く。classify(rel_parts, path, name, judge) → 記録（judge はリンクの文字列の判定。_link_judge）。
    skip(rel_parts) が True なら記録しない。prefix はネットワークの綴りのリンクを覚えるときの名前の頭（git のフォルダの .git/ など）"""
    entries = {}
    pending = [()]
    while pending:
        rel_dir = pending.pop()
        abs_dir = os.path.join(root, *rel_dir) if rel_dir else root
        names, failed = _listdir(abs_dir)
        if failed:
            if not rel_dir:
                # 起点を一覧できなければ記録は空になる。空の記録どうしを「差分 0」にしない
                raise _Stop("unreadable_root")
            entries["/".join(rel_dir)] = ["u"]
            continue
        subdirs = []
        for name in names:
            parts = rel_dir + (name,)
            if not _representable(name):
                # LD-108 の (3): UTF-8 で表せない名前は記録（JSON）にも表示にも載せられない。理由を持つ検査不能にする
                raise _Stop("name_unrepresentable", {"count": 1, "paths": [_shown(prefix + "/".join(parts))]})
            if skip(parts):
                continue
            budget.tick()
            path = os.path.join(abs_dir, name)
            entry = classify(parts, path, name, _link_judge(budget, prefix + "/".join(parts), abs_dir))
            entries["/".join(parts)] = entry
            if len(entries) > limit:
                raise _Stop(limit_reason)
            if entry == ["d"]:
                subdirs.append(parts)
        pending.extend(reversed(subdirs))
    return entries


# git の内蔵 fsmonitor の常駐の作業ファイルの名前の頭（記録の根と worktrees/<id>/ の直下で外す。_skip_git_area）
FSMONITOR_DAEMON_PREFIX = "fsmonitor--daemon"


def _skip_nested_index(parts):
    """walk 方式: 入れ子の .git の索引（IDE などが stat の情報を書き直す）を記録しない"""
    if len(parts) < 2 or parts[-2] != ".git":
        return False
    name = parts[-1]
    return name in ("index", "index.lock") or name.startswith("sharedindex.")


def _skip_git_area(parts):
    """git のフォルダの索引と fsmonitor の常駐の作業ファイルを記録しない（AC-01 の「.git/index を除く」）。fsmonitor の常駐の作業
    ファイル（fsmonitor--daemon.ipc のソケット・fsmonitor--daemon/cookies の下など。git の内蔵 fsmonitor の常駐が書く）は、記録の根の
    直下と、linked worktree の git のフォルダ（共有のフォルダの worktrees/<id>/。LD-110 の (6) で git_ro がそのソケットを通す）の
    直下の、fsmonitor--daemon で始まる名前とその下を外す（LD-111 の (1)。常駐が診断の間に書いても B30 が対象の変化として出さない）"""
    if parts and parts[0].startswith(FSMONITOR_DAEMON_PREFIX):
        return True
    if len(parts) >= 3 and parts[0] == "worktrees" and parts[2].startswith(FSMONITOR_DAEMON_PREFIX):
        return True
    name = parts[-1]
    parent = parts[:-1]
    root_level = len(parent) == 0 or (len(parent) == 2 and parent[0] == "worktrees") or (len(parent) >= 2 and parent[0] == "modules")
    return root_level and (name in ("index", "index.lock") or name.startswith("sharedindex."))


def _git_area_classifier(budget):
    def classify(parts, path, name, judge):
        # objects と lfs の中は名前が内容のハッシュなので大きさと mtime で足りる（大きなパックを読まない）
        meta_only = parts[0] in ("objects", "lfs") or (parts[0] == "modules" and "objects" in parts)
        return _entry_for(path, name, budget, content=not meta_only, judge=judge)

    return classify


def _walk_classifier(budget):
    def classify(parts, path, name, judge):
        return _entry_for(path, name, budget, content=False, judge=judge)

    return classify


# ---- 対象の設定の数え（LD-126 の (3)・N6。今の走査に重ねる。記録の entries と digest は変えない）----

_CONFIG_FOLDED = dict((name.casefold(), name) for name in TARGET_CONFIG_NAMES)
_CONFIG_UPPER = dict((name.upper(), name) for name in TARGET_CONFIG_NAMES)


def _config_kind(name):
    """名前（パスの最後の要素）が対象の設定の物に当たり得るなら、その種類（TARGET_CONFIG_NAMES の値）、当たらなければ None。
    書式の文字（Unicode の Cf。HFS+ が名前の比べで無視する U+200C などを含む）を除き、正準の合成（NFC）にし、末尾の空白とピリオドを
    除いて（Windows の名前の正規化）、casefold か upper の一方が一致すれば当てる（大文字にすると U+017F は S に、U+0131 は I になる。
    大文字の表で比べるファイルシステムの備え）。core/gitprobe の dot_git_name と同じく数える側に倒す。ASCII の名前は小文字にして比べる
    だけ（速さのため。結果は同じ）"""
    if not isinstance(name, str):
        return None
    if name.isascii():
        return _CONFIG_FOLDED.get(name.rstrip(" .").lower())
    kept = unicodedata.normalize("NFC", "".join(ch for ch in name if unicodedata.category(ch) != "Cf")).rstrip(" .")
    return _CONFIG_FOLDED.get(kept.casefold()) or _CONFIG_UPPER.get(kept.upper())


def _note_config(budget, rel, name):
    """名前が対象の設定の物に当たれば、その項目の対象の中の相対パスを覚える（一覧の名前だけを見る。lstat の結果・種類によらず、
    中身を開かず、リンクをたどらない）"""
    kind = _config_kind(name)
    if kind is not None:
        budget.config[rel] = kind


def _config_classifier(budget, classify, prefix=""):
    """_walk の classify に対象の設定の数えを重ねる（記録は classify のまま）。prefix は歩く根の、対象の根からの相対の頭（対象の根なら
    空、対象の最上位の .git のフォルダなら「.git/」）"""

    def counted(parts, path, name, judge):
        _note_config(budget, prefix + "/".join(parts), name)
        return classify(parts, path, name, judge)

    return counted


def _is_top_git_area(area, area_st, target_real):
    """git のフォルダ area（実体パス。area_st はその lstat）が、対象の最上位の .git のフォルダか（作業ツリーの走査が除く所なので、
    中の設定の物は git のフォルダの走査で数える。ほかの所の git のフォルダは、対象の中なら作業ツリーの走査が歩き、外なら数えない）"""
    marker = os.path.join(target_real, ".git")
    if os.path.normcase(area) == os.path.normcase(marker):
        return True
    marker_st, failed = _lstat(marker)
    return not failed and marker_st is not None and _same_entry(area_st, marker_st)


def _config_summary(hits, complete):
    """記録の target_config: 数え終えたか（complete）・数・種類ごとの数（kinds。鍵は TARGET_CONFIG_NAMES）・対象の中の相対パス
    （paths。生の綴りの昇順の先頭 TARGET_CONFIG_IN_DATA 件を、記録の detail の paths と同じく表示の置き換え〔_shown〕に通したもの。
    置き換えの後は昇順・重複なしとは限らない。count が paths の数より大きければ切り詰めている）"""
    kinds = dict((name, 0) for name in TARGET_CONFIG_NAMES)
    for kind in hits.values():
        kinds[kind] += 1
    rels = sorted(hits)
    return {"complete": bool(complete), "count": len(rels), "kinds": kinds, "paths": [_shown(rel) for rel in rels[:TARGET_CONFIG_IN_DATA]]}


def _valid_config(summary, ok):
    """記録の target_config が _config_summary の形で、数が互いに合い、complete が記録の status（ok は status が ok か）と合うか。
    paths は、部分が空・.・.. でなく、最後の部分が（置き換えの U+FFFD を除いて）設定の物の名前に当たること"""
    if not isinstance(summary, dict) or sorted(summary) != sorted(TARGET_CONFIG_KEYS):
        return False
    count, kinds, rels = summary["count"], summary["kinds"], summary["paths"]
    if summary["complete"] is not ok or isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return False
    if not isinstance(kinds, dict) or sorted(kinds) != sorted(TARGET_CONFIG_NAMES):
        return False
    if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in kinds.values()) or sum(kinds.values()) != count:
        return False
    if not isinstance(rels, list) or len(rels) != min(count, TARGET_CONFIG_IN_DATA):
        return False
    for rel in rels:
        if not isinstance(rel, str):
            return False
        parts = rel.split("/")
        if any(part in ("", ".", "..") for part in parts) or _config_kind(parts[-1].replace(REPLACEMENT, "")) is None:
            return False
    return True


# ---- 記録 ----


def _base_record(target_real, run_id, phase, deps, limits):
    return {
        "schema": SCHEMA,
        "run_id": run_id,
        "phase": phase,
        "taken_at": jsonio.iso_utc(deps.now()),
        "target_realpath": safe_io.to_slash(target_real),
        "method": None,
        "status": STATUS_OK,
        "reasons": [],
        "detail": None,
        "limits": dict(limits),
        "git": None,
        "entries": {},
        "git_entries": {},
        "counts": {"entries": 0, "git_entries": 0, "hashed_bytes": 0},
        "digest": None,
        # LD-93 の (1)・LD-96 の (3)（比べる対象の外。digest に入れない）
        "link_network": {"count": 0, "paths": [], "git": []},
        # LD-126 の (3)（比べる対象の外。digest に入れない。走査をしなかった記録は数え終えていない）
        "target_config": _config_summary({}, False),
    }


def _comparable(record):
    return {
        "method": record.get("method"),
        "git": None if record.get("git") is None else {"head": record["git"].get("head"), "index_sha256": record["git"].get("index_sha256")},
        "entries": record.get("entries"),
        "git_entries": record.get("git_entries"),
    }


def _finish(record):
    record["counts"]["entries"] = len(record["entries"])
    record["counts"]["git_entries"] = len(record["git_entries"])
    record["digest"] = jsonio.sha256_obj(_comparable(record))
    return record


def _unverifiable(record, reason, detail=None):
    """reason は細目 1 つか、細目の並び"""
    record["status"] = STATUS_UNVERIFIABLE
    record["reasons"] = list(reason) if isinstance(reason, (list, tuple)) else [reason]
    record["detail"] = detail
    record["entries"] = {}
    record["git_entries"] = {}
    record["git"] = None
    return _finish(record)


def _git_call(call_id, cwd, deps, budget=None, stdin=None):
    # stdin は標準入力を読む呼び出し（ignored_paths）だけに渡す（LD-107 の (1)）
    if stdin is None:
        result = git_ro.run(call_id, cwd=cwd, deps=deps)
    else:
        result = git_ro.run(call_id, cwd=cwd, deps=deps, stdin=stdin)
    if result.kind == git_ro.UNSAFE_REPOSITORY:
        raise _Stop("safe_directory", result.summary())
    if result.kind == git_ro.NETWORK_PATH:
        # LD-96 の (3): .git の値かリンクがネットワークや装置の場所を指すので、git_ro は git を呼んでいない
        if budget is not None:
            budget.network_git.extend(result.network)
        raise _Stop("git_network")
    if result.kind == git_ro.METADATA_LINK:
        # LD-106 の (12): 細目（GitResult.detail）を記録に残し、表示の文を細目ごとにする
        raise _Stop("git_metadata_link", dict(result.summary(), detail=result.detail))
    if result.kind == git_ro.BARE_REPOSITORY:
        raise _Stop("git_bare")
    if not result.ok:
        raise _Stop("git_error", result.summary())
    return result


def _decide_method(target_real, budget):
    """.git の有無で方式を決める（git を呼ばない）。.git が無ければ walk、リンクなら検査不能（文字列がネットワークや装置の
    場所の綴りなら覚える。LD-93 の (1)）"""
    marker = os.path.join(target_real, ".git")
    st, failed = _lstat(marker)
    if failed:
        raise _Stop("git_error", {"call": "lstat", "kind": "io", "code": None})
    if st is None:
        return METHOD_WALK
    if _is_link(st):
        _note_network(budget, ".git", _readlink_judged(marker), target_real)
        raise _Stop("git_dir_link")
    if stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode):
        return METHOD_GIT
    return METHOD_WALK


def _safe_parts(rel, target_real):
    """git が返したパスを部分に分ける。空・.・..・Windows の : と \\ を含む・対象の外を指すなら None"""
    parts = tuple(rel.split("/"))
    if any(part in ("", ".", "..") for part in parts):
        return None
    if os.name == "nt" and any(":" in part or "\\" in part for part in parts):
        return None
    if not safe_io.is_within(os.path.abspath(os.path.join(target_real, *parts)), target_real):
        return None
    return parts


def _dir_ok_cache(target_real, budget):
    """追跡のパスの途中のフォルダがリンクでないか（字句の経路で確かめる。結果を覚える）。途中のリンクの文字列が
    ネットワークや装置の場所の綴りなら覚える（そのリンクが一覧に無いときも。LD-93 の (1)）"""
    known = {(): True}

    def ok(dir_parts):
        if dir_parts in known:
            return known[dir_parts]
        good = ok(dir_parts[:-1])
        if good:
            path = os.path.join(target_real, *dir_parts)
            st, failed = _lstat(path)
            good = (not failed) and st is not None and not _is_link(st) and stat.S_ISDIR(st.st_mode)
            if not failed and st is not None and _is_link(st):
                _note_network(budget, "/".join(dir_parts), _readlink_judged(path), os.path.dirname(path))
        known[dir_parts] = good
        return good

    return ok


def _same_entry(a, b):
    """lstat の結果が同じ項目か（ファイルの番号と装置で比べる。番号が 0 の環境では同じとみなさない）"""
    ino = getattr(a, "st_ino", 0) or 0
    return bool(ino) and ino == (getattr(b, "st_ino", 0) or 0) and getattr(a, "st_dev", None) == getattr(b, "st_dev", None)


def _is_top_marker(name, st, marker_st):
    """作業ツリーの根の項目が最上位の .git（git_ro が確かめるもの）か。大文字小文字を区別しないファイルシステムの綴りの違う
    名前は、最上位の .git の lstat と同じ項目のときだけ当てる"""
    if name == ".git":
        return True
    return st is not None and marker_st is not None and gitprobe.dot_git_name(name) and _same_entry(st, marker_st)


class _Scan(object):
    """作業ツリーの走査の結果（LD-106 の (2)・LD-107 の (1)・LD-108）。dirs と files は未追跡の一覧の候補になり得るフォルダと
    ファイル（リンクと junction を含む。たどらない）の部分の並び、repo_dirs は <フォルダ>/.git の lstat が一覧の項目に当たる
    フォルダ（根を除く。LD-109 の (4)）、
    network は入れ子の .git の確かめでネットワークや装置の場所の綴りを見つけたか、link_network はほかのリンク（.gitignore を
    含む）の文字列で見つけたか、unverified は細目（UNVERIFIED_REASONS）ごとの確かめられない所の相対パス"""

    __slots__ = ("dirs", "files", "repo_dirs", "network", "link_network", "unverified")

    def __init__(self):
        self.dirs = []
        self.files = []
        self.repo_dirs = set()
        self.network = False
        self.link_network = False
        self.unverified = dict((reason, []) for reason in UNVERIFIED_REASONS)


def _scan_worktree(target_real, limits, budget):
    """LD-106 の (2)・LD-107 の (1)・LD-108: git を呼んで未追跡の一覧を作る前に、作業ツリーを lstat だけでたどり（リンクに
    降りない・最上位の .git を除く。git が無視するフォルダと入れ子のリポジトリの中も見る）、次を確かめて未追跡の一覧の候補を
    集める（_Scan を返す）:
    - フォルダごとに <フォルダ>/.git と <フォルダ>/.gitignore を git と同じ綴りで lstat し直す（LD-109 の (4)。ファイルシステムが
      git と同じ引き方で答えるので、大文字小文字・書式の文字・フォルダごとの大文字小文字の区別の見分けに頼らない）
    - 名前が .git に当たる項目と、<フォルダ>/.git の lstat と同じ項目（装置と番号）は core/gitprobe で確かめる。<フォルダ>/.git の
      lstat と同じ項目の中はたどらず、そのフォルダを入れ子のリポジトリの候補にする。lstat が当たらない綴りの違う名前は確かめだけに
      して、ほかの項目と同じく一覧の候補にする（LD-108 の (4)。前は中を載せなかったので、終了時の比較で見えなかった）。lstat が
      当たったのに一覧の項目のどれとも同じ項目でないときも、その <フォルダ>/.git を確かめる
    - 名前が .gitignore に当たる項目と、<フォルダ>/.gitignore の lstat（と同じ項目）がリンク・junction・reparse point か、普通の
      ファイルとフォルダ以外（FIFO など）なら、無視の判定（git check-ignore）を呼ばずに止める（LD-108 の (1)。git は与えたパスの
      祖先の .gitignore を開き、Git for Windows は junction をリンクとして拒まずに開く。FIFO は開いて待つ）。文字列がネットワークの
      綴りなら worktree_link_network、ほかは検査不能
    - すべてのリンクの文字列のネットワークの判定を、ここで行う（LD-108 の (2)。当たれば git を呼ばずに worktree_link_network）
    - UTF-8 で表せない名前は記録にも表示にも載せられないので、検査不能（LD-108 の (3)。name_unrepresentable）
    件数の上限は limits の worktree_walk（MAX_WORKTREE_WALK。記録の entries と別）で、超えたら limit_worktree、時間の上限は
    deadline（どちらも detail に {"stage": "worktree"}。表示に WALK_HINT を添える）。ネットワークの綴りは見つけた時点で所の名前を
    覚え（リンクは link_network の paths、入れ子の .git の値と中のリンクは git）、走査の後に止める。確かめられない所は細目を並べ
    （UNVERIFIED_REASONS の順）、detail に数と対象の中の相対パス。上限と時間切れで打ち切っても、覚えた名前は残る"""
    try:
        scan = _walk_worktree(target_real, limits["worktree_walk"], budget)
    except _Stop as stop:
        if stop.reason == "deadline":
            raise _Stop("deadline", {"stage": "worktree"})
        raise
    network = [reason for reason, hit in (("nested_git_network", scan.network), ("worktree_link_network", scan.link_network)) if hit]
    if network:
        raise _Stop(network[0], reasons=network)
    present = [reason for reason in UNVERIFIED_REASONS if scan.unverified[reason]]
    if present:
        rels = sorted(set(rel for reason in present for rel in scan.unverified[reason]))
        raise _Stop(present[0], {"count": len(rels), "paths": [_shown(rel) for rel in rels[:LINKS_IN_DATA]]}, reasons=present)
    return scan


def _probe_nested(scan, budget, prefix, path, st):
    """名前か引き直しの lstat が .git に当たる項目（path。st はその lstat）を core/gitprobe で確かめる（LD-106 の (2)・LD-109 の
    (4)）。ネットワークの綴りなら所の名前を覚え（リンクは link_network の paths、値と中のリンクは git）、確かめられなければ
    nested_git_unverified"""
    status, label = gitprobe.check(path, st, _lstat, _readlink_judged)
    if status == gitprobe.NETWORK:
        scan.network = True
        (budget.network if _is_link(st) else budget.network_git).append(prefix + label)
    elif status == gitprobe.UNVERIFIED:
        scan.unverified["nested_git_unverified"].append(prefix + label)


def _check_ignore_file(scan, budget, rel, path, st, folder):
    """名前か引き直しの lstat が .gitignore に当たる項目（LD-108 の (1)・LD-109 の (4)。.git にも当たる項目を含む。LD-110 の (4)）。
    リンク・junction・reparse point なら文字列を判定し（ネットワークの綴りなら worktree_link_network、ほかは
    ignore_file_unverified）、フォルダとふつうのファイルのほかの種類（FIFO など）も ignore_file_unverified"""
    if _is_link(st):
        if _note_network(budget, rel, _readlink_judged(path), folder):
            scan.link_network = True
        else:
            scan.unverified["ignore_file_unverified"].append(rel)
    elif not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
        scan.unverified["ignore_file_unverified"].append(rel)


def _walk_worktree(target_real, limit, budget):
    """_scan_worktree の走査"""
    marker_st, _failed = _lstat(os.path.join(target_real, ".git"))
    scan = _Scan()
    count = 0
    pending = [()]
    while pending:
        rel_dir = pending.pop()
        abs_dir = os.path.join(target_real, *rel_dir) if rel_dir else target_real
        prefix = "".join(part + "/" for part in rel_dir)
        names, failed = _listdir(abs_dir)
        if failed:
            if not rel_dir:
                raise _Stop("unreadable_root")
            # 一覧できないフォルダの中の .git も、git は引けることがある（検索の権限だけのフォルダ）
            scan.unverified["nested_git_unverified"].append("/".join(rel_dir))
            continue
        # LD-109 の (4): git と同じ綴りで <フォルダ>/.git と <フォルダ>/.gitignore を引き直す（ファイルシステムが git と同じ引き方で
        # 答える。根の .git は最上位の .git で、_is_top_marker が除く）
        git_st = None
        if rel_dir:
            git_st, git_failed = _lstat(os.path.join(abs_dir, ".git"))
            if git_failed:
                scan.unverified["nested_git_unverified"].append(prefix + ".git")
        ignore_st, ignore_failed = _lstat(os.path.join(abs_dir, ".gitignore"))
        if ignore_failed:
            scan.unverified["ignore_file_unverified"].append(prefix + ".gitignore")
        # 畳むのは引き直しの lstat と同じ項目（装置と番号）を 1 つだけ。ちょうど .git の名前があればそれを選ぶ（ハードリンクの備え）
        exact_listed = ".git" in names
        git_matched = ignore_matched = folded = False
        subdirs = []
        for name in names:
            path = os.path.join(abs_dir, name)
            st, failed = _lstat(path)
            if not rel_dir and _is_top_marker(name, st, marker_st):
                continue
            count += 1
            budget.tick()
            if count > limit:
                raise _Stop("limit_worktree", {"stage": "worktree"})
            rel = prefix + name
            # LD-126 の (3): 対象の設定の物の名前を数える（下の確かめの前。lstat の失敗・種類・畳む .git によらず、一覧の名前だけを見る）
            _note_config(budget, rel, name)
            git_item = git_st is not None and st is not None and _same_entry(st, git_st)
            ignore_item = ignore_st is not None and st is not None and _same_entry(st, ignore_st)
            git_matched = git_matched or git_item
            ignore_matched = ignore_matched or ignore_item
            if not _representable(name):
                # LD-108 の (3): 記録（JSON）にも表示にも載せられない。中へも降りない
                scan.unverified["name_unrepresentable"].append(rel)
                continue
            if failed:
                scan.unverified["nested_git_unverified"].append(rel)
                continue
            if st is None:
                continue
            parts = rel_dir + (name,)
            link = _is_link(st)
            is_dir = not link and stat.S_ISDIR(st.st_mode)
            # LD-110 の (4): .gitignore に当たる項目は、.git に当たるかどうかによらず確かめる（同じ項目を .git と .gitignore の 2 つの
            # 名前で置いた形。畳む .git の項目も、畳む前に確かめる）
            ignore_hit = ignore_item or gitprobe.ignore_file_name(name)
            if ignore_hit:
                _check_ignore_file(scan, budget, rel, path, st, abs_dir)
            if git_item or gitprobe.dot_git_name(name):
                # 名前の照合（dot_git_name）は止める側の備え。畳むのは引き直しの lstat が当たった項目だけ
                _probe_nested(scan, budget, prefix, path, st)
                if git_item and not folded and (name == ".git" or not exact_listed):
                    # 中へ降りず、一覧に載せず、フォルダを入れ子のリポジトリの候補にする（git も stat("<フォルダ>/.git") で当てて
                    # 降りない・載せない）
                    folded = True
                    scan.repo_dirs.add(rel_dir)
                    continue
            elif not ignore_hit and link and _note_network(budget, rel, _readlink_judged(path), abs_dir):
                scan.link_network = True
            if is_dir:
                scan.dirs.append(parts)
                subdirs.append(parts)
            elif link or stat.S_ISREG(st.st_mode):
                # git の一覧と同じく、普通のファイルとリンクだけ（FIFO などの種類は載せない）
                scan.files.append(parts)
        # 引き直しの lstat が当たったのに、一覧の項目のどれとも同じ項目でない（番号を持たないファイルシステム・走査の間の差し替え）
        # ときも、git が引く項目として確かめる（畳まない）
        if git_st is not None and not git_matched:
            _probe_nested(scan, budget, prefix, os.path.join(abs_dir, ".git"), git_st)
        if ignore_st is not None and not ignore_matched:
            _check_ignore_file(scan, budget, prefix + ".gitignore", os.path.join(abs_dir, ".gitignore"), ignore_st, abs_dir)
        pending.extend(reversed(subdirs))
    return scan


def _under(parts, roots, include_self):
    """parts が roots（部分の並びの集合）のどれかの下か（include_self なら同じものも当てる）"""
    stop = len(parts) + (1 if include_self else 0)
    return any(parts[:i] in roots for i in range(1, stop))


def _ignored(candidates, target_real, deps, budget):
    """LD-107 の (1): candidates（部分の並びの並び）のうち、git の除外の規則で無視されるものの集合。git check-ignore --no-index
    --stdin -z（git_ro の ignored_paths）に、各パスの頭に ./ を付けて NUL 区切りで渡す（パスの指定の魔法〔:(glob) など〕を
    読ませない。check-ignore は --literal-pathspecs を受けず、魔法の綴りで全体が止まる）。git は無視されるパスを入力の綴りの
    まま返すので、バイト列で照らす（入力に無い綴りが返れば検査不能）。LD-108 の (8): 渡す量（綴りと区切りの合計）が
    IGNORE_INPUT_LIMIT を超えたら、組み立てを止めて検査不能（limit_ignore_input。表示に WALK_HINT を添える）"""
    if not candidates:
        return set()
    keys = {}
    chunks = []
    size = 0
    for parts in candidates:
        key = b"./" + os.fsencode("/".join(parts))
        size += len(key) + 1
        if size > IGNORE_INPUT_LIMIT:
            raise _Stop("limit_ignore_input", {"stage": "worktree"})
        keys[key] = parts
        chunks.append(key + b"\0")
    result = _git_call("ignored_paths", target_real, deps, budget, stdin=b"".join(chunks))
    budget.check_time()
    data = result.data if isinstance(result.data, bytes) else (result.out or "").encode("utf-8", "surrogateescape")
    ignored = set()
    for item in data.split(b"\0"):
        if not item:
            continue
        parts = keys.get(item)
        if parts is None:
            raise _Stop("git_error", {"call": "ignored_paths", "kind": "unexpected_output", "code": result.code})
        ignored.add(parts)
    return ignored


def _untracked_paths(scan, tracked, gitlinks, target_real, deps, budget):
    """LD-107 の (1): 未追跡の一覧（前の git ls-files --others --exclude-standard と同じ形の相対パスの集合。入れ子のリポジトリは
    フォルダ 1 件）を、走査の結果と索引から作る。git に作業ツリーをたどらせず、無視の判定だけを check-ignore に聞く:
    - 索引の項目（追跡のパス）と、gitlink（submodule）とその下は除く（git の一覧も除く）
    - 名前が .git に当たる項目を持ち、索引の項目を下に持たないフォルダは、入れ子のリポジトリとして中へ降りずにフォルダ 1 件にする
      （git の一覧の形に近く保つため。git がリポジトリとみなさない形もここでは 1 件になる。安全の判定ではない）
    - 無視の判定は 2 回: 先にフォルダ（入れ子のリポジトリを含む）を渡して無視されるフォルダを決め、その下のファイルは渡さない
      （git も無視されたフォルダに降りない。出力と時間を小さくする）。次に残りのファイルとリンクを渡す"""
    index_dirs = set()
    for path in tracked:
        parts = tuple(path.split("/"))
        for i in range(1, len(parts)):
            index_dirs.add(parts[:i])
    gitlink_parts = set(tuple(path.split("/")) for path in gitlinks)
    nested = set(parts for parts in scan.repo_dirs if parts not in index_dirs and not _under(parts, gitlink_parts, True))

    def hidden(parts):
        return _under(parts, gitlink_parts, True) or _under(parts, nested, False)

    dir_candidates = [parts for parts in scan.dirs if not hidden(parts)]
    ignored_dirs = _ignored(dir_candidates, target_real, deps, budget)
    untracked = set()
    for parts in dir_candidates:
        if parts in nested and not _under(parts, ignored_dirs, True):
            untracked.add("/".join(parts))
    file_candidates = [parts for parts in scan.files
                       if "/".join(parts) not in tracked and not hidden(parts) and not _under(parts, ignored_dirs, False)]
    ignored_files = _ignored(file_candidates, target_real, deps, budget)
    for parts in file_candidates:
        if parts not in ignored_files:
            untracked.add("/".join(parts))
    return untracked


def _snapshot_git(record, target_real, deps, limits, budget):
    # LD-109 の (2): 作業ツリーの走査（入れ子の .git・.gitignore・リンクの文字列・表せない名前の確かめ）を、最初の git の呼び出し
    # （git_ro.run。中の版と設定の読み取りの git を含む）より前に動かす。走査は git の結果を使わない（対象の根・上限・予算だけ）ので、
    # 作業ツリーのリンクを経る形は、どの git よりも前に止まる。索引の項目と gitlink は、走査の後の _untracked_paths で使う
    scan = _scan_worktree(target_real, limits, budget)
    top = _git_call("toplevel", target_real, deps, budget)
    top_real = git_ro.resolve_dir(top.out, target_real)
    if top_real is None or not safe_io.same_path(top_real, target_real):
        # 対象の .git/config の core.worktree などで作業ツリーが対象の外を指す
        raise _Stop("toplevel_mismatch")
    git_dir = git_ro.resolve_dir(_git_call("git_dir", target_real, deps, budget).out, target_real)
    common_dir = git_ro.resolve_dir(_git_call("common_dir", target_real, deps, budget).out, target_real)
    head = _git_call("head", target_real, deps, budget)
    index = _git_call("index_entries", target_real, deps, budget)
    try:
        index_entries = git_ro.parse_index_entries(index.out)
    except ValueError:
        raise _Stop("index_unparsed")
    gitlinks = set()
    tracked = set()
    for mode, oid, stage, path in index_entries:
        tracked.add(path)
        if mode == "160000":
            gitlinks.add(path)
    # LD-106 の (2)・LD-107 の (1): 作業ツリーは自分でたどり（上の走査）、git には無視の判定だけを聞く（rev-parse・ls-files -s・
    # check-ignore は作業ツリーをたどらない）
    untracked_paths = _untracked_paths(scan, tracked, gitlinks, target_real, deps, budget)
    all_paths = sorted(tracked | untracked_paths)
    if len(all_paths) > limits["entries"]:
        raise _Stop("limit_entries")
    record["git"] = {
        "head": head.out.strip() if head.code == 0 and head.out.strip() else None,
        "index_sha256": jsonio.sha256_hex(index.out),
        "index_count": len(index_entries),
        "untracked_count": len(untracked_paths),
        "git_dir": safe_io.to_slash(git_dir) if git_dir else None,
        "common_dir": safe_io.to_slash(common_dir) if common_dir else None,
    }
    dir_ok = _dir_ok_cache(target_real, budget)
    entries = {}
    for rel in all_paths:
        budget.tick()
        parts = _safe_parts(rel, target_real)
        if parts is None:
            # 細工した索引の「../」「C:/」などは対象の外を指すので読まない
            entries[rel] = ["u"]
            continue
        if not dir_ok(parts[:-1]):
            entries[rel] = ["lp"]
            continue
        entries[rel] = _entry_for(os.path.join(target_real, *parts), parts[-1], budget, content=True, gitlink=rel in gitlinks,
                                  judge=_link_judge(budget, rel, os.path.join(target_real, *parts[:-1])))
    record["entries"] = entries
    # git のフォルダ（worktree は共有のフォルダの中に自分のフォルダがある。別の場所なら両方を歩く）
    areas = []
    if common_dir:
        areas.append(common_dir)
    if git_dir and not (common_dir and safe_io.is_within(git_dir, common_dir)):
        areas.append(git_dir)
    git_entries = {}
    for i, area in enumerate(areas):
        st, failed = _lstat(area)
        if failed or st is None or _is_link(st) or not stat.S_ISDIR(st.st_mode):
            raise _Stop("git_error", {"call": "git_dir", "kind": "not_dir", "code": None})
        prefix = ".git/" if i == 0 else ".git-dir/"
        classify = _git_area_classifier(budget)
        if _is_top_git_area(area, st, target_real):
            # LD-126 の (3): 対象の最上位の .git のフォルダの中の設定の物も数える（相対パスは対象の根から）
            classify = _config_classifier(budget, classify, ".git/")
        walked = _walk(area, limits["git_entries"], "limit_git_entries", budget, classify, _skip_git_area, prefix=prefix)
        for rel, entry in walked.items():
            git_entries[prefix + rel] = entry
        if len(git_entries) > limits["git_entries"]:
            raise _Stop("limit_git_entries")
    record["git_entries"] = git_entries


def take_snapshot(target, deps=None, limits=None, phase="before", run_id=None):
    """対象の記録を作る（読み取りだけ）。検査不能も記録として返す（status が unverifiable）"""
    deps = deps_mod.ensure(deps)
    limits = dict(DEFAULT_LIMITS, **(limits or {}))
    target_abs = os.path.abspath(target)
    record = _base_record(safe_io.realpath(target_abs), run_id, phase, deps, limits)
    st, failed = _lstat(target_abs)
    if failed or st is None:
        return _unverifiable(record, "target_missing")
    if _is_link(st):
        return _unverifiable(record, "target_link")
    if not stat.S_ISDIR(st.st_mode):
        return _unverifiable(record, "target_not_dir")
    target_real = safe_io.realpath(target_abs)
    budget = _Budget(deps, limits)
    try:
        method = _decide_method(target_real, budget)
        record["method"] = method
        if method == METHOD_GIT:
            _snapshot_git(record, target_real, deps, limits, budget)
        else:
            record["entries"] = _walk(target_real, limits["entries"], "limit_entries", budget,
                                      _config_classifier(budget, _walk_classifier(budget)), _skip_nested_index)
        budget.check_time()
    except _Stop as stop:
        record = _unverifiable(record, stop.reasons, stop.detail)
        record["link_network"] = _network_summary(budget)
        record["target_config"] = _config_summary(budget.config, False)
        return record
    record["counts"]["hashed_bytes"] = budget.used
    record["link_network"] = _network_summary(budget)
    record["target_config"] = _config_summary(budget.config, record["status"] == STATUS_OK)
    return _finish(record)


def _network_summary(budget):
    """LD-93 の (1)・LD-96 の (3): ネットワークや装置の場所を指すリンクの相対パスと git の値の所の名前（それぞれ重複を除いて
    昇順。count は両方の数の和。リンクの先と値の文字列は入れない）"""
    links = sorted(set(budget.network))
    git_values = sorted(set(budget.network_git))
    return {"count": len(links) + len(git_values), "paths": links[:LINKS_IN_DATA], "git": git_values[:LINKS_IN_DATA]}


# ---- 比較 ----


def _valid_record(record):
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        return False
    for name in ("status", "method", "entries", "git_entries", "target_realpath", "digest"):
        if name not in record:
            return False
    if not isinstance(record["entries"], dict) or not isinstance(record["git_entries"], dict):
        return False
    return record["digest"] == jsonio.sha256_obj(_comparable(record))


def _diff_area(before, after, area, prefix=""):
    changes = []
    for path in sorted(set(before) | set(after)):
        if path not in after:
            changes.append({"area": area, "path": prefix + path, "change": "removed"})
        elif path not in before:
            changes.append({"area": area, "path": prefix + path, "change": "added"})
        elif before[path] != after[path]:
            changes.append({"area": area, "path": prefix + path, "change": "modified"})
    return changes


def _counts(changes):
    counts = {"added": 0, "removed": 0, "modified": 0}
    for change in changes:
        counts[change["change"]] += 1
    return counts


def compare(before, after):
    """事前と事後の記録を比べる。result は unchanged・changed・unverifiable"""
    reasons = []
    for record in (before, after):
        if not _valid_record(record):
            reasons.append("record_invalid")
        elif record["status"] != STATUS_OK:
            reasons.extend(record.get("reasons") or ["record_invalid"])
    if not reasons and os.path.normcase(before["target_realpath"]) != os.path.normcase(after["target_realpath"]):
        reasons.append("target_changed")
    if reasons:
        return {"result": UNVERIFIABLE, "reasons": sorted(set(reasons)), "changes": [], "counts": _counts([])}
    changes = []
    if before["method"] != after["method"]:
        changes.append({"area": "meta", "path": ".git", "change": "added" if after["method"] == METHOD_GIT else "removed"})
    else:
        if before["method"] == METHOD_GIT:
            for key, label in (("head", "HEAD"), ("index_sha256", "（索引）")):
                if (before["git"] or {}).get(key) != (after["git"] or {}).get(key):
                    changes.append({"area": "meta", "path": label, "change": "modified"})
        changes.extend(_diff_area(before["entries"], after["entries"], "worktree"))
        changes.extend(_diff_area(before["git_entries"], after["git_entries"], "git"))
    return {"result": CHANGED if changes else UNCHANGED, "reasons": [], "changes": changes, "counts": _counts(changes)}


# ---- B06・B30 ----


def _target_of(state):
    target = state.get("target_realpath")
    if not target:
        raise _Stop("target_unknown")
    return target


def _work_record_path(deps, run_id, name):
    return os.path.join(paths.work_dir(deps, run_id), name)


def _roots(deps, state):
    return paths.roots(deps, state.get("data_root"), state.get("target_realpath"))


def _walk_stopped(records):
    """LD-106 の (2): 入れ子の .git の確かめの走査が、件数の上限か時間の上限で打ち切られた記録があるか（LD-108 の (8): 無視の判定に
    渡す量の上限も同じ）"""
    for record in records:
        if not isinstance(record, dict):
            continue
        detail = record.get("detail")
        stage = detail.get("stage") if isinstance(detail, dict) else None
        if stage == "worktree" and set(record.get("reasons") or []) & {"limit_worktree", "deadline", "limit_ignore_input"}:
            return True
    return False


def _walk_hint(records):
    """検査不能の行の末尾に足す次の手段（走査を打ち切ったときだけ。ほかは空）"""
    return "。" + WALK_HINT if _walk_stopped(records) else ""


def _metadata_detail(records):
    """LD-106 の (12): 記録（並びの先のものから）の git_metadata_link の細目（GIT_DETAIL_LABELS にあるものだけ。無ければ None）"""
    for record in records:
        if not isinstance(record, dict) or "git_metadata_link" not in (record.get("reasons") or []):
            continue
        detail = record.get("detail")
        if isinstance(detail, dict) and detail.get("detail") in GIT_DETAIL_LABELS:
            return detail["detail"]
    return None


def _reason_text(reasons, records=()):
    """理由の表示の文。git_metadata_link は、records（理由のもとの記録）に細目があればその文にする（LD-106 の (12)）"""
    detail = _metadata_detail(records)
    labels = []
    for code in reasons:
        if code == "git_metadata_link" and detail is not None:
            labels.append(GIT_DETAIL_LABELS[detail])
        else:
            labels.append(REASON_LABELS.get(code, code))
    return "・".join(labels) if labels else "不明"


def _method_text(record):
    return {"git": "git", "walk": "大きさと更新時刻"}.get(record.get("method"), "不明")


def _shown(rel):
    """表示と data に出す相対パス（対象の名前はデータ。git_ro.has_control_characters が当てる文字〔制御文字・行と段落の区切りと、
    core/hiddenchars の隠し文字の表。LD-109 の (5) で report/mask と 1 つの表にした〕と、表せない文字〔サロゲート〕は U+FFFD にする）"""
    out = []
    for ch in rel:
        if git_ro.has_control_characters(ch) or 0xD800 <= ord(ch) <= 0xDFFF:
            out.append(REPLACEMENT)
        else:
            out.append(ch)
    return "".join(out)


def _unverified_lines(record):
    """LD-106 の (2)・LD-108 の (1)(3): 走査が確かめられなかった所（入れ子の .git・.gitignore・表せない名前など）の、対象の中の
    相対パスの行（値は出さない。上限を超えた分は数だけ）"""
    detail = record.get("detail")
    if not set(record.get("reasons") or []) & set(UNVERIFIED_REASONS) or not isinstance(detail, dict):
        return []
    rels = [rel for rel in detail.get("paths") or [] if isinstance(rel, str)]
    lines = ["  確かめられない所: " + _shown(rel) for rel in rels[:LINKS_IN_DISPLAY]]
    count = detail.get("count")
    rest = (count if isinstance(count, int) else len(rels)) - len(lines)
    if rest > 0:
        lines.append("  ほか %d 件" % rest)
    return lines


def _network_envelope(cmd, run_id, record, data):
    """LD-93 の (1)・LD-96 の (3): ネットワークや装置の場所を指すリンクか git の値があれば診断を止める（終了コード 10。
    リンクの先と値の文字列は出さない）"""
    network = record["link_network"]
    git_values = network.get("git") or []
    links = network["count"] - len(git_values)
    book = reasons.book()
    stop = book.stop(LINK_NETWORK_CODE)
    display = []
    if links:
        display.append("対象の記録: ネットワークや装置の場所を指すリンクが %d 件あります（リンクの文字列だけで判定し、リンクの先は開いていません）"
                       % links)
        display.extend("  リンク: " + _shown(rel) for rel in network["paths"][:LINKS_IN_DISPLAY])
        if links > LINKS_IN_DISPLAY:
            display.append("  ほか %d 件" % (links - LINKS_IN_DISPLAY))
    if git_values:
        display.append("対象の記録: ネットワークや装置の場所を指す git の値が %d か所あります（値の文字列だけで判定し、git を呼んでいません）"
                       % len(git_values))
        display.extend("  git の値: " + _shown(label) for label in git_values[:LINKS_IN_DISPLAY])
    if record["status"] != STATUS_OK:
        display.append("対象の記録: 検査不能（%s）%s" % (_reason_text(record["reasons"], (record,)), _walk_hint((record,))))
    return output.envelope(cmd, run_id=run_id, exit_code=10, stop=stop, reasons=[LINK_NETWORK_CODE],
                           display=display + reasons.display_lines(stop), data=data, book=book)


def snapshot_envelope(run_id, deps=None, limits=None):
    """B06 `tree snapshot --run <R>`: 事前の記録を作業フォルダに書く。検査不能は終了コード 12。ネットワークや装置の場所を
    指すリンクがあれば TARGET_LINK_NETWORK で止める（終了コード 10。LD-93 の (1)）"""
    cmd = "tree snapshot"
    deps = deps_mod.ensure(deps)
    try:
        state = window.load_state(deps, run_id)
        try:
            target = _target_of(state)
        except _Stop as stop:
            record = _base_record("", run_id, "before", deps, dict(DEFAULT_LIMITS, **(limits or {})))
            record["target_realpath"] = None
            record = _unverifiable(record, stop.reason)
        else:
            record = take_snapshot(target, deps=deps, limits=limits, phase="before", run_id=run_id)
        path = _work_record_path(deps, run_id, BEFORE_NAME)
        safe_io.write_json(path, record, _roots(deps, state))
    except BBError as exc:
        return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    ok = record["status"] == STATUS_OK
    data = {
        "status": record["status"],
        "method": record["method"],
        "entries": record["counts"]["entries"],
        "git_entries": record["counts"]["git_entries"],
        "reasons": record["reasons"],
        "detail": record["detail"],
        "record": safe_io.to_slash(path),
        "link_network": {"count": record["link_network"]["count"], "paths": [_shown(rel) for rel in record["link_network"]["paths"]],
                         "git": [_shown(label) for label in record["link_network"].get("git") or []]},
        # LD-126 の (3): 対象の設定の数え（記録と同じ値。相対パスは記録の前に表示の置き換えを通してある。表示の行は足さない。止める
        # 判定と問の文は読む側が recorded_target_config で行う）
        "target_config": dict(record["target_config"], kinds=dict(record["target_config"]["kinds"]),
                              paths=list(record["target_config"]["paths"])),
    }
    if record["link_network"]["count"]:
        try:
            return _network_envelope(cmd, run_id, record, data)
        except BBError as exc:
            return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    if ok:
        display = ["対象の記録: %d 件（方式 %s・git のフォルダ %d 件）" % (data["entries"], _method_text(record), data["git_entries"])]
    else:
        display = ["対象の記録: 検査不能（%s）。終了時の不変の確認は「検査不能」になります%s"
                   % (_reason_text(record["reasons"], (record,)), _walk_hint((record,)))]
        display.extend(_unverified_lines(record))
    return output.envelope(cmd, run_id=run_id, exit_code=0 if ok else 12, display=display, data=data)


def _load_before(deps, run_id):
    path = _work_record_path(deps, run_id, BEFORE_NAME)
    try:
        record = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=RECORD_MAX_READ, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, "before_invalid"
    if record is None:
        return None, "no_before"
    if not _valid_record(record) or record.get("run_id") != run_id or record.get("phase") != "before":
        return None, "before_invalid"
    return record, None


def recorded_target_config(deps, run_id):
    """LD-126 の (3)・N6: その実行の事前の記録（作業フォルダの tree-before.json）の、対象の中の Claude Code の設定の物の数え。
    (summary, problem) を返す（run_id の形が違えば paths の BBError のまま）。
    - summary は {"complete", "count", "kinds", "paths"}（記録の target_config の写し）。paths は対象の中の相対パス（/ 区切り）で、
      生の綴りの昇順の先頭 TARGET_CONFIG_IN_DATA 件を表示の置き換え（_shown。隠し文字・制御文字・表せない文字を REPLACEMENT の
      U+FFFD）に通したもの。count が paths の数より大きければ切り詰めている。対象の文字列なので、問の文に出す前に読む側が長さと
      置き換えの有無で確かめる（N7。REPLACEMENT を含む値は、隠し文字などを含んでいた名前）
    - problem は None（記録の status が ok で、数え終えた）・record_unverifiable（記録が検査不能で終わった。summary の数はそれまでに
      見つけた分で、0 でも「無い」とは言えない）・record_missing（記録が無い）・record_invalid（読めない・schema・run_id・phase・
      digest・target_config の形が合わない。target_config の無い前の版の記録を含む。summary は None）
    読む側は、problem が None でないとき数を 0 と扱わない（止める側に倒す）"""
    record, problem = _load_before(deps, run_id)
    if problem is not None:
        return None, "record_missing" if problem == "no_before" else "record_invalid"
    ok = record.get("status") == STATUS_OK
    summary = record.get("target_config")
    if not _valid_config(summary, ok):
        return None, "record_invalid"
    copy = dict(summary, kinds=dict(summary["kinds"]), paths=list(summary["paths"]))
    return copy, None if ok else "record_unverifiable"


def _persist(deps, state, run_id, before, after):
    """対象フォルダの runs/{run_id}/ に事前・事後の記録を写す（4.3。登録簿の target_dir があるときだけ）。
    写せなくても比較の結果は変えない（理由を data と display に出す）"""
    key = state.get("target_key")
    if not key or not schema.is_target_key(key):
        return {"persisted": False, "why": "no_target_key"}
    try:
        entry = registry.load(deps, key)
    except BBError:
        return {"persisted": False, "why": "registry_unreadable"}
    if not entry or not entry.get("target_dir"):
        return {"persisted": False, "why": "no_target_dir"}
    roots = _roots(deps, state)
    run_dir = os.path.join(entry["target_dir"], "runs", run_id)
    try:
        safe_io.ensure_dir(run_dir, roots)
        if before is not None:
            safe_io.write_json(os.path.join(run_dir, BEFORE_NAME), before, roots)
        safe_io.write_json(os.path.join(run_dir, AFTER_NAME), after, roots)
    except safe_io.SafeIOError as exc:
        return {"persisted": False, "why": "write_failed_" + exc.kind}
    return {"persisted": True, "run_dir": safe_io.to_slash(run_dir)}


def verify_envelope(run_id, deps=None, limits=None):
    """B30 `tree verify --run <R>`: 事後の記録を作って比べる。差分 0 は 0、差分あり・検査不能は 12"""
    cmd = "tree verify"
    deps = deps_mod.ensure(deps)
    try:
        state = window.load_state(deps, run_id)
        before, before_problem = _load_before(deps, run_id)
        try:
            target = _target_of(state)
        except _Stop as stop:
            after = _unverifiable(_base_record("", run_id, "after", deps, dict(DEFAULT_LIMITS, **(limits or {}))), stop.reason)
            after["target_realpath"] = None
        else:
            after = take_snapshot(target, deps=deps, limits=limits, phase="after", run_id=run_id)
        safe_io.write_json(_work_record_path(deps, run_id, AFTER_NAME), after, _roots(deps, state))
        problems = [] if before_problem is None else [before_problem]
        if after["status"] != STATUS_OK or after.get("target_realpath") is None:
            problems.extend(after["reasons"] or ["record_invalid"])
        if problems:
            verdict = {"result": UNVERIFIABLE, "reasons": sorted(set(problems)), "changes": [], "counts": _counts([])}
        else:
            verdict = compare(before, after)
        persisted = _persist(deps, state, run_id, before, after)
    except BBError as exc:
        return output.error_envelope(cmd, run_id, exc.exit_code, exc.message)
    data = {
        "result": verdict["result"],
        "reasons": verdict["reasons"],
        "counts": verdict["counts"],
        # LD-108 の (6): 差分のパスは対象の名前（データ）なので、表示の置き換え（_shown）を通す
        "changes": [dict(change, path=_shown(change["path"])) for change in verdict["changes"][:CHANGES_IN_DATA]],
        "changes_total": len(verdict["changes"]),
        "method": after.get("method"),
        "entries": after["counts"]["entries"],
        "record": safe_io.to_slash(_work_record_path(deps, run_id, AFTER_NAME)),
    }
    data.update(persisted)
    if verdict["result"] == UNCHANGED:
        display = ["対象の不変: 差分 0（方式 %s・記録 %d 件）" % (_method_text(after), data["entries"])]
        exit_code = 0
    elif verdict["result"] == CHANGED:
        c = verdict["counts"]
        display = ["対象の不変: 差分あり（追加 %d・削除 %d・変更 %d）。対象が診断の間に変わりました" % (c["added"], c["removed"], c["modified"])]
        labels = {"added": "追加", "removed": "削除", "modified": "変更"}
        for change in verdict["changes"][:CHANGES_IN_DISPLAY]:
            display.append("  %s: %s" % (labels[change["change"]], _shown(change["path"])))
        if len(verdict["changes"]) > CHANGES_IN_DISPLAY:
            display.append("  ほか %d 件" % (len(verdict["changes"]) - CHANGES_IN_DISPLAY))
        exit_code = 12
    else:
        display = ["対象の不変: 検査不能（%s）。「差分 0」とは書きません%s"
                   % (_reason_text(verdict["reasons"], (after, before)), _walk_hint((after, before)))]
        display.extend(_unverified_lines(after))
        exit_code = 12
    if not persisted["persisted"] and persisted["why"].startswith("write_failed"):
        display.append("記録を対象フォルダに写せませんでした（%s）" % persisted["why"])
    return output.envelope(cmd, run_id=run_id, exit_code=exit_code, display=display, data=data)


# ---- サブコマンドの入口（entry/dispatch の module_main が呼ぶ。argv は REST の語の並び）----


def main(argv, deps=None):
    """B06 `tree snapshot --run <R>`・B30 `tree verify --run <R>`。封筒を出して終了コードを返す"""
    argv = list(argv)
    if len(argv) != 4 or argv[0] != "tree" or argv[1] not in ("snapshot", "verify") or argv[2] != "--run" or not schema.is_run_id(argv[3]):
        raise BBError("使い方: tree snapshot --run <run_id> / tree verify --run <run_id>", exit_code=2)
    build = snapshot_envelope if argv[1] == "snapshot" else verify_envelope
    return output.emit(build(argv[3], deps=deps))
