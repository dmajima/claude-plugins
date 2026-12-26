#!/usr/bin/env bash
# 残った封印を外す利用者の命令（release）。利用者が Claude Code の外の端末で打つ。フックからは起動しない（封印の移し・戻し・持ち越しは seal.mjs）
#     bash -p "<プラグイン>/scripts/hooks/seal.sh" release
#   判定を変えない残った記録を先に片づけ（端末かどうかによらない。片づけるのは SessionStart のフックと同じ記録だけ）、残った封印の一覧（session_id・
#   封印を置いた時刻・実行の ID・作業フォルダ・対象・開いたままのセッションの手がかり）を見せ、封印ごとに確かめの入力を受けたものだけを SessionEnd の
#   フックと同じ扱い（sealed-ended/{sid}.json へ移す。再開したセッションには SessionStart が掛け直す）にし、外した事実を sealed-ended/released/ に
#   時刻つきで残す。手がかり（再開した印・封印を置いてから 8 時間の内・会話の記録の 8 時間の内の更新・会話の記録が見つからない。時刻を比べ
#   られないとき・セッションのフォルダか封印がリンクのとき・会話の記録を確かめられないときも手がかりとみなす）のある封印は、yes でなく
#   session_id の先頭 8 文字の入力を求める。診断区間の印のあるセッションと、/clear の続きのセッションの封印が
#   control にある前のセッション（carried_from）は外さない（続きのセッションの封印を同じ実行の中で外したときだけ、後から聞く）。標準入力と
#   標準出力が端末でないとき・Claude Code の中から起動されたとき（CLAUDECODE がある）は、一覧を出さず（ほかの顧客の対象の場所を会話に
#   入れない）、残った封印の件数と案内だけを出して封印を外さない（終了コード 2。
#   モデルの Bash の道具からは確かめを受け付けない。封印したセッションの Bash はフックが止める）。壊れた封印（リンク・通常のファイルでない・
#   読めない・別のセッションの中身）とリンクのセッションのフォルダは、sealed-ended/broken/ へ名前を変えて移し（中身には触れない）、
#   sealed-ended/{sid}.json が無ければ実行の分からない封印（SEAL_CLEAR_RUN_UNKNOWN）を書く（再開したときに封印が掛け直される）
# - 外部の命令（mv・mkdir・rm・date・touch）は、すべて command -p で引く（標準の PATH の命令だけ。同じ名前の関数も飛ばす）。PATH の中身
#   （作業ディレクトリ・対象の下の bin・有効にした venv など）によらず標準の場所の命令だけが動くので、PATH を整えない。今の時刻は bash 5 以降は
#   組み込みの EPOCHSECONDS を使う。最初に組み込みの cd / で入り口の作業ディレクトリから離れ（以後の子の処理がつながらないネットワークの場所を
#   作業ディレクトリにしない）、ほかの場所へは cd しない
# - 移すのはリンクでない通常のファイルだけ。基点から置き場所までのフォルダがリンクなら移さない。移し先に何かあれば脇へ移してから移す
# - sealed-ended は消さない（ローカルデータの削除は手動。外した事実の記録 sealed-ended/released/ も同じ）
# - ホームは bb.sh と同じ規則（seal_home。MSYS・Cygwin は USERPROFILE だけ）。確かめられなければ何も変えない
# - release のほかの引数では、何もせずに 0 で終える
# bash 3.2 の書き方に限る
# 試験は「source seal.sh --source-only」で関数の定義だけを読み込める

umask 077
LC_ALL=C
IFS=$' \t\n'

# 本プラグインの名前（このファイルではここだけに書く。表示と標準エラーの行の接頭辞・基点の綴りに使う。core/names.py の
# PLUGIN_NAME と同じ値で、checks/naming.py が確かめる）
SEAL_PLUGIN_NAME='anaguma'

# 封印の run_id（入れ子の無い正規の JSON の 1 行）と、値だけの run_id の形
SEAL_RE_RUN='"run_id":"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'
SEAL_RE_RUN_ONLY='^r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
SEAL_FILE_MAX=65536
# /clear の持ち越しの記録の置き場所（制御面の下。書くのは seal.mjs）と、片づける記録の古さ（秒。records.mjs の keepFor と同じ。試験で一致を
# 確かめる）
SEAL_CLEAR_DIR=clear-handoff
SEAL_CLEAR_KEEP_S=120
SEAL_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
SEAL_RE_AT='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.000Z$'
SEAL_RE_SID_NAME='^[A-Za-z0-9._-]{1,128}$'
SEAL_RE_REC_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
# 持ち越した封印の前の session_id（bb.seal/1 の任意の欄）
SEAL_RE_CARRIED='"carried_from":"([A-Za-z0-9._-]{1,128})"'
# 実行の分からない封印の run_id（どの実行にも当たらない形）
SEAL_CLEAR_RUN_UNKNOWN='r00000000T000000Z-00000000'
# 再開した印の名前（control/{sid}/ の下。在るだけで印。種類・中身によらない）
SEAL_RESUMED_NAME=resumed
# 残った記録の片づけ（seal_tidy。records.mjs の tidy と同じ規則・同じ値。試験で一致を確かめる）: 診断区間の印の作成と期限の欄・
# 作成からの上限（秒）・pending の期限（秒より下は読まない）
SEAL_RE_W_CREATED='"created_epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_RE_W_EXPIRES='"expires_epoch":(0|[1-9][0-9]{0,11})[,}]'
SEAL_WINDOW_MAX_S=28800
SEAL_RE_PENDING_AT='"expires_at":"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(\.[0-9]{1,6})?Z"'
# 対象の実体パス（state.json の target_realpath。逃がしの綴りのまま）と、state.json を読む上限（バイト）
SEAL_RE_TARGET='"target_realpath":"(([^"\\]|\\.)*)"'
SEAL_STATE_MAX=262144
# 一覧に出す封印を置いた時刻（bb.seal/1 の created_at）
SEAL_RE_SEAL_AT='"created_at":"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z)"'
# 確かめの答え（この語だけを外す答えとして受け付ける。開いたままのセッションの手がかりのある封印は、代わりに session_id の
# 先頭の SEAL_RELEASE_TYPED 文字〔それより短い session_id は全部〕を受け付ける）
SEAL_RELEASE_YES=yes
SEAL_RELEASE_TYPED=8
# 開いたままのセッションの手がかりの時間（秒。封印を置いてからと、会話の記録の最後の更新から。診断区間の最長〔SEAL_WINDOW_MAX_S〕と同じ
# 値で、seal.mjs の recent とも同じ。試験で一致を確かめる）
SEAL_RECENT_S=28800
# 外した事実の記録の置き場所（sealed-ended の下。読む処理は無い）と形
SEAL_RELEASED_DIR=released
SEAL_RELEASED_SCHEMA=bb.seal-released/1

