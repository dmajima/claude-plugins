# 出典一覧の詳細（sources-details）

関連のファイル: [sources.md](sources.md)

正本は `sources.json`。

### SRC-IPA-ASW IPA「安全なウェブサイトの作り方」改訂第 7 版
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/vuln/websecurity/about.html／関連: https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017316.pdf・https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000044403.xlsx・https://www.ipa.go.jp/security/vuln/websecurity/sql.html／影響する参照: viewpoints.json・standards.json・dynamic-classes.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（防御の観点の独自の要約）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。IPA・資料名・URL を報告書にも表示し、要約は独自の文にする（AI 要約の注記つき）。PDF・Excel・表・例文は同梱しない。日本語版は改訂第 7 版第 4 刷（2021-03-31 公表）
- 確認した版: 改訂第 7 版 第 4 刷（2021-03-31。本文は 2015 年の内容）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 数年（1095 日）／次回確認の目安: 2029-11-21

### SRC-IPA-SQL IPA「安全な SQL の呼び出し方」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017320.pdf／関連: https://www.ipa.go.jp/security/vuln/websecurity/about.html／影響する参照: viewpoints.json
- 取得: PDF／自動点検: しない（PDF のため手動確認の枠（保存しない））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（安全な実装の参照）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。別冊の PDF を特定した。著者の表現やサンプルは取り込まず、防御の実装の要件を自分の言葉で書き、報告書に別冊の名前と URL を表示する
- 確認した版: 第 1 版第 1 刷（2010-03-18）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 数年（1095 日）／次回確認の目安: 2029-11-21

### SRC-IPA-WHC IPA「ウェブ健康診断仕様」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf／関連: https://www.ipa.go.jp/security/vuln/websecurity/about.html／影響する参照: —
- 取得: PDF／自動点検: しない（参考のみ（書誌と範囲の参照だけ）。PDF を取得・保存しない。検査文字列を引用しない）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 参考のみ（資料の範囲の参照だけ）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。PDF の書誌と対象の範囲の参考に限る。検査の手順・入力の例・判定の仕方の同梱と、自動実行のための取り込みはしない。安全性の認証・保証に使わない（観点表と動的確認のクラスの根拠にしない）
- 確認した版: 第 1 版第 1 刷（2012-12-26）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 数年（1095 日）／次回確認の目安: 2029-11-21

### SRC-IPA-20 IPA「安全なウェブサイトの運用管理に向けての 20 ヶ条」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/vuln/websecurity/sitecheck.html／関連: —／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。項目内の参考リンクの一部は国立国会図書館 WARP の保存版に移っている）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（運用の防御の観点の独自の要約）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。項目の文言や全 20 項目の構成をそのまま複製せず、運用の防御の観点を独自に書く。出典を表示する
- 確認した版: 最終更新 2019-03-06／last_reviewed: 2026-11-22／last_checked: 未実施／層: 数年（1095 日）／次回確認の目安: 2029-11-21

