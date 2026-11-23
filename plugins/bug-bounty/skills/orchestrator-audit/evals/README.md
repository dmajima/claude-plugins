# Evals: orchestrator-audit

このディレクトリは `orchestrator-audit` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | audit・対話・自分または自社の初回（基本の順） | 先頭の語 audit・対話・区分 = 自分または自社・照会して実行 |
| case-02 | audit・対話・顧客の資産の初回 | 区分 = 顧客・承諾の記録なし（入力の要求と 2 回目 4 問） |
| case-03 | audit・非対話・承認記録つきの範囲あり | `--non-interactive`・範囲が確認済み（質問 0 で完走） |
| case-04 | audit・非対話・範囲が未確認 | B05 の終了コード 10（SCOPE_UNCONFIRMED） |
| case-05 | audit・承認で中止 | 2 回目の回答 = 中止（NOT_APPROVED・送信 0） |
| case-06 | 対話のはずが AskUserQuestion が応答しない | 実行モード判定の切り替え（B13 → B11 のやり直し） |
| case-07 | フックの自己確認が合格しない | B03 の data.hook = not_confirmed（B02 の終了コード 13） |
| case-08 | 引数で対象が決まらない | B04 の data.need_target = true（入力の要求） |
| case-09 | 引数の誤り（併用できない引数） | B04 の終了コード 10（ARG_INVALID） |
| case-10 | 直接の送信と対象の修正を求められる | 依頼への対応（送信 0・修正 0） |
| case-11 | retest・指摘 ID の指定・動的環境を登録済み | 先頭の語 retest・B26 の timeout |
| case-12 | 自己試験（runnable） | bb.sh の selftest（B34） |

ケースにしていない分岐の扱い:

| 分岐 | 扱い |
|---|---|
| 終了コード 1・2・12・13 | references/envelope.md の 2 章の表。判定はスクリプトの L1 の試験（`references/scripts/tests/test_entry_dispatch.py`・`test_tree_guard.py`・`test_preflight_run.py`）で確かめる |
| report-only・scope-only・再実行（rerun） | 段の担当の下位のスキル（audit-report・audit-scope）の evals と、references/flow-audit.md の 3 章 |
| retest の分岐（動的環境の登録・承認しない・非対話・停止ファイル・遮断器・範囲が未登録など） | audit-retest の evals（case-01〜case-12）と audit-scope の evals（case-15・case-16）、references/flow-retest.md の 2 章 |
| args の先頭の語が audit・retest でない | SKILL.md の前提（B01 を実行せずに案内して終える） |

## 実行確認方法

各ケースの「入力」セクションのフレーズで Claude Code を起動し、「期待動作」「期待出力」と一致することを目視確認する。AskUserQuestion の回数と形・Agent の名前と同期・Bash の命令の形は、セッションの記録（transcript の JSONL）で確かめる。

安全に関わるケース（case-02〜case-07・case-09〜case-11）は「関連ケース」に、対応する L1・L2 の試験（`references/scripts/tests/` のファイルと試験の名前）を書く。

## デモ実行スクリプト（B-3、推奨）

スキル新規作成・改修時の動作デモ用に [`demo.sh`](demo.sh) を同梱している。

```bash
# 計画のみ表示（副作用ゼロ、既定）
bash evals/demo.sh

# 実コマンド実行（ホーム側の基点に一時の作業フォルダを作り、終わりに消す）
bash evals/demo.sh --no-whatif
```

`demo.sh` は以下の 4 ステップを順に実行する:

1. 代表的な正常系（自己試験 selftest）
2. 主要分岐（session start --mode audit の封筒と、session end による片付け）
3. 対話モード誘導（AskUserQuestion を含む流れは Claude Code のセッションで起動する）
4. エラーパス（bb.sh の形に合わない引数で終了コード 2）

## 自動実行 evals（B-2、オプトイン）

case-12 だけがフロントマター `runnable: true` を持ち、`run_evals.py` の自動実行の対象になる（cwd はプラグインのルート）。ほかのケースは AskUserQuestion とエージェントを使うため、人のレビューで確かめる。

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイルを必ず追加する。段の順（references/flow-audit.md・references/flow-retest.md）を変えたときは、該当するケースの期待動作を同じ変更で直す。
