#!/usr/bin/env bash
# 本プラグインの唯一の入口
#   bash "<ENTRY>" <サブコマンド> ...   形はサブコマンドの表（entry/dispatch.py の REST_FORMS。区切りは半角空白 1 つ。利用者の文字列は入れない）
# bash だけで処理するもの: canary fire（B02）・window close（B32）・selftest（B34）と、
# session start（B01）・session end（B31）の前後（run_id・作業フォルダ・venv の構築と破棄）
# python は作業フォルダの venv.json に記録した python だけを -I -B で起動する（-B はプラグインのフォルダに __pycache__ を書かないため）
# bash 3.2 の書き方に限る。JSON を書くのは python の側で、ここが書くのは固定文の短い封筒だけ
# Codex:
# - Codex のセッション（bb.sh の環境に CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方があり、どちらも空でない）は、bb_main の最初で
#   サブコマンドによらず（B01 のほか、B02 から先の命令と selftest も）、引数の形・クラウドの印・入口の値の確かめより前に、作業フォルダも
#   ホームの下のものも作る前に SURFACE_UNSUPPORTED で止める（細目 host_codex。このプラグインは Claude Code だけに出しており、Codex では使えない。
#   どちらか 1 つだけ・空の値は Codex と見なさず、後の確かめに進む。見分けは環境変数だけなので境界ではない〔止める向きの予備の守り〕）
# Desktop 対応:
# - 作業フォルダの基点はホーム側の基点だけ
# - B01 は、クラウドのセッション（CLAUDE_CODE_REMOTE が true）を作業フォルダを作る前に SURFACE_UNSUPPORTED で止め、
#   sha256sum か shasum が無ければ終了コード 13 で止める（CLI にも効く）
# - B01（audit・retest）と自己試験は、フックが使う Node.js（BB_NODE_MIN 以上）を PATH から起動できなければ、作業フォルダを作る前に
#   終了コード 13 で止める（bb_node_ok）
# - B01（audit・retest）は、ホームが、フックの使うホーム（OS のアカウント）と同じ場所でなければ、作業フォルダを作る前に終了コード 13 で
#   止める（違うと、フックが記録を見つけず、守りも封印も無いまま診断が進む。自己試験は一時の記録だけを使うので確かめない）
# - B01（audit・retest）は、対象の読み取りに使う Git（BB_GIT_MIN 以上）を PATH から起動できなければ、作業フォルダを作る前に
#   終了コード 13 で止める（bb_git_ok）
# - B01 は、bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が面の表の cli と desktop-code の entrypoints（BB_ENTRYPOINTS）の
#   どれとも同じでない（無い・空を含む）とき、作業フォルダを作る前に SURFACE_UNSUPPORTED で止める（細目 entrypoint。クラウドは
#   remote）。B03 はフックの環境の入口の値でもう一度決める（Cowork とチャットはここで止まる）
# - ENTRY は BASH_SOURCE の綴りの . と .. を字句で畳んだもの（リンクは解かない。CLI で CLAUDE_PLUGIN_ROOT の綴りと同じになる）
# - Windows（MSYS・Cygwin）のホームは USERPROFILE だけ（HOME の値は使わない。seal.sh の release と同じ規則）
# - 最初の外部の命令より前に、PATH から空・相対の項目と、作業ディレクトリ（PWD）・CLAUDE_PROJECT_DIR の下の
#   項目を除く（sp_safe_path。作業ディレクトリ〔対象のリポジトリのこともある〕とその下の bin・node_modules/.bin・有効にした venv などに
#   置かれた date・od・mkdir・rm・sha256sum・python3 などを動かさない。根〔/・ドライブの根〕と、ホームそのものかホームの上の場所は除く場所に
#   しない。項目が残らなければ /dev/null にして作業ディレクトリを探させない。setup_venv.sh・teardown_venv.sh と同じ規則）

# 本プラグインの名前（このファイルではここだけに書く。基点の綴りに使う。core/names.py の PLUGIN_NAME と同じ値で、checks/naming.py が
# 確かめる）
BB_PLUGIN_NAME='anaguma'

umask 077
IFS=$' \t\n'

# ---- 環境の印（環境を除くより前に、有無だけを数える。値は読まない）----
# bb.sh を起動した Bash の道具の環境に、BASH_ENV（B）・ENV（E）・環境の関数（F）・SHELLOPTS（S）・BASHOPTS（O）・PS4（P）が
# あれば、python に BB_TOOL_ENV_<文字> という名前の変数を渡す。B03 はその名前があれば診断区間を始めない（フックの環境の検査と同じ扱い）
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

# ---- 環境の除去（LD_ と DYLD_ は python の起動の時点で効くので bash の段で消す）----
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
# 起動した時の PATH（PATH の整えの前の値。B01 の Python の仮想環境と PATH の確かめ〔bb_python_env_ok〕が読むだけで、命令の探索には使わない）
BB_PATH0=$PATH

