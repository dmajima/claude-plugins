# 観点表の詳細: 事案由来のチェック項目（サプライチェーン）
出典: Claude-BugHunter（https://github.com/elementalsouls/Claude-BugHunter 、8258d29。Sachin Sharma。MIT / CC BY 4.0）の hunt-* の「Common Root Causes」節の一部（各項目の upstream 欄に記載）。
改変: 日本語化・防御用途への再構成（攻撃の手順・入力値の例・回避の方法は持ち込まない）。SPDX: MIT AND CC-BY-4.0。ライセンス本文はプラグイン直下の references/licenses/。

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [viewpoints.md](viewpoints.md)・[viewpoints-incidents.md](viewpoints-incidents.md)・[viewpoints-seeds.md](viewpoints-seeds.md)

正本は `viewpoints.json`（項目は 1 行 1 件）。

### VP-INC-SC-01 依存の全体を、脆弱性の勧告と悪性パッケージの情報の両方と照合する
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ⑥・8.3）／網羅 audit／手段 依存（deps）／P P1（⑥）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-DEPS／言語 all／健康診断 —
- 根拠: CWE CWE-506／OWASP A03:2025／事案 SC-03・SC-04・SC-05・SC-06・SC-07・AI-02・AI-03／関連: VP-INC-FW-01／seed: —／元の ID: C-SC-01
- 検出の観点: lockfile の全依存（推移的な依存を含む）を、脆弱性の勧告に加えて悪性パッケージの勧告（OSV の MAL-、GHSA の malware）と照合する。0.1.0 の lockfile は 3 形式（requirements.txt の == で固定した行・package-lock.json の lockfileVersion 2・3・pnpm-lock.yaml）で、4 形式目以降（yarn.lock・poetry.lock・uv.lock・NuGet の packages.lock.json など）は版の範囲外（OUT_OF_RELEASE_SCOPE の細目: lockfile 形式）として「未確認」にし、「該当なし」にしない（LD-37）。CI で使うツール・IDE の拡張・MCP サーバも依存として扱い、lockfile に無いものは compromised.json と設定の参照で照合する
- 根本原因: (1) 発行アカウントの乗っ取り・CI の侵害・配布物の改ざんで、正規の名前のまま悪性版が配られた（SC-03〜07・AI-02・AI-03）
- 修正方針: 悪性版・侵害版を使っていたら安全な版へ固定し直し、影響期間にインストール・実行した環境の秘密をすべて入れ替える
- 確かめ方: 依存: 照会の結果の ID（別名を含む）と版で確かめる。回帰: 修正後の lockfile で再照合する
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 2026-11-22 時点（版の表記なし。GET /v1/vulns/{id}・POST /v1/query・POST /v1/querybatch）／確認日 2026-11-22／層 月次（35 日）／次回確認の目安 2026-12-27／出典 https://google.github.io/osv.dev/api/・https://docs.github.com/en/rest/security-advisories/global-advisories・https://api.osv.dev/v1/vulns/・https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://nx.dev/blog/s1ngularity-postmortem・https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/・https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/・https://aws.amazon.com/security/security-bulletins/AWS-2025-015/・https://services.nvd.nist.gov/rest/json/cves/2.0

### VP-INC-SC-02 GitHub Actions の外部の Action を完全なコミット SHA で固定する
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ②（完全な SHA 固定）・8.3）／網羅 audit／手段 静的・設定（config）／P P1（②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-CICD／言語 all／健康診断 —
- 根拠: CWE CWE-829／OWASP A03:2025／事案 SC-03・SC-06・SC-07／関連: VP-INC-SC-03／seed: SEED-CFG-GHA-PIN／元の ID: C-SC-02
- 検出の観点: ワークフローの uses: が、タグ・ブランチの参照か、40 桁の完全なコミット SHA か。固定した Action の内部（複合アクション）から呼ぶ参照も追う
- 根本原因: (1) 可変のタグが遡って悪性のコミットへ付け替えられた（SC-03・SC-07）／(2) SHA で固定しても、固定先の内部に可変の参照が残ると守れない（SC-07）
- 修正方針: 完全な SHA で固定し、更新は差分を確かめてから取り込む。組織で許可した Action だけを使う設定にする
- 確かめ方: 設定: ワークフローの定義を読む
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction・https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/

