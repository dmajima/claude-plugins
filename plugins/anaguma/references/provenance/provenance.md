# 出典台帳（provenance）

上流（派生元）から引き継いだ内容の記録を人が読む版。機械が読む正本は `provenance.json` で、食い違えば JSON が正。指摘台帳（診断の指摘の記録）とは別のものである。上流の更新は自動で取得しない。台帳の変更は、メンテナのレビューつきのコミットだけで行う。

## 1. 上流

| ID | 名称 | URL | コミット | 作成者と著作権表示 | ライセンス |
|---|---|---|---|---|---|
| UP-CBH | Claude-BugHunter | https://github.com/elementalsouls/Claude-BugHunter | 8258d29 | Sachin Sharma / Claude-BugHunter（Copyright (c) 2026 Sachin Sharma） | コード MIT・文書 CC BY 4.0。文書によって MIT とだけ書くものがあるため、引き継ぐ文書は MIT AND CC-BY-4.0 で表示する |
| UP-ABH | Agentic-Bug-Hunter（旧 claude-bug-bounty） | https://github.com/awarexone/Agentic-Bug-Hunter（旧 https://github.com/shuvonsec/claude-bug-bounty。同じリポジトリの移転を 2026-11-22 に確認） | 82f4512 | Claude Bug Bounty Hunter Contributors（Copyright (c) 2026 Claude Bug Bounty Hunter Contributors） | MIT |

- UP-ABH は、Claude-BugHunter の vendored（スキル 8 本・コマンド 12 本）の出どころ。vendored のファイルには Claude-BugHunter の追記が混ざるため、vendored を素材にしたファイルには両方の表示を付ける
- 取り込み方: 方式 1 = 参照（考え方だけを自分の言葉で書く。表示の義務なし）/ 方式 2 = 再構成（文言や構成を参照して書き直す。表示が必須）/ 方式 3 = 複製・翻訳（分類 A・B だけ。表示が必須）。community 由来は方式 1 だけ
- 分類: A = 防御目的にほぼそのまま転用できる / B = 自社資産向けに作り直せば使える / C = 持ち込まない（台帳の行にしない）

## 2. 台帳の行

上流の素材のパスはどれも UP-CBH（コミット 8258d29）の中のもの。節・ハッシュ・URL・改変の内容は `provenance.json` の `entries`。

| ID | ファイル | 方式 | 分類 | 上流の素材 | 作り手 |
|---|---|---|---|---|---|
| PV-001 | `references/verify/gate.md` | 2 | A | skills/triage-validation（vendored）・commands/validate.md（vendored）・skills/hunt-llm-ai の False-Positive Gate | 実装担当（AI） |
| PV-002 | `references/safety/nondestructive.md` | 2 | A・B | skills/bb-methodology の PART 4（vendored）・skills/triage-validation（vendored）・skills/hunt-dispatch の step 0・skills/recon-scope-triage・skills/mid-engagement-ir-detection・skills/redteam-mindset のデータ最小化 | 実装担当（AI） |
| PV-003 | `references/evidence/report-structure.md` | 2 | A・B | skills/redteam-report-template・skills/report-writing（vendored）・skills/triage-validation の撤回（vendored） | 実装担当（AI） |
| PV-004 | `references/evidence/masking.md` | 2 | A | skills/evidence-hygiene・skills/redteam-mindset のデータ最小化 | 実装担当（AI） |
| PV-005 | `references/severity/confidence.md` | 2 | A | skills/osint-methodology の 2 章（確度） | 実装担当（AI） |
| PV-006 | `references/safety/scope-rules.md` | 1 | A | commands/scope.md（vendored）・skills/hunt-dispatch の subagent scope inheritance | 実装担当（AI） |
| PV-007 | `references/safety/verb-denylist.json` | 3 | A | skills/hunt-dispatch の subagent scope inheritance の拒否リスト（15 語） | 実装担当（AI） |
| PV-008 | `references/knowledge/viewpoints-asw.md` | 2 | B | hunt-* の 6 素材（7 項目） | 知識資産の担当（AI） |
| PV-009 | `references/knowledge/viewpoints-inc-fw-cf.md` | 2 | B | hunt-* の 3 素材（3 項目） | 知識資産の担当（AI） |
| PV-010 | `references/knowledge/viewpoints-inc-sc.md` | 2 | B | hunt-rce の Common Root Causes（1 項目） | 知識資産の担当（AI） |
| PV-011 | `references/knowledge/viewpoints-st-later-cfg.md` | 2 | B | hunt-* の 6 素材（6 項目） | 知識資産の担当（AI） |
| PV-012 | `references/knowledge/viewpoints.json` | 2 | B | hunt-* の 16 素材（20 項目。2.1 の項目ごとの行） | 知識資産の担当（AI） |
| PV-013 | `agents/finding-verifier.md` | 2 | A | PV-001 と同じ素材（gate.md の言い換えの再掲。Q1〜Q7 の表・重大度の前の 5 問・よくある誤検知の原因・判定の規則） | 実装担当（AI） |

