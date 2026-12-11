#!/usr/bin/env bash
# フックの試験（08-impl-contracts の 7.5。AC-11・AC-12・INV-48・UX-6。付録 D の 1）
#   bash test_hooks.sh [<記録した venv の python>]
# HOME（Windows は USERPROFILE も）を一時フォルダに差し替えて制御面を作り、hooks.json の command（bash -c）と
# guard.sh を起動する。各行で、終了コード・標準出力の空・標準エラー・記録（canary.json・witness・hook.jsonl の行）を
# 確かめる（無出力を成功と取り違えないよう、記録も確かめる）。入力は書き手（cat）からパイプで渡し、
# 書き手の SIGPIPE は判定に使わない（U-13・LD-50）
# guard.py が要る行は引数の python を使う。無ければその行を「未実施」と出して失敗として数える
# 終了コード: 0 = 全件成功、1 = 失敗か未実施がある。jq を使わない。bash 3.2 の書き方に限る

umask 077
LC_ALL=C
IFS=$' \t\n'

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

# ---- 場所 ----
th_self=${BASH_SOURCE[0]}
th_self=${th_self//\\//}
case $th_self in
  /* | [A-Za-z]:/*) ;;
  *) th_self="$PWD/$th_self" ;;
esac
TH_HOOKS=${th_self%/tests/test_hooks.sh}
TH_GUARD="$TH_HOOKS/guard.sh"
TH_PLUGIN=${TH_HOOKS%/references/scripts/hooks}
TH_HOOKS_JSON="$TH_PLUGIN/hooks/hooks.json"
TH_BB="$TH_PLUGIN/references/scripts/entry/bb.sh"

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
# TH_RUNNER: hook（hooks.json の command を bash -c で）か guard（guard.sh を直接。TH_GUARD_ARG を第 1 引数に）か guardfn（guard.sh を
# 読み込み、締め切り GUARD_DEADLINE_S を TH_DEADLINE に差し替えてから guard_main を呼ぶ。LD-121 の行だけが使う）
TH_RUNNER=hook
TH_GUARD_ARG=
TH_DEADLINE=20

th_spawn() {
  (
    # 親の環境（Claude Code・Desktop の端末から回したとき）の値を混ぜない（rev-impl-tests の th_spawn の段落）。要る行は指定で渡す
    unset CLAUDE_PROJECT_DIR CLAUDE_PLUGIN_ROOT CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ATTENDED CLAUDE_CODE_REMOTE
    export HOME="$TH_HOME"
    export USERPROFILE="$TH_HOME"
    export CLAUDE_PLUGIN_ROOT="$TH_ROOT_ENV"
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
    case $TH_RUNNER in
      guard) th_argv=("$BASH" -p "$TH_GUARD" "$TH_GUARD_ARG") ;;
      guardfn) th_argv=("$BASH" -p -c 'source "$1" --source-only || exit 99; GUARD_DEADLINE_S=$2; SECONDS=${TH_SECONDS_SET:-0}; eval "${TH_MUTATE:-}"; shift 2; guard_main "$@"' th-guard "$TH_GUARD" "$TH_DEADLINE" "$TH_GUARD_ARG") ;;
      *) th_argv=("$BASH" -c "$TH_CMD") ;;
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
  # 残り: 環境の指定（名前=値 / -名前 / +名前=値〔env で渡す〕）。止めた行（2）の理由文には許可形の命令を書かない（LD-56 の (1)）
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
th_input() {
  # $1 tool_name  $2 tool_input（JSON）  [$3 session_id]  [$4 cwd の値]  → TH_IN
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"tool_use_id":"toolu_test"}' \
    "${3:-$TH_SID}" "${4:-x}" "$1" "$2" >"$TH_IN"
}

th_agent_input() {
  # $1 tool_name  $2 tool_input（JSON）  [$3 cwd の値]  [$4 agent_id の鍵の綴り（既定は "agent_id":）]  → TH_IN
  # H-2・L-1（LD-131 の補い）: サブエージェントの呼び出しの形（観測〔vchecks/A・H〕の鍵の並び。permission_mode の後に agent_id・agent_type）
  local key=${4:-}
  [ -n "$key" ] || key='"agent_id":'
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default",%s"a329dd7b878100ed6","agent_type":"bug-bounty:static-reviewer","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"%s","tool_input":%s,"tool_use_id":"toolu_test"}' \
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
  # （mcp__workspace__bash の input_keys は command だけ。PowerShell は command と description だけ。LD-114 の (2)）
  th_json_str "$1"
  th_input "${2:-Bash}" "{\"command\":\"$TH_JSON\"${3:-}}"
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
  TH_BASE="$TH_HOME/.claude/.local/plugins/bug-bounty"
  TH_RUN_CWD="$TH_TMP/cwd"
}

th_write_venv_json() {
  # $1 run  $2 python  $3 pyvenv.cfg  $4 SHA-256（guard.sh が読む欄）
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
  # 期限の内側の窓（作成 10 秒前・期限 1,000 秒後）。$1 python（省略は引数の python。無ければ偽の python）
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
th_native "$TH_PLUGIN"
TH_ROOT_ENV=$TH_NATIVE
TH_ENTRY="$TH_ROOT_ENV/references/scripts/entry/bb.sh"
TH_ENTRY_OTHER="$TH_ROOT_ENV/references/scripts/entry/other/bb.sh"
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
# 偽の python（bash の段を python に頼らずに試す）: 終了コード 7・0・2 を返すもの、環境と引数を書き出して 0 を返すもの
printf '#!/bin/sh\nexit 7\n' >"$TH_TMP/fakebin/fakepy"
printf '#!/bin/sh\nexit 0\n' >"$TH_TMP/fakebin/fakepy0"
printf '#!/bin/sh\nexit 2\n' >"$TH_TMP/fakebin/fakepy2"
printf '#!/bin/sh\nenv >"$TH_ENV_DUMP"\nfor a in "$@"; do printf "[%%s]\\n" "$a"; done >"$TH_ARG_DUMP"\nexit 0\n' >"$TH_TMP/fakebin/envpy"
# LD-121 の行: 眠る偽の python（TERM と INT を無視するので kill が効かない。眠っている間は TH_SLOW_DIR に印を置く）と、標準エラーに
# 1 行を書いて 2 を返す偽の python
mkdir -p -- "$TH_TMP/slow"
printf '#!/bin/sh\ntrap "" TERM INT\n: >"%s/$$"\nsleep 9\nrm -f "%s/$$"\nexit 0\n' "$TH_TMP/slow" "$TH_TMP/slow" >"$TH_TMP/fakebin/slowpy"
printf '#!/bin/sh\nprintf "%%s\\n" "FAKE-PYTHON-LINE" >&2\nexit 2\n' >"$TH_TMP/fakebin/noisepy"
chmod +x "$TH_TMP/fakebin/date" "$TH_TMP/fakebin/fakepy" "$TH_TMP/fakebin/fakepy0" "$TH_TMP/fakebin/fakepy2" "$TH_TMP/fakebin/envpy" "$TH_TMP/fakebin/slowpy" "$TH_TMP/fakebin/noisepy" 2>/dev/null
th_native "$TH_TMP/fakebin/fakepy"
TH_FAKEPY=$TH_NATIVE
th_native "$TH_TMP/fakebin/fakepy0"
TH_FAKEPY0=$TH_NATIVE
th_native "$TH_TMP/fakebin/fakepy2"
TH_FAKEPY2=$TH_NATIVE
th_native "$TH_TMP/fakebin/envpy"
TH_ENVPY=$TH_NATIVE
th_native "$TH_TMP/fakebin/slowpy"
TH_SLOWPY=$TH_NATIVE
th_native "$TH_TMP/fakebin/noisepy"
TH_NOISEPY=$TH_NATIVE
: >"$TH_TMP/empty-env.sh"
th_native "$TH_TMP/empty-env.sh"
TH_EMPTY_ENV=$TH_NATIVE

# hooks.json の command を取り出す（"command": "..." の値を戻す）
th_hooks_content=
IFS= read -r -d '' th_hooks_content <"$TH_HOOKS_JSON"
th_re_cmd='"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
if [[ $th_hooks_content =~ $th_re_cmd ]] && th_unescape "${BASH_REMATCH[1]}"; then
  TH_CMD=$TH_TEXT
else
  printf 'NG 準備: hooks.json の command を読めない\n'
  exit 1
fi
th_result hk-cmd-001 "$(case $TH_CMD in *'exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh"'*'exit 0') ;; *) printf ' command の形が違う' ;; esac)"
th_cmd_after() {
  # $1 イベントの名前。hooks.json でその名前の鍵の後に最初に出る command の値を戻して TH_TEXT に入れる
  local rest=${th_hooks_content#*\"$1\"}
  [ "$rest" != "$th_hooks_content" ] || return 1
  [[ $rest =~ $th_re_cmd ]] && th_unescape "${BASH_REMATCH[1]}"
}
# 封印の SessionEnd・SessionStart のフック（LD-87 の (3)(4)）
TH_CMD_PRE=$TH_CMD
TH_CMD_END=
TH_CMD_START=
th_cmd_after SessionEnd && TH_CMD_END=$TH_TEXT
th_cmd_after SessionStart && TH_CMD_START=$TH_TEXT
# AskUserQuestion の回答を記録する PostToolUse のフック（LD-86 の (1)）
TH_CMD_POST=
th_cmd_after PostToolUse && TH_CMD_POST=$TH_TEXT
th_result hk-cmd-004 "$(case $TH_CMD_POST in *'/control/*/window.json "$h"/.claude/.local/plugins/bug-bounty/control/*/split.json; do if [ -e "$m" ] || [ -L "$m" ]; then BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" post; fi; done; exit 0') ;; *) printf ' PostToolUse の command の形が違う' ;; esac)"
# 12 の 3.4.4: 仮想マシンのシェルだけの PreToolUse の入り口（一段目なし。matcher は command_tools の side が vm の名前）
th_cmd_matcher() {
  # $1 matcher の名前。hooks.json でその matcher の項目の command の値を戻して TH_TEXT に入れる
  local rest=${th_hooks_content#*\"matcher\": \"$1\"}
  [ "$rest" != "$th_hooks_content" ] || return 1
  [[ $rest =~ $th_re_cmd ]] && th_unescape "${BASH_REMATCH[1]}"
}
TH_CMD_SPLIT=
th_cmd_matcher mcp__workspace__bash && TH_CMD_SPLIT=$TH_TEXT
th_result hk-cmd-006 "$(case $TH_CMD_SPLIT in 'f="${BASH_ENV+B}${ENV+E}"; BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "split$f"') ;; *) printf ' 仮想マシンのシェルの入り口の command の形が違う' ;; esac)"
th_result hk-cmd-007 "$(case $TH_CMD_PRE in *'"$h"/.claude/.local/plugins/bug-bounty/control/*/split.json '*) ;; *) printf ' PreToolUse の一段目に錨が無い' ;; esac; case $TH_CMD_END in *'"$h"/.claude/.local/plugins/bug-bounty/control/*/split.json; do'*) ;; *) printf ' SessionEnd の一段目に錨が無い' ;; esac)"
# LD-132 の補い（M-1 の (b)）: PreToolUse の一段目は /clear の持ち越しの記録（clear-handoff/ended）があるときも guard.sh を起動する
th_result hk-cmd-008 "$(case $TH_CMD_PRE in *'"$h"/.claude/.local/plugins/bug-bounty/clear-handoff/ended/*.json; do'*) ;; *) printf ' PreToolUse の一段目に持ち越しの記録が無い' ;; esac)"
# LD-92 の (3): 4 つのイベントとも、一段目の存在の判定は -e か -L（-f を使わない）
th_result hk-cmd-005 "$(for th_c in "$TH_CMD_PRE" "$TH_CMD_POST" "$TH_CMD_END" "$TH_CMD_START"; do case $th_c in *'[ -f '*) printf ' -f がある' ;; *'if [ -e "$m" ] || [ -L "$m" ]; then'*) ;; *) printf ' -e か -L の判定が無い' ;; esac; done)"
th_result hk-cmd-002 "$(case $TH_CMD_END in *'exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/seal.sh" end; fi; done; exit 0') ;; *) printf ' SessionEnd の command の形が違う' ;; esac)"
th_result hk-cmd-003 "$(case $TH_CMD_START in *'exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/seal.sh" start; fi; done; exit 0') ;; *) printf ' SessionStart の command の形が違う' ;; esac)"

# ======== O: 窓の外（印も pending も無い）。入力を読まず・出力せず 0（PATH が空でも）========
th_make_home
TH_RUNNER=hook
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
th_result hk-o-nofiles "$([ -e "$TH_BASE" ] && printf ' 窓の外で状態のフォルダができた')"
mkdir -p -- "$TH_BASE/control/$TH_SID_OTHER" "$TH_BASE/pending"
: >"$TH_BASE/control/$TH_SID_OTHER/window.json"
chmod 000 "$TH_BASE/control" "$TH_BASE/pending" 2>/dev/null
if ls -- "$TH_BASE/control" >/dev/null 2>&1; then
  # Windows（Git Bash）の chmod 000 は読み取りを止めないので、この行は確かめられない（数えない）
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-o-noperm: この環境では chmod 000 でフォルダの読み取りを止められない（Linux・macOS で確かめる）\n'
else
  th_check hk-o-noperm 0 - '' PATH=
fi
chmod 700 "$TH_BASE/control" "$TH_BASE/pending" 2>/dev/null
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"

# ======== S: ほかのセッションの印があるとき（自分には窓の外）========
th_make_home
th_fresh_window "" "$TH_SID_OTHER"
th_bash_input 'rm -rf /'
th_check hk-s-other-session 0 - ''
th_check hk-s-other-session-nopath 0 - '' PATH=
# LD-98 の (2): 先頭の鍵で取れなくても、最上位にちょうど 1 回ある鍵から取る（自分の印も封印も無いので窓の前として通す）
th_raw '{"tool_name":"Bash","session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"}}'
th_check hk-s-sid-not-first 0 - ''
# LD-100 の (3): session_id を使えない（形が違う・長すぎる・「.」で始まる・無い）PreToolUse は、封印の有無によらず止める
# （この節は別のセッションの窓の印があるので hooks.json が guard.sh を起動する。どのセッションの記録かを決められない）
TH_NO_SID_MSG='session_id を使えず'
th_input Bash '{"command":"x"}' 'a/b'
th_check hk-s-sid-slash 2 "$TH_NO_SID_MSG" ''
th_check hk-s-sid-slash-second-line 2 '新しいセッションで作業してください' ''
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
# LD-98 の (2): 最上位の鍵から取った session_id で、自分の窓の中として判定する。入れ子・2 回の session_id からは取らない
th_fresh_window
th_raw '{"tool_name":"Bash","session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"},"tool_use_id":"toolu_test"}'
th_pycheck hk-s-sid-not-first-window 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
# LD-100 の (3): 自分の窓が開いていても、session_id を使えない（入れ子だけ・2 回・先頭 4 KB の外）PreToolUse は止める
#（封印の有無によらない。止めた行は python の段を起動しないので hook.jsonl は増えない）
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /","session_id":"'"$TH_SID"'"}}'
th_check hk-s-sid-nested 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","x":1,"session_id":"'"$TH_SID"'","session_id":"'"$TH_SID"'","tool_input":{"command":"x"}}'
th_check hk-s-sid-twice 2 "$TH_NO_SID_MSG" -
th_repeat 5000
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /","description":"'"$TH_TEXT"'"},"session_id":"'"$TH_SID"'"}'
th_check hk-s-sid-beyond-4k 2 "$TH_NO_SID_MSG" -
th_check hk-s-sid-beyond-4k-nopath 2 "$TH_NO_SID_MSG" - PATH=
th_raw '{"tool_name":"Read","tool_input":{"file_path":"x"}}'
th_check hk-s-no-sid-window-read 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","tool_input":{"command":"bash \"'"$TH_ENTRY"'\" window close --run '"$TH_RUN"'"}}'
th_check hk-s-no-sid-window-b32 2 "$TH_NO_SID_MSG" -
th_raw '{"tool_name":"Bash","x":{"y":"z"},"session_id":"'"$TH_SID"'","tool_input":{"command":"rm -rf /"},"tool_use_id":"toolu_test"}'
th_pycheck hk-s-sid-after-object 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
# LD-100 の (3): PostToolUse（回答の記録）は今のまま（session_id を使えなければ窓の外として通し、記録しない）
TH_CMD=$TH_CMD_POST
th_raw '{"tool_name":"AskUserQuestion","hook_event_name":"PostToolUse","tool_input":{"questions":[],"session_id":"'"$TH_SID"'"}}'
th_check hk-s-sid-nested-post 0 'session_id を取り出せません' -
th_raw '{"tool_name":"AskUserQuestion","x":1,"session_id":"'"$TH_SID"'","session_id":"'"$TH_SID"'","tool_input":{"questions":[]}}'
th_check hk-s-sid-twice-post 0 'session_id を取り出せません' -
th_raw '{"tool_name":"AskUserQuestion","tool_input":{"questions":[{"question":"'"$TH_TEXT"'","header":"h","options":[],"multiSelect":false}]},"session_id":"'"$TH_SID"'"}'
th_check hk-s-sid-beyond-4k-post 0 'session_id を取り出せません' -
th_result hk-s-no-sid-post-record "$([ -e "$TH_BASE/control/$TH_SID/answers" ] && printf ' session_id を使えない回答を記録した')"
TH_CMD=$TH_CMD_PRE
# LD-100 の (3): 窓の印も封印も無く、pending（canary の待ち）だけがあるときも、session_id を使えなければ止める
th_make_home
th_write_pending "$TH_RUN" "$TH_NONCE"
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}'
th_check hk-s-no-sid-pending 2 "$TH_NO_SID_MSG" -
th_input Bash '{"command":"x"}' '.hidden'
th_check hk-s-dot-sid-pending 2 "$TH_NO_SID_MSG" -
th_bash_input 'rm -rf /'
th_check hk-s-pending-own-sid 0 - -
rm -rf -- "$TH_BASE/pending"

# ======== C: 窓を開く前の自己確認（B02 を止めて canary.json に記録する）========
th_make_home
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
# LD-56 の (2): 環境の関数・SHELLOPTS・BASHOPTS・PS4 も記録に残り、B03 は窓を開かない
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
# exec を差し替える関数があると hooks.json の段が guard.sh を起動できない（記録が無いので B03 は窓を開かない）
th_canary_reset
th_check hk-c-exec-hijacked 0 '' '' '+BASH_FUNC_exec%%=() { builtin exit 0; }'
th_canary_file
th_result hk-c-exec-hijacked-record "$([ -n "$TH_CANARY" ] && printf ' canary.json ができた')"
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
# pending が無い・python を確かめられないときは python を起動しない（guard.sh を直接起動して確かめる）
rm -rf -- "$TH_BASE/control" "$TH_BASE/pending"
th_bash_input "$TH_B02"
TH_RUNNER=guard
th_check hk-c-no-pending 0 - ''
TH_RUNNER=hook
th_result hk-c-no-pending-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"
th_canary_reset
th_write_venv_json "$TH_RUN" "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM"
th_bash_input "$TH_B02"
th_check hk-c-python-missing 0 - ''
th_result hk-c-python-missing-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"
th_write_venv_json "$TH_RUN" "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "0000000000000000000000000000000000000000000000000000000000000000"
th_check hk-c-cfg-mismatch 0 - ''
th_result hk-c-cfg-mismatch-record "$([ -e "$TH_BASE/control/$TH_SID/canary.json" ] && printf ' canary.json ができた')"

# ======== W: 窓の中 ========
th_make_home
th_fresh_window
TH_RUNNER=hook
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
  th_pycheck "hk-w-notfast-$th_tool" 2 '窓の中で使えるのは bb.sh 経由だけ' deny.not_allowed
done
th_input Skill '{"skill":"bug-bounty:audit-static"}'
th_pycheck hk-w-skill-ok 0 - allow.skill
th_input Skill '{"skill":"bug-bounty:orchestrator-audit","args":"audit"}'
th_pycheck hk-w-skill-args 0 - allow.skill
for th_skill in audit-static other:audit-static bug-bounty:Audit-static 'bug-bounty:audit-static '; do
  th_input Skill "{\"skill\":\"$th_skill\"}"
  th_pycheck "hk-w-skill-bad-${th_skill//[^a-zA-Z]/_}" 2 'Skill の名前が許可名と一致しません' deny.skill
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
th_pycheck hk-w-no-tool-name 2 '止めました' deny.parse_error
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
# / と \ の組み合わせ。bash の段は高速経路で通さず、python の段が止める）。ふつうの組は通る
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
    # 始まる pattern も bash の段が回す）。補い: 波括弧の選択肢で上がる形も止める。深い基点の下のワイルドカードは通る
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
    # LD-100 の (1): . と .. を字句どおりに解いて /net に届く綴り（解く途中で /net を通って戻るものを含む）も止める。bash の段は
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
    # LD-103: 相対の値は、フックの入力の cwd（/ で始まる絶対パス）と結んで解いても /net を判定する。bash の段は . と .. で始まる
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
    # LD-107 の (4): ~ で始まる値（~ だけ・~/…・~<名前>/…）は、bash の段が python の段に回し、python の段が止める（Claude Code が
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
# ふつうの Windows のパス（C:\ と C:/）の Read は高速経路で通る（hook.jsonl が増えない）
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
for th_tool in WebFetch WebSearch mcp__srv__tool CronCreate RemoteTrigger EnterWorktree Monitor TodoWrite TaskCreate BrandNewTool; do
  th_input "$th_tool" '{"x":1}'
  th_pycheck "hk-w-deny-$th_tool" 2 '窓の中で使えるのは bb.sh 経由だけ' deny.not_allowed
done
th_input WebFetch '{"url":"x"}'
th_pycheck hk-w-deny-no-command 2 '!window close' deny.not_allowed
th_pycheck hk-w-deny-has-stop 2 '/control/STOP' deny.not_allowed
# bb.sh の許可形（全体一致）
th_bash_input "bash \"$TH_ENTRY\" args validate --run $TH_RUN --inbox args.txt" ',"timeout":600000'
th_pycheck hk-w-b04 0 - allow.form.B04
th_bash_input "bash \"$TH_ENTRY\" preflight run --run $TH_RUN"
th_pycheck hk-w-b05 0 - allow.form.B05
th_bash_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_pycheck hk-w-b31 0 - allow.form.B31
th_bash_input "bash \"$TH_ENTRY\" ask record --run $TH_RUN --step approve --inbox answer-approve.json"
th_pycheck hk-w-b12 0 - allow.form.B12
# LD-94 の (2): 窓の中の B04〜B31 は、--run が窓の印の run_id と一致するときだけ通す（別の実行を閉じる・状態を動かす呼び出しを止める）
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
# LD-114 の (3): 錨の無いセッションでは vm の名前のシェルを表に無い道具と同じく止める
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
# CLAUDE_PLUGIN_ROOT が無いと hooks.json は guard.sh を見つけられずに死ぬ（0・2 以外 = 止めないエラー。送信は witness が無いので止まる）
th_check hk-w-hook-death-noroot 127 'No such file' - -CLAUDE_PLUGIN_ROOT
# guard.sh を直接起動したときは、ENTRY を照合できないので止める
TH_RUNNER=guard
th_pycheck hk-w-root-missing 2 '止めました' deny.bash_form -CLAUDE_PLUGIN_ROOT
TH_RUNNER=hook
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
  th_pycheck "hk-w-form-bad-$th_i" 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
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
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"bug-bounty:$th_agent\",\"run_in_background\":false}"
  th_pycheck "hk-w-agent-$th_agent" 0 - allow.agent
  # 対話のセッションの packet の形（欄が無い）と、対話のセッションでモデルが false を書いた形（文字列の "false"）
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"bug-bounty:$th_agent\"}"
  th_pycheck "hk-w-agent-no-key-$th_agent" 0 - allow.agent
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"bug-bounty:$th_agent\",\"run_in_background\":\"false\"}"
  th_pycheck "hk-w-agent-string-false-$th_agent" 0 - allow.agent
done
th_i=0
for th_agent in '"static-reviewer"' '"general-purpose"' '""' '"bug-bounty:static-reviewer "' '"Bug-Bounty:static-reviewer"' 'null' '["bug-bounty:static-reviewer"]'; do
  th_i=$((th_i + 1))
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":$th_agent,\"run_in_background\":false}"
  th_pycheck "hk-w-agent-bad-$th_i" 2 "$TH_A_DENY" deny.agent
done
th_input Agent '{"description":"d","prompt":"p","run_in_background":false}'
th_pycheck hk-w-agent-missing 2 "$TH_A_DENY" deny.agent
# LD-131 の (1)（LD-130 の (1)(5) を改めた形）: 欄と subagent_type が許可の形のまま、run_in_background が欄が無い・真偽値の false・
# 文字列の "false" のどれでもない形は deny.agent_background（理由文に欄の形を書く。LD-130 の (4)）。鍵の一覧の外・subagent_type の
# 違いは、run_in_background の形によらず deny.agent（先に判定する）
TH_AB_DENY='Agent の run_in_background の値が、窓の中で使える形ではありません。run_in_background は packet にあるときだけ引用符で囲まない JSON の真偽値の false で入れ'
th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer"}'
th_pycheck hk-w-agent-no-background-key 0 - allow.agent
th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer","run_in_background":true}'
th_pycheck hk-w-agent-background 2 "$TH_AB_DENY" deny.agent_background
th_i=0
for th_bg in '"False"' '"FALSE"' '" false"' '""' '"true"' 0 1 null; do
  th_i=$((th_i + 1))
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"bug-bounty:static-reviewer\",\"run_in_background\":$th_bg}"
  th_pycheck "hk-w-agent-background-$th_i" 2 "$TH_AB_DENY" deny.agent_background
done
# 理由文は 2 行（止めた理由〔括弧は 1 組〕と停止ファイルの場所）。最後の行の標準エラーで確かめる（Windows の python の標準エラーの
# 行末の CR は除いてから比べる）
if th_has_python; then
  th_err=${TH_ERR//$'\r'/}
  th_l1=${th_err%%$'\n'*}
  th_rest=${th_err#*$'\n'}
  th_l2=${th_rest%%$'\n'*}
  th_tail=${th_rest#*$'\n'}
  th_result hk-w-agent-background-lines "$([[ $th_l1 == "bug-bounty: 診断の窓の中なので止めました（$TH_AB_DENY"* && $th_l1 == *'）。窓の中で使えるのは bb.sh 経由だけです' && $th_l2 == '送信を止める停止ファイル: '* && -z $th_tail ]] || printf ' 理由文が 2 行の形でない（%s）' "${TH_ERR:0:300}")"
fi
th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer","run_in_background":"false","isolation":"worktree"}'
th_pycheck hk-w-agent-order-key 2 "$TH_A_DENY" deny.agent
th_input Agent '{"description":"d","prompt":"p","subagent_type":"general-purpose","run_in_background":"false"}'
th_pycheck hk-w-agent-order-subagent 2 "$TH_A_DENY" deny.agent
for th_iso in worktree remote; do
  th_input Agent "{\"description\":\"d\",\"prompt\":\"p\",\"subagent_type\":\"bug-bounty:static-reviewer\",\"run_in_background\":false,\"isolation\":\"$th_iso\"}"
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
# NUL（malformed）は止める（高速経路にも回さない）。窓の中の非 UTF-8 は python の段が読めないので止める
printf '{"session_id":"%s","tool_name":"Read","tool_input":{"file_path":"x\0"}}' "$TH_SID" >"$TH_IN"
th_check hk-w-nul 2 'NUL' -
printf '{"session_id":"%s","tool_name":"Bash","tool_input":{"command":"\377\376"}}' "$TH_SID" >"$TH_IN"
th_pycheck hk-w-nonutf8 2 'フックの入力を読めません' deny.parse_error
# INV-48: cwd を変えても同じ規則（入力の cwd も見ない）
th_input Edit '{"file_path":"x"}' "$TH_SID" 'D:/elsewhere'
TH_RUN_CWD="$TH_TMP/cwd2"
th_pycheck hk-w-cwd-changed 2 '常に止めます' deny.edit_family
TH_RUN_CWD="$TH_TMP/cwd"
# 窓を閉じる命令（B32）は、tool_input の直下の command がちょうど 1 回で印の run_id と一致するときだけ bash で通す
TH_B32="bash \"$TH_ENTRY\" window close --run $TH_RUN"
th_bash_input "$TH_B32"
th_check hk-w-close-bash 0 - -
th_check hk-w-close-nopath 0 - - PATH=
th_json_str "$TH_B32"
TH_B32_JSON=$TH_JSON
# LD-114 の (2): tool_input の直下の鍵が input_keys の外（x）なので、bash の段は通さず、python の段が止める
th_input Bash "{\"command\":\"$TH_B32_JSON\",\"x\":{\"tool_name\":\"Bash\"}}"
th_pycheck hk-w-close-python 2 'input_keys' deny.input_keys
# N2: bash の段の B32 は、入力の全体が先頭 4 KB に収まり、直下の鍵が input_keys の中だけ・道具が錨の無いセッションの側（host）のとき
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
# 入力が先頭 4 KB に収まらない B32 は bash の段で通さない（python の段が判定して通す）
th_repeat 5000
th_input Bash "{\"command\":\"$TH_B32_JSON\",\"description\":\"$TH_TEXT\"}"
th_pycheck hk-n2-b32-beyond-4k 0 - allow.close
# 先頭 4 KB の中で骨組みが閉じ、4 KB の外に 2 つ目の tool_input がある B32 は bash の段で通さない（4 KB の条件だけが止める形。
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
th_pycheck hk-w-close-other-run 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
# 入れ子の command を B32 に見せる入力（レビューの指摘）: bash の段は通さず、python の段が止める
th_input Bash "{\"command\":\"cat x\",\"x\":{\"command\":\"$TH_B32_JSON\"}}"
th_pycheck hk-w-close-nested 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_repeat 5000
th_input Bash "{\"x\":{\"command\":\"$TH_B32_JSON\"},\"pad\":\"$TH_TEXT\",\"command\":\"cat x\"}"
th_pycheck hk-w-close-nested-first 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_input Bash "{\"x\":{\"tool_input\":{\"command\":\"$TH_B32_JSON\"}},\"pad\":\"$TH_TEXT\",\"command\":\"cat x\"}"
th_pycheck hk-w-close-nested-tool-input 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_bash_input "$TH_B32 "
th_pycheck hk-w-close-trailing 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
th_bash_input "bash \"$TH_ENTRY_OTHER\" window close --run $TH_RUN"
th_pycheck hk-w-close-other-entry 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
# 長い / の並びの ENTRY（bash の段の正規化が入力長の二乗にならず、上限の外は python の段が止める）
TH_MAX_S=8
for th_n in 900 3000; do
  th_repeat "$th_n"
  th_slashes=${TH_TEXT//a//}
  th_bash_input "bash \"/x${th_slashes}y/references/scripts/entry/bb.sh\" window close --run $TH_RUN"
  th_pycheck "hk-w-close-slashes-$th_n" 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
done
TH_MAX_S=
th_msys_entry=
if [[ $TH_ENTRY =~ ^([A-Za-z]):/(.*)$ ]]; then
  th_msys_entry="/$(printf '%s' "${BASH_REMATCH[1]}" | tr 'A-Z' 'a-z')/${BASH_REMATCH[2]}"
  th_bash_input "bash \"$th_msys_entry\" window close --run $TH_RUN"
  th_check hk-w-close-msys-entry 0 - -
fi

# 期限（bash の段の時計を偽の date で動かす。N-1・N は窓の中、N+1 は窓の外）
th_now
TH_EXP=$((TH_NOW + 1000))
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$TH_EXP"
th_input Edit '{"file_path":"x"}'
th_pycheck hk-w-expiry-n-1 2 '常に止めます' deny.edit_family "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$((TH_EXP - 1))"
th_pycheck hk-w-expiry-n 2 '常に止めます' deny.edit_family "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$TH_EXP"
th_check hk-w-expiry-n+1 0 '期限が切れています' - "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$((TH_EXP + 1))"
# 作成から 28,800 秒（GUARD_WINDOW_MAX_S）の N・N+1（expires_epoch はその後）
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 40000))"
th_pycheck hk-w-max-age-n 2 '' '' "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$((TH_NOW - 10 + 28800))"
th_check hk-w-max-age-n+1 0 '期限が切れています' - "PATH=$TH_TMP/fakebin:$PATH" "TH_FAKE_NOW=$((TH_NOW - 10 + 28801))"
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 28801))" "$TH_EXP"
th_check hk-w-expiry-max-age 0 '期限が切れています' -
th_fresh_window
if th_has_python; then
  th_set_mtime "$TH_BASE/control/$TH_SID/window.json" "$((TH_NOW + 1000))"
  th_pycheck hk-w-future-mtime 0 '窓の外として扱います' pass.marker_invalid
fi
# 印が壊れている・bash が読む欄が 1 つ欠けている → 窓の外（標準エラーに 1 行）
th_fresh_window
printf 'not json\n' >"$TH_BASE/control/$TH_SID/window.json"
th_check hk-w-marker-broken 0 '窓の外として扱います' -
for th_field in python pyvenv_cfg pyvenv_cfg_sha256 created_epoch expires_epoch; do
  th_fresh_window
  th_marker=
  IFS= read -r -d '' th_marker <"$TH_BASE/control/$TH_SID/window.json"
  # 欄の名前を x_ 付きに変える（置換の // を使わず、%% と # で前後に分ける）
  th_key="\"$th_field\":"
  printf '%s"x_%s":%s' "${th_marker%%"$th_key"*}" "$th_field" "${th_marker#*"$th_key"}" >"$TH_BASE/control/$TH_SID/window.json"
  th_check "hk-w-marker-no-$th_field" 0 "窓の印の欄（$th_field）が欠けています" -
done
rm -f -- "$TH_BASE/control/$TH_SID/window.json"
mkdir -p -- "$TH_BASE/control/$TH_SID/window.json"
# hooks.json はフォルダの印でも guard.sh を起動し（LD-92 の (3)。-e か -L）、読めない印は窓の外（1 行）。直接起動しても同じ
th_check hk-w-marker-dir-hook 0 '窓の外として扱います' -
TH_RUNNER=guard
th_check hk-w-marker-dir 0 '窓の外として扱います' -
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
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" 0000000000000000000000000000000000000000000000000000000000000000 "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Edit '{"file_path":"x"}'
th_check hk-w-cfg-mismatch 2 'ハッシュの不一致' -
th_input Read '{"file_path":"x"}'
th_check hk-w-cfg-mismatch-fast 0 - -
# 偽の python（終了コード 7・0・2）: 0 と 2 はそのまま、ほかは 2（bash の段だけで確かめる）
th_input Edit '{"file_path":"x"}'
th_write_window "$TH_FAKEPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_check hk-w-python-fails 2 '終了コード 7' -
th_write_window "$TH_FAKEPY0" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_check hk-w-python-says-0 0 - -
th_write_window "$TH_FAKEPY2" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_check hk-w-python-says-2 2 - -
# python を起動する前の環境の除去（INV-44）と、python に渡す引数の形（環境と引数を書き出す偽の python）
th_write_window "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_check hk-w-env-scrub 0 - - "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump" "LD_PRELOAD=" "DYLD_INSERT_LIBRARIES=" "GIT_DIR=$TH_TMP" "SSL_CERT_FILE=$TH_TMP/x.pem" "HTTPS_PROXY=http://127.0.0.1:9" "http_proxy=http://127.0.0.1:9"
th_env_dump=
th_arg_dump=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_env_dump <"$TH_TMP/env.dump"
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
th_detail=
[ -n "$th_env_dump" ] || th_detail=" 環境を書き出せていない"
for th_name in LD_PRELOAD DYLD_INSERT_LIBRARIES GIT_DIR SSL_CERT_FILE HTTPS_PROXY http_proxy BASH_ENV ENV; do
  case $'\n'"$th_env_dump" in
    *$'\n'"$th_name="*) th_detail="$th_detail $th_name が残った" ;;
  esac
done
for th_name in CLAUDE_PLUGIN_ROOT MSYS_NO_PATHCONV; do
  case $'\n'"$th_env_dump" in
    *$'\n'"$th_name="*) ;;
    *) th_detail="$th_detail $th_name が無い" ;;
  esac
done
th_result hk-w-env-scrub-names "$th_detail"
th_native "$TH_GUARD"
th_want_args="[-I]"$'\n'"[-B]"$'\n'"[${TH_NATIVE%/guard.sh}/guard.py]"$'\n'"[--phase]"$'\n'"[window]"$'\n'"[--sid]"$'\n'"[$TH_SID]"$'\n'"[--env-flags]"$'\n'"[]"$'\n'"[--remain]"$'\n'
# LD-121 の (3): 最後は締め切りの残り（20 − 経過 − 1。ふつうは 19）
th_rest=${th_arg_dump#"$th_want_args"}
th_re_remain=$'^\\[(19|1[0-8]|[4-9])\\]\n$'
th_result hk-w-env-scrub-args "$([ "$th_rest" != "$th_arg_dump" ] && [[ $th_rest =~ $th_re_remain ]] || printf ' python に渡した引数の形が違う（%s）' "${th_arg_dump//$'\n'/ }")"
# 自分の session_id でない入力は窓の外。英大文字と「_」を含む session_id も窓の鍵に使える
th_fresh_window
th_input Edit '{"file_path":"x"}' "$TH_SID_OTHER"
th_check hk-w-other-session 0 - -
th_fresh_window "" "Ab_C-1.x"
th_input Edit '{"file_path":"x"}' "Ab_C-1.x"
th_pycheck hk-w-sid-mixed 2 '常に止めます' ''

# ======== K: 封印（LD-87。窓を閉じた後・期限切れの後も、封印のモードで止める。bash の段だけで判定する）========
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
  th_check "$p-bash-second-line" 2 '新しいセッションで作業してください' -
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
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer","run_in_background":false}'
  th_check "$p-agent" 2 "$TH_SEAL_MSG" -
  # LD-130 の補い（指摘 7 の (c)）: 文字列の "false" の Agent も封印の 2 行で止め、直し方の文（deny.agent_background の理由文）を出さない
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer","run_in_background":"false"}'
  th_check "$p-agent-background" 2 "$TH_SEAL_MSG" -
  th_result "$p-agent-background-no-fix" "$([[ $TH_ERR != *'引用符で囲まない JSON の真偽値の false'* && $TH_ERR != *'run_in_background'* ]] || printf ' 封印のモードで直し方の文が出た')"
  # LD-131 の (1): 窓の中で通す欄の無い Agent と、窓の中で止める true の Agent も、封印のモードでは封印の 2 行で止める
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer"}'
  th_check "$p-agent-no-key" 2 "$TH_SEAL_MSG" -
  th_input Agent '{"description":"d","prompt":"p","subagent_type":"bug-bounty:static-reviewer","run_in_background":true}'
  th_check "$p-agent-background-true" 2 "$TH_SEAL_MSG" -
  th_result "$p-agent-background-true-no-fix" "$([[ $TH_ERR != *'run_in_background'* ]] || printf ' 封印のモードで直し方の文が出た')"
  th_input Skill '{"skill":"bug-bounty:audit-static"}'
  th_check "$p-skill" 2 "$TH_SEAL_MSG" -
  th_input Edit '{"file_path":"x"}'
  th_check "$p-edit" 2 "$TH_SEAL_MSG" -
  th_input Read '{"file_path":"C:/x/a.txt"}'
  th_check "$p-read" 0 - -
  th_input Read '{"file_path":"//attacker.example/s"}'
  th_check "$p-read-unc" 2 "$TH_SEAL_MSG" -
  # LD-98 の (1): 先頭の空白・全角空白・BOM・タブの後のネットワークの綴り（bash の段は 1 文字目の形が合わないので止める）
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
  # LD-100 の (1): . と .. の部分を含む値は、封印のモードでは bash の段だけで止める（python の段に回さない。止める側。/net に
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
  # LD-103 の (2): .. で始まる相対の値も、封印のモードでは bash の段だけで止める（cwd によらない。Windows では高速経路のまま）
  th_input Grep '{"pattern":"x","path":"../src"}' "$TH_SID" /a/b/c/d/e
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-grep-cwd-up-windows" 0 - - ;;
    *) th_check "$p-grep-cwd-up" 2 "$TH_SEAL_MSG" - ;;
  esac
  th_input Grep '{"pattern":"x","path":"C:/src"}'
  th_check "$p-grep" 0 - -
  # LD-94 の (1): 途中の区切り 2 つ・NT の名前空間の接頭辞の形（Grep の path・Glob の path と pattern）も bash の段で止める
  th_input Glob '{"pattern":"src/{a,//attacker.example/s}/*"}'
  th_check "$p-glob-mid" 2 "$TH_SEAL_MSG" -
  th_input Grep '{"pattern":"x","path":"C:/x/??/UNC/attacker.example/s"}'
  th_check "$p-grep-mid-nt" 2 "$TH_SEAL_MSG" -
  # LD-104 の (1): Windows でない OS では、path のある Glob は封印のモードの bash の段で止まる（python の段に回さない。止める側）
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
  # LD-106 の (7): path の側の根の直下にワイルドカードなどがある Glob も、Windows でない OS では封印のモードの bash の段で止まる
  # （path のある Glob はすべて止まる）。Windows では高速経路のまま
  th_input Glob '{"pattern":"*","path":"/n?t/attacker.example"}'
  case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) th_check "$p-glob-path-root-wildcard-windows" 0 - - ;;
    *) th_check "$p-glob-path-root-wildcard" 2 "$TH_SEAL_MSG" - ;;
  esac
  # LD-107 の (4): ~ で始まる値は、Windows でない OS では封印のモードの bash の段で止まる（python の段に回さない。Windows では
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
  # LD-86 の (2) の検査つきの AskUserQuestion（bash の段は、回答の欄の綴り・\u の逃がし・4 KB を超える入力を止める側に倒す）
  th_input AskUserQuestion '{"questions":[{"question":"q","header":"h","options":[{"label":"a","description":"d"}],"multiSelect":false}]}'
  th_check "$p-ask" 0 - -
  th_input AskUserQuestion '{"questions":[],"answers":{"q":"a"}}'
  th_check "$p-ask-answers" 2 "$TH_SEAL_MSG" -
  # 鍵を JSON の逃がし（バックスラッシュ + u0061）で書いた annotations。逃がしは printf の 8 進（134 は \）で組み立てる
  th_input AskUserQuestion "{\"questions\":[],$(printf '"\134u0061nnotations"'):{}}"
  th_check "$p-ask-escaped" 2 "$TH_SEAL_MSG" -
  th_repeat 5000
  th_input AskUserQuestion "{\"questions\":[{\"question\":\"$TH_TEXT\",\"header\":\"h\",\"options\":[],\"multiSelect\":false}]}"
  th_check "$p-ask-big" 2 "$TH_SEAL_MSG" -
  # LD-95 の (3): 許可する欄の一覧の外の欄・問の正規形の並びの外（bash の段は保守的に止める）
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
  # N2: 封印のモードの B31 も、入力の全体が先頭 4 KB に収まり、直下の鍵が input_keys の中だけ・道具が側（host）のときだけ通す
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
  # L-1（LD-131 の補い）: "agent_id" の鍵の形がある入力（窓を閉じた後も動くサブエージェントの呼び出し）は、上で通す形でも道具によらず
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
  # 鍵の形は空白を挟んでも当たる。入れ子の鍵も止める（bash の段は最上位か入れ子かを見ない。止めすぎ）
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
# 窓を閉じた後（B31・B32 の後。印は無く封印だけがある）。記録した python が無くても bash の段だけで決まる
th_make_home
th_write_seal "$TH_RUN"
th_sealed_rows hk-k-closed
th_bash_input 'rm -rf /'
th_check hk-k-closed-nopath 2 "$TH_SEAL_MSG" - PATH=
th_input Read '{"file_path":"x"}'
th_check hk-k-closed-read-nopath 0 - - PATH=
# 期限切れの窓（印はあるが期限を過ぎた）+ 封印 → 封印のモード（B32 も止める）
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
# 開いた窓 + 封印 → 窓の中の規則のまま（B32 は通る。封印は窓が開いている間は効かない）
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
# 封印は別のセッションを止めない（自分には窓の外）
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
th_bash_input 'rm -rf /'
th_check hk-k-other-session 0 - -
th_input Edit '{"file_path":"x"}'
th_check hk-k-other-session-edit 0 - -
# SessionEnd で sealed-ended へ移り、SessionStart は resume のときだけ戻す（startup・clear・compact では戻さない）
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
# 戻さないのは startup と clear だけ（LD-92 の (1)）
for th_source in startup clear; do
  th_session_input SessionStart ",\"source\":\"$th_source\""
  th_check "hk-k-start-$th_source" 0 - -
  th_sealed_state
  th_result "hk-k-start-$th_source-kept" "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
done
th_session_input SessionStart ',"source":"resume"' "$TH_SID_OTHER"
th_check hk-k-start-resume-other-session 0 - -
th_sealed_state
th_result hk-k-start-resume-other-session-kept "$([ "$TH_SEAL_STATE" = ended ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
th_session_input SessionStart ',"source":"resume"'
th_check hk-k-start-resume 0 - -
th_sealed_state
th_result hk-k-start-resume-restored "$([ "$TH_SEAL_STATE" = control ] || printf ' 封印の置き場所が %s' "$TH_SEAL_STATE")"
TH_CMD=$TH_CMD_PRE
th_bash_input 'rm -rf /'
th_check hk-k-after-resume-sealed 2 "$TH_SEAL_MSG" -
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
th_result hk-k-start-failed-message "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"bug-bounty: '*'新しいセッションで行ってください"}' ]] && [[ $TH_LINE != *seal.json* ]] || printf ' 出力が違う（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
th_result hk-k-start-failed-kept "$([ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] || printf ' 封印の記録が消えた')"
TH_CMD=$TH_CMD_PRE
# LD-98 の (2)・LD-100 の (3): session_id を使えず（取れない・「.」で始まる・入れ子だけ）、別のセッションの封印だけがあるときも
# 止める（どのセッションの記録かを決められないので止める側。封印が無く窓の印・pending だけのときは S の節）。取れれば従来どおり。
# PostToolUse の段は止めない
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
th_raw '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}'
th_check hk-k-no-sid-sealed 2 'session_id を使えず' -
th_check hk-k-no-sid-sealed-second-line 2 '新しいセッションで作業してください' -
th_input Bash '{"command":"x"}' '.hidden'
th_check hk-k-dot-sid-sealed 2 'session_id を使えず' -
th_raw '{"tool_name":"Bash","tool_input":{"command":"x","session_id":"'"$TH_SID"'"}}'
th_check hk-k-nested-sid-sealed 2 'session_id を使えず' -
th_bash_input 'rm -rf /'
th_check hk-k-other-sealed-own-free 0 - -
th_fresh_window "" "$TH_SID_OTHER"
TH_CMD=$TH_CMD_POST
th_raw '{"tool_name":"AskUserQuestion","hook_event_name":"PostToolUse","tool_input":{"questions":[]}}'
th_check hk-k-no-sid-post 0 'session_id を取り出せません' -
TH_CMD=$TH_CMD_PRE
# LD-92 の (3): フォルダの封印・壊れたリンクの封印も封印として guard.sh を起動する（封印のモードで止める）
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
# LD-132: /clear の後の新しいセッションへの封印の持ち越し。窓か封印のあるセッションの SessionEnd（reason が clear）と、同じ作業フォルダで
# 時間の内に始まる新しいセッションの SessionStart（source が clear）を、どちらの順でも結ぶ。持ち越した封印は今の封印のモードと同じに効く。
# LD-132 の補い: 持ち越す end は自分の封印を control に残し（M-1 の (a)）、ended の記録は時間切れまで残す（M-1 の (b)・L-2）。窓の印も封印も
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
TH_CLEAR_MSG='直前の /clear の前のセッションで診断の窓か封印があったため'
TH_CLEAR_DENY_MSG='同じ作業フォルダで、診断の窓か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）'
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
th_check hk-k-clear-gap-agent-second-line 2 '新しいセッションで作業してください' -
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
th_result hk-k-clear-start-carried "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"bug-bounty: '*"$TH_CLEAR_MSG"*'新しいセッション（新しい会話）で作業してください"}' ]] && [[ $TH_LINE != *seal.json* ]] && [ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 持ち越していない（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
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
# I-1: 持ち越した実行の B31 は新しいセッションからも通る（前の実行を閉じる経路。bb.sh が実行を確かめる）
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
# LD-132 の補い 2 の N-2: フックは最初に PATH から空と相対の項目を除き、項目が残らなければ /dev/null にする（作業ディレクトリに置いた date・
# rm などを動かさない）。作業ディレクトリに偽の命令を置き、PATH が空のときと先頭に空の項目があるときに、古い記録を消す rm と持ち越しの
# mkdir・mv が偽の命令でないことを確かめる
mkdir -p -- "$TH_TMP/evil"
for th_c in date rm mkdir mv cat sha256sum shasum cygpath; do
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
th_result hk-k-clear-broken-record-kept "$([ -d "$TH_BASE/clear-handoff/ended/rec-dir.json" ] && [ -f "$TH_BASE/clear-handoff/ended/old2.json" ] || printf ' 読めない記録を消したか、PATH が空なのに古い記録を消した')"
th_result hk-k-clear-nopath-cwd-not-run "$(th_evil_ran)"
th_check hk-k-clear-path-empty-item-main 0 - - "PATH=:$PATH"
th_result hk-k-clear-path-empty-item-removed "$([ ! -e "$TH_BASE/clear-handoff/ended/old2.json" ] || printf ' 古い記録を本物の rm で消していない')"
th_result hk-k-clear-path-empty-item-not-run "$(th_evil_ran)"
# seal.sh: 持ち越す SessionEnd と /clear の後の SessionStart（mkdir・mv・date）も、作業ディレクトリの命令を動かさない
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
# 別の作業フォルダの /clear と、封印も窓も無いセッションの /clear は持ち越さない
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
# transcript_path は Windows の \ の綴り）。guard.sh も同じ規則で、cwd の違う同じプロジェクトのサブエージェントの呼び出し（サブエージェントの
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
th_result hk-k-clear-cd-start-carried "$([ "$TH_RC" = 0 ] && [[ $TH_LINE == '{"systemMessage":"bug-bounty: '*"$TH_CLEAR_MSG"* ]] && [ -f "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' cd の後の /clear で持ち越していない（終了コード %s・%s）' "$TH_RC" "${TH_LINE:0:120}")"
TH_CMD=$TH_CMD_PRE
th_make_home
th_write_seal "$TH_RUN" "$TH_SID_OTHER"
TH_CMD=$TH_CMD_END
th_clear_input SessionEnd "$TH_SID" "$TH_CLEAR_A" ',"reason":"clear"'
th_check hk-k-clear-no-seal-end 0 - -
TH_CMD=$TH_CMD_START
th_clear_input SessionStart "$TH_NEW_SID" "$TH_CLEAR_A" ',"source":"clear"'
th_check hk-k-clear-no-seal 0 - -
th_result hk-k-clear-no-seal-free "$([ ! -e "$TH_BASE/control/$TH_NEW_SID/seal.json" ] || printf ' 封印も窓も無いセッションの /clear で持ち越した')"
TH_CMD=$TH_CMD_PRE
# 記録が無ければ SessionEnd・SessionStart の hooks.json の段は bash の組み込みだけで終わる（PATH が空でも 0・出力なし）
th_make_home
TH_CMD=$TH_CMD_END
th_session_input SessionEnd ',"reason":"other"'
th_check hk-k-end-no-record 0 - - PATH=
TH_CMD=$TH_CMD_START
th_session_input SessionStart ',"source":"resume"'
th_check hk-k-start-no-record 0 - - PATH=
TH_CMD=$TH_CMD_PRE
th_result hk-k-no-record-nofiles "$([ -e "$TH_BASE" ] && printf ' 記録が無いのに状態のフォルダができた')"

# ======== P: AskUserQuestion の回答の記録（LD-86 の (1)。PostToolUse。窓が開いているときだけ。常に 0）========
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
  # LD-95 の (2): 同じ tool_use_id の PreToolUse（窓の中の判定。通せば hook.jsonl に allow.ask が残り、記録のフックが記録できる）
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
th_result hk-p-no-window-record "$([ -z "$TH_ANSWER" ] || printf ' 窓が無いのに記録ができた')"
th_check hk-p-no-window-nopath 0 - - PATH=
# ほかのセッションの窓だけがある → 自分の印が無いので記録しない
th_fresh_window "" "$TH_SID_OTHER"
th_check hk-p-other-session 0 - -
th_answer_file toolu_post1
th_result hk-p-other-session-record "$([ -z "$TH_ANSWER" ] || printf ' ほかのセッションの窓で記録ができた')"
# 窓が開いている → 記録する（問の正規形の SHA-256 と label だけ。問の本文は残さない）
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
# NUL の入り・記録した python を確かめられない・期限切れの窓 → 記録しない（止めもしない）
printf '{"session_id":"%s","hook_event_name":"PostToolUse"\0,"tool_name":"AskUserQuestion"}' "$TH_SID" >"$TH_IN"
th_check hk-p-nul 0 - -
th_now
th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post5
th_check hk-p-python-missing 0 - -
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 7200))" "$((TH_NOW - 3600))"
th_check hk-p-expired 0 - -
th_answer_file toolu_post5
th_result hk-p-not-recorded "$([ -z "$TH_ANSWER" ] || printf ' 記録できない窓で記録ができた')"
# 封印だけ（窓が閉じた後）→ PostToolUse の段は窓の印が無ければ起動しない
th_make_home
th_write_seal "$TH_RUN"
th_post_input "{\"questions\":$TH_ASK_Q,\"answers\":$TH_ASK_A}" '' toolu_post6
th_check hk-p-sealed 0 - - PATH=
th_answer_file toolu_post6
th_result hk-p-sealed-record "$([ -z "$TH_ANSWER" ] || printf ' 封印のモードで記録ができた')"
TH_CMD=$TH_CMD_PRE

# ======== D: 直接の guard.sh（第 1 引数は canary の記録の env_flags に残る。4 つの値の外は X）========
th_make_home
if th_has_python; then
  th_write_venv_json "$TH_RUN" "$TH_PY_NATIVE" "$TH_CFG" "$TH_CFG_SUM"
fi
TH_RUNNER=guard
th_bash_input "$TH_B02"
for th_arg in '' B E BE zz 'B E' '-p'; do
  th_canary_reset
  TH_GUARD_ARG=$th_arg
  case $th_arg in
    '' | B | E | BE) th_want=$th_arg ;;
    *) th_want=X ;;
  esac
  th_canary_row "hk-d-flag-${th_arg//[^A-Za-z]/_}" 2 'フックの自己確認です' "\"env_flags\":\"$th_want\""
done
TH_RUNNER=hook
TH_GUARD_ARG=

# ======== H: ホーム（LD-120 の (1)。hooks.json の一段目・guard.sh・seal.sh・bb.sh の 4 か所が同じ規則でホームを決める）========
# 規則（LD-120 の補い 3・LD-128 の (1)）: OSTYPE が msys か cygwin のとき、ホームは USERPROFILE だけ（HOME の値は使わない。空か
# フォルダとして無ければ、ホームを確かめられない）。ほかの OSTYPE は HOME のまま（空なら確かめられない）。フックはホームを確かめられ
# なければ印を探さずに 0、bb.sh は 13。Git Bash が空の HOME から作る <作業ディレクトリ>/= は、フォルダとして在っても使わない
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
# hooks.json の 4 つの一段目の頭（for m in の前まで）。一段目の規則を、そのまま取り出して評価する
TH_RULE_PRE=${TH_CMD_PRE%%for m in*}
TH_RULE_POST=${TH_CMD_POST%%for m in*}
TH_RULE_END=${TH_CMD_END%%for m in*}
TH_RULE_START=${TH_CMD_START%%for m in*}
th_result hk-home-rule-same "$([ "${TH_RULE_PRE#*; }" = "$TH_RULE_POST" ] && [ "$TH_RULE_POST" = "$TH_RULE_END" ] && [ "$TH_RULE_END" = "$TH_RULE_START" ] || printf ' 4 つの一段目のホームの規則が違う')"
th_home_probe() {
  # $1 OSTYPE  $2 HOME（「-」は unset）  $3 USERPROFILE（「-」は unset）。guard.sh の guard_home・seal.sh の seal_home・hooks.json の
  # 一段目の頭（4 つ）の結果（ホームの綴りか none）を、空白で区切って TH_HOME_OUT に入れる
  TH_HOME_OUT=$("$BASH" -c '
    source "$1" --source-only || exit 99
    source "$2" --source-only || exit 99
    OSTYPE=$3
    if [ "$4" = - ]; then unset HOME; else HOME=$4; fi
    if [ "$5" = - ]; then unset USERPROFILE; else USERPROFILE=$5; fi
    if guard_home; then g=$GUARD_HOME; else g=none; fi
    if seal_home; then s=$SEAL_HOME; else s=none; fi
    out="$g $s"
    shift 5
    for rule in "$@"; do
      h=$(eval "$rule"'"'"' printf "%s" "$h"'"'"')
      out="$out ${h:-none}"
    done
    printf "%s" "$out"
  ' th-home "$TH_GUARD" "$TH_HOOKS/seal.sh" "$1" "$2" "$3" "$TH_RULE_PRE" "$TH_RULE_POST" "$TH_RULE_END" "$TH_RULE_START")
}
th_home_row() {
  # $1 行の ID  $2 OSTYPE  $3 HOME  $4 USERPROFILE  $5 期待のホーム（none は確かめられない）
  local want=$5
  th_home_probe "$2" "$3" "$4"
  th_result "$1" "$([ "$TH_HOME_OUT" = "$want $want $want $want $want $want" ] || printf ' guard・seal・一段目 4 つの結果が「%s」（期待 %s）' "$TH_HOME_OUT" "$want")"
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
# 4 か所の実際の起動（この端末の OSTYPE）: 一段目（A だけ・B だけに印）・guard.sh（両方に印）・seal.sh の end（両方に封印）・
# bb.sh の window close（両方に窓の印）が、同じ基点を選ぶ（期待の基点 A・B か、ほか〔確かめられない・それ以外のホーム〕）
th_home_marks() {
  # $1 基点のホーム（A か B）  $2 window か seal か both。記録した python は無い（guard.sh は窓の中で止め、停止ファイルの場所に基点が出る）
  local keep=$TH_BASE
  TH_BASE="$1/.claude/.local/plugins/bug-bounty"
  rm -rf -- "$TH_BASE"
  th_now
  case $2 in
    window | both) th_write_window "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))" ;;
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
  # $1 行の ID  $2 HOME  $3 USERPROFILE  $4 期待（A・B・other・none）
  local id=$1 want=$4 detail= base
  th_home_env "$2" "$3"
  TH_RUNNER=hook
  th_input Edit '{"file_path":"x"}'
  for base in A B; do
    th_home_marks "$TH_HA" none
    th_home_marks "$TH_HB" none
    if [ "$base" = A ]; then th_home_marks "$TH_HA" window; else th_home_marks "$TH_HB" window; fi
    th_exec "${TH_HOME_SPECS[@]}"
    if [ "$want" = "$base" ]; then
      [ "$TH_RC" = 2 ] || detail="$detail 一段目が $base の印を見ない（終了コード $TH_RC）"
    else
      [ "$TH_RC" = 0 ] || detail="$detail 一段目が $base の印で起動した（終了コード $TH_RC）"
    fi
  done
  th_home_marks "$TH_HA" both
  th_home_marks "$TH_HB" both
  TH_RUNNER=guard
  th_exec "${TH_HOME_SPECS[@]}"
  case $want in
    A) [[ $TH_RC = 2 && $TH_ERR == *"$TH_HA/.claude/.local/plugins/bug-bounty/control/STOP"* ]] || detail="$detail guard.sh が A を使わない" ;;
    B) [[ $TH_RC = 2 && $TH_ERR == *"$TH_HB/.claude/.local/plugins/bug-bounty/control/STOP"* ]] || detail="$detail guard.sh が B を使わない" ;;
    *) [ "$TH_RC" = 0 ] || detail="$detail guard.sh が A か B を使った（終了コード $TH_RC）" ;;
  esac
  TH_RUNNER=hook
  printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
  (
    cd "$TH_RUN_CWD" || exit 99
    if [ "$2" = - ]; then unset HOME; else export HOME="$2"; fi
    if [ "$3" = - ]; then unset USERPROFILE; else export USERPROFILE="$3"; fi
    exec "$BASH" -p "$TH_HOOKS/seal.sh" end <"$TH_IN"
  ) >/dev/null 2>&1
  for base in A B; do
    if [ "$base" = A ]; then th_b="$TH_HA/.claude/.local/plugins/bug-bounty"; else th_b="$TH_HB/.claude/.local/plugins/bug-bounty"; fi
    if [ "$want" = "$base" ]; then
      [ -f "$th_b/sealed-ended/$TH_SID.json" ] || detail="$detail seal.sh が $base の封印を移さない"
    else
      [ ! -e "$th_b/sealed-ended/$TH_SID.json" ] || detail="$detail seal.sh が $base の封印を移した"
    fi
  done
  th_home_bb "$2" "$3"
  for base in A B; do
    if [ "$base" = A ]; then th_b="$TH_HA/.claude/.local/plugins/bug-bounty"; else th_b="$TH_HB/.claude/.local/plugins/bug-bounty"; fi
    if [ "$want" = "$base" ]; then
      [ ! -e "$th_b/control/$TH_SID/window.json" ] || detail="$detail bb.sh が $base の窓の印を閉じない（終了コード $TH_BB_RC）"
    else
      [ -e "$th_b/control/$TH_SID/window.json" ] || detail="$detail bb.sh が $base の窓の印を閉じた"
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
TH_RUNNER=hook

# ======== DL: 締め切り（LD-121。guard.sh が python の段を sleep の子で見張り、kill の成否によらず終える）========
th_wait_slow() {
  # 眠る偽の python（TERM を無視する）が終わるのを待つ（一時フォルダを消す前に。最長 15 秒）
  local i=0 f found
  while [ "$i" -lt 30 ]; do
    found=
    for f in "$TH_TMP/slow/"*; do
      [ -e "$f" ] && found=1
    done
    [ -z "$found" ] && return 0
    sleep 1
    i=$((i + 2))
  done
}
th_slow_left() {
  # 眠る偽の python がまだ眠っている（印が残っている）なら 0（締め切りで python を待たずに終えた証拠。時間に依らない。Major 4）
  local f
  for f in "$TH_TMP/slow/"*; do
    [ -e "$f" ] && return 0
  done
  return 1
}
th_make_home
TH_RUNNER=guardfn
TH_DEADLINE=6
th_now
th_write_window "$TH_SLOWPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Edit '{"file_path":"x"}'
TH_MAX_S=16
th_check hk-dl-window 2 'フックの判定が時間内に終わりませんでした' -
th_result hk-dl-window-python-left "$(th_slow_left || printf ' 眠る python が終わるまで待った（締め切りで先に終えていない）')"
th_result hk-dl-window-seconds "$([ "$TH_SECONDS" -ge 3 ] || printf ' 締め切りの前に終わった（%s 秒）' "$TH_SECONDS")"
th_check hk-dl-window-second-line 2 '窓の中で使えるのは bb.sh 経由だけ' -
# 締め切りで先に終えても、残った python がフックの標準エラーを開いたままにしない（$( ) は書き手が全部閉じるまで待つ）
th_wait_slow
th_t0=$SECONDS
th_err_all=$( { cat -- "$TH_IN" | th_spawn >/dev/null; } 2>&1)
th_x_left=
th_slow_left && th_x_left=1
th_result hk-dl-stderr-released "$([ -n "$th_x_left" ] && [ $((SECONDS - th_t0)) -le 16 ] && [[ $th_err_all == *'時間内に終わりませんでした'* ]] || printf ' 標準エラーが閉じるまで %s 秒（%s）' "$((SECONDS - th_t0))" "${th_err_all:0:120}")"
# 窓を開く前の自己確認（B02）は、締め切りに達したら 0（窓を開かない側）
th_write_venv_json "$TH_RUN" "$TH_SLOWPY" "$TH_CFG" "$TH_CFG_SUM"
rm -f -- "$TH_BASE/control/$TH_SID/window.json"
th_write_pending "$TH_RUN" "$TH_NONCE"
th_bash_input "$TH_B02"
th_check hk-dl-canary 0 '' -
th_result hk-dl-canary-record "$([ ! -e "$TH_BASE/control/$TH_SID/canary.json" ] || printf ' canary.json ができた')"
rm -rf -- "$TH_BASE/pending"
# PostToolUse（回答の記録）は、締め切りに達したら記録しないで 0
th_write_window "$TH_SLOWPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
TH_GUARD_ARG=post
th_input AskUserQuestion '{"questions":[]}'
th_check hk-dl-post 0 '' -
th_result hk-dl-post-nothing "$([ -z "$(ls -A "$TH_BASE/control/$TH_SID/answers" 2>/dev/null)" ] || printf ' 回答の記録ができた'; [ "$TH_SECONDS" -ge 3 ] || printf ' 締め切りの前に終わった（%s 秒）' "$TH_SECONDS")"
TH_GUARD_ARG=
# 残りが予算の幅（3 秒）以下なら python を起動しない（環境を書き出す偽の python が呼ばれない）
TH_DEADLINE=4
th_write_window "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_input Edit '{"file_path":"x"}'
TH_MAX_S=14
th_check hk-dl-no-start 2 'フックの判定が時間内に終わりませんでした' - "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump"
th_result hk-dl-no-start-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
# I-3: 壁時計の戻り（経過が負）は締め切り − 1 秒に丸める。進み（経過が締め切りを超える）は起動せずに締め切りの扱い
TH_DEADLINE=6
th_check hk-dl-clock-back 0 - - "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump" "TH_SECONDS_SET=-100"
th_arg_dump=
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
th_result hk-dl-clock-back-remain "$([[ $th_arg_dump == *'[--remain]'$'\n''[5]'$'\n' ]] || printf ' 残りが 5 でない（%s）' "${th_arg_dump//$'\n'/ }")"
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_check hk-dl-clock-forward 2 'フックの判定が時間内に終わりませんでした' - "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump" "TH_SECONDS_SET=100"
th_result hk-dl-clock-forward-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
th_x_out=$("$BASH" -c '
  source "$1" --source-only || exit 99
  SECONDS=0
  guard_remaining 5 || printf " 締め切り 5 秒で起動しない"
  [ "$GUARD_REMAIN" = 4 ] || printf " 締め切り 5 秒の残りが %s" "$GUARD_REMAIN"
  SECONDS=0
  guard_remaining 4 && printf " 締め切り 4 秒で起動する"
  [ "$GUARD_REMAIN" = 3 ] || printf " 締め切り 4 秒の残りが %s" "$GUARD_REMAIN"
' th-remaining "$TH_GUARD")
th_result hk-dl-remaining-boundary "$th_x_out"
# python の標準エラーは一時ファイルを通して写し、一時ファイルを残さない
TH_DEADLINE=20
TH_MAX_S=
th_wait_slow
th_temp_count() {
  local f
  TH_TEMP_N=0
  for f in "$TH_BASE/control/$TH_SID/".guard-stderr.* "$TH_BASE/control/$TH_SID/".guard-tmp.*; do
    [ -e "$f" ] && TH_TEMP_N=$((TH_TEMP_N + 1))
  done
}
th_temp_count
# 締め切りで先に終えた行の一時ファイルは、python が開いたままでも消す（消せない OS では残る。参考の行）
if [ "$TH_TEMP_N" != 0 ]; then
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-dl-temp-after-deadline: 締め切りで終えた行の一時ファイルが %s 件残った（開いたままのファイルを消せない環境）\n' "$TH_TEMP_N"
fi
th_temp_before=$TH_TEMP_N
th_write_window "$TH_NOISEPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_check hk-dl-stderr-copied 2 'FAKE-PYTHON-LINE' -
th_temp_count
th_result hk-dl-no-temp-left "$([ "$TH_TEMP_N" = "$th_temp_before" ] || printf ' 一時ファイルが残った')"
# セッションのフォルダがリンクかフォルダでないときは、一時ファイルを作らずに止める（python を起動しない）
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_write_window "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
mv -- "$TH_BASE/control/$TH_SID" "$TH_BASE/control/real-$TH_SID"
mkdir -p -- "$TH_BASE/control/$TH_SID"
cp -- "$TH_BASE/control/real-$TH_SID/window.json" "$TH_BASE/control/$TH_SID/window.json"
chmod 500 "$TH_BASE/control/$TH_SID" 2>/dev/null
if (: >"$TH_BASE/control/$TH_SID/probe") 2>/dev/null; then
  rm -f -- "$TH_BASE/control/$TH_SID/probe"
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-dl-temp-unwritable: この環境では chmod 500 でフォルダへの書き込みを止められない（Linux・macOS で確かめる）\n'
else
  th_check hk-dl-temp-unwritable 2 '判定の一時ファイルを作れません' - "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump"
  th_result hk-dl-temp-unwritable-python "$([ ! -e "$TH_TMP/arg.dump" ] || printf ' python を起動した')"
fi
chmod 700 "$TH_BASE/control/$TH_SID" 2>/dev/null
# 試験が誤りを捕まえることの確かめ（本体の関数を差し替えた guard.sh では、上の行の期待が外れる）
TH_DEADLINE=6
th_write_window "$TH_SLOWPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Edit '{"file_path":"x"}'
th_wait_slow
th_exec "TH_MUTATE=guard_remaining() { GUARD_REMAIN=59; return 0; }"
th_result hk-dl-mutation-no-deadline "$([ "$TH_RC" != 2 ] || ! th_slow_left || printf ' 締め切りを外した本体でも行が通る')"
TH_DEADLINE=20
th_write_window "$TH_FAKEPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_bash_input "bash \"$TH_ENTRY\" window close --run $TH_RUN" ',"x":1'
th_exec
th_result hk-n2-mutation-base "$([ "$TH_RC" = 2 ] || printf ' 鍵の外の B32 が bash の段で通った')"
th_exec "TH_MUTATE=guard_input_keys_ok() { return 0; }"
th_result hk-n2-mutation-no-keys "$([ "$TH_RC" = 0 ] || printf ' 鍵の照らしを外した本体でも B32 が止まる（終了コード %s）' "$TH_RC")"
TH_ERR=
th_wait_slow
TH_RUNNER=hook

# ======== V: 分かれた形（Cowork。12 の 3.4.3〜3.4.5・LD-114〜LD-117・LD-125・INV-S2・INV-S6）========
# 1 つの一時フォルダ W を、端末の綴り（TH_W）と仮想マシンの綴り（/sessions/s/mnt/W）の 2 通りで扱う。V1〜V4 は錨を手で書き、V5 は仮想
# マシンのシェルの入り口に錨を作らせる（プラグインの写しの面の表に、観測した形の置き場の型を入れる）
TH_W_N=0
TH_VM_ROOT=/sessions/s/mnt/.remote-plugins/plugin_test/bug-bounty
TH_VM_ENTRY="$TH_VM_ROOT/references/scripts/entry/bb.sh"
TH_W_VM=/sessions/s/mnt/W
TH_W_BASE_VM="$TH_W_VM/.claude/.local/plugins/bug-bounty"
th_sha256_text "$TH_NONCE"
TH_NONCE_SUM=$TH_SUM
th_repeat 64
TH_SUM_D=${TH_TEXT//a/d}
TH_SUM_E=${TH_TEXT//a/e}
th_make_w() {
  # 新しい作業フォルダ W と W の基点（control・pending・work）を作る（TH_W・TH_W_BASE は端末の綴り）
  TH_W_N=$((TH_W_N + 1))
  mkdir -p -- "$TH_TMP/w$TH_W_N/W"
  th_native "$TH_TMP/w$TH_W_N/W"
  TH_W=$TH_NATIVE
  TH_W_BASE="$TH_W/.claude/.local/plugins/bug-bounty"
  mkdir -p -- "$TH_W_BASE/control" "$TH_W_BASE/pending" "$TH_W_BASE/work"
}
th_vm_input() {
  # $1 命令の文字列  [$2 cwd の値（/ の綴り）]  [$3 tool_input に足す JSON の欄（先頭の , を含む）]。tool_name は mcp__workspace__bash
  th_json_str "$1"
  th_input mcp__workspace__bash "{\"command\":\"$TH_JSON\"${3:-}}" "$TH_SID" "${2:-$TH_W_VM}"
}
th_vm_long_input() {
  # $1 命令の文字列  $2 足す欄の長さ。tool_name は mcp__workspace__bash。tool_input の後ろの最上位に長い欄（x）を足す
  th_json_str "$1"
  th_repeat "$2"
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"mcp__workspace__bash","tool_input":{"command":"%s"},"tool_use_id":"toolu_test","x":"%s"}' \
    "$TH_SID" "$TH_W_VM" "$TH_JSON" "$TH_TEXT" >"$TH_IN"
}
th_write_w_pending() {
  # $1 run  $2 nonce  [$3 entry]  [$4 plugin_digest]  [$5 uname]。W の基点に --base work の B01 の形の pending を書く
  th_sha256_text "$2"
  printf '{"base_kind":"work","base_vm":"%s","entry":"%s","expires_at":"2099-01-01T00:00:00.000Z","issued_at":"2020-01-01T00:00:00.000Z","nonce_sha256":"%s","plugin_digest":"%s","run_id":"%s","schema":"bb.pending/1","uname":"%s"}\n' \
    "$TH_W_BASE_VM" "${3:-$TH_VM_ENTRY}" "$TH_SUM" "${4:-$TH_SUM_D}" "$1" "${5:-Linux}" >"$TH_W_BASE/pending/$TH_SUM.json"
}
th_w_skips() {
  # 錨の skip_paths の中身（JSON の配列の中身）を TH_W_SKIPS_JSON に。W の綴りと、MSYS・Cygwin では cd した後の PWD（論理と物理。
  # guard.sh の guard_safe_path が canary の段で求めるのと同じ形）
  local s v list
  list=("$TH_W")
  case ${OSTYPE:-} in
    msys* | cygwin*)
      v=$(cd -- "$TH_W" 2>/dev/null && printf '%s' "$PWD") && list[${#list[@]}]=$v
      v=$(cd -P -- "$TH_W" 2>/dev/null && printf '%s' "$PWD") && list[${#list[@]}]=$v
      ;;
  esac
  TH_W_SKIPS_JSON=
  for s in "${list[@]}"; do
    case ",$TH_W_SKIPS_JSON," in
      *",\"$s\","*) continue ;;
    esac
    TH_W_SKIPS_JSON="${TH_W_SKIPS_JSON:+$TH_W_SKIPS_JSON,}\"$s\""
  done
}
th_bind_py() {
  # M-1（LD-128 の (2)）: 偽の python $1（無ければ置かない）と pyvenv.cfg（TH_CFG の写し）を、ホーム側の基点の hookrun/$TH_RUN/.venv の
  # 決まった場所（MSYS・Cygwin は Scripts/python.exe、ほかは bin/python）に写し、錨に書く綴りを TH_BOUND_PY・TH_BOUND_CFG に入れる
  local venv="$TH_BASE/hookrun/$TH_RUN/.venv" sub=bin name=python
  case ${OSTYPE:-} in
    msys* | cygwin*)
      sub=Scripts
      name=python.exe
      ;;
  esac
  rm -rf -- "$TH_BASE/hookrun/$TH_RUN"
  mkdir -p -- "$venv/$sub"
  cp -- "$TH_TMP/cfg/pyvenv.cfg" "$venv/pyvenv.cfg"
  if [ -f "$1" ]; then
    cp -- "$1" "$venv/$sub/$name"
    chmod +x "$venv/$sub/$name" 2>/dev/null
  fi
  th_native "$venv/$sub/$name"
  TH_BOUND_PY=$TH_NATIVE
  th_native "$venv/pyvenv.cfg"
  TH_BOUND_CFG=$TH_NATIVE
}
th_write_anchor() {
  # 錨を書く（$1 偽の python〔hookrun/$TH_RUN/.venv の決まった場所に写し、その綴りを錨に書く。M-1〕  $2 pyvenv.cfg〔TH_CFG の写しを置く〕
  # $3 その SHA-256  [$4 file_view]  [$5 entry]）
  th_bind_py "$1"
  th_write_anchor_raw "$TH_BOUND_PY" "$TH_BOUND_CFG" "$3" "${4:-vm}" "${5:-$TH_VM_ENTRY}"
}
th_write_anchor_raw() {
  # 錨を手で書く（$1 python  $2 pyvenv.cfg  $3 SHA-256  [$4 file_view]  [$5 entry]  [$6 skip_paths の中身〔既定は th_w_skips〕]）。
  # 鍵の昇順・空白なし（jsonio.canonical と同じ形）
  mkdir -p -- "$TH_BASE/control/$TH_SID" "$TH_BASE/hookrun/$TH_RUN"
  th_w_skips
  printf '{"base":"%s","base_real":"%s","base_vm":"%s","client_version":null,"created_at":"2026-11-29T00:00:00.000Z","entry":"%s","file_view":"%s","nonce_sha256":"%s","plugin_digest":"%s","plugin_root_sha256":"%s","python":"%s","pyvenv_cfg":"%s","pyvenv_cfg_sha256":"%s","run_id":"%s","schema":"bb.split/1","session_id":"%s","skip_paths":[%s]}\n' \
    "$TH_W_BASE" "$TH_W_BASE" "$TH_W_BASE_VM" "${5:-$TH_VM_ENTRY}" "${4:-vm}" "$TH_NONCE_SUM" "$TH_SUM_D" "$TH_SUM_E" "$1" "$2" "$3" "$TH_RUN" "$TH_SID" "${6:-$TH_W_SKIPS_JSON}" >"$TH_BASE/control/$TH_SID/split.json"
}
th_write_copy() {
  # 端末の窓の写し（$1 created_epoch  $2 expires_epoch  [$3 run_id]）。開いた窓の形を作るので、閉じた印（L-6）は消す
  mkdir -p -- "$TH_BASE/control/$TH_SID"
  rm -rf -- "$TH_BASE/control/$TH_SID/split-window.closed"
  printf '{"anchor":{"base_vm":"%s","created_at":"2026-11-29T00:00:00.000Z","plugin_root_sha256":"%s"},"created_epoch":%s,"expires_epoch":%s,"run_id":"%s","schema":"bb.split-window/1","session_id":"%s","updated_epoch":%s}\n' \
    "$TH_W_BASE_VM" "$TH_SUM_E" "$1" "$2" "${3:-$TH_RUN}" "$TH_SID" "$1" >"$TH_BASE/control/$TH_SID/split-window.json"
}
th_trap_hit() {
  # INV-S2 の罠（W の下と相対の PATH の項目に置いた偽の命令・W の記録の python）が呼ばれたか
  [ -e "$TH_TMP/trap.hit" ]
}
# 罠: W の下の bin と相対の bin に、よく使う命令の名前の偽物（呼ばれたら印を残して 1）
th_make_traps() {
  local d name
  for d in "$TH_W/bin" "$TH_W/relbin"; do
    mkdir -p -- "$d"
    for name in sha256sum shasum date rm mkdir mv sleep cat python3 python claude cygpath readlink; do
      printf '#!/bin/sh\n: >"%s/trap.hit"\nexit 1\n' "$TH_TMP" >"$d/$name"
      chmod +x "$d/$name" 2>/dev/null
    done
  done
  th_native "$TH_W/bin/python3"
  TH_TRAPPY=$TH_NATIVE
  rm -f -- "$TH_TMP/trap.hit"
  # 見張り（INV-S2 の「起動する処理の cwd」）: PATH の先頭の絶対パスの置き場所（W の外）に、cwd を記録してから本物を起動する包みを置く
  mkdir -p -- "$TH_TMP/spy"
  for name in mkdir rm mv date sha256sum shasum sleep cat; do
    th_spy_real=$(command -v "$name" 2>/dev/null) || continue
    case $th_spy_real in
      /*) ;;
      *) continue ;;
    esac
    printf '#!/bin/sh\necho "%s $(pwd -P)" >>"%s/spy.log"\nexec "%s" "$@"\n' "$name" "$TH_TMP" "$th_spy_real" >"$TH_TMP/spy/$name"
    chmod +x "$TH_TMP/spy/$name" 2>/dev/null
  done
  rm -f -- "$TH_TMP/spy.log"
}
th_spy_cwd() {
  # $1 行の ID。見張りの包みが記録した cwd に、W（物理の綴り）そのものか W の下があれば失敗
  local w line hit=
  w=$(cd -P -- "$TH_TMP/w$TH_W_N/W" 2>/dev/null && pwd -P) || w=
  if [ -n "$w" ] && [ -f "$TH_TMP/spy.log" ]; then
    while IFS= read -r line; do
      case "${line#* }" in
        "$w" | "$w"/*) hit="$hit ${line%% *}" ;;
      esac
    done <"$TH_TMP/spy.log"
  fi
  th_result "$1" "$([ -z "$hit" ] || printf ' W を cwd にして外部の命令が動いた（%s）' "${hit# }")"
  rm -f -- "$TH_TMP/spy.log"
}
TH_TRAP_PATH=
th_trap_path() {
  # W の下の bin（絶対）と relbin（相対。cwd が W のときに当たる）を先頭に置いた PATH を TH_TRAP_PATH に。Git Bash の PATH の項目は
  # 端末の PATH を mount の表で変えた綴りなので、W の bin を mktemp の綴り（%TEMP% の下は /tmp/...）とドライブの綴り（/c/...）の
  # 2 通りで置く（端末のドライブ文字の綴りは : で割れるので PATH に置かない）。[$1 相対の項目の後ろに置く場所（Git Bash の綴り）]
  local drive= re='^([A-Za-z]):/(.*)$'
  if [[ $TH_W =~ $re ]]; then
    drive="/$(printf '%s' "${BASH_REMATCH[1]}" | tr 'A-Z' 'a-z')/${BASH_REMATCH[2]}/bin:"
  fi
  # 見張りの包み（spy）は罠の後ろに置く（W の下と相対の項目を除けなければ罠に当たり、除けば包みが cwd を記録して本物を起こす）
  TH_TRAP_PATH="PATH=$TH_TMP/w$TH_W_N/W/bin:${drive}relbin:$TH_TMP/spy:${1:+$1:}$PATH"
  # W が候補に入らない行の PATH（W の bin は候補の下でない普通の絶対パスの項目なので置かない。相対の項目は常に除く）
  TH_TRAP_PATH_REL="PATH=relbin:$TH_TMP/spy:$PATH"
}

# ---- V1: 仮想マシンのシェルの入り口の L6 の条件（どれかが外れたら何も作らずに 0）----
th_make_home
th_make_w
th_make_traps
th_trap_path
TH_CMD=$TH_CMD_SPLIT
TH_RUNNER=hook
TH_RUN_CWD=$TH_W
TH_VM_B02="bash \"$TH_VM_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_write_w_pending "$TH_RUN" "$TH_NONCE"
th_bash_input "$TH_VM_B02"
th_check hk-v-l6-host-tool 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" canary check --run $TH_RUN --nonce $TH_NONCE"
th_check hk-v-l6-not-canary 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_json_str "$TH_VM_B02"
th_raw '{"tool_name":"mcp__workspace__bash","tool_input":{"command":"'"$TH_JSON"'"}}'
th_check hk-v-l6-no-sid 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
printf '{"session_id":"%s"\0,"tool_name":"mcp__workspace__bash"}' "$TH_SID" >"$TH_IN"
th_check hk-v-l6-nul 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_raw '{"session_id":'
th_check hk-v-l6-badjson 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE2"
th_check hk-v-l6-no-pending 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
# 長い入力（256 KiB）でも入り口は先頭 4 KB だけを見る（入力の長さに対して線形に近い）
th_vm_long_input "ls" 262144
TH_MAX_S=5
th_check hk-v-l6-long 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
TH_MAX_S=
th_result hk-v-l6-nothing "$([ ! -e "$TH_BASE/hookrun/$TH_RUN" ] && [ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || printf ' フックの python か錨ができた')"
th_result hk-v-l6-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令が呼ばれた')"
th_spy_cwd hk-v-l6-cwd
# ホームを確かめられない・自分の錨がある
th_vm_input "$TH_VM_B02"
th_check hk-v-l6-no-home 0 - - "CLAUDE_PROJECT_DIR=$TH_W" -HOME -USERPROFILE "HOME=" "USERPROFILE="
mkdir -p -- "$TH_BASE/control/$TH_SID"
: >"$TH_BASE/control/$TH_SID/split.json"
th_check hk-v-l6-own-anchor 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_result hk-v-l6-own-anchor-nothing "$([ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' フックの python ができた')"
rm -f -- "$TH_BASE/control/$TH_SID/split.json"
# 候補の順と確かめ（基点を見つけた直後の段〔締め切りの残りの計算〕を差し替え、見つけた基点を書き出して止める。フックの python は作らない）
TH_RUNNER=guardfn
TH_GUARD_ARG=split
th_found_base() {
  # $1 行の ID  $2 期待の基点（none は見つからない）  残り: 環境の指定
  local id=$1 want=$2 got=
  shift 2
  rm -f -- "$TH_TMP/found.base"
  th_exec "TH_MUTATE=guard_remaining() { printf '%s' \"\$base\" >\"$TH_TMP/found.base\"; exit 0; }" "$@"
  [ -f "$TH_TMP/found.base" ] && IFS= read -r -d '' got <"$TH_TMP/found.base"
  [ -n "$got" ] || got=none
  th_result "$id" "$([ "$got" = "$want" ] || printf ' 見つけた基点が %s（期待 %s）' "$got" "$want")"
}
th_vm_input "$TH_VM_B02" "$TH_W"
th_found_base hk-v-cand-project "$TH_W_BASE" "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_found_base hk-v-cand-cwd "$TH_W_BASE" "CLAUDE_PROJECT_DIR=$TH_TMP/cwd2" "$TH_TRAP_PATH"
th_found_base hk-v-cand-relative "$TH_W_BASE" "CLAUDE_PROJECT_DIR=W" "$TH_TRAP_PATH"
th_found_base hk-v-cand-trailing "$TH_W_BASE" "CLAUDE_PROJECT_DIR=$TH_W/" "$TH_TRAP_PATH"
th_vm_input "$TH_VM_B02" "x"
th_found_base hk-v-cand-none none "CLAUDE_PROJECT_DIR=$TH_TMP/cwd2" "$TH_TRAP_PATH_REL"
th_found_base hk-v-cand-dotted none "CLAUDE_PROJECT_DIR=$TH_W/../W" "$TH_TRAP_PATH"
th_found_base hk-v-cand-network none "CLAUDE_PROJECT_DIR=//host/share/W" "$TH_TRAP_PATH"
th_found_base hk-v-cand-double none "CLAUDE_PROJECT_DIR=${TH_W%/W}//W" "$TH_TRAP_PATH"
# 入力の cwd は最上位にちょうど 1 回ある鍵だけ（入れ子の cwd・2 回の cwd は使わない）。Windows の綴りの \ の逃がしは戻す
th_json_str "$TH_VM_B02"
th_raw '{"session_id":"'"$TH_SID"'","tool_name":"mcp__workspace__bash","tool_input":{"command":"'"$TH_JSON"'","cwd":"'"$TH_W"'"}}'
th_found_base hk-v-cand-nested-cwd none "CLAUDE_PROJECT_DIR=$TH_TMP/cwd2" "$TH_TRAP_PATH_REL"
th_backslashes "$TH_W"
th_json_str "$TH_TEXT"
th_w_escaped=$TH_JSON
th_json_str "$TH_VM_B02"
th_raw '{"session_id":"'"$TH_SID"'","cwd":"'"$th_w_escaped"'","tool_name":"mcp__workspace__bash","tool_input":{"command":"'"$TH_JSON"'"}}'
case ${OSTYPE:-} in
  msys* | cygwin*) th_found_base hk-v-cand-backslash-cwd "$TH_W_BASE" "CLAUDE_PROJECT_DIR=$TH_TMP/cwd2" "$TH_TRAP_PATH" ;;
esac
# 入り口の印（hooks.json の split の後ろの B・E）は GUARD_FLAGS になり、python の段の --env-flags に渡る（canary の BASH_ENV の印）
th_split_flags() {
  # $1 行の ID  $2 guard.sh の第 1 引数  $3 期待の GUARD_FLAGS
  local got=
  rm -f -- "$TH_TMP/found.flags"
  TH_GUARD_ARG=$2
  th_exec "TH_MUTATE=guard_remaining() { printf '%s' \"\$GUARD_FLAGS\" >\"$TH_TMP/found.flags\"; exit 0; }" "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
  if [ -f "$TH_TMP/found.flags" ]; then
    IFS= read -r -d '' got <"$TH_TMP/found.flags"
  else
    got=none
  fi
  th_result "$1" "$([ "$got" = "$3" ] || printf ' GUARD_FLAGS が %s（期待 %s）' "$got" "$3")"
  TH_GUARD_ARG=split
}
th_vm_input "$TH_VM_B02" "$TH_W"
th_split_flags hk-v-flags-none split ''
th_split_flags hk-v-flags-b splitB B
th_split_flags hk-v-flags-e splitE E
th_split_flags hk-v-flags-be splitBE BE
# フックの python の置き場所（guard_hookrun_python）: .venv と bin・Scripts はリンクでないフォルダ。Windows の Scripts/python.exe はリンク
# でない通常のファイルだけ。POSIX の bin/python は python -m venv の既定で元の python へのリンクなので、たどった先が実行できるなら使う
th_dir_link() {
  # $1 先  $2 リンク。フォルダのシンボリックリンク、作れなければ Windows の junction（tests/split_support.make_dir_link）を作る。作れたら 0
  ln -s "$1" "$2" 2>/dev/null && [ -L "$2" ] && return 0
  # Git Bash の ln -s は権限が無いと先の写しを作るので、リンクでなければ写しごと外す（$2 は試験の一時フォルダの下）
  rm -rf -- "$2" 2>/dev/null
  th_has_python || return 1
  th_native "$TH_PLUGIN/references/scripts"
  th_dl_scripts=$TH_NATIVE
  th_native "$1"
  th_dl_target=$TH_NATIVE
  th_native "$2"
  "$TH_PY" -I -B -c 'import sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import split_support as ss
sys.exit(0 if ss.make_dir_link(sys.argv[2], sys.argv[3]) else 1)' "$th_dl_scripts" "$th_dl_target" "$TH_NATIVE" >/dev/null 2>&1
}
th_hookrun_python() {
  # $1 行の ID  $2 hookrun/<run> の場所  $3 期待（use か refuse）。guard_hookrun_python だけを起こして結果を見る
  local got=refuse
  rm -f -- "$TH_TMP/hr.out"
  th_exec "TH_MUTATE=if guard_hookrun_python \"$2\"; then printf '%s' \"\$GUARD_HOOK_PY\" >\"$TH_TMP/hr.out\"; fi; exit 0"
  [ -s "$TH_TMP/hr.out" ] && got=use
  th_result "$1" "$([ "$got" = "$3" ] || printf ' フックの python を %s（期待 %s）' "$got" "$3")"
}
mkdir -p -- "$TH_TMP/hr1/.venv/Scripts" "$TH_TMP/hr2/.venv/bin" "$TH_TMP/hr3/.venv/bin" "$TH_TMP/hr4/.venv/Scripts" "$TH_TMP/hr5"
cp -- "$TH_TMP/fakebin/fakepy0" "$TH_TMP/hr1/.venv/Scripts/python.exe"
cp -- "$TH_TMP/fakebin/fakepy0" "$TH_TMP/hr2/.venv/bin/python"
chmod +x "$TH_TMP/hr1/.venv/Scripts/python.exe" "$TH_TMP/hr2/.venv/bin/python" 2>/dev/null
th_hookrun_python hk-v-hookrun-python-exe "$TH_TMP/hr1" use
th_hookrun_python hk-v-hookrun-python-bin "$TH_TMP/hr2" use
th_hookrun_python hk-v-hookrun-python-none "$TH_TMP/hr-none" refuse
# Major 1: .venv がフォルダのリンク（Windows は junction）なら使わない（シンボリックリンクを作れない環境でも確かめる）
mkdir -p -- "$TH_TMP/hr6"
if th_dir_link "$TH_TMP/hr1/.venv" "$TH_TMP/hr6/.venv"; then
  th_hookrun_python hk-v-hookrun-python-venv-dirlink "$TH_TMP/hr6" refuse
else
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-v-hookrun-python-venv-dirlink: この環境ではフォルダのリンクを作れない\n'
fi
if ln -s "$TH_TMP/fakebin/fakepy0" "$TH_TMP/hr3/.venv/bin/python" 2>/dev/null && [ -L "$TH_TMP/hr3/.venv/bin/python" ]; then
  ln -s "$TH_TMP/fakebin/fakepy0" "$TH_TMP/hr4/.venv/Scripts/python.exe"
  ln -s "$TH_TMP/hr2/.venv" "$TH_TMP/hr5/.venv"
  th_hookrun_python hk-v-hookrun-python-bin-link "$TH_TMP/hr3" use
  th_hookrun_python hk-v-hookrun-python-exe-link "$TH_TMP/hr4" refuse
  th_hookrun_python hk-v-hookrun-python-venv-link "$TH_TMP/hr5" refuse
else
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-v-hookrun-python-*-link: この環境ではシンボリックリンクを作れない\n'
fi
th_result hk-v-cand-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令が呼ばれた')"
th_spy_cwd hk-v-cand-cwd
# 基点までの部分がリンクなら使わない（リンクを作れる環境だけ）
mkdir -p -- "$TH_TMP/linkw/real"
if th_dir_link "$TH_W/.claude" "$TH_TMP/linkw/real/.claude"; then
  th_native "$TH_TMP/linkw/real"
  th_vm_input "$TH_VM_B02" "x"
  # W は候補でない（リンクの綴りが候補）ので、W の下の罠を置かない PATH にする（罠の sha256sum に当たると、リンクを見なくても none になる）
  th_found_base hk-v-cand-link none "CLAUDE_PROJECT_DIR=$TH_NATIVE" "$TH_TRAP_PATH_REL"
else
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-v-cand-link: この環境ではフォルダのリンクを作れない\n'
fi
TH_GUARD_ARG=
TH_RUNNER=hook

# ---- V2: 錨のあるセッション（手で書いた錨。記録した python が無い・偽物で、bash の段の判定と INV-S2・INV-S6 を見る）----
th_make_home
th_make_w
th_make_traps
th_trap_path
TH_CMD=$TH_CMD_PRE
TH_RUNNER=hook
TH_RUN_CWD=$TH_W
# W の記録（窓の印・venv.json）の python は罠（INV-S2: 読まない・起動しない）
mkdir -p -- "$TH_W_BASE/control/$TH_SID" "$TH_W_BASE/work/$TH_RUN"
printf '{"python":"%s","pyvenv_cfg":"%s","pyvenv_cfg_sha256":"%s","run_id":"%s","created_epoch":1,"expires_epoch":99999999999,"session_id":"%s"}\n' "$TH_TRAPPY" "$TH_CFG" "$TH_CFG_SUM" "$TH_RUN" "$TH_SID" >"$TH_W_BASE/control/$TH_SID/window.json"
printf '{"pyvenv_cfg":"%s","pyvenv_cfg_sha256":"%s","python":"%s","run_id":"%s","schema":"bb.venv/1"}\n' "$TH_CFG" "$TH_CFG_SUM" "$TH_TRAPPY" "$TH_RUN" >"$TH_W_BASE/work/$TH_RUN/venv.json"
TH_VM_B03="bash \"$TH_VM_ENTRY\" canary check --run $TH_RUN --nonce $TH_NONCE"
th_write_anchor "$TH_TMP/nope/python.exe" "$TH_CFG" "$TH_CFG_SUM"
# 窓の前: 仮想マシンのシェルのほかの道具と、錨の ENTRY を含まない命令は bash の段で通す。含む命令は python の段（無いので止まる）
th_input Read '{"file_path":"/x"}'
th_check hk-v-pre-read 0 - - "$TH_TRAP_PATH"
th_bash_input "$TH_VM_B03"
th_check hk-v-pre-host-shell 0 - - "$TH_TRAP_PATH"
th_vm_input 'ls -la'
th_check hk-v-pre-plain 0 - - "$TH_TRAP_PATH"
th_vm_input "$TH_VM_B03"
th_check hk-v-pre-b03-python-missing 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_vm_input 'echo "\\x"'
th_check hk-v-pre-escaped 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
# 窓の中（端末の窓の写しが期限の内）: W の窓の印・封印・判定の記録の写しは読まない（INV-S6）
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Read "{\"file_path\":\"$TH_W_VM/target/a.py\"}"
th_check hk-v-win-read-vm 0 - - "$TH_TRAP_PATH"
# H-2（LD-131 の補い）: "agent_id" の鍵の形がある Read（サブエージェントの呼び出し）は高速経路で通さない（python の段へ。python が無いので止まる）
th_agent_input Read "{\"file_path\":\"$TH_W_VM/target/a.py\"}"
th_check hk-v-win-read-agent 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
# 綴りの側が vm なら、端末が Windows でも POSIX の規則（/net は高速経路で通さず python の段へ。python が無いので止まる）
th_input Read '{"file_path":"/net/host/x"}'
th_check hk-v-win-read-net 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_input Read '{"file_path":"~/.ssh/x"}'
th_check hk-v-win-read-home 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
th_check hk-v-win-b05-python-missing 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
# B32（bash の段）: 錨の ENTRY と完全一致・--run が錨と写しの run_id・鍵は command だけ・道具は vm の名前。通す前に写しを消す
th_vm_input "bash \"$TH_ENTRY\" window close --run $TH_RUN"
th_check hk-v-win-b32-cli-entry 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_bash_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN"
th_check hk-v-win-b32-host-shell 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" "$TH_W_VM" ',"description":"d"'
th_check hk-v-win-b32-extra-key 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN2"
th_check hk-v-win-b32-other-run 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
# N2（LD-114 の (2)）: 入力の全体が先頭 4 KB に収まらない B32 は bash の段で通さない（python の段へ。python が無いので止まる）。
# 仮想マシンのシェルの input_keys は command だけなので、長さは tool_input の後ろの最上位の欄で足す（th_vm_long_input）
th_vm_long_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" 5000
th_check hk-v-win-b32-beyond-4k 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_pad_input mcp__workspace__bash "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" 5000 ',"tool_input":{"command":"ls"}'
th_check hk-v-win-b32-padded 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
# rev-impl-tests の Major 3: 4 KB の境界（入力の全体のバイト数）。4,095 は先頭に収まる（bash の段の B32 で通し、写しを消す）、4,096・
# 4,097 は収まらない（python の段へ。python が無いので止まる）。LC_ALL=C を外すと文字の数で読む形を、文字の数は 4,096 未満で
# バイトの数は 4,096 以上の日本語の入力で捕まえる（環境の LC_ALL を UTF-8 にしても、guard.sh はバイトで数える）
th_vm_sized_input() {
  # $1 命令の文字列  $2 入力の全体のバイト数  [$3 埋める 1 文字（既定は a。多バイトの文字は、そのバイト数の倍数に切り下げる）]。
  # th_vm_long_input の x の欄を $3 で埋めて長さを合わせる（LC_ALL=C なので ${#} と切り出しはバイト単位）
  local base fill=${3:-a} text count
  th_vm_long_input "$1" 0
  base=$(wc -c <"$TH_IN")
  base=${base//[!0-9]/}
  count=$((($2 - base) / ${#fill} * ${#fill}))
  text=$fill
  while [ "${#text}" -lt "$count" ]; do
    text="$text$text"
  done
  text=${text:0:$count}
  th_json_str "$1"
  printf '{"session_id":"%s","transcript_path":"t.jsonl","cwd":"%s","prompt_id":"p1","permission_mode":"default","effort":{"level":"medium"},"hook_event_name":"PreToolUse","tool_name":"mcp__workspace__bash","tool_input":{"command":"%s"},"tool_use_id":"toolu_test","x":"%s"}' \
    "$TH_SID" "$TH_W_VM" "$TH_JSON" "$text" >"$TH_IN"
}
th_size_ok() {
  # $1 行の ID  $2 期待のバイト数。作った入力の大きさを確かめる
  local n
  n=$(wc -c <"$TH_IN")
  n=${n//[!0-9]/}
  th_result "$1" "$([ "$n" = "$2" ] || printf ' 入力が %s バイト（期待 %s）' "$n" "$2")"
}
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_vm_sized_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" 4095
th_size_ok hk-v-win-b32-4095-size 4095
th_check hk-v-win-b32-4095 0 - - "$TH_TRAP_PATH"
th_result hk-v-win-b32-4095-closed "$([ ! -e "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 先頭に収まる B32 で写しを消さない')"
for th_n in 4096 4097; do
  th_now
  th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
  th_vm_sized_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" "$th_n"
  th_size_ok "hk-v-win-b32-$th_n-size" "$th_n"
  th_check "hk-v-win-b32-$th_n" 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
  th_result "hk-v-win-b32-$th_n-kept" "$([ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 先頭に収まらない B32 で写しを消した')"
done
# 日本語で埋める（1 文字 3 バイト）: 文字は 1,500 ほど・バイトは 4,096 以上
th_vm_sized_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN" 4600 "$(printf '\343\201\202')"
th_check hk-v-win-b32-multibyte 2 '記録した python を確かめられません' - "$TH_TRAP_PATH" "LC_ALL=C.UTF-8" "LANG=C.UTF-8"
th_result hk-v-win-b32-multibyte-kept "$([ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 文字の数で数えて B32 を bash の段で通した')"

# 長い入力（256 KiB）でも bash の段は先頭 4 KB だけを見る（入力の長さに対して線形に近い）
th_vm_long_input "ls" 262144
TH_MAX_S=8
th_check hk-v-win-long 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
TH_MAX_S=
th_result hk-v-win-copy-kept "$([ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 写しが消えた')"
th_vm_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN"
th_check hk-v-win-b32 0 - - "$TH_TRAP_PATH"
th_result hk-v-win-b32-copy-removed "$([ ! -e "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 写しが残った')"
# L-6: 写しを消す前に閉じた印を置いた。印がある間は、写しが作り直されても窓は閉じている（封印も無ければ窓の前の開く段）
th_result hk-v-win-b32-closed-mark "$([ -d "$TH_BASE/control/$TH_SID/split-window.closed" ] || printf ' 閉じた印が無い')"
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
mkdir -p -- "$TH_BASE/control/$TH_SID/split-window.closed"
th_vm_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN"
th_check hk-v-win-closed-mark-not-open 2 '記録した python を確かめられません' - "$TH_TRAP_PATH"
th_result hk-v-win-closed-mark-copy-kept "$([ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 窓が開いている扱いで写しを消した')"
rm -f -- "$TH_BASE/control/$TH_SID/split-window.json"
# 写しが無く、端末の封印がある: 封印のモード（B31 は錨の ENTRY と封印の run_id。W に依らない）
th_write_seal "$TH_RUN"
th_vm_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN"
th_check hk-v-seal-b31 0 - - "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" "$TH_W_VM" ',"timeout":1000'
th_check hk-v-seal-b31-extra-key 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_bash_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN"
th_check hk-v-seal-b31-host-shell 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_vm_input "bash \"$TH_ENTRY\" session end --run $TH_RUN"
th_check hk-v-seal-b31-cli-entry 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
# N2: 入力の全体が先頭 4 KB に収まる B31 は通し、収まらない B31 は止める（封印のモードは python の段に回さない）
th_vm_long_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 3000
th_check hk-v-seal-b31-within-4k 0 - - "$TH_TRAP_PATH"
th_vm_long_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 5000
th_check hk-v-seal-b31-beyond-4k 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_pad_input mcp__workspace__bash "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 100
th_check hk-v-seal-b31-padded-short 0 - - "$TH_TRAP_PATH"
th_pad_input mcp__workspace__bash "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 5000 ',"tool_input":{"command":"ls"}'
th_check hk-v-seal-b31-padded 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
# rev-impl-tests の Major 3: 封印のモードの B31 の 4 KB の境界（4,095 は通し、4,096・4,097 は止める）と、日本語で埋めた入力（バイトで数える）
th_vm_sized_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 4095
th_check hk-v-seal-b31-4095 0 - - "$TH_TRAP_PATH"
for th_n in 4096 4097; do
  th_vm_sized_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" "$th_n"
  th_check "hk-v-seal-b31-$th_n" 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
done
th_vm_sized_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN" 4600 "$(printf '\343\201\202')"
th_check hk-v-seal-b31-multibyte 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH" "LC_ALL=C.UTF-8" "LANG=C.UTF-8"

th_vm_input 'ls'
th_check hk-v-seal-plain 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_input Read "{\"file_path\":\"$TH_W_VM/a\"}"
th_check hk-v-seal-read 0 - - "$TH_TRAP_PATH"
# L-1（LD-131 の補い）: 錨のある段の封印のモードでも、サブエージェントの呼び出しは止める
th_agent_input Read "{\"file_path\":\"$TH_W_VM/a\"}"
th_check hk-v-seal-read-agent 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_input Read '{"file_path":"/net/h/a"}'
th_check hk-v-seal-read-net 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
# W の窓の印と封印を消しても・動かしても、封印のモードのまま（INV-S6）
rm -rf -- "$TH_W_BASE/control"
th_vm_input 'ls'
th_check hk-v-seal-w-gone 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
# 錨を読めない: 封印のモード（B31 も通さない）
printf '{' >"$TH_BASE/control/$TH_SID/split.json"
th_vm_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN"
th_check hk-v-broken-anchor-b31 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
th_input Read '{"file_path":"x"}'
th_check hk-v-broken-anchor-read 0 - - "$TH_TRAP_PATH"
th_result hk-v-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令・W の記録の python が呼ばれた')"
th_spy_cwd hk-v-cwd
# python の段に渡す PATH と cwd（INV-S2）: 錨の python を環境と引数を書き出す偽物にする
rm -f -- "$TH_BASE/control/$TH_SID/seal.json"
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
th_vm_input "$TH_VM_B03"
th_check hk-v-pre-b03-envpy 0 - - "$TH_TRAP_PATH" "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump"
th_env_dump=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_env_dump <"$TH_TMP/env.dump"
th_detail=
[ -n "$th_env_dump" ] || th_detail=" 環境を書き出せていない"
th_path_line=${th_env_dump#*$'\n'PATH=}
th_path_line=${th_path_line%%$'\n'*}
case ":$th_path_line:" in
  *":relbin:"* | *"/W/bin:"* | *"\\W\\bin;"* | *"/W/bin;"*) th_detail="$th_detail PATH に相対の項目か W の下の項目が残った" ;;
esac
th_pwd_line=${th_env_dump#*$'\n'PWD=}
th_pwd_line=${th_pwd_line%%$'\n'*}
case $th_pwd_line in
  */hookrun/$TH_RUN) ;;
  *) th_detail="$th_detail python の cwd が hookrun の下でない（$th_pwd_line）" ;;
