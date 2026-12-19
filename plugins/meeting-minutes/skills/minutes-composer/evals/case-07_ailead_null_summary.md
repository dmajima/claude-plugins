# Case 07: ailead フロー + callSummary null（generic flow フォールバック）

## 入力

| 項目 | 値 |
|-----|---|
| 起動条件 | `connector:ailead` の出力完了後に起動される |
| 前提ファイル | `workspace/transcript.txt`, `workspace/metadata.json`, `workspace/response.json`, `workspace/summary.md` がすべて存在する |
| 特殊条件 | `response.json` の `data.externalShare.callSummary` が `null`、`metadata.json` の `topicCount` が `0`、`summary.md` に「要約データなし」とある |
| 判定根拠 | 指定された入力元と同じ作業の取得記録が外部の ailead 会議を指し、4ファイルが同じ取得結果と一致する |

## 期待動作

1. 指定された入力元と同じ作業の取得記録を照合し、外部取得した会議と確認する
2. `workspace/` 直下の `transcript.txt`、`summary.md`、`metadata.json`、`response.json` が同じ会議・同じ版の取得結果と一致することを確認する。取得元不明、ファイルの欠落や不一致、無効な応答では保留する
3. `response.json` に `errors` がなく、`data.externalShare` が有効な会議データであることを確認する。解析不能や無効な応答では汎用入力に切り替えない
4. `metadata.json` から会議情報を整理する。`callSummary` が null なので、[汎用手順](../references/steps/generic-flow.md) の Step 2 以降に従って文字起こしから議題を組み立てる
5. 会議全体から決定事項・アクションアイテム・次回予定を抽出する
6. `workspace/minutes.json` としてスキーマ準拠の JSON を出力する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| `workspace/minutes.json` | `references/schema/minutes-schema.md` v2.0 に準拠した JSON。`metadata.source` は `"ailead"` を維持。`agendas` は文字起こしからのゼロ構造化による議題（トピック要約ベースではない） |
| JSON 構造 | `version: "2.0"`、`metadata`（ailead メタデータから構成）、`agendas`（ゼロ構造化）、`actionItems`、`nextMeeting` |
| 終了状態 | 成功（minutes-reviewer への引き渡し可能な状態） |

## 分岐の根拠

[取得と構造化の手順](../references/steps/ailead-flow.md) に従い、照合済みの外部取得結果で要約だけが空なら、文字起こしから議題を組み立てる。外部取得の記録を維持し、独立査読にも同じ応答を引き渡す。

## 関連ケース

- `case-01_ailead_flow.md`（callSummary が存在する正常な ailead フロー）
- `case-02_generic_flow.md`（ローカル入力の記録に基づく構造化）
