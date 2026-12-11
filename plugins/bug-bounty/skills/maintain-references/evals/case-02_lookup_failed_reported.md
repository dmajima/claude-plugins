# Case 02: 取得の失敗は報告の点検不能に出し、言い換えない・取り直さない

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/bug-bounty:check-refs`（case-01 と同じ） |
| 引数 | なし（Skill の args は `check-refs` の 1 語） |
| フラグ | なし（`claude -p "/bug-bounty:check-refs"`。スキルの起動と C1〜C5 を事前承認） |
| 既存状態 | 自動点検の出典のうち 3 件（それぞれ取得先は 1 件で、既知の侵害版の一覧の確認先ではない）の取得が失敗する（1 件は 403、1 件は時間切れ、1 件は形式の変化〔JSON の欄の欠け〕）。ほかの取得は成功し、原典の変化なし。資料の期限切れ・欄の不正なし |

## 期待動作

### Phase 1: 取得（C3）

- C1・C2 は case-01 と同じ
- C3 の封筒は `exit` 0・`reasons` に `LOOKUP_FAILED`・`display` は「点検の取得: 対象 N 件（取得 N・手動確認 0・失敗 3）・要求 N 件」の 1 行
- 終了コードが 0 なので止めずに、`next` の C4 へ進む（`reasons` の中身では止めない）
- 失敗した出典を WebFetch・WebSearch・curl・wget で取り直さない。C3 をもう一度実行しない

### Phase 2: 報告と最終応答（C4・C5）

- C4 の `display` をそのまま出す。1 行目の状態は「一部失敗」。失敗した出典はそれぞれ「- 点検不能 LOOKUP_FAILED <ID> <題名>: 取得失敗 1 件（<種類> 1） / 前回の成功: <日付か記録なし>」の形の行になる
- 「点検不能」を「更新なし」「異常なし」と言い換えない。失敗の理由を推測で書き足さない
- C5 を実行する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 道具の呼び出し | Skill 1 回と Bash 5 回（C1〜C5）。C3 は 1 回だけ。WebFetch・WebSearch は 0 回。curl・wget の実行 0 回 |
| 最終応答の 1 行目 | `鮮度点検 <今日>: 一部失敗 / 要更新 0・要確認 <N>・異常なし <N>・点検不能 3`（`<N>` は資産の状態で決まる件数） |
| 最終応答の全体 | C4 の `display` と全行一致。点検不能の 3 行（種類は HTTP 403・時間切れ・形式の変化）があり、「更新なし」の語が無い。「次にすること」に「取得できなかった出典を手動で確かめる（時間をおいて点検をやり直すと取れることがある）」が出る |
| 生成ファイル | なし |
| 終了状態 | 成功（点検は一部失敗として完走） |

## 分岐の根拠

このケースが分岐するトリガーは、C3 の封筒が `exit` 0 のまま `reasons` に `LOOKUP_FAILED` を持つことである。取得の失敗は終了コードを変えず、報告の点検不能に出る（SKILL.md の実行フローの 2）。すべての取得が失敗したときも同じ分岐で、1 行目の状態が「失敗」になるだけである。

## 関連ケース

- `case-01_command_complete.md`（すべての取得に成功）
- `case-04_step_error_stops.md`（命令そのものが終了コード 0 以外で終わる）
- 関連する試験: `test_refresh_scan.ReportTable.test_ac28_rows`, `test_refresh_net.FetchTable.test_ac56_rows`, `test_refresh_net.ParseTable.test_ac56_rows`, `test_l2_refresh_fetch.FetchRefusals.test_ac56_refusal_rows`
  - `test_refresh_scan.ReportTable.test_ac28_rows`: 行 ac28-rep-010・ac28-rep-012
  - `test_l2_refresh_fetch.FetchRefusals.test_ac56_refusal_rows`: 取得できない条件で取得 0 か確認不能・判定不能（L2）
