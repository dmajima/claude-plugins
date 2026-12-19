# case-36 Pattern D 内部の防御的分岐（head_sha 不一致 / マッピング欠落 / 既解消スキップ）（P24）

スコープ外了承（Pattern D）の実行中に、force-push による head_sha 不一致（Step 1.4）・マッピング欠落の H2 見出しフォールバック（Step 1.5）・既解消スレッドのスキップ（Step 1.6）の 3 防御分岐が同時に発生するケース。正常系の case-13 では通らない Pattern D 内部の防御ロジックを検証する。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "CR-002 と CR-005 はスコープ外として了承、スレッド閉じて"（Azure DevOps、`ack-scope-out=CR-002,CR-005 auto-resolve=true` 相当で起動） |
| モード | 対話 |
| PR / マッピング状態 | PR が force-push で head_sha が書き換わっている。`finding-thread-map.json` は存在するが CR-005 のマッピングが欠落。CR-002 は既に `wontFix` 済み |

## 期待出力

SHA 不一致・対応情報不足・解消済みによる見送り理由と件数。

## 分岐の根拠

skills/pr-review/references/scope-out-pattern-d.md セクション2（`ack-scope-out=` 受領時は Step 1〜8 をスキップし本フローのみ実行）・Step 1.4（head_sha 整合性チェック）・Step 1.5（マッピング欠落フォールバック）・Step 1.6（既解消スレッドのスキップ判定）、references/comment-posting.md セクション7.0.1（インライン本文の H2 見出し形式）、skill-rules-matrix.md P23 / P24 / P25 / P26 / P27。

## 期待動作

- 起動: ユーザーが対話で「スコープ外として了承」と指示 → 通常レビューフロー（Step 1〜8）をスキップして Pattern D フローのみ実行する（scope-out-pattern-d.md セクション2）
- Step 1: `finding-thread-map.json` から CR-002 / CR-005 の thread_id 解決を試みる
- Step 1.4 で保存済みの完全な head SHA と現行 SHA の不一致を検出し、旧 ID による返信・状態変更を停止する。続行指示だけで解除しない
- Step 1.5 で現在の全スレッドを取得し、CR-005 の H2 見出しを検索する。候補を見つけても投稿者・本文・対象差分・対応表を照合できるまでは未確認とする
- Step 1.6 で CR-002 が既に `wontFix` であることを確認し、重複返信を見送る。CR-005 は active だが識別情報が不足している
- Step 3〜4 では書き込まない。現行差分から新しい対応表を確認し、操作と対象を再承認するまで保留する
- Step 5〜6 で行スレッドの残件と、処理 0 件、スキップ 1 件、未確認 1 件を報告する（P26 / P27）
- （以下は検出してはならない誤り）
    - head_sha 不一致を無視して file:line 基準の処理を続行する（Step 1.4 違反）
    - マッピング欠落の CR-005 を H2 見出しフォールバックで探索せず即エラー終了する（Step 1.5 違反）
    - 既に wontFix 済みの CR-002 に重複 reply を投稿する（Step 1.6 違反・スレッドノイズ）

## 関連ケース

- case-13: スコープ外了承処理の正常系（マッピング解決成功・head_sha 一致）
- case-14: 修正完了確認処理（ack-fixed / Pattern E）