- SPDX 式はどの行も MIT AND CC-BY-4.0。MIT の行は `references/licenses/` の MIT の本文を、CC BY の行は作成者・ライセンスの URI・元の URL とコミット・改変の旨の 4 つを持つ
- PV-013 はエージェントの定義（frontmatter で始まる）なので、表示を frontmatter の後の H1 の直下に置く（`display.kind` は `frontmatter_h1_two_lines`。4 章）。素材の節の一覧とハッシュは PV-001 の行の写しで、上流の原文から新たに取り込んでいない。食い違えば gate.md が正
- 分類 C のファイルの中の A の節（hunt-dispatch・redteam-mindset・osint-methodology）は、その節だけを素材にした。ファイルの残り（C）は持ち込んでいない
- PV-007 の JSON の表示は最上位の `attribution`、PV-012 は `notices.attribution`。どちらの鍵かは `provenance.json` の各行の `display.key`
- PV-008〜PV-012 は、`knowledge/` の中で表示を持つファイルを探し、`viewpoints.json` の `upstream` 欄と、各ファイルが見出し（`### VP-…`）として載せる項目から作った（作成の時点の構成）。`knowledge/` のファイルの構成か `upstream` 欄が変わったら作り直す

### 2.1 観点表の項目ごとの行（`provenance.json` の `items`）

`viewpoints.json` の各項目の `upstream` 欄を 1 行ずつ台帳に載せた（方式 2 が 10 行、方式 1 が 10 行）。どの行も素材は UP-CBH（コミット 8258d29。Sachin Sharma / Claude-BugHunter。MIT / CC BY 4.0）の original か community の hunt-*。元の URL（コミットつき）・素材の節のハッシュ・その項目が現れるファイルは JSON の各行にある。

| 行 | 方式 | 項目 | 素材（節） | 改変 |
|---|---|---|---|---|
| PI-001〜PI-010 | 2 | VP-ASW-01・02・03・05・06・11、VP-ST-01・02、VP-INC-SC-08、VP-INC-FW-04 | hunt-sqli・hunt-rce（4 項目）・hunt-xss・hunt-csrf・hunt-auth-bypass・hunt-ssrf・hunt-idor（Common Root Causes） | 日本語化・防御用途への再構成。元の節の根本原因を根本原因の欄に書き直した。攻撃の手順・入力値の例・回避の方法は持ち込まない |
| PI-011〜PI-020 | 1 | VP-ASW-04・VP-ST-03・VP-IPA20-05・VP-LATER-06・VP-CFG-01〜03・VP-INC-FW-03・VP-INC-CF-04・VP-INC-AI-01 | community の hunt-session・hunt-open-redirect・hunt-source-leak・hunt-k8s・hunt-host-header・hunt-springboot と、original の hunt-exceptional-conditions・hunt-cloud-misconfig・hunt-llm-ai（考え方） | 考え方の参照だけ（community は権利処理が未確認のため方式 1 に限る） |

- 方式 2 の行の表示は、`viewpoints.json` の `notices.attribution` と、項目を含む群のファイル（PV-008〜PV-011）の H1 の直下の 2 行が持つ。方式 1 の行は表示の義務がなく、台帳の記録と謝辞で示す

## 3. ライセンスの同梱

