# プラグインの担当範囲とホストを切り替える手順

## 役割の確認

カタログは [Claude Code](../.claude-plugin/marketplace.json) と [Codex](../.agents/plugins/marketplace.json) に分け、配布先は同じ `plugins/<名前>/` とする。共通スキルは双方が同じ `SKILL.md` と資料を使う。起動は Claude Code が `/プラグイン名:スキル名`、Codex が `$プラグイン名:スキル名`。互換インポートは使わない。

全14本の96スキルを両ホストで選択できる。必要なプラグインを個別に導入し、名前と引数は [コマンド56件の対応表](commands.md) で確認する。共通のスキルを直接呼べるため、相手のホストや互換インポートは不要。ただし anaguma の 0.1.x は診断に Claude Code が要る（8 スキルは直接呼ばずにコマンドから起動し、Codex では開始の時に止まる。0.2.0 で対応する予定）。接続先の利用権限、ホストごとの承認、依存ソフトの有無で実行できる範囲は変わる。

| プラグイン | 共通スキル | 担当する業務 | 実行条件と境界 |
|---|---:|---|---|
| extension-toolkit | 12 | 拡張の作成、役割・コマンド・フックの設計、検査、登録、公開支援 | [配布物](../plugins/extension-toolkit/references/authoring.md) が対象。案件の初期化や仕様同期は行わない。公開は別途許可が必要 |
| project-harness | 7 | 要件・仕様の整備、案件のコード差分の文書反映、鮮度通知、進捗管理。画面設計書・モックのローカルでの作成、機能仕様との対応と更新漏れの確認、版の保存と受領版の照合、モックの撮影 | 案件の文書が対象。プラグインの版や登録を変更しない。画面は[管理の仕様](../plugins/project-harness/references/screen-spec.md)・[ローカルの受け渡し](../plugins/project-harness/references/local-design.md)・[撮影](../plugins/project-harness/skills/mock-capture/references/procedures.md)だけを扱う。外部の設計サービスへの送信と取得の機能はなく、版の保存は送信ではない。撮影は案件ごとの撮影環境（Python 3.12〜3.14 と Chromium）が要り、構築は承認を得て行う |
| coding | 11 | 案件規約、設計・実装の進行と8言語の規約適用 | 必須の独立レビューを手配できない工程は保留する |
| investigation | 2 | 仕様・原因・影響範囲・技術の調査、過去の調査の再検証 | 調査対象は変更しない。標準以上は [台帳](../plugins/investigation/references/ledger.md) に記録し、独立した反証がなければ「確定」にしない。[手元にないリポジトリ](../plugins/investigation/references/sources/remote.md) は作業フォルダに複製する。クラウドでは作業フォルダが後で消えるため、[報告書の残し方](../plugins/investigation/references/report.md) を選んでもらう |
| maintenance | 3 | 作業整理、更新、設定の取得と反映 | 設定をホスト間で自動コピーしない。Codex の案件限定更新には案件別の既存プロファイルが必要。整理の共通処理は候補と保護理由の表示まで |
| convert-doc | 6 | HTML・PDF・PowerPoint の出力、PowerPoint 取り込み、デザイン追加 | 変換の外部送信には依頼ごとの許可が必要。PDF は Playwright と Chromium を使う |
| meeting-minutes | 6 | 文字起こし、構成、突合、Markdown・Word 出力 | 外部取得には対象のコネクタ、Word には python-docx が必要 |
| deep-test | 15 | 解析、設計、環境準備、テスト実行、結果検証、報告、再試験 | 実行の許可と環境を確認し、同じ実績 YAML と run を再開する |
| deep-code-review | 10 | 差分、観点別・PR レビュー、作業ツリー整理 | リモート操作には対象の権限、投稿・解決・削除には個別承認が必要 |
| anaguma | 8 | 範囲と承諾の確認、コード・依存・設定の診断と報告、修正後の再確認、参照資料の点検 | 自分・自社と書面の承諾がある顧客の資産だけが対象。対象のコードと設定は変更しない（報告書と承諾の記録だけを、対象の `.agent/.local/plugins/anaguma/` に置く）。Claude Code は権限モード auto で使う。診断したセッションは封印されるので、続きは新しいセッションの retest で行う。0.1.x の Codex は開始の時に止まる（0.2.0 で対応する予定） |
| connector | 9 | 7サービス18操作、事前確認、レンダリング確認 | 接続可能なサービス、対象、操作、権限を確認する。事前確認による実行許可の発行はない |
| credentials-manager | 3 | OS 保管手順、指定済み JSON の管理・照会、秘密値の入力注意 | 実操作は本人の非公開端末。旧ストアの自動選択、値や承認の共有はしない |
| session-usage | 2 | 現在または指定したセッションの使用量と匿名 CSV 集計 | ホスト固有の記録方式を区別し、履歴は統合しない |
| skill-router | 2 | 自動と手動の推薦、索引・キャッシュ・トグル管理 | Codex は Python 3.11 以上。標準の導入先で版を一意に特定できない場合は自動推薦を保留する |

