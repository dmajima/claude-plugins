#!/usr/bin/env bash
# bug-bounty の唯一の入口（08-impl-contracts の 2.3・2.6・3.2）
#   bash "<ENTRY>" <サブコマンド> ...   形は 3.2 の表（区切りは半角空白 1 つ。利用者の文字列は入れない）
# bash だけで処理するもの: canary fire（B02）・window close（B32）・selftest（B34）と、
# session start（B01）・session end（B31）の前後（run_id・作業フォルダ・venv の構築と破棄）
# python は作業フォルダの venv.json に記録した python だけを -I -B で起動する（INV-40。-B は LD-68: プラグインのフォルダに __pycache__ を書かない）
# bash 3.2 の書き方に限る。JSON を書くのは python の側で、ここが書くのは固定文の短い封筒だけ
# Desktop 対応（12-desktop-cowork-design の 3.4.2・3.6・3.8.1、LD-112 の (5)・LD-115・LD-118・LD-120）:
# - B01 の任意の --base work（Cowork）: B01 を実行したシェルの作業ディレクトリ W の .claude/.local/plugins/bug-bounty を基点にする。
#   作業フォルダを作る前に W を確かめ（core/paths.work_folder_problems と同じ規則）、外れたら終了コード 13
# - B02 以降は --run の作業フォルダを、ホーム側の基点の work/<run>、無ければ作業ディレクトリの W の基点の work/<run> の順に探し、
#   ちょうど 1 つのときだけ使う（両方にあれば止める）
# - B01 は、クラウドのセッション（CLAUDE_CODE_REMOTE が true）を作業フォルダを作る前に SURFACE_UNSUPPORTED で止め、
#   sha256sum か shasum が無ければ終了コード 13 で止める（CLI にも効く）
# - LD-129 の (2)(3): B01 は、bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が面の表の cli と desktop-code の entrypoints（BB_ENTRYPOINTS）の
#   どれとも同じでない（無い・空を含む）とき、--base work は面の表の cowork の enabled が true でないときも、作業フォルダを作る前に
#   SURFACE_UNSUPPORTED で止める（細目 entrypoint・split。クラウドは remote）。B03 はフックの環境の入口の値でもう一度決める
# - ENTRY は BASH_SOURCE の綴りの . と .. を字句で畳んだもの（リンクは解かない。CLI で CLAUDE_PLUGIN_ROOT の綴りと同じになる）
# - Windows（MSYS・Cygwin）のホームは USERPROFILE だけ（HOME の値は使わない。hooks.json の一段目・guard.sh・seal.sh・guard.py と
#   同じ規則。LD-120 の補い 3）

umask 077
IFS=$' \t\n'

# ---- 環境の印（LD-89 の (1)。環境を除くより前に、有無だけを数える。値は読まない）----
# bb.sh を起動した Bash の道具の環境に、BASH_ENV（B）・ENV（E）・環境の関数（F）・SHELLOPTS（S）・BASHOPTS（O）・PS4（P）が
# あれば、python に BB_TOOL_ENV_<文字> という名前の変数を渡す。B03 はその名前があれば窓を開かない（フックの環境の検査と同じ扱い）
# 関数はここ（bb.sh が関数を定義するより前）で数える。この時点の関数は、環境から取り込んだものか BASH_ENV が定義したもの
BB_ENV_MARKS=
if [ -n "${BASH_ENV+x}" ]; then
  BB_ENV_MARKS="${BB_ENV_MARKS}B"
fi
if [ -n "${ENV+x}" ]; then
  BB_ENV_MARKS="${BB_ENV_MARKS}E"
fi
if compgen -A function >/dev/null 2>&1; then
  BB_ENV_MARKS="${BB_ENV_MARKS}F"
fi

# ---- 環境の除去（INV-44。LD_ と DYLD_ は python の起動の時点で効くので bash の段で消す）----
bb_scrub_env() {
  local name names mark
  names=$(compgen -e 2>/dev/null) || names=
  for name in $names; do
    case $name in
      [Ss][Hh][Ee][Ll][Ll][Oo][Pp][Tt][Ss]) BB_ENV_MARKS="${BB_ENV_MARKS}S" ;;
      [Bb][Aa][Ss][Hh][Oo][Pp][Tt][Ss]) BB_ENV_MARKS="${BB_ENV_MARKS}O" ;;
      [Pp][Ss]4) BB_ENV_MARKS="${BB_ENV_MARKS}P" ;;
    esac
    case $name in
      [Ss][Ss][Ll]_[Cc][Ee][Rr][Tt]_* | [Bb][Aa][Ss][Hh]_[Ee][Nn][Vv] | [Ee][Nn][Vv] | [Ll][Dd]_* | [Dd][Yy][Ll][Dd]_* | [Gg][Ii][Tt]_* | *_[Pp][Rr][Oo][Xx][Yy] | [Bb][Bb]_[Tt][Oo][Oo][Ll]_[Ee][Nn][Vv]_*)
        unset "$name" 2>/dev/null
        ;;
    esac
  done
  # 印は名前で渡す（受け継いだ同じ名前は上で消した。B・E は消した後なので、ここで渡さないと python には見えない）
  for mark in B E F S O P; do
    case $BB_ENV_MARKS in
      *"$mark"*) export "BB_TOOL_ENV_$mark=1" ;;
    esac
  done
}
bb_scrub_env
# Git Bash が Windows の実行ファイルに渡す引数を書き換えないようにする
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

