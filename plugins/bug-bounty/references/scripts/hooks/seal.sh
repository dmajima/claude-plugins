#!/usr/bin/env bash
# bug-bounty の封印のフック（SessionEnd・SessionStart。LD-87 の (3)(4)）
#   hooks.json の文字列が、記録があるときだけ特権モード（-p）の bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/seal.sh" <end|start>
#   end（SessionEnd）: そのセッションの封印 control/{sid}/seal.json を sealed-ended/{sid}.json へ移す（/clear で持ち越す end を除く。下）
#   start（SessionStart）: source が startup のときは何もしない。clear は持ち越しだけを確かめる。それ以外（resume・compact・未知の値・
#     欠落・空・鍵が 2 回）は、sealed-ended/{sid}.json があれば control/{sid}/seal.json に戻す（戻す側に倒す。LD-92 の (1)。再開した
#     診断のセッションは封印のまま）。session_id は、end も start も、先頭の鍵か、入力の中にちょうど 1 回ある鍵から取る（LD-132 の補いの
#     L-1 の (1)）
#   LD-132（/clear の持ち越し）とその補い（M-1・L-1〜L-4・I-1・I-5）:
#   - end の reason が clear（鍵が無い・2 回・形の違う値も clear として扱う）で、そのセッションに封印か窓の印があれば（持ち越す end）、処理の
#     最初に clear-handoff/ended/{sid}.json を書き、自分の封印は control に残す（古い session_id で来る呼び出しを封印のままにする。M-1 の (a)）
#   - start の source が clear なら、control に窓の印か封印があるときだけ clear-handoff/started/{sid}.json を書く（L-4）
#   - どちらも自分の記録を先に書いてから相手の記録を見て、同じ作業フォルダ（cwd の実体パス）か同じプロジェクト（transcript_path の最後の
#     projects の次の名前。会話の記録のフォルダで、cd の後の /clear でも前と新しいセッションで同じ。LD-132 の補い 4 の I-a）で 60 秒の内の組の
#     新しいセッションに、封印（control/{sid}/seal.json。run_id は前のセッションのもの。前の session_id を carried_from に入れる。I-5）を作る。
#     start で持ち越したら systemMessage で知らせる（封印を外す方法は書かない）
#   - ended の記録は、結んでも消さずに時間切れまで残す（guard.sh が、封印の無いセッションのサブエージェントの呼び出しを止めるのに使う。
#     M-1 の (b)・L-2）。走査では、時間の 2 倍（120 秒）より古い、読める通常のファイルの記録を消す
#   - 迷う形は封印する側: 作業フォルダかプロジェクトを決められない（プロジェクトの欄の無い古い形の記録を含む）・同じ作業フォルダで 2 つ以上・
#     control に窓の印か封印があるのに記録の置き場所を確かめられない（L-3 の (1)。過去の sealed-ended だけでは封印しない）。壊れた記録
#     （通常のファイルでない・リンク・読めない・時刻が無い）は一度は結び、結んだ後に clear-handoff/broken/ へ名前を変えて移す（L-3 の (2)）
#   - end で、自分の封印に carried_from があれば、そのセッションの control の封印を sealed-ended へ移す（前のセッションの end の移しを、
#     後継の終わりまで遅らせる。M-1 の (a)）。LD-132 の補い 2 の N-1: 前のセッションに「再開した印」（control/{sid}/resumed）があれば
#     移さない（再開して動いているセッションを封印の外にしない）。印は、SessionStart（resume・compact・未知の値・読めない source）が、
#     control か sealed-ended に自分の封印があるときに、戻す扱いより先に置き、そのセッション自身の SessionEnd が外す
# - LD-132 の補い 2 の N-2: 最初の外部の命令より前に、PATH から空と相対の項目を除く（seal_safe_env。作業ディレクトリに置かれた命令を
#   動かさない。項目が残らなければ /dev/null にして作業ディレクトリを探させない）。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS を使う
#   - session_id を決められない end は、reason が clear か読めない形で、control に窓の印か封印があれば、「分からない」の ended の記録を書く
#     （L-1 の (2)）。start の source が無い・2 回・形の違う値・未知の値のときは、戻す扱いの後に clear と同じく持ち越しも確かめる（L-1 の (3)）
# - 移すのはリンクでない通常のファイルだけ。基点から置き場所までのフォルダがリンクなら移さない。移し先に何かあれば移さない
#   （移せないときは封印が control に残る側に倒れる。end で移せなければ、そのセッションは封印のまま）
# - 終了コードは常に 0。標準エラーには失敗の 1 行だけ。標準出力は、start で封印を戻せなかったときか持ち越したときの
#   {"systemMessage": ...} の 1 行だけ（LD-98 の (6)・LD-132 の (3)。利用者に知らせる。解除の方法・命令は書かない）。ほかは何も出さない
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
# LD-132 の補い: 走査で消す記録の古さ（秒。時間の 2 倍。guard.sh の GUARD_CLEAR_KEEP_S と同じ。試験で一致を確かめる）
SEAL_CLEAR_KEEP_S=120
SEAL_RE_REASON='"reason"[[:space:]]*:[[:space:]]*"([a-z_]{1,32})"'
SEAL_RE_CWD='[{,][[:space:]]*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
# LD-132 の補い 4（I-a）: プロジェクトの鍵を取る入力の transcript_path（会話の記録のパス。逃がしの綴りのまま取り出す）
SEAL_RE_TRANSCRIPT='[{,][[:space:]]*"transcript_path"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
SEAL_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
SEAL_RE_AT='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.000Z$'
SEAL_RE_SID_NAME='^[A-Za-z0-9._-]{1,128}$'
SEAL_RE_REC_KEY='"cwd_key":"([^"\\]+)"'
# LD-132 の補い 4（I-a）: 記録のプロジェクトの鍵（欄の無い古い形の記録は ? として扱う。guard.sh の GUARD_RE_CLEAR_PROJ と同じ）
SEAL_RE_REC_PROJ='"project_key":"([^"\\]+)"'
SEAL_RE_REC_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_RE_REC_SID='"session_id":"([A-Za-z0-9._-]{1,128})"'
# I-5: 持ち越した封印の前の session_id（bb.seal/1 の任意の欄）
SEAL_RE_CARRIED='"carried_from":"([A-Za-z0-9._-]{1,128})"'
# I-1: 持ち越す元の run_id が分からないときの封印の run_id（どの実行にも当たらない形）。フックは封印のモードでこの run_id の B31 の形を通すが、
# bb.sh がその実行を見つけられずに止める。持ち越した前の実行の run_id の B31 は、新しいセッションからも通る（前の実行を閉じる正しい経路）
SEAL_CLEAR_RUN_UNKNOWN='r00000000T000000Z-00000000'
# L-1 の (2): session_id を決められない end の「分からない」の ended の記録の名前の頭（session_id の形に無い + で始め、ended/*.json の
# 走査に掛かり、session_id の名前の記録とぶつからない）
SEAL_CLEAR_UNKNOWN_HEAD='+unknown'
# LD-132 の補い 2 の N-1: 再開した印の名前（control/{sid}/ の下。在るだけで印。種類・中身によらない。hooks.json の一段目の走査には掛からない）
SEAL_RESUMED_NAME=resumed
# N-2: PATH から項目がすべて除かれたときの値（空の PATH は作業ディレクトリを探すので使わない）
SEAL_PATH_NONE=/dev/null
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
# LD-132: 今の時刻（秒。読めなければ空）・入力の作業フォルダの綴り（決められなければ ?）・読んだ記録の欄・持ち越す run_id。
# LD-132 の補い 4（I-a）: 入力と読んだ記録のプロジェクトの鍵（決められなければ ?）
SEAL_NOW=
SEAL_KEY='?'
SEAL_PROJ='?'
SEAL_R_KEY='?'
SEAL_R_PROJ='?'
SEAL_R_EPOCH=
SEAL_R_RUN=
SEAL_CARRY_RUN=
# LD-132 の補い: 読んだ記録の session_id と壊れた印（L-3 の (2)）・start で結んだか（SEAL_HIT）と持ち越す前の session_id（I-5）・
# 自分の started の記録を書いたか・走査で集めた古い記録（消す）と壊れた記録（broken へ移す）
SEAL_R_SID=
SEAL_R_BROKEN=
SEAL_HIT=
SEAL_CARRY_FROM=
SEAL_OWN_STARTED=
SEAL_OLD=()
SEAL_BROKEN=()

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
  # ファイルシステムで触れない。guard.sh の guard_safe_path --recorded と同じ。外部の命令を起動しない）。空の引数は使わない。
  # LD-132 の補い 2 の N-2: seal_main が引数なしで最初に呼ぶ（空・相対の項目だけを除く）。項目が残らなければ SEAL_PATH_NONE にする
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
  # N-2: 項目が残らなければ、作業ディレクトリを探さない値にする（空の PATH は作業ディレクトリを探す）
  [ -n "$out" ] || out=$SEAL_PATH_NONE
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
  # 今の時刻（秒）を SEAL_NOW に入れる（読めなければ空。空の時刻は、どの記録とも時間の内として結ぶ〔封印する側〕）。N-2: bash 5 以降は
  # 組み込みの EPOCHSECONDS（環境の値と代入で上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ date を起動する
  # （bash 3.2・4 の EPOCHSECONDS はただの変数で、環境から入り得るので読まない）
  SEAL_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && SEAL_NOW=${EPOCHSECONDS:-}
  if ! [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]]; then
    SEAL_NOW=$(date -u +%s 2>/dev/null) || SEAL_NOW=
    [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]] || SEAL_NOW=
  fi
}

