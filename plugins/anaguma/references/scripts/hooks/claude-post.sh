#!/usr/bin/env bash
# Claude Code の PostToolUse（AskUserQuestion）のフックの入口のスクリプト（一段目。adapters/claude-code.json の command が、command を
# 動かしている bash〔$BASH〕を特権モード〔-p〕で起こして動かす。PATH で bash を探さない）。名前の claude- は、この入口を起こすホストが Claude Code であることを示す
# （ホストは環境変数でなく、起きた入口で決める）
# - 制御面に診断区間の印が無ければ、bash の組み込みだけで 0 で終える（封印・pending だけでは起こさない。回答を記録するのは診断区間の中だけ）
# - あれば、BASH_ENV と ENV を空にした特権モード（-p）の bash で guard.sh を post で起こす（回答を記録する。常に 0）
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
for m in "$b"/control/*/window.json; do
  if [ -e "$m" ] || [ -L "$m" ]; then
    BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" post
  fi
done
exit 0
