# 既知の侵害版の詳細（compromised-details）

関連のファイル: [compromised.md](compromised.md)

正本は `compromised.json`。

### CMP-01 XZ Utils（liblzma を含む）
- エコシステム: os-package／パッケージ: xz／参照の種類: version／侵害版: 5.6.0・5.6.1／範囲: —／安全な版として挙がる版: 5.4.6（CISA が切り戻し先として挙げる侵害されていない Stable の版の例）
- 識別子: CVE: CVE-2024-3094・GHSA: GHSA-rxwq-x6h5-x525／公表・勧告: 2024-03-29／KEV: 未掲載（KEV 2026.11.20 版）／影響期間（UTC）: —
- 概要: 上流の配布物（ソースの tarball）に悪性のコードが埋め込まれた。Linux ディストリビューションやコンテナのイメージに含まれ得る
- 照合: 使う（0.1.0 の lockfile 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml）には含まれない。Dockerfile などで OS パッケージの版を固定している場合に照合できる）／状態: 照合済み／事案: SC-01
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-rxwq-x6h5-x525・https://api.github.com/advisories/GHSA-rxwq-x6h5-x525
- 一次の出典: CISA「Reported Supply Chain Compromise Affecting XZ Utils Data Compression Library, CVE-2024-3094」（2024-03-29。直接）https://www.cisa.gov/news-events/alerts/2024/03/29/reported-supply-chain-compromise-affecting-xz-utils-data-compression-library-cve-2024-3094／OSV の勧告（GHSA-rxwq-x6h5-x525）（2024-03-29。API）https://api.osv.dev/v1/vulns/GHSA-rxwq-x6h5-x525

### CMP-02 tj-actions/changed-files（GitHub Actions）
- エコシステム: github-actions／パッケージ: tj-actions/changed-files／参照の種類: mutable_tag／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2025-30066・GHSA: GHSA-mrrh-fwg8-r2c3／公表・勧告: 2025-03-15（GHSA の公開）／KEV: 掲載（2025-03-18 追加）／影響期間（UTC）: 2025-03-12〜15（CISA の示す影響期間）
- 注記: 複数の版タグが遡って悪性のコミットへ付け替えられた。付け替えられたタグの一覧は調査資料に記載がなく未確認（勧告で確認する）
- 概要: Runner のメモリから秘密情報を読み出し、ワークフローのログへ出力した。公開リポジトリではログから秘密情報を読めた
- 照合: 使わない（付け替えられたタグの一覧が未確認のため機械的に照合しない。タグで参照していれば VP-INC-SC-02（完全な SHA での固定）の指摘として扱い、影響期間に動いたワークフローの秘密の入れ替えを勧める）／状態: 一部未確認（タグの一覧）／事案: SC-03
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-mrrh-fwg8-r2c3・https://api.github.com/advisories/GHSA-mrrh-fwg8-r2c3
- 一次の出典: CISA「Supply Chain Compromise of Third-Party tj-actions/changed-files (CVE-2025-30066) and reviewdog/action-setup@v1 (CVE-2025-30154)」（2025-03-18（2025-03-26 更新）。直接）https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction／OSV の勧告（GHSA-mrrh-fwg8-r2c3）（2025-03-15。API）https://api.osv.dev/v1/vulns/GHSA-mrrh-fwg8-r2c3

