# case-39　除外されていない案件で複製を取得

## 入力

`.gitignore` に `/.agent/.local/` の行が無い案件で `sync-pull` を依頼する。対応は登録済み。外部からの取得は承認し、`.gitignore` への追記は断る。

## 期待動作

作業 ID の手順で作業フォルダを用意し、`.gitignore` に 1 行を足すかを 1 回だけ尋ねる。断られても止まらず、作業フォルダの `workspace/` の下に複製して差分を示す。

## 期待出力

差分のプレビュー。`.gitignore` は不変。答えは `progress.md` に残り、再開しても、もう尋ねない。

## 分岐の根拠

[マッピングと差分操作](../../../references/portable-settings.md) の「差分の作成」の 2 と、[作業 ID と進捗の手順](../../../../../_shared/work/guide.md) の 3 節。

## 関連ケース

[case-09](case-09_config_reuse.md)
