# 作業ツリーの中の入れ子の .git の探りの確かめ。git を呼ばない（lstat・readlink と小さなファイルの読み取り
# だけ。リンクをたどらない）。tree/tree_guard の B06・B30 の作業ツリーの走査が使う
# - B06・B30 は git に作業ツリーをたどらせない（ls-files --others を使わない）。この確かめは、git が
#   入れ子の .git を読む経路が別に生じたときの多層の備えとして残す（下の説明は、前の ls-files --others の経路）
# - git の ls-files --others は、索引に無く除外もされていない未追跡のフォルダごとに is_nonbare_repository_dir（setup.c）を呼ぶ。
#   <フォルダ>/.git を stat（リンクをたどる）で調べ、普通のファイルなら gitdir の値を切り出して値の先を、フォルダなら .git
#   そのものを is_git_directory にかける。is_git_directory は HEAD を lstat して読み、HEAD が有効なら commondir を読んで
#   realpath にし、共有のフォルダ（commondir の先。無ければそのフォルダ）の objects と refs を access する（どちらもリンクを
#   たどる）。gitfile の読み取りの失敗は捨てられて git は続ける（commondir の値の途中の部分が無いときは、realpath の失敗で
#   git が止まった。2.41.0.windows.2）
# - git がその .git に触れる所だけを、git より先に確かめる（受け入れの厳しさは求めない。git がリポジトリとみなさない形は通す）:
#   .git がリンク: 文字列（リンクのあるフォルダを基点）がネットワークや装置の場所の綴りなら NETWORK、ほかは UNVERIFIED
#   .git がファイル: gitshape と同じ規則で gitfile の値を切り出す（先頭が「gitdir: 」でなければ、git は値を使わずに、ファイルの
#     下の HEAD を引いて失敗するので通す）。値は gitshape.locate（正規の形・基点と結んだネットワークの判定・部分ごとの lstat）で
#     確かめ、先が無い・途中がフォルダでないときは通し（git の lstat と realpath もそこで止まる）、先のフォルダは probe_dir に
#     かける。上限（gitshape.GITFILE_MAX_BYTES）を超えるファイル・読めないファイルは UNVERIFIED
#   .git がフォルダ: probe_dir にかける。ほかの種類は通す（git は gitfile として読まず、その下を引けない）
#   probe_dir: HEAD・objects・refs・commondir がリンクでなく、commondir があればリンクでない普通のファイルで、値（末尾の CR・LF
#     だけを除く）が正規の形でネットワークでなく、先の経路にリンクが無く、先の objects と refs もリンクでないこと
# - 所の名前は、入れ子の .git のあるフォルダからの相対の名前（.git・.git/commondir・.git-dir/HEAD・.git-common/objects など。
#   .git-dir は gitdir の値の先、.git-common は commondir の値の先。値の文字列は入れない）
# - 名前の照合（dot_git_name）は git の .git の引き方に寄せて止める側に倒す: 書式の文字（macOS の HFS+ が無視する U+200C など）を
#   除き、末尾の空白とピリオドを除いて（Windows の名前の正規化）、大文字小文字を揃えて比べる（Windows の既定のファイル
#   システムでは、git の stat が .GIT などの綴りの違う名前も開く。2.41.0.windows.2 で確かめた）
# - lstat と readlink は呼び手が渡す（lstat は (stat か None, 失敗したか)、readlink は文字列か None。試験の偽物を通すため）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import stat

from core import gitshape, hiddenchars, netspell, safe_io

# 確かめの結果
OK = "ok"
NETWORK = "network"
UNVERIFIED = "unverified"

# is_git_directory が、そのフォルダで触れる名前（commondir は別に確かめる）
_PROBED = ("HEAD", "objects", "refs")
# 共有のフォルダで触れる名前
_COMMON_PROBED = ("objects", "refs")


def _loose_equal(name, lower, upper):
    """書式の文字を除き、末尾の空白とピリオドを除いて、大文字小文字を揃えて比べる（止める側に倒す照合）。書式の文字（Cf）は
    Python の Unicode の版によらない判定（core/hiddenchars.is_format。3.9 で未割り当ての文字も除く）"""
    if not isinstance(name, str):
        return False
    kept = "".join(ch for ch in name if not hiddenchars.is_format(ch)).rstrip(" .")
    return kept.casefold() == lower or kept.upper() == upper


def dot_git_name(name):
    """名前が、git の「.git」の引き方で当たり得るか（止める側に倒す）。書式の文字を除き、末尾の空白とピリオドを除いて、
    大文字小文字を揃えて比べる"""
    return _loose_equal(name, ".git", ".GIT")


