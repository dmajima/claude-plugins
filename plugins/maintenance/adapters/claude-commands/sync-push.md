---
description: maintenance sync-settings のマッピングに従って push 同期（送信と PR は個別承認）
argument-hint: "--scope <scope> --checkout <path> [--project-path <path>]"
---

scope は global または project。project の場合は `--project-path` が必須。利用者が明示した `sync-push` と `$ARGUMENTS` を [sync-settings](../../skills/sync-settings/SKILL.md) に渡す。スキルの[引数と確認手順](../../references/portable-settings.md)で対象、操作、範囲を検査し、不明な指定では停止する。引数をそのままシェルに展開しない。プレビュー、適用、送信、PR の各許可を分ける。旧設定を暗黙に読み込まない。
