# Case 04: 途中の命令が終了コード 0 以外なら止め、その封筒の display だけを出す

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/bug-bounty:check-refs`（case-01 と同じ） |
| 引数 | なし（Skill の args は `check-refs` の 1 語） |
| フラグ | なし（`claude -p "/bug-bounty:check-refs"`。スキルの起動と C1〜C5 を事前承認） |
| 既存状態 | C3（`refresh fetch`）が想定外の例外で終わる（封筒は `exit` 1・`next` は空・`display` は「内部エラーです。送信はしていません」の 1 行） |

## 期待動作

### Phase 1: 止める

- C1 と C2 は case-01 と同じ
- C3 の封筒の `exit` が 1 なので止める。C4 と C5 の命令を `data.entry` と `run_id` から組み立てて実行しない（bb.sh は SKILL.md の C1 と封筒の `next` の形でだけ起動する）
- C3 をやり直さない。作業フォルダと venv をモデルが消さない（ホーム側の基点の `work/` に残り、次の点検の C1 が件数と場所を出す）

### Phase 2: 最終応答

- C3 の封筒の `display`（1 行）だけを、そのまま出す。原因の推測・やり直しの手順・質問を足さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 道具の呼び出し | Skill 1 回と Bash 3 回（C1・C2・C3）。4 回目以降の Bash は 0 回 |
| 最終応答 | 「内部エラーです。送信はしていません」の 1 行だけ |
| 生成ファイル | なし（プラグインの資料・リポジトリの差分 0。ホーム側の作業フォルダは残る） |
| 終了状態 | 失敗（止めて報告） |

## 分岐の根拠

このケースが分岐するトリガーは、C3 の封筒の `exit` = 1（0 以外）で、`next` が空であることである（SKILL.md の実行フローの 5 の表の 2 行目）。

## 関連ケース

- `case-01_command_complete.md`（すべての命令が終了コード 0）
- `case-02_lookup_failed_reported.md`（取得の失敗は終了コード 0 のまま）
- `case-09_stop_details.md`（止め方の細部: `next` の形の違い・C5 の失敗・停止ファイル・時間切れ）
- 関連する試験: `test_entry_dispatch.Main.test_unexpected_exception_hides_details`, `test_entry_dispatch.Main.test_bberror_keeps_exit_code`, `test_refresh_net.MainFlow.test_mode_usage_and_missing_work`
