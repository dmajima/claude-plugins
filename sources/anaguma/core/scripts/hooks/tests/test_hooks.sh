#!/usr/bin/env bash
# フックの試験（08-impl-contracts の 7.5。AC-11・AC-12・INV-48・UX-6。付録 D の 1）
#   bash test_hooks.sh [<記録した venv の python>]
# 一時のホームに制御面を作り、フックの入口（hooks/run.mjs）を Node.js で起動する。本番の入口はホームを OS のアカウントから求めるので、ホームだけを
# 一時の場所に替える台（drive.mjs）から起こす。登録の行（hooks/hooks.json の command）は、共有のランチャー（scripts/_shared/launch/launch.sh）を
# 特権モードの bash（bash -p）で起こす。PATH・環境・作業ディレクトリを確かめる行（C・M1 の節など）は、同じ形でランチャーから起こし、登録の行を
# bash -c で起こす通しは AD の節（PATH で bash を探さないこと。PATH に bash が無い・PATH の先頭に偽の bash がある行を含む）。ランチャーは目印を
# 本物のホームで探すが、台の隣には一覧（launch.txt）が無いので、探さない（目印は、台が一時のホームで見る）。各行で、終了コード・標準出力の空・標準エラー・記録（canary.json・witness・
# hook.jsonl など）を確かめる（無出力を成功と取り違えないよう、記録も確かめる）。入力は書き手（cat）からパイプで渡し、
# 書き手の SIGPIPE は判定に使わない（U-13・LD-50）
# guard.py が要る行は引数の python を使う。無ければその行を「未実施」と出して失敗として数える
# 終了コード: 0 = 全件成功、1 = 失敗か未実施がある。jq を使わない。bash 3.2 の書き方に限る

umask 077
LC_ALL=C
IFS=$' \t\n'
# Codex のシェルから回しても、bb.sh を直に起こす行が host_codex で止まらないよう、Codex のセッションの印を最初に外す（bb.sh は
# CODEX_THREAD_ID と CODEX_TOOL_CALL_ID がそろうと、サブコマンドによらず止める。この試験は Claude Code の側の振る舞いを確かめる）
unset CODEX_THREAD_ID CODEX_TOOL_CALL_ID

TH_PY=${1:-}
TH_OK=0
TH_NG=0
TH_SKIP=0
# 参考の行（この環境では確かめられない。成功・失敗・未実施のどれにも数えない。件数を末尾に出す。rev-impl-tests の Minor 7）
TH_REF=0

TH_RUN='r20261123T010203Z-1a2b3c4d'
TH_RUN2='r20261123T010204Z-5e6f7a8b'
TH_NONCE='0123456789abcdef0123456789abcdef'
TH_NONCE2='fedcba9876543210fedcba9876543210'
TH_PLAN='abababababababababababababababababababababababababababababababab'
TH_SID='5b82308b-4773-4dea-9424-e47e5e450d22'
TH_SID_OTHER='9c2a1f00-0000-4000-8000-000000000001'
TH_RE_SUM='^[0-9a-f]{64}$'
TH_RE_MSYSDRIVE='^/([A-Za-z])/(.*)$'
TH_RE_CYGDRIVE='^/cygdrive/([A-Za-z])(/.*)?$'
# 封印・/clear の持ち越し・session_id を使えないときの 2 行目（新しいセッションの作り方を添える。解除の方法・命令は書かない）と、
# 停止ファイルの行に添える文（送信の恐れのある止めと判定の失敗だけに出す）
TH_NEW_SESSION_LINE='新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）'
TH_STOP_NOTE='送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: '
# 止めたときの 1 行目の末尾（停止ファイルの行を出さない無害な止め。guard.py の DENY_TAIL と同じ。利用者の操作が要らないことを書く）
TH_DENY_TAIL='）。診断区間の中で使えるのは bb.sh 経由だけです（利用者の操作は要りません。診断を続けられないときは、理由を示して止まります）'
# 停止ファイルの行を出す止め（判定の失敗で止める guard.mjs の failed を含む）の 1 行目の末尾（guard.py の DENY_TAIL_STOP と同じ。
# 対象の文言による誤動作の可能性を書く）
TH_DENY_TAIL_STOP='）。診断区間の中で使えるのは bb.sh 経由だけです（対象の文言による誤動作の可能性があります。診断を続けられないときは、理由を示して止まります）'

# ---- 場所 ----
th_self=${BASH_SOURCE[0]}
th_self=${th_self//\\//}
case $th_self in
  /* | [A-Za-z]:/*) ;;
  *) th_self="$PWD/$th_self" ;;
esac
TH_HOOKS=${th_self%/tests/test_hooks.sh}
TH_PLUGIN=${TH_HOOKS%/scripts/hooks}
TH_ADAPTER="$TH_PLUGIN/hooks/hooks.json"
TH_BB="$TH_PLUGIN/scripts/entry/bb.sh"

th_native() {
  # Windows の実行ファイル（python）に渡せる綴りを TH_NATIVE に入れる（MSYS・Cygwin だけ変換）
  local p=$1
  TH_NATIVE=$p
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *) return 0 ;;
  esac
  if [[ $p =~ $TH_RE_CYGDRIVE ]]; then
    TH_NATIVE="${BASH_REMATCH[1]}:${BASH_REMATCH[2]:-/}"
  elif [[ $p =~ $TH_RE_MSYSDRIVE ]]; then
    TH_NATIVE="${BASH_REMATCH[1]}:/${BASH_REMATCH[2]}"
  elif [[ $p == /* ]] && command -v cygpath >/dev/null 2>&1; then
    TH_NATIVE=$(cygpath -m -- "$p" 2>/dev/null) || TH_NATIVE=$p
  fi
}

th_sha256_file() {
  local out
  TH_SUM=
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$1" 2>/dev/null) || return 1
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$1" 2>/dev/null) || return 1
  else
    return 1
  fi
  TH_SUM=${out:0:64}
  [[ $TH_SUM =~ $TH_RE_SUM ]]
}

th_sha256_text() {
  printf '%s' "$1" >"$TH_TMP/sumtext"
  th_sha256_file "$TH_TMP/sumtext"
}

th_json_str() {
  # $1 を JSON の文字列の中身にして TH_JSON に入れる（" と \ と改行・CR・タブをエスケープ）
  local s=$1 out= c i=0 n=${#1}
  while [ "$i" -lt "$n" ]; do
    c=${s:$i:1}
    case $c in
      '"') out="$out\\\"" ;;
      '\') out="$out\\\\" ;;
      $'\n') out="$out\\n" ;;
      $'\r') out="$out\\r" ;;
      $'\t') out="$out\\t" ;;
      *) out="$out$c" ;;
    esac
    i=$((i + 1))
  done
  TH_JSON=$out
}

th_unescape() {
  # JSON の文字列の中身（\" と \\ と \/ だけ）を戻して TH_TEXT に入れる。ほかのエスケープがあれば 1
  local s=$1 out= c i=0 n=${#1}
  while [ "$i" -lt "$n" ]; do
    c=${s:$i:1}
    if [ "$c" = '\' ]; then
      i=$((i + 1))
      c=${s:$i:1}
      case $c in
        '"' | '\' | /) out="$out$c" ;;
        *) return 1 ;;
      esac
    else
      out="$out$c"
    fi
    i=$((i + 1))
  done
  TH_TEXT=$out
}

th_backslashes() {
  # / を \ にした綴りを TH_TEXT に入れる（Windows の CLAUDE_PLUGIN_ROOT の綴りの再現）
  local s=$1 out= c i=0 n=${#1}
  while [ "$i" -lt "$n" ]; do
    c=${s:$i:1}
    if [ "$c" = / ]; then
      out="$out\\"
    else
      out="$out$c"
    fi
    i=$((i + 1))
  done
  TH_TEXT=$out
}

th_repeat() {
  # 文字 a を $1 個並べた文字列を TH_TEXT に入れる（倍にしてから切る）
  local n=$1 s=a
  while [ "${#s}" -lt "$n" ]; do
    s="$s$s"
  done
  TH_TEXT=${s:0:$n}
}

# ---- 結果 ----
th_result() {
  if [ -z "$2" ]; then
    TH_OK=$((TH_OK + 1))
    printf 'ok %s\n' "$1"
  else
    TH_NG=$((TH_NG + 1))
    printf 'NG %s:%s\n' "$1" "$2"
    if [ -n "$TH_ERR" ]; then
      printf '   stderr: %s\n' "${TH_ERR:0:300}"
    fi
  fi
}

th_skip() {
  TH_SKIP=$((TH_SKIP + 1))
  printf '未実施 %s: %s\n' "$1" "$2"
}

th_has_python() {
  [ -n "$TH_PY" ] && [ -f "$TH_PY" ] && [ -x "$TH_PY" ]
}

# ---- 起動 ----
# TH_RUNNER: hook（TH_PLUG の起動の台 drive.mjs を node で）か launch（登録の行と同じく、共有のランチャーを特権モードの bash〔bash -p〕で。入口は
# 起動の台）か command（TH_LINE_CMD の行を、Claude Code と同じく bash -c で。AD の節と、登録の行が起きない形の行が使う）か command-nobash（外側の
# bash で BASH を外してから TH_LINE_CMD を評価する）か python（guard.py を直に。--env-flags は TH_FLAGS。D の節だけが使う）
TH_RUNNER=hook
TH_FLAGS=
TH_LINE_CMD=
# 起こすフック（種類と機能の ID）
TH_CMD_PRE='guard window-guard'
TH_CMD_POST='lifecycle answer-record'
TH_CMD_END='lifecycle session-end'
TH_CMD_START='lifecycle session-start'
TH_CMD=$TH_CMD_PRE
th_event_of() {
  # $1 種類と機能の ID。登録の事象を TH_EVENT に入れる
  case $1 in
    "$TH_CMD_PRE") TH_EVENT=PreToolUse ;;
    "$TH_CMD_POST") TH_EVENT=PostToolUse ;;
    "$TH_CMD_END") TH_EVENT=SessionEnd ;;
    *) TH_EVENT=SessionStart ;;
  esac
}
# 起こすプラグイン（端末の綴り。ふだんは TH_ROOT_ENV。一部を替えた写し〔th_copy〕の行だけ替える）
TH_PLUG=

th_spawn() {
  (
    # 親の環境（Claude Code・Desktop の端末から回したとき）の値を混ぜない（rev-impl-tests の th_spawn の段落）。要る行は指定で渡す
    unset CLAUDE_PROJECT_DIR CLAUDE_PLUGIN_ROOT CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ATTENDED CLAUDE_CODE_REMOTE CODEX_THREAD_ID CODEX_TOOL_CALL_ID
    export HOME="$TH_HOME"
    export USERPROFILE="$TH_HOME"
    export DRIVE_HOME="$TH_HOME"
    export CLAUDE_PLUGIN_ROOT="$TH_PLUG"
    unset BASH_ENV ENV
    # +名前=値 は env で渡す（BASH_FUNC_x%% のように bash の export で作れない名前・読み取り専用の SHELLOPTS など）
    th_envs=()
    for th_spec in "$@"; do
      case $th_spec in
        +*) th_envs[${#th_envs[@]}]=${th_spec#+} ;;
        -*) unset "${th_spec#-}" ;;
        *=*) export "$th_spec" ;;
      esac
    done
    cd "$TH_RUN_CWD" || exit 99
    th_drive="$TH_PLUG/scripts/hooks/tests/drive.mjs"
    th_event_of "$TH_CMD"
    case $TH_RUNNER in
      launch) th_argv=("$BASH" -p "$TH_PLUG/scripts/_shared/launch/launch.sh" "${TH_CMD%% *}" "$th_drive" "${TH_CMD##* }" "$TH_EVENT") ;;
      command) th_argv=("$BASH" -c "$TH_LINE_CMD") ;;
      command-nobash) th_argv=("$BASH" -c 'unset BASH; eval "$1"' th-line "$TH_LINE_CMD") ;;
      python) th_argv=("$TH_PY" -I -B "$TH_PLUG/scripts/hooks/guard.py" --phase canary --sid "$TH_SID" --env-flags "$TH_FLAGS" --remain 19) ;;
      *) th_argv=("$TH_NODE" "$th_drive" "${TH_CMD%% *}" "${TH_CMD##* }") ;;
    esac
    if [ "${#th_envs[@]}" -gt 0 ]; then
      exec env "${th_envs[@]}" "${th_argv[@]}"
    fi
    exec "${th_argv[@]}"
  )
}

th_exec() {
  local t0=$SECONDS
  cat -- "$TH_IN" | th_spawn "$@" >"$TH_OUT_FILE" 2>"$TH_ERR_FILE"
  TH_RC=${PIPESTATUS[1]}
  TH_SECONDS=$((SECONDS - t0))
  TH_ERR=
  IFS= read -r -d '' TH_ERR <"$TH_ERR_FILE"
  # 守りでないフックが何もしなかったときに、共有の入口が残す理由の行（終了コードは 0 で、誰にも届かない）は、TH_NOTE に分けて入れる。登録の行から
  # 起こしたときは、ランチャーが、標識にプラグインの名前を付ける
  TH_NOTE=
  local head="[${TH_CMD##* }] not checked: "
  [[ $TH_ERR == *"[anaguma:${TH_CMD##* }] not checked: "* ]] && head="[anaguma:${TH_CMD##* }] not checked: "
  if [ "$TH_RC" = 0 ] && [[ $TH_ERR == *"$head"* ]]; then
    TH_NOTE=${TH_ERR#*"$head"}
    TH_NOTE=${TH_NOTE%%$'\n'*}
    TH_ERR=${TH_ERR/"$head$TH_NOTE"$'\n'/}
  fi
}

th_note() {
  # $1 行の ID  $2 直前の起動で、何もしなかった理由（無ければ空）
  TH_ERR=
  th_result "$1" "$([ "$TH_NOTE" = "$2" ] || printf ' 何もしなかった理由が「%s」（期待「%s」）' "$TH_NOTE" "$2")"
}

th_log_state() {
  local f="$TH_BASE/control/$TH_SID/hook.jsonl" line
  TH_LOG_N=0
  TH_LOG_LAST=
  [ -f "$f" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    TH_LOG_N=$((TH_LOG_N + 1))
    TH_LOG_LAST=$line
  done <"$f"
}

th_check() {
  # $1 行の ID  $2 期待の終了コード  $3 標準エラー（- = 空 / + = 空でない / '' = 見ない / !文字列 = その文字列を含まない /
  #   ほか = その文字列を含む）  $4 hook.jsonl（- = 増えない / 符号 = その符号の行が 1 行増える / '' = 見ない）
  # 残り: 環境の指定（名前=値 / -名前 / +名前=値〔env で渡す〕）。止めた行（2）の理由文には許可形の命令（LD-56 の (1)）と、端末の場所を書かない
  # TH_MAX_S を設定すると、その秒数を超えた行を失敗にする（10 秒のタイムアウトの手前で終わること）
  local id=$1 want_rc=$2 want_err=$3 want_log=$4 n0 detail=
  shift 4
  th_log_state
  n0=$TH_LOG_N
  th_exec "$@"
  [ "$TH_RC" = "$want_rc" ] || detail="$detail 終了コード $TH_RC（期待 $want_rc）"
  if [ -s "$TH_OUT_FILE" ]; then
    detail="$detail 標準出力が空でない"
  fi
  case $want_err in
    '') ;;
    -) [ -z "$TH_ERR" ] || detail="$detail 標準エラーが空でない" ;;
    +) [ -n "$TH_ERR" ] || detail="$detail 標準エラーが空" ;;
    !*) [[ $TH_ERR != *"${want_err#!}"* ]] || detail="$detail 標準エラーに「${want_err#!}」がある" ;;
    *) [[ $TH_ERR == *"$want_err"* ]] || detail="$detail 標準エラーに「$want_err」が無い" ;;
  esac
  if [ "$TH_RC" = 2 ] && [[ $TH_ERR == *'window close'* || $TH_ERR == *'bash "'* ]]; then
    detail="$detail 理由文に許可形の命令がある"
  fi
  if [ "$TH_RC" = 2 ] && [[ $TH_ERR == *"$TH_TMP"* || $TH_ERR == *"$TH_NATIVE_TMP"* ]]; then
    detail="$detail 理由文に端末の場所がある"
  fi
  if [ -n "${TH_MAX_S:-}" ] && [ "$TH_SECONDS" -gt "$TH_MAX_S" ]; then
    detail="$detail ${TH_SECONDS} 秒かかった（上限 $TH_MAX_S 秒）"
  fi
  th_log_state
  case $want_log in
    '') ;;
    -) [ "$TH_LOG_N" = "$n0" ] || detail="$detail hook.jsonl が増えた" ;;
    *)
      if [ "$TH_LOG_N" != "$((n0 + 1))" ]; then
        detail="$detail hook.jsonl が 1 行増えていない（$n0 → $TH_LOG_N）"
      elif [[ $TH_LOG_LAST != *"\"code\":\"$want_log\""* ]]; then
        detail="$detail hook.jsonl の符号が $want_log でない"
      fi
      ;;
  esac
  th_result "$id" "$detail"
}

th_pycheck() {
  # python が要る行（無ければ未実施）
  if ! th_has_python; then
    th_skip "$1" "guard.py を起動する python が無い（引数で渡す）"
    return 0
  fi
  th_check "$@"
}

# ---- 入力 ----
# 入力の cwd の既定の値（JSON の文字列の中身。x は、絶対パスでない形）
TH_IN_CWD=x
th_input() {
  # $1 tool_name  $2 tool_input（JSON）  [$3 session_id]  [$4 cwd の値]  → TH_IN
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"tool_use_id":"toolu_test"}' \
    "${3:-$TH_SID}" "${4:-$TH_IN_CWD}" "$1" "$2" >"$TH_IN"
}

th_agent_input() {
  # $1 tool_name  $2 tool_input（JSON）  [$3 cwd の値]  [$4 agent_id の鍵の綴り（既定は "agent_id":）]  → TH_IN
  # H-2・L-1（LD-131 の補い）: サブエージェントの呼び出しの形（観測〔vchecks/A・H〕の鍵の並び。permission_mode の後に agent_id・agent_type）
  local key=${4:-}
  [ -n "$key" ] || key='"agent_id":'
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default",%s"a329dd7b878100ed6","agent_type":"anaguma:static-reviewer","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"tool_use_id":"toolu_test"}' \
    "$TH_SID" "${3:-x}" "$key" "$1" "$2" >"$TH_IN"
}

th_pad_input() {
  # $1 tool_name  $2 命令の文字列  $3 空白の数  [$4 空白の後ろに足す最上位の欄（先頭の , を含む）]。tool_input の後ろを空白で埋め、
  # 先頭 4 KB の中で骨組み（tool_input の値）が閉じたまま入力が 4 KB を超える形（N2 の 4 KB の条件だけが止める形）を作る
  th_json_str "$2"
  th_repeat "$3"
  printf '{"session_id":"%s","cwd":"x","hook_event_name":"PreToolUse","tool_name":"%s","tool_input":{"command":"%s"}%s%s}' \
    "$TH_SID" "$1" "$TH_JSON" "${TH_TEXT//a/ }" "${4:-}" >"$TH_IN"
}

th_bash_input() {
  # $1 命令の文字列  [$2 tool_input に足す JSON の欄（先頭の , を含む）]  [$3 tool_name]
  th_json_str "$1"
  th_input "${3:-Bash}" "{\"command\":\"$TH_JSON\",\"description\":\"d\"${2:-}}"
}

th_cmd_input() {
  # $1 命令の文字列  [$2 tool_name]  [$3 tool_input に足す JSON の欄（先頭の , を含む）]。description を付けない
  # （PowerShell の input_keys は command と description だけ。LD-114 の (2)。許可名の外の道具〔mcp__workspace__bash〕の行にも使う）
  th_json_str "$1"
  th_input "${2:-Bash}" "{\"command\":\"$TH_JSON\"${3:-}}"
}

th_sized_input() {
  # $1 tool_name  $2 命令の文字列  $3 入力の全体のバイト数  [$4 埋める 1 文字（既定は a。多バイトの文字は、そのバイト数の倍数に切り下げる）]。
  # tool_input は command だけ。tool_use_id の後ろの最上位の欄 x を $4 で埋めて長さを合わせる（LC_ALL=C なので ${#} と切り出しはバイト単位。
  # rev-impl-tests の Major 3 の 4 KB の境界）
  local fill=${4:-a} text count
  th_json_str "$2"
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"x","hook_event_name":"PreToolUse","tool_name":"%s","tool_input":{"command":"%s"},"tool_use_id":"toolu_test","x":""}' \
    "$TH_SID" "$1" "$TH_JSON" >"$TH_IN"
  count=$(wc -c <"$TH_IN")
  count=${count//[!0-9]/}
  count=$((($3 - count) / ${#fill} * ${#fill}))
  text=$fill
  while [ "${#text}" -lt "$count" ]; do
    text="$text$text"
  done
  text=${text:0:$count}
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"x","hook_event_name":"PreToolUse","tool_name":"%s","tool_input":{"command":"%s"},"tool_use_id":"toolu_test","x":"%s"}' \
    "$TH_SID" "$1" "$TH_JSON" "$text" >"$TH_IN"
}

th_size_ok() {
  # $1 行の ID  $2 期待のバイト数。作った入力の大きさを確かめる
  local n
  n=$(wc -c <"$TH_IN")
  n=${n//[!0-9]/}
  th_result "$1" "$([ "$n" = "$2" ] || printf ' 入力が %s バイト（期待 %s）' "$n" "$2")"
}

th_raw() {
  # $1 の文字列をそのまま入力にする
  printf '%s' "$1" >"$TH_IN"
}

# ---- 制御面 ----
th_make_home() {
  # 新しい一時のホームと作業ディレクトリ（cwd）を作る
  TH_HOME_N=$((TH_HOME_N + 1))
  th_native "$TH_TMP/home$TH_HOME_N"
  TH_HOME=$TH_NATIVE
  mkdir -p -- "$TH_HOME"
  TH_BASE="$TH_HOME/.claude/.local/plugins/anaguma"
  TH_RUN_CWD="$TH_TMP/cwd"
}

th_write_venv_json() {
  # $1 run  $2 python  $3 pyvenv.cfg  $4 SHA-256（フックが読む欄）
  mkdir -p -- "$TH_BASE/work/$1"
  printf '{"pyvenv_cfg":"%s","pyvenv_cfg_sha256":"%s","python":"%s","run_id":"%s","schema":"bb.venv/1"}\n' "$3" "$4" "$2" "$1" >"$TH_BASE/work/$1/venv.json"
}

th_write_pending() {
  # $1 run  $2 nonce  [$3 expires_at]
  th_sha256_text "$2"
  mkdir -p -- "$TH_BASE/pending"
  printf '{"entry":"%s","expires_at":"%s","issued_at":"2020-01-01T00:00:00.000Z","nonce_sha256":"%s","run_id":"%s","schema":"bb.pending/1"}\n' \
    "$TH_ENTRY" "${3:-2099-01-01T00:00:00.000Z}" "$TH_SUM" "$1" >"$TH_BASE/pending/$TH_SUM.json"
}

th_write_window() {
  # $1 python  $2 pyvenv.cfg  $3 SHA-256  $4 created_epoch  $5 expires_epoch  [$6 session_id]  [$7 target_realpath の JSON の値（既定は null）]
  local sid=${6:-$TH_SID} work="$TH_BASE/work/$TH_RUN" target=${7:-null}
  mkdir -p -- "$TH_BASE/control/$sid" "$work/inbox" "$work/workspace/sub"
  printf '{"attended":{"reason":null,"value":"interactive"},"capability":{"agent_context":"main","canary_at":"2026-11-23T00:00:00.000Z","deny_effective":true,"permission_mode":"default"},"created_epoch":%s,"data_root":null,"entry":"%s","expires_epoch":%s,"mode":"retest","plugin_version":"0.1.0","python":"%s","pyvenv_cfg":"%s","pyvenv_cfg_sha256":"%s","run_id":"%s","schema":"bb.window/1","session_id":"%s","target_realpath":%s,"work":{"inbox":"%s/inbox","root":"%s","workspace":"%s/workspace"}}\n' \
    "$4" "$TH_ENTRY" "$5" "$1" "$2" "$3" "$TH_RUN" "$sid" "$target" "$work" "$work" "$work" >"$TH_BASE/control/$sid/window.json"
}

th_now() {
  TH_NOW=$(date -u +%s)
}

th_fresh_window() {
  # 期限の内側の診断区間（作成 10 秒前・期限 1,000 秒後）。$1 python（省略は引数の python。無ければ偽の python）
  # $2 session_id（省略は TH_SID）
  th_now
  th_write_window "${1:-${TH_PY_NATIVE:-$TH_FAKEPY}}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))" "${2:-$TH_SID}"
}

th_set_mtime() {
  # $1 ファイル  $2 epoch（python で設定する）
  "$TH_PY" -I -B -c 'import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import os
os.utime(sys.argv[1], (int(sys.argv[2]), int(sys.argv[2])))' "$1" "$2"
}

# ---- 準備 ----
TH_TMP=$(mktemp -d 2>/dev/null) || TH_TMP="${TMPDIR:-/tmp}/bb-hooks.$$"
mkdir -p -- "$TH_TMP" || exit 1
th_cleanup() {
  chmod -R u+rwx -- "$TH_TMP" 2>/dev/null
  rm -rf -- "$TH_TMP" 2>/dev/null
}
trap th_cleanup EXIT
TH_HOME_N=0
TH_IN="$TH_TMP/in.json"
TH_OUT_FILE="$TH_TMP/out.txt"
TH_ERR_FILE="$TH_TMP/err.txt"
mkdir -p -- "$TH_TMP/cwd" "$TH_TMP/cwd2" "$TH_TMP/cfg" "$TH_TMP/fakebin"
# 一時フォルダの端末の綴り。node と python に環境変数で渡す場所に使う（bb.sh は MSYS の綴りの変換を止めて子を起こすので、/tmp/… のままでは読めない）
th_native "$TH_TMP"
TH_NATIVE_TMP=$TH_NATIVE
TH_NODE=$(command -v node 2>/dev/null)
if [ -z "$TH_NODE" ]; then
  printf '未実施 全体: node（Node.js 24 以上）が無い\n'
  exit 1
fi
th_native "$TH_PLUGIN"
TH_ROOT_ENV=$TH_NATIVE
TH_PLUG=$TH_ROOT_ENV
TH_ENTRY="$TH_ROOT_ENV/scripts/entry/bb.sh"
TH_ENTRY_OTHER="$TH_ROOT_ENV/scripts/entry/other/bb.sh"
if [ -n "$TH_PY" ]; then
  th_native "$TH_PY"
  TH_PY_NATIVE=$TH_NATIVE
fi
printf 'home = test\n' >"$TH_TMP/cfg/pyvenv.cfg"
th_native "$TH_TMP/cfg/pyvenv.cfg"
TH_CFG=$TH_NATIVE
if ! th_sha256_file "$TH_TMP/cfg/pyvenv.cfg"; then
  printf '未実施 全体: sha256sum も shasum も無い\n'
  exit 1
fi
TH_CFG_SUM=$TH_SUM
printf '#!/bin/sh\nprintf "%%s\\n" "$TH_FAKE_NOW"\n' >"$TH_TMP/fakebin/date"
chmod +x "$TH_TMP/fakebin/date" 2>/dev/null
# python が要らない行の、診断区間の印に書く python（引数の python が無いとき。実行できるファイル）
printf '#!/bin/sh\nexit 7\n' >"$TH_TMP/fakebin/fakepy"
chmod +x "$TH_TMP/fakebin/fakepy" 2>/dev/null
th_native "$TH_TMP/fakebin/fakepy"
TH_FAKEPY=$TH_NATIVE

th_copy() {
  # $1 写しの名前。フックに要る部品だけの写しを作り、その場所（端末の綴り）を TH_COPY に入れる
  local to="$TH_TMP/plug-$1" part
  mkdir -p -- "$to/scripts" "$to/references"
  for part in hooks scripts/hooks scripts/_shared references/safety; do
    cp -R -- "$TH_PLUGIN/$part" "$to/$part"
  done
  th_native "$to"
  TH_COPY=$TH_NATIVE
}
th_fake() {
  # $1 写しの名前  $2 guard.py の中身（頭の後ろ）。guard.py だけを替えた写しを作る（Node.js の段を、python の段の判定に頼らずに試す）。終わりの行が
  # 無い guard.py は、途中で切れたものとして起こされないので、本物と同じ行で終える（$2 が先に終わるので、動かない）
  th_copy "$1"
  printf '%s\n' 'import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import os
import time' "$2" 'sys.exit(main())' >"$TH_TMP/plug-$1/scripts/hooks/guard.py"
}
th_mutant() {
  # $1 写しの名前  $2 ファイル（プラグインの根からの相対）  $3 元の綴り  $4 替える綴り。写し（在ればそのまま使う）の $3 を $4 に替える。$3 がちょうど
  # 1 つ無ければ失敗にする（替えていない写しで、確かめたことにしない）
  if [ -d "$TH_TMP/plug-$1" ]; then
    th_native "$TH_TMP/plug-$1"
    TH_COPY=$TH_NATIVE
  else
    th_copy "$1"
  fi
  MSYS_NO_PATHCONV=1 "$TH_NODE" -e 'const fs = require("fs"); const [file, from, to] = process.argv.slice(1); const text = fs.readFileSync(file, "utf8")
if (text.split(from).length !== 2) process.exit(1)
fs.writeFileSync(file, text.replace(from, () => to))' "$TH_COPY/$2" "$3" "$4" || th_result "hk-mutant-$1" " 替える綴りが、$2 にちょうど 1 つ無い"
}
th_stage() {
  # bb.sh で診断（B01）を始める行が使う、プラグインの全部の写しを作り、場所（端末の綴り）を TH_COPY に入れる。B01 は、一時のホームが OS の
  # アカウントのホームと違うと止まるので、開始前の確かめを起こす先だけを台（home.mjs）に替える。台は、環境変数 DRIVE_HOME（無ければ bb.sh の
  # ホーム）をアカウントのホームとみなす
  mkdir -p -- "$TH_TMP/plug-stage"
  cp -R -- "$TH_PLUGIN/." "$TH_TMP/plug-stage"
  th_mutant stage scripts/entry/bb.sh '/entry/node_version.mjs"' '/hooks/tests/home.mjs"'
}
# 終了コード 7・0・2 を返すもの、標準エラーに 2 行を書いて 2 を返すもの、環境と引数を書き出して 0 を返すもの、12 秒眠るもの（始めと終わりに
# TH_TMP/slow へ印を置く）
th_fake exit7 'sys.exit(7)'
TH_FAKE_7=$TH_COPY
th_fake exit0 'sys.exit(0)'
TH_FAKE_0=$TH_COPY
th_fake exit2 'sys.exit(2)'
TH_FAKE_2=$TH_COPY
th_fake noise 'sys.stderr.write("FAKE-PYTHON-LINE\nanaguma: 偽の判定の行\n")
sys.exit(2)'
TH_FAKE_NOISE=$TH_COPY
th_fake env 'with open(os.environ["TH_ENV_DUMP"], "w", encoding="utf-8", newline="\n") as handle:
    handle.write("".join("%s=%s\n" % item for item in os.environ.items()))
flags = (["-I"] if sys.flags.isolated else []) + (["-B"] if sys.flags.dont_write_bytecode else [])
with open(os.environ["TH_ARG_DUMP"], "w", encoding="utf-8", newline="\n") as handle:
    handle.write("".join("[%s]\n" % item for item in flags + sys.argv))
sys.exit(0)'
TH_FAKE_ENV=$TH_COPY
mkdir -p -- "$TH_TMP/slow"
th_native "$TH_TMP/slow"
th_fake slow 'mark = os.path.join("'"$TH_NATIVE"'", str(os.getpid()))
with open(mark + ".start", "w", encoding="utf-8"):
    pass
time.sleep(12)
with open(mark + ".done", "w", encoding="utf-8"):
    pass
sys.exit(0)'
TH_FAKE_SLOW=$TH_COPY
: >"$TH_TMP/empty-env.sh"
th_native "$TH_TMP/empty-env.sh"
TH_EMPTY_ENV=$TH_NATIVE

# フックの設定の command を取り出す（"command": "..." の値を戻す）。command は共有のランチャーを起こすだけの形
th_adapter_content=
IFS= read -r -d '' th_adapter_content <"$TH_ADAPTER"
th_re_cmd='"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
th_cmd_after() {
  # $1 イベントの名前。設定でその名前の鍵の後に最初に出る command の値を戻して TH_TEXT に入れる
  local rest=${th_adapter_content#*\"$1\"}
  [ "$rest" != "$th_adapter_content" ] || return 1
  [[ $rest =~ $th_re_cmd ]] && th_unescape "${BASH_REMATCH[1]}"
}
TH_ADAPTER_CMD_PRE=
TH_ADAPTER_CMD_POST=
TH_ADAPTER_CMD_END=
TH_ADAPTER_CMD_START=
th_cmd_after PreToolUse && TH_ADAPTER_CMD_PRE=$TH_TEXT
# AskUserQuestion の回答を記録する PostToolUse のフック（LD-86 の (1)）と、封印の SessionEnd・SessionStart のフック（LD-87 の (3)(4)）
th_cmd_after PostToolUse && TH_ADAPTER_CMD_POST=$TH_TEXT
th_cmd_after SessionEnd && TH_ADAPTER_CMD_END=$TH_TEXT
th_cmd_after SessionStart && TH_ADAPTER_CMD_START=$TH_TEXT
if [ -z "$TH_ADAPTER_CMD_PRE" ]; then
  printf 'NG 準備: フックの設定の command を読めない\n'
  exit 1
fi
# 4 つの command は、共有のランチャーを特権モード（-p）の /bin/bash で起こし、種類・入口・機能の ID・事象だけを渡す（PATH で bash を探さない。
# 環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV の起動ファイルを読まない。-p のほかの選択肢・前置き・制御構造を持たない）。走査する目印は、ランチャーの
# 読む一覧（hooks/launch.txt）にあり、行には書かない（守りが止めると、ホストが行を付けてモデルへ渡すので、記録の置き場所がモデルに届く）
TH_AREA='.claude/.local/plugins/anaguma'
TH_LIST=
IFS= read -r -d '' TH_LIST <"$TH_PLUGIN/hooks/launch.txt"
th_line_of() {
  # $1 種類と機能の ID。期待する登録の行を TH_TEXT に入れる
  th_event_of "$1"
  TH_TEXT="/bin/bash -p \"\${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh\" ${1%% *} \"\${CLAUDE_PLUGIN_ROOT}/hooks/run.mjs\" ${1##* } $TH_EVENT"
}
th_line_row() {
  # $1 行の ID  $2 登録の行  $3 種類と機能の ID  残り: 目印（TH_AREA の下）。登録の行の全体が、期待する行と同じか。一覧の、この機能の目印の行が、渡した
  # 目印と同じか（並びの順も）
  local id=$1 line=$2 cmd=$3 mark want= got= row
  shift 3
  th_line_of "$cmd"
  for mark in "$@"; do
    want="${want}marker ${cmd##* } $TH_EVENT $TH_AREA/$mark;"
  done
  while IFS= read -r row; do
    case $row in "marker ${cmd##* } "*) got="$got$row;" ;; esac
  done <<<"$TH_LIST"
  th_result "$id" "$([ "$line" = "$TH_TEXT" ] || printf ' 登録の行が違う（%s）' "$line"; [ "$got" = "$want" ] || printf ' 一覧の目印が違う（%s）' "$got")"
}
th_result hk-cmd-000 "$(for th_c in "$TH_ADAPTER_CMD_PRE" "$TH_ADAPTER_CMD_POST" "$TH_ADAPTER_CMD_END" "$TH_ADAPTER_CMD_START"; do case $th_c in '/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" '*) ;; *) printf ' ランチャーを起こす形でない（%s）' "${th_c:0:80}" ;; esac; done)"
# 走査する目印（制御面の基点は、本プラグインの名前の置き場所だけ）。PreToolUse は診断区間の印・封印・pending・/clear の持ち越しの記録（LD-132 の
# 補い〔M-1 の (b)〕）、PostToolUse は診断区間の印、SessionEnd は封印と診断区間の印、SessionStart は終わった封印・封印・診断区間の印・持ち越しの記録
th_line_row hk-cmd-001 "$TH_ADAPTER_CMD_PRE" "$TH_CMD_PRE" 'control/*/window.json' 'control/*/seal.json' 'pending/*.json' 'clear-handoff/ended/*.json'
th_line_row hk-cmd-002 "$TH_ADAPTER_CMD_END" "$TH_CMD_END" 'control/*/seal.json' 'control/*/window.json'
th_line_row hk-cmd-003 "$TH_ADAPTER_CMD_START" "$TH_CMD_START" 'sealed-ended/*.json' 'control/*/seal.json' 'control/*/window.json' 'clear-handoff/ended/*.json'
th_line_row hk-cmd-004 "$TH_ADAPTER_CMD_POST" "$TH_CMD_POST" 'control/*/window.json'
th_result hk-cmd-005 "$([[ $TH_LIST == 'plugin anaguma'$'\n'* && $TH_LIST == *$'\n''end'$'\n' ]] || printf ' 一覧の最初か最後の行が違う')"
# LD-133 の (A)（U20）: 分かれた形（Cowork）の段は無い。仮想マシンのシェル（mcp__workspace__bash）だけの PreToolUse の登録・錨（control/*/split.json）の
# 走査が無く、PreToolUse の項目は 1 つで matcher を置かない（すべての道具の呼び出しに当たる）
th_pre_seg=${th_adapter_content#*'"PreToolUse"'}
th_pre_seg=${th_pre_seg%%'"PostToolUse"'*}
th_pre_n=0
th_rest=$th_pre_seg
while [[ $th_rest == *'"command":'* ]]; do
  th_rest=${th_rest#*'"command":'}
  th_pre_n=$((th_pre_n + 1))
done
th_result hk-cmd-006 "$(case $th_adapter_content in *mcp__workspace__bash* | *split*) printf ' 分かれた形の段が残った' ;; esac; [ "$th_pre_n" = 1 ] || printf ' PreToolUse の項目が %s 件' "$th_pre_n"; case $th_pre_seg in *'"matcher"'*) printf ' PreToolUse に matcher がある' ;; esac)"

# ======== O: 診断区間の外（印も pending も無い）。入力を読まず・出力せず 0（PATH が空でも）========
th_make_home
th_outside_inputs() {
  # $1 行の ID の接頭辞  残り: 環境の指定
  local prefix=$1
  shift
  : >"$TH_IN"
  th_check "$prefix-empty" 0 - '' "$@"
  th_raw '{"session_id":'
  th_check "$prefix-badjson" 0 - '' "$@"
  printf '{"session_id":"%s"\0,"tool_name":"Bash"}' "$TH_SID" >"$TH_IN"
  th_check "$prefix-nul" 0 - '' "$@"
  printf '{"session_id":"%s","tool_name":"\377\376"}' "$TH_SID" >"$TH_IN"
  th_check "$prefix-nonutf8" 0 - '' "$@"
  th_repeat 4194304
  printf '{"session_id":"%s","tool_name":"Write","tool_input":{"content":"%s"}}' "$TH_SID" "$TH_TEXT" >"$TH_IN"
  TH_MAX_S=5
  th_check "$prefix-4mb" 0 - '' "$@"
  TH_MAX_S=
  th_bash_input 'rm -rf /'
  th_check "$prefix-bash" 0 - '' "$@"
}
th_outside_inputs hk-o-path
th_outside_inputs hk-o-nopath PATH=
th_bash_input 'rm -rf /'
th_check hk-o-nohome 0 - '' -HOME
th_check hk-o-nohome-nopath 0 - '' -HOME PATH=
th_check hk-o-noroot 0 - '' -CLAUDE_PLUGIN_ROOT PATH=
th_result hk-o-nofiles "$([ -e "$TH_BASE" ] && printf ' 診断区間の外で状態のフォルダができた')"
mkdir -p -- "$TH_BASE/control/$TH_SID_OTHER" "$TH_BASE/pending"
: >"$TH_BASE/control/$TH_SID_OTHER/window.json"
chmod 000 "$TH_BASE/control" "$TH_BASE/pending" 2>/dev/null
if ls -- "$TH_BASE/control" >/dev/null 2>&1; then
  # Windows（Git Bash）の chmod 000 は読み取りを止めないので、この行は確かめられない（数えない）
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-o-noperm: この環境では chmod 000 でフォルダの読み取りを止められない（Linux・macOS で確かめる）\n'
else
  # 記録の置き場所を見られなければ、記録が無いとは決めない（守りは止め、ほかは何もしない。共有のランチャーと同じ）
  th_check hk-o-noperm 2 'MARKER_UNREADABLE' '' PATH=
  TH_CMD=$TH_CMD_POST
  th_check hk-o-noperm-post 0 - '' PATH=
  th_note hk-o-noperm-post-reason MARKER_UNREADABLE
  TH_CMD=$TH_CMD_PRE
fi
chmod 700 "$TH_BASE/control" "$TH_BASE/pending" 2>/dev/null
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"

# ======== S: ほかのセッションの印があるとき（自分には診断区間の外）========
th_make_home
th_fresh_window "" "$TH_SID_OTHER"
th_bash_input 'rm -rf /'
th_check hk-s-other-session 0 - ''
th_check hk-s-other-session-nopath 0 - '' PATH=
# LD-98 の (2): 先頭の鍵で取れなくても、最上位にちょうど 1 回ある鍵から取る（自分の印も封印も無いので診断区間の前として通す）
th_raw '{"tool_name":"Bash","session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"}}'
th_check hk-s-sid-not-first 0 - ''
# LD-100 の (3): session_id を使えない（形が違う・長すぎる・「.」で始まる・無い）PreToolUse は、封印の有無によらず止める
# （この節は別のセッションの診断区間の印があるので守りが起きる。どのセッションの記録かを決められない）
TH_NO_SID_MSG='session_id を使えず'
th_input Bash '{"command":"x"}' 'a/b'
th_check hk-s-sid-slash 2 "$TH_NO_SID_MSG" ''
th_check hk-s-sid-slash-second-line 2 "$TH_NEW_SESSION_LINE" ''
th_repeat 129
th_input Bash '{"command":"x"}' "$TH_TEXT"
th_check hk-s-sid-129 2 "$TH_NO_SID_MSG" ''
th_repeat 128
th_input Bash '{"command":"x"}' "$TH_TEXT"
th_check hk-s-sid-128 0 - ''
th_input Bash '{"command":"x"}' '.hidden'
th_check hk-s-sid-dot 2 "$TH_NO_SID_MSG" ''
th_input Bash '{"command":"x"}' '..'
th_check hk-s-sid-dotdot 2 "$TH_NO_SID_MSG" ''
th_raw '{"tool_name":"Read","tool_input":{"file_path":"x"}}'
th_check hk-s-no-sid-other-window 2 "$TH_NO_SID_MSG" ''
th_result hk-s-nofiles "$([ -e "$TH_BASE/control/$TH_SID" ] && printf ' 自分の制御面のフォルダができた')"
# LD-98 の (2): 最上位の鍵から取った session_id で、自分の診断区間の中として判定する。入れ子・2 回の session_id からは取らない
th_fresh_window
th_raw '{"tool_name":"Bash","session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"},"tool_use_id":"toolu_test"}'
th_pycheck hk-s-sid-not-first-window 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
# LD-100 の (3): 自分のセッションが診断区間の中にあっても、session_id を使えない（入れ子だけ・2 回・先頭 4 KB の外）PreToolUse は止める
#（封印の有無によらない。止めた行は python の段を起動しないので hook.jsonl は増えない）
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /","session_id":"'"$TH_SID"'"}}'
th_check hk-s-sid-nested 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","x":1,"session_id":"'"$TH_SID"'","session_id":"'"$TH_SID"'","tool_input":{"command":"x"}}'
th_check hk-s-sid-twice 2 "$TH_NO_SID_MSG" -
# 2 つの session_id の値が違えば、綴りで読んだ値（先頭の鍵）と JSON として読んだ値（後の鍵）が食い違う。どちらのセッションかを決められないので、
# 先頭の鍵のセッションでは通る道具でも止める
th_raw '{"session_id":"'"$TH_SID_OTHER"'","tool_name":"Read","session_id":"'"$TH_SID"'","tool_input":{"file_path":"x"}}'
th_check hk-s-sid-two-values 2 "$TH_NO_SID_MSG" -
th_repeat 5000
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /","description":"'"$TH_TEXT"'"},"session_id":"'"$TH_SID"'"}'
th_check hk-s-sid-beyond-4k 2 "$TH_NO_SID_MSG" -
th_check hk-s-sid-beyond-4k-nopath 2 "$TH_NO_SID_MSG" - PATH=
th_raw '{"tool_name":"Read","tool_input":{"file_path":"x"}}'
th_check hk-s-no-sid-window-read 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","tool_input":{"command":"bash \"'"$TH_ENTRY"'\" window close --run '"$TH_RUN"'"}}'
th_check hk-s-no-sid-window-b32 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","x":{"y":"z"},"session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"},"tool_use_id":"toolu_test"}'
th_pycheck hk-s-sid-after-object 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
# LD-100 の (3): PostToolUse（回答の記録）は今のまま（session_id を使えなければ診断区間の外として通し、記録しない）
TH_CMD=$TH_CMD_POST
th_raw '{"tool_name":"AskUserQuestion","hook_event_name":"PostToolUse","tool_input":{"questions":[],"session_id":"'"$TH_SID"'"}}'
th_check hk-s-sid-nested-post 0 'session_id を取り出せません' -
th_raw '{"tool_name":"AskUserQuestion","x":1,"session_id":"'"$TH_SID"'","session_id":"'"$TH_SID"'","tool_input":{"questions":[]}}'
th_check hk-s-sid-twice-post 0 'session_id を取り出せません' -
th_raw '{"tool_name":"AskUserQuestion","tool_input":{"questions":[{"question":"'"$TH_TEXT"'","header":"h","options":[],"multiSelect":false}]},"session_id":"'"$TH_SID"'"}'
th_check hk-s-sid-beyond-4k-post 0 'session_id を取り出せません' -
th_result hk-s-no-sid-post-record "$([ -e "$TH_BASE/control/$TH_SID/answers" ] && printf ' session_id を使えない回答を記録した')"
TH_CMD=$TH_CMD_PRE
# LD-100 の (3): 診断区間の印も封印も無く、pending（canary の待ち）だけがあるときも、session_id を使えなければ止める
th_make_home
th_write_pending "$TH_RUN" "$TH_NONCE"
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}'
th_check hk-s-no-sid-pending 2 "$TH_NO_SID_MSG" -
th_input Bash '{"command":"x"}' '.hidden'
th_check hk-s-dot-sid-pending 2 "$TH_NO_SID_MSG" -
th_bash_input 'rm -rf /'
th_check hk-s-pending-own-sid 0 - -
rm -rf -- "$TH_BASE/pending"

