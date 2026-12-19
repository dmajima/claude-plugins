---
description: 現在のプロジェクトの Project / Local スコーププラグインを最新化
argument-hint: "[--dry-run]"
---

ユーザの引数: $ARGUMENTS

`/update` コマンドは、**現在のプロジェクト** の Project / Local スコーププラグインのみを
更新する。マーケットプレイス更新・User スコープ更新は行わない。

利用中のホスト全体を更新したい場合は `/maintenance:update-all` を使用する。

## 引数解釈

| 引数 | 解釈ルール |
|-----|----------|
| 空 | `mode = normal` |
| `--dry-run` | `mode = dry-run` |

## 前提条件

git リポジトリ配下で実行されている必要がある。リポジトリ外で実行された場合、
スキル側の Phase A-Repo でエラーが返される（コマンド側では事前検証を行わない。ADR-PU-008 の
行数制約との整合のため、前提条件の検証はスキル側に委譲する設計）。

## スキル委譲

`maintenance:plugin-updater` に `update` と検査済みの引数を渡す。対象・除外・結果を提示し、適用には今回の明示承認が必要。`--dry-run` では適用しない。

## 関連

- 全プロジェクト一括更新: [`update-all.md`](update-all.md)（`/update-all`）
- 実作業スキル: [`../../skills/plugin-updater/SKILL.md`](../../skills/plugin-updater/SKILL.md)
- 設計判断記録: [`../../skills/plugin-updater/references/architecture-decisions.md`](../../skills/plugin-updater/references/architecture-decisions.md)（ADR-PU-015: target パラメータ導入）
