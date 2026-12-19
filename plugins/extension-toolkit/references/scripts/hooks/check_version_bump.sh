#!/usr/bin/env bash
# check_version_bump.sh - Stop フック (Bash 版)
#
#
# 両ホストのターン終了時またはコミット前に、plugins/{name}/ 配下に未コミット変更があり、
# かつ plugin.json の version が未更新の場合に stderr で警告する。
# 設計: フェイルオープン (exit 0、Claude のターンを止めない)

set +e

if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

# stdin を読み捨て (ファイルディスクリプタ詰まり防止)
cat >/dev/null 2>&1

if (( BASH_VERSINFO[0] < 4 )); then
  printf '[extension-toolkit] 版は未検査です。Bash 4 以上で手動照合してください。\n' >&2
  exit 0
fi

# git 利用不可ならスキップ
if ! command -v git >/dev/null 2>&1; then
  exit 0
fi

# 呼び出し元の別作業ツリーの指定を除き、索引更新と監視コマンドを抑止する。
for var in "${!GIT_@}"; do unset "$var"; done
read_repo_git() {
  command git --no-optional-locks -c core.fsmonitor=false --literal-pathspecs "$@"
}

# リポジトリ外ならスキップ
in_repo="$(read_repo_git rev-parse --is-inside-work-tree 2>/dev/null || true)"
if [[ "$in_repo" != "true" ]]; then
  exit 0
fi

root="$(read_repo_git rev-parse --show-toplevel 2>/dev/null)" || exit 0
cd -- "$root" || exit 0
mode="${1:-stop}"
base=""
if [[ "$mode" != stop ]]; then
  base=""
elif read_repo_git rev-parse --verify origin/main >/dev/null 2>&1; then
  base="origin/main"
elif read_repo_git rev-parse --verify main >/dev/null 2>&1; then
  base="main"
fi

# NUL 区切りで空白・改行・非 ASCII を含むパスを保持。移動時は両方のプラグインを確認。
declare -a uncommitted=()
if [[ "$mode" == index ]]; then
  while IFS= read -r -d '' line; do
    uncommitted+=("$line")
  done < <(read_repo_git diff --cached --no-renames --name-only -z -- plugins/ 2>/dev/null)
else
  while IFS= read -r -d '' line; do
    [[ "$mode" == all && "${line:0:2}" == "??" ]] && continue
    uncommitted+=("${line:3}")
  done < <(read_repo_git status --porcelain=v1 -z --no-renames --untracked-files=all -- plugins/ 2>/dev/null)
fi

declare -a committed=()
if [[ -n "$base" ]]; then
  while IFS= read -r -d '' line; do
    committed+=("$line")
  done < <(read_repo_git diff --no-renames --name-only -z "$base...HEAD" -- plugins/ 2>/dev/null)
fi

# all_changed (重複除去)
declare -a all_changed=()
declare -A seen=()
for p in "${committed[@]+"${committed[@]}"}" "${uncommitted[@]+"${uncommitted[@]}"}"; do
  [[ -z "${p//[[:space:]]/}" ]] && continue
  if [[ -z "${seen[$p]:-}" ]]; then
    seen[$p]=1
    all_changed+=("$p")
  fi
done

if [[ ${#all_changed[@]} -eq 0 ]]; then
  exit 0
fi

# プラグイン名抽出
declare -a plugins=()
declare -A plugin_seen=()
for p in "${all_changed[@]}"; do
  if [[ "$p" == plugins/* ]]; then
    plugin_name="${p#plugins/}"
    plugin_name="${plugin_name%%/*}"
    if [[ "$plugin_name" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ && -z "${plugin_seen[$plugin_name]:-}" ]]; then
      plugin_seen[$plugin_name]=1
      plugins+=("$plugin_name")
    fi
  fi
done

[[ ${#plugins[@]} -eq 0 ]] && exit 0
read_repo_git rev-parse --verify HEAD >/dev/null 2>&1 || exit 0

# 数値への変換で桁を落とさず、各桁の長さと辞書順で比較する。
version_increased() {
  jq -ne --arg old "$1" --arg new "$2" '
    def key: split(".") | map([length, .]);
    ($new | key) > ($old | key)
  ' >/dev/null 2>&1
}

version_pattern='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'
declare -a warnings=()
for plugin in "${plugins[@]}"; do
  reference="$base"
  for dirty in "${uncommitted[@]+"${uncommitted[@]}"}"; do
    [[ "$dirty" == "plugins/$plugin/"* ]] && reference=HEAD
  done
  [[ -n "$reference" ]] || continue
  previous=""
  for host in claude codex; do
    pjson="plugins/$plugin/.$host-plugin/plugin.json"
    label="$plugin"
    if [[ "$plugin" =~ (sk-|gh[pousr]_|github_pat_|AKIA|ASIA|AIza|glpat-|xox[bpars]-|eyJ|[a-zA-Z0-9_-]{48}) ]]; then
      label='[非表示]'
    fi
    display_json="plugins/$label/.$host-plugin/plugin.json"
    if [[ "$mode" == index ]]; then
      staged="$(read_repo_git show ":${pjson}" 2>/dev/null)" || continue
      new_version="$(printf '%s' "$staged" | jq -er '.version // empty' 2>/dev/null || true)"
    else
      [[ -f "$pjson" && ! -L "$pjson" ]] || continue
      new_version="$(jq -er '.version // empty' "$pjson" 2>/dev/null || true)"
    fi
    new_version="${new_version%$'\r'}"
    if [[ ! "$new_version" =~ $version_pattern || ( -n "$previous" && "$previous" != "$new_version" ) ]]; then
      warnings+=("  - ${label}: 版が不正または両ホスト間で一致しません ($display_json)")
    fi
    previous="$new_version"
    old_content="$(read_repo_git show "${reference}:${pjson}" 2>/dev/null)" || continue
    old_version="$(printf '%s' "$old_content" | jq -er '.version // empty' 2>/dev/null || true)"
    old_version="${old_version%$'\r'}"
    if [[ "$old_version" =~ $version_pattern && "$new_version" =~ $version_pattern ]] &&
       ! version_increased "$old_version" "$new_version"; then
      warnings+=("  - ${label}: $display_json の version が $reference より増加していません ($old_version → $new_version)")
    fi
  done
done

[[ ${#warnings[@]} -eq 0 ]] && exit 0

cat >&2 <<EOF
[extension-toolkit hook] バージョン更新漏れの可能性を検出:
$(printf '%s\n' "${warnings[@]}")
versioning.md の方針: すべてのコミットで plugin.json の version を更新する。
コミット前に該当プラグインの plugin.json の版とステージ内容を確認してください。
 (更新基準: メジャー = 新スキル/新コマンド/新 SSOT、マイナー = 既存拡張、パッチ = バグ修正等)
EOF

exit 0
