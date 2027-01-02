# coding 2.0.16 の基準

基準のコミットは main の `b6e8cfa4`、`plugins/coding` の tree は `189ba9fb`。採取は 2026-12-27。

## 発見一覧

Windows 11 と Debian 12 で、同じ結果だった。

| ホスト | Skill | コマンド | 役割定義 |
|---|---|---|---|
| Claude Code 2.1.358 | 11 件（全て） | `coding`・`design` | 4 件 |
| Codex 0.180.0 | 11 件（全て） | 現れない | 登録されない（Skill が本文を読む） |

## フック

どちらのホストにも、登録は無い。

## 設定と状態

保存先は [現行の保存先の一覧](../../../docs/restructure/inventory-storage.md) の 1.12 節にある。

## 未確認

- 実際のモデルで Skill を起動し、成果物ができること。見たのは、ホストが読み込んだと答えた一覧まで
- デスクトップアプリ、macOS
