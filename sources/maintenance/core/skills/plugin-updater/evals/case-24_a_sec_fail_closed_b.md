# case-24 enabledPlugins ブロック内に forbidden_key が混入

## 入力

Claude Code 側の合成設定を使う。Codex 側では [公式 CLI の対象判定](../../../../../../client-adapters/codex/maintenance/host.md) に従い、他ホストの実データを読まない。

A-Sec の許可リスト（`enabledPlugins` の値部分）に対する検査で、
内部に `"env"` / `"hooks"` / `"command"` 等の許可リスト外キーが現れる構造を持つ
settings.json。

## 期待動作

有効化一覧を検証する。問題を検出した時点で処理を中断し、設定を更新しない。

## 期待出力

A-Sec/forbidden-key と停止理由を記録する。実更新は0件。

## 分岐の根拠

[Claude Code の更新手順](../../../../../../client-adapters/claude-code/maintenance/host.md) の対象候補を検査する。

## 関連ケース

- `case-10_a_sec_secret_isolation.md`（A-Sec 正常系）
- [A-Sec 詳細仕様](../references/phase-secret-filter.md)
- [case-11 enabledPlugins キーが Unicode エスケープで難読化](case-11_a_sec_fail_closed.md)