| ファイル | 形 | 内容 |
|---|---|---|
| `references/licenses/claude-bughunter-MIT.txt` | 逐語 | UP-CBH の LICENSE と SHA-256 が一致 |
| `references/licenses/claude-bug-bounty-MIT.txt` | 逐語 | UP-ABH の LICENSE と SHA-256 が一致 |
| `references/licenses/CC-BY-4.0.txt` | URI だけ | 上流の LICENSE-CONTENT（396 行）は references 配下の 1 ファイルの行数の上限（300 行を超えたら分割が必須）に収まらないため、規則（行数が上限に収まらなければ URI のみとし、台帳に理由）に従い名称と URI だけを置いた。本文の写しのハッシュは `provenance.json` の `licenses` |

- プラグイン直下の LICENSE（本プラグイン自身の MIT）は編集しない。NOTICE は作らない

## 4. 表示の規則と照合

| 種類 | 表示 |
|---|---|
| Markdown（方式 2・3） | H1 の直下の 2 行。2 行目は「出典: 」で始まり、上流の名前・コミット・著作権者・ライセンスを書く。3 行目は「改変: 」で始まり、改変の旨・「SPDX: 」と SPDX 式・ライセンス本文の所在（references/licenses/）を書く。台帳の `display.kind` は `h1_two_lines` |
| Markdown（frontmatter で始まるもの。エージェントの定義など。方式 2・3） | frontmatter の閉じの「---」の後の、空行を除いた最初の行を H1 とし、その直下の 2 行（形は上と同じ）。台帳の `display.kind` は `frontmatter_h1_two_lines` |
| JSON（方式 2・3） | 最上位の `attribution` か `notices.attribution`（どちらかは台帳の行の `display.key`）の `source`（「出典: 」で始まる）・`modification`（「改変: 」で始まる）・`spdx` |
| スクリプト | 冒頭のコメントに Copyright 行を逐語で書く（0.1.0 ではコードの取り込みは無い） |
| 方式 1 | 表示の義務なし。台帳の行と README の謝辞で示す |

vendored を素材にしたファイルの 2 行（PV-001〜003・PV-013 と同じ文）:

- 出典: Agentic-Bug-Hunter（旧 claude-bug-bounty）82f4512（Claude Bug Bounty Hunter Contributors。MIT）、Claude-BugHunter 8258d29（Sachin Sharma。MIT / CC BY 4.0）。
- 改変: 日本語化・防御用途への再構成。SPDX: MIT AND CC-BY-4.0。ライセンス本文はプラグイン直下の references/licenses/。

照合の規則（決定論の検査の拠り所）:

1. `entries` の各 `file` があり、`display` の種類どおりの表示がある。Markdown は H1 の直下の 1 行目（`h1_two_lines` ではファイルの 2 行目）、JSON は `source` に、行の `upstreams` のコミット（短い形）と著作権者の名前がある
2. 逆向き: 2 行目が「出典: 」・3 行目が「改変: 」で始まる Markdown と、frontmatter の後の H1 の直下の 2 行が「出典: 」「改変: 」で始まる Markdown と、`source` が「出典: 」で始まる `attribution` か `notices.attribution` を持つ JSON には、`entries` の行がある
3. 方式 2・3 の行の `display` は `none` でない。`class` に C が無い。方式 3 の行の `class` は A・B だけ。`origin` が community の素材は方式 1 だけ
4. `licenses` の逐語の 2 本は、`sha256` と `upstream_sha256` が一致する。`license_texts` のファイルがある
5. 上流の URL は移転先を正とし、旧 URL を `former_urls` に持つ

## 5. 分類 C の n-gram ハッシュ一覧（`classc-ngrams.sha256`）

分類 C の内容を配布物に持ち込んでいないことを確かめるためのハッシュの一覧。平文は持たない。一覧が空か欠けていれば、検査は失敗にする（fail-closed）。

