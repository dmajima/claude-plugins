# case-29 mixed package layouts

導入済みのプラグインに、パッケージの 2 つの形（標準の `plugin.json` と `.codex-plugin/plugin.json`）が混ざっていても、どちらのスキルも同じように索引に入り、推薦されることを確認する正例。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | 任意のプロンプト（`UserPromptSubmit` フックが毎ターン自動発火する） |
| 既存状態 | 標準の `plugin.json` だけを持つプラグイン、`.codex-plugin/plugin.json` だけを持つプラグイン、両方を持つプラグインを、それぞれ有効にしてある。議事録を作るスキルは、そのうちの 1 つにある |
| モード | 非対話（自動） |

## トリガープロンプト

```text
会議の文字起こしから議事録を作って
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | セッションの開始時に、有効なプラグインの導入先を 1 つずつ読む |
| 2 | Codex では、`codex_registry.selection_for()` が、公開されているスキルの範囲を manifest から決める。Claude Code では、導入先の `skills/` を読む |
| 3 | どの形のプラグインのスキルも、同じ規則で索引に入る |
| 4 | 入力に合うスキルを、プラグインの形に関わらず推薦する |

## 期待出力

| パッケージの形（Codex） | 索引に入るスキル |
|-------|------|
| 標準の `plugin.json` だけ | `skills/` の全部 |
| `.codex-plugin/plugin.json` だけ | `skills` で選んだもの（全部か、1 つ） |
| 両方 | `.codex-plugin/plugin.json` が選んだもの。ホストがどちらを読んでも提供されるものに限る |
| ルートの `plugin.json` が標準の `$schema` を持たない | manifest とみなさない。`.codex-plugin/plugin.json` で決める |
| どちらかの manifest を読めない、名前が違う、標準の版が 1.0.0 でない | そのプラグインを入れない。ほかのプラグインは入る |
| 同じプラグインの版が 2 つ以上ある | 入れない |

## 分岐の根拠

`scripts/routing/codex_registry.py` の `selection_for()` と `registry()`。マーケットプレイスは、プラグインごとに形を移すため、利用者の端末では 2 つの形が並ぶ。片方しか読めないと、移ったプラグインの推薦が黙って消える。

## 関連ケース

- `case-01_rebuild` — 索引の再構築
- `case-05_diag_no_recommendation` — 推奨が出ないときの切り分け
- `case-27_index_name_tamper` — 索引の名前と実インストールの照合

## 備考

- 手動の検索（`suggest-skill`）でカタログの参照先が混ざる場面は、同スキルの評価例 case-05 にある
- 自動の試験は `tests/v100/plugins/skill-router/layouts.test.mjs` と `test_codex_registry.py`
