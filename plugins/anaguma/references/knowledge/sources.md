# 出典一覧（sources）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [sources-details.md](sources-details.md)

## このファイルについて

- 正本は同じフォルダの `sources.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 層と確認間隔

| 層 | 名前 | 確認間隔 |
|---|---|---|
| 月次 | monthly | 35 日 |
| 年次 | yearly | 400 日 |
| 数年 | multiyear | 1095 日 |

## 利用条件の確認と許容する用途

- `terms_review`: 利用条件は持ち主（ユーザー）が 2026-12-12 に確かめた（判定の対象は防御的な文書の参照・静的な確かめ・公開のメタデータの参照で、本文・PDF・画像・表・コード・生の応答は同梱しない。会社の中の試験を「非商用」「個人の利用」とみなさない）。根拠の確認（terms_checked・terms_status・terms_urls）と許容する用途（use・use_scope・use_conditions）を分けて記録し、一律に可としない。判定は use_scope の使い方に限る

| 許容する用途（use） | 意味 | 件数 |
|---|---|---|
| 適合（fit） | 適合（use_scope の使い方で使える） | 5 |
| 条件付き適合（conditional） | 条件付き適合（use_conditions を満たす use_scope の使い方だけ） | 24 |
| 参考のみ（reference_only） | 参考のみ（人が確かめる参照先として残し、内容・機能を組み込まない） | 6 |
| 保留（on_hold） | 保留（追加の資料が要る。使わない） | 0 |
| 不採用（rejected） | 不採用（使わない。再判定の条件は use_conditions） | 1 |

## 規則

- `next_review_due`: last_reviewed に review_interval_days を日数で足した日（数年の層は 3 年を 1,095 日として数える）
- `expired`: today が next_review_due より後なら期限切れ（当日は期限内）。期限切れでも診断は止めず、資料も使う。期限切れは点検（/anaguma:check-refs）の報告に出し、利用者の報告書には出さない（報告書の付録の「参照資料」には最も古い確認日を出す）。確認の間隔は出典の変わる速さで決めたもので、点検の頻度ではない
- `compromised_list`: 侵害版リストは期限切れでも使う
- `last_checked`: 点検の日（メンテナが /anaguma:check-refs の報告を確かめ、リリースで記入する。定期の実行はしない）。自動点検の対象外、または未実施なら null
- `auto_check_scope`: 0.1.0 の自動点検は、構造化された出典（JSON の API・Atom）のうち、auto_check が true で use が fit・conditional・reference_only のものだけ。取り出すのは公開のメタデータ（版・日付・識別子）だけで、内容を取り込まない（reference_only の上流は、人が確かめるための比較だけ）。HTML・PDF は手動確認の枠。use が on_hold・rejected の出典と、use の記録が無い出典は取得せず「確認不能」と報告する
- `fetch_allowlist`: refresh_net の許可リストは、auto_check が true で use が fit・conditional・reference_only の項目の fetch_urls と、compromised.json の各項目の check_urls（その取り出しの型を持つ同じ条件のデータ源があるもの）だけ
- `use_rules`: use が on_hold・rejected の出典は auto_check を true にしない（knowledge_lint が確かめる）。terms_ok と terms の欄は使わない（2026-12-12 に根拠の確認と許容する用途に分けた）

取り出す欄の ID（extract）: `osv_record` OSV の記録の modified・withdrawn・aliases／`ghsa_record` GitHub の勧告の updated_at・withdrawn_at・identifiers／`github_commit` 最新のコミットの sha とコミットの日付／`github_release` 最新のリリースの tag_name と published_at（リリースが無ければ空）（未検証（実装の試験で、取得した JSON の欄の名前を確かめる））

```mermaid
flowchart LR
  A["sources.json（出典の固定の一覧）"] --> U{"許容する用途（use）"}
  U -->|"on_hold・rejected"| X["取得しない（確認不能と報告）"]
  U -->|"fit・conditional・reference_only"| B{"auto_check"}
  B -->|"true（上流の GitHub API と、侵害版の一覧の勧告の記録の API。公開のメタデータだけ）"| C["refresh_net が点検のたびに取得して版・日付・識別子だけを比べる"]
  B -->|"false（HTML・PDF・取り出しの型が無い API）"| D["手動確認の枠（期限切れの一覧に出す）"]
  C --> E["maintain-references の報告（最終応答だけ）"]
  D --> E
  X --> E
  E --> F["メンテナが一次情報で照合してリリース"]
