# case-30 old python

3.11 より古い Python しか無い端末で「推奨が出ない」と言われたときに、理由を操作の答えから読み取り、要る版を伝えることを確認する診断ケース。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "この端末では skill-router の推奨が一度も出ない" |
| 既存状態 | PATH の Python は 3.10 だけ / `<venv-base>/runtime` は無い / Node.js は 24 以上 |
| モード | 対話・診断 |

## トリガープロンプト

```text
この端末では skill-router の推奨が一度も出ない
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | `node "$TOOL" "$HOST" router-status` を実行する |
| 2 | 終了コード 1 と、`PYTHON_OLD`・見つかった版（3.10）が標準エラー出力に出る |
| 3 | 3.11 以上の Python が要ることと、入れて PATH に通せば次のセッションの開始から動くことを伝える |
| 4 | 古い Python で同梱のスクリプトを直接起こさない。Python を勝手に入れない |

## 期待出力

| ケース | 結果 |
|-------|------|
| 古い Python だけがある | `skill-router: 操作できない（PYTHON_OLD）。` に続けて、要る版と見つかった版 |
| Python が無い、答えずに固まる | `skill-router: 操作できない（PYTHON_MISSING）。` に続けて、要る版 |
| 古いものが PATH の先にあり、後ろに 3.11 以上がある | 後ろのものを使い、普段どおり動く |
| 環境を作った後に、もとの Python が消えたか、3.11 より古いものに替わった | 前の環境を使わず、消さず、`runtime/recovery-<番号>/workspace/.venv` に作り直す |
| フック | 終了コード 0 のまま推薦を休む。理由コード（`PYTHON_OLD` か `PYTHON_MISSING`）だけを標準エラー出力に出す |
| 副作用 | 環境を作り始めない。`runtime/` は増えない |

## 分岐の根拠

`scripts/lib/python.mjs` の `findPython()` と `current()`。索引作りは、3.11 から標準で入る `tomllib` を使う。下限は両ホストで同じにする。

## 関連ケース

- `case-05_diag_no_recommendation` — 推奨が出ないときの切り分け
- `case-24_diag_prompt_hook_timeout` — 環境の構築が間に合わない場合
- `case-25_venv_base_repo_isolation` — 開いたリポジトリの中の Python を使わないこと

## 備考

- 候補 1 つに答えを待つのは 10 秒まで。固まるものが PATH にあると、その分だけ初回が遅くなる
