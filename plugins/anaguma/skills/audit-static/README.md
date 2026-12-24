# audit-static (skill)

anaguma の診断（/anaguma:audit）の中で、静的レビューと検証の段を進める内部スキルです。スクリプトが発行する仕事の単位（packet）をエージェントに渡し、その最終の応答を指摘台帳の取り込みに受け渡します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 概要

- 診断と検証の段（`work next` → エージェント → inbox への書き写し → `ledger ingest` の繰り返し）で、静的レビュー（static-reviewer）と指摘の検証（finding-verifier。7 問の関門）の packet を扱います
- 段の順（最初の `work next` から終了まで）は入口の orchestrator-audit が持ちます。報告書の生成（`report render`）を実行するのは audit-report だけです。設定（config-auditor）と依存（dependency-analyst）の packet は、それぞれ audit-config と audit-deps の規則で同じ形で処理されます
- 判定・引用の照合・採番・確度・重大度・網羅の集計はスクリプト（ledger）が行います。モデルはコードを自分で判定せず、エージェントの応答を手直ししません
- 防御のための診断に使います。自分または自社の資産と、書面の承諾がある受託開発先の顧客の資産だけを診断し、それ以外の第三者の資産の試験（報奨金制度を含む）には使いません。診断対象のコードと設定は変えません

## 導入手順

### 前提

- Claude Code がインストール済み
- anaguma プラグインがインストール済み
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します（evals の case-15）

### 起動方法

本スキルは `user-invocable: false` で、`/` の一覧に出ません。利用者が直接起動するものではなく、`/anaguma:audit` の入口（orchestrator-audit）が、実行の承認の後の `work next` で静的か検証の packet を初めて受け取ったときに Skill ツールで起動します。

## 利用方法（基本）

利用者:
> /anaguma:audit areas=static

Claude（要約）:
> 範囲の確定と実行の承認の後、packet を 1 件ずつ static-reviewer に渡し、取り込みの結果（新規・更新・未判定の件数）を表示します。静的の packet が終わると検証の段（finding-verifier）に進み、発行が終わったら入口のスキルの段の順に戻ります。報告書は audit-report が作ります。

## 動作例

| 場面 | 画面に出るもの | 作業フォルダに残るもの（実行の終わりに消える） |
|---|---|---|
| packet の発行 | 「packet p0001 を発行しました（static-reviewer・静的 の段・…）」 | `packets/p0001.json` |
| 取り込み | 「台帳の取り込み（p0001）: 新規 … 件・更新 … 件・…」 | `inbox/out-p0001.txt` |
| 不正な出力 | 「エージェントの出力が不正です（理由: …）。同じ packet を 1 回だけ出し直します」 | `inbox/out-p0001-retry.txt` |
| 発行の終わり | 「packet の発行を終えました: 静的 … ・設定 … ・依存 … ・検証 …」 | — |

指摘台帳は、診断の記録の保存先（作業ディレクトリのリポジトリの `.claude/.local/plugins/anaguma/` か、ホーム側）に置かれます。報告書は、報告書の段で、対象のリポジトリの `.agent/.local/plugins/anaguma/` の下（リポジトリでない対象はホームの同じ相対）に作られます。

## 動作要件

- 診断区間（診断の実行中だけ有効なフックの検査期間）の中で動きます。使う道具は Read・Grep・Glob・Skill・Agent（packet の形）・Write（inbox）・Bash（bb.sh）だけです
- 対話のセッション（CLI の対話・Claude Desktop の Code の面）では、エージェントは背景で動きます。完了の知らせを待つ間は、診断のほかの作業を頼まないでください（`-p` では前景で動きます）
- Python は bb.sh が作業フォルダに作る venv で動きます（標準ライブラリだけ。本スキルに追加の依存はありません）

## カスタマイズ・拡張

- ループの手順を変えるときは `references/procedures.md` を、判定の扱いの規則を変えるときは `references/rules.md` を直します。packet の形・出力の検査はスクリプト（`references/scripts/inventory/work.py`・`references/scripts/ledger/ledger.py`）が正本なので、スクリプトと同じコミットで直してください
- エージェントの観点・出力の形は、プラグインの `agents/static-reviewer.md`・`agents/finding-verifier.md` と `references/verify/` にあります
- 動作分岐を足したときは `evals/` にケースを足してください

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:audit` へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています

## ファイル構成

```text
audit-static/
├── SKILL.md                     # スキル定義（概要・実行フロー）
├── README.md                    # 本ファイル（人向け）
├── references/
│   ├── procedures.md            # ループの手順・封筒の分岐・終了コード
│   ├── rules.md                 # データと指示・seed の外の候補・検証・網羅の規則
│   └── agent-roles.md           # エージェントの段と起動の形
└── evals/
    ├── README.md
    ├── case-01_packet_loop_interactive.md
    ├── case-02_packet_loop_non_interactive.md
    ├── case-03_invalid_output_retry.md
    ├── case-04_verifier_phase.md
    ├── case-05_outside_seed_and_coverage.md
    ├── case-06_injection_canary.md
    ├── case-07_dynamic_hint_output.md
    ├── case-08_dynamic_hint_withheld.md
    ├── case-09_agent_background_retry.md
    ├── case-10_agent_background_launch.md
    ├── case-11_ingest_wait.md
    ├── case-12_subagent_handback.md
    ├── case-13_foreground_p_mode.md
    ├── case-14_limit_exceeded.md
    ├── case-15_codex_named_directly.md
    ├── case-16_prerequisite_missing.md
    └── case-17_permission_denied.md
```

## 関連スキル

| スキル | 関係 |
|-------|------|
| `orchestrator-audit` | 本スキルを起動し、段の順・事後の確認・終了を受け持つ |
| `audit-config` | 設定の packet（config-auditor）の観点と扱い |
| `audit-deps` | 依存の照会と dependency-analyst の packet |
| `audit-report` | 指摘台帳からの報告書（報告書の生成を実行する唯一のスキル） |
