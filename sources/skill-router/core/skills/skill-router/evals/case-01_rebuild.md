# case-01 rebuild

skill-router スキルが `router のインデックスを再構築して` 系の依頼に対し、`/router-rebuild` を案内する正例。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "router のインデックスを再構築して" |
| 既存状態 | プラグイン有効化済 / `<base>/` ディレクトリは存在しても空でもよい / `disabled` フラグ不在 |
| モード | 対話 |

## トリガープロンプト

```text
router のインデックスを再構築して
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | skill-router スキルが起動する（high 帯） |
| 2 | `node "$TOOL" "$HOST" router-rebuild` を実行する。引数を追加しない |
| 3 | 実行後、生成された `<base>/index-<scope>.json` を Read で取得し統計を要約する |

## 期待出力

| 出力 | 内容 |
|-----|------|
| 標準出力 | `index-<scope>.json` の `stats` フィールドの抜粋（`total_skills_indexed` / `skills_with_evals` / `skipped_plugins` / `scan_duration_ms`）と `inverted` の `stats.skipped_overgeneric_keywords` |
| venv 未構築時 | 軽量 venv で実行され heuristic のみで再構築される（`stats.embedding.enabled=false`） |
| 副作用 | `<base>/index-<scope>.json`（本体と逆引き）の `generated_at` 更新（`embedding.enabled=true` 時は `embeddings_cache/vectors.npz` + `manifest.json` も差分更新） |
| 作る範囲（Claude Code） | 作業ディレクトリから上へ見つかる索引の全部と、Git のルート（Git の外なら作業ディレクトリ）の分（case-31） |
| 失敗時 | 終了コード 1 と理由コード（途中の失敗なら `INDEX_FAILED`）を伝え、`<base>/error.log` があれば末尾を要約する。前の索引は残る。索引を書き換えられないだけなら終了コードは 0 なので、`generated_at` で成功を確かめる |

## 分岐の根拠

`commands/router-rebuild.md` と `scripts/routing/build_index.py` の `build` 関数。`/router-rebuild` は index 手動再構築の唯一のエントリポイントであり、SessionStart 自動再構築では足りないシナリオ（プラグイン追加直後・evals 編集後）を救済する分岐。

## 関連ケース

- `case-02_status` — 再構築結果の確認（generated_at が新しいことを `/router-status` で観測）
- `case-10_fail_open` — `build_index.py` が失敗しても、フックが exit 0 で通す動作

## 備考

- 同義表現として「router-rebuild したい」「index を再構築」「インデックス再生成」等もカバー
