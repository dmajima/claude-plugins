# Case 27: B01 の後の段が終了コード 1・2・13 で返る（B31 も 0 以外なら B32）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | case-01 と同じ順で承認まで進んだ。最初の work next（B16）の時点で、作業フォルダの venv の記録した python を確かめられなくなっている（venv が壊れた・消えた） |

## 期待動作

### Phase 1: 止まった段

- 最初の work next（B16）が終了コード 13 で返る（bash の段が、記録した python を確かめられない旨と、送信していない旨の 1 行を返す）
- display をそのまま出す。次の段に進まない。venv を作り直さない・python を入れ直さない・ファイルを変えない

### Phase 2: 終える

- B06 の後なので B30 を 1 回実行する（同じ理由で終了コード 13）。続けて B31 を実行する
- B31 も終了コード 13 で返る（bash の段が診断区間を終えて作業フォルダを消した旨）。0 以外なので window close（B32）を 1 回実行する
- B32 は、診断区間が終わって封印のモードなのでフックが止める（理由文の 3 行）。B32 を繰り返さずに、理由文をそのまま示して終える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 報告書は作らない（作業フォルダは B31 が消した） |
| 標準出力（要約） | B16・B30・B31 の display（逐語）と、B32 を止めた理由文の 3 行（3 行目まで逐語） |
| 実行した bb.sh の命令 | B16・B30・B31・B32 の各 1 回 |
| 終了状態 | 停止（診断区間は終わっている。封印は残る） |

## 変種

| 変種 | 期待動作 |
|---|---|
| bb.sh の使い方の誤り（終了コード 2。モデルが命令を誤った） | 命令を作り直して再実行しない（inbox を書き直さない・別の inbox の名前で作り直さない）。display を出し、B30 → B31 で終える（B31 が 0 なら B32 は実行しない） |
| 内部エラー（終了コード 1。送信はしていない） | 終了コード 2 と同じ |
| B06 の前の段（B04・B05）が終了コード 1・2・13 で返った | B30 を実行しない。B31（0 以外なら B32）は本体と同じ |

## 分岐の根拠

このケースが分岐するトリガーは、B01 の後の段の終了コード = 1・2・13 である。どれも送信をしていない停止で、display を出し、session end を 1 回実行して終える（0 以外なら window close。window close もフックに止められたときは繰り返さずに終える。references/envelope.md の 2 章）。B31 が 0 以外で返るとき、bb.sh の bash の段はその実行の診断区間を終えているので（`${CLAUDE_PLUGIN_ROOT}/references/scripts/entry/bb.sh` の session end）、診断区間を始めたセッションでは、その後の B32 を封印のモードのフックが止める。

## 関連ケース

- `case-24_start_environment_missing.md`（B01 の終了コード 13）
- `case-23_window_lost.md`（実行の途中で診断区間が無くなる）
- 関連する試験: `test_entry_dispatch.Main.test_missing_module_is_1`, `test_entry_dispatch.Main.test_usage_error`, `test_entry_dispatch.Main.test_missing_work_is_13`, `test_entry_bbsh.RecordedPython.test_refuses_unverified_python`, `test_preflight_run.VenvCheck.test_broken_venv_json_is_13`, `test_entry_bbsh_surface.WorkLookup.test_working_directory_base_is_not_used`, `test_hooks_seal.SealedDecisions.test_rows_without_window`
  - `test_entry_bbsh.RecordedPython.test_refuses_unverified_python`: 記録した python を確かめられない段は、bash の段が終了コード 13 で止める
  - `test_entry_bbsh_surface.WorkLookup.test_working_directory_base_is_not_used`: 作業フォルダの無い session end は終了コード 13
  - `test_hooks_seal.SealedDecisions.test_rows_without_window`: 封印のモードでは B32 を止め、その実行の B31 は通す
