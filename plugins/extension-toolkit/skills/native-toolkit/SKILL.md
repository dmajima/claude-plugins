---
name: native-toolkit
description: Claude Code と Codex 向けのプラグインや共通スキルを作成し、ローカルカタログと版、README、フックの分離を検査する。「両対応で作成」「Codex 用に生成」「掲載内容を確認」の依頼に使う。Use when generating plugins or checking local catalogs. SKIP when publishing remotely (marketplace-publish).
---

# プラグインの生成と検査

`extension` の依頼は [拡張別の手順](../../references/authoring.md) で種別に対応するスキルへ渡す。未指定なら目的を確認する。

## 責務

プラグイン・共通スキルの雛形、ホスト別の配布設定、生成するスキル用の進捗テンプレートを作成し、変更対象を検査する。

## 責務外

外部への公開、削除、インストール、認証、個人設定の編集、案件のハーネスの初期化・同期・移行。コマンド、エージェント、フックの自動移植も行わない。

## トリガー条件

プラグインの新規作成、スキル追加、カタログ登録、配布物の検査を依頼されたときに使う。

## 前提

Node.js 22 以上、Git、対象ルート。新規作成では名前・作者・目的を確定する。作成先とインストール先を区別する。

## 実行モード判定

未指定の操作はプレビュー。変更対象や入力に不足がある場合は処理を止めて確認する。

## 実行フロー

1. [共通の生成手順](../../references/native.md) を読み、このスキルの位置から `../../references/scripts/native/` を解決する。
2. 検査だけなら `check.mjs` を実行する。それ以外は `scaffold.mjs` の `create`、`add-skill`、`register`、`sync-readme` を依頼の範囲で選び、まずプレビューする。
3. 適用を依頼された場合に限り `--apply` を使う。混在・競合・基準の不一致は停止して報告する。雛形を具体的な入出力・停止条件に合わせ、同梱資料だけで処理が完結することを確かめる。
4. 既存の版・README を同期し、静的検査と必要な動作試験を行う。対象、変更ファイル、検査結果、未検証項目を分けて報告する。

## 重要な制約

新規の既定は両対応。既存のホスト範囲は維持する。カタログ登録は明示されたホストだけに行う。既存のタスクは同じ `.agent/.local/work/` 内の `progress.md` を使い、利用者の履歴や権限は引き継がない。

## 参照

[生成・登録](../../references/scripts/native/scaffold.mjs) と [静的検査](../../references/scripts/native/check.mjs) は両ホストで共通。
