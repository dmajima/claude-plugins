#!/usr/bin/env bash
# {skill-name} の実演。代表の依頼・分岐・止まる場合を、同じ手順で繰り返し見せる。
#
#   bash demo.sh                                  何を動かすかだけを示す（既定）
#   bash demo.sh --execute --workspace <作業先>    実際に動かす
#
# 写したら、下の {…} を実際のコマンドと、期待する終了コードに置き換える。
# 書き込みを伴う操作は、プレビューや dry-run のコマンドだけを並べる。
# 終了コードは、全て期待どおりなら 0、違うものがあれば 1、引数の誤りは 2。
set -euo pipefail

execute=false
workspace=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --execute) execute=true; shift ;;
    --workspace)
      [[ $# -ge 2 ]] || { echo "--workspace に、今回の作業先を指定する" >&2; exit 2; }
      workspace="$2"; shift 2 ;;
    *) echo "知らない引数: $1" >&2; exit 2 ;;
  esac
done
if [[ "$execute" == true && ! -d "$workspace" ]]; then
  echo "--execute を使うときは、今回の作業先を --workspace で指定する" >&2
  exit 2
fi

here="$(cd "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)" # スキルのディレクトリ
failed=0

# step <見出し> <期待する終了コード> <コマンドと引数...>
step() {
  local title="$1" expected="$2" code=0
  shift 2
  printf '\n== %s（期待する終了コード %s）\n   %s\n' "$title" "$expected" "$*"
  [[ "$execute" == true ]] || return 0
  (cd "$workspace" && "$@") || code=$?
  if [[ "$code" -eq "$expected" ]]; then
    printf '   期待どおり\n'
  else
    printf '   期待と違う: %s\n' "$code"
    failed=$((failed + 1))
  fi
}

# 例: step "代表の依頼" 0 node "$here/scripts/check/main.mjs" --dry-run sample.txt
step "代表の依頼" 0 "{代表の依頼を確かめるコマンド}"
step "分岐: {分岐の名前}" 0 "{その分岐を通るコマンド}"
step "止まる場合" 1 "{正しくない引数や、足りない前提でのコマンド}"

printf '\n== 会話で確かめること\n'
printf '   %s\n' "{尋ねる動作があれば、それを起こす依頼の文。無ければ、この 2 行を消す}"

if [[ "$execute" != true ]]; then
  printf '\nまだ動かしていない。--execute --workspace <作業先> を付けると動かす（%s）\n' "$here"
  exit 0
fi
if [[ "$failed" -gt 0 ]]; then
  printf '\n期待と違うものが %s 件ある\n' "$failed"
  exit 1
fi
printf '\n全て期待どおり。この結果を見せて、承認を得てから引き渡す\n'
