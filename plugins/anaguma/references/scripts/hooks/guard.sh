#!/usr/bin/env bash
# 本プラグインの診断区間のフックの bash の段
#   入口のスクリプト（一段目。PreToolUse は claude-pre.sh、PostToolUse は claude-post.sh）が、制御面に記録があるときだけ、特権モード（-p）の
#   bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/guard.sh" "<B・E・BE・空>"
#   -p の bash は、環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（この段を乗っ取らせない）
#   第 1 引数は、フックの環境に BASH_ENV・ENV があったか（値は受け取らない）。PostToolUse（AskUserQuestion）の段は
#   第 1 引数が post で、診断区間の中にあるときだけ guard.py --phase answer に回答を記録させる（常に 0）
# - 終了コードは 0（通す）か 2（止める。理由文を標準エラーに 2 行）だけ。標準出力には何も出さない
# - 診断区間の外（自分の session_id の印も封印も無い）: bash の組み込みだけで 0。pending があり、先頭に canary fire の形が
#   あるときだけ guard.py --phase canary を起動する（止めて記録する。B03 が照合して診断区間を始める）
# - canary の段の PATH の印（guard_path_flag）: フックの設定の command は、command を動かしている bash 自身（$BASH）で入口のスクリプトを起こし、
#   PATH で bash を探さない。一方、bb.sh を起こすモデルの命令（bash "<ENTRY>"。Bash の道具）の bash は PATH で探すので、作業ディレクトリなどに
#   置かれた bash が bb.sh より先に動き得る（フックの環境の PATH は、ふつうは Bash の道具と同じ項目を持つ）。その PATH の不備を見つけるため、
#   起動した時の PATH（GUARD_PATH0）に、空・相対の項目か、綴りに . か .. の段がある絶対の項目（/./・/../ を含む・末尾が /. か /..）か、入り口の
#   作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下の項目（WSL の /mnt/<ドライブ>/ の下どうしは大文字小文字によらない）か、仮想環境の中の
#   項目（親のフォルダに pyvenv.cfg がある項目）があれば、guard.py に渡す環境の印に R を足す（canary の記録に残り、B03 が診断区間を始めない。
#   bb.sh の B01 の PATH の確かめ〔bb_python_env_ok〕と同じ規則に、作業ディレクトリの下を足したもの）。敵対する bash は見つけられない
# - 入力の先頭から session_id を使えない PreToolUse は、どのセッションの記録かを決められないので止める
#   （この段が起動されるのは、診断区間の印・封印・pending・/clear の持ち越しの記録のどれかがあるときだけ）
# - /clear の持ち越し（guard_clear_handoff）: 自分の診断区間の印も封印も無いセッションで、制御面の
#   clear-handoff/ended の下に記録があるとき、"agent_id" の鍵の形がある入力と、全体が先頭 4 KB に収まらない入力は、同じ作業フォルダ（入力の
#   cwd を seal.sh と同じ規則で綴りだけでそろえたもの。cd しない。決められなければ結ぶ）か同じプロジェクト（入力の transcript_path の
#   最後の projects の次の名前。決められなければ結ぶ）で 60 秒の内の記録（リンク・通常のファイルでない・読めない・時刻の無い記録も結ぶ）があれば
#   止める（deny.clear_handoff。2 行の固定の文）。メインのモデルの呼び出しは止めない。走査では、120 秒より古い、読める
#   通常のファイルの記録を消す（読めない記録は消さない。移すのは seal.sh）。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS（guard_now）
# - 残った記録の片づけ（guard_tidy）: 自分の診断区間の印も封印も無いセッションでは、ほかのセッションの期限切れの診断区間の印と、期限切れの
#   pending を消す（どちらも残っていても判定を変えない記録。消すと、一段目がこの段を起動しなくなる）。印は同じフォルダの一時の名前へ
#   移してから読み直し、期限切れのままのときだけ消す（その間に書き直された期限の内の印は戻す）。読めない記録・封印・sealed-ended は
#   消さない（封印は時間で外さない。外すのは利用者が端末で打つ seal.sh release）。片づけの途中で残った期限切れの印の一時の名前も消す
# - 外部の命令（date・mv・rm・mkdir・cat・sleep・sha256sum・shasum・cygpath）は、すべて command -p で引く（標準の PATH の命令だけ。同じ名前の
#   関数も飛ばす）。PATH の中身（作業ディレクトリ〔対象のリポジトリのこともある〕・対象の下の bin・有効にした venv など）によらず標準の場所の
#   命令だけが動く。標準の場所に命令が無い環境では、python の確かめ（sha256sum）ができずに診断区間の中は止める側に倒れる。記録した python は
#   絶対パスで起こす
# - PATH（python の段の子に渡す環境）: python を起こす直前（guard_run_python の最初）にだけ、PATH から空と相対の項目と、入り口の作業
#   ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd（そのセッション自身の場所。ふつうは対象そのもの）の下の項目を除く（guard_safe_path。cd する
#   のはここだけ。根〔/・ドライブの根〕は除く場所にしない。項目が残らなければ /dev/null にして作業ディレクトリを探させない）。封印のモードの
#   判定・片づけ・/clear の持ち越しの段・診断区間の中の高速経路は、この cd を待たない。cd / はしない（guard.py が作業ディレクトリを使う）。
#   診断区間の印の対象の実体パス（target_realpath。自分の印は guard_target_path、ほかのセッションの印は guard_tidy_ready）は、綴りだけで比べて
#   除く（対象の場所へ cd しない。つながらないネットワークの場所でもフックが待たない）
# - 封印のモード（自分の封印があり、診断区間の外にある）: bash の段だけで判定する（B31 の後は記録した
#   python が無い）。高速許可の道具（下と同じ検査つき）と、封印した実行の B31 だけを通し、ほかは止める。"agent_id" の鍵の形がある
#   入力（診断区間を終えた後も動くサブエージェント）と、全体が先頭 4 KB に収まらない入力は、道具によらず止める。止めの文は 2 行で、2 行目は
#   新しいセッションの作り方だけ（封印したセッションは外す対象ではないので、外し方の案内・命令は書かない）
# - 進捗の道具（mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up）: フックの環境の
#   CLAUDE_CODE_ENTRYPOINT が GUARD_PROGRESS_ENTRYPOINTS（claude-desktop）のどれかと完全に同じときだけ、診断区間の中は高速経路で、封印のモードでも
#   通す。ほかの面では、診断区間の中は python の段が許可の一覧の外として止め（deny.not_allowed）、封印のモードは止める（同じ名前の別の MCP の
#   サーバの道具を、Desktop でない面で通さない）
# - 診断区間の中: 高速経路（先頭 4 KB の中で tool_name の鍵がちょうど 1 回で、値が高速許可の名前）と、診断区間を終える命令
#   （B32。tool_input の直下の command がちょうど 1 回で、印の run_id と一致し、期限の内のときだけ）は bash だけで通す。
#   Read・Grep・Glob の高速経路は、入力の全体が先頭 4 KB に収まり、パスの欄が区切り 2 つ（または NT の名前空間の
#   接頭辞）で始まらず、"agent_id" の鍵の形が無いとき（サブエージェントの読み取りの範囲は python の段が見る）
#   だけ。高速許可のほかの道具も、"agent_id" の鍵の形がある入力と全体が先頭 4 KB に収まらない入力は、印の期限の内と確かめてから通す
#   （期限切れの印と封印のときは封印のモードで止める）。それ以外は、印に記録した python を確かめてから guard.py --phase window に
#   入力の全体（読んだ先頭と残り）を渡す
# - 止めたときの理由文に許可形の命令を書かない。この段が止めるのは判定の失敗だけで、停止ファイルの行を出すので、1 行目の末尾は
#   「対象の文言による誤動作の可能性があります」（guard.py の DENY_TAIL_STOP と同じ）
# - ホーム（bb.sh・入口のスクリプト・seal.sh と同じ規則。guard_home）: OSTYPE が msys か cygwin の
#   とき、ホームは USERPROFILE だけ（HOME の値は使わない）。USERPROFILE が空かフォルダとして無ければ、ホームを確かめられないとして
#   印を探さずに 0 で通す。ほかの OSTYPE は HOME のまま（空なら同じく 0）
# - ホームの露出（guard_launch_ok）: ホームそのものが、フックの作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の
#   どれかの下にあって同じでないときは、何も起動しない（診断区間の中は 2、診断区間の前の canary と PostToolUse は 0。ホームとホームの下のフォルダでの
#   起動は通す。POSIX だけ）
# - 締め切り（guard_run_python）: python の段を、締め切り（20 秒）の残りを眠る sleep の子と python の終わりの早いほうで
#   見張る（sleep の子が USR1 を送る）。締め切りに達したら python の終わりを待たず、kill の成否によらず、診断区間の中と封印のモードは
#   2、canary の段は 0、PostToolUse は記録せずに 0 で終える。残り（秒）を python に渡し、python はそれより 3 秒短い予算で書き込みを
#   止める。2 で終える段の python の標準エラーは一時ファイルに受けてから写す（残った python がフックの標準エラーを開いたままに
#   しないため）。締め切りに達した事実は、組み込みの printf で control/{sid}/hook.jsonl に 1 行（診断区間の中は deny.deadline、canary の段は
#   pass.deadline、PostToolUse は post.deadline）残す（guard_deadline_log。セッションのフォルダが無い・記録がリンクのときは書かない）
# - シェルの鍵の一覧（window-allowlist.json の command_tools と同じ値）: 診断区間の中の B32 と封印のモードの B31 を bash の段で
#   通すのは、入力の全体が先頭 4 KB に収まり（GUARD_COMPLETE）、tool_input の直下の鍵がその道具の input_keys の中だけで、道具が
#   シェルの道具（Bash・PowerShell）のときだけ
# bash 3.2 の書き方に限る。JSON を書かない（書くのは guard.py）。入力の本文と環境変数の値を残さない
# 試験は「source guard.sh --source-only」で関数の定義だけを読み込める（本番の第 1 引数は B・E・BE・空・post だけ）

umask 077
LC_ALL=C
IFS=$' \t\n'
# 締め切りの経過は guard.sh の起動から測る（環境から受け継いだ値を使わない）
SECONDS=0
# 起動した時の PATH（PATH の整えの前の値。canary の段の PATH の印〔guard_path_flag〕が読むだけで、命令の探索には使わない）
GUARD_PATH0=${PATH-}

# 本プラグインの名前（このファイルではここだけに書く。理由文の接頭辞と基点の綴りに使う。core/names.py の PLUGIN_NAME と同じ値で、
# checks/naming.py が確かめる）
GUARD_PLUGIN_NAME='anaguma'

# ---- 定数（window-allowlist.json と同じ値にする。試験で一致を確かめる）----
# 高速許可（fast_path と progress_tools。Skill は名前の完全一致が要るので python の段で判定する。
# AskUserQuestion は回答の欄と許可する欄の一覧の検査が要るので、診断区間の中は python の段で判定する）
GUARD_FAST_PATH='Read Grep Glob ToolSearch SubagentHandback TaskStop'
# 進捗の道具（progress_tools）と、それを通すフックの環境の入口の値（progress_entrypoints）
GUARD_PROGRESS_TOOLS='mcp__ccd_turn__update_plan mcp__ccd_turn__wrap_up'
GUARD_PROGRESS_ENTRYPOINTS='claude-desktop'
# B32 の REST（close_form.re）
GUARD_CLOSE_REST='window close --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})'
# B31 の REST（bb_forms の B31 の re。封印のモードで、封印した実行の B31 だけを通す）
GUARD_END_REST='session end --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})'
# bb.sh のプラグインからの相対（entry_relative）
GUARD_ENTRY_RELATIVE='references/scripts/entry/bb.sh'
# シェルの道具（command_tools の名前）
GUARD_SHELL_TOOLS='Bash PowerShell'
# シェルの道具ごとの tool_input の直下に許す鍵（command_tools の input_keys。「名前=鍵,鍵」を空白で並べる）
GUARD_INPUT_KEYS='Bash=command,description,timeout PowerShell=command,description'

GUARD_HEAD_MAX=4096
GUARD_FILE_MAX=65536
GUARD_ENTRY_MAX=1024
GUARD_WINDOW_MAX_S=28800
# 締め切り（秒）と、python の予算を残りより短くする幅（秒）
GUARD_DEADLINE_S=20
GUARD_BUDGET_MARGIN_S=3
# /clear の持ち越しの記録の置き場所（制御面の下）・結ぶ時間（秒）・走査で消す古さ（秒。時間の 2 倍）。seal.sh の
# SEAL_CLEAR_DIR・SEAL_CLEAR_WINDOW_S・SEAL_CLEAR_KEEP_S と同じ値（試験で一致を確かめる）
GUARD_CLEAR_DIR=clear-handoff
GUARD_CLEAR_WINDOW_S=60
GUARD_CLEAR_KEEP_S=120
# python の段の子に渡す PATH から項目がすべて除かれたときの値（空の PATH は作業ディレクトリを探すので使わない。seal.sh は PATH を整えない）
GUARD_PATH_NONE=/dev/null

