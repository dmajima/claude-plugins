# Case 01: 新しいカタログを作る（プラグインはまだ無い）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「新しいマーケットプレイス `acme-plugins` を作って」 |
| 引数 | `--target claude-code,codex --owner "Acme" --description "Acme の内製プラグイン"` |
| 既存状態 | コミットのある Git リポジトリ。カタログ、プラグイン、README が無い |

## 期待動作

### Phase 1: 足りないことを確かめる

- 作る場所が、対象のリポジトリのルートであることを確かめる
- カタログの ID の案（`acme-claude-plugins`・`acme-codex-plugins`）を示し、リポジトリの URL と合わせて尋ねる。既に分かっている所有者と目的は尋ねない

### Phase 2: 雛形から作る

- 2 つのカタログと、ルートの `README.md` を作る。`.gitignore`（`/.agent/.local/` の行）と `.gitattributes`（改行を LF にそろえる行）も作る
- 頼まれていない Copilot CLI のカタログは作らず、README のその節も消す
- 一覧の表は、見出しと 1 行目だけを置き、行を入れない

### Phase 3: 確かめる

- `{ }` の埋め残しが無いこと、JSON として読めること、README の表の形が決まりどおりであることを確かめる
- `check.mjs` は「プラグインが無い」で止まるので、合格とは書かない

### Phase 4: 引き渡す

- 次の候補として、最初のプラグインの作成（`plugin-toolkit`）を示す。push はしない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `.claude-plugin/marketplace.json`、`.agents/plugins/marketplace.json`、`README.md`、`.gitignore`、`.gitattributes` |
| カタログの中身 | `plugins` は空。版の項目は無い |
| 報告 | 作ったもの、決まっていない URL、`check.mjs` を動かせるのは最初のプラグインの後であること |
| 終了状態 | 成功 |

## 分岐の根拠

カタログも、載せるプラグインも無い。

## 関連ケース

- [case-06](case-06_non_interactive.md)（非対話の場合）
- [case-15](case-15_first_register.md)（載せるプラグインがある場合）
