# サービス操作の実行条件

両ホストで同じ操作 ID、入力、判定、承認条件を使う。[local-preflight](local-preflight.md) は接続・認証・実行を行わない。実操作は目的のサービスを指定する。現在のホストで確認できる権限と機能だけを使う。

## コマンドと引数

Claude Code は `/connector:操作ID 引数` または `/connector:サービス名 operation=操作ID 引数`、Codex は表のスキルに `operation=操作ID 引数` を渡す。サービスと操作 ID が一致しない場合は停止する。操作 ID がない自然言語の依頼では対象と操作を明確にしてから進む。引数をシェルに展開しない。

| 操作 ID | Codex スキル | 引数 |
|---|---|---|
| `ailead-read` | `$connector:ailead` | `<ailead共有URL>` |
| `azure-approve-pr` | `$connector:azure` | `<PR URL / PR番号> [vote 種別（承認 / 提案付き承認 / 却下 等）]` |
| `azure-create-pr` | `$connector:azure` | `<ソースブランチ> <ターゲットブランチ> [タイトル・説明の指示]` |
| `azure-post` | `$connector:azure` | `<PR / 作業項目の URL・番号> <投稿内容の指示>` |
| `azure-read-pr` | `$connector:azure` | `<PR URL / PR番号>` |
| `backlog-post` | `$connector:backlog` | `<課題キー / 課題URL> <投稿内容の指示>` |
| `backlog-read` | `$connector:backlog` | `<課題キー / 課題URL / ファイルURL / 検索キーワード>` |
| `backlog-update` | `$connector:backlog` | `<課題キー / 課題URL> <変更内容（ステータス・担当者・期限等）>` |
| `github-post` | `$connector:github` | `<PR URL / PR番号> <操作内容>` |
| `github-read` | `$connector:github` | `<PR URL / PR番号>` |
| `google-post` | `$connector:google-workspace` | `<ファイルタイトル ファイル種別>` |
| `google-read` | `$connector:google-workspace` | `<ファイル名 or 検索クエリ>` |
| `projectboard-post` | `$connector:projectboard` | `<対象シート + 追加するタスクの内容（タイトル・親・位置・種別）>` |
| `projectboard-read` | `$connector:projectboard` | `<シートURL / tenant+projectId / タスクID（SAMPLE-67 等）>` |
| `projectboard-sheet` | `$connector:projectboard` | `<シートURL / tenant+projectId+シート名>` |
| `projectboard-update` | `$connector:projectboard` | `<対象タスク（SAMPLE-67 等） + 変更内容>` |
| `slack-post` | `$connector:slack` | `<送信先チャンネル名 メッセージ内容>` |
| `slack-read` | `$connector:slack` | `<チャンネル名 or 検索クエリ or ユーザー名>` |

読み取り指定のまま送信・変更に進まない。書き込みは差分と確定した対象・内容を提示し、今回の本人の承認を確認する。ホスト切替・通信中断後は送信先の状態を先に再確認し、結果不明の操作を自動再送しない。[本文検査の対象](safe-api-access.md)は両ホストで `connector:render-check` に渡す。GitHub の標準 Markdown は対象外だが、署名を含む最終内容と送信先の確認・承認は省略しない。

## 接続方法

Slack・Google Drive・GitHub 等は、現在のホストが提供する認証済みの接続で対象アカウント・組織・権限が合うものを確認する。ツール検索または利用可能一覧から目的に対応するスキーマを読み、操作、宛先、公開範囲、引数、戻り値を照合する。本文の MCP 名とパラメータ例を固定しない。対応する操作が欠ける場合、サービス固有手順で許された代替経路を本人が選択しない限り、その操作だけ未実行として返す。別ホストの設定・認証情報を探索しない。

## 手順中の表記

| 機能 | 実行方法 |
|---|---|
| 質問・承認 | `UserChoice` は質問の擬似コード。選択 UI または会話で同じ内容・対象・選択肢を提示し、回答を待つ。質問機能の有無を承認や非対話モードの根拠にしない。秘密値は通常の会話で求めない。 |
| スキル起動 | ホストに登録されたスキルを名前と引数で指定する。専用呼出機能がなければ、導入済みの対象スキルと同梱手順を明示して開き、同じ引数・権限で実施する。未導入なら停止する。 |
| 委譲 | 許可されたサブエージェント機能がある場合のみ、[受け渡し手順](subagent-protocol.md)を使う。利用できない場合は呼び出し元に制約を返す。 |
| ファイル操作 | 同じ範囲とアクセス制限を守れる読み書き・検索・コピー機能を使う。スクリプトの Bash、Python、依存パッケージ等は個別の前提に従う。 |
| 同梱ファイル | `SKILL_DIR` は実行中の `SKILL.md` があるディレクトリ、`PACKAGE_DIR` はその 2 階層上の connector ルート。例の変数には検証した絶対パスを設定する。ホスト固有の変数、自動展開、起動時のカレントディレクトリを前提にしない。 |

## 作業ファイルが必要な場合

1. 対象プロジェクトのルートと明示したタスク ID を確認する。`.agent/project.md` と `.agent/references/` の規約があれば従う。出力先はそのプロジェクトの `.agent/.local/work/<ID>/` に限定し、これを `SESSION_DIR`、直下の `workspace/` を `WORK_DIR` とする。配布元・ホーム・旧領域を探さない。Git 管理対象の作業ファイル、リンクやジャンクション、範囲外のパスには書き込まない。
2. 新規なら `yyyyMMdd_nn_topic` 形式の未使用 ID と `progress.md` を用意する。新規時は `- 対象ブランチ／基準コミット　<branch> / <SHA>` を1行だけ記載し、プレースホルダーを実際のブランチ名と開始時のコミットの完全なハッシュに置き換える。再開・委譲では親と同じ ID を使い、進捗の目的、ブランチ、基準コミット、未完了の工程、相対リンクを照合する。ID や進捗の不明・不一致・競合時は停止する。最新フォルダの推測、別タスクの作成、既存ファイルの上書きをしない。
3. 進捗の更新は呼び出し元が担当する。状態・次の工程・必要な相対リンクを記録する。ailead 外部取得では[保存4点の版記録](../skills/ailead/references/procedures.md#保存した版の記録)も残す。応答本文、共有 URL、認証値や承認の引き継ぎを含めない。既存の進捗を更新する主担当は同じ作業フォルダに `progress.md.lock` ディレクトリを排他的に作り、読取時の SHA-256 と再照合する。一致時だけ対象ブランチと基準コミットの行を重複させず一時ファイルから原子的に置換する。競合時は別名の下書きだけを残して停止し、自分の排他だけを解放する。委譲先が新しいタスクを作ったり進捗を並行更新したりしない。
