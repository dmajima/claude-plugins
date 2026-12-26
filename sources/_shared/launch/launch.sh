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

# リンクをたどった場所へ移り、綴りを place に入れる。作業ディレクトリが消えていると、bash は、失敗とせずに PWD を . にする。
place=
enter() {
  cd -P -- "$1" 2>/dev/null && [[ $PWD == /* ]] && place=$PWD
}

# 作業ディレクトリと、ランチャーの場所。どちらも、この後で移るより前に決める。
# BASH_SOURCE は、同じ名前の環境変数があると置き換わる。$0 は置き換わらない。
origin= launcher=
enter . && origin=$place
case $0 in
  */*) enter "${0%/*}" && launcher=$place ;;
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

# 目印の有無だけを見る。中身は読まない。見えないディレクトリや、たどれないリンクがあれば、無いとは言わない。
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
      if [[ -d $path ]]; then probe "$path" "${rest#*/}"; elif [[ -L $path ]]; then unreadable=1; fi
    elif [[ -e $path || -L $path ]]; then
      found=1
    fi
    [[ -n $found ]] && return
  done
}

# 許す場所は 1 つのプラグインの領域だけ。プラグインの名前には * を使えない。書式は launch.ps1 と同じにする。
check_marker() {
  [[ $1 == *[!A-Za-z0-9._/*-]* || /$1/ == *//* || /$1/ == */./* || /$1/ == */../* ]] && finish MARKER_INVALID
  local rest=${1#.*/.local/plugins/}
  local plugin=${rest%%/*}
  case $1 in
    .agent/.local/plugins/[a-z0-9]*/* | .claude/.local/plugins/[a-z0-9]*/*) [[ $plugin != *'*'* ]] && return ;;
  esac
  finish MARKER_INVALID
}

for marker in "$@"; do check_marker "$marker"; done
if (( $# )); then
  account_home || finish HOME_UNKNOWN
  set +f
  shopt -u globskipdots nullglob failglob 2>/dev/null
  for marker in "$@"; do
    probe "$home" "$marker"
    [[ -n $found ]] && break
  done
  set -f
  if [[ -z $found ]]; then
    [[ -n $unreadable ]] && finish MARKER_UNREADABLE
    exit 0
  fi
fi

# --- PATH --------------------------------------------------------------------------------------------------

# 開いたリポジトリの範囲。作業ディレクトリ、ホストが渡すプロジェクト、そこから上の Git のルート。Git は呼ばない。
# .git がファイル（サブモジュールと追加の作業ツリー）なら、外側のリポジトリも同じ範囲とみなして、さらに上へたどる。
# 別の場所の別名は、そのままでは上の階層をたどれないので、元の綴りに直す。結果は real に入れる。
#   /tmp                      TEMP の場所。/proc/mounts には、空白をそのまま書く版と \040 と書く版がある。列に分けずに、/tmp の前までを場所とする
#   仮のドライブ文字（subst）  別のドライブの下位か、ネットワークの場所。先は OS の名前の一覧（/proc/sys/??）から読むので、命令を起こさず、文字コードにも左右されない
temp=
if [[ -n $windows ]]; then
  while IFS= read -r line; do
    [[ $line == [A-Za-z]:/*' /tmp '* ]] || continue
    line=${line%% /tmp *}
    line=${line//\\040/ }
    temp=/${line:0:1}/${line:3}
  done < /proc/mounts
fi
unset drives outside
declare -A drives outside
# 仮のドライブ文字を調べるときに、作業ディレクトリが変わる。
spell() {
  local letter round
  real=$1
  [[ -n $windows ]] || return 0
  [[ -n $temp && ( $1 == /tmp || $1 == /tmp/* ) ]] && real=$temp${1#/tmp}
  for round in 1 2 3 4 5 6 7 8; do # 先が、また仮のドライブ文字のことがある
    [[ $real == /[A-Za-z] || $real == /[A-Za-z]/* ]] || return 0
    letter=${real:1:1}
    letter=${letter^}
    if [[ -z ${drives[$letter]-} ]]; then
      drives[$letter]=- # ふつうのドライブ
      if cd -P "/proc/sys/??/$letter:" 2>/dev/null; then
        case $PWD in
          "/proc/sys/??/"[A-Za-z]:*) drives[$letter]=/${PWD:13:1}${PWD:15} ;;
          "/proc/sys/??/UNC/"*) drives[$letter]=//${PWD:17} ;;
        esac
      fi
    fi
    [[ ${drives[$letter]} == - ]] && return 0
    real=${drives[$letter]}${real:2}
  done
}

ranges=()
add_range() {
  enter "$1" || return 1
  spell "$place"
  local directory=$real git
  ranges+=("$directory")
  while :; do
    # ルートで //.git にしない。Windows では、.git という名前のサーバーを探しに行く。
    git=${directory%/}/.git
    if [[ -e $git || -L $git ]]; then
      ranges+=("$directory")
      [[ -d $git && ! -L $git ]] && break
    fi
    [[ $directory == / || $directory != */* ]] && break
    directory=${directory%/*}
    directory=${directory:-/}
  done
  return 0
}
# 作業ディレクトリが分からなければ、偽の実行ファイルを見分けられない。
[[ -n $origin ]] && add_range "$origin" || finish DIRECTORY_UNKNOWN
for project in "${CLAUDE_PROJECT_DIR-}" "${COPILOT_PROJECT_DIR-}" "${CODEX_PROJECT_DIR-}"; do
  # UNC の場所は、開くだけで認証の情報が相手へ渡り得るので、触らない。
  [[ -z $project || $project == //* || $project == \\\\* ]] || add_range "$project"
done

# 範囲の中か。綴りでなく実体（装置と番号）で比べるので、大小文字、短い名前、マウントの別名、ロケールの違いに左右されない。
# 上の階層から順に見て、範囲に入ったところで止まる。範囲の中に置かれたリンクの先には、触らない。
# 範囲でないと分かった場所は、outside に覚えておく。
inside_ranges() {
  local rest=${1#/} directory= range
  for range in "${ranges[@]}"; do [[ $range == / ]] && return 0; done
  while [[ -n $rest ]]; do
    directory+=/${rest%%/*}
    if [[ $rest == */* ]]; then rest=${rest#*/}; else rest=; fi
    [[ -n ${outside[$directory]-} ]] && continue
    for range in "${ranges[@]}"; do
      [[ $directory -ef $range ]] && return 0
    done
    outside[$directory]=1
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
  spell "$item"
  [[ -n $windows && $real == //* ]] && continue # 仮のドライブ文字の先が、ネットワークの場所
  inside_ranges "$real" && continue
  enter "$item" || continue
  spell "$place"
  [[ -n $windows && $real == //* ]] && continue # リンクの先が、ネットワークの場所
  inside_ranges "$real" && continue
  clean+=${clean:+:}$place
  if [[ -z $node ]]; then
    if [[ -n $windows ]]; then
      [[ -f $place/node.exe ]] && node=$place/node.exe
    else
      [[ -f $place/node && -x $place/node ]] && node=$place/node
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
# node は Windows の綴りだけを読む。MSYS の変換は環境変数で止められるので、自分で直す。
[[ -n $windows && $entry == /[A-Za-z]/* ]] && entry=${entry:1:1}:/${entry:3}

# node と、node が読む部品の動作を変える変数を外す。Windows の環境変数は大小文字を区別しない。
for name in "${!N@}" "${!n@}" "${!O@}" "${!o@}" "${!S@}" "${!s@}" "${!L@}" "${!l@}" "${!D@}" "${!U@}" "${!u@}" "${!I@}" "${!i@}"; do
  upper=$name
  [[ -n $windows ]] && upper=${name^^}
  case $upper in
    NODE_* | OPENSSL_* | SSL_CERT_* | LD_* | DYLD_* | UV_* | ICU_DATA | LAUNCH_*) unset "$name" ;;
  esac
done

# 絞る前の PATH を、1 行に 1 項目で入口へ渡す（entry.mjs の originalPath）。危ない項目があったことを、守りが後から確かめるのに使う。
# Windows では区切りを \ にする。/ のままだと、MSYS がパスとみなして、綴りを書き換える。
original=${PATH-}
[[ -n $windows ]] && original=${original//\//\\}
export LAUNCH_ORIGINAL_PATH=${original//:/$'\n'}
export PATH=$clean
# 作業ディレクトリをランチャーの場所にする。Windows は、起動する側の作業ディレクトリの実行ファイルを先に探す。
[[ -n $launcher ]] && cd -- "$launcher" 2>/dev/null || finish LAUNCHER_INVALID
export NoDefaultCurrentDirectoryInExePath=1

"$node" "$entry" "$kind" "$feature"
code=$?
[[ $code == 0 ]] && exit 0
[[ $kind == guard && $code == 2 ]] && exit 2
finish "ENTRY_FAILED $code"
