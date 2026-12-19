#!/usr/bin/env bash
# route_prompt.sh - UserPromptSubmit hook for skill-router (Bash 版)
#
#
# CRITICAL: stdin JSON は Bash で parse せず、Python (json.load) に委譲する。
# Bash の責務は: Python interpreter の選択 / toggle (disabled) check / stdin の素通し のみ。
#
# Fail-open: any error must not block the user prompt.
# UserPromptSubmit の終了コード 2 は Claude Code にとって「プロンプトを破棄せよ」の
# 意味を持つ。route.py は常に 0 を返すが、インタプリタ起動失敗（rc=2 等）は
# その外側で起きるため、本スクリプトは常に exit 0 で終端する。

set +e

# stdin を最初に読み取って保持
stdin_payload="$(cat)"

export SKILL_ROUTER_HOST="${1:-claude}" PYTHONUTF8=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1
plugin_root="$(cd "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)" || exit 0

# Toggle check
# shellcheck source=../commands/resolve_base.sh
source "$plugin_root/references/scripts/commands/resolve_base.sh" || exit 0

if skill_router_is_disabled; then
  exit 0
fi


# インタプリタは Bash 側で選択する。venv_lifecycle を起動して尋ねると
# プロンプト経路に Python プロセスがもう 1 回増えるため、30s 予算では割に合わない。
# 埋め込み未使用時は SessionStart で準備した軽量 venv のみを使う。
venv_py="$(skill_router_venv_python 2>/dev/null || skill_router_runtime_python)" || exit 0
skill_router_is_absolute_path "$venv_py" || exit 0

route_script="$plugin_root/references/scripts/routing/route.py"

# 失敗時も入力・実行ファイル名・標準エラー本文は記録しない。
printf '%s' "$stdin_payload" | "$venv_py" -I -B -X utf8 "$route_script" 2>/dev/null
route_rc=$?
if [[ $route_rc -ne 0 ]]; then
  base="$(skill_router_base 2>/dev/null || true)"
  if [[ -n "$base" && -d "$base" ]] && ! skill_router_path_has_symlink "$base" &&
     ! skill_router_project_root "$base" >/dev/null; then
    log="$base/error.log"
    if [[ ! -e "$log" && ! -L "$log" ]]; then
      (umask 077; set -C; : >"$log") 2>/dev/null || exit 0
    fi
    # Only append to a regular, unshared file. Never truncate an existing log.
    if [[ -f "$log" && ! -L "$log" ]] &&
       [[ "$(stat -c %h -- "$log" 2>/dev/null)" == 1 ]] &&
       [[ "$(wc -c 2>/dev/null <"$log" || echo 1048576)" -lt 1048520 ]]; then
      printf '[route_prompt] failed rc=%s\n' "$route_rc" 2>/dev/null >>"$log"
    fi
  fi
fi

# Stale-venv teardown は SessionStart (build_index_on_start.sh) が担当する。
exit 0
