#!/usr/bin/env bash
# bug-bounty の唯一の入口（08-impl-contracts の 2.3・2.6・3.2）
#   bash "<ENTRY>" <サブコマンド> ...   形は 3.2 の表（区切りは半角空白 1 つ。利用者の文字列は入れない）
# bash だけで処理するもの: canary fire（B02）・window close（B32）・selftest（B34）と、
# session start（B01）・session end（B31）の前後（run_id・作業フォルダ・venv の構築と破棄）
# python は作業フォルダの venv.json に記録した python だけを -I -B で起動する（INV-40。-B は LD-68: プラグインのフォルダに __pycache__ を書かない）
# bash 3.2 の書き方に限る。JSON を書くのは python の側で、ここが書くのは固定文の短い封筒だけ

umask 077
IFS=$' \t\n'

# ---- 環境の印（LD-89 の (1)。環境を除くより前に、有無だけを数える。値は読まない）----
# bb.sh を起動した Bash の道具の環境に、BASH_ENV（B）・ENV（E）・環境の関数（F）・SHELLOPTS（S）・BASHOPTS（O）・PS4（P）が
# あれば、python に BB_TOOL_ENV_<文字> という名前の変数を渡す。B03 はその名前があれば窓を開かない（フックの環境の検査と同じ扱い）
# 関数はここ（bb.sh が関数を定義するより前）で数える。この時点の関数は、環境から取り込んだものか BASH_ENV が定義したもの
BB_ENV_MARKS=
if [ -n "${BASH_ENV+x}" ]; then
  BB_ENV_MARKS="${BB_ENV_MARKS}B"
fi
if [ -n "${ENV+x}" ]; then
  BB_ENV_MARKS="${BB_ENV_MARKS}E"
fi
if compgen -A function >/dev/null 2>&1; then
  BB_ENV_MARKS="${BB_ENV_MARKS}F"
fi

# ---- 環境の除去（INV-44。LD_ と DYLD_ は python の起動の時点で効くので bash の段で消す）----
bb_scrub_env() {
  local name names mark
  names=$(compgen -e 2>/dev/null) || names=
  for name in $names; do
    case $name in
      [Ss][Hh][Ee][Ll][Ll][Oo][Pp][Tt][Ss]) BB_ENV_MARKS="${BB_ENV_MARKS}S" ;;
      [Bb][Aa][Ss][Hh][Oo][Pp][Tt][Ss]) BB_ENV_MARKS="${BB_ENV_MARKS}O" ;;
      [Pp][Ss]4) BB_ENV_MARKS="${BB_ENV_MARKS}P" ;;
    esac
    case $name in
      [Ss][Ss][Ll]_[Cc][Ee][Rr][Tt]_* | [Bb][Aa][Ss][Hh]_[Ee][Nn][Vv] | [Ee][Nn][Vv] | [Ll][Dd]_* | [Dd][Yy][Ll][Dd]_* | [Gg][Ii][Tt]_* | *_[Pp][Rr][Oo][Xx][Yy] | [Bb][Bb]_[Tt][Oo][Oo][Ll]_[Ee][Nn][Vv]_*)
        unset "$name" 2>/dev/null
        ;;
    esac
  done
  # 印は名前で渡す（受け継いだ同じ名前は上で消した。B・E は消した後なので、ここで渡さないと python には見えない）
  for mark in B E F S O P; do
    case $BB_ENV_MARKS in
      *"$mark"*) export "BB_TOOL_ENV_$mark=1" ;;
    esac
  done
}
bb_scrub_env
# Git Bash が Windows の実行ファイルに渡す引数を書き換えないようにする
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

