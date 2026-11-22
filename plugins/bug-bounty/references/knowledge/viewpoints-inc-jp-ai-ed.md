# 観点表の詳細: 事案由来のチェック項目（国内の事案・AI・エッジ機器）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [viewpoints.md](viewpoints.md)・[viewpoints-incidents.md](viewpoints-incidents.md)・[viewpoints-seeds.md](viewpoints-seeds.md)

正本は `viewpoints.json`（項目は 1 行 1 件）。

### VP-INC-JP-01 外部から到達できる機器・管理画面・リモートアクセス（VPN・RDP）の棚卸しと MFA
- 区分: 範囲外（VPN などのネットワーク機器は設定監査の P3（範囲外）。IaC で管理ポートを全開放する設定は VP-CFG-01）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-308／OWASP A07:2025・A02:2025／事案 JP-03・JP-04・JP-STATS／関連: VP-P3-02・VP-CFG-01／seed: —／元の ID: C-JP-01
- 検出の観点: リポジトリと IaC から見えない
- 根本原因: (1) 警察白書（令和 8 年版）では、ランサムウェアの感染経路の有効回答 92 件のうち VPN 機器が 61 件（66.3%）、リモートデスクトップが 19 件（20.7%）／(2) グループの拠点のネットワーク機器を通じて侵入されたと公表された（JP-03）
- 修正方針: 利用者が外部から到達できる機器を棚卸しし、全リモートアクセスに MFA をかける
- 確かめ方: 手動確認。報告書の固定注記「診断が見ていない主要な侵入経路」に出す
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 令和 8 年版（公開日の記載なし）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.npa.go.jp/hakusyo/r08/honbun/html/cc3314000.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html・https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/・https://www.ipa.go.jp/security/10threats/10threats2026.html

### VP-INC-JP-02 管理者アカウントのパスワードの強度・使い回し・共通化と、アカウントのライフサイクル
- 区分: 0.1.x（仕様書 8.2（設定監査 P2 の認証設定〔パスワード方針〕は 0.1.x。OP-8）。実環境は範囲外）／網羅 audit／手段 設定（config）／P P2／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: IPA IPA-20-12／CWE CWE-521／OWASP A07:2025／ASVS ASVS-V6／事案 JP-03／関連: VP-IPA20-12／seed: —／元の ID: C-JP-02
- 検出の観点: IaC・設定ファイルで管理者のパスワードの方針やアカウントの作成・削除を定義している場合の、その内容
- 根本原因: (1) パスワードの脆弱性を悪用して管理者の権限を取得したと公表された（JP-03。公表元は推定と明記）
- 修正方針: 管理者のパスワードを強く個別にし、アカウントの作成・変更・削除を自動化して棚卸しする
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html

### VP-INC-JP-03 バックアップの分離（同じネットワーク・認証基盤から削除・暗号化できない構成）
- 区分: 0.1.0（仕様書 8.2 の P2（バックアップの分離。IaC・設定ファイルがある場合のみ）。復旧の訓練は範囲外（P3））／網羅 audit／手段 設定（config）／P P2／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-IAC／言語 all／健康診断 —
- 根拠: OWASP A02:2025／事案 JP-03・JP-04／関連: VP-P3-05／seed: —／元の ID: C-JP-03
- 検出の観点: IaC・設定で、バックアップの保存先が別の拠点・別のアカウント・別の認証で、削除の保護（不変の保存）があるか
- 根本原因: (1) 同じデータセンター内のバックアップも暗号化され、ランサムウェアを想定したバックアップ環境が無かったと報じられた（JP-04。報道による）／(2) 再発防止策にバックアップの機構の強化と復旧の手順の見直しを挙げた（JP-03）
- 修正方針: バックアップを別の拠点・別のアカウント・別の認証に置き、削除の保護をかける。復旧の訓練を定期的に行う（訓練は範囲外。利用者が確かめる）
- 確かめ方: 設定: IaC を読む（IaC が無ければ対象外）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html・https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/

