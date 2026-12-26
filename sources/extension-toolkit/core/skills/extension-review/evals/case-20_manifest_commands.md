# Case 20: コマンドの置き場が、manifest に書かれている（旧構成）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-tool` のコマンドをレビュー」 |
| 引数 | `old-tool` |
| フラグ | なし |
| 既存状態 | 旧構成。`.claude-plugin/plugin.json` の `commands` が `./adapters/claude-commands/` を指す。その中のコマンドは 1 つで、本文で引数を使うのに `argument-hint` が無い。`commands/` は無い |

## 期待動作

### Phase 1: 置き場を見つける

manifest が指すディレクトリの Markdown を、コマンドとして数える。

### Phase 2: 評価する

引数を使っているのに `argument-hint` が無いことを、High（CMD-2-4）として指摘する。既定の `commands/` が無いことは指摘しない。新構成の置き場へ移すことも求めない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| `counts` の `commands` | 1 |
| 指摘 | High 1 件（`argument-hint` が無い）。ファイルを示す |
| 終了状態 | 完了 |

## 分岐の根拠

旧構成で、`commands` の場所が manifest に書かれている。

## 関連ケース

- [case-07](case-07_command_review.md)（新構成のコマンド）
- [case-22](case-22_no_argument_command.md)（引数を使わない場合）
