#!/usr/bin/env bash
# venv の破棄（08-impl-contracts の 2.3）
#   bash teardown_venv.sh <作業フォルダ>     （-WorkDir <作業フォルダ> も受け付ける）
# <作業フォルダ>/.venv だけを消す（作業フォルダの削除は bb.sh が行う）
# 作業フォルダが .claude/.local/plugins/bug-bounty/work/<run_id> でなければ消さない
# 人向けの行は標準エラーにだけ出す。bash 3.2 の書き方に限る

umask 077

say() {
  printf '[teardown_venv] %s\n' "$1" >&2
}

work_dir=
while [ $# -gt 0 ]; do
  case $1 in
    -WorkDir | --work-dir)
      work_dir=${2:-}
      shift 2 || shift
      ;;
    *)
      [ -z "$work_dir" ] && work_dir=$1
      shift
      ;;
  esac
done

[ -n "$work_dir" ] || {
  say "使い方: bash teardown_venv.sh <作業フォルダ>"
  exit 1
}
normalized=${work_dir//\\//}
run_re='/\.claude/\.local/plugins/bug-bounty/work/r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
if ! [[ $normalized =~ $run_re ]]; then
  say "作業フォルダが .claude/.local/plugins/bug-bounty/work/<run_id> ではないので消しません"
  exit 1
fi

venv_dir="$work_dir/.venv"
if [ -L "$venv_dir" ]; then
  rm -f -- "$venv_dir"
  say "リンクの .venv を外しました（リンクの先には触れません）"
  exit 0
fi
if [ -d "$venv_dir" ]; then
  if ! rm -rf -- "$venv_dir" 2>/dev/null; then
    sleep 1
    rm -rf -- "$venv_dir" 2>/dev/null || {
      say "venv を消せません"
      exit 1
    }
  fi
  say "venv を消しました"
else
  say "venv はありません"
fi
exit 0