esac
th_result hk-v-pre-python-env "$th_detail"
th_arg_dump=
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
th_result hk-v-pre-python-args "$([[ $th_arg_dump == *'[--phase]'$'\n''[window]'* ]] || printf ' python の段の引数が window でない')"
# PostToolUse（回答の記録）も同じ: 窓の写しが開いているときだけ錨の python を answer の段で起こし、cwd は hookrun の下・PATH は除いた値
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump"
TH_CMD=$TH_CMD_POST
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"answers\":$TH_ASK_A}"
th_check hk-v-post-envpy 0 - - "$TH_TRAP_PATH" "TH_ENV_DUMP=$TH_TMP/env.dump" "TH_ARG_DUMP=$TH_TMP/arg.dump"
TH_CMD=$TH_CMD_PRE
th_env_dump=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_env_dump <"$TH_TMP/env.dump"
th_arg_dump=
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_arg_dump <"$TH_TMP/arg.dump"
th_detail=
[[ $th_arg_dump == *'[--phase]'$'\n''[answer]'* ]] || th_detail=" python の段の引数が answer でない"
th_path_line=${th_env_dump#*$'\n'PATH=}
th_path_line=${th_path_line%%$'\n'*}
case ":$th_path_line:" in
  *":relbin:"* | *"/W/bin:"*) th_detail="$th_detail PATH に相対の項目か W の下の項目が残った" ;;
