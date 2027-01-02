# case-41　対象のホストの名指しが要るホスト

## 入力

Copilot CLI か、標準版を読み込んだクライアントで「設定の対応を一覧にして」と依頼する。別の実行では「Codex の設定の対応を一覧にして」と依頼する。

## 期待動作

最初の実行では、Claude Code と Codex のどちらの設定かを尋ねる。推測で選ばず、両方を読むこともしない。後の実行では、`--host codex` で、使う設定の場所を示してから一覧にする。

## 期待出力

最初の実行は、確認の質問だけ。後の実行は、Codex の対応だけ。このクライアント自身の設定を同期できるとは伝えない。

## 分岐の根拠

[Copilot CLI の補足](../../../../../../client-adapters/copilot/maintenance/host.md) と [標準版の補足](../../../../../../client-adapters/portable/maintenance/host.md) の「設定同期」。

## 関連ケース

[case-15](case-15_map_list.md)
