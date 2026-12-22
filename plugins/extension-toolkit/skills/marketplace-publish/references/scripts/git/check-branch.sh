#!/usr/bin/env bash
set -euo pipefail
branch=$(git branch --show-current)
[[ -n "$branch" ]] || { echo "Detached HEAD" >&2; exit 1; }
upstream=$(git rev-parse --abbrev-ref '@{upstream}' 2>/dev/null || true)
for candidate in "$branch" "${upstream#*/}"; do
  case "$candidate" in
    main|master|release|release/*|production|develop|staging)
      echo "Protected branch or upstream: $candidate" >&2
      exit 1 ;;
  esac
done
