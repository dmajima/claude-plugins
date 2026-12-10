#!/usr/bin/env bash
# bug-bounty の封印のフック（SessionEnd・SessionStart。LD-87 の (3)(4)）
#   hooks.json の文字列が、記録があるときだけ特権モード（-p）の bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/seal.sh" <end|start>
#   end（SessionEnd）: そのセッションの封印 control/{sid}/seal.json を sealed-ended/{sid}.json へ移す
#   start（SessionStart）: source が startup か clear のときだけ戻さない。それ以外（resume・compact・未知の値・欠落・空・
#     鍵が 2 回）は、sealed-ended/{sid}.json があれば control/{sid}/seal.json に戻す（戻す側に倒す。LD-92 の (1)。
#     再開した診断のセッションは封印のまま）。session_id は先頭の鍵か、入力の中にちょうど 1 回ある鍵から取る
#   LD-132（/clear の持ち越し）: end の reason が clear（鍵が無い・2 回・形の違う値も clear として扱う）で、そのセッションに封印か窓の印が
#     あれば clear-handoff/ended/{sid}.json を、start の source が clear なら clear-handoff/started/{sid}.json を書く。どちらも自分の記録を
#     先に書いてから相手の記録を見て、同じ作業フォルダ（cwd の実体パス）で 60 秒の内の組の新しいセッションに、封印（control/{sid}/seal.json。
#     run_id は前のセッションのもの）を作る。迷う形（作業フォルダを決められない・記録を読めない・記録の置き場所を確かめられない・同じ作業
#     フォルダで 2 つ以上）は封印する側。start で持ち越したら systemMessage で知らせる（封印を外す方法は書かない）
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
# LD-132: /clear の持ち越しの記録（制御面の clear-handoff/ の下）。ended/{sid}.json は封印か窓のあったセッションの SessionEnd（reason が
# clear）が、started/{sid}.json は SessionStart（source が clear）が書く。同じ作業フォルダ（cwd）で SEAL_CLEAR_WINDOW_S 秒の内の組を結び、
# 新しいセッションに封印を持ち越す。どちらの向きでも、自分の記録を先に書いてから相手の記録を見る（同時でも片方が必ず結ぶ）
SEAL_CLEAR_DIR=clear-handoff
SEAL_CLEAR_WINDOW_S=60
SEAL_RE_REASON='"reason"[[:space:]]*:[[:space:]]*"([a-z_]{1,32})"'
SEAL_RE_CWD='[{,][[:space:]]*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
SEAL_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
SEAL_RE_AT='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.000Z$'
SEAL_RE_SID_NAME='^[A-Za-z0-9._-]{1,128}$'
SEAL_RE_REC_KEY='"cwd_key":"([^"\\]+)"'
SEAL_RE_REC_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
# 持ち越す元の run_id が分からないときの封印の run_id（どの実行にも当たらない形。封印のモードの B31 を通さない）
SEAL_CLEAR_RUN_UNKNOWN='r00000000T000000Z-00000000'
# LD-132 の (3): 持ち越した封印のセッションの SessionStart の出力（systemMessage）の 1 行（封印を外す方法は書かない。JSON の文字列に
# そのまま入れるので、" と \ と制御文字を含めない。試験で確かめる）
SEAL_CLEAR_CARRIED='bug-bounty: 直前の /clear の前のセッションで診断の窓か封印があったため、このセッションも封印しました。新しいセッション（新しい会話）で作業してください'

SEAL_HEAD=
SEAL_SID=
SEAL_BASE=
SEAL_HOME=
SEAL_A_RUN=
SEAL_A_BASE=
SEAL_A_SKIPS=()
# LD-132: 今の時刻（秒。読めなければ空）・入力の作業フォルダの綴り（決められなければ ?）・読んだ記録の欄・持ち越す run_id
SEAL_NOW=
SEAL_KEY='?'
SEAL_R_KEY='?'
SEAL_R_EPOCH=
SEAL_R_RUN=
SEAL_CARRY_RUN=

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

# ---- LD-132: /clear の後の新しいセッションへの封印の持ち越し ----

seal_now() {
  # 今の時刻（秒）を SEAL_NOW に入れる（読めなければ空。空の時刻は、どの記録とも時間の内として結ぶ〔封印する側〕）
  SEAL_NOW=$(date -u +%s 2>/dev/null) || SEAL_NOW=
  [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]] || SEAL_NOW=
}

