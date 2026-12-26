# Case 06: 非対話で、新しいカタログを作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「新しいマーケットプレイスを作って」 |
| 引数 | `--non-interactive --name acme --owner "Acme" --description "Acme の内製プラグイン" --target-path . --target claude-code` |
| 既存状態 | コミットのある Git リポジトリ。カタログも README も無い |

## 期待動作

### Phase 1: 指定を確かめる

- `--name`・`--owner`・`--description`・`--target-path`・`--target` がそろっている
- 作る場所が Git のルートで、ホームや OS のフォルダでない

### Phase 2: 作る

- 尋ねずに、`acme-claude-plugins` のカタログ、README、`.gitignore`、`.gitattributes` を作る
- リポジトリの URL は指定に無いので「未定」と書く。推測で埋めない

### 指定が足りない場合

- 1 つでも欠けていれば、何も作らずに、欠けている指定と、指定し直す例を示して終了コード 1 で止まる

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `.claude-plugin/marketplace.json`、`README.md`、`.gitignore`、`.gitattributes` |
| 質問 | 0 回 |
| 報告 | 作ったもの、未定の URL、確かめていないこと |
| 終了状態 | 成功。指定が足りなければ失敗（何も変えない） |

## 分岐の根拠

`--non-interactive` があり、要る指定がそろっている。

## 関連ケース

- [case-01](case-01_new_marketplace.md)（対話の場合）
