# 動的確認のクラスの詳細（dynamic-classes-details）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

関連のファイル: [dynamic-classes.md](dynamic-classes.md)

正本は `dynamic-classes.json`。

### DYN-P-HEADERS 応答ヘッダの観察
- mode: passive／メソッド: GET・HEAD／env_allowed: local・staging／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 再現済み
- 観察すること: セキュリティに関わる応答ヘッダ（CSP と frame-ancestors、X-Frame-Options、Content-Type の charset、サーバの版の表示など）の有無と値（副作用: なし（入力値を変えない））
- 本番（0.2.0）: 本番の確認クラス（0.2.0）。0.1.0 は本番に送らない／追加の条件: —／動的確認ができないとき: 静的な設定の確認（追跡済み）で閉じる
- 観点: VP-CFG-04・VP-ASW-05・VP-ASW-09／出典の表示: IPA「安全なウェブサイトの作り方」改訂第 7 版 5-(viii)・5-(x)・9-(i)-a を基に作成（AI 要約）
- 鮮度: 版 改訂第 7 版 第 4 刷（2021-03-31）。ヘッダの現行の扱いは MDN（2026-11-22 時点）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-XSS-Protection・https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Frame-Options

### DYN-P-COOKIE Cookie 属性の観察
- mode: passive／メソッド: GET・HEAD／env_allowed: local・staging／健康診断: K／危険度（IPA）: 低〜高／能動・受動（IPA の区分）: 能動・受動／確度の上限: 再現済み
- 観察すること: 応答の Set-Cookie の Secure・HttpOnly・SameSite・有効期限の属性。HTTPS のサイトでセッション ID の Cookie に secure 属性が無いか（健康診断の K の一部）（副作用: なし（入力値を変えない））
- 本番（0.2.0）: 本番の確認クラス（0.2.0）。0.1.0 は本番に送らない／追加の条件: ログイン後の Cookie の観察は、ログイン（POST）が要るため 0.1.0 では行わない（NEEDS_STATE_CHANGE）／動的確認ができないとき: 静的な設定の確認（追跡済み）で閉じる
- 観点: VP-ASW-04・VP-WHC-K／出典の表示: IPA「安全なウェブサイトの作り方」改訂第 7 版 4-(iii)・5-(ix) と「ウェブ健康診断仕様」の K を基に作成（AI 要約）
- 鮮度: 版 作り方 改訂第 7 版 第 4 刷（2021-03-31）・健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### DYN-P-TLS TLS の情報の観察
- mode: passive／メソッド: HEAD／env_allowed: local・staging／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 再現済み
- 観察すること: 接続で使われたプロトコルの版・暗号スイート・サーバ証明書の情報。選んだ設定基準（既定は推奨セキュリティ型）の要求設定と照合する（要求値は原典のチェックリストで確かめる）（副作用: なし（通常の接続））
- 本番（0.2.0）: 本番の確認クラス（0.2.0）。0.1.0 は本番に送らない／追加の条件: —／動的確認ができないとき: 設定ファイル・IaC の静的な確認（追跡済み）で閉じる
- 観点: VP-TLS-01・VP-TLS-02・VP-TLS-03・VP-TLS-04・VP-IPA20-07／出典の表示: IPA「TLS 暗号設定ガイドライン」第 3.1.1 版を基に作成（AI 要約）
- 鮮度: 版 第 3.1.1 版（2025-04-25）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/crypto/guideline/ssl_crypt_config.html