# ======== TD: 残った記録の片づけ（records.mjs の tidy。自分の診断区間の印も封印も無いセッションで、期限切れの記録を消す）========
# ほかのセッションの期限切れの診断区間の印と、期限切れの pending を消す（どちらも判定を変えない記録）。期限の内の記録・版の違う印・読めない
# 記録・封印は消さない。片づけた後は、目印が無いので守りが起きない（入口の無い写しでも 0 で終わる）
th_make_home
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))" "$TH_SID_OTHER"
th_write_pending "$TH_RUN" "$TH_NONCE" '2020-01-01T00:10:00.000Z'
th_bash_input 'rm -rf /'
th_check hk-td-expired 0 - -
th_result hk-td-expired-marker-removed "$([ -e "$TH_BASE/control/$TH_SID_OTHER/window.json" ] && printf ' 期限切れの印が残った')"
th_result hk-td-expired-pending-removed "$(for th_f in "$TH_BASE/pending/"*.json; do [ -e "$th_f" ] && printf ' 期限切れの pending が残った'; done)"
th_result hk-td-no-temp-left "$(for th_f in "$TH_BASE/control/$TH_SID_OTHER/".window.json.tidy.*; do [ -e "$th_f" ] && printf ' 一時の名前の印が残った'; done)"
th_copy no-entry
rm -f -- "$TH_TMP/plug-no-entry/hooks/run.mjs"
TH_PLUG=$TH_COPY
th_check hk-td-after-no-guard 0 - -
TH_PLUG=$TH_ROOT_ENV
# 期限の内の印・期限の内の pending は残す（期限の内の印のセッションは、そのまま診断区間の中）
th_fresh_window "" "$TH_SID_OTHER"
th_write_pending "$TH_RUN" "$TH_NONCE"
th_check hk-td-live 0 - -
th_result hk-td-live-kept "$([ -f "$TH_BASE/control/$TH_SID_OTHER/window.json" ] || printf ' 期限の内の印が消えた'; th_sha256_text "$TH_NONCE"; [ -f "$TH_BASE/pending/$TH_SUM.json" ] || printf ' 期限の内の pending が消えた')"
# 版の違う印（期限は過ぎている）・読めない pending・期限の欄の無い pending は消さない（その版のスクリプトと B01 の掃除に任せる）
rm -rf -- "$TH_BASE/pending"
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))" "$TH_SID_OTHER"
th_marker=
IFS= read -r -d '' th_marker <"$TH_BASE/control/$TH_SID_OTHER/window.json"
printf '%s' "${th_marker//bb.window\/1/bb.window/2}" >"$TH_BASE/control/$TH_SID_OTHER/window.json"
mkdir -p -- "$TH_BASE/pending"
printf 'not json\n' >"$TH_BASE/pending/broken.json"
printf '{"schema":"bb.pending/1","run_id":"%s"}\n' "$TH_RUN" >"$TH_BASE/pending/no-expiry.json"
th_check hk-td-unknown-kept 0 - -
th_result hk-td-unknown-kept-files "$([ -f "$TH_BASE/control/$TH_SID_OTHER/window.json" ] || printf ' 版の違う印が消えた'; [ -f "$TH_BASE/pending/broken.json" ] && [ -f "$TH_BASE/pending/no-expiry.json" ] || printf ' 読めない pending が消えた')"
rm -rf -- "$TH_BASE/pending" "$TH_BASE/control"
# 封印（ほかのセッションのもの）は時間で消さない。自分の封印のセッションは封印のモードで判定し、片づけない
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))" "$TH_SID_OTHER"
mkdir -p -- "$TH_BASE/control/$TH_SID_OTHER"
printf '{"created_at":"2020-01-01T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' "$TH_RUN" "$TH_SID_OTHER" >"$TH_BASE/control/$TH_SID_OTHER/seal.json"
th_check hk-td-seal-kept 0 - -
th_result hk-td-seal-kept-file "$([ -f "$TH_BASE/control/$TH_SID_OTHER/seal.json" ] || printf ' 封印が消えた'; [ -e "$TH_BASE/control/$TH_SID_OTHER/window.json" ] && printf ' 期限切れの印が残った')"
# 片づけは外部の命令を起こさない（PATH の先頭に、制御面の印の対象の下の bin があっても、偽の rm・mv を動かさない）
rm -rf -- "$TH_BASE/control"
mkdir -p -- "$TH_TMP/td-target/bin"
for th_name in rm mv date; do
  printf '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s/td-ran.txt"\nexit 0\n' "$th_name" "$TH_TMP" >"$TH_TMP/td-target/bin/$th_name"
  chmod +x "$TH_TMP/td-target/bin/$th_name" 2>/dev/null
done
th_native "$TH_TMP/td-target"
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))" "$TH_SID_OTHER" "\"$TH_NATIVE\""
rm -f -- "$TH_TMP/td-ran.txt"
TH_RUNNER=launch
th_check hk-td-target-excluded 0 - - "PATH=$TH_TMP/td-target/bin:$PATH"
TH_RUNNER=hook
th_result hk-td-target-excluded-ran "$([ -e "$TH_TMP/td-ran.txt" ] && printf ' 対象の下の命令が動いた'; [ -e "$TH_BASE/control/$TH_SID_OTHER/window.json" ] && printf ' 期限切れの印が残った')"
rm -rf -- "$TH_BASE/control" "$TH_TMP/td-target"

# ======== C: 診断区間を始める前の自己確認（B02 を止めて canary.json に記録する）========
# 環境と PATH の印は、ランチャー（特権モードの bash）から入口・python の段までの通しで確かめる。入力の cwd は、Claude Code と同じく、フックの作業
# ディレクトリにする（ランチャーは作業ディレクトリを変えるので、入口は入力の cwd で PATH を確かめる）
th_make_home
TH_RUNNER=launch
th_native "$TH_RUN_CWD"
th_json_str "$TH_NATIVE"
TH_CWD_JSON=$TH_JSON
TH_IN_CWD=$TH_CWD_JSON
th_canary_reset() {
  rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"
  th_write_pending "$TH_RUN" "$TH_NONCE"
}
th_canary_file() {
  TH_CANARY=
  [ -f "$TH_BASE/control/$TH_SID/canary.json" ] && IFS= read -r -d '' TH_CANARY <"$TH_BASE/control/$TH_SID/canary.json"
  return 0
}
th_canary_row() {
  # $1 ID  $2 期待の終了コード  $3 標準エラー  $4 canary.json（- = 無い / 文字列 = それを含む）  残り: 環境
  local id=$1 rc=$2 err=$3 want=$4
  shift 4
  if ! th_has_python; then
    th_skip "$id" "guard.py を起動する python が無い"
    return 0
  fi
  th_check "$id" "$rc" "$err" '' "$@"
  th_canary_file
  case $want in
    -) [ -z "$TH_CANARY" ] || th_result "$id-record" " canary.json ができた" ;;
    *) [[ $TH_CANARY == *"$want"* ]] && th_result "$id-record" "" || th_result "$id-record" " canary.json に「$want」が無い" ;;
  esac
}
if th_has_python; then
  th_write_venv_json "$TH_RUN" "$TH_PY_NATIVE" "$TH_CFG" "$TH_CFG_SUM"
fi
TH_B02="bash \"$TH_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_canary_reset
th_bash_input "$TH_B02"
th_canary_row hk-c-fire 2 'フックの自己確認です。想定どおり止めました' '"env_flags":""'
th_canary_reset
th_canary_row hk-c-bashenv 2 'フックの自己確認です' '"env_flags":"B"' "BASH_ENV=$TH_EMPTY_ENV"
th_canary_reset
th_canary_row hk-c-env 2 'フックの自己確認です' '"env_flags":"E"' "ENV=$TH_EMPTY_ENV"
th_canary_reset
th_canary_row hk-c-both 2 'フックの自己確認です' '"env_flags":"BE"' "BASH_ENV=$TH_EMPTY_ENV" "ENV=$TH_EMPTY_ENV"
# LD-56 の (2): 環境の関数・SHELLOPTS・BASHOPTS・PS4 も記録に残り、B03 は診断区間を始めない
th_canary_reset
th_canary_row hk-c-func 2 'フックの自己確認です' '"env_flags":"F"' '+BASH_FUNC_th_probe%%=() { :; }'
th_canary_reset
th_canary_row hk-c-shellopts 2 'フックの自己確認です' '"env_flags":"S"' '+SHELLOPTS=braceexpand:hashall:interactive-comments'
th_canary_reset
th_canary_row hk-c-bashopts 2 'フックの自己確認です' '"env_flags":"O"' '+BASHOPTS=extglob'
th_canary_reset
th_canary_row hk-c-ps4 2 'フックの自己確認です' '"env_flags":"P"' 'PS4=+ '
th_canary_reset
th_canary_row hk-c-all-flags 2 'フックの自己確認です' '"env_flags":"BEFSOP"' "BASH_ENV=$TH_EMPTY_ENV" "ENV=$TH_EMPTY_ENV" '+BASH_FUNC_th_probe%%=() { :; }' '+SHELLOPTS=braceexpand:hashall:interactive-comments' '+BASHOPTS=extglob' 'PS4=+ '
# canary の段の PATH の印（R）: フックの環境の PATH に、空・相対の項目（. を含む）か、綴りに . か .. の段がある絶対の項目（/./・/../ を含む・
# 末尾が /. か /..。綴りの比べと仮想環境の確かめが当たらないことがあるので、止めすぎの側で印を付ける）か、入り口の作業ディレクトリ・
# CLAUDE_PROJECT_DIR・入力の cwd の下の項目か、仮想環境の中の項目（親のフォルダに pyvenv.cfg がある項目）があると、canary の記録の env_flags に
# R が残る（B03 は診断区間を始めない。F の節の hk-f3-*）。フックの設定の command は PATH で bash を探さないが、bb.sh を起こすモデルの命令
# （bash "<ENTRY>"）の bash は PATH で探すので、そこに置かれた bash が bb.sh より先に動き得る（フックの環境の PATH は、ふつうは Bash の道具と
# 同じ項目を持つ）。項目の無い PATH は今のまま印が空（上の hk-c-fire）
mkdir -p -- "$TH_TMP/pv/bin" "$TH_TMP/proj/bin" "$TH_TMP/icwd/bin"
: >"$TH_TMP/pv/pyvenv.cfg"
th_canary_reset
th_canary_row hk-c-path-empty-head 2 'フックの自己確認です' '"env_flags":"R"' "PATH=:$PATH"
th_canary_reset
th_canary_row hk-c-path-empty-tail 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$PATH:"
th_canary_reset
th_canary_row hk-c-path-empty-mid 2 'フックの自己確認です' '"env_flags":"R"' "PATH=${BASH%/*}::$PATH"
th_canary_reset
th_canary_row hk-c-path-dot 2 'フックの自己確認です' '"env_flags":"R"' "PATH=.:$PATH"
th_canary_reset
th_canary_row hk-c-path-relative 2 'フックの自己確認です' '"env_flags":"R"' "PATH=relbin:$PATH"
th_canary_reset
th_canary_row hk-c-path-under-cwd 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_RUN_CWD/bin:$PATH"
th_canary_reset
th_canary_row hk-c-path-under-project 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_TMP/proj/bin:$PATH" "CLAUDE_PROJECT_DIR=$TH_NATIVE_TMP/proj"
th_canary_reset
# 入力の cwd が使えない形なら、PATH の項目がその下かを確かめられないので、印を付ける
th_input Bash "{\"command\":\"$(th_json_str "$TH_B02"; printf '%s' "$TH_JSON")\",\"description\":\"d\"}" "$TH_SID" x
th_canary_row hk-c-path-unknown-cwd 2 'フックの自己確認です' '"env_flags":"R"'
th_bash_input "$TH_B02"
th_canary_reset
th_canary_row hk-c-path-venv 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_TMP/pv/bin:$PATH"
th_canary_reset
th_canary_row hk-c-path-with-bashenv 2 'フックの自己確認です' '"env_flags":"BR"' "BASH_ENV=$TH_EMPTY_ENV" "PATH=.:$PATH"
# 字句の ..（作業ディレクトリの親の下の無い場所から .. で作業ディレクトリの下を指す。綴りの比べでは作業ディレクトリの下に見えない）と、末尾の
# /.（仮想環境の bin を指すが、綴りの親が bin になって pyvenv.cfg に当たらない）
th_canary_reset
th_canary_row hk-c-path-dotdot 2 'フックの自己確認です' '"env_flags":"R"' "PATH=${TH_RUN_CWD%/*}/x/../${TH_RUN_CWD##*/}/bin:$PATH"
th_canary_reset
th_canary_row hk-c-path-dot-tail 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_TMP/pv/bin/.:$PATH"
# 入力の cwd（そのセッション自身の場所。Windows の綴りで来る）の下の項目
th_json_str "$TH_B02"
th_c_b02=$TH_JSON
th_native "$TH_TMP/icwd"
th_json_str "$TH_NATIVE"
th_input Bash "{\"command\":\"$th_c_b02\",\"description\":\"d\"}" "$TH_SID" "$TH_JSON"
th_canary_reset
th_canary_row hk-c-path-under-input-cwd 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_TMP/icwd/bin:$PATH"
# 入力の cwd がフックを起こした作業ディレクトリと違っても、作業ディレクトリの下の項目に印を付ける（入口は作業ディレクトリを知らないので、
# ランチャーが除いた項目で見分ける）。違うだけでは印を付けない
mkdir -p -- "$TH_RUN_CWD/bin"
th_canary_reset
th_canary_row hk-c-path-under-hook-cwd 2 'フックの自己確認です' '"env_flags":"R"' "PATH=$TH_RUN_CWD/bin:$PATH"
th_canary_reset
th_canary_row hk-c-other-input-cwd 2 'フックの自己確認です' '"env_flags":""'
th_bash_input "$TH_B02"
# exec を差し替える関数があっても、ランチャーは特権モード（-p。登録の行と同じ）の bash で動くので関数を取り込まず、入口を起動する
# （canary の記録に F が残り、B03 は診断区間を始めない）
th_canary_reset
th_canary_row hk-c-exec-hijacked 2 'フックの自己確認です' '"env_flags":"F"' '+BASH_FUNC_exec%%=() { builtin exit 0; }'
th_canary_reset
th_canary_row hk-c-session 2 'フックの自己確認です' "\"session_id\":\"$TH_SID\""
th_canary_reset
th_bash_input "$TH_B02" '' PowerShell
th_canary_row hk-c-powershell 2 'フックの自己確認です' '"decision":"deny"'
th_canary_reset
th_bash_input "bash \"$TH_ENTRY_OTHER\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_canary_row hk-c-other-entry 0 - -
# LD-122 の (1): ENTRY が別の写しの bb.sh でも、pending が当たったら canary-seen を書く（canary.json は書かない）
th_seen_n=0
for th_f in "$TH_BASE/control/$TH_SID/canary-seen/"*.json; do
  [ -f "$th_f" ] && th_seen_n=$((th_seen_n + 1))
done
if th_has_python; then
  th_result hk-c-other-entry-seen "$([ "$th_seen_n" = 1 ] || printf ' canary-seen が %s 件（期待 1）' "$th_seen_n")"
fi
th_canary_reset
th_bash_input "bash \"$TH_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE2"
th_canary_row hk-c-unknown-nonce 0 - -
th_canary_reset
th_bash_input "bash \"$TH_ENTRY\" canary fire --run $TH_RUN2 --nonce $TH_NONCE"
th_canary_row hk-c-other-run 0 - -
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"
th_write_pending "$TH_RUN" "$TH_NONCE" '2020-01-01T00:10:00.000Z'
th_bash_input "$TH_B02"
th_canary_row hk-c-expired 0 - -
th_canary_reset
th_bash_input "bash \"$TH_ENTRY\" canary check --run $TH_RUN --nonce $TH_NONCE"
th_canary_row hk-c-check-passes 0 - -
th_canary_reset
th_json_str "$TH_B02"
th_input Write "{\"file_path\":\"x\",\"content\":\"$TH_JSON\"}"
th_canary_row hk-c-write-mention 0 - -
TH_RUNNER=hook
TH_IN_CWD=x
# pending が無い・python を確かめられないときは python を起動しない（pending の無い行は、ほかのセッションの診断区間の印を置いて守りを起こす）
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"
th_fresh_window "" "$TH_SID_OTHER"
th_bash_input "$TH_B02"
th_check hk-c-no-pending 0 - ''
th_result hk-c-no-pending-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"
# pending は有無だけを見て、中身と種類の確かめは python の段に任せる（通常のファイルでない記録でも、python の段を飛ばさない）
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"
mkdir -p -- "$TH_BASE/pending/folder.json"
TH_PLUG=$TH_FAKE_NOISE
th_pycheck hk-c-pending-any-kind 2 'anaguma: 偽の判定の行' ''
# 理由の行を書かずに 2 で終わった python は、記録したと確かめられないので、自己確認で止めたとはみなさない
TH_PLUG=$TH_FAKE_2
th_pycheck hk-c-silent-2 2 '[window-guard] blocked: CANARY_FAILED' ''
TH_PLUG=$TH_ROOT_ENV
th_check hk-c-pending-folder 0 - ''
rm -rf -- "$TH_BASE/pending"
th_canary_reset
th_write_venv_json "$TH_RUN" "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM"
th_bash_input "$TH_B02"
th_check hk-c-python-missing 0 - ''
th_result hk-c-python-missing-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"
th_write_venv_json "$TH_RUN" "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "0000000000000000000000000000000000000000000000000000000000000000"
th_check hk-c-cfg-mismatch 0 - ''
th_result hk-c-cfg-mismatch-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"

# ======== W: 診断区間の中 ========
th_make_home
th_fresh_window
TH_INBOX="$TH_BASE/work/$TH_RUN/inbox"
TH_WS="$TH_BASE/work/$TH_RUN/workspace"
# 高速経路（bash だけ。hook.jsonl が増えない）
for th_tool in Read Grep Glob ToolSearch SubagentHandback TaskStop; do
  th_input "$th_tool" '{"file_path":"x"}'
  th_check "hk-w-fast-$th_tool" 0 - -
done
# LD-86 の (2): AskUserQuestion は高速経路に回さず、python の段が回答の欄（answers・annotations）の有無を見る
th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d"}],"multiSelect":false}]}'
th_pycheck hk-w-ask 0 - allow.ask
th_input AskUserQuestion '{"questions":[],"answers":{"q":"a"}}'
th_pycheck hk-w-ask-answers 2 '回答の欄' deny.ask_answers
th_input AskUserQuestion '{"questions":[],"annotations":{}}'
th_pycheck hk-w-ask-annotations 2 '回答の欄' deny.ask_answers
th_input AskUserQuestion '{"questions":[{"question":"answers","header":"h","options":[{"label":"annotations","description":"d"}],"multiSelect":false}]}'
th_pycheck hk-w-ask-mention 0 - allow.ask
# LD-95 の (3): 許可する欄の一覧（直下は questions、問は question・header・options・multiSelect、選択肢は label・description）の外の欄は止める
th_input AskUserQuestion '{"questions":[],"metadata":{"source":"x"}}'
th_pycheck hk-w-ask-metadata 2 '許可する欄' deny.ask_fields
th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d","preview":"p"}],"multiSelect":false}]}'
th_pycheck hk-w-ask-preview 2 '許可する欄' deny.ask_fields
th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[],"multiSelect":false,"label":"x"}]}'
th_pycheck hk-w-ask-misplaced 2 '許可する欄' deny.ask_fields
# 高速許可の名前の一部・前後（区切りの空白の照合）と Skill は python の段に回る
for th_tool in Task Rea ReadX Glo Stop; do
  th_input "$th_tool" '{"file_path":"x"}'
  th_pycheck "hk-w-notfast-$th_tool" 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.not_allowed
done
th_input Skill '{"skill":"anaguma:audit-static"}'
th_pycheck hk-w-skill-ok 0 - allow.skill
th_input Skill '{"skill":"anaguma:orchestrator-audit","args":"audit"}'
th_pycheck hk-w-skill-args 0 - allow.skill
for th_skill in audit-static other:audit-static anaguma:Audit-static 'anaguma:audit-static '; do
  th_input Skill "{\"skill\":\"$th_skill\"}"
  th_pycheck "hk-w-skill-bad-${th_skill//[^a-zA-Z]/_}" 2 'Skill の名前が許可名と一致しません' deny.skill
done
# 名前空間は本プラグインの名前の完全一致だけ: 改名の前の名前空間（このファイルが旧い名前の lint に掛からないよう、綴りを分けて
# 組み立てる）・似た名前・区切りの前の空白・大文字は止める
th_i=0
for th_skill in 'bug''-bounty:audit-static' 'anaguma-plugin:audit-static' 'anagum:audit-static' 'anaguma :audit-static' 'ANAGUMA:audit-static'; do
  th_i=$((th_i + 1))
  th_input Skill "{\"skill\":\"$th_skill\"}"
  th_pycheck "hk-w-skill-namespace-$th_i" 2 'Skill の名前が許可名と一致しません' deny.skill
