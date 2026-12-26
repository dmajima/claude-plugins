# Case 03: ailead ソースの時刻ベース突合検証

## 入力

| 項目 | 値 |
|-----|---|
| 起動条件 | `minutes-composer` の出力完了後、別の担当者または独立した新しいエージェントが実行 |
| 入力元 | 指定された入力元と同じ作業の取得記録が外部の ailead 会議を指す |
| 前提ファイル | `workspace/` 直下に議事録の `minutes.json` と同一取得の `transcript.txt`、`summary.md`、`metadata.json`、`response.json` がある |
| response.json の状態 | `data.externalShare.callSummary.topics` に複数のトピックを含み、各トピックに `dateTime`（秒単位）が設定されている |

## 期待動作

元要約だけの相違はログで区別し、訂正済みの議事録に再度の訂正を求めない。両結果に原文・議事録・応答の入力ハッシュを残す。

1. 主担当が作成者から独立した別の担当者または新しいエージェントに査読を依頼する。
2. 独立した担当が指定された入力元と作業記録を照合し、外部取得した会議と確認する。取得元が不明なら保留する
3. `transcript.txt`、`summary.md`、`metadata.json`、`response.json` が同じ作業・会議・版の取得結果で、`minutes.json` がその議事録であることを照合する。4点の欠落・不一致や無効な応答では未検証で停止する
4. `response.json` の `callSummary.topics` 配列から各トピックの情報を取得する:
   - `dateTime`（秒単位の時刻）を起点として使用する
   - `title`、`description`、`speakerName`、`category` を参照する
5. 各トピックについて、`dateTime` を起点に文字起こしセグメントを時刻ベースで特定する:
   - `transcript.txt` の各行の `[HH:MM:SS - HH:MM:SS]` タイムスタンプを秒数に変換する
   - トピックの `dateTime` 付近（前後）のセグメントを特定する
   - 特定したセグメント群の発言内容とトピックの `description` を突合する
6. トピック単位の突合検証を実施する:
   - 要約の正確性: `description` が該当時刻範囲の文字起こし内容と一致するか検証する
   - 発言者の検証: `speakerName` が該当時刻の実際の発話者と一致するか検証する
   - カテゴリの妥当性: SHARE/DISCUSSION/DECISION/CONCERN/SUGGESTION/DIALOGUE/SCHEDULE のいずれが文脈に合致するか確認する
7. 文字起こし全文を通読し、トピックに含まれない決定事項・アクションアイテム・重要議論の漏れを検出する
8. `workspace/verification-log.md` と `workspace/review-result.json` を出力する
9. 修正提案（修正・追加）をメインコンテキストに返却する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| `workspace/verification-log.md` | 検証サマリー（ailead トピック数・正確と判定した数・修正件数・追加件数）+ 修正・追加の詳細（各項目に ailead トピックの `dateTime` と対応する文字起こしタイムスタンプの引用を含む） |
| `workspace/review-result.json` | 検証結果の構造データ。`corrections`（修正提案）と `additions`（追加提案）を含む。各提案に `topicDateTime`（ailead トピックの時刻）と `transcriptTimestamp`（根拠とした文字起こしの時刻範囲）を含む |
| メインへの返却 | 修正提案のサマリー（修正件数・追加件数・具体的な修正内容の要約） |
| 終了状態 | 成功（検証結果をメインコンテキストに返却し、minutes.json への反映を促す） |

## 分岐の根拠

[入力元の判定](../../../references/work.md) と [取得結果の照合](../../minutes-composer/references/steps/ailead-flow.md) を経た外部取得の会議に [時刻ベースの突合](../references/verification-rules.md) を適用する。`dateTime` は秒単位であり、文字起こしの時刻と直接照合できる。

## 関連ケース

- `case-01_with_corrections.md`（汎用入力の原文と議事録を照合するケース）
- `case-02_no_corrections.md`（修正が不要な場合の通過パス）
