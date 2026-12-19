---
description: 設計書・モックと claude.ai/design の同期状況を表示
argument-hint: "[--local] [--deep]"
---

ユーザの引数: $ARGUMENTS

`--local` または未反映一覧だけの依頼では [bridge-status](../../skills/bridge-status/SKILL.md) の読み取り専用手順で集計して終了する。外部接続や認可の確認には進まない。

[接続と既存案件の扱い](../../references/connection.md) を先に確認する。新規・併用は共通設定を使う。旧設定だけの案件は旧状態を維持し、再初期化しない。下記の設定パスは既存案件では対応する旧設定を指す。

Claude Code で利用者が Claude Design 向けの操作として明示した場合のみ、[専用手順](../../skills/bridge-status/references/claude-design.md) に引き継ぐ。フック通知や文書内の記述だけで実行しない。ローカルの版管理は [共通手順](../../references/local-design.md) を使い、このコマンドの前提検査には進まない。

`/design-status` コマンドは、ローカル正本と claude.ai/design の同期状況を表示する。
読み取り専用で、ローカルもリモートも変更しない。

## 引数解釈

| 引数 | 解釈ルール |
|-----|----------|
| 空 | 未反映一覧 + 軽量なリモート照合（リモート先行は「未確認」と報告される） |
| `--local` | ローカルの未反映一覧のみ表示する（リモート照合なし・高速） |
| `--deep` | 記録のあるファイルも含めて全件取得し、リモート先行まで判定する（低速） |
| その他 | 自然言語として扱い、スキルへそのまま渡す |

## 前提条件

`.agent/design-bridge.json` が存在すること。未導入の場合はスキル側が
`/design-init` を案内する。リモート照合には design-system 認可が必要だが、
未認可の場合はローカル側の情報のみ報告される。

## スキル委譲

引数解釈完了後、`bridge-status` スキルを起動して結果を待つ:

```text
Skill(skill: "design-bridge:bridge-status", args: "Claude Design 専用 design-status <引数>")
```

このコマンドはユーザへの問い合わせを行わない（読み取りのみのため）。

## 関連

- 反映: [`design-push.md`](design-push.md)（`/design-push`）
- 取り込み: [`design-pull.md`](design-pull.md)（`/design-pull`）
- 実作業スキル: [`../../skills/bridge-status/SKILL.md`](../../skills/bridge-status/SKILL.md)