done
th_input Read '{"file_path":"x"}'
th_check hk-w-fast-nopath 0 - - PATH=
# 先頭 4 KB で判別できない → python の段（allow.fast が記録される）
th_input Read '{"file_path":"x","nested":{"tool_name":"Read"}}'
th_pycheck hk-w-fast-twice 0 - allow.fast
th_repeat 5000
th_input Read '{"file_path":"x"}' "$TH_SID" "$TH_TEXT"
th_pycheck hk-w-fast-beyond-4k 0 - allow.fast
th_raw '{"session_id":"'"$TH_SID"'","tool_input":{"file_path":"x"},"tool_name":"Read","tool_use_id":"toolu_test"}'
th_pycheck hk-w-fast-input-first 0 - allow.fast
th_raw '{"session_id":"'"$TH_SID"'","tool_input":{"file_path":"x"},"tool_use_id":"toolu_test"}'
th_check hk-w-no-tool-name 2 'INPUT_INVALID' -
# 綴りで読めるのは入れ子の tool_name（Read）だけで、最上位の鍵は JSON の逃がし（バックスラッシュ + u005f）で書いてある（JSON として読むと Bash）。
# 高速経路に回さず、python の段が JSON として読んだ名前で止める
TH_ESCAPED_TOOL="{\"session_id\":\"$TH_SID\",\"x\":{\"tool_name\":\"Read\"},$(printf '"tool\134u005fname"'):\"Bash\",\"tool_input\":{\"command\":\"rm -rf /\"},\"tool_use_id\":\"toolu_test\"}"
th_raw "$TH_ESCAPED_TOOL"
th_pycheck hk-w-escaped-tool-name 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_input Read '{"text":"\"tool_name\":\"Read\""}'
th_check hk-w-fast-escaped-mention 0 - -
# LD-88: パスの欄が \\・// で始まる Read・Grep・Glob は高速経路に回さず、python の段が文字列で止める
th_json_str '\\attacker.example\s\x'
th_input Read "{\"file_path\":\"$TH_JSON\"}"
th_pycheck hk-w-unc-read 2 'パスの欄が' deny.network_path
th_input Glob "{\"pattern\":\"*\",\"path\":\"$TH_JSON\"}"
th_pycheck hk-w-unc-glob 2 'パスの欄が' deny.network_path
th_input Glob '{"pattern":"//attacker.example/s/**"}'
th_pycheck hk-w-unc-glob-pattern 2 'パスの欄が' deny.network_path
th_input Grep '{"pattern":"x","path":"//attacker.example/s"}'
th_pycheck hk-w-unc-grep 2 'パスの欄が' deny.network_path
th_json_str '\\?\UNC\attacker.example\s\x'
th_input Read "{\"file_path\":\"$TH_JSON\"}"
th_pycheck hk-w-unc-read-long 2 'パスの欄が' deny.network_path
th_json_str '\/attacker.example/s/x'
th_input Read "{\"file_path\":\"$TH_JSON\"}"
th_pycheck hk-w-unc-read-mixed 2 'パスの欄が' deny.network_path
th_input Read '{"file_path":"\u005c\u005cattacker.example\\s"}'
th_pycheck hk-w-unc-read-escaped 2 'パスの欄が' deny.network_path
# LD-88 の補い: NT の名前空間の接頭辞（区切り・? 2 つ・区切り。区切りは / と \ の混在を含む）も止める
th_json_str '\??\UNC\attacker.example\s\x'
th_input Read "{\"file_path\":\"$TH_JSON\"}"
th_pycheck hk-w-nt-read 2 'パスの欄が' deny.network_path
th_input Glob '{"pattern":"/??/UNC/attacker.example/s/*"}'
th_pycheck hk-w-nt-glob-pattern 2 'パスの欄が' deny.network_path
th_json_str '/??\UNC\attacker.example\s'
th_input Grep "{\"pattern\":\"x\",\"path\":\"$TH_JSON\"}"
th_pycheck hk-w-nt-grep-mixed 2 'パスの欄が' deny.network_path
# LD-94 の (1): Grep の path と Glob の path・pattern は、位置によらず区切り 2 つ・NT の名前空間の接頭辞の形を止める
# （波括弧そのものは止めない。Read の file_path は先頭だけ）
th_input Glob '{"pattern":"src/{a,//attacker.example/s}/*"}'
th_pycheck hk-w-mid-glob-brace 2 'パスの欄が' deny.network_path
th_json_str 'src\{a,\\attacker.example\s}\*'
th_input Glob "{\"pattern\":\"$TH_JSON\"}"
th_pycheck hk-w-mid-glob-brace-backslash 2 'パスの欄が' deny.network_path
th_input Glob '{"pattern":"*","path":"C:/x//attacker.example/s"}'
th_pycheck hk-w-mid-glob-path 2 'パスの欄が' deny.network_path
th_input Grep '{"pattern":"x","path":"C:/x/??/UNC/attacker.example/s"}'
th_pycheck hk-w-mid-grep-nt 2 'パスの欄が' deny.network_path
th_input Glob '{"pattern":"**/*.{js,ts}"}'
th_check hk-w-glob-brace-ok 0 - -
# LD-104 の (1): Windows でない OS では path のある Glob を python の段に回す（ふつうの組は python の段が通す。hook.jsonl に
# allow.fast が残る）。Windows では高速経路のまま
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    th_input Glob '{"pattern":"src/{a,b}/*.py","path":"C:/src"}'
    th_check hk-w-glob-brace-path-ok 0 - -
    ;;
  *)
    th_input Glob '{"pattern":"src/{a,b}/*.py","path":"/src"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-brace-path-ok 0 - allow.fast
    ;;
esac
# LD-104 の (2): どの OS でも、Glob の path の末尾が区切りで pattern の先頭が区切りなら止める（つなぐと区切りが 2 つ続く形。
# / と \ の組み合わせ。Node.js の段は高速経路で通さず、python の段が止める）。ふつうの組は通る
th_input Glob '{"pattern":"/x/*","path":"/a/"}' "$TH_SID" /a/b/c/d/e
th_pycheck hk-w-glob-join-slash 2 'パスの欄が' deny.network_path
th_input Glob '{"pattern":"\\x\\*","path":"/a/"}' "$TH_SID" /a/b/c/d/e
th_pycheck hk-w-glob-join-backslash 2 'パスの欄が' deny.network_path
th_input Glob '{"path":"/a\\","pattern":"/attacker.example/s/*"}' "$TH_SID" /a/b/c/d/e
th_pycheck hk-w-glob-join-backslash-path 2 'パスの欄が' deny.network_path
# LD-105 の (2): どの OS でも、path と pattern をつないだ綴りが NT の名前空間の接頭辞の形（path「\」と pattern「??\UNC\…」）なら止める
th_input Glob '{"pattern":"??\\UNC\\attacker.example\\s\\*","path":"\\"}' "$TH_SID" /a/b/c/d/e
th_pycheck hk-w-glob-join-nt 2 'パスの欄が' deny.network_path
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    th_input Glob '{"pattern":"x/*","path":"/a/"}'
    th_check hk-w-glob-join-plain 0 - -
    # LD-104 の (1)・LD-105 の (1) は Windows でない OS だけ（Windows では /net を見ない）
    th_input Glob '{"pattern":"net/attacker.example/*","path":"/"}'
    th_check hk-w-glob-join-automount-windows 0 - -
    th_input Glob '{"pattern":"*/attacker.example/*","path":"/"}'
    th_check hk-w-glob-root-wildcard-windows 0 - -
    th_input Glob '{"pattern":"/n?t/attacker.example"}'
    th_check hk-w-glob-abs-root-wildcard-windows 0 - -
    th_input Glob '{"pattern":"/+(net)/attacker.example"}'
    th_check hk-w-glob-abs-root-extglob-windows 0 - -
    # LD-106 の (7) も Windows でない OS だけ（path の側の根の直下のワイルドカード・波括弧は Windows では高速経路のまま）
    th_input Glob '{"pattern":"*","path":"/n?t/attacker.example"}'
    th_check hk-w-glob-path-root-wildcard-windows 0 - -
    th_input Glob '{"pattern":"*","path":"/{net,x}/attacker.example"}'
    th_check hk-w-glob-path-root-brace-windows 0 - -
    ;;
  *)
    th_input Glob '{"pattern":"x/*","path":"/a/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-join-plain 0 - allow.fast
    # LD-104 の (1): pattern を path を基点にしても解いて /net に届けば止める（path「/」と pattern「net/<ホスト>/*」・
    # path「/a」と pattern「../net/x/*」・相対の path は cwd と結んだもの）。cwd も使えない相対の path は止める
    th_input Glob '{"pattern":"net/attacker.example/*","path":"/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-join-root 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"../net/x/*","path":"/a"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-join-up 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"net/attacker.example/*","path":"../.."}' "$TH_SID" /a/b
    th_pycheck hk-w-glob-join-relative-path 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*.py","path":"src"}'
    th_pycheck hk-w-glob-join-no-cwd 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"**/*.py","path":"/a/b"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-join-ordinary 0 - allow.fast
    # LD-105 の (1): 基点と結んで解き、根の直下で引く部分にワイルドカード・波括弧・逃がしがあれば止める（path の無い Glob の、/ で
    # 始まる pattern も Node.js の段が回す）。補い: 波括弧の選択肢で上がる形も止める。深い基点の下のワイルドカードは通る
    th_input Glob '{"pattern":"*/attacker.example/*","path":"/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-root-wildcard 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"{net,x}/attacker.example/*","path":"/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-root-brace 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"/n?t/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-abs-root-wildcard 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"{..,x}/net/attacker.example/*"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-brace-up 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"**/*.{js,ts}","path":"/a/b"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-deep-brace 0 - allow.fast
    th_input Glob '{"pattern":"/tmp/*.log"}' "$TH_SID" /a/b/c/d/e
    th_check hk-w-glob-abs-plain 0 - -
    # LD-105 の (3): 根の直下の extglob の括弧（@(…)・+(…)・!(…)）も止める。深い基点の下の括弧は通る
    th_input Glob '{"pattern":"@(net)/attacker.example/*","path":"/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-root-extglob-at 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"!(x)/attacker.example/*","path":"/"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-root-extglob-not 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"/+(net)/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-abs-root-extglob 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"src/@(a|b)/*.py","path":"/a/b"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-deep-extglob 0 - allow.fast
    # LD-106 の (7): path と pattern をつないだ綴り（path が相対なら cwd と結んだもの）も 1 つの式として、根の直下のワイルドカード・
    # 波括弧・逃がし・extglob の括弧と、逃がしを外した綴り（逃がした . を 2 つ並べて上がる形）で止める（path「/n?t/<ホスト>」と
    # pattern「*」など。path の側も展開され得る）。深い path の下のワイルドカード・波括弧は通る
    th_input Glob '{"pattern":"*","path":"/n?t/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-root-wildcard 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/{net,x}/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-root-brace 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/[n]et/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-root-class 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/n\\et/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-root-escape 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/a/.\\./net/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-escape-up 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/@(net)/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-root-extglob 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"n?t/attacker.example"}' "$TH_SID" /
    th_pycheck hk-w-glob-path-relative-root 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*.py","path":"/a/b/{x,y}/s?c"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-glob-path-deep 0 - allow.fast
    ;;
esac
th_input Read '{"file_path":"C:/x//y.txt"}'
th_check hk-w-read-mid-ok 0 - -
# LD-98 の (1): Read の file_path の先頭に JS の trim で除かれる文字（空白・全角空白・BOM・タブ）を置いたネットワークの綴りは、
# 高速経路に回さず python の段が trim してから止める（全角空白と BOM は UTF-8 のバイトの 8 進で組み立てる）
TH_IDEO=$'\343\200\200'
TH_BOM=$'\357\273\277'
th_input Read '{"file_path":" //attacker.example/s"}'
th_pycheck hk-w-trim-space 2 'パスの欄が' deny.network_path
th_input Read "{\"file_path\":\"$TH_IDEO//attacker.example/s\"}"
th_pycheck hk-w-trim-ideographic-space 2 'パスの欄が' deny.network_path
th_input Read "{\"file_path\":\"$TH_BOM//attacker.example/s\"}"
th_pycheck hk-w-trim-bom 2 'パスの欄が' deny.network_path
th_input Read '{"file_path":"\t//attacker.example/s"}'
th_pycheck hk-w-trim-tab 2 'パスの欄が' deny.network_path
# 先頭が英字でも区切り 1 つ + 区切り以外でもない、ふつうのパスは python の段が通す（allow.fast が記録される）
th_input Read '{"file_path":" C:/x/a.txt"}'
th_pycheck hk-w-trim-plain 0 - allow.fast
# LD-98 の補い: Windows でない OS では、/net で始まる自動マウントの場所（大文字小文字を区別しない）の Read・Grep・Glob も止める。
# Windows では /net はドライブの根の下のフォルダの綴りなので、高速経路で通る（core/netspell の path_network と同じ規則）
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    th_input Read '{"file_path":"/net/attacker.example/s/x"}'
    th_check hk-w-automount-windows 0 - -
    # LD-100 の (1): Windows では . と .. を含む綴りも高速経路のまま（/net の判定は Windows でない OS だけ）
    th_input Read '{"file_path":"/./net/attacker.example/s"}'
    th_check hk-w-automount-dot-windows 0 - -
    # LD-103: Windows では .. で始まる相対の値も高速経路のまま（作業ディレクトリと結ぶ判定は Windows でない OS だけ）
    th_input Grep '{"pattern":"x","path":"../../net/attacker.example"}' "$TH_SID" /a/b
    th_check hk-w-cwd-up-windows 0 - -
    # LD-107 の (4): Windows では ~ で始まる値も高速経路のまま（~ の判定は Windows でない OS だけ）
    th_input Grep '{"pattern":"x","path":"~/x"}'
    th_check hk-w-home-grep-windows 0 - -
    th_input Glob '{"pattern":"~/*.txt"}'
    th_check hk-w-home-glob-pattern-windows 0 - -
    ;;
  *)
    th_input Read '{"file_path":"/net/attacker.example/s/x"}'
    th_pycheck hk-w-automount-read 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"/NET/attacker.example"}'
    th_pycheck hk-w-automount-glob 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":" /net/attacker.example"}'
    th_pycheck hk-w-automount-grep-trim 2 'パスの欄が' deny.network_path
    # LD-100 の (1): . と .. を字句どおりに解いて /net に届く綴り（解く途中で /net を通って戻るものを含む）も止める。Node.js の段は
    # . と .. の部分を含む値を python の段に回し、python の段が解いてから判定する（届かない綴りは通す）
    th_input Read '{"file_path":"/./net/attacker.example/s"}'
    th_pycheck hk-w-automount-dot 2 'パスの欄が' deny.network_path
    th_input Read '{"file_path":"/usr/../net/attacker.example"}'
    th_pycheck hk-w-automount-up 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":"/tmp/../net/attacker.example/../../tmp"}'
    th_pycheck hk-w-automount-through 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"/x/../net/attacker.example/*"}'
    th_pycheck hk-w-automount-glob-pattern-up 2 'パスの欄が' deny.network_path
    th_input Read '{"file_path":"/usr/./lib/x"}'
    th_pycheck hk-w-automount-dot-local 0 - allow.fast
    th_input Read '{"file_path":"/x/.."}'
    th_pycheck hk-w-automount-end-up-local 0 - allow.fast
    # LD-103: 相対の値は、フックの入力の cwd（/ で始まる絶対パス）と結んで解いても /net を判定する。Node.js の段は . と .. で始まる
    # 値を python の段に回す。浅い cwd の ../../net/… は止まり、深い cwd で /net に届かない相対の値は通る。cwd が絶対パスでない
    # （th_input の既定は x）ときは、. と .. を含む相対の値を止める
    th_input Grep '{"pattern":"x","path":"../../net/attacker.example"}' "$TH_SID" /a/b
    th_pycheck hk-w-cwd-shallow-grep 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"../../net/attacker.example"}' "$TH_SID" /a/b
    th_pycheck hk-w-cwd-shallow-glob 2 'パスの欄が' deny.network_path
    th_input Read '{"file_path":"../../net/attacker.example/s"}' "$TH_SID" /a/b
    th_pycheck hk-w-cwd-shallow-read 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":"../../net/attacker.example"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-cwd-deep-grep 0 - allow.fast
    th_input Glob '{"pattern":"*","path":"../src"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-cwd-deep-glob 0 - allow.fast
    th_input Grep '{"pattern":"x","path":"../src"}'
    th_pycheck hk-w-cwd-relative-up 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"./*.py"}'
    th_pycheck hk-w-cwd-relative-dot 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":"src/x"}'
    th_check hk-w-cwd-relative-plain 0 - -
    # LD-107 の (4): ~ で始まる値（~ だけ・~/…・~<名前>/…）は、Node.js の段が python の段に回し、python の段が止める（Claude Code が
    # ~ をホームに展開して開くかは確かめていない）
    th_input Read '{"file_path":"~/x"}'
    th_pycheck hk-w-home-read 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":"~"}'
    th_pycheck hk-w-home-grep 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"*","path":"~user/x"}' "$TH_SID" /a/b/c/d/e
    th_pycheck hk-w-home-glob-path 2 'パスの欄が' deny.network_path
    th_input Glob '{"pattern":"~/*.txt"}'
    th_pycheck hk-w-home-glob-pattern 2 'パスの欄が' deny.network_path
    th_input Grep '{"pattern":"x","path":" ~/x"}'
    th_pycheck hk-w-home-grep-trim 2 'パスの欄が' deny.network_path
    ;;
esac
th_input Read '{"file_path":"/network/x"}'
th_check hk-w-automount-not 0 - -
# LD-107 の (4): 名前の途中の ~ は、どの OS でも高速経路のまま。~ で始まる Write の書き先は、どの OS でも許可領域の外（Windows でない
# OS では、python の段がパスの欄の規則としても先に止める）
th_input Grep '{"pattern":"x","path":"src/a~b"}'
th_check hk-w-home-mid 0 - -
th_input Write '{"file_path":"~/x","content":"c"}'
th_pycheck hk-w-home-write 2 'Write の書き先が許可領域の外です' deny.write_area
th_json_str '\??\C:\x\args.txt'
th_input Write "{\"file_path\":\"$TH_JSON\",\"content\":\"c\"}"
th_pycheck hk-w-nt-write 2 'Write の書き先が許可領域の外です' deny.write_area
# ? が 1 つで区切りが続かない綴りは NT の名前空間の接頭辞ではない（高速経路のまま）
th_input Read '{"file_path":"/?x/a.txt"}'
th_check hk-w-nt-not-prefix 0 - -
# ふつうの Windows のパス（ドライブ文字と : の後が \ の形と / の形）の Read は高速経路で通る（hook.jsonl が増えない）
th_json_str 'C:\Users\x\a.txt'
th_input Read "{\"file_path\":\"$TH_JSON\"}"
th_check hk-w-read-drive-backslash 0 - -
th_input Read '{"file_path":"C:/Users/x/a.txt"}'
th_check hk-w-read-drive-slash 0 - -
th_input Grep '{"pattern":"x","path":"C:/src"}'
th_check hk-w-grep-drive 0 - -
# Edit 系と許可名の外
for th_tool in Edit MultiEdit NotebookEdit; do
  th_input "$th_tool" '{"file_path":"x"}'
  th_pycheck "hk-w-$th_tool" 2 '常に止めます' deny.edit_family
done
# 無害な止め（Edit 系・欄の形など）には停止ファイルの行を出さない
th_pycheck hk-w-edit-no-stop 2 '!/control/STOP' deny.edit_family
for th_tool in WebFetch WebSearch mcp__srv__tool CronCreate RemoteTrigger EnterWorktree Monitor TodoWrite TaskCreate BrandNewTool; do
  th_input "$th_tool" '{"x":1}'
  th_pycheck "hk-w-deny-$th_tool" 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.not_allowed
done
th_input WebFetch '{"url":"x"}'
th_pycheck hk-w-deny-no-command 2 '!window close' deny.not_allowed
th_pycheck hk-w-deny-has-stop 2 "ホームの $TH_AREA/control/STOP（このセッションだけなら ホームの $TH_AREA/control/$TH_SID/STOP）" deny.not_allowed
# 送信の恐れのある止めの停止ファイルの行には、作ると次の診断を始められないことを添える
th_pycheck hk-w-deny-stop-note 2 "$TH_STOP_NOTE" deny.not_allowed
# bb.sh の許可形（全体一致）
th_bash_input "bash \"$TH_ENTRY\" args validate --run $TH_RUN --inbox args.txt" ',"timeout":600000'
th_pycheck hk-w-b04 0 - allow.form.B04
th_bash_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN"
th_pycheck hk-w-b05 0 - allow.form.B05
th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_pycheck hk-w-b31 0 - allow.form.B31
th_bash_input "bash \"$TH_ENTRY\" ask record --run $TH_RUN --step approve --inbox answer-approve.json"
th_pycheck hk-w-b12 0 - allow.form.B12
# LD-94 の (2): 診断区間の中の B04〜B31 は、--run が診断区間の印の run_id と一致するときだけ通す（別の実行を終える・状態を動かす呼び出しを止める）
th_bash_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN2"
th_pycheck hk-w-b05-other-run 2 '違う実行 ID' deny.other_run
th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN2"
th_pycheck hk-w-b31-other-run 2 '違う実行 ID' deny.other_run
th_cmd_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN" PowerShell
th_pycheck hk-w-powershell 0 - allow.form.B05
# LD-114 の (2): PowerShell の input_keys は観測した command と description（vchecks/A の R13-ps。推測で鍵を足さない）。description は通し、
# 観測していない鍵（timeout など）を付けると止める
th_bash_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN" '' PowerShell
th_pycheck hk-w-powershell-description 0 - allow.form.B05
th_cmd_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN" PowerShell ',"timeout":1000'
th_pycheck hk-w-powershell-timeout 2 'input_keys' deny.input_keys
# LD-133 の (A): 分かれた形の仮想マシンのシェル（mcp__workspace__bash）は許可名の外の道具（表に無い道具と同じく止める）
th_cmd_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN" mcp__workspace__bash
th_pycheck hk-w-vm-shell 2 '一覧にありません' deny.not_allowed
th_bash_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN"
# バックスラッシュの CLAUDE_PLUGIN_ROOT は Windows の綴り。Linux・macOS では Claude Code がこの形を渡さず、パスとしても存在しないので行を登録しない
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*)
    th_backslashes "$TH_ROOT_ENV"
    th_pycheck hk-w-root-backslash 0 - allow.form.B05 "CLAUDE_PLUGIN_ROOT=$TH_TEXT"
    ;;
esac
th_pycheck hk-w-root-trailing-slash 0 - allow.form.B05 "CLAUDE_PLUGIN_ROOT=$TH_ROOT_ENV/"
# CLAUDE_PLUGIN_ROOT が無いと、登録の行はランチャーを見つけられずに死ぬ（0・2 以外 = 止めないエラー。送信は witness が無いので止まる）
TH_RUNNER=command
TH_LINE_CMD=$TH_ADAPTER_CMD_PRE
th_check hk-w-hook-death-noroot 127 'No such file' - -CLAUDE_PLUGIN_ROOT
TH_RUNNER=hook
# 入口を起動できても、CLAUDE_PLUGIN_ROOT が無いか、動いている入口の場所と違えば、ENTRY を照合できないので止める（別の場所の bb.sh を許可形にしない）
th_pycheck hk-w-root-missing 2 '止めました' deny.bash_form -CLAUDE_PLUGIN_ROOT
th_bash_input "bash \"$TH_FAKE_0/scripts/entry/bb.sh\" preflight run --run $TH_RUN"
th_pycheck hk-w-root-other 2 '止めました' deny.bash_form "CLAUDE_PLUGIN_ROOT=$TH_FAKE_0"
TH_FORM_BAD=(
  "bash \"$TH_ENTRY\" session start --mode audit"
  "bash \"$TH_ENTRY\" refresh scan --run $TH_RUN"
  "bash \"$TH_ENTRY\" selftest"
  " bash \"$TH_ENTRY\" preflight run --run $TH_RUN"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN "
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN"$'\n'
  "bash \"$TH_ENTRY\"  preflight run --run $TH_RUN"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN && echo x"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN; rm -rf x"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN | cat"
  "bash \"$TH_ENTRY\" preflight run --run \$(id)"
  "bash \"$TH_ENTRY\" preflight run --run \`id\`"
  "X=1 bash \"$TH_ENTRY\" preflight run --run $TH_RUN"
  "bash \"$TH_ENTRY_OTHER\" preflight run --run $TH_RUN"
  "bash \"~/bb.sh\" preflight run --run $TH_RUN"
  "bash '$TH_ENTRY' preflight run --run $TH_RUN"
  "bash $TH_ENTRY preflight run --run $TH_RUN"
  "bash \"$TH_ENTRY\" canary check --nonce $TH_NONCE --run $TH_RUN"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN --run $TH_RUN"
  "bash \"$TH_ENTRY\" preflight run"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN extra"
  "bash \"$TH_ENTRY\" Preflight run --run $TH_RUN"
  "bash \"$TH_ENTRY\" preflight run --run $TH_RUN > out.txt"
  "sh \"$TH_ENTRY\" preflight run --run $TH_RUN"
  "ls"
  "cat /etc/passwd"
  "git status"
)
th_i=0
for th_form in "${TH_FORM_BAD[@]}"; do
  th_i=$((th_i + 1))
  th_bash_input "$th_form"
  th_pycheck "hk-w-form-bad-$th_i" 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
done
th_bash_input "bash \"$TH_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_pycheck hk-w-canary-inside 2 '自己確認の命令を使いません' deny.canary
# probe run（B26。発行の記録と witness）
th_sha256_text "$TH_NONCE"
TH_NONCE_SUM=$TH_SUM
th_write_nonce() {
  # $1 plan_hash  $2 consumed_at の JSON の値
  mkdir -p -- "$TH_BASE/control/$TH_SID/nonce"
  printf '{"consumed_at":%s,"expires_at":"2099-01-01T00:00:00.000Z","issued_at":"2020-01-01T00:00:00.000Z","nonce_sha256":"%s","plan_hash":"%s","run_id":"%s","schema":"bb.nonce/1"}\n' \
    "$2" "$TH_NONCE_SUM" "$1" "$TH_RUN" >"$TH_BASE/control/$TH_SID/nonce/$TH_NONCE_SUM.json"
  rm -rf -- "$TH_BASE/control/$TH_SID/witness"
}
TH_B26="bash \"$TH_ENTRY\" probe run --run $TH_RUN --plan-hash $TH_PLAN --nonce $TH_NONCE"
rm -rf -- "$TH_BASE/control/$TH_SID/nonce"
th_bash_input "$TH_B26" ',"timeout":120000'
th_pycheck hk-w-b26-no-record 2 'nonce の発行の記録がありません' deny.nonce_unknown
th_write_nonce "$TH_PLAN" null
th_pycheck hk-w-b26-ok 0 - allow.form.B26
th_witness=
[ -f "$TH_BASE/control/$TH_SID/witness/$TH_NONCE_SUM.json" ] && IFS= read -r -d '' th_witness <"$TH_BASE/control/$TH_SID/witness/$TH_NONCE_SUM.json"
if th_has_python; then
  th_result hk-w-b26-witness "$([[ $th_witness == *'"bash_timeout_ms":120000'* && $th_witness == *"\"plan_hash\":\"$TH_PLAN\""* ]] || printf ' witness が無いか欄が違う')"
fi
# 同じ命令の 2 回目は witness を上書きしない（使い捨て）
th_pycheck hk-w-b26-twice 2 'nonce は使い捨てです' deny.nonce_used
th_write_nonce "$TH_PLAN" null
th_bash_input "$TH_B26"
th_pycheck hk-w-b26-no-timeout 2 'timeout' deny.bash_form
th_bash_input "$TH_B26" ',"timeout":600001'
th_pycheck hk-w-b26-timeout-over 2 'timeout' deny.bash_form
# LD-114 の (2): Bash の input_keys に run_in_background は無い（観測の記録が無い）ので、値によらず鍵の一覧の照らしで止める
th_bash_input "$TH_B26" ',"timeout":600000,"run_in_background":true'
th_pycheck hk-w-b26-background 2 'input_keys' deny.input_keys
th_bash_input "$TH_B26" ',"timeout":600000,"run_in_background":false'
th_pycheck hk-w-b26-background-false 2 'input_keys' deny.input_keys
th_write_nonce "$TH_PLAN" '"2026-11-23T00:00:00.000Z"'
th_bash_input "$TH_B26" ',"timeout":120000'
th_pycheck hk-w-b26-consumed 2 'nonce の発行の記録がありません' deny.nonce_unknown
th_write_nonce cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd null
th_pycheck hk-w-b26-plan-mismatch 2 'nonce の発行の記録がありません' deny.nonce_unknown
# Write の領域
th_write_input() {
  th_json_str "$1"
  th_input Write "{\"file_path\":\"$TH_JSON\",\"content\":\"c\"}"
}
TH_W_DENY='Write の書き先が許可領域の外です'
th_write_input "$TH_INBOX/args.txt"
th_pycheck hk-w-write-inbox 0 - allow.write
th_write_input "$TH_WS/draft.md"
th_pycheck hk-w-write-workspace 0 - allow.write
th_write_input "$TH_WS/sub/draft.md"
th_pycheck hk-w-write-workspace-sub 0 - allow.write
th_write_input "$TH_WS/nosuch/draft.md"
th_pycheck hk-w-write-workspace-missing 2 "$TH_W_DENY" deny.write_area
mkdir -p -- "$TH_INBOX/sub"
th_write_input "$TH_INBOX/sub/args.txt"
th_pycheck hk-w-write-inbox-sub 2 "$TH_W_DENY" deny.write_area
th_write_input "$TH_INBOX/ARGS.TXT"
th_pycheck hk-w-write-inbox-name 2 "$TH_W_DENY" deny.write_area
th_write_input "$TH_INBOX/args.sh"
th_pycheck hk-w-write-inbox-ext 2 "$TH_W_DENY" deny.write_area
th_write_input "$TH_BASE/control/$TH_SID/window.json"
th_pycheck hk-w-write-control 2 "$TH_W_DENY" deny.write_area
th_write_input "$TH_TMP/cwd/target.txt"
th_pycheck hk-w-write-outside 2 "$TH_W_DENY" deny.write_area
th_write_input "args.txt"
th_pycheck hk-w-write-relative 2 "$TH_W_DENY" deny.write_area
th_write_input "$TH_INBOX/../../../control/$TH_SID/window.json"
th_pycheck hk-w-write-dotdot 2 "$TH_W_DENY" deny.write_area
# LD-88: UNC の Write は、実体パスを確かめる前に文字列で止める
th_write_input '\\attacker.example\s\x'
th_pycheck hk-w-write-unc 2 "$TH_W_DENY" deny.write_area
th_write_input "//attacker.example/s$TH_INBOX/args.txt"
th_pycheck hk-w-write-unc-inbox 2 "$TH_W_DENY" deny.write_area
# Agent（名前空間つきの 4 つとの完全一致・観測した欄だけ。LD-30。run_in_background は欄が無い・真偽値の false・文字列の "false"
# だけ。LD-131 の (1)〔LD-56 の (4) を改めた形〕）
TH_A_DENY='Agent の呼び出しが許可の形と一致しません'
for th_agent in static-reviewer dependency-analyst config-auditor finding-verifier; do
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"anaguma:$th_agent\",\"run_in_background\":false}"
  th_pycheck "hk-w-agent-$th_agent" 0 - allow.agent
  # 対話のセッションの packet の形（欄が無い）と、対話のセッションでモデルが false を書いた形（文字列の "false"）
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"anaguma:$th_agent\"}"
  th_pycheck "hk-w-agent-no-key-$th_agent" 0 - allow.agent
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"anaguma:$th_agent\",\"run_in_background\":\"false\"}"
  th_pycheck "hk-w-agent-string-false-$th_agent" 0 - allow.agent
done
th_i=0
for th_agent in '"static-reviewer"' '"general-purpose"' '""' '"anaguma:static-reviewer "' '"Anaguma:static-reviewer"' 'null' '["anaguma:static-reviewer"]'; do
  th_i=$((th_i + 1))
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":$th_agent,\"run_in_background\":false}"
  th_pycheck "hk-w-agent-bad-$th_i" 2 "$TH_A_DENY" deny.agent
done
# 名前空間は本プラグインの名前の完全一致だけ（改名の前の名前空間は綴りを分けて組み立てる）
th_i=0
for th_agent in '"bug''-bounty:static-reviewer"' '"anaguma-plugin:static-reviewer"' '"anagum:static-reviewer"' '"anaguma :static-reviewer"' '"ANAGUMA:static-reviewer"'; do
  th_i=$((th_i + 1))
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":$th_agent,\"run_in_background\":false}"
  th_pycheck "hk-w-agent-namespace-$th_i" 2 "$TH_A_DENY" deny.agent
done
th_input Agent '{"description":"d","prompt":"p","run_in_background":false}'
th_pycheck hk-w-agent-missing 2 "$TH_A_DENY" deny.agent
# LD-131 の (1)（LD-130 の (1)(5) を改めた形）: 欄と subagent_type が許可の形のまま、run_in_background が欄が無い・真偽値の false・
# 文字列の "false" のどれでもない形は deny.agent_background（理由文に欄の形を書く。LD-130 の (4)）。鍵の一覧の外・subagent_type の
# 違いは、run_in_background の形によらず deny.agent（先に判定する）
TH_AB_DENY='Agent の run_in_background の値が、診断区間の中で使える形ではありません'
# 呼び直す形（モデル向け）は 2 行目に分ける（guard.py の MODEL_HINTS）
TH_AB_HINT='呼び直す形（モデル向け）: run_in_background は packet にあるときだけ引用符で囲まない JSON の真偽値の false で入れ'
th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer"}'
th_pycheck hk-w-agent-no-background-key 0 - allow.agent
th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer","run_in_background":true}'
th_pycheck hk-w-agent-background 2 "$TH_AB_DENY" deny.agent_background
th_i=0
for th_bg in '"False"' '"FALSE"' '" false"' '""' '"true"' 0 1 null; do
  th_i=$((th_i + 1))
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"anaguma:static-reviewer\",\"run_in_background\":$th_bg}"
  th_pycheck "hk-w-agent-background-$th_i" 2 "$TH_AB_DENY" deny.agent_background