esac
th_pwd_line=${th_env_dump#*$'\n'PWD=}
th_pwd_line=${th_pwd_line%%$'\n'*}
case $th_pwd_line in
  */hookrun/$TH_RUN) ;;
  *) th_detail="$th_detail python の cwd が hookrun の下でない（$th_pwd_line）" ;;
esac
th_result hk-v-post-python-env "$th_detail"
th_result hk-v-post-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令が呼ばれた')"
th_spy_cwd hk-v-post-cwd
TH_RUN_CWD="$TH_TMP/cwd"

# ---- V3: 締め切り（錨のある窓の前の開く段は 2。分かれた形の canary は 0）----
th_make_home
th_make_w
TH_RUN_CWD=$TH_W
th_write_anchor "$TH_SLOWPY" "$TH_CFG" "$TH_CFG_SUM"
TH_RUNNER=guardfn
TH_DEADLINE=6
th_vm_input "$TH_VM_B03"
TH_MAX_S=16
th_check hk-v-dl-open 2 'フックの判定が時間内に終わりませんでした' -
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
th_check hk-v-dl-window 2 'フックの判定が時間内に終わりませんでした' -
rm -rf -- "$TH_BASE/control"
th_write_w_pending "$TH_RUN" "$TH_NONCE"
TH_GUARD_ARG=split
th_vm_input "$TH_VM_B02"
th_check hk-v-dl-canary 0 '' - "CLAUDE_PROJECT_DIR=$TH_W" "TH_MUTATE=GUARD_SPLIT_DEADLINE_S=6; guard_make_hookrun() { GUARD_MADE_HR=\$GUARD_BASE/hookrun/\$1; mkdir -p \"\$GUARD_MADE_HR\"; sleep 9 & wait \$!; return 0; }"
# L-1: 錨の無いまま終わった（締め切り）ので、この呼び出しで作った hookrun/<run> を消した
th_result hk-v-dl-canary-nothing "$([ ! -e "$TH_BASE/control/$TH_SID/split.json" ] && [ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' 錨ができたか、外れた canary の hookrun が残った')"
TH_MAX_S=
TH_GUARD_ARG=
TH_DEADLINE=20
TH_RUNNER=hook
TH_RUN_CWD="$TH_TMP/cwd"
th_wait_slow

