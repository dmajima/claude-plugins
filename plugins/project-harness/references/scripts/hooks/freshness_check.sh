#!/usr/bin/env bash
# project-harness: SessionStart 鮮度検知フック
#
# .agent/references/.sync-state.json の last_synced_commit と HEAD の乖離コミット数を数え、
# threshold_commits（既定 10）以上の場合のみ stdout（additionalContext）で
# 両ホストに harness-update の実行推奨を通知する。
#
# 設計原則（sync-spec.md 節 3）:
# - フェイルオープン: いかなる失敗でも exit 0 で素通りし、セッション開始をブロックしない
# - 無干渉: ハーネス未導入プロジェクト（.sync-state.json なし）では一切出力しない
# - 軽量: Git・Bash・Node.js の標準機能だけを使う
# - 値を信頼しない: state ファイルは対象リポジトリの管理下にあるため、形式検証を経てから使う
#
# 診断: 環境変数 PROJECT_HARNESS_DEBUG を非空にすると、どのステップで終了したかを stderr へ出力する。

set -u

debug() {
    [ -n "${PROJECT_HARNESS_DEBUG:-}" ] && printf '[project-harness/freshness] %s\n' "$1" >&2
    return 0
}

# 1) Codex の入口だけが固定引数を渡す。親プロセスの環境変数からホストを推測しない。
base_dir="$PWD"
if [[ "${1:-claude}" != codex ]]; then base_dir="${CLAUDE_PROJECT_DIR:-$PWD}"; fi
repo_root=$(git -C "$base_dir" rev-parse --show-toplevel 2>/dev/null) || {
    debug "not a git repository"
    exit 0
}
[ -n "$repo_root" ] || exit 0

# 2) sync-state 存在確認（ハーネス未導入なら無干渉）
state_file="$repo_root/.agent/references/.sync-state.json"
[ ! -L "$repo_root/.agent" ] && [ ! -L "$repo_root/.agent/references" ] &&
    [ ! -L "$state_file" ] && [ -f "$state_file" ] || {
    debug "harness not installed (no .sync-state.json)"
    exit 0
}

# 3-4) 不正な JSON は通知せず、不正な閾値だけなら既定値に戻す。
state_pair=$(node "$(dirname "${BASH_SOURCE[0]}")/read-state.mjs" < "$state_file" 2>/dev/null) || {
    debug "invalid sync state or Node.js unavailable"
    exit 0
}
read -r last_synced threshold <<< "$state_pair" || exit 0

# 5) HEAD からの到達可能性（rebase / force-push / シャロークローンで到達不能な場合は
#    harness-update 実行時に基準を選び直すため、ここでは無出力で終了する）
#    `cat-file -e` はオブジェクトの存在しか見ず、rebase で切り離された旧コミットも
#    gc されるまで残るため通過してしまう。祖先関係を直接判定する。
git -C "$repo_root" merge-base --is-ancestor "$last_synced" HEAD 2>/dev/null || {
    debug "last_synced_commit is not an ancestor of HEAD"
    exit 0
}

# 6) 乖離コミット数の取得（判定に必要なのは閾値到達の有無のみのため、
#    走査コストを --max-count で閾値件数に固定する）
drift=$(git -C "$repo_root" rev-list --count --max-count="$threshold" "${last_synced}..HEAD" -- . \
    ":(exclude).agent" ":(exclude).claude/references" ":(exclude).claude/CLAUDE.md" \
    ":(exclude)AGENTS.md" ":(exclude)CLAUDE.md" ":(exclude).gitignore" 2>/dev/null) || {
    debug "rev-list failed"
    exit 0
}
case "$drift" in
    ''|*[!0-9]*) exit 0 ;;
esac

# 7) 閾値判定（到達時のみ additionalContext を出力）
#    出力は SessionStart フックの構造化 JSON 形式。jq へ依存しないよう printf で組み立てる。
#    message はハードコードされた固定文へ検証済みの数値（threshold）を埋め込んだものであり、
#    `"` と `\` を含まないため JSON エスケープは不要。文言を編集する際もこの 2 文字を入れないこと。
if [ "$drift" -ge "$threshold" ]; then
    debug "threshold reached: drift>=$threshold"
    message="[project-harness] .agent ハーネスの最終同期から ${threshold} コミット以上進行しています。仕様・設計ドキュメントが実装と乖離している可能性があるため、project-harness の harness-update スキルの実行を推奨します。通知頻度は .agent/references/.sync-state.json の threshold_commits で調整できます。"
    printf '{"continue":true,"suppressOutput":false,"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s"}}\n' "$message"
else
    debug "below threshold: drift=$drift threshold=$threshold"
fi

exit 0
