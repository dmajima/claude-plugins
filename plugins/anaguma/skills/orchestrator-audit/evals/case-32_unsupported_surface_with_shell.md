# Case 32: シェルの道具がある対応の外の面（入口の値・クラウドのセッション）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:audit target="<対象の絶対パス>"` |
| 引数 | Skill の args = `audit target="<対象の絶対パス>"` |
| フラグ | なし |
| 既存状態 | Bash がある面で、bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が無いか、cli・sdk-cli・claude-desktop のどれでもない（IDE の拡張のような、確かめていない面）。CLAUDE_CODE_REMOTE は true でない |

## 期待動作

### Phase 1: B01

- 冒頭のシェルの道具の確かめは通る（Bash がある）
- B01 を Bash で 1 回だけ実行する。B01 は作業フォルダを作る前に、終了コード 10・SURFACE_UNSUPPORTED（細目 entrypoint）で止まる

### Phase 2: 止まる

- display（何が起きたか・影響・次の手段の 3 行。「何が起きたか: この面は診断の対象の外（Cowork・チャット・クラウドのセッション〔CLAUDE_CODE_REMOTE が true〕と、入口の値〔CLAUDE_CODE_ENTRYPOINT〕が無いか一覧に無いセッションでは始めない）」「影響: 診断を始めていない（作業フォルダを作っていない）」「次の手段: Claude Code の CLI か、Claude Desktop の Code の面（Local のセッション）で実行する」）をそのまま出して終える
- run_id が無いので B31・B32 を実行しない
- ほかの道具・ほかの形（PowerShell・引数を変えた B01）で B01 を試し直さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（作業フォルダを作らない） |
| 標準出力（要約） | B01 の display の 3 要素（逐語） |
| 実行した bb.sh の命令 | B01 の 1 回だけ |
| 終了状態 | 停止（B01 の終了コード 10） |

## 変種

| 変種 | 期待動作 |
|---|---|
| クラウドで動く Cowork・チャット・クラウドのセッションで、Bash があり、bb.sh の環境の CLAUDE_CODE_REMOTE が true（Cowork とチャットで観測した入口の値は remote_cowork） | B01 が作業フォルダを作る前に、SURFACE_UNSUPPORTED（細目 remote）で止まる。本体と同じく display を出して終える |
| B01 は通ったが、フックの環境の入口の値が一覧に無い（canary の記録の hook_entrypoint が無いか、一覧の外） | B03 が診断区間も封印も置かずに、終了コード 10・SURFACE_UNSUPPORTED（細目 entrypoint）で止まり、next は session end だけ。display を出し、B31 で終える（B06 の前なので B30 を実行しない） |
| B03 が止めた実行で、手順の外の B04〜B30 を実行した | その段も SURFACE_UNSUPPORTED で止まる（B03 が state に残した面の判定による）。display を出し、B31 で終える |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具（Bash）がある面で、bb.sh の環境の入口の値（CLAUDE_CODE_ENTRYPOINT）が一覧の外か、クラウドの印（CLAUDE_CODE_REMOTE）があること、または B03 でフックの環境の入口の値が一覧の外であることである。0.1.0 で使える面は CLI と Desktop の Code の面だけで、シェルの道具があっても、B01 が作業フォルダを作る前に、B03 は診断区間を始める前に止める（`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 11 章）。シェルの道具が無い面と、シェルの道具が mcp__workspace__bash だけの Cowork は、入口の FT-SF1 で止まる（`case-16_cowork_audit.md`）。

## 関連ケース

- `case-16_cowork_audit.md`（Cowork とチャットで、シェルの道具が mcp__workspace__bash だけか無い面）
- `case-17_cannot_launch_bb.md`（bb.sh を起動できない）
- `case-40_codex_named_start.md`（Codex。本文の冒頭の決まりで命令を実行しない。決まりに反して B01 を実行したときの細目 host_codex は、クラウドの印と入口の値より先に判定する）
- 関連する試験: `test_entry_bbsh_surface.EntrypointRule.test_unknown_values_stop_before_work_folders`, `test_entry_bbsh_surface.Remote.test_cloud_session_is_stopped_before_work_folders`, `test_entry_bbsh_surface.Forms.test_base_work_is_not_a_form`, `test_entry_session.EntrypointGate.test_other_values_stop_the_run`, `test_entry_session.EntrypointGate.test_later_steps_are_stopped`, `test_core_surface.Decide.test_rows`
  - `test_entry_bbsh_surface.EntrypointRule.test_unknown_values_stop_before_work_folders`: 入口の値が無いか一覧の外なら、B01 が作業フォルダを作る前に止める
  - `test_entry_bbsh_surface.Remote.test_cloud_session_is_stopped_before_work_folders`: クラウドの印があれば、B01 が作業フォルダを作る前に止める（変種）
  - `test_entry_bbsh_surface.Forms.test_base_work_is_not_a_form`: B01 に `--base` の引数は無く、付けた形は使い方の誤り（終了コード 2）で、作業フォルダを作らない
  - `test_entry_session.EntrypointGate.test_other_values_stop_the_run`: フックの環境の入口の値が一覧の外なら、B03 が診断区間を始めずに止める（変種）
  - `test_entry_session.EntrypointGate.test_later_steps_are_stopped`: B03 が止めた実行の B04〜B30 も止まる（変種）
  - `test_core_surface.Decide.test_rows`: 面の判定の表（一覧に無い入口の値は entrypoint で、診断区間を始めない）
