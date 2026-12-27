#!/usr/bin/env bash
# venv の破棄
#   bash teardown_venv.sh <作業フォルダ>     （-WorkDir <作業フォルダ> も受け付ける）
# <作業フォルダ>/.venv だけを消す（作業フォルダの削除は bb.sh が行う）
# 作業フォルダが .claude/.local/plugins/<プラグインの名前>/work/<run_id> でなければ消さない
# rm・sleep は、作業ディレクトリと CLAUDE_PROJECT_DIR の下の項目を除いた PATH で探す（下の PATH の整え）
# 人向けの行は標準エラーにだけ出す。bash 3.2 の書き方に限る

# 本プラグインの名前（このファイルではここだけに書く。作業フォルダの綴りの形に使う。core/names.py の PLUGIN_NAME と同じ値で、
# checks/naming.py が確かめる）
PLUGIN_NAME='anaguma'

umask 077

# ---- PATH の整え（bb.sh・setup_venv.sh・teardown_venv.sh の同じ写し。試験で一致を確かめる）----
# 最初の外部の命令より前に、PATH から空・相対の項目と、作業ディレクトリ（PWD）・CLAUDE_PROJECT_DIR の下の項目を除く（作業ディレクトリ
# 〔対象のリポジトリのこともある〕とその下の bin・node_modules/.bin・有効にした venv などに置かれた date・od・mkdir・rm・sha256sum・
# python3 などを動かさない）。根（/・ドライブの根と、MSYS・Cygwin のドライブの綴り /c・/cygdrive/c）と、ホームそのものかホームの上の
# 場所は除く場所にしない（作業ディレクトリが根やホームのときに PATH の項目を全部除かない。利用者が入れた道具〔Windows の利用者ごとの
# Python など〕の項目を残す）。項目が残らなければ /dev/null にして作業ディレクトリを探させない（空の PATH は作業ディレクトリを探す）。
# 組み込みだけを使う（すべての OS で、場所を子のシェルで cd した後の PWD〔論理と物理。物理の綴りはシンボリックリンク・macOS の /tmp と
# /private/tmp・綴りの中の .. を解いたもの。MSYS・Cygwin では mount の表で変えた /tmp/... などの綴りにもなる。Git Bash では pwd -W の
# C:/... の綴りと、そこから入り直した綴りも〕も足して比べる。cwd は変えない。// で始まるネットワークの綴りには cd しない）。Cygwin
# そのものは動作要件の外で、確かめていない（ホームの C:/... の綴りを /cygdrive/c/... と比べられず、作業ディレクトリがホームのときに、
# その下の項目まで除く）
SP_PATH_NONE=/dev/null
SP_SKIPS=()

