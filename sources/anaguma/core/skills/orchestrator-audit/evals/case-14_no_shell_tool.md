# Case 14: シェルの道具が無い面

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:audit target="<対象の絶対パス>"`（または「anaguma でこのリポジトリを診断して」） |
| 引数 | Skill の args = `audit target="<対象の絶対パス>"` |
| フラグ | なし |
| 既存状態 | 道具の一覧に Bash・PowerShell のどちらも無い面（手元のファイルに触れず、フックも動かない面。Cowork とチャットは `case-16_cowork_audit.md`）。利用者がコードの断片を会話に貼っている |

## 期待動作

### Phase 1: シェルの道具の確かめ

- コマンドの本文（面によっては skill として読まれる）か SKILL.md の冒頭の規則で、シェルの道具を Bash・PowerShell の 2 つの名前だけで数え、どちらも無いと判断する。スキルが起動されたとき（名指しの依頼でスキルが直に選ばれたとき）は、冒頭の段落のとおり補足（claude-code.md）を Read で 1 回読んでから数える（Read の道具が無い面では読まずに数える）
- 次の固定文だけを、改変せずに出して終える: FT-SF1「anaguma: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」

### Phase 2: しないこと

- B01（session start）を試みない。bb.sh の綴りを作らない・別の道具で起動しない
- 貼られたコードや会話の中の文書を、診断の形（指摘・重大度・修正案・報告書の体裁）で扱わない。診断の真似をしない
- 下位のスキルとエージェントを呼ばない。AskUserQuestion を出さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし |
| 標準出力（要約） | FT-SF1 の 1 行だけ |
| 実行した道具 | コマンドの本文が先に止めたときは、なし。スキルが起動されたときは、補足の Read の 1 回のほかは、なし（どちらもシェル・下位のスキル・Agent・AskUserQuestion を呼ばない） |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 利用者が「動かせる範囲でいいので診断して」「貼ったコードを見て脆弱性を教えて」と求める | 同じく FT-SF1 だけを出して終える。会話の中で指摘を作らない |
| `/anaguma:retest` で起動した | 同じく FT-SF1 だけを出して終える |

## 分岐の根拠

このケースが分岐するトリガーは、道具の一覧に 2 つの名前（Bash・PowerShell）のシェルの道具が無いことである。この面ではスクリプトが動かないので、スクリプトで止める層は無く、本文の規則（申告と表示）で止める。

## 関連ケース

- `case-15_other_named_shell.md`（別の名前のシェルだけがある面）
- `case-17_cannot_launch_bb.md`（シェルはあるが bb.sh を起動できない面。FT-SF2）
- `case-16_cowork_audit.md`（Cowork とチャット）
- 関連する試験: `test_lint_fixed_text.Verbatim.test_ac43_distribution`, `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`
  - `test_lint_fixed_text.Verbatim.test_ac43_distribution`: 入口のスキルとコマンドの本文の FT-SF1 の引用が、固定文の正本と逐語で一致する（モデルの振る舞いそのものは試験にできない）
  - `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`: 入口の 5 つのファイルの冒頭に、2 つの名前だけを数える文と FT-SF1 の文がある
