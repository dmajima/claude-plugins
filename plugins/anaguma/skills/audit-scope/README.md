# audit-scope (skill)

anaguma の診断で、対象の資産区分・顧客の承諾の記録・実行の承認を確かめ、範囲（scope.json）と承諾の記録（`consents/` の consent.json）をスクリプトに記録させる内部のスキルです。修正後の再確認（retest）では、動的確認の宛先（動的環境）の登録と所有確認も受け持ちます。質問の文面と判定はスクリプトが作り、このスキルはその封筒に従って質問を出し、回答と返事を受け渡します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキルの動作中に参照することはありません。スキルの動作の本体は `SKILL.md` と `references/` を参照してください。

## 導入手順

### 前提

- Claude Code がインストール済みで、anaguma プラグインがインストール済みであること
- このスキルは `user-invocable: false` で、`/` のメニューに出ません。利用者が直接起動するものではなく、入口のコマンド `/anaguma:audit` から `anaguma:orchestrator-audit` が Skill で呼びます
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します

### 起動のされ方

| 段 | 呼ばれ方 | このスキルが行うこと |
|---|---|---|
| 範囲の確定 | Skill の引数 `confirm` | 範囲の状態の確認（B07）・受容の提案ファイルの検査（B21）・「対象の区分」か「前回との差分」の質問・顧客の承諾の記録の入力要求 |
| 実行の承認 | Skill の引数 `approve`（audit では在庫と lockfile の確認の後） | 計画（B14）・「実行の承認」の質問（顧客の初回は「承諾者」「承諾書の範囲」「契約の確認」を足した 4 問） |
| 動的環境の登録 | Skill の引数 `env`（`/anaguma:retest` で動的環境が未登録のとき、`anaguma:audit-retest` が呼ぶ） | 宛先の入力要求・登録の質問（設定の変更・環境の条件・公開アドレスは所有確認の手段）・関与する層・検証環境の承諾の入力要求・所有確認のトークン |

## 利用方法（基本）

利用者が使うのは入口のコマンドだけです。

| 目的 | コマンド |
|---|---|
| 診断一式（範囲の確定を含む） | `/anaguma:audit target="<対象の絶対パス>"` |
| 範囲と承諾の登録だけ（受託側の管理者の事前登録・非対話で使う前の登録） | `/anaguma:audit target="<対象の絶対パス>" scope-only` |

最小例（自分または自社の資産の初回）:

利用者:
> /anaguma:audit target="<対象の絶対パス>"

Claude（要約）:
> 「対象の区分」を質問 → 「自分または自社の資産」を選ぶと範囲を記録 → 計画本文を表示 → 「実行の承認」を質問 → 承認を記録して診断に進む（質問は 2 回、各 1 問）

## 動作例

| 場面 | 流れ | 質問の回数 |
|---|---|---|
| 自分または自社の資産の初回 | 「対象の区分」→ 計画 →「実行の承認」 | 2 回（各 1 問） |
| 顧客の初回 | 「対象の区分」→ 承諾の記録の入力要求（雛形つき）→ 計画 →「承諾者」「承諾書の範囲」「契約の確認」「実行の承認」 | 2 回（1 問と 4 問。入力要求は数えない） |
| 2 回目以降（差分なし） | 計画 →「実行の承認」 | 1 回 |
| 2 回目以降（リモートや対象の Claude 設定の変更） | 「前回との差分」→ 計画 →「実行の承認」 | 2 回 |
| scope-only（顧客の事前登録） | 「対象の区分」→ 承諾の記録の入力要求 → 計画（登録の内容）→「承諾者」「承諾書の範囲」「契約の確認」と「実行の承認」の「登録する」。診断はしない | 2 回（1 問と 4 問） |
| 顧客の承諾の更新（承諾書の期間が終わった・新しい承諾書を受け取った） | scope-only で入力要求 →「承諾者」「承諾書の範囲」「契約の確認」と「実行の承認」の「登録する」。承諾が記録済みでも、scope-only では毎回入力要求を出す | 1 回（4 問） |
| 非対話（`--non-interactive`・CI） | 質問なし。承認記録つきの範囲が無ければ開始しない | 0 回 |
| 「対象の区分」で「それ以外・分からない」 | 診断しない（ASSET_CLASS_UNKNOWN） | 1 回 |
| 質問を Esc で閉じた | 中止として止まる。同じ質問を出し直さない（もう一度実行し直す） | — |
| retest の初回・ローカルの宛先（`http://127.0.0.1:8080/` など） | 宛先の入力要求だけで登録する。端末上のプロセスであることは、retest の計画の承認で申告する | 0 回 |
| retest の初回・検証環境（staging） | 宛先の入力要求 → 登録の質問 → 検証環境の承諾の入力要求 → 公開アドレスでトークンを置くときは置き場所と中身を表示して配置の返事を待つ | 1 回（関与する層を聞くときは 2 回） |
| 環境の条件に「はい」以外で答えた | 本番相当として登録し、動的確認をしない（承諾とトークンを求めない） | 1 回 |
| 登録済みの検証環境の承諾が無い（前の retest で承認しなかったなど） | retest の初めに承諾の記録の入力要求だけを行う | 0 回 |
| scope-only での動的環境 | 登録しない（動的環境は、必要になる最初の retest で登録する） | — |

