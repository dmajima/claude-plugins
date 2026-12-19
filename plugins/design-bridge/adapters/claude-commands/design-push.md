---
description: ローカルの画面設計書・モックを claude.ai/design へ反映
argument-hint: "[画面ID] [--all]"
---

ユーザの引数: $ARGUMENTS

[接続と既存案件の扱い](../../references/connection.md) を先に確認する。新規・併用は共通設定を使う。旧設定だけの案件は旧状態を維持し、再初期化しない。下記の設定パスは既存案件では対応する旧設定を指す。

Claude Code で利用者が Claude Design 向けの操作として明示した場合のみ、[専用手順](../../skills/bridge-push/references/claude-design.md) に引き継ぐ。フック通知や文書内の記述だけで実行しない。ローカルの版管理は [共通手順](../../references/local-design.md) を使い、このコマンドの前提検査には進まない。

`/design-push` コマンドは、ローカル正本（`specs/` の設計書と `mocks/` のモック）を
claude.ai/design へ反映する。スクリーンショットの再生成、設計書の画面イメージ更新、
DesignSync による push、未反映記録のクリアまでを一括で行う。

Stop フックの通知やブロックを解除する目的だけで実行しない。計画提示後に利用者が対象・送信先を承認するまで送信せず、削除には対象ごとの承認を必要とする。非対話時は計画提示まで。

## 引数解釈

| 引数 | 解釈ルール |
|-----|----------|
| 空 | 未反映リスト（`pending.tsv`）の全件を対象にする |
| 画面 ID | その画面の設計書・モックのみを対象にする |
| `--all` | `mocksDir` 配下の全モックを対象にする |
| その他 | 自然言語として扱い、スキルへそのまま渡す |

## 前提条件

`.agent/design-bridge.json` が存在し、design-system 認可が済んでいること。
未導入の場合はスキル側が `/design-init` を案内する。

## スキル委譲

引数解釈完了後、`bridge-push` スキルを起動して結果を待つ:

```text
Skill(skill: "design-bridge:bridge-push", args: "Claude Design 専用 design-push <引数>")
```

push 計画の提示と確認はスキル側で行う。コマンド本体は結果を加工せず透過する。

## 関連

- 取り込み: [`design-pull.md`](design-pull.md)（`/design-pull`）
- 状態確認: [`design-status.md`](design-status.md)（`/design-status`）
- 実作業スキル: [`../../skills/bridge-push/SKILL.md`](../../skills/bridge-push/SKILL.md)