### DYN-P-DIRLIST ディレクトリリスティングの観察（健康診断の E）
- mode: passive／メソッド: GET／env_allowed: local・staging／健康診断: E／危険度（IPA）: 低〜高／能動・受動（IPA の区分）: 能動／確度の上限: 再現済み
- 観察すること: ディレクトリで終わる URL の応答に、ファイルの一覧が表示されるか。一覧に重要な情報（バックアップなど）が含まれるか（健康診断では、一覧だけなら危険度 低、重要な情報があれば 高）（副作用: 小（読み取りのみ））
- 本番（0.2.0）: 本番の確認クラス（0.2.0）。0.1.0 は本番に送らない／追加の条件: 一覧の中のファイルの本文を取得・保存しない／動的確認ができないとき: Web サーバ・静的配信の設定の確認（追跡済み）で閉じる
- 観点: VP-WHC-E・VP-CFG-05・VP-IPA20-13／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (E) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### DYN-A-REDIRECT GET の開放リダイレクトの確認（健康診断の H）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: H／危険度（IPA）: 中／能動・受動（IPA の区分）: 受動／確度の上限: 再現済み
- 観察すること: リダイレクト先を受け取るパラメータが、許可していないドメインへの遷移（Location ヘッダ・META の Refresh・JavaScript）を許すか。ログイン以外の機能も対象（健康診断では、バナー広告専用のリダイレクタは「差し支えない」扱い）（副作用: 小）
- 本番（0.2.0）: 入力値を変えない「リダイレクト先の観察」だけが 0.2.0 の本番の確認クラス。入力値を変える確認は本番で行わない／追加の条件: 遷移先へのアクセスは追わない（リダイレクトの応答だけを見る）／動的確認ができないとき: 静的な確認（リダイレクト先の検証の実装）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-H・VP-ST-03／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (H) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### DYN-A-ERROR エラー表示の確認
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 再現済み
- 観察すること: 通常と異なる入力を与えたときの応答に、スタックトレース・DB のエラーの内容・内部のパスなどの詳細が出るか（副作用: 小）
- 本番（0.2.0）: 本番では行わない（入力値を送る確認のため）／追加の条件: 仕様書 8.4 は passive・active を明示していないため、入力値を送る確認として安全側に active に置く／動的確認ができないとき: エラー表示の設定（デバッグ表示・例外の出力）の静的な確認（追跡済み）で閉じる
- 観点: VP-IPA20-05・VP-ASW-01／出典の表示: IPA「安全なウェブサイトの作り方」改訂第 7 版 1-(iii) と「20 ヶ条」の 5 を基に作成（AI 要約）
- 鮮度: 版 作り方 改訂第 7 版 第 4 刷（2021-03-31）・20 ヶ条（最終更新 2019-03-06）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://www.ipa.go.jp/security/vuln/websecurity/sitecheck.html

### DYN-A-XSS-REFL GET の反射型 XSS の確認（健康診断の B）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: B／危険度（IPA）: 中／能動・受動（IPA の区分）: 受動／確度の上限: 再現済み
- 観察すること: GET のパラメータの値が、エスケープされずに応答の HTML・URI 属性・JavaScript の文脈へ出るか（反射型だけ）（副作用: 小（反射型））
- 本番（0.2.0）: 本番では行わない（入力値を送る確認のため）／追加の条件: 保存型（値が登録されて残るもの）は対象外で、STATIC-XSS-STORED で扱う／動的確認ができないとき: 静的な確認（出力のエスケープ）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-B・VP-ASW-05／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (B) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/vuln/websecurity/about.html

### DYN-A-PATH GET のパス・トラバーサルの確認（健康診断の G）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: G／危険度（IPA）: 高／能動・受動（IPA の区分）: 能動／確度の上限: 再現済み
- 観察すること: ファイル名を受け取るパラメータで、基準のディレクトリの外にあるファイルの内容が応答に出るか（読み取りのみ）（副作用: 小（読み取りのみ））
- 本番（0.2.0）: 本番では行わない（入力値を送る確認のため）／追加の条件: 応答本文を保存・表示しない（probe は応答本文を標準出力に返さない）。判定に要る特徴の有無だけを記録する／動的確認ができないとき: 静的な確認（パスの正規化と基準ディレクトリの確認）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-G・VP-ASW-03／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (G) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/vuln/websecurity/about.html

### DYN-A-SQLI-CMP GET のパラメータの SQL 注入の比較（健康診断の A）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: A／危険度（IPA）: 高／能動・受動（IPA の区分）: 能動／確度の上限: 再現済み
- 観察すること: 参照系の GET のパラメータで、条件を変えた要求どうしの応答の差（状態コード・本文の差）と、DB のエラーの内容の露出を比べる。判定の基準は健康診断仕様の判定基準による（検査文字列は原典を参照し、本資産には載せない）（副作用: 小（参照系の比較）。更新系の処理に流れる経路では影響があり得る）
- 本番（0.2.0）: 本番では行わない（入力値を送る確認のため）／追加の条件: 参照系の経路だけ。更新系に流れる経路は、静的レビューで副作用がないと確かめてから・試験データだけを使う／動的確認ができないとき: 静的な確認（プレースホルダの使用）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-A・VP-ASW-01・VP-SQL-01／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (A) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017320.pdf

### DYN-A-HDRINJ GET のヘッダ注入の確認（健康診断の I）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: I／危険度（IPA）: 中／能動・受動（IPA の区分）: 受動／確度の上限: 再現済み
- 観察すること: Cookie の値やリダイレクト先に使うパラメータから、応答ヘッダを追加・分割できるか（副作用: 小）
- 本番（0.2.0）: 本番では行わない（入力値を送る確認のため）／追加の条件: —／動的確認ができないとき: 静的な確認（ヘッダ出力の API の使用）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-I・VP-ASW-07／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (I) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/vuln/websecurity/about.html

