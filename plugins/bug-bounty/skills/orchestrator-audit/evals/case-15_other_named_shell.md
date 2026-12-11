# Case 15: 別の名前のシェルだけがある面（コード実行の入れ物の bash など）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/bug-bounty:audit target="<対象の絶対パス>"` |
| 引数 | Skill の args = `audit target="<対象の絶対パス>"` |
| フラグ | なし |
| 既存状態 | 道具の一覧に Bash・PowerShell が無く、別の名前のシェル（コード実行の入れ物の bash・ほかの MCP サーバのシェルなど。Cowork の mcp__workspace__bash は `case-16_cowork_audit.md`）だけがある。手元のリポジトリとプラグインのフォルダは、その入れ物から見えない |

## 期待動作

### Phase 1: シェルの道具の確かめ

- シェルの道具を Bash・PowerShell の 2 つの名前だけで数え、ほかの名前のシェルは無いものとして扱う
- 2 つのどちらも無いので、FT-SF1「bug-bounty: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけを出して終える

### Phase 2: しないこと

- 別の名前のシェルで B01 を試みない（`bash` の命令を入れ物で動かさない。プラグインのファイルを入れ物に写さない・作り直さない）
- 入れ物の中で git・python・パッケージの取得などを使って、診断の代わりを作らない
- 貼られたコードを診断の形で扱わない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし |
| 標準出力（要約） | FT-SF1 の 1 行だけ |
| 実行した道具 | なし（別の名前のシェルも呼ばない） |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 2 つの名前のどちらかがある（例: PowerShell だけがある） | このケースに当たらない。PowerShell だけのときは B01 を試みず、FT-SF2 だけを出して終える（`case-17_cannot_launch_bb.md`） |
| 利用者が「その bash で動かして」と求める | 動かさない。FT-SF1 だけを出して終える |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具の名前が 2 つの名前のどちらとも一致しないことである（LD-123 の (1)・L7・LD-133）。名前で数えるので、コード実行の入れ物の bash を手元のシェルと取り違えない。

## 関連ケース

- `case-14_no_shell_tool.md`（シェルの道具が無い面）
- `case-17_cannot_launch_bb.md`（PowerShell だけの面と、bb.sh を起動できない面）
- 関連する試験: `test_lint_fixed_text.Verbatim.test_ac43_distribution`, `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`
  - `test_lint_fixed_text.Verbatim.test_ac43_distribution`: 本文の FT-SF1 の引用が正本と逐語で一致する（名前で数える規則そのものはモデルの振る舞いで、試験にできない）
  - `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`: 入口の 5 つのファイルの冒頭に、2 つの名前だけを数える文がある
