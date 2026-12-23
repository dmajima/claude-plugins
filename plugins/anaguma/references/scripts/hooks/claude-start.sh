#!/usr/bin/env bash
# Claude Code の SessionStart のフックの入口のスクリプト（一段目。adapters/claude-code.json の command が、command を動かしている bash
# 〔$BASH〕を特権モード〔-p〕で起こして動かす。PATH で bash を探さない）。名前の claude- は、この入口を起こすホストが Claude Code であることを示す（ホストは環境変数
# でなく、起きた入口で決める）
# - 制御面に終わったセッションの封印（sealed-ended）・封印・診断区間の印・/clear で終わったセッションの記録のどれも無ければ、bash の
#   組み込みだけで 0 で終える
# - どれかがあれば、BASH_ENV と ENV を空にした特権モード（-p）の bash で seal.sh を start で起こす（再開したセッションに封印を掛け直す・
#   /clear の後に封印を持ち越す・期限切れの記録を片づける・残った封印を知らせる）
# - ホームの決め方と入れないものは claude-pre.sh と同じ（references/scripts/hooks-contract.md の「フックの入口のスクリプト」の節）
name='anaguma'
if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then
  h=${USERPROFILE:-}
  [ -n "$h" ] && [ -d "$h" ] || exit 0
else
  h=${HOME:-}
  [ -n "$h" ] || exit 0
fi
b="$h/.claude/.local/plugins/$name"
for m in "$b"/sealed-ended/*.json "$b"/control/*/seal.json "$b"/control/*/window.json "$b"/clear-handoff/ended/*.json; do
  if [ -e "$m" ] || [ -L "$m" ]; then
    BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/seal.sh" start
  fi
done
exit 0
