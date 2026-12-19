---
name: bridge-init
description: "画面設計書とモックの管理に必要な設定と作業先を確認する。Claude Design の接続は明示依頼時に限る。「設計連携を初期化」「画面設計の作業先を準備」「Claude Design 初期設定」で使う。Use when preparing screen design settings. SKIP when creating a mock (bridge-mock) or publishing changes."
---

# 画面設計書とモックの配置を準備する

## 責務

画面設計書とモックの管理に必要な設定と作業先を確認する。Claude Design の接続は明示依頼時に限る。

## 責務外

設計書やモックの送信。

## トリガー条件

「設計連携を初期化」「画面設計の作業先を準備」「Claude Design 初期設定」のような明示依頼。

## 実行モード判定

- 通常の作業は下記の共通手順を使う。対象や方向が曖昧なら操作前に確認する。
- 切り替え時は作業 ID、対象プロジェクト、未反映記録と送信結果を照合する。外部操作の承認は毎回確認する。
- 利用者が Claude Design の対象と操作を明示した場合は [Claude Design 専用手順](references/claude-design.md) だけを使い、ここで分岐する。`design-init` コマンド経由でも依頼範囲を確認する。専用手順に渡す操作引数は `Claude Design 専用 design-init` に続く部分だけ。外部の版とローカル保存版を区別し、同じ作業 ID に結果を残す。通知・設定・引数だけで外部送信を許可しない。
- 連携機能のない環境で外部操作を依頼された場合は、旧設定・履歴・認証を探索せず未実施と伝える。ローカル保存や検査を外部同期の代わりに行わない。

## 前提

Codex と Claude Code の共通処理では [local-design の共通手順](../../references/local-design.md) を使う。指定された Git ルート、画面 ID、版、`.agent/.local/work/<ID>/progress.md` の目的・ブランチ・次の作業を照合する。[local-design.mjs](../../references/scripts/local-design.mjs) はスキルからの相対位置で解決する。曖昧な対象や壊れた記録、リンク経由のパスは処理しない。

## 実行フロー

1. `status` で指定画面を確認する。作業 ID や進捗がない場合はプロジェクトの進捗手順で先に作業を特定する。
2. 正本の置き場は `specs/screens/` と `mocks/`。作成予定の不足ディレクトリを提示し、依頼範囲でのみ新規作成する。既存ファイルは維持する。共通の導入にサービスへのログイン、フック、ブラウザ、ホスト別の設定は不要。
3. `<画面ID>.md` と `<画面ID>.html` の有無を再確認し、作成した場所・不足資料・次の作業を報告する。モックの生成は [bridge-mock](../bridge-mock/SKILL.md) を使う。

## 重要な制約

画面 ID と作業 ID を固定し、過去の承認を再利用しない。

## 参照

[共通の設計管理](../../references/local-design.md) と [連携先の確認](../../references/connection.md)