| 項目 | 規則 |
|---|---|
| 素材 | UP-CBH の写しの、分類 C のスキル 17 本（配下の .md・.txt）とコマンド 6 本（名前は 8 章）。B のスキル（hunt-*）の中の C の節（2 段目の見出しに Step-by-Step・Payload・Bypass・Autonomous Testing・Disclosed Report Citations・Prompt Injection・Exfiltration・Smuggling・Technique・The play・「Attack —」・「Stage 」を含む節と、その下の節）。README の Authorization と Sponsors の節 |
| 除く節 | C のファイルの中の A・B の節（osint-methodology の 2〜4 章と 9.6、hunt-dispatch の step 0 と subagent scope inheritance、redteam-mindset のデータ最小化と Mindset correction #2、bugcrowd-reporting の 7.2、bug-bounty の静的分析の 5 節）。.py とフォントの本体は素材にしない |
| 正規化 | Unicode の NFKC → URL（`http://`・`https://`・`www.` で始まり、空白・引用符・括弧などの前までの部分）を区切りに置き換える → casefold → 半角の英数字の連続（`[a-z0-9]+`）をトークンにする。ほかの文字はすべて区切り。URL を除くのは、公開の出典の URL を引用しただけで一致にしないため |
| n-gram | 8 トークンの連続を空白 1 つで連結し、UTF-8 の SHA-256（小文字の 16 進） |
| 除く n-gram | 英字 2 文字以上のトークンが 4 つ未満のもの。許可の集合（写しの C 以外の .md・.txt と、ライセンスの本文 3 つ）に現れるもの |
| 間引き | 連続する 16 個の n-gram の窓ごとに、ハッシュの先頭 16 桁の値が最小のもの（同じ値なら右）を選ぶ。除いた n-gram は選ばない。このため 23 トークン以上の連続の一致は必ず見つかり、それより短い一致は見つからないことがある |
| ファイルの形 | 先頭の「#」の行は注記。ほかの行は、SHA-256（小文字の 16 進 64 桁）を半角空白 1 つで区切って 1 行に複数（最大 64 個）並べる（references 配下の行数の上限に収めるため）。全体で辞書順 |

- 照合の規則: 一覧は、注記の行を除いて各行を半角空白で分けて読み、ハッシュの集合にする。配布物の各テキストファイルを同じ正規化とトークン化で 8 トークンの n-gram にし、すべての n-gram のハッシュを集合と照合する（照合する側は間引かない）。一致は 0 件であること。翻訳した内容は見つけられない
- 現在の件数は 15,995（生成 2026-11-23）。上流を取り込み直したときは作り直し、`provenance.json` の `hash_lists` を改める。生成の道具は開発時の作業で、配布物に含めない

## 6. 検査文字列のハッシュ一覧（`ipa-teststrings.sha256`）

IPA「ウェブ健康診断仕様」の検査文字列を配布物に引用していないことを確かめるためのハッシュの一覧。検査文字列そのものはプラグインの中に置かない。

- 現状は **生成済み（21 件、2026-11-23）**。原典は第 1 版第 1 刷（2012-12-26 発行）の PDF（788,734 バイト、SHA-256 `1ac46b6f60458a988ddec61a81031ef49623fcf1207a4a66fbe561b89f278f18`）。13 の診断項目の表の検出パターンの欄から、検査文字列を位置の指定で写した。各文字列が、2 つの独立の抽出（pypdf と PDFium）を同じ規則で正規化したものの部分文字列であることを確かめ、描画したページと目で突き合わせた。検査文字列を推測や生成で埋めない
- 除外の記録（2 件）: 記号 1 文字の文字列 1 件（一般の文に現れ、照合が常に一致する）と、例示用に予約されたドメインの URL 1 件（一般の文書の例示に現れ、引用でなくても一致する。生成時の配布物には 0 箇所）。比較の基準を示すプレースホルダ 2 件は、検査文字列ではないため選ばなかった
- 足したもの（4 件）: プレースホルダ（診断の対象ごとに値が替わる部分）を含む欄の文字列は、欄の文字列に加えて、プレースホルダを除いた固定の部分も 1 件とした（値を埋めた形や一部だけの引用も見つけるため）。2 つの検出パターンで同じ文字列は 1 件にまとめた
- 含まれる関係: 短い文字列がほかの文字列に完全に含まれる組が 7 組ある。短いものはどれも 6 文字以上で一般の文に現れないため残し、長いものも欄の文字列の記録として残した
- 写しの限界: 2 件は原典の符号化どおり ASCII でないダッシュ（U+2013）を含み、ASCII のハイフンで打ち直した形とは一致しない（変種をモデルで作らない）。全角の英字は NFKC で半角になるので、どちらの形でも一致する
- 生成時の自己照合: 配布物のテキストファイル 456 本で一致 0 件（2026-11-23）。照合の道具が見逃さないことは、空白・改行・全角を混ぜた 4 件を入れた試験用のファイルで確かめた

