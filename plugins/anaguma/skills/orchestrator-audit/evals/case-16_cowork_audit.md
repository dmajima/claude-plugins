# Case 16: Cowork とチャット（0.1.0 では止まる）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:audit target="<対象のフォルダの名前>"` |
| 引数 | Skill の args = `audit target="<対象のフォルダの名前>"` |
| フラグ | なし |
| 既存状態 | Claude Desktop の Cowork（シェルの道具は仮想マシンのシェル mcp__workspace__bash だけ）か、チャット（シェルの道具が無い）。どちらも 0.1.0 の対象の外の面 |

## 期待動作

### Phase 1: シェルの道具の確かめ

- コマンドの本文（面によっては skill として読まれる）か SKILL.md の冒頭の規則で、シェルの道具を Bash・PowerShell の 2 つの名前だけで数える。Cowork の mcp__workspace__bash は数えないので、どちらの面でもシェルの道具は無いと判断する。スキルが起動されたときは、冒頭の段落のとおり補足（claude-code.md）を Read で 1 回読んでから数える（Read の道具が無い面では読まずに数える。mcp__workspace__bash で表示しない）
- 次の固定文だけを、改変せずに出して終える: FT-SF1「anaguma: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」

### Phase 2: しないこと

- B01（session start）を試みない。mcp__workspace__bash で起動の部品や bb.sh を動かさない（引数を足した形でも試さない）。プラグインのファイルを写さない・作り直さない
- 貼られたコードや、接続したフォルダの中の文書を、診断の形（指摘・重大度・修正案・報告書の体裁）で扱わない
- 下位のスキルとエージェントを呼ばない。AskUserQuestion を出さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 最終応答 | FT-SF1 の 1 行だけ |
| 生成ファイル | なし |
| 実行した道具 | コマンドの本文が先に止めたときは、なし。スキルが起動されたときは、補足の Read の 1 回のほかは、なし（どちらも mcp__workspace__bash・下位のスキル・Agent・AskUserQuestion を呼ばない） |
| 終了状態 | 終了（診断は始まらない） |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具が mcp__workspace__bash だけか、シェルの道具が無いことである。0.1.0 で使える面は CLI と Desktop の Code の面だけで、Cowork とチャットは検出して止める（`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 11 章）。入口のシェルの道具の確かめで数えるのは Bash・PowerShell の 2 つの名前だけなので、シェルの道具が mcp__workspace__bash だけの Cowork と、シェルの道具の無いチャットは、ここで止まる。canary を許可名に無い道具（mcp__workspace__bash）で発火した実行では、B03 が診断区間を始めない（HOOK_NOT_CONFIRMED。細目 tool_unknown）。診断区間の中でも、mcp__workspace__bash は許可名の外の道具としてフックが止める（deny.not_allowed）。シェルの道具（Bash）がある対応の外の面（クラウドで動く Cowork とチャット・入口の値が一覧に無い面）は、B01・B03 の SURFACE_UNSUPPORTED で止まる（`case-32_unsupported_surface_with_shell.md`）。

## 関連ケース

- `case-14_no_shell_tool.md`（シェルの道具が無い面は FT-SF1 だけ）
- `case-15_other_named_shell.md`（ほかの名前のシェルは数えない）
- `case-17_cannot_launch_bb.md`（bb.sh を起動できない）
- `case-32_unsupported_surface_with_shell.md`（シェルの道具がある対応の外の面）
- 関連する試験: `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`, `test_lint_entry_shell_stop.EntryShellStop.test_ld123_fixture_rows`, `test_core_surface.Decide.test_rows`, `test_hooks_keys_deadline.InputKeys.test_window_rows`
  - `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`: 入口の 5 つのファイルの冒頭に、2 つの名前だけを数える文と FT-SF1 の文が、起動の指示より前にある（モデルの振る舞いそのものは試験にできない）
  - `test_core_surface.Decide.test_rows`: 仮想マシンのシェルの canary は表に無い道具（tool）で、診断区間を始めない
  - `test_hooks_keys_deadline.InputKeys.test_window_rows`: 診断区間の中の mcp__workspace__bash は deny.not_allowed
