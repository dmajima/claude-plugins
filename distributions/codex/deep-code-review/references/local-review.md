# ローカル差分の確認と引き継ぎ

同じ作業フォルダの差分と観点別結果を読み、ローカル専用の簡易報告書を作る。遠隔 PR の永続データやコメント投稿の処理とは独立している。使うのは `inputs/changes.diff` と `workspace/review-results.json` で、作業ツリーに触れない。

## 作業を特定する

- 対象ルートを `ROOT`、指定された作業 ID を `ID` とする。作業先は `.agent/.local/work/<ID>/`。[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) で再開できることを確かめる。`.agent/project.md` と `.agent/references/README.md`、関連規約を確認し、`progress.md` の目的、対象ブランチ、基準コミット、相対リンクを照合する。進捗・成果物の欠落や競合があれば停止する。
- `.agent/.local/` が Git の除外の設定に入っていなければ、同じ手順の 3 節のとおり、利用者に確かめて続ける。追跡済みのファイルか、経路にリンクがあれば止まる。
- 差分と中間結果は機密・個人情報を除いたものに限る。許可範囲を越える処理は行わない。
- `TOOL` に同梱の [local-review.mjs](../scripts/local-review.mjs) の絶対パスを入れる。以下はプレビュー。対象と変更を確認後、生成を依頼された場合だけ同じ引数に `--apply` を追加する。

## 変更行を抽出する

```sh
node "$TOOL" prepare --root "$ROOT" --task "$ID"
```

入力は `inputs/changes.diff`。UTF-8 の Git unified diff で、`--- a/...` と `+++ b/...`、行番号付きのテキストハンクを使う。追加・削除の片側は `/dev/null` も可。引用符付きパス、バイナリ、内容変更を伴わない名前変更などは停止する。ファイルは各 16 MiB 以下にする。

`workspace/review-input.json` には差分の SHA-256、観点、変更行を出力する。ソース本文は複製しない。各変更行にパスを記録するため、差分が小さくても索引が 16 MiB を超える場合がある。超過時は保存前に停止し、同じ作業 ID で保留する。対象ファイルやハンクの範囲を確認し、別 ID を自動作成しない。再試行時は元の入力と生成済みファイルを保護し、上書きや削除をしない。既存の中間結果を使うときは差分の SHA-256 と変更行の一致を照合し、索引の再生成を省く。既存データと競合する場合は停止し、未確認の範囲を報告する。

## 変更行と根拠を照合する

規約は利用者の明示指示、機械設定、プロジェクトの文書規約、既存慣習、一般的な言語規約の順で確認する。差分だけから既存慣習を推定しない。実装の境界条件、変更に必要なテスト、データの取扱い、モジュール間の依存、画面の操作性を観点ごとに調べる。未確認項目を合格にしない。

[重要度と信頼度](severity-ranking.md) に従って重複を整理し、同じタスクの `workspace/review-results.json` を新規作成する。既存ファイルを置換しない。以下の各値は例示であり、実際に確認した内容を使う。

```json
{
  "sha256": "review-input.json の sha256 と同じ値",
  "reviews": [
    {"view":"implementation","status":"EXECUTED","basis":"料金表と変更行を照合","findings":[
      {"path":"料金.js","side":"new","line":4,"severity":"High","confidence":91,"issue":"単価が上がる","evidence":"料金表の単価は5、変更後は6","fix":"単価を5に戻す"}
    ]},
    {"view":"testing","status":"SKIPPED","basis":"テスト差分なし","findings":[]},
    {"view":"security","status":"SKIPPED","basis":"呼び出し元は範囲外","findings":[]},
    {"view":"architecture","status":"SKIPPED","basis":"構成資料なし","findings":[]},
    {"view":"frontend","status":"対象外","basis":"画面変更なし","findings":[]}
  ],
  "nextTests":["数量1の合計が5になることを確認"]
}
```

- 5観点を各1件記録する。`EXECUTED` は観点の確認を行ったことだけを示す。`SKIPPED` と `対象外` には理由を `basis` に明記する。
- 各指摘は変更行の `path`、`side`（削除行は `old`、追加行は `new`）、`line` と一致させる。`confidence` は整数 0〜100。60未満は件数のみ、Critical は要人間確認として表示する。根拠と修正案には機密を含めない。記述は単一行のプレーンテキストとする。
- `nextTests` に入力条件と期待結果を含む次の確認候補を1件以上記載する。検証を実行したとは記載しない。

## 報告書を生成する

```sh
node "$TOOL" report --root "$ROOT" --task "$ID"
```

スクリプトは差分のハッシュと変更行、結果の形式を再検査する。根拠の正しさと見落としはレビュー担当が確認する。`review-summary.md` に重要度順の指摘と制約、`next-tests.md` に未実施のテスト候補を出力する。出力済みなら上書きせず停止する。

最後に親の記録担当が、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) で、同じ進捗に成果物の相対リンクと次の作業を追記する。1 回の更新で示せる成果物は 1 つなので、2 つの報告書は続けて記録する。このスクリプトは進捗を自動変更しない。
