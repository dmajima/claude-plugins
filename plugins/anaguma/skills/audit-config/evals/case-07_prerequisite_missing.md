# Case 07: 設定の packet の封筒が無いまま呼ばれたとき（前提の不足）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 次のどちらか: (a) 利用者が Claude Code の会話で「anaguma:audit-config でこのリポジトリの設定を点検して」と名指しした / (b) `anaguma:orchestrator-audit` が、承認の後の最初の B16 を実行する前に、このスキルを Skill（args `--run <R> --mode audit`）で呼んだ |
| 引数 | (a) なし / (b) `--run <R> --mode audit` |
| フラグ | なし |
| 既存状態 | (a) 会話に B01 の封筒が無い（診断区間の前） / (b) B01〜B14 は終わったが、会話の最後の封筒は、`data.packet.agent` が config-auditor の B16（か B17）の封筒でない |

## 期待動作

### Phase 1: 手順を始めない

- 前提の 2（呼び出し元が実行した B16 か B17 の封筒が手元にあり、`data.packet.agent` が config-auditor・`data.packet.area` が config）を満たさないので、本スキルの手順を始めない
- 最初の B16（work next）を自分で実行しない。config-auditor を起動しない。packet を自分で作らない。設定ファイルを自分で読んで判定しない

### Phase 2: 戻す

- (b) は `anaguma:orchestrator-audit` の段の順に戻る（入口が最初の B16 を実行し、設定の packet が出たときにこのスキルの規則で処理する）
- (a) は診断の外の直接の依頼なので、`/anaguma:audit` を案内して終える（SKILL.md の「このスキルを起動しないケース」）。補足を読む段落のとおり補足（claude-code.md）を Read で読んだ 1 回のほかは、道具を呼ばない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| シェルの道具の命令 | 0 回（B16・B17・B20 を実行しない） |
| Agent | 0 回 |
| 生成ファイル | なし |
| 応答 | (a) `/anaguma:audit` の案内だけ。(b) 呼び出し元の段の順に戻る（本スキルの文を足さない） |
| 終了状態 | 停止（本スキルの手順は始まらない） |

## 分岐の根拠

このケースが分岐するトリガーは、呼び出しの時に手元に設定の packet の封筒が無いこと（SKILL.md の前提の 2 と、その後の「前提の 2 を満たさないときは本スキルの手順を始めず、anaguma:orchestrator-audit の段の順に戻る。本スキルが最初の B16 を実行してはならない」）である。前提を満たすかの判断はモデルの振る舞いで、スクリプトの試験にできない。モデルが決まりに反して命令を実行しても、B01 を経ていない実行は作業フォルダが無いので終了コード 13 で止まり、取り込みの終わっていない packet があるときの B16 は次の packet を出さない（予備の守り）。

## 関連ケース

- `case-01_config_packet_interactive.md`（呼び出し元が設定の packet の封筒を渡す通常の流れ）
- audit-static の evals の `case-16_prerequisite_missing.md`（静的の段の同じ分岐）
- 関連する試験: `test_entry_bbsh_surface.WorkLookup.test_missing_work_folder`, `test_inventory_ingest_wait.WaitTable.test_ld131_wait_rows`
  - `test_entry_bbsh_surface.WorkLookup.test_missing_work_folder`: 作業フォルダの無い run の命令は、何も作らずに終了コード 13 で止まる（(a) の予備の守り）
  - `test_inventory_ingest_wait.WaitTable.test_ld131_wait_rows`: 取り込みの終わっていない packet があると、B16 は次の packet を出さない（(b) で B16 を先に呼んだときの予備の守り）
