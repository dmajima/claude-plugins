# case-01 標準モード・初回レビュー（state.yaml なし・サブエージェント方式）

前回の state.yaml が存在しないブランチ差分を標準モードでレビューする初回ケース。チーム方式は見送り、観点ごとに独立した担当が評価する。並列実行できない場合は順次進める。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "このブランチをコードレビューして"（前回 state.yaml なし・10 ファイル未満かつ 1,000 行未満の変更） |
| モード | 対話（質問機能または会話で標準を選択） |

## 期待出力

初回 review_round=1 の状態と、差分・判定・指摘の一覧。

## 分岐の根拠

references/flow/flow.md Step 0-P-2「state.yaml なし → 初回レビューとして扱う。review_round: 1 で開始」、references/flow/mode-selection.md セクション 2（明示指定なし → 質問機能または会話 → 標準）、flow.md Step 3.5 のフォールバック条件（軽微変更）によりサブエージェント方式（Step 4）。

## 期待動作

- Step 0-P-1: git branch --show-current でブランチ名を確定する
- Step 0-P-2: `.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/` 配下に前回 state.yaml がないことを確認し、review_round: 1 で開始する
- Step 0-P-3: inputs フォルダなし + spec 引数なしのため、inputs-management.md セクション 4 のヒアリングフローを実行する（ユーザーが「仕様確認不要」と回答した場合はスキップ）
- Step 0: 質問機能または会話でモードを確認し、選択された標準モードを採用する
- Step 1: 比較ブランチを origin/develop → origin/main → origin/master の順で自動判定する（scope-detection.md セクション 1.2）
- Step 2: 差分ファイルとマーカーファイルから言語・FW を検出し（language-detection.md / C23）、適用観点プロファイル一覧を確定する。プロジェクト規約を読み込み project-rules-summary（最大 2,000 文字）を生成し、言語・FW 検出結果を適用規約サマリとして統合、末尾に U14 コード信頼性原則の注意喚起を含める（flow.md Step 4）
- Step 3: 必須トリオに加え、設計影響があれば architecture、UI 変更があれば frontend を動員判定する
- Step 3.5: チーム機能または独立した担当への委譲 採用条件に該当しないため、サブエージェント方式（Step 4）に分岐する
- Step 4: 選定した観点別スキルを 独立して起動する。並列化できる場合は並列、できない場合は担当を分けて順次実行する（ホストのスキル呼び出し機能・Independent 型）
- Step 5-6: 結果統合・重複排除を行い、Finding ID（CR-001 から）を一括採番する
- Step 7: レビュー結果を判定する（Critical / High が 1 件以上なら NG・再レビュー要）
- Step 8: references/template/output/review-summary.md 準拠の統合サマリを出力する（「6. 既存指摘の解消判定」は「該当なし（初回レビュー）」）
- Step 8.5: state.yaml と review-summary.md を `.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/{yyyyMMdd_HHmmss}/` に保存する

## 関連ケース

- case-02: 簡易モード（必須トリオのみ）
- case-03: 前回 state.yaml ありの再レビュー
