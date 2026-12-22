#!/usr/bin/env bash
# Codex の Stop は旧 Claude 案件を探索しない。
dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" || exit 0
exec bash "$dir/block_unsynced_design.sh" codex
