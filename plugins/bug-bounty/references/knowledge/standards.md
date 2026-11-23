# 基準対応（standards）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

## このファイルについて

- 正本は同じフォルダの `standards.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 扱い

- `no_copy`: 各基準は ID・名称・URL・本プラグインの短い説明だけを持つ。本文・定義文は複製しない（OWASP 系は CC BY-SA 4.0 と理解しており、継承の条件が本プラグインの MIT と衝突し得るため）
- `mapping`: IPA 項目・観点（viewpoints.json の VP-）との対応付けは本プラグインの整理で、各基準の公式の対応表ではない。OWASP Top 10:2025 が公表する CWE の対応（248 CWE）とは照合していない（未確認）。ただし CWE-601 と A01:2025 の対応は 2026-11-23 に OWASP の頁で確認した
- `names`: CWE の日本語の名称は調査資料の要約による。調査資料に名称の無い CWE は name_ja を null とし、説明に本資産での使い方だけを書く（定義は CWE のページで確認する）
- `cwe_url`: CWE の url は定義ページの決まった形（https://cwe.mitre.org/data/definitions/<番号>.html）で組み立てたもので、個別には開いて確かめていない（未確認。CWE-601 の頁は 2026-11-23 に確認した）
- `priority`: 優先度は軸にしない。IPA の 10 大脅威の順位や、届出の深刻度・健康診断の危険度を、そのまま指摘の重大度として扱わない（重大度は references/severity の決定表）

## 基準の版

| ID | 基準 | 版 | URL | 注記 |
|---|---|---|---|---|
| CWE | CWE（Common Weakness Enumeration） | CWE Top 25 2025（2025-12-11 公表）。CWE 本体の版は未確認 | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html | Top 25 は CVE レコード 39,080 件に基づく。2026 年の KEV の追加で 2 位の CWE-287 は Top 25（2025）に入っていないため、Top 25 だけを基準にしない（事案の調査） |
| OWASP-TOP10 | OWASP Top 10:2025 | 2025（確定版） | https://owasp.org/Top10/2025/ | 各カテゴリの個別の頁の URL は未確認のため、url は Top 10:2025 の頁を指す |
| ASVS | OWASP ASVS 5.0.0 | 5.0.0（2025-05-30） | https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en | 本資産は章（V1〜V17）の単位だけを持つ。要件 ID の単位の対応は未確認 |
| OWASP-LLM | OWASP GenAI LLM Top 10 2026 | 2026（2026-08-04） | https://github.com/GenAI-Security-Project/GenAI-LLM-Top10 | LLM 機能の観点は 0.2.0 の別枠。0.1.0 では照合に使わない |

## CWE

| ID | 名称 | 説明（本プラグインの整理） | Top 25（2025） | IPA 項目 | 観点 |
|---|---|---|---|---|---|
| CWE-79 | XSS（クロスサイト・スクリプティング） | 出力の文脈に合ったエスケープの欠落で、利用者のブラウザでスクリプトが動く弱点 | 1 | IPA-ASW-5・IPA-WHC-B・届出: クロスサイト・スクリプティング（中） | VP-ASW-05・VP-WHC-B |
| CWE-89 | SQL 注入 | 外部入力が SQL 文の構文に入り込む弱点 | 2 | IPA-ASW-1・IPA-SQL・IPA-WHC-A・届出: SQL インジェクション（高） | VP-ASW-01・VP-SQL-01・VP-SQL-02・VP-SQL-03・VP-SQL-04・VP-WHC-A |
| CWE-352 | CSRF（クロスサイト・リクエスト・フォージェリ） | 正規の利用者からの要求かを確かめず、外部から強制された状態の変更を受け付ける弱点 | 3 | IPA-ASW-6・IPA-WHC-C・届出: クロスサイト・リクエスト・フォージェリ（中） | VP-ASW-06・VP-WHC-C |
| CWE-862 | 認可の欠如 | 保護すべき操作・データで認可の確認そのものが無い弱点 | 4 | IPA-ASW-11-(ii)・IPA-WHC-L | VP-ASW-11・VP-ST-02・VP-INC-CF-05 |
| CWE-787 | 範囲外書き込み | メモリ安全性の弱点。0.1.0 の静的レビューの対象外（報告書に明記する） | 5 | IPA-ASW-10 | VP-ASW-10 |
| CWE-22 | パストラバーサル | 外部入力のパスで、基準のディレクトリの外のファイルに触れられる弱点 | 6 | IPA-ASW-3・IPA-WHC-G・届出: パス名パラメータの未チェック（高）・ディレクトリ・トラバーサル（高） | VP-ASW-03・VP-WHC-G |
| CWE-416 | 解放後使用（解放済みメモリの使用） | メモリ安全性の弱点。0.1.0 の静的レビューの対象外。依存（言語処理系など）の脆弱性としては依存照合で扱う | 7 | IPA-ASW-10 | VP-ASW-10・VP-INC-FW-06 |
| CWE-125 | 範囲外読み取り（境界外読み取り） | メモリ安全性の弱点。0.1.0 の静的レビューの対象外 | 8 | IPA-ASW-10 | VP-ASW-10 |
| CWE-78 | OS コマンド注入 | 外部入力が OS のコマンドの構文に入り込む弱点 | 9 | IPA-ASW-2・IPA-WHC-D・届出: OS コマンド・インジェクション（中。健康診断では危険度 高） | VP-ASW-02・VP-WHC-D・VP-INC-SC-03・VP-INC-FW-06 |
| CWE-94 | コード注入 | 外部入力がコードとして評価・実行される弱点 | 10 | — | VP-INC-SC-03・VP-INC-AI-04 |
| CWE-120 | 古典的バッファオーバーフロー | メモリ安全性の弱点。0.1.0 の静的レビューの対象外 | 11 | IPA-ASW-10 | VP-ASW-10 |
| CWE-434 | 危険なファイルのアップロード | ファイルの種類・内容・保存先を確かめずにアップロードを受け付ける弱点。観点は 0.2.0 の別枠 | 12 | — | VP-LATER-05 |
| CWE-476 | NULL ポインタ参照 | メモリ安全性に関わる弱点。0.1.0 の静的レビューの対象外 | 13 | — | VP-ASW-10 |
| CWE-121 | スタックバッファオーバーフロー | メモリ安全性の弱点。0.1.0 の静的レビューの対象外 | 14 | IPA-ASW-10 | VP-ASW-10 |
| CWE-502 | 信頼できないデータのデシリアライズ | 信頼できない入力を、型を限らずにオブジェクトへ戻す弱点 | 15 | — | VP-INC-FW-04・VP-INC-FW-05 |
| CWE-122 | ヒープバッファオーバーフロー（ヒープベースのバッファオーバーフロー） | メモリ安全性の弱点。0.1.0 の静的レビューの対象外 | 16 | IPA-ASW-10 | VP-ASW-10 |
| CWE-863 | 不正確な認可 | 認可の確認はあるが、判定の仕方（入口だけ・再構成した値など）が誤っている弱点 | 17 | IPA-ASW-11-(ii) | VP-ASW-11・VP-INC-FW-02 |
| CWE-20 | 不適切な入力検証（不適切な入力確認） | 入力の形式・範囲を確かめない弱点の総称 | 18 | — | — |
| CWE-284 | 不適切なアクセス制御 | アクセス制御の不備の総称 | 19 | IPA-ASW-11 | VP-ASW-11 |
| CWE-200 | 機微情報の露出 | 公開してはならない情報（診断用のダンプ・内部の情報など）を外部へ出す弱点 | 20 | — | VP-INC-CF-04 |
| CWE-306 | 重要機能の認証欠如 | 管理・実行などの重要な機能を認証なしで呼べる弱点 | 21 | IPA-ASW-11-(i) | VP-INC-AI-04・VP-INC-ED-04 |
| CWE-918 | SSRF | サーバ側の取得処理が、利用者の指定した宛先（内部の宛先を含む）へ要求を送る弱点 | 22 | — | VP-ST-01 |
| CWE-77 | コマンド注入 | 外部入力がコマンドの構文に入り込む弱点（OS コマンドに限らない） | 23 | IPA-ASW-2 | VP-ASW-02 |
| CWE-639 | 利用者が制御するキーによる認可回避 | 要求の ID を変えるだけで他人のオブジェクトに触れられる弱点（IDOR） | 24 | IPA-ASW-11-(ii)・IPA-WHC-L | VP-ST-02 |
| CWE-770 | 無制限のリソース割り当て | 資源の量を制限しない弱点。DDoS は本来 CWE の対象外で、参考として対応付ける | 25 | — | VP-INC-JP-06 |
| CWE-506 | 埋め込まれた悪性コード | 配布物に悪性のコードが埋め込まれた状態。サプライチェーンの事案の大半が当たり、Top 25 には入らない | — | — | VP-INC-SC-01・VP-INC-SC-06・VP-INC-SC-11・VP-INC-SC-13・VP-INC-AI-03・VP-INC-AI-05 |
| CWE-287 | 不適切な認証 | 利用者が名乗る主体であることを正しく確かめない弱点。2026 年の KEV の追加で 2 位 | — | IPA-ASW-11（作り方の対応表） | VP-ASW-11 |
| CWE-288 | 代替経路による認証迂回 | 主な認証とは別の経路（ローカル認証・別方式）が残り、認証や MFA を迂回できる弱点 | — | — | VP-INC-ED-03 |
| CWE-308 | 単一要素認証 | パスワードだけの認証に頼る弱点。設定監査（MFA）で扱う | — | — | VP-INC-CF-01・VP-INC-JP-01・VP-INC-JP-05・VP-INC-ED-03 |
| CWE-494 | 完全性検証のないコードのダウンロード | 取得した更新やコードの署名を確かめずに使う弱点 | — | — | VP-INC-SC-10 |
| CWE-829 | 信頼できない制御圏からの機能の取り込み | 管理の及ばない取得先（可変のタグ・第三者の CDN など）のコードをそのまま取り込む弱点 | — | — | VP-INC-SC-02・VP-INC-SC-07・VP-INC-SC-09 |
| CWE-1357 | 信頼性の不十分な部品への依存 | 存在・出所を確かめていない部品に依存する弱点 | — | — | VP-INC-SC-08 |
| CWE-256 | パスワードの平文保存 | パスワードを平文や可逆な形で保存する弱点 | — | IPA-ASW-2.5 | VP-INC-CF-07 |
| CWE-307 | 認証試行の制限不足 | 認証の試行の回数・速さを制限しない弱点 | — | IPA-WHC-J | VP-INC-CF-08 |
| CWE-444 | HTTP の解釈の不一致 | 前段と後段で HTTP の要求の解釈が食い違う弱点 | — | — | VP-INC-FW-03 |
| CWE-1289 | 入力の不適切な正規化 | 判定に使う値を正規化せずに比べる弱点 | — | — | VP-INC-FW-02 |
| CWE-285 | 不適切な認可 | 認可の判定が不適切な弱点の総称 | — | IPA-ASW-11-(ii) | VP-ASW-11・VP-INC-FW-02 |
| CWE-755 | 例外条件の処理の誤り | 例外・異常時の処理を誤る弱点。A10:2025 と対応する（全体は 0.1.x） | — | — | VP-LATER-06 |
| CWE-824 | 未初期化ポインタ | メモリ安全性に関わる弱点。0.1.0 の静的レビューの対象外 | — | — | VP-INC-FW-06 |
| CWE-1325 | メモリ割り当ての制御不足 | メモリ安全性に関わる弱点。0.1.0 の静的レビューの対象外 | — | — | VP-INC-FW-06 |
| CWE-113 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「HTTP ヘッダ・インジェクション」に対応付けられている | — | IPA-ASW-7・IPA-WHC-I・届出: HTTP レスポンス分割（中） | VP-ASW-07・VP-WHC-I |
| CWE-93 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「メールヘッダ・インジェクション」に対応付けられている | — | IPA-ASW-8・IPA-WHC-F | VP-ASW-08・VP-WHC-F |
| CWE-119 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「バッファオーバーフロー」に対応付けられている。メモリ安全性の弱点で、0.1.0 の静的レビューの対象外 | — | IPA-ASW-10 | VP-ASW-10 |
| CWE-264 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表（CWE 1.5 / 2.8 基準）で「アクセス制御や認可制御の欠落」に対応付けられている。現行の CWE での扱いは未確認で、本資産は現行の対応の候補として CWE-862・863・639 を併記する（本資産の整理） | — | IPA-ASW-11 | VP-ASW-11 |
| CWE-330 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「セッション管理の不備」に対応付けられている 4 つの CWE の 1 つ（推測困難なセッション ID の観点） | — | IPA-ASW-4 | VP-ASW-04 |
| CWE-522 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「セッション管理の不備」に対応付けられている 4 つの CWE の 1 つ。事案の調査では、長期の資格情報・トークンの保護の不足（C-SC-05・C-CF-02・C-CF-09）にも対応付けている | — | IPA-ASW-4 | VP-ASW-04・VP-INC-SC-05・VP-INC-CF-02・VP-INC-CF-09 |
| CWE-614 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「セッション管理の不備」に対応付けられている 4 つの CWE の 1 つ（Cookie の secure 属性の観点） | — | IPA-ASW-4・IPA-WHC-K | VP-ASW-04・VP-WHC-K |
| CWE-384 | 未確認（調査資料に名称の記載なし） | 作り方の CWE 対応表で「セッション管理の不備」に対応付けられている 4 つの CWE の 1 つ（ログイン後のセッションの開始の観点） | — | IPA-ASW-4・IPA-WHC-K | VP-ASW-04・VP-WHC-K |
| CWE-345 | 未確認（調査資料に名称の記載なし） | 事案の調査で、Actions のキャッシュの汚染と OIDC の発行権限の分離（C-SC-04）に対応付けている（筆者の分類） | — | — | VP-INC-SC-04 |
| CWE-532 | 未確認（調査資料に名称の記載なし） | 事案の調査で、ワークフローのログ・ログファイルへの秘密情報の出力（C-SC-12・C-CF-06）に対応付けている | — | — | VP-INC-SC-12・VP-INC-CF-06 |
| CWE-250 | 未確認（調査資料に名称の記載なし） | 事案の調査で、連携アプリ・エージェントに与えた過大な権限（C-CF-03・C-AI-02）に対応付けている（筆者の分類） | — | — | VP-INC-CF-03・VP-INC-AI-02 |
| CWE-312 | 未確認（調査資料に名称の記載なし） | 事案の調査で、業務データへの秘密情報の平文の記録（C-CF-06）に対応付けている（筆者の分類） | — | — | VP-INC-CF-06 |
| CWE-521 | 未確認（調査資料に名称の記載なし） | 事案の調査で、管理者のパスワードの強度・使い回し（C-JP-02）に対応付けている（筆者の分類） | — | IPA-ASW-2.5 | VP-INC-JP-02 |
| CWE-778 | 未確認（調査資料に名称の記載なし） | 事案の調査で、ログ・監視の適用範囲の欠落（C-JP-04）に対応付けている | — | IPA-20-06・IPA-20-14 | VP-INC-JP-04 |
| CWE-74 | 未確認（調査資料に名称の記載なし） | 事案の調査で、間接プロンプトインジェクション（AI-01。NVD の付与）に対応付けている。0.2.0 の別枠 | — | — | VP-INC-AI-01・VP-INC-AI-07 |
| CWE-669 | 未確認（調査資料に名称の記載なし） | 事案の調査で、URL のパラメータで受け取った接続先へ資格情報を送る欠陥（AI-04。NVD の付与）に対応付けている。0.2.0 の別枠 | — | — | VP-INC-AI-06 |
| CWE-613 | 未確認（調査資料に名称の記載なし） | 事案の調査で、セキュリティ更新の後もセッションが有効なまま残る問題（C-ED-02）に対応付けている | — | IPA-ASW-4 | VP-INC-ED-02 |
| CWE-44 | 未確認（調査資料に名称の記載なし） | 事案の調査で、アプリケーションサーバのパスの同値性の欠陥（FW-03。GHSA・KEV の付与）に対応付けている | — | — | VP-INC-FW-05 |
| CWE-601 | URL Redirection to Untrusted Site（英語の名称。日本語の名称は未確認。旧名・別名に Open Redirect） | 外部入力で決めたリダイレクト先へ、検証なしに別のサイトへ遷移させる弱点（開放リダイレクト）。OWASP Top 10:2025 の A01 の対応 CWE の一覧と、CWE の頁の Memberships（1436）で A01:2025 に属する（2026-11-23 に確認） | — | IPA-WHC-H | VP-ST-03・VP-WHC-H |

## OWASP Top 10:2025

| ID | 名称 | 説明（本プラグインの整理） | — | IPA 項目 | 観点 |
|---|---|---|---|---|---|
| A01:2025 | Broken Access Control | 認可の欠落・不備。本資産では認可の観点のほか、CSRF とパス・トラバーサル、開放リダイレクト（CWE-601 は A01 の対応 CWE の一覧にある。2026-11-23 に確認）も対応付けている（本資産の整理） | — | IPA-ASW-11・IPA-ASW-6・IPA-ASW-3・IPA-WHC-L | VP-ASW-11・VP-ASW-06・VP-ASW-03・VP-ST-02・VP-ST-03・VP-WHC-H・VP-INC-FW-02・VP-INC-FW-07・VP-INC-CF-03・VP-INC-CF-05・VP-INC-AI-02・VP-INC-AI-06 |
| A02:2025 | Security Misconfiguration | 設定の不備。仕様書 8.2 は設定監査 P1 の ③（IaC・コンテナ）と ④（Web サーバと TLS）をここへ対応付けている | — | IPA-20・IPA-TLS・IPA-ASW-9・IPA-WHC-E | VP-CFG-01・VP-CFG-02・VP-CFG-03・VP-CFG-04・VP-CFG-05・VP-ASW-09・VP-TLS-01・VP-TLS-02・VP-TLS-03・VP-TLS-04・VP-INC-FW-03・VP-INC-FW-05・VP-INC-CF-04・VP-INC-CF-06・VP-INC-SC-12・VP-INC-JP-03・VP-INC-JP-06 |
| A03:2025 | Software Supply Chain Failures | 依存・CI/CD・配布物の失敗。仕様書 8.2 は設定監査 P1 の ②（CI/CD）をここへ対応付けている | — | IPA-ASW-10-(ii)・IPA-20-04・IPA-20-09 | VP-INC-SC-01・VP-INC-SC-02・VP-INC-SC-03・VP-INC-SC-04・VP-INC-SC-05・VP-INC-SC-06・VP-INC-SC-07・VP-INC-SC-08・VP-INC-SC-09・VP-INC-SC-13・VP-INC-FW-01・VP-INC-FW-06・VP-INC-AI-03・VP-INC-ED-01・VP-CFG-06 |
| A04:2025 | Cryptographic Failures | 暗号の失敗。本資産ではパスワードの保存方式を対応付けている（TLS の設定は仕様書 8.2 に従い A02 へ） | — | IPA-ASW-2.5 | VP-INC-CF-07 |
| A05:2025 | Injection | 注入。SQL・OS コマンド・XSS・HTTP ヘッダ・メールヘッダと、ワークフローの式の展開を対応付けている（本資産の整理） | — | IPA-ASW-1・IPA-ASW-2・IPA-ASW-5・IPA-ASW-7・IPA-ASW-8・IPA-SQL | VP-ASW-01・VP-ASW-02・VP-ASW-05・VP-ASW-07・VP-ASW-08・VP-SQL-01・VP-INC-SC-03・VP-INC-AI-01・VP-INC-AI-07 |
| A06:2025 | Insecure Design | 設計の不備。0.1.0 で主に扱う観点は少ない（発行経路の信頼境界・LLM の権限の分離は事案の調査の対応付け） | — | — | VP-INC-AI-01 |
| A07:2025 | Authentication Failures | 認証の失敗。認証・セッション・MFA・試行の制限を対応付けている | — | IPA-ASW-4・IPA-ASW-11-(i)・IPA-WHC-J・IPA-WHC-K | VP-ASW-04・VP-ASW-11・VP-INC-SC-05・VP-INC-CF-01・VP-INC-CF-02・VP-INC-CF-08・VP-INC-CF-09・VP-INC-JP-01・VP-INC-JP-02・VP-INC-JP-05・VP-INC-ED-02・VP-INC-ED-03・VP-INC-AI-04 |
| A08:2025 | Software or Data Integrity Failures | ソフトウェアやデータの完全性の失敗。配布物と更新の検証・キャッシュの汚染・デシリアライズを対応付けている | — | — | VP-INC-SC-04・VP-INC-SC-09・VP-INC-SC-10・VP-INC-SC-11・VP-INC-SC-13・VP-INC-FW-04・VP-INC-AI-05・VP-CFG-06 |
| A09:2025 | Security Logging and Alerting Failures | ログと警告の失敗（2025-12-13 に「Logging & Alerting Failures」から改名）。ログの保全と監視を対応付けている | — | IPA-20-06・IPA-20-14 | VP-INC-JP-04・VP-INC-CF-08・VP-IPA20-06・VP-IPA20-14 |
| A10:2025 | Mishandling of Exceptional Conditions | 例外条件の誤った扱い。全体は 0.1.x。エラー表示は設定監査 P1 で扱う（仕様書 8.2） | — | IPA-ASW-1-(iii)・IPA-20-05 | VP-LATER-06・VP-IPA20-05 |

## ASVS 5.0.0（章）

| ID | 名称 | 説明（本プラグインの整理） | — | IPA 項目 | 観点 |
|---|---|---|---|---|---|
| ASVS-V1 | Encoding and Sanitization | 出力のエンコードと無害化（章名に基づく本資産の対応付け） | — | IPA-ASW-1・IPA-ASW-2・IPA-ASW-5・IPA-ASW-7・IPA-ASW-8 | VP-ASW-01・VP-ASW-02・VP-ASW-05・VP-ASW-07・VP-ASW-08 |
| ASVS-V2 | Validation and Business Logic | 入力の検証と業務の規則（章名に基づく） | — | — | VP-SQL-03 |
| ASVS-V3 | Web Frontend Security | ブラウザ側の防御（章名に基づく） | — | IPA-ASW-5・IPA-ASW-9 | VP-ASW-05・VP-ASW-09・VP-CFG-04 |
| ASVS-V4 | API and Web Service | API と Web サービス（章名に基づく）。API の観点は 0.2.0 の別枠 | — | — | VP-LATER-02 |
| ASVS-V5 | File Handling | ファイルの扱い（章名に基づく） | — | IPA-ASW-3 | VP-ASW-03・VP-LATER-05 |
| ASVS-V6 | Authentication | 認証。仕様書 8.2 が 0.1.0 の「セッションと認証の基本」の根拠に挙げる章 | — | IPA-ASW-11-(i)・IPA-ASW-2.5 | VP-ASW-11・VP-INC-CF-07・VP-INC-CF-08 |
| ASVS-V7 | Session Management | セッション管理。仕様書 8.2 が 0.1.0 の「セッションと認証の基本」の根拠に挙げる章 | — | IPA-ASW-4 | VP-ASW-04 |
| ASVS-V8 | Authorization | 認可（章名に基づく） | — | IPA-ASW-11-(ii) | VP-ASW-11・VP-ST-02・VP-INC-FW-02 |
| ASVS-V9 | Self-contained Tokens | 自己完結型のトークン。0.2.0 の別枠（仕様書 8.2） | — | — | VP-LATER-03 |
| ASVS-V10 | OAuth and OIDC | OAuth と OIDC。0.2.0 の別枠（仕様書 8.2） | — | — | VP-LATER-04 |
| ASVS-V11 | Cryptography | 暗号（章名に基づく）。0.1.0 の観点との対応付けは無い | — | — | — |
| ASVS-V12 | Secure Communication | 安全な通信。仕様書 8.2 は設定監査 P1 の ④（Web サーバと TLS）をここへ対応付けている | — | IPA-TLS・IPA-20-07 | VP-TLS-01・VP-TLS-02・VP-TLS-03・VP-TLS-04・VP-IPA20-07・VP-CFG-04・VP-CFG-05 |
| ASVS-V13 | Configuration | 構成。仕様書 8.2 は設定監査 P1 の ③（IaC・コンテナ）をここへ対応付けている | — | IPA-20 | VP-CFG-01・VP-CFG-02・VP-CFG-03・VP-INC-SC-11 |
| ASVS-V14 | Data Protection | データの保護（章名に基づく）。0.1.0 の観点との対応付けは無い | — | — | — |
| ASVS-V15 | Secure Coding and Architecture | 安全なコーディングとアーキテクチャ（章名に基づく）。0.1.0 の観点との対応付けは無い | — | — | — |
| ASVS-V16 | Security Logging and Error Handling | ログとエラーの扱い（章名に基づく） | — | IPA-ASW-1-(iii)・IPA-20-05・IPA-20-06・IPA-20-14 | VP-IPA20-05・VP-IPA20-06・VP-IPA20-14・VP-INC-JP-04 |
| ASVS-V17 | WebRTC | WebRTC（章名に基づく）。0.1.0 の観点との対応付けは無い | — | — | — |

## OWASP GenAI LLM Top 10 2026（0.2.0 の別枠）

| ID | 名称 | 説明（本プラグインの整理） | — | IPA 項目 | 観点 |
|---|---|---|---|---|---|
| LLM01:2026 | Prompt Injection | 0.2.0 の別枠。事案の調査は間接プロンプトインジェクションの事案（AI-01）をここへ対応付けている | — | — | VP-INC-AI-01・VP-LATER-01 |
| LLM02:2026 | Sensitive Information Disclosure | 0.2.0 の別枠。事案の調査は AI-01 をここにも対応付けている | — | — | VP-INC-AI-01・VP-LATER-01 |
| LLM03:2026 | Excessive Agency | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM04:2026 | Supply Chain | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM05:2026 | Data and Model Poisoning | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM06:2026 | Unbounded Consumption | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM07:2026 | Misinformation | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM08:2026 | Hidden Context Exposure | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM09:2026 | Vector and Embedding Weaknesses | 0.2.0 の別枠 | — | — | VP-LATER-01 |
| LLM10:2026 | Improper Output Handling | 0.2.0 の別枠 | — | — | VP-LATER-01 |

## KEV の追加の多い CWE（調査で集計した年ごとの件数。上位の値だけ）

| CWE | 件数 |
|---|---|
| CWE-787 | 2025: 11 件 |
| CWE-22 | 2024: 9 件・2025: 13 件・2026（11-20 まで）: 14 件 |
| CWE-416 | 2024: 10 件・2025: 11 件 |
| CWE-78 | 2024: 14 件・2025: 18 件・2026（11-20 まで）: 18 件 |
| CWE-94 | 2026（11-20 まで）: 21 件 |
| CWE-502 | 2024: 11 件・2025: 15 件・2026（11-20 まで）: 15 件 |
| CWE-306 | 2026（11-20 まで）: 13 件 |
| CWE-918 | 2026（11-20 まで）: 11 件 |
| CWE-287 | 2024: 9 件・2026（11-20 まで）: 19 件 |

## IPA 項目の対応表（作り方・健康診断・届出の分類・CWE）

対応付けは調査者による初期案。CWE は作り方の CWE 対応表（CWE Version 1.5 / 2.8 基準）のもので、現行の CWE で確かめ直す。IPA「安全なウェブサイトの作り方」改訂第 7 版（巻末の CWE 対応表）・「ウェブ健康診断仕様」・「届出状況［2026 年第 3 四半期］」の付表 2 を基に作成（AI 要約）

| 作り方 第 7 版 | 健康診断 | 届出の分類（付表 2） | CWE（作り方の表） | 注記 |
|---|---|---|---|---|
| 1 SQL インジェクション | A | SQL インジェクション（高） | CWE-89 | — |
| 2 OS コマンド・インジェクション | D | OS コマンド・インジェクション（中） | CWE-78 | — |
| 3 パス名パラメータの未チェック／ディレクトリ・トラバーサル | G | パス名パラメータの未チェック（高）・ディレクトリ・トラバーサル（高） | CWE-22 | — |
| 4 セッション管理の不備 | K | セッション管理の不備（高） | CWE-330・CWE-522・CWE-614・CWE-384 | — |
| 5 クロスサイト・スクリプティング | B | クロスサイト・スクリプティング（中） | CWE-79 | — |
| 6 CSRF | C | クロスサイト・リクエスト・フォージェリ（中） | CWE-352 | — |
| 7 HTTP ヘッダ・インジェクション | I | HTTP レスポンス分割（中） | CWE-113 | — |
| 8 メールヘッダ・インジェクション | F | メールの第三者中継（低） | CWE-93 | — |
| 9 クリックジャッキング | — | — | — | 作り方の対応表で CWE の直接の対応なし |
| 10 バッファオーバーフロー | — | — | CWE-119 | ソフトウェア製品の付表 1 に「バッファのチェックの不備」 |
| 11 アクセス制御や認可制御の欠落 | J・L（健康診断仕様は第 6 版の 1.9 を参照。第 7 版の 1.11 に読み替える） | — | CWE-264・CWE-287 | 修正完了の内訳に「認証に関する不備」 |
| — | E ディレクトリ・リスティング | — | — | 関連: ファイルの誤った公開 |
| — | H 意図しないリダイレクト | リダイレクタの不適切な利用（中） | — | — |
| — | M クローラへの耐性 | — | — | — |

## 届出のウェブサイトの脆弱性の分類（付表 2）の深刻度

国内の届出との対応付けに使う補助の尺度で、指摘の重大度ではない（重大度は references/severity の決定表）。OS コマンド・インジェクションは付表 2 で中、健康診断仕様で高と、資料ごとに尺度が違う。IPA「ソフトウェア等の脆弱性関連情報に関する届出状況［2026 年第 3 四半期］」付表 2 を基に作成（AI 要約）

| 深刻度 | 脆弱性の種類 |
|---|---|
| 高 | ファイルの誤った公開・パス名パラメータの未チェック・ディレクトリ・トラバーサル・セッション管理の不備・SQL インジェクション・DNS 情報の設定不備 |
| 中 | オープンプロキシ・クロスサイト・スクリプティング・クロスサイト・リクエスト・フォージェリ・HTTP レスポンス分割・セキュリティ設定の不適切な変更・リダイレクタの不適切な利用・フィルタリングの回避・OS コマンド・インジェクション |
| 低 | メールの第三者中継・HTTPS の不適切な利用・価格等の改ざん |

## 鮮度

| 対象 | 版 | 層 | 次回確認の目安 | 出典 URL |
|---|---|---|---|---|
| CWE（Common Weakness Enumeration） の各項目（CWE-601 を除く 58 件） | CWE Top 25 2025（2025-12-11 公表）。CWE 本体の版は未確認 | 年次 | 2027-12-27 | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html |
| CWE-601 | CWE 5.0（2026-10-28 改訂。CWE-601 の頁の最終更新 2026-10-28）。CWE Top 25 2025（2025-12-11 公表）に順位なし | 年次 | 2027-12-28 | https://cwe.mitre.org/data/definitions/601.html・https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html・https://top10.owasp.org/2025/A01_2025-Broken_Access_Control |
| OWASP Top 10:2025 の各項目（10 件） | 2025（確定版） | 年次 | 2027-12-27 | https://owasp.org/Top10/2025/ |
| OWASP ASVS 5.0.0 の各項目（17 件） | 5.0.0（2025-05-30） | 年次 | 2027-12-27 | https://github.com/OWASP/ASVS/releases |
| OWASP GenAI LLM Top 10 2026 の各項目（10 件） | 2026（2026-08-04） | 年次 | 2027-12-27 | https://github.com/GenAI-Security-Project/GenAI-LLM-Top10 |
| IPA 項目の対応表（作り方・健康診断・届出の分類・CWE） | 改訂第 7 版 第 4 刷（2021-03-31。本文は 2015 年の内容）・第 1 版第 1 刷（2012-12-26）・2026 年第 3 四半期（公開 2026-10-22） | 年次 | 2027-12-27 | https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/reports/vuln/software/2026q3.html |
| 届出のウェブサイトの脆弱性の分類（付表 2）の深刻度 | 2026 年第 3 四半期（公開 2026-10-22） | 年次 | 2027-12-27 | https://www.ipa.go.jp/security/reports/vuln/software/2026q3.html |

確認日（last_reviewed）は CWE-601 が 2026-11-23、ほかはすべて 2026-11-22。url は ID の定義ページ（CWE）または基準の頁。
