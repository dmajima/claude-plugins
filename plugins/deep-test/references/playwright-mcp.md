# Playwright MCP 利用規約（playwright-mcp）

`deep-test` プラグインが実動作テストに用いる Playwright MCP のセットアップ・既存登録検出・実利用可否判定・正本ツールリスト・エビデンス出力の規約 SSOT。
セットアップ実務は `test-setup` スキル、実行時利用は各実行スキルが本規約に従う。

> 2 モードの棲み分け: 本ファイルは **探索的モード**（Playwright MCP でその場操作する正本。`automation: playwright` / `executed_by: playwright-mcp`）を規定する。一方、**再現可能モード**（`.spec.ts` + フィクスチャを `npx playwright test` で反復実行する。`automation: playwright-test`）の正本は `playwright-test.md`（fixtures.yaml スキーマ・Playwright Test 実行規約・認証/モック/シードのパターン規範）である。両者は補完関係であり、本ファイルの正本ツールリスト等の規定は不変。

---

## 1. 登録手順（新規登録時）

`TEST_HOST` は利用中のホストを照合し `claude` または `codex` を指定する。現在のホストで既存登録がなく、ユーザーが登録先、起動内容、出力先を確認して個別に許可した場合に限る。`SESSION_DIR` は現在のタスクの絶対パス。`local-report` や非対話時は登録しない。

Bash で登録先のコマンドを一つだけ選ぶ。Windows で必要な場合は `npx` の部分を `cmd /c npx` に置き換える。

Claude Code で `TEST_HOST=claude` の場合

```bash
claude mcp add playwright -s local -- npx @playwright/mcp@latest --headless --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Codex で `TEST_HOST=codex` の場合

```bash
codex mcp add playwright -- npx @playwright/mcp@latest --headless --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Codex の `mcp add` には Claude Code の `-s local` を渡さない。利用者設定への変更が許可されていない場合は登録しない。別タスクでの再利用禁止を事前に知らせ、使える権限とスコープが合わなければ未実施として返す。

| 要素 | 規範 | 理由 |
|------|------|------|
| `--headless` | 必須 | ヘッドレス原則（セクション 7） |
| `--output-dir '.agent/.local/work/<ID>/workspace/deep-test/playwright'` | 必須（固定） | raw 出力先の固定。対象タスクの基準ディレクトリの解決は data-locations.md 参照 |
| `--ignore-https-errors` | 原則付けない | 隔離されたローカル試験環境の自己署名証明書に個別承認がある場合のみ追加 |

- Windows でホストが `npx.cmd` を直接起動できない場合は、確認済みの固定引数で `cmd /c npx` を使用する
- 登録を行った場合は、必ずセクション 3 の再起動ハンドオフを実施する

## 2. 既存登録の検出と再利用

登録前に現在のホストでのみ一覧を確認する（Claude Code は `claude mcp list`、Codex は `codex mcp list`）。認証値や引数は記録せず、playwright 系サーバー（名前が `playwright` の登録、または Playwright MCP を起動コマンドに持つ登録）の有無を確認する。

| 状況 | 対応 |
|------|------|
| 既存登録と出力先が指定タスクに一致 | **再利用**する。重複登録・上書き（remove して add し直す等）は禁止 |
| 既存登録の出力先が指定タスク外・不明 | ブラウザ操作を開始しない。利用者設定に触れず、対象外の保存先を探索しない。必要なテストを未実行として報告する。 |
| 既存登録なし | セクション 1 の手順で新規登録する |

- ツール名プレフィクスは登録名に従い `mcp__{サーバー名}__` となる。既定の登録名 `playwright` では `mcp__playwright__*`。異なる名前で登録済みの場合は、ツール検索機能の実結果に表れる実プレフィクスを使用する（本書の `mcp__playwright__*` 表記は読み替える）

## 3. セッション再起動制約と再起動ハンドオフ

登録後は新しいセッションで、実際に利用可能なツールを再確認する。

登録を行った場合は、以下の再起動ハンドオフを**必ず**出力して停止する。

1. 作業 ID、実在する test-cases.yaml と test-results.yaml の相対リンク、未着手の工程を進捗に残す。未生成のものを保存済みと表現しない。
2. 現在のホストで新しいセッションを開始する。中断 run があれば Claude Code は `/deep-test:test resume`、Codex は `$deep-test:orchestrator-test resume` を選ぶ。未開始の場合は元の依頼を同じ作業 ID で再開する。

## 4. ツール利用可否の実判定（MCP ゲートの判定方法）

登録済みに見えても現セッションでロードされていない場合があるため、**実利用可否はツール検索機能で判定**する。オーケストレータの MCP ゲート（execution-policy.md）はこの手順を用いる。

1. ツール検索機能で `mcp__playwright__` 系ツールを検索する（例: `select:mcp__playwright__browser_snapshot`、またはキーワード `+mcp__playwright__ browser`）
2. スキーマが取得できた → **利用可**（MCP ゲート通過）
3. 1 件もマッチしない → **未ロード**（MCP ゲート停止 → セクション 3 の再起動ハンドオフ）

