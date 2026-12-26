# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、GitHub Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | GitHub Copilot CLI での行い方 |
|---|---|
| コマンドの入口 | 無い。スキルに続けて操作を書く |
| スキルに続けた操作 | `/<スキル名>` に操作を続けて書く。例: `/sync-settings sync-map-list`。`/skills list` で、読み込まれたスキルを確かめる |
| 利用者に尋ねる・選択肢を示す | 会話で尋ねる |
| 対象のホスト（設定の同期） | 利用者が名指しした `claude` か `codex`。GitHub Copilot CLI の設定は同期できない |

## 設定同期

同期できるのは、Claude Code と Codex の設定だけである。利用者がどちらかを名指ししたときだけ、その値を `--host` に渡し、`sync-settings` の「マッピングと差分操作」に従う。名指しが無ければ、どちらの設定かを確かめる。推測で選ばず、もう一方の設定も読まない。
設定の起点は、`--host claude` なら環境変数 `CLAUDE_CONFIG_DIR` の場所（無ければ `~/.claude`）、`--host codex` なら `CODEX_HOME` の場所（無ければ `~/.codex`）。プレビューの前に、使う起点を利用者に示す。