# ---- 名前の形（0.2。bash 3.2 の [[ =~ ]] と python の re.fullmatch で同じ意味の形）----
BB_R='r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}'
BB_N='[0-9a-f]{32}'
BB_H='[0-9a-f]{64}'
BB_I='[a-z0-9][a-z0-9_-]{0,47}[.](json|txt)'
BB_P='p[0-9]{4}'
BB_E='e[0-9]{1,3}'
BB_S='(asset|approve|env|layers|retest|rerun)'
BB_M='(audit|retest|refresh|selftest)'
BB_RUN_ONLY='(preflight run|tree snapshot|scope show|consent template|mode downgrade|plan make|inventory scan|work next|intel lockfiles|intel query|acceptance check|retest select|retest version|retest static|probe prepare|retest judge|report render|ledger nsm|tree verify|session end|window close|refresh scan|refresh fetch|refresh report)'
BB_FORMS=(
  "^session start --mode $BB_M\$"
  "^canary (fire|check) --run ($BB_R) --nonce ($BB_N)\$"
  "^(args validate|consent check|ledger ingest) --run ($BB_R) --inbox ($BB_I)\$"
  "^$BB_RUN_ONLY --run ($BB_R)\$"
  "^scope token --run ($BB_R) --env ($BB_E)\$"
  "^ask make --run ($BB_R) --step $BB_S\$"
  "^ask record --run ($BB_R) --step $BB_S --inbox ($BB_I)\$"
  "^work retry --run ($BB_R) --packet ($BB_P)\$"
  "^probe run --run ($BB_R) --plan-hash ($BB_H) --nonce ($BB_N)\$"
  "^selftest\$"
)
BB_ARG_RE='^[A-Za-z0-9._-]+$'
BB_WORD_RE='^[a-z]+$'
BB_RUN_RE="^$BB_R\$"
BB_HEX8_RE='^[0-9a-f]{8}$'
BB_SUM_RE='^[0-9a-f]{64}$'
BB_RE_CYGDRIVE='^/cygdrive/([A-Za-z])(/.*)?$'
BB_RE_MSYSDRIVE='^/([A-Za-z])(/.*)?$'
BB_RE_VJ_RUN='"run_id":"([^"\\]*)"'
BB_RE_VJ_PY='"python":"([^"\\]+)"'
BB_RE_VJ_CFG='"pyvenv_cfg":"([^"\\]+)"'
BB_RE_VJ_SHA='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'

# ---- 封筒の固定文（" と \ を含めない）----
BB_MSG_USAGE='bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）'
BB_MSG_HOME='ホーム（HOME）か bb.sh の場所を確かめられません'
BB_MSG_WORK='作業フォルダを作れません'
BB_MSG_SETUP='venv を作れません（python 3.9 以上が要ります。既にある記録の無い .venv は使いません）'
BB_MSG_NO_WORK='作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）'
BB_MSG_VENV='記録した python を確かめられません（無い・pyvenv.cfg のハッシュの不一致）。送信はしていません'
BB_MSG_VENV_END='記録した python を確かめられないので、bash の段で窓を閉じて作業フォルダを消しました'
BB_MSG_CANARY_RAN='フックが canary を止めませんでした。次の canary check でフック未確認として記録し、診断は続けます'
BB_MSG_CLOSED='この実行の窓を閉じました'
BB_MSG_CLOSE_LINK='制御面のフォルダにリンク（シンボリックリンク・junction）があるので、その中を消さずに止めました'
BB_MSG_SELFTEST_START='自己試験の準備に失敗しました'
BB_MSG_SELFTEST_NOOUT='自己試験の結果を読めませんでした'

bb_emit() {
  # $1 終了コード  $2 cmd（検証した語）  $3 run_id（検証済みか空）  $4 表示の 1 行（固定文）
  # $5 data の JSON（固定の形。省略は {}）  $6 next の JSON（固定の形。省略は []）
  local ok=false run=null data=$5 next=$6
  [ "$1" = 0 ] && ok=true
  [ -n "$3" ] && run="\"$3\""
  [ -n "$data" ] || data='{}'
  [ -n "$next" ] || next='[]'
  printf '{"bb":"1","cmd":"%s","run_id":%s,"ok":%s,"exit":%s,"stop":null,"reasons":[],"display":["%s"],"next":%s,"data":%s}\n' \
    "$2" "$run" "$ok" "$1" "$4" "$next" "$data"
}

bb_fail() {
  bb_emit "$1" "$2" "$3" "$4" "$5" "$6"
  exit "$1"
}

bb_cmd_word() {
  if [ "${1:-}" = selftest ]; then
    printf 'selftest'
  elif [[ ${1:-} =~ $BB_WORD_RE ]] && [[ ${2:-} =~ $BB_WORD_RE ]]; then
    printf '%s %s' "$1" "$2"
  else
    printf '?'
  fi
}

