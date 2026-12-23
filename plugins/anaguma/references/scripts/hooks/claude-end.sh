#!/usr/bin/env bash
# Claude Code の SessionEnd のフックの入口のスクリプト（一段目。adapters/claude-code.json の command が、command を動かしている bash
# 〔$BASH〕を特権モード〔-p〕で起こして動かす。PATH で bash を探さない）。名前の claude- は、この入口を起こすホストが Claude Code であることを示す（ホストは環境変数
# でなく、起きた入口で決める）
# - 制御面に封印も診断区間の印も無ければ、bash の組み込みだけで 0 で終える
# - どちらかがあれば、BASH_ENV と ENV を空にした特権モード（-p）の bash で seal.sh を end で起こす（封印を sealed-ended へ移す・/clear の
#   持ち越しの記録を書く。SessionEnd のフックの全体の予算〔既定 1.5 秒〕の内に終える）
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
for m in "$b"/control/*/seal.json "$b"/control/*/window.json; do
  if [ -e "$m" ] || [ -L "$m" ]; then
    BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/seal.sh" end
  fi
done
exit 0