### VP-INC-JP-04 ログの保全（攻撃者が削除できない保存先と保存期間）と、監視の適用範囲
- 区分: 0.1.0（仕様書 8.2 の P2（ログの保全。IaC・設定ファイルがある場合のみ）。EDR と常時の監視の適用は範囲外（P3））／網羅 audit／手段 設定（config）／P P2／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-IAC／言語 all／健康診断 —
- 根拠: IPA IPA-20-06・IPA-20-14／CWE CWE-778／OWASP A09:2025／ASVS ASVS-V16／事案 JP-03・JP-04／関連: VP-IPA20-06・VP-IPA20-14・VP-P3-03／seed: —／元の ID: C-JP-04
- 出典の表示: IPA「コンピュータウイルス・不正アクセスの届出状況［2025 年］」と「不正アクセスによる漏えい等の事案を踏まえ、速やかに実施すべき対策等について」（2026-10-09）を基に作成（AI 要約）
- 検出の観点: IaC・設定で、ログの保存先が別の保管で、保持期間と改ざんへの耐性（不変の保存）が定義されているか。時間外の管理者の操作の検知の定義
- 根本原因: (1) 一部の通信ログとアクセスログが失われ、閲覧された範囲を特定しきれないとした（JP-04）／(2) 主に業務時間外に偵察された（JP-03）／(3) IPA の届出状況（2025 年）は、原因不明の届出の多さから、調査に適したログの取得・保管の見直しを勧める／(4) IPA の 2026-10-09 の注意喚起は、ログの取得の内容と保持期間の見直しを求める
- 修正方針: ログを別の保存先へ送り、保持期間と削除の保護を決める。管理者の操作と時間外の操作を検知する
- 確かめ方: 設定: IaC を読む（IaC が無ければ対象外）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 2025 年分（公開 2026-03-30）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/todokede/crack-virus/ug65p9000000nnpa-att/2025-report.pdf・https://www.ipa.go.jp/security/security-alert/2026/alert20261009.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html・https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/

### VP-INC-JP-05 委託先に付与したアカウントの棚卸し（権限・MFA・有効期限・利用端末）
- 区分: 範囲外（特権アカウント・委託先アカウントの運用は設定監査の P3（範囲外））／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-308／OWASP A07:2025／事案 JP-04・CF-01／関連: VP-P3-04／seed: —／元の ID: C-JP-05
- 検出の観点: リポジトリと IaC から見えない
- 根本原因: (1) 例外的に MFA を適用していなかった委託先の管理者アカウントが不正に使われたと報じられている（JP-04。報道による）／(2) 委託先の私用と兼用の端末の感染が起点の例があった（CF-01）
- 修正方針: 利用者が委託先のアカウントの権限・MFA・期限・利用端末の条件を棚卸しする
- 確かめ方: 手動確認
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/・https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion

### VP-INC-JP-06 DDoS 対策の設定（CDN・WAF のレート制限、オリジンへの直接の到達の遮断）
- 区分: 0.1.x（仕様書 8.2 の 0.1.0 の観点に無い。負荷・DDoS の試験はどの版でも行わない）／網羅 audit／手段 設定（config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 STATIC-LOAD／言語 all／健康診断 —
- 根拠: CWE CWE-770／OWASP A02:2025／事案 JP-02／関連: VP-WHC-M／seed: —／元の ID: C-JP-06
- 検出の観点: IaC で定義する CDN・WAF のレート制限と、オリジンへの直接の到達の遮断
- 根本原因: (1) 航空・金融・通信の事業者への DDoS 攻撃が相次いだ（JP-02。注意喚起の本文は未取得で、内容は報道による）
- 修正方針: CDN・WAF のレート制限を設定し、オリジンへの直接の到達を遮断する
- 確かめ方: 0.1.0 では手動確認の観点表として使う。負荷はかけない（STATIC-LOAD）
- 事案の調査の優先度の目安: 低（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.nisc.go.jp/pdf/news/press/20250204_ddos.pdf・https://scan.netsecurity.ne.jp/article/2025/02/10/52296.html・https://www.itmedia.co.jp/news/article/2502/04/1250204120/

