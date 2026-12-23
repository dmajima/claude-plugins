# 調査結果の再検証と継続の評価ケース

[スキルの手順](../SKILL.md)の分岐ごとに、期待する振る舞いをまとめている。題材はすべて架空のもの。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_unchanged.md) | 根拠が変わっていない | 照合の結果が「nothing changed」 |
| [case-02](case-02_changed_evidence.md) | 根拠の一部が変わった | `changed` か `missing` の根拠に頼る主張がある |
| [case-03](case-03_several_candidates.md) | 候補が複数ある | 作業 ID がなく、題名から 1 つに決まらない |
| [case-04](case-04_resume_same_task.md) | 同じ問いの続き | 作業 ID が指定され、同じ問いが残っている |
| [case-05](case-05_report_without_ledger.md) | 台帳のない報告書の検証 | 台帳ではなく、文書が渡された |
| [case-06](case-06_edited_ledger.md) | 台帳が手で直されている | 台帳の内容と封印の値が合わない |
| [case-07](case-07_no_ledger_found.md) | 過去の調査が見つからない | 指定された調査の台帳が存在しない |
| [case-08](case-08_new_override.md) | 根拠は同じだが上書きが増えた | 引用した箇所は同じで、検索の結果だけが増えた |

## 確かめ方

各ケースの「依頼」を入力し、期待動作と期待出力を人が照らし合わせる。照合の動きは[受付のスキルの実演](../../orchestrator-investigation/evals/demo.sh)でも見られる。