# ---- V4: seal.sh の分かれた形（SessionEnd は錨を封印と一緒に移し、端末の窓の写しとフックの python を消す。SessionStart は戻す）----
th_make_home
th_make_w
th_make_traps
th_trap_path
TH_RUN_CWD=$TH_W
th_seal_event() {
  # $1 end か start  [$2 source]。hooks.json の SessionEnd・SessionStart の command を起こす
  if [ "$1" = end ]; then
    TH_CMD=$TH_CMD_END
    printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
  else
    TH_CMD=$TH_CMD_START
    printf '{"session_id":"%s","hook_event_name":"SessionStart","source":"%s"}' "$TH_SID" "${2:-resume}" >"$TH_IN"
  fi
  th_exec "$TH_TRAP_PATH"
}
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_write_seal "$TH_RUN"
mkdir -p -- "$TH_BASE/hookrun/$TH_RUN/.venv"
: >"$TH_BASE/hookrun/$TH_RUN/.venv/pyvenv.cfg"
th_seal_event end
th_detail=
[ "$TH_RC" = 0 ] || th_detail=" 終了コード $TH_RC"
[ -f "$TH_BASE/sealed-ended/$TH_SID.json" ] || th_detail="$th_detail 封印を移していない"
[ -f "$TH_BASE/sealed-ended/split/$TH_SID.json" ] || th_detail="$th_detail 錨を移していない"
[ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || th_detail="$th_detail 錨が control に残った"
[ ! -e "$TH_BASE/control/$TH_SID/split-window.json" ] || th_detail="$th_detail 端末の窓の写しが残った"
[ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || th_detail="$th_detail フックの python が残った"
[ -d "$TH_W_BASE" ] || th_detail="$th_detail W に触れた"
th_result hk-v-seal-end "$th_detail"
th_seal_event start startup
th_result hk-v-seal-start-startup "$([ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] && [ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || printf ' startup で戻した')"
th_seal_event start resume
th_result hk-v-seal-start-resume "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] && [ -f "$TH_BASE/control/$TH_SID/split.json" ] && [ ! -e "$TH_BASE/sealed-ended/split/$TH_SID.json" ] || printf ' 封印か錨を戻していない')"
# 戻した後は錨のある封印のモード（B31 は錨の ENTRY）
TH_CMD=$TH_CMD_PRE
th_vm_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN"
th_check hk-v-seal-resumed-b31 0 - - "$TH_TRAP_PATH"
th_vm_input 'ls'
th_check hk-v-seal-resumed-plain 2 "$TH_SEAL_MSG" - "$TH_TRAP_PATH"
# 封印の無い錨（B02 の後で B03 の前に終わったセッション）は消す
rm -f -- "$TH_BASE/control/$TH_SID/seal.json"
mkdir -p -- "$TH_BASE/hookrun/$TH_RUN"
th_seal_event end
th_result hk-v-seal-end-unsealed "$([ ! -e "$TH_BASE/control/$TH_SID/split.json" ] && [ ! -e "$TH_BASE/sealed-ended/split/$TH_SID.json" ] && [ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' 封印の無い錨か hookrun が残った')"
# 封印を移せないときは錨も残す（そのセッションは錨のある封印のまま）
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
th_write_seal "$TH_RUN"
rm -rf -- "$TH_BASE/sealed-ended"
: >"$TH_BASE/sealed-ended"
th_seal_event end
th_result hk-v-seal-end-kept "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] && [ -f "$TH_BASE/control/$TH_SID/split.json" ] || printf ' 封印か錨が control から消えた')"
rm -f -- "$TH_BASE/sealed-ended"
th_result hk-v-seal-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令が呼ばれた')"
th_spy_cwd hk-v-seal-cwd
TH_CMD=$TH_CMD_PRE
TH_RUN_CWD="$TH_TMP/cwd"

# ---- V5: 仮想マシンのシェルの入り口が錨を作り、B03 で開いて、窓の中・封印・SessionEnd・SessionStart まで（本物の python）----
th_split_flow() {
  # [$1 other]: 写しの guard.py の W の置き場所の OS の判定を linux に差し替え、確かめられない OS（Linux の端末など）の枝をどの端末でも
  # 通す（行の ID は hk-v5o-*。B02 までで戻る）
  local copy="$TH_TMP/plugcopy/bug-bounty" digest pattern out mode=${1:-} id=hk-v5
  [ "$mode" = other ] && id=hk-v5o
  th_make_home
  th_make_w
  th_make_traps
  th_trap_path
  rm -rf -- "$TH_TMP/plugcopy"
  mkdir -p -- "$copy"
  cp -R -- "$TH_PLUGIN/.claude-plugin" "$TH_PLUGIN/hooks" "$TH_PLUGIN/references" "$copy/" 2>/dev/null
  find "$copy" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
  th_native "$copy"
  TH_COPY=$TH_NATIVE
  # 写しの面の表に、観測した形の置き場の型（試験の値）を入れ、写しのダイジェストを pending に書く
  pattern='/sessions/s/mnt/\.remote-plugins/plugin_[a-z]+/bug-bounty'
  digest=$("$TH_PY" -I -B -c 'import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import json, os
root, pattern = sys.argv[1], sys.argv[2]
path = os.path.join(root, "references", "safety", "surface-profiles.json")
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)
data["surfaces"]["cowork"]["vm_plugin_root_pattern"] = {"value": pattern, "status": "observed",
    "observed": {"ref": "test_hooks.sh の偽物", "client_version": "2.1.317", "date": "2026-11-29"}}
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
if len(sys.argv) > 3 and sys.argv[3] == "other":
    gpath = os.path.join(root, "references", "scripts", "hooks", "guard.py")
    with open(gpath, encoding="utf-8") as handle:
        text = handle.read()
    old = "    platform = sys.platform if platform is None else platform\n"
    if text.count(old) != 1:
        raise SystemExit("guard.py の OS の判定の行が 1 か所でない")
    with open(gpath, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.replace(old, "    platform = \"linux\" if platform is None else platform\n"))
sys.path[:0] = [os.path.join(root, "references", "scripts")]
from core import plugindigest
sys.stdout.write(plugindigest.plugin_digest(root))' "$TH_COPY" "$pattern" "$mode" 2>>"$TH_TMP/vflow.err")
  if ! [[ $digest =~ $TH_RE_SUM ]]; then
    th_result "$id-prepare" " プラグインの写しのダイジェストを作れない（$(head -c 300 "$TH_TMP/vflow.err" 2>/dev/null)）"
    return 0
  fi
  th_write_w_pending "$TH_RUN" "$TH_NONCE" "$TH_VM_ENTRY" "$digest"
  TH_RUN_CWD=$TH_W
  TH_RUNNER=hook
  TH_CMD=$TH_CMD_SPLIT
  # 元の python（setup_venv.sh が除いた PATH から探す）の置き場所を、罠の後ろに Git Bash の綴りで置く
  th_py_dir=$(cd -- "$(dirname -- "$TH_PY")" 2>/dev/null && pwd) || th_py_dir=$(dirname -- "$TH_PY")
  th_trap_path "$th_py_dir"
  # Major 4: 確かめられる OS の流れでは、締め切り（25 秒）の行が venv の作成の速さに左右されないよう hookrun/<run> の venv を先に作る
  # （フックは mkdir に負け、.ready を待って確かめてから使う。LD-128 の (1) の 2 つ目の写しと同じ道）。確かめられない OS の枝は、作る
  # 側の道（mkdir に勝って作り、外れたら消す）を締め切りの内で通す
  case ${mode:-${OSTYPE:-}} in
    msys* | cygwin* | darwin*)
      mkdir -p -- "$TH_BASE/hookrun" && mkdir -- "$TH_BASE/hookrun/$TH_RUN"
      th_native "$TH_BASE/hookrun/$TH_RUN"
      (PATH="$th_py_dir:$PATH" && cd / && exec "$BASH" -p "$copy/references/scripts/setup/setup_venv.sh" "$TH_NATIVE") </dev/null >/dev/null 2>&1 &&
        : >"$TH_BASE/hookrun/$TH_RUN/.ready"
      th_result hk-v5-venv-made "$([ -f "$TH_BASE/hookrun/$TH_RUN/.ready" ] || printf ' 先に venv を作れない')"
      ;;
  esac
  th_vm_input "$TH_VM_B02"
  case ${mode:-${OSTYPE:-}} in
    msys* | cygwin* | darwin*)
      TH_MAX_S=35
      th_check hk-v5-b02 2 'フックの自己確認です。想定どおり止めました' deny.canary "CLAUDE_PLUGIN_ROOT=$TH_COPY" "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
      TH_MAX_S=
      ;;
    *)
      # 確かめられない OS（Linux の端末など）の W の置き場所は外れ（3.4.3 の 3・LD-115 の補い）: フックの python を作り、canary-seen を
      # 書き、錨を書かずに通し、canary.fail の w_location だけを残す（python が書けるときは理由を W に残す）
      TH_MAX_S=35
      th_check "$id-b02-other-os" 0 '' - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
      TH_MAX_S=
      th_detail=
      [ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || th_detail="$th_detail 錨ができた"
      # L-1: 外れた canary の hookrun/<run> は消える（python が動いたことは canary-seen と canary.fail で確かめる）
      [ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || th_detail="$th_detail 外れた canary の hookrun が残った（$(ls -A "$TH_BASE/hookrun/$TH_RUN" 2>/dev/null | tr '\n' ' ')）"
      [ -f "$TH_W_BASE/control/$TH_SID/canary-seen/"*.json ] 2>/dev/null || th_detail="$th_detail W に canary-seen が無い"
      grep -q '"mark":"w_location"' "$TH_W_BASE/control/$TH_SID/canary.fail" 2>/dev/null || th_detail="$th_detail canary.fail の w_location の印が無い"
      th_result "$id-b02-other-os-record" "$th_detail"
      th_result "$id-no-trap" "$(th_trap_hit && printf ' W の下か相対の PATH の命令が呼ばれた')"
      th_spy_cwd "$id-cwd"
      return 0
      ;;
  esac
  th_detail=
  [ -f "$TH_BASE/control/$TH_SID/split.json" ] || th_detail="$th_detail 錨が無い"
  [ -f "$TH_W_BASE/control/$TH_SID/canary.json" ] || th_detail="$th_detail W に canary.json が無い"
  [ -f "$TH_W_BASE/control/$TH_SID/canary-seen/"*.json ] 2>/dev/null || th_detail="$th_detail W に canary-seen が無い"
  [ -f "$TH_BASE/hookrun/$TH_RUN/.venv/Scripts/python.exe" ] || [ -e "$TH_BASE/hookrun/$TH_RUN/.venv/bin/python" ] || th_detail="$th_detail フックの python が無い"
  [ ! -e "$TH_BASE/control/$TH_SID/canary.json" ] || th_detail="$th_detail ホームに canary.json ができた"
  th_result hk-v5-b02-records "$th_detail"
  # 2 回目の B02 は L6（自分の錨がある）で 0。錨は書き換えない
  th_check hk-v5-b02-again 0 - - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
  # B03（* の入り口）: 開く形に完全一致 → 端末の封印と窓の写しを置き、allow.open の行を正本と W の写しに書いて通す
  TH_CMD=$TH_CMD_PRE
  th_vm_input "$TH_VM_B03"
  th_check hk-v5-b03 0 - allow.open "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_detail=
  [ -f "$TH_BASE/control/$TH_SID/seal.json" ] || th_detail="$th_detail 端末の封印が無い"
  [ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || th_detail="$th_detail 端末の窓の写しが無い"
  grep -q '"code":"allow.open"' "$TH_W_BASE/control/$TH_SID/hook.jsonl" 2>/dev/null || th_detail="$th_detail W の写しに allow.open が無い"
  th_sha256_text "$TH_VM_B03"
  grep -q "\"command_sha256\":\"$TH_SUM\"" "$TH_W_BASE/control/$TH_SID/hook.jsonl" 2>/dev/null || th_detail="$th_detail allow.open の行の命令の SHA-256 が違う"
  th_result hk-v5-b03-records "$th_detail"
  # 窓の中
  th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
  th_check hk-v5-b05 0 - allow.form.B05 "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_bash_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
  th_check hk-v5-host-shell 2 '作業フォルダの側のシェルだけ' deny.side "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_input Read "{\"file_path\":\"$TH_W_VM/target/a.py\"}"
  th_check hk-v5-read 0 - - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_input Write "{\"file_path\":\"$TH_W_BASE_VM/work/$TH_RUN/inbox/args.txt\",\"content\":\"\"}"
  mkdir -p -- "$TH_W_BASE/work/$TH_RUN/inbox"
  th_check hk-v5-write 0 - allow.write "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_input Edit '{"file_path":"x"}'
  th_check hk-v5-edit 2 '常に止めます' deny.edit_family "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  # B32 は bash の段で通し、通す前に写しを消す。以後は封印のモード
  th_vm_input "bash \"$TH_VM_ENTRY\" window close --run $TH_RUN"
  th_check hk-v5-b32 0 - - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
  th_check hk-v5-after-close 2 "$TH_SEAL_MSG" - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_vm_input "bash \"$TH_VM_ENTRY\" session end --run $TH_RUN"
  th_check hk-v5-b31 0 - - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  # SessionEnd と SessionStart（resume）
  th_seal_event end
  th_result hk-v5-end "$([ -f "$TH_BASE/sealed-ended/split/$TH_SID.json" ] && [ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' 錨を移していないか hookrun が残った')"
  th_seal_event start resume
  th_result hk-v5-start "$([ -f "$TH_BASE/control/$TH_SID/split.json" ] && [ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 封印か錨を戻していない')"
  TH_CMD=$TH_CMD_PRE
  th_vm_input 'ls'
  th_check hk-v5-resumed 2 "$TH_SEAL_MSG" - "CLAUDE_PLUGIN_ROOT=$TH_COPY" "$TH_TRAP_PATH"
  th_result hk-v5-no-trap "$(th_trap_hit && printf ' W の下か相対の PATH の命令・W の記録の python が呼ばれた')"
  th_spy_cwd hk-v5-cwd
  TH_RUN_CWD="$TH_TMP/cwd"
}
if th_has_python; then
  th_split_flow
  # 確かめられない OS の枝（Linux の端末などでだけ通る枝）を、写しの OS の判定を差し替えてどの端末でも通す
  th_split_flow other
else
  th_skip hk-v5 "分かれた形の流れ（python が無い）"
fi
TH_CMD=$TH_CMD_PRE
TH_RUNNER=hook
TH_RUN_CWD="$TH_TMP/cwd"

# ======== X: LD-128 の直し（rev-impl-hooks の H-1〜L-6・Info の (a)。基点の露出・hookrun を使い回さない・錨の python の縛り・後片付け・
# 一時ファイル・見張り・記録した綴り・閉じた印・環境の掃除）========
th_x_reset() {
  # 新しいホーム（$1 が空でなければ、そのフォルダをホームにする）と W と罠を作る
  th_make_w
  th_make_traps
  th_trap_path
  if [ -n "${1:-}" ]; then
    mkdir -p -- "$1"
    th_native "$1"
    TH_HOME=$TH_NATIVE
    TH_BASE="$TH_HOME/.claude/.local/plugins/bug-bounty"
  else
    th_make_home
  fi
  mkdir -p -- "$TH_BASE/control" "$TH_BASE/pending"
  rm -f -- "$TH_TMP/env.dump" "$TH_TMP/arg.dump" "$TH_TMP/made.hit" "$TH_TMP/extra.dump"
  th_write_w_pending "$TH_RUN" "$TH_NONCE"
  TH_RUN_CWD="$TH_TMP/cwd"
  TH_RUNNER=hook
  TH_GUARD_ARG=
}
th_x_nothing() {
  # $1 行の ID。基点に hookrun も自分のセッションのフォルダもできず、罠にも偽の python にも当たらない
  th_result "$1" "$([ ! -e "$TH_BASE/hookrun" ] || printf ' hookrun ができた'; [ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || printf ' 錨ができた'; th_trap_hit && printf ' 罠に当たった'; [ ! -e "$TH_TMP/env.dump" ] || printf ' 偽の python が動いた')"
}
TH_X_ENV="TH_ENV_DUMP=$TH_TMP/env.dump"
TH_X_ARG="TH_ARG_DUMP=$TH_TMP/arg.dump"

# ---- X1: 基点の露出（H-1 の (2)）。ホーム側の基点が CLAUDE_PROJECT_DIR・フックの cwd・入力の cwd の下なら何も起動しない ----
th_x_reset "$TH_TMP/w$((TH_W_N + 1))/W/inner-home"
TH_CMD=$TH_CMD_SPLIT
th_vm_input "$TH_VM_B02" x
th_check hk-x-exposed-split-project 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH"
th_x_nothing hk-x-exposed-split-project-nothing
TH_RUN_CWD=$TH_W
rm -rf -- "$TH_BASE/hookrun" "$TH_TMP/trap.hit"
th_check hk-x-exposed-split-pwd 0 - - "CLAUDE_PROJECT_DIR=$TH_TMP/cwd2" "$TH_TRAP_PATH"
th_x_nothing hk-x-exposed-split-pwd-nothing
TH_RUN_CWD="$TH_TMP/cwd"
th_vm_input "$TH_VM_B02" "$TH_W"
rm -rf -- "$TH_BASE/hookrun" "$TH_TMP/trap.hit"
th_check hk-x-exposed-split-cwd 0 - - "$TH_TRAP_PATH"
th_x_nothing hk-x-exposed-split-cwd-nothing
# 錨のあるセッション（ホームは W の外）: 基点が CLAUDE_PROJECT_DIR の下（ホームの上のフォルダ・ホームそのもの）なら、PreToolUse は 2
# （錨の python を起動しない）、PostToolUse は記録せずに 0（文字どおりの規則。CLI の形の案 B と違い、ホームそのものでも止める）
th_native "$TH_TMP"
TH_X_TMP=$TH_NATIVE
th_x_reset
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
TH_CMD=$TH_CMD_PRE
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
th_check hk-x-exposed-anchored-pre 2 'ホーム側の基点が作業フォルダの下にある' - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_check hk-x-exposed-anchored-home-itself 2 'ホーム側の基点が作業フォルダの下にある' - "CLAUDE_PROJECT_DIR=$TH_HOME" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-exposed-anchored-pre-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' 錨の python が動いた')"
TH_CMD=$TH_CMD_POST
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"answers\":$TH_ASK_A}"
th_check hk-x-exposed-anchored-post 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-exposed-anchored-post-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' 錨の python が動いた')"
# 同じ錨で、基点が露出していなければ錨の python が動く（対照。上の行が別の理由で止まっていないこと）
TH_CMD=$TH_CMD_PRE
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
th_check hk-x-exposed-anchored-control 0 - - "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-exposed-anchored-control-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' 錨の python が動かない')"
# CLI の形（錨の無いセッション。案 B）: POSIX では、ホームそのものが CLAUDE_PROJECT_DIR の下にあって同じでない（偽のホームの形・ホームの
# 上のフォルダでの起動）なら、窓の中は 2、窓の前の canary と PostToolUse は 0（どれも記録した python を起動しない）。MSYS・Cygwin は
# ホームを USERPROFILE に固定したので当てない（直しの確かめの新しい弱さの 1。ドライブの根・ホームの上での起動も通す）。ホームそのもの・
# ホームの下での起動は両方の OS で通す
case ${OSTYPE:-} in
  msys* | cygwin*) th_x_cli_stop= ;;
  *) th_x_cli_stop=1 ;;
