---
description: 公式 CLI でマーケットプレイス・プラグインを全プロジェクト一括最新化
argument-hint: "[--dry-run]"
---

ユーザの引数: $ARGUMENTS

`/update-all` コマンド本体は **トリガーと引数解釈のみ** を担当し、実作業は
`plugin-updater` スキルへ委譲する（責務分離 ADR-PU-001 / ADR-PU-008）。

利用中のホストで登録済みのマーケットプレイスと有効なプラグインを対象にする。
現在のプロジェクトだけを更新したい場合は `/maintenance:update` を使用する。

## 引数解釈

| 引数 | 解釈ルール |
|-----|----------|
| 空 | `mode = normal` |
| `--dry-run` | `mode = dry-run` |

## スキル委譲

`maintenance:plugin-updater` に `update-all` と検査済みの引数を渡す。対象・除外・結果を提示し、適用には今回の明示承認が必要。`--dry-run` では適用しない。

## 関連

- 現在のプロジェクトのみ更新: [`update.md`](update.md)（`/update`）
- 実作業スキル: [`../../skills/plugin-updater/SKILL.md`](../../skills/plugin-updater/SKILL.md)
- 設計判断記録: [`../../skills/plugin-updater/references/architecture-decisions.md`](../../skills/plugin-updater/references/architecture-decisions.md)
- [ホスト別の更新範囲](../../references/hosts/claude-code.md)