# ---- 名前の形（0.2。bash 3.2 の [[ =~ ]] と python の re.fullmatch で同じ意味の形）----
BB_R='r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}'
BB_N='[0-9a-f]{32}'
BB_H='[0-9a-f]{64}'
BB_I='[a-z0-9][a-z0-9_-]{0,47}[.](json|txt)'
BB_P='p[0-9]{4}'
BB_E='e[0-9]{1,3}'
BB_S='(asset|approve|env|layers|retest|rerun)'
BB_M='(audit|retest|refresh|selftest)'
BB_RUN_ONLY='(preflight run|tree snapshot|scope show|consent template|mode downgrade|plan make|inventory scan|work next|intel lockfiles|intel query|acceptance check|retest select|retest version|retest static|probe prepare|retest judge|report render|ledger nsm|tree verify|session end|window close|refresh scan|refresh fetch|refresh report)'
# B01 の --base work は窓の前の命令なので、窓の許可形（window-allowlist.json の bb_forms）には無い（12 の 3.4.2 の 5）
BB_FORMS=(
  "^session start --mode $BB_M( --base work)?\$"
  "^canary (fire|check) --run ($BB_R) --nonce ($BB_N)\$"
  "^(args validate|consent check|ledger ingest) --run ($BB_R) --inbox ($BB_I)\$"
  "^$BB_RUN_ONLY --run ($BB_R)\$"
  "^scope token --run ($BB_R) --env ($BB_E)\$"
  "^ask make --run ($BB_R) --step $BB_S\$"
  "^ask record --run ($BB_R) --step $BB_S --inbox ($BB_I)\$"
  "^work retry --run ($BB_R) --packet ($BB_P)\$"
  "^probe run --run ($BB_R) --plan-hash ($BB_H) --nonce ($BB_N)\$"
  "^selftest\$"
)
BB_ARG_RE='^[A-Za-z0-9._-]+$'
BB_WORD_RE='^[a-z]+$'
BB_RUN_RE="^$BB_R\$"
BB_HEX8_RE='^[0-9a-f]{8}$'
BB_SUM_RE='^[0-9a-f]{64}$'
BB_RE_CYGDRIVE='^/cygdrive/([A-Za-z])(/.*)?$'
BB_RE_MSYSDRIVE='^/([A-Za-z])(/.*)?$'
BB_RE_VJ_RUN='"run_id":"([^"\\]*)"'
BB_RE_VJ_PY='"python":"([^"\\]+)"'
BB_RE_VJ_CFG='"pyvenv_cfg":"([^"\\]+)"'
BB_RE_VJ_SHA='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'
# LD-129 の (2): B01 で通す bb.sh の環境の CLAUDE_CODE_ENTRYPOINT（面の表の cli と desktop-code の entrypoints をこの並びで。
# core/surface.Profiles.host_entrypoints と同じ。試験で突き合わせる）
BB_ENTRYPOINTS='cli sdk-cli claude-desktop'
# LD-129 の (3): 面の表の cowork の enabled を読む文字の形（core/surface.BASH_ENABLED_RE と同じ。試験で突き合わせる）
BB_RE_SPLIT_ENABLED='"cowork":[[:space:]]*[{][[:space:]]*"enabled":[[:space:]]*[{][[:space:]]*"value":[[:space:]]*(true|false)[[:space:]]*,'
# 基点のホームからの相対（作業フォルダ W の基点も W からの同じ相対）
BB_BASE_REL='.claude/.local/plugins/bug-bounty'
# W と W の上のどのフォルダにも置かれていてはならない版管理の印（core/paths.VCS_MARKERS と同じ。試験で突き合わせる）
BB_VCS_MARKERS='.git .svn .hg .bzr _darcs CVS _FOSSIL_ .fslckout'
# 基点の下の、無いかリンクでないフォルダであることを求める場所（core/paths.BASE_SUBDIRS と同じ。L-5）
BB_BASE_SUBDIRS='work pending control registry'
# 書き換えられないことを全部のファイルとフォルダで確かめるプラグインの部分と数の上限（core/plugindigest.DIGEST_PARTS・MAX_FILES と同じ。L-3）
BB_DIGEST_PARTS='hooks references/safety references/scripts'
BB_TREE_MAX=20000

# ---- 封筒の固定文（" と \ を含めない）----
BB_MSG_USAGE='bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）'
BB_MSG_HOME='ホーム（HOME。Windows は USERPROFILE）か bb.sh の場所を確かめられません'
BB_MSG_WORK='作業フォルダを作れません'
BB_MSG_SETUP='venv を作れません（python 3.9 以上と venv の部品〔Debian 系では python3-venv〕が要ります。既にある記録の無い .venv は使いません）'
BB_MSG_NO_WORK='作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）'
BB_MSG_WORK_BOTH='同じ実行の作業フォルダが、ホーム側の基点と作業ディレクトリの作業フォルダ（W）の基点の両方にあるので止めました'
BB_MSG_VENV='記録した python を確かめられません（無い・pyvenv.cfg のハッシュの不一致）。送信はしていません'
BB_MSG_VENV_END='記録した python を確かめられないので、bash の段で窓を閉じて作業フォルダを消しました'
BB_MSG_CANARY_RAN='フックが canary を止めませんでした。次の canary check でフック未確認として記録し、診断は続けます'
BB_MSG_CLOSED='この実行の窓を閉じました'
BB_MSG_CLOSE_LINK='制御面のフォルダにリンク（シンボリックリンク・junction）があるので、その中を消さずに止めました'
BB_MSG_SELFTEST_START='自己試験の準備に失敗しました'
BB_MSG_SELFTEST_NOOUT='自己試験の結果を読めませんでした'
BB_MSG_SHA='sha256sum か shasum が要ります（記録した python の確かめに使います）'
# 作業フォルダ W の確かめ（entry/dispatch.py の WORK_FOLDER_MESSAGE・PLUGIN_WRITABLE_MESSAGE と同じ文）
BB_MSG_W='Cowork では、Git のリポジトリの外に空の診断用のフォルダを作って接続し、対象はその中に置いてください'
BB_MSG_W_PLUGIN='プラグインのフォルダが仮想マシンから書き換えられるため止めました'
# 基点の下のフォルダのリンク（entry/dispatch.py の BASE_LINK_MESSAGE と同じ文。L-5）
BB_MSG_BASE_LINK='基点の下の work・pending・control・registry のどれかがリンク（シンボリックリンク・junction）かフォルダでないので止めました'
# SURFACE_UNSUPPORTED の 3 要素（severity/reason-codes.json の逐語。試験で突き合わせる）
BB_SU_WHAT='この面は、この版の対象の外（使えるのは Claude Code の CLI と、Claude Desktop の Code の面〔Local のセッション〕だけ。Cowork・チャット・クラウドのセッション〔CLAUDE_CODE_REMOTE が true〕と、入口の値〔CLAUDE_CODE_ENTRYPOINT〕が無いか一覧に無いセッションでは始めない）'
BB_SU_IMPACT='診断を始めていない（作業フォルダを作っていない）'
BB_SU_NEXT='Claude Code の CLI か、Claude Desktop の Code の面（Local のセッション）で実行する'