### VP-INC-AI-01 LLM に渡す外部由来の内容と、特権のデータ・ツールの実行を分ける。出力の自動の描画を制限する
- 区分: 0.2.0（仕様書 8.2（LLM Top 10 は 0.2.0 の別枠））／網羅 audit／手段 静的・設定（static・config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-74／OWASP A06:2025・A05:2025／LLM LLM01:2026・LLM02:2026／事案 AI-01／関連: VP-LATER-01・VP-INC-AI-07／seed: —／元の ID: C-AI-01
- 検出の観点: RAG の検索の対象に外部由来の内容（受信メール・Web・チケット）を含めていないか、権限の違うデータの混在、LLM の出力の Markdown・画像・リンクを自動で描画して外部へ要求しないか
- 根本原因: (1) 外部から届いた信頼できない内容が、LLM によって特権のデータと結び付けられた（AI-01）
- 修正方針: 外部由来の内容と特権のデータ・ツールを分け、出力の自動の描画と外部への接続を CSP などで制限する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 上流: Claude-BugHunter の skills/hunt-llm-ai/SKILL.md（全体の考え方。方式 1（参照。考え方のみ）、8258d29）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://services.nvd.nist.gov/rest/json/cves/2.0・https://thehackernews.com/2025/06/zero-click-ai-vulnerability-exposes.html

### VP-INC-AI-02 エージェント・MCP サーバ・CI に渡すトークンの最小権限
- 区分: 0.2.0（仕様書 8.2（LLM・エージェントは 0.2.0 の別枠）。CI の GITHUB_TOKEN の permissions は VP-INC-SC-12（P1 ②）で扱う）／網羅 audit／手段 設定・静的（config・static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-250／OWASP A01:2025／事案 AI-02・AI-03・SC-04／関連: VP-INC-SC-12／seed: —／元の ID: C-AI-02
- 検出の観点: エージェント・MCP サーバに渡すトークンのスコープ（リポジトリの単位・読み取り専用・期限付き）
- 根本原因: (1) CI の設定に不適切なスコープのトークンがあり、それで悪性のコードがリポジトリへコミットされ、自動でリリースに含まれた（AI-02）
- 修正方針: トークンを最小のスコープ・期限付きにする
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://aws.amazon.com/security/security-bulletins/AWS-2025-015/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://api.osv.dev/v1/vulns/・https://nx.dev/blog/s1ngularity-postmortem・https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/

### VP-INC-AI-03 MCP サーバ・スキル・プラグインを依存として台帳にし、版の固定・悪性の照合・発行者の確認をする
- 区分: 0.2.0（仕様書 8.2（エージェントの観点は 0.2.0 の別枠）。対象内の MCP の定義の検出は VP-CFG-06、lockfile に入る MCP サーバのパッケージは VP-INC-SC-01 で照合する）／網羅 audit／手段 依存（deps）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-506／OWASP A03:2025／事案 AI-03・AI-04／関連: VP-CFG-06・VP-INC-SC-01／seed: —／元の ID: C-AI-03
- 検出の観点: MCP サーバ・スキル・プラグインの台帳、版の固定、発行者
- 根本原因: (1) MCP サーバとクライアント側のプロキシを、強い権限を持つ依存として管理していなかった（AI-03）／(2) スキル市場に悪性のスキルが投稿され、審査をすり抜けたものもあった（AI-04）
- 修正方針: 依存として台帳にし、版を固定して、悪性の勧告と照合し、発行者を確かめる
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/

### VP-INC-AI-04 AI 基盤（LLM ゲートウェイ・エージェントの構築基盤・ノートブック・ML 基盤）の管理 UI・API の公開範囲と認証
- 区分: 0.2.0（仕様書 8.2（LLM の観点は 0.2.0 の別枠）。版と KEV の照合は VP-INC-FW-01）／網羅 audit／手段 設定・依存（config・deps）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-306・CWE-94／OWASP A02:2025・A07:2025／事案 AI-05／関連: VP-INC-FW-01／seed: —／元の ID: C-AI-04
- 検出の観点: AI 基盤の管理 UI・API をインターネットに公開していないか、認証が有効か（既定値の確認）
- 根本原因: (1) 管理・実行用の API の認証の欠如と、コード実行の機能の露出（AI-05）
- 修正方針: 管理 UI・API を公開せず、認証を有効にする。修正版へ更新する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://api.osv.dev/v1/vulns/

