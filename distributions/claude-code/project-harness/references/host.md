# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキル名での起動 | Skill ツールで `project-harness:<スキル名>` を起動する。利用者は `/project-harness:<スキル名>` と入力できる |
| コマンドの入口 | `/project-harness:init`（`harness-init`）・`/project-harness:define`（`harness-define`）・`/project-harness:update`（`harness-update`。`--full` で全量監査） |
| 選択した入口（`HOST`） | 指定がなければ `claude`（`CLAUDE.md`）。ほかのホストでも使うと言われたら `both` |
| 利用者に尋ねる | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 一括実行 | `claude -p` など。質問への答えを受け取れないので、非対話として扱う |
| コマンドの時間制限 | Bash の `timeout` に 600000（ミリ秒）を指定する。指定しないと 2 分で切れる |
| 担当を分ける | Agent ツールを使う。調査は読み取りだけの担当、執筆は担当のファイルだけを書く担当にする |
| シェル | Windows では Git Bash で動かす |

## 開始時の通知

`[project-harness:sync-notice]` で始まる文は、最後の同期からの製品の変更が閾値に達したという知らせで、セッションの開始と再開のときに届く。文に入るのは閾値の数だけなので、`harness.mjs check` で乖離を確かめ、利用者の依頼の範囲を確かめてから `harness-update` を使う。
届かない理由は、`claude --debug` で起動すると、`[project-harness:sync-notice] not checked: <理由コード>` の行で分かる。コードの意味は [同期仕様](sync-spec.md) の 3 節にある。