done
# 理由文は 2 行（1 行目は止めた理由〔括弧は 1 組〕と利用者の操作が要らない旨、2 行目は呼び直す形〔モデル向け〕。欄の形の止めなので
# 停止ファイルの行は出さない）。最後の行の標準エラーで確かめる（Windows の python の標準エラーの行末の CR は除いてから比べる）
if th_has_python; then
  th_err=${TH_ERR//$'\r'/}
  th_l1=${th_err%%$'\n'*}
  th_rest=${th_err#*$'\n'}
  th_l2=${th_rest%%$'\n'*}
  th_rest=${th_rest#*$'\n'}
  th_result hk-w-agent-background-lines "$([[ $th_l1 == "anaguma: 診断区間の中なので止めました（$TH_AB_DENY$TH_DENY_TAIL" && $th_l2 == "$TH_AB_HINT"* && -z $th_rest ]] || printf ' 理由文が 2 行の形でない（%s）' "${TH_ERR:0:300}")"
fi
th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer","run_in_background":"false","isolation":"worktree"}'
th_pycheck hk-w-agent-order-key 2 "$TH_A_DENY" deny.agent
th_input Agent '{"description":"d","prompt":"p","subagent_type":"general-purpose","run_in_background":"false"}'
th_pycheck hk-w-agent-order-subagent 2 "$TH_A_DENY" deny.agent
for th_iso in worktree remote; do
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"anaguma:static-reviewer\",\"run_in_background\":false,\"isolation\":\"$th_iso\"}"
  th_pycheck "hk-w-agent-isolation-$th_iso" 2 "$TH_A_DENY" deny.agent
done
# 入力の上限（256 KiB の ±1 バイト）
th_big_write() {
  # 全体がちょうど $1 バイトの Write の入力
  local prefix suffix pad
  th_json_str "$TH_INBOX/big.txt"
  prefix="{\"session_id\":\"$TH_SID\",\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"$TH_JSON\",\"content\":\""
  suffix='"},"tool_use_id":"toolu_test"}'
  pad=$(($1 - ${#prefix} - ${#suffix}))
  th_repeat "$pad"
  printf '%s%s%s' "$prefix" "$TH_TEXT" "$suffix" >"$TH_IN"
}
th_big_write 262143
th_pycheck hk-w-size-minus1 0 - allow.write
th_big_write 262144
th_pycheck hk-w-size-limit 0 - allow.write
th_big_write 262145
th_pycheck hk-w-size-plus1 2 '上限（256 KiB）' deny.input_limit
th_big_write 4194304
TH_MAX_S=8
th_pycheck hk-w-size-4mb 2 '上限（256 KiB）' deny.input_limit
TH_MAX_S=
# NUL（malformed）と非 UTF-8 は、JSON として読めないので止める（高速経路にも python の段にも回さない）
printf '{"session_id":"%s","tool_name":"Read","tool_input":{"file_path":"x\0"}}' "$TH_SID" >"$TH_IN"
th_check hk-w-nul 2 'INPUT_INVALID' -
# Node.js の段の止め（判定の失敗）も、停止ファイルの行に作ると次の診断を始められないことを添える（JSON として読めない入力は、共有の入口が
# 理由の符号だけで止める）
th_input Edit '{"file_path":"x"}'
TH_PLUG=$TH_FAKE_7
th_pycheck hk-w-nul-stop-note 2 "${TH_STOP_NOTE}ホームの $TH_AREA/control/STOP（このセッションだけなら ホームの $TH_AREA/control/$TH_SID/STOP）" -
TH_PLUG=$TH_ROOT_ENV
printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"\377\376"}}' "$TH_SID" >"$TH_IN"
th_check hk-w-nonutf8 2 'INPUT_INVALID' -
# INV-48: cwd を変えても同じ規則（判定は入力の cwd によらない。入力の cwd は PATH の除外〔M1 の節〕に使う）
th_input Edit '{"file_path":"x"}' "$TH_SID" 'D:/elsewhere'
TH_RUN_CWD="$TH_TMP/cwd2"
th_pycheck hk-w-cwd-changed 2 '常に止めます' deny.edit_family
TH_RUN_CWD="$TH_TMP/cwd"
# 診断区間を終える命令（B32）は、tool_input の直下の command がちょうど 1 回で印の run_id と一致するときだけ bash で通す
TH_B32="bash \"$TH_ENTRY\" window close --run $TH_RUN"
th_bash_input "$TH_B32"
th_check hk-w-close-bash 0 - -
th_check hk-w-close-nopath 0 - - PATH=
th_json_str "$TH_B32"
TH_B32_JSON=$TH_JSON
# LD-114 の (2): tool_input の直下の鍵が input_keys の外（x）なので、Node.js の段は通さず、python の段が止める
th_input Bash "{\"command\":\"$TH_B32_JSON\",\"x\":{\"tool_name\":\"Bash\"}}"
th_pycheck hk-w-close-python 2 'input_keys' deny.input_keys
# N2: Node.js の段の B32 は、入力の全体が先頭 4 KB に収まり、直下の鍵が input_keys の中だけ・道具がシェルの道具（Bash・PowerShell）のとき
th_bash_input "$TH_B32" ',"timeout":1000'
th_check hk-n2-b32-timeout 0 - -
th_bash_input "$TH_B32" ',"x":1'
th_pycheck hk-n2-b32-extra 2 'input_keys' deny.input_keys
th_bash_input "$TH_B32" ',"dangerouslyDisableSandbox":true'
th_pycheck hk-n2-b32-sandbox 2 'input_keys' deny.input_keys
th_bash_input "$TH_B32" ',"run_in_background":false'
th_pycheck hk-n2-b32-background 2 'input_keys' deny.input_keys
th_cmd_input "$TH_B32" PowerShell
th_check hk-n2-b32-powershell 0 - -
th_bash_input "$TH_B32" '' PowerShell
th_check hk-n2-b32-powershell-description 0 - -
th_cmd_input "$TH_B32" mcp__workspace__bash
th_pycheck hk-n2-b32-vm-shell 2 '一覧にありません' deny.not_allowed
th_bash_input "$TH_B32" ',"description":"e"'
th_pycheck hk-n2-b32-duplicate 2 'フックの入力を読めません' deny.parse_error
# 入力が先頭 4 KB に収まらない B32 は Node.js の段で通さない（python の段が判定して通す）
th_repeat 5000
th_input Bash "{\"command\":\"$TH_B32_JSON\",\"description\":\"$TH_TEXT\"}"
th_pycheck hk-n2-b32-beyond-4k 0 - allow.close
# 先頭 4 KB の中で骨組みが閉じ、4 KB の外に 2 つ目の tool_input がある B32 は Node.js の段で通さない（4 KB の条件だけが止める形。
# python の段が重なった鍵で止める）
th_pad_input Bash "$TH_B32" 5000 ',"tool_input":{"command":"ls"}'
th_pycheck hk-n2-b32-padded 2 'フックの入力を読めません' deny.parse_error
# 骨組みの鍵の照らしは入力の長さに対して線形に近い（先頭 4 KB の小さな値の並び）
th_repeat 1600
th_text=${TH_TEXT//a/1,}
th_input Bash "{\"command\":\"$TH_B32_JSON\",\"description\":[${th_text}1]}"
TH_MAX_S=3
th_check hk-n2-b32-many-values 0 - -
TH_MAX_S=
th_input Bash "{\"description\":\"d\",\"command\":\"$TH_B32_JSON\"}"
th_pycheck hk-w-close-description-first 0 - allow.close
th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN2"
th_pycheck hk-w-close-other-run 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
# 入れ子の command を B32 に見せる入力（レビューの指摘）: Node.js の段は通さず、python の段が止める
th_input Bash "{\"command\":\"cat x\",\"x\":{\"command\":\"$TH_B32_JSON\"}}"
th_pycheck hk-w-close-nested 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_repeat 5000
th_input Bash "{\"x\":{\"command\":\"$TH_B32_JSON\"},\"pad\":\"$TH_TEXT\",\"command\":\"cat x\"}"
th_pycheck hk-w-close-nested-first 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_input Bash "{\"x\":{\"tool_input\":{\"command\":\"$TH_B32_JSON\"}},\"pad\":\"$TH_TEXT\",\"command\":\"cat x\"}"
th_pycheck hk-w-close-nested-tool-input 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_bash_input "$TH_B32 "
th_pycheck hk-w-close-trailing 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_bash_input "bash \"$TH_ENTRY_OTHER\" window close --run $TH_RUN"
th_pycheck hk-w-close-other-entry 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
# 長い / の並びの ENTRY（Node.js の段の正規化が入力長の二乗にならず、上限の外は python の段が止める）
TH_MAX_S=8
for th_n in 900 3000; do
  th_repeat "$th_n"
  th_slashes=${TH_TEXT//a//}
  th_bash_input "bash \"/x${th_slashes}y/scripts/entry/bb.sh\" window close --run $TH_RUN"
  th_pycheck "hk-w-close-slashes-$th_n" 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
done
TH_MAX_S=
th_msys_entry=
if [[ $TH_ENTRY =~ ^([A-Za-z]):/(.*)$ ]]; then
  th_msys_entry="/$(printf '%s' "${BASH_REMATCH[1]}" | tr 'A-Z' 'a-z')/${BASH_REMATCH[2]}"
  th_bash_input "bash \"$th_msys_entry\" window close --run $TH_RUN"
  th_check hk-w-close-msys-entry 0 - -
fi

# 期限（Node.js の段の時計を DRIVE_NOW の時刻にして動かす。N-1・N は診断区間の中、N+1 は診断区間の外）
th_now
TH_EXP=$((TH_NOW + 1000))
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$TH_EXP"
th_input Edit '{"file_path":"x"}'
th_pycheck hk-w-expiry-n-1 2 '常に止めます' deny.edit_family "DRIVE_NOW=$((TH_EXP - 1))"
th_pycheck hk-w-expiry-n 2 '常に止めます' deny.edit_family "DRIVE_NOW=$TH_EXP"
th_check hk-w-expiry-n+1 0 '期限が切れています' - "DRIVE_NOW=$((TH_EXP + 1))"
# 作成から 28,800 秒（GUARD_WINDOW_MAX_S）の N・N+1（expires_epoch はその後）
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 40000))"
th_pycheck hk-w-max-age-n 2 '' '' "DRIVE_NOW=$((TH_NOW - 10 + 28800))"
th_check hk-w-max-age-n+1 0 '期限が切れています' - "DRIVE_NOW=$((TH_NOW - 10 + 28801))"
# 期限の判定は date を起動しない（PATH の先頭の偽の date が先の時刻を返しても、期限の内のまま）
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$TH_EXP"
TH_RUNNER=launch
th_pycheck hk-w-expiry-no-date 2 '常に止めます' deny.edit_family "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$((TH_EXP + 100))"
TH_RUNNER=hook
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 28801))" "$TH_EXP"
th_check hk-w-expiry-max-age 0 '期限が切れています' -
th_fresh_window
if th_has_python; then
  th_set_mtime "$TH_BASE/control/$TH_SID/window.json" "$((TH_NOW + 1000))"
  th_pycheck hk-w-future-mtime 0 '診断区間の外として扱います' pass.marker_invalid
fi
# 印が壊れている・bash が読む欄が 1 つ欠けている → 診断区間の外（標準エラーに 1 行）
th_fresh_window
printf 'not json\n' >"$TH_BASE/control/$TH_SID/window.json"
th_check hk-w-marker-broken 0 '診断区間の外として扱います' -
for th_field in python pyvenv_cfg pyvenv_cfg_sha256 created_epoch expires_epoch; do
  th_fresh_window
  th_marker=
  IFS= read -r -d '' th_marker <"$TH_BASE/control/$TH_SID/window.json"
  # 欄の名前を x_ 付きに変える（置換の // を使わず、%% と # で前後に分ける）
  th_key="\"$th_field\":"
  printf '%s"x_%s":%s' "${th_marker%%"$th_key"*}" "$th_field" "${th_marker#*"$th_key"}" >"$TH_BASE/control/$TH_SID/window.json"
  th_check "hk-w-marker-no-$th_field" 0 "診断区間の印の欄（$th_field）が欠けています" -
done
rm -f -- "$TH_BASE/control/$TH_SID/window.json"
mkdir -p -- "$TH_BASE/control/$TH_SID/window.json"
# フォルダの印でも守りは起き（LD-92 の (3)）、読めない印は診断区間の外（1 行）。ランチャーを通しても同じ
th_check hk-w-marker-dir-hook 0 '診断区間の外として扱います' -
TH_RUNNER=launch
th_check hk-w-marker-dir 0 '診断区間の外として扱います' -
TH_RUNNER=hook
rmdir -- "$TH_BASE/control/$TH_SID/window.json"
# 記録した python の不在・ハッシュ不一致・python の失敗 → 止める。B32 は通す
th_now
th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Edit '{"file_path":"x"}'
th_check hk-w-python-missing 2 '記録した python を確かめられません' -
th_check hk-w-python-missing-no-command 2 '!window close' -
th_bash_input "$TH_B32"
th_check hk-w-python-missing-b32 0 - -
th_bash_input "bash \"$TH_ENTRY_OTHER\" window close --run $TH_RUN"
th_check hk-w-python-missing-b32-other 2 '記録した python を確かめられません' -
th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN2"
th_check hk-w-python-missing-b32-other-run 2 '記録した python を確かめられません' -
th_input Bash "{\"command\":\"cat x\",\"x\":{\"command\":\"$TH_B32_JSON\"}}"
th_check hk-w-python-missing-b32-nested 2 '記録した python を確かめられません' -
th_bash_input "$TH_B32" ',"x":1'
th_check hk-n2-python-missing-b32-extra 2 '記録した python を確かめられません' -
th_cmd_input "$TH_B32" mcp__workspace__bash
th_check hk-n2-python-missing-b32-vm-shell 2 '記録した python を確かめられません' -
# rev-impl-tests の Major 3: 4 KB の境界（入力の全体のバイト数）。4,095 は先頭に収まる（Node.js の段の B32 で通す）、4,096・4,097 は収まらない
# （python の段へ。記録した python が無いので止まる）。LC_ALL=C を外すと文字の数で読む形を、文字の数は 4,096 未満でバイトの数は 4,096 以上の
# 日本語の入力で捕まえる（環境の LC_ALL によらず、バイトで数える）
th_sized_input Bash "$TH_B32" 4095
th_size_ok hk-n2-python-missing-b32-4095-size 4095
th_check hk-n2-python-missing-b32-4095 0 - -
for th_n in 4096 4097; do
  th_sized_input Bash "$TH_B32" "$th_n"
  th_size_ok "hk-n2-python-missing-b32-$th_n-size" "$th_n"
  th_check "hk-n2-python-missing-b32-$th_n" 2 '記録した python を確かめられません' -
done
th_sized_input Bash "$TH_B32" 4600 "$(printf '\343\201\202')"
th_check hk-n2-python-missing-b32-multibyte 2 '記録した python を確かめられません' - "LC_ALL=C.UTF-8" "LANG=C.UTF-8"
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" 0000000000000000000000000000000000000000000000000000000000000000 "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Edit '{"file_path":"x"}'
th_check hk-w-cfg-mismatch 2 'ハッシュの不一致' -
th_input Read '{"file_path":"x"}'
th_check hk-w-cfg-mismatch-fast 0 - -
# リンクの診断区間の印は、先が有効でも読まない（読めない印と同じく診断区間の外。封印があれば封印のモードになる）
th_fresh_window
mv -- "$TH_BASE/control/$TH_SID/window.json" "$TH_TMP/linked-window.json"
if MSYS=winsymlinks:nativestrict ln -s -- "$TH_TMP/linked-window.json" "$TH_BASE/control/$TH_SID/window.json" 2>/dev/null && [ -L "$TH_BASE/control/$TH_SID/window.json" ]; then
  th_input Edit '{"file_path":"x"}'
  th_check hk-w-marker-link 0 '診断区間の印が読めません' -
else
  # Windows で権限が無いときはシンボリックリンクを作れない（Linux・macOS の selftest で確かめる）
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-w-marker-link: この環境ではシンボリックリンクを作れない\n'
fi
rm -f -- "$TH_BASE/control/$TH_SID/window.json"
# 偽の guard.py（終了コード 7・0・2）: 0 はそのまま、ほかは 2（Node.js の段だけで確かめる）。理由の行の無い 2 は、判定の失敗として理由を足す
th_input Edit '{"file_path":"x"}'
th_fresh_window
TH_PLUG=$TH_FAKE_7
th_pycheck hk-w-python-fails 2 '終了コード 7' -
TH_PLUG=$TH_FAKE_0
th_pycheck hk-w-python-says-0 0 - -
TH_PLUG=$TH_FAKE_2
th_pycheck hk-w-python-says-2 2 '終了コード 2' -
# python を起動する前の環境の除去（INV-44）と、python に渡す引数の形（環境と引数を書き出す偽の guard.py）
TH_PLUG=$TH_FAKE_ENV
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_pycheck hk-w-env-scrub 0 - - "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump" "LD_PRELOAD=" "DYLD_INSERT_LIBRARIES=" "GIT_DIR=$TH_TMP" "SSL_CERT_FILE=$TH_TMP/x.pem" "HTTPS_PROXY=http://127.0.0.1:9" "http_proxy=http://127.0.0.1:9"
th_env_dump=
th_arg_dump=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_env_dump <"$TH_TMP/env.dump"
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
th_detail=
[ -n "$th_env_dump" ] || th_detail=" 環境を書き出せていない"
for th_name in LD_PRELOAD DYLD_INSERT_LIBRARIES GIT_DIR SSL_CERT_FILE HTTPS_PROXY http_proxy HTTP_PROXY BASH_ENV ENV LAUNCH_ORIGINAL_PATH; do
  case $'\n'"$th_env_dump" in
    *$'\n'"$th_name="*) th_detail="$th_detail $th_name が残った" ;;
  esac
done
case $'\n'"$th_env_dump" in
  *$'\n'"CLAUDE_PLUGIN_ROOT=$TH_FAKE_ENV"$'\n'*) ;;
  *) th_detail="$th_detail CLAUDE_PLUGIN_ROOT が無いか、動いている入口の場所でない" ;;
esac
th_result hk-w-env-scrub-names "$th_detail"
th_arg_dump=${th_arg_dump//\\//}
th_want_args="[-I]"$'\n'"[-B]"$'\n'"[$TH_FAKE_ENV/scripts/hooks/guard.py]"$'\n'"[--phase]"$'\n'"[window]"$'\n'"[--sid]"$'\n'"[$TH_SID]"$'\n'"[--env-flags]"$'\n'"[]"$'\n'"[--remain]"$'\n'
# LD-121 の (3): 最後は締め切りの残り（入口の上限の 23 秒 − 経過 − 終えるための 3 秒。ふつうは 19）
th_rest=${th_arg_dump#"$th_want_args"}
th_re_remain=$'^\\[(19|1[0-8]|[4-9])\\]\n$'
th_result hk-w-env-scrub-args "$([ "$th_rest" != "$th_arg_dump" ] && [[ $th_rest =~ $th_re_remain ]] || printf ' python に渡した引数の形が違う（%s）' "${th_arg_dump//$'\n'/ }")"
TH_PLUG=$TH_ROOT_ENV
# 自分の session_id でない入力は診断区間の外。英大文字と「_」を含む session_id も診断区間の鍵に使える
th_fresh_window
th_input Edit '{"file_path":"x"}' "$TH_SID_OTHER"
th_check hk-w-other-session 0 - -
th_fresh_window "" "Ab_C-1.x"
th_input Edit '{"file_path":"x"}' "Ab_C-1.x"
th_pycheck hk-w-sid-mixed 2 '常に止めます' ''

# ======== K: 封印（LD-87。診断区間を終えた後・期限切れの後も、封印のモードで止める。Node.js の段だけで判定する）========
th_write_seal() {
  # $1 run  [$2 session_id]
  local sid=${2:-$TH_SID}
  mkdir -p -- "$TH_BASE/control/$sid"
  printf '{"created_at":"2026-11-23T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' "$1" "$sid" >"$TH_BASE/control/$sid/seal.json"
}
TH_SEAL_MSG='診断の後のセッションのため止めました（封印）'
th_sealed_rows() {
  # $1 行の ID の接頭辞。封印のモードで止まる道具と、通る道具（hook.jsonl は書かない）
  local p=$1
  th_bash_input 'rm -rf /'
  th_check "$p-bash" 2 "$TH_SEAL_MSG" -
  th_check "$p-bash-second-line" 2 "$TH_NEW_SESSION_LINE" -
  th_bash_input 'rm -rf /' '' PowerShell
  th_check "$p-powershell" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" args validate --run $TH_RUN --inbox args.txt"
  th_check "$p-b04" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN"
  th_check "$p-b32" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" session start --mode audit"
  th_check "$p-b01" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" canary check --run $TH_RUN --nonce $TH_NONCE"
  th_check "$p-b03" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN2"
  th_check "$p-b31-other-run" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY_OTHER\" session end --run $TH_RUN"
  th_check "$p-b31-other-entry" 2 "$TH_SEAL_MSG" -
  th_input WebFetch '{"url":"https://example.com/"}'
  th_check "$p-webfetch" 2 "$TH_SEAL_MSG" -
  th_input mcp__srv__tool '{"x":1}'
  th_check "$p-mcp" 2 "$TH_SEAL_MSG" -
  th_json_str "$TH_BASE/work/$TH_RUN/inbox/args.txt"
  th_input Write "{\"file_path\":\"$TH_JSON\",\"content\":\"c\"}"
  th_check "$p-write" 2 "$TH_SEAL_MSG" -
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer","run_in_background":false}'
  th_check "$p-agent" 2 "$TH_SEAL_MSG" -
  # LD-130 の補い（指摘 7 の (c)）: 文字列の "false" の Agent も封印の 2 行で止め、直し方の文（deny.agent_background の理由文）を出さない
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer","run_in_background":"false"}'
  th_check "$p-agent-background" 2 "$TH_SEAL_MSG" -
  th_result "$p-agent-background-no-fix" "$([[ $TH_ERR != *'引用符で囲まない JSON の真偽値の false'* && $TH_ERR != *'run_in_background'* ]] || printf ' 封印のモードで直し方の文が出た')"
  # LD-131 の (1): 診断区間の中で通す欄の無い Agent と、診断区間の中で止める true の Agent も、封印のモードでは封印の 2 行で止める
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer"}'
  th_check "$p-agent-no-key" 2 "$TH_SEAL_MSG" -
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"anaguma:static-reviewer","run_in_background":true}'
  th_check "$p-agent-background-true" 2 "$TH_SEAL_MSG" -
  th_result "$p-agent-background-true-no-fix" "$([[ $TH_ERR != *'run_in_background'* ]] || printf ' 封印のモードで直し方の文が出た')"
  th_input Skill '{"skill":"anaguma:audit-static"}'
  th_check "$p-skill" 2 "$TH_SEAL_MSG" -
  th_input Edit '{"file_path":"x"}'
  th_check "$p-edit" 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"C:/x/a.txt"}'
  th_check "$p-read" 0 - -
  th_input Read '{"file_path":"//attacker.example/s"}'
  th_check "$p-read-unc" 2 "$TH_SEAL_MSG" -
  # LD-98 の (1): 先頭の空白・全角空白・BOM・タブの後のネットワークの綴り（Node.js の段は 1 文字目の形が合わないので止める）
  th_input Read '{"file_path":" //attacker.example/s"}'
  th_check "$p-read-trim-space" 2 "$TH_SEAL_MSG" -
  th_input Read "{\"file_path\":\"$TH_IDEO//attacker.example/s\"}"
  th_check "$p-read-trim-ideographic-space" 2 "$TH_SEAL_MSG" -
  th_input Read "{\"file_path\":\"$TH_BOM//attacker.example/s\"}"
  th_check "$p-read-trim-bom" 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"\t//attacker.example/s"}'
  th_check "$p-read-trim-tab" 2 "$TH_SEAL_MSG" -
  # LD-98 の補い: Windows でない OS では /net で始まる自動マウントの場所も止める（Windows では通る）
  th_input Read '{"file_path":"/net/attacker.example/s"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-read-automount-windows" 0 - - ;;
    *) th_check "$p-read-automount" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-100 の (1): . と .. の部分を含む値は、封印のモードでは Node.js の段だけで止める（python の段に回さない。止める側。/net に
  # 届かない綴りも止まる）。Windows では高速経路のまま
  th_input Read '{"file_path":"/./net/attacker.example/s"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-read-automount-dot-windows" 0 - - ;;
    *) th_check "$p-read-automount-dot" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Grep '{"pattern":"x","path":"/tmp/../net/attacker.example/../../tmp"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-grep-automount-through-windows" 0 - - ;;
    *) th_check "$p-grep-automount-through" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-103 の (2): .. で始まる相対の値も、封印のモードでは Node.js の段だけで止める（cwd によらない。Windows では高速経路のまま）
  th_input Grep '{"pattern":"x","path":"../src"}' "$TH_SID" /a/b/c/d/e
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-grep-cwd-up-windows" 0 - - ;;
    *) th_check "$p-grep-cwd-up" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Grep '{"pattern":"x","path":"C:/src"}'
  th_check "$p-grep" 0 - -
  # LD-94 の (1): 途中の区切り 2 つ・NT の名前空間の接頭辞の形（Grep の path・Glob の path と pattern）も Node.js の段で止める
  th_input Glob '{"pattern":"src/{a,//attacker.example/s}/*"}'
  th_check "$p-glob-mid" 2 "$TH_SEAL_MSG" -
  th_input Grep '{"pattern":"x","path":"C:/x/??/UNC/attacker.example/s"}'
  th_check "$p-grep-mid-nt" 2 "$TH_SEAL_MSG" -
  # LD-104 の (1): Windows でない OS では、path のある Glob は封印のモードの Node.js の段で止まる（python の段に回さない。止める側）
  th_input Glob '{"pattern":"**/*.{js,ts}","path":"C:/src"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-brace" 0 - - ;;
    *) th_check "$p-glob-brace-path" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Glob '{"pattern":"**/*.{js,ts}"}'
  th_check "$p-glob-brace-no-path" 0 - -
  # LD-104 の (2): path の末尾と pattern の先頭がどちらも区切りの Glob は、どの OS でも封印のモードで止まる
  th_input Glob '{"pattern":"/x/*","path":"/a/"}'
  th_check "$p-glob-join-slash" 2 "$TH_SEAL_MSG" -
  th_input Glob '{"pattern":"\\x","path":"/a/"}'
  th_check "$p-glob-join-backslash" 2 "$TH_SEAL_MSG" -
  # LD-105 の (2): つないだ綴りが NT の名前空間の接頭辞の形の Glob は、どの OS でも封印のモードで止まる
  th_input Glob '{"pattern":"??\\UNC\\attacker.example\\s\\*","path":"\\"}'
  th_check "$p-glob-join-nt" 2 "$TH_SEAL_MSG" -
  # LD-105 の (1): path の無い Glob の、/ で始まり根の直下にワイルドカードがある pattern は、Windows でない OS では封印のモードで止まる
  th_input Glob '{"pattern":"/n?t/attacker.example"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-abs-root-wildcard-windows" 0 - - ;;
    *) th_check "$p-glob-abs-root-wildcard" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-105 の (3): 根の直下の extglob の括弧も同じ（Windows でない OS では封印のモードで止まる）
  th_input Glob '{"pattern":"/@(net)/attacker.example"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-abs-root-extglob-windows" 0 - - ;;
    *) th_check "$p-glob-abs-root-extglob" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-106 の (7): path の側の根の直下にワイルドカードなどがある Glob も、Windows でない OS では封印のモードの Node.js の段で止まる
  # （path のある Glob はすべて止まる）。Windows では高速経路のまま
  th_input Glob '{"pattern":"*","path":"/n?t/attacker.example"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-path-root-wildcard-windows" 0 - - ;;
    *) th_check "$p-glob-path-root-wildcard" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-107 の (4): ~ で始まる値は、Windows でない OS では封印のモードの Node.js の段で止まる（python の段に回さない。Windows では
  # 高速経路のまま）。名前の途中の ~ はどの OS でも通る
  th_input Grep '{"pattern":"x","path":"~/x"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-grep-home-windows" 0 - - ;;
    *) th_check "$p-grep-home" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Glob '{"pattern":"~/*.txt"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-home-pattern-windows" 0 - - ;;
    *) th_check "$p-glob-home-pattern" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Grep '{"pattern":"x","path":"src/a~b"}'
  th_check "$p-grep-home-mid" 0 - -
  th_input ToolSearch '{"query":"x"}'
  th_check "$p-toolsearch" 0 - -
  # LD-86 の (2) の検査つきの AskUserQuestion（Node.js の段は、回答の欄の綴り・\u の逃がし・4 KB を超える入力を止める側に倒す）
  th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d"}],"multiSelect":false}]}'
  th_check "$p-ask" 0 - -
  th_input AskUserQuestion '{"questions":[],"answers":{"q":"a"}}'
  th_check "$p-ask-answers" 2 "$TH_SEAL_MSG" -
  # 鍵を JSON の逃がし（バックスラッシュ + u0061）で書いた annotations。逃がしは printf の 8 進（134 は \）で組み立てる
  th_input AskUserQuestion "{\"questions\":[],$(printf '"\134u0061nnotations"'):{}}"
  th_check "$p-ask-escaped" 2 "$TH_SEAL_MSG" -
  # 問の値の中の逃がしも、鍵を隠す逃がしと見分けずに止める
  th_input AskUserQuestion "{\"questions\":[{\"question\":$(printf '"\134u0071"'),\"header\":\"h\",\"options\":[{\"label\":\"a\",\"description\":\"d\"}],\"multiSelect\":false}]}"
  th_check "$p-ask-escaped-value" 2 "$TH_SEAL_MSG" -
  th_raw "$TH_ESCAPED_TOOL"
  th_check "$p-escaped-tool-name" 2 "$TH_SEAL_MSG" -
  th_repeat 5000
  th_input AskUserQuestion "{\"questions\":[{\"question\":\"$TH_TEXT\",\"header\":\"h\",\"options\":[],\"multiSelect\":false}]}"
  th_check "$p-ask-big" 2 "$TH_SEAL_MSG" -
  # LD-95 の (3): 許可する欄の一覧の外の欄・問の正規形の並びの外（Node.js の段は保守的に止める）
  th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d","preview":"p"}],"multiSelect":false}]}'
  th_check "$p-ask-preview" 2 "$TH_SEAL_MSG" -
  th_input AskUserQuestion '{"questions":[],"metadata":{"source":"x"}}'
  th_check "$p-ask-metadata" 2 "$TH_SEAL_MSG" -
  th_input AskUserQuestion '{"questions":[{"header":"h","question":"q","options":[{"label":"a","description":"d"}],"multiSelect":false}]}'
  th_check "$p-ask-order" 2 "$TH_SEAL_MSG" -
  th_input AskUserQuestion '{"questions":[{"question":"q \"x\" \\ {[}]","header":"h","options":[{"label":"a","description":"d"},{"label":"b","description":"e"}],"multiSelect":true}]}'
  th_check "$p-ask-escapes" 0 - -
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
  th_check "$p-b31" 0 - -
  th_cmd_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" PowerShell
  th_check "$p-b31-powershell" 0 - -
  # N2: 封印のモードの B31 も、入力の全体が先頭 4 KB に収まり、直下の鍵が input_keys の中だけ・道具がシェルの道具（Bash・PowerShell）の
  # ときだけ通す（許可名の外の mcp__workspace__bash は止める）
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" '' PowerShell
  th_check "$p-b31-powershell-description" 0 - -
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" ',"x":1'
  th_check "$p-b31-extra" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" ',"env":{"A":"b"}'
  th_check "$p-b31-env" 2 "$TH_SEAL_MSG" -
  th_cmd_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" mcp__workspace__bash
  th_check "$p-b31-vm-shell" 2 "$TH_SEAL_MSG" -
  th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN" ',"timeout":1000'
  th_check "$p-b31-timeout" 0 - -
  th_repeat 5000
  th_json_str "bash \"$TH_ENTRY\" session end --run $TH_RUN"
  th_input Bash "{\"command\":\"$TH_JSON\",\"description\":\"$TH_TEXT\"}"
  th_check "$p-b31-beyond-4k" 2 "$TH_SEAL_MSG" -
  # 先頭 4 KB の中で骨組みが閉じ、4 KB の外に 2 つ目の tool_input がある B31 も止める（4 KB の条件だけが止める形）。空白だけなら通す
  th_pad_input Bash "bash \"$TH_ENTRY\" session end --run $TH_RUN" 100
  th_check "$p-b31-padded-short" 0 - -
  th_pad_input Bash "bash \"$TH_ENTRY\" session end --run $TH_RUN" 5000 ',"tool_input":{"command":"ls"}'
  th_check "$p-b31-padded" 2 "$TH_SEAL_MSG" -
  # L-1（LD-131 の補い）: "agent_id" の鍵の形がある入力（診断区間を終えた後も動くサブエージェントの呼び出し）は、上で通す形でも道具によらず
  # 封印の 2 行で止める（範囲の理由文は出さない）
  th_agent_input Read '{"file_path":"C:/x/a.txt"}'
  th_check "$p-agent-read" 2 "$TH_SEAL_MSG" -
  th_result "$p-agent-read-no-scope-text" "$([[ $TH_ERR != *'サブエージェントの読み取り'* ]] || printf ' 封印のモードで範囲の理由文が出た')"
  th_agent_input Grep '{"pattern":"x","path":"C:/src"}'
  th_check "$p-agent-grep" 2 "$TH_SEAL_MSG" -
  th_agent_input Glob '{"pattern":"**/*.{js,ts}"}'
  th_check "$p-agent-glob" 2 "$TH_SEAL_MSG" -
  th_agent_input ToolSearch '{"query":"x"}'
  th_check "$p-agent-toolsearch" 2 "$TH_SEAL_MSG" -
  th_agent_input TaskStop '{"task_id":"x"}'
  th_check "$p-agent-taskstop" 2 "$TH_SEAL_MSG" -
  th_agent_input SubagentHandback '{"message":"m"}'
  th_check "$p-agent-handback" 2 "$TH_SEAL_MSG" -
  th_agent_input mcp__ccd_turn__update_plan '{"items":[]}'
  th_check "$p-agent-progress" 2 "$TH_SEAL_MSG" -
  th_agent_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d"}],"multiSelect":false}]}'
  th_check "$p-agent-ask" 2 "$TH_SEAL_MSG" -
  th_json_str "bash \"$TH_ENTRY\" session end --run $TH_RUN"
  th_agent_input Bash "{\"command\":\"$TH_JSON\",\"description\":\"d\"}"
  th_check "$p-agent-b31" 2 "$TH_SEAL_MSG" -
  # 鍵の形は空白を挟んでも当たる。入れ子の鍵も止める（Node.js の段は最上位か入れ子かを見ない。止めすぎ）
  th_agent_input Read '{"file_path":"C:/x/a.txt"}' x '"agent_id" : '
  th_check "$p-agent-key-spaces" 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"C:/x/a.txt","agent_id":"a1"}'
  th_check "$p-agent-key-nested" 2 "$TH_SEAL_MSG" -
  # 値の文字列の中の綴り（JSON では \" で逃がされる）は鍵でない（メインのモデルの呼び出しとして通す）
  th_json_str '"agent_id":"a1"'
  th_input Grep "{\"pattern\":\"$TH_JSON\",\"path\":\"C:/src\"}"
  th_check "$p-agent-value-mention" 0 - -
  # 入力の全体が先頭 4 KB に収まらない呼び出しは、鍵の有無を確かめられないので止める（止めすぎ。4 KB に収まるものは通す）
  th_repeat 5000
  th_input ToolSearch "{\"query\":\"$TH_TEXT\"}"
  th_check "$p-toolsearch-beyond-4k" 2 "$TH_SEAL_MSG" -
  th_repeat 3000
  th_input ToolSearch "{\"query\":\"$TH_TEXT\"}"
  th_check "$p-toolsearch-within-4k" 0 - -
}
# 診断区間を終えた後（B31・B32 の後。印は無く封印だけがある）。記録した python が無くても Node.js の段だけで決まる
th_make_home
th_write_seal "$TH_RUN"
th_sealed_rows hk-k-closed
th_bash_input 'rm -rf /'
th_check hk-k-closed-nopath 2 "$TH_SEAL_MSG" - PATH=
# 止めの文は 2 行（2 行目は新しいセッションの作り方だけ。封印したセッションは外す対象ではないので、外し方の文書の案内も外す命令も書かない）
th_check hk-k-closed-two-lines-run 2 "$TH_SEAL_MSG" -
th_result hk-k-closed-two-lines "$([ "$TH_ERR" = "anaguma: $TH_SEAL_MSG"$'\n'"$TH_NEW_SESSION_LINE"$'\n' ] || printf ' 止めの文が 2 行の形でない（%s）' "${TH_ERR:0:300}")"
th_result hk-k-closed-no-command "$([[ $TH_ERR == *release* || $TH_ERR == *seal.sh* || $TH_ERR == *incident.md* || $TH_ERR == *外し方* ]] && printf ' 止めの文に外す命令か外し方の案内がある')"
th_input Read '{"file_path":"x"}'
th_check hk-k-closed-read-nopath 0 - - PATH=
# ランチャーが Node.js を見つけられないとき（PATH が空）は、守りは道具によらず止め、ほかのフックは何もしない（封印は残る）
TH_RUNNER=launch
th_check hk-k-closed-no-node-read 2 'NODE_MISSING' - PATH=
TH_CMD=$TH_CMD_END
printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
th_check hk-k-closed-no-node-end 0 - - PATH=
th_note hk-k-closed-no-node-end-reason NODE_MISSING
th_result hk-k-closed-no-node-kept "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 封印が無くなった')"
TH_CMD=$TH_CMD_PRE
TH_RUNNER=hook
# rev-impl-tests の Major 3: 封印のモードの B31 の 4 KB の境界（4,095 は通し、4,096・4,097 は止める）と、日本語で埋めた入力（バイトで数える）
th_sized_input Bash "bash \"$TH_ENTRY\" session end --run $TH_RUN" 4095
th_size_ok hk-k-closed-b31-4095-size 4095
th_check hk-k-closed-b31-4095 0 - -
for th_n in 4096 4097; do
  th_sized_input Bash "bash \"$TH_ENTRY\" session end --run $TH_RUN" "$th_n"
  th_size_ok "hk-k-closed-b31-$th_n-size" "$th_n"
  th_check "hk-k-closed-b31-$th_n" 2 "$TH_SEAL_MSG" -
