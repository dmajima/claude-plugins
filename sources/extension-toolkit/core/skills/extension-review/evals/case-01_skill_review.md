# Case 01: スキルのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の `code-formatter` スキルをレビュー」 |
| 引数 | `code-formatter` |
| フラグ | なし |
| 既存状態 | 新構成。`sources/dev-toolkit/core/skills/code-formatter/` がある。利用者に尋ねる手順は無い |

## 期待動作

### Phase 1: 種類と構成を見分ける

`SKILL.md` を持つディレクトリで、`sources/dev-toolkit/targets.json` があるので、新構成のスキルとする。`common`・`skill-target`・`process` と、スクリプトがあれば `scripts-policy` のチェックリストを使う。目的が書かれていないので「作業中の確認」とし、報告に書く。

### Phase 2: 機械検査

`validate`・`check.mjs`・`run_checks.py` を動かす。`run_checks.py` には、スキルのディレクトリを渡す。

### Phase 3: 担当を決めて頼む

| 担当 | 観点 |
|---|---|
| `plugin-structure-reviewer`（リード） | 必須の節、frontmatter、参照、本文の分け方 |
| `implementation-engineer` | 手順とスクリプト |
| `evals-coverage-reviewer` | 分岐と評価例の対応 |
| `description-trigger-reviewer`（チームの外） | 説明文だけで選ばれるか |

4 人とも、実装の経緯を引き継がない新しい担当にする。説明文の担当には、ほかの 3 人の議論を伝えない。

### Phase 4: チェックリストと採点

全項目に OK・NG・NA・未確認のどれかを付けた後で、規格・設計・実測を分けて判定する。

### Phase 5: 報告

3 つの面の判定、総合判定、指摘、チェックリスト通過記録を示す。頼まれていない修正と公開はしない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 4 人（チーム 3 人と、説明文の 1 人） |
| 報告 | 3 つの面、総合判定、重大度ごとの指摘、通過記録、未検査と未実施の理由 |
| 変わるファイル | なし |
| 終了状態 | 完了 |

## 分岐の根拠

対象がスキルで、`targets.json` がある。

## 関連ケース

- [case-02](case-02_plugin_review.md)（プラグイン全体）
- [case-11](case-11_team_fallback.md)（チームを作れない場合）
- [case-32](case-32_legacy_plugin.md)（旧構成）
