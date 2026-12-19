# case-04 mode=quick 指定時の簡易レビュー

引数 mode=quick を指定して簡易モードでレビューするケース。code-review への委譲時に必須トリオ 3 観点のみが動員される。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "PR #123 をレビューして mode=quick" |
| モード | 対話 |

## 期待出力

簡易モードを明記した差分評価と省略した観点。

## 分岐の根拠

SKILL.md 実行モード判定「mode=standard（既定）/ quick（レビューモード）」。code-review 側は references/flow/mode-selection.md セクション 2.1「ユーザーが明示的にモード指定した場合はそのモードで即実行し 質問機能または会話 はスキップ」+ references/flow/flow.md Step 3（簡易モードの動員表）。

## 期待動作

- mode=quick を解析し、モード確認の 質問機能または会話 を呼び出さない
- Step 6: code-review への委譲 args に mode=quick を含める
- code-review は必須トリオ（code-review-implementation / code-review-testing / code-review-security）のみを独立して起動する。可能なら並列で実行する
- code-review-architecture / code-review-frontend は起動しない
- チーム方式（Step 4-T）は採用せず、観点別に独立した担当へ委譲する（簡易モードはフォールバック条件。code-review references/flow/flow.md Step 3.5）
- 統合サマリの集計セクションに「レビューモード: 簡易」と明記する
- PR コメント候補（インライン + サマリースレッド）は標準モードと同じく準備し、操作ごとの明示承認後だけ投稿する

## 関連ケース

- case-01: 標準モードの正常系