SEAL_BASE=
SEAL_HOME=
# 時刻を比べる基準のファイル（更新時刻が今 − SEAL_RECENT_S 秒。seal_ref_make が作り、seal_ref_drop が消す。作れなければ空）と、
# touch -t の時刻の綴り・ISO の時刻の綴り（seal_stamp_of・seal_iso_of）
SEAL_REF=
SEAL_REF_TRIED=
# 壊れた /clear の持ち越しの記録の古さを比べる基準のファイル（更新時刻が今 − SEAL_CLEAR_KEEP_S 秒。seal_tidy が 1 回ごとに作って消す。
# SEAL_REF とは別のもの。作れなければ空）
SEAL_CLEAR_REF=
SEAL_STAMP=
SEAL_ISO=
SEAL_CIVIL=
# /clear の続きのセッションの封印の carried_from の一覧（「 前の sid:続きの sid 」を並べる。seal_chain_scan）と、引いた続きの session_id
SEAL_PREDS=' '
SEAL_SUCC=
# 開いたままのセッションの手がかり（seal_clues）: 再開した印・封印を置いてから SEAL_RECENT_S 秒の内（1・空・?）・会話の記録の更新
# （recent・old・none・?）・手がかりの数
SEAL_C_LINK=
SEAL_C_RESUMED=
SEAL_C_SEAL=
SEAL_C_TALK=
SEAL_C_ANY=
# 会話の記録を探す場所（seal_talk_roots。ok か unknown。空はまだ確かめていない）と、使える CLAUDE_CONFIG_DIR の綴り（seal_config_root）。
# 綴りの部分の並びとそろえた綴り（seal_parts_of・seal_squeeze）
SEAL_TALK_STATE=
SEAL_TALK_ROOTS=()
SEAL_CFG=
SEAL_PARTS=()
SEAL_SQUEEZED=
# 外せる封印の一覧（control/{sid} の綴り・種類・run_id・手がかりがあれば 1）と、外した数
SEAL_DIRS=()
SEAL_KINDS=()
SEAL_RUNS=()
SEAL_TYPED=()
SEAL_RELEASED=0
# 今の時刻（秒。読めなければ空）・片づけ（seal_tidy）で消した記録の数（表示に使う）・脇へ移した数（名前の通し番号）・読んだ対象の実体パス
# （seal_target_of）・暦の日付から求めた時刻（seal_epoch_of）・診断区間の印の期限（seal_marker_deadline_of）・端末に出す値（seal_show）
SEAL_NOW=
SEAL_TIDY_MARKERS=0
SEAL_TIDY_PENDINGS=0
SEAL_TIDY_HANDOFF=0
SEAL_ASIDE_N=0
SEAL_TARGET=
SEAL_EPOCH=
SEAL_DEADLINE=
SEAL_SHOWN=

seal_note() {
  printf '%s: %s\n' "$SEAL_PLUGIN_NAME" "$1" >&2
}

seal_home() {
  # ホームの決め方（bb.sh の bb_init_paths・guard.py の bash_home と
  # 同じ規則。試験で一致を確かめる）: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない。python の Path.home() と同じ場所）。
  # Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが在れば HOME の値は作業ディレクトリの
  # 下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（1）。POSIX は
  # HOME（空なら確かめられない）。絶対パスでなければ確かめられない。区切りを / にした値を SEAL_HOME に入れる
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
  # 外部の命令（mv・mkdir・rm・date・touch）を起動する前に bb.sh と同じ集合を消す（LD_ と DYLD_ は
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
  # $1 が無ければ作る（標準の PATH の mkdir）。リンクでないフォルダになれば 0
  if seal_absent "$1"; then
    command -p mkdir -- "$1" 2>/dev/null
  fi
  seal_plain_dir "$1"
}

seal_move() {
  # $1 移す元（リンクでない通常のファイル）  $2 移し先（何も無いこと）。標準の PATH の mv で移せたら 0
  if [ ! -f "$1" ] || [ -L "$1" ]; then
    return 1
  fi
  seal_absent "$2" || return 1
  command -p mv -f -- "$1" "$2" 2>/dev/null || return 1
  seal_absent "$1" && [ -f "$2" ] && [ ! -L "$2" ]
}

seal_target_of() {
  # $1 記録の中身（state.json）。target_realpath の文字列の値（\\ と \/ だけを戻す。ほかの逃がしがあれば使わない）を SEAL_TARGET に入れて 0。
  # 欄が無い・null・空・読めなければ 1。release の一覧に出すだけで、その場所には触れない（cd しない）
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

seal_remove_file() {
  # $1 を消す（標準の PATH の rm。リンクならリンクだけ。フォルダは消さない）。消えた・無いなら 0
  if [ -d "$1" ] && [ ! -L "$1" ]; then
    return 1
  fi
  command -p rm -f -- "$1" 2>/dev/null
  seal_absent "$1"
}

seal_now() {
  # 今の時刻（秒）を SEAL_NOW に入れる（読めなければ空）。bash 5 以降は
  # 組み込みの EPOCHSECONDS（環境の値と代入で上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ標準の PATH の
  # date を起動する（bash 3.2・4 の EPOCHSECONDS はただの変数で、環境から入り得るので読まない）
  SEAL_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && SEAL_NOW=${EPOCHSECONDS:-}
  if ! [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]]; then
    SEAL_NOW=$(command -p date -u +%s 2>/dev/null) || SEAL_NOW=
    [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]] || SEAL_NOW=
  fi
}

# ---- 残った記録の片づけ（records.mjs の tidy と同じ規則）----

seal_epoch_of() {
  # $1〜$6 UTC の年・月・日・時・分・秒（10 進の数字の並び）を時刻（秒）にして SEAL_EPOCH に入れる（組み込みの算術だけ）。
  # 値の範囲が違えば 1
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
  # 期限の内か読めなければ、元の場所が空いているときだけ戻し、元の場所に新しい印があれば移した古い印を消す
  # （外部の命令は標準の PATH の mv・rm）
  local m=$1 tmp content
  tmp="${m%/window.json}/.window.json.tidy.$$.$RANDOM"
  seal_absent "$tmp" || return 0
  command -p mv -f -- "$m" "$tmp" 2>/dev/null || return 0
  content=
  if [ -f "$tmp" ] && [ ! -L "$tmp" ]; then
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$tmp"
  fi
  if seal_marker_deadline_of "$content" && [ "$SEAL_NOW" -gt "$SEAL_DEADLINE" ]; then
    command -p rm -f -- "$tmp" 2>/dev/null
    SEAL_TIDY_MARKERS=$((SEAL_TIDY_MARKERS + 1))
    return 0
  fi
  if seal_absent "$m"; then
    command -p mv -f -- "$tmp" "$m" 2>/dev/null
    return 0
  fi
  command -p rm -f -- "$tmp" 2>/dev/null
  return 0
}

