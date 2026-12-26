#!/usr/bin/env bash
# bash setup_venv.sh -WorkDir <task/workspace> [-RequirementsPath <file>] [-MinPythonVersion X.Y] [--install-existing | --no-packages] [--outside-git]
set -euo pipefail
# シェルの組み込みだけで、自分の場所を求める。道具が PATH に無い bash からも起こせる。
# Windows では \ の区切りでも渡される。区切りとみなさないと、作業ディレクトリに置かれた同名のスクリプトを起こしてしまう。
script_dir=${BASH_SOURCE[0]}
case ${BASH_VERSINFO[5]} in *-msys | *-cygwin) script_dir=${script_dir//\\//} ;; esac
case $script_dir in */*) script_dir=${script_dir%/*} ;; *) script_dir=. ;; esac
script_dir="$(cd -- "$script_dir" && pwd)"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
exec node "$script_dir/check-workspace.mjs" setup "$@"
