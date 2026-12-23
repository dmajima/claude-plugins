#!/usr/bin/env bash
# 本プラグインの封印のフック（SessionEnd・SessionStart）と、残った封印を外す利用者の命令（release）
#   入口のスクリプト（一段目。SessionEnd は claude-end.sh、SessionStart は claude-start.sh）が、記録があるときだけ特権モード（-p）の bash で
#   起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/seal.sh" <end|start>
#   end（SessionEnd）: そのセッションの封印 control/{sid}/seal.json を sealed-ended/{sid}.json へ移す（/clear で持ち越す end を除く。下）。
#     SessionEnd のフックは Claude Code が全体に短い時間の予算（既定 1.5 秒。フックの設定の timeout では上がらない）を当てて取り消すので、
#     要の動き（自分の封印を 1 回の名前の変えで移す・/clear なら持ち越しの記録を書く）を最初に行う（seal_end）
#   start（SessionStart）: 要の動きを最初に行う。source によらず（resume・compact・startup・clear・未知の値・欠落・空・鍵が 2 回）、
#     control か sealed-ended に自分の封印があれば再開した印を置いてから、sealed-ended/{sid}.json があれば control/{sid}/seal.json に戻す
#     （戻す側に倒す。再開した診断のセッションは封印のまま。版の更新などで再開が startup か clear で来ても、封印なしで再開しない。新しい
#     セッションの session_id には自分の封印が無いので、印も封印も作らない）。順は、印 → 戻す → 持ち越し。
#     clear（と、戻す扱いの後の未知の値）は持ち越しを確かめる。どの source でも、要の動きの後に残った記録を片づける（seal_tidy。
#     期限切れの診断区間の印・期限切れの pending・時間の 2 倍より古い読める持ち越しの記録・片づけの途中で残った期限切れの印の一時の名前。
#     封印・sealed-ended・読めない記録は消さない）。source が startup のときは、片づけの後に、ほかのセッションの残った封印（seal_leftover_scan の
#     規則で数える）があれば利用者に 1 行で知らせる（seal_leftover_notice）だけ。session_id は、end も start も、先頭の鍵か、入力の中に
#     ちょうど 1 回ある鍵から取る
#   release（利用者が Claude Code の外の端末で打つ。フックからは起動しない）:
#     bash -p "<プラグイン>/references/scripts/hooks/seal.sh" release
#     判定を変えない残った記録を先に片づけ（端末かどうかによらない。片づけるのは start と同じ記録だけ）、残った封印の一覧（session_id・封印を
#     置いた時刻・実行の ID・作業フォルダ・対象・開いたままのセッションの手がかり）を見せ、封印ごとに確かめの入力を受けたものだけを SessionEnd と
#     同じ扱い（sealed-ended/{sid}.json へ移す。再開したセッションには SessionStart が掛け直す）にし、外した事実を sealed-ended/released/ に
#     時刻つきで残す。手がかり（再開した印・封印を置いてから 8 時間の内・会話の記録の 8 時間の内の更新・会話の記録が見つからない。時刻を比べ
#     られないとき・セッションのフォルダか封印がリンクのとき・会話の記録を確かめられないときも手がかりとみなす）のある封印は、yes でなく
#     session_id の先頭 8 文字の入力を求める。診断区間の印のあるセッションと、/clear の続きのセッションの封印が
#     control にある前のセッション（carried_from）は外さない（続きのセッションの封印を同じ実行の中で外したときだけ、後から聞く）。標準入力と
#     標準出力が端末でないとき・Claude Code の中から起動されたとき（CLAUDECODE がある）は、一覧を出さず（ほかの顧客の対象の場所を会話に
#     入れない）、残った封印の件数と案内だけを出して封印を外さない（終了コード 2。
#     モデルの Bash の道具からは確かめを受け付けない。封印したセッションの Bash はフックが止める）。壊れた封印（リンク・通常のファイルでない・
#     読めない・別のセッションの中身）とリンクのセッションのフォルダは、sealed-ended/broken/ へ名前を変えて移し（中身には触れない）、
#     sealed-ended/{sid}.json が無ければ実行の分からない封印（SEAL_CLEAR_RUN_UNKNOWN）を書く（再開したときに封印が掛け直される）
#   /clear の持ち越し:
#   - end の reason が clear（鍵が無い・2 回・形の違う値も clear として扱う）で、そのセッションに封印か診断区間の印があれば（持ち越す end）、処理の
#     最初に clear-handoff/ended/{sid}.json を書き、自分の封印は control に残す（古い session_id で来る呼び出しを封印のままにする）
#   - start の source が clear なら、control に診断区間の印か封印があるときだけ clear-handoff/started/{sid}.json を書く
#   - どちらも自分の記録を先に書いてから相手の記録を見て、同じ作業フォルダ（綴りだけでそろえた cwd。リンクは解かない）か同じプロジェクト
#     （transcript_path の最後の projects の次の名前。会話の記録のフォルダで、cd の後の /clear でも前と新しいセッションで同じ）で 60 秒の内の組の
#     新しいセッションに、封印（control/{sid}/seal.json。run_id は前のセッションのもの。前の session_id を carried_from に入れる）を作る。
#     start で持ち越したら systemMessage で知らせる（封印を外す方法は書かない）
#   - ended の記録は、結んでも消さずに時間切れまで残す（guard.sh が、封印の無いセッションのサブエージェントの呼び出しを止めるのに使う）。
#     走査では、時間の 2 倍（120 秒）より古い、読める通常のファイルの記録を消す。片づけ（seal_tidy。SessionStart と release）は、更新から
#     120 秒を過ぎた壊れた記録（通常のファイルでない・リンク・読めない・時刻が無い）を clear-handoff/broken/ へ名前を変えて移す（壊れた記録が
#     1 つ残るだけで、すべてのプロジェクトのサブエージェントの呼び出しが止まり続けないようにする。guard.sh は移さない）
#   - 迷う形は封印する側: 作業フォルダかプロジェクトを決められない（プロジェクトの欄の無い古い形の記録を含む）・同じ作業フォルダで 2 つ以上・
#     control に診断区間の印か封印があるのに記録の置き場所を確かめられない（過去の sealed-ended だけでは封印しない）。壊れた記録
#     （通常のファイルでない・リンク・読めない・時刻が無い）は一度は結び、結んだ後に clear-handoff/broken/ へ名前を変えて移す
#   - end で、自分の封印に carried_from があれば、そのセッションの control の封印を sealed-ended へ移す（前のセッションの end の移しを、
#     後継の終わりまで遅らせる）。ただし、前のセッションに「再開した印」（control/{sid}/resumed）があれば
#     移さない（再開して動いているセッションを封印の外にしない）。印は、SessionStart（source によらない）が、control か sealed-ended に
#     自分の封印があるときに、戻す扱いより先に置き、そのセッション自身の SessionEnd が外す（置けなかったときは、自分の封印が control に
#     あれば、そのことを systemMessage の 1 行で知らせる）
# - 外部の命令（mv・mkdir・rm・date・touch）は、すべて command -p で引く（標準の PATH の命令だけ。同じ名前の関数も飛ばす）。PATH の中身
#   （作業ディレクトリ・対象の下の bin・有効にした venv など）によらず標準の場所の命令だけが動くので、PATH を整えず、対象の場所へ cd しない
#   （つながらないネットワークの場所への cd で要の動きが遅れない）。標準の場所に命令が無い環境では、移せない・書けないとして止める側に倒れる
#   （end は封印のまま。start は戻せなかった旨を知らせる）。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS を使う。seal_main は最初に
#   組み込みの cd / で入り口の作業ディレクトリ（ふつうはそのセッション自身の作業フォルダで、対象そのもののことが多い）から離れ（以後の子の
#   処理がつながらないネットワークの場所を作業ディレクトリにしない）、ほかの場所へは cd しない。/clear の持ち越しの鍵（入力の cwd）は綴りだけで
#   そろえる（ファイルシステムに触れない。seal_cwd_key）
#   - session_id を決められない end は、reason が clear か読めない形で、control に診断区間の印か封印があれば、「分からない」の ended の記録を書く。
#     start の source が無い・2 回・形の違う値・未知の値のときは、戻す扱いの後に clear と同じく持ち越しも確かめる
# - 移すのはリンクでない通常のファイルだけ。基点から置き場所までのフォルダがリンクなら移さない。移し先に何かあれば移さない
#   （移せないときは封印が control に残る側に倒れる。end で移せなければ、そのセッションは封印のまま）
# - end・start の終了コードは常に 0。標準エラーには失敗の 1 行だけ。標準出力は、start で封印を戻せなかったとき・自分の封印があるのに
#   再開した印を置けなかったとき・持ち越したときの {"systemMessage": ...} の 1 行（解除の方法・命令は書かない）か、ほかのセッションの封印が
#   残っているときの知らせの 1 行だけ（利用者に知らせる。startup で戻せなかったとき・印を置けなかったときはその旨の 1 行だけで、知らせと
#   重ねない）。ほかは何も出さない（SessionStart の JSON でない標準出力は会話に入る）
# - sealed-ended は自動では消さない（ローカルデータの削除は手動。release が外した事実の記録 sealed-ended/released/ も同じ）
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
# start で、自分の封印が control にある（戻した後を含む）のに再開した印を置けなかったときに、SessionStart の出力（systemMessage）で利用者に
# 知らせる 1 行の本文（印が無いと、/clear の後のセッションの終わりに、このセッションの封印が移り得る。接頭辞は seal_message が付ける。外す
# 方法は書かない。JSON の文字列にそのまま入れるので、" と \ と制御文字を含めない。試験で確かめる）
SEAL_START_UNMARKED='診断の後のセッションの封印が、ほかのセッションの終わりに外れることがあります（再開したセッションの印を置けませんでした）。診断の後の作業は新しいセッションで行ってください'
# 封印と持ち越しの記録の run_id（入れ子の無い正規の JSON の 1 行）と、値だけの run_id の形
SEAL_RE_RUN='"run_id":"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'
SEAL_RE_RUN_ONLY='^r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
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
# 再開した印の名前（control/{sid}/ の下。在るだけで印。種類・中身によらない。入口のスクリプト〔一段目〕の走査には掛からない）
SEAL_RESUMED_NAME=resumed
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
# release の確かめの答え（この語だけを外す答えとして受け付ける。開いたままのセッションの手がかりのある封印は、代わりに session_id の
# 先頭の SEAL_RELEASE_TYPED 文字〔それより短い session_id は全部〕を受け付ける）
SEAL_RELEASE_YES=yes
SEAL_RELEASE_TYPED=8
# 開いたままのセッションの手がかりの時間（秒。封印を置いてからと、会話の記録の最後の更新から。診断区間の最長〔SEAL_WINDOW_MAX_S〕と同じ
# 値。試験で一致を確かめる）。残った封印の知らせが数えるのは、どちらもこれより前のものだけ（seal_leftover_scan）
SEAL_RECENT_S=28800
# release が外した事実の記録の置き場所（sealed-ended の下。読む処理は無い）と形
SEAL_RELEASED_DIR=released
SEAL_RELEASED_SCHEMA=bb.seal-released/1

