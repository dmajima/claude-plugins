#!/usr/bin/env bash
# 今のブランチと、その上流が、直接送ってはいけないブランチでないことを確かめる。対象のリポジトリの中で動かす。
# 終了コード: 0 は送ってよい候補（送る許可ではない）、1 は止める。
set -euo pipefail
branch=$(git branch --show-current)
[[ -n "$branch" ]] || { echo "ブランチの上にいない（detached HEAD）" >&2; exit 1; }
upstream=$(git rev-parse --abbrev-ref '@{upstream}' 2>/dev/null) || upstream=
# リモートの既定のブランチ。取れなければ main とみなす。
default=$(git rev-parse --abbrev-ref origin/HEAD 2>/dev/null) || default=origin/main
for candidate in "$branch" "${upstream#*/}"; do
  case "$candidate" in
    "${default#*/}"|main|master|release|release/*|production|develop|staging)
      echo "直接送ってはいけないブランチか、その上流: $candidate" >&2
      exit 1 ;;
  esac
done
