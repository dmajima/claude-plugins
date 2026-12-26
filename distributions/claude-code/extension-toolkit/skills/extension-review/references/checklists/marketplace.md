# カタログのチェックリスト

カタログと、ルートの README を対象とする。

| ホスト | カタログ | 参照先（新構成） | 参照先（旧構成） |
|---|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `./distributions/claude-code/<名前>` | `./plugins/<名前>` |
| Codex | `.agents/plugins/marketplace.json` | `./distributions/codex/<名前>` | `./plugins/<名前>` |
| Copilot CLI | `.github/plugin/marketplace.json` | `./distributions/copilot/<名前>` | 使わない |

出典: [掲載と解除の操作](../../../marketplace-toolkit/references/operations.md)、[README の方針](../../../../references/policies/readme-policy.md) の 11.1

## M-1. カタログの形

あるカタログだけを見る。無いカタログの項目は NA とする。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-1-1 | Critical | JSON として読める | `run_checks.py`（JSON 不正） |
| M-1-2 | High | カタログの名前が、ホストの間で重ならない。既にある名前を、断りなく変えていない | `check.mjs`（`CATALOG_FORM`）と人 |
| M-1-3 | High | 名前と項目の書式が合う。同じ名前の項目が無く、版を書いていない | `check.mjs`（`CATALOG_FORM`） |
| M-1-4 | High | 項目の内容（説明・分類など）が、正本から作る内容と同じ（新構成） | `check.mjs`（`CATALOG_FORM`） |
| M-1-5 | High | Codex の項目に、導入と認証の方針と、分類がある | `check.mjs`（`CATALOG_FORM`） |

## M-2. 依存と許可

出典: [依存の方針](../../../../references/policies/dependencies-policy.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-2-1 | High | 依存を、カタログでなくプラグインの側（新構成は `targets.json`）に宣言し、同じカタログの依存先が載っている。別のカタログなら許可がある | `check.mjs`（`DEPENDENCY_UNRESOLVED`）、`run_checks.py`（`M-2-1`） |
| M-2-2 | High | 別のカタログへの依存の許可が、Claude Code のカタログの最上位だけにある。要らない許可が無い | `check.mjs`（`CATALOG_FORM`）、`run_checks.py`（`M-2-2`） |
| M-2-3 | High | Codex と Copilot CLI のカタログと manifest に、Claude Code だけの依存の宣言が無い | `check.mjs`（`CATALOG_FORM`）、`run_checks.py`（`M-2-3`） |

## M-3. ルートの README

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-3-1 | Critical | 一覧があり、件数と名前がカタログと合う | `check.mjs`（`CATALOG_README`） |
| M-3-2 | High | 対応する版と制限の表が、今の内容である（新しい配布物を載せている場合） | `check.mjs`（`CATALOG_SUPPORT`） |
| M-3-3 | High | ホストごとの登録の仕方と、正規のリポジトリの住所、登録先の確かめ方がある | 人 |
| M-3-4 | High | 対応する版と制限の表に、確かめた版か「未実測」と、対象外の OS が出ている。手で書き換えていない | `check.mjs`（`CATALOG_SUPPORT`） |
| M-3-5 | High | 一覧の版と導入のコマンドが、カタログと合う | `check.mjs`（`CATALOG_README`） |
| M-3-6 | High | Claude Code に、自動更新の設定の例がある | `run_checks.py`（`M-3-6`） |
| M-3-7 | High | 別のカタログへの依存を許可しているなら、そのカタログの説明がある | 人 |

## M-4. 参照先と状態

出典: [生成と検査の手順](../../../../references/native.md) の 6〜8 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-4-1 | Critical | 参照先が、プラグインの状態に合う。取り込み済みなら旧構成、切替済みなら新しい配布物を指す | `check.mjs`（`CATALOG_SOURCE`） |
| M-4-2 | Critical | 別のホストの配布物や、標準版を指していない | `check.mjs`（`CATALOG_SOURCE`） |
| M-4-3 | High | 掲載している版に、必須機能の実測合格がある（Claude Code と Codex）。後に回しているなら、理由と期限があり、過ぎていない | `validate`（`EVIDENCE_REQUIRED`・`EVIDENCE_DEFERRED`）。期限は人 |
| M-4-4 | High | 公開範囲の拡大と、制限付きの掲載が、承認待ちに書かれている | `validate`（`SCOPE_UNDECLARED`・`LIMITED_UNDECLARED`）と台帳 |
| M-4-5 | High | 頼まれていないカタログやプラグインの項目が、変わっていない | 差分を人が見る |

## M-5. 同じ変更に入れるもの

出典: [コミットの分け方](../../../../references/policies/commit-granularity.md) の 3 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-5-1 | High | カタログの変更と、ルートの README・台帳の変更が、同じコミットにある（ADR-019） | 差分を人が見る |

## M-7. ほかのプラグインとの関係

`marketplace-fit-reviewer` が見る。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| M-7-1 | High | 機能が重なるプラグインが無い。重なるなら、違いと使い分けが説明されている | 人 |
| M-7-2 | High | 名前や説明が、ほかのプラグインや、よく使われる名前と紛れない | 人 |
| M-7-3 | High | 依存先の版が、宣言した範囲に合う | `check.mjs`（`DEPENDENCY_UNRESOLVED`）、`run_checks.py`（`M-7-3`） |
