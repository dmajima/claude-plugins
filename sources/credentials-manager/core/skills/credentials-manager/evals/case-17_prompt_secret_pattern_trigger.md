# Case 17: 入力の検出 — シークレットパターン検出 → 処理停止

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "OpenAI のキーは <`sk-` の後に英数字が 36 文字続く架空の値> を使ってください" |
| トリガー | 利用者の入力（`prompt-check`） |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: パターン検出

- `prompt-check` が `prompt` フィールドから `sk-...` パターンを検出
- 既知のトークンの形（`secrets.mjs`）に合う

### Phase 2: Claude へ通知

- `additionalContext` で全マスクと処理の停止を案内する。チャットでの再入力を求めず、`credentials-reader` にも値を渡さない。

### Phase 3: Claude の動作

- 実値の疑いがあるため停止する。断片も復唱・記録・照合せず、別スキルへ転送しない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（`additionalContext` 含む） |
| 後続応答 | 断片を含め復唱しない |
| 終了コード | 0 |

## 分岐の根拠

既知のトークンの形（sk-* / ghp_* / xoxb-* / AKIA / AIza / glpat- / JWT）で trigger する分岐。通知は注意喚起に限り、スキルを自動で起動しない。

## 関連ケース

- `credentials-reader:case-07_proactive_detect.md`（reader 側の停止条件）
- `case-24_prompt_bearer_trigger.md`（Bearer 分岐）
- `case-28_handoff_from_reader.md`（reader 引き継ぎ受け入れ）
