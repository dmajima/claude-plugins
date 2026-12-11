#!/usr/bin/env bash
# bug-bounty の窓のフックの bash の段（08-impl-contracts の 3.3）
#   hooks.json の文字列が、制御面に窓の印・封印・pending があるときだけ、特権モード（-p）の bash で起動する:
#     BASH_ENV= ENV= exec "$BASH" -p "<プラグイン>/references/scripts/hooks/guard.sh" "<B・E・BE・空>"
#   -p の bash は、環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・ENV を取り込まない（LD-56 の (2)。この段を乗っ取らせない）
#   第 1 引数は、フックの環境に BASH_ENV・ENV があったか（値は受け取らない。LD-31 の (5)）。PostToolUse（AskUserQuestion）の段は
#   第 1 引数が post で、窓が開いているときだけ guard.py --phase answer に回答を記録させる（LD-86 の (1)。常に 0）
# - 終了コードは 0（通す）か 2（止める。理由文を標準エラーに 2 行）だけ。標準出力には何も出さない
# - 窓の外（自分の session_id の印も封印も無い）: bash の組み込みだけで 0。pending があり、先頭に canary fire の形が
#   あるときだけ guard.py --phase canary を起動する（止めて記録する。B03 が照合して窓を開く）
# - 入力の先頭から session_id を使えない PreToolUse は、どのセッションの記録かを決められないので止める（LD-100 の (3)。
#   この段が起動されるのは、窓の印・封印・pending・錨・/clear の持ち越しの記録のどれかがあるときだけ）
# - /clear の持ち越し（LD-132 の補いの M-1 の (b)。guard_clear_handoff）: 自分の窓の印も封印も錨も無いセッションで、制御面の
#   clear-handoff/ended の下に記録があるとき、"agent_id" の鍵の形がある入力と、全体が先頭 4 KB に収まらない入力は、同じ作業フォルダ（入力の
#   cwd を seal.sh と同じ規則でそろえた綴り。決められなければ結ぶ）か同じプロジェクト（入力の transcript_path の最後の projects の次の名前。
#   決められなければ結ぶ。LD-132 の補い 4 の I-a）で 60 秒の内の記録（リンク・通常のファイルでない・読めない・時刻の無い記録も結ぶ）があれば
#   止める（deny.clear_handoff。2 行の固定の文）。メインのモデルの呼び出しは止めない。走査では、120 秒より古い、読める
#   通常のファイルの記録を消す（読めない記録は消さない。移すのは seal.sh）。今の時刻は bash 5 以降は組み込みの EPOCHSECONDS（guard_now）
# - PATH（LD-132 の補い 2 の N-2）: guard_main が最初に、PATH から空と相対の項目を除く（guard_safe_path を引数なしで。作業ディレクトリ〔対象の
#   リポジトリのこともある〕に置かれた date・rm・sha256sum などを動かさない。項目が残らなければ /dev/null にして作業ディレクトリを探させない）
# - 封印のモード（自分の封印があり、窓が開いていない。LD-87 の (2)）: bash の段だけで判定する（B31 の後は記録した
#   python が無い）。高速許可の道具（下と同じ検査つき）と、封印した実行の B31 だけを通し、ほかは止める。"agent_id" の鍵の形がある
#   入力（閉じた後も動くサブエージェント）と、全体が先頭 4 KB に収まらない入力は、道具によらず止める（L-1。LD-131 の補い）
# - 窓の中: 高速経路（先頭 4 KB の中で tool_name の鍵がちょうど 1 回で、値が高速許可の名前）と、窓を閉じる命令
#   （B32。tool_input の直下の command がちょうど 1 回で、印の run_id と一致し、期限の内のときだけ）は bash だけで通す。
#   Read・Grep・Glob の高速経路は、入力の全体が先頭 4 KB に収まり、パスの欄が区切り 2 つ（または NT の名前空間の
#   接頭辞）で始まらず（LD-88 の (2)）、"agent_id" の鍵の形が無いとき（H-2。サブエージェントの読み取りの範囲は python の段が見る）
#   だけ。高速許可のほかの道具も、"agent_id" の鍵の形がある入力と全体が先頭 4 KB に収まらない入力は、印の期限の内と確かめてから通す
#   （期限切れの印と封印のときは封印のモードで止める。L-1）。それ以外は、印に記録した python を確かめてから guard.py --phase window に
#   入力の全体（読んだ先頭と残り）を渡す
# - 止めたときの理由文に許可形の命令を書かない（LD-56 の (1)）
# - ホーム（LD-120 の補い 3・LD-128 の (1)。bb.sh・hooks.json の一段目・seal.sh と同じ規則。guard_home）: OSTYPE が msys か cygwin の
#   とき、ホームは USERPROFILE だけ（HOME の値は使わない）。USERPROFILE が空かフォルダとして無ければ、ホームを確かめられないとして
#   印を探さずに 0 で通す。ほかの OSTYPE は HOME のまま（空なら同じく 0）
# - 基点の露出（LD-128 の (1)。guard_launch_ok）: 分かれた形の canary の段と錨のある段は、ホーム側の基点が、フックの作業ディレクトリ・
#   CLAUDE_PROJECT_DIR・入力の cwd・錨の W・canary の段で見た綴りのどれかの下なら、何も起動しない（canary は 0、錨のある PreToolUse は
#   2、PostToolUse は記録せずに 0）。錨の無いセッション（CLI の形）の段は案 B: ホームそのものが、フックの作業ディレクトリ・
#   CLAUDE_PROJECT_DIR・入力の cwd のどれかの下にあって同じでないときだけ止める（窓の中は 2、窓の前の canary と PostToolUse は 0。
#   ホームとホームの下のフォルダでの起動は通す）
# - 締め切り（LD-121。guard_run_python）: python の段を、締め切り（20 秒）の残りを眠る sleep の子と python の終わりの早いほうで
#   見張る（sleep の子が USR1 を送る）。締め切りに達したら python の終わりを待たず、kill の成否によらず、窓の中と封印のモードは
#   2、canary の段は 0、PostToolUse は記録せずに 0 で終える。残り（秒）を python に渡し、python はそれより 3 秒短い予算で書き込みを
#   止める。2 で終える段の python の標準エラーは一時ファイルに受けてから写す（残った python がフックの標準エラーを開いたままに
#   しないため）
# - シェルの鍵の一覧と側（LD-114 の (2)(3)。window-allowlist.json の command_tools と同じ値）: 窓の中の B32 と封印のモードの B31 を
#   bash の段で通すのは、入力の全体が先頭 4 KB に収まり（GUARD_COMPLETE）、tool_input の直下の鍵がその道具の input_keys の中
#   だけで、道具がそのセッションの側（錨の無いセッションは host）のシェルのときだけ
# - 分かれた形（Cowork。12-desktop-cowork-design の 3.4）:
#   - 第 1 引数が split（splitB・splitE・splitBE）: hooks.json の仮想マシンのシェルだけの入り口（一段目なし）。tool_name が vm の名前・
#     先頭に canary fire の形・session_id が使える・自分の錨が無い、がすべて揃うときだけ、候補（CLAUDE_PROJECT_DIR・入力の cwd の順）の
#     W の基点に nonce の pending を探し、フックの python（ホームの hookrun/<run>/.venv）を setup_venv.sh で作り、guard.py の split の段に
#     見つけた基点と claude --version の 1 行を渡す（ほかは 0。L6。締め切りは 25 秒で、達したら 0）
#   - 自分の錨（ホームの control/{sid}/split.json）があるセッション: 端末の窓の写し（split-window.json）が期限の内なら窓の中、無ければ
#     端末の封印で封印のモード、どちらも無ければ窓の前（開く段）。W の窓の印・封印は読まない（INV-S6）。外部の命令を起動する前に、
#     cwd を hookrun の下にし、PATH から相対の項目と W の下の項目を除く。起動する python は錨の hookrun の python だけ（INV-S2）
# bash 3.2 の書き方に限る。JSON を書かない（書くのは guard.py）。入力の本文と環境変数の値を残さない。W に書かない（書くのは guard.py）
# 試験は「source guard.sh --source-only」で関数の定義だけを読み込める（本番の第 1 引数は B・E・BE・空・post・split〔B・E・BE〕だけ）

umask 077
LC_ALL=C
IFS=$' \t\n'
# 締め切りの経過は guard.sh の起動から測る（環境から受け継いだ値を使わない）
SECONDS=0

# ---- 定数（window-allowlist.json と同じ値にする。試験で一致を確かめる）----
# 高速許可（fast_path と progress_tools。Skill は名前の完全一致が要るので python の段で判定する〔LD-56 の (3)〕。
# AskUserQuestion は回答の欄と許可する欄の一覧の検査が要るので、窓の中は python の段で判定する〔LD-86 の (2)・LD-95 の (3)〕）
GUARD_FAST_PATH='Read Grep Glob ToolSearch SubagentHandback TaskStop mcp__ccd_turn__update_plan mcp__ccd_turn__wrap_up'
# B32 の REST（close_form.re）
GUARD_CLOSE_REST='window close --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})'
# B31 の REST（bb_forms の B31 の re。封印のモードで、封印した実行の B31 だけを通す。LD-87 の (2)）
GUARD_END_REST='session end --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})'
# bb.sh のプラグインからの相対（entry_relative）
GUARD_ENTRY_RELATIVE='references/scripts/entry/bb.sh'
# シェルの道具の側（command_tools の side。錨の無いセッションは host、錨のあるセッションは vm の名前だけをシェルとして扱う）
GUARD_HOST_TOOLS='Bash PowerShell'
GUARD_VM_TOOLS='mcp__workspace__bash'
# シェルの道具ごとの tool_input の直下に許す鍵（command_tools の input_keys。「名前=鍵,鍵」を空白で並べる）
GUARD_INPUT_KEYS='Bash=command,description,timeout PowerShell=command,description mcp__workspace__bash=command'

GUARD_HEAD_MAX=4096
GUARD_FILE_MAX=65536
GUARD_ENTRY_MAX=1024
GUARD_WINDOW_MAX_S=28800
# 締め切り（秒。LD-121 の (1)。分かれた形の canary は venv の作成を含めて 25 秒）と、python の予算を残りより短くする幅（秒。LD-121 の (3)）
GUARD_DEADLINE_S=20
GUARD_SPLIT_DEADLINE_S=25
GUARD_BUDGET_MARGIN_S=3
# claude --version の上限（秒。12 の 3.4.5）
GUARD_CLIENT_MAX_S=3
# 分かれた形の canary の段が W を探す候補の順（面の表の cowork.hook_base_sources と同じ値。試験で一致を確かめる）
GUARD_BASE_SOURCES='project_dir input_cwd'
# B02 の REST（canary_form.re）
GUARD_CANARY_REST='canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce ([0-9a-f]{32})'
# LD-132 の補い（M-1 の (b)）: /clear の持ち越しの記録の置き場所（制御面の下）・結ぶ時間（秒）・走査で消す古さ（秒。時間の 2 倍）。seal.sh の
# SEAL_CLEAR_DIR・SEAL_CLEAR_WINDOW_S・SEAL_CLEAR_KEEP_S と同じ値（試験で一致を確かめる）
GUARD_CLEAR_DIR=clear-handoff
GUARD_CLEAR_WINDOW_S=60
GUARD_CLEAR_KEEP_S=120
# LD-132 の補い 2 の N-2: PATH から項目がすべて除かれたときの値（空の PATH は作業ディレクトリを探すので使わない。seal.sh の SEAL_PATH_NONE と
# 同じ）
GUARD_PATH_NONE=/dev/null

