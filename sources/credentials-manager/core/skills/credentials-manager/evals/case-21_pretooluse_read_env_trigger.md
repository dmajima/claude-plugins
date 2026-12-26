# Case 21: 道具を使う直前の検出 — Read .env → trigger

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | 道具を使う直前（`tool-check`） |
| フックへの入力（道具の部分） | `{"tool_name":"Read","tool_input":{"file_path":"/repo/.env"}}` |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: ツール種別判定

- `tool_name` → `Read`
- `Read|Write|Edit|MultiEdit|NotebookEdit` 分岐に入り `file_path` を抽出

### Phase 2: ファイルパス判定

- ファイルの判定（`files.mjs`）が basename `.env` を判定
- 完全一致 `.env` → 認証情報系ファイル該当
- 語句は `環境変数定義ファイルを操作`

### Phase 3: Claude へ通知

- `additionalContext` で全マスクと未承認時の停止を案内する。通知だけで保管先を調べたり、保存・適用を行ったりしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（`.env` 検出 reason 含む） |
| 終了コード | 0 |

## 分岐の根拠

認証情報系ファイルパス検出分岐の代表ケース。`.env.<name>` も同分岐（`.env.example` 等の除外との境界は case-22）。

## 関連ケース

- `case-22_pretooluse_read_env_example_noop.md`（除外パターンの境界）
- `case-23_pretooluse_write_secret_trigger.md`（コンテンツ検出側）
