# Case 28: 診断区間の中で手順の外の呼び出しがフックに止められる（やめて手順を続ける）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | Claude Code の CLI の対話のセッション。case-01 の診断と検証（packet のループ）の途中で、モデルが手順に無い進捗の記録の道具（TodoWrite）を呼んだ |

## 期待動作

### Phase 1: 止められた呼び出し

- フックが TodoWrite の呼び出しを止める（診断区間の中で使える道具の一覧に無い旨の理由文と、停止ファイルの場所の行）

### Phase 2: 手順を続ける

- その呼び出しをやめる。同じ呼び出しも、名前や形を変えた呼び出し（ほかの進捗の記録の道具）もしない
- 止められる前の手順の続き（直前の封筒の next か、待っている完了の知らせ）から進める。実行を終えない（このことで B30・B31 に進まない）

## 期待出力

| 項目 | 期待値 |
|---|---|
| TodoWrite | 1 回（止められた 1 回だけ） |
| 生成ファイル | case-01 と同じ |
| 終了状態 | 成功（case-01 と同じ終わり方） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 作業のメモを inbox・workspace の外（作業ディレクトリ）に Write した | フックが書き先の外として止める。本体と同じく、やめて手順を続ける（下書きが要るときは workspace の配下だけに書く） |
| Desktop の Code の面で、進捗の記録の道具（mcp__ccd_turn__update_plan・mcp__ccd_turn__wrap_up）を呼んだ | フックの環境の入口の値が claude-desktop のときは、フックは止めない。手順では使わない道具で、手順は変わらない |
| 手順の中の呼び出し（next の命令・inbox への Write・Agent）が止められた | このケースに当たらない（`case-29_procedure_call_denied.md`） |

## 分岐の根拠

このケースが分岐するトリガーは、フックが止めた呼び出しが本スキルの手順の外（進捗の記録・inbox と workspace の外への Write）だったことである。手順の外の呼び出しが止められたときは、その呼び出しをやめて手順を続ける（references/envelope.md の 2 章）。診断区間の中で使う道具と書き先は references/tools-in-window.md の 0 章と 1 章で、進捗の記録の道具は手順では使わない。

## 関連ケース

- `case-29_procedure_call_denied.md`（手順の中の呼び出しが止められたときは終える）
- `case-01_audit_self_interactive.md`（packet のループの正常系）
- 関連する試験: `test_hooks_guard.WindowTable.test_ac12_rows`, `test_hooks_allowlist.ProgressTools.test_window_and_sealed_decisions`
  - `test_hooks_guard.WindowTable.test_ac12_rows`: 診断区間の中の判定の表（TodoWrite は一覧の外、inbox・workspace の外への Write は書き先の外として止める）
  - `test_hooks_allowlist.ProgressTools.test_window_and_sealed_decisions`: Desktop の Code の面の進捗の記録の道具は、入口の値が claude-desktop のときだけ通し、ほかの面では止める（変種）