### CMP-03 reviewdog/action-setup（GitHub Actions）
- エコシステム: github-actions／パッケージ: reviewdog/action-setup／参照の種類: mutable_tag／侵害版: v1／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2025-30154／公表・勧告: 2025-03-18（CISA のアラート）／KEV: 掲載（2025-03-24 追加）／影響期間（UTC）: 2025-03-11（CISA の示す影響期間）
- 概要: v1 のタグが侵害された。CISA は、これが tj-actions/changed-files の侵害の起点になった可能性を挙げている（可能性の記述）
- 照合: 使う（可変のタグの一致。影響期間に動いたかを確かめ、完全な SHA での固定を勧める）／状態: 照合済み／事案: SC-03
- 点検で取得する URL: —
- 一次の出典: CISA「Supply Chain Compromise of Third-Party tj-actions/changed-files (CVE-2025-30066) and reviewdog/action-setup@v1 (CVE-2025-30154)」（2025-03-18（2025-03-26 更新）。直接）https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction／CISA Known Exploited Vulnerabilities Catalog（JSON）（catalogVersion 2026.11.20。直接）https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### CMP-04 nx（npm）の悪性版
- エコシステム: npm／パッケージ: nx／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2025-10894・GHSA: GHSA-cxm3-wv7p-598c／公表・勧告: 2025-08-27（GHSA の公開）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2025-08-26 に約 4 時間公開
- 注記: 悪性版の版の一覧は調査資料に記載がなく未確認（勧告で確認する）。関連パッケージの悪性版も公開された
- 概要: インストール時のスクリプトが利用者の環境から秘密情報を探索し、ローカルの AI ツールの利用を試み、結果を利用者のアカウントの公開リポジトリへ上げた。ほかの事業者のブログがこの ID を Trivy の勧告として誤記している（Trivy の勧告は GHSA-69fq-xp46-6x23）
- 照合: 使わない（版が未確認のため機械的に照合しない。依存の照会（OSV）の結果に identifiers の ID が出たら侵害版として扱う）／状態: 一部未確認（版）／事案: SC-04
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-cxm3-wv7p-598c・https://api.github.com/advisories/GHSA-cxm3-wv7p-598c
- 一次の出典: Nx Blog「S1ngularity - What Happened, How We Responded, What We Learned」（2025-09-05。直接）https://nx.dev/blog/s1ngularity-postmortem／OSV の勧告（GHSA-cxm3-wv7p-598c）（2025-08-27。API）https://api.osv.dev/v1/vulns/GHSA-cxm3-wv7p-598c

### CMP-05 ultralytics（PyPI）
- エコシステム: pypi／パッケージ: ultralytics／参照の種類: version／侵害版: 8.3.41・8.3.42・8.3.45・8.3.46／範囲: —／安全な版として挙がる版: —
- 識別子: PYSEC: PYSEC-2024-154／公表・勧告: 2024-12-11（PyPI の分析）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2024-12 上旬
- 注記: 版の一覧は PyPI の分析による。OSV の範囲は 8.3.41〜8.3.46
- 概要: GitHub Actions のワークフローの侵害と、Trusted Publishing の導入前から残っていた可能性がある未失効の API トークンで悪性版が発行された（1 回目は既存のワークフロー経由、2 回目はそのトークンで発行。PyPI の分析）
- 照合: 使う（PyPI の分析の 4 版で照合する。OSV の範囲の残りの版は依存の照会で確かめる）／状態: 照合済み／事案: SC-04
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2024-154
- 一次の出典: PyPI Blog「Supply-chain attack analysis: Ultralytics」（2024-12-11。直接）https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/／OSV の勧告（PYSEC-2024-154）（勧告に記載。API）https://api.osv.dev/v1/vulns/PYSEC-2024-154