bb_emit() {
  # $1 終了コード  $2 cmd（検証した語）  $3 run_id（検証済みか空）  $4 表示の 1 行（固定文）
  # $5 data の JSON（固定の形。省略は {}）  $6 next の JSON（固定の形。省略は []）
  local ok=false run=null data=$5 next=$6
  [ "$1" = 0 ] && ok=true
  [ -n "$3" ] && run="\"$3\""
  [ -n "$data" ] || data='{}'
  [ -n "$next" ] || next='[]'
  printf '{"bb":"1","cmd":"%s","run_id":%s,"ok":%s,"exit":%s,"stop":null,"reasons":[],"display":["%s"],"next":%s,"data":%s}\n' \
    "$2" "$run" "$ok" "$1" "$4" "$next" "$data"
}

bb_fail() {
  bb_emit "$1" "$2" "$3" "$4" "$5" "$6"
  exit "$1"
}

bb_unsupported() {
  # LD-112 の (5)・LD-129 の (2)(3): 対応の外の面を、作業フォルダを作る前に止める（実行単位の停止。終了コード 10）。
  # $1 は細目（remote・entrypoint・split。reason-codes.json の SURFACE_UNSUPPORTED の details）
  printf '{"bb":"1","cmd":"session start","run_id":null,"ok":false,"exit":10,"stop":{"code":"SURFACE_UNSUPPORTED","detail":"%s","what":"%s","impact":"%s","next":"%s","others":[]},"reasons":["SURFACE_UNSUPPORTED"],"display":["何が起きたか: %s","影響: %s","次の手段: %s"],"next":[],"data":{}}\n' \
    "$1" "$BB_SU_WHAT" "$BB_SU_IMPACT" "$BB_SU_NEXT" "$BB_SU_WHAT" "$BB_SU_IMPACT" "$BB_SU_NEXT"
  exit 10
}

bb_entry_supported() {
  # LD-129 の (2): bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が BB_ENTRYPOINTS のどれかと完全に同じか（無い・空・ほかの値は偽。通す
  # 向きの判定なので、前後の空白も大文字小文字もそろえない）
  local value=${CLAUDE_CODE_ENTRYPOINT-} item
  [ -n "$value" ] || return 1
  for item in $BB_ENTRYPOINTS; do
    [ "$value" = "$item" ] && return 0
  done
  return 1
}

bb_split_enabled() {
  # LD-129 の (3): 面の表（references/safety/surface-profiles.json）の cowork の enabled が true か。文字の形（BB_RE_SPLIT_ENABLED）で
  # 読み、無い・リンク・読めない・形に当たらないときは偽（止める向き。bb_init_paths の後に呼ぶ）
  local file="${BB_SCRIPTS%/scripts}/safety/surface-profiles.json" content=
  [ -f "$file" ] && [ ! -L "$file" ] || return 1
  { IFS= read -r -d '' content <"$file"; } 2>/dev/null
  [[ $content =~ $BB_RE_SPLIT_ENABLED ]] || return 1
  [ "${BASH_REMATCH[1]}" = true ]
}

bb_is_remote() {
  # 13-desktop-contracts の 1.3: CLAUDE_CODE_REMOTE（面の表の unsupported.remote_env）の値の前後の空白を除き、大文字小文字に
  # よらずに true（remote_value）と比べる（止める向きにしか使わないので広めに当てる）
  local value=${CLAUDE_CODE_REMOTE-}
  value=${value#"${value%%[![:space:]]*}"}
  value=${value%"${value##*[![:space:]]}"}
  case $value in
    [Tt][Rr][Uu][Ee]) return 0 ;;
  esac
  return 1
}

bb_cmd_word() {
  if [ "${1:-}" = selftest ]; then
    printf 'selftest'
  elif [[ ${1:-} =~ $BB_WORD_RE ]] && [[ ${2:-} =~ $BB_WORD_RE ]]; then
    printf '%s %s' "$1" "$2"
  else
    printf '?'
  fi
}

