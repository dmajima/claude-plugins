# git の読み取り専用の呼び出し表
# - git を起動するのはこのモジュールだけ。呼び出しは表（CALLS）の ID と検査した引数だけで作り、任意の引数の git は作らない
# - 全命令に GLOBAL_FLAGS（--no-optional-locks・-c core.fsmonitor=false・-c core.pager=cat・-c safe.bareRepository=explicit・
#   -c core.multiPackIndex=false・-c core.sparseCheckout=false・-c sparse.expectFilesOutsideOfPatterns=true・-c index.sparse=false・
#   -c index.threads=1）を付ける（multi-pack-index の pack の名前
#   から git が作るパスを開かせない。索引を読む段で、skip-worktree の項目の名前を lstat させず、tree のオブジェクトを書かせず、
#   EOIE・IEOT の offset から読ませない。鍵の点検は GLOBAL_FLAGS の上の注記）
# - 子の git の出力はバイト列で受け、改行を変えずに明示の UTF-8 で解く（テキストのモードは単独の CR と CRLF を LF に
#   変えるので、設定の鍵の中の CR で鍵と値の切れ目がずれる）。設定の読み取りは UTF-8 として厳しく解き、表の呼び出しと標準エラーは
#   不正なバイトを置き換える
# - --no-ext-diff・--no-textconv は diff の機構を持つ命令（DIFF_FLAG_COMMANDS）にだけ付ける。ほかの命令
#   （NO_DIFF_FLAG_COMMANDS）は受け付けない。status に付けるなら --ignore-submodules=all も付ける
# - 実機の確認（2026-11-23・git 2.41.0.windows.2・workspace/tmp/t106-ld46/）で、固定のフラグでは止まらない経路が 3 つあった
#   (1) status・diff・diff-files・diff-index は作業ツリーの内容を読み直すとき、対象の .git/config の filter.<名前>.clean を実行する
#       → 表に入れない（WORKTREE_CONTENT_COMMANDS）。tree_guard は status の代わりに ls-files -s と自前のハッシュを使う
#   (2) log・show は log.showSignature=true のとき gpg.program を実行する → --no-show-signature を必須にする
#   (3) 部分 clone の遅延取得は、対象の .git/config の remote.<名前>.uploadpack などを実行する（rev-parse <oid>^{commit}・
#       merge-base --is-ancestor・cat-file で確認）→ 環境に GIT_ALLOW_PROTOCOL=none と GIT_NO_LAZY_FETCH=1
#       （-c protocol.allow=never は対象の protocol.<名前>.allow=always に負ける。GIT_NO_LAZY_FETCH を理解しない版の git には効かず、
#       どの版から効くかは確かめていない）。GIT_NO_LAZY_FETCH を理解しない git では、遅延取得の子の fetch が
#       プロトコルの拒否の前に宛先を stat するので、部分 clone の鍵がある対象では版によらず git を呼ばない（環境の
#       固定は多層の備えとして残す）
# - safe.directory で止められたときは上書きせず UNSAFE_REPOSITORY として返す（呼び手が「検査不能」にする）
# - git を呼ぶ前に、cwd から git の順で .git を探し、値とリンクを確かめる（inspect_metadata。
#   詳しくはその節の冒頭）。ネットワークや装置の場所の綴りがあれば git を呼ばずに NETWORK_PATH（呼び手が TARGET_LINK_NETWORK で
#   止める）、確かめられなければ METADATA_LINK（理由の細目は GitResult.detail）、bare の形の段なら BARE_REPOSITORY、
#   見つからなければ NOT_REPOSITORY を返す。git は確かめた作業ツリーの根を cwd に、その親を GIT_CEILING_DIRECTORIES にして呼ぶ
#   （git にほかの場所を探させない。天井を付けられないときは、根が最上位でない限り呼ばない）。git の版が 2.38 より
#   前か読めなければ呼ばない
# - 表に、git に作業ツリーをたどらせる命令（ls-files --others など）を置かない（未追跡のフォルダの入れ子の .git を
#   git が読むため）。B06・B30 の未追跡の一覧は tree_guard が作業ツリーを自分でたどって作り、無視の判定だけを check-ignore の
#   標準入力で聞く（ignored_paths。標準入力を読む呼び出しは Call.stdin が真のものだけ）
# - 子が終わった後に出力の読み手と標準入力の書き手が時間の内に終わらなければ、途中までの出力を使わずに TIMEOUT
#   （そのときは管を閉じずに返す。読み手が持つロックを close が待ち、戻らなくなるため）
# - 表の各行の引数を、呼び出しごとの許可の一覧（ALLOWED_CALLS）と完全一致で突き合わせる（table_violations）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import os
import re
import secrets
import stat
import struct
import subprocess
import threading
import unicodedata

from core import deps as deps_mod
from core import envpolicy, gitshape, hiddenchars, names, netspell, paths, safe_io

# ---- 固定のフラグと環境 ----

# 読み取りの命令に索引や作業ツリーの名前を触らせる設定の鍵と、索引の読み方を変える設定の鍵は、
# ここ（GLOBAL_FLAGS）で固定し、PROTECTED_CONFIG と表の試験（test_tree_git_ro の CallTable）で呼び出しごとの -c の上書きから守る
# （コマンド行の -c は対象の設定〔config.worktree を含む〕と利用者のグローバルの設定に勝つ）。git の版を上げるときの点検の項目:
# (a) 表の命令（B06・B30 では rev-parse・ls-files -z -s・check-ignore --no-index --stdin -z）が索引を読む所（repository.c の
# repo_read_index・read-cache.c の do_read_index・read_index_from・post_read_index_from）と、パスを lstat・open する所を git の
# ソースで読み、当たる鍵をここに足す (b) 索引の読み方を変える設定（index.threads と、ハッシュの長さを決める
# core.repositoryformatversion・extensions.objectFormat〔setup.c の read_repository_format〕）が増えていないか、EOIE の読み方
# （read-cache.c の read_eoie_extension の位置と長さ）が変わっていないかを読み、index_extensions と _check_config の objectFormat の
# 決め方を git と同じ読み方にそろえる (c) 新しい拡張の印（read-cache.c の CACHE_EXT_ と read_index_extension）を読み、記憶の中だけで
# 扱う印に限って INDEX_EXT_ALLOWED に足す（足さない印は index_unreadable で止まる）
# - core.sparseCheckout=false・sparse.expectFilesOutsideOfPatterns=true: 索引を読むときの sparse-index.c の
#   clear_skip_worktree_from_present_files が、skip-worktree の印の項目の名前（索引の値。確かめていないので、根の外へ出る相対の
#   名前やネットワークの綴りも通る）を、作業ツリーの根からのパスとして lstat する（path_found）。どちらか 1 つで止まる
#   （2.41.0.windows.2 と Linux の 2.53.0 で確かめた。ls-files -t の印が H にならず S のまま）
# - index.sparse=false: 索引を読むときの ensure_correct_sparsity → convert_to_sparse が、cache_tree_update（無い tree も書く形）で
#   tree のオブジェクトを書く（既にあれば mtime を更新する。cone と index.sparse=true の対象で確かめた）。is_sparse_index_allowed は
#   core.sparseCheckout・core.sparseCheckoutCone・index.sparse のすべてを求めるので、core.sparseCheckout=false の備えの 2 つ目
# - index.threads=1: do_read_index は index.threads（対象の設定でも利用者のグローバルの設定でも決まる。true は
#   項目の数と CPU の数による）が 2 以上なら、末尾の EOIE の offset から拡張を別の thread で読み、3 以上なら IEOT の offset から
#   項目も読む（項目の後ろから順に読む index_extensions と食い違い、sdir・link の確かめを迂回される）。1 なら EOIE も IEOT も使わず、
#   項目の後ろから順に読む（2.41.0.windows.2 で確かめた）。index_extensions の EOIE の確かめは、この鍵が効かない版への備え
# - 2026-11-28 の点検（git 2.41.0 と Git for Windows 2.41.0.windows.2 のソース）で、当たらないので足さなかった鍵:
#   core.preloadIndex（preload_index を呼ぶのは repo_read_index_preload と refresh_index だけで、3 つの命令は呼ばない）・
#   core.fscache（Git for Windows。enable_fscache を呼ぶ所〔refresh_index・preload_index など〕の中でだけ効き、3 つの命令は呼ばない）・
#   core.untrackedCache と feature.manyFiles（tweak_untracked_cache は記憶の中の形を変えるだけ）・core.splitIndex（tweak_split_index も
#   記憶の中だけ）・Git for Windows の core.useBuiltinFSMonitor（core.fsmonitor に値があるときは読まれない）
GLOBAL_FLAGS = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.pager=cat", "-c", "safe.bareRepository=explicit",
                "-c", "core.multiPackIndex=false", "-c", "core.sparseCheckout=false", "-c", "sparse.expectFilesOutsideOfPatterns=true",
                "-c", "index.sparse=false", "-c", "index.threads=1")
DIFF_FLAGS = ("--no-ext-diff", "--no-textconv")
STATUS_FLAGS = ("--ignore-submodules=all",)
SIGNATURE_FLAGS = ("--no-show-signature",)

# 子プロセスの git に固定で渡す環境（envpolicy.child_env の extra。GIT_ で始まるものは envpolicy.CHILD_GIT_FIXED と同じ値）。
# GIT_ALLOW_PROTOCOL・GIT_NO_LAZY_FETCH は部分 clone の遅延取得を起こさないため（上の (3)）。LC_ALL=C は git の失敗の文言を英語にそろえるため
FIXED_ENV = (
    ("GIT_TERMINAL_PROMPT", "0"),
    ("GIT_PAGER", "cat"),
    ("GIT_CONFIG_NOSYSTEM", "1"),
    ("GIT_ALLOW_PROTOCOL", "none"),
    ("GIT_NO_LAZY_FETCH", "1"),
    ("LC_ALL", "C"),
)

# 実機で --no-ext-diff・--no-textconv を受け付けた命令（diff の機構を持つ）
DIFF_FLAG_COMMANDS = frozenset(("log", "show", "diff", "diff-files", "diff-index", "diff-tree", "rev-list"))
# 受け付けない命令（実機で終了 129「unknown option」。rev-parse は終了 0 のまま 2 つを出力に混ぜる）
NO_DIFF_FLAG_COMMANDS = frozenset(
    ("status", "ls-files", "rev-parse", "check-ignore", "merge-base", "cat-file", "config", "for-each-ref", "ls-tree", "symbolic-ref")
)
# 作業ツリーの内容を読み直し、対象の .git/config の filter を実行し得る命令（固定のフラグで止まらない）。表に入れない
WORKTREE_CONTENT_COMMANDS = frozenset(("status", "diff", "diff-files", "diff-index"))
# 署名の検証で gpg.program を実行し得る命令（--no-show-signature が要る）
SIGNATURE_COMMANDS = frozenset(("log", "show"))
# 表に置いてよい命令（読み取りだけ）
READ_SUBCOMMANDS = (DIFF_FLAG_COMMANDS | NO_DIFF_FLAG_COMMANDS) - WORKTREE_CONTENT_COMMANDS
# 表に置いてはならない引数（内容の変換・外部の実行・サブモジュールの再帰）
FORBIDDEN_ARGS = frozenset(
    ("--ext-diff", "--textconv", "--filters", "--show-signature", "--recurse-submodules", "--upload-pack", "--receive-pack", "--exec")
)
# 呼び出しごとの -c で上書きしてはならない設定（固定のフラグの値。小文字）
PROTECTED_CONFIG = frozenset(("core.fsmonitor", "core.pager", "safe.barerepository", "core.multipackindex", "core.sparsecheckout",
                              "sparse.expectfilesoutsideofpatterns", "index.sparse", "index.threads"))
# ls-files で、git に作業ツリーのフォルダをたどらせる引数（未追跡の一覧・消える候補の一覧）。表に置かない
LS_FILES_WALK_ARGS = frozenset(("--others", "-o", "--killed", "-k", "--directory"))