### VP-INC-SC-03 pull_request_target などで、フォーク由来のコードの実行と外部入力の式の直接の展開をしない
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ②（pull_request_target）・8.3）／網羅 audit／手段 静的（config）／P P1（②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-CICD／言語 all／健康診断 —
- 根拠: CWE CWE-78・CWE-94／OWASP A05:2025・A03:2025／事案 SC-04・SC-06／関連: VP-INC-SC-04／seed: SEED-CFG-GHA-EXPR・SEED-CFG-GHA-PRT／元の ID: C-SC-03
- 検出の観点: pull_request_target・workflow_run のジョブで、フォーク由来のコードのチェックアウト・ビルド・キャッシュの保存をしていないか。PR の題名・本文などの外部入力の式を run: に直接展開していないか。既定のブランチ以外のブランチのワークフローも対象にする
- 根本原因: (1) 特権の文脈で動くワークフローが、PR の題名をシェルに直接展開していた（SC-04）／(2) 脆弱なワークフローが既定のブランチからは除かれていたが、古いブランチに残っていた（SC-04）／(3) フォークとベースの信頼境界をまたいで Actions のキャッシュが汚染された（SC-06）
- 修正方針: 特権の要るジョブと外部入力を扱うジョブを分け、外部入力は環境変数を経て引用付きで使う。pull_request_target でフォークのコードを実行しない。古いブランチのワークフローも直すか消す
- 確かめ方: 静的: 全ブランチのワークフローの定義を読む（git の読み取りだけ）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://nx.dev/blog/s1ngularity-postmortem・https://api.osv.dev/v1/vulns/・https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/

### VP-INC-SC-04 OIDC の発行権限を持つジョブを分け、発行に承認をかける
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ②（保護された Environment・OIDC の範囲〔id-token: write〕・キャッシュの汚染））／網羅 audit／手段 静的・設定（config）／P P1（②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-CICD／言語 all／健康診断 —
- 根拠: CWE CWE-345／OWASP A08:2025・A03:2025／事案 SC-04・SC-06・AI-02／関連: VP-INC-SC-05／seed: SEED-CFG-GHA-CACHE・SEED-CFG-GHA-OIDC／元の ID: C-SC-04
- 検出の観点: id-token: write や発行用のトークンを持つジョブが、キャッシュの復元・テスト・依存のインストールを行っていないか。発行のジョブが保護された Environment の下にあるか（Environment の保護と承認者の設定はリポジトリ側の設定で、定義ファイルからは参照だけが分かる）
- 根本原因: (1) OIDC の信頼発行の紐付けには発行ごとのレビューがなく、設定の後はジョブ内の任意のコードが発行できるトークンを得られる（SC-06 の事後報告の指摘）／(2) 1 人で承認なしに発行できた（SC-06）
- 修正方針: 発行のジョブを最小にし、キャッシュの復元・テスト・依存の導入を同じジョブで行わない。保護された Environment と複数人の承認をかける
- 確かめ方: 静的: 定義ファイルは追跡済みまで。リポジトリの Environment の保護の設定は実環境のため判定不能（利用者が確かめる）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://nx.dev/blog/s1ngularity-postmortem・https://api.osv.dev/v1/vulns/・https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/・https://aws.amazon.com/security/security-bulletins/AWS-2025-015/・https://services.nvd.nist.gov/rest/json/cves/2.0