bb_upper1() {
  local lower=abcdefghijklmnopqrstuvwxyz upper=ABCDEFGHIJKLMNOPQRSTUVWXYZ pre
  pre=${lower%%"$1"*}
  if [ ${#pre} -lt 26 ]; then
    BB_UPPER=${upper:${#pre}:1}
  else
    BB_UPPER=$1
  fi
}

bb_native() {
  # python（Windows では Windows の実行ファイル）に渡せる綴りを BB_NATIVE に入れる（MSYS・Cygwin だけ変換）
  local p=$1 drive rest
  BB_NATIVE=$p
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *) return 0 ;;
  esac
  if [[ $p =~ $BB_RE_CYGDRIVE ]] || [[ $p =~ $BB_RE_MSYSDRIVE ]]; then
    drive=${BASH_REMATCH[1]}
    rest=${BASH_REMATCH[2]}
    bb_upper1 "$drive"
    BB_NATIVE="$BB_UPPER:${rest:-/}"
  elif [[ $p == /* ]] && command -v cygpath >/dev/null 2>&1; then
    BB_NATIVE=$(cygpath -m -- "$p" 2>/dev/null) || BB_NATIVE=$p
  fi
}

bb_fold() {
  # LD-118 の (2): $1（/ 区切りの絶対パス）の . と .. を字句で畳み、途中の続く / を 1 つにして BB_FOLDED に入れる（リンクは解かない）。
  # 先頭の綴り（/・//・ドライブ文字と :/）は残す
  local rest prefix out= part
  case $1 in
    //*) prefix=//; rest=${1#//} ;;
    /*) prefix=/; rest=${1#/} ;;
    [A-Za-z]:/*) prefix=${1:0:3}; rest=${1:3} ;;
    *) return 1 ;;
  esac
  while [ -n "$rest" ]; do
    part=${rest%%/*}
    if [ "$part" = "$rest" ]; then
      rest=
    else
      rest=${rest#*/}
    fi
    case $part in
      '' | .) ;;
      ..)
        case $out in
          */*) out=${out%/*} ;;
          *) out= ;;
        esac
        ;;
      *)
        if [ -n "$out" ]; then
          out="$out/$part"
        else
          out=$part
        fi
        ;;
    esac
  done
  BB_FOLDED="$prefix$out"
}

bb_init_paths() {
  local self home
  self=${BASH_SOURCE[0]}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="$PWD/$self" ;;
  esac
  bb_fold "$self" || return 1
  # 畳んだ綴りは、起動された bb.sh と同じファイルを指すときだけ使う（リンクと .. の組み合わせで別のファイルを指す綴りを出さない）
  if [ "$BB_FOLDED" != "$self" ] && ! [ "$BB_FOLDED" -ef "$self" ]; then
    return 1
  fi
  case $BB_FOLDED in
    */entry/bb.sh) ;;
    *) return 1 ;;
  esac
  BB_SELF=$BB_FOLDED
  BB_SCRIPTS=${BB_SELF%/entry/bb.sh}
  bb_native "$BB_SCRIPTS"
  BB_SCRIPTS_NATIVE=$BB_NATIVE
  # LD-120 の補い 3（LD-128 の (1)・H-1）: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない。python の Path.home() と
  # 同じ場所）。Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが在れば HOME の値は
  # 作業ディレクトリの下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（BB_MSG_HOME・
  # 終了コード 13）。POSIX は今のまま（HOME。空なら確かめられない）
  case ${OSTYPE:-} in
    msys* | cygwin*)
      home=${USERPROFILE:-}
      [ -n "$home" ] && [ -d "$home" ] || return 1
      ;;
    *)
      home=${HOME:-}
      ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
    *) return 1 ;;
  esac
  BB_HOME=${home//\\//}
  BB_HOME_BASE="$BB_HOME/$BB_BASE_REL"
  BB_BASE=$BB_HOME_BASE
}

bb_sha256() {
  # $1 のファイルの SHA-256 を BB_SUM に入れる（sha256sum、無ければ shasum -a 256。どちらも無ければ確かめられない）
  local out
  BB_SUM=
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$1" 2>/dev/null) || return 1
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$1" 2>/dev/null) || return 1
  else
    return 1
  fi
  BB_SUM=${out:0:64}
  [[ $BB_SUM =~ $BB_SUM_RE ]]
}

bb_has_sha_tool() {
  command -v sha256sum >/dev/null 2>&1 || command -v shasum >/dev/null 2>&1
}

# ---- 作業フォルダ W の確かめ（12 の 3.4.2 の 2。core/paths.work_folder_problems と同じ規則。試験で突き合わせる）----

bb_network_spelling() {
  # ネットワークや装置の場所を指す綴りか（core/netspell.path_network の規則の bash の写し。文字列だけで決め、OS に渡さない）
  case $1 in
    //* | /\?\?/*) return 0 ;;
  esac
  case ${OSTYPE:-} in
    msys* | cygwin*) return 1 ;;
  esac
  case $1 in
    /[Nn][Ee][Tt] | /[Nn][Ee][Tt]/*) return 0 ;;
  esac
  return 1
}

bb_has_vcs() {
  # $1 と $1 の上のどのフォルダかに、版管理の印（BB_VCS_MARKERS。種類によらず lstat で）があるか。git を呼ばない
  local folder=$1 marker path
  while :; do
    for marker in $BB_VCS_MARKERS; do
      path="${folder%/}/$marker"
      if [ -e "$path" ] || [ -L "$path" ]; then
        return 0
      fi
    done
    case $folder in
      / | '') return 1 ;;
    esac
    folder=${folder%/*}
    [ -n "$folder" ] || folder=/
  done
}

bb_root_entries_ok() {
  # W の直下が、リンクでないフォルダ（対象）・.claude（中身は bb_claude_ok）・OS が置く付属のファイル（.DS_Store・desktop.ini・
  # Thumbs.db。大文字小文字によらない）だけか
  local path name
  for path in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    [ -e "$path" ] || [ -L "$path" ] || continue
    name=${path##*/}
    case $name in
      .claude) continue ;;
      [.][Cc][Ll][Aa][Uu][Dd][Ee]) return 1 ;;
    esac
    [ -L "$path" ] && return 1
    [ -d "$path" ] && continue
    if [ -f "$path" ]; then
      case $name in
        [.][Dd][Ss]_[Ss][Tt][Oo][Rr][Ee] | [Dd][Ee][Ss][Kk][Tt][Oo][Pp].[Ii][Nn][Ii] | [Tt][Hh][Uu][Mm][Bb][Ss].[Dd][Bb]) continue ;;
      esac
    fi
    return 1
  done
  return 0
}

bb_plain_dir() {
  # $1 が無いか、リンクでないフォルダか
  if [ ! -e "$1" ] && [ ! -L "$1" ]; then
    return 0
  fi
  [ ! -L "$1" ] && [ -d "$1" ]
}

