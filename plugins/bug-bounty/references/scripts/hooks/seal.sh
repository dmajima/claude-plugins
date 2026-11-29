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
# - ホームは guard.sh と同じ規則（LD-120 の補い 3・LD-128 の (1)。seal_home。MSYS・Cygwin は USERPROFILE だけ）。確かめられなければ
#   何もしない
# - 分かれた形（Cowork。12 の 3.4.4 の 8・13-desktop-contracts の 8 章の (1)）: 錨（control/{sid}/split.json）のあるセッションでは、end は
#   端末の窓の写し（split-window.json）とフックの python（hookrun/<錨の run_id>）を消し、封印を移せたら錨を sealed-ended/split/{sid}.json
#   へ移す（封印が control に残るときは錨も残す。封印の無い錨〔B02 の後で B03 の前に終わったセッション〕は消す）。start は封印を戻した
#   後に、同じ sid の sealed-ended/split/{sid}.json を戻す。W には触れない。外部の命令を起動する前に、PATH から相対の項目と W（錨の base）・
#   錨の skip_paths（canary の段で見た綴り）の下の項目を綴りだけで除き（L-4・M-2）、cwd を基点にする（INV-S2）。窓の写しを消す前に
#   閉じた印（split-window.closed）を置く（L-6）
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
# 錨の欄（入れ子の無い正規の JSON。guard.sh と同じ形）
SEAL_RE_RUN='"run_id":"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'
SEAL_RE_BASE='"base":"([^"\\]+)"'
SEAL_RE_SKIPS='"skip_paths":\[("[^"\\]+"(,"[^"\\]+")*)\]'
SEAL_FILE_MAX=65536

SEAL_HEAD=
SEAL_SID=
SEAL_BASE=
SEAL_HOME=
SEAL_A_RUN=
SEAL_A_BASE=
SEAL_A_SKIPS=()

seal_note() {
  printf 'bug-bounty: %s\n' "$1" >&2
}

seal_home() {
  # LD-120 の補い 3（LD-128 の (1)・H-1。guard.sh の guard_home・bb.sh の bb_init_paths・hooks.json の一段目・guard.py の bash_home と
  # 同じ規則。試験で一致を確かめる）: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない。python の Path.home() と同じ場所）。
  # Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが在れば HOME の値は作業ディレクトリの
  # 下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（1。フックは何もせずに通す）。POSIX は今の
  # まま（HOME。空なら確かめられない）。絶対パスでなければ確かめられない。区切りを / にした値を SEAL_HOME に入れる
  local home
  SEAL_HOME=
  case ${OSTYPE:-} in
    msys* | cygwin*)
      home=${USERPROFILE:-}
      [ -n "$home" ] && [ -d "$home" ] || return 1
      ;;
    *) home=${HOME:-} ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
    *) return 1 ;;
  esac
  SEAL_HOME=${home//\\//}
}

seal_scrub_env() {
  # 外部の命令（mv・mkdir・rm・sleep）を起動する前に bb.sh と同じ集合を消す（INV-44。guard.sh の guard_scrub_env と同じ。LD_ と DYLD_ は
  # 起動の時点で効く）
  local name names
  names=$(compgen -e 2>/dev/null) || names=
  for name in $names; do
    case $name in
      [Ss][Ss][Ll]_[Cc][Ee][Rr][Tt]_* | [Bb][Aa][Ss][Hh]_[Ee][Nn][Vv] | [Ee][Nn][Vv] | [Ll][Dd]_* | [Dd][Yy][Ll][Dd]_* | [Gg][Ii][Tt]_* | *_[Pp][Rr][Oo][Xx][Yy])
        unset "$name" 2>/dev/null
        ;;
    esac
  done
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

