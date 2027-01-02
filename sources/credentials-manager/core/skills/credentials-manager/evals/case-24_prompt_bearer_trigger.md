# Case 24: 入力の検出 — Bearer トークン検出 → trigger

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`Authorization: Bearer <32文字以上のトークン>` で API を呼んで"（ユーザーが合成トークンを `Bearer ` の後に貼り付けた状態を想定） |
| トリガー | 利用者の入力（`prompt-check`） |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: パターン検出

- `prompt-check` が 既知のトークンの形（`sk-`・`ghp_` など）には合わないと判定する
- `Bearer` の後に空白と 16 文字以上が続く形に合う
- 語句は `ユーザープロンプトに Bearer トークンを検出`

### Phase 2: Claude へ通知

- `additionalContext` で全マスクと処理の停止を案内する。チャットでの再入力を求めず、`credentials-reader` にも値を渡さない。

### Phase 3: Claude の動作

- 実値の疑いがあるため停止する。断片も復唱・記録・照合せず、別スキルへ転送しない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（Bearer 検出 reason 含む） |
| 後続応答 | Bearer 値の断片も復唱しない |

## 分岐の根拠

既知のトークンの形には合わない（Bearer トークンの値そのものは API キー固有プレフィクスを持たないことが多い）が、`Bearer` という文脈で識別する分岐。

## 関連ケース

- `case-17_prompt_secret_pattern_trigger.md`（既知のトークンの形）
- `case-43_prompt_pem_private_key_trigger.md`（PEM 秘密鍵の分岐）
