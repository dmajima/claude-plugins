---
runnable: true
command: |
  bash references/scripts/entry/bb.sh selftest
expect_exit_code: 0
expect_output_regex:
  - "\"cmd\":\"selftest\""
  - "\"ok\":true"
timeout_sec: 900
cwd: plugins/anaguma
requires_destructive: false
---

# Case 12: 自己試験（selftest。自動実行）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | なし（run_evals.py がフロントマターの command を実行する） |
| 引数 | `bash references/scripts/entry/bb.sh selftest`（B34。cwd はプラグインのルート） |
| フラグ | なし |
| 既存状態 | bash・python 3.9 以上がある。ホーム側の基点（`~/.claude/.local/plugins/anaguma/`）に書き込める。制御面の STOP ファイルは問わない（selftest は止めない） |

## 期待動作

### Phase 1: 準備

- bb.sh が自己試験の実行（run_id）と作業フォルダを作り、作業フォルダの venv を作る（`session start --mode selftest`。診断区間と canary を使わない）

### Phase 2: 試験

- `tests/run_all.py --selftest` が L1・L2 の試験を、種と種 + 1 の 2 回、順序を変えて回す
- `hooks/tests/test_hooks.sh` があれば回す。無ければ「未実施（失敗として扱います）」とする

### Phase 3: 片付け

- `session end` で作業フォルダと venv を消し、封筒 1 行（cmd が selftest）を標準出力に出す
- 対象のリポジトリ・データ面の保存先・プラグインのファイルを変えない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（作業フォルダは終わりに消える） |
| 標準出力（要約） | 封筒 1 行。display に「自己試験: 全件成功（種 N・2 回）」と「フックの試験（test_hooks.sh）: 成功」 |
| 終了状態 | 成功（終了コード 0・`"ok":true`）。フックの試験が無い・失敗した試験があるときは終了コード 1（data.failed に試験の ID） |

## 分岐の根拠

このケースが分岐するトリガーは bb.sh のサブコマンド = selftest（B34）である。本スキルの手順（AskUserQuestion・Agent・診断区間）を通らず、スクリプトだけで決定論の試験を回す唯一のケースで、run_evals.py の自動実行の対象にする（frontmatter の runnable: true）。

## 関連ケース

- `case-01_audit_self_interactive.md`（本スキルの手順を通る正常系）
- 関連する試験: `test_entry_bbsh.Forms.test_forms_agree_with_dispatch`, `test_entry_dispatch.FormsTable.test_every_python_form_has_a_handler`, `test_selftest_run_all.SelftestEnvelope.test_ac39_envelope_fields`, `test_selftest_run_all.SelftestEnvelope.test_ac39_parallel_workers`, `test_selftest_run_all.SkipKinds.test_ac39_skip_kinds`
  - `test_selftest_run_all.SelftestEnvelope.test_ac39_envelope_fields`: selftest の封筒の欄（種・各回の所要時間・skip の ID と理由・python と claude の版・スナップショットの版）
  - `test_selftest_run_all.SelftestEnvelope.test_ac39_parallel_workers`: 2 つの種を別のプロセスで並列に回す
  - `test_selftest_run_all.SkipKinds.test_ac39_skip_kinds`: 資産の欠けによる skip は失敗、環境による skip は未実施
- 補足: selftest の封筒は `references/scripts/tests/run_all.py`（試験の入口）が作り、その中身は上の 3 つの試験が確かめる