seal_cwd_key() {
  # LD-132 の (2): 入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す）を、実体パスにして区切りを / にそろえた
  # 綴りを SEAL_KEY に入れる（MSYS の実体パスは組み込みの pwd -W の Windows の綴り〔/tmp などの mount の表の綴り・/c/ の綴り・junction を
  # 同じフォルダで 1 つにそろえる〕。実体パスに解けない綴りの /c/ はドライブ文字の綴りにそろえる。大文字小文字は比べるときにそろえる
  # 〔seal_same_key〕）。決められない（鍵が無い・2 回・ほかの逃がし・絶対パスでない・" か制御文字を含む）ときは ?（どの作業フォルダとも
  # 結ぶ。封印する側）。区切り 2 つで始まる綴り（ネットワークの場所）は実体パスに解かずに綴りのまま使う（フックから接続を起こさない）。
  # guard.sh の guard_clear_key と同じ規則（試験で一致を確かめる）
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
      case ${OSTYPE:-} in
        msys*) real=$(cd -P -- "$value" 2>/dev/null && pwd -W) || real= ;;
        *) real=$(cd -P -- "$value" 2>/dev/null && pwd -P) || real= ;;
      esac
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

seal_project_key() {
  # LD-132 の補い 4（I-a）: 入力の transcript_path（ちょうど 1 回ある鍵の文字列の値。逃がしは seal_cwd_key と同じく \\ と \/ だけを戻す）の
  # 区切りを / にそろえ、最後の /projects/ の次の名前（次の / まで）を SEAL_PROJ に入れる（プロジェクトの鍵。会話の記録のフォルダの名前で、
  # Claude Code が起動した作業フォルダから作るので、cd の後の /clear でも前と新しいセッションで同じ。サブエージェントの記録の綴り
  # 〔<名前>/<sid>/subagents/agent-*.jsonl〕でも同じ名前になる）。決められない（鍵が無い・2 回・ほかの逃がし・/projects/ が無い・名前の後に
  # / が無い・名前が空・" か制御文字を含む）ときは ?（どのプロジェクトとも結ぶ。封印する側）。実体パスには解かない（綴りだけ。外部の命令を
  # 起動しない）。大文字小文字は比べるときにそろえる（seal_same_key）。guard.sh の guard_clear_project と同じ規則（試験で一致を確かめる）
  local value s=$'\001' rest
  SEAL_PROJ='?'
  case $SEAL_HEAD in
    *'"transcript_path"'*'"transcript_path"'*) return 0 ;;
    *'"transcript_path"'*) ;;
    *) return 0 ;;
  esac
  [[ $SEAL_HEAD =~ $SEAL_RE_TRANSCRIPT ]] || return 0
  value=${BASH_REMATCH[1]}
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 0 ;;
  esac
  value=${value//$s/\\}
  value=${value//\\//}
  case $value in
    */projects/*) ;;
    *) return 0 ;;
  esac
  rest=${value##*/projects/}
  case $rest in
    */*) ;;
    *) return 0 ;;
  esac
  value=${rest%%/*}
  case $value in
    '' | *\"* | *[[:cntrl:]]*) return 0 ;;
  esac
  SEAL_PROJ=$value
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

seal_same_place() {
  # LD-132 の補い 4（I-a）: 入力（SEAL_KEY・SEAL_PROJ）と読んだ記録（SEAL_R_KEY・SEAL_R_PROJ）を結ぶなら 0。作業フォルダの鍵が同じか、
  # プロジェクトの鍵が同じなら結ぶ（どちらの鍵も、片方が ? なら同じとみなす。封印する側）。cd の後の /clear は、SessionEnd の cwd が移った先で
  # SessionStart の cwd が元のフォルダになるので、作業フォルダの鍵では結べず、プロジェクトの鍵で結ぶ。guard.sh の guard_clear_handoff と
  # 同じ規則
  seal_same_key "$SEAL_KEY" "$SEAL_R_KEY" || seal_same_key "$SEAL_PROJ" "$SEAL_R_PROJ"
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

seal_old() {
  # $1 記録の時刻（秒。空は読めない）。LD-132 の補い: 今（SEAL_NOW）との差が SEAL_CLEAR_KEEP_S 秒（時間の 2 倍）を超えれば 0（走査で消す。
  # 時計が戻って先の時刻になった記録も、同じ差で消す）。どちらかが読めなければ 1（消さない）
  local d
  if [ -z "$1" ] || [ -z "$SEAL_NOW" ]; then
    return 1
  fi
  d=$((SEAL_NOW - $1))
  [ "$d" -lt 0 ] && d=$((0 - d))
  [ "$d" -gt "$SEAL_CLEAR_KEEP_S" ]
}

seal_record() {
  # $1 記録のファイル。作業フォルダの綴り・時刻・run_id・session_id を SEAL_R_KEY・SEAL_R_EPOCH・SEAL_R_RUN・SEAL_R_SID に、プロジェクトの鍵
  # （LD-132 の補い 4 の I-a）を SEAL_R_PROJ に入れる。欠けた欄は分からない形（? と空。プロジェクトの欄の無い古い形の記録は ?）にする（どの組
  # とも結ぶ。封印する側）。L-3 の (2): リンク・通常のファイルでない・読めない・時刻の無い記録は SEAL_R_BROKEN を 1 にする（一度は結び、
  # 結んだ後に broken へ移す）
  local content=
  SEAL_R_KEY='?'
  SEAL_R_PROJ='?'
  SEAL_R_EPOCH=
  SEAL_R_RUN=
  SEAL_R_SID=
  SEAL_R_BROKEN=
  if [ -L "$1" ] || [ ! -f "$1" ]; then
    SEAL_R_BROKEN=1
    return 0
  fi
  IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$1"
  if [[ $content =~ $SEAL_RE_REC_KEY ]]; then
    SEAL_R_KEY=${BASH_REMATCH[1]}
  fi
  if [[ $content =~ $SEAL_RE_REC_PROJ ]]; then
    SEAL_R_PROJ=${BASH_REMATCH[1]}
  fi
  if [[ $content =~ $SEAL_RE_REC_EPOCH ]]; then
    SEAL_R_EPOCH=${BASH_REMATCH[1]}
  else
    SEAL_R_BROKEN=1
  fi
  if [[ $content =~ $SEAL_RE_RUN ]]; then
    SEAL_R_RUN=${BASH_REMATCH[1]}
  fi
  if [[ $content =~ $SEAL_RE_REC_SID ]]; then
    SEAL_R_SID=${BASH_REMATCH[1]}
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
  # $1 新しいセッションの session_id  $2 持ち越す run_id（空なら SEAL_CLEAR_RUN_UNKNOWN）  [$3 前のセッションの session_id]。LD-132 の (1):
  # そのセッションの封印 control/{sid}/seal.json を、今の封印と同じ形（bb.seal/1）で作る。I-5: $3 が session_id の形で、「.」で始まらず、$1 と
  # 違えば、任意の欄 carried_from に入れる（後継の end が前のセッションの封印を移すのに使う）。既にあれば何もしない。作れたか既にあれば 0
  local dir="$SEAL_BASE/control/$1" run=${2:-$SEAL_CLEAR_RUN_UNKNOWN} from=${3:-} at field=
  [[ $1 =~ $SEAL_RE_SID_NAME ]] || return 1
  case $1 in
    .*) return 1 ;;
  esac
  if [ -n "$from" ] && [[ $from =~ $SEAL_RE_SID_NAME ]] && [ "$from" != "$1" ]; then
    case $from in
      .*) ;;
      *) field="\"carried_from\":\"$from\"," ;;
    esac
  fi
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_make_dir "$SEAL_BASE/control" || ! seal_make_dir "$dir"; then
    return 1
  fi
  seal_absent "$dir/seal.json" || return 0
  at=$(date -u +%Y-%m-%dT%H:%M:%S.000Z 2>/dev/null) || at=
  [[ $at =~ $SEAL_RE_AT ]] || at='1970-01-01T00:00:00.000Z'
  seal_write_record "$dir/seal.json" "{$field\"created_at\":\"$at\",\"run_id\":\"$run\",\"schema\":\"bb.seal/1\",\"session_id\":\"$1\"}"
}

seal_clear_dirs() {
  # 持ち越しの記録の置き場所（clear-handoff/ended・started。リンクでないフォルダ）を確かめて作る。確かめられたら 0
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR"
  seal_plain_dir "$SEAL_BASE" && seal_make_dir "$dir" && seal_make_dir "$dir/ended" && seal_make_dir "$dir/started"
}

seal_reason_clear() {
  # SessionEnd の reason が clear なら 0（鍵が無い・2 回・形の違う値も clear として扱う。封印する側）
  if [[ $SEAL_HEAD != *'"reason"'*'"reason"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_REASON ]] && [ "${BASH_REMATCH[1]}" != clear ]; then
    return 1
  fi
  return 0
}

seal_control_live() {
  # LD-132 の補い（L-3 の (1)・L-4）: control に窓の印か封印が（どのセッションのものでも。壊れていても）あれば 0。過去の sealed-ended だけ
  # では 1
  local m
  for m in "$SEAL_BASE"/control/*/seal.json "$SEAL_BASE"/control/*/window.json; do
    if [ -e "$m" ] || [ -L "$m" ]; then
      return 0
    fi
  done
  return 1
}

seal_clear_tidy() {
  # $1 記録の種類（ended か started。broken へ移すときの名前の頭）。LD-132 の補い: 走査で集めた古い記録と使い終えた started の記録
  # （SEAL_OLD。読めるリンクでない通常のファイル）を 1 回の rm で消し（L-4・M-1 の (b)）、壊れた記録（SEAL_BROKEN）を clear-handoff/broken/
  # へ名前を変えて移す（L-3 の (2)。移せなければ標準エラーの 1 行）。封印を作った後に呼ぶ（封印を失わない順）
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR" rec dst i=0
  if [ "${#SEAL_OLD[@]}" -gt 0 ]; then
    rm -f -- "${SEAL_OLD[@]}" 2>/dev/null
  fi
  SEAL_OLD=()
  [ "${#SEAL_BROKEN[@]}" -gt 0 ] || return 0
  if ! seal_make_dir "$dir/broken"; then
    seal_note "/clear の持ち越しの壊れた記録を脇へ移せません"
    SEAL_BROKEN=()
    return 0
  fi
  for rec in "${SEAL_BROKEN[@]}"; do
    i=$((i + 1))
    dst="$dir/broken/$1.${rec##*/}.${SEAL_NOW:-0}.$$.$i"
    if ! seal_absent "$dst" || ! mv -f -- "$rec" "$dst" 2>/dev/null; then
      seal_note "/clear の持ち越しの壊れた記録を脇へ移せません"
    fi
  done
  SEAL_BROKEN=()
  return 0
}

