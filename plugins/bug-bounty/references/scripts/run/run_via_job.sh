#!/usr/bin/env bash
# Python スクリプトの時間の上限つきの起動のラッパー（bug-bounty。開発者が任意で使う。skill-router・deep-test の
# references/scripts/run/run_via_job.sh と同じ bash の形）
#
# 目的:
# - タイムアウト制御の共通化（ハング時に子プロセスを止める）
# - 手動で実行するときに `& python.exe script.py` の形を打たせないための単一入口
#
# Start-Job の形でない理由: PowerShell から子プロセスとして起動した Python が止まる事象（python-pptx などで知られる）は、
# PowerShell の起動の経路の事象で、bash から起動したときは起きない。このプラグインは Python を bash（bb.sh・guard.sh・
# このラッパー）からだけ起動し、PowerShell からは起動しないので、PowerShell の Start-Job を使わず bash の timeout で包む。
#
# 補足: 診断の手順は bb.sh だけを入口にし、このラッパーを経由しない（bb.sh が記録した python を -I -B で起動する）。
# このラッパーは、開発者が手で tests/run_all.py などを回すときの防御層である。
# python には -I -B を付ける（PYTHON で始まる環境変数を無視する。-B でプラグインのフォルダに __pycache__ を書かない〔-I は PYTHONDONTWRITEBYTECODE も無視する〕。UTF-8 は各スクリプトの先頭で再構成する）
#
# usage:
#   run_via_job.sh <venv の python> <script.py> [args...]
# env:
#   RUN_VIA_JOB_TIMEOUT : タイムアウト秒（既定 300）
# bash 3.2 の書き方に限る（timeout が無い環境〔macOS の既定〕では時間の上限なしで実行し、その旨を出す）
set -eu

if [ $# -lt 2 ]; then
  echo "usage: run_via_job.sh <venv の python> <script.py> [args...]" >&2
  exit 64
fi

TIMEOUT_SEC="${RUN_VIA_JOB_TIMEOUT:-300}"
case $TIMEOUT_SEC in
  '' | *[!0-9]*)
    echo "[run_via_job] RUN_VIA_JOB_TIMEOUT は秒の整数です" >&2
    exit 64
    ;;
esac
PYTHON_EXE="$1"
shift
SCRIPT_PATH="$1"
shift

if [ ! -x "$PYTHON_EXE" ]; then
  echo "[run_via_job] python が見つからないか実行できません: $PYTHON_EXE" >&2
  echo "[run_via_job] venv を setup/setup_venv.sh で作り、その python を指定してください" >&2
  exit 66
fi

if [ ! -f "$SCRIPT_PATH" ]; then
  echo "[run_via_job] スクリプトがありません: $SCRIPT_PATH" >&2
  exit 66
fi

export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

if command -v timeout >/dev/null 2>&1; then
  # 期限を過ぎたら TERM、猶予 10 秒の後に KILL
  exec timeout --signal=TERM --kill-after=10 "$TIMEOUT_SEC" "$PYTHON_EXE" -I -B -u "$SCRIPT_PATH" "$@"
fi
echo "[run_via_job] timeout が無いので時間の上限なしで実行します" >&2
exec "$PYTHON_EXE" -I -B -u "$SCRIPT_PATH" "$@"
