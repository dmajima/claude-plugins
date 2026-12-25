#!/bin/bash
# フックの入口（Node.js）を起こすランチャー。/bin/bash -p から起こす。
#
#   /bin/bash -p launch.sh <種類> <入口の絶対パス> <機能 ID> [<目印>...]
#
#   種類   advice（助言）・context（文脈の追加）・lifecycle（開始・終了）・guard（守り）
#   目印   ホームからの相対パス。.agent/.local/plugins/<名前>/ か、旧配置の .claude/.local/plugins/<名前>/ の下。
#          階層の中の * だけを展開する。目印を渡して 1 つも無ければ、node を起こさずに 0 で終える
#   終了   0 は通す。2 は守りが止める。ほかの値では終えない
#
# 外側のシェルの環境（SHELLOPTS・BASH_ENV など）で、この行に届く前に終わる場合は防げない（extension-toolkit の ADR-105）。

set -f
kind=${1-} entry=${2-} feature=${3-}
if (( $# >= 3 )); then shift 3; else set --; fi

# 守りは止め、ほかの種類は通す。種類が分からないときは、守りかもしれないので止める。文面は launch.ps1 と同じにする。
finish() {
  case $kind in
    advice | context | lifecycle)
      printf '[%s] not checked: %s\n' "${feature:-hook}" "$1" >&2
      exit 0
      ;;
  esac
  printf '[%s] blocked: %s\n' "${feature:-hook}" "$1" >&2
  exit 2
}

# 作業ディレクトリと、ランチャーの場所。どちらも、この後の cd より前に決める。
origin= launcher=
cd -P . 2>/dev/null && origin=$PWD
case ${BASH_SOURCE[0]} in
  */*) cd -P -- "${BASH_SOURCE[0]%/*}" 2>/dev/null && launcher=$PWD ;;
  *) launcher=$origin ;;
esac

case $kind in
  advice | context | lifecycle | guard) ;;
  *) finish KIND_UNKNOWN ;;
esac

# OSTYPE と MACHTYPE は環境変数で上書きできる。BASH_VERSINFO は読み取り専用で、起動時に bash が決める。
windows=
case ${BASH_VERSINFO[5]-} in
  *-msys | *-cygwin) windows=1 ;;
esac

# --- 目印 -------------------------------------------------------------------------------------------------

# ホームは OS のアカウント情報から求める。HOME と USERPROFILE は、開いたリポジトリの設定で上書きできる。
account_home() {
  home=
  if [[ -n $windows ]]; then
    local registry=/proc/registry profile= listed= key
    [[ -r "$registry/HKEY_CURRENT_USER/Volatile Environment/USERPROFILE" ]] || return 1
    IFS= read -r -d '' profile < "$registry/HKEY_CURRENT_USER/Volatile Environment/USERPROFILE"
    [[ $profile == [A-Za-z]:\\* ]] || return 1
    # ログオンのときの値を、OS が持つプロファイルの一覧と突き合わせる。
    set +f
    for key in "$registry/HKEY_LOCAL_MACHINE/SOFTWARE/Microsoft/Windows NT/CurrentVersion/ProfileList"/*/ProfileImagePath; do
      IFS= read -r -d '' listed < "$key"
      if [[ ${listed,,} == "${profile,,}" ]]; then
        home=${profile//\\//}
        break
      fi
    done
    set -f
  else
    unset HOME
    home=~
  fi
  [[ -n $home && $home == *[!/]* && -d $home ]]
}

# 目印の有無だけを見る。中身は読まない。見えないディレクトリがあれば、無いとは言わない。
found= unreadable=
probe() {
  local directory=$1 rest=$2 path
  local step=${rest%%/*}
  if [[ ! -x $directory ]]; then
    unreadable=1
    return
  fi
  if [[ $step == *'*'* ]]; then
    # 一覧を取れるディレクトリなら、少なくとも「.」が返る。
    local listing=("$directory"/.*)
    if [[ ! -r $directory || ! -e ${listing[0]} ]]; then
      unreadable=1
      return
    fi
  fi
  for path in "$directory"/$step; do
    if [[ $rest == */* ]]; then
      [[ -d $path ]] && probe "$path" "${rest#*/}"
    elif [[ -e $path || -L $path ]]; then
      found=1
    fi
    [[ -n $found ]] && return
  done
}

