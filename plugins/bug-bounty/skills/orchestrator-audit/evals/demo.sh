#!/usr/bin/env bash
# orchestrator-audit スキルの代表シナリオを自動デモする再現可能スクリプト (Bash 版)
# (B-3: extension-toolkit の evals/demo.sh テンプレートから作成)
#
# 本スキルの本体（AskUserQuestion・Agent・窓のフック）は Claude Code のセッションでしか動かないため、
# このスクリプトは bb.sh の封筒が出ることと片付けまでを確かめ、対話の流れは起動の手順を示すだけにする。
#
# 実装方針:
# - 代表的な正常系として自己試験（bb.sh selftest。B34）を実行する
# - 主要分岐として session start --mode audit（B01）の封筒と、session end（B31）による片付けを実行する
#   （B01 は pending の canary を作るので、B31 で必ず消す。窓は開かない）
# - AskUserQuestion を含む流れは「対話モード誘導」でコマンドだけを示す
# - エラーパスとして bb.sh の形に合わない引数（終了コード 2）を実行する
# - bash 3.2 で動く書き方に限る（bash 4 以降の構文を使わない）
#
# 使い方:
#   # 計画のみ表示 (副作用ゼロ; 既定)
#   bash demo.sh
#
#   # 実コマンドを実行 (ホーム側の基点 ~/.claude/.local/plugins/bug-bounty/ に一時の作業フォルダを作り、終わりに消す)
#   bash demo.sh --no-whatif
#
# 関連:
# - A-1: completion-checklist.md 節 2.4 (動作デモ + 承認取得)
# - B-2: case-12_selftest_runnable.md (selftest は run_evals.py の runnable ケース)
# - ADR-032: 動作デモ + 承認フロー必須化

set -euo pipefail

# --- 引数パース ---
whatif=true

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-whatif)
      whatif=false; shift ;;
    -*)
      echo "Unknown option: $1" >&2; exit 2 ;;
    *)
      echo "Unexpected argument: $1" >&2; exit 2 ;;
  esac
done

# --- プラグインの場所（このファイルは skills/orchestrator-audit/evals/ にある）---
script_dir=$(cd "$(dirname "$0")" && pwd)
plugin_root=$(cd "$script_dir/../../.." && pwd)
entry="$plugin_root/references/scripts/entry/bb.sh"
run_re='"run_id":"(r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8})"'

# --- ヘルパ ---
write_section() {
  local title="$1"
  printf '\n================================================================\n'
  printf '  %s\n' "$title"
  printf '================================================================\n'
}

invoke_demo_step() {
  local name="$1"
  local command="$2"
  local expect_exit_code="${3:-0}"
  local continue_on_error="${4:-false}"
  local output rc

  write_section "Step: $name"
  printf '  Command: %s\n' "$command"
  printf '  Expect exit code: %s\n' "$expect_exit_code"

  if [[ "$whatif" == "true" ]]; then
    printf '  [WhatIf] スキップ (副作用ゼロモード)\n'
    return 0
  fi

  set +e
  output=$(bash -c "$command" 2>&1)
  rc=$?
  set -e

  printf '%s\n' "$output"
  printf '  exit code: %d\n' "$rc"

  if [[ "$rc" -ne "$expect_exit_code" ]]; then
    printf '  [ERROR] Unexpected exit code: %d (expected %s)\n' "$rc" "$expect_exit_code"
    if [[ "$continue_on_error" != "true" ]]; then
      exit 1
    fi
  fi
}

