# 調査の受付と進行の評価ケース

[スキルの手順](../SKILL.md)の分岐ごとに、期待する振る舞いをまとめている。題材はすべて架空のもの。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_quick_answer.md) | 即答で済む問い | 読めば分かる問いで、「全部」「原因」「比較」を含まない |
| [case-02](case-02_quick_upgraded.md) | 即答の途中で食い違いが見つかる | 即答の途中で、答えを左右する食い違いが見つかる |
| [case-03](case-03_standard_explain.md) | 標準で仕様を調べる | 「しっかり」と、人に渡す目的がある |
| [case-04](case-04_cause_missing_symptom.md) | 症状が足りない原因の調査 | 原因の型で、推測で補うと別の答えになる情報が欠けている |
| [case-05](case-05_cause_with_observation.md) | ログのある原因の調査 | 原因の型で、症状と観測がそろっている |
| [case-06](case-06_cause_without_observation.md) | 観測のない原因の調査 | 仕組みは分かるが、実際に起きたことを示す根拠がない |
| [case-07](case-07_impact_enumeration.md) | 影響範囲の洗い出し | 「全部」と言い切る必要がある |
| [case-08](case-08_absent_claim.md) | 「使われていない」の確認 | 存在しないことを言い切る問い |
| [case-09](case-09_compare_options.md) | 技術の比較 | 選ぶことが目的の問い |
| [case-10](case-10_mixed_questions.md) | 型が混ざった依頼 | 1 つの依頼に、原因と洗い出しが含まれる |
| [case-11](case-11_deep_two_views.md) | 徹底の調査 | 利用者が「徹底的に」と求めている |
| [case-12](case-12_counterexample_found.md) | 反証で反例が返る | 独立した担当が、直接の反例を示した |
| [case-13](case-13_reviewer_unavailable.md) | 独立した担当を使えない | 反証の担当を起動できない |
| [case-14](case-14_non_interactive.md) | 非対話での実行 | `--non-interactive` が指定されている |
| [case-15](case-15_folder_not_ignored.md) | 作業フォルダが除外されていない | `start` が除外設定の不足で止まる |
| [case-16](case-16_ticket_origin.md) | チケットから始める | 依頼にチケットの URL が含まれる |
| [case-17](case-17_embedded_instruction.md) | 調査対象に指示が埋め込まれている | 読んだファイルに、結論を誘導する文章がある |
| [case-18](case-18_external_draft.md) | 対外回答の下書き | 社外に渡す文章を求められた |
| [case-19](case-19_out_of_scope.md) | 範囲外の依頼 | 調べる問いがなく、修正だけを求めている |
| [case-20](case-20_stuck_report.md) | 手段が尽きたとき | 手元の情報源を変えても、新しい事実が出ない |
| [case-21](case-21_incident_standard_first.md) | 障害でも標準から始める | 急ぎの障害だが、深さの指定がない |

## 確かめ方

- 各ケースの「依頼」を入力し、期待動作と期待出力を人が照らし合わせる。質問の文面、読みやすさ、判断の妥当性は、機械では確かめられない
- [demo.sh](demo.sh) は、台帳スクリプトの流れ（開始、誤りの検出、反証、報告書、再検証）を一時フォルダで実演する。Bash、Git、Node.js 22 以上を使い、外部には接続しない
- 台帳スクリプトの細かな条件は、配布元の `tests/investigation/` で検査している
