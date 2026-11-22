# 観点表の詳細: 事案由来のチェック項目（フレームワーク・設定と認証情報）
出典: Claude-BugHunter（https://github.com/elementalsouls/Claude-BugHunter 、8258d29。Sachin Sharma。MIT / CC BY 4.0）の hunt-* の「Common Root Causes」節の一部（各項目の upstream 欄に記載）。
改変: 日本語化・防御用途への再構成（攻撃の手順・入力値の例・回避の方法は持ち込まない）。SPDX: MIT AND CC-BY-4.0。ライセンス本文はプラグイン直下の references/licenses/。

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [viewpoints.md](viewpoints.md)・[viewpoints-incidents.md](viewpoints-incidents.md)・[viewpoints-seeds.md](viewpoints-seeds.md)

正本は `viewpoints.json`（項目は 1 行 1 件）。

### VP-INC-FW-01 依存の版を勧告と照合し、KEV の掲載を最優先にする
- 区分: 0.1.0（依存の照合（audit-deps）の中心）／網羅 audit／手段 依存（deps）／P —／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-DEPS／言語 all／健康診断 —
- 根拠: IPA IPA-ASW-10-(ii)・IPA-20-04・IPA-20-09／OWASP A03:2025／事案 FW-02・FW-04／関連: VP-INC-SC-01・VP-ASW-10／seed: —／元の ID: C-FW-01
- 検出の観点: 依存の版を GHSA・OSV・NVD と照合し、KEV の掲載を並び順の先頭にする。フレームワークに同梱される部品・ピア依存の部品まで推移的に追う。重複で却下された ID で照合を打ち切らない。0.1.0 の照合は lockfile の 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml）に限り、C# の NuGet などの依存は「未確認」（OUT_OF_RELEASE_SCOPE の細目: lockfile 形式。LD-37）
- 根本原因: (1) フレームワークやバンドラが、脆弱な部品を同梱・依存していた（FW-02）／(2) 同じ部品で再発が続いた（FW-02）／(3) Web の要求を処理する言語処理系の全形態が対象になる脆弱性があった（FW-04）
- 修正方針: 修正版へ更新する。並び順は KEV → EPSS → 重大度（7.2）で、優先度は軸にしない
- 確かめ方: 依存: lockfile の版と照会の結果で確かめる。回帰: 修正版であることを lockfile で確かめる
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 2026-11-22 時点（版の表記なし。GET /v1/vulns/{id}・POST /v1/query・POST /v1/querybatch）／確認日 2026-11-22／層 月次（35 日）／次回確認の目安 2026-12-27／出典 https://google.github.io/osv.dev/api/・https://docs.github.com/en/rest/security-advisories/global-advisories・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components・https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://devco.re/blog/2024/06/06/security-alert-cve-2024-4577-php-cgi-argument-injection-vulnerability-en/・https://blog.talosintelligence.com/new-persistent-attacks-japan/・https://www.cisa.gov/news-events/alerts/2026/10/21/critical-vulnerabilities-php-require-immediate-patching

