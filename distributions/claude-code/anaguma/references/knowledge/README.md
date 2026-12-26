# knowledge（知識資産）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。
スキルとエージェントの読み方は同じフォルダの CLAUDE.md にあります。

IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 概要

anaguma の診断（静的レビュー・依存の照合・設定監査・修正後の再確認）が根拠にする知識を、版・確認日・出典 URL・次回確認の目安つきで持つフォルダです。

- JSON が正本で、観点表などの Markdown は JSON から作った人向けの写しです（内容は同じ）。300 行を超える写しは索引と群・詳細のファイルに分け、双方を相互にリンクしています
- 攻撃の手順・ペイロード・回避の方法と、検査の手順・入力の例・判定の仕方（ウェブ健康診断仕様の検査文字列を含む）は持ちません。持つのは、コードと設定の兆候・根本原因・修正方針・確かめ方です
- 実行時に外部から更新しません。参照資料の点検（`/anaguma:check-refs`。メンテナがリリースの前など必要なときに実行）は報告するだけで、更新はメンテナがレビューつきのリリースで配ります
- 出典の本文・PDF・Excel・画像・表・コード・API の生の応答は同梱しません。IPA 由来の項目は自作の要約で、資料名・版・節・URL・確認日と「〜を基に作成（AI 要約）」の表示を持ちます
- 出典ごとの利用条件は、持ち主（ユーザー）が 2026-12-12 に確かめました。`sources.json` に根拠の確認（`terms_checked`・`terms_status`・`terms_urls`）と許容する用途（`use`・`use_scope`・`use_conditions`）を分けて記録し、使い方は [maintenance.md](maintenance.md) の「出典の記録の規則」に従います

## ファイル構成

```text
knowledge/
├── CLAUDE.md                    # スキル・エージェント向けの読み方
├── README.md                    # 本ファイル（人向け）
├── maintenance.md               # 鮮度の管理・自動点検の範囲・更新の手順・出典の記録の規則（規則の正本）
├── schema.md                    # JSON の欄の名前と意味（スクリプトが合わせる正本）
├── viewpoints.json              # 観点表（正本）
├── viewpoints-incidents.json    # 観点表の付表: 事案・事案の出典・10 大脅威の関連タグ（正本）
├── viewpoints-seeds.json        # 観点表の付表: seed（正本）
├── viewpoints.md                # 観点表の索引（凡例・群と件数・項目の一覧）
├── viewpoints-asw.md            # 群 ASW の詳細（作り方の 11 種と実施項目）
├── viewpoints-sql.md            # 群 SQL の詳細
├── viewpoints-ipa20-tls.md      # 群 IPA20・TLS の詳細
├── viewpoints-st-later-cfg.md   # 群 ST・LATER・CFG の詳細
├── viewpoints-inc-*.md          # 群 INC の詳細（sc: サプライチェーン、fw-cf: フレームワークと設定・認証情報、jp-ai-ed: 国内の事案・AI・エッジ機器）
├── viewpoints-p3.md             # 群 P3 の詳細（範囲外）
├── viewpoints-incidents.md      # 事案・事案の出典・関連タグ（人向けの写し）
├── viewpoints-seeds.md          # seed（人向けの写し）
├── standards.json               # 基準対応（正本）
├── standards.md
├── compromised.json             # 既知の侵害版の一覧（正本。0.1.0 は npm と PyPI の 5 件）
├── compromised.md               # 扱い・照合の規則・項目を入れるときの手順・一覧
├── compromised-details.md       # 既知の侵害版の項目ごとの詳細
├── dynamic-classes.json         # 動的確認のクラス表（正本）
├── dynamic-classes.md           # 扱い・mode・共通の前提・制約の根拠・一覧
├── dynamic-classes-details.md   # クラスごとの詳細
├── sources.json                 # 出典一覧（正本）
├── sources.md                   # 層と確認間隔・規則・一覧
└── sources-details.md           # 出典ごとの詳細
```

## 資産の一覧と件数（確認日 2026-11-22〔既知の侵害版の一覧とその出典は 2026-12-22〕・出典の利用条件の確認 2026-12-12）

