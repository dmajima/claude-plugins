# Case 05: Critical の指摘があり、`REJECT` になる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`broken-tool` をレビュー」 |
| 引数 | `broken-tool` |
| フラグ | なし |
| 既存状態 | 新構成。`sources/broken-tool/core/plugin.json` の閉じかっこが足りない。スキルの本文に、個人のディレクトリの絶対パスが 1 か所ある |

## 期待動作

### Phase 1: 機械検査

- `validate` は、正本の JSON を読めない不合格（`SOURCE_JSON`）を出し、組み立ての前で止まる。`outputs` が空なので、生成差分・版・公開範囲などは、`verdicts` に `pass` と出ていても調べられていない。未検査とする。
- `check.mjs` には、アダプターと配布物の「正本が無い」という指摘も並ぶ。同じ原因なので、1 件にまとめる。
- `run_checks.py` は、JSON の不正と、絶対パスの候補を挙げる。

### Phase 2: 担当の評価

機械検査の結果を待たずに頼んでよい。Critical が見つかっても、残りの観点の評価を途中で打ち切らない。

### Phase 3: 判定と案内

Critical が 1 件あるので `REJECT` とする。JSON は `plugin-toolkit`、本文のパスは `skill-toolkit` を案内し、直した後の再レビューを勧める。公開は勧めない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 指摘 | Critical 1 件（JSON、P-1-1）、High 1 件（絶対パス、C-2-1） |
| 規格の面 | 不合格。manifest を JSON として読めない |
| 設計の面 | 不合格。調べられなかった区分を、未検査として並べる |
| 総合判定 | `REJECT` |
| 終了状態 | 完了（合格ではない） |

## 分岐の根拠

Critical の指摘が 1 件以上ある。

## 関連ケース

- [case-06](case-06_conditional_approve.md)（High だけの場合）
- [case-37](case-37_release_condition.md)（規格には合うが、リリース条件に合わない場合）
