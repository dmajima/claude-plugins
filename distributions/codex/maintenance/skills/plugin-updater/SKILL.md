---
name: plugin-updater
description: "利用中のホストのプラグイン更新候補と対象一覧を確認し、承認された範囲で更新する。「プラグインを更新」「更新候補を確認」「全プラグインを更新」で使う。Use when checking or applying plugin updates for the active host. SKIP when synchronizing settings (sync-settings) or publishing."
compatibility: Node.js 24 以上と、更新するホスト（Claude Code か Codex）の CLI が要る。案件だけを更新するときは、Git のリポジトリと、Git 2.26 以上も要る。
---

# インストール済みプラグインの更新

## 責務

利用中のホストだけで登録済みマーケットプレイスと有効なプラグインを確認し、指定範囲で更新、結果確認、失敗時の再試行を行う。

## 責務外

拡張の編集・生成・公開は extension-toolkit が担当する。設定の同期には `sync-settings`、作業整理には `cleanup-workspace` を使う。

## トリガー条件

`update` は現在のプロジェクトだけ、`update-all` は全体。スキル名に続けて明示した同名の操作と、[ホスト別の補足](../../references/host.md) にあるコマンドの入口を受け付ける。対象の省略、不一致、重複、曖昧な更新依頼では範囲を確認してから進む。

## 前提

Node.js 24 以上、現在のホストの公式 CLI と実行対象へのアクセス権限。質問には選択 UI または会話を使う。確認を取れないときは変更を実行しない。Node.js を使えないときは、設定のファイルを直に読んで代えず、更新できないことと要るものを伝えて終わる。

## 実行モード判定

`--dry-run` はプレビューのみ。通常モードも最初に対象を列挙して利用者の明示承認を受ける。委譲や過去の更新許可は今回の承認に使わない。

## 実行フロー

1. `update` → `target=current-project`、`update-all` → `target=all` と解釈し、不明な引数は拒否する。対象のホストを切り替えない。
2. [ホスト別の補足](../../references/host.md) の「更新」にある、公式 CLI の手順だけを使う。対象が対応しないスコープなら全体に拡大せず停止する。
3. プレビューにホスト・スコープ・対象名・無効または未登録で除外した件数を示す。適用前に再確認し、変更があればプレビューからやり直す。
4. 実行後の状態を照合し、成功・失敗・スキップ・不明を区別する。失敗した分に限り利用者が選んだ対象を再検査し、明示承認で最大 1 回再試行する。再起動が必要なら案内する。

## 重要な制約

CLI の生出力、設定全文、URL、利用者のパス、認証情報は表示しない。アンインストール・履歴の巻き戻し・キャッシュの手動書換えは行わない。作業を交代するときは、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で、同じ作業の `progress.md` に確認済み範囲、結果、次工程だけを記録する。作業 ID を採れない場所（Git の外など）でも、更新の手順と承認は変わらない。記録を残せず、引き継げないことを伝え、同じ内容を会話で返す。別ホストで未確認の更新を完了扱いにしない。

## 参照

- [ホスト別の補足](../../references/host.md)　対象範囲と、公式 CLI の手順
- [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)

次は、ホスト別の補足が「段階別の更新手順」を使うと書いているホストだけで読む。

- [段階別の更新手順](references/phase-flow.md)・[横断ルール](references/cross-cutting-rules.md)・[出力の機密情報の保護](references/output-sanitization.md)
- [結果の書式](references/output-formats.md)・[エラーの表示](references/output-errors.md)
- [結果の分類と中断条件](references/adr-005-006.md)・[設計判断の一覧](references/architecture-decisions.md)