# ---- 正規表現（変数に入れて [[ =~ ]] で使う。部品は 0.2 の形）----
GUARD_RUN_RE='r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}'
GUARD_RE_SID='^[[:space:]]*[{][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
# LD-98 の (2): 先頭の鍵で取れないときの session_id（{ か , の後の鍵。最上位でちょうど 1 回のときだけ使う）
GUARD_RE_SID_ANY='[{,][[:space:]]*"session_id"[[:space:]]*:[[:space:]]*"([A-Za-z0-9._-]{1,128})"[[:space:]]*[,}]'
GUARD_RE_TOOL='"tool_name"[[:space:]]*:[[:space:]]*"([A-Za-z0-9_]{1,64})"'
# H-2・L-1（LD-131 の補い）: サブエージェントの呼び出しの印。"agent_id" の鍵の形（引用符で囲んだ名前の後に、空白を挟んでもよい : が
# 続く形）。最上位か入れ子かは見ない。値の文字列の中の綴りは、JSON では引用符が \" で逃がされるので当たらない
GUARD_RE_AGENT_KEY='"agent_id"[[:space:]]*:'
# B32: tool_name の直後の tool_input の最初の欄が command で、その値が B32 の形に全体一致する（入れ子の command に固定しない）。
# 道具の名前は command_tools の全部の名前（どの名前を通すかは guard_side_tool がセッションの側で決める）
GUARD_RE_CMD_HEAD='"tool_name"[[:space:]]*:[[:space:]]*"(Bash|PowerShell|mcp__workspace__bash)"[[:space:]]*,[[:space:]]*"tool_input"[[:space:]]*:[[:space:]]*[{][[:space:]]*"command"[[:space:]]*:[[:space:]]*"bash \\"([^"\\]+)\\" '
GUARD_RE_CLOSE="$GUARD_RE_CMD_HEAD$GUARD_CLOSE_REST"'"[[:space:]]*[,}]'
# B31: B32 と同じ形の照合（封印のモードで使う）
GUARD_RE_END="$GUARD_RE_CMD_HEAD$GUARD_END_REST"'"[[:space:]]*[,}]'
GUARD_RE_CANARY=' canary fire --run ('"$GUARD_RUN_RE"') --nonce '
# 分かれた形の canary の段: 先頭の canary fire の形（run_id と nonce を取り出す。命令の全体の形は python の段が確かめる）
GUARD_RE_CANARY_N=" $GUARD_CANARY_REST"
# 錨（入れ子の無い正規の JSON）の bash が読む欄
GUARD_RE_A_VIEW='"file_view":"(host|vm)"'
GUARD_RE_A_ENTRY='"entry":"([^"\\]+)"'
GUARD_RE_A_BASE='"base":"([^"\\]+)"'
GUARD_RE_VJ_RUN='"run_id":"([^"\\]*)"'
GUARD_RE_A_SKIPS='"skip_paths":\[("[^"\\]+"(,"[^"\\]+")*)\]'
GUARD_RE_PY='"python":"([^"\\]+)"'
GUARD_RE_CFG='"pyvenv_cfg":"([^"\\]+)"'
GUARD_RE_SHA='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'
GUARD_RE_CREATED='"created_epoch":(0|[1-9][0-9]{0,11})[,}]'
GUARD_RE_EXPIRES='"expires_epoch":(0|[1-9][0-9]{0,11})[,}]'
GUARD_RE_RUN='"run_id":"('"$GUARD_RUN_RE"')"'
GUARD_RE_EPOCH='^(0|[1-9][0-9]{0,11})$'
GUARD_RE_SUM='^[0-9a-f]{64}$'
GUARD_RE_DRIVE='^[A-Za-z]:/'
GUARD_RE_MSYSDRIVE='^/([A-Za-z])/(.*)$'
GUARD_RE_CYGDRIVE='^/cygdrive/([A-Za-z])(/.*)?$'
# 鍵の後の文字列の値（JSON の逃がしの綴りのまま取り出す）
GUARD_RE_STRVAL='[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
# LD-132 の補い: 持ち越しの記録（seal.sh が書く 1 行の JSON）の作業フォルダの綴りと時刻（seal.sh の SEAL_RE_REC_KEY・SEAL_RE_REC_EPOCH と同じ）
GUARD_RE_CLEAR_KEY='"cwd_key":"([^"\\]+)"'
GUARD_RE_CLEAR_EPOCH='"epoch":(0|[1-9][0-9]{0,11})[,}]'
# LD-132 の補い 4（I-a）: 持ち越しの記録のプロジェクトの鍵（欄の無い古い形の記録は ? として扱う。seal.sh の SEAL_RE_REC_PROJ と同じ）
GUARD_RE_CLEAR_PROJ='"project_key":"([^"\\]+)"'
# LD-95 の (3)・LD-98 の (2): 入力の骨組み（guard_skeleton。封印のモードの AskUserQuestion と session_id の深さ）を作る部品。逃がしを 1 文字の印にした後の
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
# 窓の印の期限の内と確かめられたら 1（guard_marker_expired が入れる。L-1 の遅らせた高速経路が使う）
GUARD_M_LIVE=
GUARD_SKEL=
GUARD_DEPTH=
GUARD_HOME=
GUARD_KEYS=
# 錨のあるセッション（分かれた形）なら 1（側の縛り・綴りの側の検査が変わる）
GUARD_ANCHORED=
GUARD_REMAIN=
GUARD_PY_PID=
GUARD_WATCH_PID=
GUARD_WATCH=
GUARD_DEADLINE_EXIT=0
GUARD_ERRF=
GUARD_ERRD=
GUARD_ANCHOR=
GUARD_A_RUN=
GUARD_A_VIEW=
GUARD_A_ENTRY=
GUARD_A_BASE=
GUARD_CWD=
GUARD_CLIENT=-
GUARD_CLIENT_LATE=
GUARD_PY_EXTRA=()
GUARD_CANDS=()
GUARD_CAND_PROJECT=
GUARD_CAND_CWD=
# 錨のあるセッションで file_view が vm なら 1（パスの欄の検査を、端末が Windows でも POSIX の規則にする。12 の 3.3.3）
GUARD_VIEW_POSIX=
GUARD_VIEW_NOW=
# 入り口の作業ディレクトリの綴り（PWD と、MSYS の Windows の綴り。LD-128 の (1) の基点の露出の確かめ。guard_main が控え、
# guard_pwd_spellings が GUARD_PWDS にまとめる）
GUARD_PWD0=
GUARD_PWDS=()
# ホーム側の基点が作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下なら 1（何も起動しない。LD-128 の (1)）
GUARD_EXPOSED=
# この呼び出しで作った hookrun/<run>（L-1。自分の錨が無いまま終わるときに消す）
GUARD_MADE_HR=
GUARD_CLIENT_PID=
GUARD_CLIENT_WATCH=
# 外部の命令の PATH から除く綴り（guard_safe_path が求める。分かれた形の canary の段は --skip で python に渡して錨に記録させる）
GUARD_SKIPS=()
# 錨の skip_paths（canary の段で見た綴り。錨のある段は、W にファイルシステムで触れずにこれを使う。L-4）
GUARD_A_SKIPS=()
# LD-132 の補い（M-1 の (b)）: 入力の作業フォルダの綴り（seal.sh の SEAL_KEY と同じ形。決められなければ ?）と、走査で集めた古い記録（消す）。
# LD-132 の補い 4（I-a）: 入力のプロジェクトの鍵（seal.sh の SEAL_PROJ と同じ形。決められなければ ?）
GUARD_CLEAR_KEY='?'
GUARD_CLEAR_PROJ='?'
GUARD_CLEAR_OLD=()

guard_note() {
  printf 'bug-bounty: %s\n' "$1" >&2
}

guard_outside() {
  # $1 理由。窓の外として通す（標準エラーに 1 行）
  guard_note "$1。窓の外として扱います"
  exit 0
}