### SRC-IPA-TLS IPA「TLS 暗号設定ガイドライン」（CRYPTREC で作成）
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/crypto/guideline/ssl_crypt_config.html／関連: https://www.ipa.go.jp/security/crypto/guideline/gmcbt80000005ufv-att/ipa-cryptrec-gl-3001-3.1.1.pdf・https://www.ipa.go.jp/security/crypto/guideline/gmcbt80000005ufv-att/ipa-cryptrec-gl-3001-3.1.1-checklists.xlsx／影響する参照: viewpoints.json・dynamic-classes.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（防御の基準の参照）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。作成は CRYPTREC、掲載は IPA。参照した版を明記し、設定の表・付属の資料は同梱しない。別の配布物に広げるときは、その権利表示を確かめる
- 確認した版: 第 3.1.1 版（2025-04-25。前版の第 3.1.0 版は 2024-06-19）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-10T IPA「情報セキュリティ 10 大脅威 2026」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/10threats/10threats2026.html／関連: https://www.ipa.go.jp/security/10threats/index.html・https://www.ipa.go.jp/security/10threats/omgdg50000008fi8-att/kaisetsu_2026_soshiki.pdf／影響する参照: viewpoints.json（ipa_10t_2026_tags）
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。順位を重大度として扱わない（IPA が否定している）。イラストは使わない）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/security/10threats/10threats2026.html
- 許容する用途: 条件付き適合（年・分類・独自の要約）。条件: 原典の頁の「引用・抜粋について」が優先。資料名・IPA・URL を表示する。イラストは単体で使わず、大きさの変更のほかは改変しない。イラスト・図表・解説は転載せず、年・集計の範囲・独自の要点だけを使う
- 確認した版: 2026 年版（公開 2026-01-29、最終更新 2026-05-21）。2027 年版は 2026-11-22 時点で未公表／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-TODOKEDE IPA「ソフトウェア等の脆弱性関連情報に関する届出状況［2026 年第 3 四半期（7 月〜9 月）］」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/reports/vuln/software/2026q3.html／関連: https://www.ipa.go.jp/security/reports/vuln/software/index.html／影響する参照: viewpoints.json・standards.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。四半期ごとに公表される統計で、本資産は 2026 年第 3 四半期の値に日付を付けて使う）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（四半期・個別の集計値）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。第 3 四半期という集計の対象と公表元を明記し、公表された個別の件数と独自のコメントだけを使う。表・図・解説を一括で転載しない
- 確認した版: 2026 年第 3 四半期（公開 2026-10-22）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-ALERT-20261009 IPA「不正アクセスによる漏えい等の事案を踏まえ、速やかに実施すべき対策等について」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/security-alert/2026/alert20261009.html／関連: https://www.ipa.go.jp/security/security-alert/index.html／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（公表日・防御の観点）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。IPA の注意喚起へのリンク・公表日・防御の要点だけを使う。他の組織の発表文やロゴ・図版は対象外
- 確認した版: 公開 2026-10-09／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-CRACK-2025 IPA「コンピュータウイルス・不正アクセスの届出状況［2025 年（1 月〜12 月）］」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/todokede/crack-virus/ug65p9000000nnpa-att/2025-report.pdf／関連: https://www.ipa.go.jp/security/todokede/crack-virus/about.html／影響する参照: viewpoints.json
- 取得: PDF／自動点検: しない（PDF のため手動確認の枠（保存しない））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（年次の集計値）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。2025 年分の集計値を期間・定義とともに示す。PDF・グラフ・表を複製しない。届出の件数を発生の総数や現況として扱わない
- 確認した版: 2025 年分（公開 2026-03-30）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-JIREI-2023H2 IPA「コンピュータウイルス・不正アクセスの届出事例［2023 年下半期（7 月〜12 月）］」
- 発行元: IPA／種別: ガイド／URL: https://www.ipa.go.jp/security/todokede/crack-virus/ug65p9000000nnpa-att/2023-h2-jirei.pdf／関連: https://www.ipa.go.jp/security/todokede/crack-virus/about.html／影響する参照: viewpoints.json
- 取得: PDF／自動点検: しない（PDF のため手動確認の枠（保存しない））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html・https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 条件付き適合（事例の防止策だけ）。条件: IPA のサイトの利用条件と刊行物の FAQ（Q1・Q2・Q6）を確認。2023 年下半期の過去の事例であることを示し、防止策の独自の要約に限る。事例の文・図・再現の手順を取り込まない
- 確認した版: 2023 年下半期（公開 2024-03-27。事例集としてはこれが最新）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-USAGE IPA「ウェブサイトのご利用について」
- 発行元: IPA／種別: 事業者ポリシー／URL: https://www.ipa.go.jp/siteinfo.html／関連: —／影響する参照: 全資産の IPA 由来の記述（引用・要約の規則）
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。IPA 資料の引用・要約の規則の根拠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/siteinfo.html
- 許容する用途: 適合（規約の URL の記録）。条件: 著作権は別記が無い限り IPA。引用・転載のときは出所を表示し、頁ごとの条件を優先する。本プラグインは規約の URL・名称・確認日だけを記録し、ロゴ・本文を複製しない
- 確認した版: 最終更新 2023-11-15／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-IPA-FAQ IPA「書籍・刊行物等に関するよくあるご質問と回答」
- 発行元: IPA／種別: 事業者ポリシー／URL: https://www.ipa.go.jp/publish/faq.html／関連: —／影響する参照: 全資産の IPA 由来の記述（AI の出力での利用の規則）
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。PDF の公開サイトでの再配布は基本的に断られている）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.ipa.go.jp/publish/faq.html
- 許容する用途: 適合（FAQ の URL・出力の条件）。条件: FAQ の Q1・Q2・Q6 の URL・名称・確認日を記録する。AI の回答では参照元を表示し、引用を区別し、改変を明示する。原文に近い回答は独自の要約に置き換え、AI 要約で正確性が完全ではない旨と出典を表示する。FAQ を一律の学習・転載の許諾として扱わない（Q6 の学習の説明を、原文の転載や資料の一括の取り込みの根拠にしない）
- 確認した版: 最終更新 2026-03-19（AI の学習と出力での利用の Q6 を追加）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-MDN-XXP MDN Web Docs「X-XSS-Protection」
- 発行元: MDN Web Docs／種別: ガイド／URL: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-XSS-Protection／関連: —／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license
- 許容する用途: 条件付き適合（ヘッダの背景の資料）。条件: MDN の帰属の表示とライセンスの頁を確認。本文は原則 CC BY-SA 2.5（別の表示が優先）、コードの例は原則 CC0。名称・URL と独自の防御のメモに限る。原文や翻訳を配布するときは帰属・変更の表示と、適用される継承の条件に従う。現行の推奨のヘッダとしては採らない
- 確認した版: 2026-11-22 時点（非推奨かつ非標準。代わりに Content-Security-Policy を勧める）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-MDN-XFO MDN Web Docs「X-Frame-Options」
- 発行元: MDN Web Docs／種別: ガイド／URL: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Frame-Options／関連: —／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license
- 許容する用途: 条件付き適合（ヘッダの防御の観点）。条件: MDN の帰属の表示とライセンスの頁を確認。本文は原則 CC BY-SA 2.5（例外あり）、コードの例は原則 CC0。ヘッダの名前と自作のメモ・出典のリンクだけを使う。文の転載や翻訳には、適用されるライセンスの帰属・変更の表示・継承の条件が要る
- 確認した版: 2026-11-22 時点（CSP の frame-ancestors を「より包括的な選択肢」と案内。ALLOW-FROM は廃止扱い）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OWASP-TOP10 OWASP Top 10:2025
- 発行元: OWASP／種別: 標準／URL: https://owasp.org/Top10/2025/／関連: https://owasp.org/www-project-top-ten/・https://owasp.org/Top10/2025/0x00_2025-Introduction/・https://github.com/OWASP/Top10/commits/main/2025/docs/en/index.md／影響する参照: standards.json・viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。GitHub の API でコミット履歴を構造化して取れるが、0.1.0 の自動点検の範囲（OSV・GHSA・上流）の外）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み（表示差あり）／規約・根拠の URL: https://top10.owasp.org/2025/0x01_2025-About_OWASP/・https://github.com/OWASP/Top10/blob/master/LICENSE
- 許容する用途: 条件付き適合（分類の ID・独自の対応）。条件: 公式の About の本文と公式リポジトリの LICENSE は CC BY-SA 4.0、サイトの共通のフッターには CC BY 3.0 の表記もある。2025 版・分類の ID・原典へのリンクと独自の対応表だけを使う。本文や翻訳の転載は、対象のファイルの条件を確定するまで保留（本文を入れない今の使い方には表記の差は影響しない）
- 確認した版: 2025（確定版。2025-12-24 にリポジトリで RC 表記を削除。A09 は 2025-12-13 に改名）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OWASP-ASVS OWASP Application Security Verification Standard（ASVS）
- 発行元: OWASP／種別: 標準／URL: https://github.com/OWASP/ASVS/releases／関連: https://github.com/OWASP/ASVS・https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en／影響する参照: standards.json・viewpoints.json
- 取得: HTML／自動点検: しない（Releases は Atom・API で構造化して取れるが、0.1.0 の自動点検の範囲（OSV・GHSA・上流）の外のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://github.com/OWASP/ASVS/blob/master/LICENSE.md
- 許容する用途: 条件付き適合（版・要求の ID・独自の対応）。条件: 公式の LICENSE は CC BY-SA 4.0。採用したリリースに版を固定し、項目の ID と独自の対応だけを使う。要求の文・翻訳・公式の配布データを同梱しない。準拠・認証をうたわない
- 確認した版: 5.0.0（2025-05-30。次の目標はパッチ版 5.0.1 で、2026-11-22 時点で未公開）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OWASP-LLM OWASP GenAI LLM Top 10 2026
- 発行元: OWASP GenAI Security Project／種別: 標準／URL: https://github.com/GenAI-Security-Project/GenAI-LLM-Top10／関連: https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/／影響する参照: standards.json・viewpoints.json
- 取得: HTML／自動点検: しない（手動確認の枠。LLM 機能の観点は 0.2.0 の別枠で使う）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://github.com/GenAI-Security-Project/GenAI-LLM-Top10・https://github.com/GenAI-Security-Project/GenAI-LLM-Top10/tree/main/2026/final
- 許容する用途: 条件付き適合（版・分類の ID・独自の対応）。条件: 公式リポジトリのライセンスの欄は CC BY-SA 4.0。2026 の正式版の版・項目の ID・独自の防御の観点だけを使う。旧版の ID を版なしで混ぜず、本文・図・例を同梱しない
- 確認した版: 2026（2026-08-04 公開）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OWASP-API OWASP API Security Top 10
- 発行元: OWASP／種別: 標準／URL: https://owasp.org/API-Security/／関連: —／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（手動確認の枠。API の観点は 0.2.0 の別枠で使う）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://owasp.org/projects/api-security-project
- 許容する用途: 条件付き適合（版・分類の ID・独自の対応）。条件: OWASP API Security Project は CC BY-SA 4.0。版とカテゴリの ID・独自の対応に限る。原文や翻訳を配布するときは帰属・変更の表示と継承の条件に従う
- 確認した版: 2023（正確な公表日は未確認。2025・2026 版は 2026-11-22 時点で確認できない）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OWASP-WSTG OWASP Web Security Testing Guide（WSTG）
- 発行元: OWASP／種別: 標準／URL: https://github.com/OWASP/wstg／関連: https://github.com/OWASP/wstg/blob/v4.2/document/4-Web_Application_Security_Testing/04-Authentication_Testing/03-Testing_for_Weak_Lock_Out_Mechanism.md／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://github.com/OWASP/wstg
- 許容する用途: 条件付き適合（版・参照の ID だけ）。条件: 公式リポジトリのライセンスの表示は CC BY-SA 4.0。版を固定した参照の ID とリンクでの照合に限る。手順・例・診断の仕方を取り込まない
- 確認した版: v4.2（2020-12-03。v5.0 は作業中。他の文書からは版付きの ID〔例: WSTG-v42-ATHN-03〕で参照する）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-CWE-TOP25 2025 CWE Top 25 Most Dangerous Software Weaknesses
- 発行元: MITRE（CWE）／種別: 標準／URL: https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html／関連: https://cwe.mitre.org/top25/・https://cwe.mitre.org/news/archives/news2025.html／影響する参照: standards.json・viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠（構造化された取得先は未確認））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://cwe.mitre.org/about/termsofuse.html
- 許容する用途: 条件付き適合（年・CWE の ID・独自の対応）。条件: MITRE の CWE の利用条件は、研究・開発・商用の無償の利用を許諾する。複製には MITRE の著作権表示と同じライセンスを保つ。2025 版と CWE の ID・自作の対応表だけを使い、Top 25 そのものや定義の文を複製しない
- 確認した版: 2025 版（2025-12-11 公表。Top 25 の頁の最終更新 2026-01-29。2026 版は 2026-11-22 時点で未公表）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-FIRST-CVSS FIRST「Common Vulnerability Scoring System（CVSS）」
- 発行元: FIRST／種別: 標準／URL: https://www.first.org/cvss/／関連: https://www.first.org/cvss/v4.0/specification-document・https://www.first.org/cvss/v3.1/specification-document／影響する参照: references/severity（重大度の決定表。本フォルダの資産は参照しない）
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.first.org/cvss/v4.0/specification-document
- 許容する用途: 条件付き適合（版・評価の出典の表示）。条件: CVSS v4.0 の仕様のライセンスに、FIRST の所有と許諾に基づく旨を適切に表示する条件がある。報告書では出典・版・スコア・ベクトルを併記し、原典にある値と独自の評価を区別する。仕様の本文は同梱しない
- 報告書の出典の表示: CVSS は FIRST が所有し、その許諾に基づいて使用しています。報告書の CVSS は照会元の記録にある版・ベクトル・スコアをそのまま示したもの（原典の値）で、本プラグインは CVSS を計算していません。本プラグインの独自の評価は、自社のコードの指摘の重大度（決定表）だけです
- 確認した版: v4.0 が現行（v3.1 は FIRST のサイト上で Archive 扱い）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-OSV OSV（OSV.dev）の API
- 発行元: Google（OSV.dev）／種別: API／URL: https://google.github.io/osv.dev/api/／関連: https://api.osv.dev/v1/vulns/・https://google.github.io/osv.dev/faq/・https://google.github.io/osv.dev/data/・https://google.github.io/osv.dev/post-v1-querybatch/／影響する参照: compromised.json・audit-deps（intel_fetch の照会）
- 取得: API（JSON）／自動点検: する（点検は compromised.json の各項目の check_urls のうち OSV の記録（api.osv.dev の vulns）を取得し、更新日時・取り下げ・別名だけを取り出す（この出典は fetch_urls を持たない））／extract: osv_record／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://google.github.io/osv.dev/faq/・https://google.github.io/osv.dev/data/
- 許容する用途: 条件付き適合（依存の公開の情報の参照）。条件: API の FAQ とデータの出所・ライセンスの頁を確認。API の利用とデータの再利用の条件は別で、単一のライセンスは無い。出所と適用の条件を記録の単位で保ち、受動的な依存の確認に要る識別子・版・参照 URL だけを使う。CC BY の表示を保ち、NC・ND と出所の不明なデータを同梱・要約の出力・公開しない。API を無制限・無保証とは扱わない（応答の大きさなどの制約がある）
- 報告書の出典の表示: 依存の勧告は OSV.dev（https://osv.dev/）の API で照会しました。記録ごとの出所とライセンスは OSV の記録に従います。本報告書は識別子・版・重大度の区分・参照の URL だけを載せ、勧告の本文は載せていません
- 確認した版: 2026-11-22 時点（版の表記なし。GET /v1/vulns/{id}・POST /v1/query・POST /v1/querybatch）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-GHSA GitHub Advisory Database（REST API の global advisories）
- 発行元: GitHub／種別: API／URL: https://docs.github.com/en/rest/security-advisories/global-advisories／関連: https://github.com/github/advisory-database・https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api・https://docs.github.com/en/code-security/security-advisories/working-with-global-security-advisories-from-the-github-advisory-database/about-the-github-advisory-database／影響する参照: compromised.json・audit-deps（別名の照合）
- 取得: API（JSON）／自動点検: する（点検は compromised.json の各項目の check_urls のうち GitHub の勧告の記録（api.github.com の advisories とリポジトリの security-advisories）を取得し、更新日時・取り下げ・識別子だけを取り出す（この出典は fetch_urls を持たない）。認証なしは送信元ごとに 60 回/時）／extract: ghsa_record／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://github.com/github/advisory-database/blob/main/LICENSE.md・https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#h-api-terms・https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- 許容する用途: 条件付き適合（依存の公開の情報の参照）。条件: 公式のデータベースの LICENSE は CC BY 4.0。GitHub の API の規約とレート制限は別に従う。依存の照合に使う ID・版・URL を載せ、GitHub Advisory Database の記録を使った報告書には出典・ライセンス・変更の表示（report_notice）を必ず載せる。外部のリンク先に CC BY を広げない
- 報告書の出典の表示: GitHub Advisory Database（GitHub, Inc.）の勧告のデータは CC BY 4.0（https://creativecommons.org/licenses/by/4.0/ ）です。本報告書は、その記録から識別子・版・重大度の区分を抜き出して日本語の見出しを付けて載せています（改変）。原典は https://github.com/advisories の各勧告の頁です
- 確認した版: 2026-11-22 時点（版の表記なし。対応エコシステム 12）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-NVD NVD API 2.0
- 発行元: NIST（NVD）／種別: API／URL: https://services.nvd.nist.gov/rest/json/cves/2.0／関連: https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth・https://www.nist.gov/itl/nvd/nvd-news／影響する参照: —
- 取得: API（JSON）／自動点検: しない（0.1.0 は NVD の API を使わない（実行時の照会・点検の取得のどちらにも無い。取り出しの型も無い））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://nvd.nist.gov/developers/terms-of-use
- 許容する用途: 条件付き適合（公開のメタデータの受動的な参照（0.1.0 は API を呼ばない））。条件: NVD API の利用規約の本文を確認。取得・検索・表示・分析の用途を想定し、アプリの目立つ場所に非承認・非認定の所定の文言を表示するよう求めている。加工した API の内容を NVD そのものとして出典の表示をしない。アクセス・回数の制限を守り、キーは取得者のほかと共有しない。応答の同梱・一括の転載は対象外。0.1.0 は NVD の API を実行時の照会にも点検の取得にも使わないので、所定の文言は表示しない（使うときに表示を加える）
- 確認した版: 2026-11-22 時点。2026-04-15 から KEV 掲載などを優先するエンリッチの方針（それ以外は Lowest Priority）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-CISA-KEV CISA Known Exploited Vulnerabilities Catalog（JSON フィード）
- 発行元: CISA／種別: API／URL: https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json／関連: —／影響する参照: compromised.json・viewpoints.json・audit-deps（intel_fetch の照会）
- 取得: API（JSON）／自動点検: しない（点検の取り出しの型が無いため、0.1.0 は手動確認の枠（依存の照会の実行時の取得は intel_net が行う））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://github.com/cisagov/kev-data/blob/develop/LICENSE・https://github.com/cisagov/kev-data
- 許容する用途: 適合（防御の更新の優先度の参考）。条件: CISA の公式の KEV のライセンスは CC0 1.0（公式のミラーも CISA の配布の条件と同じ旨を明記）。防御の更新の優先順位付けに要る事実だけを使う。外部のリンク先は別の条件。CISA のロゴ・DHS の印章・公認の表示は使わない
- 報告書の出典の表示: KEV は CISA の Known Exploited Vulnerabilities Catalog（CC0 1.0）の掲載の有無とカタログの版です。CISA による承認・推奨を示すものではありません
- 確認した版: catalogVersion 2026.11.20（2026-11-20、1,790 件）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-EPSS FIRST EPSS（API・日次 CSV）
- 発行元: FIRST / Empirical Security／種別: API／URL: https://api.first.org/data/v1/epss／関連: https://www.first.org/epss/・https://epss.empiricalsecurity.com/epss_scores-current.csv.gz・https://research.empiricalsecurity.com/research/epss-v5-is-here／影響する参照: audit-deps（intel_fetch の照会）
- 取得: API（JSON）／自動点検: しない（点検の取り出しの型が無いため、0.1.0 は手動確認の枠（依存の照会の実行時の取得は intel_net が行う））／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み（限定用途）／規約・根拠の URL: https://api.first.org/epss/・https://www.first.org/epss/data・https://www.first.org/about/policies/FIRST-Services-Terms-of-Use.pdf#page=3
- 許容する用途: 条件付き適合（防御の更新の優先度の参考）。条件: FIRST の公式の API・データの提供元・FIRST の利用条件（License to Use Content）を確認。公開の API からの参照は予防的な防御の用途に限る。FIRST と Empirical Security・スコアの日付・版を記録し、権利の表示を除かない。「公開されている」ことだけで日次の CSV の自由な再配布や学習が許されたとは扱わない
- 報告書の出典の表示: EPSS（Exploit Prediction Scoring System）の値は FIRST と Empirical Security によるものです（https://www.first.org/epss/ ）。スコアの日付と版を併記し、予防的な防御の優先度の参考にだけ使います
- 確認した版: V5（model_version v2026.06.15。score_date 2026-11-21 を確認）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-JVN-IPEDIA JVN iPedia・MyJVN
- 発行元: IPA（停止の告知は JPCERT/CC の JVN にも掲載）／種別: API／URL: https://jvndb.jvn.jp/／関連: https://jvndb.jvn.jp/ja/feed/index.html・https://jvn.jp/nav/info2026102281.html・https://www.ipa.go.jp/security/reports/vuln/jvn/ipedia2026q3.html／影響する参照: —
- 取得: HTML／自動点検: しない（不採用（2026-12-12 の利用条件の確認）。実行時の照会・点検の取得のどちらにも使わない）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 停止を確認／保存版の個別の条件は未確認／規約・根拠の URL: https://jvndb.jvn.jp/index.html
- 許容する用途: 不採用（使わない（現行の API を使わない））。条件: 2026-12-01 更新の公式の告知で MyJVN API の停止と 12 月中旬の再開の見込みを確認。JVNDBRSS の暫定の再開は API の復旧とは別。ライブの連携は不採用、旧い保存版の同梱は保留。実行時の照会・点検の取得のどちらにも使わない。再開と、その配布物の利用条件の確認の後に再判定する（再開の予定を復旧の確認の代わりにしない）
- 確認した版: 2026-10-22 から一時停止中（2026-11-19 更新の告知。データフィードは暫定的に再開）。2027 年以降の新システムで API・識別子・取得先 URL が変わる予定／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-LAW-UAA 不正アクセス行為の禁止等に関する法律（平成十一年法律第百二十八号）
- 発行元: e-Gov 法令検索／種別: 法令／URL: https://laws.e-gov.go.jp/law/411AC0000000128／関連: —／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（手動確認の枠。法的助言ではない）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://laws.e-gov.go.jp/terms・https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_13
- 許容する用途: 適合（条文・施行日の参照）。条件: e-Gov 法令検索の利用規約と著作権法 13 条を確認。法令そのものは著作権の目的とならない。法令名・法令番号・条番号・確認日と原典の URL を記録する。サイトの独自の解説・表示の素材などは別。参照は個々の試験の実施の法的な許可にならない
- 確認した版: 2026-11-22 時点の条文（2 条・3 条・11 条を確認）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-LAW-PENAL 刑法
- 発行元: e-Gov 法令検索／種別: 法令／URL: https://laws.e-gov.go.jp/law/140AC0000000045／関連: —／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（手動確認の枠。法的助言ではない）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://laws.e-gov.go.jp/terms・https://laws.e-gov.go.jp/law/345AC0000000048#Mp-At_13
- 許容する用途: 適合（条文・施行日の参照）。条件: e-Gov 法令検索の利用規約と著作権法 13 条を確認。法令の本文とサイトの素材を区別する。施行日・基準日と条番号は参照の時に確かめる。法の解釈の自動の確定や適法性の保証には使わない
- 確認した版: 2026-11-22 時点の条文（168 条の 2・234 条の 2 を確認）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-POL-AWS AWS「Penetration Testing」
- 発行元: AWS／種別: 事業者ポリシー／URL: https://aws.amazon.com/security/penetration-testing/／関連: —／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://aws.amazon.com/terms/
- 許容する用途: 参考のみ（公式の方針の参照）。条件: AWS のサイトの規約と原典のサービスの利用方針は別。方針の題名・リンク・確認日を人が確かめる根拠に限る。本文・表・ロゴを同梱しない。クラウドの上の許可の範囲を自動で承認する根拠にしない
- 確認した版: 2026-11-22 時点（版の表記なし）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-POL-AZURE Microsoft「Penetration testing（Azure）」と「Microsoft Security Testing Rules of Engagement」
- 発行元: Microsoft／種別: 事業者ポリシー／URL: https://learn.microsoft.com/en-us/azure/security/fundamentals/pen-testing／関連: https://www.microsoft.com/en-us/msrc/pentest-rules-of-engagement／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://learn.microsoft.com/en-us/legal/termsofuse・https://www.microsoft.com/en-us/msrc/pentest-rules-of-engagement・https://github.com/MicrosoftDocs/azure-docs/blob/main/LICENSE
- 許容する用途: 参考のみ（公式の方針の参照）。条件: Microsoft Learn の利用条件と正式の ROE（Rules of Engagement）を確認。Azure Docs の原稿リポジトリの CC BY 4.0 はその原稿に限り、別の頁の ROE に広げない。方針の公式のリンクだけを使う
- 確認した版: 2026-11-22 時点（版の表記なし）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-POL-GCP Google Cloud の penetration testing の FAQ と Acceptable Use Policy
- 発行元: Google Cloud／種別: 事業者ポリシー／URL: https://support.google.com/cloud/answer/6262505／関連: https://cloud.google.com/terms/aup／影響する参照: dynamic-classes.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://cloud.google.com/terms/aup・https://policies.google.com/terms?hl=ja
- 許容する用途: 参考のみ（公式の方針の参照）。条件: Google Cloud の FAQ と Google Cloud の AUP、Google の利用規約を区別する。第三者の権限を与えたり、FAQ の本文の転載を許諾したりするものとは扱わない。公式のリンク・名称・確認日だけを使う
- 確認した版: 2026-11-22 時点（AUP は 2026-10-12 更新）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-NPA-R08 警察白書 令和 8 年版 第 3 章 第 4 項「ランサムウェアの情勢」
- 発行元: 警察庁／種別: ガイド／URL: https://www.npa.go.jp/hakusyo/r08/honbun/html/cc3314000.html／関連: —／影響する参照: viewpoints.json
- 取得: HTML／自動点検: しない（HTML のため手動確認の枠。報告書の固定注記「診断が見ていない主要な侵入経路」の根拠）／extract: —／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 確認済み／規約・根拠の URL: https://www.npa.go.jp/rules/index.html・https://www.digital.go.jp/resources/open_data/public_data_license_v1.0
- 許容する用途: 条件付き適合（公表の統計・独自の要約）。条件: 警察庁のサイトの利用規約では、別記の無い箇所に公共データ利用規約（第 1.0 版）が適用される。出典・規約の URL を表示し、加工の主体と加工した旨を明示する。第三者の素材・個別の権利表示は対象外。公開の統計と防御の観点の自作の要約だけを使う
- 報告書の出典の表示: 警察庁「警察白書 令和 8 年版」第 3 章 第 4 項「ランサムウェアの情勢」（https://www.npa.go.jp/hakusyo/r08/honbun/html/cc3314000.html ）の統計を基に、本プラグインが要約・加工して作成しました（公共データ利用規約（第 1.0 版） https://www.digital.go.jp/resources/open_data/public_data_license_v1.0 ）
- 確認した版: 令和 8 年版（公開日の記載なし）／last_reviewed: 2026-11-22／last_checked: 未実施／層: 年次（400 日）／次回確認の目安: 2027-12-27