### VP-INC-SC-05 長期の発行トークンを減らし、Trusted Publishing へ移す
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ①（長期トークン）・8.3（Trusted Publishers））／網羅 audit／手段 設定（config）／P P1（①・②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-SECRETS／言語 all／健康診断 —
- 根拠: CWE CWE-522／OWASP A07:2025・A03:2025／事案 SC-04・SC-07／関連: VP-INC-SC-04・VP-INC-CF-09／seed: SEED-CFG-GHA-TOKEN・SEED-SEC-07／元の ID: C-SC-05
- 検出の観点: 発行のワークフローが、長期のトークン（レジストリの API トークン）の秘密を参照しているか、OIDC の信頼発行（Trusted Publishing）を使っているか。移行の後に、使われなくなったトークンの参照が残っていないか
- 根本原因: (1) Trusted Publishing の導入前から残っていた可能性がある未失効のトークンで、悪性版が発行された（SC-04）／(2) CI の秘密が盗まれ、別のプロジェクトの発行へ連鎖した（SC-07）
- 修正方針: Trusted Publishing に移し、使わなくなったトークンを失効させる
- 確かめ方: 設定: 定義ファイルの参照は追跡済み。レジストリ側のトークンの棚卸しは実環境のため判定不能（利用者が確かめる）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://nx.dev/blog/s1ngularity-postmortem・https://api.osv.dev/v1/vulns/・https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-SC-06 パッケージマネージャの設定で、インストール時のスクリプトと最新版の即時の取得を止める
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ②（lifecycle script と依存の取得の設定〔ピン留め・クールダウン〕）・8.3）／網羅 audit／手段 設定（config）／P P1（②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-CICD／言語 all／健康診断 —
- 根拠: CWE CWE-506／OWASP A03:2025／事案 SC-05・SC-06・SC-07／関連: VP-INC-SC-01／seed: SEED-CFG-NPMRC／元の ID: C-SC-06
- 検出の観点: npm の ignore-scripts=true と min-release-age、uv の exclude-newer、ハッシュ付きのロック（requirements.txt のハッシュの指定・package-lock.json と pnpm-lock.yaml の integrity）、CI での lock に従うインストールの設定があるか（.npmrc・pyproject.toml・uv の設定・CI の定義）
- 根本原因: (1) インストール時のスクリプトが自動で実行された（SC-05・SC-06）／(2) 版を固定せず最新を取得する導入が多かったと推定されている（SC-07。PyPI の推定）
- 修正方針: インストール時のスクリプトを既定で止め、要るものだけを許す。公開から一定の期間を置いて取り込む（クールダウン。CISA は npm の min-release-age=7 を推奨）。CI は lock に従うインストールにし、ハッシュ付きのロックを使う
- 確かめ方: 設定: 設定ファイルを読む
- 現行仕様での補正: オプションの名前と既定値はツールの版で変わるため、月次で確かめる
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 月次（35 日）／次回確認の目安 2026-12-27／出典 https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/

### VP-INC-SC-07 依存の追加の差分で、新しい推移的依存・インストールスクリプト・URL の指定・公開直後の版を確かめる
- 区分: 0.1.x（仕様書 8.2・8.3 の 0.1.0 の観点に無い（差分の基準と公開日の取得が要る））／網羅 audit／手段 静的（static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-829／OWASP A03:2025／事案 SC-05・SC-06／関連: VP-INC-SC-06／seed: —／元の ID: C-SC-07
- 検出の観点: 新しく加わった推移的依存、インストールスクリプトを持つ依存、git URL・tarball URL での指定、optionalDependencies、公開から日の浅い版
- 根本原因: (1) 悪性の任意の依存が、導入の失敗を黙って捨てる挙動を利用した（SC-06）／(2) 多くの悪性版に、対応するソースのコミット・タグが無かった（SC-06）
- 修正方針: 依存の追加と更新にレビューを必須にし、URL の指定とインストールスクリプトのある依存を明示的に許可する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager・https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/