### VP-INC-FW-02 認可を middleware や再構成した URL の文字列だけで判定しない
- 区分: 0.1.0（仕様書 8.2（アクセス制御 CWE-863））／網羅 audit／手段 静的（static）／P —／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 —／言語 all／健康診断 —
- 根拠: IPA IPA-ASW-11-(ii)／CWE CWE-863・CWE-285・CWE-1289／OWASP A01:2025／ASVS ASVS-V8／事案 FW-01／関連: VP-ASW-11・VP-ST-02・VP-INC-FW-03／seed: SEED-JS-AUTHZ-02／元の ID: C-FW-02
- 検出の観点: 認可の判定が middleware（入口）だけで行われていないか。データアクセスの層でも確かめているか。request.url などの再構成した値をセキュリティの判定に使っていないか。外部から操作できるヘッダを信頼していないか
- 根本原因: (1) 認可を入口や再構成した URL の文字列だけで判定し、外部から操作できるヘッダを信頼していた（FW-01）
- 修正方針: データアクセスの層で認可を確かめ直す。ルーティングされた実際のパスで判定する。修正版へ更新する
- 確かめ方: 静的: 認可の判定の位置と、判定に使う値の出どころを追う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-FW-03 リバースプロキシで内部用のヘッダの流入を除き、不正な Host を拒否する
- 区分: 0.1.x（仕様書 8.2 の 0.1.0 の観点（P1 ④ はヘッダの応答の設定）に、要求のヘッダの除去が無い）／網羅 audit／手段 設定（config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-444／OWASP A02:2025／事案 FW-01／関連: VP-INC-FW-02／seed: —／元の ID: C-FW-03
- 検出の観点: リバースプロキシ・WAF の設定で、フレームワークの内部用のヘッダを外部の要求から除いているか、不正な Host ヘッダを拒否しているか
- 根本原因: (1) 外部から操作できるヘッダを、アプリが内部の値として信頼した（FW-01）
- 修正方針: 前段で内部用のヘッダを除去し、許可した Host 以外を拒否する
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 上流: Claude-BugHunter の skills/hunt-host-header/SKILL.md（全体の考え方。方式 1（参照。考え方のみ）、8258d29）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-FW-04 信頼できない入力のデシリアライズを検出する
- 区分: 0.1.x（仕様書 8.2 の 0.1.0 の静的の観点に CWE-502 が無い）／網羅 audit／手段 静的（static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 STATIC-DESER／言語 all／健康診断 —
- 根拠: CWE CWE-502／OWASP A08:2025／事案 FW-02・FW-03／関連: VP-INC-FW-05／seed: —／元の ID: C-FW-04
- 検出の観点: 信頼できない入力のデシリアライズ（セッションの永続化、RSC の Server Function、言語のシリアライズ形式、YAML・XML の安全でない読み込み）
- 根本原因: (1) クライアントから送られるシリアライズ形式の入力を信頼した（FW-02）／(2) デシリアライズに使えるライブラリの同梱が、コード実行の条件の一つだった（FW-03）／(3) YAML・XML の読み込みで、任意のオブジェクトを作れる既定の読み込み方を使う
- 修正方針: 信頼できない入力をデシリアライズしない。必要なら型を限った安全な読み込みを使う
- 確かめ方: 0.1.0 では手動確認の観点表として使う。動的に確かめない（STATIC-DESER）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 上流: Claude-BugHunter の skills/hunt-rce/SKILL.md（Common Root Causes。方式 2（再構成）、8258d29）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components・https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-FW-05 アプリケーションサーバの危険な設定（既定サーブレットの書き込み・部分 PUT・ファイルでのセッションの永続化）
- 区分: 0.1.x（仕様書 8.2 の 0.1.0 の観点に無い）／網羅 audit／手段 設定（config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-44・CWE-502／OWASP A02:2025／事案 FW-03／関連: VP-INC-FW-04／seed: —／元の ID: C-FW-05
- 検出の観点: web.xml の既定サーブレットの readonly、部分 PUT、ファイルベースのセッションの永続化の設定
- 根本原因: (1) 影響の有無が設定で決まる脆弱性だった（FW-03。既定サーブレットの書き込みは既定で無効、部分 PUT は既定で有効）
- 修正方針: 既定サーブレットの書き込みを無効のままにし、使わない機能を止める。修正版へ更新する
- 確かめ方: 0.1.0 では手動確認の観点表として使う（書き込みの無効は PUT を送らず設定値で確かめる）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-FW-06 実行環境の版と形態（言語処理系の版とサポート切れ・Windows 上の PHP-CGI・製品に同梱された処理系）
- 区分: 0.1.x（0.1.0 の lockfile 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml）の外（OS パッケージ・コンテナ・製品の同梱の版の照合が要る））／網羅 audit／手段 依存・設定（deps・config）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: IPA IPA-20-09／CWE CWE-78・CWE-416・CWE-755・CWE-824・CWE-1325／OWASP A03:2025・A02:2025／事案 FW-04／関連: VP-IPA20-09／seed: —／元の ID: C-FW-06
- 検出の観点: PHP などの処理系の版（OS パッケージ・コンテナ・製品の同梱を含む）とサポート切れ、Windows 上の PHP-CGI での運用、CGI として処理系の実行ファイルを公開していないか
- 根本原因: (1) OS の文字変換を考慮しない引数の処理で、特定のコードページの環境だけが影響を受けた（FW-04）／(2) メモリ不足の時の処理の中断の後に、未初期化や解放済みの状態が参照された（FW-04）
- 修正方針: 処理系をサポート中の修正版へ更新する。CGI での公開をやめる
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://devco.re/blog/2024/06/06/security-alert-cve-2024-4577-php-cgi-argument-injection-vulnerability-en/・https://blog.talosintelligence.com/new-persistent-attacks-japan/・https://www.cisa.gov/news-events/alerts/2026/10/21/critical-vulnerabilities-php-require-immediate-patching

