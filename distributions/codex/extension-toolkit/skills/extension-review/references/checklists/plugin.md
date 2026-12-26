# プラグインのチェックリスト

プラグイン全体の項目だけを置く。含んでいるスキル・フック・コマンド・役割定義・README・スクリプト・版は、それぞれのファイルで見る。
「新構成」は `sources/<名前>/` を持つプラグイン、「旧構成」は `plugins/<名前>/` だけのプラグイン。当たるほうの節だけを使う。

## P-1. 名前と説明

出典: [命名とファイルの形式](../../../../references/policies/conventions-naming.md)、[description 設計ガイド](../../../../references/guides/description-guide.md) の 2 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-1-1 | Critical | manifest を JSON として読める | `validate`（`SOURCE_JSON`）、旧構成は `run_checks.py`（JSON 不正） |
| P-1-2 | High | 版・説明・作者・ライセンスがそろい、名前が決まりと置き場に合う | `validate`（`RELEASE_FIELD`・`RELEASE_NAME`・`NAME_MISMATCH`）、旧構成は `check.mjs` と人 |
| P-1-3 | Medium | 説明が 80 文字まで | `run_checks.py`（プラグイン description） |
| P-1-4 | Medium | 説明が目的を 1 つに絞り、機能の一覧になっていない。配布先ごとの上書きと食い違わない | 人 |
| P-1-5 | Critical | manifest が、規格の書式に合う（新構成） | `validate` の「規格」（`MANIFEST_SCHEMA`） |
| P-1-6 | High | 配布先の表示の項目がそろい、生成器が決める項目を手で書いていない（新構成） | `validate`（`INTERFACE_FIELD`・`MANIFEST_FIELD`） |
| P-1-7 | Critical | コマンドとスキルに、同じ名前が無い | `validate`（`COMMAND_COLLISION`）、旧構成は `run_checks.py` |

## P-2. 全体の分け方

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-2-1 | High | 1 つの決まりや処理が、2 か所に無い | 人 |
| P-2-2 | High | スキルどうしの責務が重ならず、抜けも無い。互いの「責務外」が合っている | 人 |
| P-2-3 | Medium | どこからも使われないファイルが無い | 人 |

## P-3. 依存