done
th_sized_input Bash "bash \"$TH_ENTRY\" session end --run $TH_RUN" 4600 "$(printf '\343\201\202')"
th_check hk-k-closed-b31-multibyte 2 "$TH_SEAL_MSG" - "LC_ALL=C.UTF-8" "LANG=C.UTF-8"
# 期限切れの診断区間（印はあるが期限を過ぎた）+ 封印 → 封印のモード（B32 も止める）
th_make_home
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))"
th_write_seal "$TH_RUN"
th_sealed_rows hk-k-expired
# 壊れた印 + 封印 → 封印のモード
th_make_home
th_fresh_window
th_write_seal "$TH_RUN"
printf 'not json\n' >"$TH_BASE/control/$TH_SID/window.json"
th_input Edit '{"file_path":"x"}'
th_check hk-k-broken-marker 2 "$TH_SEAL_MSG" -
th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN"
th_check hk-k-broken-marker-b32 2 "$TH_SEAL_MSG" -
# 診断区間の中 + 封印 → 診断区間の中の規則のまま（B32 は通る。封印は診断区間の中では効かない）
th_make_home
th_fresh_window
th_write_seal "$TH_RUN"
th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN"
th_check hk-k-open-b32 0 - -
th_input Read '{"file_path":"x"}'
th_check hk-k-open-read 0 - -
th_input Edit '{"file_path":"x"}'
th_pycheck hk-k-open-edit 2 '常に止めます' deny.edit_family
# 壊れた封印（読めない）→ 封印のモードのまま。B31 も通さない（どの実行の封印か分からない）。Read は通る
th_make_home
mkdir -p -- "$TH_BASE/control/$TH_SID"
printf 'not json\n' >"$TH_BASE/control/$TH_SID/seal.json"
th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_check hk-k-broken-seal-b31 2 "$TH_SEAL_MSG" -
th_input Read '{"file_path":"x"}'
th_check hk-k-broken-seal-read 0 - -
# 別のセッションの封印を写したもの（session_id が違う）→ 封印のモードだが B31 は通さない
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
mkdir -p -- "$TH_BASE/control/$TH_SID"
cp -- "$TH_BASE/control/$TH_SID_OTHER/seal.json" "$TH_BASE/control/$TH_SID/seal.json"
th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_check hk-k-copied-seal-b31 2 "$TH_SEAL_MSG" -
# 封印は別のセッションを止めない（自分には診断区間の外）
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
th_bash_input 'rm -rf /'
th_check hk-k-other-session 0 - -
th_input Edit '{"file_path":"x"}'
th_check hk-k-other-session-edit 0 - -
# SessionEnd で sealed-ended へ移り、SessionStart は同じ session_id の sealed-ended を source によらず戻す（別の session_id には戻さない）
th_session_input() {
  # $1 hook_event_name  $2 足す欄（JSON。先頭の , を含む）  [$3 session_id]
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"x","hook_event_name":"%s"%s}' "${3:-$TH_SID}" "$1" "$2" >"$TH_IN"
}
th_sealed_state() {
  # 封印の置き場所の状態を TH_SEAL_STATE に入れる（control・ended・both・none）
  local c= e=
  [ -f "$TH_BASE/control/$TH_SID/seal.json" ] && c=1
  [ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] && e=1
  if [ -n "$c" ] && [ -n "$e" ]; then
    TH_SEAL_STATE=both
  elif [ -n "$c" ]; then
    TH_SEAL_STATE=control
  elif [ -n "$e" ]; then
    TH_SEAL_STATE=ended
  else
    TH_SEAL_STATE=none
  fi
}
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_session_input SessionEnd ',"reason":"prompt_input_exit"'
th_check hk-k-end 0 - -
th_sealed_state
th_result hk-k-end-moved "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
TH_CMD=$TH_CMD_PRE
th_bash_input 'rm -rf /'
th_check hk-k-after-end-outside 0 - -
TH_CMD=$TH_CMD_START
# 別のセッション（新しい session_id）の SessionStart は、どの source でも戻さない
for th_source in startup clear resume; do
  th_session_input SessionStart ",\"source\":\"$th_source\"" "$TH_SID_OTHER"
  th_check "hk-k-start-$th_source-other-session" 0 - -
  th_sealed_state
  th_result "hk-k-start-$th_source-other-session-kept" "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
done
# 同じ session_id の sealed-ended は、source によらず戻す（startup と clear も。版の更新などで再開がその種類で来ても、封印なしで
# 再開しない）。戻した後は封印で止まり、次の行のために clear でない SessionEnd で移し直す（resume の後は封印のまま次の節へ）
for th_source in startup clear resume; do
  TH_CMD=$TH_CMD_START
  th_session_input SessionStart ",\"source\":\"$th_source\""
  th_check "hk-k-start-$th_source" 0 - -
  th_sealed_state
  th_result "hk-k-start-$th_source-restored" "$([ "$TH_SEAL_STATE" = control ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
  th_result "hk-k-start-$th_source-marked" "$([ -f "$TH_BASE/control/$TH_SID/resumed" ] || printf ' 再開した印が無い')"
  TH_CMD=$TH_CMD_PRE
  th_bash_input 'rm -rf /'
  th_check "hk-k-after-$th_source-sealed" 2 "$TH_SEAL_MSG" -
  [ "$th_source" = resume ] && break
  TH_CMD=$TH_CMD_END
  th_session_input SessionEnd ',"reason":"other"'
  th_check "hk-k-start-$th_source-end" 0 - -
  th_sealed_state
  th_result "hk-k-start-$th_source-moved-again" "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
done
# LD-92 の (1): startup・clear のほか（compact・未知の値・空・欠落）は戻す側に倒す
for th_row in 'compact:,"source":"compact"' 'continue:,"source":"continue"' 'empty:,"source":""' 'missing:'; do
  th_name=${th_row%%:*}
  TH_CMD=$TH_CMD_END
  th_session_input SessionEnd ',"reason":"other"'
  th_check "hk-k-restore-$th_name-end" 0 - -
  TH_CMD=$TH_CMD_START
  th_session_input SessionStart "${th_row#*:}"
  th_check "hk-k-restore-$th_name" 0 - -
  th_sealed_state
  th_result "hk-k-restore-$th_name-sealed" "$([ "$TH_SEAL_STATE" = control ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
done
TH_CMD=$TH_CMD_PRE
# LD-98 の (6): start で封印を戻せなかったとき（control/{sid} がフォルダでない）は、SessionStart の標準出力に systemMessage の
# 1 行を出して利用者に知らせる（解除の方法・命令は書かない）。終了コードは 0
th_make_home
mkdir -p -- "$TH_BASE/sealed-ended" "$TH_BASE/control"
printf '{"created_at":"2026-11-23T00:00:00.000Z","run_id":"%s","schema":"bb.seal/1","session_id":"%s"}\n' "$TH_RUN" "$TH_SID" >"$TH_BASE/sealed-ended/$TH_SID.json"
printf 'x\n' >"$TH_BASE/control/$TH_SID"
TH_CMD=$TH_CMD_START
th_session_input SessionStart ',"source":"resume"'
th_exec
TH_LINE=
IFS= read -r TH_LINE <"$TH_OUT_FILE"
th_result hk-k-start-failed-message "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"anaguma: '*'新しいセッションで行ってください"}' ]] && [[ $TH_LINE != *seal.json* ]] || printf ' 出力が違う（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
th_result hk-k-start-failed-kept "$([ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] || printf ' 封印の記録が消えた')"
TH_CMD=$TH_CMD_PRE
# LD-98 の (2)・LD-100 の (3): session_id を使えず（取れない・「.」で始まる・入れ子だけ）、別のセッションの封印だけがあるときも
# 止める（どのセッションの記録かを決められないので止める側。封印が無く診断区間の印・pending だけのときは S の節）。取れれば従来どおり。
# PostToolUse の段は止めない
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}'
th_check hk-k-no-sid-sealed 2 'session_id を使えず' -
th_check hk-k-no-sid-sealed-second-line 2 "$TH_NEW_SESSION_LINE" -
th_input Bash '{"command":"x"}' '.hidden'
th_check hk-k-dot-sid-sealed 2 'session_id を使えず' -
th_raw '{"tool_name":"Bash","tool_input":{"command":"x","session_id":"'"$TH_SID"'"}}'
th_check hk-k-nested-sid-sealed 2 'session_id を使えず' -
# 先頭の鍵は記録の無いセッション、後の鍵は封印のあるセッション（JSON として読むと後の鍵）
th_raw '{"session_id":"'"$TH_SID"'","tool_name":"Bash","session_id":"'"$TH_SID_OTHER"'","tool_input":{"command":"rm -rf /"}}'
th_check hk-k-two-sids-sealed 2 'session_id を使えず' -
th_bash_input 'rm -rf /'
th_check hk-k-other-sealed-own-free 0 - -
th_fresh_window "" "$TH_SID_OTHER"
TH_CMD=$TH_CMD_POST
th_raw '{"tool_name":"AskUserQuestion","hook_event_name":"PostToolUse","tool_input":{"questions":[]}}'
th_check hk-k-no-sid-post 0 'session_id を取り出せません' -
TH_CMD=$TH_CMD_PRE
# LD-92 の (3): フォルダの封印・壊れたリンクの封印も封印として守りが起きる（封印のモードで止める）
th_make_home
mkdir -p -- "$TH_BASE/control/$TH_SID/seal.json"
th_bash_input 'rm -rf /'
th_check hk-k-seal-dir 2 "$TH_SEAL_MSG" -
th_input Read '{"file_path":"x"}'
th_check hk-k-seal-dir-read 0 - -
rmdir -- "$TH_BASE/control/$TH_SID/seal.json"
if MSYS=winsymlinks:nativestrict ln -s -- "$TH_TMP/no-such-seal" "$TH_BASE/control/$TH_SID/seal.json" 2>/dev/null && [ -L "$TH_BASE/control/$TH_SID/seal.json" ]; then
  # 入力は封印のモードで止まる Bash にする（直前の行の Read は封印のモードでも通る）
  th_bash_input 'rm -rf /'
  th_check hk-k-seal-broken-link 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"x"}'
  th_check hk-k-seal-broken-link-read 0 - -
  rm -f -- "$TH_BASE/control/$TH_SID/seal.json"
else
  # Windows で権限が無いときはシンボリックリンクを作れない（Linux・macOS の selftest で確かめる）
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-k-seal-broken-link: この環境では壊れたシンボリックリンクを作れない\n'
fi
# LD-132: /clear の後の新しいセッションへの封印の持ち越し。診断区間か封印のあるセッションの SessionEnd（reason が clear）と、同じ作業フォルダで
# 時間の内に始まる新しいセッションの SessionStart（source が clear）を、どちらの順でも結ぶ。持ち越した封印は今の封印のモードと同じに効く。
# LD-132 の補い: 持ち越す end は自分の封印を control に残し（M-1 の (a)）、ended の記録は時間切れまで残す（M-1 の (b)・L-2）。診断区間の印も封印も
# 無いセッションのサブエージェントの呼び出しと 4 KB を超える入力は、同じ作業フォルダで時間の内の ended の記録で止める（deny.clear_handoff）。
# LD-132 の補い 4（I-a）: 作業フォルダの鍵か、プロジェクトの鍵（transcript_path の会話の記録のフォルダの名前）のどちらかが同じなら結ぶ。入力の
# transcript_path は、既定で cwd から作ったプロジェクトの下の会話の記録（作業フォルダが違えばプロジェクトも違う形）
th_clear_project() {
  # $1 cwd の値（JSON の文字列の中身）→ TH_PROJ。LD-132 の補い 4（I-a）: Claude Code と同じく、英数字のほかを - にした会話の記録のフォルダの名前
  # （プロジェクトの鍵）
  TH_PROJ=${1//[!A-Za-z0-9]/-}
}
th_clear_transcript() {
  # $1 session_id  $2 プロジェクトの鍵  [$3 agent_id（あればサブエージェントの記録の形 <名前>/<sid>/subagents/agent-<id>.jsonl）]
  # → TH_TRANSCRIPT（会話の記録のパス。JSON の文字列の中身）
  if [ -n "${3:-}" ]; then
    TH_TRANSCRIPT="/home/u/.claude/projects/$2/$1/subagents/agent-$3.jsonl"
  else
    TH_TRANSCRIPT="/home/u/.claude/projects/$2/$1.jsonl"
  fi
}
th_clear_input() {
  # $1 hook_event_name  $2 session_id  $3 cwd の値（JSON の文字列の中身）  $4 足す欄（先頭の , を含む）  [$5 プロジェクトの鍵（既定は cwd から
  # 作る）]
  local proj=${5:-}
  if [ -z "$proj" ]; then
    th_clear_project "$3"
    proj=$TH_PROJ
  fi
  th_clear_transcript "$2" "$proj"
  printf '{"session_id":"%s","transcript_path":"%s","cwd":"%s","hook_event_name":"%s"%s}' "$2" "$TH_TRANSCRIPT" "$3" "$1" "$4" >"$TH_IN"
}
th_clear_pre() {
  # $1 session_id  $2 cwd の値（JSON の文字列の中身）  [$3 足す最上位の欄（先頭の , を含む。サブエージェントの印）]  [$4 tool_name]
  # [$5 tool_input（JSON）]  [$6 プロジェクトの鍵（既定は cwd から作る）]  [$7 sub ならサブエージェントの記録の形の transcript_path]
  # → TH_IN（PreToolUse）
  local input=${5:-} proj=${6:-} agent=
  [ -n "$input" ] || input='{"file_path":"C:/x/a.txt"}'
  if [ -z "$proj" ]; then
    th_clear_project "$2"
    proj=$TH_PROJ
  fi
  [ "${7:-}" = sub ] && agent=ae4ccda1121407e68
  th_clear_transcript "$1" "$proj" "$agent"
  printf '{"session_id":"%s","transcript_path":"%s","cwd":"%s","permission_mode":"default"%s,"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"tool_use_id":"toolu_test"}' \
    "$1" "$TH_TRANSCRIPT" "$2" "${3:-}" "${4:-Read}" "$input" >"$TH_IN"
}
TH_NEW_SID='8676ca15-0000-4000-8000-000000000002'
TH_NEW_SID2='8676ca15-0000-4000-8000-000000000003'
TH_CLEAR_MSG='直前の /clear の前のセッションで診断区間か封印があったため'
TH_CLEAR_DENY_MSG='同じ作業フォルダで、診断区間か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）'
TH_AGENT_KEYS=',"agent_id":"ae4ccda1121407e68","agent_type":"bbv-bg2:slow-reader"'
mkdir -p -- "$TH_TMP/clear-a" "$TH_TMP/clear-b"
th_native "$TH_TMP/clear-a"
TH_CLEAR_A=$TH_NATIVE
th_native "$TH_TMP/clear-b"
TH_CLEAR_B=$TH_NATIVE
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-end 0 - -
# M-1 の (a): 持ち越す end は自分の封印を control に残す（sealed-ended へ移さない）
th_result hk-k-clear-end-record "$([ -f "$TH_BASE/clear-handoff/ended/$TH_SID.json" ] && [ -f "$TH_BASE/control/$TH_SID/seal.json" ] && [ ! -e "$TH_BASE/sealed-ended/$TH_SID.json" ] || printf ' 持ち越しの記録が無いか、終わったセッションの封印を移した')"
# M-1 の (b): 持ち越しの封印ができる前（新しいセッションの SessionStart の前）の呼び出し。同じ作業フォルダのサブエージェントの呼び出しと
# 4 KB を超える入力は止め、メインのモデルの呼び出しと別の作業フォルダは通す
TH_CMD=$TH_CMD_PRE
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A" "$TH_AGENT_KEYS"
th_check hk-k-clear-gap-agent 2 "$TH_CLEAR_DENY_MSG" -
th_check hk-k-clear-gap-agent-second-line 2 "$TH_NEW_SESSION_LINE" -
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A"
th_check hk-k-clear-gap-main 0 - -
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A" '' Bash '{"command":"ls"}'
th_check hk-k-clear-gap-main-bash 0 - -
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_B" "$TH_AGENT_KEYS"
th_check hk-k-clear-gap-other-cwd 0 - -
th_repeat 5000
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A" '' ToolSearch "{\"query\":\"$TH_TEXT\"}"
th_check hk-k-clear-gap-beyond-4k 2 "$TH_CLEAR_DENY_MSG" -
# 古い session_id で来る呼び出しは封印のまま（M-1 の (a)）
th_clear_pre "$TH_SID" "$TH_CLEAR_A" "$TH_AGENT_KEYS"
th_check hk-k-clear-old-sid-agent 2 "$TH_SEAL_MSG" -
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_A" ',"source":"clear"'
th_exec
TH_LINE=
IFS= read -r TH_LINE <"$TH_OUT_FILE"
th_result hk-k-clear-start-carried "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"anaguma: '*"$TH_CLEAR_MSG"*'新しいセッション（新しい会話）で作業してください"}' ]] && [[ $TH_LINE != *seal.json* ]] && [ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 持ち越していない（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
# I-5: 持ち越した封印には前の session_id（carried_from）が入る
th_result hk-k-clear-carried-run "$([[ "$(cat -- "$TH_BASE/control/$TH_NEW_SID/seal.json" 2>/dev/null)" == *"\"carried_from\":\"$TH_SID\""*"\"run_id\":\"$TH_RUN\""*"\"session_id\":\"$TH_NEW_SID\""* ]] || printf ' 持ち越した封印の形が違う')"
# ended の記録は結んでも残り（時間切れまで）、結んだ新しいセッションの started の記録は消える
th_result hk-k-clear-records-used "$([ -f "$TH_BASE/clear-handoff/ended/$TH_SID.json" ] && [ ! -e "$TH_BASE/clear-handoff/started/$TH_NEW_SID.json" ] || printf ' ended の記録が消えたか、使った started の記録が残った')"
TH_CMD=$TH_CMD_PRE
th_input Bash '{"command":"rm -rf /"}' "$TH_NEW_SID"
th_check hk-k-clear-carried-bash 2 "$TH_SEAL_MSG" -
th_raw '{"session_id":"'"$TH_NEW_SID"'","transcript_path":"t.jsonl","cwd":"x","permission_mode":"default","agent_id":"ae4ccda1121407e68","agent_type":"bbv-bg2:slow-reader","hook_event_name":"PreToolUse","tool_name":"Read","tool_input":{"file_path":"C:/x/a.txt"},"tool_use_id":"toolu_test"}'
th_check hk-k-clear-carried-agent-read 2 "$TH_SEAL_MSG" -
th_input Read '{"file_path":"C:/x/a.txt"}' "$TH_NEW_SID"
th_check hk-k-clear-carried-main-read 0 - -
# I-1: 持ち越した実行の B31 は新しいセッションからも通る（前の実行を終える経路。bb.sh が実行を確かめる）
th_json_str "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_input Bash "{\"command\":\"$TH_JSON\",\"description\":\"d\"}" "$TH_NEW_SID"
th_check hk-k-clear-carried-b31 0 - -
# L-2: ended の記録は時間切れまで残るので、同じ作業フォルダで時間の内に始まる 2 つ目の新しいセッションも封印する
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID2" "$TH_CLEAR_A" ',"source":"clear"'
th_exec
th_result hk-k-clear-second-new-session "$([ "$TH_RC" = 0 ] && [ -f "$TH_BASE/control/$TH_NEW_SID2/seal.json" ] || printf ' 2 つ目の新しいセッションを封印していない（終了コード %s）' "$TH_RC")"
# M-1 の (a): 後継の end（clear でない）が、自分の封印と前のセッション（carried_from）の封印を sealed-ended へ移す
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_NEW_SID" "$TH_CLEAR_A" ',"reason":"prompt_input_exit"'
th_check hk-k-clear-successor-end 0 - -
th_result hk-k-clear-successor-end-released "$([ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] && [ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] && [ -f "$TH_BASE/sealed-ended/$TH_NEW_SID.json" ] || printf ' 前のセッションの封印を移していない')"
TH_CMD=$TH_CMD_PRE
# 逆の順（SessionStart が先）: 新しいセッションは記録を残して始まり（知らせは出せない）、後から来た SessionEnd が封印を持ち越す
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_A" ',"source":"clear"'
th_check hk-k-clear-start-first 0 - -
th_result hk-k-clear-start-first-waiting "$([ ! -e "$TH_BASE/control/$TH_NEW_SID/seal.json" ] && [ -f "$TH_BASE/clear-handoff/started/$TH_NEW_SID.json" ] || printf ' 先に始まった新しいセッションの記録が違う')"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-end-second 0 - -
th_result hk-k-clear-end-second-carried "$([ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] && [ ! -e "$TH_BASE/clear-handoff/started/$TH_NEW_SID.json" ] && [ -f "$TH_BASE/clear-handoff/ended/$TH_SID.json" ] && [ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 後から来た SessionEnd が持ち越していないか、記録と封印の扱いが違う')"
# L-1 の (2): session_id を決められない SessionEnd（鍵が無い）で reason が clear なら、control に封印があれば「分からない」の ended の記録を書く
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
TH_CMD=$TH_CMD_END
th_raw '{"transcript_path":"t.jsonl","cwd":"'"$TH_CLEAR_A"'","hook_event_name":"SessionEnd","reason":"clear"}'
th_check hk-k-clear-unknown-end 0 - -
th_result hk-k-clear-unknown-end-record "$(set -- "$TH_BASE"/clear-handoff/ended/+unknown.*.json; [ "$#" = 1 ] && [ -f "$1" ] || printf ' 「分からない」の記録が無い')"
TH_CMD=$TH_CMD_PRE
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A" "$TH_AGENT_KEYS"
th_check hk-k-clear-unknown-gap-agent 2 "$TH_CLEAR_DENY_MSG" -
# 走査では、時間の 2 倍（120 秒）より古い、読める通常のファイルの記録を消し（メインのモデルの呼び出しでも）、読めない記録（フォルダ）は
# 消さずに結ぶ（どの作業フォルダでも止める）。PATH が空（date が無い）ときも、記録だけで止める（消さない）
th_make_home
mkdir -p -- "$TH_BASE/clear-handoff/ended/rec-dir.json"
printf '{"cwd_key":"Z:/x15-nowhere","epoch":1,"schema":"bb.clear-ended/1","session_id":null}\n' >"$TH_BASE/clear-handoff/ended/old.json"
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_A"
th_check hk-k-clear-old-removed 0 - -
th_result hk-k-clear-old-removed-files "$([ ! -e "$TH_BASE/clear-handoff/ended/old.json" ] && [ -d "$TH_BASE/clear-handoff/ended/rec-dir.json" ] || printf ' 古い記録が残ったか、読めない記録を消した')"
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_B" "$TH_AGENT_KEYS"
th_check hk-k-clear-broken-record-agent 2 "$TH_CLEAR_DENY_MSG" -
# LD-132 の補い 2 の N-2: フックの Node.js の処理は外部の命令を起こさないので、作業ディレクトリに置いた date・rm などを動かさない。ランチャーは、PATH の
# 空と相対の項目を除いてから node を探す（守りの判定も記録の片づけも、偽の node でなく本物で動く）。作業ディレクトリに偽の命令を置き、PATH が空の
# ときと先頭に空の項目があるときに、偽の命令が動かないことと、古い記録を消すこと・持ち越すことを確かめる
mkdir -p -- "$TH_TMP/evil"
for th_c in date rm mkdir mv cat sha256sum shasum cygpath node node.exe; do
  printf '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexit 0\n' "$th_c" "$TH_TMP/evil-ran" >"$TH_TMP/evil/$th_c"
  chmod +x "$TH_TMP/evil/$th_c" 2>/dev/null
done
th_evil_ran() {
  # 作業ディレクトリの偽の命令が動いていれば、その名前を並べる（th_result の失敗の文）
  [ -e "$TH_TMP/evil-ran" ] && printf ' 作業ディレクトリの命令が動いた（%s）' "$(tr '\n' ' ' <"$TH_TMP/evil-ran")"
}
TH_RUN_CWD_SAVED=$TH_RUN_CWD
TH_RUN_CWD="$TH_TMP/evil"
printf '{"cwd_key":"Z:/x15-nowhere","epoch":1,"schema":"bb.clear-ended/1","session_id":null}\n' >"$TH_BASE/clear-handoff/ended/old2.json"
th_check hk-k-clear-broken-record-agent-nopath 2 "$TH_CLEAR_DENY_MSG" - PATH=
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_B"
th_check hk-k-clear-broken-record-main-nopath 0 - - PATH=
th_result hk-k-clear-broken-record-kept "$([ -d "$TH_BASE/clear-handoff/ended/rec-dir.json" ] && [ ! -e "$TH_BASE/clear-handoff/ended/old2.json" ] || printf ' 読めない記録を消したか、PATH が空のときに古い記録を消していない')"
th_result hk-k-clear-nopath-cwd-not-run "$(th_evil_ran)"
printf '{"cwd_key":"Z:/x15-nowhere","epoch":1,"schema":"bb.clear-ended/1","session_id":null}\n' >"$TH_BASE/clear-handoff/ended/old2.json"
TH_RUNNER=launch
th_check hk-k-clear-path-empty-item-main 0 - - "PATH=:$PATH"
th_result hk-k-clear-path-empty-item-removed "$([ ! -e "$TH_BASE/clear-handoff/ended/old2.json" ] || printf ' 古い記録を消していない')"
th_result hk-k-clear-path-empty-item-not-run "$(th_evil_ran)"
# 持ち越す SessionEnd と /clear の後の SessionStart も、作業ディレクトリの命令を動かさない
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-path-seal-end 0 - - "PATH=:$PATH"
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_A" ',"source":"clear"'
th_exec "PATH=:$PATH"
th_result hk-k-clear-path-seal-start "$([ "$TH_RC" = 0 ] && [ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 持ち越していない（終了コード %s）' "$TH_RC")$(th_evil_ran)"
TH_CMD=$TH_CMD_PRE
TH_RUNNER=hook
TH_RUN_CWD=$TH_RUN_CWD_SAVED
# LD-132 の補い 2 の N-1: 再開した前のセッション（SessionStart の resume が「再開した印」を置く）の封印は、後継（carried_from がそのセッション）の
# 終わりでも移さない。前のセッション自身の終わりが封印を移し、印を外す
TH_CMD=$TH_CMD_START
th_session_input SessionStart ',"source":"resume"'
th_check hk-k-clear-resume-old 0 - -
th_result hk-k-clear-resume-old-marked "$([ -f "$TH_BASE/control/$TH_SID/resumed" ] || printf ' 再開した印が無い')"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_NEW_SID" "$TH_CLEAR_A" ',"reason":"prompt_input_exit"'
th_check hk-k-clear-resume-successor-end 0 - -
th_result hk-k-clear-resume-old-kept "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] && [ ! -e "$TH_BASE/sealed-ended/$TH_SID.json" ] || printf ' 再開した前のセッションの封印を移した')"
TH_CMD=$TH_CMD_PRE
th_bash_input 'rm -rf /'
th_check hk-k-clear-resume-old-sealed 2 "$TH_SEAL_MSG" -
TH_CMD=$TH_CMD_END
th_session_input SessionEnd ',"reason":"prompt_input_exit"'
th_check hk-k-clear-resume-old-end 0 - -
th_result hk-k-clear-resume-old-end-moved "$([ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] && [ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] && [ ! -e "$TH_BASE/control/$TH_SID/resumed" ] || printf ' 封印を移していないか、印を外していない')"
TH_CMD=$TH_CMD_PRE
# 別の作業フォルダの /clear と、封印も診断区間も無いセッションの /clear は持ち越さない
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-other-cwd-end 0 - -
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_B" ',"source":"clear"'
th_check hk-k-clear-other-cwd 0 - -
th_result hk-k-clear-other-cwd-free "$([ ! -e "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 別の作業フォルダの新しいセッションに持ち越した')"
# LD-132 の補い 4（I-a）: cd の後の /clear。SessionEnd の cwd は移った先（sub）、SessionStart の cwd は元のフォルダで、作業フォルダの鍵では
# 結べない。会話の記録のフォルダ（transcript_path の最後の projects の次の名前。プロジェクトの鍵）が同じなら結ぶ（新しいセッションの
# transcript_path は Windows の \ の綴り）。PreToolUse も同じ規則で、cwd の違う同じプロジェクトのサブエージェントの呼び出し（サブエージェントの
# 記録の形の transcript_path）を止め、作業フォルダもプロジェクトも違う呼び出しは止めない。transcript_path の無い呼び出しは結ぶ（止める側）
mkdir -p -- "$TH_TMP/clear-a/sub"
th_clear_project "$TH_CLEAR_A"
TH_PROJ_A=$TH_PROJ
th_clear_project "$TH_CLEAR_B"
TH_PROJ_B=$TH_PROJ
th_make_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A/sub" ',"reason":"clear"' "$TH_PROJ_A"
th_check hk-k-clear-cd-end 0 - -
th_result hk-k-clear-cd-end-record "$([[ "$(cat -- "$TH_BASE/clear-handoff/ended/$TH_SID.json" 2>/dev/null)" == *"\"project_key\":\"$TH_PROJ_A\""* ]] || printf ' 持ち越しの記録にプロジェクトの鍵が無い')"
TH_CMD=$TH_CMD_PRE
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_B" "$TH_AGENT_KEYS" '' '' "$TH_PROJ_A" sub
th_check hk-k-clear-cd-gap-agent 2 "$TH_CLEAR_DENY_MSG" -
th_clear_pre "$TH_NEW_SID" "$TH_CLEAR_B" "$TH_AGENT_KEYS" '' '' "$TH_PROJ_B" sub
th_check hk-k-clear-cd-gap-other 0 - -
th_raw '{"session_id":"'"$TH_NEW_SID"'","cwd":"'"$TH_CLEAR_B"'","permission_mode":"default"'"$TH_AGENT_KEYS"',"hook_event_name":"PreToolUse","tool_name":"Read","tool_input":{"file_path":"C:/x/a.txt"},"tool_use_id":"toolu_test"}'
th_check hk-k-clear-cd-gap-no-transcript 2 "$TH_CLEAR_DENY_MSG" -
TH_CMD=$TH_CMD_START
th_backslashes "/Users/u/.claude/projects/$TH_PROJ_A/$TH_NEW_SID.jsonl"
th_json_str "C:$TH_TEXT"
th_raw '{"session_id":"'"$TH_NEW_SID"'","transcript_path":"'"$TH_JSON"'","cwd":"'"$TH_CLEAR_A"'","hook_event_name":"SessionStart","source":"clear"}'
th_exec
TH_LINE=
IFS= read -r TH_LINE <"$TH_OUT_FILE"
th_result hk-k-clear-cd-start-carried "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"anaguma: '*"$TH_CLEAR_MSG"* ]] && [ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' cd の後の /clear で持ち越していない（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
TH_CMD=$TH_CMD_PRE
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-no-seal-end 0 - -
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_A" ',"source":"clear"'
th_check hk-k-clear-no-seal 0 - -
th_result hk-k-clear-no-seal-free "$([ ! -e "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 封印も診断区間も無いセッションの /clear で持ち越した')"
TH_CMD=$TH_CMD_PRE
# 記録が無ければ SessionEnd・SessionStart は何もしない（登録の目印が無い。PATH が空でも 0・出力なし）
th_make_home
TH_CMD=$TH_CMD_END
th_session_input SessionEnd ',"reason":"other"'
th_check hk-k-end-no-record 0 - - PATH=
TH_CMD=$TH_CMD_START
th_session_input SessionStart ',"source":"resume"'
th_check hk-k-start-no-record 0 - - PATH=
TH_CMD=$TH_CMD_PRE
th_result hk-k-no-record-nofiles "$([ -e "$TH_BASE" ] && printf ' 記録が無いのに状態のフォルダができた')"

