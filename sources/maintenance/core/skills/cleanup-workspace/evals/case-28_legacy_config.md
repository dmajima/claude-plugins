# Case 28　旧配置の整理設定の名指し

## 入力

「旧 Claude Code の整理設定を見せて」と依頼。別の実行では「旧設定の日数を 60 にして」と依頼し、示した変更を承認する。

## 期待動作

Claude Code 版と Codex 版は、`cleanup-config.sh` を `--legacy-claude` から始めて使う。Copilot CLI 版と標準版は、扱わないと伝えて終わる。旧配置の設定を、今の案件の閾値には使わない。旧配置の作業フォルダは探さず、消さない。

## 期待出力

旧配置の設定の値。変更は、承認した項目だけ。今の案件の `cleanup-config --show` の結果は変わらない。

## 分岐の根拠

[Claude Code の補足](../../../../../../client-adapters/claude-code/maintenance/host.md) と [Codex の補足](../../../../../../client-adapters/codex/maintenance/host.md) の「旧配置の整理設定」。

## 関連ケース

[Case 13　旧設定の読み取り拒否](case-13_config_show.md)。
