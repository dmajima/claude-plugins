#!/usr/bin/env bash
# run_via_job.sh — Windows の PowerShell から Python を起動するときの Start-Job ラッパー（connector 共通）
#
# 背景: PowerShell から直接 Python を起こすと、使うライブラリによっては子プロセスが終わらなくなる。
#   Start-Job を通して隔離し、時間切れで止める。Bash から起こす通常の場合は、この事象が起きないので使わない。
#   pwsh が無い環境では、直接実行する。
#
# 使い方:
#   bash run_via_job.sh [-t <timeout_sec>] <python-exe> <script.py> [args...]
# 例:
#   bash "${PACKAGE_DIR}/scripts/run_via_job.sh" \
#     "$WORK_DIR/.venv/Scripts/python.exe" \
#     "${SKILL_DIR}/scripts/resolve/urlkey.py" "<urlKey>"
set -euo pipefail

usage() { echo "usage: run_via_job.sh [-t <timeout_sec>] <python-exe> <script.py> [args...]" >&2; exit 2; }

TIMEOUT_SEC=600
if [ "${1:-}" = "-t" ]; then
  TIMEOUT_SEC="${2:?timeout value required}"
  shift 2
fi
[ $# -ge 2 ] || usage
RVJ_PY="$1"; shift
# Python を起こす行をそのまま渡せるように、先頭の -B を受ける。-B は、下で必ず付ける
if [ "$1" = "-B" ]; then shift; fi
[ $# -ge 1 ] || usage
RVJ_SCRIPT="$1"; shift

# 引数は環境変数（改行区切り）で pwsh へ受け渡すため、改行を含む引数は拒否する
for a in "$@"; do
  case "$a" in (*$'\n'*|*$'\r'*) echo "run_via_job: 引数に改行を含めることはできない" >&2; exit 2;; esac
done

if ! command -v pwsh >/dev/null 2>&1; then
  # -B は、配布物の中に __pycache__ を作らないため
  exec "$RVJ_PY" -B -u "$RVJ_SCRIPT" "$@"
fi

RVJ_ARGS=""
if [ $# -gt 0 ]; then RVJ_ARGS="$(printf '%s\n' "$@")"; fi
RVJ_TIMEOUT="$TIMEOUT_SEC"
export RVJ_PY RVJ_SCRIPT RVJ_ARGS RVJ_TIMEOUT

# Start-Job 経由で Python を隔離起動
exec pwsh -NoProfile -Command '
  & chcp.com 65001 | Out-Null
  [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  $OutputEncoding = [System.Text.Encoding]::UTF8
  $jobArgs = @()
  if ($env:RVJ_ARGS) { $jobArgs = @($env:RVJ_ARGS -split "`n" | Where-Object { $_ -ne "" }) }
  $job = Start-Job -ScriptBlock {
    param($py, $script, $a)
    & chcp.com 65001 | Out-Null
    [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
    $env:PYTHONUTF8 = "1"
    $env:PYTHONIOENCODING = "utf-8"
    & $py -B -u $script @a
    if ($LASTEXITCODE -ne 0) { throw "python exited with code $LASTEXITCODE" }
  } -ArgumentList $env:RVJ_PY, $env:RVJ_SCRIPT, $jobArgs
  $timeout = [int]$env:RVJ_TIMEOUT
  if (-not (Wait-Job $job -Timeout $timeout)) {
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force
    Write-Error "run_via_job: timed out after $timeout sec"
    exit 124
  }
  Receive-Job $job
  $state = $job.ChildJobs[0].JobStateInfo.State
  Remove-Job $job -Force
  if ($state -ne "Completed") { exit 1 }
  exit 0
'