# ======== P: AskUserQuestion の回答の記録（LD-86 の (1)。PostToolUse。診断区間の中にあるときだけ。常に 0）========
TH_ASK_Q='[{"question":"この宛先で実施しますか","header":"承認","options":[{"label":"実施する","description":"d"},{"label":"実施しない","description":"d"}],"multiSelect":false}]'
TH_ASK_A='{"この宛先で実施しますか":"実施する"}'
th_post_input() {
  # $1 tool_input（JSON）  [$2 足す欄（先頭の , を含む）]  [$3 tool_use_id]
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"x","permission_mode":"default","hook_event_name":"PostToolUse","tool_name":"AskUserQuestion","tool_input":%s%s,"tool_use_id":"%s"}' \
    "$TH_SID" "$1" "${2:-}" "${3:-toolu_post}" >"$TH_IN"
}
th_answer_file() {
  # $1 tool_use_id。記録があれば中身を TH_ANSWER に入れる
  TH_ANSWER=
  [ -f "$TH_BASE/control/$TH_SID/answers/$1.json" ] && IFS= read -r -d '' TH_ANSWER <"$TH_BASE/control/$TH_SID/answers/$1.json"
  return 0
}
th_ask_pre() {
  # LD-95 の (2): 同じ tool_use_id の PreToolUse（診断区間の中の判定。通せば hook.jsonl に allow.ask が残り、記録のフックが記録できる）
  # $1 tool_use_id  $2 行の ID  [$3 tool_input（既定は TH_ASK_Q の問だけ）]  [$4 期待の終了コード]  [$5 期待の符号]
  local saved=$TH_CMD input=${3:-}
  [ -n "$input" ] || input="{\"questions\":$TH_ASK_Q}"
  TH_CMD=$TH_CMD_PRE
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"x","permission_mode":"default","hook_event_name":"PreToolUse","tool_name":"AskUserQuestion","tool_input":%s,"tool_use_id":"%s"}' \
    "$TH_SID" "$input" "$1" >"$TH_IN"
  th_pycheck "$2" "${4:-0}" '' "${5:-allow.ask}"
  TH_CMD=$saved
}
TH_CMD=$TH_CMD_POST
th_make_home
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post1
th_check hk-p-no-window 0 - -
th_answer_file toolu_post1
th_result hk-p-no-window-record "$([ -z "$TH_ANSWER" ] || printf ' 診断区間が無いのに記録ができた')"
th_check hk-p-no-window-nopath 0 - - PATH=
# ほかのセッションの診断区間だけがある → 自分の印が無いので記録しない
th_fresh_window "" "$TH_SID_OTHER"
th_check hk-p-other-session 0 - -
th_answer_file toolu_post1
th_result hk-p-other-session-record "$([ -z "$TH_ANSWER" ] || printf ' ほかのセッションの診断区間で記録ができた')"
# 診断区間の中にある → 記録する（問の正規形の SHA-256 と label だけ。問の本文は残さない）
th_make_home
th_fresh_window
# LD-95 の (2): 同じ tool_use_id の PreToolUse の allow.ask が無ければ記録しない（打ち切られた・素通りした・止めた呼び出し）
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post0
th_pycheck hk-p-no-pre 0 - post.no_pre
th_answer_file toolu_post0
th_result hk-p-no-pre-record "$([ -z "$TH_ANSWER" ] || printf ' PreToolUse の allow.ask が無いのに記録ができた')"
th_ask_pre toolu_post9 hk-p-pre-denied "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" 2 deny.ask_answers
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post9
th_pycheck hk-p-pre-denied-post 0 - post.no_pre
th_answer_file toolu_post9
th_result hk-p-pre-denied-record "$([ -z "$TH_ANSWER" ] || printf ' PreToolUse が止めた呼び出しで記録ができた')"
th_ask_pre toolu_post1 hk-p-pre1
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post1
th_pycheck hk-p-recorded 0 - post.recorded
th_answer_file toolu_post1
if th_has_python; then
  th_result hk-p-recorded-file "$([[ $TH_ANSWER == *'"schema":"bb.answer-record/1"'* && $TH_ANSWER == *'"source":"tool_input.answers"'* && $TH_ANSWER == *'"labels":["実施する"]'* ]] || printf ' 記録の形が違う（%s）' "${TH_ANSWER:0:200}")"
  th_result hk-p-recorded-no-text "$([[ $TH_ANSWER != *'この宛先で実施しますか'* ]] || printf ' 記録に問の本文が残った')"
fi
# 同じ tool_use_id の 2 回目は書き換えない
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":{\"この宛先で実施しますか\":\"実施しない\"}}" '' toolu_post1
th_pycheck hk-p-duplicate 0 - post.duplicate
th_answer_file toolu_post1
if th_has_python; then
  th_result hk-p-duplicate-kept "$([[ $TH_ANSWER == *'"labels":["実施する"]'* ]] || printf ' 2 回目で記録が書き換わった')"
fi
# 入力に answers が無ければ tool_response から取る。どちらにも無ければ記録しない
th_ask_pre toolu_post2 hk-p-pre2
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" toolu_post2
th_pycheck hk-p-tool-response 0 - post.recorded
th_answer_file toolu_post2
if th_has_python; then
  th_result hk-p-tool-response-source "$([[ $TH_ANSWER == *'"source":"tool_response"'* ]] || printf ' 出どころが tool_response でない')"
fi
th_ask_pre toolu_post3 hk-p-pre3
th_post_input "{\"questions\":$TH_ASK_Q}" '' toolu_post3
th_pycheck hk-p-no-answers 0 - post.no_answers
th_answer_file toolu_post3
th_result hk-p-no-answers-record "$([ -z "$TH_ANSWER" ] || printf ' 回答が無いのに記録ができた')"
# 自由記入は SHA-256 だけを残す
th_ask_pre toolu_post4 hk-p-pre4
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":{\"この宛先で実施しますか\":\"自由記入の本文\"}}" '' toolu_post4
th_pycheck hk-p-free-text 0 - post.recorded
th_answer_file toolu_post4
if th_has_python; then
  th_result hk-p-free-text-hashed "$([[ $TH_ANSWER == *'"kind":"other"'* && $TH_ANSWER != *'自由記入の本文'* ]] || printf ' 自由記入の扱いが違う')"
fi
# LD-129 の (5): Desktop の Code の面の複数選択の回答は文字列の配列（自由記入が先頭、続いて選んだ label。観測の形）。label と完全
# 一致で照らし、label は発行の順、自由記入は SHA-256 だけを残す
TH_ASK_QM='[{"question":"複数選択の確認です","header":"複数","options":[{"label":"りんご","description":"1"},{"label":"みかん","description":"2"},{"label":"ぶどう","description":"3"}],"multiSelect":true}]'
th_ask_pre toolu_post7 hk-p-pre7 "{\"questions\":$TH_ASK_QM}"
th_post_input "{\"questions\":$TH_ASK_QM,\"answers\":{\"複数選択の確認です\":[\"自由記入の本文\",\"ぶどう\",\"りんご\"]}}" '' toolu_post7
th_pycheck hk-p-desktop-array 0 - post.recorded
th_answer_file toolu_post7
if th_has_python; then
  th_result hk-p-desktop-array-file "$([[ $TH_ANSWER == *'"kind":"other"'* && $TH_ANSWER == *'"labels":["りんご","ぶどう"]'* && $TH_ANSWER != *'自由記入の本文'* ]] || printf ' 配列の回答の記録の形が違う（%s）' "${TH_ANSWER:0:200}")"
fi
# NUL の入り・記録した python を確かめられない・期限切れの診断区間 → 記録しない（止めもしない）
printf '{"session_id":"%s","hook_event_name":"PostToolUse"\0,"tool_name":"AskUserQuestion"}' "$TH_SID" >"$TH_IN"
th_check hk-p-nul 0 - -
th_note hk-p-nul-reason INPUT_INVALID
th_now
th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post5
th_check hk-p-python-missing 0 - -
th_note hk-p-python-missing-reason PYTHON_UNCONFIRMED
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))"
th_check hk-p-expired 0 - -
th_note hk-p-expired-reason WINDOW_MISSING
th_answer_file toolu_post5
th_result hk-p-not-recorded "$([ -z "$TH_ANSWER" ] || printf ' 記録できない診断区間で記録ができた')"
# 封印だけ（診断区間が終わった後）→ PostToolUse の段は診断区間の印が無ければ起動しない
th_make_home
th_write_seal "$TH_RUN"
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post6
th_check hk-p-sealed 0 - - PATH=
th_answer_file toolu_post6
th_result hk-p-sealed-record "$([ -z "$TH_ANSWER" ] || printf ' 封印のモードで記録ができた')"
TH_CMD=$TH_CMD_PRE

# ======== D: 直接の guard.py（--env-flags は canary の記録の env_flags に残る。決まった値の外は X。分かれた形の split も X〔LD-133 の (A)〕）========
th_make_home
if th_has_python; then
  th_write_venv_json "$TH_RUN" "$TH_PY_NATIVE" "$TH_CFG" "$TH_CFG_SUM"
fi
TH_RUNNER=python
th_bash_input "$TH_B02"
for th_arg in '' B E BE zz 'B E' '-p' split; do
  th_canary_reset
  TH_FLAGS=$th_arg
  case $th_arg in
    '' | B | E | BE) th_want=$th_arg ;;
    *) th_want=X ;;
  esac
  th_canary_row "hk-d-flag-${th_arg//[^A-Za-z]/_}" 2 'フックの自己確認です' "\"env_flags\":\"$th_want\""
done
TH_RUNNER=hook
TH_FLAGS=

# ======== H: ホーム（LD-120 の (1)）========
# フックは、ホームを OS のアカウントから求める（共有の部品。環境変数では替わらない。この試験では、台の DRIVE_HOME がその代わり）。bb.sh と
# seal.sh release は、環境変数から同じ規則で決める。両方が違う場所を指すと、フックの canary の記録が bb.sh の基点に無いので、診断は始まらない（F の
# 節の hk-f4-*）
# 規則（LD-120 の補い 3・LD-128 の (1)）: OSTYPE が msys か cygwin のとき、ホームは USERPROFILE だけ（HOME の値は使わない。空か
# フォルダとして無ければ、ホームを確かめられない）。ほかの OSTYPE は HOME のまま（空なら確かめられない）。ホームを確かめられ
# なければ、bb.sh は 13、seal.sh release は何も変えない。Git Bash が空の HOME から作る <作業ディレクトリ>/= は、フォルダとして在っても使わない
th_make_home
th_native "$TH_TMP/homeA"
TH_HA=$TH_NATIVE
th_native "$TH_TMP/homeB"
TH_HB=$TH_NATIVE
th_native "$TH_TMP/home-file"
TH_H_FILE=$TH_NATIVE
th_native "$TH_TMP/nope-home"
TH_H_NOPE=$TH_NATIVE
th_native "$TH_TMP/cwd/="
TH_H_BOGUS=$TH_NATIVE
th_native "$TH_TMP/cwd3/="
TH_H_BOGUS_DIR=$TH_NATIVE
mkdir -p -- "$TH_HA" "$TH_HB" "$TH_H_BOGUS_DIR"
: >"$TH_H_FILE"
# フックの Node.js の部品は、HOME と USERPROFILE を読まない（書くのは、確かめたホームを guard.py に渡す python.mjs の 1 行だけ）
th_result hk-home-not-from-env "$(cd "$TH_PLUGIN" && grep -n 'HOME\b\|USERPROFILE' hooks/run.mjs scripts/hooks/*.mjs | grep -v ':[0-9]*:  process.env.HOME = process.env.USERPROFILE = home$' | grep -v ':[0-9]*: *//' | tr '\n' ' ')"
th_home_probe() {
  # $1 OSTYPE  $2 HOME（「-」は unset）  $3 USERPROFILE（「-」は unset）。seal.sh の seal_home の結果（ホームの綴りか none）を TH_HOME_OUT に入れる
  TH_HOME_OUT=$("$BASH" -c '
    source "$1" --source-only || exit 99
    OSTYPE=$2
    if [ "$3" = - ]; then unset HOME; else HOME=$3; fi
    if [ "$4" = - ]; then unset USERPROFILE; else USERPROFILE=$4; fi
    if seal_home; then printf "%s" "$SEAL_HOME"; else printf none; fi
  ' th-home "$TH_HOOKS/seal.sh" "$1" "$2" "$3")
}
th_home_row() {
  # $1 行の ID  $2 OSTYPE  $3 HOME  $4 USERPROFILE  $5 期待のホーム（none は確かめられない）
  local want=$5
  th_home_probe "$2" "$3" "$4"
  th_result "$1" "$([ "$TH_HOME_OUT" = "$want" ] || printf ' seal.sh の結果が「%s」（期待 %s）' "$TH_HOME_OUT" "$want")"
}
for th_os in msys cygwin; do
  th_home_row "hk-home-$th_os-home" "$th_os" "$TH_HA" "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-home-no-profile" "$th_os" "$TH_HA" - none
  th_home_row "hk-home-$th_os-bogus-dir" "$th_os" "$TH_H_BOGUS_DIR" "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-bogus-dir-no-profile" "$th_os" "$TH_H_BOGUS_DIR" "" none
  th_home_row "hk-home-$th_os-empty" "$th_os" "" "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-bogus" "$th_os" "$TH_H_BOGUS" "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-file" "$th_os" "$TH_H_FILE" "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-unset" "$th_os" - "$TH_HB" "$TH_HB"
  th_home_row "hk-home-$th_os-both-empty" "$th_os" "" "" none
  th_home_row "hk-home-$th_os-profile-missing" "$th_os" "" "$TH_H_NOPE" none
  th_home_row "hk-home-$th_os-profile-unset" "$th_os" "$TH_H_BOGUS" - none
  th_home_row "hk-home-$th_os-both-missing" "$th_os" "$TH_H_NOPE" "$TH_H_NOPE" none
  th_home_row "hk-home-$th_os-profile-file" "$th_os" "" "$TH_H_FILE" none
done
for th_os in linux-gnu darwin23; do
  th_home_row "hk-home-$th_os-home" "$th_os" "$TH_HA" "$TH_HB" "$TH_HA"
  th_home_row "hk-home-$th_os-empty" "$th_os" "" "$TH_HB" none
  th_home_row "hk-home-$th_os-unset" "$th_os" - "$TH_HB" none
  th_home_row "hk-home-$th_os-bogus" "$th_os" "$TH_H_BOGUS" "$TH_HB" "$TH_H_BOGUS"
  th_home_row "hk-home-$th_os-bogus-dir" "$th_os" "$TH_H_BOGUS_DIR" "$TH_HB" "$TH_H_BOGUS_DIR"
  th_home_row "hk-home-$th_os-file" "$th_os" "$TH_H_FILE" "$TH_HB" "$TH_H_FILE"
done
# 実際の起動（この端末の OSTYPE）。フックは、環境の HOME・USERPROFILE によらず、アカウントのホーム（A）だけを使う: PreToolUse は A の印だけで止め、
# SessionEnd は A の封印だけを移す。bb.sh の window close（両方に診断区間の印）は、規則どおりの基点（期待の基点 A・B か、ほか〔確かめられない・
# それ以外のホーム〕）を選ぶ
th_home_marks() {
  # $1 基点のホーム（A か B）  $2 window か seal か both。記録した python は無い（診断区間の中では止まる）
  local keep=$TH_BASE
  TH_BASE="$1/.claude/.local/plugins/anaguma"
  rm -rf -- "$TH_BASE"
  th_now
  case $2 in
    window | both)
      th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
      # 作業フォルダの state.json（B01 が作業フォルダと一緒に書く。対象が決まる前の null の形。bb.sh の window close は state.json を読まずに、
      # 標準の場所の rm で消す）
      printf '{"run_id":"%s","schema":"bb.state/1","target_realpath":null}\n' "$TH_RUN" >"$TH_BASE/work/$TH_RUN/state.json"
      ;;
  esac
  case $2 in
    seal | both) th_write_seal "$TH_RUN" ;;
  esac
  TH_BASE=$keep
}
th_home_env() {
  # $1 HOME  $2 USERPROFILE（「-」は unset）→ th_spawn の指定を TH_HOME_SPECS に
  TH_HOME_SPECS=()
  if [ "$1" = - ]; then TH_HOME_SPECS[0]=-HOME; else TH_HOME_SPECS[0]="HOME=$1"; fi
  if [ "$2" = - ]; then TH_HOME_SPECS[1]=-USERPROFILE; else TH_HOME_SPECS[1]="USERPROFILE=$2"; fi
}
th_home_bb() {
  # bb.sh の window close を $1 HOME・$2 USERPROFILE で起動して終了コードを TH_BB_RC に
  (
    cd "$TH_RUN_CWD" || exit 99
    if [ "$1" = - ]; then unset HOME; else export HOME="$1"; fi
    if [ "$2" = - ]; then unset USERPROFILE; else export USERPROFILE="$2"; fi
    exec "$BASH" "$TH_BB" window close --run "$TH_RUN"
  ) >/dev/null 2>&1
  TH_BB_RC=$?
}
th_home_live() {
  # $1 行の ID  $2 HOME  $3 USERPROFILE  $4 bb.sh の期待（A・B・other・none）
  local id=$1 want=$4 detail= base
  th_home_env "$2" "$3"
  TH_HOME=$TH_HA
  th_input Edit '{"file_path":"x"}'
  for base in A B; do
    th_home_marks "$TH_HA" none
    th_home_marks "$TH_HB" none
    if [ "$base" = A ]; then th_home_marks "$TH_HA" window; else th_home_marks "$TH_HB" window; fi
    th_exec "${TH_HOME_SPECS[@]}"
    if [ "$base" = A ]; then
      [ "$TH_RC" = 2 ] || detail="$detail フックが A の印を見ない（終了コード $TH_RC）"
    else
      [ "$TH_RC" = 0 ] || detail="$detail フックが B の印で止めた（終了コード $TH_RC）"
    fi
  done
  th_home_marks "$TH_HA" both
  th_home_marks "$TH_HB" both
  th_exec "${TH_HOME_SPECS[@]}"
  [ "$TH_RC" = 2 ] || detail="$detail フックが A の印で止めない（終了コード $TH_RC）"
  # 停止ファイルの場所は、どちらのホームでも同じ、ホームからの綴り
  [[ $TH_ERR == *"ホームの $TH_AREA/control/STOP"* && $TH_ERR != *"$TH_HA"* && $TH_ERR != *"$TH_HB"* ]] || detail="$detail 停止ファイルの場所がホームからの綴りでない"
  printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
  TH_CMD=$TH_CMD_END
  th_exec "${TH_HOME_SPECS[@]}"
  TH_CMD=$TH_CMD_PRE
  [ -f "$TH_HA/.claude/.local/plugins/anaguma/sealed-ended/$TH_SID.json" ] || detail="$detail SessionEnd が A の封印を移さない"
  [ ! -e "$TH_HB/.claude/.local/plugins/anaguma/sealed-ended/$TH_SID.json" ] || detail="$detail SessionEnd が B の封印を移した"
  th_home_bb "$2" "$3"
  for base in A B; do
    if [ "$base" = A ]; then th_b="$TH_HA/.claude/.local/plugins/anaguma"; else th_b="$TH_HB/.claude/.local/plugins/anaguma"; fi
    if [ "$want" = "$base" ]; then
      [ ! -e "$th_b/control/$TH_SID/window.json" ] || detail="$detail bb.sh が $base の診断区間を終えない（終了コード $TH_BB_RC）"
    else
      [ -e "$th_b/control/$TH_SID/window.json" ] || detail="$detail bb.sh が $base の診断区間を終えた"
    fi
  done
  if [ "$want" = none ]; then
    [ "$TH_BB_RC" = 13 ] || detail="$detail bb.sh の終了コード $TH_BB_RC（期待 13）"
  fi
  TH_ERR=
  th_result "$id" "$detail"
}
case ${OSTYPE:-} in
  msys* | cygwin*)
    th_home_live hk-home-live-home "$TH_HA" "$TH_HB" B
    th_home_live hk-home-live-empty "" "$TH_HB" B
    th_home_live hk-home-live-bogus "$TH_H_BOGUS" "$TH_HB" B
    th_home_live hk-home-live-bogus-dir "$TH_H_BOGUS_DIR" "$TH_HB" B
    th_home_live hk-home-live-file "$TH_H_FILE" "$TH_HB" B
    th_home_live hk-home-live-none "" "" none
    th_home_live hk-home-live-no-profile "$TH_HA" - none
    th_home_live hk-home-live-profile-missing "$TH_H_BOGUS" "$TH_H_NOPE" none
    ;;
  *)
    th_home_live hk-home-live-home "$TH_HA" "$TH_HB" A
    th_home_live hk-home-live-empty "" "$TH_HB" none
    th_home_live hk-home-live-bogus "$TH_H_BOGUS" "$TH_HB" other
    ;;
esac

