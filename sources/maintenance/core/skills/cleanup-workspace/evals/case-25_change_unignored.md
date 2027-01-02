# Case 25　除外されていない案件で閾値を変更

## 入力

`.gitignore` に `/.agent/.local/` の行が無い案件で、`cleanup-config --set-days 90` を指定。変更は承認し、`.gitignore` への追記は断る。別の実行では、追記も承認する。

## 期待動作

変更の差分と一緒に、`.gitignore` に `/.agent/.local/` の 1 行を足すかを尋ねる。断られたら `--gitignore skip`、承認されたら `--gitignore add` を付けて適用する。断られた後の変更では、もう尋ねない。

## 期待出力

どちらの答えでも、日数は 90 になる。断ったときの `.gitignore` は不変。承認したときは 1 行だけ増え、結果の `gitignoreAppend` に出る。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)の「Git の除外の設定に入っていないとき」。

## 関連ケース

[Case 22　整理の閾値だけ変更](case-22_config_apply.md)と[Codex の設定フォルダでは止まる](../../plugin-updater/evals/case-31_codex_profile_unignored.md)。
