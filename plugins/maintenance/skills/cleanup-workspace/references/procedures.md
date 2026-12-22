# 整理候補の確認手順

実行の正本は [共通の整理手順](../../../references/cleanup-preview.md)。Claude Code と Codex のどちらでも同じスクリプトと判定条件を使う。

1. 対象プロジェクトと日数・保持件数を特定する。指定がなければ共通手順の既定値を使う。対象が曖昧なら質問して解決するまで実行しない。
2. Node.js 22 以上で [cleanup-preview.mjs](../../../references/scripts/cleanup/cleanup-preview.mjs) を実行する。旧配置用の `cleanup.sh` と設定コマンドは使用しない。
3. 成功かつ `dryRun: true` の場合に限り候補・保護対象と理由を提示して終了する。失敗時は理由を伝え、結果を推測しない。

通常のプレビューは設定ファイルも削除モードも使用しない。閾値の変更または保存した値の利用を明示されたときは共通手順の cleanup-config を使う。[安全条件](safety.md)も参照。
