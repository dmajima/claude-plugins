# case-28 Codex のプロジェクト範囲が不明

## 入力

通常のプロフィールで update のみを依頼する。

## 期待動作

案件に分離した既存のプロフィールを証明できないため全体更新に切り替えない。

## 期待出力

対象の限定不可と更新件数0件。

## 分岐の根拠

[Codex の更新手順](../../../../../../client-adapters/codex/maintenance/host.md) ではプロフィールと導入状態を先に検証する。

## 関連ケース

[case-29 Codex 全体更新の確認](case-29_codex_preview_only.md)