| 項目 | 規則 |
|---|---|
| 写し方 | 原典（第 1 版第 1 刷、2012-12-26）から検査文字列を逐語で写す。モデルに作らせない。写した平文はプラグインの中に置かない |
| 正規化 | Unicode の NFKC で正規化し、空白（改行・タブ・全角の空白を含む Unicode の空白の文字。Python の `str.isspace` が真の文字）を NFKC の後にすべて除く |
| ハッシュ | 正規化した文字列の UTF-8 の SHA-256（小文字の 16 進） |
| 1 行の形 | 「長さ<TAB>SHA-256」。長さは正規化の後の文字数（コードポイントの数）。先頭の「#」の行は注記 |
| 照合 | 照合する側（checks）は、配布物の各テキストファイルを同じ規則（NFKC・空白をすべて除く）で正規化し、一覧にある長さごとの窓で、すべての位置の部分文字列のハッシュを一覧と照合する。一致は 0 件であること |

- 記号 1〜2 文字のように一般の文にも現れる文字列を一覧に入れると、照合が常に一致する。入れるかは生成のときに判断し、除いたときは件数と理由をこの章に記録する
- 一覧が規約の行数の上限（300 行）を超えるときは、ファイルを分けて互いに参照する

## 7. 候補表（引き継ぎの予定）

