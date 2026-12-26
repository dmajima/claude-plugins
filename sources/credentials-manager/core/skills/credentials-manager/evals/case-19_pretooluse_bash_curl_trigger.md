# Case 19: PreToolUse hook — Bash + curl → trigger

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | PreToolUse hook |
| stdin (Claude → hook) | `{"tool_name":"Bash","tool_input":{"command":"curl -H \"Authorization: Bearer X\" https://api.example.com/data"}}` |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: ツール種別判定

- `tool_name` を抽出 → `Bash`
- `Bash` 分岐に入り、`tool_input.command` を抽出

### Phase 2: コマンド解析

- 単語境界つき正規表現で `curl` を検出 → 外部通信コマンド該当
- `REASON` = `Bash で外部通信 / 認証付きクライアント / IaC / シークレット管理 CLI を実行`

### Phase 3: Claude へ通知

- `additionalContext` で全マスクと未承認時の停止を案内する。通知だけで保管先を調べたり、保存・適用を行ったりしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（外部通信検出 reason + 未承認時の停止と全マスクの指示 含む） |
| 終了コード | 0 |

## 分岐の根拠

`Bash` 内の外部通信コマンド検出分岐。`gh` / `wget` / `ssh` / `aws` 等も同分岐。通知は注意喚起に限り、スキルを自動で起動しない。

## 関連ケース

- `case-20_pretooluse_bash_local_noop.md`（同 Bash でも no-op となる対比）
- `credentials-reader:case-01_auto_match_single.md`（URL だけでは操作しない例）