## フックと担当の扱い

両マニフェストは [Codex のフック仕様](https://developers.openai.com/codex/hooks) にある暗黙探索を避けるためホスト別のファイルを指定する。Claude Code は `adapters/claude-code.json`、Codex は `adapters/codex.json` を使用する。Bash と jq が必要。Codex では `/hooks` で出所と内容を確認する。信頼付与や設定を引き継がない。通知なしを検査成功の根拠にしない。

| プラグイン | 各ホストの処理数 | 検査する契機 |
|---|---:|---|
| extension-toolkit | 3 | 編集時の担当案内、コミット前と停止時の版検査 |
| project-harness | 1 | 開始・再開時の案件仕様の鮮度 |
| anaguma | 4 | 診断区間と封印の間の操作前の検査、質問の回答の記録、終了時の封印、開始・再開時の封印の掛け直し。Codex の 0.1.x は何もしない入口 |
| credentials-manager | 3 | 開始時の注意、入力時と操作前の検査。Codex は設定ファイルを書かずセッションに案内 |
| skill-router | 2 | 開始時の推薦索引と入力時の推薦 |

`agents/` の37件は担当の目的・禁止事項・期待する結果を定義した資料。登録された役割または利用できる委譲機能に同じ担当範囲を指定する。独立性の必須条件を一人での自己確認で代替しない。実際に使えるホスト機能と許可を先に確認する。

## 同じタスクを続ける

1. 対象の worktree で `.agent/project.md` と `.agent/references/` があれば、その仕事に必要な規約を読む。`.agent/.local/` 全体の Git 除外と未追跡を確認する。
2. 同じ `.agent/.local/work/<ID>/progress.md` と成果物を使う。再開時に新規採番しない。送る側が目的、完了・未完了、制約、成果物への相対リンク、次の作業を記録し、受ける側が対象ブランチ、基準コミット、リンク先を照合する。更新直前に排他中のハッシュを再確認し、競合時は下書きを残す。
3. [進捗操作](../plugins/project-harness/references/project.md)の `work.mjs` は初回コミットのある Git 案件で単体利用できる。他のプラグインが作った進捗を再開する際に、案件の文書体系を新設する必要はない。別の worktree、端末へは許可した進捗と成果物だけを明示して渡す。
4. `.agent/references/.sync-state.json` は案件のコードと仕様書の照合基準。作業の完了やプラグインの版上げで更新しない。toolkit の旧 `init-project` は廃止した。過去に生成した資料はそのまま残し、基準が欠ける案件は監査まで停止する。
5. 指定の作業 ID が見つからない場合、候補が複数ある場合、基準コミットやリンク先が一致しない場合は作業を止める。許可や認証情報を引き継がず、必要な承認は操作ごとに確認する。

## 配布元と利用先の違い

このマーケットプレイスのルートでは `.agent/` を Git 管理から外す。配布用のカタログは `.agents/plugins/` と `.claude-plugin/` にあり、各プラグインは `plugins/` の中にある。

利用先で `project-harness` を使う場合は、その案件で作成した `.agent/project.md` と `.agent/references/` をチームで管理する。案件の `/.agent/.local/` は作業者固有の記録を含むため Git 管理から外す。配布元の `.gitignore` を案件に転用しない。

[検証手順と対象範囲](verification.md)では、配布物の確認と架空の案件での引き継ぎ試験を分けて説明する。