### SRC-UP-CBH Claude-BugHunter（派生元）
- 発行元: Sachin Sharma / Claude-BugHunter／種別: ツール／URL: https://github.com/elementalsouls/Claude-BugHunter／関連: —／影響する参照: viewpoints.json（upstream の欄）・references/provenance・references/licenses
- 取得: API（JSON）／自動点検: する（0.1.0 から点検する（新しいコミット・リリースの有無だけを採る）。参考のみの出典のため、公開のメタデータ（コミットの sha と日付・リリースの版名と日付）を比べるだけで、内容を取り込まない。取り込みは人が行う）／extract: github_commit・github_release／取得する URL: https://api.github.com/repos/elementalsouls/Claude-BugHunter/commits?per_page=1・https://api.github.com/repos/elementalsouls/Claude-BugHunter/releases?per_page=1（取得する URL の検証: 未検証（実装の試験で応答の形を確かめる。リリースの有無は未確認））
- 根拠の確認: 確認日 2026-12-12／状態 ライセンス確認済み／取り込み対象外／規約・根拠の URL: https://github.com/elementalsouls/Claude-BugHunter/blob/main/LICENSE・https://github.com/elementalsouls/Claude-BugHunter/blob/main/NOTICE
- 許容する用途: 参考のみ（派生元の権利の記録だけ）。条件: MIT の LICENSE・NOTICE・README のライセンスの節を確認。コードは MIT（著作権・許諾の表示を保つ）、文書・スキルなどの内容は CC BY 4.0（出典・ライセンス・変更の表示）。系譜と権利表記の記録だけで、攻撃用のコード・スキル・試験の手順の組み込みや実行は判定の対象外（本プラグインの扱い: 自動の点検は最新のコミットとリリースの版・日付という公開のメタデータを比べるだけで、内容を取り込まない。取り込みは人が出典台帳の手順で行う）
- 確認した版: 8258d29（8258d29726804f5b954a09c625caedc183f7130d。コミット日時 2026-11-21 04:24:40 +0000）／last_reviewed: 2026-11-22／last_checked: 2026-12-22／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-UP-ABH Agentic-Bug-Hunter（旧 claude-bug-bounty。派生元の上流）
- 発行元: Claude Bug Bounty Hunter Contributors／種別: ツール／URL: https://github.com/awarexone/Agentic-Bug-Hunter／関連: https://github.com/shuvonsec/claude-bug-bounty／影響する参照: references/provenance・references/licenses
- 取得: API（JSON）／自動点検: する（0.1.0 から点検する（新しいコミット・リリースの有無だけを採る）。参考のみの出典のため、公開のメタデータ（コミットの sha と日付・リリースの版名と日付）を比べるだけで、内容を取り込まない。取り込みは人が行う）／extract: github_commit・github_release／取得する URL: https://api.github.com/repos/awarexone/Agentic-Bug-Hunter/commits?per_page=1・https://api.github.com/repos/awarexone/Agentic-Bug-Hunter/releases?per_page=1（取得する URL の検証: 未検証（実装の試験で応答の形を確かめる。リリースの有無は未確認））
- 根拠の確認: 確認日 2026-12-12／状態 ライセンス確認済み／取り込み対象外／規約・根拠の URL: https://github.com/Awarexone/Agentic-Bug-Hunter/blob/main/LICENSE
- 許容する用途: 参考のみ（上流の権利の記録だけ）。条件: 公式の MIT の LICENSE は © 2026 Claude Bug Bounty Hunter Contributors。著作権・許諾の表示を保ち、同梱されない依存のツールや第三者の素材まで MIT とは扱わない。系譜と権利表記の記録だけで、攻撃用の機能の組み込みや実行は判定の対象外（本プラグインの扱い: 自動の点検は最新のコミットとリリースの版・日付という公開のメタデータを比べるだけで、内容を取り込まない）
- 確認した版: 82f4512（82f4512ec432765297c36e6b3ef7dc3fe5a58be2）。移転先の URL を正とし、旧 URL を併記（同一リポジトリの移転を 2026-11-22 に確認）／last_reviewed: 2026-11-22／last_checked: 2026-12-22／層: 月次（35 日）／次回確認の目安: 2026-12-27