def ignore_file_name(name):
    """名前が、git の「.gitignore」の引き方で当たり得るか（dot_git_name と同じく止める側に倒す。git check-ignore は
    与えたパスの祖先のフォルダの .gitignore を開き、Git for Windows は junction をリンクとして拒まずに開く）"""
    return _loose_equal(name, ".gitignore", ".GITIGNORE")


def _read(path, limit):
    """確かめた普通のファイルを読む（読めなければ None。開いた後の読み取りの失敗を含む）"""
    try:
        return safe_io.read_bytes(path, max_bytes=limit)
    except (safe_io.SafeIOError, OSError):
        return None


def _link(path, label, readlink):
    """リンク: 文字列（リンクのあるフォルダを基点）がネットワークや装置の場所の綴りなら NETWORK、ほかは UNVERIFIED
    （git はリンクをたどるので、先を確かめずに通さない）"""
    if netspell.link_target_network(readlink(path), base=os.path.dirname(path)):
        return NETWORK, label
    return UNVERIFIED, label


def _no_link(path, label, lstat, readlink):
    """path がリンクでなければ None（無い・ほかの種類も None）、リンクなら _link の結果、lstat の失敗は UNVERIFIED"""
    st, failed = lstat(path)
    if failed:
        return UNVERIFIED, label
    if st is not None and gitshape.is_link(st):
        return _link(path, label, readlink)
    return None


def _located(found, label, readlink):
    """gitshape.locate の結果のうち FOUND でないものを (状態, 所の名前か None) にする"""
    if found.status == gitshape.NETWORK:
        return NETWORK, label
    if found.status == gitshape.LINK:
        return _link(found.link_path, label, readlink)
    if found.status == gitshape.INVALID and found.detail == gitshape.NOT_ACCEPTED:
        # 先が無い・途中がフォルダでない: git の lstat と realpath もそこで止まり、先へ進まない
        return OK, None
    return UNVERIFIED, label


def probe_dir(folder, label, common_label, lstat, readlink, windows=None):
    """git の is_git_directory が folder（リンクでないと確かめたフォルダ）で触れる所を確かめる。(状態, 所の名前か None)。
    label は folder の所の名前、common_label は commondir の値の先の所の名前"""
    for name in _PROBED:
        problem = _no_link(os.path.join(folder, name), label + "/" + name, lstat, readlink)
        if problem is not None:
            return problem
    commondir_label = label + "/commondir"
    path = os.path.join(folder, "commondir")
    st, failed = lstat(path)
    if failed:
        return UNVERIFIED, commondir_label
    if st is None:
        return OK, None
    if gitshape.is_link(st):
        return _link(path, commondir_label, readlink)
    if not stat.S_ISREG(st.st_mode) or st.st_size > gitshape.COMMONDIR_MAX_BYTES:
        return UNVERIFIED, commondir_label
    data = _read(path, gitshape.COMMONDIR_MAX_BYTES)
    if data is None:
        return UNVERIFIED, commondir_label
    found = gitshape.locate(folder, gitshape.strip_line_end(data), commondir_label, lstat, windows)
    if found.status != gitshape.FOUND:
        return _located(found, commondir_label, readlink)
    for name in _COMMON_PROBED:
        problem = _no_link(os.path.join(found.git_dir, name), common_label + "/" + name, lstat, readlink)
        if problem is not None:
            return problem
    return OK, None


def check(path, st, lstat, readlink, windows=None):
    """作業ツリーの中の、名前が .git に当たる項目（path。st はその lstat の結果。呼び手がリンクでないフォルダの下と確かめた
    もの）を確かめる。(状態, 所の名前か None) を返す（OK のときは None）"""
    name = os.path.basename(path)
    if gitshape.is_link(st):
        return _link(path, name, readlink)
    if stat.S_ISDIR(st.st_mode):
        return probe_dir(path, name, name + "-common", lstat, readlink, windows)
    if not stat.S_ISREG(st.st_mode):
        return OK, None
    if st.st_size > gitshape.GITFILE_MAX_BYTES:
        return UNVERIFIED, name
    data = _read(path, gitshape.GITFILE_MAX_BYTES)
    if data is None:
        return UNVERIFIED, name
    value = gitshape.gitfile_value(data)
    if value is None:
        return OK, None
    found = gitshape.locate(os.path.dirname(path), value, name, lstat, windows)
    if found.status != gitshape.FOUND:
        return _located(found, name, readlink)
    return probe_dir(found.git_dir, name + "-dir", name + "-common", lstat, readlink, windows)