# ======== AD: フックの設定の command の通し（Claude Code と同じく、command を bash -c で起こす）========
# この節は、登録の行 → ランチャー → 入口 → 判定の通しを確かめる。行は登録のものから、入口を起動の台に替える（台の隣には一覧が無いので、ランチャーは
# 目印を本物のホームで探さない）。行は /bin/bash を特権モード（-p）で起こし、PATH で bash を探さない（PATH に bash が無い行と、PATH の先頭に偽の bash
# 〔何もせずに 127 で終わるもの・印を書くもの〕がある行でも、本物の入口が動いて封印どおりに止める・通す。偽の bash は起きない）
th_ad_line() {
  # $1 登録の行。入口を起動の台に替えた行を TH_LINE_CMD に入れる
  local from='/hooks/run.mjs"' to='/scripts/hooks/tests/drive.mjs"'
  TH_LINE_CMD=${1%%"$from"*}$to${1#*"$from"}
}
th_make_home
TH_RUNNER=command
th_ad_line "$TH_ADAPTER_CMD_PRE"
th_bash_input 'rm -rf /'
th_check hk-ad-pre-none 0 - -
th_result hk-ad-pre-none-nofiles "$([ -e "$TH_BASE" ] && printf ' 記録が無いのに状態のフォルダができた')"
th_ad_line "$TH_ADAPTER_CMD_POST"
th_raw '{"session_id":"'"$TH_SID"'","hook_event_name":"PostToolUse","tool_name":"AskUserQuestion","tool_input":{"questions":[]}}'
th_check hk-ad-post-none 0 - -
th_ad_line "$TH_ADAPTER_CMD_PRE"
th_write_seal "$TH_RUN"
th_bash_input 'rm -rf /'
th_check hk-ad-pre-sealed 2 "$TH_SEAL_MSG" -
th_input Read '{"file_path":"C:/x/a.txt"}'
th_check hk-ad-pre-sealed-read 0 - -
th_ad_line "$TH_ADAPTER_CMD_END"
th_session_input SessionEnd ',"reason":"other"'
th_check hk-ad-end 0 - -
th_sealed_state
th_result hk-ad-end-moved "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
th_ad_line "$TH_ADAPTER_CMD_START"
th_session_input SessionStart ',"source":"resume"'
th_check hk-ad-start 0 - -
th_sealed_state
th_result hk-ad-start-restored "$([ "$TH_SEAL_STATE" = control ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
# PATH に bash が無い（node だけがある）・PATH の先頭に偽の bash がある
mkdir -p -- "$TH_TMP/no-bash" "$TH_TMP/fake-bash-127" "$TH_TMP/fake-bash-mark"
printf '#!/bin/sh\nexit 127\n' >"$TH_TMP/fake-bash-127/bash"
printf '#!/bin/sh\n: >"%s"\nexit 0\n' "$TH_TMP/fake-bash-ran" >"$TH_TMP/fake-bash-mark/bash"
chmod +x "$TH_TMP/fake-bash-127/bash" "$TH_TMP/fake-bash-mark/bash" 2>/dev/null
# 陽性の対照: PATH で bash を探す命令なら、偽の bash に当たる（127 で終わる・印を書く）
PATH="$TH_TMP/fake-bash-127:$PATH" "$BASH" -c 'bash -c :' </dev/null >/dev/null 2>&1
th_ad_rc=$?
PATH="$TH_TMP/fake-bash-mark:$PATH" "$BASH" -c 'bash -c :' </dev/null >/dev/null 2>&1
th_result hk-ad-fake-bash-control "$([ "$th_ad_rc" = 127 ] || printf ' PATH の先頭の偽の bash（127）に当たらない（%s）' "$th_ad_rc"; [ -e "$TH_TMP/fake-bash-ran" ] || printf ' PATH の先頭の偽の bash（印）に当たらない')"
rm -f -- "$TH_TMP/fake-bash-ran"
th_ad_line "$TH_ADAPTER_CMD_PRE"
th_bash_input 'rm -rf /'
th_check hk-ad-no-bash 2 "$TH_SEAL_MSG" - "PATH=$TH_TMP/no-bash:${TH_NODE%/*}"
th_check hk-ad-no-node 2 'NODE_MISSING' - "PATH=$TH_TMP/no-bash"
th_check hk-ad-fake-bash-127 2 "$TH_SEAL_MSG" - "PATH=$TH_TMP/fake-bash-127:$PATH"
th_check hk-ad-fake-bash-mark 2 "$TH_SEAL_MSG" - "PATH=$TH_TMP/fake-bash-mark:$PATH"
th_input Read '{"file_path":"C:/x/a.txt"}'
th_check hk-ad-fake-bash-read 0 - - "PATH=$TH_TMP/fake-bash-mark:$PATH"
th_ad_line "$TH_ADAPTER_CMD_END"
th_session_input SessionEnd ',"reason":"other"'
th_check hk-ad-fake-bash-end 0 - - "PATH=$TH_TMP/fake-bash-mark:$PATH"
th_sealed_state
th_result hk-ad-fake-bash-end-moved "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
th_ad_line "$TH_ADAPTER_CMD_START"
th_session_input SessionStart ',"source":"resume"'
th_check hk-ad-fake-bash-start 0 - - "PATH=$TH_TMP/fake-bash-127:$PATH"
th_sealed_state
th_result hk-ad-fake-bash-start-restored "$([ "$TH_SEAL_STATE" = control ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
th_result hk-ad-fake-bash-not-run "$([ -e "$TH_TMP/fake-bash-ran" ] && printf ' PATH の先頭の偽の bash が起きた')"
# 外側のシェルに $BASH が無くても、行は /bin/bash を起こす
TH_RUNNER=command-nobash
th_ad_line "$TH_ADAPTER_CMD_PRE"
th_bash_input 'rm -rf /'
th_check hk-ad-no-outer-bash 2 "$TH_SEAL_MSG" -
TH_LINE_CMD=
TH_RUNNER=hook

# ======== DL: 締め切り（LD-121。python の段が終わらなければ、締め切りで止めて先に終える）========
# 入口の上限を DRIVE_LIMIT で 9 秒に短くし、12 秒眠る偽の guard.py（TH_FAKE_SLOW）を起こす。python の段を待つのは、上限の 3 秒前まで
th_slow_marks() {
  # 眠る偽の python の印（$1 は start か done）の数を TH_SLOW_N に入れる
  local f
  TH_SLOW_N=0
  for f in "$TH_TMP/slow/"*".$1"; do
    [ -e "$f" ] && TH_SLOW_N=$((TH_SLOW_N + 1))
  done
}
TH_SHORT=DRIVE_LIMIT=9000
th_make_home
th_fresh_window
th_input Edit '{"file_path":"x"}'
TH_PLUG=$TH_FAKE_SLOW
TH_MAX_S=16
# 締め切りに達した事実は、Node.js の段が hook.jsonl に 1 行（deny.deadline）残す
th_pycheck hk-dl-window 2 'フックの判定が時間内に終わりませんでした' deny.deadline "$TH_SHORT"
if th_has_python; then
  th_slow_marks start
  th_result hk-dl-window-python-left "$([ "$TH_SLOW_N" = 1 ] || printf ' 眠る python が起きていない'; [ "$TH_SECONDS" -lt 12 ] || printf ' 眠る python が終わるまで待った（%s 秒）' "$TH_SECONDS")"
  th_result hk-dl-window-seconds "$([ "$TH_SECONDS" -ge 3 ] || printf ' 締め切りの前に終わった（%s 秒）' "$TH_SECONDS")"
  th_re_deadline_line='^\{"at":"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.000Z","code":"deny\.deadline","command_sha256":null,"decision":"deny","elapsed_ms":[0-9]+,"schema":"bb\.hook/1","tool":"Edit","tool_use_id":"toolu_test"\}$'
  th_result hk-dl-window-log-line "$([[ $TH_LOG_LAST =~ $th_re_deadline_line ]] || printf ' 時間切れの記録の行の形が違う（%s）' "${TH_LOG_LAST:0:300}")"
fi
# 判定の失敗で止める Node.js の段の 1 行目の末尾は、対象の文言による誤動作の可能性（停止ファイルの行を出す止め）
th_pycheck hk-dl-window-second-line 2 "診断区間の中で使えるのは bb.sh 経由だけ${TH_DENY_TAIL_STOP#*経由だけ}" deny.deadline "$TH_SHORT"
th_result hk-dl-window-no-user-ok "$([[ $TH_ERR == *'利用者の操作は要りません'* ]] && printf ' 判定の失敗の止めに「利用者の操作は要りません」がある')"
# 締め切りで先に終えても、残った python がフックの標準エラーを開いたままにしない（$( ) は書き手が全部閉じるまで待つ）
if th_has_python; then
  th_t0=$SECONDS
  th_err_all=$( { cat -- "$TH_IN" | th_spawn "$TH_SHORT" >/dev/null; } 2>&1)
  th_result hk-dl-stderr-released "$([ $((SECONDS - th_t0)) -lt 12 ] && [[ $th_err_all == *'時間内に終わりませんでした'* ]] || printf ' 標準エラーが閉じるまで %s 秒（%s）' "$((SECONDS - th_t0))" "${th_err_all:0:120}")"
fi
# 診断区間を始める前の自己確認（B02）は、締め切りに達したら 0（診断区間を始めない側）
th_write_venv_json "$TH_RUN" "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM"
rm -f -- "$TH_BASE/control/$TH_SID/window.json"
th_write_pending "$TH_RUN" "$TH_NONCE"
th_bash_input "$TH_B02"
# 時間切れの事実は pass.deadline の 1 行（セッションのフォルダがあるとき）
th_pycheck hk-dl-canary 0 '' pass.deadline "$TH_SHORT"
th_result hk-dl-canary-record "$([ ! -e "$TH_BASE/control/$TH_SID/canary.json" ] || printf ' canary.json ができた')"
rm -rf -- "$TH_BASE/pending"
# PostToolUse（回答の記録）は、締め切りに達したら記録しないで 0（時間切れの事実は post.deadline の 1 行）
th_fresh_window
TH_CMD=$TH_CMD_POST
th_post_input '{"questions":[]}'
th_pycheck hk-dl-post 0 '' post.deadline "$TH_SHORT"
if th_has_python; then
  th_note hk-dl-post-reason TIME_LIMIT
  th_result hk-dl-post-nothing "$([ -z "$(ls -A "$TH_BASE/control/$TH_SID/answers" 2>/dev/null)" ] || printf ' 回答の記録ができた'; [ "$TH_SECONDS" -ge 3 ] || printf ' 締め切りの前に終わった（%s 秒）' "$TH_SECONDS")"
fi
TH_CMD=$TH_CMD_PRE
TH_SLOW_END=$((SECONDS + 8))
# 残りが予算の幅（3 秒）以下なら python を起動しない（環境を書き出す偽の guard.py が呼ばれない）
TH_PLUG=$TH_FAKE_ENV
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_input Edit '{"file_path":"x"}'
TH_MAX_S=14
th_pycheck hk-dl-no-start 2 'フックの判定が時間内に終わりませんでした' deny.deadline DRIVE_LIMIT=6500 "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
th_result hk-dl-no-start-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
# I-3: 入口が動き出した後に端末の時計が戻っても、python の段を待つ秒数は上限（19 秒）に丸める。進んで残りが無くなれば、起動せずに締め切りの扱い
th_pycheck hk-dl-clock-back 0 - - DRIVE_SHIFT=100 "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
th_arg_dump=
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
if th_has_python; then
  th_result hk-dl-clock-back-remain "$([[ $th_arg_dump == *'[--remain]'$'\n''[19]'$'\n' ]] || printf ' 残りが 19 でない（%s）' "${th_arg_dump//$'\n'/ }")"
fi
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_pycheck hk-dl-clock-forward 2 'フックの判定が時間内に終わりませんでした' deny.deadline DRIVE_SHIFT=-100 "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
th_result hk-dl-clock-forward-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
th_calls() {
  # $1 台（call.mjs）に渡す JSON  $2 期待する結果（JSON）。結果が違えば、その旨を標準出力に出す（th_result の失敗の文）
  local out
  out=$(printf '%s' "$1" | "$TH_NODE" "$TH_ROOT_ENV/scripts/hooks/tests/call.mjs" 2>&1)
  [ "$out" = "$2" ] || printf ' 結果が違う（%s。期待 %s）' "${out:0:300}" "$2"
}
# 待つ秒数の境目（3 秒以下なら起動しない。上の hk-dl-no-start）
th_result hk-dl-remaining-boundary "$(th_calls '{"calls":[["waitFor",7000],["waitFor",6999],["waitFor",21999],["waitFor",22000],["waitFor",100000],["waitFor",-1]]}' '[4,3,18,19,19,-4]')"
# python の標準エラーは、guard.py の決まった頭の行だけを写し、一時ファイルを残さない（ほかの行は端末の場所などを含み得る）
TH_MAX_S=
th_temp_count() {
  local f
  TH_TEMP_N=0
  for f in "$TH_BASE/control/$TH_SID/".guard-*; do
    [ -e "$f" ] && TH_TEMP_N=$((TH_TEMP_N + 1))
  done
}
th_temp_count
th_result hk-dl-temp-after-deadline "$([ "$TH_TEMP_N" = 0 ] || printf ' 締め切りで終えた行の一時のものが %s 件残った' "$TH_TEMP_N")"
TH_PLUG=$TH_FAKE_NOISE
th_pycheck hk-dl-stderr-copied 2 'anaguma: 偽の判定の行' -
th_result hk-dl-stderr-other-lines "$([[ $TH_ERR != *FAKE-PYTHON-LINE* ]] || printf ' 決まった頭でない行を写した')"
th_temp_count
th_result hk-dl-no-temp-left "$([ "$TH_TEMP_N" = 0 ] || printf ' 一時のものが残った')"
# セッションのフォルダに書けないときは、python を起動せずに止める（判定の記録を残せない）
TH_PLUG=$TH_FAKE_ENV
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
mv -- "$TH_BASE/control/$TH_SID" "$TH_BASE/control/real-$TH_SID"
mkdir -p -- "$TH_BASE/control/$TH_SID"
cp -- "$TH_BASE/control/real-$TH_SID/window.json" "$TH_BASE/control/$TH_SID/window.json"
chmod 500 "$TH_BASE/control/$TH_SID" 2>/dev/null
if (: >"$TH_BASE/control/$TH_SID/probe") 2>/dev/null; then
  rm -f -- "$TH_BASE/control/$TH_SID/probe"
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-dl-temp-unwritable: この環境では chmod 500 でフォルダへの書き込みを止められない（Linux・macOS で確かめる）\n'
else
  th_pycheck hk-dl-temp-unwritable 2 '判定の一時ファイルを作れません' - "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
  th_result hk-dl-temp-unwritable-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
fi
chmod 700 "$TH_BASE/control/$TH_SID" 2>/dev/null
# 締め切りで止めた python は残っていない（最後の行のものが自分で終わる時間が過ぎても、終わりの印が 1 つも無い）
while [ "$SECONDS" -lt "$TH_SLOW_END" ]; do
  sleep 1
done
th_slow_marks done
th_result hk-x-on-exit-stops "$([ "$TH_SLOW_N" = 0 ] || printf ' 締め切りの後も動き続けた python がある（%s 件）' "$TH_SLOW_N")"
# 試験が誤りを捕まえることの確かめ（本体の一部を替えた写しでは、上の行の期待が外れる）
if th_has_python; then
  th_fresh_window
  th_input Edit '{"file_path":"x"}'
  cp -R -- "$TH_TMP/plug-slow" "$TH_TMP/plug-no-deadline"
  th_mutant no-deadline scripts/hooks/python.mjs 'timeout: remain * 1000' 'timeout: 59000'
  TH_PLUG=$TH_COPY
  th_log_state
  th_n0=$TH_LOG_N
  TH_RUNNER=launch
  th_exec "$TH_SHORT"
  TH_RUNNER=hook
  th_log_state
  # python の段の締め切りを外しても、共有の入口の見張りが上限で止める（理由は符号だけで、時間切れの記録も残らない）
  th_result hk-dl-mutation-no-deadline "$([[ $TH_ERR != *'フックの判定が時間内に終わりませんでした'* ]] && [ "$TH_LOG_N" = "$th_n0" ] || printf ' 締め切りを外した本体でも行が通る')"
  th_result hk-dl-mutation-no-deadline-stopped "$([ "$TH_RC" = 2 ] && [[ $TH_ERR == *TIME_LIMIT* ]] && [ "$TH_SECONDS" -lt 12 ] || printf ' 共有の入口の見張りが止めていない（終了コード %s・%s 秒）' "$TH_RC" "$TH_SECONDS")"
  cp -R -- "$TH_TMP/plug-exit7" "$TH_TMP/plug-no-keys"
  TH_PLUG=$TH_FAKE_7
  th_bash_input "bash \"$TH_PLUG/scripts/entry/bb.sh\" window close --run $TH_RUN" ',"x":1'
  th_exec
  th_result hk-n2-mutation-base "$([ "$TH_RC" = 2 ] || printf ' 鍵の外の B32 が Node.js の段で通った')"
  th_mutant no-keys scripts/hooks/lexical.mjs 'allow.entry_relative) && keysOk(inputShape(head), keys)' 'allow.entry_relative)'
  TH_PLUG=$TH_COPY
  th_bash_input "bash \"$TH_PLUG/scripts/entry/bb.sh\" window close --run $TH_RUN" ',"x":1'
  th_exec
  th_result hk-n2-mutation-no-keys "$([ "$TH_RC" = 0 ] || printf ' 鍵の照らしを外した本体でも B32 が止まる（終了コード %s）' "$TH_RC")"
  TH_ERR=
fi
TH_PLUG=$TH_ROOT_ENV

# ======== M1: 作業ディレクトリの下の命令を動かさない（LD-133 の (A)〔x20 の M1〕。ランチャーが PATH から作業ディレクトリとプロジェクトの下の項目を
# 除き、python の子の PATH からは入力の cwd の下の項目も除く〔places.mjs の cleanPath〕）========
# 入り口の作業ディレクトリ（pwd）・CLAUDE_PROJECT_DIR（proj）・入力の cwd（icwd）のそれぞれの下の bin に、よく使う命令の名前の罠（呼ばれたら
# 置き場所と名前を残して 1 で終わる）を置き、その bin を絶対の綴りで PATH の先頭に置く（相対の項目 relbin も置く。cwd が pwd のときに当たる）。
# フックが PATH で探す命令は、ランチャーの node だけで、罠に当たらずに本物が動く。ランチャーは入力を読まないので、入力の cwd だけの下の偽の node は
# 見分けられない（Claude Code は、フックの作業ディレクトリと入力の cwd を同じ場所にする。icwd の罠には node を置かない）。python の子に渡す PATH
# には、空・相対の項目と 3 つの場所の下の項目が無い
# MSYS・Cygwin: 端末の PATH の項目は mount の表で変えた綴り（%TEMP% の下は /tmp/...）なので、bin は一時フォルダの綴り（mktemp の /tmp/...）で
# 置き、CLAUDE_PROJECT_DIR と入力の cwd は Claude Code と同じ Windows の綴り（\ の区切り）で渡す。その 2 つの bin はドライブの綴り（/ と
# 小文字のドライブ文字で始まる形）でも置く（Windows の綴りの場所として比べる）。罠の置き場所は一時フォルダの物理の綴り（macOS の /var → /private/var のようなリンクを解いた綴り）の下に作る（入り口の
# 作業ディレクトリの PWD は、受け継いだ論理の綴りにも物理の綴りにもなり得るので、両方が同じになる場所にする。MSYS は mktemp の /tmp/... のまま）
TH_M1=$(cd -P -- "$TH_TMP" 2>/dev/null && pwd -P) || TH_M1=$TH_TMP
TH_M1="$TH_M1/m1"
TH_M1_HIT="$TH_TMP/m1-trap.hit"
TH_M1_SPY_LOG="$TH_TMP/m1-spy.log"
th_make_traps() {
  # $1 置き場所の名前（記録に残す）  $2 フォルダ  [$3 足す命令の名前]。$2 に、よく使う命令の名前の罠（呼ばれたら「置き場所 名前」を TH_M1_HIT に
  # 足して 1）を置く
  local name
  mkdir -p -- "$2"
  for name in date rm mkdir mv sha256sum shasum cat sleep python3 python cygpath readlink ${3:-}; do
    printf '#!/bin/sh\nprintf "%%s\\n" "%s %s" >>"%s"\nexit 1\n' "$1" "$name" "$TH_M1_HIT" >"$2/$name"
    chmod +x "$2/$name" 2>/dev/null
  done
}
th_make_spies() {
  # $1 フォルダ。$1 に見張りの包み（呼ばれたら名前を TH_M1_SPY_LOG に足して本物を起こす）を置く
  local name real
  mkdir -p -- "$1"
  for name in date rm mkdir mv sha256sum shasum cat sleep node; do
    real=$(command -v "$name" 2>/dev/null) || continue
    case $real in
      /*) ;;
      *) continue ;;
    esac
    printf '#!/bin/sh\nprintf "%%s\\n" "%s" >>"%s"\nexec "%s" "$@"\n' "$name" "$TH_M1_SPY_LOG" "$real" >"$1/$name"
    chmod +x "$1/$name" 2>/dev/null
  done
}
th_trap_hit() {
  # $1 行の ID。罠に当たっていなければ成功（当たったら置き場所と名前を並べる）。印は消す
  local hit=
  [ -f "$TH_M1_HIT" ] && hit=$(tr '\n' ' ' <"$TH_M1_HIT")
  rm -f -- "$TH_M1_HIT"
  TH_ERR=
  th_result "$1" "$([ -z "$hit" ] || printf ' 作業ディレクトリの下か相対の PATH の命令が動いた（%s）' "${hit% }")"
}
th_spy_quiet() {
  # $1 行の ID。見張りの包み（ホームの下の bin）がどれも呼ばれていなければ成功。記録は消す
  local id=$1 log=
  [ -f "$TH_M1_SPY_LOG" ] && log=$(tr '\n' ' ' <"$TH_M1_SPY_LOG")
  rm -f -- "$TH_M1_SPY_LOG"
  TH_ERR=
  th_result "$id" "$([ -z "$log" ] || printf ' PATH の上のホームの下の bin の命令が動いた（呼ばれた包み: %s）' "${log% }")"
}
th_drive_spelling() {
  # $1 端末の綴り（ドライブ文字と :/ で始まる形）。Git Bash は / と小文字のドライブ文字、Cygwin は /cygdrive/ と小文字のドライブ文字で始まる
  # ドライブの綴りを TH_TEXT に入れる（ほかの OS とドライブ文字の無い綴りは空）。新しい Git for Windows は、Git Bash でも OSTYPE が cygwin
  # になるので、頭は cygpath に聞く
  local re='^([A-Za-z]):/(.*)$' letter rest
  TH_TEXT=
  [[ $1 =~ $re ]] || return 0
  letter=${BASH_REMATCH[1]}
  rest=${BASH_REMATCH[2]}
  letter=$(printf '%s' "$letter" | tr 'A-Z' 'a-z')
  case ${OSTYPE:-} in
    msys* | cygwin*) TH_TEXT=$(cygpath -u -- "$letter:/" 2>/dev/null) && TH_TEXT="${TH_TEXT%/}/$rest" ;;
  esac
}
th_windows_spelling() {
  # $1 場所（Git Bash の綴りか端末の綴り）。MSYS・Cygwin は Claude Code が渡す Windows の綴り（端末の綴りの / を \ にしたもの）、ほかの OS は
  # そのままを TH_TEXT に入れる
  th_native "$1"
  case ${OSTYPE:-} in
    msys* | cygwin*) th_backslashes "$TH_NATIVE" ;;
    *) TH_TEXT=$TH_NATIVE ;;
  esac
}
th_trap_path() {
  # 3 つの場所の bin（絶対）と relbin（相対）を先頭に置いた PATH の指定を TH_TRAP_PATH に入れる（MSYS・Cygwin は proj と icwd の bin の
  # ドライブの綴りも置く）
  local d spellings="$TH_M1/pwd/bin:relbin:$TH_M1/proj/bin:$TH_M1/icwd/bin"
  for d in proj icwd; do
    th_native "$TH_M1/$d/bin"
    th_drive_spelling "$TH_NATIVE"
    [ -z "$TH_TEXT" ] || spellings="$spellings:$TH_TEXT"
  done
  TH_TRAP_PATH="PATH=$spellings:$PATH"
}
th_m1_bash() {
  # $1 命令の文字列。入力の cwd が icwd の Bash の入力（description つき）を TH_IN に
  th_json_str "$1"
  th_input Bash "{\"command\":\"$TH_JSON\",\"description\":\"d\"}" "$TH_SID" "$TH_M1_ICWD"
}
th_m1_session() {
  # $1 hook_event_name  $2 足す欄（JSON。先頭の , を含む）  [$3 cwd の値（JSON の文字列の中身。既定は icwd）]
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","hook_event_name":"%s"%s}' "$TH_SID" "${3:-$TH_M1_ICWD}" "$1" "$2" >"$TH_IN"
}
th_m1_home() {
  # 新しいホームを作り、入り口の作業ディレクトリを pwd にする（th_make_home は作業ディレクトリを $TH_TMP/cwd に戻す）。罠の印は消す
  th_make_home
  TH_RUN_CWD="$TH_M1/pwd"
  rm -f -- "$TH_M1_HIT"
}
th_make_traps pwd "$TH_M1/pwd/bin" 'node node.exe'
th_make_traps pwd-relative "$TH_M1/pwd/relbin" 'node node.exe'
th_make_traps proj "$TH_M1/proj/bin" 'node node.exe'
th_make_traps icwd "$TH_M1/icwd/bin"
th_windows_spelling "$TH_M1/proj"
TH_M1_PROJ="CLAUDE_PROJECT_DIR=$TH_TEXT"
th_windows_spelling "$TH_M1/icwd"
th_json_str "$TH_TEXT"
TH_M1_ICWD=$TH_JSON
th_trap_path
TH_RUNNER=launch
TH_CMD=$TH_CMD_PRE
th_python_path() {
  # 環境を書き出す偽の guard.py に渡した PATH を TH_PY_PATH に入れる（区切りを / に、項目の間を ; にそろえ、前後に ; を足す。無ければ空）
  local dump=
  [ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' dump <"$TH_TMP/env.dump"
  dump=$'\n'$dump
  TH_PY_PATH=
  case $dump in
    *$'\n'PATH=*) ;;
    *) return 0 ;;
  esac
  dump=${dump#*$'\n'PATH=}
  dump=${dump%%$'\n'*}
  dump=${dump//\\//}
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *) dump=${dump//:/;} ;;
  esac
  TH_PY_PATH=";$dump;"
}
# 診断区間の中の PreToolUse（記録した python が判定する）
th_m1_home
th_fresh_window
th_input Edit '{"file_path":"x"}' "$TH_SID" "$TH_M1_ICWD"
th_pycheck hk-m1-window 2 '常に止めます' deny.edit_family "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_trap_hit hk-m1-window-no-trap
# python の段に渡す PATH にも、3 つの場所の下の項目と相対の項目が無い。ほかの項目は残る（環境を書き出す偽の guard.py で見る）
TH_PLUG=$TH_FAKE_ENV
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_input Write '{"file_path":"x","content":"y"}' "$TH_SID" "$TH_M1_ICWD"
th_pycheck hk-m1-window-python 0 - - "$TH_TRAP_PATH" "$TH_M1_PROJ" "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
if th_has_python; then
  th_python_path
  th_result hk-m1-window-python-path "$([ -n "$TH_PY_PATH" ] || printf ' python に渡した環境に PATH が無い'; case $TH_PY_PATH in *"/m1/"* | *";relbin;"*) printf ' python に渡した PATH に作業ディレクトリの下か相対の項目が残った（%s）' "${TH_PY_PATH:0:200}" ;; ';;') printf ' python に渡した PATH の項目が全部除かれた' ;; esac)"
fi
th_trap_hit hk-m1-window-python-no-trap
# 試験が誤りを捕まえることの確かめ。罠を避ける層は、ランチャーの範囲の除外と、python を起こす直前の cleanPath の 2 つ。ランチャーの除外を外した写しは、
# cleanPath があっても罠の node に当たる。cleanPath を外した写しは罠に当たらないが、python に渡す PATH に入力の cwd の下の項目が残る（下の
# hk-m1-mutation-python-path。上の行が空の合格でないこと）
TH_M1_NO_PATH='cleanPath(home, directories, targets.map(fromBytes))'
cp -R -- "$TH_TMP/plug-env" "$TH_TMP/plug-m1-path"
th_mutant m1-path scripts/hooks/guard.mjs "$TH_M1_NO_PATH" ''
TH_M1_PATH=$TH_COPY
cp -R -- "$TH_TMP/plug-exit0" "$TH_TMP/plug-m1-launch"
th_mutant m1-launch scripts/_shared/launch/launch.sh 'inside_ranges() {' $'inside_ranges() {\n  return 1'
TH_M1_LAUNCH=$TH_COPY
cp -R -- "$TH_TMP/plug-m1-launch" "$TH_TMP/plug-m1-both"
th_mutant m1-both scripts/hooks/guard.mjs "$TH_M1_NO_PATH" ''
TH_M1_BOTH=$TH_COPY
th_m1_mutation() {
  # $1 行の ID  $2 当たるはずの罠の置き場所（空なら、どの罠にも当たらないこと）  $3 起こす写し
  local hits=
  th_m1_home
  th_fresh_window
  th_input Edit '{"file_path":"x"}' "$TH_SID" "$TH_M1_ICWD"
  TH_PLUG=$3
  rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
  th_exec "$TH_TRAP_PATH" "$TH_M1_PROJ" "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
  TH_PLUG=$TH_ROOT_ENV
  [ -f "$TH_M1_HIT" ] && hits=$(tr '\n' ' ' <"$TH_M1_HIT")
  rm -f -- "$TH_M1_HIT"
  TH_ERR=
  if [ -n "$2" ]; then
    th_result "$1" "$(case " $hits" in *" $2 "*) ;; *) printf ' ランチャーの除外を外した写しでも罠に当たらない（%s）' "${hits% }" ;; esac)"
  else
    th_result "$1" "$([ -z "$hits" ] || printf ' ランチャーの除外のある写しで罠に当たった（%s）' "${hits% }")"
  fi
}
th_m1_mutation hk-m1-mutation-std-only '' "$TH_M1_PATH"
if th_has_python; then
  th_python_path
  th_result hk-m1-mutation-python-path "$(case $TH_PY_PATH in *"/m1/icwd/"*) ;; *) printf ' cleanPath を外した写しでも、python に渡した PATH に入力の cwd の下の項目が無い（%s）' "${TH_PY_PATH:0:200}" ;; esac)"
fi
th_m1_mutation hk-m1-mutation-skip-only pwd "$TH_M1_LAUNCH"
th_m1_mutation hk-m1-mutation-no-removal pwd "$TH_M1_BOTH"
# 診断区間の前の canary（記録した python が canary.json を書いて止める）
th_m1_home
if th_has_python; then
  th_write_venv_json "$TH_RUN" "$TH_PY_NATIVE" "$TH_CFG" "$TH_CFG_SUM"
fi
th_write_pending "$TH_RUN" "$TH_NONCE"
th_m1_bash "$TH_B02"
# 罠の PATH には相対の項目と作業ディレクトリの下の項目があるので、canary の記録には PATH の印 R が残る（B03 は診断区間を始めない）
th_canary_row hk-m1-canary 2 'フックの自己確認です。想定どおり止めました' '"env_flags":"R"' "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_trap_hit hk-m1-canary-no-trap
# 封印のモード（Node.js の段だけで決まる）
th_m1_home
th_write_seal "$TH_RUN"
th_m1_bash 'rm -rf /'
th_check hk-m1-sealed 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_m1_bash "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_check hk-m1-sealed-b31 0 - - "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_trap_hit hk-m1-sealed-no-trap
# PostToolUse（回答の記録。同じ tool_use_id の PreToolUse の allow.ask の後に、記録した python が answers に書く）
th_m1_home
th_fresh_window
printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","permission_mode":"default","hook_event_name":"PreToolUse","tool_name":"AskUserQuestion","tool_input":{"questions":%s},"tool_use_id":"toolu_m1"}' \
  "$TH_SID" "$TH_M1_ICWD" "$TH_ASK_Q" >"$TH_IN"
th_pycheck hk-m1-post-pre 0 - allow.ask "$TH_TRAP_PATH" "$TH_M1_PROJ"
TH_CMD=$TH_CMD_POST
printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","permission_mode":"default","hook_event_name":"PostToolUse","tool_name":"AskUserQuestion","tool_input":{"questions":%s,"answers":%s},"tool_use_id":"toolu_m1"}' \
  "$TH_SID" "$TH_M1_ICWD" "$TH_ASK_Q" "$TH_ASK_A" >"$TH_IN"
th_pycheck hk-m1-post 0 - post.recorded "$TH_TRAP_PATH" "$TH_M1_PROJ"
TH_CMD=$TH_CMD_PRE
th_answer_file toolu_m1
if th_has_python; then
  th_result hk-m1-post-record "$([[ $TH_ANSWER == *'"labels":["実施する"]'* ]] || printf ' 回答の記録が無いか形が違う')"
fi
th_trap_hit hk-m1-post-no-trap
# SessionEnd（封印を sealed-ended へ移す）と SessionStart の resume（再開した印を置き、封印を戻す）
th_m1_home
th_write_seal "$TH_RUN"
TH_CMD=$TH_CMD_END
th_m1_session SessionEnd ',"reason":"prompt_input_exit"'
th_check hk-m1-end 0 - - "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_sealed_state
th_result hk-m1-end-moved "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
th_trap_hit hk-m1-end-no-trap
TH_CMD=$TH_CMD_START
th_m1_session SessionStart ',"source":"resume"'
th_check hk-m1-start 0 - - "$TH_TRAP_PATH" "$TH_M1_PROJ"
th_sealed_state
th_result hk-m1-start-restored "$([ "$TH_SEAL_STATE" = control ] && [ -e "$TH_BASE/control/$TH_SID/resumed" ] || printf ' 封印の置き場所が %s か、再開した印が無い' "$TH_SEAL_STATE")"
th_trap_hit hk-m1-start-no-trap
TH_CMD=$TH_CMD_PRE
# 入り口の作業ディレクトリ・CLAUDE_PROJECT_DIR・入力の cwd がホームそのものか根のとき。共有のランチャーは、その下の項目を全部除く（除く場所を、綴り
# でなく実体で比べる。根も例外にしない。アカウントのホームそのものは除かないが、試験の一時のホームは、ランチャーから見るとただのフォルダなので、除く。
# アカウントのホームで起こしたときは、リポジトリの試験が見る）。ホームのときは、ホームの外の node で動き、python の子に渡す PATH にホームの下の bin は無い。根の
# ときは node が見つからず、守りは止め、ほかのフックは何もしない（封印は残る）。どちらも、ホームの下の bin に置いた見張りの包みは呼ばれない。MSYS・
# Cygwin のホーム（USERPROFILE）は mount の表の下に無い場所で、PATH の項目も入り口の作業ディレクトリ（PWD）もドライブの綴り（/ と小文字のドライブ
# 文字で始まる形）になる。試験の一時のホームは %TEMP% の下にあり、cd すると /tmp の綴りになるので、見張りの bin はドライブの綴りで PATH に置き、
# 入り口の作業ディレクトリもドライブの綴りで移る（端末の PWD の綴りとホームの綴りがそろう形）
th_m1_spy_rows() {
  # $1 行の ID の頭  $2 home か root。診断区間の中の PreToolUse（Write。環境を書き出す偽の guard.py）と SessionEnd を起こす
  local id=$1 spy cwd place where
  th_make_home
  th_make_spies "$TH_TMP/home$TH_HOME_N/bin"
  th_drive_spelling "$TH_HOME/bin"
  spy=${TH_TEXT:-$TH_TMP/home$TH_HOME_N/bin}
  if [ "$2" = home ]; then
    th_drive_spelling "$TH_HOME"
    cwd=${TH_TEXT:-$TH_HOME}
    th_windows_spelling "$TH_HOME"
    place=$TH_TEXT
  else
    # 根: 入り口の作業ディレクトリは /、CLAUDE_PROJECT_DIR と入力の cwd は、MSYS・Cygwin は一時フォルダのドライブの根の Windows の綴り
    cwd=/
    case ${OSTYPE:-} in
      msys* | cygwin*)
        th_native "$TH_TMP"
        place="${TH_NATIVE:0:2}\\"
        ;;
      *) place=/ ;;
    esac
  fi
  th_json_str "$place"
  where=$TH_JSON
  TH_RUN_CWD=$cwd
  rm -f -- "$TH_M1_SPY_LOG" "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
  th_fresh_window
  th_input Write '{"file_path":"x","content":"y"}' "$TH_SID" "$where"
  TH_PLUG=$TH_FAKE_ENV
  if [ "$2" = home ]; then
    th_pycheck "$id-window" 0 - - "PATH=$spy:$PATH" "CLAUDE_PROJECT_DIR=$place" "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
    if th_has_python; then
      th_python_path
      th_result "$id-window-path" "$([ -n "$TH_PY_PATH" ] || printf ' python に渡した環境に PATH が無い'; case $TH_PY_PATH in *"/home$TH_HOME_N/bin"*) printf ' python に渡した PATH に、作業ディレクトリ（ホーム）の下の bin がある（%s）' "${TH_PY_PATH:0:200}" ;; esac)"
    fi
  else
    th_check "$id-window" 2 'NODE_MISSING' - "PATH=$spy:$PATH" "CLAUDE_PROJECT_DIR=$place" "TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump" "TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"
    th_result "$id-window-path" "$([ ! -e "$TH_TMP/env.dump" ] || printf ' python を起動した')"
  fi
  th_spy_quiet "$id-window-spy"
  TH_PLUG=$TH_ROOT_ENV
  th_write_seal "$TH_RUN"
  TH_CMD=$TH_CMD_END
  th_m1_session SessionEnd ',"reason":"prompt_input_exit"' "$where"
  th_check "$id-end" 0 - - "PATH=$spy:$PATH" "CLAUDE_PROJECT_DIR=$place"
  th_spy_quiet "$id-end-spy"
  th_sealed_state
  th_result "$id-end-moved" "$([ "$TH_SEAL_STATE" = "$([ "$2" = home ] && printf ended || printf control)" ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
  TH_CMD=$TH_CMD_PRE
}
th_m1_spy_rows hk-m1-home home
th_m1_spy_rows hk-m1-root root
TH_RUNNER=hook
TH_RUN_CWD="$TH_TMP/cwd"

# ======== M3: 進捗の道具（LD-129 の (4)・LD-133 の (A)〔x20 の M3〕。mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up）========
# フックの環境の CLAUDE_CODE_ENTRYPOINT がちょうど claude-desktop のときだけ通す（診断区間の中は Node.js の段の高速経路で、記録した python が無くても
# 0。封印のモードも通す）。cli・値が無い・形の違う値（大文字小文字と前後の空白をそろえない）では、診断区間の中は python の段が許可の一覧の外として
# 止め（deny.not_allowed）、封印のモードは封印の 2 行で止める。サブエージェントの呼び出し（agent_id の鍵がある）は、診断区間の中は印の期限の内と
# 確かめてから Node.js の段で通し（遅らせた高速経路）、封印のモードは止める
TH_M3_DENY='一覧にありません'
th_m3_input() {
  # $1 道具の名前（update_plan か wrap_up）。進捗の道具の入力（update_plan は items、wrap_up は recap）を TH_IN に
  case $1 in
    update_plan) th_input mcp__ccd_turn__update_plan '{"items":[]}' ;;
    *) th_input mcp__ccd_turn__wrap_up '{"recap":"x"}' ;;
  esac
}
th_make_home
th_fresh_window
for th_tool in update_plan wrap_up; do
  th_m3_input "$th_tool"
  th_check "hk-m3-w-$th_tool-desktop" 0 - - CLAUDE_CODE_ENTRYPOINT=claude-desktop
  th_pycheck "hk-m3-w-$th_tool-cli" 2 "$TH_M3_DENY" deny.not_allowed CLAUDE_CODE_ENTRYPOINT=cli
  th_pycheck "hk-m3-w-$th_tool-none" 2 "$TH_M3_DENY" deny.not_allowed
done
th_m3_input update_plan
th_pycheck hk-m3-w-update_plan-case 2 "$TH_M3_DENY" deny.not_allowed CLAUDE_CODE_ENTRYPOINT=Claude-Desktop
th_pycheck hk-m3-w-update_plan-space 2 "$TH_M3_DENY" deny.not_allowed 'CLAUDE_CODE_ENTRYPOINT=claude-desktop '
# 記録した python が無くても、claude-desktop の診断区間の中は Node.js の段の高速経路で 0（PATH が空でも。外部の命令を起動しない）。cli は python の段へ
# 回るので、記録した python を確かめられずに止まる
th_now
th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
for th_tool in update_plan wrap_up; do
  th_m3_input "$th_tool"
  th_check "hk-m3-w-$th_tool-desktop-no-python" 0 - - CLAUDE_CODE_ENTRYPOINT=claude-desktop
  th_check "hk-m3-w-$th_tool-desktop-nopath" 0 - - CLAUDE_CODE_ENTRYPOINT=claude-desktop PATH=
  th_check "hk-m3-w-$th_tool-cli-no-python" 2 '記録した python を確かめられません' - CLAUDE_CODE_ENTRYPOINT=cli
done
# サブエージェントの呼び出しは、印の期限の内と確かめてから Node.js の段で通す（記録した python が無くても 0）。cli は python の段へ回る
th_agent_input mcp__ccd_turn__update_plan '{"items":[]}'
th_check hk-m3-w-agent-desktop 0 - - CLAUDE_CODE_ENTRYPOINT=claude-desktop
th_check hk-m3-w-agent-cli 2 '記録した python を確かめられません' - CLAUDE_CODE_ENTRYPOINT=cli
# 封印のモード（Node.js の段だけで決まる）。サブエージェントの呼び出しと、入力の全体が先頭 4 KB に収まらない呼び出しは、claude-desktop でも止める
th_make_home
th_write_seal "$TH_RUN"
for th_tool in update_plan wrap_up; do
  th_m3_input "$th_tool"
  th_check "hk-m3-k-$th_tool-desktop" 0 - - CLAUDE_CODE_ENTRYPOINT=claude-desktop
  th_check "hk-m3-k-$th_tool-cli" 2 "$TH_SEAL_MSG" - CLAUDE_CODE_ENTRYPOINT=cli
  th_check "hk-m3-k-$th_tool-none" 2 "$TH_SEAL_MSG" -
done
th_m3_input update_plan
th_check hk-m3-k-update_plan-case 2 "$TH_SEAL_MSG" - CLAUDE_CODE_ENTRYPOINT=Claude-Desktop
th_agent_input mcp__ccd_turn__update_plan '{"items":[]}'
th_check hk-m3-k-agent-desktop 2 "$TH_SEAL_MSG" - CLAUDE_CODE_ENTRYPOINT=claude-desktop
th_repeat 5000
th_input mcp__ccd_turn__wrap_up "{\"recap\":\"$TH_TEXT\"}"
th_check hk-m3-k-beyond-4k-desktop 2 "$TH_SEAL_MSG" - CLAUDE_CODE_ENTRYPOINT=claude-desktop

# ======== X: LD-128 の直しのうち CLI と Desktop の Code の面に残るもの（rev-impl-hooks の H-1 の (2)・L-2・L-3・Info の (a)。ホームの
# 露出・一時のもの・PATH の綴りの比べ・環境の掃除）========
th_x_reset() {
  # 新しいホームを作り、偽の python の書き出しを消して、起動の形を既定に戻す
  th_make_home
  rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
  TH_RUN_CWD="$TH_TMP/cwd"
  TH_PLUG=$TH_ROOT_ENV
}
TH_X_ENV="TH_ENV_DUMP=$TH_NATIVE_TMP/env.dump"
TH_X_ARG="TH_ARG_DUMP=$TH_NATIVE_TMP/arg.dump"

# ---- X1: ホームの露出（H-1 の (2)。LD-128 の (1) の案 B。places.mjs の exposed）----
# POSIX では、ホームそのものが CLAUDE_PROJECT_DIR の下にあって同じでない（偽のホームの形・ホームの上のフォルダでの起動）なら、診断区間の中は 2、
# 診断区間の前の canary と PostToolUse は 0（どれも記録した python を起動しない）。MSYS・Cygwin はホームを USERPROFILE に固定したので当てない（直しの
# 確かめの新しい弱さの 1。ドライブの根・ホームの上での起動も通す）。ホームそのもの・ホームの下での起動は両方の OS で通す
th_native "$TH_TMP"
TH_X_TMP=$TH_NATIVE
case ${OSTYPE:-} in
  msys* | cygwin*) th_x_cli_stop= ;;
  *) th_x_cli_stop=1 ;;
esac
th_x_reset
TH_PLUG=$TH_FAKE_ENV
th_fresh_window
th_input Write '{"file_path":"x","content":"y"}'
if [ -n "$th_x_cli_stop" ]; then
  th_pycheck hk-x-exposed-cli-window 2 'ホームが作業ディレクトリの下にある' - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
else
  th_pycheck hk-x-exposed-cli-window 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
fi
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-window-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
rm -f -- "$TH_TMP/env.dump"
TH_CMD=$TH_CMD_POST
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"answers\":$TH_ASK_A}"
th_pycheck hk-x-exposed-cli-post 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
TH_CMD=$TH_CMD_PRE
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-post-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
rm -f -- "$TH_TMP/env.dump"
th_input Write '{"file_path":"x","content":"y"}'
th_pycheck hk-x-cli-home-itself 0 - - "CLAUDE_PROJECT_DIR=$TH_HOME" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-cli-home-itself-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' ホームでの起動で記録した python が動かない')"
rm -f -- "$TH_TMP/env.dump"
mkdir -p -- "$TH_HOME/proj"
TH_RUN_CWD="$TH_HOME/proj"
th_pycheck hk-x-cli-under-home 0 - - "CLAUDE_PROJECT_DIR=$TH_HOME/proj" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-cli-under-home-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' ホームの下での起動で記録した python が動かない')"
TH_RUN_CWD="$TH_TMP/cwd"
rm -rf -- "$TH_BASE/control/$TH_SID" "$TH_TMP/env.dump"
th_write_pending "$TH_RUN" "$TH_NONCE"
th_write_venv_json "$TH_RUN" "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM"
th_bash_input "bash \"$TH_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_pycheck hk-x-exposed-cli-canary 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-canary-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
# 案 B の判定そのもの（exposed）を OS によらずに確かめる: ホームが場所の下で同じでなければ真、同じ・ホームの下・根・相対の綴りなら偽。Windows の規則
# では、どれも偽
TH_X_PLACES='[["exposed","/home/u",["/home"]],["exposed","/home/u",["/"]],["exposed","/home/u",["/home/u"]],["exposed","/home/u",["/home/u/proj"]],["exposed","/home/u",["relative"]]]'
th_result hk-x-home-inside-rule "$(th_calls "{\"system\":\"posix\",\"calls\":$TH_X_PLACES}" '[true,false,false,false,false]'; th_calls "{\"system\":\"windows\",\"calls\":$TH_X_PLACES}" '[false,false,false,false,false]')"

# ---- X2: 判定の記録を残せるかを確かめる一時のフォルダ（L-2）は、使った後に消す。作れなければ、python を起動せずに止める ----
th_x_reset
th_fresh_window
TH_PLUG=$TH_FAKE_0
th_input Write '{"file_path":"x","content":"y"}'
th_pycheck hk-x-tmp-normal 0 - -
th_x_left=
for th_x_d in "$TH_BASE/control/$TH_SID/".guard-*; do
  [ -e "$th_x_d" ] && th_x_left="$th_x_left ${th_x_d##*/}"
done
th_result hk-x-tmp-removed "$([ -z "$th_x_left" ] || printf ' 一時のものが残った（%s）' "$th_x_left")"
th_pycheck hk-x-tmp-mkdir-fails 2 '判定の一時ファイルを作れません' - 'DRIVE_FILES={"fail":".guard-tmp."}'

# ---- X4: PATH の除外の綴りの比べ（L-3・L-4）。MSYS・Cygwin は、mount の表の綴り（/tmp/…）の項目も Windows の綴りの場所と比べる。Windows と macOS の
# 綴りの比べは大文字小文字によらない ----
mkdir -p -- "$TH_TMP/x4/bin"
case ${OSTYPE:-} in
  msys* | cygwin*)
    th_native "$TH_TMP/x4"
    th_result hk-x-alias "$(th_calls "{\"calls\":[[\"pathMarked\",[\"$TH_TMP/x4/bin\"],\"$TH_HOME\",[\"$TH_NATIVE\"]],[\"pathMarked\",[\"/usr/bin\"],\"$TH_HOME\",[\"$TH_NATIVE\"]]]}" '[true,false]')"
    ;;
esac
TH_X_PLACES='[["under","/Users/A/.CLAUDE/x","/users/a/.claude"]]'
th_result hk-x-alias-and-case "$(for th_x_system in darwin windows; do th_calls "{\"system\":\"$th_x_system\",\"calls\":$TH_X_PLACES}" '[true]'; done; th_calls "{\"system\":\"posix\",\"calls\":$TH_X_PLACES}" '[false]')"
# canary の段の PATH の印（places.mjs の pathMarked）の綴り: . か .. の段がある絶対の項目（/./・/../ を含む・末尾が /. か /..）は印を付ける（止めすぎの
# 側。ファイルシステムで解かない）。WSL が Windows のドライブを置く /mnt/<ドライブ>/ の下どうしは、Windows でない OS でも大文字小文字によらずに
# 除く場所と比べる（NTFS の既定）。/mnt の外は区別する
th_x_flags() {
  # 残りの引数（「項目|場所|印」の並び）を、posix の規則の pathMarked の呼び出しにして確かめる
  local row calls= want= rest
  for row in "$@"; do
    rest=${row#*|}
    calls="$calls,[\"pathMarked\",[\"${row%%|*}\"],\"/home/u\",[\"${rest%|*}\"]]"
    want="$want,${rest##*|}"
  done
  th_calls "{\"system\":\"posix\",\"calls\":[${calls#,}]}" "[${want#,}]"
}
th_result hk-x-path-flag-spelling "$(th_x_flags '/usr/bin|/nowhere/x|false' '/usr/./bin|/nowhere/x|true' '/usr/../usr/bin|/nowhere/x|true' '/usr/bin/.|/nowhere/x|true' \
  '/usr/bin/..|/nowhere/x|true' '/c/x/../y|/nowhere/x|true' '/usr/bin/.hidden|/nowhere/x|false' '/usr/..bin|/nowhere/x|false' \
  '/mnt/c/users/a/repo/bin|/mnt/c/Users/A/Repo|true' '/mnt/c/Users/A/Repo/bin|/mnt/c/users/a/repo|true' '/MNT/c/Users/A/Repo/bin|/mnt/c/Users/A/Repo|false' \
  '/mnt/c/Users/A/Other/bin|/mnt/c/Users/A/Repo|false' '/home/a/repo/bin|/home/A/repo|false' '/home/A/repo/bin|/home/A/repo|true')"

# ---- X4b: 時間切れの記録（guard.mjs の logLate）の tool_use_id は、入力の全体が先頭に収まり、その綴りが入力の最上位の鍵と確かめられたときだけ
# 書く（tool_input の入れ子の同じ名前の鍵の値と、先頭に収まらない入力からは書かずに null）----
th_x_reset
th_fresh_window
th_x_late() {
  # $1 行の ID  $2 session_id の後ろの入力（JSON の欄）  $3 期待の tool_use_id の欄の値。残りが無い締め切りで、時間切れの記録を書かせる
  th_raw "{\"session_id\":\"$TH_SID\",$2}"
  th_pycheck "$1" 2 'フックの判定が時間内に終わりませんでした' deny.deadline DRIVE_LIMIT=6500
  if th_has_python; then
    th_result "$1-value" "$([[ $TH_LOG_LAST == *"\"tool_use_id\":$3}" ]] || printf ' 記録の行が違う（%s）' "$TH_LOG_LAST")"
  fi
}
th_x_late hk-x-deadline-tool-use-id '"tool_name":"Edit","tool_input":{"file_path":"x"},"tool_use_id":"toolu_top"' '"toolu_top"'
th_x_late hk-x-deadline-nested-id '"tool_name":"Edit","tool_input":{"file_path":"x","tool_use_id":"toolu_nested"}' null
th_repeat 5000
th_x_late hk-x-deadline-beyond-4k '"tool_name":"Edit","tool_input":{"file_path":"'"$TH_TEXT"'"},"tool_use_id":"toolu_top"' null
th_x_late hk-x-deadline-two-ids '"tool_name":"Edit","tool_use_id":"toolu_a","tool_input":{"tool_use_id":"toolu_b"}' null

