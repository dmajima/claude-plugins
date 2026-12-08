# Case 01: 対話で設定の packet（P1 の秘密と CI/CD）を処理する

対話の audit（areas=config）で、設定の packet に秘密の混入と CI/CD の固定の不足の候補があるとき、本スキルが config-auditor を packet の形で起動し、応答を逐語で inbox に書いて取り込み、ループに戻ること。秘密の値を画面に出さないこと。

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 利用者の発話なし（`bug-bounty:orchestrator-audit` が B16 を実行し、`data.packet.area` = config の packet を初めて受け取って Skill で起動） |
| 引数 | `--run <run_id> --mode audit` |
| フラグ | なし（対話。承認の記録あり） |
| 既存状態 | packet p0001 の files は `.env`（app_config）と `.github/workflows/ci.yml`（ci）。候補は秘密の形の seed の一致 1 件と、Action のタグ指定の兆候 1 件 |

## 期待動作

### Phase 1: 起動と書き写し

- Agent を、Agent の 4 つの欄のうち `data.packet` に値のある欄だけで起動する（`subagent_type: bug-bounty:config-auditor`・`description` と `prompt` は `data.packet` のまま。対話のセッションの packet に `run_in_background` は無いので入れない。id・area・path・out_inbox などは渡さない）。道具の結果が背景の起動の知らせなら inbox に書かず、ほかの道具を呼ばずに完了の知らせを待ち、届いた最終の応答を書く。P1 の説明を prompt に足さない
- Write で `next` の path（`…/inbox/out-p0001.txt`）に、最終の応答の全文を逐語で書く。モデルが伏せ字にしたり行を削ったりしない

### Phase 2: 取り込みとループへの復帰

- Bash で `next` の B20 を実行し、display（「台帳の取り込み（p0001）: 新規 2 件・…」）をそのまま出す
- B20 の `next`（B16）を実行し、次の封筒を SKILL.md の実行フロー 5 の表で扱う（次の packet が static・verify なら `bug-bounty:audit-static` の規則、`data.done` なら呼び出し元の段の順）
- 秘密の値・応答の本文を画面に出さない。秘密を使わない・有効性を確かめない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | 作業フォルダの `inbox/out-p0001.txt` だけ（対象への書き込み 0） |
| 標準出力（要約） | 封筒の display の逐語。秘密の値を含まない |
| 終了状態 | ループに戻る。秘密の seed の指摘は断片なしで台帳に入る（スクリプトの扱い） |

## 分岐の根拠

このケースが分岐するトリガーは B16 の封筒の `data.packet.agent` = `config-auditor`（SKILL.md のトリガー条件・実行フロー 1）である。1 packet の処理は references/procedures.md の 2 章、次の封筒の分岐は 3 章、秘密の扱いは 4 章。

## 関連ケース

- `case-02_config_packet_non_interactive.md`（非対話で同じ流れ）
- 関連する試験: `test_ledger_ingest.StaticIngest.test_outside_seed_is_tentative_and_secret_seed_has_no_snippet`, `test_ledger_ingest.MaskText.test_known_forms_are_masked`, `test_inventory_work.Planning.test_candidate_area_preference`, `test_inventory_work.Flow.test_order_until_done`, `test_mask_mutants.MaskMutantTable.test_ac38_mask_mutants`, `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`
  - `test_mask_mutants.MaskMutantTable.test_ac38_mask_mutants`: マスクの変異表の検出 100%（マスクの規則を弱めると落ちる）
  - `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`: 検体に仕込んだカナリアが全出力で 0（L2）