# ---- PATH の整え（bb.sh・setup_venv.sh・teardown_venv.sh の同じ写し。試験で一致を確かめる）----
# 最初の外部の命令より前に、PATH から空・相対の項目と、作業ディレクトリ（PWD）・CLAUDE_PROJECT_DIR の下の項目を除く（作業ディレクトリ
# 〔対象のリポジトリのこともある〕とその下の bin・node_modules/.bin・有効にした venv などに置かれた date・od・mkdir・rm・sha256sum・
# python3 などを動かさない）。根（/・ドライブの根と、MSYS・Cygwin のドライブの綴り /c・/cygdrive/c）と、ホームそのものかホームの上の
# 場所は除く場所にしない（作業ディレクトリが根やホームのときに PATH の項目を全部除かない。利用者が入れた道具〔Windows の利用者ごとの
# Python など〕の項目を残す）。項目が残らなければ /dev/null にして作業ディレクトリを探させない（空の PATH は作業ディレクトリを探す）。
# 組み込みだけを使う（すべての OS で、場所を子のシェルで cd した後の PWD〔論理と物理。物理の綴りはシンボリックリンク・macOS の /tmp と
# /private/tmp・綴りの中の .. を解いたもの。MSYS・Cygwin では mount の表で変えた /tmp/... などの綴りにもなる。Git Bash では pwd -W の
# C:/... の綴りと、そこから入り直した綴りも〕も足して比べる。cwd は変えない。// で始まるネットワークの綴りには cd しない）。Cygwin
# そのものは動作要件の外で、確かめていない（ホームの C:/... の綴りを /cygdrive/c/... と比べられず、作業ディレクトリがホームのときに、
# その下の項目まで除く）
SP_PATH_NONE=/dev/null
SP_SKIPS=()

sp_under() {
  # $1 が $2 そのものか、区切りの境目で $2 の下か（綴りだけ。\ を / に・MSYS の /c/ をドライブ文字の綴りに・続く / を 1 つにそろえ、
  # Windows と macOS は大文字小文字によらない）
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

sp_home() {
  # ホームの綴り（bb.sh の bb_init_paths と同じ規則。MSYS・Cygwin は USERPROFILE だけ、ほかは HOME。絶対パスでなければ空）
  local home
  case ${OSTYPE:-} in
    msys* | cygwin*) home=${USERPROFILE:-} ;;
    *) home=${HOME:-} ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) printf '%s' "${home//\\//}" ;;
  esac
}

