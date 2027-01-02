---
name: transcript-converter
description: "会議の字幕や文字起こしファイルを整形し、議事録作成で参照できる発話テキストに変換する。「文字起こしを整形」「VTTを変換」「字幕から発話テキストを作成」で使う。Use when converting transcripts or subtitle files for minutes. SKIP when writing the minutes themselves (minutes-composer)."
compatibility: Python 3.11 以上（標準ライブラリだけ）が要る。作業 ID と進捗の記録、Python の環境の準備に、Node.js 24 以上・Git 2.26 以上・Bash 4 以上を使う。使えなければ、記録を残さずに続ける。
trigger:
  - "貼り付けた文字起こしの整形依頼"
  - "VTT / SRT / テキストファイルを発話テキストへ変換する依頼"
  - "議事録の通し手順から文字起こしの整形を依頼された場合"
  - "Teams からコピーした文字起こしの整形依頼"
---

# Transcript Converter

汎用の文字起こしテキスト・ファイルを本プラグイン共通の標準構造に変換するスキル。

## 作業と再開

[共通手順](../../references/work.md)で対象と作業フォルダを確認し、採番・再開・進捗の更新は[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)で行う。続きの依頼では、指定された同じ作業 ID を使い、実行許可は引き継がない。作業 ID を採れないときは、共通手順の[別の進め方](../../references/work.md#作業-id-を採れないとき)に従う。新しい作業なら、止めずに続ける。

## 責務

- 多様な形式の文字起こしデータを読み取り、connector:ailead と共通の文字起こし・メタデータ形式に正規化する
- 入力形式を自動判定し、発話者・タイムスタンプ・テキストを抽出して標準形式に変換する
- セッション作業領域の `workspace/` に transcript.txt と metadata.json を出力する

## 責務外

- 音声ファイルからの文字起こし（STT）
- ailead 共有リンクからの取得（connector:ailead が担当）
- 議事録の構造化（minutes-composer が担当）

## トリガー条件

- ユーザーが文字起こしテキストを直接貼り付けた場合
- VTT/SRT ファイルを提供した場合
- Teams チャットからコピーした文字起こしを提供した場合

## 前提

- データソースごとに minutes-composer を分岐させず、統一された中間形式を経由して処理する設計
- connector:ailead と共通の文字起こし・メタデータ形式にすることで、下流スキル（minutes-composer / minutes-reviewer）がソースに依存しない

## 重要な制約

- 音声・動画ファイルからの直接文字起こし（STT）は対象外
- 形式自動判定が失敗した場合はプレーンテキストとしてフォールバックする

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| ファイルパスが指定されている | 非対話 | 形式自動判定して変換 |
| テキストが直接貼り付けられた | 対話 | メタデータ（タイトル・日時等）が推定不能な場合ユーザーに確認 |

## 概要

多様な形式の文字起こしデータ（VTT / SRT / プレーンテキスト / Teams コピペ等）を読み取り、
`connector:ailead` と共通の2ファイル形式（`transcript.txt` + `metadata.json`）に正規化する。
これにより `minutes-composer` と `minutes-reviewer` がデータソースに依存せず動作できる。

## 対応入力形式

WebVTT / SRT / Teams コピペ / ailead 形式 / プレーンテキスト（フォールバック）の5形式に対応。
詳細は [`references/format-detection.md`](references/format-detection.md) を参照。

## 出力形式

connector:ailead と共通の2ファイル構成（`workspace/transcript.txt` + `workspace/metadata.json`）で出力する。単独変換も UTF-8・LF で保存し、文字起こしの保存バイト列の SHA-256 を `metadata.json` の `transcriptSHA256` に残す。既存の2点を上書きしない。

## 実行フロー

ローカルの VTT・SRT・TXT から Markdown を作成・再開する場合は[共通の突合手順](../../references/local-minutes.md)に従う。以下の個別処理は、[作業 ID を採れないとき](../../references/work.md#作業-id-を採れないとき)を除いて、共通経路の代替には使わない。

1. 入力の種別を判定する（ファイルパス or 直接テキスト）
2. ファイルの場合は読み込む。テキストの場合は `inputs/` に保存する
3. 形式を自動判定する（VTT / SRT / Teams コピペ / プレーンテキスト）
4. 形式に応じたパーサーで発話者・タイムスタンプ・テキストを抽出する
5. 空白だけの入力や発話 0 件は出力前に停止する。字幕では時刻行より前の連番だけを除外し、時刻行より後の数字は発話として残す。標準形式（`transcript.txt` + `metadata.json`）に変換して `workspace/` に出力する
6. メタデータが不足する場合（会議タイトル・日時等）はユーザーに確認する

詳細: [`references/procedures.md`](references/procedures.md)
形式判定ロジック: [`references/format-detection.md`](references/format-detection.md)

## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築 | [`references/setup.md`](references/setup.md) |
| 変換手順 | [`references/procedures.md`](references/procedures.md) |
| 形式判定ロジック | [`references/format-detection.md`](references/format-detection.md) |