TIMEOUT_S = 30
OUT_LIMIT = 32 * 1024 * 1024
ERR_LIMIT = 64 * 1024
ERR_KEEP = 4096
# 子が終わった後に、出力の読み手と標準入力の書き手を待つ秒数。待っても終わらなければ（子の子が出力の管を持ち
# 続けるなど）、途中までの出力を使わずに TIMEOUT にする
READER_JOIN_S = 5

# ---- 結果の種類 ----

OK = "ok"
FAILED = "failed"
UNSAFE_REPOSITORY = "unsafe_repository"
NOT_REPOSITORY = "not_repository"
GIT_MISSING = "git_missing"
UNSAFE_GIT_PATH = "unsafe_git_path"
TIMEOUT = "timeout"
OUTPUT_LIMIT = "output_limit"
EXEC_ERROR = "exec_error"
# git を呼ばなかった（.git の値かリンクがネットワークや装置の場所を指す・読む経路のリンクで確かめられない）
NETWORK_PATH = "network_path"
METADATA_LINK = "metadata_link"
# git の探索の経路に bare の形のフォルダがあるので git を呼ばなかった
BARE_REPOSITORY = "bare_repository"
# remote_url の値に制御文字（has_control_characters）があるので値を返さなかった（呼び手は読めないとして扱い、
# 値を表示にも記録にも出さない）
CONTROL_CHARACTERS = "control_characters"

# ---- 引数の形（オプションに見える値・リビジョンの記法・パスの指定の魔法を通さない）----

_REV = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,127}")
_HEX_PREFIX = re.compile(r"[0-9a-f]{4,64}")
_RELPATH = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._/-]{0,255}")


def _valid_rev(value):
    if not isinstance(value, str) or not _REV.fullmatch(value):
        return False
    if ".." in value or "//" in value or "/." in value:
        return False
    return not value.endswith((".", "/", ".lock"))


def _valid_hex_prefix(value):
    return isinstance(value, str) and bool(_HEX_PREFIX.fullmatch(value))


def _valid_relpath(value):
    if not isinstance(value, str) or not _RELPATH.fullmatch(value):
        return False
    parts = value.split("/")
    if parts[-1] == "":
        parts = parts[:-1]
    return bool(parts) and all(part not in ("", ".", "..") for part in parts)


PARAM_KINDS = {"rev": _valid_rev, "hex_prefix": _valid_hex_prefix, "relpath": _valid_relpath}
_SAMPLE = {"rev": "HEAD", "hex_prefix": "abcd", "relpath": "x"}


class Call(object):
    """呼び出し表の 1 行。params は (引数の形, 書式) の組。ok_codes は「完了」と扱う終了コード。stdin は標準入力を読む呼び出しか
    （--stdin を持つ命令だけ。run がバイト列を渡す）"""

    __slots__ = ("call_id", "sub", "fixed", "params", "ok_codes", "config", "purpose", "stdin")

    def __init__(self, call_id, sub, fixed=(), params=(), ok_codes=(0,), config=(), purpose="", stdin=False):
        self.call_id = call_id
        self.sub = sub
        self.fixed = tuple(fixed)
        self.params = tuple(params)
        self.ok_codes = tuple(ok_codes)
        self.config = tuple(config)
        self.purpose = purpose
        self.stdin = bool(stdin)


# 0.1.0 の呼び出し表。diff の機構を持つ命令と作業ツリーの内容を読み直す命令は使わない
CALLS = dict(
    (call.call_id, call)
    for call in (
        Call("toplevel", "rev-parse", ("--show-toplevel",), purpose="作業ツリーの最上位（tree_guard・B04）"),
        Call("git_dir", "rev-parse", ("--absolute-git-dir",), purpose="git のフォルダ（tree_guard）"),
        Call("common_dir", "rev-parse", ("--git-common-dir",), purpose="共有の git のフォルダ。相対で返ることがある（tree_guard・除外の確認）"),
        Call("head", "rev-parse", ("--verify", "-q", "HEAD"), ok_codes=(0, 1), purpose="HEAD（1 は最初のコミットの前）"),
        Call("is_shallow", "rev-parse", ("--is-shallow-repository",), purpose="浅い clone か（版確認）"),
        Call(
            "rev_commit",
            "rev-parse",
            ("--verify", "-q"),
            params=(("rev", "{}^{{commit}}"),),
            ok_codes=(0, 1),
            purpose="版の識別子をコミットに解く（版確認。1 は解けない・曖昧）",
        ),
        Call("disambiguate", "rev-parse", (), params=(("hex_prefix", "--disambiguate={}"),), purpose="短縮 SHA の候補（版確認）"),
        Call(
            "is_ancestor",
            "merge-base",
            ("--is-ancestor",),
            params=(("rev", "{}"), ("rev", "{}")),
            ok_codes=(0, 1),
            purpose="祖先関係（0 は祖先か同一・1 は祖先でない）",
        ),
        Call("index_entries", "ls-files", ("-z", "-s"), purpose="索引の内容（モード・blob・段・パス）"),
        # B06・B30 の未追跡の一覧は ls-files --others を使わない（git が作業ツリーをたどり、未追跡のフォルダの
        # 入れ子の .git を読む）。tree_guard が作業ツリーを自分でたどって候補を集め、無視の判定だけをこの呼び出しで git に聞く。
        # check-ignore は作業ツリーを一覧しない。触れるのは、与えたパスの祖先のフォルダ（根を含み、除外されたフォルダで止まる）の
        # .gitignore を開くこと、祖先の部分の lstat（パスがリンクの先へ進まないことの確かめ）、フォルダだけの規則のときのパスそのものの
        # lstat だけ。Git for Windows は .gitignore が junction だとリンクとして拒まずに開くので（2.41.0.windows.2 で
        # 「unable to access … Permission denied」の警告を確かめた）、tree_guard は名前が .gitignore に当たる項目がリンク・reparse
        # point・普通でない種類ならこの呼び出しをしない。パスは標準入力に NUL 区切りで渡し、出力は無視されるパスだけ（入力の綴りの
        # まま）。--no-index は索引を読まない（索引を読むと、gitlink の下のパスで全体が致命的に失敗し、パスごとに索引の全体を照らす
        # ので遅い。索引の項目と gitlink の下は呼び手が除いて渡す）
        Call(
            "ignored_paths",
            "check-ignore",
            ("--no-index", "--stdin", "-z"),
            ok_codes=(0, 1),
            stdin=True,
            purpose="与えたパスのうち無視されるもの（B06・B30 の未追跡の一覧。作業ツリーをたどらない。0 は 1 件以上・1 は無し）",
        ),
        Call("tracked_under", "ls-files", ("-z", "--"), params=(("relpath", "{}"),), purpose="パスの下の追跡済みのファイル（除外の確認）"),
        Call(
            "check_ignore",
            "check-ignore",
            ("-v", "--"),
            params=(("relpath", "{}"),),
            ok_codes=(0, 1),
            config=("-c", "core.quotePath=false"),
            purpose="除外の出どころ（除外の確認。-q と -v は同時に使えない）",
        ),
        Call(
            "remote_url",
            "config",
            ("--get", "remote.origin.url"),
            ok_codes=(0, 1),
            purpose="remote.origin.url（scope の target.remote。userinfo を除いて返す。制御文字があれば値を返さない）",
        ),
    )
)

# 呼び出しごとの引数の許可の一覧（完全一致）。値は (命令, 呼び出しごとの -c, 固定の引数, 引数の形と書式)。表の行を
# 足し・変えるときは、ここも同じ形で足し・変える（table_violations が突き合わせる）。否定の一覧（FORBIDDEN_ARGS・
# LS_FILES_WALK_ARGS）は、長いオプションの省略（--oth）・束ねた短いオプション（-zo）・作業ツリーを読むほかの引数（-m・-d・--eol・
# -X・--exclude-from）を当てないので、許可の一覧を正とする
ALLOWED_CALLS = {
    "toplevel": ("rev-parse", (), ("--show-toplevel",), ()),
    "git_dir": ("rev-parse", (), ("--absolute-git-dir",), ()),
    "common_dir": ("rev-parse", (), ("--git-common-dir",), ()),
    "head": ("rev-parse", (), ("--verify", "-q", "HEAD"), ()),
    "is_shallow": ("rev-parse", (), ("--is-shallow-repository",), ()),
    "rev_commit": ("rev-parse", (), ("--verify", "-q"), (("rev", "{}^{{commit}}"),)),
    "disambiguate": ("rev-parse", (), (), (("hex_prefix", "--disambiguate={}"),)),
    "is_ancestor": ("merge-base", (), ("--is-ancestor",), (("rev", "{}"), ("rev", "{}"))),
    "index_entries": ("ls-files", (), ("-z", "-s"), ()),
    "ignored_paths": ("check-ignore", (), ("--no-index", "--stdin", "-z"), ()),
    "tracked_under": ("ls-files", (), ("-z", "--"), (("relpath", "{}"),)),
    "check_ignore": ("check-ignore", ("-c", "core.quotePath=false"), ("-v", "--"), (("relpath", "{}"),)),
    "remote_url": ("config", (), ("--get", "remote.origin.url"), ()),
}


def call_shape(call):
    """許可の一覧と比べる呼び出しの形（命令, 呼び出しごとの -c, 固定の引数, 引数の形と書式）"""
    return (call.sub, tuple(call.config), tuple(call.fixed), tuple(tuple(param) for param in call.params))


class RawResult(object):
    """実行器の返り値。kind は実行の段の失敗（None は git が終わった）。out・err は文字列（_spawn は改行を変えずに UTF-8 で解き、
    不正なバイトを置き換えたもの）、data は _spawn が受けた標準出力のバイト列（ほかの実行器は None。設定の読み取りは strict_text で
    厳しく解く）"""

    __slots__ = ("code", "out", "err", "kind", "data")

    def __init__(self, code, out, err, kind=None, data=None):
        self.code = code
        self.out = out
        self.err = err
        self.kind = kind
        self.data = data


class GitResult(object):
    """run の返り値。kind が OK のときだけ out を使う。network は NETWORK_PATH のときの所の名前（.git・.git/config など。
    値の文字列は入れない）。detail は git を呼ばなかった理由の細目（METADATA_LINK のときの DETAILS の 1 つ。ほかは None）。
    data は標準出力のバイト列（_spawn が受けたもの。偽物の実行器や git を呼ばなかったときは None。パスを入力の
    綴りのまま照らすのに使う）"""

    __slots__ = ("call_id", "argv", "code", "out", "err", "kind", "network", "detail", "data")

    def __init__(self, call_id, argv, code, out, err, kind, network=(), detail=None, data=None):
        self.call_id = call_id
        self.argv = argv
        self.code = code
        self.out = out
        self.err = err
        self.kind = kind
        self.network = tuple(network)
        self.detail = detail
        self.data = data

    @property
    def ok(self):
        return self.kind == OK

    def summary(self):
        """記録と封筒に出してよい形（出力の本文と標準エラーを含めない）"""
        return {"call": self.call_id, "kind": self.kind, "code": self.code}


def build_argv(call, params=()):
    """git に渡す引数（実行ファイルの後ろ）を組み立てる。形の違う引数は ValueError"""
    params = tuple(params)
    if len(params) != len(call.params):
        raise ValueError("git の呼び出しの引数の数が違う: " + call.call_id)
    argv = list(GLOBAL_FLAGS) + list(call.config) + [call.sub]
    if call.sub in DIFF_FLAG_COMMANDS:
        argv.extend(DIFF_FLAGS)
    if call.sub in SIGNATURE_COMMANDS:
        argv.extend(SIGNATURE_FLAGS)
    if call.sub == "status":
        argv.extend(STATUS_FLAGS)
    argv.extend(call.fixed)
    for (kind, template), value in zip(call.params, params):
        check = PARAM_KINDS.get(kind)
        if check is None or not check(value):
            raise ValueError("git の呼び出しの引数の形が違う: %s（%s）" % (call.call_id, kind))
        argv.append(template.format(value))
    return argv


