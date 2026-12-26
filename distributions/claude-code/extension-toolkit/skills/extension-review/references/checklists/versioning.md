# 版のチェックリスト

プラグインに変更があるときに使う。
出典: [版の決まり](../../../../references/policies/versioning.md)

## V-1. 番号

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| V-1-1 | High | 数値 3 要素である | `validate`（`RELEASE_FIELD`）、旧構成は `check.mjs` |
| V-1-2 | High | カタログに版を書いていない | `check.mjs`（`CATALOG_FORM`） |
| V-1-3 | Medium | 上げた桁が、変更の大きさに合う。いくつか混ざるなら、最も大きいものに合わせている | 人 |
| V-1-4 | Medium | 上げた桁より下を 0 に戻している | 人 |

## V-2. 旧構成: コミットごとの更新

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| V-2-1 | High | プラグインの中のファイルを変えた全てのコミットで、版が上がっている | `run_checks.py`（バージョン更新漏れ）。`version_check` の `status` が `completed` であること。`check.mjs`（`LEGACY_VERSION`） |
| V-2-2 | Critical | Claude Code と Codex の manifest が、同じ版である | `check.mjs`（`LEGACY_PACKAGE`） |

## V-3. 新構成: 配布物が変わったときの更新

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| V-3-1 | High | 配布物の内容が、比べる基準から変わったなら、版が上がっている。掲載したことのある一番上の版より、下がっていない | `validate`（`VERSION_NOT_RAISED`）。`BASE_UNAVAILABLE` なら未確認 |
| V-3-2 | High | 一度使った番号を、違う内容で使っていない | `validate`（`VERSION_REUSED`） |
| V-3-3 | High | 共有の正本や生成器を変えたなら、出力が変わる全てのプラグインの版が上がっている | `check.mjs`（全プラグインの `VERSION_NOT_RAISED`） |
| V-3-4 | Low | 配布物が変わらない変更（評価例・試験・文書）だけで、上げていない | 人 |

## V-4. 確認と記録

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| V-4-1 | Medium | 上げる桁の理由を利用者に示したか、任された範囲を記録している | 人 |
| V-4-2 | Medium | `CHANGELOG.md` を置いていない | 人 |
| V-4-3 | Medium | 知らせが出なかったことを、上げ忘れが無い証拠にしていない | 人 |