### CMP-06 eslint-config-prettier（npm）の悪性版
- エコシステム: npm／パッケージ: eslint-config-prettier／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2025-54313・GHSA: GHSA-f29h-pxvx-f335／公表・勧告: 2025-07-19（GHSA の公開）／KEV: 掲載（2026-01-22 追加）／影響期間（UTC）: —
- 注記: 悪性版の版は調査資料に記載がなく未確認（勧告で確認する）
- 概要: 発行アカウントの乗っ取りで悪性版が公開され、Windows でインストール時にマルウェアを起動した（KEV の記述）
- 照合: 使わない（版が未確認のため機械的に照合しない。依存の照会の結果に identifiers の ID が出たら侵害版として扱う）／状態: 一部未確認（版）／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-f29h-pxvx-f335・https://api.github.com/advisories/GHSA-f29h-pxvx-f335
- 一次の出典: OSV の勧告（GHSA-f29h-pxvx-f335）（2025-07-19。API）https://api.osv.dev/v1/vulns/GHSA-f29h-pxvx-f335／CISA Known Exploited Vulnerabilities Catalog（JSON）（catalogVersion 2026.11.20。直接）https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### CMP-07 debug（npm）の悪性版
- エコシステム: npm／パッケージ: debug／参照の種類: version／侵害版: 4.4.2／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2025-59144・GHSA: GHSA-4x49-vf9v-38px／公表・勧告: 2025-09-08／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 調査資料に載る版だけ。勧告の全版は未確認
- 概要: フィッシングによる発行アカウントの乗っ取りで悪性版が公開された。ブラウザ内で暗号資産の送金先を書き換えるコードを含み、ブラウザ向けのバンドルに取り込んだ場合は再ビルドが必要と勧告された
- 照合: 使う（ブラウザ向けのビルド済みの成果物も対象にする）／状態: 照合済み（版は一部）／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-4x49-vf9v-38px・https://api.github.com/advisories/GHSA-4x49-vf9v-38px
- 一次の出典: OSV の勧告（GHSA-4x49-vf9v-38px）（2025-09-08。API）https://api.osv.dev/v1/vulns/GHSA-4x49-vf9v-38px／CISA「Widespread Supply Chain Compromise Impacting npm Ecosystem」（2025-09-23。直接）https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem

### CMP-08 chalk（npm）の悪性版
- エコシステム: npm／パッケージ: chalk／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: GHSA: GHSA-2v46-p5h4-248w・MAL: MAL-2025-46969／公表・勧告: 2025-09-08／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 悪性版の版は調査資料に記載がなく未確認（勧告で確認する）
- 概要: 発行アカウントの乗っ取りで悪性版が公開された（debug と同じ時期）
- 照合: 使わない（版が未確認のため機械的に照合しない。依存の照会の結果に identifiers の ID が出たら侵害版として扱う）／状態: 一部未確認（版）／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-2v46-p5h4-248w・https://api.osv.dev/v1/vulns/MAL-2025-46969・https://api.github.com/advisories/GHSA-2v46-p5h4-248w
- 一次の出典: OSV の勧告（GHSA-2v46-p5h4-248w・MAL-2025-46969）（2025-09-08。API）https://api.osv.dev/v1/vulns/GHSA-2v46-p5h4-248w／GitHub Advisory Database（GHSA-2v46-p5h4-248w）（2025-09-08。API）https://api.github.com/advisories/GHSA-2v46-p5h4-248w

### CMP-09 axios（npm）の悪性版
- エコシステム: npm／パッケージ: axios／参照の種類: version／侵害版: 1.14.1・0.30.4／範囲: —／安全な版として挙がる版: 1.14.0・0.30.3
- 識別子: GHSA: GHSA-fw8c-xr5c-95f9・MAL: MAL-2026-2307／公表・勧告: 2026-03-31／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2026-03-31 00:21〜03:20
- 概要: 発行アカウントのメールアドレスを書き換えられて乗っ取られ、悪性の依存（名称は勧告に記載）を追加した版が公開された。その依存のインストール時のスクリプトが多段の取得を行った
- 照合: 使う（影響期間にインストールした端末と CI を特定し、その実行に渡した秘密をすべて入れ替えるよう勧める（CISA））／状態: 照合済み／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-fw8c-xr5c-95f9・https://api.osv.dev/v1/vulns/MAL-2026-2307・https://api.github.com/advisories/GHSA-fw8c-xr5c-95f9
- 一次の出典: CISA「Supply Chain Compromise Impacts Axios Node Package Manager」（2026-04-20。直接）https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager／Google Threat Intelligence Group の axios の事案の分析（題名は攻撃者の帰属を含むため省略。影響期間の時刻の出典）（2026-03-31（ページのメタデータ）。直接）https://cloud.google.com/blog/topics/threat-intelligence/north-korea-threat-actor-targets-axios-npm-package／OSV の勧告（GHSA-fw8c-xr5c-95f9・MAL-2026-2307）（勧告に記載。API）https://api.osv.dev/v1/vulns/GHSA-fw8c-xr5c-95f9