demo_session_cycle() {
  # B01（session start --mode audit）の封筒を出し、run_id を取り出して B31（session end）で片付ける
  local out rc run_id
  write_section "Step: 主要分岐 (session start --mode audit → session end)"
  printf '  Command: bash "%s" session start --mode audit\n' "$entry"
  printf '  Command: bash "%s" session end --run <B01 の封筒の run_id>\n' "$entry"
  printf '  Expect exit code: 0 (STOP ファイルが残っているときは 13)\n'

  if [[ "$whatif" == "true" ]]; then
    printf '  [WhatIf] スキップ (副作用ゼロモード)\n'
    return 0
  fi

  set +e
  out=$(bash "$entry" session start --mode audit 2>/dev/null)
  rc=$?
  set -e
  printf '%s\n' "$out"
  printf '  exit code: %d\n' "$rc"

  if [[ $out =~ $run_re ]]; then
    run_id="${BASH_REMATCH[1]}"
  else
    printf '  [ERROR] 封筒から run_id を読めませんでした\n'
    return 0
  fi

  set +e
  out=$(bash "$entry" session end --run "$run_id" 2>/dev/null)
  rc=$?
  set -e
  printf '%s\n' "$out"
  printf '  exit code: %d\n' "$rc"
  if [[ "$rc" -ne 0 ]]; then
    printf '  [ERROR] session end が 0 以外でした。window close で窓と pending を消します\n'
    set +e
    bash "$entry" window close --run "$run_id"
    set -e
  fi
}

# --- デモシナリオ ---
write_section "orchestrator-audit デモ実行開始"
printf '  WhatIf モード: %s\n' "$whatif"
printf '  bb.sh:         %s\n' "$entry"
printf '\n'
printf '  実施するシナリオ:\n'
printf '    1. 代表的な正常系 (自己試験 selftest)\n'
printf '    2. 主要分岐 (session start --mode audit の封筒と session end の片付け)\n'
printf '    3. 対話モード誘導 (AskUserQuestion を含む流れ)\n'
printf '    4. エラーパス確認 (bb.sh の形に合わない引数)\n'
printf '\n'

# Step 1: 代表的な正常系（フックの試験 test_hooks.sh が無い間は終了コード 1 になるので止めずに続ける）
invoke_demo_step \
  "代表的な正常系 (selftest)" \
  "bash \"$entry\" selftest" \
  "0" \
  "true"

# Step 2: 主要分岐
demo_session_cycle

# Step 3: 対話モード誘導 (AskUserQuestion を含む流れ)
write_section "Step: 対話モード誘導"
printf '  作業領域 (対象のリポジトリの外) で Claude Code を起動し、次を実行して AskUserQuestion の実発火を確認する:\n'
printf '\n'
printf '    /bug-bounty:audit <対象の絶対パス>      # 区分の質問 1 回 + 実行の承認 1 回\n'
printf '    /bug-bounty:retest <finding-id>         # 計画の承認 1 回 (動的環境を登録済みのとき)\n'
printf '\n'
printf '  (本スクリプトからは UI と窓のフックを直接発火できないため誘導のみ)\n'

# Step 4: エラーパス (bb.sh の形に合わない引数は使い方の誤り = 終了コード 2)
invoke_demo_step \
  "エラーパス (形に合わない引数)" \
  "bash \"$entry\" session start --mode unknown" \
  "2" \
  "true"

# --- 完了サマリ ---
write_section "デモ実行完了"
printf '\n'
printf '  承認確認時の論点 (ユーザに AskUserQuestion で問うべき項目):\n'
printf '    - Step 1 の自己試験の件数と、失敗の一覧 (data.failed) に想定外がないか\n'
printf '    - Step 2 の封筒 (display・next の canary の命令・data.entry) と、session end の後に pending と作業フォルダが残っていないか\n'
printf '    - 対話モード誘導で、質問の回数 (audit 2 回・retest 2 回以内) と display の逐語の表示が守られるか\n'
printf '\n'
printf '  再現コマンド (この demo.sh 自体):\n'
if [[ "$whatif" == "true" ]]; then
  printf '    bash evals/demo.sh\n'
else
  printf '    bash evals/demo.sh --no-whatif\n'
fi
printf '\n'
printf '  ADR-032 に従い、これらの結果を AskUserQuestion で承認してから引き渡しに進むこと。\n'
