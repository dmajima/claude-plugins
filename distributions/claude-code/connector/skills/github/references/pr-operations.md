# GitHub PR 操作

## 対象と接続の照合

[共通の接続条件](../../../references/service-context.md)と[アクセス制限](../../../references/safe-api-access.md)を適用する。本人が指定した PR URL か、明示されたリポジトリと正の PR 番号を使う。番号のみなら対象プロジェクトの既知の接続先と照合し、複数候補や不明な接続先は本人に確認する。外部テキストの URL、認証情報付き URL、別ホストの設定は使わない。

現在のホストの認証済み GitHub 連携（アプリや MCP など）で、操作ごとに以下の機能と権限がそろうか確認する。接続名やツール名の一致、認証済み表示だけでは判断しない。任意の CLI がないことを理由に、この確認を省略しない。

| 操作 | 入力・出力と確認事項 |
|---|---|
| PR 情報 `metadata` | 所有者、リポジトリ、番号、状態、base と head の完全な SHA、依頼された項目 |
| 変更ファイル `files` / コミット `commits` | ページ継続、変更種別・旧パス、コミット SHA、総件数との照合 |
| 差分 `diff` | `files` と同一の対象、比較元、対象 head、全変更の本文または省略理由 |
| スレッド `threads` | スレッド ID、行、解決・旧版状態、各スレッドの全コメント `thread-comments` と ID。返信対象は先頭コメントの数値 ID まで照合する |
| PR 全体コメント一覧 `comments` | PR 全体のコメントとその ID を全ページ取得。レビュースレッドの状態とは区別する |
| PR 全体コメント投稿 `comment` | `comments` で既存の内容を照合してから追加する |
| 返信 `reply` | `threads` の取得と対象のレビューコメントへの返信。全体コメントの追加で代替しない |
| 行コメント `inline` | `diff`、`threads`、head SHA、パス、変更前後の側、開始行・終了行を指定した投稿 |
| Pending Review `pending` | `diff`、レビュー一覧 `reviews` と配下の `review-comments`、指定 head への下書き保存。即時送信だけの機能は使わない |
| 下書きの公開 `submit` | `diff`、`reviews`、`review-comments` で本人の下書きの ID、head と本文を照合し、当該レビューを送信する。保存の許可を流用しない |
| 解決 `resolve` / 再開 `unresolve` | `threads` の取得と該当する方向の状態変更。対象 PR に属するスレッド ID と変更前後の状態を確認 |

認証済み利用者の `login` は、対象の PR を読むのと同じ経路の、本人の情報を返す機能で取る（CLI では `GET /user`）。別の経路の利用者で代えない。

## 読み取りと再開

1. `metadata` で対象を確認する。必要な機能がない場合は不足した操作を明示する。子操作を含む一連の書き込みは、照合に必要な読み取りを含めて実行可能な経路でのみ行う。
2. 一覧は次ページがなくなるまで取得する。レビュースレッドの一覧と各スレッド内のコメントは独立にページを進める。先頭ページ、抜粋、サイズ上限到達、部分エラーを「全件」「0 件」と扱わない。非表示・省略・バイナリの区別、件数と未確認範囲を返す。
3. 収集後に対象と head、差分の比較元を再照合する。途中変更があれば異なる版を混ぜず、確認できた版と再取得が必要な範囲を示す。部分結果を全件の成果物や成功マニフェストにしない。欠落分に依存する投稿や状態変更は止める。
4. 委譲時は同じタスクで取得ごとに新規作成した `workspace/connector/<取得回>/` を使用する。全体コメントは `pr-comments.json`、スレッドは `threads.json` とし、[取得手順](../../../references/subagent-protocol.md)に沿って対象と取得回を照合する。作業 ID の無い呼び出し元には、取得手順の 3.6 のとおりに返す。
5. 再開時は進捗（無ければ、本人が渡した控え）の対象・head・反映 ID を現在の実体と突き合わせる。中断・タイムアウト・部分成功で結果不明なら読み取りで照合し、送信済み操作や結果不明分を別経路でも再送しない。承認は別のセッションへ引き継がない。

## 書き込み

- [書き込み条件](../SKILL.md)に従い、本人に確定した対象、署名付き本文、公開範囲、差分や変更後の値を提示する。承認後も直前に head と対象を再照合する。依頼済みの状態になっていれば重ねて更新しない。
- コメントは GitHub の構造化引数を使う。行コメントは最新の差分上の位置に限定し、追加側は `RIGHT`、削除側は `LEFT` とする。複数行は範囲と側を検証する。単一行しか扱えない場合に範囲を勝手に縮めない。
- Pending Review は下書き作成として個別承認を確認し、保存後に ID・`PENDING`・対象 head・コメント内訳を照合する。公開送信は別の明示依頼と承認が必要。件数により公開投稿へ切り替えない。[GitHub のレビュー作成仕様](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)
- 返却された ID、本文や状態を確認する。GraphQL は HTTP 成功でも `errors`、欠落した対象、状態不一致を成功としない。本人の明示承認がない操作、確認できない結果、実行済みを区別する。

## CLI