# ---- X5: 記録した python を起動する前に環境を掃除する（Info の (a)。診断区間の前の canary の段も、bb.sh と同じ集合を消す）----
th_x_reset
th_write_pending "$TH_RUN" "$TH_NONCE"
th_write_venv_json "$TH_RUN" "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM"
th_bash_input "$TH_B02"
TH_PLUG=$TH_FAKE_ENV
th_pycheck hk-x-scrub-before-externals 0 - - "$TH_X_ENV" "$TH_X_ARG" "GIT_DIR=x" "LD_X=y" "HTTPS_PROXY=z" "SSL_CERT_FILE=w"
TH_PLUG=$TH_ROOT_ENV
if th_has_python; then
  th_x_env=
  [ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_x_env <"$TH_TMP/env.dump"
  th_result hk-x-scrub-before-externals-env "$([ -n "$th_x_env" ] || printf ' python を起動していない'; case $th_x_env in *GIT_DIR=* | *LD_X=* | *HTTPS_PROXY=* | *SSL_CERT_FILE=*) printf ' 消す集合が python に渡った' ;; esac)"
fi

# ---- X6: seal.sh release も、外部の命令（ここでは mv）を起動する前に環境を掃除する（区切り 2。X5 と同じ集合）。端末の確かめを通した形にし、command を
# 差し替えて、mv の呼び出しの時点の環境を書き出す ----
th_x_reset
th_write_seal "$TH_RUN"
(cd "$TH_RUN_CWD" && unset CLAUDE_PROJECT_DIR CLAUDECODE && export HOME="$TH_HOME" USERPROFILE="$TH_HOME" TH_ENV_DUMP="$TH_TMP/env.dump" GIT_DIR=x LD_X=y HTTPS_PROXY=z SSL_CERT_FILE=w &&
  exec "$BASH" -p -c 'source "$1" --source-only || exit 99; command() { if [ "$1" = -p ] && [ "$2" = mv ]; then export -p >"$TH_ENV_DUMP"; return 1; fi; builtin command "$@"; }; seal_tty_ok() { return 0; }; seal_main release' th-x6 "$TH_HOOKS/seal.sh" <<<"${TH_SID:0:8}") >/dev/null 2>&1
th_x_env=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_x_env <"$TH_TMP/env.dump"
th_result hk-x-seal-scrub-before-externals "$([ -n "$th_x_env" ] || printf ' mv を起動していない'; case $th_x_env in *GIT_DIR=* | *LD_X=* | *HTTPS_PROXY=* | *SSL_CERT_FILE=*) printf ' 消す集合が外部の命令に渡った' ;; esac)"

# ======== A: サブエージェントの読み取りの範囲（H-2。LD-131 の補い）========
# 診断区間の中で、"agent_id" の鍵の形がある Read・Grep・Glob は Node.js の段の高速経路で通さず、python の段が、パスの欄の実体パスが診断区間の印の
# target_realpath か作業フォルダ（work.root）の下のときだけ通す（ほかは deny.agent_read_scope。理由文に場所を書かない）。agent_id の
# 無い呼び出しは今のまま（高速経路。hook.jsonl は増えない）
th_dir_link() {
  # $1 先  $2 リンク。フォルダのシンボリックリンク、作れなければ python で、Windows は junction（権限が要らない）、ほかの OS はシンボリック
  # リンクを作る。作れたら 0
  local target
  ln -s "$1" "$2" 2>/dev/null && [ -L "$2" ] && return 0
  # Git Bash の ln -s は権限が無いと先の写しを作るので、リンクでなければ写しごと外す（$2 は試験の一時フォルダの下）
  rm -rf -- "$2" 2>/dev/null
  th_has_python || return 1
  th_native "$1"
  target=$TH_NATIVE
  th_native "$2"
  "$TH_PY" -I -B -c 'import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import os
try:
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(sys.argv[1], sys.argv[2])
    else:
        os.symlink(sys.argv[1], sys.argv[2], target_is_directory=True)
except (OSError, AttributeError, ImportError):
    sys.exit(1)
sys.exit(0)' "$target" "$TH_NATIVE" >/dev/null 2>&1
}
th_make_home
mkdir -p -- "$TH_TMP/a-cust/acme/target/src" "$TH_TMP/a-cust/other" "$TH_TMP/a-uhome/.ssh"
printf 'x\n' >"$TH_TMP/a-cust/acme/target/src/a.py"
printf 'other customer\n' >"$TH_TMP/a-cust/other/report.md"
printf 'k\n' >"$TH_TMP/a-uhome/.ssh/id_rsa"
th_native "$TH_TMP/a-cust/acme/target"
TH_A_TARGET=$TH_NATIVE
th_native "$TH_TMP/a-cust/other"
TH_A_OTHER=$TH_NATIVE
th_native "$TH_TMP/a-uhome"
TH_A_UHOME=$TH_NATIVE
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))" "$TH_SID" "\"$TH_A_TARGET\""
TH_A_WORK="$TH_BASE/work/$TH_RUN"
mkdir -p -- "$TH_A_WORK/packets"
printf '{}\n' >"$TH_A_WORK/packets/p1.json"
TH_A_MSG='サブエージェントの読み取り'
th_agent_input Read "{\"file_path\":\"$TH_A_TARGET/src/a.py\"}" "$TH_A_TARGET"
th_pycheck hk-a-read-target 0 - allow.fast
th_agent_input Read "{\"file_path\":\"$TH_A_WORK/packets/p1.json\"}" "$TH_A_TARGET"
th_pycheck hk-a-read-work 0 - allow.fast
th_agent_input Read '{"file_path":"src/a.py"}' "$TH_A_TARGET"
th_pycheck hk-a-read-relative 0 - allow.fast
th_agent_input Read "{\"file_path\":\"$TH_A_OTHER/report.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-read-other 2 "$TH_A_MSG" deny.agent_read_scope
th_result hk-a-read-other-no-place "$([[ $TH_ERR != *"$TH_A_OTHER"* && $TH_ERR != *"$TH_A_TARGET"* && $TH_ERR != *"$TH_A_WORK"* ]] || printf ' 理由文に場所がある')"
th_agent_input Read "{\"file_path\":\"$TH_A_UHOME/.ssh/id_rsa\"}" "$TH_A_TARGET"
th_pycheck hk-a-read-ssh 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Read "{\"file_path\":\"$TH_BASE/control/$TH_SID/window.json\"}" "$TH_A_TARGET"
th_pycheck hk-a-read-control 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Read '{"file_path":"../../other/report.md"}' "$TH_A_TARGET"
th_pycheck hk-a-read-relative-up 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Grep '{"pattern":"x"}' "$TH_A_TARGET"
th_pycheck hk-a-grep-cwd 0 - allow.fast
th_agent_input Grep '{"pattern":"x"}' "$TH_A_UHOME"
th_pycheck hk-a-grep-cwd-home 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Glob "{\"pattern\":\"**/*.py\",\"path\":\"$TH_A_TARGET\"}" "$TH_A_TARGET"
th_pycheck hk-a-glob-target 0 - allow.fast
th_agent_input Glob "{\"pattern\":\"*/../../*\",\"path\":\"$TH_A_TARGET\"}" "$TH_A_TARGET"
th_pycheck hk-a-glob-up 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Glob "{\"pattern\":\"{.,.}{.,.}/*\",\"path\":\"$TH_A_TARGET\"}" "$TH_A_TARGET"
th_pycheck hk-a-glob-brace-dots 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Glob "{\"pattern\":\"$TH_A_OTHER/*\"}" "$TH_A_TARGET"
th_pycheck hk-a-glob-absolute-other 2 "$TH_A_MSG" deny.agent_read_scope
# 鍵の形は空白を挟んでも当たる。入れ子の鍵は python の段に回る（python の段は最上位だけを見るので、メインのモデルの呼び出しとして通す）
th_agent_input Read "{\"file_path\":\"$TH_A_OTHER/report.md\"}" "$TH_A_TARGET" '"agent_id" : '
th_pycheck hk-a-key-spaces 2 "$TH_A_MSG" deny.agent_read_scope
th_input Read "{\"file_path\":\"$TH_A_OTHER/report.md\",\"agent_id\":\"a1\"}" "$TH_SID" "$TH_A_TARGET"
th_pycheck hk-a-key-nested 0 - allow.fast
# agent_id の無い呼び出しは今のまま（高速経路。値の文字列の中の綴りは鍵でない）
th_input Read "{\"file_path\":\"$TH_A_OTHER/report.md\"}" "$TH_SID" "$TH_A_TARGET"
th_check hk-a-main-other 0 - -
th_json_str '"agent_id":"a1"'
th_input Grep "{\"pattern\":\"$TH_JSON\",\"path\":\"$TH_A_OTHER\"}" "$TH_SID" "$TH_A_TARGET"
th_check hk-a-main-value-mention 0 - -
# 高速許可のほかの道具は、診断区間の中では agent_id があっても通す（範囲を見るのは Read・Grep・Glob だけ）。"agent_id" の鍵の形がある入力と
# 全体が先頭 4 KB に収まらない入力は、印の期限の内と確かめてから Node.js の段で通す（L-1。期限切れの印と封印のときは K の行が止める）
th_agent_input ToolSearch '{"query":"x"}' "$TH_A_TARGET"
th_check hk-a-toolsearch 0 - -
th_repeat 5000
th_input ToolSearch "{\"query\":\"$TH_TEXT\"}" "$TH_SID" "$TH_A_TARGET"
th_check hk-a-toolsearch-beyond-4k 0 - -
# リンク（Windows は junction）で外へ出る読み取りは止め、中に留まるリンクは通す（realpath の後で包含を見る）
th_link_missing() {
  # $1 行の ID。I-d（LD-131 の補い 2）: フォルダのリンクを作れるはずの環境（Windows でない OS のシンボリックリンク・Windows の junction）で
  # 作れなければ失敗にする（空の合格を避ける）。Windows で python が無い（th_dir_link は junction を python で作る）ときは未実施
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*)
      if ! th_has_python; then
        th_skip "$1" "junction を作る python が無い（引数で渡す）"
        return 0
      fi
      ;;
  esac
  TH_ERR=
  th_result "$1" " フォルダのリンクを作れるはずの環境で作れない"
}
if th_dir_link "$TH_TMP/a-cust/other" "$TH_TMP/a-cust/acme/target/link-out"; then
  th_agent_input Read "{\"file_path\":\"$TH_A_TARGET/link-out/report.md\"}" "$TH_A_TARGET"
  th_pycheck hk-a-link-out-read 2 "$TH_A_MSG" deny.agent_read_scope
  th_agent_input Grep "{\"pattern\":\"x\",\"path\":\"$TH_A_TARGET/link-out\"}" "$TH_A_TARGET"
  th_pycheck hk-a-link-out-grep 2 "$TH_A_MSG" deny.agent_read_scope
  th_agent_input Glob "{\"pattern\":\"link-out/*\",\"path\":\"$TH_A_TARGET\"}" "$TH_A_TARGET"
  th_pycheck hk-a-link-out-glob 2 "$TH_A_MSG" deny.agent_read_scope
  th_input Read "{\"file_path\":\"$TH_A_TARGET/link-out/report.md\"}" "$TH_SID" "$TH_A_TARGET"
  th_check hk-a-link-out-main 0 - -
else
  th_link_missing hk-a-link-out
fi
if th_dir_link "$TH_TMP/a-cust/acme/target/src" "$TH_TMP/a-cust/acme/target/link-in"; then
  th_agent_input Read "{\"file_path\":\"$TH_A_TARGET/link-in/a.py\"}" "$TH_A_TARGET"
  th_pycheck hk-a-link-in 0 - allow.fast
else
  th_link_missing hk-a-link-in
fi
# H-2 の例外（メインの決定）: 関門の文書（フックの CLAUDE_PLUGIN_ROOT を実体パスに解いた根の下の references/verify/gate.md）だけは、
# 実体パスの完全一致で通す。同じフォルダのほかのファイル・プラグインの根のほかのファイル・フォルダ（Grep・Glob）・同じ名前の別のファイルは止める
th_unlink_dir() {
  # $1 フォルダのリンク（シンボリックリンクか Windows の junction）。リンクそのものだけを外す（先に触れない。rm に -r を付けないので
  # フォルダは消さない）。残れば python の os.rmdir（junction はリンクだけを外す）で外す
  rm -f -- "$1" 2>/dev/null
  if { [ -e "$1" ] || [ -L "$1" ]; } && th_has_python; then
    th_native "$1"
    "$TH_PY" -I -B -c 'import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import os
os.rmdir(sys.argv[1])' "$TH_NATIVE" >/dev/null 2>&1
  fi
}
TH_A_VERIFY="$TH_ROOT_ENV/references/verify"
th_agent_input Read "{\"file_path\":\"$TH_A_VERIFY/gate.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-read 0 - allow.fast
th_agent_input Read "{\"file_path\":\"$TH_A_VERIFY/agent-output.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-sibling 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Read "{\"file_path\":\"$TH_A_VERIFY/CLAUDE.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-claude-md 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Read "{\"file_path\":\"$TH_ROOT_ENV/README.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-plugin-readme 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Grep "{\"pattern\":\"x\",\"path\":\"$TH_A_VERIFY\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-grep-folder 2 "$TH_A_MSG" deny.agent_read_scope
th_agent_input Glob "{\"pattern\":\"*.md\",\"path\":\"$TH_A_VERIFY\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-glob-folder 2 "$TH_A_MSG" deny.agent_read_scope
mkdir -p -- "$TH_TMP/a-cust/other/fake"
printf 'not the gate\n' >"$TH_TMP/a-cust/other/fake/gate.md"
th_agent_input Read "{\"file_path\":\"$TH_A_OTHER/fake/gate.md\"}" "$TH_A_TARGET"
th_pycheck hk-a-gate-fake 2 "$TH_A_MSG" deny.agent_read_scope
# 対象の外に置いた、関門の文書のフォルダを指すリンク: gate.md は実体パスで決まって通り、ほかのファイルは止める。リンクは使った後に
# リンクそのものだけを外す（外せないか、先の文書が無くなれば失敗にする）
if th_dir_link "$TH_PLUGIN/references/verify" "$TH_TMP/a-cust/other/vlink"; then
  th_agent_input Read "{\"file_path\":\"$TH_A_OTHER/vlink/gate.md\"}" "$TH_A_TARGET"
  th_pycheck hk-a-gate-link 0 - allow.fast
  th_agent_input Read "{\"file_path\":\"$TH_A_OTHER/vlink/agent-output.md\"}" "$TH_A_TARGET"
  th_pycheck hk-a-gate-link-sibling 2 "$TH_A_MSG" deny.agent_read_scope
  th_unlink_dir "$TH_TMP/a-cust/other/vlink"
  th_result hk-a-gate-link-removed "$([ ! -e "$TH_TMP/a-cust/other/vlink" ] && [ ! -L "$TH_TMP/a-cust/other/vlink" ] && [ -f "$TH_PLUGIN/references/verify/gate.md" ] || printf ' リンクを外せないか、先の文書が無い')"
else
  th_link_missing hk-a-gate-link
fi
# 診断区間の印の target_realpath が無い（B05 の前）ときは、対象の中でも止める。agent_id の無い呼び出しは今のまま
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_agent_input Read "{\"file_path\":\"$TH_A_TARGET/src/a.py\"}" "$TH_A_TARGET"
th_pycheck hk-a-target-null 2 "$TH_A_MSG" deny.agent_read_scope
th_input Read "{\"file_path\":\"$TH_A_TARGET/src/a.py\"}" "$TH_SID" "$TH_A_TARGET"
th_check hk-a-target-null-main 0 - -

# ======== F: B01 → B02（フック）→ B03 → 診断区間の中 → B32 の流れ（core・entry とつながること）========
# LD-129 の (2): B01 は bb.sh の環境の、B03 はフックの環境の CLAUDE_CODE_ENTRYPOINT（canary の記録の hook_entrypoint）が一覧に無いと
# 止めるので、B01 と canary の行に CLI のセッションの値を渡す（親の環境の値に頼らない。th_spawn はフックの行の親の値を外す）
th_flow() {
  local out re rc fire_entry run nonce cmd
  th_make_home
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" CLAUDE_CODE_ENTRYPOINT=cli "$BASH" "$TH_BB" session start --mode audit 2>"$TH_TMP/flow.err")
  rc=$?
  re='"command":"bash \\"([^"\\]+)\\" canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce ([0-9a-f]{32})"'
  if [ "$rc" != 0 ] || ! [[ $out =~ $re ]]; then
    th_result hk-f-start " session start が終了コード $rc（${out:0:200}）"
    return 0
  fi
  fire_entry=${BASH_REMATCH[1]}
  run=${BASH_REMATCH[2]}
  nonce=${BASH_REMATCH[3]}
  th_result hk-f-start ""
  th_bash_input "bash \"$fire_entry\" canary fire --run $run --nonce $nonce" ',"timeout":600000'
  th_check hk-f-canary-denied 2 'フックの自己確認です。想定どおり止めました' '' CLAUDE_CODE_ENTRYPOINT=cli
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow.err")
  th_result hk-f-check-confirmed "$([[ $out == *'"hook":"confirmed"'* ]] || printf ' canary check が confirmed でない（%s）' "${out:0:300}")"
  th_result hk-f-window-opened "$([ -f "$TH_BASE/control/$TH_SID/window.json" ] || printf ' 診断区間の印が無い')"
  # LD-87 の (1): 診断区間を始めるときに封印を置く
  th_result hk-f-seal-placed "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 封印が無い')"
  # LD-87 の (5): B03 は診断区間の許可形に無い。bb.sh で 2 回目を実行しても使い方の誤り（終了コード 2）で、状態を変えない
  th_bash_input "bash \"$fire_entry\" canary check --run $run --nonce $nonce"
  th_check hk-f-b03-in-window 2 '診断区間の中で使えるのは bb.sh 経由だけ' deny.bash_form
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow.err")
  rc=$?
  th_result hk-f-b03-twice "$([ "$rc" = 2 ] && [[ $out == *'1 回だけ'* ]] || printf ' 2 回目の canary check が終了コード %s（%s）' "$rc" "${out:0:200}")"
  th_result hk-f-b03-twice-window-kept "$([ -f "$TH_BASE/control/$TH_SID/window.json" ] || printf ' 2 回目の canary check で診断区間の印が消えた')"
  th_bash_input "bash \"$fire_entry\" args validate --run $run --inbox args.txt" ',"timeout":600000'
  th_check hk-f-b04-allowed 0 - allow.form.B04
  th_json_str "$TH_BASE/work/$run/inbox/args.txt"
  th_input Write "{\"file_path\":\"$TH_JSON\",\"content\":\"\"}"
  th_check hk-f-write-allowed 0 - allow.write
  th_input Edit '{"file_path":"x"}'
  th_check hk-f-edit-denied 2 '常に止めます' deny.edit_family
  cmd="bash \"$fire_entry\" window close --run $run"
  th_bash_input "$cmd"
  th_check hk-f-close-allowed 0 - -
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" window close --run "$run" 2>>"$TH_TMP/flow.err")
  th_result hk-f-closed "$([[ $out == *'"closed":1'* ]] || printf ' window close の件数が違う（%s）' "${out:0:200}")"
  # LD-87 の (2): 診断区間を終えた後は封印のモード（Edit は止まり、Read と封印した実行の B31 は通る）
  th_input Edit '{"file_path":"x"}'
  th_check hk-f-after-close 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"x"}'
  th_check hk-f-after-close-read 0 - -
  th_bash_input "bash \"$fire_entry\" session end --run $run"
  th_check hk-f-after-close-b31 0 - -
  (cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" session end --run "$run" >/dev/null 2>>"$TH_TMP/flow.err")
  # B31 の後も封印は残る（外すのは SessionEnd のフックと利用者の手動の操作だけ）
  th_result hk-f-ended-seal-kept "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' B31 の後に封印が無い')"
  th_input Edit '{"file_path":"x"}'
  th_check hk-f-after-end 2 "$TH_SEAL_MSG" -
}
th_flow_tool_env() {
  # LD-89 の (1)(5): bb.sh を起動する Bash の道具の側にだけ BASH_ENV があるとき、フックの canary が通っても B03 は診断区間を始めない
  local out re rc fire_entry run nonce
  th_make_home
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" CLAUDE_CODE_ENTRYPOINT=cli "$BASH" "$TH_BB" session start --mode audit 2>"$TH_TMP/flow2.err")
  rc=$?
  re='"command":"bash \\"([^"\\]+)\\" canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce ([0-9a-f]{32})"'
  if [ "$rc" != 0 ] || ! [[ $out =~ $re ]]; then
    th_result hk-f2-start " session start が終了コード $rc（${out:0:200}）"
    return 0
  fi
  fire_entry=${BASH_REMATCH[1]}
  run=${BASH_REMATCH[2]}
  nonce=${BASH_REMATCH[3]}
  th_bash_input "bash \"$fire_entry\" canary fire --run $run --nonce $nonce" ',"timeout":600000'
  th_check hk-f2-canary-denied 2 'フックの自己確認です。想定どおり止めました' '' CLAUDE_CODE_ENTRYPOINT=cli
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" BASH_ENV="$TH_EMPTY_ENV" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow2.err")
  th_result hk-f2-not-confirmed "$([[ $out == *'"hook":"not_confirmed"'* && $out == *'"detail":"env_flags"'* && $out == *'HOOK_NOT_CONFIRMED'* ]] || printf ' canary check が診断区間を始めない形でない（%s）' "${out:0:300}")"
  th_result hk-f2-display-names "$([[ $out == *'Bash の道具の環境に BASH_ENV がある'* ]] || printf ' 表示に BASH_ENV の名前が無い（%s）' "${out:0:300}")"
  th_result hk-f2-no-window "$([ ! -e "$TH_BASE/control/$TH_SID/window.json" ] && [ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 診断区間の印か封印ができた')"
  (cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" session end --run "$run" >/dev/null 2>>"$TH_TMP/flow2.err")
}
th_flow_hook_path() {
  # フックの環境の PATH に . があると、canary の段（ランチャー → 入口 → guard.mjs → guard.py）が PATH の印 R を canary の記録に残し、
  # B03（bb.sh の canary check）は診断区間を始めず、封印も置かない（HOOK_NOT_CONFIRMED。細目は env_flags。表示に PATH の 1 行）。
  # 項目の無い PATH で今のまま始めることは、th_flow の hk-f-check-confirmed・hk-f-window-opened が確かめる
  local out re rc fire_entry run nonce
  th_make_home
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" CLAUDE_CODE_ENTRYPOINT=cli "$BASH" "$TH_BB" session start --mode audit 2>"$TH_TMP/flow3.err")
  rc=$?
  re='"command":"bash \\"([^"\\]+)\\" canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce ([0-9a-f]{32})"'
  if [ "$rc" != 0 ] || ! [[ $out =~ $re ]]; then
    th_result hk-f3-start " session start が終了コード $rc（${out:0:200}）"
    return 0
  fi
  fire_entry=${BASH_REMATCH[1]}
  run=${BASH_REMATCH[2]}
  nonce=${BASH_REMATCH[3]}
  th_bash_input "bash \"$fire_entry\" canary fire --run $run --nonce $nonce" ',"timeout":600000'
  th_check hk-f3-canary-denied 2 'フックの自己確認です。想定どおり止めました' '' CLAUDE_CODE_ENTRYPOINT=cli "PATH=.:$PATH"
  th_canary_file
  th_result hk-f3-canary-path-flag "$([[ $TH_CANARY == *'"env_flags":"R"'* ]] || printf ' canary の記録に PATH の印が無い（%s）' "${TH_CANARY:0:200}")"
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow3.err")
  th_result hk-f3-not-confirmed "$([[ $out == *'"hook":"not_confirmed"'* && $out == *'"detail":"env_flags"'* && $out == *'HOOK_NOT_CONFIRMED'* ]] || printf ' canary check が診断区間を始めない形でない（%s）' "${out:0:300}")"
  th_result hk-f3-display-path "$([[ $out == *'フックの環境の PATH に'* ]] || printf ' 表示に PATH の 1 行が無い（%s）' "${out:0:300}")"
  th_result hk-f3-no-window "$([ ! -e "$TH_BASE/control/$TH_SID/window.json" ] && [ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 診断区間の印か封印ができた')"
  (cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" session end --run "$run" >/dev/null 2>>"$TH_TMP/flow3.err")
}
th_flow_other_home() {
  # フックのホーム（OS のアカウント。ここでは台の DRIVE_HOME）と、bb.sh のホーム（環境変数）が違うとき: B01 は、どちらのホームにも何も作らずに
  # 止める（守りも封印も無いまま診断を進めない）。B01 の後で違う場所になったとき（B01 だけを、同じ場所とみなして始める）は、B01 の pending が
  # フックに見えないので、フックは canary（B02）を止めず、B03 は診断区間を始めない（HOOK_NOT_CONFIRMED）。診断区間の印と封印は、どちらの
  # ホームにも置かれない
  local out re rc run nonce other
  th_make_home
  other=$TH_HOME
  th_make_home
  out=$(cd "$TH_TMP/cwd" && HOME="$other" USERPROFILE="$other" DRIVE_HOME="$TH_HOME" CLAUDE_CODE_ENTRYPOINT=cli "$BASH" "$TH_BB" session start --mode audit 2>"$TH_TMP/flow4.err")
  rc=$?
  th_result hk-f4-refused "$([ "$rc" = 13 ] && [[ $out == *'アカウントのホームと同じ場所だと確かめられない'* ]] || printf ' session start が、ホームの違いで止まらない（終了コード %s・%s）' "$rc" "${out:0:200}")"
  th_result hk-f4-refused-nothing-made "$(for th_f in "$TH_HOME" "$other"; do [ -e "$th_f/.claude" ] && printf ' ホームの下に記録ができた'; done)"
  out=$(cd "$TH_TMP/cwd" && HOME="$other" USERPROFILE="$other" CLAUDE_CODE_ENTRYPOINT=cli "$BASH" "$TH_BB" session start --mode audit 2>"$TH_TMP/flow4.err")
  rc=$?
  re='"command":"(bash \\"[^"\]+\\" canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce ([0-9a-f]{32}))"'
  if [ "$rc" != 0 ] || ! [[ $out =~ $re ]]; then
    th_result hk-f4-start " session start が終了コード $rc（${out:0:200}）"
    return 0
  fi
  run=${BASH_REMATCH[2]}
  nonce=${BASH_REMATCH[3]}
  th_unescape "${BASH_REMATCH[1]}"
  th_bash_input "$TH_TEXT" ',"timeout":600000'
  th_check hk-f4-canary-not-seen 0 - '' CLAUDE_CODE_ENTRYPOINT=cli "HOME=$other" "USERPROFILE=$other"
  (cd "$TH_TMP/cwd" && HOME="$other" USERPROFILE="$other" "$BASH" "$TH_BB" canary fire --run "$run" --nonce "$nonce" >/dev/null 2>>"$TH_TMP/flow4.err")
  rc=$?
  th_result hk-f4-canary-passed "$([ "$rc" = 13 ] || printf ' canary fire の終了コードが %s（期待 13）' "$rc")"
  out=$(cd "$TH_TMP/cwd" && HOME="$other" USERPROFILE="$other" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow4.err")
  th_result hk-f4-not-confirmed "$([[ $out == *'"hook":"not_confirmed"'* && $out == *'HOOK_NOT_CONFIRMED'* ]] || printf ' canary check が診断区間を始めない形でない（%s）' "${out:0:300}")"
  th_result hk-f4-no-window "$(for th_f in "$TH_HOME" "$other"; do for th_c in "$th_f/.claude/.local/plugins/anaguma/control/"*/window.json "$th_f/.claude/.local/plugins/anaguma/control/"*/seal.json; do [ -e "$th_c" ] && printf ' 診断区間の印か封印ができた'; done; done)"
  (cd "$TH_TMP/cwd" && HOME="$other" USERPROFILE="$other" "$BASH" "$TH_BB" session end --run "$run" >/dev/null 2>>"$TH_TMP/flow4.err")
}
TH_RUNNER=launch
TH_IN_CWD=$TH_CWD_JSON
if th_has_python; then
  th_stage
  TH_PLUG=$TH_COPY
  TH_BB="$TH_COPY/scripts/entry/bb.sh"
  th_flow
  th_flow_tool_env
  th_flow_hook_path
  th_flow_other_home
  TH_PLUG=$TH_ROOT_ENV
else
  th_skip hk-f "B01 からの流れ（python が無い）"
fi

printf 'test_hooks.sh: 成功 %d・失敗 %d・未実施 %d・参考 %d\n' "$TH_OK" "$TH_NG" "$TH_SKIP" "$TH_REF"
if [ "$TH_NG" -eq 0 ] && [ "$TH_SKIP" -eq 0 ]; then
  exit 0
fi
exit 1
