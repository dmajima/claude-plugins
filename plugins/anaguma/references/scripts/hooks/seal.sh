#!/usr/bin/env bash
# 本プラグインの封印のフック（SessionEnd・SessionStart）と、残った封印を外す利用者の命令（release）
#   hooks.json の文字列が、記録があるときだけ特権モード（-p）の bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/seal.sh" <end|start>
#   end（SessionEnd）: そのセッションの封印 control/{sid}/seal.json を sealed-ended/{sid}.json へ移す（/clear で持ち越す end を除く。下）。
#     SessionEnd のフックは Claude Code が全体に短い時間の予算（既定 1.5 秒。hooks.json の timeout では上がらない）を当てて取り消すので、
#     要の動き（自分の封印を 1 回の名前の変えで移す・/clear なら持ち越しの記録を書く）を最初に行う（seal_end）
#   start（SessionStart）: どの source でも、先に残った記録を片づける（seal_tidy。期限切れの診断区間の印・期限切れの pending・時間の 2 倍より
#     古い読める持ち越しの記録。封印・sealed-ended・読めない記録は消さない）。source が startup のときは、片づけの後に、ほかのセッションの
#     封印が残っていれば利用者に 1 行で知らせる（seal_leftover_notice）だけ。clear は持ち越しだけを確かめる。それ以外（resume・compact・
#     未知の値・欠落・空・鍵が 2 回）は、sealed-ended/{sid}.json があれば control/{sid}/seal.json に戻す（戻す側に倒す。再開した
#     診断のセッションは封印のまま）。session_id は、end も start も、先頭の鍵か、入力の中にちょうど 1 回ある鍵から取る
#   release（利用者が Claude Code の外の端末で打つ。フックからは起動しない）:
#     bash "<プラグイン>/references/scripts/hooks/seal.sh" release
#     残った記録を片づけ、残った封印の一覧（session_id・封印を置いた時刻・実行の ID・作業フォルダ・対象）を見せ、封印ごとに yes の入力を
#     受けたものだけを SessionEnd と同じ扱い（sealed-ended/{sid}.json へ移す。再開したセッションには SessionStart が掛け直す）にする。
#     診断区間の印のあるセッションは外さない。標準入力と標準出力が端末でないとき・Claude Code の中から起動されたとき（CLAUDECODE が
#     ある）は、一覧だけを出して何も変えない（終了コード 2。モデルの Bash の道具からは確かめを受け付けない。封印したセッションの Bash は
#     フックが止める）。壊れた封印（リンク・通常のファイルでない・読めない・別のセッションの中身）とリンクのセッションのフォルダは、
#     sealed-ended/broken/ へ名前を変えて移し（中身には触れない）、sealed-ended/{sid}.json が無ければ実行の分からない封印
#     （SEAL_CLEAR_RUN_UNKNOWN）を書く（再開したときに封印が掛け直される）
#   /clear の持ち越し:
#   - end の reason が clear（鍵が無い・2 回・形の違う値も clear として扱う）で、そのセッションに封印か診断区間の印があれば（持ち越す end）、処理の
#     最初に clear-handoff/ended/{sid}.json を書き、自分の封印は control に残す（古い session_id で来る呼び出しを封印のままにする）
#   - start の source が clear なら、control に診断区間の印か封印があるときだけ clear-handoff/started/{sid}.json を書く
#   - どちらも自分の記録を先に書いてから相手の記録を見て、同じ作業フォルダ（cwd の実体パス）か同じプロジェクト（transcript_path の最後の
#     projects の次の名前。会話の記録のフォルダで、cd の後の /clear でも前と新しいセッションで同じ）で 60 秒の内の組の
#     新しいセッションに、封印（control/{sid}/seal.json。run_id は前のセッションのもの。前の session_id を carried_from に入れる）を作る。
#     start で持ち越したら systemMessage で知らせる（封印を外す方法は書かない）
#   - ended の記録は、結んでも消さずに時間切れまで残す（guard.sh が、封印の無いセッションのサブエージェントの呼び出しを止めるのに使う）。
#     走査では、時間の 2 倍（120 秒）より古い、読める通常のファイルの記録を消す
#   - 迷う形は封印する側: 作業フォルダかプロジェクトを決められない（プロジェクトの欄の無い古い形の記録を含む）・同じ作業フォルダで 2 つ以上・
#     control に診断区間の印か封印があるのに記録の置き場所を確かめられない（過去の sealed-ended だけでは封印しない）。壊れた記録
#     （通常のファイルでない・リンク・読めない・時刻が無い）は一度は結び、結んだ後に clear-handoff/broken/ へ名前を変えて移す
#   - end で、自分の封印に carried_from があれば、そのセッションの control の封印を sealed-ended へ移す（前のセッションの end の移しを、
#     後継の終わりまで遅らせる）。ただし、前のセッションに「再開した印」（control/{sid}/resumed）があれば
#     移さない（再開して動いているセッションを封印の外にしない）。印は、SessionStart（resume・compact・未知の値・読めない source）が、
#     control か sealed-ended に自分の封印があるときに、戻す扱いより先に置き、そのセッション自身の SessionEnd が外す
# - 最初の外部の命令より前に、PATH から空と相対の項目と、入り口の作業ディレクトリ・
#   CLAUDE_PROJECT_DIR・入力の cwd の下の項目を除く（seal_safe_env。作業ディレクトリとその下の bin などに置かれた命令を動かさない。根は
#   除く場所にしない。項目が残らなければ /dev/null にして作業ディレクトリを探させない）。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS を使う
#   - session_id を決められない end は、reason が clear か読めない形で、control に診断区間の印か封印があれば、「分からない」の ended の記録を書く。
#     start の source が無い・2 回・形の違う値・未知の値のときは、戻す扱いの後に clear と同じく持ち越しも確かめる
# - 移すのはリンクでない通常のファイルだけ。基点から置き場所までのフォルダがリンクなら移さない。移し先に何かあれば移さない
#   （移せないときは封印が control に残る側に倒れる。end で移せなければ、そのセッションは封印のまま）
# - end・start の終了コードは常に 0。標準エラーには失敗の 1 行だけ。標準出力は、start で封印を戻せなかったときか持ち越したときの
#   {"systemMessage": ...} の 1 行（解除の方法・命令は書かない）か、ほかのセッションの封印が残っているときの知らせの 1 行だけ
#   （利用者に知らせる）。ほかは何も出さない（SessionStart の JSON でない標準出力は会話に入る）
# - 片づけ・end・start の外部の命令（mv・mkdir・rm・date）の前に、制御面の診断区間の印（どのセッションのものも）の対象の実体パスと、
#   このセッションの封印か印の実行の state.json の対象の実体パスも PATH から除く（seal_targets。記録の形は変えない）
# - sealed-ended は自動では消さない（ローカルデータの削除は手動）
# - ホームは guard.sh と同じ規則（seal_home。MSYS・Cygwin は USERPROFILE だけ）。確かめられなければ
#   何もしない
# bash 3.2 の書き方に限る。入力の本文と環境変数の値を残さない
# 試験は「source seal.sh --source-only」で関数の定義だけを読み込める

umask 077
LC_ALL=C
IFS=$' \t\n'

# 本プラグインの名前（このファイルではここだけに書く。知らせの行と標準エラーの行の接頭辞・基点の綴りに使う。core/names.py の
# PLUGIN_NAME と同じ値で、checks/naming.py が確かめる）
SEAL_PLUGIN_NAME='anaguma'

