#!/usr/bin/env bash
# Filter stdin only. Do not pass the raw review via argv or log its contents.
set -euo pipefail
sed -E 's#!\[[^]]*\]\(https?://[^)]+\)##g' \
  | sed -E 's#<img[^>]*>##gi' \
  | sed -E 's#\[([^]]+)\]\((javascript|data|vbscript|file):[^)]+\)#[\1]#gi' \
  | sed -E 's#Bearer[[:space:]]+[A-Za-z0-9_+/=.-]+#Bearer ***#g' \
  | sed -E 's#Basic[[:space:]]+[A-Za-z0-9+/=]{8,}#Basic ***#g' \
  | sed -E 's#(password|token|secret|api[_-]?key|authorization)([[:space:]]*[:=][[:space:]]*)[^[:space:]"'\''<>]+#\1\2***#gi' \
  | sed -E 's#gh[opsur]_[A-Za-z0-9]{36,}#gh*_***#g' \
  | sed -E 's#github_pat_[A-Za-z0-9_]{73,}#github_pat_***#g' \
  | sed -E 's#eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}#<JWT-token-redacted>#g' \
  | sed -E 's#AKIA[0-9A-Z]{16}#AKIA***#g' \
  | sed -E 's#AIza[0-9A-Za-z_-]{35}#AIza***#g' \
  | sed -E 's#xox[baprs]-[0-9A-Za-z-]{10,}#xox*-***#g' \
  | sed -E '/-----BEGIN [A-Z ]*PRIVATE KEY-----/!b; :key; /-----END [A-Z ]*PRIVATE KEY-----/!{ $!{ N; b key; }; }; s#.*#<private-key-redacted>#' \
  | sed -E 's#(AccountKey|SharedAccessKey)=[^;"'\''[:space:]]+#\1=***#g' \
  | sed -E 's#([?&](sig|se|sp|st)=)[^&[:space:]"'\'']+#\1***#g'