sp_skip_add() {
  # $1 を SP_SKIPS に足す（区切りは / にする）。$2 はホーム。空・相対の綴り・根・ホームそのものかホームの上の場所・同じ綴りの重複は足さない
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
  if [ -n "${2:-}" ] && sp_under "$2" "$v"; then
    return 0
  fi
  for s in "${SP_SKIPS[@]}"; do
    [ "$s" = "$v" ] && return 0
  done
  SP_SKIPS[${#SP_SKIPS[@]}]=$v
}

sp_safe_path() {
  # 引数の場所（作業ディレクトリ・CLAUDE_PROJECT_DIR）の下の項目と、空・相対の項目を除いた値を PATH にする
  local item out= skip home keep IFS=:
  home=$(sp_home)
  SP_SKIPS=()
  for skip in "$@"; do
    sp_skip_add "$skip" "$home"
  done
  for skip in "$@"; do
    # cd するのは絶対の綴りだけ（// で始まるネットワークの綴りには cd しない。接続を起こさない）。すべての OS で論理と物理（cd -P）の
    # 綴りを足す
    case ${skip//\\//} in
      //*) continue ;;
      /* | [A-Za-z]:/*) ;;
      *) continue ;;
    esac
    item=$(CDPATH= cd -- "$skip" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
    item=$(CDPATH= cd -P -- "$skip" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
    # Git Bash は、Windows の綴り（組み込みの pwd -W。C:/...）と、そこから入り直した綴りも足す。場所と PATH の項目の片方が /c/... で、
    # もう片方が mount の表の綴り（/tmp/... など）でも、同じ場所と分かる（/c/... のまま cd しても /tmp/... にはならない）。ホームそのものか
    # ホームの上の場所では入り直さない。新しい Git for Windows では OSTYPE が cygwin になる。pwd に -W が無ければ、何も足さない
    case ${OSTYPE:-} in
      msys* | cygwin*)
        item=$(CDPATH= cd -P -- "$skip" 2>/dev/null && pwd -W 2>/dev/null) && sp_skip_add "$item" "$home"
        case $item in
          [A-Za-z]:/*)
            if ! sp_under "$home" "$item"; then
              item=$(CDPATH= cd -- "$item" 2>/dev/null && printf '%s' "$PWD") && sp_skip_add "$item" "$home"
            fi
            ;;
        esac
        ;;
    esac
  done
  set -f
  for item in $PATH; do
    case $item in
      /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
      *) continue ;;
    esac
    keep=1
    for skip in "${SP_SKIPS[@]}"; do
      if sp_under "$item" "$skip"; then
        keep=
        break
      fi
    done
    [ -n "$keep" ] && out=${out:+$out:}$item
  done
  set +f
  [ -n "$out" ] || out=$SP_PATH_NONE
  PATH=$out
  export PATH
  hash -r
}
# ---- PATH の整え（ここまで）----
sp_safe_path "$PWD" "${CLAUDE_PROJECT_DIR:-}"

# ---- 名前の形（bash 3.2 の [[ =~ ]] と python の re.fullmatch で同じ意味の形）----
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
# state.json の最上位の target_realpath の値（bb_target_path）。正規化 JSON の最後の鍵なので、最後の出現の後ろは値と最上位の閉じ括弧と
# 改行だけ。文字列は中身を逃がしの綴りのまま取る（閉じる引用符まで）
BB_RE_TARGET_STR='^"(([^"\\]|\\.)*)"[}][[:space:]]*$'
BB_RE_TARGET_NULL='^null[}][[:space:]]*$'
# B01 で通す bb.sh の環境の CLAUDE_CODE_ENTRYPOINT（面の表の cli と desktop-code の entrypoints をこの並びで。
# core/surface.Profiles.host_entrypoints と同じ。試験で突き合わせる）
BB_ENTRYPOINTS='cli sdk-cli claude-desktop'
# フックが使う Node.js の最低の版（scripts/_shared/launch/entry.mjs の minimumNode と同じ。試験で突き合わせる）と、版の表示の形
BB_NODE_MIN=24
BB_RE_NODE='^v([0-9]{1,4})[.][0-9]'
# 対象の読み取りに使う Git の最低の版と、版の表示の形（tree/git_ro.py の MIN_GIT_VERSION・version_ok と同じ。試験で突き合わせる）
BB_GIT_MIN=2.38
BB_RE_GIT='^git version ([0-9]{1,4})[.]([0-9]{1,4})([[:space:].(]|$)'
# 開始の前の確かめ（bb_node_ok）が使うファイル（scripts からの相対）
BB_START_PARTS='_shared/launch/launch.sh _shared/launch/entry.mjs entry/node_version.mjs'
# 基点のホームからの相対
BB_BASE_REL=".claude/.local/plugins/$BB_PLUGIN_NAME"
# 基点の下の、無いかリンクでないフォルダであることを求める場所（core/paths.BASE_SUBDIRS と同じ）
BB_BASE_SUBDIRS='work pending control registry'

# ---- 封筒の固定文（" と \ を含めない）----
BB_MSG_USAGE='bb.sh の使い方の誤りです（未知のサブコマンドか、引数の形の誤り）'
BB_MSG_HOME='ホーム（HOME。Windows は USERPROFILE）か bb.sh の場所を確かめられません'
BB_MSG_WORK='作業フォルダを作れません'
BB_MSG_SETUP='venv を作れません（python 3.9 以上〔bash から python3・python の名前で起動できるもの。Windows では py -3 も探します〕と venv の部品〔Debian 系では python3-venv〕が要ります。既にある記録の無い .venv は使いません）'
BB_MSG_NO_WORK='作業フォルダが見つかりません（ホーム側の基点の食い違いか、終わった実行）'
BB_MSG_VENV='記録した python を確かめられません（無い・pyvenv.cfg のハッシュの不一致）。送信はしていません'
BB_MSG_VENV_END='記録した python を確かめられないので、bash の段で診断区間を終えて作業フォルダを消しました'
BB_MSG_CANARY_RAN='フックが canary を止めませんでした。次の canary check でフック未確認として記録し、診断は続けます'
BB_MSG_CLOSED='この実行の診断区間を終えました'
BB_MSG_CLOSE_LINK='制御面のフォルダにリンク（シンボリックリンク・junction）があるので、その中を消さずに止めました'
BB_MSG_SELFTEST_START='自己試験の準備に失敗しました'
BB_MSG_SELFTEST_NOOUT='自己試験の結果を読めませんでした（試験の出力 tmp/test_hooks.out・tmp/run_all.err を、この実行の作業フォルダ〔ホーム側の基点の work/<run_id>〕に残しました。自動では消しません）'
BB_MSG_SHA='sha256sum か shasum が要ります（記録した python の確かめに使います）'
BB_MSG_PARTS='プラグインのファイルが足りません（scripts/_shared/launch か scripts/entry の中のもの）。プラグインを入れ直してください'
BB_MSG_NODE='Node.js 24 以上が要ります（フックが使います。PATH に使える node が無いか、版が古いか、版を読めないか、フックを起こす /bin/bash が 4 より古いかのどれかです。作業ディレクトリと、それを含むリポジトリの中の node は使いません）。Node.js を入れ、PATH から node を起動できる端末から、Claude Code（自己試験は selftest の命令）を起動し直してください'
# B01（audit・retest）で、bb.sh のホームが、フックの使うホーム（OS のアカウント）と同じ場所だと確かめられないとき（bb_node_ok の BB_HOME_SEEN）
BB_MSG_HOME_ACCOUNT='ホーム（HOME。Windows は USERPROFILE）が、OS のアカウントのホームと同じ場所だと確かめられないため、始めません。フックはアカウントのホームで診断の記録を探すので、違う場所のままでは、診断の間の守りと封印が働きません。HOME を替えていれば元に戻し、アカウントのホームで Claude Code を起動し直してください'
BB_MSG_GIT='Git 2.38 以上が要ります（対象の読み取りに使います。PATH に使える git が無いか、版が古いか、版を読めません）。Git を入れるか新しくし、PATH から git を起動できる端末から、Claude Code を起動し直してください'
# B03〜B31 の state.json の対象の実体パスの綴りを読めないとき（bb_target_path。state.json がリンクか無い・最上位の欄が無いときも。
# B32 は state.json を読まないので使わない）
BB_MSG_TARGET_PATH='実行の状態（state.json）の対象の実体パスの綴りを読めないため止めました。送信はしていません'
# B01・B34 の Python の仮想環境と PATH の確かめ（bb_python_env_ok）で止めたとき
BB_MSG_PYENV='Python の仮想環境が有効か、PATH に相対の項目か仮想環境の中の項目（親のフォルダに pyvenv.cfg がある場所）があるため、始めません（対象の中の python や bash などを動かさないため）。仮想環境を無効にして（deactivate など）PATH を直した端末から、Claude Code（自己試験は selftest の命令）を起動し直してください'
# 基点の下のフォルダのリンク（entry/dispatch.py の BASE_LINK_MESSAGE と同じ文）
BB_MSG_BASE_LINK='基点の下の work・pending・control・registry のどれかがリンク（シンボリックリンク・junction）かフォルダでないので止めました'
# SURFACE_UNSUPPORTED の 3 要素（references/severity/reason-codes.json の逐語。試験で突き合わせる）
BB_SU_WHAT='この面は診断の対象の外（Cowork・チャット・クラウドのセッション〔CLAUDE_CODE_REMOTE が true〕と、入口の値〔CLAUDE_CODE_ENTRYPOINT〕が無いか一覧に無いセッションでは始めない）'
BB_SU_IMPACT='診断を始めていない（作業フォルダを作っていない）'
BB_SU_NEXT='Claude Code の CLI か、Claude Desktop の Code の面（Local のセッション）で実行する'
# SURFACE_UNSUPPORTED の細目 host_codex の何が起きたか（references/severity/reason-codes.json の細目の what の逐語。影響と次の手段は上の 2 つのまま。
# 試験で突き合わせる）
BB_SU_CODEX_WHAT='Codex では、診断・再確認・参照資料の点検を始められない（このプラグインを使えるのは Claude Code だけ）'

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

bb_unsupported() {
  # 対応の外の面を、作業フォルダを作る前に止める（実行単位の停止。終了コード 10）。
  # $1 は細目（remote・entrypoint・host_codex。reason-codes.json の SURFACE_UNSUPPORTED の details）。何が起きたかは、細目が what を
  # 持てばその文（host_codex は BB_SU_CODEX_WHAT）、持たなければ BB_SU_WHAT。影響と次の手段はどの細目も同じ。[$2] は封筒の cmd
  # （bb_cmd_word の語。省略は session start。host_codex はサブコマンドによらず止めるので、その命令の語を渡す）
  local what=$BB_SU_WHAT cmd="${2:-session start}"
  if [ "$1" = host_codex ]; then
    what=$BB_SU_CODEX_WHAT
  fi
  printf '{"bb":"1","cmd":"%s","run_id":null,"ok":false,"exit":10,"stop":{"code":"SURFACE_UNSUPPORTED","detail":"%s","what":"%s","impact":"%s","next":"%s","others":[]},"reasons":["SURFACE_UNSUPPORTED"],"display":["何が起きたか: %s","影響: %s","次の手段: %s"],"next":[],"data":{}}\n' \
    "$cmd" "$1" "$what" "$BB_SU_IMPACT" "$BB_SU_NEXT" "$what" "$BB_SU_IMPACT" "$BB_SU_NEXT"
  exit 10
}

bb_is_codex() {
  # Codex のモデルのシェルの環境か（CODEX_THREAD_ID と CODEX_TOOL_CALL_ID の両方があり、どちらも空でない）。止める向きにしか使わないので
  # 値の形は見ない（どちらか 1 つだけ・空の値は偽）。Claude Code の中から起こした Codex（CLAUDE_CODE_ENTRYPOINT も残る）と、Codex の
  # 中から起こした Claude Code（そのシェルに 2 つが残る）も真になり、止める側に倒れる
  [ -n "${CODEX_THREAD_ID-}" ] && [ -n "${CODEX_TOOL_CALL_ID-}" ]
}

bb_entry_supported() {
  # bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が BB_ENTRYPOINTS のどれかと完全に同じか（無い・空・ほかの値は偽。通す
  # 向きの判定なので、前後の空白も大文字小文字もそろえない）
  local value=${CLAUDE_CODE_ENTRYPOINT-} item
  [ -n "$value" ] || return 1
  for item in $BB_ENTRYPOINTS; do
    [ "$value" = "$item" ] && return 0
  done
  return 1
}

bb_is_remote() {
  # CLAUDE_CODE_REMOTE（面の表の unsupported.remote_env）の値の前後の空白を除き、大文字小文字に
  # よらずに true（remote_value）と比べる（止める向きにしか使わないので広めに当てる）
  local value=${CLAUDE_CODE_REMOTE-}
  value=${value#"${value%%[![:space:]]*}"}
  value=${value%"${value##*[![:space:]]}"}
  case $value in
    [Tt][Rr][Uu][Ee]) return 0 ;;
  esac
  return 1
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

bb_fold() {
  # $1（/ 区切りの絶対パス）の . と .. を字句で畳み、途中の続く / を 1 つにして BB_FOLDED に入れる（リンクは解かない）。
  # 先頭の綴り（/・//・ドライブ文字と :/）は残す
  local rest prefix out= part
  case $1 in
    //*) prefix=//; rest=${1#//} ;;
    /*) prefix=/; rest=${1#/} ;;
    [A-Za-z]:/*) prefix=${1:0:3}; rest=${1:3} ;;
    *) return 1 ;;
  esac
  while [ -n "$rest" ]; do
    part=${rest%%/*}
    if [ "$part" = "$rest" ]; then
      rest=
    else
      rest=${rest#*/}
    fi
    case $part in
      '' | .) ;;
      ..)
        case $out in
          */*) out=${out%/*} ;;
          *) out= ;;
        esac
        ;;
      *)
        if [ -n "$out" ]; then
          out="$out/$part"
        else
          out=$part
        fi
        ;;
    esac
  done
  BB_FOLDED="$prefix$out"
}

bb_init_paths() {
  local self home
  self=${BASH_SOURCE[0]}
  self=${self//\\//}
  case $self in
    /* | [A-Za-z]:/*) ;;
    *) self="$PWD/$self" ;;
  esac
  bb_fold "$self" || return 1
  # 畳んだ綴りは、起動された bb.sh と同じファイルを指すときだけ使う（リンクと .. の組み合わせで別のファイルを指す綴りを出さない）
  if [ "$BB_FOLDED" != "$self" ] && ! [ "$BB_FOLDED" -ef "$self" ]; then
    return 1
  fi
  case $BB_FOLDED in
    */entry/bb.sh) ;;
    *) return 1 ;;
  esac
  BB_SELF=$BB_FOLDED
  BB_SCRIPTS=${BB_SELF%/entry/bb.sh}
  bb_native "$BB_SCRIPTS"
  BB_SCRIPTS_NATIVE=$BB_NATIVE
  # ホームの決め方: MSYS・Cygwin のホームは USERPROFILE だけ（HOME の値は使わない。python の Path.home() と
  # 同じ場所）。Git Bash は Windows の親から渡された空の HOME を <作業ディレクトリ>/= の綴りに変え、そのフォルダが在れば HOME の値は
  # 作業ディレクトリの下を指すので使わない。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられない（BB_MSG_HOME・
  # 終了コード 13）。POSIX は今のまま（HOME。空なら確かめられない）
  case ${OSTYPE:-} in
    msys* | cygwin*)
      home=${USERPROFILE:-}
      [ -n "$home" ] && [ -d "$home" ] || return 1
      ;;
    *)
      home=${HOME:-}
      ;;
  esac
  case $home in
    /* | [A-Za-z]:/* | [A-Za-z]:\\*) ;;
    *) return 1 ;;
  esac
  BB_HOME=${home//\\//}
  BB_HOME_BASE="$BB_HOME/$BB_BASE_REL"
  BB_BASE=$BB_HOME_BASE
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

bb_has_sha_tool() {
  command -v sha256sum >/dev/null 2>&1 || command -v shasum >/dev/null 2>&1
}

bb_node_ok() {
  # フックが使う Node.js（BB_NODE_MIN 以上）を、フックと同じ決め方で起動できるか。B01 が canary の待ち（pending）を置いた後に node を
  # 起こせないと、守りのフックは判定できずに、ほかのセッションも含むすべての道具の呼び出しを止め、記録を片づけるフックも動かない。その印を
  # 置く前に止める。フックと同じランチャーに、起動した時の PATH を渡して起こす（PATH の絞り方と、node の動作を変える変数の外し方が同じに
  # なる。種類を lifecycle にして目印を渡さないので、起こせなければ何も表示せずに終わる）。同じ起動で、bb.sh のホームがフックのホームと
  # 同じ場所かも確かめ、BB_HOME_SEEN に入れる（same・other・unknown。止めるかは呼び手が決める）
  local out
  BB_HOME_SEEN=
  out=$(PATH=$BB_PATH0 /bin/bash -p "$BB_SCRIPTS/_shared/launch/launch.sh" lifecycle "$BB_SCRIPTS_NATIVE/entry/node_version.mjs" node-version 2>/dev/null) || return 1
  [[ $out =~ $BB_RE_NODE ]] && [ "${BASH_REMATCH[1]}" -ge "$BB_NODE_MIN" ] || return 1
  BB_HOME_SEEN=${out##*$'\n'}
}

bb_require_node() {
  # $1 cmd。bb_node_ok がだめなら終了コード 13 で止める。使うファイルが欠けた写しは、Node.js を入れても直らないので、文を分ける
  local part
  for part in $BB_START_PARTS; do
    [ -f "$BB_SCRIPTS/$part" ] || bb_fail 13 "$1" "" "$BB_MSG_PARTS"
  done
  bb_node_ok || bb_fail 13 "$1" "" "$BB_MSG_NODE"
}

bb_git_ok() {
  # 対象の読み取りに使う Git（BB_GIT_MIN 以上）を PATH から起動できるか。だめなまま進むと、診断区間を始めて封印を掛けた後に、対象の記録
  # （B06）が取れずに止まり、同じセッションではやり直せない。作業ディレクトリは対象のリポジトリのこともあるので、/ で起こす（GIT_ で始まる
  # 環境変数は、最初に bb_scrub_env が消している）
  local name=git out major=${BB_GIT_MIN%.*} minor=${BB_GIT_MIN#*.}
  case ${OSTYPE:-} in
    msys* | cygwin*) name=git.exe ;;
  esac
  out=$(cd / && command "$name" --version 2>/dev/null) || return 1
  [[ $out =~ $BB_RE_GIT ]] || return 1
  [ "${BASH_REMATCH[1]}" -gt "$major" ] || { [ "${BASH_REMATCH[1]}" -eq "$major" ] && [ "${BASH_REMATCH[2]}" -ge "$minor" ]; }
}

bb_python_env_ok() {
  # B01・B34 で venv を作る前に、組み込みの命令だけで確かめる（外部の命令を起動しない）。有効な Python の仮想環境（VIRTUAL_ENV・CONDA_PREFIX）か、
  # 起動した時の PATH（BB_PATH0）に空・相対の項目か、綴りに . か .. の段がある絶対の項目（/./・/../ を含む・末尾が /. か /..。末尾の /. は下の
  # 親を 1 つずらし、字句の .. は仮想環境の中を外に見せるので、ファイルシステムで解かずに相対の項目と同じに数える。止めすぎの側。フックの
  # canary の段〔hooks/places.mjs の pathMarked〕と同じ規則）か、親のフォルダに pyvenv.cfg がある項目（venv の bin・Scripts）があれば 1 を返し、種類を
  # BB_PYENV_KIND に入れる。PATH の整え（sp_safe_path）が除くのは作業ディレクトリ・CLAUDE_PROJECT_DIR の下だけで、作業ディレクトリの外にある
  # 対象の .venv/bin は残り、setup_venv.sh がそこの python3 を探し得るので、始める前に止める（その PATH の先頭の bash が bb.sh を起動した後では
  # 防げない。その前提は FT-S5 に書く）。作業ディレクトリと CLAUDE_PROJECT_DIR の下の項目は、ここでは止めない（bb.sh の外部の命令は
  # sp_safe_path が除いた PATH で引く。フックの入力の cwd はここでは分からないので、フックの canary の段が同じ場所と入力の cwd の下を確かめ、
  # 診断区間を始めない）。// で始まるネットワークの綴りの項目は、接続を起こさないよう中を見ない（綴りの規則だけを当てる）
  local item v parent IFS=:
  BB_PYENV_KIND=
  if [ -n "${VIRTUAL_ENV:-}" ]; then
    BB_PYENV_KIND=virtual_env
  elif [ -n "${CONDA_PREFIX:-}" ]; then
    BB_PYENV_KIND=conda_prefix
  else
    case $BB_PATH0 in
      '' | :* | *: | *::*) BB_PYENV_KIND=path_relative ;;
    esac
  fi
  [ -z "$BB_PYENV_KIND" ] || return 1
  set -f
  for item in $BB_PATH0; do
    v=${item//\\//}
    case $v in
      /* | [A-Za-z]:/*) ;;
      *)
        BB_PYENV_KIND=path_relative
        break
        ;;
    esac
    case $v in
      */./* | */../* | */. | */..)
        BB_PYENV_KIND=path_relative
        break
        ;;
    esac
    case $v in
      //*) continue ;;
    esac
    parent=$v
    while [ "${#parent}" -gt 1 ] && [ "${parent%/}" != "$parent" ]; do
      parent=${parent%/}
    done
    parent=${parent%/*}
    if [ -n "$parent" ] && { [ -e "$parent/pyvenv.cfg" ] || [ -L "$parent/pyvenv.cfg" ]; }; then
      BB_PYENV_KIND=path_venv
      break
    fi
  done
  set +f
  [ -z "$BB_PYENV_KIND" ]
}

bb_require_python_env() {
  # $1 cmd。venv を作る命令（B01・B34。どちらも bb_setup_new_venv で作る）の最初に呼び、bb_python_env_ok に外れれば終了コード 13 で
  # 止める（作業フォルダ・venv を作る前で、date・od・mkdir・sha256sum などの外部の命令も起動する前。data.python_env に種類）
  bb_python_env_ok || bb_fail 13 "$1" "" "$BB_MSG_PYENV" "{\"python_env\":\"$BB_PYENV_KIND\"}"
}

bb_target_path() {
  # B03〜B30・B31: その実行の state.json の target_realpath（B04 が決め、B05 が診断区間の印にも書く対象の実体パス）を、PATH から除く場所に
  # 足して PATH を整え直す（作業ディレクトリの外にある対象の下の bin・有効にした venv などに置かれた sha256sum・python3・rm などを動かさない）。
  # 組み込みだけで読む（state.json は正規化 JSON で、最上位の target_realpath は最後の鍵なので、最後の出現の後ろが値と最上位の閉じ括弧だけの
  # ときに読む）。欄が null のときは何もしない（対象が決まる前の段）。次のときは 1（呼び手が止める。除外を黙って飛ばさない。作業フォルダが
  # あれば state.json は B01 が書いてある）: state.json がリンクか普通のファイルとして無い・最上位の欄が無い・値が空・綴りを読めない
  # （\\ と \/ のほかの逃がし・閉じない文字列）
  local sj content value s=$'\001'
  sj="$BB_WORK/state.json"
  if [ -L "$sj" ] || [ ! -f "$sj" ]; then
    return 1
  fi
  content=
  IFS= read -r -d '' content <"$sj"
  case $content in
    *'"target_realpath":'*) ;;
    *) return 1 ;;
  esac
  value=${content##*'"target_realpath":'}
  if [[ $value =~ $BB_RE_TARGET_NULL ]]; then
    return 0
  fi
  [[ $value =~ $BB_RE_TARGET_STR ]] || return 1
  value=${BASH_REMATCH[1]}
  value=${value//\\\\/$s}
  value=${value//\\\//\/}
  case $value in
    *\\*) return 1 ;;
  esac
  value=${value//$s/\\}
  [ -n "$value" ] || return 1
  # PATH は起動の直後に作業ディレクトリ・CLAUDE_PROJECT_DIR の下を除いてあるので、ここでは対象の場所だけを渡す（除くだけなので結果は同じ）
  sp_safe_path "$value"
}

# ---- 基点と作業フォルダ ----

bb_plain_dir() {
  # $1 が無いか、リンクでないフォルダか
  if [ ! -e "$1" ] && [ ! -L "$1" ]; then
    return 0
  fi
  [ ! -L "$1" ] && [ -d "$1" ]
}

bb_base_dirs_ok() {
  # 基点 $1 の下の work・pending・control・registry が、無いかリンクでないフォルダ（core/paths.BASE_SUBDIRS と同じ並び）。
  # 作業フォルダと venv を作る前に確かめる（リンクの先〔対象の中など〕に作らない）
  local name
  for name in $BB_BASE_SUBDIRS; do
    bb_plain_dir "$1/$name" || return 1
  done
  return 0
}

bb_require_work() {
  # $1 run  $2 cmd。--run の作業フォルダ（ホーム側の基点の work/<run>）を BB_WORK に入れる。無ければ終了コード 13 で止める
  BB_BASE=$BB_HOME_BASE
  BB_WORK="$BB_HOME_BASE/work/$1"
  [ -d "$BB_WORK" ] || bb_fail 13 "$2" "$1" "$BB_MSG_NO_WORK"
}

bb_new_run() {
  # run_id（UTC の時刻と乱数 32 bit）と作業フォルダを BB_BASE の下に作り、BB_RUN と BB_WORK に入れる
  local ts rnd i
  mkdir -p -- "$BB_BASE/work" 2>/dev/null || return 1
  for i in 1 2 3; do
    ts=$(date -u +%Y%m%dT%H%M%SZ 2>/dev/null) || return 1
    rnd=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null) || return 1
    rnd=${rnd//[[:space:]]/}
    [[ $rnd =~ $BB_HEX8_RE ]] || return 1
    BB_RUN="r${ts}-${rnd}"
    [[ $BB_RUN =~ $BB_RUN_RE ]] || return 1
    BB_WORK="$BB_BASE/work/$BB_RUN"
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
  [ "$BB_WORK" = "$BB_BASE/work/$name" ] || return 1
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

bb_rm() {
  # $1 は std か空、残りは rm の引数。std は、B32（常に）と、対象の実体パスを PATH から除けなかった B31 の道（state.json を読めない・
  # 作業フォルダが無いまま診断区間を終える）で使い、PATH の先の rm（対象の下の bin など）を起動しないよう、標準の PATH だけで引く（command -p）
  local how=$1
  shift
  if [ "$how" = std ]; then
    command -p rm "$@"
  else
    rm "$@"
  fi
}

bb_close_base() {
  # B32: $2 の基点で、その run の診断区間の印（と nonce・witness・canary の記録）と pending を消す。python に頼らない。
  # 封印（seal.json）は消さない。$3 が std なら消す命令を標準の PATH だけで引く（bb_rm）
  # 消す前に、制御面・セッション・nonce・witness・pending のフォルダがリンク（シンボリックリンク・junction）で
  # ないことを確かめる。リンクがあれば、そのフォルダの中を消さずに BB_CLOSE_LINK を立てる（python 側の clear_dir_files と同じ扱い）
  local run=$1 base=$2 how=${3:-} m d content
  if [ -L "$base" ] || [ -L "$base/control" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$base"/control/*/window.json; do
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
      if bb_rm "$how" -f -- "$m" 2>/dev/null; then
        BB_CLOSED=$((BB_CLOSED + 1))
      fi
      bb_rm "$how" -f -- "$d/canary.json" "$d"/nonce/*.json "$d"/witness/*.json 2>/dev/null
    done
  fi
  if [ -L "$base" ] || [ -L "$base/pending" ]; then
    BB_CLOSE_LINK=1
  else
    for m in "$base"/pending/*.json; do
      [ -f "$m" ] || continue
      [ ! -L "$m" ] || continue
      content=
      IFS= read -r -d '' content <"$m"
      case $content in
        *"\"run_id\":\"$run\""*) bb_rm "$how" -f -- "$m" 2>/dev/null ;;
      esac
    done
  fi
}

bb_close_run() {
  # B32 の本体（B31 の bash の段も使う）: その実行の基点（BB_BASE）の診断区間を終える。BB_CLOSED に終えた数、リンクがあれば BB_CLOSE_LINK。
  # $2 が std なら消す命令を標準の PATH だけで引く（B32 と、対象の実体パスを PATH から除けなかった B31 の道。bb_rm）
  BB_CLOSE_LINK=
  BB_CLOSED=0
  bb_close_base "$1" "$BB_BASE" "${2:-}"
}

bb_setup_new_venv() {
  # $1 cmd。作業フォルダに venv を作り、BB_PY に入れる（だめなら作業フォルダを消して終了コード 13）。呼び手は最初に bb_require_python_env を
  # 呼んでおく（作業フォルダを作る bb_new_run より前。試験で呼び手ごとに順を確かめる）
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
  # $1 mode
  local mode=$1 rc
  # 有効な Python の仮想環境と、PATH の相対の項目・仮想環境の中の項目があれば、作業フォルダと venv を作る前に止める（bb_python_env_ok）
  bb_require_python_env "session start"
  # 記録した python の確かめ（bb_load_venv）に sha256sum か shasum が要る（作業フォルダを作る前に止める）
  bb_has_sha_tool || bb_fail 13 "session start" "" "$BB_MSG_SHA"
  # フックが使う Node.js と、フックが記録を探すホームと、対象の読み取りに使う Git（参照資料の点検は、診断区間を始めず、フックの待ちの印も
  # 置かず、対象も読まないので確かめない）
  if [ "$mode" != refresh ]; then
    bb_require_node "session start"
    [ "$BB_HOME_SEEN" = same ] || bb_fail 13 "session start" "" "$BB_MSG_HOME_ACCOUNT"
    bb_git_ok || bb_fail 13 "session start" "" "$BB_MSG_GIT"
  fi
  # 基点の下の work・pending・control・registry のリンクは、作業フォルダと venv を作る前に止める
  bb_base_dirs_ok "$BB_BASE" || bb_fail 13 "session start" "" "$BB_MSG_BASE_LINK"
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
  bb_require_work "$run" "canary fire"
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
  # B32: 診断区間を終える（封印は残る）。制御面のフォルダにリンクがあれば、その中を消さずに止める。python が壊れていても bash の段で
  # 通る非常の出口。起こす外部の命令は消す命令（rm）だけなので、作業フォルダの有無によらず、state.json の対象の実体パスを読まず
  # （bb_target_path を呼ばない。対象の場所へ cd しないので、つながらないネットワークの場所の対象でも待たずに終える）、消す命令を
  # 標準の PATH だけで引く（bb_rm の std。PATH の中身〔対象の下の bin・有効にした venv など〕によらない）。B31 は、記録した python の
  # 確かめの sha256sum と片付けの命令（teardown_venv.sh の rm など）を PATH から引くので、今までどおり対象の実体パスを PATH から除いて
  # から進む（bb_session_end）
  local run=$1
  bb_close_run "$run" std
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
  # 作業フォルダが無い・state.json の対象の実体パスを読めないときも、その実行の診断区間は終える（B31 は 0 以外でも診断区間を終える）。
  # 対象を PATH から除けないので、消す命令は標準の PATH だけで引く（bb_close_run の std）
  if [ ! -d "$BB_WORK" ]; then
    bb_close_run "$run" std
    bb_fail 13 "session end" "$run" "$BB_MSG_NO_WORK"
  fi
  # 対象の実体パスも PATH から除く（bb_load_venv の sha256sum・片付けの rm より前）
  if ! bb_target_path; then
    bb_close_run "$run" std
    bb_fail 13 "session end" "$run" "$BB_MSG_TARGET_PATH"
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
  bb_require_work "$run" "$cmd"
  # 対象の実体パスも PATH から除く（bb_load_venv の sha256sum より前）
  bb_target_path || bb_fail 13 "$cmd" "$run" "$BB_MSG_TARGET_PATH"
  bb_load_venv "$run" || bb_fail 13 "$cmd" "$run" "$BB_MSG_VENV"
  exec "$BB_PY" -I -B "$BB_SCRIPTS_NATIVE/entry/cli.py" "$@"
}

bb_selftest() {
  # B34: 自己試験の実行を作り、tests/run_all.py と hooks/tests/test_hooks.sh を回して片付ける（基点はホーム側の基点）
  local rc hooks=missing out line
  # B01 と同じく、有効な Python の仮想環境と、PATH の相対の項目・仮想環境の中の項目があれば、作業フォルダと venv を作る前に止める
  bb_require_python_env selftest
  # フックの試験が Node.js を使う
  bb_require_node selftest
  bb_base_dirs_ok "$BB_BASE" || bb_fail 13 selftest "" "$BB_MSG_BASE_LINK"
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
  line=${out##*$'\n'}
  if [ "$rc" -eq 0 ] && [ -n "$line" ]; then
    bb_teardown
  else
    # 失敗した自己試験は、試験の出力（tmp/test_hooks.out・tmp/run_all.err。tests/run_all.py の KEPT_LOGS）を消さずに残す。
    # venv だけを消し、作業フォルダは残す（場所は run_all.py の封筒の display と data.kept_logs で知らせる。
    # 次の B01 が、残った作業フォルダとして件数と場所を出す）
    bb_native "$BB_WORK"
    "$BASH" "$BB_SCRIPTS/setup/teardown_venv.sh" "$BB_NATIVE" 1>&2
  fi
  [ -n "$line" ] || bb_fail 1 selftest "$BB_RUN" "$BB_MSG_SELFTEST_NOOUT"
  printf '%s\n' "$line"
  exit "$rc"
}

bb_main() {
  local arg prev run= nonce= form ok=
  # Codex のセッションは、サブコマンドによらず最初に止める（引数の形・ホームの確かめより前で、作業フォルダもホームの下のものも作らない。
  # クラウドの印と入口の値の確かめより前。Codex では使えない。メンテナが端末で打つ selftest も止まる）。
  # 見分けは環境変数だけなので境界ではない（止める向きの予備の守り）
  if bb_is_codex; then
    bb_unsupported host_codex "$(bb_cmd_word "$@")"
  fi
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
  # クラウドのセッションは、B01 が作業フォルダを作る前に止める
  if [ "$1 $2" = "session start" ] && bb_is_remote; then
    bb_unsupported remote
  fi
  # 入口の値が一覧に無い（無い・空を含む）面も、B01 が作業フォルダを作る前に止める
  if [ "$1 $2" = "session start" ] && ! bb_entry_supported; then
    bb_unsupported entrypoint
  fi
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
