# scripts/

## 目的

調査台帳の作成、引用の取り出し、検索、確度の計算、報告書の生成、過去の台帳との照合を行う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [ledger.mjs](ledger.mjs) | 入口。操作は [ledger.md](../ledger.md) を参照 |
| [ledger/fields.mjs](ledger/fields.mjs) | notes の項目と形の検査 |
| [ledger/notes.mjs](ledger/notes.mjs) | notes の取り込み、書き換えの制限 |
| [ledger/capture.mjs](ledger/capture.mjs) | 原本からの引用の取り出し |
| [ledger/kinds.mjs](ledger/kinds.mjs) | 根拠の種類ごとの必須項目と、直接か間接かの判断 |
| [ledger/level.mjs](ledger/level.mjs) | 主張が頼っているものの一覧、反証の対象の固定、確度の計算 |
| [ledger/scan.mjs](ledger/scan.mjs) | 検索、ヒットの転記、仕分け |
| [ledger/recheck.mjs](ledger/recheck.mjs) | 記録した根拠と今の内容の照合 |
| [ledger/brief.mjs](ledger/brief.mjs) | 独立した担当への依頼書 |
| [ledger/names.mjs](ledger/names.mjs) | 外に出してはいけない名前の検出 |
| [ledger/report.mjs](ledger/report.mjs) | 報告書と対外回答の下書き |
| [ledger/words.mjs](ledger/words.mjs) | 出力と報告書の用語 |
| [ledger/files.mjs](ledger/files.mjs) | パスの検査、文字コードの判定、行の切り出し |
| [ledger/mask.mjs](ledger/mask.mjs) | 既知の形式の秘密値の伏せ字 |
| [ledger/git.mjs](ledger/git.mjs) | フック、filter、通信を止めた Git の参照 |
| [ledger/store.mjs](ledger/store.mjs) | 作業フォルダ、排他、保存 |

## 利用ルール

- 実行するのは `ledger.mjs` だけ。ほかは内部の部品で、直接呼ばない
- Node.js 22 以上で動く。追加のパッケージは要らない。Git の管理下では `git` を使う
- 書き込みは対象のルートの `.agent/.local/work/<ID>/` に限る
- 確度の規則を変えるときは、[confidence.md](../confidence.md) を先に直し、`store.mjs` の `RULES` を上げる。過去の台帳を開くと、規則が違うことが表示される
- 台帳の形を変えるときは `FORMAT` を上げ、`store.mjs` の `upgrades` に旧版からの変換を足す。過去の調査を読めなくしない
- 根拠の種類を足すときは `kinds.mjs` に定義し、表示を `brief.mjs` と `report.mjs`、説明を [ledger.md](../ledger.md) に足す

[プラグインの共通原則](../CLAUDE.md) も確認する。
