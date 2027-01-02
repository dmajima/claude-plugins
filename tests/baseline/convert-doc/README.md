# convert-doc 5.3.2 の基準

基準のコミットは main の `b6e8cfa4`、`plugins/convert-doc` の tree は `443ce364`。採取は 2026-12-27。

## 発見一覧

Windows 11 と Debian 12 で、同じ結果だった。

| ホスト | Skill | コマンド | 役割定義 |
|---|---|---|---|
| Claude Code 2.1.358 | 6 件（全て） | `add-design-html`・`add-design-pptx`・`convert-from-pptx`・`convert-html-full`・`convert-html`・`convert-pdf`・`convert-pptx` | 無い |
| Codex 0.180.0 | 6 件（全て） | 現れない | 無い |

## フック

どちらのホストにも、登録は無い。

## 設定と状態

保存先は [現行の保存先の一覧](../../../docs/restructure/inventory-storage.md) の 1.8 節にある。

## 未確認

- 実際のモデルで Skill を起動し、成果物ができること。見たのは、ホストが読み込んだと答えた一覧まで
- デスクトップアプリ、macOS
