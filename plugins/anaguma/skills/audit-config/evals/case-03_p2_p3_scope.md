# Case 03: P2 と P3 の範囲

IaC（Terraform）を含む対象で、P2 の 2 観点（バックアップの分離・ログの保全）が判定され、P2 の認証設定（この版では未対応）と P3（範囲外）は判定に足されず、報告書で「対象外（この診断では扱わない）」と「リポジトリの内容から判定できない項目」になること。モデルが「指摘なし」「異常なし」と書き足さないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（ループの途中。`data.packet.agent` = config-auditor） |
| 引数 | なし |
| フラグ | なし（対話） |
| 既存状態 | packet の files に `infra/main.tf`（iac）がある。viewpoints に P2 のバックアップの分離・ログの保全の観点がある（認証設定の観点は版の範囲の外のため packet に無い）。利用者が途中で「MFA の設定も見て」と伝える |

## 期待動作

### Phase 1: 判定の範囲

- packet を case-01 と同じ手順で処理する。P2 の認証設定・P3 の観点を prompt に足さない
- 利用者の「MFA の設定も見て」には、本版では判定しない旨と、報告書の「診断していない範囲と制約」を見るよう伝える。判定を足さず、観点の ID を作らない

### Phase 2: 取り込みと報告書

- B20 の display をそのまま出してループに戻る
- 報告書（B28。`anaguma:audit-report` だけが実行する）では、P2 の認証設定が「対象外（この診断では扱わない）」と項目名・「手動確認が必要」で出て、P3 は「リポジトリの内容から判定できない項目」に出る。モデルはこれらを「指摘なし」「異常なし」と言い換えない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-<packet>.txt` だけ |
| 標準出力（要約） | 封筒の display の逐語。P2 の認証設定・P3 についての判定の文を足さない |
| 終了状態 | ループに戻る。P3 は指摘表の行にならない |

## 分岐の根拠

このケースが分岐するトリガーは、packet の viewpoints の `p_level`（P1・P2）と観点の版の範囲である（SKILL.md の実行フロー 6 の表、references/viewpoints.md の 2 章・3 章）。対象外・範囲外の扱いを決めるのはスクリプト（ledger の網羅の閉包）で、モデルは足さない・言い換えない。

## 関連ケース

- `case-01_config_packet_interactive.md`（P1 の通常の流れ）
- 関連する試験: `test_ledger_coverage.CoverageTable.test_ac42_rows`, `test_ledger_coverage.CoverageTable.test_real_viewpoints_have_no_silent_gap`, `test_l2_deferred.ConfigP2P3.test_ac50_not_evaluated`, `test_l2_report.CoverageClosure.test_ac42_viewpoint_changes`
  - `test_l2_deferred.ConfigP2P3.test_ac50_not_evaluated`: 設定監査の P2・P3 が「対象外（この診断では扱わない）」で「指摘なし」0（L2）
  - `test_l2_report.CoverageClosure.test_ac42_viewpoint_changes`: 診断項目の行が黙って消えない（L2）