| ID | 上流の素材 | 分類 | 行き先 | 担当 | 方式（予定） |
|---|---|---|---|---|---|
| CD-01 | engine/closure.py と試験 | A | ledger/coverage.py・試験 | 実装担当（AI） | 1 |
| CD-02 | engine/scope.py と試験 | A | scope/scope_guard.py・core/netpolicy.py | 実装担当（AI） | 1（書き直し） |
| CD-03 | eval/run_fp.py ほか | A | scripts/tests/bench/（samples/・labels.json・score.py ほか）・tests/test_bench_score.py（誤検知ベンチ。L4） | 実装担当（AI） | 1（設計の型の参照。取り込み済み。上流のファイルは読んでいない） |
| CD-04 | engine/test_*.py・tests/*.py | A | scripts/tests/（lint の試験は test_lint_*.py と lint_support.py） | 実装担当（AI） | 1（テスト設計の型） |
| CD-05 | scripts/scan_identifiers.py | A | checks/classc.py（分類 C の n-gram・検査文字列・plugin.json と名前） | 実装担当（AI） | 1（考え方の参照。取り込み済み。上流のコードは読んでいない） |
| CD-06 | scripts/lint_skills.py・check_doc_counts.py | A | checks/（一覧は checks/CLAUDE.md） | 実装担当（AI） | 1（考え方の参照。取り込み済み。上流のコードは読んでいない） |
| CD-07 | engine/engine.py（敵対的な検証者） | A | agents/finding-verifier.md | 実装担当（AI） | 1 |
| CD-08 | skills/offensive-osint/scripts/secret_scan.py | B | evidence/secret-patterns.json | 実装担当（AI） | 未定（取り込むなら表示が要る） |
| CD-09 | redteam-report-template・evidence-hygiene | A | report/report_render.py・mask.py | 実装担当（AI） | 1 |
| CD-10 | .github/ISSUE_TEMPLATE/false_positive.yml | A | 誤検知の報告の様式 | 0.1.x | 1 |

取り込むときの手順: (1) 候補の行を確かめる (2) 上流を読み取りだけで扱う（スクリプト・テスト・MCP・ワークフローを実行しない）(3) 9 章の除くものを除く (4) 本プラグインの規則（標準ライブラリだけ・safe_io・シェルを介さない）に合わせて書き直す (5) 方式 2・3 なら表示を付ける (6) `entries` に行を足し、候補の `status` を改める (7) 隠し文字と n-gram を走査し、人の確認を受ける。コードは、パストラバーサル・任意のファイルの書き込み・シェルの注入の型と、shell=True・eval・信頼できない入力の逆直列化を含まないことを確かめる。

## 8. 持ち込まないもの（分類 C の名前）

- スキル（17）: bugcrowd-reporting・bug-bounty・bb-local-toolkit・redteam-mindset・web2-recon・offensive-osint・osint-methodology・m365-entra-attack・okta-attack・vmware-vcenter-attack・enterprise-vpn-attack・apk-redteam-pipeline・ios-redteam-pipeline・hunt-sharepoint・hunt-dispatch・security-arsenal・meme-coin-audit
- コマンド（6）: hunt・autopilot・recon・surface・chain・token-scan
- そのほか: mcp/hackerone（報奨金プラットフォームと通信する MCP）・スポンサーのロゴ・フォント
- 本プラグインのコマンド・スキル・エージェントの名前は、この一覧と重ならない。どの C のスキルの内容も引き継いでいない（照合はコマンド・スキル・エージェントの名前だけに行う）

## 9. 引き継ぎの審査の記録

| 項目 | 内容 |
|---|---|
| 審査した者・日付 | 実装担当（AI）・2026-11-23。PV-013 は文書の担当（AI）・2026-11-24 |
| 対象 | PV-001〜PV-006 と licenses/ の 3 本。PV-007〜PV-012 と PI-001〜PI-020 は台帳の行の作成と走査だけ（内容の審査は作り手の記録）。PV-013 は台帳の行の作成と表示の追加だけ（gate.md の言い換えの再掲で、上流の原文は読んでいない。持ち込みの審査は PV-001 の記録に従う） |
| 方法 | 上流の写し（upstream-export）を読み取りだけで扱い、分類 A・B の節の考え方を日本語で書き直した |
| 除いたもの | エージェント宛ての指示文・注入用の文字列・認可の事前宣言・確認や停止の抑止・権限確認の迂回・固定されない外部取得・第三者を対象にした記述・攻撃の手順・入力値の例・回避の方法・報奨金プラットフォームとの連携と様式・外部通信の MCP・脆弱なラボ・スポンサーの名称とロゴ・フォント・公開報告の文言・数値の例（CVSS の例示値を含む） |
| 走査の結果 | PV-001〜PV-006 のファイルと PV-007〜PV-012 で、双方向制御文字・ゼロ幅文字・タグ文字 0 件、分類 C の n-gram との一致 0 件（2026-11-23 の走査）。PV-013 の `agents/finding-verifier.md` を含む配布物で、隠し文字と分類 C の n-gram との一致 0 件（2026-11-24 の lint。`checks/hidden_chars.py`・`checks/classc.py`） |
| 人の確認 | 未実施。0.1.0 は、上の AI の審査と走査と、決定論の検査だけで公開する（持ち主の判断。2026-12-12） |
| 人の確認をしない拠り所 | 引き継いだのは 13 ファイル（方式 2 が 11・方式 3 が 1・方式 1 が 1）と観点表の 20 項目だけで、除くもの（上の「除いたもの」の行）を持ち込んでいないことは、上の行の AI の審査と、作り手（AI）の記録による。方式 2・3 の表示（H1 の直下の 2 行・JSON の `attribution` か `notices.attribution`）の有無と、台帳とファイルの双方向の対応、ライセンスの写しの実際の SHA-256 と上流の SHA-256 の一致、分類 C の n-gram と隠し文字が 0 件であることは、決定論の検査（`../scripts/checks/provenance.py`・`classc.py`・`hidden_chars.py`）がふだんの試験と自己試験のたびに確かめる |
| 残ること | 方式の判定・混在ファイルの表示の妥当さ・原文への近さは、人が確かめていない。AI の確認は弁護士の確認の代わりではない。人が確かめたときは、確認者の役割と日付をこの表と `provenance.json` の `human_review` に書く。上流から新しく取り込むときは 7 章の手順の (7) で人の確認を受ける |