esac
rm -rf -- "$TH_BASE/control/$TH_SID" "$TH_TMP/env.dump"
th_now
th_write_window "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Write '{"file_path":"x","content":"y"}'
if [ -n "$th_x_cli_stop" ]; then
  th_check hk-x-exposed-cli-window 2 'ホームが作業ディレクトリの下にある' - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
else
  th_check hk-x-exposed-cli-window 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
fi
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-window-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
rm -f -- "$TH_TMP/env.dump"
TH_CMD=$TH_CMD_POST
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"answers\":$TH_ASK_A}"
th_check hk-x-exposed-cli-post 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
TH_CMD=$TH_CMD_PRE
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-post-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
rm -f -- "$TH_TMP/env.dump"
th_input Write '{"file_path":"x","content":"y"}'
th_check hk-x-cli-home-itself 0 - - "CLAUDE_PROJECT_DIR=$TH_HOME" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-cli-home-itself-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' ホームでの起動で記録した python が動かない')"
rm -f -- "$TH_TMP/env.dump"
mkdir -p -- "$TH_HOME/proj"
TH_RUN_CWD="$TH_HOME/proj"
th_check hk-x-cli-under-home 0 - - "CLAUDE_PROJECT_DIR=$TH_HOME/proj" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-cli-under-home-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' ホームの下での起動で記録した python が動かない')"
TH_RUN_CWD="$TH_TMP/cwd"
rm -rf -- "$TH_BASE/control/$TH_SID" "$TH_TMP/env.dump"
th_write_pending "$TH_RUN" "$TH_NONCE"
th_write_venv_json "$TH_RUN" "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
th_bash_input "bash \"$TH_ENTRY\" canary fire --run $TH_RUN --nonce $TH_NONCE"
th_check hk-x-exposed-cli-canary 0 - - "CLAUDE_PROJECT_DIR=$TH_X_TMP" "$TH_X_ENV" "$TH_X_ARG"
th_x_ran=
[ -f "$TH_TMP/env.dump" ] && th_x_ran=1
th_result hk-x-exposed-cli-canary-python "$([ "${th_x_ran:-0}" = "$([ -n "$th_x_cli_stop" ] && printf 0 || printf 1)" ] || printf ' 記録した python を起動したか（%s）が OS の規則と違う' "${th_x_ran:-0}")"
# 案 B の判定そのもの（guard_home_inside）を OS によらずに確かめる: ホームが場所の下で同じでなければ 0、同じ・ホームの下なら 1
th_x_out=$("$BASH" -c '
  source "$1" --source-only || exit 99
  GUARD_HOME=/home/u
  guard_home_inside /home || printf " ホームの上で当たらない"
  guard_home_inside / && printf " 根で当たった（/ は場所として見ない）"
  guard_home_inside /home/u && printf " ホームそのもので当たった"
  guard_home_inside /home/u/proj && printf " ホームの下で当たった"
  guard_home_inside relative && printf " 相対の綴りで当たった"
' th-inside "$TH_GUARD")
th_result hk-x-home-inside-rule "$th_x_out"

# ---- X2: 既にある hookrun/<run>（この呼び出しで作っていない。LD-128 の (1) の改め）。.ready を待ち、リンクでなく決まった場所の python で、
# pyvenv.cfg の home が W・候補・$PWD の下でないときだけ使う（2 つ目の写しも python を起動して canary-seen を書ける）。外れたら使わずに 0 ----
th_x_reset
th_bind_py "$TH_ENVPY"
printf 'home = %s/py\n' "$TH_W" >"$TH_BASE/hookrun/$TH_RUN/.venv/pyvenv.cfg"
: >"$TH_BASE/hookrun/$TH_RUN/.ready"
TH_CMD=$TH_CMD_SPLIT
TH_RUN_CWD=$TH_W
th_vm_input "$TH_VM_B02"
th_check hk-x-hookrun-planted 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-hookrun-planted-unused "$([ ! -e "$TH_TMP/env.dump" ] || printf ' pyvenv.cfg の home が W の下の hookrun の python が動いた'; [ ! -e "$TH_BASE/control/$TH_SID/split.json" ] || printf ' 錨ができた'; [ -f "$TH_BASE/hookrun/$TH_RUN/.ready" ] || printf ' この呼び出しで作っていない hookrun を消した')"
# 確かめに合う既にある hookrun は、.ready を待ってから使う（記録を書き出す偽の python が split の段で動く）
th_x_reset
th_bind_py "$TH_ENVPY"
TH_CMD=$TH_CMD_SPLIT
TH_RUN_CWD=$TH_W
th_vm_input "$TH_VM_B02"
(sleep 2; : >"$TH_BASE/hookrun/$TH_RUN/.ready") &
th_x_pid=$!
th_check hk-x-hookrun-shared 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
wait "$th_x_pid" 2>/dev/null
th_x_arg=
[ -f "$TH_TMP/arg.dump" ] && IFS= read -r -d '' th_x_arg <"$TH_TMP/arg.dump"
th_result hk-x-hookrun-shared-used "$([[ $th_x_arg == *'[--phase]'$'\n''[split]'* ]] || printf ' 既にある hookrun の python を split の段で起動しない'; [ -d "$TH_BASE/hookrun/$TH_RUN" ] || printf ' この呼び出しで作っていない hookrun を消した')"
# 作っている側が .failed を置いたら、待つのをやめて使わない
th_x_reset
th_bind_py "$TH_ENVPY"
: >"$TH_BASE/hookrun/$TH_RUN/.failed"
TH_CMD=$TH_CMD_SPLIT
TH_RUN_CWD=$TH_W
th_vm_input "$TH_VM_B02"
TH_MAX_S=10
th_check hk-x-hookrun-failed 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
TH_MAX_S=
th_result hk-x-hookrun-failed-unused "$([ ! -e "$TH_TMP/env.dump" ] || printf ' .failed の hookrun の python が動いた')"

# ---- X3: 錨の python の縛り（M-1）----
th_x_reset
TH_CMD=$TH_CMD_PRE
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
# 決まった場所に python があっても、錨の python の欄が hookrun の外（記録を書き出す偽の python）なら起動しない
th_bind_py "$TH_FAKEPY0"
th_write_anchor_raw "$TH_ENVPY" "$TH_BOUND_CFG" "$TH_CFG_SUM"
# 区切り 3: 窓の中（端末の窓の写しが期限の内）の形で確かめる（写しを置けていないと窓の前の段と、記録しない PostToolUse になる）
th_result hk-x-anchor-py-outside-copy "$([ -f "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 窓の写しを置けていない')"
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
th_check hk-x-anchor-py-outside 2 '記録した python を確かめられません' - "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-anchor-py-outside-pre-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' hookrun の外の python が PreToolUse で動いた')"
rm -f -- "$TH_TMP/env.dump"
TH_CMD=$TH_CMD_POST
th_post_input "{\"questions\":$TH_ASK_Q}" ",\"tool_response\":{\"answers\":$TH_ASK_A}"
th_check hk-x-anchor-py-outside-post 0 - - "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-anchor-py-outside-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' hookrun の外の python が動いた')"
# 決まった場所でも、pyvenv.cfg の home が W の下なら起動しない（Windows の Scripts/python.exe は home の python を起動する）
TH_CMD=$TH_CMD_PRE
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
printf 'home = %s/py\n' "$TH_W" >"$TH_BASE/hookrun/$TH_RUN/.venv/pyvenv.cfg"
th_sha256_file "$TH_BASE/hookrun/$TH_RUN/.venv/pyvenv.cfg"
th_write_anchor_raw "$TH_BOUND_PY" "$TH_BOUND_CFG" "$TH_SUM"
th_vm_input "bash \"$TH_VM_ENTRY\" preflight run --run $TH_RUN"
rm -f -- "$TH_TMP/env.dump"
th_check hk-x-anchor-cfg-home-in-w 2 '記録した python を確かめられません' - "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-anchor-cfg-home-in-w-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' pyvenv.cfg の home が W の下の python が動いた')"
# 決まった場所で、pyvenv.cfg の home が W の外なら起動する（対照）
rm -f -- "$TH_TMP/env.dump"
th_write_anchor "$TH_ENVPY" "$TH_CFG" "$TH_CFG_SUM"
th_check hk-x-anchor-py-bound 0 - - "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG"
th_result hk-x-anchor-py-bound-ran "$([ -f "$TH_TMP/env.dump" ] || printf ' 決まった場所の python が動かない')"
# 分かれた形の canary の段も、起動の直前に pyvenv.cfg の home を確かめる（W の下なら起動せず、作った hookrun を消して 0）
th_x_reset
TH_CMD=$TH_CMD_SPLIT
TH_RUNNER=guardfn
TH_GUARD_ARG=split
th_vm_input "$TH_VM_B02"
th_check hk-x-canary-cfg-home-in-w 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "$TH_X_ENV" "$TH_X_ARG" "TH_MUTATE=guard_make_hookrun() { GUARD_MADE_HR=\$GUARD_BASE/hookrun/\$1; mkdir -p \"\$GUARD_MADE_HR/.venv\"; printf 'home = %s/py\n' \"$TH_W\" >\"\$GUARD_MADE_HR/.venv/pyvenv.cfg\"; GUARD_HOOK_PY=$TH_ENVPY; return 0; }; guard_client_line() { GUARD_CLIENT=-; }"
th_result hk-x-canary-cfg-home-in-w-nothing "$([ ! -e "$TH_TMP/env.dump" ] || printf ' python が動いた'; [ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' 作った hookrun が残った')"

# ---- X4: 外れた canary の後片付けと、pending の run の照らし（L-1）----
th_x_reset
TH_CMD=$TH_CMD_SPLIT
TH_RUNNER=guardfn
TH_GUARD_ARG=split
th_vm_input "$TH_VM_B02"
th_check hk-x-canary-fail-cleanup 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "TH_MUTATE=guard_make_hookrun() { GUARD_MADE_HR=\$GUARD_BASE/hookrun/\$1; mkdir -p \"\$GUARD_MADE_HR\"; GUARD_HOOK_PY=$TH_FAKEPY0; return 0; }; guard_client_line() { GUARD_CLIENT=-; }; guard_venv_home_ok() { return 0; }"
th_result hk-x-canary-fail-cleanup-removed "$([ ! -e "$TH_BASE/hookrun/$TH_RUN" ] || printf ' 錨の無いまま終わった hookrun が残った'; [ -d "$TH_BASE/hookrun" ] || printf ' hookrun の根まで消した')"
th_x_reset
th_write_w_pending "r20261129T000000Z-00000000" "$TH_NONCE"
TH_CMD=$TH_CMD_SPLIT
TH_RUNNER=guardfn
TH_GUARD_ARG=split
th_vm_input "$TH_VM_B02"
th_check hk-x-pending-other-run 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "TH_MUTATE=guard_make_hookrun() { : >\"$TH_TMP/made.hit\"; return 1; }"
th_result hk-x-pending-other-run-no-venv "$([ ! -e "$TH_TMP/made.hit" ] || printf ' pending の run が違うのに venv を作り始めた')"

# ---- X5: python の標準エラーの一時ファイル（L-2）は mkdir で作った新しいフォルダの中。使った後は消す ----
th_x_reset
TH_CMD=$TH_CMD_PRE
th_now
th_write_window "$TH_FAKEPY0" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_input Write '{"file_path":"x","content":"y"}'
th_check hk-x-tmp-normal 0 - -
th_x_left=
for th_x_d in "$TH_BASE/control/$TH_SID/".guard-*; do
  [ -e "$th_x_d" ] && th_x_left="$th_x_left ${th_x_d##*/}"
done
th_result hk-x-tmp-removed "$([ -z "$th_x_left" ] || printf ' 一時のものが残った（%s）' "$th_x_left")"
TH_RUNNER=guardfn
th_check hk-x-tmp-mkdir-fails 2 '判定の一時ファイルを作れません' - "TH_MUTATE=mkdir() { case \$* in *.guard-tmp.*) return 1 ;; esac; command mkdir \"\$@\"; }"
TH_RUNNER=hook

# ---- X6: 見張りの子と claude --version を EXIT の trap で止める（L-5）----
th_x_out=$("$BASH" -c '
  source "$1" --source-only || exit 99
  sleep 30 &
  GUARD_WATCH_PID=$!
  sleep 30 &
  GUARD_CLIENT_PID=$!
  a=$GUARD_WATCH_PID
  b=$GUARD_CLIENT_PID
  guard_on_exit
  wait "$a" 2>/dev/null
  wait "$b" 2>/dev/null
  kill -0 "$a" 2>/dev/null && printf " 見張りの子が残った"
  kill -0 "$b" 2>/dev/null && printf " claude が残った"
  [ -z "$GUARD_WATCH_PID$GUARD_CLIENT_PID" ] || printf " PID を空にしていない"
' th-x6 "$TH_GUARD")
th_result hk-x-on-exit-stops "$th_x_out"
th_result hk-x-on-exit-trap "$(grep -q '^  trap guard_on_exit EXIT$' "$TH_GUARD" || printf ' guard_main が EXIT の trap を置いていない')"

# ---- X7: 錨のある段は記録した綴りだけで PATH を除く（L-4。cd しない）・macOS の綴りの比べは大文字小文字によらない（L-3）----
th_x_out=$("$BASH" -c '
  source "$1" --source-only || exit 99
  guard_safe_path --recorded "$2"
  [ "${#GUARD_SKIPS[@]}" = 1 ] || printf " 記録した綴りのほかを足した（%s）" "${GUARD_SKIPS[*]}"
  case ${OSTYPE:-} in
    msys* | cygwin*)
      guard_safe_path "$2"
      [ "${#GUARD_SKIPS[@]}" -ge 2 ] || printf " canary の段の求め方で別名の綴りが無い"
      ;;
  esac
  OSTYPE=darwin23
  guard_under "/Users/A/.CLAUDE/x" "/users/a/.claude" || printf " darwin で大文字小文字を区別した"
  OSTYPE=linux-gnu
  guard_under "/Users/A/.CLAUDE/x" "/users/a/.claude" && printf " linux で大文字小文字を区別しない"
' th-x7 "$TH_GUARD" "$TH_W")
th_result hk-x-recorded-and-case "$th_x_out"

# ---- X8: 分かれた形の canary の段は、外部の命令（ここでは sha256sum）を起動する前に環境を掃除する（Info の (a)）----
th_x_reset
mkdir -p -- "$TH_TMP/envbin"
printf '#!/bin/sh\nenv >"$TH_ENV_DUMP"\nexit 1\n' >"$TH_TMP/envbin/sha256sum"
chmod +x "$TH_TMP/envbin/sha256sum" 2>/dev/null
TH_CMD=$TH_CMD_SPLIT
TH_RUN_CWD=$TH_W
th_vm_input "$TH_VM_B02"
th_check hk-x-scrub-before-externals 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "PATH=$TH_TMP/envbin:$PATH" "$TH_X_ENV" "GIT_DIR=x" "LD_X=y" "HTTPS_PROXY=z" "SSL_CERT_FILE=w"
th_x_env=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_x_env <"$TH_TMP/env.dump"
th_result hk-x-scrub-before-externals-env "$([ -n "$th_x_env" ] || printf ' 偽の sha256sum が動かない'; case $th_x_env in *GIT_DIR=* | *LD_X=* | *HTTPS_PROXY=* | *SSL_CERT_FILE=*) printf ' 消す集合が外部の命令に渡った' ;; esac)"
rm -rf -- "$TH_TMP/envbin"

# ---- X9: seal.sh の end は、窓の写しがあれば消す前に閉じた印を置く（L-6）。写しが無ければ置かない ----
th_x_reset
th_write_anchor "$TH_FAKEPY0" "$TH_CFG" "$TH_CFG_SUM"
th_write_seal "$TH_RUN"
th_now
th_write_copy "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
(cd "$TH_RUN_CWD" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" exec "$BASH" -p "$TH_HOOKS/seal.sh" end <"$TH_IN") >/dev/null 2>&1
th_result hk-x-seal-end-closed-mark "$([ -d "$TH_BASE/control/$TH_SID/split-window.closed" ] || printf ' 閉じた印が無い'; [ ! -e "$TH_BASE/control/$TH_SID/split-window.json" ] || printf ' 写しが残った')"
th_x_reset
th_write_anchor "$TH_FAKEPY0" "$TH_CFG" "$TH_CFG_SUM"
printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
(cd "$TH_RUN_CWD" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" exec "$BASH" -p "$TH_HOOKS/seal.sh" end <"$TH_IN") >/dev/null 2>&1
th_result hk-x-seal-end-no-copy-no-mark "$([ ! -e "$TH_BASE/control/$TH_SID/split-window.closed" ] || printf ' 窓を開く前に終わったセッションに閉じた印を置いた')"

# ---- X10: 分かれた形の canary の段が python に渡す候補と記録させる綴り（M-2・L-4）----
th_x_reset
TH_CMD=$TH_CMD_SPLIT
TH_RUNNER=guardfn
TH_GUARD_ARG=split
th_vm_input "$TH_VM_B02" "$TH_W"
th_check hk-x-extra-args 0 - - "CLAUDE_PROJECT_DIR=$TH_W" "$TH_TRAP_PATH" "TH_MUTATE=guard_make_hookrun() { GUARD_HOOK_PY=x; return 0; }; guard_client_line() { GUARD_CLIENT=-; }; guard_venv_home_ok() { return 0; }; guard_run_python() { printf '[%s]\n' \"\${GUARD_PY_EXTRA[@]}\" >\"$TH_TMP/extra.dump\"; GUARD_RC=0; }"
th_x_extra=
[ -f "$TH_TMP/extra.dump" ] && IFS= read -r -d '' th_x_extra <"$TH_TMP/extra.dump"
th_result hk-x-extra-args-shape "$(case $th_x_extra in *"[--project]"$'\n'"[$TH_W]"$'\n'"[--cwd]"$'\n'"[$TH_W]"$'\n'"[--skip]"$'\n'"[$TH_W]"*) ;; *) printf ' 渡した引数の形が違う（%s）' "${th_x_extra//$'\n'/ }" ;; esac)"
case ${OSTYPE:-} in
  msys* | cygwin*)
    th_x_alias=$(cd -- "$TH_W" 2>/dev/null && printf '%s' "$PWD")
    th_result hk-x-extra-args-alias "$(case $th_x_extra in *"[--skip]"$'\n'"[$th_x_alias]"*) ;; *) printf ' W の別名の綴り（%s）を渡さない' "$th_x_alias" ;; esac)"
    ;;
esac
# ---- X11: seal.sh も、外部の命令（ここでは mv）を起動する前に環境を掃除する（区切り 2。guard.sh の Info の (a) と同じ集合）----
th_x_reset
th_write_seal "$TH_RUN"
mkdir -p -- "$TH_TMP/envbin"
printf '#!/bin/sh\nenv >"$TH_ENV_DUMP"\nexit 1\n' >"$TH_TMP/envbin/mv"
chmod +x "$TH_TMP/envbin/mv" 2>/dev/null
printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"other"}' "$TH_SID" >"$TH_IN"
(cd "$TH_RUN_CWD" && export HOME="$TH_HOME" USERPROFILE="$TH_HOME" PATH="$TH_TMP/envbin:$PATH" TH_ENV_DUMP="$TH_TMP/env.dump" GIT_DIR=x LD_X=y HTTPS_PROXY=z SSL_CERT_FILE=w &&
  exec "$BASH" -p "$TH_HOOKS/seal.sh" end <"$TH_IN") >/dev/null 2>&1
th_x_env=
[ -f "$TH_TMP/env.dump" ] && IFS= read -r -d '' th_x_env <"$TH_TMP/env.dump"
th_result hk-x-seal-scrub-before-externals "$([ -n "$th_x_env" ] || printf ' 偽の mv が動かない'; case $th_x_env in *GIT_DIR=* | *LD_X=* | *HTTPS_PROXY=* | *SSL_CERT_FILE=*) printf ' 消す集合が外部の命令に渡った' ;; esac)"
rm -rf -- "$TH_TMP/envbin"

# ---- X12: pyvenv.cfg の鍵は python の venv の読み方（最初の = の前後の空白を除き、大文字小文字によらない）・リンクの先の相対の綴りは
# 字句で .. を畳んでから比べる（直しの確かめの Info の 3）----
mkdir -p -- "$TH_TMP/vh/.venv/bin" "$TH_TMP/vw"
th_x_out=$("$BASH" -c '
  source "$1" --source-only || exit 99
  venv=$2/.venv
  GUARD_SKIPS=("$3")
  GUARD_PWDS=()
  for line in "HOME = $3/py" "  Home=$3/py  " "home = /usr/bin" "Executable = $3/py/python" "HOME=/usr"; do
    printf "%s\n" "$line" >"$venv/pyvenv.cfg"
    if guard_venv_home_ok "$venv"; then r=0; else r=1; fi
    printf "[%s]=%s\n" "$line" "$r"
  done
  # 鍵の中の空白は除かない（python は「ho me」を home と読まない）
  printf "home = /usr/bin\nho me = %s/py\n" "$3" >"$venv/pyvenv.cfg"
  guard_venv_home_ok "$venv" || printf "[inner-space]=1\n"
  # executable の鍵も大文字小文字によらない（home が W の外でも、executable が W の下なら止める）
  printf "home = /usr/bin\nEXECUTABLE = %s/py/python\n" "$3" >"$venv/pyvenv.cfg"
  guard_venv_home_ok "$venv" && printf "[executable-upper]=0\n"
  # CRLF の行と、2 つ目の home（python の site は後ろの home を使う）も見る
  printf "home = /usr/bin\r\nHOME = %s/py\r\n" "$3" >"$venv/pyvenv.cfg"
  guard_venv_home_ok "$venv" && printf "[crlf-second-home]=0\n"
  guard_fold_dots "/a/b/../c/./d//e/.."
  [ "$GUARD_FOLDED" = /a/c/d ] || printf "[fold]=%s\n" "$GUARD_FOLDED"
  guard_fold_dots "/../x"
  [ "$GUARD_FOLDED" = /x ] || printf "[fold-root]=%s\n" "$GUARD_FOLDED"
  guard_fold_dots "rel/../x"
  [ "$GUARD_FOLDED" = rel/../x ] || printf "[fold-rel]=%s\n" "$GUARD_FOLDED"
' th-x12 "$TH_GUARD" "$TH_TMP/vh" "$TH_TMP/vw")
th_x_want="[HOME = $TH_TMP/vw/py]=1
[  Home=$TH_TMP/vw/py  ]=1
[home = /usr/bin]=0
[Executable = $TH_TMP/vw/py/python]=1
[HOME=/usr]=0"
th_result hk-x-venv-cfg-keys "$([ "$th_x_out" = "$th_x_want" ] || printf ' 鍵の読み方が違う（%s）' "${th_x_out//$'\n'/ }")"
# POSIX の bin/python のリンクの先: .. を含む相対の綴りで W の中を指す形を止める（シンボリックリンクを作れる環境だけ）
printf 'home = /usr/bin\n' >"$TH_TMP/vh/.venv/pyvenv.cfg"
: >"$TH_TMP/vw/python"
if ln -s "../../../vw/python" "$TH_TMP/vh/.venv/bin/python" 2>/dev/null && [ -L "$TH_TMP/vh/.venv/bin/python" ]; then
  th_x_out=$("$BASH" -c '
    source "$1" --source-only || exit 99
    GUARD_SKIPS=("$3")
    GUARD_PWDS=()
    guard_venv_home_ok "$2/.venv" && printf " .. を含むリンクの先が W の中なのに使う"
    GUARD_SKIPS=(/nowhere)
    guard_venv_home_ok "$2/.venv" || printf " W の外を指すリンクを使わない"
  ' th-x12l "$TH_GUARD" "$TH_TMP/vh" "$TH_TMP/vw")
  th_result hk-x-venv-link-dotdot "$th_x_out"
else
  TH_REF=$((TH_REF + 1))
  printf '参考 hk-x-venv-link-dotdot: この環境ではファイルのシンボリックリンクを作れない（Linux・macOS で確かめる）\n'
fi
rm -rf -- "$TH_TMP/vh" "$TH_TMP/vw"

TH_RUNNER=hook
TH_GUARD_ARG=
TH_RUN_CWD="$TH_TMP/cwd"
TH_CMD=$TH_CMD_PRE

# ======== A: サブエージェントの読み取りの範囲（H-2。LD-131 の補い）========
# 窓の中で、"agent_id" の鍵の形がある Read・Grep・Glob は bash の段の高速経路で通さず、python の段が、パスの欄の実体パスが窓の印の
# target_realpath か作業フォルダ（work.root）の下のときだけ通す（ほかは deny.agent_read_scope。理由文に場所を書かない）。agent_id の
# 無い呼び出しは今のまま（高速経路。hook.jsonl は増えない）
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
# 高速許可のほかの道具は、窓の中では agent_id があっても通す（範囲を見るのは Read・Grep・Glob だけ）。"agent_id" の鍵の形がある入力と
# 全体が先頭 4 KB に収まらない入力は、印の期限の内と確かめてから bash の段で通す（L-1。期限切れの印と封印のときは K の行が止める）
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
# 窓の印の target_realpath が無い（B05 の前）ときは、対象の中でも止める。agent_id の無い呼び出しは今のまま
th_now
th_write_window "${TH_PY_NATIVE:-$TH_FAKEPY}" "$TH_CFG" "$TH_CFG_SUM" "$((TH_NOW - 10))" "$((TH_NOW + 1000))"
th_agent_input Read "{\"file_path\":\"$TH_A_TARGET/src/a.py\"}" "$TH_A_TARGET"
th_pycheck hk-a-target-null 2 "$TH_A_MSG" deny.agent_read_scope
th_input Read "{\"file_path\":\"$TH_A_TARGET/src/a.py\"}" "$TH_SID" "$TH_A_TARGET"
th_check hk-a-target-null-main 0 - -

# ======== F: B01 → B02（フック）→ B03 → 窓の中 → B32 の流れ（core・entry とつながること）========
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
  th_result hk-f-window-opened "$([ -f "$TH_BASE/control/$TH_SID/window.json" ] || printf ' 窓の印が無い')"
  # LD-87 の (1): 窓を開くときに封印を置く
  th_result hk-f-seal-placed "$([ -f "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 封印が無い')"
  # LD-87 の (5): B03 は窓の許可形に無い。bb.sh で 2 回目を実行しても使い方の誤り（終了コード 2）で、状態を変えない
  th_bash_input "bash \"$fire_entry\" canary check --run $run --nonce $nonce"
  th_check hk-f-b03-in-window 2 '窓の中で使えるのは bb.sh 経由だけ' deny.bash_form
  out=$(cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" canary check --run "$run" --nonce "$nonce" 2>>"$TH_TMP/flow.err")
  rc=$?
  th_result hk-f-b03-twice "$([ "$rc" = 2 ] && [[ $out == *'1 回だけ'* ]] || printf ' 2 回目の canary check が終了コード %s（%s）' "$rc" "${out:0:200}")"
  th_result hk-f-b03-twice-window-kept "$([ -f "$TH_BASE/control/$TH_SID/window.json" ] || printf ' 2 回目の canary check で窓の印が消えた')"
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
  # LD-87 の (2): 窓を閉じた後は封印のモード（Edit は止まり、Read と封印した実行の B31 は通る）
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
  # LD-89 の (1)(5): bb.sh を起動する Bash の道具の側にだけ BASH_ENV があるとき、フックの canary が通っても B03 は窓を開かない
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
  th_result hk-f2-not-confirmed "$([[ $out == *'"hook":"not_confirmed"'* && $out == *'"detail":"env_flags"'* && $out == *'HOOK_NOT_CONFIRMED'* ]] || printf ' canary check が窓を開かない形でない（%s）' "${out:0:300}")"
  th_result hk-f2-display-names "$([[ $out == *'Bash の道具の環境に BASH_ENV がある'* ]] || printf ' 表示に BASH_ENV の名前が無い（%s）' "${out:0:300}")"
  th_result hk-f2-no-window "$([ ! -e "$TH_BASE/control/$TH_SID/window.json" ] && [ ! -e "$TH_BASE/control/$TH_SID/seal.json" ] || printf ' 窓の印か封印ができた')"
  (cd "$TH_TMP/cwd" && HOME="$TH_HOME" USERPROFILE="$TH_HOME" "$BASH" "$TH_BB" session end --run "$run" >/dev/null 2>>"$TH_TMP/flow2.err")
}
if th_has_python; then
  th_flow
  th_flow_tool_env
else
  th_skip hk-f "B01 からの流れ（python が無い）"
fi

printf 'test_hooks.sh: 成功 %d・失敗 %d・未実施 %d・参考 %d\n' "$TH_OK" "$TH_NG" "$TH_SKIP" "$TH_REF"
if [ "$TH_NG" -eq 0 ] && [ "$TH_SKIP" -eq 0 ]; then
  exit 0
fi
exit 1
