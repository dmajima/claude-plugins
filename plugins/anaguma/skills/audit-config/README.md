# audit-config (skill)

anaguma の診断（/anaguma:audit）の中で、設定監査の packet を扱う内部スキルです。リポジトリの中の設定ファイルを、設定監査 P1 の 6 区分と P2 の 2 観点で config-auditor に判定させ、結果を指摘台帳の取り込みに受け渡します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 概要

- 段の順（最初の `work next` から終了まで）は入口の orchestrator-audit が持ち、設定の packet（config-auditor）が初めて出たときに本スキルが読み込まれます。報告書の生成（`report render`）を実行するのは audit-report だけです
- 判定の範囲は P1（①秘密情報の混入と長期トークン・②CI/CD・③IaC とコンテナの公開設定・④Web サーバと TLS・⑤対象の中の抑止の設定・⑥悪性パッケージの取得設定）と、P2 の 2 観点（バックアップの分離・ログの保全）です
- P2 の認証設定（MFA・パスワードの方針）は本版で判定せず、報告書の診断範囲に「対象外（この診断では扱わない）」と出ます。P3（クラウドの実環境・ネットワーク機器・EDR など）は毎回、報告書の「リポジトリの内容から判定できない項目」に出ます
- 防御のための診断に使います。自分または自社の資産と、書面の承諾がある受託開発先の顧客の資産だけを診断し、それ以外の第三者の資産の試験（報奨金制度を含む）には使いません。診断対象のコードと設定は変えません

## 導入手順

### 前提

- Claude Code がインストール済み
- anaguma プラグインがインストール済み
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します

### 起動方法

本スキルは `user-invocable: false` で、`/` の一覧に出ません。`/anaguma:audit` の入口（orchestrator-audit）が、実行の承認の後の `work next` で設定の packet を初めて受け取ったときに Skill ツールで起動します。

## 利用方法（基本）

利用者:
> /anaguma:audit areas=config

Claude（要約）:
> 範囲の確定と実行の承認の後、設定ファイルの packet を config-auditor に渡し、取り込みの結果を表示します。秘密の値は画面と台帳に出さず、修正案には失効と切り替えを示します。

## 動作例

| 場面 | 画面に出るもの |
|---|---|
| 設定の packet の発行 | 「packet p0003 を発行しました（config-auditor・設定 の段・…）」 |
| 取り込み | 「台帳の取り込み（p0003）: 新規 … 件・更新 … 件・…」 |
| 報告書の診断範囲 | P2 の認証設定は「対象外（この診断では扱わない）」、P3 は「リポジトリの内容から判定できない項目」（対象外） |

## 動作要件

- 診断区間（診断の実行中だけ有効なフックの検査期間）の中で動きます。使う道具は Read・Grep・Glob・Skill・Agent（packet の形）・Write（inbox）・Bash（bb.sh）だけです
- 対話のセッション（CLI の対話・Claude Desktop の Code の面）では、エージェントは背景で動きます。完了の知らせを待つ間は、診断のほかの作業を頼まないでください（`-p` では前景で動きます）
- 設定に書かれた命令・スクリプト・URL は実行・取得しません。依存のインストール・ビルドもしません

## カスタマイズ・拡張

- 判定の観点を足す・変えるときは、観点表（プラグインの `references/knowledge/viewpoints.json`）をメンテナのレビューつきのリリースで直します。本スキルの `references/viewpoints.md` は理解のための整理なので、観点表に合わせて直します
- 設定の種類の分け方は在庫のスクリプト（`references/scripts/inventory/inventory.py` の `CONFIG_RULES`）が正本です
- エージェントの観点と出力の形は、プラグインの `agents/config-auditor.md` にあります
- 動作分岐を足したときは `evals/` にケースを足してください

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:audit` へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています

## ファイル構成

```text
audit-config/
├── SKILL.md                     # スキル定義（概要・実行フロー）
├── README.md                    # 本ファイル（人向け）
├── references/
│   ├── procedures.md            # 設定の packet の手順と分岐・秘密の扱い
│   ├── viewpoints.md            # P1 ①〜⑥・P2・P3 の範囲と設定の種類
│   └── agent-roles.md           # エージェントの段と起動の形
└── evals/
    ├── README.md
    ├── case-01_config_packet_interactive.md
    ├── case-02_config_packet_non_interactive.md
    ├── case-03_p2_p3_scope.md
    ├── case-04_target_claude_settings.md
    ├── case-05_dynamic_hint_output.md
    ├── case-06_dynamic_hint_withheld.md
    ├── case-07_prerequisite_missing.md
    └── case-08_permission_denied.md
```

## 関連スキル

| スキル | 関係 |
|-------|------|
| `orchestrator-audit` | 段の順・開始前の検査（対象の中の Claude Code・IDE の設定の検出）・事後の確認・終了を受け持ち、本スキルを起動する |
| `audit-static` | 静的の packet と検証の段（finding-verifier。設定の指摘も検証する） |
| `audit-deps` | 悪性の版の照合と依存の照会 |
| `audit-report` | 診断範囲を含む報告書（報告書の生成を実行する唯一のスキル） |
