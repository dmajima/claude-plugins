# case-32 P26/P27 残存 active インラインスレッドの確認と完了報告記載（残 2 件 vs 全解消の対比）

再レビューで Pattern C に分類された 2 件が status=active のまま残るとき、Step 7.5 完了前チェックで active なインラインスレッド数を確認し（P26）、Step 8 完了報告に各スレッドの thread_id / file:line / 推奨アクションを明記する（P27）分岐を検証する。未解決の行スレッドが 0 件の場合との対比も明示する。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "PR #123 をレビューして"（Azure DevOps、旧サマリーなし、既存自著インラインスレッド 2 件・いずれも再レビューで未解消と判定＝Pattern C・意図的に status=active 維持。auto-resolve 引数なし＝既定） |
| モード | 非対話 |

## 期待出力

残存 active スレッド数と確認対象の一覧。

## 分岐の根拠

`${SKILL_DIR}/references/checklist.md` P26「完了時に PR の active なインラインスレッド一覧を取得し、残件数を確認している」/ P27「残スレッドがある場合は thread_id / file:line / 推奨アクションを完了報告に含めている」（SSOT: `${PACKAGE_DIR}/references/skill-rules-matrix.md` P26/P27）+ `${SKILL_DIR}/references/completion-checklist.md` B-1.7（詳細は同ディレクトリ `completion-checklist-execution.md` B-1.7-1〜B-1.7-6）。Pattern C が active スレッドを残す（case-17）ことを前提に、その残件を完了フェーズで検証・報告する側の分岐。

## 期待動作

- Step 7.5（完了前チェックリスト）で PR の active なインラインスレッド一覧を取得し、残件数（= 2 件）を確認する（P26 / completion-checklist-execution.md B-1.7-1）
- active なインラインスレッドが残るため未解決 0 件と報告しない（B-1.7-2）
- Step 8 完了報告に、残る 2 件それぞれの thread_id / file:line / Finding ID 推定 / 推定適用パターン（C）を一覧で含める（P27 / B-1.7-3）
- 各残スレッドへの推奨アクション（コード修正・ack-fixed 指示・ack-scope-out 指示・手動 resolve）をユーザーに提示する（P27 / B-1.7-4）
- 旧サマリーがなく状態変更も無効のため、既存の状態は変更しない。承認されたサマリーを全体宛に新規投稿した場合はその ID と投稿結果を確認する（B-1.7-5 / B-1.7-6）
- 対比として、最新の全ページを確認して行スレッドがすべて解消済みの場合のみ未解決 0 件と報告する。Pattern A の候補を解消済みと数えない

## 関連ケース

- case-17: Pattern C 未解消スレッドへの再観察 reply（本ケースで残る active スレッドを生む前提の分岐）
- case-16: Pattern A 解消候補の報告（確認済みの解消と候補を区別）
- case-31: P13 系統別分類と保守的除外（設計・仕様系の未解決維持が active スレッドを残す分岐）
