#!/bin/bash
# フックの入口（Node.js）を起こすランチャー。/bin/bash -p から起こす。
#
#   /bin/bash -p launch.sh <種類> <入口の絶対パス> <機能 ID> <イベント>
#
#   種類   advice（助言）・context（文脈の追加）・lifecycle（開始・終了）・guard（守り）
#   一覧   入口と同じフォルダの launch.txt。生成器が書く。プラグインの名前と、機能とイベントごとの目印
#   目印   ホームからの相対パス。.agent/.local/plugins/<名前>/ か、旧配置の .claude/.local/plugins/<名前>/ の下。
#          階層の中の * だけを展開する。この機能とイベントの目印があって、端末に 1 つも無ければ、node を起こさずに 0 で終える
#   終了   0 は通す。2 は守りが止める。ほかの値では終えない
#   入口   守りは、通すときに 90、止めるときに 2 で終える。0 は、判定せずに終わったもの（空のファイルなど）とみなす
#
# 外側のシェルの環境（SHELLOPTS・BASH_ENV など）で、この行に届く前に終わる場合は防げない（extension-toolkit の ADR-105）。

set -f
minimum_node=24
kind=${1-} entry=${2-} feature=${3-} event=${4-}
plugin= started=

# 守りは止め、ほかの種類は通す。種類が分からないときは、守りかもしれないので止める。文面は launch.ps1・entry.mjs と同じにする。
# 直し方は、理由コードごとの決まった文。止めた文はモデルにも届くので、場所や値は書かない。
finish() { # <理由コード> [<付け足す値>]
  local label=${plugin:+$plugin:}${feature:-hook} remedy= line
  if [[ -n $launcher && -f $launcher/reasons.txt ]]; then
    # 文字コードの違うロケール（ja_JP.SJIS など）では、UTF-8 の行を読み違える。ファイルを開いた後に固定する。開く前だと、場所の名前を読み違える。
    {
      local LC_ALL=C
      while IFS= read -r line; do
        [[ $line == "$1 "* ]] && remedy=${line#* }
      done
    } < "$launcher/reasons.txt"
  fi
  case $kind in
    advice | context | lifecycle) ;;
    *)
      printf '[%s] blocked: %s\n' "$label" "$1${2:+ $2}${remedy:+ $remedy}" >&2
      exit 2
      ;;
  esac
  printf '[%s] not checked: %s\n' "$label" "$1${2:+ $2}" >&2
  # 利用者の画面に出すのは、セッションの始まりだけ。ほかのイベントでは、入力や道具の呼び出し、応答のたびに、同じ文が出る。
  # 入口を起こした後は、入口の出力と混ざるので出さない。
  if [[ -z $started && $event == SessionStart && $feature != *[!a-z0-9-]* ]]; then
    printf '{"systemMessage":"[%s] フックが動いていません（%s）。%s"}\n' "$label" "$1" "$remedy"
  fi
  exit 0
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

# --- ホームと目印 -------------------------------------------------------------------------------------------

# ホームは OS のアカウント情報から求める。HOME と USERPROFILE は、開いたリポジトリの設定で上書きできる。求められなければ空にする。
home=
account_home() {
  if [[ -n $windows ]]; then
    local registry=/proc/registry profile= listed= key
    [[ -r "$registry/HKEY_CURRENT_USER/Volatile Environment/USERPROFILE" ]] || return
    IFS= read -r -d '' profile < "$registry/HKEY_CURRENT_USER/Volatile Environment/USERPROFILE"
    [[ $profile == [A-Za-z]:\\* ]] || return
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
    local HOME # 入口へ渡す HOME は変えない
    unset HOME
    home=~
  fi
  [[ $home == *[!/]* && -d $home ]] || home=
}
account_home

