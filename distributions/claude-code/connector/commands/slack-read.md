---
description: Slack のチャンネル・メッセージ・ユーザーを検索・読取
argument-hint: <チャンネル名 or 検索クエリ or ユーザー名>
---

ユーザの引数: $ARGUMENTS

connector プラグインの `slack` スキルを **読み取り** で起動してください。

## 動作

1. `Skill` ツールで `connector:slack` を起動し、引数とともに操作種別を明示:
   ```text
   Skill(skill: "connector:slack", args: "読み取り. 対象: $ARGUMENTS")
   ```

## 引数が空の場合

1. 対象と確定内容を選択 UI または会話で本人に確認する。今回の同じ操作について明示承認を確認済みなら質問を重ねない。
   - チャンネル検索
   - メッセージ検索
   - チャンネルのメッセージ読取
   - ユーザー検索

## 制約

- 読み取り専用（書き込み操作は `/connector:slack-post` を使用）
- プライベートチャンネル・DM の検索はユーザー同意を確認