seal_end_wants_carry() {
  # LD-132 の (1): SessionEnd の reason が clear（鍵が無い・2 回・形の違う値も、clear として扱う。封印する側）で、このセッションに封印か
  # 窓の印があった（壊れていても）なら 0。持ち越す run_id（封印か窓の印の run_id。読めなければ空）を SEAL_CARRY_RUN に入れる
  local dir="$SEAL_BASE/control/$SEAL_SID" file content
  SEAL_CARRY_RUN=
  seal_reason_clear || return 1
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
  # LD-132 の (1)(2) と補い: /clear で終わる、封印か窓のあったセッション（SEAL_SID が空なら、session_id を決められない end の「分からない」の
  # 記録。L-1 の (2)）。先に clear-handoff/ended/ に自分の記録を書いてから、同じ作業フォルダか同じプロジェクト（seal_same_place。LD-132 の
  # 補い 4 の I-a）で時間の内の clear-handoff/started/*.json（先に始まった新しいセッション）に封印を持ち越す（前の session_id を carried_from に。
  # 結んだ started の記録は消す）。自分の ended の記録は結んでも消さずに時間切れまで残す（後から始まる新しいセッションと guard.sh が使う。
  # M-1 の (b)・L-2）。走査では、時間の 2 倍より古い記録を消し（L-4）、壊れた記録は一度結んでから broken へ移す（L-3 の (2)）
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR" rec sid name="$SEAL_SID.json" field="\"$SEAL_SID\""
  SEAL_OLD=()
  SEAL_BROKEN=()
  seal_now
  seal_cwd_key
  seal_project_key
  if ! seal_clear_dirs; then
    seal_note "/clear の持ち越しの記録の置き場所を確かめられません（新しいセッションに封印が掛からないことがあります）"
    return 0
  fi
  if [ -z "$SEAL_SID" ]; then
    name="$SEAL_CLEAR_UNKNOWN_HEAD.${SEAL_NOW:-0}.$$.$RANDOM.json"
    field=null
  fi
  seal_write_record "$dir/ended/$name" "{\"cwd_key\":\"$SEAL_KEY\",\"epoch\":${SEAL_NOW:-null},\"project_key\":\"$SEAL_PROJ\",\"run_id\":\"${SEAL_CARRY_RUN:-$SEAL_CLEAR_RUN_UNKNOWN}\",\"schema\":\"bb.clear-ended/1\",\"session_id\":$field}" ||
    seal_note "/clear の持ち越しの記録を書けません（新しいセッションに封印が掛からないことがあります）"
  for rec in "$dir"/started/*.json; do
    seal_absent "$rec" && continue
    sid=${rec##*/}
    sid=${sid%.json}
    [ "$sid" = "$SEAL_SID" ] && continue
    seal_record "$rec"
    if [ -n "$SEAL_R_BROKEN" ]; then
      # 走査の間に消えた記録は見ない。壊れた記録は一度は結ぶ（封印する側）
      seal_absent "$rec" && continue
      seal_carry "$sid" "$SEAL_CARRY_RUN" "$SEAL_SID" || seal_note "新しいセッションに封印を持ち越せませんでした"
      SEAL_BROKEN[${#SEAL_BROKEN[@]}]=$rec
      continue
    fi
    if seal_old "$SEAL_R_EPOCH"; then
      SEAL_OLD[${#SEAL_OLD[@]}]=$rec
      continue
    fi
    if seal_same_place && seal_recent "$SEAL_R_EPOCH"; then
      if seal_carry "$sid" "$SEAL_CARRY_RUN" "$SEAL_SID"; then
        SEAL_OLD[${#SEAL_OLD[@]}]=$rec
      else
        seal_note "新しいセッションに封印を持ち越せませんでした"
      fi
    fi
  done
  seal_clear_tidy started
  return 0
}

seal_end_unknown() {
  # L-1 の (2): session_id を決められない SessionEnd。reason が clear か読めない形で、control に窓の印か封印が（どのセッションのものでも）
  # あれば、「分からない」の ended の記録（名前は SEAL_CLEAR_UNKNOWN_HEAD で始まる。run_id は SEAL_CLEAR_RUN_UNKNOWN）を書き、先に始まった
  # 新しいセッションにも封印を持ち越す（結ぶ側）
  seal_reason_clear || return 0
  seal_control_live || return 0
  SEAL_CARRY_RUN=
  seal_end_clear
}

seal_end_release() {
  # M-1 の (a)・I-5: 自分の封印（リンクでない通常のファイルで、自分の session_id のもの）に carried_from があれば、そのセッションの control の
  # 封印を sealed-ended/{前の sid}.json へ移す（前のセッションの end が残した封印を、後継の end で移す）。前の session_id の形・自分と同じで
  # ない・置き場所がリンクでないフォルダ・封印がリンクでない通常のファイル・中の session_id がその名前と同じ・移し先が無い・前のセッションに
  # 錨が無い、のときだけ移す。移せないときは残す（止める側。手動の削除の対象）。
  # LD-132 の補い 2 の N-1: 前のセッションに再開した印（control/{前の sid}/resumed。リンク・通常のファイルでない・読めない形を含む。在るだけで
  # 印）があれば、そのセッションは再開して動いているので移さない（片付けは、相手が今動いていないと分かるときだけ）。移した直後にもう一度印を
  # 見て、相手の SessionStart が同時に印を付けていたら、封印を control に戻す（相手の SessionStart は印を付けてから戻す扱いをするので、どちらの
  # 順でも封印は control に残る）
  local own="$SEAL_BASE/control/$SEAL_SID/seal.json" content= prev src dst
  if [ -L "$own" ] || [ ! -f "$own" ]; then
    return 0
  fi
  IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$own"
  [[ $content == *"\"session_id\":\"$SEAL_SID\""* ]] || return 0
  [[ $content =~ $SEAL_RE_CARRIED ]] || return 0
  prev=${BASH_REMATCH[1]}
  case $prev in
    .*) return 0 ;;
  esac
  [ "$prev" != "$SEAL_SID" ] || return 0
  src="$SEAL_BASE/control/$prev/seal.json"
  dst="$SEAL_BASE/sealed-ended/$prev.json"
  seal_absent "$src" && return 0
  seal_absent "$SEAL_BASE/control/$prev/$SEAL_RESUMED_NAME" || return 0
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$SEAL_BASE/control/$prev" ||
    ! seal_absent "$SEAL_BASE/control/$prev/split.json" || ! seal_make_dir "$SEAL_BASE/sealed-ended"; then
    seal_note "/clear の前のセッションの封印の置き場所を確かめられないので、その封印を移しません（封印のままです）"
    return 0
  fi
  content=
  if [ -f "$src" ] && [ ! -L "$src" ]; then
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$src"
  fi
  if [[ $content != *"\"session_id\":\"$prev\""* ]] || ! seal_move "$src" "$dst"; then
    seal_note "/clear の前のセッションの封印を移せませんでした（封印のままです）"
    return 0
  fi
  if ! seal_absent "$SEAL_BASE/control/$prev/$SEAL_RESUMED_NAME" && seal_absent "$src"; then
    seal_move "$dst" "$src" || seal_note "再開した /clear の前のセッションの封印を戻せませんでした"
  fi
  return 0
}

seal_mark_resumed() {
  # LD-132 の補い 2 の N-1: SessionStart（resume・compact・未知の値・読めない source）のセッションに、control か sealed-ended に自分の封印が
  # あれば、再開した印 control/{sid}/resumed を置く（既に何かあれば何もしない）。後継の end の carried_from の片付けは、印のあるセッションの
  # 封印を移さない。置けなければ標準エラーの 1 行
  local dir="$SEAL_BASE/control/$SEAL_SID" mark="$SEAL_BASE/control/$SEAL_SID/$SEAL_RESUMED_NAME"
  if seal_absent "$dir/seal.json" && seal_absent "$SEAL_BASE/sealed-ended/$SEAL_SID.json"; then
    return 0
  fi
  seal_absent "$mark" || return 0
  seal_now
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_make_dir "$SEAL_BASE/control" || ! seal_make_dir "$dir" ||
    ! seal_write_record "$mark" "{\"epoch\":${SEAL_NOW:-null},\"schema\":\"bb.seal-resumed/1\",\"session_id\":\"$SEAL_SID\"}"; then
    seal_note "再開したセッションの印を置けません（/clear の後のセッションの終わりに、このセッションの封印が外れることがあります）"
  fi
  return 0
}

seal_end_unmark() {
  # LD-132 の補い 2 の N-1: このセッション自身の SessionEnd で、再開した印を外す（このセッションは終わった。/clear で持ち越す end の封印は、
  # 後継の終わりで片付けられる）。置き場所がリンクでないフォルダのときだけ触れ、リンクならリンクだけを消す。フォルダの印は消さない（標準
  # エラーの 1 行。印が残る間、このセッションの封印は後継の片付けから外れる〔止める側〕）
  local dir="$SEAL_BASE/control/$SEAL_SID"
  seal_absent "$dir/$SEAL_RESUMED_NAME" && return 0
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir" ||
    ! seal_remove_file "$dir/$SEAL_RESUMED_NAME"; then
    seal_note "再開したセッションの印を外せませんでした"
  fi
  return 0
}

seal_start_clear() {
  # LD-132 の (1)(2)(3) と補い: SessionStart の source が clear（L-1 の (3): 無い・2 回・形の違う値・未知の値も）。control に窓の印か封印が
  # あるときだけ、先に clear-handoff/started/{sid}.json を書いてから（L-4）、同じ作業フォルダか同じプロジェクト（seal_same_place。LD-132 の
  # 補い 4 の I-a）で時間の内の clear-handoff/ended/*.json（/clear で終わった、封印か窓のあったセッション）を探す。結べば SEAL_HIT を 1 に
  # し、持ち越す run_id と前の session_id を SEAL_CARRY_RUN・SEAL_CARRY_FROM に入れる（結んだ記録のうち、名前と中の session_id が合うもの、
  # その中でも control に封印が残っているセッションのもの〔carried_from は後継の end がその封印を移すのに使う〕を先に選び、同じ順位なら時刻の
  # 最も近いもの）。ended の記録は消さない（M-1 の (b)・L-2）。壊れた記録は結び（L-3 の (2)）、古い記録と、結んだときの自分の started の
  # 記録は、封印を作った後の seal_clear_tidy が片付ける。記録の置き場所を確かめられないときは、control に窓の印か封印があるときだけ封印する
  # 側（L-3 の (1)）。結ばなければ started の記録を残す（後から来る SessionEnd が結ぶ）
  local dir="$SEAL_BASE/$SEAL_CLEAR_DIR" own="$SEAL_BASE/$SEAL_CLEAR_DIR/started/$SEAL_SID.json" rec name live= best= d rank
  SEAL_HIT=
  SEAL_CARRY_RUN=
  SEAL_CARRY_FROM=
  SEAL_OWN_STARTED=
  SEAL_OLD=()
  SEAL_BROKEN=()
  seal_now
  seal_cwd_key
  seal_project_key
  seal_control_live && live=1
  if ! seal_clear_dirs; then
    if [ -n "$live" ]; then
      seal_note "/clear の持ち越しの記録の置き場所を確かめられないので、このセッションを封印します"
      SEAL_HIT=1
    fi
    return 0
  fi
  if [ -n "$live" ]; then
    if seal_write_record "$own" "{\"cwd_key\":\"$SEAL_KEY\",\"epoch\":${SEAL_NOW:-null},\"project_key\":\"$SEAL_PROJ\",\"schema\":\"bb.clear-started/1\",\"session_id\":\"$SEAL_SID\"}"; then
      SEAL_OWN_STARTED=1
    else
      seal_note "/clear の持ち越しの記録を書けません"
    fi
  fi
  for rec in "$dir"/ended/*.json; do
    seal_absent "$rec" && continue
    name=${rec##*/}
    [ "$name" = "$SEAL_SID.json" ] && continue
    seal_record "$rec"
    if [ -n "$SEAL_R_BROKEN" ]; then
      # 走査の間に消えた記録は見ない。壊れた記録は一度は結ぶ（封印する側）
      seal_absent "$rec" && continue
      SEAL_HIT=1
      SEAL_BROKEN[${#SEAL_BROKEN[@]}]=$rec
      continue
    fi
    if seal_old "$SEAL_R_EPOCH"; then
      SEAL_OLD[${#SEAL_OLD[@]}]=$rec
      continue
    fi
    if seal_same_place && seal_recent "$SEAL_R_EPOCH"; then
      SEAL_HIT=1
      name=${name%.json}
      # 順位: 0 は control に封印が残るセッション、1 はほかの session_id の記録、2 は session_id の分からない記録
      rank=2
      if [ -n "$SEAL_R_SID" ] && [ "$SEAL_R_SID" = "$name" ]; then
        rank=1
        seal_absent "$SEAL_BASE/control/$name/seal.json" || rank=0
      fi
      d=0
      if [ -n "$SEAL_NOW" ]; then
        d=$((SEAL_NOW - SEAL_R_EPOCH))
        [ "$d" -lt 0 ] && d=$((0 - d))
      fi
      d=$((rank * 1000000000000 + d))
      if [ -z "$best" ] || [ "$d" -lt "$best" ]; then
        best=$d
        SEAL_CARRY_RUN=
        [ "$SEAL_R_RUN" != "$SEAL_CLEAR_RUN_UNKNOWN" ] && SEAL_CARRY_RUN=$SEAL_R_RUN
        SEAL_CARRY_FROM=
        [ "$rank" -lt 2 ] && SEAL_CARRY_FROM=$name
      fi
    fi
  done
  if [ -n "$SEAL_HIT" ] && [ -n "$SEAL_OWN_STARTED" ]; then
    SEAL_OLD[${#SEAL_OLD[@]}]=$own
  fi
  return 0
}

seal_end() {
  # SessionEnd: control/{sid}/seal.json → sealed-ended/{sid}.json。錨のあるセッションは、錨も sealed-ended/split/{sid}.json へ
  # （封印が残るときは残し、封印が無ければ消す）。端末の窓の写しとフックの python は消す。
  # M-1 の (a)（LD-132 の補い）: 持ち越す end（reason が clear で、封印か窓の印があった）は、外部の命令の前の環境の扱い（錨のあるときの
  # seal_safe_env。組み込みだけ）の直後、封印と錨の扱いより前に ended の記録を書き、自分の封印を control に残す（/clear の後も古い
  # session_id で来る呼び出しを封印のままにする。後継の end が carried_from で移す）。I-5: 自分の封印に carried_from があれば、前のセッションの
  # control の封印を移す（自分の封印を移す前に読む）
  local dir="$SEAL_BASE/control/$SEAL_SID" anchor="$SEAL_BASE/control/$SEAL_SID/split.json" moved= sealed= carry=
  if ! seal_absent "$anchor"; then
    seal_anchor_fields "$anchor"
    seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
  fi
  if seal_end_wants_carry; then
    carry=1
    seal_end_clear
  fi
  seal_end_release
  if ! seal_absent "$dir/seal.json"; then
    sealed=1
    if [ -n "$carry" ]; then
      # 持ち越す end は移さない（このセッションは封印のまま）
      :
    elif ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir" ||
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
  # N-1: このセッションの再開した印を外す（封印を移した後。持ち越す end は封印を残し、印だけを外す）
  seal_end_unmark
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
  # $1 標準エラーの 1 行（空なら出さない）。LD-98 の (6): 封印を戻せなかったこと（持ち越せなかったこと）を、標準出力の
  # {"systemMessage": ...} の 1 行で利用者に知らせる
  [ -z "$1" ] || seal_note "$1"
  printf '{"systemMessage":"%s"}\n' "$SEAL_START_FAILED"
  exit 0
}

seal_start_anchor_env() {
  # 錨のあったセッション（sealed-ended/split/{sid}.json か control/{sid}/split.json）: 外部の命令（mv・mkdir）を起動する前に、PATH から
  # W（錨の base の上）と錨の skip_paths の下の項目を除く（INV-S2）。N-1 の再開した印を置く前に呼ぶ
  local anchor="$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"
  if seal_absent "$anchor"; then
    anchor="$SEAL_BASE/control/$SEAL_SID/split.json"
    seal_absent "$anchor" && return 0
  fi
  seal_anchor_fields "$anchor"
  seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
}

seal_start_restore() {
  # sealed-ended/{sid}.json → control/{sid}/seal.json（control に封印があれば移さない）と、同じ sid の錨を戻す（seal_start_split）。戻すものが
  # 無い・戻せたら 0。戻せなければ標準エラーの 1 行を出して 1（利用者への知らせは呼び手が出す）
  local src="$SEAL_BASE/sealed-ended/$SEAL_SID.json" dir="$SEAL_BASE/control/$SEAL_SID"
  if seal_absent "$src"; then
    return 0
  fi
  if ! seal_absent "$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"; then
    # 錨のあったセッション: 外部の命令（mv・mkdir）を起動する前に、PATH から相対の項目と W の下の項目を除く（INV-S2）
    seal_anchor_fields "$SEAL_BASE/sealed-ended/split/$SEAL_SID.json"
    seal_safe_env "${SEAL_A_BASE%/.claude/.local/plugins/bug-bounty}" "${SEAL_A_SKIPS[@]}"
  fi
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/sealed-ended" || ! seal_make_dir "$SEAL_BASE/control" ||
    ! seal_make_dir "$dir"; then
    seal_note "封印の置き場所を確かめられないので、封印を戻せません"
    return 1
  fi
  if seal_absent "$dir/seal.json"; then
    if ! seal_move "$src" "$dir/seal.json"; then
      seal_note "封印を戻せませんでした"
      return 1
    fi
  fi
  seal_start_split
  return 0
}

seal_start() {
  # SessionStart: source が startup なら何もしない（新しい session_id のセッション）。resume・compact は sealed-ended/{sid}.json →
  # control/{sid}/seal.json（LD-92 の (1)）。LD-132: clear は、/clear で終わった封印か窓のあるセッションの封印を、同じ作業フォルダの
  # 新しいセッションに持ち越す（seal_start_clear）。L-1 の (3): source が無い・2 回・形の違う値・未知の値は、戻す扱いの後に clear と同じく
  # 持ち越しも確かめる（戻す扱いを先にして、どちらの失敗でも先に終えずに、封印を失わない順にする）。持ち越したら SEAL_CLEAR_CARRIED を、
  # 戻せなかった・持ち越せなかったら SEAL_START_FAILED を知らせる（どちらか 1 行。LD-98 の (6)）。古い記録と壊れた記録は、封印を作った後に
  # 片付ける。LD-132 の補い 2 の N-1: clear のほか（resume・compact・未知の値・読めない source）は、戻す扱いより先に再開した印を置き
  # （後継の end の片付けと同時でも封印を失わない順）、持ち越して封印を作ったときも印を置く
  local kind=other failed=
  if [[ $SEAL_HEAD != *'"source"'*'"source"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SOURCE ]]; then
    case ${BASH_REMATCH[1]} in
      startup) exit 0 ;;
      clear) kind=clear ;;
      resume | compact) kind=same ;;
    esac
  fi
  if [ "$kind" != clear ]; then
    seal_start_anchor_env
    seal_mark_resumed
    seal_start_restore || failed=1
    if [ "$kind" = same ]; then
      [ -z "$failed" ] || seal_start_failed ""
      exit 0
    fi
  fi
  seal_start_clear
  if [ -n "$SEAL_HIT" ]; then
    if seal_carry "$SEAL_SID" "$SEAL_CARRY_RUN" "$SEAL_CARRY_FROM"; then
      [ "$kind" = clear ] || seal_mark_resumed
      seal_clear_tidy ended
      printf '{"systemMessage":"%s"}\n' "$SEAL_CLEAR_CARRIED"
      exit 0
    fi
    seal_clear_tidy ended
    seal_start_failed "/clear の前のセッションの封印を持ち越せませんでした"
  fi
  seal_clear_tidy ended
  [ -z "$failed" ] || seal_start_failed ""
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
  # LD-132 の補い 2 の N-2: 最初の外部の命令より前に、PATH から空と相対の項目を除き、cwd を基点にする（作業ディレクトリ〔対象のリポジトリの
  # こともある〕に置かれた date・mkdir・mv・rm を動かさない）
  seal_safe_env
  # session_id は先頭の鍵か、鍵の順に頼らずに入力の中にちょうど 1 回ある鍵から取る（L-1 の (1)。end も start と同じ）。「.」で始まる値は
  # 使わない
  SEAL_SID=
  if [[ $SEAL_HEAD =~ $SEAL_RE_SID ]]; then
    SEAL_SID=${BASH_REMATCH[1]}
  elif [[ $SEAL_HEAD != *'"session_id"'*'"session_id"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SID_ANY ]]; then
    SEAL_SID=${BASH_REMATCH[1]}
  fi
  case $SEAL_SID in
    .*) SEAL_SID= ;;
  esac
  if [ -z "$SEAL_SID" ]; then
    # L-1 の (2): session_id を決められない end は「分からない」の記録を確かめる（start は封印を作る先が無いので何もしない）
    if [ "$event" = end ]; then
      seal_end_unknown
    fi
    exit 0
  fi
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
