# 波2〜4　共通作業領域とローカル業務の検証

この文書は初回検証時の記録。現在のスキル数、機能、生成時の役割分担は [担当範囲と再開手順](continuity.md) を参照。

2026年12月13日（JST）。[波0](wave0.md) と [波1](wave1.md) を含むローカル検証版。Claude Code と Codex のカタログは各13件。Codex から呼び出せるスキルは各1件に限定した。実サービスへの業務操作と実案件の移行は行っていない。

## 導入して使う

リポジトリ直下で `codex plugin marketplace add .` を実行し、必要なものだけを [導入一覧](../../README.md#codex-プラグイン一覧) から選ぶ。たとえば `codex plugin add project-harness@dmajima-codex-plugins` を実行し、新しいセッションで `$project-harness:harness-project` に対象の Git ルートと「初期化のプレビュー」を渡す。既存のタスクを再開する場合はフォルダ名も指定する。Claude Code では従来のカタログを使い、以下の `$` を `/` に替えて明示的に呼び出す。両ホストが各行で同じ `SKILL.md` と手順を参照する。

| 波 | Codex の入口 | この版でできること |
|---|---|---|
| 2 | [`$project-harness:harness-project`](../../plugins/project-harness/references/project.md) | 新規の索引、入口、同期基準の初期化と鮮度検査。進捗の作成・再開・更新 |
| 2 | [`$coding:project-conventions`](../../plugins/coding/references/conventions-resolution.md) | C# を含む8言語について、共通の規約と案件ごとの優先規約を確認 |
| 2 | [`$maintenance:cleanup-workspace`](../../plugins/maintenance/references/cleanup-preview.md) | 古い完了タスクの候補と保護理由を表示。削除・設定同期は行わない |
| 3 | [`$meeting-minutes:local-minutes`](../../plugins/meeting-minutes/references/local-minutes.md) | 文字起こしを整形し、構造化済み議事録と突合ログを照合して `minutes.md` を生成 |
| 3 | [`$deep-test:local-report`](../../plugins/deep-test/references/local-report.md) | ローカルの実績と証跡から試験報告と次のテスト候補を作成 |
| 3 | [`$deep-code-review:local-review`](../../plugins/deep-code-review/references/local-review.md) | 差分と指摘を照合し `review-summary.md`、`next-tests.md` を生成 |
| 4 | [`$connector:local-preflight`](../../plugins/connector/references/local-preflight.md) | 7サービス・18操作の読取範囲と承認要件を事前に表示。実行権限は付与しない |
| 4 | [`$session-usage:local-usage`](../../plugins/session-usage/references/local-usage.md) | 指定した匿名の数値 CSV だけを集計。ホスト履歴の探索や料金の推計は行わない |
| 4 | [`$skill-router:suggest-skill`](../../plugins/skill-router/references/suggestion.md) | 明示したホストのローカルカタログと短い用途語から候補を提示。自動推薦・起動は行わない |
| 4 追加 | [`$credentials-manager:local-vault`](../../plugins/credentials-manager/references/local-vault.md) | ホスト別の OS 保管操作をプレビュー。登録・更新・削除・有無確認は本人の非公開端末で実行 |
| 別枠 | [`$design-bridge:local-design`](../../plugins/design-bridge/references/local-design.md) | 画面設計 Markdown と HTML モックの変更・欠落、版ごとの保存、引き継ぎ資料の検証 |

## 追加した2本の検証

`codex/remaining-native-plugins` の基準は `c5a3ea2`。既存の Claude カタログを維持し、追加2本の Claude 用コマンドとフックをそれぞれ `adapters/claude-commands/`、`adapters/claude-code.json` に移した。各ホストで同じスキルと手順を読み、既存の Claude コマンドの登録とフックの件数も確認した。Windows と Ubuntu で13本すべてを同一の隔離 Codex 環境に導入した結果、各1スキル、プラグイン由来のフック0件で、追加2本の本文を正常に読み込めた。

- **認証情報管理 3.0.0（`9289e1d`）**　Windows と Ubuntu の CPython 3.12.13 で `keyring` 25.7.0 の各バックエンドをインポートした。OS の実ストアは開かず、メモリ上の模擬ストアで登録・有無確認・更新・競合・削除・ホスト別の名前分けを試した。標準入力のパイプ、過去の確認、入力不一致、非表示入力不可を拒否した。登録値は返さない。旧ストアや利用者の既存ルールは移行しない。実機の保管・解除や他サービスでの認証は未検証。
- **設計資料 0.3.0（`439f421`）**　`specs/screens/S001_login.md` と `mocks/S001_login.html` を合成し、Codex が保存した第1版を Claude が、Claude が保存した第2版を Codex が検証した。保存前に進捗や原文が変わった場合は停止した。保存後の進捗追記を許容し、資料の改変は検出した。引き継ぎ対象は `handoff.md`、`spec.md.txt`、`mock.html.txt`。HTML の描画、関連画像の収集、旧サービスへの同期は含めない。
- **既存機能**　Windows の Git Bash で認証用フック622件、設計用フック56件が合格。認証の既知の制約19件は従来と同じ結果。隔離した Claude の既存ルールは上書きされなかった。

## 確認できた境界

- **配布**　同じ `plugins/<name>/` にホスト別のマニフェストを置く。Claude 用のフックを `adapters/claude-code.json` に明示した。実測で Codex が `maintenance/commands/` から余分なスキルを検出したため、`maintenance` と `skill-router` のコマンドは `adapters/claude-commands/` へ移し、Claude から明示参照する。Codex の一覧に各1スキル、フック0件を確認した。
- **進捗**　[共通規約](README.md) に従い、`.agent/project.md` と `.agent/references/` は Git 管理、`.agent/.local/` は全体を除外する。`progress.md` だけの除外、追跡済みのローカルデータ、別ルートへのリンクを拒否した。4件の同時採番、同じタスクを両方向で再開、古いハッシュと使用中のロックに対する下書き保存を確認した。掃除では状態不明・進行中・保留・引き継ぎ待ち・ロック・下書きを保護する。
- **別環境と移行**　独立したローカルチェックアウト間で、許可した進捗・成果物だけを明示コピーして再開した。架空の旧案件では Git 管理文書と作業データを別々に扱い、過去の同期 SHA と閾値、旧名、本文、更新日時、相対リンクを保持した。事前確認後の変更、同名競合、進行中は保留した。[試験](../../tests/native/legacy.mjs) 内で対象を固定してコピーしたもので、汎用の移行コマンドは提供していない。
- **既存案件**　初期化には初回コミットが必要。波1の最小雛形など、既存の索引に同期基準がない場合は、現時点の HEAD を同期済みと扱えないため停止する。旧仕様の基準も自動更新しない。
- **成果物の整合性**　別会議の議事録や突合後の差し替え、証跡不足、真偽値以外の破壊的操作フラグ、展開後に16 MiBを超えるレビュー索引を拒否した。合格後に改訂したケースは再確認に回す。次のテスト候補は未実行。
- **更新と切り戻し**　Windows の隔離環境で、`5c05d9a` の Claude 版 `convert-doc` 5.0.0 を5.1.0へ更新し、元のローカル配布元に戻して再び5.0.0を読み込んだ。別プロファイルの導入済み Codex 版は5.1.0を維持した。他のプラグインの切り戻しと遠隔更新は未検証。

## 実測環境と試験方法

| 環境 | 使用した版と試験範囲 |
|---|---|
| Windows x64 26H2 ビルド 26300.10253 | PowerShell 7.7.0、Git 2.41.0.windows.2、Node.js 24.16.0。HTML は CPython 3.9.8、波3は CPython 3.12.13 と PyYAML 6.0.3 |
| Windows PowerShell 5.1.26100.10248 | 日本語・空白入りパスの HTML 変換、進捗操作、全プラグインの静的検査 |
| Ubuntu 26.04 LTS（WSL2、カーネル 6.18.33.2） | Git 2.53.0、Node.js 24.16.0、jq 1.8.1。HTML は CPython 3.12.13、波3は CPython 3.14.4 と PyYAML 6.0.3。Git アーカイブから作った隔離コピーを使用 |
| 両 OS のホスト | Codex CLI 0.163.0、Claude Code 2.1.346。Windows と Ubuntu の両方で波0〜4の単独・同居を確認 |

単独試験は試験コピーから他方のマニフェスト等を除外する。同居試験でもホームと導入先を分離し、各ホストのカタログだけを登録する。実 CLI による導入、一覧、スキル本文が最初のモデル要求に含まれるところまでをローカルの模擬 API で確認し、導入先のスクリプトをテストから呼び出した。実モデルによる自律実行、議事録やレビューの意味内容は評価していない。

波2〜4当時は Claude の外部依存を試験用の空プラグインで代替した。`deep-code-review` にはこのリポジトリの `connector` 3.0.0 を使った。`skill-router` の自動索引作成は隔離プロファイル内で停止した。Codex では Claude 互換のカタログ、コマンド変換、利用者設定を起動に使っていない。暗黙フックとマニフェスト優先順位は [波0の試験記録](wave0.md) を参照。

現行の[導入試験](../../tests/wave3/hosts.mjs)では、空の代替プラグインと `connector` の先行導入を廃止した。議事録と差分レビューはローカルの合成入力で実行し、外部連携には[機能別の条件](../../README.md#機能別の依存関係)を適用する。

## HTML の比較

日本語・表・PNG を含む同じサンプルで、各 OS 内では両ホストの単独・同居4通りで SHA-256 が一致した。Windows 版の CRLF を LF にそろえると Ubuntu 版と全文が一致した。元のファイルは変更していない。

| 出力 | SHA-256 |
|---|---|
| Windows | `c157c8cd5ff80915bf8401d358eea7e466d52d483d75795d67a413d608871884` |
| Ubuntu | `65b5909d8ac54e89748d379e7d1bfe3ec60236189ef1e05c62a766f787a3587e` |

## 変更箇所と再現

| ローカルブランチ | 主な変更 |
|---|---|
| `codex/wave2-shared-work` | `025ce12`。共通ハーネス・規約・掃除の3本と [波2のテスト](../../tests/wave2/) |
| `codex/wave3-local-workflows` | `dd3851f`、`d1341e6`。別チェックアウトへの引き継ぎ、3業務と [波3のテスト](../../tests/wave3/) |
| `codex/wave4-explicit-integrations` | `b1f5441`、`5427a31`。連携3本、レビューの依存範囲、[波4のテスト](../../tests/wave4/) |
| 同じ波4の後続修正 | `3df279c`、`cf5743e` は toolkit とハーネスの Git 境界および波3の再開検査。`39ea215`、`e1221c3`、`dc4371f` は更新・移行と Linux 試験。採用判断は後続修正を含む差分で行う |

[Codex カタログ](../../.agents/plugins/marketplace.json)、各対象のホスト別マニフェスト・スキル・手順・スクリプト、[共通ローダー試験](../../tests/native/loader.mjs)、[CI 定義](../../.github/workflows/plugin-checks.yml)、README と本索引を更新した。全ファイルは `git diff --name-status 423db15 HEAD`、波0からの累計は `git diff --name-status 5c05d9a HEAD` で確認できる。

リポジトリ直下で CI 定義のローカル試験を実行する。実 CLI を使う追加試験は次の通り。`PY` にはタスク内の `workspace/.venv` に用意した PyYAML 6.0.3 入り Python の絶対パスを設定する。波1〜4の各 `hosts.mjs` に `--candidate` を追加すると単独試験になる。ロールバック試験には基準コミットの履歴と tar が必要。

```sh
node plugins/extension-toolkit/references/scripts/native/check.mjs --root . --base 5c05d9a
node tests/native/legacy.mjs
node tests/native/release.mjs
node tests/wave1/hosts.mjs
node tests/wave2/hosts.mjs
node tests/wave3/hosts.mjs "$PY"
node tests/wave4/hosts.mjs
node tests/extra/hosts.mjs "$PY"
node tests/extra/design-hosts.mjs
node tests/extra/catalog.mjs
```

追加2本の `hosts.mjs` と `design-hosts.mjs` も `--candidate` で単独試験ができる。認証情報管理の試験は `keyring` の代わりに模擬ストアを注入する。`catalog.mjs` は空の Codex プロファイルを作り、13本同居時の公開範囲と追加2本の呼び出しを確認する。

## 次の toolkit 改修候補

1. 既存の `commands/` と対象スキルを生成前に一覧にし、ホストが暗黙に追加し得る入口を検査する。今回の実機試験では `maintenance` の余分な入口を検出できた。静的検査だけで将来の CLI の挙動を保証することはできない。
2. プラグインの生成・登録が案件の索引や同期基準に触れないことを検査する。仕様書とコードの同期は案件単位で project-harness が担当する。
3. 単独・同居・切り戻しの試験を、CLI 版を固定した隔離環境で再実行できるようにする。ホストの信頼設定と外部依存を扱う試験は個別に判断する。

## 採用前の確認事項

- ChatGPT デスクトップ上の新規プロファイルでの導入と起動、信頼を付与した Codex フック、実モデル、GitHub Actions 上の実行、各ホストの全既存機能の回帰は未検証。
- 実際の MCP、認証、外部書き込み、ailead、ブラウザ操作、遠隔 PR、LSP、ホスト履歴、自動推薦は対象外。導入先の承認はホスト間で共有しない。
- 実案件の移行・旧データ整理は案件別に対象、事前差分、切り戻し方法の合意が必要。リモートへの push、PR 作成、タグ、公開は個別の指示を待つ。