# 一覧を読む。無いか、途中で切れているか、形が違えば使わない。使わなければ、目印が無いものとして、いつも入口を起こす。
markers=()
read_list() {
  local line name= marker ended= chosen=()
  # 正規表現の [a-z] は、ロケールによって大文字にも当たる。使える字は、[[ == ]] で見る。ロケールを固定すると、Git Bash が場所の名前を読み違える。
  local first='^plugin ([^ ]+)$' other='^marker ([^ ]+) ([^ ]+) ([^ ]+)$'
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ -n $ended ]]; then
      return
    elif [[ -z $name ]]; then
      [[ $line =~ $first && ${BASH_REMATCH[1]} != *[!a-z0-9-]* ]] || return
      name=${BASH_REMATCH[1]}
    elif [[ $line == end ]]; then
      ended=1
    else
      [[ $line =~ $other ]] || return
      marker=${BASH_REMATCH[3]}
      # 許す場所は、自分のプラグインの領域だけ。
      [[ $marker == ".agent/.local/plugins/$name/"?* || $marker == ".claude/.local/plugins/$name/"?* ]] || return
      [[ $marker == *[!A-Za-z0-9._/*-]* || /$marker/ == *//* || /$marker/ == */./* || /$marker/ == */../* ]] && return
      [[ ${BASH_REMATCH[1]} == "$feature" && ${BASH_REMATCH[2]} == "$event" ]] && chosen+=("$marker")
    fi
  done < "$1"
  [[ -n $ended ]] || return
  plugin=$name
  markers=("${chosen[@]}")
}
case $entry in
  /* | [A-Za-z]:[\\/]*) [[ -f ${entry%[\\/]*}/launch.txt ]] && read_list "${entry%[\\/]*}/launch.txt" ;;
esac

# 目印の有無だけを見る。中身は読まない。見えないディレクトリや、たどれないリンクがあれば、無いとは言わない。
# Windows では、無いファイルを 1 つ尋ねるのが、一覧を読むより何倍も遅い。「*/<名前>」の形では、下のフォルダの一覧をまとめて読み、
# 探す名前が無いと分かったフォルダは、1 つずつ尋ねない。読んだ一覧は、次の目印にも使う。
found= unreadable= listed= names=()
unset seen
declare -A seen
probe() {
  local directory=$1 rest=$2 path
  local step=${rest%%/*} leaf=${rest#*/} quick=
  if [[ ! -x $directory ]]; then
    unreadable=1
    return
  fi
  if [[ $step == *'*'* ]]; then
    # 一覧を取れるディレクトリなら、少なくとも「.」が返る。
    local listing=("$directory"/.*)
    if [[ ! -r $directory || ${#listing[@]} == 0 ]]; then
      unreadable=1
      return
    fi
    if [[ $rest == */* && $leaf != */* && $leaf != .* ]]; then
      quick=1
      if [[ $listed != "$directory/$step" ]]; then
        listed=$directory/$step names=("$directory"/$step/*) seen=()
        for path in "${names[@]}"; do seen[${path%/*}]=1; done
      fi
      for path in "${names[@]}"; do
        if [[ ${path##*/} == $leaf ]]; then
          found=1
          return
        fi
      done
    fi
  fi
  for path in "$directory"/$step; do
    [[ -n $quick && -n ${seen[$path]-} ]] && continue
    if [[ $rest == */* ]]; then
      if [[ -d $path ]]; then probe "$path" "${rest#*/}"; elif [[ -L $path ]]; then unreadable=1; fi
    elif [[ -e $path || -L $path ]]; then
      found=1
    fi
    [[ -n $found ]] && return
  done
}

if (( ${#markers[@]} )); then
  [[ -n $home ]] || finish HOME_UNKNOWN
  set +f
  shopt -u globskipdots failglob 2>/dev/null
  shopt -s nullglob nocasematch # 大小文字を区別しない場所もあるので、広いほうに合わせる。中身は入口が確かめる
  for marker in "${markers[@]}"; do
    probe "$home" "$marker"
    [[ -n $found ]] && break
  done
  shopt -u nullglob nocasematch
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

# 利用者のホームそのものは、範囲に入れない。入れると、ホームに入れた node を、ホームを開いたときや、ホームを Git で管理しているときに使えない。
ranges=()
keep_out() {
  [[ -n $home && $1 -ef $home ]] || ranges+=("$1")
}
add_range() {
  enter "$1" || return 1
  spell "$place"
  local directory=$real git
  keep_out "$directory"
  while :; do
    # ルートで //.git にしない。Windows では、.git という名前のサーバーを探しに行く。
    git=${directory%/}/.git
    if [[ -e $git || -L $git ]]; then
      keep_out "$directory"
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
export LAUNCH_LABEL=${plugin:+$plugin:}$feature LAUNCH_EVENT=$event
export PATH=$clean
# 作業ディレクトリをランチャーの場所にする。Windows は、起動する側の作業ディレクトリの実行ファイルを先に探す。
[[ -n $launcher ]] && cd -- "$launcher" 2>/dev/null || finish LAUNCHER_INVALID
export NoDefaultCurrentDirectoryInExePath=1

started=1
# V8 の裏のスレッドを使わせない。入口は process.exit() で終わるので、裏で翻訳や掃除をしている最中だと、まれに、互いの終わりを待って固まる。
# ホストの時間切れまで待たされ、答えも理由も届かない。守りでは、通すと決めた道具も止まる。
"$node" --single-threaded "$entry" "$kind" "$feature"
code=$?
if [[ $code == 9 ]]; then # この引数を知らない版。入力を読まずに終わっている
  "$node" "$entry" "$kind" "$feature"
  code=$?
fi
if [[ $code == 91 ]]; then # 入口が、使う部品を読み込めなかった。標準出力には、まだ何も書いていない
  started=
  finish ENTRY_LOAD
elif [[ $kind == guard ]]; then
  [[ $code == 90 ]] && exit 0
  [[ $code == 2 ]] && exit 2
elif [[ $code == 0 ]]; then
  exit 0
fi
# 入口の書き方を読めないほど古い node と、起こせない node は、入口が動く前に終わる。標準出力には、まだ何も書いていない。
version=$("$node" --version 2>/dev/null)
version=${version#v}
if [[ $version != [0-9]* ]]; then
  started=
  finish NODE_MISSING
elif (( ${version%%.*} < minimum_node )); then
  started=
  finish NODE_TOO_OLD "$version"
fi
finish ENTRY_FAILED "$code"
