#!/usr/bin/env bash
# The adapter selects the host even if both hosts' variables are present.
bash "$(dirname -- "${BASH_SOURCE[0]}")/freshness_check.sh" codex || exit 0
