# case-10 fail open

`route.py` / `build_index.py` がエラーで失敗した際、フェイルオープン原則（exit 0 透過）を遵守し、`error.log` 書き込みのみで処理を継続する負例ケース。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | （フック起動。発話は任意。本ケースでは `何かファイルを開いて` 等を想定） |
| 既存状態 | `<base>/index-<scope>.json` が不正 JSON / 同じファイル内の `inverted` が破損 / `<base>/config.json` が壊れている等の異常状態 |
| モード | 自動（UserPromptSubmit フック） |

## トリガープロンプト

```text
何かファイルを開いて
```

（フック自動発火のため、プロンプト内容は本ケースでは重要ではない）

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | `route.py` が `index-<scope>.json` ロードを試行 |
| 2 | `json.JSONDecodeError` / `OSError` を捕捉し `{}` を返す |
| 3 | `index_empty` を記録し `route` が None を返す |
| 4 | `additionalContext` を出力せず exit 0 |
| 5 | 重大な例外時は `<base>/error.log` に例外の型名を書き込み、0 以外の終了コードで知らせる。フック（`recommend.mjs`）が理由コードに直し、それでも exit 0 |

## 期待出力

| ケース | 提示内容 |
|-------|---------|
| `index-<scope>.json` 破損 / 不正 JSON | サイレントに空インデックスへフォールバック、`additionalContext` 出力なし |
| inverted 不正 | 同上、ユーザ応答は通常通り進行 |
| 致命的例外 | `<base>/error.log` に `=== <iso8601> route ===` ヘッダ + 例外の型名、ユーザ応答は通常通り進行 |
| 標準エラー出力 | 理由コードだけ（例: `[skill-router:recommend] not checked: NO_RECOMMENDATION`）。入力の本文・パス・例外の内容は出さない |
| 副作用 | フックがブロックしない（プロンプト送信が成功する） |

## 分岐の根拠

`scripts/hooks/recommend.mjs` と `build-index.mjs` が、Python の失敗と形の違う出力を捨てて終了コード 0 で通す処理。ルーティング処理は補助機能でありユーザの本来作業をブロックしてはならないため、フックはすべての例外パスで exit 0 を貫く。`scripts/routing/route.py` と `build_index.py` の `main` は、失敗を終了コード（保存先を使わないときは 3、ほかは 1）で知らせるだけにする。0 で終えると、失敗が「勧めるスキルが無い」に見える。

## 関連ケース

- `case-04_skip_negative` — 正常系のスコアリング動作
- `scripts/research/s2_hook_concat.py` — 複数フック additionalContext 競合時の挙動

## 備考

- 隔離した一時領域に作成したテスト用の索引のみを不正 JSON に変更し、判定理由と通常応答の継続を確認する。
- `build_index.py` 側の fail-open は `case-01_rebuild` の「失敗時」セクションに記載済み
- `route.py` は 現在のスコープに対応する JSON だけをロードする（pickle 経路を持たない。`build_index.py` モジュール docstring 参照）
