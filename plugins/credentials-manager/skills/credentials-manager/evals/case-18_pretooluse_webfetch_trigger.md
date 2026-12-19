# Case 18: PreToolUse hook — WebFetch 呼び出し → trigger

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | PreToolUse hook |
| stdin (Claude → hook) | `{"tool_name":"WebFetch","tool_input":{"url":"https://api.openai.com/v1/models","prompt":"get models"}}` |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: ツール種別判定

- `preempt_credentials_check.sh` が `tool_name` を抽出 → `WebFetch`
- `WebFetch | WebSearch` 分岐に該当 → 常に対象

### Phase 2: Claude へ通知

- `additionalContext` で全マスクと未承認時の停止を案内する。通知だけで保管先を調べたり、保存・適用を行ったりしない。

### Phase 3: Claude の動作

- URL の依頼だけでは認証情報を探索・適用しない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（`additionalContext` 含む） |
| 終了コード | 0 |

## 分岐の根拠

`WebFetch` ツールは常に trigger する（最も高頻度な発火点）。通知後も、利用者が明示していない照合・保存・適用は行わない。

## 関連ケース

- `credentials-reader:case-01_auto_match_single.md`（URL だけでは操作しない例）
- `case-22_pretooluse_read_env_example_noop.md`（同じ常時 trigger カテゴリで no-op 境界）