```

## 一覧（詳細は sources-details.md）

| ID | 資料 | 種別 | 取得方法 | 確認した版 | 層 | 次回確認の目安 | 自動点検 | 許容する用途 |
|---|---|---|---|---|---|---|---|---|
| SRC-IPA-ASW | IPA「安全なウェブサイトの作り方」改訂第 7 版 | ガイド | HTML | 改訂第 7 版 第 4 刷（2021-03-31。本文は 2015 年の内容） | 数年 | 2029-11-21 | しない | 条件付き適合 |
| SRC-IPA-SQL | IPA「安全な SQL の呼び出し方」 | ガイド | PDF | 第 1 版第 1 刷（2010-03-18） | 数年 | 2029-11-21 | しない | 条件付き適合 |
| SRC-IPA-WHC | IPA「ウェブ健康診断仕様」 | ガイド | PDF | 第 1 版第 1 刷（2012-12-26） | 数年 | 2029-11-21 | しない | 参考のみ |
| SRC-IPA-20 | IPA「安全なウェブサイトの運用管理に向けての 20 ヶ条」 | ガイド | HTML | 最終更新 2019-03-06 | 数年 | 2029-11-21 | しない | 条件付き適合 |
| SRC-IPA-TLS | IPA「TLS 暗号設定ガイドライン」（CRYPTREC で作成） | ガイド | HTML | 第 3.1.1 版（2025-04-25。前版の第 3.1.0 版は 2024-06-19） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-10T | IPA「情報セキュリティ 10 大脅威 2026」 | ガイド | HTML | 2026 年版（公開 2026-01-29、最終更新 2026-05-21）。2027 年版は 2026-11-22 時点で未公表 | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-TODOKEDE | IPA「ソフトウェア等の脆弱性関連情報に関する届出状況［2026 年第 3 四半期（7 月〜9 月）］」 | ガイド | HTML | 2026 年第 3 四半期（公開 2026-10-22） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-ALERT-20261009 | IPA「不正アクセスによる漏えい等の事案を踏まえ、速やかに実施すべき対策等について」 | ガイド | HTML | 公開 2026-10-09 | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-CRACK-2025 | IPA「コンピュータウイルス・不正アクセスの届出状況［2025 年（1 月〜12 月）］」 | ガイド | PDF | 2025 年分（公開 2026-03-30） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-JIREI-2023H2 | IPA「コンピュータウイルス・不正アクセスの届出事例［2023 年下半期（7 月〜12 月）］」 | ガイド | PDF | 2023 年下半期（公開 2024-03-27。事例集としてはこれが最新） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-IPA-USAGE | IPA「ウェブサイトのご利用について」 | 事業者ポリシー | HTML | 最終更新 2023-11-15 | 年次 | 2027-12-27 | しない | 適合 |
| SRC-IPA-FAQ | IPA「書籍・刊行物等に関するよくあるご質問と回答」 | 事業者ポリシー | HTML | 最終更新 2026-03-19（AI の学習と出力での利用の Q6 を追加） | 年次 | 2027-12-27 | しない | 適合 |
| SRC-MDN-XXP | MDN Web Docs「X-XSS-Protection」 | ガイド | HTML | 2026-11-22 時点（非推奨かつ非標準。代わりに Content-Security-Policy を勧める） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-MDN-XFO | MDN Web Docs「X-Frame-Options」 | ガイド | HTML | 2026-11-22 時点（CSP の frame-ancestors を「より包括的な選択肢」と案内。ALLOW-FROM は廃止扱い） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OWASP-TOP10 | OWASP Top 10:2025 | 標準 | HTML | 2025（確定版。2025-12-24 にリポジトリで RC 表記を削除。A09 は 2025-12-13 に改名） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OWASP-ASVS | OWASP Application Security Verification Standard（ASVS） | 標準 | HTML | 5.0.0（2025-05-30。次の目標はパッチ版 5.0.1 で、2026-11-22 時点で未公開） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OWASP-LLM | OWASP GenAI LLM Top 10 2026 | 標準 | HTML | 2026（2026-08-04 公開） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OWASP-API | OWASP API Security Top 10 | 標準 | HTML | 2023（正確な公表日は未確認。2025・2026 版は 2026-11-22 時点で確認できない） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OWASP-WSTG | OWASP Web Security Testing Guide（WSTG） | 標準 | HTML | v4.2（2020-12-03。v5.0 は作業中。他の文書からは版付きの ID〔例: WSTG-v42-ATHN-03〕で参照する） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-CWE-TOP25 | 2025 CWE Top 25 Most Dangerous Software Weaknesses | 標準 | HTML | 2025 版（2025-12-11 公表。Top 25 の頁の最終更新 2026-01-29。2026 版は 2026-11-22 時点で未公表） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-FIRST-CVSS | FIRST「Common Vulnerability Scoring System（CVSS）」 | 標準 | HTML | v4.0 が現行（v3.1 は FIRST のサイト上で Archive 扱い） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-OSV | OSV（OSV.dev）の API | API | API（JSON） | 2026-11-22 時点（版の表記なし。GET /v1/vulns/{id}・POST /v1/query・POST /v1/querybatch） | 月次 | 2026-12-27 | する | 条件付き適合 |
| SRC-GHSA | GitHub Advisory Database（REST API の global advisories） | API | API（JSON） | 2026-11-22 時点（版の表記なし。対応エコシステム 12） | 月次 | 2026-12-27 | する | 条件付き適合 |
| SRC-NVD | NVD API 2.0 | API | API（JSON） | 2026-11-22 時点。2026-04-15 から KEV 掲載などを優先するエンリッチの方針（それ以外は Lowest Priority） | 月次 | 2026-12-27 | しない | 条件付き適合 |
| SRC-CISA-KEV | CISA Known Exploited Vulnerabilities Catalog（JSON フィード） | API | API（JSON） | catalogVersion 2026.11.20（2026-11-20、1,790 件） | 月次 | 2026-12-27 | しない | 適合 |
| SRC-EPSS | FIRST EPSS（API・日次 CSV） | API | API（JSON） | V5（model_version v2026.06.15。score_date 2026-11-21 を確認） | 月次 | 2026-12-27 | しない | 条件付き適合 |
| SRC-JVN-IPEDIA | JVN iPedia・MyJVN | API | HTML | 2026-10-22 から一時停止中（2026-11-19 更新の告知。データフィードは暫定的に再開）。2027 年以降の新システムで API・識別子・取得先 URL が変わる予定 | 月次 | 2026-12-27 | しない | 不採用 |
| SRC-LAW-UAA | 不正アクセス行為の禁止等に関する法律（平成十一年法律第百二十八号） | 法令 | HTML | 2026-11-22 時点の条文（2 条・3 条・11 条を確認） | 年次 | 2027-12-27 | しない | 適合 |
| SRC-LAW-PENAL | 刑法 | 法令 | HTML | 2026-11-22 時点の条文（168 条の 2・234 条の 2 を確認） | 年次 | 2027-12-27 | しない | 適合 |
| SRC-POL-AWS | AWS「Penetration Testing」 | 事業者ポリシー | HTML | 2026-11-22 時点（版の表記なし） | 月次 | 2026-12-27 | しない | 参考のみ |
| SRC-POL-AZURE | Microsoft「Penetration testing（Azure）」と「Microsoft Security Testing Rules of Engagement」 | 事業者ポリシー | HTML | 2026-11-22 時点（版の表記なし） | 月次 | 2026-12-27 | しない | 参考のみ |
| SRC-POL-GCP | Google Cloud の penetration testing の FAQ と Acceptable Use Policy | 事業者ポリシー | HTML | 2026-11-22 時点（AUP は 2026-10-12 更新） | 月次 | 2026-12-27 | しない | 参考のみ |
| SRC-NPA-R08 | 警察白書 令和 8 年版 第 3 章 第 4 項「ランサムウェアの情勢」 | ガイド | HTML | 令和 8 年版（公開日の記載なし） | 年次 | 2027-12-27 | しない | 条件付き適合 |
| SRC-UP-CBH | Claude-BugHunter（派生元） | ツール | API（JSON） | 8258d29（8258d29726804f5b954a09c625caedc183f7130d。コミット日時 2026-11-21 04:24:40 +0000） | 月次 | 2026-12-27 | する | 参考のみ |
| SRC-UP-ABH | Agentic-Bug-Hunter（旧 claude-bug-bounty。派生元の上流） | ツール | API（JSON） | 82f4512（82f4512ec432765297c36e6b3ef7dc3fe5a58be2）。移転先の URL を正とし、旧 URL を併記（同一リポジトリの移転を 2026-11-22 に確認） | 月次 | 2026-12-27 | する | 参考のみ |
| SRC-COMPROMISED | 既知の侵害版の一覧（本プラグインの compromised.json） | 侵害版リスト | API（JSON） | 5 件の一覧（2026-12-22。持ち主の判定で「使う」となった npm と PyPI の項目だけ） | 月次 | 2027-01-26 | する | 条件付き適合 |

last_reviewed は 2026-11-22（SRC-COMPROMISED は 2026-12-22）、利用条件の確認日（terms_checked）は 2026-12-12。last_checked は SRC-UP-CBH・SRC-UP-ABH が 2026-12-22（点検の報告をメンテナが確かめた日）で、ほかは空。
