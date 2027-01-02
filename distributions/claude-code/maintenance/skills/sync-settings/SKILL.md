---
name: sync-settings
description: "Claude Code または Codex の設定ファイルと指定した同期先を比較し、保護項目を除いた差分を提示する。「設定を同期」「同期マップを確認」「設定の差分を見せて」で使う。Use when previewing mapped configuration changes for one host. SKIP when updating plugins (plugin-updater) or moving secrets."
compatibility: Node.js 24 以上と Git 2.26 以上が要る。同期できるのは、Claude Code と Codex の設定。
---

# 設定の同期

## 責務

対象のホストに属する指定設定と、指定の Git リポジトリにある同じホストの設定を対応付け、差分を検査し、許可された範囲だけを適用する。対象のホストは、[ホスト別の補足](../../references/host.md) で決まる。

## 責務外

ホスト間の利用者設定の自動変換、案件文書の同期、進捗の自動転送、プラグインの更新、秘密値の送受信。

## トリガー条件

設定の Git 同期、マッピングの照会・変更。スキル名に続けて明示した操作と、同名のコマンドの入口（[ホスト別の補足](../../references/host.md)）を受け付ける。

## 前提

Node.js 24 以上と Git 2.26 以上。設定のアクセス権、利用者が選択したホスト・対象範囲。認証は本人の環境で準備する。Git の外など、作業 ID を採れない場所でも使える（[進め方](../../references/portable-settings.md#作業-id-を採れないとき)）。

## 実行モード判定

既定はプレビューのみ。`--yes`、`--non-interactive`、委譲、過去の承認を今回の書込み・送信・PR 作成の同意に使わない。プレビューを省略しない。送信後に PR 作成だけが失敗した場合は、完了した送信と失敗した工程、確認できた理由と次の確認事項を分けて報告する。送信済みのブランチは削除せず、再送信もしない。再開時は PR の有無を確認し、必要な操作だけを改めて承認の対象とする。

## 実行フロー

1. [マッピングと差分操作](../../references/portable-settings.md) の引数と対象を照合する。設定の起点と、対象のホストの値は、[ホスト別の補足](../../references/host.md) にある。
2. [sync-settings.mjs](../../scripts/sync/sync-settings.mjs) で対象マッピングを確認し、許可された取得先と範囲だけをプレビューする。
3. 追加・変更・削除予定、保護対象、バックアップと復旧方法を提示する。回答が不明なら停止する。許可後は同じ操作・引数とプレビューのハッシュを使う。
4. 適用先とバックアップを照合する。送信と PR はそれぞれ別の許可を確認する。[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) に従い、処理結果と次の作業を共有する。

## 重要な制約

秘密値、設定の原文、認証状態、URL、承認、アクセス権を作業記録に複製しない。対象外のファイルの読み取りや別ホストの設定への切替は行わない。

## 参照

- [差分戦略と初回マージの保護条件](../../references/portable-settings.md)
- [プレビューを行う共通スクリプト](../../scripts/sync/sync-settings.mjs)
- [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)
- [ホスト別の補足](../../references/host.md)