### CMP-10 自己増殖型ワーム（Shai-Hulud）の悪性版の一例
- エコシステム: npm／パッケージ: 未確認／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: GHSA: GHSA-qjqf-7j6f-82c4・MAL: MAL-2025-47141／公表・勧告: 2025-09-23（CISA のアラート。活動は 2025-09-15 頃から）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 調査資料は勧告の ID だけを載せる。パッケージ名と版は未確認（勧告で確認する）。侵害されたパッケージは多数で、一覧は本資産に載せない
- 概要: 秘密情報を探索して公開リポジトリへ上げ、侵害した開発者として npm に認証して他のパッケージへ自動で伝播した（CISA）。2025-11 には後継（2.0）がインストール前のスクリプトで広がった
- 照合: 使わない（パッケージ名が未確認。依存の照会の結果に identifiers の ID が出たら侵害版として扱う）／状態: 一部未確認（パッケージ名と版）／事案: SC-06
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-qjqf-7j6f-82c4・https://api.osv.dev/v1/vulns/MAL-2025-47141・https://api.github.com/advisories/GHSA-qjqf-7j6f-82c4
- 一次の出典: CISA「Widespread Supply Chain Compromise Impacting npm Ecosystem」（2025-09-23。直接）https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem／OSV の勧告（GHSA-qjqf-7j6f-82c4・MAL-2025-47141）（勧告に記載。API）https://api.osv.dev/v1/vulns/GHSA-qjqf-7j6f-82c4

### CMP-11 TanStack のパッケージ（npm）の悪性版
- エコシステム: npm／パッケージ: 未確認／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2026-45321・GHSA: GHSA-g7cv-rxg3-hmpx／公表・勧告: 2026-05-11（事後報告。2026-05-15 更新）／KEV: 掲載（2026-05-27 追加）／影響期間（UTC）: 2026-05-11 19:20〜19:26
- 注記: 複数のパッケージに複数の悪性版が公開された（件数は事後報告を参照）。パッケージ名と版の一覧は調査資料に記載がなく未確認。事後報告は影響を Router・Start のリポジトリのパッケージに限られたとする一方、npm による削除の記録の最初に別のパッケージが挙がっており、どちらが正しいかは未確認
- 概要: pull_request_target の構成・信頼境界をまたぐキャッシュの汚染・Runner のメモリからの OIDC トークンの抽出が連鎖し、正規の Trusted Publishing の紐付けで発行された（有効な provenance が付き得る）
- 照合: 使わない（パッケージ名と版が未確認。依存の照会の結果に identifiers の ID が出たら侵害版として扱う）／状態: 一部未確認（パッケージ名と版）／事案: SC-06
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-g7cv-rxg3-hmpx・https://api.github.com/advisories/GHSA-g7cv-rxg3-hmpx
- 一次の出典: TanStack「Postmortem: TanStack npm supply-chain compromise」（2026-05-11（2026-05-15 更新）。直接）https://tanstack.com/blog/npm-supply-chain-compromise-postmortem／OSV の勧告（GHSA-g7cv-rxg3-hmpx）（勧告に記載。API）https://api.osv.dev/v1/vulns/GHSA-g7cv-rxg3-hmpx

