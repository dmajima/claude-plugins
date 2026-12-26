# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、GitHub Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | GitHub Copilot CLI での行い方 |
|---|---|
| スキル名での起動 | `/<スキル名>` を使う |
| コマンドの入口 | 無い。スキル名で起動する（全量監査は `/harness-update --full`） |
| 選択した入口（`HOST`） | 利用者に確かめる。`AGENTS.md` に書くなら `codex`、`CLAUDE.md` に書くなら `claude`、両方なら `both` |
| 利用者に尋ねる | 会話で尋ねる |
| 一括実行 | 質問への答えを受け取れない起動の仕方は、非対話として扱う |
| コマンドの時間制限 | 600 秒以上にする。指定できなければ、画面を分けて撮影する |
| 担当を分ける | 許可された委譲の機能だけを使う。無ければ、同じ観点を順に行う |
| シェル | Windows で `.sh` を動かすときは、Git Bash の `bash.exe` を絶対パスで起こす |

## 開始時の通知

無い。作業の始めに `harness.mjs check` を実行し、`stale` が `true` なら `harness-update` を勧める。
