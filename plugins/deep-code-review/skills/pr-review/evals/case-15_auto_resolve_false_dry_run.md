# case-15 auto-resolve=false 指定時の dry-run（status 更新なし）

引数 `auto-resolve=false` を指定して再レビューを実行し、解消確認できたスレッドにも 明示承認された reply のみ模擬投稿して status を変更しないケース（省略時と同じ。`${SKILL_DIR}/references/comment-status-policy.md` セクション 0.1-0.2）。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "PR #123 をレビューして auto-resolve=false"（Azure DevOps、旧自著サマリーと既存自著スレッドあり・うち 1 件は解消済み。該当スレッドへの各返信の確定内容をユーザーが今回明示承認済み） |
| モード | 非対話 |

## 期待出力

変更候補のプレビュー。スレッドの状態更新は0件。

## 分岐の根拠

comment-status-policy.md セクション 0.1 に従い、`auto-resolve=false` では status を変更しない。返信も承認できない場合は投稿せず候補のみ報告する。

## 期待動作

- 解消確認できた自著スレッドへ解消候補 reply を投稿する（Pattern A の reply 文面で「status は未変更」の旨を明示）
- スレッドの status は active のまま変更しない（fixed / resolved への PATCH を実行しない）
- 旧自著サマリーの closed 化 PATCH も実行せず、対象 ID・未操作理由と推奨アクションのみを報告する（comment-posting.md 7.5.5.1）
- 完了報告（Step 8）に dry-run 状態であることを明示する（completion-checklist.md D-8）
- 未解消スレッド（Pattern C）の動作は既定時と同一（reply のみ・status 不変）

## 関連ケース

- case-12: スレッド空配列時の早期スキップ
- case-13: スコープ外了承処理（ack-scope-out）
