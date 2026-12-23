#!/usr/bin/env bash
# Codex の PostToolUse のフックの入口のスクリプト（adapters/codex.json の command が bash で起こす）。名前の codex- は、この入口を起こす
# ホストが Codex であることを示す（ホストは環境変数でなく、起きた入口で決める）
# - この版（0.1.1）の Codex のフックは守りを持たない。Codex では 8 つのスキルが命令を実行せずに固定文 FT-SF3 を
#   出して終え、予備に診断の開始（B01・C1）も SURFACE_UNSUPPORTED（細目 host_codex）で止まり、診断区間を始めないので、記録する回答が無い
# - 入力を読まず、何も書かず（標準出力・標準エラー・ファイル）、制御面を見ず、guard.sh を起こさずに 0 で終える（Claude Code の制御面に
#   記録があっても同じ。ホームの下に何も作らない）
# - 入れないものは codex-pre.sh と同じ（references/scripts/hooks-contract.md の「フックの入口のスクリプト」の節）
exit 0