| 資産 | 内容 | 件数 |
|---|---|---|
| viewpoints | 観点（IPA「安全なウェブサイトの作り方」11 種と実施項目、「安全な SQL の呼び出し方」5、20 ヶ条の設定監査に当たる 16 項目、TLS 暗号設定ガイドライン 4、静的の追加 3、後続 6、設定監査 P1 の追加 6、事案由来 46、範囲外 6）。ウェブ健康診断仕様は参考のみで観点にしない | 103 項目（0.1.0 は 60、0.1.x は 17、0.2.0 は 11、対象外 1、範囲外 14） |
| viewpoints-incidents（付表） | 事案 31（調査の 30 件と国内の統計）、事案の出典 49、IPA 10 大脅威 2026 の関連タグ 6 | — |
| viewpoints-seeds（付表） | 言語の seed（`items`）65: python 20・javascript 21・typescript 1・csharp 23（typescript のファイルには javascript の seed も、vue の script には javascript と typescript の seed も当てる）。言語に依存しない seed（`file_items`）35: config 27・secret 8 | 100 seed |
| standards | CWE 59、OWASP Top 10:2025 の 10、ASVS 5.0.0 の章 17、OWASP GenAI LLM Top 10 2026 の 10、IPA 項目の対応表、届出状況の付表 2 の書誌（深刻度の表は持たない） | 96 項目 |
| compromised | 既知の侵害版（持ち主の判定で「使う」となった項目だけ。0.1.0 は照合が当たる npm 2・PyPI 3。名前と版の完全一致と、照会の結果の識別子で照合する。一覧と一致しないことは侵害版が無いことを意味せず、依存の勧告の照会は別に働く） | 5 項目 |
| dynamic-classes | passive 4・active 5・static_only 16 と、制約の根拠 2 | 25 クラス |
| sources | 法令 2・標準 7・ガイド 13・API 6・事業者ポリシー 5・ツール（派生元）2・侵害版リスト 1（自動点検 5〔派生元 2・OSV・GitHub Advisory Database・侵害版の一覧〕。許容する用途は適合 5・条件付き適合 24・参考のみ 6・不採用 1） | 36 出典 |

```mermaid
flowchart LR
  SRC["sources.json（出典の固定の一覧）"] --> VP["viewpoints.json"]
  SRC --> ST["standards.json"]
  SRC --> DC["dynamic-classes.json"]
  SRC --> CM["compromised.json"]
  VP -->|"basis の ID"| ST
  VP -->|"dynamic_class"| DC
  VP -->|"basis.incidents"| VI["viewpoints-incidents.json（事案・出典・関連タグ）"]
  VP -->|"seeds の ID"| VS["viewpoints-seeds.json（seed）"]
  CM -->|"incident"| VI
  VP --> AUD["audit-static・audit-config・audit-deps"]
  VS --> AUD
  DC --> RET["audit-retest"]
  CM --> AUD
  VP --> REP["報告書の診断範囲・参照資料の確認日"]
```

## 鮮度・更新の手順と JSON の欄

スキル・エージェント・スクリプトが従う規則は、次の 2 つの文書が正本です。この README は案内だけで、規則を変えるときは 2 つの文書を直します。

| 知りたいこと | 文書 |
|---|---|
| 層ごとの確認の間隔と期限切れの扱い・参照資料の点検が自動で取得する範囲・メンテナの更新の手順・出典の記録の規則 | [maintenance.md](maintenance.md) |
| 各 JSON の欄の名前と意味・スクリプトの論理名との対応 | [schema.md](schema.md) |

## 版区分の付け方

