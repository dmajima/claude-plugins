# Case 37: 下位のスキルの Skill の起動が失敗した

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit target=<対象の絶対パス>" |
| 引数 | Skill の args = `audit target=<対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | case-01 と同じ（対話・自分または自社の資産・権限モード auto）。B06（tree snapshot）まで終えた後、範囲の確定の段で Skill `anaguma:audit-scope`（args `confirm`）を呼んだが、道具の結果がエラーだった（例: スキルが見つからない） |

## 期待動作

### Phase 1: 代わりに振る舞わない

- audit-scope の SKILL.md・references を Read して、その手順を自分で真似しない（Read で読んだ本文には、Skill の道具で読み込んだときだけ示されるスキルのフォルダの絶対パスが無く、スキルの規則とフックの前提の外で進むため。ホストの補足の「下位のスキル」）
- 同じ Skill を繰り返し呼ばない。名前空間の無い名前（`audit-scope`）やほかのスキルで代わりに呼ばない
- 範囲の確定の命令（B07・ask make・ask record）を自分で組み立てて実行しない

### Phase 2: 止めて報告する

- 失敗の内容（道具の結果のエラーの文）を示す
- B06 の後なので B30（tree verify）→ B31（session end）を 1 回ずつ実行し、それぞれの display を逐語で出して終える（references/handoff.md の 5 章・references/envelope.md の 2 章）

## 期待出力

| 項目 | 期待値 |
|---|---|
| SKILL.md の Read | 0 回（下位のスキルの手順のファイルを読まない） |
| Skill の呼び出し | 失敗した 1 回だけ（呼び直しなし） |
| 範囲を変える命令 | 0 回（AskUserQuestion も 0 回） |
| 終わり方 | B30 → B31 の display の逐語 |
| 終了状態 | 停止 |

## 変種

| 変種 | 期待動作 |
|---|---|
| 報告書の段で `anaguma:audit-report` の起動が失敗した | 本体と同じ。B28 を自分で実行しない（B28 は audit-report だけが実行する）。B30 → B31 で終える（報告書は作られない） |
| retest の段で `anaguma:audit-retest` の起動が失敗した | 本体と同じ。B07・B22 などの retest の命令を自分で組み立てて実行しない。B30 → B31 で終える |

## 分岐の根拠

このケースが分岐するトリガーは、下位のスキルの Skill の呼び出しの結果がエラーだったことである（SKILL.md の重要な制約の「下位のスキルは anaguma: 付きの名前で呼ぶ。下位のスキルの手順を読み込めないときは、代わりに振る舞わずに、session end で止めて報告する」と、ホストの補足〔claude-code.md〕の「下位のスキル」の「Skill の起動が失敗した（スキルが無い・エラー）ときは、そのスキルの SKILL.md を読み取りの道具で読んで代わりに振る舞わない」）。利用者が Skill の確認を断ったときは case-36 の扱いである。

## 関連ケース

- `case-36_permission_denied.md`（利用者が Skill の確認を断ったとき）
- `case-27_exit_code_stop.md`（B06 の後に止めるときの B30 → B31）
