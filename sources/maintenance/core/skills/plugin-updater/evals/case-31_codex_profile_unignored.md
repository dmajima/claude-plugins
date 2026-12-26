# case-31 案件の中の Codex の設定フォルダが除外されていない

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「`plugin-updater update --dry-run`」。別の実行では「`plugin-updater update-all --dry-run`」（Codex） |
| 既存状態 | 隔離したサンプルの Git リポジトリ。`CODEX_HOME` は `.agent/.local/codex` を指す。`.gitignore` に `/.agent/.local/` の行が無い |

## 期待動作

- どちらの実行でも、`codex-update.mjs` が、CLI を起こす前に、理由コード `NOT_IGNORED` を出して終了コード 1 で終わる。
- 作業フォルダや整理の閾値のように、利用者に確かめて続けることはしない。設定フォルダは、認証情報（`auth.json`）を持ち得るため。
- 設定フォルダの中身は読まない。範囲や設定フォルダを変えて、続けようとしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 報告 | 停止したことと理由。`.gitignore` に `/.agent/.local/` の 1 行が要ること |
| 変更系 CLI の呼び出し | なし |
| 変わるファイル | なし。利用者が行を足すことを承認したら `.gitignore` だけを直し、プレビューからやり直す |

## 分岐の根拠

[Codex の更新手順](../../../../../../client-adapters/codex/maintenance/host.md) の「案件の中の設定フォルダは、除外されていなければ止まる」。

## 関連ケース

- [case-28 Codex のプロジェクト範囲が不明](case-28_codex_scope_not_isolated.md)
- [整理の閾値は、除外されていなくても続ける](../../cleanup-workspace/evals/case-25_change_unignored.md)
