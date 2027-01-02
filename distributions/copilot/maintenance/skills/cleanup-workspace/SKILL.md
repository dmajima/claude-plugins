---
name: cleanup-workspace
description: 対象プロジェクトの .agent/.local/work/ にある古い完了タスクを読み取り専用で確認し、明示された cleanup-config で閾値を管理する。「古い作業フォルダを整理」「掃除の候補を確認」「保護理由を表示」で使用。Use when previewing old task folders. SKIP when deleting files, updating plugins (plugin-updater) or synchronizing settings (sync-settings).
compatibility: Node.js 24 以上が要る。Git のリポジトリで、対象のルートを自動で決めるときと、整理の閾値を表示・変更するときは、Git 2.26 以上も要る。
---

# 作業フォルダの整理候補

## 責務

対象プロジェクトの完了タスクを更新日時で絞り、候補と保護理由を提示する。明示された場合に限り整理の閾値を表示・変更する。

## 責務外

ファイルの削除・移動、設定同期、旧作業領域の探索、キャッシュの整理。

## トリガー条件

作業フォルダの整理、古いタスクの一覧、掃除のドライランを依頼されたとき。

## 前提

Node.js 24 以上と対象ルート。ルートが指定されていない場合は対象プロジェクトの worktree を使用し、Git の外では今のフォルダを使用する（ホームそのものなら、対象を尋ねる）。

## 実行モード判定

通常は候補確認のみ。実削除の依頼や対象が不明な場合は範囲を説明して停止する。`cleanup-config` が明示された場合だけ [共通の整理手順](../../references/cleanup-preview.md) の設定操作を使う。コマンドの入口と、利用者への尋ね方は [ホスト別の補足](../../references/host.md) にある。

## 実行フロー

1. [共通の整理手順](../../references/cleanup-preview.md) を読み、対象ルート・日数・保持件数を確認する。`cleanup-config` の場合は設定操作だけを行い、ここで終了する。
2. このスキルの場所から [cleanup-preview.mjs](../../scripts/cleanup/cleanup-preview.mjs) を解決し、対象プロジェクトを指定して実行する。
3. JSON の `dryRun` が true であることを確認する。候補と保護対象を分けて件数、フォルダ名、保護理由を報告する。失敗した場合は候補を推測しない。

## 重要な制約

進捗本文、指定された閾値以外の設定、認証情報を出力しない。候補を削除許可として扱わない。削除用のスクリプトや別ホストの設定に切り替えない。

## 参照

- [判定条件と出力形式](../../references/cleanup-preview.md)
- [確認の手順](references/procedures.md)・[安全条件](references/safety.md)
- [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)
- [ホスト別の補足](../../references/host.md)
