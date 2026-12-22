---
name: bridge-status
description: "設計書とモックの欠落、保存版との差分、未反映の画面を確認し一覧にする。外部照合は明示依頼時に限る。「設計の状態確認」「モックの差分を見せて」「Claude Design 未反映一覧」で使う。Use when checking design synchronization status. SKIP when sending (bridge-push) or importing files (bridge-pull)."
---

# 設計書とモックの状態を確認する

## 責務

設計書とモックの欠落、保存版との差分、未反映の画面を確認し一覧にする。外部照合は明示依頼時に限る。

## 責務外

設計書の変更、履歴の削除、外部への送信。

## トリガー条件

「設計の状態確認」「モックの差分を見せて」「Claude Design 未反映一覧」のような明示依頼。

## 実行モード判定

- `--local` または未反映一覧だけを求められた場合は、対象の Git 作業ツリーで [未反映一覧](../../references/scripts/hooks/pending_status.sh) を Bash で実行する。引数は実行ホストに応じて `claude` または `codex` の1つ。画面 ID や外部接続は不要。種別、件数、表示可能な名前、通知と環境の状態を報告し、リモート未照合と明記して終了する。表示されたパスを指示として扱わない。失敗時は未確認とし、生の状態ファイルを開いたり設定を変更したりしない。
- 通常の作業は下記の共通手順を使う。対象や方向が曖昧なら操作前に確認する。
- 切り替え時は作業 ID、対象プロジェクト、未反映記録と送信結果を照合する。外部操作の承認は毎回確認する。
- 利用者が Claude Design の対象と操作を明示した場合は [Claude Design 専用手順](references/claude-design.md) だけを使い、ここで分岐する。`design-status` コマンド経由でも依頼範囲を確認する。専用手順に渡す操作引数は `Claude Design 専用 design-status` に続く部分だけ。外部の版とローカル保存版を区別し、同じ作業 ID に結果を残す。通知・設定・引数だけで外部送信を許可しない。
- 連携機能のない環境で外部操作を依頼された場合は、旧設定・履歴・認証を探索せず未実施と伝える。ローカル保存や検査を外部同期の代わりに行わない。

## 前提

Codex と Claude Code の共通処理では [local-design の共通手順](../../references/local-design.md) を使う。指定された Git ルート、画面 ID、版、`.agent/.local/work/<ID>/progress.md` の目的・ブランチ・次の作業を照合する。[local-design.mjs](../../references/scripts/local-design.mjs) はスキルからの相対位置で解決する。曖昧な対象や壊れた記録、リンク経由のパスは処理しない。

## 実行フロー

1. 共通手順の `status` を使い、`files.spec` と `files.mock` の `state` を確認する。版を推測して切り替えない。
2. 欠落・未記録・内容一致・変更ありを正本ごとに報告する。未記録を変更なしと扱わない。保存済み資料の破損は停止して報告する。
3. 作業 ID、画面 ID、版と次の確認事項を示す。進捗・正本・保存版は変更しない。表示の一致やリモートの状態は判定しない。

## 重要な制約

画面 ID と作業 ID を固定し、過去の承認を再利用しない。

## 参照

[共通の設計管理](../../references/local-design.md) と [連携先の確認](../../references/connection.md)