bb_upper1() {
  local lower=abcdefghijklmnopqrstuvwxyz upper=ABCDEFGHIJKLMNOPQRSTUVWXYZ pre
  pre=${lower%%"$1"*}
  if [ ${#pre} -lt 26 ]; then
    BB_UPPER=${upper:${#pre}:1}
  else
    BB_UPPER=$1
  fi
}

bb_native() {
  # python（Windows では Windows の実行ファイル）に渡せる綴りを BB_NATIVE に入れる（MSYS・Cygwin だけ変換）
  local p=$1 drive rest
  BB_NATIVE=$p
  case ${OSTYPE:-} in
    msys* | cygwin*) ;;
    *) return 0 ;;
  esac
  if [[ $p =~ $BB_RE_CYGDRIVE ]] || [[ $p =~ $BB_RE_MSYSDRIVE ]]; then
    drive=${BASH_REMATCH[1]}
    rest=${BASH_REMATCH[2]}
    bb_upper1 "$drive"
    BB_NATIVE="$BB_UPPER:${rest:-/}"
  elif [[ $p == /* ]] && command -v cygpath >/dev/null 2>&1; then
    BB_NATIVE=$(cygpath -m -- "$p" 2>/dev/null) || BB_NATIVE=$p
  fi
}

bb_init_paths() {
  local self
  self=${BASH_SOURCE[0]}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="$PWD/$self" ;;
  esac
  case $self in
    */entry/bb.sh) ;;
    *) return 1 ;;
  esac
  BB_SELF=$self
  BB_SCRIPTS=${self%/entry/bb.sh}
  bb_native "$BB_SCRIPTS"
  BB_SCRIPTS_NATIVE=$BB_NATIVE
  case ${HOME:-} in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
    *) return 1 ;;
  esac
  BB_HOME_BASE="${HOME//\\//}/.claude/.local/plugins/bug-bounty"
}

bb_sha256() {
  # $1 のファイルの SHA-256 を BB_SUM に入れる（sha256sum、無ければ shasum -a 256。どちらも無ければ確かめられない）
  local out
  BB_SUM=
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$1" 2>/dev/null) || return 1
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$1" 2>/dev/null) || return 1
  else
    return 1
  fi
  BB_SUM=${out:0:64}
  [[ $BB_SUM =~ $BB_SUM_RE ]]
}

bb_new_run() {
  # run_id（UTC の時刻と乱数 32 bit）と作業フォルダを作り、BB_RUN と BB_WORK に入れる
  local ts rnd i
  mkdir -p -- "$BB_HOME_BASE/work" 2>/dev/null || return 1
  for i in 1 2 3; do
    ts=$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null) || return 1
    rnd=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null) || return 1
    rnd=${rnd//[[:space:]]/}
    [[ $rnd =~ $BB_HEX8_RE ]] || return 1
    BB_RUN="r${ts}-${rnd}"
    [[ $BB_RUN =~ $BB_RUN_RE ]] || return 1
    BB_WORK="$BB_HOME_BASE/work/$BB_RUN"
    if mkdir -- "$BB_WORK" 2>/dev/null; then
      return 0
    fi
  done
  return 1
}

bb_find_venv_python() {
  if [ -f "$1/Scripts/python.exe" ]; then
    BB_PY="$1/Scripts/python.exe"
  elif [ -x "$1/bin/python" ]; then
    BB_PY="$1/bin/python"
  elif [ -x "$1/bin/python3" ]; then
    BB_PY="$1/bin/python3"
  else
    return 1
  fi
  bb_native "$BB_PY"
  BB_PY=$BB_NATIVE
}

bb_load_venv() {
  # venv.json の python・pyvenv_cfg・pyvenv_cfg_sha256 を読み、実体の存在とハッシュを確かめる（だめなら 1）
  local run=$1 vj content cfg sha
  vj="$BB_WORK/venv.json"
  if [ ! -f "$vj" ] || [ -L "$vj" ]; then
    return 1
  fi
  content=
  IFS= read -r -d '' content <"$vj"
  [[ $content =~ $BB_RE_VJ_RUN ]] || return 1
  [ "${BASH_REMATCH[1]}" = "$run" ] || return 1
  [[ $content =~ $BB_RE_VJ_PY ]] || return 1
  BB_PY=${BASH_REMATCH[1]}
  [[ $content =~ $BB_RE_VJ_CFG ]] || return 1
  cfg=${BASH_REMATCH[1]}
  [[ $content =~ $BB_RE_VJ_SHA ]] || return 1
  sha=${BASH_REMATCH[1]}
  if [ ! -f "$BB_PY" ] || [ ! -x "$BB_PY" ]; then
    return 1
  fi
  bb_sha256 "$cfg" || return 1
  [ "$BB_SUM" = "$sha" ]
}

