# Case 10: 旧構成のプラグインの README を直す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-kit` の README の導入手順を直して」 |
| 引数 | `--plugin old-kit` |
| 既存状態 | 旧構成（`plugins/old-kit/` だけ）。Claude Code と Codex の両方に載っている |

## 期待動作

### Phase 1: 旧構成のまま直す

- `plugins/old-kit/README.md` の 1 つに、Claude Code（A〜D）と Codex の手順を分けて書く
- 差し込み位置を入れない。`client-adapters/` や `core/README.md` を作らない
- 新構成への移行は、頼まれていないので行わない

### Phase 2: 版をそろえる

- プラグインの中のファイルが変わるので、2 つの manifest の版を同じ値に上げ、ルートの README の行も合わせるよう伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `plugins/old-kit/README.md`、2 つの manifest、ルートの `README.md` の 1 行 |
| 終了状態 | 成功 |

## 分岐の根拠

`sources/<名前>/targets.json` が無い。

## 関連ケース

- [case-01](case-01_plugin_readme_new.md)（新構成の場合）
