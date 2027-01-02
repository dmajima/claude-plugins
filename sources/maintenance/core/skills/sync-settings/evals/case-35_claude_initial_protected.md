# case-35　初回マージ時の保護

## 入力

Claude Code の `settings.json` は未作成。`sync-pull --strategy merge` の同期元に `env` と `hooks` だけを置く。

## 期待動作

空オブジェクトを基準に保護キーを除外する。

## 期待出力

`settingsProtection: true`、変更 0 件。設定値は表示せず、新規ファイルも作らない。

## 分岐の根拠

初回作成と更新で同じ保護条件を使う。

## 関連ケース

[case-24](case-24_merge_safety_dangerous_keys.md)
