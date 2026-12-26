#!/usr/bin/env bash
# Linux で、実機（Claude Code・Codex）の通知（V100-07）と守りの停止（V100-08）を全部動かす。
#   bash tests/v100/hosts/linux.sh <結果を置く、まだ無いディレクトリ>
# CLI は、V100_CLAUDE と V100_CODEX に実体の絶対パスがあればそれを、無ければ結果の場所に入れて使う（npm に接続する）。
# 守りの試験が利用者のホームに目印を置くので、root でない利用者で、使い捨ての環境（コンテナなど）だけで動かす。
# モデルは模擬で、認証は使わない。画面の試験には tmux が要る。
set -euo pipefail
out="${1:?結果を置く、まだ無いディレクトリを指定する}"
mkdir "$out"
out="$(cd "$out" && pwd)"
cd "$(dirname "$0")/../../.."

if [[ -z "${V100_CLAUDE:-}" || -z "${V100_CODEX:-}" ]]; then
  npm install --prefix "$out/tools" --ignore-scripts --no-audit --no-fund --loglevel=error @anthropic-ai/claude-code@2.1.358 @openai/codex@0.180.0
  # npm の包みではなく、実体を渡す。包みは Node.js で動くので、Node.js が無い環境を試せない。
  V100_CLAUDE="$(find "$out/tools" -path '*claude-code-linux-*/claude' -type f | grep -v musl | head -n 1)"
  V100_CODEX="$(find "$out/tools" -path '*codex-linux-*/vendor/*/codex' -type f | head -n 1)"
fi
export V100_CLAUDE V100_CODEX V100_DISPOSABLE_HOME=1
"$V100_CLAUDE" --version
"$V100_CODEX" --version

status=0
# ホストごとに 1 つずつ並べる。同じホストの 2 つは、目印とカタログの名前がぶつからないように、順に動かす。
for host in claude codex; do
  (
    code=0
    for test in notifications guard; do
      node "tests/v100/hosts/$test.mjs" --host "$host" --out "$out/$test-$host.json" > "$out/$test-$host.log" 2>&1 || code=1
    done
    exit "$code"
  ) &
done
for job in $(jobs -p); do wait "$job" || status=1; done
for log in "$out"/*.log; do
  echo "== $(basename "$log" .log)"
  cat "$log"
done
exit "$status"
