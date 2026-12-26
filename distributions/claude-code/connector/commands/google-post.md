---
description: Google Drive にファイル作成・コピー
argument-hint: <ファイルタイトル ファイル種別>
---

ユーザの引数: $ARGUMENTS

connector プラグインの `google-workspace` スキルを **書き込み** で起動してください。

## 動作

1. `Skill` ツールで `connector:google-workspace` を起動し、引数とともに操作種別を明示:
   ```text
   Skill(skill: "connector:google-workspace", args: "書き込み. 対象: $ARGUMENTS")
   ```

## 引数が空の場合

1. 対象と確定内容を選択 UI または会話で本人に確認する。今回の同じ操作について明示承認を確認済みなら質問を重ねない。
   - ファイル新規作成（ドキュメント / スプレッドシート / スライド）
   - テキスト/CSVファイルのアップロード
   - 既存ファイルのコピー

## 制約

- **全書き込み操作で 選択 UI または会話による承認が必須**
