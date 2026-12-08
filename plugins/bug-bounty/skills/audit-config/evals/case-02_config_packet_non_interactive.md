# Case 02: 非対話で設定の packet を処理する

`--non-interactive` の audit（承認記録つきの scope があり、B05 が非対話と判定した実行）で、設定の packet を質問なしで対話と同じ手順で処理すること。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（`/bug-bounty:audit areas=config --non-interactive` の入口が B16 を実行し、config の packet を初めて受け取って Skill で起動） |
| 引数 | `--run <run_id> --mode audit` |
| フラグ | `--non-interactive`（B05 の判定は NON_INTERACTIVE） |
| 既存状態 | packet p0001 の files は `Dockerfile`（container）と `nginx.conf`（web_server）。候補はタグの非固定・root での実行・ディレクトリの一覧の表示の兆候 |

## 期待動作

### Phase 1: 処理

- case-01 と同じ手順（config-auditor の packet の形の起動 → 逐語の Write → B20）で処理する
- 途中で利用者に確認を求めない。AskUserQuestion を 1 回も呼ばない

### Phase 2: 次の封筒

- B20 の `next`（B16）を実行する。次の packet が finding-verifier なら、`bug-bounty:audit-static` の規則（同じ実行でまだ読み込んでいなければ Skill で読み込む）で処理する
- B16 が `data.done` = true を返したら、display を出して呼び出し元の段の順の報告書の段に戻る（本スキルは B28 を実行しない。B28 は `bug-bounty:audit-report` だけが実行する）。どの段でも質問を出さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-p0001.txt` だけ |
| 標準出力（要約） | 封筒の display の逐語 |
| 終了状態 | `data.done` で呼び出し元の段の順に戻る。AskUserQuestion の発火 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは実行モード = 非対話（SKILL.md の実行モード判定の表の 1 行目）である。手順は対話と同じで、違いは質問を出さないことだけ。

## 関連ケース

- `case-01_config_packet_interactive.md`（対話で同じ流れ）
- 関連する試験: `test_preflight_mode.ModeTable.test_ac45_mode_rows`, `test_inventory_work.Flow.test_order_until_done`
  - `test_preflight_mode.ModeTable.test_ac45_mode_rows`: 非対話の判定
