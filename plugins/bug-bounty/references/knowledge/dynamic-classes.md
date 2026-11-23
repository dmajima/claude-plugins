# 動的確認のクラス表（dynamic-classes）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [dynamic-classes-details.md](dynamic-classes-details.md)

## このファイルについて

- 正本は同じフォルダの `dynamic-classes.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

- 根拠は 仕様書 v1.2 の 8.4（動的確認のクラス表）・5.2（retest）・付録 F の F-5（理由コード）

## 扱い

- `no_test_strings`: ウェブ健康診断仕様の検査文字列・入力値の例・攻撃の手順・回避の方法は載せない（判定の考え方だけを要約し、原典を参照する）
- `scope_0_1_0`: 0.1.0 の動的確認は、自身・自社の検証環境（local・staging）への GET と HEAD だけで、対話のときだけ行う。本番と顧客の環境には送らない
- `ipa_attack_type`: ipa_attack_type（能動・受動）は IPA の危険度基準の区分（被害者の関与が要るか）で、本表の mode（passive・active。確認の仕方）とは別のもの

## 確認の仕方（mode）

| mode | 意味 |
|---|---|
| passive | 応答の観察。入力値を変えない GET・HEAD で、応答ヘッダ・Cookie・TLS・一覧表示などを見る |
| active | 入力値を GET で送る確認。検証環境だけで行い、本番では行わない（0.2.0 も） |
| static_only | 動的に確かめない。静的確認で閉じ、確度は追跡済み止まり。retest は静的再検査だけで判定する |

```mermaid
flowchart TD
  A["retest の指摘"] --> B{"クラスの mode"}
  B -->|"passive"| C["応答の観察（GET・HEAD。入力値を変えない）"]
  B -->|"active"| D["入力値を GET で送る（検証環境だけ）"]
  B -->|"static_only"| E["静的再検査だけで判定（確度は追跡済み止まり）"]
  C --> F{"共通の前提を満たすか"}
  D --> F
  F -->|"満たす"| G["probe で送信し、修正の前後を比べる"]
  F -->|"満たさない"| H["未実施（理由コード）"]
