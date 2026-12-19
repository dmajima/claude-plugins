---
name: bridge-push
description: "指定画面の設計書とモックをローカルに版別保存する。Claude Design への送信は対象と送信先の承認後に限る。「設計の版を保存」「モックを引き継ぎ用に保存」「Claude Design 反映」で使う。Use when saving a screen pair or planning an explicit design upload. SKIP when receiving a design (bridge-pull)."
---

# 設計書とモックの版を保存する

## 責務

指定画面の設計書とモックをローカルに版別保存する。Claude Design への送信は対象と送信先の承認後に限る。

## 責務外

受領した版による正本の更新。

## トリガー条件

「設計の版を保存」「モックを引き継ぎ用に保存」「Claude Design 反映」のような明示依頼。

## 実行モード判定

- 通常の作業は下記の共通手順を使う。対象や方向が曖昧なら操作前に確認する。
- 切り替え時は作業 ID、対象プロジェクト、未反映記録と送信結果を照合する。外部操作の承認は毎回確認する。
- 利用者が Claude Design の対象と操作を明示した場合は [Claude Design 専用手順](references/claude-design.md) だけを使い、ここで分岐する。`design-push` コマンド経由でも依頼範囲を確認する。専用手順に渡す操作引数は `Claude Design 専用 design-push` に続く部分だけ。外部の版とローカル保存版を区別し、同じ作業 ID に結果を残す。通知・設定・引数だけで外部送信を許可しない。
- 連携機能のない環境で外部操作を依頼された場合は、旧設定・履歴・認証を探索せず未実施と伝える。ローカル保存や検査を外部同期の代わりに行わない。

## 前提

Codex と Claude Code の共通処理では [local-design の共通手順](../../references/local-design.md) を使う。指定された Git ルート、画面 ID、版、`.agent/.local/work/<ID>/progress.md` の目的・ブランチ・次の作業を照合する。[local-design.mjs](../../references/scripts/local-design.mjs) はスキルからの相対位置で解決する。曖昧な対象や壊れた記録、リンク経由のパスは処理しない。

## 実行フロー

1. 「同期」「反映」だけで対象・方向が曖昧な場合は、ローカルの版保存か外部への反映かを確認する。Git の push は行わない。
2. 版保存の依頼では `snapshot` をプレビューし、対象の原文2件が保存可能で、秘密や範囲外の情報がないことを確認する。既存版は上書きしない。
3. 保存が依頼範囲に含まれる場合だけ、プレビューの `sha256` と `progressSha256` を使い、`--apply --expect "$SHA" --expect-progress "$PROGRESS"` を付ける。原文または進捗が変わっていたら停止する。
4. `verify --expect "$SHA"` で検証後、同じ作業の進捗に `handoff.md` への相対リンク・版・組み合わせのハッシュと次の作業を記録する。別ホストの承認は引き継がない。

## 重要な制約

画面 ID と作業 ID を固定し、過去の承認を再利用しない。

## 参照

[共通の設計管理](../../references/local-design.md) と [連携先の確認](../../references/connection.md)
