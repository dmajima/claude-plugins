#!/usr/bin/env bash
# bash setup_venv.sh -WorkDir <task/workspace> [-RequirementsPath <file>] [-MinPythonVersion X.Y] [--install-existing | --no-packages] [--outside-git]
set -euo pipefail
# シェルの組み込みだけで、自分の場所を求める。道具が PATH に無い bash からも起こせる。
case ${BASH_SOURCE[0]} in */*) script_dir=${BASH_SOURCE[0]%/*} ;; *) script_dir=. ;; esac
script_dir="$(cd -- "$script_dir" && pwd)"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
exec node "$script_dir/check-workspace.mjs" setup "$@"
