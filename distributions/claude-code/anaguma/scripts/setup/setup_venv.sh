#!/usr/bin/env bash
# venv の構築
#   bash setup_venv.sh <作業フォルダ>     （-WorkDir <作業フォルダ> も受け付ける）
# - 受け付ける場所は bb.sh の作業フォルダ .claude/.local/plugins/<プラグインの名前>/work/<run_id> の形だけ
# - <作業フォルダ>/.venv を元の python の -I -B -m venv --without-pip で作る（依存のインストールとネットワークを使わない）
# - 既に .venv があり、venv.json が無いか一致しないなら断る（記録の無い .venv を使わない）
# - 元の python（python3・python の順。MSYS・Cygwin では最後に py -3 も）は、作業ディレクトリと
#   CLAUDE_PROJECT_DIR の下の項目を除いた PATH で探す（下の PATH の整え）
# - 最低の版は python 3.9。requirements.txt は標準ライブラリだけなので空。venv の部品（Debian 系では python3-venv）が要る
# 人向けの行は標準エラーにだけ出す（bb.sh の標準出力は封筒 1 行だけ）
# 終了コード: 0 構築・再利用 / 1 使い方 / 3 記録の無い .venv / 4 python が無い / 5 作成の失敗
# bash 3.2 の書き方に限る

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
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

say() {
  printf '[setup_venv] %s\n' "$1" >&2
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
  say "使い方: bash setup_venv.sh <作業フォルダ>"
  exit 1
}
normalized=${work_dir//\\//}
run_re='/\.claude/\.local/plugins/'"$PLUGIN_NAME"'/work/r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
if ! [[ $normalized =~ $run_re ]]; then
  say "作業フォルダが .claude/.local/plugins/$PLUGIN_NAME/work/<run_id> ではないので作りません"
  exit 1
fi
if [ ! -d "$work_dir" ] || [ -L "$work_dir" ]; then
  say "作業フォルダがありません（またはリンクです）"
  exit 1
fi

venv_dir="$work_dir/.venv"

if [ -e "$venv_dir" ] || [ -L "$venv_dir" ]; then
  # 既にある .venv は、venv.json の記録と pyvenv.cfg のハッシュが一致するときだけ使う
  vj="$work_dir/venv.json"
  if [ ! -f "$vj" ] || [ -L "$vj" ] || [ -L "$venv_dir" ]; then
    say "記録の無い .venv があるので使いません: $venv_dir"
    exit 3
  fi
  content=
  IFS= read -r -d '' content <"$vj"
  sha_re='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'
  if ! [[ $content =~ $sha_re ]]; then
    say "venv.json に pyvenv.cfg のハッシュがありません"
    exit 3
  fi
  recorded=${BASH_REMATCH[1]}
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$venv_dir/pyvenv.cfg" 2>/dev/null) || out=
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$venv_dir/pyvenv.cfg" 2>/dev/null) || out=
  else
    out=
  fi
  if [ "${out:0:64}" != "$recorded" ]; then
    say "venv.json の記録と .venv が一致しないので使いません"
    exit 3
  fi
  say "記録と一致する .venv を使います"
  exit 0
fi

version_code='import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.stdout.write("%d.%d" % sys.version_info[:2])'
version_re='^([0-9]+)[.]([0-9]+)$'
# 候補は python3・python の順。Windows（MSYS・Cygwin）では、PATH に python を入れずに py ランチャだけを置く導入
# （python.org の既定）と、実行に失敗する Microsoft Store の python の代わりに、最後に py -3 も探す（-3 は py の版の選び方）
candidates='python3 python'
searched='python3・python'
case ${OSTYPE:-} in
  msys* | cygwin*)
    candidates='python3 python py'
    searched='python3・python・py -3'
    ;;
esac
base=
base_arg=
for candidate in $candidates; do
  launcher_arg=
  [ "$candidate" = py ] && launcher_arg=-3
  path=$(command -v "$candidate" 2>/dev/null) || continue
  [ -n "$path" ] || continue
  version=$("$path" ${launcher_arg:+"$launcher_arg"} -I -B -c "$version_code" 2>/dev/null) || continue
  if [[ $version =~ $version_re ]]; then
    major=${BASH_REMATCH[1]}
    minor=${BASH_REMATCH[2]}
    if [ "$major" -gt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -ge 9 ]; }; then
      base=$path
      base_arg=$launcher_arg
      break
    fi
  fi
done
if [ -z "$base" ]; then
  say "python 3.9 以上が見つかりません（${searched} の順に探しました）"
  exit 4
fi

if ! "$base" ${base_arg:+"$base_arg"} -I -B -m venv --without-pip "$venv_dir" >&2; then
  say "venv を作れません（venv の部品が要ります。Debian 系では python3-venv）"
  exit 5
fi
if [ ! -f "$venv_dir/pyvenv.cfg" ]; then
  say "venv の pyvenv.cfg がありません（venv の部品が要ります。Debian 系では python3-venv）"
  exit 5
fi
say "venv を作りました（python $version）"
exit 0
