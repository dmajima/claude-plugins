#!/usr/bin/env bash
# enforce_toolkit_routing.sh - PreToolUse Edit/Write フック (Bash 版、警告型)
#
#
# 目的:
#   プラグイン / スキル領域への直接 Edit/Write を検知し、適切な
#   extension-toolkit のスキル利用を *推奨* する (ブロックはしない)。

set +e

if ! command -v jq >/dev/null 2>&1; then
  exit 0
fi

stdin="$(cat)"
# 空白以外の文字が無ければ終了する。${stdin//[[:space:]]/} で空白を除去する判定は、空白の多い大きな入力
# （インデント付きの Write 等）で入力長の二乗の時間がかかるため使わない
[[ ! $stdin =~ [^[:space:]] ]] && exit 0

file_path="$(printf '%s' "$stdin" | jq -er '.tool_input.file_path // empty' 2>/dev/null)"
[[ -z "$file_path" ]] && exit 0

# ホストにより同じ編集が絶対パスまたは相対パスになる。
# リポジトリの親にある /tmp/ や .agent/.local/ を除外対象と混同しない。
file_path="${file_path%$'\r'}"
base="$(printf '%s' "$stdin" | jq -r '.cwd // empty' 2>/dev/null)"
base="${base%$'\r'}"
base="${base:-$PWD}"
base="${base//\\/\/}"
normalized_path="${file_path//\\/\/}"
if [[ -n "$base" && "$normalized_path" == "${base%/}/"* ]]; then
  normalized_path="/${normalized_path#"${base%/}/"}"
fi
[[ "$normalized_path" == /* ]] || normalized_path="/$normalized_path"

# 除外: セッション作業領域・git 内部・テンポラリ
if [[ "$normalized_path" =~ /\.(claude|agent)/\.local/ \
   || "$normalized_path" =~ /\.git/ \
   || "$normalized_path" =~ /tmp/ ]]; then
  exit 0
fi

# プラグイン内の評価・素材を含む全ファイルと、両カタログを対象にする。
if [[ ! "$normalized_path" =~ /(\.claude-plugin|\.agents/plugins)/marketplace\.json$ \
   && ! "$normalized_path" =~ /plugins/[^/]+/.+ ]]; then
  exit 0
fi

# 推奨スキル判定
if [[ "$normalized_path" =~ /(\.claude-plugin|\.agents/plugins)/marketplace\.json$ ]]; then
  recommended="marketplace-toolkit"
elif [[ "$normalized_path" =~ /plugins/[^/]+/LICENSE$ ]]; then
  recommended="mit-license-toolkit"
elif [[ "$normalized_path" =~ /SKILL\.md$ ]]; then
  recommended="skill-toolkit"
elif [[ "$normalized_path" =~ /(commands|adapters/claude-commands)/[^/]+\.md$ ]]; then
  recommended="command-toolkit"
elif [[ "$normalized_path" =~ /agents/[^/]+\.(md|toml)$ ]]; then
  recommended="agent-toolkit"
elif [[ "$normalized_path" =~ /(hooks|adapters)/[^/]+\.(json|sh)$ ]]; then
  recommended="hook-toolkit"
elif [[ "$normalized_path" =~ /README\.md$ ]]; then
  recommended="readme-toolkit"
elif [[ "$normalized_path" =~ /\.(claude|codex)-plugin/plugin\.json$ ]]; then
  recommended="plugin-toolkit"
elif [[ "$normalized_path" =~ /references/scripts/setup/ ]]; then
  recommended="environment-setup-toolkit"
elif [[ "$normalized_path" =~ /references/ || "$normalized_path" =~ /evals/ || "$normalized_path" =~ /skills/ ]]; then
  recommended="skill-toolkit (または該当する *-toolkit)"
else
  recommended="plugin-toolkit"
fi

cat >&2 <<EOF
[extension-toolkit hook] プラグイン/スキル領域への直接 Edit/Write を検知 (情報提示のみ・編集は許可):
  推奨スキル: $recommended

新規作成・大規模改修・構造変更を伴う場合は、上記 toolkit を経由することで
構造規約遵守・パスポータビリティ検査・evals 整合などの品質ガードが通ります。
軽微な編集 (typo / コメント / 1~数行修正) は直接編集で問題ありません。

参考ルーティング:
  SKILL.md -> skill-toolkit / commands/*.md -> command-toolkit /
  agents/*.md -> agent-toolkit / hooks/*・adapters/* -> hook-toolkit /
  LICENSE -> mit-license-toolkit / README.md -> readme-toolkit / plugin.json -> plugin-toolkit /
  marketplace.json -> marketplace-toolkit /
  references/scripts/setup/ -> environment-setup-toolkit /
  公開 -> marketplace-publish / レビュー -> extension-review

なお、バージョン更新漏れは Stop フック (check_version_bump.sh) で
セッション終了時に検出されます。
EOF

exit 0
