# 観点表の詳細: 範囲外（設定監査 P3。報告書の「リポジトリの内容から判定できない項目」に出す）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [viewpoints.md](viewpoints.md)・[viewpoints-incidents.md](viewpoints-incidents.md)・[viewpoints-seeds.md](viewpoints-seeds.md)

正本は `viewpoints.json`（項目は 1 行 1 件）。

### VP-P3-01 クラウドの実環境（実際の設定の状態）
- 区分: 範囲外（設定監査 P3）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: IPA IPA-20-19／OWASP A02:2025／事案 CF-01・CF-05／関連: VP-P3-06・VP-IPA20-19／seed: —
- 検出の観点: リポジトリと IaC から分かるのは定義だけで、実際の設定は見ない
- 修正方針: 利用者がクラウドの実環境の設定を確かめる
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion・https://www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys

### VP-P3-02 VPN などのネットワーク機器（エッジ機器）
- 区分: 範囲外（設定監査 P3。主要な経路として、報告書の「リポジトリの内容から判定できない項目」に常に出す）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: IPA IPA-20-15・IPA-20-16・IPA-20-18／OWASP A02:2025／事案 JP-STATS・ED-01・ED-02・JP-03／関連: VP-INC-JP-01・VP-INC-ED-01・VP-INC-ED-04／seed: —
- 出典の表示: 警察庁「警察白書 令和 8 年版」第 3 章 第 4 項「ランサムウェアの情勢」の統計を基に、本プラグインが要約・加工して作成（公共データ利用規約（第 1.0 版））
- 検出の観点: リポジトリと IaC から見えない主要な侵入経路。警察白書（令和 8 年版）では、ランサムウェアの感染経路の有効回答 92 件のうち VPN 機器が 61 件（66.3%）
- 修正方針: 利用者が機器の版・設定・公開の範囲を確かめ、KEV と照合する
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 令和 8 年版（公開日の記載なし）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.npa.go.jp/hakusyo/r08/honbun/html/cc3314000.html・https://www.ipa.go.jp/security/10threats/10threats2026.html・https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json・https://www.cisa.gov/news-events/directives/ed-24-01-mitigate-ivanti-connect-secure-and-ivanti-policy-secure-vulnerabilities・https://www.cisa.gov/news-events/directives/bod-26-04-prioritizing-security-updates-based-risk・https://services.nvd.nist.gov/rest/json/cves/2.0・https://support.citrix.com/external/article/CTX693420・https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html

### VP-P3-03 端末・サーバの防御（EDR）と監視の運用
- 区分: 範囲外（設定監査 P3）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: OWASP A09:2025／事案 JP-04／関連: VP-INC-JP-04／seed: —
- 検出の観点: リポジトリと IaC から見えない
- 修正方針: 利用者が EDR と監視の適用の範囲を確かめる
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/

### VP-P3-04 特権アカウント・委託先アカウントの運用
- 区分: 範囲外（設定監査 P3）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: IPA IPA-20-11／OWASP A07:2025／事案 JP-04・CF-01・CF-02／関連: VP-INC-JP-05・VP-INC-CF-03／seed: —
- 検出の観点: リポジトリと IaC から見えない
- 修正方針: 利用者が特権・委託先のアカウントを棚卸しする
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/・https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion・https://www.microsoft.com/en-us/security/blog/2024/01/25/midnight-blizzard-guidance-for-responders-on-nation-state-attack/

### VP-P3-05 復旧の訓練
- 区分: 範囲外（設定監査 P3）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: 事案 JP-03・JP-04／関連: VP-INC-JP-03／seed: —
- 検出の観点: リポジトリと IaC から見えない
- 修正方針: 利用者が復旧の手順と訓練の記録を確かめる
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html・https://prtimes.jp/main/html/rd/p/000000500.000021550.html・https://www.itmedia.co.jp/news/article/2512/12/1251212106/

### VP-P3-06 IaC と実環境のずれ
- 区分: 範囲外（設定監査 P3）／網羅 fixed_note／手段 設定（config）／P P3／確度の上限 audit 判定不能・retest 判定不能／動的確認 —／言語 all
- 根拠: OWASP A02:2025／事案 JP-03／関連: VP-P3-01／seed: —
- 検出の観点: IaC の定義と実環境の状態の差は見ない
- 修正方針: 利用者がずれを検出する仕組みを運用する
- 確かめ方: 毎回、報告書の「リポジトリの内容から判定できない項目」に出す。指摘の一覧の行にしない
- 鮮度: 版 事案の調査 2026-11-22 時点（識別子は OSV・NVD・GitHub の API と KEV catalogVersion 2026.11.20 で照合）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.asahigroup-holdings.com/en/newsroom/detail/20251127-0204.html・https://www.asahigroup-holdings.com/en/newsroom/detail/20260218-0201.html
