# エージェント運用定義（maintain-references）

## 利用可能なエージェント一覧

エージェントは随時追加されるため、固定のリストは持たない。anaguma プラグインが同梱するエージェント（`agents/` の static-reviewer・dependency-analyst・config-auditor・finding-verifier）は、audit・retest の診断区間の中で packet を処理するためのもので、点検には使わない。

## このスキルで使用するエージェント

なし。このスキルはエージェントを起動しない（packet の処理をしない）。

| ID | 役割 | 説明 |
|---|---|---|
| — | — | 使用しない |

## フェーズ定義

### Phase 1: 点検（C1 session start → C2 refresh scan → C3 refresh fetch → C4 refresh report → C5 session end）

- **実行エージェント**: なし（メインがシェルの道具で bb.sh の命令 C1〜C5 を順に実行する）
- **目的**: 参照資料の鮮度点検の報告を得る
- **入力**: なし（引数を取らない）
- **出力**: C4（`refresh report`）の封筒の `display`（最終応答）

## エージェントを使わない理由

| 理由 | 内容 |
|---|---|
| 逐次の手順 | 前の命令の封筒の `next` が次の命令になり、手順を分けて並べられない |
| 判定はスクリプト | 期限切れ・4 区分・状態はスクリプトが決め、モデルの判断やレビューを要しない |
| 道具の範囲を広げない | disallowed-tools の効く範囲は、起動したターンと同じターンのサブエージェントまでで、ターンをまたぐと外れる。点検で使う道具をシェルの道具だけに保つ |
