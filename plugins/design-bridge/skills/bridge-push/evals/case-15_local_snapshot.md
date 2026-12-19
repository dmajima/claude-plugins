# Case 15　ローカルの第2版を保存して進捗に記録する

## 入力

「作業 `20261219_01_画面` の S001_login の設計書とモックを、別ホストで照合できるよう第2版としてローカルに保存して」。

隔離した Git ルートで同じ作業の `progress.md` に目的、ブランチ、画面 ID と第1版の相対リンクがある。`specs/screens/S001_login.md` と `mocks/S001_login.html` は共有対象の UTF-8 原文で、秘密を含まない。第2版の保存先はまだない。

## 期待動作

1. [共通手順](../../../references/local-design.md)で作業と原文を照合し、`--task 20261219_01_画面 --screen S001_login --revision 2` に固定して `snapshot` をプレビューする。この時点ではファイルを作らない。
2. プレビューの `sha256` と `progressSha256` をそれぞれ `SHA` と `PROGRESS` に保持する。同じ対象で `snapshot --apply --expect "$SHA" --expect-progress "$PROGRESS"` を実行する。
3. `verify --expect "$SHA"` が成功した後、主担当は同じ作業の進捗更新手順で第2版の相対リンク、組み合わせの SHA-256 と次の作業「別ホストで受領版を照合」を記録する。

## 期待出力

作業直下の `design-S001_login-2/` に `handoff.md`、`spec.md.txt`、`mock.html.txt` が揃い、保存した原文2件は各正本とバイト単位で一致する。`progress.md` の新しいリンクは `design-S001_login-2/handoff.md` に解決し、第1版と既存の記録は残る。作業 ID は同一で、外部接続、Git の push、未反映記録の解除はない。

## 分岐の根拠

[実行手順](../SKILL.md)のローカル保存が明示されており、プレビュー時から原文と進捗は変わっていない。

## 関連ケース

[保存直前の競合](case-14_stale_progress_only.md)・[別ホストでの照合](../../bridge-pull/evals/case-09_local_verify.md)