### VP-INC-FW-07 修正後の非破壊の確認
- 区分: 0.1.0（retest（版の確認・静的再検査・検証環境への GET））／網羅 retest／手段 回帰（retest）／P —／確度の上限 audit 判定不能・retest 再現済み／動的確認 DYN-A-AUTHZ／言語 all／健康診断 —
- 根拠: OWASP A01:2025／事案 FW-01・FW-02・FW-03・FW-04／関連: VP-WHC-L／seed: —／元の ID: C-FW-07
- 検出の観点: SBOM・lockfile で修正版を確かめ、権限の無い利用者で保護された資源に到達しないことを GET で確かめる（自社の検証環境）
- 修正方針: —
- 確かめ方: retest の版確認（確認済み / 申告のみ / 確認不能）と、DYN-A-AUTHZ（legal の 6 条件の下）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://api.osv.dev/v1/vulns/・https://services.nvd.nist.gov/rest/json/cves/2.0・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components・https://devco.re/blog/2024/06/06/security-alert-cve-2024-4577-php-cgi-argument-injection-vulnerability-en/・https://blog.talosintelligence.com/new-persistent-attacks-japan/・https://www.cisa.gov/news-events/alerts/2026/10/21/critical-vulnerabilities-php-require-immediate-patching

### VP-INC-CF-01 人が使う全アカウントの MFA（試験用・レガシー・委託先・例外を含む）
- 区分: 0.1.x（仕様書 8.2（設定監査 P2 の認証設定〔MFA〕は 0.1.x。OP-8）。実環境の設定は範囲外）／網羅 audit／手段 設定（config）／P P2／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-308／OWASP A07:2025／ASVS ASVS-V6／事案 CF-01・CF-02・JP-04／関連: VP-INC-JP-05・VP-INC-ED-03／seed: —／元の ID: C-CF-01
- 出典の表示: IPA「不正アクセスによる漏えい等の事案を踏まえ、速やかに実施すべき対策等について」（2026-10-09）を基に作成（AI 要約）
- 検出の観点: IaC・設定ファイルで MFA の強制を定義している場合の、その範囲と例外
- 根本原因: (1) MFA の無いアカウントが、古くから盗まれていた資格情報で使われた（CF-01）／(2) MFA の無いレガシーの試験用の環境のアカウントが侵害された（CF-02）／(3) 例外的に MFA を適用していなかった委託先の管理者アカウントが不正に使われたと報じられている（JP-04。報道による）／(4) IPA の 2026-10-09 の注意喚起は、外部公開のアプリやアカウントの侵害が起点になる傾向を挙げ、認証（多要素認証・パスワード）の強化を求める
- 修正方針: 人が使う全アカウントで MFA を必須にし、例外を棚卸しして期限を付ける
- 確かめ方: 0.1.0 では手動確認の観点表として使う
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 公開 2026-10-09／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/security-alert/2026/alert20261009.html・https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion・https://www.microsoft.com/en-us/security/blog/2024/01/25/midnight-blizzard-guidance-for-responders-on-nation-state-attack/・https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/

