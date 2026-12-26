# サービス操作の実行条件

どのホストでも同じ操作 ID、入力、判定、承認条件を使う。[local-preflight](local-preflight.md) は接続・認証・実行を行わない。実操作は目的のサービスを指定する。現在のホストで確認できる権限と機能だけを使う。スキルの起動の書き方、質問・委譲の機能の名前、外部サービスの接続の探し方は [ホスト別の補足](host.md) にある。

## コマンドと引数

表のスキルに `operation=操作ID 引数` を渡す。サービスと操作 ID が一致しない場合は停止する。操作 ID がない自然言語の依頼では対象と操作を明確にしてから進む。引数をシェルに展開しない。

| 操作 ID | スキル | 引数 |
|---|---|---|
| `ailead-read` | `connector:ailead` | `<ailead共有URL>` |
| `azure-approve-pr` | `connector:azure` | `<PR URL / PR番号> [vote 種別（承認 / 提案付き承認 / 却下 等）]` |
| `azure-create-pr` | `connector:azure` | `<ソースブランチ> <ターゲットブランチ> [タイトル・説明の指示]` |
| `azure-post` | `connector:azure` | `<PR / 作業項目の URL・番号> <投稿内容の指示>` |
| `azure-read-pr` | `connector:azure` | `<PR URL / PR番号>` |
| `backlog-post` | `connector:backlog` | `<課題キー / 課題URL> <投稿内容の指示>` |
| `backlog-read` | `connector:backlog` | `<課題キー / 課題URL / ファイルURL / 検索キーワード>` |
| `backlog-update` | `connector:backlog` | `<課題キー / 課題URL> <変更内容（ステータス・担当者・期限等）>` |
| `github-post` | `connector:github` | `<PR URL / PR番号> <操作内容>` |
| `github-read` | `connector:github` | `<PR URL / PR番号>` |
| `google-post` | `connector:google-workspace` | `<ファイルタイトル ファイル種別>` |
| `google-read` | `connector:google-workspace` | `<ファイル名 or 検索クエリ>` |
| `projectboard-post` | `connector:projectboard` | `<対象シート + 追加するタスクの内容（タイトル・親・位置・種別）>` |
| `projectboard-read` | `connector:projectboard` | `<シートURL / tenant+projectId / タスクID（SAMPLE-67 等）>` |
| `projectboard-sheet` | `connector:projectboard` | `<シートURL / tenant+projectId+シート名>` |
| `projectboard-update` | `connector:projectboard` | `<対象タスク（SAMPLE-67 等） + 変更内容>` |
| `slack-post` | `connector:slack` | `<送信先チャンネル名 メッセージ内容>` |
| `slack-read` | `connector:slack` | `<チャンネル名 or 検索クエリ or ユーザー名>` |

読み取り指定のまま送信・変更に進まない。書き込みは差分と確定した対象・内容を提示し、今回の本人の承認を確認する。ホスト切替・通信中断後は送信先の状態を先に再確認し、結果不明の操作を自動再送しない。[本文検査の対象](safe-api-access.md)は、どのホストでも `connector:render-check` に渡す。GitHub の標準 Markdown は対象外だが、署名を含む最終内容と送信先の確認・承認は省略しない。

### 操作 ID ごとの範囲

操作 ID のある依頼では、表の「行うこと」だけを行う。範囲の外の依頼が含まれていたら、その分は行わず、対応する操作 ID を案内して止まる。どの操作 ID でも、`git commit` 以降の操作（commit・push など）は行わない。

| 操作 ID | 行うこと | 範囲の外（対応する操作 ID） |
|---|---|---|
| `ailead-read` | 認証の要らない外部共有リンクの取得 | ailead への書き込み、パスワードで保護されたリンク（どちらも非対応） |
| `azure-approve-pr` | PR の承認（vote の設定） | コメントの投稿（`azure-post`）、PR の abandon、complete（非対応） |
| `azure-create-pr` | PR の作成 | コメントの投稿（`azure-post`）、承認（`azure-approve-pr`）、complete（非対応） |
| `azure-post` | PR のスレッドか作業項目へのコメントの投稿 | PR の作成（`azure-create-pr`）、承認（`azure-approve-pr`）、メタ情報の更新、作業項目のフィールドの変更 |
| `azure-read-pr` | PR の情報・スレッド・作業項目の取得 | PR の作成（`azure-create-pr`）、コメントの投稿（`azure-post`）、承認（`azure-approve-pr`）、更新 |
| `backlog-post` | 課題へのコメントの投稿 | ステータス・担当者などの変更（`backlog-update`） |
| `backlog-read` | 課題の検索・取得、コメントの取得、共有ファイルの一覧（名前・サイズ・更新日時など） | コメントの投稿（`backlog-post`）、メタ情報の更新（`backlog-update`）、ファイルのダウンロード（非対応） |
| `backlog-update` | 依頼されたフィールドだけの更新（ステータス・担当者・優先度・期限など）。更新と同時に付けるコメントを含む | コメントだけの投稿（`backlog-post`） |
| `github-post` | 行コメント、Pending Review、PR 全体のコメント、既存のコメントへの返信、スレッドの resolve・unresolve | 読み取りだけの依頼（`github-read`） |
| `github-read` | PR の情報、変更ファイルの一覧・差分・コミットの履歴、レビュースレッドと PR 全体のコメントの一覧 | 書き込み（`github-post`） |
| `google-post` | ファイルの新規作成、テキスト・CSV のアップロード、既存のファイルのコピー | 読み取りだけの依頼（`google-read`） |
| `google-read` | ファイルの検索・内容の読み取り、最近のファイルの一覧、メタデータ・権限の確認 | ファイルの作成・コピー（`google-post`） |
| `projectboard-post` | 依頼された 1 件のタスクの追加。複数の追加は、本人の明示の指示と、対象の一覧の承認があるときだけ | 既存のタスクの更新（`projectboard-update`） |
| `projectboard-read` | シートの一覧、タスクの取得、特定のタスクの参照、CSV 化 | タスクの追加（`projectboard-post`）・更新（`projectboard-update`）、シート全体の構造解析（`projectboard-sheet`） |
| `projectboard-sheet` | シート全体の構造解析（WBS ツリー・依存関係・クリティカルパス・サマリ。読み取り専用） | タスクの追加（`projectboard-post`）・更新（`projectboard-update`） |
| `projectboard-update` | 指定されたフィールドだけの更新。複数のタスクの更新は、本人の明示の指示と、対象の一覧の承認があるときだけ | タスクの追加（`projectboard-post`） |
| `slack-post` | メッセージの送信・下書き・予約、リアクションの追加、Canvas の作成・更新 | 読み取りだけの依頼（`slack-read`） |
| `slack-read` | チャンネル・メッセージ・ユーザーの検索、チャンネルのメッセージ・スレッド・ユーザー情報・Canvas の読み取り。プライベートチャンネルと DM の検索は、本人の同意を得てから | 書き込み（`slack-post`） |

