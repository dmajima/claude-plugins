# Case 13: フックを含まないプラグインのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`pure-skill` プラグイン全体をレビュー」 |
| 引数 | `pure-skill` |
| フラグ | なし |
| 既存状態 | 新構成。スキル 1 つだけを含む。フック・MCP サーバー・外部への通信・第三者の資料は無く、利用者との対話も無い |

## 期待動作

### Phase 1: 含まないことを確かめる

`core/features.json` と、アダプターの `hooks.json` が無いことを見る。スクリプトと本文に外部への通信が無いことも見る。`run_checks.py` の `counts` にフックの数が出ていないことと合わせる。

### Phase 2: 担当を決める

`plugin-review-team` の 5 人（`architect`・`plugin-structure-reviewer`・`implementation-engineer`・`evals-coverage-reviewer`・`marketplace-fit-reviewer`）と、チームの外の `description-trigger-reviewer` に頼む。`security-engineer` は加えない。

### Phase 3: 当てはまらない項目を分ける

フックの項目（P-10）と MCP の項目（P-12）は NA とし、「フックが無い」「MCP サーバーが無い」と理由を書く。`hook` のチェックリストは使わない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 6 人（チーム 5 人と、外の 1 人） |
| 報告 | 通過記録の NA に、理由がある |
| 終了状態 | 完了 |

## 分岐の根拠

対象がプラグインで、フック・MCP サーバー・外部への通信のどれも無い。

## 関連ケース

- [case-02](case-02_plugin_review.md)（フックを含む場合）
- [case-30](case-30_not_applicable.md)（NA の数え方）
