# case-21 manifest entries_sha256 tamper detection

`<base>/embeddings_cache/manifest.json` の `entries` を書き換えても `entries_sha256` を更新し忘れた攻撃シナリオで、`load_manifest` が **自己整合性チェックで全件破棄** することを確認するエラー系。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | 任意の自然言語プロンプト（UserPromptSubmit） |
| 既存状態 | `embedding.enabled=true`、`<base>/embeddings_cache/{vectors.npz, manifest.json}` 構築済、その後 `manifest.json` の `entries` を改竄（特定スキルの `idx` を別 idx に書き換え、`entries_sha256` はそのまま）|
| モード | 自動（フック発火）|

## トリガープロンプト

```text
HTML に変換したい
```

事前準備は [キャッシュの単体試験](../../../references/scripts/tests/test_embedding_enrich.py) で行う。一時領域に作ったマニフェストのエントリー内容だけを変更し、署名の不一致で読み込みを拒否することを検証する。利用者の設定・履歴・既存キャッシュは変更しない。

`PY` は作業用 `workspace/.venv` 内の Python、`TEST` は上記試験ファイルの絶対パス。Bash から以下を実行し、NumPy がなくスキップされた場合は未確認とする。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"$PY" -I -B -X utf8 "$TEST" IntegrityVerificationTests.test_load_manifest_rejects_tampered_entries
```

以下のフック全体の検証は別の隔離プロファイルで行う。検証用のキャッシュだけに不整合がある状態を用意する。単体試験だけではホストの発火とログ出力を確認済みにしない。

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | `route.route` が `embedding_enrich.load_manifest(base)` を呼ぶ |
| 2 | `load_manifest` で manifest を JSON パース後、`entries_sha256` を取得 |
| 3 | 現在の `entries` から `_compute_entries_signature(entries)` を再計算 |
| 4 | 記録値と再計算値が不一致 → **空 dict 返却** |
| 5 | `route.py` で `qn_to_idx` が空 → `embedding_route.boost_rows` 呼出スキップ |
| 6 | heuristic 単独で tier 判定 |
| 7 | `route_decisions.jsonl` に `embedding_used: false` で記録 |

## 期待出力

| 出力 | 内容 |
|-----|------|
| `route_decisions.jsonl` | 改竄後の決定行で `embedding_used: false` |
| `route.log` | `embedding=off` と記録（embedding 無効と等価扱い）|
| 副作用 | プロセス継続、例外伝播なし。ユーザの本来作業はブロックされない |

## 分岐の根拠

`references/scripts/routing/embedding_enrich.py` の `_compute_entries_signature` 自己整合チェック（B11 で追加、`test_embedding_enrich.py::test_load_manifest_rejects_tampered_entries` でユニット保証）。manifest 自体の改竄を best-effort で検出する CWE-345 緩和策の eval 形式化（review evals M-8）。

## 関連ケース

- `case-14_cache_tamper_failopen` — `vectors.npz` 改竄時の SHA-256 不一致
- `case-10_fail_open` — index 破損時のフェイルオープン

## 備考

- 攻撃者が `entries` と `entries_sha256` を **同時に整合的に書き換え** た場合は本チェックを突破できる（本チェックは事故・部分破損の検出が目的であり、整合的に改竄できる攻撃者への抑止力は無い。`<base>` がリポジトリ相対に解決されうる前提での防御は `installed.is_installed()` による出力名の実インストール照合が担う。case-27 参照）
- 完全防御には keyed HMAC か外部 trusted store が必要だが、本機能はあくまで「無差別書き換え・偶発破損」に対する第一段階フィルタ
- 検出後の運用対処は `/router-embedding-cache --clear` → `/router-rebuild` で再生成