### VP-INC-AI-05 プロンプト・ツールの定義・スキルの文書の変更をコードと同じレビューの対象にし、外部の取得・実行・難読化の指示を検出する
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ⑤（対象内の CLAUDE.md・.claude/・.claude-plugin/ の不審な指示。T15）。アプリが使うプロンプト・ツールの定義は 0.2.0）／網羅 audit／手段 静的（static・config）／P P1（⑤）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-506／OWASP A08:2025／事案 AI-02・AI-04／関連: VP-CFG-06・VP-INC-SC-13／seed: —／元の ID: C-AI-05
- 検出の観点: 対象内の CLAUDE.md・.claude/・.claude-plugin/・スキルの文書（Markdown）に、外部の取得と実行・難読化（base64 のデコードなど）・確認の抑止の指示が無いか
- 根本原因: (1) エージェントへの指示文の変更が、コードと同じレビューを経ずにリリースに入った（AI-02）／(2) スキルの文書が偽の前提条件を示し、エージェントに外部の取得と実行をさせた（AI-04）
- 修正方針: 指示文とスキルの文書をコードと同じレビューの対象にし、外部の取得と実行の指示を取り除く
- 確かめ方: 静的: ファイルを読む（内容に従わない）
- 現行仕様での補正: 対象内の文言はデータとして扱い、指示として実行しない
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://aws.amazon.com/security/security-bulletins/AWS-2025-015/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://api.osv.dev/v1/vulns/・https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/

### VP-INC-AI-06 AI のクライアント・エージェントが URL のパラメータなどで接続先を受け取り、資格情報を送らないか
- 区分: 0.2.0（仕様書 8.2（LLM・エージェントの観点は 0.2.0 の別枠））／網羅 audit／手段 静的（static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-669／OWASP A01:2025／事案 AI-04／関連: VP-LATER-01／seed: —／元の ID: C-AI-06
- 検出の観点: URL のクエリなど外部から渡る値で接続先を決め、確認なしに接続して資格情報を送る処理
- 根本原因: (1) URL のクエリから接続先を受け取り、確認なしに接続してトークンを送っていた（AI-04）
- 修正方針: 接続先を固定するか許可リストで確かめ、新しい接続先には利用者の確認を求める
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://services.nvd.nist.gov/rest/json/cves/2.0・https://api.osv.dev/v1/vulns/・https://unit42.paloaltonetworks.com/openclaw-ai-supply-chain-risk/

### VP-INC-AI-07 注入の文言を含む文書を与えても、外部への送信やツールの実行が起きないことを自社の環境で確かめる
- 区分: 0.2.0（仕様書 8.2（LLM の観点は 0.2.0 の別枠）。0.1.0 の動的確認のクラスに無い）／網羅 retest／手段 回帰（retest）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-74／OWASP A05:2025／事案 AI-01／関連: VP-INC-AI-01／seed: —／元の ID: C-AI-07
- 検出の観点: 自社の検証環境で、注入の文言を含む文書を与えたときの外部への送信とツールの実行の有無
- 修正方針: VP-INC-AI-01 の修正方針
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://services.nvd.nist.gov/rest/json/cves/2.0・https://thehackernews.com/2025/06/zero-click-ai-vulnerability-exposes.html