bb_remove_work() {
  local name=${BB_WORK##*/}
  [[ $name =~ $BB_RUN_RE ]] || return 1
  [ "$BB_WORK" = "$BB_HOME_BASE/work/$name" ] || return 1
  if [ -L "$BB_WORK" ]; then
    rm -f -- "$BB_WORK" 2>/dev/null
    return 0
  fi
  [ -d "$BB_WORK" ] || return 0
  if ! rm -rf -- "$BB_WORK" 2>/dev/null; then
    # Windows では終わった直後の python.exe を消せないことがあるので 1 回だけ待って消し直す
    sleep 1
    rm -rf -- "$BB_WORK" 2>/dev/null
  fi
}

bb_teardown() {
  bb_native "$BB_WORK"
  "$BASH" "$BB_SCRIPTS/setup/teardown_venv.sh" "$BB_NATIVE" 1>&2
  bb_remove_work
}

bb_close_run() {
  # B32: その run の窓の印（と nonce・witness・canary の記録）と pending を消す。python に頼らない。封印（seal.json）は消さない（LD-87）
  # LD-89 の (4): 消す前に、制御面・セッション・nonce・witness・pending のフォルダがリンク（シンボリックリンク・junction）で
  # ないことを確かめる。リンクがあれば、そのフォルダの中を消さずに BB_CLOSE_LINK を立てる（python 側の clear_dir_files と同じ扱い）
  local run=$1 m d content c=0
  BB_CLOSE_LINK=
  if [ -L "$BB_HOME_BASE" ] || [ -L "$BB_HOME_BASE/control" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$BB_HOME_BASE"/control/*/window.json; do
      [ -f "$m" ] || continue
      content=
      IFS= read -r -d '' content <"$m"
      case $content in
        *"\"run_id\":\"$run\""*) ;;
        *) continue ;;
      esac
      d=${m%/window.json}
      if [ -L "$d" ] || [ -L "$m" ] || [ -L "$d/nonce" ] || [ -L "$d/witness" ]; then
        BB_CLOSE_LINK=1
        continue
      fi
      if rm -f -- "$m" 2>/dev/null; then
        c=$((c + 1))
      fi
      rm -f -- "$d/canary.json" "$d"/nonce/*.json "$d"/witness/*.json 2>/dev/null
    done
  fi
  if [ -L "$BB_HOME_BASE" ] || [ -L "$BB_HOME_BASE/pending" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$BB_HOME_BASE"/pending/*.json; do
      [ -f "$m" ] || continue
      [ ! -L "$m" ] || continue
      content=
      IFS= read -r -d '' content <"$m"
      case $content in
        *"\"run_id\":\"$run\""*) rm -f -- "$m" 2>/dev/null ;;
      esac
    done
  fi
  BB_CLOSED=$c
}

bb_setup_new_venv() {
  # $1 cmd。作業フォルダに venv を作り、BB_PY に入れる（だめなら作業フォルダを消して終了コード 13）
  bb_native "$BB_WORK"
  if ! "$BASH" "$BB_SCRIPTS/setup/setup_venv.sh" "$BB_NATIVE" 1>&2; then
    bb_remove_work
    bb_fail 13 "$1" "$BB_RUN" "$BB_MSG_SETUP"
  fi
  if ! bb_find_venv_python "$BB_WORK/.venv"; then
    bb_remove_work
    bb_fail 13 "$1" "$BB_RUN" "$BB_MSG_SETUP"
  fi
}

# ---- サブコマンド ----

bb_session_start() {
  local mode=$1 rc
  bb_new_run || bb_fail 13 "session start" "" "$BB_MSG_WORK"
  bb_setup_new_venv "session start"
  "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session start --mode "$mode" --run "$BB_RUN"
  rc=$?
  if [ "$rc" -ne 0 ]; then
    bb_teardown
  fi
  exit "$rc"
}

bb_canary_fire() {
  # B02: フックが止めなかった（実行された）ときだけここに来る。痕跡 work/<R>/canary.ran を作る
  # ok=false（終了コード 13）だが診断は続けるので、next に B03（canary check）の命令を入れる
  local run=$1 nonce=$2 trace next=
  BB_WORK="$BB_HOME_BASE/work/$run"
  [ -d "$BB_WORK" ] || bb_fail 13 "canary fire" "$run" "$BB_MSG_NO_WORK"
  trace="$BB_WORK/canary.ran"
  if [ ! -e "$trace" ] && [ ! -L "$trace" ]; then
    (set -o noclobber && : >"$trace") 2>/dev/null
  fi
  case $BB_SELF in
    *[\"\$\`\\]* | *[[:cntrl:]]*) ;;
    *) next="[{\"tool\":\"Bash\",\"command\":\"bash \\\"$BB_SELF\\\" canary check --run $run --nonce $nonce\",\"timeout_ms\":null}]" ;;
  esac
  bb_fail 13 "canary fire" "$run" "$BB_MSG_CANARY_RAN" '{"canary":"executed"}' "$next"
}

bb_window_close() {
  # B32: 窓を閉じる（封印は残る。LD-87 の (5)）。制御面のフォルダにリンクがあれば、その中を消さずに止める（LD-89 の (4)）
  local run=$1
  bb_close_run "$run"
  if [ -n "$BB_CLOSE_LINK" ]; then
    bb_fail 13 "window close" "$run" "$BB_MSG_CLOSE_LINK" "{\"closed\":$BB_CLOSED}"
  fi
  bb_emit 0 "window close" "$run" "$BB_MSG_CLOSED" "{\"closed\":$BB_CLOSED}"
  exit 0
}

bb_session_end() {
  local run=$1 rc
  shift
  BB_WORK="$BB_HOME_BASE/work/$run"
  if [ ! -d "$BB_WORK" ]; then
    bb_close_run "$run"
    bb_fail 13 "session end" "$run" "$BB_MSG_NO_WORK"
  fi
  if ! bb_load_venv "$run"; then
    bb_close_run "$run"
    bb_teardown
    bb_fail 13 "session end" "$run" "$BB_MSG_VENV_END"
  fi
  "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" "$@"
  rc=$?
  if [ "$rc" -eq 0 ]; then
    bb_teardown
  else
    bb_close_run "$run"
  fi
  exit "$rc"
}

bb_python_cmd() {
  # B03〜B30・B33: 記録した python を確かめてから渡す（だめなら終了コード 13。送信はしない）
  local run=$1 cmd
  shift
  cmd=$(bb_cmd_word "$@")
  BB_WORK="$BB_HOME_BASE/work/$run"
  [ -d "$BB_WORK" ] || bb_fail 13 "$cmd" "$run" "$BB_MSG_NO_WORK"
  bb_load_venv "$run" || bb_fail 13 "$cmd" "$run" "$BB_MSG_VENV"
  exec "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" "$@"
}

bb_selftest() {
  # B34: 自己試験の実行を作り、tests/run_all.py と hooks/tests/test_hooks.sh を回して片付ける
  local rc hooks=missing out line
  bb_new_run || bb_fail 13 selftest "" "$BB_MSG_WORK"
  bb_setup_new_venv selftest
  if ! "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session start --mode selftest --run "$BB_RUN" >/dev/null 2>&1; then
    bb_teardown
    bb_fail 13 selftest "$BB_RUN" "$BB_MSG_SELFTEST_START"
  fi
  if [ -f "$BB_SCRIPTS/hooks/tests/test_hooks.sh" ]; then
    "$BASH" "$BB_SCRIPTS/hooks/tests/test_hooks.sh" "$BB_PY" >"$BB_WORK/tmp/test_hooks.out" 2>&1
    hooks=$?
  fi
  out=$("$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/tests/run_all.py" --selftest --run "$BB_RUN" --hooks "$hooks" 2>"$BB_WORK/tmp/run_all.err")
  rc=$?
  "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" session end --run "$BB_RUN" >/dev/null 2>&1
  bb_teardown
  line=${out##*$'\n'}
  [ -n "$line" ] || bb_fail 1 selftest "$BB_RUN" "$BB_MSG_SELFTEST_NOOUT"
  printf '%s\n' "$line"
  exit "$rc"
}

bb_main() {
  local arg prev run= nonce= form ok=
  [ $# -ge 1 ] || bb_fail 2 "?" "" "$BB_MSG_USAGE"
  for arg in "$@"; do
    [[ $arg =~ $BB_ARG_RE ]] || bb_fail 2 "$(bb_cmd_word "$@")" "" "$BB_MSG_USAGE"
  done
  for form in "${BB_FORMS[@]}"; do
    if [[ "$*" =~ $form ]]; then
      ok=1
      break
    fi
  done
  [ -n "$ok" ] || bb_fail 2 "$(bb_cmd_word "$@")" "" "$BB_MSG_USAGE"
  prev=
  for arg in "$@"; do
    [ "$prev" = "--run" ] && run=$arg
    [ "$prev" = "--nonce" ] && nonce=$arg
    prev=$arg
  done
  bb_init_paths || bb_fail 13 "$(bb_cmd_word "$@")" "$run" "$BB_MSG_HOME"
  if [ "$1" = selftest ]; then
    bb_selftest
  fi
  case "$1 $2" in
    "session start") bb_session_start "$4" ;;
    "canary fire") bb_canary_fire "$run" "$nonce" ;;
    "window close") bb_window_close "$run" ;;
    "session end") bb_session_end "$run" "$@" ;;
    *) bb_python_cmd "$run" "$@" ;;
  esac
}

bb_main "$@"
