#!/usr/bin/env bash
# aggregate.sh - Claude Code セッション JSONL からトークン消費量を集計 (Bash + Python 版)
#
# 共通の集計は Node.js で実行する。この入口は旧環境専用。
# 対象作業の workspace/.venv の絶対パスを VIRTUAL_ENV に指定する。
#
# 引数:
#   --session-id <id>     : 対象セッション ID
#   --project-key <key>   : プロジェクトキー
#   --as-object           : JSON 出力
#   --stdout              : 整形済み文字列を stdout に出力 (Bash 経由はデフォルト ON)
#   --copy                : クリップボードコピー

set -euo pipefail

# Python の UTF-8 設定（python-encoding-mandatory.md 準拠）
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
py="$script_dir/aggregate.py"

if [[ ! -f "$py" ]]; then
  echo "[aggregate] Python 本体が見つかりません: $py" >&2
  exit 2
fi

venv=${VIRTUAL_ENV:-}
venv=${venv//\\//}
venv=${venv%/}
if [[ ! "$venv" =~ ^(/|[A-Za-z]:/).*/workspace/\.venv$ || ! -f "$venv/pyvenv.cfg" ]]; then
  echo "[aggregate] VIRTUAL_ENV に作業用 workspace/.venv の絶対パスを指定してください。" >&2
  exit 2
fi
for python_bin in "$venv/Scripts/python.exe" "$venv/bin/python"; do
  if [[ -x "$python_bin" ]]; then
    exec "$python_bin" -I -B -X utf8 -u "$py" "$@"
  fi
done
echo "[aggregate] 作業用の Python が見つかりません。" >&2
exit 127
