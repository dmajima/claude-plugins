# 設定監査の観点の範囲（audit-config）

設定監査の P1・P2・P3 の区分と、0.1.0 で判定する範囲。判定の対象の正本は packet の `viewpoints`（スクリプトがプラグインのルートの観点表 `references/knowledge/viewpoints.json` から、版の範囲が 0.1.0 で areas に config を含む項目を選んだもの）で、本書は理解のための整理である。食い違えば観点表とスクリプトが正。手順は [procedures.md](procedures.md) を参照する。

## 1. P1（0.1.0 で判定する 6 区分）

| 区分 | 内容 | 主な設定の種類（在庫の category） |
|---|---|---|
| ① 秘密情報の混入と長期トークン | 設定・環境ファイル・鍵の素材への資格情報の混入、有効期限の長いトークン | app_config・key_material・ci・container |
| ② CI/CD | サードパーティの Action の完全なコミットの SHA での固定・pull_request_target・permissions の最小化・保護された Environment・OIDC のトークンの範囲・lifecycle script と依存の取得の設定（版の固定・公開からの待ち期間）・キャッシュの汚染 | ci・package_manager |
| ③ IaC・コンテナの公開設定 | 管理用のポートの全開放・公開のストレージ・root での実行・タグの非固定・ベースイメージの固定 | iac・container |
| ④ Web サーバと TLS | 推奨のセキュリティの設定・応答のヘッダ・ディレクトリの一覧の表示・エラーの表示・TLS の設定 | web_server・app_config |
| ⑤ 対象の中の抑止の設定 | `.claude` フォルダの `settings.json` の disableAllHooks・hooks・permissions・mcpServers、`.vscode/tasks.json` の自動実行、`.claude-plugin` フォルダと CLAUDE.md に、診断側の防御を弱める設定や不審な指示が無いか。見つけたら指摘にし、診断側で動いている可能性を併記する | claude_ide |
| ⑥ 悪性パッケージ | 依存の取得の設定（取得元・lifecycle script・版の固定）。悪性の版の勧告との照合は依存の段（`anaguma:audit-deps`）で行う | package_manager |

- エラーの表示は P1 に含める。例外的な状況の扱いの全体（OWASP Top 10:2025 の A10 の全体）は、この版では判定しない
- 各観点の根拠の ID（OWASP・ASVS・IPA の 20 ヶ条・TLS 暗号設定ガイドライン）は、スクリプトが観点表から台帳に入れる。エージェントとモデルは書かない

## 2. P2（0.1.0 は 2 観点だけ）

| 観点 | 0.1.0 の扱い |
|---|---|
| バックアップの分離（別の拠点・別のアカウント・別の認証・削除の保護） | IaC・設定ファイルに判定に要る記述があるときに判定する。無ければ未実施（判定できなかった）になり、「異常なし」にしない |
| ログの保全（別の保管・保持の期間・改ざんへの耐性） | 同上 |
| 認証設定（MFA・パスワードの方針・代替の認証の経路） | 判定しない（この版では扱わない）。報告書の診断範囲では「対象外（この診断では扱わない）」で、項目名と「手動確認が必要」が添えられる（確認の仕方は、プラグインの観点表にある） |

## 3. P3（範囲外。判定しない）

リポジトリと IaC から見えない事項で、毎回、報告書の「リポジトリの内容から判定できない項目」に対象外として出る。指摘の一覧の行にしない。

- クラウドの実環境の設定
- VPN などのネットワーク機器
- EDR と常時の監視の適用
- 特権アカウントの運用
- 復旧の訓練
- IaC と実環境のずれ

報告書の「診断していない範囲と制約」には、リポジトリの内容から判定できない主要な侵入経路（例: ネットワーク機器）が常に出る。モデルが P3 の事項を判定・推測で補ってはならない。

## 4. 確度の上限

| 事項 | 確度の上限 |
|---|---|
| 設定の記述だけで判定できる事項（固定の有無・権限の範囲・公開の設定） | 追跡済み（firm）まで |
| 実環境で決まる事項（実際の公開の範囲・運用） | 判定に含めない。エージェントが「実環境で確かめる事項」として修正案に書く |

- 0.1.0 は併用ツール（例: 設定の検査ツール）を使わないため、機械的な網羅性が劣る。この旨は報告書に注記される
- 観点ごとの確度の上限（観点表の `confidence_ceiling`）はスクリプトが当てる

## 5. 設定の種類（在庫の category）

在庫（B15）が、ファイル名のパターンで設定ファイルを次の種類に分ける。正本はプラグインのルートの `references/scripts/inventory/inventory.py` の `CONFIG_RULES`。

| category | 主なファイル |
|---|---|
| claude_ide | `.claude` フォルダの下・`.mcp.json`・`.claude-plugin` フォルダの下・CLAUDE.md・AGENTS.md・`.cursor` フォルダの下・`.vscode` フォルダの下・`.idea` フォルダの下 |
| ci | `.github/workflows/*.yml`・`action.yml`・`.gitlab-ci.yml`・`azure-pipelines*.yml`・Jenkinsfile・dependabot の設定 |
| container | Dockerfile・`docker-compose*.yml`・`compose*.yml`・`.dockerignore` |
| iac | `*.tf`・`*.tfvars`・`*.bicep`・CloudFormation と Serverless のテンプレート・Helm の `values.yaml`・`kustomization.yaml` |
| web_server | `nginx.conf`・`httpd.conf`・`.htaccess`・`web.config`・Caddyfile・`php.ini` |
| app_config | `appsettings*.json`・`.env` と `.env.*`・`application*.yml`・`*.properties`・`*.ini` |
| package_manager | `.npmrc`・`.yarnrc`・`pip.conf`・`nuget.config`・`package.json`・`pyproject.toml`・`*.csproj` |
| db | `*.sql` |
| key_material | `*.pem`・`*.key`・`*.p12`・`*.pfx`・SSH の鍵 |

- do_not_read（ダンプ・ログ・バックアップ・本番データの複製）に当たるファイルは、在庫が開かず、packet の `do_not_read` に入る。エージェントは読まない
