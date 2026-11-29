#!/usr/bin/env bash
# bug-bounty の封印のフック（SessionEnd・SessionStart。LD-87 の (3)(4)）
#   hooks.json の文字列が、記録があるときだけ特権モード（-p）の bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/seal.sh" <end|start>
#   end（SessionEnd）: そのセッションの封印 control/{sid}/seal.json を sealed-ended/{sid}.json へ移す
#   start（SessionStart）: source が startup か clear のときだけ戻さない。それ以外（resume・compact・未知の値・欠落・空・
#     鍵が 2 回）は、sealed-ended/{sid}.json があれば control/{sid}/seal.json に戻す（戻す側に倒す。LD-92 の (1)。
#     再開した診断のセッションは封印のまま）。session_id は先頭の鍵か、入力の中にちょうど 1 回ある鍵から取る
# - 移すのはリンクでない通常のファイルだけ。基点から置き場所までのフォルダがリンクなら移さない。移し先に何かあれば移さない
#   （移せないときは封印が control に残る側に倒れる。end で移せなければ、そのセッションは封印のまま。end の session_id は
#   先頭の鍵だけから取る〔取れなければ移さない〕）
# - 終了コードは常に 0。標準エラーには失敗の 1 行だけ。標準出力は、start で封印を戻せなかったときの
#   {"systemMessage": ...} の 1 行だけ（LD-98 の (6)。利用者に知らせる。解除の方法・命令は書かない）。ほかは何も出さない
#   （SessionStart の JSON でない標準出力は会話に入る）
# - sealed-ended は自動では消さない（ローカルデータの削除は手動）
# - ホームは guard.sh と同じ規則（LD-120 の (1)。seal_home）。確かめられなければ何もしない
# bash 3.2 の書き方に限る。入力の本文と環境変数の値を残さない
# 試験は「source seal.sh --source-only」で関数の定義だけを読み込める

umask 077
LC_ALL=C
IFS=$' \t\n'

SEAL_HEAD_MAX=4096
# session_id は先頭の { の直後の鍵で、窓の鍵と同じ形のときだけ使う（guard.sh の GUARD_RE_SID と同じ）
SEAL_RE_SID='^[[:space:]]*[{][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
# start（封印に戻す側）だけで使う: 鍵が入力の中にちょうど 1 回あるときの値（鍵の順が変わっても戻せるように）
SEAL_RE_SID_ANY='"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
SEAL_RE_SOURCE='"source"[[:space:]]*:[[:space:]]*"([a-z]{1,32})"'
# LD-98 の (6): start で封印を戻せなかったときに、SessionStart の出力（systemMessage）で利用者に知らせる 1 行
# （JSON の文字列にそのまま入れるので、" と \ と制御文字を含めない。試験で確かめる）
SEAL_START_FAILED='bug-bounty: 診断の後のセッションの封印を戻せませんでした（このセッションでは、フックが道具の呼び出しを止めません）。診断の後の作業は新しいセッションで行ってください'

SEAL_HEAD=
SEAL_SID=
SEAL_BASE=
SEAL_HOME=

seal_note() {
  printf 'bug-bounty: %s\n' "$1" >&2
}

seal_home() {
  # LD-120 の (1)（guard.sh の guard_home・bb.sh・hooks.json の一段目と同じ規則。試験で一致を確かめる）: OSTYPE が msys か cygwin の
  # とき、HOME が空か、フォルダとして無いなら USERPROFILE を使う。USERPROFILE も空かフォルダとして無ければ確かめられない（1）。
  # ほかの OSTYPE は HOME のまま（空なら確かめられない）。絶対パスでなければ確かめられない。区切りを / にした値を SEAL_HOME に入れる
  local home=${HOME:-}
  SEAL_HOME=
  case ${OSTYPE:-} in
    msys* | cygwin*)
      if [ -z "$home" ] || [ ! -d "$home" ]; then
        home=${USERPROFILE:-}
        [ -n "$home" ] && [ -d "$home" ] || return 1
      fi
      ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
    *) return 1 ;;
  esac
  SEAL_HOME=${home//\\//}
}

seal_plain_dir() {
  # $1 がリンクでないフォルダなら 0
  [ -d "$1" ] && [ ! -L "$1" ]
}

seal_absent() {
  # $1 に何も無い（壊れたリンクも無い）なら 0
  [ ! -e "$1" ] && [ ! -L "$1" ]
}