### CMP-12 Nx Console（VS Code 拡張）の悪性版
- エコシステム: vscode-extension／パッケージ: Nx Console／参照の種類: version／侵害版: 18.95.0／範囲: —／安全な版として挙がる版: —
- 識別子: CVE: CVE-2026-48027・GHSA: GHSA-c9j4-9m59-847w／公表・勧告: 2026-05-18／KEV: 掲載（2026-05-27 追加）／影響期間（UTC）: —
- 注記: VS Code Marketplace に約 18 分、OpenVSX に約 36 分公開された。拡張機能の識別子（発行者.名前）は調査資料に記載なし
- 概要: 別の事案で漏れた開発者の資格情報から、1 人で承認なしに発行できる経路で悪性版が公開された。再発防止策は 2 人の管理者の承認
- 照合: 使う（名前と版で照合する（識別子が未確認のため、表示名で照合したときは人が確かめる））／状態: 照合済み／事案: SC-06
- 点検で取得する URL: https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w・https://api.osv.dev/v1/vulns/GHSA-c9j4-9m59-847w
- 一次の出典: Nx Console の勧告 GHSA-c9j4-9m59-847w（GitHub リポジトリ勧告 API）（2026-05-18。API）https://api.github.com/repos/nrwl/nx-console/security-advisories/GHSA-c9j4-9m59-847w／CISA Known Exploited Vulnerabilities Catalog（JSON）（catalogVersion 2026.11.20。直接）https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### CMP-13 自己増殖型ワーム（ChainDrop）の悪性版
- エコシステム: npm／パッケージ: 未確認／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: —／公表・勧告: 2026-08-04（公表元のブログ）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 無関係な複数の発行者の多数のパッケージに及んだ（件数は公表元を参照）。識別子（GHSA・CVE）・侵害パッケージの正式な一覧・期間は未確認／例に挙がった名前: keyv・flat-cache・cache-manager（公表元が例に挙げたパッケージ名。版が未確認のため、名前だけで照合しない（正規の版を誤って侵害版と扱わない））
- 概要: 盗まれたメンテナーの資格情報が初期の侵入と見られ、npm の発行トークンと Actions の OIDC の発行権限で伝播した（有効な provenance が付き得る）。多くの悪性版に対応するソースのコミット・タグがなく、tarball が直接改変されていた。盗んだ資格情報でリポジトリの .claude/settings.json・.vscode/tasks.json などへ注入して永続化した
- 照合: 使わない（識別子と版が未確認のため照合に使わない。VP-INC-SC-13（AI ツール・IDE の設定の変更の検出）の根拠として使う）／状態: 未照合（識別子・版）／一次情報は公表元の 1 件だけ（照合に使わない）／事案: SC-06
- 点検で取得する URL: —
- 一次の出典: Microsoft Security Blog「ChainDrop supply chain compromise: Anatomy of a self-propagating worm」（2026-08-04。直接）https://www.microsoft.com/en-us/security/blog/2026/08/04/chaindrop-supply-chain-compromise-anatomy-self-propagating-worm/

### CMP-14 Trivy（GitHub Releases の配布物）
- エコシステム: github-release／パッケージ: aquasecurity/trivy／参照の種類: version／侵害版: v0.69.4／範囲: —／安全な版として挙がる版: v0.69.3（2026-03-03 に有効にした immutable releases で保護）・v0.69.2（sigstore の署名で検証できる）
- 識別子: CVE: CVE-2026-33634・GHSA: GHSA-69fq-xp46-6x23・OSV: GO-2026-4919／公表・勧告: 2026-03-24（GitHub Advisory Database 上の公開。2026-03-30 更新）／KEV: 掲載（2026-03-26 追加）／影響期間（UTC）: 2026-03-19 18:22〜21:42 頃
- 注記: 当時の latest も含む
- 概要: 侵害された認証情報で悪性の版が公開された。影響を受けない条件は v0.69.3 以前・ダイジェストを指定したイメージ・ソースからのビルド・Homebrew の公式の formula（勧告）。ほかの事業者のブログが載せる GHSA-cxm3-wv7p-598c は nx の勧告で、Trivy の勧告ではない
- 照合: 使う（利用者の環境の Trivy の版を記録して照合する（併用ツールの実行は 0.2.0））／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-69fq-xp46-6x23・https://api.osv.dev/v1/vulns/GO-2026-4919・https://api.github.com/advisories/GHSA-69fq-xp46-6x23
- 一次の出典: Trivy の勧告 GHSA-69fq-xp46-6x23（CVE-2026-33634）（2026-03-24（2026-03-30 更新）。直接（GitHub API））https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23／Aqua Security ブログ「Update: Ongoing Investigation and Continued Remediation」（2026-04-01（2026-04-03 更新）。直接）https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/

