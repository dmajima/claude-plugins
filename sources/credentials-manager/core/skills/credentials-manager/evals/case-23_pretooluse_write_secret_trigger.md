# Case 23: 道具を使う直前の検出 — Write コンテンツにシークレットパターン → trigger

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | 道具を使う直前（`tool-check`） |
| フックへの入力（道具の部分） | `{"tool_name":"Write","tool_input":{"file_path":"/tmp/notes.txt","content":"github_token=<ghp_ の後に英数字が 26 文字続く架空の値>"}}` |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: ツール種別判定

- `tool_name` → `Write`
- `file_path` 抽出 → `/tmp/notes.txt`

### Phase 2: ファイルパス判定

- ファイルの判定（`files.mjs`）で basename `notes.txt` は認証情報系ファイル該当なし
- ここでは決めず、次の判定へ進む

### Phase 3: コンテンツ判定

- `tool_name != Read` のため、`tool_input` の文字列（内容・置換の前後・パス）を改行で連結して、共通のパターン（`secrets.mjs`）で照合する。`cwd` 等のメタデータは照合しない
- `ghp_<20+ 文字>` にマッチ（直前が `=` のため、語の途中ではない）
- 語句は `Write のコンテンツに認証情報パターンを検出`

### Phase 4: Claude へ通知

- `additionalContext` で全マスクと未承認時の停止を案内する。通知だけで保管先を調べたり、保存・適用を行ったりしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | 有効な JSON（コンテンツ内シークレット検出 reason 含む） |
| 終了コード | 0 |

## 分岐の根拠

ファイルパス判定では引っかからない / コンテンツ判定で引っかかる二段検出の根拠。`Write` / `Edit` / `MultiEdit` / `NotebookEdit` で同様。`Read` ではコンテンツ検出はしない（既存ファイルの内容を hook 側で覗かないため）。

## 関連ケース

- `case-21_pretooluse_read_env_trigger.md`（ファイルパス側で trigger）
- `case-17_prompt_secret_pattern_trigger.md`（同パターンを UserPromptSubmit 側で検出）
