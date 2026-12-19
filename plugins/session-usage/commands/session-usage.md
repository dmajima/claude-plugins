---
description: セッションのトークン消費量を表示し、コピー・再集計を対話メニューで操作
argument-hint: "[session-uuid]"
---

# /session-usage

`$ARGUMENTS` は空または UUID 1 件だけを許可する。不正なら対象を確認して停止。現在のホストと指定 ID を [usage-report](../skills/usage-report/SKILL.md) に渡し、表示後にコピー・再集計・終了を選択してもらう。自動コピー、最新セッションの推測や他ホストの探索は行わない。
