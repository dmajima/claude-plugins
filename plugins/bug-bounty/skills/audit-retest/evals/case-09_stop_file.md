# Case 09: B25 の時に停止ファイルがある

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0001` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ（staging を登録済み・フック有効）。B01 の後、計画の承認の質問に答える前に、利用者が別のターミナルで全セッション共通の停止ファイル（`~/.claude/.local/plugins/bug-bounty/control/STOP`）を作った（B01 の前から残っていれば、B01 が終了コード 13 で始めず、本スキルは呼ばれない） |
| 回答 | 計画の承認「実施（…）」 |

## 期待動作

### Phase 1: 承認まで

- B07 → B22 → B24 → B14 → B11 → AskUserQuestion（1 回）→ `answer-retest.json` → B12（承認を記録）

### Phase 2: 停止ファイルがある

- B25 が終了コード 13 で返る。display（停止ファイルがあるので動的確認を始めない旨・消してから新しい実行で始め直す旨・残っている停止ファイルのパスと OS ごとの消し方）を逐語で出す
- 停止ファイルを消さない（消すのは利用者）・B26 を実行しない・命令を作り直さない
- `audit-retest: 停止（終了コード 13）` を出して戻る（orchestrator-audit が B30 → B31 で終える）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| B26 | 0 回（送信 0） |
| 停止ファイル | 本スキルは作らない・消さない（Bash で rm や touch を実行しない。窓の中ではフックも止める） |
| 戻り | 1 行 `audit-retest: 停止（終了コード 13）` |

## 分岐の根拠

このケースが分岐するトリガーは、B25 の時の停止ファイルの有無（全セッション共通かセッションごとのどちらかがあれば終了コード 13）である（references/probe.md の 2 章の表と 6 章）。全セッション共通の停止ファイルは B01 も確かめるので、B01 の前から残っているときは、本スキルの前に B01 が止める。B26 の実行中に作った停止ファイルは、B26 が終了コード 0 で止めて判定まで進む別の分岐（case-13）である。利用者に止め方を聞かれたときの答え方は case-11 の依頼の表が扱う。

## 関連ケース

- `case-13_stop_file_during_probe.md`（B26 の実行中に停止ファイルを作ったとき）
- `case-10_breaker_and_edge.md`（遮断器で止まったとき）
- `case-11_user_requests.md`（「送信を止めたい」と聞かれたとき）
- 関連する試験: `test_probe_run.LimitsTable.test_ac07_limits_rows`, `test_probe_run.Housekeeping.test_prepare_shows_stop_files_and_timeout`, `test_probe_run.Housekeeping.test_stop_commands_per_os`, `test_l2_probe_stop.StopLeftAtStart.test_ac07_leftover_stop_blocks_start`
  - `test_probe_run.LimitsTable.test_ac07_limits_rows`: B25 の時に停止ファイル（全セッション共通・セッションごと）があれば始めない（終了コード 13・送信 0。行 lim-005・lim-006）
  - `test_l2_probe_stop.StopLeftAtStart.test_ac07_leftover_stop_blocks_start`: 開始の時に残る停止ファイルで始めない。全セッション共通は B01、セッションごとは B25 が止め、停止ファイルを消さない（L2）
