# case-29 Codex 全体更新の確認

## 入力

合成の導入済み一覧に有効・無効・未導入の項目を置き、update-all のプレビューを指定する。

## 期待動作

導入済みかつ有効な登録だけを候補にする。既存の承認情報を参照しない。

## 期待出力

対象 ID と適用前のプレビュー。実際の更新は0件。

## 分岐の根拠

[Codex の更新手順](../../../../../../client-adapters/codex/maintenance/host.md) ではプロフィールと導入状態を先に検証する。

## 関連ケース

[case-28 Codex のプロジェクト範囲が不明](case-28_codex_scope_not_isolated.md)
