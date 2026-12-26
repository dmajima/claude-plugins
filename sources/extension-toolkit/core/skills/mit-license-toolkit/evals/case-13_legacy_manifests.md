# Case 13: 旧構成のプラグインに付ける

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-kit` に MIT を設定して。著作権者は Acme Corp、年は 2026」 |
| 引数 | なし |
| 既存状態 | 旧構成（`plugins/old-kit/` だけ）。Claude Code と Codex の manifest があり、片方だけ `license` が別の値。manifest は CRLF |

## 期待動作

### Phase 1: 旧構成のまま直す

- `LICENSE` と 2 つの manifest をまとめて示し、1 回の承認で適用する
- 元の改行（CRLF）を保つ
- 片方の manifest しか無いプラグインなら、無い側を作らない

### Phase 2: 照合と版

- 2 つの manifest の `license` がどちらも `MIT` であることを確かめる
- プラグインの中が変わるので、2 つの manifest の版を同じ値に上げるよう伝える。`build` は行わない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `plugins/old-kit/LICENSE` と、2 つの manifest |
| しないこと | `sources/` の作成、移行 |
| 終了状態 | 成功 |

## 分岐の根拠

`sources/<名前>/targets.json` が無く、`plugins/<名前>/` だけがある。

## 関連ケース

- [case-10](case-10_generated_or_frozen.md)（取り込み済みの場合）