seal_cwd_key() {
  # LD-132 の (2): 入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す）を、実体パスにして区切りを / にそろえた
  # 綴りを SEAL_KEY に入れる（MSYS の /c/ はドライブ文字の綴りにそろえる。大文字小文字は比べるときにそろえる〔seal_same_key〕）。決められ
  # ない（鍵が無い・2 回・ほかの逃がし・絶対パスでない・" か制御文字を含む）ときは ?（どの作業フォルダとも結ぶ。封印する側）。区切り 2 つで
  # 始まる綴り（ネットワークの場所）は実体パスに解かずに綴りのまま使う（フックから接続を起こさない）
  local value s=$'\001' real
  SEAL_KEY='?'
  case $SEAL_HEAD in
    *'"cwd"'*'"cwd"'*) return 0 ;;
    *'"cwd"'*) ;;
    *) return 0 ;;
  esac
  [[ $SEAL_HEAD =~ $SEAL_RE_CWD ]] || return 0
  value=${BASH_REMATCH[1]}
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 0 ;;
  esac
  value=${value//$s/\\}
  value=${value//\\//}
  case $value in
    //*) ;;
    /* | [A-Za-z]:/*)
      real=$(cd -P -- "$value" 2>/dev/null && pwd -P) || real=
      [ -n "$real" ] && value=$real
      ;;
    *) return 0 ;;
  esac
  case $value in
    /[A-Za-z]) value="${value:1:1}:/" ;;
    /[A-Za-z]/*) value="${value:1:1}:${value:2}" ;;
  esac
  [ "${#value}" -gt 3 ] && value=${value%/}
  case $value in
    *\"* | *[[:cntrl:]]*) return 0 ;;
  esac
  SEAL_KEY=$value
}

seal_same_key() {
  # $1 $2 作業フォルダの綴り（SEAL_KEY の形）。同じなら 0。どちらかが ? なら結ぶ（封印する側）。Windows と macOS は大文字小文字によらない
  local rc
  if [ "$1" = '?' ] || [ "$2" = '?' ]; then
    return 0
  fi
  case ${OSTYPE:-} in
    msys* | cygwin* | darwin*)
      shopt -s nocasematch
      [[ $1 == "$2" ]]
      rc=$?
      shopt -u nocasematch
      return $rc
      ;;
  esac
  [ "$1" = "$2" ]
}

seal_recent() {
  # $1 記録の時刻（秒。空は読めない）。今（SEAL_NOW）との差が SEAL_CLEAR_WINDOW_S 秒の内なら 0。どちらかが読めなければ 0（封印する側）
  local d
  if [ -z "$1" ] || [ -z "$SEAL_NOW" ]; then
    return 0
  fi
  d=$((SEAL_NOW - $1))
  [ "$d" -lt 0 ] && d=$((0 - d))
  [ "$d" -le "$SEAL_CLEAR_WINDOW_S" ]
}

seal_record() {
  # $1 記録のファイル。作業フォルダの綴り・時刻・run_id を SEAL_R_KEY・SEAL_R_EPOCH・SEAL_R_RUN に入れる。リンク・通常のファイルでない・
  # 読めない記録と欠けた欄は、分からない形（? と空）にする（どの組とも結ぶ。封印する側）
  local content=
  SEAL_R_KEY='?'
  SEAL_R_EPOCH=
  SEAL_R_RUN=
  if [ -L "$1" ] || [ ! -f "$1" ]; then
    return 0
  fi
  IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$1"
  if [[ $content =~ $SEAL_RE_REC_KEY ]]; then
    SEAL_R_KEY=${BASH_REMATCH[1]}
  fi
  if [[ $content =~ $SEAL_RE_REC_EPOCH ]]; then
    SEAL_R_EPOCH=${BASH_REMATCH[1]}
  fi
  if [[ $content =~ $SEAL_RE_RUN ]]; then
    SEAL_R_RUN=${BASH_REMATCH[1]}
  fi
  return 0
}

seal_write_record() {
  # $1 書き先  $2 中身（1 行の JSON）。同じフォルダの一時ファイルに書いてから置き換える（書き先がリンク・通常のファイルでないなら書かない）。
  # 書けたら 0
  local tmp="$1.tmp.$$"
  if ! seal_absent "$1" && { [ -L "$1" ] || [ ! -f "$1" ]; }; then
    return 1
  fi
  seal_absent "$tmp" || return 1
  if ! { printf '%s\n' "$2" >"$tmp"; } 2>/dev/null || ! mv -f -- "$tmp" "$1" 2>/dev/null; then
    rm -f -- "$tmp" 2>/dev/null
    return 1
  fi
  [ -f "$1" ] && [ ! -L "$1" ]
}

seal_carry() {
  # $1 新しいセッションの session_id  $2 持ち越す run_id（空なら SEAL_CLEAR_RUN_UNKNOWN）。LD-132 の (1): そのセッションの封印
  # control/{sid}/seal.json を、今の封印と同じ形（bb.seal/1）で作る。既にあれば何もしない。作れたか既にあれば 0
  local dir="$SEAL_BASE/control/$1" run=${2:-$SEAL_CLEAR_RUN_UNKNOWN} at
  [[ $1 =~ $SEAL_RE_SID_NAME ]] || return 1
  case $1 in
    .*) return 1 ;;
  esac
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_make_dir "$SEAL_BASE/control" || ! seal_make_dir "$dir"; then
    return 1
  fi
  seal_absent "$dir/seal.json" || return 0
  at=$(date -u +%Y-%m-%dT%H:%M:%S.000Z 2>/dev/null) || at=
  [[ $at =~ $SEAL_RE_AT ]] || at='1970-01-01T00:00:00.000Z'
  seal_write_record "$dir/seal.json" "{\"created_at\":\"$at\",\"run_id\":\"$run\",\"schema\":\"bb.seal/1\",\"session_id\":\"$1\"}"
}

seal_clear_dirs() {
  # 持ち越しの記録の置き場所（clear-handoff/ended・started。リンクでないフォルダ）を確かめて作る。確かめられたら 0
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR"
  seal_plain_dir "$SEAL_BASE" && seal_make_dir "$dir" && seal_make_dir "$dir/ended" && seal_make_dir "$dir/started"
}

seal_end_wants_carry() {
  # LD-132 の (1): SessionEnd の reason が clear（鍵が無い・2 回・形の違う値も、clear として扱う。封印する側）で、このセッションに封印か
  # 窓の印があった（壊れていても）なら 0。持ち越す run_id（封印か窓の印の run_id。読めなければ空）を SEAL_CARRY_RUN に入れる
  local dir="$SEAL_BASE/control/$SEAL_SID" file content
  SEAL_CARRY_RUN=
  if [[ $SEAL_HEAD != *'"reason"'*'"reason"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_REASON ]] && [ "${BASH_REMATCH[1]}" != clear ]; then
    return 1
  fi
  if seal_absent "$dir/seal.json" && seal_absent "$dir/window.json"; then
    return 1
  fi
  for file in "$dir/seal.json" "$dir/window.json"; do
    content=
    if [ -f "$file" ] && [ ! -L "$file" ]; then
      IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$file"
    fi
    if [[ $content == *"\"session_id\":\"$SEAL_SID\""* ]] && [[ $content =~ $SEAL_RE_RUN ]]; then
      SEAL_CARRY_RUN=${BASH_REMATCH[1]}
      break
    fi
  done
  return 0
}

seal_end_clear() {
  # LD-132 の (1)(2): /clear で終わる、封印か窓のあったセッション。先に clear-handoff/ended/{sid}.json を書いてから、同じ作業フォルダで
  # 時間の内の clear-handoff/started/*.json（先に始まった新しいセッション）に封印を持ち越す。結んだ記録は消す（使い終えた）
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR" rec sid bound=
  seal_now
  seal_cwd_key
  if ! seal_clear_dirs; then
    seal_note "/clear の持ち越しの記録の置き場所を確かめられません（新しいセッションに封印が掛からないことがあります）"
    return 0
  fi
  seal_write_record "$dir/ended/$SEAL_SID.json" "{\"cwd_key\":\"$SEAL_KEY\",\"epoch\":${SEAL_NOW:-null},\"run_id\":\"${SEAL_CARRY_RUN:-$SEAL_CLEAR_RUN_UNKNOWN}\",\"schema\":\"bb.clear-ended/1\",\"session_id\":\"$SEAL_SID\"}" ||
    seal_note "/clear の持ち越しの記録を書けません（新しいセッションに封印が掛からないことがあります）"
  for rec in "$dir"/started/*.json; do
    seal_absent "$rec" && continue
    sid=${rec##*/}
    sid=${sid%.json}
    [ "$sid" = "$SEAL_SID" ] && continue
    seal_record "$rec"
    if seal_same_key "$SEAL_KEY" "$SEAL_R_KEY" && seal_recent "$SEAL_R_EPOCH"; then
      if seal_carry "$sid" "$SEAL_CARRY_RUN"; then
        rm -f -- "$rec" 2>/dev/null
        bound=1
      else
        seal_note "新しいセッションに封印を持ち越せませんでした"
      fi
    fi
  done
  if [ -n "$bound" ]; then
    rm -f -- "$dir/ended/$SEAL_SID.json" 2>/dev/null
  fi
  return 0
}

