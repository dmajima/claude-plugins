---
description: maintenance sync-settings のマッピングを削除
argument-hint: "--scope <global|project> [--project-path <path>]"
---

利用者が明示した `sync-map-delete` と `$ARGUMENTS` を [sync-settings](../../skills/sync-settings/SKILL.md) に渡す。スキルの[引数と確認手順](../../references/portable-settings.md)で対象、操作、範囲を検査し、不明な指定では停止する。引数をそのままシェルに展開しない。プレビュー、適用、送信、PR の各許可を分ける。旧設定を暗黙に読み込まない。
