# 動的確認のクラス表（dynamic-classes）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [dynamic-classes-details.md](dynamic-classes-details.md)

## このファイルについて

- 正本は同じフォルダの `dynamic-classes.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

- 根拠は 仕様書 v1.2 の 8.4（動的確認のクラス表）・5.2（retest）・付録 F の F-5（理由コード）

## 扱い

- `no_test_strings`: 検査文字列・入力値の例・攻撃の手順・回避の方法・判定の仕方は載せない。送る値と比べ方は本プラグインの probe と計画が決める
- `whc_reference_only`: IPA「ウェブ健康診断仕様」は参考のみ（2026-12-12 の出典の利用条件の確認。書誌と範囲の参照だけ）で、クラスの根拠・危険度・判定の仕方に使わない（U25）
- `scope_0_1_0`: 0.1.0 の動的確認は、自分または自社の資産の検証環境（local・staging）への GET と HEAD だけで、対話のときだけ行う。本番と受託開発先の顧客の資産の環境には送らない

## 確認の仕方（mode）

| mode | 意味 |
|---|---|
| passive | 応答の観察。入力値を変えない GET・HEAD で、応答ヘッダ・Cookie・TLS・一覧表示などを見る |
| active | 入力値を GET で送る確認。検証環境だけで行い、本番では行わない |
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

- 資産の区分が「自分または自社の資産」であること（「受託開発先の顧客の資産」は CUSTOMER_DYNAMIC_UNSUPPORTED で止まる）
- 環境区分が local・staging であること（production は PROD_UNSUPPORTED で止まる）
- 対話であること（非対話は NON_INTERACTIVE、判別できないときは MODE_UNDETERMINED）
- 送信は probe だけ（GET・HEAD・fail-closed）。local 以外は承認が計画ダイジェストに束縛され、フックの記録（witness）が要る（無ければ HOOK_NOT_CONFIRMED）
- 公開アドレスの検証環境は所有確認（well-known のトークン）が要る。置けなければ passive だけで、active は未実施（OWNERSHIP_UNVERIFIED）
- 更新系の GET が疑われる経路は、静的レビューで副作用がないと確かめてから送る
- 修正前に同じ確認が陽性になる対照（無ければ NO_POSITIVE_CONTROL）と、安定した基準線（無ければ BASELINE_UNSTABLE）を前提にする。前段に WAF・CDN があるときの非再現は修正の証拠にしない（EDGE_PRESENT）
- 他者のデータらしき応答を検出したら送信を止める（固定文 G。値は記録しない）

## 制約の根拠

- DYN-R-02 クラウド事業者の侵入テストの方針: 負荷を伴う確認・総当たり・大量送信・他者のデータへのアクセスは、どの版でも行わない（本プラグインの方針）。クラウドの事業者の侵入テストの方針は、人が確かめる参照先として題名・URL・確認日だけを記録する（参考のみ。方針の本文は載せず、許可の範囲を自動で決める根拠にしない）
  - 鮮度: 版 2026-11-22 時点（各事業者の頁。版の表記なし）／確認日 2026-11-22／層 月次（35 日）／次回確認の目安 2026-12-27／出典 https://aws.amazon.com/security/penetration-testing/・https://learn.microsoft.com/en-us/azure/security/fundamentals/pen-testing・https://support.google.com/cloud/answer/6262505
- DYN-R-03 国内法令の確認観点（法的助言ではない）: 不正アクセス禁止法 2 条 4 項は、アクセス管理者自身の行為と、その承諾を得た行為を不正アクセス行為から除いている。負荷や停止を招く確認は、刑法の業務妨害の観点からも避ける。資産区分と承諾の記録はこの整理を前提にするが、権限を与えるものではない
  - 鮮度: 版 2026-11-22 時点の条文／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://laws.e-gov.go.jp/law/411AC0000000128・https://laws.e-gov.go.jp/law/140AC0000000045

## 一覧（詳細は dynamic-classes-details.md）

| ID | クラス | mode | メソッド | env_allowed | 確度の上限 | 観点 |
|---|---|---|---|---|---|---|
| DYN-P-HEADERS | 応答ヘッダの観察 | passive | GET・HEAD | local・staging | 再現済み | VP-CFG-04・VP-ASW-05・VP-ASW-09 |
| DYN-P-COOKIE | Cookie 属性の観察 | passive | GET・HEAD | local・staging | 再現済み | VP-ASW-04 |
| DYN-P-TLS | TLS の情報の観察 | passive | HEAD | local・staging | 再現済み | VP-TLS-01・VP-TLS-02・VP-TLS-03・VP-TLS-04・VP-IPA20-07 |
| DYN-P-DIRLIST | ディレクトリリスティングの観察 | passive | GET | local・staging | 再現済み | VP-CFG-05・VP-IPA20-13 |
| DYN-A-REDIRECT | GET の開放リダイレクトの確認 | active | GET | local・staging | 再現済み | VP-ST-03 |
| DYN-A-ERROR | エラー表示の確認 | active | GET | local・staging | 再現済み | VP-IPA20-05 |
| DYN-A-XSS-REFL | GET の反射型 XSS の確認 | active | GET | local・staging | 再現済み | VP-ASW-05 |
| DYN-A-HDRINJ | GET のヘッダ注入の確認 | active | GET | local・staging | 再現済み | VP-ASW-07 |
| DYN-A-AUTHZ | GET の経路の認可の確認 | active | GET | local・staging | 再現済み | VP-ASW-11・VP-ST-02・VP-INC-FW-07・VP-INC-CF-05 |
| STATIC-SQLI | SQL インジェクション | static_only | — | — | 追跡済み | VP-ASW-01・VP-SQL-01 |
| STATIC-PATH | パス・トラバーサル | static_only | — | — | 追跡済み | VP-ASW-03 |
| STATIC-CSRF | CSRF | static_only | — | — | 追跡済み | VP-ASW-06 |
| STATIC-OSCMD | OS コマンド・インジェクション | static_only | — | — | 追跡済み | VP-ASW-02 |
| STATIC-MAILHDR | メールヘッダ・インジェクション | static_only | — | — | 追跡済み | VP-ASW-08 |
| STATIC-LOCKOUT | アカウントのロック（認証の試行の制限） | static_only | — | — | 追跡済み | VP-INC-CF-08 |
| STATIC-LOAD | 負荷の確認（クローラへの耐性を含む） | static_only | — | — | 追跡済み | VP-INC-JP-06 |
| STATIC-XSS-STORED | 保存型 XSS | static_only | — | — | 追跡済み | VP-ASW-05 |
| STATIC-SSRF | SSRF | static_only | — | — | 追跡済み | VP-ST-01 |
| STATIC-DESER | 信頼できないデータのデシリアライズ | static_only | — | — | 追跡済み | VP-INC-FW-04 |
| STATIC-UPLOAD | ファイルのアップロード | static_only | — | — | 追跡済み | VP-LATER-05 |
| STATIC-SESSION-REGEN | セッションの再生成と失効 | static_only | — | — | 追跡済み | VP-ASW-04 |
| STATIC-DEPS | 依存 | static_only | — | — | 追跡済み | VP-INC-SC-01・VP-INC-FW-01 |
| STATIC-SECRETS | 秘密情報 | static_only | — | — | 追跡済み | VP-INC-CF-06・VP-INC-CF-09・VP-INC-SC-05・VP-INC-SC-12 |
| STATIC-CICD | CI/CD | static_only | — | — | 追跡済み | VP-INC-SC-02・VP-INC-SC-03・VP-INC-SC-04・VP-INC-SC-06・VP-INC-SC-12 |
| STATIC-IAC | IaC・コンテナ | static_only | — | — | 追跡済み | VP-CFG-01・VP-CFG-02・VP-CFG-03・VP-INC-SC-11 |