### VP-INC-CF-02 SaaS・DB の接続元の制限と、長期の資格情報の入れ替え
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ①（長期トークン）・③（IaC の公開設定）。SaaS の実際の設定は範囲外）／網羅 audit／手段 設定・静的（config・static）／P P1（①・③）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-IAC／言語 all／健康診断 —
- 根拠: CWE CWE-522／OWASP A07:2025・A02:2025／事案 CF-01・CF-04／関連: VP-INC-CF-09・VP-CFG-01／seed: SEED-SEC-06／元の ID: C-CF-02
- 検出の観点: IaC のネットワークのポリシー・許可リストで、DB・データ基盤への接続元を限っているか。長期の資格情報（接続文字列・鍵）がコード・設定にあるか
- 根本原因: (1) 接続元を限る許可リストが無く、資格情報が何年も入れ替えられていなかった（CF-01）／(2) SaaS 間の連携の長期のトークンが盗まれた（CF-04）
- 修正方針: 接続元を限り、長期の資格情報をやめて一時的な資格情報か定期の入れ替えにする
- 確かめ方: 設定・静的: IaC と設定を読む（SaaS 側の設定は判定不能）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion・https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift・https://www.theregister.com/2025/09/08/drift_breach_entry_salesloft_github/

### VP-INC-CF-03 OAuth・連携アプリの棚卸し（スコープ・同意・未使用・有効期限）
- 区分: 範囲外（実環境の棚卸し（設定監査の P3 の特権アカウントの運用に近い）。IaC で連携アプリの権限を定義している場合の静的な確認は 0.1.x）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-250／OWASP A01:2025・A07:2025／ASVS ASVS-V10／事案 CF-02・CF-04／関連: VP-P3-04・VP-LATER-04／seed: —／元の ID: C-CF-03
- 検出の観点: リポジトリと IaC からは、連携アプリの権限の定義だけが分かる
- 根本原因: (1) 試験用のアプリに、本番に及ぶ高い権限が残っていた（CF-02）／(2) SaaS 間の連携のトークンが盗まれ、全権に近いスコープで使われた（CF-04）
- 修正方針: 連携アプリのスコープを最小にし、使っていないアプリと同意を整理し、トークンに期限を付ける
- 確かめ方: 利用者が実環境で棚卸しする（手動確認）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.microsoft.com/en-us/security/blog/2024/01/25/midnight-blizzard-guidance-for-responders-on-nation-state-attack/・https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift・https://www.theregister.com/2025/09/08/drift_breach_entry_salesloft_github/

### VP-INC-CF-04 管理・診断用のエンドポイント（ヒープダンプ・環境変数・メトリクス・デバッグ）の公開と認証
- 区分: 0.1.x（仕様書 8.2 の 0.1.0 の観点に無い（優先度は高い））／網羅 audit／手段 設定・静的・回帰（config・static）／P —／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all／健康診断 —
- 根拠: CWE CWE-200／OWASP A02:2025／事案 CF-03／関連: VP-INC-CF-09／seed: —／元の ID: C-CF-04
- 検出の観点: フレームワークの診断機能の公開の設定（例: Spring Boot Actuator の公開エンドポイントの設定）と、本番の構成での無効化
- 根本原因: (1) 診断用のメモリダンプが外部から取得でき、その中にクラウドのストレージへのアクセス情報があった（CF-03）
- 修正方針: 本番では診断機能を無効にするか、認証と接続元の制限をかける。アプリに長期の鍵を持たせない（VP-INC-CF-09）
- 確かめ方: 0.1.0 では手動確認の観点表として使う（未認証で到達しないことを検証環境の GET で確かめる方法がある）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 上流: Claude-BugHunter の skills/hunt-springboot/SKILL.md（全体の考え方。方式 1（参照。考え方のみ）、8258d29）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.heise.de/-10220700