if (( $# )); then
  if account_home; then
    set +f
    shopt -u globskipdots nullglob failglob 2>/dev/null
    for marker in "$@"; do
      case $marker in
        .agent/.local/plugins/[a-z0-9]*/* | .claude/.local/plugins/[a-z0-9]*/*) ;;
        *) finish MARKER_INVALID ;;
      esac
      if [[ $marker == *[!A-Za-z0-9._/*-]* || /$marker/ == */../* || /$marker/ == */./* || $marker == *//* ]]; then
        finish MARKER_INVALID
      fi
      probe "$home" "$marker"
      [[ -n $found ]] && break
    done
    set -f
    if [[ -z $found ]]; then
      [[ -n $unreadable && $kind == guard ]] && finish MARKER_UNREADABLE
      [[ -n $unreadable ]] || exit 0
    fi
  else
    [[ $kind == guard ]] && finish HOME_UNKNOWN
  fi
fi

# --- PATH --------------------------------------------------------------------------------------------------

# MSYS は、同じ場所を別の綴りでも見せる（/tmp と /c/Users/…/Temp など）。マウントの表で Windows の綴りにそろえる。
points=() devices=()
if [[ -n $windows ]]; then
  while read -r device point _; do
    point=${point//\\040/ } device=${device//\\040/ }
    point=${point%/} device=${device%/}
    points+=("${point,,}") devices+=("${device,,}")
  done < /proc/mounts
fi
spell() {
  spelled=${1%/}
  [[ -n $windows ]] || return 0
  spelled=${spelled,,}
  local i best=
  for i in "${!points[@]}"; do
    if [[ $spelled/ == "${points[i]}/"* && ( -z $best || ${#points[i]} -gt ${#points[best]} ) ]]; then best=$i; fi
  done
  [[ -z $best ]] || spelled=${devices[best]}${spelled#"${points[best]}"}
}

# 開いたリポジトリの範囲。作業ディレクトリ、ホストが渡すプロジェクト、そこから上の Git のルート。Git は呼ばない。
# .git がファイル（サブモジュールと追加の作業ツリー）なら、外側のリポジトリも同じ範囲とみなして、さらに上へたどる。
ranges=()
add_range() {
  cd -P -- "$1" 2>/dev/null || return
  local directory=$PWD
  spell "$directory"
  ranges+=("$spelled")
  while :; do
    if [[ -e $directory/.git || -L $directory/.git ]]; then
      spell "$directory"
      ranges+=("$spelled")
      [[ -d $directory/.git && ! -L $directory/.git ]] && break
    fi
    [[ $directory == / || $directory != */* ]] && break
    directory=${directory%/*}
    directory=${directory:-/}
  done
}
[[ -z $origin ]] || add_range "$origin"
for project in "${CLAUDE_PROJECT_DIR-}" "${COPILOT_PROJECT_DIR-}" "${CODEX_PROJECT_DIR-}"; do
  # UNC の場所は、開くだけで認証の情報が相手へ渡り得るので、触らない。
  [[ -z $project || $project == //* || $project == \\\\* ]] || add_range "$project"
done

inside_ranges() {
  local range
  spell "$1"
  for range in "${ranges[@]}"; do
    [[ $spelled/ == "$range/"* ]] && return 0
  done
  return 1
}

node= clean=
IFS=:
entries=($PATH)
unset IFS
for item in "${entries[@]}"; do
  [[ $item == /* ]] || continue
  [[ -n $windows && ( $item == //* || $item == /proc/* ) ]] && continue
  cd -P -- "$item" 2>/dev/null || continue
  inside_ranges "$PWD" && continue
  clean+=${clean:+:}$PWD
  if [[ -z $node ]]; then
    if [[ -n $windows ]]; then
      [[ -f $PWD/node.exe ]] && node=$PWD/node.exe
    else
      [[ -f $PWD/node && -x $PWD/node ]] && node=$PWD/node
    fi
  fi
done
[[ -n $node ]] || finish NODE_MISSING

# --- 入口 --------------------------------------------------------------------------------------------------

case $entry in
  /* | [A-Za-z]:[\\/]*) ;;
  *) finish ENTRY_INVALID ;;
esac
[[ -f $entry ]] || finish ENTRY_MISSING

# node と、node が読む部品の動作を変える変数を外す。Windows の環境変数は大小文字を区別しない。
for name in "${!N@}" "${!n@}" "${!O@}" "${!o@}" "${!S@}" "${!s@}" "${!L@}" "${!D@}" "${!U@}" "${!u@}" "${!I@}" "${!i@}"; do
  upper=$name
  [[ -n $windows ]] && upper=${name^^}
  case $upper in
    NODE_* | OPENSSL_* | SSL_CERT_* | LD_* | DYLD_* | UV_* | ICU_DATA) unset "$name" ;;
  esac
done

export PATH=$clean
# 作業ディレクトリをランチャーの場所にする。Windows は、起動する側の作業ディレクトリの実行ファイルを先に探す。
[[ -n $launcher ]] && cd -- "$launcher" 2>/dev/null || finish LAUNCHER_INVALID
export NoDefaultCurrentDirectoryInExePath=1

"$node" "$entry" "$kind" "$feature"
code=$?
[[ $code == 0 ]] && exit 0
if [[ $kind == guard && $code != 2 ]]; then finish "ENTRY_FAILED $code"; fi
[[ $kind == guard ]] && exit 2
exit 0