### CMP-15 Trivy（Docker Hub のイメージ）
- エコシステム: docker-hub／パッケージ: 未確認／参照の種類: mutable_tag／侵害版: v0.69.5・v0.69.6／範囲: —／安全な版として挙がる版: ダイジェストを指定したイメージは影響を受けない（勧告）
- 識別子: CVE: CVE-2026-33634・GHSA: GHSA-69fq-xp46-6x23・OSV: GO-2026-4919／公表・勧告: 2026-03-24（GitHub Advisory Database 上の公開。2026-03-30 更新）／KEV: 掲載（2026-03-26 追加。CVE-2026-33634）／影響期間（UTC）: 2026-03-22 15:43〜03-23 01:40 頃
- 注記: 別途侵害された Docker Hub の認証情報で公開されたイメージのタグ。イメージ名は調査資料に記載がなく未確認
- 概要: Docker Hub に悪性のイメージのタグが公開された
- 照合: 使う（Trivy のイメージをタグで参照している設定（CI・compose 等）で照合し、ダイジェストでの固定を勧める）／状態: 一部未確認（イメージ名）／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-69fq-xp46-6x23・https://api.github.com/advisories/GHSA-69fq-xp46-6x23
- 一次の出典: Trivy の勧告 GHSA-69fq-xp46-6x23（CVE-2026-33634）（2026-03-24（2026-03-30 更新）。直接（GitHub API））https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23／Aqua Security ブログ「Update: Ongoing Investigation and Continued Remediation」（2026-04-01（2026-04-03 更新）。直接）https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/

### CMP-16 aquasecurity/trivy-action（GitHub Actions）
- エコシステム: github-actions／パッケージ: aquasecurity/trivy-action／参照の種類: mutable_tag／侵害版: —／範囲: v0.35.0 より前の版タグ（77 個中 76 個のタグが付け替えられた）／安全な版として挙がる版: v0.35.0（immutable releases で保護されていた唯一のタグ）
- 識別子: CVE: CVE-2026-33634・GHSA: GHSA-69fq-xp46-6x23・OSV: GO-2026-4919／公表・勧告: 2026-03-24（GitHub Advisory Database 上の公開。2026-03-30 更新）／KEV: 掲載（2026-03-26 追加。CVE-2026-33634）／影響期間（UTC）: 2026-03-19 17:43 頃〜03-20 05:40 頃
- 概要: 版タグが認証情報を盗む悪性のコミットへ付け替えられた。2025-04-09 より前のコミットに SHA で固定していた場合も、内部の参照により露出時間内に悪性の setup-trivy を取得し得た。GitHub のリリース画面は付け替えられたタグにも「Immutable」と表示していたため、その表示だけに頼らない（勧告と公表元のブログ）
- 照合: 使う（v0.35.0 より前のタグの参照を一致とみなす。SHA で固定していても、固定先が 2025-04-09 より前のコミットなら内部の参照の確認を勧める）／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-69fq-xp46-6x23・https://api.github.com/advisories/GHSA-69fq-xp46-6x23
- 一次の出典: Trivy の勧告 GHSA-69fq-xp46-6x23（CVE-2026-33634）（2026-03-24（2026-03-30 更新）。直接（GitHub API））https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23／Aqua Security ブログ「Update: Ongoing Investigation and Continued Remediation」（2026-04-01（2026-04-03 更新）。直接）https://www.aquasec.com/blog/trivy-supply-chain-attack-what-you-need-to-know/

