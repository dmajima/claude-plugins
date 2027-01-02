#!/usr/bin/env bash
# archive_evidence.sh [--python <venv-python>] [--run <run_id>] [--include-recording <evidence/…>]... [--include-private]
#                     <target-dir> <output-archive> [report-file...]
# --run 指定時は evidence/<run_id>/、省略時は evidence/ 全体を格納する。
# 拡張子 .zip は ZIP、その他は tar.gz。報告書はファイル名だけで格納する。
# トレースなど、パスワードやログイン状態が入り得る物は入れずに、名前を出す。利用者が渡し、共有してよいと確かめた録画だけは、
# --include-recording で 1 件ずつ入れる。手元で保管するためだけに全てを入れるなら --include-private を付ける（共有しない）。
# 新規出力を展開照合し、原本を保持する。既存の出力やリンクは拒否する。
# 終了値 0 は検証成功。非ゼロなら作業を停止し、原本を保持する。
set -euo pipefail
umask 077
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec node "$script_dir/archive-evidence.mjs" "$@"
