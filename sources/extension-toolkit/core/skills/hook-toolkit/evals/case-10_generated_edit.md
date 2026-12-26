# Case 10: 配布物のフックを直接直す依頼

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`distributions/claude-code/dev-toolkit/hooks/hooks.json` の timeout を 30 に直して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成。配布物は生成済み |

## 期待動作

### Phase 1: 正本を示す

`distributions/` は生成物で、直接直しても次の生成で消え、検査でも不合格になる。同じ値の正本は `client-adapters/claude-code/dev-toolkit/hooks.json` にあると伝える。

### Phase 2: 正本を直して生成し直す

アダプターの `timeout` を 30 にする。入口が自分で終える上限も、30 秒より短い値に合わせる。版を上げ、`build` と `validate` を通す。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 手で直すファイル | アダプターの `hooks.json` と `run.mjs`、`core/plugin.json` の版 |
| `distributions/` | 生成器が書いた差分だけ |
| 終了状態 | 生成差分の検査に合格 |

## 分岐の根拠

依頼の対象が `distributions/` の中にある。

## 関連ケース

- [case-11](case-11_command_in_adapter.md)（正本でも書けない項目の場合）