seal_under() {
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけ。MSYS の /c/ をドライブ文字の綴りにそろえ、Windows と macOS は大文字小文字
  # によらない〔L-3。PATH の除外を広げる側〕）
  local a=${1//\\//} b=${2//\\//} rc
  case $a in /[A-Za-z]/*) a="${a:1:1}:${a:2}" ;; esac
  case $b in /[A-Za-z]/*) b="${b:1:1}:${b:2}" ;; esac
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

seal_safe_env() {
  # 引数 W（錨の base の上）と錨の skip_paths（canary の段で見た綴り。MSYS・Cygwin では mount の表で変えた /tmp/... などの綴りを含む）。
  # INV-S2: PATH から空・相対の項目と、引数の綴りの下の項目を除き、cwd を基点にする（1 は基点に移れない）。L-4: 綴りだけで比べる（W に
  # ファイルシステムで触れない。guard.sh の guard_safe_path --recorded と同じ。外部の命令を起動しない）。空の引数は使わない
  local item out= skip skips IFS=:
  skips=()
  for skip in "$@"; do
    [ -n "$skip" ] && skips[${#skips[@]}]=$skip
  done
  set -f
  for item in $PATH; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    for skip in "${skips[@]}"; do
      if seal_under "$item" "$skip"; then
        continue 2
      fi
    done
    out=${out:+$out:}$item
  done
  set +f
  PATH=$out
  export PATH
  hash -r
  seal_plain_dir "$SEAL_BASE" && cd -- "$SEAL_BASE" 2>/dev/null
}

seal_anchor_fields() {
  # 錨（リンクでない通常のファイルで、自分の session_id のもの）の run_id・base・skip_paths を SEAL_A_RUN・SEAL_A_BASE・SEAL_A_SKIPS に
  # （読めなければ 1）
  local content= rest item
  SEAL_A_RUN=
  SEAL_A_BASE=
  SEAL_A_SKIPS=()
  if [ -L "$1" ] || [ ! -f "$1" ]; then
    return 1
  fi
  IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$1"
  [[ $content == *'"schema":"bb.split/1"'* && $content == *"\"session_id\":\"$SEAL_SID\""* ]] || return 1
  [[ $content =~ $SEAL_RE_RUN ]] || return 1
  SEAL_A_RUN=${BASH_REMATCH[1]}
  [[ $content =~ $SEAL_RE_BASE ]] && SEAL_A_BASE=${BASH_REMATCH[1]}
  # L-4・M-2: canary の段で見た綴り（skip_paths。" と \ を含まない文字列の配列）
  if [[ $content =~ $SEAL_RE_SKIPS ]]; then
    rest=${BASH_REMATCH[1]}
    while [ -n "$rest" ]; do
      item=${rest%%'","'*}
      if [ "$item" = "$rest" ]; then
        rest=
      else
        rest=${rest#*'","'}
      fi
      item=${item#\"}
      item=${item%\"}
      [ -n "$item" ] && SEAL_A_SKIPS[${#SEAL_A_SKIPS[@]}]=$item
    done
  fi
  return 0
}

seal_remove_file() {
  # $1 を消す（リンクならリンクだけ。フォルダは消さない）。消えた・無いなら 0
  if [ -d "$1" ] && [ ! -L "$1" ]; then
    return 1
  fi
  rm -f -- "$1" 2>/dev/null
  seal_absent "$1"
}

seal_remove_hookrun() {
  # $1 run_id。フックの python のフォルダ hookrun/<run> を消す（bb.sh の bb_remove_work と同じ扱い: リンクならリンクだけ、フォルダなら
  # 中身ごと。Windows で終わった直後の python.exe を消せないときは 1 回だけ待って消し直す）
  local hr="$SEAL_BASE/hookrun/$1"
  [ -n "$1" ] || return 0
  seal_plain_dir "$SEAL_BASE/hookrun" || return 0
  if [ -L "$hr" ]; then
    rm -f -- "$hr" 2>/dev/null
    return 0
  fi
  [ -d "$hr" ] || return 0
  if ! rm -rf -- "$hr" 2>/dev/null; then
    sleep 1
    rm -rf -- "$hr" 2>/dev/null
  fi
  return 0
}

seal_end() {
  # SessionEnd: control/{sid}/seal.json → sealed-ended/{sid}.json。錨のあるセッションは、錨も sealed-ended/split/{sid}.json へ
  # （封印が残るときは残し、封印が無ければ消す）。端末の窓の写しとフックの python は消す
  local dir="$SEAL_BASE/control/$SEAL_SID" anchor="$SEAL_BASE/control/$SEAL_SID/split.json" moved= sealed=
  if ! seal_absent "$anchor"; then
    seal_anchor_fields "$anchor"
    seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
  fi
  if ! seal_absent "$dir/seal.json"; then
    sealed=1
    if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir" ||
      ! seal_make_dir "$SEAL_BASE/sealed-ended"; then
      seal_note "封印の置き場所を確かめられないので、封印を移しません（このセッションは封印のままです）"
    elif seal_move "$dir/seal.json" "$SEAL_BASE/sealed-ended/$SEAL_SID.json"; then
      moved=1
    else
      seal_note "封印を移せませんでした（このセッションは封印のままです）"
    fi
  fi
  if ! seal_absent "$anchor"; then
    seal_end_split "$sealed" "$moved"
  fi
  exit 0
}

seal_end_split() {
  # $1 封印があった  $2 封印を移せた。12 の 3.4.4 の 8・13 の 8 章の (1): 錨のあるセッションの SessionEnd
  local dir="$SEAL_BASE/control/$SEAL_SID" run=$SEAL_A_RUN
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir"; then
    seal_note "錨の置き場所を確かめられないので、錨を移しません"
    return 0
  fi
  # L-6: 写しがあれば（窓が開いていた）、消す前に閉じた印（control/{sid}/split-window.closed。フォルダ。在るだけで印）を置く（guard.sh・
  # guard.py と同じ。窓を開く前に終わったセッションには置かない〔再開したセッションは錨の無い形から窓を開ける〕）
  if ! seal_absent "$dir/split-window.json"; then
    seal_absent "$dir/split-window.closed" && mkdir -- "$dir/split-window.closed" 2>/dev/null
  fi
  seal_remove_file "$dir/split-window.json" || seal_note "端末の窓の写しを消せませんでした"
  if [ -n "$2" ]; then
    if ! seal_make_dir "$SEAL_BASE/sealed-ended/split" || ! seal_move "$dir/split.json" "$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"; then
      seal_note "錨を移せませんでした（このセッションの錨は残ります）"
    fi
  elif [ -z "$1" ]; then
    # 封印の無い錨（B02 の後で B03 の前に終わったセッション）は消す（窓は開いていない。再開したセッションは錨の無い形から始まる）
    seal_remove_file "$dir/split.json" || seal_note "錨を消せませんでした"
  fi
  if [ -n "$run" ]; then
    seal_remove_hookrun "$run"
  fi
  return 0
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
  if ! seal_absent "$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"; then
    # 錨のあったセッション: 外部の命令（mv・mkdir）を起動する前に、PATH から相対の項目と W の下の項目を除く（INV-S2）
    seal_anchor_fields "$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"
    seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
  fi
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/sealed-ended" || ! seal_make_dir "$SEAL_BASE/control" ||
    ! seal_make_dir "$dir"; then
    seal_start_failed "封印の置き場所を確かめられないので、封印を戻せません"
  fi
  if seal_absent "$dir/seal.json"; then
    seal_move "$src" "$dir/seal.json" || seal_start_failed "封印を戻せませんでした"
  fi
  seal_start_split
  exit 0
}

seal_start_split() {
  # 13 の 8 章の (1): 封印を戻した後に、同じ sid の錨（sealed-ended/split/{sid}.json）を戻す（control に錨が無いときだけ）。戻せなければ
  # 錨の無い封印のモードのまま（止める側）
  local src="$SEAL_BASE/sealed-ended/split/$SEAL_SID.json" dst="$SEAL_BASE/control/$SEAL_SID/split.json"
  seal_absent "$src" && return 0
  seal_absent "$dst" || return 0
  seal_plain_dir "$SEAL_BASE/sealed-ended/split" || return 0
  seal_move "$src" "$dst" || seal_note "錨を戻せませんでした（このセッションは錨の無い封印のモードです）"
  return 0
}

seal_main() {
  local event=${1:-} rc
  case $event in
    end | start) ;;
    *) exit 0 ;;
  esac
  # 区切り 2（rev-impl-hooks の Info の (a) と同じ扱い）: 最初の外部の命令より前に、環境から bb.sh と同じ集合を消す
  seal_scrub_env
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