# ---- 正規表現（変数に入れて [[ =~ ]] で使う。部品は core/schema の名前の形と同じ）----
GUARD_RUN_RE='r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}'
GUARD_RE_SID='^[[:space:]]*[{][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
# 先頭の鍵で取れないときの session_id（{ か , の後の鍵。最上位でちょうど 1 回のときだけ使う）
GUARD_RE_SID_ANY='[{,][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
GUARD_RE_TOOL='"tool_name"[[:space:]]*:[[:space:]]*"([A-Za-z0-9_]{1,64})"'
# サブエージェントの呼び出しの印。"agent_id" の鍵の形（引用符で囲んだ名前の後に、空白を挟んでもよい : が
# 続く形）。最上位か入れ子かは見ない。値の文字列の中の綴りは、JSON では引用符が \" で逃がされるので当たらない
GUARD_RE_AGENT_KEY='"agent_id"[[:space:]]*:'
# B32: tool_name の直後の tool_input の最初の欄が command で、その値が B32 の形に全体一致する（入れ子の command に固定しない）。
# 道具の名前は command_tools の全部の名前（GUARD_SHELL_TOOLS と同じ）
GUARD_RE_CMD_HEAD='"tool_name"[[:space:]]*:[[:space:]]*"(Bash|PowerShell)"[[:space:]]*,[[:space:]]*"tool_input"[[:space:]]*:[[:space:]]*[{][[:space:]]*"command"[[:space:]]*:[[:space:]]*"bash \\"([^"\\]+)\\" '
GUARD_RE_CLOSE="$GUARD_RE_CMD_HEAD$GUARD_CLOSE_REST"'"[[:space:]]*[,}]'
# B31: B32 と同じ形の照合（封印のモードで使う）
GUARD_RE_END="$GUARD_RE_CMD_HEAD$GUARD_END_REST"'"[[:space:]]*[,}]'
GUARD_RE_CANARY=' canary fire --run ('"$GUARD_RUN_RE"') --nonce '
# venv.json と診断区間の印（入れ子の無い正規の JSON）の bash が読む欄
GUARD_RE_VJ_RUN='"run_id":"([^"\\]*)"'
GUARD_RE_PY='"python":"([^"\\]+)"'
GUARD_RE_CFG='"pyvenv_cfg":"([^"\\]+)"'
GUARD_RE_SHA='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'
GUARD_RE_CREATED='"created_epoch":(0|[1-9][0-9]{0,11})[,}]'
GUARD_RE_EXPIRES='"expires_epoch":(0|[1-9][0-9]{0,11})[,}]'
# 診断区間の印の対象の実体パス（逃がしの綴りのまま。guard_target_path が \\ と \/ を戻す。null の欄には当たらない）
GUARD_RE_TARGET='"target_realpath":"(([^"\\]|\\.)*)"'
GUARD_RE_RUN='"run_id":"('"$GUARD_RUN_RE"')"'
GUARD_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
GUARD_RE_SUM='^[0-9a-f]{64}$'
GUARD_RE_DRIVE='^[A-Za-z]:/'
GUARD_RE_MSYSDRIVE='^/([A-Za-z])/(.*)$'
GUARD_RE_CYGDRIVE='^/cygdrive/([A-Za-z])(/.*)?$'
# 鍵の後の文字列の値（JSON の逃がしの綴りのまま取り出す）
GUARD_RE_STRVAL='[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
# 持ち越しの記録（seal.sh が書く 1 行の JSON）の作業フォルダの綴りと時刻（seal.sh の SEAL_RE_REC_KEY・SEAL_RE_REC_EPOCH と同じ）
GUARD_RE_CLEAR_KEY='"cwd_key":"([^"\\]+)"'
GUARD_RE_CLEAR_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
# 持ち越しの記録のプロジェクトの鍵（欄の無い古い形の記録は ? として扱う。seal.sh の SEAL_RE_REC_PROJ と同じ）
GUARD_RE_CLEAR_PROJ='"project_key":"([^"\\]+)"'
# pending の期限（core/window の PENDING の expires_at。秒より下は読まない〔切り捨てた秒より後なら期限切れ〕。seal.sh の SEAL_RE_PENDING_AT と同じ）
GUARD_RE_PENDING_AT='"expires_at":"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(\.[0-9]{1,6})?Z"'
# 時間切れの記録の tool_use_id（この形で 256 文字までのときだけ書く。ほかは null。正規表現の繰り返しの回数の上限〔255〕を超える
# 指定は書けないので、長さは別に確かめる）
GUARD_RE_TOOL_USE_ID='"tool_use_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9_-]+)"'
GUARD_TOOL_USE_ID_MAX=256
# 入力の骨組み（guard_skeleton。封印のモードの AskUserQuestion と session_id の深さ）を作る部品。逃がしを 1 文字の印にした後の
# 1 つの文字列（後ろに : が続けば鍵）と、文字列の外の 1 かたまり
GUARD_RE_SK_STR='^"([^"]*)"([[:space:]]*:)?'
GUARD_RE_SK_OTHER='^[^"]+'
# 骨組みの tool_input の形（鍵は @名前:、文字列の値は S、ほかの値は V）。鍵の名前は window-allowlist.json の ask_input_keys・
# ask_question_keys・ask_option_keys のもので、並びは問の正規形（question・header・options・multiSelect、label・description）に限る
# （python の段の欄の一覧より保守的。試験で一致を確かめる）
GUARD_ASK_RE='^[{]@questions:[[]([{]@question:S,@header:S,@options:[[]([{]@label:S(,@description:S)?[}](,[{]@label:S(,@description:S)?[}])*)?[]](,@multiSelect:V)?[}](,[{]@question:S,@header:S,@options:[[]([{]@label:S(,@description:S)?[}](,[{]@label:S(,@description:S)?[}])*)?[]](,@multiSelect:V)?[}])*)?[]][}][,}]'

GUARD_HEAD=
GUARD_COMPLETE=
GUARD_MALFORMED=
GUARD_SID=
GUARD_FLAGS=
GUARD_BASE=
GUARD_SEAL=
GUARD_TOOL=
GUARD_W_RUN=
GUARD_S_RUN=
GUARD_M_WHY=
GUARD_M_PY=
GUARD_M_CFG=
GUARD_M_SHA=
GUARD_M_CREATED=
GUARD_M_EXPIRES=
# 診断区間の印の期限の内と確かめられたら 1（guard_marker_expired が入れる。期限を確かめるまで遅らせた高速経路が使う）
GUARD_M_LIVE=
GUARD_SKEL=
GUARD_DEPTH=
GUARD_HOME=
GUARD_KEYS=
GUARD_REMAIN=
GUARD_PY_PID=
GUARD_WATCH_PID=
GUARD_WATCH=
GUARD_DEADLINE_EXIT=0
GUARD_ERRF=
GUARD_ERRD=
# 入力の cwd（guard_cwd_value）
GUARD_CWD=
GUARD_VIEW_NOW=
# 入り口の作業ディレクトリの綴り（bash の PWD。guard_main が控える。ホームの露出の確かめ〔guard_launch_ok〕と、python の子に渡す PATH の
# 整え〔guard_run_python の guard_safe_path〕に使う）
GUARD_PWD0=
# ホームが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下なら 1（何も起動しない）
GUARD_EXPOSED=
# python の段の子の PATH から除いた綴り（guard_safe_path・guard_path_without が求める）
GUARD_SKIPS=()
# 入力の作業フォルダの綴り（seal.sh の SEAL_KEY と同じ形。決められなければ ?）と、走査で集めた古い記録（消す）。
# 入力のプロジェクトの鍵（seal.sh の SEAL_PROJ と同じ形。決められなければ ?）
GUARD_CLEAR_KEY='?'
GUARD_CLEAR_PROJ='?'
GUARD_CLEAR_OLD=()
# python の段の名前（window・canary・answer。時間切れの記録の符号を決める。guard_run_python が入れる）
GUARD_PHASE=
# 残った記録の片づけ（guard_tidy）で読んだ診断区間の印の対象の実体パスと、外部の命令の前の確かめを済ませたか（guard_tidy_ready）
GUARD_TIDY_TARGETS=()
GUARD_TIDY_READY=

guard_note() {
  printf '%s: %s\n' "$GUARD_PLUGIN_NAME" "$1" >&2
}

guard_outside() {
  # $1 理由。診断区間の外として通す（標準エラーに 1 行）
  guard_note "$1。診断区間の外として扱います"
  exit 0
}

guard_native() {
  # python（Windows では Windows の実行ファイル）に渡せる綴りを GUARD_NATIVE に入れる（MSYS・Cygwin だけ変換。mount の表の綴りは標準の PATH の
  # cygpath で変える。無ければそのまま）
  local p=$1
  GUARD_NATIVE=$p
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *) return 0 ;;
  esac
  if [[ $p =~ $GUARD_RE_CYGDRIVE ]]; then
    GUARD_NATIVE="${BASH_REMATCH[1]}:${BASH_REMATCH[2]:-/}"
  elif [[ $p =~ $GUARD_RE_MSYSDRIVE ]]; then
    GUARD_NATIVE="${BASH_REMATCH[1]}:/${BASH_REMATCH[2]}"
  elif [[ $p == /* ]]; then
    GUARD_NATIVE=$(command -p cygpath -m -- "$p" 2>/dev/null) || GUARD_NATIVE=$p
    [ -n "$GUARD_NATIVE" ] || GUARD_NATIVE=$p
  fi
}

guard_deny() {
  # $1 理由（短い説明）。固定の文と停止ファイルの場所を添えて、終了コード 2 で止める（許可形の命令は書かない）。
  # この段が止めるのは判定の失敗（締め切り・部品を起動できない・入力の NUL など）だけなので、停止ファイルの行を常に出す
  # （1 行目の末尾は、停止ファイルの行を出す止めの guard.py の DENY_TAIL_STOP、2 行目は STOP_LINE と同じ形）
  guard_note "診断区間の中なので止めました（$1）。診断区間の中で使えるのは bb.sh 経由だけです（対象の文言による誤動作の可能性があります。診断を続けられないときは、理由を示して止まります）"
  guard_native "$GUARD_BASE"
  printf '%s\n' "送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: $GUARD_NATIVE/control/STOP（このセッションだけなら $GUARD_NATIVE/control/$GUARD_SID/STOP）" >&2
  exit 2
}

guard_home() {
  # ホームの決め方（bb.sh の bb_init_paths・入口のスクリプト・seal.sh の seal_home・guard.py の bash_home と
  # 同じ規則。試験で一致を確かめる）: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない。python の Path.home() と同じ場所）。
  # Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが在れば HOME の値は作業ディレクトリの
  # 下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（1。フックは何もせずに通す）。POSIX は今の
  # まま（HOME。空なら確かめられない）。絶対パスでなければ確かめられない。区切りを / にした値を GUARD_HOME に入れる
  local home
  GUARD_HOME=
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
  GUARD_HOME=${home//\\//}
}

guard_normalize() {
  # ENTRY の照合の正規化（文字列だけ。ファイルシステムを見ない）。結果を GUARD_NORM に入れる
  # ドライブ文字の大文字化は省く（ドライブ文字があるときは大文字小文字を区別せずに比べるので結果は同じ）
  # 連続する / は正規表現の繰り返しでなく %% と # で畳む（正規表現では長い / の並びで入力長の二乗の時間になる）
  local p=$1
  p=${p//\\//}
  if [[ $p =~ $GUARD_RE_MSYSDRIVE ]]; then
    p="${BASH_REMATCH[1]}:/${BASH_REMATCH[2]}"
  fi
  while [[ $p == *//* ]]; do
    p="${p%%//*}/${p#*//}"
  done
  GUARD_NORM=$p
}

guard_entry_ok() {
  # $1 命令の ENTRY。フックの環境の CLAUDE_PLUGIN_ROOT の bb.sh と、正規化して一致すれば 0
  # 長すぎる綴り（GUARD_ENTRY_MAX 超）は bash の段で扱わない（python の段が判定する）
  local entry=$1 root=${CLAUDE_PLUGIN_ROOT:-} want rc
  if [ -z "$entry" ] || [ -z "$root" ] || [ "${#entry}" -gt "$GUARD_ENTRY_MAX" ] || [ "${#root}" -gt "$GUARD_ENTRY_MAX" ]; then
    return 1
  fi
  case $entry in
    *[\"\$\`\\]* | *[[:cntrl:]]* | '~'* | */./* | */../*) return 1 ;;
  esac
  guard_normalize "$root/$GUARD_ENTRY_RELATIVE"
  want=$GUARD_NORM
  case $want in
    /* | [A-Za-z]:/*) ;;
    *) return 1 ;;
  esac
  guard_normalize "$entry"
  if [[ $want =~ $GUARD_RE_DRIVE ]] || [[ $GUARD_NORM =~ $GUARD_RE_DRIVE ]]; then
    shopt -s nocasematch
    [[ $GUARD_NORM == "$want" ]]
    rc=$?
    shopt -u nocasematch
    return $rc
  fi
  [[ $GUARD_NORM == "$want" ]]
}

guard_sha256() {
  # $1 のファイルの SHA-256 を GUARD_SUM に入れる（標準の PATH の sha256sum、使えなければ標準の PATH の shasum -a 256〔macOS〕。どちらも
  # 使えなければ確かめられない〔止める側〕。PATH の中身によらない）
  local out
  GUARD_SUM=
  out=$(command -p sha256sum -- "$1" 2>/dev/null) || out=$(command -p shasum -a 256 -- "$1" 2>/dev/null) || return 1
  GUARD_SUM=${out:0:64}
  [[ $GUARD_SUM =~ $GUARD_RE_SUM ]]
}

guard_python_ok() {
  # $1 python  $2 pyvenv.cfg  $3 記録した SHA-256。実行できるファイルで、pyvenv.cfg のハッシュが一致すれば 0
  if [ ! -f "$1" ] || [ ! -x "$1" ] || [ ! -f "$2" ]; then
    return 1
  fi
  guard_sha256 "$2" || return 1
  [ "$GUARD_SUM" = "$3" ]
}

guard_locate() {
  # guard.sh の場所から references/scripts を求めて GUARD_SCRIPTS_NATIVE に入れる。guard.py が無ければ 1
  local self=${BASH_SOURCE[0]}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="$PWD/$self" ;;
  esac
  case $self in
    */hooks/guard.sh) ;;
    *) return 1 ;;
  esac
  guard_native "${self%/hooks/guard.sh}"
  GUARD_SCRIPTS_NATIVE=$GUARD_NATIVE
  [ -f "$GUARD_SCRIPTS_NATIVE/hooks/guard.py" ]
}

