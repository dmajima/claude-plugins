# deep-code-review/scripts の案内

## 目的

ローカルレビューと PR 用作業ツリーの管理を行う。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [_shared/work/guide.md](_shared/work/guide.md) | 作業 ID と進捗の手順。生成のときに入る、プラグインの間で共有のスクリプト |
| [local-review.mjs](local-review.mjs) | ローカルレビュー結果の集計 |
| [progress-anchor.mjs](progress-anchor.mjs) | 新旧の進捗、基準、成果物の照合 |
| [comments/check-author.mjs](comments/check-author.mjs) | コメント投稿者の照合 |
| [comments/escape-references.mjs](comments/escape-references.mjs) | コメント内の参照表記のエスケープ |
| [comments/redact.sh](comments/redact.sh) | コメント内の秘匿情報のマスキング |
| [fetch/pin.mjs](fetch/pin.mjs) | 許可ホスト・全解決先の判定と接続先固定 |
| [fetch/safe_fetch.sh](fetch/safe_fetch.sh) | 許可済みの外部資料の取得 |
| [scope/document.mjs](scope/document.mjs) | リポジトリ内の資料パスの検証 |
| [scope/select-base.sh](scope/select-base.sh) | レビュー対象の差分基準の選択 |
| [validation/validate-output.mjs](validation/validate-output.mjs) | レビュー結果の形式検証 |
| [worktree/list.sh](worktree/list.sh) | 作業ツリーの一覧 |
| [worktree/review-tree.mjs](worktree/review-tree.mjs) | 作業ツリーの所有権・実行条件の検証と整理前の一覧・照合値の表示。共有のスクリプトの検査を使うので、配布物の中で動かす |
| [worktree/setup.sh](worktree/setup.sh) | 作業ツリーの準備 |
| [worktree/teardown.sh](worktree/teardown.sh) | 確認済み作業ツリーの整理 |
| [worktree/tree-contents.mjs](worktree/tree-contents.mjs) | 作業ツリーの中身を調べ、確かめたファイルだけを消す部品。リンクの先には触れない |

## 利用ルール

同じ作業 ID と基準を確認する。外部接続と削除は対象ごとに許可を確認する。 [プラグインの共通原則](../references/CLAUDE.md) を確認する。
