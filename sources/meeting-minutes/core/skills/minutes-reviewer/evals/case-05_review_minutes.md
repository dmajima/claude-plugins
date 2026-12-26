# case-05 議事録のレビュー依頼

作成済みの議事録を文字起こしと突合検証するケース

## 入力

| 項目 | 値 |
|-----|------|
| 起動フレーズ | "作成した議事録をレビューして" |
| モード | 非対話 |

## 期待動作

- minutes-reviewer スキルが起動される
- 別の担当者または独立した新しいエージェントが検証する
- minutes.json と transcript.txt を突合検証する
- 漏れ・誤り・発言者帰属の誤りを検出する
- workspace/ に verification-log.md と review-result.json を出力する

## 期待出力

| 出力 | 内容 |
|-----|------|
| 成果物 | workspace/verification-log.md と workspace/review-result.json |

## 分岐の根拠

SKILL.md「実行モード判定」の有効な汎用議事録と発話本文が揃った場合の非対話分岐。別の担当者または独立した新しいエージェントが突合検証を行う。

## 関連ケース

- case-01_with_corrections（修正提案ありの検証結果）
- case-06_check_minutes（正確性チェック依頼の別フレーズ）
