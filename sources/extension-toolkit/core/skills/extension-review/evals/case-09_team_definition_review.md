# Case 09: チームの定義のレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`release-review-team` の定義をレビュー」 |
| 引数 | `sources/dev-toolkit/core/references/teams/release-review-team.md` |
| フラグ | なし |
| 既存状態 | 新構成。リードを含めて 4 人のチーム。うち 1 人は、プラグインに同梱していない役割で、渡す観点が書かれていない |

## 期待動作

### Phase 1: 種類を見分ける

`references/teams/` の下の定義なので、`common`・`team`・`process` のチェックリストを使う。

### Phase 2: 担当を決める

チームは作らず、役割定義の 3 人（`plugin-structure-reviewer`・`description-trigger-reviewer`・`architect`）に `project-leader` を加えた 4 人に、個別に頼む。`project-leader` は、人数と観点の分け方、議論の回数を見る。

### Phase 3: 評価する

- 目的・リード・メンバー・人数・議論の回数がそろい、人数が [役割の分担](../../../references/guides/agent-utilization.md) の 6 節に合うことを見る。
- 担当の観点が重ならず、抜けも無いことを見る。
- 同梱していない役割に渡す観点が無いことを指摘する（T-2-2）。登録の無い環境で、その担当を起こせなくなる。
- 頼む文に、前の結論を渡す箇所が無いことを見る。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 4 人 |
| 指摘 | High 1 件（渡す観点が無い） |
| 総合判定 | `CONDITIONAL_APPROVE` |
| 案内 | 直すスキルは `agent-toolkit` |
| 終了状態 | 完了 |

## 分岐の根拠

対象がチームの定義である。

## 関連ケース

- [case-08](case-08_agent_definition_review.md)（役割 1 つの定義）
