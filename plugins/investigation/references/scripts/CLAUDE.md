# scripts/

## 目的

調査台帳の作成、引用の取り出し、検索、確度の計算、報告書の生成、過去の台帳との照合を行う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [ledger.mjs](ledger.mjs) | 入口。操作は [ledger.md](../ledger.md) を参照 |
| [ledger/notes.mjs](ledger/notes.mjs) | 追記の検査、引用の取り出し、取り込み |
| [ledger/level.mjs](ledger/level.mjs) | 主張と問いの確度の計算 |
| [ledger/scan.mjs](ledger/scan.mjs) | 検索、ヒットの転記、仕分け |
| [ledger/recheck.mjs](ledger/recheck.mjs) | 記録した根拠と今の内容の照合 |
| [ledger/brief.mjs](ledger/brief.mjs) | 独立した担当への依頼書 |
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
- 確度の規則を変えるときは、[confidence.md](../confidence.md) を先に直し、`store.mjs` の `RULES` を上げる。台帳の形を変えるときは `FORMAT` を上げる

[プラグインの共通原則](../CLAUDE.md) も確認する。
