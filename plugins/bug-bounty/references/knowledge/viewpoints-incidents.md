# 観点表の付表: 事案・出典・関連タグ（viewpoints-incidents）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [viewpoints.md](viewpoints.md)・[viewpoints-seeds.md](viewpoints-seeds.md)

正本は `viewpoints-incidents.json`。事案は事実・一次の URL・確認日だけを自分の言葉で書く。推定は推定のまま書き、被害の数値と攻撃者の帰属は載せない。組織の名称は出典の題名にだけ現れる

## 事案の一覧

| ID | 内容 | 時期 | 出典の番号 |
|---|---|---|---|
| SC-01 | XZ Utils の配布物への悪性コードの混入 | 2024-03 | R05・R02 |
| SC-02 | 第三者の CDN（polyfill の配信元）の管理主体の交代と悪性の配信 | 2024-06 | R06 |
| SC-03 | GitHub Actions（tj-actions/changed-files・reviewdog/action-setup）のタグの付け替え | 2025-03 | R07・R02・R01 |
| SC-04 | Nx の悪性版と Ultralytics の悪性版 | 2025-08 / 2024-12 | R09・R02・R08 |
| SC-05 | 発行アカウントの乗っ取りによる悪性版（eslint-config-prettier・chalk・debug・axios） | 2025〜2026 | R02・R01・R14・R10 |
| SC-06 | 自己増殖型ワーム（Shai-Hulud・TanStack と Nx Console・ChainDrop） | 2025-09〜2026-08 | R10・R12・R02・R15・R04・R16・R11 |
| SC-07 | 脆弱性スキャナの配布物の改ざんからの連鎖（Trivy → KICS・litellm・telnyx） | 2026-02〜04 | R17・R18・R02・R01 |
| SC-08 | エディタの更新経路の乗っ取り（Notepad++） | 2025-06〜12（公表 2026-02） | R19・R20・R03・R01 |
| SC-09 | AI が存在しないパッケージ名を提示する問題 | 2024〜2025 | R21・R22 |
| FW-01 | middleware・再構成した URL による認可の迂回（Next.js・Starlette） | 2025-03 / 2026 | R02・R03・R01 |
| FW-02 | React Server Components の未認証のコード実行と再発 | 2025-12 / 2026-11 | R23・R02・R03・R01 |
| FW-03 | Apache Tomcat の設定に依存するコード実行 | 2025-03 | R02・R01 |
| FW-04 | PHP の重大なコード実行（PHP-CGI・php2shell） | 2024-06 / 2026-10 | R03・R01・R25・R26・R27 |
| CF-01 | クラウドのデータ基盤の顧客環境からのデータ窃取 | 2024-04〜06 | R29 |
| CF-02 | ソフトウェア事業者の社内メールへの侵入 | 2024-01 | R30 |
| CF-03 | 自動車メーカーのソフトウェア子会社による位置データの露出 | 2024-11〜12 | R31 |
| CF-04 | SaaS 連携の OAuth トークンによる CRM からのデータ窃取 | 2025-08 | R32・R33 |
| CF-05 | AI エージェント向け SNS の BaaS の設定不備 | 2026-01〜02 | R34 |
| JP-01 | 国内の出版・配信グループへのランサムウェア攻撃 | 2024-06 | R35 |
| JP-02 | 国内の航空・金融・通信の事業者への DDoS 攻撃 | 2024-12〜2025-01 | R36・R37・R38 |
| JP-03 | 国内の飲料グループへのランサムウェア攻撃 | 2025-09 | R39・R40 |
| JP-04 | 国内の通販事業者へのランサムウェア攻撃 | 2025-10 | R41・R42 |
| JP-05 | 国内の医療グループのデータベースへの不正アクセス（第 1 報） | 2026-11 | R43・R44 |
| JP-STATS | 国内の統計（警察白書 令和 8 年版・IPA 10 大脅威 2026） | 2026 | R45・R46 |
| AI-01 | Microsoft 365 Copilot の間接プロンプトインジェクション（EchoLeak） | 2025-06 | R03・R51 |
| AI-02 | Amazon Q Developer の VS Code 拡張への悪性コードの混入 | 2025-07 | R47・R03 |
| AI-03 | MCP サーバの欠陥と悪性化（mcp-remote・postmark-mcp） | 2025-07 / 2025-09 | R02 |
| AI-04 | OpenClaw とスキル市場 ClawHub | 2026-01〜06 | R03・R02・R48 |
| AI-05 | AI 基盤の脆弱性の KEV への追加（Langflow・LiteLLM ほか） | 2025-05〜2026-11 | R01・R02 |
| ED-01 | Ivanti Connect Secure の反復する悪用 | 2024-01〜2026-10 | R01・R49・R28 |
| ED-02 | CitrixBleed 2 と 2026 年の認証迂回 | 2025-06〜07 / 2026 | R03・R01・R50 |

