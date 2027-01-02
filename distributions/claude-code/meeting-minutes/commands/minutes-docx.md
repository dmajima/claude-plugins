---
description: 議事録を Word（docx）形式で作成する（フルパイプライン実行）
argument-hint: "[ailead共有URL / VTT・SRT・TXTのパス / 貼り付けテキスト]"
---

# 議事録作成（Word 出力）

議事録をフルパイプラインで作成し、**Word（docx）形式**で出力する。

## 引数

`$ARGUMENTS` には以下のいずれかを指定可能:

- ailead 共有 URL（`https://dashboard.ailead.app/share/...`）
- VTT/SRT/TXT ファイルパスまたは貼り付けテキスト
- 空（対話的に入力方法を選択）

## 実行フロー

[共通の通し手順](../references/work.md)に従い、`meeting-minutes:minutes-composer` に `minutes-docx` と受け取った引数を渡す。再開時は同じ作業 ID を使う。取得、突合、出力は各工程で承認と入力を照合し、未実施の工程を完了扱いにしない。