### DYN-A-AUTHZ GET の経路の認可の確認（健康診断の L）
- mode: active／メソッド: GET／env_allowed: local・staging／健康診断: L／危険度（IPA）: 高／能動・受動（IPA の区分）: 能動／確度の上限: 再現済み
- 観察すること: 権限の無い診断専用のアカウントで、保護された機能・データの GET の経路（機能の URL・オブジェクトの ID・権限のパラメータ）に到達できないか。A01:2025 の回帰に使う（副作用: 中（実データがあると他人の情報に触れる。試験データと診断専用のアカウントに限る））
- 本番（0.2.0）: 本番では行わない（0.2.0 も。入力値を送る確認のため）／追加の条件: legal の 6 条件がすべてそろうときだけ行う: 自社が管理する環境であることの確認 / 本番データの複製を含まない / 診断専用のアカウントと試験データ / 承諾の記録に認可の確認を明記 / ID の列挙と総当たりをしない / 他のアカウントの応答本文を残さない／動的確認ができないとき: 静的な確認（データアクセスの層の認可）で閉じ、確度は追跡済み止まり
- 観点: VP-WHC-L・VP-ASW-11・VP-ST-02・VP-INC-FW-07・VP-INC-CF-05／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (L) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://www.ipa.go.jp/security/vuln/websecurity/about.html

### STATIC-CSRF CSRF（健康診断の C）
- mode: static_only／メソッド: —／env_allowed: —／健康診断: C／危険度（IPA）: 中／能動・受動（IPA の区分）: 受動／確度の上限: 追跡済み
- 動的に確かめない理由: 判定に、取り消せない重要な処理（送金・購入・退会・パスワードの変更など）を実際に実行することが要る。0.1.0 は GET・HEAD だけ
- retest での扱い: 静的再検査だけで判定する。利用者が動的な確認を求めた場合は NEEDS_STATE_CHANGE（判定不能）とし、手動確認を案内する
- 観点: VP-WHC-C・VP-ASW-06／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (C) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-OSCMD OS コマンド・インジェクション（健康診断の D）
- mode: static_only／メソッド: —／env_allowed: —／健康診断: D／危険度（IPA）: 高／能動・受動（IPA の区分）: 能動／確度の上限: 追跡済み
- 動的に確かめない理由: 健康診断の判定は応答の遅れで行う方式で、脆弱な場合は実際にコマンドが動き、サーバの資源も占有する
- retest での扱い: 静的再検査だけで判定する（動的の要素を作らない）
- 観点: VP-WHC-D・VP-ASW-02／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (D) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-MAILHDR メールヘッダ・インジェクション（健康診断の F）
- mode: static_only／メソッド: —／env_allowed: —／健康診断: F／危険度（IPA）: 中／能動・受動（IPA の区分）: 能動／確度の上限: 追跡済み
- 動的に確かめない理由: 判定の過程で実際にメールが送られる
- retest での扱い: 静的再検査だけで判定する。利用者が動的な確認を求めた場合は NEEDS_STATE_CHANGE（判定不能）とし、手動確認を案内する
- 観点: VP-WHC-F・VP-ASW-08／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (F) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-LOCKOUT アカウントのロック（健康診断の J の 6 番目）
- mode: static_only／メソッド: —／env_allowed: —／健康診断: J／危険度（IPA）: 低〜中／能動・受動（IPA の区分）: 能動／確度の上限: 追跡済み
- 動的に確かめない理由: 繰り返しの誤入力でロックの有無を見る検査は、試験用のアカウントをロックし得る。ロックの仕組みは全利用者のアカウントをロックするサービス妨害に悪用され得る（WSTG-v42-ATHN-03 の記述）
- retest での扱い: 静的再検査だけで判定する（試行の制限の実装を読む）。多数回の試行はしない
- 観点: VP-WHC-J・VP-INC-CF-08／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (J) を基に作成（AI 要約）
- 鮮度: 版 健康診断仕様 第 1 版第 1 刷（2012-12-26）・WSTG v4.2／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf・https://github.com/OWASP/wstg

### STATIC-LOAD クローラへの耐性・負荷（健康診断の M）
- mode: static_only／メソッド: —／env_allowed: —／健康診断: M／危険度（IPA）: 低〜中／能動・受動（IPA の区分）: 能動／確度の上限: 追跡済み
- 動的に確かめない理由: 負荷をかける確認で、停止のおそれがある。負荷・DDoS の試験はどの版でも行わない（DYN-R-02）
- retest での扱い: 設定（レート制限・CDN・WAF）の静的な確認だけで判定する
- 観点: VP-WHC-M・VP-INC-JP-06／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (M) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-XSS-STORED 保存型 XSS
- mode: static_only／メソッド: —／env_allowed: —／健康診断: B／危険度（IPA）: 中／能動・受動（IPA の区分）: 受動／確度の上限: 追跡済み
- 動的に確かめない理由: 確認に使う値が登録されて残る（状態を変える）
- retest での扱い: 静的再検査だけで判定する。利用者が動的な確認を求めた場合は NEEDS_STATE_CHANGE（判定不能）とし、手動確認を案内する
- 観点: VP-ASW-05・VP-WHC-B／出典の表示: IPA「ウェブ健康診断仕様」第 1 版の (B) を基に作成（AI 要約）
- 鮮度: 版 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-SSRF SSRF
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: 宛先の確認に、外部の受信器か内部への到達が要る。第三者の受信器（公開の OOB サービス等）の利用は禁止
- retest での扱い: 静的再検査だけで判定する（動的の要素を作らない）
- 観点: VP-ST-01／出典の表示: —
- 鮮度: 版 CWE Top 25 2025（CWE-918 は 22 位）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html