```

## 共通の前提

- 資産区分が自身・自社であること（顧客の資産は CUSTOMER_DYNAMIC_UNSUPPORTED で止まる）
- 環境区分が local・staging であること（production は PROD_UNSUPPORTED で止まる）
- 対話であること（非対話は NON_INTERACTIVE、判別できないときは MODE_UNDETERMINED）
- 送信は probe だけ（GET・HEAD・fail-closed）。local 以外は承認が計画ダイジェストに束縛され、フックの記録（witness）が要る（無ければ HOOK_NOT_CONFIRMED）
- 公開アドレスの検証環境は所有確認（well-known のトークン）が要る。置けなければ passive だけで、active は未実施（OWNERSHIP_UNVERIFIED）
- 更新系の GET が疑われる経路は、静的レビューで副作用がないと確かめてから送る
- 修正前に同じ確認が陽性になる対照（無ければ NO_POSITIVE_CONTROL）と、安定した基準線（無ければ BASELINE_UNSTABLE）を前提にする。前段に WAF・CDN があるときの非再現は修正の証拠にしない（EDGE_PRESENT）
- 他者のデータらしき応答を検出したら送信を止める（固定文 G。値は記録しない）

## 制約の根拠

- DYN-R-01 健康診断仕様の注意事項（非破壊を前提にしていない）: 健康診断により対象のサイトが停止したり、意図しないデータが登録されたりする可能性があり、停止の影響はインフラを共有する別のサイトにも及び得る。診断の前にインフラの管理者の許可を得るよう求めている（1.3 節の要旨）。本プラグインは副作用の大きい項目を動的に行わない（IPA「ウェブ健康診断仕様」第 1 版 1.3 節を基に作成（AI 要約））
  - 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf
- DYN-R-02 クラウド事業者の侵入テストの方針: DoS・DDoS・フラッディング（ログインや API の要求の大量送信を含む）・他者のデータへのアクセスなどを禁止・制限している。負荷を伴う確認・総当たり・大量送信は、どの版でも行わない
  - 鮮度: 版 2026-11-22 時点（各事業者の頁。版の表記なし）／確認日 2026-11-22／層 月次（35 日）／次回確認の目安 2026-12-27／出典 https://aws.amazon.com/security/penetration-testing/・https://learn.microsoft.com/en-us/azure/security/fundamentals/pen-testing・https://support.google.com/cloud/answer/6262505
- DYN-R-03 国内法令の確認観点（法的助言ではない）: 不正アクセス禁止法 2 条 4 項は、アクセス管理者自身の行為と、その承諾を得た行為を不正アクセス行為から除いている。負荷や停止を招く確認は、刑法の業務妨害の観点からも避ける。資産区分と承諾の記録はこの整理を前提にするが、権限を与えるものではない
  - 鮮度: 版 2026-11-22 時点の条文／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://laws.e-gov.go.jp/law/411AC0000000128・https://laws.e-gov.go.jp/law/140AC0000000045

## 一覧（詳細は dynamic-classes-details.md）

| ID | クラス | mode | メソッド | 健康診断 | env_allowed | 確度の上限 | 観点 |
|---|---|---|---|---|---|---|---|
| DYN-P-HEADERS | 応答ヘッダの観察 | passive | GET・HEAD | — | local・staging | 再現済み | VP-CFG-04・VP-ASW-05・VP-ASW-09 |
| DYN-P-COOKIE | Cookie 属性の観察 | passive | GET・HEAD | K | local・staging | 再現済み | VP-ASW-04・VP-WHC-K |
| DYN-P-TLS | TLS の情報の観察 | passive | HEAD | — | local・staging | 再現済み | VP-TLS-01・VP-TLS-02・VP-TLS-03・VP-TLS-04・VP-IPA20-07 |
| DYN-P-DIRLIST | ディレクトリリスティングの観察（健康診断の E） | passive | GET | E | local・staging | 再現済み | VP-WHC-E・VP-CFG-05・VP-IPA20-13 |
| DYN-A-REDIRECT | GET の開放リダイレクトの確認（健康診断の H） | active | GET | H | local・staging | 再現済み | VP-WHC-H・VP-ST-03 |
| DYN-A-ERROR | エラー表示の確認 | active | GET | — | local・staging | 再現済み | VP-IPA20-05・VP-ASW-01 |
| DYN-A-XSS-REFL | GET の反射型 XSS の確認（健康診断の B） | active | GET | B | local・staging | 再現済み | VP-WHC-B・VP-ASW-05 |
| DYN-A-PATH | GET のパス・トラバーサルの確認（健康診断の G） | active | GET | G | local・staging | 再現済み | VP-WHC-G・VP-ASW-03 |
| DYN-A-SQLI-CMP | GET のパラメータの SQL 注入の比較（健康診断の A） | active | GET | A | local・staging | 再現済み | VP-WHC-A・VP-ASW-01・VP-SQL-01 |
| DYN-A-HDRINJ | GET のヘッダ注入の確認（健康診断の I） | active | GET | I | local・staging | 再現済み | VP-WHC-I・VP-ASW-07 |
| DYN-A-AUTHZ | GET の経路の認可の確認（健康診断の L） | active | GET | L | local・staging | 再現済み | VP-WHC-L・VP-ASW-11・VP-ST-02・VP-INC-FW-07・VP-INC-CF-05 |
| STATIC-CSRF | CSRF（健康診断の C） | static_only | — | C | — | 追跡済み | VP-WHC-C・VP-ASW-06 |
| STATIC-OSCMD | OS コマンド・インジェクション（健康診断の D） | static_only | — | D | — | 追跡済み | VP-WHC-D・VP-ASW-02 |
| STATIC-MAILHDR | メールヘッダ・インジェクション（健康診断の F） | static_only | — | F | — | 追跡済み | VP-WHC-F・VP-ASW-08 |
| STATIC-LOCKOUT | アカウントのロック（健康診断の J の 6 番目） | static_only | — | J | — | 追跡済み | VP-WHC-J・VP-INC-CF-08 |
| STATIC-LOAD | クローラへの耐性・負荷（健康診断の M） | static_only | — | M | — | 追跡済み | VP-WHC-M・VP-INC-JP-06 |
| STATIC-XSS-STORED | 保存型 XSS | static_only | — | B | — | 追跡済み | VP-ASW-05・VP-WHC-B |
| STATIC-SSRF | SSRF | static_only | — | — | — | 追跡済み | VP-ST-01 |
| STATIC-DESER | 信頼できないデータのデシリアライズ | static_only | — | — | — | 追跡済み | VP-INC-FW-04 |
| STATIC-UPLOAD | ファイルのアップロード | static_only | — | — | — | 追跡済み | VP-LATER-05 |
| STATIC-SESSION-REGEN | セッションの再生成と失効 | static_only | — | K | — | 追跡済み | VP-ASW-04・VP-WHC-K |
| STATIC-DEPS | 依存 | static_only | — | — | — | 追跡済み | VP-INC-SC-01・VP-INC-FW-01 |
| STATIC-SECRETS | 秘密情報 | static_only | — | — | — | 追跡済み | VP-INC-CF-06・VP-INC-CF-09・VP-INC-SC-05・VP-INC-SC-12 |
| STATIC-CICD | CI/CD | static_only | — | — | — | 追跡済み | VP-INC-SC-02・VP-INC-SC-03・VP-INC-SC-04・VP-INC-SC-06・VP-INC-SC-12 |
| STATIC-IAC | IaC・コンテナ | static_only | — | — | — | 追跡済み | VP-CFG-01・VP-CFG-02・VP-CFG-03・VP-INC-SC-11 |