### VP-INC-CF-05 BaaS の全テーブルの行レベルセキュリティと書き込み権限、クライアントに埋め込む鍵の種類
- 区分: 0.1.0（仕様書 8.2（アクセス制御 CWE-862 と秘密の直書きの静的な部分）。実際の DB の設定は判定不能）／網羅 audit／手段 設定・静的・回帰（config・static・retest）／P P1（①）／確度の上限 audit 追跡済み・retest 再現済み／動的確認 DYN-A-AUTHZ／言語 all／健康診断 —
- 根拠: CWE CWE-862／OWASP A01:2025・A02:2025／ASVS ASVS-V8／事案 CF-05／関連: VP-ST-02・VP-INC-CF-06／seed: SEED-CFG-SQL-RLS・SEED-JS-BAAS-KEY／元の ID: C-CF-05
- 検出の観点: マイグレーション・スキーマの定義で、全テーブルの行レベルセキュリティ（RLS）が有効でポリシーがあるか。フロントエンドのバンドルに埋め込む鍵が、公開用の鍵かサービス用の鍵か
- 根本原因: (1) RLS が無効で、クライアントに埋め込まれた鍵で未認証の読み書きができた（CF-05）／(2) 公開用の鍵は RLS が正しく設定されていれば露出してよいが、RLS が無ければ全権になる（CF-05）
- 修正方針: 全テーブルで RLS を有効にしてポリシーを定める。サービス用の鍵をクライアントに置かない
- 確かめ方: 静的: 定義とバンドルを読む。回帰: 公開用の鍵で他人の行を読めないことを、読み取りの操作で確かめる（検証環境。DYN-A-AUTHZ の条件の下）
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys

### VP-INC-CF-06 秘密情報の混入（直書きを含む。ソース・設定・フロントエンドのバンドル・ログ・ダンプ）
- 区分: 0.1.0（仕様書 8.2（秘密の直書き）と設定監査 P1 の ①）／網羅 audit／手段 静的・設定（static・config）／P P1（①）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-SECRETS／言語 all／健康診断 —
- 根拠: IPA IPA-20-12／CWE CWE-312・CWE-532／OWASP A02:2025／事案 CF-03・CF-04・CF-05・SC-03／関連: VP-INC-CF-09・VP-INC-SC-12・VP-IPA20-12／seed: SEED-SEC-01・SEED-SEC-02・SEED-SEC-03・SEED-SEC-04・SEED-SEC-05・SEED-SEC-06・SEED-SEC-07・SEED-SEC-08／元の ID: C-CF-06
- 出典の表示: IPA「コンピュータウイルス・不正アクセスの届出事例［2023 年下半期］」の設定不備の事例を基に作成（AI 要約）
- 検出の観点: ソース・設定・フロントエンドのバンドル・ログ・ダンプに含まれる秘密（クラウドの鍵・トークン・接続文字列・秘密鍵・パスワード）。検出だけで、有効性は確かめない（値を外部へ送らない）。値は報告書でマスクする。チケットや CRM のデータは対象外
- 根本原因: (1) 診断用のダンプに資格情報があった（CF-03）／(2) CRM のデータに秘密が平文で記録されていた（CF-04）／(3) クライアントに鍵を埋め込んでいた（CF-05）／(4) 秘密がワークフローのログに出力された（SC-03）／(5) ウェブサーバに、接続情報を書いたファイルやクラウドのアクセスキーが置かれていた事例がある（IPA の届出事例）
- 修正方針: 秘密をコード・設定から除き、秘密の管理の仕組みへ移す。漏れた秘密は失効させて入れ替える
- 確かめ方: 静的: 秘密の候補を検出し、所在だけを記録する（値は載せない）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 2023 年下半期（公開 2024-03-27。事例集としてはこれが最新）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/todokede/crack-virus/ug65p9000000nnpa-att/2023-h2-jirei.pdf・https://www.heise.de/-10220700・https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift・https://www.theregister.com/2025/09/08/drift_breach_entry_salesloft_github/・https://www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys・https://www.cisa.gov/news-events/alerts/2025/03/18/supply-chain-compromise-third-party-tj-actionschanged-files-cve-2025-30066-and-reviewdogaction・https://api.osv.dev/v1/vulns/・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json