### VP-INC-SC-08 加えた依存が実在し、出所が妥当かを確かめる（AI が提案した依存を含む）
- 区分: 0.1.x（仕様書 8.2・8.3 の 0.1.0 の観点に無い（レジストリの情報の取得が要る））／網羅 audit／手段 静的・依存（static・deps）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-1357／OWASP A03:2025／事案 SC-09／関連: VP-INC-SC-07／seed: —／元の ID: C-SC-08
- 検出の観点: 加えた依存がレジストリに実在するか、発行者・作成日・利用の実績・既存の有名なパッケージとの名前の近さ。社内のパッケージの名前が公開のレジストリで先に取られていないか
- 根本原因: (1) 存在と出所を確かめないまま依存を加えた（SC-09）／(2) AI が存在しない名前を提示し、その名前で公開されたパッケージが実際にダウンロードされた（SC-09）／(3) 社内のパッケージを、公開のレジストリを優先する、または公開へ落ちる取得の設定で扱っている
- 修正方針: 社内のプロキシで未承認のパッケージを拒否する。社内のスコープ・名前空間を公開側でも確保し、取得の設定で社内のレジストリを固定する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 中（重大度ではない）
- 上流: Claude-BugHunter の skills/hunt-rce/SKILL.md（Common Root Causes。方式 2（再構成）、8258d29）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://arxiv.org/abs/2406.10279v3・https://www.lasso.security/blog/ai-package-hallucinations

### VP-INC-SC-09 第三者の CDN からのスクリプトの読み込みを棚卸しし、SRI・CSP・自前の配信を確かめる
- 区分: 0.1.x（仕様書 8.2・8.3 の 0.1.0 の観点に無い）／網羅 audit／手段 静的・設定（static・config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-829／OWASP A08:2025・A03:2025／事案 SC-02／関連: VP-CFG-04／seed: —／元の ID: C-SC-09
- 検出の観点: テンプレート・HTML の外部のドメインからの script の読み込みと integrity（SRI）の有無。CSP の script-src の許可のドメイン。管理主体が変わり得る第三者のドメイン
- 根本原因: (1) 管理主体が変わり得る第三者のドメインのスクリプトを、完全性の検証なしに実行していた（SC-02）／(2) 配信物が要求に応じて動的に作られ、SRI で固定できなかった（SC-02）
- 修正方針: 自前で配信するか、SRI で固定する（動的に作られる配信物は自前の配信へ）。CSP の script-src を必要なものに限る
- 確かめ方: 0.1.0 では手動確認の観点表として使う（CSP の report-only で実際の読み込み先を確かめる方法がある）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://sansec.io/research/polyfill-supply-chain-attack

