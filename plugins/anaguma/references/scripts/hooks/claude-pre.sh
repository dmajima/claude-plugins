#!/usr/bin/env bash
# Claude Code の PreToolUse のフックの入口のスクリプト（一段目。adapters/claude-code.json の command が、command を動かしている bash
# 〔Claude Code が起こした bash 自身。$BASH〕を特権モード〔-p〕で起こして動かす。PATH で bash を探さず、環境の関数・SHELLOPTS・BASHOPTS・
# BASH_ENV と ENV が指す起動ファイルを読まない。すべての道具の呼び出しで動く）。名前の claude- は、この入口を
# 起こすホストが Claude Code であることを示す（ホストは環境変数でなく、起きた入口で決める）
# - 制御面に診断区間の印・封印・pending・/clear の持ち越しの記録のどれも無ければ（診断していないふだんの道具の呼び出し）、bash の組み込み
#   だけで 0 で終える（入力を読まず、外部の命令・python・本体の bash を起動しない。この呼び出しで起きる処理は、command がこの入口のために
#   起こす bash の 1 つだけ）
# - どれかがあれば、BASH_ENV と ENV を空にした特権モード（-p）の bash で guard.sh を起こす（環境の関数・SHELLOPTS・BASHOPTS・BASH_ENV・
#   ENV を取り込ませない）。第 1 引数は、フックの環境に BASH_ENV・ENV があったかの印（B・E・BE・空。値は渡さない）
# - ホームは guard.sh・seal.sh・bb.sh・guard.py と同じ規則で決める（MSYS・Cygwin は USERPROFILE だけ。決められなければ印を探さずに 0）
# - 入れないもの: 外部の命令・python の起動・コマンドの置換・入力の値の展開・cd（references/scripts/hooks-contract.md の「フックの
#   入口のスクリプト」の節）
f="${BASH_ENV+B}${ENV+E}"
name='anaguma'
if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then
  h=${USERPROFILE:-}
  [ -n "$h" ] && [ -d "$h" ] || exit 0
else
  h=${HOME:-}
  [ -n "$h" ] || exit 0
fi
b="$h/.claude/.local/plugins/$name"
for m in "$b"/control/*/window.json "$b"/control/*/seal.json "$b"/pending/*.json "$b"/clear-handoff/ended/*.json; do
  if [ -e "$m" ] || [ -L "$m" ]; then
    BASH_ENV= ENV= exec "$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/guard.sh" "$f"
  fi
done
exit 0
