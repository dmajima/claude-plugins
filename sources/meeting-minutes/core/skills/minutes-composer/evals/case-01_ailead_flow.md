# Case 01: ailead フロー（トピック要約ベース構造化）

## 入力

| 項目 | 値 |
|-----|---|
| 起動条件 | `connector:ailead` の出力完了後に起動される |
| 前提ファイル | `workspace/transcript.txt`, `workspace/metadata.json`, `workspace/response.json`, `workspace/summary.md` がすべて存在する |
| 判定根拠 | 取得記録が外部の ailead 会議を指し、同じ会議の有効な応答とトピック要約がある |

## 期待動作

1. 指定された入力元と同じ作業の取得記録を照合し、外部取得した会議と確認する
2. `workspace/` 直下の `transcript.txt`、`summary.md`、`metadata.json`、`response.json` が同じ会議・同じ版の取得結果と一致することを確認する。取得元不明、ファイルの欠落や不一致、無効な応答では保留する
3. `response.json` 内の `callSummary.topics` をトピック要約の骨格として使用する
4. 各トピックについて:
   - トピックの `dateTime` を起点に、前後の文字起こしセグメントを特定する
   - トピックの `description` と文字起こしを突合し、議題内容を構成する
   - `speakerName` を発言者として設定する
   - カテゴリ（SHARE/DISCUSSION/DECISION 等）に応じて議題の分類を決定する
5. 会議全体から決定事項を抽出する（「～にしましょう」「～で決定」等のパターン検出）
6. 会議全体からアクションアイテムを抽出する（「～さん、確認お願い」「次回までに～」等のパターン検出）
7. 次回予定を抽出する
8. `workspace/minutes.json` としてスキーマ準拠の JSON を出力する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| `workspace/minutes.json` | `references/schema/minutes-schema.md` v2.0 に準拠した JSON。`agendas` 配列にトピックベースの議題（各議題の `conclusions` に決定事項を統合）、`actionItems` にアクションアイテムを含む |
| JSON 構造 | `version: "2.0"`、`metadata`（メタデータから構成）、`agendas`（トピック数と同数以上）、`actionItems`、`nextMeeting` の各セクションを含む |
| 終了状態 | 成功（minutes-reviewer への引き渡し可能な状態） |

## 分岐の根拠

SKILL.md「入力パターン」と `references/steps/ailead-flow.md` に従い、外部取得の記録と有効な応答を確認してトピック要約を骨格にする。

## 関連ケース

- `case-02_generic_flow.md`（ローカルファイルからの構造化）