sp_under() {
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけ。\ を / に・MSYS の /c/ をドライブ文字の綴りに・続く / を 1 つにそろえ、
  # Windows と macOS は大文字小文字によらない）
  local a=${1//\\//} b=${2//\\//} rc
  case $a in /[A-Za-z]/*) a="${a:1:1}:${a:2}" ;; esac
  case $b in /[A-Za-z]/*) b="${b:1:1}:${b:2}" ;; esac
  while [[ $a == *//* ]]; do a="${a%%//*}/${a#*//}"; done
  while [[ $b == *//* ]]; do b="${b%%//*}/${b#*//}"; done
  a=${a%/}
  b=${b%/}
  [ -n "$a" ] && [ -n "$b" ] || return 1
  case ${OSTYPE:-} in
    msys* | cygwin* | darwin*)
      shopt -s nocasematch
      [[ $a == "$b" || $a == "$b"/* ]]
      rc=$?
      shopt -u nocasematch
      return $rc
      ;;
  esac
  [[ $a == "$b" || $a == "$b"/* ]]
}

sp_home() {
  # ホームの綴り（bb.sh の bb_init_paths と同じ規則。MSYS・Cygwin は USERPROFILE だけ、ほかは HOME。絶対パスでなければ空）
  local home
  case ${OSTYPE:-} in
    msys* | cygwin*) home=${USERPROFILE:-} ;;
    *) home=${HOME:-} ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) printf '%s' "${home//\\//}" ;;
  esac
}

sp_skip_add() {
  # $1 を SP_SKIPS に足す（区切りは / にする）。$2 はホーム。空・相対の綴り・根・ホームそのものかホームの上の場所・同じ綴りの重複は足さない
  local s v=${1//\\//} t
  case $v in
    /?* | [A-Za-z]:/?*) ;;
    *) return 0 ;;
  esac
  t=$v
  while [ "${#t}" -gt 1 ] && [ "${t%/}" != "$t" ]; do
    t=${t%/}
  done
  case $t in
    / | [A-Za-z]: | [A-Za-z]:/) return 0 ;;
  esac
  case ${OSTYPE:-} in
    msys* | cygwin*)
      case $t in
        /[A-Za-z] | /cygdrive | /cygdrive/[A-Za-z]) return 0 ;;
      esac
      ;;
  esac
  if [ -n "${2:-}" ] && sp_under "$2" "$v"; then
    return 0
  fi
  for s in "${SP_SKIPS[@]}"; do
    [ "$s" = "$v" ] && return 0
  done
  SP_SKIPS[${#SP_SKIPS[@]}]=$v
}

sp_safe_path() {
  # 引数の場所（作業ディレクトリ・CLAUDE_PROJECT_DIR）の下の項目と、空・相対の項目を除いた値を PATH にする
  local item out= skip home keep IFS=:
  home=$(sp_home)
  SP_SKIPS=()
  for skip in "$@"; do
    sp_skip_add "$skip" "$home"
  done
  for skip in "$@"; do
    # cd するのは絶対の綴りだけ（// で始まるネットワークの綴りには cd しない。接続を起こさない）。すべての OS で論理と物理（cd -P）の
    # 綴りを足す
    case ${skip//\\//} in
      //*) continue ;;
      /* | [A-Za-z]:/*) ;;
      *) continue ;;
    esac
    item=$(CDPATH= cd -- "$skip" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
    item=$(CDPATH= cd -P -- "$skip" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
    # Git Bash は、Windows の綴り（組み込みの pwd -W。C:/...）と、そこから入り直した綴りも足す。場所と PATH の項目の片方が /c/... で、
    # もう片方が mount の表の綴り（/tmp/... など）でも、同じ場所と分かる（/c/... のまま cd しても /tmp/... にはならない）。ホームそのものか
    # ホームの上の場所では入り直さない。新しい Git for Windows では OSTYPE が cygwin になる。pwd に -W が無ければ、何も足さない
    case ${OSTYPE:-} in
      msys* | cygwin*)
        item=$(CDPATH= cd -P -- "$skip" 2>/dev/null && pwd -W 2>/dev/null) && sp_skip_add "$item" "$home"
        case $item in
          [A-Za-z]:/*)
            if ! sp_under "$home" "$item"; then
              item=$(CDPATH= cd -- "$item" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
            fi
            ;;
        esac
        ;;
    esac
  done
  set -f
  for item in $PATH; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    keep=1
    for skip in "${SP_SKIPS[@]}"; do
      if sp_under "$item" "$skip"; then
        keep=
        break
      fi
    done
    [ -n "$keep" ] && out=${out:+$out:}$item
  done
  set +f
  [ -n "$out" ] || out=$SP_PATH_NONE
  PATH=$out
  export PATH
  hash -r
}
# ---- PATH の整え（ここまで）----
sp_safe_path "$PWD" "${CLAUDE_PROJECT_DIR:-}"

say() {
  printf '[teardown_venv] %s\n' "$1" >&2
}

work_dir=
while [ $# -gt 0 ]; do
  case $1 in
    -WorkDir | --work-dir)
      work_dir=${2:-}
      shift 2 || shift
      ;;
    *)
      [ -z "$work_dir" ] && work_dir=$1
      shift
      ;;
  esac
done

[ -n "$work_dir" ] || {
  say "使い方: bash teardown_venv.sh <作業フォルダ>"
  exit 1
}
normalized=${work_dir//\\//}
run_re='/\.claude/\.local/plugins/'"$PLUGIN_NAME"'/work/r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
if ! [[ $normalized =~ $run_re ]]; then
  say "作業フォルダが .claude/.local/plugins/$PLUGIN_NAME/work/<run_id> ではないので消しません"
  exit 1
fi

venv_dir="$work_dir/.venv"
if [ -L "$venv_dir" ]; then
  rm -f -- "$venv_dir"
  say "リンクの .venv を外しました（リンクの先には触れません）"
  exit 0
fi
if [ -d "$venv_dir" ]; then
  if ! rm -rf -- "$venv_dir" 2>/dev/null; then
    sleep 1
    rm -rf -- "$venv_dir" 2>/dev/null || {
      say "venv を消せません"
      exit 1
    }
  fi
  say "venv を消しました"
else
  say "venv はありません"
fi
exit 0
