# Case 06: 分岐の無い単純なスキル

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「決まった形式で日報をまとめるだけの、単純なスキル `daily-summary` を作って。分岐は無い」 |
| 引数 | `daily-summary --plugin dev-toolkit --no-branching` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。`daily-summary` は無い |

## 期待動作

### Phase 1: 本当に分岐が無いかを見る

[評価例の書き方](../../../references/guides/eval-guide.md) の条件に照らす。入力の有無や、今あるファイルで動きが変わるなら、指定があっても、評価例が要ることを伝える。

### Phase 2: 作る

当たらなければ、`add-skill` が作る `evals/` を消す。SKILL.md の「実行モード判定」の節は残す。

### Phase 3: 検査

生成と検査を通す。評価例はもともと配布物に入らないので、配布物の中身は変わらない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/daily-summary/` の `SKILL.md`・`README.md`・`references/`。`evals/` は無い |
| 報告 | 評価例を省いたことと、その理由 |
| 終了状態 | 完了 |

## 分岐の根拠

`--no-branching` があり、評価例が要る条件に当たらない。

## 関連ケース

- [case-01](case-01_new_skill_interactive.md)（分岐がある場合）