seal_make_dir() {
  # $1 が無ければ作る。リンクでないフォルダになれば 0
  if seal_absent "$1"; then
    mkdir -- "$1" 2>/dev/null
  fi
  seal_plain_dir "$1"
}

seal_move() {
  # $1 移す元（リンクでない通常のファイル）  $2 移し先（何も無いこと）。移せたら 0
  if [ ! -f "$1" ] || [ -L "$1" ]; then
    return 1
  fi
  seal_absent "$2" || return 1
  mv -f -- "$1" "$2" 2>/dev/null || return 1
  seal_absent "$1" && [ -f "$2" ] && [ ! -L "$2" ]
}

seal_end() {
  # SessionEnd: control/{sid}/seal.json → sealed-ended/{sid}.json
  local dir="$SEAL_BASE/control/$SEAL_SID"
  if seal_absent "$dir/seal.json"; then
    exit 0
  fi
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir" ||
    ! seal_make_dir "$SEAL_BASE/sealed-ended"; then
    seal_note "封印の置き場所を確かめられないので、封印を移しません（このセッションは封印のままです）"
    exit 0
  fi
  if ! seal_move "$dir/seal.json" "$SEAL_BASE/sealed-ended/$SEAL_SID.json"; then
    seal_note "封印を移せませんでした（このセッションは封印のままです）"
  fi
  exit 0
}

seal_start_failed() {
  # $1 標準エラーの 1 行。LD-98 の (6): 封印を戻せなかったことを、標準出力の {"systemMessage": ...} の 1 行で利用者に知らせる
  seal_note "$1"
  printf '{"systemMessage":"%s"}\n' "$SEAL_START_FAILED"
  exit 0
}

seal_start() {
  # SessionStart: source が startup か clear のときだけ戻さない（新しい session_id のセッション）。それ以外は
  # sealed-ended/{sid}.json → control/{sid}/seal.json（LD-92 の (1)。未知の値・欠落・空・鍵が 2 回も戻す側）。
  # 戻せなければ利用者に知らせる（seal_start_failed。LD-98 の (6)）
  local src="$SEAL_BASE/sealed-ended/$SEAL_SID.json" dir="$SEAL_BASE/control/$SEAL_SID"
  if [[ $SEAL_HEAD != *'"source"'*'"source"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SOURCE ]]; then
    case ${BASH_REMATCH[1]} in
      startup | clear) exit 0 ;;
    esac
  fi
  if seal_absent "$src"; then
    exit 0
  fi
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/sealed-ended" || ! seal_make_dir "$SEAL_BASE/control" ||
    ! seal_make_dir "$dir"; then
    seal_start_failed "封印の置き場所を確かめられないので、封印を戻せません"
  fi
  if seal_absent "$dir/seal.json"; then
    seal_move "$src" "$dir/seal.json" || seal_start_failed "封印を戻せませんでした"
  fi
  exit 0
}

seal_main() {
  local event=${1:-} rc
  case $event in
    end | start) ;;
    *) exit 0 ;;
  esac
  # 先頭 4 KB（NUL で止まった入力は使わない）
  IFS= read -r -d '' -n "$SEAL_HEAD_MAX" SEAL_HEAD
  rc=$?
  if [ "$rc" -eq 0 ] && [ "${#SEAL_HEAD}" -lt "$SEAL_HEAD_MAX" ]; then
    exit 0
  fi
  # LD-120 の (1): ホームを確かめられなければ何もしない
  seal_home || exit 0
  SEAL_BASE="$SEAL_HOME/.claude/.local/plugins/bug-bounty"
  if [[ $SEAL_HEAD =~ $SEAL_RE_SID ]]; then
    SEAL_SID=${BASH_REMATCH[1]}
  elif [ "$event" = start ] && [[ $SEAL_HEAD != *'"session_id"'*'"session_id"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SID_ANY ]]; then
    # 封印に戻す側は、鍵の順に頼らない（鍵がちょうど 1 回のときだけ）
    SEAL_SID=${BASH_REMATCH[1]}
  else
    exit 0
  fi
  case $SEAL_SID in
    .*) exit 0 ;;
  esac
  if [ "$event" = end ]; then
    seal_end
  fi
  seal_start
}

# 試験が関数の定義だけを読み込むとき（source seal.sh --source-only）はここで戻る
if [ "${1:-}" = --source-only ]; then
  return 0 2>/dev/null || exit 0
fi
seal_main "$@"
exit 0
