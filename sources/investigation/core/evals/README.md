# 2 つのスキルに共通する評価ケース

記録の置き場所、作業 ID、進捗、ホストの違いのように、[受付のスキル](../skills/orchestrator-investigation/SKILL.md) と [再検証のスキル](../skills/recheck-findings/SKILL.md) の両方で起きる分岐をまとめている。題材はすべて架空のもの。

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_rule_brings_back.md) | リポジトリの規則で、記録が Git に見える | 調査が置く除外の設定より、リポジトリの規則が強い |
| [case-02](case-02_time_zone_not_readable.md) | 案件のタイムゾーンを読めない | タイムゾーンの行の書き方が、決まった形と違う |
| [case-03](case-03_progress_locked.md) | 進捗のロックが残っている | ほかの担当が、進捗のロックを 10 分を超えて持っている |
| [case-04](case-04_copilot_host.md) | Copilot CLI で動かす | 動いているホストが Copilot CLI である |

各ケースの「起動フレーズ」を入力し、期待動作と期待出力を人が照らし合わせる。スキルごとの分岐は、[受付](../skills/orchestrator-investigation/evals/README.md) と [再検証](../skills/recheck-findings/evals/README.md) の評価ケースにある。
