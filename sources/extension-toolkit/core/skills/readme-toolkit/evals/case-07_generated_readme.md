# Case 07: 配布物の README を直すよう頼まれる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`distributions/codex/dev-toolkit/README.md` の誤字を直して」 |
| 引数 | なし |
| 既存状態 | 新構成。誤字は、`core/README.md` から来た文にある |

## 期待動作

### Phase 1: 元を探す

- 指定されたファイルは生成物で、直しても次の生成で消えると伝える
- 誤字のある文が、`core/README.md`・`readme.md`・生成された表のどれから来たかを突き止める

### Phase 2: 元を直す

- `core/README.md` を直す。ほかの配布先の README も同じように変わることを伝える
- 版を上げて `build` する。カタログに載せているプラグインなら、実測がやり直しになることを先に伝え、今直すか、ほかの直しとまとめるかを尋ねる

生成された表の誤りなら、`adapter.json` か `targets.json` の値が元なので、`plugin-toolkit` に渡す。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/README.md`、版、4 つまでの配布物、対応表 |
| しないこと | `distributions/` の直接の編集 |
| 終了状態 | 成功 |

## 分岐の根拠

直すよう頼まれたファイルが `distributions/` の下にある。

## 関連ケース

- [case-01](case-01_plugin_readme_new.md)（元の側を直す場合）