seal_tidy_leftovers() {
  # 片づけが途中で終わって残った診断区間の印の一時の名前（control/*/.window.json.tidy.*。対象の場所を含む）のうち、リンクでない通常の
  # ファイルで、今の版の印として期限を過ぎたもの（古いもの）だけを消す（1 つ数える）。期限の内・読めない・版の違うもの（読む間に書き直された印が
  # 戻されずに残った形）は消さない。基準のファイル（.seal-ref.<時刻>.*）の残りのうち、名前の時刻が 60 秒より前のリンクでない通常のファイルも
  # 消す（外部の命令は標準の PATH の rm）
  local f content name rest
  local -a dead=()
  for f in "$SEAL_BASE"/control/*/.window.json.tidy.*; do
    seal_plain_dir "$SEAL_BASE/control" || break
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    seal_plain_dir "${f%/*}" || continue
    content=
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$f"
    if seal_marker_deadline_of "$content" && [ "$SEAL_NOW" -gt "$SEAL_DEADLINE" ]; then
      dead[${#dead[@]}]=$f
    fi
  done
  for f in "$SEAL_BASE"/.seal-ref.*; do
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    name=${f##*/}
    rest=${name#.seal-ref.}
    rest=${rest%%.*}
    [[ $rest =~ $SEAL_RE_EPOCH ]] || continue
    [ $((SEAL_NOW - rest)) -gt 60 ] && dead[${#dead[@]}]=$f
  done
  [ "${#dead[@]}" -gt 0 ] || return 0
  command -p rm -f -- "${dead[@]}" 2>/dev/null
  for f in "${dead[@]}"; do
    case $f in
      */.window.json.tidy.*) seal_absent "$f" && SEAL_TIDY_MARKERS=$((SEAL_TIDY_MARKERS + 1)) ;;
    esac
  done
  return 0
}

seal_tidy() {
  # 残っていても判定を変えない記録を片づける（消すと、フックの登録の目印に当たらなくなる）。消すのは、期限切れの診断区間の印（control/*/window.json。
  # どのセッションのものも。フォルダがリンクでなく、印がリンクでない通常のファイルで、今の版の形の期限を過ぎたもの。その印のセッションでも
  # 診断区間の外として扱われる記録で、封印は別の記録なので触れない）・片づけの途中で残った期限切れの印の一時の名前（seal_tidy_leftovers）・
  # 期限切れの pending（pending/*.json。bb.pending/1 の expires_at の切り捨てた秒より今が後）・/clear の持ち越しの記録のうち、置き場所が
  # リンクでないフォルダで、読めるリンクでない通常のファイルで、時間の 2 倍（SEAL_CLEAR_KEEP_S）より古いもの（ended と started）。版の違う
  # 記録・封印・sealed-ended・再開した印は消さない。壊れた持ち越しの記録（通常のファイルでない・リンク・読めない・時刻の無いもの）は消さず、
  # 更新から SEAL_CLEAR_KEEP_S 秒を過ぎたものだけを clear-handoff/broken/ へ名前を変えて移す（それまでは、/clear の SessionStart と PreToolUse が
  # 一度は結ぶ。更新の古さは今 − SEAL_CLEAR_KEEP_S 秒の基準のファイルとの [ -nt ] で比べ、リンクは指す先の更新時刻で見る〔先の無いリンクは
  # 古いとして移す〕。基準のファイルを作れなければ移さない。移せなければ標準エラーの 1 行）。今の時刻を読めなければ何もしない。外部の命令は
  # 標準の PATH の mv・rm・touch だけ（PATH を整えず、どこへも cd しない）
  local m p rec kind item content dir i dst
  local -a dead=() broken=() broken_kind=()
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
  seal_tidy_leftovers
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
      command -p rm -f -- "${dead[@]}" 2>/dev/null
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
        seal_absent "$rec" && continue
        content=
        if [ -f "$rec" ] && [ ! -L "$rec" ]; then
          IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$rec"
          if [[ $content =~ $SEAL_RE_REC_EPOCH ]]; then
            seal_old "${BASH_REMATCH[1]}" && dead[${#dead[@]}]=$rec
            continue
          fi
        fi
        # 壊れた記録（通常のファイルでない・リンク・読めない・時刻が無い）。古さは移すときに基準のファイルと比べる
        broken[${#broken[@]}]=$rec
        broken_kind[${#broken_kind[@]}]=$kind
      done
    done
    if [ "${#dead[@]}" -gt 0 ]; then
      command -p rm -f -- "${dead[@]}" 2>/dev/null
      for item in "${dead[@]}"; do
        seal_absent "$item" && SEAL_TIDY_HANDOFF=$((SEAL_TIDY_HANDOFF + 1))
      done
    fi
    if [ "${#broken[@]}" -gt 0 ] && seal_clear_ref_make; then
      i=0
      while [ "$i" -lt "${#broken[@]}" ]; do
        rec=${broken[$i]}
        kind=${broken_kind[$i]}
        i=$((i + 1))
        # 更新が基準より新しい（SEAL_CLEAR_KEEP_S 秒の内の）記録は残す（/clear の SessionStart と PreToolUse が一度は結ぶ）
        [ "$rec" -nt "$SEAL_CLEAR_REF" ] && continue
        seal_absent "$rec" && continue
        if ! seal_make_dir "$dir/broken"; then
          seal_note "/clear の持ち越しの壊れた記録を脇へ移せません"
          break
        fi
        dst="$dir/broken/$kind.${rec##*/}.$SEAL_NOW.$$.t$i"
        if seal_absent "$dst" && command -p mv -f -- "$rec" "$dst" 2>/dev/null; then
          SEAL_TIDY_HANDOFF=$((SEAL_TIDY_HANDOFF + 1))
        else
          seal_note "/clear の持ち越しの壊れた記録を脇へ移せません"
        fi
      done
      command -p rm -f -- "$SEAL_CLEAR_REF" 2>/dev/null
      SEAL_CLEAR_REF=
    fi
  fi
  return 0
}

seal_clear_ref_make() {
  # 壊れた /clear の持ち越しの記録の古さを比べる基準のファイル（更新時刻が今 − SEAL_CLEAR_KEEP_S 秒）を、基点の下の一時の名前
  # （.seal-ref.<今の時刻>.<PID>.<乱数>。登録の目印に当たらず、残っても seal_tidy_leftovers が片づける）に作り、SEAL_CLEAR_REF に入れて 0。
  # 作れなければ空で 1（移さない側）。seal_ref_make（SEAL_RECENT_S 秒の SEAL_REF。1 回だけ作る）とは別のもの。外部の命令は標準の PATH の
  # touch で、TZ=UTC0 で -t の時刻を UTC として読ませる
  local f
  SEAL_CLEAR_REF=
  [ -n "$SEAL_NOW" ] && [ "$SEAL_NOW" -gt "$SEAL_CLEAR_KEEP_S" ] || return 1
  seal_plain_dir "$SEAL_BASE" || return 1
  f="$SEAL_BASE/.seal-ref.$SEAL_NOW.$$.$RANDOM"
  seal_absent "$f" || return 1
  seal_stamp_of $((SEAL_NOW - SEAL_CLEAR_KEEP_S))
  if ! TZ=UTC0 command -p touch -t "$SEAL_STAMP" -- "$f" 2>/dev/null || [ ! -f "$f" ] || [ -L "$f" ]; then
    seal_absent "$f" || command -p rm -f -- "$f" 2>/dev/null
    return 1
  fi
  SEAL_CLEAR_REF=$f
}

# ---- 開いたままのセッションの手がかり ----

seal_civil_of() {
  # $1 時刻（秒。0 以上の整数）の UTC の年・月・日・時・分・秒を SEAL_CIVIL に「年 月 日 時 分 秒」で入れる（組み込みの算術だけ。日の数から
  # 暦の日付を求める）
  local s=$1 days sod z era doe yoe y doy mp d m
  days=$((s / 86400))
  sod=$((s % 86400))
  z=$((days + 719468))
  era=$((z / 146097))
  doe=$((z - era * 146097))
  yoe=$(((doe - doe / 1460 + doe / 36524 - doe / 146096) / 365))
  y=$((yoe + era * 400))
  doy=$((doe - (365 * yoe + yoe / 4 - yoe / 100)))
  mp=$(((5 * doy + 2) / 153))
  d=$((doy - (153 * mp + 2) / 5 + 1))
  if [ "$mp" -lt 10 ]; then
    m=$((mp + 3))
  else
    m=$((mp - 9))
  fi
  [ "$m" -le 2 ] && y=$((y + 1))
  SEAL_CIVIL="$y $m $d $((sod / 3600)) $((sod % 3600 / 60)) $((sod % 60))"
}

seal_stamp_of() {
  # $1 時刻（秒）。touch -t の形（CCYYMMDDhhmm.SS。UTC として読ませる）を SEAL_STAMP に入れる
  local -a c
  seal_civil_of "$1"
  c=($SEAL_CIVIL)
  printf -v SEAL_STAMP '%04d%02d%02d%02d%02d.%02d' "${c[0]}" "${c[1]}" "${c[2]}" "${c[3]}" "${c[4]}" "${c[5]}"
}

seal_iso_of() {
  # $1 時刻（秒）。UTC の YYYY-MM-DDTHH:MM:SS.000Z（core/jsonio の iso_utc と同じ形）を SEAL_ISO に入れる
  local -a c
  seal_civil_of "$1"
  c=($SEAL_CIVIL)
  printf -v SEAL_ISO '%04d-%02d-%02dT%02d:%02d:%02d.000Z' "${c[0]}" "${c[1]}" "${c[2]}" "${c[3]}" "${c[4]}" "${c[5]}"
}

seal_ref_make() {
  # 時刻を比べる基準のファイル（更新時刻が今 − SEAL_RECENT_S 秒）を基点の下の一時の名前（.seal-ref.<今の時刻>.<PID>.<乱数>。登録の目印に
  # 当たらない）に作り、SEAL_REF に入れて 0（1 回だけ試す。作れなければ空で 1）。外部の命令は標準の PATH の touch で、TZ=UTC0 で -t の時刻を
  # UTC として読ませる（[ -nt ] で、更新が SEAL_RECENT_S 秒の内かを比べる。中身は読まない）
  local f
  [ -n "$SEAL_REF" ] && return 0
  [ -z "$SEAL_REF_TRIED" ] || return 1
  SEAL_REF_TRIED=1
  seal_now
  [ -n "$SEAL_NOW" ] && [ "$SEAL_NOW" -gt "$SEAL_RECENT_S" ] || return 1
  seal_plain_dir "$SEAL_BASE" || return 1
  f="$SEAL_BASE/.seal-ref.$SEAL_NOW.$$.$RANDOM"
  seal_absent "$f" || return 1
  seal_stamp_of $((SEAL_NOW - SEAL_RECENT_S))
  if ! TZ=UTC0 command -p touch -t "$SEAL_STAMP" -- "$f" 2>/dev/null || [ ! -f "$f" ] || [ -L "$f" ]; then
    seal_absent "$f" || command -p rm -f -- "$f" 2>/dev/null
    return 1
  fi
  SEAL_REF=$f
}

seal_ref_drop() {
  # 基準のファイルを消す（作っていなければ何もしない）
  [ -n "$SEAL_REF" ] || return 0
  command -p rm -f -- "$SEAL_REF" 2>/dev/null
  SEAL_REF=
}

seal_chain_scan() {
  # control にある封印（リンクでない通常のファイルで、フォルダがリンクでなく、中の session_id がそのフォルダの名前のもの）の carried_from
  # （/clear の前のセッション）を集め、SEAL_PREDS に「 前の sid:続きの sid 」を空白で並べる（組み込みの読みだけ）
  local m sid content
  SEAL_PREDS=' '
  for m in "$SEAL_BASE"/control/*/seal.json; do
    [ -f "$m" ] && [ ! -L "$m" ] || continue
    sid=${m%/seal.json}
    sid=${sid##*/}
    [[ $sid =~ $SEAL_RE_SID_NAME ]] || continue
    seal_plain_dir "$SEAL_BASE/control/$sid" || continue
    content=
    IFS= read -r -d '' -n "$SEAL_FILE_MAX" content 2>/dev/null <"$m"
    [[ $content == *"\"session_id\":\"$sid\""* ]] || continue
    [[ $content =~ $SEAL_RE_CARRIED ]] || continue
    [ "${BASH_REMATCH[1]}" != "$sid" ] || continue
    SEAL_PREDS="$SEAL_PREDS${BASH_REMATCH[1]}:$sid "
  done
}

seal_successor() {
  # $1 session_id。SEAL_PREDS（seal_chain_scan）で $1 を前のセッションとする続きのセッションがあれば、その session_id を SEAL_SUCC に入れて 0
  local rest
  SEAL_SUCC=
  case $SEAL_PREDS in
    *" $1:"*) ;;
    *) return 1 ;;
  esac
  rest=${SEAL_PREDS#*" $1:"}
  SEAL_SUCC=${rest%% *}
  return 0
}

seal_parts_of() {
  # $1 綴り（区切りは /）。/ で区切った空でない部分を SEAL_PARTS に並べる（続いた区切り・末尾の区切りは数えない。組み込みの単語の分割
  # だけで、長い綴りでも長さに比例する時間）
  local IFS=/ part
  local -a raw=()
  SEAL_PARTS=()
  set -f
  raw=($1)
  set +f
  for part in "${raw[@]}"; do
    [ -z "$part" ] || SEAL_PARTS[${#SEAL_PARTS[@]}]=$part
  done
}

seal_squeeze() {
  # $1 / かドライブ文字の部分で始まる綴り（区切りは /）。続いた / を 1 つにし、末尾の / を外した綴り（/ だけの綴りはそのまま）を
  # SEAL_SQUEEZED に、部分の並びを SEAL_PARTS に入れる（B01 の _slashed と同じそろえ方）
  seal_parts_of "$1"
  if [ "${#SEAL_PARTS[@]}" -eq 0 ]; then
    SEAL_SQUEEZED=/
    return 0
  fi
  printf -v SEAL_SQUEEZED '/%s' "${SEAL_PARTS[@]}"
  case $1 in
    /*) ;;
    *) SEAL_SQUEEZED=${SEAL_SQUEEZED#/} ;;
  esac
}

seal_automount() {
  # $1 / で始まる綴り。. と .. を字句どおりに解いた経路（解く途中を含む。区切りは / だけ。根の上は根）が、自動マウントの場所（/net か、その下。
  # 大文字小文字によらない）に入れば 0（綴りだけ。その場所に触れない。B01 の netspell.path_network と同じ規則）
  local part depth=0 first= rc
  seal_parts_of "$1"
  for part in "${SEAL_PARTS[@]}"; do
    case $part in
      .) ;;
      ..)
        [ "$depth" -gt 0 ] && depth=$((depth - 1))
        [ "$depth" -gt 0 ] || first=
        ;;
      *)
        [ "$depth" -gt 0 ] || first=$part
        depth=$((depth + 1))
        ;;
    esac
    if [ -n "$first" ]; then
      shopt -s nocasematch
      [[ $first == net ]]
      rc=$?
      shopt -u nocasematch
      [ "$rc" -eq 0 ] && return 0
    fi
  done
  return 1
}

seal_config_root() {
  # $1 CLAUDE_CONFIG_DIR の値（空でない）。会話の記録を探す場所として使えるなら、その綴り（ホームのそろえた綴り + / + 残りの部分）を
  # SEAL_CFG に入れて 0。確かめられないなら 1（その場所に触れない。接続を起こさない）。B01 の _config_root と同じ規則:
  # - 先頭の 2 文字がどちらも区切り（/ と \ のどちらも区切り。ネットワークや装置の場所）か、区切り・? 2 つ・区切りで始まる（NT の名前空間）なら
  #   使わない
  # - MSYS・Cygwin: \ を / にして、ドライブ文字の絶対パス（C:/...）だけを使う。区切り 1 つで始まる綴りは使わない（MSYS は Git の置き場所の
  #   下と読み、Claude Code はドライブの根の下と読むので、別の場所を見てしまう）。相対・ドライブ相対（C:x）も使わない
  # - ほかの OS: / で始まる綴りだけを使い（\ は区切りでない）、. と .. を字句どおりに解いた経路が自動マウントの場所（/net）に入るものは使わない
  # - ホーム（SEAL_HOME。リンクを解かない綴り）の下だけを使う（続いた区切りと末尾の区切りをそろえて比べる。Windows と macOS は英字の大文字
  #   小文字によらない）。ホームの外は使わない（対象の設定の環境変数で値を変えられても、ホームの外の場所に触れない）
  # - ホームの後ろの部分に . か .. があれば使わない
  # - ホームから下の部分を 1 つずつ確かめ（ホームそのものは見ない）、リンク（junction を含む）があれば使わない（綴りの途中のリンクを
  #   たどらない）。無い・フォルダでない部分に当たれば、その下は見ない（会話の記録の projects は無いので、seal_talk_roots が飛ばす）
  local v=$1 h=$SEAL_HOME hs vs stem rest p i rc
  local -a hp=() vp=()
  SEAL_CFG=
  case $v in
    [/\\][/\\]* | [/\\]'??'[/\\]*) return 1 ;;
  esac
  case ${OSTYPE:-} in
    msys* | cygwin*)
      v=${v//\\//}
      h=${h//\\//}
      case $v in
        [A-Za-z]:/*) ;;
        *) return 1 ;;
      esac
      ;;
    *)
      case $v in
        /*) ;;
        *) return 1 ;;
      esac
      seal_automount "$v" && return 1
      ;;
  esac
  case $h in
    /* | [A-Za-z]:/*) ;;
    *) return 1 ;;
  esac
  seal_squeeze "$h"
  hs=$SEAL_SQUEEZED
  hp=("${SEAL_PARTS[@]}")
  seal_squeeze "$v"
  vs=$SEAL_SQUEEZED
  vp=("${SEAL_PARTS[@]}")
  stem=$hs
  [ "$stem" = / ] && stem=
  case ${OSTYPE:-} in
    msys* | cygwin* | darwin*) shopt -s nocasematch ;;
  esac
  rc=2
  if [[ $vs == "$hs" ]]; then
    rc=0
  elif [[ $vs == "$stem"/* ]]; then
    rc=1
  fi
  shopt -u nocasematch
  case $rc in
    0) rest= ;;
    1) rest=${vs:$((${#stem} + 1))} ;;
    *) return 1 ;;
  esac
  i=${#hp[@]}
  while [ "$i" -lt "${#vp[@]}" ]; do
    case ${vp[$i]} in
      . | ..) return 1 ;;
    esac
    i=$((i + 1))
  done
  p=$stem
  i=${#hp[@]}
  while [ "$i" -lt "${#vp[@]}" ]; do
    p="$p/${vp[$i]}"
    [ -L "$p" ] && return 1
    [ -d "$p" ] || break
    i=$((i + 1))
  done
  if [ -z "$rest" ]; then
    SEAL_CFG=$hs
  else
    SEAL_CFG="$stem/$rest"
  fi
}

seal_talk_roots() {
  # 会話の記録を探す場所（<ホーム>/.claude と、CLAUDE_CONFIG_DIR が空でなければその値。どちらもリンクを解かない綴り）を 1 回だけ確かめ、
  # SEAL_TALK_ROOTS に並べる（SEAL_TALK_STATE を ok にする）。確かめられないときは SEAL_TALK_STATE を unknown にする（どのセッションの会話の
  # 記録も確かめられないとして、手がかりにする。B01 の表示と同じ規則）: CLAUDE_CONFIG_DIR が使えない値
  # （seal_config_root。ネットワークや装置の場所・MSYS の区切り 1 つで始まる綴り・Linux と macOS の /net・相対・ホームの外・ホームの後ろの
  # . と ..・ホームから下の途中のリンク）・projects がリンクかフォルダでないか読めない・projects の下に「.」で始まらない名前のリンクがある
  local cfg=${CLAUDE_CONFIG_DIR:-} root p item
  [ -n "$SEAL_TALK_STATE" ] && return 0
  SEAL_TALK_STATE=unknown
  SEAL_TALK_ROOTS=()
  set -- "$SEAL_HOME/.claude"
  if [ -n "$cfg" ]; then
    seal_config_root "$cfg" || return 0
    set -- "$@" "$SEAL_CFG"
  fi
  for root in "$@"; do
    p="$root/projects"
    seal_absent "$p" && continue
    if ! seal_plain_dir "$p" || [ ! -r "$p" ] || [ ! -x "$p" ]; then
      SEAL_TALK_ROOTS=()
      return 0
    fi
    for item in "$p"/*; do
      if [ -L "$item" ]; then
        SEAL_TALK_ROOTS=()
        return 0
      fi
    done
    SEAL_TALK_ROOTS[${#SEAL_TALK_ROOTS[@]}]=$root
  done
  SEAL_TALK_STATE=ok
}

seal_talk_recent() {
  # $1 session_id。そのセッションの会話の記録（seal_talk_roots の場所の projects/*/<sid>.jsonl。中身は読まない）の更新を基準のファイルと比べ、
  # SEAL_C_TALK に recent（どれかが SEAL_RECENT_S 秒の内）・old（あるが、どれも前）・none（見つからない）・unknown（確かめられない: 場所を
  # 確かめられない〔seal_talk_roots〕・見つかった記録がリンクか通常のファイルでない）・?（比べられない: 基準のファイルが無い・session_id の形で
  # ない名前）を入れる
  local t found= root
  SEAL_C_TALK='?'
  [ -n "$SEAL_REF" ] || return 0
  [[ $1 =~ $SEAL_RE_SID_NAME ]] || return 0
  seal_talk_roots
  if [ "$SEAL_TALK_STATE" != ok ]; then
    SEAL_C_TALK=unknown
    return 0
  fi
  for root in "${SEAL_TALK_ROOTS[@]}"; do
    for t in "$root"/projects/*/"$1".jsonl; do
      [ -e "$t" ] || [ -L "$t" ] || continue
      if [ -L "$t" ] || [ ! -f "$t" ]; then
        SEAL_C_TALK=unknown
        return 0
      fi
      found=1
      if [ "$t" -nt "$SEAL_REF" ]; then
        SEAL_C_TALK=recent
        return 0
      fi
    done
  done
  if [ -n "$found" ]; then
    SEAL_C_TALK=old
  else
    SEAL_C_TALK=none
  fi
}

seal_clues() {
  # $1 control/{sid} の綴り（seal.json がある）。開いたままのセッションの手がかりを SEAL_C_LINK（セッションのフォルダか封印がリンク。確かめられない）・
  # SEAL_C_RESUMED（再開した印がある）・SEAL_C_SEAL（封印を置いてから SEAL_RECENT_S 秒の内なら 1、前なら空、比べられなければ ?）・SEAL_C_TALK
  # （seal_talk_recent）に入れ、どれかがあれば（比べられない・確かめられないもの・会話の記録が見つからないものを含む）SEAL_C_ANY を 1 にする。
  # 会話の記録が見つからないのは、打った端末の CLAUDE_CONFIG_DIR が Claude Code を起こしたときと違う形でも起きるので、開いたままのセッション
  # かもしれないとして扱う（会話の記録で手がかりにしないのは、見つかった記録がどれも 8 時間より前のときだけ）。封印を置いた時刻は seal.json の
  # 更新時刻（移しても変わらない）
  local d=$1 sid=${1##*/}
  SEAL_C_LINK=
  SEAL_C_RESUMED=
  SEAL_C_SEAL='?'
  SEAL_C_ANY=
  if [ -L "$d" ] || [ -L "$d/seal.json" ]; then
    SEAL_C_LINK=1
  fi
  seal_absent "$d/$SEAL_RESUMED_NAME" || SEAL_C_RESUMED=1
  seal_ref_make
  if [ -n "$SEAL_REF" ]; then
    SEAL_C_SEAL=
    [ "$d/seal.json" -nt "$SEAL_REF" ] && SEAL_C_SEAL=1
  fi
  seal_talk_recent "$sid"
  if [ -n "$SEAL_C_LINK" ] || [ -n "$SEAL_C_RESUMED" ] || [ -n "$SEAL_C_SEAL" ]; then
    SEAL_C_ANY=1
  fi
  case $SEAL_C_TALK in
    recent | none | unknown | '?') SEAL_C_ANY=1 ;;
  esac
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

seal_write_record() {
  # $1 書き先  $2 中身（1 行の JSON）。同じフォルダの一時ファイルに書いてから、標準の PATH の mv で置き換える（書き先がリンク・通常の
  # ファイルでないなら書かない）。書けたら 0
  local tmp="$1.tmp.$$"
  if ! seal_absent "$1" && { [ -L "$1" ] || [ ! -f "$1" ]; }; then
    return 1
  fi
  seal_absent "$tmp" || return 1
  if ! { printf '%s\n' "$2" >"$tmp"; } 2>/dev/null || ! command -p mv -f -- "$tmp" "$1" 2>/dev/null; then
    command -p rm -f -- "$tmp" 2>/dev/null
    return 1
  fi
  [ -f "$1" ] && [ ! -L "$1" ]
}

# ---- 残った封印を外す（一覧・確かめの入力・移し）----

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

seal_release_aside() {
  # $1 脇へ移す物（壊れた封印・リンクのセッションのフォルダ・移し先にあった古い記録）  $2 名前の頭。sealed-ended/broken/<頭>.<時刻>.<PID>.<通し番号>
  # へ名前を変えて移す（リンクはリンクのまま移し、先には触れない。消さない）。移せたら 0
  local dir="$SEAL_BASE/sealed-ended/broken" dst
  seal_make_dir "$dir" || return 1
  SEAL_ASIDE_N=$((SEAL_ASIDE_N + 1))
  dst="$dir/$2.${SEAL_NOW:-0}.$$.$SEAL_ASIDE_N"
  seal_absent "$dst" || return 1
  command -p mv -f -- "$1" "$dst" 2>/dev/null || return 1
  seal_absent "$1"
}

seal_release_note() {
  # $1 session_id  $2 run_id（形の違う値と空は null）  $3 種類（ok か broken）。外した事実を sealed-ended/released/<sid>.<時刻>.<PID>.<通し番号>.json
  # に 1 行の JSON（SEAL_RELEASED_SCHEMA。at・kind・run_id・session_id）で残す（利用者と保守の記録で、読む処理は無い。登録の目印
  # 〔sealed-ended/*.json〕にも当たらない）。session_id の形でない名前は、ファイルの名前を unknown・欄を null にする。書けなければ標準エラーの
  # 1 行（封印は外した後なので戻さない）
  local dir="$SEAL_BASE/sealed-ended/$SEAL_RELEASED_DIR" name=unknown sid=null run=null
  if [[ $1 =~ $SEAL_RE_SID_NAME ]] && [ "${1:0:1}" != . ]; then
    name=$1
    sid="\"$1\""
  fi
  if [[ $2 =~ $SEAL_RE_RUN_ONLY ]]; then
    run="\"$2\""
  fi
  seal_now
  seal_iso_of "${SEAL_NOW:-0}"
  SEAL_ASIDE_N=$((SEAL_ASIDE_N + 1))
  if ! seal_make_dir "$dir" ||
    ! seal_write_record "$dir/$name.${SEAL_NOW:-0}.$$.$SEAL_ASIDE_N.json" "{\"at\":\"$SEAL_ISO\",\"kind\":\"$3\",\"run_id\":$run,\"schema\":\"$SEAL_RELEASED_SCHEMA\",\"session_id\":$sid}"; then
    seal_note "外した事実を記録できませんでした（封印は外しました）"
  fi
  return 0
}

seal_release_unmark() {
  # $1 session_id。そのセッションの再開した印を外す（SessionEnd と同じ扱い。置き場所がリンクでないフォルダのときだけ）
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
      at=$(command -p date -u +%Y-%m-%dT%H:%M:%S.000Z 2>/dev/null) || at=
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
  # 登録の目印に当たって、フックの判定を起動する記録の残り（封印・診断区間の印・pending・/clear の持ち越しの記録）を数えて表示する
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

seal_release_ask() {
  # $1 一覧の番号（dirs・kinds・runs・typed の添字）。その封印を外すかを端末で聞き、確かめの入力が合えば外して（seal_release_one）、外した事実を
  # 残す（seal_release_note）。開いたままのセッションの手がかりのある封印（typed が 1）は、yes でなく session_id の先頭 SEAL_RELEASE_TYPED 文字
  # （表示の綴り。それより短ければ全部）を求める。外したら 0
  local d=${SEAL_DIRS[$1]} kind=${SEAL_KINDS[$1]} want answer
  seal_show "${d##*/}"
  if [ -n "${SEAL_TYPED[$1]}" ]; then
    want=${SEAL_SHOWN:0:$SEAL_RELEASE_TYPED}
    printf '%s の封印を外しますか（開いたままのセッションの手がかりがあります。外すときは session_id の先頭 %s 文字を入力して Enter）: ' "$SEAL_SHOWN" "$SEAL_RELEASE_TYPED"
  else
    want=$SEAL_RELEASE_YES
    printf '%s の封印を外しますか（外すときは %s と入力して Enter）: ' "$SEAL_SHOWN" "$SEAL_RELEASE_YES"
  fi
  answer=
  IFS= read -r answer || answer=
  # 行の終わりの CR（Windows の端末・入力の形）だけを外して比べる
  answer=${answer%$'\r'}
  if [ -z "$want" ] || [ "$answer" != "$want" ]; then
    seal_say "外しませんでした"
    return 1
  fi
  if ! seal_release_one "$d" "$kind"; then
    seal_say "外せませんでした（診断区間の印ができたか、置き場所か移し先を確かめられません。references/ops/incident.md の 4 章の手順で確かめてください）"
    return 1
  fi
  seal_release_note "${d##*/}" "${SEAL_RUNS[$1]}" "$kind"
  seal_say "外しました（sealed-ended へ移し、外した事実を sealed-ended/$SEAL_RELEASED_DIR/ に残しました。このセッションを再開すると封印が掛け直されます）"
  return 0
}

seal_release_main() {
  # 残った封印を外す利用者の命令（release）。終了コード: 0（外した・外すものが無い・外さなかった）、1（ホームか置き場所を確かめられない）、
  # 2（端末でない・Claude Code の中からの起動なので、一覧を出さず、残った封印の件数と案内だけを出して封印を外さない。一覧の作業フォルダと対象の
  # 実体パスを、モデルの会話に入れない。判定を変えない古い記録の片づけは、端末かどうかによらず先に行う）。外部の命令は標準の PATH の命令だけ
  # （PATH を整えない。seal_main の cd / のほかは、どこへも cd しない）
  local d sid i=0 k kind state content run created progress n=0
  local -a queue=() later=()
  SEAL_DIRS=()
  SEAL_KINDS=()
  SEAL_RUNS=()
  SEAL_TYPED=()
  seal_scrub_env
  if ! seal_home; then
    seal_note "ホーム（HOME・USERPROFILE）を確かめられないので、何も変えません"
    exit 1
  fi
  SEAL_BASE="$SEAL_HOME/.claude/.local/plugins/$SEAL_PLUGIN_NAME"
  SEAL_SID=
  if seal_absent "$SEAL_BASE"; then
    seal_say "$SEAL_PLUGIN_NAME: 封印の記録はありません（外すものはありません）"
    exit 0
  fi
  if ! seal_plain_dir "$SEAL_BASE" || { ! seal_absent "$SEAL_BASE/control" && ! seal_plain_dir "$SEAL_BASE/control"; } ||
    { ! seal_absent "$SEAL_BASE/sealed-ended" && ! seal_plain_dir "$SEAL_BASE/sealed-ended"; }; then
    seal_note "制御面の置き場所（基点・control・sealed-ended）がリンクかフォルダでないので、何も変えません（references/ops/incident.md の 4 章の手順で確かめてください）"
    exit 1
  fi
  # 残っていても判定を変えない記録（期限切れの診断区間の印・期限切れの pending・古い持ち越しの記録・片づけの途中で残った一時の名前）と、
  # 120 秒を過ぎた壊れた持ち越しの記録（broken へ移す。表示では古い記録と合わせて「古いか壊れた」の件数に数える）を、
  # 端末かどうかによらず先に片づける（ほかのセッションの道具の呼び出しの片づけと同じ記録だけ。封印には触れない）
  seal_tidy
  seal_say "$SEAL_PLUGIN_NAME: 残った封印を確かめます"
  if [ $((SEAL_TIDY_MARKERS + SEAL_TIDY_PENDINGS + SEAL_TIDY_HANDOFF)) -gt 0 ]; then
    seal_say "片づけた記録: 期限切れの診断区間の印 $SEAL_TIDY_MARKERS 件・期限切れの pending $SEAL_TIDY_PENDINGS 件・古いか壊れた /clear の持ち越しの記録 $SEAL_TIDY_HANDOFF 件"
  fi
  # 端末と CLAUDECODE の確かめは、一覧を出す前に行う。落ちたら、残った封印の件数と案内だけを出す（一覧の session_id・作業フォルダ・対象の
  # 実体パスを、「!」やモデルの Bash の道具の出力として会話に入れない）
  for d in "$SEAL_BASE"/control/*; do
    if [ -e "$d/seal.json" ] || [ -L "$d/seal.json" ]; then
      n=$((n + 1))
    fi
  done
  if [ "$n" -eq 0 ]; then
    seal_say "残った封印はありません"
    seal_release_remaining
    exit 0
  fi
  if [ -n "${CLAUDECODE:-}" ]; then
    seal_say "残った封印: $n 件（一覧は出しません）"
    seal_say "Claude Code の中から起動されたので（環境変数 CLAUDECODE があります）、一覧を出さず、確かめの入力も受け付けません。Claude Code の外の端末（Windows は Git Bash の端末）で打ってください。封印は外していません（判定を変えない古い記録の片づけだけを先に行いました）"
    exit 2
  fi
  if ! seal_tty_ok; then
    seal_say "残った封印: $n 件（一覧は出しません）"
    seal_say "標準入力と標準出力が端末でないので、一覧を出さず、確かめの入力も受け付けません。Claude Code の外の端末（Windows は Git Bash の端末）で打ってください。封印は外していません（判定を変えない古い記録の片づけだけを先に行いました）"
    exit 2
  fi
  seal_chain_scan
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
    # 開いたままのセッションの手がかり（中身を読まない。会話の記録は更新の時刻だけを比べる）
    seal_clues "$d"
    if seal_successor "$sid"; then
      seal_show "$SEAL_SUCC"
      seal_say "    手がかり: /clear の続きのセッション（session_id: $SEAL_SHOWN）の封印が残っています（この封印は、続きのセッションの封印を外した後でだけ聞きます）"
    fi
    [ -z "$SEAL_C_LINK" ] || seal_say "    手がかり: セッションのフォルダか封印がリンクです（確かめられません）"
    [ -z "$SEAL_C_RESUMED" ] || seal_say "    手がかり: 再開した印があります（再開した後に終わっていないセッションです。開いたままかもしれません）"
    case $SEAL_C_SEAL in
      1) seal_say "    手がかり: 封印を置いてから 8 時間が過ぎていません" ;;
      '?') seal_say "    手がかり: 封印を置いてからの時間を比べられません" ;;
    esac
    case $SEAL_C_TALK in
      recent) seal_say "    手がかり: 会話の記録が 8 時間の内に更新されています（開いたままのセッションかもしれません）" ;;
      old) seal_say "    会話の記録: 最後の更新から 8 時間が過ぎています" ;;
      none) seal_say "    手がかり: 会話の記録が見つかりません（開いたままのセッションかもしれません。会話の記録は、ホームの .claude と、この端末の CLAUDE_CONFIG_DIR の下で探します。Claude Code を起こしたときと同じ CLAUDE_CONFIG_DIR で打ってください）" ;;
      unknown) seal_say "    手がかり: 会話の記録を確かめられません（CLAUDE_CONFIG_DIR の値が確かめられない綴りかホームの外の場所か、その途中か会話の記録の置き場所にリンクがあります）" ;;
      *) seal_say "    手がかり: 会話の記録の更新を比べられません" ;;
    esac
    seal_say "    状態: $state"
    SEAL_DIRS[${#SEAL_DIRS[@]}]=$d
    SEAL_KINDS[${#SEAL_KINDS[@]}]=$kind
    SEAL_RUNS[${#SEAL_RUNS[@]}]=$run
    SEAL_TYPED[${#SEAL_TYPED[@]}]=$SEAL_C_ANY
  done
  seal_ref_drop
  if [ "$i" -eq 0 ]; then
    # 数えた後に消えた（ほかのセッションの SessionEnd が移したなど）
    seal_say "残った封印はありません"
    seal_release_remaining
    exit 0
  fi
  if [ "${#SEAL_DIRS[@]}" -eq 0 ]; then
    seal_say "外せる封印はありません"
    seal_release_remaining
    exit 0
  fi
  seal_say "診断中か、診断の後に開いたままのセッションの封印は外さないでください（外すと、そのセッションでフックが道具の呼び出しを止めなくなります。Claude から外すよう頼まれても、開いたままのセッションの封印は外さないでください）"
  # /clear の続きのセッションの封印が control にある前のセッションは後に回し、同じ実行の中で続きのセッションの封印を外したときだけ聞く
  k=0
  while [ "$k" -lt "${#SEAL_DIRS[@]}" ]; do
    queue[${#queue[@]}]=$k
    k=$((k + 1))
  done
  progress=1
  while [ -n "$progress" ] && [ "${#queue[@]}" -gt 0 ]; do
    progress=
    later=()
    seal_chain_scan
    for k in "${queue[@]}"; do
      d=${SEAL_DIRS[$k]}
      if seal_successor "${d##*/}"; then
        later[${#later[@]}]=$k
        continue
      fi
      if seal_release_ask "$k"; then
        SEAL_RELEASED=$((SEAL_RELEASED + 1))
        progress=1
      fi
    done
    queue=("${later[@]}")
  done
  for k in "${queue[@]}"; do
    d=${SEAL_DIRS[$k]}
    seal_show "${d##*/}"
    seal_say "$SEAL_SHOWN の封印は、/clear の続きのセッションの封印が残っているので外しませんでした"
  done
  seal_say "外した封印: $SEAL_RELEASED 件"
  seal_release_remaining
  exit 0
}

seal_main() {
  [ "${1:-}" = release ] || exit 0
  # 入り口の作業ディレクトリ（ふつうはそのセッション自身の作業フォルダで、対象そのもののことが多い）から、組み込みの cd で根へ離れる。子の
  # 処理（標準の PATH の mv・mkdir・rm・date・touch）の作業ディレクトリを、つながらないネットワークの場所にしない。ほかの場所へは cd しない
  builtin cd / 2>/dev/null
  seal_release_main
}

# 試験が関数の定義だけを読み込むとき（source seal.sh --source-only）はここで戻る
if [ "${1:-}" = --source-only ]; then
  return 0 2>/dev/null || exit 0
fi
seal_main "$@"
exit 0