範囲の外にあって、操作 ID も「非対応」も書かれていないものは、操作 ID を付けずに頼み直してもらう。

## 接続方法

Slack・Google Drive・GitHub 等は、現在のホストが提供する認証済みの接続で対象アカウント・組織・権限が合うものを確認する。ツール検索または利用可能一覧から目的に対応するスキーマを読み、操作、宛先、公開範囲、引数、戻り値を照合する。本文の MCP 名とパラメータ例を固定しない。対応する操作が欠ける場合、サービス固有手順で許された代替経路を本人が選択しない限り、その操作だけ未実行として返す。別ホストの設定・認証情報を探索しない。

## 手順中の表記

| 機能 | 実行方法 |
|---|---|
| 質問・承認 | `UserChoice` は質問の擬似コード。選択 UI または会話で同じ内容・対象・選択肢を提示し、回答を待つ。質問機能の有無を承認や非対話モードの根拠にしない。秘密値は通常の会話で求めない。 |
| スキル起動 | `invoke` はスキル起動の擬似コード。ホストに登録されたスキルを名前と引数で指定する。専用呼出機能がなければ、導入済みの対象スキルと同梱手順を明示して開き、同じ引数・権限で実施する。未導入なら停止する。 |
| 委譲 | 許可されたサブエージェント機能がある場合のみ、[受け渡し手順](subagent-protocol.md)を使う。利用できない場合は呼び出し元に制約を返す。 |
| ファイル操作 | 同じ範囲とアクセス制限を守れる読み書き・検索・コピー機能を使う。スクリプトの Bash、Python、依存パッケージ等は個別の前提に従う。 |
| 同梱ファイル | `SKILL_DIR` は実行中の `SKILL.md` があるディレクトリ、`PACKAGE_DIR` はその 2 階層上の connector ルート。例の変数には検証した絶対パスを設定する。ホスト固有の変数、自動展開、起動時のカレントディレクトリを前提にしない。 |

## 作業ファイルが必要な場合

作業 ID の採番・再開・進捗の更新、Git の除外の設定に入っていないときの確かめ方、止まったときの進め方は、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) に従う。作業フォルダとロックを手で作らない。ここには、このプラグインに固有のことだけを書く。

1. 対象プロジェクトのルートと明示した作業 ID を確認する。`.agent/project.md` と `.agent/references/` の規約があれば従う。出力先はそのプロジェクトの `.agent/.local/work/<ID>/` に限定し、これを `SESSION_DIR`、直下の `workspace/` を `WORK_DIR` とする。配布元・ホーム・旧領域を探さない。Git 管理対象の作業ファイル、リンクやジャンクション、範囲外のパスには書き込まない。
2. 再開・委譲では親と同じ ID を使う。ブランチ・基準コミット・成果物の有無は再開の操作が照合するので、進捗の目的と未完了の工程を今回の依頼と照合する。ID や進捗の不明・不一致・競合時は停止する。最新フォルダの推測、別タスクの作成、既存ファイルの上書きをしない。
3. 進捗の更新は呼び出し元が担当する。状態・次の工程・必要な相対リンクを記録する。ailead 外部取得では、取得手順の「保存した版の記録」に従って保存4点の版記録も残す。応答本文、共有 URL、認証値や承認の引き継ぎを含めない。委譲先が新しいタスクを作ったり進捗を並行更新したりしない。
4. Git の外での進め方があるのは ailead の取得だけで、その環境構築の手順にある。ほかの操作で作業フォルダが要るときは、作業 ID を採番できない理由を伝えて止まる。