SEAL_HEAD_MAX=4096
# session_id は先頭の { の直後の鍵で、診断区間の鍵と同じ形のときだけ使う（guard.sh の GUARD_RE_SID と同じ）
SEAL_RE_SID='^[[:space:]]*[{][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
# start（封印に戻す側）だけで使う: 鍵が入力の中にちょうど 1 回あるときの値（鍵の順が変わっても戻せるように）
SEAL_RE_SID_ANY='"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
SEAL_RE_SOURCE='"source"[[:space:]]*:[[:space:]]*"([a-z]{1,32})"'
# start で封印を戻せなかったときに、SessionStart の出力（systemMessage）で利用者に知らせる 1 行の本文（接頭辞
# 「<SEAL_PLUGIN_NAME>: 」は seal_message が付ける。JSON の文字列にそのまま入れるので、" と \ と制御文字を含めない。試験で確かめる）
SEAL_START_FAILED='診断の後のセッションの封印を戻せませんでした（このセッションでは、フックが道具の呼び出しを止めません）。診断の後の作業は新しいセッションで行ってください'
# 封印と持ち越しの記録の run_id（入れ子の無い正規の JSON の 1 行）
SEAL_RE_RUN='"run_id":"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'
SEAL_FILE_MAX=65536
# /clear の持ち越しの記録（制御面の clear-handoff/ の下）。ended/{sid}.json は封印か診断区間のあったセッションの SessionEnd（reason が
# clear）が、started/{sid}.json は SessionStart（source が clear）が書く。同じ作業フォルダ（cwd）で SEAL_CLEAR_WINDOW_S 秒の内の組を結び、
# 新しいセッションに封印を持ち越す。どちらの向きでも、自分の記録を先に書いてから相手の記録を見る（同時でも片方が必ず結ぶ）
SEAL_CLEAR_DIR=clear-handoff
SEAL_CLEAR_WINDOW_S=60
# 走査で消す記録の古さ（秒。時間の 2 倍。guard.sh の GUARD_CLEAR_KEEP_S と同じ。試験で一致を確かめる）
SEAL_CLEAR_KEEP_S=120
SEAL_RE_REASON='"reason"[[:space:]]*:[[:space:]]*"([a-z_]{1,32})"'
SEAL_RE_CWD='[{,][[:space:]]*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
# プロジェクトの鍵を取る入力の transcript_path（会話の記録のパス。逃がしの綴りのまま取り出す）
SEAL_RE_TRANSCRIPT='[{,][[:space:]]*"transcript_path"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
SEAL_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
SEAL_RE_AT='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.000Z$'
SEAL_RE_SID_NAME='^[A-Za-z0-9._-]{1,128}$'
SEAL_RE_REC_KEY='"cwd_key":"([^"\\]+)"'
# 記録のプロジェクトの鍵（欄の無い古い形の記録は ? として扱う。guard.sh の GUARD_RE_CLEAR_PROJ と同じ）
SEAL_RE_REC_PROJ='"project_key":"([^"\\]+)"'
SEAL_RE_REC_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_RE_REC_SID='"session_id":"([A-Za-z0-9._-]{1,128})"'
# 持ち越した封印の前の session_id（bb.seal/1 の任意の欄）
SEAL_RE_CARRIED='"carried_from":"([A-Za-z0-9._-]{1,128})"'
# 持ち越す元の run_id が分からないときの封印の run_id（どの実行にも当たらない形）。フックは封印のモードでこの run_id の B31 の形を通すが、
# bb.sh がその実行を見つけられずに止める。持ち越した前の実行の run_id の B31 は、新しいセッションからも通る（前の実行を終える正しい経路）
SEAL_CLEAR_RUN_UNKNOWN='r00000000T000000Z-00000000'
# session_id を決められない end の「分からない」の ended の記録の名前の頭（session_id の形に無い + で始め、ended/*.json の
# 走査に掛かり、session_id の名前の記録とぶつからない）
SEAL_CLEAR_UNKNOWN_HEAD='+unknown'
# 再開した印の名前（control/{sid}/ の下。在るだけで印。種類・中身によらない。hooks.json の一段目の走査には掛からない）
SEAL_RESUMED_NAME=resumed
# PATH から項目がすべて除かれたときの値（空の PATH は作業ディレクトリを探すので使わない）
SEAL_PATH_NONE=/dev/null
# 持ち越した封印のセッションの SessionStart の出力（systemMessage）の 1 行の本文（接頭辞は seal_message が付ける。
# 封印を外す方法は書かない。JSON の文字列にそのまま入れるので、" と \ と制御文字を含めない。試験で確かめる）
SEAL_CLEAR_CARRIED='直前の /clear の前のセッションで診断区間か封印があったため、このセッションも封印しました。新しいセッション（新しい会話）で作業してください'
# 残った記録の片づけ（seal_tidy。guard.sh の guard_tidy と同じ規則・同じ値。試験で一致を確かめる）: 診断区間の印の作成と期限の欄・
# 作成からの上限（秒）・pending の期限（秒より下は読まない）
SEAL_RE_W_CREATED='"created_epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_RE_W_EXPIRES='"expires_epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_WINDOW_MAX_S=28800
SEAL_RE_PENDING_AT='"expires_at":"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(\.[0-9]{1,6})?Z"'
# 対象の実体パス（診断区間の印と state.json の target_realpath。逃がしの綴りのまま。guard.sh の GUARD_RE_TARGET と同じ）と、
# state.json を読む上限（バイト）
SEAL_RE_TARGET='"target_realpath":"(([^"\\]|\\.)*)"'
SEAL_STATE_MAX=262144
# release の一覧に出す封印を置いた時刻（bb.seal/1 の created_at）
SEAL_RE_SEAL_AT='"created_at":"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z)"'
# release の確かめの答え（この語だけを外す答えとして受け付ける）
SEAL_RELEASE_YES=yes

SEAL_HEAD=
SEAL_SID=
SEAL_BASE=
SEAL_HOME=
# 入力の cwd の綴りと、PATH から除いた綴り（seal_safe_env）
SEAL_CWD=
SEAL_SKIPS=()
# 今の時刻（秒。読めなければ空）・入力の作業フォルダの綴り（決められなければ ?）・読んだ記録の欄・持ち越す run_id。
# 入力と読んだ記録のプロジェクトの鍵（決められなければ ?）
SEAL_NOW=
SEAL_KEY='?'
SEAL_PROJ='?'
SEAL_R_KEY='?'
SEAL_R_PROJ='?'
SEAL_R_EPOCH=
SEAL_R_RUN=
SEAL_CARRY_RUN=
# 読んだ記録の session_id と壊れた印・start で結んだか（SEAL_HIT）と持ち越す前の session_id・
# 自分の started の記録を書いたか・走査で集めた古い記録（消す）と壊れた記録（broken へ移す）
SEAL_R_SID=
SEAL_R_BROKEN=
SEAL_HIT=
SEAL_CARRY_FROM=
SEAL_OWN_STARTED=
SEAL_OLD=()
SEAL_BROKEN=()
# end で、自分の封印を移す前に読んだ carried_from（seal_end_carried_from）・
# 片づけ（seal_tidy）で消した記録の数（release の表示に使う）・release で脇へ移した数（名前の通し番号）・読んだ対象の実体パス
# （seal_target_of）・暦の日付から求めた時刻（seal_epoch_of）・診断区間の印の期限（seal_marker_deadline_of）・端末に出す値（seal_show）
SEAL_CARRY_PREV=
SEAL_TIDY_MARKERS=0
SEAL_TIDY_PENDINGS=0
SEAL_TIDY_HANDOFF=0
SEAL_ASIDE_N=0
SEAL_TARGET=
SEAL_EPOCH=
SEAL_DEADLINE=
SEAL_SHOWN=
# このファイルの場所（知らせの命令に使う。seal_self_path）
SEAL_SELF=

seal_note() {
  printf '%s: %s\n' "$SEAL_PLUGIN_NAME" "$1" >&2
}