### VP-INC-CF-07 パスワードの保存方式（平文・可逆な暗号化の禁止、適応型のハッシュ）
- 区分: 0.1.0（仕様書 8.2（セッションと認証の基本〔ASVS V6〕）。古い個人データの保持期間は範囲外）／網羅 audit／手段 静的（static）／P —／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 —／言語 all／健康診断 —
- 根拠: IPA IPA-ASW-2.5／CWE CWE-256／OWASP A04:2025／ASVS ASVS-V6／事案 JP-05／関連: VP-WHC-J／seed: SEED-CS-PW-01・SEED-JS-PW-01・SEED-PY-PW-01／元の ID: C-CF-07
- 出典の表示: IPA「安全なウェブサイトの作り方」改訂第 7 版 2.5 節を基に作成（AI 要約）
- 検出の観点: パスワードを平文・可逆な暗号化・ソルトの無い高速なハッシュで保存する処理
- 根本原因: (1) 登録されたパスワードを暗号化せずに保存していたと公表された（JP-05）
- 修正方針: 適応型のハッシュ（ソルト付きで、計算量を調整できるもの）で保存する。作り方の 2.5 節も、サーバ内では平文でなくソルト付きのハッシュで保管するよう挙げる
- 確かめ方: 静的: 保存と照合の処理を読む
- 事案の調査の優先度の目安: 高（重大度ではない）
- 鮮度: 版 改訂第 7 版 第 4 刷（2021-03-31。本文は 2015 年の内容）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://sbc-holdings.com/ja/news/605・https://www.techno-edge.net/article/2026/11/19/5773.html

### VP-INC-CF-08 ログイン・管理画面の試行の回数の制限と、異常の検知
- 区分: 0.1.0（仕様書 8.2（セッションと認証の基本）。異常の検知の運用と外部 SaaS の管理画面の MFA は範囲外・0.1.x）／網羅 audit／手段 静的・設定（static・config）／P —／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-LOCKOUT／言語 all／健康診断 J
- 根拠: IPA IPA-WHC-J／CWE CWE-307／OWASP A07:2025・A09:2025／ASVS ASVS-V6／事案 JP-05・CF-02／関連: VP-WHC-J／seed: —／元の ID: C-CF-08
- 検出の観点: ログイン・パスワードの再設定・管理画面の受け口に、試行の回数の制限・遅延・ロックの実装があるか
- 根本原因: (1) 深夜の時間帯に海外から継続的な試行を受けたと公表された（JP-05。侵入の手口と経路は調査中）／(2) パスワードスプレーで MFA の無いアカウントが侵害された（CF-02）
- 修正方針: 試行の制限と通知を実装し、大量の試行・時間帯・国外などの異常を検知する
- 確かめ方: 静的: 制限の実装を読む。回帰: 多数回の試行はしない（STATIC-LOCKOUT）
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://sbc-holdings.com/ja/news/605・https://www.techno-edge.net/article/2026/11/19/5773.html・https://www.microsoft.com/en-us/security/blog/2024/01/25/midnight-blizzard-guidance-for-responders-on-nation-state-attack/

### VP-INC-CF-09 アプリに長期のクラウドアクセスキーを持たせず、一時的な資格情報（ロール）を使う
- 区分: 0.1.0（仕様書 8.2 の設定監査 P1 の ①（長期トークン））／網羅 audit／手段 設定・静的（config・static）／P P1（①）／確度の上限 audit 追跡済み・retest 追跡済み／動的確認 STATIC-SECRETS／言語 all／健康診断 —
- 根拠: CWE CWE-522／OWASP A07:2025／事案 CF-03・CF-01／関連: VP-INC-CF-06・VP-INC-SC-05／seed: SEED-SEC-01／元の ID: C-CF-09
- 検出の観点: コード・設定・IaC にクラウドの長期のアクセスキーがあるか。ロールによる一時的な資格情報を使う構成か
- 根本原因: (1) アプリのメモリダンプに、クラウドのストレージへのアクセス情報があった（CF-03）／(2) 資格情報が何年も入れ替えられていなかった（CF-01）
- 修正方針: 長期のアクセスキーをやめ、ロールによる一時的な資格情報に切り替える
- 確かめ方: 設定・静的: 定義とコードを読む
- 事案の調査の優先度の目安: 中（重大度ではない）
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.heise.de/-10220700・https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion
