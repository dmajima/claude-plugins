# Case 01: 新しいスキルを、対話で作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、新しいスキル `code-formatter` を作って」 |
| 引数 | `code-formatter` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。配布先は Claude Code・Codex と標準版。`code-formatter` という名前のスキルもコマンドも無い |

## 期待動作

### Phase 1: 足りないことを尋ねる

目的（何を受け取り、何を作るか）と、起動の合図になる言い回しを 3 つ以上尋ねる。公開する配布先、制限、同梱のスクリプト、動作の分岐は、既定の値を示して、変えるかだけを確かめる。外部のスキルが使えるかは調べない。

### Phase 2: 骨組みを作る

`add-skill` をプレビューし、作られるファイルと、3 つの配布先で公開されることを示す。承認を得てから適用する。

### Phase 3: 中身を書く

SKILL.md の 8 つの必須の節、README、手順、評価例を、依頼の内容で書く。雛形の文を残さない。ホストで違う行い方は、補足を参照させる。

### Phase 4: 生成と検査

版を上げて生成し、検査する。増えた範囲を台帳の承認待ちに書く。生成した 3 つの `skills/` に `code-formatter` があり、`evals/` が無いことを確かめる。

### Phase 5: 引き渡し

実演して承認を得る（[case-09](case-09_handoff_demo_approval.md)）。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/code-formatter/` の `SKILL.md`・`README.md`・`references/`・`evals/`、`targets.json`、版、配布物、対応表、台帳 |
| 報告 | 作ったファイル、公開される配布先、検査の結果、確かめていないこと |
| 終了状態 | 完了 |

## 分岐の根拠

名前だけが指定され、同じ名前のスキルが無い。

## 関連ケース

- [case-02](case-02_new_skill_non_interactive.md)（非対話の場合）
- [case-03](case-03_existing_skill_update.md)（今あるスキルを直す場合）
- [case-12](case-12_standalone_skill.md)（プラグインに入れない場合）
