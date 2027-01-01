---
name: minutes-composer
description: "会議の文字起こしとトピック要約から決定事項と対応事項を抽出し、構造化議事録 JSON を作成する。「文字起こしから議事録」「会議の議事録を作って」「議事録データを構成」で使う。Use when composing structured minutes from meeting text. SKIP when checking existing minutes (minutes-reviewer)."
compatibility: 構造化だけなら、追加のランタイムは要らない。作業 ID と進捗の記録に、Node.js 24 以上と Git 2.26 以上を使う。使えなければ、記録を残さずに続ける。文字起こしの整形と出力まで行うときは、Python 3.11 以上が要り、環境の準備に Node.js と Bash 4 以上も使う。
trigger:
  - "議事録 または minutes を含む作成依頼（データ取得済みの場合）"
  - "connector:ailead / transcript-converter の出力を受けての議事録構成依頼"
  - "文字起こしテキストを直接提示しての議事録構成依頼"
---

# Minutes Composer

文字起こし・トピック要約から構造化議事録データ（JSON）を作成するスキル。

## 作業と再開

[共通手順](../../references/work.md)で対象と作業フォルダを確認し、採番・再開・進捗の更新は[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)で行う。続きの依頼では、指定された同じ作業 ID を使い、実行許可は引き継がない。作業 ID を採れないときは、共通手順の[別の進め方](../../references/work.md#作業-id-を採れないとき)に従う。新しい作業なら、止めずに続ける。

`minutes-md` または `minutes-docx` が指定されたときは[通し手順](../../references/work.md)で入力取得・構成・照合・出力を統括する。構造化だけを依頼された場合は以下を実施する。

## 責務

- 文字起こしテキストを分析し、議題・議論内容・決定事項・アクションアイテムを構造化 JSON として出力する
- ailead の場合はトピック要約を骨格として文字起こしと突合検証し構造化する
- 汎用テキストの場合はゼロから構造化する

## 責務外

- データソースからの取得（connector:ailead / transcript-converter が担当）
- 最終出力形式への変換（docx-renderer / md-renderer が担当）
- 突合レビュー（minutes-reviewer が担当）

## トリガー条件

- connector:ailead / transcript-converter でデータ取得後、議事録構成が必要な場合
- 文字起こしテキストが直接提供された場合

## 前提

- 直接提供された文字起こし、または整形済みの `workspace/transcript.txt` と `workspace/metadata.json` を使用する。[入力経路](../../references/work.md)は作業記録と指定された取得元から確認する。書式名やファイルの有無だけでは決めない。外部取得時は[受け取り手順](references/steps/ailead-flow.md)に従い、同じ作業・会議の取得記録と4ファイルを照合する。要約がない場合も `workspace/summary.md` は必要。取得元が不明、取得結果が不足、または `workspace/response.json` が無効な場合は保留し、汎用入力に切り替えない
- セッション作業領域の `workspace/` に minutes.json を出力する。[会話で返すとき](../../references/work.md#会話で返すとき)は、ファイルにしない

## 重要な制約

- 議事録の中間表現を出力形式（docx/md/html）から分離する設計。最終出力は下流スキル（docx-renderer / md-renderer 等）が担当する
- ailead フローと汎用フローで処理パスが異なる

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| 文字起こしを直接受領 | 対話 | 本文を再要求せず、汎用フローで不足する会議情報を確認する |
| 取得元に応じた入力一式が揃っている | 非対話 | 同じ作業の入力を構造化 |
| 本文の提供がなく入力ファイルが不足 | 対話 | 欠けたファイルと確認先を示し、入力パスの再確認を依頼する。ailead 共有リンクからの取得（connector:ailead）とファイル・貼り付けからの整形（transcript-converter）を案内し、回答まで取得・作成を止める |

## 概要

会議の文字起こしを分析し、議題・議論内容・決定事項・アクションアイテムを抽出して
構造化 JSON 形式で出力する。出力形式に依存しない中間データとして設計されており、
`docx-renderer` 等の下流スキルが最終出力を担当する。

## 入力パターン

| 入力 | 処理フロー |
|------|-----------|
| connector:ailead の照合済み出力（transcript.txt、summary.md、metadata.json、response.json） | トピック要約を骨格にする。有効な応答に要約がないときだけ外部取得の記録を維持して汎用手順で構造化する |
| transcript-converter の出力 | 文字起こしに基づいて構造化 |
| 汎用文字起こしテキスト | ゼロからの構造化 |

## 出力: minutes.json

議事録の構造化データを JSON 形式で出力する。

スキーマ定義: [`references/schema/minutes-schema.md`](references/schema/minutes-schema.md)

## 実行フロー

1. 入力データの種別を判定する（ailead / teams / 汎用）
2. 会議メタデータを構成する。入力の `duration` は秒単位。正の値は必ず分に換算して `durationMinutes` に記録し、1分未満も省略しない
3. ailead の場合: トピック要約を骨格として議題構造を構成する
4. 汎用の場合: 文字起こしからトピック境界を識別し議題構造を構成する
5. 各議題で判断に影響した当初案、反対意見と理由、質疑、合意の経緯を発言者とともに記す。承認の要否を説明した人と承認者を区別する
6. 会議全体から決定事項を抽出する
7. 会議全体からアクションアイテムを抽出する。期限は原文の精度を保ち、月日だけの期限に会議日の年を補わず、「次回まで」などの表現はそのまま残す
8. 次回予定を抽出する
9. `workspace/minutes.json` として出力する。ローカル Markdown では[共通の突合手順](../../references/local-minutes.md)で `metadata.transcriptSHA256` と突合ログを記録する

詳細手順:
- ailead フロー: [`references/steps/ailead-flow.md`](references/steps/ailead-flow.md)
- 汎用フロー: [`references/steps/generic-flow.md`](references/steps/generic-flow.md)

## 参照

| 用途 | ファイル |
|-----|---------|
| JSON スキーマ | [`references/schema/minutes-schema.md`](references/schema/minutes-schema.md) |
| 議事録 Markdown テンプレート（参考） | [`references/template/minutes-template.md`](references/template/minutes-template.md) |
| ailead フロー手順 | [`references/steps/ailead-flow.md`](references/steps/ailead-flow.md) |
| 汎用フロー手順 | [`references/steps/generic-flow.md`](references/steps/generic-flow.md) |
| スキルの呼び方・質問・独立した担当 | [ホスト別の補足](../../references/host.md) |