- 現在のホストの MCP 一覧上の登録有無だけで「利用可」と判定してはならない（登録直後のセッションでは未ロード）
- 実行スキル側でも初回のブラウザ操作前にツールの利用可否を再確認する。ゲート通過後の run 中に MCP を喪失した場合、MCP が必要な未実行ケースは skipped + reason で返す。MCP なしで完結するケースの扱いは `execution-policy.md` 2 章に従う。

## 5. 正本ツールリスト

各実行スキルが利用する Playwright MCP ツールの**正本リスト**。各実行スキルの frontmatter（allowed-tools 等）に列挙する MCP ツールは、本リストからコピーして同期する（**同期義務**: 本リスト改訂時は利用側スキル全件へ反映する）。

> 注記: `@playwright/mcp` のバージョンによりツール名・有無に差異がある場合は、**実環境の ツール検索結果を優先**する。差異を検出した時点で本リストを改訂し、各スキルへ再同期する。

| ツール（`mcp__playwright__` プレフィクスを付けて使用） | 用途 |
|---------------------------------------------------|------|
| `browser_navigate` | 指定 URL へ遷移する |
| `browser_navigate_back` | 直前のページへ戻る |
| `browser_click` | 要素をクリックする（要素 ref は直近の snapshot から取得） |
| `browser_type` | 要素へテキストを入力する |
| `browser_press_key` | キーボードのキーを押下する |
| `browser_hover` | 要素へマウスオーバーする |
| `browser_select_option` | ドロップダウンの選択肢を選択する |
| `browser_snapshot` | アクセシビリティスナップショットを取得する（要素 ref の取得元・失敗時エビデンス） |
| `browser_take_screenshot` | スクリーンショットを保存する（エビデンス収集の中核） |
| `browser_console_messages` | ブラウザコンソールのメッセージを取得する（失敗時エビデンス） |
| `browser_network_requests` | ネットワークリクエスト一覧を取得する（API 連携確認・性能補助情報） |
| `browser_evaluate` | ページ上で JavaScript を実行する（性能計測値の取得等） |
| `browser_wait_for` | テキストの出現・消滅・時間経過を待機する |
| `browser_fill_form` | 複数のフォームフィールドを一括入力する |
| `browser_handle_dialog` | alert / confirm 等のダイアログに応答する |
| `browser_tabs` | タブの一覧・作成・切替・クローズを行う |
| `browser_resize` | ブラウザウィンドウのサイズを変更する（レスポンシブ確認） |
| `browser_close` | ページを閉じる（実行終了時の後片付け） |

## 6. エビデンス出力

| 項目 | 規範 |
|------|------|
| filename 指定 | `browser_take_screenshot` は `filename` を**必ず指定**する（未指定の自動命名は raw 出力先での特定を困難にする） |
| 保存先 | filename を指定しても保存先は raw 出力先（`--output-dir`、既定 `.agent/.local/work/<ID>/workspace/deep-test/playwright/`）配下の**フラット配置**となる |
| 推奨 filename | `{case_id}_{ステップ番号 2 桁}_{ラベル}.png`（例: `TC-FUNC-001_03_submit.png`）。raw 出力先は複数ケースのファイルが混在するため、ファイル名だけでケースとステップを識別できるようにする |
| 移送 | 取得ステップの**直後**に `evidence/{run_id}/{case_id}/` へ移送する（移送手順・移送後の命名詳細は data-locations.md 参照） |
| テキスト系 | `browser_console_messages` / `browser_network_requests` の取得結果は、テキストファイルとして evidence/ に保存する |
| 機微情報 | 保存時のマスキング配慮は evidence-policy.md に従う |

## 7. ヘッドレス原則・待機・対象 URL

### 7.1 ヘッドレス原則

- 実行は常にヘッドレス（`--headless` で登録済み）。可視ブラウザの表示を前提にした手順を組まない
- 画面の目視確認はスクリーンショット・アクセシビリティスナップショットで代替する

### 7.2 待機・タイムアウト

- 固定時間の待機ではなく、`browser_wait_for` による条件待機（テキストの出現・消滅）を優先する
- ケース単位タイムアウト（既定 120 秒・上書き可）と超過時の blocked 記録は execution-policy.md に従う

### 7.3 対象 URL の扱い

| 項目 | 規範 |
|------|------|
| スキーム | http / https のいずれも対象化できる |
| 自己署名証明書 | `--ignore-https-errors`（登録時必須）により証明書エラーは無視される。ケース側での追加設定は不要 |
| 本番環境 URL | 既定で禁止（execution-policy.md 環境安全に従う） |

## 8. 関連 references

| ファイル | 参照内容 |
|---------|---------|
| execution-policy.md | MCP ゲートの位置付け・タイムアウト・環境安全・条件付き動的検証 |
| data-locations.md | raw 出力先の基準ディレクトリ解決・evidence/ への移送手順 |
| evidence-policy.md | エビデンス必須要件・機微情報マスキング |
