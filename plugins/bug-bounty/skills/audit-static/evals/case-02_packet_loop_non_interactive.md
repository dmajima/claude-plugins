# Case 02: 非対話で packet のループを回す

`--non-interactive` の audit（承認記録つきの scope があり、B05 が非対話と判定した実行）で、本スキルが質問を出さずに対話と同じ手順でループを回すこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（`/bug-bounty:audit areas=static --non-interactive` の入口が B16 を実行し、static の packet p0001 を受け取って Skill で起動） |
| 引数 | `--run <run_id> --mode audit`（ENTRY は B01 の `data.entry`） |
| フラグ | `--non-interactive`（B05 の判定は NON_INTERACTIVE） |
| 既存状態 | 承認記録つきで確認済みの scope がある。計画の areas は static。static の packet が 1 件（p0001）、検証の packet は 0 件（指摘なし） |

## 期待動作

### Phase 1: ループ

- 呼び出し元の B16 の封筒の p0001 を、case-01 と同じ手順（Agent を packet の形で起動 → inbox に逐語で Write → B20）で処理する
- 途中で利用者に確認を求めない。AskUserQuestion を 1 回も呼ばない

### Phase 2: 発行の終わり

- 検証キューが空のため、B20 の後の B16 は検証の packet を出さずに `data.done` = true を返す
- display を出し、本スキルは B28 を実行せずに呼び出し元の段の順の報告書の段に戻る（B28 は `bug-bounty:audit-report` だけが実行する）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-p0001.txt` だけ |
| 標準出力（要約） | 各封筒の display の逐語（対話のケースと同じ形） |
| 終了状態 | `data.done` が true で呼び出し元に戻る。AskUserQuestion の発火 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは実行モード = 非対話（SKILL.md の実行モード判定の表の 1 行目）である。本スキルの手順は対話と同じで、違いは質問を出さないことだけ（実行中の AskUserQuestion は対話でも 0 回）。検証の packet が出ないのは、スクリプトの検証キューが空のときの動き（references/procedures.md の 2 章）。

## 関連ケース

- `case-01_packet_loop_interactive.md`（対話で同じ流れ）
- `case-13_foreground_p_mode.md`（`claude -p` の実行で、packet に run_in_background の false が入り、エージェントが前景で動くとき）
- 関連する試験: `test_inventory_work.Flow.test_order_until_done`, `test_inventory_work.Flow.test_verify_queue_packets`, `test_preflight_mode.ModeTable.test_ac45_mode_rows`
  - `test_preflight_mode.ModeTable.test_ac45_mode_rows`: 非対話の判定