bb_only_child() {
  # $1 が無いか、リンクでないフォルダで直下の名前が $2 だけ（$2 も無いか、リンクでないフォルダ）
  local path
  if [ ! -e "$1" ] && [ ! -L "$1" ]; then
    return 0
  fi
  bb_plain_dir "$1" || return 1
  for path in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    [ -e "$path" ] || [ -L "$path" ] || continue
    [ "${path##*/}" = "$2" ] || return 1
  done
  bb_plain_dir "$1/$2"
}

bb_claude_ok() {
  # N3: W/.claude の直下が .local だけ、W/.claude/.local の直下が plugins だけ（どれもリンクでないフォルダ）。plugins の下の
  # ほかのプラグインのローカルデータは見ない。基点の bug-bounty もリンクでないフォルダ
  bb_only_child "$1/.claude" .local || return 1
  bb_only_child "$1/.claude/.local" plugins || return 1
  bb_plain_dir "$1/.claude/.local/plugins" || return 1
  bb_plain_dir "$1/$BB_BASE_REL"
}

bb_base_dirs_ok() {
  # LD-128 の (5) の L-5: 基点 $1 の下の work・pending・control・registry が、無いかリンクでないフォルダ（core/paths.BASE_SUBDIRS と同じ並び）。
  # 作業フォルダと venv を作る前に確かめる（リンクの先〔対象の中など〕に作らない）
  local name
  for name in $BB_BASE_SUBDIRS; do
    bb_plain_dir "$1/$name" || return 1
  done
  return 0
}

bb_writable() {
  # LD-128 の (5) の L-3: 今の利用者が $1 を書き換えられるか（core/paths.plugin_writable と同じ規則）: access の W_OK が真・
  # 今の利用者が持ち主（chmod で書けるようにできる）・今の利用者が root
  [ -w "$1" ] || [ -O "$1" ] || [ "${EUID:-}" = 0 ]
}

bb_dir_listable() {
  # $1 のフォルダを一覧でき（-r）、たどれる（-x）か。どちらかが無いと中を確かめ切れない（core/paths.plugin_tree_problem は一覧や
  # lstat の OSError で書き換えられる側にする。N-2）
  [ -r "$1" ] && [ -x "$1" ]
}

bb_tree_writable() {
  # $1 の下の全部のファイルとフォルダ（リンクはたどらず、書き換えられる側に数える）に bb_writable を当てる。書き換えられる物が
  # あれば 0。数えた数（BB_TREE_COUNT）が BB_TREE_MAX を超えたら、確かめ切れないので書き換えられる側（0）。一覧できない・たどれない
  # フォルダも、確かめ切れないので書き換えられる側（0。空として通さない）
  local path
  bb_dir_listable "$1" || return 0
  for path in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    [ -e "$path" ] || [ -L "$path" ] || continue
    BB_TREE_COUNT=$((BB_TREE_COUNT + 1))
    [ "$BB_TREE_COUNT" -le "$BB_TREE_MAX" ] || return 0
    [ -L "$path" ] && return 0
    bb_writable "$path" && return 0
    if [ -d "$path" ]; then
      bb_tree_writable "$path" && return 0
    fi
  done
  return 1
}

bb_plugin_writable() {
  # M3・M6・L-3: 仮想マシンから、プラグインのルート・references・hooks・ENTRY の bb.sh とその上のフォルダと、ダイジェストの部分
  # （hooks・references/safety・references/scripts）の下の全部のファイルとフォルダを、書き換えられるか（書かずに確かめる。
  # core/paths.plugin_tree_problem と同じ範囲と規則）。書き換えられる物があれば 0
  local root=$1 part path
  for part in '' references references/scripts references/scripts/entry references/scripts/entry/bb.sh hooks; do
    path=$root${part:+/$part}
    bb_writable "$path" && return 0
  done
  BB_TREE_COUNT=0
  for part in $BB_DIGEST_PARTS; do
    path="$root/$part"
    if [ -L "$path" ] || [ ! -d "$path" ]; then
      return 0
    fi
    bb_writable "$path" && return 0
    bb_tree_writable "$path" && return 0
  done
  return 1
}