seal_message() {
  # $1 本文（SEAL_START_FAILED か SEAL_CLEAR_CARRIED）。SessionStart の出力（systemMessage）の 1 行を、接頭辞を付けて標準出力に出す
  printf '{"systemMessage":"%s: %s"}\n' "$SEAL_PLUGIN_NAME" "$1"
}

seal_home() {
  # ホームの決め方（guard.sh の guard_home・bb.sh の bb_init_paths・hooks.json の一段目・guard.py の bash_home と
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
  # 外部の命令（mv・mkdir・rm・date）を起動する前に bb.sh と同じ集合を消す（guard.sh の guard_scrub_env と同じ。LD_ と DYLD_ は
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
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけ。\ を / に・MSYS の /c/ をドライブ文字の綴りに・続く / を 1 つにそろえ〔guard.sh の
  # guard_under・bb.sh の sp_under と同じ〕、Windows と macOS は大文字小文字によらない〔PATH の除外を広げる側〕）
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

seal_skip_add() {
  # $1 を SEAL_SKIPS に足す（区切りは / にする）。空・相対の綴りと、根（/・ドライブの根と、MSYS・Cygwin のドライブの綴り /c・/cygdrive/c）と、
  # ホーム（SEAL_HOME）そのものかホームの上の場所と、同じ綴りの重複は足さない（作業ディレクトリが根やホームの
  # ときに PATH の項目を全部除かない。guard.sh の guard_skip_add と同じ規則。試験で一致を確かめる）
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
  if [ -n "$SEAL_HOME" ] && seal_under "$SEAL_HOME" "$v"; then
    return 0
  fi
  for s in "${SEAL_SKIPS[@]}"; do
    [ "$s" = "$v" ] && return 0
  done
  SEAL_SKIPS[${#SEAL_SKIPS[@]}]=$v
}

seal_input_cwd() {
  # 入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す。ほかの逃がしがあれば使わない）の綴りを SEAL_CWD に入れる
  # （実体パスには解かない。組み込みだけ。決められなければ空）
  local value s=$'\001'
  SEAL_CWD=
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
  SEAL_CWD=${value//$s/\\}
}

seal_safe_env() {
  # PATH から空・相対の項目と、引数の場所（入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・
  # 入力の cwd）の下の項目を除き、cwd を基点にする（基点に移れなければ移らない）。綴りだけで比べる（guard.sh の guard_safe_path と同じ規則。
  # すべての OS で、引数を子のシェルで cd した後の PWD〔論理と物理。物理はシンボリックリンク・macOS の /tmp と /private/tmp・綴りの中の .. を
  # 解いたもの。MSYS・Cygwin では mount の表で変えた /tmp/... などの綴りにもなる。MSYS では pwd -W の C:/... の綴りも〕も足す。外部の命令を
  # 起動しない）。根は除く場所にしない（seal_skip_add）。項目が残らなければ SEAL_PATH_NONE にする。子のシェルは、同じ場所の綴り
  # （seal_under で互いに下にある綴り）ごとに 1 回だけ起こし、その 1 回の $(…) で論理・物理・MSYS の pwd -W の綴りをまとめて受け取る
  # （seal_cd_spellings。guard.sh の guard_safe_path と同じ）
  local item out= skip seen IFS=:
  local -a uniq=()
  SEAL_SKIPS=()
  for skip in "$@"; do
    seal_skip_add "$skip"
  done
  for skip in "$@"; do
    # cd するのは絶対の綴りだけ（// で始まるネットワークの綴りには cd しない。フックから接続を起こさない）
    case ${skip//\\//} in
      //*) continue ;;
      /* | [A-Za-z]:/*) ;;
      *) continue ;;
    esac
    for seen in "${uniq[@]}"; do
      if seal_under "$skip" "$seen" && seal_under "$seen" "$skip"; then
        continue 2
      fi
    done
    uniq[${#uniq[@]}]=$skip
    seal_cd_spellings "$skip"
  done
  set -f
  for item in $PATH; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    for skip in "${SEAL_SKIPS[@]}"; do
      if seal_under "$item" "$skip"; then
        continue 2
      fi
    done
    out=${out:+$out:}$item
  done
  set +f
  # 項目が残らなければ、作業ディレクトリを探さない値にする（空の PATH は作業ディレクトリを探す）
  [ -n "$out" ] || out=$SEAL_PATH_NONE
  PATH=$out
  export PATH
  hash -r
  seal_plain_dir "$SEAL_BASE" && cd -- "$SEAL_BASE" 2>/dev/null
}

seal_cd_spellings() {
  # $1 絶対の綴り。子のシェル 1 つ（1 回の $(…)）の中で cd し、論理の PWD・物理の PWD（cd -P）と、MSYS では物理の場所の組み込みの
  # pwd -W の綴りを受け取って、それぞれを seal_skip_add に渡す（cd できなかった綴りは足さない。guard.sh の guard_cd_spellings と同じ）
  local got len item
  got=$(
    CDPATH= cd -- "$1" 2>/dev/null || exit 0
    printf '%s:%s' "${#PWD}" "$PWD"
    CDPATH= cd -P -- "$1" 2>/dev/null || exit 0
    printf '%s:%s' "${#PWD}" "$PWD"
    if [[ ${OSTYPE:-} == msys* ]]; then
      printf 'W:'
      pwd -W 2>/dev/null
    fi
  )
  while [[ $got =~ ^([0-9]+): ]]; do
    len=${BASH_REMATCH[1]}
    got=${got#*:}
    [ "${#got}" -ge "$len" ] || return 0
    item=${got:0:$len}
    got=${got:$len}
    seal_skip_add "$item"
  done
  case $got in
    W:?*) seal_skip_add "${got#W:}" ;;
  esac
  return 0
}

seal_target_of() {
  # $1 記録の中身（診断区間の印か state.json）。target_realpath の文字列の値（\\ と \/ だけを戻す。ほかの逃がしがあれば使わない）を
  # SEAL_TARGET に入れて 0。欄が無い・null・空・読めなければ 1
  local value s=$'\001'
  SEAL_TARGET=
  [[ $1 =~ $SEAL_RE_TARGET ]] || return 1
  value=${BASH_REMATCH[1]}
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 1 ;;
  esac
  SEAL_TARGET=${value//$s/\\}
  [ -n "$SEAL_TARGET" ]
}

seal_run_of_session() {
  # $1 session_id。そのセッションの封印（control か sealed-ended）か診断区間の印（リンクでない通常のファイルで、中の session_id がその
  # 名前のもの）の run_id を SEAL_R_RUN に入れて 0（無ければ 1）
  local f content
  SEAL_R_RUN=
  for f in "$SEAL_BASE/control/$1/seal.json" "$SEAL_BASE/sealed-ended/$1.json" "$SEAL_BASE/control/$1/window.json"; do
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    content=
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$f"
    if [[ $content == *"\"session_id\":\"$1\""* ]] && [[ $content =~ $SEAL_RE_RUN ]]; then
      SEAL_R_RUN=${BASH_REMATCH[1]}
      return 0
    fi
  done
  return 1
}

seal_state_target() {
  # $1 run_id。その実行の作業フォルダの state.json（基点から state.json までのフォルダがリンクでなく、state.json がリンクでない通常の
  # ファイル。先頭の SEAL_STATE_MAX バイト）の target_realpath を SEAL_TARGET に入れて 0（無ければ 1）
  local f="$SEAL_BASE/work/$1/state.json" content=
  SEAL_TARGET=
  seal_plain_dir "$SEAL_BASE/work" && seal_plain_dir "$SEAL_BASE/work/$1" || return 1
  [ -f "$f" ] && [ ! -L "$f" ] || return 1
  IFS= read -r -d '' -n "$SEAL_STATE_MAX" content 2>/dev/null <"$f"
  seal_target_of "$content"
}

seal_targets() {
  # 外部の命令の前に、制御面の診断区間の印（どのセッションのものも。リンクでない通常のファイル）の対象の実体パスと、このセッション
  # （SEAL_SID。空なら見ない）の封印か印の実行の state.json の対象の実体パスを、PATH から除く場所に足して整え直す（seal_safe_env。PATH は
  # 入り口の作業ディレクトリなどを除いてあるので、対象の場所だけを渡す。除くだけなので重ねても弱まらない）。読みは組み込みだけ。対象が
  # 無ければ何もしない
  local m content
  local -a targets=()
  for m in "$SEAL_BASE"/control/*/window.json; do
    [ -f "$m" ] && [ ! -L "$m" ] || continue
    content=
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$m"
    if seal_target_of "$content"; then
      targets[${#targets[@]}]=$SEAL_TARGET
    fi
  done
  if [ -n "$SEAL_SID" ] && seal_run_of_session "$SEAL_SID" && seal_state_target "$SEAL_R_RUN"; then
    targets[${#targets[@]}]=$SEAL_TARGET
  fi
  [ "${#targets[@]}" -gt 0 ] || return 0
  seal_safe_env "${targets[@]}"
}

seal_remove_file() {
  # $1 を消す（リンクならリンクだけ。フォルダは消さない）。消えた・無いなら 0
  if [ -d "$1" ] && [ ! -L "$1" ]; then
    return 1
  fi
  rm -f -- "$1" 2>/dev/null
  seal_absent "$1"
}

# ---- /clear の後の新しいセッションへの封印の持ち越し ----

seal_now() {
  # 今の時刻（秒）を SEAL_NOW に入れる（読めなければ空。空の時刻は、どの記録とも時間の内として結ぶ〔封印する側〕）。bash 5 以降は
  # 組み込みの EPOCHSECONDS（環境の値と代入で上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ date を起動する
  # （bash 3.2・4 の EPOCHSECONDS はただの変数で、環境から入り得るので読まない）
  SEAL_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && SEAL_NOW=${EPOCHSECONDS:-}
  if ! [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]]; then
    SEAL_NOW=$(date -u +%s 2>/dev/null) || SEAL_NOW=
    [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]] || SEAL_NOW=
  fi
}

# ---- 残った記録の片づけ（guard.sh の guard_tidy と同じ規則。SessionStart と release で使う）----

seal_epoch_of() {
  # $1〜$6 UTC の年・月・日・時・分・秒（10 進の数字の並び）を時刻（秒）にして SEAL_EPOCH に入れる（組み込みの算術だけ。guard.sh の
  # guard_epoch_of と同じ）。値の範囲が違えば 1
  local y=$((10#$1)) m=$((10#$2)) d=$((10#$3)) h=$((10#$4)) mi=$((10#$5)) s=$((10#$6)) mp era yoe doy doe
  SEAL_EPOCH=
  if [ "$y" -lt 1970 ] || [ "$m" -lt 1 ] || [ "$m" -gt 12 ] || [ "$d" -lt 1 ] || [ "$d" -gt 31 ] || [ "$h" -gt 23 ] || [ "$mi" -gt 59 ] ||
    [ "$s" -gt 60 ]; then
    return 1
  fi
  if [ "$m" -gt 2 ]; then
    mp=$((m - 3))
  else
    mp=$((m + 9))
    y=$((y - 1))
  fi
  era=$((y / 400))
  yoe=$((y - era * 400))
  doy=$(((153 * mp + 2) / 5 + d - 1))
  doe=$((yoe * 365 + yoe / 4 - yoe / 100 + doy))
  SEAL_EPOCH=$(((era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + s))
  return 0
}

seal_marker_deadline_of() {
  # $1 診断区間の印の中身。今の版の印（bb.window/1）で作成と期限の欄が読めれば、期限（expires_epoch と作成 + SEAL_WINDOW_MAX_S 秒の
  # 早いほう）を SEAL_DEADLINE に入れて 0。版の違う印・欄の読めない印は 1（片づけない）
  local created
  SEAL_DEADLINE=
  [[ $1 == *'"schema":"bb.window/1"'* ]] || return 1
  [[ $1 =~ $SEAL_RE_W_CREATED ]] || return 1
  created=${BASH_REMATCH[1]}
  [[ $1 =~ $SEAL_RE_W_EXPIRES ]] || return 1
  SEAL_DEADLINE=${BASH_REMATCH[1]}
  if [ $((created + SEAL_WINDOW_MAX_S)) -lt "$SEAL_DEADLINE" ]; then
    SEAL_DEADLINE=$((created + SEAL_WINDOW_MAX_S))
  fi
  return 0
}

seal_tidy_marker() {
  # $1 期限切れと読んだ診断区間の印。同じフォルダの一時の名前へ移してから読み直し、期限切れのままなら消す（1 つ数える）。読み直した印が
  # 期限の内か読めなければ、元の場所が空いているときだけ戻し、元の場所に新しい印があれば移した古い印を消す（guard.sh の guard_tidy_marker と
  # 同じ）
  local m=$1 tmp content
  tmp="${m%/window.json}/.window.json.tidy.$$.$RANDOM"
  seal_absent "$tmp" || return 0
  mv -f -- "$m" "$tmp" 2>/dev/null || return 0
  content=
  if [ -f "$tmp" ] && [ ! -L "$tmp" ]; then
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$tmp"
  fi
  if seal_marker_deadline_of "$content" && [ "$SEAL_NOW" -gt "$SEAL_DEADLINE" ]; then
    rm -f -- "$tmp" 2>/dev/null
    SEAL_TIDY_MARKERS=$((SEAL_TIDY_MARKERS + 1))
    return 0
  fi
  if seal_absent "$m"; then
    mv -f -- "$tmp" "$m" 2>/dev/null
    return 0
  fi
  rm -f -- "$tmp" 2>/dev/null
  return 0
}

seal_tidy() {
  # 残っていても判定を変えない記録を片づける（消すと一段目がフックを起動しなくなる）。消すのは、期限切れの診断区間の印（control/*/window.json。
  # どのセッションのものも。フォルダがリンクでなく、印がリンクでない通常のファイルで、今の版の形の期限を過ぎたもの。その印のセッションでも
  # 診断区間の外として扱われる記録で、封印は別の記録なので触れない）・期限切れの pending（pending/*.json。bb.pending/1 の expires_at の
  # 切り捨てた秒より今が後）・/clear の持ち越しの記録のうち、置き場所がリンクでないフォルダで、読めるリンクでない通常のファイルで、時間の
  # 2 倍（SEAL_CLEAR_KEEP_S）より古いもの（ended と started）。読めない記録・版の違う記録・封印・sealed-ended・再開した印は消さない
  # （読めない持ち越しの記録は、/clear の SessionStart が一度結んでから broken へ移す）。今の時刻を読めなければ何もしない。外部の命令の前の
  # PATH の整え（seal_safe_env・seal_targets）は呼び手が済ませる
  local m p rec kind item content dir
  local -a dead=()
  seal_now
  [ -n "$SEAL_NOW" ] || return 0
  seal_plain_dir "$SEAL_BASE" || return 0
  if seal_plain_dir "$SEAL_BASE/control"; then
    for m in "$SEAL_BASE"/control/*/window.json; do
      [ -f "$m" ] && [ ! -L "$m" ] || continue
      seal_plain_dir "${m%/window.json}" || continue
      content=
      IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$m"
      if seal_marker_deadline_of "$content" && [ "$SEAL_NOW" -gt "$SEAL_DEADLINE" ]; then
        seal_tidy_marker "$m"
      fi
    done
  fi
  if seal_plain_dir "$SEAL_BASE/pending"; then
    for p in "$SEAL_BASE"/pending/*.json; do
      [ -f "$p" ] && [ ! -L "$p" ] || continue
      content=
      IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$p"
      [[ $content == *'"schema":"bb.pending/1"'* ]] || continue
      [[ $content != *'"expires_at"'*'"expires_at"'* ]] || continue
      [[ $content =~ $SEAL_RE_PENDING_AT ]] || continue
      seal_epoch_of "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "${BASH_REMATCH[3]}" "${BASH_REMATCH[4]}" "${BASH_REMATCH[5]}" "${BASH_REMATCH[6]}" || continue
      if [ "$SEAL_NOW" -gt "$SEAL_EPOCH" ]; then
        dead[${#dead[@]}]=$p
      fi
    done
    if [ "${#dead[@]}" -gt 0 ]; then
      rm -f -- "${dead[@]}" 2>/dev/null
      for item in "${dead[@]}"; do
        seal_absent "$item" && SEAL_TIDY_PENDINGS=$((SEAL_TIDY_PENDINGS + 1))
      done
    fi
  fi
  dead=()
  dir="$SEAL_BASE/$SEAL_CLEAR_DIR"
  if seal_plain_dir "$dir"; then
    for kind in ended started; do
      seal_plain_dir "$dir/$kind" || continue
      for rec in "$dir/$kind"/*.json; do
        [ -f "$rec" ] && [ ! -L "$rec" ] || continue
        content=
        IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$rec"
        [[ $content =~ $SEAL_RE_REC_EPOCH ]] || continue
        if seal_old "${BASH_REMATCH[1]}"; then
          dead[${#dead[@]}]=$rec
        fi
      done
    done
    if [ "${#dead[@]}" -gt 0 ]; then
      rm -f -- "${dead[@]}" 2>/dev/null
      for item in "${dead[@]}"; do
        seal_absent "$item" && SEAL_TIDY_HANDOFF=$((SEAL_TIDY_HANDOFF + 1))
      done
    fi
  fi
  return 0
}

seal_cwd_key() {
  # 入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す）を、実体パスにして区切りを / にそろえた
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
  # 入力の transcript_path（ちょうど 1 回ある鍵の文字列の値。逃がしは seal_cwd_key と同じく \\ と \/ だけを戻す）の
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
  # 入力（SEAL_KEY・SEAL_PROJ）と読んだ記録（SEAL_R_KEY・SEAL_R_PROJ）を結ぶなら 0。作業フォルダの鍵が同じか、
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
  # $1 記録の時刻（秒。空は読めない）。今（SEAL_NOW）との差が SEAL_CLEAR_KEEP_S 秒（時間の 2 倍）を超えれば 0（走査で消す。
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
  # を SEAL_R_PROJ に入れる。欠けた欄は分からない形（? と空。プロジェクトの欄の無い古い形の記録は ?）にする（どの組
  # とも結ぶ。封印する側）。リンク・通常のファイルでない・読めない・時刻の無い記録は SEAL_R_BROKEN を 1 にする（一度は結び、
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
  # $1 新しいセッションの session_id  $2 持ち越す run_id（空なら SEAL_CLEAR_RUN_UNKNOWN）  [$3 前のセッションの session_id]。
  # そのセッションの封印 control/{sid}/seal.json を、今の封印と同じ形（bb.seal/1）で作る。$3 が session_id の形で、「.」で始まらず、$1 と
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
  # control に診断区間の印か封印が（どのセッションのものでも。壊れていても）あれば 0。過去の sealed-ended だけ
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
  # $1 記録の種類（ended か started。broken へ移すときの名前の頭）。走査で集めた古い記録と使い終えた started の記録
  # （SEAL_OLD。読めるリンクでない通常のファイル）を 1 回の rm で消し、壊れた記録（SEAL_BROKEN）を clear-handoff/broken/
  # へ名前を変えて移す（移せなければ標準エラーの 1 行）。封印を作った後に呼ぶ（封印を失わない順）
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
  # SessionEnd の reason が clear（鍵が無い・2 回・形の違う値も、clear として扱う。封印する側）で、このセッションに封印か
  # 診断区間の印があった（壊れていても）なら 0。持ち越す run_id（封印か診断区間の印の run_id。読めなければ空）を SEAL_CARRY_RUN に入れる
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
  # /clear で終わる、封印か診断区間のあったセッション（SEAL_SID が空なら、session_id を決められない end の「分からない」の
  # 記録）。先に clear-handoff/ended/ に自分の記録を書いてから、同じ作業フォルダか同じプロジェクト（seal_same_place）で
  # 時間の内の clear-handoff/started/*.json（先に始まった新しいセッション）に封印を持ち越す（前の session_id を carried_from に。
  # 結んだ started の記録は消す）。自分の ended の記録は結んでも消さずに時間切れまで残す（後から始まる新しいセッションと guard.sh が使う）。
  # 走査では、時間の 2 倍より古い記録を消し、壊れた記録は一度結んでから broken へ移す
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
  # session_id を決められない SessionEnd。reason が clear か読めない形で、control に診断区間の印か封印が（どのセッションのものでも）
  # あれば、「分からない」の ended の記録（名前は SEAL_CLEAR_UNKNOWN_HEAD で始まる。run_id は SEAL_CLEAR_RUN_UNKNOWN）を書き、先に始まった
  # 新しいセッションにも封印を持ち越す（結ぶ側）
  seal_reason_clear || return 0
  seal_control_live || return 0
  SEAL_CARRY_RUN=
  seal_end_clear
}

seal_end_carried_from() {
  # 自分の封印（リンクでない通常のファイルで、自分の session_id のもの）の carried_from（前のセッションの session_id。「.」で始まらず、
  # 自分と違うもの）を SEAL_CARRY_PREV に入れる（無ければ空）。組み込みの読みだけ。自分の封印を移す前に呼ぶ（移した後は control に無い）
  local own="$SEAL_BASE/control/$SEAL_SID/seal.json" content= prev
  SEAL_CARRY_PREV=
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
  SEAL_CARRY_PREV=$prev
}

seal_end_release() {
  # 自分の封印に carried_from があった（SEAL_CARRY_PREV。seal_end_carried_from が自分の封印を移す前に読む）なら、そのセッションの control の
  # 封印を sealed-ended/{前の sid}.json へ移す（前のセッションの end が残した封印を、後継の end で移す）。前の session_id の形・自分と同じで
  # ない・置き場所がリンクでないフォルダ・封印がリンクでない通常のファイル・中の session_id がその名前と同じ・移し先が無い、のときだけ
  # 移す。移せないときは残す（止める側。手動の削除の対象）。
  # 前のセッションに再開した印（control/{前の sid}/resumed。リンク・通常のファイルでない・読めない形を含む。在るだけで
  # 印）があれば、そのセッションは再開して動いているので移さない（片付けは、相手が今動いていないと分かるときだけ）。移した直後にもう一度印を
  # 見て、相手の SessionStart が同時に印を付けていたら、封印を control に戻す（相手の SessionStart は印を付けてから戻す扱いをするので、どちらの
  # 順でも封印は control に残る）
  local prev=$SEAL_CARRY_PREV content= src dst
  [ -n "$prev" ] || return 0
  src="$SEAL_BASE/control/$prev/seal.json"
  dst="$SEAL_BASE/sealed-ended/$prev.json"
  seal_absent "$src" && return 0
  seal_absent "$SEAL_BASE/control/$prev/$SEAL_RESUMED_NAME" || return 0
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$SEAL_BASE/control/$prev" ||
    ! seal_make_dir "$SEAL_BASE/sealed-ended"; then
    seal_note "/clear の前のセッションの封印の置き場所を確かめられないので、その封印を移しません（封印のままです）"
    return 0
  fi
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
  # SessionStart（resume・compact・未知の値・読めない source）のセッションに、control か sealed-ended に自分の封印が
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
  # このセッション自身の SessionEnd で、再開した印を外す（このセッションは終わった。/clear で持ち越す end の封印は、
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
  # SessionStart の source が clear（無い・2 回・形の違う値・未知の値も）。control に診断区間の印か封印が
  # あるときだけ、先に clear-handoff/started/{sid}.json を書いてから、同じ作業フォルダか同じプロジェクト（seal_same_place）で
  # 時間の内の clear-handoff/ended/*.json（/clear で終わった、封印か診断区間のあったセッション）を探す。結べば SEAL_HIT を 1 に
  # し、持ち越す run_id と前の session_id を SEAL_CARRY_RUN・SEAL_CARRY_FROM に入れる（結んだ記録のうち、名前と中の session_id が合うもの、
  # その中でも control に封印が残っているセッションのもの〔carried_from は後継の end がその封印を移すのに使う〕を先に選び、同じ順位なら時刻の
  # 最も近いもの）。ended の記録は消さない。壊れた記録は結び、古い記録と、結んだときの自分の started の
  # 記録は、封印を作った後の seal_clear_tidy が片付ける。記録の置き場所を確かめられないときは、control に診断区間の印か封印があるときだけ封印する
  # 側。結ばなければ started の記録を残す（後から来る SessionEnd が結ぶ）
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
  # SessionEnd: control/{sid}/seal.json → sealed-ended/{sid}.json。
  # SessionEnd のフックは、Claude Code が全体に短い時間の予算（既定 1.5 秒。プラグインの timeout では上がらない）を当て、超えると取り消す。
  # そのため、要の動きを最初に行い、途中で取り消されても記録が食い違わない順にする:
  # - 持ち越す end（reason が clear で、封印か診断区間の印があった）は、最初に ended の記録を書き（seal_end_clear）、自分の封印を control に
  #   残す（/clear の後も古い session_id で来る呼び出しを封印のままにする。後継の end が carried_from で移す）
  # - ほかの end は、自分の封印の carried_from を組み込みだけで読んでから（seal_end_carried_from）、自分の封印を 1 回の名前の変え（mv）で
  #   sealed-ended へ移す。封印は control か sealed-ended のどちらか一方にあり、取り消されても両方に無くならない（取り消されて control に
  #   残った封印は、SessionStart の知らせと release で外せる）
  # - その後に、前のセッションの封印を移し（seal_end_release）、再開した印を外す（seal_end_unmark）。どちらも取り消されると残るだけで、
  #   止める側に倒れる
  local dir="$SEAL_BASE/control/$SEAL_SID" carry=
  if seal_end_wants_carry; then
    carry=1
    seal_end_clear
  fi
  seal_end_carried_from
  if [ -z "$carry" ] && ! seal_absent "$dir/seal.json"; then
    if ! seal_plain_dir "$SEAL_BASE" || ! seal_plain_dir "$SEAL_BASE/control" || ! seal_plain_dir "$dir" ||
      ! seal_make_dir "$SEAL_BASE/sealed-ended"; then
      seal_note "封印の置き場所を確かめられないので、封印を移しません（このセッションは封印のままです）"
    elif ! seal_move "$dir/seal.json" "$SEAL_BASE/sealed-ended/$SEAL_SID.json"; then
      seal_note "封印を移せませんでした（このセッションは封印のままです）"
    fi
  fi
  seal_end_release
  # このセッションの再開した印を外す（封印を移した後。持ち越す end は封印を残し、印だけを外す）
  seal_end_unmark
  exit 0
}

seal_start_failed() {
  # $1 標準エラーの 1 行（空なら出さない）。封印を戻せなかったこと（持ち越せなかったこと）を、標準出力の
  # {"systemMessage": ...} の 1 行で利用者に知らせる
  [ -z "$1" ] || seal_note "$1"
  seal_message "$SEAL_START_FAILED"
  exit 0
}

seal_start_restore() {
  # sealed-ended/{sid}.json → control/{sid}/seal.json（control に封印があれば移さない）。戻すものが無い・戻せたら 0。戻せなければ標準エラーの
  # 1 行を出して 1（利用者への知らせは呼び手が出す）
  local src="$SEAL_BASE/sealed-ended/$SEAL_SID.json" dir="$SEAL_BASE/control/$SEAL_SID"
  if seal_absent "$src"; then
    return 0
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
  return 0
}

seal_start() {
  # SessionStart: source が startup なら何もしない（新しい session_id のセッション）。resume・compact は sealed-ended/{sid}.json →
  # control/{sid}/seal.json。clear は、/clear で終わった封印か診断区間のあるセッションの封印を、同じ作業フォルダの
  # 新しいセッションに持ち越す（seal_start_clear）。source が無い・2 回・形の違う値・未知の値は、戻す扱いの後に clear と同じく
  # 持ち越しも確かめる（戻す扱いを先にして、どちらの失敗でも先に終えずに、封印を失わない順にする）。持ち越したら SEAL_CLEAR_CARRIED を、
  # 戻せなかった・持ち越せなかったら SEAL_START_FAILED を知らせる（どちらか 1 行）。古い記録と壊れた記録は、封印を作った後に
  # 片付ける。clear のほか（resume・compact・未知の値・読めない source）は、戻す扱いより先に再開した印を置き
  # （後継の end の片付けと同時でも封印を失わない順）、持ち越して封印を作ったときも印を置く。
  # どの source でも、最初に残った記録を片づける（seal_tidy）。startup だけは、片づけの後に、ほかのセッションの封印が残っていれば
  # 知らせる（seal_leftover_notice。新しいセッションを始めるたびに 1 行。clear・resume・compact・未知の値では知らせない〔/clear の前の
  # セッションの封印は持ち越しのために残っている。同じ会話の続きでは繰り返さない〕）
  local kind=other failed=
  seal_tidy
  if [[ $SEAL_HEAD != *'"source"'*'"source"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SOURCE ]]; then
    case ${BASH_REMATCH[1]} in
      startup)
        seal_leftover_notice
        exit 0
        ;;
      clear) kind=clear ;;
      resume | compact) kind=same ;;
    esac
  fi
  if [ "$kind" != clear ]; then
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
      seal_message "$SEAL_CLEAR_CARRIED"
      exit 0
    fi
    seal_clear_tidy ended
    seal_start_failed "/clear の前のセッションの封印を持ち越せませんでした"
  fi
  seal_clear_tidy ended
  [ -z "$failed" ] || seal_start_failed ""
  exit 0
}

# ---- 残った封印の知らせ（SessionStart の startup・resume）----

seal_self_path() {
  # このファイルの場所（絶対パス。区切りは /）を SEAL_SELF に入れる（seal_main が cd より前に呼ぶ。相対なら入り口の作業ディレクトリから）
  local self=${BASH_SOURCE[0]:-}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="${PWD//\\//}/$self" ;;
  esac
  SEAL_SELF=$self
}

seal_leftover_notice() {
  # ほかのセッションの封印（control/*/seal.json。リンク・壊れたものも数える。自分のセッションのものは数えない）が残っていれば、
  # SessionStart の出力の 1 行で利用者に知らせる（残った件数・Claude Code の外の端末で打つ外す命令・診断中のセッションがあるなら外さない
  # こと）。命令に入れるこのファイルの場所に、JSON の文字列と単一引用符の中に入れられない文字（" ' \ と制御文字）があれば、命令の代わりに
  # 手順の文書を示す
  local m sid n=0 how
  for m in "$SEAL_BASE"/control/*/seal.json; do
    if [ -e "$m" ] || [ -L "$m" ]; then
      sid=${m%/seal.json}
      sid=${sid##*/}
      [ "$sid" = "$SEAL_SID" ] && continue
      n=$((n + 1))
    fi
  done
  [ "$n" -gt 0 ] || return 0
  case $SEAL_SELF in
    '' | *\"* | *\'* | *\\* | *[[:cntrl:]]*)
      how="プラグインの references/ops/incident.md の 4 章の手順で、確かめてから外してください"
      ;;
    *)
      how="bash '$SEAL_SELF' release を実行し、確かめてから外してください（手順はプラグインの references/ops/incident.md の 4 章）"
      ;;
  esac
  seal_message "ほかのセッションの封印が $n 件残っています（端末を閉じたなどで、セッションの終わりの処理が届かなかったときに残ります）。診断中か、診断の後に開いたままのセッションがほかに無ければ、Claude Code の外の端末で $how"
}

# ---- 残った封印を外す命令（release。利用者が Claude Code の外の端末で打つ）----

seal_show() {
  # $1 端末に出す値。制御文字（C0 と DEL）と UTF-8 の C1 制御文字の綴りを ? にして SEAL_SHOWN に入れる（端末の制御の列を出さない）
  local v=${1//[[:cntrl:]]/?}
  SEAL_SHOWN=${v//$'\302'[$'\200'-$'\237']/?}
}

seal_say() {
  # $1 release の表示の 1 行（標準出力）
  printf '%s\n' "$1"
}

seal_tty_ok() {
  # release が確かめの入力を受け付けてよいか: 標準入力と標準出力が端末で、Claude Code の中から起動されていない（CLAUDECODE が空）とき 0。
  # モデルの Bash の道具の起動は端末を持たないので受け付けない（擬似端末を作る道具で越えられても、そのモデルは記録を直接動かせるので、
  # 境界はフック〔封印のモードの Bash の止め〕にある）
  [ -t 0 ] && [ -t 1 ] && [ -z "${CLAUDECODE:-}" ]
}

seal_release_targets() {
  # release の外部の命令の前に、制御面の診断区間の印（どのセッションのものも）と、残った封印の実行の state.json の対象の実体パスを PATH から
  # 除く（seal_safe_env。読みは組み込みだけ）
  local m sid content
  local -a targets=()
  for m in "$SEAL_BASE"/control/*/window.json; do
    [ -f "$m" ] && [ ! -L "$m" ] || continue
    content=
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$m"
    if seal_target_of "$content"; then
      targets[${#targets[@]}]=$SEAL_TARGET
    fi
  done
  for m in "$SEAL_BASE"/control/*/seal.json; do
    sid=${m%/seal.json}
    sid=${sid##*/}
    if seal_run_of_session "$sid" && seal_state_target "$SEAL_R_RUN"; then
      targets[${#targets[@]}]=$SEAL_TARGET
    fi
  done
  [ "${#targets[@]}" -gt 0 ] || return 0
  seal_safe_env "${targets[@]}"
}

seal_release_aside() {
  # $1 脇へ移す物（壊れた封印・リンクのセッションのフォルダ・移し先にあった古い記録）  $2 名前の頭。sealed-ended/broken/<頭>.<時刻>.<PID>.<通し番号>
  # へ名前を変えて移す（リンクはリンクのまま移し、先には触れない。消さない）。移せたら 0
  local dir="$SEAL_BASE/sealed-ended/broken" dst
  seal_make_dir "$dir" || return 1
  SEAL_ASIDE_N=$((SEAL_ASIDE_N + 1))
  dst="$dir/$2.${SEAL_NOW:-0}.$$.$SEAL_ASIDE_N"
  seal_absent "$dst" || return 1
  mv -f -- "$1" "$dst" 2>/dev/null || return 1
  seal_absent "$1"
}

seal_release_unmark() {
  # $1 session_id。そのセッションの再開した印を外す（SessionEnd の seal_end_unmark と同じ扱い。置き場所がリンクでないフォルダのときだけ）
  local dir="$SEAL_BASE/control/$1"
  seal_absent "$dir/$SEAL_RESUMED_NAME" && return 0
  seal_plain_dir "$dir" && seal_remove_file "$dir/$SEAL_RESUMED_NAME"
}

seal_release_one() {
  # $1 control/{sid} の綴り  $2 種類（ok か broken）。SessionEnd と同じ扱い（sealed-ended/{sid}.json へ移す）で外す。ok は封印を移す
  # （移し先に古い記録があれば、先に脇へ移す）。broken は、壊れた封印かリンクのセッションのフォルダを脇へ移し、sealed-ended/{sid}.json が
  # 通常のファイルとして無ければ（あれば脇へ移してから）、実行の分からない封印（SEAL_CLEAR_RUN_UNKNOWN）を書く（再開したときに封印が
  # 掛け直される）。外せたら 0
  local d=$1 sid=${1##*/} kind=$2 dst at
  dst="$SEAL_BASE/sealed-ended/$sid.json"
  # 一覧を出した後に、そのセッションが診断区間を始めていたら外さない（印のあるセッションの封印は外さない）
  if [ -e "$d/window.json" ] || [ -L "$d/window.json" ]; then
    return 1
  fi
  seal_make_dir "$SEAL_BASE/sealed-ended" || return 1
  if [ "$kind" = ok ]; then
    if ! seal_absent "$dst"; then
      seal_release_aside "$dst" "$sid.prev" || return 1
    fi
    seal_move "$d/seal.json" "$dst" || return 1
    seal_release_unmark "$sid"
    return 0
  fi
  if [[ $sid =~ $SEAL_RE_SID_NAME ]] && [ "${sid:0:1}" != . ]; then
    if ! seal_absent "$dst" && { [ -L "$dst" ] || [ ! -f "$dst" ]; }; then
      seal_release_aside "$dst" "$sid.prev" || return 1
    fi
    if seal_absent "$dst"; then
      at=$(date -u +%Y-%m-%dT%H:%M:%S.000Z 2>/dev/null) || at=
      [[ $at =~ $SEAL_RE_AT ]] || at='1970-01-01T00:00:00.000Z'
      seal_write_record "$dst" "{\"created_at\":\"$at\",\"run_id\":\"$SEAL_CLEAR_RUN_UNKNOWN\",\"schema\":\"bb.seal/1\",\"session_id\":\"$sid\"}" || return 1
    fi
  fi
  if [ -L "$d" ]; then
    seal_release_aside "$d" "$sid.dir" || return 1
    return 0
  fi
  seal_release_aside "$d/seal.json" "$sid.seal" || return 1
  seal_release_unmark "$sid"
  return 0
}

seal_release_remaining() {
  # 一段目がフックの判定を起動する記録の残り（封印・診断区間の印・pending・/clear の持ち越しの記録）を数えて表示する
  local m seals=0 windows=0 pendings=0 handoffs=0
  for m in "$SEAL_BASE"/control/*/seal.json; do
    { [ -e "$m" ] || [ -L "$m" ]; } && seals=$((seals + 1))
  done
  for m in "$SEAL_BASE"/control/*/window.json; do
    { [ -e "$m" ] || [ -L "$m" ]; } && windows=$((windows + 1))
  done
  for m in "$SEAL_BASE"/pending/*.json; do
    { [ -e "$m" ] || [ -L "$m" ]; } && pendings=$((pendings + 1))
  done
  for m in "$SEAL_BASE/$SEAL_CLEAR_DIR"/ended/*.json; do
    { [ -e "$m" ] || [ -L "$m" ]; } && handoffs=$((handoffs + 1))
  done
  if [ $((seals + windows + pendings + handoffs)) -eq 0 ]; then
    seal_say "残っている記録はありません（ふだんの道具の呼び出しでは、フックの判定は起動しません）"
    return 0
  fi
  seal_say "残っている記録: 封印 $seals 件・診断区間の印 $windows 件・pending $pendings 件・/clear の持ち越しの記録 $handoffs 件（診断中のセッションのものか、読めない記録です。読めない記録の扱いは references/ops/incident.md の 4 章）"
}

seal_release_main() {
  # 残った封印を外す利用者の命令（release）。終了コード: 0（外した・外すものが無い・外さなかった）、1（ホームか置き場所を確かめられない）、
  # 2（端末でない・Claude Code の中からの起動なので、一覧だけを出して何も変えない）
  local d sid i=0 n=0 kind state answer released=0 content run created
  local -a dirs=() kinds=()
  seal_scrub_env
  if ! seal_home; then
    seal_note "ホーム（HOME・USERPROFILE）を確かめられないので、何も変えません"
    exit 1
  fi
  SEAL_BASE="$SEAL_HOME/.claude/.local/plugins/$SEAL_PLUGIN_NAME"
  SEAL_SID=
  seal_safe_env "$PWD" "${CLAUDE_PROJECT_DIR:-}"
  if seal_absent "$SEAL_BASE"; then
    seal_say "$SEAL_PLUGIN_NAME: 封印の記録はありません（外すものはありません）"
    exit 0
  fi
  if ! seal_plain_dir "$SEAL_BASE" || { ! seal_absent "$SEAL_BASE/control" && ! seal_plain_dir "$SEAL_BASE/control"; } ||
    { ! seal_absent "$SEAL_BASE/sealed-ended" && ! seal_plain_dir "$SEAL_BASE/sealed-ended"; }; then
    seal_note "制御面の置き場所（基点・control・sealed-ended）がリンクかフォルダでないので、何も変えません（references/ops/incident.md の 4 章の手順で確かめてください）"
    exit 1
  fi
  seal_release_targets
  # 残っていても判定を変えない記録（期限切れの診断区間の印・期限切れの pending・古い持ち越しの記録）を先に片づける
  seal_tidy
  seal_say "$SEAL_PLUGIN_NAME: 残った封印を確かめます"
  if [ $((SEAL_TIDY_MARKERS + SEAL_TIDY_PENDINGS + SEAL_TIDY_HANDOFF)) -gt 0 ]; then
    seal_say "片づけた記録: 期限切れの診断区間の印 $SEAL_TIDY_MARKERS 件・期限切れの pending $SEAL_TIDY_PENDINGS 件・古い /clear の持ち越しの記録 $SEAL_TIDY_HANDOFF 件"
  fi
  for d in "$SEAL_BASE"/control/*; do
    if ! [ -e "$d/seal.json" ] && ! [ -L "$d/seal.json" ]; then
      continue
    fi
    i=$((i + 1))
    sid=${d##*/}
    content=
    run=
    created=
    kind=broken
    if seal_plain_dir "$d" && [ -f "$d/seal.json" ] && [ ! -L "$d/seal.json" ]; then
      IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$d/seal.json"
      if [[ $content == *"\"session_id\":\"$sid\""* ]] && [[ $content =~ $SEAL_RE_RUN ]]; then
        run=${BASH_REMATCH[1]}
        kind=ok
      fi
      if [[ $content =~ $SEAL_RE_SEAL_AT ]]; then
        created=${BASH_REMATCH[1]}
      fi
    fi
    if [ -e "$d/window.json" ] || [ -L "$d/window.json" ]; then
      state=window
    elif [ "$kind" = ok ]; then
      state="外せます（再開すると封印が掛け直されます）"
    else
      state="壊れた封印です（脇へ移して外します。再開すると、実行の分からない封印が掛け直されます）"
    fi
    seal_show "$sid"
    seal_say "[$i] session_id: $SEAL_SHOWN"
    seal_say "    封印を置いた時刻（UTC）: ${created:-読めません}"
    seal_say "    実行の ID: ${run:-読めません}"
    if [ -n "$run" ]; then
      seal_show "$SEAL_BASE/work/$run"
      if seal_plain_dir "$SEAL_BASE/work/$run"; then
        seal_say "    作業フォルダ: $SEAL_SHOWN"
      else
        seal_say "    作業フォルダ: $SEAL_SHOWN（ありません）"
      fi
      if seal_state_target "$run"; then
        seal_show "$SEAL_TARGET"
        seal_say "    対象: $SEAL_SHOWN"
      fi
    fi
    if [ "$state" = window ]; then
      seal_say "    状態: 診断区間の印があるので外しません（診断を終えるか、印の期限が切れてから）"
      continue
    fi
    seal_say "    状態: $state"
    dirs[${#dirs[@]}]=$d
    kinds[${#kinds[@]}]=$kind
  done
  if [ "$i" -eq 0 ]; then
    seal_say "残った封印はありません"
    seal_release_remaining
    exit 0
  fi
  if [ "${#dirs[@]}" -eq 0 ]; then
    seal_say "外せる封印はありません"
    seal_release_remaining
    exit 0
  fi
  if ! seal_tty_ok; then
    seal_say "確かめの入力は、Claude Code の外の端末でだけ受け付けます（標準入力と標準出力が端末で、Claude Code の中からの起動でないとき）。何も変えていません"
    exit 2
  fi
  seal_say "診断中か、診断の後に開いたままのセッションの封印は外さないでください（外すと、そのセッションでフックが道具の呼び出しを止めなくなります）"
  while [ "$n" -lt "${#dirs[@]}" ]; do
    d=${dirs[$n]}
    kind=${kinds[$n]}
    n=$((n + 1))
    seal_show "${d##*/}"
    printf '%s の封印を外しますか（外すときは %s と入力して Enter）: ' "$SEAL_SHOWN" "$SEAL_RELEASE_YES"
    answer=
    IFS= read -r answer || answer=
    # 行の終わりの CR（Windows の端末・入力の形）だけを外して比べる
    answer=${answer%$'\r'}
    if [ "$answer" != "$SEAL_RELEASE_YES" ]; then
      seal_say "外しませんでした"
      continue
    fi
    if seal_release_one "$d" "$kind"; then
      released=$((released + 1))
      seal_say "外しました（sealed-ended へ移しました。このセッションを再開すると封印が掛け直されます）"
    else
      seal_say "外せませんでした（診断区間の印ができたか、置き場所か移し先を確かめられません。references/ops/incident.md の 4 章の手順で確かめてください）"
    fi
  done
  seal_say "外した封印: $released 件"
  seal_release_remaining
  exit 0
}

seal_main() {
  local event=${1:-} rc
  case $event in
    end | start) ;;
    release) seal_release_main ;;
    *) exit 0 ;;
  esac
  seal_self_path
  # 最初の外部の命令より前に、環境から bb.sh と同じ集合を消す
  seal_scrub_env
  # 先頭 4 KB（NUL で止まった入力は使わない）
  IFS= read -r -d '' -n "$SEAL_HEAD_MAX" SEAL_HEAD
  rc=$?
  if [ "$rc" -eq 0 ] && [ "${#SEAL_HEAD}" -lt "$SEAL_HEAD_MAX" ]; then
    exit 0
  fi
  # ホームを確かめられなければ何もしない
  seal_home || exit 0
  SEAL_BASE="$SEAL_HOME/.claude/.local/plugins/$SEAL_PLUGIN_NAME"
  # 最初の外部の命令より前に、PATH から空と相対の項目と、入り口の作業ディレクトリ・
  # CLAUDE_PROJECT_DIR・入力の cwd の下の項目を除き、cwd を基点にする（作業ディレクトリ〔対象のリポジトリのこともある〕とその下の bin などに
  # 置かれた date・mkdir・mv・rm を動かさない。根は除く場所にしない）
  seal_input_cwd
  seal_safe_env "$PWD" "${CLAUDE_PROJECT_DIR:-}" "$SEAL_CWD"
  # session_id は先頭の鍵か、鍵の順に頼らずに入力の中にちょうど 1 回ある鍵から取る（end も start と同じ）。「.」で始まる値は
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
  # 最初の外部の命令より前に、制御面の診断区間の印の対象と、このセッションの実行の対象の実体パスも PATH から除く（seal_targets）
  seal_targets
  if [ -z "$SEAL_SID" ]; then
    # session_id を決められない end は「分からない」の記録を確かめる（start は封印を作る先が無いので何もしない）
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