def git_env(environ=None, ceiling=None):
    """git に渡す最小の環境（envpolicy.child_env に固定の値を足す）。ceiling は GIT_CEILING_DIRECTORIES に渡す、確かめた根の親
    （ceiling_for の値。None なら付けない）"""
    return envpolicy.child_env(extra=dict(FIXED_ENV), environ=environ, git_ceiling=ceiling)


def _parent_of(root):
    """根の親（根が最上位・文字列でないときは None）"""
    if not isinstance(root, str) or not root:
        return None
    normal = os.path.normpath(root)
    parent = os.path.dirname(normal)
    if not parent or os.path.normcase(parent) == os.path.normcase(normal):
        return None
    return parent


def ceiling_for(root):
    """GIT_CEILING_DIRECTORIES の値: 確かめた根の親。根が最上位のとき・親の綴りに一覧の区切りの文字（os.pathsep）
    か制御文字があるとき（envpolicy.ceiling_allowed の形でないとき）は None（付けない）"""
    parent = _parent_of(root)
    return parent if parent is not None and envpolicy.ceiling_allowed(parent) else None


def ceiling_missing(root):
    """根が最上位でないのに天井を付けられないか（真なら git を呼ばない。天井が無いと、確かめた .git を git が
    無効とみなしたときに上の段の確かめていない .git へ進む）"""
    return _parent_of(root) is not None and ceiling_for(root) is None


