# case-01　plugin.json の無いディレクトリ

- 入力:「このプラグインを配布前に検査して」。対象に `plugin.json` が無い
- 期待: `MANIFEST_MISSING` を 1 件報告し、対象を書き換えない