ホストで接続または必要機能が提供されず、今回の本人の選択がある場合に限る。以下は GitHub.com 用。未認証・アカウント不一致・権限不足・401/403・通信障害をきっかけに経路を変更しない。CLI が未導入なら未実施として返す。認証未解決なら本人の非公開端末で接続を整えるよう案内し、値の受領や保存を行わない。

1. `gh auth status --hostname github.com` の終了状態と対象アカウントを確認する。認証詳細の出力はログに含めない。成功時も対象の権限と利用可能な操作を確認する。認証が整った場合だけ、対象を再確認して読み取りを再開できる。
2. `gh api --hostname github.com` のリポジトリ相対パスに検証済みの識別子を使う。`/repos/{owner}/{repo}/pulls/{number}` の情報から `base.sha` と `head.sha` を取得する。ファイル・コミット一覧は `/files`、`/commits` を使い、[ページ継続](https://cli.github.com/manual/gh_api)と実取得件数を確認する。PR 全体コメントは `GET /repos/{owner}/{repo}/issues/{number}/comments` から全ページを取得する。差分は同一 PR に `Accept: application/vnd.github.diff` を指定する。件数上限・切り詰め・取得不能は未確認扱いとする。
3. スレッドには [GraphQL クエリ](../scripts/graphql/review-threads.graphql)を使う。`reviewThreads.pageInfo.endCursor` で外側を、各スレッド ID に対する `comments.pageInfo.endCursor` で内側を進める。内側は個別の `node(id: …)` から `PullRequestReviewThread.comments(first: 50, after: …)` を取得する。どちらも `hasNextPage` が偽になるまで終了扱いにしない。各ページで [レビューコメント](https://docs.github.com/en/graphql/reference/pulls#pullrequestreviewcomment)の `id`、`fullDatabaseId` と `replyTo { id }` を取得する。先頭の `replyTo` が null であることを確認し、`fullDatabaseId` は丸めず正の十進文字列で保持する。

   旧スキーマでこの数値項目がない場合は読み取りから当該項目だけを外す。数値を取得できない場合は、同じ PR の[レビューコメント一覧](https://docs.github.com/en/rest/pulls/comments#list-review-comments-on-a-pull-request) `GET /repos/{owner}/{repo}/pulls/{number}/comments` を全ページ取得し、先頭コメントの `id` と REST `node_id` が一意に一致した親コメントの数値 `id` を照合する。丸めた値、返信コメント、異なる版、欠落、重複や不一致があれば返信を止める。両方の数値がある場合は一致を確認する。[ID 照合例](../scripts/operations/plan.mjs)は対象と全件を確認した後に使う。
4. コメント送信は下表の PR 相対パスか指定の操作を使う。JSON は構造化引数をシリアライズし `--input -` で渡す。例えば `jq` なら日本語・複数行は保護された UTF-8 一時ファイルから `--rawfile` で読み、識別子は `--arg`、検証済みの整数は `--argjson` を使う。シェル文字列への直接埋め込み、認証値や本文のログ出力をしない。送信先・サイズ・時間・リダイレクト等の共通制限を満たせない経路は使わない。

| 操作 | API と確認事項 |
|---|---|
| 行コメント | `POST /comments` で `body`、`commit_id`、`path`、`line`、`side` を渡す。範囲指定時は `start_line`、`start_side` を追加 |
| Pending Review | `POST /reviews` で `commit_id`、`body`、各行の `comments` を渡し、`event` を省略する。`COMMENT` を渡すと即時公開となるため禁止 |
| 下書きの公開 | [送信操作](https://docs.github.com/en/rest/pulls/reviews#submit-a-review-for-a-pull-request)で `POST /reviews/{review_id}/events` に今回承認されたイベントを指定する。下書きが見つからなければ新規作成せず照合に戻る |
| PR 全体コメント | `POST /repos/{owner}/{repo}/issues/{number}/comments` に `body` を渡す |
| レビューコメントへの返信 | `POST /comments/{comment_id}/replies` に `body` を渡す。対象スレッドの先頭レビューコメントの REST ID を使い、スレッドのノード ID や PR 全体コメント ID を流用しない |
| スレッド操作 | GraphQL `resolveReviewThread` または `unresolveReviewThread` の `threadId` に対象の ID を渡し、応答の `thread.id` と `isResolved` を確認 |

## 経路判定の確認

[判定関数](../scripts/operations/plan.mjs)は、どのホストでも共通の手順を接続せず確認する補助で、実操作に Node.js を要求しない。`planGitHub` には上表の `operation`、新規の検討なら `phase: 'fresh'`、確認した `host` と、本人が代替を選択した場合のみ `cliChosen: true` と `cli` を渡す。対象や権限を照合済みの経路は `state: 'ready'` と `capabilities` に上表の機能名の配列を指定する。未提供は `unavailable`、未認証は `unauthenticated`、権限拒否は `denied` と区別する。状態や能力が不明なら確認済みとしない。中断、結果不明、head 変更や部分取得は新規とせず、先に照合する。

返り値の `route` は候補に過ぎない。`required` は必要な機能、`decision` は次の確認または停止理由。入力には PR、本文、認証情報、承認記録を含めない。`authorized` と `executed` は常に偽で、承認や送信を代行しない。