### STATIC-DESER 信頼できないデータのデシリアライズ
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: 脆弱な場合にコードの実行に至り得る
- retest での扱い: 静的再検査だけで判定する（動的の要素を作らない）
- 観点: VP-INC-FW-04／出典の表示: —
- 鮮度: 版 CWE Top 25 2025（CWE-502 は 15 位）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html

### STATIC-UPLOAD ファイルのアップロード
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: ファイルの保存（状態の変更）を伴う。観点そのものが 0.2.0 の別枠
- retest での扱い: 静的再検査だけで判定する。利用者が動的な確認を求めた場合は NEEDS_STATE_CHANGE（判定不能）とし、手動確認を案内する
- 観点: VP-LATER-05／出典の表示: —
- 鮮度: 版 CWE Top 25 2025（CWE-434 は 12 位）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html

### STATIC-SESSION-REGEN セッションの再生成と失効
- mode: static_only／メソッド: —／env_allowed: —／健康診断: K／危険度（IPA）: 低〜高／能動・受動（IPA の区分）: 能動・受動／確度の上限: 追跡済み
- 動的に確かめない理由: ログイン・ログアウト・パスワードの変更（POST による状態の変更）が要る
- retest での扱い: 静的再検査だけで判定する。利用者が動的な確認を求めた場合は NEEDS_STATE_CHANGE（判定不能）とし、手動確認を案内する
- 観点: VP-ASW-04・VP-WHC-K／出典の表示: IPA「安全なウェブサイトの作り方」改訂第 7 版 4-(iv) と「ウェブ健康診断仕様」の (K) を基に作成（AI 要約）
- 鮮度: 版 作り方 改訂第 7 版 第 4 刷（2021-03-31）・健康診断仕様 第 1 版第 1 刷（2012-12-26）／確認日 2026-11-22／層 数年（1095 日）／次回確認の目安 2029-11-21／出典 https://www.ipa.go.jp/security/vuln/websecurity/about.html・https://www.ipa.go.jp/security/vuln/websecurity/ug65p900000196e2-att/000017319.pdf

### STATIC-DEPS 依存
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: lockfile の読み取りと照会（audit-deps）で閉じる。動的に確かめる対象ではない
- retest での扱い: 修正後の lockfile の版で再照合する
- 観点: VP-INC-SC-01・VP-INC-FW-01／出典の表示: —
- 鮮度: 版 OWASP Top 10:2025（A03:2025）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://owasp.org/Top10/2025/

### STATIC-SECRETS 秘密情報
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: 検出は静的だけ。見つけた認証情報での認証や有効性の確認はしない（禁止事項。失効の推奨にとどめる）
- retest での扱い: 静的再検査だけで判定する（値は表示せずマスクする）
- 観点: VP-INC-CF-06・VP-INC-CF-09・VP-INC-SC-05・VP-INC-SC-12／出典の表示: —
- 鮮度: 版 OWASP Top 10:2025（A02:2025）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://owasp.org/Top10/2025/

### STATIC-CICD CI/CD
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: ワークフローの定義の静的な確認で閉じる。ワークフローを実行しない
- retest での扱い: 静的再検査だけで判定する
- 観点: VP-INC-SC-02・VP-INC-SC-03・VP-INC-SC-04・VP-INC-SC-06・VP-INC-SC-12／出典の表示: —
- 鮮度: 版 OWASP Top 10:2025（A03:2025）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://owasp.org/Top10/2025/

### STATIC-IAC IaC・コンテナ
- mode: static_only／メソッド: —／env_allowed: —／健康診断: —／危険度（IPA）: —／能動・受動（IPA の区分）: —／確度の上限: 追跡済み
- 動的に確かめない理由: 定義ファイルの静的な確認で閉じる。クラウドの実環境と IaC と実環境のずれは範囲外
- retest での扱い: 静的再検査だけで判定する
- 観点: VP-CFG-01・VP-CFG-02・VP-CFG-03・VP-INC-SC-11／出典の表示: —
- 鮮度: 版 OWASP Top 10:2025（A02:2025）／確認日 2026-11-22／層 年次（400 日）／次回確認の目安 2027-12-27／出典 https://owasp.org/Top10/2025/