## 事案の出典

題名に攻撃者の帰属や被害の件数を含む出典は、題名を省いて内容だけを示した。確認日（閲覧日）はすべて 2026-11-22。

| 番号 | 題名 | 公表日・版 | 取得 | URL |
|---|---|---|---|---|
| R01 | CISA Known Exploited Vulnerabilities Catalog（JSON） | catalogVersion 2026.11.20（2026-11-20、1,790 件） | 直接 | https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json |
| R02 | OSV の各勧告（GET /v1/vulns/{ID}・POST /v1/query で照合） | 各勧告の公開日 | API | https://api.osv.dev/v1/vulns/ |
| R03 | NVD API 2.0（各 CVE） | 各 CVE の公開日 | API | https://services.nvd.nist.gov/rest/json/cves/2.0 |
| R04 | Nx Console の勧告 GHSA-c9j4-9m59-847w（GitHub リポジトリ勧告 API） | 2026-05-18 | API | https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w |
| R05 | CISA「Reported Supply Chain Compromise Affecting XZ Utils Data Compression Library, CVE-2024-3094」 | 2024-03-29 | 直接 | https://www.cisa.gov/news-events/alerts/2024/03/29/reported-supply-chain-compromise-affecting-xz-utils-data-compression-library-cve-2024-3094 |
| R06 | Sansec の polyfill の事案の分析（題名は影響の件数を含むため省略） | 2024-06-25（06-28 まで更新） | 直接 | https://sansec.io/research/polyfill-supply-chain-attack |
| R07 | CISA「Supply Chain Compromise of Third-Party tj-actions/changed-files (CVE-2025-30066) and reviewdog/action-setup@v1 (CVE-2025-30154)」 | 2025-03-18（2025-03-26 更新） | 直接 | https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction |
| R08 | PyPI Blog「Supply-chain attack analysis: Ultralytics」 | 2024-12-11 | 直接 | https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/ |
| R09 | Nx Blog「S1ngularity - What Happened, How We Responded, What We Learned」 | 2025-09-05 | 直接 | https://nx.dev/blog/s1ngularity-postmortem |
| R10 | CISA「Widespread Supply Chain Compromise Impacting npm Ecosystem」 | 2025-09-23 | 直接 | https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem |
| R11 | The GitHub Blog「Our plan for a more secure npm supply chain」 | 2025-09-22 | 直接 | https://github.blog/security/supply-chain-security/our-plan-for-a-more-secure-npm-supply-chain/ |
| R12 | Datadog Security Labs（Shai-Hulud 2.0 の分析） | 2025-11-25（12-04 更新） | 直接 | https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/ |
| R14 | CISA「Supply Chain Compromise Impacts Axios Node Package Manager」 | 2026-04-20 | 直接 | https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager |
| R15 | TanStack「Postmortem: TanStack npm supply-chain compromise」 | 2026-05-11（2026-05-15 更新） | 直接 | https://tanstack.com/blog/npm-supply-chain-compromise-postmortem |
| R16 | Microsoft Security Blog「ChainDrop supply chain compromise: Anatomy of a self-propagating worm」 | 2026-08-04 | 直接 | https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/ |
| R17 | Trivy の勧告 GHSA-69fq-xp46-6x23（CVE-2026-33634） | 2026-03-24（2026-03-30 更新） | 直接（GitHub API） | https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23 |
| R18 | PyPI Blog「Incident Report: LiteLLM/Telnyx supply-chain attacks, with guidance」 | 2026-04-02 | 直接 | https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/ |
| R19 | Notepad++ の事案の告知（題名は攻撃者の帰属を含むため省略） | 2026-02-02 | 直接 | https://notepad-plus-plus.org/news/hijacked-incident-info-update/ |
| R20 | Notepad++「Important Clarification: Notepad++ Security Incident」 | 2026-02-05 | 直接 | https://notepad-plus-plus.org/news/clarification-security-incident/ |
| R21 | arXiv 2406.10279v3「We Have a Package for You! A Comprehensive Analysis of Package Hallucinations by Code Generating LLMs」 | v3（USENIX Security 2025 採録） | 直接 | https://arxiv.org/abs/2406.10279v3 |
| R22 | Lasso Security「Lasso Research: AI Package Hallucinations」 | 2024-03-28 | 直接 | https://www.lasso.security/blog/ai-package-hallucinations |
| R23 | React Blog「Critical Security Vulnerability in React Server Components」 | 2025-12-03 | 直接 | https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components |
| R25 | DEVCORE「Security Alert: CVE-2024-4577 - PHP CGI Argument Injection Vulnerability」 | 2024-06-06 | 直接 | https://devco.re/blog/2024/06/06/security-alert-cve-2024-4577-php-cgi-argument-injection-vulnerability-en/ |
| R26 | Cisco Talos「Unmasking the new persistent attacks on Japan」 | 2025-03-06 | 直接 | https://blog.talosintelligence.com/new-persistent-attacks-japan/ |
| R27 | CISA「Critical Vulnerabilities in PHP Require Immediate Patching」 | 2026-10-21（10-23・10-26 更新） | 直接 | https://www.cisa.gov/news-events/alerts/2026/10/21/critical-vulnerabilities-php-require-immediate-patching |
| R28 | CISA「BOD 26-04: Prioritizing Security Updates Based on Risk」 | 2026-06-10 | 直接 | https://www.cisa.gov/news-events/directives/bod-26-04-prioritizing-security-updates-based-risk |
| R29 | Google Cloud Blog（Mandiant）のクラウドのデータ基盤の顧客環境の事案の分析（題名は攻撃者の呼称を含むため省略） | 2024-06-10 | 直接 | https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion |
| R30 | Microsoft Security Blog の対応者向けの指針（題名は攻撃者の帰属を含むため省略） | 2024-01-25 | 直接 | https://www.microsoft.com/en-us/security/blog/2024/01/25/midnight-blizzard-guidance-for-responders-on-nation-state-attack/ |
| R31 | heise online（電気自動車の移動データの露出の報道） | 2024-12-28 | 直接（報道） | https://www.heise.de/-10220700 |
| R32 | Google Cloud Blog（GTIG）「Widespread Data Theft Targets Salesforce Instances via Salesloft Drift」 | 2025-08-26（08-28 更新） | 直接 | https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift |
| R33 | The Register（2025-09-06 の更新の報道） | 2025-09-08 | 検索抜粋（報道） | https://www.theregister.com/2025/09/08/drift_breach_entry_salesloft_github/ |
| R34 | Wiz Blog の BaaS の設定不備の分析（題名は露出の件数を含むため省略） | 2026-02-02 | 直接 | https://www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys |
| R35 | KADOKAWA「ランサムウェア攻撃による情報漏洩に関するお知らせ」 | 2024-08-05 | 直接 | https://www.kadokawa.co.jp/topics/12088/ |
| R36 | NISC の DDoS 攻撃に関する注意喚起（PDF。未取得） | 2025-02-04（報道による） | 未取得 | https://www.nisc.go.jp/pdf/news/press/20250204_ddos.pdf |
| R37 | ScanNetSecurity「NISC が DDoS 攻撃の対策呼びかけ」 | 2025-02-10 | 検索抜粋（報道） | https://scan.netsecurity.ne.jp/article/2025/02/10/52296.html |
| R38 | ITmedia NEWS「日本企業を狙う、相次ぐDDoS攻撃に国が注意喚起」 | 2025-02-04 | 検索抜粋（報道） | https://www.itmedia.co.jp/news/article/2502/04/1250204120/ |
| R39 | Asahi Group Holdings「Investigation Results and Future Measures on Cyberattack Data Exposure」 | 2025-11-27 | 直接 | https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html |
| R40 | Asahi Group Holdings「Measures to Prevent Recurrence of System Disruption by a Cyberattack and Strengthening the Governance System」 | 2026-02-18 | 直接 | https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html |
| R41 | アスクル「ランサムウェア攻撃の影響調査結果および安全性強化に向けた取り組みのご報告（第 13 報）」（PR TIMES） | 2025-12-12 | 直接 | https://prtimes.jp/main/html/rd/p/000000500.000021550.html |
| R42 | ITmedia NEWS の同社のレポートの報道（題名は漏えいの件数を含むため省略） | 2025-12-12 | 直接（報道） | https://www.itmedia.co.jp/news/article/2512/12/1251212106/ |
| R43 | SBC メディカルグループホールディングス「SBCメディカルグループへの不正アクセス被害による個人情報流出に関するお詫びとお知らせ（第1報）」 | 2026-11-19 | 直接 | https://sbc-holdings.com/ja/news/605 |
| R44 | テクノエッジの報道（題名は件数を含むため省略） | 2026-11-19 | 直接（報道） | https://www.techno-edge.net/article/2026/11/19/5773.html |
| R45 | 警察白書 令和 8 年版 第 3 章「ランサムウェアの情勢」 | 公開日の記載なし | 直接 | https://www.npa.go.jp/hakusyo/r08/honbun/html/cc3314000.html |
| R46 | IPA「情報セキュリティ10大脅威 2026」 | 2026-01-29（2026-05-21 更新） | 直接 | https://www.ipa.go.jp/security/10threats/10threats2026.html |
| R47 | AWS Security Bulletin「Security Update for Amazon Q Developer Extension for Visual Studio Code (Version #1.84)」 | 2025-07-23（07-25 更新） | 直接 | https://aws.amazon.com/security/security-bulletins/AWS-2025-015/ |
| R48 | Unit 42「OpenClaw's Skill Marketplace and the Emerging AI Supply Chain Threat」 | 2026-06-23 | 直接 | https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/ |
| R49 | CISA「ED 24-01: Mitigate Ivanti Connect Secure and Ivanti Policy Secure Vulnerabilities」 | 2024-01-19（補足指示 V2 は 2024-02-09、03-04 更新） | 直接 | https://www.cisa.gov/news-events/directives/ed-24-01-mitigate-ivanti-connect-secure-and-ivanti-policy-secure-vulnerabilities |
| R50 | Citrix「NetScaler ADC and NetScaler Gateway Security Bulletin for CVE-2025-5349 and CVE-2025-5777」 | 2025-06（以後改訂） | 検索抜粋 | https://support.citrix.com/external/article/CTX693420 |
| R51 | The Hacker News ほか（EchoLeak の報道） | 2025-06 | 検索抜粋（報道） | https://thehackernews.com/2025/06/zero-click-ai-vulnerability-exposes.html |

## IPA 10 大脅威 2026（組織）の関連タグ

IPA の 10 大脅威 2026（組織）を関連タグとして付ける。順位は載せず、重大度・優先度として扱わない（IPA も順位を対策の優先順位や危険度として扱わないよう明記している）。IPA「情報セキュリティ 10 大脅威 2026」（組織）を基に作成（AI 要約）

| 脅威 | 観点 |
|---|---|
| ランサム攻撃による被害 | VP-INC-JP-01・VP-INC-JP-03・VP-INC-JP-04・VP-P3-02・VP-P3-05 |
| サプライチェーンや委託先を狙った攻撃 | VP-INC-SC-01・VP-INC-SC-02・VP-INC-SC-03・VP-INC-SC-04・VP-INC-SC-05・VP-INC-SC-06・VP-INC-SC-07・VP-INC-SC-08・VP-INC-SC-09・VP-INC-SC-10・VP-INC-SC-11・VP-INC-SC-12・VP-INC-SC-13・VP-INC-AI-02・VP-INC-AI-03・VP-INC-JP-05・VP-CFG-06 |
| AI の利用をめぐるサイバーリスク | VP-INC-AI-01・VP-INC-AI-02・VP-INC-AI-03・VP-INC-AI-04・VP-INC-AI-05・VP-INC-AI-06・VP-INC-AI-07・VP-INC-SC-08・VP-INC-SC-13・VP-CFG-06・VP-LATER-01 |
| システムの脆弱性を悪用した攻撃 | VP-INC-FW-01・VP-INC-FW-02・VP-INC-FW-03・VP-INC-FW-04・VP-INC-FW-05・VP-INC-FW-06・VP-INC-FW-07・VP-INC-ED-01・VP-INC-ED-02・VP-INC-ED-03・VP-INC-ED-04・VP-INC-AI-04・VP-ASW-10 |
| リモートワーク等の環境や仕組みを狙った攻撃 | VP-INC-JP-01・VP-P3-02・VP-INC-ED-03 |
| DDoS 攻撃（分散型サービス妨害攻撃） | VP-INC-JP-06・VP-WHC-M |

鮮度: 版 2026 年版（公開 2026-01-29、最終更新 2026-05-21）。2027 年版は 2026-11-22 時点で未公表／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/10threats/10threats2026.html