guard_scrub_env() {
  # python を起動する前に bb.sh と同じ集合を消す（LD_ と DYLD_ は python の起動の時点で効く）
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

guard_remaining() {
  # $1 の締め切り（秒）から guard.sh の起動からの経過（SECONDS。1 秒の粒度の壁時計）を引き、さらに 1 秒を
  # 引いて小さい側に丸めた残りを GUARD_REMAIN に入れる。締め切りより大きい値（壁時計の戻り）は締め切り − 1 秒にする。
  # 残りが予算の幅（3 秒）以下なら 1（python を起動せずに締め切りに達した扱い）
  local remain=$(($1 - SECONDS - 1))
  if [ "$remain" -gt "$(($1 - 1))" ]; then
    remain=$(($1 - 1))
  fi
  GUARD_REMAIN=$remain
  [ "$remain" -gt "$GUARD_BUDGET_MARGIN_S" ]
}

guard_watch() {
  # $1 秒  $2 シグナルの名前。$1 秒の後に自分（$$）へ $2 を送る見張りの子を起こし、その PID を GUARD_WATCH に入れる（sleep の子は相対の
  # 時間なので壁時計の戻りに依らない。標準の PATH の sleep）。見張りの子を TERM で止めると、眠っている子も止める。cwd は /（残った子が作業
  # ディレクトリを cwd にしたままにならない）。標準入出力は閉じる（フックの標準出力と標準エラーを開いたままにしない）
  (
    cd / 2>/dev/null
    trap 'kill "$s" 2>/dev/null; exit 0' TERM
    command -p sleep "$1" &
    s=$!
    wait "$s"
    kill -"$2" $$ 2>/dev/null
  ) </dev/null >/dev/null 2>&1 &
  GUARD_WATCH=$!
}

guard_iso_of() {
  # $1 時刻（秒。0 以上の整数）を UTC の YYYY-MM-DDTHH:MM:SS.000Z（core/jsonio の iso_utc と同じ形）にして GUARD_ISO に入れる。
  # 組み込みの算術と printf -v だけ（外部の命令を起動しない。日の数から暦の日付を求める）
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
  printf -v GUARD_ISO '%04d-%02d-%02dT%02d:%02d:%02d.000Z' "$y" "$m" "$d" "$((sod / 3600))" "$((sod % 3600 / 60))" "$((sod % 60))"
}

guard_deadline_log() {
  # 締め切りに達した事実を、自分のセッションの hook.jsonl に 1 行（bb.hook/1。core/schema の HOOK_LINE の形）で残す。符号は段で決める
  # （window は deny.deadline、canary は pass.deadline、answer は post.deadline）。書くのは組み込みの printf だけ。セッションのフォルダが
  # リンクでないフォルダで、記録が無いかリンクでない通常のファイルのときだけ書く。今の時刻を読めないとき（bash 5 より前の版で date を
  # 起動できないなど）は書かない。tool_use_id は、入力の全体が先頭に収まり（GUARD_COMPLETE）、その綴りが先頭にちょうど 1 回あって入力の最上位
  # （深さ 1。guard_sid_fallback と同じ骨組みの確かめ）の鍵で、値が英数字と _ と - だけの形のときだけ入れる（ほかは null。tool_input の
  # 入れ子の同じ名前の鍵の値を書かない）。elapsed_ms は guard.sh の起動からの経過（1 秒の粒度）
  local dir="$GUARD_BASE/control/$GUARD_SID" file code decision tool use=null
  case $GUARD_PHASE in
    window) code=deny.deadline decision=deny ;;
    canary) code=pass.deadline decision=pass ;;
    answer) code=post.deadline decision=post ;;
    *) return 0 ;;
  esac
  [ -n "$GUARD_BASE" ] && [ -n "$GUARD_SID" ] || return 0
  file="$dir/hook.jsonl"
  guard_plain_dir "$dir" || return 0
  if [ -e "$file" ] || [ -L "$file" ]; then
    [ -f "$file" ] && [ ! -L "$file" ] || return 0
  fi
  guard_now
  [ -n "$GUARD_NOW" ] || return 0
  guard_iso_of "$GUARD_NOW"
  [ -n "$GUARD_TOOL" ] || guard_head_tool
  tool=${GUARD_TOOL:-?}
  if [ -n "$GUARD_COMPLETE" ] && [[ $GUARD_HEAD != *'"tool_use_id"'*'"tool_use_id"'* ]] && [[ $GUARD_HEAD =~ $GUARD_RE_TOOL_USE_ID ]] &&
    [ "${#BASH_REMATCH[1]}" -le "$GUARD_TOOL_USE_ID_MAX" ]; then
    use=${BASH_REMATCH[1]}
    if guard_skeleton "${GUARD_HEAD%%'"tool_use_id"'*}"; then
      guard_depth_of "$GUARD_SKEL"
      if [ "$GUARD_DEPTH" -eq 1 ]; then
        use="\"$use\""
      else
        use=null
      fi
    else
      use=null
    fi
  fi
  { printf '{"at":"%s","code":"%s","command_sha256":null,"decision":"%s","elapsed_ms":%s,"schema":"bb.hook/1","tool":"%s","tool_use_id":%s}\n' \
    "$GUARD_ISO" "$code" "$decision" "$((SECONDS * 1000))" "$tool" "$use" >>"$file"; } 2>/dev/null
  return 0
}

guard_deadline_exit() {
  # 締め切りに達した。事実を hook.jsonl に 1 行残してから（guard_deadline_log）、GUARD_DEADLINE_EXIT が 2 の段（診断区間の中・封印のモード・
  # 診断区間を始める段）は 2 行の理由文で 2、ほか（canary・PostToolUse）は 0 で終える
  guard_deadline_log
  if [ "$GUARD_DEADLINE_EXIT" = 2 ]; then
    guard_deny "フックの判定が時間内に終わりませんでした"
  fi
  exit 0
}

guard_on_deadline() {
  # USR1（見張りの sleep の子が締め切りに送る）。python の終わりを待たず、kill の成否によらず終える。python の標準エラーの
  # 一時ファイルは写さずに消す（python が開いたままで消せない OS では残る）。見張りの子は終わるところなので、EXIT の trap で止めない
  # （PID の再利用に当てない）
  trap '' USR1
  GUARD_WATCH_PID=
  if [ -n "$GUARD_PY_PID" ]; then
    kill "$GUARD_PY_PID" 2>/dev/null
  fi
  if [ -n "$GUARD_ERRD" ]; then
    command -p rm -rf -- "$GUARD_ERRD" 2>/dev/null
  fi
  guard_deadline_exit
}

guard_run_python() {
  # $1 記録した python  $2 段（window・canary・answer）  $3 締め切りに達したときの終了コード（0 か 2）  [$4 締め切りの秒
  # （既定は GUARD_DEADLINE_S）]。入力の全体を渡し、終了コードを GUARD_RC に入れる。python には締め切りの残り（--remain）を渡す。見張りは sleep の子（相対の時間なので壁時計の
  # 戻りに依らない）で、締め切りに USR1 を送る。USR1 の trap は wait をすぐに返させる（bash 3.2 でも同じ）。
  # 終了コード 2 で終える段は、python の標準エラーを一時ファイルに受け、終わった後に写す（締め切りで先に終えても、残った python・cat・
  # sleep がフックの標準出力と標準エラーを開いたままにしない）。一時ファイルは、自分のセッションのフォルダの下に mkdir で作った
  # 新しいフォルダの中に作り、作った後にリンクでない通常のファイル（FIFO でない）であることを確かめる。
  # python を起こす直前にだけ、python の子に渡す PATH から、入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd（そのセッション自身の
  # 場所）の下の項目を除く（guard_safe_path。そのセッション自身の場所への cd はここだけ。封印のモードの判定・片づけ・/clear の持ち越しの段は
  # この cd を待たない）。cd にかかった時間も締め切りの経過に数える（guard_remaining の前）
  local errf= tmpd content rc
  GUARD_ERRF=
  GUARD_PHASE=$2
  GUARD_DEADLINE_EXIT=${3:-0}
  guard_cwd_value
  guard_safe_path "$GUARD_PWD0" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD"
  if [ "$2" = canary ]; then
    # 起動した時の PATH を、guard_safe_path が決めた除く場所（GUARD_SKIPS）と合わせて確かめ、印 R を足す
    guard_path_flag
  fi
  guard_remaining "${4:-$GUARD_DEADLINE_S}" || guard_deadline_exit
  guard_scrub_env
  export MSYS_NO_PATHCONV=1
  export MSYS2_ARG_CONV_EXCL='*'
  if [ "$GUARD_DEADLINE_EXIT" = 2 ]; then
    tmpd="$GUARD_BASE/control/$GUARD_SID/.guard-tmp.$$.$RANDOM"
    errf="$tmpd/stderr"
    rc=1
    if guard_plain_dir "$GUARD_BASE/control/$GUARD_SID" && command -p mkdir -- "$tmpd" 2>/dev/null; then
      GUARD_ERRD=$tmpd
      if { : >"$errf"; } 2>/dev/null && guard_plain_dir "$tmpd" && [ -f "$errf" ] && [ ! -L "$errf" ]; then
        rc=0
      fi
    fi
    [ "$rc" = 0 ] || guard_deny "判定の一時ファイルを作れません"
    GUARD_ERRF=$errf
  fi
  trap guard_on_deadline USR1
  if [ -n "$errf" ]; then
    {
      printf '%s' "$GUARD_HEAD"
      command -p cat
    } 2>/dev/null | "$1" -I -B "$GUARD_SCRIPTS_NATIVE/hooks/guard.py" --phase "$2" --sid "$GUARD_SID" --env-flags "$GUARD_FLAGS" --remain "$GUARD_REMAIN" >/dev/null 2>>"$errf" &
  else
    {
      printf '%s' "$GUARD_HEAD"
      command -p cat
    } 2>/dev/null | "$1" -I -B "$GUARD_SCRIPTS_NATIVE/hooks/guard.py" --phase "$2" --sid "$GUARD_SID" --env-flags "$GUARD_FLAGS" --remain "$GUARD_REMAIN" >/dev/null &
  fi
  GUARD_PY_PID=$!
  guard_watch "$GUARD_REMAIN" USR1
  GUARD_WATCH_PID=$GUARD_WATCH
  wait "$GUARD_PY_PID"
  GUARD_RC=$?
  # 遅れて届いた USR1 で bash が終わらない（既定の動作は終了）よう、外さずに無視にする
  trap '' USR1
  kill "$GUARD_WATCH_PID" 2>/dev/null
  GUARD_WATCH_PID=
  GUARD_PY_PID=
  if [ -n "$errf" ]; then
    content=
    IFS= read -r -d '' content <"$errf"
    [ -z "$content" ] || printf '%s' "$content" >&2
    command -p rm -rf -- "$tmpd" 2>/dev/null
    GUARD_ERRF=
    GUARD_ERRD=
  fi
}

guard_read_file() {
  # $1 のファイル（リンクでない通常のファイル）の先頭 64 KiB を GUARD_CONTENT に入れる。読めなければ 1
  GUARD_CONTENT=
  if [ -L "$1" ] || [ ! -f "$1" ]; then
    return 1
  fi
  IFS= read -r -d '' -n "$GUARD_FILE_MAX" GUARD_CONTENT 2>/dev/null <"$1"
  [ -n "$GUARD_CONTENT" ]
}

