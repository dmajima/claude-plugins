# Claude Code コマンドから Codex で同じ処理を選ぶ

両ホストで共通のスキルと参照を使う。Claude Code からも右列の先頭のドル記号をスラッシュに置き換えてスキルを直接呼べる。ただし anaguma の 8 スキルは直接呼ばない内部用（`user-invocable: false`）なので、Claude Code では左列のコマンドから起動する。0.1.0 の Codex では開始の時に止まる（0.2.0 で対応する予定）。操作名の後ろに入力と既存のタスク ID を渡し、進捗・成果物を確認する。下記はシェルのコマンドではない。

| Claude Code の入口 | Codex の指定 |
|---|---|
| `/anaguma:audit` | `$anaguma:orchestrator-audit audit` |
| `/anaguma:check-refs` | `$anaguma:maintain-references check-refs` |
| `/anaguma:retest` | `$anaguma:orchestrator-audit retest` |
| `/coding:coding` | `$coding:orchestrator-coding` |
| `/coding:design` | `$coding:orchestrator-design` |
| `/connector:ailead-read` | `$connector:ailead operation=ailead-read` |
| `/connector:azure-approve-pr` | `$connector:azure operation=azure-approve-pr` |
| `/connector:azure-create-pr` | `$connector:azure operation=azure-create-pr` |
| `/connector:azure-post` | `$connector:azure operation=azure-post` |
| `/connector:azure-read-pr` | `$connector:azure operation=azure-read-pr` |
| `/connector:backlog-post` | `$connector:backlog operation=backlog-post` |
| `/connector:backlog-read` | `$connector:backlog operation=backlog-read` |
| `/connector:backlog-update` | `$connector:backlog operation=backlog-update` |
| `/connector:github-post` | `$connector:github operation=github-post` |
| `/connector:github-read` | `$connector:github operation=github-read` |
| `/connector:google-post` | `$connector:google-workspace operation=google-post` |
| `/connector:google-read` | `$connector:google-workspace operation=google-read` |
| `/connector:projectboard-post` | `$connector:projectboard operation=projectboard-post` |
| `/connector:projectboard-read` | `$connector:projectboard operation=projectboard-read` |
| `/connector:projectboard-sheet` | `$connector:projectboard operation=projectboard-sheet` |
| `/connector:projectboard-update` | `$connector:projectboard operation=projectboard-update` |
| `/connector:slack-post` | `$connector:slack operation=slack-post` |
| `/connector:slack-read` | `$connector:slack operation=slack-read` |
| `/convert-doc:add-design-html` | `$convert-doc:doc-add-design-html` |
| `/convert-doc:add-design-pptx` | `$convert-doc:doc-add-design-pptx` |
| `/convert-doc:convert-from-pptx` | `$convert-doc:doc-convert-from-pptx` |
| `/convert-doc:convert-html-full` | `$convert-doc:doc-convert-html 標準 CSS・全 JS・選択質問なし` |
| `/convert-doc:convert-html` | `$convert-doc:doc-convert-html` |
| `/convert-doc:convert-pdf` | `$convert-doc:doc-convert-pdf` |
| `/convert-doc:convert-pptx` | `$convert-doc:doc-convert-pptx` |
| `/credentials-manager:manage` | `$credentials-manager:credentials-manager manage` |
| `/deep-code-review:clear-worktree` | `$deep-code-review:pr-review clear-worktree` |
| `/deep-code-review:code-review-quick` | `$deep-code-review:code-review mode=quick` |
| `/deep-code-review:code-review-standard` | `$deep-code-review:code-review mode=standard` |
| `/deep-test:test-retest` | `$deep-test:orchestrator-test retest` |
| `/deep-test:test` | `$deep-test:orchestrator-test` |
| `/design-bridge:design-init` | `$design-bridge:bridge-init Claude Design 専用 design-init` |
| `/design-bridge:design-mock` | `$design-bridge:bridge-mock Claude Design 専用 design-mock` |
| `/design-bridge:design-pull` | `$design-bridge:bridge-pull Claude Design 専用 design-pull` |
| `/design-bridge:design-push` | `$design-bridge:bridge-push Claude Design 専用 design-push` |
| `/design-bridge:design-status` | `$design-bridge:bridge-status Claude Design 専用 design-status` |
| `/extension-toolkit:extension` | `$extension-toolkit:native-toolkit extension` |
| `/maintenance:cleanup-config` | `$maintenance:cleanup-workspace cleanup-config` |
| `/maintenance:sync-map-delete` | `$maintenance:sync-settings sync-map-delete` |
| `/maintenance:sync-map-list` | `$maintenance:sync-settings sync-map-list` |
| `/maintenance:sync-map-set` | `$maintenance:sync-settings sync-map-set` |
| `/maintenance:sync-pull` | `$maintenance:sync-settings sync-pull` |
| `/maintenance:sync-push` | `$maintenance:sync-settings sync-push` |
| `/maintenance:update-all` | `$maintenance:plugin-updater update-all` |
| `/maintenance:update` | `$maintenance:plugin-updater update` |
| `/meeting-minutes:minutes-docx` | `$meeting-minutes:minutes-composer minutes-docx` |
| `/meeting-minutes:minutes-md` | `$meeting-minutes:minutes-composer minutes-md` |
| `/project-harness:define` | `$project-harness:harness-define` |
| `/project-harness:init` | `$project-harness:harness-init` |
| `/project-harness:update` | `$project-harness:harness-update` |
| `/session-usage:session-usage` | `$session-usage:usage-report` |
| `/skill-router:router-embedding-cache` | `$skill-router:skill-router router-embedding-cache` |
| `/skill-router:router-rebuild` | `$skill-router:skill-router router-rebuild` |
| `/skill-router:router-status` | `$skill-router:skill-router router-status` |
| `/skill-router:router-toggle` | `$skill-router:skill-router router-toggle` |

## 引数と実行条件

- [セキュリティ診断](../plugins/anaguma/references/hosts/codex.md) は自分・自社と書面の承諾がある顧客の資産だけが対象。0.1.0 の Codex は診断・再確認・参照資料の点検を始めずに止まる（0.2.0 で対応する予定）。`check-refs` はメンテナ向けで、後ろに引数を付けない。
- [外部連携](../plugins/connector/references/service-context.md) はサービスと操作 ID、引数、対象、承認を照合する。事前確認と実行を区別する。
- [レビュー](../plugins/deep-code-review/references/execution-context.md) で PR を指定した場合は `pr-review` に同じモードを渡す。作業ツリー整理は一覧の提示と今回の承認が必要。
- [再テスト](../plugins/deep-test/references/test-retest-arguments.md) は `retest full`、`retest ng-only`、`retest ids=…` から選ぶ。中断した run の再開は `retest` の代わりに `resume` を渡す。
- [設計連携](../plugins/design-bridge/references/connection.md) は明示した接続先と操作権限が必要。ローカルの受け渡しには `local-design` または先頭の共通スキル名だけを使う。
- 認証の管理は対象と公開可能な別名だけを指定する。一覧・照会は `credentials-reader` に渡し、値を入力しない。
- [議事録](../plugins/meeting-minutes/references/work.md) は `minutes-md` と `minutes-docx` で通し処理を選ぶ。外部入力の利用には別途取得許可が必要。
- [拡張の作成と検査](../plugins/extension-toolkit/references/authoring.md) は対象種別ごとのスキルに振り分ける。登録・配布と案件文書の管理は独立している。