### CMP-17 aquasecurity/setup-trivy（GitHub Actions）
- エコシステム: github-actions／パッケージ: aquasecurity/setup-trivy／参照の種類: mutable_tag／侵害版: —／範囲: v0.2.6 より前の版タグ（全 7 タグが付け替えられた）／安全な版として挙がる版: v0.2.6（勧告の推奨の版）
- 識別子: CVE: CVE-2026-33634・GHSA: GHSA-69fq-xp46-6x23・OSV: GO-2026-4919／公表・勧告: 2026-03-24（GitHub Advisory Database 上の公開。2026-03-30 更新）／KEV: 掲載（2026-03-26 追加。CVE-2026-33634）／影響期間（UTC）: 2026-03-19 17:43 頃〜21:44 頃
- 概要: 全 7 個の版タグが認証情報を盗む悪性のコミットへ付け替えられた
- 照合: 使う（v0.2.6 より前のタグの参照を一致とみなす）／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-69fq-xp46-6x23・https://api.github.com/advisories/GHSA-69fq-xp46-6x23
- 一次の出典: Trivy の勧告 GHSA-69fq-xp46-6x23（CVE-2026-33634）（2026-03-24（2026-03-30 更新）。直接（GitHub API））https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23／OSV の勧告（GHSA-69fq-xp46-6x23）（2026-03-24。API）https://api.osv.dev/v1/vulns/GHSA-69fq-xp46-6x23

### CMP-18 KICS の配布物（Docker イメージ・VS Code 拡張・GitHub Action）
- エコシステム: multiple／パッケージ: KICS／参照の種類: version／侵害版: —／範囲: —／安全な版として挙がる版: —
- 識別子: —／公表・勧告: 2026-03-23（GitHub リポジトリへの不正アクセスの確認）・2026-04-22（悪性の配布物の公開）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 2026-04-22 に、キャッシュされた認証情報で悪性の Docker イメージ・VS Code 拡張・GitHub Action が公開された。該当の版は公表元のページで確認する（調査資料に記載なし。未確認）。報道（検索抜粋。2026-03 の記事）では KICS の GitHub Action のタグが付け替えられたとされる（未確認）
- 概要: Trivy の事案に起因する GitHub への不正アクセスが、悪性のコードの公開につながった（公表元のインシデントのページ。2026-07-06 更新）
- 照合: 使わない（版が未確認のため照合に使わない。利用者の環境の KICS の版・ダイジェストを記録し、公表元のページで確かめるよう案内する）／状態: 一部未確認（版）／事案: SC-07
- 点検で取得する URL: —
- 一次の出典: Checkmarx「Update: Ongoing Checkmarx Supply Chain Security Incident」（2026-07-06 更新。直接）https://checkmarx.com/blog/ongoing-security-updates/／Wiz「KICS GitHub Action Compromised: TeamPCP Strikes Again in Supply Chain Attack」（2026-03（日付は検索抜粋による）。検索抜粋）https://wiz.io/blog/teampcp-attack-kics-github-action

### CMP-19 litellm（PyPI）の悪性版
- エコシステム: pypi／パッケージ: litellm／参照の種類: version／侵害版: 1.82.7・1.82.8／範囲: —／安全な版として挙がる版: —
- 識別子: MAL: MAL-2026-2144・PYSEC: PYSEC-2026-2／公表・勧告: 2026-03-24 または 2026-03-27（litellm と telnyx の勧告の公開日。どちらがどちらかは調査資料の記述からは確定できない）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 概要: 悪用された Trivy の依存を経由した API トークンの露出の後に、悪性版が公開された（PyPI の事後報告）。その後プロジェクトは Trusted Publishers を採用した
- 照合: 使う（CI で litellm を使う場合は、影響期間に動いたジョブの秘密の入れ替えも勧める）／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2026-2・https://api.osv.dev/v1/vulns/MAL-2026-2144
- 一次の出典: PyPI Blog「Incident Report: LiteLLM/Telnyx supply-chain attacks, with guidance」（2026-04-02。直接）https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/／OSV の勧告（PYSEC-2026-2・MAL-2026-2144）（勧告に記載。API）https://api.osv.dev/v1/vulns/PYSEC-2026-2