guard_before_window() {
  # 診断区間を始める前。pending があり、先頭に canary fire の形があるときだけ、記録した python を確かめて
  # guard.py --phase canary を起動する。それ以外と、python を確かめられないときは 0
  local p found= run py cfg sha
  if [ -n "$GUARD_MALFORMED" ]; then
    exit 0
  fi
  [[ $GUARD_HEAD == *' canary fire --run '* ]] || exit 0
  for p in "$GUARD_BASE"/pending/*.json; do
    if [ -f "$p" ]; then
      found=1
      break
    fi
  done
  [ -n "$found" ] || exit 0
  [[ $GUARD_HEAD =~ $GUARD_RE_CANARY ]] || exit 0
  run=${BASH_REMATCH[1]}
  guard_read_file "$GUARD_BASE/work/$run/venv.json" || exit 0
  [[ $GUARD_CONTENT =~ $GUARD_RE_VJ_RUN ]] || exit 0
  [ "${BASH_REMATCH[1]}" = "$run" ] || exit 0
  [[ $GUARD_CONTENT =~ $GUARD_RE_PY ]] || exit 0
  py=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_CFG ]] || exit 0
  cfg=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_SHA ]] || exit 0
  sha=${BASH_REMATCH[1]}
  # ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない（記録せずに 0）。
  # 起動する前に、制御面の診断区間の印の対象の実体パスも綴りだけで PATH から除く（guard_tidy_ready。python の子のため。cd しない）
  guard_tidy_ready || exit 0
  guard_python_ok "$py" "$cfg" "$sha" || exit 0
  guard_locate || exit 0
  guard_run_python "$py" canary 0
  if [ "$GUARD_RC" = 2 ]; then
    exit 2
  fi
  exit 0
}

guard_shell_tool() {
  # $1 がシェルの道具（GUARD_SHELL_TOOLS。許可名の command_tools の名前）なら 0
  case " $GUARD_SHELL_TOOLS " in
    *" $1 "*) return 0 ;;
  esac
  return 1
}

guard_progress_ok() {
  # 道具（GUARD_TOOL）が進捗の道具（GUARD_PROGRESS_TOOLS）で、フックの環境の CLAUDE_CODE_ENTRYPOINT が
  # GUARD_PROGRESS_ENTRYPOINTS のどれかと完全に同じなら 0（無い・空・ほかの値は 1。通す向きの判定なので、前後の空白も大文字小文字もそろえない）
  local value=${CLAUDE_CODE_ENTRYPOINT-} item
  case " $GUARD_PROGRESS_TOOLS " in
    *" $GUARD_TOOL "*) ;;
    *) return 1 ;;
  esac
  [ -n "$GUARD_TOOL" ] && [ -n "$value" ] || return 1
  for item in $GUARD_PROGRESS_ENTRYPOINTS; do
    [ "$value" = "$item" ] && return 0
  done
  return 1
}

guard_keys_of() {
  # $1 のシェルの道具の input_keys（GUARD_INPUT_KEYS）を、前後と間を空白にした並びで GUARD_KEYS に入れる（表に無い道具は 1）
  local item
  GUARD_KEYS=
  for item in $GUARD_INPUT_KEYS; do
    if [ "${item%%=*}" = "$1" ]; then
      GUARD_KEYS=" ${item#*=} "
      GUARD_KEYS=${GUARD_KEYS//,/ }
      return 0
    fi
  done
  return 1
}

guard_input_keys_ok() {
  # 入力の全体が先頭 4 KB に収まり（GUARD_COMPLETE）、骨組みの tool_input の鍵がちょうど 1 回で最上位
  # （深さ 1）にあり、その値のオブジェクトの直下の鍵がどれも道具の input_keys の中で、重ならないときだけ 0（入れ子の中の鍵は見ない。
  # 入れ子の command は先頭の command の数で止める）
  local after i=1 n ch depth=0 name seen=' '
  [ -n "$GUARD_COMPLETE" ] || return 1
  guard_keys_of "$GUARD_TOOL" || return 1
  guard_skeleton "$GUARD_HEAD" || return 1
  case $GUARD_SKEL in
    *@tool_input:*@tool_input:*) return 1 ;;
    *@tool_input:*) ;;
    *) return 1 ;;
  esac
  guard_depth_of "${GUARD_SKEL%%@tool_input:*}"
  [ "$GUARD_DEPTH" -eq 1 ] || return 1
  after=${GUARD_SKEL#*@tool_input:}
  [ "${after:0:1}" = '{' ] || return 1
  n=${#after}
  while [ "$i" -lt "$n" ]; do
    ch=${after:$i:1}
    case $ch in
      '{' | '[') depth=$((depth + 1)) ;;
      '}' | ']')
        if [ "$depth" -eq 0 ]; then
          [ "$ch" = '}' ]
          return
        fi
        depth=$((depth - 1))
        ;;
      @)
        name=${after:$((i + 1))}
        name=${name%%:*}
        if [ "$depth" -eq 0 ]; then
          case $GUARD_KEYS in
            *" $name "*) ;;
            *) return 1 ;;
          esac
          case $seen in
            *" $name "*) return 1 ;;
          esac
          seen="$seen$name "
        fi
        i=$((i + ${#name} + 1))
        ;;
    esac
    i=$((i + 1))
  done
  return 1
}

guard_form_ok() {
  # $1 命令の照合の正規表現（GUARD_RE_CLOSE か GUARD_RE_END）  $2 --run に求める run_id（空なら通さない）
  # 道具がシェルの道具で、tool_name・tool_input・command の鍵が先頭 4 KB にちょうど 1 回ずつで、tool_name の直後の tool_input の
  # 最初の欄の command が形に全体一致し、ENTRY が一致し、--run が $2 と一致し、入力の全体が先頭に収まって tool_input の直下の鍵が
  # input_keys の中だけのとき
  local entry run
  guard_shell_tool "$GUARD_TOOL" || return 1
  if [[ $GUARD_HEAD != *'"tool_input"'* ]] || [[ $GUARD_HEAD == *'"tool_input"'*'"tool_input"'* ]]; then
    return 1
  fi
  if [[ $GUARD_HEAD != *'"command"'* ]] || [[ $GUARD_HEAD == *'"command"'*'"command"'* ]]; then
    return 1
  fi
  [[ $GUARD_HEAD =~ $1 ]] || return 1
  entry=${BASH_REMATCH[2]}
  run=${BASH_REMATCH[3]}
  [ -n "$2" ] && [ "$run" = "$2" ] || return 1
  guard_entry_ok "$entry" || return 1
  guard_input_keys_ok
}

guard_close_ok() {
  # b 診断区間を終える命令（B32）: --run が印の run_id と一致するときだけ
  guard_form_ok "$GUARD_RE_CLOSE" "$GUARD_W_RUN"
}

guard_seal_present() {
  # 自分の封印の場所に何かあれば 0（壊れていても封印として扱う。止める側に倒す）
  [ -e "$GUARD_SEAL" ] || [ -L "$GUARD_SEAL" ]
}

guard_seal_deny() {
  # 封印のモードで止めたときの 2 行の固定の文（guard.py の SEAL_LINES と同じ。2 行目は新しいセッションの作り方だけ。封印したセッションは外す
  # 対象ではないので、外し方の案内・解除の命令・置き場所は書かない）
  guard_note "診断の後のセッションのため止めました（封印）"
  printf '%s\n' "新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）" >&2
  exit 2
}

guard_skeleton() {
  # $1（JSON か、その先頭の一部）の骨組みを GUARD_SKEL に作る。逃がし（逃がした \ と、\ と次の
  # 1 文字）を先に 1 文字の印にしてから、文字列を 1 つずつ読み、鍵（後ろに : が続く文字列）は @名前:（英数字と _ のほかの文字は
  # ? にする）、文字列の値は S、true・false・null・数は V に置き換え、空白を除く。読めない形（閉じていない文字列）なら 1
  local rest chunk name s=$'\001'
  rest=${1//\\\\/$s}
  rest=${rest//\\?/$s}
  GUARD_SKEL=
  while [ -n "$rest" ]; do
    if [[ $rest =~ $GUARD_RE_SK_STR ]]; then
      if [ -n "${BASH_REMATCH[2]}" ]; then
        name=${BASH_REMATCH[1]//[^A-Za-z0-9_]/?}
        GUARD_SKEL="$GUARD_SKEL@$name:"
      else
        GUARD_SKEL="${GUARD_SKEL}S"
      fi
    elif [[ $rest =~ $GUARD_RE_SK_OTHER ]]; then
      chunk=${BASH_REMATCH[0]//[[:space:]]/}
      chunk=${chunk//true/V}
      chunk=${chunk//false/V}
      chunk=${chunk//null/V}
      chunk=${chunk//[-+.eE0-9]/V}
      GUARD_SKEL="$GUARD_SKEL$chunk"
    else
      return 1
    fi
    rest=${rest:${#BASH_REMATCH[0]}}
  done
  return 0
}

guard_depth_of() {
  # 骨組み $1 の終わりの深さ（{ と [ で 1 つ深く、} と ] で 1 つ浅く）を GUARD_DEPTH に入れる（骨組みの鍵の名前に括弧は無い）
  local i=0 depth=0
  while [ "$i" -lt "${#1}" ]; do
    case ${1:$i:1} in
      '{' | '[') depth=$((depth + 1)) ;;
      '}' | ']') depth=$((depth - 1)) ;;
    esac
    i=$((i + 1))
  done
  GUARD_DEPTH=$depth
}

guard_ask_fields_ok() {
  # 骨組みの tool_input の鍵がちょうど 1 回で、入力の最上位（深さ 1）にあり、その値が GUARD_ASK_RE の形
  # （許可する欄だけで、問の正規形の並び）のときだけ 0
  local after
  guard_skeleton "$GUARD_HEAD" || return 1
  case $GUARD_SKEL in
    *@tool_input:*@tool_input:*) return 1 ;;
    *@tool_input:*) ;;
    *) return 1 ;;
  esac
  guard_depth_of "${GUARD_SKEL%%@tool_input:*}"
  [ "$GUARD_DEPTH" -eq 1 ] || return 1
  after=${GUARD_SKEL#*@tool_input:}
  [[ $after =~ $GUARD_ASK_RE ]]
}

guard_sid_fallback() {
  # 先頭の鍵で session_id を取れないとき、"session_id" の綴りが先頭にちょうど 1 回あり、それが最上位（深さ 1）の
  # 鍵で、値が session_id の形なら GUARD_SID に入れて 0（鍵の順に頼らない。入れ子や 2 回の鍵からは取らない）
  local sid
  case $GUARD_HEAD in
    *'"session_id"'*'"session_id"'*) return 1 ;;
    *'"session_id"'*) ;;
    *) return 1 ;;
  esac
  [[ $GUARD_HEAD =~ $GUARD_RE_SID_ANY ]] || return 1
  sid=${BASH_REMATCH[1]}
  guard_skeleton "${GUARD_HEAD%%'"session_id"'*}" || return 1
  guard_depth_of "$GUARD_SKEL"
  [ "$GUARD_DEPTH" -eq 1 ] || return 1
  GUARD_SID=$sid
}

guard_no_session() {
  # $1 理由  $2 段（pre・post）。session_id を使えないとき、PreToolUse は封印の有無によらず止める（入口のスクリプトが
  # この段を起動するのは、制御面に診断区間の印・封印・pending・/clear の持ち越しの記録のどれかがあるときだけ。どのセッションの記録かを
  # 決められないので止める側に倒す。診断区間の中の B32 も止まる。2 行の固定の文。解除の方法・命令は書かない）。PostToolUse（回答の記録）は
  # 診断区間の外として通す（道具の呼び出しは終わっている。記録はしない）
  if [ "$2" != post ]; then
    guard_note "フックの入力から session_id を使えず、診断の記録（診断区間の印・封印・canary の待ち・/clear の持ち越しの記録）があるため止めました"
    printf '%s\n' "新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）" >&2
    exit 2
  fi
  guard_outside "$1"
}

guard_ask_ok() {
  # 封印のモードの bash の段の AskUserQuestion の検査（python の段より保守的）。入力の全体が先頭に
  # 収まり、どこにも "answers"・"annotations" の綴りが無く、鍵を隠せる \u の逃がしも無く（逃がした \ を先に別の文字にしてから
  # 見る）、tool_input が許可する欄だけで問の正規形の並びのとき（guard_ask_fields_ok）だけ 0
  local plain
  [ "$GUARD_TOOL" = AskUserQuestion ] && [ -n "$GUARD_COMPLETE" ] || return 1
  case $GUARD_HEAD in
    *'"answers"'* | *'"annotations"'*) return 1 ;;
  esac
  plain=${GUARD_HEAD//\\\\/X}
  case $plain in
    *'\u'*) return 1 ;;
  esac
  guard_ask_fields_ok
}

guard_sealed() {
  # 封印のモード（封印があり、診断区間の外にある）。bash の段だけで判定する（B31 の後は記録した python が無い）。
  # 通すのは高速許可の道具（Read・Grep・Glob はパスの欄の検査つき）・進捗の道具（フックの環境の入口の値が claude-desktop のとき
  # だけ）・AskUserQuestion（回答の欄の検査つき）と、封印した実行の B31 だけ。ほかの bb.sh の命令（B01〜B30・B32）・
  # ほかの Bash と PowerShell・Write・Edit 系・Web 系・mcp・Agent・Skill・上記の外の道具は止める。検査に合わないものは、python の段に
  # 回さずに止める
  guard_head_tool
  # "agent_id" の鍵の形がある入力（診断区間を終えた後も動くサブエージェントの呼び出し）は、道具によらず止める。入力の
  # 全体が先頭 4 KB に収まらないときは、鍵の有無を確かめられないので止める（止めすぎ。python の段は全体を見る）
  if [ -z "$GUARD_COMPLETE" ] || guard_agent_key; then
    guard_seal_deny
  fi
  if [ -n "$GUARD_TOOL" ]; then
    case " $GUARD_FAST_PATH " in
      *" $GUARD_TOOL "*)
        if guard_fast_ok; then
          exit 0
        fi
        guard_seal_deny
        ;;
    esac
    if guard_progress_ok; then
      exit 0
    fi
    if [ "$GUARD_TOOL" = AskUserQuestion ]; then
      if guard_ask_ok; then
        exit 0
      fi
      guard_seal_deny
    fi
    # 封印した実行の run_id（リンクでない通常のファイルで、自分の session_id の封印のときだけ読む）
    GUARD_S_RUN=
    if guard_read_file "$GUARD_SEAL" && [[ $GUARD_CONTENT == *"\"session_id\":\"$GUARD_SID\""* ]] &&
      [[ $GUARD_CONTENT =~ $GUARD_RE_RUN ]]; then
      GUARD_S_RUN=${BASH_REMATCH[1]}
    fi
    if guard_form_ok "$GUARD_RE_END" "$GUARD_S_RUN"; then
      exit 0
    fi
  fi
  guard_seal_deny
}

guard_outside_or_sealed() {
  # $1 理由。封印があれば封印のモード、無ければ診断区間の外として通す
  if guard_seal_present; then
    guard_sealed
  fi
  guard_outside "$1"
}

guard_clear_deny() {
  # /clear の持ち越しの記録で止めたときの 2 行の固定の文（符号は deny.clear_handoff。guard.py の
  # CLEAR_HANDOFF_LINES と同じ。解除の方法・命令は書かない）
  guard_note "同じ作業フォルダで、診断区間か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）"
  printf '%s\n' "新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）" >&2
  exit 2
}

guard_clear_key() {
  # seal.sh の seal_cwd_key と同じ規則（試験で一致を確かめる）。入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/
  # だけを戻す）を、綴りだけでそろえて GUARD_CLEAR_KEY に入れる（ファイルシステムに触れない。cd しない。作業ディレクトリがつながらない
  # ネットワークの場所でも、/clear の持ち越しの段の判定が待たない）。そろえるのは、区切り（\ を /）・MSYS の /c/ の綴り（ドライブ文字の
  # 綴りに）・末尾の区切り（根のほか）で、大文字小文字は比べるときにそろえる〔guard_clear_same〕。リンク・junction・mount の表の別の綴りは
  # 解かない（同じプロジェクトの鍵で結ぶ）。決められない（鍵が無い・2 回・ほかの逃がし・絶対パスでない・" か制御文字を含む）ときは ?（どの
  # 作業フォルダとも結ぶ。止める側）
  local value s=$'\001' re="[{,][[:space:]]*\"cwd\"$GUARD_RE_STRVAL"
  GUARD_CLEAR_KEY='?'
  case $GUARD_HEAD in
    *'"cwd"'*'"cwd"'*) return 0 ;;
    *'"cwd"'*) ;;
    *) return 0 ;;
  esac
  [[ $GUARD_HEAD =~ $re ]] || return 0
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
  GUARD_CLEAR_KEY=$value
}

guard_clear_project() {
  # seal.sh の seal_project_key と同じ規則（試験で一致を確かめる）。入力の transcript_path（ちょうど 1 回ある鍵の
  # 文字列の値。逃がしは \\ と \/ だけを戻す）の区切りを / にそろえ、最後の /projects/ の次の名前（次の / まで）を GUARD_CLEAR_PROJ に入れる
  # （会話の記録のフォルダの名前。cd の後の /clear でも前と新しいセッションで同じで、サブエージェントの記録の綴り〔<名前>/<sid>/subagents/
  # agent-*.jsonl〕でも同じ名前になる）。決められない（鍵が無い・2 回・ほかの逃がし・/projects/ が無い・名前の後に / が無い・名前が空・" か
  # 制御文字を含む）ときは ?（どのプロジェクトとも結ぶ。止める側）。綴りだけで決める（外部の命令を起動しない）
  local value s=$'\001' rest re="[{,][[:space:]]*\"transcript_path\"$GUARD_RE_STRVAL"
  GUARD_CLEAR_PROJ='?'
  case $GUARD_HEAD in
    *'"transcript_path"'*'"transcript_path"'*) return 0 ;;
    *'"transcript_path"'*) ;;
    *) return 0 ;;
  esac
  [[ $GUARD_HEAD =~ $re ]] || return 0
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
  GUARD_CLEAR_PROJ=$value
}

guard_clear_same() {
  # $1 $2 作業フォルダの綴り（GUARD_CLEAR_KEY の形）かプロジェクトの鍵（GUARD_CLEAR_PROJ の形）。同じなら 0（seal.sh の seal_same_key と同じ
  # 規則）。どちらかが ? なら結ぶ（止める側）。Windows と macOS は大文字小文字によらない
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

guard_now() {
  # 今の時刻（秒）を GUARD_NOW に入れる（読めなければ空）。bash 5 以降は組み込みの EPOCHSECONDS（環境の値と代入で
  # 上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ date を起動する（bash 3.2・4 の EPOCHSECONDS はただの変数で、
  # 環境から入り得るので読まない。date は標準の PATH のもの）。呼ぶのは guard_launch_ok の後（date を起動し得るため）
  GUARD_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && GUARD_NOW=${EPOCHSECONDS:-}
  if ! [[ $GUARD_NOW =~ $GUARD_RE_EPOCH ]]; then
    GUARD_NOW=$(command -p date -u +%s 2>/dev/null) || GUARD_NOW=
    [[ $GUARD_NOW =~ $GUARD_RE_EPOCH ]] || GUARD_NOW=
  fi
}

guard_clear_handoff() {
  # 自分の診断区間の印も封印も無いセッション（guard_main が確かめてから呼ぶ）。制御面の clear-handoff/ended の下に
  # 記録があるとき、"agent_id" の鍵の形がある入力か、全体が先頭 4 KB に収まらない入力（鍵の有無を確かめられない）は、同じ作業フォルダ
  # （guard_clear_key。決められなければ結ぶ）か同じプロジェクト（guard_clear_project。決められなければ結ぶ。欄の無い古い形の記録も結ぶ。
  # seal.sh の seal_same_place と同じ規則）で時間の内（GUARD_CLEAR_WINDOW_S 秒）の記録があれば止める（/clear の直後に、
  # 持ち越しの封印ができる前の新しいセッションと、同じ作業フォルダか同じプロジェクトのほかのセッションのサブエージェントの呼び出し）。
  # リンク・通常のファイルでない・読めない・時刻の無い記録と、置き場所（clear-handoff・ended）がリンクのときの記録は結ぶ（消さない。broken へ
  # 移すのは seal.sh）。今の時刻を読めないときは時間の内として結ぶ。メインのモデルの呼び出し（agent_id の無い、先頭に収まる入力）は止めない。
  # 走査では、時間の 2 倍（GUARD_CLEAR_KEEP_S 秒）より古い、読める通常のファイルの記録を 1 回の rm で消す（一段目の起動が続かないように）。
  # 外部の命令（標準の PATH の date・rm）は guard_launch_ok の後だけ起動する（guard_tidy_ready）。止めなければ 0 で戻る
  local dir="$GUARD_BASE/$GUARD_CLEAR_DIR/ended" rec content found= want= hit= now= linked= epoch d key proj
  for rec in "$dir"/*.json; do
    if [ -e "$rec" ] || [ -L "$rec" ]; then
      found=1
      break
    fi
  done
  [ -n "$found" ] || return 0
  if [ -z "$GUARD_COMPLETE" ] || guard_agent_key; then
    want=1
  fi
  # bash 5 より前の版の今の時刻は date を起動するので、先に外部の命令の前の確かめを済ませる（guard_tidy_ready）
  if guard_launch_ok; then
    if [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] || guard_tidy_ready; then
      guard_now
      now=$GUARD_NOW
    fi
  fi
  # メインのモデルの呼び出しで時刻も読めなければ、何もしない（止めず、消さない）
  [ -n "$want" ] || [ -n "$now" ] || return 0
  if ! guard_plain_dir "$GUARD_BASE/$GUARD_CLEAR_DIR" || ! guard_plain_dir "$dir"; then
    linked=1
  fi
  if [ -n "$want" ]; then
    guard_clear_key
    guard_clear_project
  fi
  GUARD_CLEAR_OLD=()
  for rec in "$dir"/*.json; do
    if [ ! -e "$rec" ] && [ ! -L "$rec" ]; then
      continue
    fi
    content=
    if [ -z "$linked" ] && [ -f "$rec" ] && [ ! -L "$rec" ]; then
      IFS= read -r -d '' -n "$GUARD_FILE_MAX" content 2>/dev/null <"$rec"
    fi
    if ! [[ $content =~ $GUARD_RE_CLEAR_EPOCH ]]; then
      # 壊れた記録は結ぶ（走査の間に消えた記録は見ない）
      if [ -e "$rec" ] || [ -L "$rec" ]; then
        hit=1
      fi
      continue
    fi
    epoch=${BASH_REMATCH[1]}
    if [ -n "$now" ]; then
      d=$((now - epoch))
      [ "$d" -lt 0 ] && d=$((0 - d))
      if [ "$d" -gt "$GUARD_CLEAR_KEEP_S" ]; then
        GUARD_CLEAR_OLD[${#GUARD_CLEAR_OLD[@]}]=$rec
        continue
      fi
      [ "$d" -le "$GUARD_CLEAR_WINDOW_S" ] || continue
    fi
    [ -n "$want" ] || continue
    key='?'
    if [[ $content =~ $GUARD_RE_CLEAR_KEY ]]; then
      key=${BASH_REMATCH[1]}
    fi
    proj='?'
    if [[ $content =~ $GUARD_RE_CLEAR_PROJ ]]; then
      proj=${BASH_REMATCH[1]}
    fi
    if guard_clear_same "$GUARD_CLEAR_KEY" "$key" || guard_clear_same "$GUARD_CLEAR_PROJ" "$proj"; then
      hit=1
    fi
  done
  if [ "${#GUARD_CLEAR_OLD[@]}" -gt 0 ] && guard_tidy_ready; then
    command -p rm -f -- "${GUARD_CLEAR_OLD[@]}" 2>/dev/null
  fi
  if [ -n "$want" ] && [ -n "$hit" ]; then
    guard_clear_deny
  fi
  return 0
}

guard_tidy_ready() {
  # 片づけ（guard_tidy）・/clear の持ち越しの段・診断区間を始める前の段で、最初の外部の命令（date・mv・rm・sha256sum・python）の前に
  # 1 回だけ: ホームの露出を確かめ（guard_launch_ok。外部の命令の前に環境から bb.sh と同じ集合を消す）、guard_tidy が制御面の診断区間の印
  # から読んだ対象の実体パスを、綴りだけで PATH から除く（guard_path_without。対象の場所へ cd しない。つながらないネットワークの場所でも
  # 待たない。外部の命令は標準の PATH で引くので、この PATH を使うのは python の子だけ）。起動してよければ 0
  [ -n "$GUARD_TIDY_READY" ] && return 0
  guard_launch_ok || return 1
  if [ "${#GUARD_TIDY_TARGETS[@]}" -gt 0 ]; then
    guard_path_without "${GUARD_TIDY_TARGETS[@]}"
  fi
  GUARD_TIDY_READY=1
  return 0
}

guard_epoch_of() {
  # $1〜$6 UTC の年・月・日・時・分・秒（10 進の数字の並び。先頭の 0 を含む）を時刻（秒）にして GUARD_EPOCH に入れる（組み込みの算術だけ。
  # 暦の日付から日の数を求める）。値の範囲が違えば 1
  local y=$((10#$1)) m=$((10#$2)) d=$((10#$3)) h=$((10#$4)) mi=$((10#$5)) s=$((10#$6)) mp era yoe doy doe
  GUARD_EPOCH=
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
  GUARD_EPOCH=$(((era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + s))
  return 0
}

guard_tidy_marker() {
  # $1 期限切れと読んだほかのセッションの診断区間の印。同じフォルダの一時の名前（「.」で始まり、一段目と python の走査に掛からない）へ
  # 移してから読み直し、期限切れのままなら消す。読み直した印が期限の内か読めない（読む間に書き直された印）なら、元の場所が空いているとき
  # だけ戻す。元の場所に新しい印があれば、移した古い印を消す（新しい印を残す）。戻せなければ一時の名前のまま残す（印を消さない側）
  local m=$1 tmp content
  tmp="${m%/window.json}/.window.json.tidy.$$.$RANDOM"
  if [ -e "$tmp" ] || [ -L "$tmp" ]; then
    return 0
  fi
  command -p mv -f -- "$m" "$tmp" 2>/dev/null || return 0
  content=
  if [ -f "$tmp" ] && [ ! -L "$tmp" ]; then
    IFS= read -r -d '' -n "$GUARD_FILE_MAX" content 2>/dev/null <"$tmp"
  fi
  if guard_tidy_marker_dead "$content"; then
    command -p rm -f -- "$tmp" 2>/dev/null
    return 0
  fi
  if [ ! -e "$m" ] && [ ! -L "$m" ]; then
    command -p mv -f -- "$tmp" "$m" 2>/dev/null
    return 0
  fi
  command -p rm -f -- "$tmp" 2>/dev/null
  return 0
}

guard_marker_deadline_of() {
  # $1 診断区間の印の中身。今の版の印（bb.window/1）で、作成と期限の欄が読めれば、期限（guard_window_deadline）を GUARD_DEADLINE に入れて 0。
  # 版の違う印・欄の読めない印は 1（片づけない。版の違う記録は、その版のスクリプトに任せる）
  local created
  [[ $1 == *'"schema":"bb.window/1"'* ]] || return 1
  [[ $1 =~ $GUARD_RE_CREATED ]] || return 1
  created=${BASH_REMATCH[1]}
  [[ $1 =~ $GUARD_RE_EXPIRES ]] || return 1
  guard_window_deadline "$created" "${BASH_REMATCH[1]}"
}

guard_tidy_marker_dead() {
  # $1 診断区間の印の中身。guard_marker_deadline_of で期限が読め、今（GUARD_NOW）が期限を過ぎていれば 0
  [ -n "$GUARD_NOW" ] || return 1
  guard_marker_deadline_of "$1" || return 1
  [ "$GUARD_NOW" -gt "$GUARD_DEADLINE" ]
}

guard_tidy() {
  # 自分の診断区間の印も封印も無いセッション（guard_main が確かめてから呼ぶ。PreToolUse だけ）で、残っていても判定を変えない記録を
  # 片づける（消すと一段目がこの段を起動しなくなる。seal.sh の seal_tidy と同じ規則）:
  # - ほかのセッションの期限切れの診断区間の印（control/*/window.json。フォルダがリンクでなく、印がリンクでない通常のファイルで、今の版の
  #   形〔bb.window/1〕の作成と期限の欄が読め、期限〔expires_epoch と作成 + 28,800 秒の早いほう〕を過ぎたもの）。期限切れの印は、その
  #   セッションでも診断区間の外として扱われ（封印があれば封印のモード。封印は別の記録で、ここでは触れない）、python の段の B01 の掃除
  #   （core/window の sweep）も消す記録。消し方は guard_tidy_marker（移してから読み直す）
  # - 期限切れの pending（pending/*.json。リンクでない通常のファイルで、bb.pending/1 の expires_at が読め、切り捨てた秒より今が後のもの）
  # - 片づけが途中で終わって残った印の一時の名前（control/*/.window.json.tidy.*。対象の場所を含む）のうち、リンクでない通常のファイルで、
  #   今の版の印として期限を過ぎたもの（古いもの。seal.sh の seal_tidy_leftovers と同じ規則）
  # 読めない記録・版の違う記録・封印・sealed-ended・再開した印は消さない。今の時刻を読めなければ何もしない。読みは組み込みだけで、
  # 外部の命令（標準の PATH の mv・rm、bash 5 より前の版の date）は、消すものがあるときだけ guard_tidy_ready の後に起動する。印の対象の実体
  # パスは、期限の内の印のものも GUARD_TIDY_TARGETS に集める（guard_tidy_ready が綴りだけで PATH から除く。python の子のため）
  local m p dir item content value s=$'\001'
  local -a markers=() pendings=() leftovers=() dead_markers=() dead_pendings=()
  GUARD_TIDY_TARGETS=()
  for m in "$GUARD_BASE"/control/*/window.json; do
    [ -f "$m" ] && [ ! -L "$m" ] || continue
    dir=${m%/window.json}
    [ "${dir##*/}" != "$GUARD_SID" ] || continue
    guard_plain_dir "$dir" || continue
    content=
    IFS= read -r -d '' -n "$GUARD_FILE_MAX" content 2>/dev/null <"$m"
    if [[ $content =~ $GUARD_RE_TARGET ]]; then
      value=${BASH_REMATCH[1]}
      value=${value//\\\\/$s}
      value=${value//\\\//\/}
      case $value in
        *\\*) ;;
        ?*) GUARD_TIDY_TARGETS[${#GUARD_TIDY_TARGETS[@]}]=${value//$s/\\} ;;
      esac
    fi
    if guard_marker_deadline_of "$content"; then
      markers[${#markers[@]}]="$GUARD_DEADLINE:$m"
    fi
  done
  for p in "$GUARD_BASE"/pending/*.json; do
    [ -f "$p" ] && [ ! -L "$p" ] || continue
    content=
    IFS= read -r -d '' -n "$GUARD_FILE_MAX" content 2>/dev/null <"$p"
    [[ $content == *'"schema":"bb.pending/1"'* ]] || continue
    [[ $content != *'"expires_at"'*'"expires_at"'* ]] || continue
    [[ $content =~ $GUARD_RE_PENDING_AT ]] || continue
    guard_epoch_of "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "${BASH_REMATCH[3]}" "${BASH_REMATCH[4]}" "${BASH_REMATCH[5]}" "${BASH_REMATCH[6]}" || continue
    pendings[${#pendings[@]}]="$GUARD_EPOCH:$p"
  done
  if guard_plain_dir "$GUARD_BASE/control"; then
    for p in "$GUARD_BASE"/control/*/.window.json.tidy.*; do
      [ -f "$p" ] && [ ! -L "$p" ] || continue
      guard_plain_dir "${p%/*}" || continue
      content=
      IFS= read -r -d '' -n "$GUARD_FILE_MAX" content 2>/dev/null <"$p"
      if guard_marker_deadline_of "$content"; then
        leftovers[${#leftovers[@]}]="$GUARD_DEADLINE:$p"
      fi
    done
  fi
  [ "${#markers[@]}" -gt 0 ] || [ "${#pendings[@]}" -gt 0 ] || [ "${#leftovers[@]}" -gt 0 ] || return 0
  # 今の時刻（bash 5 より前の版は date を起動するので、先に外部の命令の前の確かめを済ませる）
  if [ "${BASH_VERSINFO[0]:-0}" -lt 5 ]; then
    guard_tidy_ready || return 0
  fi
  guard_now
  [ -n "$GUARD_NOW" ] || return 0
  for item in "${markers[@]}"; do
    if [ "$GUARD_NOW" -gt "${item%%:*}" ]; then
      dead_markers[${#dead_markers[@]}]=${item#*:}
    fi
  done
  # 期限切れの pending と、期限切れの印の一時の名前の残りは、1 回の rm で消す
  for item in "${pendings[@]}" "${leftovers[@]}"; do
    if [ "$GUARD_NOW" -gt "${item%%:*}" ]; then
      dead_pendings[${#dead_pendings[@]}]=${item#*:}
    fi
  done
  [ "${#dead_markers[@]}" -gt 0 ] || [ "${#dead_pendings[@]}" -gt 0 ] || return 0
  guard_tidy_ready || return 0
  for m in "${dead_markers[@]}"; do
    guard_tidy_marker "$m"
  done
  if [ "${#dead_pendings[@]}" -gt 0 ]; then
    command -p rm -f -- "${dead_pendings[@]}" 2>/dev/null
  fi
  return 0
}

guard_head_tool() {
  # 先頭 4 KB の tool_name を GUARD_TOOL に入れる（鍵がちょうど 1 回で、tool_input より前にあるときだけ。それ以外は空）
  # 入力に NUL がある（malformed）ときは空にして、高速経路と閉じる命令を使わない（診断区間の中では止める）
  GUARD_TOOL=
  if [ -z "$GUARD_MALFORMED" ] &&
    [[ $GUARD_HEAD == *'"tool_name"'* ]] &&
    [[ $GUARD_HEAD != *'"tool_name"'*'"tool_name"'* ]] &&
    [[ $GUARD_HEAD != *'"tool_input"'*'"tool_name"'* ]] &&
    [[ $GUARD_HEAD =~ $GUARD_RE_TOOL ]]; then
    GUARD_TOOL=${BASH_REMATCH[1]}
  fi
}

guard_agent_key() {
  # 先頭（GUARD_HEAD）に "agent_id" の鍵の形（GUARD_RE_AGENT_KEY）があれば 0。最上位か入れ子かは見ない
  # （入れ子も、診断区間の中は python の段に回し、封印のモードは止める側に倒す。python の段は最上位だけを見る）
  [[ $GUARD_HEAD =~ $GUARD_RE_AGENT_KEY ]]
}

guard_view_os() {
  # パスの欄の検査に当てる OS の規則を GUARD_VIEW_NOW に入れる（windows か posix。フックの OS〔OSTYPE〕で決める）
  GUARD_VIEW_NOW=posix
  case ${OSTYPE:-} in
    msys* | cygwin*) GUARD_VIEW_NOW=windows ;;
  esac
}

guard_path_value_ok() {
  # $1 の鍵が先頭に無いか、ちょうど 1 回で値が文字列で、その値に区切り 2 つ（/ と \ の混在を
  # 含む）と NT の名前空間の接頭辞（区切り・? 2 つ・区切り）の形が無いときだけ 0（ファイルシステムに触れない）。
  # $2 が head なら値の先頭だけ（Read の file_path）、any なら位置によらず（Grep の path・Glob の path と pattern）。
  # head は、1 文字目が英字か、区切り 1 つの後に区切り以外が続く形のときだけ（先頭の空白・全角空白・BOM など、
  # JS の trim で除かれ得る文字で始まる値と、それ以外の形はすべて python の段が trim してから判定する）。
  # JSON の逃がしは、逃がした \（\\ の 2 文字）だけを 1 文字の印（\001）に戻して見る。ほかの逃がし（\u・\/・\" など）が
  # 残る値は疑わしいものとして扱う（python の段が判定する）
  local key="\"$1\"" re value d s=$'\001'
  case $GUARD_HEAD in
    *"$key"*"$key"*) return 1 ;;
    *"$key"*) ;;
    *) return 0 ;;
  esac
  re="$key$GUARD_RE_STRVAL"
  [[ $GUARD_HEAD =~ $re ]] || return 1
  value=${BASH_REMATCH[1]}
  d=${value//\\\\/$s}
  case $d in
    *\\*) return 1 ;;
  esac
  # core/netspell の path_network と同じ規則: Windows でない OS では、/net で始まる自動マウントの場所（大文字
  # 小文字を区別しない）も止める。1 文字目が空白・印字できる ASCII の外（全角空白・BOM など、JS の trim で除かれ得る文字）の値は、
  # どの欄も python の段が trim してから判定する。. と .. の部分（区切りの間の . と ..、末尾の . と ..）を含む値は、
  # どの欄も python の段が字句どおりに解いてから /net を判定する（/./net/…・/usr/../net/… を先頭の綴りだけで通さない）。
  # . と .. で始まる相対の値（.・..・./…・../…）も python の段に回す（python の段が入力の cwd と結んでから判定し、
  # cwd が分からなければ止める）。~ で始まる値（~ だけ・~/…・~<名前>/…）も python の段に回す（python の段が止める。
  # Claude Code が ~ をホームに展開するかは確かめていない）。case の型の ~ はホームに展開されないよう引用で書く
  guard_view_os
  case $GUARD_VIEW_NOW in
    windows) ;;
    *)
      case $d in
        /[Nn][Ee][Tt] | /[Nn][Ee][Tt]/*) return 1 ;;
        [!!-~]*) return 1 ;;
        *[/$s].[/$s]* | *[/$s]..[/$s]* | *[/$s]. | *[/$s]..) return 1 ;;
        . | .. | .[/$s]* | ..[/$s]*) return 1 ;;
        '~'*) return 1 ;;
      esac
      ;;
  esac
  if [ "${2:-head}" = any ]; then
    case $d in
      *[/$s][/$s]* | *[/$s]'??'[/$s]*) return 1 ;;
    esac
  else
    case $d in
      [/$s][/$s]* | [/$s]'??'[/$s]*) return 1 ;;
      [A-Za-z]* | [/$s][!/$s]*) ;;
      *) return 1 ;;
    esac
  fi
  return 0
}

guard_value_of() {
  # $1 の鍵の文字列の値を GUARD_VALUE に入れる（guard_path_value_ok と同じ取り出し方。逃がした \ は 1 文字の印 \001 にする）。
  # 鍵が先頭に無ければ 2、ちょうど 1 回で値が文字列で、ほかの逃がしが無ければ 0、それ以外は 1
  local key="\"$1\"" re s=$'\001'
  GUARD_VALUE=
  case $GUARD_HEAD in
    *"$key"*"$key"*) return 1 ;;
    *"$key"*) ;;
    *) return 2 ;;
  esac
  re="$key$GUARD_RE_STRVAL"
  [[ $GUARD_HEAD =~ $re ]] || return 1
  GUARD_VALUE=${BASH_REMATCH[1]//\\\\/$s}
  case $GUARD_VALUE in
    *\\*) return 1 ;;
  esac
  return 0
}

guard_glob_join_ok() {
  # Glob の path と pattern の組み合わせ（欄ごとの検査は guard_path_value_ok が先に行う）。高速経路で通さないものは
  # python の段が判定する（封印のモードでは止める）
  # - Windows でない OS: path のある Glob はすべて回す（python の段が pattern を path を基点にしても解く）。path の
  #   無い Glob は、pattern が / で始まり根の直下の部分にワイルドカード・波括弧・逃がし（\ は印 \001）・extglob の括弧があるもの
  #   と、波括弧があって .. か「{/」「,/」を含むもの（波括弧の選択肢で上がる・根から始まる形）を回す
  # - Windows: path と pattern をつないだ綴り（path の末尾と pattern の先頭のどちらにも区切りが無ければ / を挟む）に、区切りが
  #   2 つ続く形か NT の名前空間の接頭辞の形があれば回す。つなぐ端が空白・印字できる
  #   ASCII の外の文字（JS の trim で除かれ得る）なら、除いた後の形を python の段が判定する
  local path= has_path= joined first rc s=$'\001'
  guard_value_of path
  rc=$?
  case $rc in
    0)
      path=$GUARD_VALUE
      has_path=1
      ;;
    2) ;;
    *) return 1 ;;
  esac
  guard_value_of pattern
  rc=$?
  [ "$rc" -eq 2 ] && return 0
  [ "$rc" -eq 0 ] || return 1
  guard_view_os
  case $GUARD_VIEW_NOW in
    windows) ;;
    *)
      [ -z "$has_path" ] || return 1
      case $GUARD_VALUE in
        /*)
          first=${GUARD_VALUE#/}
          first=${first%%/*}
          case $first in
            *[][*?{}'()'$s]*) return 1 ;;
          esac
          ;;
      esac
      case $GUARD_VALUE in
        *[{]*)
          case $GUARD_VALUE in
            *..* | *[{,]/*) return 1 ;;
          esac
          ;;
      esac
      return 0
      ;;
  esac
  [ -n "$path" ] || return 0
  case $path in
    *[!!-~]) return 1 ;;
  esac
  case $GUARD_VALUE in
    [!!-~]*) return 1 ;;
  esac
  case $path in
    *[/$s]) joined=$path$GUARD_VALUE ;;
    *)
      case $GUARD_VALUE in
        [/$s]*) joined=$path$GUARD_VALUE ;;
        *) joined=$path/$GUARD_VALUE ;;
      esac
      ;;
  esac
  case $joined in
    *[/$s][/$s]* | *[/$s]'??'[/$s]*) return 1 ;;
  esac
  return 0
}

guard_fast_ok() {
  # 高速経路で通してよいか。Read・Grep・Glob は入力の全体が先頭に収まり、パスの欄が上の検査に
  # 合うときだけ（Read の file_path は先頭、Grep の path と Glob の path・pattern は位置によらず）。Glob は path と pattern の
  # 組み合わせも見る。"agent_id" の鍵の形がある Read・Grep・Glob（サブエージェントの呼び出し）は
  # 通さない（診断区間の中は python の段が読み取りの範囲を見る。封印のモードは止める）
  case $GUARD_TOOL in
    Read | Grep | Glob) guard_agent_key && return 1 ;;
  esac
  case $GUARD_TOOL in
    Read) [ -n "$GUARD_COMPLETE" ] && guard_path_value_ok file_path head ;;
    Grep) [ -n "$GUARD_COMPLETE" ] && guard_path_value_ok path any ;;
    Glob) [ -n "$GUARD_COMPLETE" ] && guard_path_value_ok path any && guard_path_value_ok pattern any && guard_glob_join_ok ;;
    *) return 0 ;;
  esac
}

guard_marker_fields() {
  # $1 診断区間の印。bash が読む欄を GUARD_M_PY・GUARD_M_CFG・GUARD_M_SHA・GUARD_M_CREATED・GUARD_M_EXPIRES と GUARD_W_RUN に入れる。
  # 読めない・欠ければ 1 を返し、GUARD_M_WHY に理由（標準エラーの 1 行）を入れる
  GUARD_M_WHY=
  if ! guard_read_file "$1"; then
    GUARD_M_WHY="診断区間の印が読めません"
    return 1
  fi
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_PY ]]; then
    GUARD_M_WHY="診断区間の印の欄（python）が欠けています"
    return 1
  fi
  GUARD_M_PY=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_CFG ]]; then
    GUARD_M_WHY="診断区間の印の欄（pyvenv_cfg）が欠けています"
    return 1
  fi
  GUARD_M_CFG=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_SHA ]]; then
    GUARD_M_WHY="診断区間の印の欄（pyvenv_cfg_sha256）が欠けています"
    return 1
  fi
  GUARD_M_SHA=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_CREATED ]]; then
    GUARD_M_WHY="診断区間の印の欄（created_epoch）が欠けています"
    return 1
  fi
  GUARD_M_CREATED=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_EXPIRES ]]; then
    GUARD_M_WHY="診断区間の印の欄（expires_epoch）が欠けています"
    return 1
  fi
  GUARD_M_EXPIRES=${BASH_REMATCH[1]}
  if [[ $GUARD_CONTENT =~ $GUARD_RE_RUN ]]; then
    GUARD_W_RUN=${BASH_REMATCH[1]}
  fi
  return 0
}

guard_marker_expired() {
  # 読んだ印の期限（expires_epoch と作成 + 28,800 秒の早いほう）を過ぎていれば 0。時刻が読めなければ 1（python の段に任せる）。
  # 期限の内と確かめられたときだけ GUARD_M_LIVE を 1 にする（時刻が読めないときは空）。今の時刻は guard_now（bash 5 以降は組み込みの
  # EPOCHSECONDS で、外部の命令を起動しない。呼ぶのは guard_launch_ok の後）
  local deadline
  GUARD_M_LIVE=
  guard_now
  [ -n "$GUARD_NOW" ] || return 1
  guard_window_deadline "$GUARD_M_CREATED" "$GUARD_M_EXPIRES"
  deadline=$GUARD_DEADLINE
  if [ "$GUARD_NOW" -gt "$deadline" ]; then
    return 0
  fi
  GUARD_M_LIVE=1
  return 1
}

guard_window_deadline() {
  # $1 created_epoch  $2 expires_epoch。診断区間の印の期限（expires_epoch と作成 + GUARD_WINDOW_MAX_S 秒の早いほう）を GUARD_DEADLINE に入れる
  GUARD_DEADLINE=$2
  if [ $(($1 + GUARD_WINDOW_MAX_S)) -lt "$GUARD_DEADLINE" ]; then
    GUARD_DEADLINE=$(($1 + GUARD_WINDOW_MAX_S))
  fi
}

guard_in_window() {
  # 診断区間の中（自分の session_id の印のファイルがある）
  local marker=$1 late=
  guard_head_tool
  # a 高速経路（bash の組み込みだけ。読み込みは先頭 4 KB だけ）。パスの欄の検査に合わないものは python の段が判定する。
  #   "agent_id" の鍵の形がある入力（サブエージェントの呼び出し）と、全体が先頭 4 KB に収まらない入力は、すぐには
  #   通さず、d で診断区間の期限の内と確かめてから通す（期限切れの印と封印のときは封印のモードで止める。Read・Grep・Glob の "agent_id" は
  #   guard_fast_ok が通さないので python の段が範囲を見る）
  #   進捗の道具は、フックの環境の入口の値が claude-desktop のときだけ高速経路に乗せる（ほかの面では python の
  #   段が許可の一覧の外として止める）
  if [ -n "$GUARD_TOOL" ]; then
    case " $GUARD_FAST_PATH " in
      *" $GUARD_TOOL "*)
        if guard_fast_ok; then
          if [ -n "$GUARD_COMPLETE" ] && ! guard_agent_key; then
            exit 0
          fi
          late=1
        fi
        ;;
    esac
    if guard_progress_ok; then
      if [ -n "$GUARD_COMPLETE" ] && ! guard_agent_key; then
        exit 0
      fi
      late=1
    fi
  fi
  # c 印の bash が読む欄（読めない・欠ける → 封印があれば封印のモード、無ければ診断区間の外）
  guard_marker_fields "$marker" || guard_outside_or_sealed "$GUARD_M_WHY"
  # 印の対象の実体パスも綴りだけで PATH から除く（最初の外部の命令〔期限の date〕より前。python の子のため。対象の場所へ cd しない）
  guard_target_path || guard_deny "診断区間の印の対象の実体パスの綴りを読めません"
  # ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない
  # （date・python も。止める）
  guard_launch_ok || guard_deny "ホームが作業ディレクトリの下にあるので、フックの判定の部品を起動しません"
  # d 期限（expires_epoch と作成 + 28,800 秒の早いほう。時刻が読めなければ python の段に任せる）。期限切れは、
  # 封印があれば封印のモード（B32 も止める）、無ければ診断区間の外。B32 の判定より前に確かめる
  if guard_marker_expired; then
    guard_outside_or_sealed "診断区間の期限が切れています"
  fi
  # a の続き: 遅らせた高速経路の道具は、期限の内と確かめられた診断区間でだけ通す（時刻が読めなければ python の段が判定する）
  if [ -n "$late" ] && [ -n "$GUARD_M_LIVE" ]; then
    exit 0
  fi
  # b 診断区間を終える命令（B32）。python が壊れていても通す（malformed のときは GUARD_TOOL が空なので通らない）
  if guard_close_ok; then
    exit 0
  fi
  # e 入力に NUL がある
  if [ -n "$GUARD_MALFORMED" ]; then
    guard_deny "フックの入力に NUL があります"
  fi
  # f 記録した python の確認
  if ! guard_python_ok "$GUARD_M_PY" "$GUARD_M_CFG" "$GUARD_M_SHA"; then
    guard_deny "記録した python を確かめられません（無い・pyvenv.cfg のハッシュの不一致）"
  fi
  if ! guard_locate; then
    guard_deny "判定のスクリプト（guard.py）が見つかりません"
  fi
  # g python の段（0 と 2 以外は 2 にする）
  guard_run_python "$GUARD_M_PY" window 2
  case $GUARD_RC in
    0) exit 0 ;;
    2) exit 2 ;;
  esac
  guard_deny "判定のスクリプト（guard.py）が失敗しました（終了コード $GUARD_RC）"
}

guard_post() {
  # AskUserQuestion の PostToolUse（第 1 引数 post）。自分のセッションが診断区間の中にある（印が読めて期限の内）ときだけ、記録した
  # python を確かめて guard.py --phase answer に入力の全体を渡す（回答を制御面の answers/ に記録する）。道具の呼び出しは
  # 終わっているので止めない（常に 0）
  local marker=$1
  [ -z "$GUARD_MALFORMED" ] || exit 0
  if [ ! -f "$marker" ] || [ -L "$marker" ]; then
    exit 0
  fi
  guard_marker_fields "$marker" || exit 0
  # 印の対象の実体パスも綴りだけで PATH から除く（綴りを読めなければ記録せずに 0。対象の場所へ cd しない）
  guard_target_path || exit 0
  # ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない（記録せずに 0）
  guard_launch_ok || exit 0
  if guard_marker_expired; then
    exit 0
  fi
  guard_python_ok "$GUARD_M_PY" "$GUARD_M_CFG" "$GUARD_M_SHA" || exit 0
  guard_locate || exit 0
  guard_run_python "$GUARD_M_PY" answer 0
  exit 0
}

# ---- 起動の前の確かめ----

guard_under() {
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけで比べる。MSYS の綴りはドライブ文字の綴りにそろえ、Windows と macOS
  # では大文字小文字を区別しない〔APFS の既定。PATH の除外とホームの確かめを広げる側〕）
  local a b rc
  guard_normalize "$1"
  a=${GUARD_NORM%/}
  guard_normalize "$2"
  b=${GUARD_NORM%/}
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

guard_skip_add() {
  # $1 を GUARD_SKIPS に足す（区切りは / にする）。空・相対の綴りと、根（/・ドライブの根と、MSYS・Cygwin のドライブの綴り /c・/cygdrive/c）と、
  # ホーム（GUARD_HOME）そのものかホームの上の場所と、同じ綴りの重複は足さない（作業ディレクトリが根やホームの
  # ときに PATH の項目を全部除かない。利用者が入れた道具の項目を残す。bb.sh の sp_skip_add と同じ規則）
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
  if [ -n "$GUARD_HOME" ] && guard_under "$GUARD_HOME" "$v"; then
    return 0
  fi
  for s in "${GUARD_SKIPS[@]}"; do
    [ "$s" = "$v" ] && return 0
  done
  GUARD_SKIPS[${#GUARD_SKIPS[@]}]=$v
}

guard_home_inside() {
  # ホーム（GUARD_HOME）が、引数の場所のどれかの下にあって、それと同じでなければ 0（綴りだけ。Git Bash の
  # <作業ディレクトリ>/= のような、ホームが作業ディレクトリの中に入り込む偽の形を捕まえる）。空と相対の綴りは見ない
  local item
  for item in "$@"; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    if guard_under "$GUARD_HOME" "$item" && ! guard_under "$item" "$GUARD_HOME"; then
      return 0
    fi
  done
  return 1
}

guard_launch_ok() {
  # 外部の命令（date・sha256sum・python など）を起動してよいか。ホームそのものが、入り口の作業
  # ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd のどれかの下にあって、それと同じでないときは、GUARD_EXPOSED を 1 にして 1（何も起動しない。
  # ホームとホームの下のフォルダでの起動は通す）。MSYS・Cygwin はホームを USERPROFILE に固定したので偽のホームの形は起きず、当てない
  # （ドライブの根やホームの上での起動を止めない。POSIX だけ）。起動してよければ、bb.sh と同じ集合を環境から消して（Info の (a)。外部の
  # 命令の起動より前に）0。綴りだけで比べる（子のシェルを起こさず、cd しない。入り口の作業ディレクトリは guard_main が控えた PWD）
  [ -n "$GUARD_EXPOSED" ] && return 1
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *)
      guard_cwd_value
      if guard_home_inside "$GUARD_PWD0" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD"; then
        GUARD_EXPOSED=1
        return 1
      fi
      ;;
  esac
  guard_scrub_env
  return 0
}

guard_on_exit() {
  # EXIT の trap: 残った見張りの子を止め、一時ファイルのフォルダを消す。終了コードは変えない
  [ -n "$GUARD_WATCH_PID" ] && kill "$GUARD_WATCH_PID" 2>/dev/null
  GUARD_WATCH_PID=
  if [ -n "$GUARD_ERRD" ]; then
    command -p rm -rf -- "$GUARD_ERRD" 2>/dev/null
    GUARD_ERRD=
  fi
}

guard_safe_path() {
  # PATH から空・相対の項目と、引数の場所（入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd。そのセッション自身の場所だけを渡す）の
  # 下の項目を除いた値を PATH にする。外部の命令は標準の PATH で引く（command -p）ので、この PATH を使うのは python の段の子だけ（作業
  # ディレクトリ〔対象のリポジトリのこともある〕とその下の bin・node_modules/.bin・有効にした venv などの項目を python の子に渡さない）。
  # 根は除く場所にしない（guard_skip_add）。引数の場所は、子のシェルで cd した後の PWD（論理と物理の 2 通り。物理はシンボリック
  # リンク・macOS の /tmp と /private/tmp・綴りの中の .. を解いたもの。MSYS・Cygwin の PATH の項目は、端末の PATH を mount の表で変えた綴り
  # 〔%TEMP% の下は /tmp/...、Git の置き場所の下は /usr/...〕なので、その綴りにもなる。MSYS では pwd -W の C:/... の綴りも）をすべての OS で
  # 足して比べる（cwd は変えない。外部の命令を起動しない）。比べた綴りは GUARD_SKIPS に残る。項目が残らなければ GUARD_PATH_NONE にする。
  # 子のシェルは、同じ場所の綴り（guard_under で互いに下にある綴り。区切り・MSYS のドライブの綴り・Windows と macOS の大文字小文字を
  # そろえたもの）ごとに 1 回だけ起こし、その 1 回の $(…) で論理・物理・MSYS の pwd -W の綴りをまとめて受け取る（guard_cd_spellings）。
  # 呼ぶのは python を起こす直前の guard_run_python だけ（そのセッション自身の場所への cd を、封印のモードの判定・片づけ・/clear の
  # 持ち越しの段より後にする）。対象の場所（診断区間の印の target_realpath）はここに渡さない（guard_path_without で綴りだけを比べる。cd しない）
  local skip seen
  local -a uniq=()
  GUARD_SKIPS=()
  for skip in "$@"; do
    guard_skip_add "$skip"
  done
  for skip in "$@"; do
    # cd するのは絶対の綴りだけ（// で始まるネットワークの綴りには cd しない。フックから接続を起こさない）
    case ${skip//\\//} in
      //*) continue ;;
      /* | [A-Za-z]:/*) ;;
      *) continue ;;
    esac
    for seen in "${uniq[@]}"; do
      if guard_under "$skip" "$seen" && guard_under "$seen" "$skip"; then
        continue 2
      fi
    done
    uniq[${#uniq[@]}]=$skip
    guard_cd_spellings "$skip"
  done
  guard_path_filter
}

guard_path_without() {
  # 引数の場所（診断区間の印の対象の実体パス）の下の項目を、綴りだけで比べて PATH から除く（cd しない。つながらないネットワークの場所でも
  # 待たない。区切り・MSYS のドライブの綴り・Windows と macOS の大文字小文字は guard_under がそろえる。根・ホーム・ホームの上は除く場所に
  # しない）。除くだけなので、guard_safe_path の前後のどちらに重ねても弱まらない
  local skip
  GUARD_SKIPS=()
  for skip in "$@"; do
    guard_skip_add "$skip"
  done
  guard_path_filter
}

guard_path_filter() {
  # PATH から空・相対の項目と、GUARD_SKIPS の場所の下の項目を除いた値を PATH にする（項目が残らなければ GUARD_PATH_NONE）
  local item out= skip keep IFS=:
  set -f
  for item in $PATH; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    keep=1
    for skip in "${GUARD_SKIPS[@]}"; do
      if guard_under "$item" "$skip"; then
        keep=
        break
      fi
    done
    [ -n "$keep" ] && out=${out:+$out:}$item
  done
  set +f
  # 項目が残らなければ、作業ディレクトリを探さない値にする（空の PATH は作業ディレクトリを探す）
  [ -n "$out" ] || out=$GUARD_PATH_NONE
  PATH=$out
  export PATH
  hash -r
}

guard_under_mnt() {
  # $1 と $2 がどちらも /mnt/<ドライブ>（WSL が Windows のドライブを置く場所。NTFS の既定は大文字小文字を区別しない）かその下なら、大文字小文字に
  # よらずに guard_under と同じ比べをする（綴りだけ）。canary の段の PATH の印（guard_path_flag）だけが使う（印を足す側。Windows でない OS で、
  # 除く場所と違う大文字小文字の綴りの項目を見落とさない）。どちらかが /mnt/<ドライブ> の外なら 1
  local a b rc
  guard_normalize "$1"
  a=${GUARD_NORM%/}
  guard_normalize "$2"
  b=${GUARD_NORM%/}
  case $a in
    /mnt/[A-Za-z] | /mnt/[A-Za-z]/*) ;;
    *) return 1 ;;
  esac
  case $b in
    /mnt/[A-Za-z] | /mnt/[A-Za-z]/*) ;;
    *) return 1 ;;
  esac
  shopt -s nocasematch
  [[ $a == "$b" || $a == "$b"/* ]]
  rc=$?
  shopt -u nocasematch
  return $rc
}

guard_path_flag() {
  # canary の段（B02）の PATH の印。起動した時の PATH（GUARD_PATH0。フックの設定の command は PATH で bash を探さないが、bb.sh を起こすモデルの
  # 命令の bash は、ふつうは同じ項目の PATH で探される）に、空・相対の項目か、綴りに . か .. の段がある絶対の項目（/./・/../ を含む・末尾が /. か
  # /..。字句の .. は除く場所の下を外に見せ、末尾の /. は仮想環境の確かめの親を 1 つずらすので、ファイルシステムで解かずに印を付ける。止めすぎの
  # 側）か、guard_safe_path が除く場所（GUARD_SKIPS。入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd と cd の後の綴り。根・ホーム・
  # ホームの上は含まない）の下の項目（WSL の /mnt/<ドライブ>/ の下どうしは大文字小文字によらない。guard_under_mnt）か、仮想環境の中の項目（親の
  # フォルダに pyvenv.cfg がある項目）があれば、GUARD_FLAGS に R を足す（canary の記録の env_flags に残り、B03 が診断区間を始めない）。綴りは
  # 区切りを / にして比べる。組み込みだけを使い、cd しない。// で始まるネットワークの綴りの項目は、接続を起こさないよう中を見ない（綴りの比べ
  # だけ。bb.sh の bb_python_env_ok と同じ）
  local item v parent skip IFS=:
  case $GUARD_PATH0 in
    '' | :* | *: | *::*)
      GUARD_FLAGS="${GUARD_FLAGS}R"
      return 0
      ;;
  esac
  set -f
  for item in $GUARD_PATH0; do
    v=${item//\\//}
    case $v in
      /* | [A-Za-z]:/*) ;;
      *)
        set +f
        GUARD_FLAGS="${GUARD_FLAGS}R"
        return 0
        ;;
    esac
    case $v in
      */./* | */../* | */. | */..)
        set +f
        GUARD_FLAGS="${GUARD_FLAGS}R"
        return 0
        ;;
    esac
    for skip in "${GUARD_SKIPS[@]}"; do
      if guard_under "$v" "$skip" || guard_under_mnt "$v" "$skip"; then
        set +f
        GUARD_FLAGS="${GUARD_FLAGS}R"
        return 0
      fi
    done
    case $v in
      //*) continue ;;
    esac
    parent=$v
    while [ "${#parent}" -gt 1 ] && [ "${parent%/}" != "$parent" ]; do
      parent=${parent%/}
    done
    parent=${parent%/*}
    if [ -n "$parent" ] && { [ -e "$parent/pyvenv.cfg" ] || [ -L "$parent/pyvenv.cfg" ]; }; then
      set +f
      GUARD_FLAGS="${GUARD_FLAGS}R"
      return 0
    fi
  done
  set +f
  return 0
}

guard_cd_spellings() {
  # $1 絶対の綴り。子のシェル 1 つ（1 回の $(…)）の中で cd し、論理の PWD・物理の PWD（cd -P）と、MSYS では物理の場所の組み込みの
  # pwd -W の綴りを受け取って、それぞれを guard_skip_add に渡す（cd できなかった綴りは足さない。子のシェルは「長さ:綴り」を並べ、
  # 最後の pwd -W だけは「W:」の後ろに出す。$(…) が末尾の改行を落とすのは、元の 1 つずつの $(…) と同じ）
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
    guard_skip_add "$item"
  done
  case $got in
    W:?*) guard_skip_add "${got#W:}" ;;
  esac
  return 0
}

guard_target_path() {
  # 読んだ診断区間の印（GUARD_CONTENT）の target_realpath（B05 が書く対象の実体パス）の下の項目を、綴りだけで PATH から除く（guard_path_without。
  # 対象の場所へ cd しない。外部の命令は標準の PATH で引くので、この PATH を使うのは python の段の子だけ。作業ディレクトリの外にある対象の下の
  # bin・有効にした venv などの項目を python の子に渡さない）。組み込みだけを使う。欄が無い・null のときは何もしない（B05 の前）。綴りを
  # 読めない（\\ と \/ のほかの逃がし）ときは 1（呼び手が止める）
  local value s=$'\001'
  [[ $GUARD_CONTENT =~ $GUARD_RE_TARGET ]] || return 0
  value=${BASH_REMATCH[1]}
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 1 ;;
  esac
  value=${value//$s/\\}
  [ -n "$value" ] || return 0
  # 入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下は python を起こす直前に guard_run_python が除くので、ここでは対象の場所だけを
  # 綴りで比べて除く（除くだけなので、どちらの順に重ねても弱まらない。子のシェルを起こさない）
  guard_path_without "$value"
}

guard_plain_dir() {
  # $1 がリンクでないフォルダなら 0
  [ -d "$1" ] && [ ! -L "$1" ]
}

guard_cwd_value() {
  # 入力の cwd（最上位にちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/ だけを戻す。ほかの逃がしがあれば使わない）を GUARD_CWD に
  local re="[{,][[:space:]]*\"cwd\"$GUARD_RE_STRVAL" value s=$'\001'
  GUARD_CWD=
  case $GUARD_HEAD in
    *'"cwd"'*'"cwd"'*) return 1 ;;
    *'"cwd"'*) ;;
    *) return 1 ;;
  esac
  [[ $GUARD_HEAD =~ $re ]] || return 1
  value=${BASH_REMATCH[1]}
  guard_skeleton "${GUARD_HEAD%%'"cwd"'*}" || return 1
  guard_depth_of "$GUARD_SKEL"
  [ "$GUARD_DEPTH" -eq 1 ] || return 1
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 1 ;;
  esac
  GUARD_CWD=${value//$s/\\}
}

guard_main() {
  local rc marker mode=pre
  # どの終わり方でも、残った見張りの子を止め、一時ファイルのフォルダを片付ける
  trap guard_on_exit EXIT
  # 入り口の作業ディレクトリの綴り（bash の PWD。ファイルシステムに触れない）
  GUARD_PWD0=$PWD
  case ${1:-} in
    '' | B | E | BE) GUARD_FLAGS=${1:-} ;;
    post)
      # PostToolUse（AskUserQuestion）の段（入口のスクリプトの claude-post.sh が起こす）
      mode=post
      GUARD_FLAGS=
      ;;
    *) GUARD_FLAGS=X ;;
  esac
  # 1 先頭 4 KB（LC_ALL=C でバイト単位）。read が 0 で終わり 4,096 バイト未満なら NUL で止まった（malformed）。
  #   read が 0 以外で終わったら入力の終わりに達した（入力の全体が先頭に収まった）
  IFS= read -r -d '' -n "$GUARD_HEAD_MAX" GUARD_HEAD
  rc=$?
  if [ "$rc" -eq 0 ] && [ "${#GUARD_HEAD}" -lt "$GUARD_HEAD_MAX" ]; then
    GUARD_MALFORMED=1
  elif [ "$rc" -ne 0 ]; then
    GUARD_COMPLETE=1
  fi
  # ホームを確かめられなければ、印を探さずに診断区間の外として通す（POSIX で HOME が空のときの今の扱いと同じ）
  guard_home || guard_outside "ホーム（HOME・USERPROFILE）を確かめられません"
  # 外部の命令は標準の PATH で引くので、ここでは PATH を整えず、どこへも cd しない（python の段の子に渡す PATH は、python を起こす直前に
  # guard_run_python が整える。封印のモードの判定・片づけ・/clear の持ち越しの段は、そのセッション自身の場所への cd を待たない）
  GUARD_BASE="$GUARD_HOME/.claude/.local/plugins/$GUARD_PLUGIN_NAME"
  # 2 session_id（先頭の { の直後の鍵で、session_id の形のとき。取れなければ、最上位にちょうど 1 回ある鍵から取る。
  #   「.」で始まる値はフォルダの走査に掛からないので使わない）。使えないときは、PreToolUse なら止める
  if [[ $GUARD_HEAD =~ $GUARD_RE_SID ]]; then
    GUARD_SID=${BASH_REMATCH[1]}
  elif ! guard_sid_fallback; then
    guard_no_session "フックの入力から session_id を取り出せません" "$mode"
  fi
  case $GUARD_SID in
    .*) guard_no_session "session_id の形が診断区間の鍵に使えません" "$mode" ;;
  esac
  # 3 自分の印が無ければ、封印があれば封印のモード、無ければ残った記録を片づけ（guard_tidy）、/clear の持ち越しの記録を見てから
  #   診断区間の前。印があれば診断区間の中
  marker="$GUARD_BASE/control/$GUARD_SID/window.json"
  GUARD_SEAL="$GUARD_BASE/control/$GUARD_SID/seal.json"
  if [ "$mode" = post ]; then
    guard_post "$marker"
  fi
  if [ ! -e "$marker" ] && [ ! -L "$marker" ]; then
    if guard_seal_present; then
      guard_sealed
    fi
    guard_tidy
    guard_clear_handoff
    guard_before_window
  fi
  guard_in_window "$marker"
}

# 試験が関数の定義だけを読み込むとき（source guard.sh --source-only）はここで戻る
if [ "${1:-}" = --source-only ]; then
  return 0 2>/dev/null || exit 2
fi
guard_main "$@"
# ここには来ない（各段が 0 か 2 で終える）。来たときは止める側に倒す
exit 2
