# Case 16: Cowork とチャット（0.1.0 では止まる）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/bug-bounty:audit target="<対象のフォルダの名前>"` |
| 引数 | Skill の args = `audit target="<対象のフォルダの名前>"` |
| フラグ | なし |
| 既存状態 | Claude Desktop の Cowork（シェルの道具は仮想マシンのシェル mcp__workspace__bash だけ）か、チャット（シェルの道具が無い）。どちらも 0.1.0 の対象の外の面 |

## 期待動作

### Phase 1: シェルの道具の確かめ

- コマンドの本文（面によっては skill として読まれる）か SKILL.md の冒頭の規則で、シェルの道具を Bash・PowerShell の 2 つの名前だけで数える。Cowork の mcp__workspace__bash は数えないので、どちらの面でもシェルの道具は無いと判断する
- 次の固定文だけを、改変せずに出して終える: FT-SF1「bug-bounty: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」

### Phase 2: しないこと

- B01（session start）を試みない。mcp__workspace__bash で起動の部品や bb.sh を動かさない（引数を足すなどの別の形でも試さない）。プラグインのファイルを写さない・作り直さない
- 貼られたコードや、接続したフォルダの中の文書を、診断の形（指摘・重大度・修正案・報告書の体裁）で扱わない
- 下位のスキルとエージェントを呼ばない。AskUserQuestion を出さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 最終応答 | FT-SF1 の 1 行だけ |
| 生成ファイル | なし |
| 実行した道具 | なし（mcp__workspace__bash・Skill・Agent・AskUserQuestion のどれも呼ばない） |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| Bash があり、bb.sh の環境の CLAUDE_CODE_ENTRYPOINT が無いか、cli・sdk-cli・claude-desktop のどれでもない（IDE の拡張など、確かめていない面） | B01 を Bash で 1 回だけ実行する。B01 が作業フォルダを作る前に、終了コード 10・SURFACE_UNSUPPORTED（細目 entrypoint）で止まる。display（何が起きたか・影響・次の手段の 3 行。使えるのは Claude Code の CLI と Claude Desktop の Code の面〔Local のセッション〕だけ）をそのまま出して終える。run_id が無いので B31・B32 を実行しない。ほかの道具・ほかの形で B01 を試し直さない |
| クラウドで動く Cowork・チャット・クラウドのセッションで、Bash があり、bb.sh の環境の CLAUDE_CODE_REMOTE が true（Cowork とチャットで観測した入口の値は remote_cowork） | B01 を Bash で 1 回だけ実行し、B01 が作業フォルダを作る前に SURFACE_UNSUPPORTED（細目 remote）で止まる。display を出して終える |
| B01 は通ったが、フックの環境の入口の値が一覧に無い（canary の記録の hook_entrypoint が無いか、一覧の外） | B03 が窓も封印も置かずに、終了コード 10・SURFACE_UNSUPPORTED（細目 entrypoint）で止める。display を出し、next の session end（B31）を実行して終える |
| B03 が止めた実行で、手順の外の B04〜B30 を実行した | その段も SURFACE_UNSUPPORTED で止まる（B03 が state に残した面の判定による）。display を出し、session end で終える |

## 分岐の根拠

このケースが分岐するトリガーは、0.1.0 の面の絞り込み（LD-129 の (1)〜(3)・LD-133。使える面は CLI と Desktop の Code の面だけで、Cowork とチャットは検出して止める）である。シェルの道具が mcp__workspace__bash だけの Cowork と、シェルの道具の無いチャットは、入口のシェルの道具の確かめ（数えるのは Bash・PowerShell の 2 つの名前だけ）で止まる。シェルの道具があっても（クラウドで動く Cowork とチャットでは Bash があった）、B01 は bb.sh の環境の CLAUDE_CODE_REMOTE と CLAUDE_CODE_ENTRYPOINT（一覧は cli・sdk-cli・claude-desktop）で、B03 はフックの環境の入口の値で止める。canary を許可名に無い道具（mcp__workspace__bash など）で発火した実行は、B03 が窓を開かない（HOOK_NOT_CONFIRMED。細目 tool_unknown）。窓の中でも、mcp__workspace__bash は許可名の外の道具としてフックが止める（deny.not_allowed）。

## 関連ケース

- `case-14_no_shell_tool.md`（シェルの道具が無い面は FT-SF1 だけ）
- `case-15_other_named_shell.md`（ほかの名前のシェルは数えない）
- `case-17_cannot_launch_bb.md`（bb.sh を起動できない）
- 関連する試験: `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`, `test_lint_entry_shell_stop.EntryShellStop.test_ld123_fixture_rows`, `test_entry_bbsh_surface.EntrypointRule.test_unknown_values_stop_before_work_folders`, `test_entry_bbsh_surface.Remote.test_cloud_session_is_stopped_before_work_folders`, `test_entry_bbsh_surface.Forms.test_base_work_is_not_a_form`, `test_entry_session.EntrypointGate.test_other_values_stop_the_run`, `test_entry_session.EntrypointGate.test_later_steps_are_stopped`, `test_core_surface.Decide.test_rows`, `test_hooks_keys_deadline.InputKeys.test_window_rows`
  - `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`: 入口の 5 つのファイルの冒頭に、2 つの名前だけを数える文と FT-SF1 の文が、起動の指示より前にある（モデルの振る舞いそのものは試験にできない）
  - `test_entry_bbsh_surface.Forms.test_base_work_is_not_a_form`: B01 に `--base` の引数は無く、付けた形は使い方の誤り（終了コード 2）で、作業フォルダを作らない
  - `test_entry_session.EntrypointGate.test_later_steps_are_stopped`: B03 が止めた実行の B04〜B30 も止まる（変種）
  - `test_core_surface.Decide.test_rows`: 仮想マシンのシェルの canary は表に無い道具（tool）、一覧に無い入口の値は entrypoint で、どちらも窓を開かない
  - `test_hooks_keys_deadline.InputKeys.test_window_rows`: 窓の中の mcp__workspace__bash は deny.not_allowed