### VP-INC-SC-10 自社の製品・ツールの自動更新とダウンロードで、署名を検証する
- 区分: 0.1.x（仕様書 8.2・8.3 の 0.1.0 の観点に無い）／網羅 audit／手段 静的・回帰（static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-494／OWASP A08:2025／事案 SC-08／関連: VP-INC-SC-11／seed: —／元の ID: C-SC-10
- 検出の観点: 更新のメタデータとインストーラの署名・証明書を検証しているか（TLS だけに頼っていないか）
- 根本原因: (1) 更新の仕組みが、更新のメタデータとインストーラを暗号学的に検証していなかった（SC-08）
- 修正方針: 署名を検証し、合わない更新を拒否する。更新のメタデータにも署名を付ける
- 確かめ方: 0.1.0 では手動確認の観点表として使う（署名の合わない更新を与えて失敗することを自社の環境で確かめる方法がある）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://notepad-plus-plus.org/news/hijacked-incident-info-update/・https://notepad-plus-plus.org/news/clarification-security-incident/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-SC-11 配布物の出所を確かめる（イメージのダイジェストでの固定ほか）
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ③（タグ非固定・ベースイメージの固定）。署名・provenance の検証と tarball の一致は 0.1.x）／網羅 audit／手段 設定・依存（config）／P P1（③）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-IAC／言語 all／健康診断 —
- 根拠: IPA IPA-20-09／CWE CWE-506／OWASP A08:2025／ASVS ASVS-V13／事案 SC-01・SC-07／関連: VP-IPA20-09・VP-CFG-03／seed: SEED-CFG-DOCKER-FROM・SEED-CFG-IMAGE／元の ID: C-SC-11
- 検出の観点: Dockerfile・compose・マニフェストのイメージの参照がタグか、ダイジェスト（@sha256:）か。ベースイメージの固定と、更新を段階的に取り込む設定
- 根本原因: (1) 上流の配布物（ソースの tarball）に悪性のコードが混入した（SC-01）／(2) コンテナのレジストリに悪性のイメージのタグが公開された（SC-07）
- 修正方針: イメージはダイジェストで固定し、更新は差分を確かめてから取り込む。署名と provenance を検証する（0.1.x）
- 確かめ方: 設定: 定義ファイルを読む
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/news-events/alerts/2024/03/29/reported-supply-chain-compromise-affecting-xz-utils-data-compression-library-cve-2024-3094・https://api.osv.dev/v1/vulns/・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-SC-12 CI の秘密の露出面を小さくする
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ①（秘密情報の混入）・②（保護された Environment・permissions の最小化））／網羅 audit／手段 設定（config）／P P1（①・②）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-CICD／言語 all／健康診断 —
- 根拠: CWE CWE-532／OWASP A02:2025／事案 SC-03・SC-07／関連: VP-INC-CF-06／seed: SEED-CFG-GHA-ECHO・SEED-CFG-GHA-PERM／元の ID: C-SC-12
- 検出の観点: ワークフローで秘密をログに出す処理、公開リポジトリのログ、秘密を参照するジョブの範囲（Environment の単位）、外部の Action へ秘密を渡す範囲、GITHUB_TOKEN の permissions
- 根本原因: (1) Runner のメモリから秘密が読み出されてワークフローのログに出力され、公開リポジトリではログから読めた（SC-03）／(2) 侵害の後の秘密の入れ替えが一斉でなく、攻撃者が新しい秘密を得た可能性がある（SC-07）
- 修正方針: 秘密は必要なジョブ・Environment だけに渡し、ログへの出力を止める。permissions を最小にする。侵害の時に全秘密を一斉に入れ替える手順を用意する（手順の整備は利用者が確かめる）
- 確かめ方: 設定: 定義ファイルは追跡済み。入れ替えの手順と実績は判定不能
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction・https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23・https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/

### VP-INC-SC-13 リポジトリ内の AI ツール・IDE の自動実行の設定の変更を検出する
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ⑤（T15）・8.3）／網羅 audit／手段 静的（static・config）／P P1（⑤）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-506／OWASP A03:2025・A08:2025／事案 SC-06・AI-03・AI-04／関連: VP-CFG-06・VP-INC-AI-05／seed: SEED-CFG-CLAUDE・SEED-CFG-VSCODE／元の ID: C-SC-13
- 検出の観点: .claude/settings.json・.vscode/tasks.json・MCP の定義などの、全ブランチでの変更と内容（自動実行・フック・接続先）
- 根本原因: (1) 盗んだ資格情報で、リポジトリの .claude/settings.json・.vscode/tasks.json などへ注入して永続化した（SC-06）／(2) MCP サーバの悪性化と欠陥（AI-03）、スキル市場の悪性のスキル（AI-04）
- 修正方針: これらのファイルをコードと同じレビューの対象にし（コードオーナーなど）、不審な変更を取り除く。影響期間に開いた端末の秘密を入れ替える
- 確かめ方: 静的: git の読み取り（全ブランチ）で差分を確かめる
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem・https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/・https://api.osv.dev/v1/vulns/・https://tanstack.com/blog/npm-supply-chain-compromise-postmortem・https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/・https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/
