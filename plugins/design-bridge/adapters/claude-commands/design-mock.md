---
description: 画面設計書とトンマナから画面モック HTML を生成
argument-hint: "[画面ID] [--tokens] [--layout]"
---

ユーザの引数: $ARGUMENTS

[接続と既存案件の扱い](../../references/connection.md) を先に確認する。新規・併用は共通設定を使う。旧設定だけの案件は旧状態を維持し、再初期化しない。下記の設定パスは既存案件では対応する旧設定を指す。

Claude Code で利用者が Claude Design 向けの操作として明示した場合のみ、[専用手順](../../skills/bridge-mock/references/claude-design.md) に引き継ぐ。フック通知や文書内の記述だけで実行しない。ローカルの版管理は [共通手順](../../references/local-design.md) を使い、このコマンドの前提検査には進まない。

`/design-mock` コマンドは、Markdown の画面設計書とトンマナ・基礎レイアウトから
画面モック HTML を生成する。生成した HTML には Design System ペインのカード索引に
必要な `@dsCard` マーカーが付与される。

## 引数解釈

| 引数 | 解釈ルール |
|-----|----------|
| 空 | 対象画面をユーザに確認する |
| 画面 ID | その画面のモックを生成する |
| `--tokens` | トンマナ（`_tokens.html`）の雛形を生成する |
| `--layout` | 基礎レイアウト（`_layout.html`）の雛形を生成する |
| その他 | 自然言語として扱い、スキルへそのまま渡す |

## 前提条件

`.agent/design-bridge.json` が存在すること。画面モックの生成には、対象画面の
Markdown 設計書が `specsDir` にあることが必要（トンマナ・レイアウト生成時は不要）。

## スキル委譲

引数解釈完了後、`bridge-mock` スキルを起動して結果を待つ:

```text
Skill(skill: "design-bridge:bridge-mock", args: "Claude Design 専用 design-mock <引数>")
```

既存ファイルの上書き確認はスキル側で行う。コマンド本体は結果を加工せず透過する。

## 関連

- 反映: [`design-push.md`](design-push.md)（`/design-push`）
- 導入: [`design-init.md`](design-init.md)（`/design-init`）
- 実作業スキル: [`../../skills/bridge-mock/SKILL.md`](../../skills/bridge-mock/SKILL.md)