SEAL_HEAD=
SEAL_SID=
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
# ほかのセッションの残った封印の数（seal_leftover_scan）
SEAL_LEFT=0
# release の外せる封印の一覧（control/{sid} の綴り・種類・run_id・手がかりがあれば 1）と、外した数
SEAL_DIRS=()
SEAL_KINDS=()
SEAL_RUNS=()
SEAL_TYPED=()
SEAL_RELEASED=0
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
  # $1 本文（SEAL_START_FAILED・SEAL_START_UNMARKED・SEAL_CLEAR_CARRIED か、残った封印の知らせ）。SessionStart の出力（systemMessage）の 1 行を、
  # 接頭辞を付けて標準出力に出す
  printf '{"systemMessage":"%s: %s"}\n' "$SEAL_PLUGIN_NAME" "$1"
}

seal_home() {
  # ホームの決め方（guard.sh の guard_home・bb.sh の bb_init_paths・入口のスクリプト・guard.py の bash_home と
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
  # 外部の命令（mv・mkdir・rm・date・touch）を起動する前に bb.sh と同じ集合を消す（guard.sh の guard_scrub_env と同じ。LD_ と DYLD_ は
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

# ---- /clear の後の新しいセッションへの封印の持ち越し ----

seal_now() {
  # 今の時刻（秒）を SEAL_NOW に入れる（読めなければ空。空の時刻は、どの記録とも時間の内として結ぶ〔封印する側〕）。bash 5 以降は
  # 組み込みの EPOCHSECONDS（環境の値と代入で上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ標準の PATH の
  # date を起動する（bash 3.2・4 の EPOCHSECONDS はただの変数で、環境から入り得るので読まない）
  SEAL_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && SEAL_NOW=${EPOCHSECONDS:-}
  if ! [[ $SEAL_NOW =~ $SEAL_RE_EPOCH ]]; then
    SEAL_NOW=$(command -p date -u +%s 2>/dev/null) || SEAL_NOW=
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
  # 同じ。外部の命令は標準の PATH の mv・rm）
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
  # 消す（guard.sh の guard_tidy と同じ規則。外部の命令は標準の PATH の rm）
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
  # 残っていても判定を変えない記録を片づける（消すと一段目がフックを起動しなくなる）。消すのは、期限切れの診断区間の印（control/*/window.json。
  # どのセッションのものも。フォルダがリンクでなく、印がリンクでない通常のファイルで、今の版の形の期限を過ぎたもの。その印のセッションでも
  # 診断区間の外として扱われる記録で、封印は別の記録なので触れない）・片づけの途中で残った期限切れの印の一時の名前（seal_tidy_leftovers）・
  # 期限切れの pending（pending/*.json。bb.pending/1 の expires_at の切り捨てた秒より今が後）・/clear の持ち越しの記録のうち、置き場所が
  # リンクでないフォルダで、読めるリンクでない通常のファイルで、時間の 2 倍（SEAL_CLEAR_KEEP_S）より古いもの（ended と started）。版の違う
  # 記録・封印・sealed-ended・再開した印は消さない。壊れた持ち越しの記録（通常のファイルでない・リンク・読めない・時刻の無いもの）は消さず、
  # 更新から SEAL_CLEAR_KEEP_S 秒を過ぎたものだけを clear-handoff/broken/ へ名前を変えて移す（それまでは、/clear の SessionStart と guard.sh が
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
        # 更新が基準より新しい（SEAL_CLEAR_KEEP_S 秒の内の）記録は残す（/clear の SessionStart と guard.sh が一度は結ぶ）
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
  # （.seal-ref.<今の時刻>.<PID>.<乱数>。一段目の走査に掛からず、残っても seal_tidy_leftovers が片づける）に作り、SEAL_CLEAR_REF に入れて 0。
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

# ---- 開いたままのセッションの手がかりと、残った封印の数え方（startup の知らせと release で使う）----

seal_civil_of() {
  # $1 時刻（秒。0 以上の整数）の UTC の年・月・日・時・分・秒を SEAL_CIVIL に「年 月 日 時 分 秒」で入れる（組み込みの算術だけ。日の数から
  # 暦の日付を求める。guard.sh の guard_iso_of と同じ計算）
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
  # 時刻を比べる基準のファイル（更新時刻が今 − SEAL_RECENT_S 秒）を基点の下の一時の名前（.seal-ref.<今の時刻>.<PID>.<乱数>。一段目の走査に
  # 掛からない）に作り、SEAL_REF に入れて 0（1 回だけ試す。作れなければ空で 1）。外部の命令は標準の PATH の touch で、TZ=UTC0 で -t の時刻を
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
  # SEAL_CFG に入れて 0。確かめられないなら 1（その場所に触れない。フックから接続を起こさない）。B01 の _config_root と同じ規則:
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
  # 記録も確かめられないとして、知らせは数えず、release は手がかりにする。B01 の表示と同じ規則）: CLAUDE_CONFIG_DIR が使えない値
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

seal_leftover_scan() {
  # ほかのセッションの残った封印を数えて SEAL_LEFT に入れる（startup の知らせ。B01 の表示も同じ規則で数える）。数えるのは control/*/seal.json が
  # 在る（壊れたものも含む）、自分のでないセッションのうち、セッションのフォルダも封印もリンクでなく、診断区間の印（window.json）が無く、/clear の
  # 続きのセッションの封印の carried_from に当たらず（seal_chain_scan）、封印を置いてからも会話の記録の最後の更新からも SEAL_RECENT_S 秒を過ぎた
  # もの（会話の記録が見つからないもの・session_id の形でない名前を含む）。確かめられないもの（リンク・時刻を比べられない・会話の記録の場所か記録を
  # 確かめられない）は数えない（開いたままかもしれないセッションの封印を外すよう促さない側）
  local m d sid
  SEAL_LEFT=0
  seal_chain_scan
  for m in "$SEAL_BASE"/control/*/seal.json; do
    if [ ! -e "$m" ] && [ ! -L "$m" ]; then
      continue
    fi
    d=${m%/seal.json}
    sid=${d##*/}
    [ "$sid" = "$SEAL_SID" ] && continue
    if [ -L "$d" ] || [ -L "$m" ]; then
      continue
    fi
    if [ -e "$d/window.json" ] || [ -L "$d/window.json" ]; then
      continue
    fi
    seal_successor "$sid" && continue
    seal_ref_make
    [ -n "$SEAL_REF" ] || continue
    [ "$m" -nt "$SEAL_REF" ] && continue
    seal_talk_recent "$sid"
    case $SEAL_C_TALK in
      recent | unknown) continue ;;
    esac
    SEAL_LEFT=$((SEAL_LEFT + 1))
  done
}

seal_cwd_key() {
  # 入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す）を、綴りだけでそろえて SEAL_KEY に入れる（ファイルシステムに
  # 触れない。cd しない。作業ディレクトリがつながらないネットワークの場所でも、/clear の ended・started の記録が待たない）。そろえるのは、
  # 区切り（\ を /）・MSYS の /c/ の綴り（ドライブ文字の綴りに）・末尾の区切り（根のほか）で、大文字小文字は比べるときにそろえる
  # 〔seal_same_key〕。リンク・junction・mount の表の別の綴りは解かない（/clear の前と後のセッションは同じプロジェクトの鍵で結ぶ。
  # seal_same_place）。決められない（鍵が無い・2 回・ほかの逃がし・絶対パスでない・" か制御文字を含む）ときは ?（どの作業フォルダとも
  # 結ぶ。封印する側）。guard.sh の guard_clear_key と同じ規則（試験で一致を確かめる）
  local value s=$'\001'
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
    /* | [A-Za-z]:/*) ;;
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
  # SessionStart の cwd が元のフォルダになるので、作業フォルダの鍵では結べず、プロジェクトの鍵で結ぶ。作業フォルダの鍵の綴りが食い違う形
  # （リンクを通した綴り・前の版が実体パスに解いて書いた記録）も、同じプロジェクトの鍵で結ぶ。guard.sh の guard_clear_handoff と同じ規則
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
  at=$(command -p date -u +%Y-%m-%dT%H:%M:%S.000Z 2>/dev/null) || at=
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
    command -p rm -f -- "${SEAL_OLD[@]}" 2>/dev/null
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
    if ! seal_absent "$dst" || ! command -p mv -f -- "$rec" "$dst" 2>/dev/null; then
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
  # SessionStart（source によらない）のセッションに、control か sealed-ended に自分の封印があれば、再開した印 control/{sid}/resumed を
  # 置く（既に何かあれば何もしない。自分の封印がどこにも無い新しいセッションには、印もフォルダも作らない）。後継の end の carried_from の
  # 片付けは、印のあるセッションの封印を移さない。置いた・既にある・自分の封印が無いなら 0。自分の封印があるのに置けなければ、標準エラーの
  # 1 行を出して 1（利用者への知らせは呼び手の seal_start が出す）
  local dir="$SEAL_BASE/control/$SEAL_SID" mark="$SEAL_BASE/control/$SEAL_SID/$SEAL_RESUMED_NAME"
  if seal_absent "$dir/seal.json" && seal_absent "$SEAL_BASE/sealed-ended/$SEAL_SID.json"; then
    return 0
  fi
  seal_absent "$mark" || return 0
  seal_now
  if ! seal_plain_dir "$SEAL_BASE" || ! seal_make_dir "$SEAL_BASE/control" || ! seal_make_dir "$dir" ||
    ! seal_write_record "$mark" "{\"epoch\":${SEAL_NOW:-null},\"schema\":\"bb.seal-resumed/1\",\"session_id\":\"$SEAL_SID\"}"; then
    seal_note "再開したセッションの印を置けません（/clear の後のセッションの終わりに、このセッションの封印が外れることがあります）"
    return 1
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

seal_start_unmarked() {
  # 自分の封印が control にあるのに再開した印を置けなかったこと（/clear の後のセッションの終わりに、このセッションの封印が移り得ること）を、
  # 標準出力の {"systemMessage": ...} の 1 行で利用者に知らせて終える（標準エラーの 1 行は seal_mark_resumed が出す）
  seal_message "$SEAL_START_UNMARKED"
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
  # SessionStart: source によらず、control か sealed-ended に自分の封印があれば再開した印を置き（seal_mark_resumed）、sealed-ended/{sid}.json
  # があれば control/{sid}/seal.json に戻す（seal_start_restore。版の更新などで再開が startup か clear で来ても、封印なしで再開しない。
  # /clear の前のセッションが control に封印を残したまま再開したときも印が置かれ、後継の end がその封印を移さない。新しいセッションの
  # session_id には自分の封印が無いので、印もフォルダも作らない）。clear は、/clear で終わった封印か診断区間のあるセッションの封印を、
  # 同じ作業フォルダの新しいセッションに持ち越す（seal_start_clear）。source が無い・2 回・形の違う値・未知の値は、戻す扱いの後に clear と
  # 同じく持ち越しも確かめる（戻す扱いを先にして、どちらの失敗でも先に終えずに、封印を失わない順にする）。持ち越したら SEAL_CLEAR_CARRIED を、
  # 戻せなかった・持ち越せなかったら SEAL_START_FAILED を、自分の封印が control にある（戻した後を含む）のに再開した印を置けなかったら
  # SEAL_START_UNMARKED を知らせる（どれか 1 行。戻せなかった旨が先で、印を置けなかった旨は持ち越した旨より先）。古い記録と壊れた記録は、
  # 封印を作った後に片付ける。
  # 順は、印 → 戻す → 持ち越し（印を戻す扱いより先に置くのは、後継の end の片付けと同時でも封印を失わないため。clear の新しいセッションは、
  # 印を見る時点では持ち越しの封印がまだ無いので、持ち越した封印には印を置かない。clear のほか〔未知の値・読めない source〕は、持ち越して
  # 封印を作ったときも印を置く）。要の動き（再開した印・封印を戻す扱い・持ち越し）を最初に行い、残った記録の片づけ（seal_tidy）はどの
  # source でもその後に行う（片づけが遅れても取り消されても、封印は先に掛かっている）。startup は、片づけの後に、ほかのセッションの残った
  # 封印があれば知らせる（seal_leftover_notice。新しいセッションを始めるたびに 1 行。戻せなかったとき・印を置けなかったときはその旨の 1 行
  # だけを出し、知らせと重ねない。clear・resume・compact・未知の値では知らせない〔/clear の前のセッションの封印は持ち越しのために残っている。
  # 同じ会話の続きでは繰り返さない〕）
  local kind=other failed= unmarked=
  if [[ $SEAL_HEAD != *'"source"'*'"source"'* ]] && [[ $SEAL_HEAD =~ $SEAL_RE_SOURCE ]]; then
    case ${BASH_REMATCH[1]} in
      startup) kind=startup ;;
      clear) kind=clear ;;
      resume | compact) kind=same ;;
    esac
  fi
  seal_mark_resumed || unmarked=1
  seal_start_restore || failed=1
  # 印を置けなかった旨を知らせるのは、自分の封印が control にある（戻した後を含む）ときだけ
  seal_absent "$SEAL_BASE/control/$SEAL_SID/seal.json" && unmarked=
  if [ "$kind" = startup ]; then
    seal_tidy
    # 戻せなかったとき・印を置けなかったときは、その 1 行だけを出して終える（残った封印の知らせと重ねない。SessionStart の出力は 1 行）
    [ -z "$failed" ] || seal_start_failed ""
    [ -z "$unmarked" ] || seal_start_unmarked
    seal_leftover_notice
    exit 0
  fi
  if [ "$kind" = same ]; then
    seal_tidy
    [ -z "$failed" ] || seal_start_failed ""
    [ -z "$unmarked" ] || seal_start_unmarked
    exit 0
  fi
  seal_start_clear
  if [ -n "$SEAL_HIT" ]; then
    if seal_carry "$SEAL_SID" "$SEAL_CARRY_RUN" "$SEAL_CARRY_FROM"; then
      if [ "$kind" != clear ]; then
        if seal_mark_resumed; then
          unmarked=
        else
          unmarked=1
        fi
      fi
      seal_clear_tidy ended
      seal_tidy
      [ -z "$unmarked" ] || seal_start_unmarked
      seal_message "$SEAL_CLEAR_CARRIED"
      exit 0
    fi
    seal_clear_tidy ended
    seal_tidy
    seal_start_failed "/clear の前のセッションの封印を持ち越せませんでした"
  fi
  seal_clear_tidy ended
  seal_tidy
  [ -z "$failed" ] || seal_start_failed ""
  [ -z "$unmarked" ] || seal_start_unmarked
  exit 0
}

# ---- 残った封印の知らせ（SessionStart の startup）----

seal_self_path() {
  # このファイルの場所（絶対パス。区切りは /）を SEAL_SELF に入れる（seal_main が最初に呼ぶ。相対なら入り口の作業ディレクトリから）
  local self=${BASH_SOURCE[0]:-}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="${PWD//\\//}/$self" ;;
  esac
  SEAL_SELF=$self
}

seal_leftover_notice() {
  # ほかのセッションの残った封印（seal_leftover_scan の規則で数える。開いたままかもしれないセッションの封印は数えない）があれば、SessionStart の
  # 出力の 1 行で利用者に知らせる（残った件数・数え方・Claude Code の外の端末で打つ外す命令・診断中のセッションがあるなら外さないこと）。
  # 命令に入れるこのファイルの場所に、JSON の文字列と単一引用符の中に入れられない文字（" ' \ と制御文字）があれば、命令の代わりに手順の文書を
  # 示す。基準のファイルは知らせの前に消す
  local how
  seal_leftover_scan
  seal_ref_drop
  [ "$SEAL_LEFT" -gt 0 ] || return 0
  case $SEAL_SELF in
    '' | *\"* | *\'* | *\\* | *[[:cntrl:]]*)
      how="プラグインの references/ops/incident.md の 4 章の手順で、確かめてから外してください"
      ;;
    *)
      how="bash -p '$SEAL_SELF' release を実行し、確かめてから外してください（手順はプラグインの references/ops/incident.md の 4 章）"
      ;;
  esac
  seal_message "ほかのセッションの封印が $SEAL_LEFT 件残っています（端末を閉じたなどで、セッションの終わりの処理が届かなかったときに残ります。封印を置いてからも会話の記録の最後の更新からも 8 時間を過ぎたものだけを数えています）。診断中か、診断の後に開いたままのセッションがほかに無ければ、Claude Code の外の端末（Windows は Git Bash の端末）で $how"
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
  # に 1 行の JSON（SEAL_RELEASED_SCHEMA。at・kind・run_id・session_id）で残す（利用者と保守の記録で、読む処理は無い。一段目の走査
  # 〔sealed-ended/*.json〕にも掛からない）。session_id の形でない名前は、ファイルの名前を unknown・欄を null にする。書けなければ標準エラーの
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
  local event=${1:-} rc
  case $event in
    end | start | release) ;;
    *) exit 0 ;;
  esac
  # このファイルの場所（知らせの命令に使う）は、入り口の作業ディレクトリを離れる前に求める（相対の綴りで起動されたときのため）
  seal_self_path
  # 入り口の作業ディレクトリ（ふつうはそのセッション自身の作業フォルダで、対象そのもののことが多い）から、組み込みの cd で根へ離れる。以後の
  # 子の処理（標準の PATH の mv・mkdir・rm・date・touch）の作業ディレクトリを、つながらないネットワークの場所にしない（要の動きが待たない）。
  # ほかの場所へは cd しない（/clear の持ち越しの鍵は綴りだけで作る。seal_cwd_key）
  builtin cd / 2>/dev/null
  if [ "$event" = release ]; then
    seal_release_main
  fi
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
  # ここまでは組み込みだけ。この後の外部の命令は標準の PATH の命令だけなので、PATH を整えず、どこへも cd せずに、すぐ要の動き
  # （end の封印の移しと持ち越しの記録・start の封印を戻す扱いと持ち越し）に入る（片づけは要の動きの後）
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