bb_check_work() {
  # $1 は W。合格なら 0、外れたら BB_W_PROBLEM に問題の鍵（core/paths の W_* と同じ値）を入れて 1
  local w=$1 phys home_phys root part path
  BB_W_PROBLEM=
  case $w in
    *[\"\\]* | *[[:cntrl:]]*)
      BB_W_PROBLEM=chars
      return 1
      ;;
  esac
  case $w in
    /*) ;;
    *)
      BB_W_PROBLEM=not_absolute
      return 1
      ;;
  esac
  if bb_network_spelling "$w"; then
    BB_W_PROBLEM=network
    return 1
  fi
  case $w in
    /) BB_W_PROBLEM=root ;;
  esac
  case ${OSTYPE:-} in
    msys* | cygwin*)
      case $w in
        /[A-Za-z] | /[A-Za-z]/ | /cygdrive/[A-Za-z] | /cygdrive/[A-Za-z]/) BB_W_PROBLEM=root ;;
      esac
      ;;
  esac
  [ -z "$BB_W_PROBLEM" ] || return 1
  if [ ! -d "$w" ]; then
    BB_W_PROBLEM=missing
    return 1
  fi
  phys=$(cd -P -- "$w" 2>/dev/null && pwd -P) || phys=
  if [ -z "$phys" ]; then
    BB_W_PROBLEM=unreadable
    return 1
  fi
  if bb_network_spelling "$phys"; then
    BB_W_PROBLEM=network
    return 1
  fi
  if [ "$phys" = / ]; then
    BB_W_PROBLEM=root
    return 1
  fi
  if bb_has_vcs "$w" || bb_has_vcs "$phys"; then
    BB_W_PROBLEM=vcs_marker
    return 1
  fi
  if ! bb_root_entries_ok "$w"; then
    BB_W_PROBLEM=root_entry
    return 1
  fi
  if ! bb_claude_ok "$w"; then
    BB_W_PROBLEM=claude_contents
    return 1
  fi
  if ! bb_base_dirs_ok "${w%/}/$BB_BASE_REL"; then
    BB_W_PROBLEM=base_link
    return 1
  fi
  # ホーム（その実体パス）が W そのものか W の下なら止める（W の基点がホーム側の基点と重なる）
  home_phys=$(cd -P -- "$BB_HOME" 2>/dev/null && pwd -P) || home_phys=
  if [ -n "$home_phys" ]; then
    case "${home_phys%/}/" in
      "${phys%/}/"*)
        BB_W_PROBLEM=home_overlap
        return 1
        ;;
    esac
  fi
  # M3・M6・L-3: 仮想マシンからプラグインのフォルダを書き換えられない（書かずに確かめる。bb_plugin_writable）
  root=${BB_SCRIPTS%/references/scripts}
  if [ "$root" = "$BB_SCRIPTS" ] || bb_plugin_writable "$root"; then
    BB_W_PROBLEM=plugin_writable
    return 1
  fi
  return 0
}

bb_use_work_folder() {
  # B01 の --base work: 作業ディレクトリ W を確かめて、その基点を BB_BASE にする（作業フォルダを作る前。外れたら終了コード 13）
  local w=${PWD//\\//}
  if ! bb_check_work "$w"; then
    case $BB_W_PROBLEM in
      plugin_writable) bb_fail 13 "session start" "" "$BB_MSG_W_PLUGIN" "{\"work_folder\":[\"$BB_W_PROBLEM\"]}" ;;
      base_link) bb_fail 13 "session start" "" "$BB_MSG_BASE_LINK" "{\"work_folder\":[\"$BB_W_PROBLEM\"]}" ;;
    esac
    bb_fail 13 "session start" "" "$BB_MSG_W" "{\"work_folder\":[\"$BB_W_PROBLEM\"]}"
  fi
  BB_BASE="${w%/}/$BB_BASE_REL"
}

bb_find_work() {
  # 12 の 3.4.2 の 5: --run の作業フォルダを、ホーム側の基点、作業ディレクトリの W の基点の順に探す。ちょうど 1 つなら BB_BASE と
  # BB_WORK に入れて 0、無ければ 1（BB_BASE はホーム側の基点）、両方にあれば 2（同じフォルダを指す 2 つの綴りは 1 つに数える）。
  # ネットワークの綴りの作業ディレクトリは候補にしない（OS に渡さない）
  local run=$1 home_work w work_base found=
  home_work="$BB_HOME_BASE/work/$run"
  BB_BASE=$BB_HOME_BASE
  BB_WORK=$home_work
  if [ -d "$home_work" ]; then
    found=home
  fi
  w=${PWD//\\//}
  case $w in
    /*) ;;
    *) w= ;;
  esac
  if [ -n "$w" ] && ! bb_network_spelling "$w"; then
    work_base="${w%/}/$BB_BASE_REL"
    if [ -d "$work_base/work/$run" ] && ! [ "$work_base/work/$run" -ef "$home_work" ]; then
      [ -z "$found" ] || return 2
      BB_BASE=$work_base
      BB_WORK="$work_base/work/$run"
      found=work
    fi
  fi
  [ -n "$found" ]
}

bb_require_work() {
  # $1 run  $2 cmd。作業フォルダをちょうど 1 つ見つけるか、終了コード 13 で止める
  local rc=0
  bb_find_work "$1" || rc=$?
  case $rc in
    0) ;;
    2) bb_fail 13 "$2" "$1" "$BB_MSG_WORK_BOTH" ;;
    *) bb_fail 13 "$2" "$1" "$BB_MSG_NO_WORK" ;;
  esac
}

bb_new_run() {
  # run_id（UTC の時刻と乱数 32 bit）と作業フォルダを BB_BASE の下に作り、BB_RUN と BB_WORK に入れる
  local ts rnd i
  mkdir -p -- "$BB_BASE/work" 2>/dev/null || return 1
  for i in 1 2 3; do
    ts=$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null) || return 1
    rnd=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null) || return 1
    rnd=${rnd//[[:space:]]/}
    [[ $rnd =~ $BB_HEX8_RE ]] || return 1
    BB_RUN="r${ts}-${rnd}"
    [[ $BB_RUN =~ $BB_RUN_RE ]] || return 1
    BB_WORK="$BB_BASE/work/$BB_RUN"
    if mkdir -- "$BB_WORK" 2>/dev/null; then
      return 0
    fi
  done
  return 1
}

bb_find_venv_python() {
  if [ -f "$1/Scripts/python.exe" ]; then
    BB_PY="$1/Scripts/python.exe"
  elif [ -x "$1/bin/python" ]; then
    BB_PY="$1/bin/python"
  elif [ -x "$1/bin/python3" ]; then
    BB_PY="$1/bin/python3"
  else
    return 1
  fi
  bb_native "$BB_PY"
  BB_PY=$BB_NATIVE
}

bb_load_venv() {
  # venv.json の python・pyvenv_cfg・pyvenv_cfg_sha256 を読み、実体の存在とハッシュを確かめる（だめなら 1）
  local run=$1 vj content cfg sha
  vj="$BB_WORK/venv.json"
  if [ ! -f "$vj" ] || [ -L "$vj" ]; then
    return 1
  fi
  content=
  IFS= read -r -d '' content <"$vj"
  [[ $content =~ $BB_RE_VJ_RUN ]] || return 1
  [ "${BASH_REMATCH[1]}" = "$run" ] || return 1
  [[ $content =~ $BB_RE_VJ_PY ]] || return 1
  BB_PY=${BASH_REMATCH[1]}
  [[ $content =~ $BB_RE_VJ_CFG ]] || return 1
  cfg=${BASH_REMATCH[1]}
  [[ $content =~ $BB_RE_VJ_SHA ]] || return 1
  sha=${BASH_REMATCH[1]}
  if [ ! -f "$BB_PY" ] || [ ! -x "$BB_PY" ]; then
    return 1
  fi
  bb_sha256 "$cfg" || return 1
  [ "$BB_SUM" = "$sha" ]
}

bb_remove_work() {
  local name=${BB_WORK##*/}
  [[ $name =~ $BB_RUN_RE ]] || return 1
  [ "$BB_WORK" = "$BB_BASE/work/$name" ] || return 1
  if [ -L "$BB_WORK" ]; then
    rm -f -- "$BB_WORK" 2>/dev/null
    return 0
  fi
  [ -d "$BB_WORK" ] || return 0
  if ! rm -rf -- "$BB_WORK" 2>/dev/null; then
    # Windows では終わった直後の python.exe を消せないことがあるので 1 回だけ待って消し直す
    sleep 1
    rm -rf -- "$BB_WORK" 2>/dev/null
  fi
}