出典: [依存の方針](../../../../references/policies/dependencies-policy.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-3-1 | High | 全体の起動に不可欠な依存を、全て宣言している。そうでないものは宣言していない | 人 |
| P-3-2 | High | 依存先が見つかり、版の範囲に合う。別のカタログなら許可がある | `check.mjs`（`DEPENDENCY_UNRESOLVED`）、`run_checks.py`（`M-2-1`・`M-7-3`） |
| P-3-3 | High | 一部の機能だけに要るものを、無いときの扱いと一緒に、手順と README に書いている | 人 |
| P-3-4 | Medium | 版の条件が範囲で書かれている。1 つの版だけに固定していない | 人 |

## P-6. 移し替え

設定ファイルや別の場所にある部品を、プラグインに移した場合。旧構成からの取り込みは [migration](migration.md) で見る。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-6-1 | Critical | 元のファイルが、頼まれた範囲のほかは変わっていない | 差分を人が見る |
| P-6-2 | Critical | 利用者の設定が、頼まれずに変わっていない | 人 |

## P-7. ライセンス

出典: [ライセンスの方針](../../../../references/policies/license-policy.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-7-1 | Critical | `LICENSE` が標準文と同じで、年と著作権者があり、manifest の `license` が `MIT` | `run_checks.py`（ADR-029）、`validate`（`RELEASE_LICENSE`） |
| P-7-2 | Critical | 第三者の資料を含むなら、出典の台帳とライセンスの本文がある | `validate`（`RELEASE_NOTICES`）。載せ漏れと、含めてよい条件かは人 |

## P-8.5. 資料の索引

出典: [CLAUDE.md の方針](../../../../references/policies/claude-md-policy.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-8.5-1 | High | `references/` があるなら、`references/CLAUDE.md` がある | 新構成は `run_checks.py`、旧構成は人 |
| P-8.5-2 | High | `references/` の直下の各フォルダに索引があり、下の階層を含む全ての資料と用途が載っている | `run_checks.py`（共通資料の索引） |
| P-8.5-3 | High | `scripts/` に索引がある（新構成） | 人 |
| P-8.5-4 | Medium | 索引が、決まりを写さずにリンクで示し、作業から資料を探せる | 人 |

## P-9. 参照

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-9-1 | High | 資料どうしのリンクが、全て解決する | `validate`（`REFERENCE_BROKEN`・`REFERENCE_FORM`）、旧構成は `check.mjs` |
| P-9-2 | Medium | リンクの先に、書いてあるとおりの内容（節の番号、項目の名前）がある | 人 |

## P-10. フックを含む場合

[hook](hook.md) の全項目に加えて見る。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-10-1 | Critical | フックの安全を、独立した担当が評価した | 担当の記録 |
| P-10-4 | High | 応答の終わりのフックが、Git が無い、Git 管理外、対象が無いときに、応答を止めずに終わる | 実測 |
| P-10-5 | High | 作業領域（`.agent/.local/`）や、対象でないファイルの操作で、知らせを出さない | 実測か、共通処理の試験 |

## P-11. 新構成: 正本・分類・配布物

出典: [構造規約](../../../../references/policies/conventions-structure.md)、[生成と検査の手順](../../../../references/native.md)

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-11-1 | High | 共通の内容が `core/`、公開する範囲が `targets.json`、ホスト固有のものがアダプターに分かれている | 人 |
| P-11-2 | High | 決まったものだけが、決まった場所にある。Git が無視するファイルが、正本に混ざっていない | `validate`（`LAYOUT_` で始まるもの、`SOURCE_IGNORED` の警告） |
| P-11-3 | High | 全てのスキル・MCP サーバー・フックが、配布先ごとに、必須・任意・未対応のどれか 1 つに分類されている | `validate`（`TARGETS_SCHEMA`・`SKILL_MISSING`、`ID_` で始まるもの） |
| P-11-4 | High | 分け方と、未対応の理由が、実際に合っている。実測していないことを「対応」に入れていない | 人 |
| P-11-5 | High | アダプターの OS・最低対応版・ランタイム・掲載先が、実際に合っている | `validate`（`ADAPTER_` で始まるもの、`HOST_VERSION`）と人 |
| P-11-6 | High | 配布物と対応表が、作り直した結果と同じ。手で直した跡が無い。有効にした機能に要るファイルがそろっている | `validate`（`OUTPUT_` で始まるもの、`MAP_CHANGED`） |
| P-11-7 | High | 公開範囲の拡大が、理由と一緒に、台帳の承認待ちにある | `validate`（`SCOPE_UNDECLARED`）。理由は人 |
| P-11-8 | High | 台帳の書式が正しく、状態が実際の置き場と合う | `validate`（`LEDGER_SCHEMA`・`LEDGER_STATE`） |
| P-11-9 | Critical | 必須機能に、不合格の記録が無い | `validate`（`EVIDENCE_FAILED`） |
| P-11-10 | High | 掲載・公開が目的なら、必須機能に、今の内容での実測合格がある。後に回しているなら、例外に当たる理由と期限がある | `validate`（`EVIDENCE_PENDING`・`EVIDENCE_REQUIRED`・`EVIDENCE_DEFERRED`）と台帳 |
| P-11-11 | High | 切り替える前で `plugins/<名前>/` が残っているなら、取り込んだときの内容から変わっていない | `validate`（`FROZEN_CHANGED`） |
| P-11-12 | Critical | 台帳の既存の記録が、書き換えられていない | `validate`（`LEDGER_REWRITTEN`） |

## P-12. MCP サーバーを含む場合

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-12-1 | Critical | 定義が規格に合う（新構成） | `validate` の「規格」（`MCP_SCHEMA` など） |
| P-12-2 | High | 同梱のサーバーが、作業ディレクトリに頼らず、標準出力にメッセージのほかを出さず、外部の命令を起動しない | 人 |
| P-12-3 | High | 接続先と、送る内容が、README で説明されている | 人 |
| P-12-4 | Medium | 道具の名前が、記号の置き換えや長さの切り詰めの後でも、重ならない | 人（名前の一覧を見る） |
| P-12-5 | High | 定義が Claude Code 版へ変換でき、指す同梱のファイルがある（新構成） | `validate` の「固有形式」と「意味」（`MCP_` で始まるもの） |

## P-13. 旧構成

出典: [検証ルール](../../../../references/checklists/validation-rules.md) の 3 節

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| P-13-1 | High | 直下とスキルの直下に、許可リストのものだけがある | `layout.mjs` |
| P-13-2 | High | スクリプトが `references/scripts/` にあり、直下とスキル直下に `scripts/` が無い | `run_checks.py`（直下 scripts の旧配置） |
| P-13-3 | Critical | ルートに `plugin.json` が無い。Claude Code と Codex の manifest があれば、名前・版・ライセンスが同じ | `check.mjs`（`LEGACY_PACKAGE`） |
| P-13-4 | High | 頼まれていない配置の変更が混ざっていない | 差分を人が見る |
| P-13-5 | High | Codex に出すスキルが、`.codex-plugin/plugin.json` の `skills` の指定どおりで、意図と合う | 人 |
