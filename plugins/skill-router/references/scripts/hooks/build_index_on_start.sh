#!/usr/bin/env bash
# build_index_on_start.sh - SessionStart hook for skill-router (Bash 版)
#
#
# venv ライフサイクル管理 (references/scripts/routing/venv_lifecycle.py):
#   prepare（session-reset → cleanup-if-stale → ensure → interpreter 解決）
#   → build_index 実行 → 失敗時は env-error 判定 → rebuild → 再実行
#   prepare 内部の順序は venv_lifecycle.cmd_prepare が保証する。
#
# Fail-open: any error must not block the session start.

set +e

export SKILL_ROUTER_HOST="${1:-claude}" PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1
plugin_root="$(cd "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)" || exit 0

# Toggle check（route_prompt.sh と同一の 3 階層）。
# 無効化中に venv 構築やインデックス再構築を走らせない。
# shellcheck source=../commands/resolve_base.sh
source "$plugin_root/references/scripts/commands/resolve_base.sh" || exit 0

if skill_router_is_disabled; then
  exit 0
fi
python_bin="$(skill_router_runtime_python --create)" || exit 0
skill_router_is_absolute_path "$python_bin" || exit 0

lifecycle="$plugin_root/references/scripts/routing/venv_lifecycle.py"
target="$plugin_root/references/scripts/routing/build_index.py"

stderr_temp=""
# 一時ファイルを安全に作成できない場合は標準エラーの保存と再構築を見送る。
if command -v mktemp >/dev/null 2>&1; then
  stderr_temp="$(mktemp 2>/dev/null)" || stderr_temp=""
fi
trap '[[ -n "$stderr_temp" ]] && rm -f -- "$stderr_temp" 2>/dev/null; true' EXIT

# session-reset → cleanup-if-stale → ensure → python-bin を 1 プロセスで実行する。
# 個別に呼ぶとインタプリタ起動が 4 回（約 0.45s × 4）発生し、順序の制約も
# このスクリプト側に露出してしまう。順序は prepare の内部で保証される。
selected="$("$python_bin" -I -B -X utf8 "$lifecycle" prepare --plugin-root "$plugin_root" 2>/dev/null)"
venv_py="$(skill_router_prepared_python "$selected" "$python_bin")"

if [[ -n "$stderr_temp" ]]; then
  "$venv_py" -I -B -X utf8 "$target" >/dev/null 2>"$stderr_temp"
  build_rc=$?
else
  "$venv_py" -I -B -X utf8 "$target" >/dev/null 2>&1
  build_rc=$?
fi

if [[ $build_rc -ne 0 && -n "$stderr_temp" ]]; then
  "$python_bin" -I -B -X utf8 "$lifecycle" is-env-error --stderr-file "$stderr_temp" >/dev/null 2>&1
  if [[ $? -eq 0 ]]; then
    "$python_bin" -I -B -X utf8 "$lifecycle" rebuild --plugin-root "$plugin_root" >/dev/null 2>&1
    selected="$("$python_bin" -I -B -X utf8 "$lifecycle" python-bin --plugin-root "$plugin_root" --no-construct 2>/dev/null)"
    venv_py="$(skill_router_prepared_python "$selected" "$python_bin")"
    "$venv_py" -I -B -X utf8 "$target" >/dev/null 2>&1 || true
  fi
fi

exit 0