顧客の承諾の記録の入力要求には、次の形で 1 つのメッセージで答えます（氏名は書かず、役割で書きます）。手順では、利用者が書いた値だけを書き写します（リポジトリや過去の会話から値を補う手順はありません）。不備があれば 1 回だけ出し直しを求められ、なお不足なら開始しません（CONSENT_MISSING）。

```text
顧客名（組織名）: 株式会社サンプル
承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001
承諾書のファイル（任意。手元のファイルの絶対パス。写しを保存先の consents フォルダに置きます）:
```

承諾の期間は聞きません。今日が期間の中かは「承諾書の範囲」の問で答えます。記録済みの承諾を使う実行では、計画の 1 行目に記録した日と「期間は承諾書で確かめてください」が出ます（プラグインは期限を判定しません）。

承諾書の雛形と、受け取った承諾書の確かめ方は、プラグインの `references/ops/consent-template.md` と `references/ops/consent-checklist.md` にあります。

## 動作要件

- anaguma プラグインに同梱の bb.sh と範囲のスクリプト（`references/scripts/scope/`）。Python は bb.sh が作業フォルダに作る venv で動き、このスキルが直接扱うことはありません
- 対話で使うときは AskUserQuestion が応答できること。応答できないときは非対話に切り替わり、承認が要る処理を行いません
- 範囲の記録は、画面に出る「診断の記録の保存先」に置きます
- 承諾の記録と承諾書の写しは、「報告書と承諾の保存先」の `consents/` に置きます（診断対象のリポジトリの直下の `.agent/.local/plugins/anaguma/<リポジトリ名かサイト名>/`。リポジトリでない対象はホームの直下の同じ場所）。診断対象のリポジトリの本体（コード・設定）は変えません。`.agent/.local/` が `.gitignore` で除外されていなければ、実行の最後に警告します

## カスタマイズ・拡張

- 質問の文面・選択肢・雛形・開始の条件はスクリプト（`references/scripts/scope/`）が作ります。スキルの側で変えず、変えるときはスクリプトと試験（`references/scripts/tests/`）を同じコミットで直します
- 動的環境の宛先の雛形・登録の質問・本番相当の判定・所有確認のトークンの形もスクリプト（`references/scripts/scope/ask.py`・`scope_guard.py`）が作ります。登録の段の手順は `references/env-registration.md` です
- 分岐を足したときは `evals/` にケースを足します（安全に関わるケースは対応する試験名を書きます）

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`。retest の動的環境の登録は `anaguma:audit-retest`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:audit`（範囲の登録だけなら `scope-only`）へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています

## ファイル構成

```text
audit-scope/
├── SKILL.md                 # スキルの定義（概要・トリガー・流れ）
├── README.md                # 本ファイル（人間向け）
├── references/
│   ├── procedures.md        # 段ごとの手順と分岐
│   ├── envelope.md          # bb.sh の封筒の扱い・終了コード・戻し方
│   ├── answers.md           # AskUserQuestion の回答の書き方
│   ├── consent-input.md     # 承諾の記録の入力要求
│   ├── env-registration.md  # 動的環境の登録と所有確認（env）
│   └── agent-roles.md       # エージェントの使用（使わない）
└── evals/
    ├── README.md
    ├── case-01_self_first_audit.md
    ├── case-02_customer_first_audit.md
    ├── case-03_consent_input_retry_missing.md
    ├── case-04_asset_unknown_stop.md
    ├── case-05_customer_gate_stop.md
    ├── case-06_non_interactive.md
    ├── case-07_no_response_downgrade.md
    ├── case-08_rerun_then_abort.md
    ├── case-09_scope_only_customer_register.md
    ├── case-10_user_interruptions.md
    ├── case-11_customer_recorded_consent.md
    ├── case-12_acceptance_proposal.md
    ├── case-13_consent_renewal_scope_only.md
    ├── case-14_customer_cwd_in_target.md
    ├── case-15_env_local.md
    ├── case-16_env_staging_public.md
    ├── case-17_hook_denied_call.md
    ├── case-18_question_dismissed.md
    ├── case-19_downgrade_with_confirmed_scope.md
    ├── case-20_answer_file_error.md
    └── case-21_scope_change_after_read.md
```

## 関連スキル

| スキル | 関係 |
|-------|------|
| `anaguma:orchestrator-audit` | 入口。このスキルを `confirm` と `approve` で呼び、前後の段（開始・開始前の検査・在庫・診断・報告書・終了）を受け持つ |
| `anaguma:audit-deps` | 「実行の承認」で「照会して実行」が選ばれたときに依存の照会を行う |
| `anaguma:audit-retest` | 修正後の再確認。動的環境が未登録のとき、このスキルを `env` で呼ぶ |