bb_teardown() {
  bb_native "$BB_WORK"
  "$BASH" "$BB_SCRIPTS/setup/teardown_venv.sh" "$BB_NATIVE" 1>&2
  bb_remove_work
}

bb_close_base() {
  # B32: $2 の基点で、その run の窓の印（と nonce・witness・canary の記録）と pending を消す。python に頼らない。
  # 封印（seal.json）は消さない（LD-87）
  # LD-89 の (4): 消す前に、制御面・セッション・nonce・witness・pending のフォルダがリンク（シンボリックリンク・junction）で
  # ないことを確かめる。リンクがあれば、そのフォルダの中を消さずに BB_CLOSE_LINK を立てる（python 側の clear_dir_files と同じ扱い）
  local run=$1 base=$2 m d content
  if [ -L "$base" ] || [ -L "$base/control" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$base"/control/*/window.json; do
      [ -f "$m" ] || continue
      content=
      IFS= read -r -d '' content <"$m"
      case $content in
        *"\"run_id\":\"$run\""*) ;;
        *) continue ;;
      esac
      d=${m%/window.json}
      if [ -L "$d" ] || [ -L "$m" ] || [ -L "$d/nonce" ] || [ -L "$d/witness" ]; then
        BB_CLOSE_LINK=1
        continue
      fi
      if rm -f -- "$m" 2>/dev/null; then
        BB_CLOSED=$((BB_CLOSED + 1))
      fi
      rm -f -- "$d/canary.json" "$d"/nonce/*.json "$d"/witness/*.json 2>/dev/null
    done
  fi
  if [ -L "$base" ] || [ -L "$base/pending" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$base"/pending/*.json; do
      [ -f "$m" ] || continue
      [ ! -L "$m" ] || continue
      content=
      IFS= read -r -d '' content <"$m"
      case $content in
        *"\"run_id\":\"$run\""*) rm -f -- "$m" 2>/dev/null ;;
      esac
    done
  fi
}

bb_close_run() {
  # B32 の本体: その実行の基点（BB_BASE）の窓を閉じる。BB_CLOSED に閉じた数、リンクがあれば BB_CLOSE_LINK
  BB_CLOSE_LINK=
  BB_CLOSED=0
  bb_close_base "$1" "$BB_BASE"
}

bb_setup_new_venv() {
  # $1 cmd。作業フォルダに venv を作り、BB_PY に入れる（だめなら作業フォルダを消して終了コード 13）
  bb_native "$BB_WORK"
  if ! "$BASH" "$BB_SCRIPTS/setup/setup_venv.sh" "$BB_NATIVE" 1>&2; then
    bb_remove_work
    bb_fail 13 "$1" "$BB_RUN" "$BB_MSG_SETUP"
  fi
  if ! bb_find_venv_python "$BB_WORK/.venv"; then
    bb_remove_work
    bb_fail 13 "$1" "$BB_RUN" "$BB_MSG_SETUP"
  fi
}

# ---- サブコマンド ----

bb_session_start() {
  # $1 mode  $2 基点の種類（work か空）
  local mode=$1 base=$2 rc
  # LD-129 の (3): 分かれた形（--base work）は、面の表の cowork の enabled が true のときだけ（W の確かめより前に止める）
  if [ "$base" = work ] && ! bb_split_enabled; then
    bb_unsupported split
  fi
  # 3.6.2: 記録した python の確かめ（bb_load_venv）に sha256sum か shasum が要る（作業フォルダを作る前に止める）
  bb_has_sha_tool || bb_fail 13 "session start" "" "$BB_MSG_SHA"
  if [ "$base" = work ]; then
    bb_use_work_folder
  fi
  # L-5: 基点の下の work・pending・control・registry のリンクは、作業フォルダと venv を作る前に止める（ホーム側の基点でも同じ）
  bb_base_dirs_ok "$BB_BASE" || bb_fail 13 "session start" "" "$BB_MSG_BASE_LINK"
  bb_new_run || bb_fail 13 "session start" "" "$BB_MSG_WORK"
  bb_setup_new_venv "session start"
  if [ "$base" = work ]; then
    "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session start --mode "$mode" --base work --run "$BB_RUN"
  else
    "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session start --mode "$mode" --run "$BB_RUN"
  fi
  rc=$?
  if [ "$rc" -ne 0 ]; then
    bb_teardown
  fi
  exit "$rc"
}

bb_canary_fire() {
  # B02: フックが止めなかった（実行された）ときだけここに来る。痕跡 work/<R>/canary.ran を作る
  # ok=false（終了コード 13）だが診断は続けるので、next に B03（canary check）の命令を入れる
  local run=$1 nonce=$2 trace next=
  bb_require_work "$run" "canary fire"
  trace="$BB_WORK/canary.ran"
  if [ ! -e "$trace" ] && [ ! -L "$trace" ]; then
    (set -o noclobber && : >"$trace") 2>/dev/null
  fi
  case $BB_SELF in
    *[\"\$\`\\]* | *[[:cntrl:]]*) ;;
    *) next="[{\"tool\":\"Bash\",\"command\":\"bash \\\"$BB_SELF\\\" canary check --run $run --nonce $nonce\",\"timeout_ms\":null}]" ;;
  esac
  bb_fail 13 "canary fire" "$run" "$BB_MSG_CANARY_RAN" '{"canary":"executed"}' "$next"
}

bb_window_close() {
  # B32: 窓を閉じる（封印は残る。LD-87 の (5)）。制御面のフォルダにリンクがあれば、その中を消さずに止める（LD-89 の (4)）。
  # 作業フォルダが見つからない実行は、ホーム側の基点で閉じる（今の扱い）。両方にあれば両方の基点で閉じる（閉じる向き）
  local run=$1 rc=0 work_base
  bb_find_work "$run" || rc=$?
  bb_close_run "$run"
  if [ "$rc" = 2 ]; then
    work_base="${PWD//\\//}"
    bb_close_base "$run" "${work_base%/}/$BB_BASE_REL"
  fi
  if [ -n "$BB_CLOSE_LINK" ]; then
    bb_fail 13 "window close" "$run" "$BB_MSG_CLOSE_LINK" "{\"closed\":$BB_CLOSED}"
  fi
  bb_emit 0 "window close" "$run" "$BB_MSG_CLOSED" "{\"closed\":$BB_CLOSED}"
  exit 0
}

bb_session_end() {
  local run=$1 rc=0
  shift
  bb_find_work "$run" || rc=$?
  if [ "$rc" = 2 ]; then
    bb_fail 13 "session end" "$run" "$BB_MSG_WORK_BOTH"
  fi
  if [ "$rc" != 0 ]; then
    bb_close_run "$run"
    bb_fail 13 "session end" "$run" "$BB_MSG_NO_WORK"
  fi
  if ! bb_load_venv "$run"; then
    bb_close_run "$run"
    bb_teardown
    bb_fail 13 "session end" "$run" "$BB_MSG_VENV_END"
  fi
  "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" "$@"
  rc=$?
  if [ "$rc" -eq 0 ]; then
    bb_teardown
  else
    bb_close_run "$run"
  fi
  exit "$rc"
}

bb_python_cmd() {
  # B03〜B30・B33: 記録した python を確かめてから渡す（だめなら終了コード 13。送信はしない）
  local run=$1 cmd
  shift
  cmd=$(bb_cmd_word "$@")
  bb_require_work "$run" "$cmd"
  bb_load_venv "$run" || bb_fail 13 "$cmd" "$run" "$BB_MSG_VENV"
  exec "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" "$@"
}

bb_selftest() {
  # B34: 自己試験の実行を作り、tests/run_all.py と hooks/tests/test_hooks.sh を回して片付ける（基点はホーム側の基点）
  local rc hooks=missing out line
  bb_base_dirs_ok "$BB_BASE" || bb_fail 13 selftest "" "$BB_MSG_BASE_LINK"
  bb_new_run || bb_fail 13 selftest "" "$BB_MSG_WORK"
  bb_setup_new_venv selftest
  if ! "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session start --mode selftest --run "$BB_RUN" >/dev/null 2>&1; then
    bb_teardown
    bb_fail 13 selftest "$BB_RUN" "$BB_MSG_SELFTEST_START"
  fi
  if [ -f "$BB_SCRIPTS/hooks/tests/test_hooks.sh" ]; then
    "$BASH" "$BB_SCRIPTS/hooks/tests/test_hooks.sh" "$BB_PY" >"$BB_WORK/tmp/test_hooks.out" 2>&1
    hooks=$?
  fi
  out=$("$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/tests/run_all.py" --selftest --run "$BB_RUN" --hooks "$hooks" 2>"$BB_WORK/tmp/run_all.err")
  rc=$?
  "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session end --run "$BB_RUN" >/dev/null 2>&1
  bb_teardown
  line=${out##*$'\n'}
  [ -n "$line" ] || bb_fail 1 selftest "$BB_RUN" "$BB_MSG_SELFTEST_NOOUT"
  printf '%s\n' "$line"
  exit "$rc"
}

bb_main() {
  local arg prev run= nonce= form ok= base=
  [ $# -ge 1 ] || bb_fail 2 "?" "" "$BB_MSG_USAGE"
  for arg in "$@"; do
    [[ $arg =~ $BB_ARG_RE ]] || bb_fail 2 "$(bb_cmd_word "$@")" "" "$BB_MSG_USAGE"
  done
  for form in "${BB_FORMS[@]}"; do
    if [[ "$*" =~ $form ]]; then
      ok=1
      break
    fi
  done
  [ -n "$ok" ] || bb_fail 2 "$(bb_cmd_word "$@")" "" "$BB_MSG_USAGE"
  prev=
  for arg in "$@"; do
    [ "$prev" = "--run" ] && run=$arg
    [ "$prev" = "--nonce" ] && nonce=$arg
    [ "$prev" = "--base" ] && base=$arg
    prev=$arg
  done
  # LD-112 の (5): クラウドのセッションは、B01 が作業フォルダを作る前に止める
  if [ "$1 $2" = "session start" ] && bb_is_remote; then
    bb_unsupported remote
  fi
  # LD-129 の (2): 入口の値が一覧に無い（無い・空を含む）面も、B01 が作業フォルダを作る前に止める
  if [ "$1 $2" = "session start" ] && ! bb_entry_supported; then
    bb_unsupported entrypoint
  fi
  bb_init_paths || bb_fail 13 "$(bb_cmd_word "$@")" "$run" "$BB_MSG_HOME"
  if [ "$1" = selftest ]; then
    bb_selftest
  fi
  case "$1 $2" in
    "session start") bb_session_start "$4" "$base" ;;
    "canary fire") bb_canary_fire "$run" "$nonce" ;;
    "window close") bb_window_close "$run" ;;
    "session end") bb_session_end "$run" "$@" ;;
    *) bb_python_cmd "$run" "$@" ;;
  esac
}

bb_main "$@"
