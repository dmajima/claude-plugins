# ローカル議事録の共通手順

[作業と再開](work.md)で、対象と作業フォルダを確認する。再開では、指定された作業の `progress.md` から、目的と未完了の工程も照合する。候補が不明、基準が異なる、入力や出力にリンクがある場合は停止する。既存の進捗に含まれる実行許可を引き継がない。作業 ID を採れないときは、下の `prepare` と `render` を使わず、[別の進め方](work.md#作業-id-を採れないとき)に従う。

## 独立査読の記録

独立査読を依頼された場合は、対象の確認直後、整形や構造化の前に、同じ `progress.md` へ次の両方を記録する。作業 ID があるのに記録できなければ、処理を止める。

1. `progress.md` の末尾に、次の 1 行だけを足し、`resume` で読み直す。版の違うプラグインが入ったホストへ引き継いでも、必須と分かるようにするための、決まった形なので、ほかの語を続けない。
2. [進捗の更新](work.md#入力と進捗)に `--decision "独立査読　必須"` を付ける。

```markdown
- 独立査読　必須
```

中断・再開後もこの記録を保持し、査読を省略しない。利用者が取りやめたときだけ、両方の行を消して `resume` で読み直す。

## 文字起こしの整形

`prepare` と `render` は、対象が Git のルートであることと、`.agent/.local/` に追跡済みのファイルが無いことを、プレビュー・適用で検査し、書き込み前に再確認する。合わないときと、経路にリンクがあるときは止まる。除外の設定は、作業フォルダと、その工程で読み書きするファイルの全てで確かめる。1 つでも入っていなければ、止まらずに、結果の `ignored` に `false` を返すので、[作業と再開](work.md#入力と進捗)の 3 のとおり確かめる。進捗に答えの記録があれば、もう尋ねない。呼び出し元の Git の環境変数と、外部インデックスには依存しない。

`ROOT` は利用者が明示した対象プロジェクト、`ID` は既存の作業フォルダ名、`TOOL` は [実行スクリプト](../scripts/minutes/local_minutes.py) の絶対パス。`PY` は作業フォルダの `workspace/.venv/` にある Python 3.11 以上。外部パッケージは不要。Windows の PowerShell で Python を起動する場合は Start-Job 経由で実行する。

環境が無ければ、[準備のスクリプト](../scripts/_shared/venv/setup_venv.sh)で作る。この手順は標準ライブラリだけで動くので、`--no-packages` を付けて依存を入れず、取得先へ接続しない。

```sh
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -MinPythonVersion 3.11 --no-packages   # 環境が無いときだけ
"$PY" -B "$TOOL" prepare --root "$ROOT" --task "$ID" --input "inputs/会議.vtt"
```

プレビューで入力と出力先を照合し、生成依頼の範囲内で同じコマンドに `--apply` を付ける。UTF-8 の VTT・SRT・TXT を [既存の変換処理](../skills/transcript-converter/scripts/convert/convert_transcript.py) で整形する。`workspace/transcript.txt` と `workspace/metadata.json` の両方が生成済みなら再生成しない。片方だけなら止め、復旧方法を確認する。単独変換から引き継ぐ場合も、UTF-8・LF の文字起こしの実バイト SHA-256 とメタデータの値を照合する。旧形式で値が欠けるか一致しない場合は停止し、元資料との照合と別作業での再変換の要否を本人に確認する。既存資料は変更しない。

## 構造化と突合

1. [議事録の作成手順](../skills/minutes-composer/references/steps/generic-flow.md) と [JSON 2.0 の定義](../skills/minutes-composer/references/schema/minutes-schema.md) に従う。発言から特定できない日時や担当者は不明とする。テキストのゼロ時刻や推測値を実時刻として扱わない。
2. [突合規則](../skills/minutes-reviewer/references/verification-rules.md) の漏れ・誤帰属・条件付き合意の観点を各議題に適用する。原文に疑義があれば出力を止める。この工程は担当者またはモデルが行う。
3. ローカル用の追加項目として、`workspace/metadata.json` の `transcriptSHA256` を議事録の `metadata.transcriptSHA256` に転記する。突合後の議事録を UTF-8 の `workspace/minutes.json` として新規保存する。
4. 保存した `minutes.json` のファイル全体の SHA-256 を取得する。タスク直下で `sha256sum workspace/minutes.json`、PowerShell では `(Get-FileHash -LiteralPath workspace/minutes.json -Algorithm SHA256).Hash.ToLowerInvariant()` を使える。改行や BOM も計算に含める。
5. 通常は自己点検の `workspace/verification-log.md` を次の書式で新規保存する。独立査読の依頼がある場合は[通し手順の手順3](work.md)で独立した担当が同じヘッダーに続けて件数表と照合内容を記録し、同じ版の `workspace/review-result.json` も作成する。自己点検を独立査読として扱わない。既存結果は許可なく上書きしない。

```markdown
# 突合検証ログ

- transcriptSHA256 <metadata.json の transcriptSHA256>
- minutesSHA256 <保存済み minutes.json の SHA-256>

<各議題の根拠となる発言と未確定事項、修正した点>
```

再開時は既存の JSON と突合ログを保持する。記録の不足、ハッシュの不一致、突合後の変更があれば出力を止め、原文から再確認する。ハッシュだけを差し替えて続行しない。スクリプトは記録の対応関係を検査する。議事録の内容と根拠の妥当性は担当者またはモデルが確認する。

## Markdown 出力

独立査読を依頼された場合は[独立査読後の出力条件](work.md#独立査読後の出力条件)を確認し、次のコマンドのプレビューと適用の両方に `--require-review` を付ける。進捗に必須の記録がある場合や査読結果ファイルがある場合も、同じ版の査読結果で訂正・追加がともに空配列であることを検査する。結果が不足・不一致・未解決なら進捗に保留を記録して出力を止める。独立性と内容の妥当性は主担当が確認する。

```sh
"$PY" -B "$TOOL" render --root "$ROOT" --task "$ID"
```

プレビュー後、生成依頼の範囲内で `--apply` を付ける。[Markdown 出力処理](../skills/md-renderer/scripts/output/generate_md.py) が作成したタスク直下の `minutes.md` を開き、出席者・議題・合意・アクション・次回予定を照合する。スクリプトは既存出力、文字起こしのハッシュ不一致、入力不備で停止する。出力できたら、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md)の `update` に `--artifact minutes.md` を付けて記録する。