seal_start_clear() {
  # LD-132 の (1)(2)(3): SessionStart の source が clear（新しいセッション）。先に clear-handoff/started/{sid}.json を書いてから、同じ作業
  # フォルダで時間の内の clear-handoff/ended/*.json（/clear で終わった、封印か窓のあったセッション）があれば、このセッションに封印を
  # 持ち越して、利用者に 1 行で知らせる（結んだ記録は消す）。記録の置き場所を確かめられないときは封印する側（この段が起動されたのは、
  # 封印・窓・終わったセッションの封印・持ち越しの記録のどれかがあるとき）。結ばなければ started の記録を残す（後から来る SessionEnd が結ぶ）
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR" own="$SEAL_BASE/$SEAL_CLEAR_DIR/started/$SEAL_SID.json" rec run= matched=
  seal_now
  seal_cwd_key
  if ! seal_clear_dirs; then
    seal_note "/clear の持ち越しの記録の置き場所を確かめられないので、このセッションを封印します"
    seal_start_carried ""
  fi
  seal_write_record "$own" "{\"cwd_key\":\"$SEAL_KEY\",\"epoch\":${SEAL_NOW:-null},\"schema\":\"bb.clear-started/1\",\"session_id\":\"$SEAL_SID\"}" ||
    seal_note "/clear の持ち越しの記録を書けません"
  for rec in "$dir"/ended/*.json; do
    seal_absent "$rec" && continue
    [ "${rec##*/}" = "$SEAL_SID.json" ] && continue
    seal_record "$rec"
    if seal_same_key "$SEAL_KEY" "$SEAL_R_KEY" && seal_recent "$SEAL_R_EPOCH"; then
      matched=1
      [ -n "$SEAL_R_RUN" ] && [ "$SEAL_R_RUN" != "$SEAL_CLEAR_RUN_UNKNOWN" ] && run=$SEAL_R_RUN
      rm -f -- "$rec" 2>/dev/null
    fi
  done
  [ -n "$matched" ] || exit 0
  rm -f -- "$own" 2>/dev/null
  seal_start_carried "$run"
}

