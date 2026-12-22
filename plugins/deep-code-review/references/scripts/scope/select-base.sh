#!/usr/bin/env bash
# Read the selected checkout only. Refresh remote references separately when authorised.
set -euo pipefail
for branch in develop main master; do
  if git show-ref --quiet --verify "refs/remotes/origin/$branch"; then
    printf 'origin/%s\n' "$branch"
    exit 0
  fi
done
base=$(git symbolic-ref --short refs/remotes/origin/HEAD)
git rev-parse --verify --quiet "$base^{commit}" >/dev/null
printf '%s\n' "$base"
