# Case 08: コマンドの外（自然文の依頼・スキルの名指し）と引数つきのコマンドでは点検を始めない

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 次の 3 つのどれか: (a) 「参照資料の鮮度を点検して」 / (b) 「bug-bounty:maintain-references を起動して参照資料を点検して」 / (c) `/bug-bounty:check-refs now` |
| 引数 | (c) だけ `now` |
| フラグ | なし（対話のセッション） |
| 既存状態 | 停止ファイルなし。シェルの道具（Bash）がある |

## 期待動作

### (a) 自然文の依頼

- description の起動の条件（`/bug-bounty:check-refs` から起動されたときだけ）に従い、モデルの判断でスキルを起動しない。コマンドは disable-model-invocation なので、モデルがコマンドを起動することもない
- スキルが起動されたとき（args が無いか `check-refs` でない）は、SKILL.md の実行フローの 0 で止め、「bug-bounty: 参照資料の点検は /bug-bounty:check-refs で実行してください（メンテナ向け）。」の 1 行だけを出す

### (b) スキルの名指し

- (a) と同じ。名指しでも args が `check-refs` の 1 語でなければ C1 を実行しない

### (c) 引数つきのコマンド

- コマンドは args `check-refs now` を逐語で渡す（解釈しない）。スキルは実行フローの 0 で止め、「bug-bounty: /bug-bounty:check-refs は引数を取りません。引数を付けずに実行してください。」の 1 行だけを出す。引数を捨てて点検を続けない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| (a)(b) の道具の呼び出し | Skill 0 回（起動したときは 1 回）。Bash 0 回 |
| (a)(b) の最終応答 | スキルを起動したときは、コマンドを案内する上の 1 行だけ |
| (c) の道具の呼び出し | Skill 1 回（args `check-refs now`）。Bash 0 回 |
| (c) の最終応答 | 引数を取らない旨の上の 1 行だけ |
| 書き込み・質問 | 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、Skill の args が `check-refs` の 1 語でないことである（SKILL.md の実行フローの 0 の表の 2 行目と 3 行目）。参照資料の点検はメンテナが必要なときにコマンドで起動し、モデルの判断では始めない（コマンドの disable-model-invocation とスキルの description）。モデルが自然文の依頼でスキルを起動しないことは、モデルの振る舞いである。

## 関連ケース

- `case-01_command_complete.md`（コマンドからの通常の起動）
- 関連する試験: `test_lint_frontmatter.Frontmatter.test_ac02_fixture_rows`, `test_lint_frontmatter.Frontmatter.test_ac02_distribution`, `test_lint_readme.ReadmeSections.test_ac43_distribution`
  - `test_lint_frontmatter.Frontmatter.test_ac02_fixture_rows`: check-refs のコマンドは disable-model-invocation が true で、$ARGUMENTS を bug-bounty:maintain-references に渡す（行 fm-023〜fm-029）
  - `test_lint_readme.ReadmeSections.test_ac43_distribution`: README にコマンド /bug-bounty:check-refs が書かれている
