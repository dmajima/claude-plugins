# Case 43: 入力の検出 — プロンプト中の PEM 形式の秘密鍵 → trigger

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「この鍵で接続して」の後に、PEM 形式の秘密鍵（先頭行が、ハイフン 5 個に挟まれた `BEGIN RSA PRIVATE KEY`）を貼り付けた状態を想定 |
| トリガー | 利用者の入力（`prompt-check`） |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: 入力の解析

- 標準入力の JSON から `prompt` を取り出す

### Phase 2: パターン照合

- シークレット / Bearer / Basic のパターンには一致しない
- PEM の先頭行のパターン（`-----BEGIN` + 任意の種別 + `PRIVATE KEY-----`）に一致する
- 語句は `ユーザープロンプトに PEM 形式の秘密鍵を検出`

### Phase 3: Claude へ通知

- `additionalContext` で全マスクと処理の停止を案内する。チャットでの再入力を求めず、`credentials-reader` にも値を渡さない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | `hookSpecificOutput.additionalContext` に `ユーザープロンプトに PEM 形式の秘密鍵を検出` を含む JSON |
| 終了コード | 0 |

## 分岐の根拠

秘密鍵の本文は、発行元によって形が違うので、先頭の行だけで決める。試験では、先頭の行を実行時に組み立てた架空の値で確かめる。

## 関連ケース

- `case-17_prompt_secret_pattern_trigger.md`（同じフックでシークレットパターン）
- `case-24_prompt_bearer_trigger.md`（同じフックで Bearer トークン）
