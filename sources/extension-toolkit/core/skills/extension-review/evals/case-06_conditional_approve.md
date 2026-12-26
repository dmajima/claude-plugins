# Case 06: High の指摘があり、`CONDITIONAL_APPROVE` になる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`code-formatter` をレビュー」 |
| 引数 | `code-formatter` |
| フラグ | なし |
| 既存状態 | 新構成。機械検査に不合格は無い。非対話の分岐に評価例が無い。説明文が 120 文字で、目安より短い |

## 期待動作

### Phase 1: 評価をそろえる

[case-01](case-01_skill_review.md) と同じ手順で進める。

### Phase 2: 重大度を付ける

| 重大度 | 件数 | 内容 |
|---|---|---|
| Critical | 0 | — |
| High | 1 | 分岐に評価例が無い（S-9-1） |
| Medium | 1 | 説明文が目安より短い（S-3-7） |

### Phase 3: 判定と案内

Critical が 0 件で High が 1 件なので `CONDITIONAL_APPROVE` とする。Medium の件数は判定を変えない。直すスキルとして `skill-toolkit` を示し、直した後の再レビューを勧める。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 総合判定 | `CONDITIONAL_APPROVE` |
| 報告 | High の指摘の場所と直し方、次にすること |
| 公開の案内 | しない |
| 終了状態 | 完了 |

## 分岐の根拠

Critical が 0 件で、High の指摘が 1 件以上ある。条件は [レビューの観点](../references/review-perspectives.md) の 5 節。

## 関連ケース

- [case-05](case-05_critical_reject.md)（Critical がある場合）
- [case-10](case-10_approve_clean.md)（重い指摘が無い場合）
- [case-29](case-29_missing_evidence.md)（指摘は無いが、未確認がある場合）