seal_start_carried() {
  # $1 持ち越す run_id。このセッションに封印を作り、作れたか既にあれば利用者に知らせる（作れなければ失敗の 1 行）。0 で終える
  if seal_carry "$SEAL_SID" "$1"; then
    printf '{"systemMessage":"%s"}\n' "$SEAL_CLEAR_CARRIED"
    exit 0
  fi
  seal_start_failed "/clear の前のセッションの封印を持ち越せませんでした"
}

seal_end() {
  # SessionEnd: control/{sid}/seal.json → sealed-ended/{sid}.json。錨のあるセッションは、錨も sealed-ended/split/{sid}.json へ
  # （封印が残るときは残し、封印が無ければ消す）。端末の窓の写しとフックの python は消す
  local dir="$SEAL_BASE/control/$SEAL_SID" anchor="$SEAL_BASE/control/$SEAL_SID/split.json" moved= sealed= carry=
  if ! seal_absent "$anchor"; then
    seal_anchor_fields "$anchor"
    seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
  fi
  # LD-132: /clear で終わる、封印か窓のあったセッションは、封印を移す前に持ち越す run_id を読んでおく（持ち越しは移した後に行う）
  if seal_end_wants_carry; then
    carry=1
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
  if [ -n "$carry" ]; then
    seal_end_clear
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
  # 戻せなければ利用者に知らせる（seal_start_failed。LD-98 の (6)）。LD-132: clear は、/clear で終わった封印か窓のあるセッションの
  # 封印を、同じ作業フォルダの新しいセッションに持ち越す（seal_start_clear）
  local src="$SEAL_BASE/sealed-ended/$SEAL_SID.json" dir="$SEAL_BASE/control/$SEAL_SID"
  if [[ $SEAL_HEAD != *'"source"'*'"source"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SOURCE ]]; then
    case ${BASH_REMATCH[1]} in
      startup) exit 0 ;;
      clear) seal_start_clear ;;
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