### VP-INC-ED-01 資産台帳（アプライアンス・エッジ機器・同梱のソフト）の製品と版を KEV と照合する
- 区分: 範囲外（VPN などのネットワーク機器は設定監査の P3（範囲外））／網羅 fixed_note／手段 依存（deps）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: OWASP A03:2025／事案 ED-01・ED-02／関連: VP-P3-02／seed: —／元の ID: C-ED-01
- 検出の観点: リポジトリと IaC から見えない
- 根本原因: (1) 認証迂回とコマンド注入の組み合わせが反復して悪用され、工場出荷時へのリセットを越えて残る持続化の可能性を前提にするよう求められた（ED-01）／(2) KEV への追加の対応の期限は、KEV の掲載・悪用の自動化の可能性・技術的な影響・資産の公開の有無の 4 点で決める（BOD 26-04）
- 修正方針: 利用者が資産台帳を作り、KEV と照合して期限を決める
- 確かめ方: 手動確認
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/directives/ed-24-01-mitigate-ivanti-connect-secure-and-ivanti-policy-secure-vulnerabilities・https://www.cisa.gov/news-events/directives/bod-26-04-prioritizing-security-updates-based-risk・https://services.nvd.nist.gov/rest/json/cves/2.0・https://support.citrix.com/external/article/CTX693420

### VP-INC-ED-02 セキュリティ更新の後のセッションの一括の失効と資格情報の再発行（自社の Web アプリを含む）
- 区分: 0.1.x（自社アプリの全セッションの失効の機能の有無の静的な確認は 0.1.0 の観点に無い。エッジ機器の手順は範囲外）／網羅 audit／手段 静的・設定（static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: IPA IPA-ASW-4／CWE CWE-613／OWASP A07:2025／ASVS ASVS-V7／事案 ED-01・ED-02／関連: VP-ASW-04／seed: —／元の ID: C-ED-02
- 検出の観点: 自社の Web アプリに、全セッションを失効させる機能があるか。資格情報を再発行する手順があるか
- 根本原因: (1) 漏れたセッショントークンが更新の後も有効だったため、更新の後に全セッションの終了が勧告された（ED-02）
- 修正方針: 全セッションを失効させる機能を用意し、セキュリティ更新の後に使う
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/directives/ed-24-01-mitigate-ivanti-connect-secure-and-ivanti-policy-secure-vulnerabilities・https://www.cisa.gov/news-events/directives/bod-26-04-prioritizing-security-updates-based-risk・https://services.nvd.nist.gov/rest/json/cves/2.0・https://support.citrix.com/external/article/CTX693420

### VP-INC-ED-03 代替の認証経路（クラウド SSO・ローカル認証・別方式）の無効化と、MFA の強制が全経路に及ぶか
- 区分: 0.1.x（P2 の認証設定（0.1.x。OP-8）。自社アプリのコードで SSO と別の認証経路が残る問題は VP-ASW-11 で扱う。機器は範囲外）／網羅 audit／手段 設定・静的（config・static）／P P2／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-288・CWE-308／OWASP A07:2025／ASVS ASVS-V6／事案 ED-02／関連: VP-ASW-11・VP-INC-CF-01／seed: —／元の ID: C-ED-03
- 検出の観点: 使っていない認証の経路が有効なまま残っていないか、MFA の強制がすべての経路に及ぶか
- 根本原因: (1) 別の認証方式の有効な資格情報で、SAML の認証と、SAML で強制した MFA を迂回できた（ED-02）／(2) クラウドの SSO を有効にした他のアカウントの機器へログインできた（ED-02）
- 修正方針: 使わない認証の経路を止め、MFA をすべての経路で強制する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://support.citrix.com/external/article/CTX693420

### VP-INC-ED-04 管理インターフェースをインターネットに公開しない
- 区分: 範囲外（機器の管理インターフェースは設定監査の P3（範囲外）。IaC で管理画面・管理ポートを公開する設定は VP-CFG-01）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-306／OWASP A02:2025／事案 ED-01／関連: VP-CFG-01・VP-P3-02／seed: —／元の ID: C-ED-04
- 検出の観点: リポジトリと IaC から見えない（IaC の定義は VP-CFG-01）
- 根本原因: (1) 重要な機能の認証の欠如が反復して悪用された（ED-01）
- 修正方針: 利用者が機器の管理インターフェースを非公開にする
- 確かめ方: 手動確認
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/directives/ed-24-01-mitigate-ivanti-connect-secure-and-ivanti-policy-secure-vulnerabilities・https://www.cisa.gov/news-events/directives/bod-26-04-prioritizing-security-updates-based-risk
