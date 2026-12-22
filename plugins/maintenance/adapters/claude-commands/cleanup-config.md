---
description: maintenance cleanup-workspace の閾値設定を表示・変更
argument-hint: "[--show | --set-days N | --set-keep-recent N | --reset]"
---

`cleanup-config` と `$ARGUMENTS` を [cleanup-workspace](../../skills/cleanup-workspace/SKILL.md) に渡し、[閾値の手順](../../references/cleanup-preview.md)に従う。指定がないときは現在値だけを確認する。利用者の回答を確認するまで変更しない。旧設定の変更は利用者が明示した場合にだけ旧配置を対象にする。引数の直接展開・タスクの削除は行わない。

稼働中と判定する時間の変更には `--set-active-session-minutes N` を指定する。5 分未満は受け付けない。