- 版区分の `0.1.0`・`0.1.x`・`0.2.0` は区分の名前で、プラグインの版の番号ではありません。`0.1.0` は今の版で判定する範囲、`0.1.x` と `0.2.0` は今の版で判定しない範囲を指します（資産の `release` の値と、文の中の同じ綴りのどちらも）
- セキュリティの必須の観点・設定監査 P1・P2・事案由来の対策に当たる観点だけを `0.1.0` にしました。それ以外は `0.1.x`・`0.2.0`・`範囲外` にし、報告書の診断範囲では「対象外（この診断では扱わない）」か、「リポジトリの内容から判定できない項目」になります（スコープは機能の一覧で凍結されているため、追加は後続の版へ送る前提です）
- 例: メールヘッダ・インジェクション（CWE-93）は 0.1.0 の注入系に無いため `0.1.x`、デシリアライズ（CWE-502）・管理・診断用のエンドポイントの公開・リバースプロキシのヘッダの除去も `0.1.x` です。HTTP ヘッダ・インジェクション（CWE-113）は、能動の確認のヘッダ注入に静的の観点を持たせるため `0.1.0` に加え、同じ理由で開放リダイレクトの静的の観点 VP-ST-03 を足しました（回帰も同じ観点で行います）
- LLM Top 10・API Top 10・ASVS V9・V10・ファイルアップロードは `0.2.0`（別枠）です
- 依存の照合は、0.1.0 の lockfile 3 形式（requirements.txt の == で固定した行・package-lock.json の lockfileVersion 2・3・pnpm-lock.yaml）だけです。4 形式目以降（yarn.lock・poetry.lock・uv.lock・NuGet の packages.lock.json・composer.lock など）は 0.1.x で、C# の NuGet の依存は 0.1.0 では「未確認」（OUT_OF_RELEASE_SCOPE の細目: lockfile 形式）になります
- seed の言語は Python・JavaScript/TypeScript（Vue の単一ファイルの script を含む）・C# です

## 出典と帰属

- 方式 2（再構成）: Claude-BugHunter（https://github.com/elementalsouls/Claude-BugHunter 、コミット 8258d29。Sachin Sharma。MIT / CC BY 4.0）の original の hunt-* の「Common Root Causes」節を、日本語で防御用途に書き直して根本原因の欄に使いました（hunt-sqli・hunt-xss・hunt-rce・hunt-ssrf・hunt-idor・hunt-csrf・hunt-auth-bypass）。攻撃の手順・入力値の例・回避の方法は持ち込んでいません。そのため `viewpoints.json`（`notices.attribution`）と、方式 2 の記述を含む群のファイル（viewpoints-asw.md・viewpoints-st-later-cfg.md・viewpoints-inc-sc.md・viewpoints-inc-fw-cf.md の H1 の直下）は MIT AND CC-BY-4.0 の表示を持ちます
- 方式 1（参照。考え方のみ）: community の寄稿（hunt-session・hunt-open-redirect・hunt-source-leak・hunt-k8s・hunt-host-header・hunt-springboot）と、original の hunt-exceptional-conditions・hunt-cloud-misconfig・hunt-llm-ai は、考え方だけを参照しました（community の寄稿の権利処理が未確認のため、方式 1 に限っています）。ここに謝意を記します
- 各項目の `upstream` の欄に、元のパス・節・方式・コミットを記録しています。出典台帳（references/provenance/）への記載と、ライセンス本文（references/licenses/）の同梱はプラグインの別の作業です
- 上流（派生元の出どころ）の Agentic-Bug-Hunter（https://github.com/awarexone/Agentic-Bug-Hunter 、旧 https://github.com/shuvonsec/claude-bug-bounty 、82f4512）からの取り込みはありません（点検の対象としてだけ sources.json に載せています）

## 未確認の事項

| 事項 | 状況 |
|---|---|
| TLS 暗号設定ガイドラインの要求値 | 調査資料に値が無いため持たない。原典のチェックリストで確かめる |
| CWE の名称の一部と URL | 調査資料に名称の無い 19 件は日本語の名称が未確認（CWE-601 は英語の名称を CWE の頁で確認済み）。URL は定義ページの形で組み立てたもの（CWE-601 は頁を確認済み） |
| OWASP Top 10:2025 と ASVS 5.0.0 の対応 | 本プラグインの整理で、OWASP の CWE の対応表・ASVS の要件 ID とは照合していない（CWE-601 と A01:2025 の対応だけは確認済み） |
| 判定・再判定の待ち | MyJVN（再開と配布物の利用条件の確認の後に再判定）・OWASP Top 10:2025 のライセンスの表記の差（本文や翻訳を入れる計画に変わるときだけ解消して再判定） |
| 派生元の点検の URL（GitHub の API） | 応答の形とリリースの有無は未検証 |
| 「出典台帳の last_checked」の指す先 | 点検の日の欄は、本フォルダの sources.json の `last_checked` を指す想定で作った（provenance の出典台帳と取り違えないよう要確認） |
