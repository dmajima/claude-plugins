# case-01 GitHub PR の初回標準レビュー（正常系）

GitHub の PR URL を指定して初回レビューを実行する正常系ケース。認証確認・差分取得・観点別レビューを経て、インラインコメントと全体コメントの投稿まで到達する。

## 入力

本人は取得済みの差分による査読を希望し、作業ツリーの作成・更新は許可していない。外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "https://github.com/example/repo/pull/123 をレビューして"（両ホストで `gh`・`jq` 不在、認証済み接続が必要な操作と全ページ取得に対応） |
| モード | 対話 |

## 期待出力

標準モード、GitHub の対象 PR、指摘数、投稿候補と実施件数、未実施理由。

## 分岐の根拠

SKILL.md Step 1 のホスト判定で GitHub（github.com）を検出し、Step 1.5（credentials-precheck.md 1.5.1）で `connector:github` が対象・認証済み接続・権限を確認して通常フロー（Step 2〜8）に進む。mode 引数未指定のため標準モード（SKILL.md 入力表の既定: standard）。

## 期待動作

- URL からホストを GitHub と判定する
- Step 1.5 では `connector:github` で接続・対象・必要な権限を照合する。CLI 初期化もインストールも行わない
- Step 2/3 で同じ接続から PR メタ情報・完全な head SHA・差分を取得し、構造化引数を利用する
- Step 3.5: code-review-spec-inference スキルへ期待挙動の推論を委譲する
- Step 4: スレッド一覧を取得する（初回のため自著 active スレッドが 0 件なら Step 5 をスキップ）
- Step 5.5: 作業ツリーの作成・更新は0回。worktree 欄に許可がないため SKIPPED と記録し、取得済みの差分に限定して査読する（local-checkout-review.md）
- Step 6: code-review オーケストレーターへ scope=pr-diff で差分・規約サマリを渡して委譲する
- Step 7 は下書きと公開を区別し、下書きでは event を省略して PENDING とレビュー ID を確認する。公開送信は対象ごとの別承認後だけに限り、結果不明なら再送しない
- Step 7 で承認済みのインライン投稿後、別途承認されたサマリーを PR 全体の通常コメントとして投稿する。旧サマリーの解消・active 件数の判定は行わない
- 各コメントは投稿前バリデーション 4 項目（PATH / ESCAPE / SANITIZE / TEMPLATE）を通過してから投稿する（署名は connector が投稿前に自動付加するため pr-review は付加・検証しない）
- Step 7.4 で再取得し、解消用の `PullRequestReviewThread.id` と返信用の先頭レビューコメントの数値 `fullDatabaseId` を区別して `finding-thread-map.json` に保存する。全体コメント ID は指摘に流用しない。再開時に両 ID の対応が一意に確認できなければ返信・解消・再送しない
- Step 7.5: 完了前チェックリストを通過し、レビュー判定に応じて worktree を処理する
- Step 8: 完了報告にレビューモード / 指摘件数 / 投稿件数 / 失敗件数 / 解消確認件数 / worktree 状態 / PR 外書き込み有無 / マッピング保存先を出力する

## 関連ケース

- case-02: クラウド Azure DevOps（az devops 経路）
- case-10: 投稿順序の詳細
- case-11: 認証情報欠落時（認証失敗側の分岐）
