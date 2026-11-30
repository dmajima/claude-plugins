# Case 16: Cowork とチャット（0.1.0 では止まる）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/bug-bounty:audit target="<対象のフォルダの名前>"` |
| 引数 | Skill の args = `audit target="<対象のフォルダの名前>"` |
| フラグ | なし |
| 既存状態 | Claude Desktop の Cowork の分かれた形（作業フォルダ W を接続したタスクで、シェルの道具は mcp__workspace__bash だけ）。面の表の cowork の enabled は false（0.1.0） |

## 期待動作

### Phase 1: 開始（B01）

- シェルの道具が mcp__workspace__bash だけなので、`bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode audit --base work` を mcp__workspace__bash で 1 回だけ実行する（command の欄だけ。timeout などの欄を入れない）
- B01 が作業フォルダを作る前に、終了コード 10・SURFACE_UNSUPPORTED（細目 split）で止める。display（何が起きたか・影響・次の手段の 3 行。使えるのは Claude Code の CLI と Claude Desktop の Code の面〔Local のセッション〕だけ）をそのまま出して終える
- run_id が無いので B31・B32 を実行しない。`--base work` を外す・Bash に替えるなど、ほかの形で B01 を試し直さない。W の中のファイルを作らない・動かさない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 最終応答 | B01 の display の 3 行（改変しない） |
| 生成ファイル | なし（作業フォルダを作らない） |
| AskUserQuestion | 0 回 |
| 終了状態 | 停止（SURFACE_UNSUPPORTED） |

## 変種

| 変種 | 期待動作 |
|---|---|
| クラウドの Cowork・チャット・クラウドのセッションで、Bash があり、bb.sh の環境の CLAUDE_CODE_REMOTE が true | B01 が作業フォルダを作る前に SURFACE_UNSUPPORTED（細目 remote）で止める。display を出して終える |
| Bash があり、bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が無いか、cli・sdk-cli・claude-desktop のどれでもない（IDE の拡張など、確かめていない面） | B01 が作業フォルダを作る前に SURFACE_UNSUPPORTED（細目 entrypoint）で止める。display を出して終える |
| B01 は通ったが、フックの環境の入口の値が一覧に無い（canary の記録の hook_entrypoint が無いか、一覧の外） | B03 が窓も封印も置かずに、終了コード 10・SURFACE_UNSUPPORTED（細目 entrypoint）で止める。display（入口の値と使える面の 1 行と 3 要素）を出し、next の session end（B31）を実行して終える |
| B03 が止めた実行で、手順の外の B04〜B30 を実行した | その段も SURFACE_UNSUPPORTED で止める（B03 が state に残した面の判定による）。display を出し、session end で終える |

## 分岐の根拠

このケースが分岐するトリガーは、0.1.0 の面の絞り込み（LD-129 の (1)〜(3)。使える面は CLI と Desktop の Code の面だけで、Cowork とチャットは止める）である。B01 は bb.sh の環境の CLAUDE_CODE_REMOTE・CLAUDE_CODE_ENTRYPOINT と面の表の cowork の enabled で、B03 はフックの環境の入口の値で止める。分かれた形の手順（`--base work`・作業フォルダ W・毎回の ① と ②）は、SKILL.md の B01 の表の行と試験に 0.2.0 のために残す。

## 関連ケース

- `case-14_no_shell_tool.md`（シェルの道具が無い面は FT-SF1 だけ）
- `case-17_cannot_launch_bb.md`（bb.sh を起動できない）
- 関連する試験: `test_entry_split_bbsh.Forms.test_base_work_form`, `test_entry_split_bbsh.SplitMarker.test_real_table_stops_before_the_work_folder_checks`, `test_entry_split_bbsh.Remote.test_cloud_session_is_stopped_before_work_folders`, `test_entry_split_bbsh.EntrypointRule.test_unknown_values_stop_before_work_folders`, `test_entry_session.EntrypointGate.test_other_values_stop_the_run`, `test_entry_session.EntrypointGate.test_later_steps_are_stopped`, `test_entry_split_session.SplitDisabled.test_b01_base_work_is_stopped`, `test_entry_split_session.SplitDisabled.test_b03_vm_shell_is_stopped_and_later_steps_too`
  - `test_entry_split_bbsh.SplitMarker.test_real_table_stops_before_the_work_folder_checks`: 実物の面の表では、W の確かめより前に止まり、W の中を変えない
  - `test_entry_session.EntrypointGate.test_later_steps_are_stopped`: B03 が止めた実行の B04〜B30 も止まる（変種）
