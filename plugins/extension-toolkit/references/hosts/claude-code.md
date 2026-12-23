# 生成先ごとの表記

この表は対象ホスト向けのファイルを書き出すときに使う。生成処理自身の環境変数を代入しない。

| 対象 | Claude Code | Codex |
|---|---|---|
| 配布設定 | `.claude-plugin/plugin.json` | `.codex-plugin/plugin.json` |
| カタログ | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` |
| フックのルート | `${CLAUDE_PLUGIN_ROOT}` | `${PLUGIN_ROOT}` |
| フックの command | `bash "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<名前>.sh"`。`"shell": "bash"` なら `"$BASH" "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<名前>.sh"` と `"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<名前>.sh"` も可（守りのフックは `-p` の形を推奨。ADR-035） | `bash "${PLUGIN_ROOT}/references/scripts/hooks/<名前>.sh"` だけ |
| フックのデータ | `${CLAUDE_PLUGIN_DATA}` | `${PLUGIN_DATA}` |
| 単体エージェント | `.claude/agents/<name>.md` | `.codex/agents/<name>.toml` |
| 質問 | `AskUserQuestion` または会話 | 利用可能な質問機能または会話 |

Claude Code 固有の記載例にある `<Claude設定名>` は `.claude`、`<Claude設定>` は明示された設定ディレクトリを示す。`<利用者規約>` は利用者が指定した規約の位置。同ホストの専用スキルでは `${CLAUDE_SKILL_DIR}` も使える。共通のスキルと参照は本文からの相対位置を使う。これらの記号を生成物に未展開のまま残さない。