guard_native() {
  # python（Windows では Windows の実行ファイル）に渡せる綴りを GUARD_NATIVE に入れる（MSYS・Cygwin だけ変換）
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
  elif [[ $p == /* ]] && command -v cygpath >/dev/null 2>&1; then
    GUARD_NATIVE=$(cygpath -m -- "$p" 2>/dev/null) || GUARD_NATIVE=$p
  fi
}

guard_deny() {
  # $1 理由（短い説明）。固定の文と停止ファイルの場所を添えて、終了コード 2 で止める（許可形の命令は書かない。LD-56 の (1)）
  guard_note "診断の窓の中なので止めました（$1）。窓の中で使えるのは bb.sh 経由だけです"
  guard_native "$GUARD_BASE"
  printf '%s\n' "送信を止める停止ファイル: $GUARD_NATIVE/control/STOP（このセッションだけなら $GUARD_NATIVE/control/$GUARD_SID/STOP）" >&2
  exit 2
}

guard_home() {
  # LD-120 の補い 3（LD-128 の (1)・H-1。bb.sh の bb_init_paths・hooks.json の一段目・seal.sh の seal_home・guard.py の bash_home と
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
  # 3.1 の 3 の正規化（文字列だけ。ファイルシステムを見ない）。結果を GUARD_NORM に入れる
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
  # $1 命令の ENTRY。フックの環境の CLAUDE_PLUGIN_ROOT の bb.sh と、正規化して一致すれば 0（3.1 の 1 と 3）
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
  # $1 のファイルの SHA-256 を GUARD_SUM に入れる（sha256sum、無ければ shasum -a 256。どちらも無ければ確かめられない）
  local out
  GUARD_SUM=
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$1" 2>/dev/null) || return 1
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$1" 2>/dev/null) || return 1
  else
    return 1
  fi
  GUARD_SUM=${out:0:64}
  [[ $GUARD_SUM =~ $GUARD_RE_SUM ]]
}

guard_python_ok() {
  # $1 python  $2 pyvenv.cfg  $3 記録した SHA-256。実行できるファイルで、pyvenv.cfg のハッシュが一致すれば 0（3.3 の 5f）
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
  # python を起動する前に bb.sh と同じ集合を消す（INV-44。LD_ と DYLD_ は python の起動の時点で効く）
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
  # LD-121 の (3)・I-3: $1 の締め切り（秒）から guard.sh の起動からの経過（SECONDS。1 秒の粒度の壁時計）を引き、さらに 1 秒を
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
  # 時間なので壁時計の戻りに依らない）。見張りの子を TERM で止めると、眠っている子も止める。cwd は /（残った子が hookrun の下を cwd に
  # したままにならない）。標準入出力は閉じる（フックの標準出力と標準エラーを開いたままにしない）
  (
    cd / 2>/dev/null
    trap 'kill "$s" 2>/dev/null; exit 0' TERM
    sleep "$1" &
    s=$!
    wait "$s"
    kill -"$2" $$ 2>/dev/null
  ) </dev/null >/dev/null 2>&1 &
  GUARD_WATCH=$!
}

guard_deadline_exit() {
  # LD-121 の (2): 締め切りに達した。GUARD_DEADLINE_EXIT が 2 の段（窓の中・封印のモード・開く段）は 2 行の理由文で 2、ほか（canary・
  # PostToolUse）は 0 で終える
  if [ "$GUARD_DEADLINE_EXIT" = 2 ]; then
    guard_deny "フックの判定が時間内に終わりませんでした"
  fi
  exit 0
}

guard_on_deadline() {
  # USR1（見張りの sleep の子が締め切りに送る）。python の終わりを待たず、kill の成否によらず終える（L2）。python の標準エラーの
  # 一時ファイルは写さずに消す（python が開いたままで消せない OS では残る）。見張りの子は終わるところなので、EXIT の trap で止めない
  # （PID の再利用に当てない。L-5）。この呼び出しで作った hookrun/<run> は EXIT の trap が消す（L-1）
  trap '' USR1
  GUARD_WATCH_PID=
  if [ -n "$GUARD_PY_PID" ]; then
    kill "$GUARD_PY_PID" 2>/dev/null
  fi
  if [ -n "$GUARD_ERRD" ]; then
    rm -rf -- "$GUARD_ERRD" 2>/dev/null
  fi
  if [ -n "$GUARD_MADE_HR" ]; then
    # 分かれた形の canary の段でフックの python を作っている途中だった（待っているほかの写しのフックに、作れなかったことを知らせる）
    : >"$GUARD_MADE_HR/.failed" 2>/dev/null
  fi
  guard_deadline_exit
}

guard_run_python() {
  # $1 記録した python  $2 段（window・canary・answer・split）  $3 締め切りに達したときの終了コード（0 か 2）  [$4 締め切りの秒
  # （既定は GUARD_DEADLINE_S）]。GUARD_PY_EXTRA の引数を最後に足す（split の段の --base・--client）。入力の全体を渡し、
  # 終了コードを GUARD_RC に入れる。python には締め切りの残り（--remain）を渡す。見張りは sleep の子（相対の時間なので壁時計の
  # 戻りに依らない）で、締め切りに USR1 を送る。USR1 の trap は wait をすぐに返させる（bash 3.2 でも同じ）。
  # 終了コード 2 で終える段は、python の標準エラーを一時ファイルに受け、終わった後に写す（締め切りで先に終えても、残った python・cat・
  # sleep がフックの標準出力と標準エラーを開いたままにしない）。L-2: 一時ファイルは、自分のセッションのフォルダの下に mkdir で作った
  # 新しいフォルダの中に作り、作った後にリンクでない通常のファイル（FIFO でない）であることを確かめる
  local errf= tmpd content rc
  GUARD_ERRF=
  GUARD_DEADLINE_EXIT=${3:-0}
  guard_remaining "${4:-$GUARD_DEADLINE_S}" || guard_deadline_exit
  guard_scrub_env
  export MSYS_NO_PATHCONV=1
  export MSYS2_ARG_CONV_EXCL='*'
  if [ "$GUARD_DEADLINE_EXIT" = 2 ]; then
    tmpd="$GUARD_BASE/control/$GUARD_SID/.guard-tmp.$$.$RANDOM"
    errf="$tmpd/stderr"
    rc=1
    if guard_plain_dir "$GUARD_BASE/control/$GUARD_SID" && mkdir -- "$tmpd" 2>/dev/null; then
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
      cat
    } 2>/dev/null | "$1" -I -B "$GUARD_SCRIPTS_NATIVE/hooks/guard.py" --phase "$2" --sid "$GUARD_SID" --env-flags "$GUARD_FLAGS" --remain "$GUARD_REMAIN" "${GUARD_PY_EXTRA[@]}" >/dev/null 2>>"$errf" &
  else
    {
      printf '%s' "$GUARD_HEAD"
      cat
    } 2>/dev/null | "$1" -I -B "$GUARD_SCRIPTS_NATIVE/hooks/guard.py" --phase "$2" --sid "$GUARD_SID" --env-flags "$GUARD_FLAGS" --remain "$GUARD_REMAIN" "${GUARD_PY_EXTRA[@]}" >/dev/null &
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
    rm -rf -- "$tmpd" 2>/dev/null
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
  # 3.3 の 4: 窓を開く前。pending があり、先頭に canary fire の形があるときだけ、記録した python を確かめて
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
  # LD-128 の (1) の案 B: ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない（記録せずに 0）
  guard_launch_ok --cli || exit 0
  guard_python_ok "$py" "$cfg" "$sha" || exit 0
  guard_locate || exit 0
  guard_run_python "$py" canary 0
  if [ "$GUARD_RC" = 2 ]; then
    exit 2
  fi
  exit 0
}

guard_side_tool() {
  # LD-114 の (3): $1 がそのセッションの側のシェル（錨の無いセッションは host の名前、錨のあるセッションは vm の名前）なら 0
  local names=$GUARD_HOST_TOOLS
  if [ -n "$GUARD_ANCHORED" ]; then
    names=$GUARD_VM_TOOLS
  fi
  case " $names " in
    *" $1 "*) return 0 ;;
  esac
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
  # N2（LD-114 の (2)）: 入力の全体が先頭 4 KB に収まり（GUARD_COMPLETE）、骨組みの tool_input の鍵がちょうど 1 回で最上位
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
  # 道具がそのセッションの側のシェルで（LD-114 の (3)）、tool_name・tool_input・command の鍵が先頭 4 KB にちょうど 1 回ずつで、
  # tool_name の直後の tool_input の最初の欄の command が形に全体一致し、ENTRY が一致し、--run が $2 と一致し、入力の全体が先頭に
  # 収まって tool_input の直下の鍵が input_keys の中だけのとき（LD-56 の (1)・(6)・LD-114 の (2)）
  local entry run
  guard_side_tool "$GUARD_TOOL" || return 1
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
  if [ -n "$GUARD_ANCHORED" ]; then
    # LD-114 の (4): 錨のあるセッションの ENTRY は錨の綴りと完全一致（正規化しない。ドライブ文字の大小を区別しない扱いもしない）
    [ -n "$GUARD_A_ENTRY" ] && [ "$entry" = "$GUARD_A_ENTRY" ] || return 1
  else
    guard_entry_ok "$entry" || return 1
  fi
  guard_input_keys_ok
}

guard_close_ok() {
  # b 窓を閉じる命令（B32）: --run が印の run_id と一致するときだけ
  guard_form_ok "$GUARD_RE_CLOSE" "$GUARD_W_RUN"
}

guard_seal_present() {
  # 自分の封印の場所に何かあれば 0（壊れていても封印として扱う。止める側に倒す）
  [ -e "$GUARD_SEAL" ] || [ -L "$GUARD_SEAL" ]
}

guard_seal_deny() {
  # LD-87 の (2): 封印のモードで止めたときの 2 行の固定の文（解除の方法・命令は書かない）
  guard_note "診断の後のセッションのため止めました（封印）"
  printf '%s\n' "新しいセッションで作業してください" >&2
  exit 2
}

guard_skeleton() {
  # LD-95 の (3)・LD-98 の (2): $1（JSON か、その先頭の一部）の骨組みを GUARD_SKEL に作る。逃がし（逃がした \ と、\ と次の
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
  # LD-95 の (3): 骨組みの tool_input の鍵がちょうど 1 回で、入力の最上位（深さ 1）にあり、その値が GUARD_ASK_RE の形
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
  # LD-98 の (2): 先頭の鍵で session_id を取れないとき、"session_id" の綴りが先頭にちょうど 1 回あり、それが最上位（深さ 1）の
  # 鍵で、値が 0.2 の形なら GUARD_SID に入れて 0（鍵の順に頼らない。入れ子や 2 回の鍵からは取らない）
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
  # $1 理由  $2 段（pre・post）。LD-100 の (3): session_id を使えないとき、PreToolUse は封印の有無によらず止める（hooks.json の
  # 一段目がこの段を起動するのは、制御面に窓の印・封印・pending・錨・/clear の持ち越しの記録のどれかがあるときだけ。どのセッションの記録かを
  # 決められないので止める側に倒す。窓の中の B32 も止まる。2 行の固定の文。解除の方法・命令は書かない）。PostToolUse（回答の記録）は
  # 窓の外として通す（道具の呼び出しは終わっている。記録はしない）
  if [ "$2" != post ]; then
    guard_note "フックの入力から session_id を使えず、診断の記録（窓の印・封印・canary の待ち・錨・/clear の持ち越しの記録）があるため止めました"
    printf '%s\n' "新しいセッションで作業してください" >&2
    exit 2
  fi
  guard_outside "$1"
}

guard_ask_ok() {
  # LD-86 の (2)・LD-95 の (3): 封印のモードの bash の段の AskUserQuestion の検査（python の段より保守的）。入力の全体が先頭に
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
  # LD-87 の (2): 封印のモード（封印があり、窓が開いていない）。bash の段だけで判定する（B31 の後は記録した python が無い）。
  # 通すのは高速許可の道具（Read・Grep・Glob は LD-88 の検査つき）・AskUserQuestion（LD-86 の (2) の検査つき）と、
  # 封印した実行の B31 だけ。ほかの bb.sh の命令（B01〜B30・B32）・ほかの Bash と PowerShell・Write・Edit 系・Web 系・mcp・
  # Agent・Skill・上記の外の道具は止める。検査に合わないものは、python の段に回さずに止める
  guard_head_tool
  # L-1（LD-131 の補い）: "agent_id" の鍵の形がある入力（窓を閉じた後も動くサブエージェントの呼び出し）は、道具によらず止める。入力の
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
  # $1 理由。封印があれば封印のモード、無ければ窓の外として通す
  if guard_seal_present; then
    guard_sealed
  fi
  guard_outside "$1"
}

guard_clear_deny() {
  # M-1 の (b)（LD-132 の補い）: /clear の持ち越しの記録で止めたときの 2 行の固定の文（符号は deny.clear_handoff。guard.py の
  # CLEAR_HANDOFF_LINES と同じ。解除の方法・命令は書かない）
  guard_note "同じ作業フォルダで、診断の窓か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）"
  printf '%s\n' "新しいセッションで作業してください" >&2
  exit 2
}

guard_clear_key() {
  # M-1 の (b): seal.sh の seal_cwd_key と同じ規則（試験で一致を確かめる）。入力の cwd（ちょうど 1 回ある鍵の文字列の値。逃がしは \\ と \/
  # だけを戻す）を、実体パスにして区切りを / にそろえた綴りを GUARD_CLEAR_KEY に入れる（MSYS の実体パスは組み込みの pwd -W の Windows の
  # 綴り。実体パスに解けない綴りの /c/ はドライブ文字の綴りにそろえる。大文字小文字は比べるときにそろえる〔guard_clear_same〕）。決められない
  # （鍵が無い・2 回・ほかの逃がし・絶対パスでない・" か制御文字を含む）ときは ?（どの作業フォルダとも結ぶ。止める側）。区切り 2 つで始まる
  # 綴り（ネットワークの場所）は実体パスに解かずに綴りのまま使う（フックから接続を起こさない）
  local value s=$'\001' real re="[{,][[:space:]]*\"cwd\"$GUARD_RE_STRVAL"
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
  GUARD_CLEAR_KEY=$value
}

guard_clear_project() {
  # LD-132 の補い 4（I-a）: seal.sh の seal_project_key と同じ規則（試験で一致を確かめる）。入力の transcript_path（ちょうど 1 回ある鍵の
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
  # 今の時刻（秒）を GUARD_NOW に入れる（読めなければ空）。LD-132 の補い 2 の N-2: bash 5 以降は組み込みの EPOCHSECONDS（環境の値と代入で
  # 上書きされない動的な変数。外部の命令を起動しない）を使い、それより前の版だけ date を起動する（bash 3.2・4 の EPOCHSECONDS はただの変数で、
  # 環境から入り得るので読まない）。呼ぶのは guard_launch_ok の後（date を起動し得るため）
  GUARD_NOW=
  [ "${BASH_VERSINFO[0]:-0}" -ge 5 ] && GUARD_NOW=${EPOCHSECONDS:-}
  if ! [[ $GUARD_NOW =~ $GUARD_RE_EPOCH ]]; then
    GUARD_NOW=$(date -u +%s 2>/dev/null) || GUARD_NOW=
    [[ $GUARD_NOW =~ $GUARD_RE_EPOCH ]] || GUARD_NOW=
  fi
}

guard_clear_handoff() {
  # M-1 の (b)（LD-132 の補い）: 自分の窓の印も封印も錨も無いセッション（guard_main が確かめてから呼ぶ）。制御面の clear-handoff/ended の下に
  # 記録があるとき、"agent_id" の鍵の形がある入力か、全体が先頭 4 KB に収まらない入力（鍵の有無を確かめられない）は、同じ作業フォルダ
  # （guard_clear_key。決められなければ結ぶ）か同じプロジェクト（guard_clear_project。決められなければ結ぶ。欄の無い古い形の記録も結ぶ。
  # LD-132 の補い 4 の I-a。seal.sh の seal_same_place と同じ規則）で時間の内（GUARD_CLEAR_WINDOW_S 秒）の記録があれば止める（/clear の直後に、
  # 持ち越しの封印ができる前の新しいセッションと、同じ作業フォルダか同じプロジェクトのほかのセッションのサブエージェントの呼び出し）。
  # リンク・通常のファイルでない・読めない・時刻の無い記録と、置き場所（clear-handoff・ended）がリンクのときの記録は結ぶ（消さない。broken へ
  # 移すのは seal.sh）。今の時刻を読めないときは時間の内として結ぶ。メインのモデルの呼び出し（agent_id の無い、先頭に収まる入力）は止めない。
  # 走査では、時間の 2 倍（GUARD_CLEAR_KEEP_S 秒）より古い、読める通常のファイルの記録を 1 回の rm で消す（一段目の起動が続かないように）。
  # 外部の命令（date・rm）は guard_launch_ok の後だけ起動する。止めなければ 0 で戻る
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
  if guard_launch_ok --cli; then
    guard_now
    now=$GUARD_NOW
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
  if [ "${#GUARD_CLEAR_OLD[@]}" -gt 0 ]; then
    rm -f -- "${GUARD_CLEAR_OLD[@]}" 2>/dev/null
  fi
  if [ -n "$want" ] && [ -n "$hit" ]; then
    guard_clear_deny
  fi
  return 0
}

guard_head_tool() {
  # 先頭 4 KB の tool_name を GUARD_TOOL に入れる（鍵がちょうど 1 回で、tool_input より前にあるときだけ。それ以外は空）
  # 入力に NUL がある（malformed）ときは空にして、高速経路と閉じる命令を使わない（3.3 の 5e で止める）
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
  # H-2・L-1（LD-131 の補い）: 先頭（GUARD_HEAD）に "agent_id" の鍵の形（GUARD_RE_AGENT_KEY）があれば 0。最上位か入れ子かは見ない
  # （入れ子も、窓の中は python の段に回し、封印のモードは止める側に倒す。python の段は最上位だけを見る）
  [[ $GUARD_HEAD =~ $GUARD_RE_AGENT_KEY ]]
}

guard_view_os() {
  # パスの欄の検査に当てる OS の規則を GUARD_VIEW_NOW に入れる（windows か posix）。フックの OS（OSTYPE）で決め、錨のあるセッションで
  # 綴りの側（file_view）が vm なら posix（12 の 3.3.3）
  GUARD_VIEW_NOW=posix
  if [ -z "$GUARD_VIEW_POSIX" ]; then
    case ${OSTYPE:-} in
      msys* | cygwin*) GUARD_VIEW_NOW=windows ;;
    esac
  fi
}

guard_path_value_ok() {
  # LD-88 の (2)・LD-94 の (1): $1 の鍵が先頭に無いか、ちょうど 1 回で値が文字列で、その値に区切り 2 つ（/ と \ の混在を
  # 含む）と NT の名前空間の接頭辞（区切り・? 2 つ・区切り）の形が無いときだけ 0（ファイルシステムに触れない）。
  # $2 が head なら値の先頭だけ（Read の file_path）、any なら位置によらず（Grep の path・Glob の path と pattern）。
  # head は、1 文字目が英字か、区切り 1 つの後に区切り以外が続く形のときだけ（LD-98 の (1)。先頭の空白・全角空白・BOM など、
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
  # LD-98 の補い（core/netspell の path_network と同じ規則）: Windows でない OS では、/net で始まる自動マウントの場所（大文字
  # 小文字を区別しない）も止める。1 文字目が空白・印字できる ASCII の外（全角空白・BOM など、JS の trim で除かれ得る文字）の値は、
  # どの欄も python の段が trim してから判定する。LD-100 の (1): . と .. の部分（区切りの間の . と ..、末尾の . と ..）を含む値は、
  # どの欄も python の段が字句どおりに解いてから /net を判定する（/./net/…・/usr/../net/… を先頭の綴りだけで通さない）。
  # LD-103 の (2): . と .. で始まる相対の値（.・..・./…・../…）も python の段に回す（python の段が入力の cwd と結んでから判定し、
  # cwd が分からなければ止める）。LD-107 の (4): ~ で始まる値（~ だけ・~/…・~<名前>/…）も python の段に回す（python の段が止める。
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
  # LD-104・LD-105: Glob の path と pattern の組み合わせ（欄ごとの検査は guard_path_value_ok が先に行う）。高速経路で通さないものは
  # python の段が判定する（封印のモードでは止める）
  # - Windows でない OS: path のある Glob はすべて回す（LD-104 の (1)。python の段が pattern を path を基点にしても解く）。path の
  #   無い Glob は、pattern が / で始まり根の直下の部分にワイルドカード・波括弧・逃がし（\ は印 \001）・extglob の括弧があるもの
  #   （LD-105 の (1)(3)）と、波括弧があって .. か「{/」「,/」を含むもの（LD-105 の補い。波括弧の選択肢で上がる・根から始まる形）を回す
  # - Windows: path と pattern をつないだ綴り（path の末尾と pattern の先頭のどちらにも区切りが無ければ / を挟む）に、区切りが
  #   2 つ続く形か NT の名前空間の接頭辞の形があれば回す（LD-105 の (2)。LD-104 の (2) を含む）。つなぐ端が空白・印字できる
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
  # 高速経路で通してよいか（LD-88 の (2)・LD-94 の (1)）。Read・Grep・Glob は入力の全体が先頭に収まり、パスの欄が上の検査に
  # 合うときだけ（Read の file_path は先頭、Grep の path と Glob の path・pattern は位置によらず）。Glob は path と pattern の
  # 組み合わせも見る（LD-104）。H-2（LD-131 の補い）: "agent_id" の鍵の形がある Read・Grep・Glob（サブエージェントの呼び出し）は
  # 通さない（窓の中は python の段が読み取りの範囲を見る。封印のモードは止める）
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
  # $1 窓の印。bash が読む欄を GUARD_M_PY・GUARD_M_CFG・GUARD_M_SHA・GUARD_M_CREATED・GUARD_M_EXPIRES と GUARD_W_RUN に入れる。
  # 読めない・欠ければ 1 を返し、GUARD_M_WHY に理由（標準エラーの 1 行）を入れる
  GUARD_M_WHY=
  if ! guard_read_file "$1"; then
    GUARD_M_WHY="窓の印が読めません"
    return 1
  fi
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_PY ]]; then
    GUARD_M_WHY="窓の印の欄（python）が欠けています"
    return 1
  fi
  GUARD_M_PY=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_CFG ]]; then
    GUARD_M_WHY="窓の印の欄（pyvenv_cfg）が欠けています"
    return 1
  fi
  GUARD_M_CFG=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_SHA ]]; then
    GUARD_M_WHY="窓の印の欄（pyvenv_cfg_sha256）が欠けています"
    return 1
  fi
  GUARD_M_SHA=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_CREATED ]]; then
    GUARD_M_WHY="窓の印の欄（created_epoch）が欠けています"
    return 1
  fi
  GUARD_M_CREATED=${BASH_REMATCH[1]}
  if ! [[ $GUARD_CONTENT =~ $GUARD_RE_EXPIRES ]]; then
    GUARD_M_WHY="窓の印の欄（expires_epoch）が欠けています"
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
  # 期限の内と確かめられたときだけ GUARD_M_LIVE を 1 にする（時刻が読めないときは空）
  local now deadline
  GUARD_M_LIVE=
  now=$(date -u +%s 2>/dev/null) || now=
  [[ $now =~ $GUARD_RE_EPOCH ]] || return 1
  deadline=$GUARD_M_EXPIRES
  if [ $((GUARD_M_CREATED + GUARD_WINDOW_MAX_S)) -lt "$deadline" ]; then
    deadline=$((GUARD_M_CREATED + GUARD_WINDOW_MAX_S))
  fi
  if [ "$now" -gt "$deadline" ]; then
    return 0
  fi
  GUARD_M_LIVE=1
  return 1
}

guard_in_window() {
  # 3.3 の 5: 窓の中（自分の session_id の印のファイルがある）
  local marker=$1 late=
  guard_head_tool
  # a 高速経路（bash の組み込みだけ。読み込みは先頭 4 KB だけ）。パスの欄の検査に合わないものは python の段が判定する。
  #   L-1（LD-131 の補い）: "agent_id" の鍵の形がある入力（サブエージェントの呼び出し）と、全体が先頭 4 KB に収まらない入力は、すぐには
  #   通さず、d で窓の期限の内と確かめてから通す（期限切れの印と封印のときは封印のモードで止める。Read・Grep・Glob の "agent_id" は
  #   guard_fast_ok が通さないので python の段が範囲を見る〔H-2〕）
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
  fi
  # c 印の bash が読む欄（読めない・欠ける → 封印があれば封印のモード、無ければ窓の外）
  guard_marker_fields "$marker" || guard_outside_or_sealed "$GUARD_M_WHY"
  # LD-128 の (1) の案 B: ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない
  # （date・python も。止める）
  guard_launch_ok --cli || guard_deny "ホームが作業ディレクトリの下にあるので、フックの判定の部品を起動しません"
  # d 期限（expires_epoch と作成 + 28,800 秒の早いほう。時刻が読めなければ python の段に任せる）。期限切れは、
  # 封印があれば封印のモード（B32 も止める。LD-87 の (2)）、無ければ窓の外。B32 の判定より前に確かめる
  if guard_marker_expired; then
    guard_outside_or_sealed "窓の期限が切れています"
  fi
  # a の続き: 遅らせた高速経路の道具は、期限の内と確かめられた窓でだけ通す（時刻が読めなければ python の段が判定する）
  if [ -n "$late" ] && [ -n "$GUARD_M_LIVE" ]; then
    exit 0
  fi
  # b 窓を閉じる命令（B32）。python が壊れていても通す（malformed のときは GUARD_TOOL が空なので通らない）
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
  # LD-86 の (1): AskUserQuestion の PostToolUse（第 1 引数 post）。自分の窓が開いている（印が読めて期限の内）ときだけ、記録した
  # python を確かめて guard.py --phase answer に入力の全体を渡す（回答を制御面の answers/ に記録する）。道具の呼び出しは
  # 終わっているので止めない（常に 0）
  local marker=$1
  [ -z "$GUARD_MALFORMED" ] || exit 0
  if [ ! -f "$marker" ] || [ -L "$marker" ]; then
    exit 0
  fi
  guard_marker_fields "$marker" || exit 0
  # LD-128 の (1) の案 B: ホームそのものが作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下にあって同じでないなら、何も起動しない（記録せずに 0）
  guard_launch_ok --cli || exit 0
  if guard_marker_expired; then
    exit 0
  fi
  guard_python_ok "$GUARD_M_PY" "$GUARD_M_CFG" "$GUARD_M_SHA" || exit 0
  guard_locate || exit 0
  guard_run_python "$GUARD_M_PY" answer 0
  exit 0
}

# ---- 分かれた形（Cowork。12-desktop-cowork-design の 3.4.3〜3.4.5・LD-114〜LD-117・LD-125）----

guard_split_native() {
  # $1 の綴りを python に渡せる形にし、区切りを / にして GUARD_NATIVE に入れる
  guard_native "$1"
  GUARD_NATIVE=${GUARD_NATIVE//\\//}
}

guard_under() {
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけで比べる。MSYS の綴りはドライブ文字の綴りにそろえ、Windows と macOS
  # では大文字小文字を区別しない〔L-3。APFS の既定。PATH の除外と基点の露出の確かめを広げる側〕）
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
  # $1 を GUARD_SKIPS に足す（空・相対の綴りと、同じ綴りの重複を除く。区切りは / にする）
  local s v=${1//\\//}
  case $v in
    /?* | [A-Za-z]:/?*) ;;
    *) return 0 ;;
  esac
  set -- "$v"
  for s in "${GUARD_SKIPS[@]}"; do
    [ "$s" = "$1" ] && return 0
  done
  GUARD_SKIPS[${#GUARD_SKIPS[@]}]=$1
}

guard_base_exposed() {
  # LD-128 の (1)（H-1 の (2)）: ホーム側の基点（GUARD_BASE）が、引数の場所（フックの作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd・
  # W・canary の段で見た綴り）のどれかそのものか、その下なら 0（綴りだけで比べる。ファイルシステムに触れず、外部の命令を起動しない）。
  # 空と相対の綴りは見ない
  local item
  for item in "$@"; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    if guard_under "$GUARD_BASE" "$item"; then
      return 0
    fi
  done
  return 1
}

guard_pwd_spellings() {
  # LD-128 の (1): 入り口の作業ディレクトリの綴り（guard_main が控えた PWD と、MSYS では組み込みの pwd -W の Windows の綴り〔mount の表で
  # 変えた /tmp/... などを戻す〕）を GUARD_PWDS に入れる（1 回だけ。外部の命令を起動せず、cd しない。呼ぶのは cwd を変える前）
  local w
  [ "${#GUARD_PWDS[@]}" -gt 0 ] && return 0
  GUARD_PWDS=("$GUARD_PWD0")
  case ${OSTYPE:-} in
    msys*)
      w=$(pwd -W 2>/dev/null) && GUARD_PWDS[1]=$w
      ;;
  esac
}

guard_home_inside() {
  # LD-128 の (1) の案 B（CLI の窓の段）: ホーム（GUARD_HOME）が、引数の場所のどれかの下にあって、それと同じでなければ 0（綴りだけ。
  # Git Bash の <作業ディレクトリ>/= のような、ホームが作業ディレクトリの中に入り込む偽の形を捕まえる）。空と相対の綴りは見ない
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
  # LD-128 の (1)（H-1 の (2)）: 外部の命令を起動してよいか。ホーム側の基点が、入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の
  # cwd・引数の場所（W・canary の段で見た綴り）のどれの下にも無ければ、bb.sh と同じ集合を環境から消して（Info の (a)。外部の命令の
  # 起動より前に。INV-44）0。下にあれば GUARD_EXPOSED を 1 にして 1（何も起動しない）。第 1 引数が --cli なら（錨の無いセッションの
  # 段。案 B）、ホームそのものが入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd のどれかの下にあって、それと同じでないとき
  # だけ止める（ホームとホームの下のフォルダでの起動は通す）
  local cli=
  if [ "${1:-}" = --cli ]; then
    cli=1
    shift
  fi
  [ -n "$GUARD_EXPOSED" ] && return 1
  guard_cwd_value
  guard_pwd_spellings
  if [ -n "$cli" ]; then
    # 直しの確かめの新しい弱さの 1: MSYS・Cygwin はホームを USERPROFILE に固定したので偽のホームの形は起きない（ドライブの根やホームの
    # 上での起動を止めない）。案 B は POSIX だけで当てる
    case ${OSTYPE:-} in
      msys* | cygwin*) ;;
      *)
        if guard_home_inside "${GUARD_PWDS[@]}" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD"; then
          GUARD_EXPOSED=1
          return 1
        fi
        ;;
    esac
  elif guard_base_exposed "${GUARD_PWDS[@]}" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD" "$@"; then
    GUARD_EXPOSED=1
    return 1
  fi
  guard_scrub_env
  return 0
}

guard_drop_hookrun() {
  # L-1: この呼び出しで作った hookrun/<run>（GUARD_MADE_HR）を、自分の錨が無いときだけ消す。基点・hookrun がリンクでないフォルダの
  # ときだけ触れ、hookrun/<run> がリンクならリンクだけ、フォルダなら中身ごと消す（cwd を / にしてから）
  local hr=$GUARD_MADE_HR
  [ -n "$hr" ] || return 0
  GUARD_MADE_HR=
  if [ -e "$GUARD_ANCHOR" ] || [ -L "$GUARD_ANCHOR" ]; then
    return 0
  fi
  guard_plain_dir "$GUARD_BASE" && guard_plain_dir "$GUARD_BASE/hookrun" || return 0
  cd / 2>/dev/null || return 0
  if [ -L "$hr" ]; then
    rm -f -- "$hr" 2>/dev/null
  elif [ -d "$hr" ]; then
    rm -rf -- "$hr" 2>/dev/null
  fi
  return 0
}

guard_on_exit() {
  # L-5・L-1・L-2（EXIT の trap）: 残った見張りの子と claude --version を止め、一時ファイルのフォルダを消し、この呼び出しで作った
  # hookrun/<run> を、自分の錨が無ければ消す。終了コードは変えない
  [ -n "$GUARD_WATCH_PID" ] && kill "$GUARD_WATCH_PID" 2>/dev/null
  [ -n "$GUARD_CLIENT_WATCH" ] && kill "$GUARD_CLIENT_WATCH" 2>/dev/null
  [ -n "$GUARD_CLIENT_PID" ] && kill "$GUARD_CLIENT_PID" 2>/dev/null
  GUARD_WATCH_PID=
  GUARD_CLIENT_WATCH=
  GUARD_CLIENT_PID=
  if [ -n "$GUARD_ERRD" ]; then
    rm -rf -- "$GUARD_ERRD" 2>/dev/null
    GUARD_ERRD=
  fi
  guard_drop_hookrun
}

guard_safe_path() {
  # INV-S2（LD-116 の (4)）: PATH から空・相対の項目と、引数の場所（W・候補）の下の項目を除いた値を PATH にする。以後の外部の命令は、
  # この PATH で見つかる絶対パスの実行ファイルだけが動く（相対の項目と W の下の実行ファイルを見つけない）。MSYS・Cygwin の PATH の
  # 項目は、端末の PATH を mount の表で変えた綴り（%TEMP% の下は /tmp/...、Git の置き場所の下は /usr/...）なので、引数の場所も同じ
  # 変え方の綴り（子のシェルで cd した後の PWD。論理と物理の 2 通り）を足して比べる（cwd は変えない。外部の命令を起動しない）。
  # 比べた綴り（空と重複を除く）は GUARD_SKIPS に残す（分かれた形の canary の段が錨に記録させる。L-4）。第 1 引数が --recorded なら、
  # 残りは錨に記録した綴りなので、子のシェルで cd しない（L-4: 錨のある段は W にファイルシステムで触れない）。
  # LD-132 の補い 2 の N-2: guard_main が引数なしで最初に呼ぶ（空・相対の項目だけを除く）。項目が残らなければ GUARD_PATH_NONE にする
  local item out= skip keep IFS=: walk=1
  if [ "${1:-}" = --recorded ]; then
    walk=
    shift
  fi
  GUARD_SKIPS=()
  for skip in "$@"; do
    guard_skip_add "$skip"
  done
  case ${OSTYPE:-} in
    msys* | cygwin*)
      for skip in "$@"; do
        [ -n "$walk" ] && [ -n "$skip" ] || continue
        item=$(CDPATH= cd -- "$skip" 2>/dev/null && printf '%s' "$PWD") && guard_skip_add "$item"
        item=$(CDPATH= cd -P -- "$skip" 2>/dev/null && printf '%s' "$PWD") && guard_skip_add "$item"
      done
      ;;
  esac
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
  # LD-132 の補い 2 の N-2: 項目が残らなければ、作業ディレクトリを探さない値にする（空の PATH は作業ディレクトリを探す）
  [ -n "$out" ] || out=$GUARD_PATH_NONE
  PATH=$out
  export PATH
  hash -r
}

guard_plain_dir() {
  # $1 がリンクでないフォルダなら 0
  [ -d "$1" ] && [ ! -L "$1" ]
}

guard_hookrun_cd() {
  # $1 run_id。cwd を端末のホーム側の基点の hookrun/<run> にする（無ければ hookrun、それも無ければ基点。リンクは使わない。INV-S2）
  local d
  guard_plain_dir "$GUARD_BASE" || return 1
  for d in "$GUARD_BASE/hookrun/$1" "$GUARD_BASE/hookrun" "$GUARD_BASE"; do
    if guard_plain_dir "$d" && cd -- "$d" 2>/dev/null; then
      return 0
    fi
  done
  return 1
}

guard_anchor_fields() {
  # 錨（ホームの control/{sid}/split.json。フックだけが書く。入れ子の無い正規の JSON）の bash が読む欄を GUARD_A_* と GUARD_M_PY・
  # GUARD_M_CFG・GUARD_M_SHA に入れる。読めない・欠ける・別のセッションのものなら 1
  GUARD_A_RUN=
  GUARD_A_VIEW=
  GUARD_A_ENTRY=
  GUARD_A_BASE=
  guard_read_file "$GUARD_ANCHOR" || return 1
  [[ $GUARD_CONTENT == *'"schema":"bb.split/1"'* && $GUARD_CONTENT == *"\"session_id\":\"$GUARD_SID\""* ]] || return 1
  [[ $GUARD_CONTENT =~ $GUARD_RE_RUN ]] || return 1
  GUARD_A_RUN=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_A_VIEW ]] || return 1
  GUARD_A_VIEW=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_A_ENTRY ]] || return 1
  GUARD_A_ENTRY=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_A_BASE ]] || return 1
  GUARD_A_BASE=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_PY ]] || return 1
  GUARD_M_PY=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_CFG ]] || return 1
  GUARD_M_CFG=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_SHA ]] || return 1
  GUARD_M_SHA=${BASH_REMATCH[1]}
  # L-4・M-2: canary の段で見た綴り（skip_paths。" と \ を含まない文字列の配列）
  [[ $GUARD_CONTENT =~ $GUARD_RE_A_SKIPS ]] || return 1
  guard_split_list "${BASH_REMATCH[1]}"
  return 0
}

guard_split_list() {
  # $1（"a","b" の形。各項目は " と \ を含まない）を GUARD_A_SKIPS の配列にする
  local rest=$1 item
  GUARD_A_SKIPS=()
  while [ -n "$rest" ]; do
    item=${rest%%'","'*}
    if [ "$item" = "$rest" ]; then
      rest=
    else
      rest=${rest#*'","'}
    fi
    item=${item#\"}
    item=${item%\"}
    [ -n "$item" ] && GUARD_A_SKIPS[${#GUARD_A_SKIPS[@]}]=$item
  done
}

guard_copy_open() {
  # 端末の窓の写し（ホームの control/{sid}/split-window.json）が錨の run_id で、端末の時計で期限の内（作成が今より後でない）なら 0。
  # L-6: 閉じた印（control/{sid}/split-window.closed）が在れば、写しが在っても閉じている（延長が作り直した写しを使わない）
  local copy="$GUARD_BASE/control/$GUARD_SID/split-window.json" now deadline
  if [ -e "$GUARD_BASE/control/$GUARD_SID/split-window.closed" ] || [ -L "$GUARD_BASE/control/$GUARD_SID/split-window.closed" ]; then
    return 1
  fi
  guard_read_file "$copy" || return 1
  [[ $GUARD_CONTENT == *'"schema":"bb.split-window/1"'* && $GUARD_CONTENT == *"\"session_id\":\"$GUARD_SID\""* ]] || return 1
  [[ $GUARD_CONTENT =~ $GUARD_RE_RUN ]] && [ "${BASH_REMATCH[1]}" = "$GUARD_A_RUN" ] || return 1
  [[ $GUARD_CONTENT =~ $GUARD_RE_CREATED ]] || return 1
  GUARD_M_CREATED=${BASH_REMATCH[1]}
  [[ $GUARD_CONTENT =~ $GUARD_RE_EXPIRES ]] || return 1
  GUARD_M_EXPIRES=${BASH_REMATCH[1]}
  now=$(date -u +%s 2>/dev/null) || return 1
  [[ $now =~ $GUARD_RE_EPOCH ]] || return 1
  [ "$GUARD_M_CREATED" -le "$now" ] || return 1
  deadline=$GUARD_M_EXPIRES
  if [ $((GUARD_M_CREATED + GUARD_WINDOW_MAX_S)) -lt "$deadline" ]; then
    deadline=$((GUARD_M_CREATED + GUARD_WINDOW_MAX_S))
  fi
  [ "$now" -le "$deadline" ]
}

guard_anchored() {
  # $1 段（pre か post）。12 の 2.4: 錨のあるセッション。判定の材料は端末の錨・窓の写し・封印だけ（INV-S6。W の窓の印・封印・判定の
  # 記録の写しを読まない）。外部の命令を起動する前に、cwd を hookrun の下にし、PATH から相対の項目と W の下の項目を除く（INV-S2）
  local mode=${1:-pre} w
  GUARD_ANCHORED=1
  guard_head_tool
  if ! guard_anchor_fields; then
    # 錨を読めない: PostToolUse は記録しない。PreToolUse は封印のモード（B31 も通さない。GUARD_A_ENTRY は空。bash の段だけで決まる）
    [ "$mode" = post ] && exit 0
    GUARD_A_ENTRY=
    guard_sealed
  fi
  # 綴りの側（file_view）が vm なら、端末が Windows でもパスの欄は POSIX の規則（3.3.3）
  [ "$GUARD_A_VIEW" = vm ] && GUARD_VIEW_POSIX=1
  w=${GUARD_A_BASE%/.claude/.local/plugins/bug-bounty}
  # LD-128 の (1)（H-1 の (2)）: ホーム側の基点が、W・作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd の下なら何も起動しない
  # （PreToolUse は 2、PostToolUse は記録せずに 0）。起動してよければ、外部の命令の前に bb.sh と同じ集合を消す（Info の (a)）
  if ! guard_launch_ok "$w" "${GUARD_A_SKIPS[@]}"; then
    [ "$mode" = post ] && exit 0
    guard_deny "ホーム側の基点が作業フォルダの下にあるので、フックの判定の部品を起動しません"
  fi
  if ! guard_hookrun_cd "$GUARD_A_RUN"; then
    [ "$mode" = post ] && exit 0
    guard_deny "フックの python の置き場所（ホーム側の基点）を確かめられません"
  fi
  # M-2・L-4（LD-128 の (3)(4)）: PATH から、W・canary の段で見た綴り（錨の skip_paths）・今の CLAUDE_PROJECT_DIR と入力の cwd の下の
  # 項目を除く（綴りだけで比べる。W にファイルシステムで触れない）
  guard_safe_path --recorded "$w" "${GUARD_A_SKIPS[@]}" "${CLAUDE_PROJECT_DIR:-}" "$GUARD_CWD"
  if [ "$mode" = post ]; then
    # 12 の 3.5 の 1: 窓が開いている（端末の窓の写し）ときだけ、錨の python で回答を W の answers に記録する（常に 0）
    guard_copy_open || exit 0
    [ -z "$GUARD_MALFORMED" ] || exit 0
    guard_anchor_python_ok || exit 0
    guard_locate || exit 0
    guard_run_python "$GUARD_HOOK_PY" answer 0
    exit 0
  fi
  if guard_copy_open; then
    guard_anchored_window
  fi
  if guard_seal_present; then
    guard_sealed
  fi
  guard_pre_open
}

guard_anchored_window() {
  # 錨のあるセッションの窓の中（端末の窓の写しが期限の内）。高速経路と B32（bash の段。通す前に写しを消す）のほかは、錨の python を
  # 確かめて python の段（締め切りで 2）
  local copy="$GUARD_BASE/control/$GUARD_SID/split-window.json"
  if [ -n "$GUARD_TOOL" ]; then
    case " $GUARD_FAST_PATH " in
      *" $GUARD_TOOL "*)
        if guard_fast_ok; then
          exit 0
        fi
        ;;
    esac
  fi
  GUARD_W_RUN=$GUARD_A_RUN
  if guard_close_ok; then
    # 12 の 3.4.4 の 4: 通す前に端末の窓の写しを消す（リンクならリンクだけ。触れるのは端末のホーム側の基点だけ）。消せなければ止める。
    # L-6: 消す前に閉じた印（フォルダ。mkdir で作る。リンクをたどらず、FIFO で止まらない）を置く（並んで走る延長が写しを作り直しても、
    # 印があれば窓は閉じている）
    guard_plain_dir "$GUARD_BASE/control/$GUARD_SID" && mkdir -- "$GUARD_BASE/control/$GUARD_SID/split-window.closed" 2>/dev/null
    rm -f -- "$copy" 2>/dev/null
    if [ -e "$copy" ] || [ -L "$copy" ]; then
      guard_deny "端末の窓の写しを消せません"
    fi
    exit 0
  fi
  guard_anchored_python
}

guard_anchored_python() {
  # 錨のあるセッションの python の段（窓の中・窓の前の開く段。どちらも締め切りで 2。N1）。起動するのは錨の hookrun の python だけ
  if [ -n "$GUARD_MALFORMED" ]; then
    guard_deny "フックの入力に NUL があります"
  fi
  # M-1（LD-128 の (2)）: 錨の python は hookrun/<錨の run>/.venv の決まった場所のものだけ（リンク・pyvenv.cfg の home も確かめる）
  if ! guard_anchor_python_ok; then
    guard_deny "記録した python を確かめられません（hookrun の外・リンク・無い・pyvenv.cfg のハッシュの不一致・pyvenv.cfg の home が作業フォルダの下）"
  fi
  if ! guard_locate; then
    guard_deny "判定のスクリプト（guard.py）が見つかりません"
  fi
  guard_run_python "$GUARD_HOOK_PY" window 2
  case $GUARD_RC in
    0) exit 0 ;;
    2) exit 2 ;;
  esac
  guard_deny "判定のスクリプト（guard.py）が失敗しました（終了コード $GUARD_RC）"
}

guard_pre_open() {
  # 12 の 3.4.4 の 1・N1: 錨のある窓の前（端末の窓の写しも封印も無い）。仮想マシンのシェルのほかの道具は通す。仮想マシンのシェルでも、
  # 入力の全体が先頭に収まり、逃がし（\）が無く、錨の ENTRY の綴りを含まない命令は通す。ほかは錨の python の段（開く段）が決める
  # （開く形に完全一致なら封印と窓の写しを置いて allow の行を書いてから通し、錨の ENTRY を含むほかの形は止める）
  if [ -n "$GUARD_TOOL" ]; then
    case " $GUARD_VM_TOOLS " in
      *" $GUARD_TOOL "*) ;;
      *) exit 0 ;;
    esac
    if [ -n "$GUARD_COMPLETE" ] && [[ $GUARD_HEAD != *'\'* ]] && [[ $GUARD_HEAD != *"$GUARD_A_ENTRY"* ]]; then
      exit 0
    fi
  fi
  guard_anchored_python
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

guard_candidate_ok() {
  # 12 の 3.4.3 の 2: 候補（区切りを / にし、末尾の / を除いた綴り）が、絶対パス（根そのものとドライブの根を除く）・制御文字なし・
  # " $ ` を含まない・ネットワークの綴りでない（区切り 2 つ・NT の名前空間の接頭辞・Windows でない OS の /net）・. と .. の部分と続く
  # 区切りが無いなら 0（文字列だけ。lstat の前に確かめる）
  local c=$1
  [ -n "$c" ] && [ "${#c}" -le "$GUARD_ENTRY_MAX" ] || return 1
  case $c in
    *[[:cntrl:]]* | *[\"\$\`]*) return 1 ;;
    //* | /[?][?]/* | *//*) return 1 ;;
    */./* | */../* | */. | */..) return 1 ;;
    /* | [A-Za-z]:/*) ;;
    *) return 1 ;;
  esac
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *)
      case $c in
        /[Nn][Ee][Tt] | /[Nn][Ee][Tt]/*) return 1 ;;
      esac
      ;;
  esac
  return 0
}

guard_pending_at() {
  # $1 候補  $2 nonce の SHA-256。<候補>/.claude/.local/plugins/bug-bounty/pending/<SHA-256>.json が、リンクでない通常のファイルで、
  # 候補から pending までの各部分がリンクでないフォルダなら 0（lstat。文字列の確かめの後に呼ぶ）
  local d=$1 part
  for part in .claude .local plugins bug-bounty pending; do
    d="$d/$part"
    guard_plain_dir "$d" || return 1
  done
  [ -f "$d/$2.json" ] && [ ! -L "$d/$2.json" ]
}

guard_text_sha256() {
  # $1 の文字列の SHA-256 を GUARD_SUM に（sha256sum か shasum。PATH は guard_safe_path の後の値）
  local out
  GUARD_SUM=
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(printf '%s' "$1" | sha256sum 2>/dev/null) || return 1
  elif command -v shasum >/dev/null 2>&1; then
    out=$(printf '%s' "$1" | shasum -a 256 2>/dev/null) || return 1
  else
    return 1
  fi
  GUARD_SUM=${out:0:64}
  [[ $GUARD_SUM =~ $GUARD_RE_SUM ]]
}

guard_hookrun_root() {
  # 端末のホーム側の基点の hookrun（無ければ作る）に cwd を移す。基点と hookrun がリンクでないフォルダのときだけ 0（INV-S2。hookrun を
  # 作る mkdir も、入力の cwd〔W のことがある〕でなく / を cwd にして起動する）
  [ ! -L "$GUARD_BASE" ] && [ ! -L "$GUARD_BASE/hookrun" ] || return 1
  if [ ! -e "$GUARD_BASE/hookrun" ]; then
    cd / 2>/dev/null || return 1
    mkdir -p -- "$GUARD_BASE/hookrun" 2>/dev/null || return 1
  fi
  guard_plain_dir "$GUARD_BASE" && guard_plain_dir "$GUARD_BASE/hookrun" || return 1
  cd -- "$GUARD_BASE/hookrun" 2>/dev/null
}

guard_hookrun_python() {
  # $1 hookrun/<run>。フックの python（.venv の Scripts/python.exe か bin/python）の綴りを GUARD_HOOK_PY に（実行できるファイルのとき 0）。
  # .venv と bin・Scripts のフォルダはリンクでないこと。Windows の Scripts/python.exe はリンクでない通常のファイルだけ。POSIX の bin/python
  # は、python -m venv の POSIX の既定で元の python へのリンクとして作られるので、リンクでも、たどった先が実行できる通常のファイルなら
  # 使う（hookrun はこのフックが作ったホーム側の基点の下で W の外。元の python は除いた PATH から setup_venv.sh が選ぶ）
  local py
  GUARD_HOOK_PY=
  guard_plain_dir "$1/.venv" || return 1
  py="$1/.venv/Scripts/python.exe"
  if guard_plain_dir "$1/.venv/Scripts" && [ -f "$py" ] && [ -x "$py" ] && [ ! -L "$py" ]; then
    guard_split_native "$py"
    GUARD_HOOK_PY=$GUARD_NATIVE
    return 0
  fi
  py="$1/.venv/bin/python"
  if guard_plain_dir "$1/.venv/bin" && [ -f "$py" ] && [ -x "$py" ]; then
    guard_split_native "$py"
    GUARD_HOOK_PY=$GUARD_NATIVE
    return 0
  fi
  return 1
}

guard_same_path() {
  # $1 と $2 が同じ綴りか（guard_normalize でそろえ、末尾の / を除いて比べる。MSYS・Cygwin は大文字小文字を区別しない）
  local a b rc
  guard_normalize "$1"
  a=${GUARD_NORM%/}
  guard_normalize "$2"
  b=${GUARD_NORM%/}
  [ -n "$a" ] && [ -n "$b" ] || return 1
  case ${OSTYPE:-} in
    msys* | cygwin*)
      shopt -s nocasematch
      [[ $a == "$b" ]]
      rc=$?
      shopt -u nocasematch
      return $rc
      ;;
  esac
  [ "$a" = "$b" ]
}

guard_skipped() {
  # $1 が GUARD_SKIPS（W・候補と、その別名の綴り）か GUARD_PWDS（入り口の作業ディレクトリ）のどれかそのものか、その下なら 0（綴りだけ。
  # 空と相対の綴りは見ない）
  local s
  for s in "${GUARD_SKIPS[@]}" "${GUARD_PWDS[@]}"; do
    case $s in
      /?* | [A-Za-z]:/?*) ;;
      *) continue ;;
    esac
    guard_under "$1" "$s" && return 0
  done
  return 1
}

guard_venv_home_ok() {
  # M-1（LD-128 の (2)）: $1 の .venv の pyvenv.cfg の home と executable の値（Windows の Scripts/python.exe は home の python を起動する）と、
  # POSIX の bin/python のリンクの先（readlink で 8 段まで。相対の綴りは字句で . と .. を畳む）が、GUARD_SKIPS の下でなければ 0。鍵は
  # python の venv の読み方（最初の = の前と後ろの前後の空白を除き、鍵は大文字小文字によらない）に合わせ、同じ鍵が何回あっても全部を
  # 確かめる。pyvenv.cfg を読めない・home の行が無い・リンクを読めない・8 段を超えるときは 1（起動しない側）
  local venv=$1 rest line key value home= py target i=0 nl=$'\n' hit
  guard_read_file "$venv/pyvenv.cfg" || return 1
  rest=$GUARD_CONTENT
  while [ -n "$rest" ]; do
    line=${rest%%"$nl"*}
    if [ "$line" = "$rest" ]; then
      rest=
    else
      rest=${rest#*"$nl"}
    fi
    line=${line%$'\r'}
    case $line in
      *=*) ;;
      *) continue ;;
    esac
    key=${line%%=*}
    key=${key#"${key%%[![:space:]]*}"}
    key=${key%"${key##*[![:space:]]}"}
    value=${line#*=}
    value=${value#"${value%%[![:space:]]*}"}
    value=${value%"${value##*[![:space:]]}"}
    hit=
    shopt -s nocasematch
    case $key in
      home) hit=home ;;
      executable) hit=executable ;;
    esac
    shopt -u nocasematch
    case $hit in
      home)
        [ -n "$value" ] && home=$value
        guard_skipped "$value" && return 1
        ;;
      executable)
        guard_skipped "$value" && return 1
        ;;
    esac
  done
  [ -n "$home" ] || return 1
  py="$venv/bin/python"
  while [ -L "$py" ]; do
    [ "$i" -lt 8 ] || return 1
    target=$(readlink -- "$py" 2>/dev/null) || return 1
    [ -n "$target" ] || return 1
    case $target in
      /*) ;;
      *) target="${py%/*}/$target" ;;
    esac
    guard_fold_dots "$target"
    target=$GUARD_FOLDED
    guard_skipped "$target" && return 1
    py=$target
    i=$((i + 1))
  done
  return 0
}

guard_fold_dots() {
  # $1（/ で始まる綴り）の空の部分・. ・.. を字句で畳んだ綴りを GUARD_FOLDED に入れる（ファイルシステムに触れない。根より上の .. は
  # 根で止める）。/ で始まらない綴りはそのまま
  local IFS=/ part parts n
  GUARD_FOLDED=$1
  case $1 in
    /*) ;;
    *) return 0 ;;
  esac
  parts=()
  set -f
  for part in $1; do
    case $part in
      '' | .) ;;
      ..)
        n=${#parts[@]}
        [ "$n" -gt 0 ] && parts=("${parts[@]:0:$((n - 1))}")
        ;;
      *) parts[${#parts[@]}]=$part ;;
    esac
  done
  set +f
  GUARD_FOLDED="/${parts[*]}"
}

guard_anchor_python_ok() {
  # M-1（LD-128 の (2)）: 錨の python と pyvenv_cfg が、ホーム側の基点の hookrun/<錨の run>/.venv の決まった場所（Windows は
  # Scripts/python.exe、POSIX は bin/python。guard_hookrun_python が毎回 .venv・Scripts・bin がリンクでないことを確かめる）と同じ綴りで
  # （guard_same_path）、pyvenv.cfg のハッシュが錨の記録と一致し（guard_python_ok）、pyvenv.cfg の home（POSIX は bin/python のリンクの先も）
  # が GUARD_SKIPS の下でないときだけ 0
  local hr="$GUARD_BASE/hookrun/$GUARD_A_RUN"
  [ -n "$GUARD_A_RUN" ] || return 1
  guard_plain_dir "$GUARD_BASE/hookrun" && guard_plain_dir "$hr" || return 1
  guard_hookrun_python "$hr" || return 1
  guard_same_path "$GUARD_M_PY" "$GUARD_HOOK_PY" || return 1
  guard_same_path "$GUARD_M_CFG" "$hr/.venv/pyvenv.cfg" || return 1
  guard_python_ok "$GUARD_M_PY" "$GUARD_M_CFG" "$GUARD_M_SHA" || return 1
  guard_venv_home_ok "$hr/.venv"
}

guard_make_hookrun() {
  # $1 run_id。12 の 3.4.5 の R1: フックの python を端末のホーム側の基点の hookrun/<run> に setup_venv.sh で作る（作れたら .ready、作れ
  # なかったら .failed を置く）。作ったフォルダは GUARD_MADE_HR に控える（自分の錨が無いまま終われば EXIT の trap が消す。L-1）。
  # LD-128 の (1)（H-1 の (3)。LD-122 の 2 つ目の写しも canary-seen を書けるように）: mkdir に負けた（同じ実行の B02 にほかの写しの
  # フックが来ている）ときは .ready を待ち（消えた・.failed なら使わない）、この呼び出しで作っていない hookrun/<run> は、hookrun/<run> と
  # .venv・Scripts・bin がリンクでなく、python が決まった場所にある（guard_hookrun_python）ときだけ使う（pyvenv.cfg の home〔POSIX は
  # bin/python のリンクの先も〕は、どちらの場合も起動の直前に guard_venv_home_ok が確かめる）。setup_venv.sh は -p の bash で、標準入出力を
  # 閉じて起動する（元の python は除いた PATH から探す）。使える python があれば 0
  local hr="$GUARD_BASE/hookrun/$1" rc
  if mkdir -- "$hr" 2>/dev/null; then
    GUARD_MADE_HR=$hr
    guard_split_native "$hr"
    "$BASH" -p "$GUARD_SCRIPTS_NATIVE/setup/setup_venv.sh" "$GUARD_NATIVE" </dev/null >/dev/null 2>&1 &
    GUARD_PY_PID=$!
    wait "$GUARD_PY_PID"
    rc=$?
    GUARD_PY_PID=
    if [ "$rc" != 0 ] || ! guard_plain_dir "$hr" || ! guard_hookrun_python "$hr"; then
      : >"$hr/.failed" 2>/dev/null
      return 1
    fi
    : >"$hr/.ready" 2>/dev/null || return 1
  else
    while [ ! -e "$hr/.ready" ]; do
      guard_plain_dir "$hr" && [ ! -e "$hr/.failed" ] || return 1
      sleep 1
    done
    guard_plain_dir "$hr" && guard_hookrun_python "$hr" || return 1
  fi
  cd -- "$hr" 2>/dev/null || return 1
}

guard_client_line() {
  # N9・L-a: claude --version の最初の行（200 文字まで）を GUARD_CLIENT に（読めない・時間内に終わらない・絶対パスで見つからないときは
  # -）。除いた PATH から探した絶対パスで、標準入力を閉じ、GUARD_CLIENT_MAX_S 秒の上限を付けて起動する（版の形は python の段が確かめる）
  local bin out="$GUARD_BASE/hookrun/$1/.client-version" rc line
  GUARD_CLIENT=-
  GUARD_CLIENT_LATE=
  bin=$(command -v claude 2>/dev/null) || return 0
  case $bin in
    /* | [A-Za-z]:/*) ;;
    *) return 0 ;;
  esac
  "$bin" --version </dev/null >"$out" 2>/dev/null &
  GUARD_CLIENT_PID=$!
  trap 'GUARD_CLIENT_LATE=1' USR2
  guard_watch "$GUARD_CLIENT_MAX_S" USR2
  GUARD_CLIENT_WATCH=$GUARD_WATCH
  wait "$GUARD_CLIENT_PID"
  rc=$?
  trap '' USR2
  kill "$GUARD_CLIENT_WATCH" 2>/dev/null
  GUARD_CLIENT_WATCH=
  if [ -n "$GUARD_CLIENT_LATE" ] || [ "$rc" != 0 ]; then
    kill "$GUARD_CLIENT_PID" 2>/dev/null
    GUARD_CLIENT_PID=
    return 0
  fi
  GUARD_CLIENT_PID=
  line=
  # 書いた先がリンクでない通常のファイルのときだけ読む（L-2。hookrun/<run> はこの呼び出しが mkdir で作ったフォルダ）
  [ -f "$out" ] && [ ! -L "$out" ] || return 0
  IFS= read -r line <"$out" 2>/dev/null
  rm -f -- "$out" 2>/dev/null
  line=${line//[[:cntrl:]]/}
  [ -n "$line" ] && GUARD_CLIENT=${line:0:200}
  return 0
}

guard_split_main() {
  # 12 の 3.4.3 の 1〜3（L6）: 仮想マシンのシェルだけの入り口（一段目なし）。tool_name が vm の名前と完全一致・先頭に canary fire の形・
  # session_id が使える・自分の錨が無い、がすべて揃うときだけ動き、ほかは（読めない入力・session_id の欠落を含めて）0。候補
  # （CLAUDE_PROJECT_DIR・入力の cwd の順）の W の基点に nonce の pending があれば、フックの python を作り、guard.py の split の段に
  # 見つけた基点を渡す（錨 → canary.json の順に書くのは python。締め切りは 25 秒で、達したら 0〔窓を開かない側〕）
  local run nonce src cand base project cwdarg
  [ -z "$GUARD_MALFORMED" ] || exit 0
  guard_home || exit 0
  GUARD_BASE="$GUARD_HOME/.claude/.local/plugins/bug-bounty"
  if [[ $GUARD_HEAD =~ $GUARD_RE_SID ]]; then
    GUARD_SID=${BASH_REMATCH[1]}
  elif ! guard_sid_fallback; then
    exit 0
  fi
  case $GUARD_SID in
    .*) exit 0 ;;
  esac
  guard_head_tool
  case " $GUARD_VM_TOOLS " in
    *" $GUARD_TOOL "*) ;;
    *) exit 0 ;;
  esac
  [[ $GUARD_HEAD =~ $GUARD_RE_CANARY_N ]] || exit 0
  run=${BASH_REMATCH[1]}
  nonce=${BASH_REMATCH[2]}
  GUARD_ANCHOR="$GUARD_BASE/control/$GUARD_SID/split.json"
  if [ -e "$GUARD_ANCHOR" ] || [ -L "$GUARD_ANCHOR" ]; then
    exit 0
  fi
  # 候補は文字列で確かめてから使う（ネットワークの綴りを lstat しない）。外部の命令を起動する前に、PATH から相対の項目と候補の下の
  # 項目を除き、cwd をホーム側の基点の hookrun にする（INV-S2）
  guard_cwd_value
  GUARD_CANDS=()
  GUARD_CAND_PROJECT=
  GUARD_CAND_CWD=
  for src in $GUARD_BASE_SOURCES; do
    case $src in
      project_dir) cand=${CLAUDE_PROJECT_DIR:-} ;;
      input_cwd) cand=$GUARD_CWD ;;
      *) cand= ;;
    esac
    cand=${cand//\\//}
    while [[ $cand == */ ]]; do
      cand=${cand%/}
    done
    if guard_candidate_ok "$cand"; then
      GUARD_CANDS[${#GUARD_CANDS[@]}]=$cand
      case $src in
        project_dir) GUARD_CAND_PROJECT=$cand ;;
        input_cwd) GUARD_CAND_CWD=$cand ;;
      esac
    fi
  done
  [ "${#GUARD_CANDS[@]}" -gt 0 ] || exit 0
  # LD-128 の (1)（H-1 の (2)）: ホーム側の基点が、作業ディレクトリ・候補（文字列の確かめの前の値も）の下なら何も起動しない（0）。
  # 起動してよければ、外部の命令（mkdir・sha256sum・setup_venv.sh・claude など）の前に bb.sh と同じ集合を消す（Info の (a)。INV-44）
  guard_launch_ok "${GUARD_CANDS[@]}" || exit 0
  guard_safe_path "${GUARD_CANDS[@]}"
  guard_hookrun_root || exit 0
  guard_text_sha256 "$nonce" || exit 0
  base=
  for cand in "${GUARD_CANDS[@]}"; do
    if guard_pending_at "$cand" "$GUARD_SUM"; then
      base="$cand/.claude/.local/plugins/bug-bounty"
      break
    fi
  done
  [ -n "$base" ] || exit 0
  # L-1: pending の run_id が命令の run と一致するときだけ venv を作る（確かめ直すのは python の段）
  guard_read_file "$base/pending/$GUARD_SUM.json" || exit 0
  [[ $GUARD_CONTENT =~ $GUARD_RE_RUN ]] && [ "${BASH_REMATCH[1]}" = "$run" ] || exit 0
  # 締め切り（25 秒。venv の作成を含む）の見張り。達したら 0（何も書かずに B02 を通す。B03 は窓を開かない）
  GUARD_DEADLINE_EXIT=0
  guard_remaining "$GUARD_SPLIT_DEADLINE_S" || exit 0
  trap guard_on_deadline USR1
  guard_watch "$GUARD_REMAIN" USR1
  GUARD_WATCH_PID=$GUARD_WATCH
  guard_locate || exit 0
  guard_make_hookrun "$run" || exit 0
  guard_client_line "$run"
  # M-1（LD-128 の (2)）: 起動の直前に、pyvenv.cfg の home（POSIX は bin/python のリンクの先も）が W・候補の下でないことを確かめる
  guard_venv_home_ok "$GUARD_BASE/hookrun/$run/.venv" || exit 0
  trap '' USR1
  kill "$GUARD_WATCH_PID" 2>/dev/null
  GUARD_WATCH_PID=
  # M-2（LD-128 の (3)）: 候補の綴り（使えないものは -）も渡す（python の段が W と CLAUDE_PROJECT_DIR の一致と、全部の候補の置き場所を確かめる）
  project=-
  if [ -n "$GUARD_CAND_PROJECT" ]; then
    guard_split_native "$GUARD_CAND_PROJECT"
    project=$GUARD_NATIVE
  fi
  cwdarg=-
  if [ -n "$GUARD_CAND_CWD" ]; then
    guard_split_native "$GUARD_CAND_CWD"
    cwdarg=$GUARD_NATIVE
  fi
  guard_split_native "$base"
  GUARD_PY_EXTRA=(--base "$GUARD_NATIVE" --client "$GUARD_CLIENT" --project "$project" --cwd "$cwdarg")
  # L-4・M-2: guard_safe_path が比べた綴り（候補と、その別名の綴り。bash の段の綴りのまま）を錨の skip_paths に記録させる
  for cand in "${GUARD_SKIPS[@]}"; do
    GUARD_PY_EXTRA[${#GUARD_PY_EXTRA[@]}]=--skip
    GUARD_PY_EXTRA[${#GUARD_PY_EXTRA[@]}]=$cand
  done
  guard_run_python "$GUARD_HOOK_PY" split 0 "$GUARD_SPLIT_DEADLINE_S"
  if [ "$GUARD_RC" = 2 ]; then
    exit 2
  fi
  exit 0
}

guard_main() {
  local rc marker mode=pre
  # L-5・L-1・L-2: どの終わり方でも、残った見張りの子を止め、一時ファイルのフォルダとこの呼び出しで作った hookrun/<run> を片付ける
  trap guard_on_exit EXIT
  # LD-128 の (1): 入り口の作業ディレクトリの綴り（bash の PWD。ファイルシステムに触れない〔L-4〕）
  GUARD_PWD0=$PWD
  # LD-132 の補い 2 の N-2: 最初の外部の命令より前に、PATH から空と相対の項目を除く（作業ディレクトリに置かれた命令を動かさない。分かれた
  # 形と錨のある段は、後で W などの下の項目も除く）
  guard_safe_path
  case ${1:-} in
    '' | B | E | BE) GUARD_FLAGS=${1:-} ;;
    post)
      # LD-86 の (1): hooks.json の PostToolUse（AskUserQuestion）の段
      mode=post
      GUARD_FLAGS=
      ;;
    split | splitB | splitE | splitBE)
      # 12 の 3.4.4: hooks.json の仮想マシンのシェルだけの入り口（一段目なし。BASH_ENV・ENV の有無の印を後ろに付ける）
      mode=split
      GUARD_FLAGS=${1#split}
      ;;
    *) GUARD_FLAGS=X ;;
  esac
  # 1 先頭 4 KB（LC_ALL=C でバイト単位）。read が 0 で終わり 4,096 バイト未満なら NUL で止まった（malformed）。
  #   read が 0 以外で終わったら入力の終わりに達した（入力の全体が先頭に収まった。LD-88 の (2)）
  IFS= read -r -d '' -n "$GUARD_HEAD_MAX" GUARD_HEAD
  rc=$?
  if [ "$rc" -eq 0 ] && [ "${#GUARD_HEAD}" -lt "$GUARD_HEAD_MAX" ]; then
    GUARD_MALFORMED=1
  elif [ "$rc" -ne 0 ]; then
    GUARD_COMPLETE=1
  fi
  if [ "$mode" = split ]; then
    guard_split_main
  fi
  # LD-120 の (1): ホームを確かめられなければ、印を探さずに窓の外として通す（POSIX で HOME が空のときの今の扱いと同じ）
  guard_home || guard_outside "ホーム（HOME・USERPROFILE）を確かめられません"
  GUARD_BASE="$GUARD_HOME/.claude/.local/plugins/bug-bounty"
  # 2 session_id（先頭の { の直後の鍵で、0.2 の形のとき。取れなければ、最上位にちょうど 1 回ある鍵から取る〔LD-98 の (2)〕。
  #   「.」で始まる値はフォルダの走査に掛からないので使わない）。使えないときは、PreToolUse なら止める（LD-100 の (3)）
  if [[ $GUARD_HEAD =~ $GUARD_RE_SID ]]; then
    GUARD_SID=${BASH_REMATCH[1]}
  elif ! guard_sid_fallback; then
    guard_no_session "フックの入力から session_id を取り出せません" "$mode"
  fi
  case $GUARD_SID in
    .*) guard_no_session "session_id の形が窓の鍵に使えません" "$mode" ;;
  esac
  # 3 自分の錨があれば分かれた形（12 の 2.4。ホームの錨・端末の窓の写し・端末の封印だけで判定する）
  GUARD_SEAL="$GUARD_BASE/control/$GUARD_SID/seal.json"
  GUARD_ANCHOR="$GUARD_BASE/control/$GUARD_SID/split.json"
  if [ -e "$GUARD_ANCHOR" ] || [ -L "$GUARD_ANCHOR" ]; then
    guard_anchored "$mode"
  fi
  # 4 自分の印が無ければ、封印があれば封印のモード（LD-87 の (2)）、無ければ /clear の持ち越しの記録を見てから（M-1 の (b)）窓の前。
  #   印があれば窓の中
  marker="$GUARD_BASE/control/$GUARD_SID/window.json"
  GUARD_SEAL="$GUARD_BASE/control/$GUARD_SID/seal.json"
  if [ "$mode" = post ]; then
    guard_post "$marker"
  fi
  if [ ! -e "$marker" ] && [ ! -L "$marker" ]; then
    if guard_seal_present; then
      guard_sealed
    fi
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