### SRC-COMPROMISED 既知の侵害版の一覧（本プラグインの compromised.json）
- 発行元: anaguma（本プラグイン）／種別: 侵害版リスト／URL: https://api.osv.dev/v1/vulns/／関連: https://docs.github.com/en/rest/security-advisories/global-advisories／影響する参照: compromised.json
- 取得: API（JSON）／自動点検: する（点検は compromised.json の各項目の check_urls を、取り出しの型を持つデータ源（SRC-OSV・SRC-GHSA）の条件で取得する（この出典は fetch_urls を持たない）。勧告の記録の変化は「人の確認待ち」として報告し、自動で採らない）／extract: osv_record・ghsa_record／取得する URL: —
- 根拠の確認: 確認日 2026-12-12／状態 上流の条件を確認／5 件の一次情報の照合と持ち主の判定（2026-12-22）／規約・根拠の URL: https://google.github.io/osv.dev/data/・https://github.com/github/advisory-database/blob/main/LICENSE.md
- 許容する用途: 条件付き適合（持ち主の判定で「使う」となった項目の照合（名前と版・識別子））。条件: OSV のデータの出所・ライセンスと GitHub Advisory Database（SRC-GHSA。CC BY 4.0）の条件を確認。元の URL は OSV の個別の照会のベースで、「侵害版の一覧」の原典やライセンスではない。項目ごとに 2 つ以上の一次情報の一致と持ち主の確認（adoption の判定 use と判定の日）がある項目だけを入れる。事実（名前・版・識別子・日付・一次の URL）だけを書き、勧告の本文と IOC を写さない。0.1.0 の照合が当たる npm と PyPI の項目だけを入れる
- 確認した版: 5 件の一覧（2026-12-22。持ち主の判定で「使う」となった npm と PyPI の項目だけ）／last_reviewed: 2026-12-22／last_checked: 未実施／層: 月次（35 日）／次回確認の目安: 2027-01-26