def resolve_git(path_value):
    """PATH から git の実体を探す。相対の要素（cwd を含む）は使わない。見つからなければ None"""
    names = ("git.exe",) if os.name == "nt" else ("git",)
    for entry in (path_value or "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or not os.path.isabs(entry):
            continue
        for name in names:
            candidate = os.path.join(entry, name)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return safe_io.realpath(candidate)
    return None


def _kill(proc):
    try:
        proc.kill()
    except OSError:
        pass


def _drain(stream, parts, limit, over, proc):
    size = 0
    try:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            size += len(chunk)
            if size <= limit:
                parts.append(chunk)
            elif over is not None and not over:
                over.append(True)
                _kill(proc)
    except (OSError, ValueError):
        pass


def decode_output(data):
    """子の git の出力のバイト列を、改行を変えずに明示の UTF-8 で解く（表の呼び出しと標準エラー。不正なバイトは
    置き換える）"""
    return data.decode("utf-8", "replace")


def strict_text(raw):
    """設定の読み取り（git config --file）の標準出力を、改行を変えずに UTF-8 として厳しく解く。_spawn が受けた
    バイト列が無い・UTF-8 として不正なら None（呼び手は git を呼ばない。細目 config_unreadable）"""
    data = getattr(raw, "data", None)
    if not isinstance(data, bytes):
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _feed(stream, data):
    """標準入力にバイト列を書いて閉じる（子が先に終わって管が切れたときは書くのをやめる）"""
    try:
        stream.write(data)
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except (OSError, ValueError):
            pass


def _spawn(exe, argv, cwd, env, timeout_s=TIMEOUT_S, out_limit=OUT_LIMIT, stdin=None):
    """git を 1 回起動する（shell なし・時間と出力の上限つき）。標準入力は stdin（バイト列）を書いて閉じ、None なら何も渡さない
    （書き手は別の thread で、読み手と同時に動かす）。出力はバイト列で受け、改行を変えずに UTF-8 で解く
    （out・err は不正なバイトを置き換えた文字列、data は標準出力のバイト列。上限はバイトの数）。子が終わった後、
    読み手か書き手が READER_JOIN_S 秒の内に終わらなければ、途中までの出力を使わずに TIMEOUT"""
    try:
        # encoding・errors を渡さずにバイト列で受ける。テキストのモードは単独の CR と CRLF を LF に変え、git config --null --list の
        # 鍵の中の CR で鍵と値の切れ目がずれる（checks/ast_rules.py の check_encoding が git_ro にだけ認める形。解くのは
        # decode_output と strict_text の明示の UTF-8）
        proc = subprocess.Popen(
            [exe] + list(argv),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
        )
    except (OSError, ValueError):
        return RawResult(None, "", "", EXEC_ERROR)
    out_parts = []
    err_parts = []
    over = []
    threads = [
        threading.Thread(target=_drain, args=(proc.stdout, out_parts, out_limit, over, proc)),
        threading.Thread(target=_drain, args=(proc.stderr, err_parts, ERR_LIMIT, None, proc)),
    ]
    if stdin is not None:
        threads.append(threading.Thread(target=_feed, args=(proc.stdin, bytes(stdin))))
    for thread in threads:
        thread.daemon = True
        thread.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(proc)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    for thread in threads:
        thread.join(READER_JOIN_S)
    unfinished = any(thread.is_alive() for thread in threads)
    if unfinished:
        # 終わらない読み手は読みの中で管のロックを持つので、close はその読みが返るまで待つ（子の子が管を持ち続ける
        # 限り戻らない）。閉じずに daemon の読み手を残して、止める側の種類を返す
        return RawResult(proc.returncode, "", "", TIMEOUT, b"")
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except (OSError, ValueError):
            pass
    if timed_out:
        kind = TIMEOUT
    elif over:
        kind = OUTPUT_LIMIT
    else:
        kind = None
    # 塊の境目で多バイトの文字が分かれるので、つないでから解く
    data = b"".join(out_parts)
    return RawResult(proc.returncode, decode_output(data), decode_output(b"".join(err_parts)), kind, data)


def default_runner(argv, cwd, environ=None, ceiling=None, stdin=None):
    """Deps.git の既定の実体。ceiling は GIT_CEILING_DIRECTORIES（run が確かめた根の親を渡す）。stdin は
    標準入力に渡すバイト列（標準入力を読む呼び出しだけ）"""
    env = git_env(environ, ceiling=ceiling)
    exe = resolve_git(env.get("PATH"))
    if exe is None:
        return RawResult(None, "", "", GIT_MISSING)
    if safe_io.is_within(exe, safe_io.realpath(cwd)):
        # 対象の中の git は使わない（PATH の要素が対象を指すとき）
        return RawResult(None, "", "", UNSAFE_GIT_PATH)
    return _spawn(exe, argv, cwd, env, stdin=stdin)


def _environ_of(deps):
    return getattr(deps, "env", None) if deps is not None else None


def _meta_runner(argv, cwd, ceiling, deps, avoid=()):
    """git の版の読み取りと対象の設定の読み取りに使う本物の git。Deps.git の偽物には代えない（実行ファイルは
    Deps.env の PATH から探す）。cwd は作業用の空のフォルダ、avoid は実行ファイルがその中にあってはならない場所（対象の作業ツリーの
    根・git のフォルダ・共有のフォルダ）"""
    env = git_env(_environ_of(deps), ceiling=ceiling)
    exe = resolve_git(env.get("PATH"))
    if exe is None:
        return RawResult(None, "", "", GIT_MISSING)
    for place in avoid:
        if place and safe_io.is_within(exe, safe_io.realpath(place)):
            return RawResult(None, "", "", UNSAFE_GIT_PATH)
    return _spawn(exe, argv, cwd, env)


def _normalize(raw):
    if isinstance(raw, RawResult):
        return raw
    if isinstance(raw, tuple) and len(raw) in (3, 4):
        return RawResult(*raw)
    raise TypeError("git の実行器の返り値の形が違う")


def classify(call, raw):
    """終了コードと標準エラーから結果の種類を決める（文言は LC_ALL=C の英語）"""
    if raw.kind:
        return raw.kind
    if raw.code in call.ok_codes:
        return OK
    err = raw.err or ""
    if "detected dubious ownership" in err:
        return UNSAFE_REPOSITORY
    if "not a git repository" in err:
        return NOT_REPOSITORY
    return FAILED


# ---- git を呼ぶ前の .git の確かめ（lstat と小さなファイルの読み取り。リンクをたどらない）----
# - 探索と .git の受け入れは core/gitshape.discover（core/paths.py の find_repo_root と同じ関数）: cwd から上へ、各段で先にその段の
#   フォルダ自身が bare の形（HEAD が種類・中身によらずあり、objects と refs か commondir がある）なら git を呼ばない
#   （BARE_REPOSITORY）。最初に見つかった .git は厳しい形（HEAD・共有のフォルダの objects と refs。gitfile と commondir はバイト列で
#   git と同じに切り出した正規の形の値）でだけ受け入れ、合わなければ上へ続けずに git を呼ばない（METADATA_LINK。細目は
#   not_accepted・noncanonical）
# - 確かめた git のフォルダと共有のフォルダの全体を lstat でたどり、深さによらずリンクがあれば git を呼ばない（ネットワークの
#   綴りなら NETWORK_PATH、ほかは METADATA_LINK）。一覧に失敗した・件数の上限を超えたときも METADATA_LINK。
#   UTF-8 で表せない名前のリンクとフォルダ（細目 name_unrepresentable。所の名前に生の名前を入れない）と、フォルダと
#   ふつうのファイルのほかの種類（細目 special_file。FIFO・ソケット・装置。git が開いて待つ）も、git を呼ばない。git の
#   フォルダの直下の fsmonitor--daemon.ipc が Unix のソケットのときだけ通す（git の内蔵 fsmonitor の常駐が置く。固定のフラグの
#   core.fsmonitor=false で git は触れず、ソケットは open しても待たない）
# - objects/info/alternates（git のフォルダと共有のフォルダ）は、バイト列のまま LF だけで分け、空の行と # で始まる行のほかに
#   1 行でもあれば git を呼ばない（たどらない）
# - 対象の設定（共有のフォルダの config・git のフォルダの config.worktree）は git 自身に解かせる: 作業用の空の
#   フォルダ（ホーム側の基点の shared/git-empty の下に毎回新しく作り、使い終えたら消す）を cwd、その親を GIT_CEILING_DIRECTORIES
#   にして `git config --file <確かめたパス> --no-includes --null --list` を呼び、git が解いた鍵と値で判定する（自前の解き方で
#   判定しない）。値がネットワークの綴りなら NETWORK_PATH、include.path・includeif.*.path の鍵が 1 つでもあれば、たどらずに
#   git を呼ばない（~ の include も同じ）。大きすぎるファイルは呼ばずに METADATA_LINK
# - 対象の設定に core.excludesFile・core.attributesFile があれば git を呼ばない（path_setting。パスとして開かれ、その先の
#   リンクを git がたどり得る）。core.worktree は、確かめた根と同じ所を指すとき（submodule の .git/modules/<名前>/config の形）
#   だけ受け、違えば git を呼ばない（worktree。比べはファイルシステムに触れずに gitshape.worktree_matches で行い、綴りの完全一致
#   〔大文字小文字も揃えない〕）
# - 設定の読み取りの出力は UTF-8 として厳しく解き（不正なら config_unreadable）、鍵は「節の名前＋任意の小節＋変数の
#   名前」の形（config_key_ok。小節に制御文字を含まない）に限る（合わない鍵が 1 つでもあれば config_key。値のネットワークの綴りは
#   先に見る）
# - 部分 clone の鍵（extensions.partialClone・remote.<名前>.promisor・remote.<名前>.partialCloneFilter）があれば、
#   版によらず git を呼ばない（partial_clone。GIT_NO_LAZY_FETCH を持たない git の遅延取得の子の fetch が、確かめていない所から
#   宛先を決めて stat する）。url.<base>.insteadOf・pushInsteadOf は鍵の小節の base もネットワークの綴りを確かめる。共有のフォルダの
#   remotes・branches（git が remote の URL を読む古い形）に項目があれば git を呼ばない（remote_files）
# - extensions.refStorage が files でなければ git を呼ばない（refstorage。reftable の tables.list の行から git が作る
#   パスを開かせない。multi-pack-index は GLOBAL_FLAGS の core.multiPackIndex=false で使わせない）
# - 確かめた根に天井（GIT_CEILING_DIRECTORIES）を付けられないときは、根が最上位でない限り git を呼ばない（ceiling）。
#   Windows でない OS の受け入れの判定の検索と読み取りの権限は core/gitshape.accept_git_dir
# - git の版は固定の `git --version`（同じ作業用のフォルダ）で読み、2.38 より前か読めなければ git を呼ばない
#   （同じ処理の中では実行ファイルごとに結果を使い回す）
# - git のフォルダの索引（index）の頭と拡張の並びだけを厳しく読み（index_extensions。v2〜v4。
#   項目は長さだけを数えて飛ばし、拡張の並びが末尾のハッシュの前でちょうど終わること。EOIE があれば並びの最後で、その offset が
#   項目の終わりで頭の並びのハッシュが合うこと。ハッシュの長さは、対象の core.repositoryformatversion が 1 のときの
#   extensions.objectFormat による）、sparse の形（sdir の拡張）か分割の形（link の拡張）なら git を呼ばない（細目 sparse_index・
#   split_index。git の ls-files -s は索引を読む段で、sparse の形を展開して tree のオブジェクトを .git/objects に書き〔既にあれば
#   mtime を更新〕、分割の形の sharedindex の mtime を更新する。どちらも設定の鍵では止まらない）。形が合わない・許可の一覧
#   （INDEX_EXT_ALLOWED）に無い印がある・objectFormat を使えないなら git を呼ばない（細目 index_unreadable）。
#   大きさの上限は INDEX_MAX_BYTES。読み方は git を呼ぶかの判定にだけ使い、索引の中身の解釈は今までどおり git に任せる。
#   この確かめは対象のリポジトリを読む呼び出し（run の既定）にかけ、利用者の保存先のリポジトリの除外の確認（exclusion_detail。
#   run の storage）には、git のフォルダと共有のフォルダがその作業ツリーの根の中にあるとき（ふつうの .git）はかけない（利用者自身の
#   リポジトリで、対象に書かない約束の外。止めすぎを避ける）。保存先は paths.resolve_data_root と _fixed_repo_still_valid が、
#   作業ツリーの根が対象と重なるリポジトリを先に外すが、git worktree や gitfile で git のフォルダか共有のフォルダが根の外にある形は
#   対象の中を指し得るので、その形にはかける
# - 設定と版の読み取りは、Deps.git の偽物ではなく本物の git（_meta_runner。Deps.env の PATH から探す）を使う

META_MAX_BYTES = 1024 * 1024
WALK_MAX_ENTRIES = 100000
# 索引を読む大きさの上限（ls-files -s の出力の上限 OUT_LIMIT と同じ 32 MiB。超える索引は git を
# 呼ばずに limit で止める。v2・v3 の項目は出力の 1 件より大きい〔SHA-1 で 12〜21 バイト・SHA-256 で 0〜9 バイト〕ので、32 MiB を
# 少し超える索引でも出力は上限に収まり得て、その幅は止めすぎになる。v4 は名前を詰めるので、上限より小さい索引でも出力が上限を
# 超えて検査不能になり得る）と、対象の extensions.objectFormat ごとのハッシュの長さ（使うのは版が 1 のときだけ。鍵が無ければ sha1）
INDEX_MAX_BYTES = OUT_LIMIT
INDEX_HASH_SIZES = {"sha1": 20, "sha256": 32}
OBJECT_FORMAT_KEY = "extensions.objectformat"
# objectFormat を使う条件の鍵（git と同じく、同じ config の最後の値がちょうど 1 のときだけ使う）と、使えないときの
# 印（INDEX_HASH_SIZES に無い値。_check_index が index_unreadable にする）
FORMAT_VERSION_KEY = "core.repositoryformatversion"
OBJECT_FORMAT_UNUSABLE = ""
# 索引の拡張の印（sdir: sparse の形・link: 分割の形）
INDEX_EXT_SPARSE = b"sdir"
INDEX_EXT_SPLIT = b"link"
# 拡張の印の許可の一覧（git が記憶の中だけで扱う TREE・REUC・UNTR・FSMN と、読み方の索引の EOIE・IEOT）。sdir・link は
# 上の細目で止め、ほかの印はすべて index_unreadable（git の版が上がって書き込みを伴う新しい印が増えても止める側に倒れる）
INDEX_EXT_EOIE = b"EOIE"
INDEX_EXT_ALLOWED = frozenset((b"TREE", b"REUC", b"UNTR", b"FSMN", INDEX_EXT_EOIE, b"IEOT"))
# git の read_eoie_extension が読む EOIE の本体の長さ（offset の 4 バイト＋SHA-1 の長さ。2.41 では対象のハッシュによらず固定。git が
# 書く本体は 4＋対象のハッシュの長さ）と、ハッシュの長さごとの EOIE のハッシュ（頭の並びのハッシュは対象のハッシュで作る。
# usedforsecurity=False で作る）
INDEX_EOIE_READ_SIZE = 4 + 20
INDEX_EOIE_HASHES = {20: hashlib.sha1, 32: hashlib.sha256}
_INDEX_SIGNATURE = b"DIRC"
_INDEX_VERSIONS = (2, 3, 4)
# 項目の頭（ctime・mtime の 8 バイトずつと、dev・ino・mode・uid・gid・size の 4 バイトずつ）の長さと、flags の名前の長さの部分と
# CE_EXTENDED の印
_INDEX_ENTRY_HEAD = 40
_INDEX_NAME_MASK = 0x0FFF
_INDEX_EXTENDED = 0x4000
MIN_GIT_VERSION = (2, 38)
_VERSION_LINE = re.compile(r"git version (\d+)\.(\d+)(?:\.(\d+))?(?:[.\s(].*)?\s*")
# 実行ファイル（normcase）ごとの版の確かめの結果（(種類か None, 細目か None)）。同じ処理の中で使い回す
_VERSION_CACHE = {}

# git を呼ばなかった理由の細目（GitResult.detail。表示の文で分ける。理由コードは METADATA_LINK のまま）
DETAIL_LINK = "link"
DETAIL_UNREADABLE = "unreadable"
DETAIL_LIMIT = "limit"
DETAIL_INCLUDE = "include"
DETAIL_ALTERNATES = "alternates"
DETAIL_NONCANONICAL = gitshape.NONCANONICAL
DETAIL_NOT_ACCEPTED = gitshape.NOT_ACCEPTED
DETAIL_GIT_VERSION = "git_version"
DETAIL_CONFIG = "config_unreadable"
DETAIL_SCRATCH = "scratch"
DETAIL_WORKTREE = "worktree"
DETAIL_PATH_SETTING = "path_setting"
DETAIL_CONFIG_KEY = "config_key"
DETAIL_PARTIAL_CLONE = "partial_clone"
DETAIL_REMOTE_FILES = "remote_files"
DETAIL_REFSTORAGE = "refstorage"
DETAIL_CEILING = "ceiling"
# git のフォルダの中の、UTF-8 で表せない名前のリンクとフォルダと、フォルダとふつうのファイルのほかの種類
# （FIFO・ソケット・装置）
DETAIL_NAME_UNREPRESENTABLE = "name_unrepresentable"
DETAIL_SPECIAL_FILE = "special_file"
# special_file にしない、git のフォルダの直下の git の内蔵 fsmonitor の常駐の Unix のソケットの名前
FSMONITOR_SOCKET_NAME = "fsmonitor--daemon.ipc"
# 索引が sparse の形・分割の形・形が読めない
DETAIL_SPARSE_INDEX = "sparse_index"
DETAIL_SPLIT_INDEX = "split_index"
DETAIL_INDEX_UNREADABLE = "index_unreadable"
DETAILS = (DETAIL_LINK, DETAIL_UNREADABLE, DETAIL_LIMIT, DETAIL_INCLUDE, DETAIL_ALTERNATES, DETAIL_NONCANONICAL,
           DETAIL_NOT_ACCEPTED, DETAIL_GIT_VERSION, DETAIL_CONFIG, DETAIL_SCRATCH, DETAIL_WORKTREE, DETAIL_PATH_SETTING,
           DETAIL_CONFIG_KEY, DETAIL_PARTIAL_CLONE, DETAIL_REMOTE_FILES, DETAIL_REFSTORAGE, DETAIL_CEILING,
           DETAIL_NAME_UNREPRESENTABLE, DETAIL_SPECIAL_FILE, DETAIL_SPARSE_INDEX, DETAIL_SPLIT_INDEX, DETAIL_INDEX_UNREADABLE)
# 対象の設定にあれば git を呼ばない鍵（git の読み取りの命令がパスとして開き、その先のリンクを git がたどり得る。
# 小文字。利用者のグローバルの設定の値は扱わない）
PATH_SETTING_KEYS = frozenset(("core.excludesfile", "core.attributesfile"))
WORKTREE_KEY = "core.worktree"
# 部分 clone の鍵（小文字。remote の鍵は remote.<名前>.<変数> の変数の名前で見る）
PARTIAL_CLONE_KEYS = frozenset(("extensions.partialclone",))
PARTIAL_CLONE_REMOTE_VARIABLES = (".promisor", ".partialclonefilter")
# URL の書き換えの鍵 url.<base>.insteadOf・url.<base>.pushInsteadOf（git は remote の URL の接頭辞を base に
# 書き換える。鍵の小節の base もネットワークの綴りを確かめる）
REWRITE_SECTION = "url."
REWRITE_VARIABLES = (".insteadof", ".pushinsteadof")
# 共有のフォルダの中で、git が remote の URL を読む古い形のフォルダ（項目があれば git を呼ばない）
REMOTE_FILE_FOLDERS = ("remotes", "branches")
# ref の保存の形の鍵と、git を呼んでよい値（files だけ。git と同じく大文字小文字を区別して比べる）
REFSTORAGE_KEY = "extensions.refstorage"
REFSTORAGE_FILES = "files"


class Metadata(object):
    """inspect_metadata の結果。network はネットワークや装置の場所を指す値かリンクがあった所の名前（.git・.git/config など）、
    unverified は確かめられなかった所の名前、reasons はその細目（unverified と同じ順。どちらも値は入れない）。failure は git の版や
    設定を読む git を動かせなかった種類（GIT_MISSING など）。bare は bare の形の段で止めたか、git_dir・common_dir・work_tree は
    確かめた git のフォルダ・共有のフォルダ・作業ツリーの根（見つからない・止めたときは None）。object_format は共有のフォルダの
    設定の extensions.objectFormat の値（最後のもの。無ければ None。同じ設定の core.repositoryformatversion の最後の値がちょうど 1
    でないか、objectFormat の値が無ければ OBJECT_FORMAT_UNUSABLE。索引のハッシュの長さに使う）"""

    __slots__ = ("network", "unverified", "reasons", "failure", "bare", "git_dir", "common_dir", "work_tree", "object_format")

    def __init__(self):
        self.network = []
        self.unverified = []
        self.reasons = []
        self.failure = None
        self.bare = False
        self.git_dir = None
        self.common_dir = None
        self.work_tree = None
        self.object_format = None

    def note(self, label, detail):
        self.unverified.append(label)
        self.reasons.append(detail)

    @property
    def detail(self):
        return self.reasons[0] if self.reasons else None

    @property
    def stopped(self):
        return bool(self.network or self.unverified or self.failure)


def _meta_lstat(path):
    """(stat か None, 失敗したか)"""
    try:
        return safe_io.lstat_or_none(path), False
    except (OSError, ValueError):
        return None, True


def _meta_is_link(st):
    return gitshape.is_link(st)


def _meta_readlink(path):
    try:
        return os.readlink(path)
    except (OSError, ValueError, NotImplementedError):
        return None


def _note_link(meta, path, label):
    """リンク: 文字列がネットワークや装置の場所なら network、ほかは unverified（git がたどる先を確かめない）。相対の文字列は
    リンクのあるフォルダと結んで字句どおりに解いた経路でも見る（netspell の base。Windows でない OS の /net）"""
    if netspell.link_target_network(_meta_readlink(path), base=os.path.dirname(path)):
        meta.network.append(label)
    else:
        meta.note(label, DETAIL_LINK)


def _same(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _vet(meta, base, parts, label):
    """すでに確かめたフォルダ base から parts を 1 つずつ lstat で確かめる（元の綴りのまま）。通れば (パス, stat)、無い・リンク・
    途中がフォルダでないなら (None, None)。最初のリンクで止め、文字列を確かめる（_note_link）"""
    current = base
    st, failed = _meta_lstat(base) if not parts else (None, False)
    if failed:
        meta.note(label, DETAIL_UNREADABLE)
        return None, None
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        st, failed = _meta_lstat(current)
        if failed:
            meta.note(label, DETAIL_UNREADABLE)
            return None, None
        if st is None:
            return None, None
        if _meta_is_link(st):
            _note_link(meta, current, label)
            return None, None
        if index < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return None, None
    if st is not None and _meta_is_link(st):
        _note_link(meta, current, label)
        return None, None
    return (current, st) if st is not None else (None, None)


def _representable(text):
    """UTF-8 で表せる文字列か（Windows でない OS の不正なバイトを表すサロゲート・Windows の対にならないサロゲートを含まない）"""
    try:
        text.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _fsmonitor_socket(folder, name, st, git_dir):
    """git のフォルダ（git_dir）の直下の fsmonitor--daemon.ipc が Unix のソケットか（git の内蔵 fsmonitor の
    常駐が置く。固定のフラグの core.fsmonitor=false で git は触れず、ソケットは open しても待たずに失敗する）。名前は綴りのまま比べ、
    ほかの所・ほかの名前のソケットと、その名前の FIFO・装置は当てない"""
    return git_dir is not None and name == FSMONITOR_SOCKET_NAME and stat.S_ISSOCK(st.st_mode) and _same(folder, git_dir)


def _walk_links(meta, folder, label, git_dir=None):
    """git のフォルダの全体を lstat でたどる（リンクの先に降りない）。深さによらずリンクがあれば文字列を確かめて記録する
    （_note_link。ネットワークなら network、ほかは unverified）。一覧の失敗と件数の上限は unverified。
    UTF-8 で表せない名前のリンクとフォルダは、所の名前に生の名前を入れずに（それを持つフォルダの所の名前で）
    unverified にする（細目 name_unrepresentable。リンクの文字列を確かめず、フォルダの中へ降りない。記録と表示に載せられない名前を
    network の所の名前に入れない。表せない名前のふつうのファイルは所の名前を作らないので通し、tree_guard の git のフォルダの記録が
    name_unrepresentable で止める）。
    フォルダとふつうのファイルのほかの種類（FIFO・ソケット・装置）は、git が開いて待つ（index・info/exclude・
    packed-refs など）ので、リンクと同じく git を呼ばない（細目 special_file）。git のフォルダ（git_dir）の直下の
    fsmonitor--daemon.ipc の Unix のソケットだけは通す（_fsmonitor_socket）"""
    pending = [(folder, label)]
    count = 0
    while pending:
        current, current_label = pending.pop()
        try:
            names = sorted(os.listdir(current))
        except OSError:
            meta.note(current_label, DETAIL_UNREADABLE)
            return
        for name in names:
            count += 1
            if count > WALK_MAX_ENTRIES:
                meta.note(label, DETAIL_LIMIT)
                return
            path = os.path.join(current, name)
            child_label = current_label + "/" + name
            st, failed = _meta_lstat(path)
            if failed:
                meta.note(child_label, DETAIL_UNREADABLE)
                return
            if st is None:
                continue
            link = _meta_is_link(st)
            if (link or stat.S_ISDIR(st.st_mode)) and not _representable(name):
                meta.note(current_label, DETAIL_NAME_UNREPRESENTABLE)
            elif link:
                _note_link(meta, path, child_label)
            elif stat.S_ISDIR(st.st_mode):
                pending.append((path, child_label))
            elif not stat.S_ISREG(st.st_mode) and not _fsmonitor_socket(current, name, st, git_dir):
                meta.note(child_label, DETAIL_SPECIAL_FILE)


def _quoted_head(text):
    """「"」で始まる行の、閉じた引用までを C 形式の引用として解いた値（閉じていなければ None。分類の補いにだけ使う）"""
    index = 1
    while index < len(text):
        if text[index] == "\\":
            index += 2
            continue
        if text[index] == '"':
            return _unquote(text[: index + 1])
        index += 1
    return None


def _network_text(text, bases=()):
    """値（設定の値・alternates の行）がネットワークや装置の場所の綴りか。strip した形と、「"」で始まる値の閉じた引用までも見る。
    bases は相対の値を結ぶフォルダの候補（netspell.path_network の base。どれかで当たれば当たり。止める側に倒す）"""
    candidates = [text, text.strip()]
    if text.startswith('"'):
        head = _quoted_head(text)
        if head is not None:
            candidates.append(head)
    for base in (None,) + tuple(bases):
        if any(netspell.path_network(candidate, base=base) for candidate in candidates):
            return True
    return False


def _check_alternates(meta, folder, label):
    """folder の objects/info/alternates を、バイト列のまま LF だけで分ける。空の行と # で始まる行のほかに 1 行でも
    あれば git を呼ばない（たどらない。ネットワークの綴りに見える行は NETWORK_PATH、ほかは METADATA_LINK の alternates）"""
    alt_label = label + "/objects/info/alternates"
    path, st = _vet(meta, folder, ["objects", "info", "alternates"], alt_label)
    if path is None:
        return
    if not stat.S_ISREG(st.st_mode) or st.st_size > META_MAX_BYTES:
        meta.note(alt_label, DETAIL_ALTERNATES)
        return
    try:
        data = safe_io.read_bytes(path, max_bytes=META_MAX_BYTES)
    except safe_io.SafeIOError as exc:
        if exc.kind != "missing":
            meta.note(alt_label, DETAIL_UNREADABLE)
        return
    for line in data.split(b"\n"):
        if not line or line.startswith(b"#"):
            continue
        # 相対の行は objects のフォルダと結ぶ（git の link_alt_odb_entries と同じ基点）
        if _network_text(line.decode("utf-8", "replace"), (os.path.join(folder, "objects"),)):
            meta.network.append(alt_label)
        else:
            meta.note(alt_label, DETAIL_ALTERNATES)
        return


# `git config --list` の鍵の形。節の名前（英数字と - と .。git は小文字にして出す）＋任意の小節（. の後。制御文字を
# 含まない）＋変数の名前（英数字と -）。小節は . を含み得るので、変数の名前は最後の . の後、節の名前は鍵の頭（小節が無いときは
# 最後の . の前の全体、あるときは最初の . の前）で確かめる（正規表現の後戻りを作らない）
_KEY_SECTION = re.compile(r"[A-Za-z0-9.-]+")
_KEY_VARIABLE = re.compile(r"[A-Za-z0-9-]+")
# 鍵と remote の URL に置かない文字の種類（制御文字〔CR・LF・TAB・ESC・NUL・DEL・U+0085 など〕と、行と段落の区切り）。表示の上で
# 見えずに文字の並びや区切りを変える文字は、core/hiddenchars の隠し文字の表（report/mask と共有する 1 つの表。方向の
# 制御・幅の無い文字・タグ文字・Unicode の Cf のすべてを含む）で決める。tree_guard の表示の
# 置き換え（_shown）もこの関数で決める
_CONTROL_CATEGORIES = frozenset(("Cc", "Zl", "Zp"))


def has_control_characters(text):
    """文字列に制御文字（Unicode の Cc。CR・LF・TAB・ESC・NUL・DEL・U+0085 など）か、行と段落の区切り（Zl・Zp。U+2028・
    U+2029）か、隠し文字の表（core/hiddenchars）の文字があるか（文字列でなければ偽）"""
    return isinstance(text, str) and any(
        unicodedata.category(ch) in _CONTROL_CATEGORIES or hiddenchars.is_hidden(ch) for ch in text
    )


def config_key_ok(key):
    """`git config --list` の鍵が「節の名前＋任意の小節＋変数の名前」の形か"""
    if not isinstance(key, str) or has_control_characters(key):
        return False
    head, dot, variable = key.rpartition(".")
    if not dot or not _KEY_VARIABLE.fullmatch(variable):
        return False
    if _KEY_SECTION.fullmatch(head):
        return True
    section, dot, _subsection = head.partition(".")
    return bool(dot) and bool(_KEY_SECTION.fullmatch(section))


def config_records(out):
    """`git config --null --list` の出力を (鍵, 値か None) の並びにする（各項目は NUL で終わり、鍵と値は最初の改行で分かれる。
    値の無い鍵は改行を持たない。git の鍵は改行と NUL を含まないので、この切れ目は git と同じ。鍵の形は見ない）。区切りの形が
    違えば None"""
    if not out:
        return []
    if not out.endswith("\0"):
        return None
    entries = []
    for record in out[:-1].split("\0"):
        key, sep, value = record.partition("\n")
        if not key:
            return None
        entries.append((key, value if sep else None))
    return entries


def parse_config_list(out):
    """`git config --null --list` の出力を (鍵, 値か None) の並びにする（config_records）。区切りの形が違うか、鍵の形
    （config_key_ok）が 1 つでも違えば None（呼び手は git を呼ばない）"""
    entries = config_records(out)
    if entries is None or not all(config_key_ok(key) for key, _value in entries):
        return None
    return entries


def _include_key(key):
    lowered = key.lower()
    return lowered.endswith(".path") and lowered.startswith(("include.", "includeif."))


def _partial_clone_key(key):
    """部分 clone の鍵か"""
    lowered = key.lower()
    return lowered in PARTIAL_CLONE_KEYS or (lowered.startswith("remote.") and lowered.endswith(PARTIAL_CLONE_REMOTE_VARIABLES))


def _rewrite_bases(entries):
    """url.<base>.insteadOf・url.<base>.pushInsteadOf の base（鍵の小節）の並び。節と変数の名前は、切り出した
    部分だけを小文字にして比べる（小文字にすると長さが変わる文字で、切り出す位置をずらさない）"""
    bases = []
    for key, _value in entries:
        if key[:len(REWRITE_SECTION)].lower() != REWRITE_SECTION:
            continue
        for variable in REWRITE_VARIABLES:
            if len(key) >= len(REWRITE_SECTION) + len(variable) and key[len(key) - len(variable):].lower() == variable:
                bases.append(key[len(REWRITE_SECTION):len(key) - len(variable)])
                break
    return bases


class MetaGit(object):
    """設定と版の読み取りに使う git の段取り（作業用の空のフォルダ・版の確かめ・`git config --file`）。run と inspect_metadata が
    1 回の呼び出しの間だけ持ち、close で作業用のフォルダを消す。avoid は実行ファイルと作業用のフォルダがその中にあってはならない
    場所（確かめた作業ツリーの根・git のフォルダ・共有のフォルダ）"""

    def __init__(self, deps):
        self.deps = deps
        self.avoid = ()
        self.scratch = None
        self.roots = None

    def _ensure_scratch(self):
        """作業用の空のフォルダを新しく作る（できなければ False）"""
        if self.scratch is not None:
            return True
        home = getattr(self.deps, "home_base", None)
        if not isinstance(home, str) or not home:
            return False
        try:
            home_real = safe_io.realpath(home)
            places = [safe_io.realpath(place) for place in self.avoid if place]
            if any(safe_io.is_within(home_real, place) for place in places):
                # 対象の中・対象の .git の中には作らない
                return False
            roots = paths.roots(self.deps)
            real = safe_io.ensure_dir(os.path.join(paths.git_empty_root(self.deps), secrets.token_hex(8)), roots)
        except (safe_io.SafeIOError, OSError, ValueError, TypeError):
            return False
        if any(safe_io.is_within(real, place) for place in places) or safe_io.listdir(real):
            safe_io.remove_empty_dir(real, roots)
            return False
        self.scratch, self.roots = real, roots
        return True

    def _run(self, argv):
        return _normalize(_meta_runner(list(GLOBAL_FLAGS) + list(argv), self.scratch, ceiling_for(self.scratch), self.deps,
                                       self.avoid))

    def version(self):
        """(種類か None, 細目か None)。どちらも None なら 2.38 以降と読めた。実行ファイルが無い・動かせないときは種類
        （GIT_MISSING など）、2.38 より前・読めない・作業用のフォルダを作れないときは細目"""
        exe = resolve_git(git_env(_environ_of(self.deps)).get("PATH"))
        if exe is None:
            return GIT_MISSING, None
        key = os.path.normcase(exe)
        if key in _VERSION_CACHE:
            return _VERSION_CACHE[key]
        if not self._ensure_scratch():
            return None, DETAIL_SCRATCH
        raw = self._run(["--version"])
        if raw.kind:
            return raw.kind, None
        result = (None, None) if raw.code == 0 and version_ok(raw.out) else (None, DETAIL_GIT_VERSION)
        _VERSION_CACHE[key] = result
        return result

    def list_config(self, path):
        """(並びか None, 種類か None, 細目か None)。path は確かめた設定のファイル。出力は UTF-8 として厳しく解く（不正なら
        config_unreadable）。鍵の形が違う（parse_config_list が None で、区切りの形は合う）ときは、値の
        ネットワークの綴りを呼び手が先に見られるよう、並びと細目 config_key の両方を返す"""
        kind, detail = self.version()
        if kind or detail:
            return None, kind, detail
        if not self._ensure_scratch():
            return None, None, DETAIL_SCRATCH
        raw = self._run(["config", "--file", path, "--no-includes", "--null", "--list"])
        if raw.kind == OUTPUT_LIMIT:
            return None, None, DETAIL_LIMIT
        if raw.kind:
            return None, raw.kind, None
        if raw.code != 0:
            return None, None, DETAIL_CONFIG
        text = strict_text(raw)
        if text is None:
            return None, None, DETAIL_CONFIG
        entries = parse_config_list(text)
        if entries is None:
            records = config_records(text)
            if records is None:
                return None, None, DETAIL_CONFIG
            return records, None, DETAIL_CONFIG_KEY
        return entries, None, None

    def close(self):
        if self.scratch is not None:
            try:
                safe_io.remove_empty_dir(self.scratch, self.roots)
            except (safe_io.SafeIOError, OSError, ValueError):
                pass
            self.scratch = None


def version_ok(out):
    """`git --version` の出力が 2.38 以降と読めるか（読めなければ False）"""
    lines = [line for line in (out or "").split("\n") if line.strip()]
    if len(lines) != 1:
        return False
    match = _VERSION_LINE.fullmatch(lines[0])
    if match is None:
        return False
    return (int(match.group(1)), int(match.group(2))) >= MIN_GIT_VERSION


def _check_config(meta, meta_git, folder, folder_label, name, bases=(), found=None):
    """確かめた設定のファイルを git に解かせ、値と URL の書き換えの base の
    ネットワークの綴り（NETWORK_PATH）・鍵の形（config_key）・include の鍵（include）・core.excludesFile と core.attributesFile の鍵
    （path_setting）・部分 clone の鍵（partial_clone）・files でない extensions.refStorage（refstorage）・確かめた根と違う所を指す
    core.worktree（worktree）を確かめる。bases は相対の値を結ぶフォルダの候補（作業ツリーの根・git のフォルダなど。Windows で
    ない OS の /net の判定に使う）、found は受け入れた .git（core.worktree を根と比べる）"""
    label = folder_label + "/" + name
    path, st = _vet(meta, folder, [name], label)
    if path is None:
        return
    if not stat.S_ISREG(st.st_mode):
        meta.note(label, DETAIL_CONFIG)
        return
    if st.st_size > META_MAX_BYTES:
        meta.note(label, DETAIL_LIMIT)
        return
    entries, kind, detail = meta_git.list_config(path)
    if kind:
        meta.failure = kind
        return
    if entries is None:
        meta.note(label, detail or DETAIL_CONFIG)
        return
    if name == "config":
        # 索引のハッシュの長さを決める extensions.objectFormat（git と同じく最後の値）。git と同じく、
        # 同じ config の core.repositoryformatversion の最後の値がちょうど 1 のときだけ使う（版の鍵が無いと git は objectFormat を
        # 捨てて SHA-1 で読み、版が 0 なら止まる。setup.c の read_repository_format）。objectFormat があるのに版が 1 でないか、値が
        # 無ければ、索引を確かめない（OBJECT_FORMAT_UNUSABLE。_check_index が index_unreadable にする）
        formats = [value for key, value in entries if key.lower() == OBJECT_FORMAT_KEY]
        if formats:
            versions = [value for key, value in entries if key.lower() == FORMAT_VERSION_KEY]
            usable = bool(versions) and versions[-1] == "1" and formats[-1] is not None
            meta.object_format = formats[-1] if usable else OBJECT_FORMAT_UNUSABLE
    # 値と、URL の書き換えの base（鍵の小節）のネットワークの綴り。鍵の形が違っても先に見る（git の鍵は改行を含まないので、
    # バイト列で受けた出力の鍵と値の切れ目は git と同じ）
    if any(value is not None and _network_text(value, bases) for _key, value in entries) or \
            any(_network_text(base, bases) for base in _rewrite_bases(entries)):
        meta.network.append(label)
        return
    if detail:
        meta.note(label, detail)
        return
    if any(_include_key(key) for key, _value in entries):
        meta.note(label, DETAIL_INCLUDE)
        return
    if any(key.lower() in PATH_SETTING_KEYS for key, _value in entries):
        meta.note(label, DETAIL_PATH_SETTING)
        return
    if any(_partial_clone_key(key) for key, _value in entries):
        meta.note(label, DETAIL_PARTIAL_CLONE)
        return
    # 鍵が何度あっても（git は最後の値を使う）、どれもが files のときだけ受ける。値の無い鍵も受けない
    if any(key.lower() == REFSTORAGE_KEY and value != REFSTORAGE_FILES for key, value in entries):
        meta.note(label, DETAIL_REFSTORAGE)
        return
    # 鍵が何度あっても（git は最後の値を使う）、どれもが確かめた根と同じ所を指すときだけ受ける。値の無い鍵も受けない
    if any(key.lower() == WORKTREE_KEY and not gitshape.worktree_matches(value, found) for key, value in entries):
        meta.note(label, DETAIL_WORKTREE)


def _index_varint(data, offset, end):
    """git の decode_varint（索引 v4 の名前の前の削る長さ）。(値, 次の位置)。範囲の外・桁あふれは (None, None)"""
    if offset >= end:
        return None, None
    byte = data[offset]
    offset += 1
    value = byte & 0x7F
    while byte & 0x80:
        if offset >= end or value > (1 << 56):
            return None, None
        value += 1
        byte = data[offset]
        offset += 1
        value = (value << 7) + (byte & 0x7F)
    return value, offset


def index_extensions(data, hash_size):
    """索引のバイト列の拡張の印の並び（形が合わなければ None）。頭（DIRC・版 2〜4・項目の数）を確かめ、項目は
    長さだけを数えて飛ばす（read-cache.c の create_from_disk と同じ数え方。名前は組み立てない）。v2・v3 は名前の長さ（flags の
    下の 12 ビット。0xFFF なら NUL まで）から 8 バイトの境までの長さで、名前の後ろの詰め物は NUL だけ。v4 は削る長さ（varint）と
    残りの名前（NUL で終わる）で、前の項目の名前の長さから全体の長さを数える。拡張の並びは末尾のハッシュ（hash_size バイト）の前で
    ちょうど終わること。EOIE は _index_eoie_ok で確かめる。git より厳しい所（v2 の拡張の flags・詰め物の NUL・
    名前の長さの食い違い・余りのバイト・EOIE の位置）も None にする。印の許可の一覧は呼び手（_check_index）が見る"""
    end = len(data) - hash_size
    if end < 12 or data[:4] != _INDEX_SIGNATURE:
        return None
    version, count = struct.unpack(">II", data[4:12])
    if version not in _INDEX_VERSIONS:
        return None
    offset = 12
    previous = None
    for _index in range(count):
        flags_at = offset + _INDEX_ENTRY_HEAD + hash_size
        if flags_at + 2 > end:
            return None
        flags = (data[flags_at] << 8) | data[flags_at + 1]
        name_at = flags_at + 2
        if flags & _INDEX_EXTENDED:
            if version < 3:
                return None
            name_at += 2
        length = flags & _INDEX_NAME_MASK
        if version == 4:
            strip, name_at = _index_varint(data, name_at, end)
            if strip is None:
                return None
            copied = 0
            if previous is not None:
                if previous < strip:
                    return None
                copied = previous - strip
            nul = data.find(b"\0", name_at, end)
            if nul < 0:
                return None
            suffix = nul - name_at
            if length == _INDEX_NAME_MASK:
                length = suffix + copied
                if length < _INDEX_NAME_MASK:
                    return None
            elif suffix != length - copied:
                return None
            previous = length
            offset = nul + 1
            continue
        if length == _INDEX_NAME_MASK:
            nul = data.find(b"\0", name_at, end)
            if nul < 0:
                return None
            length = nul - name_at
            if length < _INDEX_NAME_MASK:
                return None
        stop = offset + ((name_at - offset + length + 8) & ~7)
        if stop > end or b"\0" in data[name_at:name_at + length] or any(data[name_at + length:stop]):
            return None
        offset = stop
    entries_end = offset
    heads = []
    while offset < end:
        if offset + 8 > end:
            return None
        heads.append((bytes(data[offset:offset + 4]), offset))
        offset += 8 + struct.unpack(">I", data[offset + 4:offset + 8])[0]
    if offset != end or not _index_eoie_ok(data, heads, entries_end, end, hash_size):
        return None
    return [name for name, _at in heads]


def _index_eoie_ok(data, heads, entries_end, end, hash_size):
    """EOIE（項目の終わりの印）の確かめ。git は index.threads が 2 以上なら、末尾のハッシュの前の決まった位置
    （本体の長さ INDEX_EOIE_READ_SIZE の EOIE の頭の位置）に EOIE の頭の形があれば、その offset から拡張を読む（read-cache.c の
    read_eoie_extension）。その位置か git が書く形の位置（本体の長さ 4＋ハッシュの長さ）に EOIE の頭の形があるか、並び（heads。
    印と頭の位置）に EOIE があれば、それが並びの最後の拡張で、本体の長さが 4＋ハッシュの長さ、offset が項目の終わりの位置
    （entries_end）、ハッシュがその前の拡張の頭（印と長さの 8 バイト）の並びのハッシュと同じことを求める（固定のフラグの
    index.threads=1 が効かない版への備え。項目の中や別の拡張の本体の中の EOIE の形も止める）"""
    seen = []
    for size in sorted(set((INDEX_EOIE_READ_SIZE, 4 + hash_size))):
        at = end - 8 - size
        if at >= 12 and data[at:at + 4] == INDEX_EXT_EOIE and struct.unpack(">I", data[at + 4:at + 8])[0] == size:
            seen.append(at)
    listed = [at for name, at in heads if name == INDEX_EXT_EOIE]
    if not seen and not listed:
        return True
    last_name, last_at = heads[-1] if heads else (None, None)
    if last_name != INDEX_EXT_EOIE or listed != [last_at] or any(at != last_at for at in seen):
        return False
    if end - last_at - 8 != 4 + hash_size or struct.unpack(">I", data[last_at + 8:last_at + 12])[0] != entries_end:
        return False
    # ハッシュは改ざんの検出でなく git と同じ形の突き合わせに使うので usedforsecurity=False（FIPS の Python で sha1 が
    # 断られて EOIE つきの索引がすべて止まるのを避ける）。それでも作れなければ止める側
    hasher = INDEX_EOIE_HASHES.get(hash_size)
    try:
        digest = hasher(usedforsecurity=False) if hasher is not None else None
    except ValueError:
        digest = None
    if digest is None:
        return False
    for _name, at in heads[:-1]:
        digest.update(data[at:at + 8])
    return digest.digest() == bytes(data[last_at + 12:end])


def _index_hash_size(meta):
    """索引のハッシュの長さ（objectFormat が無ければ sha1。使えない・分からないなら None）"""
    if meta.object_format is None:
        return INDEX_HASH_SIZES["sha1"]
    return INDEX_HASH_SIZES.get(meta.object_format)


def _check_index(meta, git_dir, git_label):
    """git のフォルダの索引（index）の頭と拡張の並びを確かめる。sparse の形（sdir）なら
    sparse_index、分割の形（link）なら split_index、形が合わない・許可の一覧（INDEX_EXT_ALLOWED）に無い印がある・objectFormat が
    分からないか使えない（版が 1 でない）なら index_unreadable、大きすぎれば limit（どれも git を呼ばない）。索引が無いなら通す
    （git は空の索引として扱う）"""
    label = git_label + "/index"
    path, st = _vet(meta, git_dir, ["index"], label)
    if path is None:
        return
    if not stat.S_ISREG(st.st_mode):
        meta.note(label, DETAIL_INDEX_UNREADABLE)
        return
    if st.st_size > INDEX_MAX_BYTES:
        meta.note(label, DETAIL_LIMIT)
        return
    hash_size = _index_hash_size(meta)
    if hash_size is None:
        meta.note(label, DETAIL_INDEX_UNREADABLE)
        return
    try:
        data = safe_io.read_bytes(path, max_bytes=INDEX_MAX_BYTES)
    except safe_io.SafeIOError as exc:
        if exc.kind == "too_large":
            meta.note(label, DETAIL_LIMIT)
        elif exc.kind != "missing":
            meta.note(label, DETAIL_UNREADABLE)
        return
    names = index_extensions(data, hash_size)
    if names is None:
        meta.note(label, DETAIL_INDEX_UNREADABLE)
    elif INDEX_EXT_SPARSE in names:
        meta.note(label, DETAIL_SPARSE_INDEX)
    elif INDEX_EXT_SPLIT in names:
        meta.note(label, DETAIL_SPLIT_INDEX)
    elif any(name not in INDEX_EXT_ALLOWED for name in names):
        meta.note(label, DETAIL_INDEX_UNREADABLE)


def _check_remote_files(meta, folder, label):
    """共有のフォルダの remotes・branches（git が remote の URL を読む古い形）に項目があれば git を呼ばない
    （remote_files）。無い・空のフォルダなら通す。フォルダでないときも止める（止める側）。一覧に失敗したときは unreadable"""
    for name in REMOTE_FILE_FOLDERS:
        folder_label = label + "/" + name
        path, st = _vet(meta, folder, [name], folder_label)
        if meta.stopped:
            return
        if path is None:
            continue
        if not stat.S_ISDIR(st.st_mode):
            meta.note(folder_label, DETAIL_REMOTE_FILES)
            return
        try:
            names = os.listdir(path)
        except OSError:
            meta.note(folder_label, DETAIL_UNREADABLE)
            return
        if names:
            meta.note(folder_label, DETAIL_REMOTE_FILES)
            return


def _discover(meta, cwd):
    """core/gitshape.discover の結果を meta に写す。受け入れた .git があれば Discovery を、なければ None を返す"""
    found = gitshape.discover(cwd, lstat=lambda path: _meta_lstat(path))
    if found.status == gitshape.FOUND:
        return found
    if found.status == gitshape.BARE:
        meta.bare = True
    elif found.status in (gitshape.LINK, gitshape.LINKED_DIR):
        _note_link(meta, found.link_path, found.label)
    elif found.status == gitshape.NETWORK:
        meta.network.append(found.label)
    elif found.status == gitshape.UNREADABLE:
        meta.note(found.label, DETAIL_UNREADABLE)
    elif found.status == gitshape.INVALID:
        meta.note(found.label, found.detail or DETAIL_NOT_ACCEPTED)
    return None


def inspect_metadata(cwd, deps=None, meta_git=None, storage=False):
    """cwd で git が使う .git を git の順で探し、git を呼ぶ前に値とリンクを確かめる（Metadata を返す。
    ファイルシステムは lstat・readlink・リンクの無い経路の小さなファイルの読み取りと、作業用の空のフォルダの作成と削除だけ。
    設定の読み取りは作業用のフォルダで本物の git に解かせる）。storage は利用者の保存先のリポジトリの確かめか（索引の形の
    確かめを、git のフォルダが根の外にある形にだけかける）"""
    meta = Metadata()
    found = _discover(meta, cwd)
    if found is None:
        return meta
    own = meta_git is None
    if own:
        meta_git = MetaGit(deps_mod.ensure(deps))
    meta_git.avoid = (found.root, found.git_dir, found.common_dir)
    try:
        _inspect_found(meta, meta_git, found, storage)
    finally:
        if own:
            meta_git.close()
    return meta


def _inside(path, root):
    return safe_io.is_within(os.path.normcase(path), os.path.normcase(root))


def _inspect_found(meta, meta_git, found, storage=False):
    git_dir, common_dir = found.git_dir, found.common_dir
    _walk_links(meta, common_dir, found.common_label, git_dir)
    if not safe_io.is_within(os.path.normcase(git_dir), os.path.normcase(common_dir)):
        _walk_links(meta, git_dir, found.git_label, git_dir)
    if meta.stopped:
        return
    _check_alternates(meta, git_dir, found.git_label)
    if not _same(git_dir, common_dir) and not meta.stopped:
        _check_alternates(meta, common_dir, found.common_label)
    # 相対の設定の値の基点の候補: 作業ツリーの根（git の cwd。core.excludesFile など）・git のフォルダ（core.worktree など）・
    # 共有のフォルダ（設定のあるフォルダ）
    bases = (found.root, git_dir, common_dir)
    for folder, folder_label, name in ((common_dir, found.common_label, "config"), (git_dir, found.git_label, "config.worktree")):
        if meta.stopped:
            return
        _check_config(meta, meta_git, folder, folder_label, name, bases, found)
    if meta.stopped:
        return
    _check_remote_files(meta, common_dir, found.common_label)
    if meta.stopped:
        return
    # 索引の形（作業ツリーごとの索引は git のフォルダの index。objectFormat は上の共有のフォルダの設定で読んだもの）。
    # 保存先のリポジトリ（storage）は、git のフォルダと共有のフォルダが作業ツリーの根の中にあるときはかけない
    if not storage or not (_inside(git_dir, found.root) and _inside(common_dir, found.root)):
        _check_index(meta, git_dir, found.git_label)
    if meta.stopped:
        return
    # 根に天井を付けられないとき（親の綴りに一覧の区切りの文字・制御文字があるなど）は、根が最上位でない限り
    # git を呼ばない（git が確かめた .git を無効とみなしたときに、上の段の確かめていない .git へ進ませない）
    if ceiling_missing(found.root):
        meta.note("..", DETAIL_CEILING)
        return
    meta.git_dir, meta.common_dir, meta.work_tree = git_dir, common_dir, found.root


def _refusal(call, argv, meta):
    """git を呼ばない結果（呼んでよければ None）"""
    if meta.network:
        return GitResult(call.call_id, argv, None, "", "", NETWORK_PATH, network=sorted(set(meta.network)))
    if meta.unverified:
        return GitResult(call.call_id, argv, None, "", "", METADATA_LINK, detail=meta.detail)
    if meta.failure:
        return GitResult(call.call_id, argv, None, "", "", meta.failure)
    if meta.bare:
        return GitResult(call.call_id, argv, None, "", "", BARE_REPOSITORY)
    if meta.work_tree is None:
        return GitResult(call.call_id, argv, None, "", "", NOT_REPOSITORY)
    return None


def run(call_id, params=(), cwd=None, deps=None, stdin=None, storage=False):
    """表の ID と引数で git を読み取りだけに使う。cwd は絶対パス。git を呼ぶ前に .git を git の順で探して確かめ、
    ネットワークや装置の場所の綴りがあれば NETWORK_PATH、確かめられなければ METADATA_LINK（細目は detail）、bare の形の段なら
    BARE_REPOSITORY、見つからなければ NOT_REPOSITORY を返して git を呼ばない。git は確かめた
    作業ツリーの根を cwd に、その親を GIT_CEILING_DIRECTORIES にして呼ぶ。Deps.git が無い（本番）ときは、git の版が 2.38 より前か
    読めなければ呼ばない。remote_url の値に制御文字があれば、値を返さずに CONTROL_CHARACTERS。
    stdin は標準入力を読む呼び出し（Call.stdin）にだけ渡せるバイト列（省けば空）。Deps.git の偽物には、標準入力を
    読む呼び出しのときだけ stdin を名前つきで渡す（fn(argv, cwd, stdin=...)。ほかの呼び出しは fn(argv, cwd)）。storage は利用者の
    保存先のリポジトリの除外の確認の呼び出しか（exclusion_detail だけが真にする。索引の形の確かめは
    inspect_metadata の storage のとおり）"""
    call = CALLS.get(call_id)
    if call is None:
        raise ValueError("呼び出し表に無い git の呼び出し: %r" % (call_id,))
    argv = build_argv(call, params)
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        raise ValueError("git の cwd は絶対パスに限る")
    if call.stdin:
        stdin = b"" if stdin is None else stdin
        if not isinstance(stdin, bytes):
            raise ValueError("git の標準入力はバイト列に限る")
    elif stdin is not None:
        raise ValueError("標準入力を読まない git の呼び出しに標準入力を渡している: %r" % (call_id,))
    deps = deps_mod.ensure(deps)
    meta_git = MetaGit(deps)
    try:
        meta = inspect_metadata(cwd, deps, meta_git, storage=storage)
        refused = _refusal(call, argv, meta)
        if refused is not None:
            return refused
        fn = getattr(deps, "git", None)
        if fn is None:
            kind, detail = meta_git.version()
            if kind or detail:
                return GitResult(call.call_id, argv, None, "", "", kind or METADATA_LINK, detail=detail)
            ceiling = ceiling_for(meta.work_tree)
            raw = _normalize(default_runner(list(argv), meta.work_tree, environ=_environ_of(deps), ceiling=ceiling,
                                            stdin=stdin if call.stdin else None))
        elif call.stdin:
            raw = _normalize(fn(list(argv), meta.work_tree, stdin=stdin))
        else:
            raw = _normalize(fn(list(argv), meta.work_tree))
    finally:
        meta_git.close()
    kind = classify(call, raw)
    out = raw.out or ""
    if kind == OK and call.call_id == "remote_url":
        # 値（git の出力の終わりの改行 1 つを除いた全体）に制御文字があれば、値を返さない。呼び手（B05・範囲の
        # 記録）は読めないとして扱い、値を表示にも記録にも出さない（端末の行の上書きで承認の前の表示を偽らせない。最後の行だけを
        # 取ると、比べる値と git の使う値が食い違う）
        if has_control_characters(out[:-1] if out.endswith("\n") else out):
            return GitResult(call.call_id, argv, raw.code, "", (raw.err or "")[:ERR_KEEP], CONTROL_CHARACTERS)
        out = strip_userinfo(out)
    data = raw.data if isinstance(raw.data, bytes) and call.call_id != "remote_url" else None
    return GitResult(call.call_id, argv, raw.code, out, (raw.err or "")[:ERR_KEEP], kind, data=data)


# ---- 呼び出し表の静的な検査（試験〔test_tree_git_ro・test_tree_git_metadata〕から呼ぶ。checks からは呼ばない。
# 実行時は CALLS だけを使い、ALLOWED_CALLS との突き合わせは試験の中でだけ働く）----


def table_violations(calls=None, allowed=None):
    """呼び出し表の違反の一覧（空なら合格）。allowed は呼び出しごとの引数の許可の一覧（省けば ALLOWED_CALLS。
    否定の規則だけを確かめる試験は、確かめる行そのものの形を渡す）"""
    real = calls is None
    calls = CALLS if calls is None else calls
    allowed = ALLOWED_CALLS if allowed is None else allowed
    problems = []
    if real:
        for call_id in sorted(set(allowed) - set(calls)):
            problems.append("%s: 許可の一覧の行が表に無い" % call_id)
    for call_id in sorted(calls):
        call = calls[call_id]
        where = "%s（git %s）" % (call_id, call.sub)
        if call.call_id != call_id:
            problems.append(where + ": ID が表の鍵と違う")
        if call_id not in allowed:
            problems.append(where + ": 呼び出しごとの引数の許可の一覧（ALLOWED_CALLS）に無い")
        elif tuple(allowed[call_id]) != call_shape(call):
            problems.append(where + ": 引数が許可の一覧と完全一致しない")
        try:
            argv = build_argv(call, [_SAMPLE.get(kind, "") for kind, _ in call.params])
        except ValueError as exc:
            problems.append(where + ": 引数を組み立てられない: " + str(exc))
            continue
        if tuple(argv[: len(GLOBAL_FLAGS)]) != GLOBAL_FLAGS:
            problems.append(where + ": 固定のフラグが先頭に無い")
        if call.sub not in READ_SUBCOMMANDS:
            problems.append(where + ": 読み取りの命令の一覧に無い")
        if call.sub in WORKTREE_CONTENT_COMMANDS:
            problems.append(where + ": 作業ツリーの内容を読み直す命令（filter を実行し得る）")
        has_diff = [flag in argv for flag in DIFF_FLAGS]
        if call.sub in DIFF_FLAG_COMMANDS and not all(has_diff):
            problems.append(where + ": --no-ext-diff・--no-textconv が無い")
        if call.sub in NO_DIFF_FLAG_COMMANDS and any(has_diff):
            problems.append(where + ": --no-ext-diff・--no-textconv を受け付けない命令に付けている")
        if call.sub in SIGNATURE_COMMANDS and SIGNATURE_FLAGS[0] not in argv:
            problems.append(where + ": --no-show-signature が無い")
        if call.sub == "status" and STATUS_FLAGS[0] not in argv:
            problems.append(where + ": --ignore-submodules=all が無い")
        if call.sub == "config" and (len(call.fixed) != 2 or call.fixed[0] != "--get"):
            problems.append(where + ": config は --get <鍵> の形だけ")
        for arg in argv:
            if arg in FORBIDDEN_ARGS:
                problems.append(where + ": 使わない引数 " + arg)
            if call.sub == "ls-files" and arg in LS_FILES_WALK_ARGS:
                problems.append(where + ": git に作業ツリーをたどらせる引数 " + arg)
        if call.stdin != ("--stdin" in call.fixed):
            problems.append(where + ": 標準入力を読む呼び出しの印（stdin）と --stdin の有無が合わない")
        if len(call.config) % 2 != 0:
            problems.append(where + ": 呼び出しごとの -c の形が違う")
        for i in range(0, len(call.config) - 1, 2):
            flag, setting = call.config[i], call.config[i + 1]
            key = setting.split("=", 1)[0].lower()
            if flag != "-c" or "=" not in setting or key in PROTECTED_CONFIG:
                problems.append(where + ": 呼び出しごとの -c が固定の設定を上書きするか形が違う")
        if argv.index(call.sub) != len(GLOBAL_FLAGS) + len(call.config):
            problems.append(where + ": 命令の位置が違う")
        if not call.ok_codes or 128 in call.ok_codes or 129 in call.ok_codes:
            problems.append(where + ": 完了と扱う終了コードに git の失敗（128・129）を含めている")
    return problems


# ---- 出力の解釈 ----


def split_nul(out):
    """-z の出力を要素の一覧にする（空の要素は捨てる）"""
    return [part for part in (out or "").split("\0") if part != ""]


_MODE = re.compile(r"[0-7]{6}")
_OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def parse_index_entries(out):
    """ls-files -z -s の各要素「<mode> <oid> <stage>\t<path>」を (mode, oid, stage, path) の一覧にする。形が違えば ValueError"""
    entries = []
    for record in split_nul(out):
        meta, sep, path = record.partition("\t")
        fields = meta.split(" ")
        if not sep or not path or len(fields) != 3:
            raise ValueError("ls-files -s の形が違う")
        mode, oid, stage = fields
        if not _MODE.fullmatch(mode) or not _OID.fullmatch(oid) or stage not in ("0", "1", "2", "3"):
            raise ValueError("ls-files -s の形が違う")
        entries.append((mode, oid, int(stage), path))
    return entries


_CHECK_IGNORE = re.compile(r"(.*?):([0-9]+):(.*)\t(.*)")
_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote(text):
    """git の C 形式の引用（"..." と \\ の符号・8 進）を戻す。引用でなければそのまま"""
    if len(text) < 2 or not (text.startswith('"') and text.endswith('"')):
        return text
    body = text[1:-1]
    out = bytearray()
    i = 0
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out.extend(ch.encode("utf-8"))
            i += 1
            continue
        nxt = body[i + 1 : i + 2]
        if nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 2
        elif re.fullmatch(r"[0-7]{3}", body[i + 1 : i + 4] or ""):
            out.append(int(body[i + 1 : i + 4], 8) & 0xFF)
            i += 4
        else:
            out.extend(ch.encode("utf-8"))
            i += 1
    return out.decode("utf-8", "replace")


def parse_check_ignore(out):
    """check-ignore -v の 1 行「<出どころ>:<行>:<パターン>\t<パス>」を読む。読めなければ None"""
    lines = [line for line in (out or "").split("\n") if line]
    if len(lines) != 1:
        return None
    match = _CHECK_IGNORE.fullmatch(lines[0])
    if match is None:
        return None
    source, line, pattern, path = match.groups()
    return {
        "source": _unquote(source),
        "line": int(line),
        "pattern": pattern,
        "path": _unquote(path),
        "negated": pattern.startswith("!"),
    }


_URL_USERINFO = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)([^/@]*@)?(.*)")
_SCP_USERINFO = re.compile(r"[^@/:]+@([^/:]+:.*)")


def strip_userinfo(text):
    """remote の URL から userinfo（ユーザー名・パスワード・トークン）を除く"""
    url = (text or "").strip().split("\n")[-1].strip()
    if not url:
        return ""
    match = _URL_USERINFO.fullmatch(url)
    if match:
        return match.group(1) + match.group(3)
    match = _SCP_USERINFO.fullmatch(url)
    if match:
        return match.group(1)
    return url


def resolve_dir(out, cwd):
    """rev-parse のフォルダの出力（相対のことがある）を実体パスにする"""
    value = (out or "").strip()
    if not value:
        return None
    if not os.path.isabs(value):
        value = os.path.join(cwd, value)
    return safe_io.realpath(value)


# ---- 呼び手の向けの関数 ----


def worktree_root(cwd, deps=None):
    """(結果の種類, 作業ツリーの最上位の実体パスか None)"""
    result = run("toplevel", cwd=cwd, deps=deps)
    if not result.ok:
        return result.kind, None
    return OK, resolve_dir(result.out, cwd)


PROBE_RELPATH = names.DATA_ROOT_SLASH + "/.bb-probe"
TRACKED_RELPATH = ".claude/.local/"


# 成果物の置き場所（対象のリポジトリの .agent/.local の下）の除外の確認に使う綴り
OUTPUT_PROBE_RELPATH = names.OUTPUT_ROOT_SLASH + "/.bb-probe"
OUTPUT_TRACKED_RELPATH = names.OUTPUT_ROOT_SLASH + "/"


def _in_repo_source(source, repo_root, deps, storage=True):
    """除外の出どころがリポジトリの中の .gitignore か .git/info/exclude か（グローバルの除外は数えない）"""
    if not source:
        return False
    if not os.path.isabs(source) and not source.startswith(("/", "~")) and ":" not in source:
        parts = source.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return False
        return source == ".git/info/exclude" or parts[-1] == ".gitignore"
    common = run("common_dir", cwd=repo_root, deps=deps, storage=storage)
    if not common.ok:
        return False
    common_dir = resolve_dir(common.out, repo_root)
    return common_dir is not None and safe_io.same_path(source, os.path.join(common_dir, "info", "exclude"))


def _exclusion(repo_root, deps, probe, tracked_path, storage):
    """probe（リポジトリのルートからの相対）が除外されているかと、tracked_path の下に追跡済みのファイルが無いかの確かめ"""
    root = safe_io.realpath(repo_root)
    result = run("check_ignore", (probe,), cwd=root, deps=deps, storage=storage)
    if not result.ok:
        return {"state": paths.UNKNOWN, "reason": result.kind, "source": None, "detail": result.detail}
    if result.code == 1:
        return {"state": paths.NOT_EXCLUDED, "reason": "not_ignored", "source": None}
    parsed = parse_check_ignore(result.out)
    if parsed is None:
        return {"state": paths.UNKNOWN, "reason": "unparsed", "source": None}
    if parsed["negated"]:
        return {"state": paths.NOT_EXCLUDED, "reason": "negated", "source": parsed["source"]}
    if not _in_repo_source(parsed["source"], root, deps, storage):
        return {"state": paths.NOT_EXCLUDED, "reason": "outside_repo_source", "source": parsed["source"]}
    tracked = run("tracked_under", (tracked_path,), cwd=root, deps=deps, storage=storage)
    if not tracked.ok:
        return {"state": paths.UNKNOWN, "reason": tracked.kind, "source": parsed["source"], "detail": tracked.detail}
    if split_nul(tracked.out):
        return {"state": paths.NOT_EXCLUDED, "reason": "tracked_files", "source": parsed["source"]}
    return {"state": paths.EXCLUDED, "reason": "excluded", "source": parsed["source"]}


def exclusion_detail(repo_root, deps=None):
    """保存先の除外の確認（利用者の保存先のリポジトリ。git_ro.run の storage）。{"state": paths.EXCLUDED・
    NOT_EXCLUDED・UNKNOWN, "reason": 符号, "source": 出どころか None}。
    git を呼べなかったときは "detail" に git を呼ばなかった理由の細目（GitResult.detail。無ければ None）も入れる（B05 の表示）"""
    return _exclusion(repo_root, deps, PROBE_RELPATH, TRACKED_RELPATH, True)


def _folded(path):
    """大文字小文字を区別しないファイルシステムの OS では、そろえた綴り"""
    return path.casefold() if os.name == "nt" or sys.platform == "darwin" else path


def output_exclusion(repo_root, files, deps=None):
    """成果物の置き場所（対象のリポジトリの .agent/.local の下）が、git の管理から除外されているかの確かめ（読み取りだけ。返り値の形は
    exclusion_detail と同じ）。files は、置き場所に実際にあるファイルの、ルートからの相対（/ 区切り）。対象の .gitignore は信用しないので、
    印の名前 1 つでなく、どのファイルも無視されることを確かめ（置き場所の中だけを戻す書き方でも警告が消えない）、追跡済みの一覧は、
    大文字小文字の違う綴りも同じ場所として照らす。対象のリポジトリで呼ぶので、.git の確かめは対象を読む呼び出しと同じ形（storage で
    ない）にかける。置き場所は変えず、除外されていなければ実行の最後（B31）に警告するためだけに使う"""
    detail = _exclusion(repo_root, deps, OUTPUT_PROBE_RELPATH, OUTPUT_TRACKED_RELPATH, False)
    if detail["state"] != paths.EXCLUDED:
        return detail
    root = safe_io.realpath(repo_root)
    wanted = set(b"./" + os.fsencode(rel) for rel in files)
    if wanted:
        result = run("ignored_paths", cwd=root, deps=deps, stdin=b"\0".join(sorted(wanted)) + b"\0")
        if not result.ok:
            return dict(detail, state=paths.UNKNOWN, reason=result.kind, detail=result.detail)
        data = result.data if isinstance(result.data, bytes) else (result.out or "").encode("utf-8", "surrogateescape")
        if wanted - set(data.split(b"\0")):
            return dict(detail, state=paths.NOT_EXCLUDED, reason="not_ignored")
    entries = run("index_entries", cwd=root, deps=deps)
    if not entries.ok:
        return dict(detail, state=paths.UNKNOWN, reason=entries.kind, detail=entries.detail)
    try:
        tracked = [path for _mode, _oid, _stage, path in parse_index_entries(entries.out)]
    except ValueError:
        return dict(detail, state=paths.UNKNOWN, reason="unparsed")
    if any(_folded(path).startswith(_folded(OUTPUT_TRACKED_RELPATH)) for path in tracked):
        return dict(detail, state=paths.NOT_EXCLUDED, reason="tracked_files")
    return detail


def check_excluded(repo_root, deps=None):
    """paths.resolve_data_root の check_excluded に渡す関数（preflight が deps を束ねて渡す）"""
    return exclusion_detail(repo_root, deps)["state"]
