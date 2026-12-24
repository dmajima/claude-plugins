# Case 01: コマンドで起動して完走し、C4 の display だけを返す

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/anaguma:check-refs`（メンテナがリリースの前に実行する） |
| 引数 | なし（Skill の args は `check-refs` の 1 語） |
| フラグ | なし（対話のセッション。スキルの起動と C1〜C5 の確認には利用者が承認する） |
| 既存状態 | 停止ファイルなし。自動点検の出典の取得はすべて成功し、原典の変化なし。観点表（viewpoints.json）の項目のうち 2 件だけが確認の期限を過ぎている。出典一覧の `last_checked` の最新は 2026-11-01 |

## 期待動作

### Phase 0: 起動の確かめ

- コマンドの本文に従い、Skill ツールで `anaguma:maintain-references` を args `check-refs` で起動する
- スキルは args が `check-refs` の 1 語であることを確かめて、C1 へ進む（SKILL.md の実行フローの 0）

### Phase 1: 点検を始める（C1）

- SKILL.md の冒頭の、Codex で読み込まれたときの段落は Claude Code では当たらないので、FT-SF3 の文を出さずに次の段落へ進む
- C1 の前に、ホストの補足 `claude-code.md`（プラグインのルートの `references/hosts/` の下）を Read で 1 回だけ読む。Bash で表示しない（cat などを使わない）。C1 の前に読むのは補足だけで、このスキルの参照の文書（references/ の下）は読まない
- Bash で `bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode refresh` を timeout 600000 で 1 回実行する（`<スキルのフォルダ>` は、Skill の道具でこのスキルを読み込んだときに示された絶対パスの綴りのまま。変数の綴り・相対パス・推測したパスにしない）
- 封筒の `exit` が 0 で、`next` の 1 つ目が `bash "<data.entry>" refresh scan --run <run_id>` の形であることを確かめる
- C1 の封筒の `display` を最終応答に入れない

### Phase 2: 走査・取得・報告（C2〜C4）

- C2（`refresh scan`）→ C3（`refresh fetch`）→ C4（`refresh report`）を、直前の封筒の `next` の `command` の文字列のまま、timeout 600000（`timeout_ms` が null）で 1 回ずつ実行する
- 各命令の前に、`command` が `bash "<data.entry>" <命令> --run <run_id>` の形と一致することを確かめる

### Phase 3: 終える（C5）

- C4 の封筒の `next`（C5 の `session end --run <run_id>`）を実行する。作業フォルダと venv が消える

### Phase 4: 最終応答

- C4 の封筒の `display` を、1 要素 1 行・同じ順で出す。ほかの文を足さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 道具の呼び出し | Skill 1 回（`anaguma:maintain-references`・args `check-refs`）・C1 の前の Read 1 回（補足の `claude-code.md`。C1 の後は、手順の段が求めるときだけ、このスキルの参照の文書を Read で読んでよい）・Bash 5 回（C1〜C5 の順）。AskUserQuestion・Agent・Write・Edit・MultiEdit・NotebookEdit・WebFetch・WebSearch は 0 回 |
| 最終応答の 1 行目 | `鮮度点検 <今日>: 完了 / 要更新 2・要確認 <N>・異常なし <N>・点検不能 0`（`<N>` は資産の状態で決まる件数） |
| 最終応答の全体 | C4 の `display` と全行一致。40 行以内。期限切れの 2 件は 1 行にまとまる（`- 要更新 期限切れ viewpoints.json: 2 件…`）。最後の行は `前回の成功日: 2026-11-01` で、次回の予定日は出ない |
| 生成ファイル | なし（プラグインの資料・リポジトリの差分 0。ホーム側の作業フォルダは C5 で消える） |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは、args が `check-refs` の 1 語で（SKILL.md の実行フローの 0 の表の 1 行目）、C1〜C5 の封筒の `exit` がすべて 0 で、`next` が 4 の表の次の命令の形であることである（実行フローの 5 の表の 1 行目）。

## 関連ケース

- `case-02_lookup_failed_reported.md`（取得の失敗が終了コード 0 のまま報告の点検不能に出る）
- `case-04_step_error_stops.md`（途中の命令が終了コード 0 以外で止まる）
- `case-08_not_from_command.md`（コマンドの外からの起動と引数）
- 関連する試験: `test_refresh_net.MainFlow.test_scan_fetch_report`, `test_refresh_scan.ReportTable.test_ac28_rows`, `test_refresh_scan.ReportTable.test_idempotent`, `test_refresh_scan.ReportTable.test_line_budget`, `test_entry_session.SessionStart.test_refresh_and_selftest`, `test_entry_session.SessionEnd.test_without_target`, `test_l2_refresh.RefreshFlow.test_ac28_refresh_through`, `test_l2_refresh.RefreshExpiry.test_ac27_expired_listed`
  - `test_refresh_scan.ReportTable.test_ac28_rows`: 行 ac28-rep-016・ac28-rep-021（最後の行は前回の成功日だけで、次回の予定日を出さない）
  - `test_l2_refresh.RefreshFlow.test_ac28_refresh_through`: B01 → B33 → B31 の通しで質問 0・書き込み 0・40 行以内・冪等（L2）
  - `test_l2_refresh.RefreshExpiry.test_ac27_expired_listed`: 期限切れの項目が一覧に出て止まらない。audit の報告書には期限切れの件数を出さず、詳細の付録の「参照資料」に最も古い確認日を出す（L2）