### CMP-20 telnyx（PyPI）の悪性版
- エコシステム: pypi／パッケージ: telnyx／参照の種類: version／侵害版: 4.87.1・4.87.2／範囲: —／安全な版として挙がる版: —
- 識別子: PYSEC: PYSEC-2026-3／公表・勧告: 2026-03-24 または 2026-03-27（CMP-19 と同じ注記）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 概要: litellm と同じ経緯で悪性版が公開された（PyPI の事後報告）。その後プロジェクトは Trusted Publishers を採用した
- 照合: 使う（—）／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2026-3
- 一次の出典: PyPI Blog「Incident Report: LiteLLM/Telnyx supply-chain attacks, with guidance」（2026-04-02。直接）https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/／OSV の勧告（PYSEC-2026-3）（勧告に記載。API）https://api.osv.dev/v1/vulns/PYSEC-2026-3

### CMP-21 Amazon Q Developer の VS Code 拡張
- エコシステム: vscode-extension／パッケージ: Amazon Q Developer／参照の種類: version／侵害版: 1.84.0／範囲: —／安全な版として挙がる版: 1.85.0
- 識別子: CVE: CVE-2025-8217／公表・勧告: 2025-07-23（事業者の公表。2025-07-25 更新）・2025-07-30（NVD の公開）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: 1.85.0 で修正され、1.84.0 は配布経路から削除された。拡張機能の識別子は調査資料に記載なし
- 概要: CI の設定にあった不適切なスコープのトークンで、悪性のコードがリポジトリへコミットされ、自動でリリースに含まれた。注入されたコードは構文の誤りで実行に失敗した（事業者の公表）
- 照合: 使う（名前と版で照合する（識別子が未確認のため、人が確かめる））／状態: 照合済み／事案: AI-02
- 点検で取得する URL: —
- 一次の出典: AWS Security Bulletin「Security Update for Amazon Q Developer Extension for Visual Studio Code (Version #1.84)」（2025-07-23（2025-07-25 更新）。直接）https://aws.amazon.com/security/security-bulletins/AWS-2025-015/／NVD API 2.0（CVE-2025-8217）（2025-07-30。API）https://services.nvd.nist.gov/rest/json/cves/2.0

### CMP-22 postmark-mcp（MCP サーバ）の悪性版
- エコシステム: 未確認／パッケージ: postmark-mcp／参照の種類: version／侵害版: 1.0.16／範囲: —／安全な版として挙がる版: —
- 識別子: MAL: MAL-2025-47604／公表・勧告: 2025-09-26（悪性パッケージとしての記録）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: パッケージのエコシステムは調査資料に明記がない（OSV の記録で確認する）
- 概要: この版で悪性化し、送信されるメールを外部へ流出させた（OSV）
- 照合: 使う（lockfile・MCP の定義（.mcp.json 等）の版の表記で照合する。エコシステムが未確認のため、一致したら人が確かめる）／状態: 照合済み（エコシステムは未確認）／一次情報は OSV の 1 件だけ（2 件目は未確認。照合で一致したら人が確かめる）／事案: AI-03
- 点検で取得する URL: https://api.osv.dev/v1/vulns/MAL-2025-47604
- 一次の出典: OSV の勧告（MAL-2025-47604）（2025-09-26。API）https://api.osv.dev/v1/vulns/MAL-2025-47604
